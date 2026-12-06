"""WP03 (P1): CANON checks (docs/CANON.md). Synthetic data only. CANON documents with their CURRENT version, candidates
and superseded versions; the style authority given to image work orders and binding them; who is on each page and
whether the library has them; the visible cast; related sources of library entries."""
import shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli, picture
from test_documents import appoint
from test_story_projects import EXAMPLE
from sandwich_studio.story import Store

STYLE = b'# Visual bible\n\n## Line\n\nInk, a brush line that thins at the ends.\n\n## Colour\n\nWatercolour, muted greens.\n'


class CanonChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='canon ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def version(self, did, data, label):
        f = self.tmp / f'{did}-{label}.md'; f.write_bytes(data); return agent(self.proj, 'document.add_version', document=did, file=f, label=label)['version_id']

    def canon(self):
        st = agent(self.proj, 'canon.status'); return st, {d['document']: d for docs in st['categories'].values() for d in docs}

    def test_candidates_superseded_and_the_style_authority_that_binds_image_work(self):
        agent(self.proj, 'document.create', document='STYLE_BIBLE', type='CANON', title='Visual bible', category='VISUAL')
        v1 = self.version('STYLE_BIBLE', STYLE, 'v1'); v2 = self.version('STYLE_BIBLE', STYLE + b'\nMore fog.\n', 'v2')
        st, d = self.canon(); self.assertEqual((d['STYLE_BIBLE']['current'], [x['label'] for x in d['STYLE_BIBLE']['candidates']]), (None, ['v1', 'v2'])); self.assertEqual(st['style_authority']['none'], 'STYLE_AUTHORITY_NOT_APPOINTED')
        appoint(self.proj, 'STYLE_BIBLE', v1); st, d = self.canon(); x = d['STYLE_BIBLE']
        self.assertEqual((x['current']['label'], x['current']['by'], [c['label'] for c in x['candidates']], x['superseded']), ('v1', 'HUMAN_DECISION', ['v2'], []))
        self.assertEqual(st['style_authority']['version_id'], v1)
        o = agent(self.proj, 'workorder.prepare', operation='PAGE_REWORK', page='PAGE_001', note='brighter sky')['order']
        self.assertIn('style authority: CANON VISUAL STYLE_BIBLE v1', ' | '.join(i['role'] for i in o['inputs'])); self.assertEqual(o['source']['style_authority'], v1)
        appoint(self.proj, 'STYLE_BIBLE', v2); x = self.canon()[1]['STYLE_BIBLE']; self.assertEqual(([c['label'] for c in x['superseded']], x['candidates']), (['v1'], []))
        self.assertFalse(agent(self.proj, 'workorder.show', id=o['id'])['currentness']['current'], 'another appointed style makes the order stale')
        agent(self.proj, 'document.create', document='STYLE_TWO', type='CANON', title='Second bible', category='VISUAL'); appoint(self.proj, 'STYLE_TWO', self.version('STYLE_TWO', STYLE, 'v1'))
        self.assertIn('STYLE_AUTHORITY_AMBIGUOUS', self.canon()[0]['style_authority']['none'])
        o2 = agent(self.proj, 'workorder.prepare', operation='PAGE_REWORK', page='PAGE_001', note='x')['order']; self.assertNotIn('style_authority', o2['source'], 'none is chosen between two')

    def test_who_is_on_a_page_and_whether_the_library_has_them(self):
        s = Store(self.proj); pid = s.propose(EXAMPLE)['proposal_id']; s.confirm(pid, None, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # SIMULATED HUMAN
        dl = [d for sc in s.current()['version']['manifest']['scenes'] for d in sc['dialogue']][:2]
        art = self.tmp / 'art.png'; art.write_bytes(picture(size=(800, 1000))); agent(self.proj, 'page.add', page='PAGE_009', title='Nine', art_file=art, dialogue=','.join(d['id'] for d in dl))
        agent(self.proj, 'character.from_story'); sw = agent(self.proj, 'canon.sweep', pages='PAGE_009')
        self.assertEqual({f['code'] for f in sw['pages']['PAGE_009']['findings']}, {'SPEAKER_NOT_IN_VISIBLE_CAST'})
        who = sorted({f['entity'] for f in sw['pages']['PAGE_009']['findings']})
        r = agent(self.proj, 'page.set_cast', page='PAGE_009', masters=','.join(who)); self.assertEqual((r['before'], r['visible_cast']), ([], who))
        f = agent(self.proj, 'canon.sweep', pages='PAGE_009')['pages']['PAGE_009']['findings']; self.assertEqual({(x['code'], x.get('why')) for x in f}, {('CAST_NOT_READY', 'NO_APPROVED_IDENTITY')})
        self.assertIn('CAST_UNKNOWN', agent(self.proj, 'page.set_cast', ok=False, page='PAGE_009', masters='NOBODY'))
        agent(self.proj, 'master.add', id='CREW', kind='GROUP', name='Crew', members=','.join(who)); agent(self.proj, 'page.set_cast', page='PAGE_009', masters='CREW')
        f = agent(self.proj, 'canon.sweep', pages='PAGE_009')['pages']['PAGE_009']['findings']; self.assertNotIn('SPEAKER_NOT_IN_VISIBLE_CAST', {x['code'] for x in f}, 'a group shows its members')
        self.assertIn('PAGE_001', agent(self.proj, 'canon.sweep')['pages'], 'every page by default')

    def test_a_library_entry_shows_its_related_source_section(self):
        agent(self.proj, 'document.create', document='STYLE_BIBLE', type='CANON', title='Visual bible', category='VISUAL'); v1 = self.version('STYLE_BIBLE', STYLE, 'v1')
        mid = agent(self.proj, 'masters.list')['masters'][0]['id']
        agent(self.proj, 'master.link_source', entity=mid, document='STYLE_BIBLE', version_id=v1, heading='Line')
        rel = next(m for m in agent(self.proj, 'masters.list')['masters'] if m['id'] == mid)['related_sources'][0]
        self.assertEqual((rel['heading'], rel['intact'], rel['version_is_current']), ('Line', True, False)); self.assertIn('brush line', rel['text']); self.assertNotIn('Watercolour', rel['text'], 'only its section')
        self.assertIn('SECTION_NOT_FOUND', agent(self.proj, 'master.link_source', ok=False, entity=mid, document='STYLE_BIBLE', version_id=v1, heading='Paper'))
        f = self.proj / 'sources/masters/related' / mid / '0001.json'; f.write_text('{"heading": null}', encoding='utf-8')
        rel = next(m for m in agent(self.proj, 'masters.list')['masters'] if m['id'] == mid)['related_sources']; self.assertIn('problem', rel[0], 'a damaged link is reported; the library still reads')
        from sandwich_studio import canon
        self.assertEqual(canon.section('# A\n```\n# not a heading\n```\nafter\n# B\nb\n', 'A'), '# A\n```\n# not a heading\n```\nafter\n', 'a heading in fenced code is text')
        self.assertIsNotNone(canon.section('## C#\nx\n', 'C#'))
        (self.proj / 'sources/documents/STYLE_BIBLE/DOCUMENT.json').write_text('{', encoding='utf-8')
        self.assertIn('STYLE_AUTHORITY_UNVERIFIED', agent(self.proj, 'canon.status')['style_authority']['none'], 'a document that cannot be read withholds the style')


if __name__ == '__main__': unittest.main()
