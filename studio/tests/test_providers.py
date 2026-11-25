"""Phase 3C: the optional read-only project provider. Uses a small SYNTHETIC provider written to a temp folder (outside
the product); no real project data. Proves: loading rules, routing of Story/Masters/recorded decisions, read-only
decisions, and that the Studio without a provider behaves exactly as before (the other suites)."""
import json, os, shutil, subprocess, sys, tempfile, textwrap, time, unittest
from pathlib import Path
from test_studio import Studio, Http, sha
from support import PRODUCT, PY, free_port
from sandwich_studio import project_init, providers

FAKE = textwrap.dedent('''
    from pathlib import Path
    API = 'SANDWICH_STUDIO_PROVIDER/v1'
    class P:
        def __init__(self, root): self.root = Path(root); self.writes = 0
        def info(self): return {'name': 'synthetic test provider', 'decisions_writable': WRITABLE, 'note': 'test'}
        def pages(self): return [{'id': 'PAGE_001', 'title': 'Recorded page', 'order': 1, 'lettering_page': 'PAGE_001', 'states': STATES,
                                  'recorded': [{'kind': 'SELECTED', 'status': 'RECORDED_ELSEWHERE', 'detail': 'as recorded', 'image': 'img:1', 'current': True, 'facts': {'n': 1}}], 'diagnostics': []}]
        def story(self): return {'title': 'Provided story', 'state': 'CURRENT', 'sources': [{'role': 'outline', 'path': 'x.md', 'sha256': 'A' * 64, 'current': True}],
                                 'sections': [{'title': 'Act 1', 'items': [{'label': 'Scene 1', 'detail': 'planning only', 'pages': ['PAGE_001']}]}], 'note': 'n'}
        def masters(self): return {'masters': [{'id': 'M1', 'name': 'Provided master', 'role': 'r', 'description': '', 'state': 'CURRENT', 'assigned_pages': ['PAGE_001'],
                                   'assets': [{'key': 'img:1', 'label': 'a.png', 'sha256': 'B' * 64, 'current': True, 'status': 'Approved'}], 'issues': []}], 'note': 'n'}
        def asset(self, key):
            if key != 'img:1': raise ValueError('ASSET_NOT_REFERENCED_BY_PROVIDER')
            return self.root / 'assets' / 'art' / 'PAGE_001_ART.png'
    def create(root): return P(root)
''')


class Providers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='studio providers ')); cls.root = project_init.demo(cls.tmp / 'demo')
    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp, ignore_errors=True)

    def provider(self, name, writable=False, states="['SELECTED', 'WORKING']", api=None):
        p = self.tmp / name; src = FAKE.replace('WRITABLE', str(writable)).replace('STATES', states)
        if api: src = src.replace("API = 'SANDWICH_STUDIO_PROVIDER/v1'", f"API = '{api}'")
        p.write_text(src, encoding='utf-8'); return p

    def test_loading_rules(self):
        with self.assertRaisesRegex(providers.ProviderError, 'PROVIDER_API_UNSUPPORTED'): providers.load(self.provider('old.py', api='OLD/v0'), self.root)
        with self.assertRaisesRegex(providers.ProviderError, 'PROVIDER_FILE_INVALID'): providers.load(self.tmp / 'missing.py', self.root)
        with self.assertRaisesRegex(providers.ProviderError, 'PROVIDER_INSIDE_PRODUCT'): providers.load(PRODUCT / 'sandwich_studio' / 'providers.py', self.root)
        with self.assertRaisesRegex(providers.ProviderError, 'PROVIDER_STATE_UNKNOWN'): providers.check_page(providers.load(self.provider('bad.py', states="['COMPLETED']"), self.root).pages()[0])
        self.assertEqual(providers.load(self.provider('ok.py'), self.root).info()['decisions_writable'], False)

    def serve(self, prov):
        st = Studio(self.root); env = dict(os.environ); env.pop('SANDWICH_STUDIO_PROJECT', None)
        st.proc = subprocess.Popen([PY, '-m', 'sandwich_studio', 'serve', '--project', str(self.root), '--port', str(st.port), '--editor-port', str(st.editor_port), '--provider', str(prov)],
                                   cwd=str(PRODUCT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        st.http = Http(st.port); deadline = time.time() + 60
        import re
        while time.time() < deadline:
            if st.proc.poll() is not None: raise RuntimeError(st.proc.stderr.read().decode())
            try:
                s, body = st.http.req('GET', '/')
                if s == 200: st.token = re.search(r"STUDIO_SESSION='([0-9a-f]+)'", body.decode()).group(1); return st
            except OSError: time.sleep(.3)
        raise RuntimeError('no start')

    def test_read_only_provider_routes_views_and_blocks_decisions(self):
        before = {str(p): sha(p) for p in self.root.rglob('*') if p.is_file() and 'cache' not in p.parts}
        st = self.serve(self.provider('ro.py'))
        try:
            proj = st.http.get('/api/project')[1]
            self.assertEqual(proj['provider']['name'], 'synthetic test provider'); self.assertEqual(proj['recorded_pages'][0]['states'], ['SELECTED', 'WORKING'])
            self.assertEqual(st.http.get('/api/story')[1]['title'], 'Provided story'); self.assertEqual(st.http.get('/api/masters')[1]['masters'][0]['name'], 'Provided master')
            pg = st.http.get('/api/page/PAGE_001')[1]; self.assertFalse(pg['decisions_writable']); self.assertEqual(pg['recorded']['recorded'][0]['status'], 'RECORDED_ELSEWHERE')
            s, img = st.http.req('GET', '/provider-asset?key=img:1'); self.assertEqual((s, img[:4]), (200, b'\x89PNG'))
            self.assertEqual(st.http.req('GET', '/provider-asset?key=../../x')[0], 409)
            s, e = st.nav('/human/page-review', {'operation': 'APPROVE_PAGE_VERSION', 'page': 'PAGE_001'}); self.assertEqual(s, 409); self.assertIn('DECISIONS_READ_ONLY_FOR_THIS_PROJECT', e['error'])
        finally: st.kill()
        after = {str(p): sha(p) for p in self.root.rglob('*') if p.is_file() and 'cache' not in p.parts}
        self.assertEqual(after, before, 'a read-only provider session writes nothing outside cache/')

    def test_without_provider_nothing_changes(self):
        st = Studio(self.root).start()
        try:
            proj = st.http.get('/api/project')[1]; self.assertNotIn('provider', proj); self.assertNotIn('recorded_pages', proj)
            self.assertEqual(st.http.get('/api/story')[1]['title'], 'The Kettle Lighthouse'); self.assertEqual(st.http.req('GET', '/provider-asset?key=img:1')[0], 409)
            self.assertTrue(st.http.get('/api/page/PAGE_001')[1]['decisions_writable'])
        finally: st.kill()


if __name__ == '__main__': unittest.main()
