"""Import contract for existing lettering pages (WP09): `page import-check` / `page import-existing` and the agent
operations page.import_check / page.import_existing. Synthetic data only: the demo comic is the "existing" comic, and
packages are made from it here.

Checks: a valid package imports as a TEST_ONLY draft that draws exactly like its reference and can be edited; nothing
is approved, selected, finalized or appointed; history stays evidence with its roles, relations and evidence quality;
hash conventions (raw, canonical LF, historical CRLF); every refusal leaves the project and the package unchanged;
the record is deterministic; absolute, outside and undeclared bindings, links, conflicts and cycles are refused;
documented record conversion is recomputed; import packages are protected by the feedback check."""
import copy, hashlib, json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
from support import PRODUCT, PY, Service
from sandwich_studio import project_init, import_contract as ic, workspace as ws, approvals, feedback, actions
from sandwich_lettering import dialogue_extensions as dx
from PIL import Image

P = 'PAGE_001'


def H(b): return hashlib.sha256(b).hexdigest().upper()
def jb(v): return (json.dumps(v, indent=1, ensure_ascii=False) + '\n').encode('utf-8')


def tree(root):
    out = {}
    for p in sorted(Path(root).rglob('*')):
        if p.is_file() and not p.relative_to(root).as_posix().startswith('cache/'): out[p.relative_to(root).as_posix()] = H(p.read_bytes())
    return out


def scene_of(root, page):
    r = subprocess.run([PY, '-m', 'sandwich_lettering.import_check', '--project', str(root), '--page', page], cwd=str(PRODUCT), capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr; return json.loads(r.stdout)


class Pkg:
    """Builds a package folder from a page of the source comic."""
    def __init__(self, src, dest, page=P):
        self.src, self.dir, self.page = Path(src), Path(dest), page
        st = json.loads((self.src / 'pages' / page / 'INITIAL_STATE.json').read_text(encoding='utf-8'))
        art = (self.src / st['registration']['source']['path']).read_bytes()
        self.art = art; reg = dict(st['registration'], source={'path': f'assets/art/{H(art)}.png', 'sha256': H(art)})
        st['registration'] = reg; st['registration_hash'] = ws.digest(reg); self.state = st
        self.binding = (self.src / 'pages' / page / 'DIALOGUE_BINDING.json').read_bytes()
        self.page_files, self.conversions, self.evidence, self.history = [], [], [], []
        self.extra = {}; self.reference = None; self.page_meta = {'id': page, 'title': 'Imported page'}

    def page_file(self, name, data):
        self.put('files/page/' + name, data); self.page_files.append({'file': 'files/page/' + name, 'sha256': H(data)})
        return {'path': f'pages/{self.page}/imported/{H(data)}{Path(name).suffix.lower()}', 'sha256': H(data)}

    def put(self, rel, data):
        p = self.dir / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)

    def write(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        self.put('files/art.png', self.art); sb = jb(self.state); self.put('files/state.json', sb); self.put('files/DIALOGUE_BINDING.json', self.binding)
        m = {'schema': ic.PACKAGE_SCHEMA, 'page': self.page_meta, 'source': {'label': 'Synthetic legacy comic', 'tool': 'test fixture'},
             'artwork': {'file': 'files/art.png', 'sha256': H(self.art)}, 'state': {'file': 'files/state.json', 'sha256': H(sb)},
             'dialogue_binding': {'file': 'files/DIALOGUE_BINDING.json', 'sha256': H(self.binding)}}
        for k in ('page_files', 'conversions', 'evidence', 'history'):
            if getattr(self, k): m[k] = getattr(self, k)
        if self.reference: m['reference'] = self.reference
        m.update(self.extra); self.put(ic.MANIFEST, jb(m)); return self.dir


class ImportContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp(prefix='studio import contract '))
        cls.src = project_init.demo(cls.base / 'legacy comic')
        cls.ref = scene_of(cls.src, P)
        cls.src_before = tree(cls.src)

    @classmethod
    def tearDownClass(cls):
        try: assert tree(cls.src) == cls.src_before, 'the source comic must never change'
        finally: shutil.rmtree(cls.base, ignore_errors=True)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='import case ', dir=self.base)); self.n = 0

    def target(self):
        self.n += 1; root, _ = project_init.skeleton(self.tmp / f'new studio comic {self.n}', 'IMPORTED_COMIC', 'Imported comic'); return root

    def pkg(self, name='package'): return Pkg(self.src, self.tmp / name)

    def refused(self, folder, code, root=None):
        root = root or self.target(); before, pb = tree(root), tree(folder)
        with self.assertRaisesRegex(ValueError, code): ic.import_page(root, folder)
        after = tree(root)
        extra = {k for k in after if k not in before and not k.startswith(('assets/art/', 'assets/IMPORTS.jsonl', 'cache/'))}
        self.assertEqual(extra, set(), 'a refused import leaves nothing behind but the content-addressed artwork copy')
        self.assertEqual({k: v for k, v in after.items() if k in before}, before, 'nothing that was there changes'); self.assertEqual(tree(folder), pb, 'the package is only read')
        self.assertEqual(json.loads((root / 'sandwich-project.json').read_text(encoding='utf-8'))['pages'], {})

    # ---- the whole import ------------------------------------------------------------------------------------------
    def test_valid_import_draws_like_its_reference_is_editable_and_decides_nothing(self):
        k = self.pkg(); k.reference = {'svg_sha256': self.ref['svg_sha256']}; folder = k.write(); pkg_before = tree(folder)
        root = self.target(); r = ic.import_page(root, folder)
        self.assertEqual(tree(folder), pkg_before)
        self.assertEqual((r['page'], r['review_state'], r['render']['reference']['svg']), (P, 'WORKING', 'MATCH'))
        w = ws.Workspace(root); self.assertEqual(w.page_ids(), [P]); pv = w.page(P)
        self.assertEqual((pv['review_state'], pv['lettering']['state']), ('WORKING', 'NOT_STARTED'))
        self.assertEqual(approvals.Approvals(w).head(P)['status'], 'NO_DECISIONS', 'an import never creates an approval')
        self.assertFalse((root / 'selected').exists() and any((root / 'selected').iterdir()))
        rec = json.loads((root / r['record']).read_text(encoding='utf-8'))
        self.assertEqual((rec['schema'], rec['creates_studio_decisions'], rec['review_state_after_import']), (ic.RECORD_SCHEMA, False, 'WORKING'))
        self.assertTrue(rec['acceptance'].startswith('NOT_ACCEPTED'))
        self.assertEqual(rec['validation']['svg_sha256'], self.ref['svg_sha256'])
        self.assertEqual((root / 'pages' / P / 'DIALOGUE_BINDING.json').read_bytes(), k.binding, 'the dialogue binding is kept byte for byte')
        self.assertEqual(json.loads((root / 'pages' / P / 'INITIAL_STATE.json').read_bytes()), k.state)
        self.assertNotIn('import', json.loads((root / 'sandwich-project.json').read_text(encoding='utf-8'))['pages'][P], 'no new project field')
        for t in (root / r['record'], root / 'pages' / P / 'INITIAL_STATE.json'): self.assertNotIn(str(self.base), t.read_text(encoding='utf-8'), 'no absolute path')
        sv = Service(root).start()
        try:
            s0 = sv.state(); b = s0['state']['balloons'][0]
            status, m = sv.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [b['origin_micropt'][0] + 2000000, b['origin_micropt'][1]], 'base_hash': s0['head']['hash'], 'revision': s0['head']['revision']})
            self.assertEqual(status, 200, m)
        finally: sv.stop()

    def test_record_is_deterministic_and_reimport_is_refused(self):
        k = self.pkg(); k.reference = {'svg_sha256': self.ref['svg_sha256']}; folder = k.write()
        a, b = self.target(), self.target(); ra = ic.import_page(a, folder); rb = ic.import_page(b, folder)
        self.assertEqual((a / ra['record']).read_bytes(), (b / rb['record']).read_bytes())
        with self.assertRaisesRegex(ValueError, 'IMPORT_PAGE_EXISTS'): ic.import_page(a, folder)

    def test_scene_reference_difference_is_an_open_question_not_silent(self):
        k = self.pkg(); k.reference = {'svg_sha256': self.ref['svg_sha256'], 'scene_sha256': 'A' * 64}; root = self.target()
        r = ic.import_page(root, k.write())
        self.assertEqual(r['render']['reference'], {'svg': 'MATCH', 'scene': 'DIFFERENT'})
        self.assertTrue(any(q['question'].startswith('REFERENCE_SCENE_DIAGNOSTICS_DIFFER') for q in r['open_questions']))

    def test_lettering_options_travel_with_the_page_and_are_recorded(self):
        k = self.pkg(); k.page_meta['lettering_options'] = {'tail_avoids_other_balloons': True}; root = self.target()
        r = ic.import_page(root, k.write())
        self.assertEqual(json.loads((root / 'sandwich-project.json').read_text(encoding='utf-8'))['pages'][P]['lettering_options'], {'tail_avoids_other_balloons': True})
        self.assertEqual(json.loads((root / r['record']).read_text(encoding='utf-8'))['lettering_options'], {'tail_avoids_other_balloons': True})
        k2 = Pkg(self.src, self.tmp / 'bad options'); k2.page_meta['lettering_options'] = {'unknown_option': True}
        with self.assertRaisesRegex(ValueError, 'IMPORT_LETTERING_OPTIONS_INVALID'): ic.validate(k2.write())

    def test_a_page_with_connected_balloons_is_checked_like_the_editor(self):
        # the editor draws a connection with Node.js; the import's own check must bind it the same way
        k = self.pkg(); k.state['bubble_connections'] = {'PAGE_001_P1_B2': {'enabled': True, 'target_id': 'PAGE_001_P1_B1'}}
        k.page_meta['lettering_options'] = {'tail_avoids_other_balloons': True}; root = self.target()
        r = ic.import_page(root, k.write())
        self.assertEqual(r['page'], P); self.assertEqual(json.loads((root / 'pages' / P / 'INITIAL_STATE.json').read_bytes())['bubble_connections'], k.state['bubble_connections'])
        self.assertEqual(scene_of(root, P)['svg_sha256'], json.loads((root / r['record']).read_text(encoding='utf-8'))['validation']['svg_sha256'], 'the record holds the scene the editor computes')
        sv = Service(root).start()
        try: self.assertEqual(sv.state()['state']['bubble_connections'], k.state['bubble_connections'])
        finally: sv.stop()

    def test_a_binding_from_an_older_editor_need_not_name_its_page(self):
        # older editors wrote DIALOGUE_BINDING.json without `page`; it is kept byte for byte, so it is not rewritten
        k = self.pkg('binding without page'); b = json.loads(k.binding); self.assertEqual(b.pop('page'), P); k.binding = jb(b); root = self.target()
        r = ic.import_page(root, k.write()); self.assertEqual((root / 'pages' / P / 'DIALOGUE_BINDING.json').read_bytes(), k.binding); self.assertEqual(r['page'], P)
        k2 = self.pkg('binding of another page'); b['page'] = 'PAGE_999'; k2.binding = jb(b)
        with self.assertRaisesRegex(ValueError, 'IMPORT_DIALOGUE_BINDING_INVALID'): ic.validate(k2.write())
        k3 = self.pkg('binding with no page'); b['page'] = None; k3.binding = jb(b)
        with self.assertRaisesRegex(ValueError, 'IMPORT_DIALOGUE_BINDING_INVALID'): ic.validate(k3.write())

    def test_the_studios_own_node_is_used_when_it_is_not_on_the_path(self):
        # the Studio passes its configured Node.js (agent context / --node); the check must not depend on PATH
        node = shutil.which('node'); self.assertTrue(node); k = self.pkg('explicit node'); root = self.target()
        path = os.pathsep.join(p for p in os.environ['PATH'].split(os.pathsep) if not (Path(p) / Path(node).name).is_file())
        with mock.patch.dict(os.environ, {'PATH': path}):
            os.environ.pop('SANDWICH_STUDIO_NODE', None); self.assertIsNone(shutil.which('node'))
            with self.assertRaisesRegex(ValueError, 'IMPORT_PAGE_INVALID: import check: NODE_REQUIRED'): ic.import_page(root, k.write())
            self.assertEqual(ic.import_page(self.target(), k.dir, node=node)['page'], P)

    def test_a_binding_to_the_artwork_is_its_path_and_hash(self):
        # a record may describe the artwork with more fields (its dimensions); only the path and the hash bind
        k = self.pkg('art with dimensions'); art = dict(k.state['registration']['source'], dimensions=k.state['registration']['source_dimensions'])
        rec = {'schema': dx.EXTENSION, 'source_script_rewritten': False, 'base_dialogue_binding_sha256': H(k.binding), 'source_sha256': art['sha256'],
               'authorization': art, 'entries': [{'entry_id': 'X_1', 'panel': 1, 'reading_order': 9, 'speaker': 'S', 'text': 'T'}]}
        k.state['panel_dialogue_extension'] = k.page_file('EXTENSION.json', jb(rec)); ic.validate(k.write())
        k2 = self.pkg('art with another hash'); rec['authorization'] = dict(art, sha256='B' * 64)
        k2.state['panel_dialogue_extension'] = k2.page_file('EXTENSION.json', jb(rec))
        with self.assertRaisesRegex(ValueError, 'IMPORT_BINDING_NOT_IN_PACKAGE'): ic.validate(k2.write())
        k3 = self.pkg('art hash under another path'); rec['authorization'] = dict(art, path='assets/art/' + 'C' * 64 + '.png')
        k3.state['panel_dialogue_extension'] = k3.page_file('EXTENSION.json', jb(rec))
        with self.assertRaisesRegex(ValueError, 'IMPORT_BINDING_NOT_IN_PACKAGE'): ic.validate(k3.write())

    # ---- provenance references: historical paths kept inside the byte-for-byte dialogue binding ------------------
    def legacy_binding(self, k, **refs):
        b = json.loads(k.binding); b.update(refs); k.binding = jb(b); return k

    def test_a_historical_reference_in_the_kept_binding_is_provenance_never_followed(self):
        script = b'SYNTHETIC SCRIPT v1 (not in the package).\n'; src = {'path': 'LEGACY/SCRIPTS/SCRIPT_v1.md', 'sha256': H(script)}
        k = self.legacy_binding(self.pkg('undeclared'), source=src)
        with self.assertRaisesRegex(ValueError, 'IMPORT_BINDING_NOT_IN_PACKAGE: dialogue_binding.source .*provenance_references'): ic.validate(k.write())
        k = self.legacy_binding(self.pkg('declared'), source=src); k.extra['provenance_references'] = [dict(src, where='dialogue_binding.source')]
        root = self.target(); before = tree(root); r = ic.import_page(root, k.write())
        self.assertEqual((root / 'pages' / P / 'DIALOGUE_BINDING.json').read_bytes(), k.binding, 'the binding is kept byte for byte')
        rec = json.loads((root / r['record']).read_text(encoding='utf-8'))
        self.assertEqual(rec['provenance_references'], [{'where': 'dialogue_binding.source', 'path': src['path'], 'sha256': src['sha256'], 'active': False, 'target': 'NOT_IN_PROJECT', 'meaning': ic.NOT_FOLLOWED}])
        self.assertIn({'provenance': 'dialogue_binding.source', 'question': 'PROVENANCE_TARGET_NOT_IN_PACKAGE: a historical reference whose file the package does not hold as evidence'}, r['open_questions'])
        self.assertFalse((root / src['path']).exists(), 'nothing was made at the historical path'); self.assertFalse(any(k_.startswith('LEGACY/') for k_ in tree(root)))
        self.assertEqual(approvals.Approvals(ws.Workspace(root)).head(P)['status'], 'NO_DECISIONS')
        sv = Service(root).start()  # the editor opens the page without the historical file: it is not a dependency
        try: self.assertEqual(sv.state()['state']['page'], P)
        finally: sv.stop()

    def test_a_provenance_reference_may_name_its_evidence_copy(self):
        script = b'SYNTHETIC SCRIPT v2.\n'; src = {'path': 'LEGACY/SCRIPTS/SCRIPT_v2.md', 'sha256': H(script)}
        k = self.legacy_binding(self.pkg('with evidence'), source=src); k.put('files/evidence/script.md', script)
        k.evidence.append({'id': 'SCRIPT_V2', 'file': 'files/evidence/script.md', 'sha256': src['sha256'], 'hash_convention': 'RAW_BYTES', 'historical': True, 'recorded_path': src['path']})
        k.extra['provenance_references'] = [dict(src, where='dialogue_binding.source', evidence='SCRIPT_V2', note='the script the page was lettered from')]
        root = self.target(); r = ic.import_page(root, k.write()); rec = json.loads((root / r['record']).read_text(encoding='utf-8'))
        ref = rec['provenance_references'][0]; self.assertEqual((ref['active'], ref['target']['evidence']), (False, 'SCRIPT_V2'))
        self.assertEqual((root / ref['target']['path']).read_bytes(), script); self.assertFalse(any('provenance' in q for q in r['open_questions']))
        k2 = self.legacy_binding(self.pkg('evidence of another file'), source=src); k2.put('files/evidence/other.md', b'other\n')
        k2.evidence.append({'id': 'OTHER', 'file': 'files/evidence/other.md', 'sha256': H(b'other\n'), 'hash_convention': 'RAW_BYTES'})
        k2.extra['provenance_references'] = [dict(src, where='dialogue_binding.source', evidence='OTHER')]
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_EVIDENCE_DIFFERS'): ic.validate(k2.write())
        k3 = self.legacy_binding(self.pkg('unknown evidence'), source=src); k3.extra['provenance_references'] = [dict(src, where='dialogue_binding.source', evidence='NOPE')]
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_EVIDENCE_UNKNOWN'): ic.validate(k3.write())

    def test_provenance_references_are_refused_where_they_would_be_bindings_or_live_paths(self):
        src = {'path': 'LEGACY/SCRIPT.md', 'sha256': 'D' * 64}
        def case(name, decl, **binding):
            k = self.legacy_binding(self.pkg(name), **binding); k.extra['provenance_references'] = decl; return k.write()
        bad = ('C:/legacy/SCRIPT.md', '/legacy/SCRIPT.md', '../SCRIPT.md', 'Users/someone/SCRIPT.md', 'legacy\\SCRIPT.md', '//server/share/SCRIPT.md', 'C:legacy/SCRIPT.md',
               '~/SCRIPT.md', '$HOME/SCRIPT.md', '%USERPROFILE%/SCRIPT.md', 'Users./someone/SCRIPT.md', 'Documents and Settings/someone/SCRIPT.md', 'home/someone/x.md',
               'a/./SCRIPT.md', 'a//SCRIPT.md', '.', 'con', 'legacy/aux.md', '\uff35\uff33\uff25\uff32\uff33/someone/x.md', '${HOME}/x.md', 'C\uff1a/x.md', 'legacy/con .md')
        for n, bad_path in enumerate(bad):
            with self.subTest(path=bad_path), self.assertRaisesRegex(ValueError, 'IMPORT_RECORDED_PATH_NOT_RELATIVE'):
                ic.validate(case(f'path {n}', [dict(src, path=bad_path, where='dialogue_binding.source')], source=dict(src, path=bad_path)))
        for n, good in enumerate(('LEGACY/SCRIPTS/', 'LEGACY/SCRIPT~1.md', 'LEGACY/notes.md~', 'LEGACY/100%_final.md', 'LEGACY/v1.2/contract.md', 'LEGACY/console/Jos\u00e9.md')):  # a folder with one /; names may hold ~ $ %
            with self.subTest(path=good): ok = dict(src, path=good); ic.validate(case(f'good {n}', [dict(ok, where='dialogue_binding.source')], source=ok))
        k = self.pkg('art path other hash'); art = k.state['registration']['source']; k = self.legacy_binding(k, source=dict(art, sha256='E' * 64)); k.extra['provenance_references'] = [dict(art, sha256='E' * 64, where='dialogue_binding.source')]
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_REFERENCE_IS_A_PACKAGE_FILE'): ic.validate(k.write())
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_REFERENCE_PLACE_INVALID'): ic.validate(case('place', [dict(src, where='dialogue_binding.a b')], **{'a b': src}))
        with self.assertRaisesRegex(ValueError, 'IMPORT_BINDING_PLACE_AMBIGUOUS'): ic.validate(case('ambiguous', [dict(src, where='dialogue_binding.a.b')], **{'a.b': src, 'a': {'b': src}}))
        k = self.pkg('package file'); ref = k.page_file('NOTE.txt', b'synthetic note\n'); k = self.legacy_binding(k, source=ref); k.extra['provenance_references'] = [dict(ref, where='dialogue_binding.source')]
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_REFERENCE_IS_A_PACKAGE_FILE'): ic.validate(k.write())
        b = json.loads(self.pkg('entries').binding); b['entries'][0]['source'] = src
        k = self.pkg('in entries'); k.binding = jb(b); k.extra['provenance_references'] = [dict(src, where='dialogue_binding.entries[0].source')]
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_REFERENCE_IN_AN_ACTIVE_PART'): ic.validate(k.write())
        k = self.pkg('in entries undeclared'); k.binding = jb(b)
        with self.assertRaisesRegex(ValueError, 'IMPORT_BINDING_NOT_IN_PACKAGE: dialogue_binding.entries'): ic.validate(k.write())
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_REFERENCE_IN_AN_ACTIVE_PART'): ic.validate(case('story', [dict(src, where='dialogue_binding.story_source')], story_source=src))
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_REFERENCE_NOT_ALLOWED_HERE'): ic.validate(case('in state', [dict(src, where='state.panel_dialogue_extension')], source=src))
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_REFERENCE_NOT_FOUND'): ic.validate(case('absent', [dict(src, where='dialogue_binding.closure')]))
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_REFERENCE_DIFFERS'): ic.validate(case('other hash', [dict(src, sha256='E' * 64, where='dialogue_binding.source')], source=src))
        with self.assertRaisesRegex(ValueError, 'IMPORT_PROVENANCE_REFERENCE_INVALID_OR_DUPLICATE'): ic.validate(case('twice', [dict(src, where='dialogue_binding.source')] * 2, source=src))
        with self.assertRaisesRegex(ValueError, 'IMPORT_MANIFEST_UNKNOWN_FIELD'): ic.validate(case('extra field', [dict(src, where='dialogue_binding.source', active=True)], source=src))

    def test_research_features_extension_border_layer_and_converted_record(self):
        k = self.pkg(); st = k.state
        order = k.page_file('HUMAN_ORDER.txt', b'TEST ACTION (synthetic): HUMAN adds one line to panel 2.\n')
        entry = {'entry_id': 'PAGE_001_P2_B4', 'panel': 2, 'reading_order': 4, 'speaker': 'Ottilie Brask', 'text': 'Keep the lamp lit, Pim.'}
        original = {'schema': dx.RESEARCH_EXTENSION, 'source_script_rewritten': False, 'original_dialogue_binding_sha256': H(k.binding), 'entry': entry,
                    'human_order': order, 'source_sha256': st['registration']['source']['sha256'], 'scope': 'synthetic', 'artwork_changed': False}
        ob = jb(original); k.page_file('EXTENSION_RESEARCH.json', ob)
        converted = jb(dx.convert_research_extension(original, H(k.binding))); conv = k.page_file('EXTENSION.json', converted)
        k.conversions = [{'converter': ic.EXTENSION_CONVERTER, 'original': 'files/page/EXTENSION_RESEARCH.json', 'converted': 'files/page/EXTENSION.json'}]
        b = copy.deepcopy(st['balloons'][2]); b.update(id=entry['entry_id'], text=entry['text'], order=4, origin_micropt=[60000000, 200000000]); b['expressive'] = dict(b['expressive'], text_sha256=H(entry['text'].encode()))
        st['balloons'].append(b); st['panel_dialogue_extension'] = conv
        im = Image.new('RGBA', tuple(st['registration']['source_dimensions']), (0, 0, 0, 0)); im.paste((200, 30, 30, 255), (0, 0, 20, 20)); import io; bio = io.BytesIO(); im.save(bio, 'PNG')
        border = k.page_file('BORDER.png', bio.getvalue())
        st['panel_border_layer'] = {'schema': 'PANEL_BORDER_LAYER/v1', 'asset': border, 'source_sha256': st['registration']['source']['sha256'], 'registration_hash': st['registration_hash']}
        folder = k.write(); root = self.target(); r = ic.import_page(root, folder)
        self.assertEqual(r['balloons'], 4); rec = json.loads((root / r['record']).read_text(encoding='utf-8'))
        self.assertEqual([c['verified'] for c in rec['conversions']], [True])
        for f in rec['files']['page_files']: self.assertEqual(H((root / f['path']).read_bytes()), f['sha256'])
        # a converted record that is not exactly what the converter makes is refused
        k2 = Pkg(self.src, self.tmp / 'bad conversion'); k2.state = copy.deepcopy(st); k2.page_files = []
        k2.page_file('HUMAN_ORDER.txt', b'TEST ACTION (synthetic): HUMAN adds one line to panel 2.\n'); k2.page_file('EXTENSION_RESEARCH.json', ob)
        bad = json.loads(converted); bad['entries'][0]['text'] = 'Keep the lamp lit.'; bc = k2.page_file('EXTENSION.json', jb(bad)); k2.page_file('BORDER.png', bio.getvalue())
        k2.state['panel_dialogue_extension'] = bc; k2.conversions = k.conversions
        with self.assertRaisesRegex(ValueError, 'IMPORT_CONVERSION_DIFFERS'): ic.validate(k2.write())

    def test_silent_page(self):
        k = self.pkg(); k.state['balloons'] = []; k.state['silent_page'] = True
        bd = json.loads(k.binding); bd['entries'] = []; k.binding = jb(bd)
        root = self.target(); r = ic.import_page(root, k.write()); self.assertEqual(r['balloons'], 0)

    # ---- history: evidence only -------------------------------------------------------------------------------------
    def history_pkg(self, name='history'):
        k = Pkg(self.src, self.tmp / name)
        lf = b'{"status": "HUMAN_REVIEW_APPROVED", "revision": 1}\n'; crlf_now = b'Selection record\r\nline two\r\n'; legacy = b'Old final record\r\nline two\r\n'
        k.put('files/evidence/event1.json', lf); k.put('files/evidence/event1-copy.json', lf); k.put('files/evidence/selection.md', crlf_now); k.put('files/evidence/final.md', legacy)
        k.evidence = [{'id': 'EV_EVENT_1', 'file': 'files/evidence/event1.json', 'sha256': H(lf), 'hash_convention': 'RAW_BYTES', 'recorded_path': 'approvals/page1/event1.json'},
                      {'id': 'EV_EVENT_1_COPY', 'file': 'files/evidence/event1-copy.json', 'sha256': H(lf), 'hash_convention': 'RAW_BYTES'},
                      {'id': 'EV_SELECTION', 'file': 'files/evidence/selection.md', 'sha256': H(crlf_now.replace(b'\r\n', b'\n')), 'hash_convention': 'CANONICAL_LF_UTF8_V1'},
                      {'id': 'EV_FINAL', 'file': 'files/evidence/final.md', 'sha256': H(legacy), 'hash_convention': 'LEGACY_RAW_CRLF_UTF8_V0', 'historical': True}]
        page = [{'type': 'PAGE', 'id': P}]
        k.history = [
            {'id': 'H_EVENT_1', 'kind': 'APPROVAL_EVENT', 'subjects': page, 'historical_label': 'HUMAN review approved (revision 1)', 'authority_status': 'HISTORICAL', 'evidence_status': 'VERIFIED', 'evidence': ['EV_EVENT_1'],
             'relations': [{'type': 'SAME_CONTENT_AS', 'target': 'H_EVENT_1_COPY'}]},
            {'id': 'H_EVENT_1_COPY', 'kind': 'APPROVAL_EVENT', 'subjects': page, 'historical_label': 'copy kept elsewhere', 'authority_status': 'HISTORICAL', 'evidence_status': 'VERIFIED', 'evidence': ['EV_EVENT_1_COPY']},
            {'id': 'H_SELECTION', 'kind': 'SELECTION_RECORD', 'subjects': page, 'historical_label': 'SELECTED - page review approved', 'authority_status': 'CURRENT_PER_HUMAN_DECISION', 'decision_ref': 'HUMAN decision D-TEST-1',
             'evidence_status': 'VERIFIED', 'evidence': ['EV_SELECTION'], 'relations': [{'type': 'SUPERSEDES', 'target': 'H_FINAL'}]},
            {'id': 'H_FINAL', 'kind': 'FINAL_RECORD', 'subjects': page, 'historical_label': 'FINAL_APPROVED (earlier artwork)', 'authority_status': 'SUPERSEDED_PER_HUMAN_DECISION', 'decision_ref': 'HUMAN decision D-TEST-2', 'evidence_status': 'VERIFIED', 'evidence': ['EV_FINAL']},
            {'id': 'H_ID_MASTER', 'kind': 'MASTER_APPROVAL', 'subjects': [{'type': 'CHARACTER', 'id': 'OTTILIE_BRASK'}], 'role': 'IDENTITY', 'historical_label': 'identity master approved', 'authority_status': 'CURRENT_PER_HUMAN_DECISION', 'decision_ref': 'D-TEST-3', 'evidence_status': 'UNVERIFIED'},
            {'id': 'H_DESIGN_MASTER', 'kind': 'MASTER_APPROVAL', 'subjects': [{'type': 'CHARACTER', 'id': 'OTTILIE_BRASK'}], 'role': 'DESIGN', 'historical_label': 'design authority', 'authority_status': 'CURRENT_PER_HUMAN_DECISION', 'decision_ref': 'D-TEST-3', 'evidence_status': 'UNVERIFIED'},
            {'id': 'H_SHARED_DESIGN', 'kind': 'MASTER_APPROVAL', 'subjects': [{'type': 'CHARACTER', 'id': 'PIM'}, {'type': 'CHARACTER', 'id': 'PIM_TWIN'}], 'role': 'DESIGN', 'historical_label': 'one shared design authority', 'authority_status': 'CURRENT_PER_HUMAN_DECISION', 'decision_ref': 'D-TEST-3', 'evidence_status': 'UNVERIFIED'},
            {'id': 'H_SCRIPT_V8', 'kind': 'DOCUMENT_VERSION', 'subjects': [{'type': 'DOCUMENT', 'id': 'SCRIPT_A'}], 'historical_label': 'v0.8', 'authority_status': 'HISTORICAL', 'evidence_status': 'MISSING',
             'relations': [{'type': 'PREDECESSOR_OF', 'target': 'H_SCRIPT_V9_BRANCH'}, {'type': 'PREDECESSOR_OF', 'target': 'H_SCRIPT_V10'}]},
            {'id': 'H_SCRIPT_V9_BRANCH', 'kind': 'DOCUMENT_VERSION', 'subjects': [{'type': 'DOCUMENT', 'id': 'SCRIPT_A'}], 'historical_label': 'v0.9 (branch only)', 'authority_status': 'HISTORICAL', 'evidence_status': 'UNVERIFIED',
             'relations': [{'type': 'PARALLEL_SUCCESSOR_OF', 'target': 'H_SCRIPT_V10'}]},
            {'id': 'H_SCRIPT_V10', 'kind': 'DOCUMENT_VERSION', 'subjects': [{'type': 'DOCUMENT', 'id': 'SCRIPT_A'}], 'historical_label': 'v0.10', 'authority_status': 'CURRENT_PER_HUMAN_DECISION', 'decision_ref': 'D-TEST-5', 'evidence_status': 'UNVERIFIED'},
            {'id': 'H_UNKNOWN', 'kind': 'OTHER', 'subjects': [{'type': 'PROJECT', 'id': 'LEGACY'}], 'historical_label': 'a standing authorization', 'authority_status': 'UNRESOLVED', 'evidence_status': 'MISSING'}]
        return k

    def test_history_is_kept_as_evidence_with_roles_relations_conventions_and_open_questions(self):
        k = self.history_pkg(); folder = k.write(); root = self.target(); r = ic.import_page(root, folder)
        rec = json.loads((root / r['record']).read_text(encoding='utf-8')); ev = {e['id']: e for e in rec['evidence']}
        self.assertEqual({i: e['matched_convention'] for i, e in ev.items()}, {'EV_EVENT_1': 'RAW_BYTES', 'EV_EVENT_1_COPY': 'RAW_BYTES', 'EV_SELECTION': 'CANONICAL_LF_UTF8_V1', 'EV_FINAL': 'LEGACY_RAW_CRLF_UTF8_V0'})
        for e in ev.values(): self.assertEqual(H((root / e['path']).read_bytes()), e['raw_sha256'], 'stored byte for byte')
        self.assertEqual((root / ev['EV_SELECTION']['path']).read_bytes(), b'Selection record\r\nline two\r\n')
        self.assertEqual(ev['EV_EVENT_1']['path'], ev['EV_EVENT_1_COPY']['path'], 'one content, stored once'); self.assertEqual(list(rec['same_content'].values()), [['EV_EVENT_1', 'EV_EVENT_1_COPY']])
        hs = {h['id']: h for h in rec['history']}
        self.assertEqual((hs['H_FINAL']['authority_status'], hs['H_SELECTION']['authority_status']), ('SUPERSEDED_PER_HUMAN_DECISION', 'CURRENT_PER_HUMAN_DECISION'))
        self.assertTrue(all(h['meaning'] == ic.NOT_A_DECISION for h in rec['history']))
        self.assertEqual([s['id'] for s in hs['H_SHARED_DESIGN']['subjects']], ['PIM', 'PIM_TWIN'])
        qs = {(q.get('history') or q.get('evidence') or q.get('page'), q['question']) for q in rec['open_questions']}
        self.assertIn(('H_UNKNOWN', 'AUTHORITY_UNRESOLVED'), qs); self.assertIn(('H_SCRIPT_V8', 'EVIDENCE_MISSING'), qs); self.assertIn(('EV_FINAL', 'BOUND_ONLY_BY_THE_HISTORICAL_CRLF_CONVENTION'), qs)
        w = ws.Workspace(root); self.assertEqual(approvals.Approvals(w).head(P)['status'], 'NO_DECISIONS', 'a historical SELECTED/FINAL never becomes a Studio decision')
        self.assertEqual(w.page(P)['review_state'], 'WORKING'); self.assertEqual(w.masters()['masters'], [], 'no master is created or appointed')

    def test_history_refusals(self):
        def bad(change, code, name):
            k = self.history_pkg(name); change(k)
            with self.assertRaisesRegex(ValueError, code): ic.validate(k.write())
        def conflict(k): k.history.append(dict(k.history[2], id='H_SELECTION_2'))
        bad(conflict, 'IMPORT_HISTORY_CONFLICTING_CURRENT', 'c1')
        def marked(k):
            k.history.append(dict(k.history[2], id='H_SELECTION_2', evidence_status='CONFLICTING')); k.history[2] = dict(k.history[2], evidence_status='CONFLICTING')
        k = self.history_pkg('c2'); marked(k); self.assertIn({'history': 'H_SELECTION_2', 'question': 'EVIDENCE_CONFLICTING'}, ic.report(ic.validate(k.write()))['open_questions'])
        bad(lambda k: k.history[9].update(relations=[{'type': 'PREDECESSOR_OF', 'target': 'H_SCRIPT_V8'}]), 'IMPORT_HISTORY_CYCLE', 'c3')
        bad(lambda k: k.history[2].pop('decision_ref'), 'IMPORT_HISTORY_DECISION_REFERENCE_MISSING', 'c4')
        bad(lambda k: k.history[0].update(evidence=['NOPE']), 'IMPORT_HISTORY_EVIDENCE_UNKNOWN', 'c5')
        bad(lambda k: k.history[0].update(relations=[{'type': 'PREDECESSOR_OF', 'target': 'NOPE'}]), 'IMPORT_HISTORY_RELATION_TARGET_UNKNOWN', 'c6')
        bad(lambda k: k.history[0].update(studio_status='FINAL'), 'IMPORT_MANIFEST_UNKNOWN_FIELD', 'c7')
        bad(lambda k: k.history[0].update(authority_status='FINAL'), 'IMPORT_HISTORY_AUTHORITY_UNKNOWN', 'c8')
        bad(lambda k: k.history[7].update(evidence=['EV_EVENT_1']), 'IMPORT_HISTORY_MISSING_WITH_EVIDENCE', 'c9')
        bad(lambda k: k.history[0].update(evidence=[]), 'IMPORT_HISTORY_VERIFIED_WITHOUT_EVIDENCE', 'c10')
        bad(lambda k: k.history.append(dict(k.history[0])), 'IMPORT_HISTORY_ID_INVALID_OR_DUPLICATE', 'c11')

    def test_hash_conventions(self):
        crlf = b'a\r\nb\r\n'; lf = b'a\nb\n'
        self.assertEqual(ic.matched_convention(crlf, H(lf), 'CANONICAL_LF_UTF8_V1', False), 'CANONICAL_LF_UTF8_V1')
        self.assertEqual(ic.matched_convention(lf, H(lf), 'CANONICAL_LF_UTF8_V1', False), 'CANONICAL_LF_UTF8_V1', 'LF and CRLF of the same text have one identity')
        with self.assertRaisesRegex(ValueError, 'IMPORT_FILE_HASH_MISMATCH'): ic.matched_convention(b'a\r\nc\r\n', H(lf), 'CANONICAL_LF_UTF8_V1', False)
        with self.assertRaisesRegex(ValueError, 'IMPORT_TEXT_MIXED_NEWLINES'): ic.matched_convention(b'a\r\nb\n', H(lf), 'CANONICAL_LF_UTF8_V1', False)
        with self.assertRaisesRegex(ValueError, 'IMPORT_TEXT_LONE_CR'): ic.matched_convention(b'a\rb', H(lf), 'CANONICAL_LF_UTF8_V1', False)
        with self.assertRaisesRegex(ValueError, 'IMPORT_TEXT_NOT_UTF8'): ic.matched_convention(b'\xff\xfe', H(lf), 'CANONICAL_LF_UTF8_V1', False)
        self.assertEqual(ic.matched_convention(lf, H(crlf), 'LEGACY_RAW_CRLF_UTF8_V0', True), 'LEGACY_RAW_CRLF_UTF8_V0')
        with self.assertRaisesRegex(ValueError, 'IMPORT_LEGACY_CONVENTION_NEEDS_HISTORICAL_RECORD'): ic.matched_convention(crlf, H(crlf), 'LEGACY_RAW_CRLF_UTF8_V0', False)
        with self.assertRaisesRegex(ValueError, 'IMPORT_FILE_HASH_MISMATCH'): ic.matched_convention(crlf, H(lf), 'RAW_BYTES', False)
        with self.assertRaisesRegex(ValueError, 'IMPORT_HASH_CONVENTION_UNKNOWN'): ic.matched_convention(crlf, H(lf), 'EXACT_FILESYSTEM_TEXT', False)

    # ---- refusals of the page part -------------------------------------------------------------------------------
    def test_bindings_paths_and_shape_are_refused_and_nothing_changes(self):
        def case(name, change, code, full=False):
            k = self.pkg(name); change(k); folder = k.write()
            if full: self.refused(folder, code)
            else:
                with self.assertRaisesRegex(ValueError, code, msg=name): ic.validate(folder)
        case('absolute', lambda k: k.state.update(panel_image_scales={'P1': {'scale': 1, 'source': {'path': str(self.src / 'x.png'), 'sha256': 'A' * 64}}}), 'IMPORT_BINDING_NOT_IN_PACKAGE')
        case('outside', lambda k: k.state.update(panel_image_scales={'P1': {'scale': 1, 'source': {'path': '../elsewhere/x.png', 'sha256': 'A' * 64}}}), 'IMPORT_BINDING_NOT_IN_PACKAGE')
        case('linked worktree', lambda k: k.state.update(panel_image_scales={'P1': {'scale': 1, 'source': {'path': 'C:/other/worktree/x.png', 'sha256': 'A' * 64}}}), 'IMPORT_BINDING_NOT_IN_PACKAGE')
        case('not test only', lambda k: k.state.update(status='HUMAN_APPROVED'), 'IMPORT_STATE_NOT_TEST_ONLY')
        case('unknown feature', lambda k: k.state.update(magic_layer={}), 'IMPORT_STATE_FEATURE_UNSUPPORTED')
        case('wrong art', lambda k: k.state['registration'].update(source={'path': 'assets/art/other.png', 'sha256': 'B' * 64}), 'IMPORT_STATE_ARTWORK_NOT_THE_PACKAGE_ARTWORK')
        case('stale registration', lambda k: k.state.update(registration_hash='C' * 64), 'IMPORT_STATE_REGISTRATION_HASH_STALE')
        case('unknown field', lambda k: k.extra.update(approve=True), 'IMPORT_MANIFEST_UNKNOWN_FIELD')
        case('path source', lambda k: k.extra.update(source={'label': 'X:\\library\\comic', 'tool': 'x'}), 'IMPORT_SOURCE_LABEL_IS_A_PATH')
        case('full refusal', lambda k: setattr(k, 'reference', {'svg_sha256': 'D' * 64}), 'IMPORT_RENDER_DIFFERS_FROM_REFERENCE', full=True)
        k = self.pkg('typography'); k.state['font'] = {'path': 'assets/fonts/other.ttf', 'sha256': 'E' * 64}
        with self.assertRaisesRegex(ValueError, 'IMPORT_TYPOGRAPHY_NOT_THE_PROJECT_TYPOGRAPHY'): ic.validate(k.write(), ws.Workspace(self.target()))
        k = self.pkg('changed byte'); folder = k.write(); (folder / 'files/state.json').write_bytes((folder / 'files/state.json').read_bytes().replace(b'TEST_ONLY', b'TEST_0NLY'))
        with self.assertRaisesRegex(ValueError, 'IMPORT_FILE_HASH_MISMATCH'): ic.validate(folder)
        k = self.pkg('dotdot'); folder = k.write(); m = json.loads((folder / ic.MANIFEST).read_text(encoding='utf-8')); m['artwork']['file'] = 'files/../files/art.png'; (folder / ic.MANIFEST).write_bytes(jb(m))
        with self.assertRaisesRegex(ValueError, 'IMPORT_PATH_OUTSIDE_PACKAGE'): ic.validate(folder)
        m['artwork']['file'] = 'IMPORT_PACKAGE.json'; (folder / ic.MANIFEST).write_bytes(jb(m))
        with self.assertRaisesRegex(ValueError, 'IMPORT_FILE_HASH_MISMATCH|IMPORT_PATH_OUTSIDE_FILES'): ic.validate(folder)
        m['artwork']['file'] = 'C:/art.png'; (folder / ic.MANIFEST).write_bytes(jb(m))
        with self.assertRaisesRegex(ValueError, 'IMPORT_PATH_OUTSIDE_PACKAGE'): ic.validate(folder)

    def test_links_inside_the_package_are_refused(self):
        k = self.pkg('linked'); folder = k.write(); outside = self.tmp / 'outside files'; shutil.move(str(folder / 'files'), str(outside))
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(folder / 'files'), str(outside)], capture_output=True, check=True)  # a junction needs no privilege
        try:
            with self.assertRaisesRegex(ValueError, 'IMPORT_LINK_REFUSED'): ic.validate(folder)
        finally: os.rmdir(folder / 'files')
        shutil.move(str(outside), str(folder / 'files')); os.link(folder / 'files/art.png', self.tmp / 'second name.png')  # a hard link: the same bytes under two names
        with self.assertRaisesRegex(ValueError, 'IMPORT_LINK_REFUSED'): ic.validate(folder)

    # ---- review findings: every record is followed, relations have one direction, late failures roll back --------
    def test_a_record_is_followed_whatever_its_file_name(self):
        k = self.pkg('txt record'); order = k.page_file('ORDER.txt', b'TEST ACTION (synthetic).\n')
        rec = {'schema': dx.EXTENSION, 'source_script_rewritten': False, 'base_dialogue_binding_sha256': H(k.binding), 'source_sha256': k.state['registration']['source']['sha256'],
               'authorization': {'path': 'assets/fonts/comic-neue/OFL.txt', 'sha256': 'A' * 64}, 'entries': [{'entry_id': 'X_1', 'panel': 1, 'reading_order': 9, 'speaker': 'S', 'text': 'T'}]}
        k.state['panel_dialogue_extension'] = k.page_file('EXTENSION.txt', jb(rec))
        with self.assertRaisesRegex(ValueError, 'IMPORT_BINDING_NOT_IN_PACKAGE'): ic.validate(k.write())
        k = self.pkg('broken json'); k.page_file('X.json', b'{"a": 1, "a": 2}')
        with self.assertRaisesRegex(ValueError, 'IMPORT_JSON_INVALID'): ic.validate(k.write())
        k = self.pkg('dup txt'); k.page_file('X.txt', b'{"schema": "A", "schema": "B"}')  # the engine would read it; a repeated key is refused whatever the name
        with self.assertRaisesRegex(ValueError, 'IMPORT_JSON_INVALID'): ic.validate(k.write())
        k = self.pkg('dup txt record'); rec2 = dict(rec); raw = jb(rec2).replace(b'"source_script_rewritten": false', b'"source_script_rewritten": false, "source_script_rewritten": false')
        k.state['panel_dialogue_extension'] = k.page_file('EXTENSION.txt', raw)
        with self.assertRaisesRegex(ValueError, 'IMPORT_JSON_INVALID'): ic.validate(k.write())
        k = self.pkg('bracket text'); k.page_file('ORDER.txt', b'[TEST] HUMAN adds a line.\n'); k.page_file('NOTE.md', b'{draft} notes\n'); ic.validate(k.write())  # text, not a record
        k = self.pkg('binding ref'); bd = json.loads(k.binding); bd['source'] = {'path': '../outside.json', 'sha256': 'B' * 64}; k.binding = jb(bd)
        with self.assertRaisesRegex(ValueError, 'IMPORT_BINDING_NOT_IN_PACKAGE'): ic.validate(k.write())

    def test_relations_are_ordered_one_way(self):
        def run(rels1, rels2, name):
            k = Pkg(self.src, self.tmp / name); doc = [{'type': 'DOCUMENT', 'id': 'DOC'}]
            k.history = [{'id': 'V1', 'kind': 'DOCUMENT_VERSION', 'subjects': doc, 'historical_label': 'v1', 'authority_status': 'HISTORICAL', 'evidence_status': 'UNVERIFIED', 'relations': rels1},
                         {'id': 'V2', 'kind': 'DOCUMENT_VERSION', 'subjects': doc, 'historical_label': 'v2', 'authority_status': 'HISTORICAL', 'evidence_status': 'UNVERIFIED', 'relations': rels2}]
            return ic.validate(k.write())
        run([{'type': 'PREDECESSOR_OF', 'target': 'V2'}], [{'type': 'SUPERSEDES', 'target': 'V1'}], 'r1')  # an ordinary history
        run([{'type': 'SUPERSEDED_BY', 'target': 'V2'}], [{'type': 'SUCCESSOR_OF', 'target': 'V1'}], 'r2')
        for i, (a, b) in enumerate([([{'type': 'PREDECESSOR_OF', 'target': 'V2'}, {'type': 'SUPERSEDES', 'target': 'V2'}], []),
                                    ([{'type': 'SUCCESSOR_OF', 'target': 'V2'}], [{'type': 'SUCCESSOR_OF', 'target': 'V1'}])]):
            with self.assertRaisesRegex(ValueError, 'IMPORT_HISTORY_CYCLE'): run(a, b, f'rc{i}')

    def test_more_authority_and_evidence_rules(self):
        def bad(change, code, name):
            k = self.history_pkg(name); change(k)
            with self.assertRaisesRegex(ValueError, code): ic.validate(k.write())
        bad(lambda k: k.history[3].update(authority_status='CURRENT_PER_HUMAN_DECISION', kind='OTHER'), 'IMPORT_HISTORY_CURRENT_IS_SUPERSEDED|IMPORT_CURRENT_RECORD_ONLY_LEGACY_CRLF', 's1')
        bad(lambda k: k.history.append({'id': 'H_LEGACY_CURRENT', 'kind': 'OTHER', 'subjects': [{'type': 'PROJECT', 'id': 'X'}], 'historical_label': 'x', 'authority_status': 'CURRENT_PER_HUMAN_DECISION', 'decision_ref': 'D', 'evidence_status': 'VERIFIED', 'evidence': ['EV_FINAL']}), 'IMPORT_CURRENT_RECORD_ONLY_LEGACY_CRLF', 's2')
        bad(lambda k: k.history.append({'id': 'H_TOP', 'kind': 'SELECTION_RECORD', 'subjects': [{'type': 'PAGE', 'id': P}], 'historical_label': 'x', 'authority_status': 'HISTORICAL', 'evidence_status': 'UNVERIFIED', 'relations': [{'type': 'SUPERSEDES', 'target': 'H_SELECTION'}]}), 'IMPORT_HISTORY_CURRENT_IS_SUPERSEDED', 's3')
        bad(lambda k: k.evidence[0].update(recorded_path='Users/someone/comic/event1.json'), 'IMPORT_RECORDED_PATH_NOT_RELATIVE', 's4')
        bad(lambda k: k.evidence[0].update(historical=1), 'IMPORT_MANIFEST_INVALID', 's5')
        bad(lambda k: k.history[0].update(evidence=[['EV_EVENT_1']]), 'IMPORT_HISTORY_EVIDENCE_UNKNOWN', 's6')
        bad(lambda k: k.history[0].update(relations=[{'type': 'PREDECESSOR_OF', 'target': ['H_FINAL']}]), 'IMPORT_HISTORY_RELATION_UNKNOWN', 's7')
        k = self.pkg('shape'); k.state['registration'] = 'x'
        with self.assertRaisesRegex(ValueError, 'IMPORT_STATE_SHAPE_INVALID|IMPORT_MANIFEST_INVALID'): ic.validate(k.write())
        k = self.pkg('dup'); folder = k.write(); raw = (folder / 'files/state.json').read_bytes().replace(b'"status": "TEST_ONLY"', b'"status": "TEST_ONLY", "status": "TEST_ONLY"')
        (folder / 'files/state.json').write_bytes(raw); m = json.loads((folder / ic.MANIFEST).read_text(encoding='utf-8')); m['state']['sha256'] = H(raw); (folder / ic.MANIFEST).write_bytes(jb(m))
        with self.assertRaisesRegex(ValueError, 'IMPORT_JSON_INVALID'): ic.validate(folder)

    def test_a_late_failure_leaves_the_project_as_it_was(self):
        from unittest import mock
        from sandwich_studio import authoring
        for where in ('_save', 'qualify'):
            folder = self.pkg('late ' + where).write()
            with mock.patch.object(authoring, where, side_effect=OSError('simulated failure')):
                self.refused(folder, 'IMPORT_NOT_DONE')
        k = self.pkg('absolute full'); k.state['panel_image_scales'] = {'P1': {'scale': 1, 'source': {'path': str(self.src / 'x.png'), 'sha256': 'A' * 64}}}
        self.refused(k.write(), 'IMPORT_BINDING_NOT_IN_PACKAGE')

    def test_agent_operations_run_through_the_real_agent_command(self):
        from test_agent_parity import agent
        folder = self.pkg('agent').write(); root = self.target()
        out = agent(root, 'page.import_check', package=str(folder)); self.assertEqual((out['valid'], out['page']), (True, P))
        self.assertEqual(json.loads((root / 'sandwich-project.json').read_text(encoding='utf-8'))['pages'], {})
        out = agent(root, 'page.import_existing', project_id='IMPORTED_COMIC', package=str(folder)); self.assertEqual((out['page'], out['review_state']), (P, 'WORKING'))
        self.assertIn(P, ws.Workspace(root).config['pages'])
        j = root / 'reviews' / 'agent-actions' / 'journal.jsonl'; self.assertTrue(j.is_file(), 'the import is journalled')
        text = j.read_text(encoding='utf-8'); self.assertIn('page.import_existing', text)
        self.assertNotIn(json.dumps(str(folder))[1:-1], text, 'the journal keeps the package name, not its path'); self.assertNotIn(json.dumps(str(self.base))[1:-1], text)
        self.assertIn('IMPORT_PAGE_EXISTS', json.dumps(agent(root, 'page.import_existing', ok=False, project_id='IMPORTED_COMIC', package=str(folder))))

    # ---- entry points and privacy ----------------------------------------------------------------------------------
    def test_a_project_problem_is_not_blamed_on_the_package(self):
        root = self.target(); w = ws.Workspace(root); del w.config['lettering']
        with self.assertRaises(KeyError): ic.validate(self.pkg('project side').write(), w)

    def test_cli_and_agent_operations(self):
        folder = self.pkg().write(); root = self.target()
        r = subprocess.run([PY, '-m', 'sandwich_studio', 'page', 'import-check', '--package', str(folder), '--project', str(root)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr); out = json.loads(r.stdout); self.assertEqual((out['valid'], out['creates_studio_decisions'], out['page']), (True, False, P))
        self.assertEqual(json.loads((root / 'sandwich-project.json').read_text(encoding='utf-8'))['pages'], {}, 'a check changes nothing')
        ops = actions.catalog()['operations']
        self.assertEqual((ops['page.import_check']['class'], ops['page.import_existing']['class']), ('READ', 'IMPORT_SOURCE'))
        self.assertTrue(ops['page.import_existing']['changes_something'] and not ops['page.import_check']['changes_something'])

    def test_feedback_check_treats_an_import_package_as_comic_material(self):
        folder = self.pkg().write()
        self.assertIsNotNone(feedback.studio_inside(str(folder)), 'an import package holds a comic\'s names; it is never "not Studio material"')
        self.assertIsNotNone(feedback.studio_inside(str(self.tmp)))


if __name__ == '__main__': unittest.main()
