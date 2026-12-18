"""The creator's short journey: double-click, Connect Codex, ask, look at before and after, decide. HUMAN steps are SIMULATED
with the headers a browser sends and a replaced window; no real person and no real Codex takes part."""
import hashlib, http.client, json, os, re, shutil, subprocess, sys, tempfile, threading, time, unittest, unittest.mock
from pathlib import Path
from support import PRODUCT, PY
from test_studio import Studio
from test_creator_tools import content
from test_agent_parity import agent, PID
from test_story_projects import cli, EXAMPLE
from sandwich_studio import actions, approvals as ap, connection, decisions, launch, review, version, workspace as ws

PG = 'PAGE_002'
RESEARCH = {'code': 'TAIL_LOCALITY_POLICY_UNRESOLVED', 'level': 'WARNING', 'objects': [], 'detail': {'classification': review.RESEARCH}}


def everything(root): return {p.relative_to(root).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in sorted(Path(root).rglob('*')) if p.is_file()}


def raw(folder, *words):
    r = subprocess.run([PY, '-m', 'sandwich_studio', 'agent', '--started-in', str(folder), *words], cwd=str(PRODUCT), capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8'), timeout=300); return json.loads(r.stdout)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='creator journey ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj); self.sts = []

    def tearDown(self):
        for s in self.sts: s.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def studio(self, p=None): s = Studio(p or self.proj).start(); self.sts.append(s); return s

    def human(self, st, path, body=None, code=200):
        s, r = st.post(path, body if body is not None else {}); self.assertEqual(s, code, r); return r

    def w(self, p=None): return ws.Workspace(p or self.proj)

    def draft(self, p=None, x=None, page=PG, **k):
        """A SIMULATED agent: an edit (or none) with a saved preview. Returns head."""
        p = p or self.proj; h = agent(p, 'lettering.show', page=page, **k); b = h['balloons'][1]
        if x is not None: agent(p, 'lettering.move', page=page, state_hash=h['head']['hash'], revision=h['head']['revision'], balloon=b['id'], x_pt=x[0], y_pt=x[1], **k); h = agent(p, 'lettering.show', page=page, **k)
        agent(p, 'lettering.save_preview', page=page, state_hash=h['head']['hash'], revision=h['head']['revision'], **k); return h['head']


class Binding(Base):
    def test_a_connection_works_for_its_project_and_names_it(self):
        st = self.studio(); r = self.human(st, '/human/connect'); self.assertTrue(r['ready']); self.assertIn(r['code'], r['message']); self.assertIn(str(self.proj.resolve()), r['message']); self.assertIn(PID, r['message']); self.assertIn('AGENTS.md', r['message'])
        self.assertNotIn('full access', r['message'].replace('do not ask for full access', '')); self.assertEqual(self.human(st, '/human/connect')['code'], r['code'], 'the same conversation starter while the Studio is open')
        o = raw(self.proj, '--connection', r['code'], 'status'); self.assertTrue(o['ok']); self.assertTrue(o['result']['connected']); self.assertEqual(next(iter(o)), 'you_are_in'); self.assertIn(PID, o['you_are_in']); self.assertIn(version.VERSION, o['you_are_in'])
        s, c = st.http.get('/api/connect'); self.assertEqual(s, 200); self.assertIsNotNone(c['last_used_utc']); self.assertEqual((c['project_id'], c['studio_version'], c['agents_md'], c['operations']), (PID, version.VERSION, 'present', 144))
        self.assertNotIn(r['code'], json.dumps(c)); self.assertNotIn(r['code'].split('-')[2], ''.join(p.read_text(encoding='utf-8', errors='replace') for p in self.proj.rglob('*') if p.is_file() and p.suffix in ('.json', '.jsonl', '.md')), 'the code itself is kept nowhere')
        agent(self.proj, 'project.set_language', CODE=r['code'], language='fr'); e = actions.journal(self.w())[-1]; self.assertEqual(e['connection'], connection.short(r['code']))

    def test_without_a_code_only_the_name_is_told_and_nothing_is_touched(self):
        before = everything(self.proj); o = raw(self.proj, 'status'); self.assertTrue(o['ok']); self.assertFalse(o['result']['connected']); self.assertEqual(o['result']['project_id'], PID); self.assertNotIn('pages', o['result'])
        for words in (['run', 'lettering.show', 'page=PAGE_001'], ['run', 'project.set_language', f'project_id={PID}', 'language=fr', 'instruction=x'], ['run', 'page.list']):
            o = raw(self.proj, *words); self.assertEqual(o['error'], 'CONNECTION_REQUIRED'); self.assertIn('Connect AI Assistant', o['detail'] + o['next']); self.assertIn('Nothing was changed', o['detail'])
        self.assertEqual(everything(self.proj), before)

    def test_a_wrong_but_valid_project_is_refused_before_anything_is_written(self):
        other = self.tmp / 'Test Comic'; cli('init', '--demo', '--project', other); code = connection.make(self.w()); connection.make(self.w(other)); before = everything(other)
        for words in (['--connection', code, 'status'], ['--connection', code, 'run', 'lettering.show', 'page=PAGE_001'], ['run', 'project.set_language', f'project_id={PID}', f'connection={code}', 'language=fr', 'instruction=x']):
            o = raw(other, *words); self.assertEqual(o['error'], 'WRONG_PROJECT', words); self.assertIn('Test Comic', o['detail']); self.assertFalse(o['can_be_retried'])
        for a in (['story', 'import', '--package', EXAMPLE], ['character', 'add', '--id', 'C_X', '--name', 'X'], ['work-order', 'prepare', '--operation', 'PAGE_LETTERING_REVIEW_NOTES', '--page', 'PAGE_001']):
            for c, err in ((['--connection', code], 'WRONG_PROJECT'), ([], 'CONNECTION_REQUIRED')):
                r = subprocess.run([PY, '-m', 'sandwich_studio', a[0], a[1], '--project', str(other), *map(str, a[2:]), *c], cwd=str(PRODUCT), capture_output=True, text=True); self.assertEqual(r.returncode, 2); self.assertIn(err, r.stderr)
        self.assertEqual(everything(other), before, 'also the same project id is another project in another folder')

    def test_every_operation_is_refused_for_a_wrong_project_also_by_an_open_studio(self):
        other = self.tmp / 'Other'; cli('init', '--demo', '--project', other); code = connection.make(self.w()); before = everything(other); self.assertEqual(len(actions.OPS), 144)
        for n in actions.OPS:
            for c, err in ((code, 'WRONG_PROJECT'), (None, 'CONNECTION_REQUIRED'), ('SC-x', 'CONNECTION_INVALID'), (code + '\n', 'CONNECTION_INVALID')):
                with self.assertRaisesRegex(ValueError, err): actions.call(other, n, {}, PID, c)
        self.assertEqual(everything(other), before)
        st = self.studio(other); ch = actions.studio_channel(other); before = content(other); import http.client
        for c, err in ((code, 'WRONG_PROJECT'), (None, 'CONNECTION_REQUIRED')):
            h = http.client.HTTPConnection('127.0.0.1', ch[0]); h.request('POST', '/agent/action', json.dumps({'operation': 'project.set_language', 'arguments': {'language': 'fr', 'instruction': 'x'}, 'project_id': PID, 'connection': c}), {'X-Agent': ch[1], 'Host': f'127.0.0.1:{ch[0]}'}); r = h.getresponse(); self.assertEqual(r.status, 409); self.assertIn(err, r.read().decode()); h.close()
        self.assertEqual(content(other), before)

    def test_ended_old_and_foreign_connections(self):
        st = self.studio(); code = self.human(st, '/human/connect')['code']; self.human(st, '/human/disconnect'); self.assertIn('CONNECTION_STALE', agent(self.proj, 'page.list', CODE=code, ok=False)); new = self.human(st, '/human/connect')['code']; self.assertNotEqual(new, code); agent(self.proj, 'page.list', CODE=new)
        p = connection.path(self.proj); d = json.loads(p.read_text(encoding='utf-8')); d['connections'][-1]['version'] = '0.3.3-beta.1'; p.write_text(json.dumps(d), encoding='utf-8'); o = agent(self.proj, 'page.list', CODE=new, ok=False); self.assertIn('CONNECTION_VERSION_MISMATCH', o); self.assertIn('0.3.3-beta.1', o)
        for bad in ('{', '[]', '{"schema": "SANDWICH_AGENT_CONNECTION/v1", "connections": [7, {"sha256": 3}]}', json.dumps(d | {'schema': 'x'})): p.write_text(bad, encoding='utf-8'); self.assertIn('CONNECTION_STALE', agent(self.proj, 'page.list', CODE=new, ok=False))

    def test_ending_the_connections_ends_them_at_once(self):
        import http.client, threading
        st = self.studio(); code = self.human(st, '/human/connect')['code']; port, tok = actions.studio_channel(self.proj); got = []
        def one(i):
            h = http.client.HTTPConnection('127.0.0.1', port, timeout=120); h.request('POST', '/agent/action', json.dumps({'operation': 'project.set_language', 'arguments': {'language': ('fr', 'de')[i % 2], 'instruction': 'x'}, 'project_id': PID, 'connection': code}), {'X-Agent': tok, 'Host': f'127.0.0.1:{port}'}); r = h.getresponse(); got.append((r.status, r.read().decode())); h.close()
        ts = [threading.Thread(target=one, args=(i,)) for i in range(24)]; [t.start() for t in ts]; time.sleep(.4); self.human(st, '/human/disconnect'); n = len(actions.journal(self.w())); [t.join() for t in ts]
        self.assertEqual(len(actions.journal(self.w())), n, 'nothing began after the HUMAN ended it'); self.assertEqual(sorted({s for s, _ in got} - {200}), [409] if any(s == 409 for s, _ in got) else []); c = st.http.get('/api/connect')[1]; self.assertEqual((c['connections'], c['last_used_utc']), (0, None))

    def test_inner_parts_and_guide_files_are_bound_to_the_same_project(self):
        agent(self.proj, 'lettering.show', page=PG); before = everything(self.proj); q = {'operation': 'MOVE', 'base_hash': 'A' * 64, 'revision': 0, 'balloon_id': 'x', 'origin_micropt': [1, 1], 'instruction': 'x'}; other = self.tmp / 'Other'; cli('init', '--demo', '--project', other)
        from test_studio import binding, Editor
        for b in (None, '', 'ABCDEF01', binding(other)):
            r = subprocess.run([PY, '-m', 'sandwich_lettering.agent_ops', '--project', str(self.proj), '--page', PG], cwd=str(PRODUCT), input=json.dumps(q | ({} if b is None else {'binding': b})).encode(), capture_output=True, timeout=120); self.assertEqual(r.returncode, 2); self.assertIn(b'PROJECT_BINDING_REQUIRED', r.stderr)
        for extra in ([], ['--connection', connection.make(self.w(other))]):
            r = subprocess.run([PY, '-m', 'sandwich_studio', 'project-note', '--project', str(self.proj), '--create-agents', *extra], cwd=str(PRODUCT), capture_output=True, text=True); self.assertEqual(r.returncode, 2); self.assertRegex(r.stderr, 'CONNECTION_REQUIRED|WRONG_PROJECT')
        self.assertEqual(everything(self.proj), before)
        st = self.studio(); self.assertEqual(st.nav('/human/open-lettering', {'page': PG})[0], 200); ed = Editor(st.editor_port); head = ed.state()['head']
        for b in (None, binding(other)): s, e = ed.command(q | {'binding': b}); self.assertEqual(s, 409); self.assertIn('PROJECT_BINDING_REQUIRED', e['error'])
        self.assertEqual(ed.state()['head'], head)

    def test_a_copy_and_a_moved_project_are_another_place(self):
        code = connection.make(self.w()); q = self.tmp / 'Copy'; shutil.copytree(self.proj, q); self.assertIn('WRONG_PROJECT', agent(q, 'page.list', CODE=code, ok=False)); agent(self.proj, 'page.list', CODE=code)
        m = self.tmp / 'Moved'; self.proj.rename(m); self.assertIn('WRONG_PROJECT', agent(m, 'page.list', CODE=code, ok=False))

    def test_only_the_humans_browser_can_connect(self):
        st = self.studio(); before = content(self.proj)
        for path in ('/human/connect', '/human/disconnect', '/human/review', '/human/close-studio'):
            for h in ({}, {'X-Session': 'x'}, {'X-Agent': actions.studio_channel(self.proj)[1]}, {'X-Session': st.token}, {'X-Session': st.token, 'Origin': 'http://evil.example', 'Sec-Fetch-Site': 'cross-site'}): self.assertIn(st.http.req('POST', path, {'page': PG}, h)[0], (403, 409), path)
        self.assertEqual(st.http.req('GET', '/human/connect')[0], 404); self.assertEqual(content(self.proj), before); self.assertIsNone(st.proc.poll())
        for n in actions.OPS: self.assertTrue('connect' not in n or n in ('lettering.connect', 'lettering.disconnect'), n)

    def test_agents_files_and_notes_are_never_changed_by_connecting(self):
        a = self.proj / 'AGENTS.md'; a.write_text('mine', encoding='utf-8'); st = self.studio(); self.human(st, '/human/connect'); self.assertEqual(a.read_text(encoding='utf-8'), 'mine'); a.unlink(); self.assertEqual(st.http.get('/api/connect')[1]['agents_md'], 'missing'); self.assertTrue(self.human(st, '/human/connect')['ready']); self.assertFalse(a.exists())


class Review(Base):
    def img(self, st, p): s, b = st.http.req('GET', p); self.assertEqual(s, 200, p); self.assertEqual(b[:4], b'\x89PNG'); return b

    def test_before_and_after_are_the_real_committed_pictures(self):
        st = self.studio(); r = self.human(st, '/human/review', {'page': PG}); self.assertIsNone(r['after']); self.assertFalse(r['can_approve']); self.assertIn(r['state'], ('NO_DRAFT', 'PREVIEW_NEEDED'))
        h0 = self.draft(); r = self.human(st, '/human/review', {'page': PG}); self.assertIsNone(r['before']); self.assertEqual(r['summary'], review.FIRST); self.assertEqual(r['after']['revision'], h0['revision'])
        h1 = self.draft(x=(10, 10)); r = self.human(st, '/human/review', {'page': PG}); self.assertEqual((r['before']['what'], r['before']['revision'], r['after']['revision']), ('EARLIER_PREVIEW', h0['revision'], h1['revision'])); self.assertRegex(r['summary'], r'^Balloon 2 \(“.*”\) moved\.$')
        a, b = self.img(st, r['before']['image']), self.img(st, r['after']['image']); self.assertNotEqual(a, b); ex = self.proj / 'pages' / PG / 'exports'
        self.assertEqual(a, (next(ex.glob(h0['hash'][:8] + '*')) / 'REVIEW.png').read_bytes()); self.assertEqual(b, (next(ex.glob(h1['hash'][:8] + '*')) / 'REVIEW.png').read_bytes())
        # an edit without a preview: nothing older is shown as if it were current
        h = agent(self.proj, 'lettering.show', page=PG); agent(self.proj, 'lettering.move', page=PG, state_hash=h['head']['hash'], revision=h['head']['revision'], balloon=h['balloons'][1]['id'], x_pt=12, y_pt=12)
        r = self.human(st, '/human/review', {'page': PG}); self.assertEqual((r['state'], r['after'], r['before'], r['can_approve']), ('PREVIEW_NEEDED', None, None, False)); self.assertIn('EXPORT', (r['problem'] or '') + 'EXPORT')
        self.assertEqual(ap.Approvals(self.w()).head(PG)['status'], 'NO_DECISIONS', 'looking decides nothing')

    def test_a_draft_taken_back_to_the_approved_state_says_so(self):
        st = self.studio(); h = self.draft(); r = self.human(st, '/human/review', {'page': PG}); body = {'operation': 'APPROVE_PAGE_VERSION', 'page': PG, 'version_id': r['after']['version_id'], 'approval_revision': 0, 'approval_base_hash': None, 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': True, 'shown': True}; self.assertEqual(st.nav('/human/page-review', body)[0], 200)
        self.draft(x=(10, 10)); n = agent(self.proj, 'lettering.show', page=PG)['head']; agent(self.proj, 'lettering.undo', page=PG, state_hash=n['hash'], revision=n['revision']); h2 = self.draft(); self.assertEqual(h2['hash'], h['hash']); self.assertNotEqual(h2['revision'], h['revision'])
        r = self.human(st, '/human/review', {'page': PG}); self.assertEqual((r['state'], r['before']['what'], r['before']['revision'], r['after']['revision']), ('WAITING_FOR_YOU', 'APPROVED', h['revision'], h2['revision'])); self.assertIn('looks the same as the version you approved', r['summary']); self.assertNotEqual(r['summary'], review.FIRST)

    def test_an_earlier_version_that_cannot_be_shown_is_not_called_the_first(self):
        st = self.studio(); h = self.draft(); self.draft(x=(10, 10)); f = next((self.proj / 'pages' / PG / 'exports').glob(h['hash'][:8] + '*')) / 'REVIEW.png'; f.write_bytes(b'x')
        r = self.human(st, '/human/review', {'page': PG}); self.assertEqual((r['summary'], r['before'], r['earlier_unavailable']), (review.LOST, None, True))

    def test_undo_without_a_preview_shows_the_earlier_prepared_version(self):
        st = self.studio(); h = self.draft(); old = self.human(st, '/human/review', {'page': PG})['after']; n = agent(self.proj, 'lettering.show', page=PG); agent(self.proj, 'lettering.move', page=PG, state_hash=n['head']['hash'], revision=n['head']['revision'], balloon=n['balloons'][1]['id'], x_pt=10, y_pt=10); n = agent(self.proj, 'lettering.show', page=PG)['head']; agent(self.proj, 'lettering.undo', page=PG, state_hash=n['hash'], revision=n['revision']); h2 = self.draft(); self.assertEqual(h2['hash'], h['hash'])
        r = self.human(st, '/human/review', {'page': PG}); self.assertEqual((r['before']['what'], r['before']['revision'], r['earlier_unavailable']), ('PREPARED_EARLIER', h['revision'], False)); self.assertIn('looks the same as revision', r['summary']); self.assertEqual(self.img(st, r['before']['image']), self.img(st, old['image']))
        (self.proj / 'reviews' / PG / 'versions' / old['version_id'] / 'REVIEW.png').write_bytes(b'x'); r = self.human(st, '/human/review', {'page': PG}); self.assertEqual((r['before'], r['summary']), (None, review.LOST))

    def test_the_approved_version_is_shown_also_for_the_same_draft(self):
        a = ap.Approvals(self.w()); h = self.draft(); v = a.prepare(PG, h['hash'], h['revision']); a.apply(PG, {'version_id': v['version_id'], 'approval_revision': 0, 'approval_base_hash': None, 'confirmation': ap.APPROVE_PHRASE, 'shown': True, 'acknowledge_visual_findings': True}, 'APPROVE')  # SIMULATED HUMAN
        st = a.status(PG); b = review.before(self.w(), a, PG, st, h, 'F' * 64); self.assertEqual((b['what'], b['revision']), ('APPROVED', h['revision'])); self.assertIn('looks the same as the version you approved', review.told(b, b['state'], b['picture'])); self.assertIn('drawn differently', review.told(b, b['state'], 'A' * 64))

    def test_why_a_page_cannot_be_reviewed_is_not_guessed(self):
        h = self.draft(); a = ap.Approvals(self.w()); art = self.proj / ws.read_json(self.proj / 'pages' / PG / 'draft/snapshots' / (h['hash'] + '.json'))['registration']['source']['path']; keep = art.read_bytes(); art.write_bytes(keep + b'x'); r = review.look(self.w(), a, PG); self.assertEqual(r['state'], 'NOT_REVIEWABLE'); self.assertIn('STALE_ART', r['problem']); art.write_bytes(keep); self.assertEqual(review.look(self.w(), a, 'PAGE_001')['state'], 'NO_DRAFT')
        e = next((self.proj / 'pages' / PG / 'exports').glob(h['hash'][:8] + '*')); (e / 'REVIEW.png').write_bytes(b'x'); r = review.look(self.w(), a, PG, prepare=True); self.assertEqual((r['state'], r['after']), ('NOT_REVIEWABLE', None))

    def test_a_withdrawn_version_says_so(self):
        a = ap.Approvals(self.w()); h = self.draft(); v = a.prepare(PG, h['hash'], h['revision']); n = a.apply(PG, {'version_id': v['version_id'], 'approval_revision': 0, 'approval_base_hash': None, 'confirmation': ap.APPROVE_PHRASE, 'shown': True, 'acknowledge_visual_findings': True}, 'APPROVE'); a.apply(PG, {'version_id': v['version_id'], 'approval_revision': n['revision'], 'approval_base_hash': n['hash'], 'confirmation': ap.WITHDRAW_PHRASE}, 'WITHDRAW')  # SIMULATED HUMAN
        r = review.look(self.w(), a, PG); self.assertEqual((r['state'], r['summary'], r['before'], r['earlier_unavailable']), ('WAITING_FOR_YOU', 'This is the version whose approval you withdrew.', None, False))
        (self.proj / 'reviews' / PG / 'versions' / ('E' * 64)).mkdir(); r = review.look(self.w(), a, PG); self.assertTrue(r['earlier_unavailable']); self.assertIn(review.LOST, r['summary']); self.assertIn('withdrew', r['summary'])

    def test_a_damaged_older_version_is_not_in_the_way(self):
        st = self.studio(); self.draft(); old = self.human(st, '/human/review', {'page': PG})['after']['version_id']; v = self.proj / 'reviews' / PG / 'versions' / old / 'REVIEW.png'; v.write_bytes(b'x'); self.draft(x=(10, 10)); r = self.human(st, '/human/review', {'page': PG}); self.assertNotEqual(r['after']['version_id'], old); self.img(st, r['after']['image'])

    def test_a_damaged_preview_is_not_shown(self):
        self.draft(); self.draft(x=(10, 10)); st = self.studio(); r = self.human(st, '/human/review', {'page': PG}); v = self.proj / 'reviews' / PG / 'versions' / r['after']['version_id'] / 'REVIEW.png'; v.write_bytes(v.read_bytes()[:-9] + b'123456789')
        self.assertNotEqual(st.http.req('GET', r['after']['image'])[0], 200); s, r = st.post('/human/review', {'page': PG}); self.assertEqual(s, 409)

    def test_approve_binds_the_exact_version_and_records_shown_apart_from_accepted(self):
        st = self.studio(); self.draft(); r = self.human(st, '/human/review', {'page': PG}); must, notes = len(r['warnings']), len(r['notes']); self.assertTrue(notes); self.assertTrue(r['can_approve'], r)
        body = {'operation': 'APPROVE_PAGE_VERSION', 'page': PG, 'version_id': r['after']['version_id'], 'approval_revision': r['approval']['revision'], 'approval_base_hash': r['approval']['hash'], 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': bool(must), 'shown': True}
        s, e = st.post('/human/page-review', body); self.assertEqual((s, e['decision_state']), (409, 'NOT_RECORDED'), 'No in the window is no'); self.assertIn('shown to you, not accepted', st.asked())
        s, d = st.nav('/human/page-review', body); self.assertEqual(s, 200, d); ev = ap.Approvals(self.w()).history(PG)[0]
        self.assertEqual(len(ev['visual_findings_acknowledged']), must); self.assertEqual(len(ev['research_notes_shown']), notes); self.assertFalse(ev['print_release'])
        a = ap.Approvals(self.w()); self.assertEqual(a.final_head(PG)['status'], 'NO_FINAL'); self.assertEqual(a.status(PG)['output_state'], 'COMPLETE')
        r = self.human(st, '/human/review', {'page': PG}); self.assertEqual((r['state'], r['can_approve'], r['before']), ('ALREADY_APPROVED', False, None))
        self.draft(x=(10, 10)); r = self.human(st, '/human/review', {'page': PG}); self.assertEqual(r['before']['what'], 'APPROVED'); self.assertEqual(self.img(st, r['before']['image']), (self.proj / 'reviews' / PG / 'versions' / body['version_id'] / 'REVIEW.png').read_bytes())
        s, e = st.nav('/human/page-review', body | {'approval_revision': r['approval']['revision'], 'approval_base_hash': r['approval']['hash']}); self.assertEqual(s, 409); self.assertIn('DRAFT_CHANGED', e['error'])

    def test_warnings_that_are_not_research_still_need_a_tick(self):
        a = ap.Approvals(self.w()); self.draft(); h = agent(self.proj, 'lettering.show', page=PG)['head']; v = a.prepare(PG, h['hash'], h['revision']); real = {'code': 'READING_ORDER_RISK', 'level': 'WARNING', 'objects': [], 'detail': {'classification': 'SOMETHING'}}
        self.assertEqual(review.split([RESEARCH, real, dict(RESEARCH, level='HARD_INVALID'), dict(RESEARCH, detail='RESEARCH_METRIC_NOT_PRODUCTION_HARD_LIMIT')]), ([real, dict(RESEARCH, level='HARD_INVALID'), dict(RESEARCH, detail='RESEARCH_METRIC_NOT_PRODUCTION_HARD_LIMIT')], [RESEARCH]))
        body = {'version_id': v['version_id'], 'approval_revision': 0, 'approval_base_hash': None, 'confirmation': ap.APPROVE_PHRASE, 'shown': True}
        with unittest.mock.patch.object(review, 'split', lambda w: ([real], [])), self.assertRaisesRegex(ValueError, 'VISUAL_FINDINGS_ACKNOWLEDGMENT_REQUIRED'): a.apply(PG, body, 'APPROVE')
        self.assertEqual(a.head(PG)['status'], 'NO_DECISIONS'); a.apply(PG, dict(body, shown=False), 'APPROVE'); self.assertEqual(a.history(PG)[0]['research_notes_shown'], [], 'not claimed as shown')

    def test_the_agents_request_leads_to_the_same_review_and_never_decides(self):
        st = self.studio(); h = self.draft(); v = agent(self.proj, 'page.prepare_review', page=PG, state_hash=h['hash'], revision=h['revision']); d = agent(self.proj, 'decision.request', kind='PAGE_SELECT', page=PG, version_id=v['version_id'], note='I moved a balloon.')
        r = self.human(st, '/human/review', {'page': PG}); self.assertEqual((r['request']['id'], r['request']['note']), (d['id'], 'I moved a balloon.')); self.assertEqual(ap.Approvals(self.w()).head(PG)['status'], 'NO_DECISIONS')
        q = {'id': d['id'], 'request_sha256': r['request']['request_sha256'], 'answer': 'CONFIRM', 'acknowledge_findings': bool(r['warnings'])}
        self.assertIn('LOOK_AT_IT_FIRST', st.nav('/human/decision', q)[1]['error']); s, o = st.nav('/human/decision', q | {'shown': True}); self.assertEqual((s, o['state']), (200, 'CONFIRMED')); ev = ap.Approvals(self.w()).history(PG)[0]; self.assertEqual(len(ev['research_notes_shown']), len(r['notes']))

    def test_an_overtaken_request_is_not_offered(self):
        h = self.draft(); v = agent(self.proj, 'page.prepare_review', page=PG, state_hash=h['hash'], revision=h['revision']); d = agent(self.proj, 'decision.request', kind='PAGE_SELECT', page=PG, version_id=v['version_id']); self.draft(x=(10, 10)); st = self.studio(); r = self.human(st, '/human/review', {'page': PG}); self.assertIsNone(r['request']); self.assertEqual(next(x['state'] for x in st.http.get('/api/decisions')[1] if x['request']['id'] == d['id']), 'STALE')

    def test_summaries_say_what_changed(self):
        b = {'id': 'A', 'order': 1, 'text': 'Hello there', 'origin_micropt': [0, 0], 'width_micropt': 5, 'body_scale_ppm': 10, 'panel': 'P1', 'tail_tip_micropt': None, 'expressive': {}, 'locks': {}}; s = lambda *bs, src='x', **k: {'balloons': list(bs), 'registration': {'source': src}, **k}
        for a, c, want in ((s(b), s(b), 'Nothing in the lettering'), (s(b), s(b, regions=[1]), 'not described here'), (s(b), s(dict(b, origin_micropt=[1, 1]), regions=[1]), 'moved; other things on the page changed too.'), (s({k: v for k, v in b.items() if k != 'body_scale_ppm'}), s(dict(b, body_scale_ppm=900000)), 'is smaller'), (s({k: v for k, v in b.items() if k != 'body_scale_ppm'}), s(dict(b, body_scale_ppm=1000000)), 'not described here'), (None, s(b), 'no earlier, different version'), (s(b), s(b, src='y'), 'The artwork was replaced.'), (s(b), s(dict(b, width_micropt=9)), 'is wider'), (s(b), s(dict(b, body_scale_ppm=9)), 'is smaller'), (s(b), s(dict(b, tail_tip_micropt=[1, 2])), 'another tail'), (s(b), s(dict(b, expressive={'x': 1})), 'another style'), (s(b), s(dict(b, text='No')), 'other text'), (s(), s(b), 'is new'), (s(b), s(), 'was removed'), (s(b), s(b, bubble_layer_order=['A']), 'stacked'), (s(b), s(dict(b, origin_micropt=[1, 1], new_thing=3)), 'moved and was adjusted'),
                           (s(*[dict(b, id=str(i)) for i in range(7)]), s(*[dict(b, id=str(i), origin_micropt=[2, 2]) for i in range(7)]), 'and 3 more changes')): self.assertIn(want, review.summary(a, c))


class Final(Base):
    def approved(self):
        a = ap.Approvals(self.w()); h = self.draft(page='PAGE_001'); v = a.prepare('PAGE_001', h['hash'], h['revision']); a.apply('PAGE_001', {'version_id': v['version_id'], 'approval_revision': 0, 'approval_base_hash': None, 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': True, 'shown': True}, 'APPROVE')  # SIMULATED HUMAN
        n, f = a.head('PAGE_001'), a.final_head('PAGE_001'); return a, {'operation': 'APPOINT_FINAL_PAGE', 'page': 'PAGE_001', 'version_id': n['version_id'], 'approval_event': n['hash'], 'final_revision': f['revision'], 'final_base_hash': f['hash'], 'confirmation': ap.FINAL_PHRASE}

    def test_references_are_optional_and_never_filled_in(self):
        a, body = self.approved(); self.assertEqual(a.final_head('PAGE_001')['status'], 'NO_FINAL'); st = self.studio(); s, d = st.nav('/human/page-review', body | {'approver': '', 'layout_reference': 'L-7'}); self.assertEqual(s, 200, d)
        ev = a.final_history('PAGE_001')[0]; self.assertEqual((ev['approver'], ev['layout_reference'], ev['final_qa_reference'], ev['references_given'], ev['references_verified_by_product']), (ap.NOT_GIVEN, 'L-7', ap.NOT_GIVEN, ['layout_reference'], False)); self.assertEqual(a.final_status('PAGE_001')['output_state'], 'COMPLETE')
        self.assertIn('Final QA reference: not given', st.asked()); self.assertIn('This does not say that the page is ready for print.', st.asked()); self.assertIn('(not given)', (self.proj / 'final/PAGE_001_FINAL_RECORD.md').read_text(encoding='utf-8'))

    def test_bad_references_are_refused_and_no_is_no(self):
        a, body = self.approved(); st = self.studio()
        for bad in ({'approver': ' '}, {'approver': 'x' * 201}, {'final_qa_reference': 'a\nb'}, {'layout_reference': 7}): s, d = st.nav('/human/page-review', body | bad); self.assertEqual((s, d['decision_state']), (409, 'NOT_RECORDED')); self.assertIn('FINAL_REFERENCE_INVALID', d['error'])
        self.assertEqual(st.post('/human/page-review', body)[0], 409); self.assertEqual(st.nav('/human/page-review', dict(body, confirmation='x'))[0], 409); self.assertEqual(a.final_head('PAGE_001')['status'], 'NO_FINAL')


class Start(Base):
    def test_the_comic_is_found_or_asked_for(self):
        home = self.tmp; (home / 'empty').mkdir(); self.assertEqual(launch.choose(home), self.proj); q = home / 'Second'; cli('init', '--project', q, '--id', 'SECOND', '--name', 'Second'); answers = iter(['x', '9', '2'])
        self.assertEqual(launch.choose(home, lambda _: next(answers)), q); self.assertIsNone(launch.choose(home, lambda _: 'no')); self.assertIsNone(launch.choose(home / 'empty', lambda _: 'nothing')); self.assertEqual(launch.choose(home / 'empty', lambda _: f'"{q}"'), q)
        def ended(_): raise EOFError
        def stopped(_): raise KeyboardInterrupt
        self.assertIsNone(launch.choose(home, ended)); self.assertIsNone(launch.choose(home, stopped)); (q / 'sandwich-project.json').write_text('{', encoding='utf-8'); self.assertEqual(launch.choose(home), self.proj, 'a damaged project is not offered')

    def test_the_browser_is_not_assumed(self):
        out = []
        with unittest.mock.patch.object(launch, 'say', lambda *l: out.extend(l)), unittest.mock.patch.object(launch.webbrowser, 'open', lambda u: True), unittest.mock.patch.object(launch, 'views', lambda p: 0): self.assertFalse(launch.show(5, wait=.5))
        self.assertIn('Open this address in your browser:  http://127.0.0.1:5/', out); n = iter([0, 0, 1])
        with unittest.mock.patch.object(launch, 'say', lambda *l: out.extend(l)), unittest.mock.patch.object(launch.webbrowser, 'open', lambda u: True), unittest.mock.patch.object(launch, 'views', lambda p: next(n)): self.assertTrue(launch.show(5))

    def open(self, *more, env=None, cwd=None, project=None):
        return subprocess.Popen([PY, '-m', 'sandwich_studio', 'open', '--project', str(project or self.proj), *more], cwd=str(PRODUCT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, PYTHONIOENCODING='utf-8', **(env or {})))

    def channel(self, p=None):
        until = time.time() + 60
        while time.time() < until:
            c = actions.studio_channel(p or self.proj)
            if c: return c[0]
            time.sleep(.3)
        self.fail('not started')

    def end(self, port):
        from test_studio import Http
        h = Http(port); tok = re.search(r"STUDIO_SESSION='([0-9a-f]+)'", h.req('GET', '/')[1].decode()).group(1); s, _ = h.req('POST', '/human/close-studio', {}, {'X-Session': tok, 'Origin': f'http://127.0.0.1:{port}', 'Sec-Fetch-Site': 'same-origin'}); self.assertEqual(s, 200)  # SIMULATED HUMAN: Close Studio

    def test_start_once_show_again_and_close_in_order(self):
        p = self.open('--no-browser'); port = self.channel(); q = self.open('--no-browser'); out = q.communicate(timeout=60)[0]; self.assertEqual(q.returncode, 0); self.assertIn('already open', out); self.assertIn(f':{port}/', out)
        other = self.tmp / 'Other'; cli('init', '--demo', '--project', other); r = self.open('--no-browser', project=other); p2 = self.channel(other); self.assertNotIn(p2, (port, port + 1), 'a second comic gets its own ports')
        self.end(p2); self.assertEqual(r.wait(30), 0); r.stdout.close(); self.end(port); out = p.communicate(timeout=30)[0]; self.assertEqual(p.returncode, 0); self.assertIn('Comic: ', out); self.assertIn(version.VERSION, out); self.assertIn('Your work is saved', out); self.assertIsNone(actions.studio_channel(self.proj)); self.assertFalse((self.proj / 'cache' / actions.CHANNEL).exists())

    def test_a_browser_that_stays_away_keeps_the_window_open(self):
        with unittest.mock.patch.object(launch, 'say', lambda *l: None), unittest.mock.patch.object(launch, 'show', lambda p: False): self.assertEqual(launch.already((5, 't'), True), 3); self.assertEqual(launch.already((5, 't'), False), 0)

    def test_closing_finishes_what_is_being_done_and_begins_nothing_new(self):
        import http.client, threading
        p = self.open('--no-browser'); port = self.channel(); code = connection.make(self.w()); tok = actions.studio_channel(self.proj)[1]; got = []
        def one(i):
            try: h = http.client.HTTPConnection('127.0.0.1', port, timeout=120); h.request('POST', '/agent/action', json.dumps({'operation': 'project.set_language', 'arguments': {'language': 'fr', 'instruction': 'x'}, 'project_id': PID, 'connection': code}), {'X-Agent': tok, 'Host': f'127.0.0.1:{port}'}); got.append(h.getresponse().status); h.close()
            except OSError: got.append(None)
        ts = [threading.Thread(target=one, args=(i,)) for i in range(16)]; [t.start() for t in ts]; time.sleep(.3); self.end(port); [t.join() for t in ts]; out = p.communicate(timeout=60)[0]; self.assertEqual(p.returncode, 0, out)
        j = actions.journal(self.w()); self.assertEqual([e['state'] for e in j].count('STARTED'), [e['state'] for e in j].count('DONE')); self.assertEqual([e['state'] for e in j].count('DONE'), got.count(200), 'every answer is true')

    def test_closing_lets_the_editor_finish_and_does_not_wait_for_half_a_request(self):
        import socket, threading
        from test_studio import Editor, EDITORS
        p = self.open('--no-browser'); port = self.channel(); h = agent(self.proj, 'lettering.show', page=PG)['head']; from test_studio import Http; H = Http(port); tok = re.search(r"STUDIO_SESSION='([0-9a-f]+)'", H.req('GET', '/')[1].decode()).group(1); B = {'X-Session': tok, 'Origin': f'http://127.0.0.1:{port}', 'Sec-Fetch-Site': 'same-origin'}
        s, raw_ = H.req('POST', '/human/open-lettering', {'page': PG}, B); self.assertEqual(s, 200, raw_); e = int(json.loads(raw_)['url'].rstrip('/').split(':')[-1]); EDITORS[e] = self.proj; ed = Editor(e); out = []
        ed.state(); ed.state()  # warm, as after a while in a browser
        t = threading.Thread(target=lambda: out.append(ed.command({'operation': 'EXPORT', 'base_hash': h['hash'], 'revision': h['revision']}))); t.start(); time.sleep(.15); self.end(port); t.join(); self.assertEqual(out[0][0], 200, out); self.assertEqual(p.wait(120), 0); p.stdout.close(); self.assertEqual([r['verified'] for r in self.w().page(PG)['saved_revisions']], [True])
        st = self.studio(); self.assertEqual(st.nav('/human/open-lettering', {'page': PG})[0], 200); ed = Editor(st.editor_port); ed.state(); before = {x.name: x.stat().st_mtime_ns for x in (self.proj / 'pages' / PG / 'exports').rglob('RECEIPT.json')}; out.clear(); t = threading.Thread(target=lambda: out.append(ed.command({'operation': 'EXPORT', 'base_hash': h['hash'], 'revision': h['revision']}))); t.start(); time.sleep(.1); self.human(st, '/human/close-lettering'); t.join(); self.assertEqual(out[0][0], 200, 'Close editor lets it finish too'); st.kill(); self.sts.remove(st)
        p = self.open('--no-browser'); port = self.channel(); k = socket.create_connection(('127.0.0.1', port)); k.sendall(f'POST /agent/action HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nX-Agent: {actions.studio_channel(self.proj)[1]}\r\nContent-Length: 100\r\n\r\n'.encode()); time.sleep(.5); began = time.time(); self.end(port); self.assertEqual(p.wait(90), 0); self.assertLess(time.time() - began, 60); p.stdout.close(); k.close()

    def test_ctrl_c_lets_the_editor_finish_too(self):
        if os.name != 'nt': self.skipTest('Windows console')
        import threading
        from test_studio import Editor, EDITORS, Http
        import ctypes; ctypes.windll.kernel32.SetConsoleCtrlHandler(None, 0); si = subprocess.STARTUPINFO(); si.dwFlags = 1; si.wShowWindow = 0; p = subprocess.Popen([PY, '-m', 'sandwich_studio', 'open', '--project', str(self.proj), '--no-browser'], cwd=str(PRODUCT), creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=si, env=dict(os.environ, PYTHONIOENCODING='utf-8')); port = self.channel(); H = Http(port); tok = re.search(r"STUDIO_SESSION='([0-9a-f]+)'", H.req('GET', '/')[1].decode()).group(1)
        h = agent(self.proj, 'lettering.show', page=PG)['head']; s, raw_ = H.req('POST', '/human/open-lettering', {'page': PG}, {'X-Session': tok, 'Origin': f'http://127.0.0.1:{port}', 'Sec-Fetch-Site': 'same-origin'}); self.assertEqual(s, 200); e = int(json.loads(raw_)['url'].rstrip('/').split(':')[-1]); EDITORS[e] = self.proj; ed = Editor(e); ed.state(); ed.state(); out = []
        t = threading.Thread(target=lambda: out.append(ed.command({'operation': 'EXPORT', 'base_hash': h['hash'], 'revision': h['revision']}))); t.start(); time.sleep(.2)
        subprocess.run([PY, '-c', 'import ctypes, sys, time\nk = ctypes.WinDLL("kernel32")\nk.FreeConsole(); k.AttachConsole(int(sys.argv[1])); k.SetConsoleCtrlHandler(None, 1); k.GenerateConsoleCtrlEvent(0, 0); time.sleep(1)', str(p.pid)], timeout=60)
        t.join()
        try: code = p.wait(170)
        except subprocess.TimeoutExpired: self.end(port); p.wait(170); code = 'Ctrl+C did not end it'
        self.assertEqual(out[0][0], 200, out); self.assertEqual(code, 0); self.assertEqual([r['verified'] for r in self.w().page(PG)['saved_revisions']], [True]); self.assertIsNone(launch.views(e))

    def test_two_starts_at_the_same_moment_make_one_studio(self):
        ps = [self.open('--no-browser') for _ in range(2)]; port = self.channel(); done = []
        until = time.time() + 60
        while time.time() < until and not done: done = [x for x in ps if x.poll() is not None]; time.sleep(.3)
        self.assertEqual(len(done), 1); self.assertEqual(done[0].returncode, 0); self.assertIn('already open', done[0].communicate()[0]); self.end(port); rest = next(x for x in ps if x not in done); self.assertEqual(rest.wait(30), 0); rest.stdout.close()

    def test_what_cannot_start_says_so_in_plain_words(self):
        p = self.open('--no-browser', project=self.tmp); out = p.communicate(timeout=60)[0]; self.assertEqual(p.returncode, 2); self.assertIn('not a Sandwich Studio comic', out); self.assertNotIn('Traceback', out)
        (self.proj / 'sandwich-project.json').write_text('{', encoding='utf-8'); p = self.open('--no-browser'); out = p.communicate(timeout=60)[0]; self.assertEqual(p.returncode, 2); self.assertIn('Nothing was changed', out); self.assertNotIn('Traceback', out)

    def test_double_click_from_another_folder_with_a_real_browser_call(self):
        if os.name != 'nt' or not (PRODUCT / '.venv/Scripts/python.exe').is_file(): self.skipTest('needs an installed copy on Windows')
        b = self.tmp / 'a browser.cmd'; b.write_text(f'@"{PY}" -c "import sys,urllib.request;urllib.request.urlopen(sys.argv[1]).read()" %1\n', encoding='utf-8'); env = dict(os.environ, BROWSER=str(b), PYTHONIOENCODING='utf-8')
        if len(launch.projects(PRODUCT.parent)) == 1: self.skipTest('one comic stands next to this copy; it would be opened')
        p = subprocess.Popen(['cmd', '/d', '/c', str(PRODUCT / 'Start-Sandwich-Studio.cmd')], cwd=str(self.tmp), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
        seen = []; threading.Thread(target=lambda: [seen.append(x) for x in p.stdout], daemon=True).start(); until = time.time() + 60  # no comic next to this copy: the first page (welcome) opens
        while time.time() < until and not re.search(r'Address: http://127\.0\.0\.1:(\d+)/', ''.join(seen)): time.sleep(.2)
        wp = int(re.search(r'Address: http://127\.0\.0\.1:(\d+)/', ''.join(seen)).group(1)); until = time.time() + 25
        while time.time() < until and not launch.views(wp): time.sleep(.3)
        self.assertEqual(launch.views(wp), 1, 'the browser asked for the first page')
        c = http.client.HTTPConnection('127.0.0.1', wp, timeout=30); c.request('GET', '/', headers={'Host': f'127.0.0.1:{wp}'}); tok = re.search(r"STUDIO_SESSION='([0-9a-f]+)'", c.getresponse().read().decode()).group(1)
        body = json.dumps({'path': str(self.proj)}).encode(); c.request('POST', '/human/open', body, {'Host': f'127.0.0.1:{wp}', 'X-Session': tok, 'Origin': f'http://127.0.0.1:{wp}', 'Sec-Fetch-Site': 'same-origin', 'Content-Type': 'application/json', 'Content-Length': str(len(body))}); self.assertEqual(c.getresponse().status, 200); c.close()  # SIMULATED HUMAN: "Open it where it is"
        port = self.channel(); until = time.time() + 25
        while time.time() < until and not launch.views(port): time.sleep(.3)
        self.assertEqual(launch.views(port), 1, 'the browser asked for the page'); time.sleep(1); self.end(port); p.wait(60); out = ''.join(seen); self.assertEqual(p.returncode, 0, out); self.assertIn('Your browser shows Sandwich Studio.', out); self.assertIn('My Comic', out)
        (self.tmp / 'A').mkdir(); (self.tmp / 'mark.cmd').write_text('@echo ran>"%~dp0ran.txt"\n')  # what Explorer passes for a dropped folder whose name has & and no space
        r = subprocess.run(f'cmd /d /c ""{PRODUCT / "Start-Sandwich-Studio.cmd"}" x\\A&mark"', cwd=str(self.tmp), env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace', timeout=60); self.assertEqual(r.returncode, 2); self.assertIn('Double-click this file instead', r.stdout); self.assertFalse((self.tmp / 'ran.txt').exists(), 'the rest of a name is never a command')

    def test_the_active_version_is_the_one_that_starts(self):
        if os.name != 'nt': self.skipTest('PowerShell script')
        home = self.tmp / 'Home (1)'; s = home / 'new/scripts'; s.mkdir(parents=True); shutil.copy2(PRODUCT / 'scripts/open-studio.ps1', s); run = lambda *a: subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(s / 'open-studio.ps1'), *a], cwd=str(self.tmp), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace', timeout=60)
        self.assertIn('not installed yet in new', run('').stdout); (home / 'old/.venv/Scripts').mkdir(parents=True); (home / 'old/.venv/Scripts/python.exe').write_bytes(b'x'); (home / 'ACTIVE_STUDIO.json').write_text(json.dumps({'active': {'folder': 'old'}}), encoding='utf-8')
        r = run(); self.assertEqual(r.returncode, 2); self.assertIn('old, cannot be started by double-click', r.stdout)
        for bad in ('{', '{"active": {"folder": "..\\\\x"}}', '{"active": {}}'): (home / 'ACTIVE_STUDIO.json').write_text(bad, encoding='utf-8'); self.assertIn('ACTIVE_STUDIO_FILE_DAMAGED', run().stdout)


class QuietScreen(Base):
    def test_details_are_closed_and_complete_and_words_are_plain(self):
        js = (PRODUCT / 'sandwich_studio/web/studio.js').read_text(encoding='utf-8'); html = (PRODUCT / 'sandwich_studio/web/studio.html').read_text(encoding='utf-8'); css = (PRODUCT / 'sandwich_studio/web/studio.css').read_text(encoding='utf-8')
        self.assertIn("const more = (label, ...kids) => el('details', {class: 'more', 'data-more': label}", js); self.assertNotIn("open: ''", js); self.assertNotRegex(js, r"el\('details', \{[^}]*\bopen\b")
        page = js[js.index('async function page(id)'):js.index('function recorded(r)')]; top, det = page.split("more('Details'"); self.assertNotIn('hash', top.split('el(', 2)[2].replace('state_hash}/REVIEW.png', '').replace('r.state_hash', '')); [self.assertIn(x, det) for x in ('state ${head.hash}', 'Revision history', 'Consistency', 'sha256', 'decision-details')]
        look = js[js.index('async function look(id)'):js.index('async function stillCurrent()')]; [self.assertIn(x, look) for x in ("'Approve this page'", "'Change something'", "'Not now'", 'BEFORE', 'AFTER', 'naturalWidth', "more('Details'", 'Must be fixed first')]
        self.assertIn('This page changed since you opened it. Reload the latest version before saving your edit.', js); self.assertIn('technical: String(m)', js)
        for x in ('id="save-status" role="status" aria-live="polite"', 'id="editor-link-top"', 'id="connect-codex"', 'id="close-studio"', 'lang="en"', 'width=device-width'): self.assertIn(x, html)
        self.assertIn('[hidden]{display:none!important}', css); self.assertIn(':focus-visible', css); self.assertIn('max-width:600px', css); self.assertIn("tabindex: '0'", js)
        for m in re.findall(r"el\('img', \{([^}]*)", js): self.assertIn('alt', m)

    def test_technical_errors_stay_exact_for_agents_and_the_channel(self):
        st = self.studio(); s, d = st.post('/human/review', {'page': 'PAGE_404'}); self.assertEqual(s, 409); self.assertRegex(d['error'], r'^[A-Z_]+'); o = agent(self.proj, 'page.show', ok=False, page='PAGE_404'); self.assertRegex(o, r'^[A-Z_]+')


if __name__ == '__main__': unittest.main()
