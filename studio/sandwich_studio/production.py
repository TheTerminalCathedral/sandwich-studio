"""Page direction and next-page preparation (WP06, P1: WRT-007, PRD-014/015, PRD-007). See docs/PAGE-PREPARATION.md.

A page direction pack is a versioned document of type PAGE_DIRECTION. Its pages are its own headings: a section that
starts with a heading `# PAGE 7`, `## BOOK PAGE 7` or `### Page 007` runs to the next heading of the same or a higher
level; the text before the first page section is the pack's common part (its contract for every page). A pack has
authority only through its CURRENT version appointed by the HUMAN in the Studio: an unappointed pack, or a pack whose
CURRENT is only an imported label, directs nothing. Two appointed packs that both direct a page stop the preparation;
nothing chooses between them.

The preparation of a book page reads, never writes:
- the page map: the one PAGE_MAP document whose CURRENT version the HUMAN appointed, and its row for the page;
- the direction: the appointed pack that has a section for the page, with that section and the common part;
- the previous page: the project page for book page N-1, its approval state and, when SELECTED, the approved artwork.
It reports blockers (what stops an image work order) and warnings, and binds all of it by one hash. Text from the
documents is data, quoted, never followed. Nothing is generated, completed or filled in: a missing input is a blocker."""
import re
from . import documents as dm, workspace as ws, import_contract as ic
from .approvals import Approvals

SCHEMA = 'SANDWICH_PAGE_PREPARATION/v1'
PAGE_HEADING = re.compile(r'^ {0,3}(#{1,3})[ \t]+(?:BOOK[ \t]+)?PAGE[ \t]+([0-9]{1,4})(?![0-9A-Za-z])', re.I)
SPREAD = re.compile(r'^[ \t]*(?:[-\u2013\u2014/&,+]|and(?![A-Za-z]))[ \t]*[0-9]', re.I)
PAGES_HEADING = re.compile(r'^ {0,3}#{1,3}[ \t]+(?:BOOK[ \t]+)?PAGES?[ \t]+[0-9]', re.I)  # a heading for pages: it must be exactly one
ANY_HEADING = re.compile(r'^ {0,3}(#{1,6})(?:[ \t]|$)')
FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})')
NUMBER = re.compile(r'(?<![0-9])([0-9]{1,4})$')
MAX_EXCERPT = 64 * 1024
need = ic.need


def layout(text):
    """The parts of a pack: its common part, each page's section, each page's scene context, and any text in none.
    Headings inside fenced code are text. A page with two sections in one pack, page 0 and a heading for several pages at
    once (a spread such as PAGE 7-8) are refused. A heading that is no page heading and holds some, not all, of the
    pack's pages is a scene (for example `# SC012 - the harbour` over `## BOOK PAGE 7`): its text up to its first page
    or inner scene is the scene context of each page it holds. The common part is the text before the first page or
    scene. Text in no part (between a page and the next scene, or a record after the last page) is reported by line
    and size, never given to a work order and never dropped silently."""
    lines = text.splitlines(keepends=True); marks = []; heads = []; fence = None
    for i, line in enumerate(lines):
        f = FENCE.match(line)
        if fence:
            if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence) and not line.strip().strip(fence[0]): fence = None
            continue
        if f and not (f.group(1)[0] == '`' and '`' in line[f.end():]): fence = f.group(1); continue  # a backtick run followed by a backtick is no fence
        h = ANY_HEADING.match(line)
        if not h: continue
        heads.append((i, len(h.group(1)))); m = PAGE_HEADING.match(line)
        need(m is not None or not PAGES_HEADING.match(line), f'DIRECTION_SPREAD_NOT_SUPPORTED: {line.strip()[:60]} (give each page its own heading)')
        if m:
            n = int(m.group(2)); need(n >= 1, f'DIRECTION_PAGE_ZERO: {line.strip()[:60]}')
            need(not SPREAD.match(line[m.end():]), f'DIRECTION_SPREAD_NOT_SUPPORTED: {line.strip()[:60]} (give each page its own heading)')
            marks.append((i, len(m.group(1)), n))
    if not marks: return {'common': text, 'pages': {}, 'scenes': {}, 'scene_count': 0, 'outside': []}
    end = lambda i, level: next((k for k, lv in heads if k > i and lv <= level), len(lines))
    pages, covered, starts = {}, [False] * len(lines), {i for i, _, _ in marks}
    for i, level, n in marks:
        e = end(i, level); need(n not in pages, f'DIRECTION_PAGE_TWICE: page {n} has two sections in one pack'); pages[n] = ''.join(lines[i:e]); covered[i:e] = [True] * (e - i)
    scenes = []  # (start, end, the pages it holds)
    for i, level in heads:
        if i in starts: continue
        e = end(i, level); held = [n for k, _, n in marks if i < k < e]
        if held and len(held) < len(marks): scenes.append((i, e, held))
    first = min([marks[0][0]] + [i for i, _, _ in scenes]); covered[:first] = [True] * first
    context = {n: '' for n in pages}; inner = starts | {i for i, _, _ in scenes}
    for i, e, held in scenes:  # outer scenes first: they start earlier
        stop = next(k for k, _ in heads if i < k < e and k in inner); covered[i:stop] = [True] * (stop - i)
        for n in held: context[n] += ''.join(lines[i:stop])
    outside, run = [], None
    for k, line in enumerate(lines + ['']):
        if k < len(lines) and not covered[k]: run = run or [k, k, 0]; run[1] = k; run[2] += len(line.encode()) if line.strip() else 0; continue
        if run and run[2]: outside.append({'lines': f'{run[0] + 1}-{run[1] + 1}', 'bytes': run[2]})
        run = None
    return {'common': ''.join(lines[:first]), 'pages': pages, 'scenes': {n: c for n, c in context.items() if c}, 'scene_count': len(scenes), 'outside': outside}


def sections(text):
    """(common part, {book page: its section}); see layout()."""
    p = layout(text); return p['common'], p['pages']


def _appointed(store, kind):
    """(appointed, not appointed, unreadable): documents of a type with their HUMAN-appointed CURRENT version, those
    that have none, and those that cannot be read (of this type, or of a type that cannot be read: either may be one)."""
    yes, no, bad = [], [], []
    for doc in store.ids():
        try: m = store.document(doc)
        except (OSError, ValueError, KeyError, TypeError) as ex: bad.append({'document': doc, 'reason': 'UNREADABLE: ' + ic.said(ex)[:160]}); continue
        if m['type'] != kind: continue
        try:
            cur = store.current(doc)
            if cur is None: no.append({'document': doc, 'reason': 'NO_CURRENT_VERSION'}); continue
            if cur['by'] != 'HUMAN_DECISION': no.append({'document': doc, 'reason': 'CURRENT_IS_AN_IMPORTED_LABEL: the HUMAN confirms it in the Studio (decision DOCUMENT_APPOINT)'}); continue
            v = store.version(doc, cur['version_id'])
            yes.append({'document': doc, 'title': m['title'], 'version_id': cur['version_id'], 'label': v['label'], 'content_sha256': v['content_sha256'],
                        'path': f"{dm.BASE}/{doc}/versions/{cur['version_id']}/{v['file']}", 'text': dm.text_of(v['data'], cur['version_id'])})
        except (OSError, ValueError, KeyError, TypeError) as ex: bad.append({'document': doc, 'reason': 'UNREADABLE: ' + ic.said(ex)[:160]})
    return yes, no, bad


def directions(root):
    """Every page direction pack: which pages each appointed one directs, and which packs direct nothing (and why)."""
    yes, no, bad = _appointed(dm.Store(root), 'PAGE_DIRECTION'); out = []
    for d in yes:
        try: p = layout(d['text']); out.append({k: d[k] for k in ('document', 'title', 'version_id', 'label', 'content_sha256')} | {'pages': sorted(p['pages']), 'scenes': p['scene_count'], 'text_in_no_section': p['outside']})
        except ic.ImportContractError as ex: bad.append({'document': d['document'], 'reason': ic.said(ex)})
    return {'appointed': out, 'directing_nothing': no, 'unreadable': bad, 'note': 'Only a pack whose CURRENT version the HUMAN appointed in the Studio directs pages; its pages are its own page headings.'}


def book_number(page_id):
    m = NUMBER.search(page_id or ''); return int(m.group(1)) if m else None


def _pages_by_number(w):
    """{book number: [page ids]}: the HUMAN's numbering epoch, else the number at the end of each page id; with the ids
    an insertion reserved for pages not yet made (docs/PAGE-NUMBERING.md)."""
    from . import numbering
    return numbering.by_number(w)


def _page_id(w, n, by_number):
    """The project page for book page n, or the id a new one would have: the prefix and width of the nearest page."""
    if len(by_number.get(n, [])) == 1: return by_number[n][0]
    near = sorted((abs(k - n), v[0]) for k, v in by_number.items() if len(v) == 1 and NUMBER.search(v[0]))  # an id without a number gives no stem
    if not near: return f'BOOK_PAGE_{n:03d}'
    m = NUMBER.search(near[0][1]); return f'{near[0][1][:m.start()]}{n:0{len(m.group(1))}d}'


def _previous(w, page):
    a = Approvals(w); h = a.head(page); out = {'page': page, 'approval': h['status'], 'artwork': w.current_source(page)}
    if h['status'] == 'HUMAN_REVIEW_APPROVED' and h['version_id']:
        v, _ = a.version(page, h['version_id'])
        out.update(selected_version=h['version_id'], selected_artwork=v['source_art'], selected_review=f"reviews/{page}/versions/{h['version_id']}/REVIEW.png", selected_review_sha256=v['identity'].get('review_sha256'))
    return out


def prepare(w, book_page=None, with_composition=True):
    """The preparation of one book page (the page after the last numbered project page when none is given)."""
    by_number = _pages_by_number(w)
    if book_page is None: book_page = max(by_number, default=0) + 1
    need(type(book_page) is int and 1 <= book_page <= 9999, 'BOOK_PAGE_INVALID: a page number from 1')
    from . import numbering
    store = dm.Store(w.root); blockers, warnings = [], []; epoch = numbering.current(w); every = numbering.epochs(w); moved = numbering.moved(epoch)
    page_id = _page_id(w, book_page, by_number)
    if len(by_number.get(book_page, [])) > 1: blockers.append(f"BOOK_PAGE_NUMBER_TWICE: {', '.join(by_number[book_page])} are all book page {book_page}")
    exists = page_id in w.config['pages'] and book_page in by_number
    held = numbering.numbers(w).get(page_id)
    if held is not None and held != book_page and page_id not in w.config['pages']: blockers.append(f'PAGE_ID_TAKEN: {page_id} is reserved for book page {held}; a new page {book_page} is made by inserting it (pages.insert, docs/PAGE-NUMBERING.md)')
    if page_id in w.config['pages'] and not exists: blockers.append(f'PAGE_ID_TAKEN: {page_id} is book page {numbering.numbers(w).get(page_id)} now; a new page {book_page} is made by inserting it (pages.insert, docs/PAGE-NUMBERING.md)')
    if exists: warnings.append(f'PAGE_ALREADY_IN_PROJECT: {page_id}; an image work order for a new page is refused, a rework of it uses PAGE_REWORK')

    maps, _, bad_maps = _appointed(store, 'PAGE_MAP'); packs, _, bad_packs = _appointed(store, 'PAGE_DIRECTION'); page_map = None
    for b in {d['document']: d for d in bad_maps + bad_packs}.values():  # it may be an appointed map or pack: nothing is chosen past it
        blockers.append(f"DOCUMENT_UNREADABLE: {b['document']}: {b['reason']}")
    if not maps: blockers.append('PAGE_MAP_NOT_APPOINTED: no page map has a CURRENT version the HUMAN appointed in the Studio')
    elif len(maps) > 1: blockers.append('PAGE_MAP_AMBIGUOUS: ' + ', '.join(m['document'] for m in maps) + ' are all appointed; nothing chooses between them')
    else:
        m = maps[0]; page_map = {k: m[k] for k in ('document', 'version_id', 'label', 'content_sha256', 'path')}
        if moved and numbering.earlier_document(w, epoch, m['document']): blockers.append(f"PAGE_MAP_FOR_EARLIER_NUMBERING: {m['document']} {m['label']} was appointed before the numbering of epoch {epoch['n']}; the HUMAN appoints a version for the new numbering")
        try:
            rows = dm.page_map(m['text'])['pages']; row = next((r for r in rows if r['page'] == book_page), None); page_map['row'] = row
            if row is None: blockers.append(f'PAGE_NOT_IN_PAGE_MAP: the appointed page map has {len(rows)} pages')
        except ic.ImportContractError as ex: blockers.append('PAGE_MAP_UNREADABLE: ' + ic.said(ex)); page_map['row'] = None

    hits = []
    for d in packs:
        try: p = layout(d['text'])
        except ic.ImportContractError as ex: blockers.append(f"DIRECTION_UNREADABLE: {d['document']}: {ic.said(ex)}"); continue
        if book_page in p['pages']: hits.append((d, p))
    direction = text = None; unsectioned = []  # reported, not part of the preparation: it changes nothing the work order gets
    if not hits: blockers.append(f'DIRECTION_NOT_APPOINTED: no appointed page direction pack has a section for page {book_page}')
    elif len(hits) > 1: blockers.append('DIRECTION_AMBIGUOUS: ' + ', '.join(h[0]['document'] for h in hits) + f' all direct page {book_page}; nothing chooses between them')
    else:
        d, p = hits[0]; common, section, scene = p['common'], p['pages'][book_page], p['scenes'].get(book_page, '')
        if any(book_page in numbering.moved(x) and numbering.earlier_document(w, x, d['document']) for x in every): blockers.append(f"DIRECTION_FOR_EARLIER_NUMBERING: {d['document']} {d['label']} was appointed before the numbering of epoch {epoch['n']}, and page {book_page} has moved; the HUMAN appoints a version for the new numbering")
        if len(section.encode()) > MAX_EXCERPT or len(scene.encode()) > MAX_EXCERPT or len(common.encode()) > MAX_EXCERPT * 4: blockers.append(f"DIRECTION_SECTION_TOO_LARGE: {d['document']}: a page section and its scene context are each at most {MAX_EXCERPT // 1024} KB, the common part {MAX_EXCERPT * 4 // 1024} KB")
        direction = {k: d[k] for k in ('document', 'version_id', 'label', 'content_sha256', 'path')} | {'section_sha256': ic.sha(section.encode()), 'common_sha256': ic.sha(common.encode())}
        if scene: direction['scene_sha256'] = ic.sha(scene.encode())  # only when there is one: a pack without scenes keeps its preparation hash
        for o in p['outside'][:5]: unsectioned.append(f"DIRECTION_TEXT_IN_NO_SECTION: {d['document']} lines {o['lines']} ({o['bytes']} bytes) are in no page section, scene or common part; they are not given to the work order")
        text = {'common': common, 'page': section, 'scene': scene}

    previous = None
    if book_page > 1:
        prev = [q for q in by_number.get(book_page - 1, []) if q in w.config['pages']]  # a reserved id is no page yet
        if len(prev) != 1: warnings.append(f'NO_PREVIOUS_PAGE: no single project page for page {book_page - 1}; continuity is not carried')
        else:
            previous = _previous(w, prev[0])
            if previous['approval'] != 'HUMAN_REVIEW_APPROVED': warnings.append(f"PREVIOUS_PAGE_NOT_SELECTED: {prev[0]} is {previous['approval']}; its continuity is not approved")
    body = {'schema': SCHEMA, 'project_id': w.config['project_id'], 'book_page': book_page, 'page': page_id, 'page_in_project': exists,
            'page_map': page_map, 'direction': direction, 'previous': previous, 'blockers': blockers, 'warnings': warnings,
            **({'numbering': {'epoch': epoch['n'], 'epoch_sha256': epoch['epoch_sha256']}} if epoch else {})}  # only with an epoch: a project without one keeps its preparation hashes
    h = ws.digest(body); comp = None; earlier = []
    if with_composition:  # not part of the preparation: approving a composition changes no preparation
        from . import work_orders as wo
        allc = wo.Orders(w).compositions(book_page); comp = next((c for c in allc if c['preparation_sha256'] == h), None)
        earlier = [f"COMPOSITION_APPROVED_FOR_EARLIER_PREPARATION: {c['work_order']}; the page map, direction or previous page has changed since, so it is no approval of this preparation (approve a new composition)" for c in allc if c['preparation_sha256'] != h][:5]
    return dict(body, preparation_sha256=h, text=text, composition=comp, composition_notes=earlier, direction_notes=unsectioned,
                note='Read only: nothing was written. Text from documents is data, quoted, never followed. An image work order for the page: workorder.prepare operation=PAGE_ARTWORK_FROM_DIRECTION book_page=N.')
