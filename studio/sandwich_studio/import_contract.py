"""Import contract for an existing lettering page (WP09): `page import-check` and `page import-existing`.

An import package is a folder that another tool prepared from an existing (non-Studio or research-format) comic page:

    <package>/IMPORT_PACKAGE.json      schema SANDWICH_IMPORT_PACKAGE/v1, described in docs/IMPORT-CONTRACT.md
    <package>/files/...                every file the manifest names, at a path relative to the package folder

What the contract guarantees:
- The package is only read, each file once. Nothing in it, or in the comic it came from, is ever changed.
- Every file is bound by SHA-256. A lettering state may only refer to the artwork and to files of the package, under the
  project-relative path they will have (`pages/<PAGE>/imported/<SHA><ext>`, content-addressed). An absolute path, a
  path outside the package, a link or an undeclared reference is refused: a live path into another folder never
  survives an import.
- Evidence files may be bound by the hash convention their source used (raw bytes, or canonical-LF text with a
  historical CRLF exception). They are verified under that convention and stored byte for byte.
- A research record schema is converted only by a documented converter, and the package keeps the original bytes next
  to the converted record; the import recomputes the conversion and refuses any difference.
- The page goes through the same validation as the editor (engine, dialogue authority, border layer, successor) in a
  separate copy, then the same face qualification as a new page. Only a whole result enters the project.
- History is EVIDENCE. Historical approvals, selections, FINAL records, appointments and versions are recorded as the
  package states them, with their status, roles, relations and evidence quality. The import never creates a Studio
  approval, selection, FINAL record, appointment or decision, never makes anything current, and never accepts a
  migration: the imported page is a TEST_ONLY draft in WORKING state until the HUMAN decides in the Studio.
- Missing, conflicting or unverified evidence stays visible as such (open questions in the import record).
- A historical reference kept inside the byte-for-byte dialogue binding (its source script, closure, predecessor) is
  provenance, not a binding: the package declares it, the record lists it as inactive, and nothing ever follows it.
  Only the parts of the binding that the Studio reads (`entries`, `story_source`) can never hold one.

The import record `sources/imports/<IMPORT_ID>/IMPORT_RECORD.json` (schema IMPORT_RECORD/v1) is deterministic: the same
package gives the same record. It adds no field to the page state and no field to the project file."""
import hashlib, io, json, os, re, shutil, stat, subprocess, sys, time
from pathlib import Path, PurePosixPath
from sandwich_lettering import draft_store, safe_files, dialogue_extensions as dx
from sandwich_lettering.english import said
from . import workspace as ws
from . import authoring, problems, project_init

PACKAGE_SCHEMA = 'SANDWICH_IMPORT_PACKAGE/v1'
RECORD_SCHEMA = 'IMPORT_RECORD/v1'
MANIFEST = 'IMPORT_PACKAGE.json'
STATE_SCHEMA = 'HUMAN_EXPRESSIVE_LETTERING_PLAN/v0.1-RESEARCH'
MAX_MANIFEST = 2 * 1024 * 1024
MAX_FILE = 32 * 1024 * 1024
MAX_FILES = 2000
MAX_TOTAL = 512 * 1024 * 1024
MAX_TEXT = 2000
ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$')
WHERE = re.compile(r'^dialogue_binding((\.[A-Za-z0-9_-]{1,80})|(\[[0-9]{1,6}\]))+$')  # a place in the dialogue binding: keys and list indexes
HOME_PARTS = ('users', 'home', 'documents and settings')
DEVICE_NAMES = {'con', 'prn', 'aux', 'nul'} | {f'{d}{n}' for d in ('com', 'lpt') for n in range(1, 10)}
EXT = re.compile(r'^\.[a-z0-9]{1,8}$')
CONVENTIONS = ('RAW_BYTES', 'CANONICAL_LF_UTF8_V1', 'LEGACY_RAW_CRLF_UTF8_V0')
KINDS = ('APPROVAL_EVENT', 'SELECTION_RECORD', 'FINAL_RECORD', 'WITHDRAWAL_RECORD', 'MASTER_APPROVAL', 'MASTER_APPOINTMENT',
         'DOCUMENT_VERSION', 'MAPPING_VERSION', 'STYLE_VERSION', 'AUTHORIZATION', 'OTHER',
         'REVIEW_VERSION', 'DRAFT_HISTORY', 'HUMAN_ORDER', 'PRESERVATION_RECEIPT')  # the last four added by the history store (WP01)
AUTHORITY = ('HISTORICAL', 'CURRENT_PER_HUMAN_DECISION', 'SUPERSEDED_PER_HUMAN_DECISION', 'UNRESOLVED')
EVIDENCE_STATUS = ('VERIFIED', 'UNVERIFIED', 'CONFLICTING', 'MISSING')
RELATIONS = ('PREDECESSOR_OF', 'SUCCESSOR_OF', 'PARALLEL_SUCCESSOR_OF', 'SAME_CONTENT_AS', 'SUPERSEDES', 'SUPERSEDED_BY')
SUBJECT_TYPES = ('PAGE', 'CHARACTER', 'DOCUMENT', 'MAPPING', 'STYLE', 'PROJECT', 'OTHER')
EXTENSION_CONVERTER = 'PAGE_LOCAL_DIALOGUE_EXTENSION/v1.0->DIALOGUE_EXTENSION/v1'
CONVERTERS = (EXTENSION_CONVERTER,)
NOT_A_DECISION = 'Historical evidence recorded as the package states it. It is not a Studio approval, selection, FINAL record, appointment or decision.'
ACCEPTANCE = 'NOT_ACCEPTED: an import never makes a project or page authoritative; the HUMAN decides in the Studio.'
PROVENANCE_RECORDS = ('dialogue_binding',)  # kept byte for byte and read by the Studio only for the parts below
ACTIVE_BINDING_PARTS = ('.entries', '.story_source')  # what the Studio reads from a dialogue binding: never provenance
NOT_FOLLOWED = 'A historical reference kept inside a byte-for-byte record. The Studio never follows it; it is not a file of this project.'


class ImportContractError(ValueError):
    pass


def need(ok, code):
    if not ok: raise ImportContractError(code)


def sha(b): return hashlib.sha256(b).hexdigest().upper()


def text(v, what, limit=MAX_TEXT, empty=False):
    need(isinstance(v, str) and (empty or v.strip()) and len(v) <= limit and all(c.isprintable() or c in '\n\t' for c in v), f'IMPORT_TEXT_INVALID: {what}')
    return v


def keys(o, required, optional=(), what='manifest'):
    need(isinstance(o, dict), f'IMPORT_MANIFEST_INVALID: {what} must be an object')
    extra = set(o) - set(required) - set(optional); missing = set(required) - set(o)
    need(not extra, f'IMPORT_MANIFEST_UNKNOWN_FIELD: {what}: ' + ', '.join(sorted(extra))[:200])
    need(not missing, f'IMPORT_MANIFEST_FIELD_MISSING: {what}: ' + ', '.join(sorted(missing)))
    return o


def is_hash(v): return ws.is_hash(v)


def relative_record_path(v, what):
    """A path kept only as information: relative, inside its source, never a drive, a device, a user or home folder,
    nor a shell or environment form of one (~, $HOME, %USERPROFILE%)."""
    import unicodedata
    text(v, what, 240); n = unicodedata.normalize('NFKC', v); rp = PurePosixPath(n)
    parts = [x.casefold().rstrip('. ') for x in (n[:-1] if n.endswith('/') else n).split('/')]  # a folder may end in one /
    shell = n.startswith('~') or re.search(r'\$\{?[A-Za-z_]|%[A-Za-z_][A-Za-z0-9_]*%', n)  # ~/x, $HOME, ${HOME}, %USERPROFILE%; a name may still hold ~, $ or %
    need(not rp.is_absolute() and '\\' not in n and ':' not in n and not shell and all(x not in ('', '.', '..') for x in parts)
         and parts[0] not in HOME_PARTS and not any(x.split('.')[0].strip() in DEVICE_NAMES for x in parts),
         f'IMPORT_RECORDED_PATH_NOT_RELATIVE: {what} (a recorded path is kept as information and must not name a folder outside its source)')
    return v


# ---- hash conventions (HIS-014) -----------------------------------------------------------------------------------
def canonical_lf(raw):
    """CANONICAL_LF_UTF8_V1 bytes of a text file: strict UTF-8; CRLF becomes LF. A lone CR or a file that mixes CRLF
    with bare LF has no deterministic canonical form and is refused."""
    try: raw.decode('utf-8', 'strict')
    except UnicodeDecodeError: raise ImportContractError('IMPORT_TEXT_NOT_UTF8')
    crlf = raw.count(b'\r\n'); need(raw.count(b'\r') == crlf, 'IMPORT_TEXT_LONE_CR')
    need(not (crlf and raw.count(b'\n') != crlf), 'IMPORT_TEXT_MIXED_NEWLINES')
    return raw.replace(b'\r\n', b'\n')


def matched_convention(raw, expected, convention, historical):
    """Which convention binds these bytes to `expected`, or a refusal. The bytes themselves are never changed."""
    need(convention in CONVENTIONS, 'IMPORT_HASH_CONVENTION_UNKNOWN')
    if convention == 'RAW_BYTES':
        need(sha(raw) == expected, 'IMPORT_FILE_HASH_MISMATCH'); return 'RAW_BYTES'
    lf = canonical_lf(raw)
    if sha(lf) == expected: return 'CANONICAL_LF_UTF8_V1'
    need(convention == 'LEGACY_RAW_CRLF_UTF8_V0', 'IMPORT_FILE_HASH_MISMATCH')
    need(historical is True, 'IMPORT_LEGACY_CONVENTION_NEEDS_HISTORICAL_RECORD')  # never for a current record
    need(sha(lf.replace(b'\n', b'\r\n')) == expected, 'IMPORT_FILE_HASH_MISMATCH'); return 'LEGACY_RAW_CRLF_UTF8_V0'


# ---- reading the package ------------------------------------------------------------------------------------------
class Package:
    """A package folder, read once into memory. Refuses links, paths outside it and oversized content."""
    def __init__(self, folder, manifest=MANIFEST):
        self.root = Path(folder); self.manifest_name = manifest
        need(self.root.is_dir() and not safe_files.is_link(self.root), 'IMPORT_PACKAGE_MISSING: give the package folder')
        self.root = self.root.resolve(); self.files = {}; self.total = 0
        self.manifest_bytes = self.read(manifest, MAX_MANIFEST)
        try: self.manifest = json.loads(self.manifest_bytes.decode('utf-8'), object_pairs_hook=unique)
        except (UnicodeDecodeError, ValueError, RecursionError): raise ImportContractError('IMPORT_MANIFEST_NOT_JSON: not JSON, or a key given twice')

    def read(self, rel, limit=MAX_FILE):
        if rel in self.files: return self.files[rel]
        need(isinstance(rel, str) and rel and len(rel) <= 240, 'IMPORT_PATH_INVALID')
        p = PurePosixPath(rel)
        need(not p.is_absolute() and '\\' not in rel and ':' not in rel and '..' not in p.parts and '.' not in p.parts and '' not in rel.split('/'), f'IMPORT_PATH_OUTSIDE_PACKAGE: {rel[:80]}')
        need(rel == self.manifest_name or p.parts[0] == 'files', f'IMPORT_PATH_OUTSIDE_FILES: {rel[:80]}')
        q = self.root
        for part in p.parts:
            q = q / part; need(not safe_files.is_link(q), f'IMPORT_LINK_REFUSED: {rel[:80]}')
        try: st = os.stat(q, follow_symlinks=False)
        except OSError: raise ImportContractError(f'IMPORT_FILE_MISSING: {rel[:80]}')
        need(stat.S_ISREG(st.st_mode), f'IMPORT_NOT_A_FILE: {rel[:80]}'); need(st.st_nlink == 1, f'IMPORT_LINK_REFUSED: {rel[:80]}')
        need(st.st_size <= limit, f'IMPORT_FILE_TOO_LARGE: {rel[:80]}')
        try:
            with open(q, 'rb') as f:
                now = os.fstat(f.fileno()); data = f.read(limit + 1)
        except OSError: raise ImportContractError(f'IMPORT_FILE_UNREADABLE: {rel[:80]}')
        need((now.st_dev, now.st_ino, now.st_nlink) == (st.st_dev, st.st_ino, 1) or not st.st_ino, f'IMPORT_FILE_CHANGED_WHILE_READ: {rel[:80]}')
        need(len(data) <= limit, f'IMPORT_FILE_TOO_LARGE: {rel[:80]}')
        need(Path(os.path.realpath(q)).is_relative_to(self.root), f'IMPORT_PATH_OUTSIDE_PACKAGE: {rel[:80]}')
        self.total += len(data); need(self.total <= MAX_TOTAL, 'IMPORT_PACKAGE_TOO_LARGE'); need(len(self.files) < MAX_FILES, 'IMPORT_PACKAGE_TOO_MANY_FILES')
        self.files[rel] = data; return data

    def bound(self, ref, what):
        """A {'file','sha256'} entry: its bytes, verified as raw bytes."""
        keys(ref, ('file', 'sha256'), what=what); need(is_hash(ref['sha256']), f'IMPORT_HASH_INVALID: {what}')
        data = self.read(ref['file']); need(sha(data) == ref['sha256'], f'IMPORT_FILE_HASH_MISMATCH: {what}'); return data


def unique(pairs):
    d = {}
    for k, v in pairs:
        if k in d: raise ValueError('duplicate key')  # two readers could take two different values
        d[k] = v
    return d


def json_of(data, what):
    try: v = json.loads(data.decode('utf-8'), object_pairs_hook=unique)
    except (UnicodeDecodeError, ValueError, RecursionError): raise ImportContractError(f'IMPORT_JSON_INVALID: {what} (not JSON, or a key given twice)')
    return v


BROKEN_JSON = object()


def maybe_json(data, name):
    """The JSON value of a page file whatever its name (an appointed record is read by its binding, not by its extension).
    A file is JSON when the engine's own reader (plain json.loads) can read it; then it must also pass the strict reader
    (no key given twice), or it is BROKEN_JSON. A file the engine cannot read as JSON is text (None), except a `.json`
    file, which is BROKEN_JSON. The engine cannot follow a binding inside a file it cannot read."""
    try: json.loads(data.decode('utf-8'))
    except (UnicodeDecodeError, ValueError, RecursionError): return BROKEN_JSON if name.casefold().endswith('.json') else None
    try: return json.loads(data.decode('utf-8'), object_pairs_hook=unique)
    except (ValueError, RecursionError): return BROKEN_JSON


def refs(o, out, where=''):
    """Every {'path','sha256'} binding inside a JSON value."""
    if isinstance(o, dict):
        if 'path' in o and 'sha256' in o: out.append((where, o))
        for k, v in o.items(): refs(v, out, f'{where}.{k}')
    elif isinstance(o, list):
        for i, v in enumerate(o): refs(v, out, f'{where}[{i}]')
    return out


def page_file_path(page, digest, ext): return f'pages/{page}/imported/{digest}{ext}'


def extension_of(name):
    ext = PurePosixPath(name).suffix.lower(); need(EXT.match(ext) is not None, f'IMPORT_FILE_EXTENSION_INVALID: {name[:80]}'); return ext


# ---- validation (pure: no project writes) -------------------------------------------------------------------------
def validate(folder, project=None):
    """Read and check a package. With `project` (a Workspace), also what the project must match. Returns the plan."""
    try: plan = _validate(folder)
    except (TypeError, AttributeError, KeyError, IndexError, RecursionError):  # a value of the wrong shape (or nested too deep) in the package
        raise ImportContractError('IMPORT_MANIFEST_INVALID: a value in the package has the wrong form (see docs/IMPORT-CONTRACT.md)') from None
    if project is not None:  # the project's side: its own errors are never blamed on the package
        pid, state = plan['page'], plan['state']
        need(pid not in project.config['pages'], 'IMPORT_PAGE_EXISTS: never overwritten; choose another page id')
        need(not (project.root / 'pages' / pid).exists(), 'IMPORT_PAGE_FOLDER_EXISTS: a folder for this page is already there; nothing was changed')
        need(state['style'] == project.config['lettering']['style'] and state['font'] == project.config['lettering']['font'], 'IMPORT_TYPOGRAPHY_NOT_THE_PROJECT_TYPOGRAPHY: the state must use the project\'s lettering style and font bindings')
    return plan


def _validate(folder):
    pkg = Package(folder); m = pkg.manifest
    keys(m, ('schema', 'page', 'artwork', 'state', 'dialogue_binding', 'source'), ('page_files', 'conversions', 'reference', 'evidence', 'history', 'provenance_references'))
    need(m['schema'] == PACKAGE_SCHEMA, 'IMPORT_PACKAGE_SCHEMA_UNSUPPORTED')
    pg = keys(m['page'], ('id', 'title'), ('lettering_options',), 'page'); pid = pg['id']
    need(isinstance(pid, str) and ws.PAGE_ID.match(pid) is not None, 'IMPORT_PAGE_ID_INVALID'); text(pg['title'], 'page.title', 120)
    opts = pg.get('lettering_options') or {}
    from sandwich_lettering.engine import LETTERING_OPTIONS
    need(isinstance(opts, dict) and set(opts) <= LETTERING_OPTIONS and all(type(v) is bool for v in opts.values()), 'IMPORT_LETTERING_OPTIONS_INVALID')
    src = keys(m['source'], ('label', 'tool'), what='source'); text(src['label'], 'source.label', 120); text(src['tool'], 'source.tool', 120)
    need(not any(x in src['label'] + src['tool'] for x in ('/', '\\', ':')), 'IMPORT_SOURCE_LABEL_IS_A_PATH: name the source, not where it is')

    art_bytes = pkg.bound(m['artwork'], 'artwork')
    data, fmt, size = authoring.read_image_bytes(art_bytes); authoring.upright(data)
    art = {'path': f'assets/art/{sha(data)}{authoring.ART_TYPES[fmt]}', 'sha256': sha(data)}
    state_bytes = pkg.bound(m['state'], 'state'); state = json_of(state_bytes, 'state')
    binding_bytes = pkg.bound(m['dialogue_binding'], 'dialogue_binding'); binding = json_of(binding_bytes, 'dialogue_binding')
    need(isinstance(state, dict) and state.get('schema') == STATE_SCHEMA, 'IMPORT_STATE_SCHEMA_UNSUPPORTED')
    need(state.get('page') == pid, 'IMPORT_STATE_PAGE_MISMATCH'); need(state.get('status') == 'TEST_ONLY', 'IMPORT_STATE_NOT_TEST_ONLY: an imported page always starts as a TEST_ONLY draft')
    from sandwich_lettering import engine
    unknown = engine.unsupported_features(state); need(not unknown, 'IMPORT_STATE_FEATURE_UNSUPPORTED: ' + ', '.join(unknown)[:200])
    for k in ('registration', 'registration_hash', 'style', 'font', 'balloons', 'regions'): need(k in state, f'IMPORT_STATE_INCOMPLETE: {k}')
    need(isinstance(state['registration'], dict) and isinstance(state['balloons'], list) and isinstance(state['regions'], list) and all(isinstance(b, dict) for b in state['balloons']), 'IMPORT_STATE_SHAPE_INVALID')
    need(state['registration'].get('source') == art, 'IMPORT_STATE_ARTWORK_NOT_THE_PACKAGE_ARTWORK: the state must name ' + art['path'])
    need(state['registration'].get('source_dimensions') == list(size), 'IMPORT_STATE_ARTWORK_DIMENSIONS_DIFFER')
    need(ws.digest(state['registration']) == state['registration_hash'], 'IMPORT_STATE_REGISTRATION_HASH_STALE')
    # a binding kept byte for byte from an older editor may not name its page; one that does must name this page
    need(isinstance(binding, dict) and binding.get('page', pid) == pid and isinstance(binding.get('entries'), list), 'IMPORT_DIALOGUE_BINDING_INVALID')

    page_files = {}  # project path -> {file, sha256, bytes}
    for i, f in enumerate(m.get('page_files') or []):
        keys(f, ('file', 'sha256'), what=f'page_files[{i}]'); b = pkg.bound(f, f'page_files[{i}]')
        rel = page_file_path(pid, f['sha256'], extension_of(f['file']))
        need(rel not in page_files, f'IMPORT_PAGE_FILE_DUPLICATE: {f["file"][:80]}'); page_files[rel] = {'file': f['file'], 'sha256': f['sha256'], 'bytes': b}

    provenance = {}  # where -> declaration: historical references kept inside a byte-for-byte record (never followed)
    for i, d in enumerate(m.get('provenance_references') or []):
        keys(d, ('where', 'path', 'sha256'), ('evidence', 'note'), f'provenance_references[{i}]')
        need(isinstance(d['where'], str) and len(d['where']) <= 300 and d['where'] not in provenance, f'IMPORT_PROVENANCE_REFERENCE_INVALID_OR_DUPLICATE: provenance_references[{i}]')
        record, _, part = d['where'].partition('.')
        need(record in PROVENANCE_RECORDS and part, f'IMPORT_PROVENANCE_REFERENCE_NOT_ALLOWED_HERE: provenance_references[{i}] (only the dialogue binding keeps historical references in this version)')
        need(WHERE.match(d['where']) is not None, f'IMPORT_PROVENANCE_REFERENCE_PLACE_INVALID: provenance_references[{i}] (give keys and list indexes, for example dialogue_binding.history[2].closure)')
        need(not any(('.' + part + '.').startswith(a + '.') or ('.' + part).startswith(a + '[') for a in ACTIVE_BINDING_PARTS),
             f'IMPORT_PROVENANCE_REFERENCE_IN_AN_ACTIVE_PART: provenance_references[{i}] (the Studio reads entries and story_source; a reference there is a binding)')
        relative_record_path(d['path'], f'provenance_references[{i}].path'); need(is_hash(d['sha256']), f'IMPORT_HASH_INVALID: provenance_references[{i}]')
        if 'evidence' in d: need(isinstance(d['evidence'], str) and ID.match(d['evidence']) is not None, f'IMPORT_EVIDENCE_ID_INVALID_OR_DUPLICATE: provenance_references[{i}].evidence')
        if 'note' in d: text(d['note'], f'provenance_references[{i}].note', MAX_TEXT)
        provenance[d['where']] = dict(d, used=False)

    def resolve(ref, where, kept=False):
        need(isinstance(ref.get('path'), str) and is_hash(ref.get('sha256')), f'IMPORT_BINDING_INVALID: {where[:120]}')
        p = ref['path']; d = provenance.get(where) if kept else None
        if p == art['path'] or p in page_files:  # a binding is its path and hash; other fields (dimensions, ...) are information
            if p == art['path']: need(d is None and ref['sha256'] == art['sha256'], f'IMPORT_BINDING_NOT_IN_PACKAGE: {where[:120]} names the artwork path with another hash' if d is None else f'IMPORT_PROVENANCE_REFERENCE_IS_A_PACKAGE_FILE: {where[:120]} names the package artwork path, so it is a binding, not provenance (leave out the declaration)')
            need(d is None, f'IMPORT_PROVENANCE_REFERENCE_IS_A_PACKAGE_FILE: {where[:120]} names a file of the package, so it is a binding, not provenance (leave out the declaration)')
            if p in page_files: need(page_files[p]['sha256'] == ref['sha256'], f'IMPORT_BINDING_HASH_MISMATCH: {where[:120]}')
            return
        need(d is not None, f'IMPORT_BINDING_NOT_IN_PACKAGE: {where[:120]} names a file the package does not contain under {page_file_path(pid, "<SHA256>", "<ext>")}'
                            + (' (a historical reference the Studio does not follow is declared under provenance_references)' if kept else ''))
        need((d['path'], d['sha256']) == (p, ref['sha256']), f'IMPORT_PROVENANCE_REFERENCE_DIFFERS: {where[:120]} does not hold the declared path and hash')
        d['used'] = True
    for where, r in refs({k: v for k, v in state.items() if k not in ('style', 'font')}, []): resolve(r, 'state' + where)
    for rel, f in page_files.items():  # records inside the package may only point to package files too, whatever their name
        inner = maybe_json(f['bytes'], f['file'])
        need(inner is not BROKEN_JSON, f'IMPORT_JSON_INVALID: {f["file"][:80]} looks like JSON but is not (or gives a key twice)')
        for where, r in refs(inner, []) if inner is not None else []: resolve(r, f['file'] + where)
    kept_refs = refs(binding, [])
    need(len({w_ for w_, _ in kept_refs}) == len(kept_refs), 'IMPORT_BINDING_PLACE_AMBIGUOUS: two references in the dialogue binding have the same place (a key holds a dot or brackets)')
    for where, r in kept_refs: resolve(r, 'dialogue_binding' + where, kept=not any(where == a or where.startswith((a + '.', a + '[')) for a in ACTIVE_BINDING_PARTS))
    for w_, d in sorted(provenance.items()): need(d['used'], f'IMPORT_PROVENANCE_REFERENCE_NOT_FOUND: {w_[:120]} holds no such reference')

    conversions = []
    for i, c in enumerate(m.get('conversions') or []):
        keys(c, ('converter', 'original', 'converted'), what=f'conversions[{i}]'); need(c['converter'] in CONVERTERS, 'IMPORT_CONVERTER_UNKNOWN')
        o = next((r for r, f in page_files.items() if f['file'] == c['original']), None); n = next((r for r, f in page_files.items() if f['file'] == c['converted']), None)
        need(o is not None and n is not None, f'IMPORT_CONVERSION_FILES_NOT_PAGE_FILES: conversions[{i}]')
        try: again = dx.convert_research_extension(json_of(page_files[o]['bytes'], c['original']), sha(binding_bytes))
        except ValueError as ex: raise ImportContractError('IMPORT_CONVERSION_REFUSED: ' + said(ex))
        need(again == json_of(page_files[n]['bytes'], c['converted']), f'IMPORT_CONVERSION_DIFFERS: conversions[{i}] is not what {c["converter"]} makes of its original')
        conversions.append({'converter': c['converter'], 'original': {'path': o, 'sha256': page_files[o]['sha256']}, 'converted': {'path': n, 'sha256': page_files[n]['sha256']}, 'verified': True})

    reference = None
    if m.get('reference') is not None:
        reference = keys(m['reference'], ('svg_sha256',), ('scene_sha256',), 'reference')
        need(all(is_hash(v) for v in reference.values()), 'IMPORT_REFERENCE_HASH_INVALID')

    evidence = read_evidence(pkg, m.get('evidence') or [])
    history = check_history(m.get('history') or [], evidence)
    for w_, d in provenance.items():
        if 'evidence' in d:
            e = evidence.get(d['evidence']); need(e is not None, f'IMPORT_PROVENANCE_EVIDENCE_UNKNOWN: {w_[:120]}')
            need(d['sha256'] in (e['declared_sha256'], e['raw_sha256']), f'IMPORT_PROVENANCE_EVIDENCE_DIFFERS: {w_[:120]} names evidence with another hash')
    provenance = [{k: v for k, v in d.items() if k != 'used'} for _, d in sorted(provenance.items())]

    import_id = 'IMP_' + sha(pkg.manifest_bytes)[:24]
    return {'package': pkg, 'manifest': m, 'import_id': import_id, 'page': pid, 'title': pg['title'], 'options': opts, 'source': src, 'art': art, 'art_bytes': data, 'art_format': fmt,
            'art_size': list(size), 'state': state, 'state_bytes': state_bytes, 'binding_bytes': binding_bytes, 'page_files': page_files, 'conversions': conversions,
            'reference': reference, 'evidence': evidence, 'history': history, 'provenance': provenance}


def read_evidence(pkg, entries):
    """Evidence entries of a package: each file read once and verified under its declared hash convention."""
    need(isinstance(entries, list), 'IMPORT_MANIFEST_INVALID: evidence must be a list')
    evidence = {}
    for i, e in enumerate(entries):
        keys(e, ('id', 'file', 'sha256', 'hash_convention'), ('historical', 'recorded_path'), f'evidence[{i}]')
        need(isinstance(e['id'], str) and ID.match(e['id']) is not None and e['id'] not in evidence, f'IMPORT_EVIDENCE_ID_INVALID_OR_DUPLICATE: evidence[{i}]')
        need(is_hash(e['sha256']), f'IMPORT_HASH_INVALID: evidence[{i}]'); need(e.get('historical', False) is True or e.get('historical', False) is False, 'IMPORT_MANIFEST_INVALID: historical is true or false')
        if 'recorded_path' in e: relative_record_path(e['recorded_path'], f'evidence[{i}].recorded_path')
        b = pkg.read(e['file']); how = matched_convention(b, e['sha256'], e['hash_convention'], e.get('historical', False))
        evidence[e['id']] = {'id': e['id'], 'declared_sha256': e['sha256'], 'hash_convention': e['hash_convention'], 'matched_convention': how, 'historical': e.get('historical', False),
                             'recorded_path': e.get('recorded_path'), 'raw_sha256': sha(b), 'ext': extension_of(e['file']), 'bytes': b}
    return evidence


def check_history(entries, evidence):
    """Validate history entries (evidence of earlier decisions, never Studio decisions). Returns them with open questions."""
    out, ids = [], set()
    for i, h in enumerate(entries):
        keys(h, ('id', 'kind', 'subjects', 'historical_label', 'authority_status', 'evidence_status'), ('role', 'decision_ref', 'evidence', 'relations', 'note'), f'history[{i}]')
        need(isinstance(h['id'], str) and ID.match(h['id']) is not None and h['id'] not in ids, f'IMPORT_HISTORY_ID_INVALID_OR_DUPLICATE: history[{i}]'); ids.add(h['id'])
        need(h['kind'] in KINDS, f'IMPORT_HISTORY_KIND_UNKNOWN: history[{i}]'); need(h['authority_status'] in AUTHORITY, f'IMPORT_HISTORY_AUTHORITY_UNKNOWN: history[{i}]')
        need(h['evidence_status'] in EVIDENCE_STATUS, f'IMPORT_HISTORY_EVIDENCE_STATUS_UNKNOWN: history[{i}]'); text(h['historical_label'], f'history[{i}].historical_label', 300)
        need(isinstance(h['subjects'], list) and 0 < len(h['subjects']) <= 50, f'IMPORT_HISTORY_SUBJECTS_INVALID: history[{i}]')
        for s in h['subjects']:
            keys(s, ('type', 'id'), what=f'history[{i}].subjects'); need(s['type'] in SUBJECT_TYPES and isinstance(s['id'], str) and ID.match(s['id']) is not None, f'IMPORT_HISTORY_SUBJECTS_INVALID: history[{i}]')
        need(len({(s['type'], s['id']) for s in h['subjects']}) == len(h['subjects']), f'IMPORT_HISTORY_SUBJECTS_INVALID: history[{i}] names a subject twice')
        if 'role' in h: need(isinstance(h['role'], str) and ID.match(h['role']) is not None, f'IMPORT_HISTORY_ROLE_INVALID: history[{i}]')
        if h['authority_status'] in ('CURRENT_PER_HUMAN_DECISION', 'SUPERSEDED_PER_HUMAN_DECISION'):
            need('decision_ref' in h, f'IMPORT_HISTORY_DECISION_REFERENCE_MISSING: history[{i}] is {h["authority_status"]} and must name the HUMAN decision it rests on')
        if 'decision_ref' in h: text(h['decision_ref'], f'history[{i}].decision_ref', 300)
        if 'note' in h: text(h['note'], f'history[{i}].note', MAX_TEXT)
        ev = h.get('evidence', []); need(isinstance(ev, list) and all(isinstance(e, str) for e in ev) and len(ev) == len(set(ev)) and all(e in evidence for e in ev), f'IMPORT_HISTORY_EVIDENCE_UNKNOWN: history[{i}]')
        if h['authority_status'] == 'CURRENT_PER_HUMAN_DECISION' and ev:  # the historical CRLF exception never carries a current record alone
            need(any(evidence[e]['matched_convention'] != 'LEGACY_RAW_CRLF_UTF8_V0' for e in ev), f'IMPORT_CURRENT_RECORD_ONLY_LEGACY_CRLF: history[{i}] is current but rests only on evidence bound by the historical CRLF convention')
        if h['evidence_status'] == 'VERIFIED': need(ev, f'IMPORT_HISTORY_VERIFIED_WITHOUT_EVIDENCE: history[{i}]')
        if h['evidence_status'] == 'MISSING': need(not ev, f'IMPORT_HISTORY_MISSING_WITH_EVIDENCE: history[{i}] says its evidence is missing but names some')
        rel = h.get('relations', []); need(isinstance(rel, list), f'IMPORT_HISTORY_RELATIONS_INVALID: history[{i}]')
        for r in rel: keys(r, ('type', 'target'), what=f'history[{i}].relations'); need(r['type'] in RELATIONS and isinstance(r['target'], str), f'IMPORT_HISTORY_RELATION_UNKNOWN: history[{i}]')
        out.append(h)
    by = {h['id']: h for h in out}
    for h in out:
        for r in h.get('relations', []):
            need(r['target'] in by and r['target'] != h['id'], f'IMPORT_HISTORY_RELATION_TARGET_UNKNOWN: {h["id"]}')
    edges = {h['id']: set() for h in out}  # every ordering relation as one edge from the older entry to the newer one
    for h in out:
        for r in h.get('relations', []):
            if r['type'] in ('PREDECESSOR_OF', 'SUPERSEDED_BY'): edges[h['id']].add(r['target'])   # h is older
            elif r['type'] in ('SUCCESSOR_OF', 'SUPERSEDES'): edges[r['target']].add(h['id'])      # h is newer
    state = {}
    def visit(n):  # a version history may branch and run in parallel, but it never runs in a circle
        state[n] = 1
        for t in sorted(edges[n]):
            need(state.get(t) != 1, f'IMPORT_HISTORY_CYCLE: {n} -> {t}')
            if t not in state: visit(t)
        state[n] = 2
    for n in edges:
        if n not in state: visit(n)
    superseded = {r['target'] for h in out for r in h.get('relations', []) if r['type'] == 'SUPERSEDES'} | {h['id'] for h in out for r in h.get('relations', []) if r['type'] == 'SUPERSEDED_BY'}
    for h in out:
        need(not (h['authority_status'] == 'CURRENT_PER_HUMAN_DECISION' and h['id'] in superseded and h['evidence_status'] != 'CONFLICTING'),
             f'IMPORT_HISTORY_CURRENT_IS_SUPERSEDED: {h["id"]} claims to be current but another entry supersedes it; mark it CONFLICTING or record the HUMAN decision that resolves it')
    current = {}
    for h in out:
        if h['authority_status'] == 'CURRENT_PER_HUMAN_DECISION':
            for s in h['subjects']: current.setdefault((s['type'], s['id'], h['kind'], h.get('role')), []).append(h['id'])
    for (t, sid, kind, role), hs in sorted(current.items(), key=lambda kv: str(kv[0])):
        need(len(hs) == 1 or all(by[x]['evidence_status'] == 'CONFLICTING' for x in hs),
             f'IMPORT_HISTORY_CONFLICTING_CURRENT: {", ".join(hs)} all claim to be current for {t} {sid} {kind}{" role " + role if role else ""}; mark them CONFLICTING (they then stay open questions) or record the HUMAN decision that resolves them')
    return out


# ---- the import ---------------------------------------------------------------------------------------------------
def report(plan):
    """What a valid package would bring in (no bytes, no paths outside the package)."""
    return {'valid': True, 'import_id': plan['import_id'], 'page': plan['page'], 'artwork': plan['art'], 'balloons': len(plan['state']['balloons']),
            'page_files': sorted(plan['page_files']), 'conversions': plan['conversions'], 'evidence': len(plan['evidence']), 'history': len(plan['history']), 'provenance_references': len(plan['provenance']),
            'open_questions': open_questions(plan, None), 'creates_studio_decisions': False, 'editor_validation': 'NOT_RUN_BY_THIS_CHECK: the import runs it and refuses a page that fails',
            'note': 'Valid is not accepted. Import creates a TEST_ONLY draft; historical records are kept as evidence only.'}


def open_questions(plan, check):
    q = []
    for h in plan['history']:
        if h['authority_status'] == 'UNRESOLVED': q.append({'history': h['id'], 'question': 'AUTHORITY_UNRESOLVED'})
        if h['evidence_status'] in ('UNVERIFIED', 'CONFLICTING', 'MISSING'): q.append({'history': h['id'], 'question': 'EVIDENCE_' + h['evidence_status']})
    for e in plan['evidence'].values():
        if e['matched_convention'] == 'LEGACY_RAW_CRLF_UTF8_V0': q.append({'evidence': e['id'], 'question': 'BOUND_ONLY_BY_THE_HISTORICAL_CRLF_CONVENTION'})
    for d in plan['provenance']:
        if 'evidence' not in d: q.append({'provenance': d['where'], 'question': 'PROVENANCE_TARGET_NOT_IN_PACKAGE: a historical reference whose file the package does not hold as evidence'})
    if check and check.get('reference', {}).get('scene') == 'DIFFERENT':
        q.append({'page': plan['page'], 'question': 'REFERENCE_SCENE_DIAGNOSTICS_DIFFER: the drawing matches but the scene diagnostics differ from the reference; explain before accepting'})
    if plan['reference'] is None: q.append({'page': plan['page'], 'question': 'NO_REFERENCE_RENDER: the package gave no reference to compare the render with'})
    return q


def import_page(root, folder, python=None, node=None):
    w = authoring.open_project(root); plan = validate(folder, w); pid = plan['page']
    page = w.root / 'pages' / pid; base = w.root / 'sources' / 'imports'; rec_dir = base / plan['import_id']; base_new = not base.exists()
    qual = w.root / f'sources/lettering/FONT_TEST_QUALIFICATION_{pid}.json'; need(not qual.exists(), 'IMPORT_FONT_QUALIFICATION_EXISTS: sources/lettering/' + qual.name + ' is left from an earlier attempt for this page id; move it out of the project or choose another page id')
    need(not rec_dir.exists(), 'IMPORT_ALREADY_IMPORTED: this exact package was imported before (its record is kept)')
    authoring.store_image(w, plan['art_bytes'], plan['art_format'], 'art', 'import-package-artwork' + authoring.ART_TYPES[plan['art_format']])
    try:
        with safe_files.folder(page.parent): page.mkdir()
    except OSError as ex: raise ImportContractError('IMPORT_NOT_DONE: the page folder could not be made. Nothing was changed. ' + problems.explain(ex)) from None
    try:
        with safe_files.folder(base): pass
        rec_dir.mkdir()
        return _write(w, page, rec_dir, plan, python, node)
    except BaseException as ex:
        try: there = pid in json.loads((w.root / 'sandwich-project.json').read_bytes().decode('utf-8'))['pages']
        except (OSError, ValueError, KeyError, TypeError): raise ImportContractError('IMPORT_STATE_UNKNOWN: the import was interrupted and the project file cannot be read now. Your earlier work is safe. Run status before you try again.') from None
        if there: raise  # committed: a page is never taken away
        shutil.rmtree(page, ignore_errors=True); shutil.rmtree(rec_dir, ignore_errors=True)
        try:
            qual.unlink(missing_ok=True)  # made by this attempt (it did not exist before)
            if base_new: base.rmdir()  # only if empty
        except OSError: pass
        if isinstance(ex, (OSError, ValueError, subprocess.TimeoutExpired)):
            raise ImportContractError(('IMPORT_NOT_DONE: the page was not added. Your work is safe and unchanged. ' + problems.explain(ex))[:700]) from None
        raise


def _write(w, page, rec_dir, plan, python, node=None):
    pid = plan['page']; font = w.config['lettering']['font']
    for rel, f in sorted(plan['page_files'].items()): safe_files.put(w.root / rel, f['bytes'])
    safe_files.put(page / 'DIALOGUE_BINDING.json', plan['binding_bytes'])  # byte for byte: an extension binds its base script by hash
    safe_files.put(page / 'INITIAL_STATE.json', plan['state_bytes'])
    from sandwich_lettering import dialogue_extensions
    corpus = ''.join(dialogue_extensions.corpus(w.root, page))
    from fontTools.ttLib import TTFont
    cmap = TTFont(w.path(font['path'])).getBestCmap(); missing = sorted({c for c in corpus if ord(c) not in cmap and c != '\n'})
    need(not missing, 'FONT_MISSING_GLYPHS: ' + ''.join(missing)[:40])
    q_rel = f'sources/lettering/FONT_TEST_QUALIFICATION_{pid}.json'
    need(not (w.root / q_rel).exists(), 'IMPORT_FONT_QUALIFICATION_EXISTS: ' + q_rel)
    project_init.write(w.root / q_rel, [{'font_sha256': font['sha256'], 'status': 'QUALIFIED_FOR_TEST_USE', 'scope': 'GLYPH_COVERAGE_OF_PAGE_DIALOGUE_ONLY', 'corpus_sha256': sha(corpus.encode())}])
    fonts_rel = Path(font['path']).parent.as_posix()
    project_init.write(page / 'FONT_SOURCE_BINDING.json', {'scope': 'PROJECT_FONTS', 'qualified_regular_evidence': q_rel, 'manifests': [{'path': fonts_rel + '/PROVENANCE.json', 'sha256': ws.sha(w.root / fonts_rel / 'PROVENANCE.json')}]})
    order = max([p['order'] for p in w.config['pages'].values()] + [0]) + 1
    entry = {'workspace': 'pages/' + pid, 'title': plan['title'], 'order': order, 'masters': []}
    if plan['options']: entry['lettering_options'] = plan['options']
    cfg = dict(w.config, pages=dict(w.config['pages'], **{pid: entry}))
    receipt = authoring.qualify(w, pid, cfg, python)  # the face check first: the editor needs it to draw bold and italic
    chk = check_render(w, pid, cfg, receipt, python, node)
    ref = plan['reference']; chk['reference'] = {'svg': 'NOT_DECLARED', 'scene': 'NOT_DECLARED'}
    if ref:
        need(chk['svg_sha256'] == ref['svg_sha256'], 'IMPORT_RENDER_DIFFERS_FROM_REFERENCE: the imported page does not draw its lettering exactly as the reference')
        chk['reference']['svg'] = 'MATCH'
        if 'scene_sha256' in ref: chk['reference']['scene'] = 'MATCH' if chk['scene_sha256'] == ref['scene_sha256'] else 'DIFFERENT'
    ev_rel = {}
    for e in sorted(plan['evidence'].values(), key=lambda e: e['id']):
        rel = f'sources/imports/{plan["import_id"]}/evidence/{e["raw_sha256"]}{e["ext"]}'; p = w.root / rel
        if not p.exists(): safe_files.put(p, e['bytes'])  # the same content under several ids is stored once
        ev_rel[e['id']] = rel
    safe_files.put(rec_dir / MANIFEST, plan['package'].manifest_bytes)
    record = make_record(plan, chk, ev_rel)
    project_init.write(rec_dir / 'IMPORT_RECORD.json', record)
    w.config['pages'][pid] = entry
    draft_store.durable(page / authoring.RECEIPT, receipt)
    authoring._save(w)  # the page counts from here on, with everything it needs
    return {'page': pid, 'import_id': plan['import_id'], 'record': f'sources/imports/{plan["import_id"]}/IMPORT_RECORD.json', 'balloons': len(plan['state']['balloons']),
            'render': {k: chk[k] for k in ('svg_sha256', 'hard_findings', 'warnings', 'reference')}, 'open_questions': record['open_questions'],
            'review_state': 'WORKING', 'note': 'A TEST_ONLY draft. Nothing was approved, selected, finalized or appointed; historical records are evidence only.'}


def make_record(plan, chk, ev_rel):
    content = {}
    for e in plan['evidence'].values(): content.setdefault(e['raw_sha256'], []).append(e['id'])
    return {'schema': RECORD_SCHEMA, 'import_id': plan['import_id'], 'package_manifest_sha256': sha(plan['package'].manifest_bytes), 'page': plan['page'],
            'source': plan['source'], 'lettering_options': plan['options'], 'acceptance': ACCEPTANCE, 'creates_studio_decisions': False, 'review_state_after_import': 'WORKING',
            'files': {'artwork': plan['art'], 'state': {'path': f'pages/{plan["page"]}/INITIAL_STATE.json', 'sha256': sha(plan['state_bytes'])},
                      'dialogue_binding': {'path': f'pages/{plan["page"]}/DIALOGUE_BINDING.json', 'sha256': sha(plan['binding_bytes'])},
                      'page_files': [{'path': r, 'sha256': f['sha256'], 'package_file': f['file']} for r, f in sorted(plan['page_files'].items())]},
            'conversions': plan['conversions'],
            'validation': {'same_as_the_editor': True, 'state_hash': chk['state_hash'], 'svg_sha256': chk['svg_sha256'], 'scene_sha256': chk['scene_sha256'],
                           'hard_findings': chk['hard_findings'], 'warnings': chk['warnings'], 'reference': chk['reference']},
            'evidence': [{'id': e['id'], 'path': ev_rel[e['id']], 'raw_sha256': e['raw_sha256'], 'declared_sha256': e['declared_sha256'], 'hash_convention': e['hash_convention'],
                          'matched_convention': e['matched_convention'], 'historical': e['historical'], 'recorded_path': e['recorded_path']} for e in sorted(plan['evidence'].values(), key=lambda e: e['id'])],
            'same_content': {k: sorted(v) for k, v in sorted(content.items()) if len(v) > 1},
            'history': [dict(h, meaning=NOT_A_DECISION) for h in plan['history']],
            'provenance_references': [dict({k: v for k, v in d.items() if k != 'evidence'}, active=False, target=({'evidence': d['evidence'], 'path': ev_rel[d['evidence']]} if 'evidence' in d else 'NOT_IN_PROJECT'), meaning=NOT_FOLLOWED)
                                      for d in plan['provenance']],
            'open_questions': open_questions(plan, chk)}


def check_render(w, pid, config, receipt, python=None, node=None):
    """The editor's own validation and scene of the new page, in a separate copy of what it needs (as the face check)."""
    cache = w.path('cache', 'cache'); cache.mkdir(exist_ok=True)
    with safe_files.work_folder(cache, 'import-check-') as t:
        t = Path(t); (t / authoring.CHECK).write_text(t.name, encoding='utf-8')
        for rel in ('sources/lettering', Path(config['lettering']['font']['path']).parent.as_posix(), Path(config['lettering']['style']['path']).parent.as_posix()):
            if (w.root / rel).is_dir(): authoring.copy_folder(w.path(rel), t / rel)
        authoring.copy_folder(w.root / 'pages' / pid, t / 'pages' / pid, lambda n: n in ('draft', 'exports', authoring.RECEIPT)); (t / 'pages' / pid / authoring.RECEIPT).write_bytes(receipt)
        art = json.loads((w.root / 'pages' / pid / 'INITIAL_STATE.json').read_bytes())['registration']['source']['path']; (t / art).parent.mkdir(parents=True, exist_ok=True); authoring.copy_file(w.path(art), t / art)
        for d in ws.DIRS: (t / d).mkdir(exist_ok=True)
        project_init.write(t / 'sandwich-project.json', dict(config, pages={pid: config['pages'][pid]}))
        r = subprocess.run([python or sys.executable, '-m', 'sandwich_lettering.import_check', '--project', str(t), '--page', pid] + (['--node', str(node)] if node else []), cwd=str(ws.PRODUCT_ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
        need(r.returncode == 0, 'IMPORT_PAGE_INVALID: ' + ((r.stderr or '').strip().splitlines() or ['?'])[-1][:300])
        out = json.loads(r.stdout); need(out.get('page') == pid, 'IMPORT_PAGE_INVALID: no result'); return out


def run(a):
    if a.sub == 'import-check':
        w = ws.Workspace(a.project) if a.project else None
        return report(validate(a.package, w))
    return import_page(a.project, a.package)
