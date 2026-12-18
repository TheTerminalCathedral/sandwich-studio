"""Issue #78: Edit dialogue on an existing comic page via DIALOGUE_REVISION/v1.
Tests preservation of unaffected balloons, DIALOGUE_BINDING.json, INITIAL_STATE.json,
HUMAN direct preview/apply, agent proposal + Inbox confirmation, and fail-closed checks."""
import copy, hashlib, json, shutil, tempfile, unittest
from pathlib import Path
from support import PRODUCT
from test_studio import Studio
from test_story_projects import cli
from test_agent_parity import agent
from sandwich_studio import dialogue_revisions as dr, workspace as ws
from sandwich_lettering import dialogue_extensions as de


class DialogueRevisions(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='dlgrev '))
        self.proj = self.tmp / 'comic'
        cli('init', '--demo', '--project', self.proj)
        agent(self.proj, 'lettering.show', page='PAGE_001')
        self.st = None

    def tearDown(self):
        if self.st: self.st.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_preview_and_apply_preserve_unaffected_balloons_and_source_files(self):
        w = ws.Workspace(self.proj)
        pdir = w.page_dir('PAGE_001')
        binding_before = (pdir / 'DIALOGUE_BINDING.json').read_bytes()
        init_before = (pdir / 'INITIAL_STATE.json').read_bytes()
        h0 = w.page('PAGE_001')['lettering']['head']
        s0 = w._snapshot(pdir, h0['hash'])
        self.assertGreaterEqual(len(s0['balloons']), 2)
        b0 = copy.deepcopy(s0['balloons'][0])
        b1 = copy.deepcopy(s0['balloons'][1])
        # Preview: replace b0 text and add a new caption in P1; leave b1 untouched
        ops = [
            {'op': 'replace', 'entry_id': b0['id'], 'text': 'Revised line one!'},
            {'op': 'add', 'entry': {'entry_id': 'D_CAP_NEW', 'panel': 1, 'reading_order': 99, 'speaker': '', 'text': 'Meanwhile at the pier.'}},
        ]
        prev = dr.preview(w, 'PAGE_001', ops)
        self.assertTrue(prev['valid'], prev)
        self.assertEqual(len(prev['diff']['replaced']), 1)
        self.assertEqual(len(prev['diff']['added']), 1)
        self.assertEqual(prev['diff']['removed'], [])
        self.assertGreaterEqual(prev['diff']['unchanged_count'], 1)
        self.assertIn('<svg', prev['svg'])
        # Preview wrote nothing to draft
        self.assertEqual(w.page('PAGE_001')['lettering']['head']['hash'], h0['hash'])

        # Apply: commits new draft revision, preserves unaffected balloon b1 verbatim
        res = dr.apply(w, 'PAGE_001', ops, actor='HUMAN', note='Tighten opening line')
        self.assertEqual(res['new_revision'], h0['revision'] + 1)
        self.assertEqual((pdir / 'DIALOGUE_BINDING.json').read_bytes(), binding_before, 'DIALOGUE_BINDING.json must not be rewritten')
        self.assertEqual((pdir / 'INITIAL_STATE.json').read_bytes(), init_before, 'INITIAL_STATE.json must be preserved')
        s1 = w._snapshot(pdir, res['new_head'])
        self.assertIn('panel_dialogue_revision', s1)
        by_id = {b['id']: b for b in s1['balloons']}
        self.assertEqual(by_id[b0['id']]['text'], 'Revised line one!')
        self.assertEqual(by_id[b0['id']]['origin_micropt'], b0['origin_micropt'], 'replaced balloon keeps its position')
        self.assertEqual(by_id[b0['id']]['width_micropt'], b0['width_micropt'], 'replaced balloon keeps its width')
        self.assertEqual(by_id[b1['id']], b1, 'unaffected balloon must be preserved verbatim')
        self.assertIn('D_CAP_NEW', by_id)
        self.assertEqual(by_id['D_CAP_NEW']['expressive']['balloon_style'], 'CAPTION')

        # Second revision: preview + remove the added caption (verifies preview works on a page that already has panel_dialogue_revision, and expressive_overrides property keys are preserved)
        self.assertIn('font_family', s1.get('expressive_overrides', {}))
        self.assertIn('font_size_micropt', s1.get('expressive_overrides', {}))
        prev2 = dr.preview(w, 'PAGE_001', [{'op': 'remove', 'entry_id': 'D_CAP_NEW'}])
        self.assertTrue(prev2['valid'], prev2)
        self.assertEqual(len(prev2['diff']['removed']), 1)
        res2 = dr.apply(w, 'PAGE_001', [{'op': 'remove', 'entry_id': 'D_CAP_NEW'}], actor='HUMAN')
        s2 = w._snapshot(pdir, res2['new_head'])
        self.assertNotIn('D_CAP_NEW', {b['id'] for b in s2['balloons']})
        self.assertEqual(res2['new_revision'], h0['revision'] + 2)

        # Negative control: tampering with the DIALOGUE_REVISION/v1 record fails closed
        rec_path = self.proj / s2['panel_dialogue_revision']['path']
        rec_path.write_text(rec_path.read_text(encoding='utf-8') + ' ', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'DIALOGUE_REVISION'):
            de.expected(s2, self.proj, pdir, json.loads(binding_before)['entries'])

    def test_agent_proposes_and_human_confirms_in_inbox(self):
        self.st = Studio(self.proj).start()
        w = ws.Workspace(self.proj)
        pdir = w.page_dir('PAGE_001')
        h0 = w.page('PAGE_001')['lettering']['head']
        b0 = w._snapshot(pdir, h0['hash'])['balloons'][0]
        ops = [{'op': 'replace', 'entry_id': b0['id'], 'text': 'Agent-proposed dialogue fix.'}]
        prop = agent(self.proj, 'page.propose_dialogue_revision', page='PAGE_001', ops_json=json.dumps(ops), note='Fix typo')
        self.assertTrue(prop['valid'])
        # Draft has NOT changed yet
        self.assertEqual(w.page('PAGE_001')['lettering']['head']['hash'], h0['hash'])
        # Agent files Inbox decision request
        r = agent(self.proj, 'decision.request', kind='DIALOGUE_REVISION', page='PAGE_001', proposal_id=prop['proposal_id'], note='Apply revised line')
        req = agent(self.proj, 'decision.show', id=r['id'])['request']
        c, ans = self.st.nav('/human/decision', {'id': req['id'], 'request_sha256': req['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 200, ans)
        self.assertEqual(ans['state'], 'CONFIRMED')
        # Draft advanced by 1 and has the revised text
        w2 = ws.Workspace(self.proj)
        h1 = w2.page('PAGE_001')['lettering']['head']
        self.assertEqual(h1['revision'], h0['revision'] + 1)
        s1 = w2._snapshot(pdir, h1['hash'])
        self.assertEqual(next(b for b in s1['balloons'] if b['id'] == b0['id'])['text'], 'Agent-proposed dialogue fix.')


if __name__ == '__main__':
    unittest.main()
