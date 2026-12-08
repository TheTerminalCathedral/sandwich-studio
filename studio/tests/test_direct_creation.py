"""WP04 and WP05: the HUMAN creates directly in the Studio, without an assistant. The story is written and edited
here (each save a new proposal, appointed only by a HUMAN decision); characters, places and props are added; documents
are written; pictures are added to the library as candidates. Nothing here decides anything. Synthetic data only; the
browser and the window on the desktop are SIMULATED."""
import http.client, json, shutil, tempfile, unittest
from pathlib import Path
from support import PRODUCT
from test_studio import Studio
from test_story_projects import cli, art
from sandwich_studio import story as story_mod, documents as dm

JS = (PRODUCT / 'sandwich_studio' / 'web' / 'studio.js').read_text(encoding='utf-8')
STORY = {'project_title': 'The Paper Moon', 'premise': 'A girl fixes the moon with tape.', 'synopsis': 'Nell climbs to the roof.',
         'characters': [{'id': 'NELL', 'name': 'Nell', 'role': 'lead'}, {'id': 'CAT', 'name': 'Biscuit'}],
         'scenes': [{'id': 'SC01', 'order': 1, 'title': 'The roof', 'text': 'Night. The moon has a tear.', 'dialogue': [{'id': 'SC01_D01', 'speaker': 'NELL', 'text': 'It is torn again.'}, {'id': 'SC01_D02', 'speaker': 'CAT', 'text': 'Mrrp.'}]}]}


class Direct(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='direct creation ')); self.proj = self.tmp / 'Synthetic Moon'
        cli('init', '--id', 'SYNTHETIC_MOON', '--name', 'Synthetic Moon', '--project', self.proj); self.st = Studio(self.proj).start()

    def tearDown(self):
        self.st.kill(); shutil.rmtree(self.tmp, ignore_errors=True)

    def upload(self, path, data):
        st = self.st; c = http.client.HTTPConnection('127.0.0.1', st.port, timeout=120)
        c.request('POST', path, body=data, headers={'Host': f'127.0.0.1:{st.port}', 'X-Session': st.token, 'Origin': f'http://127.0.0.1:{st.port}', 'Sec-Fetch-Site': 'same-origin', 'Content-Type': 'application/octet-stream', 'Content-Length': str(len(data))})
        r = c.getresponse(); out = json.loads(r.read()); c.close(); return r.status, out

    def test_the_human_writes_and_edits_the_story_and_appoints_it_with_one_decision(self):
        st = self.st; c, p = st.nav('/human/story-draft', {'base_version': None, 'story': STORY}); self.assertEqual(c, 200, p)
        s = st.http.get('/api/story')[1]['versioned']; self.assertIsNone(s['current'], 'writing the story appoints nothing'); prop = next(x for x in s['proposals'] if x['proposal_id'] == p['proposal_id'])
        self.assertEqual((prop['meta']['imported_by'], prop['manifest']['draft_id'], prop['manifest']['handoff_version']), ('HUMAN', 'STUDIO_STORY', 1)); self.assertEqual(st.asked(), '', 'no window to write')
        self.assertEqual(st.http.get(f"/api/story/file?source={p['proposal_id']}&path=scenes/SC01.md")[1].decode().strip(), 'Night. The moon has a tear.')
        c, x = st.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': p['proposal_id'], 'base_version': None, 'acknowledge_consequences': True, 'confirmation': story_mod.CONFIRM_PHRASE}); self.assertEqual(c, 200, x)
        cur = st.http.get('/api/story')[1]['versioned']['current']; self.assertEqual(cur['manifest']['project_title'], 'The Paper Moon')
        c, e = st.nav('/human/story-draft', {'base_version': None, 'story': STORY}); self.assertEqual(c, 409); self.assertIn('STALE_STORY_APPOINTMENT_RELOAD', e['error'])
        edit = json.loads(json.dumps(STORY)); edit['scenes'][0]['dialogue'][0]['text'] = 'Torn. Again.'; edit['scenes'].append({'id': 'SC02', 'order': 2, 'title': 'Tape', 'dialogue': [{'id': 'SC02_D01', 'speaker': 'NELL', 'text': 'Hold still.'}]})
        c, p2 = st.nav('/human/story-draft', {'base_version': cur['version_id'], 'story': edit}); self.assertEqual(c, 200, p2); self.assertEqual(p2['handoff_version'], 2)
        d = next(x for x in st.http.get('/api/story')[1]['versioned']['proposals'] if x['proposal_id'] == p2['proposal_id'])['diff']
        self.assertEqual(d['scenes_added'], ['SC02']); self.assertIn('SC01_D01', d['dialogue_changed'], 'the same line keeps its id, so pages keep it')
        bad = json.loads(json.dumps(STORY)); bad['scenes'][0]['dialogue'][0]['speaker'] = 'NOBODY'
        c, e = st.nav('/human/story-draft', {'base_version': cur['version_id'], 'story': bad}); self.assertEqual(c, 409); self.assertIn('HANDOFF_DIALOGUE_UNKNOWN_SPEAKER', e['error'])
        self.assertFalse(any((self.proj / 'cache' / 'story-drafts').iterdir()), 'no draft folder is left behind')

    def test_the_human_adds_characters_places_documents_and_pictures_and_nothing_is_decided(self):
        st = self.st
        for path, body in (('/human/character-new', {'id': 'NELL', 'name': 'Nell', 'role': 'lead', 'description': 'Small, determined.'}), ('/human/library-new', {'id': 'ROOF', 'kind': 'LOCATION', 'name': 'The roof'})):
            c, r = st.nav(path, body); self.assertEqual(c, 200, (path, r))
        c, e = st.nav('/human/character-new', {'id': 'NELL', 'name': 'Again'}); self.assertEqual(c, 409); self.assertIn('CHARACTER_EXISTS', e['error'])
        c, e = st.nav('/human/library-new', {'id': 'X1', 'kind': 'PUBLISHER', 'name': 'x'}); self.assertEqual(c, 409); self.assertIn('LIBRARY_KIND_INVALID', e['error'])
        m = {x['id']: x for x in st.http.get('/api/masters')[1]['masters']}; self.assertEqual((m['NELL']['name'], m['ROOF']['kind']), ('Nell', 'LOCATION'))
        img = self.tmp / 'nell.png'; art(img, 400, 600); c, r = self.upload('/human/reference-upload?entity=NELL&role=IDENTITY&label=front&name=nell.png', img.read_bytes()); self.assertEqual(c, 200, r)
        self.assertEqual((r['asset']['role'], r['asset']['status']), ('IDENTITY', 'CANDIDATE'), 'a picture the HUMAN adds is a candidate until they rule on it')
        self.assertEqual([a['sha256'] for a in next(x for x in st.http.get('/api/masters')[1]['masters'] if x['id'] == 'NELL')['assets']], [r['asset']['sha256']])
        for q, code in (('entity=NOBODY&role=IDENTITY&name=a.png', 'CHARACTER_NOT_FOUND'), ('entity=NELL&role=IDENTITY&name=a.gif', 'IMAGE_TYPE_NOT_ALLOWED'), ('entity=NELL&role=bad%20role&name=a.png', 'MASTER_ROLE_INVALID')):
            c, e = self.upload('/human/reference-upload?' + q, img.read_bytes()); self.assertEqual(c, 409, q); self.assertIn(code, e['error'])
        self.assertFalse(any((self.proj / 'cache' / 'uploads').iterdir()), 'no upload is left behind')
        c, d = st.nav('/human/document-new', {'id': 'WORLD_RULES', 'type': 'CANON', 'title': 'How the moon works', 'category': 'WORLD', 'text': '# Rules\n\nTape holds for one night.\n', 'label': 'v1'}); self.assertEqual(c, 200, d)
        s = dm.Store(self.proj).show('WORLD_RULES'); self.assertEqual(([v['label'] for v in s['versions']], s['versions'][0]['author'], s['current']), (['v1'], 'HUMAN', None), 'written, not appointed')
        c, d = st.nav('/human/document-new', {'id': 'SCRIBBLES', 'type': 'NOTE', 'title': 'Scribbles'}); self.assertEqual(c, 200, d); self.assertEqual(dm.Store(self.proj).show('SCRIBBLES')['versions'], [])
        self.assertEqual(st.asked(), '', 'creating asks no decision'); self.assertFalse((self.proj / 'reviews' / 'decision-requests').exists() and any((self.proj / 'reviews' / 'decision-requests').iterdir()))
        for path in ('/human/character-new', '/human/document-new', '/human/story-draft'):
            c, e = st.nav(path, {'actor': 'AGENT', 'id': 'ZED', 'name': 'Zed', 'type': 'NOTE', 'title': 'z', 'story': STORY, 'base_version': None}); self.assertEqual(c, 409, path); self.assertIn('HUMAN_BROWSER_CHANNEL_REQUIRED', e['error'])

    def test_an_edit_of_an_imported_story_keeps_what_was_not_touched_and_a_saved_version_can_be_continued(self):
        from test_story_projects import EXAMPLE
        self.st.kill(); cli('story', 'import', '--package', EXAMPLE, '--project', self.proj); self.st = st = Studio(self.proj).start(); p = st.http.get('/api/story')[1]['versioned']['proposals'][0]
        c, x = st.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': p['proposal_id'], 'base_version': None, 'acknowledge_consequences': True, 'confirmation': story_mod.CONFIRM_PHRASE}); self.assertEqual(c, 200, x)
        cur = st.http.get('/api/story')[1]['versioned']['current']; m = cur['manifest']; vid = cur['version_id']
        text = lambda src, rel: st.http.get(f'/api/story/file?source={src}&path={rel}')[1].decode('utf-8')
        scenes = [{'id': s['id'], 'order': s['order'], 'title': s['title'], 'text': text(vid, s['content']).replace('\n', '\r\n') + '  ' if s.get('content') else '', 'dialogue': s.get('dialogue', [])} for s in m['scenes']]
        scenes[0]['title'] = scenes[0]['title'] + ' (new title)'
        edit = {'project_title': m['project_title'], 'premise': m.get('premise'), 'synopsis': text(vid, m['synopsis']) if m.get('synopsis') else '', 'notes': m.get('notes'), 'page_plan': m.get('page_plan'), 'characters': m['characters'], 'scenes': scenes}
        c, d = st.nav('/human/story-draft', {'base_version': vid, 'story': edit}); self.assertEqual(c, 200, d)
        new = next(x for x in st.http.get('/api/story')[1]['versioned']['proposals'] if x['proposal_id'] == d['proposal_id'])
        self.assertEqual((new['manifest']['draft_id'], new['manifest']['handoff_version']), (m['draft_id'], m['handoff_version'] + 1)); self.assertEqual(new['manifest'].get('visual_notes'), m.get('visual_notes'))
        self.assertEqual(new['diff']['scene_text'], {}, 'scenes whose words did not change are not shown as changed'); self.assertEqual(new['diff']['files_changed'], {}, 'nor is the synopsis')
        self.assertEqual(new['manifest']['page_plan'], m['page_plan'])
        again = json.loads(json.dumps(edit)); again['scenes'][1]['title'] = 'Second edit'
        c, d2 = st.nav('/human/story-draft', {'base_version': vid, 'from': d['proposal_id'], 'story': again}); self.assertEqual(c, 200, d2); self.assertEqual(d2['handoff_version'], m['handoff_version'] + 2, 'continuing a saved version takes the next version after it')

    def test_the_views_offer_direct_creation(self):
        for x in ("'Write the story'", "'Edit the story'", "'Save as a new version'", "'+ Add a character'", "'+ Add a scene'", "'+ Add a line'", "'New document'", "'Make current'", "'New character'", "'Add a picture…'", "'Creative experiment…'", "'Appoint it as the story'"): self.assertIn(x, JS)
        self.assertNotIn("placeholder: 'type: APPOINT THIS STORY SOURCE'", JS, 'no typed phrase: the window on the desktop confirms')


if __name__ == '__main__': unittest.main()
