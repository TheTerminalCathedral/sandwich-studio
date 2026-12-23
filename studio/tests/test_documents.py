"""WP02: versioned documents (docs/DOCUMENTS.md). Synthetic data only: scripts, a page map and notes made up here.
A version is never changed, an edit is a new version, and only the HUMAN appoints a version, in the Studio."""
import hashlib, json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY
from test_studio import Studio
from test_agent_parity import agent, cli, PID
from sandwich_studio import documents as dm, workspace as ws, feedback, actions, backup, decisions, approvals

def H(b): return hashlib.sha256(b).hexdigest().upper()
def jb(v): return (json.dumps(v, indent=1, ensure_ascii=False) + '\n').encode('utf-8')


def appoint(root, doc, vid, by='AGENT'):
    """SIMULATED HUMAN: a DOCUMENT_APPOINT request, confirmed through the decision flow (as the Studio does after its window)."""
    w = ws.Workspace(root); D = decisions.Decisions(w, approvals.Approvals(w)); r = D.create('DOCUMENT_APPOINT', {'document': doc, 'version_id': vid}, by)['request']
    return D.answer({'id': r['id'], 'request_sha256': r['request_sha256'], 'answer': 'CONFIRM', 'looked': True})


def binding_text(root, page): return [e['text'] for e in ws.read_json(Path(root) / 'pages' / page / 'DIALOGUE_BINDING.json')['entries']]


def package(dest, docs):
    """docs: [(id, type, [(label, bytes, extra)], current_label_or_None)]"""
    dest = Path(dest); man = {'schema': dm.PACKAGE_SCHEMA, 'source': {'label': 'Synthetic older tool', 'tool': 'test fixture'}, 'documents': []}
    for did, kind, versions, cur in docs:
        d = {'id': did, 'type': kind, 'title': did.title(), 'versions': []}
        for label, data, extra in versions:
            f = f'files/{did}/{label}.md'; (dest / f).parent.mkdir(parents=True, exist_ok=True); (dest / f).write_bytes(data)
            d['versions'].append(dict({'label': label, 'file': f, 'sha256': H(data)}, **extra))
        if cur: d['current'] = {'label': cur, 'label_source': 'manifest says CURRENT (synthetic)', 'decision_ref': 'D-5 (synthetic)'}
        man['documents'].append(d)
    (dest / dm.MANIFEST).write_bytes(jb(man)); return dest


class Documents(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='documents ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj); self.sts = []

    def tearDown(self):
        for s in self.sts: s.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def studio(self): s = Studio(self.proj).start(); self.sts.append(s); return s

    def script(self, extra=''):
        lines = [f'# PAGE {n}' + '\n' + '\n'.join(f'**SPEAKER:** {t}' for t in binding_text(self.proj, p)) for n, p in ((1, 'PAGE_001'), (2, 'PAGE_002'))]
        return ('# SYNTHETIC SCRIPT\n\n' + '\n\n'.join(lines) + '\n' + extra).encode('utf-8')

    # ---- versions ------------------------------------------------------------------------------------------------
    def test_versions_are_immutable_an_edit_is_a_new_version_and_nothing_is_appointed(self):
        a = agent(self.proj, 'document.create', project_id=PID, document='SCRIPT_SC01', type='SCENE_SCRIPT', title='Scene one', language='en')
        self.assertEqual((a['type'], a['current'], a['versions']), ('SCENE_SCRIPT', None, []))
        f = self.tmp / 'v1.md'; f.write_bytes(b'Line one.\nLine two.\n'); v1 = agent(self.proj, 'document.add_version', project_id=PID, document='SCRIPT_SC01', file=str(f), label='v0.1')
        stored = next((self.proj / dm.BASE / 'SCRIPT_SC01' / 'versions' / v1['version_id']).glob('CONTENT*')); before = stored.read_bytes()
        f.write_bytes(b'Line one.\nLine two, changed.\n'); v2 = agent(self.proj, 'document.add_version', project_id=PID, document='SCRIPT_SC01', file=str(f), label='v0.2', base_version=v1['version_id'])
        self.assertEqual(stored.read_bytes(), before, 'an earlier version is never changed'); self.assertNotEqual(v1['version_id'], v2['version_id'])
        s = agent(self.proj, 'document.show', document='SCRIPT_SC01'); self.assertEqual(([v['label'] for v in s['versions']], s['current']), (['v0.1', 'v0.2'], None), 'adding versions appoints nothing')
        self.assertEqual(s['versions'][1]['source']['base_version'], v1['version_id'])
        d = agent(self.proj, 'document.diff', document='SCRIPT_SC01', from_version=v1['version_id'], to_version=v2['version_id']); self.assertIn('+Line two, changed.', d['diff']); self.assertIn('-Line two.', d['diff'])
        self.assertIn('DOCUMENT_HAS_NO_CURRENT_VERSION', agent(self.proj, 'document.read', ok=False, document='SCRIPT_SC01'))
        self.assertEqual(agent(self.proj, 'document.read', document='SCRIPT_SC01', version_id=v1['version_id'])['text'], 'Line one.\nLine two.\n')
        again = agent(self.proj, 'document.add_version', project_id=PID, document='SCRIPT_SC01', file=str(f), label='v0.2', base_version=v1['version_id']); self.assertFalse(again['created'], 'the same version is not made twice')
        for bad, code in (({'document': 'bad id'}, 'DOCUMENT_ID_INVALID'), ({'type': 'NOVEL'}, 'DOCUMENT_TYPE_UNKNOWN'), ({'document': 'SCRIPT_SC01'}, 'DOCUMENT_EXISTS')):
            self.assertIn(code, agent(self.proj, 'document.create', ok=False, project_id=PID, **dict({'document': 'NEW_DOC', 'type': 'NOTE', 'title': 'x'}, **bad)))
        f.write_bytes(b'\xff\xfe not text'); self.assertIn('DOCUMENT_TEXT_NOT_UTF8', agent(self.proj, 'document.add_version', ok=False, project_id=PID, document='SCRIPT_SC01', file=str(f), label='v9'))
        (stored).write_bytes(b'tampered'); self.assertIn('DOCUMENT_VERSION_CHANGED', agent(self.proj, 'document.show', ok=False, document='SCRIPT_SC01'))

    def test_only_the_human_appoints_a_version_in_the_studio(self):
        s = dm.Store(self.proj); s.create('NOTES', 'NOTE', 'Notes'); v1 = s.add_version('NOTES', b'first\n', 'v1', 'AGENT')['version_id']; v2 = s.add_version('NOTES', b'second\n', 'v2', 'AGENT', base_version=v1)['version_id']
        with self.assertRaisesRegex(ValueError, 'DOCUMENT_APPOINTMENT_REQUIRES_HUMAN_CHANNEL'): s.appoint('NOTES', v1, None, 'AGENT')
        st = self.studio()
        r = agent(self.proj, 'decision.request', kind='DOCUMENT_APPOINT', document='NOTES', version_id=v1); d = next(x for x in st.http.get('/api/decisions')[1] if x['request']['id'] == r['id'])
        self.assertEqual((d['request']['facts']['label'], d['request']['facts']['base_current']), ('v1', None)); self.assertIsNone(s.current('NOTES'), 'asking decides nothing')
        c, x = st.nav('/human/decision', {'id': r['id'], 'request_sha256': d['request']['request_sha256'], 'answer': 'CONFIRM', 'looked': True}); self.assertEqual(c, 200, x); self.assertEqual(x['state'], 'CONFIRMED')
        cur = s.current('NOTES'); self.assertEqual((cur['version_id'], cur['by'], cur['decision_request']), (v1, 'HUMAN_DECISION', r['id']))
        c, y = st.nav('/human/document-appoint-request', {'id': 'NOTES', 'version_id': v2}); self.assertEqual(c, 200, y)  # the HUMAN asks from the Documents view
        d2 = next(x for x in st.http.get('/api/decisions')[1] if x['request']['id'] == y['id']); self.assertEqual((d2['request']['requested_by'], d2['request']['facts']['base_current']), ('HUMAN', v1))
        s.add_version('NOTES', b'third\n', 'v3', 'AGENT', base_version=v2)  # adding a version does not make the request stale
        c, z = st.nav('/human/decision', {'id': y['id'], 'request_sha256': d2['request']['request_sha256'], 'answer': 'CONFIRM', 'looked': True}); self.assertEqual(c, 200, z)
        self.assertEqual((s.current('NOTES')['version_id'], s.current('NOTES')['previous_version']), (v2, v1))
        evs = s.events('NOTES'); self.assertEqual([e['event'] for e in evs].count('VERSION_APPOINTED'), 2); self.assertTrue(all(e['actor'] == 'HUMAN' for e in evs if e['event'] == 'VERSION_APPOINTED'))

    def test_the_human_saves_an_edit_as_a_new_version_in_the_studio(self):
        s = dm.Store(self.proj); s.create('BIBLE', 'STORY_BIBLE', 'Story bible', 'fr'); v1 = s.add_version('BIBLE', 'Première édition.\n'.encode(), 'v1.0', 'IMPORTED')['version_id']
        st = self.studio(); c, r = st.nav('/human/document-version', {'id': 'BIBLE', 'base_version': v1, 'label': 'v1.1', 'text': 'Deuxième édition.\n'}); self.assertEqual(c, 200, r)
        v = s.version('BIBLE', r['version_id']); self.assertEqual((v['author'], v['source']['kind'], v['source']['base_version'], v['data']), ('HUMAN', 'HUMAN_EDIT', v1, 'Deuxième édition.\n'.encode()))
        self.assertIsNone(s.current('BIBLE'), 'saving an edit appoints nothing'); self.assertEqual(st.http.get('/api/document?id=BIBLE')[1]['language'], 'fr', 'a document keeps its own language')
        c, e = st.nav('/human/document-version', {'id': 'BIBLE', 'label': 'v2', 'text': 'x', 'actor': 'AGENT'}); self.assertNotEqual(c, 200)

    # ---- import ---------------------------------------------------------------------------------------------------
    def test_import_of_three_scripts_with_three_versions_reproduces_the_bytes(self):
        docs, data = [], {}
        for n in (1, 2, 3):
            vs = []
            for k in (1, 2, 3):
                b = f'Scene {n}, version {k}.\r\nLine.\r\n'.encode() if k == 2 else f'Scene {n}, version {k}.\nLine.\n'.encode(); data[(n, k)] = b
                vs.append((f'v0.{k}', b, {'recorded_path': f'SCRIPTS/SC00{n}_v0.{k}.md', 'historical_label': 'DRAFT', **({'derived_from': f'v0.{k - 1}'} if k > 1 else {})}))
            docs.append((f'SC00{n}_SCRIPT', 'SCENE_SCRIPT', vs, 'v0.3' if n != 3 else None))
        pk = package(self.tmp / 'pkg', docs); r = agent(self.proj, 'document.import', project_id=PID, package=str(pk))
        s = dm.Store(self.proj)
        for n in (1, 2, 3):
            got = {v['label']: v['data'] for v in s.versions(f'SC00{n}_SCRIPT')}; self.assertEqual(got, {f'v0.{k}': data[(n, k)] for k in (1, 2, 3)}, 'every version byte for byte, CRLF kept')
        cur = s.current('SC001_SCRIPT'); self.assertEqual((cur['by'], cur['decision_ref']), ('IMPORTED_LABEL', 'D-5 (synthetic)'), 'an imported label, never a new HUMAN decision')
        self.assertIsNone(s.current('SC003_SCRIPT'))
        self.assertEqual(agent(self.proj, 'document.import', project_id=PID, package=str(pk))['documents'][0]['current_label_recorded'], False, 'importing again changes nothing')
        self.assertEqual(len(s.versions('SC001_SCRIPT')), 3)
        bad = package(self.tmp / 'bad', [('SC009', 'SCENE_SCRIPT', [('v1', b'x\n', {'recorded_path': 'X:/library/x.md'})], None)])
        self.assertIn('IMPORT_RECORDED_PATH_NOT_RELATIVE', agent(self.proj, 'document.import_check', ok=False, package=str(bad)))
        bad = package(self.tmp / 'bad2', [('SC009', 'SCENE_SCRIPT', [('v1', b'x\n', {'derived_from': 'v0'})], None)]); self.assertIn('DOCUMENT_DERIVED_FROM_UNKNOWN', agent(self.proj, 'document.import_check', ok=False, package=str(bad)))

    def test_the_canon_store_has_five_categories_and_an_import_keeps_bytes_and_labels(self):
        """R-P0-04: CANON documents by category (story, characters, systems, world, visual), versioned with appointment."""
        world = 'The lighthouse has stood since 1902.\r\nIts lamp is blue.\r\n'.encode('utf-8'); cast = b'# Characters\n\nKit: the keeper.\n'
        pk = package(self.tmp / 'canon', [('CANON_WORLD', 'CANON', [('v1', world, {})], 'v1'), ('CANON_CAST', 'CANON', [('v1', cast, {}), ('v2', cast + b'Bo: the cat.\n', {})], 'v2')])
        m = json.loads((pk / dm.MANIFEST).read_text(encoding='utf-8')); m['documents'][0]['category'] = 'WORLD'; m['documents'][1]['category'] = 'CHARACTERS'; (pk / dm.MANIFEST).write_bytes(jb(m))
        dm.import_documents(self.proj, pk)
        from sandwich_studio import server
        if server.LEASE is not None: server.LEASE.close(); server.LEASE = None
        s = dm.Store(self.proj)
        self.assertEqual([d['id'] for d in agent(self.proj, 'document.list', category='WORLD')], ['CANON_WORLD'])
        self.assertEqual(s.show('CANON_CAST')['category'], 'CHARACTERS')
        self.assertEqual(s.read('CANON_WORLD')['text'].encode('utf-8'), world, 'import keeps the bytes, CRLF included')
        cur = s.current('CANON_CAST'); self.assertEqual((cur['by'], next(v['label'] for v in s.show('CANON_CAST')['versions'] if v['current'])), ('IMPORTED_LABEL', 'v2'), 'appointment follows the imported label')
        appoint(self.proj, 'CANON_CAST', cur['version_id']); self.assertEqual(s.current('CANON_CAST')['by'], 'HUMAN_DECISION', 'and the HUMAN can confirm it')
        agent(self.proj, 'document.create', document='CANON_RULES', type='CANON', title='Magic rules', category='SYSTEMS')
        self.assertEqual([d['id'] for d in agent(self.proj, 'document.list', category='SYSTEMS')], ['CANON_RULES'])
        self.assertIn('CANON_CATEGORY_INVALID', agent(self.proj, 'document.create', ok=False, document='NOTE_X', type='NOTE', title='x', category='WORLD'), 'only a CANON document has a category')
        self.assertIn('CANON_CATEGORY_INVALID', agent(self.proj, 'document.create', ok=False, document='CANON_X', type='CANON', title='x', category='MUSIC'))
        self.assertIn('CANON_CATEGORY_UNKNOWN', agent(self.proj, 'document.list', ok=False, category='MUSIC'))
        clash = package(self.tmp / 'clash', [('CANON_NEW', 'CANON', [('v1', b'new\n', {})], None), ('CANON_CAST', 'CANON', [('v3', b'x\n', {})], None)])
        m = json.loads((clash / dm.MANIFEST).read_text(encoding='utf-8')); m['documents'][1]['category'] = 'WORLD'; (clash / dm.MANIFEST).write_bytes(jb(m))
        with self.assertRaisesRegex(ValueError, 'CANON_CATEGORY_DIFFERS'): dm.import_documents(self.proj, clash)
        if server.LEASE is not None: server.LEASE.close(); server.LEASE = None
        self.assertNotIn('CANON_NEW', s.ids(), 'a clash is found before anything is imported')
        p = self.proj / 'sources/documents/CANON_RULES/DOCUMENT.json'; d = json.loads(p.read_text(encoding='utf-8')); d['category'] = 'VISUAL'; p.write_text(json.dumps(d), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'DOCUMENT_CORRUPT'): s.show('CANON_RULES')

    def test_an_import_never_labels_a_document_it_did_not_create_and_the_human_can_confirm_a_label(self):
        s = dm.Store(self.proj); s.create('NOTES', 'NOTE', 'Notes'); s.add_version('NOTES', b'mine\n', 'v1', 'HUMAN')
        pk = package(self.tmp / 'pkg', [('NOTES', 'NOTE', [('v2', b'theirs\n', {})], 'v2'), ('IDEAS', 'NOTE', [('v1', b'idea\n', {})], 'v1')]); r = dm.import_documents(self.proj, pk)
        from sandwich_studio import server
        if server.LEASE is not None: server.LEASE.close(); server.LEASE = None
        self.assertIsNone(s.current('NOTES'), 'an import never puts a label on an existing document'); self.assertFalse(r['documents'][0]['current_label_recorded'])
        self.assertEqual(s.current('IDEAS')['by'], 'IMPORTED_LABEL')
        pk2 = package(self.tmp / 'pkg2', [('NOTES', 'NOTE', [('v1', b'other text\n', {})], None)])
        with self.assertRaisesRegex(ValueError, 'DOCUMENT_LABEL_EXISTS'): dm.import_documents(self.proj, pk2)
        if server.LEASE is not None: server.LEASE.close(); server.LEASE = None
        vid = s.current('IDEAS')['version_id']; appoint(self.proj, 'IDEAS', vid)
        cur = s.current('IDEAS'); self.assertEqual((cur['version_id'], cur['by']), (vid, 'HUMAN_DECISION'), 'the HUMAN confirmed the imported label')
        with self.assertRaisesRegex(ValueError, 'DOCUMENT_VERSION_ALREADY_CURRENT'): appoint(self.proj, 'IDEAS', vid)

    def test_current_and_versions_are_verified_on_every_read(self):
        s = dm.Store(self.proj); s.create('NOTES', 'NOTE', 'Notes'); v1 = s.add_version('NOTES', b'one\n', 'v1', 'AGENT')['version_id']; v2 = s.add_version('NOTES', b'two\n', 'v2', 'AGENT')['version_id']
        p = self.proj / dm.BASE / 'NOTES' / 'CURRENT.json'
        p.write_bytes(jb({'schema': dm.CURRENT_SCHEMA, 'version_id': v1, 'previous_version': None, 'by': 'HUMAN_DECISION', 'decision_request': 'DR-9999-DEADBEEF'}))
        self.assertIsNone(s.current('NOTES'), 'a hand-written CURRENT.json appoints nothing: the event log decides')
        p.unlink(); appoint(self.proj, 'NOTES', v1); self.assertEqual(s.current('NOTES')['version_id'], v1)
        c = json.loads(p.read_text(encoding='utf-8')); p.write_bytes(jb(dict(c, version_id=v2)))
        self.assertEqual((s.current('NOTES')['version_id'], s.current('NOTES')['copy']), (v1, 'MISSING_OR_DIFFERENT'), 'a changed copy changes nothing')
        s.event('NOTES', {'event': 'VERSION_APPOINTED', 'version_id': v2, 'previous_version': v1, 'by': 'HUMAN_DECISION', 'decision_request': 'DR-9999-DEADBEEF', 'actor': 'HUMAN'})
        with self.assertRaisesRegex(ValueError, 'DOCUMENT_CURRENT_UNVERIFIED'): s.current('NOTES')  # an appointment without its confirmed decision
        p.write_bytes(jb(c)); vj = self.proj / dm.BASE / 'NOTES' / 'versions' / v1 / 'VERSION.json'; m = json.loads(vj.read_text(encoding='utf-8'))
        vj.write_bytes(jb(dict(m, author='HUMAN')))
        with self.assertRaisesRegex(ValueError, 'DOCUMENT_VERSION_CHANGED'): s.version('NOTES', v1)
        vj.write_bytes(jb(dict(m, file='../../../sandwich-project.json')))
        with self.assertRaisesRegex(ValueError, 'DOCUMENT_VERSION_CHANGED'): s.version('NOTES', v1)
        vj.write_bytes(jb(m))
        with self.assertRaisesRegex(ValueError, 'DOCUMENT_LABEL_EXISTS'): s.add_version('NOTES', b'other\n', 'v2', 'AGENT')

    def test_the_event_log_decides_what_is_current(self):
        s = dm.Store(self.proj); s.create('NOTES', 'NOTE', 'Notes'); v1 = s.add_version('NOTES', b'one\n', 'v1', 'AGENT')['version_id']
        appoint(self.proj, 'NOTES', v1); p = self.proj / dm.BASE / 'NOTES' / 'CURRENT.json'
        p.unlink(); c = s.current('NOTES'); self.assertEqual((c['version_id'], c['copy']), (v1, 'MISSING_OR_DIFFERENT'), 'a lost copy never un-appoints')
        from unittest import mock
        v2 = s.add_version('NOTES', b'two\n', 'v2', 'AGENT')['version_id']; real = dm.safe_files.put
        def put(q, data):
            if Path(q).name == 'CURRENT.json': raise OSError(13, 'locked')
            return real(q, data)
        with mock.patch.object(dm.safe_files, 'put', side_effect=put):
            try: appoint(self.proj, 'NOTES', v2)
            except Exception: pass
        self.assertEqual(s.current('NOTES')['version_id'], v2, 'the appointment event counts even when its copy could not be written')
        self.assertEqual([x['id'] for x in s.list()], ['NOTES'])

    def test_a_line_must_be_in_one_line_of_the_script(self):
        entries = [{'entry_id': 'E1', 'text': 'Hold the door'}, {'entry_id': 'E2', 'text': 'Two\nlines'}]
        self.assertEqual(dm.missing_lines(entries, '**A:** Hold the door\n**B:** Two\nlines\n'), [])
        self.assertEqual(dm.missing_lines(entries, '**A:** Hold the\n\ndoor\n**B:** Two lines\n'), ['E1'], 'a line split by a blank line is not that line')
        self.assertEqual(dm.missing_lines(entries, '**A:** Hold\nthe door\n**B:** Two lines\n'), [], 'a line the script wraps over two lines is still found')
        self.assertEqual(dm.page_map('| PAGE | BOOK PAGE | PANELS |\n|---|---|---|\n| 9 | 1 | 4 |\n')['pages'][0]['page'], 1, 'BOOK PAGE is preferred over PAGE')

    def test_studio_routes_keep_the_human_channel(self):
        s = dm.Store(self.proj); s.create('NOTES', 'NOTE', 'Notes'); v1 = s.add_version('NOTES', b'a\r\nb\r\n', 'v1', 'AGENT', file_name='n.txt')['version_id']
        st = self.studio(); c, r = st.nav('/human/document-version', {'id': 'NOTES', 'base_version': v1, 'label': 'v2', 'text': 'a\nc\n'}); self.assertEqual(c, 200, r)
        v = s.version('NOTES', r['version_id']); self.assertEqual((v['file'], v['data']), ('CONTENT.txt', b'a\r\nc\r\n'), 'a browser edit keeps the line ends and the file type')
        c, e = st.nav('/human/document-appoint-request', {'id': 'NOTES', 'version_id': v1, 'actor': 'AGENT'}); self.assertNotEqual(c, 200)
        h = st.http; c, _ = h.req('POST', '/human/document-version', {'id': 'NOTES', 'label': 'v3', 'text': 'x'}, {'X-Session': 'wrong'}); self.assertNotEqual(c, 200)
        c, _ = h.req('POST', '/human/document-version', {'id': 'NOTES', 'label': 'v3', 'text': 'x'}, {'X-Session': st.token, 'Origin': 'http://evil.example', 'Sec-Fetch-Site': 'cross-site'}); self.assertNotEqual(c, 200)
        c, _ = h.req('POST', '/human/document-appoint-request', {'id': 'NOTES', 'version_id': v1}, {'X-Session': st.token, 'Origin': 'http://evil.example', 'Sec-Fetch-Site': 'cross-site'}); self.assertNotEqual(c, 200)
        self.assertEqual([v['label'] for v in s.versions('NOTES')], ['v1', 'v2'])

    def test_an_imported_label_never_replaces_an_appointment(self):
        s = dm.Store(self.proj); s.create('MAP', 'SCENE_MAP', 'Map'); v = s.add_version('MAP', b'one\n', 'v1', 'AGENT')['version_id']
        appoint(self.proj, 'MAP', v)
        pk = package(self.tmp / 'pkg', [('MAP', 'SCENE_MAP', [('v2', b'two\n', {})], 'v2')]); r = dm.import_documents(self.proj, pk)
        self.assertFalse(r['documents'][0]['current_label_recorded']); self.assertEqual(s.current('MAP')['version_id'], v)

    # ---- page map and script links --------------------------------------------------------------------------------
    def test_a_page_map_with_30_pages_and_179_panels_parses(self):
        rows = ''.join(f"| {n} | `SC{1 + (n - 1) // 5:03d}` | {1 + (n - 1) % 5} of 5 | {6 if n <= 29 else 5} | v0.{n % 4} | READY |\n" for n in range(1, 31))
        text = '# SYNTHETIC BOOK PAGE MAP\n\nSome words.\n\n| BOOK PAGE | SCENE ID | SCENE PAGE | PANELS | ACTIVE SCRIPT VERSION | SCRIPT STATUS |\n|---|---|---|---|---|---|\n' + rows + '\nAfter.\n'
        self.assertEqual(dm.page_map('PAGE | PANELS\n-|-\n1 | 4\n2 | 5\n')['panel_count'], 9, 'a table without outer pipes is a table')
        m = dm.page_map(text); self.assertEqual((m['page_count'], m['panel_count']), (30, 179)); self.assertEqual(m['pages'][0], {'page': 1, 'panels': 6, 'scene': 'SC001', 'scene_page': '1 of 5', 'script_version': 'v0.1', 'status': 'READY'})
        s = dm.Store(self.proj); s.create('BOOK_MAP', 'PAGE_MAP', 'Book page map'); v = s.add_version('BOOK_MAP', text.encode(), 'v0.1', 'AGENT')['version_id']
        self.assertEqual(agent(self.proj, 'document.page_map', document='BOOK_MAP', version_id=v)['panel_count'], 179)
        for bad, code in (('no table', 'PAGE_MAP_TABLE_NOT_FOUND'), ('| PAGE | PANELS |\n|---|---|\n| 1 | 5 |\n| 3 | 5 |\n', 'PAGE_MAP_PAGES_NOT_IN_ORDER'), ('| PAGE | PANELS |\n|---|---|\n| one | 5 |\n', 'PAGE_MAP_ROW_INVALID'),
                          ('| PAGE | PANELS |\n|---|---|\n| 1 | 5 | 9 |\n', 'PAGE_MAP_ROW_INVALID'), ('| PAGE | PANELS | PANELS |\n|---|---|---|\n| 1 | 5 | 6 |\n', 'PAGE_MAP_HEADER_DUPLICATE'),
                          ('| PAGE | PANELS |\n|---|---|\n', 'PAGE_MAP_EMPTY'), ('| PAGE | PANELS |\n|---|---|\n| 1 | 0 |\n', 'PAGE_MAP_ROW_INVALID')):
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, code): dm.page_map(bad)

    def test_a_changed_script_line_flags_exactly_the_pages_that_use_it(self):
        s = dm.Store(self.proj); s.create('SCRIPT', 'SCENE_SCRIPT', 'Script'); v1 = s.add_version('SCRIPT', self.script(), 'v1', 'AGENT')['version_id']
        appoint(self.proj, 'SCRIPT', v1)
        for p in ('PAGE_001', 'PAGE_002'): agent(self.proj, 'document.link_page', project_id=PID, page=p, document='SCRIPT', version_id=v1)
        self.assertEqual(dm.script_currentness(self.proj, 'PAGE_001')['state'], 'CURRENT')
        line = binding_text(self.proj, 'PAGE_002')[0]
        v2 = s.add_version('SCRIPT', self.script().replace(line.encode(), b'A NEW LINE IN ITS PLACE'), 'v2', 'AGENT', base_version=v1)['version_id']
        v3 = s.add_version('SCRIPT', self.script(extra='\nAn unrelated added line.\n'), 'v3', 'AGENT', base_version=v1)['version_id']
        c = agent(self.proj, 'document.consequences', document='SCRIPT', version_id=v2); self.assertEqual(c['pages_that_would_change'], ['PAGE_002'], 'exactly the page that uses the changed line')
        self.assertEqual(dm.consequences(self.proj, 'SCRIPT', v3)['pages_that_would_change'], [], 'a line no page uses changes no page')
        appoint(self.proj, 'SCRIPT', v2)
        self.assertEqual((dm.script_currentness(self.proj, 'PAGE_001')['state'], dm.script_currentness(self.proj, 'PAGE_002')['state']), ('CURRENT', 'SCRIPT_CHANGED'))
        pages = {p['id']: p for p in ws.Workspace(self.proj).summary()['pages']}
        self.assertEqual((pages['PAGE_001']['script']['state'], pages['PAGE_002']['script']['state']), ('CURRENT', 'SCRIPT_CHANGED'), 'the page views show it')
        self.assertEqual(agent(self.proj, 'page.show', page='PAGE_002')['script']['state'], 'SCRIPT_CHANGED')
        self.assertIn('SCRIPT_DOES_NOT_HOLD_THE_PAGE_DIALOGUE', agent(self.proj, 'document.link_page', ok=False, project_id=PID, page='PAGE_002', document='SCRIPT', version_id=v2))
        # the page's dialogue is changed to the new line: it matches again, without a new link
        from sandwich_studio import dialogue_revisions as dr
        at = lambda: {'page': 'PAGE_002', **{k: v for k, v in zip(('state_hash', 'revision'), (lambda h: (h['hash'], h['revision']))(agent(self.proj, 'lettering.show', page='PAGE_002')['head']))}}
        at(); eid = json.loads((self.proj / 'pages/PAGE_002/DIALOGUE_BINDING.json').read_text(encoding='utf-8'))['entries'][0]['entry_id']; revise = lambda text: dr.apply(ws.Workspace(self.proj), 'PAGE_002', [{'op': 'replace', 'entry_id': eid, 'text': text}])
        revise('A NEW LINE IN ITS PLACE'); self.assertEqual(dm.script_currentness(self.proj, 'PAGE_002')['state'], 'CURRENT')
        revise('A line that is in no script'); self.assertEqual(dm.script_currentness(self.proj, 'PAGE_002')['state'], 'SCRIPT_CHANGED', 'an edited line is checked too')
        self.assertIn('SCRIPT_DOES_NOT_HOLD', agent(self.proj, 'document.link_page', ok=False, project_id=PID, page='PAGE_002', document='SCRIPT', version_id=v1))
        for _ in range(2): agent(self.proj, 'lettering.undo', **at())
        relinked = agent(self.proj, 'document.link_page', project_id=PID, page='PAGE_001', document='SCRIPT', version_id=v2); self.assertIsNotNone(relinked['replaces_link_sha256'], 'a page may be linked again')
        st = self.studio(); r = agent(self.proj, 'decision.request', kind='DOCUMENT_APPOINT', document='SCRIPT', version_id=v1)
        self.assertEqual(r['about']['pages_that_would_change'], [], 'going back to v1 makes PAGE_002 match again')

    # ---- entry points, compatibility, privacy ---------------------------------------------------------------------
    def test_cli_catalog_backup_and_feedback(self):
        pk = package(self.tmp / 'pkg', [('NOTES', 'NOTE', [('v1', b'note\n', {})], 'v1')])
        r = subprocess.run([PY, '-m', 'sandwich_studio', 'document', 'import-check', '--package', str(pk)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=600); self.assertEqual(r.returncode, 0, r.stderr)
        dm.import_documents(self.proj, pk)
        from sandwich_studio import server
        if server.LEASE is not None: server.LEASE.close(); server.LEASE = None
        r = subprocess.run([PY, '-m', 'sandwich_studio', 'document', 'list', '--project', str(self.proj)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=600); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)[0]['current_by'], 'IMPORTED_LABEL')
        ops = actions.catalog()['operations']; self.assertEqual({ops[n]['class'] for n in ('document.list', 'document.show', 'document.read', 'document.diff', 'document.page_map', 'document.consequences', 'document.import_check')}, {'READ'})
        self.assertEqual({ops[n]['class'] for n in ('document.import', 'document.create', 'document.add_version')}, {'IMPORT_SOURCE'})
        z = self.tmp / 'b.zip'; backup.make(self.proj, dest=z); home = self.tmp / 'home'; home.mkdir(); backup.restore(z, home)
        back = next(p for p in home.iterdir() if (p / 'sandwich-project.json').is_file()); self.assertEqual(dm.Store(back).list(), dm.Store(self.proj).list())
        loose = self.tmp / 'loose' / 'sources'; shutil.copytree(self.proj / dm.BASE, loose / 'documents')
        self.assertIsNotNone(feedback.studio_inside(str(loose.parent))); self.assertIsNotNone(feedback.studio_inside(str(pk)))


if __name__ == '__main__': unittest.main()
