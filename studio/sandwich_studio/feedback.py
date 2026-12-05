"""The last check before Codex submits a product feedback issue or comment to the public Sandwich Studio repository
(docs/feedback/CODEX-FEEDBACK.md). It reads only: the draft, the comics in the home folder (with the write-free reader of
the handoff) and the permission file in `Sandwich feedback`. It writes nothing, sends nothing and uses no network. It
never decides that a report should be made; it only says whether a checked title and body may go.

`ready` is true only when the creator's one-time permission is ON, the title (for an issue) has the form's prefix, and
the title and body contain nothing that this check recognizes as private: paths, the user's folder name, the names, ids,
folders and story titles of the comics, their character, scene and page names, connection codes, tokens, keys and e-mail
addresses. Names match across spaces, line breaks, - _ . + and %20, without accents and case, and with invisible
characters (format, default-ignorable and control characters) left out and tag letters read, for the comparison
only, also as GitHub shows its HTML; text that can be shown in another order than it is written (a direction control,
HTML that sets a direction, a direction mark between letters of the other direction) is never ready; the forms' own headings,
the title prefixes and the product's names never block. When any of those names cannot be read, or a folder in the home
folder looks like a comic but has none of its project file, it is not ready (it fails closed). A home folder that holds
no comic and nothing but the program, its ZIP and `Sandwich feedback` (a new creator, or an import that failed) does not
block a generic report: its own name and the user folder still count, and so does the name of each folder or file given
with --source (the one the creator tried to use), whose contents are not read. The program folder counts as the
program only when it verifies against its own manifest with nothing added; the release ZIP and its checksum file
(`SHA256SUMS.txt`, or `SHA256SUMS-<version>.txt` beside an earlier one) only by their name and their form. An item in
such a home folder that Codex gives with --source (the creator's own notes, a comic made with another program) is
treated like a --source anywhere: its name counts and its contents are not read. Every --source fails closed when its
names show Sandwich Studio material (a comic's project file, also inside a ZIP), a link, a folder that cannot be read,
or more than can be looked through. Anything else in such a home folder (a hidden folder left by a stopped restore, a
backup, a copied folder or file not given with --source, a link) fails closed. The name of the home folder, the user
folder, a --source and another item in the home folder counts as a whole and by its private-looking words
(name_parts). Names of one or two
letters (two letters of a script without case do count), names in earlier story versions and the folders above the home folder are not checked. Passing it does not prove that the text is clean: it cannot recognize story text,
dialogue or descriptions of artwork, and Codex still reads every line."""
import io, json, os, re, stat, unicodedata, zipfile
from pathlib import Path
from .handoff import NOT_RECORDED, RULES, HandoffError, Reader, is_unknown, need
from .version import MANIFEST, REL, identity, is_link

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
OTHER_PATHS = re.compile(r'(?i)(?<![A-Za-z0-9])(?:~[\\/]|\$(?:env:)?(?:USERPROFILE|HOME|HOMEPATH|APPDATA|LOCALAPPDATA|ONEDRIVE)\b|(?:\.\.[\\/])+(?!<))[^\s"\'`<>|]*')
SEP = r'(?:[\s_.+\u00ad\u200b-\u200d\u2060\ufeff-]|%20)*'  # Night Harbor, Night-Harbor, Night_Harbor, Night%20Harbor, NightHarbor; also soft hyphens and zero-width spaces
ALLOWED = ('Bug:', 'Feature:', 'Sandwich Studio', 'Sandwich feedback', 'Sandwich backups', 'Sandwich handoffs', 'Codex', 'Layer 1', 'Layer 2',
           'Installed version and identity', 'Where the program came from', 'Windows, Python and Node.js versions', 'Steps to reproduce',
           'What you expected', 'What happened instead', 'Doctor output', 'Was Codex involved?', 'Does it happen again?', 'The problem',
           'What you would like', 'Acceptance criteria', 'Who decides in your proposal?', 'What it must never do', 'What you do today instead',
           'Version you use')  # the forms' own words: a name equal to one of them cannot block a report
NAMES_ONLY = ('name of a comic or the person', 'names could not be checked')
ARTICLE = re.compile(r'(?i)^(?:the|a|an)\s+')
# Words that describe a folder rather than name a creator's comic, person or place. In the name of a --source (or of the
# home folder, the user folder or another item in it) every OTHER word of three letters or more counts as private on its
# own and together with its neighbours; these do not count alone (they still count as part of the whole name). A fixed,
# reviewed list: words are only ever removed from protection by being on it.
GENERIC = frozenset('''
the and for with from about into onto our your his her their its not all any some this that these those per via
notes note evidence migration migrated migrate legacy old new older newer copy copies backup backups archive archived
archives export exported exports import imported imports data file files folder folders document documents docs
report reports log logs misc temp tmp test tests testing sample samples example examples synthetic draft drafts final
work working wip project projects comic comics book books page pages panel panels art artwork artworks image images
picture pictures photo photos scan scans sketch sketches asset assets source sources original originals version versions
release releases beta alpha edition part parts chapter chapters volume issue issues upgrade install installation setup
restore restored snapshot snapshots handoff handoffs feedback sandwich studio codex layer character characters story
stories script scripts lettering balloon balloons cover covers review reviews attempt attempts check checks checksum
checksums program zip pdf png jpg jpeg txt cbz cbr psd kra clip json date day week month year today yesterday january
february march july september october november december monday tuesday wednesday thursday friday
saturday sunday private personal mine own stuff things inbox downloads download desktop unpacked extracted unzipped
incomplete broken damaged fixed done todo keep kept trash deleted english real true main first second last latest
current other more extra home empty user users shared public bug bugs feature features windows update updates error
errors python node nodejs github crash crashes docx xlsx xls pptx html htm epub odt rtf csv xml yaml yml ini bak lnk gif tif
tiff webp svg mp4 mov tar rar bz2 rc
'''.split())


def _camel(w):
    """NightHarbor -> Night, Harbor; HTMLNotes -> HTML, Notes; StarlitSaga2 -> Starlit, Saga2. Letters of any cased script."""
    out, cur = [], ''
    for i, c in enumerate(w):
        if cur and c.isupper() and (cur[-1].islower() or cur[-1].isdigit() or (i + 1 < len(w) and w[i + 1].islower() and cur[-1].isupper())):
            out.append(cur); cur = ''
        cur += c
    return out + ([cur] if cur else [])


def long_enough(w):
    """A name has three characters or more, or two letters of a script without case (two Chinese characters are a name)."""
    return len(w) >= 3 or (len(w) == 2 and all(c.isalpha() and c.lower() == c.upper() for c in w))


def _private(w):
    """A word that may be a name: long enough, not only digits, and its letters not a GENERIC word."""
    letters = ''.join(c for c in w if not c.isdigit())
    return long_enough(w) and len(letters) >= (1 if len(letters) and letters.lower() == letters.upper() else 2) and fold(letters) not in GENERIC


def name_parts(name):
    """The parts of a folder or file name that may name a creator's comic, person or place, besides the whole name.
    The name is first put in Unicode NFC form (a name copied from a Mac is often decomposed). Words are split at anything
    that is not a letter or a digit (also %20), and between a lower and an upper case letter. Then:
    - a word that holds digits counts as written when its letters are not GENERIC (Zone42, R2D2, Saga2 of StarlitSaga2);
    - split at the digits too, every piece that is not a number (a version, a date, a time), is long enough
      (long_enough) and is not GENERIC counts on its own, and each run of such neighbouring pieces counts as one name.
    Case and accents do not matter when names are matched. A name written as one word in a single case (starlitsaga,
    STARLITSAGA) cannot be split: only all of it counts. "StarlitSaga migration evidence 2026-11-30" gives Starlit Saga,
    Starlit and Saga."""
    out, run, words = set(), [], []
    for w in re.findall(r'[^\W_]+', unicodedata.normalize('NFC', bare(name).replace('%20', ' '))):  # without invisible characters
        for piece in _camel(w):
            if any(c.isdigit() for c in piece) and not piece.isdigit() and _private(piece): out.add(piece)
            words += re.findall(r'\d+|[^\W\d_]+', piece)
        if any(c.isdigit() for c in w) and len(_camel(w)) > 1 and _private(w): out.add(w)
    for w in words + ['']:
        if w and not w.isdigit() and long_enough(w) and fold(w) not in GENERIC: run.append(w); continue
        if run: out.add(' '.join(run)); out.update(run); run = []
    return sorted(out, key=str.casefold)


def permission(home):
    """'on', 'off' (the file exists but does not say ON) or 'missing'. Reads one file."""
    p = Path(home) / FOLDER / PERMISSION
    if not p.is_file(): return 'missing'
    try: first = p.read_text(encoding='utf-8-sig').splitlines()[:1]
    except (OSError, UnicodeError): return 'off'
    return 'on' if first and first[0].strip() == ON else 'off'


def comics(home, declared=()):
    """(the comic folders directly in the home folder, as the launcher sees them, and folders that look like a comic but
    have no readable project file). A program folder is not a comic. A folder given with --source (`declared`) is not
    counted as looking like a comic: studio_inside() decides for it."""
    found, odd = [], []
    try: entries = sorted(Path(home).iterdir())
    except OSError: return [], ['the home folder']
    for d in entries:
        try:
            if not d.is_dir() or d.name.startswith('.') or d.name.casefold() in SPECIAL or (d / 'DISTRIBUTION_MANIFEST.json').exists(): continue
            if (d / 'sandwich-project.json').is_file(): found.append(d)
            elif d not in declared and any((d / x).exists() for x in ('sources', 'pages', 'assets', 'work-orders', 'cache')): odd.append(f'folder "{d.name}"')
        except OSError: odd.append('a folder')
    return found, odd


def user_name(p):
    """The user folder's name, only from <drive>\\Users\\<name> or /home/<name> at the root."""
    parts = Path(p).parts
    if len(parts) > 2 and parts[1].casefold() in ('users', 'home') and parts[0].upper() in ('/',) + tuple(f'{c}:\\' for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'): return parts[2]
    return None


def fold(s):
    """Same length, accents and case removed: Ottilié and OTTILIE are both ottilie."""
    return ''.join((unicodedata.normalize('NFKD', c)[:1] or c).casefold()[:1] or c for c in s)


# Characters a reader does not see as a letter: Unicode's format characters (category Cf: soft hyphen, zero-width space,
# joiners, word joiner, BOM, direction marks and controls, tag characters), the other default-ignorable ones (combining
# grapheme joiner, variation selectors, Hangul and Khmer fillers, Mongolian selectors, and the reserved default-ignorable
# code points U+2065, U+FFF0-U+FFF8 and U+E0000-U+E0FFF, which a renderer draws as nothing) and control characters other
# than line break and tab. They are removed only to COMPARE names and private patterns with the draft, never from the
# draft itself: "Star<U+00AD>litSaga" reads as StarlitSaga.
DEFAULT_IGNORABLE = frozenset(map(chr, (0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x3164, 0xFFA0, 0x2065, *range(0x180B, 0x1810),
                                        *range(0xFE00, 0xFE10), *range(0xFFF0, 0xFFF9))))
HIDDEN = 'a name of a comic or the person with invisible characters inside it'  # never human_may_allow: rewrite it
# Overrides, embeddings and isolates can show letters in another order than they are written ("agaStilratS" shown as
# StarlitSaga), so no comparison in written order can be trusted: a draft that holds one is never ready nor allowable.
# The direction MARKS (U+200E, U+200F, U+061C) that Hebrew and Arabic text uses reorder nothing and do not block.
DIRECTION = frozenset(map(chr, (*range(0x202A, 0x202F), *range(0x2066, 0x206A))))
REORDER = ('a direction control (U+202A to U+202E or U+2066 to U+2069) or a direction mark between letters of the other direction, '
           'which can show text in another order than it is written: remove it')


def invisible(c):
    o = ord(c); cat = unicodedata.category(c)
    return c in DEFAULT_IGNORABLE or cat == 'Cf' or 0xE0000 <= o <= 0xE0FFF or (cat == 'Cc' and c not in '\n\t')


def visible(s, tags=False):
    """s without invisible characters (for comparison only), and for each character kept its position in s. With
    tags=True, tag characters (U+E0020 to U+E007E, which can spell letters no one sees) are read as the letters they
    spell, as a word of their own."""
    out, keep = [], []
    for i, c in enumerate(s):
        if tags and 0xE0020 <= ord(c) <= 0xE007E:
            if not (keep and keep[-1] == i - 1 and 0xE0020 <= ord(s[i - 1]) <= 0xE007E): out.append(' '); keep.append(i)
            out.append(chr(ord(c) - 0xE0000)); keep.append(i)
            if not (i + 1 < len(s) and 0xE0020 <= ord(s[i + 1]) <= 0xE007E): out.append(' '); keep.append(i)
        elif not invisible(c): out.append(c); keep.append(i)
    return ''.join(out), keep


def bare(s): return visible(s)[0]


def _story_names(m, out, people, titled=None):
    if not isinstance(m, dict): return
    for k in ('project_title', 'draft_id'): out.append(m.get(k))
    if titled is not None: titled.append(m.get('project_title'))
    for c in m.get('characters') or []:
        if isinstance(c, dict): out += [c.get('name'), c.get('id')]; people.append(c.get('name'))
    for s in (m.get('scenes') or []) + (m.get('page_plan') or []):
        if isinstance(s, dict): out.append(s.get('title'))


def terms(project):
    """(names, unread): names that identify the comic or the person, and what could not be read. Read only with the
    write-free reader of the handoff; when the comic cannot be read as a whole, its project file is read alone."""
    p = Path(project).resolve(); out, unread, people, titled = [p.name, user_name(p)], [], [], [p.name]
    if p.parent.name.casefold() != 'sandwich studio': out.append(p.parent.name)  # the home folder's own name
    try:
        r = Reader(p); c = r.comic(); st = r.config.get('studio') if isinstance(r.config.get('studio'), dict) else {}
        out += [c['name'], c['id']]
        story = st.get('story') if isinstance(st.get('story'), dict) else {}
        out.append(story.get('title')); titled += [c['name'], story.get('title')]
        cast = r.characters(False)
        if is_unknown(cast) and cast.get('reason') != NOT_RECORDED: unread.append('characters')
        for m in cast.get('items', []) if isinstance(cast, dict) else []: out += [m.get('name'), m.get('id')]; people.append(m.get('name'))
        pages = r.config.get('pages') if isinstance(r.config.get('pages'), dict) else {}
        out += [x.get('title') for x in pages.values() if isinstance(x, dict)]
        s = r.story(False)
        if is_unknown(s.get('appointed')) and s['appointed'].get('reason') != NOT_RECORDED: unread.append('appointed story')
        _story_names(getattr(r, 'manifest', None), out, people, titled)
        waiting = s.get('proposals_waiting')
        if is_unknown(waiting): unread.append('story proposals')
        for w in waiting if isinstance(waiting, list) else []:
            try: _story_names(r.json(f"sources/story/proposals/{w['proposal_id']}/story-handoff.json")[0], out, people, titled)
            except (OSError, ValueError, KeyError, TypeError): unread.append('story proposal')
    except (OSError, ValueError, KeyError, TypeError):
        unread.append('the comic')
        try:
            c = json.loads((p / 'sandwich-project.json').read_text(encoding='utf-8'))
            st = c.get('studio') if isinstance(c.get('studio'), dict) else {}
            out += [c.get('project_id'), c.get('title'), st.get('display_name')]; titled += [c.get('title'), st.get('display_name')]
        except (OSError, ValueError, AttributeError): pass
    names = set()
    for t in out:
        if not isinstance(t, str) or '[removed ' in t or t == NOT_RECORDED: continue
        t = ' '.join(bare(unicodedata.normalize('NFC', t)).split())
        for x in (t, ARTICLE.sub('', t)): names.add(x)
    for t in titled:  # the comic's folder, name and titles also count by their private-looking parts
        if isinstance(t, str) and '[removed ' not in t and t != NOT_RECORDED: names.update(name_parts(t))
    for c in [x for x in people if isinstance(x, str) and '[removed ' not in x and x != NOT_RECORDED]:  # each word of a character's name: "Ottilie" of "Ottilie Brask"
        names.update(w for w in re.findall(r'[^\W\d_]{3,}', bare(c)) if w.casefold() not in {'the', 'and'})
    return sorted((t for t in names if long_enough(t)), key=str.casefold), sorted(set(unread))


def _path_ok(line, m):
    if SYSTEM.match(m.group(0)): return True  # C:\Program Files\nodejs\... names no person
    rest = line[m.end():]; pm = PLACEHOLDER.match(rest)
    if not (m.group(0).rstrip('\\/').casefold().endswith(('users', 'home')) and pm): return False
    return re.match(r'\s+(?:[^\s\\/]+\s+){0,4}[^\s\\/]*[\\/]', rest[pm.end():]) is None  # not: <you> Jane Doe\Desktop


MARKS = {'\u200e': ('R', 'AL'), '\u200f': ('L',), '\u061c': ('L',)}  # LRM, RLM, ALM: between strong letters of the other direction they reorder


def _strong(text, i, step):
    """The bidirectional class of the nearest strong character from text[i] in direction step, within the line. Other
    direction marks are passed over: a run of them reorders like one."""
    i += step
    while 0 <= i < len(text) and text[i] != '\n':
        b = unicodedata.bidirectional(text[i])
        if b in ('L', 'R', 'AL') and text[i] not in MARKS: return b
        i += step
    return None


def _flipped(text):
    """Where a direction mark stands between two strong letters of the other direction (an RLM between two Latin
    runs, an LRM between two Hebrew runs): there it shows the two runs in the other order, so "lie<RLM>Otti" can read
    as Ottilie. A mark beside letters of its own direction, digits or punctuation reorders nothing. Else None."""
    for i, c in enumerate(text):
        if c in MARKS and _strong(text, i, -1) in MARKS[c] and _strong(text, i, 1) in MARKS[c]: return i
    return None


MARKUP = re.compile(r'<!--.*?(?:-->|$)|</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>|&(?:#[0-9]{1,7}|#[xX][0-9A-Fa-f]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});?'
                    r'|(?<=[^\W_])[*`~]{1,3}(?=[^\W_])'  # emphasis, code or strike-out marks between two letters: Otti**lie** (an _ inside a word is no emphasis)
                    r'|(?<=\])\((?:[^()\n]|\([^()\n]*\))*\)|(?<=\])\[[^\[\]\n]*\]|!?\[|\]', re.S)  # links and images keep only their text: Otti[lie](x), Otti![](x)lie, Otti[lie][1]
BIDI_MARKUP = re.compile(r'(?i)<\s*bdo\b|<[^<>]*\sdir\s*=')  # HTML that sets a direction can show letters in another order


def unmarked(s):
    """s as GitHub shows it, for comparison only: HTML comments and tags left out, character references (&shy;,
    &#8203;, also &shy without its semicolon) read as their character, and markdown emphasis or code marks between two
    letters (Otti**lie**, Otti`lie`) left out; and for each character its position in s."""
    import html
    out, keep, last = [], [], 0
    for m in MARKUP.finditer(s):
        out += s[last:m.start()]; keep += range(last, m.start()); last = m.end()
        g = m.group(0)
        if g.startswith('&'):
            r = html.unescape(g)
            if r == g: out += g; keep += range(m.start(), m.end())  # AT&T: not a reference
            else: out += r; keep += [m.start()] * len(r)
    out += s[last:]; keep += range(last, len(s))
    return ''.join(out), keep


def _again(text, sk, pos, rxs, at, rules=True):
    """The problems of sk, the draft text as it reads without its invisible characters (or markup) (pos: where each
    character of sk is in the draft): tokens, keys, paths and e-mail addresses (with rules), and names that had
    invisible characters or markup inside them (HIDDEN)."""
    found, skf, start = [], fold(sk), 0
    for line in sk.split('\n') if rules else ():  # a token, key, path or e-mail address with invisible characters inside it
        for rx, kind in RULES:
            for m in rx.finditer(line):
                if kind == 'path' and _path_ok(line, m): continue
                ln, col = at(pos[start + m.start()]); found.append({'kind': kind, 'line': ln, 'column': col})
        for rx, kind in ((EMAIL, 'e-mail address'), (HOME_PATH, 'user folder'), (OTHER_PATHS, 'path')):
            for m in rx.finditer(line): ln, col = at(pos[start + m.start()]); found.append({'kind': kind, 'line': ln, 'column': col})
        start += len(line) + 1
    allowed = [(m.start(), m.end()) for a in ALLOWED for m in re.finditer(re.escape(fold(a)), skf)]
    for rx in rxs:
        for m in re.finditer(rx, skf):
            if sk[m.start() - 1:m.start()] == '<' and sk[m.end():m.end() + 1] == '>': continue  # the placeholder <my comic>
            if any(a <= m.start() and m.end() <= b for a, b in allowed): continue
            a, b = pos[m.start()], pos[m.end() - 1] + 1
            if b - a == m.end() - m.start() and not any(invisible(c) for c in text[a:b]): continue  # as written: found already
            ln, col = at(pos[m.start()]); found.append({'kind': HIDDEN, 'line': ln, 'column': col})
    return found


def problems(text, avoid=()):
    """[{kind, line, column}] for everything private this check recognizes. Line 0 is the title; lines and columns are
    those of the text in Unicode NFC form (in a decomposed draft a column can be a little earlier). Placeholders such as
    <drive>:\\Users\\<you>\\... pass; a name matches across spaces and line breaks."""
    text = unicodedata.normalize('NFC', text)  # a decomposed e + accent (a name from a Mac) and the composed one are one letter
    found, lines, folded = [], text.split('\n'), fold(text)
    allowed = [(m.start(), m.end()) for a in ALLOWED for m in re.finditer(re.escape(fold(a)), folded)]
    def at(pos):
        n = text.count('\n', 0, pos); return n + 1, pos - (text.rfind('\n', 0, pos) + 1) + 1
    for n, line in enumerate(lines, 1):
        for rx, kind in RULES:
            for m in rx.finditer(line):
                if kind == 'path' and _path_ok(line, m): continue
                found.append({'kind': kind, 'line': n, 'column': m.start() + 1})
        for rx, kind in ((EMAIL, 'e-mail address'), (HOME_PATH, 'user folder'), (OTHER_PATHS, 'path')):
            for m in rx.finditer(line): found.append({'kind': kind, 'line': n, 'column': m.start() + 1})
    rxs = [r'(?<![^\W_])' + SEP.join(re.escape(w) for w in fold(bare(unicodedata.normalize('NFC', t))).split()) + r'(?![^\W_])'
           for t in avoid if bare(t).split()]  # a name is compared without its own invisible characters
    for rx in rxs:
        for m in re.finditer(rx, folded):
            if text[m.start() - 1:m.start()] == '<' and text[m.end():m.end() + 1] == '>': continue  # the placeholder <my comic>
            if any(a <= m.start() and m.end() <= b for a, b in allowed): continue
            ln, col = at(m.start()); found.append({'kind': 'name of a comic or the person', 'line': ln, 'column': col})
    u, upos = unmarked(text)  # as GitHub shows it: also &#x202E; or &rlm;, and Otti**lie**
    flips = []  # in the text as written (markup GitHub shows literally) and as decoded; the first one found
    for s, p in ((text, range(len(text))), (u, upos)):
        i = next((i for i, c in enumerate(s) if c in DIRECTION), None)
        if i is None: i = _flipped(s)
        if i is not None: flips.append(p[i])
    flips += [m.start() for m in BIDI_MARKUP.finditer(text)][:1]
    flip = min(flips) if flips else None
    if flip is not None: ln, col = at(flip); found.append({'kind': REORDER, 'line': ln, 'column': col})
    if any(invisible(c) for c in text):  # compare once more without invisible characters; the draft itself is not changed
        for sk, pos in (visible(text), visible(text, tags=True)): found += _again(text, sk, pos + [len(text)], rxs, at)
    if u != text:  # and as GitHub shows its markup: Star&shy;litSaga, Star<!-- -->litSaga, Otti**lie**
        sk, kpos = visible(u)
        found += _again(text, sk, [upos[k] for k in kpos] + [len(text)], rxs, at, rules=False)
    seen, out = set(), []
    for x in sorted(found, key=lambda x: (x['line'], x['column'], x['kind'])):
        if (x['kind'], x['line'], x['column']) not in seen: seen.add((x['kind'], x['line'], x['column'])); out.append(x)
    return out


VERSION_RX = r'\d+\.\d+\.\d+(?:-[a-z]+\.\d+)?'
RELEASE = rf'sandwich-studio-{VERSION_RX}'
PROGRAM_FILES = re.compile(r'(?i)^(?:desktop\.ini|thumbs\.db)$')
SUMS = re.compile(rf'^SHA256SUMS(?:-({VERSION_RX}))?\.txt$')  # SHA256SUMS.txt, or SHA256SUMS-0.5.0-beta.2.txt beside an earlier one
RELEASE_ZIP = re.compile(rf'^({RELEASE})\.zip$')
STAGING = re.compile(r'(?i)^\.?(.*?)(?:\.(?:restoring|creating)-[0-9a-f]+)?$')
MAX_SUMS, MAX_ZIP, MAX_SCAN, MAX_LISTED = 4096, 256 * 1024 * 1024, 20000, 8 * 1024 * 1024
STUDIO_NAMES = frozenset({'sandwich-project.json', 'handoff-manifest.json', 'project-state.json', 'sandwich-backup.json', 'import_package.json', 'history_package.json', 'document_package.json', 'master_package.json', 'run_package.json'})  # a comic, a handoff, a backup, an import package
EXAMPLE = re.compile(r'examples/[A-Za-z0-9_.-]+/sandwich-project\.json')  # the synthetic example comics every release holds
ZIPS = ('.zip', '.cbz', '.zip.incomplete')  # ZIP files whose list of names can be read
ARCHIVES = ('.7z', '.rar', '.cbr', '.cb7', '.tar', '.tgz', '.gz', '.bz2', '.xz', '.zst')  # archives this check cannot look into


def _studio_name(n): return n.replace(chr(92), '/').rstrip('/').rsplit('/', 1)[-1].casefold() in STUDIO_NAMES  # chr(92): a backslash


def _release_file(p):
    """A file the install and upgrade guides put in the home folder, known by its name AND its form, never by its name
    alone: a checksum file whose every line is `<sha256>  sandwich-studio-<version>.zip` (of the version in its own name,
    when it has one), or a release ZIP that holds exactly its one top folder's manifest and the files that manifest
    lists. Reads the small checksum file, the ZIP's list of names and its manifest, nothing else in the ZIP."""
    m = SUMS.match(p.name)
    if m:
        if p.stat().st_size > MAX_SUMS: return False
        try: lines = p.read_bytes().decode('ascii').replace('\r\n', '\n').split('\n')
        except UnicodeError: return False
        if lines[-1:] == ['']: lines.pop()
        zip_name = rf'sandwich-studio-{re.escape(m.group(1))}\.zip' if m.group(1) else rf'{RELEASE}\.zip'
        return bool(lines) and all(re.fullmatch(rf'[0-9a-f]{{64}}  {zip_name}', x) for x in lines)
    m = RELEASE_ZIP.match(p.name)
    if not m or p.stat().st_size > MAX_ZIP: return False
    top = m.group(1) + '/'
    try:
        with zipfile.ZipFile(p) as z:
            files = [i.filename for i in z.infolist() if not i.is_dir()]
            info = z.getinfo(top + MANIFEST)
            if info.file_size > MAX_LISTED: return False
            listed = json.loads(z.read(info).decode('utf-8'))['files']
            want = {top + x['path'] for x in listed} | {top + MANIFEST}
    except Exception: return False  # damaged or unexpected (also zlib and lzma errors): not the release ZIP, fail closed
    return (len(files) == len(set(files)) and set(files) == want and all(REL.match(f) for f in files)
            and not any(x in ('.', '..') for f in files for x in f.split('/'))
            and not any(_studio_name(f) and not EXAMPLE.fullmatch(f[len(top):]) for f in files))  # only the release's own synthetic examples


def _zip_inside(p):
    """Why a ZIP file cannot count as holding no Sandwich Studio material, or None. Reads its list of names only: a
    comic's project file, a handoff or backup manifest, a ZIP or archive inside it, or a ZIP that cannot be read."""
    try:
        if p.stat().st_size > MAX_ZIP: return 'it holds a ZIP file too large to look through'
        with zipfile.ZipFile(p) as z: names = z.namelist()
    except (zipfile.BadZipFile, OSError, ValueError, EOFError, NotImplementedError, RuntimeError): return 'it holds a ZIP file that could not be read'
    if len(names) > MAX_SCAN: return f'it holds a ZIP file with more than {MAX_SCAN} entries'
    if any(_studio_name(n) for n in names): return 'it holds a Sandwich Studio comic, backup or handoff'
    if any(n.casefold().endswith(ZIPS + ARCHIVES) for n in names): return 'it holds an archive inside a ZIP file'
    return None


# The first bytes of the archive formats: a ZIP or archive whose NAME does not show it (story.dat, a .zip.part download,
# a handoff's .incomplete staging file) is still found. Only these few bytes are read, never shown and never kept.
ZIP_MAGIC = (b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08')
ARCHIVE_MAGIC = re.compile(rb"7z\xbc\xaf'\x1c|Rar!\x1a\x07|\x1f\x8b|BZh[1-9]1AY&SY|\xfd7zXZ\x00|\x28\xb5\x2f\xfd|MSCF\x00{4}", re.S)


def _archive(q, c, it):
    """Why the file q (its name folded: c) cannot count as holding no Sandwich Studio material because it is a ZIP or an
    archive, by its name or its first bytes, or None. A file that cannot be opened, or is not an ordinary file (a pipe
    or a device, which could block), fails closed."""
    if c.endswith(ARCHIVES): return f'{it} an archive this check cannot look into'
    if not c.endswith(ZIPS):
        try:
            if not stat.S_ISREG(os.stat(q).st_mode): return f'{it} something that is not an ordinary file'
            with io.FileIO(q, 'r') as f: head = f.read(10)  # read-only by its mode: these ten bytes, nothing more
        except OSError: return f'{it} a file that could not be read'
        if ARCHIVE_MAGIC.match(head): return f'{it} an archive this check cannot look into'
        if not head.startswith(ZIP_MAGIC): return None
    return _zip_inside(q)


def studio_inside(s):
    """Why a folder or file given with --source cannot count as 'not Sandwich Studio material', or None. Looks only at
    names, at most MAX_SCAN of them, the first ten bytes of each file (is it a ZIP or an archive under another name?) and
    the name lists of ZIP files, never at what a file holds: a comic's project
    file, a handoff's or a backup's manifest anywhere inside it, also inside a ZIP (a copied comic, a snapshot, a
    backup, a handoff package, unpacked or not), a comic's sources/story, sources/masters, sources/imports, sources/history, sources/documents or work-orders, an import package, a link (it could
    lead to a comic), an archive it cannot look into (7z, rar, tar, a ZIP inside a ZIP), a file or folder that cannot be
    read (also a file whose first bytes cannot be read), or more than can be looked through. Only those hold a comic's names in a form this check could read; a folder
    without them (pages, artwork, notes) holds none. A --source that is not there has no inside."""
    try:
        p = Path(s)
        if is_link(p): return 'it is a link'
        if not p.exists(): return None
        if p.is_file():
            n = p.name.casefold()
            if _studio_name(n): return 'it is a Sandwich Studio comic, backup or handoff file'
            return _archive(p, n, 'it is')
        seen, failed = 0, []
        for root, dirs, files in os.walk(p, onerror=failed.append):
            for n in dirs + files:
                seen += 1; q = Path(root) / n; c = n.casefold()
                if seen > MAX_SCAN: return f'it holds more than {MAX_SCAN} files and folders, too many to look through'
                if is_link(q): return 'it holds a link'
                if _studio_name(c) or (n in dirs and (c == 'work-orders' or c in ('story', 'masters', 'imports', 'history', 'documents') and Path(root).name.casefold() == 'sources')):
                    return 'it holds a Sandwich Studio comic, backup or handoff'
                if n in files:
                    why = _archive(q, c, 'it holds')
                    if why: return why
        return 'a folder in it could not be read' if failed else None
    except OSError: return 'it could not be read'


def _program(d):
    """A program folder exactly as released: it verifies against its own manifest, and nothing was added to it except
    what installing and running make (.venv, node_modules and Python's cache). Reads and hashes its files only."""
    if is_link(d) or not (d / MANIFEST).is_file(): return False
    i = identity(d); return i['verified'] and not i['extra_files']


def others(home, declared=()):
    """Without a comic: ([names of what else is in the home folder], [those that could hold creator data]) - a hidden
    folder left by a stopped restore or create, a backup, a copied folder, a loose file, a link. A verified program
    folder (named as released, or else its name counts), the release ZIP and its checksum file (checked by their form)
    and `Sandwich feedback` hold none. An item given with --source (`declared`: Codex knows what it is, and it is not a
    hidden, special or linked item) is the creator's own material: its name counts, its contents are not read, and
    studio_inside() decides whether it may be Sandwich Studio material."""
    names, unknown = [], []
    try: entries = sorted(Path(home).iterdir())
    except OSError: return [], ['the home folder']
    for d in entries:
        try:
            if is_link(d): names.append(d.name); unknown.append(d.name); continue
            if d.is_dir() and d.name.casefold() == FOLDER.casefold(): continue
            if d.is_dir() and _program(d):
                if not re.fullmatch(RELEASE, d.name, re.I): names.append(d.name)
                continue
            if d.is_file() and (PROGRAM_FILES.match(d.name) or _release_file(d)): continue
            if d.is_dir() and d.name.casefold() in SPECIAL and not any(d.iterdir()): continue  # an empty Sandwich backups
            if d in declared and not d.name.startswith('.') and d.name.casefold() not in SPECIAL:
                names.append(d.name if d.is_dir() else _bare(d.name)); continue
            n = STAGING.match(d.name).group(1); n = n if d.is_dir() else Path(n).stem or n; names.append(n); unknown.append(n)
        except OSError: unknown.append('')
    return names, unknown


def _bare(n):
    """A name without its extensions of up to five letters or digits: notes.tar.gz is notes."""
    while re.search(r'.\.[A-Za-z0-9]{1,5}$', n): n = n.rsplit('.', 1)[0]
    return n


def _source_names(s):
    """The names a folder (or file) the creator tried to import or continue gives away: its name, without its extension
    and an article, and the user folder of its path. Its contents are not read."""
    p = Path(s).resolve(); n = p.name
    need(bool(n.strip()), 'USAGE: --source is the folder or file the creator tried to use, not a drive. Nothing was changed.')
    studio = any((a / x).exists() for a in (p, *p.parents) for x in ('sandwich-project.json', 'sources/story', 'sources/masters'))
    need(not studio, f'USAGE: "{n}" is or is inside a Sandwich Studio comic (also a damaged one); give the comic with --project. Nothing was changed.')
    return [n, Path(n).stem, _bare(n), user_name(p)]


def check(draft, project=None, home=None, title=None, comment=False, source=()):
    d = Path(draft)
    need(d.is_file(), 'FEEDBACK_DRAFT_MISSING: there is no draft file there. Nothing was changed.')
    raw = d.read_bytes()
    need(len(raw) <= MAX_DRAFT, f'FEEDBACK_DRAFT_TOO_LARGE: a draft is at most {MAX_DRAFT // 1024} KB. Shorten it. Nothing was changed.')
    try: text = raw.decode('utf-8-sig').replace('\r\n', '\n')
    except UnicodeError: raise HandoffError('FEEDBACK_DRAFT_NOT_TEXT: the draft must be UTF-8 text. Nothing was changed.') from None
    need(project is None or Path(project).is_dir(), 'PROJECT_NOT_FOUND: there is no comic folder there. Nothing was changed.')
    need(home is not None or project is not None, 'USAGE: give --project (the comic) or --home (the folder that holds "Sandwich feedback"). Nothing was changed.')
    home = Path(home).resolve() if home is not None else Path(project).resolve().parent
    found, names = [], set()
    declared = {Path(s).resolve() for s in source or () if not is_link(Path(s))}
    beside, unread = comics(home, declared)
    every = sorted({*beside, *([Path(project).resolve()] if project is not None else [])})
    # No comic and nothing that looks like one in the home folder (a new creator, or an import that failed): there are no
    # comic names to know, so a generic report is not blocked for that. The home folder and the user folder still count.
    own = [user_name(home)] + ([home.name] if home.name.casefold() != 'sandwich studio' else [])
    own += [x.split('"')[1] for x in unread if x.startswith('folder "')]  # the name of a folder that looks like a comic
    if not every:  # anything else in the home folder may hold a comic or its names: count its name and fail closed
        seen, rest = others(home, declared); own += seen
        if rest: unread.append(f'{len(rest)} other item(s) in the home folder (give each one that is not Sandwich Studio material with --source)')
    for s in source or ():
        own += _source_names(s)
        why = studio_inside(Path(s).resolve() if not is_link(Path(s)) else Path(s))
        if why: unread.append(f'--source "{Path(s).name}": {why}')
        if Path(s).resolve().is_dir() and d.resolve().is_relative_to(Path(s).resolve()):
            found.append({'kind': 'the draft is inside the folder given with --source; keep it outside', 'line': 0, 'column': 0})
    for nm in (bare(unicodedata.normalize('NFC', t)) for t in own if isinstance(t, str)):
        t = ' '.join(re.sub(r'[_.+-]+|(?<=[a-z])(?=[A-Z])', ' ', nm).split())  # lantern_of_quiet-brass, NightHarbor
        names.update(x for x in (t, ARTICLE.sub('', t), *name_parts(nm)) if long_enough(x))  # and its private-looking parts
    for c in every:
        if d.resolve().is_relative_to(c): found.append({'kind': 'the draft is inside a comic; keep it outside', 'line': 0, 'column': 0})
        n, u = terms(c); names.update(n); unread += [f'{x} of "{c.name}"' for x in u]
    if comment: need(title is None, 'USAGE: a comment has no title. Nothing was changed.')
    elif title is None: found.append({'kind': 'no title was checked: give the exact issue title with --title', 'line': 0, 'column': 0})
    else:
        need(len(title) <= MAX_TITLE and '\n' not in title, f'FEEDBACK_TITLE_INVALID: a title is one line of at most {MAX_TITLE} characters. Nothing was changed.')
        if not title.startswith(PREFIXES): found.append({'kind': 'the title must start with "Bug: " or "Feature: "', 'line': 0, 'column': 0})
        found += [dict(x, line=0) for x in problems(title, sorted(names))]
    found += problems(text, sorted(names))
    if unread: found.append({'kind': 'names could not be checked: ' + ', '.join(sorted(set(unread))), 'line': 0, 'column': 0})
    allowed = permission(Path(project).resolve().parent if project is not None else home)  # the creator's answer beside the comic counts
    ready = allowed == 'on' and not found
    may = allowed == 'on' and bool(found) and all(x['kind'].startswith(NAMES_ONLY) for x in found)
    note = ('ready: the permission is ON and this check found nothing private. Submit exactly this title and this file. Read every line yourself before submitting; this check cannot recognize story text, dialogue or descriptions of artwork.'
            + (' The contents of each --source were not read: nothing from them may go into the report.' if source else '')
            if ready else 'Do not submit. The creator has not turned on the feedback permission (docs/feedback/CODEX-FEEDBACK.md).' if allowed != 'on'
            else 'Do not submit yet. Rewrite what is listed (line 0 is the title) and check again. Only names are left (human_may_allow): if a name is an ordinary word you cannot avoid, or names could not be checked, show the HUMAN this one report; with their yes for it, you may submit it.'
            if may else 'Do not submit yet. Rewrite what is listed (line 0 is the title) and check again.')
    return {'permission': allowed, 'kind': 'comment' if comment else 'issue', 'problems': found, 'ready': ready, 'human_may_allow': may, 'note': note}


def register(sub):
    fp = sub.add_parser('feedback', help='check a product feedback draft before it is submitted (reads only)').add_subparsers(dest='sub', required=True)
    x = fp.add_parser('check', help='is the permission ON, and do the title and draft contain anything private this check recognizes?')
    x.add_argument('--draft', required=True, help='the issue body or the comment, as a UTF-8 file outside the comic (in "Sandwich feedback" or the system temporary folder)')
    g = x.add_mutually_exclusive_group(); g.add_argument('--title', help='the exact issue title'); g.add_argument('--comment', action='store_true', help='the draft is a follow-up comment')
    x.add_argument('--project', help='the comic the report comes from')
    x.add_argument('--source', action='append', default=[], help='a folder or file that is not Sandwich Studio material: one the creator tried to import or continue, or another item in the home folder (their own notes, a comic made with another program); its name counts as private, its contents are not read, and it is not ready if its names show a Sandwich Studio comic, a link, or a folder that cannot be read (may be given more than once)')
    x.add_argument('--home', help='the folder that holds the comics and "Sandwich feedback" (default: the folder that holds the comic; with --project, the permission is always read beside the comic)')


def run(a):
    import sys
    from . import problems as _problems
    try: out = check(a.draft, a.project, a.home, a.title, a.comment, a.source)
    except Exception as ex:
        print(f'sandwich-studio {a.cmd}: {_problems.explain(ex)}', file=sys.stderr); return 2
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0
