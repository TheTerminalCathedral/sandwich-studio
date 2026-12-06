"""Writing the page's border layer (WP05, P1: LET-036, LET-037). See docs/PANEL-BORDERS.md.

The layer is the existing PANEL_BORDER_LAYER/v1 (panel_borders.py renders it, unchanged): one transparent PNG at the
artwork's pixel size over the artwork, behind the lettering. Two edits make a new layer:

- APPLY_PANEL_BORDERS: the accepted border pieces of a PANEL_BORDER work order, each laid over the layer at its panel's
  place (only their masked pixels are opaque).
- SCALE_PANEL_IMAGE: one panel's art at 25 to 100 percent of its largest unclipped fit, centred in its slot on white;
  without a percent the panel is the artwork's own again. The scale is recorded in `panel_image_scales` (the existing
  metadata: its source is the artwork, bound by hash). Scaling a panel clears what the layer had there (its border):
  scale first, then draw the border.

The new layer is written content-addressed (assets/borders/<sha256>.png, never overwritten) before the revision that
names it; the artwork is never changed. Undo returns to the earlier layer."""
import hashlib, io, math
from PIL import Image
from . import panel_borders, safe_files

LAYER = 'assets/borders'


def need(ok, code):
    if not ok: raise ValueError(code)


def _box(s, panel, W, H):
    p = s['registration']['panels'].get(panel); need(isinstance(p, dict), f'PANEL_UNKNOWN: {panel}')
    bx, by, bw, bh = p['source_bounds']; x0, y0 = max(0, math.floor(bx)), max(0, math.floor(by)); x1, y1 = min(W, math.ceil(bx + bw)), min(H, math.ceil(by + bh))
    need(x1 - x0 >= 8 and y1 - y0 >= 8, f'PANEL_TOO_SMALL: {panel}'); return [x0, y0, x1 - x0, y1 - y0]


def _write(s, root, im):
    """Set the layer of this state to `im` (or remove it when nothing is left in it)."""
    if im.getchannel('A').getbbox() is None: s.pop('panel_border_layer', None); return None
    b = io.BytesIO(); im.save(b, 'PNG'); data = b.getvalue(); h = hashlib.sha256(data).hexdigest().upper(); rel = f'{LAYER}/{h}.png'
    from pathlib import Path
    dest = Path(root) / rel
    if dest.exists(): need(hashlib.sha256(dest.read_bytes()).hexdigest().upper() == h, 'ASSET_EXISTS_WITH_OTHER_BYTES')
    else: safe_files.put(dest, data)
    s['panel_border_layer'] = {'schema': panel_borders.SCHEMA, 'asset': {'path': rel, 'sha256': h}, 'source_sha256': s['registration']['source']['sha256'], 'registration_hash': s['registration_hash']}
    return {'path': rel, 'sha256': h}


def _base(s, root):
    W, H = s['registration']['source_dimensions']; cur = panel_borders.layer(s, root)
    return (cur.copy() if cur is not None else Image.new('RGBA', (W, H), (0, 0, 0, 0))), W, H


def apply_pieces(s, root, pieces, work_order):
    base, W, H = _base(s, root)
    for panel, box, piece in pieces:
        need(piece.size == (box[2], box[3]) and box[0] + box[2] <= W and box[1] + box[3] <= H, f'BORDER_PIECE_DOES_NOT_FIT: {panel}')
        base.alpha_composite(piece, (box[0], box[1]))
    a = _write(s, root, base)
    return {'operation': 'APPLY_PANEL_BORDERS', 'work_order': work_order, 'panels': [p for p, _, _ in pieces], 'layer': a}


def scale(s, root, P, panel, percent):
    need(percent is None or (type(percent) is int and 25 <= percent <= 100), 'PANEL_SCALE_INVALID: 25 to 100 percent, or none for the artwork as drawn')
    base, W, H = _base(s, root); need(W * H <= panel_borders.MAX_PIXELS, f'PANEL_SCALE_PAGE_TOO_LARGE: a border layer holds at most {panel_borders.MAX_PIXELS} pixels'); x, y, w, h = _box(s, panel, W, H)
    base.paste((0, 0, 0, 0), (x, y, x + w, y + h)); sc = dict(s.get('panel_image_scales') or {})
    if percent is None: sc.pop(panel, None)
    else:
        src = s['registration']['source']; art = Image.open(io.BytesIO(P(src['path'], 'registration.source').read_bytes())); art.load(); art = art.convert('RGBA')
        need(list(art.size) == [W, H], 'PANEL_SCALE_ARTWORK_SIZE'); crop = art.crop((x, y, x + w, y + h))
        nw, nh = max(1, round(w * percent / 100)), max(1, round(h * percent / 100)); slot = Image.new('RGBA', (w, h), (255, 255, 255, 255))
        slot.alpha_composite(crop.resize((nw, nh), Image.LANCZOS), ((w - nw) // 2, (h - nh) // 2)); base.alpha_composite(slot, (x, y))
        sc[panel] = {'percent': percent, 'box': [x, y, w, h], 'source': {'path': src['path'], 'sha256': src['sha256']}}
    if sc: s['panel_image_scales'] = sc
    else: s.pop('panel_image_scales', None)
    a = _write(s, root, base)
    return {'operation': 'SCALE_PANEL_IMAGE', 'panel': panel, 'percent': percent, 'layer': a, 'note': 'The panel area of the layer was replaced; a border drawn there before is gone (draw it again).'}
