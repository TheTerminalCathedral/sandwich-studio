"""Command line for setup, authoring and Codex work orders. Every command prints JSON on success and a single
`sandwich-studio <command>: <CODE>: detail` line on failure (exit code 2). None of these commands can approve, select,
finalize, appoint a story source, authorize or accept anything: those are HUMAN decisions in the Studio browser."""
import argparse, json, os, sys
from pathlib import Path
from . import problems

COMMANDS = ('doctor', 'story', 'character', 'reference', 'art', 'page', 'history', 'document', 'master', 'runs', 'work-order', 'version', 'upgrade', 'project-note', 'agent', 'backup', 'import', 'handoff', 'layer1', 'feedback')


def main(argv):
    ap = argparse.ArgumentParser(prog='python -m sandwich_studio')
    sub = ap.add_subparsers(dest='cmd', required=True)
    from . import backup as _backup, handoff as _handoff, feedback as _feedback
    _backup.register(sub); _handoff.register(sub); _feedback.register(sub)
    d = sub.add_parser('doctor', help='check this installation (and optionally a project); reads only'); d.add_argument('--project'); d.add_argument('--port', type=int, default=47870)
    st = sub.add_parser('story', help='story handoff packages').add_subparsers(dest='sub', required=True)
    x = st.add_parser('validate', help='validate a handoff package folder (no project needed)'); x.add_argument('--package', required=True)
    x = st.add_parser('import', help='import a package as a PROPOSAL (not an appointment)'); x.add_argument('--project', required=True); x.add_argument('--package', required=True)
    x = st.add_parser('status', help='appointed source, proposals and their differences'); x.add_argument('--project', required=True)
    ch = sub.add_parser('character', help='characters (masters)').add_subparsers(dest='sub', required=True)
    x = ch.add_parser('add'); x.add_argument('--project', required=True); x.add_argument('--id', required=True); x.add_argument('--name', required=True); x.add_argument('--role'); x.add_argument('--description')
    x = ch.add_parser('from-story', help='add the appointed story\'s characters that are missing (never overwrites)'); x.add_argument('--project', required=True)
    rf = sub.add_parser('reference', help='character reference images').add_subparsers(dest='sub', required=True)
    x = rf.add_parser('add'); x.add_argument('--project', required=True); x.add_argument('--character', required=True); x.add_argument('--file', required=True); x.add_argument('--role', help='for example IDENTITY or DESIGN: the file is a CANDIDATE for it'); x.add_argument('--label')
    ms = sub.add_parser('master', help='characters and their files with roles (see docs/MASTERS.md)').add_subparsers(dest='sub', required=True)
    x = ms.add_parser('import-check', help='check a master package (reads only)'); x.add_argument('--package', required=True)
    x = ms.add_parser('import', help='import characters and files with roles (decides nothing)'); x.add_argument('--project', required=True); x.add_argument('--package', required=True)
    rn = sub.add_parser('runs', help='production runs and attempts of a page (see docs/RUNS.md)').add_subparsers(dest='sub', required=True)
    x = rn.add_parser('list', help='the runs of a page'); x.add_argument('--project', required=True); x.add_argument('--page', required=True)
    x = rn.add_parser('show', help='one run with its attempts, verified'); x.add_argument('--project', required=True); x.add_argument('--page', required=True); x.add_argument('--run', required=True)
    x = rn.add_parser('import-check', help='check a run package (reads only)'); x.add_argument('--project', required=True); x.add_argument('--package', required=True)
    x = rn.add_parser('import', help='keep existing runs as read-only history (decides nothing)'); x.add_argument('--project', required=True); x.add_argument('--package', required=True)
    ar = sub.add_parser('art', help='local artwork').add_subparsers(dest='sub', required=True)
    x = ar.add_parser('import', help='copy a local PNG/JPEG into the project (the original is never changed)'); x.add_argument('--project', required=True); x.add_argument('--file', required=True)
    pg = sub.add_parser('page', help='pages').add_subparsers(dest='sub', required=True)
    x = pg.add_parser('add', help='new page from artwork + dialogue of the appointed story')
    x.add_argument('--project', required=True); x.add_argument('--page', required=True); x.add_argument('--title', required=True)
    g = x.add_mutually_exclusive_group(required=True); g.add_argument('--art'); g.add_argument('--art-asset'); g.add_argument('--work-order', help='an accepted PAGE_ARTWORK_FROM_DIRECTION work order for this page')
    x.add_argument('--panels', help='x,y,w,h;x,y,w,h in artwork pixels (default: one panel = whole artwork)')
    g2 = x.add_mutually_exclusive_group(required=True); g2.add_argument('--dialogue', help='comma-separated story dialogue ids'); g2.add_argument('--from-plan', action='store_true')
    x.add_argument('--assign', help='DIALOGUE_ID=P2,... (default: all in P1)')
    x = pg.add_parser('import-check', help='check an import package for an existing lettering page (reads only; see docs/IMPORT-CONTRACT.md)'); x.add_argument('--package', required=True); x.add_argument('--project', help='also check it against this project')
    x = pg.add_parser('import-existing', help='import an existing lettering page from an import package as a TEST_ONLY draft (approves nothing)'); x.add_argument('--project', required=True); x.add_argument('--package', required=True)
    hi = sub.add_parser('history', help='historical evidence kept in a project (never a Studio decision; see docs/HISTORY-STORE.md)').add_subparsers(dest='sub', required=True)
    x = hi.add_parser('import-check', help='check a history package (reads only)'); x.add_argument('--package', required=True)
    x = hi.add_parser('import', help='keep a history package as evidence in a project (approves and makes current nothing)'); x.add_argument('--project', required=True); x.add_argument('--package', required=True)
    x = hi.add_parser('show', help='the project\'s history by subject, verified again (reads only)'); x.add_argument('--project', required=True); x.add_argument('--subject', help='TYPE:ID, for example PAGE:PAGE_001')
    dc = sub.add_parser('document', help='versioned documents: scripts, story bible, maps, notes, CANON (see docs/DOCUMENTS.md)').add_subparsers(dest='sub', required=True)
    x = dc.add_parser('import-check', help='check a document package (reads only)'); x.add_argument('--package', required=True)
    x = dc.add_parser('import', help='import existing versions byte for byte (appoints nothing)'); x.add_argument('--project', required=True); x.add_argument('--package', required=True)
    x = dc.add_parser('list', help='the documents (reads only)'); x.add_argument('--project', required=True); x.add_argument('--category', help='only the CANON documents of a category: STORY, CHARACTERS, SYSTEMS, WORLD, VISUAL')
    x = dc.add_parser('show', help='one document and its versions (reads only)'); x.add_argument('--project', required=True); x.add_argument('--id', required=True)
    x = dc.add_parser('diff', help='two versions compared (reads only)'); x.add_argument('--project', required=True); x.add_argument('--id', required=True); x.add_argument('--from', required=True); x.add_argument('--to', required=True)
    x = dc.add_parser('page-map', help='the pages of a page map (reads only)'); x.add_argument('--project', required=True); x.add_argument('--id', required=True); x.add_argument('--version')
    wo = sub.add_parser('work-order', help='Codex work orders (agent side only)').add_subparsers(dest='sub', required=True)
    x = wo.add_parser('prepare'); x.add_argument('--project', required=True); x.add_argument('--operation', required=True); x.add_argument('--page'); x.add_argument('--note'); x.add_argument('--language', help='language of the result, for example en or fr (default: the language of the project)'); x.add_argument('--book-page', type=int, help='for PAGE_ARTWORK_FROM_DIRECTION and COMPOSITION_PROPOSAL: the book page'); x.add_argument('--cast', help='characters whose reference images Codex gets: ID or ID/LOOK label, comma-separated'); x.add_argument('--reference-limit', type=int, help='how many images the image tool accepts in one call'); x.add_argument('--region', help='for PANEL_REPAIR: x,y,w,h in artwork pixels or a panel id such as P3'); x.add_argument('--repair-source', help='for PANEL_REPAIR with a region: an earlier artwork of the page (a project path) to repair the region from'); x.add_argument('--panels', help='for PANEL_BORDER: P1,P3 (default: all panels)'); x.add_argument('--border-style', help='for PANEL_BORDER: a style id of the catalog'); x.add_argument('--intensity', type=int, help='for PANEL_BORDER: an intensity of the style'); x.add_argument('--size-fit', action='store_true', default=None, help='for PANEL_BORDER: allow returns of the same proportions')
    for name in ('list', 'show', 'start', 'validate'):
        x = wo.add_parser(name); x.add_argument('--project', required=True)
        if name != 'list': x.add_argument('--id', required=True)
    x = wo.add_parser('submit'); x.add_argument('--project', required=True); x.add_argument('--id', required=True); x.add_argument('--result', required=True)
    for g, names in ((st, ('import',)), (ch, ('add', 'from-story')), (rf, ('add',)), (ar, ('import',)), (pg, ('add', 'import-existing')), (hi, ('import',)), (dc, ('import',)), (ms, ('import',)), (wo, ('prepare', 'start', 'submit', 'validate'))):
        for name in names: g.choices[name].add_argument('--connection', help='the code from Connect AI Assistant in the Studio: it names the project this may change')
    ag = sub.add_parser('agent', help='project operations for AI assistants and other agents (use scripts/studio.ps1)'); ag.add_argument('--started-in', required=True); ag.add_argument('--project', help='project folder name, when several are here'); ag.add_argument('--connection', help='the code from Connect AI Assistant in the Studio')
    agx = ag.add_subparsers(dest='sub', required=True); agx.add_parser('status', help='where this project stands and what is waiting'); agx.add_parser('list', help='every operation')
    x = agx.add_parser('describe', help='one operation'); x.add_argument('operation'); x = agx.add_parser('run', help='run one operation: key=value ...'); x.add_argument('operation'); x.add_argument('arguments', nargs='*'); x.add_argument('--json-file', help='arguments as a JSON file instead')
    x = agx.add_parser('wait-news', help='wait for a HUMAN decision when opt-in wakeup is ON (issue #67)'); x.add_argument('--since', default='0'); x.add_argument('--timeout', type=int, default=300)
    v = sub.add_parser('version', help='name and verify an installed or unpacked version (reads only)'); v.add_argument('--install', help='product folder (default: this one)')
    pn = sub.add_parser('project-note', help='write SANDWICH-STUDIO.md into a project so a fresh AI assistant can find its way (never overwrites)'); pn.add_argument('--project', required=True); pn.add_argument('--connection', help='the code from Connect AI Assistant in the Studio: it names the project this may change'); pn.add_argument('--create-agents', action='store_true', help='also create AGENTS.md, only if the project has none')
    up = sub.add_parser('upgrade', help='side-by-side upgrade of the program; see UPGRADE.md').add_subparsers(dest='sub', required=True)
    x = up.add_parser('verify-package', help='check an unpacked release (reads only)'); x.add_argument('--package', required=True); x.add_argument('--expect-identity', required=True)
    x = up.add_parser('preflight', help='what would happen; changes nothing'); x.add_argument('--from', dest='old', required=True); x.add_argument('--project', required=True, action='append'); x.add_argument('--snapshot', action='append', help='the snapshot folder planned for each --project, in the same order: checked as the snapshot would check it (nothing is written)')
    x = up.add_parser('snapshot', help='verified copy of a project into a new folder'); x.add_argument('--project', required=True); x.add_argument('--to', required=True)
    x = up.add_parser('select', help='make this installation the active one (needs the typed confirmation of the HUMAN)'); x.add_argument('--home', required=True); x.add_argument('--from', dest='old', required=True); x.add_argument('--project', required=True, action='append'); x.add_argument('--snapshot', required=True, action='append'); x.add_argument('--expect-identity', required=True); x.add_argument('--confirm', default='')
    x = up.add_parser('verify', help='compare a project with its snapshot (reads only)'); x.add_argument('--project', required=True); x.add_argument('--snapshot', required=True)
    x = up.add_parser('restore', help='copy a snapshot into a new folder'); x.add_argument('--snapshot', required=True); x.add_argument('--to', required=True)
    x = up.add_parser('rollback', help='make the previous installation active again (needs the typed confirmation of the HUMAN)'); x.add_argument('--home', required=True); x.add_argument('--confirm', default='')
    x = up.add_parser('status', help='which installation is active (reads only)'); x.add_argument('--home', required=True)
    x = up.add_parser('close-studios', help='close running Studios in a home folder safely before an upgrade'); x.add_argument('--home', required=True)
    if argv and argv[0] == 'agent':  # one JSON object, also for a wrong command line; --project is accepted anywhere
        argv = list(argv)
        if '--from-launcher' in argv:  # scripts/studio.ps1: words arrive exactly, and nobody else names the start folder
            try: given = json.loads(__import__('base64').b64decode(os.environ.get('SANDWICH_AGENT_ARGS', '')).decode('utf-8')); argv = ['agent', '--started-in', os.environ['SANDWICH_AGENT_STARTED'], *[str(x) for x in given]] if argv == ['agent', '--from-launcher'] and isinstance(given, list) else ['agent']
            except (ValueError, KeyError): argv = ['agent']
        if sum(x.startswith('--s') and not x.startswith('--since') for x in argv) != 1: argv = ['agent']  # nobody else names the start folder
        for word in ('--project', '--connection'):
            if word in argv[:-1]: k = argv.index(word); v = argv[k:k + 2]; del argv[k:k + 2]; argv[1:1] = v
        try: a = ap.parse_args(argv)
        except SystemExit as ex:
            if ex.code: print(json.dumps({'ok': False, 'error': 'USAGE', 'detail': 'status | list | describe <operation> | run <operation> key=value ... [--json-file FILE] [--project NAME] --connection CODE'}))
            return ex.code
    else: a = ap.parse_args(argv)
    if a.cmd == 'agent': return agent(a)
    if a.cmd in ('backup', 'import'): return _backup.run(a)
    if a.cmd in ('handoff', 'layer1'): return _handoff.run(a)
    if a.cmd == 'feedback': return _feedback.run(a)
    try: out = run(a)
    except Exception as ex:
        print(f'sandwich-studio {a.cmd}: {problems.explain(ex)}', file=sys.stderr); return 2
    print(json.dumps(out, indent=1, ensure_ascii=False, default=str)); return 0 if not (isinstance(out, dict) and out.get('overall') in ('BLOCKED', 'INTEGRITY_OR_MIGRATION_FAILURE', 'UNEXPECTED_APPLICATION_CHANGE', 'RECOVERABLE_INCOMPLETE_TRANSACTION')) else 1


def read_json_file(f):
    from . import actions
    actions.need(f.is_file() and f.stat().st_size < 60000, 'JSON_FILE_INVALID: not found or too large')
    try: return json.loads(f.read_bytes().decode('utf-8-sig'))
    except ValueError: raise actions.ActionError('JSON_FILE_INVALID: save one JSON object as UTF-8')


def agent(a):
    """Always one JSON object on standard output; exit code 0 or 2."""
    from . import actions, connection, problems
    root = None; code = a.connection
    try:
        if a.sub == 'list': out = {'ok': True, **{k: v for k, v in actions.catalog().items() if k != 'operations'}, 'operations': {n: f"[{o['class']}] {o['does']}" for n, o in actions.catalog()['operations'].items()}, 'next': 'describe <operation>'}
        elif a.sub == 'describe':
            o = actions.catalog()['operations'].get(a.operation); actions.need(o is not None, 'OPERATION_UNKNOWN: see list'); out = {'ok': True, 'operation': a.operation, **o}
        else:
            root = actions.locate(a.started_in, a.project); pid = json.loads((root / 'sandwich-project.json').read_text(encoding='utf-8'))['project_id']; args = {}
            if a.sub == 'run':
                if a.json_file: f = actions.plain_path(str(Path(a.started_in).resolve() / a.json_file), 'json-file'); args = read_json_file(f); actions.need(isinstance(args, dict), 'ARGUMENTS_INVALID')
                for x in a.arguments:
                    k, sep, v = x.partition('='); actions.need(bool(sep) and k.isidentifier() and k not in args, 'ARGUMENTS_INVALID: use key=value, each once, quoted as a whole ("instruction=two words"). Text with double quotes: write all arguments as a JSON object in a file and use --json-file'); args[k] = v
                for k in actions.PATHS:  # relative to where the agent was started
                    if isinstance(args.get(k), str) and args[k] and not Path(args[k]).is_absolute(): args[k] = str(Path(a.started_in).resolve() / args[k])
                given = args.pop('project_id', None); own = args.pop('connection', None); actions.need(not (own and code and own != code), 'CONNECTION_GIVEN_TWICE: give one connection'); code = code or own; connection.check(root, code); cls = actions.OPS.get(a.operation, {}).get('class')
                actions.need(cls in (None, 'READ', 'PREVIEW') or given is not None, f'PROJECT_ID_REQUIRED: pass project_id={pid} to confirm that this is the project you mean')
                pid = given or pid
            f = connection.facts(root)
            if a.sub == 'status' and not code: out = {'ok': True, 'operation': 'project.status', 'project_id': f['project_id'], 'result': {'connected': False, **f, 'studio_version': actions.VERSION, 'what_next': connection.HOW}}  # names the project; opens nothing
            elif a.sub == 'wait-news':
                out = actions.wait_news(root, code, since=a.since, timeout=a.timeout)
            else:
                out = actions.call(root, 'project.status' if a.sub == 'status' else a.operation, args, pid, code)
                if a.sub == 'status': out['result'] = {'connected': True, **out['result']}
            out = {'you_are_in': f'{connection.here(f)} - Sandwich Studio {actions.VERSION}', **out, 'project_folder': root.name}
        print(json.dumps(out, indent=1, ensure_ascii=False, default=str)); return 0
    except Exception as ex:
        code, _, detail = problems.explain(ex, root).partition(':'); print(json.dumps({'ok': False, 'error': code.strip()[:200] or type(ex).__name__, 'detail': detail.strip()[:600], 'next': 'Look at the current state (status, page.show, lettering.show) before trying again.', **problems.guide(code.strip())}, indent=1, ensure_ascii=False)); return 2


def run(a):
    if hasattr(a, 'connection'):  # before the project is opened; one folder, named once
        from . import actions, connection
        a.project = str(Path(a.project).resolve()); actions.check_active(a.project); connection.check(a.project, a.connection)
    if a.cmd in ('version', 'upgrade', 'project-note'):  # standard library only: these also work before the new version is installed
        from . import upgrade
        return upgrade.run(a)
    from . import authoring, story, work_orders, workspace as ws
    if a.cmd == 'doctor':
        from . import doctor; return doctor.run(a.project, a.port)
    if a.cmd == 'story':
        if a.sub == 'validate':
            m, files = story.read_package(a.package)
            return {'valid': True, 'package_id': story.package_id(files), 'draft': [m['draft_id'], m['handoff_version']], 'declared_human_confirmation': m['human_confirmation'],
                    'missing_optional': story.missing_optional(m), 'note': 'Valid is not approved. Import creates a proposal; HUMAN appoints it in the Studio.'}
        if a.sub == 'import':
            w = authoring.open_project(a.project); return story.Store(w.root).propose(a.package, actor='CLI_AGENT')
        if a.sub == 'status':
            w = ws.Workspace(a.project); v = w.story_versions() or {'current': None, 'proposals': [], 'versions': []}
            return {'current': v['current'] and {'version_id': v['current']['version_id'], 'title': v['current']['manifest']['project_title']},
                    'proposals': [{'proposal_id': p['proposal_id'], 'state': p['state'], 'draft': [p['manifest']['draft_id'], p['manifest']['handoff_version']], 'diff': p['diff'], 'consequences': p['consequences']} for p in v['proposals']],
                    'versions': [x['version_id'] for x in v['versions']]}
    if a.cmd == 'character':
        if a.sub == 'add': return authoring.add_character(a.project, a.id, a.name, a.role, a.description)
        return authoring.characters_from_story(a.project)
    if a.cmd == 'reference': return authoring.add_reference(a.project, a.character, a.file, a.role, a.label)
    if a.cmd == 'master':
        from . import masters; return masters.run(a)
    if a.cmd == 'runs':
        from . import runs; return runs.run(a)
    if a.cmd == 'art': return authoring.import_art(a.project, a.file)
    if a.cmd == 'page' and a.sub in ('import-check', 'import-existing'):
        from . import import_contract; return import_contract.run(a)
    if a.cmd == 'document':
        from . import documents; return documents.run(a)
    if a.cmd == 'history':
        from . import history; return history.run(a)
    if a.cmd == 'page': return authoring.add_page(a.project, a.page, a.title, art=a.art, art_asset=a.art_asset, panels=a.panels, dialogue=a.dialogue, from_plan=a.from_plan, assign=a.assign, work_order=a.work_order)
    if a.cmd == 'work-order':
        w = ws.Workspace(a.project); o = work_orders.Orders(w)
        if a.sub == 'prepare': return o.prepare(a.operation, a.page, a.note, actor='CLI_AGENT', language=a.language, book_page=a.book_page, cast=a.cast, reference_limit=a.reference_limit, region=a.region, repair_source=a.repair_source, panels=a.panels, border_style=a.border_style, intensity=a.intensity, size_fit=a.size_fit)
        if a.sub == 'list': return o.list()
        if a.sub == 'show': return o.show(a.id)
        if a.sub == 'start': return o.start(a.id, actor='CLI_AGENT')
        if a.sub == 'submit': return o.submit(a.id, a.result, actor='CLI_AGENT')
        if a.sub == 'validate': return o.validate(a.id)
    raise ValueError('UNKNOWN_COMMAND')
