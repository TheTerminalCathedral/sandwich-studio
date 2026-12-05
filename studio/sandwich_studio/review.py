"""What a creator looks at before deciding about a page: the page before, the page after, what changed in one sentence.

Both pictures come from verified, committed revisions: an immutable review version, or a complete saved preview. AFTER is
always the current draft. If the current draft has no preview of its own, there is no AFTER, and nothing older is shown in
its place. Nothing here decides anything. Looking, ticking and approving are three different things and recorded as such."""
from sandwich_lettering import export_store
from sandwich_lettering.english import said
from . import workspace as ws

RESEARCH = 'RESEARCH_METRIC_NOT_PRODUCTION_HARD_LIMIT'
PLAIN = {'TAIL_LOCALITY_POLICY_UNRESOLVED': 'A balloon tail is long. Check that it is clear who speaks.', 'TEXT_OVERFLOW': 'Text does not fit in its balloon.', 'PANEL_BOUNDARY_VIOLATION': 'A balloon is outside its panel.',
         'TAIL_PANEL_BOUNDARY_VIOLATION': 'A balloon tail leaves its panel.', 'TAIL_TIP_INSIDE_OWN_BODY': 'A balloon tail points into its own balloon.', 'AMBIGUOUS_SPEAKER_OWNERSHIP': 'A balloon points closer to somebody else than to its speaker.'}
NAMED = {'text', 'origin_micropt', 'panel', 'width_micropt', 'body_scale_ppm', 'expressive', 'locks', 'provenance', 'protected_properties'}


FIRST = 'There is no earlier, different version of this page to compare with.'; LOST = 'There is an earlier version of this page, but its picture is not available, so there is nothing to compare with.'
TOLD = {'balloons', 'registration', 'registration_hash', 'bubble_layer_order', 'bubble_connections', 'expressive_overrides', 'font', 'font_pt', 'padding_pt', 'style', 'status'}


def research(f):
    d = f.get('detail'); return f.get('level') != 'HARD_INVALID' and isinstance(d, dict) and d.get('classification') == RESEARCH


TECHNICAL = ('UNSUPPORTED_STATE_FEATURE',)  # the page cannot be drawn as it is saved: integrity, not taste


def advisory(checks):
    """The HUMAN has the final creative authority: only a technical finding blocks an approval. Every creative finding,
    HARD ones included (collisions, protected regions, panel bounds, text overflow), is shown, explained and must be
    acknowledged by the HUMAN, who may approve anyway; it stays in the record as acknowledged, never as resolved."""
    b = list(checks.get('blockers', [])); tech = [f for f in b if f.get('code') in TECHNICAL]
    return dict(checks, blockers=tech, warnings=[f for f in b if f.get('code') not in TECHNICAL] + list(checks.get('warnings', [])))


def split(warnings): return [f for f in warnings if not research(f)], [f for f in warnings if research(f)]


def name(b):
    t = ' '.join(b['text'].split()); return f'balloon {b.get("order", "")} (“{t[:28] + ("…" if len(t) > 28 else "")}”)'


def cap(t): return t[:1].upper() + t[1:]


def note(f, state):
    who = ', '.join(name(b) for b in state['balloons'] if b['id'] in (f.get('objects') or []))
    return {'text': PLAIN.get(f['code'], f['code'].replace('_', ' ').capitalize() + '.') + (' ' + cap(who) + '.' if who else ''), 'code': f['code'], 'level': f['level']}


def did(a, b):
    out = []

    def ch(k): return a.get(k) != b.get(k)
    if ch('text'): out.append('has other text')
    if ch('origin_micropt') or ch('panel'): out.append('moved')
    if ch('width_micropt'): out.append('is wider' if (b.get('width_micropt') or 0) > (a.get('width_micropt') or 0) else 'is narrower')
    if a.get('body_scale_ppm', 1000000) != b.get('body_scale_ppm', 1000000): out.append('is larger' if b.get('body_scale_ppm', 1000000) > a.get('body_scale_ppm', 1000000) else 'is smaller')
    other = {k for k in set(a) | set(b) if k not in NAMED and ch(k)}
    if any('tail' in k for k in other): out.append('has another tail')
    if ch('expressive'): out.append('has another style')
    if ch('locks'): out.append('was locked or unlocked')
    if any('tail' not in k for k in other): out.append('was adjusted')
    return out


def summary(a, b):
    """One sentence about two states of a page, worked out from the states themselves."""
    if a is None: return FIRST
    was = {x['id']: x for x in a['balloons']}; now = {x['id']: x for x in b['balloons']}; out = []
    if a['registration']['source'] != b['registration']['source']: out.append('the artwork was replaced')
    for i, x in now.items():
        if i not in was: out.append(name(x) + ' is new')
        else:
            d = did(was[i], x)
            if d: out.append(name(x) + ' ' + ' and '.join(d))
    out += [name(x) + ' was removed' for i, x in was.items() if i not in now]
    if a.get('bubble_layer_order') != b.get('bubble_layer_order'): out.append('balloons are stacked in another order')
    if a.get('bubble_connections') != b.get('bubble_connections'): out.append('balloons are connected differently')
    if any(a.get(k) != b.get(k) for k in ('expressive_overrides', 'font', 'font_pt', 'padding_pt', 'style')): out.append('the lettering style changed')
    if not out: return 'Nothing in the lettering or artwork changed.' if all(a.get(k) == b.get(k) for k in set(a) | set(b)) else 'The page changed in a way that is not described here. Compare the pictures.'
    if any(a.get(k) != b.get(k) for k in (set(a) | set(b)) - TOLD): out.append('other things on the page changed too')
    more = len(out) - 4
    return cap('; '.join(out[:4]) + (f'; and {more} more change{"s" if more > 1 else ""}' if more > 0 else '') + '.')


def before(w, A, page, st, after, vid):
    """The latest approved version; otherwise the latest earlier picture (a saved preview or a prepared version); or None.
    A picture that fails its check is not shown."""
    out = []; h = st.get('version_id'); d = A.folder(page) / 'versions'

    def version(name_, what):
        v, p = A.version(page, name_); return {'what': what, 'revision': v['editor_revision'], 'image': f'/page/{page}/version/{name_}/REVIEW.png', 'picture': v['files']['REVIEW.png'], 'state': ws.read_json(p / 'state.json'), 'order': (v['editor_revision'], v['created_utc'])}
    if h and h != vid: return version(h, 'APPROVED' if st['status'] == 'HUMAN_REVIEW_APPROVED' else 'APPROVED_EARLIER')
    if h and st['status'] == 'HUMAN_REVIEW_APPROVED': return None
    for x in (d.iterdir() if d.is_dir() else ()):
        if x.name == vid or not ws.is_hash(x.name): continue
        try: out.append(version(x.name, 'PREPARED_EARLIER'))
        except (OSError, ValueError, KeyError, TypeError): continue
    for r in w.page(page)['saved_revisions']:
        if not (r['verified'] and type(r['head_revision']) is int and r['head_revision'] < after['revision'] and r['state_hash'] != after['hash']): continue
        c = export_store.complete(export_store.locate(w.page_dir(page) / 'exports', r['state_hash']), r['state_hash'])
        if c: out.append({'what': 'EARLIER_PREVIEW', 'revision': r['head_revision'], 'image': f'/page/{page}/export/{r["state_hash"]}/REVIEW.png', 'picture': c['files']['REVIEW.png'].upper(), 'state': w._snapshot(w.page_dir(page), r['state_hash']), 'order': (r['head_revision'], float('inf'))})
    return max(out, key=lambda o: o['order']) if out else None


def current_version(A, page, h):
    """The prepared version of exactly this draft. A damaged version of another draft is not in the way; a damaged one of this draft is an error."""
    d = A.folder(page) / 'versions'; best = None
    for x in (d.iterdir() if d.is_dir() else ()):
        if not ws.is_hash(x.name): continue
        try: v = ws.read_json(x / 'VERSION.json'); i = v['identity']; mine = i['state_hash'] == h['hash'] and v['editor_revision'] == h['revision']
        except (OSError, ValueError, KeyError, TypeError): continue
        if mine:
            v = A.version(page, x.name)[0] | {'version_id': x.name}
            if best is None or v['created_utc'] > best['created_utc']: best = v
    return best


def earlier(w, A, page, h, vid):
    """Is another version or preview known, also if its picture cannot be shown?"""
    pg = w.page(page); d = A.folder(page) / 'versions'
    return any(r.get('state_hash') != h['hash'] for r in pg['incomplete_previews'] + pg['saved_revisions']) or any(ws.is_hash(x.name) and x.name != vid for x in (d.iterdir() if d.is_dir() else ()))


def told(b, now, picture):
    """One sentence about BEFORE and AFTER: from the states, and from the pictures where the states are the same."""
    if b is None: return FIRST
    if b['state'] != now: return summary(b['state'], now)
    who = {'APPROVED': 'the version you approved (revision {})', 'APPROVED_EARLIER': 'revision {}, whose approval you withdrew', 'PREPARED_EARLIER': 'revision {}, which was prepared for review earlier'}.get(b['what'], 'revision {}').format(b['revision'])
    return f'This looks the same as {who}.' if b['picture'] == picture else f'The lettering and artwork are the same as {who}, but the picture was drawn differently. Compare the two.'


def look(w, A, page, prepare=False, decisions=None):
    """The review of a page's current draft. `prepare` files the immutable review version (never an approval)."""
    w.page_dir(page); st = A.status(page)
    out = {'page': page, 'title': w.config['pages'][page]['title'], 'approval': {k: st.get(k) for k in ('status', 'revision', 'hash', 'version_id', 'decision_state', 'output_state', 'output_note')}, 'approved_revision': st.get('approved_editor_revision'),
           'before': None, 'after': None, 'summary': None, 'can_approve': False, 'blockers': [], 'warnings': [], 'notes': [], 'request': None, 'problem': None}
    try: h, s, _ = A.current_draft(page)
    except ws.WorkspaceError as ex: return dict(out, state='NO_DRAFT' if 'NO_LETTERING_DRAFT' in said(ex) else 'NOT_REVIEWABLE', problem=said(ex))
    out['draft'] = {'revision': h['revision'], 'state_hash': h['hash']}
    v = current_version(A, page, h)
    if v is None and prepare:
        try: v = A.prepare(page, h['hash'], h['revision'])
        except ws.WorkspaceError as ex: return dict(out, state='PREVIEW_NEEDED' if said(ex).startswith(('SAVE_CHECKPOINT_FIRST', 'EXPORT_VERSION_MISMATCH')) else 'NOT_REVIEWABLE', problem=said(ex))
    if v is None: return dict(out, state='PREVIEW_NEEDED')
    out['after'] = {'what': 'CURRENT_DRAFT', 'revision': h['revision'], 'version_id': v['version_id'], 'image': f'/page/{page}/version/{v["version_id"]}/REVIEW.png'}
    b = before(w, A, page, st, h, v['version_id']); out['before'] = b and {k: b[k] for k in ('what', 'revision', 'image')}; same = st['status'] == 'HUMAN_REVIEW_APPROVED' and st['version_id'] == v['version_id']; ck = advisory(v['checks']); must, shown = split(ck['warnings'])
    again = st['status'] == 'WITHDRAWN' and st['version_id'] == v['version_id']; lost = b is None and not same and earlier(w, A, page, h, v['version_id'])
    out.update(earlier_unavailable=lost, summary=('This is the version you approved.' if same else ('This is the version whose approval you withdrew. ' if again else '') + (LOST if lost else '' if again and b is None else told(b, s, v['files']['REVIEW.png']))).strip(), blockers=[note(f, s) for f in ck['blockers']], warnings=[note(f, s) for f in must], notes=[note(f, s) for f in shown],
               state='ALREADY_APPROVED' if same else 'WAITING_FOR_YOU', can_approve=not same and not ck['blockers'] and st.get('output_state') != 'RECOVERY_REQUIRED')
    for d in reversed(decisions.list() if decisions else []):
        if d['state'] == 'OPEN' and d['request']['kind'] == 'PAGE_SELECT' and d['request']['facts']['version_id'] == v['version_id']: out['request'] = {k: d['request'][k] for k in ('id', 'request_sha256', 'note', 'requested_by')}; break
    return out
