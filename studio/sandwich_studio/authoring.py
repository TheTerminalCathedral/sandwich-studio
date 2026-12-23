"""Project authoring for a new user's own comic: characters, reference images, local artwork
import and new pages built from the appointed (HUMAN-confirmed) story source.

Rules:
- Every write goes into the project folder and takes the project's writer lease, so it never runs while a Studio is
  open on the same project (SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING). Paths stay relative.
- Imported files are read once, validated from those bytes (format, size, dimensions), copied into the project under
  their SHA-256 and recorded with provenance. The original file is never modified, moved or opened for writing.
- A new page takes its dialogue only from the appointed story version, text byte for byte, and records which story
  version and dialogue ids it came from. Nothing is generated or invented.
- Initial balloon positions, speaker targets and tails are MECHANICAL DEFAULTS (provenance DEFAULT_PLACEMENT), not a
  design: HUMAN arranges them in the editor. The page format is fixed (one supported format, see PROJECTS.md)."""
import contextlib, hashlib, io, json, os, re, subprocess, sys, time
from pathlib import Path
from sandwich_lettering import draft_store, safe_files
from . import workspace as ws
from . import problems, project_init
from .story import Store, StoryError

ART_TYPES = {'PNG': '.png', 'JPEG': '.jpg'}
MAX_ART_BYTES = 40 * 1024 * 1024
MAX_ART_PIXELS = 60_000_000
MIN_SIDE, MAX_SIDE = 200, 12000
PAGE_FORMAT = {'id': 'US_COMIC_6.625x10.25_BLEED', 'trim_pt': [477, 738], 'bleed_pt': [9, 9], 'art_rect_bleed_pt': [9.0, 9.0, 477.0, 738.0], 'dpi': 400}
RECEIPT = 'BOLD_FACE_QUALIFICATION.json'
CHAR_ID = re.compile(r'^[A-Z][A-Z0-9_]{1,47}$')


class AuthoringError(ValueError):
    pass


def need(ok, code):
    if not ok: raise AuthoringError(code)


def sha(b): return hashlib.sha256(b).hexdigest().upper()


HELD = None


@contextlib.contextmanager
def held(root):
    """The caller already holds this project's writer lock."""
    global HELD
    HELD, old = Path(root).resolve(), HELD
    try: yield
    finally: HELD = old


def open_project(root):
    """Workspace + writer lease (refuses while a Studio or another authoring command holds the project)."""
    from . import server
    if HELD is not None and Path(root).resolve() == HELD: project_init.settle(root); return ws.Workspace(root)
    w = ws.Workspace(root); server.take_writer_lease(w); return ws.Workspace(root)


def read_image(src, max_bytes=MAX_ART_BYTES):
    """Read a local image file ONCE and validate it from those bytes. Returns (bytes, format, (w, h))."""
    from PIL import Image
    p = Path(src); need(p.is_file(), 'IMAGE_FILE_MISSING'); need(p.stat().st_size <= max_bytes, 'IMAGE_FILE_TOO_LARGE')
    with open(p, 'rb') as f: data = f.read(max_bytes + 1)
    return read_image_bytes(data, max_bytes)


def read_image_bytes(data, max_bytes=MAX_ART_BYTES):
    """Validate image bytes already in memory (format, dimensions, full decode). Returns (bytes, format, (w, h))."""
    from PIL import Image
    need(len(data) <= max_bytes, 'IMAGE_FILE_TOO_LARGE')
    try:
        with Image.open(io.BytesIO(data)) as im:
            fmt, size = im.format, im.size
            need(fmt in ART_TYPES, 'IMAGE_FORMAT_UNSUPPORTED: PNG or JPEG only')
            need(MIN_SIDE <= min(size) and max(size) <= MAX_SIDE and size[0] * size[1] <= MAX_ART_PIXELS, f'IMAGE_DIMENSIONS_OUT_OF_RANGE: {size[0]}x{size[1]}')
            im.verify()
        with Image.open(io.BytesIO(data)) as im: im.load()  # full decode; a truncated or corrupt file is refused here
    except AuthoringError: raise
    except Exception as ex: raise AuthoringError('IMAGE_UNREADABLE: ' + type(ex).__name__)
    return data, fmt, size


def upright(data):
    """Artwork is placed by its stored pixels; a rotation flag would show it one way on screen and another way in the page."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as im: o = im.getexif().get(274)
    except Exception: raise AuthoringError('IMAGE_METADATA_UNREADABLE: save a new copy of the image and use that copy')
    need(o not in range(2, 9), 'IMAGE_IS_ROTATED_BY_EXIF: open the image, save an upright copy, and use that copy')


def store_image(w, data, fmt, kind, original_name):
    """Copy validated bytes into assets/<kind>/<SHA>.<ext> (content-addressed, never overwritten) + provenance line."""
    if kind == 'art': upright(data)
    h = sha(data); rel = f'assets/{kind}/{h}{ART_TYPES[fmt]}'; dest = w.root / rel; w.within(dest.parent, 'asset folder')
    with safe_files.folder(dest.parent): pass
    if dest.exists(): need(sha(dest.read_bytes()) == h, 'ASSET_EXISTS_WITH_OTHER_BYTES')
    else: safe_files.put(dest, data)
    log = w.root / 'assets' / 'IMPORTS.jsonl'
    draft_store.append(log, json.dumps({'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'kind': kind, 'path': rel, 'sha256': h, 'format': fmt, 'original_name': Path(original_name).name[:120],
                            'note': 'copied from a user-selected local file; the original was not modified'}, ensure_ascii=False).encode('utf-8'))
    return {'path': rel, 'sha256': h}


def import_art(root, src):
    w = open_project(root); data, fmt, size = read_image(src); r = store_image(w, data, fmt, 'art', src); return dict(r, dimensions=list(size), format=fmt)


# ---- characters / masters --------------------------------------------------------------------------------------
def _masters(w):
    p = w.path(w.studio['masters']['path']); return p, json.loads(p.read_text(encoding='utf-8'))


def _save(w, masters=None):
    project_init.save_config(w.root, w.config, masters)


def add_character(root, cid, name, role=None, description=None):
    w = open_project(root); need(CHAR_ID.match(cid or '') is not None, 'CHARACTER_ID_INVALID'); need(isinstance(name, str) and name.strip() and len(name) <= 120, 'CHARACTER_NAME_INVALID')
    _, m = _masters(w); need(cid not in m['masters'], 'CHARACTER_EXISTS: never overwritten')
    m['masters'][cid] = {'name': name, 'role': role or '', 'description': description or '', 'assets': []}; _save(w, m); return {'character': cid}


def characters_from_story(root):
    """Add the appointed story's characters that the project does not have yet (never overwrites an existing entry)."""
    w = open_project(root); cur = Store(w.root).current(); need(cur is not None, 'NO_APPOINTED_STORY_SOURCE')
    _, m = _masters(w); added = []; skipped = []
    for c in cur['version']['manifest']['characters']:
        cid = c['id'].replace('-', '_')
        if not CHAR_ID.match(cid) or cid in m['masters']: skipped.append({'story_id': c['id'], 'reason': 'EXISTS' if cid in m['masters'] else 'ID_NOT_USABLE_AS_CHARACTER_ID'}); continue
        m['masters'][cid] = {'name': c['name'], 'role': c.get('role') or '', 'description': c.get('description') or '', 'assets': [],
                             'story_source': {'version_id': cur['version_id'], 'character_id': c['id']}}; added.append(cid)
    _save(w, m); return {'added': added, 'skipped': skipped, 'story_version': cur['version_id']}


def add_reference(root, cid, src, role=None, label=None, work_order=None):
    """A reference image for a character; with a role it is a CANDIDATE for that role (never SELECTED or APPROVED).
    With work_order: src is an image of a CREATIVE_IMAGE result the HUMAN accepted (its file name or its assets/creative
    path), and the entry records that origin."""
    from . import masters as masters_mod
    w = open_project(root); _, m = _masters(w); need(cid in m['masters'], 'CHARACTER_NOT_FOUND'); origin = None
    if work_order is not None:
        from . import work_orders as wo
        _, _, acc = wo.Orders(w).human_accepted(work_order, (wo.CREATIVE,)); imgs = (acc.get('effect') or {}).get('creative_images') or []
        given = str(src).replace('\\', '/')  # the agent command may have made a name into a full path
        hit = next((x for x in imgs if given in (x['name'], x['path']) or given.endswith('/' + x['path']) or given.rsplit('/', 1)[-1] == x['name']), None); need(hit is not None, f"CREATIVE_IMAGE_NOT_IN_WORK_ORDER: {work_order} accepted {', '.join(x['name'] for x in imgs) or 'no image'}")
        src = w.path(hit['path'], 'creative image'); origin = {'work_order': work_order, 'accepted_event': acc['hash'], 'creative_image': hit['path']}
    else:
        try: inside = Path(src).resolve().is_relative_to((w.root / 'assets' / 'creative').resolve())
        except (OSError, ValueError): inside = False
        need(not inside, 'CREATIVE_IMAGE_NEEDS_ITS_WORK_ORDER: an image of assets/creative goes into the library only with work_order=<the CREATIVE_IMAGE the HUMAN accepted>')
    data, fmt, _ = read_image(src, 20 * 1024 * 1024)
    if origin: need(sha(data) == origin['creative_image'].split('/')[-1].split('.')[0], 'CREATIVE_IMAGE_CHANGED: ' + origin['creative_image'])
    r = store_image(w, data, fmt, 'masters', src)
    e = masters_mod.entry(r['path'], r['sha256'], role, label)
    if origin: e['origin'] = origin  # where it came from; still a CANDIDATE until the HUMAN rules on it
    masters_mod.add(m, cid, e); _save(w, m); return {'character': cid, 'asset': e}


# ---- pages -------------------------------------------------------------------------------------------------------
def _panels(spec, size):
    w, h = size
    if not spec: return {'P1': [0, 0, w, h]}
    out = {}
    for i, part in enumerate(spec.split(';'), 1):
        try: x, y, bw, bh = [int(v) for v in part.split(',')]
        except ValueError: raise AuthoringError('PANELS_INVALID: use x,y,w,h;x,y,w,h in artwork pixels')
        need(x >= 0 and y >= 0 and bw >= 40 and bh >= 40 and x + bw <= w and y + bh <= h, f'PANEL_OUTSIDE_ARTWORK: P{i}'); out[f'P{i}'] = [x, y, bw, bh]
    need(len(out) <= 12, 'TOO_MANY_PANELS'); return out


def _scaled(comp, size):
    """The approved composition's panel boxes, from sketch pixels to artwork pixels (as a panels spec)."""
    (sw, sh), (W, H) = comp['size'], size; out = []
    for p in comp['panels']:
        x, y, bw, bh = p['box']; w_, h_ = max(40, round(bw * W / sw)), max(40, round(bh * H / sh))  # a panel is at least 40 px: a small box grows, inside the artwork
        need(w_ <= W and h_ <= H, f'COMPOSITION_DOES_NOT_FIT_ARTWORK: the artwork is {W}x{H}'); x0, y0 = min(round(x * W / sw), W - w_), min(round(y * H / sh), H - h_)
        out.append(f'{x0},{y0},{w_},{h_}')
    return ';'.join(out)


def not_creative(w, src):
    """Refuse an image of assets/creative/ (exploration, rejected alternatives) as page artwork by its file path."""
    try: inside = Path(src).resolve().is_relative_to((w.root / 'assets' / 'creative').resolve())
    except (OSError, ValueError, TypeError): inside = False
    need(not inside, 'CREATIVE_IMAGE_IS_NOT_PAGE_ARTWORK: an image of assets/creative (an experiment or a rejected alternative) becomes page artwork only through an image work order the HUMAN authorizes (name it as an earlier image of a new work order)')


UNPLACED_TEXT = re.compile(r'\b(captions?|narrat\w*|voice[- ]?overs?|sfx|sound effects?|title cards?|labels?|signs?|signage|inscriptions?|text box(?:es)?)\b', re.I)
PAGE_MENTION = re.compile(r'^[\s#*>|_=-]*(?:page[\s_#:-]*0*(\d{1,4})\b|page_0*(\d{1,4})\b)', re.I)  # a heading: a line that starts with the page; a passing 'as on page 2' is no section


def unplaced_text(w, page_id, plan):
    """Issue #69: what a page made from the story plan will not show by itself. Only spoken dialogue becomes balloons; a caption,
    narration, sound effect or sign described in the plan's notes or in a page direction document is not placed. This finds
    such lines for this page (in a document: in the part about this page), so the HUMAN is told instead of finding a gap.
    Reads only; a document that cannot be read is skipped."""
    n = int(re.sub(r'\D', '', page_id) or 0); out = []
    for line in str((plan or {}).get('notes') or '').splitlines():
        if UNPLACED_TEXT.search(line): out.append({'where': 'page plan notes', 'line': line.strip()[:200]})
    from . import documents
    try: S = documents.Store(w.root); docs = [d for d in S.list() if d['type'] == 'PAGE_DIRECTION' and d['versions']]
    except (OSError, ValueError, KeyError, TypeError): docs = []
    for d in docs:
        try: text = S.read(d['id'], d['current'] or S.versions(d['id'])[-1]['version_id'])['text']  # the current version, else the newest
        except (OSError, ValueError, KeyError, TypeError): continue
        here = None
        for line in text.splitlines():
            m = PAGE_MENTION.search(line)
            if m: here = int(m.group(1) or m.group(2)) == n
            if here and UNPLACED_TEXT.search(line): out.append({'where': f"page direction \"{d['title']}\"", 'line': line.strip()[:200]})
    return out[:12]


PANEL_HEAD_RE = re.compile(r'^\s*(?:#{1,4}\s*)?(?:PANEL|Panel)\s+(\d+)\b.*$')
DIALOGUE_LINE_RE = re.compile(r'^\s*([A-Za-z][A-Za-z0-9 _\'\-\./\?]{0,48}?)\s*:\s*(.+?)\s*$')
CAPTION_SPEAKERS = {'CAPTION', 'NARRATION', 'NARRATOR', 'BOX'}


def parse_scene_script(root, document, version_id=None):
    """Deterministic comic-script parser for appointed SCENE_SCRIPT documents (issue #85).
    Marks every extracted line CONFIDENT or NEEDS_REVIEW; never silently guesses ambiguous speakers or missing panels."""
    from . import documents as dm
    w = ws.Workspace(root)
    store = dm.Store(w.root)
    doc = store.document(document)
    need(doc['type'] == 'SCENE_SCRIPT', 'DOCUMENT_NOT_SCENE_SCRIPT')
    if version_id:
        ver = store.version(document, version_id)
    else:
        cur = store.current(document)
        need(cur is not None, 'NO_APPOINTED_SCENE_SCRIPT: appoint a version of this scene script first')
        ver = store.version(document, cur['version_id'])
    text = dm.text_of(ver['data'], ver['version_id'])
    content_sha = hashlib.sha256(text.encode('utf-8')).hexdigest().upper()
    current_panel = None
    panels_found = []
    entries = []
    order = 0
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line: continue
        pm = PANEL_HEAD_RE.match(line)
        if pm:
            current_panel = int(pm.group(1))
            if current_panel not in panels_found: panels_found.append(current_panel)
            continue
        if line.startswith('#') or (line.startswith('[') and line.endswith(']')) or (line.startswith('(') and line.endswith(')')) or (line.startswith('*') and line.endswith('*') and ':' not in line):
            continue
        dm_line = DIALOGUE_LINE_RE.match(line)
        if dm_line:
            raw_sp, txt = dm_line.group(1).strip(), dm_line.group(2).strip()
            is_cap = raw_sp.upper() in CAPTION_SPEAKERS
            speaker = '' if is_cap else raw_sp
            reasons = []
            if current_panel is None: reasons.append('MISSING_PANEL')
            if not is_cap and ('/' in raw_sp or '?' in raw_sp or ' or ' in raw_sp.lower()): reasons.append('AMBIGUOUS_SPEAKER')
            if not txt: reasons.append('EMPTY_TEXT')
            order += 1
            entries.append({
                'line': lineno, 'panel': current_panel, 'reading_order': order,
                'speaker': speaker, 'text': txt, 'kind': 'CAPTION' if is_cap else 'SPEECH',
                'status': 'CONFIDENT' if not reasons else 'NEEDS_REVIEW',
                'reasons': reasons, 'raw': line,
            })
        elif current_panel is not None:
            order += 1
            entries.append({
                'line': lineno, 'panel': current_panel, 'reading_order': order,
                'speaker': '', 'text': line, 'kind': 'UNKNOWN',
                'status': 'NEEDS_REVIEW', 'reasons': ['UNPARSED_LINE'], 'raw': line,
            })
    confident = sum(1 for e in entries if e['status'] == 'CONFIDENT')
    needs_rev = sum(1 for e in entries if e['status'] != 'CONFIDENT')
    return {
        'document': document, 'version_id': ver['version_id'], 'label': ver['label'],
        'content_sha256': content_sha, 'panels_found': panels_found,
        'entries': entries, 'confident_count': confident, 'needs_review_count': needs_rev,
        'ready_without_edits': needs_rev == 0,
        'note': 'Deterministic preview only. Resolve any NEEDS_REVIEW line before creating the page.',
    }


def _written(words):
    """The words of a script line as they can stand on the page: as written, or without the script's own marks (bold and
    italic signs, a direction in brackets, quotation marks around all of it)."""
    from . import documents as dm
    raw = dm.normalise(words); bare = dm.normalise(re.sub(r'\*+|(?<!\w)_+|_+(?!\w)', '', raw)); out = [raw, bare, dm.normalise(re.sub(r'\([^()]*\)', ' ', bare))]
    return out + [t[1:-1].strip() for t in out if len(t) > 2 and (t[0], t[-1]) in {('"', '"'), ("'", "'"), ('\u201c', '\u201d'), ('\u201e', '\u201c'), ('\u201d', '\u201d'), ('\u2018', '\u2019'), ('\u00ab', '\u00bb'), ('\u00bb', '\u00ab')}]


def _read_as(row):
    """How a script line can be read: [(its speaker, '-' for a caption, or None where the script leaves that open; its words)]."""
    name = lambda t: '-' if re.sub(r'[\s#]*\d+$', '', t).upper() in CAPTION_SPEAKERS else t
    if 'UNPARSED_LINE' not in row['reasons']:
        return [(name(p.strip()), row['text']) for p in (re.split(r'/|\?|\s+or\s+', row['speaker'], flags=re.I) if 'AMBIGUOUS_SPEAKER' in row['reasons'] else [row['speaker'] or '-']) if p.strip()]
    out = [(None, row['text'])]; m = re.match(r'([^:]{1,80}?)\s*:\s*(.+)$', row['text'])
    if m: out.append((name(' '.join(re.sub(r'\([^()]*\)|\[[^\[\]]*\]|[*_#\u2022]+|^\s*[-\u2013]\s', ' ', m.group(1)).split())), re.sub(r'^[*_]+\s*', '', m.group(2))))  # MARA (off): words
    return out


def not_in_script(root, document, version_id, lines):
    """The lines that are not lines of this version of the script: its words, said by whom the script says. A script line counts
    once for each time it is there. One script line may be several balloons in a row, or be wrapped over a few lines."""
    from sandwich_lettering import speakers
    from . import documents as dm
    rows = list(parse_scene_script(root, document, version_id)['entries']); lines = sorted(lines, key=lambda x: (x['panel'], x.get('reading_order', 0))); out = []; i = 0
    cast = {speakers.key(n) for r in rows for n, _ in _read_as(r) if n and n != '-'}
    def says(name, who):
        """The same name; or a longer or shorter form of it (MARA in the script, Mara Voss on the page), unless that is another speaker of the script."""
        if name is None or '-' in (name, who): return name is None or name == who
        a, b = speakers.key(name), speakers.key(who); return a == b or b not in cast and (set(a.split()) <= set(b.split()) or set(b.split()) <= set(a.split()))
    def find(x):
        want = dm.normalise(x['text']); who = x['speaker'].strip() or '-'
        for j in range(len(rows)):
            for name, words in _read_as(rows[j]):
                if not words or not says(name, who): continue
                k = j
                while want not in _written(words) and min(map(len, _written(words))) < len(want) and k - j < 6 and k + 1 < len(rows) and 'UNPARSED_LINE' in rows[k + 1]['reasons'] and rows[k + 1]['line'] == rows[k]['line'] + 1: k += 1; words += ' ' + rows[k]['text']
                if want in _written(words): return j, k + 1
        return None
    while i < len(lines):
        for n in range(1, 5):
            part = lines[i:i + n]; hit = find(dict(part[0], text=' '.join(x['text'] for x in part))) if len(part) == n and len({x['speaker'] for x in part}) == 1 else None
            if hit: del rows[hit[0]:hit[1]]; i += n; break
        else: out.append({k: lines[i][k] for k in ('entry_id', 'panel', 'speaker', 'text')}); i += 1
    return out


def add_page(root, page_id, title, art=None, art_asset=None, panels=None, dialogue=None, from_plan=False, assign=None, python=None, work_order=None, script_document=None, script_entries=None, script_sha256=None):
    w = open_project(root); need(ws.PAGE_ID.match(page_id or '') is not None, 'PAGE_ID_INVALID'); need(page_id not in w.config['pages'], 'PAGE_EXISTS: never overwritten')
    need(isinstance(title, str) and title.strip() and len(title) <= 120, 'PAGE_TITLE_INVALID')
    if art: not_creative(w, art)
    if art_asset: not_creative(w, w.root / str(art_asset).replace('\\', '/'))
    cur = Store(w.root).current()
    source_doc_prov = None
    parsed_script_rows = None
    if script_document:
        from . import documents as dm
        dstore = dm.Store(w.root)
        sdoc = dstore.document(script_document)
        need(sdoc['type'] == 'SCENE_SCRIPT', 'DOCUMENT_NOT_SCENE_SCRIPT')
        scur = dstore.current(script_document)
        need(scur is not None, 'NO_APPOINTED_SCENE_SCRIPT: appoint a version of this scene script first')
        sver = dstore.version(script_document, scur['version_id'])
        stext = dm.text_of(sver['data'], sver['version_id'])
        ssha = hashlib.sha256(stext.encode('utf-8')).hexdigest().upper()
        if script_sha256:
            need(script_sha256.upper() == ssha, 'SCRIPT_VERSION_CHANGED: re-parse the appointed scene script before creating the page')
        source_doc_prov = {'document': script_document, 'version_id': sver['version_id'], 'label': sver['label'], 'content_sha256': ssha}
        if script_entries is None:
            parsed = parse_scene_script(root, script_document)
            need(parsed['needs_review_count'] == 0, 'SCRIPT_ENTRIES_NEED_REVIEW: resolve flagged lines before creating the page')
            parsed_script_rows = parsed['entries']
        else:
            need(isinstance(script_entries, list) and len(script_entries) <= 40, 'SCRIPT_ENTRIES_INVALID')
            parsed_script_rows = []
            for k_idx, row in enumerate(script_entries, 1):
                need(isinstance(row, dict), 'SCRIPT_ENTRIES_INVALID')
                need(row.get('status', 'CONFIDENT') != 'NEEDS_REVIEW', 'SCRIPT_ENTRIES_NEED_REVIEW: resolve flagged lines before creating the page')
                pnum = row.get('panel'); sp = row.get('speaker', ''); txt = row.get('text', '')
                need(type(pnum) is int and pnum >= 1 and isinstance(sp, str) and isinstance(txt, str) and txt.strip(), 'SCRIPT_ENTRIES_INVALID')
                parsed_script_rows.append({'panel': pnum, 'reading_order': int(row.get('reading_order') or k_idx), 'speaker': sp.strip(), 'text': txt.strip()})
        man = cur['version']['manifest'] if cur else {'scenes': [], 'characters': [], 'page_plan': []}
        idx, chars, ids, plan = {}, {}, [], None
    else:
        need(cur is not None, 'NO_APPOINTED_STORY_SOURCE: confirm a story handoff in the Studio first')
        man = cur['version']['manifest']; idx = {d['id']: dict(d, scene=s['id']) for s in man['scenes'] for d in s.get('dialogue', [])}
        chars = {c['id']: c for c in man['characters']}
        if from_plan:
            plan = next((p for p in (man.get('page_plan') or []) if p['page'] == page_id), None); need(plan is not None, 'PAGE_NOT_IN_STORY_PAGE_PLAN')
            ids = list(plan.get('dialogue', []))
        else: ids = [x for x in (dialogue or '').split(',') if x]; plan = next((p for p in (man.get('page_plan') or []) if p['page'] == page_id), None)
        need(len(ids) == len(set(ids)) and len(ids) <= 40, 'PAGE_DIALOGUE_SELECTION_INVALID'); need(all(i in idx for i in ids), 'PAGE_DIALOGUE_NOT_IN_APPOINTED_STORY')
    prov = comp = None
    if work_order:  # the working art the HUMAN accepted (ART-016): an image work order for exactly this new page
        from . import work_orders as wo
        need(art is None and art_asset is None, 'GIVE_EITHER_ART_OR_ART_ASSET_OR_WORK_ORDER')
        st = wo.Orders(w); o, ev, acc = st.human_accepted(work_order, (wo.FROM_DIRECTION,)); eff = acc.get('effect') or {}
        need(page_id == o['scope'].get('new_page'), f"WORK_ORDER_IS_FOR_ANOTHER_PAGE: {work_order} drew book page {o['scope'].get('book_page')} as {o['scope'].get('new_page')}")
        need(isinstance(eff.get('artwork_candidate'), dict), f'WORK_ORDER_HAS_NO_ARTWORK: {work_order}'); art_asset = eff['artwork_candidate']['path']
        if o['source'].get('composition'):
            comp = st.human_accepted(o['source']['composition'], (wo.COMPOSITION,))[2]['effect']['composition']
            need(comp.get('book_page') == o['scope'].get('book_page'), f"COMPOSITION_IS_FOR_ANOTHER_PAGE: {o['source']['composition']}")
        evf = st.rec(work_order) / 'events' / f"{acc['n']:04d}.json"
        prov = {'work_order': work_order, 'operation': o['operation'], 'order_sha256': o['order_sha256'], 'accepted_event': {'path': evf.relative_to(w.root).as_posix(), 'sha256': sha(evf.read_bytes())},
                'book_page': o['scope']['book_page'], 'preparation_sha256': o['source'].get('preparation_sha256'), 'composition': o['source'].get('composition'),
                'note': 'Working art the HUMAN accepted in the Studio (its work order and acceptance event); not SELECTED, not FINAL.'}
    need((art is None) != (art_asset is None), 'GIVE_EITHER_ART_OR_ART_ASSET')
    if art: data, fmt, size = read_image(art); a = store_image(w, data, fmt, 'art', art)
    else:
        p = w.path(art_asset, 'artwork asset'); need(p.is_file(), 'ART_ASSET_MISSING'); data, fmt, size = read_image(p); upright(data); a = {'path': art_asset, 'sha256': sha(data)}
        need(Path(art_asset).name.startswith(a['sha256']), 'ART_ASSET_NAME_NOT_CONTENT_ADDRESSED')
    if prov:
        need(a['sha256'] == eff['artwork_candidate']['sha256'], f'WORK_ORDER_ARTWORK_CHANGED: the artwork {work_order} accepted is not in its place')
        prov['panels_from'] = 'GIVEN' if panels else 'APPROVED_COMPOSITION' if comp else 'WHOLE_ARTWORK'
        if comp and not panels: panels = _scaled(comp, size)
    boxes = _panels(panels, size); amap = {}
    for part in (assign or '').split(','):
        if part:
            k, _, v = part.partition('='); need(k in ids and v in boxes, 'ASSIGN_INVALID: use DIALOGUE_ID=P2'); amap[k] = v
    font = w.config['lettering']['font']; style = w.config['lettering']['style']
    from fontTools.ttLib import TTFont
    import uharfbuzz as hb
    from sandwich_lettering import editing
    font_path = w.path(font['path'])
    ttf = TTFont(font_path); cmap = ttf.getBestCmap(); upm = ttf['head'].unitsPerEm
    corpus = ''.join(r['text'] for r in parsed_script_rows) if parsed_script_rows is not None else ''.join(idx[i]['text'] for i in ids)
    missing = sorted({ch for ch in corpus if ord(ch) not in cmap and ch not in '\n'}); need(not missing, 'FONT_MISSING_GLYPHS: ' + ''.join(missing)[:40])
    style_doc = ws.read_json(w.path(style['path']))
    text_size_pt = float((style_doc.get('recommended_text_size') or {}).get('value_pt', 9.0))
    pad_pt = float(style_doc.get('recommended_padding_pt', 3.8))
    hb_font = hb.Font(hb.Face(font_path.read_bytes())); hb_font.scale = (upm, upm); hb.ot_font_set_funcs(hb_font)
    def _measure_pt(txt):
        best = 0.0
        for ln in (txt.splitlines() or [txt]):
            buf = hb.Buffer(); buf.add_str(ln); buf.guess_segment_properties(); hb.shape(hb_font, buf)
            best = max(best, sum(p.x_advance for p in buf.glyph_positions) * text_size_pt / upm)
        return best
    W_, H_ = size; ax, ay, aw, ah = PAGE_FORMAT['art_rect_bleed_pt']; s = min(aw / W_, ah / H_); ox = ax + (aw - W_ * s) / 2; oy = ay + (ah - H_ * s) / 2
    reg = {'schema': 'SANDWICH_PAGE_REGISTRATION/v0.1', 'status': 'USER_ARTWORK', 'currentness': 'CURRENT_AT_CREATION', 'source': a, 'source_dimensions': [W_, H_],
           'art_rect_bleed_pt': [round(ox, 4), round(oy, 4), round(W_ * s, 4), round(H_ * s, 4)],
           'source_to_trim_pt': {'mode': 'UNIFORM_CONTAIN_NO_STRETCH', 'scale': [s, s], 'translation': [round(ox, 4), round(oy, 4)], 'crop': None, 'aspect_correction': 1},
           'production': {'trim_pt': PAGE_FORMAT['trim_pt'], 'bleed_pt': PAGE_FORMAT['bleed_pt'], 'dpi': PAGE_FORMAT['dpi'], 'format': PAGE_FORMAT['id']},
           'panels': {k: {'source_bounds': b, 'dimensions_pt': [b[2] * s, b[3] * s], 'origin_bleed_pt': [ox + b[0] * s, oy + b[1] * s]} for k, b in boxes.items()}}
    if prov: reg['provenance'] = prov
    regions, balloons, entries, src_entries = [], [], [], []
    per_panel = {}
    if parsed_script_rows is not None:
        for n, row in enumerate(parsed_script_rows, 1):
            panel = f"P{row['panel']}"
            need(panel in boxes, f'SCRIPT_PANEL_NOT_IN_PAGE: {panel}')
            per_panel.setdefault(panel, []).append((n, {'id': f'S{n}', 'speaker': row['speaker'], 'text': row['text'], 'from_script': True}))
        foreign = not_in_script(root, script_document, source_doc_prov['version_id'], [{'entry_id': f"{page_id}_P{r['panel']}_B{n}", 'panel': r['panel'], 'speaker': r['speaker'], 'text': r['text']} for n, r in enumerate(parsed_script_rows, 1)])
        strange = {x['entry_id'] for x in foreign}; source_doc_prov['entries_not_in_script'] = [x['entry_id'] for x in foreign]
    else:
        for n, did in enumerate(ids, 1):
            d = idx[did]; panel = amap.get(did, 'P1'); per_panel.setdefault(panel, []).append((n, d))
    for panel, items in per_panel.items():
        pw, ph = reg['panels'][panel]['dimensions_pt']; speakers = list(dict.fromkeys(d['speaker'] for _, d in items if d['speaker']))
        for k, sp in enumerate(speakers):  # placeholder speaker targets, spread along the lower part of the panel
            bw = min(30.0, pw / (len(speakers) + 1)); cx = pw * (k + 1) / (len(speakers) + 1)
            sp_key = re.sub(r'[^A-Za-z0-9_]', '_', sp)
            regions.append({'id': f'{panel}_{sp_key}_TARGET', 'panel': panel, 'kind': 'SPEAKER_TARGET', 'bbox_pt': [round(cx - bw / 2, 4), round(ph * .62, 4), round(bw, 4), round(min(30.0, ph * .2), 4)],
                            'authority': 'DEFAULT_PLACEHOLDER_NOT_REVIEWED'})
        for j, (n, d) in enumerate(items):
            width = editing.default_width_pt(_measure_pt(d['text']), pw, pad_pt); x = 8 + (j % 2) * max(0.0, min(pw - width - 16, pw / 2)); y = 8 + (j // 2) * 46.0
            bid = f'{page_id}_{panel}_B{n}'
            if d.get('from_script'):
                who = d['speaker']; sp_key = re.sub(r'[^A-Za-z0-9_]', '_', who) if who else None
                tgt_id = f'{panel}_{sp_key}_TARGET' if sp_key else None
                bstyle = 'CAPTION' if not who else 'NORMAL'
                entries.append({'entry_id': bid, 'panel': int(panel[1:]), 'reading_order': n, 'speaker': who, 'text': d['text']})
                src_entries.append({'entry_id': bid, **({} if bid in strange else {'script_document': script_document}), 'speaker': who, 'text': d['text']})
            else:
                who = chars[d['speaker']]['name']; tgt_id = f'{panel}_{d["speaker"]}_TARGET'.replace('-', '_'); bstyle = 'NORMAL'
                entries.append({'entry_id': bid, 'panel': int(panel[1:]), 'reading_order': n, 'speaker': who, 'text': d['text']})
                src_entries.append({'entry_id': bid, 'story_dialogue_id': d['id'], 'speaker_id': d['speaker'], 'text': d['text']})
            balloons.append({'id': bid, 'panel': panel, 'speaker': who, 'text': d['text'], 'order': n, 'target_id': tgt_id,
                             'origin_micropt': [round(x * 1e6), round(min(y, max(8.0, ph - 40)) * 1e6)], 'width_micropt': round(width * 1e6), 'tail_tip_micropt': None, 'body_scale_ppm': 1000000,
                             'locks': {'position': False, 'width': False, 'tail_tip': False, 'tail_attachment': False, 'body_scale': False}, 'protected_properties': [],
                             'provenance': {'position': 'DEFAULT_PLACEMENT', 'width': 'DEFAULT_PLACEMENT', 'tail_tip': 'AUTO', 'dialogue': 'STORY_SOURCE' if not d.get('from_script') else 'NOT_IN_SCRIPT' if bid in strange else 'SCENE_SCRIPT', 'auto_eligible': True},
                             'expressive': {'balloon_style': bstyle, 'spans': [], 'text_sha256': sha(d['text'].encode())}})
    page = w.root / 'pages' / page_id
    try:
        if page.is_dir() and not (page / 'draft' / 'head.json').exists() and not (page / 'exports').exists(): safe_files.move(page, page.with_name(f'.incomplete-{page_id}-{time.time_ns()}'))  # an interrupted page creation; kept aside
    except OSError as ex: raise AuthoringError('PAGE_NOT_CREATED: the folder of an earlier attempt is still in use, so this attempt did not start. Nothing was changed and your work is safe. ' + problems.explain(ex)) from None
    need(not page.exists(), 'PAGE_FOLDER_EXISTS: a folder for this page is already there but the project does not use it. Nothing was changed; choose another page id.')
    try:
        with safe_files.folder(page.parent): page.mkdir()
    except OSError as ex: raise AuthoringError('PAGE_NOT_CREATED: its folder could not be made. Nothing was changed and your work is safe. ' + problems.explain(ex)) from None
    try:
        out = _write_page(w, page, page_id, title, cur, ids, idx, a, reg, regions, balloons, entries, src_entries, font, style, corpus, python, source_document=source_doc_prov)
        try: hints = unplaced_text(w, page_id, plan)
        except Exception: hints = []  # a hint never turns a page that was made into an error
        return dict(out, **({'not_in_script': foreign} if parsed_script_rows is not None else {}), dialogue_placed=[{'balloon': b['id'], 'panel': b['panel'], 'speaker': b['speaker'], 'text': b['text'][:80]} for b in balloons],
                    not_placed={'found': hints, 'note': ('Only spoken dialogue from the story becomes balloons. These lines describe text that is not placed '
                                'on the page (a caption, narration, sound effect or sign): add it in the artwork, or as a balloon in the lettering editor.') if hints else
                                'Only spoken dialogue from the story becomes balloons. Nothing in the page plan or the page direction suggests a caption or other text for this page.'})
    except BaseException as ex:  # the page counts from the last step on, and only then
        try: there = page_id in json.loads((w.root / 'sandwich-project.json').read_bytes().decode('utf-8'))['pages']
        except (OSError, ValueError, KeyError, TypeError): raise AuthoringError('PAGE_STATE_UNKNOWN: creating the page was interrupted and the project file cannot be read now. Your earlier work is safe. Close programs that use the project, run status and look whether the page is there before you try again.') from None
        if there: raise  # it was committed: never take a page away
        import shutil
        shutil.rmtree(page, ignore_errors=True)
        if isinstance(ex, (OSError, project_init.InitError, AuthoringError, subprocess.TimeoutExpired)):
            why = 'the lettering fonts could not be checked in time.' if isinstance(ex, subprocess.TimeoutExpired) else problems.explain(ex)
            raise AuthoringError(('PAGE_NOT_CREATED: the page was not added. Your work is safe and unchanged. Solve this, then create the page again: ' + why)[:560]) from None
        raise


CHECK = 'TEMPORARY_PAGE_CHECK.txt'


def copy_file(src, dst):
    import shutil
    try: shutil.copyfile(src, dst)
    except OSError as ex:
        if ex.filename is None: ex.filename = str(src)  # a part of it is locked: Windows does not name the file
        raise


def copy_folder(src, dst, skip=lambda name: False):
    """Copy ordinary files. The first file that cannot be read is the error, under its own name."""
    dst.mkdir(parents=True, exist_ok=True)
    for x in sorted(Path(src).iterdir()):
        if skip(x.name): continue
        need(not safe_files.is_link(x), 'LINK_REFUSED: ' + x.name + ' is a link')
        copy_folder(x, dst / x.name) if x.is_dir() else copy_file(x, dst / x.name)


def qualify(w, page_id, config, python=None):
    """The lettering font check of one page, made in a separate copy of what it needs, so that the project only ever
    receives a whole result. `config` is the project as it will be with this page. Returns the bytes of the result."""
    import shutil
    cache = w.path('cache', 'cache'); cache.mkdir(exist_ok=True)
    for x in cache.glob('page-check-*'):  # left by a check that was ended; only a folder that says itself that it is one
        try: mine = not safe_files.is_link(x) and (x / CHECK).read_text(encoding='utf-8') == x.name
        except (OSError, ValueError): mine = False
        if mine: shutil.rmtree(x, ignore_errors=True)
    with safe_files.work_folder(cache, 'page-check-') as t:
        t = Path(t); (t / CHECK).write_text(t.name, encoding='utf-8')
        for rel in ('sources/lettering', Path(config['lettering']['font']['path']).parent.as_posix(), Path(config['lettering']['style']['path']).parent.as_posix(), 'sources/story'):
            if (w.root / rel).is_dir(): copy_folder(w.path(rel), t / rel)
        src = w.root / 'pages' / page_id; copy_folder(src, t / 'pages' / page_id, lambda n: n in ('draft', 'exports', RECEIPT) or n.startswith('BOLD_FACE_QUALIFICATION.'))
        art = json.loads((src / 'INITIAL_STATE.json').read_bytes())['registration']['source']['path']; (t / art).parent.mkdir(parents=True, exist_ok=True); copy_file(w.path(art), t / art)
        for d in ws.DIRS: (t / d).mkdir(exist_ok=True)
        project_init.write(t / 'sandwich-project.json', dict(config, pages={page_id: config['pages'][page_id]}))
        r = subprocess.run([python or sys.executable, '-m', 'sandwich_lettering.qualify_faces', '--project', str(t), '--page', page_id], cwd=str(ws.PRODUCT_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
        need(r.returncode == 0, 'FACE_QUALIFICATION_FAILED: ' + ((r.stderr or '').strip().splitlines() or ['?'])[-1][:200])
        out = (t / 'pages' / page_id / RECEIPT).read_bytes(); need(json.loads(out)['page'] == page_id, 'FACE_QUALIFICATION_FAILED: no result'); return out


def complete_fonts(w):
    """Under the writer lock: pages that earlier versions left without a whole font check result (an interrupted page
    creation) get it now, so bold and italic work. Pages that have one are never touched."""
    done, failed = [], []
    for p in w.page_ids():
        f = w.root / 'pages' / p / RECEIPT
        try:
            if f.is_file():
                try:
                    r = json.loads(f.read_bytes().decode('utf-8'))
                    if isinstance(r, dict) and isinstance(r.get('faces'), dict): continue
                except (ValueError, RecursionError): pass
            elif os.path.lexists(f): continue
            out = qualify(w, p, w.config)
            if f.exists(): safe_files.move(f, f.with_name(f'BOLD_FACE_QUALIFICATION.damaged-{time.time_ns()}.json'))
            draft_store.durable(f, out); done.append(p)
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as ex: failed.append({'page': p, 'why': problems.explain(ex)[:200]})
    return done, failed


def _write_page(w, page, page_id, title, cur, ids, idx, a, reg, regions, balloons, entries, src_entries, font, style, corpus, python, source_document=None):
    binding_obj = {'schema': 'SANDWICH_DIALOGUE_BINDING/v0.1', 'page': page_id, 'entries': entries,
                   'story_source': {'version_id': cur['version_id'] if cur else None, 'entries': src_entries}}
    if source_document: binding_obj['source_document'] = source_document
    project_init.write(page / 'DIALOGUE_BINDING.json', binding_obj)
    fonts_rel = Path(font['path']).parent.as_posix(); q_rel = f'sources/lettering/FONT_TEST_QUALIFICATION_{page_id}.json'
    project_init.write(w.root / q_rel, [{'font_sha256': font['sha256'], 'status': 'QUALIFIED_FOR_TEST_USE', 'scope': 'GLYPH_COVERAGE_OF_PAGE_DIALOGUE_ONLY', 'corpus_sha256': sha(corpus.encode())}])
    project_init.write(page / 'FONT_SOURCE_BINDING.json', {'scope': 'PROJECT_FONTS', 'qualified_regular_evidence': q_rel,
                       'manifests': [{'path': fonts_rel + '/PROVENANCE.json', 'sha256': ws.sha(w.root / fonts_rel / 'PROVENANCE.json')}]})
    project_init.write(page / 'INITIAL_STATE.json', {'schema': 'HUMAN_EXPRESSIVE_LETTERING_PLAN/v0.1-RESEARCH', 'page': page_id, 'status': 'TEST_ONLY', 'registration': reg,
                       'registration_hash': ws.digest(reg), 'style': style, 'font': font, 'font_pt': json.loads(w.path(style['path']).read_text(encoding='utf-8'))['recommended_text_size']['value_pt'],
                       'padding_pt': json.loads(w.path(style['path']).read_text(encoding='utf-8'))['recommended_padding_pt'],
                       'expressive_overrides': {'font_family': {}, 'font_size_micropt': {}}, 'regions': regions, 'bubble_connections': {}, 'balloons': balloons})
    order = max([p['order'] for p in w.config['pages'].values()] + [0]) + 1
    w.config['pages'][page_id] = {'workspace': 'pages/' + page_id, 'title': title, 'order': order, 'story_beat': ', '.join(dict.fromkeys(idx[i]['scene'] for i in ids)) if ids else (source_document['document'] if source_document else ''),
                                  'masters': [], 'story_source': {'version_id': cur['version_id'] if cur else None, 'dialogue': ids},
                                  **({'source_document': source_document} if source_document else {})}
    draft_store.durable(page / RECEIPT, qualify(w, page_id, w.config, python))
    _save(w)  # the page counts from here on, with everything it needs
    return {'page': page_id, 'artwork': a, 'balloons': len(balloons), 'story_version': cur['version_id'] if cur else None, **({'source_document': source_document} if source_document else {}), 'placement': 'DEFAULT_PLACEMENT (arrange in the editor)'}
