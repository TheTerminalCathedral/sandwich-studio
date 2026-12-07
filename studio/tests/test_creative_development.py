"""Creative development and the Creative Archive (docs/CREATIVE-DEVELOPMENT.md). Synthetic data only: a new comic
that starts with nothing but an idea. Every HUMAN action here is SIMULATED (the Studio's own HUMAN answers, as after its
buttons and windows); none is a real HUMAN decision. Images are generated pictures standing in for Codex's results; no
image tool is called.

The journey:
1. ideas and story directions;
2. creative image work orders without a page (style experiments, character designs, concept art), with accepted and
   rejected alternatives;
3. a selected look as the Visual Bible (CANON VISUAL, appointed) and an identity master from an accepted design;
4. a normal page-artwork work order that gets exactly the active authority;
5. the archive: automatic entries, the setting, manual keeping, isolation, a Making Of collection in the handoff, and
   backup and restore."""
import io, json, shutil, tempfile, unittest, zipfile
from pathlib import Path
from support import PRODUCT
from test_agent_parity import agent, cli, picture
from test_documents import appoint
from sandwich_studio import authoring, work_orders as wo, workspace as ws, decisions, approvals, archive, handoff, backup, references as rf

PID = 'NEW_COMIC'
MAP = b'# Page map\n\n| BOOK PAGE | SCENE ID | PANELS | STATUS |\n|---|---|---|---|\n| 1 | SC1 | 3 | NEXT |\n'
PACK = b'# Direction pack\n\nCommon: as the Visual Bible says.\n\n## BOOK PAGE 1\n\nThe keeper climbs the tower in the storm.\n'


class CreativeJourney(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='creative ')); self.proj = self.tmp / 'Tower'; cli('init', '--project', self.proj, '--id', PID, '--name', 'Tower')

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def studio(self, f, *a, **k):
        """In this process, as the Studio does: it already holds the project's writer lease."""
        with authoring.held(self.proj): return f(self.proj, *a, **k)

    def a(self, op, /, ok=True, **k): return agent(self.proj, op, ok=ok, project_id=PID, **k)

    def W(self): return ws.Workspace(self.proj)

    def O(self): return wo.Orders(self.W())

    def human(self, wid, *ops, reason=None):
        """SIMULATED HUMAN: the Studio's own work-order answers, as after its buttons."""
        for op in ops:
            o = self.O().order(wid); k = {'AUTHORIZE': {'confirmation': wo.AUTHORIZE_PHRASE}, 'ACCEPT': {'confirmation': wo.ACCEPT_PHRASE}}.get(op, {})
            self.O().human({'operation': op, 'id': wid, 'order_sha256': o['order_sha256'], **k, **({'reason': reason} if reason and op in ('ACCEPT', 'REJECT') else {})})

    def run_order(self, wid, files):
        """SIMULATED HUMAN review and authorization; then the agent's side with a synthetic result standing in for Codex's."""
        self.human(wid, 'REVIEW', 'AUTHORIZE'); self.a('workorder.start', id=wid); out = self.proj / 'cache/agent-results' / wid; out.mkdir(parents=True, exist_ok=True)
        for name, data in files.items(): (out / name).write_bytes(data)
        self.a('workorder.submit', id=wid, result=out); self.a('workorder.validate', id=wid); return self.O().state(wid)

    def creative(self, brief, colors, **k):
        o = self.a('workorder.prepare', operation='CREATIVE_IMAGE', note=brief, **k)['order']
        files = {f'option_{n}.png': picture(size=(320, 400), color=c) for n, c in enumerate(colors, 1)}; files['CREATIVE.md'] = b'# Synthetic result\n\nGenerated stand-in pictures; no image tool was called.\n'
        self.assertEqual(self.run_order(o['id'], files), 'VALIDATED'); return o

    def confirm(self, rid):
        """SIMULATED HUMAN: the answer under Decisions, after the Studio's window."""
        w = self.W(); D = decisions.Decisions(w, approvals.Approvals(w)); r = D.show(rid)['request']
        return D.answer({'id': rid, 'request_sha256': r['request_sha256'], 'answer': 'CONFIRM', 'looked': True})

    def doc(self, did, kind, data, label='v1', category=None, appoint_it=True):
        if did not in [d['id'] for d in self.a('document.list')]: self.a('document.create', document=did, type=kind, title=did.replace('_', ' ').title(), **({'category': category} if category else {}))
        f = self.tmp / f'{did}-{label}.md'; f.write_bytes(data); v = self.a('document.add_version', document=did, file=f, label=label)['version_id']
        if appoint_it: appoint(self.proj, did, v)
        return v

    def test_from_a_first_idea_to_a_page_order_with_the_archive_keeping_the_journey(self):
        # 1. an idea, and two story directions as notes (nothing appointed)
        self.a('ideas.add', text='A lighthouse keeper who collects lost voices from the sea.')
        self.a('ideas.add', text='Direction B: the voices are letters, not sounds.')
        self.doc('STORY_DIRECTIONS', 'NOTE', b'# Story directions\n\nA: voices.\nB: letters.\n', appoint_it=False)
        self.assertEqual(self.a('project.status')['creative_archive']['automatic'], True, 'archiving is on by default in a new comic')

        # 2. style experiments without a page: three directions, one rejected, one iterated
        s1 = self.creative('Three style directions for a rainy coast: ink wash, flat colour, scratchboard.', [(30, 40, 60), (200, 120, 40), (20, 20, 20)], purpose='STYLE')
        self.assertIsNone(s1['scope']['page']); self.assertNotIn('story_version', s1['source'], 'a creative image is bound to no story version')
        self.assertIn('## Creative image', (self.proj / 'work-orders' / s1['id'] / 'WORK_ORDER.md').read_text(encoding='utf-8'))
        self.human(s1['id'], 'ACCEPT', reason='Ink wash and scratchboard are worth pursuing.')
        imgs = self.O().events(s1['id'])[-1]['effect']['creative_images']; self.assertEqual(len(imgs), 3)
        self.assertTrue(all(i['path'].startswith('assets/creative/') for i in imgs), 'kept as working material, not page art candidates')
        self.assertEqual(self.a('masters.list')['masters'], [], 'accepting puts nothing into the library')
        s2 = self.creative('Push the ink wash further: heavier blacks.', [(10, 10, 30)], purpose='STYLE', from_images=imgs[0]['path'])
        self.assertIn(imgs[0]['path'], [i['path'] for i in s2['inputs']], 'an iteration works from the earlier image')
        self.human(s2['id'], 'REJECT', reason='Too dark: the faces disappear.')
        rej = self.O().events(s2['id'])[-1]['effect']['rejected_images']; self.assertEqual(len(rej), 1, 'a rejected alternative is kept as history')
        self.assertIn('CREATIVE_FROM_IMAGE_INVALID', self.a('workorder.prepare', ok=False, operation='CREATIVE_IMAGE', note='x', from_images='C:/elsewhere/a.png'))
        again = self.O().prepare('CREATIVE_IMAGE', note='Revisit the dark one.', from_images=rej[0]['path'], dry=True)['order']
        self.assertIn('REJECTED by the HUMAN', next(i for i in again['inputs'] if i['path'] == rej[0]['path'])['role'], 'revisiting a rejected alternative is explicit, never silent')
        self.assertIn('WORK_ORDER_NOTE_REQUIRED', self.a('workorder.prepare', ok=False, operation='CREATIVE_IMAGE'))
        self.assertIn('WORK_ORDER_CREATIVE_SCOPE_INVALID', self.a('workorder.prepare', ok=False, operation='PAGE_LETTERING_REVIEW_NOTES', page='PAGE_001', purpose='STYLE'))

        # 3. a character through iterations; the HUMAN keeps one design; concept art of the place
        self.a('character.add', id='KEEPER', name='The keeper')
        c1 = self.creative('The keeper: three designs, older, raincoat.', [(90, 60, 40), (60, 90, 40)], purpose='CHARACTER', subject='KEEPER')
        self.human(c1['id'], 'ACCEPT'); design = self.O().events(c1['id'])[-1]['effect']['creative_images'][1]
        self.assertIn('CREATIVE_SUBJECT_UNKNOWN', self.a('workorder.prepare', ok=False, operation='CREATIVE_IMAGE', note='x', subject='NOBODY'))
        self.a('master.add', id='TOWER', kind='LOCATION', name='The tower')
        l1 = self.creative('The lighthouse in a storm, wide.', [(40, 70, 90)], purpose='LOCATION', subject='TOWER'); self.human(l1['id'], 'ACCEPT')

        # 4. the HUMAN-selected direction becomes the Visual Bible; the kept design becomes the identity master
        vb = self.doc('VISUAL_BIBLE', 'CANON', b'# Visual Bible\n\nInk wash on cold paper; faces always readable.\n', 'v0.1', 'VISUAL')
        ref = self.a('reference.add', character='KEEPER', file=design['name'], role='IDENTITY', work_order=c1['id'])['asset']
        self.assertEqual((ref['status'], ref['origin']['work_order']), ('CANDIDATE', c1['id']), 'a library reference from an accepted design is a CANDIDATE, with its origin')
        self.assertIn('WORK_ORDER_NOT_ACCEPTED_BY_HUMAN', self.a('reference.add', ok=False, character='KEEPER', file=rej[0]['name'], work_order=s2['id']), 'a rejected image never becomes a reference this way')
        self.assertIn('CREATIVE_IMAGE_NEEDS_ITS_WORK_ORDER', self.a('reference.add', ok=False, character='KEEPER', file=self.proj / rej[0]['path'], role='IDENTITY'))
        self.assertEqual(self.a('reference.add', character='KEEPER', file=design['name'], role='IDENTITY', work_order=c1['id'])['asset']['sha256'], ref['sha256'])
        self.assertEqual(len([a for a in self.a('masters.list')['masters'][0]['assets'] if a['sha256'] == ref['sha256']]), 1, 'the same file and role is one entry')
        rid = self.a('decision.request', kind='REFERENCE_RULING', entity='KEEPER', sha256=ref['sha256'], role='IDENTITY', ruling='APPROVE', reason='This is him.')['id']; self.confirm(rid)

        # 5. the transition into production: a normal page-artwork order gets exactly the active authority
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP); self.doc('DIRECTION_MAIN', 'PAGE_DIRECTION', PACK)
        p = self.a('workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=1, cast='KEEPER')['order']
        style = [i for i in p['inputs'] if i['role'].startswith('style authority')]; self.assertEqual(len(style), 1); self.assertEqual(p['source']['style_authority'], vb)
        given = {i['sha256'] for i in p['inputs']}; self.assertIn(ref['sha256'], given, 'the approved identity master is given')
        for x in imgs + rej: self.assertNotIn(x['sha256'], given, 'no exploration image and no rejected alternative reaches the page order')
        self.assertEqual(p['references']['warnings'], [], 'the identity is approved: no candidate warning')
        # a rejected page artwork is kept for the archive with its work order, page and the HUMAN's reason, never as active artwork
        self.assertEqual(self.run_order(p['id'], {'page.png': picture(size=(663, 1025), color=(50, 60, 70)), 'GENERATION.md': b'Synthetic stand-in; no image tool was called.\n'}), 'VALIDATED')
        self.human(p['id'], 'REJECT', reason='The tower reads too small.')
        pe = self.O().events(p['id'])[-1]['effect']; self.assertEqual(len(pe['rejected_images']), 1); self.assertEqual((pe['page'], pe['book_page'], pe['record']['file']), ('PAGE_001', 1, 'GENERATION.md'))
        self.assertTrue(pe['rejected_images'][0]['path'].startswith('assets/creative/')); self.assertEqual(self.a('page.list'), [], 'no page was made from it')
        p = self.a('workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=1, cast='KEEPER')['order']
        self.assertNotIn(pe['rejected_images'][0]['sha256'], {i['sha256'] for i in p['inputs']}, 'a rejected page artwork is never given by itself')
        self.assertIn('REJECTED by the HUMAN', next(i for i in self.O().prepare('CREATIVE_IMAGE', note='Revisit the rejected page art.', from_images=pe['rejected_images'][0]['path'], dry=True)['order']['inputs'] if i['path'] == pe['rejected_images'][0]['path'])['role'])
        self.page_rejected = pe
        for op, k in (('artwork.import', 'file'), ('page.add', 'art_file')):
            r = self.a(op, ok=False, **{k: self.proj / pe['rejected_images'][0]['path']}, **({'page': 'PAGE_009', 'title': 'x'} if op == 'page.add' else {}))
            self.assertIn('CREATIVE_IMAGE_IS_NOT_PAGE_ARTWORK', r, (op, r))

        # 6. the archive kept the significant journey
        v = self.a('archive.list'); by = {x['id']: x for x in v['entries']}
        self.assertTrue(v['automatic']); self.assertIn(s1['id'], by); self.assertEqual(by[s1['id']]['category'], 'VISUAL_STYLE')
        self.assertEqual(by[s1['id']]['rationale'][0]['text'], 'Ink wash and scratchboard are worth pursuing.', "the HUMAN's own words, as recorded")
        rp = next(x for x in v['entries'] if x['category'] == 'ARTWORK_ALTERNATIVE' and x['status'] == 'REJECTED')
        self.assertEqual((rp['page'], rp['rationale'][0]['text']), ('PAGE_001', 'The tower reads too small.')); self.assertIn('GENERATION.md', json.dumps(self.page_rejected['record']))
        self.assertEqual({i['name'] for i in rp['items'] if i['kind'] == 'IMAGE'}, {'rejected: page.png'}, 'a new page has no before')
        self.assertEqual(by[s2['id'] + ':REJECTED']['status'], 'REJECTED'); self.assertEqual(by[c1['id']]['category'], 'CHARACTER'); self.assertEqual(by[l1['id']]['category'], 'CONCEPT_ART')
        self.assertTrue(any(x['title'].startswith('Idea: A lighthouse keeper') for x in v['entries'])); self.assertIn(f'DOC:VISUAL_BIBLE@{vb}', by); self.assertIn(rid, by)
        self.assertEqual(by[rid]['rationale'], [], 'a reason the agent gave with its request is not shown as the HUMAN rationale')
        self.assertEqual(by[rid]['agent_record']['text'], 'This is him.')
        self.assertTrue(all(not x['problems'] for x in v['entries']), [x['problems'] for x in v['entries'] if x['problems']])
        g = self.a('project.status')['creative_archive']['guide']; self.assertIn('Bonus material', (PRODUCT / g).read_text(encoding='utf-8'), 'the guide the status names is in the product folder')

        # 7. an agent keeps a development explicitly; its summary is labelled; it cannot write a HUMAN rationale
        k = self.a('archive.keep', category='CHARACTER', title='Raincoat kept from the first round', items=f"{c1['id']},{design['path']}", summary='The HUMAN kept the second design.', rights='Made in this project.')
        self.assertEqual(k['id'], 'E1'); e1 = next(x for x in self.a('archive.list', category='CHARACTER')['entries'] if x['id'] == 'E1'); self.assertEqual(e1['agent_record']['by'], 'AGENT')
        self.assertEqual((e1['kept_by'], e1['requested']), ('AGENT_NO_REQUEST_RECORDED', None), 'no HUMAN request is recorded unless one was passed on')
        self.assertIn('ARGUMENT_UNKNOWN', self.a('archive.keep', ok=False, category='STORY', title='x', items=c1['id'], rationale='made up'))
        self.assertIn('ARCHIVE_EXCLUDE_IS_FOR_THE_HUMAN', json.dumps(self._raises(lambda: self.studio(archive.curate, 'AGENT', 'EXCLUDE', s1['id']))))

        # 8. the HUMAN curates: a note, an exclusion, a Making Of collection (SIMULATED HUMAN, as the History view does)
        self.studio(archive.curate, 'HUMAN', 'NOTE', s1['id'], text='Where the look started.')
        self.studio(archive.curate, 'HUMAN', 'EXCLUDE', f'DOC:STORY_DIRECTIONS@{self.a("document.show", document="STORY_DIRECTIONS")["versions"][0]["version_id"]}', text='Not interesting.')
        for x in (s1['id'], s2['id'] + ':REJECTED', 'E1'): self.a('archive.collect', target=x, collection='MAKING_OF')
        mk = self.a('archive.list', collection='MAKING_OF'); self.assertEqual(sorted(x['id'] for x in mk['entries']), sorted([s1['id'], s2['id'] + ':REJECTED', 'E1']))
        self.assertNotIn('STORY_DIRECTIONS', json.dumps([x['id'] for x in self.a('archive.list')['entries']]), 'an excluded entry is hidden'); self.assertTrue(any(x['excluded'] for x in self.a('archive.list', show_excluded=True)['entries']))
        self.assertEqual(by[s1['id']]['id'], s1['id']); self.assertEqual(next(x for x in mk['entries'] if x['id'] == s1['id'])['notes'][0]['by'], 'HUMAN')

        # 9. automatic archiving off: earlier entries stay, new ones are not taken, agents add nothing, the HUMAN still can
        before = {x['id'] for x in self.a('archive.list')['entries']}
        self.studio(archive.set_automatic, 'HUMAN', False); self.assertFalse(self.a('project.status')['creative_archive']['automatic'])
        c2 = self.creative('The keeper, second round.', [(70, 70, 70)], purpose='CHARACTER', subject='KEEPER'); self.human(c2['id'], 'ACCEPT')
        after = {x['id'] for x in self.a('archive.list')['entries']}; self.assertEqual(after, before, 'nothing new is taken, nothing earlier is lost')
        self.assertIn('ARCHIVE_AUTOMATIC_OFF', self.a('archive.keep', ok=False, category='CHARACTER', title='x', items=c2['id']))
        self.assertIn('ARCHIVE_AUTOMATIC_OFF', self.a('archive.collect', ok=False, target=s1['id'], collection='MAKING_OF'))
        ask = 'Please archive the second round of the keeper for the extras.'
        r2 = agent(self.proj, 'archive.keep', project_id=PID, instruction=ask, category='CHARACTER', title='Second round, at my request', items=c2['id'], at_human_request='true')
        e2 = next(x for x in self.a('archive.list')['entries'] if x['id'] == r2['id']); self.assertEqual(e2['kept_by'], 'AGENT_AT_HUMAN_REQUEST')
        self.assertEqual((e2['requested']['claimed_human_instruction'], e2['requested']['verified']), (ask, False), "the HUMAN's words as the agent passed them on, not verified")
        agent(self.proj, 'archive.collect', project_id=PID, instruction='Put it in the making-of, please.', target=r2['id'], collection='MAKING_OF', at_human_request='true')
        po = self.a('workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=1, cast='KEEPER')['order']
        self.run_order(po['id'], {'page.png': picture(size=(663, 1025), color=(90, 60, 70)), 'GENERATION.md': b'x\n'}); self.human(po['id'], 'REJECT', reason='Not this either.')
        self.assertEqual(self.O().events(po['id'])[-1]['effect']['rejected_images'], [], 'while it is off, a rejected page artwork is not kept for the archive')
        m = self.studio(archive.keep, 'HUMAN', 'CHARACTER', 'Second round, kept by hand', items=c2['id'], rationale='I want this in the book extras.')
        self.assertIn(m['id'], {x['id'] for x in self.a('archive.list')['entries']}, 'manual keeping works while automatic archiving is off')
        self.assertEqual(self.O().events(c2['id'])[-1]['state'], 'ACCEPTED', 'the technical history is unchanged by the setting')
        self.studio(archive.set_automatic, 'HUMAN', True); self.assertNotIn(c2['id'], {x['id'] for x in self.a('archive.list')['entries']}, 'switching on again does not take what happened while it was off')
        self.assertIn('ARCHIVE_SETTING_IS_FOR_THE_HUMAN', json.dumps(self._raises(lambda: self.studio(archive.set_automatic, 'AGENT', False))))

        # 10. isolation: the archive changes no authority
        w = self.W(); refs, _ = rf.logical(w, 'KEEPER'); self.assertEqual([r['sha256'] for r in refs], [ref['sha256']], 'references come from the library rulings only')
        p2 = self.O().prepare('PAGE_ARTWORK_FROM_DIRECTION', book_page=1, cast='KEEPER', dry=True)['order']
        self.assertEqual(sorted(i['sha256'] for i in p2['inputs'] if not i['path'].startswith('work-orders/')), sorted(i['sha256'] for i in p['inputs'] if not i['path'].startswith('work-orders/')), 'the same inputs as before the archive was curated')
        self.assertEqual(self.a('canon.status')['style_authority']['version_id'], vb)

        # 11. hand the Making Of collection to Layer 1 (a handoff with the collection; nothing is published)
        files = handoff.build(self.proj, {'archive': 'MAKING_OF'}); names = sorted(files)
        md = files['archive/MAKING_OF/ARCHIVE.md'].decode('utf-8'); self.assertIn('Not cleared for publication', md); self.assertIn('Where the look started.', md)
        pngs = [n for n in names if n.startswith('archive/MAKING_OF/') and n.endswith('.png')]; self.assertGreaterEqual(len(pngs), 4)
        data = json.loads(files['archive/MAKING_OF/ARCHIVE.json']); self.assertEqual(data['collection'], 'MAKING_OF'); self.assertEqual(len(data['entries']), 4)
        self.assertIn("at the HUMAN's request", md); self.assertIn('Please archive the second round', md)
        z = handoff.create(self.proj, self.tmp, {'archive': 'MAKING_OF'}); self.assertTrue(handoff.validate(z['path'])['ok'])
        with zipfile.ZipFile(z['path']) as zz: self.assertIn('archive/MAKING_OF/ARCHIVE.json', zz.namelist())

        # 12. backup and restore keep the archive and its history intact
        z = self.tmp / 'b.zip'; backup.make(self.proj, dest=z); home = self.tmp / 'home'; home.mkdir(); backup.restore(z, home)
        dest = next(q for q in home.iterdir() if (q / 'sandwich-project.json').is_file()); r = archive.view(ws.Workspace(dest)); self.assertEqual({x['id'] for x in r['entries']}, {x['id'] for x in archive.view(self.W())['entries']})
        self.assertTrue(all(not x['problems'] for x in r['entries'])); self.assertEqual(r['problems'], [])

    def _raises(self, f):
        try: f()
        except ValueError as ex: return str(ex)
        self.fail('not refused')


class InTheStudio(unittest.TestCase):
    """The HUMAN's buttons, through the running Studio (which holds the project's writer lease itself)."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='creative studio ')); self.proj = self.tmp / 'Tower'; cli('init', '--project', self.proj, '--id', PID, '--name', 'Tower'); self.s = None

    def tearDown(self):
        if self.s: self.s.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_ideas_checkpoints_and_the_archive_work_from_the_studio(self):
        from test_studio import Studio
        self.s = Studio(self.proj).start()
        s, r = self.s.post('/human/idea', {'text': 'A first idea, typed in the Studio.'}); self.assertEqual(s, 200, r)  # SIMULATED HUMAN
        s, a = self.s.http.req('GET', '/api/archive'); a = json.loads(a); self.assertEqual(s, 200); self.assertTrue(a['automatic'])
        idea = next(x for x in a['entries'] if x['title'].startswith('Idea: A first idea'))
        s, r = self.s.post('/human/archive', {'operation': 'COLLECT', 'target': idea['id'], 'collection': 'MAKING_OF'}); self.assertEqual(s, 200, r)
        s, r = self.s.post('/human/archive', {'operation': 'SETTING', 'automatic': False}); self.assertEqual(s, 200, r)
        s, r = self.s.post('/human/archive', {'operation': 'SETTING', 'automatic': False}); self.assertEqual(s, 409); self.assertIn('ARCHIVE_SETTING_UNCHANGED', r['error'])
        s, r = self.s.post('/human/archive', {'operation': 'SETTING', 'automatic': True, 'actor': 'AGENT'}); self.assertEqual(s, 409); self.assertIn('HUMAN_BROWSER_CHANNEL_REQUIRED', r['error'])
        a = json.loads(self.s.http.req('GET', '/api/archive?collection=MAKING_OF')[1]); self.assertFalse(a['automatic']); self.assertEqual([x['id'] for x in a['entries']], [idea['id']], 'archived before it was switched off: kept')
        self.assertFalse(agent(self.proj, 'project.status', project_id=PID)['creative_archive']['automatic'])
        self.assertIn('ARCHIVE_AUTOMATIC_OFF', agent(self.proj, 'archive.note', ok=False, project_id=PID, target=idea['id'], text='x'), 'agents, through the open Studio, add nothing')


class ArchiveRecords(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='archive ')); self.proj = self.tmp / 'Tower'; cli('init', '--project', self.proj, '--id', PID, '--name', 'Tower')

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def studio(self, f, *a, **k):
        """In this process, as the Studio does: it already holds the project's writer lease."""
        with authoring.held(self.proj): return f(self.proj, *a, **k)

    def test_a_damaged_record_refuses_and_a_changed_image_is_reported(self):
        f = self.tmp / 'sketch.png'; f.write_bytes(picture(size=(200, 200), color=(1, 2, 3)))
        k = self.studio(archive.keep, 'HUMAN', 'CONCEPT_ART', 'A sketch from the first evening', file=str(f), rights='Drawn by the creator.')
        path = k['items'][0]['path']; self.assertTrue(path.startswith('assets/creative/'))
        img = self.proj / path; img.write_bytes(img.read_bytes() + b'x')
        e = next(x for x in archive.view(ws.Workspace(self.proj))['entries'] if x['id'] == 'E1'); self.assertIn('ARCHIVE_ITEM_CHANGED_OR_MISSING', ' '.join(e['problems']))
        rec = self.proj / 'sources/archive/0001.json'; rec.write_bytes(rec.read_bytes().replace(b'first evening', b'second evening'))
        (self.proj / 'sources/archive/0002.json').write_bytes(b'{}')
        with self.assertRaises(ValueError) as ex: archive.entries(ws.Workspace(self.proj))
        self.assertIn('ARCHIVE_DAMAGED', str(ex.exception))
        self.assertIn('ARCHIVE_DAMAGED', ' '.join(archive.view(ws.Workspace(self.proj))['problems']), 'the view reports it and still shows the automatic entries')

    def test_a_record_with_a_wrong_body_is_damage_and_hides_nothing_half(self):
        f = self.tmp / 'sketch.png'; f.write_bytes(picture(size=(200, 200), color=(9, 9, 9)))
        with authoring.held(self.proj): archive.keep(self.proj, 'HUMAN', 'CONCEPT_ART', 'A sketch', file=str(f)); archive.set_automatic(self.proj, 'HUMAN', False)
        rec = self.proj / 'sources/archive/0002.json'; e = json.loads(rec.read_bytes()); e['automatic'] = 'no'; rec.write_text(json.dumps(e), encoding='utf-8')
        v = archive.view(ws.Workspace(self.proj)); self.assertIsNone(v['automatic'], 'no setting is assumed'); self.assertEqual(v['entries'], []); self.assertIn('ARCHIVE_DAMAGED', ' '.join(v['problems']))
        self.assertIn('problem', agent(self.proj, 'project.status', project_id=PID)['creative_archive'], 'status still answers')

    def test_files_of_the_project_and_reserved_names_are_refused(self):
        with authoring.held(self.proj):
            inside = self.proj / 'cache' / 'x.png'; inside.parent.mkdir(exist_ok=True); inside.write_bytes(picture(size=(200, 200)))
            with self.assertRaises(ValueError) as ex: archive.keep(self.proj, 'HUMAN', 'STORY', 'x', file=str(inside))
            self.assertIn('ARCHIVE_FILE_INSIDE_THE_PROJECT', str(ex.exception)); self.assertFalse((self.proj / 'assets/creative').exists(), 'nothing was stored')
            f = self.tmp / 'ok.png'; f.write_bytes(picture(size=(200, 200)))
            with self.assertRaises(ValueError): archive.keep(self.proj, 'HUMAN', 'STORY', 'x', file=str(f), summary='')
            self.assertFalse((self.proj / 'assets/creative').exists(), 'an invalid text stores no image')
            k = archive.keep(self.proj, 'HUMAN', 'STORY', 'x', file=str(f))
            with self.assertRaises(ValueError): archive.curate(self.proj, 'HUMAN', 'COLLECT', k['id'], collection='CON')
        with self.assertRaises(ValueError): handoff.options_of({'archive': 'NUL'})

    def test_unknown_targets_categories_and_collections_are_refused(self):
        w = ws.Workspace(self.proj)
        for bad in (lambda: self.studio(archive.keep, 'HUMAN', 'NOPE', 'x', file=None), lambda: self.studio(archive.curate, 'HUMAN', 'NOTE', 'E9', text='x'),
                    lambda: archive.view(w, collection='making of'), lambda: self.studio(archive.keep, 'HUMAN', 'STORY', 'x', items='C:/somewhere/file.png'),
                    lambda: self.studio(archive.keep, 'HUMAN', 'STORY', 'nothing')):
            with self.assertRaises(ValueError): bad()


if __name__ == '__main__': unittest.main()
