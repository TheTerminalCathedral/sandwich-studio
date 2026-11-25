"""Check one artwork replacement for an existing page draft: new artwork bytes, same lettering. Commits nothing.

The result holds the candidate draft state. sandwich_studio/artwork.py commits it; this command does not. Bounds (checked, never worked around): the candidate is an
existing content-addressed PNG or JPEG under assets/art/ whose pixel size equals the current artwork's, and the page
carries no data bound to the current artwork bytes (panel border layer, image scales, artwork successor, dialogue
extension). Everything in the state other than the artwork binding must stay identical and the rendered lettering must
be byte-identical, otherwise the replacement is refused. Like every editor start, a run refreshes the derived
FACE_CATALOG.json of the page."""
import argparse, copy, hashlib, json, sys
from pathlib import Path
from .english import said

BOUND_TO_ART = ('panel_border_layer', 'panel_image_scales', 'art_rebind_authority', 'panel_dialogue_extension')


def need(ok, code):
    if not ok: raise ValueError(code)


def without_art(s):
    c = copy.deepcopy(s); c['registration'].pop('source'); c.pop('registration_hash'); return c


def plan(s, rel, data_sha, size, e, sv):
    """The candidate state, or a refusal. `s` is the verified current draft state."""
    reg = s['registration']; bound = [k for k in BOUND_TO_ART if s.get(k)]
    need(not bound, 'ARTWORK_REPLACEMENT_UNSUPPORTED_FOR_THIS_PAGE: data on this page is bound to the current artwork (' + ', '.join(bound) + ')')
    need(data_sha != reg['source']['sha256'], 'ARTWORK_IS_ALREADY_CURRENT')
    need(list(size) == list(reg['source_dimensions']), f"ARTWORK_DIMENSIONS_DIFFER: the page artwork is {reg['source_dimensions'][0]}x{reg['source_dimensions'][1]} px, the candidate is {size[0]}x{size[1]} px")
    n = copy.deepcopy(s); n['registration']['source'] = {'path': rel, 'sha256': data_sha}; n['registration_hash'] = e.digest(n['registration'])
    need(without_art(n) == without_art(s), 'LETTERING_WOULD_CHANGE')
    if n.get('bubble_connections'):
        before = e.canonical(n); e.bubble_features.refresh(n, sv.scene_for(n), e); need(e.canonical(n) == before, 'LETTERING_WOULD_CHANGE')
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sandwich-lettering-replace-art')
    ap.add_argument('mode', choices=('check',)); ap.add_argument('--project', required=True); ap.add_argument('--page', required=True)
    ap.add_argument('--candidate', required=True); ap.add_argument('--head', required=True); ap.add_argument('--revision', type=int, required=True); ap.add_argument('--node', default=None)
    a = ap.parse_args(argv)
    try:
        from . import engine as e, server as sv, panel_borders
        root = sv.project_config.resolve_root(a.project); here = sv.project_config.load(root).page_dir(a.page)
        need((here / 'draft' / 'head.json').is_file(), 'NO_LETTERING_DRAFT: open the page once in the lettering editor first')
        sv.bind(root, a.page, 0, a.node)
        h = sv.head(); s = sv.state()
        need(h['hash'] == a.head and h['revision'] == a.revision, 'STATE_CONFLICT_STALE_WRITE: the page has a newer draft revision')
        before = sv.scene_for(s)  # the current draft must itself be valid
        name = Path(a.candidate).name; want = name.split('.')[0]
        need(a.candidate == 'assets/art/' + name and len(want) == 64, 'ARTWORK_CANDIDATE_PATH_INVALID')
        data = panel_borders.read_bound(panel_borders.asset_path(root, a.candidate, 'ARTWORK_CANDIDATE'), want, 'ARTWORK_CANDIDATE')
        from sandwich_studio import authoring
        _, fmt, size = authoring.read_image_bytes(data); authoring.upright(data); need(Path(name).suffix == authoring.ART_TYPES[fmt], 'ARTWORK_CANDIDATE_FORMAT_MISMATCH')
        n = plan(s, a.candidate, want, size, e, sv); after = sv.scene_for(n)
        need(after['svg'] == before['svg'], 'LETTERING_WOULD_CHANGE'); e.validate_state(n); e.xp.validate(n)
        def key(f): return (f['level'], f['code'], tuple(f.get('objects') or []))
        known = {key(x) for x in before['findings']}
        out = {'page': a.page, 'head': h['hash'], 'revision': h['revision'], 'candidate': a.candidate, 'candidate_sha256': want, 'format': fmt, 'dimensions': list(size),
               'current': s['registration']['source'], 'art_rect_bleed_pt': s['registration']['art_rect_bleed_pt'], 'balloons': len(s['balloons']), 'new_hash': e.digest(n),
               'lettering_sha256': hashlib.sha256(before['svg'].encode()).hexdigest().upper(), 'hard_findings': after['hard_findings'], 'warnings': after['warnings'],
               'new_findings': [f for f in after['findings'] if key(f) not in known], 'svg': before['svg'], 'state': n}
        print(json.dumps(out)); return 0
    except Exception as ex:
        print(f'replace-art: {said(ex)}', file=sys.stderr); return 2


if __name__ == '__main__': sys.exit(main())
