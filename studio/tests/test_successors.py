"""WP05 (P0): creating dialogue extensions, dialogue successors and artwork successors (docs/SUCCESSORS.md). Synthetic
data only. Records come from a document the HUMAN appointed, validate with the lettering core's own validators, never
rewrite the script, and an extension against an earlier artwork works only through a successor that names it."""
import hashlib, json, shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli, PID, picture
from test_documents import appoint
from sandwich_studio import successors as su, workspace as ws, actions, artwork, authoring
from sandwich_lettering import dialogue_extensions as dx

P = 'PAGE_001'
def H(b): return hashlib.sha256(b).hexdigest().upper()


class Successors(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='successors ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj)
        agent(self.proj, 'lettering.show', page=P)
        self.binding = (self.proj / f'pages/{P}/DIALOGUE_BINDING.json').read_bytes(); self.base = json.loads(self.binding)['entries']

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def order(self, text='The HUMAN orders for PAGE_001: add the line "Wait for me!" to panel 1.\n', appointed=True):
        f = self.tmp / 'order.md'; f.write_bytes(text.encode('utf-8'))
        try: agent(self.proj, 'document.create', document='ORDER_1', type='NOTE', title='HUMAN order')
        except AssertionError: pass
        v = agent(self.proj, 'document.add_version', document='ORDER_1', file=f, label='order ' + H(text.encode())[:6])['version_id']
        if appointed: appoint(self.proj, 'ORDER_1', v)
        return v

    def entries(self, text='Wait for me!'):
        f = self.tmp / 'entries.json'; f.write_text(json.dumps([{'entry_id': f'{P}_X1', 'panel': 1, 'reading_order': len(self.base) + 1, 'speaker': 'KIT', 'text': text}]), encoding='utf-8'); return f

    def state_with(self, **refs):
        w = ws.Workspace(self.proj); s = json.loads(json.dumps(w._snapshot(w.page_dir(P), ws.read_json(w.page_dir(P) / 'draft/head.json')['hash']))); s.update(refs); return s

    def test_an_extension_needs_a_human_appointed_order_and_validates_with_the_core(self):
        self.order(appointed=False)
        self.assertIn('AUTHORIZATION_NOT_APPOINTED_BY_THE_HUMAN', agent(self.proj, 'extension.create', ok=False, page=P, file=self.entries(), authorization='ORDER_1'))
        self.order('The HUMAN orders for PAGE_001: do NOT add any line.\n')
        self.assertIn('AUTHORIZATION_DOES_NOT_NAME_IT', agent(self.proj, 'extension.create', ok=False, page=P, file=self.entries(), authorization='ORDER_1'), 'the order must quote the line')
        self.order('The HUMAN orders: add the line "Wait for me!" to panel 1.\n')
        self.assertIn('AUTHORIZATION_DOES_NOT_NAME_IT', agent(self.proj, 'extension.create', ok=False, page=P, file=self.entries(), authorization='ORDER_1'), 'and name the page')
        self.order('The HUMAN orders for PAGE_001: do NOT add any line.\n')
        self.assertIn('AUTHORIZATION_DOES_NOT_NAME_IT', agent(self.proj, 'extension.create', ok=False, page=P, file=self.entries('any line'), authorization='ORDER_1'), 'a line must be quoted, not only be part of the text')
        self.order('The HUMAN orders for PAGE_0010: add the line "Wait for me!" to panel 1.\n')
        self.assertIn('AUTHORIZATION_DOES_NOT_NAME_IT', agent(self.proj, 'extension.create', ok=False, page=P, file=self.entries(), authorization='ORDER_1'), 'PAGE_0010 does not name PAGE_001')
        self.order(); f = self.entries(); x = json.loads(f.read_text(encoding='utf-8')); x[0]['panel'] = 99; f.write_text(json.dumps(x), encoding='utf-8')
        self.assertIn('DIALOGUE_ENTRY_PANEL_UNKNOWN', agent(self.proj, 'extension.create', ok=False, page=P, file=f, authorization='ORDER_1'))
        r = agent(self.proj, 'extension.create', page=P, file=self.entries(), authorization='ORDER_1'); ref = r['record']
        rec = json.loads((self.proj / ref['path']).read_bytes()); self.assertEqual(H((self.proj / ref['path']).read_bytes()), ref['sha256'])
        self.assertEqual((rec['source_script_rewritten'], rec['base_dialogue_binding_sha256']), (False, H(self.binding)))
        self.assertEqual(H((self.proj / rec['authorization']['path']).read_bytes()), rec['authorization']['sha256'], 'binds the exact appointed version')
        st = self.state_with(panel_dialogue_extension=ref); got = dx.expected(st, self.proj, self.proj / f'pages/{P}', self.base)
        self.assertEqual([e['text'] for e in got], [e['text'] for e in self.base] + ['Wait for me!'], 'the core validator accepts it: the script, then the new line')
        self.assertEqual((self.proj / f'pages/{P}/DIALOGUE_BINDING.json').read_bytes(), self.binding, 'the script is not rewritten')
        bad = self.tmp / 'bad.json'; bad.write_text(json.dumps([dict(self.base[0], panel=int(self.base[0]['panel']))]), encoding='utf-8')
        self.assertIn('DIALOGUE_ENTRY_ID_TAKEN', agent(self.proj, 'extension.create', ok=False, page=P, file=bad, authorization='ORDER_1'), 'an extension never replaces a script line')
        self.assertEqual([x['kind'] for x in agent(self.proj, 'authority.list')['records']], ['DIALOGUE_EXTENSION'])

    def test_an_extension_against_an_earlier_artwork_works_only_through_a_successor_that_names_it(self):
        self.order(); ext = agent(self.proj, 'extension.create', page=P, file=self.entries(), authorization='ORDER_1')['record']
        old = ws.Workspace(self.proj).current_source(P)
        f = self.tmp / 'new.png'; f.write_bytes(picture()); c = agent(self.proj, 'artwork.import', file=f)['path']; v = agent(self.proj, 'artwork.preview_replacement', page=P, candidate=c)
        other = self.tmp / 'Other'; shutil.copytree(self.proj, other)
        ag = agent(other, 'artwork.replace', page=P, candidate=c, state_hash=v['head'], revision=v['revision'], preview_digest=v['preview_digest'])
        self.assertNotIn('artwork_successor', ag, 'an agent replacement is no HUMAN acceptance: no successor is written')
        self.assertFalse(any(x['kind'] == 'ARTWORK_SUCCESSOR' for x in agent(other, 'authority.list')['records']))
        args = dict(candidate=c, expected_state_hash=v['head'], expected_revision=v['revision'], preview_digest=v['preview_digest'], confirmation=artwork.PHRASE)
        with authoring.held(self.proj): r = artwork.apply(ws.Workspace(self.proj), P, args)  # SIMULATED HUMAN: the Studio's own apply, as after its button
        auto = json.loads((self.proj / r['artwork_successor']['path']).read_bytes())
        self.assertEqual((auto['parent_source_sha256'], auto['new_source']['sha256'], auto['retained_region_finding']['status']), (old['sha256'], H((self.proj / c).read_bytes()), 'RETAINED_FROM_PARENT_ARTWORK'))
        self.assertTrue(auto['retained_regions'] and auto['evidence'], 'the replacement names the regions it kept and its evidence')
        acc = json.loads((self.proj / auto['human_acceptance']['path']).read_bytes()); self.assertEqual(acc['actor'], 'HUMAN')
        dx.successor(self.state_with(art_rebind_authority=r['artwork_successor']), self.proj)  # the core validator accepts it
        with self.assertRaisesRegex(ValueError, 'DIALOGUE_EXTENSION_SOURCE_CHANGED'): dx.expected(self.state_with(panel_dialogue_extension=ext), self.proj, self.proj / f'pages/{P}', self.base)
        with self.assertRaisesRegex(ValueError, 'DIALOGUE_EXTENSION_SOURCE_CHANGED'): dx.expected(self.state_with(panel_dialogue_extension=ext, art_rebind_authority=r['artwork_successor']), self.proj, self.proj / f'pages/{P}', self.base)
        self.assertIn('PARENT_INVALID', agent(self.proj, 'successor.create_artwork', ok=False, page=P, parent_sha256=auto['new_source']['sha256'], authorization='ORDER_1'))
        self.assertIn('AUTHORIZATION_DOES_NOT_NAME_IT', agent(self.proj, 'successor.create_artwork', ok=False, page=P, parent_sha256=old['sha256'], authorization='ORDER_1', extension=ext['path']), 'the order must name both artworks and the extension')
        self.order(f"The HUMAN accepts for PAGE_001: artwork {auto['new_source']['sha256'][:12]} succeeds {old['sha256'][:12]}; keep extension {ext['sha256'][:12]}.\n")
        self.assertIn('before the new one', agent(self.proj, 'successor.create_artwork', ok=False, page=P, parent_sha256=old['sha256'], authorization='ORDER_1', extension=ext['path']), 'the earlier artwork is named first')
        self.order(f"The HUMAN accepts for PAGE_001: artwork {old['sha256'][:12]} is succeeded by {auto['new_source']['sha256'][:12]}; keep extension {ext['sha256'][:12]}.\n")
        s = agent(self.proj, 'successor.create_artwork', page=P, parent_sha256=old['sha256'], authorization='ORDER_1', extension=ext['path'])['record']
        got = dx.expected(self.state_with(panel_dialogue_extension=ext, art_rebind_authority=s), self.proj, self.proj / f'pages/{P}', self.base)
        self.assertEqual(got[-1]['text'], 'Wait for me!', 'through the successor that names it, the extension is valid again')
        self.assertEqual(json.loads((self.proj / s['path']).read_bytes())['approves_lettering'], False)
        recs = {x['path']: x for x in agent(self.proj, 'authority.list')['records']}
        self.assertEqual((recs[ext['path']]['authorization_still_current'], recs[s['path']]['authorization_still_current']), (False, True), 'a later appointment is shown, not hidden')

    def test_a_dialogue_successor_records_a_revision_beside_the_script(self):
        self.order('The HUMAN orders for PAGE_001: the first line now reads "Hello again."\n')
        new = [dict(e) for e in self.base]; new[0]['text'] = 'Hello again.'; f = self.tmp / 'rev.json'; f.write_text(json.dumps(new), encoding='utf-8')
        r = agent(self.proj, 'successor.create_dialogue', page=P, file=f, authorization='ORDER_1')
        self.assertEqual(r['changes'], {'added': [], 'removed': [], 'changed': [self.base[0]['entry_id']]})
        su.check_dialogue_successor(self.proj, r['record'], self.proj / f'pages/{P}')
        self.assertEqual((self.proj / f'pages/{P}/DIALOGUE_BINDING.json').read_bytes(), self.binding, 'the script is not rewritten')
        cut = self.tmp / 'cut.json'; cut.write_text(json.dumps(self.base[:1]), encoding='utf-8'); gone = [e['entry_id'] for e in self.base[1:]]
        self.assertIn('does not name the removed line', agent(self.proj, 'successor.create_dialogue', ok=False, page=P, file=cut, authorization='ORDER_1'), 'removing lines needs an order that names them')
        self.order('The HUMAN orders for PAGE_001: remove the lines ' + ' and '.join(gone) + '.\n'); r2 = agent(self.proj, 'successor.create_dialogue', page=P, file=cut, authorization='ORDER_1')
        self.assertEqual(r2['changes']['removed'], sorted(gone))
        same = self.tmp / 'same.json'; same.write_text(json.dumps(self.base), encoding='utf-8')
        self.assertIn('CHANGES_NOTHING', agent(self.proj, 'successor.create_dialogue', ok=False, page=P, file=same, authorization='ORDER_1'))
        p = self.proj / r['record']['path']; p.write_bytes(p.read_bytes().replace(b'false', b'true', 1))
        with self.assertRaisesRegex(ValueError, 'BYTES_CHANGED'): su.check_dialogue_successor(self.proj, r['record'], self.proj / f'pages/{P}')
        self.assertFalse(next(x for x in agent(self.proj, 'authority.list')['records'] if x['path'] == r['record']['path'])['intact'])

    def test_catalog(self):
        ops = actions.catalog()['operations']
        self.assertEqual({k: ops[k]['class'] for k in ('extension.create', 'successor.create_dialogue', 'successor.create_artwork', 'authority.list')},
                         {'extension.create': 'EDIT_DRAFT', 'successor.create_dialogue': 'EDIT_DRAFT', 'successor.create_artwork': 'EDIT_DRAFT', 'authority.list': 'READ'})


if __name__ == '__main__': unittest.main()
