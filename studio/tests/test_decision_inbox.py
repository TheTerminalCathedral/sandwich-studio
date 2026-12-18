"""WP02 (issue #50): the Decision Inbox. Several requests answered with one HUMAN confirmation of an exact selection, each
one checked again and recorded on its own; decisions the HUMAN makes directly, without a request first; and what must
still be answered on its own. Synthetic data only; the window on the desktop is SIMULATED (tests/studio_runner.py)."""
import json, shutil, tempfile, unittest
from pathlib import Path
from test_studio import Studio
from test_agent_parity import agent, cli, PID
from sandwich_studio import documents as dm, workspace as ws, decisions, approvals, work_orders as wo


class Inbox(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='decision inbox ')); self.proj = self.tmp / 'Synthetic Comic'; cli('init', '--demo', '--project', self.proj); self.sts = []

    def tearDown(self):
        for s in self.sts: s.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def studio(self): s = Studio(self.proj).start(); self.sts.append(s); return s

    def order(self, page):
        agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page=page); return agent(self.proj, 'workorder.list')[-1]['order']['id']

    def ask(self, st, kind, **a):
        r = agent(self.proj, 'decision.request', kind=kind, **a); return next(x for x in st.http.get('/api/decisions')[1] if x['request']['id'] == r['id'])['request']

    def item(self, r, **k): return {'id': r['id'], 'request_sha256': r['request_sha256'], 'looked': True, **k}

    def windows(self, st): return st.asked().count('\n=====\n')

    def state(self, wid): return next(x for x in agent(self.proj, 'workorder.list') if x['order']['id'] == wid)['state']

    def test_one_confirmation_answers_an_exact_selection_and_each_item_is_recorded_on_its_own(self):
        st = self.studio(); w1, w2 = self.order('PAGE_001'), self.order('PAGE_002')
        r1, r2 = self.ask(st, 'WORK_ORDER_AUTHORIZE', id=w1), self.ask(st, 'WORK_ORDER_AUTHORIZE', id=w2)
        inbox = st.http.get('/api/decisions/inbox')[1]; self.assertEqual({x['request']['id']: x['on_its_own'] for x in inbox['requests']}, {r1['id']: None, r2['id']: None}, 'both can join a batch')
        before = self.windows(st); c, out = st.nav('/human/decisions', {'answer': 'CONFIRM', 'items': [self.item(r1), self.item(r2)]}); self.assertEqual(c, 200, out)
        self.assertEqual(self.windows(st) - before, 1, 'one window for the whole selection'); self.assertIn('Confirm these 2 decisions', st.asked()); self.assertIn(r1['id'], st.asked()); self.assertIn(r2['id'], st.asked())
        self.assertEqual([(x['id'], x['outcome']) for x in out['results']], [(r1['id'], 'CONFIRMED'), (r2['id'], 'CONFIRMED')]); self.assertEqual((self.state(w1), self.state(w2)), ('AUTHORIZED', 'AUTHORIZED'))
        for r in (r1, r2):
            o = ws.read_json(self.proj / 'reviews/decision-requests' / r['id'] / 'OUTCOME.json'); self.assertEqual((o['answer'], o['decided_by'], o['via']), ('CONFIRMED', 'HUMAN_BROWSER_CHANNEL', {'batch': out['id']}))
        b = self.proj / 'reviews/decision-batches' / out['id']; sel = ws.read_json(b / 'SELECTION.json'); self.assertEqual([x['id'] for x in sel['items']], [r1['id'], r2['id']]); self.assertEqual(ws.read_json(b / 'OUTCOMES.json')['results'], out['results'])
        self.assertEqual(st.http.get('/api/decisions/inbox')[1]['batches'][0]['results'], out['results'], 'the Inbox shows the batch and what came of each item')
        self.assertTrue(decisions.confirmed(self.proj, r1['id'], 'WORK_ORDER_AUTHORIZE', {'id': w1}), 'a batch answer is a confirmed HUMAN decision like any other')

    def test_a_selection_is_refused_as_a_whole_before_the_window_when_it_cannot_be_answered_together(self):
        st = self.studio(); w1, w2 = self.order('PAGE_001'), self.order('PAGE_002'); a, rj = self.ask(st, 'WORK_ORDER_AUTHORIZE', id=w1), self.ask(st, 'WORK_ORDER_REJECT', id=w1); b = self.ask(st, 'WORK_ORDER_AUTHORIZE', id=w2)
        before = self.windows(st)
        for items, code in (([self.item(a), self.item(rj)], 'BATCH_ITEMS_DEPEND_ON_EACH_OTHER'), ([self.item(a), {**self.item(b), 'looked': False}], 'LOOK_AT_IT_FIRST'), ([self.item(a), self.item(a)], 'BATCH_SELECTION_INVALID'),
                            ([self.item(a), {**self.item(b), 'request_sha256': '0' * 64}], 'DECISION_RELOAD'), ([self.item(b)] * 0, 'BATCH_SELECTION_INVALID')):
            c, e = st.nav('/human/decisions', {'answer': 'CONFIRM', 'items': items}); self.assertEqual(c, 409, items); self.assertIn(code, e['error'])
        self.assertEqual(self.windows(st), before, 'nothing was asked'); self.assertFalse((self.proj / 'reviews/decision-batches').exists(), 'nothing was recorded'); self.assertEqual((self.state(w1), self.state(w2)), ('PREPARED', 'PREPARED'))
        c, e = st.post('/human/decisions', {'answer': 'CONFIRM', 'items': [self.item(a), self.item(b)]}); self.assertEqual(c, 409); self.assertIn('NOT_CONFIRMED_BY_HUMAN', e['error'])  # Cancel in the window
        self.assertEqual((self.state(w1), self.state(w2)), ('PREPARED', 'PREPARED')); self.assertFalse((self.proj / 'reviews/decision-batches').exists())
        c, out = st.nav('/human/decisions', {'answer': 'DECLINE', 'items': [self.item(rj), self.item(b, looked=False)]}); self.assertEqual(c, 200, out); self.assertEqual({x['outcome'] for x in out['results']}, {'DECLINED'}, 'declining needs no look')
        self.assertEqual(self.state(w1), 'PREPARED', 'declining a request to reject decides nothing about the work order'); self.assertIn('Decline these 2 requests', st.asked())
        self.assertEqual(st.http.req('POST', '/human/decisions', {'answer': 'CONFIRM', 'items': [self.item(a)]}, {})[0], 403, 'no browser session: refused')

    def test_what_changed_after_the_window_is_skipped_and_what_needs_its_own_answer_never_joins(self):
        st = self.studio(); w1, w2 = self.order('PAGE_001'), self.order('PAGE_002'); a, b = self.ask(st, 'WORK_ORDER_AUTHORIZE', id=w1), self.ask(st, 'WORK_ORDER_AUTHORIZE', id=w2)
        st.kill(); self.sts.remove(st)
        w = ws.Workspace(self.proj); D = decisions.Decisions(w, approvals.Approvals(w)); body = {'answer': 'CONFIRM', 'items': [self.item(a), self.item(b)]}; D.selection(body)
        o = wo.Orders(w); s = o.show(w2)['order']; o.human({'id': w2, 'order_sha256': s['order_sha256'], 'operation': 'REJECT', 'reason': 'changed my mind'})  # while the window was open (SIMULATED)
        out = D.batch(body, 'the window text'); self.assertEqual([x['outcome'] for x in out['results']], ['CONFIRMED', 'SKIPPED']); self.assertIn('stale', out['results'][1]['reason'].lower())
        self.assertFalse((self.proj / 'reviews/decision-requests' / b['id'] / 'OUTCOME.json').exists(), 'nothing was decided for the skipped one')
        self.assertEqual(D.show(b['id'])['state'], 'STALE'); self.assertEqual(ws.read_json(self.proj / 'reviews/decision-batches' / out['id'] / 'OUTCOMES.json')['results'][1]['outcome'], 'SKIPPED')
        for k, why in decisions.ON_ITS_OWN.items(): self.assertTrue(why.endswith('.'), k)
        fake = {'request': {'kind': 'PAGE_FINAL', 'facts': {'page': 'PAGE_001'}}, 'state': 'OPEN'}; self.assertIn('on its own', D.on_its_own(fake))
        self.assertNotEqual(decisions.subject({'kind': 'REFERENCE_RULING', 'facts': {'entity': 'Y', 'role': 'IDENTITY'}}), decisions.subject({'kind': 'REFERENCE_RULING', 'facts': {'entity': 'X', 'role': 'IDENTITY'}}), 'rulings on different slots are separate (issue #63)')
        self.assertEqual(decisions.subject({'kind': 'REFERENCE_RULING', 'facts': {'entity': 'X', 'role': 'IDENTITY', 'sha256': 'A'}}), decisions.subject({'kind': 'REFERENCE_RULING', 'facts': {'entity': 'X', 'role': 'IDENTITY', 'sha256': 'B'}}), 'one slot: one per batch')

    def test_the_human_decides_directly_with_one_window_and_the_record_is_the_same(self):
        s = dm.Store(self.proj); s.create('NOTES', 'NOTE', 'Notes'); v1 = s.add_version('NOTES', b'first\n', 'v1', 'HUMAN')['version_id']; st = self.studio()
        c, e = st.post('/human/decide', {'kind': 'DOCUMENT_APPOINT', 'arguments': {'document': 'NOTES', 'version_id': v1}}); self.assertEqual(c, 409); self.assertIn('NOT_CONFIRMED_BY_HUMAN', e['error'])
        self.assertFalse((self.proj / 'reviews/decision-requests').exists() and any((self.proj / 'reviews/decision-requests').iterdir()), 'Cancel leaves no request behind'); self.assertIsNone(s.current('NOTES'))
        c, out = st.nav('/human/decide', {'kind': 'DOCUMENT_APPOINT', 'arguments': {'document': 'NOTES', 'version_id': v1}}); self.assertEqual(c, 200, out); self.assertEqual(out['state'], 'CONFIRMED')
        cur = s.current('NOTES'); self.assertEqual((cur['version_id'], cur['by'], cur['decision_request']), (v1, 'HUMAN_DECISION', out['request']['id'])); self.assertEqual((out['request']['requested_by'], out['outcome']['via']), ('HUMAN', {'direct': True}))
        self.assertIn('Appoint this document version as CURRENT', st.asked()); self.assertFalse([x for x in st.http.get('/api/decisions')[1] if x['state'] == 'OPEN'], 'nothing waits in the Inbox')
        for bad in ({'kind': 'PAGE_SELECT', 'arguments': {'page': 'PAGE_001', 'version_id': 'x'}}, {'kind': 'WORK_ORDER_ACCEPT', 'arguments': {'id': 'x'}}, {'kind': 'PAGE_NUMBERING', 'arguments': {'proposal': 'x', 'more': 'y'}}):
            c, e = st.nav('/human/decide', bad); self.assertEqual(c, 409); self.assertIn('DIRECT_DECISION_NOT_AVAILABLE', e['error'])

    def test_a_direct_decision_is_the_humans_own_and_a_failure_in_a_batch_is_never_called_nothing(self):
        s = dm.Store(self.proj); s.create('NOTES', 'NOTE', 'Notes'); v1 = s.add_version('NOTES', b'first\n', 'v1', 'HUMAN')['version_id']; st = self.studio()
        asked = self.ask(st, 'DOCUMENT_APPOINT', document='NOTES', version_id=v1)
        c, out = st.nav('/human/decide', {'kind': 'DOCUMENT_APPOINT', 'arguments': {'document': 'NOTES', 'version_id': v1}}); self.assertEqual(c, 200, out)
        self.assertNotEqual(out['request']['id'], asked['id'], 'never filed on the request of an agent'); self.assertEqual(out['request']['requested_by'], 'HUMAN')
        self.assertEqual(next(x for x in st.http.get('/api/decisions')[1] if x['request']['id'] == asked['id'])['state'], 'STALE', "the agent's request is now out of date")
        w1, w2 = self.order('PAGE_001'), self.order('PAGE_002'); a, b = self.ask(st, 'WORK_ORDER_AUTHORIZE', id=w1), self.ask(st, 'WORK_ORDER_AUTHORIZE', id=w2)
        c, one = st.nav('/human/decision', {**self.item(a), 'answer': 'DECLINE', 'via': {'batch': 'DB-0001-AAAAAAAA'}}); self.assertEqual(c, 200, one); self.assertNotIn('via', one['outcome'], 'the browser cannot say how it was decided')
        st.kill(); self.sts.remove(st); w = ws.Workspace(self.proj); D = decisions.Decisions(w, approvals.Approvals(w)); real = D._carry_out
        def boom(*x): raise OSError('disk unplugged (SIMULATED)')
        D._carry_out = boom; out = D.batch({'answer': 'CONFIRM', 'items': [self.item(b)]}, 'the window text'); D._carry_out = real
        self.assertEqual(out['results'][0]['outcome'], 'UNKNOWN', 'it may have taken effect: never reported as nothing decided')

    def test_the_human_arranges_the_book_directly(self):
        st = self.studio(); c, p = st.nav('/human/numbering-proposal', {'numbers': 'PAGE_001=2,PAGE_002=1', 'reason': 'The second page reads better first.'}); self.assertEqual(c, 200, p)
        self.assertEqual(agent(self.proj, 'pages.numbering')['epochs'], [], 'a proposal moves nothing')
        c, out = st.nav('/human/decide', {'kind': 'PAGE_NUMBERING', 'arguments': {'proposal': p['proposal']}}); self.assertEqual(c, 200, out)
        n = agent(self.proj, 'pages.numbering'); self.assertEqual(len(n['epochs']), 1); self.assertEqual({c['page']: c['to'] for c in n['epochs'][0]['changes']}, {'PAGE_001': 2, 'PAGE_002': 1})
        self.assertEqual(n['epochs'][0]['decided']['decision_request'], out['request']['id'])

    def test_validated_work_order_result_queues_inbox_review_automatically(self):
        """Issue #81: validating a work order result automatically queues one pending WORK_ORDER_ACCEPT request in the Inbox."""
        st = self.studio()
        wid = self.order('PAGE_001')
        auth = self.ask(st, 'WORK_ORDER_AUTHORIZE', id=wid)
        c, _ = st.nav('/human/decision', {**self.item(auth), 'answer': 'CONFIRM'}); self.assertEqual(c, 200)
        agent(self.proj, 'workorder.start', id=wid)
        n = self.proj / 'cache' / 'agent-results' / wid / 'NOTES.md'; n.parent.mkdir(parents=True, exist_ok=True)
        n.write_text('# Notes\n\nSYNTHETIC.\n', encoding='utf-8')
        agent(self.proj, 'workorder.submit', id=wid, result=str(n))
        val = agent(self.proj, 'workorder.validate', id=wid)
        self.assertEqual(val['state'], 'VALIDATED')
        self.assertIn('decision_request', val, 'validate returns the auto-queued Inbox request')
        rid = val['decision_request']['id']
        self.assertEqual(val['decision_request']['link'], '#decision=' + rid)
        # Work order stays VALIDATED — queuing never accepts
        self.assertEqual(agent(self.proj, 'workorder.show', id=wid)['state'], 'VALIDATED')
        inbox = [x for x in st.http.get('/api/decisions')[1] if x['request']['kind'] == 'WORK_ORDER_ACCEPT' and x['request']['facts']['id'] == wid]
        self.assertEqual(len(inbox), 1, 'exactly one pending result review in Inbox')
        self.assertEqual((inbox[0]['request']['id'], inbox[0]['state']), (rid, 'OPEN'))
        # Re-requesting reuses the same pending review (no duplicate)
        again = self.ask(st, 'WORK_ORDER_ACCEPT', id=wid)
        self.assertEqual(again['id'], rid)
        # Individual confirmation is still enforced (batch confirm refuses WORK_ORDER_ACCEPT)
        c, err = st.nav('/human/decisions', {'answer': 'CONFIRM', 'items': [self.item(again)]})
        self.assertEqual(c, 409); self.assertIn('BATCH_ITEM_ON_ITS_OWN', err['error'])
        # Confirming in Inbox accepts the work order
        c, done = st.nav('/human/decision', {**self.item(again), 'answer': 'CONFIRM'}); self.assertEqual(c, 200, done)
        self.assertEqual(agent(self.proj, 'workorder.show', id=wid)['state'], 'ACCEPTED')

    def test_withdraw_superseded_inbox_request_and_retire_work_order(self):
        """Issue #82: requester withdraws own unanswered Inbox request with optional replacement link; cannot withdraw HUMAN or answered requests."""
        st = self.studio()
        w1, w2 = self.order('PAGE_001'), self.order('PAGE_002')
        r1 = self.ask(st, 'WORK_ORDER_AUTHORIZE', id=w1)
        r2 = self.ask(st, 'WORK_ORDER_AUTHORIZE', id=w2)
        wd = agent(self.proj, 'decision.retract', id=r1['id'], reason='Replaced by revised brief', superseded_by=r2['id'])
        self.assertEqual(wd['state'], 'WITHDRAWN')
        self.assertEqual(wd['outcome']['superseded_by'], r2['id'])
        self.assertEqual(wd['outcome']['reason'], 'Replaced by revised brief')
        self.assertFalse(decisions.confirmed(self.proj, r1['id'], 'WORK_ORDER_AUTHORIZE', {'id': w1}), 'withdrawal is never confirmation')
        self.assertEqual(self.state(w1), 'PREPARED', 'withdrawing request does not reject or authorize the work order')
        # Cannot confirm or withdraw a withdrawn request
        c, err = st.nav('/human/decision', {**self.item(r1), 'answer': 'CONFIRM'})
        self.assertEqual(c, 409); self.assertIn('DECISION_IS_WITHDRAWN', err['error'])
        self.assertIn('DECISION_ALREADY_ANSWERED', agent(self.proj, 'decision.retract', ok=False, id=r1['id']))
        # Agent cannot withdraw a HUMAN-filed request
        s = dm.Store(self.proj); s.create('NOTES82', 'NOTE', 'Notes 82'); v1 = s.add_version('NOTES82', b'hi\n', 'v1', 'HUMAN')['version_id']
        c, hreq = st.nav('/human/document-appoint-request', {'id': 'NOTES82', 'version_id': v1}); self.assertEqual(c, 200, hreq)
        self.assertIn('WITHDRAW_ONLY_OWN_REQUEST', agent(self.proj, 'decision.retract', ok=False, id=hreq['id']))
        # HUMAN can retire awaiting work order as superseded with replacement link, keeping history
        o1 = agent(self.proj, 'workorder.show', id=w1)['order']
        c, ret = st.nav('/human/work-order', {'id': w1, 'order_sha256': o1['order_sha256'], 'operation': 'REJECT', 'reason': 'Superseded by replacement', 'superseded_by': w2})
        self.assertEqual(c, 200, ret)
        self.assertEqual(ret['event']['state'], 'REJECTED')
        self.assertEqual(ret['event']['superseded_by'], w2)

    def test_request_changes_from_result_review_preserves_result_and_links_predecessor(self):
        """Issue #83: HUMAN requests changes directly from WORK_ORDER_ACCEPT review with preserve/change feedback; agent drafts notes without deciding; replacement links predecessor."""
        st = self.studio()
        wid = self.order('PAGE_001')
        auth = self.ask(st, 'WORK_ORDER_AUTHORIZE', id=wid)
        c, _ = st.nav('/human/decision', {**self.item(auth), 'answer': 'CONFIRM'}); self.assertEqual(c, 200)
        agent(self.proj, 'workorder.start', id=wid)
        n = self.proj / 'cache' / 'agent-results' / wid / 'NOTES.md'; n.parent.mkdir(parents=True, exist_ok=True)
        n.write_text('# Notes\n\nSYNTHETIC_RESULT.\n', encoding='utf-8')
        agent(self.proj, 'workorder.submit', id=wid, result=str(n))
        val = agent(self.proj, 'workorder.validate', id=wid)
        rid = val['decision_request']['id']
        # Agent drafts revision notes without deciding
        draft = agent(self.proj, 'workorder.draft_revision_notes', id=wid, preserve='Keep panel 1 framing', change='Tighten panel 2 notes')
        self.assertEqual(draft['preserve'], 'Keep panel 1 framing')
        self.assertEqual(agent(self.proj, 'workorder.show', id=wid)['state'], 'VALIDATED', 'drafting notes never decides')
        self.assertEqual(agent(self.proj, 'workorder.show', id=wid)['revision_draft']['change'], 'Tighten panel 2 notes')
        # HUMAN confirms REQUEST_CHANGES in Inbox with explicit preserve/change feedback
        req = agent(self.proj, 'decision.show', id=rid)['request']
        c, res = st.nav('/human/decision', {'id': rid, 'request_sha256': req['request_sha256'], 'answer': 'REQUEST_CHANGES', 'looked': True, 'preserve': 'Keep panel 1 framing', 'change': 'Clarify panel 2 pacing'})
        self.assertEqual(c, 200, res)
        self.assertEqual(res['state'], 'CHANGES_REQUESTED')
        self.assertIn('Request changes on work order ' + wid, st.asked())
        self.assertIn('does not approve the result or authorize a follow-up work order', st.asked())
        self.assertFalse(decisions.confirmed(self.proj, rid, 'WORK_ORDER_ACCEPT', {'id': wid}), 'requesting changes is never acceptance')
        wo_after = agent(self.proj, 'workorder.show', id=wid)
        self.assertEqual(wo_after['state'], 'CHANGES_REQUESTED')
        self.assertEqual(wo_after['events'][-1]['preserve'], 'Keep panel 1 framing')
        self.assertEqual(wo_after['events'][-1]['change'], 'Clarify panel 2 pacing')
        # Submitted result stays intact in history for follow-up reuse
        self.assertEqual((self.proj / 'work-orders' / wid / 'result' / 'NOTES.md').read_text(encoding='utf-8'), '# Notes\n\nSYNTHETIC_RESULT.\n')
        # decision.news surfaces CHANGES_REQUESTED to the assistant
        news = agent(self.proj, 'decision.news')['answers']
        self.assertTrue(any(x['id'] == rid and x['answer'] == 'CHANGES_REQUESTED' for x in news))
        # Replacement work order links back to predecessor and starts PREPARED (not authorized)
        rep = agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page='PAGE_001', note='Follow-up revision', predecessor=wid)
        self.assertEqual(rep['order']['predecessor'], wid)
        self.assertEqual(rep['state'], 'PREPARED')

    def test_revision_scope_and_followup_work_order_preparation(self):
        """Issue #84: HUMAN selects PANEL_REPAIR / PAGE_REWORK / KEEP_DRAFT scope on REQUEST_CHANGES and prepares a linked follow-up order (PREPARED, never auto-authorized)."""
        st = self.studio()
        wid = self.order('PAGE_001')
        auth = self.ask(st, 'WORK_ORDER_AUTHORIZE', id=wid)
        c, _ = st.nav('/human/decision', {**self.item(auth), 'answer': 'CONFIRM'}); self.assertEqual(c, 200)
        agent(self.proj, 'workorder.start', id=wid)
        n = self.proj / 'cache' / 'agent-results' / wid / 'NOTES.md'; n.parent.mkdir(parents=True, exist_ok=True)
        n.write_text('# Notes\n\nFIRST_USABLE_PREVIEW.\n', encoding='utf-8')
        agent(self.proj, 'workorder.submit', id=wid, result=str(n))
        val = agent(self.proj, 'workorder.validate', id=wid)
        rid = val['decision_request']['id']
        req = agent(self.proj, 'decision.show', id=rid)['request']
        # Invalid scope (PANEL_REPAIR without panels) is refused
        c, err = st.nav('/human/decision', {'id': rid, 'request_sha256': req['request_sha256'], 'answer': 'REQUEST_CHANGES', 'looked': True, 'revision_scope': {'kind': 'PANEL_REPAIR', 'panels': []}})
        self.assertEqual(c, 409)
        self.assertIn('REVISION_SCOPE_INVALID', str(err))
        # Valid PANEL_REPAIR scope is recorded on CHANGES_REQUESTED event and outcome
        c, res = st.nav('/human/decision', {'id': rid, 'request_sha256': req['request_sha256'], 'answer': 'REQUEST_CHANGES', 'looked': True, 'preserve': 'Keep P2 lighting', 'change': 'Fix P1 expression', 'revision_scope': {'kind': 'PANEL_REPAIR', 'panels': ['P1']}})
        self.assertEqual(c, 200, res)
        self.assertEqual(res['outcome']['revision_scope'], {'kind': 'PANEL_REPAIR', 'panels': ['P1']})
        self.assertIn('Revision scope: PANEL_REPAIR (P1)', st.asked())
        wo_after = agent(self.proj, 'workorder.show', id=wid)
        self.assertEqual(wo_after['events'][-1]['revision_scope'], {'kind': 'PANEL_REPAIR', 'panels': ['P1']})
        # One-click PREPARE_FOLLOWUP creates a linked PREPARED order (never auto-authorized)
        c, fu = st.nav('/human/work-order', {'operation': 'PREPARE_FOLLOWUP', 'id': wid})
        self.assertEqual(c, 200, fu)
        self.assertEqual(fu['state'], 'PREPARED')
        self.assertEqual(fu['order']['predecessor'], wid)
        self.assertEqual(fu['order']['operation'], 'PANEL_REPAIR')
        self.assertIn('P1', fu['order']['note'])


if __name__ == '__main__': unittest.main()
