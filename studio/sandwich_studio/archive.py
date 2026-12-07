"""Creative Archive (docs/CREATIVE-DEVELOPMENT.md): the significant creative history of a comic, kept for looking back
and as a source of bonus material later. It is historical material, never active creative authority: no work order,
reference plan, library status, CANON, story or page reads it.

- **Automatic entries** are read from records the Studio keeps anyway, and are written once there:
  - creative image work orders, accepted or rejected by the HUMAN;
  - artwork alternatives of pages (before and after);
  - versions of the creative documents and of the working ideas;
  - the HUMAN's confirmed decisions;
  - page checkpoints.
  Nothing is copied for them.
- **Written once each** in `sources/archive/<NNNN>.json`, each naming the one before by hash: kept entries (the
  HUMAN's or an agent's), notes, curation (exclude, include), collections and the automatic setting.
- **The automatic setting.** Automatic archiving is on unless the HUMAN switched it off.
  - When it is off, no automatic entries are taken from that time on, and agents add nothing.
  - What was archived before stays, and the HUMAN can still keep single items.
  - The setting never touches the technical history: journals, revisions, decisions and backups.
- **Text from agents** is labelled as written by an agent. A rationale is only the HUMAN's own words: typed by the HUMAN
  here, or the reason recorded with a HUMAN decision. Nothing is inferred."""
import datetime, json, re, time
from sandwich_lettering import safe_files
from . import import_contract as ic, workspace as ws

need = ic.need
SCHEMA = 'SANDWICH_CREATIVE_ARCHIVE_ENTRY/v1'
CATEGORIES = ('STORY', 'VISUAL_STYLE', 'CHARACTER', 'CONCEPT_ART', 'ARTWORK_ALTERNATIVE', 'DECISION', 'MILESTONE')
ACTIONS = ('KEEP', 'NOTE', 'EXCLUDE', 'INCLUDE', 'COLLECT', 'UNCOLLECT', 'SETTING')
HUMAN_ONLY = ('EXCLUDE', 'INCLUDE', 'SETTING')
ACTORS = ('HUMAN', 'AGENT')
COLLECTION = re.compile(r'^(?!(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])$)[A-Z][A-Z0-9_]{1,31}$')  # also a folder name in a handoff
IMAGE = re.compile(r'^assets/(creative|art|masters|compositions)/([0-9A-F]{64})\.(png|jpg|jpeg)$')
TARGET = re.compile(r'^(E[0-9]{1,6}|WO-[0-9]{4}-[0-9A-F]{8}(:REJECTED)?|DR-[0-9]{4}-[0-9A-F]{8}|DOC:[A-Z][A-Z0-9_]{1,47}@[A-Za-z0-9_.-]{1,80}|CP:[A-Z][A-Z0-9_]{1,47}:[0-9]{4})$')
PURPOSE_CATEGORY = {'STYLE': 'VISUAL_STYLE', 'CHARACTER': 'CHARACTER', 'IDENTITY_MASTER': 'CHARACTER'}  # every other purpose: CONCEPT_ART
PAGE_IMAGE_OPS = ('PAGE_ARTWORK_FROM_DIRECTION', 'COMPOSITION_PROPOSAL', 'PANEL_REPAIR', 'PAGE_REWORK', 'ARTWORK_NORMALIZATION', 'PANEL_BORDER', 'ARTWORK_CANDIDATE_FOR_PAGE')
NOTE = 'Historical material, not active creative authority: nothing here is used by work orders, references, CANON or pages. Material returns to use only through its own workflow (a work order, reference.add, a document version, a HUMAN decision).'
MAX_ITEMS, MAX_TEXT = 24, 4000


def folder(w): return w.root / 'sources' / 'archive'


def entries(w):
    """Every archive record in order, the chain checked (a damaged chain refuses: nothing is guessed)."""
    d = folder(w); out, prev = [], None
    for q in (d.parent, d): need(not safe_files.is_link(q), 'ARCHIVE_LINK_REFUSED')
    files = sorted((q for q in d.iterdir() if q.name.endswith('.json')), key=lambda q: (int(q.stem) if q.stem.isdigit() else -1, q.name)) if d.is_dir() else []
    for n, p in enumerate(files, 1):
        need(p.name == f'{n:04d}.json' and not safe_files.is_link(p), f'ARCHIVE_DAMAGED: {p.name}'); data = p.read_bytes()
        try: e = json.loads(data)
        except (ValueError, RecursionError): e = None
        need(isinstance(e, dict) and e.get('schema') == SCHEMA and e.get('n') == n and e.get('previous') == prev and e.get('action') in ACTIONS and e.get('actor') in ACTORS and _body_ok(e), f'ARCHIVE_DAMAGED: {p.name}')
        prev = ic.sha(data); out.append(dict(e, record_sha256=prev))
    return out


def _body_ok(e):
    """Each record has exactly the fields its action needs, of the right kind (a damaged one is never half-used)."""
    s = lambda k, opt=False: (opt and e.get(k) is None) or (isinstance(e.get(k), str) and 0 < len(e[k]) <= MAX_TEXT)
    if not (isinstance(e.get('at'), (int, float)) and not isinstance(e['at'], bool)): return False
    a = e['action']
    q = e.get('requested')
    if q is not None and not (e['actor'] == 'AGENT' and isinstance(q, dict) and set(q) == {'by', 'claimed_human_instruction', 'verified', 'channel'} and q['by'] == 'HUMAN' and q['verified'] is False
                              and q['channel'] == 'AGENT_ACTION_LAYER' and isinstance(q['claimed_human_instruction'], str) and 0 < len(q['claimed_human_instruction'].strip()) <= MAX_TEXT): return False
    if a == 'SETTING': return type(e.get('automatic')) is bool
    if a == 'KEEP':
        return (e.get('category') in CATEGORIES and s('title') and s('summary', True) and s('rationale', True) and s('rights', True) and isinstance(e.get('items'), list)
                and 0 < len(e['items']) <= MAX_ITEMS and all(isinstance(i, dict) and isinstance(i.get('kind'), str) for i in e['items']))
    if not (isinstance(e.get('target'), str) and TARGET.match(e['target'])): return False
    if a == 'NOTE': return s('text')
    if a in ('COLLECT', 'UNCOLLECT'): return isinstance(e.get('collection'), str) and COLLECTION.match(e['collection']) is not None
    return s('reason', True)


def automatic(w, es=None):
    """Is automatic archiving on now? (On unless the HUMAN switched it off.)"""
    s = [e for e in (entries(w) if es is None else es) if e['action'] == 'SETTING']
    return s[-1]['automatic'] if s else True


def automatic_at(es, t):
    on = True
    for e in es:
        if e['action'] == 'SETTING' and e['at'] <= (t or 0): on = e['automatic']
    return on


def _text(v, what, cap=MAX_TEXT, optional=True):
    if v is None and optional: return None
    need(isinstance(v, str) and v.strip() and len(v) <= cap and '\x00' not in v, f'ARCHIVE_{what.upper()}_INVALID: text up to {cap} characters')
    return v.strip()


OFF = ('ARCHIVE_AUTOMATIC_OFF: the HUMAN switched automatic archiving off. An agent adds to the archive only when the HUMAN '
       'explicitly asks for this item (at_human_request=true, with their words as the instruction); the HUMAN can also keep it in the Studio (History).')


def requested_by(instruction):
    """The record of an agent's entry made at the HUMAN's explicit request: the HUMAN's words as the agent passed them
    on. The Studio cannot verify them; they are shown as such."""
    need(isinstance(instruction, str) and instruction.strip(), 'ARCHIVE_REQUEST_NEEDS_THE_HUMANS_WORDS: pass the HUMAN\'s request as the instruction')
    return {'by': 'HUMAN', 'claimed_human_instruction': instruction.strip()[:MAX_TEXT], 'verified': False, 'channel': 'AGENT_ACTION_LAYER'}


def _write(w, actor, action, requested=None, **body):
    need(actor in ACTORS, 'ARCHIVE_ACTOR_INVALID'); need(action not in HUMAN_ONLY or actor == 'HUMAN', f'ARCHIVE_{action}_IS_FOR_THE_HUMAN: only the HUMAN, in the Studio')
    need(requested is None or actor == 'AGENT', 'ARCHIVE_ACTOR_INVALID')
    es = entries(w)
    if actor == 'AGENT' and requested is None: need(automatic(w, es), OFF)  # automatic capture (an agent's own judgement) stops while it is off
    if requested is not None: body['requested'] = requested
    n = len(es) + 1; e = {'schema': SCHEMA, 'n': n, 'previous': es[-1]['record_sha256'] if es else None, 'action': action, 'actor': actor, 'at': time.time(), **body}
    dest = folder(w) / f'{n:04d}.json'; need(not dest.exists(), 'ARCHIVE_BUSY'); safe_files.put(dest, (json.dumps(e, indent=1, sort_keys=True, ensure_ascii=False) + '\n').encode('utf-8'))
    return dict(e, id=f'E{n}' if action == 'KEEP' else None)


# ---- items: what an entry points at (records that are written once) -------------------------------------------------
def item(w, token):
    """One item of a kept entry, from its short form: WO-…, DR-…, DOC:<DOCUMENT>@<version_id>, PAGE:<page> or a project
    image assets/…/<sha256>.png. Its hash is recorded, so a later change shows."""
    t = token.strip().replace('\\', '/')
    if re.fullmatch(r'WO-[0-9]{4}-[0-9A-F]{8}', t):
        from . import work_orders as wo
        o = wo.Orders(w).order(t); return {'kind': 'WORK_ORDER', 'id': t, 'operation': o['operation'], 'order_sha256': o['order_sha256']}
    if re.fullmatch(r'DR-[0-9]{4}-[0-9A-F]{8}', t):
        r = _request(w, t); need(r is not None, 'ARCHIVE_ITEM_NOT_FOUND: ' + t); return {'kind': 'DECISION', 'id': t, 'decision': r['kind'], 'request_sha256': r['request_sha256']}
    m = re.fullmatch(r'DOC:([A-Z][A-Z0-9_]{1,47})@(.+)', t)
    if m:
        from . import documents as dm
        v = dm.Store(w.root).version(m.group(1), m.group(2)); return {'kind': 'DOCUMENT_VERSION', 'document': m.group(1), 'version_id': v['version_id'], 'label': v['label'], 'content_sha256': v['content_sha256']}
    m = re.fullmatch(r'PAGE:([A-Z][A-Z0-9_]{1,47})', t)
    if m: w.page_dir(m.group(1)); return {'kind': 'PAGE', 'page': m.group(1)}
    m = IMAGE.fullmatch(re.sub(r'^(assets/[a-z]+/)([0-9A-Fa-f]{64})(\.[A-Za-z]{3,4})$', lambda q: q.group(1) + q.group(2).upper() + q.group(3).lower(), t))
    need(m is not None, 'ARCHIVE_ITEM_INVALID: WO-…, DR-…, DOC:<DOCUMENT>@<version_id>, PAGE:<page> or a project image assets/<creative|art|masters|compositions>/<sha256>.png')
    rel = m.group(0); f = w.path(rel, 'archive image'); need(f.is_file() and ic.sha(f.read_bytes()) == m.group(2), 'ARCHIVE_ITEM_CHANGED: ' + rel)
    return {'kind': 'IMAGE', 'path': rel, 'sha256': m.group(2)}


def check_item(w, i):
    """None, or what is wrong with an item now (missing or changed)."""
    try:
        if i['kind'] == 'IMAGE':
            f = w.path(i['path'], 'archive image'); return None if f.is_file() and ic.sha(f.read_bytes()) == i['sha256'] else 'ARCHIVE_ITEM_CHANGED_OR_MISSING: ' + i['path']
        if i['kind'] == 'WORK_ORDER':
            from . import work_orders as wo
            return None if wo.Orders(w).order(i['id'])['order_sha256'] == i['order_sha256'] else 'ARCHIVE_ITEM_CHANGED: ' + i['id']
        if i['kind'] == 'DECISION':
            r = _request(w, i['id']); return None if r and r['request_sha256'] == i['request_sha256'] else 'ARCHIVE_ITEM_CHANGED_OR_MISSING: ' + i['id']
        if i['kind'] == 'DOCUMENT_VERSION':
            from . import documents as dm
            return None if dm.Store(w.root).version(i['document'], i['version_id'])['content_sha256'] == i['content_sha256'] else 'ARCHIVE_ITEM_CHANGED: ' + i['document']
        if i['kind'] == 'PAGE': w.page_dir(i['page']); return None
    except (OSError, ValueError, KeyError, TypeError) as ex: return 'ARCHIVE_ITEM_UNREADABLE: ' + ic.said(ex)[:160]
    return 'ARCHIVE_ITEM_UNKNOWN'


def _request(w, rid):
    d = w.root / 'reviews' / 'decision-requests' / rid
    try:
        r = ws.read_json(w.within(d / 'REQUEST.json', 'decision request'))
        return r if ws.digest({k: v for k, v in r.items() if k != 'request_sha256'}) == r.get('request_sha256') and r.get('id') == rid else None
    except (OSError, ValueError, KeyError, TypeError): return None


def _at(s):
    try: return datetime.datetime.strptime(s, '%Y-%m-%dT%H:%M:%S%z').timestamp()
    except (TypeError, ValueError): return 0


# ---- automatic entries: read from the Studio's own records ---------------------------------------------------------
def auto_items(w):
    """(items, problems): every automatic archive item the records give, whatever the setting (view() filters)."""
    out, problems = [], []
    def each(what, f):
        try: f()
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex: problems.append(f'{what}: ' + ic.said(ex)[:160])  # one unreadable record never hides the others
    each('WORK_ORDERS', lambda: _work_orders(w, out, problems))
    each('DOCUMENTS', lambda: _documents(w, out, problems))
    each('DECISIONS', lambda: _decisions(w, out))
    each('CHECKPOINTS', lambda: _checkpoints(w, out))
    return out, problems


def _human_words(ev):
    return [{'by': 'HUMAN', 'text': ev['reason'], 'source': 'the reason the HUMAN gave when ' + ('accepting' if ev['state'] == 'ACCEPTED' else 'rejecting' if ev['state'] == 'REJECTED' else 'answering') + ' the work order'}] if ev and ev.get('actor') == 'HUMAN' and ev.get('reason') else []


def _work_orders(w, out, problems):
    from . import work_orders as wo
    O = wo.Orders(w)
    for p in sorted(O.base.iterdir()) if O.base.is_dir() else []:
        if not wo.WO_ID.match(p.name): continue
        try: o = O.order(p.name); ev = O.events(p.name)
        except (OSError, ValueError, KeyError, TypeError) as ex: problems.append(f'{p.name}: ' + ic.said(ex)[:160]); continue
        last = ev[-1] if ev else {}; op = o['operation']; eff = last.get('effect') or {}; brief = (o.get('note') or '').strip()
        head = brief.splitlines()[0][:120] if brief else op.replace('_', ' ').lower()
        base = {'by': 'AUTOMATIC', 'at': _at(last.get('at')), 'source': {'kind': 'WORK_ORDER', 'id': o['id'], 'operation': op}, 'brief': brief or None, 'rationale': _human_words(last)}
        if op == wo.CREATIVE and last.get('actor') == 'HUMAN' and last['state'] in ('ACCEPTED', 'REJECTED'):
            imgs = eff.get('creative_images') if last['state'] == 'ACCEPTED' else eff.get('rejected_images')
            if not imgs: continue
            c = o['scope'].get('creative') or {}; rec = (eff.get('record') or {}).get('text')
            out.append(dict(base, id=o['id'] if last['state'] == 'ACCEPTED' else o['id'] + ':REJECTED', category=PURPOSE_CATEGORY.get(c.get('purpose'), 'CONCEPT_ART'), status=last['state'],
                            title=f"{c.get('purpose', 'CONCEPT').replace('_', ' ').capitalize()}{' of ' + c['subject'] if c.get('subject') else ''}: {head}",
                            items=[{'kind': 'IMAGE', 'path': i['path'], 'sha256': i['sha256'], 'name': i['name']} for i in imgs],
                            agent_record={'by': 'AGENT', 'text': rec[:MAX_TEXT]} if rec else None))
        elif op in PAGE_IMAGE_OPS and last.get('actor') == 'HUMAN' and last['state'] == 'REJECTED' and eff.get('rejected_images'):
            before = next((i for i in o['inputs'] if i['sha256'] == o['source'].get('artwork_sha256') and 'page artwork' in i['role']), None)
            page = o['scope'].get('page') or o['scope'].get('new_page'); rec = (eff.get('record') or {}).get('text')
            out.append(dict(base, id=o['id'] + ':REJECTED', category='ARTWORK_ALTERNATIVE', status='REJECTED', title=f"{op.replace('_', ' ').lower()} · {page}: {head} (rejected)",
                            items=([{'kind': 'IMAGE', 'path': before['path'], 'sha256': before['sha256'], 'name': 'before'}] if before else []) + [{'kind': 'IMAGE', 'path': i['path'], 'sha256': i['sha256'], 'name': 'rejected: ' + i['name']} for i in eff['rejected_images']] + ([{'kind': 'PAGE', 'page': page}] if page and o['scope'].get('page') else []),
                            agent_record={'by': 'AGENT', 'text': rec[:MAX_TEXT]} if rec else None, page=page))
        elif op in PAGE_IMAGE_OPS and last.get('actor') == 'HUMAN' and last['state'] == 'ACCEPTED':
            after = eff.get('artwork_candidate') or (eff.get('composition') or {}).get('sketch')  # accepted borders go onto the page itself
            if not after: continue
            before = next((i for i in o['inputs'] if i['sha256'] == o['source'].get('artwork_sha256') and 'page artwork' in i['role']), None)
            page = o['scope'].get('page') or o['scope'].get('new_page')
            out.append(dict(base, id=o['id'], category='ARTWORK_ALTERNATIVE', status='ACCEPTED', page=page, title=f"{op.replace('_', ' ').lower()} · {page}: {head}",
                            items=([{'kind': 'IMAGE', 'path': before['path'], 'sha256': before['sha256'], 'name': 'before'}] if before else []) + [{'kind': 'IMAGE', 'path': after['path'], 'sha256': after['sha256'], 'name': 'after' if before else 'result'}]))


def _documents(w, out, problems):
    from . import documents as dm
    s = dm.Store(w.root)
    for doc in s.ids():
        try: d = s.document(doc); vs = s.versions(doc)
        except (OSError, ValueError, KeyError, TypeError) as ex: problems.append(f'{doc}: ' + ic.said(ex)[:160]); continue
        if d['type'] == 'PAGE_MAP': continue  # production bookkeeping, not creative development
        cat = {'VISUAL': 'VISUAL_STYLE', 'CHARACTERS': 'CHARACTER'}.get(d.get('category'), 'STORY')
        for v in vs:
            title = f"{d['title']} {v['label']}"
            if doc == 'WORKING_IDEAS':
                lines = [l[2:] for l in dm.text_of(v['data'], v['version_id']).splitlines() if l.startswith('- ')]; title = 'Idea: ' + (re.sub(r'^[0-9]{4}-[0-9]{2}-[0-9]{2} ', '', lines[-1])[:160] if lines else '')
            out.append({'id': f"DOC:{doc}@{v['version_id']}", 'category': cat, 'status': d['type'] + (' ' + d['category'] if d.get('category') else ''), 'title': title, 'by': 'AUTOMATIC', 'at': v.get('created_utc') or 0,
                        'source': {'kind': 'DOCUMENT_VERSION', 'document': doc, 'author': v.get('author')}, 'rationale': [],
                        'items': [{'kind': 'DOCUMENT_VERSION', 'document': doc, 'version_id': v['version_id'], 'label': v['label'], 'content_sha256': v['content_sha256']}]})


def _decisions(w, out):
    base = w.root / 'reviews' / 'decision-requests'
    for p in sorted(base.iterdir()) if base.is_dir() else []:
        r = _request(w, p.name) if re.fullmatch(r'DR-[0-9]{4}-[0-9A-F]{8}', p.name) else None
        if not r or not (p / 'OUTCOME.json').is_file(): continue
        try: o = ws.read_json(p / 'OUTCOME.json')
        except (OSError, ValueError): continue
        if o.get('request_sha256') != r['request_sha256'] or o.get('answer') != 'CONFIRMED': continue
        f, k = r.get('facts') or {}, r['kind']; items = [{'kind': 'DECISION', 'id': r['id'], 'decision': k, 'request_sha256': r['request_sha256']}]
        if k == 'STORY_APPOINT': cat, title = 'MILESTONE', f"Story appointed: {f.get('title')}"
        elif k == 'DOCUMENT_APPOINT':
            cat, title = 'DECISION', f"Appointed as CURRENT: {f.get('title') or f.get('document')} {f.get('label')}"
            items.append({'kind': 'DOCUMENT_VERSION', 'document': f.get('document'), 'version_id': f.get('version_id'), 'label': f.get('label'), 'content_sha256': f.get('content_sha256')})
        elif k == 'REFERENCE_RULING':
            cat, title = 'DECISION', f"Reference ruling: {f.get('entity')} {f.get('role') or ''} {f.get('ruling')}".replace('  ', ' ')
            path = f.get('path') if isinstance(f.get('path'), str) and IMAGE.fullmatch(f['path']) else _master_path(w, f.get('entity'), f.get('sha256'))
            if path: items.append({'kind': 'IMAGE', 'path': path, 'sha256': str(f.get('sha256')).upper()})
        elif k in ('PAGE_SELECT', 'PAGE_FINAL'): cat, title = 'MILESTONE', f"{f.get('page')} {'approved (SELECTED)' if k == 'PAGE_SELECT' else 'made FINAL'}"; items.append({'kind': 'PAGE', 'page': f.get('page')})
        else: continue
        why = f.get('reason') or (f.get('note') if k == 'REFERENCE_RULING' else None)  # a ruling keeps its reason as its note
        words = [{'by': 'HUMAN' if r.get('requested_by') == 'HUMAN' else 'AGENT', 'text': why, 'source': f"the reason given with the request (by {r.get('requested_by')})"}] if isinstance(why, str) and why.strip() else []
        out.append({'id': r['id'], 'category': cat, 'status': 'CONFIRMED_BY_HUMAN', 'title': title, 'by': 'AUTOMATIC', 'at': o.get('decided_utc') or 0, 'source': {'kind': 'DECISION', 'id': r['id'], 'decision': k},
                    'rationale': [x for x in words if x['by'] == 'HUMAN'], 'agent_record': next(({'by': 'AGENT', 'text': x['text']} for x in words if x['by'] == 'AGENT'), None), 'items': items})


def _master_path(w, entity, h):
    try:
        for m in w.masters()['masters']:
            if m['id'] == entity:
                return next((a['path'] for a in m['assets'] if str(a.get('sha256')).upper() == str(h).upper()), None)
    except (OSError, ValueError, KeyError, TypeError, AttributeError): return None
    return None


def _checkpoints(w, out):
    from . import creator
    for page in w.page_ids():
        for c in creator.checkpoints(w, page):
            out.append({'id': f"CP:{page}:{c['n']:04d}", 'category': 'MILESTONE', 'status': 'CHECKPOINT', 'title': f"Checkpoint of {page}: {c['label']}", 'by': 'AUTOMATIC',
                        'at': _at(c['created_utc'].replace('Z', '+0000')), 'source': {'kind': 'CHECKPOINT', 'page': page, 'made_by': c['made_by']}, 'rationale': [], 'items': [{'kind': 'PAGE', 'page': page}]})


# ---- the view -----------------------------------------------------------------------------------------------------
def view(w, category=None, collection=None, show_excluded=False, check=True):
    need(category is None or category in CATEGORIES, 'ARCHIVE_CATEGORY_UNKNOWN: ' + ', '.join(CATEGORIES)); need(collection is None or COLLECTION.match(collection) is not None, 'ARCHIVE_COLLECTION_INVALID: capitals, digits and _, for example MAKING_OF')
    problems = []; damaged = False
    try: es = entries(w)
    except (OSError, ValueError) as ex: es = []; damaged = True; problems.append(ic.said(ex)[:200] + ' Nothing archived is shown and no setting is assumed; restore the comic from a backup.')
    auto, p2 = ([], []) if damaged else auto_items(w); problems += p2
    items = {}
    for a in auto:
        if automatic_at(es, a['at']): items[a['id']] = dict(a, notes=[], collections=[], excluded=False)
    for e in es:
        if e['action'] == 'KEEP':
            items[f"E{e['n']}"] = {'id': f"E{e['n']}", 'category': e['category'], 'status': 'KEPT', 'title': e['title'], 'by': e['actor'], 'at': e['at'], 'source': {'kind': 'KEPT', 'by': e['actor']},
                                   'items': e['items'], 'rationale': [{'by': 'HUMAN', 'text': e['rationale'], 'source': 'typed by the HUMAN when keeping it'}] if e.get('rationale') else [],
                                   'agent_record': {'by': e['actor'], 'text': e['summary']} if e.get('summary') and e['actor'] == 'AGENT' else None, 'summary': e.get('summary') if e['actor'] == 'HUMAN' else None,
                                   'requested': e.get('requested'), 'kept_by': 'HUMAN' if e['actor'] == 'HUMAN' else 'AGENT_AT_HUMAN_REQUEST' if e.get('requested') else 'AGENT_NO_REQUEST_RECORDED',
                                   'rights': e.get('rights'), 'notes': [], 'collections': [], 'excluded': False}
    for e in es:
        x = items.get(e.get('target'))
        if x is None: continue
        if e['action'] == 'NOTE': x['notes'].append({'by': e['actor'], 'text': e['text'], 'at': e['at'], **({'requested': e['requested']} if e.get('requested') else {})})
        elif e['action'] in ('EXCLUDE', 'INCLUDE'): x['excluded'] = e['action'] == 'EXCLUDE'; x['curated'] = {'by': e['actor'], 'reason': e.get('reason'), 'at': e['at']}
        elif e['action'] == 'COLLECT' and e['collection'] not in x['collections']:
            x['collections'].append(e['collection']); x.setdefault('collected', []).append({'collection': e['collection'], 'by': e['actor'], 'at': e['at'], **({'requested': e['requested']} if e.get('requested') else {})})
        elif e['action'] == 'UNCOLLECT' and e['collection'] in x['collections']: x['collections'].remove(e['collection'])
    colls = {}
    for x in items.values():
        for c in x['collections']: colls[c] = colls.get(c, 0) + 1
    shown = [x for x in items.values() if (show_excluded or not x['excluded']) and (category is None or x['category'] == category) and (collection is None or collection in x['collections'])]
    if check:
        for x in shown: x['problems'] = [q for q in (check_item(w, i) for i in x['items']) if q]
    return {'automatic': None if damaged else automatic_at(es, time.time() + 1), 'setting_changes': [{'automatic': e['automatic'], 'at': e['at']} for e in es if e['action'] == 'SETTING'],
            'entries': sorted(shown, key=lambda x: (x['at'] or 0, x['id']), reverse=True), 'collections': colls, 'categories': list(CATEGORIES), 'problems': problems, 'note': NOTE}


def targets(w):
    """The ids the archive shows (with the excluded ones): only these can be noted, curated or collected."""
    entries(w)  # a damaged archive refuses here
    return {x['id'] for x in view(w, show_excluded=True, check=False)['entries']}


# ---- writing ------------------------------------------------------------------------------------------------------
def _open(root):
    from . import authoring
    return authoring.open_project(root)


def keep(root, actor, category, title, items=None, summary=None, rationale=None, rights=None, file=None, requested=None):
    """Keep one item of creative history (an entry of its own). It decides and changes nothing else."""
    from . import authoring
    w = _open(root); need(category in CATEGORIES, 'ARCHIVE_CATEGORY_UNKNOWN: ' + ', '.join(CATEGORIES)); title = _text(title, 'title', 160, optional=False)
    need(rationale is None or actor == 'HUMAN', "ARCHIVE_RATIONALE_IS_THE_HUMANS: a rationale is only the HUMAN's own words; write what you saw as the summary")
    toks = [t for t in (items.split(',') if isinstance(items, str) else list(items or [])) if str(t).strip()]
    need(len(toks) + bool(file) <= MAX_ITEMS, f'ARCHIVE_TOO_MANY_ITEMS: at most {MAX_ITEMS}')
    if actor == 'AGENT' and requested is None: need(automatic(w), OFF)
    summary, rationale, rights = _text(summary, 'summary'), _text(rationale, 'rationale'), _text(rights, 'rights', 1000)
    its = [item(w, str(t)) for t in toks]
    need(its or file, 'ARCHIVE_NOTHING_TO_KEEP: name at least one item (a work order, a decision, a document version, a page or a project image) or a file')
    if file:
        from pathlib import Path
        try: inside = Path(file).resolve().is_relative_to(w.root.resolve())
        except (OSError, ValueError): inside = True
        need(not inside, 'ARCHIVE_FILE_INSIDE_THE_PROJECT: a file of this comic is named as an item (assets/…), never copied in again; nothing from cache/ is kept')
        data, fmt, _ = authoring.read_image(file, 20 * 1024 * 1024)
        es = entries(w); need(not (folder(w) / f'{len(es) + 1:04d}.json').exists(), 'ARCHIVE_BUSY')
        its.append({'kind': 'IMAGE', **authoring.store_image(w, data, fmt, 'creative', file)})
    return _write(w, actor, 'KEEP', requested=requested, category=category, title=title, items=its, summary=summary, rationale=rationale, rights=rights)


def curate(root, actor, action, target, text=None, collection=None, requested=None):
    """NOTE, EXCLUDE, INCLUDE, COLLECT or UNCOLLECT on an archive item (a kept entry E… or an automatic item)."""
    need(action in ('NOTE', 'EXCLUDE', 'INCLUDE', 'COLLECT', 'UNCOLLECT'), 'ARCHIVE_ACTION_UNKNOWN'); w = _open(root)
    need(isinstance(target, str) and TARGET.match(target) is not None and target in targets(w), 'ARCHIVE_TARGET_NOT_FOUND: an id archive.list shows (E…, WO-…, DR-…, DOC:…@…, CP:…)')
    body = {'target': target}
    if action == 'NOTE': body['text'] = _text(text, 'note', optional=False)
    elif action in ('EXCLUDE', 'INCLUDE'): body['reason'] = _text(text, 'reason', 500)
    else: need(isinstance(collection, str) and COLLECTION.match(collection) is not None, 'ARCHIVE_COLLECTION_INVALID: capitals, digits and _, for example MAKING_OF'); body['collection'] = collection
    return _write(w, actor, action, requested=requested, **body)


def set_automatic(root, actor, on):
    need(type(on) is bool, 'ARCHIVE_SETTING_INVALID: on or off'); w = _open(root)
    need(automatic(w) != on, 'ARCHIVE_SETTING_UNCHANGED: automatic archiving is already ' + ('on' if on else 'off'))
    return _write(w, actor, 'SETTING', automatic=on)


def collection(w, name):
    """The entries of one collection, for a handoff: (entries, images {path: sha256})."""
    v = view(w, collection=name); imgs = {}
    for x in v['entries']:
        for i in x['items']:
            if i['kind'] == 'IMAGE' and not check_item(w, i): imgs[i['path']] = i['sha256']
    return v['entries'], imgs
