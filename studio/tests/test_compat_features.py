"""UNIT/HTTP TESTS (Phase 2A): compact layout plans and long-dialogue resize on synthetic data only."""
import hashlib, json, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY, Service, project_copy

LONG = ('We checked every hatch twice before the storm arrived, but the pump on the lower deck kept '
        'failing, so somebody has to go down there right now.')


def set_text(root, text, width=None):
    p = root / 'pages/PAGE_001/INITIAL_STATE.json'; s = json.loads(p.read_text(encoding='utf-8')); b = s['balloons'][0]
    b['text'] = text; b['expressive']['text_sha256'] = hashlib.sha256(text.encode()).hexdigest().upper()
    if width: b['width_micropt'] = width
    p.write_text(json.dumps(s), encoding='utf-8')
    d = root / 'pages/PAGE_001/DIALOGUE_BINDING.json'; x = json.loads(d.read_text(encoding='utf-8')); x['entries'][0]['text'] = text; d.write_text(json.dumps(x), encoding='utf-8')


class LongDialogue(unittest.TestCase):
    def test_long_dialogue_resize_uses_bounded_reflow(self):
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t); set_text(root, LONG, 200000000); svc = Service(root).start()
            try:
                j = svc.state(); b = j['state']['balloons'][0]; h = j['head']
                s, r = svc.command({'operation': 'RESIZE', 'balloon_id': b['id'], 'width_micropt': 180000000, 'base_hash': h['hash'], 'revision': h['revision']})
                self.assertEqual(s, 200, r)
                rb = r['state']['balloons'][0]
                self.assertEqual(rb['interactive_reflow']['width_micropt'], 180000000)
                self.assertEqual(' '.join(rb['interactive_reflow']['lines']), LONG)
                self.assertEqual(r['scene']['items'][0]['lines'], rb['interactive_reflow']['lines'])
            finally:
                svc.stop()


class UnsupportedFeatures(unittest.TestCase):
    def test_malformed_panel_border_layer_is_refused_not_silent(self):
        # Phase 2A reported panel_border_layer as UNSUPPORTED_STATE_FEATURE. Since Phase 3D the core renders an appointed
        # PANEL_BORDER_LAYER/v1 (test_panel_borders); anything else is refused at start (stricter: no render at all).
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t); p = root / 'pages/PAGE_001/INITIAL_STATE.json'; s = json.loads(p.read_text(encoding='utf-8'))
            s['panel_border_layer'] = {'P1': {}}; p.write_text(json.dumps(s), encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'BORDER_LAYER_SCHEMA'): Service(root).start()

    def test_connections_and_layer_order_are_supported_never_flagged(self):
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t); p = root / 'pages/PAGE_001/INITIAL_STATE.json'; s = json.loads(p.read_text(encoding='utf-8'))
            s['bubble_connections'] = {s['balloons'][0]['id']: {'enabled': True, 'target_id': None}}; s['bubble_layer_order'] = [s['balloons'][0]['id']]
            p.write_text(json.dumps(s), encoding='utf-8'); svc = Service(root).start()
            try: self.assertFalse([x for x in svc.state()['scene']['findings'] if x['code'] == 'UNSUPPORTED_STATE_FEATURE'])
            finally:
                svc.stop()

    def test_plain_synthetic_state_has_no_unsupported_finding(self):
        with tempfile.TemporaryDirectory() as t:
            svc = Service(project_copy(t)).start()
            try: self.assertFalse([x for x in svc.state()['scene']['findings'] if x['code'] == 'UNSUPPORTED_STATE_FEATURE'])
            finally: svc.stop()


class CompactLayout(unittest.TestCase):
    CODE = ("import sys,json;sys.path.insert(0,sys.argv[2]);from sandwich_lettering import engine as e, compact_layout as c;e.load(sys.argv[1],'PAGE_001',1);"
            "s=e.read(e.HERE/'INITIAL_STATE.json');b=s['balloons'][0];w=b['width_micropt']/1e6;plain=e.xp.scene(s)['items'][0];"
            "f=e.xp.fit_balloon(s,b,w);b['compact_layout']={'schema':c.SCHEMA,'shape':'TV','lines':plain['lines'],'width_micropt':b['width_micropt'],'input_fingerprint':c.fingerprint(s,b)};"
            "sc=e.xp.scene(s);it=sc['items'][0];print(json.dumps([plain['shape'],it['shape'],it['lines']==plain['lines'],e.digest(sc['svg']),'joint_compact_sha256' in sc['engine_identity']]))")

    def test_compact_plan_changes_body_and_is_deterministic(self):
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t)
            runs = [subprocess.run([PY, '-I', '-c', self.CODE, str(root), str(PRODUCT)], capture_output=True, text=True, timeout=180) for _ in range(2)]
            for r in runs: self.assertEqual(r.returncode, 0, r.stderr)
            a, b = (json.loads(r.stdout) for r in runs)
            self.assertEqual(a, b)
            plain, compact, same_lines, _, flagged = a
            self.assertTrue(same_lines); self.assertTrue(flagged)
            self.assertNotEqual(plain, compact)  # TV contour fitter, not the B1 organic body


if __name__ == '__main__':
    unittest.main()
