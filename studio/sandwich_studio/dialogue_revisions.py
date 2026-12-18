"""Page-scoped dialogue revisions (DIALOGUE_REVISION/v1, issue #78).

Allows HUMAN (directly in Pages) or an agent (proposing for HUMAN Inbox confirmation) to add, replace, or remove
dialogue entries on an existing comic page as a new draft revision:
- Never rewrites the appointed Story/script or DIALOGUE_BINDING.json.
- Preserves INITIAL_STATE.json and all prior draft revisions (undo returns cleanly).
- Preserves layout, position, width, tail, style, locks, and expressive overrides of all unaffected balloons verbatim.
- Runs lettering validation (engine.scene) before preview or commit.
- Never approves, selects, or finalizes a page.
"""
import copy, hashlib, json, os, secrets, subprocess, sys, tempfile, time
from pathlib import Path
from sandwich_lettering import dialogue_extensions as de, draft_store, safe_files
from . import artwork, workspace as ws

SCHEMA = de.REVISION
PROPOSAL_SCHEMA = 'SANDWICH_DIALOGUE_REVISION_PROPOSAL/v1'


class DialogueRevisionError(ValueError):
    pass


def need(ok, code):
    if not ok: raise DialogueRevisionError(code)


def _current_entries(w, page_id, state):
    d = w.page_dir(page_id)
    base = ws.read_json(d / 'DIALOGUE_BINDING.json')['entries']
    return de.expected(state, w.root, d, base), base


def _diff(before, after):
    bm = {e['entry_id']: e for e in before}
    am = {e['entry_id']: e for e in after}
    added = [e for e in after if e['entry_id'] not in bm]
    removed = [e for e in before if e['entry_id'] not in am]
    replaced = [{'entry_id': e['entry_id'], 'before': bm[e['entry_id']], 'after': e}
                for e in after if e['entry_id'] in bm and bm[e['entry_id']] != e]
    unchanged = sum(1 for e in after if e['entry_id'] in bm and bm[e['entry_id']] == e)
    return {'added': added, 'replaced': replaced, 'removed': removed, 'unchanged_count': unchanged}


def _next_balloons(state, after_entries):
    """Build updated balloon list preserving unaffected balloons verbatim."""
    from sandwich_lettering import expressive as xp
    old_by_id = {b['id']: b for b in state['balloons']}
    reg_panels = state['registration']['panels']
    out = []
    for idx, e in enumerate(after_entries):
        pid = f"P{e['panel']}"
        need(pid in reg_panels, f'PANEL_NOT_FOUND: {pid}')
        eid = e['entry_id']
        if eid in old_by_id:
            b = copy.deepcopy(old_by_id[eid])
            text_changed = b['text'] != e['text']
            panel_changed = b['panel'] != pid
            b['speaker'] = e['speaker']
            b['text'] = e['text']
            b['order'] = e['reading_order']
            b['panel'] = pid
            if panel_changed:
                tgt = next((r['id'] for r in state.get('regions', []) if r.get('panel') == pid and r.get('kind') == 'SPEAKER_TARGET'), None)
                b['target_id'] = None if not e['speaker'] else tgt
            if text_changed:
                ex = dict(b.get('expressive') or {})
                ex['text_sha256'] = xp.text_hash(e['text'])
                ex['spans'] = []
                b['expressive'] = ex
            out.append(b)
        else:
            pw, ph = reg_panels[pid]['dimensions_pt']
            est_w = max(54.0, min(pw * 0.42, 24.0 + len(e['text']) * (state.get('font_pt') or 11.0) * 0.56))
            ox = round(min(max(12.0, pw * 0.12 + (idx % 3) * 18.0), max(12.0, pw - est_w - 12.0)), 2)
            oy = round(min(max(12.0, ph * 0.10 + (idx % 4) * 28.0), max(12.0, ph - 48.0)), 2)
            tgt = next((r['id'] for r in state.get('regions', []) if r.get('panel') == pid and r.get('kind') == 'SPEAKER_TARGET'), None)
            out.append({
                'id': eid, 'panel': pid, 'speaker': e['speaker'], 'text': e['text'], 'order': e['reading_order'],
                'target_id': None if not e['speaker'] else tgt,
                'origin_micropt': [int(round(ox * 1e6)), int(round(oy * 1e6))],
                'width_micropt': int(round(est_w * 1e6)),
                'tail_tip_micropt': None, 'body_scale_ppm': 1000000,
                'locks': {'position': False, 'width': False, 'tail_tip': False, 'tail_attachment': False, 'body_scale': False},
                'protected_properties': [],
                'provenance': {'position': 'DEFAULT_PLACEMENT', 'width': 'DEFAULT_PLACEMENT', 'tail_tip': 'AUTO', 'dialogue': 'DIALOGUE_REVISION', 'auto_eligible': True},
                'expressive': {'balloon_style': 'CAPTION' if not e['speaker'] else 'NORMAL', 'spans': [], 'text_sha256': xp.text_hash(e['text'])},
            })
    return out


def _compose_ops(w, page_id, state, ops):
    """Compose new ops on top of any existing panel_dialogue_revision so the record always applies cleanly to DIALOGUE_BINDING.json."""
    d = w.page_dir(page_id)
    prev_ops = []
    if state.get('panel_dialogue_revision'):
        prev_rec = de.record(w.root, state['panel_dialogue_revision'], SCHEMA, 'DIALOGUE_REVISION')
        prev_ops = list(prev_rec.get('ops') or [])
    base_entries = ws.read_json(d / 'DIALOGUE_BINDING.json')['entries']
    before_entries = de.expected(state, w.root, d, base_entries)
    # Apply new ops on top of before_entries first to validate against what the user currently sees
    after_entries = de.apply_revision_ops(before_entries, ops, 'DIALOGUE_REVISION')
    combined_ops = prev_ops + list(ops)
    # Verify combined_ops from base_entries (+ extension if any) reproduces after_entries
    base_plus_ext = de.expected({k: v for k, v in state.items() if k != 'panel_dialogue_revision'}, w.root, d, base_entries)
    check_after = de.apply_revision_ops(base_plus_ext, combined_ops, 'DIALOGUE_REVISION')
    need(check_after == after_entries, 'DIALOGUE_REVISION_COMPOSITION_MISMATCH')
    return combined_ops, before_entries, after_entries


def _build_record(w, page_id, combined_ops, actor='HUMAN', note=None):
    d = w.page_dir(page_id)
    binding_sha = hashlib.sha256((d / 'DIALOGUE_BINDING.json').read_bytes()).hexdigest().upper()
    return {
        'schema': SCHEMA,
        'project_id': w.config['project_id'],
        'page': page_id,
        'source_script_rewritten': False,
        'base_dialogue_binding_sha256': binding_sha,
        'ops': combined_ops,
        'authored_by': actor,
        'note': (note or None),
        'created_utc': time.time(),
    }


def _clean_state_refs(state, valid_ids):
    """Remove references to deleted balloon ids from optional state maps without touching unaffected balloons."""
    if isinstance(state.get('expressive_overrides'), dict):
        cleaned = {}
        for prop, mapping in state['expressive_overrides'].items():
            if isinstance(mapping, dict):
                cleaned[prop] = {k: v for k, v in mapping.items() if k in valid_ids}
            else:
                cleaned[prop] = mapping
        state['expressive_overrides'] = cleaned
    if isinstance(state.get('bubble_layer_order'), list):
        state['bubble_layer_order'] = [x for x in state['bubble_layer_order'] if x in valid_ids]
    bc = state.get('bubble_connections')
    if isinstance(bc, dict):
        state['bubble_connections'] = {k: v for k, v in bc.items() if k in valid_ids and (not isinstance(v, dict) or v.get('target') in valid_ids)}
    elif isinstance(bc, list):
        state['bubble_connections'] = [c for c in bc if isinstance(c, dict) and c.get('a') in valid_ids and c.get('b') in valid_ids]


def _validate_in_subprocess(project_root, page_id, state, rev_record):
    """Validate candidate state + DIALOGUE_REVISION/v1 via engine.scene in an isolated subprocess (reads only, writes nothing to project)."""
    with tempfile.TemporaryDirectory(prefix='dlgrev-') as td:
        st_file = Path(td) / 'state.json'
        rec_file = Path(td) / 'record.json'
        st_file.write_bytes(ws.canonical(state))
        rec_file.write_bytes(ws.canonical(rev_record))
        cmd = [sys.executable, '-m', 'sandwich_studio.dialogue_revisions', 'check', '--project', str(project_root), '--page', page_id, '--state', str(st_file), '--record', str(rec_file)]
        env = dict(os.environ, PYTHONIOENCODING='utf-8'); env.pop('SANDWICH_STUDIO_PROJECT', None)
        try: r = subprocess.run(cmd, cwd=str(ws.PRODUCT_ROOT), env=env, capture_output=True, timeout=120)
        except subprocess.TimeoutExpired: raise DialogueRevisionError('DIALOGUE_REVISION_CHECK_TIMEOUT')
        if r.returncode:
            msg = (r.stderr.decode('utf-8', 'replace').strip().splitlines() or ['DIALOGUE_REVISION_INVALID'])[-1]
            raise DialogueRevisionError(msg[:400])
        return json.loads(r.stdout.decode('utf-8').strip().splitlines()[-1])


def preview(w, page_id, ops, actor='HUMAN', note=None):
    """Compute dialogue diff, build candidate state preserving unaffected balloons, and validate via engine.scene. Writes nothing."""
    need(note is None or (isinstance(note, str) and len(note) <= 500 and note.isprintable()), 'DIALOGUE_REVISION_NOTE_INVALID')
    d = w.page_dir(page_id); draft_store.recover(d / 'draft')
    h = w.page(page_id)['lettering']['head']
    need(h is not None, 'NO_LETTERING_DRAFT: open the page once in the lettering editor first')
    state = w._snapshot(d, h['hash'])
    combined_ops, before_entries, after_entries = _compose_ops(w, page_id, state, ops)
    rec = _build_record(w, page_id, combined_ops, actor=actor, note=note)
    nxt = copy.deepcopy(state)
    nxt['balloons'] = _next_balloons(state, after_entries)
    _clean_state_refs(nxt, {b['id'] for b in nxt['balloons']})
    nxt['panel_dialogue_revision'] = {'path': '__PREVIEW__', 'sha256': '0' * 64}
    res = _validate_in_subprocess(w.root, page_id, nxt, rec)
    return {
        'page': page_id, 'head': h['hash'], 'revision': h['revision'],
        'diff': _diff(before_entries, after_entries),
        'valid': not res['errors'], 'errors': res['errors'], 'warnings': res['warnings'], 'findings': res['findings'],
        'svg': res['svg'], 'balloon_count': len(nxt['balloons']),
    }


def apply(w, page_id, ops, actor='HUMAN', note=None, provenance=None):
    """Write immutable DIALOGUE_REVISION/v1 record and commit a new draft revision (preserving INITIAL_STATE.json and all prior revisions)."""
    need(note is None or (isinstance(note, str) and len(note) <= 500 and note.isprintable()), 'DIALOGUE_REVISION_NOTE_INVALID')
    with draft_store.PageLock(w.page_dir(page_id)):
        d = w.page_dir(page_id); draft_store.recover(d / 'draft')
        h = w.page(page_id)['lettering']['head']
        need(h is not None, 'NO_LETTERING_DRAFT: open the page once in the lettering editor first')
        need(draft_store.aligned(d / 'draft'), 'DRAFT_HISTORY_INCOMPLETE')
        state = w._snapshot(d, h['hash'])
        combined_ops, before_entries, after_entries = _compose_ops(w, page_id, state, ops)
        rec = _build_record(w, page_id, combined_ops, actor=actor, note=note)
        rec_bytes = ws.canonical(rec)
        rec_sha = hashlib.sha256(rec_bytes).hexdigest().upper()
        rel = f'pages/{page_id}/dialogue-revisions/DR_{rec_sha[:12]}.json'
        rec_path = w.within(w.root / rel, 'dialogue revision record')
        nxt = copy.deepcopy(state)
        nxt['balloons'] = _next_balloons(state, after_entries)
        _clean_state_refs(nxt, {b['id'] for b in nxt['balloons']})
        nxt['panel_dialogue_revision'] = {'path': rel, 'sha256': rec_sha}
        res = _validate_in_subprocess(w.root, page_id, nxt, rec)
        need(not res['errors'], 'DIALOGUE_REVISION_HAS_HARD_ERRORS: ' + '; '.join(res['errors'][:3]))
        rec_path.parent.mkdir(parents=True, exist_ok=True)
        if not rec_path.exists(): safe_files.put(rec_path, rec_bytes)
        prov = provenance or {'actor': actor, 'property': 'panel_dialogue_revision', 'channel': 'HUMAN_LOCAL_BROWSER_SESSION'}
        q = {'operation': 'DIALOGUE_REVISION', 'record': {'path': rel, 'sha256': rec_sha}, 'base_hash': h['hash'], 'revision': h['revision']}
        nh = artwork.commit_state(w, page_id, h['hash'], h['revision'], nxt, q, prov)
        return {
            'page': page_id, 'new_head': nh['hash'], 'new_revision': nh['revision'],
            'record': {'path': rel, 'sha256': rec_sha}, 'diff': _diff(before_entries, after_entries),
            'warnings': res['warnings'], 'findings': res['findings'],
            'note': 'New working draft revision with revised dialogue. Appointed script, INITIAL_STATE, SELECTED and FINAL are unchanged.',
        }


def propose(w, page_id, ops, actor='AGENT', note=None):
    """Prepare a validated dialogue-revision proposal for HUMAN review in the Inbox. Never modifies the draft."""
    prev = preview(w, page_id, ops, actor=actor, note=note)
    pid = f'DREV-{secrets.token_hex(4).upper()}'
    prop = {
        'schema': PROPOSAL_SCHEMA, 'proposal_id': pid, 'project_id': w.config['project_id'],
        'page': page_id, 'base_head': prev['head'], 'base_revision': prev['revision'],
        'ops': ops, 'diff': prev['diff'], 'note': (note or None), 'proposed_by': actor,
        'valid': prev['valid'], 'errors': prev['errors'], 'warnings': prev['warnings'], 'created_utc': time.time(),
    }
    prop['proposal_sha256'] = ws.digest(prop)
    p = w.within(w.page_dir(page_id) / 'dialogue-revisions' / f'PROPOSAL_{pid}.json', 'dialogue revision proposal')
    p.parent.mkdir(parents=True, exist_ok=True)
    safe_files.put(p, ws.canonical(prop))
    return prop


def show_proposal(w, page_id, proposal_id):
    need(isinstance(proposal_id, str) and proposal_id.startswith('DREV-') and len(proposal_id) <= 32, 'DIALOGUE_PROPOSAL_ID_INVALID')
    p = w.within(w.page_dir(page_id) / 'dialogue-revisions' / f'PROPOSAL_{proposal_id}.json', 'dialogue revision proposal')
    need(p.is_file(), 'DIALOGUE_PROPOSAL_NOT_FOUND')
    prop = ws.read_json(p)
    need(prop.get('schema') == PROPOSAL_SCHEMA, 'DIALOGUE_PROPOSAL_SCHEMA')
    return prop


def apply_proposal(w, page_id, proposal_id, expected_sha256, request_id=None):
    prop = show_proposal(w, page_id, proposal_id)
    need(prop.get('proposal_sha256') == expected_sha256, 'DIALOGUE_PROPOSAL_CHANGED')
    h = w.page(page_id)['lettering']['head']
    need(h is not None and h['hash'] == prop['base_head'] and h['revision'] == prop['base_revision'], 'DRAFT_CHANGED_SINCE_PROPOSAL')
    return apply(w, page_id, prop['ops'], actor='HUMAN', note=prop.get('note'),
                 provenance={'actor': 'HUMAN', 'property': 'panel_dialogue_revision', 'channel': 'HUMAN_LOCAL_BROWSER_SESSION', 'proposal_id': proposal_id, **({'decision_request': request_id} if request_id else {})})


def _cli_check(argv):
    import argparse
    from sandwich_lettering import engine as e, server as sv
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd'); ap.add_argument('--project', required=True); ap.add_argument('--page', required=True)
    ap.add_argument('--state', required=True); ap.add_argument('--record', required=True)
    a = ap.parse_args(argv)
    root = sv.project_config.resolve_root(a.project)
    sv.bind(root, a.page, 0, None)
    state = json.loads(Path(a.state).read_bytes().decode('utf-8'))
    rec = json.loads(Path(a.record).read_bytes().decode('utf-8'))
    orig_record = de.record
    def _mem_record(r_root, ref, schema, code):
        if schema == SCHEMA and isinstance(ref, dict) and (ref.get('path') == '__PREVIEW__' or not (Path(r_root) / ref.get('path', '')).is_file()):
            return rec
        return orig_record(r_root, ref, schema, code)
    de.record = _mem_record
    try:
        state = dict(state, panel_dialogue_revision={'path': '__PREVIEW__', 'sha256': '0' * 64})
        sc = sv.scene_for(state)
    finally:
        de.record = orig_record
    errs = [f['code'] for f in sc['findings'] if f.get('level') in ('ERROR', 'HARD_INVALID')]
    warns = [f['code'] for f in sc['findings'] if f.get('level') == 'WARNING']
    print(json.dumps({'errors': errs, 'warnings': warns, 'findings': sc['findings'], 'svg': sc['svg']}))
    return 0


if __name__ == '__main__':
    try: sys.exit(_cli_check(sys.argv[1:]))
    except Exception as ex:
        from sandwich_lettering.english import said
        print(said(ex), file=sys.stderr); sys.exit(2)
