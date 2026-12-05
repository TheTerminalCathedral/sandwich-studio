"""HUMAN creative authority (README "Who decides"): the Studio never vetoes a HUMAN creative decision. Every creative
finding, HARD ones included, is advisory: shown, explained and acknowledged by the HUMAN, who may approve anyway; the
record keeps it as acknowledged, not resolved. Only a technical finding (the page cannot be drawn as saved) blocks.
Synthetic data only."""
import shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli
from sandwich_studio import approvals, review, workspace as ws

HARD = {'code': 'BALLOON_COLLISION', 'level': 'HARD_INVALID', 'panel': 'P1', 'objects': [], 'detail': 'Two balloons overlap'}
OVER = {'code': 'TEXT_OVERFLOW', 'level': 'HARD_INVALID', 'panel': 'P1', 'objects': [], 'detail': 'Insufficient appointed padding'}
TECH = {'code': 'UNSUPPORTED_STATE_FEATURE', 'level': 'HARD_INVALID', 'panel': None, 'objects': [], 'detail': 'x'}


class Classification(unittest.TestCase):
    def test_only_a_technical_finding_blocks(self):
        c = approvals.classify({'findings': [HARD, OVER, TECH]})
        self.assertEqual(c['blockers'], [TECH]); self.assertEqual(c['warnings'], [HARD, OVER])
        old = {'blockers': [HARD, TECH], 'warnings': [OVER]}  # a version prepared under the earlier rule
        self.assertEqual(review.advisory(old), dict(old, blockers=[TECH], warnings=[HARD, OVER]))
        must, notes = review.split(review.advisory(old)['warnings']); self.assertEqual(must, [HARD, OVER], 'a HARD finding is never a mere note: it is acknowledged')


class Approval(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='authority ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_human_approves_a_page_with_hard_findings_and_the_record_says_so(self):
        P = 'PAGE_001'; show = lambda: agent(self.proj, 'lettering.show', page=P); s = show(); at = lambda: {'page': P, 'state_hash': show()['head']['hash'], 'revision': show()['head']['revision']}
        b0 = s['balloons'][0]; b1 = next((b for b in s['balloons'][1:] if b.get('panel') == b0.get('panel')), None)
        if b1: agent(self.proj, 'lettering.move', **at(), balloon=b1['id'], x_pt=b0['origin_pt'][0], y_pt=b0['origin_pt'][1])  # two balloons on top of each other
        else: agent(self.proj, 'lettering.move', **at(), balloon=b0['id'], x_pt=b0['origin_pt'][0] + 4000, y_pt=b0['origin_pt'][1])  # a balloon out of its panel
        h = show()['head']; agent(self.proj, 'lettering.save_preview', page=P, state_hash=h['hash'], revision=h['revision'])
        A = approvals.Approvals(ws.Workspace(self.proj)); v = A.prepare(P, h['hash'], h['revision'])
        hard = [f['code'] for f in v['checks']['warnings'] if f['level'] == 'HARD_INVALID']
        self.assertTrue(hard, 'the edit made a HARD finding'); self.assertEqual(v['checks']['blockers'], [], 'a creative finding never blocks')
        st = A.status(P); req = {'version_id': v['version_id'], 'approval_revision': st['revision'], 'approval_base_hash': st['hash'], 'confirmation': approvals.APPROVE_PHRASE}
        with self.assertRaisesRegex(Exception, 'VISUAL_FINDINGS_ACKNOWLEDGMENT_REQUIRED'): A.apply(P, req, 'APPROVE', 'HUMAN_UI')  # SIMULATED HUMAN, not acknowledged
        with self.assertRaisesRegex(Exception, 'HUMAN_APPROVAL_CHANNEL_REQUIRED'): A.apply(P, dict(req, acknowledge_visual_findings=True), 'APPROVE', 'AGENT')
        A.apply(P, dict(req, acknowledge_visual_findings=True), 'APPROVE', 'HUMAN_UI')  # SIMULATED HUMAN: acknowledges and approves anyway
        head = A.head(P); ev = A.event(P, head['hash']); self.assertEqual(head['status'], 'HUMAN_REVIEW_APPROVED')
        self.assertTrue(set(hard) <= {f['code'] for f in ev['visual_findings_acknowledged']}); self.assertTrue(ev['findings_acknowledged_not_resolved'], 'acknowledged, not resolved')
        self.assertTrue(any(f['level'] == 'HARD_INVALID' for f in show()['findings']), 'the finding is still there')

if __name__ == '__main__': unittest.main()
