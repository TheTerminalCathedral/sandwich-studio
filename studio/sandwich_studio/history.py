"""Native historical evidence and provenance store (WP01): `history import-check`, `history import`, `history show`.

A comic made elsewhere has a history: approval events, review versions, selections, FINAL records, appointments, verbatim
HUMAN orders, draft histories, preservation receipts. This module keeps that history inside the project as EVIDENCE:

    sources/history/evidence/<RAW_SHA256><ext>              every evidence file, byte for byte, written once
    sources/history/imports/<HISTORY_ID>/HISTORY_RECORD.json one record per history package (schema HISTORY_RECORD/v1)
    sources/history/imports/<HISTORY_ID>/HISTORY_PACKAGE.json the package manifest as it was given

What it guarantees:
- The package follows the rules of the import contract (docs/IMPORT-CONTRACT.md): every file read once, hash-bound,
  inside the package, no links, no repeated JSON keys, no unknown fields; evidence verified under its hash convention;
  history entries checked by the same validator (kinds, authority, evidence status, roles, shared subjects, relations
  without cycles, no two currents, no current that is superseded or rests only on the historical CRLF convention).
- Hash-chained event logs are verified as chains: each event's file name is the SHA-256 of its bytes, `previous` names
  the event before it, revisions run 1..n without gaps, and a declared head names the last event.
- Version manifests are verified against the files they name. Draft histories in the Studio's own draft format
  (`history.jsonl` and `snapshots/<digest>.json`) are replayed: every step starts where the one before ended, and every
  state it names whose snapshot is in the package has exactly that digest.
- History is never a decision. Nothing here is read by approvals, decisions, story or masters as their state; no Studio
  approval, selection, FINAL record, appointment or decision is created, nothing becomes current, nothing is accepted.
- The store is write-once. Each time it is read, every evidence file is verified again; a changed or missing file is
  reported (HISTORY_EVIDENCE_CHANGED, HISTORY_EVIDENCE_MISSING), never repaired and never deleted.

The history of a page import (WP09, `sources/imports/*/IMPORT_RECORD.json`) is shown in the same view."""
import json, re
from pathlib import Path
from sandwich_lettering import safe_files
from sandwich_lettering.english import said
from . import import_contract as ic, workspace as ws, authoring, problems, project_init

PACKAGE_SCHEMA = 'SANDWICH_HISTORY_PACKAGE/v1'
RECORD_SCHEMA = 'HISTORY_RECORD/v1'
MANIFEST = 'HISTORY_PACKAGE.json'
STORE = 'sources/history'
LABEL = 'Historical, not a Studio decision'
ACCEPTANCE = 'NOT_ACCEPTED: history is evidence; it never makes anything current, approved or authoritative. The HUMAN decides in the Studio.'
MAX_CHAIN = 1000
MAX_DRAFT_LINES = 20000
need = ic.need
sha = ic.sha


# ---- validation (pure: no project writes) -------------------------------------------------------------------------
def validate(folder):
    """Read and check a history package. Returns the plan."""
    try: return _validate(folder)
    except (TypeError, AttributeError, KeyError, IndexError, RecursionError):  # a value of the wrong shape in the package
        raise ic.ImportContractError('HISTORY_PACKAGE_INVALID: a value in the package has the wrong form (see docs/HISTORY-STORE.md)') from None


def _validate(folder, pkg=None):
    pkg = pkg or ic.Package(folder, MANIFEST); m = pkg.manifest
    ic.keys(m, ('schema', 'source'), ('evidence', 'history', 'chains', 'draft_histories'))
    need(m['schema'] == PACKAGE_SCHEMA, 'HISTORY_PACKAGE_SCHEMA_UNSUPPORTED')
    src = ic.keys(m['source'], ('label', 'tool'), what='source'); ic.text(src['label'], 'source.label', 120); ic.text(src['tool'], 'source.tool', 120)
    need(not any(x in src['label'] + src['tool'] for x in ('/', '\\', ':')), 'IMPORT_SOURCE_LABEL_IS_A_PATH: name the source, not where it is')
    evidence = ic.read_evidence(pkg, m.get('evidence') or [])
    history = ic.check_history(m.get('history') or [], evidence)
    ids = {h['id'] for h in history}; seen = set()
    def own_id(v, what):
        need(isinstance(v, str) and ic.ID.match(v) is not None and v not in seen and v not in ids, f'HISTORY_ID_INVALID_OR_DUPLICATE: {what}'); seen.add(v); return v
    used = set()  # an evidence file plays one part in one chain: never an event twice, never an event and a head
    chains = [check_chain(c, evidence, ids, own_id, i, used) for i, c in enumerate(_list(m.get('chains'), 'chains'))]
    drafts = [check_draft(d, evidence, ids, own_id, i) for i, d in enumerate(_list(m.get('draft_histories'), 'draft_histories'))]
    need(history or chains or drafts, 'HISTORY_PACKAGE_EMPTY: a history package gives at least one history entry, chain or draft history')
    return {'package': pkg, 'manifest': m, 'history_id': 'HIS_' + sha(pkg.manifest_bytes)[:24], 'source': src, 'evidence': evidence, 'history': history, 'chains': chains, 'draft_histories': drafts}


def _list(v, what):
    need(v is None or isinstance(v, list), f'HISTORY_PACKAGE_INVALID: {what} must be a list'); return v or []


def _subject(s, what):
    ic.keys(s, ('type', 'id'), what=what); need(s['type'] in ic.SUBJECT_TYPES and isinstance(s['id'], str) and ic.ID.match(s['id']) is not None, f'IMPORT_HISTORY_SUBJECTS_INVALID: {what}')
    return {'type': s['type'], 'id': s['id']}


def _json_evidence(evidence, eid, what):
    e = evidence.get(eid) if isinstance(eid, str) else None; need(e is not None, f'HISTORY_EVIDENCE_UNKNOWN: {what}')
    v = ic.json_of(e['bytes'], what); return e, v


def check_chain(c, evidence, ids, own_id, i, used):
    """A hash-chained event log: oldest event first. Each event is a JSON object with an integer `revision` and
    `previous` (null for the first); its identity is the SHA-256 of its bytes, which is also its file name."""
    what = f'chains[{i}]'
    ic.keys(c, ('id', 'subject', 'events'), ('head', 'versions', 'history'), what); own_id(c['id'], what); subject = _subject(c['subject'], what + '.subject')
    if 'history' in c: need(c['history'] in ids, f'HISTORY_ENTRY_UNKNOWN: {what}.history')
    ev = c['events']; need(isinstance(ev, list) and 0 < len(ev) <= MAX_CHAIN and len(set(map(str, ev))) == len(ev), f'HISTORY_CHAIN_EVENTS_INVALID: {what}')
    roles = [x for x in ev] + ([c['head']] if 'head' in c else [])
    need(all(isinstance(x, str) for x in roles) and not (set(roles) & used) and len(set(roles)) == len(roles), f'HISTORY_CHAIN_EVIDENCE_REUSED: {what} uses an evidence file that is already an event or a head'); used.update(roles)
    out, before = [], None
    for n, eid in enumerate(ev, 1):
        e, v = _json_evidence(evidence, eid, f'{what}.events[{n - 1}]')
        need(e['matched_convention'] == 'RAW_BYTES', f'HISTORY_CHAIN_EVENT_NOT_RAW_BYTES: {what} event {eid} (an event is identified by the hash of its exact bytes)')
        need(e['recorded_path'] is not None, f'HISTORY_CHAIN_EVENT_NAME_MISSING: {what} event {eid} needs the recorded_path of its file (its name is its hash)')
        stem = Path(e['recorded_path']).name.rsplit('.', 1)[0]
        need(stem.upper() == e['raw_sha256'], f'HISTORY_CHAIN_EVENT_NAME_IS_NOT_ITS_HASH: {what} event {eid}')
        need(isinstance(v, dict) and type(v.get('revision')) is int and 'previous' in v, f'HISTORY_CHAIN_EVENT_INVALID: {what} event {eid} needs an integer revision and previous')
        need(v['revision'] == n, f'HISTORY_CHAIN_REVISION_GAP: {what} event {eid} is revision {v["revision"]}, expected {n}')
        prev = v['previous']; need(prev is None if before is None else (isinstance(prev, str) and prev.upper() == before), f'HISTORY_CHAIN_BROKEN: {what} event {eid} does not follow the event before it')
        out.append({'evidence': eid, 'sha256': e['raw_sha256'], 'revision': n, 'label': v.get('status') if isinstance(v.get('status'), str) else None})
        before = e['raw_sha256']
    head = None
    if 'head' in c:
        _, hv = _json_evidence(evidence, c['head'], f'{what}.head'); need(isinstance(hv, dict) and isinstance(hv.get('hash'), str), f'HISTORY_CHAIN_HEAD_INVALID: {what}')
        need(hv['hash'].upper() == before and (type(hv.get('revision', len(out))) is int and hv.get('revision', len(out)) == len(out)), f'HISTORY_CHAIN_HEAD_DIFFERS: {what} head does not name the last event of the chain')
        head = c['head']
    versions = []
    for k, vv in enumerate(_list(c.get('versions'), what + '.versions')):
        ic.keys(vv, ('version', 'files'), what=f'{what}.versions[{k}]'); _, man = _json_evidence(evidence, vv['version'], f'{what}.versions[{k}]')
        need(isinstance(man, dict) and isinstance(man.get('files'), dict), f'HISTORY_VERSION_INVALID: {what}.versions[{k}] needs a files list of name and hash')
        need(isinstance(vv['files'], dict) and all(isinstance(x, str) for x in vv['files'].values()), f'HISTORY_VERSION_INVALID: {what}.versions[{k}].files')
        for name, fid in sorted(vv['files'].items()):
            f = evidence.get(fid); need(f is not None, f'HISTORY_EVIDENCE_UNKNOWN: {what}.versions[{k}].files.{name[:40]}')
            need(isinstance(man['files'].get(name), str) and man['files'][name].upper() == f['raw_sha256'], f'HISTORY_VERSION_FILE_DIFFERS: {what}.versions[{k}] {name[:60]}')
        versions.append({'version': vv['version'], 'files': dict(sorted(vv['files'].items())), 'files_not_in_package': sorted(set(man['files']) - set(vv['files']))})
    return {'id': c['id'], 'subject': subject, 'history': c.get('history'), 'events': out, 'head': head, 'versions': versions, 'verified': True}


def check_draft(d, evidence, ids, own_id, i):
    """A draft history in the Studio's draft format: `history.jsonl` lines {base_hash, new_hash, ...}, each starting where
    the line before it ended; snapshots named by the digest of their canonical JSON. The chain is verified by its hashes;
    revision numbers (`base_revision`, `revision`, the head's `revision`) are kept as given, because older editors counted
    undo and redo steps differently."""
    what = f'draft_histories[{i}]'
    ic.keys(d, ('id', 'subject', 'history'), ('snapshots', 'head', 'note'), what); own_id(d['id'], what); subject = _subject(d['subject'], what + '.subject')
    if 'note' in d: ic.text(d['note'], f'{what}.note')
    e = evidence.get(d['history']) if isinstance(d['history'], str) else None; need(e is not None, f'HISTORY_EVIDENCE_UNKNOWN: {what}.history')
    need(e['matched_convention'] == 'RAW_BYTES', f'HISTORY_DRAFT_NOT_RAW_BYTES: {what}')
    try: text = e['bytes'].decode('utf-8', 'strict')
    except UnicodeDecodeError: raise ic.ImportContractError(f'IMPORT_TEXT_NOT_UTF8: {what}') from None
    need('\r' not in text and text.endswith('\n') and '\n\n' not in text, f'HISTORY_DRAFT_INVALID: {what} needs whole lines, each ended by one LF')
    lines = text.split('\n')[:-1]; need(0 < len(lines) <= MAX_DRAFT_LINES, f'HISTORY_DRAFT_INVALID: {what} has no lines or too many')
    steps = []
    for n, line in enumerate(lines):
        v = ic.json_of(line.encode('utf-8'), f'{what} line {n + 1}')
        need(isinstance(v, dict) and ws.is_hash(v.get('base_hash')) and ws.is_hash(v.get('new_hash')), f'HISTORY_DRAFT_LINE_INVALID: {what} line {n + 1} needs base_hash and new_hash')
        need(not steps or v['base_hash'] == steps[-1]['new_hash'], f'HISTORY_DRAFT_BROKEN: {what} line {n + 1} does not start where line {n} ended')
        steps.append({'base_hash': v['base_hash'], 'new_hash': v['new_hash']})
    snaps = {}
    for k, sid in enumerate(_list(d.get('snapshots'), what + '.snapshots')):
        _, sv = _json_evidence(evidence, sid, f'{what}.snapshots[{k}]'); dg = ws.digest(sv)
        need(dg not in snaps, f'HISTORY_DRAFT_SNAPSHOT_DUPLICATE: {what}.snapshots[{k}]')
        rp = evidence[sid]['recorded_path']
        if rp is not None: need(Path(rp).name.rsplit('.', 1)[0].upper() == dg, f'HISTORY_DRAFT_SNAPSHOT_NAME_DIFFERS: {what}.snapshots[{k}] is not the state its name says')
        snaps[dg] = sid
    named = [steps[0]['base_hash']] + [s['new_hash'] for s in steps]
    need(set(snaps) <= set(named), f'HISTORY_DRAFT_SNAPSHOT_NOT_IN_HISTORY: {what} has a snapshot of a state its history never reaches')
    head = None
    if 'head' in d:
        _, hv = _json_evidence(evidence, d['head'], f'{what}.head')
        need(isinstance(hv, dict) and isinstance(hv.get('hash'), str) and hv['hash'].upper() == steps[-1]['new_hash'].upper(), f'HISTORY_DRAFT_HEAD_DIFFERS: {what} head does not name the last state of the history')
        head = d['head']
    return {'id': d['id'], 'subject': subject, 'history': d['history'], 'head': head, 'steps': len(steps), 'states': len(set(named)), 'first': steps[0]['base_hash'], 'last': steps[-1]['new_hash'],
            'snapshots': len(snaps), 'states_without_snapshot': len(set(named) - set(snaps)), 'note': d.get('note'), 'verified': True}


def open_questions(plan):
    q = ic.open_questions({'history': plan['history'], 'evidence': plan['evidence'], 'provenance': [], 'reference': True, 'page': None}, None)
    for c in plan['chains']:
        for v in c['versions']:
            if v['files_not_in_package']: q.append({'chain': c['id'], 'question': f'VERSION_FILES_NOT_IN_PACKAGE: {len(v["files_not_in_package"])} file(s) named by version {v["version"]} are not in the package'})
    for d in plan['draft_histories']:
        if d['states_without_snapshot']: q.append({'draft_history': d['id'], 'question': f'DRAFT_STATES_WITHOUT_SNAPSHOT: {d["states_without_snapshot"]} state(s) of this history have no snapshot in the package'})
    return q


def report(plan):
    return {'valid': True, 'history_id': plan['history_id'], 'evidence': len(plan['evidence']), 'history': len(plan['history']), 'chains': [{'id': c['id'], 'events': len(c['events'])} for c in plan['chains']],
            'draft_histories': [{'id': d['id'], 'steps': d['steps']} for d in plan['draft_histories']], 'open_questions': open_questions(plan), 'creates_studio_decisions': False,
            'note': 'Valid is not accepted. Imported history is evidence only: ' + LABEL + '.'}


# ---- the import ---------------------------------------------------------------------------------------------------
def evidence_path(e): return f'{STORE}/evidence/{e["raw_sha256"]}{e["ext"]}'


def import_history(root, folder):
    w = authoring.open_project(root); plan = validate(folder)
    store = w.root / STORE; rec_dir = store / 'imports' / plan['history_id']
    for q in (w.root / 'sources', store, store / 'evidence', store / 'imports'):
        need(not safe_files.is_link(q), 'IMPORT_LINK_REFUSED: ' + q.relative_to(w.root).as_posix() + ' is a link; the store is never written through a link')
        need(not q.exists() or q.is_dir(), 'HISTORY_STORE_INVALID: ' + q.relative_to(w.root).as_posix() + ' is not a folder')
    need(not rec_dir.exists(), 'HISTORY_ALREADY_IMPORTED: this exact package was imported before (its record is kept)')
    new_dirs = [q for q in (store, store / 'evidence', store / 'imports') if not q.exists()]
    made = []
    try:
        for e in sorted(plan['evidence'].values(), key=lambda e: e['id']):
            p = w.root / evidence_path(e)
            if p.exists(): need(not safe_files.is_link(p) and ws.sha(p) == e['raw_sha256'], 'HISTORY_EVIDENCE_CHANGED: ' + evidence_path(e) + ' is in the store with other bytes; nothing was changed')
            else: safe_files.put(p, e['bytes']); made.append(p)
        rec_dir.mkdir(parents=True); made.append(rec_dir)
        safe_files.put(rec_dir / MANIFEST, plan['package'].manifest_bytes)
        project_init.write(rec_dir / 'HISTORY_RECORD.json', make_record(plan))
    except BaseException as ex:
        for p in reversed(made):  # only what this attempt made; evidence that was there is never touched
            try:
                if p.is_dir(): [q.unlink() for q in p.iterdir() if q.is_file()]; p.rmdir()
                else: p.unlink()
            except OSError: pass
        for q in reversed(new_dirs):  # folders this attempt made, when they are empty again
            try: q.rmdir()
            except OSError: pass
        if isinstance(ex, (OSError, ValueError)): raise ic.ImportContractError(('HISTORY_NOT_DONE: nothing was added. ' + problems.explain(ex))[:700]) from None
        raise
    return {'history_id': plan['history_id'], 'record': f'{STORE}/imports/{plan["history_id"]}/HISTORY_RECORD.json', 'evidence': len(plan['evidence']), 'history': len(plan['history']),
            'chains': len(plan['chains']), 'draft_histories': len(plan['draft_histories']), 'open_questions': open_questions(plan), 'creates_studio_decisions': False,
            'note': 'Kept as evidence. Nothing was approved, selected, finalized, appointed or made current.'}


def _record_v1(plan):
    """HISTORY_RECORD/v1. FROZEN: a stored record is verified by building it again with this function, so its output for
    a given package must never change (tests pin it). A different record is a new schema with its own builder; v1
    records keep being verified with this one."""
    content = {}
    for e in plan['evidence'].values(): content.setdefault(e['raw_sha256'], []).append(e['id'])
    return {'schema': RECORD_SCHEMA, 'history_id': plan['history_id'], 'package_manifest_sha256': sha(plan['package'].manifest_bytes), 'source': plan['source'],
            'acceptance': ACCEPTANCE, 'creates_studio_decisions': False, 'label': LABEL,
            'evidence': [{'id': e['id'], 'path': evidence_path(e), 'raw_sha256': e['raw_sha256'], 'declared_sha256': e['declared_sha256'], 'hash_convention': e['hash_convention'],
                          'matched_convention': e['matched_convention'], 'historical': e['historical'], 'recorded_path': e['recorded_path']} for e in sorted(plan['evidence'].values(), key=lambda e: e['id'])],
            'same_content': {k: sorted(v) for k, v in sorted(content.items()) if len(v) > 1},
            'history': [dict(h, meaning=ic.NOT_A_DECISION) for h in plan['history']],
            'chains': plan['chains'], 'draft_histories': plan['draft_histories'], 'open_questions': open_questions(plan)}


make_record = _record_v1
BUILDERS = {RECORD_SCHEMA: _record_v1}  # every record schema this version can verify


# ---- reading the store (re-verified every time) -------------------------------------------------------------------
def _records(root):
    """Every history record and page-import record of the project, with the files it names verified again."""
    root = Path(root); out, problems_ = [], []
    for kind, base, name in (('HISTORY_IMPORT', root / STORE / 'imports', 'HISTORY_RECORD.json'), ('PAGE_IMPORT', root / 'sources' / 'imports', 'IMPORT_RECORD.json')):
        if not base.is_dir(): continue
        if any(safe_files.is_link(q) for q in (base, base.parent, base.parent.parent)):  # a store that is a link is never followed
            problems_.append({'problem': 'HISTORY_RECORD_UNREADABLE', 'record': base.relative_to(root).as_posix()}); continue
        own = f'{STORE}/evidence/' if kind == 'HISTORY_IMPORT' else None
        for d in sorted(base.iterdir()):
            p = d / name
            if not d.is_dir() or safe_files.is_link(d): continue
            rel = p.relative_to(root).as_posix()
            if not p.is_file() or safe_files.is_link(p): problems_.append({'problem': 'HISTORY_RECORD_MISSING', 'record': rel}); continue
            try: rec = json.loads(p.read_text(encoding='utf-8'))
            except (OSError, UnicodeDecodeError, ValueError): problems_.append({'problem': 'HISTORY_RECORD_UNREADABLE', 'record': rel}); continue
            if not isinstance(rec, dict) or not isinstance(rec.get('evidence', []), list): problems_.append({'problem': 'HISTORY_RECORD_UNREADABLE', 'record': rel}); continue
            mine = []  # this record's problems: a record with any problem is reported and not shown
            man = d / (MANIFEST if kind == 'HISTORY_IMPORT' else ic.MANIFEST)
            mb = man.read_bytes() if man.is_file() and not safe_files.is_link(man) else None
            if mb is None or ic.sha(mb) != rec.get('package_manifest_sha256'): mine.append({'problem': 'HISTORY_EVIDENCE_CHANGED', 'record': rel, 'file': man.relative_to(root).as_posix()})
            if kind == 'HISTORY_IMPORT' and mb is not None and not (rec.get('history_id') == d.name == 'HIS_' + ic.sha(mb)[:24]):
                mine.append({'problem': 'HISTORY_RECORD_CHANGED', 'record': rel, 'detail': 'its folder, its id and its stored package do not belong together'})
            prefix = own or f'sources/imports/{d.name}/evidence/'; data = {}
            for e in rec['evidence']:
                ep = e.get('path') if isinstance(e, dict) else None
                if not (isinstance(ep, str) and ep.startswith(prefix) and re.fullmatch(r'[0-9A-F]{64}\.[a-z0-9]{1,8}', ep[len(prefix):])):  # only the store's own evidence files are ever read
                    mine.append({'problem': 'HISTORY_RECORD_UNREADABLE', 'record': rel, 'file': str(ep)[:120]}); continue
                f = root / ep
                if not f.is_file() or safe_files.is_link(f) or safe_files.is_link(f.parent): mine.append({'problem': 'HISTORY_EVIDENCE_MISSING', 'record': rel, 'file': ep}); continue
                b = data.get(ep)
                if b is None:
                    try: b = data[ep] = f.read_bytes()  # each file read once, for its hash and for the rebuild
                    except OSError: mine.append({'problem': 'HISTORY_EVIDENCE_MISSING', 'record': rel, 'file': ep}); continue
                if ic.sha(b) != e.get('raw_sha256'): mine.append({'problem': 'HISTORY_EVIDENCE_CHANGED', 'record': rel, 'file': ep})
            if kind == 'HISTORY_IMPORT' and not mine:
                code, why = _rebuilt_differs(mb, rec, data)
                if why: mine.append({'problem': code, 'record': rel, 'detail': why})
            if mine: problems_ += mine; continue
            out.append((kind, rel, rec))
    return out, problems_


class _Stored(ic.Package):
    """A history package as the store keeps it: its manifest copy, and its evidence files found by their ids."""
    def __init__(self, manifest_bytes, files):
        self.root = None; self.manifest_name = MANIFEST; self.files = dict(files); self.total = 0; self.manifest_bytes = manifest_bytes
        self.manifest = json.loads(manifest_bytes.decode('utf-8'), object_pairs_hook=ic.unique)
    def read(self, rel, limit=ic.MAX_FILE):
        need(rel in self.files, 'HISTORY_EVIDENCE_MISSING: ' + str(rel)[:80]); return self.files[rel]


def _rebuilt_differs(mb, rec, data):
    """None when the record is exactly what its stored manifest and evidence make, built by the builder of its own schema;
    otherwise why not."""
    build = BUILDERS.get(rec.get('schema'))
    if build is None: return 'HISTORY_RECORD_NOT_VERIFIABLE', 'its schema is not one this version can verify (a newer Sandwich Studio may have made it)'
    try:
        m = json.loads(mb.decode('utf-8'), object_pairs_hook=ic.unique); by_id = {e['id']: e['path'] for e in rec['evidence']}
        again = build(_validate(None, _Stored(mb, {e['file']: data[by_id[e['id']]] for e in m.get('evidence') or []})))
    except Exception as ex:  # its files are unchanged, but this version's checks refuse its package: not a sign of change
        return 'HISTORY_RECORD_NOT_VERIFIABLE', 'its files are unchanged, but this version cannot build it again from them: ' + (said(ex) or type(ex).__name__)[:200]
    return (None, None) if again == rec else ('HISTORY_RECORD_CHANGED', 'it differs from what its stored package and evidence make')


def view(root, subject=None):
    """The read-only history of the project, by subject. `subject` is 'TYPE:ID' to show one subject only."""
    want = None
    if subject:
        t, _, i = str(subject).partition(':'); need(t in ic.SUBJECT_TYPES and ic.ID.match(i or '') is not None, 'HISTORY_SUBJECT_INVALID: give TYPE:ID, for example PAGE:PAGE_001'); want = (t, i)
    recs, probs = _records(root); subjects = {}
    def add(key, item):
        if want is None or key == want: subjects.setdefault(key, {'type': key[0], 'id': key[1], 'entries': [], 'chains': [], 'draft_histories': []})[item[0]].append(item[1])
    shown, oq = 0, []
    for kind, rel, rec in recs:
        try: items, qs = _items(kind, rel, rec)
        except (TypeError, KeyError, AttributeError, ValueError, IndexError):  # a record of the wrong shape is reported, never half shown
            probs.append({'problem': 'HISTORY_RECORD_UNREADABLE', 'record': rel}); continue
        for key, item in items: add(key, item)
        oq += qs; shown += 1
    return {'label': LABEL, 'records': shown, 'subjects': [subjects[k] for k in sorted(subjects)], 'open_questions': oq, 'problems': probs,
            'ok': not probs, 'note': 'Read only. History is evidence of earlier decisions; it is never a Studio approval, selection, FINAL record, appointment or decision.'}


def _items(kind, rel, rec):
    """What one record shows, by subject, and its open questions."""
    label = (rec.get('source') or {}).get('label'); src = {'record': rel, 'record_kind': kind, 'source': label if isinstance(label, str) else None}; items = []
    def key(s):
        k = (s['type'], s['id'])
        if not all(isinstance(x, str) for x in k): raise TypeError('subject')
        return k
    for h in rec.get('history') or []:
        e = {k: h.get(k) for k in ('id', 'kind', 'role', 'historical_label', 'authority_status', 'decision_ref', 'evidence_status', 'evidence', 'relations', 'note')}
        e.update(subjects=list(h.get('subjects') or []), shared=len(h.get('subjects') or []) > 1, label=LABEL, **src)
        items += [(key(s), ('entries', e)) for s in h.get('subjects') or []]
    for c in rec.get('chains') or []:
        items.append((key(c['subject']), ('chains', {'id': c['id'], 'events': len(c['events']), 'labels': [x['label'] for x in c['events']], 'head': c['head'], 'versions': len(c['versions']), 'label': LABEL, **src})))
    for d in rec.get('draft_histories') or []:
        items.append((key(d['subject']), ('draft_histories', {k: d[k] for k in ('id', 'steps', 'states', 'snapshots', 'states_without_snapshot', 'note')} | {'label': LABEL, **src})))
    qs = [dict(q, record=rel) for q in rec.get('open_questions') or [] if 'history' in q or 'evidence' in q or 'chain' in q or 'draft_history' in q or 'provenance' in q]
    return items, qs


def status(root):
    """A short summary for project status: how much history there is, and whether all of it is unchanged."""
    v = view(root)
    return {'records': v['records'], 'subjects': len(v['subjects']), 'open_questions': len(v['open_questions']), 'problems': v['problems'][:20], 'ok': v['ok']}


def run(a):
    if a.sub == 'import-check': return report(validate(a.package))
    if a.sub == 'import': return import_history(a.project, a.package)
    return view(a.project, a.subject)
