"""Phase 3A Studio workspace: project init, generic project model, Pages/Story/Masters/Review read side, and the
integrated journey through a real Studio process that runs the qualified lettering core as its per-page editor.

Channel note: the lettering core's HUMAN browser channel is never forged here (edits use its agent channel, as
in the other suites). The Studio's own open/close-editor navigation actions are browser-only too; the tests send
the same-origin headers a browser sends for those two navigation actions only. They carry no creative authority."""
import hashlib, http.client, json, os, re, shutil, socket, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from support import PRODUCT, PY, free_port
from sandwich_studio import project_init, workspace as ws


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def tree_hashes(root, sub):
    return {str(p.relative_to(root)): sha(p) for p in sorted((Path(root) / sub).rglob('*')) if p.is_file()}


class Http:
    def __init__(self, port): self.port = port
    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=180); data = None if body is None else json.dumps(body).encode()
        h = {'Host': f'127.0.0.1:{self.port}', **(headers or {})}
        if data is not None: h.update({'Content-Type': 'application/json', 'Content-Length': str(len(data))})
        c.request(method, path, body=data, headers=h); r = c.getresponse(); raw = r.read(); c.close(); return r.status, raw
    def get(self, path):
        s, raw = self.req('GET', path); return s, (json.loads(raw) if raw[:1] in (b'{', b'[') else raw)


EDITORS = {}  # editor port -> project: the raw channel must name exactly the project it means


def binding(root):
    from sandwich_lettering.project import place
    return place(root, json.loads((Path(root) / 'sandwich-project.json').read_text(encoding='utf-8'))['project_id'])


class Studio:
    def __init__(self, project):
        self.project = project; self.port = free_port(); self.editor_port = free_port(); self.proc = None; self.answer_file = Path(tempfile.mkdtemp(prefix='answer ')) / 'answer.txt'
    def start(self):
        env = dict(os.environ); env.pop('SANDWICH_STUDIO_PROJECT', None)
        self.proc = subprocess.Popen([PY, str(PRODUCT / 'tests/studio_runner.py'), str(self.answer_file), 'serve', '--project', str(self.project), '--port', str(self.port), '--editor-port', str(self.editor_port)],
                                     cwd=str(PRODUCT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        EDITORS[self.editor_port] = self.project; self.http = Http(self.port); deadline = time.time() + 60
        while time.time() < deadline:
            if self.proc.poll() is not None: raise RuntimeError(self.proc.stderr.read().decode())
            try:
                s, body = self.http.req('GET', '/')
                if s == 200: self.token = re.search(r"STUDIO_SESSION='([0-9a-f]+)'", body.decode()).group(1); return self
            except OSError: time.sleep(.3)
        raise RuntimeError('studio did not start')
    def post(self, path, body, yes=False):  # a browser-shaped request; the window on the desktop is answered YES or NO
        self.answer_file.write_text('YES' if yes else 'NO'); s, raw = self.http.req('POST', path, body, {'X-Session': self.token, 'Origin': f'http://127.0.0.1:{self.port}', 'Sec-Fetch-Site': 'same-origin'}); self.answer_file.write_text('NO'); return s, json.loads(raw)
    def nav(self, path, body): return self.post(path, body, True)  # SIMULATED HUMAN: the browser request and Yes in the window
    def asked(self): f = self.answer_file.with_suffix('.log'); return f.read_text(encoding='utf-8') if f.is_file() else ''
    def kill(self):
        if self.proc and self.proc.poll() is None: self.proc.kill(); self.proc.wait(30)
        for s in (self.proc.stdout, self.proc.stderr): s.close()


class Editor:
    """The lettering core's agent channel on the editor port (token read from its page, as the existing suites do)."""
    def __init__(self, port):
        self.port = port; self.http = Http(port); s, body = self.http.req('GET', '/'); assert s == 200
        self.token = re.search(r"LOCAL_SESSION='([0-9a-f]+)'", body.decode()).group(1)
    def state(self): return self.http.get('/api/state')[1]
    def command(self, q, token=None):
        s, raw = self.http.req('POST', '/api/command', {'binding': binding(EDITORS[self.port]), **q}, {'X-Session': token or self.token}); return s, (json.loads(raw) if raw[:1] == b'{' else raw)


def port_open(port):
    with socket.socket() as s:
        s.settimeout(1); return s.connect_ex(('127.0.0.1', port)) == 0


class ProjectInit(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.mkdtemp(prefix='studio init ')
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def test_skeleton_has_every_required_part_and_only_relative_paths(self):
        dest, cfg = project_init.skeleton(Path(self.tmp) / 'new project', 'MY_COMIC', 'My comic')
        for d in ws.DIRS: self.assertTrue((dest / d).is_dir(), d)
        w = ws.Workspace(dest)
        self.assertEqual((w.config['project_id'], w.studio['display_name'], w.studio['schema']), ('MY_COMIC', 'My comic', ws.STUDIO_SCHEMA))
        self.assertEqual(w.page_ids(), []); self.assertEqual(w.story()['state'], 'CURRENT'); self.assertEqual(w.masters()['masters'], [])
        text = (dest / 'sandwich-project.json').read_text(encoding='utf-8')
        self.assertNotIn(json.dumps(str(dest))[1:-1], text); self.assertNotIn(dest.name, text)
        def walk(v):
            if isinstance(v, dict): [walk(x) for k, x in v.items() if k not in ('sha256',)]
            elif isinstance(v, list): [walk(x) for x in v]
            elif isinstance(v, str) and '/' in v: self.assertFalse(Path(v).is_absolute() or ':' in v or '..' in v.split('/'), v)
        walk(json.loads(text))

    def test_project_config_with_bad_page_ids_or_directories_is_refused(self):
        dest, cfg = project_init.skeleton(Path(self.tmp) / 'p', 'MY_COMIC', 'My comic')
        good = (dest / 'sandwich-project.json').read_text(encoding='utf-8')
        for mutate, code in ((lambda c: c['pages'].update({'X/../../sources': {'workspace': 'pages/X/../../sources', 'title': 't', 'order': 1}}), 'PROJECT_PATH_MUST_BE_RELATIVE|PAGE_ID_INVALID'),
                             (lambda c: c['studio']['directories'].update({'cache': 'sources'}), 'PROJECT_DIRECTORY_NOT_CANONICAL')):
            c = json.loads(good); mutate(c); (dest / 'sandwich-project.json').write_text(json.dumps(c), encoding='utf-8')
            with self.assertRaisesRegex(Exception, code): ws.Workspace(dest)
        (dest / 'sandwich-project.json').write_text(good, encoding='utf-8'); ws.Workspace(dest)

    def test_init_refuses_to_overwrite_or_to_write_inside_the_product(self):
        d = Path(self.tmp) / 'existing'; d.mkdir(); (d / 'keep.txt').write_text('user data')
        with self.assertRaisesRegex(project_init.InitError, 'DESTINATION_NOT_EMPTY'): project_init.skeleton(d, 'MY_COMIC', 'x')
        self.assertEqual((d / 'keep.txt').read_text(), 'user data')
        with self.assertRaisesRegex(project_init.InitError, 'PROJECT_INSIDE_PRODUCT'): project_init.skeleton(PRODUCT / 'never-created', 'MY_COMIC', 'x')
        self.assertFalse((PRODUCT / 'never-created').exists())
        for bad in ('my_comic', 'A', '../X', 'X' * 60):
            with self.assertRaisesRegex(project_init.InitError, 'PROJECT_ID_INVALID'): project_init.skeleton(Path(self.tmp) / 'n', bad, 'x')

    def test_failed_demo_init_leaves_no_partial_project(self):
        dest = Path(self.tmp) / 'demo'
        with self.assertRaises(Exception): project_init.demo(dest, python=str(Path(self.tmp) / 'no-such-python.exe'))
        self.assertFalse(dest.exists()); self.assertEqual(list(Path(self.tmp).iterdir()), [])

    def test_workspace_refuses_a_project_inside_the_product(self):
        with self.assertRaisesRegex(ws.WorkspaceError, 'PROJECT_INSIDE_PRODUCT'): ws.Workspace(PRODUCT / 'examples' / 'synthetic-project')


class DemoProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='studio demo '); cls.root = project_init.demo(Path(cls.tmp) / 'Kettle Lighthouse'); cls.w = ws.Workspace(cls.root)
    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_pages_story_masters_are_generic_project_data(self):
        w = self.w; self.assertEqual(w.page_ids(), ['PAGE_001', 'PAGE_002'])
        s = w.summary(); self.assertEqual([p['lettering_state'] for p in s['pages']], ['NOT_STARTED', 'NOT_STARTED'])
        st = w.story(); self.assertEqual(st['state'], 'CURRENT'); self.assertIn('Ottilie Brask', st['text']); self.assertEqual(set(st['pages']), {'PAGE_001', 'PAGE_002'})
        m = {x['id']: x for x in w.masters()['masters']}; self.assertEqual(set(m), {'OTTILIE_BRASK', 'PIM'})
        self.assertEqual(m['PIM']['assigned_pages'], ['PAGE_001', 'PAGE_002']); self.assertTrue(all(a['current'] for x in m.values() for a in x['assets']))
        for p in w.page_ids(): self.assertTrue((w.page_dir(p) / 'BOLD_FACE_QUALIFICATION.json').is_file(), 'face qualification receipt written by the core tool')

    def test_path_and_identity_validation_fails_closed(self):
        w = self.w
        for bad in ('../sandwich-project.json', 'C:/x.png', 'assets/../../x.png', 'sandwich-project.json'):
            with self.assertRaises(ws.WorkspaceError): w.asset_file(bad)
        with self.assertRaisesRegex(ws.WorkspaceError, 'PAGE_NOT_IN_PROJECT'): w.page('PAGE_999')
        with self.assertRaisesRegex(ws.WorkspaceError, 'REVISION_HASH_INVALID'): w.saved_revision('PAGE_001', '../../x')
        with self.assertRaisesRegex(ws.WorkspaceError, 'EXPORT_FILE_NOT_ALLOWED'): w.export_file('PAGE_001', 'A' * 64, 'RECEIPT.json')

    def test_stale_story_binding_is_reported_not_hidden(self):
        tmp = Path(tempfile.mkdtemp(prefix='studio stale ')); root = tmp / 'p'; shutil.copytree(self.root, root)
        try:
            (root / 'sources/story/SCENE.md').write_text('changed outside the binding', encoding='utf-8')
            self.assertEqual(ws.Workspace(root).story()['state'], 'STALE_SOURCE_BINDING')
        finally: shutil.rmtree(tmp, ignore_errors=True)


class IntegratedJourney(unittest.TestCase):
    """New project -> Studio -> open page in the lettering core -> edit -> save checkpoint -> review -> close -> reopen."""
    def test_full_journey_close_and_reopen(self):
        tmp = Path(tempfile.mkdtemp(prefix='studio journey ')); root = project_init.demo(tmp / 'Kettle Lighthouse')
        protected_before = {**tree_hashes(root, 'assets'), **tree_hashes(root, 'sources'), 'config': sha(root / 'sandwich-project.json')}
        st = Studio(root).start()
        try:
            s, proj = st.http.get('/api/project'); self.assertEqual((s, proj['project_id'], proj['editor']['page']), (200, 'KETTLE_LIGHTHOUSE_DEMO', None))
            self.assertEqual(st.http.get('/api/story')[1]['state'], 'CURRENT'); self.assertEqual(len(st.http.get('/api/masters')[1]['masters']), 2)
            s, img = st.http.req('GET', '/asset?path=assets/art/PAGE_001_ART.png'); self.assertEqual((s, img[:4]), (200, b'\x89PNG'))
            self.assertEqual(st.http.req('GET', '/asset?path=sandwich-project.json')[0], 409)
            # navigation actions refuse non-browser origins
            self.assertEqual(st.http.req('POST', '/human/open-lettering', {'page': 'PAGE_001'}, {'X-Session': st.token})[0], 409)
            self.assertEqual(st.http.req('POST', '/human/open-lettering', {'page': 'PAGE_001'})[0], 403)
            s, r = st.nav('/human/open-lettering', {'page': 'PAGE_001'}); self.assertEqual(s, 200, r); self.assertEqual(r['head']['revision'], 0)
            ed = Editor(st.editor_port); s0 = ed.state(); self.assertEqual(s0['project_id'], 'KETTLE_LIGHTHOUSE_DEMO'); b = s0['state']['balloons'][0]
            self.assertEqual(b['id'], 'PAGE_001_P1_B1')
            base = {'base_hash': s0['head']['hash'], 'revision': s0['head']['revision']}
            s, m = ed.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [b['origin_micropt'][0] + 4000000, b['origin_micropt'][1] + 3000000], **base}); self.assertEqual(s, 200, m)
            s, stale = ed.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [1, 1], **base}); self.assertEqual((s, stale.get('error')), (409, 'STATE_CONFLICT_STALE_WRITE'))
            s, scale = ed.command({'operation': 'BODY_SCALE', 'balloon_id': b['id'], 'value_ppm': 1100000, 'base_hash': m['head']['hash'], 'revision': m['head']['revision']}); self.assertEqual(s, 200, scale)
            s, ex = ed.command({'operation': 'EXPORT'}); self.assertEqual(s, 200, ex); h = ex['state_hash']; self.assertEqual(ex['revision'], 2)
            # Pages + Review see the exact saved revision
            pg = st.http.get('/api/page/PAGE_001')[1]
            self.assertEqual((pg['lettering']['head']['revision'], pg['lettering']['head']['hash']), (2, h))
            self.assertEqual([r['operation'] for r in pg['lettering']['revisions']], ['MOVE', 'BODY_SCALE'])
            self.assertEqual([(r['state_hash'], r['verified']) for r in pg['saved_revisions']], [(h, True)])
            rv = st.http.get(f'/api/page/PAGE_001/revision/{h}')[1]
            self.assertTrue(rv['verified'] and all(c['ok'] for c in rv['checks'])); self.assertEqual((rv['review_state'], rv['receipt']['status']), ('WORKING', 'TEST_ONLY_NOT_ACCEPTED_NOT_PROMOTED'))
            self.assertEqual(rv['codex_handoff_draft']['status'], 'INERT_NOT_SENT'); self.assertIsInstance(rv['findings'], list)
            s, png = st.http.req('GET', rv['files']['REVIEW.png']); self.assertEqual(s, 200)
            c = http.client.HTTPConnection('127.0.0.1', st.port, timeout=60); c.request('GET', rv['files']['lettering.svg'], headers={'Host': f'127.0.0.1:{st.port}'}); resp = c.getresponse(); resp.read(); c.close()
            self.assertIn('sandbox', resp.getheader('Content-Security-Policy') or '', 'project files are served sandboxed (no script in the Studio origin)')
            self.assertEqual(hashlib.sha256(png).hexdigest(), rv['receipt']['files']['REVIEW.png'].lower(), 'preview served is the receipt-bound file')
            # no approval path exists
            self.assertEqual(st.nav('/human/approve', {'page': 'PAGE_001', 'state_hash': h})[1]['error'], 'ENDPOINT_NOT_ALLOWED')
            # switching page stops the previous editor; its token no longer writes anything
            old_token = ed.token
            s, r2 = st.nav('/human/open-lettering', {'page': 'PAGE_002'}); self.assertEqual(s, 200, r2)
            ed2 = Editor(st.editor_port); self.assertEqual(ed2.state()['state']['page'], 'PAGE_002')
            s, _ = ed2.command({'operation': 'MOVE', 'balloon_id': 'PAGE_001_P1_B1', 'origin_micropt': [1, 1], 'base_hash': h, 'revision': 2}, token=old_token); self.assertEqual(s, 403)
            self.assertEqual(st.http.get('/api/project')[1]['editor']['page'], 'PAGE_002')
        finally:
            st.kill()  # hard kill: the editor child must not outlive the Studio
        deadline = time.time() + 20
        while port_open(st.editor_port) and time.time() < deadline: time.sleep(.5)
        self.assertFalse(port_open(st.editor_port), 'editor process outlived a killed Studio')
        st2 = Studio(root); st2.port, st2.editor_port = free_port(), free_port(); st2.start()
        try:
            pg = st2.http.get('/api/page/PAGE_001')[1]
            self.assertEqual((pg['lettering']['head']['revision'], pg['lettering']['head']['hash']), (2, h))
            self.assertTrue(st2.http.get(f'/api/page/PAGE_001/revision/{h}')[1]['verified'])
            s, r = st2.nav('/human/open-lettering', {'page': 'PAGE_001'}); self.assertEqual((s, r['head']['hash'], r['head']['revision']), (200, h, 2))
            self.assertEqual(Editor(st2.editor_port).state()['head']['hash'], h, 'the editor reopens the exact saved head, not a fresh draft')
            self.assertEqual(st2.nav('/human/close-lettering', {})[1]['page'], None)
        finally: st2.kill()
        after = {**tree_hashes(root, 'assets'), **tree_hashes(root, 'sources'), 'config': sha(root / 'sandwich-project.json')}
        self.assertEqual(after, protected_before, 'project sources, assets and configuration are never rewritten')
        self.assertFalse([p for p in root.rglob('*') if p.name.upper() in ('SELECTED', 'FINAL', 'APPROVALS')], 'no approval state is created')
        # consistency checks catch damaged or mismatched exports (they are not a cryptographic tamper proof)
        exp = root / 'pages/PAGE_001/exports' / h; rc_path = exp / 'RECEIPT.json'; rc_good = rc_path.read_bytes()
        def verdict(): return ws.Workspace(root).saved_revision('PAGE_001', h)
        rc = json.loads(rc_good); del rc['files']['REVIEW.png']; rc_path.write_text(json.dumps(rc))
        v = verdict(); self.assertFalse(v['verified']); self.assertIn({'check': 'receipt lists REVIEW.png', 'ok': False}, v['checks'])
        rc = json.loads(rc_good); rc['head_revision'] = 1; rc_path.write_text(json.dumps(rc))
        self.assertFalse(verdict()['verified'], 'a receipt naming the wrong history position is refused')
        rc = json.loads(rc_good); rc['files']['../../../sandwich-project.json'] = 'x'; rc_path.write_text(json.dumps(rc))
        self.assertFalse(verdict()['verified'])
        rc_path.write_bytes(rc_good); self.assertTrue(verdict()['verified'])
        bad = exp / 'REVIEW.png'; bad.write_bytes(bad.read_bytes() + b'x')
        self.assertFalse(verdict()['verified'])
        shutil.rmtree(tmp, ignore_errors=True)

    def test_port_collisions_fail_clearly(self):
        tmp = Path(tempfile.mkdtemp(prefix='studio ports ')); root = project_init.skeleton(tmp / 'p', 'PORTS_TEST', 'Ports')[0]
        a = Studio(root).start()
        try:
            r = subprocess.run([PY, '-m', 'sandwich_studio', 'serve', '--project', str(root), '--port', str(a.port)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 2); self.assertIn('PORT_IN_USE', r.stderr)
            r = subprocess.run([PY, '-m', 'sandwich_studio', 'serve', '--project', str(root), '--port', '47999', '--editor-port', '47999'], cwd=str(PRODUCT), capture_output=True, text=True, timeout=60)
            self.assertIn('EDITOR_PORT_MUST_DIFFER', r.stderr)
        finally: a.kill(); shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__': unittest.main()
