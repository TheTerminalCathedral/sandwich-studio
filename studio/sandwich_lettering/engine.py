"""Lettering engine adapter: inherited B1 body / B3 tail / HarfBuzz shaping, explicit project root.

Derived from the original page-engine template. Geometry definitions are loaded from the
product-local ``inherited`` directory; all project data (art, dialogue, style, font) comes from
the explicitly configured project root. Nothing here searches for sources or fonts.
"""
from pathlib import Path
import ast, json, hashlib, math, itertools, copy, time
from types import SimpleNamespace
from functools import lru_cache
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.boundsPen import BoundsPen
from PIL import Image, ImageDraw
from . import project as project_config
from . import dialogue_extensions

PACKAGE = Path(__file__).resolve().parent
INHERITED = PACKAGE / 'inherited'
ROOT = HERE = EDITOR_PORT = PROJECT = PAGE = None
OPTIONS = {}
LETTERING_OPTIONS = {'tail_avoids_other_balloons'}  # documented per-page engine options (sandwich-project.json pages.<id>.lettering_options)


def canonical(v): return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
def digest(v): return hashlib.sha256(canonical(v)).hexdigest().upper()
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()
def read(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def P(relative, what='path'): return project_config.inside(ROOT, relative, what)
def rel(p): return Path(p).resolve().relative_to(ROOT.resolve()).as_posix()


def extract(path, names, ns):
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names
             or isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets)]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), ns)
    return ns


# Project-independent inherited geometry (same definitions and namespaces as the original adapter).
base = SimpleNamespace(**extract(INHERITED / 'body_contour.py', {'inside', 'distseg', 'pinpoly', 'clearance', 'cubic', 'knots', 'bodysegments', 'projected', 'num', 'cpath', 'KNOTS', 'FAMILIES'}, {'math': math}))
split = extract(INHERITED / 'tail_b3.py', {'split'}, {})['split']
tail_geometry = extract(INHERITED / 'tail_b3.py', {'tail'}, {'base': base, 'old': SimpleNamespace(split=split), 'math': math})['tail']
WORKER = INHERITED / 'fit_worker.py'
PROFILE = {'leading_em': 1.14, 'stroke_pt': .55, 'research_tail_search_envelope_pt': 29, 'mask_samples_per_pt': 8}
_loaded = False


def load(project_root, page_id, port):
    """Bind this process to one explicit project page. Fails closed on any stale or missing binding."""
    global ROOT, HERE, EDITOR_PORT, PROJECT, PAGE, OPTIONS, STYLE_BINDING, STYLE, FONT_BINDING, FONT, SIZE, PAD
    global font, glyphs, order, up, cmap, hf, _cache, NS, shaped, fit_raw, n, WRAP_SEARCH, _loaded
    if _loaded:
        raise RuntimeError('ENGINE_ALREADY_BOUND')
    PROJECT = project_config.load(project_root)
    ROOT = PROJECT.root
    HERE = PROJECT.page_dir(page_id); PAGE = page_id
    OPTIONS = PROJECT.pages[page_id].get('lettering_options') or {}
    if not (isinstance(OPTIONS, dict) and set(OPTIONS) <= LETTERING_OPTIONS and all(type(v) is bool for v in OPTIONS.values())): raise project_config.ProjectError('PROJECT_LETTERING_OPTIONS_INVALID')
    EDITOR_PORT = int(port)
    STYLE_BINDING = PROJECT.lettering['style']
    STYLE = read(P(STYLE_BINDING['path'], 'lettering.style'))
    FONT_BINDING = PROJECT.lettering['font']
    FONT = P(FONT_BINDING['path'], 'lettering.font')
    if not FONT.is_file():
        raise FileNotFoundError('PROJECT_FONT_MISSING: ' + FONT_BINDING['path'])
    assert sha(FONT) == FONT_BINDING['sha256'], 'STALE_FONT'
    assert sha(P(STYLE_BINDING['path'])) == STYLE_BINDING['sha256'], 'STALE_STYLE'
    SIZE = STYLE['recommended_text_size']['value_pt']
    PAD = STYLE['recommended_padding_pt']
    font = TTFont(FONT); glyphs = font.getGlyphSet(); order = font.getGlyphOrder(); up = font['head'].unitsPerEm; cmap = font.getBestCmap()
    hf = hb.Font(hb.Face(FONT.read_bytes())); hf.scale = (up, up); hb.ot_font_set_funcs(hf)
    _cache = {}
    NS = dict(math=math, itertools=itertools, copy=copy, hashlib=hashlib, SimpleNamespace=SimpleNamespace, base=base, hb=hb,
              SVGPathPen=SVGPathPen, BoundsPen=BoundsPen, glyphs=glyphs, order=order, up=up, cmap=cmap, hf=hf, _cache=_cache,
              active_font_id=FONT_BINDING['sha256'], SIZE=SIZE, PAD=PAD, PROFILE=PROFILE,
              INITIAL={'test_controls': {'organic': {'preset': 'OFF', 'strength_permille': 0}}},
              BODY_POLICY={'version': 'INHERITED_BODY_SCALE_ENVELOPE_0.9_1.2'}, digest=digest)
    extract(WORKER, {'shaped', 'n', 'bodypath', 'rectpoly', 'organic_segments', 'reference_fit', 'fit'}, NS)
    shaped = NS['shaped']; fit_raw = NS['fit']; n = NS['n']
    from . import expressive as xp_module, wrap_search
    import sys
    me = sys.modules[__name__]
    globals()['xp'] = xp_module; globals()['wrap_search'] = wrap_search
    xp_module.bind(me)
    WRAP_SEARCH = wrap_search.install(me)
    # Phase 2B: connected balloons + stacking, installed after wrap search and before compact layout (original order).
    from . import bubble_features
    globals()["bubble_features"] = bubble_features; bubble_features.install(me, xp_module)
    # Phase 2C: legacy TV shout envelope renderer, installed after bubble features and before compact layout (original order).
    from . import compact_envelope
    globals()["compact_envelope"] = compact_envelope; compact_envelope.install(me, xp_module)
    # Phase 2A: joint compact wrap/shape fitting (verbatim extraction), installed after wrap search as in the original.
    from . import compact_layout
    compact_layout.install(me, xp_module)
    _loaded = True


@lru_cache(maxsize=1024)
def fit(text, width, scale=1000000, fixed_lines=None):
    return fit_raw(text, float(width), family='LONG_SPEECH' if len(text.split()) >= 7 else 'SHORT_REPLY', size=SIZE, body_scale_ppm=scale,
                   fixed_lines=list(fixed_lines) if fixed_lines is not None else None)


def overlap(a, b):
    x = max(a[0], b[0]); y = max(a[1], b[1]); w = min(a[0] + a[2], b[0] + b[2]) - x; h = min(a[1] + a[3], b[1] + b[3]) - y
    return max(0, w) * max(0, h)


def polybox(poly):
    xs = [p[0] for p in poly]; ys = [p[1] for p in poly]; return [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]


def mask_hit(poly, rect):
    b = polybox(poly)
    if not overlap(b, rect): return None
    x = max(b[0], rect[0]); y = max(b[1], rect[1]); w = min(b[0] + b[2], rect[0] + rect[2]) - x; h = min(b[1] + b[3], rect[1] + rect[3]) - y
    if w <= 0 or h <= 0: return None
    scale = 8; im = Image.new('1', (max(1, math.ceil(w * scale)), max(1, math.ceil(h * scale))))
    ImageDraw.Draw(im).polygon([((p[0] - x) * scale, (p[1] - y) * scale) for p in poly], fill=1)
    hit = im.getbbox(); return [x + hit[0] / scale, y + hit[1] / scale, (hit[2] - hit[0]) / scale, (hit[3] - hit[1]) / scale] if hit else None


def validate_state(state):
    reg = state['registration']; assert sha(P(reg['source']['path'], 'registration.source')) == reg['source']['sha256'], 'STALE_ART_BINDING'
    assert digest(reg) == state['registration_hash'], 'STALE_REGISTRATION'
    assert sha(P(STYLE_BINDING['path'])) == STYLE_BINDING['sha256'], 'STALE_STYLE'
    assert state['style'] == STYLE_BINDING and state['font'] == FONT_BINDING and state['font_pt'] == SIZE, 'STALE_TYPOGRAPHY'
    assert project_config.load(ROOT).lettering['style'] == STYLE_BINDING, 'STALE_PROJECT_STYLE_CURRENTNESS'
    assert sha(FONT) == FONT_BINDING['sha256'], 'STALE_FONT'
    expected = dialogue_extensions.expected(state, ROOT, HERE, read(HERE / 'DIALOGUE_BINDING.json')['entries'])  # authorized extensions
    assert [(b['id'], b['speaker'], b['text'], b['order'], b['panel']) for b in state['balloons']] == [(e['entry_id'], e['speaker'], e['text'], e['reading_order'], f"P{e['panel']}") for e in expected], 'DIALOGUE_AUTHORITY_CHANGED'


def tail(shape, origin, target, override=None, attachment=None, avoid=None):
    x, y = origin; pts = [[a + x, b + y] for a, b in shape['points']]; segs = [[[a + x, b + y] for a, b in s] for s in shape['segments']]
    center = [target[0] + target[2] / 2, target[1] + target[3] / 2]
    bodypoly = [[a + x, b + y] for a, b in shape['polygon']]
    if override is None:
        tx, ty, tw, th = target
        tips = [[tx - 1, ty + th * u] for u in (.2, .5, .8)] + [[tx + tw + 1, ty + th * u] for u in (.2, .5, .8)] + [[tx + tw * u, ty - 1] for u in (.2, .5, .8)] + [[tx + tw * u, ty + th + 1] for u in (.2, .5, .8)]
    else: tips = [override]
    if attachment is not None and (type(attachment) is not int or not 0 <= attachment < len(segs)): raise ValueError('INVALID_TAIL_ATTACHMENT')
    candidates = []
    for tip in tips:
        if math.dist(tip, center) < .01: continue
        path, route, poly, length = tail_geometry({'tip': tip, 'anchor': center, 'attachment_segment_index': attachment}, pts, segs)
        intrusion = int(base.pinpoly(tip, bodypoly)) + sum(base.pinpoly(v, bodypoly) for v in route[5:])
        hits = sum(bool(mask_hit(poly, r)) for r in (avoid or []))
        candidates.append(((intrusion + hits, length, tip), dict(path=path, route=route, polygon=poly, length_pt=length, tip=tip, anchor=center, external_tip=not base.pinpoly(tip, bodypoly), critical_hits=hits)))
    if not candidates: raise ValueError('SHORT_TAIL_UNAVAILABLE')
    return min(candidates, key=lambda v: v[0])[1]


# every top-level state field is either used by this core or carried verbatim as metadata. Any other field is
# reported as UNSUPPORTED_STATE_FEATURE (HARD_INVALID), so a state feature this core does not know is never dropped silently.
STATE_FIELDS_USED = {'schema', 'balloons', 'regions', 'registration', 'registration_hash', 'style', 'font', 'font_pt', 'padding_pt',
                     'expressive_overrides', 'bubble_connections', 'bubble_layer_order', 'panel_border_layer', 'panel_image_scales',
                     'panel_dialogue_extension', 'panel_dialogue_revision', 'art_rebind_authority'}
STATE_FIELDS_CARRIED = {'art_human_approved', 'automatic_shrink', 'balloon', 'candidate_id', 'candidate_source', 'dialogue_successor',
                        'lettering_accepted', 'lettering_review_decisions', 'local_panel_acceptances', 'maximum_regions', 'page',
                        'preferred_regions', 'semantic_approval', 'silent_page', 'status', 'tail', 'tail_corridors'}


def unsupported_features(state):
    """Top-level state fields this core neither renders/validates nor carries as known metadata."""
    return sorted(k for k in state if k not in STATE_FIELDS_USED | STATE_FIELDS_CARRIED)


def scene(state, fast=False):
    validate_state(state); xp.validate(state); items = []; findings = []; svg = []; reg = state['registration']
    for b in state['balloons']:
        p = b['panel']; pr = reg['panels'][p]; pw, ph = pr['dimensions_pt']; origin = [v / 1e6 for v in b['origin_micropt']]; width = b['width_micropt'] / 1e6; f = xp.fit_balloon(state, b, round(width, 5))
        bodypoly = [[v[0] + origin[0], v[1] + origin[1]] for v in f['polygon']]; bb = [*origin, f['width'], f['height']]
        is_caption = (b.get('expressive') or {}).get('balloon_style') == 'CAPTION'
        if is_caption:
            target = None; t = None
        else:
            target = next(x for x in state['regions'] if x['id'] == b['target_id']); avoid = [r['bbox_pt'] for r in state['regions'] if r['panel'] == p and r['kind'] == 'CRITICAL_PROTECTED_FEATURE']
            if OPTIONS.get('tail_avoids_other_balloons'):  # option: tail candidate routing also avoids the other bodies of the panel
                for other in state['balloons']:
                    if other['panel'] == p and other['id'] != b['id']:
                        of = xp.fit_balloon(state, other, other['width_micropt'] / 1e6); avoid.append([other['origin_micropt'][0] / 1e6, other['origin_micropt'][1] / 1e6, of['width'], of['height']])
            t = tail(f, origin, target['bbox_pt'], [v / 1e6 for v in b['tail_tip_micropt']] if b.get('tail_tip_micropt') else None, attachment=b.get('tail_attachment_segment'), avoid=avoid)
        local = []
        def finding(code, level, detail, witness=None):
            q = {'code': code, 'level': level, 'objects': [b['id']], 'panel': p, 'detail': detail, 'witness_pt': witness}; local.append(q); findings.append(q)
        if t is not None and not t['external_tip']: finding('TAIL_TIP_INSIDE_OWN_BODY', 'HARD_INVALID', 'Tail endpoint must be external to its own balloon; no text-cutting tail workaround')
        if bb[0] < 1 or bb[1] < 1 or bb[0] + bb[2] > pw - 1 or bb[1] + bb[3] > ph - 1: finding('PANEL_BOUNDARY_VIOLATION', 'HARD_INVALID', 'Body exceeds panel inset', bb)
        for r in state['regions']:
            if r['panel'] != p or r['kind'] == 'SPEAKER_TARGET': continue
            hit = ([max(bb[0], r['bbox_pt'][0]), max(bb[1], r['bbox_pt'][1]), 0, 0] if overlap(bb, r['bbox_pt']) else None) if fast else mask_hit(bodypoly, r['bbox_pt'])
            if hit: finding('PROTECTED_CONTENT_COLLISION' if r['kind'] == 'CRITICAL_PROTECTED_FEATURE' else 'CONTEXTUAL_CLEARANCE', 'HARD_INVALID' if r['kind'] == 'CRITICAL_PROTECTED_FEATURE' else 'WARNING', {'region': r['id'], 'authority': r['authority']}, hit)
            if t is not None and not fast and r['kind'] == 'CRITICAL_PROTECTED_FEATURE':
                thit = mask_hit(t['polygon'], r['bbox_pt'])
                if thit: finding('TAIL_PROTECTED_CONTENT_COLLISION', 'HARD_INVALID', {'region': r['id'], 'authority': r['authority']}, thit)
        if f['minimum_padding_pt'] < PAD - .02: finding('TEXT_OVERFLOW', 'HARD_INVALID', 'Insufficient appointed padding')
        if t is not None:
            if any(x < 0 or y < 0 or x > pw or y > ph for x, y in t['route']): finding('TAIL_PANEL_BOUNDARY_VIOLATION', 'HARD_INVALID', 'Tail leaves registered panel')
            own_distance = math.dist(t['tip'], t['anchor'])
            for r in state['regions']:
                if r['panel'] == p and r['kind'] == 'SPEAKER_TARGET' and r['id'] != b['target_id']:
                    other = [r['bbox_pt'][0] + r['bbox_pt'][2] / 2, r['bbox_pt'][1] + r['bbox_pt'][3] / 2]
                    if math.dist(t['tip'], other) < own_distance: finding('AMBIGUOUS_SPEAKER_OWNERSHIP', 'HARD_INVALID', {'unrelated_target': r['id']})
            if t['length_pt'] > PROFILE['research_tail_search_envelope_pt']: finding('TAIL_LOCALITY_POLICY_UNRESOLVED', 'WARNING', {'length_pt': t['length_pt'], 'appointed_production_threshold': None, 'classification': 'RESEARCH_METRIC_NOT_PRODUCTION_HARD_LIMIT'})
        ox, oy = pr['origin_bleed_pt']
        if t is None:
            x0, y0, bw, bh = origin[0], origin[1], f['width'], f['height']
            box_d = f'M {x0:.4f} {y0:.4f} L {x0 + bw:.4f} {y0:.4f} L {x0 + bw:.4f} {y0 + bh:.4f} L {x0:.4f} {y0 + bh:.4f} Z'
            svg.append(f'<g data-balloon="{b["id"]}" transform="translate({ox} {oy})"><path d="{box_d}" fill="white" stroke="black" stroke-width=".55"/><g transform="translate({origin[0]} {origin[1]})">{f["glyph_svg"]}</g></g>')
            locality = None
        else:
            svg.append(f'<g data-balloon="{b["id"]}" transform="translate({ox} {oy})"><path d="{t["path"]}" fill="white" stroke="black" stroke-width=".55"/><g transform="translate({origin[0]} {origin[1]})">{f["glyph_svg"]}</g></g>')
            head = target['bbox_pt']; locality = {'TAIL_LENGTH_OVER_BALLOON_WIDTH': t['length_pt'] / f['width'], 'TAIL_LENGTH_OVER_HEAD_WIDTH': t['length_pt'] / head[2], 'TAIL_CURVE_LENGTH_OVER_PANEL_WIDTH': t['length_pt'] / pw, 'BALLOON_EDGE_TO_TARGET_OVER_PANEL_WIDTH': min(math.dist(v, t['anchor']) for v in bodypoly) / pw}
        items.append({'id': b['id'], 'panel': p, 'bbox_pt': bb, 'lines': f['lines'], 'font_pt': f['font_pt'], 'padding_pt': PAD, 'minimum_padding_pt': f['minimum_padding_pt'], 'polygon': bodypoly, 'body_segments': f['segments'], 'tail': t, 'locality': locality, 'findings': local, 'glyph_layout': f['line_layout'], 'shape': {'width': f['width'], 'height': f['height']}})
    for i, a in enumerate(items):
        for z in items[i + 1:]:
            if a['panel'] != z['panel']: continue
            if overlap(a['bbox_pt'], z['bbox_pt']): findings.append({'code': 'BALLOON_COLLISION', 'level': 'HARD_INVALID', 'panel': a['panel'], 'objects': [a['id'], z['id']], 'detail': 'Conservative body-envelope overlap; exact body witness available on inspection.'})
            if a['bbox_pt'][1] > z['bbox_pt'][1] + max(3, min(a['bbox_pt'][3], z['bbox_pt'][3]) * .35) or abs(a['bbox_pt'][1] - z['bbox_pt'][1]) < 3 and a['bbox_pt'][0] > z['bbox_pt'][0]:
                findings.append({'code': 'READING_ORDER_RISK', 'level': 'WARNING', 'panel': a['panel'], 'objects': [a['id'], z['id']], 'detail': 'Top/left geometric heuristic, not a universal perceptual ordering proof.'})
            if not fast and ((a['tail'] is not None and mask_hit(a['tail']['polygon'], z['bbox_pt'])) or (z['tail'] is not None and mask_hit(z['tail']['polygon'], a['bbox_pt']))): findings.append({'code': 'TAIL_BALLOON_COLLISION', 'level': 'HARD_INVALID', 'panel': a['panel'], 'objects': [a['id'], z['id']], 'detail': 'Tail paint enters another body envelope.'})
    unsupported = unsupported_features(state)
    if unsupported:  # Phase 2A: never present a non-faithful render silently.
        findings.append({'code': 'UNSUPPORTED_STATE_FEATURE', 'level': 'HARD_INVALID', 'objects': [], 'panel': None,
                         'detail': {'fields': unsupported, 'meaning': 'The saved state uses features this core does not render; this output is not a faithful render of it.'}})
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="495pt" height="756pt" viewBox="0 0 495 756">' + ''.join(svg) + '</svg>'
    return {'schema': 'PAGE_LETTERING_SCENE/v0.1-RESEARCH', 'state_hash': digest(state), 'svg': svg, 'items': items, 'findings': findings, 'hard_findings': sum(f['level'] == 'HARD_INVALID' for f in findings), 'warnings': sum(f['level'] == 'WARNING' for f in findings), 'status': 'NEEDS_HELP' if any(f['level'] == 'HARD_INVALID' for f in findings) else 'READY_FOR_HUMAN_REVIEW_WITH_PROVISIONAL_REGIONS', 'test_only': True, 'production_authorized': False}
