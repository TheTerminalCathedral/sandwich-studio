"""WO25 integration: the first page (welcome), the new Studio controls, connections, wrong-project refusal, concurrent
edits and the new commands, through real processes on synthetic comics in the temporary folder.

SIMULATED: the browser requests are made by this test (same-origin headers as a browser sends), the person's choices on
the first page are typed by the test, and the Codex side is the real agent command run by the test. The comics with
SELECTED and FINAL come from wo25_fixture (SIMULATED HUMAN decisions). No real person, no real Codex, no network."""
import io, json, os, re, shutil, subprocess, sys, tempfile, threading, time, unittest, zipfile
from pathlib import Path
from support import PRODUCT, PY
from test_studio import Http, Studio
from wo25_fixture import project_with_decisions
from sandwich_studio import backup, connection, handoff, project_init, upgrade, workspace as ws

NAME = chr(0xC6) + 'r' + chr(0xF8) + "'s $5 Comic: " + chr(0x2713) + '/' + chr(0x6F2B) + chr(0x753B) + '?'  # characters Windows does not allow in a folder name are in it on purpose
ODD = ' ' + chr(0xC6) + 'r' + chr(0xF8) + "'s $5 & 100% " + chr(0x2713) + ' ' + chr(0x6F2B) + chr(0x753B) + '!'  # Nordic letters, a check mark and CJK (built with chr for the language gate)
ENV = {k: v for k, v in os.environ.items() if k != 'SANDWICH_STUDIO_PROJECT'} | {'PYTHONIOENCODING': 'utf-8', 'PYTHONDONTWRITEBYTECODE': '1'}


def run_cli(*a):
    r = subprocess.run([PY, '-B', '-m', 'sandwich_studio', *map(str, a)], cwd=str(PRODUCT), capture_output=True, text=True, encoding='utf-8', env=ENV, timeout=600)
    return r.returncode, r.stdout, r.stderr


def agent(folder, *words, code=None):
    """The real agent command, as scripts/studio.ps1 runs it."""
    cmd = [PY, '-B', '-m', 'sandwich_studio', 'agent', '--started-in', str(folder), *(['--connection', code] if code else []), *map(str, words)]
    r = subprocess.run(cmd, cwd=str(PRODUCT), capture_output=True, text=True, encoding='utf-8', env=ENV, timeout=400)
    return json.loads(r.stdout)


def pid(root): return json.loads((Path(root) / 'sandwich-project.json').read_text(encoding='utf-8'))['project_id']


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='wo25 studio ')); self.home = self.tmp / ('Home' + ODD); self.home.mkdir()

    def tearDown(self):
        for s in getattr(self, 'studios', []): s.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def comic(self, name='Comic'):
        src = project_with_decisions(); dst = self.home / (name + ODD); shutil.copytree(src, dst); shutil.rmtree(src.parent); return dst

    def studio(self, project):
        s = Studio(project).start(); self.studios = getattr(self, 'studios', []) + [s]; return s


class Welcome(Base):
    """The first page in a real process: open --home with no comic."""
    def start(self, *extra):
        p = subprocess.Popen([PY, '-B', '-m', 'sandwich_studio', 'open', '--home', str(self.home), '--no-browser', *extra], cwd=str(PRODUCT), env=ENV,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
        lines = []; t = threading.Thread(target=lambda: [lines.append(x) for x in p.stdout], daemon=True); t.start(); until = time.time() + 60
        while time.time() < until:
            m = re.search(r'Address: http://127\.0\.0\.1:(\d+)/', ''.join(lines))
            if m: break
            if p.poll() is not None: break
            time.sleep(.2)
        self.assertTrue(m, ''.join(lines)); port = int(m.group(1)); h = Http(port)
        s, raw = h.req('GET', '/'); self.assertEqual(s, 200); tok = re.search(r"STUDIO_SESSION='([0-9a-f]+)'", raw.decode()).group(1)
        def post(path, body, token=tok, origin=f'http://127.0.0.1:{port}'):
            s, raw = h.req('POST', path, body, {'X-Session': token, 'Origin': origin, 'Sec-Fetch-Site': 'same-origin'}); return s, json.loads(raw)
        return p, lines, h, post

    def test_create_open_and_close(self):
        p, lines, h, post = self.start()
        try:
            s, w = h.get('/api/welcome'); self.assertEqual((s, w['comics']), (200, []))
            self.assertEqual(post('/human/create', {'name': 'x'}, token='0' * 48)[0], 403)
            s, r = post('/human/create', {'name': 'x'}, origin='http://evil.example'); self.assertEqual(s, 409); self.assertIn('HUMAN_UI_ORIGIN_REQUIRED', r['error'])
            s, r = post('/human/create', {'name': '  '}); self.assertEqual(s, 409); self.assertIn('NAME_REQUIRED', r['error'])
            s, r = post('/human/create', {'name': NAME}); self.assertEqual(s, 200, r)
            made = self.home / r['folder']; self.assertTrue((made / 'sandwich-project.json').is_file()); self.assertEqual(connection.facts(made)['project_id'], r['project_id'])
            self.assertNotRegex(r['folder'], r'[<>:"/\\|?*]'); ws.Workspace(made)
            s, r2 = post('/human/create', {'name': NAME}); self.assertEqual(s, 200); self.assertNotEqual(r2['folder'], r['folder']); self.assertNotEqual(r2['project_id'], r['project_id'])
            self.assertEqual([x for x in self.home.iterdir() if x.name.startswith('.')], [])
            s, o = post('/human/open', {'folder': '..'}); self.assertEqual(s, 409)
            s, o = post('/human/open', {'folder': r['folder']}); self.assertEqual(s, 200)
            until = time.time() + 90
            while time.time() < until and not (made / 'cache/AGENT_CHANNEL.json').is_file(): time.sleep(.3)
            port = json.loads((made / 'cache/AGENT_CHANNEL.json').read_text())['port']; st = Http(port); s, hl = st.get('/api/health'); self.assertEqual(hl['project_id'], r['project_id'])
            s, raw = st.req('GET', '/'); tok = re.search(r"STUDIO_SESSION='([0-9a-f]+)'", raw.decode()).group(1)
            s, raw = st.req('POST', '/human/close-studio', {}, {'X-Session': tok, 'Origin': f'http://127.0.0.1:{port}', 'Sec-Fetch-Site': 'same-origin'}); self.assertEqual(s, 200)
            self.assertEqual(p.wait(90), 0, ''.join(lines))
        finally:
            if p.poll() is None: p.kill()

    def test_multiple_comics_open_browser_chooser(self):
        """Issue #77: starting Studio with multiple comics opens the browser chooser without blocking on console input."""
        from sandwich_studio import welcome
        c1 = welcome.create(self.home, 'Shared Title'); c2 = welcome.create(self.home, 'Shared Title')
        (self.home / 'Not A Comic').mkdir()
        p1, p2 = self.home / c1['folder'], self.home / c2['folder']
        b1, b2 = upgrade.content(p1), upgrade.content(p2)
        p, lines, h, post = self.start()
        try:
            s, w = h.get('/api/welcome'); self.assertEqual(s, 200)
            listed = {c['folder']: c for c in w['comics']}
            self.assertEqual(set(listed), {c1['folder'], c2['folder']}, 'only recognized Studio comics are listed')
            self.assertEqual(listed[c1['folder']]['name'], listed[c2['folder']]['name'])
            self.assertNotEqual(listed[c1['folder']]['project_id'], listed[c2['folder']]['project_id'])
            self.assertEqual(upgrade.content(p1), b1, 'chooser leaves projects untouched')
            self.assertEqual(upgrade.content(p2), b2, 'chooser leaves projects untouched')
            s, js = h.req('GET', '/welcome.js'); self.assertEqual(s, 200)
            self.assertIn('aria-label', js.decode('utf-8'))
            self.assertIn('project_id', js.decode('utf-8'))
            s, o = post('/human/open', {'folder': c2['folder']}); self.assertEqual(s, 200)
            until = time.time() + 90
            while time.time() < until and not (p2 / 'cache/AGENT_CHANNEL.json').is_file(): time.sleep(.3)
            self.assertTrue((p2 / 'cache/AGENT_CHANNEL.json').is_file(), ''.join(lines))
            port = json.loads((p2 / 'cache/AGENT_CHANNEL.json').read_text())['port']; st = Http(port)
            s, hl = st.get('/api/health'); self.assertEqual(hl['project_id'], c2['project_id'])
            self.assertEqual(upgrade.content(p1), b1, 'unchosen comic stays untouched')
            s, raw = st.req('GET', '/'); tok = re.search(r"STUDIO_SESSION='([0-9a-f]+)'", raw.decode()).group(1)
            s, raw = st.req('POST', '/human/close-studio', {}, {'X-Session': tok, 'Origin': f'http://127.0.0.1:{port}', 'Sec-Fetch-Site': 'same-origin'}); self.assertEqual(s, 200)
            self.assertEqual(p.wait(90), 0, ''.join(lines))
        finally:
            if p.poll() is None: p.kill()

    def test_continue_from_backup_and_folder(self):
        src = self.comic('Original'); bk = self.tmp / 'backups'; bk.mkdir(); made = backup.make(src, dest=bk / 'b.zip'); zipped = (bk / 'b.zip').read_bytes()
        outside = self.tmp / ('Elsewhere' + ODD); outside.mkdir(); far = outside / 'Far comic'; shutil.copytree(src, far); far_before = upgrade.content(far)
        shutil.rmtree(src); p, lines, h, post = self.start('--welcome')
        try:
            s, r = post('/human/inspect', {'path': '"' + str(bk / 'b.zip') + '"'}); self.assertEqual(s, 200, r); self.assertEqual((r['kind'], r['action']), ('backup', 'import')); self.assertEqual((r['pages'], r['selected'], r['final']), (2, 2, 1)); self.assertTrue(r['suggested_folder'])
            s, r = post('/human/inspect', {'path': 'relative\\path'}); self.assertEqual(s, 409); self.assertIn('PATH_NOT_ABSOLUTE', r['error'])
            s, r = post('/human/inspect', {'path': str(self.tmp)}); self.assertEqual(s, 409); self.assertIn('NOT_A_COMIC', r['error'])
            s, r = post('/human/import', {'path': str(bk / 'b.zip')}); self.assertEqual(s, 200, r); first = self.home / r['folder']; self.assertTrue(r['imported'])
            self.assertEqual((bk / 'b.zip').read_bytes(), zipped)
            s, r = post('/human/inspect', {'path': str(far)}); self.assertEqual(s, 200, r); self.assertEqual(r['action'], 'import'); self.assertTrue(r['same_id_in_home']); self.assertEqual((r['pages'], r['selected'], r['final'], r['can_open_here']), (2, 2, 1, True))
            s, r = post('/human/import', {'path': str(far)}); self.assertEqual(s, 409); self.assertIn('DESTINATION_EXISTS', r['error'])  # the folder name is taken: never overwritten
            s, r = post('/human/import', {'path': str(far), 'folder': 'Far copy'}); self.assertEqual(s, 409); self.assertIn('PROJECT_ID_IN_USE', r['error'])  # same identity: never merged
            s, r = post('/human/import', {'path': str(far), 'folder': 'Far copy', 'keep_both': True}); self.assertEqual(s, 200, r); second = self.home / r['folder']
            self.assertNotEqual(first, second); self.assertEqual(upgrade.content(far), far_before)
            self.assertEqual(upgrade.content(first), upgrade.content(second))  # two separate copies; never merged
            s, r = post('/human/inspect', {'path': str(first)}); self.assertEqual((s, r['action']), (200, 'open'))
            s, w = h.get('/api/welcome'); self.assertEqual(len(w['comics']), 2)
            self.assertEqual(post('/human/close', {})[0], 200); self.assertEqual(p.wait(60), 2)
            self.assertIn('No comic was chosen', ''.join(lines))
        finally:
            if p.poll() is None: p.kill()


class Controls(Base):
    """The new Studio controls and the connection behaviour."""
    def test_layer1_handoff_backup_and_new_chats(self):
        c = self.comic(); before = upgrade.content(c); st = self.studio(c)
        s, r = st.http.get('/api/layer1'); self.assertEqual((s, r['variant'], r['needs_handoff'], r['prompt']), (200, 'existing', True, None))
        s, p = st.nav('/human/handoff-preview', {}); self.assertEqual(s, 200); self.assertIn('START-HERE.md', p['files']); self.assertFalse((c.parent / 'Sandwich handoffs').exists())
        s, m = st.nav('/human/handoff-create', {}); self.assertEqual(s, 200, m); self.assertNotIn('path', m)
        s, raw = st.http.req('GET', m['download']); self.assertEqual(s, 200); z = self.tmp / 'h.zip'; z.write_bytes(raw); self.assertEqual(handoff.validate(z)['project_id'], pid(c))
        self.assertEqual(st.http.req('GET', '/handoff-file?name=other.zip')[0], 404)
        s, r = st.http.get('/api/layer1?handoff=' + m['download'].split('name=')[1]); self.assertEqual(r['variant'], 'existing'); self.assertIn('DO NOT START OVER', r['prompt']); self.assertIn(m['name'], r['prompt'])
        s, b = st.nav('/human/backup', {}); self.assertEqual(s, 200, b); f = c.parent / 'Sandwich backups' / b['file']; self.assertTrue(f.is_file()); self.assertEqual(backup.inspect(f)['project_id'], pid(c))
        self.assertEqual(upgrade.content(c), before)  # layer 1, handoff and backup change nothing in the comic
        self.assertFalse(any(x.name.startswith('.') for x in c.parent.iterdir()))

    def test_new_comic_gets_the_new_comic_prompt(self):
        c = self.home / ('Empty' + ODD); project_init.skeleton(c, 'EMPTY_COMIC', 'Empty comic'); st = self.studio(c)
        s, r = st.http.get('/api/layer1'); self.assertEqual((r['variant'], r['needs_handoff']), ('new', False))
        for w in ('COULD', 'SHOULD', 'DID', 'OpenAI Codex'): self.assertIn(w, r['prompt'])

    def test_new_chats_end_nothing_and_codes_stay_bound(self):
        c = self.comic(); other = self.comic('Other'); st = self.studio(c)
        s, a = st.nav('/human/connect', {}); self.assertEqual(s, 200); A = a['code']
        self.assertTrue(agent(c, 'status', code=A)['ok'])
        s, n = st.nav('/human/new-ai-chats', {}); self.assertEqual(s, 200, n); self.assertEqual(n['code'], A); self.assertIn('fresh conversation for an existing comic', n['message']); self.assertIn(A, n['message'])
        self.assertTrue(agent(c, 'status', code=A)['ok'])  # an older conversation keeps working: the Studio does not manage chats
        st.kill(); st2 = self.studio(c); s, b = st2.nav('/human/new-ai-chats', {}); B = b['code']; self.assertNotEqual(A, B)
        self.assertTrue(agent(c, 'status', code=A)['ok']); self.assertTrue(agent(c, 'status', code=B)['ok'])
        snap = upgrade.content(other); o = agent(other, 'run', 'project.set_language', f'project_id={pid(other)}', 'instruction=x', 'language=da', code=A)
        self.assertFalse(o['ok']); self.assertIn('WRONG_PROJECT', o['error']); self.assertEqual(upgrade.content(other), snap)
        self.assertEqual(st2.asked(), '')  # no confirmation window for connecting or for new chats
        s, _ = st2.nav('/human/disconnect', {}); self.assertEqual(s, 200)  # the existing button: the person ends connections when they want
        for code in (A, B):
            o = agent(c, 'status', code=code); self.assertFalse(o['ok']); self.assertIn('CONNECTION_STALE', o['error'])

    def test_two_agents_at_once_cannot_overwrite_each_other(self):
        c = self.comic(); st = self.studio(c); s, a = st.nav('/human/connect', {}); A = a['code']; P = pid(c)
        h = agent(c, 'run', 'lettering.show', 'page=PAGE_002', code=A)['result']; b = h['balloons'][0]; out = []
        def move(dx):
            out.append(agent(c, 'run', 'lettering.move', f'project_id={P}', 'instruction=x', 'page=PAGE_002', f"state_hash={h['head']['hash']}", f"revision={h['head']['revision']}", f"balloon={b['id']}", f"x_pt={b['origin_pt'][0] + dx}", f"y_pt={b['origin_pt'][1]}", code=A))
        ts = [threading.Thread(target=move, args=(d,)) for d in (3, -3)]; [t.start() for t in ts]; [t.join(300) for t in ts]
        self.assertEqual(sorted(o['ok'] for o in out), [False, True], out)
        bad = next(o for o in out if not o['ok']); self.assertRegex(bad['error'], r'STALE|CONFLICT|REVISION|STATE_HASH')
        now = agent(c, 'run', 'lettering.show', 'page=PAGE_002', code=A)['result']; self.assertEqual(now['head']['revision'], h['head']['revision'] + 1)

    def test_other_comic_starts_the_first_page(self):
        quiet = self.tmp / 'no browser.cmd'; quiet.write_text('@exit /b 0' + chr(10)); old = os.environ.get('BROWSER'); os.environ['BROWSER'] = str(quiet)  # the new window must not open a real browser in a test
        try:
            c = self.comic(); st = self.studio(c); s, r = st.nav('/human/other-comic', {}); self.assertEqual(s, 200); self.assertTrue(r['started'])
            time.sleep(3); subprocess.run(['taskkill', '/T', '/F', '/PID', str(r['process'])], capture_output=True)
        finally:
            if old is None: os.environ.pop('BROWSER', None)
            else: os.environ['BROWSER'] = old


class ReviewFindings(Base):
    """Regression tests for the findings of the independent review of the first candidate."""
    def test_a_new_comic_is_never_hidden_or_a_studio_folder(self):
        from sandwich_studio import launch, welcome
        for name in ('Sandwich backups', 'sandwich HANDOFFS', 'Sandwich feedback', '.dot comic', '...', 'CON', 'con.txt'):
            with self.subTest(name):
                r = welcome.create(self.home, name); self.assertTrue(launch.comic_name(r['folder']), r); self.assertFalse(r['folder'].startswith('.'))
                self.assertIn(r['folder'], [d.name for d, _ in launch.projects(self.home)])
        self.assertFalse(launch.comic_name('sandwich backups')); self.assertFalse(launch.comic_name('SANDWICH FEEDBACK'))

    def test_a_pasted_path_is_never_expanded(self):
        from sandwich_studio import welcome
        os.environ['WO25_TEST_VAR'] = 'expanded'; self.addCleanup(os.environ.pop, 'WO25_TEST_VAR', None)
        for name in ('Comic %WO25_TEST_VAR%', '$WO25_TEST_VAR money', '~tilde'):
            with self.subTest(name): self.assertEqual(welcome.clean_path(str(self.home / name)), self.home / name)

    def test_a_backup_with_a_file_it_never_holds_is_refused_at_once(self):
        c = self.comic(); z = self.tmp / 'b.zip'; backup.make(c, dest=z)
        bad = self.tmp / 'bad.zip'; shutil.copy2(z, bad)
        with zipfile.ZipFile(bad, 'a') as a: a.writestr(backup.zip_info('project/cache/AGENT_CONNECTION.json'), b'{}')  # an ordinary file entry, as the product writes them
        with self.assertRaises(ValueError) as e: backup.inspect(bad)
        self.assertIn('never holds', str(e.exception))

    def test_a_comic_without_cache_can_be_copied_in(self):
        c = self.comic(); src = self.tmp / 'no cache'; shutil.copytree(c, src); shutil.rmtree(src / 'cache'); before = upgrade.content(src)
        r = backup.import_folder(src, self.home, folder='Copied', keep_both=True); self.assertTrue(r['imported'], r)
        now = upgrade.content(self.home / 'Copied'); self.assertEqual(now[0], before[0]); self.assertEqual(set(now[1]) - {'cache'}, set(before[1]))  # the copy gets the cache/ folder a comic needs
        self.assertFalse((src / 'cache').exists()); ws.Workspace(self.home / 'Copied')

    def test_back_up_and_the_command_tell_the_same_truth_about_a_comic_that_needs_attention(self):
        """Finding M1 of the PR review: Back up in the Studio and `backup make` both refuse a comic whose artwork was changed
        outside the Studio, with the same code, and neither leaves a backup; after the change is undone both succeed."""
        c = self.comic(); art = c / 'assets' / 'art' / 'PAGE_002_ART.png'; good = art.read_bytes(); art.write_bytes(good + b'\n'); before = upgrade.content(c)
        folder = c.parent / 'Sandwich backups'; st = self.studio(c)
        s, b = st.nav('/human/backup', {}); self.assertNotEqual(s, 200, b); self.assertIn('PROJECT_NEEDS_ATTENTION', b['error']); self.assertIn('STALE_SOURCE', b['error'])
        self.assertEqual([x.name for x in folder.iterdir()] if folder.exists() else [], [], 'no backup and no check folder')
        st.kill(); self.studios.remove(st)
        code, out, err = run_cli('backup', 'make', '--project', c, '--to', self.tmp / 'cli.zip'); self.assertEqual(code, 2, out)
        self.assertIn('PROJECT_NEEDS_ATTENTION', err); self.assertIn('STALE_SOURCE', err); self.assertNotIn('Traceback', err); self.assertFalse((self.tmp / 'cli.zip').exists())
        self.assertEqual(upgrade.content(c), before, 'the comic is not changed')
        art.write_bytes(good)
        code, out, err = run_cli('backup', 'make', '--project', c, '--to', self.tmp / 'cli.zip'); self.assertEqual(code, 0, err); self.assertTrue((self.tmp / 'cli.zip').is_file())


class Commands(unittest.TestCase):
    def test_text_from_other_programs_is_read_as_utf8(self):
        """A program folder with a check mark or CJK in its path: what Node.js prints must not be read with the Windows code page
        (doctor and the lettering editor compared the paths it printed and refused the product's own packages)."""
        for f in sorted([*(PRODUCT / 'sandwich_studio').glob('*.py'), *(PRODUCT / 'sandwich_lettering').glob('*.py')]):
            for n, line in enumerate(f.read_text(encoding='utf-8').splitlines(), 1):
                if 'subprocess.run(' in line and 'text=True' in line and 'node' in line: self.assertIn("encoding='utf-8'", line, f'{f.name}:{n}')

    def test_help_and_errors(self):
        for c in (('backup', '--help'), ('backup', 'make', '--help'), ('backup', 'inspect', '--help'), ('backup', 'restore', '--help'), ('import', '--help'), ('handoff', '--help'), ('handoff', 'create', '--help'), ('layer1', '--help'), ('open', '--help')):
            with self.subTest(c): code, out, err = run_cli(*c); self.assertEqual(code, 0, err); self.assertIn('usage', out.lower())
        tmp = Path(tempfile.mkdtemp(prefix='wo25 cli ')); self.addCleanup(shutil.rmtree, tmp, True)
        for c, want in ((('backup', 'inspect', '--file', tmp / 'missing.zip'), 'BACKUP_NOT_FOUND'), (('backup', 'make', '--project', tmp / 'none'), 'PROJECT_NOT_FOUND'),
                        (('handoff', 'validate', '--file', tmp / 'missing.zip'), ''), (('import', '--from', tmp / 'none', '--home', tmp), 'PROJECT_NOT_FOUND')):
            with self.subTest(c):
                code, out, err = run_cli(*c); self.assertEqual(code, 2, (out, err)); self.assertIn(want, err); self.assertNotIn('Traceback', err)


if __name__ == '__main__': unittest.main()
