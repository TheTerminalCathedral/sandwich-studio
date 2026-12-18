"""Issue #85: Build new-page lettering from an appointed SCENE_SCRIPT document.
Tests deterministic parsing (CONFIDENT vs NEEDS_REVIEW), refusal on unresolved lines or stale script hash,
and creating a page with source_document provenance in DIALOGUE_BINDING.json (including captions and silent panels)."""
import json, shutil, tempfile, unittest
from pathlib import Path
from test_studio import Studio
from test_story_projects import cli
from test_agent_parity import agent
from sandwich_studio import authoring, documents as dm, workspace as ws


class ScriptLettering(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='scriptlet '))
        self.proj = self.tmp / 'comic'
        cli('init', '--demo', '--project', self.proj)
        self.st = Studio(self.proj).start()

    def tearDown(self):
        self.st.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _appoint_script(self, doc_id, text):
        store = dm.Store(self.proj)
        if doc_id not in store.ids():
            store.create(doc_id, 'SCENE_SCRIPT', f'Script {doc_id}', actor='HUMAN')
        v = store.add_version(doc_id, text.encode('utf-8'), f'v{len(store.versions(doc_id)) + 1}', 'HUMAN')
        r = agent(self.proj, 'decision.request', kind='DOCUMENT_APPOINT', document=doc_id, version_id=v['version_id'])
        req = agent(self.proj, 'decision.show', id=r['id'])['request']
        c, _ = self.st.nav('/human/decision', {'id': req['id'], 'request_sha256': req['request_sha256'], 'answer': 'CONFIRM', 'looked': True})
        self.assertEqual(c, 200)
        return v

    def test_parse_flags_ambiguous_and_creates_page_from_resolved_script(self):
        # 1. Script with ambiguous/unparsed lines -> flagged NEEDS_REVIEW, never guessed
        raw_ambig = (
            'ORPHAN: Line before any panel.\n'
            'Panel 1\n'
            'MARA: The lantern is lit.\n'
            'MARA/OTTO: Who says this?\n'
            'Some unparsed prose line inside panel 1\n'
            'Panel 2\n'
            '[Silent establishing shot of the harbor]\n'
            'Panel 3\n'
            'CAPTION: Dusk settles over the pier.\n'
        )
        self._appoint_script('SC_AMBIG', raw_ambig)
        parsed = agent(self.proj, 'page.parse_script', document='SC_AMBIG')
        self.assertEqual(parsed['panels_found'], [1, 2, 3])
        self.assertEqual(parsed['confident_count'], 2)
        self.assertEqual(parsed['needs_review_count'], 3)
        self.assertFalse(parsed['ready_without_edits'])
        reasons = {r for e in parsed['entries'] for r in e['reasons']}
        self.assertEqual(reasons, {'MISSING_PANEL', 'AMBIGUOUS_SPEAKER', 'UNPARSED_LINE'})

        # Stage content-addressed artwork asset
        w = ws.Workspace(self.proj)
        art_path = agent(self.proj, 'artwork.import', file=str(self.proj / w.current_source('PAGE_001')['path']))['path']
        c, err = self.st.nav('/human/page-new', {'page': 'PAGE_005', 'title': 'Script Page', 'art_asset': art_path, 'panels': '0,0,500,300;0,310,500,300;0,620,500,300', 'script_document': 'SC_AMBIG'})
        self.assertEqual(c, 409); self.assertIn('SCRIPT_ENTRIES_NEED_REVIEW', str(err))

        # Attempting page-new with stale script_sha256 fails closed
        c, err = self.st.nav('/human/page-new', {'page': 'PAGE_005', 'title': 'Script Page', 'art_asset': art_path, 'panels': '0,0,500,300;0,310,500,300;0,620,500,300', 'script_document': 'SC_AMBIG', 'script_sha256': '0' * 64})
        self.assertEqual(c, 409); self.assertIn('SCRIPT_VERSION_CHANGED', str(err))

        # 2. Resolved entries (including caption and silent Panel 2) create PAGE_005 cleanly with provenance
        resolved = [
            {'panel': 1, 'speaker': 'Mara', 'text': 'The lantern is lit.'},
            {'panel': 3, 'speaker': '', 'text': 'Dusk settles over the pier.'},
        ]
        res = agent(
            self.proj, 'page.add', page='PAGE_005', title='Harbor Dusk',
            art_asset=art_path, panels='0,0,500,300;0,310,500,300;0,620,500,300',
            script_document='SC_AMBIG', script_entries_json=json.dumps(resolved),
            script_sha256=parsed['content_sha256'],
        )
        self.assertEqual(res['page'], 'PAGE_005')
        self.assertEqual(res['balloons'], 2)
        self.assertEqual(res['source_document']['document'], 'SC_AMBIG')
        self.assertEqual(res['source_document']['content_sha256'], parsed['content_sha256'])
        binding = json.loads((self.proj / 'pages' / 'PAGE_005' / 'DIALOGUE_BINDING.json').read_text(encoding='utf-8'))
        self.assertEqual(binding['source_document']['content_sha256'], parsed['content_sha256'])
        self.assertEqual([e['panel'] for e in binding['entries']], [1, 3])
        # Opens cleanly in lettering core
        shown = agent(self.proj, 'lettering.show', page='PAGE_005')
        self.assertEqual(len(shown['balloons']), 2)


if __name__ == '__main__':
    unittest.main()
