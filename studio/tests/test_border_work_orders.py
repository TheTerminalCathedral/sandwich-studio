"""WP05 (P1): panel borders and panel size (docs/PANEL-BORDERS.md). Synthetic data only. A PANEL_BORDER work order
with a frozen crop and mask per panel; each panel judged on its own; only masked pixels kept on the HUMAN's acceptance;
borders.apply puts them into the page's border layer as one undoable revision; the border style catalog; the size of a
panel's art in its slot."""
import io, json, shutil, tempfile, unittest
from pathlib import Path
from PIL import Image, ImageDraw
from test_agent_parity import agent, cli, picture
from sandwich_studio import work_orders as wo, workspace as ws

P = 'PAGE_001'


class BorderWorkOrders(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='borders ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj); agent(self.proj, 'lettering.show', page=P)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def O(self): return wo.Orders(ws.Workspace(self.proj))

    def human(self, wid, *ops):
        """SIMULATED HUMAN: the Studio's own work-order answers, as after its buttons."""
        for op in ops:
            o = self.O().order(wid); k = {'AUTHORIZE': {'confirmation': wo.AUTHORIZE_PHRASE}, 'ACCEPT': {'confirmation': wo.ACCEPT_PHRASE}}.get(op, {})
            self.O().human({'operation': op, 'id': wid, 'order_sha256': o['order_sha256'], **k})

    def at(self):
        h = agent(self.proj, 'lettering.show', page=P)['head']; return {'page': P, 'state_hash': h['hash'], 'revision': h['revision']}

    def state(self):
        w = ws.Workspace(self.proj); d = w.page_dir(P); return w._snapshot(d, json.loads((d / 'draft' / 'head.json').read_text(encoding='utf-8'))['hash'])

    def layer(self):
        s = self.state(); b = s.get('panel_border_layer'); return Image.open(self.proj / b['asset']['path']).convert('RGBA') if b else None

    def run_order(self, files, **k):
        o = agent(self.proj, 'workorder.prepare', operation='PANEL_BORDER', page=P, **k)['order']; self.human(o['id'], 'REVIEW', 'AUTHORIZE'); agent(self.proj, 'workorder.start', id=o['id'])
        out = self.proj / 'cache/agent-results' / o['id']; out.mkdir(parents=True, exist_ok=True)
        for name, make in files.items(): (out / name).write_bytes(make(o) if callable(make) else make)
        agent(self.proj, 'workorder.submit', id=o['id'], result=out); agent(self.proj, 'workorder.validate', id=o['id']); return o

    @staticmethod
    def bordered(o, p, stray=False, scale=1.0):
        v = o['scope']['border_panels'][p]; crop = Image.open(Path(o['_root']) / v['crop']['path']).convert('RGB'); d = ImageDraw.Draw(crop)
        d.rectangle([0, 0, crop.width - 1, crop.height - 1], outline=(200, 20, 20), width=v['band_px'])
        if stray: crop.putpixel((crop.width // 2, crop.height // 2), (1, 2, 3))
        if scale != 1.0: crop = crop.resize((round(crop.width * scale), round(crop.height * scale)))
        b = io.BytesIO(); crop.save(b, 'PNG'); return b.getvalue()

    def make(self, p, **k):
        def f(o): o['_root'] = str(self.proj); return self.bordered(o, p, **k)
        return f

    def test_each_panel_is_judged_alone_and_only_its_mask_reaches_the_page(self):
        o = self.run_order({'P1.png': self.make('P1', stray=True), 'P2.png': picture(size=(31, 17)), 'BORDERS.md': b'P1: red frame. P2: failed.\n'}, panels='P1,P2')
        sc = o['scope']; self.assertEqual((sorted(sc['border_panels']), sc['calls'], sc['border_style']), (['P1', 'P2'], 2, None))
        md = (self.proj / 'work-orders' / o['id'] / 'WORK_ORDER.md').read_text(encoding='utf-8'); self.assertIn('## Panels and calls', md); self.assertIn('Return `P2.png`', md)
        self.assertEqual(self.O().state(o['id']), 'VALIDATED', 'one usable panel is enough; the other fails alone')
        self.human(o['id'], 'ACCEPT'); eff = self.O().events(o['id'])[-1]['effect']['borders']
        self.assertEqual(sorted(eff['panels']), ['P1']); self.assertIn('SIZE_DIFFERS', eff['failed']['P2']); self.assertEqual(eff['panels']['P1']['pixels_changed_outside_mask'], 1, 'recorded as advice')
        before = self.at(); agent(self.proj, 'borders.apply', **before, work_order=o['id']); self.assertEqual(self.at()['revision'], before['revision'] + 1)
        lay = self.layer(); x, y, w, h = sc['border_panels']['P1']['box']; b = sc['border_panels']['P1']['band_px']
        self.assertEqual(lay.getpixel((x + 1, y + h // 2))[:3], (200, 20, 20)); self.assertEqual(lay.getpixel((x + 1, y + h // 2))[3], 255)
        self.assertEqual(lay.getpixel((x + w // 2, y + h // 2))[3], 0, 'the stray pixel outside the mask never reaches the page')
        self.assertEqual(lay.getpixel((x + w // 2, y + b + 2))[3], 0)
        agent(self.proj, 'lettering.undo', **self.at()); self.assertIsNone(self.state().get('panel_border_layer'), 'Undo takes it back')
        self.assertIn('BORDER_PANELS_NOT_ACCEPTED', agent(self.proj, 'borders.apply', ok=False, **self.at(), work_order=o['id'], panels='P2'))
        bad = self.run_order({'P1.png': picture(size=(20, 20)), 'BORDERS.md': b'x\n'}, panels='P1'); self.assertEqual(self.O().state(bad['id']), 'REJECTED'); self.assertIn('NO_PANEL_USABLE', json.dumps(self.O().events(bad['id'])[-1]))
        extra = self.run_order({'P1.png': self.make('P1'), 'NOTES.txt': b'x', 'BORDERS.md': b'x\n'}, panels='P1'); self.assertIn('RESULT_FILES_NOT_ALLOWED', json.dumps(self.O().events(extra['id'])[-1]))
        fit = self.run_order({'P1.png': self.make('P1', scale=.5), 'BORDERS.md': b'x\n'}, panels='P1', size_fit=True); self.human(fit['id'], 'ACCEPT')
        self.assertEqual(self.O().events(fit['id'])[-1]['effect']['borders']['panels']['P1']['fit'], 'SIZE_ONLY')
        agent(self.proj, 'lettering.panel_scale', **self.at(), panel='P1', percent=60)
        self.assertIn('BORDERS_PAGE_CHANGED', agent(self.proj, 'borders.apply', ok=False, **self.at(), work_order=fit['id']), 'a border drawn before a size change is not laid over it')
        self.assertIn('BORDER_PANEL_UNKNOWN', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_BORDER', page=P, panels='P9'))
        self.assertIn('WORK_ORDER_BORDER_SCOPE_INVALID', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_REPAIR', page=P, note='x', panels='P1'))

    def test_a_style_of_the_catalog_goes_to_codex_with_its_intensity(self):
        base = self.tmp / 'ink.png'; base.write_bytes(picture(size=(300, 300), color=(20, 20, 20)))
        agent(self.proj, 'border_style.add', id='INK_FRAME', name='Ink frame', file=base, recipe='A brushed black ink frame, slightly uneven.', intensities='25,50,100')
        self.assertIn('BORDER_STYLE_EXISTS', agent(self.proj, 'border_style.add', ok=False, id='INK_FRAME', name='x', file=base, recipe='x'))
        self.assertEqual([s['id'] for s in agent(self.proj, 'border_style.list')['styles']], ['INK_FRAME'])
        o = agent(self.proj, 'workorder.prepare', operation='PANEL_BORDER', page=P, panels='P1', border_style='INK_FRAME', intensity=50)['order']
        self.assertEqual((o['scope']['border_style']['intensity'], o['scope']['border_style']['series']), (50, [25, 50, 100])); self.assertIn('border style INK_FRAME', ' | '.join(i['role'] for i in o['inputs']))
        self.assertIn('BORDER_INTENSITY_INVALID', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_BORDER', page=P, border_style='INK_FRAME', intensity=75))
        sj = self.proj / 'sources/border-styles/INK_FRAME/STYLE.json'; d = json.loads(sj.read_text(encoding='utf-8')); d['base']['path'] = 'sandwich-project.json'; sj.write_text(json.dumps(d), encoding='utf-8')
        self.assertIn('BORDER_STYLE_DAMAGED', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_BORDER', page=P, border_style='INK_FRAME'), 'a style reads only its own base image')
        self.assertIn('BORDER_STYLE_NOT_FOUND', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_BORDER', page=P, border_style='NOPE'))

    def test_a_panel_art_is_shown_smaller_in_its_slot_and_back_as_drawn(self):
        o = agent(self.proj, 'workorder.prepare', operation='PANEL_BORDER', page=P, panels='P1')['order']; x, y, w, h = o['scope']['border_panels']['P1']['box']
        r = agent(self.proj, 'lettering.panel_scale', **self.at(), panel='P1', percent=50); self.assertIsNotNone(r)
        s = self.state(); self.assertEqual(s['panel_image_scales']['P1']['percent'], 50); self.assertEqual(s['panel_image_scales']['P1']['source']['sha256'], s['registration']['source']['sha256'])
        lay = self.layer(); self.assertEqual(lay.getpixel((x + 2, y + 2)), (255, 255, 255, 255), 'the slot outside the smaller art is white')
        self.assertEqual(lay.getpixel((x + w // 2, y + h // 2))[3], 255)
        agent(self.proj, 'lettering.panel_scale', **self.at(), panel='P1'); s = self.state(); self.assertNotIn('panel_image_scales', s); self.assertNotIn('panel_border_layer', s, 'as drawn again: nothing left in the layer')
        self.assertIn('PANEL_SCALE_INVALID', agent(self.proj, 'lettering.panel_scale', ok=False, **self.at(), panel='P1', percent=10))


if __name__ == '__main__': unittest.main()
