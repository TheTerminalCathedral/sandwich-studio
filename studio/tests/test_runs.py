"""WP06 (P0): production runs and attempts (docs/RUNS.md), and artwork successors for an agent's replacement under a
HUMAN authorization (docs/SUCCESSORS.md). Synthetic data only. Runs are never overwritten, a new attempt is added
beside the old ones, imported runs are read-only history and keep their hashes."""
import hashlib, json, shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli, PID, picture
from test_documents import appoint
from sandwich_studio import runs as rm, workspace as ws, work_orders as wo, actions
from sandwich_lettering import dialogue_extensions as dx

P = 'PAGE_001'
def H(b): return hashlib.sha256(b).hexdigest().upper()


def package(dest, runs, page=P):
    dest = Path(dest); man = {'schema': rm.PACKAGE_SCHEMA, 'source': {'label': 'Synthetic older tool', 'tool': 'test fixture'}, 'page': page, 'runs': []}
    for label, attempts in runs:
        r = {'label': label, 'attempts': []}
        for k, files in enumerate(attempts):
            a = {'label': f'try {k + 1}', 'files': []}
            for role, name, data in files:
                f = f'files/{label}/{k}/{name}'; (dest / f).parent.mkdir(parents=True, exist_ok=True); (dest / f).write_bytes(data); a['files'].append({'file': f, 'sha256': H(data), 'role': role})
            r['attempts'].append(a)
        man['runs'].append(r)
    (dest / rm.MANIFEST).write_text(json.dumps(man, indent=1), encoding='utf-8'); return dest


class Runs(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='runs ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj); agent(self.proj, 'lettering.show', page=P)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def order(self):
        """A work order for the page, authorized by the SIMULATED HUMAN, executed and submitted by the agent."""
        wid = agent(self.proj, 'workorder.prepare', operation='ARTWORK_CANDIDATE_FOR_PAGE', page=P, note='a new artwork')['order']['id']
        O = wo.Orders(ws.Workspace(self.proj)); o = O.order(wid)
        for op, k in (('REVIEW', {}), ('AUTHORIZE', {'confirmation': wo.AUTHORIZE_PHRASE})): O.human({'operation': op, 'id': wid, 'order_sha256': o['order_sha256'], **k})  # SIMULATED HUMAN
        agent(self.proj, 'workorder.start', id=wid); out = self.proj / 'cache/agent-results' / wid; out.mkdir(parents=True, exist_ok=True); (out / 'art.png').write_bytes(picture())
        agent(self.proj, 'workorder.submit', id=wid, result=out); agent(self.proj, 'workorder.validate', id=wid); return wid

    def test_attempts_are_added_beside_each_other_and_never_overwritten(self):
        page_files = sorted(p.name for p in (self.proj / f'pages/{P}').iterdir())
        run = agent(self.proj, 'run.create', page=P, label='page 1 art', purpose='synthetic')['run_id']
        w1, w2 = self.order(), self.order()
        a1 = agent(self.proj, 'run.add_attempt', page=P, run=run, work_order=w1); a2 = agent(self.proj, 'run.add_attempt', page=P, run=run, work_order=w2, note='second try')
        self.assertEqual((a1['attempt'], a2['attempt']), (1, 2))
        self.assertIn('WORK_ORDER_ALREADY_IN_THIS_RUN', agent(self.proj, 'run.add_attempt', ok=False, page=P, run=run, work_order=w1))
        self.assertEqual(sorted(p.name for p in (self.proj / f'pages/{P}').iterdir()), page_files, 'archiving changes no page')
        s = agent(self.proj, 'run.show', page=P, run=run); self.assertEqual(s['problems'], []); self.assertEqual([a['n'] for a in s['attempts']], [1, 2])
        self.assertEqual(s['attempts'][1]['previous'], s['attempts'][0]['attempt_sha256'], 'each attempt names the one before it')
        roles = {f['role'] for f in s['attempts'][0]['files']}; self.assertEqual(roles, {'WORK_ORDER', 'RECEIPT', 'ART'})
        ev = next(f for f in s['attempts'][0]['files'] if f['file'] == 'work-order/events/0001.json')
        self.assertEqual(ev['sha256'], H((self.proj / 'reviews/work-orders' / w1 / 'events/0001.json').read_bytes()), 'the journal\'s own files, byte for byte')
        p2 = self.proj / 'sources/runs' / P / run / 'attempts/0002/ATTEMPT.json'; good = p2.read_bytes(); a = json.loads(good); a['files'][0]['role'] = 'HUMAN_APPROVAL'; p2.write_text(json.dumps(a), encoding='utf-8')
        self.assertTrue(any('ATTEMPT_DOES_NOT_FIT_ITS_RUN' in p for p in agent(self.proj, 'run.show', page=P, run=run)['problems']), 'a HUMAN approval put into a Studio attempt is found'); p2.write_bytes(good)
        art = next(f for f in s['attempts'][0]['files'] if f['role'] == 'ART'); d = self.proj / 'sources/runs' / P / run / 'attempts/0001/files'
        self.assertEqual(H((d / art['file']).read_bytes()), art['sha256'])
        (d / art['file']).write_bytes(b'changed'); self.assertTrue(any('ATTEMPT_FILE_CHANGED' in p for p in agent(self.proj, 'run.show', page=P, run=run)['problems']), 'a change is found')
        self.assertIn('RUN_DAMAGED', agent(self.proj, 'run.add_attempt', ok=False, page=P, run=run, work_order=self.order()), 'nothing is added to a damaged run')

    def test_an_imported_run_keeps_its_hashes_and_is_read_only(self):
        art1, art2, qa, ok = picture(color=(10, 20, 30)), picture(color=(30, 20, 10)), b'QA: tail too long\n', b'HUMAN: approved try 2 (synthetic)\n'
        pk = package(self.tmp / 'pkg', [('legacy run', [[('ART', 'a.png', art1), ('QA', 'qa.md', qa)], [('ART', 'a.png', art2), ('HUMAN_APPROVAL', 'ok.md', ok)]])])
        self.assertEqual(agent(self.proj, 'run.import_check', package=pk)['runs'], [{'label': 'legacy run', 'attempts': 2, 'files': 4}])
        r = agent(self.proj, 'run.import', package=pk); rid = r['runs'][0]['run_id']
        w = ws.Workspace(self.proj); from sandwich_studio import decisions, approvals
        self.assertEqual(decisions.Decisions(w, approvals.Approvals(w)).list(), [], 'an imported HUMAN approval document is no Studio decision')
        s = agent(self.proj, 'run.show', page=P, run=rid); self.assertTrue(s['read_only']); self.assertEqual(s['problems'], [])
        got = {(a['n'], f['role']): f['sha256'] for a in s['attempts'] for f in a['files']}
        self.assertEqual(got, {(1, 'ART'): H(art1), (1, 'QA'): H(qa), (2, 'ART'): H(art2), (2, 'HUMAN_APPROVAL'): H(ok)}, 'import keeps the hashes')
        self.assertIn('RUN_IS_IMPORTED_HISTORY', agent(self.proj, 'run.add_attempt', ok=False, page=P, run=rid, work_order=self.order()))
        self.assertEqual(agent(self.proj, 'run.import', package=pk)['runs'][0].get('skipped'), 'already imported')
        self.assertEqual(len(agent(self.proj, 'run.list', page=P)['runs']), 1)
        self.assertEqual(s['run']['import']['imported_by'], 'AGENT', 'who imported it is kept')
        bad = package(self.tmp / 'bad', [('x', [[('VERDICT', 'a.png', art1)]])]); self.assertIn('ATTEMPT_ROLE_INVALID', agent(self.proj, 'run.import_check', ok=False, package=bad))
        dup = package(self.tmp / 'dup', [('y', [[('ART', 'a.png', art1)]])]); m = json.loads((dup / rm.MANIFEST).read_text(encoding='utf-8'))
        m['runs'][0]['attempts'][0]['files'].append(dict(m['runs'][0]['attempts'][0]['files'][0], name='a.png')); (dup / rm.MANIFEST).write_text(json.dumps(m), encoding='utf-8')
        self.assertIn('ATTEMPT_FILE_NAME_INVALID', agent(self.proj, 'run.import_check', ok=False, package=dup), 'what would fail on import fails the check')
        self.assertEqual([x for x in decisions.Decisions(w, approvals.Approvals(w)).list() if x['outcome'] is not None], [], 'no imported record became a confirmed Studio decision')

    def test_an_agent_replacement_under_a_human_authorization_writes_the_successor(self):
        old = ws.Workspace(self.proj).current_source(P)
        f = self.tmp / 'new.png'; f.write_bytes(picture()); c = agent(self.proj, 'artwork.import', file=f)['path']; new = H((self.proj / c).read_bytes())
        o = self.tmp / 'order.md'; o.write_text(f'The HUMAN authorizes Codex to replace the artwork of {P}: {old["sha256"][:12]} becomes {new[:12]}.\n', encoding='utf-8')
        agent(self.proj, 'document.create', document='ORDER_2', type='NOTE', title='HUMAN order'); v = agent(self.proj, 'document.add_version', document='ORDER_2', file=o, label='order')['version_id']
        p = agent(self.proj, 'artwork.preview_replacement', page=P, candidate=c); args = dict(page=P, candidate=c, state_hash=p['head'], revision=p['revision'], preview_digest=p['preview_digest'])
        self.assertIn('AUTHORIZATION_NOT_APPOINTED_BY_THE_HUMAN', agent(self.proj, 'artwork.replace', ok=False, authorization='ORDER_2', **args), 'an authorization that does not hold refuses the replacement')
        o.write_text(f'The HUMAN authorizes Codex to replace the artwork of {P}: {new[:12]} becomes {old["sha256"][:12]}.\n', encoding='utf-8'); rv = agent(self.proj, 'document.add_version', document='ORDER_2', file=o, label='reversed')['version_id']; appoint(self.proj, 'ORDER_2', rv)
        self.assertIn('before the new one', agent(self.proj, 'artwork.replace', ok=False, authorization='ORDER_2', **args), 'an order for the other direction does not authorize this one')
        appoint(self.proj, 'ORDER_2', v); r = agent(self.proj, 'artwork.replace', authorization='ORDER_2', **args)
        rec = json.loads((self.proj / r['artwork_successor']['path']).read_bytes())
        self.assertEqual((rec['parent_source_sha256'], rec['new_source']['sha256'], rec['acceptance_document']['document']), (old['sha256'], new, 'ORDER_2'))
        self.assertEqual(H((self.proj / rec['human_acceptance']['path']).read_bytes()), rec['human_acceptance']['sha256'], 'the HUMAN authorization is the acceptance')
        ex = json.loads((self.proj / rec['evidence'][1]['path']).read_bytes()); self.assertEqual((ex['actor'], ex['carried_out_by']), ('AGENT', 'AGENT'), 'the agent is recorded as the one who carried it out')
        st = ws.Workspace(self.proj); s = st._snapshot(st.page_dir(P), ws.read_json(st.page_dir(P) / 'draft/head.json')['hash']); dx.successor(dict(s, art_rebind_authority=r['artwork_successor']), self.proj)

    def test_catalog(self):
        ops = actions.catalog()['operations']
        self.assertEqual({k: ops[k]['class'] for k in ('run.list', 'run.show', 'run.create', 'run.add_attempt', 'run.import_check', 'run.import')},
                         {'run.list': 'READ', 'run.show': 'READ', 'run.create': 'EDIT_DRAFT', 'run.add_attempt': 'EDIT_DRAFT', 'run.import_check': 'READ', 'run.import': 'IMPORT_SOURCE'})


if __name__ == '__main__': unittest.main()
