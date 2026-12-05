"""WP06 (P1): region proposals for a new page (docs/PRODUCTION-WORK-ORDERS.md). Synthetic data only. Codex proposes
speaker targets and protected regions from the page artwork under a PAGE_REGION_PROPOSAL work order; the HUMAN's
acceptance approves the proposal; regions.apply puts exactly those regions into the lettering as a new draft revision
that can be undone. It replaces only placeholder targets and earlier proposals; findings against them are advice."""
import json, shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli, picture
from test_story_projects import EXAMPLE
from sandwich_studio import work_orders as wo, workspace as ws
from sandwich_studio.story import Store

P = 'PAGE_009'


class RegionProposals(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='regions ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj)
        s = Store(self.proj); pid = s.propose(EXAMPLE)['proposal_id']; s.confirm(pid, None, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # SIMULATED HUMAN
        dlg = s.current()['version']['manifest']['scenes'][0]['dialogue'][0]['id']; agent(self.proj, 'character.from_story')
        art = self.tmp / 'art.png'; art.write_bytes(picture(size=(1000, 1400))); agent(self.proj, 'page.add', page=P, title='Nine', art_file=art, dialogue=dlg, panels='0,0,1000,700;0,700,1000,700')

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def O(self): return wo.Orders(ws.Workspace(self.proj))

    def human(self, wid, *ops):
        """SIMULATED HUMAN: the Studio's own work-order answers, as after its buttons."""
        for op in ops:
            o = self.O().order(wid); k = {'AUTHORIZE': {'confirmation': wo.AUTHORIZE_PHRASE}, 'ACCEPT': {'confirmation': wo.ACCEPT_PHRASE}}.get(op, {})
            self.O().human({'operation': op, 'id': wid, 'order_sha256': o['order_sha256'], **k})

    def submit(self, wid, regions):
        self.human(wid, 'REVIEW', 'AUTHORIZE'); agent(self.proj, 'workorder.start', id=wid); out = self.proj / 'cache/agent-results' / wid; out.mkdir(parents=True, exist_ok=True)
        (out / 'REGIONS.json').write_text(json.dumps({'regions': regions}), encoding='utf-8')
        agent(self.proj, 'workorder.submit', id=wid, result=out); agent(self.proj, 'workorder.validate', id=wid); return self.O().state(wid)

    def head(self): h = agent(self.proj, 'lettering.show', page=P)['head']; return {'page': P, 'state_hash': h['hash'], 'revision': h['revision']}

    def test_the_accepted_proposal_replaces_the_placeholders_and_can_be_undone(self):
        o = agent(self.proj, 'workorder.prepare', operation='PAGE_REGION_PROPOSAL', page=P)['order']; sc = o['scope']
        self.assertEqual(sc['page_panels'], {'P1': [0, 0, 1000, 700], 'P2': [0, 700, 1000, 700]}); t = sc['speaker_targets'][0]
        md = (self.proj / 'work-orders' / o['id'] / 'WORK_ORDER.md').read_text(encoding='utf-8'); self.assertIn('## Panels and speaker targets', md); self.assertIn(t['id'], md)
        px = sc['page_panels'][t['panel']]; tbox = [px[0] + 100, px[1] + 100, 200, 200]
        good = [{'id': t['id'], 'panel': t['panel'], 'kind': 'SPEAKER_TARGET', 'box': tbox}, {'id': 'HERO_FACE', 'panel': t['panel'], 'kind': 'CRITICAL_PROTECTED_FEATURE', 'box': [px[0] + 120, px[1] + 110, 120, 120], 'note': 'the face'}]
        agent(self.proj, 'lettering.show', page=P)  # the draft starts after the order was prepared: a lettering edit does not make a region proposal stale
        bad = agent(self.proj, 'workorder.prepare', operation='PAGE_REGION_PROPOSAL', page=P)['order']['id']
        self.assertEqual(self.submit(bad, [dict(good[1], box=[px[0], px[1], px[2] + 5, 10])]), 'REJECTED'); self.assertIn('REGION_OUTSIDE_PANEL', json.dumps(self.O().events(bad)[-1]))
        self.assertEqual(self.submit(o['id'], good), 'VALIDATED')
        self.assertIn('WORK_ORDER_NOT_ACCEPTED_BY_HUMAN', agent(self.proj, 'regions.apply', ok=False, **self.head(), work_order=o['id']), 'validated is not approved')
        self.human(o['id'], 'ACCEPT'); eff = self.O().events(o['id'])[-1]['effect']['regions']; self.assertEqual([x['id'] for x in eff['items']], [t['id'], 'HERO_FACE'])
        before = self.head(); agent(self.proj, 'regions.apply', **before, work_order=o['id'])
        s = ws.Workspace(self.proj); d = s.page_dir(P); st = s._snapshot(d, json.loads((d / 'draft' / 'head.json').read_text(encoding='utf-8'))['hash'])
        regs = {r['id']: r for r in st['regions']}; reg = st['registration']['panels'][t['panel']]; k = reg['dimensions_pt'][0] / reg['source_bounds'][2]
        self.assertEqual(regs[t['id']]['authority'], 'AUTO_DERIVED_PROPOSAL'); self.assertAlmostEqual(regs[t['id']]['bbox_pt'][2], 200 * k, places=3)
        self.assertAlmostEqual(regs['HERO_FACE']['bbox_pt'][0], 120 * k, places=3); self.assertEqual(regs['HERO_FACE']['kind'], 'CRITICAL_PROTECTED_FEATURE')
        self.assertEqual(self.head()['revision'], before['revision'] + 1, 'one new draft revision')
        agent(self.proj, 'lettering.undo', **self.head()); st2 = s._snapshot(d, json.loads((d / 'draft' / 'head.json').read_text(encoding='utf-8'))['hash'])
        self.assertNotIn('HERO_FACE', {r['id'] for r in st2['regions']}, 'undone')
        agent(self.proj, 'lettering.redo', **self.head()); agent(self.proj, 'regions.apply', **self.head(), work_order=o['id'])  # again: the earlier proposal is replaced, not doubled
        st3 = s._snapshot(d, json.loads((d / 'draft' / 'head.json').read_text(encoding='utf-8'))['hash']); self.assertEqual(sum(r['id'] == 'HERO_FACE' for r in st3['regions']), 1)
        newer = agent(self.proj, 'workorder.prepare', operation='PAGE_REGION_PROPOSAL', page=P)['order']['id']; self.assertEqual(self.submit(newer, good[1:]), 'VALIDATED'); self.human(newer, 'ACCEPT')
        self.assertIn('REGIONS_SUPERSEDED', agent(self.proj, 'regions.apply', ok=False, **self.head(), work_order=o['id']), 'an older proposal never reverts a newer one')
        nope = agent(self.proj, 'workorder.prepare', operation='PAGE_REGION_PROPOSAL', page=P)['order']['id']
        self.assertEqual(self.submit(nope, [{'id': 'NOBODY_TARGET', 'panel': 'P1', 'kind': 'SPEAKER_TARGET', 'box': [10, 10, 50, 50]}]), 'REJECTED'); self.assertIn('REGION_TARGET_UNKNOWN', json.dumps(self.O().events(nope)[-1]))

    def test_a_target_the_human_set_is_never_replaced(self):
        o = agent(self.proj, 'workorder.prepare', operation='PAGE_REGION_PROPOSAL', page='PAGE_001')['order']; t = o['scope']['speaker_targets'][0]; px = o['scope']['page_panels'][t['panel']]
        self.assertEqual(self.submit(o['id'], [{'id': t['id'], 'panel': t['panel'], 'kind': 'SPEAKER_TARGET', 'box': [px[0] + 10, px[1] + 10, 50, 50]}]), 'VALIDATED'); self.human(o['id'], 'ACCEPT')
        h = agent(self.proj, 'lettering.show', page='PAGE_001')['head']
        self.assertIn('REGION_TARGET_NOT_REPLACEABLE', agent(self.proj, 'regions.apply', ok=False, page='PAGE_001', state_hash=h['hash'], revision=h['revision'], work_order=o['id']))
        self.assertIn('WORK_ORDER_IS_FOR_ANOTHER_PAGE', agent(self.proj, 'regions.apply', ok=False, **self.head(), work_order=o['id']))


if __name__ == '__main__': unittest.main()
