"""WP03: the Pages workspace. The artwork viewer (fit, zoom, pan, full screen, compare), the strip of the book, and a new
page the HUMAN makes from their own artwork and lines of the appointed story, without an assistant. Synthetic data only;
the browser is SIMULATED by plain HTTP requests."""
import http.client, json, re, shutil, tempfile, unittest
from pathlib import Path
from support import PRODUCT
from test_studio import Studio
from test_story_projects import cli, art, EXAMPLE
from sandwich_studio import story as story_mod

JS = (PRODUCT / 'sandwich_studio' / 'web' / 'studio.js').read_text(encoding='utf-8')


class Viewer(unittest.TestCase):
    def test_the_viewer_fits_zooms_pans_compares_and_records_nothing(self):
        v = JS[JS.index('function viewer('):JS.index('function pageSources(')]
        for x in ("'Fit'", "'100%'", "'Full screen'", "'Side by side'", "'Slider'", "'wheel'", "'pointerdown'", "'dblclick'", "'keydown'", 'requestFullscreen', 'ResizeObserver', 'clipPath'): self.assertIn(x, v)
        self.assertNotIn('post(', v); self.assertNotIn('human(', v)
        s = JS[JS.index('function pageSources('):JS.index('// ---- Pages: the strip')]
        for x in ('Approved (revision', 'Artwork without lettering', 'Saved revision', 'Earlier artwork', 'Final'): self.assertIn(x, s)
        pg = JS[JS.index('async function page(id)'):JS.index('async function newPage()')]
        for i in ("id: 'page-picture'", "id: 'look-at-page'", "id: 'open-editor'", "id: 'replace-art'", "id: 'page-decisions'", "id: 'page-history'", "id: 'decision-details'", "id: 'page-inspector'"): self.assertIn(i, pg)


class NewPage(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='pages workspace ')); self.proj = self.tmp / 'Synthetic Pages'; self.st = None
        cli('init', '--id', 'SYNTHETIC_PAGES', '--name', 'Synthetic Pages', '--project', self.proj); cli('story', 'import', '--package', EXAMPLE, '--project', self.proj)

    def tearDown(self):
        if self.st: self.st.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def upload(self, data, name='mine.png'):
        c = http.client.HTTPConnection('127.0.0.1', self.st.port, timeout=120)
        c.request('POST', '/human/art-candidate?name=' + name, body=data, headers={'Host': f'127.0.0.1:{self.st.port}', 'X-Session': self.st.token, 'Origin': f'http://127.0.0.1:{self.st.port}', 'Sec-Fetch-Site': 'same-origin', 'Content-Type': 'application/octet-stream', 'Content-Length': str(len(data))})
        r = c.getresponse(); out = json.loads(r.read()); c.close(); return r.status, out

    def test_the_human_makes_a_page_from_their_own_artwork_without_an_assistant(self):
        self.st = st = Studio(self.proj).start()
        c, e = st.nav('/human/page-new', {'page': 'PAGE_001', 'title': 'Too early', 'art_asset': 'assets/art/' + 'A' * 64 + '.png', 'dialogue': 'SC01_D01'}); self.assertEqual(c, 409); self.assertIn('ARTWORK_CANDIDATE_MISSING', e['error'])
        p = st.http.get('/api/story')[1]['versioned']['proposals'][0]
        c, x = st.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': p['proposal_id'], 'base_version': None, 'acknowledge_consequences': True, 'confirmation': story_mod.CONFIRM_PHRASE}); self.assertEqual(c, 200, x)
        img = self.tmp / 'mine.png'; art(img); c, staged = self.upload(img.read_bytes()); self.assertEqual(c, 200, staged); self.assertRegex(staged['path'], r'^assets/art/[0-9A-F]{64}\.png$')
        lines = [d['id'] for d in p['manifest']['scenes'][0]['dialogue']][:2]; before = st.asked()
        for bad, code in (({'art_asset': '../outside.png'}, 'ARTWORK_CANDIDATE_PATH_INVALID'), ({'page': 'bad id'}, 'PAGE_ID_INVALID'), ({'dialogue': 'NOPE'}, 'PAGE_DIALOGUE_NOT_IN_APPOINTED_STORY'), ({'actor': 'AGENT'}, 'HUMAN_BROWSER_CHANNEL_REQUIRED')):
            c, e = st.nav('/human/page-new', {'page': 'PAGE_001', 'title': 'Morning', 'art_asset': staged['path'], 'dialogue': ','.join(lines), **bad}); self.assertEqual(c, 409, bad); self.assertIn(code, e['error'])
        c, made = st.nav('/human/page-new', {'page': 'PAGE_001', 'title': 'Morning', 'art_asset': staged['path'], 'dialogue': ','.join(lines)}); self.assertEqual(c, 200, made)
        self.assertEqual(st.asked(), before, 'making a draft page asks no decision window: nothing is decided')
        pages = st.http.get('/api/project')[1]['pages']; self.assertEqual([(x['id'], x['title'], x['review_state']) for x in pages], [('PAGE_001', 'Morning', 'WORKING')])
        pg = st.http.get('/api/page/PAGE_001')[1]; self.assertEqual(pg['artwork']['sha256'], staged['sha256']); self.assertEqual(pg['approval']['status'], 'NO_DECISIONS')
        self.assertEqual(st.http.get('/api/reader')[1]['pages'][0]['page'], 'PAGE_001', 'the new page is in the book at once')
        c, e = st.nav('/human/page-new', {'page': 'PAGE_001', 'title': 'Again', 'art_asset': staged['path'], 'dialogue': lines[0]}); self.assertEqual(c, 409); self.assertIn('PAGE_EXISTS', e['error'])


if __name__ == '__main__': unittest.main()
