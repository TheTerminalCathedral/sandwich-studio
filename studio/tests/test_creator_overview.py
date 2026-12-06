"""WP02/WP07/WP08 (P1): creator tools (docs/CREATOR-TOOLS.md). Synthetic data only. The story at a glance with the
working draft of each page; working ideas; what an appointment would change; the sources of truth; checkpoints and
the history of a page; the reader in book order."""
import json, shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli
from test_documents import appoint
from test_page_preparation import MAP, PACK
from sandwich_studio import decisions, approvals, workspace as ws

P = 'PAGE_001'


class CreatorOverview(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='overview ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj); agent(self.proj, 'lettering.show', page=P)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def doc(self, did, kind, data, label, do_appoint=True):
        if did not in [d['id'] for d in agent(self.proj, 'document.list')]: agent(self.proj, 'document.create', document=did, type=kind, title=did.title())
        f = self.tmp / f'{did}-{label}.md'; f.write_bytes(data); v = agent(self.proj, 'document.add_version', document=did, file=f, label=label)['version_id']
        if do_appoint: appoint(self.proj, did, v)
        return v

    def test_the_story_at_a_glance_ideas_and_the_sources_of_truth(self):
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP, 'v1')
        d = agent(self.proj, 'story.dashboard'); book = {b['book_page']: b for b in d['book']}
        self.assertEqual((book[1]['page'], book[1]['draft_revision'], book[1]['continue']['page']), (P, 0, P)); self.assertEqual((book[3]['page'], book[3]['stage']), (None, 'PLANNED'))
        agent(self.proj, 'ideas.add', text='The fog horn could sing at the end.'); agent(self.proj, 'ideas.add', text='Pim keeps a second kettle.')
        i = agent(self.proj, 'ideas.show'); self.assertEqual((i['versions'], len(i['entries'])), (2, 2)); self.assertIn('second kettle', i['entries'][-1])
        self.assertIn('IDEA_INVALID', agent(self.proj, 'ideas.add', ok=False, text='two\nlines'))
        self.assertEqual(agent(self.proj, 'story.dashboard')['ideas'][-1], i['entries'][-1])
        idx = agent(self.proj, 'project.index'); self.assertIn('PAGE_MAP_MAIN', json.dumps(idx['documents']['PAGE_MAP'])); self.assertIn('WORKING_IDEAS', json.dumps(idx['documents']['NOTE']))
        self.assertEqual(idx['pages'], len(ws.Workspace(self.proj).page_ids()))

    def test_what_an_appointment_would_change(self):
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP, 'v1'); self.doc('DIRECTION_SC1', 'PAGE_DIRECTION', PACK, 'v1')
        o = agent(self.proj, 'workorder.prepare', operation='COMPOSITION_PROPOSAL', book_page=3)['order']
        v2 = self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP.replace(b'| 3 | SC2 | 5 | NEXT |', b'| 3 | SC2 | 6 | NEXT |'), 'v2', do_appoint=False)
        imp = agent(self.proj, 'document.impact', document='PAGE_MAP_MAIN', version_id=v2)
        self.assertEqual(imp['book_pages_changed'], [3]); self.assertEqual([x['id'] for x in imp['open_work_orders_that_would_go_stale']], [o['id']])
        v3 = self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP.replace(b'| 1 | SC1 | 3 | DONE |', b'| 1 | SC1 | 4 | DONE |'), 'v3', do_appoint=False)
        imp = agent(self.proj, 'document.impact', document='PAGE_MAP_MAIN', version_id=v3); self.assertEqual(imp['book_pages_changed'], [1])
        self.assertEqual([x['id'] for x in imp['open_work_orders_that_would_go_stale']], [o['id']], 'a new page map version makes every open book page order stale')
        p2 = self.doc('DIRECTION_SC1', 'PAGE_DIRECTION', PACK.replace(b'The kettle on the stove.', b'The kettle boils over.'), 'v2', do_appoint=False)
        self.assertEqual(agent(self.proj, 'document.impact', document='DIRECTION_SC1', version_id=p2)['book_pages_changed'], [2])

    def test_checkpoints_the_page_history_and_the_reader(self):
        c1 = agent(self.proj, 'page.checkpoint', page=P, label='before the tails'); self.assertEqual((c1['n'], c1['previous'], c1['selected']['status']), (1, None, 'NO_DECISIONS'))
        h = agent(self.proj, 'lettering.show', page=P)['head']; agent(self.proj, 'lettering.move', page=P, state_hash=h['hash'], revision=h['revision'], balloon=agent(self.proj, 'lettering.show', page=P)['balloons'][0]['id'], x_pt=12, y_pt=12)
        c2 = agent(self.proj, 'page.checkpoint', page=P, label='after'); self.assertEqual((c2['n'], c2['draft']['revision']), (2, h['revision'] + 1)); self.assertIsNotNone(c2['previous'])
        t = agent(self.proj, 'page.timeline', page=P); kinds = [i['kind'] for i in t['items']]; self.assertIn('CHECKPOINT', kinds); self.assertIn('DRAFT_REVISION', kinds)
        (self.proj / 'reviews/checkpoints' / P / '0001.json').write_text('{}', encoding='utf-8'); self.assertIn('CHECKPOINTS_DAMAGED', agent(self.proj, 'page.checkpoint', ok=False, page=P, label='x'))
        t = agent(self.proj, 'page.timeline', page=P); self.assertIn('PROBLEM', [i['kind'] for i in t['items']]); self.assertIn('DRAFT_REVISION', [i['kind'] for i in t['items']], 'one damaged record hides nothing else')
        r = agent(self.proj, 'book.reader'); pages = [p['page'] for p in r['pages']]; self.assertEqual(pages[0], P); self.assertTrue(all('image' in p and p['shows'] for p in r['pages']))
        rq = agent(self.proj, 'pages.renumber', numbers=f'{P}=40', reason='to the end')['decision']; w = ws.Workspace(self.proj); D = decisions.Decisions(w, approvals.Approvals(w)); q = D.show(rq)['request']
        D.answer({'id': rq, 'request_sha256': q['request_sha256'], 'answer': 'CONFIRM', 'looked': True})  # SIMULATED HUMAN
        self.assertEqual(agent(self.proj, 'book.reader')['pages'][-1]['page'], P, 'the reader follows the book numbering')


if __name__ == '__main__': unittest.main()
