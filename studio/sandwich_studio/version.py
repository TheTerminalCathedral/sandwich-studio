"""The one place that names this product version. `identity()` verifies an installed or unpacked release against its
DISTRIBUTION_MANIFEST.json (a release without this file, like 0.1.0, is named by package.json plus the manifest).
Integrity only: matching files prove the copy is complete and unchanged, not who published it. Compare the identity
with the one you were given by a source you trust. A changed copy cannot be trusted to check itself: check the ZIP first."""
import hashlib, importlib.util, json, marshal, re, sys
from pathlib import Path

VERSION = '0.5.0-beta.2'
MANIFEST = 'DISTRIBUTION_MANIFEST.json'
GENERATED = frozenset({'.venv', 'node_modules'})
REL = re.compile(r'^[A-Za-z0-9_.@+-]+(/[A-Za-z0-9_.@+-]+)*$')


def is_link(p): return p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction())


CODE = re.compile(r'\.(py|pyw|pyd|pyc|pyo|pth|dll|exe|js|cjs|mjs|ps1|bat|cmd)$', re.I)


def walk(root, skip=frozenset()):
    """[(posix-relative path, is_link)] of everything under root except directories; links are never followed. `skip`
    names folders directly under root."""
    root = Path(root); out = []
    def rec(d):
        for p in sorted(d.iterdir()):
            if d == root and p.name in skip: continue
            if is_link(p): out.append((p.relative_to(root).as_posix(), True))
            elif p.is_dir(): rec(p)
            else: out.append((p.relative_to(root).as_posix(), False))
    rec(root); return out


def cache_of_listed(install, rel, known):
    """Ordinary bytecode cache of a listed source: either Python would ignore it, or it is what the source compiles to."""
    m = re.match(r'^(?:(.*)/)?__pycache__/([A-Za-z0-9_]+)\.cpython-(\d+)(?:\.opt-(\d))?\.pyc$', rel)
    if not m: return False
    src = (m.group(1) + '/' if m.group(1) else '') + m.group(2) + '.py'
    if src not in known: return False
    try:
        b = (Path(install) / rel).read_bytes()
        if len(b) < 16 or int.from_bytes(b[4:8], 'little') != 0: return False
        if m.group(3) != f'{sys.version_info[0]}{sys.version_info[1]}' or b[:4] != importlib.util.MAGIC_NUMBER: return True
        p = Path(install) / src; st = p.stat()
        if int.from_bytes(b[8:12], 'little') != int(st.st_mtime) & 0xFFFFFFFF or int.from_bytes(b[12:16], 'little') != st.st_size & 0xFFFFFFFF: return True
        code = marshal.loads(b[16:]); return code == compile(p.read_bytes(), code.co_filename, 'exec', dont_inherit=True, optimize=int(m.group(4) or 0))
    except (OSError, ValueError, EOFError, TypeError, AttributeError, SyntaxError): return False


def identity(install):
    """{'version', 'identity', 'verified', 'problems', 'extra_files'} for one product folder. Reads only."""
    install = Path(install); problems = []; extra = []; ident = None; ver = None
    try: ver = json.loads((install / 'package.json').read_text(encoding='utf-8')).get('version')
    except (OSError, ValueError): problems.append('PACKAGE_JSON_UNREADABLE')
    mp = install / MANIFEST
    if not mp.is_file():
        return {'version': ver, 'identity': None, 'verified': False, 'problems': problems + ['MANIFEST_MISSING: not an unpacked release (a development copy cannot be verified)'], 'extra_files': []}
    try:
        m = json.loads(mp.read_text(encoding='utf-8')); files = m['files']; want = m['candidate_identity']['value']; lines = []
        for f in files:
            rel = f['path']
            if not (isinstance(rel, str) and REL.match(rel) and '..' not in rel.split('/')): problems.append('MANIFEST_PATH_INVALID'); continue
            p = install / rel
            if is_link(p) or not p.is_file(): problems.append('FILE_MISSING: ' + rel); continue
            b = p.read_bytes(); h = hashlib.sha256(b).hexdigest()
            if h != f['sha256'] or len(b) != f['bytes']: problems.append('FILE_CHANGED: ' + rel)
            lines.append(f'{rel}\t{len(b)}\t{h}\n')
        ident = hashlib.sha256(''.join(sorted(lines)).encode()).hexdigest()
        if ident != want: problems.append('IDENTITY_MISMATCH')
        known = {f['path'] for f in files} | {MANIFEST}
        extra = []
        for rel, link in walk(install, GENERATED):
            if rel in known: continue
            if cache_of_listed(install, rel, known) and not link: continue  # bytecode Python made from a listed file
            extra.append(rel)
            if link or CODE.search(rel) or rel.split('/')[0] in ('sandwich_studio', 'sandwich_lettering', 'scripts'): problems.append('UNEXPECTED_PROGRAM_FILE: ' + rel)  # it could run as part of the program
    except (KeyError, TypeError, ValueError, OSError) as ex: problems.append('MANIFEST_UNREADABLE: ' + type(ex).__name__)
    return {'version': ver, 'identity': ident, 'verified': not problems, 'problems': problems[:20], 'extra_files': extra}
