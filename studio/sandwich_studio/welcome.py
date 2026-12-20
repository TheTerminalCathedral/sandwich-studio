"""The first page: when no comic is open yet, the person chooses CREATE A NEW COMIC or CONTINUE AN EXISTING COMIC.

A small local page on 127.0.0.1 with the same rules as the Studio (its own session token, same-origin requests only,
small requests). It creates a comic through project_init, or brings in an existing one through backup.import_folder or
backup.restore, which read the original and never change it. Then it stops, and the Studio opens that comic. It decides
nothing about the comic itself: no page, story or approval is touched."""
import json, os, re, secrets, threading, time, unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from . import backup, connection, launch, problems, project_init, workspace as ws
from .version import VERSION, identity, is_link

WEB = Path(__file__).resolve().parent / 'web'
RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
STATE = {'home': None, 'chosen': None, 'token': None, 'port': None, 'httpd': None, 'sent': 0}


def folder_name(name):
    """A safe Windows folder name for a comic name: same words, without characters Windows does not allow."""
    s = ''.join(c for c in unicodedata.normalize('NFC', str(name)) if c.isprintable() and c not in '<>:"/\\|?*').strip().rstrip('. ')
    s = re.sub(r'\s+', ' ', s)[:80].strip().lstrip('.').strip().rstrip('. ') or 'My comic'
    if s.split('.')[0].strip().upper() in RESERVED or not launch.comic_name(s): s += ' comic'  # never a hidden folder or one of the Studio's own folders
    return s


def project_id(name, taken):
    base = re.sub(r'[^A-Z0-9]+', '_', unicodedata.normalize('NFKD', str(name)).encode('ascii', 'ignore').decode().upper()).strip('_')[:40]
    base = base if re.match(r'^[A-Z][A-Z0-9_]{2,}$', base) else ('COMIC_' + base).strip('_')[:40] if base else 'MY_COMIC'
    if len(base) < 3: base = 'MY_COMIC'
    pid, n = base, 2
    while pid in taken: pid = f'{base}_{n}'; n += 1
    return pid


def free_name(home, name):
    n, cand = 2, name
    while (Path(home) / cand).exists(): cand = f'{name} ({n})'; n += 1
    return cand


def comics(home):
    out = []
    for d, f in launch.projects(home): out.append({'folder': d.name, 'name': f['name'], 'project_id': f['project_id']})
    return out


def create(home, name):
    """A new, empty comic in the home folder, made in a hidden folder first and then given its name."""
    name = ' '.join(str(name or '').split())[:120]
    if not name: raise ValueError('NAME_REQUIRED: type a name for your comic. Nothing was created.')
    home = Path(home); target = home / free_name(home, folder_name(name))
    pid = project_id(name, {c['project_id'] for c in comics(home)})
    stage = home / f'.{target.name}.creating-{secrets.token_hex(4)}'
    try:
        project_init.skeleton(stage, pid, name, final_place=target)
        os.replace(stage, target)  # the name did not exist: nothing is overwritten
    except Exception:
        if stage.is_dir() and stage.parent == home and stage.name.startswith('.') and '.creating-' in stage.name:
            import shutil; shutil.rmtree(stage)
        raise
    ws.Workspace(target); f = connection.facts(target)
    return {'folder': target.name, 'project_id': f['project_id'], 'name': f['name']}


def clean_path(text):
    t = str(text or '').strip().strip('"').strip("'").strip()
    if not t: raise ValueError('PATH_REQUIRED: paste the folder of your comic or the backup file. Nothing was changed.')
    p = Path(t)  # as pasted: %NAME%, $NAME and ~ are parts of real folder names, never expanded
    if not p.is_absolute(): raise ValueError('PATH_NOT_ABSOLUTE: paste the whole path, for example from "Copy as path" in Explorer. Nothing was changed.')
    return p


def inside_home(home, p):
    try: return p.resolve().parent == Path(home).resolve()
    except OSError: return False


def inspect(home, text):
    """What the person pasted: a comic folder or a backup file, and what would happen. Changes nothing."""
    p = clean_path(text)
    if is_link(p): raise ValueError('LINK_REFUSED: that path is a link. Paste the real folder or file. Nothing was changed.')
    if p.is_dir():
        if not (p / 'sandwich-project.json').is_file(): raise ValueError('NOT_A_COMIC: that folder is not a Sandwich Studio comic (it has no sandwich-project.json). Nothing was changed. Material made with other programs is not opened here: create a new comic, then bring in your story with a story handoff (STORY-HANDOFF.md) and your artwork with New page under Pages. Moving a whole comic from another program is not supported yet (issue #6).')
        f = {**connection.facts(p), **counts(p)}
        if inside_home(home, p): return {'kind': 'folder', 'action': 'open', 'folder': p.name, **f}
        same = [c for c in comics(home) if c['project_id'] == f['project_id']]
        return {'kind': 'folder', 'action': 'import', 'can_open_here': True, **f, 'suggested_folder': free_name(home, folder_name(f['name'])), 'same_id_in_home': same,
                'note': 'Open it where it is, or make a copy in your Sandwich Studio folder (the original folder is then only read and stays as it is).'}
    if p.is_file() and p.suffix.lower() == '.zip':
        r = backup.inspect(p, home=home); col = r.get('collisions') or {}
        same = [{'folder': x} if isinstance(x, str) else x for x in (col.get('same_project_id_in') or [])]
        return {'kind': 'backup', 'action': 'import', **r, 'pages': len(r.get('pages') or []), 'selected': r.get('selected_pages'), 'final': r.get('final_pages'),
                'suggested_folder': col.get('suggested_folder') or free_name(home, folder_name(r['name'])), 'same_id_in_home': same,
                'note': 'The backup is checked, then unpacked as a new comic folder. The backup file stays as it is.'}
    raise ValueError('NOT_FOUND: nothing usable is at that path. Paste a comic folder or a backup .zip file. Nothing was changed.')


def counts(p):
    """Pages, and pages with a SELECTED and a FINAL record, read without writing (the records' current heads)."""
    try:
        from . import approvals
        w = ws.Workspace(p); A = approvals.Approvals(w); ids = w.page_ids()
        heads = [(A.head(i), A.final_head(i)) for i in ids]
        return {'pages': len(ids), 'selected': sum(bool(h and h.get('status') == 'HUMAN_REVIEW_APPROVED') for h, _ in heads), 'final': sum(bool(f and f.get('status') == 'FINAL_APPOINTED') for _, f in heads)}
    except Exception: return {}


def bring_in(home, text, folder=None, keep_both=False):
    p = clean_path(text); info = inspect(home, text)
    if info['action'] == 'open': return {'folder': info['folder'], 'project_id': info['project_id'], 'name': info['name'], 'imported': False}
    folder = folder_name(folder) if folder else None
    r = backup.import_folder(p, home, folder=folder, keep_both=bool(keep_both)) if info['kind'] == 'folder' else backup.restore(p, home, folder=folder, keep_both=bool(keep_both))
    target = Path(r['path']); f = connection.facts(target)
    return {'folder': target.name, 'project_id': f['project_id'], 'name': f['name'], 'imported': True}


def info(home):
    i = identity(ws.PRODUCT_ROOT)
    return {'product': 'Sandwich Studio', 'version': VERSION, 'program_verified': bool(i.get('verified')), 'home': str(home), 'comics': comics(home)}


class Handler(BaseHTTPRequestHandler):
    timeout = 30

    def log_message(self, *a): pass

    def send(self, status, data, typ='application/json'):
        self.send_response(status); self.send_header('Content-Type', typ); self.send_header('Cache-Control', 'no-store'); self.send_header('X-Content-Type-Options', 'nosniff'); self.send_header('X-Frame-Options', 'DENY'); self.end_headers(); self.wfile.write(data)

    def json(self, v, status=200): self.send(status, ws.canonical(v))

    def do_GET(self):
        if self.headers.get('Host') != f'127.0.0.1:{STATE["port"]}': return self.send(403, b'{}')
        p = self.path.split('?')[0]
        try:
            if p == '/':
                STATE['sent'] += 1
                return self.send(200, (WEB / 'welcome.html').read_text(encoding='utf-8').replace('__TOKEN__', STATE['token']).encode(), 'text/html; charset=utf-8')
            if p == '/welcome.js': return self.send(200, (WEB / 'welcome.js').read_bytes(), 'text/javascript; charset=utf-8')
            if p == '/studio.css': return self.send(200, (WEB / 'studio.css').read_bytes(), 'text/css; charset=utf-8')
            if p == '/api/health': return self.json({'ok': True, 'welcome': True, 'pages_sent': STATE['sent']})
            if p == '/api/welcome': return self.json(info(STATE['home']))
            self.send(404, b'{}')
        except Exception as ex: self.json({'error': problems.explain(ex)}, 409)

    def do_POST(self):
        if self.headers.get('Host') != f'127.0.0.1:{STATE["port"]}' or not secrets.compare_digest((self.headers.get('X-Session') or '').encode('utf-8', 'replace'), STATE['token'].encode()): return self.send(403, b'{}')
        try:
            if self.headers.get('Origin') != f'http://127.0.0.1:{STATE["port"]}' or self.headers.get('Sec-Fetch-Site') != 'same-origin': raise ValueError('HUMAN_UI_ORIGIN_REQUIRED')
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size < 4000: raise ValueError('REQUEST_SIZE_INVALID')
            body = json.loads(self.rfile.read(size).decode('utf-8'))
            if not isinstance(body, dict): raise ValueError('REQUEST_INVALID')
            home = STATE['home']
            if self.path == '/human/create': return self.json(create(home, body.get('name')))
            if self.path == '/human/inspect': return self.json(inspect(home, body.get('path')))
            if self.path == '/human/import': return self.json(bring_in(home, body.get('path'), body.get('folder') or None, body.get('keep_both') is True))
            if self.path == '/human/open':
                if body.get('path'):  # a comic somewhere else, opened where it is: the same check as the double-click start
                    d = clean_path(body['path'])
                    if is_link(d) or not (d / 'sandwich-project.json').is_file(): raise ValueError('NOT_A_COMIC: that folder is not a Sandwich Studio comic. Nothing was changed.')
                    if d.resolve().is_relative_to(ws.PRODUCT_ROOT): raise ValueError('PROJECT_INSIDE_PRODUCT: a comic never lives inside the program folder. Nothing was changed.')
                    connection.facts(d)
                else:
                    d = Path(home) / str(body.get('folder') or '')
                    if not (str(body.get('folder') or '') and d.parent == Path(home) and launch.comic_name(d.name) and (d / 'sandwich-project.json').is_file()): raise ValueError('NOT_A_COMIC: choose one of the comics listed. Nothing was changed.')
                STATE['chosen'] = d.resolve(); threading.Thread(target=STATE['httpd'].shutdown, daemon=True).start(); return self.json({'opening': d.name})
            if self.path == '/human/close':
                threading.Thread(target=STATE['httpd'].shutdown, daemon=True).start(); return self.json({'closing': True})
            raise ValueError('ENDPOINT_NOT_ALLOWED')
        except Exception as ex: self.json({'error': problems.explain(ex)}, 409)


def serve(home, port=None, browser=True):
    """Shows the first page until the person has chosen a comic. Returns its folder, or None."""
    home = Path(home).resolve(); p = port or launch.free_pair()
    if p is None: launch.say('Sandwich Studio did not start: no free local port was found (PORT_IN_USE).'); return None
    try: httpd = ThreadingHTTPServer(('127.0.0.1', p), Handler)
    except OSError: launch.say(f'Sandwich Studio did not start: 127.0.0.1:{p} is in use (PORT_IN_USE).'); return None
    STATE.update(home=home, chosen=None, token=secrets.token_hex(24), port=p, httpd=httpd, sent=0)
    many = len(comics(home)) > 1
    launch.say(f'Sandwich Studio {VERSION}',
               'Several comics are in this folder. Choose one in your browser:' if many else 'No comic is open yet. Your browser shows two choices:',
               '  OPEN ONE OF YOUR COMICS,  CREATE A NEW COMIC,  or  CONTINUE AN EXISTING COMIC' if many else '  CREATE A NEW COMIC   or   CONTINUE AN EXISTING COMIC', '',
               f'Address: http://127.0.0.1:{p}/', 'Keep this window open. To stop without choosing: close this window.', '')
    if browser: threading.Thread(target=launch.show, args=(p,), daemon=True).start()
    try: httpd.serve_forever()
    except KeyboardInterrupt: pass
    finally: httpd.server_close()
    time.sleep(.3); return STATE['chosen']
