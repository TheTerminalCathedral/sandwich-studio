"""The next candidate: export of the comic and of single images, and the issues triaged with it (#7, #48, #61, #62, #63).
Synthetic comics only; the browser and the window on the desktop are SIMULATED. Exports are written beside the throw-away
comic, in "Sandwich exports", and the comic itself must not change."""
import hashlib, io, json, re, shutil, tempfile, unittest, zipfile
from pathlib import Path
from PIL import Image
from support import PRODUCT
from test_studio import Studio
from test_agent_parity import agent, cli
from sandwich_studio import creation, decisions, approvals, workspace as ws, upgrade, authoring
from sandwich_lettering import finding_review as fr

JS = (PRODUCT / 'sandwich_studio' / 'web' / 'studio.js').read_text(encoding='utf-8')


def tree(root):  # the comic as it is: every file and its bytes (not the cache)
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(root).rglob('*')) if p.is_file() and p.relative_to(root).parts[0] != 'cache'}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='export triage ')); self.proj = self.tmp / 'Synthetic Export Comic'; cli('init', '--demo', '--project', self.proj); self.sts = []

    def tearDown(self):
        for s in self.sts: s.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def studio(self): s = Studio(self.proj).start(); self.sts.append(s); return s

    def preview(self, page):
        h = agent(self.proj, 'lettering.show', page=page)['head']; agent(self.proj, 'lettering.save_preview', page=page, state_hash=h['hash'], revision=h['revision'])
        h = agent(self.proj, 'lettering.show', page=page)['head']; return agent(self.proj, 'page.prepare_review', page=page, state_hash=h['hash'], revision=h['revision'])


class Export(Base):
    def test_the_comic_is_exported_in_book_order_from_the_rendered_pages_and_the_comic_does_not_change(self):
        self.preview('PAGE_001'); st = self.studio(); before = tree(self.proj)
        p = st.http.get('/api/export/plan?version=CURRENT&lettering=1')[1]; rows = {r['page']: r for r in p['pages']}
        self.assertEqual((p['ready'], p['missing']), (1, 1)); self.assertIn('COMPOSITE_400DPI.png', rows['PAGE_001']['file'])
        self.assertIn('No lettering is saved with a preview yet', rows['PAGE_002']['missing'], 'a page without lettering is listed, never replaced by its bare artwork')
        self.assertEqual(st.http.get('/api/export/plan?version=SELECTED')[1]['ready'], 0, 'nothing is approved yet: nothing is taken in its place')
        c, r = st.nav('/human/export', {'format': 'PDF', 'version': 'CURRENT'}); self.assertEqual(c, 200, r)
        out = self.tmp / 'Sandwich exports' / r['folder']; pdf = (out / r['download']).read_bytes(); self.assertTrue(pdf.startswith(b'%PDF-1.4') and pdf.rstrip().endswith(b'%%EOF'))
        self.assertEqual(pdf.count(b'/Type /Page '), 1); self.assertIn(b'/MediaBox [0 0 477.0000 738.0000]', pdf, 'the trimmed page: 6.625 x 10.25 in'); self.assertEqual([m['position'] for m in r['missing']], [2])
        c, r2 = st.nav('/human/export', {'format': 'PDF', 'version': 'CURRENT', 'bleed': True}); self.assertEqual(c, 200, r2); self.assertNotEqual(r2['folder'], r['folder'], 'an earlier export is never overwritten')
        self.assertIn(b'/MediaBox [0 0 495.0000 756.0000]', (self.tmp / 'Sandwich exports' / r2['folder'] / r2['download']).read_bytes(), 'with the bleed')
        self.assertEqual(st.asked(), '', 'exporting decides nothing'); self.assertEqual(tree(self.proj), before, 'the comic is only read')
        c, d = st.http.req('GET', f"/export-file?folder={r['folder'].replace(' ', '%20')}&name={r['download'].replace(' ', '%20')}"); self.assertEqual((c, d[:5]), (200, b'%PDF-'))
        for bad in ('../x', r['folder'] + '/../../Synthetic Export Comic'):
            self.assertEqual(st.http.req('GET', f"/export-file?folder={bad.replace(' ', '%20')}&name=sandwich-project.json")[0], 409, bad)

    def test_formats_order_lettering_choice_and_clean_files(self):
        self.preview('PAGE_001'); self.preview('PAGE_002'); st = self.studio()
        c, p = st.nav('/human/numbering-proposal', {'numbers': 'PAGE_001=2,PAGE_002=1', 'reason': 'Swap for the export test'}); self.assertEqual(c, 200, p)
        self.assertEqual(st.nav('/human/decide', {'kind': 'PAGE_NUMBERING', 'arguments': {'proposal': p['proposal']}})[0], 200)
        c, r = st.nav('/human/export', {'format': 'CBZ'}); self.assertEqual(c, 200, r); z = zipfile.ZipFile(self.tmp / 'Sandwich exports' / r['folder'] / r['download'])
        names = z.namelist(); title = lambda pid: json.loads((self.proj / 'sandwich-project.json').read_text(encoding='utf-8'))['pages'][pid]['title']
        self.assertEqual(names, sorted(names)); self.assertTrue(names[0].startswith('001 ') and title('PAGE_002').split()[0] in names[0], 'the appointed book order')
        im = Image.open(io.BytesIO(z.read(names[0]))); self.assertEqual(im.size, (2650, 4100), '400 dpi, trimmed'); self.assertNotIn('exif', im.info); self.assertFalse(any(k for k in im.info if k not in ('icc_profile', 'dpi')), im.info.keys())
        c, r = st.nav('/human/export', {'format': 'JPEG', 'lettering': False, 'positions': '2'}); self.assertEqual(c, 200, r); files = r['files']
        self.assertEqual(len(files), 2); self.assertTrue(files[0].startswith('001 ') and files[0].endswith('.jpg') and files[1].endswith('.zip'))
        art = Image.open(self.tmp / 'Sandwich exports' / r['folder'] / files[0]); self.assertEqual(art.mode, 'RGB')
        self.assertIn('ART_LAYER_400DPI.png', st.http.get('/api/export/plan?version=CURRENT&lettering=0&positions=2')[1]['pages'][0]['file'], 'without lettering: the art layer of the same page')
        c, r = st.nav('/human/export', {'format': 'PNG', 'pages': ['PAGE_001']}); self.assertEqual(c, 200, r); self.assertEqual(r['pages'], 1)
        for bad, code in (({'format': 'TIFF'}, 'EXPORT_FORMAT_INVALID'), ({'format': 'PDF', 'positions': '9'}, 'EXPORT_RANGE_INVALID'), ({'format': 'PDF', 'version': 'FINAL'}, 'EXPORT_NOTHING_TO_EXPORT'), ({'format': 'PDF', 'actor': 'AGENT'}, 'HUMAN_BROWSER_CHANNEL_REQUIRED')):
            c, e = st.nav('/human/export', bad); self.assertEqual(c, 409, bad); self.assertIn(code, e['error'])

    def test_every_picture_can_be_saved_and_the_export_is_reachable(self):
        for x in ("'Download'", 'COMPOSITE_400DPI.png', "id: 'reader-export'", "id: 'strip-export'", "id: 'strip-export-picked'", "exportView({pages: [...stripPick]})", "'Show in folder'", 'Keep the bleed (the extra edge a printer trims)', 'not checked for print production'): self.assertTrue(x in JS, x)
        self.assertEqual(JS.count("download: `${x.name} ${(a.label || a.role || 'picture')}"), 1, 'Visuals')


class Triage(Base):
    def test_63_a_ruling_on_one_reference_leaves_requests_about_other_references_open(self):
        img = self.tmp / 'a.png'
        from test_story_projects import art; art(img, 300, 400)
        with authoring.held(self.proj):
            for cid in ('KEEPER_A', 'KEEPER_B'): creation.character(self.proj, {'id': cid, 'name': cid.title()}); creation.reference(self.proj, cid, img.read_bytes() + cid.encode(), 'x.png', 'IDENTITY')
        w = ws.Workspace(self.proj); D = decisions.Decisions(w, approvals.Approvals(w)); ms = {m['id']: m for m in w.masters()['masters']}
        reqs = [D.create('REFERENCE_RULING', {'entity': cid, 'sha256': ms[cid]['assets'][0]['sha256'], 'role': 'IDENTITY', 'ruling': 'APPROVE', 'reason': ''}, 'AGENT')['request'] for cid in ('KEEPER_A', 'KEEPER_B')]
        self.assertNotEqual(decisions.subject(reqs[0]), decisions.subject(reqs[1]), 'two files: two subjects, so they can be answered together')
        st = self.studio(); c, x = st.nav('/human/decision', {'id': reqs[0]['id'], 'request_sha256': reqs[0]['request_sha256'], 'answer': 'CONFIRM', 'looked': True}); self.assertEqual(c, 200, x)
        self.assertEqual(next(d for d in st.http.get('/api/decisions')[1] if d['request']['id'] == reqs[1]['id'])['state'], 'OPEN', 'the other request is still open')
        c, x = st.nav('/human/decision', {'id': reqs[1]['id'], 'request_sha256': reqs[1]['request_sha256'], 'answer': 'CONFIRM', 'looked': True}); self.assertEqual(c, 200, x)

    def test_62_the_human_approves_the_pages_they_selected_with_one_window(self):
        v1 = self.preview('PAGE_001'); v2 = self.preview('PAGE_002'); st = self.studio(); items = [{'page': 'PAGE_001', 'version_id': v1['version_id'], 'shown': True}, {'page': 'PAGE_002', 'version_id': v2['version_id'], 'shown': True}]
        for bad, code in (([{**items[0], 'shown': False}], 'LOOK_AT_IT_FIRST'), ([items[0], items[0]], 'PAGE_SELECTION_INVALID')):
            c, e = st.nav('/human/pages-approve', {'items': bad}); self.assertEqual(c, 409); self.assertIn(code, e['error'])
        c, e = st.post('/human/pages-approve', {'items': items}); self.assertEqual(c, 409, e)  # Cancel in the window
        if 'PAGE_ON_ITS_OWN' in e['error']: items = [i for i in items if i['page'] not in e['error']]
        self.assertFalse(any(p['review_state'] == 'SELECTED' for p in st.http.get('/api/project')[1]['pages']), 'Cancel decides nothing')
        c, out = st.nav('/human/pages-approve', {'items': items}); self.assertEqual(c, 200, out); self.assertEqual({x['outcome'] for x in out['results']}, {'CONFIRMED'})
        self.assertIn('Approve these' if len(items) > 1 else 'Approve this page', st.asked()); states = {p['id']: p['review_state'] for p in st.http.get('/api/project')[1]['pages']}
        for i in items: self.assertEqual(states[i['page']], 'SELECTED')
        o = ws.read_json(self.proj / 'reviews/decision-requests' / out['results'][0]['id'] / 'OUTCOME.json'); self.assertEqual((o['via'], o['requested_by'] if 'requested_by' in o else 'HUMAN'), ({'batch': out['id']}, 'HUMAN'))
        c, e = st.nav('/human/pages-approve', {'items': items[:1]}); self.assertEqual(c, 409); self.assertIn('ALREADY_SELECTED', e['error'], 'approving is not repeated')

    def test_61_several_findings_are_kept_on_purpose_in_one_step_each_on_its_own(self):
        scene = {'findings': [{'level': 'WARNING', 'code': 'BALLOON_COLLISION', 'panel': 'P1', 'objects': ['B1', 'B2']}, {'level': 'WARNING', 'code': 'TEXT_OVERFLOW', 'panel': 'P1', 'objects': ['B3']}, {'level': 'HARD_INVALID', 'code': 'UNSUPPORTED_STATE_FEATURE', 'panel': None, 'objects': []}]}
        ids = fr.ids(scene['findings']); state = {'balloons': []}
        with self.assertRaisesRegex(ValueError, 'FINDING_REVIEW_IS_A_HUMAN_DECISION'): fr.mutate(dict(state), {'operation': 'REVIEW_KEEP_SELECTED', 'finding_ids': ids[:2]}, scene, 'AGENT')
        prov = fr.mutate(state, {'operation': 'REVIEW_KEEP_SELECTED', 'finding_ids': [ids[0], ids[2], 'GONE']}, scene, 'HUMAN_UI')
        self.assertEqual([k[0] for k in prov['kept']], [ids[0]]); self.assertEqual({s[0] for s in prov['skipped']}, {ids[2], 'GONE'}); self.assertEqual(set(state['lettering_review_decisions']), {ids[0]})
        self.assertFalse(state['lettering_review_decisions'][ids[0]]['page_acceptance'], 'keeping accepts no page')
        d = fr.decorate(state, scene, [{'provenance': prov}]); self.assertEqual([f.get('review', {}).get('state') for f in d['findings']], ['KEPT_INTENTIONAL', None, None])
        with self.assertRaisesRegex(ValueError, 'FINDING_NOTHING_TO_KEEP'): fr.mutate(state, {'operation': 'REVIEW_KEEP_SELECTED', 'finding_ids': [ids[0]]}, scene, 'HUMAN_UI')
        app = (PRODUCT / 'sandwich_lettering' / 'web' / 'app.js').read_text(encoding='utf-8'); self.assertIn("act('REVIEW_KEEP_SELECTED'", app); self.assertIn("'Explain'", app)

    def test_65_the_inbox_reads_the_library_once_and_still_says_the_same(self):
        img = self.tmp / 'a.png'
        from test_story_projects import art; art(img, 300, 400)
        with authoring.held(self.proj):
            for k in range(4): cid = f'KEEPER_{k}'; creation.character(self.proj, {'id': cid, 'name': f'Keeper {k}'}); creation.reference(self.proj, cid, img.read_bytes() + cid.encode(), 'x.png', 'IDENTITY')
        w = ws.Workspace(self.proj); D = decisions.Decisions(w, approvals.Approvals(w)); ms = {m['id']: m for m in w.masters()['masters']}
        for k in range(4): D.create('REFERENCE_RULING', {'entity': f'KEEPER_{k}', 'sha256': ms[f'KEEPER_{k}']['assets'][0]['sha256'], 'role': 'IDENTITY', 'ruling': 'APPROVE', 'reason': ''}, 'AGENT')
        calls = []; real = w._masters; w._masters = lambda: calls.append(1) or real()
        listed = D.list(); self.assertEqual(len(calls), 1, 'one read of the library for the whole Inbox'); self.assertEqual({x['state'] for x in listed}, {'OPEN'})
        w._masters = real; self.assertIsNone(w._masters_memo, 'nothing is remembered after the listing')
        self.assertEqual([x['state'] for x in D.list()], [x['state'] for x in listed])
        with w.reading(): a = w.masters(); a['masters'].clear(); self.assertTrue(w.masters()['masters'], 'each caller gets its own copy')
        st = self.studio(); c, inbox = st.http.get('/api/decisions/inbox'); self.assertEqual(c, 200); self.assertEqual(len(inbox['requests']), 4)

    def test_48_preflight_says_when_a_planned_snapshot_folder_is_too_long_without_naming_what_is_inside(self):
        rels = ['pages/' + 'P' * 90 + '/file.json']; ok = upgrade.snapshot_room(self.proj, rels, self.tmp / 's')
        self.assertNotIn('snapshot_problem', ok); far = self.tmp / ('x' * (ok['snapshot_folder_max_characters'] - len(str(self.tmp)) + 5))
        bad = upgrade.snapshot_room(self.proj, rels, far); self.assertIn('SNAPSHOT_PATH_TOO_LONG', bad['snapshot_problem']); self.assertNotIn('P' * 20, bad['snapshot_problem'], 'no nested name')
        self.assertRegex(bad['snapshot_problem'], r'\d+ character\(s\) too long'); self.assertFalse(far.exists(), 'nothing is written')
        (self.tmp / 'taken').mkdir(); self.assertIn('SNAPSHOT_DESTINATION_EXISTS', upgrade.snapshot_room(self.proj, rels, self.tmp / 'taken')['snapshot_problem'])

    def test_67_the_agent_reads_what_the_human_decided_since_it_last_looked_once_and_in_order(self):
        v1 = self.preview('PAGE_001'); v2 = self.preview('PAGE_002')
        a = agent(self.proj, 'decision.request', kind='PAGE_SELECT', page='PAGE_001', version_id=v1['version_id']); b = agent(self.proj, 'decision.request', kind='PAGE_SELECT', page='PAGE_002', version_id=v2['version_id'])
        n0 = agent(self.proj, 'decision.news'); self.assertEqual((n0['answers'], n0['open']), ([], 2)); self.assertIn('grants no permission', n0['note'])
        st = self.studio(); ra = agent(self.proj, 'decision.show', id=a['id'])['request']
        c, x = st.nav('/human/decision', {'id': a['id'], 'request_sha256': ra['request_sha256'], 'answer': 'DECLINE'}); self.assertEqual(c, 200, x)
        n1 = agent(self.proj, 'decision.news', since=n0['next']); self.assertEqual([(y['id'], y['answer'], y['how']) for y in n1['answers']], [(a['id'], 'DECLINED', 'on its own')])
        self.assertEqual(n1['answers'][0]['about'], 'page:PAGE_001'); self.assertNotIn('version_id', json.dumps(n1['answers']), 'only what and how, no project contents')
        n2 = agent(self.proj, 'decision.news', since=n1['next']); self.assertEqual(n2['answers'], [], 'nothing twice'); self.assertEqual(n2['next'], n1['next'])
        self.assertEqual(len(agent(self.proj, 'decision.news')['answers']), 1, 'without since: everything kept')
        self.assertIn('SINCE_INVALID', json.dumps(agent(self.proj, 'decision.news', ok=False, since='yesterday')))
        rb = agent(self.proj, 'decision.show', id=b['id'])['request']; c, x = st.nav('/human/decisions', {'answer': 'DECLINE', 'items': [{'id': b['id'], 'request_sha256': rb['request_sha256'], 'looked': True}]}); self.assertEqual(c, 200, x)
        w = ws.Workspace(self.proj); batch = decisions.Decisions(w, approvals.Approvals(w)).batches()[-1]; self.assertGreater(batch['finished'], batch['at'])
        n3 = agent(self.proj, 'decision.news', since=f"{batch['at']:.6f}")  # a look while the batch was being answered: after it began, before it finished
        self.assertEqual([y['id'] for y in n3['batches']], [batch['id']], 'a batch seen half done is listed once it is done (review of #67)')
        self.assertEqual(agent(self.proj, 'decision.news', since=n3['next'])['batches'], [], 'and only once')
        self.assertIn('decision.news', (PRODUCT / 'AGENTS.md').read_text(encoding='utf-8')); self.assertIn('`decision.news`', (PRODUCT / 'AGENT-ACTIONS.md').read_text(encoding='utf-8'))

    def test_69_a_new_page_says_which_lines_it_placed_and_which_planned_text_it_did_not(self):
        from sandwich_studio import documents
        from sandwich_studio.story import Store
        S = documents.Store(self.proj); S.create('PAGE_DIRECTION_A', 'PAGE_DIRECTION', 'Synthetic page direction')
        S.add_version('PAGE_DIRECTION_A', b'# Page 2\nPanel 1: wide shot.\n\n# Page 3\nPanel 1: Caption: Three nights later.\nPanel 2: The sign reads OPEN.\nPanel 3: as on page 2, a caption: The fog lifts.\n\n# Page 4\nCaption: not this page.\nThis continues on page 3 with a caption elsewhere.\n', 'v1', 'HUMAN')
        hints = authoring.unplaced_text(ws.Workspace(self.proj), 'PAGE_003', {'notes': 'Narration over the sea.\nKeep it quiet.'})
        self.assertEqual([h['where'] for h in hints], ['page plan notes'] + ['page direction "Synthetic page direction"'] * 3)
        self.assertEqual([h['line'] for h in hints][1:], ['Panel 1: Caption: Three nights later.', 'Panel 2: The sign reads OPEN.', 'Panel 3: as on page 2, a caption: The fog lifts.'], 'only the part about this page: a passing mention of another page starts no new part')
        self.assertEqual(authoring.unplaced_text(ws.Workspace(self.proj), 'PAGE_002', None), [], 'nothing for a page whose direction asks for no text')
        from test_story_projects import art; img = self.tmp / 'p3.png'; art(img, 800, 1000)
        from test_story_projects import EXAMPLE
        st = Store(self.proj); st.confirm(st.propose(EXAMPLE)['proposal_id'], None, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # SIMULATED HUMAN: a story with dialogue
        d = st.current()['version']['manifest']['scenes'][0]['dialogue'][0]
        r = agent(self.proj, 'page.add', page='PAGE_003', title='Three', art_file=img, dialogue=d['id'])
        self.assertEqual([x['text'] for x in r['dialogue_placed']], [d['text'][:80]]); self.assertEqual(len(r['not_placed']['found']), 3)
        self.assertIn('Only spoken dialogue from the story becomes balloons', r['not_placed']['note']); self.assertIn("gap.length ? 'warn' : 'ok'", JS)

    def test_7_the_welcome_screen_says_what_can_be_opened(self):
        wjs = (PRODUCT / 'sandwich_studio' / 'web' / 'welcome.js').read_text(encoding='utf-8'); self.assertIn('a Sandwich Studio comic folder (it holds a file named sandwich-project.json) or a Sandwich Studio backup (.zip)', wjs)
        self.assertIn('STORY-HANDOFF.md', (PRODUCT / 'sandwich_studio' / 'welcome.py').read_text(encoding='utf-8'))


if __name__ == '__main__': unittest.main()
