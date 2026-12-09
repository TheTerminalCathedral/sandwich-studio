"""The master library (WP04, P1: ART-002..007, APR-011, CAN-010). See docs/MASTERS.md.

The masters catalog (sources/masters/MASTERS.json) keeps more than characters. An entry may now be of a kind:
CHARACTER (the default), GROUP (with its members), LOCATION or PROP. Every kind has files with roles, as before.

Rulings: the HUMAN rules on a reference file in the Studio (decision REFERENCE_RULING), and only there:
- APPROVE, SELECT or REJECT: its status for its role;
- STYLE_COMPATIBLE or STYLE_INCOMPATIBLE: whether it fits the book's style.
Each ruling is written once (sources/masters/rulings/<NNNN>.json), names the one before by hash, and is never changed.
The latest status ruling on a file wins over an imported label; a REJECTED file is never given to a work order. The
current file of a role (its slot) is the one the HUMAN selected or approved last, else the one an import labelled.

Continuity: `reference.from_page` crops a panel of an earlier page into the library as a CANDIDATE reference of an
entity, with where it came from (page, panel, box, artwork, and the approved version when the page has one)."""
import io, json, re, time
from pathlib import Path
from sandwich_lettering import safe_files
from . import authoring, import_contract as ic, workspace as ws

KINDS = ('CHARACTER', 'GROUP', 'LOCATION', 'PROP')
RULINGS = ('APPROVE', 'SELECT', 'REJECT', 'STYLE_COMPATIBLE', 'STYLE_INCOMPATIBLE')
STATUS_OF = {'APPROVE': 'APPROVED', 'SELECT': 'SELECTED', 'REJECT': 'REJECTED'}
SCHEMA = 'SANDWICH_REFERENCE_RULING/v1'
need = ic.need


def _bytes(v): return (json.dumps(v, indent=1, sort_keys=True, ensure_ascii=False) + '\n').encode('utf-8')


def add_entity(root, eid, kind, name, description=None, members=None):
    w = authoring.open_project(root); need(isinstance(eid, str) and authoring.CHAR_ID.match(eid) is not None, 'MASTER_ID_INVALID: capitals, digits and _')
    need(kind in KINDS, 'MASTER_KIND_INVALID: ' + ', '.join(KINDS)); ic.text(name, 'name', 120)
    if description is not None: ic.text(description, 'description', 2000)
    _, m = authoring._masters(w); need(eid not in m['masters'], 'MASTER_EXISTS: never overwritten')
    e = {'name': name, 'role': '', 'description': description or '', 'assets': [], 'kind': kind}
    if kind == 'GROUP':
        ids = [x.strip() for x in (members or '').split(',') if x.strip()] if isinstance(members, str) or members is None else list(members)
        need(ids and all(x in m['masters'] and m['masters'][x].get('kind', 'CHARACTER') == 'CHARACTER' for x in ids) and len(set(ids)) == len(ids), 'GROUP_MEMBERS_INVALID: characters of this comic, each once')
        e['members'] = ids
    else: need(members is None, 'GROUP_MEMBERS_INVALID: only a GROUP has members')
    m['masters'][eid] = e; authoring._save(w, m); return {'id': eid, 'kind': kind}


# ---- rulings (HUMAN decisions, through decisions.py) ------------------------------------------------------------------
def rulings_dir(w): return w.root / 'sources' / 'masters' / 'rulings'


def rulings(w):
    """Every ruling, checked: contiguous numbers, each names the one before by hash. A damaged chain refuses."""
    d = rulings_dir(w); out, prev = [], None
    for q in (d.parent, d): need(not safe_files.is_link(q), 'RULINGS_LINK_REFUSED')
    names = sorted(p.name for p in d.iterdir() if p.name.endswith('.json')) if d.is_dir() else []
    for n, name in enumerate(names, 1):
        need(name == f'{n:04d}.json' and not safe_files.is_link(d / name), f'RULINGS_DAMAGED: {name}; tell the HUMAN')
        data = (d / name).read_bytes()
        try: r = json.loads(data)
        except ValueError: r = None
        need(isinstance(r, dict) and r.get('schema') == SCHEMA and r.get('n') == n and r.get('previous') == prev and r.get('ruling') in RULINGS
             and all(isinstance(r.get(k), str) for k in ('entity', 'sha256', 'role', 'path', 'note')) and isinstance(r.get('decided'), dict), f'RULINGS_DAMAGED: {name}; tell the HUMAN')
        from . import decisions
        need(decisions.confirmed(w.root, r['decided'].get('decision_request'), 'REFERENCE_RULING', {k: r[k] for k in ('entity', 'sha256', 'role', 'ruling', 'note')}), f'RULINGS_DAMAGED: {name} rests on no confirmed HUMAN decision; tell the HUMAN')
        prev = ic.sha(data); out.append(dict(r, ruling_sha256=prev))
    return out


def by_file(w):
    """{(entity, sha256, role): {'status': (ruling) or None, 'style': (ruling) or None, 'history': [...]}}"""
    out = {}
    for r in rulings(w):
        k = (r['entity'], r['sha256'], r['role']); x = out.setdefault(k, {'status': None, 'style': None, 'history': []}); x['history'].append({k2: r[k2] for k2 in ('n', 'ruling', 'note', 'decided', 'created_utc')})
        x['status' if r['ruling'] in STATUS_OF else 'style'] = r
    return out


def _file(w, eid, sha256, role):
    ms = {m['id']: m for m in w.masters()['masters']}; need(eid in ms, 'MASTER_NOT_FOUND: ' + str(eid))
    a = next((a for a in ms[eid]['assets'] if a['sha256'] == sha256 and (a.get('role') or '') == (role or '')), None)
    need(a is not None, f'REFERENCE_NOT_FOUND: {eid} has no {role or "plain"} file {str(sha256)[:12]}'); return ms[eid], a


def facts(w, args):
    eid, h, role, ruling, note = args.get('entity'), args.get('sha256'), args.get('role') or '', args.get('ruling'), args.get('reason') or ''
    need(ruling in RULINGS, 'RULING_INVALID: ' + ', '.join(RULINGS)); need(len(note) <= 200 and note.isprintable(), 'RULING_NOTE_INVALID: one line, up to 200 characters')
    m, a = _file(w, eid, h, role); need(role or ruling not in STATUS_OF, 'RULING_NEEDS_A_ROLE: a status is for a role; give the file a role first')
    need(a['current'], 'REFERENCE_FILE_CHANGED: its bytes are not what the catalog says')
    now = by_file(w).get((eid, h, role), {}); last = now.get('status' if ruling in STATUS_OF else 'style')
    need(not last or last['ruling'] != ruling, 'RULING_ALREADY_IN_FORCE')
    return {'entity': eid, 'name': m['name'], 'kind': m.get('kind', 'CHARACTER'), 'sha256': h, 'role': role, 'path': a['path'], 'ruling': ruling, 'note': note,
            'status_now': a.get('effective_status'), 'base_ruling': file_base(w, eid, h, role)}


def file_base(w, eid, h, role):
    """The last ruling that bears on this request, or None: one on the same slot (this entry and role: selecting another file
    there changes what is asked) or on this very file. A request is bound to that, not to the whole chain: a ruling about
    another entry or role does not change what this request asks (issue #63)."""
    mine = [r for r in rulings(w) if (r['entity'], r['role']) == (eid, role) or r['sha256'] == h]
    return mine[-1]['ruling_sha256'] if mine else None


def record(w, f, decision_request, channel):
    need(channel == 'HUMAN_LOCAL_BROWSER_SESSION', 'RULING_REQUIRES_HUMAN_CHANNEL')
    now = facts(w, {'entity': f['entity'], 'sha256': f['sha256'], 'role': f['role'], 'ruling': f['ruling'], 'reason': f['note']}); need(now == f, 'RULING_CHANGED_SINCE_ASKED: ask again')
    rs = rulings(w); n = len(rs) + 1
    r = {'schema': SCHEMA, 'n': n, 'previous': rs[-1]['ruling_sha256'] if rs else None, **{k: f[k] for k in ('entity', 'sha256', 'role', 'path', 'ruling', 'note')},
         'decided': {'by': 'HUMAN', 'channel': channel, 'decision_request': decision_request}, 'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    dest = rulings_dir(w) / f'{n:04d}.json'; need(not dest.exists(), 'RULINGS_BUSY: ask again'); safe_files.put(dest, _bytes(r))
    return {'ruling': n, 'entity': f['entity'], 'role': f['role'], 'as': f['ruling']}


# ---- continuity crops ---------------------------------------------------------------------------------------------------
def from_page(root, eid, page, panel, role='CONTINUITY', label=None):
    """A panel of a page, cut from the artwork the page shows (its SELECTED version's when it has one), as a CANDIDATE
    reference of an entity, with its provenance."""
    from PIL import Image
    from . import masters as masters_mod, work_orders as wo
    from .approvals import Approvals
    w = authoring.open_project(root); _, m = authoring._masters(w); need(eid in m['masters'], 'MASTER_NOT_FOUND: ' + str(eid))
    lay = wo.page_layout(w, page); need(panel in lay['panels'], f"PANEL_UNKNOWN: {panel} is not a panel of {page}")
    a = Approvals(w); h = a.head(page); src = w.current_source(page); approved = None
    hd = w.page_dir(page) / 'draft' / 'head.json'; head_hash = ws.read_json(hd)['hash'] if hd.is_file() else None
    if h['status'] == 'HUMAN_REVIEW_APPROVED' and h['version_id']:
        v, _ = a.version(page, h['version_id'])
        if v['identity'].get('state_hash') == head_hash: src = v['source_art']; approved = h['version_id']  # the approved page is what the draft is: its art and its panels belong together
    data = w.path(src['path'], 'page artwork').read_bytes(); need(ic.sha(data) == src['sha256'].upper(), 'PAGE_ARTWORK_CHANGED')
    im = Image.open(io.BytesIO(data)); im.load(); x, y, bw, bh = lay['panels'][panel]; need(im.width >= x + bw and im.height >= y + bh, 'PANEL_OUTSIDE_THIS_ARTWORK')
    b = io.BytesIO(); im.crop((x, y, x + bw, y + bh)).save(b, 'PNG'); crop = b.getvalue()
    r = authoring.store_image(w, crop, 'PNG', 'masters', f'{page}_{panel}.png')
    e = masters_mod.entry(r['path'], r['sha256'], role, label or f'{page} {panel}')
    e['provenance'] = {'page': page, 'panel': panel, 'box': [x, y, bw, bh], 'artwork': {'path': src['path'], 'sha256': src['sha256']}, **({'selected_version': approved} if approved else {}), 'kind': 'CONTINUITY_CROP'}
    added = masters_mod.add(m, eid, e); authoring._save(w, m)
    return {'entity': eid, 'asset': e, 'added': added, 'note': 'A CANDIDATE reference: a crop of the page as it is; the HUMAN rules on it in Visuals.'}


# ---- related sources: a library entry linked to a bounded section of a document version (CAN-009) ----------------------
def related(w, eid):
    """The related sources of an entry, each checked; a damaged one is reported, never raised (masters() uses this)."""
    d = w.root / 'sources' / 'masters' / 'related' / eid; out = []
    try:
        if any(safe_files.is_link(q) for q in (d.parent, d)): return [{'problem': 'RELATED_SOURCES_LINK_REFUSED'}]
        files = sorted(q for q in d.iterdir() if q.name.endswith('.json')) if d.is_dir() else []
    except OSError as ex: return [{'problem': 'RELATED_SOURCES_UNREADABLE: ' + ic.said(ex)[:160]}]
    for p in files:
        try:
            need(not safe_files.is_link(p), 'RELATED_SOURCE_LINK_REFUSED'); r = json.loads(p.read_text(encoding='utf-8')); from . import documents as dm
            need(isinstance(r, dict) and all(isinstance(r.get(k), str) for k in ('document', 'version_id', 'heading', 'section_sha256')), 'RELATED_SOURCE_DAMAGED')
            s = dm.Store(w.root); v = s.version(r['document'], r['version_id']); from . import canon
            txt = canon.section(dm.text_of(v['data'], r['version_id']), r['heading']); ok = txt is not None and ic.sha(txt.encode()) == r['section_sha256']
            cur = s.current(r['document']); out.append(dict(r, text=txt if ok else None, intact=ok, version_is_current=bool(cur and cur['version_id'] == r['version_id'])))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as ex: out.append({'file': p.name, 'problem': ic.said(ex)[:200]})
    return out


def link_source(root, eid, document, version_id, heading):
    from . import documents as dm, canon
    w = authoring.open_project(root); _, m = authoring._masters(w); need(eid in m['masters'], 'MASTER_NOT_FOUND: ' + str(eid)); ic.text(heading, 'heading', 200)
    s = dm.Store(w.root); v = s.version(document, version_id); txt = canon.section(dm.text_of(v['data'], version_id), heading)
    need(txt is not None, f'SECTION_NOT_FOUND: {document} {v["label"]} has no heading {heading!r}'); need(len(txt.encode()) <= canon.MAX_SECTION, f'SECTION_TOO_LARGE: at most {canon.MAX_SECTION // 1024} KB')
    d = w.root / 'sources' / 'masters' / 'related' / eid; n = max([int(p.stem) for p in d.iterdir() if p.name.endswith('.json') and p.stem.isdigit()] or [0]) + 1 if d.is_dir() else 1
    r = {'schema': 'SANDWICH_RELATED_SOURCE/v1', 'entity': eid, 'document': document, 'version_id': version_id, 'label': v['label'], 'heading': heading, 'section_sha256': ic.sha(txt.encode()), 'bytes': len(txt.encode()),
         'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    dest = d / f'{n:04d}.json'; need(not dest.exists(), 'RELATED_SOURCE_BUSY'); safe_files.put(dest, _bytes(r)); return r
