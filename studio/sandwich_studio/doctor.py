"""`python -m sandwich_studio doctor [--project <folder>] [--port N]`: read-only setup diagnostics.

Statuses: READY, MISSING_PREREQUISITE, OPTIONAL_FEATURE_UNAVAILABLE, UNSUPPORTED_PLATFORM, PROJECT_INVALID,
CONFIGURATION_REQUIRED. Every check names the exact problem and one next step. It reads no credentials, makes no
network request and no paid call, does not look around the home folder, and changes nothing (the only writes are one
temporary file in the system temp folder and, with --project and only when the project's cache/ folder exists, one
test file there; both are removed at once. It never creates cache/ or any other folder."""
import importlib.metadata as md, json, os, platform, shutil, socket, subprocess, sys, tempfile
from pathlib import Path
from sandwich_lettering.english import said
from sandwich_lettering import safe_files
from .workspace import PRODUCT_ROOT

PINNED_PY = {'uharfbuzz': '0.52.0', 'fonttools': '4.60.1', 'pillow': '11.3.0'}
PINNED_NODE = {'sharp': '0.35.5', '@napi-rs/canvas': '0.1.100'}
NODE_MIN = (20, 9)


def check(name, status, detail, fix=None, required=True): return {'check': name, 'status': status, 'required': required, 'detail': detail, 'fix': fix}


def node_path():
    return shutil.which('node')


def run(project=None, port=47870):
    from .version import VERSION
    out = [check('Sandwich Studio version', 'READY', VERSION, required=False)]
    win = sys.platform == 'win32' and platform.machine().lower() in ('amd64', 'x86_64')
    out.append(check('platform', 'READY' if win else 'UNSUPPORTED_PLATFORM', f'{platform.system()} {platform.release()} {platform.machine()}',
                     None if win else 'Only Windows x64 is supported in this beta; other platforms are not tested and are reported as blocking.'))
    v = sys.version_info
    out.append(check('python', 'READY' if (v.major, v.minor) == (3, 12) else 'MISSING_PREREQUISITE', platform.python_version(), None if (v.major, v.minor) == (3, 12) else 'Install Python 3.12 (64-bit) and recreate .venv.'))
    in_venv = sys.prefix != sys.base_prefix and Path(sys.prefix).resolve().is_relative_to(PRODUCT_ROOT)
    out.append(check('product virtual environment', 'READY' if in_venv else 'CONFIGURATION_REQUIRED', sys.prefix if in_venv else 'not running from the product .venv',
                     None if in_venv else r'Run commands with .venv\Scripts\python from the product folder (see INSTALL-CODEX.md).'))
    for pkg, want in PINNED_PY.items():
        try: have = md.version(pkg)
        except md.PackageNotFoundError: have = None
        out.append(check(f'python package {pkg}', 'READY' if have == want else 'MISSING_PREREQUISITE', f'installed {have or "none"}, pinned {want}',
                         None if have == want else r'.venv\Scripts\python -m pip install --require-hashes -r requirements.txt'))
    node = node_path(); nv = None
    if node:
        try: nv = subprocess.run([node, '--version'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20).stdout.strip()
        except (OSError, subprocess.TimeoutExpired): nv = None
    ok_node = bool(nv) and tuple(int(x) for x in nv.lstrip('v').split('.')[:2]) >= NODE_MIN
    out.append(check('node.js', 'READY' if ok_node else 'MISSING_PREREQUISITE', nv or 'not found on PATH', None if ok_node else 'Install Node.js 20.9 or newer (LTS) and reopen the terminal.'))
    if ok_node:
        js = ("const r=(n)=>{try{const p=require.resolve(n+'/package.json',{paths:[process.cwd()]});return [require(p).version,p]}catch(e){try{const m=require.resolve(n,{paths:[process.cwd()]});"
              "let d=require('path').dirname(m);while(!require('fs').existsSync(require('path').join(d,'package.json')))d=require('path').dirname(d);return [require(require('path').join(d,'package.json')).version,d]}catch(e2){return [null,null]}}};"
              "console.log(JSON.stringify({sharp:r('sharp'),canvas:r('@napi-rs/canvas')}))")
        try: res = json.loads(subprocess.run([node, '-e', js], cwd=str(PRODUCT_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60).stdout)
        except Exception: res = {'sharp': [None, None], 'canvas': [None, None]}
        for key, pkg in (('sharp', 'sharp'), ('canvas', '@napi-rs/canvas')):
            ver, where = res[key]; local = bool(where) and Path(where).resolve().is_relative_to(PRODUCT_ROOT / 'node_modules')
            good = ver == PINNED_NODE[pkg] and local
            out.append(check(f'node package {pkg}', 'READY' if good else 'MISSING_PREREQUISITE', f'installed {ver or "none"} ({"product-local" if local else "not product-local"}), pinned {PINNED_NODE[pkg]}',
                             None if good else 'npm ci   (from the product folder)'))
        js2 = ("require('sharp')(Buffer.from('<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"40\" height=\"20\"><rect width=\"40\" height=\"20\" fill=\"#f00\"/></svg>'))"
               ".png().toBuffer().then(b=>console.log(b.length)).catch(e=>{console.error(String(e));process.exit(1)})")
        try: r = subprocess.run([node, '-e', js2], cwd=str(PRODUCT_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60); ok_r = r.returncode == 0 and int(r.stdout.strip() or 0) > 0
        except Exception: ok_r = False
        out.append(check('preview rendering (sharp/libvips)', 'READY' if ok_r else 'MISSING_PREREQUISITE', 'rendered a test image in memory' if ok_r else 'sharp could not render a test image', None if ok_r else 'npm ci, then run doctor again'))
    font_dir = PRODUCT_ROOT / 'examples' / 'synthetic-connected-project' / 'fonts' / 'comic-neue'
    fonts = all((font_dir / f).is_file() for f in ('ComicNeue-Regular.ttf', 'ComicNeue-Bold.ttf', 'OFL.txt'))
    out.append(check('bundled lettering font (Comic Neue, OFL-1.1)', 'READY' if fonts else 'MISSING_PREREQUISITE', str(font_dir.relative_to(PRODUCT_ROOT)), None if fonts else 'Reinstall the product from a clean copy.'))
    codex = shutil.which('codex')  # presence only: no CLI command is run
    out.append(check('codex CLI', 'READY' if codex else 'OPTIONAL_FEATURE_UNAVAILABLE', ('found on PATH: ' + Path(codex).name) if codex else 'not found on PATH',
                     None if codex else 'Optional: OpenAI Codex CLI (INSTALL-CODEX.md). Sandwich Studio works with Antigravity, Codex, or on its own.', required=False))
    agy = shutil.which('agy')  # presence only: Antigravity App GUI works without agy on PATH
    out.append(check('antigravity CLI (agy)', 'READY' if agy else 'OPTIONAL_FEATURE_UNAVAILABLE', ('found on PATH: ' + Path(agy).name) if agy else 'not found on PATH',
                     None if agy else 'Optional: Google Antigravity CLI (INSTALL-ANTIGRAVITY.md). Antigravity App GUI and Studio work without it.', required=False))
    try:
        with tempfile.NamedTemporaryFile(prefix='sandwich-doctor-', delete=True) as f: f.write(b'x')
        out.append(check('temporary folder writable', 'READY', tempfile.gettempdir()))
    except OSError as ex: out.append(check('temporary folder writable', 'CONFIGURATION_REQUIRED', said(ex), 'Free space in, or fix permissions on, the system temp folder.'))
    for pnum in (port, port + 1):
        s = socket.socket()
        try: s.bind(('127.0.0.1', pnum)); free = True
        except OSError: free = False
        finally: s.close()
        out.append(check(f'local port {pnum}', 'READY' if free else 'CONFIGURATION_REQUIRED', '127.0.0.1 only' if free else 'in use', None if free else f'Close the program using it, or start the Studio with another port, for example --port {port + 10}', required=False))
    du = shutil.disk_usage(PRODUCT_ROOT); gb = du.free / 1e9
    out.append(check('free disk space', 'READY' if gb >= 2 else 'CONFIGURATION_REQUIRED', f'{gb:.1f} GB free on the product drive', None if gb >= 2 else 'Free at least 2 GB (each saved preview is about 30-60 MB).', required=False))
    out.append(check('image-generation provider', 'OPTIONAL_FEATURE_UNAVAILABLE', 'not implemented in this beta: no provider is configured, installed or called', 'Use your own local artwork (art import / page add --art).', required=False))
    if project:
        from . import workspace as ws
        try:
            w = ws.Workspace(project); out.append(check('project', 'READY', f"{w.config['project_id']}: {len(w.page_ids())} page(s)"))
            try:
                if (w.root / 'cache').is_dir():  # a test file in cache/, removed at once; cache/ itself is never created here
                    with safe_files.folder(w.path('cache', 'cache')) as d: t, f = safe_files.new(d); f.write(b'x'); f.close(); t.unlink()
                    out.append(check('project writable', 'READY', 'cache/ is writable'))
                else: raise PermissionError('cache/ is missing')
            except OSError as ex: out.append(check('project writable', 'CONFIGURATION_REQUIRED', said(ex), 'Check folder permissions or choose another project folder.'))
            from . import problems, project_init
            for rel in (w.studio['masters']['path'], w.studio['story']['scene']['path'], 'cache/STUDIO_WRITER.lock'):
                m = problems.about(w.root / rel) if (w.root / rel).exists() else None
                if m and not (rel.endswith('.lock') and 'LOCKED' in m): out.append(check('project file ' + rel.split('/')[-1], 'CONFIGURATION_REQUIRED', m, problems.guide(m.split(':')[0]).get('next')))
            left = project_init.refused(w.root)
            try: now = project_init.pending(w.root)[0]
            except (OSError, ValueError): now = 'NOT_READABLE'
            if now != 'NONE': out.append(check('pending project change', 'CONFIGURATION_REQUIRED', {'REFUSED': 'a record in cache/ is not authentic or does not fit; it will be refused and changes nothing', 'NOT_READABLE': 'a file of it cannot be read now', 'DONE': 'a change was saved; only its record is left and is removed at the next start'}.get(now, 'an interrupted change is undone at the next start'), 'See SECURITY.md, "Pending changes".', required=False))
            if left: out.append(check('refused project changes', 'CONFIGURATION_REQUIRED', f'{len(left)} pending change(s) or step(s) were refused and kept aside; none was applied', 'See SECURITY.md, "Pending changes".', required=False))
            from . import history
            try:
                hs = history.status(w.root)
                if hs['records'] or hs['problems']: out.append(check('historical evidence', 'READY' if hs['ok'] else 'CONFIGURATION_REQUIRED', f"{hs['records']} record(s), unchanged" if hs['ok'] else f"{len(hs['problems'])} file(s) changed or missing: {hs['problems'][0]['problem']} {hs['problems'][0].get('file') or hs['problems'][0]['record']}", None if hs['ok'] else 'Restore the project from a backup; changed history is reported, never repaired. See docs/HISTORY-STORE.md.', required=False))
            except Exception as ex: out.append(check('historical evidence', 'CONFIGURATION_REQUIRED', 'HISTORY_STORE_UNREADABLE: ' + problems.explain(ex)[:300], required=False))  # never blocks the doctor
            for pid in w.page_ids():
                try: w.page(pid); bold = (w.root / 'pages' / pid / 'BOLD_FACE_QUALIFICATION.json').is_file(); out.append(check(f'page {pid}', 'READY' if bold else 'CONFIGURATION_REQUIRED', 'readable' if bold else 'readable; its font check is missing, so bold and italic are not available', None if bold else 'Open the project in the Studio once; it makes the font check by itself.', required=False))
                except Exception as ex: why = problems.explain(ex); held = why.startswith(('PROJECT_FILE_LOCKED', 'PROJECT_FILE_ACCESS_DENIED')); out.append(check(f'page {pid}', 'CONFIGURATION_REQUIRED' if held else 'PROJECT_INVALID', why[:300], problems.guide(why.split(':')[0]).get('next') if held else 'See OPERATIONS.md, "Errors".', required=False))
        except Exception as ex: from . import problems; said_ = problems.explain(ex, project); out.append(check('project', 'PROJECT_INVALID', said_[:400], problems.guide(said_.split(':')[0]).get('next') or 'Check the folder: it must be a Sandwich Studio project created with init.'))
    bad = [c for c in out if c['required'] and c['status'] not in ('READY',)]
    return {'overall': 'READY' if not bad else 'BLOCKED', 'blocking': [c['check'] for c in bad], 'checks': out,
            'note': 'Read-only diagnostics. No credentials read, no network, no paid call.'}
