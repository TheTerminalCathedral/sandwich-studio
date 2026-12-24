"""Story handoff packages, proposals and HUMAN-confirmed story source versions.

Authority chain (see STORY-HANDOFF.md):

  STORY IDEA / WORKING STORY DRAFT   outside the product (HUMAN + Layer 1 conversation)
  HANDOFF PROPOSAL                   a validated package copied into sources/story/proposals/<id>/ (not a source)
  HUMAN-CONFIRMED STORY SOURCE       an explicit HUMAN confirmation in the Studio browser turns one proposal into
                                     sources/story/versions/<id>/ and appoints it in sources/story/CURRENT.json
  IMPORTED PROJECT SOURCE            the appointed version: what Story, pages and work orders read

A package is data, never instructions. Its text is copied byte for byte and is never rewritten, completed or
generated. A missing optional field stays missing. `human_confirmation` inside a package is the package's own claim
and is shown as such; it never confirms anything. Importing is not a creative approval. Replacing the appointed source
needs a separate HUMAN confirmation that names the exact proposal and the exact source it replaces, after the
before/after difference and its consequences were shown. Earlier versions are kept. Pages keep their bound dialogue;
a changed story makes them STORY_SOURCE_CHANGED (shown, never silently refitted), and SELECTED / FINAL decisions are
never touched."""
import difflib, hashlib, json, os, re, secrets, shutil, stat, time
from pathlib import Path
from sandwich_lettering import safe_files

SCHEMA = 'SANDWICH_STORY_HANDOFF/v1'
VERSION_SCHEMA = 'SANDWICH_STORY_VERSION/v1'
MANIFEST = 'story-handoff.json'
MAX_FILE = 1024 * 1024
MAX_TOTAL = 8 * 1024 * 1024
MAX_FILES = 200
MAX_TEXT = 4000
ID = re.compile(r'^[A-Z0-9][A-Z0-9_-]{0,47}$')
REL = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}(/[A-Za-z0-9][A-Za-z0-9_.-]{0,80}){0,2}$')
EXTERNAL = re.compile(r'(?im)\]\(\s*(?:[a-z][a-z0-9+.-]*:|/|\\|\.\.)|<\s*(?:img|iframe|script|object|embed|link)\b|(?:src|href)\s*=|^\s{0,3}\[[^\]]+\]:\s*\S|<\s*[a-z][a-z0-9+.-]*:[^>\s]*>')
TOP = {'schema', 'handoff_version', 'draft_id', 'project_title', 'premise', 'synopsis', 'characters', 'scenes', 'page_plan', 'visual_notes',
       'source_documents', 'human_confirmation', 'notes'}
REQUIRED = {'schema', 'handoff_version', 'draft_id', 'project_title', 'characters', 'scenes', 'human_confirmation'}
DECLARED = {'UNCONFIRMED', 'CONFIRMED_IN_LAYER1_CONVERSATION'}
CONFIRM_PHRASE = 'APPOINT THIS STORY SOURCE'


class StoryError(ValueError):
    pass


def need(ok, code):
    if not ok: raise StoryError(code)


def canonical(v): return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
def digest(v): return hashlib.sha256(canonical(v)).hexdigest().upper()
def sha_bytes(b): return hashlib.sha256(b).hexdigest().upper()


def bad_char(c, allow_newlines=False):
    o = ord(c)
    return (o < 32 and not (allow_newlines and c in '\n\t\r')) or 127 <= o < 160 or 0x202A <= o <= 0x202E or 0x2066 <= o <= 0x2069 or o in (0x200E, 0x200F, 0xFEFF)


def text_ok(s, limit=MAX_TEXT, allow_newlines=False):
    if not isinstance(s, str) or not s.strip() or len(s) > limit: return False
    return not any(bad_char(c, allow_newlines) for c in s)


def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)): raise StoryError('HANDOFF_MANIFEST_DUPLICATE_KEY')
    return dict(pairs)


def _regular(p):
    st = os.stat(p, follow_symlinks=False)
    need(stat.S_ISREG(st.st_mode), 'HANDOFF_LINK_OR_SPECIAL_FILE: ' + p.name); need(st.st_nlink == 1, 'HANDOFF_HARD_LINK: ' + p.name)
    need(st.st_size <= MAX_FILE, 'HANDOFF_FILE_TOO_LARGE: ' + p.name); return st.st_size


def read_package(src):
    """Validate a handoff package directory. Returns (manifest, {relpath: bytes}). Reads every file once."""
    src = Path(src)
    need(src.is_dir() and not src.is_symlink() and not (hasattr(src, 'is_junction') and src.is_junction()), 'HANDOFF_NOT_A_DIRECTORY')
    files, total = {}, 0
    for dp, dn, fn in os.walk(src, followlinks=False):
        for d in dn:
            q = Path(dp) / d; need(not q.is_symlink() and not (hasattr(q, 'is_junction') and q.is_junction()), 'HANDOFF_LINK_OR_SPECIAL_FILE: ' + d)
        for f in fn:
            q = Path(dp) / f; rel = q.relative_to(src).as_posix(); need(REL.match(rel) is not None, 'HANDOFF_FILE_NAME_INVALID: ' + rel)
            total += _regular(q); need(total <= MAX_TOTAL and len(files) < MAX_FILES, 'HANDOFF_TOO_LARGE')
            files[rel] = q.read_bytes(); need(len(files[rel]) <= MAX_FILE, 'HANDOFF_FILE_TOO_LARGE: ' + rel)
    need(MANIFEST in files, 'HANDOFF_MANIFEST_MISSING')
    try: m = json.loads(files[MANIFEST].decode('utf-8'), object_pairs_hook=_no_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError): raise StoryError('HANDOFF_MANIFEST_MALFORMED')
    try: return _check_manifest(m, files)
    except (TypeError, KeyError, AttributeError, ValueError) as ex:
        if isinstance(ex, StoryError): raise
        raise StoryError('HANDOFF_MANIFEST_MALFORMED: ' + type(ex).__name__)


def _check_manifest(m, files):
    need(isinstance(m, dict), 'HANDOFF_MANIFEST_MALFORMED')
    need(m.get('schema') == SCHEMA, 'HANDOFF_SCHEMA_UNSUPPORTED: ' + str(m.get('schema'))[:60])
    need(set(m) <= TOP, 'HANDOFF_UNKNOWN_FIELD: ' + ', '.join(sorted(set(m) - TOP))[:120]); need(REQUIRED <= set(m), 'HANDOFF_REQUIRED_FIELD_MISSING: ' + ', '.join(sorted(REQUIRED - set(m))))
    need(type(m['handoff_version']) is int and 1 <= m['handoff_version'] <= 100000, 'HANDOFF_VERSION_INVALID')
    need(isinstance(m['draft_id'], str) and ID.match(m['draft_id']) is not None, 'HANDOFF_DRAFT_ID_INVALID')
    need(text_ok(m['project_title'], 120), 'HANDOFF_TITLE_INVALID')
    need(m.get('premise') is None or text_ok(m['premise'], MAX_TEXT, True), 'HANDOFF_PREMISE_INVALID')
    hc = m['human_confirmation']; need(isinstance(hc, dict) and hc.get('status') in DECLARED and set(hc) <= {'status', 'note'} and (hc.get('note') is None or text_ok(hc['note'], 2000, True)), 'HANDOFF_CONFIRMATION_FIELD_INVALID')
    used = {MANIFEST}

    def textfile(rel, code):
        if rel is None: return None
        need(isinstance(rel, str) and rel in files and rel.endswith('.md'), code + '_FILE_MISSING'); used.add(rel)
        try: t = files[rel].decode('utf-8')
        except UnicodeDecodeError: raise StoryError(code + '_NOT_UTF8')
        need(not any(bad_char(c, True) for c in t), code + '_CONTROL_CHARACTERS')
        need(EXTERNAL.search(t) is None, 'HANDOFF_EXTERNAL_REFERENCE: ' + rel); return t

    textfile(m.get('synopsis'), 'HANDOFF_SYNOPSIS'); textfile(m.get('visual_notes'), 'HANDOFF_VISUAL_NOTES')
    chars = m['characters']; need(isinstance(chars, list) and len(chars) <= 200, 'HANDOFF_CHARACTERS_INVALID'); cids = set()
    for c in chars:
        need(isinstance(c, dict) and set(c) <= {'id', 'name', 'description', 'role'} and {'id', 'name'} <= set(c), 'HANDOFF_CHARACTER_INVALID')
        need(isinstance(c['id'], str) and ID.match(c['id']) is not None and c['id'] not in cids, 'HANDOFF_DUPLICATE_OR_INVALID_ID: ' + str(c.get('id'))[:50]); cids.add(c['id'])
        need(text_ok(c['name'], 120) and all(c.get(k) is None or text_ok(c[k], MAX_TEXT, True) for k in ('description', 'role')), 'HANDOFF_CHARACTER_INVALID: ' + c['id'])
    scenes = m['scenes']; need(isinstance(scenes, list) and 1 <= len(scenes) <= 500, 'HANDOFF_SCENES_INVALID'); sids, dids, orders = set(), set(), set()
    for s in scenes:
        need(isinstance(s, dict) and set(s) <= {'id', 'order', 'title', 'content', 'dialogue'} and {'id', 'order', 'title'} <= set(s), 'HANDOFF_SCENE_INVALID')
        need(isinstance(s['id'], str) and ID.match(s['id']) is not None and s['id'] not in sids and s['id'] not in cids, 'HANDOFF_DUPLICATE_OR_INVALID_ID: ' + str(s.get('id'))[:50]); sids.add(s['id'])
        need(type(s['order']) is int and s['order'] not in orders, 'HANDOFF_SCENE_ORDER_INVALID: ' + s['id']); orders.add(s['order'])
        need(text_ok(s['title'], 200), 'HANDOFF_SCENE_INVALID: ' + s['id']); textfile(s.get('content'), 'HANDOFF_SCENE_CONTENT')
        dl = s.get('dialogue', []); need(isinstance(dl, list) and len(dl) <= 500, 'HANDOFF_DIALOGUE_MALFORMED: ' + s['id'])
        for d in dl:
            need(isinstance(d, dict) and set(d) == {'id', 'speaker', 'text'}, 'HANDOFF_DIALOGUE_MALFORMED: ' + s['id'])
            need(isinstance(d['id'], str) and ID.match(d['id']) is not None and d['id'] not in dids and d['id'] not in sids | cids, 'HANDOFF_DUPLICATE_OR_INVALID_ID: ' + str(d.get('id'))[:50]); dids.add(d['id'])
            need(d['speaker'] in cids, 'HANDOFF_DIALOGUE_UNKNOWN_SPEAKER: ' + d['id']); need(text_ok(d['text'], 2000), 'HANDOFF_DIALOGUE_MALFORMED: ' + d['id'])
    plan = m.get('page_plan')
    if plan is not None:
        need(isinstance(plan, list) and len(plan) <= 500, 'HANDOFF_PAGE_PLAN_INVALID'); pids = set()
        for p in plan:
            need(isinstance(p, dict) and set(p) <= {'page', 'title', 'scenes', 'dialogue', 'notes'} and 'page' in p, 'HANDOFF_PAGE_PLAN_INVALID')
            need(isinstance(p['page'], str) and re.match(r'^[A-Z][A-Z0-9_]{2,47}$', p['page']) is not None and p['page'] not in pids, 'HANDOFF_PAGE_PLAN_DUPLICATE_OR_INVALID_PAGE'); pids.add(p['page'])
            need(all(isinstance(p.get(k, []), list) and all(isinstance(x, str) for x in p.get(k, [])) for k in ('scenes', 'dialogue')), 'HANDOFF_PAGE_PLAN_INVALID')
            need(all(x in sids for x in p.get('scenes', [])) and all(x in dids for x in p.get('dialogue', [])), 'HANDOFF_PAGE_PLAN_UNKNOWN_REFERENCE: ' + p['page'])
            need(p.get('title') is None or text_ok(p['title'], 200), 'HANDOFF_PAGE_PLAN_INVALID'); need(p.get('notes') is None or text_ok(p['notes'], MAX_TEXT, True), 'HANDOFF_PAGE_PLAN_INVALID')
    docs = m.get('source_documents', [])
    need(isinstance(docs, list) and all(isinstance(d, dict) and set(d) <= {'name', 'sha256', 'note'} and text_ok(d.get('name'), 200)
                                        and (d.get('sha256') is None or re.match(r'^[A-Fa-f0-9]{64}$', str(d['sha256'])) is not None) and (d.get('note') is None or text_ok(d['note'], 2000, True)) for d in docs), 'HANDOFF_SOURCE_DOCUMENTS_INVALID')
    need(m.get('notes') is None or text_ok(m['notes'], MAX_TEXT, True), 'HANDOFF_NOTES_INVALID')
    extra = sorted(set(files) - used); need(not extra, 'HANDOFF_UNEXPECTED_FILE: ' + ', '.join(extra)[:120])
    return m, files


def package_id(files): return 'P' + digest({k: sha_bytes(v) for k, v in sorted(files.items())})[:23]


def missing_optional(m):
    """Optional fields the package leaves out, shown as missing (never invented)."""
    out = [k for k in ('premise', 'synopsis', 'page_plan', 'visual_notes', 'source_documents') if m.get(k) in (None, [])]
    out += [f"scene {s['id']}: content" for s in m['scenes'] if not s.get('content')] + [f"scene {s['id']}: dialogue" for s in m['scenes'] if not s.get('dialogue')]
    out += [f"character {c['id']}: description" for c in m['characters'] if not c.get('description')]
    return out


# ---- project story area -------------------------------------------------------------------------------------------
def synced(p, data): safe_files.put(p, data)


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve(); self.base = self.root / 'sources' / 'story'
        for q in [self.root / 'sources', self.base, *(self.base / d for d in ('proposals', 'versions', 'events'))]:
            need(not q.is_symlink() and not (hasattr(q, 'is_junction') and q.is_junction()) and q.resolve().is_relative_to(self.root), 'STORY_AREA_LINK_REJECTED')
        for d in ('proposals', 'versions', 'events'): (self.base / d).mkdir(parents=True, exist_ok=True)

    def locked(self):
        from .work_orders import locked
        return locked(self.base / 'STORY.lock', 'STORY_AREA_BUSY')

    def recover(self):
        """Called only by writers, under the story lock. An interrupted write leaves a hidden '.incoming-*'
        folder: it is removed and never counts. Readers never delete anything; they simply ignore those items."""
        for d in ('proposals', 'versions'):
            for q in (self.base / d).iterdir():
                if re.fullmatch(r'\.incoming-[0-9a-f]{12}', q.name) and not safe_files.is_link(q): shutil.rmtree(q, ignore_errors=True)

    def _publish(self, kind, ident, files, extra=None):
        dest = self.base / kind / ident
        if dest.exists(): return dest, False
        work = self.base / kind / f'.incoming-{secrets.token_hex(6)}'
        with safe_files.folder(work.parent): work.mkdir()
        try:
            for rel, data in [*files.items(), *(extra or {}).items()]: (work / rel).parent.mkdir(parents=True, exist_ok=True); synced(work / rel, data)
            safe_files.move(work, dest)
        except BaseException: shutil.rmtree(work, ignore_errors=True); raise
        return dest, True

    def current(self):
        p = self.base / 'CURRENT.json'
        if not p.is_file(): return None
        c = json.loads(p.read_text(encoding='utf-8')); v = self.version(c['version_id']); return dict(c, version=v)

    def version(self, vid):
        need(isinstance(vid, str) and re.match(r'^V[0-9A-F]{23}$', vid) is not None, 'STORY_VERSION_ID_INVALID')
        d = self.base / 'versions' / vid; need(d.is_dir(), 'STORY_VERSION_MISSING')
        conf = json.loads((d / 'CONFIRMATION.json').read_text(encoding='utf-8'))
        files = {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob('*') if p.is_file() and p.name != 'CONFIRMATION.json'}
        need(package_id(files) == conf['proposal_id'], 'STORY_VERSION_CORRUPT'); m = json.loads(files[MANIFEST].decode('utf-8'))
        return {'id': vid, 'manifest': m, 'files': files, 'confirmation': conf}

    def proposal(self, pid):
        need(isinstance(pid, str) and re.match(r'^P[0-9A-F]{23}$', pid) is not None, 'STORY_PROPOSAL_ID_INVALID')
        d = self.base / 'proposals' / pid; need(d.is_dir(), 'STORY_PROPOSAL_MISSING')
        meta = json.loads((d / 'PROPOSAL.json').read_text(encoding='utf-8'))
        files = {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob('*') if p.is_file() and p.name != 'PROPOSAL.json'}
        need(package_id(files) == pid, 'STORY_PROPOSAL_CORRUPT'); m = json.loads(files[MANIFEST].decode('utf-8'))
        return {'id': pid, 'manifest': m, 'files': files, 'meta': meta}

    def proposals(self): return sorted(p.name for p in (self.base / 'proposals').iterdir() if p.is_dir() and not p.name.startswith('.'))
    def versions(self): return sorted((self.version(p.name) for p in (self.base / 'versions').iterdir() if p.is_dir() and not p.name.startswith('.')), key=lambda v: v['confirmation']['confirmed_at'])

    def appointed(self):
        """The versions that were appointed: the current one and those before it. The folder of an interrupted appointment is not one."""
        p = self.base / 'CURRENT.json'; vid = json.loads(p.read_text(encoding='utf-8'))['version_id'] if p.is_file() else None; out = []
        while vid and vid not in {v['id'] for v in out} and (not out or (self.base / 'versions' / vid).is_dir()): out.append(self.version(vid)); vid = out[-1]['confirmation']['previous_version']
        return out[::-1]

    # -- import: a proposal, never an appointment --
    def propose(self, package_dir, actor='AGENT'):
        m, files = read_package(package_dir); pid = package_id(files)
        with self.locked():
            self.recover(); return self._propose(m, files, pid, actor)

    def _propose(self, m, files, pid, actor):
        version_rule(self.current(), m, pid)
        meta = {'schema': 'SANDWICH_STORY_PROPOSAL/v1', 'proposal_id': pid, 'imported_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'imported_by': actor,
                'declared_human_confirmation': m['human_confirmation'], 'missing_optional': missing_optional(m),
                'status': 'PROPOSED_NOT_APPOINTED', 'note': 'An import is not a creative approval. Appointing it needs an explicit HUMAN confirmation in the Studio.'}
        d, created = self._publish('proposals', pid, files, {'PROPOSAL.json': json.dumps(meta, indent=1, ensure_ascii=False).encode()})
        self.event({'event': 'PROPOSAL_IMPORTED' if created else 'PROPOSAL_ALREADY_PRESENT', 'proposal_id': pid, 'actor': actor})
        return {'proposal_id': pid, 'created': created, 'missing_optional': meta['missing_optional'], 'declared_human_confirmation': m['human_confirmation']}

    # -- appointment: HUMAN channel only (the Studio server enforces the channel) --
    def confirm(self, pid, base_version, consequences_ack, channel):
        need(channel == 'HUMAN_LOCAL_BROWSER_SESSION', 'STORY_CONFIRMATION_REQUIRES_HUMAN_CHANNEL')
        with self.locked():
            self.recover(); return self._confirm(pid, base_version, consequences_ack, channel)

    def _confirm(self, pid, base_version, consequences_ack, channel):
        p = self.proposal(pid); cur = self.current(); cur_id = cur['version_id'] if cur else None
        version_rule(cur, p['manifest'], pid)  # also at confirmation: an older or conflicting handoff never replaces a newer one
        need(base_version == cur_id, 'STALE_STORY_APPOINTMENT_RELOAD'); need(consequences_ack is True, 'STORY_CONSEQUENCES_NOT_ACKNOWLEDGED')
        d = diff(cur['version'] if cur else None, p); vid = 'V' + digest({'proposal': pid, 'previous': cur_id})[:23]
        conf = {'schema': VERSION_SCHEMA, 'version_id': vid, 'proposal_id': pid, 'previous_version': cur_id, 'confirmed_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                'channel': channel, 'channel_note': 'Local browser session of the Studio; not proof of a person\'s identity.', 'diff_sha256': digest(d),
                'declared_human_confirmation_in_package': p['manifest']['human_confirmation']}
        if os.path.lexists(self.base / 'versions' / vid):  # from an interrupted appointment: it must be exactly this one
            v = self.version(vid); vd = self.base / 'versions' / vid; need({k: x for k, x in v['confirmation'].items() if k != 'confirmed_at'} == {k: x for k, x in conf.items() if k != 'confirmed_at'} and not any(safe_files.is_link(x) for x in (vd, *vd.rglob('*'))), 'STORY_VERSION_CORRUPT')
        self._publish('versions', vid, p['files'], {'CONFIRMATION.json': json.dumps(conf, indent=1, ensure_ascii=False).encode()})
        synced(self.base / 'CURRENT.json', json.dumps({'schema': 'SANDWICH_STORY_CURRENT/v1', 'version_id': vid, 'previous_version': cur_id}, indent=1).encode('utf-8'))
        self.event({'event': 'STORY_SOURCE_APPOINTED', 'version_id': vid, 'proposal_id': pid, 'previous_version': cur_id, 'actor': 'HUMAN', 'channel': channel})
        return {'version_id': vid, 'previous_version': cur_id}

    def event(self, ev):
        """Append one event. Callers already hold the story lock (propose / confirm)."""
        evs = sorted((self.base / 'events').glob('*.json')); prev = json.loads(evs[-1].read_text(encoding='utf-8'))['hash'] if evs else None
        body = dict(ev, n=len(evs) + 1, at=time.strftime('%Y-%m-%dT%H:%M:%S%z'), previous=prev); body['hash'] = digest(body)
        p = self.base / 'events' / f'{len(evs) + 1:06d}.json'
        synced(p, json.dumps(body, indent=1, ensure_ascii=False).encode('utf-8'))

    def events(self):
        out, prev = [], None
        for p in sorted((self.base / 'events').glob('*.json')):
            e = json.loads(p.read_text(encoding='utf-8')); h = e.pop('hash'); need(e['previous'] == prev and digest(e) == h, 'STORY_EVENT_CHAIN_BROKEN'); e['hash'] = prev = h; out.append(e)
        return out


def version_rule(cur, m, pid):
    """Within one draft lineage, handoff versions only move forward; the same version with other content conflicts."""
    if not cur: return
    cm = cur['version']['manifest']
    if cm['draft_id'] == m['draft_id']:
        need(m['handoff_version'] >= cm['handoff_version'], 'HANDOFF_VERSION_OLDER_THAN_APPOINTED')
        need(not (m['handoff_version'] == cm['handoff_version'] and cur['version']['confirmation']['proposal_id'] != pid), 'HANDOFF_VERSION_CONFLICT: same draft and handoff_version, different content')


def dialogue_index(m): return {d['id']: dict(d, scene=s['id']) for s in m['scenes'] for d in s.get('dialogue', [])}


def diff(old, new):
    """Structured before/after difference between the appointed version (or nothing) and a proposal."""
    nm = new['manifest']; om = old['manifest'] if old else None
    if om is None: return {'first_appointment': True, 'title': nm['project_title'], 'characters_added': [c['id'] for c in nm['characters']], 'scenes_added': [s['id'] for s in nm['scenes']], 'dialogue_added': sorted(dialogue_index(nm))}
    oc, nc = {c['id']: c for c in om['characters']}, {c['id']: c for c in nm['characters']}
    os_, ns = {s['id']: s for s in om['scenes']}, {s['id']: s for s in nm['scenes']}
    od, nd = dialogue_index(om), dialogue_index(nm)
    def content(v, s): return v['files'].get(s.get('content') or '', b'').decode('utf-8') if s.get('content') else ''
    scene_text = {}
    for sid in sorted(set(os_) & set(ns)):
        a, b = content(old, os_[sid]), content(new, ns[sid])
        if a != b: scene_text[sid] = list(difflib.unified_diff(a.splitlines(), b.splitlines(), f'before/{sid}', f'after/{sid}', lineterm='', n=1))[:200]
    return {'first_appointment': False,
            'title': None if om['project_title'] == nm['project_title'] else [om['project_title'], nm['project_title']],
            'premise_changed': om.get('premise') != nm.get('premise'), 'draft': [om['draft_id'], om['handoff_version'], nm['draft_id'], nm['handoff_version']],
            'characters_added': sorted(set(nc) - set(oc)), 'characters_removed': sorted(set(oc) - set(nc)), 'characters_changed': sorted(k for k in set(oc) & set(nc) if oc[k] != nc[k]),
            'scenes_added': sorted(set(ns) - set(os_)), 'scenes_removed': sorted(set(os_) - set(ns)),
            'scenes_reordered': sorted(k for k in set(os_) & set(ns) if os_[k]['order'] != ns[k]['order']), 'scene_text': scene_text,
            'dialogue_added': sorted(set(nd) - set(od)), 'dialogue_removed': sorted(set(od) - set(nd)),
            'dialogue_changed': {k: {'before': od[k], 'after': nd[k]} for k in sorted(set(od) & set(nd)) if (od[k]['speaker'], od[k]['text']) != (nd[k]['speaker'], nd[k]['text'])},
            'dialogue_moved': sorted(k for k in set(od) & set(nd) if od[k]['scene'] != nd[k]['scene']),
            'scenes_retitled': {k: [os_[k]['title'], ns[k]['title']] for k in sorted(set(os_) & set(ns)) if os_[k]['title'] != ns[k]['title']},
            'fields_changed': sorted(k for k in TOP - {'schema', 'characters', 'scenes', 'handoff_version'} if om.get(k) != nm.get(k)),
            'page_plan': None if om.get('page_plan') == nm.get('page_plan') else {'before': om.get('page_plan'), 'after': nm.get('page_plan')},
            'files_changed': {f: list(difflib.unified_diff(old['files'].get(f, b'').decode('utf-8').splitlines(), new['files'].get(f, b'').decode('utf-8').splitlines(), 'before/' + f, 'after/' + f, lineterm='', n=1))[:200]
                              for f in sorted(set(old['files']) | set(new['files'])) if f.endswith('.md') and old['files'].get(f) != new['files'].get(f)}}


def page_currentness(binding_source, current_manifest, bound=(), now=None):
    """Is a page's dialogue still what the appointed story says? (story-derived pages only). `bound`: the lines the page was
    made with, `now`: its lines as they are. PAGE_DIALOGUE_REVISED: the story did not change; the page was revised."""
    if not binding_source or not any('story_dialogue_id' in e for e in binding_source['entries']) and binding_source['entries']: return 'NOT_FROM_STORY'
    if current_manifest is None: return 'STORY_SOURCE_MISSING'
    idx = dialogue_index(current_manifest)
    names = {c['id']: c['name'] for c in current_manifest.get('characters', [])}; made = {x['entry_id']: x['speaker'] for x in bound}; live = None if now is None else {x['entry_id']: x for x in now}; revised = False
    if live is not None and set(live) - {e['entry_id'] for e in binding_source['entries']}: revised = True  # a line that was never in the story
    for e in binding_source['entries']:
        if 'story_dialogue_id' not in e: continue
        d = idx.get(e['story_dialogue_id']); x = None if live is None else live.get(e['entry_id'], {'text': None, 'speaker': None})
        if d is not None and x is not None and x['text'] == d['text'] and (x['speaker'] == names.get(d['speaker']) or x['speaker'] == made.get(e['entry_id']) and d['speaker'] == e['speaker_id']): continue  # the page says what the story says now
        if d is None or d['text'] != e['text'] or d['speaker'] != e['speaker_id']: return 'STORY_SOURCE_CHANGED'
        revised = revised or x is not None
    return 'PAGE_DIALOGUE_REVISED' if revised else 'CURRENT'
