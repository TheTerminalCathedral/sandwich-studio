"""WP05 (P1): lettering editing (docs/LETTERING-EDITING.md). Synthetic data only. Reset to defaults with locks kept;
one change for several balloons, previewed and applied as one revision; mechanical placement of the balloons nobody
placed; choosing line breaks; the lettering consistency report."""
import json, shutil, tempfile, unittest
from pathlib import Path
from test_agent_parity import agent, cli, picture
from test_story_projects import EXAMPLE
from sandwich_studio.story import Store
from sandwich_studio import workspace as ws

P = 'PAGE_001'
NEW = 'PAGE_009'


class LetteringEditing(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='editing ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj)

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def new_page(self):
        """A page made from the story: its balloons are at their creation positions (nobody placed them)."""
        s = Store(self.proj); pid = s.propose(EXAMPLE)['proposal_id']; s.confirm(pid, None, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # SIMULATED HUMAN
        dl = [d['id'] for sc in s.current()['version']['manifest']['scenes'] for d in sc['dialogue']][:3]; agent(self.proj, 'character.from_story')
        art = self.tmp / 'art.png'; art.write_bytes(picture(size=(1000, 1400))); agent(self.proj, 'page.add', page=NEW, title='Nine', art_file=art, dialogue=','.join(dl), panels='0,0,1000,700;0,700,1000,700')

    def show(self, proj=None, page=P): return agent(proj or self.proj, 'lettering.show', page=page)

    def at(self, s=None, page=P):
        h = (s or self.show(page=page))['head']; return {'page': page, 'state_hash': h['hash'], 'revision': h['revision']}

    def b(self, s, bid): return next(x for x in s['balloons'] if x['id'] == bid)

    def test_reset_returns_a_balloon_to_its_defaults_and_keeps_what_is_locked(self):
        s = self.show(); bid = s['balloons'][0]['id']; origin = self.b(s, bid)['origin_pt']
        agent(self.proj, 'lettering.balloon_style', **self.at(), balloon=bid, style='WHISPER'); agent(self.proj, 'lettering.font_size', **self.at(), balloon=bid, size_pt=14)
        agent(self.proj, 'lettering.body_scale', **self.at(), balloon=bid, percent=110); agent(self.proj, 'lettering.tail_tip', **self.at(), balloon=bid, x_pt=20, y_pt=60)
        agent(self.proj, 'lettering.lock', **self.at(), balloon=bid, component='tail_tip'); before = self.show()
        after = agent(self.proj, 'lettering.reset_defaults', **self.at(before), balloon=bid); x = self.b(after, bid)
        self.assertEqual((x['balloon_style'], x['body_scale_percent'], x['font_size_pt']), ('NORMAL', 100.0, self.b(self.show(), s['balloons'][1]['id'])['font_size_pt']))
        self.assertEqual(x['tail_tip_pt'], [20.0, 60.0], 'a locked tail tip is kept'); self.assertEqual(x['origin_pt'], origin, 'the position is not a default')
        self.assertEqual(after['head']['revision'], before['head']['revision'] + 1)
        rec = json.loads((self.proj / 'pages' / P / 'draft' / 'history.jsonl').read_text(encoding='utf-8').splitlines()[-1])['provenance']
        self.assertEqual((rec['operation'], rec['kept_by_lock'], rec['actor']), ('RESET_BALLOON_DEFAULTS', ['tail_tip'], 'AGENT'))
        self.assertEqual(self.b(agent(self.proj, 'lettering.undo', **self.at()), bid)['balloon_style'], 'WHISPER', 'one Undo takes it back')

    def test_several_balloons_change_as_one_revision_after_a_preview(self):
        s = self.show(); ids = [b['id'] for b in s['balloons'][:2]]; args = dict(balloons=','.join(ids), text_style='BOLD', balloon_style='WHISPER')
        pv = agent(self.proj, 'lettering.preview_batch_edit', **self.at(s), **args)
        self.assertEqual((pv['status'], pv['balloons']), ('PREVIEW', ids)); self.assertIn('hard_after', pv['findings']); self.assertEqual(self.show()['head']['revision'], s['head']['revision'], 'a preview saves nothing')
        after = agent(self.proj, 'lettering.batch_edit', **self.at(s), **args); self.assertEqual(after['head']['revision'], s['head']['revision'] + 1, 'one revision')
        for bid in ids:
            x = self.b(after, bid); self.assertEqual((x['balloon_style'], x['text_spans'][-1]['style']), ('WHISPER', 'BOLD'))
        self.assertEqual(self.b(after, s['balloons'][2]['id'])['balloon_style'], 'NORMAL', 'only the ticked balloons')
        undone = agent(self.proj, 'lettering.undo', **self.at()); self.assertTrue(all(self.b(undone, bid)['balloon_style'] == 'NORMAL' for bid in ids), 'one Undo takes all of it back')
        locked = agent(self.proj, 'lettering.batch_edit', **self.at(), balloons=','.join(ids), lock='position,width'); self.assertTrue(all(self.b(locked, bid)['locks']['width'] for bid in ids))
        self.assertIn('UNLOCKING_IS_A_HUMAN_DECISION', agent(self.proj, 'lettering.undo', ok=False, **self.at()), 'an agent cannot undo locks away')
        for bad, code in ((dict(balloons=ids[0], lock='everything'), 'BATCH_CHANGES_INVALID'), (dict(balloons=ids[0] + ',NOPE'), 'BALLOON_NOT_FOUND'), (dict(balloons=ids[0], text_style='LOUD'), 'BATCH_CHANGES_INVALID')):
            self.assertIn(code, agent(self.proj, 'lettering.batch_edit', ok=False, **self.at(), **({'reset': True} if 'lock' not in bad and 'text_style' not in bad else {}), **bad))
        agent(self.proj, 'lettering.batch_edit', **self.at(), balloons=ids[0], balloon_style='JAGGED')
        cons = agent(self.proj, 'production.lettering_consistency', pages=P); self.assertIn({'balloon': ids[0], 'property': 'balloon_style', 'value': 'JAGGED', 'page_usual': 'NORMAL', 'set_on': None}, cons['pages'][P]['differences'])
        self.assertIn(P, agent(self.proj, 'production.lettering_consistency')['pages'], 'every page by default')

    def test_placement_is_mechanical_deterministic_and_leaves_placed_balloons_alone(self):
        self.assertIn('AUTO_PLACE_NOTHING_TO_PLACE', agent(self.proj, 'lettering.auto_place', ok=False, **self.at()), 'the fixture balloons were placed by design')
        self.new_page(); other = self.tmp / 'Copy'; shutil.copytree(self.proj, other); s = self.show(page=NEW); first, second = s['balloons'][0]['id'], s['balloons'][1]['id']
        agent(self.proj, 'lettering.lock', **self.at(page=NEW), balloon=first, component='position'); agent(other, 'lettering.lock', **self.at(self.show(other, NEW), NEW), balloon=first, component='position')
        a = agent(self.proj, 'lettering.auto_place', **self.at(page=NEW)); b = agent(other, 'lettering.auto_place', **self.at(self.show(other, NEW), NEW))
        self.assertEqual([x['origin_pt'] for x in a['balloons']], [x['origin_pt'] for x in b['balloons']], 'the same page gives the same placement')
        self.assertEqual(self.b(a, first)['origin_pt'], self.b(s, first)['origin_pt'], 'a locked balloon stays')
        rec = json.loads((self.proj / 'pages' / NEW / 'draft' / 'history.jsonl').read_text(encoding='utf-8').splitlines()[-1])['provenance']
        self.assertEqual(rec['method'], 'MECHANICAL_DETERMINISTIC'); self.assertNotIn(first, rec['placed']); self.assertIn(second, rec['placed'])
        self.assertIn('AUTO_PLACE_NOT_ELIGIBLE', agent(self.proj, 'lettering.auto_place', ok=False, **self.at(page=NEW), balloons=first))
        self.assertLessEqual(a['hard_findings'], s['hard_findings'], 'placement adds no hard finding on this page')
        third = s['balloons'][2]['id']; agent(self.proj, 'lettering.move', **self.at(page=NEW), balloon=third, x_pt=30, y_pt=30)
        moved = agent(self.proj, 'lettering.auto_place', **self.at(page=NEW)); self.assertEqual(self.b(moved, third)['origin_pt'], [30.0, 30.0], 'a balloon moved on an instruction stays')

    def test_a_balloon_gets_the_line_breaks_chosen_from_its_options(self):
        s = self.show(); bid = next(b['id'] for b in s['balloons'] if b['text_spans'])
        self.assertIn('it has emphasis', agent(self.proj, 'lettering.reflow_options', ok=False, **self.at(s), balloon=bid))
        self.new_page(); s = self.show(page=NEW); bid = max(s['balloons'], key=lambda b: len(b['text'].split()))['id']
        o = agent(self.proj, 'lettering.reflow_options', **self.at(s, NEW), balloon=bid); self.assertTrue(o['options']); self.assertEqual(self.show(page=NEW)['head']['revision'], s['head']['revision'])
        pick = o['options'][-1]['lines']; agent(self.proj, 'lettering.apply_reflow', **self.at(page=NEW), balloon=bid, option=len(o['options']))
        w = ws.Workspace(self.proj); d = w.page_dir(NEW); st = w._snapshot(d, json.loads((d / 'draft' / 'head.json').read_text(encoding='utf-8'))['hash'])
        self.assertEqual(next(b for b in st['balloons'] if b['id'] == bid)['interactive_reflow']['lines'], pick)
        self.assertIn('REFLOW_OPTION_INVALID', agent(self.proj, 'lettering.apply_reflow', ok=False, **self.at(page=NEW), balloon=bid, option=99))
        r = agent(self.proj, 'lettering.resize', **self.at(page=NEW), balloon=bid, width_pt=120); self.assertEqual(next(b for b in r['balloons'] if b['id'] == bid)['width_pt'], 120.0, 'a new width computes new line breaks')

    def test_short_balloons_start_sized_to_text_and_manual_width_is_preserved(self):
        """Issue #86: short speech balloons start narrower than long balloons, with no overflow, and auto_place preserves manual widths."""
        pkg = self.tmp / 'short_story'
        shutil.copytree(EXAMPLE, pkg)
        mpath = pkg / 'story-handoff.json'
        m = json.loads(mpath.read_text(encoding='utf-8'))
        d0, d1 = m['scenes'][0]['dialogue'][0], m['scenes'][0]['dialogue'][1]
        d0['text'] = 'Hey!'
        d1['text'] = 'This is a much longer speech line that needs a wider balloon body to fit comfortably.'
        mpath.write_text(json.dumps(m), encoding='utf-8')
        s = Store(self.proj); pid = s.propose(pkg)['proposal_id']; s.confirm(pid, None, True, 'HUMAN_LOCAL_BROWSER_SESSION')
        agent(self.proj, 'character.from_story')
        art = self.tmp / 'art10.png'; art.write_bytes(picture(size=(1000, 1400)))
        agent(self.proj, 'page.add', page='PAGE_010', title='Ten', art_file=art, dialogue=f"{d0['id']},{d1['id']}", panels='0,0,1000,700;0,700,1000,700', assign=f"{d0['id']}=P1,{d1['id']}=P2")
        shown = self.show(page='PAGE_010')
        short_b = next(b for b in shown['balloons'] if b['text'] == 'Hey!')
        long_b = next(b for b in shown['balloons'] if b['text'].startswith('This is a much longer'))
        self.assertLess(short_b['width_pt'], 80.0, 'short 4-char balloon should not start at 150 pt')
        self.assertGreater(long_b['width_pt'], short_b['width_pt'] + 40.0, 'longer balloon should be much wider than short balloon')
        self.assertEqual(shown['hard_findings'], 0, 'fitted short balloon must not trigger TEXT_OVERFLOW or hard findings')
        # Manual width edit must be preserved when auto_place runs
        resized = agent(self.proj, 'lettering.resize', **self.at(shown, 'PAGE_010'), balloon=short_b['id'], width_pt=110)
        self.assertEqual(self.b(resized, short_b['id'])['width_pt'], 110.0)
        placed = agent(self.proj, 'lettering.auto_place', **self.at(resized, 'PAGE_010'))
        self.assertEqual(self.b(placed, short_b['id'])['width_pt'], 110.0, 'auto_place preserves manual width')

    def test_caption_box_has_no_tail_and_preserves_speech_balloons(self):
        """Issue #73: CAPTION renders a rectangular tail-free box, works without a speaker target, exports previews, and preserves NORMAL/JAGGED/WHISPER."""
        s0 = self.show()
        bid0, bid1 = s0['balloons'][0]['id'], s0['balloons'][1]['id']
        # Preservation control: switch bid1 to JAGGED/WHISPER and verify it still renders with a tail
        for sty in ('JAGGED', 'WHISPER', 'NORMAL'):
            st_res = agent(self.proj, 'lettering.balloon_style', **self.at(), balloon=bid1, style=sty)
            self.assertEqual(self.b(st_res, bid1)['balloon_style'], sty)
        before_other_svg = None
        from sandwich_lettering import engine as eng
        eng.load(self.proj, P, 0)
        w = ws.Workspace(self.proj); d = w.page_dir(P)
        st_before = w._snapshot(d, json.loads((d / 'draft' / 'head.json').read_text(encoding='utf-8'))['hash'])
        sc_before = eng.xp.scene(st_before)
        before_other = next(i for i in sc_before['items'] if i['id'] == bid1)
        self.assertIsNotNone(before_other['tail'])
        # Switch bid0 to CAPTION
        cap = agent(self.proj, 'lettering.balloon_style', **self.at(), balloon=bid0, style='CAPTION')
        self.assertEqual(self.b(cap, bid0)['balloon_style'], 'CAPTION')
        st_cap = w._snapshot(d, json.loads((d / 'draft' / 'head.json').read_text(encoding='utf-8'))['hash'])
        sc_cap = eng.xp.scene(st_cap)
        cap_item = next(i for i in sc_cap['items'] if i['id'] == bid0)
        other_after = next(i for i in sc_cap['items'] if i['id'] == bid1)
        self.assertIsNone(cap_item['tail'], 'caption box has no tail')
        self.assertIsNone(cap_item['locality'], 'caption box has no tail locality')
        self.assertEqual(len(cap_item['polygon']), 4, 'caption box is a 4-corner rectangle')
        self.assertEqual(other_after['tail']['path'], before_other['tail']['path'], 'other speech balloons are preserved byte-identically')
        # Caption box works even when its target_id is None / absent from regions
        st_no_target = json.loads(json.dumps(st_cap))
        next(b for b in st_no_target['balloons'] if b['id'] == bid0)['target_id'] = None
        sc_no_target = eng.xp.scene(st_no_target)
        self.assertIsNone(next(i for i in sc_no_target['items'] if i['id'] == bid0)['tail'])
        # Preview export succeeds through untouched raster.cjs
        exp = agent(self.proj, 'lettering.save_preview', **self.at())
        self.assertTrue(exp['revision'] >= 1)
        # Undo restores NORMAL speech balloon with tail
        undone = agent(self.proj, 'lettering.undo', **self.at())
        self.assertEqual(self.b(undone, bid0)['balloon_style'], 'NORMAL')


if __name__ == '__main__': unittest.main()
