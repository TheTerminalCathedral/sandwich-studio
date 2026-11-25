"""Saved previews on disk: pages/<id>/exports/<state hash>/, each one complete or not there at all.

A save is drawn in a hidden staging folder, checked there, written through to the disk and only then moved into place.
The earlier preview stays where it is until that moment and is put back if the move fails. `recover` (call it only while
holding the page lock) settles what a crash left behind. Pure file operations; no engine, no network.

Hidden folders beside the previews:  .saving-*  an unfinished save (never counts, removed at the next start)
                                     .previous-*  the earlier preview during a move (put back if the move did not finish)
                                     .kept-*  an earlier complete preview that looked different; .damaged-*  one that was not complete"""
import hashlib, json, os, re, secrets, shutil, time
from pathlib import Path
from . import safe_files
from .english import said

IMAGES = ('REVIEW.png', 'COMPOSITE_400DPI.png', 'LETTERING_400DPI.png')
REQUIRED = IMAGES + ('lettering.svg', 'scene.json')
RECEIPT = 'RECEIPT.json'
PNG = b'\x89PNG\r\n\x1a\n'


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()


def named(h):
    """A state hash is the only name a preview may have: nothing else ever becomes part of a path."""
    return isinstance(h, str) and re.fullmatch(r'[0-9A-F]{64}', h) is not None


def receipt(d):
    """The receipt of a preview folder, or None when it is missing, cut off or not a receipt."""
    try: r = json.loads((Path(d) / RECEIPT).read_text(encoding='utf-8'))
    except (OSError, ValueError, RecursionError): return None
    return r if isinstance(r, dict) and isinstance(r.get('files'), dict) and named(r.get('state_hash')) else None


def complete(d, h=None, known=None):
    """The receipt if every file is there, whole and the one the receipt names; otherwise None."""
    d = Path(d); r = receipt(d)
    if r is None or (h is not None and r.get('state_hash') != h): return None
    try:
        for n in REQUIRED:
            if not isinstance(r['files'].get(n), str): return None
        for n, want in r['files'].items():
            if not isinstance(n, str) or '/' in n or '\\' in n or n.startswith('.') or not isinstance(want, str) or ((known or {}).get(n) or sha(d / n)).lower() != want.lower(): return None
        for n in IMAGES:
            with open(d / n, 'rb') as f: b = f.read(8); f.seek(-12, 2); end = f.read()
            if b != PNG or end[4:8] != b'IEND': return None
        return r if json.loads((d / 'scene.json').read_text(encoding='utf-8')).get('state_hash') == r.get('state_hash') else None
    except (OSError, ValueError, AttributeError, RecursionError): return None


def locate(exports, h):
    """Where the preview of this state is: its own folder, or the earlier one while (or after) a move was interrupted."""
    if not named(h): raise ValueError('PREVIEW_NAME_INVALID')
    d = Path(exports) / h
    if d.is_dir(): return d
    for q in newest(exports, h):
        if complete(q, h): return q
    return d


def hashes(exports):
    """Every state hash with a preview folder (also an earlier one waiting to be put back)."""
    exports = Path(exports); out = set()
    for x in (exports.iterdir() if exports.is_dir() else []):
        if not x.is_dir(): continue
        if len(x.name) == 64 and all(c in '0123456789ABCDEF' for c in x.name): out.add(x.name)
        elif x.name.startswith('.previous-'):
            r = receipt(x)
            if r and isinstance(r.get('state_hash'), str) and len(r['state_hash']) == 64: out.add(r['state_hash'])
    return sorted(out)


def saving(name): return re.fullmatch(r'\.saving-[0-9A-F]{16}([0-9A-F]{48})?-[0-9a-f]{4,8}', name) is not None


def unfinished(exports):
    """Leftovers that the next start settles."""
    exports = Path(exports); return sorted(x.name for x in exports.iterdir() if x.is_dir() and (saving(x.name) or x.name.startswith('.previous-'))) if exports.is_dir() else []


def linked(d): d = Path(d); return d.is_symlink() or (hasattr(d, 'is_junction') and d.is_junction())


def begin(exports, h):
    """A staging folder whose name is longer than the final one: whatever can be written here also fits in its place."""
    with safe_files.folder(exports): pass  # in its place
    d = Path(exports) / f'.saving-{h}-{secrets.token_hex(4)}'
    try: d.mkdir(parents=True); probe = d / 'COMPOSITE_400DPI.png'; probe.write_bytes(b'x'); probe.unlink()
    except OSError as ex:
        discard(d)
        if os.name == 'nt' and len(str(d)) > 230: raise ValueError('PROJECT_FOLDER_NAME_TOO_LONG: the preview was not saved because the folder names are too long for Windows. Your draft and any earlier preview are unchanged. Move the project to a folder with a shorter name.')
        raise ValueError('PREVIEW_NOT_SAVED: the preview folder cannot be written (' + said(ex) + '). Your draft and any earlier preview are unchanged.')
    return d


def newest(exports, h): return sorted(Path(exports).glob(f'.previous-{h[:16]}-*'), reverse=True)


def discard(d):
    """Remove an unfinished save. A file that another program holds is left for the next start; it never counts."""
    shutil.rmtree(d, ignore_errors=True)


def flush(d):
    for p in Path(d).iterdir():
        if p.is_file():
            with open(p, 'r+b') as f: os.fsync(f.fileno())


def move(a, b, why='because another program is using the earlier preview. Your draft and the earlier preview are unchanged. Close the image in that program and save again.', held=False):
    for i in range(20):  # a virus scanner or a viewer may hold a file for a moment
        try:
            if held: return os.rename(a, b)  # the caller has proved and holds the folder
            with safe_files.folder(Path(b).parent): return os.rename(a, b)
        except PermissionError:
            if i == 19: raise ValueError('PREVIEW_IS_OPEN_ELSEWHERE: the new preview was not saved ' + why)
            time.sleep(.25)


def settle(exports, h, aside):
    """The new preview is in place: what becomes of the earlier one."""
    now = Path(exports) / h; stamp = f'{h[:16]}-{time.time_ns()}'
    if complete(aside, h):
        if all(sha(aside / n) == sha(now / n) for n in IMAGES + ('lettering.svg',)): discard(aside)
        else: move(aside, Path(exports) / f'.kept-{stamp}')
    else: move(aside, Path(exports) / f'.damaged-{stamp}')


def commit(exports, h, staging):
    """Put a checked preview into place. On any failure the earlier preview is where it was."""
    exports = Path(exports); target = exports / h
    try: flush(staging)
    except OSError as ex: raise ValueError('PREVIEW_NOT_SAVED: the files could not be written to the disk (' + said(ex) + '). Your draft and any earlier preview are unchanged.')
    if not complete(staging, h): raise ValueError('PREVIEW_NOT_COMPLETE: the new preview was not saved. Your draft and any earlier preview are unchanged. Save again.')
    with safe_files.folder(exports): _commit(exports, h, staging, target)


def _commit(exports, h, staging, target):
    aside = None
    for q in newest(exports, h):  # from an earlier interruption: settled before another one can be made
        if target.exists(): settle(exports, h, q)
    if target.exists(): aside = exports / f'.previous-{h[:16]}-{time.time_ns():020d}'; move(target, aside, held=True)
    try:
        move(staging, target, 'because another program is using its new files. Your draft and any earlier preview are unchanged. Save again in a moment.', True)
        if not complete(target, h): move(target, staging, held=True); raise ValueError('PREVIEW_NOT_COMPLETE: the new preview could not be read back. Your draft and any earlier preview are unchanged. Save again.')
    except BaseException:
        if aside is not None and not target.exists():
            try: move(aside, target, held=True)
            except (OSError, ValueError): pass  # it stays where `locate` finds it and is put back at the next start
        raise
    if aside is not None:
        try: settle(exports, h, aside)
        except (OSError, ValueError): pass  # the next start does it


def recover(exports):
    """After a crash: put an earlier preview back if the new one did not arrive; drop unfinished saves."""
    exports = Path(exports); done = []
    if not exports.is_dir() or linked(exports): return done
    for q in sorted(exports.glob('.previous-*'), reverse=True):
        if linked(q): continue
        r = receipt(q); h = r.get('state_hash') if r else next((x.name for x in exports.iterdir() if named(x.name) and x.name.startswith(q.name[10:26])), None)
        try:
            if isinstance(h, str) and len(h) == 64 and not (exports / h).exists() and complete(q, h): move(q, exports / h); done.append('PUT_BACK')
            elif isinstance(h, str) and len(h) == 64 and complete(q, h) and (exports / h).exists() and not complete(exports / h, h):
                move(exports / h, exports / f'.damaged-{h[:16]}-{time.time_ns()}'); move(q, exports / h); done.append('PUT_BACK')
            elif isinstance(h, str) and (exports / h).exists(): settle(exports, h, q); done.append('SETTLED')
            else: move(q, exports / f'.damaged-{q.name[10:26]}-{time.time_ns()}'); done.append('SET_ASIDE')
        except (OSError, ValueError): pass  # in use now; it is settled at a later start
    for q in exports.glob('.saving-*'):
        if saving(q.name) and not linked(q): discard(q); done.append('DROPPED')
    return done
