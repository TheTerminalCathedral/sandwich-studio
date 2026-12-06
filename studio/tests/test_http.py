"""HTTP/API TESTS: real service process; move, resize, save revision, stop, restart, exact reopen."""
import json, tempfile, unittest
from pathlib import Path
from support import Service, project_copy


def strings(v):
    if isinstance(v, str): yield v
    elif isinstance(v, dict):
        for x in v.values(): yield from strings(x)
    elif isinstance(v, list):
        for x in v: yield from strings(x)


def looks_absolute(s):
    import re
    return bool(re.match(r'^[A-Za-z]:[\\/]', s) or s.startswith('\\\\') or re.match(r'^/(Users|home|tmp|var|mnt|c)/', s))


class SaveReopen(unittest.TestCase):
    def test_move_resize_save_restart_exact(self):
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t); svc = Service(root).start()
            try:
                j = svc.state(); b = j['state']['balloons'][0]; h = j['head']
                self.assertEqual(h['revision'], 0); self.assertEqual(h['status'], 'TEST_ONLY')
                # 403 for a foreign Host header (DNS-rebinding guard inherited from the shared editor).
                self.assertEqual(svc.get('/api/state', host='localhost')[0], 403)
                moved = [b['origin_micropt'][0] + 12500000, b['origin_micropt'][1] + 4250000]
                s, j = svc.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': moved, 'base_hash': h['hash'], 'revision': h['revision']})
                self.assertEqual(s, 200, j); self.assertEqual(j['head']['revision'], 1); self.assertEqual(j['state']['balloons'][0]['origin_micropt'], moved)
                # Stale write refused, nothing written.
                s, err = svc.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [0, 0], 'base_hash': h['hash'], 'revision': h['revision']})
                self.assertEqual(s, 409); self.assertIn('STATE_CONFLICT_STALE_WRITE', err['error'])
                h1 = j['head']
                s, j = svc.command({'operation': 'RESIZE', 'balloon_id': b['id'], 'width_micropt': 171000000, 'base_hash': h1['hash'], 'revision': h1['revision']})
                self.assertEqual(s, 200, j); self.assertEqual(j['head']['revision'], 2); self.assertEqual(j['state']['balloons'][0]['width_micropt'], 171000000)
                self.assertEqual(j['scene']['items'][0]['bbox_pt'][2], 171.0)
                # Agent channel may not undo (HUMAN browser channel only).
                s, err = svc.command({'operation': 'UNDO', 'base_hash': j['head']['hash'], 'revision': 2})
                self.assertEqual(s, 409); self.assertIn('HUMAN_UI_AUTHORITY_REQUIRED', err['error'])
                s, ex = svc.command({'operation': 'EXPORT'}); self.assertEqual(s, 200, ex); self.assertEqual(ex['revision'], 2)
                saved_head, saved_state, saved_scene = j['head'], j['state'], j['scene']
                # No absolute local paths in served state or written project metadata.
                status, raw = svc.get('/api/state')
                docs = {'/api/state': json.loads(raw)}
                for f in (root / 'pages/PAGE_001/FACE_CATALOG.json', next((root / 'pages/PAGE_001/exports').glob('*/raster-input.json')), root / 'pages/PAGE_001/SERVICE_SESSION.json'):
                    docs[f.name] = json.loads(f.read_text(encoding='utf-8'))
                for name, doc in docs.items():
                    for value in strings(doc):
                        self.assertFalse(looks_absolute(value), (name, value[:80]))
                    flat = json.dumps(doc).lower()
                    for leak in (str(root.resolve()).lower(), str(Path(__file__).resolve().parents[1]).lower()):
                        self.assertNotIn(json.dumps(leak)[1:-1], flat, name)
            finally:
                svc.stop()
            svc2 = Service(root).start()
            try:
                r = svc2.state()
                self.assertEqual(r['head'], saved_head)
                self.assertEqual(r['state'], saved_state)
                self.assertEqual(r['state']['balloons'][0]['origin_micropt'], moved)
                self.assertEqual(r['state']['balloons'][0]['width_micropt'], 171000000)
                self.assertEqual(r['scene']['svg'], saved_scene['svg'])
                self.assertEqual(r['scene']['items'][0]['bbox_pt'], saved_scene['items'][0]['bbox_pt'])
            finally:
                svc2.stop()

    def test_validation_rejects_bad_geometry(self):
        with tempfile.TemporaryDirectory() as t:
            svc = Service(project_copy(t)).start()
            try:
                j = svc.state(); b = j['state']['balloons'][0]; h = j['head']
                for q, code in (({'operation': 'RESIZE', 'width_micropt': 10}, 'INVALID_WIDTH'), ({'operation': 'MOVE', 'origin_micropt': [1.5, 2]}, 'INVALID_COORDINATE'),
                                ({'operation': 'SET_TEXT_STYLE'}, 'HUMAN_EXPRESSIVE_STYLE_AUTHORITY_REQUIRED'), ({'operation': 'TAIL_TIP', 'tip_micropt': [1.5, 2]}, 'INVALID_TAIL_TIP'), ({'operation': 'TAIL_TIP'}, 'tip_micropt'), ({'operation': 'BODY_SCALE', 'value_ppm': 1300000}, 'BODY_SCALE_OUT_OF_ENVELOPE'), ({'operation': 'RESET_BALLOON_DEFAULTS'}, 'HUMAN_UI_AUTHORITY_REQUIRED'), ({'operation': 'SET_LOCK', 'component': 'position', 'locked': True}, 'HUMAN_LOCK_AUTHORITY_REQUIRED')):
                    s, err = svc.command(dict(q, balloon_id=b['id'], base_hash=h['hash'], revision=h['revision']))
                    self.assertEqual(s, 409); self.assertIn(code, err['error'])
                self.assertEqual(svc.state()['head'], h)
            finally:
                svc.stop()


if __name__ == '__main__':
    unittest.main()
