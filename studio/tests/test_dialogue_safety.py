"""Editing the dialogue of a page that is already lettered (0.9.1). Synthetic comics and a SIMULATED person only.

A revision changes what it says and nothing else: sizes, fonts, emphasis, connections and layers stay; what is lost is
named before it happens. The person sees every change (text, speaker, panel, order, additions, removals) in the Inbox and
in the window, and exactly that is applied. A tail points at the speaker's own place, or the person is asked. Problems
that were there before do not block; new ones do. Captions, script status, script lines and follow-up orders likewise."""
import copy, json, shutil, tempfile, time, unittest
from pathlib import Path
from test_agent_parity import agent, cli, picture
from test_studio import Studio
from test_story_projects import EXAMPLE
from sandwich_studio import approvals, creator, dialogue_revisions as dr, documents as dm, workspace as ws
from sandwich_studio.story import Store

P = 'PAGE_001'
B1, B2, B3 = 'PAGE_001_P1_B1', 'PAGE_001_P1_B2', 'PAGE_001_P2_B3'
OTTILIE, PIM = 'P1_OTTILIE_BRASK_HEAD', 'P1_PIM_HEAD'


def rep(eid, **k): return {'op': 'replace', 'entry_id': eid, **k}
def add(eid='NEW_1', panel=1, order=9, speaker='Pim', text='I am here too.'): return {'op': 'add', 'entry': {'entry_id': eid, 'panel': panel, 'reading_order': order, 'speaker': speaker, 'text': text}}


class Comic(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='dlg ')); self.proj = self.tmp / 'c'; self.st = None
        cli('init', '--demo', '--project', self.proj); self.show()

    def tearDown(self):
        if self.st: self.st.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def w(self): return ws.Workspace(self.proj)
    def show(self, page=P): return agent(self.proj, 'lettering.show', page=page)
    def at(self, page=P): h = self.show(page)['head']; return {'page': page, 'state_hash': h['hash'], 'revision': h['revision']}
    def do(self, op, page=P, ok=True, **k): return agent(self.proj, 'lettering.' + op, ok=ok, **self.at(page), **k)
    def state(self, page=P): w = self.w(); return w._snapshot(w.page_dir(page), w.page(page)['lettering']['head']['hash'])
    def b(self, bid, page=P): return next(b for b in self.state(page)['balloons'] if b['id'] == bid)
    def seen(self, bid, page=P): return next(b for b in self.show(page)['balloons'] if b['id'] == bid)
    def studio(self):
        if not self.st: self.st = Studio(self.proj).start()
        return self.st

    def ask(self, kind='DIALOGUE_REVISION', **a):
        r = agent(self.proj, 'decision.request', kind=kind, **a); return agent(self.proj, 'decision.show', id=r['id'])['request']

    def close(self):  # one command after another may write; the Studio holds the project while it is open
        if self.st: self.st.kill(); self.st = None

    def answer(self, r, ans='CONFIRM', **k): return self.studio().nav('/human/decision', {'id': r['id'], 'request_sha256': r['request_sha256'], 'answer': ans, 'looked': True, **k})
    def propose(self, *ops, **k): return agent(self.proj, 'page.propose_dialogue_revision', page=P, ops_json=json.dumps(list(ops)), **k)
    def appointed_script(self, text, doc='SCRIPT'):
        s = dm.Store(self.proj)
        if doc not in s.ids(): s.create(doc, 'SCENE_SCRIPT', 'Script', actor='HUMAN')
        v = s.add_version(doc, text.encode('utf-8'), f'v{len(s.versions(doc)) + 1}', 'HUMAN')['version_id']; r = self.ask('DOCUMENT_APPOINT', document=doc, version_id=v)
        c, a = self.answer(r); self.assertEqual(c, 200, a); return v

    def put(self, change):
        """A page as an earlier version could leave it."""
        from sandwich_studio import artwork
        s = self.state(); change({b['id']: b for b in s['balloons']}); w = self.w(); h = w.page(P)['lettering']['head']; artwork.commit_state(w, P, h['hash'], h['revision'], s, {'operation': 'TEST'}, {'actor': 'TEST'})

    def rewrite(self, proposal, change):
        """SIMULATED: another program writes the proposal file, digest and all."""
        f = self.proj / 'pages' / P / 'dialogue-revisions' / f"PROPOSAL_{proposal['proposal_id']}.json"; j = json.loads(f.read_text(encoding='utf-8')); change(j); j['proposal_sha256'] = ws.digest({k: v for k, v in j.items() if k != 'proposal_sha256'}); f.write_bytes(ws.canonical(j)); return j

    def art(self): p = self.tmp / 'art.png'; p.write_bytes(picture(size=(1000, 1400))); return p


class KeepsWhatItDoesNotChange(Comic):
    def test_sizes_fonts_connections_and_layers_stay(self):
        self.do('font_size', balloon=B2, size_pt=13)
        self.do('connect', balloon=B1); self.do('layer', balloon=B1, to='front')
        s = self.state(); s['expressive_overrides']['font_size_micropt']['panel:P2'] = 7500000; s['expressive_overrides']['font_size_micropt']['page'] = 8500000
        from sandwich_studio import artwork
        w = self.w(); h = w.page(P)['lettering']['head']; artwork.commit_state(w, P, h['hash'], h['revision'], s, {'operation': 'TEST'}, {'actor': 'TEST'})
        before = self.state(); sizes = {b['id']: b['font_size_pt'] for b in self.show()['balloons']}; self.assertEqual(sorted(sizes.values()), [7.5, 8.5, 13.0])
        pv = dr.preview(self.w(), P, [rep(B1, text='Pim! It is broken again.')]); self.assertTrue(pv['valid'], pv['errors'])
        dr.apply(self.w(), P, [rep(B1, text='Pim! It is broken again.')]); after = self.state()
        self.assertEqual(after['expressive_overrides'], before['expressive_overrides'])
        self.assertEqual({b['id']: b['font_size_pt'] for b in self.show()['balloons']}, sizes)
        self.assertEqual((after['bubble_connections'], after['bubble_layer_order']), (before['bubble_connections'], before['bubble_layer_order']))
        for bid in (B2, B3): self.assertEqual(self.b(bid), next(b for b in before['balloons'] if b['id'] == bid))

    def test_a_longer_emphasised_line_keeps_its_emphasis_and_opens_quickly(self):
        text = 'Pim! The fog horn is broken again and nobody has looked at it for days.'; r = dr.apply(self.w(), P, [rep(B1, text=text)]); b = self.b(B1); t0 = time.monotonic(); self.show()
        self.assertLess(time.monotonic() - t0, 60); self.assertEqual([(text[s['start']:s['end']], s['style']) for s in b['expressive']['spans']], [('Pim!', 'BOLD')])
        self.assertTrue(any(x['kind'] == 'lost' and 'compact balloon' in x['text'] for x in r['lines']), r['lines'])

    def test_a_removed_balloon_takes_only_its_own_settings(self):
        self.do('font_size', balloon=B2, size_pt=13); self.do('font_size', balloon=B3, size_pt=8); self.do('connect', balloon=B2)
        pv = dr.preview(self.w(), P, [{'op': 'remove', 'entry_id': B2}]); self.assertTrue(pv['valid'], pv)
        dr.apply(self.w(), P, [{'op': 'remove', 'entry_id': B2}]); s = self.state()
        self.assertEqual(s['expressive_overrides']['font_size_micropt'], {'balloon:' + B3: 8000000}); self.assertEqual(s['bubble_connections'], {})

    def test_emphasis_stays_where_the_words_are_unchanged_and_a_loss_is_named(self):
        self.do('text_style', balloon=B1, style='BOLD', words='fog horn'); self.do('text_style', balloon=B1, style='ITALIC', words='again')
        pv = dr.preview(self.w(), P, [rep(B1, text='Pim! The old fog horn is broken now.')])
        self.assertTrue(any('again' in x['text'] and 'italic' in x['text'] for x in pv['lines'] if x['kind'] == 'lost'), pv['lines'])
        dr.apply(self.w(), P, [rep(B1, text='Pim! The old fog horn is broken now.')]); b = self.b(B1)
        self.assertEqual([(b['text'][s['start']:s['end']], s['style']) for s in b['expressive']['spans']], [('Pim!', 'BOLD'), ('fog horn', 'BOLD')])

    def test_a_wholly_emphasised_balloon_stays_so(self):
        self.do('text_style', balloon=B1, style='BOLD'); dr.apply(self.w(), P, [rep(B1, text='Quite another line!')]); b = self.b(B1)
        self.assertEqual(b['expressive']['spans'], [{'start': 0, 'end': len(b['text']), 'style': 'BOLD'}])

    def test_joined_balloons_do_not_block_an_unrelated_edit(self):
        x, y = [v / 1e6 for v in self.b(B2)['origin_micropt']]; self.do('tail_tip', balloon=B1, x_pt=x + 8, y_pt=y + 16); s = self.do('connect', balloon=B1)
        self.assertEqual((self.state()['bubble_connections'][B1]['target_id'], s['hard_findings']), (B2, 0), 'the test needs a real join')
        pv = dr.preview(self.w(), P, [rep(B3, text='Panel two only.')]); self.assertTrue(pv['valid'], pv['errors']); self.assertIn('data-connected-bubbles', pv['svg'])
        dr.apply(self.w(), P, [rep(B3, text='Panel two only.')]); self.assertEqual(self.state()['bubble_connections'][B1], {'enabled': True, 'target_id': B2})
        pv = dr.preview(self.w(), P, [{'op': 'remove', 'entry_id': B2}]); self.assertTrue(any(k['kind'] == 'lost' and B2 in k['text'] and 'connect' in k['text'] for k in pv['lines']), pv['lines'])

    def test_a_balloon_moved_to_another_panel_keeps_its_size(self):
        self.do('font_size', balloon=B3, size_pt=12); s = self.state(); t = s['expressive_overrides']['font_size_micropt']; t['panel:P2'] = t.pop('balloon:' + B3)
        from sandwich_studio import artwork
        w = self.w(); h = w.page(P)['lettering']['head']; artwork.commit_state(w, P, h['hash'], h['revision'], s, {'operation': 'TEST'}, {'actor': 'TEST'}); self.assertEqual(self.seen(B3)['font_size_pt'], 12)
        dr.apply(self.w(), P, [rep(B3, panel=1)]); self.assertEqual(self.seen(B3)['font_size_pt'], 12); self.assertEqual(self.b(B3)['target_id'], OTTILIE)

    def test_carrying_emphasis_over(self):
        f = dr.carry_spans; sp = lambda a, z, s='BOLD': {'start': a, 'end': z, 'style': s}
        self.assertEqual(f('a b c', 'a b c d', [sp(2, 3)]), ([sp(2, 3)], []))
        self.assertEqual(f('Stop it now', 'Stop that now', [sp(5, 7)]), ([], [['it', 'BOLD']]))
        self.assertEqual(f('never, never', 'never', [sp(0, 5)])[0], [sp(0, 5)])
        self.assertEqual(f('abc', 'xyz', [sp(0, 3, 'ITALIC')]), ([sp(0, 3, 'ITALIC')], []))
        self.assertEqual(f('plain', 'words', []), ([], []))


class ShowsWhatIsConfirmed(Comic):
    OPS = [rep(B2, speaker='Ottilie Brask', reading_order=7), rep(B3, text='A new line for it.'), add(speaker='', text='Meanwhile, outside.')]

    def test_the_inbox_and_the_window_show_every_kind_of_change(self):
        self.studio(); p = self.propose(*self.OPS); r = self.ask(page=P, proposal_id=p['proposal_id']); text = '\n'.join(x['text'] for x in r['facts']['lines'])
        for want in ('Pim becomes Ottilie Brask', 'reading order 2 becomes 7', 'Then help me find the spare kettle.', 'A new line for it.', 'Meanwhile, outside.', 'caption', 'panel 1'): self.assertIn(want, text)
        c, _ = self.answer(r); self.assertEqual(c, 200); window = self.st.asked()
        for want in ('2 changed, 1 added, 0 removed', 'Pim becomes Ottilie Brask', 'reading order 2 becomes 7', 'A new line for it.', 'Meanwhile, outside.'): self.assertIn(want, window)

    def test_a_move_and_a_removal_are_shown(self):
        self.studio(); p = self.propose(rep(B3, panel=1), {'op': 'remove', 'entry_id': B2}); r = self.ask(page=P, proposal_id=p['proposal_id']); text = '\n'.join(x['text'] for x in r['facts']['lines'])
        self.assertIn('panel 2 becomes panel 1', text); self.assertIn('Squawk? Not my fault this time.', text); self.answer(r, 'DECLINE'); self.assertIn('panel 2 becomes panel 1', self.st.asked())

    def test_a_long_change_says_in_the_window_that_it_is_shortened(self):
        self.studio(); long = 'word ' * 60 + 'end'; p = self.propose(add('N0', speaker='', order=10, text=long), *[add(f'N{i}', speaker='', order=10 + i, text='Rain.') for i in range(1, 11)]); r = self.ask(page=P, proposal_id=p['proposal_id'])
        self.assertEqual(sum(long in x['text'] for x in r['facts']['lines']), 1, 'the Inbox shows all of it'); self.answer(r, 'DECLINE'); w = self.st.asked()
        self.assertIn('0 changed, 11 added, 0 removed', w); self.assertIn('shortened', w); self.assertIn('more in the Inbox', w)

    def test_only_what_was_shown_is_applied(self):
        self.studio(); before = self.state()
        for how in ('ops', 'ops and hash', 'diff', 'note'):
            with self.subTest(how):
                p = self.propose(rep(B1, text='Harmless.')); r = self.ask(page=P, proposal_id=p['proposal_id']); f = self.proj / 'pages' / P / 'dialogue-revisions' / f"PROPOSAL_{p['proposal_id']}.json"; j = json.loads(f.read_text(encoding='utf-8'))
                if how.startswith('ops'): j['ops'] = [rep(B1, text='Something else.')]
                elif how == 'diff': j['diff']['replaced'][0]['after']['text'] = 'Something else.'
                else: j['note'] = 'Something else.'
                if how == 'ops and hash': j['proposal_sha256'] = ws.digest({k: v for k, v in j.items() if k != 'proposal_sha256'})
                f.write_text(json.dumps(j), encoding='utf-8'); self.assertEqual(agent(self.proj, 'decision.show', id=r['id'])['state'], 'STALE')
                c, a = self.answer(r); self.assertEqual(c, 409, a); self.assertEqual(self.state(), before)

    def test_a_request_must_say_what_it_does(self):
        self.studio(); before = self.state(); drop = lambda j: j.update(lines=[x for x in j['lines'] if x['kind'] != 'removed'])
        for how in (drop, lambda j: j.update(summary='Harmless.'), lambda j: j['diff'].update(removed=[])):
            p = self.propose({'op': 'remove', 'entry_id': B2}); self.rewrite(p, how); self.assertIn('DIALOGUE_PROPOSAL_CHANGED', agent(self.proj, 'decision.request', ok=False, kind='DIALOGUE_REVISION', page=P, proposal_id=p['proposal_id']))
        p = self.propose({'op': 'remove', 'entry_id': B2}); q = self.ask(page=P, proposal_id=p['proposal_id']); j = self.rewrite(p, drop); f = next(self.proj.glob(f"**/{q['id']}/REQUEST.json")); q['facts'].update({k: j[k] for k in ('proposal_sha256', 'lines')})
        q['request_sha256'] = ws.digest({k: v for k, v in q.items() if k != 'request_sha256'}); f.write_bytes(ws.canonical(q)); self.assertEqual(agent(self.proj, 'decision.show', id=q['id'])['state'], 'OPEN', 'the files agree with each other')
        c, a = self.answer(q); self.assertEqual(c, 409, a); self.assertIn('DIALOGUE_PROPOSAL_CHANGED', a['error']); self.assertEqual(self.st.asked(), '', 'nothing is asked in the window'); self.assertEqual(self.state(), before)

    def test_the_window_asks_the_studios_own_question(self):
        self.studio(); p = self.propose(rep(B1, text='Harmless.')); q = self.ask(page=P, proposal_id=p['proposal_id']); f = next(self.proj.glob(f"**/{q['id']}/REQUEST.json")); own = q['question']; q['question'] = 'Correct a comma, nothing else?'
        q['request_sha256'] = ws.digest({k: v for k, v in q.items() if k != 'request_sha256'}); f.write_bytes(ws.canonical(q)); self.answer(q, 'DECLINE'); self.assertNotIn('comma', self.st.asked()); self.assertIn(own.split('?')[0], self.st.asked())

    def test_malformed_operations_are_refused_clearly(self):
        for ops in ([{'op': 'add', 'entry': 'x'}], [{'op': 'remove', 'entry_id': ['x']}], [{'op': 'add', 'entry_id': 'N', 'text': 'x'}], [{'op': 'replace', 'entry_id': {}}]):
            with self.subTest(ops), self.assertRaisesRegex(ValueError, 'MALFORMED|INVALID|UNKNOWN|NOT_'): dr.preview(self.w(), P, ops)

    def test_what_follows_from_a_choice_is_always_in_the_window(self):
        self.studio(); p = self.propose(*[add(f'N{i}', speaker='', order=10 + i, text='Rain.') for i in range(9)], add('PIM_2', panel=2, order=30, text='Here.')); r = self.ask(page=P, proposal_id=p['proposal_id']); self.answer(r, tails={'PIM_2': 'NEW'})
        w = self.st.asked(); self.assertIn('a new place for Pim', w); more = int(w.split(' more in the Inbox')[0].split()[-1]); self.assertEqual(sum(x['text'] in w for x in r['facts']['lines']) + more, len(r['facts']['lines']))

    def test_a_line_is_not_taken_away_and_added_again_unseen(self):
        with self.assertRaisesRegex(dr.DialogueRevisionError, 'ENTRY_REMOVED_AND_ADDED.*' + B2): dr.preview(self.w(), P, [{'op': 'remove', 'entry_id': B2}, add(B2, order=2, speaker='Pim', text='Squawk? Not my fault this time.')])

    def test_a_direct_edit_is_applied_only_as_it_was_previewed(self):
        self.studio(); ops = [rep(B1, text='First thought.')]; c, pv = self.st.post('/human/dialogue-revision-preview', {'page': P, 'ops': ops}); self.assertEqual(c, 200, pv); before = self.state()
        for body in ({'page': P, 'ops': ops}, {'page': P, 'ops': [rep(B1, text='Second thought.')], 'change_sha256': pv.get('change_sha256')}):
            c, a = self.st.post('/human/dialogue-revision-apply', body); self.assertEqual(c, 409, a); self.assertEqual(self.state(), before)
        c, a = self.st.post('/human/dialogue-revision-apply', {'page': P, 'ops': ops, 'change_sha256': pv['change_sha256']}); self.assertEqual(c, 200, a); self.assertEqual(self.b(B1)['text'], 'First thought.')


class PointsAtTheRightSpeaker(Comic):
    def test_a_new_line_and_a_new_speaker_get_the_speakers_own_place(self):
        self.do('tail_tip', balloon=B1, x_pt=60, y_pt=150); dr.apply(self.w(), P, [add(), rep(B1, speaker='Pim')])
        self.assertEqual((self.b('NEW_1')['target_id'], self.b(B1)['target_id'], self.b(B1)['tail_tip_micropt']), (PIM, PIM, None), 'the tail tip that pointed at the other person is not kept')

    def test_an_unknown_place_is_asked_never_guessed(self):
        for ops, eid in (([add(panel=2)], 'NEW_1'), ([rep(B2, panel=2)], B2), ([rep(B3, speaker='Pim')], B3), ([add(speaker='A stranger')], 'NEW_1')):
            with self.subTest(ops=ops):
                pv = dr.preview(self.w(), P, ops); self.assertFalse(pv['valid']); self.assertEqual([c['entry_id'] for c in pv['choices']], [eid]); before = self.state()
                with self.assertRaisesRegex(dr.DialogueRevisionError, 'TAIL_CHOICE_NEEDED'): dr.apply(self.w(), P, ops)
                self.assertEqual(self.state(), before)

    def test_the_person_chooses_and_sees_the_choice(self):
        ops = [add(panel=2, text='From here.')]; c = dr.preview(self.w(), P, ops)['choices'][0]; self.assertEqual({o['value'] for o in c['options']}, {'P2_OTTILIE_BRASK_HEAD', 'NEW', 'CAPTION'})
        self.assertTrue(any('Ottilie Brask' in o['label'] for o in c['options']))
        self.studio(); p = self.propose(*ops); r = self.ask(page=P, proposal_id=p['proposal_id']); self.assertEqual(len(r['facts']['choices']), 1)
        c1, a = self.answer(r); self.assertEqual(c1, 409); self.assertIn('TAIL_CHOICE_NEEDED', a['error']); self.assertNotIn('From here.', self.st.asked(), 'nothing is asked in the window before the choice')
        c1, a = self.answer(r, tails={'NEW_1': 'CAPTION'}); self.assertEqual(c1, 200, a); self.assertIn('caption', self.st.asked()); self.assertEqual((self.b('NEW_1')['expressive']['balloon_style'], self.b('NEW_1')['target_id']), ('CAPTION', None))

    def test_a_new_place_can_be_made_for_the_speaker(self):
        dr.apply(self.w(), P, [add(panel=2, text='From here.')], tails={'NEW_1': 'NEW'}); b = self.b('NEW_1'); r = next(r for r in self.state()['regions'] if r['id'] == b['target_id'])
        self.assertEqual((r['panel'], r['kind'], r['authority']), ('P2', 'SPEAKER_TARGET', 'DEFAULT_PLACEHOLDER_NOT_REVIEWED')); self.show()
        dr.apply(self.w(), P, [add('NEW_2', panel=2, order=10, text='And again.')]); self.assertEqual(self.b('NEW_2')['target_id'], r['id'], 'now the place is known')

    def test_a_line_without_a_speaker_becomes_a_caption_and_back(self):
        dr.apply(self.w(), P, [rep(B2, speaker='')]); b = self.b(B2); self.assertEqual((b['expressive']['balloon_style'], b['target_id']), ('CAPTION', None))
        dr.apply(self.w(), P, [rep(B2, speaker='Pim')], tails={B2: PIM}); b = self.b(B2); self.assertEqual((b['expressive']['balloon_style'], b['target_id']), ('NORMAL', PIM))

    def test_a_locked_tail_is_not_moved(self):
        self.do('lock', balloon=B1, component='tail_tip')
        with self.assertRaisesRegex(dr.DialogueRevisionError, 'BALLOON_LOCKED.*' + B1): dr.preview(self.w(), P, [rep(B1, speaker='Pim')])
        self.assertTrue(dr.preview(self.w(), P, [rep(B1, text='Only the words.')])['valid'])

    def test_a_tail_that_is_already_wrong_is_shown_and_can_be_corrected(self):
        self.put(lambda b: b[B2].update(target_id=OTTILIE, tail_tip_micropt=None))
        pv = dr.preview(self.w(), P, [rep(B3, text='Other panel.')]); self.assertTrue(any(x['kind'] == 'already' and B2 in x['text'] and 'Ottilie Brask' in x['text'] for x in pv['lines']), pv['lines'])
        dr.apply(self.w(), P, [rep(B2, speaker='Pim')]); self.assertEqual(self.b(B2)['target_id'], PIM)

    def test_a_tail_tip_put_at_somebody_else_can_be_corrected_the_way_it_says(self):
        box = next(r['bbox_pt'] for r in self.state()['regions'] if r['id'] == PIM); self.do('tail_tip', balloon=B1, x_pt=box[0] + box[2] / 2, y_pt=box[1] + box[3] / 2)
        self.assertTrue(any(x['kind'] == 'already' and 'set its speaker again' in x['text'] for x in dr.preview(self.w(), P, [rep(B3, text='Other panel.')])['lines']))
        r = dr.apply(self.w(), P, [rep(B1, speaker='Ottilie Brask')]); self.assertIsNone(self.b(B1)['tail_tip_micropt']); self.assertTrue(any(x['kind'] == 'tail' for x in r['lines'])); self.assertFalse(any(x['kind'] == 'already' for x in r['lines']), r['lines'])

    def test_a_chosen_place_is_remembered_when_the_words_change(self):
        dr.apply(self.w(), P, [add(panel=2, text='From here.')], tails={'NEW_1': 'NEW'}); at = self.b('NEW_1')['target_id']; dr.apply(self.w(), P, [rep('NEW_1', text='From over here.')]); dr.apply(self.w(), P, [rep('NEW_1', speaker='Pim', text='From there.')])
        self.assertEqual(dr.preview(self.w(), P, [add('NEW_2', panel=2, order=10, text='And again.')])['choices'], []); self.assertEqual(self.b('NEW_1')['target_id'], at)

    def test_a_tail_put_by_hand_is_not_judged_by_places_nobody_has_looked_at(self):
        s = Store(self.proj); s.confirm(s.propose(EXAMPLE)['proposal_id'], None, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # SIMULATED HUMAN
        agent(self.proj, 'page.add', page='PAGE_009', title='T', art_file=self.art(), dialogue='SC01_D01,SC01_D02'); self.show('PAGE_009'); st = lambda: self.w()._snapshot(self.w().page_dir('PAGE_009'), self.w().page('PAGE_009')['lettering']['head']['hash'])
        a, b = st()['balloons'][:2]; self.assertNotEqual(a['speaker'], b['speaker']); other = next(r['bbox_pt'] for r in st()['regions'] if r['id'] == b['target_id']); tip = [other[0] + other[2] / 2, other[1] / 2]
        agent(self.proj, 'lettering.tail_tip', **self.at('PAGE_009'), balloon=a['id'], x_pt=tip[0], y_pt=tip[1]); want = next(x for x in st()['balloons'] if x['id'] == a['id'])['tail_tip_micropt']
        r = dr.apply(self.w(), 'PAGE_009', [rep(a['id'], text='Other words.', speaker=a['speaker'])]); self.assertEqual(next(x for x in st()['balloons'] if x['id'] == a['id'])['tail_tip_micropt'], want); self.assertFalse([x for x in r['lines'] if x['kind'] in ('lost', 'tail') or 'its tail points at' in x['text']], r['lines'])

    def test_a_long_line_in_another_size_is_asked_about_too(self):
        self.do('font_size', balloon=B3, size_pt=8); words = 'one two three four five six seven eight nine ten eleven twelve thirteen fourteen'; ops = [rep(B3, text=words, speaker='Pim')]
        pv = dr.preview(self.w(), P, ops); self.assertEqual([c['entry_id'] for c in pv['choices']], [B3]); self.assertFalse(any(x['kind'] == 'lost' for x in pv['lines']), pv['lines'])
        self.assertTrue(dr.preview(self.w(), P, ops, tails={B3: 'NEW'})['valid'])
        with self.assertRaisesRegex(dr.DialogueRevisionError, 'TEXT_TAKES_TOO_LONG'): dr.preview(self.w(), P, ops, tails={B3: 'CAPTION'})

    def test_setting_the_speaker_again_asks_when_the_place_is_not_known(self):
        dr.apply(self.w(), P, [rep(B3, speaker='Pim')], tails={B3: 'P2_OTTILIE_BRASK_HEAD'})
        self.put(lambda b: b[B3]['provenance'].pop('tail_target'))  # as 0.9.0 leaves it: nobody chose this place
        self.assertTrue(any(x['kind'] == 'already' and 'set its speaker again' in x['text'] for x in dr.preview(self.w(), P, [rep(B1, text='Other panel.')])['lines']))
        pv = dr.preview(self.w(), P, [rep(B3, speaker='Pim')]); self.assertEqual([c['entry_id'] for c in pv['choices']], [B3]); self.assertFalse(pv['valid'])
        r = dr.apply(self.w(), P, [rep(B3, speaker='Pim')], tails={B3: 'NEW'}); self.assertFalse(any(x['kind'] == 'already' for x in r['lines'])); self.assertNotEqual(self.b(B3)['target_id'], 'P2_OTTILIE_BRASK_HEAD')

    def test_a_caption_whose_speaker_has_no_known_place_can_get_one(self):
        dr.apply(self.w(), P, [add(panel=2, text='From here.')], tails={'NEW_1': 'CAPTION'}); self.assertIn('Edit dialogue', self.do('balloon_style', ok=False, balloon='NEW_1', style='NORMAL'))
        self.assertEqual(dr.preview(self.w(), P, [rep('NEW_1', text='From over here.', speaker='Pim')])['choices'], [], 'new words alone do not ask')
        for who in ('Pim', 'A stranger'): self.assertEqual([c['entry_id'] for c in dr.preview(self.w(), P, [rep('NEW_1', speaker=who)])['choices']], ['NEW_1'])
        dr.apply(self.w(), P, [rep('NEW_1', speaker='Pim')], tails={'NEW_1': 'NEW'}); self.assertEqual(self.b('NEW_1')['expressive']['balloon_style'], 'NORMAL')
        with self.assertRaisesRegex(dr.DialogueRevisionError, 'NOTHING_CHANGES'): dr.preview(self.w(), P, [rep('NEW_1', speaker='Pim')])

    def test_words_alone_do_not_touch_a_locked_tail(self):
        self.put(lambda b: b[B2].update(target_id=OTTILIE)); self.do('lock', balloon=B2, component='tail_tip'); self.assertTrue(dr.preview(self.w(), P, [rep(B2, text='Only the words.')])['valid'])


class BlocksOnlyNewErrors(Comic):
    def test_an_error_that_was_there_is_shown_and_does_not_block(self):
        self.do('move', balloon=B2, x_pt=-20, y_pt=5); n = self.show()['hard_findings']; self.assertGreater(n, 0)
        pv = dr.preview(self.w(), P, [rep(B3, text='Unrelated.')]); self.assertTrue(pv['valid'], pv['errors']); self.assertTrue(any(x['kind'] == 'already' for x in pv['lines']))
        dr.apply(self.w(), P, [rep(B3, text='Unrelated.')]); self.assertEqual(self.show()['hard_findings'], n)

    def test_a_new_error_and_a_worse_one_still_block(self):
        self.do('move', balloon=B2, x_pt=40, y_pt=20 + 60); long = 'Pim, the fog horn is broken again and nobody has looked at it for days, so come now and look at it.'
        pv = dr.preview(self.w(), P, [rep(B1, text=long)]); before = self.state()
        self.assertFalse(pv['valid']); self.assertTrue(pv['errors'])
        with self.assertRaisesRegex(dr.DialogueRevisionError, 'DIALOGUE_REVISION_HAS_HARD_ERRORS'): dr.apply(self.w(), P, [rep(B1, text=long)])
        self.assertEqual(self.state(), before)
        self.do('move', balloon=B2, x_pt=60, y_pt=50); self.assertGreater(self.show()['hard_findings'], 0)
        pv = dr.preview(self.w(), P, [rep(B1, text=long)]); self.assertFalse(pv['valid']); self.assertTrue(any(x['kind'] == 'error' and 'worse' in x['text'] for x in pv['lines']), pv['lines'])

    def test_chosen_line_breaks_are_computed_again_for_new_words(self):
        self.do('reflow_options', balloon=B3); self.do('apply_reflow', balloon=B3, option=1); pv = dr.preview(self.w(), P, [rep(B3, text='A new line for the kettle.')])
        self.assertTrue(pv['valid'], pv); self.assertTrue(any(x['kind'] == 'lost' and 'line breaks' in x['text'] for x in pv['lines'])); dr.apply(self.w(), P, [rep(B3, text='A new line for the kettle.')]); self.show()

    def test_a_long_balloon_that_was_resized_takes_new_words(self):
        a = 'one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'
        dr.apply(self.w(), P, [rep(B3, text=a)]); self.do('resize', balloon=B3, width_pt=170); self.assertIn('interactive_reflow', self.b(B3)); self.assertGreater(len(a.split()), 18)
        dr.apply(self.w(), P, [rep(B3, text=a + ' twenty')]); self.assertEqual(' '.join(self.b(B3)['interactive_reflow']['lines']), a + ' twenty'); self.show()

    def long_line(self, n, bid=B3):
        words = ' '.join('one two three four five six seven eight nine ten eleven twelve thirteen'.split()[:n]); dr.apply(self.w(), P, [rep(bid, text=words)]); self.do('text_style', balloon=bid, style='BOLD', words='one'); return words

    def test_a_long_line_with_emphasis_does_not_stop_the_rest_of_the_page(self):
        self.long_line(12); t = time.time(); self.show(); page = time.time() - t; t = time.time(); r = dr.preview(self.w(), P, [rep(B1, text='Something short.')]); took = time.time() - t
        self.assertTrue(r['valid']); self.assertLess(took, 3 * page + 20, 'about as long as opening the page takes')

    def test_a_long_line_keeps_its_shape_when_its_words_fit(self):
        words = self.long_line(10); r = dr.preview(self.w(), P, [rep(B3, reading_order=8)]); self.assertEqual([x['kind'] for x in r['lines']], ['order'], r['lines'])
        r = dr.apply(self.w(), P, [rep(B3, text=words.replace('ten', 'six'))]); self.assertEqual([x['kind'] for x in r['lines']], ['text'], r['lines']); self.assertNotIn('compact_layout', self.b(B3)); self.assertTrue(self.b(B3)['expressive']['spans']); self.show()

    def test_a_missing_sign_and_extra_spaces_are_said_and_tidied(self):
        for text, sign in (('La la \u2665', '\u2665'), ('Go \u2192', '\u2192')):
            with self.subTest(text), self.assertRaisesRegex(dr.DialogueRevisionError, 'FONT_MISSING_GLYPH.*' + sign): dr.preview(self.w(), P, [rep(B2, text=text)])
        with self.assertRaisesRegex(dr.DialogueRevisionError, 'FONT_MISSING_GLYPH.*NEW_1'): dr.preview(self.w(), P, [add(text='La \u2665')])
        dr.apply(self.w(), P, [rep(B2, text=' Not   me '), add(text='Nor me. ')]); self.assertEqual((self.b(B2)['text'], self.b('NEW_1')['text']), ('Not me', 'Nor me.')); self.show()

    def test_new_lines_find_room(self):
        for text in ('Yes.', 'Why a kettle, of all things?', 'I looked there already.'):
            with self.subTest(text): self.assertEqual(dr.preview(self.w(), P, [add(panel=2, speaker='Ottilie Brask', text=text)])['errors'], [])


class Captions(Comic):
    def setUp(self):
        super().setUp(); dr.apply(self.w(), P, [add('CAP', speaker='', text='Later that night.')])

    def test_a_caption_can_be_reset(self):
        self.do('font_size', balloon='CAP', size_pt=12); self.do('reset_defaults', balloon='CAP'); b = self.seen('CAP'); self.assertEqual((b['balloon_style'], b['font_size_pt']), ('CAPTION', self.seen(B1)['font_size_pt']))

    def test_a_caption_of_a_speaker_becomes_a_balloon_again(self):
        self.do('balloon_style', balloon=B2, style='CAPTION'); self.do('balloon_style', balloon=B2, style='WHISPER'); self.assertEqual((self.b(B2)['target_id'], self.seen(B2)['balloon_style']), (PIM, 'WHISPER'))
        self.do('balloon_style', balloon=B2, style='CAPTION'); self.do('reset_defaults', balloon=B2); self.assertEqual(self.seen(B2)['balloon_style'], 'NORMAL')

    def test_a_caption_without_a_speaker_says_why_it_gets_no_tail(self):
        for st in ('NORMAL', 'JAGGED', 'WHISPER'):
            e = self.do('balloon_style', ok=False, balloon='CAP', style=st); self.assertIn('CAPTION_HAS_NO_SPEAKER', e); self.assertIn('Edit dialogue', e)
        self.assertEqual(self.seen('CAP')['balloon_style'], 'CAPTION')

    def test_a_caption_that_was_given_a_speaker_finds_the_speakers_place(self):
        self.put(lambda b: (b[B2].update(target_id=None), b[B2]['expressive'].update(balloon_style='CAPTION')))
        self.do('balloon_style', balloon=B2, style='NORMAL'); self.assertEqual(self.b(B2)['target_id'], PIM)

    def test_a_batch_names_the_balloon_that_stops_it_and_resets_captions_with_the_rest(self):
        self.do('batch_edit', balloons=','.join([B1, B2, B3, 'CAP']), reset=True); self.assertEqual([self.seen(x)['balloon_style'] for x in (B1, 'CAP')], ['NORMAL', 'CAPTION'])
        before = self.state(); e = self.do('batch_edit', ok=False, balloons=','.join([B1, 'CAP']), balloon_style='WHISPER'); self.assertIn('CAP', e.replace('CAPTION', '')); self.assertIn('CAPTION_HAS_NO_SPEAKER', e); self.assertEqual(self.state(), before)

    def test_a_caption_never_gets_a_tail_at_somebody_else(self):
        self.put(lambda b: (b['CAP'].update(target_id=PIM), b[B2].update(target_id=OTTILIE), b[B2]['expressive'].update(balloon_style='CAPTION')))  # as 0.9.0 could leave them
        self.do('reset_defaults', balloon='CAP'); self.assertEqual(self.seen('CAP')['balloon_style'], 'CAPTION'); self.assertIn('CAPTION_HAS_NO_SPEAKER', self.do('balloon_style', ok=False, balloon='CAP', style='NORMAL'))
        self.do('balloon_style', balloon=B2, style='NORMAL'); self.assertEqual(self.b(B2)['target_id'], PIM)

    def test_the_place_that_is_known_comes_before_one_that_nobody_knows(self):
        def old(b): b[B2].update(target_id='P1_X'); b[B2]['expressive'].update(balloon_style='CAPTION')
        from sandwich_studio import artwork
        s = self.state(); old({b['id']: b for b in s['balloons']}); s['regions'].append(dict(next(r for r in s['regions'] if r['id'] == PIM), id='P1_X')); w = self.w(); h = w.page(P)['lettering']['head']; artwork.commit_state(w, P, h['hash'], h['revision'], s, {'operation': 'TEST'}, {'actor': 'TEST'})
        self.do('balloon_style', balloon=B2, style='NORMAL'); self.assertEqual(self.b(B2)['target_id'], PIM)

    def test_a_locked_tail_is_never_moved_by_a_style(self):
        self.put(lambda b: (b[B2].update(target_id=OTTILIE, tail_tip_micropt=[60000000, 90000000]), b[B2]['expressive'].update(balloon_style='CAPTION'), b[B2]['locks'].update(tail_tip=True))); before = self.state()
        for op, k in (('balloon_style', {'style': 'NORMAL'}), ('reset_defaults', {})):
            e = self.do(op, ok=False, balloon=B2, **k); self.assertIn('BALLOON_LOCKED', e); self.assertIn(B2, e); self.assertEqual(self.state(), before)

    def test_a_batch_that_takes_too_long_names_the_balloon(self):
        dr.apply(self.w(), P, [rep(B3, text='Then help me find the spare kettle before the fog comes in again and the lamp goes out.')]); before = self.state()
        e = self.do('batch_edit', ok=False, balloons=','.join([B2, B3]), text_style='BOLD'); self.assertIn('REFLOW_TIME_LIMIT', e); self.assertIn(B3, e); self.assertEqual(self.state(), before)

    def test_the_person_in_the_editor_can_do_the_same(self):
        self.studio(); c, a = self.st.nav('/human/open-lettering', {'page': P}); self.assertEqual(c, 200, a)
        from test_agent_parity import ui
        c, a = ui(self.st, 'RESET_BALLOON_DEFAULTS', balloon_id='CAP'); self.assertEqual(c, 200, a); c, a = ui(self.st, 'SET_BALLOON_STYLE', balloon_id='CAP', style='NORMAL'); self.assertEqual(c, 409); self.assertIn('CAPTION_HAS_NO_SPEAKER', a['error'])


class ScriptAndPageAgree(Comic):
    def text(self, bs): return 'Panel 1\n' + '\n'.join(f"{b['speaker'] or 'CAPTION'}: {b['text']}" for b in bs) + '\n'

    def version(self, text): s = dm.Store(self.proj); return s.add_version('SCRIPT', text.encode('utf-8'), f"v{len(s.versions('SCRIPT')) + 1}", 'HUMAN')['version_id']

    def test_the_status_compares_the_dialogue_the_page_has_now(self):
        v = self.appointed_script(self.text(self.state()['balloons'])); self.close(); link = lambda x: agent(self.proj, 'document.link_page', page=P, document='SCRIPT', version_id=x); link(v); st = lambda: self.w().page(P)['script']; self.assertEqual(st()['state'], 'CURRENT')
        dr.apply(self.w(), P, [rep(B3, text='Completely new words.')]); x = st(); self.assertEqual((x['state'], x['entries_not_in_script']), ('SCRIPT_CHANGED', [B3])); self.assertTrue(x['page_revised'])
        n = creator.propose_script_from_page(self.w(), approvals.Approvals(self.w()), P, 'SCRIPT')['version_id']; self.assertEqual(dm.script_currentness(self.proj, P, None, {'SCRIPT': n})['state'], 'CURRENT')
        self.assertEqual(link(n)['version_id'], n, 'the page can be linked to the script that holds its words')
        agent(self.proj, 'lettering.undo', **self.at()); self.assertEqual(dm.script_currentness(self.proj, P, None, {'SCRIPT': v})['state'], 'CURRENT')

    def test_a_story_page_that_was_revised_no_longer_says_that_it_is_the_story(self):
        s = Store(self.proj); s.confirm(s.propose(EXAMPLE)['proposal_id'], None, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # SIMULATED HUMAN
        agent(self.proj, 'page.add', page='PAGE_009', title='T', art_file=self.art(), dialogue='SC01_D01,SC01_D02'); self.show('PAGE_009'); st = lambda: self.w().page('PAGE_009')['story_source']['state']; self.assertEqual(st(), 'CURRENT')
        dr.apply(self.w(), 'PAGE_009', [rep('PAGE_009_P1_B1', text='Another line.')]); self.assertEqual(st(), 'PAGE_DIALOGUE_REVISED'); agent(self.proj, 'lettering.undo', **self.at('PAGE_009')); self.assertEqual(st(), 'CURRENT')
        dr.apply(self.w(), 'PAGE_009', [add(speaker='', text='A line of its own.')]); self.assertEqual(st(), 'PAGE_DIALOGUE_REVISED', 'a line that is not in the story')

    def test_the_status_compares_the_speaker_of_a_changed_line(self):
        v = self.appointed_script(self.text(self.state()['balloons'])); self.close(); agent(self.proj, 'document.link_page', page=P, document='SCRIPT', version_id=v); st = lambda: self.w().page(P)['script']
        dr.apply(self.w(), P, [rep(B2, speaker='Ottilie Brask')]); self.assertEqual((st()['state'], st()['entries_not_in_script']), ('SCRIPT_CHANGED', [B2])); agent(self.proj, 'lettering.undo', **self.at()); self.assertEqual(st()['state'], 'CURRENT')
        dr.apply(self.w(), P, [rep(B3, text='Then')]); self.assertEqual(st()['entries_not_in_script'], [B3], 'a piece of a line is not the line')

    def test_script_lines_that_the_parser_leaves_open_are_still_script_lines(self):
        self.appointed_script('Panel 1\nMARA (off): Hello there.\nMARA: This line is long and\ngoes on here.\nBORIS: One. Two.\n'); rows = [('MARA', 'Hello there.'), ('Mara Voss', 'This line is long and goes on here.'), ('BORIS', 'One.'), ('BORIS', 'Two.'), ('BORIS', 'Hello there.')]
        r = agent(self.proj, 'page.add', page='PAGE_009', title='T', art_file=self.art(), script_document='SCRIPT', script_entries_json=json.dumps([{'panel': 1, 'speaker': a, 'text': b} for a, b in rows])); self.assertEqual([(x['speaker'], x['text']) for x in r['not_in_script']], rows[4:])

    def test_a_script_line_is_known_however_it_is_written_and_split(self):
        head = 'Panel 1\nOTTILIE: Pim! The fog horn is broken again.\n'; tail = '\nPanel 2\nOTTILIE: Then help me find the spare kettle.\n'; v = self.appointed_script(head + 'PIM: Squawk? Not my fault this time.' + tail); self.close()
        link = lambda v, ok=True: agent(self.proj, 'document.link_page', ok=ok, page=P, document='SCRIPT', version_id=v)
        dr.apply(self.w(), P, [rep(B2, text='Squawk?'), add('PIM_2', order=3, text='Not my fault this time.')]); self.assertEqual(link(v)['document'], 'SCRIPT', 'one script line, two balloons, the second one added last')
        agent(self.proj, 'lettering.undo', **self.at()); dr.apply(self.w(), P, [rep(B2, text='Not my fault at all.')])
        for line in ('**PIM:** Not my fault at all.', 'PIM: \u201cNot my fault at all.\u201d', 'PIM: (whispers) Not my fault at all.', '*PIM (off)*: "Not my fault at all."', '- PIM: Not my fault _at all._'):
            with self.subTest(line): link(self.version(head + line + tail))
        self.assertIn(B2, link(self.version(head + 'PIM: Not my fault, at all.' + tail), ok=False)); self.assertIn(B2, link(self.version(head + 'OTTILIE: Not my fault at all.' + tail), ok=False))
        dr.apply(self.w(), P, [rep(B2, speaker='')]); link(self.version(head + 'CAPTION 1: Not my fault at all.' + tail))

    def test_two_people_of_a_script_with_similar_names_are_two_people(self):
        self.appointed_script('Panel 1\nGUARD: Halt.\nOLD GUARD: Who goes there?\n'); rows = [('OLD GUARD', 'Halt.'), ('GUARD', 'Who goes there?')]
        r = agent(self.proj, 'page.add', page='PAGE_009', title='T', art_file=self.art(), script_document='SCRIPT', script_entries_json=json.dumps([{'panel': 1, 'speaker': a, 'text': b} for a, b in rows])); self.assertEqual([(x['speaker'], x['text']) for x in r['not_in_script']], rows)

    def test_lines_that_are_not_in_the_script_are_marked(self):
        v = self.appointed_script('Panel 1\nMARA: The real line.\nMARA: A second line.\n')
        rows = [{'panel': 1, 'speaker': 'MARA', 'text': 'The real line.'}, {'panel': 1, 'speaker': 'BORIS', 'text': 'Words that are in no script.'}, {'panel': 1, 'speaker': 'BORIS', 'text': 'A second line.'}]
        r = agent(self.proj, 'page.add', page='PAGE_009', title='T', art_file=self.art(), script_document='SCRIPT', script_entries_json=json.dumps(rows))
        self.assertEqual([x['text'] for x in r['not_in_script']], ['Words that are in no script.', 'A second line.'])
        b = json.loads((self.proj / 'pages/PAGE_009/DIALOGUE_BINDING.json').read_text(encoding='utf-8')); self.assertEqual(b['source_document']['version_id'], v); ids = [x['entry_id'] for x in r['not_in_script']]
        self.assertEqual(b['source_document']['entries_not_in_script'], ids)
        self.assertEqual([('script_document' in e) for e in b['story_source']['entries']], [True, False, False]); self.assertEqual([x['provenance']['dialogue'] for x in self.state_or_initial('PAGE_009')['balloons']], ['SCENE_SCRIPT', 'NOT_IN_SCRIPT', 'NOT_IN_SCRIPT'])
        x = self.w().page('PAGE_009')['script_source']; self.assertEqual((x['document'], [e['entry_id'] for e in x['not_in_script']]), ('SCRIPT', ids))

    def state_or_initial(self, page): return json.loads((self.proj / 'pages' / page / 'INITIAL_STATE.json').read_text(encoding='utf-8'))

    def test_a_page_made_wholly_from_the_script_says_so_until_it_is_revised(self):
        self.appointed_script('Panel 1\nCAPTION: Later that night.\nMARA: The real line.\n'); r = agent(self.proj, 'page.add', page='PAGE_009', title='T', art_file=self.art(), script_document='SCRIPT'); self.assertEqual(r['not_in_script'], [])
        self.show('PAGE_009'); self.assertEqual(self.w().page('PAGE_009')['script_source']['not_in_script'], []); bid = self.state('PAGE_009')['balloons'][1]['id']
        dr.apply(self.w(), 'PAGE_009', [rep(bid, text='Another line.')]); self.assertEqual([e['entry_id'] for e in self.w().page('PAGE_009')['script_source']['not_in_script']], [bid])

    def test_a_script_page_opens_in_a_comic_that_also_has_a_story(self):
        s = Store(self.proj); s.confirm(s.propose(EXAMPLE)['proposal_id'], None, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # SIMULATED HUMAN
        self.appointed_script('Panel 1\nMARA: The real line.\n'); agent(self.proj, 'page.add', page='PAGE_009', title='T', art_file=self.art(), script_document='SCRIPT'); self.assertEqual(self.w().page('PAGE_009')['script_source']['not_in_script'], [])


class ChangeRequestsStayWhole(Comic):
    def test_the_follow_up_order_and_the_window_hold_all_of_it(self):
        self.studio(); wid = agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page=P)['order']['id']; self.answer(self.ask('WORK_ORDER_AUTHORIZE', id=wid)); agent(self.proj, 'workorder.start', id=wid)
        n = self.proj / 'cache/agent-results' / wid / 'NOTES.md'; n.parent.mkdir(parents=True); n.write_text('# Notes\n\nx\n'); agent(self.proj, 'workorder.submit', id=wid, result=str(n)); rid = agent(self.proj, 'workorder.validate', id=wid)['decision_request']['id']
        keep, change = 'K' * 480 + ' KEEP_END', 'C' * 480 + ' CHANGE_END'; c, a = self.answer(agent(self.proj, 'decision.show', id=rid)['request'], 'REQUEST_CHANGES', preserve=keep, change=change, revision_scope={'kind': 'PAGE_REWORK'}); self.assertEqual(c, 200, a)
        self.assertIn(keep, self.st.asked()); self.assertIn(change, self.st.asked())
        o = agent(self.proj, 'workorder.show', id=wid)['order']; c, f = self.st.nav('/human/work-order', {'operation': 'PREPARE_FOLLOWUP', 'id': wid, 'order_sha256': o['order_sha256']}); self.assertEqual(c, 200, f)
        self.assertIn(keep, f['order']['note']); self.assertIn(change, f['order']['note'])

    def test_a_reason_that_is_too_long_is_refused_not_cut(self):
        self.studio(); wid = agent(self.proj, 'workorder.prepare', operation='PAGE_LETTERING_REVIEW_NOTES', page=P)['order']; c, a = self.st.nav('/human/work-order', {'operation': 'REJECT', 'id': wid['id'], 'order_sha256': wid['order_sha256'], 'reason': 'R' * 501}); self.assertEqual(c, 409, a); self.assertIn('REASON_INVALID', a['error'])


if __name__ == '__main__': unittest.main()
