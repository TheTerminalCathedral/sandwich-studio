"""Connect Codex: one project, chosen by the HUMAN in the open Studio, is bound to what an agent may work on.

The HUMAN presses "Connect Codex" and pastes the message into a new conversation. It carries a connection code. Every
agent operation and every command that changes a project must bring that code, and it is checked before anything is
opened, recovered, locked or written. The code fits exactly one project id in exactly one folder, and only while the
program version that made it is the one in use. The project keeps a hash of the code, never the code, so an agent that
strays into another project cannot pick up a code there. A copy, a restored or a moved folder is another place.

It prevents work in the wrong comic. It is not a password, not proof of identity and not an approval; a program that
runs freely as the same Windows user can still do what that user can do (SECURITY.md)."""
import hashlib, json, os, re, secrets, time
from pathlib import Path
from sandwich_lettering import safe_files
from sandwich_lettering.english import said
from . import workspace as ws
from .version import VERSION, is_link

FILE, SCHEMA, MAX = 'AGENT_CONNECTION.json', 'SANDWICH_AGENT_CONNECTION/v1', 8
CODE = re.compile(r'^SC-([0-9A-F]{8})-([0-9A-F]{24})\Z')
HOW = 'Ask the HUMAN to open the right comic in Sandwich Studio, press "Connect AI Assistant" and paste the message here. Do not look for another project.'


class ConnectError(ValueError):
    pass


def need(ok, code):
    if not ok: raise ConnectError(code)


def tag(root, project_id):
    from sandwich_lettering.project import place
    return place(root, project_id)


def facts(root):
    """What this folder says it is. Reads one file; writes nothing."""
    c = json.loads((Path(root) / 'sandwich-project.json').read_text(encoding='utf-8')); pid = c.get('project_id') if isinstance(c, dict) else None
    need(isinstance(pid, str) and re.match(r'^[A-Z][A-Z0-9_]{2,47}\Z', pid) is not None, 'PROJECT_FILE_DAMAGED: sandwich-project.json has no usable project id')
    s = c.get('studio') if isinstance(c.get('studio'), dict) else {}; name = s.get('display_name') or c.get('title') or pid
    return {'project_id': pid, 'name': ''.join(x if x.isprintable() else ' ' for x in str(name))[:120], 'folder': Path(root).name}


def here(f): return f'{f["name"]} ({f["project_id"]}, folder "{f["folder"]}")'


def path(root): return Path(root) / 'cache' / FILE


def records(root):
    """The connections this project knows. A missing, linked or damaged file knows none."""
    p = path(root)
    try:
        if is_link(p) or is_link(p.parent) or p.stat().st_size > 65536: return []
        d = json.loads(p.read_text(encoding='utf-8')); return [x for x in d['connections'] if isinstance(x, dict) and isinstance(x.get('sha256'), str) and x['sha256'].isascii()] if d.get('schema') == SCHEMA else []
    except (OSError, ValueError, KeyError, TypeError, AttributeError): return []


def short(code): return hashlib.sha256(code.encode()).hexdigest()[:12].upper()


def save(w, rows): safe_files.put(w.within(w.path('cache', 'cache') / FILE, 'agent connection'), ws.canonical({'schema': SCHEMA, 'connections': rows[-MAX:]}))


def make(w):
    """A new code for this project. Only the HUMAN's Studio calls this."""
    pid = w.config['project_id']; code = f'SC-{tag(w.root, pid)}-{secrets.token_hex(12).upper()}'
    save(w, [*records(w.root), {'sha256': hashlib.sha256(code.encode()).hexdigest(), 'version': VERSION, 'project_id': pid, 'made_utc': time.time()}]); return code


def end(w): save(w, [])


def known(root, code):
    h = hashlib.sha256(code.encode()).hexdigest(); return next((x for x in records(root) if secrets.compare_digest(x['sha256'], h)), None)


def check(root, code):
    """Refuse, before anything is written, unless `code` was made for exactly this project in this folder."""
    f = facts(root)
    need(code not in (None, ''), f'CONNECTION_REQUIRED: you are in {here(f)}. Nothing was changed. {HOW}')
    m = CODE.match(code) if isinstance(code, str) else None; need(m is not None, f'CONNECTION_INVALID: this is not a connection code. Nothing was changed. {HOW}')
    need(m.group(1) == tag(root, f['project_id']), f'WRONG_PROJECT: the connection was made for another comic, or for another place than this folder. You are in {here(f)}. Nothing was changed. {HOW}')
    need(not is_link(path(root).parent) and not is_link(path(root)), 'LINK_REFUSED: the cache folder of this project, or its connection file, is a link. Nothing was changed.')
    r = known(root, code); need(r is not None and r.get('project_id') == f['project_id'], f'CONNECTION_STALE: this connection to {here(f)} has ended. Nothing was changed. {HOW}')
    need(r.get('version') == VERSION, f'CONNECTION_VERSION_MISMATCH: the connection was made with Sandwich Studio {str(r.get("version"))[:40]}, but this is {VERSION}. Nothing was changed. Ask the HUMAN to open this comic in the Sandwich Studio they use now, press "Connect AI Assistant" and paste the message into this conversation: it continues, nothing of the comic is lost, and nothing is installed again (issue #71).')
    return short(code)


def ready(w, active):
    """Can an agent be connected now? Looks only; never contains a code."""
    from . import actions
    from .version import identity
    i = identity(ws.PRODUCT_ROOT); problems = []
    try: actions.check_active(w.root)
    except ValueError as ex: problems.append(said(ex))
    if not (ws.PRODUCT_ROOT / 'scripts' / 'studio.ps1').is_file(): problems.append('SCRIPT_MISSING: scripts/studio.ps1')
    if not (ws.PRODUCT_ROOT / 'AGENTS.md').is_file(): problems.append('GUIDE_MISSING: AGENTS.md')
    if i['identity'] and not i['verified']: problems.append('PROGRAM_CHANGED: the program files differ from their release')
    return {**facts(w.root), 'project_folder': str(w.root), 'studio_version': VERSION, 'program_folder': str(ws.PRODUCT_ROOT), 'program_identity': i['identity'], 'program_verified': i['verified'],
            'agents_md': 'present' if (w.root / 'AGENTS.md').is_file() else 'missing', 'operations': len(actions.OPS), 'connections': len([r for r in records(w.root) if r.get('version') == VERSION]), 'ready': not problems, 'problems': problems, **active}


def message(w, code, continuing=False):
    """The first message for a new conversation. It gives no authority beyond what the HUMAN then asks for. `continuing`:
    the person continues this comic in a fresh conversation (Continue with new AI chats). Which conversations they use is
    theirs to decide; the Studio does not know or manage them."""
    f = facts(w.root); name = f['name'].replace('"', "'"); script = f'{ws.PRODUCT_ROOT}\\scripts\\studio.ps1'; script = "'" + script.replace("'", "''") + "'" if set('$`') & set(script) else f'"{script}"'; cmd = 'powershell -ExecutionPolicy Bypass -File ' + script
    return '\n'.join([
        f'Help me with my comic "{name}" in Sandwich Studio {VERSION}.', '',
        *(['This is a fresh conversation for an existing comic. Do not start it over: its story, pages and my decisions are recorded in the Studio.',
           'Start with the status command below, then ask me what to continue. When I ask for a summary, run handoff.prepare.', ''] if continuing else []),
        f'Project: {f["project_id"]}', f'Project folder: {w.root}', f'Studio program folder: {ws.PRODUCT_ROOT}', f'Connection: {code}', '',
        'If this conversation already works on this comic (for example from before an upgrade or a rollback), continue it: from now on use only this',
        'program folder and this connection, and read its AGENTS.md and AGENT-ACTIONS.md again. If it worked on another comic, stop and tell me.', '',
        '1. Read AGENTS.md, AGENT-ACTIONS.md, and .agents/skills/sandwich-studio/SKILL.md in the Studio program folder, and AGENTS.md in the project folder if it is there.',
        '2. From the project folder, run:', f'   {cmd} --connection {code} status',
        '3. Tell me in one line which comic and which Studio version it answers. If that is not the project above, or it is refused, stop and tell me. Do not look for another project.',
        '4. Then wait for what I ask. Add --connection to every command. An operation that changes something also needs',
        f'   project_id={f["project_id"]} and "instruction=<my words>" (see AGENT-ACTIONS.md). The shape, for a read and for a change:',
        f'   {cmd} --connection {code} run document.list',
        f'   {cmd} --connection {code} run <operation> project_id={f["project_id"]} "instruction=<my words>" <arguments>',
        '   A read needs neither. If a command is refused, read its error: it says what is missing. Never guess another project id.',
        '   Keep your normal sandbox; do not ask for full access. If a permission is missing, tell me which one.',
        '5. When you have changed a page, save a preview and prepare the review for me. Only I approve, in Sandwich Studio.',
        '6. Beyond pages, you can help me develop the comic itself: ideas, story, visual style, characters and concept art, and keep its significant creative history (docs/CREATIVE-DEVELOPMENT.md in the Studio program folder).', ''])
