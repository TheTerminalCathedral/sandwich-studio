"""Versioned documents (WP02): scene scripts, story bible, outline, scene map, page map, project documents, notes and
CANON documents, each a sequence of immutable versions with at most one appointed CURRENT version.

    sources/documents/<DOC_ID>/DOCUMENT.json                  type, title, language (written once)
    sources/documents/<DOC_ID>/versions/<VERSION_ID>/CONTENT<ext>  the text, byte for byte (written once)
    sources/documents/<DOC_ID>/versions/<VERSION_ID>/VERSION.json   label, author, when, where it came from
    sources/documents/<DOC_ID>/CURRENT.json                    the appointed version, and by what
    sources/documents/<DOC_ID>/events/NNNNNN.json              every change, hash-chained

The same rules as the story source (STORY-HANDOFF.md):
- A version is never changed. Editing makes a new version from a base version; nothing is edited in place.
- Adding a version is not an appointment. Only the HUMAN appoints a version, in the Studio (decision DOCUMENT_APPOINT).
- An imported CURRENT label (from a legacy manifest) is recorded as what it is: an imported label, with the decision it
  rests on as text when there is one. It is never a new HUMAN decision, and it never replaces an appointment.
- Text is kept in its own language and byte for byte. The Studio never rewrites, completes or generates it.

Page maps are read from their table (BOOK PAGE, SCENE ID, PANELS, ...). A page can name the script version its dialogue
came from (pages/<PAGE>/SCRIPT_LINK.json); a different appointed version then shows which pages no longer match."""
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
TYPES = ('SCENE_SCRIPT', 'STORY_BIBLE', 'OUTLINE', 'SCENE_MAP', 'PAGE_MAP', 'PROJECT_DOCUMENT', 'NOTE', 'CANON')
DOC_ID = re.compile(r'^[A-Z][A-Z0-9_]{1,47}$')
LABEL = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,39}$')
EXTS = ('.md', '.txt', '.json')
MAX_TEXT = 2 * 1024 * 1024
APPOINTED_BY = ('HUMAN_DECISION', 'IMPORTED_LABEL')
need = ic.need
sha = ic.sha


def text_of(data, what):
    need(isinstance(data, (bytes, bytearray)) and len(data) <= MAX_TEXT, f'DOCUMENT_TEXT_TOO_LARGE: {what}')
    try: return bytes(data).decode('utf-8', 'strict')
    except UnicodeDecodeError: raise ic.ImportContractError(f'DOCUMENT_TEXT_NOT_UTF8: {what}') from None


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve(); self.base = self.root / BASE
        for q in (self.root / 'sources', self.base): need(not safe_files.is_link(q), 'DOCUMENT_AREA_LINK_REFUSED')

    # ---- reading ---------------------------------------------------------------------------------------------------
    def ids(self): return sorted(p.name for p in self.base.iterdir() if p.is_dir() and DOC_ID.match(p.name) and not safe_files.is_link(p)) if self.base.is_dir() else []

    def dir(self, doc):
        need(isinstance(doc, str) and DOC_ID.match(doc) is not None, 'DOCUMENT_ID_INVALID: capitals, digits and _, starting with a letter')
        d = self.base / doc; need(d.is_dir() and not safe_files.is_link(d), 'DOCUMENT_NOT_FOUND: ' + doc); return d

    def document(self, doc):
        d = self.dir(doc); m = ws.read_json(d / 'DOCUMENT.json'); need(m.get('schema') == SCHEMA and m.get('id') == doc, 'DOCUMENT_CORRUPT: ' + doc); return m

    def version(self, doc, vid):
        need(isinstance(vid, str) and re.fullmatch(r'DV[0-9A-F]{22}', vid) is not None, 'DOCUMENT_VERSION_ID_INVALID')
        v = self.dir(doc) / 'versions' / vid; need(v.is_dir() and not safe_files.is_link(v), 'DOCUMENT_VERSION_MISSING: ' + vid)
        meta = ws.read_json(v / 'VERSION.json'); data = (v / meta['file']).read_bytes()
        need(meta.get('schema') == VERSION_SCHEMA and meta['version_id'] == vid and sha(data) == meta['content_sha256'] and version_id(doc, meta) == vid, 'DOCUMENT_VERSION_CHANGED: ' + vid)
        return dict(meta, data=data)

    def versions(self, doc):
        d = self.dir(doc) / 'versions'
        out = [self.version(doc, p.name) for p in sorted(d.iterdir()) if p.is_dir() and re.fullmatch(r'DV[0-9A-F]{22}', p.name)] if d.is_dir() else []
        return sorted(out, key=lambda v: (v['created_utc'] or 0, v['label'], v['version_id']))

    def current(self, doc):
        p = self.dir(doc) / 'CURRENT.json'
        if not p.is_file(): return None
        c = ws.read_json(p); need(c.get('schema') == CURRENT_SCHEMA, 'DOCUMENT_CURRENT_CORRUPT: ' + doc); self.version(doc, c['version_id']); return c

    def show(self, doc, text=False):
        m = self.document(doc); cur = self.current(doc); vs = self.versions(doc)
        return {**{k: m[k] for k in ('id', 'type', 'title', 'language')}, 'current': cur and {k: cur.get(k) for k in ('version_id', 'previous_version', 'by', 'decision_request', 'imported_label', 'decision_ref')},
                'versions': [{**{k: v[k] for k in ('version_id', 'label', 'author', 'created_utc', 'source', 'content_sha256', 'historical_label')}, 'bytes': len(v['data']), 'current': bool(cur and cur['version_id'] == v['version_id']),
                              **({'text': text_of(v['data'], v['version_id'])} if text else {})} for v in vs],
                'note': 'Adding a version appoints nothing. Only the HUMAN appoints a version in the Studio.'}

    def list(self):
        out = []
        for doc in self.ids():
            try: m = self.document(doc); cur = self.current(doc); vs = self.versions(doc); out.append({'id': doc, 'type': m['type'], 'title': m['title'], 'versions': len(vs), 'current': cur and cur['version_id'],
                                                                                                      'current_label': cur and next((v['label'] for v in vs if v['version_id'] == cur['version_id']), None), 'current_by': cur and cur['by']})
            except (OSError, ValueError, KeyError, TypeError) as ex: out.append({'id': doc, 'problem': 'DOCUMENT_UNREADABLE: ' + ic.said(ex)[:160]})
        return out

    def read(self, doc, vid=None):
        if vid is None:
            cur = self.current(doc); need(cur is not None, 'DOCUMENT_HAS_NO_CURRENT_VERSION: give version_id'); vid = cur['version_id']
        v = self.version(doc, vid); return {'id': doc, 'version_id': vid, 'label': v['label'], 'text': text_of(v['data'], vid)}

    def diff(self, doc, a, b):
        x, y = self.version(doc, a), self.version(doc, b)
        lines = list(difflib.unified_diff(text_of(x['data'], a).splitlines(), text_of(y['data'], b).splitlines(), f"{x['label']}", f"{y['label']}", lineterm='', n=2))
        return {'id': doc, 'from': a, 'to': b, 'from_label': x['label'], 'to_label': y['label'], 'same': x['content_sha256'] == y['content_sha256'], 'diff': lines[:4000], 'truncated': len(lines) > 4000}

    def events(self, doc):
        out, prev = [], None
        for p in sorted((self.dir(doc) / 'events').glob('*.json')):
            e = ws.read_json(p); h = e.pop('hash'); need(e.get('previous') == prev and ws.digest(e) == h, 'DOCUMENT_EVENT_CHAIN_BROKEN: ' + doc); e['hash'] = prev = h; out.append(e)
        return out

    # ---- writing (callers hold the project's writer lease) -------------------------------------------------------
    def locked(self, doc):
        from .work_orders import locked
        self.base.mkdir(parents=True, exist_ok=True); return locked(self.base / f'.{doc}.lock', 'DOCUMENT_BUSY')

    def event(self, doc, ev):
        d = self.dir(doc) / 'events'; d.mkdir(exist_ok=True); evs = sorted(d.glob('*.json')); prev = ws.read_json(evs[-1])['hash'] if evs else None
        body = dict(ev, n=len(evs) + 1, at=time.strftime('%Y-%m-%dT%H:%M:%S%z'), previous=prev); body['hash'] = ws.digest(body)
        safe_files.put(d / f'{len(evs) + 1:06d}.json', json.dumps(body, indent=1, ensure_ascii=False).encode('utf-8'))

    def create(self, doc, kind, title, language=None, actor='AGENT'):
        need(isinstance(doc, str) and DOC_ID.match(doc) is not None, 'DOCUMENT_ID_INVALID: capitals, digits and _, starting with a letter')
        need(kind in TYPES, 'DOCUMENT_TYPE_UNKNOWN: ' + ', '.join(TYPES)); ic.text(title, 'title', 120)
        if language is not None: need(isinstance(language, str) and re.fullmatch(r'[a-z]{2,3}(-[A-Za-z0-9]{2,8})?', language) is not None, 'DOCUMENT_LANGUAGE_INVALID: for example en, da')
        d = self.base / doc; need(not d.exists(), 'DOCUMENT_EXISTS: ' + doc)
        with self.locked(doc):
            need(not d.exists(), 'DOCUMENT_EXISTS: ' + doc); work = self.base / f'.incoming-{secrets.token_hex(6)}'; work.mkdir(parents=True)
            try:
                safe_files.put(work / 'DOCUMENT.json', json.dumps({'schema': SCHEMA, 'id': doc, 'type': kind, 'title': title, 'language': language, 'created_utc': time.time()}, indent=1, ensure_ascii=False).encode('utf-8'))
                safe_files.move(work, d)
            except BaseException: shutil.rmtree(work, ignore_errors=True); raise
            self.event(doc, {'event': 'DOCUMENT_CREATED', 'type': kind, 'actor': actor})
        return self.show(doc)

    def add_version(self, doc, data, label, author, base_version=None, source=None, created_utc=None, historical_label=None, file_name=None):
        """A new immutable version. Never an appointment."""
        self.document(doc); text_of(data, 'version'); need(isinstance(label, str) and LABEL.match(label) is not None, 'DOCUMENT_LABEL_INVALID: for example v0.19')
        ic.text(author, 'author', 80); ext = (Path(file_name).suffix.lower() if file_name else '.md'); need(ext in EXTS, 'DOCUMENT_FILE_TYPE: ' + ', '.join(EXTS))
        if base_version is not None: self.version(doc, base_version)
        if historical_label is not None: ic.text(historical_label, 'historical_label', 300)
        meta = {'schema': VERSION_SCHEMA, 'document': doc, 'label': label, 'file': 'CONTENT' + ext, 'content_sha256': sha(bytes(data)), 'author': author,
                'created_utc': created_utc if created_utc is not None else time.time(), 'source': dict(source or {'kind': 'EDIT'}, base_version=base_version), 'historical_label': historical_label}
        vid = version_id(doc, meta); meta['version_id'] = vid; d = self.dir(doc) / 'versions' / vid
        if d.exists(): v = self.version(doc, vid); return {'version_id': vid, 'label': v['label'], 'created': False}
        with self.locked(doc):
            work = self.dir(doc) / 'versions' / f'.incoming-{secrets.token_hex(6)}'; work.mkdir(parents=True)
            try:
                safe_files.put(work / meta['file'], bytes(data)); safe_files.put(work / 'VERSION.json', json.dumps(meta, indent=1, ensure_ascii=False).encode('utf-8'))
                safe_files.move(work, d)
            except BaseException: shutil.rmtree(work, ignore_errors=True); raise
            self.event(doc, {'event': 'VERSION_ADDED', 'version_id': vid, 'label': label, 'base_version': base_version, 'source_kind': meta['source'].get('kind'), 'actor': author})
        return {'version_id': vid, 'label': label, 'created': True, 'note': 'Not appointed. Only the HUMAN appoints a version (decision DOCUMENT_APPOINT).'}

    def appoint(self, doc, vid, base_current, channel, decision_request=None):
        """HUMAN channel only (the decision flow): make one version CURRENT."""
        need(channel == 'HUMAN_LOCAL_BROWSER_SESSION', 'DOCUMENT_APPOINTMENT_REQUIRES_HUMAN_CHANNEL')
        with self.locked(doc):
            self.version(doc, vid); cur = self.current(doc); now = cur and cur['version_id']
            need(base_current == now, 'STALE_DOCUMENT_APPOINTMENT_RELOAD'); need(now != vid, 'DOCUMENT_VERSION_ALREADY_CURRENT')
            safe_files.put(self.dir(doc) / 'CURRENT.json', json.dumps({'schema': CURRENT_SCHEMA, 'version_id': vid, 'previous_version': now, 'by': 'HUMAN_DECISION', 'decision_request': decision_request,
                                                                       'channel': channel}, indent=1).encode('utf-8'))
            self.event(doc, {'event': 'VERSION_APPOINTED', 'version_id': vid, 'previous_version': now, 'by': 'HUMAN_DECISION', 'decision_request': decision_request, 'actor': 'HUMAN'})
        return {'document': doc, 'version_id': vid, 'previous_version': now}

    def _imported_current(self, doc, vid, label_source, decision_ref):
        """At import only, and only when nothing is appointed: the legacy CURRENT label, recorded as an imported label."""
        if self.current(doc) is not None: return False
        safe_files.put(self.dir(doc) / 'CURRENT.json', json.dumps({'schema': CURRENT_SCHEMA, 'version_id': vid, 'previous_version': None, 'by': 'IMPORTED_LABEL', 'imported_label': label_source,
                                                                   'decision_ref': decision_ref, 'note': 'An imported label, not a Studio decision.'}, indent=1, ensure_ascii=False).encode('utf-8'))
        self.event(doc, {'event': 'IMPORTED_CURRENT_LABEL', 'version_id': vid, 'imported_label': label_source, 'decision_ref': decision_ref, 'actor': 'IMPORT'}); return True


def version_id(doc, meta):
    return 'DV' + ws.digest({'document': doc, 'content_sha256': meta['content_sha256'], 'label': meta['label'], 'base_version': (meta.get('source') or {}).get('base_version')})[:22]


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
        what = f'documents[{i}]'; ic.keys(d, ('id', 'type', 'title', 'versions'), ('language', 'current'), what)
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
        docs.append({'id': d['id'], 'type': d['type'], 'title': d['title'], 'language': d.get('language'), 'versions': list(labels.values()), 'current': cur})
    return {'package': pkg, 'source': src, 'documents': docs, 'import_id': 'DOC_' + sha(pkg.manifest_bytes)[:24]}


def report(plan):
    return {'valid': True, 'import_id': plan['import_id'], 'documents': [{'id': d['id'], 'type': d['type'], 'versions': [v['label'] for v in d['versions']], 'imported_current': d['current'] and d['current']['label']} for d in plan['documents']],
            'note': 'Valid is not appointed. An imported CURRENT label is recorded as an imported label; only the HUMAN appoints in the Studio.'}


def import_documents(root, folder):
    from . import authoring
    w = authoring.open_project(root); plan = validate(folder); s = Store(w.root); out = []
    for d in plan['documents']:
        if d['id'] in s.ids():
            m = s.document(d['id']); need(m['type'] == d['type'], f'DOCUMENT_TYPE_DIFFERS: {d["id"]} already exists as {m["type"]}')
        else: s.create(d['id'], d['type'], d['title'], d['language'], actor='IMPORT')
        vids = {}
        for v in d['versions']:
            src = {'kind': 'IMPORT', 'import_id': plan['import_id'], 'package_source': plan['source']['label'], 'recorded_path': v.get('recorded_path'), 'matched_convention': v['matched_convention']}
            r = s.add_version(d['id'], v['data'], v['label'], v.get('author') or 'IMPORTED', base_version=vids.get(v.get('derived_from')), source=src, created_utc=v.get('created_utc'),
                              historical_label=v.get('historical_label'), file_name=v['file'])
            vids[v['label']] = r['version_id']
        label_set = s._imported_current(d['id'], vids[d['current']['label']], d['current']['label_source'], d['current'].get('decision_ref')) if d['current'] else False
        out.append({'id': d['id'], 'versions': len(vids), 'imported_current': d['current'] and d['current']['label'], 'current_label_recorded': label_set})
    return {'import_id': plan['import_id'], 'documents': out, 'note': 'Kept byte for byte. Nothing was appointed by the HUMAN; an imported CURRENT label is recorded as such and never replaces an appointment.'}


# ---- page maps and script links ------------------------------------------------------------------------------------
COLUMNS = {'page': ('BOOK PAGE', 'PAGE'), 'scene': ('SCENE ID', 'SCENE'), 'scene_page': ('SCENE PAGE',), 'panels': ('PANELS',), 'script_version': ('ACTIVE SCRIPT VERSION', 'SCRIPT VERSION'), 'status': ('SCRIPT STATUS', 'STATUS')}


def page_map(text):
    """The pages of a page map: the first Markdown table whose header names the page and panel columns."""
    rows = [l.strip() for l in text.splitlines()]
    for i, row in enumerate(rows):
        if not (row.startswith('|') and i + 1 < len(rows) and re.fullmatch(r'\|(\s*:?-{3,}:?\s*\|)+', rows[i + 1])): continue
        head = [c.strip().upper() for c in row.strip('|').split('|')]; col = {}
        for key, names in COLUMNS.items():
            for n in names:
                if n in head and key not in col and head.index(n) not in col.values(): col[key] = head.index(n)
        if not {'page', 'panels'} <= set(col): continue
        pages = []
        for r in rows[i + 2:]:
            if not r.startswith('|'): break
            cells = [c.strip().strip('`') for c in r.strip('|').split('|')]
            get = lambda k: cells[col[k]] if k in col and col[k] < len(cells) else None
            need(re.fullmatch(r'[0-9]{1,4}', get('page') or '') is not None and re.fullmatch(r'[0-9]{1,3}', get('panels') or '') is not None, f'PAGE_MAP_ROW_INVALID: {r[:60]}')
            pages.append({'page': int(get('page')), 'panels': int(get('panels')), **{k: get(k) for k in ('scene', 'scene_page', 'script_version', 'status') if k in col}})
        need([p['page'] for p in pages] == list(range(1, len(pages) + 1)), 'PAGE_MAP_PAGES_NOT_IN_ORDER: pages must run 1, 2, 3, ...')
        return {'pages': pages, 'page_count': len(pages), 'panel_count': sum(p['panels'] for p in pages)}
    raise ic.ImportContractError('PAGE_MAP_TABLE_NOT_FOUND: the map needs a Markdown table with page and panel columns')


def normalise(line): return ' '.join(line.split())


def link_page(root, page, doc, vid):
    """Record which script version a page's dialogue came from: every binding entry must be in that version's text."""
    from . import authoring
    w = authoring.open_project(root); s = Store(w.root); d = w.page_dir(page); v = s.version(doc, vid)
    need(s.document(doc)['type'] == 'SCENE_SCRIPT', 'DOCUMENT_IS_NOT_A_SCENE_SCRIPT'); script = normalise(text_of(v['data'], vid))
    entries = ws.read_json(d / 'DIALOGUE_BINDING.json')['entries']; missing = [e['entry_id'] for e in entries if normalise(e['text']) not in script]
    need(not missing, 'SCRIPT_DOES_NOT_HOLD_THE_PAGE_DIALOGUE: ' + ', '.join(missing)[:200])
    p = d / 'SCRIPT_LINK.json'; need(not p.exists(), 'SCRIPT_LINK_EXISTS: a page is linked once; make a new page to link another script')
    link = {'schema': LINK_SCHEMA, 'page': page, 'document': doc, 'version_id': vid, 'label': v['label'], 'entries': [{'entry_id': e['entry_id'], 'text_sha256': sha(normalise(e['text']).encode())} for e in entries]}
    safe_files.put(p, json.dumps(link, indent=1).encode('utf-8')); return link


def script_currentness(root, page, store=None, override=None):
    """CURRENT when the appointed script (or `override`: {document: version_id}) still holds every linked line; else which lines changed."""
    w = ws.Workspace(root); p = w.page_dir(page) / 'SCRIPT_LINK.json'
    if not p.is_file(): return {'state': 'NOT_LINKED'}
    link = ws.read_json(p); s = store or Store(root); entries = {e['entry_id']: e['text'] for e in ws.read_json(w.page_dir(page) / 'DIALOGUE_BINDING.json')['entries']}
    vid = (override or {}).get(link['document']) or (s.current(link['document']) or {}).get('version_id')
    if vid is None: return {'state': 'SCRIPT_HAS_NO_CURRENT_VERSION', 'document': link['document'], 'linked_version': link['version_id']}
    if vid == link['version_id']: return {'state': 'CURRENT', 'document': link['document'], 'version_id': vid}
    script = normalise(text_of(s.version(link['document'], vid)['data'], vid))
    gone = [e['entry_id'] for e in link['entries'] if e['entry_id'] not in entries or sha(normalise(entries[e['entry_id']]).encode()) != e['text_sha256'] or normalise(entries[e['entry_id']]) not in script]
    return {'state': 'SCRIPT_CHANGED' if gone else 'CURRENT', 'document': link['document'], 'linked_version': link['version_id'], 'version_id': vid, 'entries_not_in_script': gone}


def consequences(root, doc, vid):
    """Which linked pages would no longer match their dialogue if this version were appointed."""
    w = ws.Workspace(root); s = Store(root)
    out = [{'page': p, **script_currentness(root, p, s, {doc: vid})} for p in w.page_ids() if (w.page_dir(p) / 'SCRIPT_LINK.json').is_file() and ws.read_json(w.page_dir(p) / 'SCRIPT_LINK.json').get('document') == doc]
    return {'pages_linked': len(out), 'pages_that_would_change': [x['page'] for x in out if x['state'] == 'SCRIPT_CHANGED'], 'details': out}


def run(a):
    if a.sub == 'import-check': return report(validate(a.package))
    if a.sub == 'import': return import_documents(a.project, a.package)
    s = Store(a.project)
    if a.sub == 'list': return s.list()
    if a.sub == 'show': return s.show(a.id)
    if a.sub == 'diff': return s.diff(a.id, getattr(a, 'from'), a.to)
    if a.sub == 'page-map': return page_map(s.read(a.id, a.version)['text'])
    raise ValueError('UNKNOWN_COMMAND')
