"""Phase 3B: exact-version HUMAN page approval projected to SELECTED (approvals.py), through a real Studio process and
the qualified lettering core. Edits use the lettering core's agent channel (its HUMAN channel is never forged). The
Studio's page-review actions are browser-only; HTTP tests send the browser's same-origin headers only where a
browser action is being exercised, and separately prove that requests without them, or naming an actor, are refused."""
import hashlib, json, shutil, tempfile, unittest
from pathlib import Path
from test_studio import Studio, Editor, Http, sha
from sandwich_studio import project_init, workspace as ws, approvals as ap, review

P = 'PAGE_001'


class ApprovalModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='studio approvals ')); cls.root = project_init.demo(cls.tmp / 'Kettle Lighthouse')
        cls.st = Studio(cls.root).start(); s, r = cls.st.nav('/human/open-lettering', {'page': P}); assert s == 200, r
        cls.ed = Editor(cls.st.editor_port)

    @classmethod
    def tearDownClass(cls):
        cls.st.kill(); shutil.rmtree(cls.tmp, ignore_errors=True)

    # helpers ------------------------------------------------------------------------------------------------
    def A(self): return ap.Approvals(ws.Workspace(self.root))
    def head(self): return self.ed.state()['head']
    def move(self, dx):
        s0 = self.ed.state(); b = s0['state']['balloons'][1]
        s, r = self.ed.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [b['origin_micropt'][0] + dx, b['origin_micropt'][1]], 'base_hash': s0['head']['hash'], 'revision': s0['head']['revision']})
        self.assertEqual(s, 200, r); return r['head']
    def export(self):
        s, r = self.ed.command({'operation': 'EXPORT'}); self.assertEqual(s, 200, r); return r
    def review(self, op, **q):
        return self.st.nav('/human/page-review', {'operation': op, 'page': P, **q})
    def prepare(self):
        h = self.head(); s, v = self.review('PREPARE_PAGE_REVIEW', expected_state_hash=h['hash'], expected_revision=h['revision']); self.assertEqual(s, 200, v); return v
    def approve(self, vid, head, **extra):
        return self.review('APPROVE_PAGE_VERSION', version_id=vid, approval_revision=head['revision'], approval_base_hash=head['hash'], **extra)
    def ahead(self): return self.st.http.get(f'/api/page/{P}/approvals')[1]['status']

    def test_full_selected_lifecycle(self):
        # 0. an untouched page has no decisions; older projects without approval data stay readable
        st0 = self.ahead(); self.assertEqual((st0['status'], st0['revision'], st0['version_id']), ('NO_DECISIONS', 0, None))
        self.assertFalse((self.root / 'selected').exists())
        # 1. a working draft is not reviewable until its preview is saved; saving never selects
        self.move(2000000)
        h = self.head(); s, e = self.review('PREPARE_PAGE_REVIEW', expected_state_hash=h['hash'], expected_revision=h['revision'])
        self.assertEqual(s, 409); self.assertIn('SAVE_CHECKPOINT_FIRST', e['error'])
        self.export(); self.assertEqual(self.ahead()['status'], 'NO_DECISIONS', 'export/save never approves')
        s, e = self.review('PREPARE_PAGE_REVIEW', expected_state_hash='0' * 64, expected_revision=h['revision']); self.assertEqual(e['error'], 'DRAFT_CHANGED_REVIEW_NEW_VERSION')
        v1 = self.prepare(); vid1 = v1['version_id']
        idt = v1['identity']; self.assertEqual((idt['project_id'], idt['page'], idt['state_hash'], idt['editor_revision']), ('KETTLE_LIGHTHOUSE_DEMO', P, h['hash'], h['revision']))
        self.assertEqual(idt['art_sha256'], sha(self.root / 'assets/art/PAGE_001_ART.png').upper())
        self.assertEqual(ws.digest(idt), vid1); self.assertTrue(v1['checks']['warnings']); self.assertEqual(v1['checks']['blockers'], [])
        self.assertEqual(self.prepare()['version_id'], vid1, 'preparing again returns the same immutable version')
        self.assertEqual(len([x for x in (self.root / 'reviews' / P / 'versions').iterdir()]), 1)
        # 2. authority: no actor field, no non-browser request, no agent path, explicit phrase, acknowledgment
        base = self.ahead()
        s, e = self.approve(vid1, base, actor='HUMAN', confirmation=ap.APPROVE_PHRASE, acknowledge_visual_findings=True); self.assertEqual(e['error'], 'HUMAN_BROWSER_CHANNEL_REQUIRED')
        body = {'operation': 'APPROVE_PAGE_VERSION', 'page': P, 'version_id': vid1, 'approval_revision': 0, 'approval_base_hash': None, 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': True}
        self.assertEqual(self.st.http.req('POST', '/human/page-review', body)[0], 403, 'no session token')
        self.assertEqual(self.st.http.req('POST', '/human/page-review', body, {'X-Session': self.st.token})[0], 409, 'no browser origin')
        live = self.head(); s, e = self.ed.command({**body, 'base_hash': live['hash'], 'revision': live['revision']}); self.assertEqual((s, e.get('error')), (409, 'OPERATION_NOT_ALLOWED'), 'the lettering agent channel has no approval operation')
        with self.assertRaisesRegex(ws.WorkspaceError, 'HUMAN_APPROVAL_CHANNEL_REQUIRED'): self.A().apply(P, body, 'APPROVE', actor='AGENT')
        self.assertEqual(self.approve(vid1, base)[1]['error'], 'EXPLICIT_PAGE_APPROVAL_REQUIRED')
        self.assertEqual(review.split(self.A().version(P, vid1)[0]['checks']['warnings'])[0], [], 'only research notes here: shown without a tick (the tick for warnings: test_creator_journey)')
        self.assertEqual(self.approve(vid1, {'revision': 3, 'hash': 'A' * 64}, confirmation=ap.APPROVE_PHRASE, acknowledge_visual_findings=True)[1]['error'], 'STALE_APPROVAL_STATE_RELOAD')
        self.assertFalse((self.root / 'reviews' / P / 'CURRENT.json').exists(), 'refused actions write no decision')
        # 3. SELECTED: exact version projected, durable, retry-safe
        s, nh = self.approve(vid1, base, confirmation=ap.APPROVE_PHRASE, acknowledge_visual_findings=True); self.assertEqual(s, 200, nh)
        self.assertEqual((nh['revision'], nh['status'], nh['version_id']), (1, 'HUMAN_REVIEW_APPROVED', vid1))
        sel = self.root / 'selected' / f'{P}.png'; self.assertEqual(sha(sel).upper(), idt['composite_sha256'])
        rec = (self.root / 'selected' / f'{P}_SELECTION_RECORD.md').read_text(encoding='utf-8'); self.assertIn('HUMAN PAGE REVIEW APPROVED', rec); self.assertIn('NOT FINAL', rec); self.assertIn(idt['state_hash'], rec)
        self.assertEqual(self.approve(vid1, base, confirmation=ap.APPROVE_PHRASE, acknowledge_visual_findings=True)[1]['error'].split(':')[0], 'STALE_APPROVAL_STATE_RELOAD', 'a browser retry cannot create a second decision')
        self.assertEqual(len(list((self.root / 'reviews' / P / 'events').iterdir())), 1)
        ev = self.st.http.get(f'/api/page/{P}/approvals')[1]['history'][0]
        self.assertEqual((ev['actor'], ev['not_cryptographic_identity'], ev['print_release'], ev['previous']), ('LOCAL_HUMAN_BROWSER_CHANNEL', True, False, None))
        # 4. a newer working edit never changes the decision; the old version can no longer be approved
        self.move(1500000)
        st1 = self.ahead(); self.assertEqual((st1['version_id'], st1['approved_state_hash'], st1['newer_working_version']), (vid1, idt['state_hash'], True))
        self.assertEqual(sha(sel).upper(), idt['composite_sha256'], 'selected copy unchanged by later edits')
        self.assertEqual(self.approve(vid1, st1, confirmation=ap.APPROVE_PHRASE, acknowledge_visual_findings=True)[1]['error'], 'DRAFT_CHANGED_REVIEW_NEW_VERSION')
        # 5. supersession: review + approve the newer version; previous projection archived, history chained
        self.export(); v2 = self.prepare(); vid2 = v2['version_id']; self.assertNotEqual(vid2, vid1)
        s, nh2 = self.approve(vid2, st1, confirmation=ap.APPROVE_PHRASE, acknowledge_visual_findings=True); self.assertEqual(s, 200, nh2)
        self.assertEqual(sha(sel).upper(), v2['identity']['composite_sha256'])
        arch = self.root / 'reviews' / P / 'prior_projections' / nh2['hash']; self.assertEqual(sha(arch / 'image.png').upper(), idt['composite_sha256'])
        hist = self.st.http.get(f'/api/page/{P}/approvals')[1]['history']; self.assertEqual([(e['revision'], e['version_id']) for e in hist], [(2, vid2), (1, vid1)]); self.assertEqual(hist[0]['previous'], hist[1]['event_hash'])
        # 5b. FINAL: never implied by SELECTED; separate explicit HUMAN decision bound to the exact current SELECTED copy
        api = self.st.http.get(f'/api/page/{P}/approvals')[1]; self.assertEqual(api['final']['status'], 'NO_FINAL'); self.assertFalse((self.root / 'final').exists())
        st2 = self.ahead(); fh = api['final']
        fin = dict(version_id=vid2, approval_event=st2['hash'], final_revision=0, final_base_hash=None, confirmation=ap.FINAL_PHRASE,
                   approver='Demo reviewer', layout_reference='Layout checked on screen', final_qa_reference='Demo QA note')
        self.assertEqual(self.review('APPOINT_FINAL_PAGE', **{**fin, 'confirmation': None})[1]['error'], 'EXPLICIT_FINAL_DECISION_REQUIRED')
        self.assertEqual(self.review('APPOINT_FINAL_PAGE', **{**fin, 'approver': ' '})[1]['error'].split(':')[0], 'FINAL_REFERENCE_INVALID')
        self.assertEqual(self.review('APPOINT_FINAL_PAGE', **{**fin, 'version_id': vid1})[1]['error'], 'FINAL_MUST_MATCH_CURRENT_SELECTED')
        self.assertEqual(self.review('APPOINT_FINAL_PAGE', **{**fin, 'approval_event': nh['hash']})[1]['error'], 'FINAL_MUST_MATCH_CURRENT_SELECTED')
        self.assertEqual(self.review('APPOINT_FINAL_PAGE', **{**fin, 'final_revision': 1})[1]['error'], 'STALE_FINAL_STATE_RELOAD')
        self.assertEqual(self.review('APPOINT_FINAL_PAGE', **fin, actor='HUMAN')[1]['error'], 'HUMAN_BROWSER_CHANNEL_REQUIRED')
        with self.assertRaisesRegex(ws.WorkspaceError, 'HUMAN_APPROVAL_CHANNEL_REQUIRED'): self.A().appoint_final(P, fin, actor='AGENT')
        self.assertFalse((self.root / 'final').exists(), 'refused FINAL actions write nothing')
        s, fn = self.review('APPOINT_FINAL_PAGE', **fin); self.assertEqual(s, 200, fn); self.assertEqual((fn['status'], fn['revision']), ('FINAL_APPOINTED', 1))
        self.assertEqual(sha(self.root / 'final' / f'{P}.png'), sha(sel), 'FINAL is a byte-preserving copy of the approved SELECTED page')
        frec = (self.root / 'final' / f'{P}_FINAL_RECORD.md').read_text(encoding='utf-8'); self.assertIn('Supersedes: `NONE`', frec); self.assertIn('not verified by the product', frec)
        self.assertEqual(self.review('APPOINT_FINAL_PAGE', **fin)[1]['error'].split(':')[0], 'STALE_FINAL_STATE_RELOAD', 'retry cannot create a second FINAL')
        self.assertEqual(self.review('APPOINT_FINAL_PAGE', **{**fin, 'final_revision': 1, 'final_base_hash': fn['hash']})[1]['error'], 'FINAL_ALREADY_RECORDED_FOR_THIS_SELECTED_COPY')
        self.assertEqual(self.ahead()['status'], 'HUMAN_REVIEW_APPROVED', 'FINAL does not change the SELECTED approval')
        fs = self.st.http.get(f'/api/page/{P}/approvals')[1]['final']; self.assertTrue(fs['final_copy_intact'] and fs['matches_current_selected'])
        # 6. withdrawal: only the active version, explicit phrase; selected copy kept, record says withdrawn
        st2 = self.ahead()
        self.assertEqual(self.review('WITHDRAW_PAGE_APPROVAL', version_id=vid1, approval_revision=st2['revision'], approval_base_hash=st2['hash'], confirmation=ap.WITHDRAW_PHRASE)[1]['error'], 'NO_MATCHING_ACTIVE_APPROVAL')
        self.assertEqual(self.review('WITHDRAW_PAGE_APPROVAL', version_id=vid2, approval_revision=st2['revision'], approval_base_hash=st2['hash'])[1]['error'], 'EXPLICIT_WITHDRAWAL_REQUIRED')
        s, nh3 = self.review('WITHDRAW_PAGE_APPROVAL', version_id=vid2, approval_revision=st2['revision'], approval_base_hash=st2['hash'], confirmation=ap.WITHDRAW_PHRASE); self.assertEqual(s, 200, nh3)
        self.assertEqual(nh3['status'], 'WITHDRAWN'); self.assertTrue(sel.exists())
        self.assertIn('PAGE APPROVAL WITHDRAWN; WORK IN PROGRESS', (self.root / 'selected' / f'{P}_SELECTION_RECORD.md').read_text(encoding='utf-8'))
        st3 = self.ahead()
        self.assertEqual(self.review('WITHDRAW_PAGE_APPROVAL', version_id=vid2, approval_revision=st3['revision'], approval_base_hash=st3['hash'], confirmation=ap.WITHDRAW_PHRASE)[1]['error'], 'NO_MATCHING_ACTIVE_APPROVAL')
        fs = self.st.http.get(f'/api/page/{P}/approvals')[1]['final']
        self.assertEqual((fs['status'], fs['hash'], fs['final_copy_intact'], fs['matches_current_selected']), ('FINAL_APPOINTED', fn['hash'], True, False), 'FINAL is historical fact; no FINAL withdrawal exists')
        self.assertEqual(self.review('APPOINT_FINAL_PAGE', **{**fin, 'approval_event': nh3['hash'], 'final_revision': 1, 'final_base_hash': fn['hash']})[1]['error'], 'ACTIVE_SELECTED_APPROVAL_REQUIRED')
        # 7. restart: a new Studio process (and a fresh read model) sees exactly the same decisions
        self.__class__.st.kill(); st = Studio(self.root).start(); self.__class__.st = st
        hist2 = st.http.get(f'/api/page/{P}/approvals')[1]['history']; self.assertEqual([e['event_hash'] for e in hist2], [nh3['hash'], nh2['hash'], nh['hash']])
        self.assertEqual(st.http.get(f'/api/page/{P}')[1]['approval']['status'], 'WITHDRAWN')
        self.assertEqual(st.http.get('/api/page/PAGE_002')[1]['approval']['status'], 'NO_DECISIONS', 'decisions are page-scoped')
        s, r = st.nav('/human/open-lettering', {'page': P}); self.assertEqual(s, 200); self.__class__.ed = Editor(st.editor_port)
        # 8. page/project identity: a version id from another page or project is refused
        s, e = st.nav('/human/page-review', {'operation': 'APPROVE_PAGE_VERSION', 'page': 'PAGE_002', 'version_id': vid2, 'approval_revision': 0, 'approval_base_hash': None, 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': True})
        self.assertEqual(e['error'], 'REVIEW_VERSION_NOT_FOUND')


class Integrity(unittest.TestCase):
    """Stale inputs, corrupted records, interrupted writes — on an isolated project driven in-process."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='studio approvals integrity ')); self.root = project_init.demo(self.tmp / 'p')
        self.st = Studio(self.root).start(); s, r = self.st.nav('/human/open-lettering', {'page': P}); assert s == 200, r; self.ed = Editor(self.st.editor_port)
        s0 = self.ed.state(); b = s0['state']['balloons'][0]
        self.ed.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [b['origin_micropt'][0] + 1000000, b['origin_micropt'][1]], 'base_hash': s0['head']['hash'], 'revision': s0['head']['revision']})
        self.ed.command({'operation': 'EXPORT'}); self.st.kill()
        self.A = ap.Approvals(ws.Workspace(self.root)); h, _, _ = self.A.current_draft(P); self.v = self.A.prepare(P, h['hash'], h['revision']); self.vid = self.v['version_id']
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)
    def req(self, **x):
        h = self.A.head(P); return {'version_id': self.vid, 'approval_revision': h['revision'], 'approval_base_hash': h['hash'], 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': True, **x}

    def test_changed_artwork_is_stale_and_history_stays_historical(self):
        nh = self.A.apply(P, self.req(), 'APPROVE')
        art = self.root / 'assets/art/PAGE_001_ART.png'; art.write_bytes(art.read_bytes() + b'\0')
        with self.assertRaisesRegex(ws.WorkspaceError, 'STALE_ART_OR_REGISTRATION'): self.A.apply(P, self.req(), 'APPROVE')
        with self.assertRaisesRegex(ws.WorkspaceError, 'STALE_ART_OR_REGISTRATION'): h, _, _ = self.A.current_draft(P)
        st = self.A.status(P); self.assertEqual((st['status'], st['hash'], st['source_still_current']), ('HUMAN_REVIEW_APPROVED', nh['hash'], False), 'recorded decision kept, shown as no longer current')

    def test_corrupted_version_or_preview_is_refused(self):
        f = self.root / 'reviews' / P / 'versions' / self.vid / 'REVIEW.png'; good = f.read_bytes(); f.write_bytes(good + b'x')
        with self.assertRaisesRegex(ws.WorkspaceError, 'REVIEW_VERSION_BYTES_CHANGED'): self.A.apply(P, self.req(), 'APPROVE')
        f.write_bytes(good); (self.root / 'reviews' / P / 'versions' / self.vid / 'scene.json').unlink()
        with self.assertRaises(Exception): self.A.apply(P, self.req(), 'APPROVE')

    def test_missing_or_mismatched_export_blocks_prepare(self):
        shutil.rmtree(self.root / 'reviews'); (self.root / 'reviews').mkdir()
        h, _, _ = self.A.current_draft(P); exp = self.root / 'pages' / P / 'exports' / h['hash']
        (exp / 'REVIEW.png').write_bytes(b'not the preview')
        with self.assertRaisesRegex(ws.WorkspaceError, 'EXPORT_HASH_MISMATCH'): self.A.prepare(P, h['hash'], h['revision'])
        (exp / 'REVIEW.png').unlink()
        with self.assertRaisesRegex(ws.WorkspaceError, 'EXPORT_HASH_MISMATCH'): self.A.prepare(P, h['hash'], h['revision'])

    def test_version_copied_into_another_project_is_refused(self):
        other = project_init.demo(self.tmp / 'other', project_id='OTHER_DEMO')
        shutil.copytree(self.root / 'reviews' / P / 'versions' / self.vid, other / 'reviews' / P / 'versions' / self.vid)
        with self.assertRaisesRegex(ws.WorkspaceError, 'REVIEW_VERSION_IDENTITY_FAILED'): ap.Approvals(ws.Workspace(other)).version(P, self.vid)

    def test_tampered_history_or_head_fails_closed(self):
        nh = self.A.apply(P, self.req(), 'APPROVE'); d = self.root / 'reviews' / P
        ev = d / 'events' / f"{nh['hash']}.json"; good = ev.read_bytes(); ev.write_bytes(good.replace(b'HUMAN_REVIEW_APPROVED', b'HUMAN_REVIEW_APPROVEX'))
        with self.assertRaisesRegex(ws.WorkspaceError, 'APPROVAL_HISTORY_CORRUPT'): self.A.head(P)
        ev.write_bytes(good); cur = json.loads((d / 'CURRENT.json').read_text()); cur['status'] = 'WITHDRAWN'; (d / 'CURRENT.json').write_text(json.dumps(cur))
        with self.assertRaisesRegex(ws.WorkspaceError, 'APPROVAL_CURRENTNESS_FAILED'): self.A.head(P)

    def test_interrupted_writes_recover(self):
        sel = self.root / 'selected' / f'{P}.png'
        def boom(stage):
            if stage == 'after_image': raise OSError('simulated failure')
        with self.assertRaisesRegex(ap.NotRecorded, 'SELECTED_NOT_RECORDED.*simulated'): self.A.apply(P, self.req(), 'APPROVE', fault=boom)
        self.assertEqual(self.A.head(P)['status'], 'NO_DECISIONS'); self.assertFalse(sel.exists(), 'rolled back: new projection removed')
        self.assertFalse((self.root / 'reviews' / P / 'PROJECTION_PENDING.json').exists())
        def crash(stage):
            if stage == 'after_head': raise KeyboardInterrupt  # process dies after committing CURRENT, before cleanup
        with self.assertRaises(KeyboardInterrupt): self.A.apply(P, self.req(), 'APPROVE', fault=crash)
        self.assertTrue((self.root / 'reviews' / P / 'PROJECTION_PENDING.json').exists())
        fresh = ap.Approvals(ws.Workspace(self.root)); self.assertEqual(fresh.recover(P), 'ROLLED_FORWARD'); self.assertEqual(fresh.head(P)['status'], 'HUMAN_REVIEW_APPROVED')
        def crash_before(stage):
            if stage == 'after_image': raise KeyboardInterrupt  # dies before CURRENT moves: must roll back to the previous selection
        prior = sel.read_bytes(); h, _, _ = fresh.current_draft(P)
        with self.assertRaises(KeyboardInterrupt): fresh.apply(P, {**self.req(), 'confirmation': ap.WITHDRAW_PHRASE}, 'WITHDRAW', fault=crash_before)
        fresh2 = ap.Approvals(ws.Workspace(self.root)); self.assertEqual(fresh2.recover(P), 'ROLLED_BACK'); self.assertEqual(fresh2.head(P)['status'], 'HUMAN_REVIEW_APPROVED')
        self.assertEqual(sel.read_bytes(), prior); self.assertIn('HUMAN PAGE REVIEW APPROVED', (self.root / 'selected' / f'{P}_SELECTION_RECORD.md').read_text(encoding='utf-8'))

    def test_interrupted_final_write_recovers(self):
        nh = self.A.apply(P, self.req(), 'APPROVE')
        fin = {'version_id': self.vid, 'approval_event': nh['hash'], 'final_revision': 0, 'final_base_hash': None, 'confirmation': ap.FINAL_PHRASE,
               'approver': 'Demo', 'layout_reference': 'L', 'final_qa_reference': 'Q'}
        def boom(stage):
            if stage == 'after_image': raise OSError('simulated failure')
        with self.assertRaisesRegex(ap.NotRecorded, 'FINAL_NOT_RECORDED.*simulated'): self.A.appoint_final(P, fin, fault=boom)
        self.assertEqual(self.A.final_head(P)['status'], 'NO_FINAL'); self.assertFalse((self.root / 'final' / f'{P}.png').exists())
        def crash(stage):
            if stage == 'after_head': raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt): self.A.appoint_final(P, fin, fault=crash)
        fresh = ap.Approvals(ws.Workspace(self.root)); self.assertEqual(fresh.recover_final(P), 'ROLLED_FORWARD'); self.assertEqual(fresh.final_status(P)['status'], 'FINAL_APPOINTED')

    def test_review_image_and_scene_are_bound_to_the_version_id(self):
        vdir = self.root / 'reviews' / P / 'versions' / self.vid; vj = json.loads((vdir / 'VERSION.json').read_text())
        (vdir / 'REVIEW.png').write_bytes(b'a different picture'); vj['files']['REVIEW.png'] = sha(vdir / 'REVIEW.png').upper(); (vdir / 'VERSION.json').write_text(json.dumps(vj))
        with self.assertRaisesRegex(ws.WorkspaceError, 'REVIEW_CONTENT_IDENTITY_FAILED'): self.A.version(P, self.vid)

    def test_selected_copy_damage_is_reported(self):
        self.A.apply(P, self.req(), 'APPROVE'); self.assertTrue(self.A.status(P)['selected_copy_intact'])
        (self.root / 'selected' / f'{P}.png').unlink(); self.assertFalse(self.A.status(P)['selected_copy_intact'])
        with self.assertRaisesRegex(ws.WorkspaceError, 'INCOMPLETE_SELECTION_PROJECTION'): self.A.apply(P, self.req(), 'APPROVE')

    def test_malformed_requests_and_record_injection_are_refused(self):
        with self.assertRaisesRegex(ws.WorkspaceError, 'STALE_APPROVAL_STATE_RELOAD'): self.A.apply(P, self.req(approval_revision=False), 'APPROVE')
        nh = self.A.apply(P, self.req(), 'APPROVE')
        fin = {'version_id': self.vid, 'approval_event': nh['hash'], 'final_revision': 0, 'final_base_hash': None, 'confirmation': ap.FINAL_PHRASE,
               'approver': 'Demo\n- Supersedes: forged', 'layout_reference': 'L', 'final_qa_reference': 'Q'}
        with self.assertRaisesRegex(ws.WorkspaceError, 'FINAL_REFERENCE_INVALID'): self.A.appoint_final(P, fin)
        self.assertFalse((self.root / 'final').exists())

    def test_a_writer_whose_journal_was_taken_over_does_not_commit(self):
        other = ap.Approvals(ws.Workspace(self.root))
        def race(stage):
            if stage == 'after_image': self.assertEqual(other.recover(P), 'ROLLED_BACK')  # a second process recovers mid-write
        with self.assertRaisesRegex(ws.WorkspaceError, 'APPROVAL_TRANSACTION_CONFLICT'): self.A.apply(P, self.req(), 'APPROVE', fault=race)
        self.assertEqual(self.A.head(P)['status'], 'NO_DECISIONS'); self.assertFalse((self.root / 'selected' / f'{P}.png').exists())

    def test_one_studio_writer_per_project_and_damaged_page_does_not_hide_others(self):
        a = Studio(self.root).start()
        try:
            b = Studio(self.root)
            import subprocess, sys
            r = subprocess.run([sys.executable, '-m', 'sandwich_studio', 'serve', '--project', str(self.root), '--port', str(b.port), '--editor-port', str(b.editor_port)],
                               cwd=str(ws.PRODUCT_ROOT), capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 2); self.assertIn('SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING', r.stderr)
            self.A.apply(P, self.req(), 'APPROVE'); cur = self.root / 'reviews' / P / 'CURRENT.json'; c = json.loads(cur.read_text()); c['status'] = 'X'; cur.write_text(json.dumps(c))
            pages = {p['id']: p['review_state'] for p in a.http.get('/api/project')[1]['pages']}
            self.assertEqual(pages, {'PAGE_001': 'DECISION_DATA_ERROR', 'PAGE_002': 'WORKING'})
        finally: a.kill()

    def test_interrupted_version_staging_is_set_aside(self):
        shutil.rmtree(self.root / 'reviews' / P); h, _, _ = self.A.current_draft(P)
        st = self.root / 'reviews' / P / 'versions' / (self.vid + '.staging'); st.mkdir(parents=True); (st / 'junk').write_text('partial')
        v = self.A.prepare(P, h['hash'], h['revision']); self.assertEqual(v['version_id'], self.vid)
        self.assertTrue(list((self.root / 'reviews' / P / 'versions').glob(self.vid + '.staging.interrupted-*')))


if __name__ == '__main__': unittest.main()
