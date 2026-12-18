"""Decision 3: Deterministic crop/stitch (PANEL_REPAIR), neutral pad/unpad (PAGE_REWORK),
and opt-in PAGE_REWORK size_fit for fixed-aspect image generators (Antigravity / Nano Banana).
All image outputs here are SIMULATED via Pillow; zero external/live image calls."""
import json, shutil, tempfile, unittest
from pathlib import Path
from PIL import Image, ImageChops
from test_studio import Studio
from test_story_projects import cli
from test_agent_parity import agent
from sandwich_studio import workspace as ws


class CropStitchAndSizeFit(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='cropstitch '))
        self.proj = self.tmp / 'comic'
        cli('init', '--demo', '--project', self.proj)
        self.st = Studio(self.proj).start()

    def tearDown(self):
        self.st.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _authorize_and_start(self, wid):
        r = agent(self.proj, 'decision.request', kind='WORK_ORDER_AUTHORIZE', id=wid)
        req = agent(self.proj, 'decision.show', id=r['id'])['request']
        c, ans = self.st.nav('/human/decision', {'id': req['id'], 'request_sha256': req['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 200, ans)
        agent(self.proj, 'workorder.start', id=wid)

    def test_panel_repair_prepare_crop_stitch_crop_preserves_outside_pixels(self):
        w = ws.Workspace(self.proj)
        src_path = self.proj / w.current_source('PAGE_001')['path']
        base_im = Image.open(src_path).convert('RGB')
        W, H = base_im.size
        wo = agent(self.proj, 'workorder.prepare', operation='PANEL_REPAIR', page='PAGE_001', region='P1', note='Fix lantern glow in P1')
        wid = wo['order']['id']
        self._authorize_and_start(wid)

        prep = agent(self.proj, 'workorder.prepare_crop', id=wid)
        self.assertEqual(prep['mode'], 'PANEL_REPAIR')
        crop_path = self.proj / prep['crop_input']
        self.assertTrue(crop_path.is_file())
        cw, ch = prep['canvas_size']

        # Negative control: distorted aspect ratio fails closed
        bad_gen = self.tmp / 'distorted.jpg'
        Image.new('RGB', (600, 1200), (200, 100, 50)).save(bad_gen, 'JPEG')
        err = agent(self.proj, 'workorder.stitch_crop', ok=False, id=wid, generated=str(bad_gen))
        self.assertIn('STITCH_ASPECT_DIFFERS', err)

        # Simulated generator output at matching aspect ratio (scaled down like 1K output)
        sim_w, sim_h = max(256, int(round(cw * 0.75))), max(256, int(round(ch * 0.75)))
        good_gen = self.tmp / 'generated_p1.jpg'
        Image.new('RGB', (sim_w, sim_h), (240, 190, 90)).save(good_gen, 'JPEG')

        stitched = agent(self.proj, 'workorder.stitch_crop', id=wid, generated=str(good_gen))
        self.assertEqual(stitched['output_size'], [W, H])
        out_path = self.proj / stitched['output_path']
        out_im = Image.open(out_path).convert('RGB')
        self.assertEqual(out_im.size, (W, H))

        # Verify 100% of pixels outside authorized region are byte-identical to bound artwork
        rx, ry, rw, rh = prep['region']
        diff = ImageChops.difference(base_im, out_im)
        diff.paste((0, 0, 0), (rx, ry, rx + rw, ry + rh))
        self.assertIsNone(diff.getbbox(), 'pixels outside authorized repair region must be untouched')

        # Submit and validate end-to-end
        res_dir = self.proj / 'cache' / 'agent-results' / wid
        (res_dir / 'REPAIR.md').write_text('# Repair\n\nStitched P1 repair.\n', encoding='utf-8')
        agent(self.proj, 'workorder.submit', id=wid, result=str(res_dir))
        val = agent(self.proj, 'workorder.validate', id=wid)
        self.assertEqual(val['state'], 'VALIDATED')

    def test_page_rework_pad_unpad_and_opt_in_size_fit(self):
        w = ws.Workspace(self.proj)
        src_path = self.proj / w.current_source('PAGE_001')['path']
        with Image.open(src_path) as im0:
            W, H = im0.size  # 954x1476 (0.6463)

        # 1. Pad/unpad workflow bridges 2:3 (832x1248, +3.14%) cleanly back to exact 954x1476
        wo1 = agent(self.proj, 'workorder.prepare', operation='PAGE_REWORK', page='PAGE_001', note='Rework full page lighting')
        wid1 = wo1['order']['id']
        self._authorize_and_start(wid1)
        prep1 = agent(self.proj, 'workorder.prepare_crop', id=wid1)
        self.assertEqual(prep1['mode'], 'PAGE_REWORK')
        self.assertEqual(prep1['aspect_name'], '2:3')
        gen_23 = self.tmp / 'nano_23.jpg'
        Image.new('RGB', (832, 1248), (120, 140, 180)).save(gen_23, 'JPEG')
        st1 = agent(self.proj, 'workorder.stitch_crop', id=wid1, generated=str(gen_23))
        self.assertEqual(st1['output_size'], [W, H])
        res_dir1 = self.proj / 'cache' / 'agent-results' / wid1
        (res_dir1 / 'REWORK.md').write_text('# Rework\n\nPadded/unpadded 2:3 rework.\n', encoding='utf-8')
        agent(self.proj, 'workorder.submit', id=wid1, result=str(res_dir1))
        self.assertEqual(agent(self.proj, 'workorder.validate', id=wid1)['state'], 'VALIDATED')

        # 2. Opt-in size_fit=True accepts proportional 477x738 (0% aspect diff) and records size_fit on acceptance
        wo2 = agent(self.proj, 'workorder.prepare', operation='PAGE_REWORK', page='PAGE_001', size_fit='true', note='Proportional rework')
        wid2 = wo2['order']['id']
        self._authorize_and_start(wid2)
        res_dir2 = self.proj / 'cache' / 'agent-results' / wid2
        res_dir2.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (477, 738), (90, 110, 140)).save(res_dir2 / 'rework.png', 'PNG')
        (res_dir2 / 'REWORK.md').write_text('# Rework\n\nProportional size_fit rework.\n', encoding='utf-8')
        agent(self.proj, 'workorder.submit', id=wid2, result=str(res_dir2))
        val2 = agent(self.proj, 'workorder.validate', id=wid2)
        self.assertEqual(val2['state'], 'VALIDATED')
        rid2 = val2['decision_request']['id']
        req2 = agent(self.proj, 'decision.show', id=rid2)['request']
        c, acc = self.st.nav('/human/decision', {'id': req2['id'], 'request_sha256': req2['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 200, acc)
        self.assertEqual(acc['outcome']['result']['effect']['size_fit'], {'fit': 'SIZE_ONLY', 'original_size': [477, 738], 'fitted_size': [W, H]})

    def test_stitch_crop_refuses_unc_and_cross_project_paths(self):
        wo = agent(self.proj, 'workorder.prepare', operation='PANEL_REPAIR', page='PAGE_001', region='P1', note='Confinement check')
        wid = wo['order']['id']
        self._authorize_and_start(wid)
        agent(self.proj, 'workorder.prepare_crop', id=wid)
        # UNC / network path refused
        with self.assertRaisesRegex(AssertionError, 'PATH_REFUSED'):
            agent(self.proj, 'workorder.stitch_crop', id=wid, generated=r'\\server\share\evil.png')
        # Sibling comic project path refused (PATH_IN_ANOTHER_PROJECT)
        other = self.tmp / 'OtherComic'
        cli('init', '--demo', '--project', other)
        other_art = next((other / 'assets').rglob('*.png'))
        with self.assertRaisesRegex(AssertionError, 'PATH_IN_ANOTHER_PROJECT'):
            agent(self.proj, 'workorder.stitch_crop', id=wid, generated=str(other_art))


if __name__ == '__main__':
    unittest.main()
