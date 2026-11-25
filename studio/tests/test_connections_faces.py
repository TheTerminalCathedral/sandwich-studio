"""HTTP/API + RENDER + UNIT TESTS (Phase 2B), synthetic data only: connected balloons, stacking,
product-owned face qualification. Browser qualification is separate."""
import json, re, shutil, subprocess, tempfile, unittest, xml.etree.ElementTree as ET
from pathlib import Path
from support import PRODUCT, PY, Service

CONNECTED = PRODUCT / 'examples' / 'synthetic-connected-project'
NS = '{http://www.w3.org/2000/svg}'


def connected_copy(tmp):
    dest = Path(tmp) / 'connected project'; shutil.copytree(CONNECTED, dest); return dest


# HUMAN_UI actions need the browser channel headers; tests never forge them over HTTP and use an in-process driver instead.
DRIVER = r'''
import sys, json
sys.path.insert(0, sys.argv[2])
from sandwich_lettering import server as s
s.bind(sys.argv[1], 'PAGE_001', 8891)
out = []
for q in json.loads(sys.argv[3]):
    h = s.head()
    try: r = s.command(dict(q, base_hash=h['hash'], revision=h['revision']), 'HUMAN_UI'); err = None
    except Exception as ex: r = None; err = str(ex)
    st = s.state(); sc = s.scene_for(st)
    out.append({'error': err, 'revision': s.head()['revision'], 'connections': sc['bubble_features']['connections'], 'order': sc['bubble_features']['order'],
                'warnings': [f['code'] for f in sc['findings'] if f['level'] == 'WARNING'], 'hard': [f['code'] for f in sc['findings'] if f['level'] == 'HARD_INVALID'],
                'svg': sc['svg'], 'state_conn': st.get('bubble_connections'), 'layer_order': st.get('bubble_layer_order')})
print(json.dumps(out))
'''

MOVE_B1 = {'operation': 'MOVE', 'balloon_id': 'PAGE_001_P1_B1', 'origin_micropt': [150000000, 18000000]}
CONNECT_B2 = {'operation': 'CONNECT_BUBBLES', 'balloon_id': 'PAGE_001_P1_B2'}


def drive(root, ops):
    r = subprocess.run([PY, '-c', DRIVER, str(root), str(PRODUCT), json.dumps(ops)], capture_output=True, text=True, timeout=300, cwd=str(PRODUCT))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


class Connections(unittest.TestCase):
    def test_connection_activates_only_when_tail_enters_target(self):
        with tempfile.TemporaryDirectory() as t:
            out = drive(connected_copy(t), [CONNECT_B2, MOVE_B1, {'operation': 'DISCONNECT_BUBBLES', 'balloon_id': 'PAGE_001_P1_B2'}])
            inactive, active, off = out
            self.assertEqual(inactive['state_conn'], {'PAGE_001_P1_B2': {'enabled': True, 'target_id': None}})  # stored, not geometrically active
            self.assertEqual(inactive['connections'], {}); self.assertNotIn('data-connected-bubbles', inactive['svg'])
            self.assertEqual(active['connections'], {'PAGE_001_P1_B2': 'PAGE_001_P1_B1'})
            self.assertEqual(active['state_conn']['PAGE_001_P1_B2']['target_id'], 'PAGE_001_P1_B1')
            self.assertEqual(off['connections'], {}); self.assertEqual(off['state_conn']['PAGE_001_P1_B2']['enabled'], False)

    def test_joined_contour_is_one_path_without_internal_divider(self):
        with tempfile.TemporaryDirectory() as t:
            svg = drive(connected_copy(t), [MOVE_B1, CONNECT_B2])[-1]['svg']
            root = ET.fromstring(svg); joined = [g for g in root if g.get('data-connected-bubbles')]
            self.assertEqual(len(joined), 1); self.assertEqual(joined[0].get('data-connected-bubbles'), 'PAGE_001_P1_B1 PAGE_001_P1_B2')
            outlines = [p for p in joined[0].iter(NS + 'path')]
            self.assertEqual(len(outlines), 1)                       # one stroked outline for both bodies + tail
            self.assertEqual(outlines[0].get('fill'), 'white'); self.assertEqual(outlines[0].get('stroke'), 'black')
            members = {g.get('data-balloon'): g for g in root if g.get('data-balloon')}
            for m in ('PAGE_001_P1_B1', 'PAGE_001_P1_B2'):            # texts stay separate, without their own outline
                self.assertIn(m, members); self.assertFalse([p for p in members[m] if p.tag == NS + 'path' and p.get('stroke') == 'black'])

    def test_invalid_target_reported_not_silent(self):
        with tempfile.TemporaryDirectory() as t:
            root = connected_copy(t); p = root / 'pages/PAGE_001/INITIAL_STATE.json'; s = json.loads(p.read_text(encoding='utf-8'))
            s['bubble_connections'] = {'PAGE_001_P1_B2': {'enabled': True, 'target_id': 'NO_SUCH_BALLOON'}}; p.write_text(json.dumps(s), encoding='utf-8')
            r = subprocess.run([PY, '-c', DRIVER, str(root), str(PRODUCT), '[{"operation":"GET_STATE"}]'], capture_output=True, text=True, timeout=300, cwd=str(PRODUCT))
            self.assertIn('CONNECTION_TARGET_UNAVAILABLE', json.loads(r.stdout.strip().splitlines()[-1])[0]['warnings'])

    def test_malformed_connection_fails_closed(self):
        with tempfile.TemporaryDirectory() as t:
            root = connected_copy(t); p = root / 'pages/PAGE_001/INITIAL_STATE.json'; s = json.loads(p.read_text(encoding='utf-8'))
            s['bubble_connections'] = {'PAGE_001_P1_B2': {'enabled': 'yes'}}; p.write_text(json.dumps(s), encoding='utf-8')
            r = subprocess.run([PY, '-m', 'sandwich_lettering', '--project', str(root), '--port', '0'], capture_output=True, text=True, timeout=300, cwd=str(PRODUCT))
            self.assertEqual(r.returncode, 2); self.assertIn('INVALID_BUBBLE_CONNECTION', r.stderr)

    def test_agent_channel_cannot_connect_or_restack(self):
        with tempfile.TemporaryDirectory() as t:
            svc = Service(connected_copy(t)).start()
            try:
                h = svc.state()['head']
                for op in ('CONNECT_BUBBLES', 'BRING_TO_FRONT'):
                    s, err = svc.command({'operation': op, 'balloon_id': 'PAGE_001_P1_B2', 'base_hash': h['hash'], 'revision': h['revision']})
                    self.assertEqual(s, 409); self.assertIn('HUMAN_BUBBLE_LAYER_CONNECTION_AUTHORITY_REQUIRED', err['error'])
            finally: svc.stop()


class Stacking(unittest.TestCase):
    def test_stacking_ops_and_restart_persistence(self):
        with tempfile.TemporaryDirectory() as t:
            root = connected_copy(t)
            out = drive(root, [{'operation': 'BRING_TO_FRONT', 'balloon_id': 'PAGE_001_P1_B1'}, {'operation': 'SEND_BACKWARD', 'balloon_id': 'PAGE_001_P1_B1'},
                               {'operation': 'SEND_TO_BACK', 'balloon_id': 'PAGE_001_P1_B3'}, {'operation': 'BRING_FORWARD', 'balloon_id': 'PAGE_001_P1_B3'}])
            self.assertEqual([o['layer_order'] for o in out], [['PAGE_001_P1_B2', 'PAGE_001_P1_B3', 'PAGE_001_P1_B1'], ['PAGE_001_P1_B2', 'PAGE_001_P1_B1', 'PAGE_001_P1_B3'],
                                                              ['PAGE_001_P1_B3', 'PAGE_001_P1_B2', 'PAGE_001_P1_B1'], ['PAGE_001_P1_B2', 'PAGE_001_P1_B3', 'PAGE_001_P1_B1']])
            paint = [g.get('data-balloon') for g in ET.fromstring(out[-1]['svg']) if g.get('data-balloon')]
            self.assertEqual(paint, out[-1]['layer_order'])        # paint order follows the authored layer order, not array order
            svc = Service(root).start()
            try:
                j = svc.state(); self.assertEqual(j['state']['bubble_layer_order'], out[-1]['layer_order']); self.assertEqual(j['scene']['svg'], out[-1]['svg'])
            finally: svc.stop()


class FaceQualification(unittest.TestCase):
    def test_shipped_receipt_is_fresh_and_faces_selected(self):
        with tempfile.TemporaryDirectory() as t:
            svc = Service(connected_copy(t)).start()
            try:
                j = svc.state(); faces = next(iter(j['catalog'].values()))['faces']
                for style in ('REGULAR', 'BOLD', 'ITALIC', 'BOLD_ITALIC'): self.assertEqual(faces[style]['qualification'], 'QUALIFIED_FOR_TEST_USE', style)
                runs = {t['id']: [(r['style'], r['text']) for r in t['runs']] for t in j['scene']['typography']}
                self.assertEqual(runs['PAGE_001_P1_B1'][0], ('BOLD', 'Morning!')); self.assertIn(('ITALIC', 'really'), runs['PAGE_001_P1_B2'])
                used = {r['face_sha256'] for i in j['scene']['items'] for l in i['glyph_layout'] for r in l['run'].get('runs', [])}  # styled lines only
                self.assertEqual(used, {faces['REGULAR']['sha256'], faces['BOLD']['sha256'], faces['ITALIC']['sha256']})
            finally: svc.stop()

    def test_stale_receipt_fails_closed(self):
        with tempfile.TemporaryDirectory() as t:
            root = connected_copy(t); p = root / 'pages/PAGE_001/BOLD_FACE_QUALIFICATION.json'; r = json.loads(p.read_text(encoding='utf-8'))
            for f in r['faces'].values(): f['engine_sha256'] = '0' * 64
            p.write_text(json.dumps(r), encoding='utf-8')
            done = subprocess.run([PY, '-m', 'sandwich_lettering', '--project', str(root), '--port', '0'], capture_output=True, text=True, timeout=300, cwd=str(PRODUCT))
            self.assertEqual(done.returncode, 2); self.assertIn('STALE_FACE_QUALIFICATION_ENGINE', done.stderr)

    def test_receipt_bound_to_corpus_geometry_engine_script_and_page(self):
        import hashlib
        def start_err(root):
            d = subprocess.run([PY, '-m', 'sandwich_lettering', '--project', str(root), '--port', '0'], capture_output=True, text=True, timeout=300, cwd=str(PRODUCT)); return d.returncode, d.stderr
        with tempfile.TemporaryDirectory() as t:   # dialogue corpus changed consistently in binding and state
            root = connected_copy(t); new = 'Hello? Is anyone here?'
            for rel in ('pages/PAGE_001/DIALOGUE_BINDING.json', 'pages/PAGE_001/INITIAL_STATE.json'):
                p = root / rel; d = json.loads(p.read_text(encoding='utf-8'))
                for x in d.get('entries', []) + d.get('balloons', []):
                    if x.get('entry_id', x.get('id')) == 'PAGE_001_P1_B3':
                        x['text'] = new
                        if 'expressive' in x: x['expressive']['text_sha256'] = hashlib.sha256(new.encode()).hexdigest().upper()
                p.write_text(json.dumps(d), encoding='utf-8')
            code, err = start_err(root); self.assertEqual(code, 2); self.assertIn('STALE_FACE_QUALIFICATION_CORPUS', err)
        for field, expect in (('geometry_engine_sha256', 'STALE_FACE_QUALIFICATION_GEOMETRY_ENGINE'), ('qualification_script_sha256', 'STALE_FACE_QUALIFICATION_SCRIPT')):
            with tempfile.TemporaryDirectory() as t:
                root = connected_copy(t); p = root / 'pages/PAGE_001/BOLD_FACE_QUALIFICATION.json'; r = json.loads(p.read_text(encoding='utf-8'))
                for f in r['faces'].values(): f[field] = '0' * 64
                p.write_text(json.dumps(r), encoding='utf-8'); code, err = start_err(root); self.assertEqual(code, 2); self.assertIn(expect, err)
        with tempfile.TemporaryDirectory() as t:
            root = connected_copy(t); p = root / 'pages/PAGE_001/BOLD_FACE_QUALIFICATION.json'; r = json.loads(p.read_text(encoding='utf-8')); r['page'] = 'OTHER_PAGE'
            p.write_text(json.dumps(r), encoding='utf-8'); code, err = start_err(root); self.assertEqual(code, 2); self.assertIn('STALE_FACE_QUALIFICATION_PAGE', err)

    def test_unqualified_faces_cannot_be_applied(self):
        with tempfile.TemporaryDirectory() as t:
            root = connected_copy(t); (root / 'pages/PAGE_001/BOLD_FACE_QUALIFICATION.json').unlink()
            p = root / 'pages/PAGE_001/INITIAL_STATE.json'; s = json.loads(p.read_text(encoding='utf-8'))
            for b in s['balloons']: b['expressive']['spans'] = []
            p.write_text(json.dumps(s), encoding='utf-8')
            out = drive(root, [{'operation': 'SET_TEXT_STYLE', 'balloon_id': 'PAGE_001_P1_B3', 'start': 0, 'end': 6, 'style': 'BOLD', 'dialogue_hash': s['balloons'][2]['expressive']['text_sha256']}])
            self.assertIn('FONT_STYLE_FACE_UNAVAILABLE', out[0]['error']); self.assertEqual(out[0]['revision'], 0)

    def test_requalification_is_reproducible_and_tool_refuses_silent_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            root = connected_copy(t); rel = root / 'pages/PAGE_001/BOLD_FACE_QUALIFICATION.json'; before = json.loads(rel.read_text(encoding='utf-8'))
            refused = subprocess.run([PY, '-m', 'sandwich_lettering.qualify_faces', '--project', str(root)], capture_output=True, text=True, timeout=300, cwd=str(PRODUCT))
            self.assertEqual(refused.returncode, 2)
            done = subprocess.run([PY, '-m', 'sandwich_lettering.qualify_faces', '--project', str(root), '--replace'], capture_output=True, text=True, timeout=300, cwd=str(PRODUCT))
            self.assertEqual(done.returncode, 0, done.stderr)
            after = json.loads(rel.read_text(encoding='utf-8')); self.assertEqual(after, before)
            self.assertEqual(len(list((root / 'pages/PAGE_001').glob('BOLD_FACE_QUALIFICATION.superseded-*.json'))), 1)


if __name__ == '__main__':
    unittest.main()
