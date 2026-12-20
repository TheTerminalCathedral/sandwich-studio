"""Starting the Studio with a double-click (Start-Sandwich-Studio.cmd): find the comic, say which comic and version it is,
start the local service once, show it in the browser, and say so if the browser did not show it. It installs nothing,
stops nothing and changes no setting. A comic that is already open is shown, not opened a second time."""
import http.client, json, os, socket, sys, threading, time, webbrowser
from pathlib import Path
from . import actions, connection, problems, workspace as ws
from .version import VERSION, is_link

FIRST, STEP, TRIES = 47870, 10, 12


def say(*lines): print('\n'.join(lines), flush=True)


def stop(*lines): say('', *lines); return 2


SPECIAL = ('Sandwich backups', 'Sandwich handoffs', 'Sandwich feedback')


def comic_name(name):
    """A folder name that can be a comic: not a hidden working folder of an unfinished copy or restore, and not one of
    the folders for backups, handoffs and feedback."""
    return not name.startswith('.') and name.casefold() not in {x.casefold() for x in SPECIAL}  # Windows ignores letter case


def projects(home):
    """The comics directly in the home folder."""
    out = []
    for d in sorted(Path(home).iterdir()):
        try:
            if comic_name(d.name) and not is_link(d) and (d / 'sandwich-project.json').is_file(): out.append((d, connection.facts(d)))
        except (OSError, ValueError): pass  # not a comic that can be named; it is not offered
    return out


def choose(home, ask=input):
    found = projects(home)
    if len(found) == 1: return found[0][0]
    if found: say('Which comic do you want to open?', *[f'  {i}. {f["name"]}  (folder "{f["folder"]}")' for i, (_, f) in enumerate(found, 1)])
    else: say('There is no comic next to the Sandwich Studio folder.')
    for _ in range(3):
        try: n = ask(('Type the number, or ' if found else '') + 'drag the folder of your comic into this window, and press Enter: ').strip().strip('"').strip()
        except (EOFError, KeyboardInterrupt): return None
        if n.isascii() and n.isdigit() and 1 <= int(n) <= len(found): return found[int(n) - 1][0]
        if n and Path(n).is_absolute() and (Path(n) / 'sandwich-project.json').is_file(): return Path(n)
        say('Type one of the numbers above.' if found else 'That is not the folder of a comic.')
    return None


def free(port):
    with socket.socket() as s:
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'): s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try: s.bind(('127.0.0.1', port)); return True
        except OSError: return False


def free_pair(first=FIRST): return next((p for p in range(first, first + STEP * TRIES, STEP) if free(p) and free(p + 1)), None)


def views(port):
    """How many times this Studio has sent its start page to a browser, or None."""
    try:
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=3); c.request('GET', '/api/health', headers={'Host': f'127.0.0.1:{port}'}); r = c.getresponse(); d = json.loads(r.read(4096)); c.close(); return int(d['pages_sent']) if r.status == 200 else None
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException): return None


def show(port, wait=20):
    """Open the browser and look whether it really asked for the page."""
    url = f'http://127.0.0.1:{port}/'; was = views(port)
    try: asked = webbrowser.open(url)
    except (OSError, webbrowser.Error): asked = False
    until = time.time() + (wait if asked else 0)
    while True:
        n = views(port)
        if n is not None and n > (was or 0): say('Your browser shows Sandwich Studio.'); return True
        if time.time() >= until: break
        time.sleep(.3)
    say('', 'The browser did not show Sandwich Studio by itself.', f'Open this address in your browser:  {url}', ''); return False


def open_project(project, port=None, browser=True, home=None):
    from . import server
    try:
        root = Path(project).resolve()
        if not (root / 'sandwich-project.json').is_file(): return stop('This folder is not a Sandwich Studio comic (PROJECT_NOT_FOUND).', 'Put the comic next to the Studio folder, or name its folder when asked.')
        f = connection.facts(root); say(f'Sandwich Studio {VERSION}', f'Comic: {f["name"]} ({f["project_id"]})', f'Folder: {root}', ''); actions.check_active(root, human=True)
    except (OSError, ValueError) as ex: return stop('Sandwich Studio did not start. Nothing was changed.', problems.explain(ex, project))
    ch = actions.studio_channel(root)
    if ch: return already(ch, browser)
    say('Starting. This can take a few seconds...')
    for _ in range(TRIES if port is None else 1):
        p = port or free_pair()
        if p is None: return stop('Sandwich Studio did not start: no free local port was found (PORT_IN_USE).', 'Close another Sandwich Studio window and try again. Nothing was changed.')
        server.START.update(error=None, window=True)
        code = server.main(['serve', '--project', str(root), '--port', str(p)] + (['--show'] if browser else []))
        e = server.START['error']
        if e is None: return code
        if 'PORT_IN_USE' in e and port is None: continue  # taken in the meantime
        if 'SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING' in e:
            say('This comic is being opened in another window. Looking for it...'); until = time.time() + 20
            while time.time() < until:
                ch = actions.studio_channel(root)
                if ch: return already(ch, browser)
                time.sleep(.5)
            return stop('Sandwich Studio did not start, because another window or command is using this comic.', 'Wait until it has finished, or close it, and double-click again. Nothing was changed.')
        return stop('Sandwich Studio did not start. Your comic was not changed.', e)
    return stop('Sandwich Studio did not start: no free local port was found (PORT_IN_USE).')


def already(ch, browser):
    say(f'This comic is already open: http://127.0.0.1:{ch[0]}/', 'It is not opened a second time.')
    return 0 if not browser or show(ch[0]) else 3  # the window stays open with the address


def main(a):
    home = Path(a.home).resolve() if a.home else ws.PRODUCT_ROOT.parent
    try:
        found = [] if a.project else projects(home)
        if not a.project and (getattr(a, 'welcome', False) or len(found) != 1):  # 0 or several comics, or asked for: choose in the browser
            from . import welcome
            p = welcome.serve(home, None, not a.no_browser)
            if not p: return stop('No comic was chosen. Nothing was changed.', 'Double-click Start-Sandwich-Studio.cmd again when you want to start.')
        else: p = a.project or found[0][0]
    except OSError as ex: return stop('The folder next to the Studio could not be read.', problems.explain(ex))
    if not p: return stop('No comic was chosen.', 'Put your comic folder next to the Sandwich Studio folder and double-click again.', 'To create a new comic or bring in an existing one: python -m sandwich_studio open --welcome')
    return open_project(p, a.port, not a.no_browser, home)


def closing(shutdown, done):
    """Windows: closing the window closes the Studio in order (Windows gives it a few seconds; saved work is on disk)."""
    if os.name != 'nt': return None
    import ctypes
    def handler(event):
        if event not in (2, 5, 6): return False  # the window, sign-out, shutdown
        threading.Thread(target=shutdown, daemon=True).start(); done.wait(4); return True
    h = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint32)(handler)
    return h if ctypes.windll.kernel32.SetConsoleCtrlHandler(h, 1) else None
