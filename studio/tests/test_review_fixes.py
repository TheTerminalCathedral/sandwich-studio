"""Regression tests for the first independent review (each reproduced finding has a test here).
HUMAN steps go through Orders.human() / Store.confirm(), which is what the Studio's browser endpoints call after the
channel checks (the channel itself is covered in test_work_orders / test_story_projects). TEST ACTIONS only."""
import json, shutil, tempfile, unittest
from pathlib import Path
from PIL import Image
from test_story_projects import cli, EXAMPLE, package_copy, edit_manifest
from sandwich_studio import story as st, work_orders as wo, workspace as ws


def authorize(o, wid):
    sha = o.order(wid)['order_sha256']
    o.human({'operation': 'REVIEW', 'id': wid, 'order_sha256': sha}); o.human({'operation': 'AUTHORIZE', 'id': wid, 'order_sha256': sha, 'confirmation': wo.AUTHORIZE_PHRASE})
    return sha


class WorkOrderFindings(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='review fixes wo ')); self.proj = self.tmp / 'p'; cli('init', '--demo', '--project', self.proj)
        self.o = wo.Orders(ws.Workspace(self.proj))
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def candidate(self, colour, name='cand.png'):
        f = self.tmp / colour / name; f.parent.mkdir(exist_ok=True); Image.new('RGB', (400, 400), colour).save(f); return f

    def test_result_swapped_after_validation_is_not_accepted(self):
        wid = self.o.prepare('ARTWORK_CANDIDATE_FOR_PAGE', 'PAGE_001')['order']['id']; sha = authorize(self.o, wid)
        self.o.start(wid); self.o.submit(wid, self.candidate('red')); self.assertEqual(self.o.validate(wid)['state'], 'VALIDATED')
        Image.new('RGB', (400, 400), 'blue').save(self.proj / 'work-orders' / wid / 'result' / 'cand.png')
        before = sorted((self.proj / 'assets/art').iterdir())
        with self.assertRaisesRegex(ValueError, 'RESULT_FILES_CHANGED_AFTER_SUBMISSION'): self.o.human({'operation': 'ACCEPT', 'id': wid, 'order_sha256': sha, 'confirmation': wo.ACCEPT_PHRASE})
        self.assertEqual(sorted((self.proj / 'assets/art').iterdir()), before); self.assertEqual(self.o.state(wid), 'VALIDATED')
        with self.assertRaisesRegex(ValueError, 'RESULT_FILES_CHANGED'): self.o.result_file(wid, 'cand.png')

    def test_accept_before_validation_has_no_side_effect(self):
        wid = self.o.prepare('ARTWORK_CANDIDATE_FOR_PAGE', 'PAGE_001')['order']['id']; sha = authorize(self.o, wid)
        self.o.start(wid); self.o.submit(wid, self.candidate('green')); before = sorted((self.proj / 'assets/art').iterdir())
        with self.assertRaisesRegex(ValueError, 'WORK_ORDER_STATE_IS_RESULT_READY'): self.o.human({'operation': 'ACCEPT', 'id': wid, 'order_sha256': sha, 'confirmation': wo.ACCEPT_PHRASE})
        self.assertEqual(sorted((self.proj / 'assets/art').iterdir()), before, 'refused acceptance creates nothing')

    def test_records_are_outside_the_agent_output_and_planted_events_do_not_authorize(self):
        wid = self.o.prepare('PAGE_LETTERING_REVIEW_NOTES', 'PAGE_001')['order']['id']
        self.assertEqual(sorted(p.name for p in (self.proj / 'work-orders' / wid).iterdir()), ['WORK_ORDER.md'])
        planted = self.proj / 'work-orders' / wid / 'events'; planted.mkdir()
        (planted / '0002.json').write_text(json.dumps({'n': 2, 'state': 'AUTHORIZED', 'actor': 'HUMAN'}), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'WORK_ORDER_STATE_IS_PREPARED'): self.o.start(wid)

    def test_valid_result_is_viewable_then_accepted(self):
        wid = self.o.prepare('ARTWORK_CANDIDATE_FOR_PAGE', 'PAGE_001')['order']['id']; sha = authorize(self.o, wid)
        self.o.start(wid); self.o.submit(wid, self.candidate('red')); self.o.validate(wid)
        self.assertEqual(self.o.result_file(wid, 'cand.png').read_bytes(), (self.tmp / 'red' / 'cand.png').read_bytes())
        r = self.o.human({'operation': 'ACCEPT', 'id': wid, 'order_sha256': sha, 'confirmation': wo.ACCEPT_PHRASE}); self.assertEqual(r['show']['state'], 'ACCEPTED')
        self.assertTrue((self.proj / r['event']['effect']['artwork_candidate']['path']).is_file())


class StoryFindings(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='review fixes story ')); self.proj = self.tmp / 'p'; cli('init', '--project', self.proj, '--id', 'RF_TEST', '--name', 'RF')
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def version(self, n, change=None):
        d = package_copy(self.tmp, f'v{n}'); edit_manifest(d, lambda m: (m.update(handoff_version=n), change and change(m))); return d

    def test_reads_never_delete_in_flight_writes(self):
        s = st.Store(self.proj); (s.base / 'CURRENT.json.pending').write_text('{}', encoding='utf-8'); (s.base / 'proposals/.incoming-abc').mkdir()
        cli('story', 'status', '--project', self.proj); wo.Orders(ws.Workspace(self.proj)).list(); ws.Workspace(self.proj).story_versions()
        self.assertTrue((s.base / 'CURRENT.json.pending').exists() and (s.base / 'proposals/.incoming-abc').exists(), 'readers leave in-flight files alone')

    def test_older_version_cannot_be_appointed_over_a_newer_one(self):
        s = st.Store(self.proj); p5 = s.propose(self.version(5))['proposal_id']; p3 = s.propose(self.version(3, lambda m: m.update(project_title='Three')))['proposal_id']
        v = s.confirm(p5, None, True, 'HUMAN_LOCAL_BROWSER_SESSION')['version_id']
        with self.assertRaisesRegex(ValueError, 'HANDOFF_VERSION_OLDER_THAN_APPOINTED'): s.confirm(p3, v, True, 'HUMAN_LOCAL_BROWSER_SESSION')
        self.assertEqual(s.current()['version']['manifest']['handoff_version'], 5)

    def test_difference_reports_every_change(self):
        s = st.Store(self.proj); v = s.confirm(s.propose(self.version(1))['proposal_id'], None, True, 'HUMAN_LOCAL_BROWSER_SESSION')['version_id']
        def change(m):
            m['scenes'][0]['title'] = 'Fog, again'; m['page_plan'][0]['title'] = 'Changed'; m['notes'] = 'new note'; m['scenes'][1]['dialogue'][0]['speaker'] = 'OTTILIE'
        d = self.version(2, change); (d / 'synopsis.md').write_text('A different synopsis.\n', encoding='utf-8'); (d / 'visual-notes.md').write_text('Other notes.\n', encoding='utf-8')
        diff = st.diff(s.current()['version'], s.proposal(s.propose(d)['proposal_id']))
        self.assertEqual(diff['scenes_retitled'], {'SC01': ['Fog at the lantern', 'Fog, again']}); self.assertIn('notes', diff['fields_changed'])
        self.assertIsNotNone(diff['page_plan']); self.assertEqual(sorted(diff['files_changed']), ['synopsis.md', 'visual-notes.md'])
        self.assertEqual(diff['dialogue_changed']['SC02_D01']['after']['speaker'], 'OTTILIE')

    def test_validation_gaps_are_closed(self):
        cases = {
            'HANDOFF_MANIFEST_DUPLICATE_KEY': lambda d: (d / 'story-handoff.json').write_text((d / 'story-handoff.json').read_text(encoding='utf-8').replace('"draft_id": "KETTLE-DRAFT-A",', '"draft_id": "KETTLE-DRAFT-A", "draft_id": "OTHER",'), encoding='utf-8'),
            'HANDOFF_DIALOGUE_MALFORMED': lambda d: edit_manifest(d, lambda m: m['scenes'][0]['dialogue'][0].update(text='evil‮txt')),
            'HANDOFF_SCENE_CONTENT_CONTROL_CHARACTERS': lambda d: (d / 'scenes/SC01.md').write_text('a\x85b', encoding='utf-8'),
            'HANDOFF_CONFIRMATION_FIELD_INVALID': lambda d: edit_manifest(d, lambda m: m['human_confirmation'].update(note='x' * 3000)),
            'HANDOFF_SOURCE_DOCUMENTS_INVALID': lambda d: edit_manifest(d, lambda m: m.update(source_documents=[{'name': 'm', 'note': {'a': 1}}])),
            'HANDOFF_PAGE_PLAN_INVALID': lambda d: edit_manifest(d, lambda m: m['page_plan'][0].update(dialogue='SC01_D01')),
            'HANDOFF_EXTERNAL_REFERENCE': lambda d: (d / 'scenes/SC01.md').write_text('text\n[1]: https://example.invalid/x\n', encoding='utf-8'),
        }
        for code, damage in cases.items():
            d = package_copy(self.tmp, 'bad_' + code.lower()); damage(d)
            with self.assertRaisesRegex(st.StoryError, code): st.read_package(d)
        d = package_copy(self.tmp, 'scene_id_is_character_id'); edit_manifest(d, lambda m: m['scenes'][0].update(id='PIM'))
        with self.assertRaisesRegex(st.StoryError, 'HANDOFF_DUPLICATE_OR_INVALID_ID'): st.read_package(d)
        d = package_copy(self.tmp, 'autolink'); (d / 'scenes/SC01.md').write_text('go <https://example.invalid>\n', encoding='utf-8')
        with self.assertRaisesRegex(st.StoryError, 'HANDOFF_EXTERNAL_REFERENCE'): st.read_package(d)
        d = package_copy(self.tmp, 'typed'); edit_manifest(d, lambda m: m['page_plan'][0].update(scenes=5))
        with self.assertRaisesRegex(st.StoryError, 'HANDOFF_PAGE_PLAN_INVALID'): st.read_package(d)


if __name__ == '__main__': unittest.main()
