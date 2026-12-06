"""Panel borders (WP05, P1: LET-037..042, AGT-002). See docs/PANEL-BORDERS.md.

A PANEL_BORDER work order asks Codex to draw the border of one or more panels of a page, one image call per panel, in
order. For each panel the Studio freezes, next to the order, the panel as the page shows it now (a crop of the artwork
with the page's border layer over it) and a mask: white where the border may be drawn, a band along the panel's edge.
Codex returns one image per panel. Each panel is judged on its own: a missing, unreadable or wrongly sized return fails
that panel only, and the others go on. On the HUMAN's acceptance only the masked pixels of each good return are kept,
as a transparent piece of exactly the crop's size: nothing outside the mask can change, by construction, and how many
pixels the return had changed outside it is recorded as advice. `borders.apply` then puts the pieces into the page's
border layer (PANEL_BORDER_LAYER/v1) as a new draft revision that Undo takes back.

A border style catalog (sources/border-styles/<ID>/) keeps named styles: a base image, a recipe and its intensity
series. A work order can name a style and an intensity; the base image goes to Codex as the look to follow."""
import hashlib, io, json, re, time
from pathlib import Path
from sandwich_lettering import safe_files
from sandwich_lettering.english import said

OP = 'PANEL_BORDER'
STYLE_ID = re.compile(r'^[A-Z][A-Z0-9_]{1,47}$')
PANEL = re.compile(r'^P[0-9]{1,2}$')
MAX_PANELS, MAX_STYLE_IMAGE = 12, 16 * 1024 * 1024
STYLE_SCHEMA = 'SANDWICH_BORDER_STYLE/v1'


class BorderError(ValueError):
    pass


def need(ok, code):
    if not ok: raise BorderError(code)


def sha(b): return hashlib.sha256(b).hexdigest().upper()


def band(w, h): return max(6, round(min(w, h) * .05))


def png(im):
    b = io.BytesIO(); im.save(b, 'PNG'); return b.getvalue()


# ---- the border style catalog ---------------------------------------------------------------------------------------
def styles_dir(w): return w.root / 'sources' / 'border-styles'


def style(w, sid):
    need(isinstance(sid, str) and STYLE_ID.match(sid) is not None, 'BORDER_STYLE_ID_INVALID: capitals, digits and _')
    d = styles_dir(w) / sid; need((d / 'STYLE.json').is_file() and not safe_files.is_link(d) and not safe_files.is_link(d / 'STYLE.json'), 'BORDER_STYLE_NOT_FOUND: ' + sid)
    try:
        s = json.loads((d / 'STYLE.json').read_text(encoding='utf-8')); need(isinstance(s, dict) and s.get('schema') == STYLE_SCHEMA and s.get('id') == sid, 'BORDER_STYLE_DAMAGED: ' + sid)
        rel = s['base']['path']; need(rel in (f'sources/border-styles/{sid}/base.png', f'sources/border-styles/{sid}/base.jpg'), 'BORDER_STYLE_DAMAGED: its base image is not its own')
        p = w.path(rel, 'border style base'); need(p.is_file() and not safe_files.is_link(p) and sha(p.read_bytes()) == s['base']['sha256'], 'BORDER_STYLE_DAMAGED: its base image changed')
        need(isinstance(s.get('intensities'), list) and isinstance(s.get('recipe'), str) and isinstance(s.get('name'), str), 'BORDER_STYLE_DAMAGED: ' + sid)
    except (ValueError, KeyError, TypeError, OSError) as ex:
        if isinstance(ex, BorderError): raise
        raise BorderError('BORDER_STYLE_DAMAGED: ' + sid) from None
    return s


def styles(w):
    d = styles_dir(w); out = []
    for p in (sorted(q for q in d.iterdir() if q.is_dir()) if d.is_dir() else []):
        try: out.append(style(w, p.name))
        except (BorderError, OSError, ValueError, KeyError) as ex: out.append({'id': p.name, 'problem': said(ex)[:200]})  # one damaged style never hides the others
    return {'styles': out, 'note': 'A style is a base image, a recipe and its intensity series. A border work order names one and an intensity.'}


def add_style(w, sid, name, image_bytes, recipe, intensities=None, actor='AGENT'):
    from . import authoring
    need(isinstance(sid, str) and STYLE_ID.match(sid) is not None, 'BORDER_STYLE_ID_INVALID: capitals, digits and _')
    need(isinstance(name, str) and 0 < len(name) <= 120 and name.isprintable(), 'BORDER_STYLE_NAME_INVALID'); need(isinstance(recipe, str) and 0 < len(recipe) <= 4000, 'BORDER_STYLE_RECIPE_INVALID: what the border looks like, in words (up to 4000 characters)')
    series = [int(x) for x in (intensities or '25,50,75,100').split(',')] if isinstance(intensities, str) or intensities is None else list(intensities)
    need(series and all(1 <= v <= 100 for v in series) and series == sorted(set(series)), 'BORDER_STYLE_INTENSITIES_INVALID: percentages from 1 to 100, rising')
    need(len(image_bytes) <= MAX_STYLE_IMAGE, 'BORDER_STYLE_IMAGE_TOO_LARGE'); data, fmt, size = authoring.read_image_bytes(image_bytes)
    d = styles_dir(w) / sid; need(not d.exists(), 'BORDER_STYLE_EXISTS: a style is never overwritten; add another id')
    h = sha(image_bytes); ext = '.png' if fmt == 'PNG' else '.jpg'; rel = f'sources/border-styles/{sid}/base{ext}'
    s = {'schema': STYLE_SCHEMA, 'id': sid, 'name': name, 'recipe': recipe, 'intensities': series, 'base': {'path': rel, 'sha256': h, 'size': list(size)}, 'added_by': actor, 'added_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    work = styles_dir(w) / f'.incoming-{sid}'; safe_files.put(work / f'base{ext}', image_bytes); safe_files.put(work / 'STYLE.json', (json.dumps(s, indent=1, ensure_ascii=False) + '\n').encode('utf-8')); safe_files.move(work, d)
    return s


# ---- the work order ---------------------------------------------------------------------------------------------------
def page_picture(w, page, s):
    """The page artwork as the page shows it: the artwork with its border layer (if any) over it."""
    from PIL import Image
    from sandwich_lettering import panel_borders
    art = Image.open(io.BytesIO(w.path(w.current_source(page)['path'], 'page artwork').read_bytes())); art.load(); art = art.convert('RGBA')
    lay = panel_borders.layer(s, w.root)
    if lay is not None and lay.size == art.size: art.alpha_composite(lay)
    return art


def plan(w, page, wid, panels, style_id=None, intensity=None, size_fit=False):
    """(inputs, files to write next to the order, scope) for a border work order."""
    from PIL import Image, ImageDraw
    from . import work_orders as wo
    lay = wo.page_layout(w, page); all_panels = lay['panels']
    ids = list(all_panels) if panels in (None, '', 'all') else [x.strip() for x in str(panels).split(',') if x.strip()]
    need(ids and len(ids) <= MAX_PANELS and len(set(ids)) == len(ids), f'BORDER_PANELS_INVALID: 1 to {MAX_PANELS} different panels')
    for p in ids: need(p in all_panels, f"BORDER_PANEL_UNKNOWN: {p} is not a panel of {page} ({', '.join(all_panels)})")
    need(type(size_fit) is bool, 'BORDER_SIZE_FIT_INVALID'); pic = page_picture(w, page, lay['state']); inputs, files, scope_panels = [], {}, {}
    from sandwich_lettering import panel_borders
    need(pic.width * pic.height <= panel_borders.MAX_PIXELS, f'BORDER_PAGE_TOO_LARGE: a border layer holds at most {panel_borders.MAX_PIXELS} pixels; this artwork has {pic.width * pic.height}')
    for k, p in enumerate(ids, 1):
        x, y, bw, bh = all_panels[p]; need(bw >= 16 and bh >= 16, f'BORDER_PANEL_TOO_SMALL: {p}')
        crop = png(pic.crop((x, y, x + bw, y + bh))); b = band(bw, bh)
        m = Image.new('L', (bw, bh), 0); ImageDraw.Draw(m).rectangle([0, 0, bw - 1, bh - 1], outline=255, width=b); mask = png(m)
        c_rel, m_rel = f'borders/{p}_CROP.png', f'borders/{p}_MASK.png'; files[c_rel] = crop; files[m_rel] = mask
        inputs += [{'path': f'work-orders/{wid}/{c_rel}', 'sha256': sha(crop), 'role': f'call {k}: panel {p} as the page shows it now, the crop at x,y,w,h = {x},{y},{bw},{bh} of the page artwork (read only)'},
                   {'path': f'work-orders/{wid}/{m_rel}', 'sha256': sha(mask), 'role': f'call {k}: panel {p} mask: white is where the border is drawn (a band of {b} px along the edge); every other pixel of your result stays exactly as in the crop (read only)'}]
        scope_panels[p] = {'box': [x, y, bw, bh], 'band_px': b, 'crop': {'path': f'work-orders/{wid}/{c_rel}', 'sha256': sha(crop)}, 'mask': {'path': f'work-orders/{wid}/{m_rel}', 'sha256': sha(mask)}}
    st = None
    if style_id:
        s = style(w, style_id); need(intensity is None or intensity in s['intensities'], f"BORDER_INTENSITY_INVALID: {style_id} has {', '.join(map(str, s['intensities']))}")
        st = {'id': s['id'], 'name': s['name'], 'recipe': s['recipe'], 'intensity': intensity if intensity is not None else s['intensities'][-1], 'series': s['intensities'], 'base': s['base']}
        inputs.append({'path': s['base']['path'], 'sha256': s['base']['sha256'], 'role': f"border style {s['id']} ({s['name']}) at {st['intensity']}% of its series {s['intensities']}: follow its look (read only)"})
    else: need(intensity is None, 'BORDER_INTENSITY_INVALID: an intensity belongs to a style')
    return inputs, files, {'border_panels': scope_panels, 'border_style': st, 'size_fit': size_fit, 'calls': len(ids)}


def _image(b):
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(b)); im.load(); need(im.format in ('PNG', 'JPEG') and im.width * im.height <= 40_000_000, 'NOT_PNG_OR_JPEG'); return im.convert('RGBA')
    except BorderError: raise
    except Exception: raise BorderError('NOT_A_READABLE_IMAGE') from None


def results(o, data, w):
    """Per panel: OK (with its piece) or FAILED (with the reason). `data`: {result file name: bytes}."""
    from PIL import Image, ImageChops
    out = {}
    for p, v in o['scope']['border_panels'].items():
        b = data.get(f'{p}.png')
        if b is None: out[p] = {'status': 'FAILED', 'reason': 'NO_RETURN: no ' + p + '.png'}; continue
        try:
            crop = _image(w.path(v['crop']['path'], 'border crop').read_bytes()); mask = Image.open(io.BytesIO(w.path(v['mask']['path'], 'border mask').read_bytes())).convert('L'); r = _image(b); fit = 'EXACT'
            if r.size != crop.size:
                need(o['scope'].get('size_fit') and abs(r.width / r.height - crop.width / crop.height) <= .01 * crop.width / crop.height, f'SIZE_DIFFERS: {r.width}x{r.height}, the crop is {crop.width}x{crop.height}' + ('' if o['scope'].get('size_fit') else ' (no size-only fit was allowed)'))
                r = r.resize(crop.size, Image.LANCZOS); fit = 'SIZE_ONLY'
            bands = ImageChops.difference(r, crop).split(); diff = bands[0]
            for x in bands[1:]: diff = ImageChops.lighter(diff, x)
            diff = diff.point(lambda q: 255 if q else 0)  # any change in any channel, alpha included
            outside = ImageChops.multiply(diff, ImageChops.invert(mask)).histogram()[255]; inside = ImageChops.multiply(diff, mask).getbbox() is not None
            piece = Image.new('RGBA', crop.size, (0, 0, 0, 0)); piece.paste(r, (0, 0), mask)
            out[p] = {'status': 'OK', 'fit': fit, 'pixels_changed_outside_mask': outside, 'mask_changed': inside, 'piece': piece}
        except (BorderError, OSError, ValueError) as ex: out[p] = {'status': 'FAILED', 'reason': said(ex)[:200]}
    return out


def check(o, r, w):
    """Problems that reject the whole result: wrong files, no record, inputs changed, or no panel usable."""
    files = sorted(q.relative_to(r).as_posix() for q in r.rglob('*') if q.is_file()) if r.is_dir() else []
    allowed = {f'{p}.png' for p in o['scope']['border_panels']} | {'BORDERS.md'}
    if 'BORDERS.md' not in files: return ['RESULT_NEEDS_BORDERS_MD: what was drawn per panel, and any panel that failed']
    if set(files) - allowed: return ['RESULT_FILES_NOT_ALLOWED: ' + ', '.join(sorted(set(files) - allowed)) + ' (one <panel>.png per panel, and BORDERS.md)']
    from . import story as story_mod
    md = (r / 'BORDERS.md').read_bytes()
    try: t = md.decode('utf-8')
    except UnicodeDecodeError: return ['BORDERS_MD_NOT_UTF8']
    if len(md) > 65536 or not t.strip(): return ['BORDERS_MD_EMPTY_OR_TOO_LARGE']
    if story_mod.EXTERNAL.search(t): return ['BORDERS_MD_EXTERNAL_REFERENCE']
    st = o['scope'].get('border_style')
    if st:
        try: same = sha(w.path(st['base']['path'], 'border style base').read_bytes()) == st['base']['sha256']
        except (OSError, ValueError): same = False
        if not same: return ['BORDER_STYLE_CHANGED: its base image is not what the work order was prepared with']
    for v in o['scope']['border_panels'].values():
        for k in ('crop', 'mask'):
            try: same = sha(w.path(v[k]['path'], 'border ' + k).read_bytes()) == v[k]['sha256']
            except (OSError, ValueError): same = False
            if not same: return [f"BORDER_INPUT_CHANGED: {v[k]['path']}"]
    try: art_same = w.current_source(o['scope']['page'])['sha256'] == o['source']['artwork_sha256']
    except (OSError, ValueError, KeyError): art_same = False
    if not art_same: return ['SOURCE_ARTWORK_CHANGED: the page artwork is not the one the borders were asked for']
    res = results(o, {f: (r / f).read_bytes() for f in files if f.endswith('.png')}, w)
    return [] if any(x['status'] == 'OK' for x in res.values()) else ['NO_PANEL_USABLE: ' + '; '.join(f"{p} {x['reason']}" for p, x in res.items())]


def accept(o, data, w):
    """The pieces of the good panels, content-addressed in assets/borders/pieces/; the failed panels with their reason."""
    res = results(o, data, w); panels, failed = {}, {}
    for p, x in res.items():
        if x['status'] != 'OK': failed[p] = x['reason']; continue
        b = png(x['piece']); h = sha(b); rel = f'assets/borders/pieces/{h}.png'; dest = w.root / rel
        if dest.exists(): need(sha(dest.read_bytes()) == h, 'ASSET_EXISTS_WITH_OTHER_BYTES')
        else: safe_files.put(dest, b)
        panels[p] = {'box': o['scope']['border_panels'][p]['box'], 'piece': {'path': rel, 'sha256': h}, 'fit': x['fit'], 'pixels_changed_outside_mask': x['pixels_changed_outside_mask'], 'mask_changed': x['mask_changed']}
    return {'borders': {'page': o['scope']['page'], 'artwork_sha256': o['source']['artwork_sha256'], 'panels': panels, 'failed': failed},
            'note': f"the HUMAN accepted the borders of {', '.join(panels) or 'no panel'}" + (f"; failed: {', '.join(failed)}" if failed else '') + f". Only the masked pixels are kept. Codex puts them on the page with borders.apply page={o['scope']['page']} work_order={o['id']}: a new draft revision that Undo takes back."}


def pieces_for(root, page, wid, state, panels=None):
    """[(box, piece RGBA)] of an accepted border work order for this page and artwork, every piece file checked."""
    from PIL import Image
    from . import workspace as ws, work_orders as wo
    w = ws.Workspace(root); o, _, acc = wo.Orders(w).human_accepted(wid, (OP,))
    need(o['scope']['page'] == page, f"WORK_ORDER_IS_FOR_ANOTHER_PAGE: {wid} is for {o['scope']['page']}")
    eff = (acc.get('effect') or {}).get('borders') or {}; need(eff.get('page') == page, 'WORK_ORDER_EFFECT_MISSING: ' + wid)
    need(str(state['registration']['source']['sha256']).upper() == str(eff['artwork_sha256']).upper(), f'BORDERS_ARTWORK_CHANGED: {wid} drew borders for another artwork of {page}')
    need(panels is None or isinstance(panels, str) or (isinstance(panels, list) and all(isinstance(x, str) for x in panels)), 'BORDER_PANELS_INVALID')
    want = list(eff['panels']) if not panels else [x.strip() for x in (panels.split(',') if isinstance(panels, str) else panels)]
    need(want and all(p in eff['panels'] for p in want), f"BORDER_PANELS_NOT_ACCEPTED: {wid} has accepted borders for {', '.join(eff['panels']) or 'no panel'}")
    out = []; pic = page_picture(w, page, state)
    for p in want:  # the page must still show, at each panel, exactly what the border was drawn on (a size change or another border since is refused)
        x, y, bw, bh = eff['panels'][p]['box']
        need(sha(png(pic.crop((x, y, x + bw, y + bh)))) == o['scope']['border_panels'][p]['crop']['sha256'], f'BORDERS_PAGE_CHANGED: {p} no longer shows what its border was drawn on (its size or border changed since); prepare a new border work order')
        v = eff['panels'][p]; f = w.path(v['piece']['path'], 'border piece'); b = f.read_bytes(); need(sha(b) == v['piece']['sha256'], 'BORDER_PIECE_CHANGED: ' + v['piece']['path'])
        im = Image.open(io.BytesIO(b)); im.load(); out.append((p, v['box'], im.convert('RGBA')))
    return out
