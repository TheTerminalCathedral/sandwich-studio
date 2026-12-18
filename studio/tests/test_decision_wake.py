"""Regression tests for issue #67: opt-in local decision wakeup and #76 shutdown non-blocking."""
import json, sys, tempfile, threading, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_studio import Studio
from test_story_projects import cli
from sandwich_studio import actions, connection, upgrade


class DecisionWakeTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.home = Path(self.td.name)
        self.root = self.home / 'demo-comic'
        cli('init', '--demo', '--project', self.root, '--id', 'WAKE_TEST_COMIC', '--name', 'Wake Test Comic')
        self.studio = Studio(self.root).start()
        self.addCleanup(self.studio.kill)
        st, conn_d = self.studio.nav('/human/connect', {})
        self.assertEqual(st, 200, conn_d)
        self.conn = conn_d['code']
        self.pid = connection.facts(self.root)['project_id']

    def tearDown(self):
        self.studio.kill()
        self.td.cleanup()

    def test_default_off_returns_subscription_disabled(self):
        st, d = self.studio.http.get('/api/decision-wake')
        self.assertEqual(st, 200)
        self.assertFalse(d['enabled'])
        out = actions.wait_news(self.root, self.conn, since='0', timeout=10)
        self.assertFalse(out['woke'])
        self.assertEqual(out['reason'], 'SUBSCRIPTION_DISABLED')
        self.assertFalse(out['enabled'])

    def test_toggle_on_wakes_on_decision_commit_with_zero_authority_hint(self):
        # Turn ON decision wakeup via HUMAN endpoint
        st, d = self.studio.nav('/human/decision-wake', {'enabled': True})
        self.assertEqual(st, 200, d)
        self.assertTrue(d['enabled'])
        self.assertTrue((self.root / 'cache' / 'DECISION_WAKE.json').is_file())

        # Prepare a work order and create a decision request with distinct comic text to verify no leakage
        secret_prompt = 'UNIQUE_COMIC_TEXT_NEVER_LEAK_XYZ987'
        wo = actions.call(self.root, 'workorder.prepare', {
            'operation': 'CREATIVE_IMAGE', 'note': secret_prompt, 'purpose': 'STYLE',
            'instruction': 'Prepare a test style work order',
        }, self.pid, self.conn)['result']
        req = actions.call(self.root, 'decision.request', {
            'kind': 'WORK_ORDER_AUTHORIZE', 'id': wo['order']['id'], 'note': secret_prompt,
            'instruction': 'Ask the human to authorize the test work order',
        }, self.pid, self.conn)['result']
        did = req['id']

        news0 = actions.call(self.root, 'decision.news', {}, self.pid, self.conn)['result']
        since = news0['next']

        result = {}

        def _waiter():
            result['out'] = actions.wait_news(self.root, self.conn, since=since, timeout=15)

        wt = threading.Thread(target=_waiter, daemon=True)
        wt.start()
        time.sleep(0.25)
        self.assertTrue(wt.is_alive(), 'wait_news should block until a decision is committed')

        # HUMAN answers the decision
        _, decs = self.studio.http.get('/api/decisions')
        req_sha = next(x['request']['request_sha256'] for x in decs if x['request']['id'] == did)
        st, ans = self.studio.nav('/human/decision', {
            'id': did, 'request_sha256': req_sha, 'answer': 'DECLINE', 'note': 'Looks good',
        })
        self.assertEqual(st, 200, ans)

        wt.join(timeout=5)
        self.assertFalse(wt.is_alive(), 'wait_news should wake immediately on HUMAN decision commit')
        out = result['out']
        self.assertTrue(out['woke'])
        self.assertEqual(out['reason'], 'DECISION_RECORDED')
        self.assertIn(did, out['decision_ids'])
        self.assertTrue(out['next'])
        # Zero-authority & privacy: must not leak comic text or decision note
        serialized = json.dumps(out)
        self.assertNotIn(secret_prompt, serialized)
        self.assertNotIn('Looks good', serialized)

    def test_toggle_off_while_waiting_releases_immediately(self):
        self.studio.nav('/human/decision-wake', {'enabled': True})
        news0 = actions.call(self.root, 'decision.news', {}, self.pid, self.conn)['result']
        result = {}

        def _waiter():
            result['out'] = actions.wait_news(self.root, self.conn, since=news0['next'], timeout=15)

        wt = threading.Thread(target=_waiter, daemon=True)
        wt.start()
        time.sleep(0.25)
        self.assertTrue(wt.is_alive())

        self.studio.nav('/human/decision-wake', {'enabled': False})
        wt.join(timeout=5)
        self.assertFalse(wt.is_alive())
        self.assertFalse(result['out']['woke'])
        self.assertEqual(result['out']['reason'], 'SUBSCRIPTION_DISABLED')

    def test_wait_news_does_not_block_issue_76_close_studios(self):
        self.studio.nav('/human/decision-wake', {'enabled': True})
        news0 = actions.call(self.root, 'decision.news', {}, self.pid, self.conn)['result']
        result = {}

        def _waiter():
            result['out'] = actions.wait_news(self.root, self.conn, since=news0['next'], timeout=20)

        wt = threading.Thread(target=_waiter, daemon=True)
        wt.start()
        time.sleep(0.25)
        self.assertTrue(wt.is_alive())

        # /api/status must report idle (active_tasks == 0, dirty_tab == False) while wait_news blocks
        st, status = self.studio.http.get('/api/status')
        self.assertEqual(st, 200)
        self.assertFalse(status['dirty_tab'])
        self.assertEqual(status['active_tasks'], 0)

        # #76 upgrade.close_studios must close Studio cleanly without being blocked by wait_news
        res = upgrade.close_studios(self.home, ask=lambda lines: None)
        self.assertEqual([x['project_id'] for x in res['closed']], ['WAKE_TEST_COMIC'])
        self.assertEqual(res['refused'], [])
        self.assertEqual(res['still_blocking'], [])

        wt.join(timeout=5)
        self.assertFalse(wt.is_alive(), 'wait_news must release immediately when Studio closes')
        self.assertFalse(result['out']['woke'])
        self.assertIn(result['out']['reason'], ('STUDIO_CLOSING', 'STUDIO_CLOSED'))


if __name__ == '__main__':
    unittest.main()
