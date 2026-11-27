"""Project backup and restore (format SANDWICH_PROJECT_BACKUP/v1). Standard library only.

A backup is one ZIP file: `SANDWICH-BACKUP.json` (the manifest) and `project/<rel>` for every durable file of the
project. Durable files are exactly what `upgrade.content` selects: everything except `cache/` contents and the files
the program rewrites at every start (FACE_CATALOG.json, SERVICE_SESSION.json, draft/WRITER.lock). Empty folders are
listed in the manifest. A project that contains a link is not backed up.

`make` only reads the project (outside the Studio it holds the project's writer lease while it reads, like an upgrade
snapshot). Before it reports success, it unpacks the finished ZIP once into a hidden, marked folder beside the backup
and runs exactly the checks that `restore` runs; a comic that a restore would refuse gets no backup, and that folder is
always removed. `inspect` only reads the ZIP and extracts nothing. `restore` only creates one new folder next to the other
comics: it is built in a hidden staging folder, checked, and then renamed in one step; nothing is ever merged into an
existing folder or overwritten. The backup file is never changed. `import_folder` reads the original folder only.

Nothing here approves, selects, makes FINAL, appoints a story source or authorizes a work order: decisions travel as
the records they are and are checked, never made."""
import contextlib, hashlib, json, os, re, secrets, shutil, stat, sys, tempfile, time, unicodedata, zipfile
from pathlib import Path
from sandwich_lettering import draft_store
from sandwich_lettering.english import said
from . import upgrade, workspace as ws
from .version import VERSION, is_link, walk

SCHEMA = 'SANDWICH_PROJECT_BACKUP/v1'
MANIFEST = 'SANDWICH-BACKUP.json'
PREFIX = 'project/'
EXCLUDED = ('Not in the backup: the contents of cache/ (lock files, connection records and other working files the '
            'program makes again), and in each page FACE_CATALOG.json, SERVICE_SESSION.json and draft/WRITER.lock, '
            'which the program rewrites at every start. Everything else in the project folder is in the backup.')
BACKUPS, HANDOFFS, FEEDBACK = 'Sandwich backups', 'Sandwich handoffs', 'Sandwich feedback'
MARKER = '.SANDWICH-RESTORE-STAGING'
STAGING = re.compile(r'^\.(.+)\.restoring-[0-9a-f]{8,32}$')
FIXED_DATE = (1980, 1, 1, 0, 0, 0)
CHUNK = 1 << 20

MAX_ENTRIES = 20000
MAX_TOTAL = 4 << 30
MAX_FILE = 1 << 30
MAX_RATIO = 200
RATIO_FROM = 1 << 20
MAX_NAME = 240
MAX_MANIFEST = 32 << 20
MAX_SMALL = 1 << 20  # a project file read into memory by inspect (sandwich-project.json, decision heads)

RESERVED = {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$', 'CLOCK$', *(f'{p}{n}' for p in ('COM', 'LPT') for n in '0123456789' + chr(0xb9) + chr(0xb2) + chr(0xb3))}
BAD_CHARS = set('<>:"|?*\\')
PROJECT_ID = re.compile(r'^[A-Z][A-Z0-9_]{2,47}\Z')
HASH = re.compile(r'^[0-9a-f]{64}\Z')


class BackupError(ValueError):
    pass


def fail(code, sentence, todo='', changed=False):
    raise BackupError(f'{code}: {sentence}' + ('' if changed else ' Nothing was changed.') + (f' {todo}' if todo else ''))


def need(ok, code, sentence, todo=''):
    if not ok: fail(code, sentence, todo)


# ---- names ---------------------------------------------------------------------------------------------------------
def is_comic_folder_name(name):
    """False for folders in the home folder that are never comics: hidden or staging folders (a leading dot) and the
    folders for backups, handoffs and feedback."""
    return isinstance(name, str) and bool(name) and not name.startswith('.') and name.casefold() not in {x.casefold() for x in (BACKUPS, HANDOFFS, FEEDBACK)}


def fold(name):
    """A name as Windows compares it: letter case does not count."""
    return ''.join(c.upper() if len(c.upper()) == 1 else c for c in unicodedata.normalize('NFC', name))


def part_problem(p):
    if p in ('', '.', '..'): return 'an empty, "." or ".." part'
    if p[-1] in '. ': return 'a part that ends with a dot or a space'
    if any(c in BAD_CHARS for c in p): return 'a character Windows does not allow in names'
    if any(ord(c) < 32 or ord(c) == 127 for c in p): return 'a control character'
    if p.split('.')[0].rstrip(' ').upper() in RESERVED: return 'a name Windows reserves for devices'
    return None


def name_problem(rel):
    """Why a relative path from a backup cannot be used safely on Windows, or None."""
    if not isinstance(rel, str) or rel == '': return 'an empty name'
    if '\\' in rel: return 'a backslash'
    if rel.startswith('/') or re.match(r'^[A-Za-z]:', rel): return 'an absolute path or a drive'
    if len(rel) > MAX_NAME: return f'a path longer than {MAX_NAME} characters'
    for p in rel.split('/'):
        why = part_problem(p)
        if why: return why
    return None


def folder_name(name, fallback):
    """A plain folder name made from a display name."""
    s = ''.join('-' if c in BAD_CHARS or c == '/' or ord(c) < 32 or ord(c) == 127 else c for c in str(name or '')).strip().lstrip('.').strip()[:80].rstrip('. ')
    if not s or part_problem(s) or not is_comic_folder_name(s): s = fallback
    return s


def numbered(base, n, ext=''): return f'{base}{ext}' if n == 1 else f'{base} ({n}){ext}'


def free_name(parent, base, ext='', taken=lambda p: False):
    parent = Path(parent)
    for n in range(1, 1000):
        cand = numbered(base, n, ext)
        if not os.path.lexists(parent / cand) and not taken(parent / cand): return cand
    fail('NO_FREE_NAME', f'there is no free name like "{base}" in {parent.name}.', 'Choose another name.')


def comics(home):
    """{folder: project_id} of the comics directly in the home folder (the same rule as the launcher). Reads only."""
    from . import connection
    out = {}
    try: items = sorted(Path(home).iterdir())
    except OSError: return out
    for d in items:
        try:
            if is_comic_folder_name(d.name) and not is_link(d) and (d / 'sandwich-project.json').is_file(): out[d.name] = connection.facts(d)['project_id']
        except (OSError, ValueError): pass
    return out


# ---- make ------------------------------------------------------------------------------------------------------------
def listing(root):
    """(files, dirs, links) as `upgrade.content` selects them, without reading the files."""
    files, links = [], []
    for rel, link in walk(root):
        if link: links.append(rel)
        elif not upgrade.DERIVED.match(rel): files.append(rel)
    return files, dirs_of(root), links


def dirs_of(root):
    root = Path(root); out = []
    for d, dn, _ in os.walk(root):
        dn[:] = [x for x in dn if not is_link(Path(d) / x)]
        out += [(Path(d) / x).relative_to(root).as_posix() for x in dn]
    return sorted(out)


def facts_of(root):
    from . import connection
    try: return connection.facts(root)
    except (OSError, ValueError) as ex: fail('PROJECT_NOT_READABLE', f'sandwich-project.json cannot be read ({said(ex)[:200]}).', 'Open the project once in the Studio, close it, and try again.')


def default_dest(home, name):
    folder = Path(home) / BACKUPS
    if folder.exists(): need(folder.is_dir() and not is_link(folder), 'DESTINATION_PARENT_INVALID', f'"{BACKUPS}" in the home folder is not an ordinary folder.', 'Move it away and try again.')
    else: folder.mkdir()
    base = f'{name} {time.strftime("%Y-%m-%d %H%M")}'
    return folder / free_name(folder, base, '.zip', lambda p: os.path.lexists(str(p) + '.incomplete'))


def check_dest(dest, root):
    dest = Path(os.path.abspath(dest))
    if os.path.lexists(dest):
        fail('DESTINATION_EXISTS', f'a file named "{dest.name}" is already there; it is never overwritten.', f'Choose a new name, for example "{free_name(dest.parent, dest.stem, dest.suffix)}".')
    need(dest.parent.is_dir(), 'DESTINATION_PARENT_MISSING', f'the folder for "{dest.name}" does not exist.', 'Choose an existing folder.')
    need(not dest.resolve().is_relative_to(Path(root).resolve()), 'DESTINATION_INSIDE_PROJECT', 'a backup cannot be saved inside the project it holds.', 'Choose a folder outside the project, for example the home folder.')
    need(not dest.resolve().is_relative_to(ws.PRODUCT_ROOT), 'DESTINATION_INSIDE_PROGRAM', 'a backup cannot be saved inside the program folder.', 'Choose a folder outside the program.')
    work = dest.with_name(dest.name + '.incomplete')
    need(not os.path.lexists(work), 'INCOMPLETE_BACKUP_EXISTS', f'"{work.name}" is left from a backup that did not finish.', 'Choose another name, or remove that file yourself if you do not need it.')
    return dest, work


def zip_info(name, size=0):
    zi = zipfile.ZipInfo(name, date_time=FIXED_DATE); zi.compress_type = zipfile.ZIP_DEFLATED; zi.create_system = 3
    zi.external_attr = (stat.S_IFREG | 0o644) << 16; zi.file_size = size; return zi


def make(root, dest=None, home=None, in_studio=False, _read_only=False):
    """Write a verified backup ZIP of the project. Returns where it is and what it holds."""
    root = Path(root).resolve()
    need((root / 'sandwich-project.json').is_file(), 'PROJECT_NOT_FOUND', f'"{root.name}" is not a Sandwich Studio comic.', 'Name the folder that holds sandwich-project.json.')
    f = facts_of(root)
    if in_studio:
        from . import server
        lock = (root / 'cache' / 'STUDIO_WRITER.lock').resolve()
        need(server.LEASE is not None and Path(server.LEASE.name).resolve() == lock, 'STUDIO_LEASE_NOT_HELD', 'a backup from inside the Studio needs the Studio to hold this project open.', 'Use the command line backup instead.')
    busy = [x for x in upgrade.writers(root) if not (in_studio and x.startswith('STUDIO_OR_COMMAND_RUNNING'))]
    if busy: fail(busy[0].split(':')[0], busy[0].split(':', 1)[1].strip() + '.', 'Close it, and make the backup again (or use Back up in the Studio that has the project open).')
    inter = upgrade.interrupted(root)
    need(not inter, 'INTERRUPTED_WRITE', 'a step in the project was interrupted and is not settled yet (' + ', '.join(inter[:3]) + ').', 'Open the project once in the Studio and close it, then make the backup again.')
    dest, work = check_dest(dest or default_dest(home or Path(root).resolve().parent, folder_name(f['name'], f['project_id'])), root)
    held = contextlib.nullcontext() if in_studio or _read_only else upgrade.lease(root)
    try:
        with held: return _write(root, dest, work, f, _read_only)
    except BackupError: raise
    except upgrade.UpgradeError as ex: raise BackupError(said(ex) + ' Nothing was changed.') from None
    except ValueError as ex:
        m = said(ex); raise BackupError(m if m.startswith('SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING') else 'BACKUP_FAILED: ' + m + ' Nothing was changed.') from None
    except OSError as ex:
        from . import problems
        raise BackupError('BACKUP_FAILED: ' + problems.explain(ex, root) + ' Nothing was changed.') from None


def _write(root, dest, work, f, read_only):
    files, dirs, links = listing(root)
    need(not links, 'PROJECT_CONTAINS_LINKS', 'the project contains links (' + ', '.join(links[:3]) + '), which a backup cannot hold.', 'Replace each link by an ordinary file or folder, then try again.')
    sizes = {rel: (root / rel).stat().st_size for rel in files}
    need(len(files) + 1 <= MAX_ENTRIES and sum(sizes.values()) <= MAX_TOTAL and max(sizes.values(), default=0) <= MAX_FILE, 'BACKUP_TOO_LARGE',
         f'the project is larger than a backup may be (at most {MAX_ENTRIES} files, 4 GiB in all, 1 GiB per file).', 'Move large files that are not part of the comic out of the project folder.')
    for rel in [*files, *dirs]:
        why = name_problem(PREFIX + rel)
        need(why is None, 'BACKUP_UNSAFE', f'"{rel}" has {why} and could not be restored safely.', 'Rename it in the project folder, then try again.')
    out, ok, ours = {}, False, False
    try:
        with open(work, 'xb') as fh:
            ours = True
            with zipfile.ZipFile(fh, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as z:
                for rel in sorted(files):
                    h = hashlib.sha256(); n = 0
                    with open(root / rel, 'rb') as src, z.open(zip_info(PREFIX + rel, sizes[rel]), 'w', force_zip64=sizes[rel] > (1 << 31)) as dst:
                        while True:
                            b = src.read(CHUNK)
                            if not b: break
                            h.update(b); n += len(b); dst.write(b)
                    out[rel] = {'sha256': h.hexdigest(), 'bytes': n}
                now, now_dirs, now_links = upgrade.content(root)
                need(now == {k: v['sha256'] for k, v in out.items()} and now_dirs == dirs and not now_links and (read_only is False or not upgrade.writers(root)), 'PROJECT_CHANGED_DURING_BACKUP',
                     'the project changed while the backup was made.', 'Make the backup again when nothing is working on the project.')
                m = {'schema': SCHEMA, 'project_id': f['project_id'], 'name': f['name'], 'made_by_version': VERSION, 'created_utc': time.time(), 'files': out, 'dirs': dirs, 'excluded': EXCLUDED}
                m['digest'] = ws.digest({'files': out, 'dirs': dirs, 'project_id': f['project_id']})
                z.writestr(zip_info(MANIFEST), json.dumps(m, indent=1, ensure_ascii=False, sort_keys=True).encode('utf-8'))
            fh.flush(); os.fsync(fh.fileno())
        check = inspect(work)  # the file that is published is one that restore accepts
        need(check['digest'] == m['digest'], 'BACKUP_FAILED', 'the written backup does not read back as it was written.', 'Try again; if it happens again, check the disk.')
        trial(work, m['digest'], copy_refused if read_only else backup_refused)  # success only for a backup that restore accepts
        rename(work, dest); ok = True
    finally:
        if ours and not ok and work.is_file() and not is_link(work): work.unlink()  # only the file this call created ('xb')
    return {'backup': str(dest), 'name': dest.name, 'project_id': f['project_id'], 'files': len(out), 'bytes': sum(v['bytes'] for v in out.values()), 'digest': m['digest'],
            'sha256': file_sha(dest), 'excluded': EXCLUDED}


def file_sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(CHUNK), b''): h.update(b)
    return h.hexdigest()


def rename(src, dst):
    """Give a finished file or folder its name. Never replaces anything (Windows refuses to rename onto an existing name)."""
    for i in range(20):  # a virus scanner may hold a fresh file for a moment
        try:
            if os.path.lexists(dst): raise FileExistsError(str(dst))
            return os.rename(src, dst) if os.name == 'nt' else os.replace(src, dst)
        except FileExistsError: fail('DESTINATION_EXISTS', f'"{Path(dst).name}" appeared while this was running; it is never overwritten.', 'Try again with another name.')
        except PermissionError:
            if i == 19: fail('FOLDER_IS_HELD_BY_ANOTHER_PROGRAM', f'"{Path(src).name}" is complete but could not be renamed.', 'Try again in a moment.')
            time.sleep(.5)


# ---- inspect ---------------------------------------------------------------------------------------------------------
def unreadable(why): fail('BACKUP_NOT_READABLE', f'the file is not a complete Sandwich Studio backup ({why}).', 'Use another copy of the backup.')
def unsafe(why): fail('BACKUP_UNSAFE', f'the backup contains {why}. It was not opened further.', 'Use a backup made by Sandwich Studio.')
def form(why): fail('BACKUP_FORMAT', f'the backup is not in the expected form ({why}).', 'Use a backup made by Sandwich Studio.')


@contextlib.contextmanager
def opened(zip_path):
    p = Path(zip_path)
    need(p.is_file() and not is_link(p), 'BACKUP_NOT_FOUND', f'"{p.name}" is not a file.', 'Name the backup ZIP file.')
    from . import problems
    try: fh = open(p, 'rb')  # read only: the backup file is never changed
    except OSError as ex: fail('BACKUP_NOT_READABLE', 'the file cannot be read now: ' + problems.explain(ex), 'Close the program that holds it and try again.')
    with fh:
        try: z = zipfile.ZipFile(fh)
        except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, ValueError, NotImplementedError, OSError) as ex: unreadable(f'not a ZIP or cut off: {said(ex)[:120]}')
        with z: yield z


def entry_problem(i):
    if i.flag_bits & 0x1: return 'an encrypted entry'
    if i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED): return 'an entry with an unsupported compression'
    mode = i.external_attr >> 16
    if i.filename.endswith('/') or (mode and not stat.S_ISREG(mode)) or i.external_attr & 0x10: return 'a link, folder or other entry that is not an ordinary file'
    if i.external_attr & 0x400: return 'a link (reparse point) entry'
    return None


def read_small(z, info, cap=MAX_SMALL):
    if info.file_size > cap: form(f'{info.filename} is too large')
    try:
        with z.open(info) as f: b = f.read(cap + 1)
    except (zipfile.BadZipFile, EOFError, OSError, ValueError, NotImplementedError) as ex: unreadable(f'{info.filename}: {said(ex)[:120]}')
    if len(b) != info.file_size: unreadable(info.filename + ' has the wrong size')
    return b


def check(z, home=None, read_all=True):
    """Every rule of a safe backup, on an open ZIP. Nothing is extracted. Returns (manifest, infos by rel)."""
    infos = z.infolist()
    if len(infos) > MAX_ENTRIES: fail('BACKUP_TOO_LARGE', f'the backup has more than {MAX_ENTRIES} entries.', 'Use a backup made by Sandwich Studio.')
    seen = {}
    for i in infos:
        n, raw = i.filename, i.orig_filename  # zipfile turns \ into / and cuts at a NUL; the name as stored is checked too
        why = (name_problem(raw) if raw != n else None) or name_problem(n.rstrip('/') if n.endswith('/') else n) or entry_problem(i)
        if why: unsafe(f'"{n[:120]}": {why}')
        k = fold(n)
        if k in seen: unsafe(f'two entries with the same name when letter case is ignored ("{seen[k][:80]}" and "{n[:80]}")')
        seen[k] = n
        if not (n == MANIFEST or n.startswith(PREFIX) and len(n) > len(PREFIX)): unsafe(f'an entry outside the project folder ("{n[:120]}")')
        if n.startswith(PREFIX) and upgrade.DERIVED.match(n[len(PREFIX):]): unsafe(f'a file that a backup never holds ("{n[:120]}": it is made again by the Studio)')
    total = sum(i.file_size for i in infos)
    for i in infos:
        if i.file_size > MAX_FILE: fail('BACKUP_TOO_LARGE', f'"{i.filename[:120]}" is larger than 1 GiB.', 'Use a backup made by Sandwich Studio.')
        if i.file_size > RATIO_FROM and i.file_size > MAX_RATIO * max(i.compress_size, 1): fail('BACKUP_TOO_LARGE', f'"{i.filename[:120]}" would grow more than {MAX_RATIO} times when unpacked.', 'Use a backup made by Sandwich Studio.')
    if total > MAX_TOTAL: fail('BACKUP_TOO_LARGE', 'the backup would be larger than 4 GiB when unpacked.', 'Use a backup made by Sandwich Studio.')
    mi = next((i for i in infos if i.filename == MANIFEST), None)
    if mi is None: form(f'{MANIFEST} is missing')
    try: m = json.loads(read_small(z, mi, MAX_MANIFEST).decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError): form(f'{MANIFEST} is not valid JSON')
    if not isinstance(m, dict) or m.get('schema') != SCHEMA: form('unknown schema')
    files, dirs, pid = m.get('files'), m.get('dirs'), m.get('project_id')
    if not (isinstance(files, dict) and isinstance(dirs, list) and isinstance(pid, str) and PROJECT_ID.match(pid)): form('the file list, folder list or project id is missing')
    for rel, v in files.items():
        if not (isinstance(v, dict) and set(v) == {'sha256', 'bytes'} and isinstance(v['sha256'], str) and HASH.match(v['sha256']) and type(v['bytes']) is int and v['bytes'] >= 0): form(f'the record of "{str(rel)[:120]}"')
    for d in dirs:
        why = name_problem(PREFIX + d) if isinstance(d, str) else 'a name that is not text'
        if why: unsafe(f'a folder "{str(d)[:120]}" with {why}')
    try: ok = ws.digest({'files': files, 'dirs': dirs, 'project_id': pid}) == m.get('digest')
    except (TypeError, ValueError): ok = False
    if not ok: form('the digest does not match the manifest')
    try: newer = upgrade.vkey(m.get('made_by_version')) > upgrade.vkey(VERSION)
    except upgrade.UpgradeError: form('the version that made it cannot be read')
    if newer: fail('BACKUP_FROM_NEWER_VERSION', f'this backup was made by Sandwich Studio {m["made_by_version"]}, which is newer than this one ({VERSION}).', f'Install Sandwich Studio {m["made_by_version"]} or later and restore it there.')
    by = {i.filename[len(PREFIX):]: i for i in infos if i.filename != MANIFEST}
    extra = sorted(set(by) - set(files)); missing = sorted(set(files) - set(by))
    if extra: unsafe(f'entries that the manifest does not list ({", ".join(x[:80] for x in extra[:3])})')
    if missing: unsafe(f'no entry for files the manifest lists ({", ".join(x[:80] for x in missing[:3])})')
    fd = {fold(d) for d in dirs}
    if fd & {fold(f) for f in files}: unsafe('a name that is both a file and a folder')
    for rel, i in by.items():
        if i.file_size != files[rel]['bytes']: form(f'"{rel[:120]}" has another size than the manifest says')
    if 'sandwich-project.json' not in files: form('sandwich-project.json is missing')
    if read_all:
        for rel, i in sorted(by.items()): stream(z, i, files[rel], None)
    try: cfg = json.loads(read_small(z, by['sandwich-project.json']).decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError): form('sandwich-project.json is not valid JSON')
    if not isinstance(cfg, dict) or cfg.get('project_id') != pid: form('the project id differs from sandwich-project.json')
    return m, by, cfg


def stream(z, info, want, out):
    """Read one entry with a size cap, check its CRC (zipfile) and sha256, and copy it to `out` (an open file) or nowhere."""
    h = hashlib.sha256(); n = 0
    try:
        with z.open(info) as f:
            while True:
                b = f.read(min(CHUNK, want['bytes'] - n + 1))
                if not b: break
                n += len(b)
                if n > want['bytes']: form(f'"{info.filename[:120]}" is larger than the manifest says')
                h.update(b)
                if out is not None: out.write(b)
    except (zipfile.BadZipFile, EOFError, ValueError, NotImplementedError, __import__('zlib').error) as ex: unreadable(f'"{info.filename[:120]}" is damaged: {said(ex)[:120]}')
    if n != want['bytes'] or h.hexdigest() != want['sha256']: form(f'"{info.filename[:120]}" does not match the manifest')


def decision_summary(z, by, cfg, files):
    pages = cfg.get('pages') if isinstance(cfg.get('pages'), dict) else {}
    order = sorted(pages, key=lambda p: (pages[p].get('order', 0) if isinstance(pages[p], dict) and type(pages[p].get('order')) is int else 0, str(p)))
    def status(rel):
        if rel not in files: return None
        try: v = json.loads(read_small(z, by[rel], 65536).decode('utf-8')); return v.get('status') if isinstance(v, dict) else None
        except (BackupError, UnicodeDecodeError, json.JSONDecodeError): return None
    out = []
    for p in order:
        s, fn = status(f'reviews/{p}/CURRENT.json'), status(f'reviews/{p}/final/CURRENT.json')
        out.append({'page': p, 'title': str((pages[p] or {}).get('title', ''))[:120] if isinstance(pages[p], dict) else '', 'selected': s == 'HUMAN_REVIEW_APPROVED', 'final': fn == 'FINAL_APPOINTED',
                    'decisions_recorded': sum(1 for r in files if r.startswith(f'reviews/{p}/events/')), 'final_decisions_recorded': sum(1 for r in files if r.startswith(f'reviews/{p}/final/events/'))})
    return out


def collisions(home, name, pid):
    home = Path(home); base = folder_name(name, pid); same = sorted(k for k, v in comics(home).items() if v == pid)
    exists = os.path.lexists(home / base)
    return {'folder': base, 'folder_exists': exists, 'suggested_folder': free_name(home, base) if exists else base,
            'same_project_id_in': same}


def inspect(zip_path, home=None):
    """What a backup holds, after every safety rule has been checked. Reads only; extracts nothing."""
    with opened(zip_path) as z:
        m, by, cfg = check(z)
        pages = decision_summary(z, by, cfg, m['files'])
    s = cfg.get('studio') if isinstance(cfg.get('studio'), dict) else {}
    name = ''.join(x if x.isprintable() else ' ' for x in str(s.get('display_name') or cfg.get('title') or m['project_id']))[:120]
    out = {'schema': SCHEMA, 'project_id': m['project_id'], 'name': name, 'made_by_version': m['made_by_version'], 'this_version': VERSION, 'created_utc': m.get('created_utc'),
           'files': len(m['files']), 'bytes': sum(v['bytes'] for v in m['files'].values()), 'dirs': len(m['dirs']), 'digest': m['digest'], 'excluded': m.get('excluded'),
           'pages': pages, 'selected_pages': sum(p['selected'] for p in pages), 'final_pages': sum(p['final'] for p in pages)}
    if home is not None: out['collisions'] = collisions(home, name, m['project_id'])
    return out


# ---- restore ---------------------------------------------------------------------------------------------------------
def staging_name(target): return f'.{target}.restoring-{secrets.token_hex(4)}'


def clean_stale(home):
    """Remove what earlier interrupted restores left: only folders named .<x>.restoring-<hex> that hold the marker file
    and that no running restore holds."""
    removed = []
    for d in sorted(Path(home).iterdir()):
        try:
            if STAGING.match(d.name) and not is_link(d) and d.is_dir() and (d / MARKER).is_file() and not is_link(d / MARKER) and not draft_store.held(d / MARKER):
                remove_staging(home, d)  # the marker goes last
                if not os.path.lexists(d): removed.append(d.name)
        except OSError: pass  # held by another program: left for the next time
    return removed


def target_name(home, folder, name, pid, keep_both):
    if folder is not None:
        need(isinstance(folder, str) and '/' not in folder and part_problem(folder) is None and is_comic_folder_name(folder) and len(folder) <= 120, 'FOLDER_NAME_INVALID',
             f'"{str(folder)[:80]}" cannot be the name of a comic folder.', 'Use a plain name without \\ / : * ? " < > | and without a leading dot.')
        return folder
    base = folder_name(name, pid)
    return free_name(home, base) if keep_both else base


def restore(zip_path, home, folder=None, keep_both=False):
    """Restore a backup into a NEW folder in the home folder. Never merges, never overwrites, never changes the backup."""
    home = Path(home)
    need(home.is_dir() and not is_link(home), 'HOME_NOT_FOUND', f'the home folder "{home}" does not exist.', 'Name an existing folder.')
    home = home.resolve()
    with opened(zip_path) as z:
        m, by, cfg = check(z, read_all=False)  # every entry is read and checked while it is unpacked
        removed = clean_stale(home)
        s = cfg.get('studio') if isinstance(cfg.get('studio'), dict) else {}; name = str(s.get('display_name') or cfg.get('title') or m['project_id'])
        target = target_name(home, folder, name, m['project_id'], keep_both)
        if os.path.lexists(home / target):
            fail('DESTINATION_EXISTS', f'a folder named "{target}" is already in the home folder; it is never overwritten or merged.', f'Choose another name, for example "{free_name(home, target)}".')
        same = sorted(k for k, v in comics(home).items() if v == m['project_id'])
        if same and not keep_both:
            fail('PROJECT_ID_IN_USE', f'the comic {m["project_id"]} is already in the home folder (folder "{same[0]}").', f'Open that one, or restore a separate copy with keep both (it would go to "{free_name(home, folder_name(name, m["project_id"]))}"); the two are never merged.')
        try: upgrade.new_folder(home / target, ws.PRODUCT_ROOT, Path(zip_path).resolve())
        except upgrade.UpgradeError as ex: fail(said(ex).split(':')[0], 'the new folder would be inside a project or the program, or overlap the backup.', 'Choose another home folder.')
        staging = home / staging_name(target)
        longest = max([len(str(staging / r)) for r in [*m['files'], *m['dirs']]] + [0])
        need(longest < 250, 'DESTINATION_PATH_TOO_LONG', 'some paths of the comic would be too long for Windows in this folder.', 'Choose a home folder with a shorter path.')
        staging.mkdir()  # new and ours: mkdir fails if anything has that name, and then nothing is removed
        try:
            unpack_checked(z, by, m, home, staging)
            rename(staging, home / target)
        except BaseException as ex:
            remove_staging(home, staging)
            if isinstance(ex, OSError):
                from . import problems
                raise BackupError('RESTORE_FAILED: ' + problems.explain(ex) + ' The incomplete copy was removed; nothing else was changed.') from None
            raise
    return {'restored_to': target, 'path': str(home / target), 'project_id': m['project_id'], 'name': name[:120], 'files': len(m['files']), 'kept_both': bool(same),
            'made_by_version': m['made_by_version'], 'stale_staging_removed': removed, 'note': 'A new folder. The backup file was not changed and nothing was merged.'}


def unpack_checked(z, by, m, home, staging, bad=None, keep_marker=False):
    """Unpack into `staging`, a new empty folder in `home` that the caller has just created, marked and locked while it is
    used, and run `validate`. On any failure the folder is removed. On success it is left in place, without its marker
    (with it, unlocked, when `keep_marker`: the folder is then removed by the caller)."""
    mark = None
    try:
        mark = open(staging / MARKER, 'xb'); mark.write(b'Sandwich Studio is checking or restoring a backup in this folder. A folder left like this is removed by the next backup or restore here.\n'); mark.flush()
        draft_store._lock(mark, draft_store.OFFSET)
        extract(z, by, m, staging)
        validate(staging, m, bad or restore_refused)
        mark.close(); mark = None
        if not keep_marker: (staging / MARKER).unlink()
    except BaseException:
        if mark is not None: mark.close()
        remove_staging(home, staging)
        raise


def trial(work, digest, bad):
    """The check in `make`: unpack the finished backup once, exactly as `restore` does, and run the same checks. It is
    unpacked beside the backup, or in the system temporary folder when the paths would be too long there. The folder is
    always removed; the project is not read again and never written."""
    with opened(work) as z:
        m, by, _ = check(z, read_all=False)  # every entry is read and checked while it is unpacked
        need(m['digest'] == digest, 'BACKUP_FAILED', 'the written backup does not read back as it was written.', 'Try again; if it happens again, check the disk.')
        name = staging_name('backup-check')
        for where in (Path(work).parent.resolve(), Path(tempfile.gettempdir()).resolve()):
            if max([len(str(where / name / r)) for r in [*m['files'], *m['dirs']]] + [0]) < 250: break
        else: fail('DESTINATION_PATH_TOO_LONG', 'some paths of the comic are too long for Windows to check the backup, even in the system temporary folder.', 'Give the comic folder or its pages shorter names, then try again.')
        clean_stale(where)
        staging = where / name
        staging.mkdir()  # new and ours: mkdir fails if anything has that name, and then nothing is removed
        try: unpack_checked(z, by, m, where, staging, bad, keep_marker=True)
        finally: remove_staging(where, staging)


def remove_staging(home, staging):
    """Remove the staging folder this call created, and nothing else. Its marker file goes last, so a folder that cannot
    be removed now (a virus scanner may hold a fresh file for a moment) stays marked, and the next backup or restore in
    that folder removes it."""
    s = Path(staging)
    if not (s.parent == Path(home) and STAGING.match(s.name) and s.is_dir() and not is_link(s)): return
    for i in range(20):
        try:
            for c in s.iterdir():
                if c.name != MARKER: shutil.rmtree(c) if c.is_dir() and not is_link(c) else c.unlink()
            if os.path.lexists(s / MARKER): (s / MARKER).unlink()
            s.rmdir(); return
        except FileNotFoundError:
            if not os.path.lexists(s): return
        except OSError:
            if i == 19: return  # left marked (or without anything of the comic): removed by the next backup or restore here
            time.sleep(.25)


def extract(z, by, m, staging):
    root = staging.resolve()
    for d in m['dirs']: (staging / d).mkdir(parents=True, exist_ok=True)
    for rel in sorted(m['files']): copy_entry(z, by[rel], m['files'][rel], staging, root, rel)
    (staging / 'cache').mkdir(exist_ok=True)


def copy_entry(z, info, want, staging, root, rel):
    p = staging / rel; p.parent.mkdir(parents=True, exist_ok=True)
    if not p.parent.resolve().is_relative_to(root): unsafe(f'a path that leaves the folder ("{rel[:120]}")')
    with open(p, 'xb') as out: stream(z, info, want, out)


def restore_refused(why): fail('RESTORE_CHECK_FAILED', f'the restored copy did not pass its checks: {why}. The incomplete copy was removed.', 'Keep the backup; restore it with the Sandwich Studio version that made it, or ask for help with this message.')


def backup_refused(why):
    fail('PROJECT_NEEDS_ATTENTION', f'a restore of this backup would be refused ({why}), so no backup was made.',
         'Open the comic in the Studio and settle what it shows (for example artwork or a story file that was changed outside the Studio), then make the backup again. Until then, a plain copy of the whole comic folder, made while the Studio is closed, keeps everything.')


def copy_refused(why):
    fail('PROJECT_NEEDS_ATTENTION', f'the comic cannot be copied in as it is now ({why}), so no copy was made.',
         'Open the comic where it is (Open it where it is) and settle what it shows (for example artwork or a story file that was changed outside the Studio), then copy it in again.')


def validate(staging, m, bad=restore_refused):
    """The staging copy must be a readable project whose decisions verify and whose files are exactly the manifest's.
    `restore` and the check in `make` both use this, so a backup that `make` reports is one that `restore` accepts."""
    def same(strict_dirs):
        files, dirs, links = upgrade.content(staging)
        files.pop(MARKER, None)
        if links: bad('it contains links')
        if files != {k: v['sha256'] for k, v in m['files'].items()}: bad('the files differ from the manifest')
        extra = set(dirs) - set(m['dirs']) - {'cache'}  # restore creates cache/ itself
        if set(m['dirs']) - set(dirs) or (extra if strict_dirs else extra - {'sources/story/proposals', 'sources/story/versions', 'sources/story/events', 'sources/story'}): bad('the folders differ from the manifest')
    same(True)
    try: w = ws.Workspace(staging)
    except Exception as ex: bad(said(ex)[:300])
    if w.config['project_id'] != m['project_id']: bad('the project id differs')
    blocked, _ = upgrade.inspect(staging)
    if blocked: bad('; '.join(blocked[:3])[:600])
    from .approvals import Approvals
    A = Approvals(w)
    for p in w.page_ids():
        try:
            for name, head, hist in (('selected', A.head, A.history), ('final', A.final_head, A.final_history)):
                hist(p); h = head(p)
                img = staging / name / f'{p}.png'; rec = staging / name / f'{p}_{"SELECTION" if name == "selected" else "FINAL"}_RECORD.md'
                if h['hash']:
                    want = A.version(p, h['version_id'])[0]['identity']['composite_sha256'] if name == 'selected' else A.final_event(p, h['hash'])['selected_copy_sha256']
                    if not rec.is_file() or h['hash'] not in rec.read_text(encoding='utf-8'): bad(f'{p}: the {name.upper()} record does not name its decision')
                    if not img.is_file() or upgrade.sha(img).upper() != want.upper(): bad(f'{p}: the {name.upper()} copy does not match its decision')
        except BackupError: raise
        except Exception as ex: bad(f'{p}: {said(ex)[:300]}')
    same(False)


# ---- import ----------------------------------------------------------------------------------------------------------
def import_folder(src, home, folder=None, keep_both=False):
    """Bring a comic folder from elsewhere into the home folder as a new, checked copy. The original is only read."""
    src = Path(src)
    need((src / 'sandwich-project.json').is_file(), 'PROJECT_NOT_FOUND', f'"{src.name}" is not a Sandwich Studio comic.', 'Name the folder that holds sandwich-project.json.')
    home = Path(home)
    need(home.is_dir() and not is_link(home), 'HOME_NOT_FOUND', f'the home folder "{home}" does not exist.', 'Name an existing folder.')
    src, home = src.resolve(), home.resolve()
    if src.parent == home and is_comic_folder_name(src.name):
        f = facts_of(src); return {'imported': False, 'opened': src.name, 'path': str(src), 'project_id': f['project_id'], 'name': f['name'], 'note': 'This comic is already in the home folder. It is opened, not copied.'}
    tmp = home / f'.import-{secrets.token_hex(8)}.zip'
    try:
        made = make(src, tmp, _read_only=True)
        r = restore(tmp, home, folder, keep_both)
    finally:
        if tmp.parent == home and tmp.is_file() and not is_link(tmp): tmp.unlink()  # only the ZIP this call made
    return {'imported': True, **r, 'source_files': made['files'], 'note': 'A new, checked copy in the home folder. The original folder was only read.'}


# ---- command line ----------------------------------------------------------------------------------------------------
def register(sub):
    b = sub.add_parser('backup', help='back up a comic into one ZIP file, check one, or restore one into a new folder').add_subparsers(dest='sub', required=True)
    x = b.add_parser('make', help='write a backup ZIP (reads the project only)'); x.add_argument('--project', required=True); x.add_argument('--to', help='the ZIP file to write (default: "Sandwich backups" in the home folder)')
    x = b.add_parser('inspect', help='what a backup holds, after every safety check (extracts nothing)'); x.add_argument('--file', required=True); x.add_argument('--home', help='also name what would collide in this home folder')
    x = b.add_parser('restore', help='restore a backup into a new folder (never merges, never overwrites)'); x.add_argument('--file', required=True); x.add_argument('--home', required=True); x.add_argument('--folder'); x.add_argument('--keep-both', action='store_true')
    x = sub.add_parser('import', help='copy a comic folder from elsewhere into the home folder (the original is only read)'); x.add_argument('--from', dest='source', required=True); x.add_argument('--home', required=True); x.add_argument('--folder'); x.add_argument('--keep-both', action='store_true')


def execute(a):
    if a.cmd == 'import': return import_folder(a.source, a.home, a.folder, a.keep_both)
    if a.sub == 'make': return make(a.project, a.to)
    if a.sub == 'inspect': return inspect(a.file, a.home)
    if a.sub == 'restore': return restore(a.file, a.home, a.folder, a.keep_both)
    raise BackupError('UNKNOWN_COMMAND: see --help. Nothing was changed.')


def run(a):
    """Print one JSON object on success (exit code 0) or one `sandwich-studio <command>: CODE: ...` line (exit code 2)."""
    from . import problems
    try: out = execute(a)
    except Exception as ex:
        print(f'sandwich-studio {a.cmd}: {problems.explain(ex)}', file=sys.stderr); return 2
    print(json.dumps(out, indent=1, ensure_ascii=False, default=str)); return 0
