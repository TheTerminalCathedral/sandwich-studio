"""WP06 (P1): the production core (docs/PRODUCTION-STATE.md, docs/PAGE-NUMBERING.md, docs/IMAGE-METHOD.md). Synthetic
data only. The production state compiled from the records; the batch preflight that checks every target page and
gives each ready page its closure; preparing work orders for the ready pages; renumbering and page insertion that only
the HUMAN confirms; and repairing a region from an earlier artwork of the page."""
import json, shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli, picture
from test_documents import appoint
from sandwich_studio import work_orders as wo, workspace as ws, production, numbering, decisions, approvals, preflight

MAP = b'# Page map\n\n| BOOK PAGE | SCENE ID | PANELS | STATUS |\n|---|---|---|---|\n| 1 | SC1 | 3 | DONE |\n| 2 | SC1 | 4 | DONE |\n| 3 | SC2 | 5 | NEXT |\n| 4 | SC2 | 4 | NEXT |\n| 5 | SC3 | 2 | NEXT |\n'
PACK = b'# Direction pack\n\nCommon: ink and watercolour.\n\n## BOOK PAGE 2\n\nThe kettle.\n\n## BOOK PAGE 3\n\nThe boat in the fog.\n\n## BOOK PAGE 4\n\nThe harbour at night.\n'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='production core ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def W(self): return ws.Workspace(self.proj)

    def O(self): return wo.Orders(self.W())

    def doc(self, did, kind, data, label='v1'):
        if did not in [d['id'] for d in agent(self.proj, 'document.list')]: agent(self.proj, 'document.create', document=did, type=kind, title=did.title())
        f = self.tmp / f'{did}-{label}.md'; f.write_bytes(data); v = agent(self.proj, 'document.add_version', document=did, file=f, label=label)['version_id']; appoint(self.proj, did, v); return v

    def human(self, wid, *ops):
        """SIMULATED HUMAN: the Studio's own work-order answers, as after its buttons."""
        for op in ops:
            o = self.O().order(wid); k = {'AUTHORIZE': {'confirmation': wo.AUTHORIZE_PHRASE}, 'ACCEPT': {'confirmation': wo.ACCEPT_PHRASE}}.get(op, {})
            self.O().human({'operation': op, 'id': wid, 'order_sha256': o['order_sha256'], **k})

    def confirm(self, rid):
        """SIMULATED HUMAN: the answer under Decisions, after the Studio's window."""
        w = self.W(); D = decisions.Decisions(w, approvals.Approvals(w)); r = D.show(rid)['request']
        return D.answer({'id': rid, 'request_sha256': r['request_sha256'], 'answer': 'CONFIRM', 'looked': True})

    def orders_count(self): return len(list((self.proj / 'work-orders').glob('WO-*'))) if (self.proj / 'work-orders').is_dir() else 0


class StateAndPreflight(Base):
    def test_the_preflight_checks_every_page_and_the_batch_prepares_only_the_ready_ones(self):
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP); self.doc('DIRECTION_MAIN', 'PAGE_DIRECTION', PACK)
        s = agent(self.proj, 'production.state'); st = {e['book_page']: e for e in s['pages']}
        self.assertEqual(sorted(st), [1, 2, 3, 4, 5]); self.assertEqual((st[1]['page'], st[1]['stage'], st[3]['stage'], st[3]['page']), ('PAGE_001', 'LETTERING', 'PLANNED', None))
        self.assertEqual(agent(self.proj, 'production.state')['state_sha256'], s['state_sha256'], 'compiled the same from the same records')

        before = self.orders_count(); pf = agent(self.proj, 'production.preflight', operation='COMPOSITION_PROPOSAL', pages='2-5')
        self.assertEqual(self.orders_count(), before, 'a preflight writes nothing'); self.assertEqual((pf['ready'], pf['blocked']), ([3, 4], [2, 5]))
        by = {r['target']: r for r in pf['pages']}; self.assertIn('PAGE_ALREADY_IN_PROJECT', ' '.join(by[2]['blockers'])); self.assertIn('DIRECTION_NOT_APPOINTED', ' '.join(by[5]['blockers']))
        self.assertIn('preparation_sha256', by[3]['closure']['source']); self.assertNotIn('WO-0000', json.dumps(by[3]['closure']), 'the closure names no work order id')
        nobody = agent(self.proj, 'production.preflight', operation='COMPOSITION_PROPOSAL', pages='3,4', cast='NOBODY_AT_ALL')
        self.assertEqual(nobody['ready'], [], 'a cast that does not close blocks each page'); self.assertTrue(all(r['blockers'] for r in nobody['pages']), 'and the preflight did not stop at the first')

        b = agent(self.proj, 'workorder.prepare_batch', operation='COMPOSITION_PROPOSAL', pages='2-5')
        self.assertEqual([x['target'] for x in b['prepared']], [3, 4]); self.assertTrue(all(x['same_as_preflight'] for x in b['prepared']), 'each order is bound to exactly its closure')
        self.assertEqual(sorted(x['target'] for x in b['not_prepared']), [2, 5]); self.assertEqual({self.O().state(x['id']) for x in b['prepared']}, {'PREPARED'}, 'prepared, not authorized')
        again = agent(self.proj, 'production.preflight', operation='COMPOSITION_PROPOSAL', pages='3-4'); self.assertIn('WORK_ORDER_ALREADY_OPEN', json.dumps(again['pages']))
        st = {e['book_page']: e for e in agent(self.proj, 'production.state')['pages']}; self.assertEqual((st[3]['stage'], st[3]['open_work_orders']), ('IN_WORK', 1))

        pg = agent(self.proj, 'production.preflight', operation='PAGE_REGION_PROPOSAL', pages='PAGE_001,2'); self.assertEqual(pg['ready'], ['PAGE_001', 'PAGE_002'], 'page ids and book numbers')
        self.assertIn('PAGES_INVALID', agent(self.proj, 'production.preflight', ok=False, operation='PAGE_REGION_PROPOSAL', pages='PAGE_999'))
        self.assertIn('PAGES_REQUIRED', agent(self.proj, 'production.preflight', ok=False, operation='PANEL_REPAIR'))
        rep = agent(self.proj, 'production.preflight', operation='PANEL_REPAIR', pages='PAGE_001'); self.assertIn('WORK_ORDER_NOTE_REQUIRED', ' '.join(rep['pages'][0]['blockers']))


class Numbering(Base):
    def test_an_insertion_moves_the_pages_on_only_when_the_human_confirms_it(self):
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP); self.doc('DIRECTION_MAIN', 'PAGE_DIRECTION', PACK)
        r = agent(self.proj, 'pages.insert', at=2, reason='A new page between the kitchen and the boat.')
        self.assertEqual(r['reserved'], 'PAGE_002B'); self.assertEqual([(c['page'], c['from'], c['to']) for c in r['changes']], [('PAGE_002B', None, 2), ('PAGE_002', 2, 3)])
        self.assertEqual(numbering.numbers(self.W())['PAGE_002'], 2, 'nothing moves before the HUMAN confirms'); self.assertEqual(agent(self.proj, 'pages.numbering')['epochs'], [])
        self.assertIn('NUMBERING_NUMBER_TWICE', agent(self.proj, 'pages.renumber', ok=False, numbers='PAGE_002=1', reason='x'))
        other = agent(self.proj, 'pages.renumber', numbers='PAGE_002=9', reason='a second, competing proposal')
        self.confirm(r['decision']); w = self.W(); n = numbering.numbers(w)
        self.assertEqual((n['PAGE_001'], n['PAGE_002B'], n['PAGE_002']), (1, 2, 3)); self.assertEqual(self.W().config['pages'].keys(), w.config['pages'].keys(), 'no page renamed or made')
        self.assertEqual(agent(self.proj, 'decision.show', id=other['decision'])['state'], 'STALE', 'a proposal on the earlier numbering is stale')
        ep = agent(self.proj, 'pages.numbering')['epochs']; self.assertEqual((len(ep), ep[0]['decided']['by'], ep[0]['reserved']), (1, 'HUMAN', 'PAGE_002B'))

        p2 = production.prepare(w, 2); self.assertEqual((p2['page'], p2['page_in_project']), ('PAGE_002B', False))
        self.assertIn('PAGE_MAP_FOR_EARLIER_NUMBERING', ' '.join(p2['blockers'])); self.assertIn('DIRECTION_FOR_EARLIER_NUMBERING', ' '.join(p2['blockers']))
        self.assertEqual(p2['numbering']['epoch'], 1, 'the preparation is bound to the numbering')
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP.replace(b'| 5 | SC3 | 2 | NEXT |\n', b'| 5 | SC3 | 2 | NEXT |\n| 6 | SC3 | 3 | NEXT |\n'), 'v2')
        self.doc('DIRECTION_MAIN', 'PAGE_DIRECTION', PACK.replace(b'## BOOK PAGE 2\n\nThe kettle.', b'## BOOK PAGE 2\n\nThe new page: the letter.\n\n## BOOK PAGE 3\n\nThe kettle.').replace(b'## BOOK PAGE 3\n\nThe boat', b'## BOOK PAGE 5\n\nThe boat', 1), 'v2')
        p2 = production.prepare(self.W(), 2); self.assertEqual(p2['blockers'], []); self.assertIn('The new page: the letter.', p2['text']['page'])
        p3 = production.prepare(self.W(), 3); self.assertEqual((p3['page'], p3['page_in_project']), ('PAGE_002', True))
        self.assertIn('NO_PREVIOUS_PAGE', ' '.join(p3['warnings']), 'the reserved page is no page yet')

    def test_a_later_numbering_keeps_the_block_and_a_forged_proposal_is_refused(self):
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP); self.doc('DIRECTION_MAIN', 'PAGE_DIRECTION', PACK)
        self.confirm(agent(self.proj, 'pages.insert', at=2, reason='a new page 2')['decision'])
        self.confirm(agent(self.proj, 'pages.renumber', numbers='PAGE_001=9', reason='an unrelated move', numbered_documents='PAGE_MAP_MAIN')['decision'])
        self.assertIn('DIRECTION_FOR_EARLIER_NUMBERING', ' '.join(production.prepare(self.W(), 2)['blockers']), 'an unrelated later numbering does not lift the block')
        self.assertEqual(production._page_id(None, 22, {1: ['PAGE_001'], 21: ['EPILOGUE']}), 'PAGE_022', 'an id without a number gives no stem')
        r = numbering.propose(self.W(), numbers_text='PAGE_002=12', reason='x'); f = self.proj / 'sources/numbering/proposals' / f"{r['proposal_sha256']}.json"
        forged = json.loads(f.read_bytes()); forged['numbers']['PAGE_002B'] = 13; data = (json.dumps(forged, indent=1, sort_keys=True) + '\n').encode()
        from sandwich_studio import import_contract as ic
        h = ic.sha(data); (f.parent / f'{h}.json').write_bytes(data)
        self.assertIn('NUMBERING_CHANGED_SINCE_PROPOSED', agent(self.proj, 'decision.request', ok=False, kind='PAGE_NUMBERING', proposal=h), 'what the HUMAN would confirm is computed from the numbers themselves')

    def test_a_number_held_by_a_renumbered_page_needs_an_insertion(self):
        r = agent(self.proj, 'pages.renumber', numbers='PAGE_002=5', reason='page 2 moves to the end'); self.confirm(r['decision'])
        p = production.prepare(self.W(), 2); self.assertIn('PAGE_ID_TAKEN', ' '.join(p['blockers'])); self.assertFalse(p['page_in_project'])
        self.assertEqual(production.prepare(self.W(), 5)['page'], 'PAGE_002')
        (self.proj / 'sources/numbering/epochs/0001.json').write_text('{}', encoding='utf-8')
        self.assertIn('NUMBERING_DAMAGED', agent(self.proj, 'pages.numbering', ok=False), 'a damaged numbering refuses, it does not guess')


class RepairSource(Base):
    P = 'PAGE_001'

    def run_order(self, files, **k):
        wid = agent(self.proj, 'workorder.prepare', operation='PANEL_REPAIR', page=self.P, note='panel 1: the hand', **k)['order']['id']; self.human(wid, 'REVIEW', 'AUTHORIZE')
        agent(self.proj, 'workorder.start', id=wid); out = self.proj / 'cache/agent-results' / wid; out.mkdir(parents=True, exist_ok=True)
        for name, data in files.items(): (out / name).write_bytes(data)
        agent(self.proj, 'workorder.submit', id=wid, result=out); agent(self.proj, 'workorder.validate', id=wid); return wid

    def test_a_region_is_repaired_from_an_earlier_artwork_of_the_page(self):
        agent(self.proj, 'lettering.show', page=self.P); old = self.W().current_source(self.P)
        first = self.run_order({'fixed.png': picture(color=(90, 160, 200)), 'REPAIR.md': b'Panel 1 repaired.\n'}); self.human(first, 'ACCEPT')
        c = self.O().events(first)[-1]['effect']['artwork_candidate']['path']; p = agent(self.proj, 'artwork.preview_replacement', page=self.P, candidate=c)
        agent(self.proj, 'artwork.replace', work_order=first, page=self.P, candidate=c, state_hash=p['head'], revision=p['revision'], preview_digest=p['preview_digest'])
        run = agent(self.proj, 'run.create', page=self.P, label='hand repairs')['run_id']; agent(self.proj, 'run.add_attempt', page=self.P, run=run, work_order=first)
        cur = self.W().current_source(self.P)['path']; self.assertNotEqual(cur, old['path'])

        self.assertIn('REPAIR_SOURCE_SCOPE_INVALID', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_REPAIR', page=self.P, note='x', repair_source=old['path']), 'only with a region')
        self.assertIn('REPAIR_SOURCE_IS_THE_CURRENT_ARTWORK', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_REPAIR', page=self.P, note='x', region='P1', repair_source=cur))
        self.assertIn('REPAIR_SOURCE_NOT_OF_THIS_PAGE', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_REPAIR', page=self.P, note='x', region='P1', repair_source='assets/art/nothing.png'))
        o = agent(self.proj, 'workorder.prepare', operation='PANEL_REPAIR', page=self.P, note='panel 1 as it was', region='P1', repair_source=old['path'])['order']
        self.assertEqual((o['scope']['repair_source']['origin'], o['scope']['repair_source']['sha256']), ('EARLIER_PAGE_ARTWORK', old['sha256']))
        self.assertIn('repair source', ' | '.join(i['role'] for i in o['inputs'])); self.assertIn('Repair source', (self.proj / 'work-orders' / o['id'] / 'WORK_ORDER.md').read_text(encoding='utf-8'))
        art = f"sources/runs/{self.P}/{run}/attempts/0001/files/result/fixed.png"
        o2 = agent(self.proj, 'workorder.prepare', operation='PANEL_REPAIR', page=self.P, note='panel 1 from the first try', region='P1', repair_source=art)['order']
        self.assertEqual((o2['scope']['repair_source']['origin'], o2['scope']['repair_source']['attempt']), ('RUN_ATTEMPT', 1))
        self.assertIn('REPAIR_SOURCE_NOT_AN_ART_FILE', agent(self.proj, 'workorder.prepare', ok=False, operation='PANEL_REPAIR', page=self.P, note='x', region='P1', repair_source=f"sources/runs/{self.P}/{run}/attempts/0001/files/result/REPAIR.md"))

        wid = self.run_order({'r.png': picture(color=(10, 200, 10)), 'REPAIR.md': b'Panel 1 taken back from the earlier artwork.\n'}, region='P1', repair_source=old['path'])
        self.assertEqual(self.O().state(wid), 'VALIDATED'); self.human(wid, 'ACCEPT'); eff = self.O().events(wid)[-1]['effect']
        self.assertEqual((eff['repair_source']['path'], eff['locality']['committed']), (old['path'], 'REGION_ONLY'))
        # a source that changes after preparation is refused at validation
        w3 = agent(self.proj, 'workorder.prepare', operation='PANEL_REPAIR', page=self.P, note='again', region='P1', repair_source=art)['order']['id']; self.human(w3, 'REVIEW', 'AUTHORIZE'); agent(self.proj, 'workorder.start', id=w3)
        (self.proj / art).write_bytes(picture(color=(1, 1, 1))); out = self.proj / 'cache/agent-results' / w3; out.mkdir(parents=True, exist_ok=True)
        (out / 'r.png').write_bytes(picture()); (out / 'REPAIR.md').write_bytes(b'x\n'); agent(self.proj, 'workorder.submit', id=w3, result=out); agent(self.proj, 'workorder.validate', id=w3)
        self.assertEqual(self.O().state(w3), 'REJECTED'); self.assertIn('REPAIR_SOURCE_CHANGED', json.dumps(self.O().events(w3)[-1]))


if __name__ == '__main__': unittest.main()
