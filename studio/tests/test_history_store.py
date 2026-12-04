"""WP01: the native historical evidence and provenance store (docs/HISTORY-STORE.md). Synthetic data only: the history
is made up here, in the shapes an older tool leaves behind (hash-named approval events, version manifests, selection
and FINAL records, masters with roles, document versions, draft histories). Nothing in it is a Studio decision."""
import hashlib, json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path
from unittest import mock
from support import PRODUCT, PY
from sandwich_studio import project_init, history, import_contract as ic, workspace as ws, approvals, feedback, actions, doctor, backup

def H(b): return hashlib.sha256(b).hexdigest().upper()
def jb(v): return (json.dumps(v, indent=1, ensure_ascii=False) + '\n').encode('utf-8')
def tree(root): return {p.relative_to(root).as_posix(): H(p.read_bytes()) for p in Path(root).rglob('*') if p.is_file() and 'cache' not in p.relative_to(root).parts}


class HPkg:
    """A synthetic history package."""
    def __init__(self, dest):
        self.dir = Path(dest); self.evidence, self.history, self.chains, self.drafts = [], [], [], []; self.extra = {}

    def file(self, eid, data, recorded=None, convention='RAW_BYTES', historical=None, declared=None):
        name = f'files/{eid}{Path(recorded).suffix if recorded else ".json"}'; p = self.dir / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
        e = {'id': eid, 'file': name, 'sha256': declared or H(data), 'hash_convention': convention}
        if recorded: e['recorded_path'] = recorded
        if historical is not None: e['historical'] = historical
        self.evidence.append(e); return eid

    def chain(self, cid, subject, labels=('IN_REVIEW', 'HUMAN_REVIEW_APPROVED', 'HUMAN_REVIEW_APPROVED'), head=True, tamper=None):
        prev, ids, events = None, [], []
        for n, label in enumerate(labels, 1):
            b = jb({'revision': n, 'previous': prev, 'status': label, 'actor': 'SYNTHETIC'}); events.append(b); h = H(b)
            stored = tamper(n, b) if tamper else b
            ids.append(self.file(f'{cid}_E{n}', stored, recorded=f'approvals/{subject}/events/{h}.json')); prev = h
        c = {'id': cid, 'subject': {'type': 'PAGE', 'id': subject}, 'events': ids}
        if head: c['head'] = self.file(f'{cid}_HEAD', jb({'hash': prev, 'revision': len(labels)}))
        self.chains.append(c); return c

    def write(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        m = {'schema': history.PACKAGE_SCHEMA, 'source': {'label': 'Synthetic older tool', 'tool': 'test fixture'}}
        for k, v in (('evidence', self.evidence), ('history', self.history), ('chains', self.chains), ('draft_histories', self.drafts)):
            if v: m[k] = v
        m.update(self.extra); (self.dir / history.MANIFEST).write_bytes(jb(m)); return self.dir


def entry(i, kind, subjects, label, authority='HISTORICAL', evidence_status='UNVERIFIED', **kw):
    e = {'id': i, 'kind': kind, 'subjects': [{'type': t, 'id': s} for t, s in subjects], 'historical_label': label, 'authority_status': authority, 'evidence_status': evidence_status}
    e.update(kw); return e


class HistoryStore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp(prefix='studio history store '))

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.base, ignore_errors=True)

    def setUp(self): self.tmp = Path(tempfile.mkdtemp(prefix='case ', dir=self.base)); self.n = 0

    def project(self):
        self.n += 1; root, _ = project_init.skeleton(self.tmp / f'comic {self.n}', 'HISTORY_COMIC', 'History comic'); return root

    def pkg(self, name='package'): return HPkg(self.tmp / name)

    def imp(self, root, folder):
        """One import as one command: the writer lease is given back afterwards (a command's process would end)."""
        from sandwich_studio import server
        try: return history.import_history(root, folder)
        finally:
            if server.LEASE is not None: server.LEASE.close(); server.LEASE = None

    def refused(self, folder, code):
        with self.assertRaisesRegex(ValueError, code): history.validate(folder)

    def full(self, name='full'):
        """A package with the shapes the store must carry."""
        k = self.pkg(name); c = k.chain('PAGE_1_APPROVALS', 'PAGE_001')
        png = b'\x89PNG synthetic composite'; k.file('V1_COMPOSITE', png, recorded='approvals/PAGE_001/versions/V1/COMPOSITE.png')
        k.file('V1_VERSION', jb({'files': {'COMPOSITE.png': H(png), 'state.json': 'A' * 64}}), recorded='approvals/PAGE_001/versions/V1/VERSION.json')
        c['versions'] = [{'version': 'V1_VERSION', 'files': {'COMPOSITE.png': 'V1_COMPOSITE'}}]
        k.file('SEL', b'# Selection record (synthetic)\n', recorded='selected/PAGE_001_SELECTION.md'); k.file('FIN', b'# FINAL record (synthetic)\n', recorded='final/PAGE_001_FINAL.md')
        k.history += [entry('SEL_P1', 'SELECTION_RECORD', [('PAGE', 'PAGE_001')], 'HUMAN_REVIEW_APPROVED (SELECTED)', 'CURRENT_PER_HUMAN_DECISION', 'VERIFIED', evidence=['SEL'], decision_ref='D-1 (synthetic)'),
                      entry('FIN_P1', 'FINAL_RECORD', [('PAGE', 'PAGE_001')], 'FINAL_APPROVED', 'SUPERSEDED_PER_HUMAN_DECISION', 'VERIFIED', evidence=['FIN'], decision_ref='D-3 (synthetic)',
                            relations=[{'type': 'SUPERSEDED_BY', 'target': 'SEL_P1'}], note='Superseded by a later HUMAN decision; no withdrawal record exists, and none is made.'),
                      entry('ANNA_ID', 'MASTER_APPOINTMENT', [('CHARACTER', 'ANNA')], 'identity master', 'CURRENT_PER_HUMAN_DECISION', role='IDENTITY', decision_ref='D-4'),
                      entry('ANNA_DESIGN', 'MASTER_APPOINTMENT', [('CHARACTER', 'ANNA')], 'design master', 'CURRENT_PER_HUMAN_DECISION', role='DESIGN', decision_ref='D-4'),
                      entry('DUO_DESIGN', 'MASTER_APPOINTMENT', [('CHARACTER', 'BOB'), ('CHARACTER', 'LEO')], 'shared design master', 'CURRENT_PER_HUMAN_DECISION', role='DESIGN', decision_ref='D-4')]
        crlf, lf = b'Scene one.\r\nScene two.\r\n', b'Scene one.\nScene two.\n'
        k.file('SCRIPT_V2_CRLF', crlf, recorded='scripts/SCRIPT_v2.md', convention='LEGACY_RAW_CRLF_UTF8_V0', historical=True, declared=H(crlf))
        k.file('SCRIPT_V2_LF', lf, recorded='scripts/SCRIPT_v2.md', convention='CANONICAL_LF_UTF8_V1', declared=H(lf))
        k.history += [entry('SCRIPT_V1', 'DOCUMENT_VERSION', [('DOCUMENT', 'SCRIPT')], 'v1', relations=[{'type': 'PREDECESSOR_OF', 'target': 'SCRIPT_V2_MAIN'}]),
                      entry('SCRIPT_V2_MAIN', 'DOCUMENT_VERSION', [('DOCUMENT', 'SCRIPT')], 'v2 (main)', 'CURRENT_PER_HUMAN_DECISION', 'VERIFIED', evidence=['SCRIPT_V2_LF', 'SCRIPT_V2_CRLF'], decision_ref='D-5'),
                      entry('SCRIPT_V2_BRANCH', 'DOCUMENT_VERSION', [('DOCUMENT', 'SCRIPT')], 'v2 (branch)', 'HISTORICAL', 'VERIFIED', evidence=['SCRIPT_V2_CRLF'],
                            relations=[{'type': 'PARALLEL_SUCCESSOR_OF', 'target': 'SCRIPT_V1'}, {'type': 'SAME_CONTENT_AS', 'target': 'SCRIPT_V2_MAIN'}]),
                      entry('MAP_LABELS', 'MAPPING_VERSION', [('MAPPING', 'SCENE_MAP')], 'file says PROPOSED; manifest says CURRENT', 'UNRESOLVED', 'CONFLICTING')]
        return k

    # ---- the import ------------------------------------------------------------------------------------------------
    def test_history_is_kept_as_evidence_verified_and_decides_nothing(self):
        k = self.full(); folder = k.write(); pkg_before = tree(folder); root = self.project(); before = tree(root)
        r = self.imp(root, folder)
        self.assertEqual(tree(folder), pkg_before, 'the package is only read')
        self.assertEqual((r['chains'], r['history'], r['creates_studio_decisions']), (1, 9, False))
        rec = json.loads((root / r['record']).read_text(encoding='utf-8'))
        self.assertEqual((rec['schema'], rec['creates_studio_decisions'], rec['label']), (history.RECORD_SCHEMA, False, history.LABEL)); self.assertTrue(rec['acceptance'].startswith('NOT_ACCEPTED'))
        for e in rec['evidence']: self.assertEqual(H((root / e['path']).read_bytes()), e['raw_sha256'], 'every evidence file is stored byte for byte')
        self.assertTrue(all(e['path'].startswith('sources/history/evidence/') for e in rec['evidence']))
        self.assertEqual(rec['chains'][0]['events'][-1]['revision'], 3); self.assertTrue(rec['chains'][0]['verified'])
        self.assertEqual(rec['chains'][0]['versions'][0]['files_not_in_package'], ['state.json'])
        self.assertTrue(all(h['meaning'] == ic.NOT_A_DECISION for h in rec['history']))
        self.assertFalse(any(h['kind'] == 'WITHDRAWAL_RECORD' for h in rec['history']), 'no withdrawal record is made up')
        changed = {p for p in tree(root) if before.get(p) != tree(root)[p]}
        self.assertTrue(all(p.startswith('sources/history/') for p in changed), f'only the store changes: {sorted(changed)}')
        w = ws.Workspace(root); self.assertEqual(w.config, ws.Workspace(root).config); self.assertFalse((root / 'approvals').exists() and any((root / 'approvals').iterdir()))
        self.assertEqual(json.loads((root / 'sandwich-project.json').read_text(encoding='utf-8'))['pages'], {}, 'the project file is not touched')
        qs = [q['question'] for q in rec['open_questions']]
        self.assertIn('AUTHORITY_UNRESOLVED', qs); self.assertIn('EVIDENCE_CONFLICTING', qs); self.assertIn('BOUND_ONLY_BY_THE_HISTORICAL_CRLF_CONVENTION', qs); self.assertTrue(any(q.startswith('VERSION_FILES_NOT_IN_PACKAGE') for q in qs))
        with self.assertRaisesRegex(ValueError, 'HISTORY_ALREADY_IMPORTED'): self.imp(root, folder)
        other = self.project(); r2 = self.imp(other, folder)
        self.assertEqual((other / r2['record']).read_bytes(), (root / r['record']).read_bytes(), 'the record is deterministic')

    def test_the_view_shows_history_by_subject_with_roles_shared_subjects_and_relations(self):
        root = self.project(); self.imp(root, self.full().write()); v = history.view(root)
        self.assertTrue(v['ok']); self.assertEqual(v['label'], 'Historical, not a Studio decision')
        by = {(s['type'], s['id']): s for s in v['subjects']}
        anna = by[('CHARACTER', 'ANNA')]['entries']; self.assertEqual(sorted(e['role'] for e in anna), ['DESIGN', 'IDENTITY'], 'two roles are current together')
        self.assertEqual([e['id'] for e in by[('CHARACTER', 'BOB')]['entries']], ['DUO_DESIGN']); self.assertEqual([e['id'] for e in by[('CHARACTER', 'LEO')]['entries']], ['DUO_DESIGN'])
        self.assertTrue(by[('CHARACTER', 'LEO')]['entries'][0]['shared'], 'one entry shared by two subjects, not duplicated')
        p1 = by[('PAGE', 'PAGE_001')]; self.assertEqual(p1['chains'][0]['events'], 3); self.assertEqual({e['id']: e['authority_status'] for e in p1['entries']}, {'SEL_P1': 'CURRENT_PER_HUMAN_DECISION', 'FIN_P1': 'SUPERSEDED_PER_HUMAN_DECISION'})
        self.assertEqual(sorted(e['id'] for e in by[('DOCUMENT', 'SCRIPT')]['entries']), ['SCRIPT_V1', 'SCRIPT_V2_BRANCH', 'SCRIPT_V2_MAIN'])
        self.assertTrue(all(e['label'] == history.LABEL for s in v['subjects'] for e in s['entries']))
        one = history.view(root, 'CHARACTER:LEO'); self.assertEqual([s['id'] for s in one['subjects']], ['LEO'])
        with self.assertRaisesRegex(ValueError, 'HISTORY_SUBJECT_INVALID'): history.view(root, 'PAGE')

    def test_history_never_becomes_a_studio_decision(self):
        root = project_init.demo(self.tmp / 'demo comic'); k = self.pkg(); k.chain('DEMO_CHAIN', 'PAGE_001')
        k.history.append(entry('DEMO_SEL', 'SELECTION_RECORD', [('PAGE', 'PAGE_001')], 'SELECTED earlier', 'CURRENT_PER_HUMAN_DECISION', decision_ref='D-1'))
        w0 = ws.Workspace(root); before = (w0.config, w0.masters(), w0.story_versions(), tree(root / 'reviews') if (root / 'reviews').exists() else {})
        from sandwich_studio import decisions
        self.imp(root, k.write()); w = ws.Workspace(root)
        self.assertEqual(approvals.Approvals(w).head('PAGE_001')['status'], 'NO_DECISIONS')
        self.assertEqual(w.page('PAGE_001')['review_state'], 'WORKING')
        for d in ('selected', 'final'): self.assertFalse((root / d).exists() and any((root / d).iterdir()))
        self.assertEqual((w.config, w.masters(), w.story_versions(), tree(root / 'reviews') if (root / 'reviews').exists() else {}), before, 'project, masters, story and reviews are unchanged')
        self.assertEqual(decisions.Decisions(w, approvals.Approvals(w)).list(), [], 'no decision request or outcome is made')

    # ---- chains ----------------------------------------------------------------------------------------------------
    def test_broken_chains_are_refused(self):
        def tampered(n, b): return b.replace(b'SYNTHETIC', b'SOMEONE') if n == 2 else b
        k = self.pkg('tampered'); k.chain('C', 'PAGE_001', tamper=tampered); self.refused(k.write(), 'HISTORY_CHAIN_EVENT_NAME_IS_NOT_ITS_HASH')
        k = self.pkg('gap'); c = k.chain('C', 'PAGE_001'); c['events'] = [c['events'][0], c['events'][2]]; self.refused(k.write(), 'HISTORY_CHAIN_(REVISION_GAP|BROKEN)')
        k = self.pkg('order'); c = k.chain('C', 'PAGE_001'); c['events'] = list(reversed(c['events'])); self.refused(k.write(), 'HISTORY_CHAIN_REVISION_GAP')
        k = self.pkg('previous'); b1 = jb({'revision': 1, 'previous': None}); b2 = jb({'revision': 2, 'previous': 'F' * 64})
        k.chains.append({'id': 'C', 'subject': {'type': 'PAGE', 'id': 'P1'}, 'events': [k.file('E1', b1, recorded=f'e/{H(b1)}.json'), k.file('E2', b2, recorded=f'e/{H(b2)}.json')]}); self.refused(k.write(), 'HISTORY_CHAIN_BROKEN')
        k = self.pkg('head'); c = k.chain('C', 'PAGE_001', head=False); c['head'] = k.file('HEAD', jb({'hash': 'E' * 64, 'revision': 3})); self.refused(k.write(), 'HISTORY_CHAIN_HEAD_DIFFERS')
        k = self.pkg('no name'); b = jb({'revision': 1, 'previous': None}); k.chains.append({'id': 'C', 'subject': {'type': 'PAGE', 'id': 'P1'}, 'events': [k.file('E1', b)]}); self.refused(k.write(), 'HISTORY_CHAIN_EVENT_NAME_MISSING')
        k = self.pkg('lf'); b = b'{"revision": 1, "previous": null}\r\n'; k.chains.append({'id': 'C', 'subject': {'type': 'PAGE', 'id': 'P1'}, 'events': [k.file('E1', b, recorded=f'e/{H(b)}.json', convention='CANONICAL_LF_UTF8_V1', declared=H(b.replace(b'\r\n', b'\n')))]})
        self.refused(k.write(), 'HISTORY_CHAIN_EVENT_NOT_RAW_BYTES')
        k = self.full('version'); k.chains[0]['versions'][0]['files'] = {'COMPOSITE.png': 'SEL'}; self.refused(k.write(), 'HISTORY_VERSION_FILE_DIFFERS')
        k = self.pkg('unknown'); k.chains.append({'id': 'C', 'subject': {'type': 'PAGE', 'id': 'P1'}, 'events': ['NOPE']}); self.refused(k.write(), 'HISTORY_EVIDENCE_UNKNOWN')

    def test_history_rules_of_the_import_contract_apply(self):
        k = self.full('two currents'); k.history.append(entry('ANNA_ID_2', 'MASTER_APPOINTMENT', [('CHARACTER', 'ANNA')], 'another identity master', 'CURRENT_PER_HUMAN_DECISION', role='IDENTITY', decision_ref='D-4'))
        self.refused(k.write(), 'IMPORT_HISTORY_CONFLICTING_CURRENT')
        k = self.full('cycle'); k.history[-4]['relations'] = [{'type': 'PREDECESSOR_OF', 'target': 'SCRIPT_V2_MAIN'}, {'type': 'SUCCESSOR_OF', 'target': 'SCRIPT_V2_MAIN'}]
        self.refused(k.write(), 'IMPORT_HISTORY_CYCLE')
        k = self.pkg('crlf current'); crlf = b'A\r\nB\r\n'; k.file('X', crlf, recorded='x.md', convention='LEGACY_RAW_CRLF_UTF8_V0', historical=True, declared=H(crlf))
        k.history.append(entry('X1', 'DOCUMENT_VERSION', [('DOCUMENT', 'X')], 'x', 'CURRENT_PER_HUMAN_DECISION', 'VERIFIED', evidence=['X'], decision_ref='D')); self.refused(k.write(), 'IMPORT_CURRENT_RECORD_ONLY_LEGACY_CRLF')
        k = self.pkg('no decision ref'); k.history.append(entry('X1', 'SELECTION_RECORD', [('PAGE', 'P1')], 'x', 'CURRENT_PER_HUMAN_DECISION')); self.refused(k.write(), 'IMPORT_HISTORY_DECISION_REFERENCE_MISSING')
        k = self.pkg('empty'); self.refused(k.write(), 'HISTORY_PACKAGE_EMPTY')
        k = self.pkg('unknown field'); k.chain('C', 'P1'); k.extra['approve'] = True; self.refused(k.write(), 'IMPORT_MANIFEST_UNKNOWN_FIELD')
        k = self.pkg('path'); k.chain('C', 'P1'); k.evidence[0]['file'] = '../outside.json'; self.refused(k.write(), 'IMPORT_PATH_OUTSIDE_PACKAGE')
        k = self.pkg('recorded'); k.chain('C', 'P1'); k.evidence[0]['recorded_path'] = 'C:/Users/someone/e.json'; self.refused(k.write(), 'IMPORT_RECORDED_PATH_NOT_RELATIVE')
        k = self.pkg('same id'); k.chain('C', 'P1'); k.history.append(entry('C', 'OTHER', [('PAGE', 'P1')], 'x')); self.refused(k.write(), 'HISTORY_ID_INVALID_OR_DUPLICATE')
        k = self.pkg('label path'); k.chain('C', 'P1'); folder = k.write(); m = json.loads((folder / history.MANIFEST).read_text(encoding='utf-8')); m['source']['label'] = 'X:/old/comic'
        (folder / history.MANIFEST).write_bytes(jb(m)); self.refused(folder, 'IMPORT_SOURCE_LABEL_IS_A_PATH')

    # ---- draft histories -------------------------------------------------------------------------------------------
    def drafts(self, k, n=3, snapshot=lambda i: True, line=lambda i, d: d):
        states = [{'page': 'P1', 'balloons': [{'id': 'B1', 'x': i}]} for i in range(n + 1)]; dg = [ws.digest(s) for s in states]
        lines = b''.join(json.dumps(line(i, {'base_hash': dg[i], 'base_revision': i, 'new_hash': dg[i + 1], 'operation': {'operation': 'MOVE'}, 'provenance': {'actor': 'SYNTHETIC'}, 'timestamp': 1.0 + i}), separators=(',', ':')).encode() + b'\n' for i in range(n))
        snaps = [k.file(f'S{i}', jb(states[i]), recorded=f'draft/snapshots/{dg[i]}.json') for i in range(n + 1) if snapshot(i)]
        k.drafts.append({'id': 'P1_DRAFT', 'subject': {'type': 'PAGE', 'id': 'P1'}, 'history': k.file('LINES', lines, recorded='draft/history.jsonl'), 'snapshots': snaps,
                         'head': k.file('HEAD', jb({'hash': dg[n], 'revision': n + 1}))})
        return dg

    def test_a_draft_history_is_replayed_and_kept(self):
        k = self.pkg(); self.drafts(k, snapshot=lambda i: i != 2); root = self.project(); r = self.imp(root, k.write())
        d = json.loads((root / r['record']).read_text(encoding='utf-8'))['draft_histories'][0]
        self.assertEqual((d['steps'], d['states'], d['snapshots'], d['states_without_snapshot'], d['verified']), (3, 4, 3, 1, True))
        self.assertTrue(any(q['question'].startswith('DRAFT_STATES_WITHOUT_SNAPSHOT') for q in r['open_questions']))
        self.assertEqual(history.view(root, 'PAGE:P1')['subjects'][0]['draft_histories'][0]['steps'], 3)

    def test_revision_numbers_of_an_older_editor_are_kept_as_given(self):
        # an older editor counted undo and redo steps differently: the chain is verified by its hashes, not its counters
        k = self.pkg('counters'); self.drafts(k, line=lambda i, d: ({x: y for x, y in d.items() if x != 'base_revision'} | {'operation': 'UNDO', 'revision': 7}) if i == 1 else d)
        e = next(x for x in k.evidence if x['id'] == 'HEAD'); p = k.dir / e['file']; h = json.loads(p.read_text(encoding='utf-8')); h['revision'] = 3; p.write_bytes(jb(h)); e['sha256'] = H(p.read_bytes())
        self.assertEqual(history.validate(k.write())['draft_histories'][0]['steps'], 3)

    def test_a_broken_draft_history_is_refused(self):
        k = self.pkg('broken'); self.drafts(k, line=lambda i, d: dict(d, base_hash='C' * 64) if i == 2 else d); self.refused(k.write(), 'HISTORY_DRAFT_BROKEN')
        k = self.pkg('no hash'); self.drafts(k, line=lambda i, d: {x: y for x, y in d.items() if x != 'new_hash'} if i == 1 else d); self.refused(k.write(), 'HISTORY_DRAFT_LINE_INVALID')
        k = self.pkg('snapshot'); self.drafts(k); e = next(x for x in k.evidence if x['id'] == 'S1'); p = k.dir / e['file']; p.write_bytes(jb({'page': 'P1', 'balloons': [{'id': 'B1', 'x': 99}]})); e['sha256'] = H(p.read_bytes())
        self.refused(k.write(), 'HISTORY_DRAFT_SNAPSHOT_NAME_DIFFERS')
        k = self.pkg('stranger'); self.drafts(k); k.drafts[0]['snapshots'].append(k.file('ALIEN', jb({'page': 'P9'})))
        self.refused(k.write(), 'HISTORY_DRAFT_SNAPSHOT_NOT_IN_HISTORY')
        k = self.pkg('head'); self.drafts(k); e = next(x for x in k.evidence if x['id'] == 'HEAD'); p = k.dir / e['file']; p.write_bytes(jb({'hash': 'D' * 64, 'revision': 4})); e['sha256'] = H(p.read_bytes())
        self.refused(k.write(), 'HISTORY_DRAFT_HEAD_DIFFERS')

    # ---- re-verification, write-once, failure ----------------------------------------------------------------------
    def test_changed_or_missing_evidence_is_reported_never_repaired(self):
        root = self.project(); r = self.imp(root, self.full().write()); rec = json.loads((root / r['record']).read_text(encoding='utf-8'))
        f = root / rec['evidence'][0]['path']; g = root / rec['evidence'][1]['path']
        f.write_bytes(b'changed'); g.unlink()
        v = history.view(root); self.assertFalse(v['ok']); probs = {(p['problem'], p['file']) for p in v['problems']}
        self.assertIn(('HISTORY_EVIDENCE_CHANGED', rec['evidence'][0]['path']), probs); self.assertIn(('HISTORY_EVIDENCE_MISSING', rec['evidence'][1]['path']), probs)
        self.assertEqual(f.read_bytes(), b'changed', 'nothing is repaired'); self.assertFalse(g.exists())
        d = doctor.run(str(root)); c = next(x for x in d['checks'] if x['check'] == 'historical evidence')
        self.assertEqual((c['status'], c['required']), ('CONFIGURATION_REQUIRED', False))

    def test_a_planted_record_never_makes_the_store_read_outside_itself(self):
        root = self.project(); r = self.imp(root, self.full().write()); p = root / r['record']; rec = json.loads(p.read_text(encoding='utf-8'))
        outside = self.tmp / 'outside.txt'; outside.write_bytes(b'not part of the comic')
        rec['evidence'][0]['path'] = '../' + outside.name; rec['evidence'][1]['path'] = str(outside); rec['evidence'][2]['path'] = 'sandwich-project.json'
        p.write_bytes(jb(rec)); read = []
        real = history.ws.sha
        with mock.patch.object(history.ws, 'sha', side_effect=lambda f: read.append(Path(f).resolve()) or real(f)):
            v = history.view(root)
        self.assertFalse(any(not q.is_relative_to(root.resolve()) for q in read), 'no file outside the project is read')
        self.assertFalse(any(q.name == 'sandwich-project.json' for q in read), 'only the store\'s own evidence files are read')
        self.assertEqual(sum(x['problem'] == 'HISTORY_RECORD_UNREADABLE' for x in v['problems']), 3); self.assertFalse(v['ok'])

    def test_a_failed_import_leaves_the_store_as_it_was(self):
        root = self.project(); self.imp(root, self.full('first').write()); before = tree(root)
        k = self.full('second'); k.chain('SECOND_CHAIN', 'PAGE_002')
        with mock.patch.object(history.project_init, 'write', side_effect=OSError(28, 'No space left on device')):
            with self.assertRaisesRegex(ValueError, 'HISTORY_NOT_DONE'): self.imp(root, k.write())
        self.assertEqual(tree(root), before, 'evidence that was there is untouched; nothing new remains')

    # ---- entry points, compatibility and privacy -------------------------------------------------------------------
    def test_agent_operations_cli_and_status(self):
        from test_agent_parity import agent
        folder = self.full().write(); root = self.project()
        out = agent(root, 'history.import_check', package=str(folder)); self.assertEqual((out['valid'], out['creates_studio_decisions']), (True, False))
        self.assertFalse((root / 'sources' / 'history').exists(), 'a check changes nothing')
        out = agent(root, 'history.import', project_id='HISTORY_COMIC', package=str(folder)); self.assertEqual(out['chains'], 1)
        self.assertIn('HISTORY_ALREADY_IMPORTED', json.dumps(agent(root, 'history.import', ok=False, project_id='HISTORY_COMIC', package=str(folder))))
        shown = agent(root, 'history.show', subject='CHARACTER:ANNA'); self.assertEqual(len(shown['subjects'][0]['entries']), 2)
        st = agent(root, 'project.status'); self.assertEqual((st['history']['records'], st['history']['ok']), (1, True))
        text = (root / 'reviews' / 'agent-actions' / 'journal.jsonl').read_text(encoding='utf-8'); self.assertIn('history.import', text); self.assertNotIn(json.dumps(str(self.base))[1:-1], text)
        r = subprocess.run([PY, '-m', 'sandwich_studio', 'history', 'show', '--project', str(root), '--subject', 'DOCUMENT:SCRIPT'], cwd=str(PRODUCT), capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertEqual(len(json.loads(r.stdout)['subjects'][0]['entries']), 3)
        r = subprocess.run([PY, '-m', 'sandwich_studio', 'history', 'import-check', '--package', str(folder)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertTrue(json.loads(r.stdout)['valid'])
        ops = actions.catalog()['operations']
        self.assertEqual((ops['history.show']['class'], ops['history.import_check']['class'], ops['history.import']['class']), ('READ', 'READ', 'IMPORT_SOURCE'))

    def test_backup_and_restore_keep_the_history(self):
        root = self.project(); self.imp(root, self.full().write()); z = self.tmp / 'b.zip'; backup.make(root, dest=z)
        home = self.tmp / 'home'; home.mkdir(); backup.restore(z, home)
        back = next(p for p in home.iterdir() if (p / 'sandwich-project.json').is_file())
        a, b = history.view(root), history.view(back); self.assertTrue(b['ok']); self.assertEqual(a['subjects'], [dict(s) for s in b['subjects']])

    def test_a_damaged_or_changed_record_is_reported_and_never_breaks_status(self):
        from test_agent_parity import agent
        root = self.project(); r = self.imp(root, self.full().write()); p = root / r['record']; good = p.read_bytes(); rec = json.loads(good)
        changed = dict(rec, history=[dict(h, authority_status='CURRENT_PER_HUMAN_DECISION') if h['id'] == 'FIN_P1' else h for h in rec['history']])
        p.write_bytes(jb(changed)); v = history.view(root)
        self.assertIn('HISTORY_RECORD_CHANGED', {x['problem'] for x in v['problems']}); self.assertEqual(v['subjects'], [], 'a changed record is not shown')
        for bad in (dict(rec, source='x'), dict(rec, chains=[{'id': 'C'}]), dict(rec, history='x'), [1, 2], dict(rec, evidence='x')):
            with self.subTest(bad=str(bad)[:40]):
                p.write_bytes(jb(bad)); v = history.view(root); self.assertFalse(v['ok']); self.assertTrue({x['problem'] for x in v['problems']} & {'HISTORY_RECORD_CHANGED', 'HISTORY_RECORD_UNREADABLE'})
                st = agent(root, 'project.status'); self.assertFalse(st['history']['ok'])
                d = doctor.run(str(root)); c = next(x for x in d['checks'] if x['check'] == 'historical evidence'); self.assertEqual((c['status'], c['required']), ('CONFIGURATION_REQUIRED', False))
        p.write_bytes(good); self.assertTrue(history.view(root)['ok'], 'the original record is whole again')

    def test_a_record_with_any_problem_is_not_shown(self):
        root = self.project(); r = self.imp(root, self.full().write()); p = root / r['record']; rec = json.loads(p.read_text(encoding='utf-8'))
        changed = dict(rec, history=[dict(h, authority_status='CURRENT_PER_HUMAN_DECISION') if h['id'] == 'FIN_P1' else h for h in rec['history']])
        p.write_bytes(jb(changed)); (root / rec['evidence'][0]['path']).unlink()  # a changed record AND a missing file
        v = history.view(root); self.assertEqual(v['subjects'], [], 'nothing of a record with a problem is shown'); self.assertEqual(v['records'], 0)
        self.assertIn('HISTORY_EVIDENCE_MISSING', {x['problem'] for x in v['problems']})

    def test_a_record_this_version_cannot_build_again_is_not_called_changed(self):
        root = self.project(); r = self.imp(root, self.full().write())
        with mock.patch.object(history, '_validate', side_effect=ic.ImportContractError('IMPORT_TEXT_INVALID: a stricter later rule')):
            v = history.view(root)
        self.assertEqual([x['problem'] for x in v['problems']], ['HISTORY_RECORD_NOT_VERIFIABLE']); self.assertIn('files are unchanged', v['problems'][0]['detail'])
        rec = json.loads((root / r['record']).read_text(encoding='utf-8')); (root / r['record']).write_bytes(jb(dict(rec, schema='HISTORY_RECORD/v9')))
        self.assertEqual([x['problem'] for x in history.view(root)['problems']], ['HISTORY_RECORD_NOT_VERIFIABLE'])

    def test_a_record_belongs_to_its_folder(self):
        root = self.project(); r = self.imp(root, self.full().write()); d = (root / r['record']).parent
        d.rename(d.with_name('HIS_' + 'A' * 24)); v = history.view(root)
        self.assertEqual([x['problem'] for x in v['problems']], ['HISTORY_RECORD_CHANGED']); self.assertEqual(v['subjects'], [])

    def test_the_v1_record_builder_is_frozen(self):
        # a stored record is verified by building it again: the v1 builder's output for a package must never change
        k = self.full('golden'); self.drafts(k, snapshot=lambda i: i != 1); rec = history.make_record(history.validate(k.write())); self.assertEqual(rec['schema'], 'HISTORY_RECORD/v1')
        self.assertEqual(hashlib.sha256(json.dumps(rec, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest().upper(),
                         '1BE0D90C85E9D09B9D336C90A4104D66B180B07EE9749758854177A116BE972F', 'a different record needs a new schema and its own builder; v1 records keep this one')
        self.assertIs(history.BUILDERS['HISTORY_RECORD/v1'], history._record_v1)

    def test_a_link_in_the_store_is_refused_and_a_failed_first_import_leaves_no_folders(self):
        root = self.project(); k = self.full(); folder = k.write()
        with mock.patch.object(history.project_init, 'write', side_effect=OSError(28, 'No space left on device')):
            with self.assertRaisesRegex(ValueError, 'HISTORY_NOT_DONE'): self.imp(root, folder)
        self.assertFalse((root / 'sources' / 'history').exists(), 'the store folders this attempt made are gone')
        other = self.tmp / 'elsewhere'; other.mkdir(); (root / 'sources' / 'history').mkdir()
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(root / 'sources' / 'history' / 'imports'), str(other)], capture_output=True, check=True)
        try:
            with self.assertRaisesRegex(ValueError, 'IMPORT_LINK_REFUSED'): self.imp(root, folder)
            self.assertEqual(list(other.iterdir()), [], 'nothing is written through the link')
        finally: os.rmdir(root / 'sources' / 'history' / 'imports')

    def test_evidence_plays_one_part_in_one_chain_and_draft_lines_are_whole(self):
        k = self.pkg('reuse'); c1 = k.chain('C1', 'P1'); k.chains.append({'id': 'C2', 'subject': {'type': 'PAGE', 'id': 'P2'}, 'events': c1['events']}); self.refused(k.write(), 'HISTORY_CHAIN_EVIDENCE_REUSED')
        k = self.pkg('head is event'); c = k.chain('C', 'P1', head=False); c['head'] = c['events'][-1]; self.refused(k.write(), 'HISTORY_CHAIN_EVIDENCE_REUSED')
        for name, fix in (('crlf', lambda b: b.replace(b'\n', b'\r\n')), ('blank', lambda b: b.replace(b'\n', b'\n\n', 1))):
            k = self.pkg(name); self.drafts(k); e = next(x for x in k.evidence if x['id'] == 'LINES'); q = k.dir / e['file']; q.write_bytes(fix(q.read_bytes())); e['sha256'] = H(q.read_bytes())
            self.refused(k.write(), 'HISTORY_DRAFT_INVALID')

    def test_page_import_history_is_shown_in_the_same_view(self):
        root = self.project(); rd = root / 'sources' / 'imports' / 'IMP_SYNTHETIC'; rd.mkdir(parents=True)
        (rd / ic.MANIFEST).write_bytes(b'{}'); rec = {'schema': ic.RECORD_SCHEMA, 'package_manifest_sha256': H(b'{}'), 'source': {'label': 'x', 'tool': 'y'}, 'evidence': [],
                                                    'history': [dict(entry('OLD', 'APPROVAL_EVENT', [('PAGE', 'PAGE_009')], 'approved earlier'), meaning=ic.NOT_A_DECISION)], 'open_questions': []}
        (rd / 'IMPORT_RECORD.json').write_bytes(jb(rec))
        v = history.view(root); self.assertEqual(v['subjects'][0]['entries'][0]['kind'], 'APPROVAL_EVENT');
        src = project_init.demo(self.tmp / 'demo source'); from test_import_contract import Pkg  # and the history of a real page import
        k = Pkg(src, self.tmp / 'page package'); k.put('files/ev.md', b'approved earlier\n'); k.evidence.append({'id': 'EV', 'file': 'files/ev.md', 'sha256': H(b'approved earlier\n'), 'hash_convention': 'RAW_BYTES'})
        k.history.append(entry('PAGE_OLD', 'APPROVAL_EVENT', [('PAGE', 'PAGE_001')], 'approved in the older tool', 'HISTORICAL', 'VERIFIED', evidence=['EV']))
        target = self.project(); from sandwich_studio import server
        try: ic.import_page(target, k.write())
        finally:
            if server.LEASE is not None: server.LEASE.close(); server.LEASE = None
        v2 = history.view(target); self.assertTrue(v2['ok']); e = v2['subjects'][0]['entries'][0]; self.assertEqual((e['id'], e['record_kind'], e['label']), ('PAGE_OLD', 'PAGE_IMPORT', history.LABEL)); self.assertEqual(v['subjects'][0]['entries'][0]['record'], 'sources/imports/IMP_SYNTHETIC/IMPORT_RECORD.json')

    def test_feedback_check_treats_the_store_and_a_package_as_comic_material(self):
        root = self.project(); self.imp(root, self.full().write())
        loose = self.tmp / 'loose' / 'sources'; shutil.copytree(root / 'sources' / 'history', loose / 'history')
        self.assertIsNotNone(feedback.studio_inside(str(loose.parent)), 'a copy of sources/history holds a comic\'s history')
        self.assertIsNotNone(feedback.studio_inside(str(self.full('pkg2').write())), 'a history package holds a comic\'s names')


if __name__ == '__main__': unittest.main()
