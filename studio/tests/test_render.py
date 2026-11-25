"""RENDER TESTS: preview corresponds to the reopened saved state (identity + pixel geometry)."""
import json, tempfile, unittest
from pathlib import Path
from PIL import Image
from support import Service, project_copy

SCALE = 400 / 72  # LETTERING_400DPI.png pixels per pt


class PreviewMatchesSavedState(unittest.TestCase):
    def test_preview_from_reopened_state(self):
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t); svc = Service(root).start()
            try:
                j = svc.state(); b = j['state']['balloons'][0]; h = j['head']
                s, j = svc.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [b['origin_micropt'][0] - 30000000, b['origin_micropt'][1] + 20000000], 'base_hash': h['hash'], 'revision': 0})
                self.assertEqual(s, 200, j)
            finally:
                svc.stop()
            svc = Service(root).start()  # export only after a restart, from the reopened revision
            try:
                r = svc.state(); s, ex = svc.command({'operation': 'EXPORT'}); self.assertEqual(s, 200, ex)
                self.assertEqual(ex['state_hash'], r['head']['hash']); self.assertEqual(ex['revision'], 1)
                status, png = svc.get(ex['preview_url']); self.assertEqual(status, 200); self.assertEqual(png[:8], b'\x89PNG\r\n\x1a\n')
                out = root / 'pages/PAGE_001/exports' / r['head']['hash']
                receipt = json.loads((out / 'RECEIPT.json').read_text(encoding='utf-8'))
                self.assertEqual(receipt['state_hash'], r['head']['hash']); self.assertEqual(receipt['status'], 'TEST_ONLY_NOT_ACCEPTED_NOT_PROMOTED')
                self.assertFalse(receipt['refit_at_preview'])
                self.assertEqual((out / 'lettering.svg').read_text(encoding='utf-8'), r['scene']['svg'])
                with Image.open(out / 'REVIEW.png') as im: self.assertEqual(im.size[0], 1100)
                # Painted lettering pixels must sit exactly where the saved geometry says (body + tail).
                item = r['scene']['items'][0]; ox, oy = r['state']['registration']['panels'][item['panel']]['origin_bleed_pt']
                pts = [(ox + x, oy + y) for x, y in item['polygon']] + [(ox + x, oy + y) for x, y in item['tail']['polygon']]
                expect = [min(p[0] for p in pts) * SCALE, min(p[1] for p in pts) * SCALE, max(p[0] for p in pts) * SCALE, max(p[1] for p in pts) * SCALE]
                with Image.open(out / 'LETTERING_400DPI.png') as im:
                    self.assertEqual(im.size, (2750, 4200)); bbox = im.getchannel('A').getbbox()
                for got, want in zip(bbox, expect): self.assertLess(abs(got - want), 12, (bbox, expect))
            finally:
                svc.stop()


if __name__ == '__main__':
    unittest.main()
