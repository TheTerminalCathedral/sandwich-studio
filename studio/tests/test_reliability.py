"""Saves and metadata under interruption: an earlier valid preview survives every failed save, unfinished work never counts
as current, one damaged page never hides the others, and verify tells unfinished work from damage. Faults are injected;
HUMAN steps are SIMULATED; pictures are synthetic."""
import contextlib, hashlib, io, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest, unittest.mock
from pathlib import Path
from support import PRODUCT, PY
from test_studio import Studio, binding
from test_creator_tools import content, picture
from test_story_projects import cli
from test_agent_parity import Base, agent, connected, PID
from sandwich_lettering import draft_store, export_store as xs, raster_errors
from sandwich_studio import approvals, artwork, project_init, upgrade, work_orders, workspace as ws

P = 'PAGE_001'


class Reliability(Base):
    def setUp(self):
        super().setUp(); agent(self.proj, 'lettering.show', page=P); self.ex = self.proj / f'pages/{P}/exports'
    def save(self): return agent(self.proj, 'lettering.save_preview', **self.at())
    def child(self, body):
        """Fault injection inside a real engine process (an engine serves one page per process). Prints JSON lines."""
        pre = ('import json, subprocess, sys\nfrom pathlib import Path\nfrom unittest import mock\nfrom sandwich_lettering import draft_store, export_store as xs, server as ls\n'
               'ls.bind(ls.project_config.resolve_root(sys.argv[1]), "PAGE_001", 0, None); s, hd = ls.state(), ls.head(); ex = Path(sys.argv[1]) / "pages/PAGE_001/exports"\n'
               'def files(d): return {p.name: p.read_bytes() for p in sorted(Path(d).iterdir()) if p.is_file()}\n'
               'def say(**k): print("@" + json.dumps(k))\nreal_run, real_move = subprocess.run, xs.move\n'
               'def raster(cmd): return "raster.cjs" in " ".join(map(str, cmd))\n'
               'def attempt():\n    try: ls.export(s, hd); return None\n    except (OSError, ValueError) as e: return str(e)\n')
        q = subprocess.run([PY, '-c', pre + body, str(self.proj)], cwd=str(PRODUCT), capture_output=True, text=True, encoding='utf-8', timeout=400); self.assertEqual(q.returncode, 0, q.stderr[-800:]); return [json.loads(l[1:]) for l in q.stdout.splitlines() if l.startswith('@')]
    def files(self, d): return {p.name: p.read_bytes() for p in sorted(Path(d).iterdir()) if p.is_file()}
    def ok(self, n=1):
        pg = ws.Workspace(self.proj).page(P); self.assertEqual([r['verified'] for r in pg['saved_revisions']], [True] * n); return pg
    def snapshot(self, name='snap'): s = self.tmp / name; upgrade.snapshot(self.proj, s); return s
    def verify(self, s): return upgrade.verify(self.proj, s)
    def select(self, final=False):
        h = self.at(); w = ws.Workspace(self.proj); A = approvals.Approvals(w); v = A.prepare(P, h['state_hash'], h['revision']); st = A.status(P)
        A.apply(P, {'version_id': v['version_id'], 'approval_revision': st['revision'], 'approval_base_hash': st['hash'], 'confirmation': approvals.APPROVE_PHRASE, 'acknowledge_visual_findings': True}, 'APPROVE', 'HUMAN_UI')  # SIMULATED HUMAN
        if final: st = A.status(P); A.appoint_final(P, {'version_id': st['version_id'], 'approval_event': st['hash'], 'final_revision': 0, 'final_base_hash': None, 'confirmation': approvals.FINAL_PHRASE, 'approver': 'SIMULATED', 'layout_reference': 'L', 'final_qa_reference': 'Q'}, 'HUMAN_UI')
        return {k: v for k, v in content(self.proj).items() if k.startswith(('selected/', 'final/', 'reviews/'))}


class Saves(Reliability):
    def test_first_save_resave_and_no_leftovers(self):
        a = self.save(); before = self.files(self.ex / a['state_hash']); self.ok(); b = self.save(); self.assertEqual(a['state_hash'], b['state_hash']); self.ok()
        after = self.files(self.ex / a['state_hash']); self.assertEqual({k: v for k, v in before.items() if k.endswith(('.png', '.svg'))}, {k: v for k, v in after.items() if k.endswith(('.png', '.svg'))}); self.assertEqual([x.name for x in self.ex.iterdir()], [a['state_hash']])

    def test_a_failure_at_any_point_keeps_the_earlier_preview_byte_for_byte(self):
        h = self.save()['state_hash']; good = self.files(self.ex / h); decided = self.select(True); snap = self.snapshot()
        out = self.child('''
h = hd["hash"]; good = files(ex / h)
def boom(*a, **k): raise OSError(28, "no space")
def half(cmd, *a, **k):
    if raster(cmd): (Path(cmd[2]) / "REVIEW.png").write_bytes(b"\\x89PNG half"); return subprocess.CompletedProcess(cmd, 1, b"", b"Error: out of memory\\n")
    return real_run(cmd, *a, **k)
def lies(cmd, *a, **k):
    q = real_run(cmd, *a, **k)
    if raster(cmd): f = Path(cmd[2]) / "REVIEW.png"; f.write_bytes(f.read_bytes()[:-200])
    return q
def slow(cmd, *a, **k):
    if raster(cmd): raise subprocess.TimeoutExpired(cmd, 1)
    return real_run(cmd, *a, **k)
def second(a, b, *why, **k):
    if ".saving-" in str(a): raise ValueError("PREVIEW_IS_OPEN_ELSEWHERE: simulated")
    return real_move(a, b)
for name, obj, attr, fn in (("renderer fails with half a picture", subprocess, "run", half), ("renderer reports success but the picture is cut off", subprocess, "run", lies), ("renderer times out", subprocess, "run", slow), ("disk full while flushing", xs, "flush", boom),
                            ("the move into place fails", xs, "move", second), ("the staging folder cannot be made", xs, "begin", boom), ("a file cannot be written", Path, "write_text", boom), ("the last check finds it incomplete", xs, "complete", lambda *a: None)):
    with mock.patch.object(obj, attr, fn): e = attempt()
    say(name=name, error=e, same=files(ex / h) == good, left=[x.name for x in ex.iterdir()] == [h])
say(name="then it works", error=attempt(), same=True, left=True)
''')
        self.assertEqual(len(out), 9)
        for x in out[:-1]: self.assertTrue(x['error'] and x['same'] and x['left'], x); self.assertNotIn(str(self.tmp), x['error'])
        self.assertIsNone(out[-1]['error'], out[-1]); self.ok(); self.assertEqual({k: v for k, v in content(self.proj).items() if k.startswith(('selected/', 'final/', 'reviews/'))}, decided); self.assertIn(self.verify(snap)['overall'], ('IDENTICAL', 'EXPECTED_PROJECT_CONTENT_CHANGE'))

    def test_a_crash_during_the_move_is_settled_and_nothing_is_lost(self):
        h = self.save()['state_hash']; good = self.files(self.ex / h); snap = self.snapshot(); w = lambda: ws.Workspace(self.proj).page(P)
        for step in range(4):
            prev, new = self.ex / f'.previous-{h[:16]}-aaaa{step:04d}', self.ex / f'.saving-{h[:16]}-bbbb{step:04d}'; shutil.copytree(self.ex / h, new)
            if step == 0: (new / 'RECEIPT.json').unlink()                      # killed while drawing
            if step in (1, 2): (self.ex / h).rename(prev)                      # killed between the two moves
            if step == 2: shutil.rmtree(new)
            if step == 3: shutil.copytree(self.ex / h, prev); shutil.rmtree(new)  # killed before the earlier one was cleared
            self.assertEqual([(r['state_hash'], r['verified']) for r in w()['saved_revisions']], [(h, True)], step); self.assertEqual(agent(self.proj, 'status')['pages'][0]['saved_previews'], 1)
            self.assertEqual(self.files(self.ex / h), good); self.assertEqual([x.name for x in self.ex.iterdir()], [h], f'settled by the next command, step {step}')
        self.assertEqual(self.verify(snap)['overall'], 'IDENTICAL')

    def test_verify_calls_an_interrupted_save_recoverable_and_not_damage(self):
        h = self.save()['state_hash']; snap = self.snapshot(); shutil.copytree(self.ex / h, self.ex / f'.saving-{h[:16]}-cccc'); v = self.verify(snap); self.assertEqual(v['overall'], 'RECOVERABLE_INCOMPLETE_TRANSACTION', v); self.assertTrue(v['checked'] and v['next_step'] and v['project_is_safe'].startswith('yes'))
        (self.ex / h).rename(self.ex / f'.previous-{h[:16]}-dddd'); v = self.verify(snap); self.assertEqual((v['overall'], v['integrity_failures'], v['problems']), ('RECOVERABLE_INCOMPLETE_TRANSACTION', [], [])); agent(self.proj, 'status'); self.assertEqual(self.verify(snap)['overall'], 'IDENTICAL')
        r = subprocess.run([PY, '-m', 'sandwich_studio', 'upgrade', 'verify', '--project', str(self.proj), '--snapshot', str(snap)], cwd=str(PRODUCT), capture_output=True, text=True); self.assertEqual((r.returncode, json.loads(r.stdout)['overall']), (0, 'IDENTICAL'))

    def test_a_real_kill_during_drawing_leaves_the_earlier_preview_current(self):
        h = self.save()['state_hash']; good = self.files(self.ex / h); q = json.dumps({'binding': binding(self.proj), 'operation': 'EXPORT', 'base_hash': h, 'revision': self.at()['revision']})
        for delay in (0.0, 0.6, 1.4):
            p = subprocess.Popen([PY, '-m', 'sandwich_lettering.agent_ops', '--project', str(self.proj), '--page', P], cwd=str(PRODUCT), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); p.stdin.write(q.encode()); p.stdin.close(); end = time.time() + 90
            while time.time() < end and p.poll() is None and not list(self.ex.glob('.saving-*')): time.sleep(.02)
            time.sleep(delay); subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)] if os.name == 'nt' else ['kill', '-9', str(p.pid)], capture_output=True); p.wait(30); time.sleep(.3)
            self.assertEqual(self.files(xs.locate(self.ex, h)).get('REVIEW.png'), good['REVIEW.png'], delay); pg = ws.Workspace(self.proj).page(P); self.assertEqual([r['verified'] for r in pg['saved_revisions']], [True])
        agent(self.proj, 'status'); self.assertFalse(xs.unfinished(self.ex)); self.ok()

    def test_a_preview_held_open_by_another_program_is_not_lost(self):
        if os.name != 'nt': self.skipTest('Windows')
        h = self.save()['state_hash']
        with open(self.ex / h / 'REVIEW.png', 'rb'): e = self.child('say(e=attempt())')[0]['e']
        if e: self.assertIn('PREVIEW_IS_OPEN_ELSEWHERE', e); self.assertIn('unchanged', e)
        self.ok(); agent(self.proj, 'status'); self.ok()

    def test_a_rotated_picture_never_replaces_a_valid_preview(self):
        from PIL import Image
        h = self.save()['state_hash']; good = self.files(self.ex / h); ex = Image.Exif(); ex[274] = 6; b = io.BytesIO(); Image.new('RGB', (954, 1476), (1, 2, 3)).save(b, 'JPEG', exif=ex); (self.tmp / 'rot.jpg').write_bytes(b.getvalue())
        e = self.child('src = Path(sys.argv[1]) / s["registration"]["source"]["path"]; keep = src.read_bytes(); sc = ls.scene_for(s); src.write_bytes(Path(' + repr(str(self.tmp / 'rot.jpg')) + ').read_bytes())\nwith mock.patch.object(ls, "scene_for", lambda x: sc): e = attempt()\nsrc.write_bytes(keep); say(e=e)')[0]['e']
        self.assertIn('ARTWORK_ROTATED_BY_EXIF', e); self.assertIn('upright', e); self.assertIn('earlier preview are unchanged', e); self.assertNotIn(chr(92), e); self.assertEqual(self.files(self.ex / h), good); self.ok()

    def test_two_writers_and_a_stale_save(self):
        h = self.save()['state_hash']; at = self.at(); b = agent(self.proj, 'lettering.show', page=P)['balloons'][0]
        with draft_store.PageLock(self.proj / 'pages' / P): self.assertIn('PAGE_DRAFT_WRITER_ALREADY_RUNNING', agent(self.proj, 'lettering.save_preview', ok=False, **at))
        agent(self.proj, 'lettering.move', **at, balloon=b['id'], x_pt=b['origin_pt'][0] + 1, y_pt=b['origin_pt'][1]); self.assertIn('STATE_CONFLICT_STALE_WRITE', agent(self.proj, 'lettering.save_preview', ok=False, **at)); self.ok(); self.assertFalse(xs.unfinished(self.ex))
        out = []; t = [threading.Thread(target=lambda: out.append(subprocess.run([PY, '-m', 'sandwich_studio', 'agent', '--started-in', str(self.proj), '--connection', connected(self.proj), 'run', 'lettering.save_preview', f'project_id={PID}', 'instruction=SYNTHETIC', *[f'{k}={v}' for k, v in self.at_now.items()]], cwd=str(PRODUCT), capture_output=True, text=True).returncode)) for _ in range(3)]; self.at_now = self.at(); [x.start() for x in t]; [x.join() for x in t]
        self.assertIn(0, out); self.ok(2); self.assertFalse(xs.unfinished(self.ex))

    def test_the_open_editor_behaves_the_same_after_a_failure(self):
        st = self.studio(); self.assertEqual(st.nav('/human/open-lettering', {'page': P})[0], 200); h = self.save()['state_hash']; good = self.files(self.ex / h); from test_studio import Editor; ed = Editor(st.editor_port); src = self.proj / ed.state()['state']['registration']['source']['path']; keep = src.read_bytes()
        src.write_bytes(b'GIF89a not a picture')
        try: c, r = ed.command({'operation': 'EXPORT'}); self.assertNotEqual(c, 200, r)
        finally: src.write_bytes(keep)
        self.assertEqual(self.files(self.ex / h), good); self.assertEqual(st.http.get('/api/page/' + P)[1]['saved_revisions'][0]['verified'], True); self.assertEqual(ed.command({'operation': 'EXPORT'})[0], 200); self.assertEqual(ed.http.req('GET', f'/export/{h}/REVIEW.png')[1], (self.ex / h / 'REVIEW.png').read_bytes())


class Metadata(Reliability):
    def test_damaged_receipt_or_scene_never_hides_the_project_and_is_never_current(self):
        h = self.save()['state_hash']; d = self.ex / h; snap = self.snapshot(); st = self.studio(); keep = self.files(d)
        for name in ('RECEIPT.json', 'scene.json'):
            for bad in (b'', keep[name][:40], keep[name][:-1], b'\0' * 200, b'[]', b'null', b'{}', b'"x"', b'{"files": 3}', b'\xff\xfe'):
                (d / name).write_bytes(bad); s = agent(self.proj, 'status'); self.assertEqual(s['pages'][0]['saved_previews'], 0, (name, bad[:20])); self.assertEqual(s['pages'][1]['id'], 'PAGE_002'); self.assertEqual([st.http.get(x)[0] for x in ('/api/project', '/api/page/' + P, '/api/start')], [200] * 3); self.assertIn(agent(self.proj, 'page.prepare_review', ok=False, **self.at()).split(':')[0], ('SAVED_PREVIEW_INCOMPLETE', 'EXPORT_HASH_MISMATCH', 'EXPORT_VERSION_MISMATCH'))
                pv = agent(self.proj, 'page.preview', page=P); self.assertEqual(pv['saved'], []); self.assertEqual(agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page=P)['order']['inputs'].__len__(), 1, 'no half preview is handed to an agent'); wid = agent(self.proj, 'workorder.list')[-1]['order']['id']; shutil.rmtree(self.proj / 'work-orders' / wid); shutil.rmtree(self.proj / 'reviews/work-orders' / wid)
                self.assertEqual(self.verify(snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE', 'a committed preview that was damaged is damage')
            (d / name).write_bytes(keep[name])
        self.stop(st); (d / 'RECEIPT.json').write_bytes(b'{'); self.save(); self.ok(); self.assertTrue(list(self.ex.glob('.damaged-*')), 'the damaged one is kept aside for diagnosis')

    def test_half_previews_of_earlier_versions_are_listed_and_never_used(self):
        h = self.at()['state_hash']; d = self.ex / h; d.mkdir(parents=True); (d / 'lettering.svg').write_text('half'); (d / 'REVIEW.png').write_bytes(b'\x89PNG\r\n\x1a\n half'); snap = self.snapshot(); self.assertEqual(self.verify(snap)['overall'], 'IDENTICAL', 'it never counted and did not change'); self.assertTrue(self.verify(snap)['unsettled'])
        pg = ws.Workspace(self.proj).page(P); self.assertEqual((pg['saved_revisions'], len(pg['incomplete_previews'])), ([], 1)); self.assertIn('Your draft is safe', pg['incomplete_previews'][0]['problem']); self.assertIn('SAVE_CHECKPOINT_FIRST', agent(self.proj, 'page.prepare_review', ok=False, **self.at())); self.assertEqual(agent(self.proj, 'page.preview', page=P)['saved'], [])
        self.assertTrue(self.child('with mock.patch.object(subprocess, "run", lambda cmd, *a, **k: subprocess.CompletedProcess(cmd, 1, b"", b"Error: x") if raster(cmd) else real_run(cmd, *a, **k)): e = attempt()\nsay(e=e)')[0]['e'])
        v = self.verify(snap); self.assertEqual((v['overall'], v['integrity_failures'], v['problems']), ('EXPECTED_PROJECT_CONTENT_CHANGE', [], []), 'a refused save over a half preview raises no false alarm (only the agent journal grew)'); self.assertEqual({x['file'].split('/')[1] for x in v['expected_changes']}, {'agent-actions'}); self.save(); self.ok(); self.assertEqual(self.verify(snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE')

    def test_torn_history_head_and_snapshot(self):
        b = agent(self.proj, 'lettering.show', page=P)['balloons'][0]; mv = lambda i: agent(self.proj, 'lettering.move', **self.at(), balloon=b['id'], x_pt=b['origin_pt'][0] + i, y_pt=b['origin_pt'][1]); mv(1); snap = self.snapshot(); d = self.proj / f'pages/{P}/draft'; h0, hist0 = (d / 'head.json').read_bytes(), (d / 'history.jsonl').read_bytes(); mv(2); h1, hist1 = (d / 'head.json').read_bytes(), (d / 'history.jsonl').read_bytes(); entry = json.loads(hist1[len(hist0):])
        step = draft_store.canonical({'head': json.loads(h1), 'entry': entry})
        for head, hist in ((h0, hist0), (h1, hist0), (h1, hist0 + hist1[len(hist0):][:30]), (h1, hist1)):
            (d / 'head.json').write_bytes(head); (d / 'history.jsonl').write_bytes(hist); (d / 'commit.next.json').write_bytes(step)
            v = self.verify(snap); self.assertEqual(v['overall'], 'RECOVERABLE_INCOMPLETE_TRANSACTION', v); self.assertEqual(len(ws.Workspace(self.proj).history(P)), hist.count(b'\n'), 'a torn line is not a record'); agent(self.proj, 'status'); self.assertFalse((d / 'commit.next.json').exists())
            self.assertIn(self.verify(snap)['overall'], ('IDENTICAL', 'EXPECTED_PROJECT_CONTENT_CHANGE')); (d / 'head.json').write_bytes(h1); (d / 'history.jsonl').write_bytes(hist1)
        (d / 'commit.next.json').write_bytes(step[:50]); self.assertEqual(self.verify(snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE', 'a record that cannot be read is never called harmless'); agent(self.proj, 'status'); self.assertTrue(list(d.glob('commit.damaged-*'))); mv(3)
        s = json.loads((d / 'head.json').read_text())['hash']; agent(self.proj, 'lettering.undo', **self.at()); f = d / 'snapshots' / (s + '.json'); good = f.read_bytes(); f.write_bytes(good[:100]); mv(3); self.assertEqual(f.read_bytes(), good, 'a damaged state file is set aside and written again when the same state is saved'); self.assertTrue(list((d / 'snapshots').glob(s + '.damaged-*')))

    def test_one_unreadable_page_never_hides_the_others(self):
        st = self.studio(); f = self.proj / f'pages/{P}/INITIAL_STATE.json'; keep = f.read_bytes(); f.write_bytes(keep[:50]); s = agent(self.proj, 'status'); self.assertEqual([p['id'] for p in s['pages']], [P, 'PAGE_002']); self.assertTrue(s['pages'][0]['problem']); c, j = st.http.get('/api/project'); self.assertEqual(c, 200); self.assertEqual(j['pages'][0]['lettering_state'], 'PAGE_NOT_READABLE'); self.assertEqual(st.http.get('/api/page/PAGE_002')[0], 200); self.assertEqual(st.http.get('/api/start')[0], 200); f.write_bytes(keep); self.assertEqual(st.http.get('/api/project')[1]['pages'][0]['lettering_state'], 'WORKING')

    def test_project_and_characters_change_together_or_not_at_all(self):
        snap = self.snapshot(); real = draft_store.durable; cfg, mas = self.proj / 'sandwich-project.json', self.proj / 'sources/masters/MASTERS.json'
        for fail_at in ('PROJECT_COMMIT.next.json', 'sandwich-project.json', 'MASTERS.json'):
            a, b = cfg.read_bytes(), mas.read_bytes()
            def durable(p, data):
                if Path(p).name == fail_at: raise OSError(5, 'simulated power loss')
                return real(p, data)
            from sandwich_studio import authoring
            w = ws.Workspace(self.proj); m = json.loads(b); cid = 'C_' + fail_at[:4].upper(); m['masters'][cid] = {'name': 'Synthetic', 'role': '', 'description': '', 'assets': []}
            with unittest.mock.patch.object(draft_store, 'durable', durable), self.assertRaises((OSError, ValueError)) as c: project_init.save_config(self.proj, w.config, m)
            self.assertIn('PROJECT_CHANGE_NOT_MADE', str(c.exception)); self.assertEqual(cfg.read_bytes(), a); started = project_init.pending(self.proj)[0] == 'UNDO'; self.assertEqual(started, mas.read_bytes() != b)
            v = self.verify(snap)['overall']; self.assertEqual(v, 'RECOVERABLE_INCOMPLETE_TRANSACTION' if started else 'IDENTICAL'); agent(self.proj, 'status'); self.assertTrue(ws.Workspace(self.proj).masters()['catalog']['current']); self.assertEqual((cfg.read_bytes(), mas.read_bytes()), (a, b)); self.assertIn(self.verify(snap)['overall'], ('IDENTICAL', 'EXPECTED_PROJECT_CONTENT_CHANGE'))
        for bad in ('{"files": {"../../evil.txt": "x"}}', '{"files": {"sandwich-project.json": "1"}}', '1', ''):
            a, b = cfg.read_bytes(), mas.read_bytes(); (self.proj / 'cache' / project_init.COMMIT).write_text(bad); agent(self.proj, 'status'); self.assertEqual((cfg.read_bytes(), mas.read_bytes()), (a, b)); self.assertTrue(list((self.proj / 'cache').glob('PROJECT_COMMIT.set-aside-*'))); [x.unlink() for x in (self.proj / 'cache').glob('PROJECT_COMMIT.set-aside-*')]

    def test_an_old_unfinished_change_never_undoes_newer_work_and_never_hides_tampering(self):
        cfg, mas = self.proj / 'sandwich-project.json', self.proj / 'sources/masters/MASTERS.json'; w = ws.Workspace(self.proj); m = json.loads(mas.read_bytes()); m['masters']['C_ONE'] = {'name': 'One', 'role': '', 'description': '', 'assets': []}; real = Path.unlink
        def held(p, *a, **k):
            if p.name == project_init.COMMIT: raise PermissionError('held')
            return real(p, *a, **k)
        with unittest.mock.patch.object(Path, 'unlink', held): project_init.save_config(self.proj, w.config, m)  # committed; only the record could not be removed
        self.assertEqual(project_init.pending(self.proj)[0], 'DONE'); c = self.proj / 'cache' / project_init.COMMIT; left = c.read_bytes(); agent(self.proj, 'status'); self.assertFalse(c.exists()); self.assertIn('C_ONE', json.loads(mas.read_bytes())['masters']); agent(self.proj, 'character.add', id='C_TWO', name='Two'); c.write_bytes(left); now = cfg.read_bytes(), mas.read_bytes()
        agent(self.proj, 'status'); self.assertEqual((cfg.read_bytes(), mas.read_bytes()), now); self.assertTrue(list((self.proj / 'cache').glob('PROJECT_COMMIT.set-aside-*')))
        snap = self.snapshot(); x = json.loads(now[0]); x['pages'][P]['title'] = 'forged'; cfg.write_text(json.dumps(x)); c.write_bytes(left); self.assertEqual(self.verify(snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE')

    def test_a_torn_history_is_settled_and_a_missing_line_end_loses_nothing(self):
        b = agent(self.proj, 'lettering.show', page=P)['balloons'][0]; mv = lambda i: agent(self.proj, 'lettering.move', **self.at(), balloon=b['id'], x_pt=b['origin_pt'][0] + i, y_pt=b['origin_pt'][1]); mv(1); h = self.proj / f'pages/{P}/draft/history.jsonl'; snap = self.snapshot(); good = h.read_bytes()
        h.write_bytes(good + b'{"base_ha'); self.assertEqual(self.verify(snap)['overall'], 'RECOVERABLE_INCOMPLETE_TRANSACTION'); mv(2); self.assertEqual(len(draft_store.lines(h)), 2); self.assertEqual(self.verify(snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE'); h.write_bytes(h.read_bytes() + b'{"torn'); self.assertEqual(self.verify(snap)['overall'], 'RECOVERABLE_INCOMPLETE_TRANSACTION', 'a torn line after newer work is no damage'); h.write_bytes(h.read_bytes()[:-6]); now = h.read_bytes(); h.write_bytes(now[:-1]); self.assertEqual(len(ws.Workspace(self.proj).history(P)), 2); self.assertTrue(draft_store.aligned(h.parent)); mv(3); self.assertEqual(len(draft_store.lines(h)), 3)

    def test_two_failures_in_a_row_leave_the_project_exactly_as_it_was(self):
        from sandwich_studio import authoring, server
        real = draft_store.durable
        def durable(p, data):
            if Path(p).name == 'sandwich-project.json': raise PermissionError('held')
            return real(p, data)
        w = ws.Workspace(self.proj); before = [(self.proj / x).read_bytes() for x in ('sandwich-project.json', 'sources/masters/MASTERS.json')]; m = json.loads(before[1]); m['masters']['C_NEW'] = {'name': 'N', 'role': '', 'description': '', 'assets': []}
        with unittest.mock.patch.object(draft_store, 'durable', durable), self.assertRaises(ValueError): project_init.save_config(self.proj, w.config, m)
        with authoring.held(self.proj), self.assertRaises(ValueError): authoring.add_page(self.proj, 'PAGE_009', 'T', art='missing.png', from_plan=True)
        agent(self.proj, 'status'); self.assertEqual([(self.proj / x).read_bytes() for x in ('sandwich-project.json', 'sources/masters/MASTERS.json')], before)

    def test_a_waiting_change_is_never_overwritten_by_the_next_one_in_an_open_studio(self):
        if os.name != 'nt': self.skipTest('Windows')
        st = self.studio(); mas = self.proj / 'sources/masters/MASTERS.json'
        before = mas.read_bytes()
        with open(mas, 'rb'):
            for cid in ('C_ONE', 'C_TWO'): e = agent(self.proj, 'character.add', ok=False, id=cid, name='One'); self.assertIn('PROJECT_CHANGE_NOT_MADE', e); self.assertIn('PROJECT_FILE_LOCKED: MASTERS.json', e); self.assertTrue(agent(self.proj, 'status'))
        self.assertEqual(mas.read_bytes(), before); agent(self.proj, 'character.add', id='C_TWO', name='Two'); self.assertNotIn('C_ONE', json.loads(mas.read_bytes())['masters']); self.assertTrue(ws.Workspace(self.proj).masters()['catalog']['current'])
        with open(self.proj / 'sandwich-project.json', 'rb'): self.assertIn('PROJECT_FILE_LOCKED: sandwich-project.json', agent(self.proj, 'character.add', ok=False, id='C_3', name='x'))
        agent(self.proj, 'character.add', id='C_3', name='Three'); self.assertTrue(ws.Workspace(self.proj).masters()['catalog']['current']); self.assertFalse(list((self.proj / 'cache').glob('PROJECT_COMMIT.*')))

    def test_a_file_that_cannot_be_read_for_a_moment_leaves_the_undo_waiting(self):
        w = ws.Workspace(self.proj); m = json.loads((self.proj / 'sources/masters/MASTERS.json').read_bytes()); m['masters']['C_NEW'] = {'name': 'N', 'role': '', 'description': '', 'assets': []}; real, rb = draft_store.durable, Path.read_bytes
        state = {'held': False}
        def durable(p, data):
            if Path(p).name == 'sandwich-project.json': state['held'] = True; raise PermissionError('held')
            return real(p, data)
        def read(p):
            if state['held'] and p.name == 'sandwich-project.json': raise PermissionError('held')
            return rb(p)
        with unittest.mock.patch.object(draft_store, 'durable', durable), unittest.mock.patch.object(Path, 'read_bytes', read), self.assertRaisesRegex(ValueError, 'PROJECT_CHANGE_NOT_MADE: the change was not made and is undone'): project_init.save_config(self.proj, w.config, m)
        self.assertTrue((self.proj / 'cache' / project_init.COMMIT).is_file()); agent(self.proj, 'status'); self.assertTrue(ws.Workspace(self.proj).masters()['catalog']['current']); self.assertNotIn('C_NEW', json.loads((self.proj / 'sources/masters/MASTERS.json').read_bytes())['masters'])

    def test_creator_files_in_an_unused_page_folder_are_not_excused(self):
        d = self.proj / 'pages/PAGE_NOTES'; d.mkdir(); (d / 'mine.txt').write_text('mine'); snap = self.snapshot(); (d / 'mine.txt').write_text('other'); self.assertEqual(self.verify(snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE'); (d / 'mine.txt').unlink(); self.assertEqual(self.verify(snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE')

    def test_a_left_over_page_folder_and_a_forged_decision_step(self):
        d = self.proj / 'pages/PAGE_009'; d.mkdir(); (d / 'INITIAL_STATE.json').write_text('{}'); snap = self.snapshot(); d.rename(self.proj / 'pages/.incomplete-PAGE_009-1'); v = self.verify(snap); self.assertEqual((v['overall'], v['integrity_failures']), ('EXPECTED_PROJECT_CONTENT_CHANGE', [])); shutil.rmtree(self.proj / 'pages/.incomplete-PAGE_009-1')
        self.save(); self.select(); snap = self.snapshot('s2'); img = self.proj / f'selected/{P}.png'; img.write_bytes(img.read_bytes() + b'x'); cur = json.loads((self.proj / f'reviews/{P}/CURRENT.json').read_text()); rec = self.proj / f'selected/{P}_SELECTION_RECORD.md'; up = lambda f: hashlib.sha256(f.read_bytes()).hexdigest().upper()
        (self.proj / f'reviews/{P}/PROJECTION_PENDING.json').write_text(json.dumps({'old_head': {'revision': 0, 'hash': None, 'status': 'NO_DECISIONS', 'version_id': None}, 'new_head': cur, 'backups': {}, 'absent_targets': [f'selected/{P}.png', f'selected/{P}_SELECTION_RECORD.md'], 'target_hashes': {f'selected/{P}.png': up(img), f'selected/{P}_SELECTION_RECORD.md': up(rec)}})); self.assertEqual(self.verify(snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE')

    def test_one_damaged_file_never_takes_down_the_rest(self):
        agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page='PAGE_002'); agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page=P); st = self.studio(); art2 = agent(self.proj, 'page.show', page='PAGE_002')['artwork']['path']
        from urllib.parse import quote
        for rel in (f'pages/{P}/draft/head.json', f'pages/{P}/DIALOGUE_BINDING.json', f'pages/{P}/INITIAL_STATE.json', f'pages/{P}/draft/history.jsonl'):
            f = self.proj / rel; keep = f.read_bytes() if f.is_file() else None; f.write_bytes(b'{"cut' if rel.endswith('json') else b'{"a": 1}' + bytes([10]) + b'{"cut' + bytes([10]))
            try:
                s = agent(self.proj, 'status'); self.assertEqual(len(s['pages']), 2, rel); self.assertNotIn('Unterminated', json.dumps(s)); self.assertEqual([st.http.get(x)[0] for x in ('/api/project', '/api/page/PAGE_002', '/api/work-orders', '/api/story', '/api/start', '/api/decisions', '/api/masters')], [200] * 7, rel); self.assertEqual(st.http.req('GET', '/asset?path=' + quote(art2))[0], 200, rel)
            finally: f.write_bytes(keep) if keep is not None else f.unlink()
        wid = agent(self.proj, 'workorder.list')[0]['order']['id']; f = self.proj / 'reviews/work-orders' / wid / 'WORK_ORDER.json'; keep = f.read_bytes(); f.write_bytes(keep[:30]); self.assertEqual(len(agent(self.proj, 'workorder.list')), 1); self.assertEqual(len(st.http.get('/api/work-orders')[1]['unreadable']), 1); f.write_bytes(keep)

    def test_interrupted_selected_copies_are_recoverable_and_tampering_is_not(self):
        self.save(); h = self.at(); w = ws.Workspace(self.proj); A = approvals.Approvals(w); snap = self.snapshot()
        def stop(where):
            def f(x):
                if x == where: raise KeyboardInterrupt
            return f
        def approve(fault=None):  # SIMULATED HUMAN
            v = A.prepare(P, h['state_hash'], h['revision']); s = A.status(P); return A.apply(P, {'version_id': v['version_id'], 'approval_revision': s['revision'], 'approval_base_hash': s['hash'], 'confirmation': approvals.APPROVE_PHRASE, 'acknowledge_visual_findings': True}, 'APPROVE', 'HUMAN_UI', fault)
        for where in ('after_image', 'after_head'):
            with self.assertRaises(KeyboardInterrupt): approve(stop(where))
            v = self.verify(snap); self.assertEqual((v['overall'], v['integrity_failures'], v['problems']), ('RECOVERABLE_INCOMPLETE_TRANSACTION', [], []), where); img = self.proj / f'selected/{P}.png'; keep = img.read_bytes(); img.write_bytes(keep + b'x'); self.assertEqual(self.verify(snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE', where); img.write_bytes(keep); A.status(P); self.assertEqual(self.verify(snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE', where)

    def test_readers_during_saves_never_see_a_damaged_or_missing_preview(self):
        self.save(); stop, bad, n = threading.Event(), [], [0]
        def read():
            while not stop.is_set():
                try: pg = ws.Workspace(self.proj).page(P)
                except Exception as ex: bad.append(repr(ex)); continue
                n[0] += 1
                if [r['verified'] for r in pg['saved_revisions']] != [True] or pg['incomplete_previews']: bad.append(str((pg['saved_revisions'], pg['incomplete_previews'])))
        t = [threading.Thread(target=read) for _ in range(2)]; [x.start() for x in t]
        try: self.assertEqual([x['e'] for x in self.child('for i in range(6): say(e=attempt())')], [None] * 6)
        finally: stop.set(); [x.join() for x in t]
        self.assertGreater(n[0], 10); self.assertEqual(bad, [])

    def test_a_folder_name_too_long_for_windows_is_refused_before_drawing(self):
        if os.name != 'nt': self.skipTest('Windows')
        with tempfile.TemporaryDirectory() as d:
            e = Path(d) / ('x' * max(1, 170 - len(d))); e.mkdir()
            try: s = xs.begin(e, 'A' * 64); xs.discard(s); self.assertLess(len(str(e / ('A' * 64) / 'COMPOSITE_400DPI.png')), len(str(s / 'COMPOSITE_400DPI.png')), 'whatever can be drawn also fits in its place')
            except ValueError as ex: self.assertIn('TOO_LONG', str(ex)); self.assertIn('unchanged', str(ex))
            self.assertEqual(list(e.iterdir()), [])

    def test_a_submit_interrupted_after_the_result_record_can_be_finished(self):
        o = agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page=P)['order']; O = work_orders.Orders(ws.Workspace(self.proj)); wid = o['id']
        for op, k in (('REVIEW', {}), ('AUTHORIZE', {'confirmation': work_orders.AUTHORIZE_PHRASE})): O.human({'operation': op, 'id': wid, 'order_sha256': o['order_sha256'], **k})  # SIMULATED HUMAN
        O.start(wid); n = self.tmp / 'NOTES.md'; n.write_text('# Notes: SYNTHETIC.')
        with unittest.mock.patch.object(O, '_transition', side_effect=OSError('power')), self.assertRaises(OSError): O.submit(wid, n)
        self.assertEqual(O.state(wid), 'EXECUTING'); O.submit(wid, n); self.assertEqual(O.state(wid), 'RESULT_READY'); O.validate(wid); self.assertEqual(O.state(wid), 'VALIDATED')

    def test_import_log_and_work_order_interruptions(self):
        (self.proj / 'a.png').write_bytes(picture()); agent(self.proj, 'artwork.import', file='a.png'); log = self.proj / 'assets/IMPORTS.jsonl'; log.write_bytes(log.read_bytes() + b'{"at": "to'); (self.proj / 'b.png').write_bytes(picture(color=(1, 1, 1))); agent(self.proj, 'artwork.import', file='b.png'); [json.loads(x) for x in log.read_text(encoding='utf-8').splitlines()]
        o = agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page=P)['order']['id']; self.assertEqual(agent(self.proj, 'workorder.show', id=o)['state'], 'PREPARED'); real = os.replace
        def half(a, b):
            if '.incoming-WO' in str(a) and Path(b).parent.name == 'work-orders' and Path(b).parent.parent.name != 'reviews': raise OSError('simulated')
            return real(a, b)
        with unittest.mock.patch.object(work_orders.os, 'replace', half), self.assertRaises(OSError): work_orders.Orders(ws.Workspace(self.proj)).prepare('PAGE_LETTERING_REVIEW_NOTES', P)
        self.assertEqual(len(agent(self.proj, 'workorder.list')), 1); self.assertTrue(agent(self.proj, 'status')); agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page=P); self.assertEqual(len(agent(self.proj, 'workorder.list')), 2)


class Words(unittest.TestCase):
    def test_reasons_come_from_the_renderer_and_not_from_paths(self):
        r = raster_errors.raster_reason
        self.assertTrue(r(b'Error: ARTWORK_ROTATED_BY_EXIF: use an upright copy\n at x').startswith('ARTWORK_ROTATED_BY_EXIF: the page artwork is stored in a rotated position'))
        for t in (b"Error: C:\\SMART_COMICS\\ART_LAYER_400DPI.png: unable to open for write", b'Error: ART_LAYER_400DPI.png', b'', b'\xff\xfe', b'Error: SOMETHING_ELSE'): self.assertEqual(r(t), 'the picture could not be drawn. Try again; if it happens again, run the doctor.')
    def test_every_explained_result_tells_the_creator_what_to_do(self):
        for k in upgrade.MEANING: e = upgrade.explained(k); self.assertTrue(all(e[x] for x in ('meaning', 'checked', 'project_is_safe', 'recovery_is_possible', 'next_step')), k)


if __name__ == '__main__': unittest.main()
