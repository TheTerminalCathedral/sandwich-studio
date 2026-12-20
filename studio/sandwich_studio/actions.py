"""The one action layer for agents: every creator operation the Studio offers, under a stable name.

`catalog()` describes the operations; `execute()` runs one against the same validators and writers the Studio uses.
When a Studio is open on the project the agent command hands the request to that Studio (one writer); otherwise it
runs here under the project's writer lock. HUMAN decisions are not operations: an agent can only file a decision
request (decisions.py), which the HUMAN answers in the browser. Nothing here runs a shell or reaches files other than
the project, the program's own guides and the input files an operation names.

Every operation that changes something needs `instruction`: the words of the HUMAN the agent acts on. They are recorded
as the agent's claim, not as proof. Such operations are journalled (STARTED, then DONE or FAILED) in a hash-chained
append-only file; a repeated `request_id` returns the first receipt instead of doing the work twice."""
import hashlib, hmac, http.client, json, os, re, subprocess, sys, time
from pathlib import Path
from sandwich_lettering.english import said
from sandwich_lettering import draft_store, export_store, safe_files
from . import workspace as ws, review
from .version import VERSION

READ, PREVIEW, EDIT, IMPORT, RUN, REQUEST, UPGRADE = 'READ', 'PREVIEW', 'EDIT_DRAFT', 'IMPORT_SOURCE', 'RUN_WORK_ORDER', 'REQUEST_HUMAN_DECISION', 'UPGRADE_SOFTWARE'
AUTHORITY = {READ: 'none', PREVIEW: 'none (nothing is saved as a revision)', EDIT: 'a HUMAN instruction in the conversation; reversible; never an approval', IMPORT: 'a HUMAN instruction in the conversation',
             RUN: 'a HUMAN instruction; start also needs a HUMAN-authorized work order', REQUEST: 'none to ask; only the HUMAN can answer, in the Studio', UPGRADE: 'a HUMAN yes in the conversation for this exact version'}
RECOVERY = {EDIT: 'lettering.undo returns to the previous revision; nothing is deleted', IMPORT: 'imported files are content-addressed and never overwritten; tell the HUMAN if it was a mistake',
            RUN: 'the HUMAN can reject the work order', UPGRADE: 'upgrade rollback / restore (UPGRADE.md)'}
MAX_INSTRUCTION = 500
SLOW_READS = ('upgrade.preflight', 'upgrade.verify', 'doctor.run')
PATHS = ('file', 'package', 'result', 'art_file', 'old', 'snapshot', 'generated')  # arguments that name something outside the request itself


def proof(token, nonce, project_id): return hmac.new(token.encode(), f'{nonce}|{project_id}'.encode(), 'sha256').hexdigest()
OPS = {}
COMPONENTS = ('position', 'width', 'tail_tip', 'tail_attachment', 'body_scale'); CHOICES = {'to': ('FRONT', 'BACK', 'FORWARD', 'BACKWARD'), 'style': ('REGULAR', 'BOLD', 'ITALIC', 'BOLD_ITALIC')}


class ActionError(ValueError):
    pass


def need(ok, code):
    if not ok: raise ActionError(code)


def op(name, cls, help, ui=None, /, **args):
    """args: name='text*' required, 'text' optional; kinds: text, int, num, bool."""
    def deco(fn): OPS[name] = {'fn': fn, 'class': cls, 'help': help, 'ui': ui or [], 'args': args}; return fn
    return deco


def catalog():
    out = {}
    for n, o in sorted(OPS.items()):
        mut = o['class'] not in (READ, PREVIEW)
        out[n] = {'does': o['help'], 'class': o['class'], 'authority': AUTHORITY[o['class']], 'arguments': {**{k: v.rstrip('*') + (' (required)' if v.endswith('*') else ' (optional)') + (': ' + ', '.join(choices(n, k)) if choices(n, k) else ': ' + ', '.join(COMPONENTS) if k == 'component' else '') for k, v in o['args'].items()},
                  **({'instruction': 'text (required): the HUMAN\'s own words', 'request_id': 'text (optional): repeat safely after a lost answer'} if mut else {})},
                  'changes_something': mut, 'recovery': RECOVERY.get(o['class']), 'same_as_in_the_studio': o['ui']}
    return {'version': VERSION, 'operations': out, 'human_decisions': 'An agent can only ask: decision.request. Kinds and bindings: decision.kinds.', 'errors': 'One code, then an explanation. A stale or refused operation is reported to the HUMAN, not retried with a wider scope.'}


def choices(name, k): return ('NORMAL', 'JAGGED', 'WHISPER', 'CAPTION') if name == 'lettering.balloon_style' and k == 'style' else CHOICES.get(k)


def coerce(name, given):
    spec = OPS[name]['args']; out = {}; extra = set(given) - set(spec) - {'instruction', 'request_id'}; need(not extra, 'ARGUMENT_UNKNOWN: ' + ', '.join(sorted(extra)))
    for k, t in spec.items():
        kind = t.rstrip('*')
        if given.get(k) is None: need(not t.endswith('*'), 'ARGUMENT_MISSING: ' + k); continue
        need(given[k] != '', 'ARGUMENT_EMPTY: ' + k + ' (leave it out instead)')
        v = given[k]
        try:
            if kind == 'int': need(not isinstance(v, (bool, float)), 'x'); v = int(v)
            elif kind == 'num': v = float(v); need(-100000 < v < 100000, 'x')
            elif kind == 'bool': v = {'true': True, 'false': False}[str(v).lower()]
            else: need(isinstance(v, str) and len(v) <= 2000 and all(c.isprintable() or c == '\n' for c in v), 'x')
            if choices(name, k): v = v.upper(); need(v in choices(name, k), 'x')
            if k == 'component': v = v.lower(); need(v in COMPONENTS, 'x')
        except (ValueError, KeyError): raise ActionError(f'ARGUMENT_INVALID: {k} must be ' + (' or '.join(choices(name, k) if choices(name, k) else COMPONENTS if k == 'component' else [kind + ' (printable)' if kind == 'text' else kind])))
        out[k] = v
    return out


class Context:
    """What an operation may use. In a Studio: its workspace and its editor. In a one-off command: a fresh workspace."""
    def __init__(self, w, A, node=None, studio=None): self.w, self.A, self.node, self.studio, self.instruction, self.connection = w, A, node, studio, None, None

    def reload(self):
        from . import approvals
        self.w = ws.Workspace(self.w.root); self.A = approvals.Approvals(self.w)
        if self.studio: self.studio.adopt(self.w, self.A)

    def lettering(self, page, q):
        """One command in the lettering core: in the open editor of this Studio, or in a one-off process."""
        from sandwich_lettering.project import place
        self.w.page_dir(page); q = dict(q, instruction=self.instruction, binding=place(self.w.root, self.w.config['project_id']))
        if self.studio:
            r = self.studio.editor_agent(page, q)
            if r is not None: return r
        cmd = [sys.executable, '-m', 'sandwich_lettering.agent_ops', '--project', str(self.w.root), '--page', page] + (['--node', self.node] if self.node else [])
        env = dict(os.environ, PYTHONIOENCODING='utf-8'); env.pop('SANDWICH_STUDIO_PROJECT', None)
        try: r = subprocess.run(cmd, cwd=str(ws.PRODUCT_ROOT), env=env, input=json.dumps(q).encode(), capture_output=True, timeout=240)
        except subprocess.TimeoutExpired: raise ActionError('LETTERING_TIMEOUT: look at lettering.show before trying again')
        if r.returncode: raise ActionError((r.stderr.decode('utf-8', 'replace').strip().splitlines() or ['LETTERING_FAILED'])[-1].removeprefix('lettering: ')[:400])
        return json.loads(r.stdout.decode('utf-8').strip().splitlines()[-1])

    def rel(self, p): return Path(p).relative_to(self.w.root).as_posix()


# ---- journal ----------------------------------------------------------------------------------------------------------
def journal_path(w): return w.within(w.path('reviews', 'reviews') / 'agent-actions' / 'journal.jsonl', 'agent journal')


def journal(w):
    p = journal_path(w); out, prev = [], None
    for line in draft_store.lines(p):
        e = dict(line); h = e.pop('hash'); need(e['previous'] == prev and ws.digest(e) == h, 'AGENT_JOURNAL_CHAIN_BROKEN'); e['hash'] = prev = h; out.append(e)
    return out


def log(w, **body):
    from .work_orders import locked
    p = journal_path(w); p.parent.mkdir(parents=True, exist_ok=True)
    with locked(p.parent / 'LOCK'):
        evs = journal(w); e = {'n': len(evs) + 1, 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'previous': evs[-1]['hash'] if evs else None, **body}; e['hash'] = ws.digest(e)
        draft_store.append(p, ws.canonical(e))  # a torn last line (power loss) was never a record
    return e


def plain_path(v, k):
    """One ordinary local path: no network or device place, no stream, no name that Windows changes."""
    need('\n' not in v and '\0' not in v, 'PATH_REFUSED: ' + k); a = os.path.abspath(v); need(not a.startswith(('\\\\', '//')), 'PATH_REFUSED: ' + k); drive, rest = os.path.splitdrive(a)
    raw = re.split(r'[\\/]', os.path.splitdrive(v)[1]); parts = re.split(r'[\\/]', rest)
    for x in [x for x in raw + parts if x not in ('', '.', '..')]: need(':' not in x and x == x.rstrip(' .') and not re.match(r'(?i)^(con|prn|aux|nul|com[0-9]|lpt[0-9]|conin\$|conout\$)(\.|$)', x), 'PATH_REFUSED: ' + k)
    if os.name == 'nt' and os.path.realpath(drive + '\\').startswith('\\\\'): raise ActionError('PATH_REFUSED: ' + k + ' is on a network drive')
    return Path(a)


def inside(p, base):
    """The parts of p below base (the same folder may be spelled in another way, such as a short name), or None."""
    if p.is_relative_to(base): return p.relative_to(base).parts or None
    for a in p.parents:  # another spelling of base itself: the links below it are still checked by the caller
        try:
            if a != a.parent and os.path.samefile(a, base): return p.relative_to(a).parts or None
        except OSError: continue
    real, rb = os.path.realpath(p), os.path.realpath(base)  # the caller has refused network and device places; links below base are checked there
    return Path(real).relative_to(rb).parts or None if not real.startswith('\\\\') and Path(real).is_relative_to(rb) else None


def confine(w, name, a):
    """Input files come from the project folder or the folder that holds it; a result only from the project folder.
    Nothing is read through links, from network places, or from another project."""
    for k in PATHS:
        if k not in a: continue
        v = a[k]; p = plain_path(v if os.path.isabs(v) else str(w.root / v), k); base = w.root if k == 'result' else w.root.parent
        if k == 'old' and p.parent == ws.PRODUCT_ROOT.parent: base = ws.PRODUCT_ROOT.parent
        rel = inside(p, base); need(rel is not None, f'PATH_OUTSIDE: {k} must be in ' + ('the project folder' if k == 'result' else 'the project folder or the folder that holds it'))
        real = os.path.realpath(p); need(Path(real).is_relative_to(os.path.realpath(base)), 'LINK_REFUSED: ' + k)
        q = base
        for part in rel:
            q = q / part; need(not (q.is_symlink() or (hasattr(q, 'is_junction') and q.is_junction())), 'LINK_REFUSED: ' + k)
            need(k == 'snapshot' or not q.is_dir() or os.path.samefile(q, w.root) or not (q / 'sandwich-project.json').is_file(), 'PATH_IN_ANOTHER_PROJECT: ' + k)
        if p.is_file(): need(p.stat().st_nlink == 1, 'LINK_REFUSED: ' + k)
        if p.is_dir() and k in ('package', 'result'):
            n = 0
            for dp, ds, fs in os.walk(p):
                for x in ds + fs:
                    f = Path(dp) / x; n += 1; need(n <= 2000, 'TOO_MANY_FILES: ' + k); need(not (f.is_symlink() or (hasattr(f, 'is_junction') and f.is_junction())) and (f.is_dir() or f.stat().st_nlink == 1), 'LINK_REFUSED: ' + k)
        a[k] = str(p)


def execute(ctx, name, given, project_id):
    """Run one operation. Raises ActionError (or a product error) with a code; returns a receipt."""
    need(name in OPS, 'OPERATION_UNKNOWN: see "agent list"'); need(isinstance(given, dict), 'ARGUMENTS_INVALID'); o = OPS[name]; need(project_id == ctx.w.config['project_id'], f"PROJECT_ID_MISMATCH: this project is {ctx.w.config['project_id']}")
    a = coerce(name, given); confine(ctx.w, name, a); mut = o['class'] not in (READ, PREVIEW); ins = given.get('instruction'); rid = given.get('request_id')
    need(ins is None or (isinstance(ins, str) and 0 < len(ins.strip()) <= MAX_INSTRUCTION and all(c.isprintable() for c in ins)), 'INSTRUCTION_INVALID: one line, up to 500 characters')
    need(rid is None or (isinstance(rid, str) and re.match(r'^[A-Za-z0-9_-]{4,64}$', rid) is not None), 'REQUEST_ID_INVALID')
    from . import project_init
    if name not in SLOW_READS and (ctx.w.root / 'cache' / project_init.COMMIT).exists():  # an interrupted change is finished before anything looks or builds on it
        try: project_init.settle(ctx.w.root); ctx.reload()
        except ValueError:
            if mut: raise
    if not mut: ctx.instruction = None; return {'ok': True, 'operation': name, 'project_id': project_id, 'result': o['fn'](ctx, **a)}
    need(ins is not None, 'INSTRUCTION_REQUIRED: pass instruction="<the words of the HUMAN>"; do not change anything the HUMAN did not ask for')
    key = ws.digest({'operation': name, 'args': a})
    if rid:
        prior = [e for e in journal(ctx.w) if e.get('request_id') == rid]
        if prior:
            need(all(e['request'] == key for e in prior), 'REQUEST_ID_REUSED_FOR_ANOTHER_REQUEST'); done = [e for e in prior if e['state'] == 'DONE']
            if done: return dict(done[-1]['receipt'], repeated=True)
            need(prior[-1]['state'] == 'FAILED', 'OUTCOME_UNKNOWN: an earlier attempt did not finish; look at the current state (page.show, project.status) before trying again with a new request_id')
    common = {'operation': name, 'class': o['class'], 'actor': 'AGENT', 'claimed_human_instruction': ins.strip(), 'instruction_verified': False, 'request_id': rid, 'request': key, 'args': {k: Path(v).name if k in PATHS else v for k, v in a.items()}, 'project_id': project_id, **({'connection': ctx.connection} if ctx.connection else {})}
    log(ctx.w, state='STARTED', **common); ctx.instruction = ins.strip()
    try: r = o['fn'](ctx, **a)
    except Exception as ex: log(ctx.w, state='FAILED', **common, error=said(ex)[:300]); raise
    receipt = {'ok': True, 'operation': name, 'project_id': project_id, 'result': json.loads(json.dumps(r, default=str))}; e = log(ctx.w, state='DONE', **common, receipt=receipt)
    return dict(receipt, journal={'n': e['n'], 'hash': e['hash']})


# ---- project, guides, diagnostics ----------------------------------------------------------------------------------------
def language(w): return (w.studio.get('content_language') or 'en')


@op('handoff.prepare', READ, 'What a context handoff for a new Layer 1 conversation would contain (file names and sizes, what is left out). It writes nothing; the HUMAN creates the package in the Studio.', ['Continue with new AI chats'], story_text='bool', documents='bool', previews='bool')
def _handoff_prepare(c, story_text=None, documents=None, previews=None):
    from . import handoff
    p = handoff.preview(c.w.root, {'story_text': story_text is True, 'documents': documents is True, 'previews': previews is True})
    files = {n: (len(v.encode('utf-8')) if isinstance(v, str) else v) for n, v in p['files'].items()}
    return {'files': files, 'bytes': p.get('bytes'), 'excluded': p.get('excluded'), 'next': 'Ask the HUMAN to press "Continue with new AI chats" in the Studio, look at the package and create it. You do not create or send it.'}


def _history_status(c):
    from . import history
    try: return history.status(c.w.root)
    except Exception as ex: return {'ok': False, 'problem': 'HISTORY_STORE_UNREADABLE: ' + (said(ex) or type(ex).__name__)[:200]}  # the status never fails because of history


@op('project.status', READ, 'Where this project stands and what is waiting: pages, drafts, decisions, work orders, editor, next steps.', ['Start', 'Pages list', 'header'])
def _status(c):
    from . import decisions, project_init, work_orders
    s = c.w.summary(); pages = []
    for p in s['pages']:
        try: b = c.A.brief(p['id'])
        except Exception as ex: b = {'error': said(ex)[:120]}
        h = [] if p.get('problem') else c.w.history(p['id']); last = h[-1].get('timestamp') if h else None
        pages.append({'id': p['id'], 'title': p['title'], 'state': b.get('review_state'), 'draft_revision': p['head_revision'], 'saved_previews': p['saved'], 'newer_draft_than_selected': b.get('newer_working_version'), 'last_edit_utc': last, 'story_source': p['story_source']['state'], 'artwork_current': p['artwork']['current'], **({'incomplete_previews': p['incomplete_previews']} if p.get('incomplete_previews') else {}), **({'problem': p['problem']} if p.get('problem') else {}), **({'error': b['error']} if 'error' in b else {})})
    last = max((p for p in pages if p['last_edit_utc']), key=lambda p: p['last_edit_utc'], default=None); dec = decisions.Decisions(c.w, c.A).list(); sv = c.w.story_versions()
    orders = [{'id': x['order']['id'], 'operation': x['order']['operation'], 'page': x['order']['scope']['page'], 'state': x['state'], 'current': x['currentness']['current']} for x in work_orders.Orders(c.w).list()['work_orders']]
    return {'studio_version': VERSION, 'project_id': c.w.config['project_id'], 'name': c.w.studio['display_name'], 'content_language': language(c.w), 'pages': pages, 'last_worked_on': last and {'page': last['id'], 'revision': last['draft_revision']},
            'story_appointed': bool(sv and sv['current']), 'story_proposals_waiting': sum(p['state'] == 'PROPOSED_NOT_APPOINTED' for p in (sv or {}).get('proposals', [])), 'masters': len(c.w.masters()['masters']), 'work_orders': orders, 'history': _history_status(c), 'creative_archive': _archive_status(c),
            'refused_changes': project_init.refused(c.w.root), 'character_catalog_as_committed': c.w.masters()['catalog']['current'], 'decisions_waiting_for_the_human': [{'id': d['request']['id'], 'question': d['request']['question'], 'about': d['request']['facts']} for d in dec if d['state'] == 'OPEN'], 'studio_open': bool(c.studio), 'editor': c.studio.editor_status() if c.studio else {'state': 'EDITOR_STOPPED'},
            'next_authorized_work_orders': [x['id'] for x in orders if x['state'] == 'AUTHORIZED' and x['current']]}


def _archive_status(c):
    from . import archive
    try: es = archive.entries(c.w); return {'automatic': archive.automatic(c.w, es), 'kept_entries': sum(e['action'] == 'KEEP' for e in es), 'guide': 'docs/CREATIVE-DEVELOPMENT.md'}
    except Exception as ex: return {'problem': said(ex)[:160]}  # a damaged archive never stops status


@op('project.set_language', EDIT, 'Set the content language of this project (a tag such as en, fr, pt-BR) for results people read.', language='text*')
def _lang(c, language):
    from . import project_init
    need(re.match(r'^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$', language) is not None, 'LANGUAGE_TAG_INVALID'); project_init.settle(c.w.root)
    w = ws.Workspace(c.w.root); w.studio['content_language'] = language; project_init.save_config(w.root, w.config)  # a copy of its own: what the Studio shows changes only with the saved project
    try: c.reload()
    except (OSError, ValueError): c.w.studio['content_language'] = language  # saved; the project just cannot be read again at this moment
    return {'content_language': c.w.studio['content_language']}


@op('guide.list', READ, 'The product guides.', ['Start: Guides'])
def _guides(c):
    from .server import DOCS
    return sorted(DOCS)


@op('guide.read', READ, 'Read one product guide.', ['Start: a guide'], name='text*')
def _guide(c, name):
    from .server import DOCS
    need(name in DOCS, 'GUIDE_UNKNOWN'); return (ws.PRODUCT_ROOT / name).read_text(encoding='utf-8')


@op('doctor.run', READ, 'Check the installation and this project.', ['start window: doctor'])
def _doctor(c):
    from . import doctor
    return doctor.run(str(c.w.root))


@op('studio.version', READ, 'Name and verify the installed program.', ['Start: version'])
def _version(c):
    from .version import identity
    return identity(ws.PRODUCT_ROOT)


@op('agent.journal', READ, 'What agents did in this project (append-only, hash-chained).')
def _journal(c): return [{k: e.get(k) for k in ('n', 'at', 'operation', 'state', 'claimed_human_instruction', 'error')} for e in journal(c.w)][-100:]


# ---- pages, previews ------------------------------------------------------------------------------------------------------
@op('page.list', READ, 'The pages.', ['Pages list'])
def _pages(c): return c.w.summary()['pages']


@op('page.show', READ, 'One page: artwork, draft, saved revisions, decisions.', ['Pages: a page', 'Refresh', 'Page review & decisions'], page='text*')
def _page(c, page):
    p = c.w.page(page); p['lettering']['revisions'] = p['lettering']['revisions'][-30:]
    return dict(p, selected=c.A.status(page), final=c.A.final_status(page))


@op('page.history', READ, 'All revisions and decisions of a page.', ['Revision history', 'Decision history'], page='text*')
def _hist(c, page): return {'revisions': c.w.page(page)['lettering']['revisions'], 'selected': c.A.history(page), 'final': c.A.final_history(page)}


@op('page.preview', READ, 'Image files to look at: artwork, the latest saved preview, SELECTED, FINAL (paths inside the project).', ['Artwork', 'Review preview', 'review version preview'], page='text*')
def _preview(c, page):
    p = c.w.page(page); h = p['lettering']['head']; out = {'artwork': p['artwork']['path'], 'initial_artwork': p['artwork']['initial']['path'], 'draft_revision': h and h['revision'], 'saved': []}
    for r in [r for r in p['saved_revisions'] if r['verified']]:  # only whole, committed previews
        d = c.rel(export_store.locate(c.w.page_dir(page) / 'exports', r['state_hash'])); out['saved'].append({'revision': r['head_revision'], 'state_hash': r['state_hash'], 'verified': r['verified'], 'is_current_draft': bool(h) and h['hash'] == r['state_hash'] and h['revision'] == r['head_revision'], 'review_image': d + '/REVIEW.png', 'composite': d + '/COMPOSITE_400DPI.png', 'svg': d + '/lettering.svg'})
    if p['incomplete_previews']: out['incomplete_previews'] = p['incomplete_previews']
    for k in ('selected', 'final'):
        f = c.w.root / k / f'{page}.png'
        if f.is_file(): out[k] = c.rel(f)
    if not any(s['is_current_draft'] for s in out['saved']): out['note'] = 'The current draft has no saved preview. lettering.save_preview makes one.'
    return out


@op('revision.show', READ, 'A saved revision with its consistency checks and findings.', ['Review of a saved revision'], page='text*', state_hash='text*')
def _rev(c, page, state_hash): return c.w.saved_revision(page, state_hash)


@op('revision.compare', READ, 'Two saved revisions side by side: image files and what differs in the lettering.', ['Review of two revisions'], page='text*', before='text*', after='text*')
def _cmp(c, page, before, after):
    d = c.w.page_dir(page); a, b = c.w._snapshot(d, before), c.w._snapshot(d, after); ia = {x['id']: x for x in a['balloons']}; known = {'protected_properties', 'provenance'}
    return {'images': [c.rel(export_store.locate(d / 'exports', h) / 'REVIEW.png') if export_store.complete(export_store.locate(d / 'exports', h), h) else None for h in (before, after)], 'artwork_changed': a['registration']['source'] != b['registration']['source'],
            'balloons_changed': {x['id']: {k: [ia.get(x['id'], {}).get(k), x.get(k)] for k in sorted((set(x) | set(ia.get(x['id'], {}))) - known) if ia.get(x['id'], {}).get(k) != x.get(k)} for x in b['balloons'] if ia.get(x['id']) != x},
            'page_changed': {k: [a.get(k), b.get(k)] for k in ('bubble_layer_order', 'bubble_connections', 'expressive_overrides') if a.get(k) != b.get(k)}}


@op('page.versions', READ, 'Prepared review versions of a page.', ['Review versions'], page='text*')
def _vers(c, page): return [{'version_id': v['version_id'], 'editor_revision': v['editor_revision'], 'state_hash': v['identity']['state_hash'], **{k: review.advisory(v['checks'])[k] for k in ('blockers', 'warnings')}, 'image': f"reviews/{page}/versions/{v['version_id']}/REVIEW.png"} for v in c.A.versions(page)]


@op('page.prepare_review', EDIT, 'Prepare an immutable review version of the current draft (needs a saved preview). Not an approval.', ['Prepare review version'], page='text*', state_hash='text*', revision='int*')
def _prep(c, page, state_hash, revision):
    v = c.A.prepare(page, state_hash, revision); return {'version_id': v['version_id'], **{k: review.advisory(v['checks'])[k] for k in ('blockers', 'warnings')}, 'image': f"reviews/{page}/versions/{v['version_id']}/REVIEW.png", 'next': 'decision.request kind=PAGE_SELECT; the HUMAN then sees before and after in the Studio and decides there'}


@op('page.propose_dialogue_revision', EDIT, 'Prepare and validate a page-scoped dialogue revision proposal (add, replace, or remove entries) without modifying the draft or appointed script. Ask the HUMAN in the Inbox with decision.request kind=DIALOGUE_REVISION.', ['Pages: Edit dialogue'], page='text*', ops_json='text*', note='text')
def _propose_dialogue_revision(c, page, ops_json, note=None):
    from . import dialogue_revisions as dr_mod
    try: ops = json.loads(ops_json)
    except ValueError: raise ValueError('OPS_JSON_INVALID: pass a JSON array of add/replace/remove operations')
    return dr_mod.propose(c.w, page, ops, actor='AGENT', note=note)


@op('page.parse_script', READ, 'Parse an appointed SCENE_SCRIPT document deterministically into structured dialogue entries, marking each line CONFIDENT or NEEDS_REVIEW without guessing.', ['Pages: New page from scene script'], document='text*', version_id='text')
def _parse_script(c, document, version_id=None):
    from . import authoring
    return authoring.parse_scene_script(c.w.root, document, version_id=version_id)


@op('page.add', IMPORT, 'New page from artwork and dialogue of the appointed story (or from an appointed SCENE_SCRIPT via script_document). With work_order (a PAGE_ARTWORK_FROM_DIRECTION work order for this new page that the HUMAN authorized and accepted) the page is made from its accepted working art, with the panels of its approved composition unless panels are given, and records both.', page='text*', title='text*', art_file='text', art_asset='text', from_plan='bool', dialogue='text', panels='text', assign='text', work_order='text', script_document='text', script_entries_json='text', script_sha256='text')
def _add(c, page, title, art_file=None, art_asset=None, from_plan=False, dialogue=None, panels=None, assign=None, work_order=None, script_document=None, script_entries_json=None, script_sha256=None):
    from . import authoring
    entries = None
    if script_entries_json is not None:
        try: entries = json.loads(script_entries_json)
        except ValueError: raise ValueError('SCRIPT_ENTRIES_JSON_INVALID')
    with authoring.held(c.w.root): r = authoring.add_page(c.w.root, page, title, art=art_file, art_asset=art_asset, panels=panels, dialogue=dialogue, from_plan=from_plan, assign=assign, work_order=work_order, script_document=script_document, script_entries=entries, script_sha256=script_sha256)
    try: c.reload()
    except (OSError, ValueError): r['note'] = "The change is saved, but the project could not be read again at this moment. Run status."
    return r


@op('page.import_check', READ, 'Check an import package for an existing lettering page against this project (reads only; see docs/IMPORT-CONTRACT.md).', package='text*')
def _imp_check(c, package):
    from . import import_contract
    return import_contract.report(import_contract.validate(plain_path(package, 'package'), c.w))


@op('page.import_existing', IMPORT, 'Import an existing lettering page from an import package as a TEST_ONLY draft. Approves, selects, finalizes and appoints nothing; history is kept as evidence.', package='text*')
def _imp(c, package):
    from . import authoring, import_contract
    with authoring.held(c.w.root): r = import_contract.import_page(c.w.root, plain_path(package, 'package'), node=c.node)  # the Studio's own Node.js, as for its editor
    try: c.reload()
    except (OSError, ValueError): r['note'] = "The change is saved, but the project could not be read again at this moment. Run status."
    return r


@op('history.show', READ, 'The historical evidence of this project by subject (page, character, document, ...), verified again now. Historical, not a Studio decision.', ['History'], subject='text')
def _hist(c, subject=None):
    from . import history
    return history.view(c.w.root, subject)


@op('history.import_check', READ, 'Check a history package (reads only; see docs/HISTORY-STORE.md).', package='text*')
def _hist_check(c, package):
    from . import history
    return history.report(history.validate(plain_path(package, 'package')))


@op('history.import', IMPORT, 'Keep a history package as evidence in this project. Approves, selects, finalizes, appoints and makes current nothing.', package='text*')
def _hist_imp(c, package):
    from . import authoring, history
    with authoring.held(c.w.root): return history.import_history(c.w.root, plain_path(package, 'package'))


def docs(c):
    from . import documents
    return documents.Store(c.w.root)


@op('document.list', READ, 'The documents of this project (scripts, story bible, outline, scene and page maps, notes, CANON) and their CURRENT versions; with category, the CANON documents of that category.', ['Documents'], category='text')
def _doc_list(c, category=None): return docs(c).list(category)


@op('document.show', READ, 'One document: every version with its label and source, and which one is CURRENT (and by what).', ['Documents', 'Versions'], document='text*')
def _doc_show(c, document): return docs(c).show(document)


@op('document.read', READ, 'The text of one version of a document (the CURRENT one when no version_id is given).', ['Read version'], document='text*', version_id='text')
def _doc_read(c, document, version_id=None): return docs(c).read(document, version_id)


@op('document.diff', READ, 'The line differences between two versions of a document.', ['Compare'], document='text*', from_version='text*', to_version='text*')
def _doc_diff(c, document, from_version, to_version): return docs(c).diff(document, from_version, to_version)


@op('document.page_map', READ, 'The pages of a page map document: page, scene, panels, script version and status per page.', ['Page map'], document='text*', version_id='text')
def _doc_map(c, document, version_id=None):
    from . import documents
    return documents.page_map(docs(c).read(document, version_id)['text'])


@op('document.consequences', READ, 'Which linked pages would no longer match their dialogue if this version were appointed.', ['Appoint version'], document='text*', version_id='text*')
def _doc_cons(c, document, version_id):
    from . import documents
    return documents.consequences(c.w.root, document, version_id)


@op('document.import_check', READ, 'Check a document package (reads only; see docs/DOCUMENTS.md).', package='text*')
def _doc_icheck(c, package):
    from . import documents
    return documents.report(documents.validate(plain_path(package, 'package')))


@op('document.import', IMPORT, 'Import existing document versions byte for byte. An imported CURRENT label is recorded as an imported label; nothing is appointed by the HUMAN.', package='text*')
def _doc_import(c, package):
    from . import authoring, documents
    with authoring.held(c.w.root): return documents.import_documents(c.w.root, plain_path(package, 'package'))


@op('document.create', IMPORT, 'Create a new, empty document of a type (then document.add_version); a CANON document may have a category (STORY, CHARACTERS, SYSTEMS, WORLD, VISUAL).', document='text*', type='text*', title='text*', language='text', category='text')
def _doc_create(c, document, type, title, language=None, category=None):
    from . import authoring
    with authoring.held(c.w.root): return docs(c).create(document, type, title, language, category=category)


@op('document.add_version', IMPORT, 'Add a new version of a document from a text file (never in place; appoints nothing; then decision.request kind=DOCUMENT_APPOINT).', document='text*', file='text*', label='text*', base_version='text')
def _doc_add(c, document, file, label, base_version=None):
    from . import authoring
    p = plain_path(file, 'file'); need(p.is_file() and p.stat().st_size <= 2 * 1024 * 1024, 'DOCUMENT_FILE_NOT_FOUND_OR_TOO_LARGE')
    with authoring.held(c.w.root): return docs(c).add_version(document, p.read_bytes(), label, 'AGENT', base_version=base_version, source={'kind': 'AGENT_PROPOSAL', 'file_name': p.name}, file_name=p.name)


@op('document.link_page', EDIT, 'Record which scene-script version a page\'s dialogue came from (every dialogue line must be in it), so script changes show which pages they affect.', page='text*', document='text*', version_id='text*')
def _doc_link(c, page, document, version_id):
    from . import authoring, documents
    with authoring.held(c.w.root): return documents.link_page(c.w.root, page, document, version_id)


# ---- dialogue extensions, dialogue successors, artwork successors (WP05; docs/SUCCESSORS.md) ------------------------------
def _entries_file(file):
    p = plain_path(file, 'file'); need(p.is_file() and p.stat().st_size <= 1024 * 1024, 'ENTRIES_FILE_NOT_FOUND_OR_TOO_LARGE')
    try: return json.loads(p.read_bytes().decode('utf-8'))
    except (UnicodeDecodeError, ValueError): raise ActionError('ENTRIES_FILE_INVALID: a JSON list of {entry_id, panel, reading_order, speaker, text}')


def _record_ref(c, rel):
    from . import successors
    need(isinstance(rel, str) and re.fullmatch(r'sources/authority/[A-Z_]+_[0-9A-F]{64}\.json', rel) is not None, 'AUTHORITY_RECORD_PATH_INVALID: a path under sources/authority/')
    return {'path': rel, 'sha256': rel.rsplit('_', 1)[1][:64]}


@op('extension.create', EDIT, 'Record new dialogue lines for a page after its script (DIALOGUE_EXTENSION/v1), authorized by a document whose CURRENT version the HUMAN appointed and that names the page and quotes each line. The script is never rewritten; no page appoints the record.', ['Records: dialogue extension'], page='text*', file='text*', authorization='text*')
def _ext_create(c, page, file, authorization):
    from . import authoring, successors
    with authoring.held(c.w.root): return successors.create_extension(c.w, page, _entries_file(file), authorization)


@op('successor.create_dialogue', EDIT, 'Record the revised dialogue of a page as a whole (DIALOGUE_SUCCESSOR/v1), authorized by a document whose CURRENT version the HUMAN appointed and that names the page, quotes each new or changed line and names each removed one. The script and the page stay as they are.', ['Records: dialogue successor'], page='text*', file='text*', authorization='text*')
def _dsucc_create(c, page, file, authorization):
    from . import authoring, successors
    with authoring.held(c.w.root): return successors.create_dialogue_successor(c.w, page, _entries_file(file), authorization)


@op('successor.create_artwork', EDIT, 'Record that the current artwork of a page succeeds an earlier one (ARTWORK_SUCCESSOR/v1), accepted in a document whose CURRENT version the HUMAN appointed and that names the page, both artworks and any kept extension. Approves no dialogue, regions or lettering; may name an extension made against the earlier artwork.', ['Records: artwork successor'], page='text*', parent_sha256='text*', authorization='text*', extension='text')
def _asucc_create(c, page, parent_sha256, authorization, extension=None):
    from . import authoring, successors
    with authoring.held(c.w.root): return successors.create_artwork_successor(c.w, page, parent_sha256.upper(), authorization, extension=_record_ref(c, extension) if extension else None)


@op('page.prepare_next', READ, 'What a book page (the next one when none is given) would be drawn from: the appointed page map row, the appointed page direction section, the previous page; blockers and warnings; and the composition the HUMAN approved for it, if any. Writes nothing.', ['Check preparation'], book_page='int')
def _prep_next(c, book_page=None):
    from . import production
    return production.prepare(c.w, book_page)


@op('direction.list', READ, 'The page direction packs: which pages each appointed pack directs, and which packs direct nothing and why.', ['Documents'])
def _dir_list(c):
    from . import production
    return production.directions(c.w.root)


@op('authority.list', READ, 'The dialogue extension, dialogue successor and artwork successor records of this project, and what they name.', ['Records'])
def _auth_list(c):
    from . import successors
    return successors.listing(c.w)


# ---- production runs and attempts (WP06; docs/RUNS.md) ------------------------------------------------------------------
def _runs(c):
    from . import runs
    return runs.Runs(c.w)


@op('run.list', READ, 'The production runs of a page (an append-only archive of tries), each with its attempts and any problem found.', ['Runs'], page='text*')
def _run_list(c, page): return _runs(c).list(page)


@op('run.show', READ, 'One run of a page with every attempt and its files (art, receipts, work order, QA, review, past HUMAN approvals), verified again.', ['Runs: attempts'], page='text*', run='text*')
def _run_show(c, page, run): return _runs(c).show(page, run)


@op('run.create', EDIT, 'Start a new production run for a page (written once; then run.add_attempt).', ['Runs: new run'], page='text*', label='text*', purpose='text')
def _run_create(c, page, label, purpose=None):
    from . import authoring
    with authoring.held(c.w.root): return _runs(c).create(page, label, purpose or '')


@op('run.add_attempt', EDIT, 'Add an attempt beside the earlier ones from a work order of the page: the order, its journal, its result receipt and its result files. Changes no page; decides nothing.', ['Runs: add attempt'], page='text*', run='text*', work_order='text*', note='text')
def _run_attempt(c, page, run, work_order, note=None):
    from . import authoring
    with authoring.held(c.w.root): return _runs(c).add_from_work_order(page, run, work_order, note)


@op('run.import_check', READ, 'Check a run package (reads only; see docs/RUNS.md).', package='text*')
def _run_icheck(c, package): r = _runs(c); return r.report(r.validate(package))


@op('run.import', IMPORT, 'Keep existing production runs of a page as read-only history, byte for byte. A past HUMAN approval document in them is evidence, not a Studio decision.', package='text*')
def _run_import(c, package):
    from . import authoring
    with authoring.held(c.w.root): return _runs(c).import_runs(package)


# ---- story, masters, artwork ------------------------------------------------------------------------------------------------
@op('story.show', READ, 'The story source, proposals with differences and consequences, history.', ['Story', 'Before/after', 'Version history'])
def _story(c): return c.w.story()


@op('story.read_file', READ, 'Read one text file of a story version or proposal.', ['Show scene text'], source='text*', path='text*')
def _sfile(c, source, path): return c.w.story_file(source, path).decode('utf-8')


@op('story.validate', READ, 'Check a story handoff package folder.', package='text*')
def _sval(c, package):
    from . import story
    m, files = story.read_package(package); return {'valid': True, 'package_id': story.package_id(files), 'missing_optional': story.missing_optional(m), 'note': 'Valid is not approved.'}


@op('story.import', IMPORT, 'Import a handoff package as a PROPOSAL (then decision.request kind=STORY_APPOINT).', package='text*')
def _simp(c, package):
    from . import story
    return story.Store(c.w.root).propose(package, actor='AGENT_ACTION')


@op('masters.list', READ, 'Characters and reference images, every file with its role, status and where its status came from.', ['Masters'])
def _mast(c): return c.w.masters()


@op('master.import_check', READ, 'Check a master package (reads only; see docs/MASTERS.md).', package='text*')
def _mchk(c, package):
    from . import masters
    return masters.report(masters.validate(plain_path(package, 'package')))


@op('master.import', IMPORT, 'Import characters and their files with roles, byte for byte. SELECTED and APPROVED are imported labels with their source; nothing is decided.', package='text*')
def _mimp(c, package):
    from . import authoring, masters
    with authoring.held(c.w.root): r = masters.import_masters(c.w.root, plain_path(package, 'package'))
    try: c.reload()
    except (OSError, ValueError): r['note'] += ' The project could not be read again at this moment. Run status.'
    return r


@op('character.add', IMPORT, 'Add a character (never overwrites).', id='text*', name='text*', role='text', description='text')
def _cadd(c, id, name, role=None, description=None):
    from . import authoring
    with authoring.held(c.w.root): r = authoring.add_character(c.w.root, id, name, role, description)
    try: c.reload()
    except (OSError, ValueError): r['note'] = "The change is saved, but the project could not be read again at this moment. Run status."
    return r


@op('character.from_story', IMPORT, 'Add the appointed story\'s missing characters.')
def _cfs(c):
    from . import authoring
    with authoring.held(c.w.root): r = authoring.characters_from_story(c.w.root)
    try: c.reload()
    except (OSError, ValueError): r['note'] = "The change is saved, but the project could not be read again at this moment. Run status."
    return r


@op('master.add', IMPORT, 'Add a GROUP (with members: character ids, comma-separated), a LOCATION or a PROP to the master library (never overwritten); its files are added with reference.add.', ['Masters: add'], id='text*', kind='text*', name='text*', description='text', members='text')
def _madd(c, id, kind, name, description=None, members=None):
    from . import authoring, library
    with authoring.held(c.w.root): r = library.add_entity(c.w.root, id, kind, name, description, members)
    c.reload(); return r


@op('reference.from_page', IMPORT, 'Cut a panel of a page (from its SELECTED version when it has one) into the library as a CANDIDATE reference of a character, location or prop, with where it came from (role CONTINUITY unless given).', ['Masters: continuity crop'], entity='text*', page='text*', panel='text*', role='text', label='text')
def _rfp(c, entity, page, panel, role=None, label=None):
    from . import authoring, library
    with authoring.held(c.w.root): r = library.from_page(c.w.root, entity, page, panel, role or 'CONTINUITY', label)
    c.reload(); return r


@op('canon.status', READ, 'The CANON documents by category: each with its CURRENT version (and who appointed it), its candidates (later versions, not appointed) and its superseded versions; and the style authority (the one appointed CANON VISUAL document).', ['Production: Canon check'])
def _cst(c):
    from . import canon
    return canon.status(c.w)


@op('canon.sweep', READ, 'Who is on each page and scene, and whether the library has them: speakers that are no library entry or not in the visible cast of their page, and visible cast without an approved identity or reference. Advice; changes nothing.', ['Production: Canon check'], pages='text')
def _csw(c, pages=None):
    from . import canon
    return canon.sweep(c.w, pages)


@op('page.set_cast', IMPORT, 'Set the visible cast of a page: library ids (characters, groups, locations, props), comma-separated; empty for none. The earlier cast is in the answer.', [], page='text*', masters='text')
def _pcast(c, page, masters=None):
    from . import authoring, canon
    with authoring.held(c.w.root): r = canon.set_cast(c.w.root, page, masters)
    c.reload(); return r


@op('master.link_source', IMPORT, 'Link a library entry to a section of a document version (its heading, as written; at most 16 KB): shown with the entry, checked by hash.', [], entity='text*', document='text*', version_id='text*', heading='text*')
def _mls(c, entity, document, version_id, heading):
    from . import authoring, library
    with authoring.held(c.w.root): return library.link_source(c.w.root, entity, document, version_id, heading)


@op('story.dashboard', READ, 'The appointed story at a glance: its scenes, the scripts with their CURRENT versions, and the book page by page (page map row, project page, draft revision, stage), with the working ideas.', ['Story: dashboard'])
def _sdash(c):
    from . import creator
    return creator.dashboard(c.w)


@op('ideas.show', READ, 'The working ideas: a note, never appointed; it directs nothing.', ['Story: working ideas'])
def _ishow(c):
    from . import creator
    return creator.ideas(c.w)


@op('ideas.add', IMPORT, 'Add one line to the working ideas (a new version of the WORKING_IDEAS note). It decides and directs nothing.', ['Story: add an idea'], text='text*')
def _iadd(c, text):
    from . import authoring, creator
    with authoring.held(c.w.root): return creator.add_idea(c.w.root, text, 'AGENT')


@op('document.impact', READ, 'What appointing a document version would change: pages whose dialogue no longer matches (scripts), book pages whose page map row or direction section changes, and the open work orders that would go stale.', ['Decisions: what it changes'], document='text*', version_id='text*')
def _dimp(c, document, version_id):
    from . import creator
    return creator.impact(c.w, document, version_id)


@op('project.index', READ, 'The current sources of truth in one place: the story, every document with its CURRENT version and who appointed it, the style authority, the page map, the numbering, the library and the pages.', ['Production: sources of truth'])
def _pidx(c):
    from . import creator
    return creator.index(c.w)


@op('page.checkpoint', IMPORT, 'Record a named checkpoint of a page: its exact draft revision, its SELECTED version and approval record, its FINAL record. Written once; approves, flattens and changes nothing.', ['Pages: History, checkpoint'], page='text*', label='text*')
def _pchk(c, page, label):
    from . import authoring, creator
    with authoring.held(c.w.root): return creator.checkpoint(c.w.root, page, label, 'AGENT')


@op('page.timeline', READ, 'Everything recorded for a page, newest first: draft revisions, review versions, SELECTED and FINAL records, checkpoints, runs and work orders.', ['Pages: History'], page='text*')
def _ptl(c, page):
    from . import creator
    return creator.timeline(c.w, page)


@op('page.combined_review', READ, 'Read-only combined view of a page revision, affected source document diffs, and Inbox decision dependencies. Approves nothing.', ['Pages: Combined Revision & Source Review'], page='text*')
def _pcombined(c, page):
    from . import creator
    return creator.combined_review(c.w, c.A, page)


@op('document.propose_from_page', IMPORT, 'Create a candidate SCENE_SCRIPT document version from the exact wording on a page (CURRENT or SELECTED) with provenance. Never auto-appoints.', ['Pages: Propose script update from page wording'], page='text*', document='text*', label='text', source_version='text')
def _dpropose_page(c, page, document, label=None, source_version='CURRENT'):
    from . import creator
    return creator.propose_script_from_page(c.w, c.A, page, document, label=label, source_version=source_version or 'CURRENT', actor='AGENT')


@op('book.reader', READ, 'The pages in book order, each with the picture that says most: SELECTED, else the latest saved preview, else the artwork.', ['Reader'])
def _brd(c):
    from . import creator
    return creator.reader(c.w)


@op('reference.add', IMPORT, 'Copy a reference image for a character, group, location or prop; with a role it is a CANDIDATE for that role (for example IDENTITY or DESIGN). With work_order (a CREATIVE_IMAGE the HUMAN accepted), file is one of its images (its name) and the entry records where it came from.', character='text*', file='text*', role='text', label='text', work_order='text')
def _radd(c, character, file, role=None, label=None, work_order=None):
    from . import authoring
    with authoring.held(c.w.root): r = authoring.add_reference(c.w.root, character, file, role, label, work_order)
    try: c.reload()
    except (OSError, ValueError): r['note'] = "The change is saved, but the project could not be read again at this moment. Run status."
    return r


@op('artwork.import', IMPORT, 'Copy a local PNG/JPEG into the project as a candidate (no page changes).', ['Replace artwork: choose a file'], file='text*')
def _aimp(c, file):
    from . import authoring, artwork
    need(Path(file).is_file(), 'IMAGE_FILE_MISSING'); authoring.not_creative(c.w, file); return artwork.stage(c.w, authoring.read_image(file)[0], Path(file).name)


@op('artwork.candidates', READ, 'Artwork files a page could use.', ['Replace artwork: candidates'], page='text*')
def _acand(c, page):
    from . import artwork
    return artwork.candidates(c.w, page)


def picture(c, name, source, svg, rect):
    """A throw-away picture (artwork with lettering on top) in the project's cache. Not a saved revision."""
    import shutil
    from sandwich_lettering.raster_errors import raster_reason
    out = c.w.path('cache', 'cache') / 'agent-preview' / name; node = c.node or os.environ.get('SANDWICH_STUDIO_NODE') or shutil.which('node'); pkg = ws.PRODUCT_ROOT / 'sandwich_lettering'
    try:
        with safe_files.folder(out), safe_files.work_folder(out, '.drawing-') as work:  # drawn in a new folder; only the finished picture takes its name
            work = Path(work); (work / 'raster-input.json').write_bytes(ws.canonical({'source': source, 'svg': svg, 'art_rect_bleed_pt': rect}))
            try: r = subprocess.run([node, str(pkg / 'raster.cjs'), str(work), str(c.w.root)], cwd=str(pkg), capture_output=True, timeout=90)
            except (OSError, TypeError, subprocess.TimeoutExpired): raise ActionError('PREVIEW_PICTURE_FAILED: run doctor.run')
            need(r.returncode == 0 and (work / 'REVIEW.png').is_file(), 'PREVIEW_PICTURE_FAILED: ' + raster_reason(r.stderr)); safe_files.put(out / 'REVIEW.png', (work / 'REVIEW.png').read_bytes())
    except OSError as ex: from . import problems; raise ActionError('PREVIEW_PICTURE_FAILED: cache/agent-preview cannot be written. ' + problems.explain(ex))
    return c.rel(out / 'REVIEW.png')


@op('artwork.preview_replacement', PREVIEW, 'Check a replacement: images of the page before and after, with the current lettering on top, and whether it fits technically.', ['Replace artwork: Preview'], page='text*', candidate='text*')
def _aprev(c, page, candidate):
    from . import artwork
    if c.studio: c.studio.require_no_editor()
    p = artwork.preview(c.w, page, candidate, c.node); svg = p.pop('svg'); p.pop('phrase'); shot = lambda name, source: picture(c, f"{page}-{p['preview_digest'][:16]}-{name}", source, svg, p['art_rect_bleed_pt'])
    def before():
        try: return shot('before', p['current']['path'])
        except ActionError as ex: return 'not available: ' + said(ex)  # the present artwork cannot be drawn; its replacement can
    return dict(p, before_image=before(), after_image=shot('after', p['candidate']), before_artwork=p['current']['path'], after_artwork=p['candidate'], note='Look at both. The check cannot judge whether the balloons fit the new drawing.')


@op('artwork.replace', EDIT, 'Use the previewed artwork in a new draft revision; balloons and dialogue stay identical. With authorization (a document whose CURRENT version the HUMAN appointed and that names the page and both artworks) or work_order (an artwork work order of the page that the HUMAN authorized and accepted, with this candidate as its result) it also writes the artwork successor; without, none.', ['Replace artwork: apply'], page='text*', candidate='text*', state_hash='text*', revision='int*', preview_digest='text*', authorization='text', work_order='text')
def _arep(c, page, candidate, state_hash, revision, preview_digest, authorization=None, work_order=None):
    from . import artwork
    if c.studio: c.studio.require_no_editor()
    return artwork.apply(c.w, page, {'candidate': candidate, 'expected_state_hash': state_hash, 'expected_revision': revision, 'preview_digest': preview_digest, 'confirmation': artwork.PHRASE}, c.node,
                         {'actor': 'AGENT', 'property': 'registration.source', 'channel': 'AGENT_ACTION_LAYER', 'claimed_human_instruction': c.instruction, 'instruction_verified': False, **({'authorization': authorization} if authorization else {}), **({'work_order': work_order} if work_order else {})})


# ---- lettering ------------------------------------------------------------------------------------------------------------------
def micro(v): return round(v * 1e6)


def edit(name, operation, help, ui, build, cls=EDIT, /, **args):
    @op(name, cls, help, ui, page='text*', state_hash='text*', revision='int*', **args)
    def fn(c, page, state_hash, revision, **a): return c.lettering(page, {'operation': operation, 'base_hash': state_hash, 'revision': revision, **build(a)})


B = {'balloon': 'text*'}
def bal(a, **k): return {'balloon_id': a['balloon'], **k}


@op('lettering.show', READ, 'Balloons, positions, styles, locks, findings and the current state_hash + revision of a page draft (starts the draft at revision 0 if there is none).', ['Lettering editor: page, balloon list, findings, locks'], page='text*')
def _lshow(c, page): return c.lettering(page, {'operation': 'GET_STATE'})


edit('lettering.move', 'MOVE', 'Move a balloon (points inside its panel).', ['drag a balloon', 'arrow keys'], lambda a: bal(a, origin_micropt=[micro(a['x_pt']), micro(a['y_pt'])]), **B, x_pt='num*', y_pt='num*')
edit('lettering.resize', 'RESIZE', 'Set the balloon width (15-450 pt); the text reflows.', ['width handle', 'Body width'], lambda a: bal(a, width_micropt=micro(a['width_pt'])), **B, width_pt='num*')
edit('lettering.body_scale', 'BODY_SCALE', 'Set the body size (90-120 %).', ['body size handle and slider'], lambda a: bal(a, value_ppm=round(a['percent'] * 10000)), **B, percent='num*')


def xy(a):
    need(('x_pt' in a) == ('y_pt' in a), 'ARGUMENT_MISSING: give both x_pt and y_pt, or neither for automatic'); return [micro(a['x_pt']), micro(a['y_pt'])] if 'x_pt' in a else None


edit('lettering.tail_tip', 'TAIL_TIP', 'Move the tail tip; without x_pt and y_pt: automatic.', ['tail tip handle', 'Automatic tail tip'], lambda a: bal(a, tip_micropt=xy(a)), **B, x_pt='num', y_pt='num')
edit('lettering.tail_attachment', 'TAIL_ATTACHMENT', 'Attach the tail to a body segment number; without it: automatic.', ['tail attachment handle', 'Automatic tail attachment'], lambda a: bal(a, segment_index=a.get('segment')), **B, segment='int')
def span(a):
    need(('start' in a) == ('end' in a) and not ('words' in a and 'start' in a), 'ARGUMENT_INVALID: give words, or start and end, or neither for the whole balloon'); return bal(a, style=a['style'], words=a.get('words'), start=a.get('start'), end=a.get('end'))


edit('lettering.text_style', 'SET_TEXT_STYLE', 'REGULAR, BOLD, ITALIC or BOLD_ITALIC for a balloon or for part of it (the exact words, or start/end characters).', ['Bold', 'Italic', 'Regular'], lambda a: span(a), **B, style='text*', words='text', start='int', end='int')
edit('lettering.balloon_style', 'SET_BALLOON_STYLE', 'NORMAL, JAGGED, WHISPER or CAPTION.', [], lambda a: bal(a, style=a['style']), **B, style='text*')
edit('lettering.font_size', 'SET_FONT_SIZE', 'Text size of one balloon in points (6-24); without it: the page default.', [], lambda a: bal(a, scope='balloon', value=micro(a['size_pt']) if 'size_pt' in a else None), **B, size_pt='num')
edit('lettering.font_family', 'SET_FONT_FAMILY', 'Font family id (lettering.show: faces) of one balloon; without it: the default.', [], lambda a: bal(a, scope='balloon', value=a.get('family')), **B, family='text')


def layer(a): need(a['to'] in ('FRONT', 'BACK', 'FORWARD', 'BACKWARD'), 'ARGUMENT_INVALID: to'); return a['to']


@op('lettering.layer', EDIT, 'Stacking: to FRONT, BACK, FORWARD or BACKWARD.', ['To front', 'Forward', 'Backward', 'To back'], page='text*', state_hash='text*', revision='int*', balloon='text*', to='text*')
def _layer(c, page, state_hash, revision, balloon, to):
    return c.lettering(page, {'operation': {'FRONT': 'BRING_TO_FRONT', 'BACK': 'SEND_TO_BACK', 'FORWARD': 'BRING_FORWARD', 'BACKWARD': 'SEND_BACKWARD'}[layer({'to': to})], 'base_hash': state_hash, 'revision': revision, 'balloon_id': balloon})


edit('lettering.connect', 'CONNECT_BUBBLES', 'Allow a balloon to join the balloon its tail tip is in.', ['Allow connection'], lambda a: bal(a), **B)
edit('lettering.disconnect', 'DISCONNECT_BUBBLES', 'Disconnect a balloon.', ['Disconnect'], lambda a: bal(a), **B)
edit('lettering.preview_compact', 'PREVIEW_COMPACT_BALLOON', 'A more compact proposal for a balloon, with a picture of the page as it would be. Refused when it would need smaller text.', ['Make compact…'], lambda a: bal(a), PREVIEW, **B)
edit('lettering.apply_compact', 'APPLY_COMPACT_BALLOON', 'Apply exactly the previewed compact proposal.', ['Apply proposal'], lambda a: bal(a, proposal_hash=a['proposal_hash']), **B, proposal_hash='text*')
edit('lettering.lock', 'SET_LOCK', 'Lock position, width, tail_tip, tail_attachment or body_scale. (Unlocking is a HUMAN decision: decision.request kind=LETTERING_UNLOCK.)', ['Lock …'], lambda a: bal(a, component=a['component'], locked=True), **B, component='text*')
edit('regions.apply', 'APPLY_REGION_PROPOSAL', 'Apply the region proposals of a PAGE_REGION_PROPOSAL work order the HUMAN accepted for this page and artwork: a new draft revision that can be undone. It replaces only placeholder speaker targets and earlier proposals. Findings against the regions are advice to the HUMAN.', [], lambda a: {'work_order': a['work_order']}, work_order='text*')
def batch_changes(a):
    """The change of a batch edit: reset, family (or 'default'), size_pt (0: the default), text_style, balloon_style, lock (components)."""
    ids = [x.strip() for x in a['balloons'].split(',') if x.strip()]; ch = {}
    if a.get('reset'): ch['reset'] = True
    if 'family' in a: ch['font_family'] = None if a['family'] == 'default' else a['family']
    if 'size_pt' in a: ch['font_size_micropt'] = None if a['size_pt'] == 0 else micro(a['size_pt'])
    for k in ('text_style', 'balloon_style'):
        if k in a: ch[k] = a[k]
    if a.get('lock'): ch['lock'] = [x.strip() for x in a['lock'].split(',') if x.strip()]
    return {'balloon_ids': ids, 'changes': ch}


BATCH = dict(balloons='text*', reset='bool', family='text', size_pt='num', text_style='text', balloon_style='text', lock='text')
edit('lettering.reset_defaults', 'RESET_BALLOON_DEFAULTS', 'Reset a balloon to the defaults of a new page: NORMAL style, no emphasis, the page font and size, the creation width, normal body size, automatic tail. Locked components and the position are kept.', ['Reset to defaults'], lambda a: bal(a), **B)
edit('lettering.preview_batch_edit', 'PREVIEW_BATCH_EDIT', 'What one change for several balloons would do (balloons: ids, comma-separated; reset, family or default, size_pt or 0 for the default, text_style, balloon_style, lock: components). Findings added and removed. Saves nothing.', ['Selected balloons: Preview'], batch_changes, PREVIEW, **BATCH)
edit('lettering.batch_edit', 'BATCH_EDIT', 'One change for several balloons, saved as ONE revision that one Undo takes back (same arguments as lettering.preview_batch_edit).', ['Selected balloons: Apply'], batch_changes, **BATCH)
edit('lettering.auto_place', 'AUTO_PLACE', 'Place the balloons nobody has placed (still at their creation position, not locked, not set by the HUMAN), or the named ones, mechanically: where they cover least of other balloons, protected regions and speaker targets, near and above their speaker, in reading order. One revision.', ['Place automatically'], lambda a: {'balloon_ids': [x.strip() for x in a['balloons'].split(',') if x.strip()]} if a.get('balloons') else {}, balloons='text')
edit('lettering.reflow_options', 'REFLOW_OPTIONS', 'The line breaks a balloon can have at its width (default type), each checked by the exact fitter, best first. Saves nothing.', ['Line breaks…'], lambda a: bal(a), PREVIEW, **B)


@op('production.lettering_consistency', READ, 'Lettering consistency of pages (all, or ids comma-separated), from their saved drafts: balloons whose font, size, style, emphasis, body size or layout differs from what the page usually has, pages that differ from the book, and spacing in the text. Advice; changes nothing.', ['Production: Lettering consistency'], pages='text')
def _lcons(c, pages=None):
    from . import consistency
    return consistency.report(c.w, pages)


@op('lettering.apply_reflow', EDIT, 'Use one of the line breaks of lettering.reflow_options (option: its number, from 1).', ['Use these line breaks'], page='text*', state_hash='text*', revision='int*', balloon='text*', option='int*')
def _reflow(c, page, state_hash, revision, balloon, option):
    o = c.lettering(page, {'operation': 'REFLOW_OPTIONS', 'base_hash': state_hash, 'revision': revision, 'balloon_id': balloon})['options']
    need(1 <= option <= len(o), f'REFLOW_OPTION_INVALID: 1 to {len(o)}')
    return c.lettering(page, {'operation': 'APPLY_REFLOW', 'base_hash': state_hash, 'revision': revision, 'balloon_id': balloon, 'lines': o[option - 1]['lines']})

edit('borders.apply', 'APPLY_PANEL_BORDERS', 'Put the accepted borders of a PANEL_BORDER work order (all its accepted panels, or the named ones) into the page border layer: a new draft revision that can be undone. Only their masked pixels are used.', ['Apply borders'], lambda a: {'work_order': a['work_order'], **({'panels': a['panels']} if a.get('panels') else {})}, work_order='text*', panels='text')
edit('lettering.panel_scale', 'SCALE_PANEL_IMAGE', 'Show one panel art at 25 to 100 percent of its largest unclipped fit, centred in its slot (in the border layer; the artwork is not changed); without percent: as drawn again. It clears a border drawn on that panel.', ['Panel size'], lambda a: {'panel': a['panel'], 'percent': a.get('percent')}, panel='text*', percent='int')


@op('border_style.list', READ, 'The border style catalog: each style with its base image, recipe and intensity series.', ['Work orders: border styles'])
def _bsl(c):
    from . import borders
    return borders.styles(c.w)


@op('border_style.add', IMPORT, 'Add a border style to the catalog (never overwritten): id, name, a PNG or JPEG base image, the recipe in words, and its intensity series (percentages, comma-separated; default 25,50,75,100).', id='text*', name='text*', file='text*', recipe='text*', intensities='text')
def _bsa(c, id, name, file, recipe, intensities=None):
    from . import authoring, borders
    p = plain_path(file, 'file'); need(p.is_file(), 'FILE_NOT_FOUND')
    with authoring.held(c.w.root): return borders.add_style(c.w, id, name, p.read_bytes(), recipe, intensities, actor='AGENT')


edit('lettering.undo', 'UNDO', 'Back to the previous revision.', ['Undo'], lambda a: {})
edit('lettering.redo', 'REDO', 'Forward again.', ['Redo'], lambda a: {})


@op('lettering.save_preview', EDIT, 'Save a checkpoint with a rendered preview of the current draft (or of exactly state_hash/revision).', ['Save checkpoint + preview'], page='text*', state_hash='text*', revision='int*')
def _save(c, page, state_hash, revision):
    r = c.lettering(page, {'operation': 'EXPORT', 'base_hash': state_hash, 'revision': revision}); d = f"pages/{page}/exports/{r['state_hash']}"; return {'state_hash': r['state_hash'], 'revision': r['revision'], 'review_image': d + '/REVIEW.png', 'note': 'A saved revision. Not approved.'}


# ---- work orders --------------------------------------------------------------------------------------------------------------------
def orders(c):
    from . import work_orders
    return work_orders.Orders(c.w)


@op('archive.list', READ, 'The Creative Archive: the significant creative history of this comic (ideas, story and style versions, creative images accepted and rejected, artwork alternatives, HUMAN decisions, milestones), newest first. Historical material, never active creative authority.', ['History: Creative Archive'], category='text', collection='text', show_excluded='bool')
def _arl(c, category=None, collection=None, show_excluded=None):
    from . import archive
    return archive.view(c.w, category, collection, bool(show_excluded))


@op('archive.keep', IMPORT, 'Keep a significant creative development in the archive: a category, a title, the items it is about (WO-..., DR-..., DOC:<DOCUMENT>@<version_id>, PAGE:<page>, assets/.../<sha256>.png; comma-separated) and/or a local image file, with your summary (marked as written by an agent) and known rights or attribution. While the HUMAN has automatic archiving off, only at the HUMAN\'s explicit request for this item: at_human_request=true, with their words as the instruction (recorded as their request, not verified). It decides and changes nothing else.', ['History: keep in the archive'], category='text*', title='text*', items='text', file='text', summary='text', rights='text', at_human_request='bool')
def _ark(c, category, title, items=None, file=None, summary=None, rights=None, at_human_request=None):
    from . import archive, authoring
    with authoring.held(c.w.root): return archive.keep(c.w.root, 'AGENT', category, title, items, summary=summary, rights=rights, file=file, requested=archive.requested_by(c.instruction) if at_human_request else None)


@op('archive.note', IMPORT, 'Add a note to an archive entry (marked as written by an agent). While automatic archiving is off, only with at_human_request=true.', ['History: note'], target='text*', text='text*', at_human_request='bool')
def _arn(c, target, text, at_human_request=None):
    from . import archive, authoring
    with authoring.held(c.w.root): return archive.curate(c.w.root, 'AGENT', 'NOTE', target, text=text, requested=archive.requested_by(c.instruction) if at_human_request else None)


@op('archive.collect', IMPORT, 'Put an archive entry into a collection for possible bonus material (for example MAKING_OF), or take it out (remove). A proposal for the HUMAN: nothing is published. While automatic archiving is off, only with at_human_request=true.', ['History: collections'], target='text*', collection='text*', remove='bool', at_human_request='bool')
def _arc(c, target, collection, remove=None, at_human_request=None):
    from . import archive, authoring
    with authoring.held(c.w.root): return archive.curate(c.w.root, 'AGENT', 'UNCOLLECT' if remove else 'COLLECT', target, collection=collection, requested=archive.requested_by(c.instruction) if at_human_request else None)


@op('workorder.list', READ, 'Work orders and their states.', ['Work orders'])
def _wl(c): return orders(c).list()['work_orders']


@op('workorder.show', READ, 'One work order.', ['Work orders: an order'], id='text*')
def _ws(c, id): return orders(c).show(id)


@op('workorder.task', READ, 'The same text as COPY CODEX TASK, or why there is none.', ['COPY CODEX TASK'], id='text*')
def _wt(c, id):
    from . import codex_task
    return codex_task.build(orders(c), id)


@op('workorder.read_result', READ, 'A submitted result file: text, or the path of an image.', ['Show result'], id='text*', path='text*')
def _wr(c, id, path):
    f = orders(c).result_file(id, path); return {'path': c.rel(f), 'text': None if f.suffix.lower() in ('.png', '.jpg', '.jpeg') else f.read_text(encoding='utf-8')[:65536]}


@op('workorder.prepare', RUN, 'Prepare a work order (then decision.request kind=WORK_ORDER_AUTHORIZE); PAGE_ARTWORK_FROM_DIRECTION and COMPOSITION_PROPOSAL take book_page instead of page (and optional replace_page=<PAGE_ID> to prepare an unnumbered alternate draft <PAGE_ID>_ALT_<n> without moving book numbers). An image work order takes the cast whose reference images the assistant gets (CHARACTER or CHARACTER/LOOK label, comma-separated) and the reference limit of the image tool; PANEL_REPAIR takes a region (x,y,w,h or a panel id): only that region is taken from the result, and it may name a repair source (an earlier artwork of the page, or an ART file of a run attempt of the page) to repair the region from. PANEL_BORDER takes panels (P1,P3; empty: all), a border_style and its intensity, and size_fit (docs/PANEL-BORDERS.md). CREATIVE_IMAGE (no page: style experiments, character designs, concept art; the note is the brief) takes a purpose, a subject (a library id) and from_images (earlier project images to work from), besides the cast (docs/CREATIVE-DEVELOPMENT.md). Pass predecessor=<WO id> to link a replacement to its predecessor. See docs/IMAGE-METHOD.md.', ['Prepare work order'], operation='text*', page='text', note='text', language='text', book_page='int', cast='text', reference_limit='int', region='text', repair_source='text', panels='text', border_style='text', intensity='int', size_fit='bool', purpose='text', subject='text', from_images='text', predecessor='text', replace_page='text')
def _wp(c, operation, page=None, note=None, language=None, book_page=None, cast=None, reference_limit=None, region=None, repair_source=None, panels=None, border_style=None, intensity=None, size_fit=None, purpose=None, subject=None, from_images=None, predecessor=None, replace_page=None):
    need(sum(x['state'] in ('PREPARED', 'REVIEWED') for x in orders(c).list()['work_orders']) < 20, 'TOO_MANY_OPEN_WORK_ORDERS: the HUMAN must authorize or reject some first')
    return orders(c).prepare(operation, page, note, actor='AGENT_ACTION', language=language, book_page=book_page, cast=cast, reference_limit=reference_limit, region=region, repair_source=repair_source, panels=panels, border_style=border_style, intensity=intensity, size_fit=size_fit, purpose=purpose, subject=subject, from_images=from_images, predecessor=predecessor, replace_page=replace_page)


@op('workorder.draft_revision_notes', EDIT, 'Draft revision notes (what to preserve and what to change) for a VALIDATED work order result (issue #83). Never decides or changes work order state.', ['Inbox: draft revision notes'], id='text*', preserve='text', change='text')
def _wdrn(c, id, preserve=None, change=None): return orders(c).draft_revision_notes(id, preserve=preserve, change=change, actor='AGENT_ACTION')


@op('workorder.prepare_crop', EDIT, 'Prepare a model-friendly aspect-ratio crop (PANEL_REPAIR) or neutral-grey padded canvas (PAGE_REWORK) under cache/agent-crops/<id>/ so fixed-aspect image generators never distort artwork.', ['Work orders: crop/pad helper'], id='text*', aspect='text')
def _wpcrop(c, id, aspect=None): return orders(c).prepare_crop(id, aspect=aspect)


@op('workorder.stitch_crop', EDIT, 'Verify aspect ratio of a generated crop/padded image, resample with Lanczos, and stitch/unpad back to exact bound page pixel dimensions in cache/agent-results/<id>/.', ['Work orders: crop/pad helper'], id='text*', generated='text*', output='text')
def _wscrop(c, id, generated, output=None): return orders(c).stitch_crop(id, generated, output=output)


@op('workorder.start', RUN, 'Start a HUMAN-authorized work order.', id='text*')
def _wst(c, id): return orders(c).start(id, actor='AGENT_ACTION')


@op('workorder.submit', RUN, 'Submit the result file or folder (write it to cache/agent-results/<id>/ in the project first).', id='text*', result='text*')
def _wsu(c, id, result):
    spec = orders(c).show(id)['order']['operation']
    if spec == 'PAGE_LETTERING_REVIEW_NOTES': need(Path(result).is_dir() or Path(result).name == 'NOTES.md', 'RESULT_MUST_BE_EXACTLY_NOTES.md')
    return orders(c).submit(id, result, actor='AGENT_ACTION')


@op('workorder.validate', RUN, 'Let the product check the submitted result.', id='text*')
def _wv(c, id): return orders(c).validate(id)


# ---- production state, batch preflight and book page numbering (docs/PRODUCTION-STATE.md, docs/PAGE-NUMBERING.md) -----------------------------
@op('production.state', READ, 'The current production pointer: every book page (page map rows and numbered project pages) with its page id, stage, approval, artwork, work orders and runs, compiled from the records now and bound by one hash. Writes nothing.', ['Production'])
def _pstate(c):
    from . import preflight
    return preflight.state(c.w)


@op('production.preflight', READ, 'Check target pages for one kind of work order, all of them, never stopping at the first problem: blockers and warnings per page, and for a ready page its closure (exactly what the work order would be bound to). pages: book numbers such as 4-8 or 4,6 (for COMPOSITION_PROPOSAL and PAGE_ARTWORK_FROM_DIRECTION; empty: the next page), or page ids. Writes nothing.', ['Production: Check pages'],
    operation='text*', pages='text', cast='text', reference_limit='int', note='text', region='text', repair_source='text')
def _pflight(c, operation, pages=None, cast=None, reference_limit=None, note=None, region=None, repair_source=None):
    from . import preflight
    return preflight.preflight(c.w, operation, pages, cast, reference_limit, note, region, repair_source)


@op('workorder.prepare_batch', RUN, 'Prepare one work order per ready page of a preflight (see production.preflight), up to the open limit. Each is prepared, not authorized: then decision.request kind=WORK_ORDER_AUTHORIZE for each, or the HUMAN authorizes them under Work orders.', ['Production: Prepare work orders for the ready pages'],
    operation='text*', pages='text', cast='text', reference_limit='int', note='text', language='text')
def _wbatch(c, operation, pages=None, cast=None, reference_limit=None, note=None, language=None):
    from . import preflight
    return preflight.prepare_batch(c.w, operation, pages, cast, reference_limit, note, language, actor='AGENT_ACTION')


@op('pages.numbering', READ, 'The book number of every page, and the numbering epochs the HUMAN confirmed: the crosswalk between numberings.', ['Production: Book numbering'])
def _pnum(c):
    from . import numbering
    return numbering.show(c.w)


def _numbering_request(c, note, **k):
    from . import numbering
    r = numbering.propose(c.w, actor='AGENT', **k); s = dec(c).create('PAGE_NUMBERING', {'proposal': r['proposal_sha256']}, 'AGENT', note); q = s['request']
    return {'proposal': r['proposal_sha256'], 'changes': r['changes'], 'reserved': r['reserved'], 'decision': q['id'], 'state': s['state'], 'link': c.studio.url() + '#decision=' + q['id'] if c.studio else None,
            'tell_the_human': 'Open the link (or the Studio) and answer in the Inbox. Only you can confirm a new numbering; nothing is renumbered until then. Pages keep their ids.'}


def _docs_list(v): return [x.strip() for x in v.split(',') if x.strip()] if v else None


@op('pages.insert', REQUEST, 'Propose inserting a new book page at a number: the pages from it on move one on, and an id is reserved for the new page. Files decision PAGE_NUMBERING; only the HUMAN confirms it. numbered_documents: appointed page maps or direction packs (comma-separated) already written for the new numbering.', ['Confirm numbering'], at='int*', reason='text*', numbered_documents='text', note='text')
def _pins(c, at, reason, numbered_documents=None, note=None): return _numbering_request(c, note, insert_at=at, reason=reason, numbered_documents=_docs_list(numbered_documents))


@op('pages.renumber', REQUEST, 'Propose other book numbers for pages (PAGE_004=5,PAGE_005=4). Files decision PAGE_NUMBERING; only the HUMAN confirms it. Pages keep their ids.', ['Confirm numbering'], numbers='text*', reason='text*', numbered_documents='text', note='text')
def _pren(c, numbers, reason, numbered_documents=None, note=None): return _numbering_request(c, note, numbers_text=numbers, reason=reason, numbered_documents=_docs_list(numbered_documents))


@op('page.alternates', READ, 'Side-by-side comparison data for a page and any unnumbered alternate drafts (<PAGE_ID>_ALT_<n>). Writes nothing.', ['Pages: Compare alternates'], page='text*')
def _palts(c, page):
    from . import numbering
    return numbering.alternates(c.w, c.A, page)


@op('pages.propose_alternate_swap', REQUEST, 'Propose promoting an unnumbered alternate page into the exact book number of current_page, retiring current_page to unnumbered history while preserving all later book numbers, approvals, and history. Files decision PAGE_NUMBERING; only the HUMAN confirms it.', ['Confirm numbering'], current_page='text*', alternate_page='text*', reason='text*', note='text')
def _palt_swap(c, current_page, alternate_page, reason, note=None):
    from . import numbering
    r = numbering.propose_alternate_swap(c.w, current_page, alternate_page, reason=reason, actor='AGENT')
    s = dec(c).create('PAGE_NUMBERING', {'proposal': r['proposal_sha256']}, 'AGENT', note); q = s['request']
    return {'proposal': r['proposal_sha256'], 'changes': r['changes'], 'decision': q['id'], 'state': s['state'],
            'link': c.studio.url() + '#decision=' + q['id'] if c.studio else None,
            'tell_the_human': 'Open the link (or the Studio) to compare the alternate side-by-side and confirm in the Inbox. Only you can swap the book slot; all earlier drafts and approvals stay in history.'}


# ---- HUMAN decisions: an agent asks -----------------------------------------------------------------------------------------------------
def dec(c):
    from . import decisions
    return decisions.Decisions(c.w, c.A)


@op('decision.kinds', READ, 'What can be asked, and the arguments each kind needs.')
def _dk(c): return {'PAGE_SELECT': ['page', 'version_id'], 'PAGE_WITHDRAW': ['page'], 'PAGE_FINAL': ['page'], 'STORY_APPOINT': ['proposal_id'], 'WORK_ORDER_AUTHORIZE': ['id'], 'WORK_ORDER_ACCEPT': ['id'], 'WORK_ORDER_REJECT': ['id'], 'LETTERING_UNLOCK': ['page', 'balloon_id', 'component'], 'DOCUMENT_APPOINT': ['document', 'version_id'], 'PAGE_NUMBERING': ['proposal'], 'REFERENCE_RULING': ['entity', 'sha256', 'role', 'ruling (APPROVE, SELECT, REJECT, STYLE_COMPATIBLE, STYLE_INCOMPATIBLE)', 'reason'], 'DIALOGUE_REVISION': ['page', 'proposal_id']}


@op('decision.request', REQUEST, 'Ask the HUMAN to decide exactly one thing. Give the HUMAN the link it returns and stop.',
    ['Approve → SELECTED', 'Withdraw', 'Record FINAL', 'Appoint proposal', 'Mark reviewed + Authorize', 'Accept as candidate', 'Reject', 'unlock a component', 'Appoint version', 'Confirm numbering', 'Rule on a reference'], kind='text*', page='text', version_id='text', proposal_id='text', id='text', balloon_id='text', component='text', document='text', proposal='text', entity='text', sha256='text', role='text', ruling='text', reason='text', note='text', depends_on='text')
def _dr(c, kind, note=None, depends_on=None, **args):
    s = dec(c).create(kind, args, 'AGENT', note, depends_on=depends_on); r = s['request']
    return {'id': r['id'], 'state': s['state'], 'question': r['question'], 'about': r['facts'], 'link': c.studio.url() + '#decision=' + r['id'] if c.studio else None,
            'tell_the_human': ('Open the link' if c.studio else 'Open the Studio (studio.open tells how)') + (' to see the page before and after' if kind == 'PAGE_SELECT' else ' and answer it in the Inbox') + '. Only you can decide; I cannot answer it for you.'}


@op('decision.list', READ, 'Decision requests and their answers.', ['Decisions'])
def _dl(c): return [{'id': d['request']['id'], 'kind': d['request']['kind'], 'state': d['state'], 'about': d['request']['facts'], 'why_stale': d.get('stale_reason')} for d in dec(c).list()]


@op('decision.show', READ, 'One decision request and its answer.', ['Decisions: a request'], id='text*')
def _ds(c, id): return dec(c).show(id)


@op('decision.retract', REQUEST, 'Retract an unanswered agent-filed Inbox request (optionally linked to its replacement). Never decides, rejects, or launches anything.', ['Inbox: retract'], id='text*', reason='text', superseded_by='text')
def _dw(c, id, reason=None, superseded_by=None): return dec(c).withdraw(id, 'AGENT', reason=reason, superseded_by=superseded_by)


@op('decision.news', READ, 'What the HUMAN decided since you last looked (issue #67): answers and batches recorded after the token you pass, oldest first. Pass back "next" the next time; without since: everything. Each answer is checked again with decision.show before you act on it.', ['Inbox: answers'], since='text')
def _dn(c, since=None):
    need(since is None or re.fullmatch(r'\d{1,12}(\.\d{1,6})?', since) is not None, 'SINCE_INVALID: pass the "next" value of the last decision.news')
    from .decisions import subject
    after = float(since or 0); D = dec(c); answers, batches = [], []
    listed = D.list()
    for d in listed:
        o = d.get('outcome')
        if not o or round(float(o.get('decided_utc') or 0), 6) <= after: continue  # the same rounding as "next": nothing twice
        r = d['request']; answers.append({'id': r['id'], 'kind': r['kind'], 'answer': o['answer'], 'requested_by': r.get('requested_by'), 'decided_utc': o['decided_utc'],
                                          'how': 'directly' if (o.get('via') or {}).get('direct') else 'in a batch' if (o.get('via') or {}).get('batch') else 'on its own', 'about': subject(r)})
    for b in D.batches():
        done = b.get('results') or []
        if b.get('complete') and round(float(b.get('finished') or b.get('at') or 0), 6) > after:  # when it finished: a batch seen half done is listed once it is done
            batches.append({'id': b['id'], 'answer': b['answer'], 'at': b.get('finished') or b['at'], 'results': [{'id': x.get('id'), 'outcome': x.get('outcome'), **({'reason': str(x['reason'])[:200]} if x.get('reason') else {})} for x in done]})
    answers.sort(key=lambda x: x['decided_utc']); times = [x['decided_utc'] for x in answers] + [x['at'] for x in batches]
    return {'answers': answers, 'batches': batches, 'next': f'{max(times, default=after):.6f}', 'open': sum(d['state'] == 'OPEN' for d in listed),
            'note': 'A record of what was decided, nothing more: it grants no permission and decides nothing. Look at the current state (decision.show, page.show) before you continue the work the HUMAN asked for. Skipped items of a batch were not decided.'}


# ---- Studio and editor windows ---------------------------------------------------------------------------------------------------------------
@op('studio.open', READ, 'The address of the open Studio, or the command the HUMAN runs in their own window to open it.', ['opening the Studio'])
def _open(c):
    if c.studio: return {'open': True, 'url': c.studio.url()}
    try: loc = os.path.relpath(c.w.root, ws.PRODUCT_ROOT)
    except ValueError: loc = str(c.w.root)  # another drive
    run = f'powershell -ExecutionPolicy Bypass -File scripts\\start-studio.ps1 -Project "{loc}"' if (ws.PRODUCT_ROOT.parent / 'ACTIVE_STUDIO.json').is_file() else f'.venv\\Scripts\\python -m sandwich_studio serve --project "{loc}"'
    return {'open': False, 'human_double_clicks': 'Start-Sandwich-Studio.cmd in ' + ws.PRODUCT_ROOT.name, 'human_runs': run, 'from': f'the Studio program folder, {ws.PRODUCT_ROOT.name}, in the HUMAN\'s own PowerShell window', 'why': 'The HUMAN confirms decisions in a window of the Studio, so the HUMAN starts it.'}


@op('editor.status', READ, 'The observed state of the lettering editor.', ['header: editor status'])
def _es(c): return c.studio.editor_status() if c.studio else {'state': 'EDITOR_STOPPED', 'note': 'No Studio is open; lettering operations work without the editor.'}


def needs_studio(c): need(c.studio is not None, 'STUDIO_NOT_OPEN: the HUMAN opens it (studio.open); lettering operations work without the editor'); return c.studio


@op('editor.open', EDIT, 'Open the lettering editor for a page so the HUMAN can look and edit.', ['Open in lettering editor'], page='text*')
def _eo(c, page): return needs_studio(c).open_editor(page)


@op('editor.restart', EDIT, 'Restart the lettering editor this Studio started.', ['Restart editor'], page='text*')
def _er(c, page): return needs_studio(c).open_editor(page, restart=True)


@op('editor.close', EDIT, 'Close the lettering editor (every edit is already saved).', ['Close editor'])
def _ec(c): s = needs_studio(c); s.stop_editor(); return s.editor_status()


# ---- upgrade -------------------------------------------------------------------------------------------------------------------------------------
@op('upgrade.preflight', READ, 'Can this project be used with this installed version? Changes nothing. (--from: the old program folder.)', old='text*')
def _up(c, old):
    from . import upgrade
    if c.studio is None: return upgrade.preflight(old, [str(c.w.root)], ignore_own_lease=True)
    r = subprocess.run([sys.executable, '-m', 'sandwich_studio', 'upgrade', 'preflight', '--from', old, '--project', str(c.w.root)], cwd=str(ws.PRODUCT_ROOT), env=dict(os.environ, PYTHONIOENCODING='utf-8'), capture_output=True, timeout=300); need(r.returncode in (0, 1) and r.stdout.lstrip()[:1] == b'{', 'PREFLIGHT_FAILED: ' + r.stderr.decode('utf-8', 'replace').strip()[-300:]); return json.loads(r.stdout)


@op('upgrade.verify', READ, 'Compare this project with a snapshot.', snapshot='text*')
def _uv(c, snapshot):
    from . import upgrade
    return upgrade.verify_quiet(c.w.root, snapshot)


# ---- transport ---------------------------------------------------------------------------------------------------------------------------------------
CHANNEL = 'AGENT_CHANNEL.json'


def studio_channel(root):
    """(port, token) of a Studio that is open on this project right now, or None."""
    p = Path(root) / 'cache' / CHANNEL
    try: d = json.loads(p.read_text(encoding='utf-8')); port, tok = int(d['port']), str(d['token'])
    except (OSError, ValueError, KeyError, TypeError): return None
    try:
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=4); c.connect(); n = os.urandom(16).hex(); pid = json.loads((Path(root) / 'sandwich-project.json').read_text(encoding='utf-8'))['project_id']; c.request('GET', '/agent/hello?nonce=' + n, headers={'Host': f'127.0.0.1:{port}'}); r = c.getresponse(); d = json.loads(r.read(4096)); ok = r.status == 200 and hmac.compare_digest(str(d.get('proof')).encode(), proof(tok, n, pid).encode()); c.close()
        return (port, tok) if ok else None
    except (OSError, http.client.HTTPException, ValueError, KeyError, AttributeError): return None


def wait_news(root, code, since='0', timeout=300):
    """Opt-in local long-poll for HUMAN decision commits (issue #67). Strictly read-only:
    returns a zero-authority invalidation hint and never alters project state."""
    from . import connection
    root = Path(root).resolve(); check_active(root); connection.check(root, code)
    since_s = str(since if since is not None else '0')
    need(bool(re.fullmatch(r'\d{1,12}(\.\d{1,6})?', since_s)), 'SINCE_INVALID')
    timeout_s = max(1, min(600, int(timeout)))
    ch = studio_channel(root)
    if not ch:
        return {'woke': False, 'reason': 'STUDIO_NOT_RUNNING', 'enabled': False, 'note': 'Studio is not open on this comic. Use decision.news when the HUMAN returns.'}
    c = http.client.HTTPConnection('127.0.0.1', ch[0], timeout=timeout_s + 15)
    try:
        q = f'/agent/wait-news?since={since_s}&timeout={timeout_s}'
        c.request('GET', q, headers={'Host': f'127.0.0.1:{ch[0]}', 'X-Agent': ch[1], 'X-Connection': str(code or '')})
        r = c.getresponse(); out = json.loads(r.read())
    except (OSError, http.client.HTTPException, ValueError):
        return {'woke': False, 'reason': 'STUDIO_CLOSED', 'enabled': False, 'note': 'Studio closed while waiting.'}
    finally:
        c.close()
    if r.status != 200:
        raise ValueError(out.get('error') or 'WAIT_NEWS_FAILED')
    return out


def call(root, name, given, project_id, code=None):
    """One request from the agent command: through the open Studio if there is one, otherwise here. The connection is checked
    before anything else: a wrong project is not opened, recovered, locked or written."""
    from . import connection
    root = Path(root).resolve(); check_active(root); cid = connection.check(root, code); pid = connection.facts(root)['project_id']; need(project_id == pid, f'PROJECT_ID_MISMATCH: this project is {pid}. Nothing was changed.'); ch = studio_channel(root)
    if ch:
        body = json.dumps({'operation': name, 'arguments': given, 'project_id': project_id, 'connection': code}).encode(); need(len(body) < 60000, 'REQUEST_TOO_LARGE')
        c = http.client.HTTPConnection('127.0.0.1', ch[0], timeout=300)
        try: c.request('POST', '/agent/action', body, {'Host': f'127.0.0.1:{ch[0]}', 'X-Agent': ch[1], 'Content-Type': 'application/json'}); r = c.getresponse(); out = json.loads(r.read())
        except (OSError, http.client.HTTPException, ValueError): raise ActionError('OUTCOME_UNKNOWN: the Studio did not answer; look at the current state before trying again')
        finally: c.close()
        if r.status != 200: raise ActionError(out.get('error', 'REFUSED'))
        return out
    from . import approvals, upgrade
    until = time.time() + 25
    while True:  # another agent command may be finishing
        held = upgrade.lease(root)
        try: w = held.__enter__(); break
        except Exception as ex:
            if 'SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING' not in str(ex): raise
            need(time.time() < until, 'PROJECT_BUSY: a Studio of another version, or another command, has this project open'); time.sleep(.5)
    try:
        from . import artwork
        artwork.recover_drafts(w)
        if name in OPS and name not in SLOW_READS: from . import authoring; authoring.complete_fonts(w)
        connection.check(root, code)  # also now that the project is ours: it may have been ended while this waited
        c = Context(w, approvals.Approvals(w)); c.connection = cid; return execute(c, name, given, project_id)
    finally: held.__exit__(None, None, None)


def check_active(root, human=False):
    """In a home folder that names an active version, only that version works on the projects beside it."""
    for home in {ws.PRODUCT_ROOT.parent, Path(root).parent}:
        f = home / 'ACTIVE_STUDIO.json'
        if f.is_file() and ws.PRODUCT_ROOT.parent == home:
            try: act = json.loads(f.read_text(encoding='utf-8'))['active']; name = act['folder']; need(isinstance(name, str), 'x')
            except (OSError, ValueError, KeyError, TypeError, ActionError): raise ActionError('ACTIVE_STUDIO_FILE_DAMAGED: tell the HUMAN')
            need(name == ws.PRODUCT_ROOT.name, not_active(home, name, act.get('version'), human))


def not_active(home, name, version, human=False):
    """Issue #71: what a conversation from before an upgrade (or a rollback) is told when it uses the program folder that is no
    longer active. Nothing was opened or changed. The connection stays bound to one comic, one folder and one version, so the
    HUMAN reconnects in the active version; the conversation itself continues."""
    script = Path(home) / name / 'scripts' / 'studio.ps1'
    if human: return (f'NOT_THE_ACTIVE_VERSION: this is Sandwich Studio {VERSION} ({ws.PRODUCT_ROOT.name}); this home now uses {name}. Nothing was opened or changed. '
                      f'Start the Studio with "{Path(home) / name / "Start-Sandwich-Studio.cmd"}". An AI conversation from before connects again there with "Connect AI Assistant".')
    return (f'NOT_THE_ACTIVE_VERSION: this program folder is {ws.PRODUCT_ROOT.name} (Sandwich Studio {VERSION}); the HUMAN switched this home to '
            f'{name}' + (f' (Sandwich Studio {str(version)[:40]})' if version else '') + '. Nothing was opened or changed. From now on use '
            f'"{script}" for this comic, and read AGENTS.md and AGENT-ACTIONS.md there: operations may have changed. Your connection was made with '
            f'{VERSION} and is not valid there: ask the HUMAN to open this comic in that version, press "Connect AI Assistant" and paste the message into '
            'this conversation. You can continue here; nothing of the comic is lost, and nothing needs installing again.')


def locate(started_in, project=None):
    """The project for an agent that was started in `started_in`. Refuses instead of guessing."""
    here = Path(started_in).resolve(); hint = 'Start Codex in your comic project folder (the one with sandwich-project.json) or in the folder that directly holds it. Nothing was changed.'
    def is_p(d): return (d / 'sandwich-project.json').is_file()
    if is_p(here): need(project is None or Path(project).resolve() == here or (here / project).resolve() == here, 'WRONG_START_FOLDER: you are inside another project. ' + hint); return here
    if project:
        p = (here / project).resolve() if not Path(project).is_absolute() else Path(project).resolve(); need(p.parent == here and is_p(p), 'WRONG_START_FOLDER: the project is not directly in this folder. ' + hint); return p
    kids = [d for d in here.iterdir() if d.is_dir() and is_p(d)] if here.is_dir() else []
    need(kids, 'WRONG_START_FOLDER: no Sandwich Studio project here. ' + hint); need(len(kids) == 1, 'SEVERAL_PROJECTS: pass --project with one of: ' + ', '.join(sorted(k.name for k in kids))); return kids[0].resolve()
