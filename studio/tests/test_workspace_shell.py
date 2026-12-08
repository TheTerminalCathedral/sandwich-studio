"""The workspace shell (WP01): every destination opens a view, every earlier control is still reachable, the theme is dark
by default and remembered, and the Overview reads only what the Studio already serves. Synthetic comics only; the browser
is SIMULATED by plain HTTP requests."""
import re, shutil, tempfile, unittest
from pathlib import Path
from support import PRODUCT
from test_studio import Studio
from test_story_projects import cli

WEB = PRODUCT / 'sandwich_studio' / 'web'


def text(name): return (WEB / name).read_text(encoding='utf-8')


class Shell(unittest.TestCase):
    def test_every_destination_has_a_view_and_a_label(self):
        html, js = text('studio.html'), text('studio.js')
        views = re.findall(r'data-view="(\w+)"', html)
        self.assertEqual(len(views), len(set(views)), 'one rail button per destination')
        for v in views: self.assertIn(f'id="view-{v}"', html, v); self.assertRegex(js, rf"\b{v}: '[A-Z]", v)
        listed = re.search(r"for \(const v of \[([^\]]*)\]\) \$\('#view-' \+ v\)", js).group(1)
        self.assertEqual(set(re.findall(r"'(\w+)'", listed)), set(re.findall(r'id="view-(\w+)"', html)), 'show() knows every section')
        for sub, home in re.findall(r"(\w+): '(\w+)'", re.search(r'const HOME = \{([^}]*)\}', js).group(1)): self.assertIn(home, views, sub)

    def test_earlier_controls_stay_in_the_page(self):
        html = text('studio.html')
        for i in ('project', 'nav-decisions', 'connect-codex', 'start-layer1', 'new-ai-chats', 'backup-comic', 'other-comic', 'close-studio', 'save-status', 'editor-status', 'editor-link-top', 'restart-editor', 'close-editor', 'waiting', 'confirm-note', 'page-list', 'page-detail'):
            self.assertEqual(html.count(f'id="{i}"'), 1, i)
        self.assertIn('Only you can make decisions', html)

    def test_theme_is_dark_by_default_and_remembered(self):
        html, js, css = text('studio.html'), text('studio.js'), text('studio.css')
        self.assertIn('data-theme="dark"', html); self.assertIn("localStorage.getItem('sandwich-theme')==='light'?'light':'dark'", html)
        self.assertIn("localStorage.setItem('sandwich-theme', t)", js)
        for t in ('dark', 'light'): self.assertIn(f'[data-theme={t}]', css)
        tokens = lambda t: set(re.findall(r'(--[a-z0-9-]+):', re.search(r'\[data-theme=' + t + r'\]\{([^}]*)\}', css).group(1)))
        self.assertEqual(tokens('light'), tokens('dark'), 'both themes define the same tokens')

    def test_the_overview_only_reads(self):
        js = text('studio.js'); ov = js[js.index('async function overview()'):js.index('// ---- Start:')]
        self.assertNotIn('/human/', ov); self.assertNotIn('post(', ov); self.assertNotIn('human(', ov)
        self.assertEqual(set(re.findall(r"soft\('(/api/[a-z/]+)'\)", ov)), {'/api/project', '/api/decisions', '/api/story/dashboard', '/api/reader', '/api/editor', '/api/ideas'})
        for m in re.findall(r"el\('img', \{([^}]*)", ov): self.assertIn('alt', m)

    def test_keyboard_and_focus(self):
        html, css, js = text('studio.html'), text('studio.css'), text('studio.js')
        self.assertIn('class="skip" href="#main"', html); self.assertIn('<main id="main" tabindex="-1">', html); self.assertIn(':focus-visible', css)
        self.assertEqual(sorted(re.findall(r'data-key="(\d)"', html)), sorted('0123456789')); self.assertIn("aria-current', 'page'", js)
        self.assertIn("/^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName)) return;", js, 'Alt+digit never acts while typing')
        self.assertIn('clip:rect(0 0 0 0)', css, 'rail labels stay readable for screen readers when the rail is narrow')


class Served(unittest.TestCase):
    """A real Studio process on two unrelated synthetic comics: one with the demo pages, one empty."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='workspace shell ')); self.sts = []

    def tearDown(self):
        for s in self.sts: s.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def served(self, folder, demo):
        cli('init', *(['--demo'] if demo else ['--id', 'SYNTHETIC_EMPTY', '--name', 'Synthetic Empty Comic']), '--project', folder); s = Studio(folder).start(); self.sts.append(s); return s

    def test_the_shell_and_the_overview_sources_answer_for_both_comics(self):
        for name, demo in (('Synthetic Demo Comic', True), ('Synthetic Empty Comic', False)):
            st = self.served(self.tmp / name, demo)
            page = st.http.req('GET', '/')[1].decode()
            self.assertIn('class="rail"', page); self.assertIn('id="view-overview"', page); self.assertNotIn('__TOKEN__', page)
            for p in ('/studio.js', '/studio.css'): self.assertEqual(st.http.req('GET', p)[0], 200, p)
            got = {}
            for p in ('/api/project', '/api/decisions', '/api/story/dashboard', '/api/reader', '/api/editor', '/api/ideas'):
                s, d = st.http.get(p); self.assertEqual(s, 200, (name, p, d)); got[p] = d
            self.assertEqual(bool(got['/api/project']['pages']), demo, name)
            self.assertIn('scenes', got['/api/story/dashboard']); self.assertIn('ideas', got['/api/story/dashboard']); self.assertIn('pages', got['/api/reader']); self.assertIsInstance(got['/api/ideas']['entries'], list)
            if demo: self.assertTrue(all({'id', 'title', 'order', 'review_state'} <= set(x) for x in got['/api/project']['pages']))


if __name__ == '__main__': unittest.main()
