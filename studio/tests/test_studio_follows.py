"""WP06 to WP08: the lettering editor shown inside the Studio (only the Studio that started it may frame it), the open view
following the comic when something changed, asking Codex from where you are (copying decides nothing), and work in
progress shown for work orders. Synthetic data only; the browser is SIMULATED by plain HTTP requests."""
import http.client, shutil, tempfile, time, unittest
from pathlib import Path
from support import PRODUCT
from test_studio import Studio
from test_agent_parity import cli

JS = (PRODUCT / 'sandwich_studio' / 'web' / 'studio.js').read_text(encoding='utf-8')
part = lambda a, b: JS[JS.index(a):JS.index(b)]


class Shown(unittest.TestCase):
    def test_asking_codex_and_following_changes_never_decide(self):
        ask = part('function askCodex(', '// ---- The open view follows')
        for bad in ('post(', 'human(', "fetch('/human"): self.assertNotIn(bad, ask)
        self.assertIn('Nothing has been decided', ask); self.assertIn("'aria-modal': 'true'", ask)
        follow = part('async function followChanges()', "setInterval(() => { if (!closed && document.visibilityState")
        self.assertIn("get('/api/changes')", follow); self.assertIn('viewDirty || typing', follow, 'never redrawn under your hands'); self.assertIn('RUNNING.size', follow, 'nor while something you started is running')
        self.assertNotIn('placeholder = \'type: \' + d.phrases', JS, 'work orders: the window on the desktop confirms; no typed phrase')
        for name in ('async function storyEditor(', 'async function newDocument(', 'async function newEntity(', 'function creativeExperiment('): body = JS[JS.index(name):JS.index(name) + 900]; self.assertIn('viewDirty = true', body, name + ': an open editor or form holds its view, also when edited with buttons only')
        self.assertIn("const n = $('#changed-note'); if (n) n.remove();", JS, 'the note goes with its view')
        self.assertIn("if (viewTyped && view !== viewNow && !leave && viewNow)", JS, 'leaving unsaved text asks first'); self.assertIn("'Leave without saving'", JS)
        ed = JS[JS.index('async function storyEditor('):JS.index("const save = el('button', {class: 'primary', id: 'story-save'}")]; self.assertGreaterEqual(ed.count('viewTyped = true'), 5, 'edits with buttons are unsaved edits too')
        for x in ("task('work-order-'", "'Lettering'", "id: 'lettering-frame'", "'Open in its own tab'", "'Ask AI Assistant…'", "id: 'reader-full'", "class: 'arch-grid'"): self.assertIn(x, JS)


class Served(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='studio follows ')); self.proj = self.tmp / 'Synthetic Follow'; cli('init', '--demo', '--project', self.proj); self.st = Studio(self.proj).start()

    def tearDown(self):
        self.st.kill(); shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_change_signal_moves_only_when_the_comic_changes(self):
        st = self.st; t1 = st.http.get('/api/changes')[1]['token']; time.sleep(.05); self.assertEqual(st.http.get('/api/changes')[1]['token'], t1, 'looking changes nothing')
        st.http.get('/api/project'); st.http.get('/api/decisions/inbox'); self.assertEqual(st.http.get('/api/changes')[1]['token'], t1)
        c, d = st.nav('/human/document-new', {'id': 'NOTES', 'type': 'NOTE', 'title': 'Notes', 'text': 'one\n'}); self.assertEqual(c, 200, d)
        time.sleep(2.2); self.assertNotEqual(st.http.get('/api/changes')[1]['token'], t1, 'a new document is a change (seen within a few seconds)')

    def test_only_the_studio_that_started_the_editor_may_show_it(self):
        st = self.st; c, r = st.nav('/human/open-lettering', {'page': 'PAGE_001'}); self.assertEqual(c, 200, r)
        try:
            for _ in range(120):
                h = http.client.HTTPConnection('127.0.0.1', st.editor_port, timeout=10)
                try: h.request('GET', '/', headers={'Host': f'127.0.0.1:{st.editor_port}'}); x = h.getresponse(); x.read(); break
                except OSError: time.sleep(.5)
                finally: h.close()
            self.assertEqual(x.getheader('Content-Security-Policy'), f'frame-ancestors http://127.0.0.1:{st.port}'); self.assertIsNone(x.getheader('X-Frame-Options'))
        finally: st.nav('/human/close-lettering', {})
        c = http.client.HTTPConnection('127.0.0.1', st.port); c.request('GET', '/', headers={'Host': f'127.0.0.1:{st.port}'}); y = c.getresponse(); y.read(); c.close(); self.assertEqual(y.getheader('X-Frame-Options'), 'DENY', 'the Studio itself is never framed')
        src = (PRODUCT / 'sandwich_lettering' / 'server.py').read_text(encoding='utf-8'); self.assertIn("else: self.send_header('X-Frame-Options', 'DENY')", src, 'an editor started any other way is never framed')


if __name__ == '__main__': unittest.main()
