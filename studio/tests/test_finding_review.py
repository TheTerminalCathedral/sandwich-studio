"""WP05 (P0): finding review (sandwich_lettering/finding_review.py). Synthetic data only. The HUMAN keeps a warning on
purpose or reopens it; a kept finding goes stale when it or its balloons change; an agent cannot review; nothing is
accepted or waived."""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY
from sandwich_lettering import finding_review as fr

CONNECTED = PRODUCT / 'examples' / 'synthetic-connected-project'

# HUMAN_UI actions need the browser channel headers; as in the other editor tests, an in-process driver is used.
DRIVER = r'''
import sys, json
sys.path.insert(0, sys.argv[2])
from sandwich_lettering import server as s, agent_ops
s.bind(sys.argv[1], 'PAGE_001', 8893)
def fid(obj):
    return next(f['finding_id'] for f in s.scene_for(s.state())['findings'] if f['objects'] == [obj])
out = []
for origin, q in json.loads(sys.argv[3]):
    h = s.head(); q = dict(q, base_hash=h['hash'], revision=h['revision'])
    if 'finding_of' in q: q['finding_id'] = fid(q.pop('finding_of'))
    try: s.command(q, origin); err = None
    except Exception as ex: err = str(ex)
    st = s.state(); sc = s.scene_for(st)
    out.append({'error': err, 'revision': s.head()['revision'], 'warnings': sc['warnings'], 'hard': sc['hard_findings'], 'status': sc['status'],
                'review': {f['objects'][0]: (f.get('review') or {}).get('state') for f in sc['findings'] if f['objects']},
                'decisions': st.get('lettering_review_decisions'), 'summary': sc['review'], 'brief': agent_ops.brief(s.payload(st, s.head())),
                'last': json.loads((s.H / 'draft' / 'history.jsonl').read_text(encoding='utf-8').splitlines()[-1]) if (s.H / 'draft' / 'history.jsonl').exists() else None})
print(json.dumps(out))
'''

B1, B2 = 'PAGE_001_P1_B1', 'PAGE_001_P1_B2'
KEEP = {'operation': 'REVIEW_KEEP_INTENTIONAL'}
REOPEN = {'operation': 'REVIEW_REOPEN'}


def drive(root, ops):
    r = subprocess.run([PY, '-c', DRIVER, str(root), str(PRODUCT), json.dumps(ops)], capture_output=True, text=True, timeout=600, cwd=str(PRODUCT))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


class FindingReview(unittest.TestCase):
    def setUp(self): self.tmp = Path(tempfile.mkdtemp(prefix='review ')); self.root = self.tmp / 'connected project'; shutil.copytree(CONNECTED, self.root)
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def test_keep_goes_stale_on_change_reopen_and_undo(self):
        out = drive(self.root, [('HUMAN_UI', dict(KEEP, finding_of=B1)), ('HUMAN_UI', dict(KEEP, finding_of=B2)),
                                ('HUMAN_UI', {'operation': 'MOVE', 'balloon_id': B1, 'origin_micropt': [44000000, 18000000]}),
                                ('HUMAN_UI', dict(REOPEN, finding_of=B2)), ('HUMAN_UI', {'operation': 'UNDO'})])
        keep, keep2, moved, reopened, undone = out
        self.assertIsNone(keep['error']); self.assertEqual(keep['review'][B1], 'KEPT_INTENTIONAL'); self.assertIsNone(keep['review'][B2])
        (d,) = keep['decisions'].values()
        self.assertEqual({k: d[k] for k in ('decision', 'actor', 'page_acceptance', 'validator_waiver')}, {'decision': 'INTENTIONAL_FINDING_ONLY', 'actor': 'HUMAN_UI', 'page_acceptance': False, 'validator_waiver': False})
        self.assertEqual(keep['last']['provenance']['actor'], 'HUMAN', 'recorded in the draft history as the HUMAN')
        b = keep['brief']; self.assertEqual(b['review']['kept'], 1); self.assertEqual(sorted((f.get('review') or {}).get('state', '') for f in b['findings']), ['', '', 'KEPT_INTENTIONAL'], 'the agent reads the review state')
        for o in out: self.assertEqual((o['warnings'], o['hard']), (3, 0), 'a review changes no count')
        self.assertEqual(keep['status'], out[0]['status'], 'nor the status')
        self.assertEqual((keep2['summary']['kept'], keep2['revision']), (2, keep['revision'] + 1))
        self.assertEqual((moved['review'][B1], moved['review'][B2]), ('STALE', 'KEPT_INTENTIONAL'), 'a changed balloon needs a new look; the other stays kept')
        self.assertEqual(reopened['review'][B2], None); self.assertEqual(len(reopened['decisions']), 1)
        self.assertEqual(undone['review'][B2], 'KEPT_INTENTIONAL', 'undo brings the decision back')

    def test_an_agent_cannot_review_and_unknown_findings_are_refused(self):
        out = drive(self.root, [('AGENT_INSTRUCTED', dict(KEEP, finding_of=B1, instruction='the HUMAN said keep it')), ('AGENT', dict(KEEP, finding_of=B1)),
                                ('HUMAN_UI', dict(KEEP, finding_id='0' * 64)), ('HUMAN_UI', dict(REOPEN, finding_of=B1))])
        self.assertIn('FINDING_REVIEW_IS_A_HUMAN_DECISION', out[0]['error']); self.assertTrue(out[1]['error'])
        self.assertIn('FINDING_NOT_FOUND', out[2]['error']); self.assertIn('FINDING_NOT_REVIEWED', out[3]['error'])
        self.assertTrue(all(o['decisions'] is None and o['revision'] == out[0]['revision'] for o in out), 'nothing was written')


class Rules(unittest.TestCase):
    STATE = {'balloons': [{'id': 'A', 'text': 'Hi'}, {'id': 'B', 'text': 'Yo'}]}
    HARD = {'code': 'BALLOON_COLLISION', 'level': 'HARD_INVALID', 'panel': 'P1', 'objects': ['A', 'B'], 'detail': 'x'}
    WARN = {'code': 'READING_ORDER_RISK', 'level': 'WARNING', 'panel': 'P1', 'objects': ['B', 'A'], 'detail': 'y'}

    def scene(self): return {'findings': [dict(self.HARD), dict(self.WARN)], 'warnings': 1, 'hard_findings': 1}

    def test_a_hard_finding_is_not_kept_and_old_decisions_are_carried(self):
        s = json.loads(json.dumps(self.STATE))
        with self.assertRaisesRegex(ValueError, 'FINDING_BLOCKS'): fr.mutate(s, dict(KEEP, finding_id=fr.finding_id(self.HARD)), self.scene(), 'HUMAN_UI')
        self.assertEqual(fr.finding_id(self.WARN), fr.finding_id(dict(self.WARN, objects=['A', 'B'], detail='other')), 'the id names the finding, not its wording')
        old = {'f' * 64: {'fingerprint': '1' * 64, 'decision': 'INTENTIONAL_FINDING_ONLY', 'actor': 'HUMAN_UI', 'page_acceptance': False, 'validator_waiver': False}}
        s['lettering_review_decisions'] = dict(old); fr.mutate(s, dict(KEEP, finding_id=fr.finding_id(self.WARN)), self.scene(), 'HUMAN_UI')
        sc = fr.decorate(s, self.scene())
        self.assertEqual((sc['review']['kept'], sc['review']['not_matched'], sc['warnings']), (1, ['f' * 64], 1))
        self.assertEqual(s['lettering_review_decisions']['f' * 64], old['f' * 64], 'a decision of an earlier checker is kept unchanged')
        s['balloons'][1]['text'] = 'Yo!'; self.assertEqual(fr.decorate(s, self.scene())['findings'][1]['review']['state'], 'STALE', 'a changed text of a named balloon')


if __name__ == '__main__': unittest.main()
