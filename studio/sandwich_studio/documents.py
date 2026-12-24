"""Versioned documents (WP02): scene scripts, story bible, outline, scene map, page map, project documents, notes and
CANON documents, each a sequence of immutable versions with at most one appointed CURRENT version.

    sources/documents/<DOC_ID>/DOCUMENT.json                  type, title, language (written once)
    sources/documents/<DOC_ID>/versions/<VERSION_ID>/CONTENT<ext>  the text, byte for byte (written once)
    sources/documents/<DOC_ID>/versions/<VERSION_ID>/VERSION.json   label, author, when, where it came from
    sources/documents/<DOC_ID>/CURRENT.json                    the appointed version, and by what
    sources/documents/<DOC_ID>/events/NNNNNN.json              every change, hash-chained

The same rules as the story source (STORY-HANDOFF.md):
- A version is never changed. Editing makes a new version from a base version; nothing is edited in place. A version's
  id is the digest of all its metadata, and its text is bound by hash: any change to either is reported.
- Adding a version is not an appointment. Only the HUMAN appoints a version, in the Studio (decision DOCUMENT_APPOINT).
  CURRENT is verified on every read: against the event chain, and for a HUMAN appointment against its confirmed decision.
- An imported CURRENT label (from a legacy manifest) is recorded as what it is: an imported label, only on a document
  that the same import created, with the decision it rests on as text. It is never a Studio decision; the HUMAN can
  confirm it (an appointment of the same version), and it never replaces an appointment.
- Text is kept in its own language and byte for byte. The Studio never rewrites, completes or generates it.

Page maps are read from their table (BOOK PAGE, SCENE ID, PANELS, ...). A page can be linked to the scene script its
dialogue came from (pages/<PAGE>/SCRIPT_LINK.json); a page whose dialogue is no longer in the appointed version shows it."""
import difflib, json, re, secrets, shutil, time
from pathlib import Path
from sandwich_lettering import safe_files
from . import workspace as ws, import_contract as ic

SCHEMA = 'SANDWICH_DOCUMENT/v1'
VERSION_SCHEMA = 'SANDWICH_DOCUMENT_VERSION/v1'
CURRENT_SCHEMA = 'SANDWICH_DOCUMENT_CURRENT/v1'
PACKAGE_SCHEMA = 'SANDWICH_DOCUMENT_PACKAGE/v1'
LINK_SCHEMA = 'SANDWICH_SCRIPT_LINK/v1'
MANIFEST = 'DOCUMENT_PACKAGE.json'
BASE = 'sources/documents'
TYPES = ('SCENE_SCRIPT', 'STORY_BIBLE', 'OUTLINE', 'SCENE_MAP', 'PAGE_MAP', 'PAGE_DIRECTION', 'PROJECT_DOCUMENT', 'NOTE', 'CANON')
CANON_CATEGORIES = ('STORY', 'CHARACTERS', 'SYSTEMS', 'WORLD', 'VISUAL')  # the CANON store: each a set of versioned documents
DOC_ID = re.compile(r'^[A-Z][A-Z0-9_]{1,47}$')
VID = re.compile(r'^DV[0-9A-F]{22}$')
LABEL = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,39}$')
EXTS = ('.md', '.txt', '.json')
MAX_TEXT = 2 * 1024 * 1024
HUMAN = 'HUMAN_LOCAL_BROWSER_SESSION'
need = ic.need
sha = ic.sha


def text_of(data, what):
    need(isinstance(data, (bytes, bytearray)) and len(data) <= MAX_TEXT, f'DOCUMENT_TEXT_TOO_LARGE: {what}')
    try: return bytes(data).decode('utf-8', 'strict')
    except UnicodeDecodeError: raise ic.ImportContractError(f'DOCUMENT_TEXT_NOT_UTF8: {what}') from None


def plain(p, what):
    """A path under the document area that is not a link (nor inside one)."""
    for q in (p, *p.parents):
        if q == p.parents[-1] or q.name == 'sources': break
        need(not safe_files.is_link(q), f'DOCUMENT_AREA_LINK_REFUSED: {what}')
    return p


def version_id(doc, meta): return 'DV' + ws.digest(dict({k: v for k, v in meta.items() if k != 'version_id'}, document=doc))[:22]


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve(); self.base = self.root / BASE
        for q in (self.root / 'sources', self.base): need(not safe_files.is_link(q), 'DOCUMENT_AREA_LINK_REFUSED')

    # ---- reading (every read verifies) -----------------------------------------------------------------------------
    def ids(self): return sorted(p.name for p in self.base.iterdir() if p.is_dir() and DOC_ID.match(p.name) and not safe_files.is_link(p)) if self.base.is_dir() else []

    def dir(self, doc):
        need(isinstance(doc, str) and DOC_ID.match(doc) is not None, 'DOCUMENT_ID_INVALID: capitals, digits and _, starting with a letter')
        d = self.base / doc; need(d.is_dir() and not safe_files.is_link(d), 'DOCUMENT_NOT_FOUND: ' + doc); return d

    def document(self, doc):
        d = self.dir(doc); m = ws.read_json(plain(d / 'DOCUMENT.json', doc)); need(m.get('schema') == SCHEMA and m.get('id') == doc and m.get('type') in TYPES, 'DOCUMENT_CORRUPT: ' + doc)
        if m.get('category') is not None or m.get('type') == 'CANON':  # a category is part of the creation event: a change of it is found
            ev = self.events(doc); first = ev[0] if ev else {}
            need(m.get('category') == first.get('category') and (m.get('category') is None or (m['type'] == 'CANON' and m['category'] in CANON_CATEGORIES)), 'DOCUMENT_CORRUPT: ' + doc + ' (its category is not the one it was created with)')
        return m

    def version(self, doc, vid):
        need(isinstance(vid, str) and VID.match(vid) is not None, 'DOCUMENT_VERSION_ID_INVALID')
        v = plain(self.dir(doc) / 'versions' / vid, vid); need(v.is_dir(), 'DOCUMENT_VERSION_MISSING: ' + vid)
        meta = ws.read_json(plain(v / 'VERSION.json', vid))
        need(meta.get('schema') == VERSION_SCHEMA and meta.get('version_id') == vid and isinstance(meta.get('file'), str) and meta['file'] in tuple('CONTENT' + e for e in EXTS), 'DOCUMENT_VERSION_CHANGED: ' + vid)
        data = plain(v / meta['file'], vid).read_bytes()
        need(sha(data) == meta['content_sha256'] and version_id(doc, meta) == vid, 'DOCUMENT_VERSION_CHANGED: ' + vid)
        return dict(meta, data=data)

    def versions(self, doc):
        d = self.dir(doc) / 'versions'
        out = [self.version(doc, p.name) for p in sorted(plain(d, doc).iterdir()) if p.is_dir() and VID.match(p.name)] if d.is_dir() else []
        return sorted(out, key=lambda v: (v['created_utc'] or 0, v['label'], v['version_id']))

    def events(self, doc):
        out, prev = [], None
        d = self.dir(doc) / 'events'
        for p in sorted(plain(d, doc).glob('*.json')) if d.is_dir() else []:
            e = ws.read_json(plain(p, doc)); h = e.pop('hash', None)
            need(e.get('previous') == prev and ws.digest(e) == h and e.get('n') == len(out) + 1 and p.name == f'{len(out) + 1:06d}.json', 'DOCUMENT_EVENT_CHAIN_BROKEN: ' + doc); e['hash'] = prev = h; out.append(e)
        return out

    def current(self, doc):
        """The appointed version. The event log is the authority: its last appointment, verified (a HUMAN appointment must
        have its confirmed decision). CURRENT.json is a copy for readers; when it is missing or differs, the log decides."""
        last = next((e for e in reversed(self.events(doc)) if e['event'] in ('VERSION_APPOINTED', 'IMPORTED_CURRENT_LABEL')), None)
        if last is None: return None
        need(last.get('by') in ('HUMAN_DECISION', 'IMPORTED_LABEL'), 'DOCUMENT_CURRENT_UNVERIFIED: ' + doc)
        if last['by'] == 'HUMAN_DECISION': need(self.confirmed(doc, last['version_id'], last.get('decision_request')), 'DOCUMENT_CURRENT_UNVERIFIED: ' + doc + ' (no confirmed HUMAN decision for its appointment)')
        self.version(doc, last['version_id'])
        c = {'schema': CURRENT_SCHEMA, 'version_id': last['version_id'], 'previous_version': last.get('previous_version'), 'by': last['by'], 'decision_request': last.get('decision_request'),
             'imported_label': last.get('imported_label'), 'decision_ref': last.get('decision_ref')}
        p = plain(self.dir(doc) / 'CURRENT.json', doc)
        try: cached = ws.read_json(p) if p.is_file() else None
        except (OSError, ValueError): cached = None
        c['copy'] = 'MATCHES' if cached and all(cached.get(k) == c[k] for k in ('version_id', 'by', 'decision_request')) else 'MISSING_OR_DIFFERENT'
        return c

    def confirmed(self, doc, vid, rid):
        """Is there a HUMAN decision DOCUMENT_APPOINT for exactly this version, confirmed (or being carried out)?"""
        if not (isinstance(rid, str) and re.fullmatch(r'DR-[0-9]{4}-[0-9A-F]{8}', rid)): return False
        d = self.root / 'reviews' / 'decision-requests' / rid
        try:
            r = ws.read_json(d / 'REQUEST.json'); pid = ws.read_json(self.root / 'sandwich-project.json').get('project_id')
            if not (r.get('kind') == 'DOCUMENT_APPOINT' and r.get('project_id') == pid and ws.digest({k: v for k, v in r.items() if k != 'request_sha256'}) == r.get('request_sha256')
                    and r['facts'].get('document') == doc and r['facts'].get('version_id') == vid): return False
            if (d / 'OUTCOME.json').is_file(): o = ws.read_json(d / 'OUTCOME.json'); return o.get('request_sha256') == r['request_sha256'] and o.get('answer') == 'CONFIRMED'
            return (d / 'INTENT.json').is_file() and ws.read_json(d / 'INTENT.json').get('request_sha256') == r['request_sha256']  # confirmed, still being recorded
        except (OSError, ValueError, KeyError, TypeError, AttributeError): return False

    def show(self, doc, text=False):
        m = self.document(doc); cur = self.current(doc); vs = self.versions(doc)
        return {**{k: m[k] for k in ('id', 'type', 'title', 'language')}, **({'category': m['category']} if m.get('category') else {}), 'current': cur and {k: cur.get(k) for k in ('version_id', 'previous_version', 'by', 'decision_request', 'imported_label', 'decision_ref')},
                'versions': [{**{k: v[k] for k in ('version_id', 'label', 'author', 'created_utc', 'source', 'content_sha256', 'historical_label')}, 'bytes': len(v['data']), 'current': bool(cur and cur['version_id'] == v['version_id']),
                              **({'text': text_of(v['data'], v['version_id'])} if text else {})} for v in vs],
                'note': 'Adding a version appoints nothing. Only the HUMAN appoints a version in the Studio; an imported label is not a Studio decision.'}

    def list(self, category=None):
        if category is not None: need(category in CANON_CATEGORIES, 'CANON_CATEGORY_UNKNOWN: ' + ', '.join(CANON_CATEGORIES))
        out = []
        for doc in self.ids():
            try:
                m = self.document(doc)
                if category is not None and m.get('category') != category: continue
                cur = self.current(doc); vs = self.versions(doc); out.append({'id': doc, 'type': m['type'], 'title': m['title'], **({'category': m['category']} if m.get('category') else {}), 'versions': len(vs), 'current': cur and cur['version_id'],
                                                                                                      'current_label': cur and next((v['label'] for v in vs if v['version_id'] == cur['version_id']), None), 'current_by': cur and cur['by']})
            except (OSError, ValueError, KeyError, TypeError) as ex: out.append({'id': doc, 'problem': 'DOCUMENT_UNREADABLE: ' + ic.said(ex)[:160]})
        return out

    def read(self, doc, vid=None):
        if vid is None:
            cur = self.current(doc); need(cur is not None, 'DOCUMENT_HAS_NO_CURRENT_VERSION: give version_id'); vid = cur['version_id']
        v = self.version(doc, vid); return {'id': doc, 'version_id': vid, 'label': v['label'], 'text': text_of(v['data'], vid), 'line_ends': 'CRLF' if b'\r\n' in v['data'] else 'LF'}

    def diff(self, doc, a, b):
        x, y = self.version(doc, a), self.version(doc, b); xt, yt = text_of(x['data'], a), text_of(y['data'], b)
        lines = list(difflib.unified_diff(xt.splitlines(), yt.splitlines(), f"{x['label']}", f"{y['label']}", lineterm='', n=2))
        ends = (b'\r\n' in x['data'], b'\r\n' in y['data'])
        return {'id': doc, 'from': a, 'to': b, 'from_label': x['label'], 'to_label': y['label'], 'same': x['content_sha256'] == y['content_sha256'], 'diff': lines[:4000], 'truncated': len(lines) > 4000,
                'line_ends_differ': ends[0] != ends[1]}

    # ---- writing (callers hold the project's writer lease) -------------------------------------------------------
    def locked(self, doc):
        from .work_orders import locked
        self.base.mkdir(parents=True, exist_ok=True); return locked(self.base / f'.{doc}.lock', 'DOCUMENT_BUSY')

    def event(self, doc, ev):
        d = self.dir(doc) / 'events'; d.mkdir(exist_ok=True); prev = (self.events(doc) or [{'hash': None}])[-1]['hash']; n = len(list(d.glob('*.json')))
        body = dict(ev, n=n + 1, at=time.strftime('%Y-%m-%dT%H:%M:%S%z'), previous=prev); body['hash'] = ws.digest(body)
        safe_files.put(d / f'{n + 1:06d}.json', json.dumps(body, indent=1, ensure_ascii=False).encode('utf-8'))

    def create(self, doc, kind, title, language=None, actor='AGENT', category=None):
        need(isinstance(doc, str) and DOC_ID.match(doc) is not None, 'DOCUMENT_ID_INVALID: capitals, digits and _, starting with a letter')
        need(kind in TYPES, 'DOCUMENT_TYPE_UNKNOWN: ' + ', '.join(TYPES)); ic.text(title, 'title', 120)
        need(category is None or (kind == 'CANON' and category in CANON_CATEGORIES), 'CANON_CATEGORY_INVALID: a CANON document can have a category: ' + ', '.join(CANON_CATEGORIES))
        if language is not None: need(isinstance(language, str) and re.fullmatch(r'[a-z]{2,3}(-[A-Za-z0-9]{2,8})?', language) is not None, 'DOCUMENT_LANGUAGE_INVALID: for example en, da')
        d = self.base / doc; need(not d.exists(), 'DOCUMENT_EXISTS: ' + doc)
        with self.locked(doc):
            need(not d.exists(), 'DOCUMENT_EXISTS: ' + doc); work = self.base / f'.incoming-{secrets.token_hex(6)}'; work.mkdir(parents=True)
            try:
                safe_files.put(work / 'DOCUMENT.json', json.dumps({'schema': SCHEMA, 'id': doc, 'type': kind, 'title': title, 'language': language, **({'category': category} if category else {}), 'created_utc': time.time()}, indent=1, ensure_ascii=False).encode('utf-8'))
                safe_files.move(work, d)
            except BaseException: shutil.rmtree(work, ignore_errors=True); raise
            self.event(doc, {'event': 'DOCUMENT_CREATED', 'type': kind, 'actor': actor, **({'category': category} if category else {})})
        return self.show(doc)

    def add_version(self, doc, data, label, author, base_version=None, source=None, created_utc=None, historical_label=None, file_name=None):
        """A new immutable version. Never an appointment. A label names one version of a document."""
        self.document(doc); text_of(data, 'version'); need(isinstance(label, str) and LABEL.match(label) is not None, 'DOCUMENT_LABEL_INVALID: for example v0.19')
        ic.text(author, 'author', 80); ext = Path(file_name).suffix.lower() if file_name else None
        base = self.version(doc, base_version) if base_version is not None else None
        ext = ext or (Path(base['file']).suffix if base else '.md'); need(ext in EXTS, 'DOCUMENT_FILE_TYPE: ' + ', '.join(EXTS))
        if historical_label is not None: ic.text(historical_label, 'historical_label', 300)
        with self.locked(doc):
            same = next((v for v in self.versions(doc) if v['label'] == label), None)
            if same is not None:
                need(same['content_sha256'] == sha(bytes(data)) and (same['source'] or {}).get('base_version') == base_version, 'DOCUMENT_LABEL_EXISTS: ' + label + ' already names another version of this document; choose a new label')
                return {'version_id': same['version_id'], 'label': label, 'created': False}
            meta = {'schema': VERSION_SCHEMA, 'document': doc, 'label': label, 'file': 'CONTENT' + ext, 'content_sha256': sha(bytes(data)), 'author': author,
                    'created_utc': created_utc if created_utc is not None else time.time(), 'source': dict(source or {'kind': 'EDIT'}, base_version=base_version), 'historical_label': historical_label}
            vid = version_id(doc, meta); meta['version_id'] = vid; d = self.dir(doc) / 'versions' / vid; need(not d.exists(), 'DOCUMENT_VERSION_EXISTS: ' + vid)
            work = self.dir(doc) / 'versions' / f'.incoming-{secrets.token_hex(6)}'; work.mkdir(parents=True)
            try:
                safe_files.put(work / meta['file'], bytes(data)); safe_files.put(work / 'VERSION.json', json.dumps(meta, indent=1, ensure_ascii=False).encode('utf-8'))
                safe_files.move(work, d)
            except BaseException: shutil.rmtree(work, ignore_errors=True); raise
            self.event(doc, {'event': 'VERSION_ADDED', 'version_id': vid, 'label': label, 'base_version': base_version, 'source_kind': meta['source'].get('kind'), 'actor': author})
        return {'version_id': vid, 'label': label, 'created': True, 'note': 'Not appointed. Only the HUMAN appoints a version (decision DOCUMENT_APPOINT).'}

    def appoint(self, doc, vid, base_current, channel, decision_request=None):
        """HUMAN channel only (the decision flow): make one version CURRENT. It may confirm an imported label."""
        need(channel == HUMAN, 'DOCUMENT_APPOINTMENT_REQUIRES_HUMAN_CHANNEL')
        with self.locked(doc):
            self.version(doc, vid); cur = self.current(doc); now = cur and cur['version_id']
            need(base_current == now, 'STALE_DOCUMENT_APPOINTMENT_RELOAD'); need(not (cur and now == vid and cur['by'] == 'HUMAN_DECISION'), 'DOCUMENT_VERSION_ALREADY_CURRENT')
            self.event(doc, {'event': 'VERSION_APPOINTED', 'version_id': vid, 'previous_version': now, 'by': 'HUMAN_DECISION', 'decision_request': decision_request, 'actor': 'HUMAN'})
            safe_files.put(self.dir(doc) / 'CURRENT.json', json.dumps({'schema': CURRENT_SCHEMA, 'version_id': vid, 'previous_version': now, 'by': 'HUMAN_DECISION', 'decision_request': decision_request,
                                                                       'channel': channel}, indent=1).encode('utf-8'))
        return {'document': doc, 'version_id': vid, 'previous_version': now}

    def _imported_current(self, doc, vid, label_source, decision_ref):
        """At import only, on a document this import created and nothing appointed: the legacy CURRENT label."""
        if self.current(doc) is not None: return False
        self.event(doc, {'event': 'IMPORTED_CURRENT_LABEL', 'version_id': vid, 'by': 'IMPORTED_LABEL', 'decision_request': None, 'imported_label': label_source, 'decision_ref': decision_ref, 'actor': 'IMPORT'})
        safe_files.put(self.dir(doc) / 'CURRENT.json', json.dumps({'schema': CURRENT_SCHEMA, 'version_id': vid, 'previous_version': None, 'by': 'IMPORTED_LABEL', 'decision_request': None, 'imported_label': label_source,
                                                                   'decision_ref': decision_ref, 'note': 'An imported label, not a Studio decision.'}, indent=1, ensure_ascii=False).encode('utf-8'))
        return True


# ---- import of existing versions (a package; the bytes are kept) --------------------------------------------------
def validate(folder):
    try: return _validate(folder)
    except (TypeError, AttributeError, KeyError, IndexError, RecursionError):
        raise ic.ImportContractError('DOCUMENT_PACKAGE_INVALID: a value in the package has the wrong form (see docs/DOCUMENTS.md)') from None


def _validate(folder):
    pkg = ic.Package(folder, MANIFEST); m = pkg.manifest
    ic.keys(m, ('schema', 'source', 'documents')); need(m['schema'] == PACKAGE_SCHEMA, 'DOCUMENT_PACKAGE_SCHEMA_UNSUPPORTED')
    src = ic.keys(m['source'], ('label', 'tool'), what='source'); ic.text(src['label'], 'source.label', 120); ic.text(src['tool'], 'source.tool', 120)
    need(not any(x in src['label'] + src['tool'] for x in ('/', '\\', ':')), 'IMPORT_SOURCE_LABEL_IS_A_PATH: name the source, not where it is')
    need(isinstance(m['documents'], list) and 0 < len(m['documents']) <= 500, 'DOCUMENT_PACKAGE_INVALID: documents')
    docs, seen = [], set()
    for i, d in enumerate(m['documents']):
        what = f'documents[{i}]'; ic.keys(d, ('id', 'type', 'title', 'versions'), ('language', 'current', 'category'), what)
        need('category' not in d or (d['type'] == 'CANON' and d['category'] in CANON_CATEGORIES), f'CANON_CATEGORY_INVALID: {what}')
        need(isinstance(d['id'], str) and DOC_ID.match(d['id']) is not None and d['id'] not in seen, f'DOCUMENT_ID_INVALID_OR_DUPLICATE: {what}'); seen.add(d['id'])
        need(d['type'] in TYPES, f'DOCUMENT_TYPE_UNKNOWN: {what}'); ic.text(d['title'], f'{what}.title', 120)
        need(isinstance(d['versions'], list) and 0 < len(d['versions']) <= 500, f'DOCUMENT_PACKAGE_INVALID: {what}.versions'); labels = {}
        for k, v in enumerate(d['versions']):
            vw = f'{what}.versions[{k}]'; ic.keys(v, ('label', 'file', 'sha256'), ('hash_convention', 'author', 'created_utc', 'recorded_path', 'derived_from', 'historical_label'), vw)
            need(isinstance(v['label'], str) and LABEL.match(v['label']) is not None and v['label'] not in labels, f'DOCUMENT_LABEL_INVALID_OR_DUPLICATE: {vw}')
            data = pkg.read(v['file']); how = ic.matched_convention(data, v['sha256'], v.get('hash_convention', 'RAW_BYTES'), True); text_of(data, vw)
            need(Path(v['file']).suffix.lower() in EXTS, f'DOCUMENT_FILE_TYPE: {vw}')
            if 'recorded_path' in v: ic.relative_record_path(v['recorded_path'], f'{vw}.recorded_path')
            for f in ('author', 'historical_label'):
                if f in v: ic.text(v[f], f'{vw}.{f}', 300)
            if 'created_utc' in v: need(type(v['created_utc']) in (int, float) and v['created_utc'] >= 0, f'DOCUMENT_PACKAGE_INVALID: {vw}.created_utc')
            if 'derived_from' in v: need(v['derived_from'] in labels, f'DOCUMENT_DERIVED_FROM_UNKNOWN: {vw} (name an earlier version of the same document)')
            labels[v['label']] = dict(v, data=data, matched_convention=how)
        cur = None
        if 'current' in d:
            cur = ic.keys(d['current'], ('label', 'label_source'), ('decision_ref',), f'{what}.current'); need(cur['label'] in labels, f'DOCUMENT_CURRENT_UNKNOWN: {what}')
            ic.text(cur['label_source'], f'{what}.current.label_source', 300)
            if 'decision_ref' in cur: ic.text(cur['decision_ref'], f'{what}.current.decision_ref', 300)
        docs.append({'id': d['id'], 'type': d['type'], 'title': d['title'], 'language': d.get('language'), 'category': d.get('category'), 'versions': list(labels.values()), 'current': cur})
    return {'package': pkg, 'source': src, 'documents': docs, 'import_id': 'DOC_' + sha(pkg.manifest_bytes)[:24]}


def report(plan):
    return {'valid': True, 'import_id': plan['import_id'], 'documents': [{'id': d['id'], 'type': d['type'], 'versions': [v['label'] for v in d['versions']], 'imported_current': d['current'] and d['current']['label']} for d in plan['documents']],
            'note': 'Valid is not appointed. An imported CURRENT label is recorded as an imported label, only on a document the import creates; only the HUMAN appoints in the Studio.'}


def import_documents(root, folder):
    from . import authoring
    w = authoring.open_project(root); plan = validate(folder); s = Store(w.root); out = []
    for d in plan['documents']:  # every clash with an existing document is found before anything is written
        if d['id'] in s.ids():
            m = s.document(d['id']); need(m['type'] == d['type'], f'DOCUMENT_TYPE_DIFFERS: {d["id"]} already exists as {m["type"]}; nothing was imported')
            need(d['category'] is None or m.get('category') == d['category'], f'CANON_CATEGORY_DIFFERS: {d["id"]} already exists ' + (f'in the category {m["category"]}' if m.get('category') else 'without a category, and a category is given only at creation') + '; nothing was imported')
    for d in plan['documents']:
        existed = d['id'] in s.ids()
        if existed:
            m = s.document(d['id']); need(m['type'] == d['type'], f'DOCUMENT_TYPE_DIFFERS: {d["id"]} already exists as {m["type"]}')
            need(d['category'] is None or m.get('category') == d['category'], f'CANON_CATEGORY_DIFFERS: {d["id"]} already exists in another category')
        else: s.create(d['id'], d['type'], d['title'], d['language'], actor='IMPORT', category=d['category'])
        vids = {}
        for v in d['versions']:
            src = {'kind': 'IMPORT', 'import_id': plan['import_id'], 'package_source': plan['source']['label'], 'recorded_path': v.get('recorded_path'), 'matched_convention': v['matched_convention']}
            r = s.add_version(d['id'], v['data'], v['label'], v.get('author') or 'IMPORTED', base_version=vids.get(v.get('derived_from')), source=src, created_utc=v.get('created_utc'),
                              historical_label=v.get('historical_label'), file_name=v['file'])
            vids[v['label']] = r['version_id']
        label_set = s._imported_current(d['id'], vids[d['current']['label']], d['current']['label_source'], d['current'].get('decision_ref')) if d['current'] and not existed else False
        out.append({'id': d['id'], 'versions': len(vids), 'imported_current': d['current'] and d['current']['label'], 'current_label_recorded': label_set,
                    **({'note': 'The document already existed: an imported label is never put on it. The HUMAN appoints.'} if existed and d['current'] else {})})
    return {'import_id': plan['import_id'], 'documents': out, 'note': 'Kept byte for byte. Nothing was appointed by the HUMAN; an imported CURRENT label is recorded as such and never replaces an appointment.'}


# ---- page maps and script links ------------------------------------------------------------------------------------
COLUMNS = {'page': ('BOOK PAGE', 'PAGE'), 'scene': ('SCENE ID', 'SCENE'), 'scene_page': ('SCENE PAGE',), 'panels': ('PANELS',), 'script_version': ('ACTIVE SCRIPT VERSION', 'SCRIPT VERSION'), 'status': ('SCRIPT STATUS', 'STATUS')}


def _cells(row): return [c.strip() for c in row.strip().strip('|').split('|')]


def page_map(text):
    """The pages of a page map: the first Markdown table whose header names the page and panel columns."""
    rows = [l.strip() for l in text.splitlines()]
    for i, row in enumerate(rows):
        if not ('|' in row and i + 1 < len(rows) and re.fullmatch(r'\|?(\s*:?-{1,}:?\s*\|)+\s*:?-{1,}:?\s*\|?|\|?(\s*:?-{1,}:?\s*\|)+', rows[i + 1])): continue
        head = [c.upper() for c in _cells(row)]; col = {}
        if len(_cells(rows[i + 1])) != len(head): continue
        for key, names in COLUMNS.items():
            hits = [head.index(n) for n in names if n in head and head.index(n) not in col.values()]  # the first name listed wins (BOOK PAGE before PAGE)
            if hits: col[key] = hits[0]
        if not {'page', 'panels'} <= set(col): continue
        known = [h for h in head if any(h in n for n in COLUMNS.values())]; need(len(known) == len(set(known)), 'PAGE_MAP_HEADER_DUPLICATE: a column is named twice')
        pages = []
        for r in rows[i + 2:]:
            if '|' not in r: break
            cells = [c.strip('`') for c in _cells(r)]; need(len(cells) == len(head), f'PAGE_MAP_ROW_INVALID: {r[:60]} (it has {len(cells)} cells, the header {len(head)})')
            get = lambda k: cells[col[k]] if k in col else None
            need(re.fullmatch(r'[0-9]{1,4}', get('page') or '') is not None and re.fullmatch(r'[1-9][0-9]{0,2}', get('panels') or '') is not None, f'PAGE_MAP_ROW_INVALID: {r[:60]}')
            pages.append({'page': int(get('page')), 'panels': int(get('panels')), **{k: get(k) for k in ('scene', 'scene_page', 'script_version', 'status') if k in col}})
        need(pages, 'PAGE_MAP_EMPTY: the table has no pages')
        need([p['page'] for p in pages] == list(range(1, len(pages) + 1)), 'PAGE_MAP_PAGES_NOT_IN_ORDER: pages must run 1, 2, 3, ...')
        return {'pages': pages, 'page_count': len(pages), 'panel_count': sum(p['panels'] for p in pages)}
    raise ic.ImportContractError('PAGE_MAP_TABLE_NOT_FOUND: the map needs a Markdown table with page and panel columns')


def normalise(line): return ' '.join(line.split())


def missing_lines(entries, script_text):
    """The entries whose text is not in the script: inside one of its lines or, for a text of n lines, inside at most n
    consecutive lines (spaces and line breaks normalised)."""
    lines = [normalise(l) for l in script_text.replace('\r\n', '\n').split('\n')]
    def found(raw):  # a few consecutive lines, never across a blank line: a dialogue line the script wraps is still that line
        t = normalise(raw); span = raw.count('\n') + 3
        return any(t in ' '.join(lines[i:i + k]) for i in range(len(lines)) if lines[i] for k in range(1, span + 1) if all(lines[i:i + k]))
    return [e['entry_id'] for e in entries if not found(e['text'])]


def lines_not_in(root, doc, vid, script_text, now, first):
    """The page's lines that are not in the script. Lines as the page was made are looked for as words; a line that was changed
    or added since must be a line of the script, with its speaker (where the script is written as one: NAME: words)."""
    gone = set(missing_lines(now, script_text)); made = {x['entry_id']: (x['speaker'], x['text']) for x in first}; new = {x['entry_id'] for x in now if made.get(x['entry_id']) != (x['speaker'], x['text'])}
    if new:
        from . import authoring
        if authoring.parse_scene_script(root, doc, vid)['confident_count']: gone = gone - new | new & {x['entry_id'] for x in authoring.not_in_script(root, doc, vid, now)}
    return [x['entry_id'] for x in now if x['entry_id'] in gone]


def link_page(root, page, doc, vid):
    """Record which script a page's dialogue came from: every line the page has now must be in this version's text. A page may be linked again."""
    from . import authoring
    w = authoring.open_project(root); s = Store(w.root); d = w.page_dir(page); v = s.version(doc, vid)
    need(s.document(doc)['type'] == 'SCENE_SCRIPT', 'DOCUMENT_IS_NOT_A_SCENE_SCRIPT')
    now, first = w.dialogue(page); gone = lines_not_in(w.root, doc, vid, text_of(v['data'], vid), now, first)
    need(not gone, 'SCRIPT_DOES_NOT_HOLD_THE_PAGE_DIALOGUE: ' + ', '.join(gone)[:200])
    p = d / 'SCRIPT_LINK.json'; old = sha(p.read_bytes()) if p.is_file() else None
    link = {'schema': LINK_SCHEMA, 'page': page, 'document': doc, 'version_id': vid, 'label': v['label'], 'replaces_link_sha256': old,
            'entries': [{'entry_id': e['entry_id'], 'text_sha256': sha(normalise(e['text']).encode())} for e in now]}
    safe_files.put(p, json.dumps(link, indent=1).encode('utf-8')); return link


def script_currentness(root, page, store=None, override=None):
    """Is the page's dialogue, as it is now, still in the appointed script (or in `override`: {document: version_id})?"""
    w = ws.Workspace(root); p = w.page_dir(page) / 'SCRIPT_LINK.json'
    if not p.is_file(): return {'state': 'NOT_LINKED'}
    link = ws.read_json(p); s = store or Store(root); now, first = w.dialogue(page); revised = now != first
    vid = (override or {}).get(link['document']) or (s.current(link['document']) or {}).get('version_id')
    if vid is None: return {'state': 'SCRIPT_HAS_NO_CURRENT_VERSION', 'document': link['document'], 'linked_version': link['version_id'], 'page_revised': revised}
    gone = lines_not_in(w.root, link['document'], vid, text_of(s.version(link['document'], vid)['data'], vid), now, first)
    return {'state': 'SCRIPT_CHANGED' if gone else 'CURRENT', 'document': link['document'], 'linked_version': link['version_id'], 'version_id': vid, 'entries_not_in_script': gone, 'page_revised': revised}


def page_state(root, page):
    """For the page views: never raises."""
    try: return script_currentness(root, page)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as ex: return {'state': 'UNKNOWN', 'problem': ic.said(ex)[:200]}


def consequences(root, doc, vid):
    """Which linked pages would no longer match their dialogue if this version were appointed."""
    w = ws.Workspace(root); s = Store(root)
    out = [{'page': p, **script_currentness(root, p, s, {doc: vid})} for p in w.page_ids() if (w.page_dir(p) / 'SCRIPT_LINK.json').is_file() and ws.read_json(w.page_dir(p) / 'SCRIPT_LINK.json').get('document') == doc]
    return {'pages_linked': len(out), 'pages_that_would_change': [x['page'] for x in out if x['state'] == 'SCRIPT_CHANGED'], 'details': out}


def run(a):
    if a.sub == 'import-check': return report(validate(a.package))
    if a.sub == 'import': return import_documents(a.project, a.package)
    s = Store(a.project)
    if a.sub == 'list': return s.list(getattr(a, 'category', None))
    if a.sub == 'show': return s.show(a.id)
    if a.sub == 'diff': return s.diff(a.id, getattr(a, 'from'), a.to)
    if a.sub == 'page-map': return page_map(s.read(a.id, a.version)['text'])
    raise ValueError('UNKNOWN_COMMAND')
