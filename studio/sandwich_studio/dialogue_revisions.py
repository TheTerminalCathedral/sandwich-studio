"""Page-scoped dialogue revisions (DIALOGUE_REVISION/v1, issue #78).

Allows HUMAN (directly in Pages) or an agent (proposing for HUMAN Inbox confirmation) to add, replace, or remove
dialogue entries on an existing comic page as a new draft revision:
- Never rewrites the appointed Story/script or DIALOGUE_BINDING.json, INITIAL_STATE.json or an earlier draft revision.
- Changes what it says and nothing else. A balloon whose entry does not change is kept as it is; sizes, fonts, connections
  and layers stay; in the edited balloon emphasis stays where the words do. What cannot be kept is named (`lines`).
- Says everything it does in plain sentences (`lines`), the same for the preview, the Inbox and the window, and is applied
  only when it still comes to exactly that (`change_sha256`).
- A tail points at the speaker's own place when that is certain (sandwich_lettering/speakers.py). Otherwise the HUMAN is
  asked (`choices`, answered with `tails`); nothing is applied before that.
- Runs lettering validation before preview or commit. A technical error that was on the page before and is not made worse is
  shown and does not block; a new or worse one does.
- Never approves, selects, or finalizes a page."""
import copy, difflib, hashlib, json, os, re, secrets, subprocess, sys, tempfile, time
from pathlib import Path
from sandwich_lettering import dialogue_extensions as de, draft_store, safe_files, speakers
from . import artwork, workspace as ws

SCHEMA = de.REVISION
PROPOSAL_SCHEMA = 'SANDWICH_DIALOGUE_REVISION_PROPOSAL/v1'
NODE = None  # the Node.js executable the Studio was started with, if it was given one
NEW, CAPTION = 'NEW', 'CAPTION'  # answers to a tail choice besides a place on the page
WORDS = {'TEXT_OVERFLOW': 'the words do not fit inside the balloon', 'PANEL_BOUNDARY_VIOLATION': 'a balloon reaches outside its panel', 'TAIL_PANEL_BOUNDARY_VIOLATION': 'a tail leaves its panel',
         'TAIL_TIP_INSIDE_OWN_BODY': 'a tail points back into its own balloon', 'AMBIGUOUS_SPEAKER_OWNERSHIP': 'a tail points closer to somebody else than to the person who speaks', 'BALLOON_COLLISION': 'two balloons overlap',
         'TAIL_BALLOON_COLLISION': 'a tail runs through another balloon', 'PROTECTED_CONTENT_COLLISION': 'a balloon covers something marked as important in the artwork', 'TAIL_PROTECTED_CONTENT_COLLISION': 'a tail runs over something marked as important in the artwork',
         'CONNECTED_TEXT_OVERLAP': 'the text of connected balloons runs into each other', 'UNSUPPORTED_STATE_FEATURE': 'the page uses something this version cannot draw'}


class DialogueRevisionError(ValueError):
    pass


def need(ok, code):
    if not ok: raise DialogueRevisionError(code)


def _diff(before, after):
    bm = {e['entry_id']: e for e in before}
    am = {e['entry_id']: e for e in after}
    added = [e for e in after if e['entry_id'] not in bm]
    removed = [e for e in before if e['entry_id'] not in am]
    replaced = [{'entry_id': e['entry_id'], 'before': bm[e['entry_id']], 'after': e}
                for e in after if e['entry_id'] in bm and bm[e['entry_id']] != e]
    unchanged = sum(1 for e in after if e['entry_id'] in bm and bm[e['entry_id']] == e)
    return {'added': added, 'replaced': replaced, 'removed': removed, 'unchanged_count': unchanged}


def carry_spans(old, new, spans):
    """The emphasis of `old` on the words that are still in `new`. Returns (spans, [[words, style] that lost it]).
    A line that was emphasised as a whole in one style stays so."""
    spans = [s for s in spans if s['start'] < s['end']]
    if not spans: return [], []
    if old == new: return [dict(s) for s in spans], []
    covered = [i for s in spans for i in range(s['start'], s['end'])]
    if len({s['style'] for s in spans}) == 1 and set(range(len(old))) - {i for i, c in enumerate(old) if c.isspace()} <= set(covered):
        return [{'start': 0, 'end': len(new), 'style': spans[0]['style']}], []
    def tokens(t): return [(m.start(), m.end(), m.group()) for m in re.finditer(r'\w+|\s+|[^\w\s]', t)]
    a, b = tokens(old), tokens(new); to = {}
    for m in difflib.SequenceMatcher(None, [x[2] for x in a], [x[2] for x in b], autojunk=False).get_matching_blocks():
        for k in range(m.size):
            for i in range(a[m.a + k][1] - a[m.a + k][0]): to[a[m.a + k][0] + i] = b[m.b + k][0] + i
    out, lost = [], []
    for s in spans:
        run = None; gone = ''
        for i in range(s['start'], s['end']):
            j = to.get(i)
            if j is None or (run and j != run['end']):
                if run: out.append(run); run = None
            if j is None: gone += old[i]; continue
            if gone.strip(): lost.append([gone.strip(), s['style']])
            gone = ''; run = run or {'start': j, 'end': j, 'style': s['style']}; run['end'] = j + 1
        if run: out.append(run)
        if gone.strip(): lost.append([gone.strip(), s['style']])
    for words, style in list(lost):  # words that are still there once, in another place
        hit = [m for m in re.finditer(r'(?<!\w)' + re.escape(words) + r'(?!\w)', new)]
        if len(hit) == 1 and old.count(words) == 1 and not any(r['start'] < hit[0].end() and hit[0].start() < r['end'] for r in out): out.append({'start': hit[0].start(), 'end': hit[0].end(), 'style': style}); lost.remove([words, style])
    for r in out:  # no emphasis on the space around a word
        while r['start'] < r['end'] and new[r['start']].isspace(): r['start'] += 1
        while r['end'] > r['start'] and new[r['end'] - 1].isspace(): r['end'] -= 1
    return sorted((r for r in out if r['start'] < r['end']), key=lambda r: r['start']), lost


# ---- the page with the revision made on it (runs in its own process, with the lettering engine bound to the page) ----
def _short(t, n=48): return t if len(t) <= n else t[:n - 1].rstrip() + '…'


class Build:
    """state: the draft; after: its entries once the operations are applied; named: entry ids whose operation says the speaker."""
    def __init__(self, e, scene, initial, state, before, after, named, tails):
        self.e, self.x, self.scene, self.initial, self.state = e, e.xp, scene, initial, state
        self.before = {x['entry_id']: x for x in before}; self.after = after; self.named = set(named); self.tails = tails
        self.old = {b['id']: b for b in state['balloons']}; self.lines, self.choices = [], []; self.made = {}; self.placed, self.reworded, self.retargeted = [], [], set()

    def say(self, kind, text, eid=None): self.lines.append({'kind': kind, 'text': text, **({'entry_id': eid} if eid else {})})

    def run(self):
        from sandwich_lettering import editing
        s = self.next = copy.deepcopy(self.state); s['panel_dialogue_revision'] = {'path': '__PREVIEW__', 'sha256': '0' * 64}
        keep = {x['entry_id'] for x in self.after}
        for eid, x in self.before.items():
            if eid not in keep: self.removed(x)
        s['balloons'] = [b for b in s['balloons'] if b['id'] in keep]
        order = {x['entry_id']: i for i, x in enumerate(self.after)}
        for x in self.after: self.entry(x)
        s['balloons'].sort(key=lambda b: order[b['id']])
        for t in (s.get('expressive_overrides') or {}).values():
            if isinstance(t, dict):
                for k in [k for k in t if k.startswith('balloon:') and k[8:] not in keep]: t.pop(k)
        if isinstance(s.get('bubble_layer_order'), list): s['bubble_layer_order'] = [i for i in s['bubble_layer_order'] if i in keep]
        con = s.get('bubble_connections')
        if isinstance(con, dict):
            for k in [k for k in con if k not in keep]: con.pop(k)
        try: was = self.scene(self.state)
        except Exception: was = None  # the page cannot be drawn as it is: every error that is left counts as new
        now, faults, already = self.settle(was, editing)
        self.connections(was, now)
        if isinstance(con, dict) and con: self.e.bubble_features.refresh(s, now, self.e); now = self.scene(s)
        for f in already: self.say('already', f"Already on the page, not changed by this: {self.fault(f)}.")
        self.wrong_tails()
        for f, worse in faults: self.say('error', f"{'An error on the page would get worse' if worse else 'A new error'}: {self.fault(f)}.")
        rank = {k: i for i, k in enumerate(('text', 'speaker', 'panel', 'order', 'added', 'removed', 'tail', 'joined', 'lost', 'error', 'already'))}
        self.lines.sort(key=lambda l: rank[l['kind']])
        state = {k: v for k, v in s.items() if k != 'panel_dialogue_revision'}
        need(self.choices or state != {k: v for k, v in self.state.items() if k != 'panel_dialogue_revision'}, 'NOTHING_CHANGES: the page is already like this')
        d = _diff(list(self.before.values()), self.after); changed = {r['entry_id'] for r in d['replaced']} | self.retargeted - {r['entry_id'] for r in d['added']}
        return {'state': state, 'lines': self.lines, 'choices': self.choices, 'summary': f"{len(changed)} changed, {len(d['added'])} added, {len(d['removed'])} removed",
                'errors': (['TAIL_CHOICE_NEEDED'] if self.choices else []) + [f['code'] for f, _ in faults], 'faults': [self.fault(f) for f, _ in faults],
                'warnings': [f['code'] for f in now['findings'] if f.get('level') == 'WARNING'], 'findings': now['findings'], 'svg': now['svg']}

    # -- one entry
    def who(self, x): return x['speaker'].strip() or 'a caption'

    def removed(self, x):
        b = self.old[x['entry_id']]; locked = [k.replace('_', ' ') for k, v in b['locks'].items() if v]
        self.say('removed', f"Removed from panel {x['panel']}: {self.who(x)}: \"{x['text']}\"" + (f" (its {', '.join(locked)} is locked)" if locked else '') + '.', x['entry_id'])

    def entry(self, x):
        eid, s, panel = x['entry_id'], self.next, f"P{x['panel']}"; need(panel in s['registration']['panels'], f'PANEL_NOT_FOUND: {panel}'); was = self.before.get(eid)
        if was is None: return self.added(x, panel)
        b = next(b for b in s['balloons'] if b['id'] == eid); label = f"{eid} (\"{_short(was['text'])}\")"
        if was == x and eid not in self.tails and eid not in self.named: return
        sizes = {p: self.x.resolve(s, b, p)[0] for p in ('font_family', 'font_size_micropt')}
        if was['speaker'] != x['speaker']: self.say('speaker', f"{label}: the speaker {self.who(was)} becomes {self.who(x)}.", eid)
        if was['reading_order'] != x['reading_order']: self.say('order', f"{label}: reading order {was['reading_order']} becomes {x['reading_order']}.", eid)
        b['speaker'], b['order'], moved = x['speaker'], x['reading_order'], b['panel'] != panel; style = b['expressive']['balloon_style']
        if moved:
            need(not b['locks'].get('position'), f'BALLOON_LOCKED: the position of {eid} is locked, so it cannot move to another panel. Unlock it in the lettering editor first.')
            self.say('panel', f"{label}: panel {was['panel']} becomes panel {x['panel']}. It gets a place there; arrange it in the lettering editor.", eid)
            b['panel'] = panel; b.setdefault('provenance', {}).update(position='DEFAULT_PLACEMENT', auto_eligible=True); b['protected_properties'] = [p for p in b.get('protected_properties', []) if p != 'position']; self.placed.append(eid)
            for p, v in sizes.items():  # a size or font that came from the old panel stays with the balloon
                if self.x.resolve(s, b, p)[0] != v: s['expressive_overrides'].setdefault(p, {})['balloon:' + eid] = v
        if moved or eid in self.named or eid in self.tails or was['speaker'] != x['speaker']: self.tail(b, x, was, moved, label)  # other changes leave the tail as it is
        if was['text'] != x['text']:
            self.say('text', f"{eid} ({self.who(x)}, panel {x['panel']}): \"{was['text']}\" becomes \"{x['text']}\".", eid); self.reword(b, x['text'], label)
        elif self.laborious(b) and b['expressive']['balloon_style'] != style: self.fits(b, label)  # as when a compact balloon becomes a caption

    def added(self, x, panel):
        eid = x['entry_id']; s = self.next; from_text = self.x.text_hash(x['text'])
        b = {'id': eid, 'panel': panel, 'speaker': x['speaker'], 'text': x['text'], 'order': x['reading_order'], 'target_id': None, 'origin_micropt': [8000000, 8000000], 'width_micropt': 60000000,
             'tail_tip_micropt': None, 'body_scale_ppm': 1000000, 'locks': {'position': False, 'width': False, 'tail_tip': False, 'tail_attachment': False, 'body_scale': False}, 'protected_properties': [],
             'provenance': {'position': 'DEFAULT_PLACEMENT', 'width': 'DEFAULT_PLACEMENT', 'tail_tip': 'AUTO', 'dialogue': 'DIALOGUE_REVISION', 'auto_eligible': True},
             'expressive': {'balloon_style': 'CAPTION' if not x['speaker'].strip() else 'NORMAL', 'spans': [], 'text_sha256': from_text}}
        s['balloons'].append(b); self.placed.append(eid)
        self.say('added', f"Added to panel {x['panel']}, reading order {x['reading_order']}: {self.who(x)}: \"{x['text']}\" ({eid}).", eid); self.tail(b, x, None, True, eid); self.fits(b, eid, default=True)

    # -- whose place the tail points at
    def tail(self, b, x, was, moved, label):
        s, eid, who, panel = self.next, b['id'], x['speaker'].strip(), b['panel']; style, target = b['expressive']['balloon_style'], b.get('target_id'); chosen = self.tails.get(eid)
        same = was is not None and not moved and speakers.key(was['speaker']) == speakers.key(who); known = speakers.known_place(s, self.initial, panel, who); how = None
        again = was is not None and known is None and eid in self.named and (self.led_astray(b) if style != 'CAPTION' else not same or x['text'] == was['text'])  # its speaker was set, to put the tail right
        if not who: new_style, new = 'CAPTION', None
        elif chosen == CAPTION: new_style, new = 'CAPTION', None
        elif chosen is not None: new_style, new, how = 'NORMAL' if style == 'CAPTION' else style, self.new_place(panel, who) if chosen == NEW else chosen, speakers.CHOSEN; need(new in speakers.places(s, panel), f'TAIL_CHOICE_INVALID: {eid}')
        elif style == 'CAPTION' and not again and (same or was is not None and was['speaker'].strip()): new_style, new = 'CAPTION', target if same else known  # shown as a caption on purpose: it has no tail
        elif known is not None: new_style, new = 'NORMAL' if style == 'CAPTION' else style, known
        elif same and not again: return
        else: new_style, new = 'CAPTION', None; self.ask(b, x, None if moved else target)  # drawn without a tail until the HUMAN has chosen
        asked = any(c['entry_id'] == eid for c in self.choices); at = speakers.place_name(s, self.initial, panel, new) if new else None
        astray = new is not None and new == target and new_style != 'CAPTION' and self.led_astray(b)  # its place is right, but the tip was put at somebody else
        if new != target or new_style == 'CAPTION' != style or astray:
            for part in ('tail_tip', 'tail_attachment'): need(not b['locks'].get(part), f"BALLOON_LOCKED: the {part.replace('_', ' ')} of {eid} is locked, and this change moves its tail. Unlock it in the lettering editor first.")
            if (b.get('tail_tip_micropt') or b.get('tail_attachment_segment') is not None) and was is not None: self.say('lost', f'{label}: the tail that was placed by hand is computed again.', eid)
            b['tail_tip_micropt'] = None; b.pop('tail_attachment_segment', None); b['protected_properties'] = [p for p in b.get('protected_properties', []) if p not in ('tail_tip', 'tail_attachment')]
            if was is not None: self.retargeted.add(eid)
        if same and new == target and (b.get('provenance') or {}).get('tail_target') == speakers.CHOSEN: how = how or speakers.CHOSEN  # the HUMAN chose this place for this speaker
        b['target_id'] = new; b.setdefault('provenance', {}).pop('tail_target', None)
        if how: b['provenance']['tail_target'] = how
        if new_style != style:
            b['expressive']['balloon_style'] = new_style; b.pop('compact_envelope', None)
            if new_style == 'CAPTION': b.pop('compact_layout', None)
            if was is not None and not asked:
                self.say('tail', f'{label}: it becomes a caption, without a tail.' if new_style == 'CAPTION' else f'{label}: it is no longer a caption.', eid)
                if style in ('JAGGED', 'WHISPER'): self.say('lost', f'{label}: its {style.lower()} balloon style.', eid)
        if new_style == 'CAPTION' and was is None and who and not asked: self.say('tail', f'{eid} is shown as a caption, without a tail.', eid)
        if new_style != 'CAPTION' and (new != target or astray or eid in self.tails): self.say('tail', f'{label}: the tail points at ' + (f'a new place for {who}, low in panel {panel[1:]} ({new}). Put its tip right in the lettering editor.' if chosen == NEW else at + '.'), eid)

    def ask(self, b, x, now):
        s, panel, who = self.next, b['panel'], x['speaker'].strip()
        opts = [{'value': r, 'label': speakers.place_name(s, self.initial, panel, r) + (', where it points now' if r == now else '')} for r in sorted(speakers.places(self.state, panel), key=lambda r: (r != now, r))]
        opts += [{'value': NEW, 'label': f'a new place for {who}, low in the panel (put the tail tip right in the lettering editor)'}, {'value': CAPTION, 'label': 'nobody: show it as a caption without a tail'}]
        self.choices.append({'entry_id': b['id'], 'question': f"Where does the tail of {b['id']} (\"{_short(x['text'])}\") point? It is not known where {who} is in panel {x['panel']}.", 'options': opts})

    def new_place(self, panel, who):
        s = self.next; k = (panel, speakers.key(who))
        if k in self.made: return self.made[k]
        pw, ph = s['registration']['panels'][panel]['dimensions_pt']; w, h = min(30.0, pw / 4), min(30.0, ph * .2); mids = [r['bbox_pt'][0] + r['bbox_pt'][2] / 2 for r in speakers.places(s, panel).values()]
        cx = max((pw * i / 8 for i in range(1, 8)), key=lambda c: (round(min([abs(c - m) for m in mids] or [-abs(c - pw / 2)]), 3), -abs(c - pw / 2)))  # as far as it goes from the others; alone, in the middle
        base = f"{panel}_{re.sub(r'[^A-Za-z0-9_]', '_', who)}_TARGET"; ids = {r['id'] for r in s['regions']}; rid = next(i for i in [base] + [f'{base}_{n}' for n in range(2, 99)] if i not in ids)
        s['regions'].append({'id': rid, 'panel': panel, 'kind': 'SPEAKER_TARGET', 'bbox_pt': [round(min(max(cx - w / 2, 0), pw - w), 4), round(ph * .62, 4), round(w, 4), round(h, 4)], 'authority': 'DEFAULT_PLACEHOLDER_NOT_REVIEWED'}); self.made[k] = rid; return rid

    # -- new words in a balloon that is there
    def reword(self, b, text, label):
        eid = b['id']; spans, lost = carry_spans(b['text'], text, b['expressive']['spans']); b['text'] = text; b['expressive'].update(text_sha256=self.x.text_hash(text), spans=spans)
        for words, style in lost: self.say('lost', f"{label}: the {style.lower().replace('_', ' ')} emphasis on \"{words}\"" + ('.' if words in text else ', which is no longer in the text.'), eid)
        r = b.pop('interactive_reflow', None)
        if r and r.get('chosen'): self.say('lost', f'{label}: the line breaks chosen for the old words. They are computed again.', eid)
        self.reworded.append(eid); self.fits(b, label)

    def plain_type(self, b): return self.x.resolve(self.next, b, 'font_family')[0] == self.x.default_family() and self.x.resolve(self.next, b, 'font_size_micropt')[0] == round(self.e.SIZE * 1e6)

    def laborious(self, b):
        """The lettering core tries every way to break such a line, twice as many with each word: 10 words take it many seconds
        at every opening of the page, 14 take minutes. More than 18 words, and compact balloons, are searched another way."""
        return 9 < len(b['text'].split(' ')) <= 18 and not b.get('compact_layout') and not b.get('compact_envelope') and (bool(b['expressive']['spans']) or not self.plain_type(b))

    def compact(self, b):
        """The compact layout of the core, in the outline the balloon has: words, emphasis, font and size stay."""
        from sandwich_lettering import compact_layout
        b['compact_layout'] = {'schema': compact_layout.SCHEMA, 'shape': 'ELLIPSE' if b['expressive']['balloon_style'] == 'JAGGED' else 'ORGANIC', 'lines': [], 'width_micropt': 0, 'input_fingerprint': ''}

    def free_width(self, b): return not b['locks'].get('width')

    def fits(self, b, label, default=False):
        """Its width as it is, when the words fit it; otherwise the width a new balloon gets."""
        from sandwich_lettering import bounded_reflow, compact_layout, editing
        bad = (ValueError, TypeError, ArithmeticError, IndexError); family = self.x.resolve(self.next, b, 'font_family')[0]
        gone = sorted({c for r in self.x.runs(b['text'], b['expressive']['spans']) for c in r['text'] if c != '\n' and ord(c) not in self.x.font_context(self.x.face(family, r['style']))[4]})
        need(not gone, f"FONT_MISSING_GLYPH: the font has no sign for {' '.join(gone)} in the words of {b['id']}. Use other signs, or another font.")
        def lay_out(width=None):
            """At this width in pt; 0: the one a new balloon gets; None: the one it has."""
            b.pop('interactive_reflow', None); hard = self.laborious(b)
            if hard: self.compact(b)
            try:
                if width is not None: b['width_micropt'] = round(width * 1e6) or editing.creation_width(self.next, b, self.x)
                w = b['width_micropt'] / 1e6
                if len(b['text'].split(' ')) > 18 and not b['expressive']['spans'] and self.plain_type(b) and not b.get('compact_layout'): b['interactive_reflow'] = bounded_reflow.propose(self.e, self.x, self.next, b, w)  # as when it is resized in the editor: the full search can take minutes
                f = self.x.fit_balloon(self.next, b, round(w, 5))
                if hard: b['compact_layout'].update(lines=list(f['lines']), width_micropt=b['width_micropt'], input_fingerprint=compact_layout.fingerprint(self.next, b))
            except bad:
                if hard: b.pop('compact_layout')
                raise
        if not default and self.laborious(b) and len(b['text'].split(' ')) <= 12 and not any(c['entry_id'] == b['id'] for c in self.choices):  # at one width, that is some seconds
            try: b.pop('interactive_reflow', None); self.x.fit_balloon(self.next, b, round(b['width_micropt'] / 1e6, 5)); return
            except bad: pass
        old, was_compact = b['width_micropt'], 'compact_layout' in b; was_normal = not was_compact and self.laborious(b)
        if was_normal and b['expressive']['balloon_style'] == 'CAPTION' and any(c['entry_id'] == b['id'] for c in self.choices):  # only drawn like this until the HUMAN has chosen; then it is laid out as what it becomes
            b['expressive']['spans'] = []; was_normal = False
            for p, v in (('font_family', self.x.default_family()), ('font_size_micropt', round(self.e.SIZE * 1e6))): self.next['expressive_overrides'].setdefault(p, {})['balloon:' + b['id']] = v
        elif was_normal and b['expressive']['balloon_style'] == 'CAPTION':
            need(self.plain_type(b), f"TEXT_TAKES_TOO_LONG: {b['id']} would be a caption of {len(b['text'].split())} words in a font or size that is not the default. This version can lay out such a caption only with up to 9 words, or with more than 18.")
            for sp in b['expressive']['spans']: self.say('lost', f"{label}: the {sp['style'].lower().replace('_', ' ')} emphasis on \"{b['text'][sp['start']:sp['end']]}\". This version cannot lay out a caption of 10 to 18 words with emphasis.", b['id'])
            b['expressive']['spans'] = []; was_normal = False
        def said():
            if was_normal and 'compact_layout' in b: self.say('added' if b['id'] not in self.old else 'lost', f"{label}: " + ('it gets' if b['id'] not in self.old else 'its normal shape. It becomes') + ' a compact balloon, a little tighter around the words. This version can lay out 10 to 18 words with emphasis, or in a font or size that is not the default, only like that.', b['id'])
        if not default:
            try: lay_out(); return said()
            except bad: need(self.free_width(b), f"TEXT_DOES_NOT_FIT: the words of {b['id']} do not fit a balloon of its locked width. Unlock the width in the lettering editor, or use fewer words.")
        pw = self.next['registration']['panels'][b['panel']]['dimensions_pt'][0]; shape = {k: b[k] for k in ('compact_layout', 'compact_envelope') if k in b}
        for width in [0] + [None] * bool(shape) + [0] * bool(shape) + [w for w in (180, 220, 260, 320, 400) if w <= pw - 8]:
            if width is None: [b.pop(k) for k in shape]; continue
            try: lay_out(width); break
            except bad: pass
        else: raise DialogueRevisionError(f"TEXT_DOES_NOT_FIT: the words of {b['id']} do not fit one balloon in panel {b['panel'][1:]}. Use fewer words, or two balloons.")
        if shape and not any(k in b for k in shape): self.say('lost', f'{label}: its compact shape, which the new words do not fit.', b['id'])
        if not default: self.widened(b, label, old)
        said()

    def widened(self, b, label, old):
        if b['width_micropt'] != old: self.say('lost', f"{label}: its width. The new words need {b['width_micropt'] / 1e6:g} pt instead of {old / 1e6:g} pt.", b['id'])

    # -- place what is new, and look for what is wrong
    def settle(self, was, editing):
        s = self.next; ids = list(self.placed); by = lambda i: next(b for b in s['balloons'] if b['id'] == i)
        if ids: editing.auto_place(s, self.x, ids)
        def look(): sc = self.scene(s); return (sc, *self.compare(was, sc))
        now, faults, already = best = look(); about = lambda i: any(i in (f.get('objects') or []) for f, _ in best[1])
        for i in self.reworded:  # a width nobody chose may follow the words, when the old one makes an error
            b = by(i)
            if not (about(i) and self.free_width(b) and 'width' not in b.get('protected_properties', []) and (b.get('provenance') or {}).get('width') == 'DEFAULT_PLACEMENT'): continue
            keep = copy.deepcopy(b); n = len(self.lines)
            try: self.fits(b, i, default=True); trial = look()
            except ValueError: trial = None
            if trial and len(trial[1]) < len(best[1]): best = trial; self.widened(b, i, keep['width_micropt'])
            else: b.clear(); b.update(keep); del self.lines[n:]
        tries = 60  # over all of them, so that many new lines stay within the time
        for i in ids:  # another place, when the first one makes an error
            if not about(i): continue
            b = by(i); pw, ph = s['registration']['panels'][b['panel']]['dimensions_pt']; item = next(q for q in best[0]['items'] if q['id'] == i); w, h = item['shape']['width'], item['shape']['height']
            for u, v in [(u, v) for v in (0, .5, 1, .25, .75) for u in (0, 1, .5, .25, .75)]:
                if not tries: return best
                tries -= 1; keep = b['origin_micropt']; b['origin_micropt'] = [round(1e6 * (3 + max(0.0, pw - w - 6) * u)), round(1e6 * (3 + max(0.0, ph - h - 6) * v))]; trial = look()
                if len(trial[1]) < len(best[1]): best = trial
                else: b['origin_micropt'] = keep
                if not about(i): break
        return best

    def compare(self, was, now):
        """([(hard finding, made worse)] that this revision brings, the hard findings that were there)."""
        hard = lambda sc: [f for f in (sc or {}).get('findings', []) if f.get('level') in ('ERROR', 'HARD_INVALID')]
        def key(f): d = f.get('detail'); return (f['code'], f.get('panel'), tuple(sorted(f.get('objects') or [])), str(d.get('region') or d.get('unrelated_target') or '') if isinstance(d, dict) else '')
        old = {}
        for f in hard(was): old.setdefault(key(f), []).append(self.size(f, was))
        new, same = [], []
        for f in hard(now):
            had = old.get(key(f))
            if not had: new.append((f, False)); continue
            if self.size(f, now) > had.pop(0) * 1.02 + .5: new.append((f, True))
            else: same.append(f)
        return new, same

    def size(self, f, sc):
        """How bad a finding is, in points or square points, to tell whether it got worse."""
        items = {i['id']: i for i in sc['items']}; its = [items[o] for o in f.get('objects') or [] if o in items]; c = f['code']; area = lambda r: r[2] * r[3] if r and len(r) == 4 else 0.0
        def cut(a, b): return max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
        if c in ('BALLOON_COLLISION', 'CONNECTED_TEXT_OVERLAP') and len(its) == 2: return cut(its[0]['bbox_pt'], its[1]['bbox_pt'])
        if c == 'TAIL_BALLOON_COLLISION' and len(its) == 2: return sum(area(self.e.mask_hit(a['tail']['polygon'], z['bbox_pt'])) for a, z in (its, its[::-1]) if a.get('tail'))
        if c in ('PROTECTED_CONTENT_COLLISION', 'TAIL_PROTECTED_CONTENT_COLLISION'): return area(f.get('witness_pt'))
        if not its: return float(len((f.get('detail') or {}).get('fields', []))) if isinstance(f.get('detail'), dict) else 0.0
        i = its[0]; pw, ph = self.state['registration']['panels'][i['panel']]['dimensions_pt']
        if c == 'PANEL_BOUNDARY_VIOLATION': return area(i['bbox_pt']) - cut(i['bbox_pt'], [1, 1, pw - 2, ph - 2])
        if c == 'TAIL_PANEL_BOUNDARY_VIOLATION' and i.get('tail'): return max(max(-x, -y, x - pw, y - ph) for x, y in i['tail']['route'])
        if c == 'TEXT_OVERFLOW': return 100.0 - i['minimum_padding_pt'] * 10
        return 0.0

    def fault(self, f): return WORDS.get(f['code'], f['code']) + (f" ({', '.join(f['objects'])})" if f.get('objects') else '')

    def connections(self, was, now):
        a, b = ((sc or {}).get('bubble_features', {}).get('connections', {}) for sc in (was, now))
        for k, v in a.items():
            if b.get(k) != v: self.say('lost', f'{k} is no longer connected to {v}' + (f', and is connected to {b[k]} instead' if k in b else '') + '.', k)
        for k, v in b.items():
            if k not in a: self.say('joined', f'{k} is now connected to {v}.', k)

    def led_astray(self, b):
        """The place of somebody else that this balloon's tail points at, by its place or by a tip put there by hand; or None."""
        s = self.next; here = speakers.places(s, b['panel']); own = speakers.owners(s, self.initial, b['panel']); at = b.get('target_id'); tip = b.get('tail_tip_micropt')
        mid = lambda r: (here[r]['bbox_pt'][0] + here[r]['bbox_pt'][2] / 2, here[r]['bbox_pt'][1] + here[r]['bbox_pt'][3] / 2)
        if tip and here:
            at = min(here, key=lambda r: (mid(r)[0] - tip[0] / 1e6) ** 2 + (mid(r)[1] - tip[1] / 1e6) ** 2)
            if any(here[r].get('authority') == 'DEFAULT_PLACEHOLDER_NOT_REVIEWED' for r in (at, b.get('target_id')) if r in here): return None  # put there by hand, beside places nobody has looked at: the hand knows better
        return at if at in own and speakers.key(b['speaker']) not in own[at] else None

    def wrong_tails(self):
        """A tail that already pointed at somebody else before this revision: said, never changed without being asked."""
        s = self.next
        for b in s['balloons']:
            o = self.old.get(b['id'])
            if o is None or o.get('target_id') != b.get('target_id') or not b['speaker'].strip() or b['expressive']['balloon_style'] == 'CAPTION': continue
            at = self.led_astray(b)
            if at: self.say('already', f"Already on the page, not changed by this: {b['id']} is a line of {b['speaker']}, but its tail points at {speakers.place_name(s, self.initial, b['panel'], at)}. To correct it, set its speaker again in a dialogue revision.", b['id'])


# ---- the revision as the rest of the Studio sees it ----
def _compose_ops(w, page_id, state, ops, tails):
    """The new operations on top of the page's earlier ones, so the one record always applies to DIALOGUE_BINDING.json.
    A tail the HUMAN chose is kept with its operation."""
    need(isinstance(ops, list) and ops and all(isinstance(o, dict) for o in ops), 'DIALOGUE_REVISION_MALFORMED: a list of add, replace and remove operations')
    need(not any('tail' in o for o in ops), 'TAIL_IS_A_HUMAN_CHOICE: an operation does not say where a tail points; the HUMAN is asked when it is not known')
    ops = copy.deepcopy(ops)
    for o in ops:
        at = o.get('entry') if o.get('op') == 'add' else o
        if isinstance(at, dict) and isinstance(at.get('text'), str): at['text'] = '\n'.join(' '.join(l.split()) for l in at['text'].strip().split('\n'))  # extra spaces are nobody's words
        t = (o.get('entry') or {}).get('text') if o.get('op') == 'add' and isinstance(o.get('entry'), dict) else o.get('text')
        need(not isinstance(t, str) or t.strip(), 'DIALOGUE_TEXT_EMPTY: a line needs words; to take a line away, remove it')
    need(all(o.get('op') != 'add' or isinstance(o.get('entry'), dict) for o in ops), 'DIALOGUE_REVISION_MALFORMED: add needs an entry with entry_id, panel, reading_order, speaker and text')
    ident = lambda o: o['entry'].get('entry_id') if o.get('op') == 'add' else o.get('entry_id')
    need(all(isinstance(ident(o), str) for o in ops), 'DIALOGUE_REVISION_MALFORMED: an entry_id is missing')
    gone = {ident(o) for o in ops if o.get('op') == 'remove'}; twice = sorted(ident(o) for o in ops if o.get('op') == 'add' and ident(o) in gone)
    need(not twice, f"ENTRY_REMOVED_AND_ADDED: {', '.join(twice)}: change a line with replace, or give the new line another entry_id")
    tails = tails or {}; need(isinstance(tails, dict) and all(isinstance(k, str) and isinstance(v, str) and len(v) <= 200 for k, v in tails.items()), 'TAIL_CHOICE_INVALID')
    d = w.page_dir(page_id); prev = []
    if state.get('panel_dialogue_revision'): prev = list(de.record(w.root, state['panel_dialogue_revision'], SCHEMA, 'DIALOGUE_REVISION').get('ops') or [])
    base = ws.read_json(d / 'DIALOGUE_BINDING.json')['entries']; before = de.expected(state, w.root, d, base); after = de.apply_revision_ops(before, ops, 'DIALOGUE_REVISION')
    live = {e['entry_id'] for e in after}
    for eid, v in tails.items():
        o = next((o for o in reversed(ops) if o.get('op') in ('add', 'replace') and ident(o) == eid), None); need(o is not None and eid in live, f'TAIL_CHOICE_INVALID: {eid} is not changed here'); o['tail'] = v
    combined = prev + ops; base_plus_ext = de.expected({k: v for k, v in state.items() if k != 'panel_dialogue_revision'}, w.root, d, base)
    need(de.apply_revision_ops(base_plus_ext, combined, 'DIALOGUE_REVISION') == after, 'DIALOGUE_REVISION_COMPOSITION_MISMATCH')
    return combined, before, after, sorted({ident(o) for o in ops if o.get('op') == 'replace' and 'speaker' in o and ident(o) in live}), tails


def _build_record(w, page_id, combined_ops, actor='HUMAN', note=None):
    d = w.page_dir(page_id)
    binding_sha = hashlib.sha256((d / 'DIALOGUE_BINDING.json').read_bytes()).hexdigest().upper()
    return {
        'schema': SCHEMA,
        'project_id': w.config['project_id'],
        'page': page_id,
        'source_script_rewritten': False,
        'base_dialogue_binding_sha256': binding_sha,
        'ops': combined_ops,
        'authored_by': actor,
        'note': (note or None),
        'created_utc': time.time(),
    }


def _slow(state):
    """Which lines take the time: the lettering core tries every way to break them."""
    slow = [b['id'] for b in state['balloons'] if 11 < len(b['text'].split(' ')) <= 18 and b['expressive']['spans'] and not b.get('compact_layout')]
    return f"Most of it goes to the long lines with emphasis on this page: {', '.join(slow)}. In the lettering editor, take away their emphasis, or give them a compact balloon." if slow else 'Try fewer lines at once.'


def _made(w, page_id, h, state, ops, tails, actor, note):
    """The revision made on a copy, in its own process (it reads the project and writes nothing), and what it comes to."""
    need(note is None or (isinstance(note, str) and len(note) <= 500 and note.isprintable()), 'DIALOGUE_REVISION_NOTE_INVALID')
    combined, before, after, named, tails = _compose_ops(w, page_id, state, ops, tails); rec = _build_record(w, page_id, combined, actor=actor, note=note)
    with tempfile.TemporaryDirectory(prefix='dlgrev-') as td:
        job = Path(td) / 'job.json'; job.write_bytes(ws.canonical({'state': state, 'record': rec, 'before': before, 'after': after, 'named': named, 'tails': tails}))
        cmd = [sys.executable, '-m', 'sandwich_studio.dialogue_revisions', 'build', '--project', str(w.root), '--page', page_id, '--job', str(job), *(['--node', str(NODE)] if NODE else [])]
        env = dict(os.environ, PYTHONIOENCODING='utf-8'); env.pop('SANDWICH_STUDIO_PROJECT', None)
        try: r = subprocess.run(cmd, cwd=str(ws.PRODUCT_ROOT), env=env, capture_output=True, timeout=120)
        except subprocess.TimeoutExpired: raise DialogueRevisionError('DIALOGUE_REVISION_CHECK_TIMEOUT: working out the page took more than two minutes, so nothing was changed. ' + _slow(state))
        if r.returncode: raise DialogueRevisionError((r.stderr.decode('utf-8', 'replace').strip().splitlines() or ['DIALOGUE_REVISION_INVALID'])[-1][:400])
        out = json.loads(r.stdout.decode('utf-8').strip().splitlines()[-1])
    out['diff'] = _diff(before, after)
    out['change_sha256'] = ws.digest({'page': page_id, 'head': h['hash'], 'revision': h['revision'], 'ops': combined, 'note': note or None, 'state': out['state'], **{k: out[k] for k in ('summary', 'lines', 'choices', 'errors')}})
    return out, rec


def _head(w, page_id):
    h = w.page(page_id)['lettering']['head']; need(h is not None, 'NO_LETTERING_DRAFT: open the page once in the lettering editor first'); return h


def ready(r):
    """Refuse a revision that still needs an answer, or that brings a new technical error."""
    need(not r['choices'], 'TAIL_CHOICE_NEEDED: ' + ' '.join(c['question'] for c in r['choices'][:3]))
    need(not r['errors'], 'DIALOGUE_REVISION_HAS_HARD_ERRORS: ' + '; '.join(r['faults'][:3]))


def preview(w, page_id, ops, actor='HUMAN', note=None, tails=None):
    """What the revision would change, lose and leave as it is, and what must be chosen. Writes nothing."""
    d = w.page_dir(page_id); draft_store.recover(d / 'draft'); h = _head(w, page_id); r, _ = _made(w, page_id, h, w._snapshot(d, h['hash']), ops, tails, actor, note)
    return {'page': page_id, 'head': h['hash'], 'revision': h['revision'], 'diff': r['diff'], 'summary': r['summary'], 'lines': r['lines'], 'choices': r['choices'], 'change_sha256': r['change_sha256'],
            'valid': not r['errors'], 'errors': r['errors'], 'faults': r['faults'], 'warnings': r['warnings'], 'findings': r['findings'], 'svg': r['svg'], 'balloon_count': len(r['state']['balloons'])}


def apply(w, page_id, ops, actor='HUMAN', note=None, provenance=None, tails=None, shown=None):
    """Write immutable DIALOGUE_REVISION/v1 record and commit a new draft revision (preserving INITIAL_STATE.json and all prior
    revisions). `shown`: the change_sha256 of what the HUMAN saw; anything else is refused."""
    with draft_store.PageLock(w.page_dir(page_id)):
        d = w.page_dir(page_id); draft_store.recover(d / 'draft'); h = _head(w, page_id)
        need(draft_store.aligned(d / 'draft'), 'DRAFT_HISTORY_INCOMPLETE')
        r, rec = _made(w, page_id, h, w._snapshot(d, h['hash']), ops, tails, actor, note)
        need(shown is None or r['change_sha256'] == shown, 'DIALOGUE_CHANGED_SINCE_SHOWN: this is not what you were shown, so nothing was applied. Look at the preview again.')
        ready(r); rec_bytes = ws.canonical(rec); rec_sha = hashlib.sha256(rec_bytes).hexdigest().upper()
        rel = f'pages/{page_id}/dialogue-revisions/DR_{rec_sha[:12]}.json'; rec_path = w.within(w.root / rel, 'dialogue revision record')
        nxt = dict(r['state'], panel_dialogue_revision={'path': rel, 'sha256': rec_sha})
        rec_path.parent.mkdir(parents=True, exist_ok=True)
        if not rec_path.exists(): safe_files.put(rec_path, rec_bytes)
        prov = provenance or {'actor': actor, 'property': 'panel_dialogue_revision', 'channel': 'HUMAN_LOCAL_BROWSER_SESSION'}
        q = {'operation': 'DIALOGUE_REVISION', 'record': {'path': rel, 'sha256': rec_sha}, 'base_hash': h['hash'], 'revision': h['revision']}
        nh = artwork.commit_state(w, page_id, h['hash'], h['revision'], nxt, q, prov)
        return {
            'page': page_id, 'new_head': nh['hash'], 'new_revision': nh['revision'],
            'record': {'path': rel, 'sha256': rec_sha}, 'diff': r['diff'], 'summary': r['summary'], 'lines': r['lines'],
            'warnings': r['warnings'], 'findings': r['findings'],
            'note': 'New working draft revision with revised dialogue. Appointed script, INITIAL_STATE, SELECTED and FINAL are unchanged.',
        }


def propose(w, page_id, ops, actor='AGENT', note=None):
    """Prepare a validated dialogue-revision proposal for HUMAN review in the Inbox. Never modifies the draft."""
    prev = preview(w, page_id, ops, actor=actor, note=note)
    pid = f'DREV-{secrets.token_hex(4).upper()}'
    prop = {
        'schema': PROPOSAL_SCHEMA, 'proposal_id': pid, 'project_id': w.config['project_id'],
        'page': page_id, 'base_head': prev['head'], 'base_revision': prev['revision'],
        'ops': ops, 'diff': prev['diff'], 'note': (note or None), 'proposed_by': actor,
        **{k: prev[k] for k in ('summary', 'lines', 'choices', 'change_sha256', 'valid', 'errors', 'warnings')}, 'created_utc': time.time(),
    }
    prop['proposal_sha256'] = ws.digest(prop)
    p = w.within(w.page_dir(page_id) / 'dialogue-revisions' / f'PROPOSAL_{pid}.json', 'dialogue revision proposal')
    p.parent.mkdir(parents=True, exist_ok=True)
    safe_files.put(p, ws.canonical(prop))
    return prop


def show_proposal(w, page_id, proposal_id):
    """The proposal, as it was written: its digest is computed again at every look."""
    need(isinstance(proposal_id, str) and re.fullmatch(r'DREV-[0-9A-F]{8}', proposal_id) is not None, 'DIALOGUE_PROPOSAL_ID_INVALID')
    p = w.within(w.page_dir(page_id) / 'dialogue-revisions' / f'PROPOSAL_{proposal_id}.json', 'dialogue revision proposal')
    need(p.is_file(), 'DIALOGUE_PROPOSAL_NOT_FOUND')
    prop = ws.read_json(p)
    need(prop.get('schema') == PROPOSAL_SCHEMA and prop.get('page') == page_id and prop.get('proposal_id') == proposal_id and prop.get('project_id') == w.config['project_id'], 'DIALOGUE_PROPOSAL_SCHEMA')
    need(ws.digest({k: v for k, v in prop.items() if k != 'proposal_sha256'}) == prop.get('proposal_sha256'), 'DIALOGUE_PROPOSAL_CHANGED: the proposal is not as it was written. Decline it and ask for a new one.')
    need(isinstance(prop.get('lines'), list) and isinstance(prop.get('change_sha256'), str), 'DIALOGUE_PROPOSAL_FROM_EARLIER_VERSION: it does not say everything it changes. Decline it and ask for a new one.')
    return prop


SHOWN = ('summary', 'lines', 'choices', 'diff', 'change_sha256')


def made_again(w, facts, ops):
    """The proposal worked out again now, from its operations alone. All that the request shows must be exactly that."""
    r = preview(w, facts['page'], ops, note=facts.get('note'))
    need(all(json.loads(ws.canonical(r[k])) == facts.get(k) for k in SHOWN), 'DIALOGUE_PROPOSAL_CHANGED: it does not say what it does. Decline it and ask for a new one.')
    return r


def check_proposal(w, facts):
    """Before the HUMAN is asked at all."""
    r = made_again(w, facts, show_proposal(w, facts['page'], facts['proposal_id'])['ops'])
    need(len(r['choices']) <= 7, 'TOO_MANY_TAIL_CHOICES: the window can show what follows from at most 7 of them. Make smaller proposals.')


def proposal_facts(w, page_id, proposal_id):
    """What a decision request holds: everything the HUMAN is shown, bound to the exact proposal and draft."""
    prop = show_proposal(w, page_id, proposal_id); h = w.page(page_id)['lettering']['head']
    need(h is not None and h['hash'] == prop['base_head'] and h['revision'] == prop['base_revision'], 'DRAFT_CHANGED_SINCE_PROPOSAL')
    return {'page': page_id, **{k: prop[k] for k in ('proposal_id', 'proposal_sha256', 'base_head', 'base_revision', 'diff', 'summary', 'lines', 'choices', 'change_sha256')}, 'note': prop.get('note')}


def confirmation(w, facts, tails=None):
    """What the window asks: the proposal made again now. It must come to exactly what the request showed; then with the
    places the HUMAN chose. `chosen`: what follows from those choices, which the request could not say."""
    need(proposal_facts(w, facts['page'], facts['proposal_id']) == facts, 'DIALOGUE_PROPOSAL_CHANGED'); prop = show_proposal(w, facts['page'], facts['proposal_id'])
    r = made_again(w, facts, prop['ops'])
    if tails: r = preview(w, facts['page'], prop['ops'], note=prop.get('note'), tails=tails)
    ready(r); chosen = [l for l in r['lines'] if l not in facts['lines']]
    need(len(chosen) <= 14, 'TOO_MANY_TAIL_CHOICES: the window cannot show all of them. Decline it and ask for smaller proposals.')
    return dict(r, chosen=chosen)


def apply_proposal(w, page_id, proposal_id, expected_sha256, request_id=None, tails=None, shown=None):
    prop = show_proposal(w, page_id, proposal_id)
    need(prop['proposal_sha256'] == expected_sha256, 'DIALOGUE_PROPOSAL_CHANGED')
    need(shown is not None or not tails, 'DIALOGUE_CHANGED_SINCE_SHOWN')
    h = w.page(page_id)['lettering']['head']
    need(h is not None and h['hash'] == prop['base_head'] and h['revision'] == prop['base_revision'], 'DRAFT_CHANGED_SINCE_PROPOSAL')
    return apply(w, page_id, prop['ops'], actor='HUMAN', note=prop.get('note'), tails=tails, shown=shown or prop['change_sha256'],
                 provenance={'actor': 'HUMAN', 'property': 'panel_dialogue_revision', 'channel': 'HUMAN_LOCAL_BROWSER_SESSION', 'proposal_id': proposal_id, **({'decision_request': request_id} if request_id else {})})


def window_lines(r, limit=9, width=200):
    """The same change for the window on the desktop, which has little room: what is left out or shortened is said. What
    follows from the HUMAN's own choice (`chosen`) is not in the Inbox, so it comes first and is never left out."""
    chosen = r.get('chosen') or []; rest = [l for l in r['lines'] if l not in chosen]; limit = max(limit - len(chosen), 3)
    out = [r['summary'], *([l['text'] for l in chosen])]; short = False
    for l in rest[:limit]:
        t = l['text']; short = short or len(t) > width; out.append(t if len(t) <= width else t[:width - 1] + '…')
    if len(rest) > limit: out.append(f"and {len(rest) - limit} more in the Inbox")
    if short: out.append('(Long lines are shortened here. The Inbox shows them whole.)')
    return out


def _cli_build(argv):
    import argparse
    from sandwich_lettering import engine as e, server as sv
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd'); ap.add_argument('--project', required=True); ap.add_argument('--page', required=True); ap.add_argument('--job', required=True); ap.add_argument('--node')
    a = ap.parse_args(argv); root = sv.project_config.resolve_root(a.project); sv.bind(root, a.page, 0, a.node); sv.FACES_CHECKED.set({})  # each face is checked once in this process, not for every line tried
    job = json.loads(Path(a.job).read_bytes().decode('utf-8')); read = de.record
    def record(r_root, ref, schema, code): return job['record'] if schema == SCHEMA and isinstance(ref, dict) and ref.get('path') == '__PREVIEW__' else read(r_root, ref, schema, code)
    de.record = record
    try: out = Build(e, sv.scene_for, ws.read_json(sv.H / 'INITIAL_STATE.json'), job['state'], job['before'], job['after'], job['named'], job['tails']).run()
    finally: de.record = read
    print(json.dumps(out)); return 0


if __name__ == '__main__':
    try: sys.exit(_cli_build(sys.argv[1:]))
    except Exception as ex:
        from sandwich_lettering.english import said
        print(said(ex) or f'DIALOGUE_REVISION_INVALID: {type(ex).__name__}', file=sys.stderr); sys.exit(2)
