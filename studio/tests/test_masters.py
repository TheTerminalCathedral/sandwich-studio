"""WP04 (P0): masters with roles (docs/MASTERS.md). Synthetic images only. Several files per character, each with a role
and a status; SELECTED and APPROVED come only from an import, as imported labels; nothing is chosen or decided."""
import hashlib, io, json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from PIL import Image
from support import PRODUCT, PY
from test_agent_parity import agent, cli, PID
from sandwich_studio import masters as mm, workspace as ws, feedback, actions, approvals, decisions, upgrade

def H(b): return hashlib.sha256(b).hexdigest().upper()
def png(color):
    b = io.BytesIO(); Image.new('RGB', (240, 320), color).save(b, 'PNG'); return b.getvalue()


def package(dest, chars):
    dest = Path(dest); man = {'schema': mm.PACKAGE_SCHEMA, 'source': {'label': 'Synthetic older tool', 'tool': 'test fixture'}, 'characters': []}
    for cid, files in chars:
        c = {'id': cid, 'name': cid.title(), 'role': 'synthetic', 'files': []}
        for name, data, extra in files:
            f = f'files/{cid}/{name}.png'; (dest / f).parent.mkdir(parents=True, exist_ok=True); (dest / f).write_bytes(data); c['files'].append(dict({'file': f, 'sha256': H(data)}, **extra))
        man['characters'].append(c)
    (dest / mm.MANIFEST).write_bytes((json.dumps(man, indent=1) + '\n').encode()); return dest


APPROVED = {'status': 'APPROVED', 'authority': {'label_source': 'registry says APPROVED (synthetic)', 'decision_ref': 'D-4 (synthetic)'}}


class Masters(unittest.TestCase):
    def setUp(self): self.tmp = Path(tempfile.mkdtemp(prefix='masters ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj)
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def catalog(self): return ws.Workspace(self.proj).masters()

    def test_a_registry_of_three_characters_imports_with_equal_hashes(self):
        chars, data = [], {}
        for n, cid in enumerate(('ANNA', 'BOB', 'CARL')):
            files = []
            for k, (role, extra) in enumerate((('IDENTITY', APPROVED), ('DESIGN', APPROVED), ('CANDIDATE', {}))):
                b = png((40 * n + 10, 20 * k + 30, 90)); data[(cid, role)] = b; files.append((role.lower(), b, dict({'role': role, 'label': f'{cid} {role.lower()}'}, **extra)))
            chars.append((cid, files))
        before = json.loads((self.proj / 'sources/masters/MASTERS.json').read_text(encoding='utf-8'))
        r = agent(self.proj, 'master.import', project_id=PID, package=str(package(self.tmp / 'pkg', chars)))
        self.assertEqual([c['files_added'] for c in r['characters']], [3, 3, 3])
        cat = {m['id']: m for m in self.catalog()['masters']}
        for cid in ('ANNA', 'BOB', 'CARL'):
            got = {a['role']: a for a in cat[cid]['assets']}
            for role in ('IDENTITY', 'DESIGN', 'CANDIDATE'):
                self.assertEqual((got[role]['sha256'], got[role]['actual_sha256']), (H(data[(cid, role)]), H(data[(cid, role)])), 'byte for byte')
                self.assertEqual(H((self.proj / got[role]['path']).read_bytes()), H(data[(cid, role)]))
            self.assertEqual(cat[cid]['roles'], [{'role': 'CANDIDATE', 'status': 'CANDIDATE', 'files': 1}, {'role': 'DESIGN', 'status': 'APPROVED', 'files': 1}, {'role': 'IDENTITY', 'status': 'APPROVED', 'files': 1}])
            a = got['IDENTITY']['authority']; self.assertEqual({k: a[k] for k in ('by', 'label_source', 'decision_ref', 'import_id')}, {'by': 'IMPORTED_LABEL', 'label_source': 'registry says APPROVED (synthetic)', 'decision_ref': 'D-4 (synthetic)', 'import_id': r['import_id']})
            self.assertEqual(a['package_source'], 'Synthetic older tool (test fixture)', 'which import said so is kept')
        after = json.loads((self.proj / 'sources/masters/MASTERS.json').read_text(encoding='utf-8'))
        for k, v in before['masters'].items(): self.assertEqual(after['masters'][k], v, 'existing characters are not changed')
        w = ws.Workspace(self.proj); self.assertEqual(decisions.Decisions(w, approvals.Approvals(w)).list(), [], 'no decision is made')
        r2 = agent(self.proj, 'master.import', project_id=PID, package=str(self.tmp / 'pkg')); self.assertEqual([c['files_added'] for c in r2['characters']], [0, 0, 0], 'importing again adds nothing')

    def test_two_approved_files_and_a_shared_design_are_all_shown_none_chosen(self):
        ident_a, ident_b, shared = png('red'), png('blue'), png('green')
        pk = package(self.tmp / 'pkg', [('BUBBA', [('id', ident_a, dict({'role': 'IDENTITY'}, **APPROVED)), ('design', shared, dict({'role': 'DESIGN'}, **APPROVED))]),
                                         ('LIO', [('id', ident_b, dict({'role': 'IDENTITY'}, **APPROVED)), ('design', shared, dict({'role': 'DESIGN'}, **APPROVED))])])
        agent(self.proj, 'master.import', project_id=PID, package=str(pk)); cat = {m['id']: m for m in agent(self.proj, 'masters.list')['masters']}
        self.assertEqual(sorted(a['role'] for a in cat['BUBBA']['assets']), ['DESIGN', 'IDENTITY'], 'both approved files are there with their roles')
        d = next(a for a in cat['LIO']['assets'] if a['role'] == 'DESIGN'); self.assertEqual(d['shared_with'], ['BUBBA'])
        self.assertEqual(len(list((self.proj / 'assets/masters').glob(H(shared) + '.*'))), 1, 'a shared file is stored once')

    def test_an_agent_adds_only_candidates_and_entries_are_never_changed(self):
        agent(self.proj, 'character.add', project_id=PID, id='DORA', name='Dora')
        f = self.tmp / 'ref.png'; f.write_bytes(png('yellow'))
        r = agent(self.proj, 'reference.add', project_id=PID, character='DORA', file=str(f), role='LOOK', label='winter coat'); self.assertEqual((r['asset']['role'], r['asset']['status']), ('LOOK', 'CANDIDATE'))
        agent(self.proj, 'reference.add', project_id=PID, character='DORA', file=str(f), role='DESIGN')
        dora = next(m for m in self.catalog()['masters'] if m['id'] == 'DORA'); self.assertEqual(sorted(a['role'] for a in dora['assets']), ['DESIGN', 'LOOK'], 'a second role is a second entry')
        plain = agent(self.proj, 'reference.add', project_id=PID, character='DORA', file=str(f)); self.assertEqual(set(plain['asset']), {'path', 'sha256'}, 'without a role, the plain entry as before')
        self.assertIn('MASTER_ROLE_INVALID', agent(self.proj, 'reference.add', ok=False, project_id=PID, character='DORA', file=str(f), role='bad role'))
        with self.assertRaisesRegex(ValueError, 'MASTER_STATUS_NEEDS_ITS_SOURCE'): mm.entry('assets/masters/x.png', 'A' * 64, 'IDENTITY', status='APPROVED')
        bad = package(self.tmp / 'bad', [('EVE', [('id', png('black'), {'role': 'IDENTITY', 'status': 'APPROVED'})])])
        self.assertIn('MASTER_STATUS_NEEDS_ITS_SOURCE', agent(self.proj, 'master.import_check', ok=False, package=str(bad)))
        bad = package(self.tmp / 'bad2', [('EVE', [('id', b'not an image', {'role': 'IDENTITY'})])]); self.assertIn('IMAGE', agent(self.proj, 'master.import_check', ok=False, package=str(bad)))
        pk = package(self.tmp / 'other', [('DORA', [('id', png('black'), dict({'role': 'IDENTITY'}, **APPROVED))])]); man = json.loads((pk / mm.MANIFEST).read_text()); man['characters'][0]['name'] = 'Somebody Else'
        (pk / mm.MANIFEST).write_text(json.dumps(man)); self.assertIn('MASTER_CHARACTER_DIFFERS', agent(self.proj, 'master.import', ok=False, project_id=PID, package=str(pk)))
        self.assertEqual(sorted(a.get('role') or '' for a in next(m for m in self.catalog()['masters'] if m['id'] == 'DORA')['assets']), ['', 'DESIGN', 'LOOK'], 'nothing was added to Dora')

    def test_a_refused_import_writes_nothing_and_a_reformatted_registry_adds_nothing(self):
        agent(self.proj, 'character.add', project_id=PID, id='DORA', name='Dora')
        before = sorted(p.name for p in (self.proj / 'assets/masters').glob('*'))
        pk = package(self.tmp / 'two', [('ANNA', [('id', png('red'), dict({'role': 'IDENTITY'}, **APPROVED))]), ('DORA', [('id', png('blue'), {'role': 'IDENTITY'})])])
        man = json.loads((pk / mm.MANIFEST).read_text()); man['characters'][1]['name'] = 'Somebody Else'; (pk / mm.MANIFEST).write_text(json.dumps(man))
        self.assertIn('MASTER_CHARACTER_DIFFERS', agent(self.proj, 'master.import', ok=False, project_id=PID, package=str(pk)))
        self.assertNotIn('ANNA', {m['id'] for m in self.catalog()['masters']}, 'the first character was not added either')
        self.assertEqual(sorted(p.name for p in (self.proj / 'assets/masters').glob('*')), before, 'no image was stored')
        pk = package(self.tmp / 'ok', [('ANNA', [('id', png('red'), dict({'role': 'IDENTITY'}, **APPROVED))])]); r1 = agent(self.proj, 'master.import', project_id=PID, package=str(pk))
        (pk / mm.MANIFEST).write_text(json.dumps(json.loads((pk / mm.MANIFEST).read_text()), indent=4))  # the same registry, another manifest
        r2 = agent(self.proj, 'master.import', project_id=PID, package=str(pk)); self.assertNotEqual(r1['import_id'], r2['import_id'])
        self.assertEqual(r2['characters'][0]['files_added'], 0, 'the same file with the same label is not added again')
        p = self.proj / 'sources/masters/MASTERS.json'; m = json.loads(p.read_text(encoding='utf-8'))
        m['masters']['ANNA']['assets'].append(dict(m['masters']['ANNA']['assets'][0], status='FINAL')); p.write_text(json.dumps(m), encoding='utf-8')
        self.assertTrue(any('unknown status FINAL' in i for i in next(x for x in self.catalog()['masters'] if x['id'] == 'ANNA')['issues']))

    def test_an_upgrade_still_accepts_the_extended_catalog(self):
        before = (self.proj / 'sources/masters/MASTERS.json').read_bytes()
        pk = package(self.tmp / 'pkg', [('ANNA', [('id', png('red'), dict({'role': 'IDENTITY'}, **APPROVED))])]); agent(self.proj, 'master.import', project_id=PID, package=str(pk))
        a, b = json.loads(before)['masters'], json.loads((self.proj / 'sources/masters/MASTERS.json').read_bytes())['masters']
        self.assertTrue(all(k in b and all(x in b[k]['assets'] for x in v['assets']) and {x: y for x, y in b[k].items() if x != 'assets'} == {x: y for x, y in v.items() if x != 'assets'} for k, v in a.items()),
                        'the catalog only grows, as the upgrade check requires')

    def test_cli_catalog_and_feedback(self):
        pk = package(self.tmp / 'pkg', [('ANNA', [('id', png('red'), {'role': 'IDENTITY'})])])
        r = subprocess.run([PY, '-m', 'sandwich_studio', 'master', 'import-check', '--package', str(pk)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=600); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)['characters'][0]['files'][0], {'role': 'IDENTITY', 'status': 'CANDIDATE', 'label': None})
        ops = actions.catalog()['operations']; self.assertEqual((ops['master.import_check']['class'], ops['master.import']['class']), ('READ', 'IMPORT_SOURCE'))
        self.assertIsNotNone(feedback.studio_inside(str(pk)))


if __name__ == '__main__': unittest.main()
