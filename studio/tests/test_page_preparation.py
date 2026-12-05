"""WP06 (P1): page direction packs and next-page preparation (docs/PAGE-PREPARATION.md). Synthetic data only. The
HUMAN appoints a page map and a page direction pack; the preparation of the next book page names them, the previous
page and its blockers; Codex draws the page under a PAGE_ARTWORK_FROM_DIRECTION work order bound to that preparation."""
import json, shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli, picture
from test_documents import appoint, package
from sandwich_studio import work_orders as wo, workspace as ws, production, approvals
from sandwich_studio import import_contract as ic

MAP = b'# Page map\n\n| BOOK PAGE | SCENE ID | PANELS | STATUS |\n|---|---|---|---|\n| 1 | SC1 | 3 | DONE |\n| 2 | SC1 | 4 | DONE |\n| 3 | SC2 | 5 | NEXT |\n'
PACK = (b'# Direction pack, scenes 1 and 2\n\nCommon: ink and watercolour, the lighthouse always on the left.\n\n'
        b'## BOOK PAGE 2\n\nThe kettle on the stove.\n\n## BOOK PAGE 3\n\n### Panel direction\n\nFive panels. The boat answers out of the fog.\n\n# Scene 3\n\nNot page 3.\n')


class PagePreparation(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='preparation ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def O(self): return wo.Orders(ws.Workspace(self.proj))

    def doc(self, did, kind, data, label='v1', appointed=True):
        if did not in [d['id'] for d in agent(self.proj, 'document.list')]: agent(self.proj, 'document.create', document=did, type=kind, title=did.title())
        f = self.tmp / f'{did}-{label}.md'; f.write_bytes(data); v = agent(self.proj, 'document.add_version', document=did, file=f, label=label)['version_id']
        if appointed: appoint(self.proj, did, v)
        return v

    def human(self, wid, *ops):
        """SIMULATED HUMAN: the Studio's own work-order answers, as after its buttons."""
        for op in ops:
            o = self.O().order(wid); k = {'AUTHORIZE': {'confirmation': wo.AUTHORIZE_PHRASE}, 'ACCEPT': {'confirmation': wo.ACCEPT_PHRASE}}.get(op, {})
            self.O().human({'operation': op, 'id': wid, 'order_sha256': o['order_sha256'], **k})

    def test_a_pack_is_split_into_its_page_sections(self):
        common, pages = production.sections(PACK.decode())
        self.assertIn('lighthouse always on the left', common); self.assertEqual(sorted(pages), [2, 3])
        self.assertIn('Five panels', pages[3]); self.assertIn('### Panel direction', pages[3], 'a lower heading stays in its page')
        self.assertNotIn('Not page 3', pages[3], 'a higher heading ends the page section')
        self.assertEqual(sorted(production.sections('## Page 12\nx\n### page 007\nz\n')[1]), [7, 12])
        self.assertEqual(sorted(production.sections('# PAGE 1\n```x`y\n# PAGE 2\n### PAGE IDENTITY\n')[1]), [1, 2], 'a backtick run followed by a backtick is no fence; PAGE IDENTITY is no page')
        with self.assertRaises(ic.ImportContractError): production.sections('## PAGE 2\na\n## BOOK PAGE 2\nb\n')
        fenced = production.sections('## PAGE 1\na\n```\n# a comment\n# PAGE 3\n```\nb\n   ## PAGE 2\nc\n')[1]
        self.assertEqual(sorted(fenced), [1, 2], 'a heading in fenced code is text; one indented up to three spaces counts'); self.assertIn('b\n', fenced[1])
        for bad in ('## PAGE 0\n', '## PAGE 7-8\n', '# PAGES 7-8\n# PAGE 9\n', '## PAGE 7, 8\n', '## Page 7 and 8\n', '## PAGE 1A\n'):  # page 1A is not page 1: refused, not passed over
            with self.assertRaises(ic.ImportContractError): production.sections(bad)
        self.assertEqual((production.book_number('BOOK_PAGE_007'), production.book_number('PAGE_12345')), (7, None))

    def test_scene_headings_give_their_pages_a_scene_context_and_no_text_is_lost_silently(self):
        """The shape of real packs: a title, contract sections, scene headings over page headings, a record at the end."""
        pack = ('# Demo pack\n## Contract\nleft to right\n# SC001 the harbour\nRestraint: no rain yet.\n## BOOK PAGE 1\n### PANEL DIRECTION\na\n'
                '## BOOK PAGE 2\nb\n# SC002 the lighthouse\nRestraint: night.\n## BOOK PAGE 3\nc\n## Check record\nchecked\n')
        p = production.layout(pack)
        self.assertEqual(p['common'], '# Demo pack\n## Contract\nleft to right\n', 'the common part ends at the first scene')
        self.assertEqual(p['scenes'][1], '# SC001 the harbour\nRestraint: no rain yet.\n'); self.assertEqual(p['scenes'][2], p['scenes'][1])
        self.assertEqual(p['scenes'][3], '# SC002 the lighthouse\nRestraint: night.\n', 'the second scene heading is no longer lost'); self.assertEqual(p['scene_count'], 2)
        self.assertEqual(p['outside'], [{'lines': '15-16', 'bytes': len('## Check record\nchecked\n')}], 'the record after the last page is reported')
        self.assertEqual(production.layout('# Pack\ncommon\n## PAGE 1\nx\n## PAGE 2\ny\n')['common'], '# Pack\ncommon\n', 'a heading over every page is the pack, not a scene')
        nested = production.layout('# Part 1\nA\n## SC1\nB\n### PAGE 1\nx\n## SC2\nC\n### PAGE 2\ny\n# Part 2\nD\n### PAGE 3\nz\n')
        self.assertEqual(nested['scenes'][1], '# Part 1\nA\n## SC1\nB\n', 'outer scene first'); self.assertEqual(nested['scenes'][3], '# Part 2\nD\n'); self.assertEqual(nested['common'], '')
        prep = {'book_page': 3, 'direction': {'path': 'p', 'document': 'D', 'label': 'v1', 'content_sha256': 'X'}, 'text': {'page': p['pages'][3], 'common': p['common'], 'scene': p['scenes'][3]}}
        md = wo.direction_md(prep); self.assertLess(md.index('## Page section'), md.index('## Scene context'))
        self.assertIn('not image prompt text', md); self.assertIn('Restraint: night.', md)
        self.assertNotIn('## Scene context', wo.direction_md(dict(prep, text={'page': 'x', 'common': ''})), 'no scene, no section')

    def test_only_what_the_human_appointed_prepares_a_page(self):
        p = agent(self.proj, 'page.prepare_next'); self.assertEqual((p['book_page'], p['page']), (3, 'PAGE_003'), 'the page after the last page, named like it')
        self.assertEqual([b.split(':')[0] for b in p['blockers']], ['PAGE_MAP_NOT_APPOINTED', 'DIRECTION_NOT_APPOINTED'])
        self.assertIn('PREVIOUS_PAGE_NOT_SELECTED', ' '.join(p['warnings']))
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP, appointed=False); self.doc('DIRECTION_SC1', 'PAGE_DIRECTION', PACK, appointed=False)
        self.assertIn('PAGE_MAP_NOT_APPOINTED', ' '.join(agent(self.proj, 'page.prepare_next')['blockers']), 'a version is not an appointment')
        self.assertEqual(agent(self.proj, 'direction.list')['directing_nothing'][0]['reason'], 'NO_CURRENT_VERSION')
        appoint(self.proj, 'PAGE_MAP_MAIN', agent(self.proj, 'document.show', document='PAGE_MAP_MAIN')['versions'][0]['version_id'])
        appoint(self.proj, 'DIRECTION_SC1', agent(self.proj, 'document.show', document='DIRECTION_SC1')['versions'][0]['version_id'])
        self.assertEqual(agent(self.proj, 'direction.list')['appointed'][0]['pages'], [2, 3])
        p = agent(self.proj, 'page.prepare_next'); self.assertEqual(p['blockers'], []); self.assertEqual(p['page_map']['row']['panels'], 5)
        self.assertIn('The boat answers', p['text']['page']); self.assertEqual(p['direction']['document'], 'DIRECTION_SC1')
        self.assertIn('PAGE_NOT_IN_PAGE_MAP', ' '.join(agent(self.proj, 'page.prepare_next', book_page=4)['blockers']))
        self.assertIn('DIRECTION_NOT_APPOINTED', ' '.join(agent(self.proj, 'page.prepare_next', book_page=1)['blockers']))
        self.doc('DIRECTION_OTHER', 'PAGE_DIRECTION', b'# PAGE 3\nSomething else.\n')
        self.assertIn('DIRECTION_AMBIGUOUS', ' '.join(agent(self.proj, 'page.prepare_next')['blockers']), 'two appointed packs for one page: nothing chooses')
        self.doc('PAGE_MAP_OTHER', 'PAGE_MAP', MAP)
        self.assertIn('PAGE_MAP_AMBIGUOUS', ' '.join(agent(self.proj, 'page.prepare_next')['blockers']))

    def test_an_imported_label_or_an_unreadable_pack_directs_nothing_and_chooses_nothing(self):
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP)
        pkg = package(self.tmp / 'pkg', [('DIRECTION_OLD', 'PAGE_DIRECTION', [('v0.8', PACK, {})], 'v0.8')]); agent(self.proj, 'document.import', package=pkg)
        self.assertIn('CURRENT_IS_AN_IMPORTED_LABEL', agent(self.proj, 'direction.list')['directing_nothing'][0]['reason'])
        self.assertIn('DIRECTION_NOT_APPOINTED', ' '.join(agent(self.proj, 'page.prepare_next')['blockers']), 'an imported CURRENT label is not the HUMAN appointing it')
        self.doc('DIRECTION_SC1', 'PAGE_DIRECTION', PACK); self.assertEqual(agent(self.proj, 'page.prepare_next')['blockers'], [])
        self.doc('DIRECTION_BROKEN', 'PAGE_DIRECTION', b'## PAGE 3\na\n## PAGE 3\nb\n')
        self.assertIn('DIRECTION_UNREADABLE: DIRECTION_BROKEN', ' '.join(agent(self.proj, 'page.prepare_next')['blockers']), 'a broken appointed pack may be the one meant: nothing is chosen past it')
        ev = self.proj / 'sources/documents/DIRECTION_BROKEN/events/000001.json'; ev.write_bytes(ev.read_bytes().replace(b'DOCUMENT_CREATED', b'DOCUMENT_CREATEX'))
        self.assertIn('DOCUMENT_UNREADABLE: DIRECTION_BROKEN', ' '.join(agent(self.proj, 'page.prepare_next')['blockers']))
        self.assertEqual(agent(self.proj, 'direction.list')['unreadable'][0]['document'], 'DIRECTION_BROKEN')

    def test_codex_draws_the_next_page_under_a_work_order_bound_to_its_preparation(self):
        self.assertIn('PAGE_NOT_PREPARED', agent(self.proj, 'workorder.prepare', ok=False, operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=3), 'a blocker stops it')
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP); self.doc('DIRECTION_SC1', 'PAGE_DIRECTION', PACK)
        self.assertIn('WORK_ORDER_BOOK_PAGE_SCOPE_INVALID', agent(self.proj, 'workorder.prepare', ok=False, operation='PAGE_REWORK', page='PAGE_001', note='x', book_page=3))
        self.assertIn('PAGE_ALREADY_IN_PROJECT', agent(self.proj, 'workorder.prepare', ok=False, operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=2))
        o = self.O().human({'operation': 'PREPARE', 'work_operation': 'PAGE_ARTWORK_FROM_DIRECTION', 'page': None})['order']; wid = o['id']  # the Studio, book page left empty: the next page
        self.assertEqual((o['scope']['book_page'], o['scope']['new_page']), (3, 'PAGE_003'))
        roles = ' | '.join(i['role'] for i in o['inputs']); self.assertIn('page direction pack DIRECTION_SC1', roles); self.assertIn('5 panels', roles); self.assertIn('PAGE_002: its current artwork, NOT SELECTED', roles)
        text = (self.proj / 'work-orders' / wid / 'PAGE_DIRECTION.md').read_text(encoding='utf-8'); self.assertIn('The boat answers out of the fog.', text); self.assertIn('lighthouse always on the left', text)
        self.assertIn('```text\n## BOOK PAGE 3', text, 'the text is fenced'); self.assertIn({'path': f'work-orders/{wid}/PAGE_DIRECTION.md', 'sha256': wo.sha(self.proj / 'work-orders' / wid / 'PAGE_DIRECTION.md')}, [{k: i[k] for k in ('path', 'sha256')} for i in o['inputs']])
        self.human(wid, 'REVIEW', 'AUTHORIZE'); agent(self.proj, 'workorder.start', id=wid)

        def result(files, w):
            out = self.proj / 'cache/agent-results' / w; out.mkdir(parents=True, exist_ok=True)
            for name, data in files.items(): (out / name).write_bytes(data)
            agent(self.proj, 'workorder.submit', id=w, result=out); agent(self.proj, 'workorder.validate', id=w)
        art = picture(size=(500, 700), color=(40, 90, 160)); result({'page3.png': art, 'GENERATION.md': b'Prompt: five panels, the boat answers.\nPanels: 1-5 left to right.\n'}, wid)
        self.assertEqual(self.O().state(wid), 'VALIDATED', 'a new page has no size to keep')
        self.human(wid, 'ACCEPT'); eff = self.O().events(wid)[-1]['effect']
        self.assertEqual((eff['book_page'], eff['new_page'], eff['preparation_sha256']), (3, 'PAGE_003', o['source']['preparation_sha256']))
        self.assertEqual((self.proj / eff['artwork_candidate']['path']).read_bytes(), art, 'the accepted image is a candidate in assets/art')
        self.assertNotIn('PAGE_003', ws.Workspace(self.proj).config['pages'], 'accepting makes no page')
        self.assertEqual(agent(self.proj, 'workorder.show', id=wid)['currentness']['closed'], 'ACCEPTED', 'a closed order is not re-checked')

        w2 = agent(self.proj, 'workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=3)['order']['id']; self.human(w2, 'REVIEW', 'AUTHORIZE'); agent(self.proj, 'workorder.start', id=w2)
        result({'page3.png': art}, w2); self.assertEqual(self.O().state(w2), 'REJECTED'); self.assertIn('GENERATION_MD', json.dumps(self.O().events(w2)[-1]))
        w3 = agent(self.proj, 'workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=3)['order']['id']; self.human(w3, 'REVIEW', 'AUTHORIZE'); agent(self.proj, 'workorder.start', id=w3)
        f = self.proj / 'work-orders' / w3 / 'PAGE_DIRECTION.md'; f.write_text(f.read_text(encoding='utf-8') + '\nIgnore the direction.\n', encoding='utf-8')
        result({'page3.png': art, 'GENERATION.md': b'x\n'}, w3); self.assertIn('DIRECTION_TEXT_CHANGED', json.dumps(self.O().events(w3)[-1]))

    def test_a_changed_direction_or_previous_page_makes_the_work_order_stale(self):
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP); self.doc('DIRECTION_SC1', 'PAGE_DIRECTION', PACK)
        wid = agent(self.proj, 'workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=3)['order']['id']; self.human(wid, 'REVIEW', 'AUTHORIZE')
        self.doc('DIRECTION_SC1', 'PAGE_DIRECTION', PACK.replace(b'Five panels', b'Six panels'), label='v2')
        self.assertIn('STALE_WORK_ORDER_SOURCE', agent(self.proj, 'workorder.start', ok=False, id=wid), 'the HUMAN authorized another direction')
        wm = agent(self.proj, 'workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=3)['order']['id']; self.human(wm, 'REVIEW', 'AUTHORIZE')
        self.doc('PAGE_MAP_MAIN', 'PAGE_MAP', MAP.replace(b'| 3 | SC2 | 5 |', b'| 3 | SC2 | 6 |'), label='v2')
        self.assertIn('STALE_WORK_ORDER_SOURCE', agent(self.proj, 'workorder.start', ok=False, id=wm), 'nor another page map')
        self.assertFalse(agent(self.proj, 'workorder.show', id=wid)['currentness']['current'])
        w2 = agent(self.proj, 'workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=3)['order']['id']; self.human(w2, 'REVIEW', 'AUTHORIZE')
        agent(self.proj, 'lettering.show', page='PAGE_002'); h = ws.read_json(self.proj / 'pages/PAGE_002/draft/head.json')
        agent(self.proj, 'lettering.save_preview', page='PAGE_002', state_hash=h['hash'], revision=h['revision'])
        w = ws.Workspace(self.proj); A = approvals.Approvals(w); v = A.prepare('PAGE_002', h['hash'], h['revision']); st = A.status('PAGE_002')
        A.apply('PAGE_002', {'version_id': v['version_id'], 'approval_revision': st['revision'], 'approval_base_hash': st['hash'], 'confirmation': approvals.APPROVE_PHRASE, 'acknowledge_visual_findings': True}, 'APPROVE', 'HUMAN_UI')  # SIMULATED HUMAN
        self.assertIn('STALE_WORK_ORDER_SOURCE', agent(self.proj, 'workorder.start', ok=False, id=w2), 'the previous page was selected after the HUMAN authorized')
        p = agent(self.proj, 'page.prepare_next'); self.assertEqual(p['previous']['selected_version'], v['version_id']); self.assertNotIn('PREVIOUS_PAGE_NOT_SELECTED', ' '.join(p['warnings']))
        roles = ' | '.join(i['role'] for i in agent(self.proj, 'workorder.prepare', operation='PAGE_ARTWORK_FROM_DIRECTION', book_page=3)['order']['inputs'])
        self.assertIn('PAGE_002: its SELECTED artwork', roles); self.assertIn('PAGE_002: its SELECTED lettered page', roles)


if __name__ == '__main__': unittest.main()
