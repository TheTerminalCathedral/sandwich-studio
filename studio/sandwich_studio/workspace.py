"""Generic Studio project model (read side). One explicit project root; all project paths are relative and must
stay inside it. Reads the lettering core's on-disk draft/export format; never writes lettering state, approvals,
SELECTED or FINAL. The lettering core (sandwich_lettering) remains the only writer of page drafts."""
import hashlib, json, re, time
from pathlib import Path
from sandwich_lettering.english import said
from sandwich_lettering import draft_store, export_store, project as lettering_project

STUDIO_SCHEMA = 'SANDWICH_STUDIO_WORKSPACE/v0.1-EXPERIMENT'
DIRS = ('sources', 'assets', 'pages', 'reviews', 'cache')
PRODUCT_ROOT = Path(__file__).resolve().parents[1]
PAGE_ID = re.compile(r'^[A-Z][A-Z0-9_]{2,47}$')
FILE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$')
REQUIRED_EXPORT_FILES = ('REVIEW.png', 'lettering.svg', 'scene.json')
REVIEW_STATES = ('WORKING', 'SELECTED', 'FINAL')  # decided only by explicit HUMAN actions (approvals.py); this read model never sets them


class WorkspaceError(ValueError):
    pass


def canonical(v): return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
def digest(v): return hashlib.sha256(canonical(v)).hexdigest().upper()
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()
def read_json(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def need(ok, code):
    if not ok: raise WorkspaceError(code)


def is_hash(v): return isinstance(v, str) and len(v) == 64 and all(c in '0123456789ABCDEF' for c in v)


class Workspace:
    def __init__(self, root):
        from . import problems
        try: self._load(root)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as ex: raise WorkspaceError(problems.explain(ex, root)) from None
        except (KeyError, TypeError, AttributeError): raise WorkspaceError('PROJECT_FILE_DAMAGED: sandwich-project.json is not complete and was left as it is. Keep the folder and restore a backup or an upgrade snapshot into a new folder.') from None

    def _load(self, root):
        root = lettering_project.resolve_root(str(root))
        need(not root.is_relative_to(PRODUCT_ROOT), 'PROJECT_INSIDE_PRODUCT: keep project data outside the product installation')
        self.root = root
        self.project = lettering_project.load(root)
        self.config = self.project.data
        studio = self.config.get('studio')
        need(isinstance(studio, dict) and studio.get('schema') == STUDIO_SCHEMA, 'STUDIO_SCHEMA_UNSUPPORTED')
        self.studio = studio
        for k in DIRS:
            need(studio['directories'].get(k) == k, 'PROJECT_DIRECTORY_NOT_CANONICAL: ' + k)
            need(self.path(k, 'directory ' + k).is_dir(), 'PROJECT_DIRECTORY_MISSING: ' + k)
        for page_id, page in self.config['pages'].items():
            need(isinstance(page_id, str) and bool(PAGE_ID.match(page_id)), 'PAGE_ID_INVALID')
            need(isinstance(page.get('title'), str) and isinstance(page.get('order'), int), 'PAGE_RECORD_INVALID: ' + page_id)
            need(page['workspace'] == studio['directories']['pages'] + '/' + page_id, 'PAGE_WORKSPACE_NOT_CANONICAL: ' + page_id)

    def path(self, rel, what='path'):
        try: return lettering_project.inside(self.root, rel, what)
        except lettering_project.ProjectError as ex: raise WorkspaceError(said(ex))

    def within(self, p, what):
        """Resolve a joined path (following junctions/symlinks) and refuse anything outside the project root."""
        for i in range(5):  # a file that is being replaced at this instant
            try: r = Path(p).resolve(); break
            except PermissionError:
                if i == 4: raise
                time.sleep(.02)
        need(r.is_relative_to(self.root), 'PROJECT_PATH_ESCAPES_ROOT: ' + what); need(lettering_project.straight(p, r, self.root), 'LINK_REFUSED: ' + what); return r

    def page_ids(self): return sorted(self.config['pages'], key=lambda p: (self.config['pages'][p]['order'], p))

    def page_dir(self, page_id):
        need(page_id in self.config['pages'], 'PAGE_NOT_IN_PROJECT')
        return self.path(self.config['pages'][page_id]['workspace'], 'page workspace')

    # ---- sources -------------------------------------------------------------------------------------------
    def bound_source(self, ref, what):
        need(isinstance(ref, dict) and is_hash(ref.get('sha256')), 'SOURCE_BINDING_INVALID: ' + what)
        p = self.path(ref['path'], what); need(p.is_file(), 'SOURCE_MISSING: ' + what)
        actual = sha(p)
        return p, {'path': ref['path'], 'sha256': ref['sha256'], 'actual_sha256': actual, 'current': actual == ref['sha256']}

    def story(self):
        st = self.studio['story']; p, scene = self.bound_source(st['scene'], 'story scene'); _, plan_ref = self.bound_source(st['page_plan'], 'page plan')
        plan = read_json(self.path(st['page_plan']['path']))
        need(set(plan['pages']) <= set(self.config['pages']), 'PAGE_PLAN_UNKNOWN_PAGE')
        return {'title': st.get('title', ''), 'scene': scene, 'text': p.read_text(encoding='utf-8'), 'page_plan': plan_ref, 'pages': plan['pages'],
                'state': 'CURRENT' if scene['current'] and plan_ref['current'] else 'STALE_SOURCE_BINDING', 'versioned': self.story_versions()}

    # ---- versioned story sources (story.py) ------------------------------------------------------------
    def story_versions(self):
        """Read-only view of the HUMAN-confirmed story source, the proposals and the history (None if never used)."""
        from . import story as st_mod
        base = self.within(self.root / 'sources' / 'story', 'story area')
        if not (base / 'proposals').is_dir(): return None
        s = st_mod.Store(self.root); cur = s.current(); out = {'current': None, 'proposals': [], 'versions': [], 'events': s.events()}
        if cur: out['current'] = {'version_id': cur['version_id'], 'manifest': cur['version']['manifest'], 'confirmation': cur['version']['confirmation']}
        out['versions'] = [{'version_id': v['id'], 'confirmation': v['confirmation'], 'title': v['manifest']['project_title'], 'draft': [v['manifest']['draft_id'], v['manifest']['handoff_version']]} for v in s.appointed()]
        appointed = {v['confirmation']['proposal_id'] for v in s.appointed()}
        for pid in s.proposals():
            p = s.proposal(pid); d = st_mod.diff(cur['version'] if cur else None, p)
            out['proposals'].append({'proposal_id': pid, 'meta': p['meta'], 'manifest': p['manifest'], 'diff': d, 'consequences': self.story_consequences(p['manifest']),
                                     'state': 'APPOINTED' if cur and cur['version']['confirmation']['proposal_id'] == pid else ('APPOINTED_EARLIER' if pid in appointed else 'PROPOSED_NOT_APPOINTED')})
            if out['proposals'][-1]['state'] == 'PROPOSED_NOT_APPOINTED':
                try: st_mod.version_rule(cur, p['manifest'], pid)
                except st_mod.StoryError as ex: out['proposals'][-1]['state'] = 'NOT_APPOINTABLE'; out['proposals'][-1]['blocked'] = said(ex)
        return out

    def story_consequences(self, manifest):
        """What appointing `manifest` would mean for story-derived pages (nothing is changed by this read)."""
        from . import story as st_mod
        out = []
        for pid in self.page_ids():
            try: b = read_json(self.within(self.page_dir(pid) / 'DIALOGUE_BINDING.json', 'dialogue binding')); after = st_mod.page_currentness(b.get('story_source'), manifest, b['entries'], self.dialogue(pid)[0]) if b.get('story_source') else None
            except (ValueError, OSError, KeyError, TypeError, AttributeError): after = 'UNKNOWN_PAGE_NOT_READABLE'
            if after and after != 'NOT_FROM_STORY': out.append({'page': pid, 'currentness_after': after})
        return out

    def story_file(self, version_id, rel):
        from . import story as st_mod
        v = st_mod.Store(self.root).version(version_id) if version_id.startswith('V') else st_mod.Store(self.root).proposal(version_id)
        need(rel in v['files'] and rel.endswith('.md'), 'STORY_FILE_NOT_IN_SOURCE'); return v['files'][rel]

    _masters_memo = None

    def reading(self):
        """While held, masters() reads the library once and gives the same answer again (issue #65: the Inbox asked for it
        once per open request). Only for a pass that reads: nothing may change the library while it is held."""
        import contextlib
        @contextlib.contextmanager
        def held():
            outer = self._masters_memo; self._masters_memo = outer if outer is not None else {}
            try: yield self
            finally: self._masters_memo = outer
        return held()

    def masters(self):
        m = self._masters_memo
        if m is not None:
            if 'v' not in m: m['v'] = self._masters()
            return json.loads(json.dumps(m['v']))  # a copy each time: a caller cannot change what the next one reads
        return self._masters()

    def _masters(self):
        _, ref = self.bound_source(self.studio['masters'], 'masters catalog')
        cat = read_json(self.path(self.studio['masters']['path'])); out = []
        assigned = {m: [p for p in self.page_ids() if m in self.config['pages'][p].get('masters', [])] for m in cat['masters']}
        shared = {}
        for mid, m in cat['masters'].items():
            for a in m['assets']: shared.setdefault(a['sha256'], set()).add(mid)
        from . import library
        ruled = library.by_file(self)  # the HUMAN's rulings (a damaged chain refuses: no status is guessed)
        for mid, m in cat['masters'].items():
            assets = [dict(self.bound_source(a, f'master {mid} asset')[1], **{k: a[k] for k in ('role', 'label', 'status', 'authority', 'provenance') if k in a}, shared_with=sorted(shared[a['sha256']] - {mid})) for a in m['assets']]
            for a in assets:
                r = ruled.get((mid, a['sha256'], a.get('role') or '')) or {}
                st = r.get('status'); a['effective_status'] = library.STATUS_OF[st['ruling']] if st else (a.get('status') or 'CANDIDATE') if a.get('role') else None
                if st: a['ruling'] = {'n': st['n'], 'ruling': st['ruling'], 'by': 'HUMAN_DECISION', 'decision_request': st['decided']['decision_request'], 'note': st.get('note')}
                if r.get('style'): a['style_ruling'] = r['style']['ruling']
                if r.get('history'): a['rulings'] = r['history']
            for role in {a['role'] for a in assets if a.get('role')}:  # the slot: what the HUMAN selected or approved last, else what an import labelled
                mine = [a for a in assets if a.get('role') == role and a['effective_status'] in ('SELECTED', 'APPROVED')]
                pick = max((a for a in mine if a.get('ruling')), key=lambda a: a['ruling']['n'], default=None) or next((a for a in mine if (a.get('authority') or {}).get('by') == 'IMPORTED_LABEL'), None)
                if pick: pick['slot_current'] = True
            roles = sorted({(a['role'], a.get('effective_status') or 'CANDIDATE') for a in assets if a.get('role')})
            issues = [f"{a.get('role')} {a.get('status')} has no source: it is not an imported label" for a in assets if a.get('status') in ('SELECTED', 'APPROVED') and not (a.get('authority') or {}).get('by') == 'IMPORTED_LABEL'] \
                + [f"{a.get('role')} has the unknown status {a.get('status')}" for a in assets if a.get('status') not in (None, 'CANDIDATE', 'SELECTED', 'APPROVED')]
            out.append({'id': mid, 'name': m['name'], 'kind': m.get('kind', 'CHARACTER'), **({'members': m['members']} if m.get('members') else {}), 'role': m.get('role', ''), 'description': m.get('description', ''), 'assets': assets,
                        'roles': [{'role': r, 'status': s, 'files': sum(1 for a in assets if (a.get('role'), a.get('effective_status') or 'CANDIDATE') == (r, s))} for r, s in roles], **({'issues': issues} if issues else {}),
                        'related_sources': library.related(self, mid), 'assigned_pages': assigned[mid], 'state': 'CURRENT' if all(a['current'] for a in assets) else 'STALE_ASSET'})
        for p in self.page_ids():
            for m in self.config['pages'][p].get('masters', []): need(m in cat['masters'], 'PAGE_ASSIGNS_UNKNOWN_MASTER: ' + p)
        return {'catalog': ref, 'masters': out}

    def current_source(self, page_id):
        """The artwork binding of the page's CURRENT draft head (the initial artwork until a draft exists)."""
        d = self.page_dir(page_id); hp = self.within(d / 'draft' / 'head.json', 'head')
        s = self._snapshot(d, read_json(hp)['hash']) if hp.is_file() else read_json(self.within(d / 'INITIAL_STATE.json', 'initial state'))
        return s['registration']['source']

    def page_sources(self, page_id):
        """Every artwork path this page has ever been bound to (initial plus each recorded artwork replacement)."""
        out = {read_json(self.within(self.page_dir(page_id) / 'INITIAL_STATE.json', 'initial state'))['registration']['source']['path'], self.current_source(page_id)['path']}
        for ev in self.history(page_id):
            q = ev.get('operation')
            if isinstance(q, dict) and q.get('operation') == 'REPLACE_ARTWORK': out |= {q['source']['path'], q['previous_source']['path']}
        return out

    # ---- pages / revisions ---------------------------------------------------------------------------------
    def _snapshot(self, d, h):
        need(is_hash(h), 'REVISION_HASH_INVALID'); p = self.within(d / 'draft' / 'snapshots' / f'{h}.json', 'snapshot'); need(p.is_file(), 'REVISION_NOT_FOUND')
        s = read_json(p); need(digest(s) == h, 'REVISION_SNAPSHOT_CORRUPT'); return s

    def dialogue(self, page_id):
        """(the lines the page's draft holds now, whether they were revised since the page was made). DIALOGUE_BINDING.json
        keeps what the page was made with and is never rewritten."""
        d = self.page_dir(page_id); line = lambda s: [{'entry_id': b['id'], 'panel': int(b['panel'][1:]), 'reading_order': b['order'], 'speaker': b['speaker'], 'text': b['text']} for b in s['balloons']]
        first = line(read_json(self.within(d / 'INITIAL_STATE.json', 'initial state'))); hp = self.within(d / 'draft' / 'head.json', 'head')
        now = line(self._snapshot(d, read_json(hp)['hash'])) if hp.is_file() else first; return now, now != first

    def page(self, page_id):
        """One page. A preview that is being moved into place at this moment is looked at again, not called damaged."""
        d = self.page_dir(page_id) / 'exports'
        def stamp():
            try: return d.stat().st_mtime_ns
            except OSError: return None
        seen = set()
        for i in range(5):
            at = stamp(); seen |= self._hashes(d)
            try: r = self._page(page_id)
            except (WorkspaceError, OSError):
                if i == 4 or (stamp() == at and not self._saving(d)): raise
                r = None
            seen |= self._hashes(d); listed = {x['state_hash'] for x in (r['saved_revisions'] + r['incomplete_previews'] if r else [])}
            if r and (i == 4 or listed and seen <= listed and all(x['verified'] for x in r['saved_revisions']) and not r['incomplete_previews'] or stamp() == at and not self._saving(d)): return r
            time.sleep(.12)

    def _hashes(self, d):
        try: return set(export_store.hashes(d))
        except OSError: return set()

    def _saving(self, d):
        """Is a preview being moved into place right now? (A leftover of an old crash is not.)"""
        try: return any(time.time() - (d / n).stat().st_mtime < 30 for n in export_store.unfinished(d))
        except OSError: return True

    def _page(self, page_id):
        d = self.page_dir(page_id); rec = self.config['pages'][page_id]
        initial = read_json(self.within(d / 'INITIAL_STATE.json', 'initial state')); src = self.current_source(page_id)
        hp = self.within(d / 'draft' / 'head.json', 'head'); head = read_json(hp) if hp.is_file() else None
        history = self.history(page_id)
        revisions = []
        for i, ev in enumerate(history):
            revisions.append({'n': i + 1, 'operation': ev.get('operation', {}).get('operation') if isinstance(ev.get('operation'), dict) else ev.get('operation'),
                              'actor': ev.get('actor') or (ev.get('provenance') or {}).get('actor'), 'base_hash': ev['base_hash'], 'new_hash': ev['new_hash'], 'timestamp': ev.get('timestamp')})
        found = export_store.hashes(d / 'exports'); whole = [h for h in found if export_store.receipt(export_store.locate(d / 'exports', h)) is not None]
        saved = sorted((self.saved_revision(page_id, h, brief=True) for h in whole), key=lambda r: r['head_revision'] if type(r.get('head_revision')) is int else -1)
        incomplete = [{'state_hash': h, 'problem': 'INCOMPLETE_PREVIEW: an interrupted save left only part of this preview. It does not count. Your draft is safe; save a preview again if you need this one.'} for h in found if h not in whole]
        art = self.path(src['path'], 'page artwork')
        bound = read_json(self.within(d / 'DIALOGUE_BINDING.json', 'dialogue binding')); b = bound.get('story_source')
        story_state = 'NOT_FROM_STORY'
        if b:
            from . import story as st_mod
            cur = st_mod.Store(self.root).current() if (self.root / 'sources/story/proposals').is_dir() else None
            story_state = st_mod.page_currentness(b, cur['version']['manifest'] if cur else None, bound['entries'], self.dialogue(page_id)[0])
        return {'id': page_id, 'title': rec['title'], 'order': rec['order'], 'masters': rec.get('masters', []), 'story_beat': rec.get('story_beat'),
                'artwork': {'path': src['path'], 'sha256': src['sha256'], 'current': art.is_file() and sha(art) == src['sha256'], 'replaced': src != initial['registration']['source'],
                            'initial': initial['registration']['source']},
                'lettering': {'state': 'NOT_STARTED' if head is None else 'WORKING', 'head': head, 'revisions': revisions, 'balloons': len(initial['balloons'])},
                'saved_revisions': saved, 'incomplete_previews': incomplete, 'unfinished_saves': export_store.unfinished(d / 'exports'), 'review_state': 'WORKING', 'story_source': {'state': story_state, 'version_id': (b or {}).get('version_id')}, 'script': self._script(page_id),
                'script_source': self._script_source(page_id, bound.get('source_document'))}

    def _script(self, page_id):
        from . import documents
        return documents.page_state(self.root, page_id) if (self.page_dir(page_id) / 'SCRIPT_LINK.json').is_file() else {'state': 'NOT_LINKED'}

    def _script_source(self, page_id, src):
        """For a page made from a scene script: which of its lines, as they are now, are not lines of that script version."""
        if not src: return None
        from . import authoring
        out = {k: src.get(k) for k in ('document', 'version_id', 'label')}
        try: return dict(out, not_in_script=authoring.not_in_script(self.root, src['document'], src['version_id'], self.dialogue(page_id)[0]))
        except (ValueError, OSError, KeyError, TypeError, AttributeError) as ex: return dict(out, not_in_script=None, problem=said(ex)[:200])

    def history(self, page_id):
        self.within(self.page_dir(page_id) / 'draft' / 'history.jsonl', 'history')
        return draft_store.history(self.page_dir(page_id) / 'draft')

    def saved_revision(self, page_id, h, brief=False):
        """A saved revision = a lettering export (checkpoint). CONSISTENCY checks: receipt, snapshot, scene, files, draft
        history and artwork must all agree on the same revision. This detects damaged, partial or mismatched exports; it is
        not a cryptographic tamper proof (someone who rewrites the files and the receipt together is not detected)."""
        d = self.page_dir(page_id); need(is_hash(h), 'REVISION_HASH_INVALID'); out = self.within(export_store.locate(d / 'exports', h), 'export')
        need(out.is_dir() and (out / 'RECEIPT.json').is_file(), 'SAVED_REVISION_NOT_FOUND'); rc = export_store.receipt(out); checks = []
        need(rc is not None, 'SAVED_PREVIEW_INCOMPLETE: an interrupted save left only part of this preview. Your draft is safe; save a preview again.')
        def check(name, ok): checks.append({'check': name, 'ok': bool(ok)})
        check('receipt state hash equals export id', rc.get('state_hash') == h)
        snap = None
        try: snap = self._snapshot(d, h); check('snapshot exists and its canonical digest equals the revision hash', True)
        except WorkspaceError: check('snapshot exists and its canonical digest equals the revision hash', False)
        files = rc.get('files') if isinstance(rc.get('files'), dict) else {}
        for name in REQUIRED_EXPORT_FILES: check(f'receipt lists {name}', name in files)
        seen = {}
        for name, want in sorted(files.items()):
            ok = isinstance(name, str) and bool(FILE_NAME.match(name)) and isinstance(want, str)
            f = self.within(out / name, 'export file') if ok else None
            check(f'{name if ok else "(invalid file name)"} sha256 matches receipt', ok and f.is_file() and seen.setdefault(name, sha(f)).lower() == want.lower())
        hist = self.history(page_id); rv = rc.get('head_revision')
        if type(rv) is int and rv == 0: in_hist = digest(read_json(self.within(d / 'INITIAL_STATE.json', 'initial state'))) == h
        else: in_hist = type(rv) is int and 1 <= rv <= len(hist) and hist[rv - 1].get('new_hash') == h
        check('the draft history records this state at this revision number', in_hist)
        sp = self.within(out / 'scene.json', 'scene'); scene = {}
        try: scene = read_json(sp) if sp.is_file() else {}
        except ValueError: pass
        if not isinstance(scene, dict): scene = {}
        check('scene state hash equals revision hash', scene.get('state_hash') == h)
        if snap is not None:
            art = self.within(self.path(snap['registration']['source']['path'], 'artwork'), 'artwork')
            check('artwork bytes still match the revision source binding', art.is_file() and sha(art) == snap['registration']['source']['sha256'] == rc.get('source_sha256'))
        check('every image file is complete', export_store.complete(out, h, seen) is not None)
        verified = all(c['ok'] for c in checks)
        r = {'state_hash': h, 'head_revision': rc.get('head_revision'), 'status': rc.get('status'), 'verified': verified}
        if brief: return r
        r.update({'checks': checks, 'receipt': rc, 'source': snap and snap['registration']['source'], 'balloons': snap and [{'id': b['id'], 'text': b['text'], 'speaker': b.get('speaker')} for b in snap['balloons']],
                  'findings': scene.get('findings', []), 'hard_findings': scene.get('hard_findings'), 'warnings': scene.get('warnings'), 'scene_status': scene.get('status'),
                  'files': {n: f'/page/{page_id}/export/{h}/{n}' for n in ('REVIEW.png', 'lettering.svg') if verified},
                  'review_state': 'WORKING',  # a saved revision is never itself a decision (see approvals.py)
                  'codex_handoff_draft': {'schema': 'SANDWICH_CODEX_HANDOFF_DRAFT/v0.1-INERT', 'status': 'INERT_NOT_SENT', 'project_id': self.config['project_id'], 'page': page_id,
                                          'revision_state_hash': h, 'note': 'Representation only. Sandwich Studio does not send this to Codex.'}})
        return r

    def export_file(self, page_id, h, name):
        need(is_hash(h) and name in ('REVIEW.png', 'lettering.svg', 'COMPOSITE_400DPI.png', 'LETTERING_400DPI.png'), 'EXPORT_FILE_NOT_ALLOWED')
        d = export_store.locate(self.page_dir(page_id) / 'exports', h); need(export_store.complete(d, h) is not None, 'EXPORT_FILE_NOT_FOUND: this preview is not complete'); p = self.within(d / name, 'export file'); need(p.is_file(), 'EXPORT_FILE_NOT_FOUND'); return p

    def asset_file(self, rel):
        """Serve only files the project explicitly references (page artwork and master assets), and the content-addressed
        images of assets/creative, assets/art and assets/compositions (the Creative Archive shows them) whose bytes are
        still their name."""
        m = re.fullmatch(r'assets/(creative|art|compositions)/([0-9A-F]{64})\.(png|jpg|jpeg)', rel or '')
        if m:
            p = self.within(self.path(rel, 'asset'), 'asset'); need(p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest().upper() == m.group(2), 'ASSET_MISSING_OR_CHANGED'); return p
        allowed = set()
        for p in self.page_ids():
            try: allowed |= self.page_sources(p)
            except (ValueError, OSError, KeyError, TypeError): pass  # a damaged page serves nothing and hides nothing
        cat = read_json(self.path(self.studio['masters']['path']))
        allowed |= {a['path'] for m in cat['masters'].values() for a in m['assets']}
        need(rel in allowed, 'ASSET_NOT_REFERENCED_BY_PROJECT'); p = self.within(self.path(rel, 'asset'), 'asset'); need(p.is_file(), 'ASSET_MISSING'); return p

    def summary(self):
        pages = []
        for p in self.page_ids():
            try: pg = self.page(p)
            except (ValueError, OSError, KeyError, TypeError, AttributeError) as ex:  # one damaged page never hides the others
                rec = self.config['pages'][p]; pages.append({'id': p, 'title': rec['title'], 'order': rec['order'], 'artwork': {'path': None, 'sha256': None, 'current': False, 'replaced': False, 'initial': None}, 'review_state': 'PAGE_NOT_READABLE', 'lettering_state': 'PAGE_NOT_READABLE', 'head_revision': None, 'saved': 0, 'incomplete_previews': 0,
                              'story_source': {'state': 'UNKNOWN', 'version_id': None}, 'problem': said(ex)[:300]}); continue
            pages.append({'id': pg['id'], 'title': pg['title'], 'order': pg['order'], 'artwork': pg['artwork'], 'review_state': pg['review_state'],
                          'lettering_state': pg['lettering']['state'], 'head_revision': (pg['lettering']['head'] or {}).get('revision'), 'saved': sum(r['verified'] for r in pg['saved_revisions']), 'incomplete_previews': len(pg['incomplete_previews']), 'story_source': pg['story_source'], 'script': pg['script'], 'script_source': pg['script_source']})
        return {'project_id': self.config['project_id'], 'display_name': self.studio['display_name'], 'config_schema': self.config['schema'], 'studio_schema': self.studio['schema'],
                'directories': self.studio['directories'], 'pages': pages}
