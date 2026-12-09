"""Finding review (WP05, P0): the HUMAN can mark a WARNING finding of a page as kept on purpose, and reopen it.

A review decision is kept in the page's draft state, `lettering_review_decisions` (a field the engine already carries),
so it has the draft's history, undo and redo like every other edit:

    {"<finding id>": {"fingerprint": "<hex>", "decision": "INTENTIONAL_FINDING_ONLY", "actor": "HUMAN_UI",
                      "page_acceptance": false, "validator_waiver": false}}

- The finding id names the finding: its code, panel, the balloons it names, the region it is about, and which one it is
  among findings that share all of these.
- The fingerprint is a digest of the finding, of the balloons it names, and of everything on the page that is not
  another balloon (regions, artwork, style, typography, connections, layers). When any of it changes, the decision is
  STALE and the finding needs a new look.
- A decision counts only when this draft's own history shows the HUMAN made it (an editor review by the HUMAN with that
  finding id and fingerprint). Any other entry, for example one carried by an imported page or recorded by an earlier
  checker, is CARRIED: kept unchanged and listed, never shown as kept.
- Only the HUMAN decides, through the Studio. An agent cannot keep or reopen a finding, nor undo or redo across one.
- The HUMAN has the final creative authority: a HARD_INVALID finding can be kept as intentional too. Only a technical
  finding (UNSUPPORTED_STATE_FEATURE: the page cannot be drawn as saved) cannot be kept; it is fixed.
- A review decision accepts no page and waives no check. Counts, status and the approval rules stay as they are; the
  review state is shown in the editor and the agent's view only, and is not part of exports or review versions."""
import hashlib, json

DECISION = 'INTENTIONAL_FINDING_ONLY'
OPS = ('REVIEW_KEEP_INTENTIONAL', 'REVIEW_REOPEN', 'REVIEW_KEEP_SELECTED')  # the last: several findings kept in one deliberate step (issue #61)
MAX_SELECTED = 50
PAGE_FIELDS = ('registration_hash', 'style', 'font', 'font_pt', 'padding_pt', 'regions', 'expressive_overrides', 'bubble_connections',
               'bubble_layer_order', 'panel_border_layer', 'panel_image_scales', 'panel_dialogue_extension', 'art_rebind_authority')


def _h(v): return hashlib.sha256(json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')).hexdigest()


def _key(f):
    d = f.get('detail'); region = d.get('region') if isinstance(d, dict) else None
    return {'code': f.get('code'), 'panel': f.get('panel'), 'objects': sorted(f.get('objects') or []), 'region': region}


def ids(findings):
    """The id of every finding, in order. Findings that share every key are told apart by their place among them."""
    seen, out = {}, []
    for f in findings:
        k = _h(_key(f)); n = seen.get(k, 0); seen[k] = n + 1; out.append(_h({'key': k, 'n': n}))
    return out


def fingerprint(state, f):
    named = set(f.get('objects') or [])
    return _h({'finding': {k: v for k, v in f.items() if k not in ('finding_id', 'review')},
               'balloons': [b for b in state.get('balloons', []) if b.get('id') in named], 'page': {k: state.get(k) for k in PAGE_FIELDS}})


def decisions(state):
    """The review record of the state; None when there is none. A record of another form is refused, never replaced."""
    d = state.get('lettering_review_decisions')
    if d is not None and not isinstance(d, dict): raise ValueError('FINDING_REVIEW_RECORD_FOREIGN: the page carries a review record of another form; it is kept as it is')
    return d


def made_here(history):
    """(finding id, fingerprint) of every keep the HUMAN made in this draft's own history."""
    out = set()
    for x in history:
        p = x.get('provenance') or {}
        if p.get('property') != 'finding_review' or p.get('actor') != 'HUMAN': continue
        if p.get('decision') == 'REVIEW_KEEP_INTENTIONAL': out.add((p.get('finding_id'), p.get('fingerprint')))
        if p.get('decision') == 'REVIEW_KEEP_SELECTED': out |= {(k[0], k[1]) for k in p.get('kept') or [] if isinstance(k, list) and len(k) == 2}
    return out


def decorate(state, scene, history):
    """A copy of the scene for the editor and the agent's view: a finding id and the review state on every finding.
    Changes no count."""
    try: d = decisions(state) or {}
    except ValueError: d = {}
    here = made_here(history); used = set(); out = []
    for f, fid in zip(scene['findings'], ids(scene['findings'])):
        f = dict(f, finding_id=fid); r = d.get(fid)
        if isinstance(r, dict) and r.get('decision') == DECISION and (fid, r.get('fingerprint')) in here:
            used.add(fid); f['review'] = {'state': 'KEPT_INTENTIONAL' if r['fingerprint'] == fingerprint(state, f) else 'STALE', 'actor': 'HUMAN'}
        out.append(f)
    return dict(scene, findings=out, review={'kept': sum(f.get('review', {}).get('state') == 'KEPT_INTENTIONAL' for f in out),
                                             'stale': sum(f.get('review', {}).get('state') == 'STALE' for f in out),
                                             'carried': sorted(k for k in d if k not in used),
                                             'record_foreign': state.get('lettering_review_decisions') is not None and not isinstance(state.get('lettering_review_decisions'), dict)})


def mutate(state, q, scene, origin):
    """Apply a review operation to `state` (in place). `scene` is the current, undecorated scene. Returns the provenance."""
    if origin != 'HUMAN_UI': raise ValueError('FINDING_REVIEW_IS_A_HUMAN_DECISION: only the HUMAN keeps or reopens a finding, in the Studio')
    if q['operation'] == 'REVIEW_KEEP_SELECTED':  # each selected finding on its own: kept if it is still there and may be kept, else skipped with why
        sel = q.get('finding_ids')
        if not (isinstance(sel, list) and 1 <= len(sel) <= MAX_SELECTED and all(isinstance(x, str) for x in sel) and len(set(sel)) == len(sel)): raise ValueError(f'FINDING_SELECTION_INVALID: 1 to {MAX_SELECTED} findings, each once')
        d = dict(decisions(state) or {}); now = dict(zip(ids(scene['findings']), scene['findings'])); kept, skipped = [], []
        for fid in sel:
            f = now.get(fid)
            if f is None: skipped.append([fid, 'FINDING_NOT_FOUND: the page has no such finding now']); continue
            if f.get('code') == 'UNSUPPORTED_STATE_FEATURE': skipped.append([fid, 'FINDING_BLOCKS: a technical finding is fixed, not kept']); continue
            if fid in d: skipped.append([fid, 'FINDING_ALREADY_REVIEWED' if isinstance(d[fid], dict) and d[fid].get('decision') == DECISION else 'FINDING_REVIEW_RECORD_FOREIGN']); continue
            d[fid] = {'fingerprint': fingerprint(state, f), 'decision': DECISION, 'actor': 'HUMAN_UI', 'page_acceptance': False, 'validator_waiver': False}; kept.append([fid, d[fid]['fingerprint']])
        if not kept: raise ValueError('FINDING_NOTHING_TO_KEEP: none of the selected findings can be kept now: ' + '; '.join(r for _, r in skipped[:3]))
        state['lettering_review_decisions'] = d
        return {'actor': 'HUMAN', 'property': 'finding_review', 'decision': 'REVIEW_KEEP_SELECTED', 'kept': kept, 'skipped': skipped}
    fid = q.get('finding_id')
    if not isinstance(fid, str): raise ValueError('FINDING_NOT_FOUND')
    d = dict(decisions(state) or {}); prov = {'actor': 'HUMAN', 'property': 'finding_review', 'finding_id': fid, 'decision': q['operation']}
    if q['operation'] == 'REVIEW_KEEP_INTENTIONAL':
        f = next((f for f, i in zip(scene['findings'], ids(scene['findings'])) if i == fid), None)
        if f is None: raise ValueError('FINDING_NOT_FOUND: the page has no such finding now')
        if f.get('code') == 'UNSUPPORTED_STATE_FEATURE': raise ValueError('FINDING_BLOCKS: a technical finding is fixed, not kept')
        if fid in d and not (isinstance(d[fid], dict) and d[fid].get('decision') == DECISION): raise ValueError('FINDING_REVIEW_RECORD_FOREIGN: an entry of another checker has this id; reopen it first')
        d[fid] = {'fingerprint': fingerprint(state, f), 'decision': DECISION, 'actor': 'HUMAN_UI', 'page_acceptance': False, 'validator_waiver': False}
        prov['fingerprint'] = d[fid]['fingerprint']
    else:
        if fid not in d: raise ValueError('FINDING_NOT_REVIEWED')
        d.pop(fid)
    if d: state['lettering_review_decisions'] = d
    else: state.pop('lettering_review_decisions', None)
    return prov
