"""Lettering consistency report (WP05, P1: LET-030). See docs/LETTERING-EDITING.md.

Read from the exact saved draft of each page (its head, or its initial state when it has no draft): for every balloon
its font family and size (and where they come from: the balloon, its panel, the page or the project), its balloon
style, emphasis, body size, a compact layout or chosen line breaks, and spacing in its text. Within a page, a balloon
that differs from what most balloons of the page have is listed; across pages, a page whose usual value differs from
what most pages have. It is advice: a difference can be intended, and the HUMAN decides. Nothing is changed."""
import json, re
from sandwich_lettering.english import said
from . import workspace as ws

PROPS = ('font_family', 'font_size_pt', 'balloon_style', 'emphasis', 'body_scale_percent', 'layout')
SPACING = [(re.compile(r'  +'), 'DOUBLE_SPACE'), (re.compile(r'^\s|\s$'), 'SPACE_AT_EDGE'), (re.compile(r'\s[,.!?;:]'), 'SPACE_BEFORE_PUNCTUATION'), (re.compile(r'\t| '), 'TAB_OR_NONBREAKING_SPACE')]


def _state(w, page):
    d = w.page_dir(page); hp = d / 'draft' / 'head.json'
    if hp.is_file(): h = ws.read_json(hp); return w._snapshot(d, h['hash']), h['revision']
    return ws.read_json(d / 'INITIAL_STATE.json'), None


def _resolved(s, b, prop):
    t = (s.get('expressive_overrides') or {}).get(prop) or {}
    for key in ('balloon:' + b['id'], 'panel:' + b['panel'], 'page', 'project'):
        if key in t and t[key] is not None: return t[key], key.split(':')[0]
    return 'DEFAULT', 'default'


def balloon_values(s, b):
    fam, fam_from = _resolved(s, b, 'font_family'); size, size_from = _resolved(s, b, 'font_size_micropt')
    return {'font_family': fam, 'font_size_pt': size if size == 'DEFAULT' else round(size / 1e6, 2), 'balloon_style': b['expressive']['balloon_style'],
            'emphasis': 'YES' if b['expressive']['spans'] else 'NO', 'body_scale_percent': round(b.get('body_scale_ppm', 1000000) / 10000, 2),
            'layout': 'COMPACT' if b.get('compact_layout') or b.get('compact_envelope') else 'CHOSEN_LINE_BREAKS' if b.get('interactive_reflow') else 'COMPUTED', 'from': {'font_family': fam_from, 'font_size_pt': size_from}}


def _usual(counts):
    return sorted(counts.items(), key=lambda kv: (-kv[1], json.dumps(kv[0])))[0][0] if counts else None


def report(w, pages=None):
    ids = w.page_ids() if not pages else [p.strip() for p in pages.split(',') if p.strip()] if isinstance(pages, str) else list(pages)
    for p in ids: w.page_dir(p)  # every named page exists
    out, usual_by_page = {}, {}
    for p in ids:
        try: s, rev = _state(w, p)
        except (OSError, ValueError, KeyError, TypeError) as ex: out[p] = {'problem': said(ex)[:200]}; continue  # one page that cannot be read never hides the others
        vals = {b['id']: balloon_values(s, b) for b in s['balloons']}; counts = {k: {} for k in PROPS}
        for v in vals.values():
            for k in PROPS: counts[k][json.dumps(v[k])] = counts[k].get(json.dumps(v[k]), 0) + 1
        usual = {k: json.loads(_usual(counts[k])) if counts[k] else None for k in PROPS}; usual_by_page[p] = usual
        diffs = [{'balloon': bid, 'property': k, 'value': v[k], 'page_usual': usual[k], 'set_on': v['from'].get(k)} for bid, v in vals.items() for k in PROPS if len(vals) > 1 and v[k] != usual[k]]
        text = [{'balloon': b['id'], 'issue': code} for b in s['balloons'] for rx, code in SPACING if rx.search(b['text'])]
        out[p] = {'revision': rev, 'balloons': len(vals), 'usual': usual, 'differences': diffs, 'spacing': text}
    across = []
    for k in PROPS:
        counts = {}
        for p, u in usual_by_page.items():
            if u[k] is not None: counts[json.dumps(u[k])] = counts.get(json.dumps(u[k]), 0) + 1
        if len(counts) > 1:
            book = json.loads(_usual(counts)); across += [{'page': p, 'property': k, 'page_usual': u[k], 'book_usual': book} for p, u in usual_by_page.items() if u[k] is not None and u[k] != book]
    return {'pages': out, 'across_pages': across, 'differences': sum(len(v.get('differences', [])) for v in out.values()) + len(across), 'spacing_issues': sum(len(v.get('spacing', [])) for v in out.values()),
            'note': 'Read from the saved drafts; nothing was changed. A difference can be intended: this is advice, and the HUMAN decides.'}
