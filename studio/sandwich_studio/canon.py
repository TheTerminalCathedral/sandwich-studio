"""CANON checks (WP03, P1: CAN-002..009, CAN-011). See docs/CANON.md.

Read only, and advice: nothing here decides, appoints or changes a page.

- canon.status (CAN-002, CAN-003): every CANON document by category with its CURRENT version (appointed by the HUMAN,
  or only an imported label), its candidates (versions added after the CURRENT one, not appointed) and its superseded
  versions (before it). A document without a CURRENT version has only candidates.
- canon.sweep (CAN-004..007, CAN-011): per scene and per page, who is there and whether the library has them:
  - a speaker of the page's dialogue (by the story's speaker id, else by name) that is no entry of the library, or
    that is not in the page's visible cast;
  - a visible cast entry without an approved or selected identity (characters), without a usable member (groups) or
    without a reference file (locations, props), or only with rejected files;
  - a scene whose speakers the library does not have.
- The visible cast of a page is set with page.set_cast (CAN-006): a new project revision, the earlier cast recorded.
- The style authority (CAN-008) is the one CANON document of category VISUAL whose CURRENT version the HUMAN appointed;
  image work orders get it as a read-only input, bound by hash (work_orders.py).
- Related sources (CAN-009) link a library entry to a bounded section of a document version (library.py)."""
import re
from . import documents as dm, workspace as ws, import_contract as ic

need = ic.need
MAX_SECTION = 16 * 1024


def status(w):
    s = dm.Store(w.root); cats = {}
    for doc in s.ids():
        try:
            m = s.document(doc)
            if m['type'] != 'CANON': continue
            vs = s.versions(doc); cur = s.current(doc); ids = [v['version_id'] for v in vs]; k = ids.index(cur['version_id']) if cur and cur['version_id'] in ids else None
            brief = lambda v: {'version_id': v['version_id'], 'label': v['label'], 'created_utc': v.get('created_utc')}
            e = {'document': doc, 'title': m['title'], 'current': cur and {**brief(vs[k]), 'by': cur['by']} if k is not None else None,
                 'candidates': [brief(v) for v in (vs[k + 1:] if k is not None else vs)], 'superseded': [brief(v) for v in (vs[:k] if k is not None else [])]}
        except (OSError, ValueError, KeyError, TypeError) as ex: e = {'document': doc, 'problem': ic.said(ex)[:200]}; m = {'category': None}  # one damaged document never hides the others
        cats.setdefault(m.get('category') or 'UNCATEGORIZED', []).append(e)
    return {'categories': cats, 'style_authority': style_authority(w), 'note': 'Candidates are versions after the CURRENT one, not appointed; superseded ones came before it. Appointing is a HUMAN decision (DOCUMENT_APPOINT).'}


def style_authority(w):
    """{document, version_id, label, path, content_sha256} of the one appointed CANON VISUAL document, or a note why none."""
    s = dm.Store(w.root); found, unverified = [], []
    for doc in s.ids():
        try:
            m = s.document(doc)
        except (OSError, ValueError, KeyError, TypeError): unverified.append(doc); continue  # its category cannot be read: it may be a style
        try:
            if m['type'] != 'CANON' or m.get('category') != 'VISUAL': continue
            c = s.current(doc)
            if c and c['by'] == 'HUMAN_DECISION':
                v = s.version(doc, c['version_id']); found.append({'document': doc, 'title': m['title'], 'version_id': c['version_id'], 'label': v['label'], 'content_sha256': v['content_sha256'],
                                                                   'path': f"{dm.BASE}/{doc}/versions/{c['version_id']}/{v['file']}"})
        except (OSError, ValueError, KeyError, TypeError): unverified.append(doc); continue
    if unverified: return {'none': 'STYLE_AUTHORITY_UNVERIFIED: ' + ', '.join(unverified) + ' cannot be read; no style is chosen past it'}  # fail closed: withholds a style, blocks no work
    if len(found) == 1: return found[0]
    return {'none': 'STYLE_AUTHORITY_NOT_APPOINTED' if not found else 'STYLE_AUTHORITY_AMBIGUOUS: ' + ', '.join(f['document'] for f in found) + ' are all appointed VISUAL CANON documents; none is chosen'}


def _speakers(w, page, story):
    """[(speaker id or None, name)] of the page's dialogue."""
    rec = w.config['pages'][page]; src = rec.get('story_source') or {}; ids = src.get('dialogue') or []
    if story and ids:
        idx = {d['id']: d['speaker'] for sc in story['scenes'] for d in sc.get('dialogue', [])}; names = {c['id']: c['name'] for c in story['characters']}
        return [(idx[i], names.get(idx[i], idx[i])) for i in ids if i in idx]
    d = w.page_dir(page); st = ws.read_json(d / 'INITIAL_STATE.json'); return [(None, b['speaker']) for b in st['balloons']]


def sweep(w, pages=None):
    from . import story as story_mod
    try: lib = {m['id']: m for m in w.masters()['masters']}
    except (OSError, ValueError, KeyError, TypeError) as ex: return {'pages': {}, 'scenes': [], 'findings': 0, 'problem': 'LIBRARY_UNREADABLE: ' + ic.said(ex)[:200]}
    by_name = {}
    for m in lib.values(): by_name.setdefault(m['name'].strip().lower(), []).append(m['id'])
    try: cur = story_mod.Store(w.root).current() if (w.root / 'sources/story/proposals').is_dir() else None
    except (OSError, ValueError, KeyError, TypeError): cur = None  # the pages are still swept by speaker name
    story = cur['version']['manifest'] if cur else None
    def resolve(sid, name):
        if sid and sid.replace('-', '_') in lib: return sid.replace('-', '_')
        hits = by_name.get((name or '').strip().lower(), []); return hits[0] if len(hits) == 1 else None
    def usable(mid, seen=()):
        m = lib[mid]; files = [a for a in m['assets'] if a.get('current', True) and a.get('effective_status') != 'REJECTED']; strong = [a for a in files if a.get('effective_status') in ('SELECTED', 'APPROVED')]
        kind = m.get('kind', 'CHARACTER')
        if kind == 'GROUP': return [f'GROUP_MEMBER_NOT_READY: {x}: {y}' for x in m.get('members', []) if x not in seen for y in usable(x, seen + (mid,))]
        if kind == 'CHARACTER':
            ident = [a for a in strong if a.get('role') == 'IDENTITY']
            return [] if ident else ['ONLY_REJECTED_FILES' if m['assets'] and not files else 'NO_APPROVED_IDENTITY']
        return [] if files else ['ONLY_REJECTED_FILES' if m['assets'] else 'NO_REFERENCE_FILE']
    ids = w.page_ids() if not pages else [p.strip() for p in pages.split(',') if p.strip()]
    out = {}
    for p in ids:
        f = []
        try:
            w.page_dir(p); cast = list(w.config['pages'][p].get('masters') or [])
            for sid, name in _speakers(w, p, story):
                mid = resolve(sid, name)
                if mid is None: f.append({'level': 'WARNING', 'code': 'SPEAKER_NOT_IN_LIBRARY', 'speaker': name})
                elif mid not in cast and not any(lib[c].get('kind') == 'GROUP' and mid in lib[c].get('members', []) for c in cast if c in lib): f.append({'level': 'WARNING', 'code': 'SPEAKER_NOT_IN_VISIBLE_CAST', 'speaker': name, 'entity': mid})
            for mid in cast:
                for why in usable(mid): f.append({'level': 'WARNING', 'code': 'CAST_NOT_READY', 'entity': mid, 'kind': lib[mid].get('kind', 'CHARACTER'), 'why': why})
            out[p] = {'visible_cast': cast, 'findings': [dict(x) for x in {tuple(sorted(x.items())): x for x in f}.values()]}
        except (OSError, ValueError, KeyError, TypeError) as ex: out[p] = {'problem': ic.said(ex)[:200]}  # one page never hides the others
    scenes = []
    for sc in (story or {}).get('scenes', []) if not pages else []:
        missing = sorted({d['speaker'] for d in sc.get('dialogue', []) if resolve(d['speaker'], None) is None})
        if missing: scenes.append({'scene': sc['id'], 'title': sc['title'], 'code': 'SCENE_SPEAKER_NOT_IN_LIBRARY', 'speakers': missing})
    return {'pages': out, 'scenes': scenes, 'findings': sum(len(v.get('findings', [])) for v in out.values()) + len(scenes),
            'note': 'Advice, read now from the story, the pages and the library. Nothing is changed; the HUMAN decides who is on a page.'}


def set_cast(root, page, masters):
    """The visible cast of a page: library ids. A new project revision; the earlier cast is in the answer."""
    from . import authoring, project_init
    w = authoring.open_project(root); w.page_dir(page); lib = {m['id'] for m in w.masters()['masters']}
    ids = [x.strip() for x in (masters or '').split(',') if x.strip()]; need(len(ids) == len(set(ids)) and len(ids) <= 40, 'CAST_INVALID: each entry once, at most 40')
    for x in ids: need(x in lib, 'CAST_UNKNOWN: ' + x)
    before = list(w.config['pages'][page].get('masters') or []); w.config['pages'][page]['masters'] = ids; project_init.save_config(w.root, w.config)
    return {'page': page, 'visible_cast': ids, 'before': before}


def section(text, heading):
    """The section of a Markdown text under exactly this heading, to the next heading of the same or a higher level."""
    lines = text.splitlines(keepends=True); hd = re.compile(r'^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$'); fence = None; heads = []
    for i, l in enumerate(lines):  # headings outside fenced code only
        f = re.match(r'^ {0,3}(`{3,}|~{3,})', l)
        if fence:
            if f and f.group(1)[0] == fence[0] and len(f.group(1)) >= len(fence): fence = None
            continue
        if f: fence = f.group(1); continue
        m = hd.match(l.rstrip('\n'))
        if m: heads.append((i, len(m.group(1)), m.group(2).strip()))
    for i, lv, t in heads:
        if t == heading.strip():
            end = next((k for k, l2, _ in heads if k > i and l2 <= lv), len(lines)); return ''.join(lines[i:end])
    return None
