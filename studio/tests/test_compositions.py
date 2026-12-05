"""WP06 (P1): composition proposals and working-art acceptance (docs/PAGE-PREPARATION.md). Synthetic data only. Codex
proposes a page layout under a COMPOSITION_PROPOSAL work order; the HUMAN's acceptance approves it; the image work order
for the page draws to it; page.add work_order= makes the page from the working art the HUMAN accepted, with the
composition's panels, and records both."""
import json, shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli, picture
import test_page_preparation as tp
from test_page_preparation import MAP, PACK
from sandwich_studio import work_orders as wo, workspace as ws
from sandwich_studio.story import Store
from test_story_projects import EXAMPLE

BOXES = [[0, 0, 250, 110], [0, 110, 120, 120], [120, 110, 130, 120], [0, 230, 250, 60], [0, 290, 250, 60]]


class Compositions(unittest.TestCase):
    P = tp.PagePreparation; setUp, tearDown, O, doc, human = P.setUp, P.tearDown, P.O, P.doc, P.human

    def run_order(self, wid, files):
        self.human(wid, 'REVIEW', 'AUTHORIZE'); agent(self.proj, 'workorder.start', id=wid)
        out = self.proj / 'cache/agent-results' / wid; out.mkdir(parents=True, exist_ok=True)
        for name, data in files.items(): (out / name).write_bytes(data)
        agent(self.proj, 'workorder.submit', id=wid, result=out); agent(self.proj, 'workorder.validate', id=wid); return self.O().state(wid)

    def story(self):
        """SIMULATED HUMAN: a synthetic story confirmed as the Studio's browser endpoint does; one of its dialogue ids."""
        s = Store(self.proj); pid = s.propose(EXAMPLE)['proposal_id']; s.confirm(pid, None, True, 'HUMAN_LOCAL_BROWSER_SESSION')
        return s.current()['version']['manifest']['scenes'][0]['dialogue'][0]['id']

    def comp(self, boxes): return json.dumps({'panels': [{'id': f'P{k}', 'box': b, 'note': 'x'} for k, b in enumerate(boxes, 1)]}).encode()

    def test_composition_composes_the_page_and_the_working_art_makes_it(self):
        dlg = self.story(); self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP); self.doc('DIRECTION_SC1', 'PAGE_DIRECTION', PACK)
        sketch = picture(size=(250, 350), color=(220, 220, 220))
        early = agent(self.proj, 'workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=3)['order']['id']; self.human(early, 'REVIEW', 'AUTHORIZE')
        self.assertIsNone(self.O().order(early)['source']['composition'])

        c1 = agent(self.proj, 'workorder.prepare', operation='COMPOSITION_PROPOSAL', book_page=3)['order']
        self.assertEqual(c1['scope']['panels'], 5); self.assertTrue((self.proj / 'work-orders' / c1['id'] / 'PAGE_DIRECTION.md').is_file())
        self.assertEqual(self.run_order(c1['id'], {'sketch.png': sketch, 'COMPOSITION.json': self.comp(BOXES[:4])}), 'REJECTED')
        self.assertIn('COMPOSITION_PANEL_COUNT_DIFFERS', json.dumps(self.O().events(c1['id'])[-1]), 'as many panels as the page map row')
        c2 = agent(self.proj, 'workorder.prepare', operation='COMPOSITION_PROPOSAL', book_page=3)['order']['id']
        self.assertEqual(self.run_order(c2, {'sketch.png': sketch, 'COMPOSITION.json': self.comp(BOXES[:4] + [[0, 290, 251, 60]])}), 'REJECTED')
        self.assertIn('COMPOSITION_PANEL_OUTSIDE_SKETCH', json.dumps(self.O().events(c2)[-1]))
        c3 = agent(self.proj, 'workorder.prepare', operation='COMPOSITION_PROPOSAL', book_page=3)['order']['id']
        self.assertEqual(self.run_order(c3, {'sketch.png': sketch, 'COMPOSITION.json': self.comp(BOXES)}), 'VALIDATED')
        self.assertIsNone(agent(self.proj, 'page.prepare_next')['composition'], 'validated is not approved')
        self.human(c3, 'ACCEPT'); comp = self.O().events(c3)[-1]['effect']['composition']
        self.assertEqual(([p['box'] for p in comp['panels']], comp['size']), (BOXES, [250, 350]))
        self.assertEqual((self.proj / comp['sketch']['path']).read_bytes(), sketch); self.assertTrue(comp['sketch']['path'].startswith('assets/compositions/'))
        self.assertEqual(wo.sha(self.proj / comp['file']['path']), comp['file']['sha256'], 'the boxes are kept outside the agent\'s output')
        p = agent(self.proj, 'page.prepare_next'); self.assertEqual(p['composition']['work_order'], c3)
        self.assertIn('STALE_WORK_ORDER_SOURCE', agent(self.proj, 'workorder.start', ok=False, id=early), 'an image order prepared before the approval does not draw to it')

        o = agent(self.proj, 'workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=3)['order']; wid = o['id']
        self.assertEqual(o['source']['composition'], c3); roles = ' | '.join(i['role'] for i in o['inputs'])
        self.assertIn('the composition the HUMAN approved for page 3', roles); self.assertIn('5 panel boxes', roles)
        art = picture(size=(500, 700), color=(40, 90, 160))
        self.assertEqual(self.run_order(wid, {'page3.png': art, 'GENERATION.md': b'Drawn to the approved composition.\n'}), 'VALIDATED')

        self.assertIn('WORK_ORDER_NOT_ACCEPTED_BY_HUMAN', agent(self.proj, 'page.add', ok=False, page='PAGE_003', title='Fog', work_order=wid, dialogue=dlg), 'validated is not accepted')
        self.human(wid, 'ACCEPT'); self.assertIn(f'work_order={wid}', self.O().events(wid)[-1]['effect']['note'])
        self.assertIn('WORK_ORDER_OPERATION_NOT_ALLOWED', agent(self.proj, 'page.add', ok=False, page='PAGE_003', title='Fog', work_order=c3, dialogue=dlg))
        self.assertIn('WORK_ORDER_IS_FOR_ANOTHER_PAGE', agent(self.proj, 'page.add', ok=False, page='PAGE_004', title='Fog', work_order=wid, dialogue=dlg))
        self.assertIn('GIVE_EITHER_ART_OR_ART_ASSET_OR_WORK_ORDER', agent(self.proj, 'page.add', ok=False, page='PAGE_003', title='Fog', work_order=wid, art_asset='assets/art/x.png', dialogue=dlg))
        agent(self.proj, 'page.add', page='PAGE_003', title='Fog', work_order=wid, dialogue=dlg)
        reg = ws.read_json(self.proj / 'pages/PAGE_003/INITIAL_STATE.json')['registration']
        self.assertEqual(reg['source']['sha256'], self.O().events(wid)[-1]['effect']['artwork_candidate']['sha256'])
        self.assertEqual({k: v['source_bounds'] for k, v in reg['panels'].items()}, {f'P{k}': [x * 2, y * 2, w * 2, h * 2] for k, (x, y, w, h) in enumerate(BOXES, 1)}, 'the composition, scaled to the artwork')
        pv = reg['provenance']; self.assertEqual((pv['work_order'], pv['composition'], pv['panels_from'], pv['book_page']), (wid, c3, 'APPROVED_COMPOSITION', 3))
        self.assertEqual(wo.sha(self.proj / pv['accepted_event']['path']), pv['accepted_event']['sha256'])
        self.assertIn('PAGE_EXISTS', agent(self.proj, 'page.add', ok=False, page='PAGE_003', title='Fog', work_order=wid, dialogue=dlg), 'used once')
        p = agent(self.proj, 'page.prepare_next', book_page=3); self.assertIsNone(p['composition'], 'an approval of an earlier preparation is no approval of this one')
        self.assertIn(f'COMPOSITION_APPROVED_FOR_EARLIER_PREPARATION: {c3}', ' '.join(p['composition_notes']), 'and it is said, not dropped silently')

    def test_the_working_art_without_a_composition_and_with_given_panels(self):
        dlg = self.story(); self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP); self.doc('DIRECTION_SC1', 'PAGE_DIRECTION', PACK)
        wid = agent(self.proj, 'workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=3)['order']['id']
        self.run_order(wid, {'page3.png': picture(size=(500, 700), color=(10, 90, 60)), 'GENERATION.md': b'x\n'}); self.human(wid, 'ACCEPT')
        cand = self.proj / self.O().events(wid)[-1]['effect']['artwork_candidate']['path']; keep = cand.read_bytes(); cand.write_bytes(picture(size=(500, 700), color=(1, 2, 3)))
        self.assertIn('ART_ASSET_NAME_NOT_CONTENT_ADDRESSED', agent(self.proj, 'page.add', ok=False, page='PAGE_003', title='Fog', work_order=wid, dialogue=dlg), 'a changed working art is refused')
        cand.write_bytes(keep)
        agent(self.proj, 'page.add', page='PAGE_003', title='Fog', work_order=wid, dialogue=dlg, panels='0,0,500,300;0,300,500,400')
        reg = ws.read_json(self.proj / 'pages/PAGE_003/INITIAL_STATE.json')['registration']
        self.assertEqual((sorted(reg['panels']), reg['provenance']['panels_from'], reg['provenance']['composition']), (['P1', 'P2'], 'GIVEN', None))


if __name__ == '__main__': unittest.main()
