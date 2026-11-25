"""UNIT/HTTP TESTS (Phase 2C), synthetic data only: tail tip, tail attachment, body scale, compact
envelope and the compact-balloon proposal. HUMAN_UI actions use an in-process driver (tests never forge
browser headers over HTTP). Browser qualification is separate."""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY, Service

CONNECTED = PRODUCT / 'examples' / 'synthetic-connected-project'
B1, B2, B3 = 'PAGE_001_P1_B1', 'PAGE_001_P1_B2', 'PAGE_001_P1_B3'
PROFILE = {'schema': 'COMPACT_SHOUT_ENVELOPE/v1', 'base': 'SUPERELLIPSE', 'exponent': 4, 'vertices': 32, 'inner_radius': .94}

DRIVER = r'''
import sys, json
sys.path.insert(0, sys.argv[2])
from sandwich_lettering import server as s
s.bind(sys.argv[1], 'PAGE_001', 8893)
out = []
for q in json.loads(sys.argv[3]):
    h = s.head(); b = next((b for b in s.state()['balloons'] if b['id'] == q.get('balloon_id')), None)
    if b is not None and q.get('dialogue_hash') == '__AUTO__': q['dialogue_hash'] = b['expressive']['text_sha256']
    origin = q.pop('_origin', 'HUMAN_UI')
    try:
        if q.get('proposal_hash') == '__PREVIEW__':
            pv = s.command(dict(q, operation='PREVIEW_COMPACT_BALLOON', base_hash=h['hash'], revision=h['revision']), 'HUMAN_UI'); q['proposal_hash'] = pv.get('proposal_hash')
        r = s.command(dict(q, base_hash=h['hash'], revision=h['revision']), origin); err = None
    except Exception as ex: r = None; err = f'{type(ex).__name__}: {ex}'
    st = s.state(); sc = s.scene_for(st); items = {i['id']: i for i in sc['items']}
    out.append({'error': err, 'result_status': (r or {}).get('status'), 'revision': s.head()['revision'], 'head': s.head(),
                'balloons': {b['id']: b for b in st['balloons']}, 'items': {k: {'bbox': v['bbox_pt'], 'tip': v['tail']['tip'], 'route0': v['tail']['route'][0], 'segments': len(v['body_segments']), 'polygon_n': len(v['polygon']), 'min_pad': v['minimum_padding_pt'], 'lines': v['lines']} for k, v in items.items()},
                'connections': sc['bubble_features']['connections'], 'state_conn': st.get('bubble_connections'), 'svg': sc['svg'], 'hard': [f['code'] for f in sc['findings'] if f['level'] == 'HARD_INVALID']})
print(json.dumps(out))
'''


def project(tmp, mutate=None):
    root = Path(tmp) / 'tail body project'; shutil.copytree(CONNECTED, root)
    if mutate:
        p = root / 'pages/PAGE_001/INITIAL_STATE.json'; s = json.loads(p.read_text(encoding='utf-8')); mutate(s); p.write_text(json.dumps(s), encoding='utf-8')
    return root


def drive(root, ops):
    r = subprocess.run([PY, '-c', DRIVER, str(root), str(PRODUCT), json.dumps(ops)], capture_output=True, text=True, timeout=600, cwd=str(PRODUCT))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


class TailTip(unittest.TestCase):
    def test_set_auto_invalid_undo_redo_lock(self):
        with tempfile.TemporaryDirectory() as t:
            out = drive(project(t), [{'operation': 'TAIL_TIP', 'balloon_id': B3, 'tip_micropt': [330000000, 150000000]},
                                     {'operation': 'TAIL_TIP', 'balloon_id': B3, 'tip_micropt': None},
                                     {'operation': 'TAIL_TIP', 'balloon_id': B3, 'tip_micropt': [1.5, 2]},
                                     {'operation': 'UNDO'}, {'operation': 'REDO'},
                                     {'operation': 'SET_LOCK', 'balloon_id': B3, 'component': 'tail_tip', 'locked': True},
                                     {'operation': 'TAIL_TIP', 'balloon_id': B3, 'tip_micropt': [330000000, 150000000]}])
            set_, auto, bad, undo, redo, lock, locked = out
            self.assertEqual(set_['balloons'][B3]['tail_tip_micropt'], [330000000, 150000000]); self.assertEqual(set_['items'][B3]['tip'], [330.0, 150.0])
            self.assertIn('tail_tip', set_['balloons'][B3]['protected_properties'])
            self.assertIsNone(auto['balloons'][B3]['tail_tip_micropt']); self.assertNotEqual(auto['items'][B3]['tip'], [330.0, 150.0])
            self.assertIn('INVALID_TAIL_TIP', bad['error']); self.assertEqual(bad['revision'], auto['revision'])
            self.assertEqual(undo['balloons'][B3]['tail_tip_micropt'], [330000000, 150000000]); self.assertIsNone(redo['balloons'][B3]['tail_tip_micropt'])
            self.assertIn('COMPONENT_LOCKED', locked['error'])

    def test_missing_field_is_an_error_not_auto(self):
        with tempfile.TemporaryDirectory() as t:
            out = drive(project(t), [{'operation': 'TAIL_TIP', 'balloon_id': B3}, {'operation': 'BODY_SCALE', 'balloon_id': B3}, {'operation': 'TAIL_ATTACHMENT', 'balloon_id': B3}])
            for o, field in zip(out, ('tip_micropt', 'value_ppm', 'segment_index')): self.assertIn(field, o['error']); self.assertEqual(o['revision'], 0)

    def test_tail_tip_controls_connection_activation(self):
        with tempfile.TemporaryDirectory() as t:
            out = drive(project(t), [{'operation': 'MOVE', 'balloon_id': B1, 'origin_micropt': [149344440, 18000000]}, {'operation': 'CONNECT_BUBBLES', 'balloon_id': B2},
                                     {'operation': 'TAIL_TIP', 'balloon_id': B2, 'tip_micropt': [120000000, 150000000]},
                                     {'operation': 'TAIL_TIP', 'balloon_id': B2, 'tip_micropt': [215000000, 38000000]}])
            self.assertEqual(out[1]['connections'], {B2: B1}); self.assertIn('data-connected-bubbles', out[1]['svg'])
            self.assertEqual(out[2]['connections'], {}); self.assertEqual(out[2]['state_conn'][B2], {'enabled': True, 'target_id': None}); self.assertNotIn('data-connected-bubbles', out[2]['svg'])
            self.assertEqual(out[3]['connections'], {B2: B1}); self.assertEqual(out[3]['state_conn'][B2]['target_id'], B1)

    def test_agent_channel_may_edit_tail_unless_human_protected(self):
        with tempfile.TemporaryDirectory() as t:
            out = drive(project(t), [{'operation': 'TAIL_TIP', 'balloon_id': B3, 'tip_micropt': [330000000, 150000000], '_origin': 'AGENT'},
                                     {'operation': 'TAIL_TIP', 'balloon_id': B3, 'tip_micropt': [331000000, 150000000]},
                                     {'operation': 'TAIL_TIP', 'balloon_id': B3, 'tip_micropt': [332000000, 150000000], '_origin': 'AGENT'}])
            self.assertIsNone(out[0]['error']); self.assertNotIn('tail_tip', out[0]['balloons'][B3]['protected_properties'])
            self.assertIn('HUMAN_PROPERTY_PROTECTED', out[2]['error'])


class TailAttachment(unittest.TestCase):
    def test_attachment_moves_tail_root_and_validates_range(self):
        with tempfile.TemporaryDirectory() as t:
            out = drive(project(t), [{'operation': 'TAIL_ATTACHMENT', 'balloon_id': B1, 'segment_index': 4}, {'operation': 'TAIL_ATTACHMENT', 'balloon_id': B1, 'segment_index': 12},
                                     {'operation': 'TAIL_ATTACHMENT', 'balloon_id': B1, 'segment_index': 999}, {'operation': 'TAIL_ATTACHMENT', 'balloon_id': B1, 'segment_index': None}])
            a, b, bad, auto = out
            self.assertEqual(a['balloons'][B1]['tail_attachment_segment'], 4); self.assertEqual(b['balloons'][B1]['tail_attachment_segment'], 12)
            self.assertNotEqual(a['items'][B1]['route0'], b['items'][B1]['route0'])
            self.assertIn('INVALID_TAIL_ATTACHMENT', bad['error']); self.assertIsNone(auto['balloons'][B1]['tail_attachment_segment'])


class BodyScale(unittest.TestCase):
    def test_scale_changes_height_keeps_width_text_and_bounds(self):
        with tempfile.TemporaryDirectory() as t:
            out = drive(project(t), [{'operation': 'BODY_SCALE', 'balloon_id': B3, 'value_ppm': 1150000}, {'operation': 'BODY_SCALE', 'balloon_id': B3, 'value_ppm': 899999},
                                     {'operation': 'BODY_SCALE', 'balloon_id': B3, 'value_ppm': 1200001}, {'operation': 'BODY_SCALE', 'balloon_id': B3, 'value_ppm': 1.1}])
            scaled = out[0]['items'][B3]; self.assertEqual(out[0]['balloons'][B3]['body_scale_ppm'], 1150000)
            self.assertEqual(scaled['bbox'][2], 90.0)  # width unchanged; height ratio is checked in BodyScaleHeight
            self.assertGreaterEqual(scaled['min_pad'], 3.8 - .02)
            for o in out[1:]: self.assertIn('BODY_SCALE_OUT_OF_ENVELOPE', o['error']); self.assertEqual(o['revision'], 1)

    def test_scale_relative_to_default(self):
        with tempfile.TemporaryDirectory() as t:
            out = drive(project(t), [{'operation': 'BODY_SCALE', 'balloon_id': B3, 'value_ppm': 1000000}, {'operation': 'BODY_SCALE', 'balloon_id': B3, 'value_ppm': 1200000}])
            self.assertGreater(out[1]['items'][B3]['bbox'][3], out[0]['items'][B3]['bbox'][3])


class BodyScaleHeight(unittest.TestCase):
    def test_height_scales_with_body_scale_text_stays_contained(self):
        with tempfile.TemporaryDirectory() as t:
            out = drive(project(t), [{'operation': 'BODY_SCALE', 'balloon_id': B3, 'value_ppm': 1000000}, {'operation': 'BODY_SCALE', 'balloon_id': B3, 'value_ppm': 1150000}])
            h1, h2 = out[0]['items'][B3]['bbox'][3], out[1]['items'][B3]['bbox'][3]
            self.assertAlmostEqual(h2 / h1, 1.15, places=6); self.assertEqual(out[1]['items'][B3]['lines'], out[0]['items'][B3]['lines'])
            self.assertGreaterEqual(out[1]['items'][B3]['min_pad'], out[0]['items'][B3]['min_pad'])


PREVIEW_GUARD_CODE = "import sys,json\nsys.path.insert(0,sys.argv[2])\nfrom sandwich_lettering import server as s\ns.bind(sys.argv[1],'PAGE_001',8895)\nh=s.head();b=[x for x in s.state()['balloons'] if x['id']=='PAGE_001_P1_B3'][0];out=[]\ntry:\n    s.command({'operation':'PREVIEW_COMPACT_BALLOON','balloon_id':b['id'],'dialogue_hash':b['expressive']['text_sha256'],'base_hash':'0'*64,'revision':h['revision']},'HUMAN_UI');out.append(None)\nexcept Exception as ex: out.append(str(ex))\ns.command({'operation':'SET_LOCK','balloon_id':b['id'],'component':'width','locked':True,'base_hash':h['hash'],'revision':h['revision']},'HUMAN_UI');h=s.head()\ntry:\n    s.command({'operation':'PREVIEW_COMPACT_BALLOON','balloon_id':b['id'],'dialogue_hash':b['expressive']['text_sha256'],'base_hash':h['hash'],'revision':h['revision']},'HUMAN_UI');out.append(None)\nexcept Exception as ex: out.append(str(ex))\nprint(json.dumps(out))\n"


class CompactPreviewGuards(unittest.TestCase):
    def test_preview_rejects_stale_base_and_width_lock(self):
        with tempfile.TemporaryDirectory() as t:
            r = subprocess.run([PY, '-c', PREVIEW_GUARD_CODE, str(project(t)), str(PRODUCT)], capture_output=True, text=True, timeout=300, cwd=str(PRODUCT)); self.assertEqual(r.returncode, 0, r.stderr)
            stale, locked = json.loads(r.stdout.strip().splitlines()[-1])
            self.assertIn('STATE_CONFLICT_STALE_WRITE', stale); self.assertIn('COMPONENT_LOCKED', locked)


class CompactEnvelope(unittest.TestCase):
    def jagged_with_envelope(self, s, profile=PROFILE, style='JAGGED'):
        b = next(b for b in s['balloons'] if b['id'] == B3); b['expressive']['balloon_style'] = style; b['compact_envelope'] = dict(profile)

    def test_envelope_renders_tv_contour_and_style_change_removes_it(self):
        with tempfile.TemporaryDirectory() as t:
            out = drive(project(t, self.jagged_with_envelope), [{'operation': 'BODY_SCALE', 'balloon_id': B3, 'value_ppm': 1000000},
                                                                 {'operation': 'SET_BALLOON_STYLE', 'balloon_id': B3, 'style': 'NORMAL', 'dialogue_hash': '__AUTO__'}])
            self.assertEqual(out[0]['items'][B3]['polygon_n'], 32); self.assertEqual(out[0]['items'][B3]['segments'], 32)
            self.assertNotIn('UNSUPPORTED_STATE_FEATURE', out[0]['hard'])
            self.assertNotIn('compact_envelope', out[1]['balloons'][B3])

    def test_stale_or_wrong_style_envelope_fails_closed(self):
        for mutate in (lambda s: self.jagged_with_envelope(s, dict(PROFILE, exponent=2)), lambda s: self.jagged_with_envelope(s, style='NORMAL')):
            with tempfile.TemporaryDirectory() as t:
                r = subprocess.run([PY, '-m', 'sandwich_lettering', '--project', str(project(t, mutate)), '--port', '0'], capture_output=True, text=True, timeout=300, cwd=str(PRODUCT))
                self.assertEqual(r.returncode, 2); self.assertIn('STALE_COMPACT_ENVELOPE', r.stderr)


class CompactProposal(unittest.TestCase):
    def test_preview_then_apply_with_fresh_hash_only(self):
        with tempfile.TemporaryDirectory() as t:
            # B3 has no styled spans. (For styled-span balloons the inherited proposal search can raise
            # FONT_REDUCTION_POLICY_REQUIRED from the unstyled baseline fit; that is original behaviour, checked by release tooling.)
            out = drive(project(t), [{'operation': 'APPLY_COMPACT_BALLOON', 'balloon_id': B3, 'dialogue_hash': '__AUTO__', 'proposal_hash': 'stale'},
                                     {'operation': 'APPLY_COMPACT_BALLOON', 'balloon_id': B3, 'dialogue_hash': '__AUTO__', 'proposal_hash': '__PREVIEW__', '_origin': 'AGENT'},
                                     {'operation': 'APPLY_COMPACT_BALLOON', 'balloon_id': B3, 'dialogue_hash': '__AUTO__', 'proposal_hash': '__PREVIEW__'}])
            self.assertIn('COMPACT_PROPOSAL_STALE', out[0]['error']); self.assertIn('HUMAN_COMPACT_APPLY_REQUIRED', out[1]['error'])
            self.assertIsNone(out[2]['error'], out[2]['error']); b = out[2]['balloons'][B3]
            self.assertEqual(b['compact_layout']['schema'], 'JOINT_COMPACT_LAYOUT/v1'); self.assertIn('width', b['protected_properties']); self.assertEqual(out[2]['revision'], 1)


class RestartPersistence(unittest.TestCase):
    def test_all_controls_survive_restart(self):
        with tempfile.TemporaryDirectory() as t:
            root = project(t)
            out = drive(root, [{'operation': 'TAIL_TIP', 'balloon_id': B3, 'tip_micropt': [330000000, 150000000]}, {'operation': 'TAIL_ATTACHMENT', 'balloon_id': B1, 'segment_index': 5},
                               {'operation': 'BODY_SCALE', 'balloon_id': B3, 'value_ppm': 1100000}])
            svc = Service(root).start()
            try:
                j = svc.state(); self.assertEqual(j['head'], out[-1]['head']); self.assertEqual(j['scene']['svg'], out[-1]['svg'])
                bs = {b['id']: b for b in j['state']['balloons']}
                self.assertEqual((bs[B3]['tail_tip_micropt'], bs[B1]['tail_attachment_segment'], bs[B3]['body_scale_ppm']), ([330000000, 150000000], 5, 1100000))
            finally: svc.stop()


if __name__ == '__main__':
    unittest.main()
