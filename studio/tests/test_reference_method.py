"""Image method (docs/IMAGE-METHOD.md): reference plans for image work orders and bounded repairs. Synthetic data only.
The cast's identity files come first, in their roles, with a legend; over the image tool's limit identity files of two
characters share a neutral reference sheet, nothing is dropped; a repair region is the only part taken from the result."""
import io, json, shutil, tempfile, unittest
from pathlib import Path
from PIL import Image
from test_agent_parity import agent, cli, picture
from sandwich_studio import work_orders as wo, workspace as ws, references as rf

P = 'PAGE_001'


def R(cid, n=1, role='IDENTITY'): return {'role': role, 'character': cid, 'path': f'assets/masters/{cid}{n}.png', 'sha256': 'X', 'status': 'APPROVED'}


class Plans(unittest.TestCase):
    def test_the_fewest_identity_pairs_from_the_end_and_nothing_else_is_packed(self):
        refs = [R('A'), R('B'), R('C'), R('C', 2, 'LOOK')]
        self.assertEqual(len(rf.plan(refs, 2, None)), 4, 'no limit: every reference is its own image')
        g = rf.plan(refs, 2, 5); self.assertEqual([[r['character'] for r in x] for x in g], [['A'], ['B', 'C'], ['C']], 'one pair, the last identity pair')
        four = [R('A'), R('B'), R('C'), R('D')]
        mixed = [R('A'), R('B'), R('C'), R('A', 2, 'LOOK'), R('B', 2, 'LOOK')]  # as logical() orders them: identities, then LOOKs
        self.assertEqual([[r['character'] for r in x] for x in rf.plan(mixed, 1, 5)], [['A'], ['B', 'C'], ['A'], ['B']])
        self.assertEqual([[r['character'] for r in x] for x in rf.plan(four, 1, 3)], [['A', 'B'], ['C', 'D']], 'two pairs, from the end')
        with self.assertRaises(rf.ReferenceError_) as e: rf.plan(refs, 2, 4)
        self.assertIn('REFERENCE_BUDGET_EXCEEDED', str(e.exception)); self.assertIn('Nothing is dropped', str(e.exception))
        with self.assertRaises(rf.ReferenceError_): rf.plan([R('A'), R('A', 2)], 0, 1)  # two files of one character are one identity: never paired with itself
        self.assertEqual(rf.parse_cast('ANNA, BEN/Rain coat'), [('ANNA', None), ('BEN', 'Rain coat')])
        for bad in ('anna', 'ANNA,ANNA', 'A' * 60):
            with self.assertRaises(rf.ReferenceError_): rf.parse_cast(bad)


class ReferenceWorkOrders(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='references ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj); agent(self.proj, 'lettering.show', page=P)
        self.cast = []
        for k, cid in enumerate(('REF_A', 'REF_B')):
            agent(self.proj, 'character.add', id=cid, name=f'Ref {k}'); f = self.tmp / f'{cid}.png'; f.write_bytes(picture(size=(300, 400), color=(10 + 80 * k, 60, 90)))
            if k:  # a transparent background, as character files often have
                im = Image.new('RGBA', (300, 400), (0, 0, 0, 0)); im.paste((200, 30, 30, 255), (100, 100, 200, 300)); b = io.BytesIO(); im.save(b, 'PNG'); f.write_bytes(b.getvalue())
            agent(self.proj, 'reference.add', character=cid, file=f, role='IDENTITY'); self.cast.append(cid)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def O(self): return wo.Orders(ws.Workspace(self.proj))

    def human(self, wid, *ops):
        """SIMULATED HUMAN: the Studio's own work-order answers, as after its buttons."""
        for op in ops:
            o = self.O().order(wid); k = {'AUTHORIZE': {'confirmation': wo.AUTHORIZE_PHRASE}, 'ACCEPT': {'confirmation': wo.ACCEPT_PHRASE}}.get(op, {})
            self.O().human({'operation': op, 'id': wid, 'order_sha256': o['order_sha256'], **k})

    def submit(self, wid, files):
        self.human(wid, 'REVIEW', 'AUTHORIZE'); agent(self.proj, 'workorder.start', id=wid); out = self.proj / 'cache/agent-results' / wid; out.mkdir(parents=True, exist_ok=True)
        for name, data in files.items(): (out / name).write_bytes(data)
        agent(self.proj, 'workorder.submit', id=wid, result=out); agent(self.proj, 'workorder.validate', id=wid); return self.O().state(wid)

    def test_over_the_limit_identity_files_share_a_sheet_with_a_legend(self):
        o = agent(self.proj, 'workorder.prepare', operation='PAGE_REWORK', page=P, note='brighter sky', cast='REF_A,REF_B')['order']
        roles = [i['role'] for i in o['inputs']]; self.assertTrue(roles[0].startswith('IMAGE 1, reference (CANDIDATE): identity of REF_A'), roles[0])
        self.assertIn('IDENTITY_NOT_APPROVED', ' '.join(o['references']['warnings']), 'candidates are given, and said')
        self.assertTrue(any(r.startswith('IMAGE 3, page artwork') for r in roles), roles)
        md = (self.proj / 'work-orders' / o['id'] / 'WORK_ORDER.md').read_text(encoding='utf-8'); self.assertIn('## References', md); self.assertIn('WARNING: IDENTITY_NOT_APPROVED', md)
        o = agent(self.proj, 'workorder.prepare', operation='PAGE_REWORK', page=P, note='brighter sky', cast='REF_A,REF_B', reference_limit=2)['order']
        sheet = o['inputs'][0]; self.assertIn('TOP cell = identity of REF_A; BOTTOM cell = identity of REF_B', sheet['role']); self.assertIn('transport only', sheet['role'])
        f = self.proj / sheet['path']; self.assertEqual(wo.sha(f), sheet['sha256'])
        with Image.open(f) as im:
            self.assertEqual(im.size, (300 + 2 * rf.PAD, 800 + 2 * rf.PAD + rf.GUTTER), 'each file at its own pixels'); self.assertEqual(im.getpixel((2, 2)), rf.GREY)
            self.assertEqual(im.getpixel((rf.PAD + 5, rf.PAD + 400 + rf.GUTTER + 5)), rf.GREY, 'a transparent background shows the neutral grey, not black')
        self.assertEqual(o['references']['images'], 2)
        self.assertIn('REFERENCE_BUDGET_EXCEEDED', agent(self.proj, 'workorder.prepare', ok=False, operation='PAGE_REWORK', page=P, note='x', cast='REF_A,REF_B', reference_limit=1))
        self.assertIn('CAST_UNKNOWN_CHARACTER', agent(self.proj, 'workorder.prepare', ok=False, operation='PAGE_REWORK', page=P, note='x', cast='NOBODY'))
        self.assertIn('WORK_ORDER_REFERENCES_SCOPE_INVALID', agent(self.proj, 'workorder.prepare', ok=False, operation='PAGE_LETTERING_REVIEW_NOTES', page=P, cast='REF_A'))
        f.write_bytes(f.read_bytes() + b'tampered')
        self.assertEqual(self.submit(o['id'], {'x.png': picture(), 'REWORK.md': b'x\n'}), 'REJECTED'); self.assertIn('REFERENCE_SHEET_CHANGED', json.dumps(self.O().events(o['id'])[-1]))

    def test_a_repair_without_a_cast_has_no_references_and_only_its_region_is_taken(self):
        o = agent(self.proj, 'workorder.prepare', operation='PANEL_REPAIR', page=P, note='panel 1: the cup', region='P1')['order']
        self.assertFalse(any('reference' in i['role'] and 'IMAGE' in i['role'] and 'identity' in i['role'] for i in o['inputs']), 'no reference images')
        x, y, w, h = o['scope']['region']; src = ws.Workspace(self.proj).current_source(P)
        self.assertIn(f'x,y,w,h = `{x},{y},{w},{h}`', (self.proj / 'work-orders' / o['id'] / 'WORK_ORDER.md').read_text(encoding='utf-8'), 'Codex is told the region')
        self.assertIn('REGION_OUTSIDE_ARTWORK', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_REPAIR', page=P, note='x', region='0,0,99999,10'))
        self.assertIn('REGION_PANEL_UNKNOWN', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_REPAIR', page=P, note='x', region='P9'))
        self.assertIn('WORK_ORDER_REGION_SCOPE_INVALID', agent(self.proj, 'workorder.prepare', ok=False, operation='PAGE_REWORK', page=P, note='x', region='P1'))
        with Image.open(self.proj / src['path']) as s: size = s.size; before = s.convert('RGB')
        self.assertEqual(self.submit(o['id'], {'fixed.png': picture(size=size, color=(250, 10, 10)), 'REPAIR.md': b'Panel 1: the cup.\n'}), 'VALIDATED')
        self.human(o['id'], 'ACCEPT'); eff = self.O().events(o['id'])[-1]['effect']
        self.assertEqual(eff['locality']['committed'], 'REGION_ONLY'); self.assertGreater(eff['locality']['pixels_changed_outside_region_in_result'], 0); self.assertTrue(eff['locality']['region_changed'])
        with Image.open(self.proj / eff['artwork_candidate']['path']) as c:
            c = c.convert('RGB'); self.assertEqual(c.size, size)
            self.assertEqual(c.getpixel((x + w // 2, y + h // 2)), (250, 10, 10), 'the region is the result')
            outside = (x + w + 2, y + h + 2) if x + w + 2 < size[0] and y + h + 2 < size[1] else (0, size[1] - 1)
            self.assertEqual(c.getpixel(outside), before.getpixel(outside), 'outside the region is the artwork itself')


if __name__ == '__main__': unittest.main()
