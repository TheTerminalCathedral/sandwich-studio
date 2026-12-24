"""Lettering editing beyond one property (WP05, P1). See docs/LETTERING-EDITING.md.

- RESET_BALLOON_DEFAULTS (LET-016): a balloon back to the defaults a new page gets: NORMAL style (a caption that has
  nobody to point at stays a caption), no emphasis, the
  page's font family and size, the creation width, normal body size, automatic tail tip and attachment, the computed
  line breaks. A locked component is kept, and said so. Its position stays: where a balloon sits is not a default.
- BATCH_EDIT and PREVIEW_BATCH_EDIT (LET-023): one change for several balloons (reset, font family, font size, text
  style, balloon style, locks), checked as a whole and saved as ONE revision, so one Undo takes it back. The preview
  makes the same change on a copy and says what it would change and which findings it would add or remove.
- AUTO_PLACE (LET-032): deterministic, mechanical placement (no model, no randomness) of the balloons nobody has
  placed: still at their creation position, position not locked and not set by the HUMAN. Each is put where it
  covers least of the other balloons, the protected regions and the speaker targets, near and above its speaker, in
  reading order. One revision; Undo takes it back. The result is a proposal on the page, not a design.
- REFLOW_OPTIONS and APPLY_REFLOW (LET-027): the line breaks a long balloon can have at its width, each checked by the
  exact fitter, and choosing one of them.

Every change runs through the same commit as every other edit (layout, validation, one new revision); agents act on a
claimed HUMAN instruction and never mark anything as HUMAN-protected."""
import copy, math
from . import speakers

COMPONENTS = ('position', 'width', 'tail_tip', 'tail_attachment', 'body_scale')
STYLES = ('REGULAR', 'BOLD', 'ITALIC', 'BOLD_ITALIC')
BALLOON_STYLES = ('NORMAL', 'JAGGED', 'WHISPER', 'CAPTION')
EXPRESSIVE_OPS = ('SET_TEXT_STYLE', 'SET_BALLOON_STYLE', 'SET_FONT_SIZE', 'SET_FONT_FAMILY')
CHANGES = ('reset', 'font_family', 'font_size_micropt', 'text_style', 'balloon_style', 'lock')
MAX_BATCH = 64
REFLOW = 'LONG_DIALOGUE_RESIZE_REFLOW/v1'


def need(ok, code):
    if not ok: raise ValueError(code)


def balloon(s, bid):
    b = next((b for b in s['balloons'] if b['id'] == bid), None); need(b is not None, 'BALLOON_NOT_FOUND'); return b


def default_width_pt(text_width_pt, panel_width_pt, pad_pt):
    """Default balloon width for text of laid-out width `text_width_pt` inside a panel of `panel_width_pt`."""
    cap = max(60.0, min(150.0, panel_width_pt - 16))
    if text_width_pt is None: return cap
    return round(max(42.0, min(cap, text_width_pt * 1.15 + 2.8 * pad_pt + 8.0)), 2)


def creation_width(s, b, x=None):
    pw = s['registration']['panels'][b['panel']]['dimensions_pt'][0]
    cap = max(60.0, min(150.0, pw - 16))
    if x is None: return round(cap * 1e6)
    size = x.resolve(s, b, 'font_size_micropt')[0] / 1e6
    pad = x.E.PAD
    lines = b['text'].splitlines() or [b['text']]
    tw = max(x.E.shaped(ln, size)['width'] for ln in lines)
    w = default_width_pt(tw, pw, pad)
    while w < cap and x.fit_balloon(s, b, w)['minimum_padding_pt'] < pad:
        w = min(cap, round(w + 4.0, 2))
    return round(w * 1e6)


def reset(s, b, x=None, initial=None):
    """The balloon at its defaults, locks respected. Returns (what was reset, what a lock kept)."""
    done, kept = [], []; ex = b['expressive']; style = 'NORMAL'
    if ex['balloon_style'] == 'CAPTION':  # its default is a tail only when there is somebody to point at
        if speakers.can_have_a_tail(s, initial, b): speakers.ready_for_a_tail(s, initial, b)
        else: style = 'CAPTION'
    if ex['balloon_style'] != style or ex['spans']: done.append('style')
    ex['balloon_style'] = style; ex['spans'] = []; b.pop('compact_envelope', None)
    for prop in ('font_family', 'font_size_micropt'):
        if (s.get('expressive_overrides') or {}).get(prop, {}).pop('balloon:' + b['id'], None) is not None: done.append(prop)
    if b['locks'].get('width'): kept.append('width')
    else:
        cw = creation_width(s, b, x)
        if b['width_micropt'] != cw or b.get('compact_layout') or b.get('interactive_reflow'): done.append('width')
        b['width_micropt'] = cw; b.pop('compact_layout', None); b.setdefault('provenance', {})['width'] = 'DEFAULT_PLACEMENT'
    if b.pop('interactive_reflow', None) is not None and 'width' not in done: done.append('line_breaks')  # line breaks are computed again, also under a width lock
    for comp, key, default in (('body_scale', 'body_scale_ppm', 1000000), ('tail_tip', 'tail_tip_micropt', None), ('tail_attachment', 'tail_attachment_segment', None)):
        if b['locks'].get(comp): kept.append(comp); continue
        if b.get(key, default) != default: done.append(comp)
        if default is None: b.pop(key, None) if key == 'tail_attachment_segment' else b.__setitem__(key, None)
        else: b[key] = default
    b['protected_properties'] = [p for p in b.get('protected_properties', []) if p not in (*EXPRESSIVE_OPS, 'width', 'body_scale', 'tail_tip', 'tail_attachment') or p in kept]
    return done, kept


def batch(s, q, x, initial=None):
    """Apply one change to several balloons of this state (in place). Refused as a whole when any part is refused, and the
    refusal names the balloon."""
    ids = q.get('balloon_ids'); ch = q.get('changes')
    need(isinstance(ids, list) and 1 <= len(ids) <= MAX_BATCH and len(set(ids)) == len(ids) and all(isinstance(i, str) for i in ids), f'BATCH_BALLOONS_INVALID: 1 to {MAX_BATCH} different balloons')
    need(isinstance(ch, dict) and ch and set(ch) <= set(CHANGES), 'BATCH_CHANGES_INVALID: ' + ', '.join(CHANGES))
    if 'text_style' in ch: need(ch['text_style'] in STYLES, 'BATCH_CHANGES_INVALID: text_style is ' + ', '.join(STYLES))
    if 'balloon_style' in ch: need(ch['balloon_style'] in BALLOON_STYLES, 'BATCH_CHANGES_INVALID: balloon_style is ' + ', '.join(BALLOON_STYLES))
    if 'font_size_micropt' in ch: need(ch['font_size_micropt'] is None or (type(ch['font_size_micropt']) is int and 6000000 <= ch['font_size_micropt'] <= 24000000), 'BATCH_CHANGES_INVALID: font size 6-24 pt, or none for the default')
    if 'font_family' in ch: need(ch['font_family'] is None or isinstance(ch['font_family'], str), 'BATCH_CHANGES_INVALID: font_family')
    if 'lock' in ch: need(isinstance(ch['lock'], list) and ch['lock'] and set(ch['lock']) <= set(COMPONENTS), 'BATCH_CHANGES_INVALID: lock is a list of ' + ', '.join(COMPONENTS) + ' (unlocking is a HUMAN decision, one at a time)')
    if 'reset' in ch: need(ch['reset'] is True, 'BATCH_CHANGES_INVALID: reset is true')
    report = {}
    def one(bid):
        b = balloon(s, bid); r = report[bid] = {}
        if ch.get('reset'): r['reset'], r['kept_by_lock'] = reset(s, b, x, initial)
        h = x.text_hash(b['text'])
        for op, key, extra in (('SET_FONT_FAMILY', 'font_family', lambda v: {'scope': 'balloon', 'value': v}), ('SET_FONT_SIZE', 'font_size_micropt', lambda v: {'scope': 'balloon', 'value': v}),
                               ('SET_TEXT_STYLE', 'text_style', lambda v: {'style': v, 'start': 0, 'end': len(b['text'])}), ('SET_BALLOON_STYLE', 'balloon_style', lambda v: {'style': v})):
            if key not in ch: continue
            if op == 'SET_BALLOON_STYLE' and ch[key] != 'JAGGED': b.pop('compact_envelope', None)
            if op == 'SET_BALLOON_STYLE' and ch[key] == 'CAPTION': b.pop('compact_layout', None)
            elif op == 'SET_BALLOON_STYLE': speakers.ready_for_a_tail(s, initial, b)
            x.mutate(s, {'operation': op, 'balloon_id': bid, 'dialogue_hash': h, **extra(ch[key])}, 'HUMAN_UI'); r[key] = ch[key]  # the engine's own checks; who asked is recorded by the caller
        for comp in ch.get('lock', []): b['locks'][comp] = True; r.setdefault('locked', []).append(comp)
        x.fit_balloon(s, b, round(b['width_micropt'] / 1e6, 5))  # a balloon the change no longer fits is found here, by name
    for bid in ids:
        try: one(bid)
        except x.E.wrap_search.CompactSearchLimit: raise ValueError(f'REFLOW_TIME_LIMIT: {bid}: working out its lines took too long, so nothing was changed. A line of 10 to 18 words with emphasis, or in another font or size, takes that long in a normal balloon: make that balloon compact first (Make compact), or leave it out of this change.') from None
        except (ValueError, TypeError, ArithmeticError, LookupError, StopIteration) as ex:
            why = str(ex) or type(ex).__name__
            if bid in why: raise ValueError(why) from None
            code, sep, rest = why.partition(':'); raise ValueError(f'{code}: {bid}' + (':' + rest if sep else ' stops this change; nothing was changed')) from None
    return {'operation': 'BATCH_EDIT', 'balloons': ids, 'changes': ch, 'per_balloon': report}


def findings_diff(before, after):
    key = lambda f: (f['level'], f['code'], tuple(sorted(f.get('objects') or [])))
    b, a = {key(f) for f in before['findings']}, {key(f) for f in after['findings']}
    return {'hard_before': before['hard_findings'], 'hard_after': after['hard_findings'], 'warnings_before': before['warnings'], 'warnings_after': after['warnings'],
            'added': [list(k[:2]) + [list(k[2])] for k in sorted(a - b)], 'removed': [list(k[:2]) + [list(k[2])] for k in sorted(b - a)]}


def eligible(b):
    """A balloon nobody has placed: at its creation position, position unlocked and not set by the HUMAN."""
    return (b.get('provenance') or {}).get('position') in ('DEFAULT_PLACEMENT', 'AUTO_PLACEMENT') and (b.get('provenance') or {}).get('auto_eligible', True) and not b['locks'].get('position') and 'position' not in b.get('protected_properties', [])


def _ov(a, b):
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]); h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]); return max(0.0, w) * max(0.0, h)


def auto_place(s, x, only=None):
    """Place the eligible balloons (all of them, or those named), in reading order. Returns {id: [x, y] in pt}."""
    todo = [b for b in sorted(s['balloons'], key=lambda b: b['order']) if eligible(b) and (only is None or b['id'] in only)]
    if only is not None: need(len(todo) == len(set(only)), 'AUTO_PLACE_NOT_ELIGIBLE: a named balloon was placed by the HUMAN, is locked, or does not exist')
    need(todo, 'AUTO_PLACE_NOTHING_TO_PLACE: every balloon was placed by the HUMAN or is locked')
    size = {b['id']: x.fit_balloon(s, b, b['width_micropt'] / 1e6) for b in s['balloons']}
    box = lambda b, o: [o[0], o[1], size[b['id']]['width'], size[b['id']]['height']]
    placed = {b['id']: box(b, [v / 1e6 for v in b['origin_micropt']]) for b in s['balloons'] if b not in todo}; out = {}
    for b in todo:
        pw, ph = s['registration']['panels'][b['panel']]['dimensions_pt']; w, h = size[b['id']]['width'], size[b['id']]['height']
        regs = [r for r in s['regions'] if r['panel'] == b['panel']]; tgt = next((r['bbox_pt'] for r in regs if r['id'] == b.get('target_id')), None)
        mates = [(o, placed[o['id']]) for o in s['balloons'] if o['panel'] == b['panel'] and o['id'] in placed]
        tails = []  # the way from each placed balloon to its speaker: a narrow band its tail is likely to take
        for o, pb in mates:
            t = next((r['bbox_pt'] for r in regs if r['id'] == o.get('target_id')), None)
            if t:
                cx, ty = pb[0] + pb[2] / 2, t[1] + t[3] / 2; top, bottom = min(pb[1] + pb[3], ty), max(pb[1] + pb[3], ty); tails.append([min(cx, t[0] + t[2] / 2) - 6, top, abs(cx - (t[0] + t[2] / 2)) + 12, bottom - top])
        xs = [4.0] if w >= pw - 8 else [4 + (pw - w - 8) * k / 8 for k in range(9)]; ys = [4.0] if h >= ph - 8 else [4 + (ph - h - 8) * k / 8 for k in range(9)]
        best = None
        for yy in ys:
            for xx in xs:
                c = [xx, yy, w, h]; score = sum(10 * _ov(c, pb) for _, pb in mates) + sum(8 * _ov(c, t) for t in tails)
                for r in regs:
                    weight = {'CRITICAL_PROTECTED_FEATURE': 20, 'CONTEXTUAL_CLEARANCE': 3, 'SPEAKER_TARGET': 5}.get(r['kind'], 1); score += weight * _ov(c, r['bbox_pt'])
                if tgt:
                    dx = abs(xx + w / 2 - (tgt[0] + tgt[2] / 2)); dy = max(0.0, yy + h - tgt[1]); score += h * (dx + 3 * dy) * .1
                score += sum(w * h for o, pb in mates if o['order'] < b['order'] and pb[1] > yy + 4) * .5  # reading order: an earlier balloon is not below a later one
                key = (round(score, 6), round(yy, 6), round(xx, 6))
                if best is None or key < best[0]: best = (key, c)
        c = best[1]; b['origin_micropt'] = [round(c[0] * 1e6), round(c[1] * 1e6)]; b.setdefault('provenance', {})['position'] = 'AUTO_PLACEMENT'; placed[b['id']] = c; out[b['id']] = [round(c[0], 3), round(c[1], 3)]
    return out


def reflow_options(e, x, s, b, limit=6):
    """The line breaks of a balloon of the default type at its width, each passing the exact fitter, best first."""
    family = x.resolve(s, b, 'font_family')[0]; size = x.resolve(s, b, 'font_size_micropt')[0] / 1e6
    why = 'it has emphasis' if b['expressive']['spans'] else 'it has another font' if family != x.default_family() else f'its text size is {size} pt, not the default {e.SIZE} pt' if abs(size - e.SIZE) > 1e-9 else 'it has a compact layout' if b.get('compact_layout') else None
    need(why is None, f'REFLOW_OPTIONS_NOT_AVAILABLE: only for a balloon of the default type ({why})')
    words = b['text'].split(' '); need(len(words) >= 3, 'REFLOW_OPTIONS_NOT_AVAILABLE: a balloon of three words or more')
    width = b['width_micropt'] / 1e6; out, seen = [], set()
    from . import bounded_reflow
    for lines in bounded_reflow.candidates(b['text'], width, e.PAD, lambda a, z: e.shaped(b['text'][a:z], size)['width'], e.wrap_search.check_budget):
        if lines in seen: continue
        seen.add(lines)
        try: f = e.fit(b['text'], width, b.get('body_scale_ppm', 1000000), lines)
        except ValueError: continue
        if f['minimum_padding_pt'] >= e.PAD - .02: out.append({'lines': list(lines), 'height_pt': round(f['height'], 2), 'line_count': len(lines)})
        if len(out) >= 40: break
    need(out, 'REFLOW_OPTIONS_NONE: no readable line breaks at this width; try another width')
    out.sort(key=lambda o: (o['line_count'], o['height_pt'], o['lines'])); now = (b.get('interactive_reflow') or {}).get('lines')
    return {'balloon': b['id'], 'width_pt': width, 'current': now, 'options': out[:limit], 'note': 'Each option passed the exact fitter at this width. Choosing one changes only the line breaks.'}


def apply_reflow(e, x, s, b, lines):
    need(isinstance(lines, list) and all(isinstance(l, str) and l for l in lines) and ' '.join(lines) == b['text'], 'REFLOW_LINES_INVALID: the lines must give exactly the text of the balloon')
    opts = reflow_options(e, x, s, b, limit=40)['options']; need(any(o['lines'] == lines for o in opts), 'REFLOW_LINES_NOT_AN_OPTION: choose one of REFLOW_OPTIONS')
    b['interactive_reflow'] = {'schema': REFLOW, 'lines': list(lines), 'text_sha256': x.text_hash(b['text']), 'width_micropt': b['width_micropt'], 'font_sha256': e.FONT_BINDING['sha256'],
                               'font_pt': e.SIZE, 'body_scale_ppm': b.get('body_scale_ppm', 1000000), 'chosen': True, 'global_optimum_claimed': False}
    return {'operation': 'APPLY_REFLOW', 'balloon': b['id'], 'lines': list(lines)}
