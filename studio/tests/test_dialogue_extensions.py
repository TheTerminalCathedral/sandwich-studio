"""authorized dialogue extensions (DIALOGUE_EXTENSION/v1), artwork successors (ARTWORK_SUCCESSOR/v1), per-page
lettering options and the unknown-state-field rule. Synthetic data only (the demo project plus generated records).

Checks: an extension appends exact, already authored entries after the bound script (never replaces or edits one);
every binding is exact (script hash, artwork, HUMAN authorization document, record hash, project-relative path); an
extension authorized against an earlier artwork is valid only through a successor that names it; a successor
approves nothing and only adds review-required warnings for retained regions; face qualification covers the
extension text; unknown state fields are reported, never dropped silently; invalid lettering options refuse to bind."""
import copy, hashlib, json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY
from test_studio import Studio, Editor
from sandwich_studio import project_init
from sandwich_lettering import dialogue_extensions as dx

P = 'PAGE_001'
TEXT = 'Keep the lamp lit, Pim. Whatever the fog says.'


def H(b): return hashlib.sha256(b).hexdigest().upper()
def put_json(path, value): path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding='utf-8'); return {'path': None, 'sha256': H(path.read_bytes())}


def ref(root, rel): return {'path': rel, 'sha256': H((root / rel).read_bytes())}


def setup_extension(root, *, source=None, entries=None, write_state=True):
    pg = root / 'pages' / P; s = json.loads((pg / 'INITIAL_STATE.json').read_text(encoding='utf-8'))
    order = root / 'sources/page_authority' / P / 'HUMAN_ORDER.txt'; order.parent.mkdir(parents=True, exist_ok=True)
    order.write_text('TEST ACTION (synthetic): HUMAN adds one line to panel 2 without rewriting the script.\n', encoding='utf-8')
    entry = {'entry_id': 'PAGE_001_P2_B4', 'panel': 2, 'reading_order': 4, 'speaker': 'Ottilie Brask', 'text': TEXT}
    rec = {'schema': dx.EXTENSION, 'entries': entries if entries is not None else [entry], 'base_dialogue_binding_sha256': H((pg / 'DIALOGUE_BINDING.json').read_bytes()),
           'source_sha256': source or s['registration']['source']['sha256'], 'source_script_rewritten': False,
           'authorization': ref(root, f'sources/page_authority/{P}/HUMAN_ORDER.txt'), 'scope': 'synthetic test'}
    rel = f'sources/page_authority/{P}/DIALOGUE_EXTENSION.json'; put_json(root / rel, rec)
    if write_state:
        b = copy.deepcopy(s['balloons'][2]); b.update(id=entry['entry_id'], text=TEXT, order=4, origin_micropt=[60000000, 200000000])
        b['expressive'] = dict(b['expressive'], text_sha256=H(TEXT.encode()))
        s['balloons'].append(b); s['panel_dialogue_extension'] = ref(root, rel)
        (pg / 'INITIAL_STATE.json').write_text(json.dumps(s, ensure_ascii=False), encoding='utf-8')
    return s, rec, rel


class ExtensionUnit(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='studio dialogue ext ')); self.root = project_init.demo(self.tmp / 'p'); self.pg = self.root / 'pages' / P
        self.base = json.loads((self.pg / 'DIALOGUE_BINDING.json').read_text(encoding='utf-8'))['entries']
        self.s, self.rec, self.rel = setup_extension(self.root)
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def rewrite(self, **change):
        rec = dict(self.rec, **change); p = self.root / self.rel; p.write_text(json.dumps(rec), encoding='utf-8')
        return dict(self.s, panel_dialogue_extension=ref(self.root, self.rel))

    def test_appends_exact_entries_and_never_touches_the_script(self):
        before = (self.pg / 'DIALOGUE_BINDING.json').read_bytes()
        out = dx.expected(self.s, self.root, self.pg, self.base)
        self.assertEqual(out[:3], self.base); self.assertEqual(out[3]['text'], TEXT); self.assertEqual(len(out), 4)
        self.assertEqual((self.pg / 'DIALOGUE_BINDING.json').read_bytes(), before)
        self.assertEqual(dx.expected({**self.s, 'panel_dialogue_extension': None}, self.root, self.pg, self.base), self.base)
        self.assertEqual(dx.corpus(self.root, self.pg), [e['text'] for e in out])

    def test_fail_closed(self):
        e0 = self.rec['entries'][0]
        cases = [(dict(schema='OTHER/v1'), 'DIALOGUE_EXTENSION_SCHEMA'), (dict(source_script_rewritten=True), 'DIALOGUE_EXTENSION_REWRITES_SCRIPT'),
                 (dict(base_dialogue_binding_sha256='A' * 64), 'DIALOGUE_EXTENSION_BASE_CHANGED'),
                 (dict(entries=[dict(e0, entry_id='PAGE_001_P1_B1')]), 'DIALOGUE_EXTENSION_REPLACES_ENTRY'),
                 (dict(entries=[e0, e0]), 'DIALOGUE_EXTENSION_REPLACES_ENTRY'),
                 (dict(entries=[dict(e0, extra=1)]), 'DIALOGUE_EXTENSION_MALFORMED'), (dict(entries=[dict(e0, panel='2')]), 'DIALOGUE_EXTENSION_MALFORMED'),
                 (dict(entries=[dict(e0, text='')]), 'DIALOGUE_EXTENSION_MALFORMED'), (dict(entries=[]), 'DIALOGUE_EXTENSION_MALFORMED'),
                 (dict(source_sha256='B' * 64), 'DIALOGUE_EXTENSION_SOURCE_CHANGED'),
                 (dict(authorization={'path': f'sources/page_authority/{P}/HUMAN_ORDER.txt', 'sha256': 'C' * 64}), 'DIALOGUE_EXTENSION_AUTHORIZATION_BYTES_CHANGED'),
                 (dict(authorization={'path': '../outside.txt', 'sha256': 'C' * 64}), 'DIALOGUE_EXTENSION_AUTHORIZATION_PATH_REJECTED')]
        for change, code in cases:
            with self.assertRaisesRegex(ValueError, code, msg=str(change)): dx.expected(self.rewrite(**change), self.root, self.pg, self.base)
        self.rewrite()  # restore
        for bad, code in [({'path': self.rel, 'sha256': 'D' * 64}, 'DIALOGUE_EXTENSION_BYTES_CHANGED'), ({'path': '../x.json', 'sha256': 'D' * 64}, 'DIALOGUE_EXTENSION_PATH_REJECTED'),
                          ({'path': str(self.root / self.rel), 'sha256': self.s['panel_dialogue_extension']['sha256']}, 'DIALOGUE_EXTENSION_PATH_REJECTED'), ('x', 'DIALOGUE_EXTENSION_MALFORMED')]:
            with self.assertRaisesRegex(ValueError, code): dx.expected({**self.s, 'panel_dialogue_extension': bad}, self.root, self.pg, self.base)
        (self.root / self.rel).write_bytes(b'{' + b' ' * (dx.MAX_RECORD + 1) + b'}')
        with self.assertRaisesRegex(ValueError, 'DIALOGUE_EXTENSION_SIZE'): dx.expected({**self.s, 'panel_dialogue_extension': ref(self.root, self.rel)}, self.root, self.pg, self.base)
        (self.root / self.rel).write_bytes(b'not json')
        with self.assertRaisesRegex(ValueError, 'DIALOGUE_EXTENSION_MALFORMED'): dx.expected({**self.s, 'panel_dialogue_extension': ref(self.root, self.rel)}, self.root, self.pg, self.base)

    def successor_state(self, **change):
        parent = 'E' * 64; s = self.rewrite(source_sha256=parent)
        acc = self.root / 'sources/page_authority' / P / 'ART_ACCEPTANCE.txt'; acc.write_text('TEST ACTION (synthetic): artwork successor accepted.\n', encoding='utf-8')
        rec = {'schema': dx.SUCCESSOR, 'parent_source_sha256': parent, 'new_source': s['registration']['source'], 'human_acceptance': ref(self.root, f'sources/page_authority/{P}/ART_ACCEPTANCE.txt'),
               'evidence': [], 'dialogue_extension': s['panel_dialogue_extension'], 'approves_dialogue': False, 'approves_regions': False, 'approves_lettering': False,
               'retained_region_finding': {'status': 'RETAINED_FROM_PARENT_ART', 'message': 'Region kept from the earlier artwork; review it again.'}}
        rec.update(change); rel = f'sources/page_authority/{P}/ARTWORK_SUCCESSOR.json'; put_json(self.root / rel, rec)
        s = dict(s, art_rebind_authority=ref(self.root, rel)); s['regions'] = [dict(r, status='RETAINED_FROM_PARENT_ART') if r['id'] == 'P2_OTTILIE_BRASK_HEAD' else r for r in s['regions']]
        return s

    def test_successor_carries_an_extension_across_an_artwork_change_and_approves_nothing(self):
        s = self.successor_state(); self.assertEqual(len(dx.expected(s, self.root, self.pg, self.base)), 4)
        res = dx.decorate(s, {'findings': [{'code': 'X', 'level': 'WARNING'}], 'warnings': 1}, self.root)
        rq = [f for f in res['findings'] if f['code'] == 'REGION_PROPOSAL_REVIEW_REQUIRED']
        self.assertEqual([f['detail']['region'] for f in rq], ['P2_OTTILIE_BRASK_HEAD']); self.assertEqual(res['warnings'], 2)
        self.assertTrue(all(f['level'] == 'WARNING' for f in rq), 'a successor never blocks or approves; it asks for review')
        for change, code in [(dict(dialogue_extension=None), 'DIALOGUE_EXTENSION_SOURCE_CHANGED'), (dict(approves_regions=True), 'ARTWORK_SUCCESSOR_SCOPE_INVALID'),
                             (dict(approves_dialogue=True), 'ARTWORK_SUCCESSOR_SCOPE_INVALID'), (dict(new_source={'path': 'x.png', 'sha256': 'F' * 64}), 'ARTWORK_SUCCESSOR_MISMATCH'),
                             (dict(parent_source_sha256='9' * 64), 'DIALOGUE_EXTENSION_SOURCE_CHANGED'), (dict(retained_region_finding={'status': 'X'}), 'ARTWORK_SUCCESSOR_MALFORMED'),
                             (dict(human_acceptance={'path': 'nope.txt', 'sha256': 'A' * 64}), 'ARTWORK_SUCCESSOR_ACCEPTANCE_MISSING'), (dict(schema='OTHER'), 'ARTWORK_SUCCESSOR_SCHEMA')]:
            with self.assertRaisesRegex(ValueError, code, msg=str(change)): dx.expected(self.successor_state(**change), self.root, self.pg, self.base)


class EngineRules(unittest.TestCase):
    def test_unknown_state_field_is_reported_not_dropped(self):
        from sandwich_lettering import engine
        self.assertEqual(engine.unsupported_features({'balloons': [], 'page_specific_free_lettering': {'x': 1}, 'silent_page': True}), ['page_specific_free_lettering'])
        self.assertEqual(engine.unsupported_features({'panel_dialogue_extension': None, 'art_rebind_authority': None}), [])

    def test_invalid_lettering_options_refuse_to_bind(self):
        tmp = Path(tempfile.mkdtemp(prefix='studio options ')); root = project_init.demo(tmp / 'p')
        try:
            cfg = json.loads((root / 'sandwich-project.json').read_text(encoding='utf-8'))
            for bad in ({'unknown_option': True}, {'tail_avoids_other_balloons': 'yes'}, ['tail_avoids_other_balloons']):
                cfg['pages'][P]['lettering_options'] = bad; (root / 'sandwich-project.json').write_text(json.dumps(cfg), encoding='utf-8')
                r = subprocess.run([PY, '-c', f'from sandwich_lettering import engine; engine.load({str(root)!r}, {P!r}, 0)'], cwd=str(PRODUCT), capture_output=True, text=True, timeout=120)
                self.assertNotEqual(r.returncode, 0); self.assertIn('PROJECT_LETTERING_OPTIONS_INVALID', r.stderr)
            cfg['pages'][P]['lettering_options'] = {'tail_avoids_other_balloons': True}; (root / 'sandwich-project.json').write_text(json.dumps(cfg), encoding='utf-8')
            r = subprocess.run([PY, '-c', f'from sandwich_lettering import engine; engine.load({str(root)!r}, {P!r}, 0); print(engine.OPTIONS)'], cwd=str(PRODUCT), capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("'tail_avoids_other_balloons': True", r.stdout)
        finally: shutil.rmtree(tmp, ignore_errors=True)


class ExtensionRender(unittest.TestCase):
    """Through a real Studio + lettering-core process: the extension line is rendered as an ordinary balloon, is
    face-qualified with the page corpus, survives an edit verbatim, and its text cannot be changed by the editor."""
    def test_render_edit_and_qualification(self):
        tmp = Path(tempfile.mkdtemp(prefix='studio dialogue ext render ')); root = project_init.demo(tmp / 'p'); s, rec, rel = setup_extension(root)
        r = subprocess.run([PY, '-m', 'sandwich_lettering.qualify_faces', '--project', str(root), '--page', P, '--replace'], cwd=str(PRODUCT), capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('"corpus_size": 4', r.stdout)
        script = (root / 'pages' / P / 'DIALOGUE_BINDING.json').read_bytes(); st = Studio(root).start()
        try:
            self.assertEqual(st.nav('/human/open-lettering', {'page': P})[0], 200); ed = Editor(st.editor_port); s0 = ed.state()
            item = next(i for i in s0['scene']['items'] if i['id'] == 'PAGE_001_P2_B4'); self.assertEqual(' '.join(item['lines']), TEXT)
            self.assertIn('data-balloon="PAGE_001_P2_B4"', s0['scene']['svg'])
            b = next(x for x in s0['state']['balloons'] if x['id'] == 'PAGE_001_P2_B4')
            s2, m = ed.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [b['origin_micropt'][0] + 1000000, b['origin_micropt'][1]], 'base_hash': s0['head']['hash'], 'revision': s0['head']['revision']})
            self.assertEqual(s2, 200, m); self.assertEqual(m['state']['panel_dialogue_extension'], s0['state']['panel_dialogue_extension'])
            self.assertEqual(next(x for x in m['state']['balloons'] if x['id'] == b['id'])['text'], TEXT)
        finally: st.kill()
        self.assertEqual((root / 'pages' / P / 'DIALOGUE_BINDING.json').read_bytes(), script, 'the bound script is never rewritten')
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__': unittest.main()
