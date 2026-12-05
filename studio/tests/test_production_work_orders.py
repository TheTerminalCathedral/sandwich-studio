"""WP06 (P1): production work orders (docs/PRODUCTION-WORK-ORDERS.md). Synthetic data only. Codex repairs, reworks or
normalizes a page's artwork under a work order the HUMAN authorized; the HUMAN accepts the result; the agent's
replacement with that work order records the artwork successor with the HUMAN's acceptance; the try is archived."""
import hashlib, json, shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli, PID, picture
from sandwich_studio import work_orders as wo, workspace as ws
from sandwich_lettering import dialogue_extensions as dx

P = 'PAGE_001'
def H(b): return hashlib.sha256(b).hexdigest().upper()


class ProductionWorkOrders(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='production ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj); agent(self.proj, 'lettering.show', page=P)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def O(self): return wo.Orders(ws.Workspace(self.proj))

    def human(self, wid, *ops):
        """SIMULATED HUMAN: the Studio's own work-order answers, as after its buttons."""
        for op in ops:
            o = self.O().order(wid); k = {'AUTHORIZE': {'confirmation': wo.AUTHORIZE_PHRASE}, 'ACCEPT': {'confirmation': wo.ACCEPT_PHRASE}}.get(op, {})
            self.O().human({'operation': op, 'id': wid, 'order_sha256': o['order_sha256'], **k})

    def run_order(self, operation, files, note='panel 2: the hand has six fingers; repair the hand only'):
        wid = agent(self.proj, 'workorder.prepare', operation=operation, page=P, note=note)['order']['id']; self.human(wid, 'REVIEW', 'AUTHORIZE')
        agent(self.proj, 'workorder.start', id=wid); out = self.proj / 'cache/agent-results' / wid; out.mkdir(parents=True, exist_ok=True)
        for name, data in files.items(): (out / name).write_bytes(data)
        agent(self.proj, 'workorder.submit', id=wid, result=out); agent(self.proj, 'workorder.validate', id=wid); return wid

    def test_a_repair_needs_a_note_and_its_result_is_checked(self):
        self.assertIn('WORK_ORDER_NOTE_REQUIRED', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_REPAIR', page=P))
        bad_size = self.run_order('PANEL_REPAIR', {'fixed.png': picture(size=(500, 700)), 'REPAIR.md': b'Panel 2: hand repaired.\n'})
        self.assertEqual(self.O().state(bad_size), 'REJECTED'); self.assertIn('RESULT_SIZE_DIFFERS', json.dumps(self.O().events(bad_size)[-1]))
        no_record = self.run_order('PAGE_REWORK', {'fixed.png': picture()}, note='brighter sky')
        self.assertEqual(self.O().state(no_record), 'REJECTED'); self.assertIn('REWORK_MD', json.dumps(self.O().events(no_record)[-1]))
        ok = self.run_order('ARTWORK_NORMALIZATION', {'norm.png': picture(color=(120, 120, 120)), 'NORMALIZATION.md': b'Levels evened.\n'}, note=None)
        self.assertEqual(self.O().state(ok), 'VALIDATED', 'a normalization needs no note')

    def test_an_accepted_repair_is_put_on_the_page_by_the_agent_with_the_successor_and_archived(self):
        old = ws.Workspace(self.proj).current_source(P); fixed = picture(color=(90, 160, 200))
        wid = self.run_order('PANEL_REPAIR', {'fixed.png': fixed, 'REPAIR.md': b'Panel 2: the hand now has five fingers. Nothing else changed.\n'})
        self.assertEqual(self.O().state(wid), 'VALIDATED')
        self.human(wid, 'ACCEPT'); eff = self.O().events(wid)[-1]['effect']; c = eff['artwork_candidate']['path']
        self.assertEqual(eff['source_artwork_sha256'], old['sha256'], 'the repair names its source')
        p = agent(self.proj, 'artwork.preview_replacement', page=P, candidate=c); args = dict(page=P, candidate=c, state_hash=p['head'], revision=p['revision'], preview_digest=p['preview_digest'])
        other = self.run_order('PANEL_REPAIR', {'x.png': picture(color=(1, 2, 3)), 'REPAIR.md': b'x\n'})
        self.assertIn('WORK_ORDER_DOES_NOT_AUTHORIZE_IT', agent(self.proj, 'artwork.replace', ok=False, work_order=other, **args), 'a work order the HUMAN did not accept authorizes nothing')
        self.human(other, 'ACCEPT'); self.assertIn('WORK_ORDER_DOES_NOT_AUTHORIZE_IT', agent(self.proj, 'artwork.replace', ok=False, work_order=other, **args), 'nor one whose accepted image is another')
        r = agent(self.proj, 'artwork.replace', work_order=wid, **args); rec = json.loads((self.proj / r['artwork_successor']['path']).read_bytes())
        acc = json.loads((self.proj / rec['human_acceptance']['path']).read_bytes())
        self.assertEqual((acc['state'], acc['actor'], rec['parent_source_sha256'], rec['acceptance_document']['work_order']), ('ACCEPTED', 'HUMAN', old['sha256'], wid), 'the HUMAN acceptance of the work order is the acceptance')
        ex = next(json.loads((self.proj / e['path']).read_bytes()) for e in rec['evidence'] if 'ARTWORK_ACCEPTANCE' in e['path']); self.assertEqual(ex['actor'], 'AGENT')
        st = ws.Workspace(self.proj); s = st._snapshot(st.page_dir(P), ws.read_json(st.page_dir(P) / 'draft/head.json')['hash']); dx.successor(dict(s, art_rebind_authority=r['artwork_successor']), self.proj)
        run = agent(self.proj, 'run.create', page=P, label='hand repair')['run_id']; agent(self.proj, 'run.add_attempt', page=P, run=run, work_order=wid)
        roles = {f['file']: f['role'] for f in agent(self.proj, 'run.show', page=P, run=run)['attempts'][0]['files']}
        self.assertEqual((roles['result/fixed.png'], roles['result/REPAIR.md']), ('ART', 'RECEIPT'))
        h = ws.read_json(st.page_dir(P) / 'draft/head.json'); agent(self.proj, 'lettering.undo', page=P, state_hash=h['hash'], revision=h['revision'])
        p = agent(self.proj, 'artwork.preview_replacement', page=P, candidate=c)
        self.assertIn('WORK_ORDER_ALREADY_USED', agent(self.proj, 'artwork.replace', ok=False, work_order=wid, page=P, candidate=c, state_hash=p['head'], revision=p['revision'], preview_digest=p['preview_digest']), 'one work order, one use')

    def test_a_journal_that_did_not_go_through_the_human_authorizes_nothing(self):
        fixed = picture(color=(30, 200, 60)); wid = self.run_order('PANEL_REPAIR', {'fixed.png': fixed, 'REPAIR.md': b'Panel 1 repaired.\n'})
        self.human(wid, 'REJECT'); O = self.O(); evs = O.events(wid); prev = evs[-1]
        from sandwich_studio import authoring
        a = authoring.store_image(authoring.open_project(self.proj), fixed, 'PNG', 'art', 'forged.png')
        from sandwich_studio import server
        if server.LEASE is not None: server.LEASE.close(); server.LEASE = None
        e = {'n': len(evs) + 1, 'state': 'ACCEPTED', 'actor': 'HUMAN', 'at': prev['at'], 'previous': prev['hash'], 'channel': 'HUMAN_LOCAL_BROWSER_SESSION', 'effect': {'artwork_candidate': a}}; e['hash'] = wo.digest(e)
        (O.rec(wid) / 'events' / f"{e['n']:04d}.json").write_text(json.dumps(e), encoding='utf-8')  # written by hand after a HUMAN rejection
        self.assertEqual(self.O().state(wid), 'ACCEPTED', 'the chain itself holds')
        p = agent(self.proj, 'artwork.preview_replacement', page=P, candidate=a['path'])
        self.assertIn('WORK_ORDER_DOES_NOT_AUTHORIZE_IT', agent(self.proj, 'artwork.replace', ok=False, work_order=wid, page=P, candidate=a['path'], state_hash=p['head'], revision=p['revision'], preview_digest=p['preview_digest']), 'a rejected order accepted by hand is no HUMAN acceptance')
        w2 = self.run_order('PANEL_REPAIR', {'fixed.png': fixed, 'REPAIR.md': b'Panel 1 repaired.\n'}); self.human(w2, 'ACCEPT')
        f = self.O().rec(w2) / 'WORK_ORDER.json'; o = json.loads(f.read_text(encoding='utf-8')); o['note'] = 'repair every panel'; o.pop('order_sha256'); o['order_sha256'] = wo.digest(o); f.write_text(json.dumps(o, indent=1), encoding='utf-8')
        c2 = self.O().events(w2)[-1]['effect']['artwork_candidate']['path']; p = agent(self.proj, 'artwork.preview_replacement', page=P, candidate=c2)
        self.assertIn('is not the work order the HUMAN', agent(self.proj, 'artwork.replace', ok=False, work_order=w2, page=P, candidate=c2, state_hash=p['head'], revision=p['revision'], preview_digest=p['preview_digest']), 'an order rewritten after the HUMAN saw it is not the one the HUMAN accepted')


if __name__ == '__main__': unittest.main()
