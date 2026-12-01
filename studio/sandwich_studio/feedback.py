"""The last check before Codex submits a product feedback issue or comment to the public Sandwich Studio repository
(docs/feedback/CODEX-FEEDBACK.md). It reads only: the draft, the comics in the home folder (with the write-free reader of
the handoff) and the permission file in `Sandwich feedback`. It writes nothing, sends nothing and uses no network. It
never decides that a report should be made; it only says whether a checked title and body may go.

`ready` is true only when the creator's one-time permission is ON, the title (for an issue) has the form's prefix, and
the title and body contain nothing that this check recognizes as private: paths, the user's folder name, the names, ids,
folders and story titles of the comics, their character, scene and page names, connection codes, tokens, keys and e-mail
addresses. When any of those names cannot be read, it is not ready (it fails closed). Passing it does not prove that
the text is clean: it cannot recognize story text, dialogue or descriptions of artwork, and Codex still reads every line."""
import json, re
from pathlib import Path
from .handoff import NOT_RECORDED, RULES, HandoffError, Reader, is_unknown, need

FOLDER = 'Sandwich feedback'
PERMISSION = 'FEEDBACK-PERMISSION.txt'
ON = 'Sandwich Studio feedback permission: ON'
OFF = 'Sandwich Studio feedback permission: OFF'
PREFIXES = ('Bug: ', 'Feature: ')
MAX_DRAFT, MAX_TITLE = 64 * 1024, 200
SPECIAL = {'sandwich backups', 'sandwich handoffs', FOLDER.casefold()}
EMAIL = re.compile(r'(?i)(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b')
HOME_PATH = re.compile(r'(?i)(?<![A-Za-z0-9])(?:[\\/](?:Users|home)[\\/]|(?:Users|home)\\)(?!<)[^\\/\s"\'`<>|]+')  # \Users\<name>, /home/<name>
PLACEHOLDER = re.compile(r'<[^<>\\/\r\n]*>(?:[\\/](?:<[^<>\\/\r\n]*>|\.\.\.|Sandwich (?:Studio|feedback|backups|handoffs)'
                         r'|sandwich-studio-[A-Za-z0-9.<>-]*|\.venv|Scripts|python(?:\.exe)?|studio\.ps1))*[\\/]?(?=$|\s|[.,;:)\'"`](?:\s|$))')
SYSTEM = re.compile(r'(?i)^[A-Za-z]:[\\/](?:Program Files(?: \(x86\))?|Windows)(?:[\\/]|$)')
ARTICLE = re.compile(r'(?i)^(?:the|a|an)\s+')


def permission(home):
    """'on', 'off' (the file exists but does not say ON) or 'missing'. Reads one file."""
    p = Path(home) / FOLDER / PERMISSION
    if not p.is_file(): return 'missing'
    try: first = p.read_text(encoding='utf-8-sig').splitlines()[:1]
    except (OSError, UnicodeError): return 'off'
    return 'on' if first and first[0].strip() == ON else 'off'


def comics(home):
    """The comic folders directly in the home folder (a folder with sandwich-project.json), as the launcher sees them."""
    try: return sorted(d for d in Path(home).iterdir() if d.is_dir() and not d.name.startswith('.') and d.name.casefold() not in SPECIAL and (d / 'sandwich-project.json').is_file())
    except OSError: return []


def _story_names(m, out, people):
    if not isinstance(m, dict): return
    for k in ('project_title', 'draft_id'): out.append(m.get(k))
    for c in m.get('characters') or []:
        if isinstance(c, dict): out += [c.get('name'), c.get('id')]; people.append(c.get('name'))
    for s in (m.get('scenes') or []) + (m.get('page_plan') or []):
        if isinstance(s, dict): out.append(s.get('title'))


def terms(project):
    """(names, unread): names that identify the comic or the person, and what could not be read. Read only with the
    write-free reader of the handoff; when the comic cannot be read as a whole, its project file is read alone."""
    p = Path(project).resolve(); out, unread, people = [p.name], [], []
    parts = [x.casefold() for x in p.parts]
    for key in ('users', 'home'):
        if key in parts and parts.index(key) + 1 < len(p.parts) - 1: out.append(p.parts[parts.index(key) + 1])
    try:
        r = Reader(p); c = r.comic(); st = r.config.get('studio') if isinstance(r.config.get('studio'), dict) else {}
        out += [c['name'], c['id']]
        story = st.get('story') if isinstance(st.get('story'), dict) else {}
        out.append(story.get('title'))
        cast = r.characters(False)
        if is_unknown(cast) and cast.get('reason') != NOT_RECORDED: unread.append('characters')
        for m in cast.get('items', []) if isinstance(cast, dict) else []: out += [m.get('name'), m.get('id')]; people.append(m.get('name'))
        pages = r.config.get('pages') if isinstance(r.config.get('pages'), dict) else {}
        out += [x.get('title') for x in pages.values() if isinstance(x, dict)]
        s = r.story(False)
        if is_unknown(s.get('appointed')) and s['appointed'].get('reason') != NOT_RECORDED: unread.append('appointed story')
        _story_names(getattr(r, 'manifest', None), out, people)
        waiting = s.get('proposals_waiting')
        if is_unknown(waiting): unread.append('story proposals')
        for w in waiting if isinstance(waiting, list) else []:
            try: _story_names(r.json(f"sources/story/proposals/{w['proposal_id']}/story-handoff.json")[0], out, people)
            except (OSError, ValueError, KeyError, TypeError): unread.append('story proposal')
    except (OSError, ValueError, KeyError, TypeError):
        unread.append('the comic')
        try:
            c = json.loads((p / 'sandwich-project.json').read_text(encoding='utf-8'))
            st = c.get('studio') if isinstance(c.get('studio'), dict) else {}
            out += [c.get('project_id'), c.get('title'), st.get('display_name')]
        except (OSError, ValueError, AttributeError): pass
    names = set()
    for t in out:
        if not isinstance(t, str) or '[removed ' in t or t == NOT_RECORDED: continue
        t = ' '.join(t.split())
        for x in (t, ARTICLE.sub('', t)): names.add(x)
    for c in [x for x in people if isinstance(x, str) and '[removed ' not in x and x != NOT_RECORDED]:  # each word of a character's name: "Ottilie" of "Ottilie Brask"
        names.update(w for w in re.findall(r'[^\W\d_]{3,}', c) if w.casefold() not in {'the', 'and'})
    return sorted((t for t in names if len(t) >= 3), key=str.casefold), sorted(set(unread))


def _path_ok(line, m):
    if SYSTEM.match(m.group(0)): return True  # C:\Program Files\nodejs\... names no person
    rest = line[m.end():]
    return m.group(0).rstrip('\\/').casefold().endswith(('users', 'home')) and PLACEHOLDER.match(rest) is not None


def problems(text, avoid=()):
    """[{kind, line, column}] for everything private this check recognizes. Line 0 is the title. Placeholders such as
    C:\\Users\\<you>\\... pass; a name matches across spaces and line breaks."""
    found, lines = [], text.split('\n')
    def at(pos):
        n = text.count('\n', 0, pos); return n + 1, pos - (text.rfind('\n', 0, pos) + 1) + 1
    for n, line in enumerate(lines, 1):
        for rx, kind in RULES:
            for m in rx.finditer(line):
                if kind == 'path' and _path_ok(line, m): continue
                found.append({'kind': kind, 'line': n, 'column': m.start() + 1})
        for rx, kind in ((EMAIL, 'e-mail address'), (HOME_PATH, 'user folder')):
            for m in rx.finditer(line): found.append({'kind': kind, 'line': n, 'column': m.start() + 1})
    for t in avoid:
        rx = r'(?i)(?<![^\W_])' + r'\s+'.join(re.escape(w) for w in t.split()) + r'(?![^\W_])'
        for m in re.finditer(rx, text):
            if text[m.start() - 1:m.start()] == '<' and text[m.end():m.end() + 1] == '>': continue  # the placeholder <my comic>
            ln, col = at(m.start()); found.append({'kind': 'name of a comic or the person', 'line': ln, 'column': col})
    seen, out = set(), []
    for x in sorted(found, key=lambda x: (x['line'], x['column'], x['kind'])):
        if (x['kind'], x['line'], x['column']) not in seen: seen.add((x['kind'], x['line'], x['column'])); out.append(x)
    return out


def check(draft, project=None, home=None, title=None, comment=False):
    d = Path(draft)
    need(d.is_file(), 'FEEDBACK_DRAFT_MISSING: there is no draft file there. Nothing was changed.')
    raw = d.read_bytes()
    need(len(raw) <= MAX_DRAFT, f'FEEDBACK_DRAFT_TOO_LARGE: a draft is at most {MAX_DRAFT // 1024} KB. Shorten it. Nothing was changed.')
    try: text = raw.decode('utf-8-sig').replace('\r\n', '\n')
    except UnicodeError: raise HandoffError('FEEDBACK_DRAFT_NOT_TEXT: the draft must be UTF-8 text. Nothing was changed.') from None
    need(project is None or Path(project).is_dir(), 'PROJECT_NOT_FOUND: there is no comic folder there. Nothing was changed.')
    need(home is not None or project is not None, 'USAGE: give --project (the comic) or --home (the folder that holds "Sandwich feedback"). Nothing was changed.')
    home = Path(home).resolve() if home is not None else Path(project).resolve().parent
    found, names, unread = [], set(), []
    for c in {*comics(home), *([Path(project).resolve()] if project is not None else [])}:
        if d.resolve().is_relative_to(c): found.append({'kind': 'the draft is inside a comic; keep it outside', 'line': 0, 'column': 0})
        n, u = terms(c); names.update(n); unread += [f'{x} of comic folder {len(unread) + 1}' for x in u]
    if comment: need(title is None, 'USAGE: a comment has no title. Nothing was changed.')
    elif title is None: found.append({'kind': 'no title was checked: give the exact issue title with --title', 'line': 0, 'column': 0})
    else:
        need(len(title) <= MAX_TITLE and '\n' not in title, f'FEEDBACK_TITLE_INVALID: a title is one line of at most {MAX_TITLE} characters. Nothing was changed.')
        if not title.startswith(PREFIXES): found.append({'kind': 'the title must start with "Bug: " or "Feature: "', 'line': 0, 'column': 0})
        found += [dict(x, line=0) for x in problems(title, sorted(names))]
    found += problems(text, sorted(names))
    if unread: found.append({'kind': 'names could not be checked: ' + ', '.join(sorted(set(unread))), 'line': 0, 'column': 0})
    allowed = permission(home); ready = allowed == 'on' and not found
    note = ('ready: the permission is ON and this check found nothing private. Submit exactly this title and this file. Read every line yourself first; this check cannot recognize story text, dialogue or descriptions of artwork.'
            if ready else 'Do not submit. The creator has not turned on the feedback permission (docs/feedback/CODEX-FEEDBACK.md).' if allowed != 'on'
            else 'Do not submit yet. Rewrite what is listed (line 0 is the title) and check again. If names could not be checked, show the HUMAN this one report and submit only after their yes.')
    return {'permission': allowed, 'kind': 'comment' if comment else 'issue', 'problems': found, 'ready': ready, 'note': note}


def register(sub):
    fp = sub.add_parser('feedback', help='check a product feedback draft before it is submitted (reads only)').add_subparsers(dest='sub', required=True)
    x = fp.add_parser('check', help='is the permission ON, and do the title and draft contain anything private this check recognizes?')
    x.add_argument('--draft', required=True, help='the issue body or the comment, as a UTF-8 file outside the comic')
    g = x.add_mutually_exclusive_group(); g.add_argument('--title', help='the exact issue title'); g.add_argument('--comment', action='store_true', help='the draft is a follow-up comment')
    x.add_argument('--project', help='the comic the report comes from')
    x.add_argument('--home', help='the folder that holds the comics and "Sandwich feedback" (default: the folder that holds the comic)')


def run(a):
    import sys
    from . import problems as _problems
    try: out = check(a.draft, a.project, a.home, a.title, a.comment)
    except Exception as ex:
        print(f'sandwich-studio {a.cmd}: {_problems.explain(ex)}', file=sys.stderr); return 2
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0
