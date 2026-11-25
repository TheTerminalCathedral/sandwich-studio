"""Phase 3D: rendering an existing, appointed panel-border layer (PANEL_BORDER_LAYER/v1). Synthetic data only: the demo
project plus a generated RGBA border image. Checks placement (first SVG child, behind lettering), layering in the
exported preview (artwork layer untouched, border visible in the composite), no flattening of the source, revision
carry-over after an edit, and fail-closed validation (bytes, binding, dimensions, paths)."""
import hashlib, json, shutil, tempfile, unittest
from pathlib import Path
from PIL import Image, ImageDraw
from test_studio import Studio, Editor, sha
from sandwich_studio import project_init
from sandwich_lettering import panel_borders as pb

P = 'PAGE_001'


def add_border(root, colour=(220, 30, 30, 255)):
    st_p = root / 'pages' / P / 'INITIAL_STATE.json'; s = json.loads(st_p.read_text(encoding='utf-8'))
    w, h = s['registration']['source_dimensions']; im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for x, y, bw, bh in [b['source_bounds'] for b in s['registration']['panels'].values()]: d.rectangle([x - 4, y - 4, x + bw + 4, y + bh + 4], outline=colour, width=8)
    tmp = root / 'border.tmp.png'; im.save(tmp); digest = hashlib.sha256(tmp.read_bytes()).hexdigest().upper()
    rel = f'assets/panel_borders/{digest}.png'; (root / rel).parent.mkdir(parents=True, exist_ok=True); tmp.replace(root / rel)
    s['panel_border_layer'] = {'schema': pb.SCHEMA, 'asset': {'path': rel, 'sha256': digest}, 'source_sha256': s['registration']['source']['sha256'], 'registration_hash': s['registration_hash']}
    st_p.write_text(json.dumps(s, ensure_ascii=False), encoding='utf-8'); return s, rel


class BorderUnit(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='studio borders ')); self.root = project_init.demo(self.tmp / 'p'); self.s, self.rel = add_border(self.root)
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def test_overlay_is_first_child_and_changes_nothing_else(self):
        res = pb.decorate(self.s, {'svg': '<svg a="1"><path d="M0 0"/></svg>', 'items': ['x']}, self.root)
        self.assertTrue(res['svg'].startswith('<svg a="1"><g data-panel-borders="true" pointer-events="none"><image x='))
        self.assertTrue(res['svg'].endswith('<path d="M0 0"/></svg>')); self.assertEqual(res['items'], ['x'])
        self.assertEqual(res['panel_borders'], {'layer_sha256': self.s['panel_border_layer']['asset']['sha256'], 'lettering_geometry_changed': False, 'layout_changed': False})
        self.assertEqual(pb.decorate({**self.s, 'panel_border_layer': None}, {'svg': '<svg>x</svg>'}, self.root)['svg'], '<svg>x</svg>')

    def test_fail_closed(self):
        cases = [({'schema': 'OTHER/v1'}, 'BORDER_LAYER_SCHEMA'), ({'source_sha256': 'A' * 64}, 'BORDER_LAYER_SOURCE_CHANGED'), ({'registration_hash': 'B' * 64}, 'BORDER_LAYER_SOURCE_CHANGED'),
                 ({'asset': {'path': '../outside.png', 'sha256': self.s['panel_border_layer']['asset']['sha256']}}, 'BORDER_ASSET_PATH_REJECTED'),
                 ({'asset': {'path': str(self.root / self.rel), 'sha256': self.s['panel_border_layer']['asset']['sha256']}}, 'BORDER_ASSET_PATH_REJECTED')]
        for change, code in cases:
            with self.assertRaisesRegex(ValueError, code): pb.layer({**self.s, 'panel_border_layer': {**self.s['panel_border_layer'], **change}}, self.root)
        p = self.root / self.rel; good = p.read_bytes(); p.write_bytes(good[:-10] + b'0' * 10)
        with self.assertRaisesRegex(ValueError, 'BORDER_LAYER_BYTES_CHANGED'): pb.layer(self.s, self.root)
        p.write_bytes(good)
        small = Image.new('RGBA', (10, 10)); q = self.root / 'assets/panel_borders/small.png'; small.save(q); h = hashlib.sha256(q.read_bytes()).hexdigest().upper(); q2 = q.with_name(h + '.png'); q.replace(q2)
        with self.assertRaisesRegex(ValueError, 'BORDER_LAYER_DIMENSIONS'): pb.layer({**self.s, 'panel_border_layer': {**self.s['panel_border_layer'], 'asset': {'path': 'assets/panel_borders/' + q2.name, 'sha256': h}}}, self.root)

    def test_panel_image_scale_sources_are_validated_not_rendered(self):
        good = {'P1': {'scale': 1, 'source': {'path': self.rel, 'sha256': self.s['panel_border_layer']['asset']['sha256']}}}
        s = {**self.s, 'panel_image_scales': good}
        pb.layer(s, self.root)
        with self.assertRaisesRegex(ValueError, 'PANEL_IMAGE_SCALE_SOURCE_BYTES_CHANGED'): pb.layer({**s, 'panel_image_scales': {'P1': {'source': {'path': self.rel, 'sha256': 'C' * 64}}}}, self.root)
        # validated even when no border layer is set (no silent pass-through of the metadata)
        bare = {**self.s, 'panel_border_layer': None}
        self.assertIsNone(pb.layer({**bare, 'panel_image_scales': good}, self.root))
        for bad, code in [({'P1': {'source': {'path': self.rel, 'sha256': 'C' * 64}}}, 'PANEL_IMAGE_SCALE_SOURCE_BYTES_CHANGED'), ({'P1': {'source': {'path': 'assets/nope.png', 'sha256': 'C' * 64}}}, 'PANEL_IMAGE_SCALE_SOURCE_MISSING'),
                          ({'P1': {'source': {'path': '../x.png', 'sha256': 'C' * 64}}}, 'PANEL_IMAGE_SCALE_SOURCE_PATH_REJECTED'), ({'P1': 'x'}, 'PANEL_IMAGE_SCALES_MALFORMED')]:
            with self.assertRaisesRegex(ValueError, code): pb.layer({**bare, 'panel_image_scales': bad}, self.root)

    def test_opaque_oversized_linked_and_malformed_layers_are_refused(self):
        w, h = self.s['registration']['source_dimensions']
        def put(im):
            q = self.root / 'assets/panel_borders/tmp.png'; im.save(q); d = hashlib.sha256(q.read_bytes()).hexdigest().upper(); r = q.with_name(d + '.png'); q.replace(r)
            return {**self.s, 'panel_border_layer': {**self.s['panel_border_layer'], 'asset': {'path': 'assets/panel_borders/' + r.name, 'sha256': d}}}, r
        opaque, _ = put(Image.new('RGB', (w, h), (255, 255, 255)))
        with self.assertRaisesRegex(ValueError, 'BORDER_IMAGE_NOT_TRANSPARENT'): pb.layer(opaque, self.root)
        old = pb.MAX_FILE; pb.MAX_FILE = 100
        try:
            with self.assertRaisesRegex(ValueError, 'BORDER_LAYER_SIZE'): pb.layer(self.s, self.root)
        finally: pb.MAX_FILE = old
        for bad in ({'schema': pb.SCHEMA}, {'schema': pb.SCHEMA, 'asset': 'x'}, 'x'):
            with self.assertRaisesRegex(ValueError, 'BORDER_LAYER_MALFORMED'): pb.layer({**self.s, 'panel_border_layer': bad}, self.root)
        import os
        src = self.root / self.rel; hl = self.root / 'assets/panel_borders/hl' / src.name; hl.parent.mkdir()
        try: os.link(src, hl)
        except OSError: self.skipTest('hard links unavailable')
        with self.assertRaisesRegex(ValueError, 'BORDER_LAYER_LINK_REJECTED'): pb.layer({**self.s, 'panel_border_layer': {**self.s['panel_border_layer'], 'asset': {'path': 'assets/panel_borders/hl/' + src.name, 'sha256': self.s['panel_border_layer']['asset']['sha256']}}}, self.root)

    def test_embedded_bytes_are_the_hashed_bytes(self):
        import base64, re as _re
        svg = pb.overlay_svg(self.s, self.root); data = base64.b64decode(_re.search(r'base64,([^"]+)"', svg).group(1))
        self.assertEqual(hashlib.sha256(data).hexdigest().upper(), self.s['panel_border_layer']['asset']['sha256'])


class BorderRender(unittest.TestCase):
    """Through a real Studio + lettering-core process: scene SVG, exported preview layering, edit carry-over, no flattening."""
    def test_render_export_and_edit(self):
        tmp = Path(tempfile.mkdtemp(prefix='studio borders render ')); root = project_init.demo(tmp / 'p'); s, rel = add_border(root)
        art_before, border_before, init_before = sha(root / 'assets/art/PAGE_001_ART.png'), sha(root / rel), sha(root / 'pages' / P / 'INITIAL_STATE.json')
        st = Studio(root).start()
        try:
            self.assertEqual(st.nav('/human/open-lettering', {'page': P})[0], 200); ed = Editor(st.editor_port); s0 = ed.state()
            svg = s0['scene']['svg']; self.assertEqual(svg.find('<g data-panel-borders'), svg.find('>') + 1, 'border overlay is the first SVG child (behind all lettering)')
            self.assertEqual(s0['scene']['panel_borders']['layer_sha256'], s['panel_border_layer']['asset']['sha256'])
            s1, ex = ed.command({'operation': 'EXPORT'}); self.assertEqual(s1, 200, ex)
            out = root / 'pages' / P / 'exports' / ex['state_hash']
            x0, y0, _, _ = s['registration']['panels']['P1']['source_bounds']; art_rect = s['registration']['art_rect_bleed_pt']; scale = 2750 / 495
            px = (round((art_rect[0] + (x0 - 2) * 0.5) * scale), round((art_rect[1] + (y0 + 300) * 0.5) * scale))  # on the left border of P1
            comp = Image.open(out / 'COMPOSITE_400DPI.png').convert('RGB').getpixel(px); art = Image.open(out / 'ART_LAYER_400DPI.png').convert('RGB').getpixel(px)
            self.assertTrue(comp[0] > 150 and comp[1] < 90, f'border visible in composite at {px}: {comp}'); self.assertFalse(art[0] > 150 and art[1] < 90, 'artwork layer stays unmodified')
            b = s0['state']['balloons'][0]
            s2, m = ed.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [b['origin_micropt'][0] + 1000000, b['origin_micropt'][1]], 'base_hash': s0['head']['hash'], 'revision': s0['head']['revision']})
            self.assertEqual(s2, 200, m); self.assertEqual(m['state']['panel_border_layer'], s0['state']['panel_border_layer'], 'an edit carries the appointed border layer verbatim')
            self.assertIn('data-panel-borders', m['scene']['svg'])
        finally: st.kill()
        self.assertEqual((sha(root / 'assets/art/PAGE_001_ART.png'), sha(root / rel), sha(root / 'pages' / P / 'INITIAL_STATE.json')), (art_before, border_before, init_before), 'no flattening into source files')
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__': unittest.main()
