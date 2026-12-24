"""Local lettering service for one explicit project page.

Derived from the shared editor's service runtime, with the same draft-writer model (content-addressed
immutable snapshots, atomic head replacement, append-only history, stale-write refusal). Supported
commands: state read, MOVE, RESIZE, component locks, UNDO/REDO, preview export (Phase 1); expressive
styles SET_TEXT_STYLE / SET_BALLOON_STYLE / SET_FONT_SIZE / SET_FONT_FAMILY and balloon layers +
connections (Phase 2B; HUMAN browser channel only, as in the original); TAIL_TIP, TAIL_ATTACHMENT,
BODY_SCALE and the compact-balloon proposal PREVIEW/APPLY_COMPACT_BALLOON (Phase 2C); an appointed
panel-border layer is rendered and panel image scale sources are validated (Phase 3D, render only, see
panel_borders.py). Not supported: creating or editing panel borders or scales, batch previews, reset-to-defaults. No approval, SELECTED
or FINAL state exists here; every head is TEST_ONLY.
"""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import argparse, contextvars, copy, json, os, re, secrets, shutil, subprocess, sys, threading, time
from pathlib import Path
from .english import said, request_body
from . import engine as e
from . import project as project_config
from . import panel_borders
from . import dialogue_extensions
from . import finding_review
from . import draft_store
from . import safe_files
from . import export_store
from .raster_errors import raster_reason

PACKAGE = Path(__file__).resolve().parent
WEB = PACKAGE / 'web'
H = PORT = None
TOKEN = secrets.token_hex(24)
ACTIVE = [0]; ACTIVE_LOCK = threading.Lock(); CLOSING = threading.Event()
LOCK = threading.RLock()
SCENE_CACHE = {}
NODE = None


def scene_for(s):
    for b in s['balloons']:  # the engine looks a tail's place up by its id: name the balloon that has none
        if (b.get('expressive') or {}).get('balloon_style') != 'CAPTION' and all(r['id'] != b.get('target_id') for r in s['regions']): raise ValueError(f"BALLOON_HAS_NO_PLACE_TO_POINT_AT: {b['id']}: a balloon with a tail needs the place of its speaker. Set its speaker with Edit dialogue in Pages, or make it a caption.")
    e.validate_state(s); e.xp.validate(s); panel_borders.layer(s, e.ROOT); dialogue_extensions.successor(s, e.ROOT); key = e.digest(s)  # Phase 3D: as the original scene_for
    if key not in SCENE_CACHE:
        if len(SCENE_CACHE) >= 8: SCENE_CACHE.pop(next(iter(SCENE_CACHE)))
        SCENE_CACHE[key] = panel_borders.decorate(s, dialogue_extensions.decorate(s, e.xp.scene(s), e.ROOT), e.ROOT)  # successor findings last
    return dict(SCENE_CACHE[key], state_hash=e.digest(s))


def payload(s, h, sc=None):
    sc = scene_for(s) if sc is None else sc
    whole = draft_store.history(H / 'draft'); recent = whole[-10:]
    if 'findings' in sc: sc = finding_review.decorate(s, sc, whole)  # WP05: review state for the editor and the agent only, never exported
    return {'head': h, 'state': s, 'scene': sc, 'catalog': e.xp.CATALOG, 'provenance': recent, 'project_id': e.PROJECT.project_id,
            'capabilities': {'move': True, 'resize': True, 'undo_redo': True, 'locks': True, 'preview_export': True, 'bubble_layers_connections': True, 'expressive_styles': True, 'compact_balloon': True, 'tail_body_controls': True, 'shared_editor': 'SANDWICH_STUDIO_LETTERING/v0.1-PHASE1'}}


def initial():
    d = H / 'draft'; (d / 'snapshots').mkdir(parents=True, exist_ok=True)
    if not (d / 'head.json').exists():
        s = e.read(H / 'INITIAL_STATE.json'); scene_for(s); h = e.digest(s)
        draft_store.snapshot(d, h, e.canonical(s))
        draft_store.durable(d / 'head.json', e.canonical({'hash': h, 'revision': 0, 'undo': [], 'redo': [], 'status': 'TEST_ONLY'}))


def head(): return e.read(H / 'draft/head.json')


def state():
    h = head(); v = e.read(H / 'draft/snapshots' / f"{h['hash']}.json")
    if e.digest(v) != h['hash']: raise ValueError('STALE_DRAFT_HASH')
    return v


def commit(s, q, provenance, h):
    if s.get('bubble_connections'): e.bubble_features.refresh(s, scene_for(s), e)  # Phase 2B: as the original writer
    scene_for(s)  # Fit/render failures must reject before writing a new head.
    if FACES_CHECKED.get() is not None: FACES_CHECKED.get().clear()  # after the layout: the faces are checked again just before the write
    e.validate_state(s); e.xp.validate(s); digest = e.digest(s)
    e.wrap_search.check_budget()  # Deadline failure must happen before any snapshot/head write.
    draft_store.snapshot(H / 'draft', digest, e.canonical(s))
    nh = {'hash': digest, 'revision': h['revision'] + 1, 'undo': h['undo'] + [h['hash']], 'redo': [], 'status': 'TEST_ONLY'}
    draft_store.advance(H / 'draft', nh, {'base_hash': h['hash'], 'base_revision': h['revision'], 'new_hash': digest, 'operation': q, 'provenance': provenance, 'timestamp': time.time()})
    return nh


def export(s, h):
    start = time.perf_counter(); sc = scene_for(s); digest = e.digest(s); store = H / 'exports'; out = export_store.begin(store, digest)
    try:
        (out / 'lettering.svg').write_text(sc['svg'], encoding='utf-8'); (out / 'scene.json').write_bytes(e.canonical(sc))
        (out / 'raster-input.json').write_bytes(e.canonical({'source': e.rel(e.P(s['registration']['source']['path'])), 'svg': sc['svg'], 'art_rect_bleed_pt': s['registration']['art_rect_bleed_pt']}))
        try: done = subprocess.run([NODE, str(PACKAGE / 'raster.cjs'), str(out), str(e.ROOT)], timeout=60, capture_output=True, cwd=str(PACKAGE))
        except subprocess.TimeoutExpired: raise ValueError('PREVIEW_RASTER_FAILED: drawing took too long. Your draft and any earlier preview are unchanged. Save again.')
        if done.returncode: raise ValueError('PREVIEW_RASTER_FAILED: ' + raster_reason(done.stderr) + ' Your draft and any earlier preview are unchanged.')
        (out / 'RECEIPT.json').write_bytes(e.canonical({'status': 'TEST_ONLY_NOT_ACCEPTED_NOT_PROMOTED', 'state_hash': digest, 'head_revision': h['revision'], 'head_hash': h['hash'],
            'source_sha256': s['registration']['source']['sha256'], 'font_faces_catalog_sha256': e.sha(H / 'FACE_CATALOG.json'), 'geometry_shared': True, 'refit_at_preview': False,
            'raster_script_sha256': e.sha(PACKAGE / 'raster.cjs'), 'export_ms': (time.perf_counter() - start) * 1000,
            'files': {p.name: e.sha(p) for p in out.iterdir() if p.is_file() and p.name != 'RECEIPT.json'}}))
        export_store.commit(store, digest, out)
    except OSError as ex: export_store.discard(out); raise ValueError('PREVIEW_NOT_SAVED: ' + said(ex) + '. Your draft and any earlier preview are unchanged.')
    except BaseException: export_store.discard(out); raise
    return {'state_hash': digest, 'revision': h['revision'], 'preview_url': '/export/' + digest + '/REVIEW.png'}


def agent_preview(svg):
    """A throw-away picture of a proposal, in the project's cache. Not a saved revision."""
    s = state(); out = Path(e.ROOT) / 'cache' / 'agent-preview' / e.PAGE
    with safe_files.folder(out), safe_files.work_folder(out, '.drawing-') as work:  # drawn in a new folder; only the finished picture takes its name
        work = Path(work); (work / 'raster-input.json').write_bytes(e.canonical({'source': e.rel(e.P(s['registration']['source']['path'])), 'svg': svg, 'art_rect_bleed_pt': s['registration']['art_rect_bleed_pt']}))
        done = subprocess.run([NODE, str(PACKAGE / 'raster.cjs'), str(work), str(e.ROOT)], timeout=60, capture_output=True, cwd=str(PACKAGE))
        if done.returncode: return None
        safe_files.put(out / 'REVIEW.png', (work / 'REVIEW.png').read_bytes())
    return f'cache/agent-preview/{e.PAGE}/REVIEW.png'


GEOMETRY = ('MOVE', 'RESIZE', 'BODY_SCALE', 'TAIL_TIP', 'TAIL_ATTACHMENT')  # Phase 2C: same budgeted set as the original
EXPRESSIVE = {'SET_TEXT_STYLE', 'SET_BALLOON_STYLE', 'SET_FONT_SIZE', 'SET_FONT_FAMILY'}
EDITING = {'RESET_BALLOON_DEFAULTS', 'BATCH_EDIT', 'AUTO_PLACE', 'APPLY_REFLOW'}  # WP05 P1: editing.py
EDITING_READS = {'PREVIEW_BATCH_EDIT', 'REFLOW_OPTIONS'}
from . import native, speakers
AGENT_TOKEN = os.environ.pop('SANDWICH_EDITOR_AGENT_TOKEN', None)  # given by the Studio that started this editor
STUDIO_URL = os.environ.pop('SANDWICH_STUDIO_URL', '')
READ_ONLY = ('GET_STATE', 'EXPORT', 'PREVIEW_COMPACT_BALLOON', 'PREVIEW_BATCH_EDIT', 'REFLOW_OPTIONS')


def agent_request(q):
    """An agent's request on a HUMAN instruction, completed from the current state (exact words -> characters)."""
    if not isinstance(q, dict) or 'actor' in q: raise ValueError('REQUEST_INVALID')
    q = {k: v for k, v in q.items() if v is not None or k in ('tip_micropt', 'segment_index', 'value')}
    if q.get('operation') not in READ_ONLY and not (isinstance(q.get('instruction'), str) and 0 < len(q['instruction']) <= 500): raise ValueError('INSTRUCTION_REQUIRED')
    if q.get('operation') == 'SET_LOCK' and q.get('locked') is not True: raise ValueError('UNLOCKING_IS_A_HUMAN_DECISION')
    s = state(); b = next((b for b in s['balloons'] if b['id'] == q.get('balloon_id')), None)
    if q.get('operation') in GEOMETRY or q.get('operation') in EXPRESSIVE:  # lay out the present page first, as the editor does when it opens, so the time limit covers the edit only
        token = FACES_CHECKED.set({})  # issue #66: this layout only reads; each face is checked once in it, not for every line tried. command() checks every face again before it writes
        try: scene_for(s)
        finally: FACES_CHECKED.reset(token)
    if 'balloon_id' in q and b is None: raise ValueError('BALLOON_NOT_FOUND')
    if b: q['dialogue_hash'] = b['expressive']['text_sha256']
    if q.get('operation') == 'SET_TEXT_STYLE':
        w = q.pop('words', None)
        if w is not None:
            if b['text'].count(w) != 1: raise ValueError('WORDS_NOT_FOUND_EXACTLY_ONCE')
            q['start'] = b['text'].index(w); q['end'] = q['start'] + len(w)
        q.setdefault('start', 0); q.setdefault('end', len(b['text']))
    return q


def agent_provenance(s, before, q, prov):
    """The same edit, recorded as what it is: an agent acting on a claimed HUMAN instruction. It never marks a property
    as HUMAN-protected."""
    old = {b['id']: b.get('protected_properties') for b in before['balloons']}
    for b in s['balloons']:
        if old.get(b['id']) is None: b.pop('protected_properties', None)
        else: b['protected_properties'] = old[b['id']]
    return dict(prov or {}, actor='AGENT', origin='AGENT_ACTION_LAYER', claimed_human_instruction=q['instruction'], instruction_verified=False)


FACES_CHECKED = contextvars.ContextVar('faces_checked_in_this_command', default=None)


def checked_once(face):
    """Issue #9: within one editor command, the files of each face are checked once, not again for every line the wrap
    search tries (hundreds of path resolutions and file hashes used up the 3-second limit of a HUMAN edit on a busy
    machine). Outside a command every call checks, as before. Kept here: expressive.py is bound by face receipts."""
    def once(family, style, allow_fixture=False):
        done = FACES_CHECKED.get(); key = (family, style, bool(allow_fixture))
        if done is None: return face(family, style, allow_fixture)
        if key not in done: done[key] = face(family, style, allow_fixture)  # a refusal is not kept: the next call checks again
        return done[key]
    once.original = face
    return once


def command(q, origin='AGENT'):
    token = FACES_CHECKED.set({})  # every face is still checked in every command, before anything is written
    try: return _command(q, origin)
    finally: FACES_CHECKED.reset(token)


def _command(q, origin):
    op = q['operation']
    if op == 'GET_STATE':
        h = head(); s = e.read(H / 'draft/snapshots' / f"{h['hash']}.json")
        if e.digest(s) != h['hash']: raise ValueError('STALE_DRAFT_HASH')
        return payload(s, h)
    if op in GEOMETRY or op in EXPRESSIVE or op in EDITING or op in EDITING_READS:
        try:
            with e.compact_search_budget(seconds=30 if origin == 'AGENT_INSTRUCTED' else 15 if op in EXPRESSIVE or op in EDITING or op in EDITING_READS else 3, partitions=4096, reason='INTERACTIVE_REFLOW_BUDGET_REACHED'):
                return bounded_command(q, origin)
        except e.wrap_search.CompactSearchLimit as error:
            if str(error) != 'INTERACTIVE_REFLOW_BUDGET_REACHED': raise
            raise ValueError('REFLOW_TIME_LIMIT: The calculation took too long, so the change was not saved. The balloon stays as it was last saved.')
    return bounded_command(q, origin)


def bounded_command(q, origin='AGENT'):
    if q['operation'] == 'PREVIEW_COMPACT_BALLOON':  # Phase 2C: as the original — read-only proposal outside the writer lock
        with LOCK:
            h = head(); s = state()
            if q.get('base_hash') != h['hash'] or q.get('revision') != h['revision']: raise ValueError('STATE_CONFLICT_STALE_WRITE')
        from . import compact_balloon
        return compact_balloon.preview(s, q, e, e.xp, scene_for)
    if q['operation'] in EDITING_READS:  # read only: the same change on a copy, or the line breaks a balloon can have
        with LOCK:
            h = head(); s = state()
            if q.get('base_hash') != h['hash'] or q.get('revision') != h['revision']: raise ValueError('STATE_CONFLICT_STALE_WRITE')
        from . import editing
        if q['operation'] == 'REFLOW_OPTIONS': return editing.reflow_options(e, e.xp, s, editing.balloon(s, q.get('balloon_id')))
        before = scene_for(s); t = copy.deepcopy(s); prov = editing.batch(t, q, e.xp, e.read(H / 'INITIAL_STATE.json')); after = scene_for(t)
        return {'status': 'PREVIEW', 'balloons': prov['balloons'], 'changes': prov['per_balloon'], 'findings': editing.findings_diff(before, after),
                'note': 'Nothing was saved. Applying it makes one new revision that one Undo takes back.'}
    with LOCK:
        h = head(); s = state(); op = q['operation']
        if op == 'EXPORT':
            if origin == 'AGENT_INSTRUCTED' and (q.get('base_hash') != h['hash'] or q.get('revision') != h['revision']): raise ValueError('STATE_CONFLICT_STALE_WRITE')
            return export(s, h)
        agent = origin == 'AGENT_INSTRUCTED'; allowed = agent or origin == 'HUMAN_UI'; before = copy.deepcopy(s) if agent else None
        def recorded(prov): return agent_provenance(s, before, q, prov) if agent else prov
        if op in EXPRESSIVE and not allowed: raise ValueError('HUMAN_EXPRESSIVE_STYLE_AUTHORITY_REQUIRED')  # original check order
        if q.get('base_hash') != h['hash'] or q.get('revision') != h['revision']: raise ValueError('STATE_CONFLICT_STALE_WRITE')
        if origin == 'HUMAN_UI':
            gone = lost_locks(s, h, q)
            if gone:
                if unlock_key(h, q, gone) not in CONFIRMED: raise ValueError('UNLOCKING_NOT_CONFIRMED: try again and answer in the decision window')
                CONFIRMED.discard(unlock_key(h, q, gone))
        if op in ('UNDO', 'REDO'):
            if not allowed: raise ValueError('HUMAN_UI_AUTHORITY_REQUIRED')
            key = 'undo' if op == 'UNDO' else 'redo'; other = 'redo' if op == 'UNDO' else 'undo'
            if not h[key]: raise ValueError('HISTORY_EMPTY')
            nh = copy.deepcopy(h); nh['hash'] = nh[key].pop(); nh[other].append(h['hash']); nh['revision'] += 1
            target = e.read(H / 'draft/snapshots' / f"{nh['hash']}.json"); e.validate_state(target); e.xp.validate(target)
            if agent and any(v and not next((t['locks'].get(k) for t in target['balloons'] if t['id'] == x['id']), False) for x in s['balloons'] for k, v in x['locks'].items()): raise ValueError('UNLOCKING_IS_A_HUMAN_DECISION')
            if agent and target.get('lettering_review_decisions') != s.get('lettering_review_decisions'): raise ValueError('FINDING_REVIEW_IS_A_HUMAN_DECISION: this undo or redo would keep or reopen a finding; only the HUMAN does that')
            draft_store.advance(H / 'draft', nh, {'operation': op, 'actor': 'AGENT' if agent else 'HUMAN', **({'claimed_human_instruction': q['instruction'], 'instruction_verified': False} if agent else {}), 'base_hash': h['hash'], 'new_hash': nh['hash'], 'timestamp': time.time()})
            return payload(state(), nh)
        if op in EXPRESSIVE or op in e.bubble_features.OPS:  # Phase 2B: same HUMAN-only paths as the original runtime
            if not allowed: raise ValueError('HUMAN_EXPRESSIVE_STYLE_AUTHORITY_REQUIRED' if op in EXPRESSIVE else 'HUMAN_BUBBLE_LAYER_CONNECTION_AUTHORITY_REQUIRED')
            if op in EXPRESSIVE:
                if op == 'SET_BALLOON_STYLE' and q.get('style') != 'JAGGED': next(b for b in s['balloons'] if b['id'] == q['balloon_id']).pop('compact_envelope', None)
                if op == 'SET_BALLOON_STYLE' and q.get('style') == 'CAPTION': next(b for b in s['balloons'] if b['id'] == q['balloon_id']).pop('compact_layout', None)
                elif op == 'SET_BALLOON_STYLE': speakers.ready_for_a_tail(s, e.read(H / 'INITIAL_STATE.json'), next(b for b in s['balloons'] if b['id'] == q['balloon_id']))
                provenance = e.xp.mutate(s, q, 'HUMAN_UI')  # the engine's own gate; who really asked is recorded below
            else:
                provenance = e.bubble_features.mutate(s, q, scene_for(s), e, 'HUMAN_UI')
            provenance = recorded(provenance); nh = commit(s, q, provenance, h); return payload(state(), nh)
        if op == 'APPLY_COMPACT_BALLOON':  # Phase 2C: original apply path (HUMAN only, proposal hash must match a fresh preview)
            from . import compact_balloon
            provenance = recorded(compact_balloon.apply(s, q, e, e.xp, scene_for, 'HUMAN_UI' if allowed else origin)); nh = commit(s, q, provenance, h); return payload(state(), nh)
        if op in finding_review.OPS:  # WP05: HUMAN only; changes no geometry, accepts nothing, waives nothing
            provenance = finding_review.mutate(s, q, scene_for(s), origin); nh = commit(s, q, provenance, h); return payload(state(), nh)
        if op == 'APPLY_REGION_PROPOSAL':  # WP06: regions from a work order the HUMAN accepted (checked here, from the project records)
            if not allowed: raise ValueError('HUMAN_UI_AUTHORITY_REQUIRED')
            from sandwich_studio import work_orders
            props = work_orders.region_proposal_for(e.ROOT, e.PAGE, q.get('work_order'), s); replaceable = ('DEFAULT_PLACEHOLDER_NOT_REVIEWED', 'AUTO_DERIVED_PROPOSAL')
            keep = [r for r in s['regions'] if r['kind'] == 'SPEAKER_TARGET' or r.get('authority') != 'AUTO_DERIVED_PROPOSAL']  # an earlier proposal is replaced, nothing else
            for x in props:
                pw, ph = s['registration']['panels'][x['panel']]['dimensions_pt']; bx = x['bbox_pt']
                if bx[0] < -0.01 or bx[1] < -0.01 or bx[0] + bx[2] > pw + 0.01 or bx[1] + bx[3] > ph + 0.01: raise ValueError(f"REGION_OUTSIDE_PANEL: {x['id']}")
                if x['kind'] == 'SPEAKER_TARGET':
                    t = next((r for r in keep if r['id'] == x['id'] and r['kind'] == 'SPEAKER_TARGET' and r['panel'] == x['panel']), None)
                    if t is None: raise ValueError(f"REGION_TARGET_UNKNOWN: {x['id']}")
                    if t.get('authority') not in replaceable: raise ValueError(f"REGION_TARGET_NOT_REPLACEABLE: {x['id']} has authority {t.get('authority')}; a proposal replaces only placeholders and earlier proposals")
                    t['bbox_pt'] = bx; t['authority'] = 'AUTO_DERIVED_PROPOSAL'
                else:
                    if any(r['id'] == x['id'] for r in keep): raise ValueError(f"REGION_ID_TAKEN: {x['id']}")
                    keep.append({'id': x['id'], 'panel': x['panel'], 'kind': x['kind'], 'bbox_pt': bx, 'authority': 'AUTO_DERIVED_PROPOSAL'})
            s['regions'] = keep
            provenance = recorded({'operation': 'APPLY_REGION_PROPOSAL', 'work_order': q['work_order'], 'regions': [x['id'] for x in props]}); nh = commit(s, q, provenance, h); return payload(state(), nh)
        if op in EDITING:  # WP05 P1: reset, batch, automatic placement, chosen line breaks (editing.py); one revision each
            if not allowed: raise ValueError('HUMAN_UI_AUTHORITY_REQUIRED')
            from . import editing
            if op == 'RESET_BALLOON_DEFAULTS':
                b = editing.balloon(s, q.get('balloon_id')); done, kept = editing.reset(s, b, e.xp, e.read(H / 'INITIAL_STATE.json')); provenance = {'operation': op, 'balloon': b['id'], 'reset': done, 'kept_by_lock': kept}
                if origin == 'HUMAN_UI': b['protected_properties'] = sorted(set(b.get('protected_properties', []) + [p for p in ('width', 'body_scale', 'tail_tip', 'tail_attachment') if p not in kept]))  # the HUMAN chose these defaults
            elif op == 'BATCH_EDIT': provenance = editing.batch(s, q, e.xp, e.read(H / 'INITIAL_STATE.json'))
            elif op == 'AUTO_PLACE':
                only = q.get('balloon_ids')
                if only is not None and not (isinstance(only, list) and all(isinstance(i, str) for i in only) and len(only) <= editing.MAX_BATCH): raise ValueError('BATCH_BALLOONS_INVALID')
                provenance = {'operation': op, 'placed': editing.auto_place(s, e.xp, only), 'method': 'MECHANICAL_DETERMINISTIC'}
            else: provenance = editing.apply_reflow(e, e.xp, s, editing.balloon(s, q.get('balloon_id')), q.get('lines'))
            nh = commit(s, q, recorded(provenance), h); return payload(state(), nh)
        if op in ('APPLY_PANEL_BORDERS', 'SCALE_PANEL_IMAGE'):  # WP05 P1: the page's border layer (border_layer.py); one revision each
            if not allowed: raise ValueError('HUMAN_UI_AUTHORITY_REQUIRED')
            from . import border_layer
            if op == 'APPLY_PANEL_BORDERS':
                from sandwich_studio import borders as bd
                provenance = border_layer.apply_pieces(s, e.ROOT, bd.pieces_for(e.ROOT, e.PAGE, q.get('work_order'), s, q.get('panels')), q.get('work_order'))
            else: provenance = border_layer.scale(s, e.ROOT, e.P, q.get('panel'), q.get('percent'))
            nh = commit(s, q, recorded(provenance), h); return payload(state(), nh)
        if op not in ('MOVE', 'RESIZE', 'SET_LOCK', 'TAIL_TIP', 'TAIL_ATTACHMENT', 'BODY_SCALE'): raise ValueError('OPERATION_NOT_ALLOWED')
        b = next((b for b in s['balloons'] if b['id'] == q.get('balloon_id')), None)
        if b is None: raise ValueError('BALLOON_NOT_FOUND')
        prop = {'MOVE': 'position', 'RESIZE': 'width', 'TAIL_TIP': 'tail_tip', 'TAIL_ATTACHMENT': 'tail_attachment', 'BODY_SCALE': 'body_scale', 'SET_LOCK': q.get('component')}[op]
        if op == 'SET_LOCK':
            if not allowed: raise ValueError('HUMAN_LOCK_AUTHORITY_REQUIRED')
            if agent and q.get('locked') is not True: raise ValueError('UNLOCKING_IS_A_HUMAN_DECISION')
            if prop not in ('position', 'width', 'tail_tip', 'tail_attachment', 'body_scale') or type(q.get('locked')) is not bool: raise ValueError('INVALID_LOCK')
            b['locks'][prop] = q['locked']; nh = commit(s, q, recorded({'actor': 'HUMAN', 'property': 'lock:' + prop}), h); return payload(state(), nh)
        if b['locks'].get(prop): raise ValueError('COMPONENT_LOCKED')
        if not allowed and prop in b.get('protected_properties', []): raise ValueError('HUMAN_PROPERTY_PROTECTED')
        if op == 'MOVE':
            if not isinstance(q.get('origin_micropt'), list) or len(q['origin_micropt']) != 2 or any(type(v) != int or abs(v) > 10**9 for v in q['origin_micropt']): raise ValueError('INVALID_COORDINATE')
            b['origin_micropt'] = q['origin_micropt']
            if (b.get('provenance') or {}).get('position') in ('DEFAULT_PLACEMENT', 'AUTO_PLACEMENT'): b['provenance']['position'] = 'MOVED'  # WP05: placed by someone now; automatic placement leaves it
        elif op == 'RESIZE':
            if type(q.get('width_micropt')) != int or not 15000000 <= q['width_micropt'] <= 450000000: raise ValueError('INVALID_WIDTH')
            b['width_micropt'] = q['width_micropt']
            if len(b['text'].split()) > 18:  # Phase 2A: original long-dialogue resize reflow restored
                from . import bounded_reflow
                b['interactive_reflow'] = bounded_reflow.propose(e, e.xp, s, b, b['width_micropt'] / 1e6)
            else: b.pop('interactive_reflow', None)  # WP05: chosen line breaks belong to the old width (a short balloon had none before)
        # Phase 2C: the three branches below are the original runtime's, unchanged in semantics and validation.
        elif op == 'TAIL_TIP':
            value = q['tip_micropt']  # original: a missing field is an error, not 'auto'
            if value is not None and (not isinstance(value, list) or len(value) != 2 or any(type(v) != int or abs(v) > 10**9 for v in value)): raise ValueError('INVALID_TAIL_TIP')
            b['tail_tip_micropt'] = value
        elif op == 'TAIL_ATTACHMENT':
            value = q['segment_index']; shape = e.xp.fit_balloon(s, b, b['width_micropt'] / 1e6)
            if value is not None and (type(value) is not int or not 0 <= value < len(shape['segments'])): raise ValueError('INVALID_TAIL_ATTACHMENT')
            b['tail_attachment_segment'] = value
        elif op == 'BODY_SCALE':
            value = q['value_ppm']
            if type(value) is not int or not 900000 <= value <= 1200000: raise ValueError('BODY_SCALE_OUT_OF_ENVELOPE')
            b['body_scale_ppm'] = value
        if origin == 'HUMAN_UI': b['protected_properties'] = sorted(set(b.get('protected_properties', []) + [prop]))
        nh = commit(s, q, recorded({'actor': 'HUMAN' if origin == 'HUMAN_UI' else 'SCOPED_AGENT', 'property': prop}), h)
        return payload(state(), nh)


def lost_locks(s, h, q):
    """Which locks this HUMAN request would take away, from exactly this state."""
    op = q.get('operation')
    if op == 'SET_LOCK': return [f'{b["id"]}: {q.get("component")}' for b in s['balloons'] if b['id'] == q.get('balloon_id') and q.get('locked') is not True and b['locks'].get(q.get('component'))]
    if op not in ('UNDO', 'REDO') or not h[op.lower()]: return []
    t = e.read(H / 'draft/snapshots' / f"{h[op.lower()][-1]}.json"); return [f'{x["id"]}: {k}' for x in s['balloons'] for k, v in x['locks'].items() if v and not next((b['locks'].get(k) for b in t['balloons'] if b['id'] == x['id']), False)]


CONFIRMED = set()  # (head hash, revision, operation, locks) that the HUMAN confirmed in the window; used once, under LOCK


def unlock_key(h, q, gone): return (h['hash'], h['revision'], q.get('operation'), tuple(gone))


def unlocking(q):
    """A HUMAN unlock (or an undo/redo that takes a lock away) is confirmed in a window on the desktop, bound to the state."""
    with LOCK:
        h = head(); s = state()
        if q.get('base_hash') != h['hash'] or q.get('revision') != h['revision']: raise ValueError('STATE_CONFLICT_STALE_WRITE')
        gone = lost_locks(s, h, q)
    if gone: native.confirm(['Unlock this lettering property?', '', *[native.plain(x) for x in gone[:12]], *([f'and {len(gone) - 12} more'] if len(gone) > 12 else []), f'Page: {e.PAGE}', f'Project: {e.PROJECT.project_id}']); CONFIRMED.add(unlock_key(h, q, gone))


STATIC = {'/app.js': ('app.js', 'text/javascript'), '/manual_editor.js': ('manual_editor.js', 'text/javascript'), '/compact.js': ('compact_ui.js', 'text/javascript'), '/editing.js': ('editing_ui.js', 'text/javascript'), '/panels.js': ('panels_ui.js', 'text/javascript')}


FRAMED_BY = None  # see main(): the Studio's port, or None (then no page may frame the editor)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, status, data, typ='application/json'):
        self.send_response(status); self.send_header('Content-Type', typ); self.send_header('Cache-Control', 'no-store'); self.send_header('X-Content-Type-Options', 'nosniff')
        # Only the Studio that started this editor may show it inside its own window (integrated lettering); nothing else may frame it.
        if FRAMED_BY: self.send_header('Content-Security-Policy', f"frame-ancestors http://127.0.0.1:{FRAMED_BY}")
        else: self.send_header('X-Frame-Options', 'DENY')
        self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host') != f'127.0.0.1:{PORT}': return self.send(403, b'{}')
        p = self.path.split('?')[0]
        try:
            if p == '/': return self.send(200, (WEB / 'index.html').read_text(encoding='utf-8').replace('__TOKEN__', TOKEN).replace('__PROJECT__', e.PROJECT.project_id).replace('__STUDIO__', STUDIO_URL + '#page=' + e.PAGE if re.match(r'^http://127\.0\.0\.1:\d{1,5}/$', STUDIO_URL) else '').encode(), 'text/html;charset=utf-8')
            if p in STATIC: name, typ = STATIC[p]; return self.send(200, (WEB / name).read_bytes(), typ)
            if p == '/art': art = e.P(state()['registration']['source']['path']).read_bytes(); return self.send(200, art, 'image/jpeg' if art[:2] == bytes((255, 216)) else 'image/png')
            if p == '/api/state': return self.send(200, e.canonical(command({'operation': 'GET_STATE'})))
            if p == '/api/health': return self.send(200, e.canonical({'ok': True, 'project_id': e.PROJECT.project_id, 'page': e.PAGE, 'head': head()}))
            parts = p.split('/')
            if len(parts) == 4 and parts[1] == 'export' and len(parts[2]) == 64 and all(c in '0123456789ABCDEF' for c in parts[2]) and parts[3] in ('REVIEW.png', 'COMPOSITE_400DPI.png', 'LETTERING_400DPI.png', 'lettering.svg'):
                d = export_store.locate(H / 'exports', parts[2])
                if not export_store.complete(d, parts[2]): return self.send(409, b'{"error":"PREVIEW_NOT_COMPLETE: save the preview again"}')
                return self.send(200, (d / parts[3]).read_bytes(), 'image/svg+xml' if parts[3].endswith('svg') else 'image/png')
            self.send(404, b'{}')
        except Exception as ex: self.send(409, e.canonical({'error': said(ex)}))

    timeout = 30  # a request that stops halfway does not hold the editor

    def do_POST(self):
        with ACTIVE_LOCK: ACTIVE[0] += 1
        try: return self.finish_first() if self.path == '/agent/finish' else self.send(409, b'{"error":"EDITOR_IS_CLOSING: nothing was changed. Open the page again in the Studio."}') if CLOSING.is_set() else self.answer_post()
        finally:
            with ACTIVE_LOCK: ACTIVE[0] -= 1

    def finish_first(self):  # only the Studio that started this editor: no new command begins; the answer comes when none is running
        if self.headers.get('Host') != f'127.0.0.1:{PORT}' or not AGENT_TOKEN or not secrets.compare_digest((self.headers.get('X-Agent') or '').encode('utf-8', 'replace'), AGENT_TOKEN.encode()) or self.headers.get('Origin') is not None: return self.send(403, b'{}')
        CLOSING.set()
        while ACTIVE[0] > 1: time.sleep(.05)
        self.send(200, b'{"finished":true}')

    def answer_post(self):
        if self.path == '/agent/command':  # only the Studio that started this editor knows the token; browsers cannot use it
            if self.headers.get('Host') != f'127.0.0.1:{PORT}' or not AGENT_TOKEN or not secrets.compare_digest((self.headers.get('X-Agent') or '').encode('utf-8', 'replace'), AGENT_TOKEN.encode()) or self.headers.get('Origin') is not None: return self.send(403, b'{}')
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size < 20000: raise ValueError('REQUEST_SIZE_INVALID')
                from . import agent_ops
                q = request_body(self.rfile.read(size))
                project_config.bound(e.PROJECT.root, e.PROJECT.project_id, q.pop('binding', None))
                with LOCK: r = agent_ops.answer(q, command(agent_request(q), 'AGENT_INSTRUCTED'))
                return self.send(200, e.canonical(r))
            except Exception as ex: return self.send(409, e.canonical({'error': said(ex)}))
        if self.headers.get('Host') != f'127.0.0.1:{PORT}' or self.headers.get('X-Session') != TOKEN: return self.send(403, b'{}')
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size < 20000: raise ValueError('REQUEST_SIZE_INVALID')
            q = request_body(self.rfile.read(size))
            if self.path == '/human/action':
                if self.headers.get('Origin') != f'http://127.0.0.1:{PORT}' or self.headers.get('Sec-Fetch-Site') != 'same-origin' or 'actor' in q: raise ValueError('HUMAN_UI_ORIGIN_REQUIRED')
                origin = 'HUMAN_UI'
                if q.get('operation') in ('SET_LOCK', 'UNDO', 'REDO'): unlocking(q)
            elif self.path == '/api/command': origin = 'AGENT'; project_config.bound(e.PROJECT.root, e.PROJECT.project_id, q.pop('binding', None))
            else: raise ValueError('ENDPOINT_NOT_ALLOWED')
            self.send(200, e.canonical(command(q, origin)))
        except Exception as ex: self.send(409, e.canonical({'error': said(ex)}))


class ExclusiveHTTPServer(ThreadingHTTPServer):
    """Never share a port with another program. The stdlib default sets SO_REUSEADDR, which on
    Windows lets a second process bind a port that is already listening."""
    def handle_error(self, request, client_address):  # a closed browser tab is not an error; anything else is one English line
        ex = sys.exc_info()[1]
        if not isinstance(ex, ConnectionError): print('request failed: ' + said(ex), file=sys.stderr, flush=True)

    allow_reuse_address = False

    def server_bind(self):
        import socket
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def find_node(explicit=None):
    node = explicit or os.environ.get('SANDWICH_STUDIO_NODE') or shutil.which('node')
    if not node or not Path(node).is_file() and not shutil.which(node): raise RuntimeError('NODE_REQUIRED: install Node.js 20.9 or newer, or set SANDWICH_STUDIO_NODE')
    try: sharp = subprocess.run([node, '-e', "require('sharp')"], cwd=str(PACKAGE), capture_output=True, timeout=60)
    except OSError: raise RuntimeError('NODE_REQUIRED: the configured Node.js executable cannot be run')
    if sharp.returncode: raise RuntimeError('SHARP_REQUIRED: run "npm ci" in the product directory')
    where = subprocess.run([node, '-p', "require.resolve('sharp')"], cwd=str(PACKAGE), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60).stdout.strip()
    if not where or not Path(where).resolve().is_relative_to(PACKAGE.parent.resolve() / 'node_modules'):
        raise RuntimeError('SHARP_NOT_PRODUCT_LOCAL: sharp must be installed in this product directory ("npm ci")')
    canvas = subprocess.run([node, '-p', "require.resolve('@napi-rs/canvas')"], cwd=str(PACKAGE), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60).stdout.strip()
    if not canvas or not Path(canvas).resolve().is_relative_to(PACKAGE.parent.resolve() / 'node_modules'):
        raise RuntimeError('CANVAS_NOT_PRODUCT_LOCAL: @napi-rs/canvas must be installed in this product directory ("npm ci")')
    return node


def bind(project_root, page_id, port, node=None):
    global H, PORT, NODE
    root = project_config.resolve_root(project_root)
    e.load(root, page_id, port)
    H = e.HERE; PORT = e.EDITOR_PORT; NODE = find_node(node); e.bubble_features.NODE = NODE; e.xp.face = checked_once(getattr(e.xp.face, 'original', e.xp.face))
    initial()


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sandwich-lettering', description='Sandwich Studio lettering editor (local; drafts only, never approvals).')
    ap.add_argument('--project', help='explicit project root (or SANDWICH_STUDIO_PROJECT)')
    ap.add_argument('--page', default=None, help='page id from sandwich-project.json (default: the only page)')
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--node', default=None, help='Node.js executable (default: node on PATH)')
    ap.add_argument('--framed-by', type=int, default=None, help='the port of the Studio on this computer that may show this editor inside its own window')
    a = ap.parse_args(argv)
    global FRAMED_BY
    FRAMED_BY = a.framed_by if a.framed_by and 0 < a.framed_by < 65536 and a.framed_by != a.port else None
    try:
        root = project_config.resolve_root(a.project)
        page = a.page or next(iter(project_config.load(root).pages)); here = project_config.load(root).page_dir(page)
        if any(q.is_symlink() or (hasattr(q, 'is_junction') and q.is_junction()) for q in (here, here / 'draft')): raise ValueError('LINK_REFUSED: page draft folder')
        lock = draft_store.PageLock(here).acquire()  # held until this process ends
        draft_store.recover(here / 'draft'); export_store.recover(here / 'exports')
        bind(root, page, a.port, a.node)
    except Exception as ex:
        print(f'sandwich-lettering: cannot start: {said(ex)}', file=sys.stderr); return 2
    try: httpd = ExclusiveHTTPServer(('127.0.0.1', PORT), Handler)
    except OSError as ex:
        print(f'sandwich-lettering: cannot start: PORT_IN_USE: 127.0.0.1:{PORT} ({said(ex)})', file=sys.stderr); return 2
    draft_store.durable(H / 'SERVICE_SESSION.json', e.canonical({'url': f'http://127.0.0.1:{PORT}/', 'pid': os.getpid(), 'identity': 'SANDWICH_STUDIO_LETTERING/v0.1-PHASE1', 'human_origin_guarantee': 'local browser channel only; no cryptographic physical-human attestation'}))
    print(f'Sandwich Studio lettering editor · project {e.PROJECT.project_id} · page {page}\nOpen http://127.0.0.1:{PORT}/  (Ctrl+C to stop)', flush=True)
    try: httpd.serve_forever()
    except KeyboardInterrupt: pass
    finally: httpd.server_close(); lock.release()
    return 0


if __name__ == '__main__':
    sys.exit(main())
