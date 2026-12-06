"""Production state and batch preflight (WP06, P1: PRD-006, PRD-008, PRD-009/010, PRD-011). See docs/PRODUCTION-STATE.md.

- The production state is the current production pointer, compiled from the records: every book page (the appointed
  page map's rows and the project's numbered pages) with its page id, its stage, its approval, its artwork, its work
  orders and its runs. It is computed on every read and bound by one hash; nothing stores it.
- The batch preflight checks a set of target pages for one kind of work order, all of them, and never stops at the
  first problem: each page gets its blockers and warnings. A page with no blocker gets its closure: exactly what a work
  order would be bound to (story version, page head or preparation, approved composition, numbering, every input with
  its hash, the reference plan), from the same fail-closed assembly that prepares the work order, run without writing.
- Preparing a batch prepares one work order per ready page, nothing else. Each still needs the HUMAN's review and
  authorization; nothing is authorized, generated or decided here."""
import json
from sandwich_lettering.english import said
from . import numbering, production, workspace as ws, work_orders as wo
from .approvals import Approvals

STATE, PREFLIGHT = 'SANDWICH_PRODUCTION_STATE/v1', 'SANDWICH_BATCH_PREFLIGHT/v1'
OPEN = ('PREPARED', 'REVIEWED', 'AUTHORIZED', 'EXECUTING', 'RESULT_READY', 'VALIDATED')
MAX_BATCH, MAX_OPEN = 24, 20
BATCH_OPS = tuple(k for k in wo.OPERATIONS if k != 'STORY_HANDOFF_IMPORT')


def _orders(w):
    out = []
    for x in wo.Orders(w).list()['work_orders']:
        o = x['order']; out.append({'id': o['id'], 'operation': o['operation'], 'state': x['state'], 'page': o['scope'].get('page'), 'book_page': o['scope'].get('book_page'), 'new_page': o['scope'].get('new_page'),
                                    'current': x['currentness'].get('current')})
    return out


def _map_rows(w):
    from . import documents as dm
    maps, _, _ = production._appointed(dm.Store(w.root), 'PAGE_MAP')
    if len(maps) != 1: return None, maps
    try: return {r['page']: r for r in dm.page_map(maps[0]['text'])['pages']}, maps
    except ValueError: return None, maps


def state(w):
    """The current production pointer: one entry per book page, then the pages that have no book number."""
    from . import runs as runs_mod
    nums = numbering.numbers(w); epoch = numbering.current(w); rows, maps = _map_rows(w); orders = _orders(w); A = Approvals(w); R = runs_mod.Runs(w)
    by_n = {}
    for p, n in nums.items(): by_n.setdefault(n, []).append(p)
    out = []
    for n in sorted(set(by_n) | set(rows or {})):
        ids = by_n.get(n, []); inproj = [p for p in ids if p in w.config['pages']]; e = {'book_page': n, 'page': ids[0] if len(ids) == 1 else None, 'in_project': bool(inproj), 'in_page_map': bool(rows and n in rows)}
        if rows and n in rows: e['panels'] = rows[n].get('panels')
        if len(ids) > 1: e['problem'] = 'BOOK_PAGE_NUMBER_TWICE: ' + ', '.join(ids)
        if ids and not inproj: e['reserved'] = ids[0]
        mine = [o for o in orders if (o['page'] and o['page'] in ids) or (o['new_page'] in ids if o['new_page'] in nums else o['book_page'] == n)]  # a new page's orders follow its id across numberings
        e['work_orders'] = [{k: o[k] for k in ('id', 'operation', 'state', 'current')} for o in mine]
        try:
            if len(inproj) == 1:
                p = inproj[0]; h = A.head(p); f = A.final_status(p); e.update(approval=h['status'], final=f['status'], artwork_sha256=w.current_source(p)['sha256'], runs=len(R.list(p)['runs']))
                e['stage'] = 'FINAL' if f['status'] == 'FINAL_APPOINTED' else 'SELECTED' if h['status'] == 'HUMAN_REVIEW_APPROVED' else 'LETTERING'
            else:
                acc = lambda op: any(o['operation'] == op and o['state'] == 'ACCEPTED' for o in mine)
                e['stage'] = 'ART_ACCEPTED' if acc(wo.FROM_DIRECTION) else 'COMPOSITION_APPROVED' if acc(wo.COMPOSITION) else 'IN_WORK' if any(o['state'] in OPEN for o in mine) else 'PLANNED'
        except (OSError, ValueError, KeyError, TypeError) as ex: e['stage'] = 'UNREADABLE'; e['problem'] = said(ex)[:200]
        e['open_work_orders'] = sum(o['state'] in OPEN for o in mine); out.append(e)
    loose = [p for p in w.page_ids() if p not in nums]
    body = {'schema': STATE, 'project_id': w.config['project_id'], 'numbering': epoch and {'epoch': epoch['n'], 'epoch_sha256': epoch['epoch_sha256']},
            'page_map': maps[0]['document'] + ' ' + maps[0]['label'] if len(maps) == 1 else None, 'page_map_note': None if len(maps) == 1 else ('PAGE_MAP_NOT_APPOINTED' if not maps else 'PAGE_MAP_AMBIGUOUS'),
            'pages': out, 'pages_without_book_number': loose}
    stages = {}
    for e in out: stages[e['stage']] = stages.get(e['stage'], 0) + 1
    return dict(body, state_sha256=ws.digest(body), stages=stages, note='Compiled from the records now; read only. Nothing here is a decision.')


def targets(w, operation, pages):
    """The target pages: book numbers ('4-8', '4,6') or page ids for page work orders; the next page when none is given."""
    book = operation in wo.BOOK_PAGE_OPS; out = []
    if pages is None or str(pages).strip() == '':
        wo.need(book, 'PAGES_REQUIRED: name the pages (ids, or book numbers such as 4-8)'); return [None]
    nums = numbering.numbers(w)
    for part in str(pages).split(','):
        t = part.strip(); a, _, b = t.partition('-')
        if a.isdigit() and (not b or b.isdigit()):
            lo, hi = int(a), int(b or a); wo.need(1 <= lo <= hi <= 9999 and hi - lo < MAX_BATCH, 'PAGES_INVALID: ' + t[:40])
            for n in range(lo, hi + 1):
                if book: out.append(n)
                else:
                    ids = [p for p, k in nums.items() if k == n and p in w.config['pages']]; out.append(ids[0] if len(ids) == 1 else f'#{n}')
        else: wo.need(not book and t in w.config['pages'], 'PAGES_INVALID: ' + t[:60] + (' (book numbers for this work order)' if book else ' is no page of the project')); out.append(t)
    wo.need(0 < len(out) <= MAX_BATCH and len(set(out)) == len(out), f'PAGES_INVALID: 1 to {MAX_BATCH} different pages')
    return out


def closure(o):
    """What a work order is bound to, without its own id and times: equal for the same sources."""
    keep = {k: o[k] for k in ('operation', 'scope', 'source', 'inputs', 'references', 'deliverables', 'note') if k in o}
    return json.loads(json.dumps(keep).replace(o['id'], '<WORK_ORDER>'))


def preflight(w, operation, pages=None, cast=None, reference_limit=None, note=None, region=None, repair_source=None):
    """Every target page checked; never stops at the first problem. Writes nothing."""
    wo.need(operation in BATCH_OPS, 'PREFLIGHT_OPERATION_INVALID: ' + ', '.join(BATCH_OPS)); book = operation in wo.BOOK_PAGE_OPS
    O = wo.Orders(w); orders = _orders(w); results = []
    for t in targets(w, operation, pages):
        r = {'target': t, 'book_page': None, 'page': None, 'blockers': [], 'warnings': []}
        try:
            if book:
                prep = production.prepare(w, t); r.update(book_page=prep['book_page'], page=prep['page'])
                r['blockers'] += prep['blockers']; r['warnings'] += prep['warnings'] + prep['direction_notes'] + prep['composition_notes']
                if prep['page_in_project']: r['blockers'].append(f"PAGE_ALREADY_IN_PROJECT: {prep['page']}; a rework of it is PAGE_REWORK")
                if operation == wo.FROM_DIRECTION and not prep['composition'] and not prep['blockers']: r['warnings'].append('NO_APPROVED_COMPOSITION: the artwork is drawn from the direction alone (advice; a COMPOSITION_PROPOSAL can come first)')
                same = [o for o in orders if o['operation'] == operation and o['book_page'] == prep['book_page'] and o['state'] in OPEN]
            else:
                if isinstance(t, str) and t.startswith('#'): r['book_page'] = int(t[1:]); r['blockers'].append(f'PAGE_NOT_IN_PROJECT: no single project page is book page {t[1:]}'); results.append(r); continue
                r['page'] = t; r['book_page'] = numbering.numbers(w).get(t); same = [o for o in orders if o['operation'] == operation and o['page'] == t and o['state'] in OPEN]
            for o in same: r['blockers'].append(f"WORK_ORDER_ALREADY_OPEN: {o['id']} is {o['state']}; the HUMAN finishes or rejects it first")
            if not r['blockers']:
                d = O.prepare(operation, None if book else t, note, actor='PREFLIGHT', book_page=t if book else None, cast=cast, reference_limit=reference_limit, region=region, repair_source=repair_source, dry=True)['order']
                r['warnings'] += (d.get('references') or {}).get('warnings', []); c = closure(d); r['closure'] = c; r['closure_sha256'] = ws.digest(c)
        except (ValueError, OSError, KeyError, TypeError, IndexError) as ex: r['blockers'].append(said(ex)[:400])  # one page never stops the others
        r['ready'] = not r['blockers']; results.append(r)
    body = {'schema': PREFLIGHT, 'project_id': w.config['project_id'], 'operation': operation, 'cast': cast, 'reference_limit': reference_limit, 'pages': results}
    return dict(body, preflight_sha256=ws.digest(body), ready=[r['target'] for r in results if r['ready']], blocked=[r['target'] for r in results if not r['ready']],
                note='Read only: nothing was written or authorized. A ready page gets one work order with exactly its closure; the HUMAN still reviews and authorizes each one.')


def prepare_batch(w, operation, pages=None, cast=None, reference_limit=None, note=None, language=None, actor='AGENT'):
    """One work order per ready page of the preflight (at most as many as may be open); each is checked again as it is
    prepared, and its closure is compared with the preflight's."""
    pf = preflight(w, operation, pages, cast, reference_limit, note); O = wo.Orders(w); book = operation in wo.BOOK_PAGE_OPS
    room = MAX_OPEN - sum(x['state'] in ('PREPARED', 'REVIEWED') for x in O.list()['work_orders']); made, skipped = [], []
    for r in pf['pages']:
        if not r['ready']: skipped.append({'target': r['target'], 'blockers': r['blockers']}); continue
        if room <= 0: skipped.append({'target': r['target'], 'blockers': ['TOO_MANY_OPEN_WORK_ORDERS: the HUMAN must authorize or reject some first']}); continue
        try:
            o = O.prepare(operation, None if book else r['target'], note, actor=actor, language=language, book_page=r['target'] if book else None, cast=cast, reference_limit=reference_limit)['order']; room -= 1
            made.append({'target': r['target'], 'id': o['id'], 'page': r['page'], 'book_page': r['book_page'], 'same_as_preflight': ws.digest(closure(o)) == r['closure_sha256']})
        except (ValueError, OSError, KeyError, TypeError) as ex: skipped.append({'target': r['target'], 'blockers': [said(ex)[:400]]})
    return {'operation': operation, 'preflight_sha256': pf['preflight_sha256'], 'prepared': made, 'not_prepared': skipped,
            'note': 'Prepared, not authorized. The HUMAN reviews and authorizes each work order in the Studio (or answers decision.request kind=WORK_ORDER_AUTHORIZE for each).'}
