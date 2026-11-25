"""Render an existing, appointed panel-border layer behind the lettering (Phase 3D). RENDER ONLY.

A saved page state may carry `panel_border_layer` (schema PANEL_BORDER_LAYER/v1): a PNG with an alpha channel at
the artwork's source pixel size, stored in the project and bound by sha256 to itself, to the artwork and to the
registration. The renderer places it over the artwork rectangle and behind every lettering element, exactly like
the shared original editor's renderer: as the first child of the lettering SVG. Because the preview rasteriser
draws that SVG, the border also appears in the LETTERING and COMPOSITE preview layers (as in the original); the
ART layer, the border file and the state are never changed. Lettering geometry, layout, findings, the artwork and
the registration are never changed. Generating, fitting, scaling or repairing borders is NOT part of this module.

`panel_image_scales` is edit metadata whose result is already baked into the layer image. Every referenced source
is validated (inside the project, no link, bounded size, matching hash) whether or not a border layer is set; the
metadata is carried verbatim and never re-rendered.

Every file is read ONCE, size-bounded before reading; the hash is computed on exactly the bytes that are decoded
and embedded. Paths are project-relative (the generic project rule); the asset name must be `<sha256>.png`."""
import base64, hashlib, io, os, stat
from pathlib import Path
from PIL import Image
from . import project as project_config

SCHEMA = 'PANEL_BORDER_LAYER/v1'
MAX_FILE = 32 * 1024 * 1024
MAX_PIXELS = 16_000_000


def need(ok, why):
    if not ok: raise ValueError(why)


def asset_path(root, rel, code='BORDER_ASSET'):
    need(isinstance(rel, str) and rel != '', code + '_PATH_REJECTED')
    try: p = project_config.inside(root, rel, 'panel border asset')
    except project_config.ProjectError: raise ValueError(code + '_PATH_REJECTED')
    q = Path(root) / rel
    need(not any(t.is_symlink() or (hasattr(t, 'is_junction') and t.is_junction()) for t in [q, *q.parents] if t.is_relative_to(Path(root))), code + '_LINK_REJECTED')
    return p


def read_bound(p, expected, code):
    """Read a regular, singly-linked file once (size bound checked before and while reading) and verify the hash of
    those exact bytes. Returns the bytes."""
    need(isinstance(expected, str) and len(expected) == 64, code + '_MALFORMED')
    try: st = os.stat(p, follow_symlinks=False)
    except OSError: raise ValueError(code + '_MISSING')
    need(stat.S_ISREG(st.st_mode), code + '_NOT_A_FILE'); need(st.st_nlink == 1, code + '_LINK_REJECTED'); need(st.st_size <= MAX_FILE, code + '_SIZE')
    with open(p, 'rb') as f: data = f.read(MAX_FILE + 1)
    need(len(data) <= MAX_FILE, code + '_SIZE')
    need(hashlib.sha256(data).hexdigest().upper() == expected.upper(), code + '_BYTES_CHANGED')
    return data


def decode(data):
    try:
        with Image.open(io.BytesIO(data)) as im:
            need(im.format == 'PNG' and 0 < im.width * im.height <= MAX_PIXELS, 'BORDER_IMAGE_FORMAT_OR_DIMENSIONS')
            need('A' in im.getbands() or 'transparency' in im.info, 'BORDER_IMAGE_NOT_TRANSPARENT')  # an opaque layer would hide the artwork
            im.load(); return im.convert('RGBA')
    except ValueError: raise
    except Exception: raise ValueError('BORDER_IMAGE_FORMAT_OR_DIMENSIONS')


def scales(s, root):
    sc = s.get('panel_image_scales')
    if not sc: return
    need(isinstance(sc, dict), 'PANEL_IMAGE_SCALES_MALFORMED')
    for v in sc.values():  # metadata only; its result is baked into the layer
        need(isinstance(v, dict), 'PANEL_IMAGE_SCALES_MALFORMED'); src = v.get('source')
        if src is None: continue
        need(isinstance(src, dict), 'PANEL_IMAGE_SCALES_MALFORMED')
        read_bound(asset_path(root, src.get('path'), 'PANEL_IMAGE_SCALE_SOURCE'), src.get('sha256'), 'PANEL_IMAGE_SCALE_SOURCE')


def load(s, root):
    """Validate everything; return (decoded RGBA image, exact PNG bytes) of the appointed layer, or None."""
    scales(s, root)
    b = s.get('panel_border_layer')
    if not b: return None
    need(isinstance(b, dict), 'BORDER_LAYER_MALFORMED')
    need(b.get('schema') == SCHEMA, 'BORDER_LAYER_SCHEMA')
    a = b.get('asset'); need(isinstance(a, dict) and isinstance(a.get('sha256'), str), 'BORDER_LAYER_MALFORMED')
    p = asset_path(root, a.get('path'))
    need(p.name == a['sha256'] + '.png', 'BORDER_LAYER_BYTES_CHANGED')
    need(b.get('source_sha256') == s['registration']['source']['sha256'] and b.get('registration_hash') == s['registration_hash'], 'BORDER_LAYER_SOURCE_CHANGED')
    data = read_bound(p, a['sha256'], 'BORDER_LAYER'); im = decode(data)
    need(list(im.size) == list(s['registration']['source_dimensions']), 'BORDER_LAYER_DIMENSIONS')
    return im, data


def layer(s, root):
    r = load(s, root); return r[0] if r else None


def overlay_svg(s, root):
    r = load(s, root)
    if not r: return ''
    x, y, w, h = s['registration']['art_rect_bleed_pt']; data = base64.b64encode(r[1]).decode()  # exactly the hashed bytes
    return f'<g data-panel-borders="true" pointer-events="none"><image x="{x}" y="{y}" width="{w}" height="{h}" href="data:image/png;base64,{data}"/></g>'


def decorate(s, result, root):
    overlay = overlay_svg(s, root)
    if overlay:
        i = result['svg'].index('>') + 1; result['svg'] = result['svg'][:i] + overlay + result['svg'][i:]
        result['panel_borders'] = {'layer_sha256': s['panel_border_layer']['asset']['sha256'], 'lettering_geometry_changed': False, 'layout_changed': False}
    return result
