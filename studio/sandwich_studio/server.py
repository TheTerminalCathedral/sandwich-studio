"""Local Sandwich Studio workspace for ONE explicit project.

Architecture (same shape as the original Studio: a workspace service plus a per-page lettering editor service):
- this process serves the browser workspace (Pages, Story, Masters, Review) and reads project data only;
- the qualified lettering core (`python -m sandwich_lettering`) runs as one child process for the page the HUMAN
  opens, on its own exclusively bound port, with the explicit project root and page id. It is the only writer of
  lettering drafts and previews. Opening another page stops that child first; every edit was already committed.
Approvals (Phase 3B): exact-version HUMAN page review approval projected to SELECTED, through the browser channel only
(see approvals.py). FINAL is a separate decision outside page review."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote
import argparse, atexit, contextlib, hashlib, http.client, json, os, re, secrets, socket, subprocess, sys, threading, time
from pathlib import Path
from sandwich_lettering.english import english, said, request_body
from . import workspace as ws
from . import problems, project_init
from . import approvals as approvals_mod
from . import providers
from . import story as story_mod
from . import work_orders as wo_mod
from . import artwork as artwork_mod
from . import codex_task
from . import actions, connection, decisions as decisions_mod, launch, review
from sandwich_lettering import native, safe_files
from .version import VERSION

WEB = Path(__file__).resolve().parent / 'web'
TOKEN = secrets.token_hex(24)
LOCK = threading.RLock()          # single writer for project decisions inside this process
EDITOR_LOCK = threading.RLock()   # editor start/stop; never held while decisions are read or written
LEASE = None
W = None; A = None; PROV = None; PORT = None; EDITOR_PORT = None; NODE = None
CHILD = {'proc': None, 'page': None, 'starting': None, 'last_page': None, 'error': None, 'agent': None}
HTTPD = None; ACTIVE = [0]; ACTIVE_LOCK = threading.Lock(); CLOSING = threading.Event(); CLOSED = threading.Event(); START = {'error': None, 'window': False}; SENT = [0]
CONNECT = {'code': None, 'last': None}   # this session's connection code and the last time an agent used a connection
HANDOFFS = {}                            # handoff ZIPs made by the HUMAN in this session: name -> path (the only ones served)
AGENT_TOKEN = secrets.token_hex(24)      # agents: the action layer only, never a HUMAN decision


class ExclusiveHTTPServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):  # a closed browser tab is not an error; anything else is one English line
        ex = sys.exc_info()[1]
        if not isinstance(ex, ConnectionError): print('request failed: ' + said(ex), file=sys.stderr, flush=True)

    allow_reuse_address = False
    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'): self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


JOB = None


def _bind_to_studio(proc):
    """Windows: put the editor child in a kill-on-close job, so it can never outlive the Studio process
    (even if the Studio is killed). Elsewhere the normal shutdown path stops it."""
    global JOB
    if os.name != 'nt': return False
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.CreateJobObjectW.restype = ctypes.c_void_p
        if JOB is None:
            JOB = k.CreateJobObjectW(None, None)
            info = (ctypes.c_byte * 144)()                     # JOBOBJECT_EXTENDED_LIMIT_INFORMATION (x64)
            ctypes.c_uint32.from_buffer(info, 16).value = 0x2000  # BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE
            if not k.SetInformationJobObject(ctypes.c_void_p(JOB), 9, info, 144): JOB = None; return False
        return bool(k.AssignProcessToJobObject(ctypes.c_void_p(JOB), ctypes.c_void_p(int(proc._handle))))
    except Exception:
        return False


def take_writer_lease(w):
    """One Studio writer per project across processes (the original's single-workspace-writer lease). An OS file lock
    on <project>/cache/STUDIO_WRITER.lock: released automatically when the process ends, so it can never go stale."""
    global LEASE
    p = w.within(w.path('cache', 'cache') / 'STUDIO_WRITER.lock', 'writer lease')
    try: f = safe_files.lock_file(p)
    except OSError as ex: raise ValueError(problems.explain(ex, w.root)) from None
    try:
        if os.name == 'nt':
            import msvcrt; f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl; fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close(); raise ValueError('SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING: another Sandwich Studio or command has this project open. Use that one, or close it and try again; nothing was changed.')
    LEASE = f
    from . import project_init
    try: done = project_init.settle(w.root)  # undo a project change that a crash interrupted
    except BaseException: f.close(); LEASE = None; raise
    if done == 'REFUSED': print('sandwich-studio: a pending project change in cache/ was not authentic or did not fit. It was refused and kept aside; the project was not changed (SECURITY.md).', file=sys.stderr, flush=True)


def _health(port, timeout=5):
    try:
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout); c.request('GET', '/api/health', headers={'Host': f'127.0.0.1:{port}'}); r = c.getresponse(); body = r.read(); c.close()
        return json.loads(body) if r.status == 200 else None
    except (OSError, ValueError, http.client.HTTPException): return None


def _reap(p):
    if p.poll() is None:
        p.terminate()
        try: p.wait(30)
        except subprocess.TimeoutExpired: p.kill(); p.wait(30)


def editor_finishes(seconds=150):
    """What the open editor is saving is finished first, and it begins nothing new. A hung editor is not waited for longer."""
    try: c = http.client.HTTPConnection('127.0.0.1', EDITOR_PORT, timeout=seconds); c.request('POST', '/agent/finish', b'{}', {'Host': f'127.0.0.1:{EDITOR_PORT}', 'X-Agent': CHILD['agent'] or '', 'Content-Type': 'application/json'}); c.getresponse().read(); c.close()
    except (OSError, http.client.HTTPException): pass


def stop_editor():
    with EDITOR_LOCK:
        p = CHILD['proc']
        if p and p.poll() is None:
            if _health(EDITOR_PORT, 15) is not None: editor_finishes()
            p.terminate()
            try: p.wait(30)
            except subprocess.TimeoutExpired: p.kill(); p.wait(30)
        CHILD.update(proc=None, page=None, error=None)


def open_editor(page_id, restart=False):
    with EDITOR_LOCK:
        W.page_dir(page_id)  # validates the page belongs to this project
        if restart: stop_editor()  # only the editor process this Studio started; every edit in it is already on disk
        CHILD.update(starting=page_id, last_page=page_id, error=None)
        try: return _open_editor(page_id)
        except Exception as ex:
            msg = public_error(problems.explain(ex))
            if not (CHILD['proc'] and CHILD['proc'].poll() is None): CHILD['error'] = msg
            raise ValueError(msg) from None
        finally: CHILD['starting'] = None


def public_error(text):
    """One line for the screen: English, no absolute paths, no token-like values."""
    t = re.sub(r'(?:[A-Za-z]:[\\/]|\\\\|(?<![\w.])/(?=[\w.]+/))[^"\n]*', '(path hidden)', english(text)); t = re.sub(r'[0-9a-fA-F]{32,}', '(hidden)', t)
    return t.strip()[:600]


def _open_editor(page_id):
    if CHILD['page'] == page_id and CHILD['proc'] and CHILD['proc'].poll() is None:
        return {'page': page_id, 'url': f'http://127.0.0.1:{EDITOR_PORT}/', 'reused': True}
    stop_editor()
    other = _health(EDITOR_PORT)
    if other is not None: raise ValueError(f'EDITOR_PORT_IN_USE: 127.0.0.1:{EDITOR_PORT} already serves a lettering editor not started by this Studio')
    cmd =[sys.executable, '-m', 'sandwich_lettering', '--project', str(W.root), '--page', page_id, '--port', str(EDITOR_PORT), '--framed-by', str(PORT)] + (['--node', NODE] if NODE else [])  # integrated lettering: only this Studio may show it in its window
    CHILD['agent'] = secrets.token_hex(24); env = dict(os.environ, SANDWICH_EDITOR_AGENT_TOKEN=CHILD['agent'], SANDWICH_STUDIO_URL=f'http://127.0.0.1:{PORT}/'); env.pop('SANDWICH_STUDIO_PROJECT', None)
    log = W.within(W.path('cache', 'cache') / 'lettering-editor.log', 'editor log')  # a pipe could fill up and block the editor
    with safe_files.log_file(W.path('cache', 'cache') / 'lettering-editor.log') as errf:
        p = subprocess.Popen(cmd, cwd=str(ws.PRODUCT_ROOT), env=env, stdout=subprocess.DEVNULL, stderr=errf, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0)  # Ctrl+C reaches the Studio only; it ends the editor in order
    CHILD['job'] = _bind_to_studio(p)
    deadline = time.time() + 120
    while time.time() < deadline:
        if p.poll() is not None:
            err = log.read_text(encoding='utf-8', errors='replace').strip().splitlines()
            raise ValueError('LETTERING_EDITOR_FAILED_TO_START: ' + (err[-1] if err else 'exit ' + str(p.returncode)))
        h = _health(EDITOR_PORT)
        if h:
            if h.get('page') != page_id: _reap(p); raise ValueError('EDITOR_PORT_SERVES_ANOTHER_PAGE')
            if h.get('project_id') != W.config['project_id']: _reap(p); raise ValueError('EDITOR_PORT_SERVES_ANOTHER_PROJECT')
            CHILD.update(proc=p, page=page_id); return {'page': page_id, 'url': f'http://127.0.0.1:{EDITOR_PORT}/', 'reused': False, 'head': h['head']}
        time.sleep(.3)
    _reap(p); raise ValueError('LETTERING_EDITOR_START_TIMEOUT')


DOCS = {n: n for n in ('README.md', 'HUMAN-SANDWICH.md', 'INSTALL-HUMAN.md', 'INSTALL-CODEX.md', 'INSTALL-ANTIGRAVITY.md', 'AGENTS.md', 'AGENT-ACTIONS.md', 'WORKFLOW.md', 'STORY-HANDOFF.md',
                       'PROJECTS.md', 'OPERATIONS.md', 'UPGRADE.md', 'RELEASING.md', 'SECURITY.md', 'PRIVACY.md', 'THIRD_PARTY_NOTICES.md',
                       'LICENSE_POLICY.md', 'ATTRIBUTION.md')} | {'WORKSPACE.md': 'docs/WORKSPACE.md'}  # the Creative Workspace: where everything is
CREATOR = 'Dan Almer Jensen / TheTerminalCathedral'
UPSTREAM = {'name': 'AI Madpakken', 'url': 'https://github.com/TheTerminalCathedral/AI-Madpakken', 'creator': 'Dan Almer Jensen',
            'licence': 'CC BY 4.0', 'licence_url': 'https://creativecommons.org/licenses/by/4.0/', 'commit': 'ce47ae2e2dc3907702eba595c0553c120c25179b'}


def start_info():
    """What a first-time user needs: what the Studio is, how the roles work, and where this project stands (facts
    read from the project; nothing is decided or changed here)."""
    with LOCK:
        s = W.summary(); pages = s['pages']; sv = W.story().get('versioned') if not PROV else None
        masters = len((PROV.masters() if PROV else W.masters())['masters'])
        decisions = {}
        for pg in pages:
            try: decisions[pg['id']] = A.brief(pg['id'])
            except Exception: decisions[pg['id']] = {}
    steps = [
        {'step': 'Project created', 'done': True, 'help': 'PROJECTS.md'},
        {'step': 'Story source confirmed by you', 'done': bool(sv and sv.get('current')) or bool(PROV), 'pending_proposals': sum(p['state'] == 'PROPOSED_NOT_APPOINTED' for p in (sv or {}).get('proposals', [])),
         'next': 'Get a story handoff package from your Layer 1 assistant; ask Codex to import it; then confirm it here under Story or in the Inbox. Or write the story yourself under Story.', 'help': 'STORY-HANDOFF.md'},
        {'step': 'Characters added', 'done': masters > 0, 'count': masters, 'next': 'Ask Codex: "Add the characters from my story".', 'help': 'WORKFLOW.md'},
        {'step': 'First page created from your artwork', 'done': bool(pages), 'count': len(pages), 'next': 'Ask Codex: "Make PAGE_001 from the story plan using my image page1.png".', 'help': 'WORKFLOW.md'},
        {'step': 'A revision saved with a preview', 'done': any(pg['saved'] for pg in pages), 'next': 'Pages: open the page in the lettering editor, arrange the balloons, press "Save checkpoint + preview".', 'help': 'WORKFLOW.md'},
        {'step': 'A page approved by you (SELECTED)', 'done': any(d.get('selected') == 'HUMAN_REVIEW_APPROVED' for d in decisions.values()), 'next': 'Pages: "Review this page", look at before and after, then "Approve this page".', 'help': 'HUMAN-SANDWICH.md'}]
    return {'product': 'Sandwich Studio', 'version': VERSION, 'tagline': 'Create comics with AI. Keep humans in charge.', 'status': 'Experimental beta, published as a public pre-release.',
            'steps': steps, 'docs': sorted(DOCS), 'creator': CREATOR, 'upstream': UPSTREAM, 'provider': bool(PROV),
            'codex_status': 'Codex steps are designed and documented; tested with a deterministic stand-in. One real Codex work order was done with 0.2.0; a real Codex session with this version has not yet been verified.'}


def editor_status():
    """Observed state only: READY means the editor process answered just now for this project."""
    p, starting = CHILD['proc'], CHILD['starting']; code = p.poll() if p else None; alive = bool(p) and code is None; page = CHILD['page'] if alive else None; detail = None
    h = _health(EDITOR_PORT, 2) if alive and not starting else None
    if CHILD['proc'] is not p or CHILD['starting'] != starting: return editor_status()  # it was opened or closed while we asked
    if starting: state = 'EDITOR_STARTING'
    elif alive and h and h.get('project_id') == W.config['project_id'] and h.get('page') == page: state = 'EDITOR_READY'
    elif alive: state, detail = 'EDITOR_FAILED', 'The editor process is running but does not answer.'
    elif p: state, detail = 'EDITOR_FAILED', f'The editor process ended by itself (exit code {code}).'
    elif CHILD['error']: state, detail = 'EDITOR_FAILED', CHILD['error']
    else: state = 'EDITOR_STOPPED'
    target = starting or page or CHILD['last_page']; saved = None
    if target:
        try:
            pg = W.page(target); ok = [r for r in pg['saved_revisions'] if r['verified']]; hd = pg['lettering']['head']
            saved = {'page': target, 'draft_revision': hd and hd['revision'], 'saved_previews': len(ok), 'latest_preview_revision': ok[-1]['head_revision'] if ok else None, 'available': hd is not None}
        except Exception as ex: saved = {'page': target, 'available': False, 'error': public_error(problems.explain(ex))}
    return {'page': page, 'url': f'http://127.0.0.1:{EDITOR_PORT}/' if state == 'EDITOR_READY' else None, 'port': EDITOR_PORT, 'state': state, 'detail': detail, 'last_page': CHILD['last_page'], 'saved_revision': saved,
            'restart_page': target if state in ('EDITOR_FAILED', 'EDITOR_STOPPED') and target else None}


def require_no_editor():
    """Artwork replacement writes a draft revision: never while an editor could write one too."""
    p = CHILD['proc']
    if CHILD['starting'] or (p and p.poll() is None): raise ValueError('CLOSE_THE_LETTERING_EDITOR_FIRST: every edit is already saved; press "Close editor", then try again')
    if _health(EDITOR_PORT, 2) is not None: raise ValueError('CLOSE_THE_LETTERING_EDITOR_FIRST: another lettering editor answers on the editor port')
    from . import upgrade
    other = upgrade.editors(W.root)
    if other: raise ValueError('CLOSE_THE_LETTERING_EDITOR_FIRST: ' + other[0])


def managed_editor_state():
    """Under EDITOR_LOCK: return Studio's managed editor page if it is the only editor running
    on this project, None if no editor is running, or raise CLOSE_THE_LETTERING_EDITOR_FIRST
    if an external editor is running or the managed editor is still starting (issue #89)."""
    p = CHILD['proc']
    if CHILD['starting']:
        raise ValueError('CLOSE_THE_LETTERING_EDITOR_FIRST: the lettering editor is still starting; wait a moment and try again')
    if not (p and p.poll() is None):
        require_no_editor()
        return None
    from sandwich_lettering import draft_store
    for lk in sorted((W.root / 'pages').glob('*/draft/' + draft_store.LOCK)):
        if lk.parent.parent.name != CHILD['page'] and draft_store.held(lk):
            raise ValueError(f'CLOSE_THE_LETTERING_EDITOR_FIRST: page {lk.parent.parent.name} is open in another lettering editor')
    return CHILD['page']


def change_token():
    """A short digest of the names, sizes and times of the comic's files (not the cache): it changes when an assistant, another
    window or the HUMAN changed something, so the open views can be drawn again. It reads no file content."""
    with CHANGES['lock']:  # several tabs ask every few seconds: one walk serves them all for two seconds
        if time.monotonic() - CHANGES['at'] < 2 and CHANGES['token']: return CHANGES['token']
        h = hashlib.sha256(); root = str(W.root)
        for d, dirs, files in os.walk(root):
            dirs[:] = sorted(x for x in dirs if not (d == root and x == 'cache') and not os.path.islink(os.path.join(d, x)) and not os.path.isjunction(os.path.join(d, x)))  # never outside the comic
            for f in sorted(files):
                try: s = os.stat(os.path.join(d, f), follow_symlinks=False); h.update(f'{d[len(root):]}/{f}:{s.st_size}:{s.st_mtime_ns};'.encode('utf-8', 'replace'))
                except OSError: h.update(f'{d[len(root):]}/{f}:?;'.encode('utf-8', 'replace'))
        CHANGES.update(token=h.hexdigest()[:24], at=time.monotonic()); return CHANGES['token']


CHANGES = {'lock': threading.Lock(), 'at': 0.0, 'token': None}
TAB_STATE = {'lock': threading.Lock(), 'tabs': {}}
TAB_TTL = 20.0  # seconds before an unrefreshed browser tab heartbeat expires
WAKE_COND = threading.Condition()
WAKE_SEQ = [0]
WAKE_FILE = 'DECISION_WAKE.json'


def _wake_notify(*_a):
    with WAKE_COND:
        WAKE_SEQ[0] += 1
        WAKE_COND.notify_all()


decisions_mod._ON_COMMIT.append(_wake_notify)


def decision_wake_enabled():
    """Opt-in local assistant decision wakeup state (cache/DECISION_WAKE.json; default False)."""
    if W is None: return False
    p = W.root / 'cache' / WAKE_FILE
    try:
        if not p.is_file() or p.is_symlink(): return False
        d = json.loads(p.read_text(encoding='utf-8'))
        return d.get('schema') == 'SANDWICH_DECISION_WAKE/v1' and d.get('enabled') is True
    except (OSError, ValueError):
        return False


def set_decision_wake(enabled):
    """HUMAN browser toggle for opt-in local decision wakeup (issue #67)."""
    flag = bool(enabled)
    p = W.within(W.path('cache', 'cache') / WAKE_FILE, 'decision wake setting')
    approvals_mod.atomic(p, ws.canonical({'schema': 'SANDWICH_DECISION_WAKE/v1', 'enabled': flag, 'updated_utc': time.time()}))
    _wake_notify()
    return {'enabled': flag}


def studio_status(in_self_post=False):
    """Lightweight local status for safe upgrade close: editor state, dirty browser tabs, and active tasks."""
    now = time.monotonic()
    with TAB_STATE['lock']:
        fresh = {k: v for k, v in TAB_STATE['tabs'].items() if now - v['at'] <= TAB_TTL}
        TAB_STATE['tabs'] = fresh
        tabs = list(fresh.values())
    ed = editor_status()
    with ACTIVE_LOCK:
        active_req = max(0, ACTIVE[0] - (1 if in_self_post else 0))
    dirty_views = sorted({t['view'] for t in tabs if t.get('dirty') and t.get('view')})
    dirty_tab = any(t.get('dirty') for t in tabs)
    tab_tasks = sum(int(t.get('tasks') or 0) for t in tabs)
    return {
        'project_id': W.config['project_id'],
        'display_name': W.studio['display_name'],
        'project_folder': W.root.name,
        'port': PORT,
        'closing': CLOSING.is_set(),
        'editor_open': ed['state'] in ('EDITOR_READY', 'EDITOR_STARTING'),
        'editor_page': ed['page'] or CHILD['starting'],
        'editor_state': ed['state'],
        'dirty_tab': dirty_tab,
        'dirty_views': dirty_views,
        'active_tasks': active_req + tab_tasks,
        'tabs': len(tabs),
    }


def reload_workspace():
    """After the HUMAN added something to the project file (a page, a character): read the project again."""
    w = ws.Workspace(W.root); AgentStudio.adopt(w, approvals_mod.Approvals(w))


def ask_human(what, *facts):
    """The HUMAN answers in a window on the desktop. Never called while a lock is held. What the HUMAN typed is shown whole
    (its limit is 500 characters); a longer fact is shortened, and says so."""
    whole = lambda f: native.plain(f, 520) if len(str(f)) <= 520 else native.plain(f, 480) + '… (shortened here; the Studio shows it whole)'
    native.confirm([what + '?', '', *[whole(f) for f in facts], '', f'Project: {native.plain(W.studio["display_name"])} ({W.config["project_id"]})', f'Studio: http://127.0.0.1:{PORT}/'])


PAGE_QUESTIONS = {'APPROVE_PAGE_VERSION': 'Approve this exact page version as SELECTED', 'WITHDRAW_PAGE_APPROVAL': 'Withdraw the active SELECTED approval', 'APPOINT_FINAL_PAGE': 'Record FINAL for this exact SELECTED page'}
ORDER_QUESTIONS = {'REVIEW': 'Mark this work order as reviewed by you', 'AUTHORIZE': 'Authorize this work order', 'ACCEPT': 'Accept this work order result as a candidate', 'REJECT': 'Reject this work order'}


def sentence(s): return s[:1].upper() + s[1:]


def entered(final, body, ticked=None, checks=None):
    """What the HUMAN typed or ticked and the record will hold: shown in full, or refused."""
    out = []
    if final:
        for k, label in (('approver', 'Approver'), ('layout_reference', 'Layout reference'), ('final_qa_reference', 'Final QA reference')):
            v = body.get(k)
            if v is None or v == '': out.append(f'{label}: not given'); continue
            if not isinstance(v, str) or not v.strip() or len(v) > 200 or not v.isprintable(): raise ValueError('FINAL_REFERENCE_INVALID: ' + k)
            out.append(f'{label}: {v}')
        out.append('This does not say that the page is ready for print.')
    if checks is not None:
        must, notes = review.split(checks['warnings'])
        if must: out.append(f'Warnings ({len(must)}): ' + ('accepted by you' if ticked is True else 'not accepted'))
        if notes: out.append(f'Notes ({len(notes)}): ' + ('shown to you' if body.get('shown') is True else 'not shown') + ', not accepted')
    return out


def decision_facts(f):
    if 'change_sha256' in f:  # a dialogue revision: every change, as the Inbox says it
        from . import dialogue_revisions as dr_mod
        return [f"page: {f['page']}", *dr_mod.window_lines(f), *([f"note: {f['note']}"] if f.get('note') else [])]
    if 'ruling' in f and 'entity' in f: return [f"reference: {native.plain(f['name'], 80)} ({f['kind'].lower()}), {f['role'] or 'no role'}", f"file: {native.plain(f['path'], 120)}", f"ruling: {f['ruling']}", *([f"reason: {native.plain(f['note'], 200)}"] if f['note'] else [])]
    if 'changes' in f:  # a numbering: what moves, as the window can show it
        ch = ', '.join(f"{c['page']} {c['from'] or 'new'} to {c['to']}" for c in f['changes'][:12]) + (f" and {len(f['changes']) - 12} more" if len(f['changes']) > 12 else '')
        return [f'book pages: {native.plain(ch, 400)}', *([f"reserved for the new page: {f['reserved']}"] if f.get('reserved') else []), *([f"documents for the earlier numbering: {native.plain(', '.join(f['documents_for_earlier_numbering']), 200)}"] if f['documents_for_earlier_numbering'] else []), *([f"said to be written for the new numbering: {native.plain(', '.join(f['numbered_documents']), 200)}"] if f.get('numbered_documents') else [])]
    return [f'{k.replace("_", " ")}: {native.plain(v, 120)}' for k, v in f.items() if k in ('page', 'document', 'label', 'version_id', 'editor_revision', 'title', 'proposal_id', 'id', 'operation', 'balloon_id', 'component', 'text') and v is not None]


def HOME_FOLDER():
    """The folder that holds this comic: backups and handoffs go next to it (never into the comic or the program)."""
    return W.root.parent


def layer1_info(handoff_name=''):
    """The prompt for a new Layer 1 conversation. A comic with nothing in it yet gets the new-comic prompt; any other comic
    needs a handoff package first, so that the new conversation continues instead of starting over."""
    from . import layer1
    with LOCK: empty = not PROV and layer1.is_new(W)
    f = {**connection.facts(W.root), 'studio_version': VERSION}
    if empty: return {'variant': 'new', 'prompt': layer1.new_comic(f), 'needs_handoff': False}
    if handoff_name and handoff_name in HANDOFFS: return {'variant': 'existing', 'prompt': layer1.continue_comic(f, handoff_name), 'needs_handoff': False, 'handoff': handoff_name}
    return {'variant': 'existing', 'prompt': None, 'needs_handoff': True}


def close_studio():
    """An orderly end: nothing new begins, and what is being done (also an open decision window) is finished first."""
    CLOSING.set(); _wake_notify(); time.sleep(.2); finish(150)
    if HTTPD: HTTPD.shutdown()


def finish(seconds):
    until = time.time() + seconds
    while ACTIVE[0] and time.time() < until: time.sleep(.05)


def counted(f):
    def run(self):
        with ACTIVE_LOCK: ACTIVE[0] += 1
        try: return f(self)
        finally:
            with ACTIVE_LOCK: ACTIVE[0] -= 1
    return run


class AgentStudio:
    """What the action layer may use of the running Studio."""
    @staticmethod
    def adopt(w, a):
        global W, A
        W, A = w, a
    @staticmethod
    def url(): return f'http://127.0.0.1:{PORT}/'
    editor_status = staticmethod(lambda: editor_status()); open_editor = staticmethod(lambda page, restart=False: open_editor(page, restart)); stop_editor = staticmethod(lambda: stop_editor()); require_no_editor = staticmethod(lambda: require_no_editor())
    @staticmethod
    def editor_agent(page, q):
        """Through the open editor of this page (it holds the page's writer lock), or None."""
        p = CHILD['proc']
        if not (p and p.poll() is None and CHILD['page'] == page): return None
        c = http.client.HTTPConnection('127.0.0.1', EDITOR_PORT, timeout=240)
        try: c.request('POST', '/agent/command', json.dumps(q).encode(), {'Host': f'127.0.0.1:{EDITOR_PORT}', 'X-Agent': CHILD['agent'], 'Content-Type': 'application/json'}); r = c.getresponse(); out = json.loads(r.read())
        except (OSError, ValueError, http.client.HTTPException): raise ValueError('EDITOR_NOT_ANSWERING: look at editor.status and lettering.show before trying again')
        finally: c.close()
        if r.status != 200: raise ValueError(out.get('error', 'REFUSED'))
        return out


class Handler(BaseHTTPRequestHandler):
    timeout = 30  # a request that stops halfway does not hold the Studio

    def agent(self):
        """The agent channel: its own token, no browser, only the action layer."""
        local = self.headers.get('Host') == f'127.0.0.1:{PORT}' and self.headers.get('Origin') is None and self.headers.get('Sec-Fetch-Site') is None
        if local and self.command == 'GET':  # this Studio proves that it knows the token before the agent command sends it
            n = parse_qs(urlparse(self.path).query).get('nonce', [''])[0]
            return self.json({'project_id': W.config['project_id'], 'proof': actions.proof(AGENT_TOKEN, n, W.config['project_id'])}) if re.match(r'^[0-9a-f]{32}$', n) else self.send(403, b'{}')
        if not local or not secrets.compare_digest((self.headers.get('X-Agent') or '').encode('utf-8', 'replace'), AGENT_TOKEN.encode()): return self.send(403, b'{"error":"AGENT_CHANNEL_REFUSED"}')
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size < 64000: raise ValueError('REQUEST_SIZE_INVALID')
            q = request_body(self.rfile.read(size))
            if PROV and actions.OPS.get(q.get('operation'), {}).get('class') not in (actions.READ, actions.PREVIEW) and not PROV.info()['decisions_writable']: raise ValueError('READ_ONLY_PROJECT_PROVIDER')
            cid = connection.check(W.root, q.get('connection'))  # before anything else, also when the command has checked it
            if CLOSING.is_set(): raise ValueError('STUDIO_IS_CLOSING: try again in a moment')
            CONNECT['last'] = time.time()
            def run():
                connection.check(W.root, q.get('connection'))  # it may have been ended while this waited
                if CLOSING.is_set(): raise ValueError('STUDIO_IS_CLOSING: try again in a moment')
                c = actions.Context(W, A, NODE, AgentStudio); c.connection = cid
                return self.json(json.loads(json.dumps(actions.execute(c, q.get('operation'), q.get('arguments'), q.get('project_id')), default=str)))
            if q.get('operation') in actions.SLOW_READS and actions.OPS.get(q['operation']): return run()  # read-only and possibly long: the HUMAN's windows do not wait for it
            with EDITOR_LOCK, LOCK: return run()
        except Exception as ex: self.json({'error': public_error(problems.explain(ex))}, 409)

    def upgrade_close(self):
        """Graceful shutdown requested by upgrade close-studios after HUMAN desktop confirmation.
        Refuses if any browser tab reports unsaved edits or an active task is running."""
        local = self.headers.get('Host') == f'127.0.0.1:{PORT}' and self.headers.get('Origin') is None and self.headers.get('Sec-Fetch-Site') is None
        if not local or not secrets.compare_digest((self.headers.get('X-Agent') or '').encode('utf-8', 'replace'), AGENT_TOKEN.encode()):
            return self.send(403, b'{"error":"AGENT_CHANNEL_REFUSED"}')
        size = int(self.headers.get('Content-Length', '0'))
        if 0 < size <= 4096: self.rfile.read(size)
        st = studio_status(in_self_post=True)
        if st['dirty_tab']:
            return self.json({'closed': False, 'error': 'UNSAVED_BROWSER_EDITS: unsaved edits in open Studio tab', 'status': st}, 409)
        def _busy(lk):
            if lk.acquire(blocking=False): lk.release(); return False
            return True
        if st['active_tasks'] > 0 or _busy(LOCK) or _busy(EDITOR_LOCK):
            return self.json({'closed': False, 'error': 'ACTIVE_TASK_RUNNING: Studio has an active task', 'status': st}, 409)
        threading.Thread(target=close_studio, daemon=True).start()
        return self.json({'closed': True, 'closing': True, 'status': st})

    def wait_news(self):
        """Opt-in local long-poll wakeup for issue #67. Strictly read-only, zero-authority hint, never increments
        ACTIVE[0], and releases immediately on decision commit, toggle OFF, or Studio shutdown."""
        local = self.headers.get('Host') == f'127.0.0.1:{PORT}' and self.headers.get('Origin') is None and self.headers.get('Sec-Fetch-Site') is None
        if not local or not secrets.compare_digest((self.headers.get('X-Agent') or '').encode('utf-8', 'replace'), AGENT_TOKEN.encode()):
            return self.send(403, b'{"error":"AGENT_CHANNEL_REFUSED"}')
        try:
            q = parse_qs(urlparse(self.path).query)
            conn = self.headers.get('X-Connection') or (q.get('connection') or [''])[0]
            connection.check(W.root, conn)
            since = (q.get('since') or ['0'])[0]
            if not re.fullmatch(r'\d{1,12}(\.\d{1,6})?', since): raise ValueError('SINCE_INVALID')
            timeout_s = max(1, min(600, int((q.get('timeout') or ['300'])[0])))
            after = float(since)
        except Exception as ex:
            return self.json({'error': public_error(problems.explain(ex))}, 409)
        def _check_new():
            with LOCK:
                D = decisions_mod.Decisions(W, A)
                d_ids, b_ids, times = [], [], []
                for d in D.list():
                    o = d.get('outcome')
                    if o and round(float(o.get('decided_utc') or 0), 6) > after:
                        d_ids.append(d['request']['id']); times.append(float(o['decided_utc']))
                for b in D.batches():
                    if b.get('complete') and round(float(b.get('finished') or b.get('at') or 0), 6) > after:
                        b_ids.append(b['id']); times.append(float(b.get('finished') or b['at']))
                return d_ids, b_ids, max(times) if times else None
        deadline = time.monotonic() + timeout_s
        while True:
            if CLOSING.is_set():
                return self.json({'woke': False, 'reason': 'STUDIO_CLOSING', 'enabled': decision_wake_enabled(), 'note': 'Studio is closing.'})
            if not decision_wake_enabled():
                return self.json({'woke': False, 'reason': 'SUBSCRIPTION_DISABLED', 'enabled': False, 'note': 'Decision wakeup is OFF in Studio. Use decision.news when the HUMAN returns.'})
            seq = WAKE_SEQ[0]
            d_ids, b_ids, mx = _check_new()
            if d_ids or b_ids:
                return self.json({'woke': True, 'reason': 'DECISION_RECORDED', 'enabled': True, 'decision_ids': d_ids, 'batch_ids': b_ids, 'next': f'{mx:.6f}',
                                  'note': 'Zero-authority hint only: grants no permission. Call decision.news and decision.show to verify live state.'})
            rem = deadline - time.monotonic()
            if rem <= 0:
                return self.json({'woke': False, 'reason': 'TIMEOUT', 'enabled': True, 'next': since, 'note': 'No new decision before timeout.'})
            with WAKE_COND:
                if CLOSING.is_set() or not decision_wake_enabled() or WAKE_SEQ[0] != seq: continue
                WAKE_COND.wait(timeout=min(rem, 15.0))

    def log_message(self, *a): pass

    def send(self, status, data, typ='application/json', sandbox=False):
        self.send_response(status); self.send_header('Content-Type', typ); self.send_header('Cache-Control', 'no-store'); self.send_header('X-Content-Type-Options', 'nosniff'); self.send_header('X-Frame-Options', 'DENY')
        if sandbox: self.send_header('Content-Security-Policy', "sandbox; default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'")  # project files never run script in this origin
        self.end_headers(); self.wfile.write(data)

    def json(self, v, status=200): self.send(status, ws.canonical(v))

    def do_GET(self):
        if self.path.split('?')[0] == '/agent/hello': return self.agent()
        if self.path.split('?')[0] == '/agent/wait-news': return self.wait_news()
        if self.headers.get('Host') != f'127.0.0.1:{PORT}': return self.send(403, b'{}')
        u = urlparse(self.path); p = u.path; q = parse_qs(u.query)
        try:
            if p == '/': SENT[0] += 1; return self.send(200, (WEB / 'studio.html').read_text(encoding='utf-8').replace('__TOKEN__', TOKEN).encode(), 'text/html;charset=utf-8')
            if p in ('/studio.js', '/studio.css'): return self.send(200, (WEB / p[1:]).read_bytes(), 'text/javascript' if p.endswith('js') else 'text/css')
            if p == '/api/project':
                with LOCK:
                    s = W.summary()
                    for pg in s['pages']:
                        try: b = A.brief(pg['id']); pg['review_state'] = b['review_state']; pg['decisions'] = b
                        except Exception as ex: pg['review_state'] = 'DECISION_DATA_ERROR'; pg['decisions'] = {'error': said(ex)}  # one damaged page never hides the others
                s['content_language'] = W.studio.get('content_language') or 'en'
                if PROV:
                    s['provider'] = PROV.info(); s['recorded_pages'] = []
                    try: s['recorded_pages'] = [providers.check_page(x) for x in PROV.pages()]
                    except Exception as ex: s['provider_error'] = said(ex)  # a provider failure never hides the generic pages
                return self.json(s | {'editor': editor_status()})
            if p == '/api/layer1': return self.json(layer1_info((q.get('handoff') or [''])[0]))
            if p == '/handoff-file':
                n = (q.get('name') or [''])[0]; f = HANDOFFS.get(n)
                if not f or not f.is_file(): return self.send(404, b'{}')
                self.send_response(200); self.send_header('Content-Type', 'application/zip'); self.send_header('Content-Disposition', 'attachment; filename="handoff.zip"'); self.send_header('Cache-Control', 'no-store'); self.send_header('X-Content-Type-Options', 'nosniff'); self.end_headers(); self.wfile.write(f.read_bytes()); return None
            if p == '/api/connect': return self.json(connection.ready(W, {'last_used_utc': CONNECT['last'], 'studio_open': True, 'decision_wake': decision_wake_enabled()}))
            if p == '/api/decision-wake': return self.json({'enabled': decision_wake_enabled()})
            if p == '/api/editor': return self.json(editor_status())
            if p == '/api/status': return self.json(studio_status())
            if p == '/api/changes': return self.json({'token': change_token()})  # whether anything in the comic changed since the browser last looked; reads only file sizes and times
            if p == '/api/export/plan':  # read only: which page image each chosen page would be exported from, or why it is missing
                from . import export; g = lambda k: (q.get(k) or [''])[0]
                with LOCK: return self.json(export.plan(W, A, g('version') or 'CURRENT', g('lettering') != '0', [x for x in g('pages').split(',') if x] or None, g('positions') or None))
            if p == '/export-file':  # a finished export, to save where the HUMAN chooses (never a file of the comic)
                from . import export; g = lambda k: (q.get(k) or [''])[0]
                f = export.export_file(HOME_FOLDER(), g('folder'), g('name')); typ = {'.pdf': 'application/pdf', '.zip': 'application/zip', '.cbz': 'application/vnd.comicbook+zip', '.png': 'image/png', '.jpg': 'image/jpeg'}.get(f.suffix.lower(), 'application/octet-stream')
                self.send_response(200); self.send_header('Content-Type', typ); self.send_header('Content-Disposition', 'attachment; filename="' + re.sub(r'[^A-Za-z0-9 ._()-]', '_', f.name) + '"'); self.send_header('Content-Length', str(f.stat().st_size)); self.send_header('Cache-Control', 'no-store'); self.send_header('X-Content-Type-Options', 'nosniff'); self.end_headers()
                with open(f, 'rb') as src:
                    while chunk := src.read(1 << 20): self.wfile.write(chunk)
                return None
            if p == '/api/decisions':
                with LOCK: return self.json(decisions_mod.Decisions(W, A).list())
            if p == '/api/decisions/inbox':  # the same requests, with what the Inbox needs to show: whether each can join a batch, and what it is about
                with LOCK:
                    D = decisions_mod.Decisions(W, A); out = []
                    with W.reading():  # the library is read once for all requests, not once for each (issue #65)
                        for s in D.list():
                            try: own = D.on_its_own(s) if s['state'] == 'OPEN' else None
                            except Exception as ex: own = said(ex)[:200]
                            out.append(s | {'on_its_own': own, 'about': decisions_mod.subject(s['request']) if s['request'].get('kind') in decisions_mod.KINDS else None})
                    return self.json({'requests': out, 'batches': D.batches()})
            if p == '/api/work-order/codex-task':  # text to copy; reads only
                with LOCK: return self.json(codex_task.build(wo_mod.Orders(W), q.get('id', [''])[0]))
            if p == '/art-candidate':
                f = artwork_mod.candidate_file(W, q.get('path', [''])[0]); return self.send(200, f.read_bytes(), 'image/jpeg' if f.suffix == '.jpg' else 'image/png', sandbox=True)
            if p == '/api/start': return self.json(start_info())  # first-start overview (read only)
            if p.startswith('/docs/'):  # the product's own guides, offline, as plain text (fixed allowlist)
                name = p[len('/docs/'):]
                if name not in DOCS: return self.send(404, b'{}')
                return self.send(200, (ws.PRODUCT_ROOT / DOCS[name]).read_bytes(), 'text/plain;charset=utf-8', sandbox=True)
            if p == '/api/story': return self.json(PROV.story() if PROV else W.story())
            if p == '/api/masters': return self.json(PROV.masters() if PROV else W.masters())
            if p in ('/api/documents', '/api/document', '/api/document/text', '/api/document/diff'):  # read only; text is returned as JSON, never rendered as HTML
                from . import documents; S = documents.Store(W.root); g = lambda k: (q.get(k) or [None])[0]
                with LOCK:
                    if p == '/api/documents': return self.json(S.list())
                    if p == '/api/document': return self.json(S.show(g('id')))
                    if p == '/api/document/text': return self.json(S.read(g('id'), g('version')))
                    return self.json(S.diff(g('id'), g('from'), g('to')))
            if p == '/api/page/parse-script':
                from . import authoring; g = lambda k: (q.get(k) or [None])[0]
                with LOCK: return self.json(authoring.parse_scene_script(W.root, g('document'), g('version')))
            if p == '/api/page-preparation':  # read only: what an image work order for a book page would be made from
                from . import production; n = (q.get('book_page') or [''])[0]
                if n and not (n.isascii() and n.isdigit()): raise ValueError('BOOK_PAGE_INVALID: a page number from 1')
                with LOCK: return self.json(production.prepare(W, int(n) if n else None))
            if p in ('/api/production/state', '/api/production/preflight', '/api/numbering', '/api/runs', '/api/run'):  # read only: the production records, compiled and verified now
                from . import preflight, numbering, runs as runs_mod; g = lambda k: (q.get(k) or [None])[0] or None
                with LOCK:
                    if p == '/api/production/state': return self.json(preflight.state(W))
                    if p == '/api/numbering': return self.json(numbering.show(W))
                    if p == '/api/runs': return self.json(runs_mod.Runs(W).list(g('page')))
                    if p == '/api/run': return self.json(runs_mod.Runs(W).show(g('page'), g('run')))
                    lim = g('reference_limit')
                    if lim and not (lim.isascii() and lim.isdigit()): raise ValueError('REFERENCE_LIMIT_INVALID')
                    return self.json(preflight.preflight(W, g('operation'), g('pages'), g('cast'), int(lim) if lim else None, g('note'), g('region'), g('repair_source')))
            if p in ('/api/story/dashboard', '/api/ideas', '/api/document/impact', '/api/project/index', '/api/page/timeline', '/api/reader'):  # read only
                from . import creator; g = lambda k: (q.get(k) or [''])[0]
                with LOCK:
                    if p == '/api/story/dashboard': return self.json(creator.dashboard(W))
                    if p == '/api/ideas': return self.json(creator.ideas(W))
                    if p == '/api/document/impact': return self.json(creator.impact(W, g('id'), g('version')))
                    if p == '/api/project/index': return self.json(creator.index(W))
                    if p == '/api/page/timeline': return self.json(creator.timeline(W, g('page')))
                    return self.json(creator.reader(W))
            if p in ('/api/canon/status', '/api/canon/sweep'):  # read only: advice from the documents, pages and library
                from . import canon
                with LOCK: return self.json(canon.status(W) if p.endswith('status') else canon.sweep(W))
            if p == '/api/lettering/consistency':  # read only: advice from the saved drafts
                from . import consistency
                with LOCK: return self.json(consistency.report(W, (q.get('pages') or [None])[0] or None))
            if p == '/api/run/file':  # an ART image of a run attempt, only while it is exactly the archived bytes (never as HTML)
                from . import runs as runs_mod; g = lambda k: (q.get(k) or [''])[0]
                with LOCK: f = runs_mod.Runs(W).art_file(g('page'), g('run'), g('attempt'), g('file')); data = f.read_bytes()
                return self.send(200, data, 'image/jpeg' if f.suffix.lower() in ('.jpg', '.jpeg') else 'image/png', sandbox=True)
            if p == '/api/history':  # read only: the historical evidence, verified again now
                from . import history; return self.json(history.view(W.root))
            if p == '/api/archive':  # read only: the Creative Archive, historical material (never creative authority)
                from . import archive
                return self.json(archive.view(W, q.get('category', [None])[0] or None, q.get('collection', [None])[0] or None, q.get('show_excluded', [''])[0] == '1'))
            if p == '/provider-asset':
                if not PROV: raise ValueError('NO_PROVIDER')
                f = Path(PROV.asset(q.get('key', [''])[0])); typ = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.svg': 'image/svg+xml'}.get(f.suffix.lower(), 'application/octet-stream')
                return self.send(200, f.read_bytes(), typ, sandbox=True)
            if p == '/api/health': return self.json({'ok': True, 'project_id': W.config['project_id'], 'identity': 'SANDWICH_STUDIO_WORKSPACE/v0.1', 'pages_sent': SENT[0]})
            if p == '/asset':
                f = W.asset_file(q.get('path', [''])[0]); return self.send(200, f.read_bytes(), 'image/jpeg' if f.suffix.lower() in ('.jpg', '.jpeg') else 'image/png', sandbox=True)
            if p == '/api/story/file':  # one Markdown file of a story version or proposal, as plain text (never rendered as HTML)
                return self.send(200, W.story_file(q.get('source', [''])[0], q.get('path', [''])[0]), 'text/plain;charset=utf-8', sandbox=True)
            if p == '/api/work-order/input':  # a border crop or mask of a work order, only while it is exactly what the order was prepared with (never as HTML)
                with LOCK: f = wo_mod.Orders(W).own_input(q.get('id', [''])[0], q.get('path', [''])[0])
                return self.send(200, f.read_bytes(), 'image/png', sandbox=True)
            if p == '/api/work-order/result':  # what HUMAN is asked to accept, shown as text or image (never as HTML)
                with LOCK: f = wo_mod.Orders(W).result_file(q.get('id', [''])[0], q.get('path', [''])[0])
                typ = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}.get(f.suffix.lower(), 'text/plain;charset=utf-8'); return self.send(200, f.read_bytes(), typ, sandbox=True)
            if p == '/api/work-orders':
                with LOCK: return self.json(wo_mod.Orders(W).list())
            parts = p.split('/')
            if len(parts) == 4 and parts[1] == 'api' and parts[2] == 'page':
                with LOCK: pg = W.page(parts[3]); pg['approval'] = A.status(parts[3]); pg['final'] = A.final_status(parts[3])
                pg['decisions_writable'] = PROV.info()['decisions_writable'] if PROV else True
                if PROV: pg['recorded'] = next((providers.check_page(x) for x in PROV.pages() if x.get('lettering_page') == parts[3] or x['id'] == parts[3]), None)
                return self.json(pg)
            if len(parts) == 5 and parts[1] == 'api' and parts[2] == 'page' and parts[4] == 'artwork':
                with LOCK: return self.json(artwork_mod.candidates(W, parts[3]))
            if len(parts) == 5 and parts[1] == 'api' and parts[2] == 'page' and parts[4] == 'combined-review':
                from . import creator
                with LOCK: return self.json(creator.combined_review(W, A, parts[3]))
            if len(parts) == 5 and parts[1] == 'api' and parts[2] == 'page' and parts[4] == 'alternates':
                from . import numbering
                with LOCK: return self.json(numbering.alternates(W, A, parts[3]))
            if len(parts) == 5 and parts[1] == 'api' and parts[2] == 'page' and parts[4] == 'approvals':
                with LOCK: return self.json({'status': A.status(parts[3]), 'history': A.history(parts[3]), 'versions': A.versions(parts[3]),
                                              'final': A.final_status(parts[3]), 'final_history': A.final_history(parts[3]),
                                              'phrases': {'approve': approvals_mod.APPROVE_PHRASE, 'withdraw': approvals_mod.WITHDRAW_PHRASE, 'final': approvals_mod.FINAL_PHRASE}})
            if len(parts) == 6 and parts[1] == 'page' and parts[3] == 'version' and parts[5] in ('REVIEW.png', 'lettering.svg', 'COMPOSITE_400DPI.png'):
                with LOCK: _, folder = A.version(parts[2], parts[4])
                f = folder / parts[5]; return self.send(200, f.read_bytes(), 'image/svg+xml' if f.suffix == '.svg' else 'image/png', sandbox=True)
            if len(parts) == 6 and parts[1] == 'api' and parts[2] == 'page' and parts[4] == 'revision': return self.json(W.saved_revision(parts[3], parts[5]))
            if len(parts) == 6 and parts[1] == 'page' and parts[3] == 'export':
                f = W.export_file(parts[2], parts[4], parts[5]); return self.send(200, f.read_bytes(), 'image/svg+xml' if f.suffix == '.svg' else 'image/png', sandbox=True)
            self.send(404, b'{}')
        except Exception as ex: self.json({'error': public_error(problems.explain(ex))}, 409)

    @counted
    def do_POST(self):
        if self.path == '/agent/action': return self.agent()
        if self.path == '/agent/upgrade-close': return self.upgrade_close()
        if self.headers.get('Host') != f'127.0.0.1:{PORT}' or self.headers.get('X-Session') != TOKEN: return self.send(403, b'{}')
        try:
            if self.headers.get('Origin') != f'http://127.0.0.1:{PORT}' or self.headers.get('Sec-Fetch-Site') != 'same-origin': raise ValueError('HUMAN_UI_ORIGIN_REQUIRED')
            size = int(self.headers.get('Content-Length', '0')); u = urlparse(self.path)
            if u.path == '/human/art-candidate':  # HUMAN picks a local image in the browser; it only becomes a candidate
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                from . import authoring
                if not 0 < size <= authoring.MAX_ART_BYTES: raise ValueError('IMAGE_FILE_TOO_LARGE')
                data = self.rfile.read(size)
                with LOCK: return self.json(artwork_mod.stage(W, data, (parse_qs(u.query).get('name') or ['upload'])[0]))
            if u.path == '/human/document-version':  # the HUMAN saves an edited text as a NEW version; it appoints nothing
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                from . import documents
                if not 0 < size <= documents.MAX_TEXT + 64 * 1024: raise ValueError('REQUEST_SIZE_INVALID')
                body = request_body(self.rfile.read(size))
                if CLOSING.is_set(): raise ValueError('STUDIO_IS_CLOSING')
                if 'actor' in body or not isinstance(body.get('text'), str): raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                with LOCK:
                    S = documents.Store(W.root); text = body['text']
                    if body.get('base_version') and S.read(body.get('id'), body['base_version'])['line_ends'] == 'CRLF': text = text.replace('\r\n', '\n').replace('\n', '\r\n')  # the browser gives LF; the document keeps its line ends
                    return self.json(S.add_version(body.get('id'), text.encode('utf-8'), body.get('label'), 'HUMAN', base_version=body.get('base_version'), source={'kind': 'HUMAN_EDIT'}))
            if u.path in ('/human/story-draft', '/human/document-new', '/human/reference-upload'):  # the HUMAN writes or adds something directly; nothing is appointed or approved
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                from . import authoring, creation
                if not 0 < size <= (authoring.MAX_ART_BYTES if u.path.endswith('upload') else 2 * 1024 * 1024): raise ValueError('REQUEST_SIZE_INVALID')
                data = self.rfile.read(size)
                if CLOSING.is_set(): raise ValueError('STUDIO_IS_CLOSING')
                if u.path.endswith('upload'):
                    q = {k: v[0] for k, v in parse_qs(u.query).items()}
                    with LOCK, authoring.held(W.root): r = creation.reference(W.root, q.get('entity'), data, q.get('name') or 'upload.png', q.get('role'), q.get('label')); reload_workspace(); return self.json(r)
                body = request_body(data)
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                with LOCK, authoring.held(W.root): return self.json(creation.story_draft(W.root, body) if u.path == '/human/story-draft' else creation.document(W.root, body))
            if not 0 < size < 4000: raise ValueError('REQUEST_SIZE_INVALID')
            body = request_body(self.rfile.read(size))
            if CLOSING.is_set(): raise ValueError('STUDIO_IS_CLOSING')
            if self.path in ('/human/character-new', '/human/library-new'):  # a new character, group, place or prop in the library, made by the HUMAN
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                from . import authoring, creation
                with LOCK, authoring.held(W.root): r = (creation.character if self.path == '/human/character-new' else creation.entity)(W.root, body); reload_workspace(); return self.json(r)
            if self.path == '/human/connect':  # the HUMAN binds this project to a new agent conversation; it decides nothing
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                with LOCK:
                    r = connection.ready(W, {})
                    if not r['ready']: raise ValueError(r['problems'][0])
                    if not (CONNECT['code'] and connection.known(W.root, CONNECT['code'])): CONNECT['code'] = connection.make(W)
                    return self.json({'code': CONNECT['code'], 'message': connection.message(W, CONNECT['code']), **r})
            if self.path == '/human/new-ai-chats':  # Continue with new AI chats: the message for a fresh Codex conversation; nothing ends, nothing is decided
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                with LOCK:
                    r = connection.ready(W, {})
                    if not r['ready']: raise ValueError(r['problems'][0])
                    if not (CONNECT['code'] and connection.known(W.root, CONNECT['code'])): CONNECT['code'] = connection.make(W)
                    return self.json({'code': CONNECT['code'], 'message': connection.message(W, CONNECT['code'], continuing=True), **r})
            if self.path in ('/human/handoff-preview', '/human/handoff-create'):  # a context package for a new Layer 1 conversation; it changes nothing in the comic
                from . import handoff
                opts = {'story_text': body.get('story_text') is True, 'documents': body.get('documents') is True, 'previews': body.get('previews') is True, **({'archive': body['archive']} if body.get('archive') else {})}
                with LOCK:
                    if self.path.endswith('preview'): return self.json(handoff.preview(W.root, opts))
                    made = handoff.create(W.root, HOME_FOLDER(), opts); HANDOFFS[made['name']] = Path(made['path'])
                    return self.json({k: v for k, v in made.items() if k != 'path'} | {'folder': 'Sandwich handoffs', 'download': '/handoff-file?name=' + quote(made['name'])})
            if self.path == '/human/backup':  # a backup of this comic beside it; the comic is only read
                from . import backup
                with EDITOR_LOCK, LOCK:
                    made = backup.make(W.root, home=HOME_FOLDER(), in_studio=True)
                    return self.json({k: v for k, v in made.items() if k not in ('backup', 'path')} | {'folder': 'Sandwich backups', 'file': Path(made['backup']).name})
            if self.path == '/human/export':  # the comic or chosen pages as PDF, CBZ, PNG or JPEG, into a new folder in "Sandwich exports" beside the comic; the comic is only read
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                from . import export
                pages = body.get('pages'); pages = [str(x) for x in pages][:500] if isinstance(pages, list) else None
                with LOCK: return self.json(export.make(W, A, HOME_FOLDER(), body.get('format'), body.get('version') or 'CURRENT', body.get('lettering') is not False, pages, body.get('positions') or None, body.get('bleed') is True, int(body.get('quality') or 92)))
            if self.path == '/human/show-export':  # opens the folder of an export in Explorer, on the HUMAN's own desktop; nothing changes
                from . import export
                f = export.export_file(HOME_FOLDER(), body.get('folder'), body.get('name')); os.startfile(str(f.parent)) if os.name == 'nt' else None; return self.json({'shown': True})
            if self.path == '/human/other-comic':  # the first page in a new window: create or continue another comic; this one stays open
                flags = getattr(subprocess, 'CREATE_NEW_CONSOLE', 0)
                q = subprocess.Popen([sys.executable, '-m', 'sandwich_studio', 'open', '--home', str(HOME_FOLDER()), '--welcome'], cwd=str(ws.PRODUCT_ROOT), creationflags=flags)
                return self.json({'started': True, 'process': q.pid})
            if self.path == '/human/disconnect':
                with EDITOR_LOCK, LOCK: connection.end(W); CONNECT.update(code=None, last=None); return self.json(connection.ready(W, {'last_used_utc': None, 'decision_wake': decision_wake_enabled()}))
            if self.path == '/human/decision-wake':
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                with LOCK: return self.json(set_decision_wake(body.get('enabled') is True))
            if self.path == '/human/review':  # prepares the immutable version to look at, if the draft has a preview; never an approval
                ok = not PROV or PROV.info()['decisions_writable']
                with LOCK: return self.json(review.look(W, A, body.get('page'), prepare=ok, decisions=decisions_mod.Decisions(W, A)) | ({} if ok else {'can_approve': False}))
            if self.path == '/human/close-studio':
                threading.Thread(target=close_studio, daemon=True).start(); return self.json({'closing': True})
            if self.path == '/human/tab-status':
                tid = str(body.get('tab_id') or 'default')[:64]
                dirty = bool(body.get('dirty'))
                view = str(body.get('view') or '')[:40]
                tasks = max(0, int(body.get('tasks') or 0))
                with TAB_STATE['lock']:
                    if len(TAB_STATE['tabs']) > 64:
                        now = time.monotonic()
                        TAB_STATE['tabs'] = {k: v for k, v in TAB_STATE['tabs'].items() if now - v['at'] <= TAB_TTL}
                    TAB_STATE['tabs'][tid] = {'dirty': dirty, 'view': view, 'tasks': tasks, 'at': time.monotonic()}
                return self.json({'recorded': True})
            if self.path == '/human/open-lettering': return self.json(open_editor(body['page']))
            if self.path == '/human/restart-lettering': return self.json(open_editor(body['page'], restart=True))
            if self.path == '/human/artwork-preview':
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                page_id = body.get('page')
                with EDITOR_LOCK:
                    open_pg = managed_editor_state()
                    with LOCK: return self.json(artwork_mod.preview(W, page_id, body.get('candidate'), NODE, editor_open=(open_pg == page_id)))
            if self.path == '/human/replace-artwork':
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                page_id = body.get('page'); cand = body.get('candidate')
                with EDITOR_LOCK:
                    open_pg = managed_editor_state()
                    with LOCK:
                        artwork_mod.candidate_file(W, cand)
                        h = W.page(page_id)['lettering']['head']
                        if h is None: raise ValueError('NO_LETTERING_DRAFT: open the page once in the lettering editor first')
                        if body.get('expected_state_hash') != h['hash'] or body.get('expected_revision') != h['revision']:
                            raise ValueError('PREVIEW_IS_STALE: look at the preview again')
                    short_sha = Path(cand).name.split('.')[0][:12]
                    ask_human('Use this replacement artwork in a new draft revision', f'Page: {page_id}', f'Candidate: {short_sha}',
                              'Existing balloons, dialogue, and locks stay intact.', 'Only creates a working draft; SELECTED and FINAL do not change.')
                    if open_pg == page_id:
                        stop_editor()
                        try:
                            with LOCK: res = artwork_mod.apply(W, page_id, body, NODE, confirmed_by_window=True)
                        except Exception:
                            try: open_editor(open_pg)
                            except Exception: pass
                            raise
                        ed_info = open_editor(open_pg)
                        res['editor_restarted'] = True; res['editor'] = ed_info
                        return self.json(res)
                    with LOCK: return self.json(artwork_mod.apply(W, page_id, body, NODE, confirmed_by_window=True))
            if self.path in ('/human/dialogue-revision-preview', '/human/dialogue-revision-apply'):
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                from . import dialogue_revisions as dr_mod
                if self.path.endswith('preview'):
                    with LOCK: return self.json(dr_mod.preview(W, body.get('page'), body.get('ops'), actor='HUMAN', note=body.get('note'), tails=body.get('tails') or None))
                if not isinstance(body.get('change_sha256'), str): raise ValueError('PREVIEW_FIRST: look at what the revision changes before you apply it')
                with EDITOR_LOCK:
                    require_no_editor()
                    with LOCK: return self.json(dr_mod.apply(W, body.get('page'), body.get('ops'), actor='HUMAN', note=body.get('note'), tails=body.get('tails') or None, shown=body['change_sha256']))
            if self.path == '/human/close-lettering': stop_editor(); return self.json(editor_status())
            if self.path == '/human/page-review':
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT: this project records its decisions itself')
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')  # no request may name its own actor
                op = body.get('operation'); page = body.get('page')
                if op != 'PREPARE_PAGE_REVIEW':
                    if op not in PAGE_QUESTIONS: raise ValueError('OPERATION_NOT_AUTHORIZED')
                    W.page(page); v = body.get('version_id'); c = A.version(page, v)[0] if op == 'APPROVE_PAGE_VERSION' else None; ask_human(PAGE_QUESTIONS[op], f'Page: {page}', *([f'Revision: {c["editor_revision"]}'] if c else []), f'Version: {v}', *entered(op == 'APPOINT_FINAL_PAGE', body, body.get('acknowledge_visual_findings'), c and c['checks']))
                with LOCK:
                    if op == 'PREPARE_PAGE_REVIEW': return self.json(A.prepare(page, body.get('expected_state_hash'), body.get('expected_revision')))
                    if op == 'APPROVE_PAGE_VERSION': return self.json(A.apply(page, body, 'APPROVE', 'HUMAN_UI'))
                    if op == 'WITHDRAW_PAGE_APPROVAL': return self.json(A.apply(page, body, 'WITHDRAW', 'HUMAN_UI'))
                    if op == 'APPOINT_FINAL_PAGE': return self.json(A.appoint_final(page, body, 'HUMAN_UI'))
                raise ValueError('OPERATION_NOT_AUTHORIZED')
            if self.path in ('/human/story', '/human/work-order', '/human/decision', '/human/decisions', '/human/pages-approve', '/human/decide', '/human/numbering-proposal', '/human/document-appoint-request', '/human/reference-ruling-request') and PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
            if self.path == '/human/story':  # appointing a story source is a HUMAN decision (browser channel only)
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                if body.get('operation') != 'CONFIRM_STORY_PROPOSAL': raise ValueError('OPERATION_NOT_AUTHORIZED')
                if body.get('confirmation') != story_mod.CONFIRM_PHRASE: raise ValueError('STORY_CONFIRMATION_PHRASE_REQUIRED')
                ask_human('Appoint this story proposal as the project story source', f'Title: {next((p["manifest"]["project_title"] for p in (W.story_versions() or {}).get("proposals", []) if p["proposal_id"] == body.get("proposal_id")), "unknown")}', f'Proposal: {body.get("proposal_id")}')
                with LOCK: return self.json(story_mod.Store(W.root).confirm(body.get('proposal_id'), body.get('base_version'), body.get('acknowledge_consequences'), 'HUMAN_LOCAL_BROWSER_SESSION'))
            if self.path == '/human/work-order':  # review / authorize / reject / accept a work order (browser channel only)
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                if body.get('operation') == 'PREPARE_FOLLOWUP':
                    with LOCK: return self.json(wo_mod.Orders(W).prepare_followup(body.get('id'), actor='HUMAN'))
                if body.get('operation') not in ('PREPARE', 'PREPARE_BATCH'):  # preparing decides nothing; the HUMAN still reviews and authorizes each order
                    if body.get('operation') not in ORDER_QUESTIONS: raise ValueError('OPERATION_NOT_AUTHORIZED')
                    if body['operation'] != 'REJECT': body.pop('reason', None)
                    reason = body.get('reason')
                    if reason is not None and not (isinstance(reason, str) and len(reason) <= 200 and reason.isprintable()): raise ValueError('REASON_INVALID: one line, up to 200 characters')
                    o = wo_mod.Orders(W).show(body.get('id'))['order']; ask_human(ORDER_QUESTIONS[body['operation']], f'Work order: {o["id"]}', f'Operation: {o["operation"]}', f'Page: {o["scope"]["page"] or "-"}', *([f'Reason: {body["reason"]}'] if body['operation'] == 'REJECT' and body.get('reason') else []))
                with LOCK: return self.json(wo_mod.Orders(W).human(body))
            if self.path in ('/human/idea', '/human/checkpoint'):  # the HUMAN adds an idea or records a checkpoint; neither decides anything
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                from . import authoring, creator
                with LOCK, authoring.held(W.root): return self.json(creator.add_idea(W.root, body.get('text'), 'HUMAN') if self.path == '/human/idea' else creator.checkpoint(W.root, body.get('page'), body.get('label'), 'HUMAN'))
            if self.path == '/human/page-new':  # the HUMAN makes a page from their own artwork and lines of the appointed story; it is a draft, nothing is approved
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                from . import authoring
                g = lambda k: body.get(k) if isinstance(body.get(k), str) and body.get(k) else None
                with EDITOR_LOCK, LOCK:
                    artwork_mod.candidate_file(W, g('art_asset'))  # only an image the HUMAN just chose, exactly as staged
                    late = []
                    try:
                        with authoring.held(W.root): r = authoring.add_page(W.root, g('page'), g('title'), art_asset=g('art_asset'), dialogue=g('dialogue'), from_plan=body.get('from_plan') is True, panels=g('panels'), assign=g('assign'), script_document=g('script_document'), script_entries=body.get('script_entries'), script_sha256=g('script_sha256'))
                    finally:  # also when it failed after the page was committed: the Studio shows what the project file says
                        try: reload_workspace()
                        except (OSError, ValueError): late.append(1)
                    return self.json(dict(r, note='The page is saved, but the project could not be read again at this moment. Reload; if the page is missing, restart the Studio.') if late else r)
            if self.path == '/human/archive':  # the HUMAN keeps, notes, curates or collects archive items, or switches automatic archiving; nothing is decided
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                from . import archive, authoring
                op = body.get('operation')
                with LOCK, authoring.held(W.root):  # this Studio already holds the project's writer lease
                    if op == 'KEEP': return self.json(archive.keep(W.root, 'HUMAN', body.get('category'), body.get('title'), body.get('items') or None, summary=body.get('summary') or None, rationale=body.get('rationale') or None, rights=body.get('rights') or None))
                    if op == 'SETTING': return self.json(archive.set_automatic(W.root, 'HUMAN', body.get('automatic')))
                    if op in ('NOTE', 'EXCLUDE', 'INCLUDE', 'COLLECT', 'UNCOLLECT'): return self.json(archive.curate(W.root, 'HUMAN', op, body.get('target'), text=body.get('text') or None, collection=body.get('collection') or None))
                raise ValueError('ARCHIVE_ACTION_UNKNOWN')
            if self.path == '/human/reference-ruling-request':  # the HUMAN asks to rule on a reference; it is answered under Decisions like every other
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                with LOCK: s = decisions_mod.Decisions(W, A).create('REFERENCE_RULING', {k: str(body.get(k) or '') for k in ('entity', 'sha256', 'role', 'ruling', 'reason')}, 'HUMAN')
                return self.json({'id': s['request']['id'], 'state': s['state']})
            if self.path == '/human/document-appoint-request':  # the HUMAN asks to appoint a version; it is answered under Decisions like every other
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                with LOCK: s = decisions_mod.Decisions(W, A).create('DOCUMENT_APPOINT', {'document': str(body.get('id')), 'version_id': str(body.get('version_id'))}, 'HUMAN')
                return self.json({'id': s['request']['id'], 'state': s['state']})
            if self.path == '/human/propose-script-from-page':  # creates a candidate SCENE_SCRIPT version from exact page wording; never auto-appoints
                if PROV and not PROV.info()['decisions_writable']: raise ValueError('DECISIONS_READ_ONLY_FOR_THIS_PROJECT')
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                from . import creator
                with LOCK: return self.json(creator.propose_script_from_page(W, A, body.get('page'), body.get('document'), label=body.get('label') or None, source_version=body.get('source_version') or 'CURRENT', actor='HUMAN'))
            if self.path == '/human/decision':  # the HUMAN answers what an agent asked
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                body.pop('dialogue_shown', None)  # set here only, from what the window shows
                with LOCK:
                    r = decisions_mod.Decisions(W, A).check(body); shown = r['facts']
                    if r['kind'] == 'DIALOGUE_REVISION' and body['answer'] == 'CONFIRM':  # made again now, with the places the HUMAN chose: the window asks exactly this
                        from . import dialogue_revisions as dr_mod
                        now = dr_mod.confirmation(W, shown, body.get('tails') or None); shown = dict(shown, **{k: now[k] for k in ('summary', 'lines', 'chosen', 'change_sha256')}); body['dialogue_shown'] = now['change_sha256']
                if body['answer'] == 'REQUEST_CHANGES':
                    rs = body.get('revision_scope') or {}
                    scope_line = f"Revision scope: {rs['kind']}" + (f" ({', '.join(rs.get('panels') or [])})" if rs.get('panels') else '') if rs.get('kind') else None
                    ask_human(f'Request changes on work order {r["facts"]["id"]}', *decision_facts(r['facts']), *([scope_line] if scope_line else []), *([f'Preserve: {body["preserve"]}'] if body.get('preserve') else []), *([f'Change: {body["change"]}'] if body.get('change') else []), 'This preserves the submitted result in history and records your feedback. It does not approve the result or authorize a follow-up work order.', f'Request: {r["id"]}')
                else:
                    ask_human(sentence(('' if body['answer'] == 'CONFIRM' else 'Decline the request to ') + r['question']), *decision_facts(shown), *(entered(r['kind'] == 'PAGE_FINAL', body, body.get('acknowledge_findings'), A.version(r['facts']['page'], r['facts']['version_id'])[0]['checks'] if r['kind'] == 'PAGE_SELECT' else None) if body['answer'] == 'CONFIRM' else []), *([f'Reason: {body["reason"]}'] if body.get('reason') else []), f'Request: {r["id"]}')
                def unlock_lettering(f, rid): require_no_editor(); return artwork_mod.unlock_component(W, f, rid)
                unlock_lettering.require_no_editor = require_no_editor
                with EDITOR_LOCK, LOCK: return self.json(json.loads(json.dumps(decisions_mod.Decisions(W, A).answer(body, unlock_lettering), default=str)))
            if self.path == '/human/decisions':  # the HUMAN answers an exact selection of requests with one confirmation; each is answered and recorded on its own
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                with LOCK: reqs = decisions_mod.Decisions(W, A).selection(body)
                n, yes = len(reqs), body['answer'] == 'CONFIRM'
                what = (f'Confirm these {n} decisions' if n > 1 else 'Confirm this decision') if yes else (f'Decline these {n} requests' if n > 1 else 'Decline this request')
                shown = {i.get('id'): i for i in body['items']}
                notes = lambda r: ('; ' + '; '.join(entered(False, shown[r['id']], None, A.version(r['facts']['page'], r['facts']['version_id'])[0]['checks']))) if yes and r['kind'] == 'PAGE_SELECT' else ''
                first = lambda fs: [x for x in fs if x.startswith(('ruling:', 'operation:', 'label:', 'book pages:'))] + [x for x in fs if not x.startswith(('ruling:', 'operation:', 'label:', 'book pages:', 'file:'))]  # what is decided comes first; a file path last
                with LOCK: lines = [f'{k + 1}. {r["id"]}: {sentence(r["question"])}: {native.plain("; ".join(first(decision_facts(r["facts"]))[:3]), 170)}{native.plain(notes(r), 60)}' for k, r in enumerate(reqs)]
                lines += ['', 'Each one is checked again before it is recorded. One that has changed since is skipped, and nothing is decided for it.']
                ask_human(what, *lines); asked = '\n'.join([what + '?', '', *lines])
                def unlock_lettering(f, rid): require_no_editor(); return artwork_mod.unlock_component(W, f, rid)
                @contextlib.contextmanager
                def locked():
                    with EDITOR_LOCK, LOCK: yield
                return self.json(json.loads(json.dumps(decisions_mod.Decisions(W, A).batch(body, asked, unlock_lettering, locked), default=str)))
            if self.path == '/human/pages-approve':  # the HUMAN approves the exact page versions they selected and saw in Pages, with one window (issue #62)
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                D = decisions_mod.Decisions(W, A)
                with LOCK:
                    shown = D.pages_shown(body.get('items'))
                    lines = [f"{k + 1}. Page {a['page']} \"{native.plain(W.page(a['page'])['title'], 60)}\": revision {f['editor_revision']}, version {f['version_id'][:16]}{native.plain('; ' + '; '.join(entered(False, {'shown': True}, None, A.version(a['page'], a['version_id'])[0]['checks'])), 80) if entered(False, {'shown': True}, None, A.version(a['page'], a['version_id'])[0]['checks']) else ''}" for k, (a, f) in enumerate(shown)]
                n = len(shown); what = f'Approve these {n} pages as SELECTED' if n > 1 else 'Approve this page as SELECTED'
                lines += ['', 'Each page is checked again before it is recorded. A page that has changed since is skipped, and nothing is decided for it. This is not FINAL.']
                ask_human(what, *lines); asked = '\n'.join([what + '?', '', *lines])
                @contextlib.contextmanager
                def locked():
                    with EDITOR_LOCK, LOCK: yield
                return self.json(json.loads(json.dumps(D.pages_approve(shown, asked, None, locked), default=str)))
            if self.path == '/human/decide':  # the HUMAN decides directly what they are looking at: one window; the request and its answer are filed together
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                kind, args = body.get('kind'), body.get('arguments')
                if kind not in decisions_mod.DIRECT or not isinstance(args, dict) or not all(isinstance(v, str) and len(v) <= 200 for v in args.values()): raise ValueError('DIRECT_DECISION_NOT_AVAILABLE')
                if kind == 'PAGE_NUMBERING' and set(args) != {'proposal'}: raise ValueError('DIRECT_DECISION_NOT_AVAILABLE')
                D = decisions_mod.Decisions(W, A)
                with LOCK: f = D.facts(kind, args)
                ask_human(sentence(decisions_mod.KINDS[kind]), *decision_facts(f))
                with EDITOR_LOCK, LOCK: return self.json(json.loads(json.dumps(D.direct(kind, args, f), default=str)))
            if self.path == '/human/numbering-proposal':  # the HUMAN arranges the book: a proposal to look at, decided with /human/decide; nothing moves before that
                if 'actor' in body: raise ValueError('HUMAN_BROWSER_CHANNEL_REQUIRED')
                from . import numbering
                if body.get('replace_page') and body.get('alternate_page'):
                    with LOCK: r = numbering.propose_alternate_swap(W, body['replace_page'], body['alternate_page'], reason=body.get('reason') or '', actor='HUMAN')
                    return self.json({'proposal': r['proposal_sha256'], 'changes': r['changes'], 'reserved': r['reserved']})
                if not isinstance(body.get('numbers'), str) or not isinstance(body.get('reason'), str): raise ValueError('NUMBERING_PROPOSAL_INVALID')
                with LOCK: r = numbering.propose(W, numbers_text=body['numbers'], reason=body['reason'], actor='HUMAN')
                return self.json({'proposal': r['proposal_sha256'], 'changes': r['changes'], 'reserved': r['reserved']})
            raise ValueError('ENDPOINT_NOT_ALLOWED')
        except Exception as ex: self.json({'error': public_error(problems.explain(ex)), **({'decision_state': getattr(ex, 'decision_state', 'NOT_RECORDED' if isinstance(ex, (ValueError, OSError)) and self.path.endswith('review') or isinstance(ex, ValueError) else 'UNKNOWN')} if self.path in ('/human/page-review', '/human/decision', '/human/decide') else {})}, 409)


def main(argv=None):
    from . import cli  # doctor, story, character, reference, art, page, work-order
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in cli.COMMANDS: return cli.main(argv)
    ap = argparse.ArgumentParser(prog='sandwich-studio', description='Sandwich Studio local workspace (experimental, one project).',
                                 epilog='More commands: ' + ', '.join(cli.COMMANDS) + ' (python -m sandwich_studio <command> --help). Guides: OPERATIONS.md.')
    sub = ap.add_subparsers(dest='cmd')
    i = sub.add_parser('init', help='create a new project folder (never overwrites)')
    i.add_argument('--project', required=True); i.add_argument('--id'); i.add_argument('--name'); i.add_argument('--demo', action='store_true', help='create the fictional demo "The Kettle Lighthouse"')
    s = sub.add_parser('serve', help='start the local Studio for one project')
    s.add_argument('--project', required=True); s.add_argument('--port', type=int, default=47870); s.add_argument('--editor-port', type=int, default=None); s.add_argument('--node', default=None); s.add_argument('--provider', default=None, help='optional read-only project provider module (kept outside the product)'); s.add_argument('--show', action='store_true', help='show the Studio in the browser')
    o = sub.add_parser('open', help='start the Studio for one comic and show it in the browser (Start-Sandwich-Studio.cmd)'); o.add_argument('--project'); o.add_argument('--home'); o.add_argument('--port', type=int, default=None); o.add_argument('--no-browser', action='store_true'); o.add_argument('--welcome', action='store_true', help='show the first page: create a new comic or continue an existing one')
    a = ap.parse_args(argv)
    if a.cmd == 'init':
        try:
            if a.demo: dest = project_init.demo(a.project, a.id or 'KETTLE_LIGHTHOUSE_DEMO', a.name or 'The Kettle Lighthouse')
            else:
                if not a.id or not a.name: raise project_init.InitError('PROJECT_ID_AND_NAME_REQUIRED (or use --demo)')
                dest, _ = project_init.skeleton(a.project, a.id, a.name)
        except Exception as ex: print(f'sandwich-studio init: {said(ex)}', file=sys.stderr); return 2
        print(f'Project created: {dest}'); return 0
    if a.cmd == 'open': return launch.main(a)
    if a.cmd != 'serve': ap.print_help(); return 2
    global W, A, PROV, PORT, EDITOR_PORT, NODE, HTTPD
    def cannot(text):
        START['error'] = text
        if not START['window']: print('sandwich-studio: cannot start: ' + text, file=sys.stderr)
        return 2
    try:
        W = ws.Workspace(a.project); A = approvals_mod.Approvals(W); PROV = providers.load(a.provider, W.root) if a.provider else None; PORT = a.port; EDITOR_PORT = a.editor_port or a.port + 1; NODE = a.node; from . import dialogue_revisions; dialogue_revisions.NODE = NODE
        if PORT == EDITOR_PORT: raise ValueError('EDITOR_PORT_MUST_DIFFER')
    except Exception as ex: return cannot(problems.explain(ex, a.project, startup=True))
    try: httpd = ExclusiveHTTPServer(('127.0.0.1', PORT), Handler)
    except OSError as ex: return cannot(f'PORT_IN_USE: 127.0.0.1:{PORT} ({said(ex)})')
    try: take_writer_lease(W)
    except Exception as ex: httpd.server_close(); return cannot(problems.explain(ex, a.project, startup=True))
    W = ws.Workspace(a.project); A = approvals_mod.Approvals(W)  # as it stands after recovery
    atexit.register(stop_editor)
    ch = W.within(W.path('cache', 'cache') / actions.CHANNEL, 'agent channel'); approvals_mod.atomic(ch, ws.canonical({'port': PORT, 'token': AGENT_TOKEN}))
    artwork_mod.recover_drafts(W)  # finish a draft step that a crash interrupted
    from . import authoring
    for x in (authoring.complete_fonts(W)[1] if PROV is None else []): print(f"sandwich-studio: {x['page']}: bold and italic are not available yet ({x['why']}). It is tried again at the next start.", file=sys.stderr, flush=True)
    print(f'Sandwich Studio · {W.studio["display_name"]} ({W.config["project_id"]})\nOpen http://127.0.0.1:{PORT}/  (Ctrl+C to stop; the project is saved continuously)', flush=True)
    HTTPD = httpd; CLOSING.clear(); CLOSED.clear(); handler = launch.closing(close_studio, CLOSED) if START['window'] else None
    if START['window']: print('Keep this window open while you work. To stop: "Close Studio" in the browser, or close this window.', flush=True)
    if a.show: threading.Thread(target=launch.show, args=(PORT,), daemon=True).start()
    try: httpd.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        CLOSING.set(); _wake_notify(); finish(150); stop_editor(); httpd.server_close()  # the address answers until everything is finished or refused
        try: ch.unlink()
        except OSError: pass
        if START['window']: print('Sandwich Studio is closed. Your work is saved.', flush=True)
        CLOSED.set(); del handler
    return 0
