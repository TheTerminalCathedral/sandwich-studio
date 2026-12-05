"""Creating dialogue extensions, dialogue successors and artwork successors (WP05, P0; docs/SUCCESSORS.md).

A page's dialogue is its hash-bound script (DIALOGUE_BINDING.json), and the lettering core already validates two
records that a page state may appoint (sandwich_lettering/dialogue_extensions.py): a DIALOGUE_EXTENSION/v1 (lines the
HUMAN added to a page without rewriting the script) and an ARTWORK_SUCCESSOR/v1 (the page's artwork is an accepted
successor of an earlier one). This module creates those records, and a DIALOGUE_SUCCESSOR/v1 for a revised page
dialogue, from a HUMAN authorization document. It writes records only:

- The authorization is a document of the project (docs/DOCUMENTS.md) whose CURRENT version the HUMAN appointed in the
  Studio, and that names what it authorizes (the page, the lines word for word, the artworks). The record binds that
  exact version's bytes. An agent can write a version; only the HUMAN appoints one.
- Records are content-addressed and written once, under sources/authority/. A record is checked with the lettering
  core's own validator before it is written.
- The script, the page's dialogue binding and every page state stay as they are: no script text is rewritten, and
  nothing is appointed on a page. An extension made against an earlier artwork works only through a successor that
  names it, as the validator requires.
- A replacement of the artwork by the HUMAN in the Studio writes an ARTWORK_SUCCESSOR/v1, with the check it was based on
  as evidence and the regions it kept from the earlier artwork; the page does not appoint it. An agent's replacement is
  no HUMAN acceptance and writes none."""
import hashlib, json, re
from pathlib import Path
from sandwich_lettering import dialogue_extensions as dx, safe_files, draft_store
from sandwich_lettering.english import said
from . import documents, workspace as ws

FOLDER = 'sources/authority'
DIALOGUE_SUCCESSOR = 'DIALOGUE_SUCCESSOR/v1'
ACCEPTANCE = 'ARTWORK_REPLACEMENT_ACCEPTANCE/v1'
EVIDENCE = 'ARTWORK_REPLACEMENT_CHECK/v1'
RETAINED = {'status': 'RETAINED_FROM_PARENT_ARTWORK', 'message': 'This region was drawn for the earlier artwork. Check it against the new artwork.'}
ENTRY_ID = re.compile(r'^[A-Z0-9][A-Z0-9_]{0,63}$')
SHA = re.compile(r'^[0-9A-F]{64}$')


class SuccessorError(ValueError):
    pass


def need(ok, why):
    if not ok: raise SuccessorError(why)


def sha(b): return hashlib.sha256(b).hexdigest().upper()


def put(w, kind, record): return _put(w, kind, record)[0]


def _put(w, kind, record):
    """Write a record once, content-addressed; the same record again is the same file. Returns (its reference, whether
    this call wrote it)."""
    data = (json.dumps(record, indent=1, sort_keys=True, ensure_ascii=False) + '\n').encode('utf-8'); h = sha(data)
    rel = f'{FOLDER}/{kind}_{h}.json'; p = w.root / rel; (w.root / FOLDER).mkdir(parents=True, exist_ok=True); w.within(w.root / FOLDER, 'authority records')
    need(not safe_files.is_link(p), 'AUTHORITY_RECORD_LINK_REFUSED')
    if p.is_file(): need(sha(p.read_bytes()) == h, 'AUTHORITY_RECORD_CHANGED: ' + rel); return {'path': rel, 'sha256': h}, False
    safe_files.put(p, data); return {'path': rel, 'sha256': h}, True


def _kept_if_valid(w, kind, record, check):
    """Write the record, run the core validator on it, and remove it again only when this call wrote it and it fails."""
    ref, created = _put(w, kind, record)
    try: check(ref)
    except ValueError as ex:
        if created: (w.root / ref['path']).unlink()
        raise SuccessorError(said(ex))
    return ref


QUOTES = (('"', '"'), ('“', '”'), ("'", "'"), ('‘', '’'))


def _word(name, text):
    """`name` stands as a whole word in `text` (PAGE_0010 does not name PAGE_001)."""
    return re.search(r'(?<![A-Za-z0-9_])' + re.escape(name) + r'(?![A-Za-z0-9_])', text) is not None


def _quoted(line, text):
    """The line stands in the text word for word and in quotes (spaces and line breaks count as one space)."""
    t, flat = ' '.join(line.split()), ' '.join(text.split())
    return any(a + t + b in flat for a, b in QUOTES)


def authorization(w, document, page, names=(), lines=(), ids=(), ordered=False):
    """The HUMAN authorization document: the CURRENT version of a project document, appointed by the HUMAN in the Studio,
    that names exactly what it authorizes: the page, every given name (an artwork or record hash, its first 12
    characters are enough; with `ordered`, the earlier artwork before the new one), every entry id in `ids` (a removed
    line), and every dialogue line, word for word and in quotes. Returns (reference to its exact bytes, what it is)."""
    s = documents.Store(w.root); cur = s.current(document)
    need(cur is not None and cur.get('by') == 'HUMAN_DECISION', f'AUTHORIZATION_NOT_APPOINTED_BY_THE_HUMAN: {document} has no CURRENT version that the HUMAN appointed in the Studio (an imported label is not one; the HUMAN can confirm it)')
    v = s.version(document, cur['version_id']); rel = f"sources/documents/{document}/versions/{v['version_id']}/{v['file']}"
    data = (w.root / rel).read_bytes(); need(sha(data) == v['content_sha256'], 'AUTHORIZATION_DOCUMENT_CHANGED'); text = documents.text_of(data, document)
    need(_word(page, text), f'AUTHORIZATION_DOES_NOT_NAME_IT: the appointed version of {document} does not name the page {page}')
    for n in names: need(_word(n[:12], text.upper()) or n.upper() in text.upper(), f'AUTHORIZATION_DOES_NOT_NAME_IT: the appointed version of {document} does not name {n[:12]}')
    if ordered and len(names) >= 2:
        up = text.upper(); need(up.find(names[0][:12].upper()) < up.find(names[1][:12].upper()), f'AUTHORIZATION_DOES_NOT_NAME_IT: the appointed version of {document} must name the earlier artwork {names[0][:12]} before the new one {names[1][:12]}')
    for i in ids: need(_word(i, text), f'AUTHORIZATION_DOES_NOT_NAME_IT: the appointed version of {document} does not name the removed line {i}')
    gone = [x['entry_id'] for x in lines if not _quoted(x['text'], text)]
    need(not gone, f'AUTHORIZATION_DOES_NOT_NAME_IT: the appointed version of {document} does not quote the line(s) ' + ', '.join(gone)[:300])
    return {'path': rel, 'sha256': v['content_sha256']}, {'document': document, 'version_id': v['version_id'], 'decision_request': cur.get('decision_request')}


def _page(w, page):
    d = w.page_dir(page); b = d / 'DIALOGUE_BINDING.json'; data = b.read_bytes(); base = json.loads(data)['entries']
    return d, sha(data), base, w.current_source(page)


def _panels(w, page):
    """The panel numbers of the page's current draft (its initial state until a draft exists)."""
    d = w.page_dir(page); hp = d / 'draft' / 'head.json'
    s = w._snapshot(d, ws.read_json(hp)['hash']) if hp.is_file() else ws.read_json(d / 'INITIAL_STATE.json')
    return {int(k[1:]) for k in s['registration']['panels'] if re.fullmatch(r'P[0-9]+', k)}


def _entries(entries, base, whole=False, panels=None):
    need(isinstance(entries, list) and 0 < len(entries) <= 200, 'DIALOGUE_ENTRIES_INVALID: give 1 to 200 entries')
    ids = set() if whole else {e['entry_id'] for e in base}; out = []
    for x in entries:
        need(isinstance(x, dict) and set(x) == dx.ENTRY_KEYS, 'DIALOGUE_ENTRY_INVALID: each entry has exactly ' + ', '.join(sorted(dx.ENTRY_KEYS)))
        need(isinstance(x['entry_id'], str) and ENTRY_ID.match(x['entry_id']) is not None, 'DIALOGUE_ENTRY_ID_INVALID: capitals, digits and _')
        need(x['entry_id'] not in ids, 'DIALOGUE_ENTRY_ID_TAKEN: ' + x['entry_id'] + (' (an extension only adds new lines; the script is never rewritten)' if not whole else '')); ids.add(x['entry_id'])
        need(type(x['panel']) is int and x['panel'] > 0 and type(x['reading_order']) is int and x['reading_order'] > 0, 'DIALOGUE_ENTRY_INVALID: panel and reading_order are positive whole numbers')
        need(panels is None or x['panel'] in panels, f"DIALOGUE_ENTRY_PANEL_UNKNOWN: the page has no panel {x['panel']}")
        need(isinstance(x['speaker'], str) and isinstance(x['text'], str) and x['text'].strip() and len(x['text']) <= 2000 and len(x['speaker']) <= 120, 'DIALOGUE_ENTRY_INVALID: speaker and text')
        need(not any(ord(c) < 32 or 127 <= ord(c) < 160 or 0x202A <= ord(c) <= 0x202E or 0x2066 <= ord(c) <= 0x2069 for c in x['text'] + x['speaker']), 'DIALOGUE_ENTRY_INVALID: control or direction characters')
        out.append(dict(x))
    return out


def _probe(art, **refs):
    """A state with exactly what the validator reads: the artwork and the records it would appoint."""
    return {'registration': {'source': art}, **{k: v for k, v in refs.items() if v is not None}}


def create_extension(w, page, entries, document):
    """A DIALOGUE_EXTENSION/v1: new lines after the page's bound script, authorized by a HUMAN document."""
    d, base_sha, base, art = _page(w, page); new = _entries(entries, base, panels=_panels(w, page)); auth, about = authorization(w, document, page, lines=new)
    rec = {'schema': dx.EXTENSION, 'page': page, 'source_script_rewritten': False, 'base_dialogue_binding_sha256': base_sha, 'authorization': auth,
           'authorization_document': about, 'entries': new, 'source_sha256': art['sha256']}
    ref = _kept_if_valid(w, 'DIALOGUE_EXTENSION', rec, lambda r: dx.expected(_probe(art, panel_dialogue_extension=r), w.root, d, base))  # the core's own validator
    return {'record': ref, 'entries': len(rec['entries']), 'note': 'An extension record. The script is not rewritten and no page appoints it yet.'}


def create_dialogue_successor(w, page, entries, document):
    """A DIALOGUE_SUCCESSOR/v1: the revised dialogue of a page, as a whole, beside its bound script (never replacing it)."""
    d, base_sha, base, art = _page(w, page); new = _entries(entries, base, whole=True, panels=_panels(w, page)); old = {e['entry_id']: e for e in base}; now = {e['entry_id']: e for e in new}
    need(any(old.get(k) != v for k, v in now.items()) or set(old) != set(now), 'DIALOGUE_SUCCESSOR_CHANGES_NOTHING')
    auth, about = authorization(w, document, page, lines=[v for k, v in now.items() if old.get(k) != v], ids=sorted(set(old) - set(now)))
    rec = {'schema': DIALOGUE_SUCCESSOR, 'page': page, 'source_script_rewritten': False, 'base_dialogue_binding_sha256': base_sha, 'authorization': auth,
           'authorization_document': about, 'source_sha256': art['sha256'], 'entries': new,
           'changes': {'added': sorted(set(now) - set(old)), 'removed': sorted(set(old) - set(now)), 'changed': sorted(k for k in set(old) & set(now) if old[k] != now[k])}}
    ref = _kept_if_valid(w, 'DIALOGUE_SUCCESSOR', rec, lambda r: check_dialogue_successor(w.root, r, d))
    return {'record': ref, 'changes': rec['changes'], 'note': 'A dialogue successor record. The script and the page are unchanged.'}


def check_dialogue_successor(root, ref, page_dir):
    """Validate a DIALOGUE_SUCCESSOR/v1 the way the core validates an extension: bound, sourced, never a rewrite."""
    r = dx.record(root, ref, DIALOGUE_SUCCESSOR, 'DIALOGUE_SUCCESSOR')
    dx.need(r.get('source_script_rewritten') is False, 'DIALOGUE_SUCCESSOR_REWRITES_SCRIPT')
    dx.need(r.get('base_dialogue_binding_sha256') == sha((Path(page_dir) / 'DIALOGUE_BINDING.json').read_bytes()), 'DIALOGUE_SUCCESSOR_BASE_CHANGED')
    dx.bound_file(root, r.get('authorization'), 'DIALOGUE_SUCCESSOR_AUTHORIZATION')
    try: _entries(r.get('entries'), [], whole=True)
    except SuccessorError as ex: raise ValueError("DIALOGUE_SUCCESSOR_MALFORMED: " + said(ex))
    return r


def create_artwork_successor(w, page, parent_sha256, document, evidence=(), extension=None, retained=None):
    """An ARTWORK_SUCCESSOR/v1: the page's current artwork succeeds an earlier one (parent_sha256), accepted in a HUMAN
    document. It approves no dialogue, regions or lettering. `extension` names an extension made against the earlier
    artwork, which then stays valid only through this record."""
    d, _, base, art = _page(w, page)
    need(isinstance(parent_sha256, str) and SHA.match(parent_sha256) is not None and parent_sha256 != art['sha256'], 'ARTWORK_SUCCESSOR_PARENT_INVALID: the sha256 of the earlier artwork, not the current one')
    ev = [_bound(w, e, 'ARTWORK_SUCCESSOR_EVIDENCE') for e in evidence]
    ext = None if extension is None else _bound(w, extension, 'DIALOGUE_EXTENSION')
    auth, about = authorization(w, document, page, names=[parent_sha256, art['sha256']] + ([ext['sha256']] if ext else []), ordered=True)
    rec = successor_record(art, parent_sha256, auth, ev, ext, retained or [], about)
    return _check_successor(w, d, base, art, rec)


def successor_record(art, parent, acceptance, evidence, extension, retained, about=None):
    return {'schema': dx.SUCCESSOR, 'approves_dialogue': False, 'approves_regions': False, 'approves_lettering': False, 'parent_source_sha256': parent, 'new_source': art,
            'human_acceptance': acceptance, **({'acceptance_document': about} if about else {}), 'evidence': list(evidence), 'retained_region_finding': dict(RETAINED),
            'retained_regions': sorted(retained), 'dialogue_extension': extension}


def _check_successor(w, d, base, art, rec):
    def check(ref):
        dx.successor(_probe(art, art_rebind_authority=ref), w.root)
        if rec['dialogue_extension']: dx.expected(_probe(art, art_rebind_authority=ref, panel_dialogue_extension=rec['dialogue_extension']), w.root, d, base)
    ref = _kept_if_valid(w, 'ARTWORK_SUCCESSOR', rec, check)
    return {'record': ref, 'note': 'An artwork successor record. It approves no dialogue, regions or lettering; no page appoints it yet.'}


def _bound(w, ref, code):
    need(isinstance(ref, dict) and set(ref) == {'path', 'sha256'}, code + '_MALFORMED: {path, sha256}')
    dx.bound_file(w.root, ref, code); return {'path': ref['path'], 'sha256': ref['sha256'].upper()}


def for_replacement(w, page, previous, new_state, check, decision, provenance):
    """The ARTWORK_SUCCESSOR/v1 that artwork.replace writes: the replacement's acceptance and the check it was based on
    as evidence; the regions kept from the earlier artwork are named. Called before the new draft revision is written.
    HUMAN authorization and agent execution are separate. A replacement by the HUMAN in the Studio is its own acceptance.
    A replacement an agent carries out is accepted by a HUMAN authorization it names (provenance 'authorization': a
    document whose CURRENT version the HUMAN appointed and that names the page and both artworks); that version is the
    successor's acceptance, and the agent is recorded as the one who carried it out. An agent's replacement without one
    writes no successor (None); an authorization that does not fit refuses the replacement. A work order the HUMAN
    authorized and accepted (provenance 'work_order') is such an authorization too: see work_order_acceptance."""
    d, _, base, _ = _page(w, page); art = new_state['registration']['source']; auth = about = None; more = []
    if provenance.get('actor') != 'HUMAN':
        need(not (provenance.get('authorization') and provenance.get('work_order')), 'AUTHORIZATION_AMBIGUOUS: name an order document or a work order, not both')
        if provenance.get('work_order'): auth, about, more = work_order_acceptance(w, provenance['work_order'], page, previous, art)
        elif provenance.get('authorization'): auth, about = authorization(w, provenance['authorization'], page, names=[previous['sha256'], art['sha256']], ordered=True)
        else: return None
    acc = put(w, 'ARTWORK_ACCEPTANCE', {'schema': ACCEPTANCE, 'page': page, 'decision': decision, 'phrase': check['phrase'], 'from': previous, 'to': art,
                                        'actor': provenance.get('actor'), 'channel': provenance.get('channel'), 'preview_digest': check['preview_digest'],
                                        **({'carried_out_by': 'AGENT', 'authorization': auth, 'authorization_document': about} if auth else {}),
                                        **({'claimed_human_instruction': provenance['claimed_human_instruction']} if 'claimed_human_instruction' in provenance else {})})
    ev = put(w, 'ARTWORK_CHECK', {'schema': EVIDENCE, 'page': page, 'check': {k: v for k, v in check.items() if k not in ('svg', 'phrase')}})
    rec = successor_record(art, previous['sha256'], auth or acc, [ev] + ([acc] if auth else []) + more, None, [r['id'] for r in new_state.get('regions', []) if isinstance(r, dict) and 'id' in r], about)
    return _check_successor(w, d, base, art, rec)['record']


def work_order_acceptance(w, wid, page, previous, art):
    """A work order as the HUMAN authorization of an agent's replacement: an artwork work order of this page that the
    HUMAN authorized and accepted in the Studio, whose accepted image is exactly the new artwork and whose bound source is
    exactly the artwork it replaces (the repair source). Returns (the HUMAN's acceptance event, what it is, evidence)."""
    from . import work_orders as wo
    st = wo.Orders(w); o = st.order(wid); ev = st.events(wid)
    need(o['operation'] in wo.PRODUCTION and o['scope'].get('page') == page, f'WORK_ORDER_DOES_NOT_AUTHORIZE_IT: {wid} is no repair, rework or normalization work order of {page} (accepting one of those says that Codex may put its image on the page)')
    flow = [e['state'] for e in ev]; human = {'REVIEWED', 'AUTHORIZED', 'ACCEPTED'}
    need(flow == ['PREPARED', 'REVIEWED', 'AUTHORIZED', 'EXECUTING', 'RESULT_READY', 'VALIDATED', 'ACCEPTED'] and all(e.get('actor') == 'HUMAN' and e.get('channel') == 'HUMAN_LOCAL_BROWSER_SESSION' for e in ev if e['state'] in human),
         f'WORK_ORDER_DOES_NOT_AUTHORIZE_IT: {wid} was not reviewed, authorized and accepted by the HUMAN in the Studio, in that order')
    need(all(e.get('order_sha256') == o['order_sha256'] for e in ev if e['state'] in human), f'WORK_ORDER_DOES_NOT_AUTHORIZE_IT: {wid} is not the work order the HUMAN reviewed, authorized and accepted')
    acc = ev[-1]
    for x in draft_store.history(w.page_dir(page) / 'draft'):
        need((x.get('provenance') or {}).get('work_order') != wid, f'WORK_ORDER_ALREADY_USED: {wid} already put its image on {page}; a new try needs a new work order')
    need(((acc.get('effect') or {}).get('artwork_candidate') or {}).get('sha256') == art['sha256'], f'WORK_ORDER_DOES_NOT_AUTHORIZE_IT: the artwork {wid} accepted is not this one')
    need(o['source'].get('artwork_sha256') == previous['sha256'], f'WORK_ORDER_DOES_NOT_AUTHORIZE_IT: {wid} started from another artwork than the one it would replace')
    rec = st.rec(wid); rel = lambda p: p.relative_to(w.root).as_posix(); f = rec / 'events' / f"{acc['n']:04d}.json"
    ref = lambda p: {'path': rel(p), 'sha256': sha(p.read_bytes())}
    return ref(f), {'work_order': wid, 'operation': o['operation'], 'accepted_event': acc['n']}, [ref(rec / 'WORK_ORDER.json')] + ([ref(rec / 'RESULT.json')] if (rec / 'RESULT.json').is_file() else [])


def listing(w):
    """Every record under sources/authority/ with its kind, page and what it names; a changed file is reported."""
    d = w.root / FOLDER; out = []
    if d.is_dir():
        w.within(d, 'authority records')
        for p in sorted(d.glob('*.json')):
            rel = f'{FOLDER}/{p.name}'; kind, _, h = p.stem.rpartition('_')
            try:
                data = p.read_bytes(); ok = not safe_files.is_link(p) and sha(data) == h; r = json.loads(data) if ok else {}
            except (OSError, ValueError): ok, r = False, {}
            about = r.get('authorization_document') or r.get('acceptance_document'); still = None
            if isinstance(about, dict) and 'document' in about:
                try: cur = documents.Store(w.root).current(about.get('document')); still = bool(cur and cur.get('by') == 'HUMAN_DECISION' and cur.get('version_id') == about.get('version_id'))
                except ValueError: still = False
            out.append({'path': rel, 'kind': kind, 'intact': ok, **({'authorization_still_current': still} if still is not None else {}), **({k: r.get(k) for k in ('schema', 'page', 'parent_source_sha256', 'source_sha256', 'changes', 'retained_regions') if k in r}),
                        **({'entries': len(r['entries'])} if isinstance(r.get('entries'), list) else {}), **({'names_extension': r['dialogue_extension']['path']} if isinstance(r.get('dialogue_extension'), dict) else {})})
    return {'records': out, 'note': 'Records only: none of them is appointed on a page by the Studio, and none approves anything. A later appointment of the authorization document does not revoke a record; authorization_still_current says whether its version is still CURRENT.'}
