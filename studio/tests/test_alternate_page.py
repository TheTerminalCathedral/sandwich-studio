"""Issue #87: Rebuild a draft page without changing its book number via unnumbered alternates (<PAGE_ID>_ALT_<n>)
and explicit HUMAN PAGE_NUMBERING promotion."""
import json, shutil, tempfile, unittest
from pathlib import Path
from test_studio import Studio
from test_story_projects import cli
from test_agent_parity import agent
from sandwich_studio import documents as dm, numbering, workspace as ws


class AlternatePageRebuild(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='altpage '))
        self.proj = self.tmp / 'comic'
        cli('init', '--demo', '--project', self.proj)
        self.st = Studio(self.proj).start()

    def tearDown(self):
        self.st.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_unnumbered_alternate_side_by_side_and_atomic_slot_promotion(self):
        self.assertIsNone(numbering.suffix_number('PAGE_001_ALT_1'))
        w = ws.Workspace(self.proj)
        before_nums = numbering.numbers(w)
        self.assertEqual(before_nums.get('PAGE_001'), 1)
        self.assertEqual(before_nums.get('PAGE_002'), 2)

        # Create unnumbered alternate PAGE_001_ALT_1 with fresh artwork + script dialogue
        art_path = agent(self.proj, 'artwork.import', file=str(self.proj / w.current_source('PAGE_001')['path']))['path']
        store = dm.Store(self.proj)
        store.create('SC_ALT', 'SCENE_SCRIPT', 'Alternate Script', actor='HUMAN')
        v = store.add_version('SC_ALT', b'Panel 1\nMARA: Fresh alternate opening line.\n', 'v1', 'HUMAN')
        r_doc = agent(self.proj, 'decision.request', kind='DOCUMENT_APPOINT', document='SC_ALT', version_id=v['version_id'])
        req_doc = agent(self.proj, 'decision.show', id=r_doc['id'])['request']
        c, _ = self.st.nav('/human/decision', {'id': req_doc['id'], 'request_sha256': req_doc['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 200)

        added = agent(self.proj, 'page.add', page='PAGE_001_ALT_1', title='Alternate Page 1', art_asset=art_path, script_document='SC_ALT')
        self.assertEqual(added['page'], 'PAGE_001_ALT_1')
        w = ws.Workspace(self.proj)
        mid_nums = numbering.numbers(w)
        self.assertNotIn('PAGE_001_ALT_1', mid_nums, 'alternate starts unnumbered')
        self.assertEqual(mid_nums.get('PAGE_001'), 1)
        self.assertEqual(mid_nums.get('PAGE_002'), 2)

        # Side-by-side comparison endpoint returns current + alternate
        code, alts = self.st.http.get('/api/page/PAGE_001/alternates')
        self.assertEqual(code, 200, alts)
        self.assertEqual(alts['current']['page'], 'PAGE_001')
        self.assertEqual([a['page'] for a in alts['alternates']], ['PAGE_001_ALT_1'])

        # Agent proposes swap -> files PAGE_NUMBERING decision, does NOT move anything yet
        sw = agent(self.proj, 'pages.propose_alternate_swap', current_page='PAGE_001', alternate_page='PAGE_001_ALT_1', reason='Prefer alternate composition')
        self.assertEqual(numbering.numbers(ws.Workspace(self.proj)).get('PAGE_001'), 1)

        # HUMAN confirms PAGE_NUMBERING -> atomic swap; PAGE_002 stays at 2; PAGE_001 kept in unnumbered history
        req_sw = agent(self.proj, 'decision.show', id=sw['decision'])['request']
        c, res = self.st.nav('/human/decision', {'id': req_sw['id'], 'request_sha256': req_sw['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 200, res)
        after_nums = numbering.numbers(ws.Workspace(self.proj))
        self.assertEqual(after_nums.get('PAGE_001_ALT_1'), 1)
        self.assertNotIn('PAGE_001', after_nums, 'superseded draft moved to unnumbered history')
        self.assertEqual(after_nums.get('PAGE_002'), 2, 'later book numbers must not shift')
        self.assertTrue((self.proj / 'pages' / 'PAGE_001' / 'DIALOGUE_BINDING.json').is_file(), 'superseded draft files preserved')

        # Subsequent pages.insert carries forward retired unnumbered PAGE_001 and never resurrects it
        ins = agent(self.proj, 'pages.insert', at=2, reason='Insert bridge page')
        req_ins = agent(self.proj, 'decision.show', id=ins['decision'])['request']
        c, res_ins = self.st.nav('/human/decision', {'id': req_ins['id'], 'request_sha256': req_ins['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 200, res_ins)
        final_nums = numbering.numbers(ws.Workspace(self.proj))
        self.assertNotIn('PAGE_001', final_nums, 'retired draft must never be resurrected by later insert')
        self.assertEqual(final_nums.get('PAGE_001_ALT_1'), 1)
        self.assertEqual(final_nums.get('PAGE_002'), 3)


if __name__ == '__main__':
    unittest.main()
