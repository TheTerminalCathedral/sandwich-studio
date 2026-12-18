"""Source-based, side-by-side upgrade of the program (UPGRADE.md). Standard library only, no network, no elevation.

Every version lives in its own folder; nothing is installed over an existing version and no old version is removed.
`preflight`, `verify`, `verify-package`, `status` and `version` only read. `snapshot` and `restore` only create a new
folder. `select` and `rollback` only write ACTIVE_STUDIO.json in the home folder (the folder that holds the installed
versions), and only with the confirmation the HUMAN types. No command stops a process, deletes anything or writes into
a project (the snapshot holds the project's own writer lock while it copies).
The typed confirmation is a safeguard against accidents, not proof of who typed it."""
import contextlib, hashlib, http.client, json, os, re, shutil, sys, time
from pathlib import Path
from sandwich_lettering.english import said
from sandwich_lettering import draft_store, export_store, safe_files
from . import problems
from . import workspace as ws
from .version import VERSION, GENERATED, identity, is_link, walk

ACTIVE = 'ACTIVE_STUDIO.json'
SNAP_SCHEMA = 'SANDWICH_PROJECT_SNAPSHOT/v1'
DERIVED = re.compile(r'^(cache/.*|pages/[A-Z0-9_]+/(FACE_CATALOG\.json|SERVICE_SESSION\.json|draft/WRITER\.lock))$')  # rewritten at every start; not project content
NOTE = 'SANDWICH-STUDIO.md'


FOLDER = re.compile(r'^[A-Za-z0-9](?:[A-Za-z0-9_ .()-]*[A-Za-z0-9_)])?$')  # one plain folder name


class UpgradeError(ValueError):
    pass


def need(ok, code):
    if not ok: raise UpgradeError(code)


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def vkey(v):
    m = re.match(r'^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$', v or ''); need(m is not None, 'VERSION_NOT_READABLE')
    pre = m.group(4); parts = tuple((0, int(x), '') if x.isdigit() else (1, 0, x) for x in pre.split('.')) if pre else ()
    return tuple(int(m.group(i)) for i in (1, 2, 3)), pre is None, parts


def confirm_phrase(v): return f'SWITCH TO {v}'
def rollback_phrase(v): return f'SWITCH BACK TO {v}'


def atomic_json(p, v):
    safe_files.put(p, json.dumps(v, indent=1).encode('utf-8'))


# ---- read-only project inspection ---------------------------------------------------------------------------------
def content(project):
    """({rel: sha256}, [dirs], [links]) of the project's own content."""
    project = Path(project); files, links, dirs = {}, [], []
    for rel, link in walk(project):
        if link: links.append(rel)
        elif not DERIVED.match(rel): files[rel] = sha(project / rel)
    for d, dn, _ in os.walk(project):
        dn[:] = [x for x in dn if not is_link(Path(d) / x)]
        dirs += [(Path(d) / x).relative_to(project).as_posix() for x in dn]
    return files, sorted(dirs), links


def writers(project):
    """Who could be writing this project right now. Nothing is created, started or stopped by this check."""
    lock = Path(project) / 'cache' / 'STUDIO_WRITER.lock'
    return (['STUDIO_OR_COMMAND_RUNNING: a Sandwich Studio or an authoring command has this project open'] if draft_store.held(lock, 0) else []) + editors(project)


def editors(project):
    """Lettering editors on this project: by their page lock (0.2 and later) and by where one last listened (0.1)."""
    out = [f'LETTERING_EDITOR_RUNNING: page {l.parent.parent.name} is open in a lettering editor' for l in sorted((Path(project) / 'pages').glob('*/draft/' + draft_store.LOCK)) if draft_store.held(l)]
    try: pid = json.loads((Path(project) / 'sandwich-project.json').read_text(encoding='utf-8'))['project_id']
    except (OSError, ValueError, KeyError): return out
    seen = set()
    for s in sorted((Path(project) / 'pages').glob('*/SERVICE_SESSION.json')):  # where the page's editor last listened
        try: m = re.match(r'^http://127\.0\.0\.1:(\d{1,5})/$', json.loads(s.read_text(encoding='utf-8'))['url']); port = int(m.group(1))
        except (OSError, ValueError, KeyError, AttributeError, TypeError): continue
        if port in seen: continue
        seen.add(port)
        try:
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=4)
            try: c.connect()
            except OSError: continue  # nothing listens there (Windows needs about two seconds to say so)
            c.request('GET', '/api/health', headers={'Host': f'127.0.0.1:{port}'}); r = c.getresponse(); body = r.read(); c.close()
            h = json.loads(body) if r.status == 200 else {}
            if h.get('project_id') == pid and 'identity' not in h:  # a Studio names itself; an editor does not
                 out.append(f'LETTERING_EDITOR_RUNNING: an editor for this project answers on local port {port}')
        except TimeoutError: out.append(f'LETTERING_EDITOR_MAY_BE_RUNNING: the port an editor last used ({port}) is open but does not answer')
        except (OSError, ValueError, http.client.HTTPException): pass
    return sorted(set(out))


def interrupted(project):
    """Steps that are really half done (leftovers that the product ignores are not listed)."""
    return [rel for rel, _ in walk(project) if re.match(r'^(reviews/[A-Z0-9_]+/(final/)?PROJECTION_PENDING\.json|pages/[A-Z0-9_]+/draft/commit\.next\.json|cache/PROJECT_COMMIT\.next\.json|pages/[A-Z0-9_]+/exports/\.(saving-[0-9A-F]{16}([0-9A-F]{48})?-[0-9a-f]{4,8}|previous-.*))$', re.sub(r'(/\.saving-[^/]*)/.*$', r'\1', rel)) or re.match(r'^pages/[A-Z0-9_]+/exports/\.previous-', rel)]


def font_renewals(project, install):
    """Pages whose font qualification was made by other program code than this installation's."""
    lett = Path(install) / 'sandwich_lettering'; want = {'engine_sha256': 'expressive.py', 'geometry_engine_sha256': 'engine.py', 'qualification_script_sha256': 'qualify_faces.py'}
    now = {k: sha(lett / f).upper() for k, f in want.items()}; out = []
    for r in sorted((Path(project) / 'pages').glob('*/BOLD_FACE_QUALIFICATION.json')):
        try: faces = json.loads(r.read_text(encoding='utf-8')).get('faces', {}).values()
        except (OSError, ValueError): out.append(r.parent.name); continue
        if any(f.get(k) != v for f in faces for k, v in now.items()): out.append(r.parent.name)
    return out


def inspect(project):
    """Problems that must be settled before an upgrade, and the project's decisions. Reads only."""
    blocked, facts = [], {}; project = Path(project).resolve()
    try: w = ws.Workspace(project)
    except Exception as ex: return [f'PROJECT_NOT_READABLE: {said(ex)}'], facts
    facts.update(project_id=w.config['project_id'], project_schema=w.config['schema'], studio_schema=w.studio['schema'], pages=w.page_ids(), decisions={})
    _, _, links = content(project)
    if links: blocked.append('PROJECT_CONTAINS_LINKS: ' + ', '.join(links[:5]))
    inter = interrupted(project)
    if inter: blocked.append('INTERRUPTED_WRITE: open the project once with its current version, close it, and run preflight again (' + ', '.join(inter[:5]) + ')')
    for k in ('style', 'font'):
        b = w.config['lettering'][k]; f = project / b['path']
        if not f.is_file() or sha(f).upper() != b['sha256']: blocked.append(f'STALE_SOURCE: lettering {k} does not match its binding')
    try:
        if w.story()['state'] != 'CURRENT': blocked.append('STALE_SOURCE: the story scene or page plan does not match its binding')
        if any(m['state'] != 'CURRENT' for m in w.masters()['masters']): blocked.append('STALE_SOURCE: a character reference does not match its binding')
    except Exception as ex: blocked.append(f'STORY_OR_MASTERS_NOT_READABLE: {said(ex)}')
    from .approvals import Approvals
    A = Approvals(w)
    for p in w.page_ids():
        try:
            pg = w.page(p)
            if not draft_store.aligned(w.page_dir(p) / 'draft') and draft_store.completed(w.page_dir(p) / 'draft') is None: blocked.append(f'DRAFT_HISTORY_INCOMPLETE: {p}: the revision history does not lead to the current draft (an earlier crash); restore a backup or the last snapshot')
            if not pg['artwork']['current']: blocked.append(f'STALE_SOURCE: {p}: the artwork does not match its binding')
            bad = [r['state_hash'][:12] for r in pg['saved_revisions'] if not r['verified']]
            if bad: blocked.append(f'SAVED_REVISION_INCONSISTENT: {p}: ' + ', '.join(bad))
            hd, fh = A.head(p), A.final_head(p); A.history(p); A.final_history(p)  # these read; they never run recovery
            facts['decisions'][p] = {'draft': pg['lettering']['head'] and pg['lettering']['head']['hash'], 'selected': hd['status'], 'selected_event': hd['hash'], 'final': fh['status'], 'final_event': fh['hash']}
        except Exception as ex: blocked.append(f'PAGE_NOT_READABLE: {p}: {said(ex)}')
    return blocked, facts


def locks(install):
    out = {}
    try: out.update({m.group(1).lower(): m.group(2) for m in re.finditer(r'^([A-Za-z0-9_.-]+)==([^ ;\\]+)', (Path(install) / 'requirements.txt').read_text(encoding='utf-8'), re.M)})
    except OSError: out['requirements.txt'] = 'MISSING'
    try: out.update({k: v.get('version') for k, v in json.loads((Path(install) / 'package-lock.json').read_text(encoding='utf-8'))['packages'].items() if k})
    except (OSError, ValueError, KeyError): out['package-lock.json'] = 'MISSING'
    return out


def nested(a, b): a, b = Path(a).resolve(), Path(b).resolve(); return a == b or a.is_relative_to(b) or b.is_relative_to(a)


SNAPSHOT_LIMIT = 250  # copy_verified refuses a path of this length or longer


def snapshot_room(p, rels, to=None):
    """Read-only (issue #48): how long a snapshot folder path of this project may be, and whether `to` fits. The longest
    path inside the project is counted, never shown, so no nested name of a comic reaches a report."""
    deepest = max([len(r) for r in rels] + [0]); room = SNAPSHOT_LIMIT - 1 - deepest - len('.incomplete') - len(os.sep + 'project' + os.sep)
    out = {'snapshot_folder_max_characters': room}
    if to is not None:
        t = Path(to).resolve(); over = len(str(t)) - room; out['snapshot_folder'] = t.name
        if t.exists(): out['snapshot_problem'] = 'SNAPSHOT_DESTINATION_EXISTS: choose a new folder name'
        elif over > 0:
            free = next((t.parent / f'{p.name[:8]}-snap{n}' for n in range(1, 100) if not (t.parent / f'{p.name[:8]}-snap{n}').exists() and len(str(t.parent / f'{p.name[:8]}-snap{n}')) <= room), None)
            out['snapshot_problem'] = f'SNAPSHOT_PATH_TOO_LONG: the snapshot folder path is {over} character(s) too long for the deepest file of this comic' + (f'; for example use "{free.name}" in the same folder' if free else '; use a folder closer to the drive root')
    return out


def preflight(old, projects, new=None, ignore_own_lease=False, snapshots=None):
    """Read-only. overall: READY or BLOCKED, with every reason and everything that would change. With `snapshots` (one per
    project, in the same order), the planned snapshot folders are checked too, as the snapshot itself would check them."""
    new = Path(new or ws.PRODUCT_ROOT).resolve(); old = Path(old).resolve(); blocked, warnings = [], []
    ni, oi = identity(new), identity(old) if old.is_dir() else {'version': None, 'identity': None, 'verified': False, 'problems': ['FOLDER_MISSING'], 'extra_files': []}
    if not ni['verified']: blocked.append('NEW_VERSION_NOT_VERIFIED: ' + '; '.join(ni['problems'][:3]))
    if oi['version'] is None: blocked.append('OLD_INSTALLATION_NOT_FOUND')
    else:
        try:
            if vkey(ni['version']) <= vkey(oi['version']): blocked.append(f"TARGET_IS_NOT_NEWER: installed {oi['version']}, target {ni['version']}")
        except UpgradeError as ex: blocked.append(said(ex))
        if not oi['verified']: blocked.append('OLD_VERSION_NOT_VERIFIED: going back to it could not be checked; move files that are not part of it elsewhere, or unpack that version again in a new folder: ' + '; '.join(oi['problems'][:3]))
    if nested(old, new): blocked.append('INSTALLATIONS_OVERLAP: the new version needs its own folder next to the old one')
    if old.is_dir():
        inside = [rel for rel, _ in walk(old, GENERATED) if rel.split('/')[-1] == 'sandwich-project.json' and not rel.startswith('examples/')]
        if inside: blocked.append('PROJECT_INSIDE_OLD_INSTALLATION: move these project folders out of the program folder first: ' + ', '.join(x.rsplit('/', 1)[0] for x in inside))
        other = [x for x in oi['extra_files'] if x not in inside]
        if other: warnings.append(f'{len(other)} file(s) in the old installation are not part of its release and are left where they are: ' + ', '.join(other[:8]))
    need(projects, 'PROJECT_REQUIRED'); out = []; snapshots = list(snapshots or []); need(not snapshots or len(snapshots) == len(projects), 'SNAPSHOT_PER_PROJECT: give one --snapshot for every --project, in the same order')
    for k, p in enumerate(projects):
        p = Path(p).resolve(); b = [x for root, name in ((old, 'old'), (new, 'new')) if nested(p, root) for x in [f'PROJECT_INSIDE_PRODUCT: the project and the {name} installation overlap']]
        if not (p / 'sandwich-project.json').is_file(): b.append('PROJECT_NOT_FOUND'); out.append({'project': p.name, 'blocked': b}); blocked += b; continue
        b += [i for i in writers(p) if not (ignore_own_lease and i.startswith('STUDIO_OR_COMMAND_RUNNING'))]; x, facts = inspect(p); b += x; listed = list(walk(p)); size = sum((p / f).stat().st_size for f, l in listed if not l)
        free = shutil.disk_usage(p).free
        if free < size * 1.2 + 1e9: warnings.append(f'{p.name}: little free disk space for a snapshot ({size / 1e6:.0f} MB needed)')
        room = snapshot_room(p, [f for f, _ in listed], snapshots[k] if snapshots else None)
        if room.get('snapshot_problem'): b.append(room['snapshot_problem'])
        out.append({'project': p.name, **facts, 'bytes': size, **room, 'font_qualification_renewal_needed': font_renewals(p, new), 'blocked': b}); blocked += [f'{p.name}: {i}' for i in b]
    given = {Path(p).resolve() for p in projects}; home = old.parent
    try: rest = sorted(d.name for d in home.iterdir() if d.is_dir() and not d.is_symlink() and d.resolve() not in given and (d / 'sandwich-project.json').is_file())
    except OSError: rest = []
    if rest: warnings.append(f'COMICS_NOT_LISTED: {len(rest)} other comic(s) in this home folder: ' + ', '.join(rest[:12]) + '. After the switch they open only with the new version. Add --project (and --snapshot) for each, so that each is checked, saved and verified too (issue #71).')
    a, c = locks(old) if old.is_dir() else {}, locks(new)
    deps = sorted(f'{k}: {a.get(k) or "-"} -> {c.get(k) or "-"}' for k in set(a) | set(c) if a.get(k) != c.get(k))
    return {'overall': 'BLOCKED' if blocked else 'READY', 'blocked': blocked, 'warnings': warnings, 'installed': {k: oi[k] for k in ('version', 'identity', 'verified')},
            'target': {k: ni[k] for k in ('version', 'identity', 'verified')}, 'dependency_changes': deps, 'projects': out, 'comics_not_listed': rest,
            'will_change': ['ACTIVE_STUDIO.json in the home folder will name the target version (only with "upgrade select" and the typed confirmation)'],
            'will_not_change': ['the old installation', 'any project file: stories, artwork, revisions, SELECTED and FINAL stay as they are'],
            'confirmation_phrase': confirm_phrase(ni['version']), 'note': 'Read-only check. Nothing was changed, installed, downloaded or stopped.'}


# ---- snapshot / verify / restore -------------------------------------------------------------------------------------
@contextlib.contextmanager
def lease(project):
    from . import server
    w = ws.Workspace(project); server.take_writer_lease(w)
    try: yield ws.Workspace(project)  # as it stands after recovery
    finally:
        if server.LEASE: server.LEASE.close(); server.LEASE = None


def publish(work, to):
    for i in range(20):  # a virus scanner may hold a fresh folder for a moment
        try: return os.replace(work, to)
        except PermissionError:
            need(i < 19, 'FOLDER_IS_HELD_BY_ANOTHER_PROGRAM: ' + work.name + ' is complete but could not be renamed; try again with another name'); time.sleep(.5)


def new_folder(to, *never):
    to = Path(to).resolve(); need(not to.exists(), 'DESTINATION_EXISTS: choose a new folder'); need(to.parent.is_dir(), 'DESTINATION_PARENT_MISSING')
    for x in never: need(not nested(to, x), 'DESTINATION_OVERLAPS: choose a folder outside the project and the program')
    for a in to.parents: need(not (a / 'sandwich-project.json').is_file() and not (a / 'sandwich_studio' / 'server.py').is_file(), 'DESTINATION_OVERLAPS: choose a folder outside every project and program')
    return to


def safe_rel(x): return isinstance(x, str) and x != '' and not x.startswith('/') and '\\' not in x and ':' not in x and not {'..', '.', ''} & set(x.split('/'))


def copy_verified(src, dst, files, dirs):
    need(max([len(str(dst / r)) for r in [*files, *dirs]] + [0]) < 250, 'DESTINATION_PATH_TOO_LONG: choose a shorter folder')
    for d in dirs: (dst / d).mkdir(parents=True, exist_ok=True)
    for rel, h in files.items():
        (dst / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src / rel, dst / rel); need(sha(dst / rel) == h, 'COPY_MISMATCH: ' + rel)


def snapshot(project, to):
    project = Path(project).resolve(); to = new_folder(to, project, ws.PRODUCT_ROOT); w0 = writers(project); need(not w0, w0[0] if w0 else '')
    need(not interrupted(project), 'INTERRUPTED_WRITE: open the project once with its current version, close it, and try again')
    with lease(project) as w:
        files, dirs, links = content(project); need(not links, 'PROJECT_CONTAINS_LINKS: ' + ', '.join(links[:5]))
        work = to.with_name(to.name + '.incomplete'); need(not work.exists(), 'INCOMPLETE_SNAPSHOT_EXISTS: ' + work.name); (work / 'project').mkdir(parents=True)
        copy_verified(project, work / 'project', files, dirs); need(content(project)[0] == files and not editors(project), 'PROJECT_CHANGED_DURING_SNAPSHOT')
        m = {'schema': SNAP_SCHEMA, 'project_id': w.config['project_id'], 'made_by_version': VERSION, 'created_utc': time.time(), 'files': files, 'dirs': dirs, 'excluded': 'cache/ contents, FACE_CATALOG.json and SERVICE_SESSION.json (rewritten at every start)'}
        m['digest'] = ws.digest({'files': files, 'dirs': dirs, 'project_id': m['project_id']}); atomic_json(work / 'SNAPSHOT.json', m); publish(work, to)
    return {'snapshot': to.name, 'project_id': m['project_id'], 'files': len(files), 'digest': m['digest']}


def read_snapshot(s):
    s = Path(s).resolve(); need((s / 'SNAPSHOT.json').is_file(), 'SNAPSHOT_NOT_FOUND'); m = json.loads((s / 'SNAPSHOT.json').read_text(encoding='utf-8'))
    need(m.get('schema') == SNAP_SCHEMA and ws.digest({'files': m['files'], 'dirs': m['dirs'], 'project_id': m['project_id']}) == m['digest'], 'SNAPSHOT_CORRUPT'); need(all(safe_rel(x) for x in [*m['files'], *m['dirs']]), 'SNAPSHOT_CORRUPT: unsafe path')
    files, dirs, links = content(s / 'project'); need(files == m['files'] and not links, 'SNAPSHOT_CORRUPT: files differ from SNAPSHOT.json'); return s, m


MEANING = {'IDENTICAL': 'Nothing in the project differs from the snapshot.',
           'EXPECTED_PROJECT_CONTENT_CHANGE': 'The project has new work or new decisions since the snapshot, and everything from the snapshot is still there. This is normal after using the Studio.',
           'RECOVERABLE_INCOMPLETE_TRANSACTION': 'A save or another step was interrupted and has not been settled yet. Everything in the snapshot is still there. This result does not decide anything.',
           'UNEXPECTED_APPLICATION_CHANGE': 'The project is fine, but the program folder differs from its release. Unpack the program again in a new folder; your comic is not affected.',
           'INTEGRITY_OR_MIGRATION_FAILURE': 'Something from the snapshot is missing, altered or inconsistent. Do not continue. Your snapshot can be restored into a new folder (UPGRADE.md section 5).'}
NEXT = {'IDENTICAL': 'Nothing to do.', 'EXPECTED_PROJECT_CONTENT_CHANGE': 'Nothing to do.',
        'RECOVERABLE_INCOMPLETE_TRANSACTION': 'Open the project in the Studio once and close it; it settles interrupted steps. If an incomplete preview is listed, save a preview of that page again. Then verify again.',
        'UNEXPECTED_APPLICATION_CHANGE': 'Unpack and install the program again in a new folder and use that one.',
        'INTEGRITY_OR_MIGRATION_FAILURE': 'Stop working in this project. Keep this folder as it is and restore the snapshot into a new folder.'}
CHECKED = ['every file in the snapshot', 'draft histories, replayed step by step', 'saved previews against their receipts', 'SELECTED and FINAL copies and records against their decisions',
           'story, characters, work orders, what agents asked you to decide, and the agent journal', 'the program folder against its release']
SAFE = {'IDENTICAL': 'yes', 'EXPECTED_PROJECT_CONTENT_CHANGE': 'yes', 'RECOVERABLE_INCOMPLETE_TRANSACTION': 'yes: everything in the snapshot is intact', 'UNEXPECTED_APPLICATION_CHANGE': 'yes: only the program differs',
        'INTEGRITY_OR_MIGRATION_FAILURE': 'not certain: do not continue in this folder'}
RECOVERY = {'RECOVERABLE_INCOMPLETE_TRANSACTION': 'yes', 'UNEXPECTED_APPLICATION_CHANGE': 'yes: from the release file', 'INTEGRITY_OR_MIGRATION_FAILURE': 'yes: from the snapshot, into a new folder'}


def explained(overall): return {'overall': overall, 'meaning': MEANING[overall], 'checked': CHECKED, 'project_is_safe': SAFE[overall], 'recovery_is_possible': RECOVERY.get(overall, 'not needed'), 'next_step': NEXT[overall]}


class Unsettled:
    """What an interrupted step left in the project that the next start settles, page by page. Reads only."""
    def __init__(self, project, snap):
        self.project, self.snap, self.pending, self.draft = project, snap, [], {}
        for d in sorted((project / 'pages').glob('*/draft')):
            if (d / 'commit.next.json').is_file():
                try:
                    head, hist, known = draft_store.settled(d)
                    if known == 'REFUSED': continue
                    self.draft[d.parent.name] = (head, hist); self.pending.append({'file': d.relative_to(project).as_posix() + '/commit.next.json', 'kind': 'INTERRUPTED_EDIT'})
                except (FileNotFoundError, ValueError, KeyError, TypeError, RecursionError): pass  # (a file that is held: no verdict) not recoverable: the ordinary checks report it
        for e in sorted((project / 'pages').glob('*/exports')):
            self.pending += [{'file': f'{e.relative_to(project).as_posix()}/{n}', 'kind': 'INTERRUPTED_SAVE'} for n in export_store.unfinished(e)]
            for h in export_store.hashes(e):
                if not export_store.complete(export_store.locate(e, h), h) and not self.was_complete(e.parent.name, h): self.pending.append({'file': f'{e.relative_to(project).as_posix()}/{h}', 'kind': 'INCOMPLETE_PREVIEW'})
        from . import project_init
        self.commit = {}; self.refused = []; state, why, old = project_init.pending(project); c = 'cache/PROJECT_COMMIT.next.json'  # a file that is held raises OSError: no verdict
        if state in ('UNDO', 'DONE'): self.pending.append({'file': c, 'kind': 'INTERRUPTED_PROJECT_CHANGE'})
        if state == 'REFUSED': self.refused.append({'file': c, 'kind': 'PENDING_CHANGE_NOT_AUTHENTIC', 'why': why})
        if old is not None: self.commit = {json.loads((project / 'sandwich-project.json').read_bytes())['studio']['masters']['path']: old}  # the committed catalog, which the next start puts back
        for rel in ['assets/IMPORTS.jsonl', 'reviews/agent-actions/journal.jsonl', *(h.relative_to(project).as_posix() for h in sorted((project / 'pages').glob('*/draft/history.jsonl')) if h.parents[1].name not in self.draft)]:
            f = project / rel
            if f.is_file() and len(draft_store.whole(f.read_bytes())) < len(f.read_bytes()): self.pending.append({'file': rel, 'kind': 'INTERRUPTED_JOURNAL_LINE'})
        self.copies = {}
        for j in sorted((project / 'reviews').glob('*/PROJECTION_PENDING.json')) + sorted((project / 'reviews').glob('*/final/PROJECTION_PENDING.json')):
            final = j.parent.name == 'final'; page = j.parents[1].name if final else j.parent.name
            try: ok = self.copy_step(j, page, final)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError): ok = None
            if ok is not None: self.pending.append({'file': j.relative_to(project).as_posix(), 'kind': 'INTERRUPTED_DECISION_COPY'}); self.copies[(page, 'final' if final else 'selected')] = ok
    def decided(self, head, page, final, folder):
        """The picture a decision names: from the review version or the FINAL event itself, never from the interrupted step."""
        if not head.get('hash'): return None
        ev = json.loads((folder / 'events' / f"{head['hash']}.json").read_text(encoding='utf-8'))
        if ws.digest(ev) != head['hash']: return None
        if final: return ev['selected_copy_sha256'].upper()
        v = json.loads((self.project / f"reviews/{page}/versions/{head['version_id']}/VERSION.json").read_text(encoding='utf-8'))['identity']; return v['composite_sha256'].upper() if ws.digest(v) == head['version_id'] == ev['version_id'] else None
    def copy_step(self, j, page, final):
        """The SELECTED or FINAL copy files that an interrupted decision was writing, if recovery leaves exactly the old or
        exactly the new state: {file: allowed hashes}. Anything else is not excused."""
        q = json.loads(j.read_text(encoding='utf-8')); cur = j.parent / 'CURRENT.json'; none = {'revision': 0, 'hash': None, 'status': 'NO_FINAL' if final else 'NO_DECISIONS', 'version_id': None}; head = json.loads(cur.read_text(encoding='utf-8')) if cur.is_file() else none
        from .approvals import Approvals
        Approvals(ws.Workspace(self.project)).step(page, final)  # what recovery itself accepts
        area = 'final' if final else 'selected'; png = f'{area}/{page}.png'; names = {png, f'{area}/{page}_{"FINAL" if final else "SELECTION"}_RECORD.md'}; snap_cur = self.snap / cur.relative_to(self.project)
        if q['target_hashes'].get(png, '').upper() != self.decided(q['new_head'], page, final, j.parent) or q['backups'].get(png) and sha(j.parent / q['backups'][png]).upper() != self.decided(q['old_head'], page, final, j.parent): return None
        if set(q['target_hashes']) != names or set(q['backups']) | set(q['absent_targets']) != names: return None
        want = {}
        for n in names:
            f = self.project / n; here = sha(f).upper() if f.is_file() else None; new = q['target_hashes'][n].upper()
            if head['hash'] == q['new_head']['hash']:
                if here != new: return None
                continue
            if head != q['old_head']: return None
            if n in q['backups']:
                b = j.parent / q['backups'][n]; old = sha(b).upper(); known = self.snap / n
                if not b.resolve().is_relative_to(j.parent.resolve()) or here not in (old, new): return None
                if (json.loads(snap_cur.read_text(encoding='utf-8')) if snap_cur.is_file() else none) == head and (not known.is_file() or sha(known).upper() != old): return None
            elif here not in (None, new): return None
            want[n] = True
        return want
    def was_complete(self, page, h): return export_store.complete(export_store.locate(self.snap / 'pages' / page / 'exports', h), h) is not None
    def head(self, page): return self.draft[page][0] if page in self.draft else json.loads((self.project / f'pages/{page}/draft/head.json').read_text(encoding='utf-8'))
    def history(self, page):
        if page in self.draft: return self.draft[page][1]
        p = self.project / f'pages/{page}/draft/history.jsonl'; return p.read_bytes() if p.is_file() else b''
    def project_files(self):
        """The character catalog as the committed project binds it, when a change of it was interrupted."""
        return self.commit


def refused(project):
    from . import project_init
    return project_init.refused(project)


def verify(project, snap):
    """What differs from the snapshot, in three kinds a creator can act on: expected project content, an unexpected
    change of the program, or an integrity failure."""
    project = Path(project).resolve(); s, m = read_snapshot(snap); now, _, links = content(project); work, bad = [], []; old = m['files']
    try: cfg = json.loads((project / 'sandwich-project.json').read_text(encoding='utf-8')); assert isinstance(cfg['project_id'], str) and isinstance(cfg['pages'], dict) and isinstance(cfg['studio'], dict) and isinstance(cfg['studio']['masters']['path'], str)
    except PermissionError: raise  # held by another program: no verdict
    except Exception: return {**explained('INTEGRITY_OR_MIGRATION_FAILURE'), 'identical': False, 'unsettled': [], 'integrity_failures': [{'file': 'sandwich-project.json', 'kind': 'MISSING_OR_UNREADABLE'}], 'problems': ['PROJECT_NOT_READABLE'], 'application_problems': [], 'expected_changes': [], 'decisions': {}, 'unchanged_files': 0, 'snapshot_files': len(old)}
    need(cfg['project_id'] == m['project_id'], 'SNAPSHOT_IS_OF_ANOTHER_PROJECT')
    bad += [{'file': x, 'kind': 'LINK_ADDED'} for x in links]; un = Unsettled(project, s / 'project'); coming = un.project_files()
    bad += un.refused
    def before(rel): return (s / 'project' / rel).read_bytes()
    def text_now(rel): return un.history(rel.split('/')[1]) if re.match(r'^pages/[A-Z0-9_]+/draft/history\.jsonl$', rel) else (project / rel).read_bytes()
    whole = draft_store.whole
    try: used = set(json.loads(before('sandwich-project.json'))['pages'])
    except (OSError, ValueError, KeyError, TypeError): used = {x.split('/')[1] for x in old if x.startswith('pages/')}
    def set_aside(rel, pid, h): tail = rel.split('/', 2)[2]; return any(v == h and k.startswith(f'pages/.incomplete-{pid}-') and k.split('/', 2)[2] == tail for k, v in now.items())
    def steps_before(page):  # a page's history, with the first line that 0.3.2 may have set aside
        d = s / 'project/pages' / page / 'draft'; b = draft_store.completed(d); return b if b is not None else whole((d / 'history.jsonl').read_bytes()) if (d / 'history.jsonl').is_file() else b''
    def steps_now(page):
        b = None if page in un.draft else draft_store.completed(project / 'pages' / page / 'draft'); return whole(un.history(page)) if b is None else b
    def grew_page(page): return steps_now(page).startswith(steps_before(page))
    def grew(rel): return rel not in old or whole(text_now(rel)).startswith(whole(before(rel)))
    def masters_now(): return coming.get(cfg['studio']['masters']['path']) or (project / cfg['studio']['masters']['path']).read_bytes()
    def config_ok():
        a = json.loads(before('sandwich-project.json')); return set(a) == set(cfg) and set(a['studio']) <= set(cfg['studio']) <= set(a['studio']) | {'content_language'} and hashlib.sha256(masters_now()).hexdigest().upper() == cfg['studio']['masters']['sha256'].upper() and a['lettering'] == cfg['lettering'] and all(cfg['pages'].get(k) == v for k, v in a['pages'].items()) and all(cfg['studio'].get(k) == v for k, v in a['studio'].items() if k not in ('masters', 'content_language'))
    def replayed(rel, a, z):
        """The new head is exactly what the new history steps make of the old one, and every step can be undone."""
        page = rel.split('/')[1]; text = steps_now(page).decode('utf-8'); head, undo, redo, rev = a['hash'], list(a['undo']), list(a['redo']), a['revision']
        for line in text[len(steps_before(page).decode('utf-8')):].split(chr(10)):
            if not line: continue
            x = json.loads(line); op = x['operation'] if isinstance(x['operation'], str) else x['operation']['operation']
            if op == 'UNDO' and isinstance(x['operation'], str): redo.append(head); new = undo.pop()
            elif op == 'REDO' and isinstance(x['operation'], str): undo.append(head); new = redo.pop()
            else: undo.append(head); redo = []; new = x['new_hash']
            if x['base_hash'] != head or new != x['new_hash']: return False
            head = new; rev += 1
        return (head, undo, redo, rev) == (z['hash'], z['undo'], z['redo'], z['revision']) and all((project / rel[:-9] / 'snapshots' / f'{h}.json').is_file() for h in undo + redo + [head])
    def moved(rel):
        m = re.match(r'^(selected|final)/([A-Z0-9_]+?)(\.png|_(SELECTION|FINAL)_RECORD\.md)$', rel)
        if not m: return True
        cur = f'reviews/{m.group(2)}/' + ('CURRENT.json' if m.group(1) == 'selected' else 'final/CURRENT.json')  # a copy or record changes only together with its decision, and a record names it
        return now.get(cur) != old.get(cur) and (rel.endswith('.png') or json.loads((project / cur).read_text(encoding='utf-8'))['hash'] in (project / rel).read_text(encoding='utf-8'))
    def resaved(rel):
        _, pg, _, st, _ = rel.split('/'); d = f'pages/{pg}/exports/{st}/'
        if not un.was_complete(pg, st): return True  # it was unfinished in the snapshot, so it never counted; what it is now is checked as a preview of its own
        same = all(now.get(d + x) == old.get(d + x) for x in ('REVIEW.png', 'COMPOSITE_400DPI.png', 'LETTERING_400DPI.png', 'lettering.svg'))
        redrawn = (project / (d + 'RECEIPT.json')).is_file() and json.loads(before(d + 'RECEIPT.json'))['raster_script_sha256'] != json.loads((project / (d + 'RECEIPT.json')).read_text(encoding='utf-8'))['raster_script_sha256'] == sha(ws.PRODUCT_ROOT / 'sandwich_lettering/raster.cjs').upper()  # saved again with a corrected renderer
        return (same or redrawn and all(now.get(d + x) == old.get(d + x) for x in ('LETTERING_400DPI.png', 'lettering.svg'))) and all(c['ok'] for c in ws.Workspace(project).saved_revision(pg, st)['checks'])
    def masters_ok(rel):
        a, b = json.loads(before(rel))['masters'], json.loads(masters_now())['masters']; return all(k in b and all(x in b[k]['assets'] for x in v['assets']) and {x: y for x, y in b[k].items() if x != 'assets'} == {x: y for x, y in v.items() if x != 'assets'} for k, v in a.items())
    for rel, h in old.items():
        if rel not in now:
            left = re.match(r'^(sources/story/(proposals|versions)|(reviews/)?work-orders(/[^/]+)?)/\.incoming-|^assets/(art|masters)/\.[0-9A-Fa-f]+\.incoming$|^(reviews|selected|final|sources/story)/.*\.pending$|^reviews/[A-Z0-9_]+/versions/[0-9A-F]{64}\.staging/|^pages/[A-Z0-9_]+/draft/(head\.next\.json|commit\.next\.json(\.tmp)?|snapshots/[0-9A-F]{64}\.json\.tmp)$', rel)  # what an interrupted write left behind is cleaned at the next write
            m = re.match(r'^pages/([A-Z0-9_]+)/', rel)
            if m and m.group(1) not in used and set_aside(rel, m.group(1), h): work.append({'file': rel, 'kind': 'INTERRUPTED_PAGE_CREATION_SET_ASIDE'}); continue
            m = re.match(r'^pages/([A-Z0-9_]+)/exports/([0-9A-F]{64})/([^/]+)$', rel); e = project / 'pages' / m.group(1) / 'exports' if m else None
            if m and not un.was_complete(m.group(1), m.group(2)): work.append({'file': rel, 'kind': 'UNFINISHED_PREVIEW_REMOVED'}); continue
            if m and not (e / m.group(2)).exists() and (export_store.locate(e, m.group(2)) / m.group(3)).is_file() and sha(export_store.locate(e, m.group(2)) / m.group(3)) == h: continue  # waiting to be put back after an interrupted save
            if re.match(r'^pages/[A-Z0-9_]+/exports/\.saving-', rel): left = True
            m = re.match(r'^pages/([A-Z0-9_]+)/exports/(\.previous-[^/]+)/([^/]+)$', rel)
            if m: left = any(k.startswith(f'pages/{m.group(1)}/exports/') and k.endswith('/' + m.group(3)) and v == h for k, v in now.items()) or not export_store.complete(s / 'project/pages' / m.group(1) / 'exports' / m.group(2))  # put back or kept elsewhere; a complete one is never just gone
            (work if left else bad).append({'file': rel, 'kind': 'INTERRUPTED_LEFTOVER_CLEANED' if left else 'MISSING'}); continue
        if now[rel] == h: continue
        page = re.match(r'^(pages/[A-Z0-9_]+)/', rel); kind = None
        if page and page.group(1)[6:] not in used and set_aside(rel, page.group(1)[6:], h): work.append({'file': rel, 'kind': 'INTERRUPTED_PAGE_CREATION_REPLACED'}); continue
        try:
            if re.match(r'^(pages/[A-Z0-9_]+/draft/history\.jsonl|assets/IMPORTS\.jsonl|reviews/agent-actions/journal\.jsonl)$', rel): kind = 'JOURNAL_APPENDED' if (grew_page(rel.split('/')[1]) if rel.startswith('pages/') else grew(rel)) else None
            elif re.match(r'^pages/[A-Z0-9_]+/draft/head\.json$', rel): a, z, last = json.loads(before(rel)), un.head(rel.split('/')[1]), json.loads(steps_now(rel.split('/')[1]).decode('utf-8').rstrip(chr(10)).split(chr(10))[-1]); kind = 'DRAFT_HEAD_MOVED' if set(z) == set(a) and z['status'] == a['status'] and z['revision'] > a['revision'] and z['hash'] == last['new_hash'] and (steps_before(rel.split('/')[1]) or a['revision'] == 0) and grew_page(rel.split('/')[1]) and replayed(rel, a, z) else None
            elif rel.endswith('/BOLD_FACE_QUALIFICATION.json') and page: kind = 'FONT_QUALIFICATION_RENEWED' if any(now[x] == h for x in now if x.startswith(rel[:-5] + '.superseded-')) and set(json.loads((project / rel).read_text(encoding='utf-8'))) == set(json.loads(before(rel))) else None
            elif re.match(r'^pages/[A-Z0-9_]+/exports/[0-9A-F]{64}/[A-Za-z0-9_]+\.(json|png|svg)$', rel): kind = 'PREVIEW_SAVED_AGAIN' if resaved(rel) else None
            elif re.match(r'^reviews/[A-Z0-9_]+/(final/)?CURRENT\.json$', rel) or re.match(r'^(selected|final)/[A-Z0-9_]+(\.png|_(SELECTION|FINAL)_RECORD\.md)$', rel) or rel == 'sources/story/CURRENT.json': kind = 'DECISION_MOVED_ON' if moved(rel) else None  # and checked against its history below
            elif rel == 'sandwich-project.json': kind = 'PROJECT_CONFIGURATION_EXTENDED' if config_ok() else None
            elif rel == cfg['studio']['masters']['path']: kind = 'CHARACTERS_EXTENDED' if masters_ok(rel) else None
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, AssertionError): kind = None
        (work if kind else bad).append({'file': rel, 'kind': kind or 'CHANGED'})
    for rel in sorted(set(now) - set(old)):
        m = re.match(r'^pages/[A-Z0-9_]+/draft/snapshots/([0-9A-F]{64})\.json$', rel)
        if m:
            try: good = ws.digest(json.loads((project / rel).read_text(encoding='utf-8'))) == m.group(1)
            except ValueError: good = False
            if not good: bad.append({'file': rel, 'kind': 'NAME_DOES_NOT_MATCH_CONTENT'}); continue
        m = re.match(r'^pages/([A-Z0-9_]+)/draft/history\.jsonl$', rel)
        if m and not grew_page(m.group(1)): bad.append({'file': rel, 'kind': 'CHANGED'}); continue
        m = re.match(r'^assets/art/([0-9A-F]{64})\.[a-z]+$', rel)
        if m and now[rel].upper() != m.group(1): bad.append({'file': rel, 'kind': 'NAME_DOES_NOT_MATCH_CONTENT'}); continue
        work.append({'file': rel, 'kind': 'DECISION_OR_WORK_ORDER_RECORD' if re.match(r'^(selected|final|reviews|sources/story/(versions|events)|work-orders)/', rel) else 'NEW'})
    ROOT_FILES = ('sandwich-project.json', 'AGENTS.md', NOTE)  # other files in the top folder are the creator's own
    OWN = re.compile(r'^(sources|assets|pages|reviews|selected|final|work-orders|cache)/')
    for x in [x for x in bad if (x['file'] not in ROOT_FILES and not OWN.match(x['file']) or x['file'].rsplit('/', 1)[-1].lower() in ('thumbs.db', 'desktop.ini')) and x['kind'] in ('MISSING', 'CHANGED')]: bad.remove(x); work.append({'file': x['file'], 'kind': 'OTHER_FILE'})
    problems, facts = inspect(project); problems += history_problems(project, s / 'project', coming)
    def unsettled_only(x):
        m = re.match(r'^(DRAFT_HISTORY_INCOMPLETE|SAVED_REVISION_INCONSISTENT): ([A-Z0-9_]+): (.*)$', x)
        if x.startswith('INTERRUPTED_WRITE'): return all(any(f == p['file'] or f.startswith(p['file'] + '/') for p in un.pending) for f in interrupted(project))  # each one by itself
        if m and m.group(1) == 'DRAFT_HISTORY_INCOMPLETE':
            if m.group(2) not in un.draft: return False
            head, hist = un.draft[m.group(2)]; rec = [json.loads(q) for q in hist.decode('utf-8').split(chr(10)) if q]; return len(rec) == head['revision'] and (not rec or rec[-1]['new_hash'] == head['hash'])
        if m: return all(any(p['kind'] == 'INCOMPLETE_PREVIEW' and p['file'].startswith(f'pages/{m.group(2)}/exports/{q.strip()}') for p in un.pending) for q in m.group(3).split(','))
        m = re.match(r'^(SELECTED|FINAL)_(COPY_ALTERED|RECORD_ALTERED|COPY_WITHOUT_A_DECISION): ([A-Z0-9_]+)$', x)
        if m: return (m.group(3), m.group(1).lower()) in un.copies
        return x.startswith(('CHARACTERS_NOT_BOUND', 'STALE_SOURCE: a character')) and cfg['studio']['masters']['path'] in coming
    excused = {n for v in un.copies.values() for n in v}; bad = [x for x in bad if x['file'] not in excused]
    problems = [x for x in problems if not unsettled_only(x)]
    def as_before(x): pre = x['file'] + '/'; return x['kind'] == 'INTERRUPTED_JOURNAL_LINE' and now.get(x['file']) == old.get(x['file']) or x['kind'] in ('INTERRUPTED_SAVE', 'INCOMPLETE_PREVIEW') and {k: v for k, v in now.items() if k.startswith(pre)} == {k: v for k, v in old.items() if k.startswith(pre)}
    pending = [x for x in un.pending if not as_before(x)]; known = [dict(x, note='already there in the snapshot') for x in un.pending if as_before(x)]
    prog = identity(ws.PRODUCT_ROOT); app = [] if prog['verified'] or prog['identity'] is None else prog['problems']
    overall = 'INTEGRITY_OR_MIGRATION_FAILURE' if bad or problems else 'UNEXPECTED_APPLICATION_CHANGE' if app else 'RECOVERABLE_INCOMPLETE_TRANSACTION' if pending else 'EXPECTED_PROJECT_CONTENT_CHANGE' if work else 'IDENTICAL'
    return {**explained(overall), 'unsettled': (pending + known)[:100], 'identical': not (bad or work or problems or pending), 'integrity_failures': bad[:200], 'problems': problems, 'application_problems': app, 'expected_changes': work[:200],
            'decisions': facts.get('decisions', {}), 'refused_pending_changes': refused(project), 'unchanged_files': sum(now.get(r) == h for r, h in old.items()), 'snapshot_files': len(old)}


def verify_quiet(project, snap):
    """verify while a Studio may be writing: an answer counts only when the project stood still while it was made."""
    for _ in range(6):
        try:
            a = content(project)[0]; v = verify(project, snap)
            if content(project)[0] == a and (v['overall'] != 'INTEGRITY_OR_MIGRATION_FAILURE' or (time.sleep(1), content(project)[0] == a)[1]): return v
        except OSError: pass
        time.sleep(1)
    raise UpgradeError('PROJECT_IN_USE: the project keeps changing; close the Studio and try again')


def history_problems(project, snap_project, coming=None):
    """Decision histories must contain the snapshot's decisions, and the SELECTED / FINAL copies must match them."""
    from .approvals import Approvals
    from . import actions, story, work_orders
    out = []
    try: w, o = ws.Workspace(project), None; A = Approvals(w)
    except Exception as ex: return [f'PROJECT_NOT_READABLE: {said(ex)}']
    for p in w.page_ids():
        try:
            for name, head, hist in (('selected', A.head, A.history), ('final', A.final_head, A.final_history)):
                cur = snap_project / 'reviews' / p / ('CURRENT.json' if name == 'selected' else 'final/CURRENT.json'); chain = {e['event_hash'] for e in hist(p)}
                if cur.is_file() and json.loads(cur.read_text(encoding='utf-8'))['hash'] not in chain: out.append(f'DECISION_HISTORY_LOST: {p} {name}')
                h = head(p); img = project / name / f'{p}.png'; rec = project / name / f'{p}_{"SELECTION" if name == "selected" else "FINAL"}_RECORD.md'
                if h['hash'] and (not rec.is_file() or h['hash'] not in rec.read_text(encoding='utf-8')): out.append(f'{name.upper()}_RECORD_ALTERED: {p}')
                if not h['hash'] and (img.exists() or rec.exists()): out.append(f'{name.upper()}_COPY_WITHOUT_A_DECISION: {p}')
                if h['hash']:
                    want = A.version(p, h['version_id'])[0]['identity']['composite_sha256'] if name == 'selected' else A.final_event(p, h['hash'])['selected_copy_sha256']
                    if not img.is_file() or sha(img).upper() != want: out.append(f'{name.upper()}_COPY_ALTERED: {p}')
        except Exception as ex: out.append(f'DECISIONS_NOT_READABLE: {p}: {said(ex)}')
        try: A.versions(p)
        except Exception as ex: out.append(f'REVIEW_VERSIONS_NOT_READABLE: {p}: {said(ex)}')
    try:
        if not w.masters()['catalog']['current']: out.append('CHARACTERS_NOT_BOUND: the character catalog was changed outside the product')
    except Exception as ex: out.append(f'CHARACTERS_NOT_READABLE: {said(ex)}')
    try:
        f = project / 'assets/IMPORTS.jsonl'
        for x in draft_store.lines(f):
            if not (isinstance(x, dict) and any('sha256' in k for k in x)): out.append('IMPORT_LOG_LINE_NOT_VALID'); break
    except ValueError: out.append('IMPORT_LOG_LINE_NOT_VALID')
    from . import decisions
    out += [f'DECISION_REQUEST_DAMAGED: {x["request"]["id"]}' for x in decisions.Decisions(w, A).list() if x['state'] == 'DAMAGED']
    try:
        O = work_orders.Orders(w)
        out += [f'WORK_ORDER_NOT_READABLE: {x["id"]}: {x["problem"]}' for x in O.list().get('unreadable', [])]
    except Exception as ex: out.append(f'WORK_ORDERS_NOT_READABLE: {said(ex)}')
    try:
        if (project / 'sources/story/events').is_dir():
            st = story.Store(project); st.events(); c = st.current(); oc = snap_project / 'sources/story/CURRENT.json'
            if oc.is_file():
                want = json.loads(oc.read_text(encoding='utf-8'))['version_id']; seen = set(); v = c and c['version_id']
                while v and v not in seen: seen.add(v); v = st.version(v)['confirmation']['previous_version']
                if want not in seen: out.append('STORY_HISTORY_LOST')
        actions.journal(w)
    except Exception as ex: out.append(f'STORY_OR_JOURNAL_NOT_READABLE: {said(ex)}')
    return out


def restore(snap, to):
    s, m = read_snapshot(snap); to = new_folder(to, s, ws.PRODUCT_ROOT); work = to.with_name(to.name + '.incomplete'); need(not work.exists(), 'INCOMPLETE_RESTORE_EXISTS: ' + work.name); work.mkdir()
    copy_verified(s / 'project', work, m['files'], m['dirs']); (work / 'cache').mkdir(exist_ok=True); publish(work, to)
    return {'restored_to': to.name, 'project_id': m['project_id'], 'files': len(m['files']), 'note': 'A new folder. The original project was not touched.'}


# ---- active version ---------------------------------------------------------------------------------------------------
def read_active(home):
    p = Path(home) / ACTIVE
    if not p.is_file(): return None
    try: a = json.loads(p.read_text(encoding='utf-8')); need(a['schema'] == 'SANDWICH_ACTIVE_STUDIO/v1' and all(FOLDER.match(x['folder']) for x in (a['active'], a['previous'])), 'x'); return a
    except (ValueError, KeyError, TypeError): raise UpgradeError('ACTIVE_STUDIO_FILE_DAMAGED: nothing was changed')


def entry(install):
    i = identity(install); return {'folder': Path(install).name, 'version': i['version'], 'identity': i['identity']}


def child(home, install): return Path(install).resolve().parent == Path(home).resolve()


def select(home, old, projects, snaps, expect, confirm):
    home = Path(home).resolve(); new = ws.PRODUCT_ROOT; old = Path(old).resolve(); ni = identity(new)
    need(ni['verified'] and expect.lower() == ni['identity'], 'NEW_VERSION_IDENTITY_MISMATCH: expected identity and this installation differ')
    need(FOLDER.match(new.name) and FOLDER.match(old.name), 'FOLDER_NAME_UNSUPPORTED: program folder names use A-Z, digits, space and . ( ) - _')
    need(child(home, new) and child(home, old), 'HOME_MUST_HOLD_BOTH_VERSIONS: put both program folders directly in the home folder')
    need(len(projects) == len(snaps), 'ONE_SNAPSHOT_PER_PROJECT_REQUIRED')
    cur = read_active(home); need(cur is None or cur['active']['folder'] == old.name, 'ACTIVE_VERSION_IS_ANOTHER_FOLDER: use --from with the version that is active now')
    pf = preflight(old, projects); need(pf['overall'] == 'READY', 'PREFLIGHT_BLOCKED: ' + '; '.join(pf['blocked'][:3]))
    for p, s in zip(projects, snaps):
        v = verify(p, s); need(v['overall'] == 'IDENTICAL' and v['identical'], f'SNAPSHOT_NOT_CURRENT: make a new snapshot of {Path(p).name}')
    from . import doctor
    d = doctor.run(); need(d['overall'] == 'READY', 'NEW_VERSION_NOT_READY: ' + ', '.join(d['blocking']))
    need(confirm == confirm_phrase(ni['version']), 'CONFIRMATION_REQUIRED: the HUMAN must type exactly: ' + confirm_phrase(ni['version']))
    e = entry(new); prev = entry(old)
    a = {'schema': 'SANDWICH_ACTIVE_STUDIO/v1', 'active': e, 'previous': prev, 'history': ((cur or {}).get('history') or []) + [{'at_utc': time.time(), 'action': 'SELECT', 'from': prev, 'to': e}]}
    atomic_json(home / ACTIVE, a)
    return {'active': e, 'previous': prev, 'font_qualification_renewal_needed': {x['project']: x['font_qualification_renewal_needed'] for x in pf['projects'] if x['font_qualification_renewal_needed']},
            'next': 'Run "upgrade verify" for every project, then start the Studio from this version.'}


def rollback(home, confirm):
    home = Path(home).resolve(); cur = read_active(home); need(cur is not None and cur.get('previous'), 'NO_PREVIOUS_VERSION_RECORDED'); prev = cur['previous']
    need(isinstance(prev.get('folder'), str) and child(home, home / prev['folder']), 'ACTIVE_STUDIO_FILE_DAMAGED: nothing was changed')
    i = identity(home / prev['folder']); need(i['version'] == prev['version'] and vkey(prev['version']) < vkey(cur['active']['version']), 'NOT_AN_OLDER_VERSION: to go to a newer version, use "upgrade select" from it')
    need(i['verified'] and i['identity'] == prev['identity'], 'PREVIOUS_VERSION_NOT_INTACT: ' + '; '.join(i['problems'][:2]))
    need(confirm == rollback_phrase(prev['version']), 'CONFIRMATION_REQUIRED: the HUMAN must type exactly: ' + rollback_phrase(prev['version']))
    atomic_json(home / ACTIVE, {'schema': 'SANDWICH_ACTIVE_STUDIO/v1', 'active': prev, 'previous': cur['active'], 'history': cur['history'] + [{'at_utc': time.time(), 'action': 'ROLLBACK', 'from': cur['active'], 'to': prev}]})
    return {'active': prev, 'previous': cur['active'], 'note': 'Only the program selection changed. Work done with the newer version stays in the project; UPGRADE.md says what an older version can read.'}


def status(home):
    a = read_active(home); need(a is not None, 'NO_ACTIVE_VERSION_RECORDED'); i = identity(Path(home) / a['active']['folder'])
    return {'active': a['active'], 'previous': a.get('previous'), 'active_verified': i['verified'] and i['identity'] == a['active']['identity'], 'problems': i['problems']}


def discover_sessions(home):
    """Find running Sandwich Studios and lettering editors across recognized comics in home (reads only)."""
    home = Path(home).resolve()
    need(home.is_dir(), 'HOME_NOT_FOUND')
    sessions, blockers = [], []
    for child in sorted(home.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or is_link(child): continue
        cfg_path = child / 'sandwich-project.json'
        if not cfg_path.is_file() or is_link(cfg_path): continue
        try: cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
        except (OSError, ValueError): continue
        pid = cfg.get('project_id')
        if not isinstance(pid, str) or not pid: continue
        display = pid
        try: display = json.loads((child / 'STUDIO_PROJECT.json').read_text(encoding='utf-8')).get('display_name') or pid
        except (OSError, ValueError): pass
        w = writers(child)
        ch_path = child / 'cache' / 'AGENT_CHANNEL.json'
        live = None
        if ch_path.is_file() and not is_link(ch_path):
            try:
                ch = json.loads(ch_path.read_text(encoding='utf-8'))
                port, token = int(ch['port']), str(ch['token'])
                c = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
                try:
                    c.request('GET', '/api/status', headers={'Host': f'127.0.0.1:{port}'})
                    r = c.getresponse(); raw = r.read()
                finally: c.close()
                if r.status == 200:
                    st = json.loads(raw)
                    if st.get('project_id') == pid:
                        reasons = []
                        if st.get('dirty_tab'): reasons.append('unsaved edits in browser tab' + (f" ({', '.join(st['dirty_views'])})" if st.get('dirty_views') else ''))
                        if int(st.get('active_tasks') or 0) > 0: reasons.append(f"{st['active_tasks']} active task(s)")
                        if st.get('closing'): reasons.append('already closing')
                        live = {
                            'project': str(child), 'folder': child.name, 'project_id': pid, 'display_name': st.get('display_name') or display,
                            'port': port, 'token': token, 'editor_open': bool(st.get('editor_open')), 'editor_page': st.get('editor_page'),
                            'dirty_tab': bool(st.get('dirty_tab')), 'dirty_views': st.get('dirty_views') or [],
                            'active_tasks': int(st.get('active_tasks') or 0), 'eligible': not reasons, 'refuse_reasons': reasons,
                        }
            except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
                pass
        if live:
            sessions.append(live)
        elif w:
            blockers.append({'project': str(child), 'folder': child.name, 'project_id': pid, 'display_name': display, 'reasons': w})
    return {'home': str(home), 'sessions': sessions, 'standalone_blockers': blockers}


def close_studios(home, ask=None):
    """Close eligible running Sandwich Studios in home gracefully after one explicit HUMAN desktop confirmation.
    Never switches versions, never force-kills processes, never clears writer locks, and refuses dirty or busy sessions."""
    from sandwich_lettering import native
    found = discover_sessions(home)
    sessions, blockers = found['sessions'], found['standalone_blockers']
    eligible = [s for s in sessions if s['eligible']]
    refused = [{k: v for k, v in s.items() if k != 'token'} | {'reason': '; '.join(s['refuse_reasons'])} for s in sessions if not s['eligible']]
    for b in blockers:
        refused.append({'project': b['project'], 'folder': b['folder'], 'project_id': b['project_id'], 'display_name': b['display_name'], 'reason': '; '.join(b['reasons'])})
    if not sessions and not blockers:
        return {'home': found['home'], 'confirmed': False, 'closed': [], 'refused': [], 'still_blocking': [], 'note': 'No running Sandwich Studio sessions found in this home.'}
    lines = ['Close these Sandwich Studio sessions for upgrade?', 'This only closes the listed Studios; it does not switch versions.', '']
    for s in eligible:
        ed = f" (lettering editor open on {s['editor_page']})" if s['editor_open'] else ''
        lines.append(f"Will close: {native.plain(s['display_name'], 120)} ({s['project_id']}) on port {s['port']}{ed}")
    for r in refused:
        lines.append(f"Will NOT close (needs attention): {native.plain(r['display_name'], 120)} ({r['project_id']}) — {native.plain(r['reason'], 200)}")
    lines += ['', f"Home: {native.plain(found['home'], 240)}"]
    closed = []
    confirmed = False
    if eligible:
        (ask or native.confirm)(lines)
        confirmed = True
        for s in eligible:
            pub = {k: v for k, v in s.items() if k != 'token'}
            try:
                c = http.client.HTTPConnection('127.0.0.1', s['port'], timeout=6)
                try:
                    c.request('POST', '/agent/upgrade-close', b'{}', {'Host': f"127.0.0.1:{s['port']}", 'X-Agent': s['token'], 'Content-Type': 'application/json', 'Content-Length': '2'})
                    r = c.getresponse(); raw = r.read()
                finally: c.close()
                ans = json.loads(raw) if raw else {}
                if r.status == 200 and ans.get('closed'):
                    deadline = time.time() + 6.0
                    while time.time() < deadline and writers(Path(s['project'])):
                        time.sleep(0.15)
                    closed.append(pub)
                else:
                    refused.append(pub | {'reason': ans.get('error') or f'HTTP_{r.status}'})
            except (OSError, ValueError, http.client.HTTPException) as ex:
                refused.append(pub | {'reason': problems.explain(ex)})
    still = []
    for s in sessions:
        w = writers(Path(s['project']))
        if w: still.append({'project': s['project'], 'folder': s['folder'], 'project_id': s['project_id'], 'display_name': s['display_name'], 'reasons': w})
    for b in blockers:
        w = writers(Path(b['project']))
        if w: still.append({'project': b['project'], 'folder': b['folder'], 'project_id': b['project_id'], 'display_name': b['display_name'], 'reasons': w})
    return {'home': found['home'], 'confirmed': confirmed, 'closed': closed, 'refused': refused, 'still_blocking': still}


# ---- project note -----------------------------------------------------------------------------------------------------
def note_text(pid, project=None):
    near = project is not None and Path(project).resolve().parent == ws.PRODUCT_ROOT.parent; hint = f'   Otherwise, when this project was made, it was `..\\{ws.PRODUCT_ROOT.name}`.\n' if near and FOLDER.match(ws.PRODUCT_ROOT.name) else ''
    return f'''# This folder is a Sandwich Studio project ({pid})

It holds one creator's comic. The program is installed somewhere else.

For Codex or another agent that was started in this folder:

1. Ask the HUMAN for the Sandwich Studio program folder if you do not know it. Do not search the computer.
   If `ACTIVE_STUDIO.json` is in the folder that holds this one, the program folder is the one it names as `active`, in that same folder.
{hint}2. Read `AGENTS.md` and `AGENT-ACTIONS.md` in that program folder before doing anything here. They are not read
   automatically from this folder. For an upgrade of the program, read `UPGRADE.md` there.
3. Stay in this folder. Start with:
   `powershell -ExecutionPolicy Bypass -File "<program folder>\\scripts\\studio.ps1" --connection <code> status`
   The code is in the message the HUMAN pasted (Studio: Connect AI Assistant). Without it you can only see which comic this is.
   Do what the HUMAN asks with `studio.ps1 run <operation>` (`studio.ps1 list` shows them). An operation that
   changes something also needs `project_id={pid}` and `"instruction=<the HUMAN's words>"`; a read needs neither. If it says
   `WRONG_PROJECT`, `CONNECTION_...` or `WRONG_START_FOLDER`, stop and tell the HUMAN. Never look for another project.
4. Change this project only through those operations or the documented product commands. Never edit, move or delete
   files here by hand.
5. The HUMAN alone appoints a story, authorizes and accepts work orders, and decides SELECTED and FINAL, in the Studio
   browser. Never do these for them.
'''


def project_note(project, create_agents=False):
    w = ws.Workspace(project); p = w.root / NOTE; out = {'project_id': w.config['project_id'], 'created': [], 'kept': []}; body = note_text(w.config['project_id'], w.root)
    jobs = [(p, body)] + ([(w.root / 'AGENTS.md', body)] if create_agents else [])
    for path, t in jobs:
        try:
            with open(path, 'x', encoding='utf-8') as f: f.write(t)
            out['created'].append(path.name)
        except FileExistsError: out['kept'].append(path.name)
    out['next'] = 'If this project has its own AGENTS.md, the HUMAN can add one line to it: "Read SANDWICH-STUDIO.md in this folder first." An existing file is never changed.'; return out


def run(a):
    if a.cmd == 'version':
        root = Path(a.install).resolve() if a.install else ws.PRODUCT_ROOT; return identity(root)
    if a.cmd == 'project-note': return project_note(a.project, a.create_agents)
    if a.sub == 'verify-package':
        i = identity(a.package); need(i['verified'], 'PACKAGE_NOT_VERIFIED: ' + '; '.join(i['problems'][:3])); need(a.expect_identity.lower() == i['identity'], 'PACKAGE_IDENTITY_MISMATCH'); need(not i['extra_files'], 'PACKAGE_HAS_UNLISTED_FILES: ' + ', '.join(i['extra_files'][:5]))
        return {'verified': True, 'version': i['version'], 'identity': i['identity']}
    if a.sub == 'preflight': return preflight(a.old, a.project, snapshots=a.snapshot)
    if a.sub == 'snapshot': return snapshot(a.project, a.to)
    if a.sub == 'verify':
        try: return verify(a.project, a.snapshot)
        except OSError as ex: raise UpgradeError('PROJECT_IN_USE: no verdict, because a file cannot be read now. ' + problems.explain(ex))
    if a.sub == 'restore': return restore(a.snapshot, a.to)
    if a.sub == 'select': return select(a.home, a.old, a.project, a.snapshot, a.expect_identity, a.confirm)
    if a.sub == 'rollback': return rollback(a.home, a.confirm)
    if a.sub == 'status': return status(a.home)
    if a.sub == 'close-studios': return close_studios(a.home)
    raise UpgradeError('UNKNOWN_COMMAND')
