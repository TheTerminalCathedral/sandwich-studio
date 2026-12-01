"""The last check before Codex submits a product feedback issue to the public Sandwich Studio repository
(docs/feedback/CODEX-FEEDBACK.md). It reads only: the draft, the comic's `sandwich-project.json` and the permission
file in `Sandwich feedback`. It writes nothing, sends nothing and uses no network. It never decides that a report should
be made; it only says whether a draft may go.

`ready` is true only when the creator's one-time permission is ON and the draft contains nothing that this check
recognizes as private: paths, the user's folder name, the comic's name, story title, character and page names,
connection codes, tokens, keys and e-mail addresses. Passing it does
not prove that the draft is clean. Codex still reads every line, as the guide says."""
import json, re
from pathlib import Path
from .handoff import NOT_RECORDED, RULES, HandoffError, need

FOLDER = 'Sandwich feedback'
PERMISSION = 'FEEDBACK-PERMISSION.txt'
ON = 'Sandwich Studio feedback permission: ON'
MAX_DRAFT = 64 * 1024
EMAIL = re.compile(r'(?i)(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b')
HOME_PATH = re.compile(r'(?i)(?<![A-Za-z0-9])(?:Users|home)[\\/](?!<)[^\\/\s"\'`<>|]+')  # \Users\<name> also without a drive


def permission(home):
    """'on', 'off' (the file exists but does not say ON) or 'missing'. Reads one file."""
    p = Path(home) / FOLDER / PERMISSION
    if not p.is_file(): return 'missing'
    try: first = p.read_text(encoding='utf-8-sig').splitlines()[:1]
    except (OSError, UnicodeError): return 'off'
    return 'on' if first and first[0].strip() == ON else 'off'


def terms(project):
    """Names that identify the comic or the person: the comic's name, id, folder and story title, its character names
    and ids, its page titles, and the user folder above it. Read with the write-free reader of the handoff."""
    from .handoff import Reader
    p = Path(project).resolve()
    r = Reader(p)
    try:
        c = r.comic(); st = r.config.get('studio') if isinstance(r.config.get('studio'), dict) else {}
        out = [c['name'], c['id'], p.name]
        story = st.get('story') if isinstance(st.get('story'), dict) else {}
        if isinstance(story.get('title'), str): out.append(story['title'])
        cast = r.characters(False)
        for m in cast.get('items', []) if isinstance(cast, dict) else []: out += [m.get('name'), m.get('id')]
        pages = r.config.get('pages') if isinstance(r.config.get('pages'), dict) else {}
        out += [x.get('title') for x in pages.values() if isinstance(x, dict)]
    except (OSError, ValueError, KeyError, TypeError) as ex: raise HandoffError(f'PROJECT_NOT_READABLE: {type(ex).__name__}. Nothing was changed.') from None
    out = [t for t in out if isinstance(t, str) and '[removed ' not in t and t != NOT_RECORDED]
    parts = [x.casefold() for x in p.parts]
    for key in ('users', 'home'):
        if key in parts and parts.index(key) + 1 < len(p.parts): out.append(p.parts[parts.index(key) + 1])
    return sorted({t.strip() for t in out if isinstance(t, str) and len(t.strip()) >= 3}, key=str.casefold)


def problems(text, avoid=()):
    """[{kind, line}] for everything private this check recognizes. Placeholders such as C:\\Users\\<you>\\... pass."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        for rx, kind in RULES:
            for m in rx.finditer(line):
                if kind == 'path' and line[m.end():m.end() + 1] == '<' and m.group(0).rstrip('\\/').casefold().endswith(('users', 'home')):
                    continue  # C:\Users\<you>\... is the placeholder the guide asks for
                found.append({'kind': kind, 'line': n})
        if EMAIL.search(line): found.append({'kind': 'e-mail address', 'line': n})
        if HOME_PATH.search(line): found.append({'kind': 'user folder', 'line': n})
        for t in avoid:
            if re.search(r'(?i)(?<![A-Za-z0-9])' + re.escape(t) + r'(?![A-Za-z0-9])', line): found.append({'kind': 'name of the comic or the person', 'line': n})
    seen, out = set(), []
    for x in found:
        if (x['kind'], x['line']) not in seen: seen.add((x['kind'], x['line'])); out.append(x)
    return out


def check(draft, project=None, home=None):
    d = Path(draft)
    need(d.is_file(), 'FEEDBACK_DRAFT_MISSING: there is no draft file there. Nothing was changed.')
    raw = d.read_bytes()
    need(len(raw) <= MAX_DRAFT, f'FEEDBACK_DRAFT_TOO_LARGE: a draft is at most {MAX_DRAFT // 1024} KB. Shorten it. Nothing was changed.')
    try: text = raw.decode('utf-8-sig')
    except UnicodeError: raise HandoffError('FEEDBACK_DRAFT_NOT_TEXT: the draft must be UTF-8 text. Nothing was changed.') from None
    need(home is not None or project is not None, 'USAGE: give --project (the comic) or --home (the folder that holds "Sandwich feedback"). Nothing was changed.')
    home = Path(home) if home is not None else Path(project).resolve().parent
    allowed = permission(home)
    found = problems(text, terms(project) if project is not None else ())
    return {'permission': allowed, 'problems': found, 'ready': allowed == 'on' and not found,
            'note': 'ready means: the permission is ON and this check found nothing private. Read every line yourself before submitting; this check cannot recognize story text, dialogue or descriptions of artwork.'
            if allowed == 'on' else 'Do not submit. The creator has not turned on the feedback permission (docs/feedback/CODEX-FEEDBACK.md). Keep the draft and ask once.'}


def register(sub):
    fp = sub.add_parser('feedback', help='check a product feedback draft before it is submitted (reads only)').add_subparsers(dest='sub', required=True)
    x = fp.add_parser('check', help='is the permission ON, and does the draft contain anything private this check recognizes?')
    x.add_argument('--draft', required=True); x.add_argument('--project', help='the comic: its name, id, folder, story title, character and page names must not appear')
    x.add_argument('--home', help='the folder that holds "Sandwich feedback" (default: the folder that holds the comic)')


def run(a):
    import sys
    from . import problems as _problems
    try: out = check(a.draft, a.project, a.home)
    except Exception as ex:
        print(f'sandwich-studio {a.cmd}: {_problems.explain(ex)}', file=sys.stderr); return 2
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0
