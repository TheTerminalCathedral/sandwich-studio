"""Regression tests for issue #88: dialogue-free pages and covers."""
import io, json, sys, tempfile, unittest
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_studio import Studio
from test_story_projects import cli
from sandwich_studio import actions, authoring, connection, export, workspace


def _make_png(path, size=(954, 1476), color=(210, 220, 235)):
    Image.new('RGB', size, color).save(path, 'PNG')
    return path


class DialogueFreePagesTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.home = Path(self.td.name)
        self.root = self.home / 'demo-comic'
        cli('init', '--demo', '--project', self.root, '--id', 'WORDLESS_DEMO', '--name', 'Wordless Demo')
        self.art = _make_png(self.home / 'cover_art.png')
        self.st = Studio(self.root).start()
        self.addCleanup(self.st.kill)
        s, c = self.st.nav('/human/connect', {})
        self.assertEqual(s, 200, c)
        self.code = c['code']
        self.pid = connection.facts(self.root)['project_id']

    def tearDown(self):
        self.st.kill()
        self.td.cleanup()

    def _agent(self, op, **kwargs):
        kwargs.setdefault('instruction', 'Issue #88 dialogue-free page test')
        res = actions.call(self.root, op, kwargs, self.pid, self.code)
        self.assertTrue(res.get('ok'), (op, res))
        return res['result']

    def test_dialogue_free_cover_and_wordless_page_full_lifecycle(self):
        # 1. Create a 0-balloon cover via page.add with empty dialogue (no extra opt-in flag)
        added = self._agent(
            'page.add',
            page='COVER_001',
            title='Front Cover',
            art_file=str(self.art),
            panels='P1=0,0,954,1476',
        )
        self.assertEqual(added['page'], 'COVER_001')
        self.assertEqual(added['balloons'], 0)
        self.assertEqual(added['dialogue_placed'], [])

        # Confirm zero placeholder dialogue and not auto-approved/selected
        binding = json.loads((self.root / 'pages' / 'COVER_001' / 'DIALOGUE_BINDING.json').read_text(encoding='utf-8'))
        self.assertEqual(binding['entries'], [])
        pg = self._agent('page.show', page='COVER_001')
        self.assertIsNone(pg.get('selected'))

        # 2. Normal lettering.show -> save_preview -> prepare_review -> HUMAN PAGE_SELECT -> export
        shown = self._agent('lettering.show', page='COVER_001')
        self.assertEqual(shown['balloons'], [])
        saved = self._agent('lettering.save_preview', page='COVER_001', state_hash=shown['state_hash'], revision=shown['revision'])
        self.assertTrue(saved.get('preview'))
        rev = self._agent('page.prepare_review', page='COVER_001', state_hash=saved['state_hash'], revision=saved['revision'])
        dr = self._agent('decision.request', kind='PAGE_SELECT', page='COVER_001', version_id=rev['version_id'], note='Approve wordless cover')
        _, decs = self.st.http.get('/api/decisions')
        req_sha = next(x['request']['request_sha256'] for x in decs if x['request']['id'] == dr['id'])
        s, ans = self.st.nav('/human/decision', {'id': dr['id'], 'request_sha256': req_sha, 'answer': 'CONFIRM', 'shown': True})
        self.assertEqual(s, 200, ans)

        # Export plan includes COVER_001 cleanly
        w = workspace.Workspace(self.root)
        from sandwich_studio import approvals
        plan = export.plan(w, approvals.Approvals(w), 'SELECTED', True, ['COVER_001'])
        self.assertEqual(len(plan['ready']), 1)
        self.assertEqual(plan['ready'][0]['page'], 'COVER_001')

        # 3. Can later add dialogue via #78 DIALOGUE_REVISION on the initially wordless page
        prop = self._agent(
            'page.propose_dialogue_revision',
            page='COVER_001',
            ops_json=json.dumps([{'op': 'add', 'panel': 1, 'speaker': '', 'text': 'ISSUE ONE', 'reading_order': 1}]),
            note='Add title caption to cover',
        )
        self.assertTrue(prop['valid'])
        self.assertEqual(prop['after_count'], 1)

    def test_from_plan_with_empty_dialogue_and_human_page_new_and_validation_preserved(self):
        # 1. Create a wordless page via /human/page-new with empty dialogue=""
        art2 = _make_png(self.home / 'wordless_art.png', color=(180, 190, 200))
        cand = self._agent('artwork.import', file=str(art2))
        s, res = self.st.nav('/human/page-new', {
            'page': 'PAGE_003',
            'title': 'Silent Splash',
            'art_asset': cand['path'],
            'dialogue': '',
        })
        self.assertEqual(s, 200, res)
        self.assertEqual(res['balloons'], 0)

        # 2. Preservation controls: duplicate and unknown dialogue IDs are STILL refused
        art3 = _make_png(self.home / 'bad_art.png', color=(150, 160, 170))
        with self.assertRaisesRegex(actions.ActionError, 'PAGE_DIALOGUE_SELECTION_INVALID'):
            actions.call(self.root, 'page.add', {
                'page': 'PAGE_004', 'title': 'Dup Dialogue', 'art_file': str(art3),
                'dialogue': 'D1,D1', 'instruction': 'Negative duplicate test',
            }, self.pid, self.code)
        with self.assertRaisesRegex(actions.ActionError, 'PAGE_DIALOGUE_NOT_IN_APPOINTED_STORY'):
            actions.call(self.root, 'page.add', {
                'page': 'PAGE_005', 'title': 'Unknown Dialogue', 'art_file': str(art3),
                'dialogue': 'NO_SUCH_DIALOGUE_ID', 'instruction': 'Negative unknown id test',
            }, self.pid, self.code)


if __name__ == '__main__':
    unittest.main()
