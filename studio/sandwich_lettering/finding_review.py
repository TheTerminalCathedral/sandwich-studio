"""Finding review (WP05, P0): the HUMAN can mark a WARNING finding of a page as kept on purpose, and reopen it.

A review decision is kept in the page's draft state, `lettering_review_decisions` (a field the engine already carries),
so it has the draft's history, undo and redo like every other edit:

    {"<finding id>": {"fingerprint": "<hex>", "decision": "INTENTIONAL_FINDING_ONLY", "actor": "HUMAN_UI",
                      "page_acceptance": false, "validator_waiver": false}}

- The finding id names the finding (its code, panel and objects). The fingerprint is a digest of the finding and of the
  balloons it names, as they are now. When either changes, the decision is STALE and the finding needs a new look.
- Only the HUMAN decides, through the Studio. An agent cannot keep or reopen a finding.
- A HARD_INVALID finding cannot be kept: it is fixed, not reviewed.
- A review decision accepts no page and waives no check. Counts, status and the approval rules stay as they are; a kept
  finding is only shown as reviewed.
- Decisions whose id names no finding of this checker (for example decisions recorded by an earlier checker, carried by an
  import) are kept unchanged and listed as not matched."""
import hashlib, json

DECISION = 'INTENTIONAL_FINDING_ONLY'
OPS = ('REVIEW_KEEP_INTENTIONAL', 'REVIEW_REOPEN')


def _h(v): return hashlib.sha256(json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')).hexdigest()


def finding_id(f):
    return _h({'code': f.get('code'), 'panel': f.get('panel'), 'objects': sorted(f.get('objects') or [])})


def fingerprint(state, f):
    named = set(f.get('objects') or [])
    return _h({'finding': {k: v for k, v in f.items() if k not in ('finding_id', 'review')},
               'balloons': [b for b in state.get('balloons', []) if b.get('id') in named]})


def decisions(state):
    d = state.get('lettering_review_decisions')
    return d if isinstance(d, dict) else {}


def decorate(state, scene):
    """The scene with a finding id and, where the HUMAN reviewed it, the review state on every finding. Changes no count."""
    d = decisions(state); found = set(); out = []
    for f in scene['findings']:
        f = dict(f); fid = finding_id(f); f['finding_id'] = fid; r = d.get(fid)
        if isinstance(r, dict) and r.get('decision') == DECISION:
            found.add(fid); f['review'] = {'state': 'KEPT_INTENTIONAL' if r.get('fingerprint') == fingerprint(state, f) else 'STALE', 'actor': r.get('actor')}
        out.append(f)
    return dict(scene, findings=out, review={'kept': sum(f.get('review', {}).get('state') == 'KEPT_INTENTIONAL' for f in out),
                                             'stale': sum(f.get('review', {}).get('state') == 'STALE' for f in out),
                                             'not_matched': sorted(k for k in d if k not in found)})


def mutate(state, q, scene, origin):
    """Apply a review operation to `state` (in place). `scene` is the current scene. Returns the provenance."""
    if origin != 'HUMAN_UI': raise ValueError('FINDING_REVIEW_IS_A_HUMAN_DECISION: only the HUMAN keeps or reopens a finding, in the Studio')
    fid = q.get('finding_id')
    if not isinstance(fid, str): raise ValueError('FINDING_NOT_FOUND')
    d = dict(decisions(state))
    if q['operation'] == 'REVIEW_KEEP_INTENTIONAL':
        f = next((f for f in scene['findings'] if finding_id(f) == fid), None)
        if f is None: raise ValueError('FINDING_NOT_FOUND: the page has no such finding now')
        if f.get('level') != 'WARNING': raise ValueError('FINDING_BLOCKS: a HARD_INVALID finding is fixed, not kept')
        d[fid] = {'fingerprint': fingerprint(state, f), 'decision': DECISION, 'actor': 'HUMAN_UI', 'page_acceptance': False, 'validator_waiver': False}
    else:
        if fid not in d: raise ValueError('FINDING_NOT_REVIEWED')
        d.pop(fid)
    if d: state['lettering_review_decisions'] = d
    else: state.pop('lettering_review_decisions', None)
    return {'actor': 'HUMAN', 'property': 'finding_review', 'finding_id': fid, 'decision': q['operation']}
