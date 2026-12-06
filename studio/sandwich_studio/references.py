"""Reference plans for image work orders (docs/IMAGE-METHOD.md): which reference images Codex is given, in which order,
and how they fit the number of images the image generator accepts in one call.

The method is the one proven in production before the Studio existed:
- Every reference has a role. IDENTITY (a character's master files: what the character looks like) comes first, then
  LOOK (a wardrobe or appearance file: what the character wears, never who it is), then the direct inputs the work order
  names itself (the approved composition, the previous page, the page artwork to repair), each with its own role.
- The cast is named by the task: a repair names only the characters in the panel it repairs; without a cast a repair has
  no reference images at all (the surrounding artwork carries identity and style).
- The limit is the generator's, given with the task (it differs between tools and changes over time); without a limit
  every reference is its own image. Over the limit, identity files of two different characters share one reference
  sheet: stacked, each at its own pixels (no scaling, cropping or labels), on neutral grey. Only identity files are
  paired; nothing else is packed, dropped, split or resized. If pairing cannot bring the count within the limit, the
  work order is refused: the HUMAN decides (a smaller cast, another tool, or separate work).
- The work order says, for every image, what it is (a legend), and that a sheet is transport only: its layout means
  nothing, and two files of one character are one person."""
import io, json, hashlib, re
from . import authoring, workspace as ws

PAD, GUTTER, GREY = 32, 64, (95, 95, 95)
CAST_ITEM = re.compile(r'^([A-Z][A-Z0-9_]{1,47})(?:/(.{1,80}))?$')
STRONG = ('APPROVED', 'SELECTED')


class ReferenceError_(ValueError):
    pass


def need(ok, code):
    if not ok: raise ReferenceError_(code)


def parse_cast(cast):
    """'A,B/LOOK label' -> [(A, None), (B, 'LOOK label')]."""
    if cast is None or cast == '': return []
    items = [x.strip() for x in (cast.split(',') if isinstance(cast, str) else cast)]
    out = []
    for x in items:
        m = CAST_ITEM.match(x or ''); need(m is not None, f'CAST_INVALID: {x[:60]!r}; use CHARACTER_ID or CHARACTER_ID/LOOK label, separated by commas')
        out.append((m.group(1), m.group(2)))
    need(len(out) <= 12 and len({c for c, _ in out}) == len(out), 'CAST_INVALID: at most 12 characters, each once')
    return out


def logical(w, cast):
    """The logical references for a cast: identity files first (all of a character's IDENTITY files, the approved or
    selected ones when there are any), then the named LOOK files. Returns (references, warnings)."""
    ms = {m['id']: m for m in w.masters()['masters']}; refs, looks, settings, warnings = [], [], [], []
    cast_items = []
    for cid, look in parse_cast(cast):  # a GROUP stands for its members
        need(cid in ms, f'CAST_UNKNOWN_CHARACTER: {cid}')
        for x, lk in ([(m, None) for m in ms[cid]['members']] if ms[cid].get('kind') == 'GROUP' else [(cid, look)]):
            if ms[cid].get('kind') == 'GROUP': need(look is None, f'CAST_INVALID: {cid} is a group; name a LOOK on a member')
            have = next((k for k, (c, _) in enumerate(cast_items) if c == x), None)
            if have is None: cast_items.append((x, lk))
            elif lk is not None:  # a member named again with its LOOK (before or after its group)
                need(cast_items[have][1] in (None, lk), f'CAST_INVALID: {x} has two LOOKs'); cast_items[have] = (x, lk)
    need(len(cast_items) <= 16, 'CAST_INVALID: at most 16 entries with the members of groups')
    for cid, look in cast_items:
        files = [a for a in ms[cid]['assets'] if a.get('current', True) and a.get('effective_status') != 'REJECTED']  # a file the HUMAN rejected is never given
        if ms[cid].get('kind') in ('LOCATION', 'PROP'):
            need(look is None, f'CAST_INVALID: {cid} is a {ms[cid]["kind"].lower()}; it has no LOOK')
            ok = lambda a: a.get('effective_status') in STRONG and ((a.get('authority') or {}).get('by') == 'IMPORTED_LABEL' or a.get('ruling'))  # a status without its source is a candidate
            pick = [a for a in files if ok(a)] or files; need(pick, f'CAST_HAS_NO_FILE: {cid} has no reference file')
            if not [a for a in files if ok(a)]: warnings.append(f'REFERENCE_NOT_APPROVED: {cid} has no APPROVED or SELECTED file; its candidates are given')
            settings += [{'role': ms[cid]['kind'], 'character': cid, 'path': a['path'], 'sha256': a['sha256'], 'status': a.get('effective_status') or 'CANDIDATE'} for a in pick]; continue
        ident = [a for a in files if a.get('role') == 'IDENTITY']
        strong = [a for a in ident if a.get('effective_status') in STRONG and ((a.get('authority') or {}).get('by') == 'IMPORTED_LABEL' or a.get('ruling'))]  # a status without its source is a candidate
        if strong: ident = strong
        elif ident: warnings.append(f'IDENTITY_NOT_APPROVED: {cid} has no APPROVED or SELECTED identity file; its candidates are given')
        else:
            ident = [a for a in files if not a.get('role')]  # a plain catalog file (a project from before roles)
            need(ident, f'CAST_HAS_NO_IDENTITY_FILE: {cid} has no IDENTITY file; add one (reference.add role=IDENTITY) or leave the character out')
            warnings.append(f'IDENTITY_NOT_APPROVED: {cid} has only files without a role; they are given as its identity')
        refs += [{'role': 'IDENTITY', 'character': cid, 'path': a['path'], 'sha256': a['sha256'], 'status': a.get('effective_status') or a.get('status') or 'CANDIDATE'} for a in ident]
        if look:
            hits = [a for a in files if a.get('role') == 'LOOK' and a.get('label') == look]
            need(len(hits) == 1, f'LOOK_NOT_FOUND: {cid} has {len(hits)} LOOK files labelled {look!r}')
            looks.append({'role': 'LOOK', 'character': cid, 'path': hits[0]['path'], 'sha256': hits[0]['sha256'], 'status': hits[0].get('effective_status') or hits[0].get('status') or 'CANDIDATE', 'label': look})
    return refs + looks + settings, warnings  # every identity file first, then the LOOKs, then locations and props


def plan(refs, direct, limit):
    """Physical images: [[ref] or [ref, ref]] for the references, then one per direct input. Pairs identity files of two
    different characters, the fewest needed, from the end of the order backwards; refuses when that is not enough."""
    need(limit is None or (type(limit) is int and 1 <= limit <= 64), 'REFERENCE_LIMIT_INVALID: the number of images the image tool accepts in one call (1 to 64)')
    groups = [[r] for r in refs]; total = len(groups) + direct
    if limit is None or total <= limit: return groups
    save = total - limit; i = len(groups) - 1
    while save and i > 0:
        a, b = groups[i - 1], groups[i]
        if len(a) == len(b) == 1 and a[0]['role'] == b[0]['role'] == 'IDENTITY' and a[0]['character'] != b[0]['character']:
            groups[i - 1:i + 1] = [[a[0], b[0]]]; save -= 1; i -= 2
        else: i -= 1
    need(not save, f'REFERENCE_BUDGET_EXCEEDED: {total} images, the tool takes {limit}; pairing identity files of different characters saves only {total - limit - save}. Nothing is dropped, split or resized: the HUMAN decides (a smaller cast, another tool or separate work)')
    return groups


def sheet(w, refs):
    """One reference sheet: the files stacked at their own pixels on neutral grey, no labels. (PNG bytes, cells)."""
    from PIL import Image
    ims = []
    for r in refs:
        data, _, size = authoring.read_image(w.path(r['path'], 'reference file')); need(hashlib.sha256(data).hexdigest().upper() == r['sha256'], f"REFERENCE_FILE_CHANGED: {r['path']}")
        authoring.upright(data); im = Image.open(io.BytesIO(data)); im.load()
        ims.append(im.convert('RGBA') if im.mode in ('RGBA', 'LA', 'PA') or (im.mode == 'P' and 'transparency' in im.info) else im.convert('RGB'))
    W = max(i.width for i in ims) + 2 * PAD; H = sum(i.height for i in ims) + 2 * PAD + GUTTER * (len(ims) - 1)
    need(W * H <= authoring.MAX_ART_PIXELS, 'REFERENCE_SHEET_TOO_LARGE: give fewer or smaller identity files')
    out = Image.new('RGB', (W, H), GREY); y = PAD; cells = []
    for r, im in zip(refs, ims):
        x = (W - im.width) // 2; out.paste(im, (x, y), im if im.mode == 'RGBA' else None); cells.append({'character': r['character'], 'path': r['path'], 'sha256': r['sha256'], 'rect': [x, y, im.width, im.height], 'scale': 1}); y += im.height + GUTTER
    b = io.BytesIO(); out.save(b, 'PNG'); return b.getvalue(), cells


def materialize(w, wid, groups, first_image=1):
    """The input entries (with their legend), the plan record and the sheets to write next to the work order
    ({path in the work order's folder: PNG bytes})."""
    inputs, record, files = [], [], {}
    for n, g in enumerate(groups, first_image):
        if len(g) == 1:
            r = g[0]; what = {'IDENTITY': f"identity of {r['character']}: what this character looks like", 'LOOK': f"LOOK {r.get('label')!r} of {r['character']}: what this character wears here; never who it is",
                    'LOCATION': f"location {r['character']}: what this place looks like; not a character", 'PROP': f"prop {r['character']}: what this object looks like; not a character"}[r['role']]
            inputs.append({'path': r['path'], 'sha256': r['sha256'], 'role': f"IMAGE {n}, reference ({r['status']}): {what} (read only)"}); record.append({'image': n, 'references': [r]})
        else:
            data, cells = sheet(w, g); h = hashlib.sha256(data).hexdigest().upper(); rel = f'work-orders/{wid}/references/SHEET_{n:02d}.png'; files[f'references/SHEET_{n:02d}.png'] = data
            where = ['TOP', 'BOTTOM'] if len(cells) == 2 else [f'CELL {k}' for k in range(1, len(cells) + 1)]
            legend = '; '.join(f"{p} cell = identity of {c['character']}" for p, c in zip(where, cells))
            inputs.append({'path': rel, 'sha256': h, 'role': f'IMAGE {n}, reference sheet: {legend}. The sheet is transport only: its layout and grey space mean nothing; draw no labels (read only)'})
            record.append({'image': n, 'sheet': {'path': rel, 'sha256': h}, 'cells': cells})
    return inputs, record, files


def note():
    return ('References: every IMAGE line in the inputs says what that image is. Identity references say who a character is; '
            'several files of one character are one person, never more people. A LOOK says only what a character wears. '
            'A reference sheet is transport only. The direction and the composition decide the page; references never add characters.')
