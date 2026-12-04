"""Four stabilization findings: locked files while a page is made, the history of an interrupted first edit, what is said
about a recorded decision, and planted links. Files are really held, processes really ended, links really made; every
HUMAN step is SIMULATED and all content is synthetic."""
import json, os, re, shutil, subprocess, sys, tempfile, threading, time, unittest, unittest.mock
from pathlib import Path
from support import PRODUCT, PY, free_port
from test_studio import Studio, binding
from test_creator_tools import picture
from test_story_projects import cli, EXAMPLE
from test_agent_parity import agent
from test_stabilization import Base, deny, up, PG, PIDX, NT
from sandwich_lettering import draft_store as ds, safe_files as sf
from sandwich_studio import approvals as ap, artwork, authoring, decisions, problems, project_init, upgrade, workspace as ws

DP = f'pages/{PG}/draft'
PATHISH = re.compile(r'[A-Za-z]:[\\/]|\\\\|path hidden|Errno|WinError|Traceback')


def junction(link, target): subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], capture_output=True, check=True)
def tree(p): return {x.relative_to(p).as_posix(): x.read_bytes() for x in sorted(Path(p).rglob('*')) if x.is_file()}


def replace_when_released(a, b, seconds=15):
    """os.replace, retried while Windows still holds the folder for a process that was just killed (its children close a moment later)."""
    import time
    end = time.time() + seconds
    while True:
        try: return os.replace(a, b)
        except PermissionError:
            if time.time() > end: raise
            time.sleep(.25)


@unittest.skipUnless(NT, 'Windows')
class LockedWhileAPageIsMade(Base):
    def needed(self):
        w = ws.Workspace(self.proj); font = Path(w.config['lettering']['font']['path']).parent.as_posix(); cur = json.loads((self.proj / 'sources/story/CURRENT.json').read_bytes())['version_id']
        return [w.config['lettering']['font']['path'], font + '/ComicNeue-Italic.ttf', font + '/OFL.txt', font + '/PROVENANCE.json', w.config['lettering']['style']['path'], 'sources/story/SCENE.md', 'sources/story/PAGE_PLAN.json', f'sources/story/versions/{cur}/CONFIRMATION.json']

    def clear(self, o, name, code='PROJECT_FILE_LOCKED'):
        t = json.dumps(o); self.assertFalse(o['ok']); self.assertIn(code, t); self.assertIn(name, t); self.assertIsNone(PATHISH.search(o['error'] + ' ' + (o['detail'] or '')), o); self.assertNotIn(str(self.tmp).replace('\\', '\\\\'), t); self.assertNotRegex(t, r'[0-9a-fA-F]{32}')

    def test_every_file_a_page_needs_is_named_when_it_is_held(self):
        before = self.both(); st = None
        for who in ('command', 'open Studio'):
            if who == 'open Studio': st = self.studio()
            for rel in self.needed():
                with self.subTest(rel.split('/')[-1], through=who):
                    with deny(self.proj / rel, 0): o = self.raw('page.add', page=PG, title='One', art_file=self.art, from_plan=True)
                    self.clear(o, rel.split('/')[-1]); self.assertEqual(self.both(), before); self.assertFalse((self.proj / 'pages' / PG).exists())
                    self.assertIs(o.get('existing_work_is_safe'), True); self.assertIs(o.get('can_be_retried'), True); self.assertTrue(o.get('next'))
                    self.assertEqual(list((self.proj / 'cache').glob('page-check-*')), [])
        self.add(); self.assertEqual([p['id'] for p in st.http.get('/api/project')[1]['pages']], [PG])

    def test_a_part_of_a_file_locked_by_another_program_is_named_too(self):
        import msvcrt
        f = self.proj / 'sources/story/SCENE.md'
        with open(f, 'r+b') as x:
            msvcrt.locking(x.fileno(), msvcrt.LK_NBLCK, 1)
            try: self.clear(self.raw('page.add', page=PG, title='One', art_file=self.art, from_plan=True), 'SCENE.md')
            finally: x.seek(0); msvcrt.locking(x.fileno(), msvcrt.LK_UNLCK, 1)
        self.add()

    def test_denied_missing_and_damaged_are_not_called_locked(self):
        f = self.proj / 'sources/story/SCENE.md'; me = os.environ['USERNAME']
        subprocess.run(['icacls', str(f), '/deny', me + ':(RD)'], capture_output=True, check=True)
        try: self.clear(self.raw('page.add', page=PG, title='One', art_file=self.art, from_plan=True), 'SCENE.md', 'PROJECT_FILE_ACCESS_DENIED')
        finally: subprocess.run(['icacls', str(f), '/remove:d', me], capture_output=True, check=True)
        font = self.proj / ws.Workspace(self.proj).config['lettering']['font']['path']; it = font.with_name('ComicNeue-Italic.ttf'); keep = it.read_bytes(); it.write_bytes(keep[:500])
        o = self.raw('page.add', page=PG, title='One', art_file=self.art, from_plan=True); t = json.dumps(o); self.assertNotIn('LOCKED', t); self.assertIsNone(PATHISH.search(o.get('error', '') + (o.get('detail') or '')), o); it.write_bytes(keep)

    def test_a_copy_error_with_many_files_is_one_sentence(self):
        f = self.proj / 'sources/story/SCENE.md'; ex = shutil.Error([(str(f), 'C:\\x\\y', 'why'), (str(f), 'C:\\x\\y', 'why')])
        with deny(f, 0): self.assertIn('PROJECT_FILE_LOCKED: SCENE.md', problems.explain(ex))
        self.assertIsNone(PATHISH.search(problems.explain(ex))); self.assertIn('SCENE.md', problems.explain(ex)); self.assertIsNone(PATHISH.search(problems.explain(OSError(28, 'No space left', str(f)))))

    def test_the_browser_is_told_the_same(self):
        self.add(); st = self.studio(); d = (self.proj / 'assets/IMPORTS.jsonl'); data = picture((1200, 1800), (9, 9, 9))
        with deny(d, 0):
            import http.client
            c = http.client.HTTPConnection('127.0.0.1', st.port, timeout=60); c.request('POST', '/human/art-candidate?name=x.png', data, {'Host': f'127.0.0.1:{st.port}', 'X-Session': st.token, 'Origin': f'http://127.0.0.1:{st.port}', 'Sec-Fetch-Site': 'same-origin'}); r = c.getresponse(); b = json.loads(r.read()); c.close()
        self.assertEqual(r.status, 409); self.assertIn('PROJECT_FILE_LOCKED: IMPORTS.jsonl', b['error']); self.assertIsNone(PATHISH.search(b['error']))


class FirstEdit(Base):
    def setUp(self): super().setUp(); self.add(); self.d = self.proj / DP
    def head(self): return json.loads((self.d / 'head.json').read_bytes())
    def start(self): return self.go('lettering.show', page=PG)
    def edit(self, ok=True, dx=3):
        s = self.start(); b = s['balloons'][0]; h = s['head']; return self.go('lettering.move', ok, page=PG, state_hash=h['hash'], revision=h['revision'], balloon=b['id'], x_pt=b['origin_pt'][0] + dx, y_pt=b['origin_pt'][1])
    def rows(self): return ds.lines(self.d / 'history.jsonl')
    def whole(self, revision):
        self.assertEqual(self.head()['revision'], revision); self.assertEqual(len(self.rows()), revision); self.assertTrue(ds.aligned(self.d)); self.assertEqual(self.go('project.status')['refused_changes'], []); self.assertEqual(len(self.go('page.history', page=PG)['revisions']), revision)
    def ended(self, where):
        """Really end the process of the first edit at this point."""
        body = {'step': "p = ds.durable\nds.durable = lambda f, b: os._exit(7) if f.name == 'head.json' else p(f, b)",
                'head': "ds.append = lambda *a: os._exit(7)",
                'line': "a = ds.append\nds.append = lambda *x: (a(*x), os._exit(7))"}[where]
        s = self.start(); b = s['balloons'][0]; h = s['head']; q = {'operation': 'MOVE', 'base_hash': h['hash'], 'revision': h['revision'], 'balloon_id': b['id'], 'origin_micropt': [round((b['origin_pt'][0] + 3) * 1e6), round(b['origin_pt'][1] * 1e6)], 'instruction': 'Move it.'}
        code = 'import os, sys\nfrom sandwich_lettering import draft_store as ds, agent_ops\n' + body + '\nsys.exit(agent_ops.main(sys.argv[1:]))'
        r = subprocess.run([PY, '-c', code, '--project', str(self.proj), '--page', PG], cwd=str(PRODUCT), input=json.dumps({'binding': binding(self.proj), **q}).encode(), capture_output=True, timeout=300); self.assertEqual(r.returncode, 7, r.stderr)
    def goes_on(self):
        """Editing, artwork replacement, a snapshot and preflight all work."""
        n = self.head()['revision']; before = [dict(x) for x in self.rows()]; self.edit(dx=5); self.whole(n + 1); self.assertEqual(self.rows()[:n], before, 'no earlier revision is lost')
        art = self.tmp / 'b.png'; art.write_bytes(picture(getattr(self, 'size', (1200, 1800)), (1, 2, 3))); c = self.go('artwork.import', file=art)['path']; p = self.go('artwork.preview_replacement', page=PG, candidate=c); self.go('artwork.replace', page=PG, candidate=c, state_hash=p['head'], revision=p['revision'], preview_digest=p['preview_digest']); self.whole(n + 2)
        self.assertEqual(upgrade.inspect(self.proj)[0], []); snap = self.snapshot(f'after{time.time_ns()}'); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'IDENTICAL')

    def test_ended_at_every_stage(self):
        base = tree(self.proj)
        for where, rev in (('step', 0), ('head', 1), ('line', 1)):
            with self.subTest(where):
                shutil.rmtree(self.proj)
                for k, b in base.items(): (self.proj / k).parent.mkdir(parents=True, exist_ok=True); (self.proj / k).write_bytes(b)
                for k in ws.DIRS: (self.proj / k).mkdir(exist_ok=True)
                self.ended(where); self.assertTrue((self.d / 'commit.next.json').is_file()); snap_state = upgrade.interrupted(self.proj); self.assertTrue(snap_state)
                st = self.studio(); self.assertEqual(st.http.get(f'/api/page/{PG}')[0], 200); self.assertFalse((self.d / 'commit.next.json').exists()); st.kill(); self.whole(rev); self.goes_on()

    @unittest.skipUnless(NT, 'Windows')
    def test_ended_and_then_a_file_is_held_while_it_is_settled(self):
        self.ended('head'); self.snapshot_refused()
        for name in (f'pages/{PG}/INITIAL_STATE.json', DP + '/commit.next.json', DP + '/head.json'):
            with self.subTest(name.split('/')[-1]):
                with deny(self.proj / name, 0):
                    o = self.raw('lettering.show', page=PG); self.assertFalse(o['ok']); self.assertIsNone(PATHISH.search(json.dumps(o)), o); self.assertIn(name.split('/')[-1], json.dumps(o)); self.go('project.status'); self.assertFalse(list(self.d.glob('commit.[rd]*-*')), 'nothing is thrown out because it could not be read')
        with deny(self.proj / f'pages/{PG}/INITIAL_STATE.json', 0): o = self.raw('lettering.show', page=PG); self.assertEqual((o['error'], o['existing_work_is_safe'], o['can_be_retried']), ('PAGE_HISTORY_WAITING', True, True)); st = self.studio(); self.assertEqual(st.http.get('/api/health')[0], 200); st.kill()
        with deny(self.d / 'commit.next.json', 1): self.raw('lettering.show', page=PG)
        self.start(); self.whole(1); self.goes_on()
    def snapshot_refused(self):
        with self.assertRaisesRegex(ValueError, 'INTERRUPTED_WRITE'): self.snapshot('no')

    @unittest.skipUnless(NT, 'Windows')
    def test_a_held_file_fails_the_first_edit_as_a_whole(self):
        self.start(); h = (self.d / 'head.json').read_bytes(); snap = self.snapshot()
        with deny(self.d / 'head.json', 1): e = self.edit(False); self.assertIn('EDIT_NOT_SAVED', e); self.assertIn('head.json', e); self.assertIsNone(PATHISH.search(e))
        self.assertEqual((self.d / 'head.json').read_bytes(), h); self.whole(0); self.edit(); self.whole(1); line = (self.d / 'history.jsonl').read_bytes(); h = (self.d / 'head.json').read_bytes()
        with deny(self.d / 'history.jsonl', 1):
            for _ in range(2): e = self.edit(False); self.assertIn('EDIT_NOT_SAVED', e); self.assertIn('history.jsonl', e)
        self.assertEqual(((self.d / 'head.json').read_bytes(), (self.d / 'history.jsonl').read_bytes()), (h, line)); self.whole(1); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE'); self.goes_on()

    @unittest.skipUnless(NT, 'Windows')
    def test_the_open_editor_is_told_the_same(self):
        st = self.studio(); self.assertEqual(st.nav('/human/open-lettering', {'page': PG})[0], 200); self.edit(); h = (self.d / 'head.json').read_bytes()
        with deny(self.d / 'history.jsonl', 1): e = self.edit(False); self.assertIn('EDIT_NOT_SAVED', e)
        self.assertEqual((self.d / 'head.json').read_bytes(), h); self.edit(dx=4); st.kill(); self.whole(2)

    def test_an_undo_of_a_failed_edit_that_is_itself_stopped(self):
        self.start(); w = ws.Workspace(self.proj); s = json.loads((self.d / 'snapshots' / (self.head()['hash'] + '.json')).read_bytes()); s['balloons'][0]['origin_micropt'][0] += 1000000; d = ws.digest(s); ds.snapshot(self.d, d, ds.canonical(s)); h = self.head()
        nh = {'hash': d, 'revision': 1, 'undo': [h['hash']], 'redo': [], 'status': 'TEST_ONLY'}; e = {'base_hash': h['hash'], 'base_revision': 0, 'new_hash': d, 'operation': {'operation': 'MOVE'}, 'provenance': {}, 'timestamp': 1.0}
        real = ds.durable; n = []
        def once(p, b):
            if Path(p).name == 'head.json':
                n.append(1)
                if len(n) > 1: raise OSError(13, 'held', str(p))
            return real(p, b)
        with unittest.mock.patch.object(ds, 'durable', once), unittest.mock.patch.object(ds, 'append', side_effect=OSError(13, 'held', 'history.jsonl')), self.assertRaisesRegex(ds.Waiting, 'EDIT_STATE_UNKNOWN'): ds.advance(self.d, nh, e)
        self.assertEqual(ds.recover(self.d), 'COMPLETED'); self.whole(1)
        with unittest.mock.patch.object(Path, 'unlink', side_effect=PermissionError(13, 'held')): ds.advance(self.d, dict(nh, hash=h['hash'], revision=2, undo=[]), dict(e, base_hash=d, new_hash=h['hash'], operation='UNDO', base_revision=1))
        self.whole(2); self.start(); self.assertFalse((self.d / 'commit.next.json').exists()); self.whole(2)

    def test_a_page_that_version_032_left_with_a_missing_line_is_completed(self):
        self.start(); old = self.snapshot('zero'); self.ended('head'); os.replace(self.d / 'commit.next.json', self.d / 'commit.refused-1764000000000000000.json'); self.assertFalse(ds.aligned(self.d)); raw = (self.d / 'commit.refused-1764000000000000000.json').read_bytes()
        self.assertEqual(upgrade.inspect(self.proj)[0], [], 'it does not block the upgrade'); snap = self.snapshot('half'); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'IDENTICAL')
        (self.d / 'commit.refused-2.json').write_bytes(raw.replace(b'"AGENT"', b'"HUMAN"')); self.assertNotEqual((self.d / 'commit.refused-2.json').read_bytes(), raw); self.assertIsNone(ds.completed(self.d), 'two different lines prove nothing'); (self.d / 'commit.refused-2.json').unlink()
        self.start(); self.whole(1); self.assertEqual((self.d / 'commit.refused-1764000000000000000.json').read_bytes(), raw, 'the evidence stays'); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE'); self.assertEqual(upgrade.verify(self.proj, old)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE')
        self.edit(dx=5); self.whole(2); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE'); self.goes_on()

    def test_it_is_completed_also_when_the_creator_edited_on(self):
        self.ended('head'); f = self.d / 'commit.refused-1764000000000000000.json'; os.replace(self.d / 'commit.next.json', f); line = ds.canonical(json.loads(f.read_bytes())['entry']) + b'\n'; real = ds.completed
        code = 'import sys\nfrom sandwich_lettering import draft_store as ds, agent_ops\nds.completed = lambda d: None\nsys.exit(agent_ops.main(sys.argv[1:]))'  # as 0.3.2 went on
        for dx in (4, 5):
            h = self.head(); s = json.loads((self.d / 'snapshots' / (h['hash'] + '.json')).read_bytes()); b = s['balloons'][0]; q = {'operation': 'MOVE', 'base_hash': h['hash'], 'revision': h['revision'], 'balloon_id': b['id'], 'origin_micropt': [b['origin_micropt'][0] + dx * 1000000, b['origin_micropt'][1]], 'instruction': 'x'}
            r = subprocess.run([PY, '-c', code, '--project', str(self.proj), '--page', PG], cwd=str(PRODUCT), input=json.dumps({'binding': binding(self.proj), **q}).encode(), capture_output=True, timeout=300); self.assertEqual(r.returncode, 0, r.stderr)
        rest = (self.d / 'history.jsonl').read_bytes(); self.assertEqual((self.head()['revision'], rest.count(b'\n')), (3, 2)); self.assertEqual(upgrade.inspect(self.proj)[0], []); snap = self.snapshot('gap'); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'IDENTICAL')
        h = self.start()['head']; self.assertEqual((self.d / 'history.jsonl').read_bytes(), line + rest); self.whole(3); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE'); self.edit(dx=6); self.whole(4); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE')
        good = (self.d / 'history.jsonl').read_bytes()
        for bad in (good.replace(line, line.replace(b'AGENT', b'HUMAN')), rest + line, good.replace(line, line * 2)): (self.d / 'history.jsonl').write_bytes(bad); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE')
        (self.d / 'history.jsonl').write_bytes(good.replace(line, b'')); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE', 'still proved by the kept step'); self.start(); self.assertEqual((self.d / 'history.jsonl').read_bytes(), good); self.goes_on()

    def test_a_late_disk_error_after_the_line_was_written(self):
        from sandwich_lettering import safe_files as sf
        self.start(); self.edit(); h = self.head(); s = json.loads((self.d / 'snapshots' / (h['hash'] + '.json')).read_bytes()); s['balloons'][0]['origin_micropt'][0] += 1000000; d = ws.digest(s); ds.snapshot(self.d, d, ds.canonical(s))
        nh = {**h, 'hash': d, 'revision': 2, 'undo': h['undo'] + [h['hash']], 'redo': []}; e = {'base_hash': h['hash'], 'base_revision': 1, 'new_hash': d, 'operation': {'operation': 'MOVE'}, 'provenance': {}, 'timestamp': 1.0}; real = sf.extend
        def late(*a): real(*a); raise OSError(5, 'disk', 'history.jsonl')
        def torn(p, keep, more): real(p, keep, more[:9]); raise OSError(5, 'disk', 'history.jsonl')
        for how in (late, torn):
            with deny(self.d / 'history.jsonl', 3), unittest.mock.patch.object(sf, 'extend', how):
                if how is late: ds.advance(self.d, nh, e)
                else:
                    with self.assertRaisesRegex(ds.NotSaved, 'EDIT_NOT_SAVED'): ds.advance(self.d, dict(nh, hash=h['hash'], revision=3), dict(e, base_hash=d, new_hash=h['hash'], base_revision=2))
            self.assertEqual((self.head(), ds.aligned(self.d)), (nh, True)); self.start(); self.whole(2)
        self.edit(dx=5); self.whole(3)

    def test_a_forged_first_line_is_an_integrity_failure(self):
        self.ended('head'); f = self.d / 'commit.refused-1764000000000000000.json'; os.replace(self.d / 'commit.next.json', f); e = json.loads(f.read_bytes())['entry']; snap = self.snapshot('half')
        for x in (dict(e, provenance={'actor': 'HUMAN', 'decision_request': 'DR-0001-AAAAAAAA'}), dict(e, base_hash='0' * 64, operation='UNDO')): (self.d / 'history.jsonl').write_bytes(ds.canonical(x) + b'\n'); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE')
        (self.d / 'history.jsonl').write_bytes(ds.canonical(e) + b'\n'); self.assertEqual(upgrade.verify(self.proj, snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE')

    @unittest.skipUnless(NT, 'Windows')
    def test_a_program_that_only_reads_the_history_stops_nothing(self):
        self.edit()
        with deny(self.d / 'history.jsonl', 3), deny(self.proj / 'reviews/agent-actions/journal.jsonl', 3): self.edit(dx=4)
        self.whole(2)

    def test_an_interrupted_unlock_is_never_called_not_recorded(self):
        s = self.start(); b = s['balloons'][0]['id']; h = s['head']; self.go('lettering.lock', page=PG, state_hash=h['hash'], revision=h['revision'], balloon=b, component='position'); w = ws.Workspace(self.proj); D = decisions.Decisions(w, ap.Approvals(w)); rq = D.create('LETTERING_UNLOCK', {'page': PG, 'balloon_id': b, 'component': 'position'}, 'AGENT')['request']; body = {'id': rq['id'], 'request_sha256': rq['request_sha256'], 'answer': 'CONFIRM', 'looked': True}
        real = ds.durable; n = []
        def once(p, x):
            if Path(p).name == 'head.json':
                n.append(1)
                if len(n) > 1: raise OSError(13, 'held', str(p))
            return real(p, x)
        with unittest.mock.patch.object(ds, 'durable', once), unittest.mock.patch.object(ds, 'append', side_effect=OSError(13, 'held', 'history.jsonl')), self.assertRaisesRegex(ValueError, 'EDIT_STATE_UNKNOWN') as c: D.answer(body, lambda f, rid: artwork.unlock_component(w, f, rid))  # SIMULATED HUMAN
        self.assertEqual(c.exception.decision_state, 'UNKNOWN'); x = D.show(rq['id']); self.assertEqual(x['state'], 'INTERRUPTED'); self.assertIn('interrupted between two files', x['stale_reason']); artwork.recover_drafts(w); self.assertIn('recorded in the page history', D.show(rq['id'])['stale_reason']); self.whole(2)

    def test_a_set_aside_step_that_does_not_fit_adds_nothing(self):
        self.start(); self.edit(); self.edit(dx=4); h = (self.d / 'history.jsonl').read_bytes(); head = self.head(); f = self.d / 'commit.refused-5.json'; x = self.rows()[-1]
        for hd, e in ((head, dict(x, provenance={'actor': 'HUMAN'})), (dict(head, revision=9), x), (head, {}), ({}, {}), ([], [])):
            f.write_bytes(ds.canonical({'head': hd, 'entry': e})); self.start(); self.assertEqual((self.d / 'history.jsonl').read_bytes(), h)
        self.assertTrue(self.go('project.status')['refused_changes'])
        short = h.split(b'\n')[0] + b'\n'; (self.d / 'history.jsonl').write_bytes(short); self.assertEqual(upgrade.inspect(self.proj)[0] != [], True); f.write_bytes(ds.canonical({'head': head, 'entry': dict(x, base_hash='0' * 64)})); self.start(); self.assertEqual((self.d / 'history.jsonl').read_bytes(), short, 'a line that does not follow the history is not added')

    def test_decisions_are_untouched_by_an_interrupted_edit(self):
        self.proj = self.tmp / 'Demo'; self.d = self.proj / DP; cli('init', '--demo', '--project', self.proj); self.go = lambda op, ok=True, **k: agent(self.proj, op, ok=ok, **k); self.size = (954, 1476)
        h = self.start()['head']; self.go('lettering.save_preview', page=PG, state_hash=h['hash'], revision=h['revision']); A = lambda: ap.Approvals(ws.Workspace(self.proj)); v = A().prepare(PG, h['hash'], h['revision'])['version_id']
        n = A().apply(PG, {'approval_revision': 0, 'approval_base_hash': None, 'version_id': v, 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': True}, 'APPROVE')  # SIMULATED HUMAN
        A().appoint_final(PG, {'final_revision': 0, 'final_base_hash': None, 'version_id': v, 'approval_event': n['hash'], 'confirmation': ap.FINAL_PHRASE, 'approver': 'x', 'layout_reference': 'x', 'final_qa_reference': 'x'})  # SIMULATED HUMAN
        keep = {k: b for k, b in tree(self.proj).items() if k.startswith(('selected/', 'final/', 'reviews/PAGE'))}; self.assertTrue(keep); self.ended('head')
        if NT:
            with deny(self.proj / f'pages/{PG}/INITIAL_STATE.json', 0): self.go('lettering.show', False, page=PG)
        self.start(); self.whole(1); now = tree(self.proj); self.assertEqual({k: now.get(k) for k in keep}, keep); self.assertEqual((A().status(PG)['status'], A().final_status(PG)['status']), ('HUMAN_REVIEW_APPROVED', 'FINAL_APPOINTED')); self.assertTrue(A().status(PG)['newer_working_version']); self.goes_on()


class DecisionTruth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp(prefix='parity ')); cls.base = cls.home / 'Base'; cli('init', '--demo', '--project', cls.base); h = agent(cls.base, 'lettering.show', page=PG)['head']; agent(cls.base, 'lettering.save_preview', page=PG, state_hash=h['hash'], revision=h['revision']); cls.v = ap.Approvals(ws.Workspace(cls.base)).prepare(PG, h['hash'], h['revision'])['version_id']
    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.home, ignore_errors=True)
    def setUp(self): self.tmp = Path(tempfile.mkdtemp(prefix='parity ')); self.proj = self.tmp / 'My Comic'; shutil.copytree(self.base, self.proj); self.img, self.rec, self.fin_img = self.proj / f'selected/{PG}.png', self.proj / f'selected/{PG}_SELECTION_RECORD.md', self.proj / f'final/{PG}.png'; self.sts = []
    def tearDown(self):
        for s in self.sts: s.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)
    def A(self): return ap.Approvals(ws.Workspace(self.proj))
    def req(self, **k): n = self.A().head(PG); return {'approval_revision': n['revision'], 'approval_base_hash': n['hash'], 'version_id': self.v, 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': True, **k}
    def fin(self, **k): n, f = self.A().head(PG), self.A().final_head(PG); return {'final_revision': f['revision'], 'final_base_hash': f['hash'], 'version_id': n['version_id'], 'approval_event': n['hash'], 'confirmation': ap.FINAL_PHRASE, 'approver': 'x', 'layout_reference': 'x', 'final_qa_reference': 'x', **k}
    def events(self): return sorted(x.name for x in (self.proj / f'reviews/{PG}/events').glob('*.json'))
    def now(self): s = self.A().status(PG); return s['status'], s['decision_state'], s['output_state']

    def test_a_decision_and_its_copy_are_two_statements(self):
        self.assertEqual(self.now(), ('NO_DECISIONS', 'NONE', 'NONE')); r = self.A().apply(PG, self.req(), 'APPROVE'); self.assertEqual((r['decision_state'], r['output_state']), ('RECORDED', 'COMPLETE')); self.assertEqual(self.now(), ('HUMAN_REVIEW_APPROVED', 'RECORDED', 'COMPLETE'))
        f = self.A().appoint_final(PG, self.fin()); self.assertEqual((f['decision_state'], f['output_state']), ('RECORDED', 'COMPLETE')); x = agent(self.proj, 'page.show', page=PG); self.assertEqual([x[k][y] for k in ('selected', 'final') for y in ('decision_state', 'output_state')], ['RECORDED', 'COMPLETE'] * 2)

    @unittest.skipUnless(NT, 'Windows')
    def test_held_before_the_decision_nothing_is_recorded_and_it_is_said(self):
        self.A().apply(PG, self.req(), 'APPROVE'); self.A().appoint_final(PG, self.fin()); keep = {k: b for k, b in tree(self.proj).items() if k.startswith(('selected/', 'final/'))}; head = self.A().head(PG); self.img.write_bytes(b'changed'); rec = self.rec.read_bytes()
        for share in (0, 1):
            with deny(self.img, share):
                with self.assertRaisesRegex(ap.NotRecorded, 'SELECTED_NOT_RECORDED: no decision was recorded.*PAGE_001.png') as c: self.A().apply(PG, self.req(), 'APPROVE')
                self.assertEqual(c.exception.decision_state, 'NOT_RECORDED'); self.assertEqual(self.A().head(PG), head); self.assertIsNone(PATHISH.search(str(c.exception)))
        self.assertEqual((self.img.read_bytes(), self.rec.read_bytes()), (b'changed', rec)); self.assertEqual({k: b for k, b in tree(self.proj).items() if k.startswith('final/')}, {k: b for k, b in keep.items() if k.startswith('final/')})
        self.assertEqual(self.now()[2], 'FAILED'); self.A().apply(PG, self.req(), 'APPROVE'); self.assertEqual(self.now()[2], 'COMPLETE'); head = self.A().head(PG); copies = self.img.read_bytes(), self.rec.read_bytes()
        with deny(self.proj / f'reviews/{PG}/CURRENT.json', 1), self.assertRaisesRegex(ap.NotRecorded, 'no decision was recorded. The earlier state is in place'): self.A().apply(PG, self.req(confirmation=ap.WITHDRAW_PHRASE), 'WITHDRAW')
        self.assertEqual(self.A().head(PG), head); self.assertEqual((self.img.read_bytes(), self.rec.read_bytes()), copies); self.assertEqual(self.now(), ('HUMAN_REVIEW_APPROVED', 'RECORDED', 'COMPLETE'))

    def test_only_the_same_decision_is_called_already_recorded(self):
        self.A().apply(PG, self.req(), 'APPROVE'); q = self.req(); self.A().apply(PG, dict(q, confirmation=ap.WITHDRAW_PHRASE), 'WITHDRAW')
        with self.assertRaises(ap.Recorded): self.A().apply(PG, dict(q, confirmation=ap.WITHDRAW_PHRASE), 'WITHDRAW')
        with self.assertRaises(ap.WorkspaceError) as c: self.A().apply(PG, q, 'APPROVE')
        self.assertEqual(str(c.exception), 'STALE_APPROVAL_STATE_RELOAD'); self.assertFalse(hasattr(c.exception, 'decision_state'))

    @unittest.skipUnless(NT, 'Windows')
    def test_a_step_that_was_never_recorded_is_not_called_a_decision(self):
        def ended(stage):
            if stage == 'after_image': raise KeyboardInterrupt
        for again in (False, True):
            if again: self.A().apply(PG, self.req(), 'APPROVE')
            h = self.A().head(PG)
            with self.assertRaises(KeyboardInterrupt): self.A().apply(PG, self.req(**({'confirmation': ap.WITHDRAW_PHRASE} if again else {})), 'WITHDRAW' if again else 'APPROVE', fault=ended)
            with deny(self.img, 0):
                s = self.A().status(PG); self.assertEqual((s['decision_state'], s['output_state'], s['hash']), ('RECORDED' if again else 'NONE', 'RECOVERY_REQUIRED', h['hash'])); self.assertNotIn('needs no new decision', s['output_note']); self.assertIn('a newer decision is not recorded' if again else 'no SELECTED decision of this page is recorded', s['output_note'])
                self.assertEqual(agent(self.proj, 'page.show', page=PG)['selected']['output_note'], s['output_note'])
            self.assertEqual(self.now(), ('HUMAN_REVIEW_APPROVED', 'RECORDED', 'COMPLETE') if again else ('NO_DECISIONS', 'NONE', 'NONE'))

    @unittest.skipUnless(NT, 'Windows')
    def test_held_after_the_decision_it_stands_and_is_never_asked_again(self):
        for final in (False, True):
            img = self.fin_img if final else self.img; base = self.req() if not final else self.fin(); what = (lambda q, **k: self.A().appoint_final(PG, q, **k)) if final else (lambda q, **k: self.A().apply(PG, q, 'APPROVE', **k)); rec = (lambda: self.A().final_status(PG)) if final else (lambda: self.A().status(PG)); hold = []
            def held(stage):
                if stage == 'after_head': hold.append(deny(img, 0)); hold[0].__enter__()
            r = what(base, fault=held); n = len(self.events())
            try:
                self.assertEqual((r['decision_state'], r['output_state']), ('RECORDED', 'RECOVERY_REQUIRED')); self.assertIn('needs no new decision', r['output_note']); self.assertIn(PG + '.png', r['output_note']); self.assertNotRegex(json.dumps(r), '(?i)nothing was changed')
                for _ in range(2): s = rec(); self.assertEqual((s['decision_state'], s['output_state'], s['hash']), ('RECORDED', 'RECOVERY_REQUIRED', r['hash']))
                with self.assertRaises(ap.WorkspaceError) as c: what(base)
                self.assertNotRegex(str(c.exception), '(?i)nothing was changed'); self.assertEqual(len(self.events()), n)
                st = Studio(self.proj).start(); self.sts.append(st); pg = st.http.get(f'/api/page/{PG}')[1]; x = pg['final' if final else 'approval']; self.assertEqual((x['decision_state'], x['output_state']), ('RECORDED', 'RECOVERY_REQUIRED')); y = agent(self.proj, 'page.show', page=PG)['final' if final else 'selected']; self.assertEqual({k: y[k] for k in ('hash', 'decision_state', 'output_state', 'output_note')}, {k: x[k] for k in ('hash', 'decision_state', 'output_state', 'output_note')}); b = [p for p in agent(self.proj, 'project.status')['pages'] if p['id'] == PG][0]; self.assertEqual(b['state'], 'FINAL' if final else 'SELECTED'); self.assertNotIn('error', b); st.kill()
            finally: hold[0].__exit__()
            self.assertEqual((rec()['output_state'], rec()['hash']), ('COMPLETE', r['hash'])); self.assertFalse(list((self.proj / f'reviews/{PG}').rglob('PROJECTION_PENDING.json')))
            with self.assertRaisesRegex(ap.WorkspaceError, 'already recorded.*not recorded a second time') as c: what(base)
            self.assertEqual(c.exception.decision_state, 'RECORDED')
            self.assertEqual(len(self.events()), n)

    def test_a_copy_lost_right_after_the_decision_is_made_again_from_it(self):
        def ended(stage):
            if stage == 'after_head': raise KeyboardInterrupt
        for k in ('gone', 'half gone', 'altered', 'record altered'):
            with self.subTest(k):
                with self.assertRaises(KeyboardInterrupt): self.A().apply(PG, self.req(), 'APPROVE', fault=ended)
                good = self.img.read_bytes(), self.rec.read_bytes(); head = self.A().head(PG); n = self.events()
                if k == 'altered': self.img.write_bytes(b'someone else')
                elif k == 'record altered': self.rec.write_bytes(b'someone else')
                else:
                    self.img.unlink()
                    if k == 'gone': self.rec.unlink()
                self.assertEqual(self.now(), ('HUMAN_REVIEW_APPROVED', 'RECORDED', 'COMPLETE')); self.assertEqual((self.img.read_bytes(), self.rec.read_bytes()), good); self.assertEqual((self.A().head(PG), self.events()), (head, n)); kept = list((self.proj / f'reviews/{PG}/prior_projections/{head["hash"]}').glob('found-*')); self.assertEqual([x.read_bytes() for x in kept], [b'someone else'] if 'altered' in k else [])
        self.img.write_bytes(b'mine now'); self.assertEqual(self.now()[2], 'FAILED'); self.assertEqual(self.img.read_bytes(), b'mine now', 'without an interrupted step a changed copy is reported, never replaced')

    def test_a_forged_step_for_the_recorded_decision_writes_only_what_it_says(self):
        self.A().apply(PG, self.req(), 'APPROVE'); self.A().appoint_final(PG, self.fin()); head = self.A().head(PG); d = self.proj / f'reviews/{PG}'; q = json.loads(next(d.glob('RECOVERED_*')).read_bytes()); before = tree(self.proj)
        for k, x in {'other picture': {'target_hashes': dict(q['target_hashes'], **{f'selected/{PG}.png': '0' * 64})}, 'other file': {'target_hashes': {'sandwich-project.json': '0' * 64, f'selected/{PG}.png': '0' * 64}}, 'other record': {'target_hashes': dict(q['target_hashes'], **{f'selected/{PG}_SELECTION_RECORD.md': '1' * 64})}}.items():
            with self.subTest(k):
                (d / 'PROJECTION_PENDING.json').write_bytes(ws.canonical({**q, **x})); self.assertEqual(self.A().recover(PG), 'REFUSED'); [f.unlink() for f in d.glob('REFUSED_*')]; self.assertEqual(tree(self.proj), before)
        self.assertEqual(self.A().head(PG), head)

    @unittest.skipUnless(NT, 'Windows')
    def test_the_browser_and_a_decision_request_say_what_is_recorded(self):
        st = Studio(self.proj).start(); self.sts.append(st); rq = agent(self.proj, 'decision.request', kind='PAGE_SELECT', page=PG, version_id=self.v); d = [x for x in st.http.get('/api/decisions')[1] if x['request']['id'] == rq['id']][0]; body = {'id': rq['id'], 'request_sha256': d['request']['request_sha256'], 'answer': 'CONFIRM', 'looked': True, 'acknowledge_findings': True}
        s, r = st.post('/human/page-review', {'operation': 'APPROVE_PAGE_VERSION', 'page': PG, **self.req()}); self.assertEqual((s, r['decision_state']), (409, 'NOT_RECORDED'))  # No in the window
        (self.proj / 'selected').mkdir(exist_ok=True); self.img.write_bytes(b'older'); self.rec.write_bytes(b'older')
        with deny(self.img, 1):
            s, r = st.nav('/human/page-review', {'operation': 'APPROVE_PAGE_VERSION', 'page': PG, **self.req()}); self.assertEqual((s, r['decision_state']), (409, 'NOT_RECORDED')); self.assertIn('SELECTED_NOT_RECORDED', r['error'])
            s, r = st.nav('/human/decision', body); self.assertEqual((s, r.get('decision_state')), (409, 'NOT_RECORDED'), r); self.assertEqual([x['state'] for x in agent(self.proj, 'decision.list')], ['OPEN'])
        s, r = st.nav('/human/decision', body); self.assertEqual(s, 200, r); self.assertEqual((r['state'], r['outcome']['result']['decision_state'], r['outcome']['result']['output_state']), ('CONFIRMED', 'RECORDED', 'COMPLETE')); st.kill()

    def test_an_answer_that_could_not_be_filed_does_not_hide_the_decision(self):
        w = ws.Workspace(self.proj); D = lambda: decisions.Decisions(w, self.A()); rid = D().create('PAGE_SELECT', {'page': PG, 'version_id': self.v}, 'AGENT')['request']; real = ap.atomic
        def no(p, b):
            if Path(p).name == 'OUTCOME.json': raise PermissionError(13, 'held', str(p))
            return real(p, b)
        with unittest.mock.patch.object(ap, 'atomic', no): r = D().answer({'id': rid['id'], 'request_sha256': rid['request_sha256'], 'answer': 'CONFIRM', 'looked': True, 'acknowledge_findings': True})
        self.assertEqual((r['state'], r['decision_state'], r['answer_record']), ('INTERRUPTED', 'RECORDED', 'NOT_WRITTEN')); self.assertIn('is recorded on the page', D().show(rid['id'])['stale_reason']); self.assertEqual(self.now()[0], 'HUMAN_REVIEW_APPROVED')
        with self.assertRaises(ValueError): D().create('PAGE_SELECT', {'page': PG, 'version_id': self.v}, 'AGENT')

    def test_the_record_must_be_the_one_the_decision_made(self):
        self.A().apply(PG, self.req(), 'APPROVE'); self.A().appoint_final(PG, self.fin())
        for area, n, st_ in (('selected', 'SELECTION', self.A().status), ('final', 'FINAL', self.A().final_status)):
            rec = self.proj / f'{area}/{PG}_{n}_RECORD.md'; good = rec.read_bytes(); eh = st_(PG)['hash']
            for bad in (None, b'x', b'STATUS WITHDRAWN ' + eh.encode(), good.replace(b'HUMAN', b'AGENT'), good + b'x'):
                rec.unlink() if bad is None else rec.write_bytes(bad); s = st_(PG); self.assertEqual((s['output_state'], s['decision_state'], s['hash']), ('FAILED', 'RECORDED', eh))
            rec.write_bytes(good); self.assertEqual(st_(PG)['output_state'], 'COMPLETE')
        self.A().apply(PG, self.req(confirmation=ap.WITHDRAW_PHRASE), 'WITHDRAW'); rec = self.proj / f'selected/{PG}_SELECTION_RECORD.md'; rec.write_bytes(rec.read_bytes().replace(b'WORK IN PROGRESS', b'UNDER WORK')); self.assertEqual(self.A().status(PG)['output_state'], 'COMPLETE', 'as 0.3.0 wrote it')

    def test_a_folder_with_the_name_of_a_file_is_named(self):
        (self.proj / f'reviews/{PG}/PROJECTION_PENDING.json').mkdir(); s = self.A().status(PG); self.assertEqual(s['output_state'], 'RECOVERY_REQUIRED'); self.assertIn('FOLDER_WHERE_A_FILE_BELONGS', s['output_note'])

    @unittest.skipUnless(NT, 'Windows')
    def test_a_folder_that_may_not_be_written_in_is_answered_at_once(self):
        from sandwich_lettering import safe_files as sf
        c = self.proj / 'cache'; c.mkdir(exist_ok=True); me = os.environ['USERNAME']
        for right in ('(WD,AD)', '(AD)'):
            subprocess.run(['icacls', str(c), '/deny', f'{me}:{right}'], check=True, capture_output=True)
            try:
                t = time.time()
                with self.assertRaises(PermissionError) as e:
                    with sf.work_folder(c, 'page-check-'): pass
                self.assertLess(time.time() - t, 5); self.assertIn('PROJECT_FILE_ACCESS_DENIED: Windows does not let your account use cache', problems.explain(e.exception))
            finally: subprocess.run(['icacls', str(c), '/remove:d', me], check=True, capture_output=True)
        with sf.work_folder(c, 'page-check-') as w: (Path(w) / 'x').write_text('x')
        self.assertFalse(Path(w).exists())
        for f in (PRODUCT / 'sandwich_studio', PRODUCT / 'sandwich_lettering'):
            for p in f.glob('*.py'): self.assertNotRegex(p.read_text(encoding='utf-8'), r'TemporaryDirectory\([^)]*dir=', p.name)

    def test_planted_names_never_redirect_a_decision(self):
        out = self.tmp / 'outside.txt'; out.write_bytes(b'mine'); names = [f'{a}/{PG}{x}.pending' for a, x in (('selected', '.png'), ('selected', '_SELECTION_RECORD.md'), ('final', '.png'), ('final', '_FINAL_RECORD.md'))] + [f'reviews/{PG}/{x}.pending' for x in ('CURRENT.json', 'PROJECTION_PENDING.json', 'final/CURRENT.json', 'final/PROJECTION_PENDING.json')] + [f'selected/{PG}.png', f'selected/{PG}_SELECTION_RECORD.md', f'final/{PG}.png', f'final/{PG}_FINAL_RECORD.md']
        for n in names: (self.proj / n).parent.mkdir(parents=True, exist_ok=True); os.link(out, self.proj / n)
        self.A().apply(PG, self.req(), 'APPROVE'); self.A().appoint_final(PG, self.fin()); self.A().apply(PG, self.req(confirmation=ap.WITHDRAW_PHRASE), 'WITHDRAW'); self.assertEqual(out.read_bytes(), b'mine'); self.assertTrue(all((self.proj / n).exists() for n in names)); self.assertEqual(self.now()[2], 'COMPLETE')
        if NT:
            for a in ('selected', 'final', f'reviews/{PG}/events'):
                far = self.tmp / ('far_' + a.replace('/', '_')); shutil.copytree(self.proj / a, far); keep = self.tmp / 'kept'; os.replace(self.proj / a, keep); junction(self.proj / a, far); before = tree(far)
                with self.assertRaisesRegex(ValueError, 'ESCAPES|LINK_REFUSED'): self.A().apply(PG, self.req(), 'APPROVE') if a != 'final' else self.A().final_status(PG)
                self.assertEqual(tree(far), before); os.rmdir(self.proj / a); os.replace(keep, self.proj / a)
                if a == 'selected': self.A().apply(PG, self.req(), 'APPROVE')

    def test_the_page_texts_never_say_that_nothing_changed(self):
        js = (PRODUCT / 'sandwich_studio/web/studio.js').read_text(encoding='utf-8'); self.assertNotIn('nothing was changed', js); self.assertIn('no decision was recorded', js); self.assertIn('RECOVERY_REQUIRED', js); self.assertNotIn('Nothing was changed', (PRODUCT / 'sandwich_studio/approvals.py').read_text(encoding='utf-8'))


class PlantedLinks(Base):
    @unittest.skipUnless(NT, 'Windows')
    def test_renames_and_removals_never_reach_through_a_link(self):
        self.add(); far = self.tmp / 'far'; shutil.copytree(self.proj / 'pages' / PG, far); (far / 'BOLD_FACE_QUALIFICATION.json').write_bytes(b'x'); keep = self.tmp / 'kept'; w = ws.Workspace(self.proj); os.replace(self.proj / 'pages' / PG, keep); junction(self.proj / 'pages' / PG, far); before = tree(far); authoring.complete_fonts(w); artwork.recover_drafts(w); self.assertEqual(tree(far), before); self.assertTrue(self.studio().http.get('/api/health')[1]['ok']); os.rmdir(self.proj / 'pages' / PG)
        c = self.tmp / 'c'; shutil.copytree(self.proj / 'cache', c); (c / 'PROJECT_COMMIT.next.json').write_bytes(b'x'); [s.kill() for s in self.sts]; replace_when_released(self.proj / 'cache', self.tmp / 'oldc'); junction(self.proj / 'cache', c); before = tree(c); self.assertRaisesRegex(ValueError, 'LINK_REFUSED', project_init.recover, self.proj); self.assertEqual(tree(c), before); os.rmdir(self.proj / 'cache')
        d = self.proj / 'sources/j'; junction(d, c)
        for act in (lambda: sf.move(d / 'PROJECT_COMMIT.next.json', self.proj / 'x'), lambda: sf.remove(d / 'PROJECT_COMMIT.next.json'), lambda: sf.extend(d / 'PROJECT_COMMIT.next.json', 0, b'y')): self.assertRaisesRegex(ValueError, 'LINK_REFUSED', act)
        self.assertEqual(tree(c), before); os.rmdir(d)

    def setUp(self): super().setUp(); self.out = self.tmp / 'outside.txt'; self.out.write_bytes(b'mine'); self.n = 0
    def plant(self, rel):
        f = self.proj / rel; f.parent.mkdir(parents=True, exist_ok=True)
        if not f.exists(): os.link(self.out, f); self.n += 1
        return f
    def safe(self): self.assertEqual(self.out.read_bytes(), b'mine')

    def test_every_name_a_program_writes_or_wrote_is_safe(self):
        self.add(); old = ('.tmp', '.pending', '.next.json')
        for rel in ('sandwich-project.json', 'sources/masters/MASTERS.json', 'sources/story/CURRENT.json', 'assets/IMPORTS.jsonl', DP + '/head.json', DP + '/history.jsonl', DP + '/commit.next.json', f'pages/{PG}/SERVICE_SESSION.json', f'pages/{PG}/FACE_CATALOG.json', f'selected/{PG}.png', f'selected/{PG}_SELECTION_RECORD.md', f'reviews/{PG}/CURRENT.json', f'reviews/{PG}/PROJECTION_PENDING.json', 'reviews/agent-actions/journal.jsonl', 'cache/AGENT_CHANNEL.json', 'cache/PROJECT_COMMIT.next.json'):
            for s in old: self.plant(rel + s)
        for i in range(1, 9): self.plant(f'sources/story/events/{i:06d}.pending')
        for rel in ('cache/.doctor-write-test', 'cache/lettering-editor.log', f'pages/{PG}/SERVICE_SESSION.json', f'cache/agent-preview/{PG}/REVIEW.png', f'cache/agent-preview/{PG}/raster-input.json', f'cache/agent-preview/{PG}/COMPOSITE_400DPI.png', DP + '/head.next.json'): self.plant(rel)
        f = self.proj / f'pages/{PG}/FACE_CATALOG.json'; f.unlink(missing_ok=True); self.plant(f'pages/{PG}/FACE_CATALOG.json'); self.assertGreater(self.n, 45); names = [x for x in self.proj.rglob('*') if x.is_file() and os.path.samefile(x, self.out)]
        h = self.go('lettering.show', page=PG); b = h['balloons'][0]; h = h['head']; self.safe(); self.go('lettering.move', page=PG, state_hash=h['hash'], revision=h['revision'], balloon=b['id'], x_pt=b['origin_pt'][0] + 2, y_pt=b['origin_pt'][1]); h = self.go('lettering.show', page=PG)['head']
        o = self.raw('lettering.preview_compact', page=PG, state_hash=h['hash'], revision=h['revision'], balloon=b['id']); self.go('lettering.save_preview', page=PG, state_hash=h['hash'], revision=h['revision']); self.go('character.add', id='C_A', name='A'); self.go('project.set_language', language='fr'); cli('doctor', '--project', self.proj, ok=False); self.safe()
        st = self.studio(); self.assertEqual(st.nav('/human/open-lettering', {'page': PG})[0], 200); self.safe(); st.nav('/human/close-lettering', {}); art = self.tmp / 'b.png'; art.write_bytes(picture((1200, 1800), (5, 5, 5))); c = self.go('artwork.import', file=art)['path']; self.go('artwork.preview_replacement', page=PG, candidate=c); self.go('page.prepare_review', page=PG, state_hash=h['hash'], revision=h['revision'])
        self.safe(); cli('story', 'import', '--project', self.proj, '--package', EXAMPLE, ok=False); st.kill()
        self.safe(); gone = [x.relative_to(self.proj).as_posix() for x in names if not (x.exists())]; self.assertEqual(gone, [], 'a file that only has a likely name is never removed')

    def test_planted_at_the_journals_themselves(self):
        self.add(); self.go('lettering.show', page=PG); j = self.proj / 'reviews/agent-actions/journal.jsonl'
        for rel in (DP + '/history.jsonl', 'assets/IMPORTS.jsonl', 'reviews/agent-actions/journal.jsonl'):
            f = self.proj / rel; keep = self.tmp / (f.name + '.out'); b = f.read_bytes() if f.exists() else b''; f.unlink(missing_ok=True); keep.write_bytes(b); os.link(keep, f)
        h = self.go('lettering.show', page=PG); b = h['balloons'][0]; h = h['head']; before = {x: x.read_bytes() for x in self.tmp.glob('*.out')}; self.go('lettering.move', page=PG, state_hash=h['hash'], revision=h['revision'], balloon=b['id'], x_pt=b['origin_pt'][0] + 2, y_pt=b['origin_pt'][1]); art = self.tmp / 'c.png'; art.write_bytes(picture((1200, 1800), (6, 6, 6))); self.go('artwork.import', file=art)
        self.assertEqual({x: x.read_bytes() for x in before}, before); self.assertEqual(len(ds.lines(self.proj / DP / 'history.jsonl')), 1); self.assertTrue(j.read_bytes().startswith(before[self.tmp / 'journal.jsonl.out'])); self.assertEqual(len(self.go('agent.journal')) > 0, True)

    def test_lock_files_that_are_links_are_refused(self):
        self.add(); self.go('lettering.show', page=PG)
        for rel, op in (('cache/STUDIO_WRITER.lock', 'lettering.show'), (DP + '/WRITER.lock', 'lettering.show')):
            f = self.proj / rel; f.unlink(); os.link(self.out, f); o = self.raw(op, page=PG); self.assertFalse(o['ok'], rel); self.assertIn('LINK_REFUSED', json.dumps(o)); self.assertTrue(f.exists()); self.safe(); f.unlink()
        self.go('lettering.show', page=PG)

    @unittest.skipUnless(NT, 'Windows')
    def test_folders_that_lead_elsewhere_are_refused_and_nothing_is_written_there(self):
        self.add(); self.go('lettering.show', page=PG); far = self.tmp / 'far'
        for rel in (DP, 'cache', 'reviews', f'pages/{PG}/exports', 'assets/art', 'sources/story', f'pages/{PG}', 'selected', 'reviews/agent-actions', 'cache/agent-preview', DP + '/snapshots'):
            for inside in (False, True):
                with self.subTest(rel, inside=inside):
                    far.mkdir(); (far / 'keep.txt').write_bytes(b'keep'); target = far if not inside else self.proj / 'assets' / 'elsewhere'
                    if inside: target.mkdir(); (target / 'keep.txt').write_bytes(b'keep')
                    d = self.proj / rel; moved = self.tmp / 'moved'; had = d.exists()
                    if had: shutil.copytree(d, target, dirs_exist_ok=True); os.replace(d, moved)
                    d.parent.mkdir(parents=True, exist_ok=True); junction(d, target); before = tree(target)
                    try:
                        h = {'hash': 'A' * 64, 'revision': 0}; o = [self.raw('lettering.show', page=PG), self.raw('project.set_language', language='fr'), self.raw('artwork.import', file=self.art), self.raw('lettering.save_preview', page=PG, state_hash=json.loads((far / 'head.json').read_bytes())['hash'] if (far / 'head.json').exists() else 'A' * 64, revision=0)]
                        if rel in ('cache', 'reviews', DP): self.assertTrue(any('LINK_REFUSED' in json.dumps(x) or 'ESCAPES' in json.dumps(x) for x in o), o)
                        after = {k: v for k, v in tree(target).items()}; self.assertEqual(after, before)
                    finally:
                        os.rmdir(d)
                        if had: os.replace(moved, d)
                        shutil.rmtree(far)
                        if inside: shutil.rmtree(target)
        self.go('lettering.show', page=PG)

    @unittest.skipUnless(NT, 'Windows')
    def test_the_folder_cannot_be_exchanged_between_check_and_use(self):
        d = self.proj / 'sources/x'; d.mkdir(); far = self.tmp / 'far'; far.mkdir(); tried = []; real = os.replace
        def swap(a, b, *k):
            if Path(b).name == 'f.json' and not tried:
                for name in (d, d.parent):
                    try: os.rename(name, self.tmp / 'gone'); tried.append('SWAPPED')
                    except OSError: tried.append('refused')
            return real(a, b, *k)
        with unittest.mock.patch.object(os, 'replace', swap): sf.put(d / 'f.json', b'1')
        self.assertEqual(tried, ['refused', 'refused']); self.assertEqual((d / 'f.json').read_bytes(), b'1'); self.assertEqual(list(far.iterdir()), []); os.rename(d, d.with_name('y'))

    def test_put(self):
        d = self.proj / 'sources'; f = d / 'a.json'; sf.put(f, b'1'); os.link(self.out, d / 'b.json'); sf.put(d / 'b.json', b'2'); self.safe(); self.assertEqual((d / 'b.json').read_bytes(), b'2'); self.assertEqual([x.name for x in d.iterdir() if x.suffix == '.tmp'], [])
        guesses = iter(['a' * 16, 'b' * 16, 'b' * 16, 'c' * 16]); (d / ('.' + 'a' * 16 + '.tmp')).write_bytes(b'creator')
        with unittest.mock.patch.object(sf.secrets, 'token_hex', lambda n: next(guesses)): sf.put(f, b'3')
        self.assertEqual((d / ('.' + 'a' * 16 + '.tmp')).read_bytes(), b'creator'); self.assertEqual(f.read_bytes(), b'3')
        with unittest.mock.patch.object(os, 'fsync', side_effect=OSError(28, 'full')), self.assertRaises(OSError) as c: sf.put(f, b'4')
        self.assertEqual((f.read_bytes(), Path(c.exception.filename).name), (b'3', 'a.json')); self.assertEqual(len([x for x in d.iterdir() if x.suffix == '.tmp']), 1)
        if NT:
            junction(d / 'j', self.tmp); self.assertRaisesRegex(ValueError, 'LINK_REFUSED', sf.put, d / 'j' / 'n.txt', b'x'); self.assertRaisesRegex(ValueError, 'LINK_REFUSED', sf.put, d / 'j' / 'deep' / 'n.txt', b'x'); self.assertFalse((self.tmp / 'deep').exists()); self.assertFalse((self.tmp / 'n.txt').exists()); (self.tmp / 'sandwich-project.json').write_text('{}'); self.assertRaisesRegex(ValueError, 'LINK_REFUSED', sf.put, d / 'j' / 'n.txt', b'x'); os.rmdir(d / 'j'); (self.tmp / 'sandwich-project.json').unlink()
            with deny(f, 1), self.assertRaises(PermissionError) as c: sf.put(f, b'5')
            self.assertIn('PROJECT_FILE_LOCKED: a.json', problems.explain(c.exception)); self.assertEqual(f.read_bytes(), b'3')
        try: os.symlink(self.out, d / 's.json')
        except OSError: return
        self.assertRaisesRegex(ValueError, 'LINK_REFUSED', sf.put, d / 's.json', b'x'); self.safe()

    def test_work_orders_and_the_home_file(self):
        wid = self.go('workorder.prepare', operation='STORY_HANDOFF_IMPORT')['order']['id']; d = self.proj / 'reviews/work-orders' / wid; self.plant(f'reviews/work-orders/{wid}/events/0002.pending'); self.plant(f'reviews/work-orders/{wid}/RESULT.pending'); from sandwich_studio import work_orders as wo
        wo.Orders(ws.Workspace(self.proj))._event(wid, 'REVIEWED', 'SIMULATED'); self.safe(); self.assertTrue((d / 'events/0002.json').is_file()); self.assertTrue((d / 'events/0002.pending').exists())
        home = self.tmp / 'home'; home.mkdir(); os.link(self.out, home / 'ACTIVE_STUDIO.json.pending'); os.link(self.out, home / 'ACTIVE_STUDIO.json'); upgrade.atomic_json(home / 'ACTIVE_STUDIO.json', {'a': 1}); self.safe(); self.assertEqual(json.loads((home / 'ACTIVE_STUDIO.json').read_text()), {'a': 1}); self.assertTrue((home / 'ACTIVE_STUDIO.json.pending').exists())

    def test_a_folder_that_only_looks_temporary_is_kept(self):
        self.add(); keep = [self.proj / 'cache/page-check-notes/mine.txt', self.proj / f'pages/{PG}/exports/.saving-notes/mine.txt', self.proj / 'sources/story/proposals/.incoming-notes/mine.txt', self.proj / 'sources/story/my.pending']
        for f in keep: f.parent.mkdir(parents=True, exist_ok=True); f.write_text('mine')
        (self.proj / f'pages/{PG}/BOLD_FACE_QUALIFICATION.json').unlink(); self.go('lettering.show', page=PG); cli('story', 'import', '--project', self.proj, '--package', EXAMPLE, ok=False); self.studio().kill(); self.assertEqual([f.read_text() for f in keep], ['mine'] * 4)


if __name__ == '__main__': unittest.main()
