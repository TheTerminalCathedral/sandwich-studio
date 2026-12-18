"""Authorized dialogue extensions and artwork successors. VALIDATION AND FINDINGS ONLY.

A page's dialogue comes from its hash-bound `DIALOGUE_BINDING.json` (the approved script for that page). Two optional,
explicitly sourced records may be appointed by a saved page state. Both are project-relative, read once, bounded and
hash-bound:

* `panel_dialogue_extension` -> a `DIALOGUE_EXTENSION/v1` record. It appends exact, already authored entries after the
  bound script, for example a line that HUMAN added to one panel without rewriting the script. The record names the
  exact base script it extends (sha256), the artwork it was authorized against, and a HUMAN authorization document
  (sha256). It never replaces or edits a script entry; its ids must be new. The text is used byte for byte. This module
  never creates, completes or rewrites dialogue.
* `art_rebind_authority` -> an `ARTWORK_SUCCESSOR/v1` record. It states that the page's current artwork is an accepted
  successor of an earlier artwork. It approves no dialogue, regions or lettering. Regions whose geometry was kept from
  the earlier artwork carry a declared status, and each such region gets a WARNING finding
  `REGION_PROPOSAL_REVIEW_REQUIRED` that asks for a fresh review. An extension authorized against the earlier artwork
  stays valid only through a successor record that names that exact extension.

Any mismatch fails closed with a `DIALOGUE_EXTENSION_*` or `ARTWORK_SUCCESSOR_*` error, and the page does not open."""
import hashlib, json
from pathlib import Path
from . import panel_borders as pb

EXTENSION = 'DIALOGUE_EXTENSION/v1'
REVISION = 'DIALOGUE_REVISION/v1'
SUCCESSOR = 'ARTWORK_SUCCESSOR/v1'
MAX_RECORD = 1024 * 1024
ENTRY_KEYS = {'entry_id', 'panel', 'reading_order', 'speaker', 'text'}


def _check_entry_text(text, speaker, code):
    need(isinstance(speaker, str) and isinstance(text, str) and text, code + '_MALFORMED')
    need(not any(ord(c) < 32 or 127 <= ord(c) < 160 or 0x202A <= ord(c) <= 0x202E or 0x2066 <= ord(c) <= 0x2069 for c in text + speaker), code + '_MALFORMED')


def apply_revision_ops(entries, ops, code='DIALOGUE_REVISION'):
    """Apply validated add / replace / remove operations to a list of dialogue entries without mutating inputs."""
    need(isinstance(ops, list) and len(ops) > 0, code + '_MALFORMED')
    cur = [dict(e) for e in entries]
    for item in ops:
        need(isinstance(item, dict), code + '_MALFORMED')
        op = item.get('op')
        if op == 'add':
            x = item.get('entry')
            need(isinstance(x, dict) and set(x) == ENTRY_KEYS, code + '_MALFORMED')
            need(type(x['panel']) is int and x['panel'] >= 1 and type(x['reading_order']) is int and x['reading_order'] >= 1 and isinstance(x['entry_id'], str) and x['entry_id'], code + '_MALFORMED')
            _check_entry_text(x['text'], x['speaker'], code)
            need(all(e['entry_id'] != x['entry_id'] for e in cur), code + '_DUPLICATE_ENTRY')
            cur.append(dict(x))
        elif op == 'replace':
            eid = item.get('entry_id')
            idx = next((i for i, e in enumerate(cur) if e['entry_id'] == eid), None)
            need(idx is not None, code + '_ENTRY_NOT_FOUND')
            updated = dict(cur[idx])
            changed = False
            if 'text' in item:
                _check_entry_text(item['text'], updated['speaker'], code); updated['text'] = item['text']; changed = True
            if 'speaker' in item:
                _check_entry_text(updated['text'], item['speaker'], code); updated['speaker'] = item['speaker']; changed = True
            if 'panel' in item:
                need(type(item['panel']) is int and item['panel'] >= 1, code + '_MALFORMED'); updated['panel'] = item['panel']; changed = True
            if 'reading_order' in item:
                need(type(item['reading_order']) is int and item['reading_order'] >= 1, code + '_MALFORMED'); updated['reading_order'] = item['reading_order']; changed = True
            need(changed, code + '_MALFORMED')
            cur[idx] = updated
        elif op == 'remove':
            eid = item.get('entry_id')
            idx = next((i for i, e in enumerate(cur) if e['entry_id'] == eid), None)
            need(idx is not None, code + '_ENTRY_NOT_FOUND')
            cur.pop(idx)
        else:
            raise ValueError(code + '_MALFORMED')
    return cur


def need(ok, why):
    if not ok: raise ValueError(why)


def bound_file(root, ref, code, limit=None):
    """Read a project-relative, singly-linked, size-bounded file once and verify its sha256. Returns the bytes."""
    need(isinstance(ref, dict) and set(ref) == {'path', 'sha256'}, code + '_MALFORMED')
    old = pb.MAX_FILE
    try:
        if limit: pb.MAX_FILE = limit
        return pb.read_bound(pb.asset_path(root, ref['path'], code), ref['sha256'], code)
    finally: pb.MAX_FILE = old


def record(root, ref, schema, code):
    try: v = json.loads(bound_file(root, ref, code, MAX_RECORD).decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError): raise ValueError(code + '_MALFORMED')
    need(isinstance(v, dict) and v.get('schema') == schema, code + '_SCHEMA'); return v


def successor(state, root):
    """The validated artwork-successor record of this state, or None."""
    ref = state.get('art_rebind_authority')
    if not ref: return None
    r = record(root, ref, SUCCESSOR, 'ARTWORK_SUCCESSOR')
    need(r.get('approves_dialogue') is False and r.get('approves_regions') is False and r.get('approves_lettering') is False, 'ARTWORK_SUCCESSOR_SCOPE_INVALID')
    need(isinstance(r.get('parent_source_sha256'), str) and len(r['parent_source_sha256']) == 64, 'ARTWORK_SUCCESSOR_MALFORMED')
    need(r.get('new_source') == state['registration']['source'], 'ARTWORK_SUCCESSOR_MISMATCH')
    need(r['parent_source_sha256'] != state['registration']['source']['sha256'], 'ARTWORK_SUCCESSOR_MALFORMED')
    bound_file(root, r.get('human_acceptance'), 'ARTWORK_SUCCESSOR_ACCEPTANCE')
    ev = r.get('evidence'); need(isinstance(ev, list), 'ARTWORK_SUCCESSOR_MALFORMED')
    for x in ev: bound_file(root, x, 'ARTWORK_SUCCESSOR_EVIDENCE')
    rf = r.get('retained_region_finding'); need(isinstance(rf, dict) and set(rf) == {'status', 'message'} and all(isinstance(rf[k], str) and rf[k] for k in rf), 'ARTWORK_SUCCESSOR_MALFORMED')
    need(r.get('dialogue_extension') is None or isinstance(r.get('dialogue_extension'), dict), 'ARTWORK_SUCCESSOR_MALFORMED')
    return r


def expected(state, root, page_dir, base):
    """The exact dialogue the state must carry: the bound script, plus any appointed extension and/or page dialogue revision."""
    entries = list(base)
    ref = state.get('panel_dialogue_extension')
    if ref:
        a = record(root, ref, EXTENSION, 'DIALOGUE_EXTENSION')
        need(a.get('source_script_rewritten') is False, 'DIALOGUE_EXTENSION_REWRITES_SCRIPT')
        need(a.get('base_dialogue_binding_sha256') == hashlib.sha256((Path(page_dir) / 'DIALOGUE_BINDING.json').read_bytes()).hexdigest().upper(), 'DIALOGUE_EXTENSION_BASE_CHANGED')
        bound_file(root, a.get('authorization'), 'DIALOGUE_EXTENSION_AUTHORIZATION')
        ext_entries = a.get('entries'); need(isinstance(ext_entries, list) and ext_entries, 'DIALOGUE_EXTENSION_MALFORMED')
        ids = {e['entry_id'] for e in entries}
        for x in ext_entries:
            need(isinstance(x, dict) and set(x) == ENTRY_KEYS, 'DIALOGUE_EXTENSION_MALFORMED')
            need(type(x['panel']) is int and type(x['reading_order']) is int and isinstance(x['speaker'], str) and isinstance(x['text'], str) and x['text'] and isinstance(x['entry_id'], str) and x['entry_id'], 'DIALOGUE_EXTENSION_MALFORMED')
            need(x['entry_id'] not in ids, 'DIALOGUE_EXTENSION_REPLACES_ENTRY'); ids.add(x['entry_id'])
            need(not any(ord(c) < 32 or 127 <= ord(c) < 160 or 0x202A <= ord(c) <= 0x202E or 0x2066 <= ord(c) <= 0x2069 for c in x['text'] + x['speaker']), 'DIALOGUE_EXTENSION_MALFORMED')
        src = state['registration']['source']['sha256']
        if a.get('source_sha256') != src:  # authorized against an earlier artwork: only through a successor naming this extension
            s = successor(state, root)
            need(s is not None and s['parent_source_sha256'] == a.get('source_sha256') and s.get('dialogue_extension') == ref, 'DIALOGUE_EXTENSION_SOURCE_CHANGED')
        entries = entries + list(ext_entries)
    rev_ref = state.get('panel_dialogue_revision')
    if rev_ref:
        rv = record(root, rev_ref, REVISION, 'DIALOGUE_REVISION')
        need(rv.get('source_script_rewritten') is False, 'DIALOGUE_REVISION_REWRITES_SCRIPT')
        need(rv.get('base_dialogue_binding_sha256') == hashlib.sha256((Path(page_dir) / 'DIALOGUE_BINDING.json').read_bytes()).hexdigest().upper(), 'DIALOGUE_REVISION_BASE_CHANGED')
        entries = apply_revision_ops(entries, rv.get('ops'), 'DIALOGUE_REVISION')
    return entries


def decorate(state, result, root):
    """Scene findings for regions kept from an earlier artwork (appended last, as warnings)."""
    s = successor(state, root)
    if s is None: return result
    result = dict(result, art_rebind_authority=state['art_rebind_authority'], findings=list(result['findings']))
    status, message = s['retained_region_finding']['status'], s['retained_region_finding']['message']
    for r in state['regions']:
        if r.get('status') == status:
            result['findings'].append({'code': 'REGION_PROPOSAL_REVIEW_REQUIRED', 'level': 'WARNING', 'panel': r['panel'], 'objects': [], 'detail': {'region': r['id'], 'authority': r['authority'], 'message': message}})
    result['warnings'] = sum(f['level'] == 'WARNING' for f in result['findings'])
    return result


RESEARCH_EXTENSION = 'PAGE_LOCAL_DIALOGUE_EXTENSION/v1.0'


def convert_research_extension(obj, base_binding_sha256):
    """A research-format page-local extension record (one entry) as the `DIALOGUE_EXTENSION/v1` record that replaced it:
    the same meaning, nothing added or completed. The import contract recomputes this from the original record that the
    package keeps beside the converted one, and refuses any difference. Pure: reads and writes nothing."""
    need(isinstance(obj, dict) and obj.get('schema') == RESEARCH_EXTENSION, 'RESEARCH_EXTENSION_SCHEMA')
    need(obj.get('source_script_rewritten') is False, 'RESEARCH_EXTENSION_REWRITES_SCRIPT')
    need(obj.get('original_dialogue_binding_sha256') == base_binding_sha256, 'RESEARCH_EXTENSION_BASE_IS_NOT_THE_PAGE_BINDING')
    e = obj.get('entry'); need(isinstance(e, dict) and set(e) == ENTRY_KEYS, 'RESEARCH_EXTENSION_ENTRY_SHAPE')
    for k in ('human_order', 'source_sha256'): need(k in obj, 'RESEARCH_EXTENSION_INCOMPLETE')
    return {'schema': EXTENSION, 'source_script_rewritten': False, 'base_dialogue_binding_sha256': obj['original_dialogue_binding_sha256'],
            'authorization': obj['human_order'], 'entries': [e], 'source_sha256': obj['source_sha256'],
            'migrated_from': {'schema': RESEARCH_EXTENSION, 'scope': obj.get('scope'), 'artwork_changed': obj.get('artwork_changed')}}


def corpus(root, page_dir):
    """Texts a page can show: its bound script plus the entries of the extension its initial state appoints (used for
    face qualification, so an authorized extension line is qualified like any script line)."""
    page_dir = Path(page_dir); base = json.loads((page_dir / 'DIALOGUE_BINDING.json').read_text(encoding='utf-8'))['entries']
    st = page_dir / 'INITIAL_STATE.json'
    state = json.loads(st.read_text(encoding='utf-8')) if st.is_file() else {}
    return [e['text'] for e in (expected(state, root, page_dir, base) if state.get('panel_dialogue_extension') else base)]
