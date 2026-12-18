"""Issue #79: Combined Revision & Source Review (read-only view, propose script update from page wording with provenance,
and fail-closed Inbox decision dependencies keeping every authority decision separate)."""
import json, shutil, tempfile, unittest
from pathlib import Path
from test_studio import Studio
from test_story_projects import cli
from test_agent_parity import agent
from sandwich_studio import documents as dm, workspace as ws


class CombinedReview(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='combined '))
        self.proj = self.tmp / 'comic'
        cli('init', '--demo', '--project', self.proj)
        agent(self.proj, 'lettering.show', page='PAGE_001')
        self.st = Studio(self.proj).start()

    def tearDown(self):
        self.st.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_combined_review_propose_script_and_fail_closed_dependencies(self):
        # Create and appoint an initial SCENE_SCRIPT document
        store = dm.Store(self.proj)
        store.create('SCENE_01', 'SCENE_SCRIPT', 'Scene 1 Script', actor='HUMAN')
        v1 = store.add_version('SCENE_01', b'Panel 1\nOLD: Original script line.\n', 'v1', 'HUMAN')
        r_app1 = agent(self.proj, 'decision.request', kind='DOCUMENT_APPOINT', document='SCENE_01', version_id=v1['version_id'])
        req1 = agent(self.proj, 'decision.show', id=r_app1['id'])['request']
        c, _ = self.st.nav('/human/decision', {'id': req1['id'], 'request_sha256': req1['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 200)

        # Propose script update from exact PAGE_001 wording -> creates candidate version with provenance, never auto-appoints
        c, prop = self.st.nav('/human/propose-script-from-page', {'page': 'PAGE_001', 'document': 'SCENE_01', 'source_version': 'CURRENT'})
        self.assertEqual(c, 200, prop)
        self.assertFalse(prop['appointed'])
        self.assertEqual(prop['provenance']['page'], 'PAGE_001')
        self.assertEqual(store.current('SCENE_01')['version_id'], v1['version_id'], 'proposing must never auto-appoint')

        # Create a prerequisite decision (work order authorize) and a dependent DOCUMENT_APPOINT decision
        wo = agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page='PAGE_001')
        wid = wo['order']['id']
        r_pre = agent(self.proj, 'decision.request', kind='WORK_ORDER_AUTHORIZE', id=wid)
        r_dep = agent(self.proj, 'decision.request', kind='DOCUMENT_APPOINT', document='SCENE_01', version_id=prop['version_id'], depends_on=r_pre['id'])

        # Combined review endpoint shows source diff + open dependency blocked by prerequisite
        code, cr = self.st.http.get('/api/page/PAGE_001/combined-review')
        self.assertEqual(code, 200, cr)
        self.assertEqual(cr['page'], 'PAGE_001')
        sc_doc = next(d for d in cr['source_documents'] if d['document'] == 'SCENE_01')
        self.assertTrue(sc_doc['has_unappointed_candidate'])
        self.assertIsNotNone(sc_doc['diff'])
        dep_entry = next(d for d in cr['open_decisions'] if d['id'] == r_dep['id'])
        self.assertEqual(dep_entry['depends_on'], r_pre['id'])
        self.assertTrue(dep_entry['blocked_by_prerequisite'])

        # Attempting to confirm dependent decision BEFORE prerequisite is confirmed fails closed
        req_dep = agent(self.proj, 'decision.show', id=r_dep['id'])['request']
        c, err = self.st.nav('/human/decision', {'id': req_dep['id'], 'request_sha256': req_dep['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 409)
        self.assertIn('PREREQUISITE_DECISION_NOT_CONFIRMED', str(err))
        self.assertEqual(store.current('SCENE_01')['version_id'], v1['version_id'])

        # Confirm prerequisite -> still does NOT auto-appoint SCENE_01
        req_pre = agent(self.proj, 'decision.show', id=r_pre['id'])['request']
        c, _ = self.st.nav('/human/decision', {'id': req_pre['id'], 'request_sha256': req_pre['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 200)
        self.assertEqual(store.current('SCENE_01')['version_id'], v1['version_id'])

        # Now dependent decision can be confirmed explicitly by HUMAN
        c, ok = self.st.nav('/human/decision', {'id': req_dep['id'], 'request_sha256': req_dep['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 200, ok)
        self.assertEqual(store.current('SCENE_01')['version_id'], prop['version_id'])


if __name__ == '__main__':
    unittest.main()
