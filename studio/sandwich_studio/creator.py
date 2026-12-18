"""Creator tools (WP02, WP07, WP08 P1: WRT-006, WRT-011, WRT-012, CAN-012, ORG-008, APR-013, HIS-003, ORG-003).
See docs/CREATOR-TOOLS.md.

- story.dashboard: the appointed story's scenes, the scripts, and the book page by page (its page map row, its project
  page with the draft revision and stage), each page with a way to continue editing it.
- ideas.add / ideas.show: a working-ideas log, a NOTE document (WORKING_IDEAS) to which every idea is a new version. It
  is never appointed and directs nothing.
- document.impact: what appointing a version would change: pages whose dialogue no longer matches (scripts), book pages
  whose page map row or direction section changes, and the open work orders that would go stale.
- project.index: the current sources of truth in one place.
- page.checkpoint / page.timeline: a named checkpoint of a page (its exact draft revision, its SELECTED version and
  approval record, its FINAL record), written once and chained; and one timeline of everything recorded for a page.
- The reader: the pages in book order, each with the picture that says most (SELECTED, else the latest saved preview,
  else the artwork).
Only ideas.add and page.checkpoint write, and neither decides anything."""
import calendar, json, time, urllib.parse
from sandwich_lettering import safe_files
from . import documents as dm, import_contract as ic, workspace as ws

need = ic.need
IDEAS = 'WORKING_IDEAS'
CHECKPOINT = 'SANDWICH_PAGE_CHECKPOINT/v1'


def _story(w):
    from . import story as story_mod
    if not (w.root / 'sources/story/proposals').is_dir(): return None
    return story_mod.Store(w.root).current()


def dashboard(w):
    from . import preflight
    problems = []
    try: cur = _story(w)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex: cur = None; problems.append('STORY_UNREADABLE: ' + ic.said(ex)[:160])
    m = cur['version']['manifest'] if cur else None; s = dm.Store(w.root); scripts = []
    for doc in s.ids():
        try:
            d = s.document(doc)
            if d['type'] != 'SCENE_SCRIPT': continue
            c = s.current(doc); v = s.version(doc, c['version_id']) if c else None
            scripts.append({'document': doc, 'title': d['title'], 'current': v and v['label'], 'by': c and c['by'], 'versions': len(s.versions(doc))})
        except (OSError, ValueError, KeyError, TypeError) as ex: scripts.append({'document': doc, 'problem': ic.said(ex)[:160]})
    st = preflight.state(w); rows, _ = preflight._map_rows(w); book = []
    st['pages'] = st['pages'] + [{'book_page': None, 'page': p, 'in_project': True, 'stage': 'LETTERING', 'approval': None} for p in st['pages_without_book_number']]
    for e in st['pages']:
        r = (rows or {}).get(e['book_page']) or {}; page = e['page'] if e['in_project'] else None; rev = None
        if page:
            try: h = ws.read_json(w.page_dir(page) / 'draft' / 'head.json'); rev = h['revision']
            except (OSError, ValueError, KeyError): rev = None
        book.append({'book_page': e['book_page'], 'scene': r.get('scene'), 'panels': r.get('panels'), 'script_version': r.get('script_version'), 'page': page, 'reserved': e.get('reserved'),
                     'stage': e['stage'], 'approval': e.get('approval'), 'draft_revision': rev, 'continue': {'operation': 'open the lettering editor', 'page': page} if page else None})
    scenes = [{'id': sc['id'], 'order': sc['order'], 'title': sc['title'], 'dialogue': len(sc.get('dialogue', [])), 'speakers': sorted({d['speaker'] for d in sc.get('dialogue', [])}),
               'book_pages': [b['book_page'] for b in book if b['scene'] and b['scene'].endswith(sc['id'])]} for sc in sorted((m or {}).get('scenes', []), key=lambda x: x['order'])]
    try: recent = ideas(w)['entries'][-5:]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex: recent = []; problems.append('IDEAS_UNREADABLE: ' + ic.said(ex)[:160])
    return {'story': {'title': m['project_title'], 'version_id': cur['version_id']} if m else None, 'scenes': scenes, 'scripts': scripts, 'book': book, 'ideas': recent, 'problems': problems,
            'note': 'Read now from the appointed story, the documents and the pages. Continue editing opens the page in the lettering editor.'}


# ---- working ideas ---------------------------------------------------------------------------------------------------
def ideas(w):
    s = dm.Store(w.root)
    if IDEAS not in s.ids(): return {'document': IDEAS, 'text': '', 'entries': [], 'versions': 0}
    vs = s.versions(IDEAS); t = dm.text_of(vs[-1]['data'], vs[-1]['version_id']) if vs else ''
    return {'document': IDEAS, 'text': t, 'entries': [l[2:] for l in t.splitlines() if l.startswith('- ')], 'versions': len(vs),
            'note': 'Working ideas: a note, never appointed; it directs nothing.'}


def add_idea(root, text, author):
    from . import authoring
    need(isinstance(text, str) and 0 < len(text.strip()) <= 2000 and text.strip().isprintable(), 'IDEA_INVALID: one line, up to 2000 characters')
    w = authoring.open_project(root); s = dm.Store(w.root)
    if IDEAS not in s.ids(): s.create(IDEAS, 'NOTE', 'Working ideas', actor=author)
    vs = s.versions(IDEAS); before = dm.text_of(vs[-1]['data'], vs[-1]['version_id']) if vs else '# Working ideas\n\nNot authoritative: ideas to come back to. Nothing here is decided.\n\n'
    line = f"- {time.strftime('%Y-%m-%d')} {text.strip()}\n"; data = (before if before.endswith('\n') else before + '\n') + line
    taken = {x['label'] for x in vs}; label = next(str(k) for k in range(len(vs) + 1, len(vs) + 10000) if str(k) not in taken)
    v = s.add_version(IDEAS, data.encode('utf-8'), label, author, base_version=vs[-1]['version_id'] if vs else None, source={'kind': 'IDEA'}, file_name='IDEAS.md')
    return {'document': IDEAS, 'version_id': v['version_id'], 'idea': text.strip()}


# ---- change impact ---------------------------------------------------------------------------------------------------
def impact(w, doc, vid):
    """What appointing `vid` of `doc` would change. Reads only."""
    from . import production, work_orders as wo
    s = dm.Store(w.root); d = s.document(doc); v = s.version(doc, vid); cur = s.current(doc); out = {'document': doc, 'type': d['type'], 'version_id': vid, 'label': v['label'], 'base_current': cur and cur['version_id']}
    new = dm.text_of(v['data'], vid); old = dm.text_of(s.version(doc, cur['version_id'])['data'], cur['version_id']) if cur else None
    orders = [x for x in wo.Orders(w).list()['work_orders'] if x['state'] in ('PREPARED', 'REVIEWED', 'AUTHORIZED', 'EXECUTING', 'RESULT_READY', 'VALIDATED')]
    changed_pages = set()
    if d['type'] == 'SCENE_SCRIPT': out['pages_whose_dialogue_would_change'] = dm.consequences(w.root, doc, vid)['pages_that_would_change']
    elif d['type'] == 'PAGE_MAP':
        try: a = {r['page']: r for r in dm.page_map(new)['pages']}
        except ValueError as ex: a = {}; out['problem'] = ic.said(ex)[:200]
        b = {r['page']: r for r in dm.page_map(old)['pages']} if old else {}
        changed_pages = {n for n in set(a) | set(b) if a.get(n) != b.get(n)}; out['book_pages_changed'] = sorted(changed_pages)
    elif d['type'] == 'PAGE_DIRECTION':
        try: a = production.layout(new)
        except ValueError as ex: a = {'pages': {}, 'common': '', 'scenes': {}}; out['problem'] = ic.said(ex)[:200]
        b = production.layout(old) if old else {'pages': {}, 'common': None, 'scenes': {}}
        changed_pages = {n for n in set(a['pages']) | set(b['pages']) if a['pages'].get(n) != b['pages'].get(n) or a['scenes'].get(n) != b['scenes'].get(n)} | (set(a['pages']) if a['common'] != b['common'] else set())
        out['book_pages_changed'] = sorted(changed_pages)
    pack_pages = set()
    if d['type'] == 'PAGE_DIRECTION': pack_pages = set(a['pages']) | set(b['pages'])  # the pack's version is part of the preparation of each page it directs
    stale = []
    for x in orders:
        o = x['order']; bp = o['scope'].get('book_page')
        if (bp is not None and (d['type'] == 'PAGE_MAP' or bp in pack_pages)) or (d['type'] == 'CANON' and d.get('category') == 'VISUAL' and 'style_authority' in o['source']): stale.append({'id': o['id'], 'operation': o['operation'], 'state': x['state']})
    out['open_work_orders_that_would_go_stale'] = stale
    out['note'] = 'Read only. Appointing is the HUMAN decision DOCUMENT_APPOINT; earlier versions are kept.'
    return out


# ---- the index of current sources -------------------------------------------------------------------------------------
def index(w):
    from . import canon, numbering, preflight
    cur = _story(w); s = dm.Store(w.root); docs = {}
    for doc in s.ids():
        try:
            d = s.document(doc); c = s.current(doc); docs.setdefault(d['type'], []).append({'document': doc, 'title': d['title'], 'category': d.get('category'), 'current': c and s.version(doc, c['version_id'])['label'], 'by': c and c['by']})
        except (OSError, ValueError, KeyError, TypeError) as ex: docs.setdefault('UNREADABLE', []).append({'document': doc, 'problem': ic.said(ex)[:160]})
    try: ms = w.masters()['masters']
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex: ms = []; docs.setdefault('UNREADABLE', []).append({'document': 'MASTERS', 'problem': ic.said(ex)[:160]})
    kinds = {}
    for m in ms: kinds[m.get('kind', 'CHARACTER')] = kinds.get(m.get('kind', 'CHARACTER'), 0) + 1
    st = preflight.state(w); e = numbering.current(w)
    return {'story': cur and {'version_id': cur['version_id'], 'title': cur['version']['manifest']['project_title']}, 'documents': docs, 'style_authority': canon.style_authority(w),
            'page_map': st['page_map'] or st['page_map_note'], 'numbering': e and {'epoch': e['n']}, 'library': kinds, 'pages': len(w.page_ids()), 'stages': st['stages'],
            'note': 'The current sources of truth, read now. CURRENT by HUMAN_DECISION is appointed in the Studio; IMPORTED_LABEL is what an import said.'}


# ---- checkpoints and the page timeline -------------------------------------------------------------------------------
def checkpoints(w, page):
    d = w.root / 'reviews' / 'checkpoints' / page; out, prev = [], None
    for q in (d.parent.parent, d.parent, d): need(not safe_files.is_link(q), 'CHECKPOINTS_LINK_REFUSED')
    for n, p in enumerate(sorted(q for q in d.iterdir() if q.name.endswith('.json')) if d.is_dir() else [], 1):
        need(p.name == f'{n:04d}.json' and not safe_files.is_link(p), f'CHECKPOINTS_DAMAGED: {page} {p.name}'); data = p.read_bytes()
        try: c = json.loads(data)
        except ValueError: c = None
        need(isinstance(c, dict) and c.get('schema') == CHECKPOINT and c.get('n') == n and c.get('previous') == prev and c.get('page') == page, f'CHECKPOINTS_DAMAGED: {page} {p.name}')
        prev = ic.sha(data); out.append(dict(c, checkpoint_sha256=prev))
    return out


def checkpoint(root, page, label, actor):
    """A named reference to exactly where the page stands. It approves, flattens and changes nothing."""
    from . import authoring
    from .approvals import Approvals
    ic.text(label, 'label', 120); w = authoring.open_project(root); d = w.page_dir(page); hp = d / 'draft' / 'head.json'; need(hp.is_file(), 'PAGE_HAS_NO_DRAFT_YET: open it once first')
    h = ws.read_json(hp); a = Approvals(w); st = a.status(page); fin = a.final_status(page); cps = checkpoints(w, page); n = len(cps) + 1
    c = {'schema': CHECKPOINT, 'n': n, 'previous': cps[-1]['checkpoint_sha256'] if cps else None, 'page': page, 'label': label, 'draft': {'state_hash': h['hash'], 'revision': h['revision']},
         'artwork_sha256': w.current_source(page)['sha256'], 'selected': {'status': st['status'], 'version_id': st.get('version_id'), 'approval_hash': st.get('hash')},
         'final': {'status': fin['status'], 'final_hash': fin.get('hash')}, 'made_by': actor, 'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
         'note': 'A reference, not an approval: nothing was flattened, selected or made final.'}
    dest = w.root / 'reviews' / 'checkpoints' / page / f'{n:04d}.json'; need(not dest.exists(), 'CHECKPOINT_BUSY'); safe_files.put(dest, (json.dumps(c, indent=1, sort_keys=True) + '\n').encode('utf-8'))
    return c


def timeline(w, page):
    """Everything recorded for a page, newest first: draft revisions, review versions, SELECTED and FINAL records,
    checkpoints, runs and work orders."""
    from . import runs as runs_mod, work_orders as wo
    from .approvals import Approvals
    a = Approvals(w); items = []
    def add(kind, at, what, **k): items.append({'kind': kind, 'at': at, 'what': what, **k})
    w.page_dir(page)
    def each(kind, f):  # one record that cannot be read is shown as such; the others stay
        try: f()
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex: add('PROBLEM', None, f'{kind}: ' + ic.said(ex)[:160])
    def drafts():
        for k, e in enumerate(w.history(page)[-200:]):
            op = e.get('operation'); add('DRAFT_REVISION', e.get('timestamp'), (op.get('operation') if isinstance(op, dict) else op) or 'edit', revision=e.get('base_revision') + 1 if isinstance(e.get('base_revision'), int) else None, actor=(e.get('provenance') or {}).get('actor') if isinstance(e.get('provenance'), dict) else e.get('actor'))
    each('DRAFT_HISTORY', drafts)
    each('REVIEW_VERSIONS', lambda: [add('REVIEW_VERSION', v.get('created_utc') or v.get('prepared_utc'), f"review version {v['version_id'][:12]}", version_id=v['version_id'], image=f"/page/{page}/version/{v['version_id']}/REVIEW.png") for v in a.versions(page)])
    each('SELECTED_RECORDS', lambda: [add('SELECTED_RECORD', e.get('time_utc'), e.get('status'), version_id=e.get('version_id')) for e in a.history(page)])
    each('FINAL_RECORDS', lambda: [add('FINAL_RECORD', e.get('time_utc'), e.get('status'), version_id=e.get('version_id')) for e in a.final_history(page)])
    each('CHECKPOINTS', lambda: [add('CHECKPOINT', c['created_utc'], c['label'], revision=c['draft']['revision'], selected=c['selected']['status']) for c in checkpoints(w, page)])
    each('RUNS', lambda: [add('RUN', None, f"run {r.get('label')} ({r.get('attempts')} attempts)", run=r['run_id']) for r in runs_mod.Runs(w).list(page)['runs']])
    each('WORK_ORDERS', lambda: [add('WORK_ORDER', x['order']['created_at'], f"{x['order']['operation']} {x['state']}", id=x['order']['id']) for x in wo.Orders(w).list()['work_orders'] if page in (x['order']['scope'].get('page'), x['order']['scope'].get('new_page'))])
    def key(i):
        t = i['at']
        if isinstance(t, (int, float)): return t
        if isinstance(t, str):
            for f in ('%Y-%m-%dT%H:%M:%SZ', '%Y-%m-%dT%H:%M:%S%z'):
                try:
                    import datetime; return datetime.datetime.strptime(t, f).timestamp() if f.endswith('%z') else calendar.timegm(time.strptime(t, f))
                except ValueError: continue
        return 0
    return {'page': page, 'items': sorted(items, key=key, reverse=True), 'note': 'Read now from the records of the page. Nothing here is a decision.'}


# ---- the reader ------------------------------------------------------------------------------------------------------
def reader(w):
    from . import numbering
    from .approvals import Approvals
    a = Approvals(w); nums = numbering.numbers(w); out = []
    for p in sorted(w.page_ids(), key=lambda p: (nums.get(p) is None, nums.get(p) or 0, w.config['pages'][p]['order'])):
        e = {'page': p, 'book_page': nums.get(p), 'title': w.config['pages'][p]['title']}
        try:
            h = a.head(p)
            if h['status'] == 'HUMAN_REVIEW_APPROVED' and h['version_id']: e.update(image=f"/page/{p}/version/{h['version_id']}/REVIEW.png", shows='SELECTED')
            else:
                pg = w.page(p); saved = [r for r in pg['saved_revisions'] if r['verified']]
                if saved: e.update(image=f"/page/{p}/export/{saved[-1]['state_hash']}/REVIEW.png", shows=f"saved preview, revision {saved[-1]['head_revision']}")
                else: e.update(image='/asset?path=' + urllib.parse.quote(w.current_source(p)['path'], safe=''), shows='artwork, no lettering saved yet')
        except (OSError, ValueError, KeyError, TypeError) as ex: e['problem'] = ic.said(ex)[:160]  # one page never hides the others
        out.append(e)
    return {'pages': out, 'note': 'The book in its order: each page as SELECTED, else its latest saved preview, else its artwork.'}


# ---- combined page revision & source review (issue #79) --------------------------------------------------------------
def combined_review(w, a, page_id):
    """Read-only combined view of a page's current/proposed preview, affected source document diffs, and Inbox
    decision dependencies. Never combines or blurs separate authority decisions."""
    from . import decisions as dec_mod, numbering
    pg = w.page(page_id)
    nums = numbering.numbers(w)
    hd = pg['lettering']['head']
    pdir = w.page_dir(page_id)
    state = w._snapshot(pdir, hd['hash']) if hd else ws.read_json(pdir / 'INITIAL_STATE.json')
    ap_head = a.head(page_id)
    saved = [r for r in pg['saved_revisions'] if r['verified']]
    selected = {'version_id': ap_head['version_id'], 'image': f"/page/{page_id}/version/{ap_head['version_id']}/REVIEW.png"} if ap_head.get('status') == 'HUMAN_REVIEW_APPROVED' and ap_head.get('version_id') else None
    latest_preview = {'state_hash': saved[-1]['state_hash'], 'revision': saved[-1]['head_revision'], 'image': f"/page/{page_id}/export/{saved[-1]['state_hash']}/REVIEW.png"} if saved else None
    dialogue = [{'id': b['id'], 'panel': b['panel'], 'order': b['order'], 'speaker': b['speaker'], 'text': b['text']} for b in state.get('balloons', [])]
    s = dm.Store(w.root)
    docs = []
    for doc_id in s.ids():
        try:
            d = s.document(doc_id)
            if d['type'] not in ('SCENE_SCRIPT', 'PAGE_MAP', 'PAGE_DIRECTION'): continue
            cur = s.current(doc_id)
            vs = s.versions(doc_id)
            latest = vs[-1] if vs else None
            cur_id = cur['version_id'] if cur else None
            latest_id = latest['version_id'] if latest else None
            has_cand = bool(latest_id and latest_id != cur_id)
            diff_out = s.diff(doc_id, cur_id, latest_id) if (has_cand and cur_id) else None
            imp = impact(w, doc_id, latest_id) if has_cand else None
            docs.append({
                'document': doc_id, 'type': d['type'], 'title': d['title'],
                'current_version': cur_id, 'latest_version': latest_id,
                'has_unappointed_candidate': has_cand,
                'diff': diff_out, 'impact': imp,
            })
        except (OSError, ValueError, KeyError, TypeError) as ex:
            docs.append({'document': doc_id, 'problem': ic.said(ex)[:160]})
    D = dec_mod.Decisions(w, a)
    all_reqs = D.list()
    by_id = {x['request']['id']: x for x in all_reqs}
    doc_ids = {d['document'] for d in docs}
    related = []
    direct_ids = set()
    for x in all_reqs:
        if x['state'] != 'OPEN': continue
        r = x['request']; f = r['facts']
        if f.get('page') == page_id or f.get('document') in doc_ids:
            direct_ids.add(r['id'])
    for x in all_reqs:
        if x['state'] != 'OPEN': continue
        r = x['request']; f = r['facts']; dep_id = r.get('depends_on')
        if r['id'] in direct_ids or (dep_id and dep_id in direct_ids):
            dep = by_id.get(dep_id) if dep_id else None
            dep_state = dep['state'] if dep else None
            related.append({
                'id': r['id'], 'kind': r['kind'], 'question': r['question'],
                'subject': dec_mod.subject(r),
                'depends_on': dep_id, 'prerequisite_state': dep_state,
                'blocked_by_prerequisite': bool(dep_id and dep_state != 'CONFIRMED'),
            })
    return {
        'page': page_id, 'book_page': nums.get(page_id), 'title': w.config['pages'][page_id]['title'],
        'selected': selected, 'latest_preview': latest_preview,
        'draft_head': hd, 'has_dialogue_revision': bool(state.get('panel_dialogue_revision')),
        'dialogue': dialogue, 'source_documents': docs, 'open_decisions': related,
        'note': 'Read only. Each authority decision stays separate in the Inbox: approving a page never approves a source document version.',
    }


def propose_script_from_page(w, a, page_id, doc_id, label=None, source_version='CURRENT', actor='HUMAN'):
    """Create a candidate SCENE_SCRIPT document version from the exact wording on a page (SELECTED or CURRENT draft).
    Preserves provenance; NEVER auto-appoints the new document version."""
    need(source_version in ('CURRENT', 'SELECTED'), 'SOURCE_VERSION_INVALID: use CURRENT or SELECTED')
    s = dm.Store(w.root)
    d = s.document(doc_id)
    need(d['type'] == 'SCENE_SCRIPT', 'DOCUMENT_NOT_SCENE_SCRIPT')
    pdir = w.page_dir(page_id)
    if source_version == 'SELECTED':
        h = a.head(page_id)
        need(h.get('status') == 'HUMAN_REVIEW_APPROVED' and h.get('version_id'), 'PAGE_NOT_SELECTED')
        ver, _ = a.version(page_id, h['version_id'])
        state_hash = ver['identity']['state_hash']
        rev_num = ver['editor_revision']
        state = w._snapshot(pdir, state_hash)
    else:
        hd = w.page(page_id)['lettering']['head']
        need(hd is not None, 'NO_LETTERING_DRAFT')
        state_hash = hd['hash']; rev_num = hd['revision']
        state = w._snapshot(pdir, state_hash)
    by_panel = {}
    for b in sorted(state.get('balloons', []), key=lambda x: (int(str(x['panel']).lstrip('P') or 0), x.get('order', 0))):
        by_panel.setdefault(b['panel'], []).append(b)
    lines = [f"# {w.config['pages'][page_id]['title']} ({page_id})", '']
    for panel, bs in by_panel.items():
        pnum = str(panel).lstrip('P')
        lines.append(f'Panel {pnum}')
        for b in bs:
            sp = (b.get('speaker') or '').strip()
            lines.append(f"{sp}: {b['text']}" if sp else f"CAPTION: {b['text']}")
        lines.append('')
    text = '\n'.join(lines).rstrip() + '\n'
    cur = s.current(doc_id)
    vs = s.versions(doc_id)
    lbl = label or f'from-{page_id}-r{rev_num}-v{len(vs) + 1}'
    v = s.add_version(
        doc_id, text.encode('utf-8'), lbl, actor,
        base_version=cur['version_id'] if cur else None,
        source={'kind': 'PAGE_WORDING_PROPOSAL', 'page': page_id, 'source_version': source_version, 'state_hash': state_hash, 'revision': rev_num},
        file_name=f'{page_id}_script_proposal.md',
    )
    return {
        'document': doc_id, 'version_id': v['version_id'], 'label': v['label'], 'appointed': False,
        'provenance': {'page': page_id, 'source_version': source_version, 'state_hash': state_hash, 'revision': rev_num},
        'note': 'Candidate script version created with page provenance. Not appointed: confirm DOCUMENT_APPOINT separately in the Inbox.',
    }
