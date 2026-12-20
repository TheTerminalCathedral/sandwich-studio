"""Book page numbering: renumbering and page insertion (WP06, P1: WRT-005). See docs/PAGE-NUMBERING.md.

A page keeps its id for ever; every record names it by that id. Its book number is, by default, the number at the end
of its id (PAGE_007 is book page 7). A numbering epoch, which only the HUMAN confirms (decision PAGE_NUMBERING), gives
pages other numbers and may reserve the id of a page still to be made (an insertion):

    sources/numbering/proposals/<SHA256>.json   what an agent proposed, content-addressed, decides nothing
    sources/numbering/epochs/<NNNN>.json        a confirmed epoch, written once, naming the previous epoch by hash

The epochs are the crosswalk between numberings: each lists every number it changed, from and to. Documents written for
the earlier numbering (the appointed page map and page direction packs) stop the preparation of the pages whose numbers
moved until the HUMAN appoints versions for the new numbering, or the proposal named them as already written for it.
Nothing is renamed, moved or rewritten: pages, drafts, approvals and work orders keep their ids."""
import json, re, time
from sandwich_lettering import safe_files
from . import documents as dm, import_contract as ic, workspace as ws

EPOCH, PROPOSAL = 'SANDWICH_NUMBERING_EPOCH/v1', 'SANDWICH_NUMBERING_PROPOSAL/v1'
NUMBER = re.compile(r'(?<![0-9])([0-9]{1,4})$')
MAX_PAGES = 2000
need = ic.need


def _bytes(v): return (json.dumps(v, indent=1, sort_keys=True, ensure_ascii=False) + '\n').encode('utf-8')


def suffix_number(page_id):
    if '_ALT_' in (page_id or ''): return None
    m = NUMBER.search(page_id or ''); return int(m.group(1)) if m else None


def base(w): return w.root / 'sources' / 'numbering'


def _numbers_ok(v):
    return isinstance(v, dict) and all(isinstance(k, str) and ws.PAGE_ID.match(k) and type(n) is int and 1 <= n <= 9999 for k, n in v.items()) and len(set(v.values())) == len(v)


def _changes_ok(v):
    return isinstance(v, list) and all(isinstance(c, dict) and set(c) == {'page', 'from', 'to'} and isinstance(c['page'], str) and (c['from'] is None or type(c['from']) is int) and (c['to'] is None or type(c['to']) is int) for c in v)


def _diff(now, new):
    moved_in = [{'page': p, 'from': now.get(p), 'to': n} for p, n in new.items() if now.get(p) != n]
    removed = [{'page': p, 'from': n, 'to': None} for p, n in now.items() if p not in new]
    return sorted(moved_in + removed, key=lambda c: (c['to'] is None, c['to'] or 0, c['page']))


def epochs(w):
    """Every confirmed epoch, checked: contiguous numbers, each names the previous one's hash. A damaged chain refuses."""
    d = base(w) / 'epochs'; out, prev = [], None
    for q in (base(w), d): need(not safe_files.is_link(q), 'NUMBERING_AREA_LINK_REFUSED')
    names = sorted(p.name for p in d.iterdir() if p.name.endswith('.json')) if d.is_dir() else []
    for n, name in enumerate(names, 1):
        need(name == f'{n:04d}.json', f'NUMBERING_DAMAGED: {name} is out of sequence; tell the HUMAN')
        need(not safe_files.is_link(d / name), 'NUMBERING_AREA_LINK_REFUSED')
        data = (d / name).read_bytes()
        try: e = json.loads(data)
        except ValueError: e = None
        need(isinstance(e, dict) and e.get('schema') == EPOCH and e.get('n') == n and e.get('previous') == prev and _numbers_ok(e.get('numbers')) and _changes_ok(e.get('changes')), f'NUMBERING_DAMAGED: epoch {n} does not follow epoch {n - 1} or has the wrong form; tell the HUMAN')
        from . import decisions
        need(decisions.confirmed(w.root, (e.get('decided') or {}).get('decision_request'), 'PAGE_NUMBERING', {'proposal_sha256': e.get('proposal_sha256')}), f'NUMBERING_DAMAGED: epoch {n} rests on no confirmed HUMAN decision; tell the HUMAN')
        prev = ic.sha(data); out.append(dict(e, epoch_sha256=prev))
    return out


def current(w):
    e = epochs(w); return e[-1] if e else None


def numbers(w, epoch=None):
    """{page id: book number} now: the epoch's numbers, then the number at the end of each other project page's id; and
    the ids the epoch reserved for pages not yet made. Pages explicitly retired to unnumbered history stay unnumbered."""
    e = current(w) if epoch is None else epoch; out = {}
    unnum = set((e or {}).get('unnumbered') or [])
    for p in w.page_ids():
        if p in unnum and p not in (e or {}).get('numbers', {}): continue
        n = (e or {}).get('numbers', {}).get(p, suffix_number(p)) if e else suffix_number(p)
        if n is not None: out[p] = n
    for p, n in ((e or {}).get('numbers') or {}).items():
        if p not in out and p not in w.config['pages']: out[p] = n  # reserved by an insertion
    return out


def by_number(w):
    out = {}
    for p, n in numbers(w).items(): out.setdefault(n, []).append(p)
    return out


def _appointed_documents(w):
    """{document: (version_id, decision_request)} of every appointed PAGE_MAP and PAGE_DIRECTION document."""
    s = dm.Store(w.root); out = {}
    for doc in s.ids():
        try:
            if s.document(doc)['type'] not in ('PAGE_MAP', 'PAGE_DIRECTION'): continue
            c = s.current(doc)
        except (OSError, ValueError, KeyError, TypeError): continue
        if c: out[doc] = [c['version_id'], c.get('decision_request')]
    return out


def _new_id(w, n, taken):
    near = sorted((abs(k - n), p) for p, k in numbers(w).items() if NUMBER.search(p))
    stem = f'PAGE_{n:03d}' if not near else (lambda p: p[:NUMBER.search(p).start()] + f'{n:0{len(NUMBER.search(p).group(1))}d}')(near[0][1])
    for c in [''] + [chr(k) for k in range(ord('B'), ord('Z') + 1)]:
        if stem + c not in taken: return stem + c
    raise ic.ImportContractError('PAGE_ID_UNAVAILABLE: ' + stem)


def propose(w, insert_at=None, numbers_text=None, reason='', numbered_documents=None, actor='AGENT'):
    """A proposal: insert a page at a number (the pages from it on move one on, and an id is reserved for the new page),
    or give pages other numbers ('PAGE_004=5,PAGE_005=4'). Checked, kept content-addressed; it decides nothing."""
    need((insert_at is None) != (numbers_text is None), 'NUMBERING_PROPOSAL_INVALID: give insert_at or numbers, not both')
    ic.text(reason, 'reason', 1000); e = current(w); now = numbers(w); new = dict(now); reserved = None
    if insert_at is not None:
        need(type(insert_at) is int and 1 <= insert_at <= 9999, 'NUMBERING_PROPOSAL_INVALID: insert_at is a book page from 1')
        for p, n in now.items():
            if n >= insert_at: new[p] = n + 1
        reserved = _new_id(w, insert_at, set(w.config['pages']) | set(now)); new[reserved] = insert_at
    else:
        need(isinstance(numbers_text, str) and 0 < len(numbers_text) <= 20000, 'NUMBERING_PROPOSAL_INVALID: numbers is PAGE=N, comma-separated')
        for part in numbers_text.split(','):
            m = re.fullmatch(r'\s*([A-Z][A-Z0-9_]{2,47})\s*=\s*([0-9]{1,4})\s*', part); need(m is not None, 'NUMBERING_PROPOSAL_INVALID: ' + part.strip()[:60])
            need(m.group(1) in w.config['pages'] or m.group(1) in now, 'NUMBERING_PAGE_UNKNOWN: ' + m.group(1)); need(int(m.group(2)) >= 1, 'NUMBERING_PROPOSAL_INVALID: numbers start at 1'); new[m.group(1)] = int(m.group(2))
    seen = {}
    for p, n in new.items(): need(n not in seen, f'NUMBERING_NUMBER_TWICE: {seen.get(n)} and {p} would both be book page {n}'); seen[n] = p
    need(len(new) <= MAX_PAGES, 'NUMBERING_TOO_MANY_PAGES'); changes = _diff(now, new)
    need(changes, 'NUMBERING_UNCHANGED: every page already has that number')
    docs = _appointed_documents(w); kept = sorted(set(numbered_documents or [])); need(set(kept) <= set(docs), 'NUMBERING_DOCUMENT_UNKNOWN: numbered_documents are appointed page maps or page direction packs')
    unnum = sorted(set((e or {}).get('unnumbered') or []) - set(new))
    body = {'schema': PROPOSAL, 'project_id': w.config['project_id'], 'base_epoch': e and e['epoch_sha256'], 'numbers': dict(sorted(new.items())), 'changes': changes, 'reserved': reserved,
            'insert_at': insert_at, 'reason': reason, 'numbered_documents': kept, 'proposed_by': actor, 'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            **({'unnumbered': unnum} if unnum else {})}
    data = _bytes(body); h = ic.sha(data); dest = base(w) / 'proposals' / f'{h}.json'
    if not dest.exists(): safe_files.put(dest, data)
    return dict(body, proposal_sha256=h)


def proposal(w, h):
    need(ws.is_hash(h), 'NUMBERING_PROPOSAL_INVALID'); p = base(w) / 'proposals' / f'{h}.json'; need(p.is_file() and not safe_files.is_link(p), 'NUMBERING_PROPOSAL_NOT_FOUND')
    data = p.read_bytes(); need(ic.sha(data) == h, 'NUMBERING_PROPOSAL_CHANGED'); r = json.loads(data); need(r.get('schema') == PROPOSAL and r.get('project_id') == w.config['project_id'], 'NUMBERING_PROPOSAL_CHANGED'); return r


def facts(w, h):
    """What the HUMAN decides (recomputed at every look and at the answer): the changes, the reserved id, and the
    documents that are for the earlier numbering."""
    r = proposal(w, h); e = current(w); need(r['base_epoch'] == (e and e['epoch_sha256']), 'NUMBERING_CHANGED_SINCE_PROPOSED: propose again')
    need(_numbers_ok(r.get('numbers')) and _changes_ok(r.get('changes')), 'NUMBERING_PROPOSAL_INVALID: its numbers have the wrong form')
    now = numbers(w); unnum = set(r.get('unnumbered') or [])
    need(_diff(now, r['numbers']) == r['changes'] and all(p in r['numbers'] or p in unnum for p in now), 'NUMBERING_CHANGED_SINCE_PROPOSED: propose again (what it changes is computed again from its numbers)')
    need(r['reserved'] is None or r['reserved'] not in w.config['pages'], 'NUMBERING_CHANGED_SINCE_PROPOSED: the reserved id is a page now')
    docs = _appointed_documents(w)
    return {'proposal_sha256': h, 'base_epoch': r['base_epoch'], 'changes': r['changes'], 'reserved': r['reserved'], 'insert_at': r['insert_at'], 'reason': r['reason'],
            'documents_for_earlier_numbering': sorted(d for d in docs if d not in r['numbered_documents']), 'numbered_documents': r['numbered_documents'], 'documents': docs,
            **({'unnumbered': sorted(unnum)} if unnum else {})}


def confirm(w, f, decision_request, channel):
    """HUMAN channel only (the decision flow): write the next epoch from exactly these facts."""
    need(channel == 'HUMAN_LOCAL_BROWSER_SESSION', 'NUMBERING_REQUIRES_HUMAN_CHANNEL'); now = facts(w, f['proposal_sha256']); need(now == f, 'NUMBERING_CHANGED_SINCE_PROPOSED: propose again')
    r = proposal(w, f['proposal_sha256']); all_ = epochs(w); n = len(all_) + 1
    e = {'schema': EPOCH, 'n': n, 'previous': all_[-1]['epoch_sha256'] if all_ else None, 'numbers': r['numbers'], 'changes': r['changes'], 'reserved': r['reserved'], 'insert_at': r['insert_at'], 'reason': r['reason'],
         'proposal_sha256': f['proposal_sha256'], 'documents_for_earlier_numbering': {d: f['documents'][d] for d in f['documents_for_earlier_numbering']},
         **({'unnumbered': r['unnumbered']} if r.get('unnumbered') else {}),
         'decided': {'by': 'HUMAN', 'channel': channel, 'decision_request': decision_request}, 'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    dest = base(w) / 'epochs' / f'{n:04d}.json'; need(not dest.exists(), 'NUMBERING_BUSY: another epoch was written; propose again')
    safe_files.put(dest, _bytes(e)); return {'epoch': n, 'changes': len(r['changes']), 'reserved': r['reserved']}


def moved(e):
    """Every number an epoch changed, from and to."""
    out = set()
    for c in (e or {}).get('changes', []): out |= {x for x in (c['from'], c['to']) if x is not None}
    return out


def earlier_document(w, e, doc):
    """Is this appointed document still the version that was appointed when the epoch was confirmed (written for the
    earlier numbering)?"""
    was = ((e or {}).get('documents_for_earlier_numbering') or {}).get(doc)
    if not was: return False
    try: c = dm.Store(w.root).current(doc)
    except (OSError, ValueError, KeyError, TypeError): return True
    return bool(c) and [c['version_id'], c.get('decision_request')] == was


def propose_alternate_swap(w, current_page, alternate_page, reason='', actor='AGENT'):
    """Propose promoting an unnumbered alternate draft into current_page's exact book number (issue #87).
    Moves current_page to unnumbered history while preserving all later book numbers, approvals, and history.
    Decides nothing until HUMAN confirms PAGE_NUMBERING."""
    ic.text(reason or f'Promote {alternate_page} into {current_page} book slot', 'reason', 1000)
    e = current(w); now = numbers(w)
    need(current_page in now, f'CURRENT_PAGE_HAS_NO_BOOK_NUMBER: {current_page}')
    need(alternate_page in w.config['pages'] and alternate_page != current_page, f'ALTERNATE_PAGE_UNKNOWN: {alternate_page}')
    need(alternate_page not in now, f'ALTERNATE_PAGE_ALREADY_NUMBERED: {alternate_page} is book page {now.get(alternate_page)}')
    slot = now[current_page]
    new = dict(now); del new[current_page]; new[alternate_page] = slot
    unnum = sorted((set((e or {}).get('unnumbered') or []) - {alternate_page}) | {current_page})
    changes = _diff(now, new)
    docs = _appointed_documents(w)
    body = {'schema': PROPOSAL, 'project_id': w.config['project_id'], 'base_epoch': e and e['epoch_sha256'],
            'numbers': dict(sorted(new.items())), 'unnumbered': unnum, 'changes': changes, 'reserved': None,
            'insert_at': None, 'reason': reason or f'Promote {alternate_page} into book page {slot} (replacing {current_page})',
            'numbered_documents': sorted(docs), 'proposed_by': actor,
            'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    data = _bytes(body); h = ic.sha(data); dest = base(w) / 'proposals' / f'{h}.json'
    if not dest.exists(): safe_files.put(dest, data)
    return dict(body, proposal_sha256=h)


def alternates(w, a, page_id):
    """Side-by-side comparison data for a page and any unnumbered alternate drafts (<page_id>_ALT_<n>). Reads only."""
    import urllib.parse
    need(page_id in w.config['pages'], 'PAGE_NOT_FOUND')
    nums = numbers(w)
    def _card(pid):
        pg = w.page(pid); ap_h = a.head(pid); saved = [r for r in pg['saved_revisions'] if r['verified']]
        img = f"/page/{pid}/version/{ap_h['version_id']}/REVIEW.png" if ap_h.get('status') == 'HUMAN_REVIEW_APPROVED' and ap_h.get('version_id') else (f"/page/{pid}/export/{saved[-1]['state_hash']}/REVIEW.png" if saved else '/asset?path=' + urllib.parse.quote(w.current_source(pid)['path'], safe=''))
        return {'page': pid, 'title': w.config['pages'][pid]['title'], 'book_page': nums.get(pid), 'draft_revision': pg['lettering']['head']['revision'] if pg['lettering']['head'] else None, 'approval': ap_h.get('status'), 'image': img}
    prefix = page_id + '_ALT_'
    alts = [_card(p) for p in w.page_ids() if p != page_id and (p.startswith(prefix) or (p not in nums and page_id.startswith(p + '_ALT_')))]
    return {'current': _card(page_id), 'alternates': alts, 'note': 'Read only. Promoting an alternate is a HUMAN PAGE_NUMBERING decision; earlier drafts and approvals stay in history.'}


def show(w):
    es = epochs(w)
    return {'numbers': numbers(w), 'epochs': [{k: x.get(k) for k in ('n', 'changes', 'reserved', 'insert_at', 'reason', 'documents_for_earlier_numbering', 'decided', 'created_utc', 'epoch_sha256')} for x in es],
            'note': 'Book numbers by page id. A page keeps its id; only the HUMAN confirms a new numbering (decision PAGE_NUMBERING). The epochs are the crosswalk between numberings.'}
