"""The six stabilization fixes: interrupted page creation, a failed language save, page creation failing twice, locked
project files at start, project paths on Windows, and forged pending changes. Processes are really ended, files are really
held; HUMAN steps are SIMULATED; pictures and stories are synthetic."""
import ctypes, hashlib, http.client, json, os, shutil, subprocess, sys, tempfile, time, unittest, unittest.mock
from pathlib import Path
from support import PRODUCT, PY, free_port
from test_studio import Studio
from test_creator_tools import picture
from test_story_projects import cli, EXAMPLE
from test_agent_parity import agent, connected
from sandwich_lettering import draft_store
from sandwich_studio import authoring, problems, project_init, story as st_mod, upgrade, workspace as ws
from sandwich_studio.version import VERSION

PIDX = 'NEW_COMIC'; COMMIT = project_init.COMMIT; CFG = 'sandwich-project.json'; MAS = 'sources/masters/MASTERS.json'; PG = 'PAGE_001'; REC = 'BOLD_FACE_QUALIFICATION.json'
NT = os.name == 'nt'


def up(b): return hashlib.sha256(b).hexdigest().upper()


def deny(path, share):
    """Really hold a file open in this process, sharing only what is asked (0 nothing, 1 read, 3 read and write)."""
    k = ctypes.WinDLL('kernel32', use_last_error=True); k.CreateFileW.restype = ctypes.c_void_p; k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.CreateFileW(str(path), 0x80000000, share, None, 3, 0x80, None); assert h not in (None, ctypes.c_void_p(-1).value), ctypes.get_last_error()
    class Held:
        def __enter__(self): return self
        def __exit__(self, *a): k.CloseHandle(h)
    return Held()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp(prefix='parity ')); q = cls.home / 'Base'; cls.art = cls.home / 'a.png'; cls.art.write_bytes(picture((1200, 1800)))
        cli('init', '--project', q, '--id', PIDX, '--name', 'New'); out, _ = cli('story', 'import', '--project', q, '--package', EXAMPLE); s = Studio(q).start()
        try: assert s.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': out['proposal_id'], 'base_version': None, 'acknowledge_consequences': True, 'confirmation': st_mod.CONFIRM_PHRASE})[0] == 200  # SIMULATED HUMAN
        finally: s.kill()
        cli('character', 'from-story', '--project', q); cls.base = q
    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.home, ignore_errors=True)
    def setUp(self): self.tmp = Path(tempfile.mkdtemp(prefix='parity ')); self.proj = self.tmp / 'My Comic'; shutil.copytree(self.base, self.proj); shutil.copy(type(self).art, self.tmp / 'a.png'); self.art = self.tmp / 'a.png'; self.sts = []; connected(self.proj)
    def tearDown(self):
        for s in self.sts: s.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)
    def studio(self): s = Studio(self.proj).start(); self.sts.append(s); return s
    def go(self, op, ok=True, **k): return agent(self.proj, op, ok=ok, project_id=PIDX, **k)
    def raw(self, op, **k):
        a = {'project_id': PIDX, 'instruction': 'Please do this.', **{x: str(y) for x, y in k.items()}}
        r = subprocess.run([PY, '-m', 'sandwich_studio', 'agent', '--started-in', str(self.proj), '--connection', connected(self.proj), 'run', op, *[f'{x}={y}' for x, y in a.items()]], cwd=str(PRODUCT), capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8'), timeout=400); return json.loads(r.stdout)
    def add(self, ok=True, page=PG): return self.go('page.add', ok, page=page, title='One', art_file=self.art, from_plan=True)
    def both(self): return (self.proj / CFG).read_bytes(), (self.proj / MAS).read_bytes()
    def snapshot(self, n='snap'): s = self.tmp / n; upgrade.snapshot(self.proj, s); return s
    def pages(self): return [p['id'] for p in self.go('project.status')['pages']]
    def bold(self, page=PG):
        s = self.go('lettering.show', page=page); b = s['balloons'][0]; out = []
        for style in ('BOLD', 'ITALIC', 'BOLD_ITALIC'):
            h = self.go('lettering.show', page=page)['head']; self.go('lettering.text_style', page=page, state_hash=h['hash'], revision=h['revision'], balloon=b['id'], words=b['text'].split(' ')[0], style=style)
        return True


class InterruptedPage(Base):
    def killed(self, where):
        """End the real process of a page creation at this point."""
        body = {'before_check': "a.qualify = lambda *x, **k: os._exit(7)",
                'during_check': "a.subprocess.run = lambda *x, **k: os._exit(7)",
                'after_check': "r = a.qualify\na.qualify = lambda *x, **k: (r(*x, **k), os._exit(7))",
                'writing_result': "d = a.draft_store.durable\na.draft_store.durable = lambda p, b: (Path(p).with_name(Path(p).name + '.tmp').write_bytes(b[:40]), os._exit(7)) if Path(p).name == a.RECEIPT else d(p, b)",
                'before_commit': "a._save = lambda *x: os._exit(7)",
                'writing_project': "d = a.draft_store.durable\na.draft_store.durable = lambda p, b: (Path(p).with_name(Path(p).name + '.tmp').write_bytes(b[:40]), os._exit(7)) if Path(p).name == 'sandwich-project.json' else d(p, b)",
                'after_commit': "s = a._save\na._save = lambda *x: (s(*x), os._exit(7))"}[where]
        code = 'import os, sys\nfrom pathlib import Path\nfrom sandwich_studio import authoring as a\n' + body + f"\na.add_page(sys.argv[1], '{PG}', 'One', art=sys.argv[2], from_plan=True)\n"
        r = subprocess.run([PY, '-c', code, str(self.proj), str(self.art)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=300); self.assertEqual(r.returncode, 7, r.stderr)

    def test_ended_at_every_stage_a_page_is_whole_or_not_there(self):
        for where in ('before_check', 'during_check', 'after_check', 'writing_result', 'before_commit', 'writing_project', 'after_commit'):
            with self.subTest(where):
                shutil.rmtree(self.proj); shutil.copytree(self.base, self.proj); before = self.both(); snap = self.snapshot('s_' + where); self.killed(where); there = where == 'after_commit'
                self.assertEqual(PG in json.loads((self.proj / CFG).read_bytes())['pages'], there); self.assertIn(upgrade.verify(self.proj, snap)['overall'], ('EXPECTED_PROJECT_CONTENT_CHANGE', 'IDENTICAL'))
                self.assertEqual(PG in self.pages(), there)
                if not there: self.assertEqual(self.both(), before); self.add()
                self.assertTrue((self.proj / 'pages' / PG / REC).is_file()); ws.Workspace(self.proj).page(PG); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE')
                if where in ('before_commit', 'after_commit'): self.assertTrue(self.bold())

    def test_a_page_an_earlier_version_left_without_its_check_is_completed_by_itself(self):
        self.add(); f = self.proj / 'pages' / PG / REC; good = f.read_bytes()
        for broken in (None, good[:100]):
            f.unlink() if broken is None else f.write_bytes(broken)
            if broken is None:
                out, _ = cli('doctor', '--project', self.proj, ok=False)
                out = json.loads(subprocess.run([PY, '-m', 'sandwich_studio', 'doctor', '--project', str(self.proj)], cwd=str(PRODUCT), capture_output=True, text=True).stdout); c = next(x for x in out['checks'] if x['check'] == 'page ' + PG); self.assertIn('bold and italic are not available', c['detail'])
            self.assertTrue(self.bold()); self.assertEqual(f.read_bytes(), good)
        f.unlink(); s = self.studio(); self.assertEqual(f.read_bytes(), good, 'a start completes it as well'); s.kill()
        x = json.loads(good); x['note'] = 'kept'; f.write_text(json.dumps(x)); now = f.read_bytes(); authoring.complete_fonts(ws.Workspace(self.proj)); self.assertEqual(f.read_bytes(), now, 'a whole record is never touched')

    def test_preview_matches_the_committed_content_after_recovery(self):
        self.killed('before_commit'); self.add(); self.bold(); h = self.go('lettering.show', page=PG)['head']; self.go('lettering.save_preview', page=PG, state_hash=h['hash'], revision=h['revision'])
        r = ws.Workspace(self.proj).saved_revision(PG, h['hash']); self.assertTrue(all(c['ok'] for c in r['checks']), r)
        svg = (self.proj / f"pages/{PG}/exports/{h['hash']}/lettering.svg").read_text(encoding='utf-8'); self.assertGreater(len(svg), 500); s = self.studio(); self.assertEqual(s.http.get('/api/page/' + PG)[0], 200)


class LanguageSave(Base):
    def lang(self, st=None): return self.go('project.status')['content_language'], (st.http.get('/api/project')[1]['content_language'] if st else None), json.loads((self.proj / CFG).read_bytes())['studio'].get('content_language') or 'en'

    def test_shown_is_what_is_saved_in_the_open_studio(self):
        st = self.studio(); self.assertEqual(self.go('project.set_language', language='fr')['content_language'], 'fr'); self.assertEqual(self.lang(st), ('fr', 'fr', 'fr'))
        self.assertIn('LANGUAGE_TAG_INVALID', self.go('project.set_language', False, language='not a tag')); self.assertEqual(self.lang(st), ('fr', 'fr', 'fr'))
        if NT:
            with open(self.proj / CFG, 'rb'):
                o = self.raw('project.set_language', language='de'); self.assertEqual((o['ok'], o['error'], o['existing_work_is_safe'], o['can_be_retried']), (False, 'PROJECT_CHANGE_NOT_MADE', True, True)); self.assertIn('PROJECT_FILE_LOCKED: sandwich-project.json', o['detail']); self.assertEqual(self.lang(st), ('fr', 'fr', 'fr'), 'a refused save is never shown')
        self.go('project.set_language', language='de'); self.assertEqual(self.lang(st), ('de', 'de', 'de')); st.kill(); self.assertEqual(self.lang()[0], 'de'); self.assertEqual(self.lang(self.studio()), ('de', 'de', 'de'))

    def test_an_interrupted_save_and_concurrent_changes(self):
        self.go('project.set_language', language='fr'); before = self.both()
        for body in ("d = ds.durable\nds.durable = lambda p, b: (Path(p).with_name(Path(p).name + '.tmp').write_bytes(b[:30]), os._exit(7)) if Path(p).name == 'sandwich-project.json' else d(p, b)",):
            code = 'import os, sys\nfrom pathlib import Path\nfrom sandwich_lettering import draft_store as ds\nfrom sandwich_studio import actions, workspace as ws, approvals\n' + body + f"\nw = ws.Workspace(sys.argv[1])\nactions.execute(actions.Context(w, approvals.Approvals(w)), 'project.set_language', {{'language': 'de', 'instruction': 'x'}}, '{PIDX}')\n"
            r = subprocess.run([PY, '-c', code, str(self.proj)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=120); self.assertEqual(r.returncode, 7, r.stderr)
        self.assertEqual(self.both(), before); self.assertEqual(self.lang()[0], 'fr'); st = self.studio()
        ps = [subprocess.Popen([PY, '-m', 'sandwich_studio', 'agent', '--started-in', str(self.proj), '--connection', connected(self.proj), 'run', op, 'project_id=' + PIDX, 'instruction=x', *a], cwd=str(PRODUCT), stdout=subprocess.PIPE, text=True) for op, a in (('project.set_language', ['language=pt-BR']), ('character.add', ['id=C_A', 'name=A']), ('character.add', ['id=C_B', 'name=B']), ('project.set_language', ['language=es']))]
        self.assertTrue(all(json.loads(p.communicate(timeout=120)[0])['ok'] for p in ps)); a, b, c = self.lang(st); self.assertEqual(a, b); self.assertEqual(b, c); self.assertIn(c, ('pt-BR', 'es')); self.assertLessEqual({'C_A', 'C_B'}, set(json.loads((self.proj / MAS).read_bytes())['masters'])); self.assertTrue(ws.Workspace(self.proj).masters()['catalog']['current'])


class PageFailsTwice(Base):
    def test_every_failure_in_a_row_says_what_really_happened(self):
        if not NT: self.skipTest('Windows')
        st = self.studio(); before = self.both()
        for n in range(3):
            with open(self.proj / CFG, 'rb'): o = self.raw('page.add', page=PG, title='One', art_file=self.art, from_plan='true')
            self.assertEqual((o['error'], o['existing_work_is_safe'], o['can_be_retried']), ('PAGE_NOT_CREATED', True, True), o); self.assertIn('PROJECT_FILE_LOCKED: sandwich-project.json', o['detail']); self.assertIn('Your work is safe', o['detail']); self.assertNotIn('removal', json.dumps(o)); self.assertNotIn('written down', json.dumps(o))
            self.assertEqual(self.both(), before); self.assertEqual(self.pages(), []); self.assertEqual(st.http.get('/api/project')[1]['pages'], []); self.assertFalse((self.proj / 'pages' / PG).exists())
        self.add(); self.assertEqual(self.pages(), [PG]); self.assertIn('PAGE_EXISTS', self.add(False))

    def test_a_failed_font_check_and_a_held_project_together(self):
        before = self.both(); w = lambda: authoring.add_page(self.proj, PG, 'One', art=str(self.art), from_plan=True)
        with authoring.held(self.proj):
            with unittest.mock.patch.object(authoring, 'qualify', side_effect=authoring.AuthoringError('FACE_QUALIFICATION_FAILED: test')), self.assertRaisesRegex(ValueError, 'PAGE_NOT_CREATED.*FACE_QUALIFICATION_FAILED'): w()
            with unittest.mock.patch.object(authoring, 'qualify', side_effect=subprocess.TimeoutExpired('x', 1)), self.assertRaisesRegex(ValueError, 'PAGE_NOT_CREATED.*in time'): w()
            real = draft_store.durable
            def full(p, b):
                if Path(p).name == REC: raise OSError(28, 'No space left on device')
                return real(p, b)
            with unittest.mock.patch.object(draft_store, 'durable', full), self.assertRaisesRegex(ValueError, 'PAGE_NOT_CREATED'): w()
            self.assertEqual(self.both(), before); self.assertFalse((self.proj / 'pages' / PG).exists())
            if NT:
                def fail(*a, **k): self.h = deny(self.proj / 'pages' / PG / 'INITIAL_STATE.json', 1); raise authoring.AuthoringError('FACE_QUALIFICATION_FAILED: test')
                with unittest.mock.patch.object(authoring, 'qualify', fail), self.assertRaisesRegex(ValueError, 'PAGE_NOT_CREATED.*FACE'): w()
                try:
                    with self.assertRaisesRegex(ValueError, 'PAGE_NOT_CREATED: the folder of an earlier attempt is still in use'): w()
                finally: self.h.__exit__()
            w(); self.assertIn(PG, json.loads((self.proj / CFG).read_bytes())['pages'])

    def test_a_committed_page_is_never_taken_away_and_an_unknown_outcome_is_called_unknown(self):
        real = authoring._save
        def late(w, m=None): real(w, m); raise KeyboardInterrupt
        with authoring.held(self.proj), unittest.mock.patch.object(authoring, '_save', late), self.assertRaises(KeyboardInterrupt): authoring.add_page(self.proj, PG, 'One', art=str(self.art), from_plan=True)
        self.assertEqual(self.pages(), [PG]); self.assertTrue(self.bold())
        if NT:
            def blind(w, m=None): self.h = deny(self.proj / CFG, 0); raise OSError(5, 'x')
            with authoring.held(self.proj), unittest.mock.patch.object(authoring, '_save', blind), self.assertRaisesRegex(ValueError, 'PAGE_STATE_UNKNOWN'): authoring.add_page(self.proj, 'PAGE_002', 'Two', art=str(self.art), from_plan=True)
            self.h.__exit__(); self.assertEqual(self.pages(), [PG])


class StartUp(Base):
    def serve(self, cwd=None):
        p = subprocess.Popen([PY, '-m', 'sandwich_studio', 'serve', '--project', str(self.proj), '--port', str(free_port())], cwd=str(PRODUCT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try: _, e = p.communicate(timeout=40); return p.returncode, e
        except subprocess.TimeoutExpired: p.kill(); p.communicate(); return None, ''

    def test_real_locks_and_damage_are_told_apart_and_nothing_is_touched(self):
        if not NT: self.skipTest('Windows')
        cases = [(CFG, 0, 'PROJECT_FILE_LOCKED: sandwich-project.json'), ('cache/STUDIO_WRITER.lock', 0, 'PROJECT_FILE_LOCKED: STUDIO_WRITER.lock')]
        for rel, share, want in cases:
            f = self.proj / rel; keep = f.read_bytes()
            with deny(f, share): code, e = self.serve(); self.assertEqual(code, 2, rel); self.assertIn(want, e); self.assertIn('Close that program', e); self.assertIn('Do not delete', e); self.assertNotIn('Traceback', e); a = self.raw('character.add', id='C_X', name='X'); self.assertFalse(a['ok']); self.assertEqual(a['error'], 'PROJECT_FILE_LOCKED', a); self.assertTrue(a['existing_work_is_safe'])
            self.assertEqual(f.read_bytes(), keep)
        with deny(self.proj / CFG, 0): r = json.loads(subprocess.run([PY, '-m', 'sandwich_studio', 'doctor', '--project', str(self.proj)], cwd=str(PRODUCT), capture_output=True, text=True).stdout); c = next(x for x in r['checks'] if x['check'] == 'project'); self.assertIn('PROJECT_FILE_LOCKED', c['detail']); self.assertIn('Close the program', c['fix']); _, r = cli('character', 'add', '--project', self.proj, '--id', 'C_X', '--name', 'x', ok=False); self.assertIn('PROJECT_FILE_LOCKED', r.stderr)
        s = self.studio(); code, e = self.serve(); self.assertEqual(code, 2); self.assertIn('SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING', e); self.assertNotIn('LOCKED', e); s.kill()
        f = self.proj / CFG; keep = f.read_bytes()
        for bad in (keep[:200], b'', b'\xff\xfe\x00', b'{"schema": "SANDWICH_STUDIO_PROJECT/v0.1-EXPERIMENT"}'): f.write_bytes(bad); code, e = self.serve(); self.assertEqual(code, 2, bad); self.assertIn('PROJECT_FILE_DAMAGED: sandwich-project.json', e); self.assertEqual(f.read_bytes(), bad)
        f.unlink(); code, e = self.serve(); self.assertEqual(code, 2); self.assertIn('PROJECT_FILE_MISSING', e); self.assertFalse(f.exists()); f.write_bytes(keep)
        me = subprocess.run(['whoami'], capture_output=True, text=True).stdout.strip()
        subprocess.run(['icacls', str(f), '/deny', me + ':(RD)'], capture_output=True, check=True)
        try: code, e = self.serve()
        finally: subprocess.run(['icacls', str(f), '/remove:d', me], capture_output=True, check=True)
        self.assertEqual(code, 2); self.assertIn('PROJECT_FILE_ACCESS_DENIED', e); self.assertEqual(f.read_bytes(), keep)
        self.assertIn('STARTUP_FAILED', problems.explain(OSError(99, 'something new'), self.proj, startup=True))

    def test_locks_are_named_the_same_way_through_the_open_studio_and_doctor(self):
        if not NT: self.skipTest('Windows')
        self.add(); st = self.studio(); f = self.proj / f'pages/{PG}/DIALOGUE_BINDING.json'
        def doc(): return json.loads(subprocess.run([PY, '-m', 'sandwich_studio', 'doctor', '--project', str(self.proj)], cwd=str(PRODUCT), capture_output=True, text=True).stdout)
        with deny(self.proj / MAS, 0):
            o = self.raw('character.add', id='C_A', name='A'); self.assertEqual((o['error'], o.get('existing_work_is_safe')), ('PROJECT_FILE_LOCKED', True), o); self.assertIn('MASTERS.json', o['detail']); c, b = st.http.get('/api/masters'); self.assertIn('PROJECT_FILE_LOCKED: MASTERS.json', b['error']); self.assertIn('PROJECT_FILE_LOCKED: MASTERS.json', json.dumps(doc()))
        with deny(f, 0): t = json.dumps(doc()); self.assertIn('PROJECT_FILE_LOCKED: DIALOGUE_BINDING.json', t); self.assertNotIn('Errno', t); self.assertNotIn(str(self.proj).replace(chr(92), chr(92) * 2), t.split('"project')[-1])
        st.kill()
        for bad in (b'{}', b'null', b'[]'): g = self.proj / 'pages' / PG / REC; good = g.read_bytes(); g.write_bytes(bad); authoring.complete_fonts(ws.Workspace(self.proj)); self.assertEqual(g.read_bytes(), good)
        self.assertEqual(list((self.proj / 'cache').glob('page-check-*')), [])

    def test_a_lock_while_an_interrupted_change_waits(self):
        if not NT: self.skipTest('Windows')
        cfg, mas = self.both(); c, new = leave(self.proj)
        with deny(self.proj / MAS, 1): code, e = self.serve(); self.assertEqual(code, 2); self.assertIn('PROJECT_CHANGE_NOT_FINISHED', e); self.assertIn('PROJECT_FILE_LOCKED: MASTERS.json', e); self.assertTrue(c.exists())
        s = self.studio(); self.assertEqual(self.both(), (cfg, mas)); self.assertFalse(c.exists())

    def test_the_start_script_starts_the_application_for_every_way_to_write_the_path(self):
        if not NT: self.skipTest('Windows')
        home = PRODUCT.parent; own = home / upgrade.ACTIVE; nested = self.tmp / 'deep folder' / 'inner one'; nested.mkdir(parents=True); p2 = nested / 'My Comic'; shutil.copytree(self.base, p2); bare = Path(tempfile.mkdtemp(prefix='parity-')); self.addCleanup(lambda: shutil.rmtree(bare, ignore_errors=True)); plain = bare / 'Plain'; shutil.copytree(self.base, plain)
        h = self.tmp / 'Studio Home'; h.mkdir(); (h / upgrade.ACTIVE).write_text(json.dumps({'active': {'folder': 'program'}})); subprocess.run(['cmd', '/c', 'mklink', '/J', str(h / 'program'), str(PRODUCT)], check=True, capture_output=True); self.addCleanup(lambda: os.path.lexists(h / 'program') and os.rmdir(h / 'program'))
        script = PRODUCT / 'scripts/start-studio.ps1'; b = chr(92); port = free_port(); sp = str(self.proj)
        for text, cwd, tail in ((f'"{sp}"', self.tmp, ''), (f'"{sp}{b}"', self.tmp, ''), (f'"{sp}{b}{b}"', self.tmp, ''), (f'"{p2}{b}"', h, ''), (f'{plain}', self.tmp, ''), (f'{plain}{b}', self.tmp, ''), (f'".{b}My Comic{b}"', self.tmp, ''), (f'"{sp}/"', self.tmp, ''), ('"' + sp + b + '"', self.tmp, 'last'), ('"' + sp + b + '"', PRODUCT, 'home')):
            port = free_port(); rest = f' -Port {port}'
            line = f'powershell -NoProfile -ExecutionPolicy Bypass -File "{script}" ' + (f'-StudioHome "{h}" -Port {port} -Project {text}' if tail == 'last' else f'-StudioHome "{h}" -Project {text}{rest}' if tail != 'home' else f'-Project "{sp}" -Port {port} -StudioHome "{h}{b}"')
            with self.subTest(line=text, cwd=str(cwd)[-10:], tail=tail):
                p = subprocess.Popen(line, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
                try:
                    got = None
                    for _ in range(60):
                        if p.poll() is not None: break
                        try: c = http.client.HTTPConnection('127.0.0.1', port, timeout=3); c.request('GET', '/api/health', headers={'Host': f'127.0.0.1:{port}'}); got = json.loads(c.getresponse().read()); break
                        except (OSError, ValueError): time.sleep(.5)
                    self.assertIsNotNone(got, p.stdout.read() if p.poll() is not None else 'no answer'); self.assertEqual(got['project_id'], PIDX)
                finally:
                    subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True); p.communicate()
        for bad in (f'"{sp}{b}" -StudioHome "{h}"', f'"{sp}{b}" extra words', f'"{self.tmp}{b}no such{b}"', f'"{sp}{b}" -Port {port} -Port 5'):
            r = subprocess.run(f'powershell -NoProfile -ExecutionPolicy Bypass -File "{script}" -StudioHome "{h}" -Project {bad}', cwd=str(self.tmp), capture_output=True, text=True, timeout=60); self.assertEqual((r.returncode, r.stderr), (2, ''), bad); self.assertRegex(r.stdout, 'PATH_QUOTES_UNCLEAR|USAGE|PROJECT_NOT_FOUND'); self.assertNotIn('Active version', r.stdout)
        self.assertFalse(own.exists() and 'program' == json.loads(own.read_text()).get('active', {}).get('folder'))


def leave(proj):
    """A character change that was really interrupted between its two files: (record, new catalog bytes)."""
    w = ws.Workspace(proj); m = json.loads((proj / MAS).read_bytes()); m['masters']['C_NEW'] = {'name': 'N', 'role': '', 'description': '', 'assets': []}; real = draft_store.durable
    class Ended(BaseException): pass
    def durable(p, b):
        if Path(p).name == CFG: raise Ended
        return real(p, b)
    with unittest.mock.patch.object(draft_store, 'durable', durable):
        try: project_init.save_config(proj, w.config, m)
        except Ended: pass
    return proj / 'cache' / COMMIT, project_init.text(m)


class PendingChange(Base):
    def settle(self):
        agent(self.proj, 'status'); return self.both()
    def set_aside(self): return sorted((self.proj / 'cache').glob('PROJECT_COMMIT.set-aside-*'))

    def test_a_real_interrupted_change_is_undone_and_can_be_made_again(self):
        snap = self.snapshot(); before = self.both(); c, new = leave(self.proj); self.assertEqual((self.proj / MAS).read_bytes(), new); self.assertEqual(project_init.pending(self.proj)[0], 'UNDO')
        v = upgrade.verify(self.proj, snap); self.assertEqual((v['overall'], v['integrity_failures']), ('RECOVERABLE_INCOMPLETE_TRANSACTION', [])); self.assertEqual(self.settle(), before); self.assertFalse(c.exists()); self.assertEqual(self.set_aside(), []); self.assertIn(new, [f.read_bytes() for f in (self.proj / 'cache').glob('PROJECT_COMMIT.undone-*.catalog.json')]); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'IDENTICAL' if not (self.proj / 'reviews/agent-actions').exists() else upgrade.verify(self.proj, snap)['overall'])
        self.go('character.add', id='C_NEW', name='N'); self.assertIn('C_NEW', json.loads((self.proj / MAS).read_bytes())['masters']); self.assertTrue(ws.Workspace(self.proj).masters()['catalog']['current'])

    def test_every_altered_or_forged_record_is_refused_and_changes_nothing(self):
        self.add(); snap = self.snapshot(); cfg, mas = self.both(); c, new = leave(self.proj); good = json.loads(c.read_bytes()); (self.proj / MAS).write_bytes(mas); self.assertEqual(project_init.pending(self.proj)[0], 'UNDO')
        def v(**k): return {**good, **k}
        def m(**k): return {**good, 'masters': {**good['masters'], **k}}
        x = json.loads(cfg); x['pages'] = {}; dropped = json.dumps(x); y = json.loads(cfg); y['pages'][PG]['title'] = 'forged'; y = json.dumps(y); z = json.loads(cfg); z['lettering']['font']['sha256'] = '0' * 64; z = json.dumps(z)
        def v1(t): return {'schema': 'SANDWICH_PROJECT_COMMIT/v1', 'project_id': PIDX, 'files': {CFG: {'before': up(cfg), 'after': up(t.encode()), 'text': t}}}
        forged = {'old format, page dropped': v1(dropped), 'old format, title': v1(y), 'old format, lettering': v1(z), 'new format carrying a project': {**good, 'files': v1(dropped)['files']}, 'other project': v(project_id='OTHER'), 'altered base revision': v(base_config='0' * 64), 'altered next revision': v(next_config=good['base_config']),
                  'operation': v(operation='APPROVE_PAGE_VERSION'), 'request': v(request='../../x'), 'no request': {k: w for k, w in good.items() if k != 'request'}, 'extra': v(approved_by='HUMAN'), 'schema': v(schema='x'), 'path': m(path=CFG), 'escaping path': m(path='../../evil.json'), 'absolute path': m(path='Q:/evil.json'),
                  'content': m(before_text=good['masters']['before_text'].replace('"', '\'', 1)), 'content with its own hash': m(before_text='{}', before=up(b'{}')), 'wrong type': v(masters=[]), 'number': 1, 'list': [], 'claims to be committed': v(base_config='1' * 64, next_config=up(cfg))}
        raws = {k: json.dumps(q).encode() for k, q in forged.items()}; raws.update({'cut off': json.dumps(good).encode()[:90], 'empty': b'', 'binary': b'\xff\x00\xfe', 'deep': b'[' * 200000})
        for k, raw in raws.items():
            with self.subTest(k):
                n = len(self.set_aside()); c.write_bytes(raw); self.assertEqual(project_init.pending(self.proj)[0], 'REFUSED'); r = upgrade.verify(self.proj, snap); self.assertEqual(r['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE'); self.assertIn('PENDING_CHANGE_NOT_AUTHENTIC', [q['kind'] for q in r['integrity_failures']]); self.assertIn('Stop working', r['next_step'])
                self.assertEqual(self.both(), (cfg, mas), 'verify only reads'); self.assertEqual(project_init.recover(self.proj), 'REFUSED'); self.assertEqual(self.both(), (cfg, mas)); self.assertFalse(c.exists()); kept = self.set_aside(); self.assertEqual(len(kept), n + 1); self.assertIn(raw, [f.read_bytes() for f in kept], 'the evidence is kept as it was'); self.assertFalse((self.tmp.parent / 'evil.json').exists())
        s = self.go('project.status'); self.assertEqual(len(s['refused_changes']), len(raws)); d = json.loads(subprocess.run([PY, '-m', 'sandwich_studio', 'doctor', '--project', str(self.proj)], cwd=str(PRODUCT), capture_output=True, text=True).stdout); self.assertIn('refused project changes', [q['check'] for q in d['checks']])
        c.mkdir(); self.assertEqual(project_init.pending(self.proj)[0], 'REFUSED'); self.assertEqual(self.settle(), (cfg, mas)); self.assertFalse(c.exists())

    def test_through_both_interfaces_a_forged_record_gains_nothing(self):
        self.add(); cfg, mas = self.both(); x = json.loads(cfg); x['pages'] = {}; t = json.dumps(x); raw = json.dumps({'schema': 'SANDWICH_PROJECT_COMMIT/v1', 'project_id': PIDX, 'files': {CFG: {'before': up(cfg), 'after': up(t.encode()), 'text': t}}}); c = self.proj / 'cache' / COMMIT
        c.write_text(raw); st = self.studio(); self.assertEqual([p['id'] for p in st.http.get('/api/project')[1]['pages']], [PG]); self.assertFalse(c.exists()); c.write_text(raw); self.assertEqual(self.pages(), [PG]); self.go('project.set_language', language='fr'); self.assertEqual([p['id'] for p in st.http.get('/api/project')[1]['pages']], [PG])
        c.write_text(raw); self.go('character.add', id='C_A', name='A'); self.assertEqual(list(json.loads((self.proj / CFG).read_bytes())['pages']), [PG]); self.assertEqual(len(self.set_aside()), 3); self.assertEqual(agent(self.proj, 'status')['decisions_waiting_for_the_human'], [])
        st.kill(); self.sts.clear(); c.write_text(raw); r = subprocess.run([PY, '-m', 'sandwich_studio', 'character', 'add', '--project', str(self.proj), '--id', 'C_B', '--name', 'B', '--connection', connected(self.proj)], cwd=str(PRODUCT), capture_output=True, text=True); self.assertEqual(r.returncode, 0); self.assertIn('was refused and kept aside', r.stderr)

    def test_a_forged_record_never_hides_tampering_and_never_takes_a_lock(self):
        snap = self.snapshot(); cfg, mas = self.both(); c, new = leave(self.proj); left = c.read_bytes()
        (self.proj / MAS).write_bytes(new.replace(b'"N"', b'"Evil"')); self.assertEqual(project_init.pending(self.proj)[0], 'REFUSED'); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE')
        q = json.loads(left); q['masters']['after'] = up((self.proj / MAS).read_bytes()); c.write_text(json.dumps(q, ensure_ascii=False), encoding='utf-8'); self.assertEqual(self.settle(), (cfg, mas), 'a record that fits can only give back what the committed project binds')
        x = json.loads(cfg); x['title'] = 'forged'; (self.proj / CFG).write_text(json.dumps(x)); c.write_bytes(left); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE'); (self.proj / CFG).write_bytes(cfg); c.unlink()
        (self.proj / MAS).write_bytes(mas + b' '); self.assertIn('CHARACTER_CATALOG_ALTERED', self.go('character.add', False, id='C_A', name='A')); self.go('project.set_language', language='fr'); self.assertFalse(ws.Workspace(self.proj).masters()['catalog']['current'], 'an altered catalog is not made valid by another change'); (self.proj / MAS).write_bytes(mas); self.assertTrue(ws.Workspace(self.proj).masters()['catalog']['current'])

    def test_a_held_record_gives_no_verdict_and_no_change(self):
        if not NT: self.skipTest('Windows')
        snap = self.snapshot(); c, new = leave(self.proj); before = self.both()
        with deny(c, 0):
            with self.assertRaises(OSError): upgrade.verify(self.proj, snap)
            _, r = cli('upgrade', 'verify', '--project', self.proj, '--snapshot', snap, ok=False); self.assertIn('PROJECT_IN_USE: no verdict', r.stderr); o = self.raw('character.add', id='C_Q', name='q'); self.assertEqual((o['ok'], o['error']), (False, 'PROJECT_CHANGE_NOT_FINISHED')); self.assertEqual(self.both(), before)
        self.settle(); self.assertTrue(ws.Workspace(self.proj).masters()['catalog']['current'])


class OtherPendingSteps(unittest.TestCase):
    """Forged decision, draft and preview steps. The decision copies are made by real (SIMULATED HUMAN) decisions first."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='parity ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj)
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)
    def files(self): return {p.relative_to(self.tmp).as_posix(): p.read_bytes() for p in sorted(self.tmp.rglob('*')) if p.is_file() and '/cache/' not in p.as_posix() and p.name not in ('WRITER.lock', 'FACE_CATALOG.json', 'SERVICE_SESSION.json', 'STUDIO_WRITER.lock') and 'snap' not in p.relative_to(self.tmp).parts}

    def test_a_forged_decision_step_never_writes_or_deletes_anything(self):
        snap = self.tmp / 'snap'; upgrade.snapshot(self.proj, snap); d = self.proj / 'reviews' / PG; none = {'revision': 0, 'hash': None, 'status': 'NO_DECISIONS', 'version_id': None}; nf = dict(none, status='NO_FINAL'); cfg = json.loads((self.proj / CFG).read_bytes()); cfg['title'] = 'forged'; art = json.loads((self.proj / f'pages/{PG}/INITIAL_STATE.json').read_bytes())['registration']['source']['path']
        for final in (False, True):
            f = d / 'final' if final else d; f.mkdir(parents=True, exist_ok=True); (f / 'x.bin').write_bytes(json.dumps(cfg).encode()); j = f / 'PROJECTION_PENDING.json'; a = 'final' if final else 'selected'; two = [f'{a}/{PG}.png', f'{a}/{PG}_{"FINAL" if final else "SELECTION"}_RECORD.md']; o = nf if final else none
            ev = {'page': PG, 'project_id': cfg['project_id'], 'revision': 1, 'previous': None, 'status': 'FINAL_APPOINTED' if final else 'HUMAN_REVIEW_APPROVED', 'version_id': '0' * 64, 'selected_copy_sha256': '0' * 64}; eh = ws.digest(ev); (f / 'events').mkdir(); (f / 'events' / f'{eh}.json').write_bytes(ws.canonical(ev)); nh = {'revision': 1, 'hash': eh, 'status': ev['status'], 'version_id': '0' * 64}
            for k, q in {'replaces the project': {'backups': {CFG: 'x.bin'}, 'absent_targets': [], 'target_hashes': {}, 'new_head': {'hash': 'A' * 64}}, 'deletes artwork': {'backups': {}, 'absent_targets': [art], 'target_hashes': {art: up((self.proj / art).read_bytes())}, 'new_head': {'hash': 'A' * 64}},
                         'installs a decision': {'backups': {f'reviews/{PG}/CURRENT.json': 'x.bin'}, 'absent_targets': [], 'target_hashes': {}, 'new_head': nh}, 'own event, project file': {'backups': {CFG: f'prior_projections/{eh}/image.png'}, 'absent_targets': two, 'target_hashes': {two[0]: '0' * 64, two[1]: '0' * 64}, 'new_head': nh},
                         'own event, copy without decision': {'backups': {two[0]: f'prior_projections/{eh}/image.png'}, 'absent_targets': [two[1]], 'target_hashes': {two[0]: '0' * 64, two[1]: '0' * 64}, 'new_head': nh}, 'claims to be done': {'backups': {}, 'absent_targets': two, 'target_hashes': {}, 'new_head': dict(o)}, 'nothing': {}}.items():
                with self.subTest(k, final=final):
                    before = self.files(); j.write_text(json.dumps({'old_head': o, **q})); raw = j.read_bytes(); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE'); st = agent(self.proj, 'status'); self.assertFalse(j.exists()); kept = list(f.glob('REFUSED_*.json')); self.assertEqual([x.read_bytes() for x in kept], [raw]); self.assertIn(kept[0].relative_to(self.proj).as_posix(), st['refused_changes']); kept[0].unlink(); self.assertEqual(self.files(), before)
            shutil.rmtree(d)

    def test_a_genuine_interrupted_decision_never_locks_the_page(self):
        from sandwich_studio import approvals as ap
        def A(): return ap.Approvals(ws.Workspace(self.proj))
        h = agent(self.proj, 'lettering.show', page=PG)['head']; agent(self.proj, 'lettering.save_preview', page=PG, state_hash=h['hash'], revision=h['revision']); v = A().prepare(PG, h['hash'], h['revision'])['version_id']
        def req(**k): n = A().head(PG); return {'approval_revision': n['revision'], 'approval_base_hash': n['hash'], 'version_id': v, 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': True, **k}
        def fin(**k): n, f = A().head(PG), A().final_head(PG); return {'final_revision': f['revision'], 'final_base_hash': f['hash'], 'version_id': n['version_id'], 'approval_event': n['hash'], 'confirmation': ap.FINAL_PHRASE, 'approver': 'x', 'layout_reference': 'x', 'final_qa_reference': 'x', **k}
        def end(stage, ex):
            def f(x):
                if x == stage: raise ex
            return f
        img, rec = self.proj / f'selected/{PG}.png', self.proj / f'selected/{PG}_SELECTION_RECORD.md'
        img.parent.mkdir(exist_ok=True); img.write_bytes(b'old'); rec.write_text('old')  # copies without a decision
        for ex in (KeyboardInterrupt(), OSError(5, 'x')):
            with self.assertRaises(ap.NotRecorded if isinstance(ex, OSError) else type(ex)): A().apply(PG, req(), 'APPROVE', fault=end('after_image', ex))
            self.assertEqual(A().status(PG)['status'], 'NO_DECISIONS')
        A().apply(PG, req(), 'APPROVE'); self.assertTrue(A().status(PG)['selected_copy_intact'])
        def alter(k): (img.write_bytes(b'changed') if k == 'image' else rec.write_text('changed') if k == 'record' else (img.unlink(), rec.unlink()))
        for k in ('image', 'record', 'both gone'):
            for ex in (KeyboardInterrupt(), OSError(5, 'x')):
                with self.subTest(k, ex=type(ex).__name__):
                    alter(k); head = A().head(PG)
                    with self.assertRaises(ap.NotRecorded if isinstance(ex, OSError) else type(ex)): A().apply(PG, req(), 'APPROVE', fault=end('after_image', ex))
                    self.assertEqual({x: A().status(PG)[x] for x in head}, head, 'the recorded decision stands'); A().apply(PG, req(), 'APPROVE'); self.assertTrue(A().status(PG)['selected_copy_intact'])
        if NT:
            img.write_bytes(b'changed')
            with deny(img, 3), self.assertRaises(ap.NotRecorded): A().apply(PG, req(), 'APPROVE')
            A().status(PG); A().apply(PG, req(), 'APPROVE'); self.assertTrue(A().status(PG)['selected_copy_intact'])
        with self.assertRaises(KeyboardInterrupt): A().appoint_final(PG, fin(), fault=end('after_image', KeyboardInterrupt()))
        self.assertEqual(A().final_status(PG)['status'], 'NO_FINAL'); self.assertFalse((self.proj / f'final/{PG}.png').exists()); A().appoint_final(PG, fin()); self.assertTrue(A().final_status(PG)['final_copy_intact'])
        real, n = ap.atomic, A().head(PG)
        for stop in (f'{PG}.png', f'{PG}_SELECTION_RECORD.md'):  # the undo is ended as well, between any two files
            with self.subTest('undo ended', at=stop):
                def before_head(p, b):
                    if Path(p).name == 'CURRENT.json': raise KeyboardInterrupt
                    return real(p, b)
                def in_undo(p, b):
                    if Path(p).name == stop: raise KeyboardInterrupt
                    return real(p, b)
                with unittest.mock.patch.object(ap, 'atomic', before_head), self.assertRaises(KeyboardInterrupt): A().apply(PG, req(confirmation=ap.WITHDRAW_PHRASE), 'WITHDRAW')
                with unittest.mock.patch.object(ap, 'atomic', in_undo), self.assertRaises(KeyboardInterrupt): A().recover(PG)
                self.assertEqual(A().recover(PG), 'ROLLED_BACK'); self.assertEqual(A().head(PG), n); self.assertTrue(A().status(PG)['selected_copy_intact'])
        def after(x):
            if x == 'after_head': raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt): A().apply(PG, req(), 'APPROVE', fault=after)
        img.unlink(); n = A().head(PG); self.assertEqual(A().recover(PG), 'ROLLED_FORWARD'); self.assertEqual(A().head(PG), n); self.assertTrue(A().status(PG)['selected_copy_intact'])  # the recorded decision makes its copy again; no new decision is asked for
        img.write_bytes(b'changed')
        with self.assertRaises(KeyboardInterrupt): A().apply(PG, req(confirmation=ap.WITHDRAW_PHRASE), 'WITHDRAW', fault=end('after_image', KeyboardInterrupt()))
        A().status(PG); A().apply(PG, req(confirmation=ap.WITHDRAW_PHRASE), 'WITHDRAW'); self.assertEqual(A().status(PG)['status'], 'WITHDRAWN'); self.assertTrue(A().final_status(PG)['final_copy_intact'])

    def test_records_that_are_not_records_stop_nothing(self):
        agent(self.proj, 'lettering.show', page=PG); snap = self.tmp / 'snap'; upgrade.snapshot(self.proj, snap); c = self.proj / f'pages/{PG}/draft/commit.next.json'; head = json.loads((c.parent / 'head.json').read_bytes())
        for raw in (b'[' * 200000, b'[]', b'1', bytes([255, 254]), draft_store.canonical({'head': {**head, 'hash': '0' * 64}, 'entry': {'base_hash': '1' * 64, 'new_hash': '0' * 64}})):
            c.write_bytes(raw); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE'); n = len(list(c.parent.glob('commit.[dr]*-*.json'))); self.assertTrue(agent(self.proj, 'status')['refused_changes']); self.assertFalse(c.exists()); self.assertEqual(len(list(c.parent.glob('commit.[dr]*-*.json'))), n + 1)
        j = self.proj / 'reviews' / PG; j.mkdir(parents=True, exist_ok=True); (j / 'PROJECTION_PENDING.json').write_bytes(b'[' * 200000); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE'); agent(self.proj, 'status'); self.assertTrue(list(j.glob('REFUSED_*')))
        q = self.proj / f'pages/{PG}/exports/.previous-x-1'; q.mkdir(parents=True); (q / 'RECEIPT.json').write_bytes(b'[' * 200000); agent(self.proj, 'status')

    def test_no_step_hides_behind_another_one(self):
        snap = self.tmp / 'snap'; upgrade.snapshot(self.proj, snap); (self.proj / 'reviews' / PG).mkdir(parents=True, exist_ok=True); (self.proj / 'reviews' / PG / 'PROJECTION_PENDING.json').write_text('{}'); leave(self.proj); r = upgrade.verify(self.proj, snap); self.assertEqual(r['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE'); self.assertIn('INTERRUPTED_WRITE', str(r['problems']))

    def test_a_forged_preview_folder_never_leaves_the_project(self):
        from sandwich_lettering import export_store as xs
        victim = self.tmp / 'victim_dir'; victim.mkdir(); (victim / 'mine.txt').write_text('mine'); ex = self.proj / f'pages/{PG}/exports'; h = 'aaaaaaaaaaaaaaaa/../../../../../victim_dir'; h += '/.' * ((64 - len(h)) // 2); h = h.ljust(64, '/'); q = ex / '.previous-x-1'; q.mkdir(parents=True); png = xs.PNG + b'x' * 20 + b'IEND' + b'1234'
        for n in xs.IMAGES: (q / n).write_bytes(png)
        (q / 'lettering.svg').write_text('<svg/>'); (q / 'scene.json').write_text(json.dumps({'state_hash': h})); (q / 'RECEIPT.json').write_text(json.dumps({'state_hash': h, 'files': {n: up((q / n).read_bytes()) for n in xs.REQUIRED}})); self.assertEqual(len(h), 64)
        self.assertIsNone(xs.receipt(q)); self.assertIsNone(xs.complete(q)); self.assertEqual(xs.hashes(ex), []); agent(self.proj, 'status'); self.assertEqual((victim / 'mine.txt').read_text(), 'mine'); self.assertEqual([x.name for x in victim.iterdir()], ['mine.txt'])

    def test_a_forged_draft_step_adds_no_history(self):
        agent(self.proj, 'lettering.show', page=PG); d = self.proj / f'pages/{PG}/draft'; head = json.loads((d / 'head.json').read_bytes()); h = d / 'history.jsonl'; before = h.read_bytes() if h.is_file() else b''; snap = self.tmp / 'snap'; upgrade.snapshot(self.proj, snap)
        (d / 'commit.next.json').write_bytes(draft_store.canonical({'head': head, 'entry': {'actor': 'HUMAN', 'operation': 'MOVE', 'base_hash': head['hash'], 'new_hash': head['hash']}})); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE'); agent(self.proj, 'status'); self.assertEqual(h.read_bytes() if h.is_file() else b'', before); self.assertFalse((d / 'commit.next.json').exists()); self.assertTrue(list(d.glob('commit.refused-*')))

    def test_a_planted_hard_link_is_never_written_through(self):
        if not NT: self.skipTest('Windows')
        out = self.tmp / 'outside.txt'; out.write_text('mine'); os.link(out, self.proj / (MAS + '.tmp')); os.link(out, self.proj / (CFG + '.tmp')); agent(self.proj, 'character.add', id='C_A', name='A'); self.assertEqual(out.read_text(), 'mine')


if __name__ == '__main__': unittest.main()
