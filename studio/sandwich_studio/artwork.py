"""Replace artwork, keep lettering: Studio side of one bounded HUMAN decision on one existing page draft.

  list     the content-addressed PNG/JPEG files the project already has under assets/art/
  stage    HUMAN upload in the browser: validated once from its bytes, copied to assets/art/<SHA256>.<ext>
  preview  compatibility check and lettering overlay for one candidate; the draft is not changed
  apply    HUMAN only, exact phrase, bound to exactly what was previewed; one new draft revision

The lettering core computes and checks the new state; this process commits it under the page's draft lock, so there is
never a second writer. An agent may do this draft edit on a HUMAN instruction (actions.py); it is then recorded as the
agent's. Limit: like every local HUMAN channel this is a safeguard,
not proof of identity; a program running as the user could still rewrite project files. Nothing is approved here: SELECTED, FINAL and every review version stay exactly as they are,
and the page shows that a newer working draft exists."""
import json, os, re, subprocess, sys, time
from sandwich_lettering import draft_store, export_store
from . import authoring
from . import workspace as ws

PHRASE = 'REPLACE THE ARTWORK AND KEEP THE LETTERING'
CANDIDATE = re.compile(r'^assets/art/[0-9A-F]{64}\.(png|jpg)$')


class ArtworkError(ValueError):
    pass


def need(ok, code):
    if not ok: raise ArtworkError(code)


def candidate_file(w, rel):
    """A candidate image, only while its bytes are exactly what its name says."""
    need(isinstance(rel, str) and CANDIDATE.match(rel) is not None, 'ARTWORK_CANDIDATE_PATH_INVALID')
    p = w.within(w.path(rel, 'artwork candidate'), 'artwork candidate'); q = w.root / rel
    need(p.is_file() and not q.is_symlink(), 'ARTWORK_CANDIDATE_MISSING'); need(ws.sha(p) == p.name.split('.')[0], 'ARTWORK_CANDIDATE_BYTES_CHANGED'); return p


def candidates(w, page_id):
    src = w.current_source(page_id); out = []; d = w.root / 'assets' / 'art'
    if d.is_dir():
        w.within(d, 'artwork folder')
        for p in sorted(d.iterdir()):
            rel = 'assets/art/' + p.name
            if CANDIDATE.match(rel) and p.name.split('.')[0] != src['sha256']: out.append({'path': rel, 'sha256': p.name.split('.')[0], 'bytes': p.stat().st_size})
    return {'current': src, 'candidates': out, 'phrase': PHRASE}


def stage(w, data, name):
    d, fmt, size = authoring.read_image_bytes(data); a = authoring.store_image(w, d, fmt, 'art', name or 'upload')
    return dict(a, dimensions=list(size), format=fmt, note='copied into assets/art as a candidate; no page was changed')


def _check(w, page_id, rel, head, revision, node=None):
    cmd = [sys.executable, '-m', 'sandwich_lettering.replace_art', 'check', '--project', str(w.root), '--page', page_id, '--candidate', rel, '--head', str(head), '--revision', str(revision)] + (['--node', node] if node else [])
    env = dict(os.environ, PYTHONIOENCODING='utf-8'); env.pop('SANDWICH_STUDIO_PROJECT', None)
    try: r = subprocess.run(cmd, cwd=str(ws.PRODUCT_ROOT), env=env, capture_output=True, timeout=180)
    except subprocess.TimeoutExpired: raise ArtworkError('ARTWORK_CHECK_TIMEOUT: nothing was changed')
    if r.returncode: raise ArtworkError((r.stderr.decode('utf-8', 'replace').strip().splitlines() or ['ARTWORK_CHECK_FAILED'])[-1].removeprefix('replace-art: ')[:400])
    return json.loads(r.stdout.decode('utf-8').strip().splitlines()[-1])


def _plan(w, page_id, rel, node, recover=True):
    d = w.page_dir(page_id)
    if recover: draft_store.recover(d / 'draft')
    candidate_file(w, rel); h = w.page(page_id)['lettering']['head']
    need(h is not None, 'NO_LETTERING_DRAFT: open the page once in the lettering editor first')
    need(draft_store.aligned(d / 'draft'), 'DRAFT_HISTORY_INCOMPLETE: this page cannot be changed until its history is complete')
    r = _check(w, page_id, rel, h['hash'], h['revision'], node); svg, state = r.pop('svg'), r.pop('state')
    need(ws.digest(state) == r['new_hash'], 'ARTWORK_CHECK_INCONSISTENT'); return dict(r, preview_digest=ws.digest(r), svg=svg, phrase=PHRASE), state


def preview(w, page_id, rel, node=None, editor_open=False):
    if editor_open:
        return _plan(w, page_id, rel, node, recover=False)[0]
    with draft_store.PageLock(w.page_dir(page_id)): return _plan(w, page_id, rel, node)[0]


def apply(w, page_id, body, node=None, provenance=None, confirmed_by_window=False):
    need(confirmed_by_window or body.get('confirmation') == PHRASE, 'ARTWORK_REPLACEMENT_PHRASE_REQUIRED')
    with draft_store.PageLock(w.page_dir(page_id)):  # from the check to the commit, no editor can write this page
        p, state = _plan(w, page_id, body.get('candidate'), node)
        need(body.get('expected_state_hash') == p['head'] and body.get('expected_revision') == p['revision'] and body.get('preview_digest') == p['preview_digest'], 'PREVIEW_IS_STALE: look at the preview again')
        decision = ws.digest({'schema': 'SANDWICH_ARTWORK_REPLACEMENT_DECISION/v1', 'project_id': w.config['project_id'], 'page': page_id, 'preview_digest': p['preview_digest'], 'confirmation': PHRASE})
        candidate_file(w, p['candidate']); prov = provenance or {'actor': 'HUMAN', 'property': 'registration.source', 'channel': 'HUMAN_LOCAL_BROWSER_SESSION'}
        from . import successors  # WP05: a HUMAN replacement leaves an ARTWORK_SUCCESSOR/v1 record (evidence, retained regions); an agent's leaves none; the page appoints none
        succ = successors.for_replacement(w, page_id, p['current'], state, p, decision, prov)
        q = {'operation': 'REPLACE_ARTWORK', 'source': state['registration']['source'], 'previous_source': p['current'], 'base_hash': p['head'], 'revision': p['revision'], 'decision': decision, **({'artwork_successor': succ} if succ else {})}
        nh = commit_state(w, page_id, p['head'], p['revision'], state, q, prov)
    return {'page': page_id, 'new_head': nh['hash'], 'new_revision': nh['revision'], 'lettering_sha256': p['lettering_sha256'], 'balloons': p['balloons'], **({'artwork_successor': succ} if succ else {}),
            'note': 'New working draft revision. Not approved; SELECTED and FINAL are unchanged. Undo in the lettering editor returns to the earlier artwork.'}


def commit_state(w, page_id, head, revision, state, q, provenance):
    """One new draft revision (the caller holds the page's draft lock and has validated the state)."""
    d = w.within(w.page_dir(page_id) / 'draft', 'draft'); h = ws.read_json(d / 'head.json'); need(h['hash'] == head and h['revision'] == revision, 'STATE_CONFLICT_STALE_WRITE')
    new = ws.digest(state); w.within(d / 'snapshots' / (new + '.json'), 'snapshot'); draft_store.snapshot(d, new, ws.canonical(state))
    nh = {'hash': new, 'revision': h['revision'] + 1, 'undo': h['undo'] + [h['hash']], 'redo': [], 'status': 'TEST_ONLY'}
    draft_store.advance(d, nh, {'base_hash': h['hash'], 'base_revision': h['revision'], 'new_hash': new, 'operation': q, 'provenance': provenance, 'timestamp': time.time()}); return nh


def unlock_component(w, facts, request_id):
    """The HUMAN answered a LETTERING_UNLOCK decision: one lock flag, nothing else."""
    page = facts['page']
    with draft_store.PageLock(w.page_dir(page)):
        d = w.page_dir(page); draft_store.recover(d / 'draft'); s = w._snapshot(d, facts['head']); b = next(b for b in s['balloons'] if b['id'] == facts['balloon_id']); need(b['locks'].get(facts['component']) is True, 'COMPONENT_IS_NOT_LOCKED')
        b['locks'][facts['component']] = False; q = {'operation': 'SET_LOCK', 'balloon_id': b['id'], 'component': facts['component'], 'locked': False, 'base_hash': facts['head'], 'revision': facts['revision']}
        return commit_state(w, page, facts['head'], facts['revision'], s, q, {'actor': 'HUMAN', 'property': 'lock:' + facts['component'], 'channel': 'HUMAN_LOCAL_BROWSER_SESSION', 'decision_request': request_id})


def recover_drafts(w):
    """At Studio start: complete (or drop) a draft step that a crash interrupted. Pages with a running writer are left alone."""
    for pid in w.page_ids():
        try: d = w.page_dir(pid) / 'draft'
        except ValueError: continue  # reported when the page is opened
        if not (d / 'commit.next.json').is_file() and not any(d.glob('commit.refused-*')) and not export_store.unfinished(d.parent / 'exports'): continue
        try:
            with draft_store.PageLock(d.parent): draft_store.recover(d); export_store.recover(d.parent / 'exports')
        except (OSError, ValueError, KeyError, TypeError, RecursionError): pass  # reported when the page is opened; one page never stops the Studio
