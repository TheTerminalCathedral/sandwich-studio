"""Product feedback: the read-only check Codex runs before it submits a public issue or comment (feedback.py), and the
bundled rules that describe the standing permission (AGENTS.md rule 13). SIMULATED: no real person, no real Codex, no
GitHub and no network. The comic is the WO25 fixture in a temporary folder whose name carries spaces, quotes, $, &, %
and Unicode."""
import json, re, shutil, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY
from sandwich_studio import feedback, handoff
from test_wo25_handoff import ODD, tree
from wo25_fixture import project_with_decisions

GHP = 'ghp_' + 'Z9y8X7w6V5u4T3s2R1q0P9o8N7m6L5k4J3i2'  # built here so that the repository's secret check does not see a literal
CODE = 'SC-' + '1A2B3C4D-' + '0123456789ABCDEF01234567'
USER_PATH = 'C:' + '\\Users' + '\\Someone Private\\Desktop\\x.txt'
TITLE = 'Bug: The welcome screen shows a raw value for an unknown folder'
CLEAN = ('Steps to reproduce\n1. Start the Studio from C:' '\\Users\\<you>\\Sandwich Studio.\n2. Paste the path of an empty '
         'synthetic folder into <my comic>.\n3. Press Check.\n\nWhat happened instead\nThe page shows a raw value instead of an '
         'explanation. Node.js in C:\\Program Files\\nodejs\\node.exe; pressing Home/End and users/groups are unrelated.\n')


def run(*args):
    r = subprocess.run([PY, '-B', '-m', 'sandwich_studio', 'feedback', 'check', *map(str, args)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=300)
    return r.returncode, (json.loads(r.stdout) if r.returncode == 0 else r.stderr)


def program(folder):
    """A tiny synthetic release folder that verifies against its own manifest (version.identity)."""
    import hashlib
    files = {'package.json': b'{"version": "0.5.0-beta.2"}', 'README.md': b'synthetic program'}
    folder.mkdir(parents=True); lines, listed = [], []
    for rel, b in files.items():
        (folder / rel).write_bytes(b); h = hashlib.sha256(b).hexdigest(); lines.append(f'{rel}\t{len(b)}\t{h}\n'); listed.append({'path': rel, 'sha256': h, 'bytes': len(b)})
    m = {'files': listed, 'candidate_identity': {'value': hashlib.sha256(''.join(sorted(lines)).encode()).hexdigest()}}
    (folder / 'DISTRIBUTION_MANIFEST.json').write_text(json.dumps(m), encoding='utf-8')
    (folder / '.venv').mkdir(); (folder / '.venv' / 'pyvenv.cfg').write_text('x', encoding='utf-8')
    return folder


def release_zip(path, extra=(), listed=('README.md', 'examples/synthetic-project/sandwich-project.json'), manifest=True):
    """A tiny synthetic release ZIP: its one top folder holds the manifest and exactly the files the manifest lists.
    `extra` adds entries (full names) that the manifest does not list."""
    import zipfile
    top = path.name[:-len('.zip')]
    with zipfile.ZipFile(path, 'w') as z:
        if manifest: z.writestr(f'{top}/DISTRIBUTION_MANIFEST.json', json.dumps({'files': [{'path': p} for p in listed]}))
        for p in listed: z.writestr(f'{top}/{p}', 'synthetic')
        for n in extra: z.writestr(n, 'synthetic')
    return path


def sums(version='0.5.0-beta.2', extra=''):
    return ('a1' * 32 + f'  sandwich-studio-{version}.zip\n' + extra).encode('ascii')


class Feedback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = project_with_decisions()
        cls.tmp = Path(tempfile.mkdtemp(prefix='feedback ')); cls.home = cls.tmp / ('home' + ODD); cls.home.mkdir()
        cls.comic = cls.home / ('Comic' + ODD); shutil.copytree(src, cls.comic); shutil.rmtree(src.parent, ignore_errors=True)
        cls.box = cls.home / feedback.FOLDER; cls.box.mkdir()
        r = handoff.Reader(cls.comic); cls.c = r.comic(); cls.cast = r.characters(False)['items']; r.story(False); cls.m = r.manifest
        cls.pages = [x['title'] for x in r.config['pages'].values() if x.get('title')]

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        for p in self.box.iterdir(): p.unlink()

    def draft(self, text, name='draft.md', where=None):
        p = (where or self.box) / name; p.write_text(text, encoding='utf-8'); return p

    def allow(self, first=feedback.ON):
        (self.box / feedback.PERMISSION).write_text(first + '\nGiven in chat on 2026-12-01: bug reports and feature requests.\n', encoding='utf-8')

    def ready(self, text, title=TITLE, *more):
        rc, out = run('--draft', self.draft(text), *(('--title', title) if title is not None else ('--comment',)), '--project', self.comic, *more)
        self.assertEqual(rc, 0, out); return out

    def test_nothing_may_be_submitted_before_the_one_time_permission_is_on(self):
        out = self.ready(CLEAN); self.assertEqual((out['permission'], out['ready'], out['problems']), ('missing', False, [])); self.assertIn('Do not submit', out['note'])
        for first in (feedback.OFF, 'permission: ON', '', 'Sandwich Studio feedback permission: on please', feedback.ON + 'LY WHEN ASKED', ' ' + feedback.ON + ' x'):
            with self.subTest(first=first):
                self.allow(first); out = self.ready(CLEAN); self.assertEqual((out['permission'], out['ready']), ('off', False))

    def test_once_on_an_ordinary_clean_report_or_follow_up_needs_no_further_confirmation(self):
        self.allow()
        for out in (self.ready(CLEAN), self.ready(CLEAN, None), self.ready(CLEAN, TITLE.replace('Bug: ', 'Feature: '))):
            self.assertEqual((out['permission'], out['problems'], out['ready']), ('on', [], True), out); self.assertIn('Submit exactly this title and this file', out['note'])
        rc, out = run('--draft', self.draft(CLEAN), '--title', TITLE, '--home', self.home); self.assertTrue(out['ready'], out)
        self.assertEqual(feedback.permission(self.home), 'on')  # the same file serves every later report and conversation

    def test_private_material_in_the_body_stops_the_submission(self):
        self.allow(); first = self.cast[0]['name'].split()[0]; story_cast = self.m['characters'][0]
        cases = {'path': USER_PATH, 'user folder': 'see \\Users\\someone\\Documents', 'e-mail address': 'write to someone.private' + '@' + 'example.org',
                 'token': 'it printed ' + GHP, 'connection code': 'the code was ' + CODE, 'key': '-----BEGIN RSA ' + 'PRIVATE KEY-----',
                 'path ': '\\\\server\\share\\comics', 'path  ': '%USERPROFILE%\\Pictures', 'path   ': 'C:' + r'\Users\<you>\OneDrive - Contoso Ltd\Jane Doe Private',
                 'path    ': 'C:/Users/<you>/../Jane Q Creator/Desktop'}
        names = [self.c['name'], re.sub(r'(?i)^the\s+', '', self.c['name']), self.c['id'], self.comic.name, self.cast[0]['name'], self.cast[0]['id'], self.pages[0],
                 first, first + "'s balloon", self.cast[0]['name'].split()[-1], story_cast['id'], self.m['draft_id'], self.m['project_title'], self.m['scenes'][0]['title'],
                 self.cast[0]['name'].replace(' ', '\n'), self.cast[0]['name'].replace(' ', '  '), self.cast[0]['name'].replace(' ', '\u00a0')]
        for i, n in enumerate(names): cases['name of a comic or the person' + ' ' * i] = f'The balloon of {n} did not render.'
        for kind, line in cases.items():
            with self.subTest(kind=kind.strip(), line=line):
                out = self.ready(CLEAN + '\n' + line + '\n')
                self.assertFalse(out['ready'], line); self.assertIn(kind.strip(), [p['kind'] for p in out['problems']], out)
                self.assertTrue(all(p['line'] >= CLEAN.count('\n') + 2 for p in out['problems']), out)

    def test_the_title_is_checked_too(self):
        self.allow()
        for title, kind in ((f"Bug: {self.cast[0]['name'].split()[0]}'s balloon on '{self.m['scenes'][0]['title']}' overflows", 'name of a comic or the person'),
                            ('The welcome screen shows a raw value', 'the title must start with "Bug: " or "Feature: "'), ('Bug: crash in ' + USER_PATH, 'path')):
            with self.subTest(title=title):
                out = self.ready(CLEAN, title); self.assertFalse(out['ready']); self.assertIn(kind, [p['kind'] for p in out['problems'] if p['line'] == 0], out)
        rc, out = run('--draft', self.draft(CLEAN), '--project', self.comic); self.assertFalse(out['ready'])
        self.assertIn('no title was checked', json.dumps(out['problems']))

    def test_names_of_every_comic_in_the_home_folder_and_damaged_comics_fail_closed(self):
        self.allow(); line = f"The balloon of {self.cast[0]['name']} overflows.\n"
        rc, out = run('--draft', self.draft(CLEAN + line), '--title', TITLE, '--home', self.home); self.assertFalse(out['ready'], 'without --project the comics beside it count')
        for damage in ('masters', 'cache'):
            with self.subTest(damage=damage):
                other = self.tmp / f'other home {damage}'; shutil.rmtree(other, ignore_errors=True); bad = other / 'Broken'; shutil.copytree(self.comic, bad)
                (other / feedback.FOLDER).mkdir(); shutil.copy(self.box / feedback.PERMISSION, other / feedback.FOLDER)
                if damage == 'masters':
                    cfg = json.loads((bad / 'sandwich-project.json').read_text(encoding='utf-8')); (bad / cfg['studio']['masters']['path']).write_text('{ broken', encoding='utf-8')
                else: shutil.rmtree(bad / 'cache')
                before = tree(bad)
                for args in (('--project', bad), ('--home', other)):
                    rc, out = run('--draft', self.draft(CLEAN), '--title', TITLE, *args); self.assertEqual(rc, 0, out)
                    self.assertFalse(out['ready'], out); self.assertIn('names could not be checked', json.dumps(out['problems'])); self.assertIn('show the HUMAN this one report', out['note'])
                    self.assertTrue(out['human_may_allow'], out)
                    rc, out = run('--draft', self.draft(CLEAN + f"Seen in {self.c['id']}.\n"), '--title', TITLE, *args)
                    self.assertIn('name of a comic or the person', [x['kind'] for x in out['problems']], 'the names a damaged comic still shows are checked')
                self.assertEqual(tree(bad), before)

    def test_the_user_folder_name_of_the_comic_path_counts(self):
        self.allow(); who = feedback.user_name(self.comic.resolve())
        self.assertTrue(who, 'the temporary folder is under a user folder')
        self.assertIn(' '.join(who.split()), feedback.terms(self.comic)[0])
        out = self.ready(CLEAN + f'Seen on the computer of {who}.\n'); self.assertIn('name of a comic or the person', [x['kind'] for x in out['problems']], out)

    def test_a_draft_inside_the_comic_is_refused(self):
        self.allow(); d = self.draft(CLEAN, 'inside.md', where=self.comic)
        try:
            rc, out = run('--draft', d, '--title', TITLE, '--project', self.comic); self.assertFalse(out['ready']); self.assertIn('inside a comic', json.dumps(out['problems']))
        finally: d.unlink()

    def test_the_check_reads_only(self):
        self.allow(); d = self.draft(CLEAN + '\n' + USER_PATH + '\n')
        before = tree(self.comic); box = {p.name: p.read_bytes() for p in self.box.iterdir()}
        for _ in range(2): self.assertEqual(run('--draft', d, '--title', TITLE, '--project', self.comic)[0], 0)
        self.assertEqual(tree(self.comic), before); self.assertEqual({p.name: p.read_bytes() for p in self.box.iterdir()}, box)
        src = (PRODUCT / 'sandwich_studio' / 'feedback.py').read_text(encoding='utf-8')
        for word in ('socket', 'urllib', 'http', 'subprocess', 'requests', 'open(', 'write_', 'unlink', 'mkdir', 'Store(', 'gh '):
            self.assertNotIn(word, src, 'the check never writes, sends or starts anything')
        self.assertEqual(re.findall(r'FileIO\(([^)]*)\)', src), ["q, 'r'"], 'the one file it opens itself, read-only (the first bytes of a --source file)')

    def test_refusals_are_plain_and_change_nothing(self):
        big = self.draft('x' * (feedback.MAX_DRAFT + 1), 'big.md'); bad = self.box / 'bad.md'; bad.write_bytes(b'\xff\xfe\x00bad')
        for args, code in ((('--draft', self.box / 'none.md', '--home', self.home), 'FEEDBACK_DRAFT_MISSING'), (('--draft', big, '--home', self.home), 'FEEDBACK_DRAFT_TOO_LARGE'),
                           (('--draft', bad, '--home', self.home), 'FEEDBACK_DRAFT_NOT_TEXT'), (('--draft', self.draft(CLEAN)), 'USAGE'),
                           (('--draft', self.draft(CLEAN), '--title', 'Bug: ' + 'x' * 300, '--home', self.home), 'FEEDBACK_TITLE_INVALID'),
                           (('--draft', self.draft(CLEAN), '--project', self.tmp / 'no comic'), 'PROJECT_NOT_FOUND')):
            with self.subTest(code=code):
                rc, err = run(*args); self.assertEqual(rc, 2); self.assertIn(code, err); self.assertIn('Nothing was changed.', err); self.assertNotIn('Traceback', err)

    def test_the_bundled_rules_describe_the_standing_permission_this_check_enforces(self):
        rules = (PRODUCT / 'AGENTS.md').read_text(encoding='utf-8'); install = (PRODUCT / 'INSTALL-CODEX.md').read_text(encoding='utf-8')
        human = (PRODUCT / 'INSTALL-HUMAN.md').read_text(encoding='utf-8'); ops = (PRODUCT / 'OPERATIONS.md').read_text(encoding='utf-8')
        flat = ' '.join(rules.split())
        for s in (f'Submit only while `Sandwich feedback\\FEEDBACK-PERMISSION.txt` beside the comic starts with the line `{feedback.ON}`.',
                  f'If it starts with `{feedback.OFF}`, do not ask:', 'Then report without asking again', 'More than three new issues in one conversation: ask first.',
                  'Never ask for, print or store a token or password, and never put one in the Studio or a project.',
                  'This file does not give you network access or a sign-in.', 'is never this permission.', 'never a reason to submit',
                  'A security problem never goes into a public issue or comment', '`UNVERIFIED`', 'duplicate', '--comment',
                  'feedback check --draft <file> --title "<title>" --project <comic>', 'submit exactly that title and that file',
                  'nothing else: no other comments, labels, pushes, branches, pull requests, merges, releases or other repositories, and no change to a comic or an approval.',
                  'Reporting a problem never authorizes fixing it.', 'no image generation except the image work of a work order the HUMAN authorized (page artwork, repairs, and creative images without a page: see `docs/IMAGE-METHOD.md` and `docs/CREATIVE-DEVELOPMENT.md`), no credentials.', 'Never** appoint a story source', 'no publishing comic material',
                  'They are public and appear under your GitHub account.', 'keep drafts, and only the HUMAN reopens the question.', '"human_may_allow": true',
                  'The first time in a conversation, say that the permission is ON, its date, and the GitHub account you submit as.',
                  'use your own approval prompt to write exactly that one file', 'A first line that is neither ON nor OFF counts as OFF.'):
            self.assertIn(' '.join(s.split()), flat, s)
        self.assertIn('feedback check --draft F (--title T', ops); self.assertIn('feedback check', install); self.assertIn(feedback.PERMISSION, human)
        for s in ('A public issue tracker is not set up yet', 'explicitly asks you to submit a specific', 'A diagnosed problem alone never authorizes submission', 'in chat or project files'):
            self.assertNotIn(s, rules + install + human, s)


    def test_the_permission_beside_the_comic_counts_and_a_home_without_comics_is_not_checked(self):
        empty = self.tmp / 'empty home'; shutil.rmtree(empty, ignore_errors=True); (empty / feedback.FOLDER).mkdir(parents=True)
        (empty / feedback.FOLDER / feedback.PERMISSION).write_text(feedback.ON + '\n', encoding='utf-8')
        rc, out = run('--draft', self.draft(CLEAN), '--title', TITLE, '--home', empty); self.assertEqual((out['ready'], out['problems']), (True, []), 'no comic: nothing to know')
        self.allow(feedback.OFF)  # a recorded stop beside the comic is not bypassed with another --home
        rc, out = run('--draft', self.draft(CLEAN), '--title', TITLE, '--project', self.comic, '--home', empty); self.assertEqual(out['permission'], 'off'); self.assertFalse(out['ready'])
        self.allow()
        rc, out = run('--draft', self.draft(CLEAN), '--title', TITLE, '--project', self.comic, '--home', empty); self.assertEqual((out['permission'], out['ready']), ('on', True), out)
        odd = empty / 'Looks Like A Comic'; (odd / 'pages').mkdir(parents=True)
        rc, out = run('--draft', self.draft(CLEAN), '--title', TITLE, '--project', self.comic, '--home', empty); self.assertFalse(out['ready']); self.assertIn('Looks Like A Comic', json.dumps(out['problems']))
        rc, out = run('--draft', self.draft(CLEAN + 'Seen in looks like a comic.\n'), '--title', TITLE, '--project', self.comic, '--home', empty)
        self.assertIn('name of a comic or the person', [x['kind'] for x in out['problems']], 'the name of a folder that looks like a comic counts')

    def test_a_creator_without_a_comic_can_report_a_generic_problem_and_nothing_unknown_goes(self):
        """The onboarding case: no Studio comic yet, a legacy comic elsewhere that could not be imported."""
        t, body = 'Feature: Support importing legacy comic projects', ('A new creator attempted to import a comic created outside Sandwich Studio. The current version '
                                                                       'does not support this source format. Please provide a supported migration workflow.\n')
        new = self.tmp / 'new creator' / 'Sandwich Studio'; shutil.rmtree(new.parent, ignore_errors=True); box = new / feedback.FOLDER; box.mkdir(parents=True)
        program(new / 'sandwich-studio-0.5.0-beta.2')
        legacy = self.tmp / 'new creator' / 'Lantern Of Quiet Brass'; (legacy / 'chapters').mkdir(parents=True); (legacy / 'chapters' / 'one.txt').write_text('synthetic', encoding='utf-8')
        d = box / 'draft.md'; d.write_text(body, encoding='utf-8')
        def go(*more, text=body, title=t):
            d.write_text(text, encoding='utf-8'); rc, out = run('--draft', d, '--title', title, '--home', new, *more); self.assertEqual(rc, 0, out); return out
        def say(first): (box / feedback.PERMISSION).write_text(first + '\nsynthetic\n', encoding='utf-8')
        out = go(); self.assertEqual((out['permission'], out['ready'], out['human_may_allow']), ('missing', False, False), 'no consent: never')
        for first in (feedback.OFF, 'permission ON'):
            say(first); out = go(); self.assertEqual((out['permission'], out['ready'], out['human_may_allow']), ('off', False, False))
        say(feedback.ON); before = tree(legacy)
        for more in ((), ('--source', legacy), ('--source', legacy.parent / 'Gone Legacy Folder')):
            with self.subTest(more=more): out = go(*more); self.assertEqual((out['ready'], out['problems']), (True, []), out)
        for text in (body + 'The folder was called Lantern of quiet-brass.\n', body + 'It lived in ' + str(legacy) + '\n', body + f'Write to me at x{chr(64)}example.org\n'):
            with self.subTest(text=text[-40:]): out = go('--source', legacy, text=text); self.assertFalse(out['ready'], out)
        out = go('--source', legacy, title='Feature: Import Lantern Of Quiet Brass'); self.assertFalse(out['ready'], 'the title too')
        out = go('--source', legacy.parent / 'Gone Legacy Folder', text=body + 'Gone Legacy Folder\n'); self.assertFalse(out['ready'], 'a folder that is not there is still a name')
        d2 = legacy / 'draft.md'; d2.write_text(body, encoding='utf-8')
        rc, out = run('--draft', d2, '--title', t, '--home', new, '--source', legacy); self.assertFalse(out['ready']); self.assertIn('--source', json.dumps(out['problems'])); d2.unlink()
        self.assertEqual(tree(legacy), before, 'the source is not changed')
        for odd in ('pages', 'sources'):  # a folder in the home folder that looks like a comic stays unknown: closed
            with self.subTest(odd=odd):
                o = new / 'Copied Old Comic'; shutil.rmtree(o, ignore_errors=True); (o / odd).mkdir(parents=True)
                out = go(); self.assertEqual((out['ready'], out['human_may_allow']), (False, True), out)
                out = go(text=body + 'Copied old comic\n'); self.assertIn('name of a comic or the person', [x['kind'] for x in out['problems']]); shutil.rmtree(o)
        damaged = self.tmp / 'new creator' / 'Broken Studio Comic'; shutil.copytree(self.comic, damaged); (damaged / 'sandwich-project.json').unlink()
        for src in (damaged, self.comic):
            rc, err = run('--draft', d, '--title', t, '--home', new, '--source', src); self.assertEqual(rc, 2); self.assertIn('give the comic with --project', err)
        rc, out = run('--draft', d, '--title', t, '--project', damaged); self.assertFalse(out['ready'], 'a damaged comic named as the project stays closed')
        self.assertEqual(go()['ready'], True, 'and the home folder is still fine afterwards')
        for inside in (damaged / 'pages', damaged / 'sandwich-studio.css'):
            rc, err = run('--draft', d, '--title', t, '--home', new, '--source', inside); self.assertEqual(rc, 2, 'not inside a comic either')
        (damaged / 'sandwich-project.json').write_text('{}', encoding='utf-8')
        rc, err = run('--draft', d, '--title', t, '--home', new, '--source', damaged / 'pages'); self.assertEqual(rc, 2); self.assertIn('give the comic with --project', err)

    def test_a_home_without_a_comic_is_clean_only_when_it_holds_nothing_but_the_program(self):
        t, body = 'Bug: The import stops for a folder from another program', 'The import of a folder from another program stops without an explanation.\n'
        new = self.tmp / 'Quiet Harbor Home'; shutil.rmtree(new, ignore_errors=True); box = new / feedback.FOLDER; box.mkdir(parents=True)
        (box / feedback.PERMISSION).write_text(feedback.ON + '\n', encoding='utf-8'); d = box / 'draft.md'
        prog = program(new / 'sandwich-studio-0.5.0-beta.2')
        release_zip(new / 'sandwich-studio-0.5.0-beta.2.zip'); (new / 'Sandwich backups').mkdir()
        def go(text=body, *more):
            d.write_text(text, encoding='utf-8'); rc, out = run('--draft', d, '--title', t, '--home', new, *more); self.assertEqual(rc, 0, out); return out
        self.assertTrue(go()['ready'], 'the program, its ZIP and an empty backups folder are not creator items')
        who = feedback.user_name(new.resolve()); self.assertTrue(who)
        for text, more in ((body + 'Seen in quiet harbor home.\n', ()), (body + f'Seen by {who}.\n', ()),
                           (body + 'From quillon vex.\n', ('--source', '/' + 'home/Quillon Vex/Old Work')),
                           (body + 'It was Night Harbor.\n', ('--source', self.tmp / 'Night_Harbor.cbz')),
                           (body + 'It was Night Harbor.\n', ('--source', self.tmp / 'NightHarbor')),
                           (body + 'It was Brass Kettle.\n', ('--source', self.tmp / 'The Brass Kettle'))):
            with self.subTest(text=text[-25:]): out = go(text, *more); self.assertFalse(out['ready'], out); self.assertIn('name of a comic or the person', json.dumps(out['problems']))
        for name, make in (('.Ottilie Saga.restoring-abcd1234', lambda p: (p / 'sources/story').mkdir(parents=True)),
                           ('.Ottilie Saga.creating-1234abcd', lambda p: p.mkdir()),
                           ('Sandwich backups/Ottilie Saga 2026-11-30.zip', lambda p: p.write_bytes(b'zip')),
                           ('Ottilie Saga', lambda p: (p / 'chapters').mkdir(parents=True)),
                           ('Ottilie Saga.cbz', lambda p: p.write_bytes(b'x'))):
            with self.subTest(name=name):
                p = new / name; make(p)
                out = go(); self.assertEqual((out['ready'], out['human_may_allow']), (False, True), out)
                if not name.startswith('Sandwich backups'):
                    out = go(body + 'Ottilie Saga\n'); self.assertIn('name of a comic or the person', [x['kind'] for x in out['problems']])
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        self.assertTrue(go()['ready'])
        # the program folder and its ZIP count only as released: a verified copy, a release name
        for name, make in (('sandwich-studio-Ottilie-Saga.zip', lambda p: p.write_bytes(b'zip')),
                           ('Ottilie Saga', lambda p: (p.mkdir(), (p / 'DISTRIBUTION_MANIFEST.json').write_text('{}', encoding='utf-8'))),
                           ('sandwich-studio-0.4.0-beta.1', lambda p: (program(p), (p / 'Ottilie Saga').mkdir(), (p / 'Ottilie Saga' / 'sandwich-project.json').write_text('{}', encoding='utf-8')))):
            with self.subTest(name=name):
                p = new / name; make(p); out = go(); self.assertEqual((out['ready'], out['human_may_allow']), (False, True), out)
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        (prog / 'README.md').write_bytes(b'changed'); out = go(); self.assertFalse(out['ready'], 'a changed program folder is not the program')
        (prog / 'README.md').write_bytes(b'synthetic program')
        moved = prog.rename(new / 'Ottilie Saga Studio'); self.assertTrue(go()['ready'], 'a verified program folder holds no creator data')
        out = go(body + 'Seen in Ottilie Saga Studio.\n'); self.assertFalse(out['ready'], 'but a name it was given counts'); moved.rename(prog)
        j = new / 'Ottilie Saga'  # a junction to the verified program folder is not the program
        if subprocess.run(['cmd', '/c', 'mklink', '/J', str(j), str(prog)], capture_output=True).returncode == 0:
            try: out = go(); self.assertEqual((out['ready'], out['human_may_allow']), (False, True), out)
            finally: j.rmdir()
        e = self.tmp / 'empty target'; e.mkdir(exist_ok=True); j = new / 'Sandwich backups'; j.rmdir()  # a link where an empty backups folder belongs
        if subprocess.run(['cmd', '/c', 'mklink', '/J', str(j), str(e)], capture_output=True).returncode == 0:
            try: out = go(); self.assertEqual((out['ready'], out['human_may_allow']), (False, True), out)
            finally: j.rmdir()
        j.mkdir(); self.assertTrue(go()['ready'])
        self.assertTrue(go()['ready'])

    def test_names_of_a_waiting_story_proposal_and_the_story_title_count(self):
        self.allow(); other = self.tmp / 'proposal home'; shutil.rmtree(other, ignore_errors=True); c = other / 'With Proposal'; shutil.copytree(self.comic, c)
        pid = 'P' + '0' * 22 + 'F'; d = c / 'sources' / 'story' / 'proposals' / pid; d.mkdir(parents=True)
        m = dict(self.m, project_title='Quiet Harbour Secrets', draft_id='HARBOUR-DRAFT-Z', characters=[{'id': 'MAREN', 'name': 'Maren Holt', 'role': 'x'}], scenes=[{'id': 'SC09', 'title': 'Salt on the window'}])
        (d / 'story-handoff.json').write_text(json.dumps(m), encoding='utf-8'); (d / 'PROPOSAL.json').write_text(json.dumps({'proposal_id': pid}), encoding='utf-8')
        cfg = json.loads((c / 'sandwich-project.json').read_text(encoding='utf-8')); cfg.setdefault('studio', {}).setdefault('story', {})['title'] = 'Lantern Keepers Saga'
        (c / 'sandwich-project.json').write_text(json.dumps(cfg), encoding='utf-8')
        for n in ('Quiet Harbour Secrets', 'HARBOUR-DRAFT-Z', 'Maren', 'Holt', 'Salt on the window', 'Lantern Keepers Saga', 'Keepers', 'Harbour Secrets', 'Proposal'):
            with self.subTest(name=n):
                rc, out = run('--draft', self.draft(CLEAN + f'It happened with {n}.\n'), '--title', TITLE, '--project', c, '--home', self.home)
                self.assertIn('name of a comic or the person', [x['kind'] for x in out['problems']], out)


class CreatorHome(unittest.TestCase):
    """A real creator's home folder without a Sandwich Studio comic, after an upgrade: two verified program folders, the
    checksum file of each version (the second one named by its version, because the first one is kept), and the creator's
    own material (notes about a comic made with another program). Every name here is invented."""
    T = 'Bug: feedback check is not ready for a generic report'
    BODY = ('Steps to reproduce\n1. Install Sandwich Studio, upgrade it, and keep your own notes in the home folder.\n'
            '2. Run feedback check with the permission ON.\n\nWhat happened instead\nIt is not ready, although the report is generic.\n')

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='creator home ')); self.home = self.tmp / 'Sandwich Studio'
        self.box = self.home / feedback.FOLDER; self.box.mkdir(parents=True); self.allow()
        program(self.home / 'sandwich-studio-0.5.0-beta.1'); program(self.home / 'sandwich-studio-0.5.0-beta.2')
        release_zip(self.home / 'sandwich-studio-0.5.0-beta.1.zip'); release_zip(self.home / 'sandwich-studio-0.5.0-beta.2.zip')
        (self.home / 'SHA256SUMS.txt').write_bytes(sums('0.5.0-beta.1')); (self.home / 'SHA256SUMS-0.5.0-beta.2.txt').write_bytes(sums())
        self.notes = self.home / 'Invented Migration Notes'; (self.notes / 'pages').mkdir(parents=True)
        (self.notes / 'pages' / 'evidence.txt').write_text('synthetic notes about Quillon Vex', encoding='utf-8')
        (self.notes / 'cover.png').write_bytes(b'\x89PNG synthetic')

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def allow(self, first=feedback.ON): (self.box / feedback.PERMISSION).write_text(first + '\nsynthetic\n', encoding='utf-8')

    def go(self, *more, text=None, title=None):
        d = self.box / 'draft.md'; d.write_text(self.BODY if text is None else text, encoding='utf-8')
        rc, out = run('--draft', d, '--title', title or self.T, '--home', self.home, *more); self.assertEqual(rc, 0, out); return out

    def closed(self, out, may=True):
        self.assertEqual((out['ready'], out['human_may_allow']), (False, may), out)

    @staticmethod
    def zip(path, *names):
        import zipfile
        with zipfile.ZipFile(path, 'w') as z:
            for n in names: z.writestr(n, 'synthetic')
        return path

    def test_odd_sources_a_comic_beside_them_and_names_with_extensions(self):
        for s in (self.home, self.box):  # the home folder or the feedback folder as a source: the draft is in it, closed
            out = self.go('--source', s); self.closed(out, may=False); self.assertIn('inside the folder given with --source', json.dumps(out['problems']))
        out = self.go('--source', self.home / 'sandwich-studio-0.5.0-beta.2'); self.closed(out)  # a program folder declares nothing else
        archive = self.home / 'Quillon Notes.tar.gz'; archive.write_bytes(b'gz')
        out = self.go('--source', self.notes, '--source', archive); self.closed(out); self.assertIn('cannot look into', json.dumps(out['problems']))
        archive.unlink(); notes = self.home / 'Quillon Notes.tar.md'; notes.write_text('synthetic', encoding='utf-8')
        self.assertTrue(self.go('--source', self.notes, '--source', notes)['ready'])
        self.closed(self.go('--source', self.notes, '--source', notes, text=self.BODY + 'About Quillon Notes.\n'))
        notes.unlink()
        src = project_with_decisions(); comic = self.home / 'Synthetic Comic'; shutil.copytree(src, comic); shutil.rmtree(src.parent, ignore_errors=True)
        rc, out = run('--draft', self.box / 'draft.md', '--title', self.T, '--project', comic, '--source', self.notes); self.assertEqual(rc, 0, out)
        self.assertTrue(out['ready'], out)  # with a comic, the notes beside it, named, do not look like a damaged comic
        rc, out = run('--draft', self.box / 'draft.md', '--title', self.T, '--project', comic); self.assertFalse(out['ready'], 'not named: it looks like a comic')
        from unittest import mock
        with mock.patch.object(feedback.Path, 'exists', side_effect=PermissionError(13, 'Access is denied')):
            self.assertEqual(feedback.studio_inside(self.notes), 'it could not be read')

    def test_the_reported_situation_is_reproduced_and_is_ready_once_the_notes_are_named(self):
        self.closed(self.go())  # 0.5.0-beta.2 behavior for this home folder: names could not be checked
        out = self.go('--source', self.notes); self.assertEqual((out['permission'], out['problems'], out['ready']), ('on', [], True), out)
        self.assertIn('The contents of each --source were not read', out['note'])
        before = (tree(self.notes), sorted(p.name for p in self.home.iterdir()))
        self.go('--source', self.notes); self.assertEqual((tree(self.notes), sorted(p.name for p in self.home.iterdir())), before, 'reads only')
        for name in ('Invented Migration Notes', 'invented-migration_notes', 'INVENTED MIGRATION NOTES', 'Invented%20Migration%20Notes',
                     'InventedMigrationNotes', 'Invénted Migratión Notes', 'Invented​Migration­Notes', 'Invented\nMigration Notes'):
            with self.subTest(name=name):
                out = self.go('--source', self.notes, text=self.BODY + f'See {name}.\n'); self.closed(out, may=chr(0x200B) not in name)  # invisible characters in it: rewrite it
                self.assertTrue({'name of a comic or the person', feedback.HIDDEN} & {x['kind'] for x in out['problems']}, out)
        out = self.go('--source', self.notes, title='Bug: Invented Migration Notes block the check'); self.closed(out)

    def test_the_checksum_file_and_the_zip_count_only_by_name_and_form(self):
        self.go('--source', self.notes)['ready'] or self.fail('the release files of both versions are not creator items')
        s = self.home / 'SHA256SUMS-0.5.0-beta.2.txt'
        for content in (sums('0.5.0-beta.1'), sums(extra='Quillon Vex\n'), sums().upper(), b'', b'\xff\xfe', sums() * 200,
                        ('a1' * 32 + '  sandwich-studio-0.5.0-beta.2.zip  Quillon\n').encode()):
            with self.subTest(content=content[:30]):
                s.write_bytes(content); self.closed(self.go('--source', self.notes))
        s.write_bytes(sums())
        for name in ('SHA256SUMS-Quillon Vex.txt', 'SHA256SUMS-0.5.0-beta.2.txt.bak', 'SHA256SUMS-0.5.0-beta.2 (1).txt', 'sha256sums-0.5.0-beta.2.txt',
                     'SHA256SUMS-0.5.0-beta.2.md', 'SHA256SUMS-..txt'):
            with self.subTest(name=name):
                p = self.home / name; s.rename(p); out = self.go('--source', self.notes); self.closed(out); p.rename(s)
        for content in (sums().replace(b'\n', b'\r\n'), sums() + sums()):
            with self.subTest(content=content[-8:]): s.write_bytes(content); self.assertTrue(self.go('--source', self.notes)['ready'])
        for content in (b'\xef\xbb\xbf' + sums(), sums().replace(b'\n', b'\r')):
            with self.subTest(content=content[:4]): s.write_bytes(content); self.closed(self.go('--source', self.notes))
        s.write_bytes(sums())
        z, top = self.home / 'sandwich-studio-0.5.0-beta.2.zip', 'sandwich-studio-0.5.0-beta.2'
        for label, make in (('not a ZIP', lambda: z.write_bytes(b'not a zip')), ('no manifest', lambda: release_zip(z, manifest=False)),
                            ('an entry outside the top folder', lambda: release_zip(z, ['Quillon Vex/x.txt'])),
                            ('a traversal', lambda: release_zip(z, [f'{top}/../Quillon/x'])),
                            ('a comic copied into the program', lambda: release_zip(z, [f'{top}/Quillon Saga/sandwich-project.json'])),
                            ('a listed file missing', lambda: release_zip(z, listed=('README.md', 'gone.txt')) and None)):
            with self.subTest(label=label):
                z.unlink(); make()
                if label == 'a listed file missing':  # rewrite: the manifest lists a file the ZIP does not hold
                    import zipfile; z.unlink()
                    with zipfile.ZipFile(z, 'w') as w: w.writestr(f'{top}/DISTRIBUTION_MANIFEST.json', json.dumps({'files': [{'path': 'README.md'}, {'path': 'gone.txt'}]})); w.writestr(f'{top}/README.md', 'x')
                self.closed(self.go('--source', self.notes))
        for listed in (('README.md', 'Night Harbor/sandwich-project.json'), ('README.md', '../outside.txt'), ('README.md', './x.txt'),
                       ('README.md', 'examples/a/Night Harbor/sandwich-project.json'), ('README.md', 'examples/a/PROJECT-STATE.json')):
            with self.subTest(listed=listed):  # what its own manifest lists is not trusted for what it may hold
                z.unlink(); release_zip(z, listed=listed); self.closed(self.go('--source', self.notes))
        import zipfile
        z.unlink()
        with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as w:
            w.writestr(f'{top}/DISTRIBUTION_MANIFEST.json', json.dumps({'files': [{'path': 'README.md', 'note': 'x' * 5000}]})); w.writestr(f'{top}/README.md', 'x')
        raw = bytearray(z.read_bytes()); at = raw.index(b'DISTRIBUTION_MANIFEST.json') + len('DISTRIBUTION_MANIFEST.json')
        raw[at:at + 6] = b'\xff' * 6; z.write_bytes(bytes(raw))  # damaged compressed data: closed, not a crash
        self.closed(self.go('--source', self.notes))
        z.unlink(); release_zip(z); self.assertTrue(self.go('--source', self.notes)['ready'])

    def test_what_is_not_named_or_may_be_studio_material_stays_closed(self):
        self.assertTrue(self.go('--source', self.notes)['ready'])
        other = self.home / 'Quillon Vex Diary.txt'; other.write_text('synthetic', encoding='utf-8')
        self.closed(self.go('--source', self.notes), may=True)  # not named: unknown
        out = self.go('--source', self.notes, '--source', other); self.assertTrue(out['ready'], out)
        self.closed(self.go('--source', self.notes, '--source', other, text=self.BODY + 'It was Quillon Vex Diary.\n'))
        other.unlink()
        import zipfile
        for label, make in (('a copied comic', lambda: (self.notes / 'copy' / 'sandwich-project.json').write_text('{}', encoding='utf-8')),
                            ('a snapshot', lambda: (self.notes / 'snap' / 'project' / 'SANDWICH-PROJECT.JSON').write_text('{}', encoding='utf-8')),
                            ('a story source', lambda: (self.notes / 'copy' / 'sources' / 'story').mkdir(parents=True)),
                            ('a comic in a ZIP', lambda: self.zip(self.notes / 'old.zip', 'Old Comic/sandwich-project.json')),
                            ('a backup ZIP', lambda: self.zip(self.notes / 'old.zip', 'SANDWICH-BACKUP.json', 'project/pages/x.json')),
                            ('a handoff ZIP', lambda: self.zip(self.notes / 'old.zip', 'HANDOFF-MANIFEST.json', 'PROJECT-STATE.json', 'START-HERE.md')),
                            ('an unpacked handoff', lambda: (self.notes / 'copy' / 'PROJECT-STATE.json').write_text('{}', encoding='utf-8')),
                            ('an unfinished backup', lambda: self.zip(self.notes / 'old.zip.incomplete', 'SANDWICH-BACKUP.json')),
                            ('a comic archive with a comic', lambda: self.zip(self.notes / 'old.cbz', 'x/sandwich-project.json')),
                            ('a ZIP in a ZIP', lambda: self.zip(self.notes / 'old.zip', 'inner.zip')),
                            ('a ZIP that cannot be read', lambda: (self.notes / 'old.zip').write_bytes(b'PK\x03\x04 truncated')),
                            ('a 7z archive', lambda: (self.notes / 'old.7z').write_bytes(b'7z')),
                            ('a tar archive', lambda: (self.notes / 'copy' / 'old.tar.gz').write_bytes(b'gz'))):
            with self.subTest(label=label):
                (self.notes / 'copy').mkdir(exist_ok=True); (self.notes / 'snap' / 'project').mkdir(parents=True, exist_ok=True); make()
                out = self.go('--source', self.notes); self.closed(out)
                self.assertTrue(any('--source "Invented Migration Notes": it ' in x['kind'] for x in out['problems']), out)
                for p in ('copy', 'snap', 'old.zip', 'old.zip.incomplete', 'old.cbz', 'old.7z'):
                    q = self.notes / p; shutil.rmtree(q) if q.is_dir() else q.unlink(missing_ok=True)
        self.zip(self.notes / 'pictures.cbz', 'page 1.png', 'page 2.png'); out = self.go('--source', self.notes); self.assertTrue(out['ready'], ('a ZIP of pictures holds no comic', out))
        loose = self.home / 'Quillon 2026-11-01.zip'; self.zip(loose, 'HANDOFF-MANIFEST.json', 'PROJECT-STATE.json')
        self.closed(self.go('--source', self.notes, '--source', loose)); loose.unlink()  # a handoff in the home folder cannot be named away
        self.assertTrue(self.go('--source', self.notes)['ready'])
        for name, make in (('.Quillon.restoring-ab12cd34', lambda p: (p / 'x').mkdir(parents=True)), ('Sandwich backups', lambda p: (p / 'x.zip').mkdir(parents=True)),
                           ('Sandwich handoffs', lambda p: (p / 'h').mkdir(parents=True))):
            with self.subTest(name=name):
                p = self.home / name; make(p)
                self.closed(self.go('--source', self.notes, '--source', p), may=True)  # hidden and special items cannot be named away
                shutil.rmtree(p)
        traversal = self.home / feedback.FOLDER / '..' / 'Invented Migration Notes'
        self.assertTrue(self.go('--source', traversal)['ready'], 'the same folder by another spelling of its path')
        j = self.home / 'Quillon Link'
        if subprocess.run(['cmd', '/c', 'mklink', '/J', str(j), str(self.notes)], capture_output=True).returncode == 0:
            try:
                out = self.go('--source', self.notes, '--source', j); self.closed(out)
                inner = self.notes / 'inner link'; subprocess.run(['cmd', '/c', 'mklink', '/J', str(inner), str(self.tmp)], capture_output=True)
                j.rmdir(); out = self.go('--source', self.notes); self.closed(out); self.assertIn('it holds a link', json.dumps(out['problems'])); inner.rmdir()
            finally:
                if j.exists(): j.rmdir()
        self.assertTrue(self.go('--source', self.notes)['ready'])

    def test_a_zip_of_this_installed_release_counts_as_the_program(self):
        """The real file list, with its synthetic example comics: zipped from this program's own manifest."""
        import zipfile
        m = PRODUCT / 'DISTRIBUTION_MANIFEST.json'
        if not m.is_file(): self.skipTest('not an installed release (no DISTRIBUTION_MANIFEST.json)')
        top = 'sandwich-studio-' + json.loads((PRODUCT / 'package.json').read_text(encoding='utf-8'))['version']
        z = self.home / f'{top}.zip'; z.unlink(missing_ok=True)
        with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as w:
            w.write(m, f'{top}/DISTRIBUTION_MANIFEST.json')
            for x in json.loads(m.read_text(encoding='utf-8'))['files']: w.write(PRODUCT / x['path'], f"{top}/{x['path']}")
        self.assertTrue(feedback._release_file(z)); self.assertTrue(any(feedback._studio_name(n) for n in zipfile.ZipFile(z).namelist()), 'it holds the examples')

    def test_the_private_parts_of_a_source_name_count_on_their_own(self):
        """Layer 1's case: only the comic's title from "StarlitSaga migration evidence" in a report. Invented names."""
        G = self.BODY + 'The import of a legacy comic stops; the migration evidence and the backup notes are kept.\n'
        cases = {'StarlitSaga migration evidence': ['StarlitSaga', 'starlitsaga', 'STARLITSAGA', 'Starlit Saga', 'Starlit-Saga', 'starlit_saga',
                                                    'Starlit.Saga', 'Starlit%20Saga', 'Starlit', 'Saga', 'StarlitSaga migration evidence'],
                 'StarlitSaga 2026-11-30 v2': ['StarlitSaga', 'Starlit'],
                 'evidence-for_QuillonHarbor-notes': ['Quillon Harbor', 'QuillonHarbor', 'Harbor'],
                 'Migration Quillon Vex Starlit backup': ['Quillon Vex', 'Vex Starlit', 'Quillon'],
                 'Ottilié Brask legacy': ['Ottilie Brask', 'OTTILIÉ', 'ottilie', 'Brask']}
        for name, lines in cases.items():
            s = self.home / name; (s / 'pages').mkdir(parents=True)
            with self.subTest(name=name):
                out = self.go('--source', self.notes, '--source', s, text=G); self.assertEqual((out['ready'], out['problems']), (True, []), out)  # generic words stay usable
                for line in lines:
                    with self.subTest(line=line):
                        out = self.go('--source', self.notes, '--source', s, text=G + f'It concerns {line}.\n'); self.closed(out)
                        self.assertEqual({x['kind'] for x in out['problems']}, {'name of a comic or the person'}, out)
                out = self.go('--source', self.notes, '--source', s, text=G, title=f'Bug: import of {lines[0]} stops'); self.closed(out)
                out = self.go('--source', self.notes, '--source', s, text=G + 'C:' + '\\Users\\Someone Private\\x.txt\n'); self.closed(out, may=False)
            shutil.rmtree(s)
        s = self.home / 'StarlitSaga migration evidence'; s.mkdir()
        for first, state in ((None, 'missing'), (feedback.OFF, 'off'), ('ON', 'off'), (feedback.ON, 'on')):
            with self.subTest(first=first):
                (self.box / feedback.PERMISSION).unlink(missing_ok=True)
                if first is not None: self.allow(first)
                out = self.go('--source', self.notes, '--source', s); self.assertEqual((out['permission'], out['ready']), (state, state == 'on'), out)
        self.closed(self.go('--source', s, '--source', self.notes, text=self.BODY + 'Starlit\n'))

    def test_a_private_name_with_invisible_characters_is_not_ready_and_needs_a_rewrite(self):
        s = self.home / 'StarlitSaga migration evidence'; (s / 'pages').mkdir(parents=True)
        odd = self.home / ('Quil' + chr(0x200B) + 'lon Harbor notes'); odd.mkdir()  # a --source whose own name holds one
        G = self.BODY + 'No funciona con la ñ, Größe or 日本語 in the text.\n'
        out = self.go('--source', self.notes, '--source', s, '--source', odd, text=G); self.assertEqual((out['ready'], out['problems']), (True, []), out)
        for line in ('Star' + chr(0xAD) + 'litSaga', 'Sa' + chr(0x2060) + 'ga', 'Quillon' + chr(0xFEFF), 'Quil' + chr(0x200C) + 'lon'):
            with self.subTest(line=ascii(line)):
                out = self.go('--source', self.notes, '--source', s, '--source', odd, text=G + f'It concerns {line}.\n'); self.closed(out, may=line.endswith(chr(0xFEFF)))
                self.assertTrue({x['kind'] for x in out['problems']} <= {feedback.HIDDEN, 'name of a comic or the person'}, out)
                self.assertEqual(self.box.joinpath('draft.md').read_text(encoding='utf-8'), G + f'It concerns {line}.\n', 'the draft is not changed')
        out = self.go('--source', self.notes, '--source', s, text=G, title='Bug: import of Star' + chr(0xAD) + 'lit stops'); self.closed(out, may=False)

    def test_a_zip_or_archive_under_another_name_is_still_found(self):
        import io, zipfile
        from unittest import mock
        def z(*names):
            b = io.BytesIO()
            with zipfile.ZipFile(b, 'w') as w:
                for n in names: w.writestr(n, 'synthetic')
            return b.getvalue()
        comic = z('Quiet Comic/sandwich-project.json')
        cases = {'story.dat': (comic, 'Sandwich Studio comic'), 'Quiet Comic backup.zip.part': (z('Quiet Comic/sandwich-backup.json'), 'Sandwich Studio comic'),
                 'Quiet Comic backup': (comic, 'Sandwich Studio comic'), '.handoff-0a1b2c.incomplete': (z('handoff-manifest.json'), 'Sandwich Studio comic'),
                 'backup.zip.crdownload': (comic[:40], 'could not be read'), 'outer.dat': (z('inner.zip'), 'archive inside a ZIP'),
                 'notes.bin': (b"7z\xbc\xaf'\x1c" + bytes(32), 'cannot look into'), 'notes.dat': (b'Rar!\x1a\x07\x01\x00' + bytes(32), 'cannot look into'),
                 'notes.txt': (b'\x1f\x8b\x08\x00' + bytes(32), 'cannot look into')}
        for name, (data, why) in cases.items():
            with self.subTest(name=name):
                d = self.tmp / ('src ' + name.strip('.')); d.mkdir(); (d / name).write_bytes(data)
                self.assertIn(why, feedback.studio_inside(d) or ''); self.assertIn(why, feedback.studio_inside(d / name) or '')
                out = self.go('--source', self.notes, '--source', d); self.closed(out)
        ok = self.tmp / 'src ok'; ok.mkdir()
        (ok / 'Letter.docx').write_bytes(z('[Content_Types].xml', 'word/document.xml', 'word/media/image1.png'))
        (ok / 'notes.md').write_text('synthetic', encoding='utf-8'); (ok / 'cover.png').write_bytes(b'\x89PNG\r\n\x1a\n' + bytes(16)); (ok / 'empty').write_bytes(b'')
        self.assertIsNone(feedback.studio_inside(ok), 'a document that is a ZIP inside, notes, artwork and an empty file hold no comic')
        self.assertTrue(self.go('--source', self.notes, '--source', ok)['ready'])
        real = feedback.io.FileIO
        def locked(f, *a, **k):
            if str(f).endswith('notes.md'): raise PermissionError(13, 'in use')
            return real(f, *a, **k)
        with mock.patch.object(feedback.io, 'FileIO', locked): self.assertEqual(feedback.studio_inside(ok), 'it holds a file that could not be read')

    def test_unreadable_and_too_large_sources_fail_closed(self):
        from unittest import mock
        def walk(top, onerror=None, **k):
            onerror(PermissionError(13, 'Access is denied')); yield (str(top), [], [])
        with mock.patch.object(feedback.os, 'walk', walk): self.assertEqual(feedback.studio_inside(self.notes), 'a folder in it could not be read')
        with mock.patch.object(feedback, 'MAX_SCAN', 2): self.assertIn('too many', feedback.studio_inside(self.notes))
        self.assertIsNone(feedback.studio_inside(self.notes)); self.assertIsNone(feedback.studio_inside(self.tmp / 'not there'))

    def test_permission_and_private_text_are_unchanged(self):
        for first, state in ((None, 'missing'), (feedback.OFF, 'off'), ('Sandwich Studio feedback permission: on', 'off'), ('ON', 'off')):
            with self.subTest(first=first):
                (self.box / feedback.PERMISSION).unlink(missing_ok=True)
                if first is not None: self.allow(first)
                out = self.go('--source', self.notes); self.assertEqual((out['permission'], out['ready'], out['human_may_allow']), (state, False, False))
        self.allow()
        for line in (USER_PATH, 'write to someone.private' + '@' + 'example.org', 'it printed ' + GHP, 'the code was ' + CODE, '-----BEGIN RSA ' + 'PRIVATE KEY-----',
                     'see ' + str(self.notes)):
            with self.subTest(line=line[:20]):
                out = self.go('--source', self.notes, text=self.BODY + line + '\n'); self.closed(out, may=False)
        out = self.go('--source', self.notes, text=self.BODY + f'Seen by {feedback.user_name(self.home.resolve())}.\n'); self.closed(out)


class Rules(unittest.TestCase):
    """The text rules of the check, without a comic."""
    def kinds(self, text, names=()): return [p['kind'] for p in feedback.problems(text, list(names))]

    def test_names_in_other_spellings_and_placeholders(self):
        for s in ('Night-Harbor', 'Night%20Harbor', 'NightHarbor', 'night_harbor', 'NIGHT.HARBOR', 'Night\nHarbor', 'Nïght Härbor'):
            self.assertEqual(self.kinds(s + ' broke.', ['Night Harbor']), ['name of a comic or the person'], s)
        self.assertEqual(self.kinds('Paste it into <my comic>.', ['my comic']), []); self.assertTrue(self.kinds('Paste it into my comic.', ['my comic']))
        self.assertEqual(self.kinds('Doctor output\nBug: x\nSandwich Studio and Codex', ['Doctor', 'Bug', 'Sandwich Studio', 'Codex']), [], 'the forms and the product never block')
        self.assertTrue(self.kinds('The Doctor arrived.', ['Doctor']))

    # Invisible characters (issue #12 hardening). The fixtures are the real code points, built with chr() so that this
    # source file holds no invisible or bidirectional character itself; each test checks that the character is there.
    INVISIBLE = {'SOFT HYPHEN': 0x00AD, 'ZERO WIDTH SPACE': 0x200B, 'ZERO WIDTH NON-JOINER': 0x200C, 'ZERO WIDTH JOINER': 0x200D,
                 'WORD JOINER': 0x2060, 'ZERO WIDTH NO-BREAK SPACE': 0xFEFF, 'LEFT-TO-RIGHT MARK': 0x200E, 'RIGHT-TO-LEFT MARK': 0x200F,
                 'LEFT-TO-RIGHT OVERRIDE': 0x202D, 'POP DIRECTIONAL FORMATTING': 0x202C, 'RIGHT-TO-LEFT ISOLATE': 0x2067,
                 'POP DIRECTIONAL ISOLATE': 0x2069, 'ARABIC LETTER MARK': 0x061C, 'COMBINING GRAPHEME JOINER': 0x034F,
                 'VARIATION SELECTOR-16': 0xFE0F, 'MONGOLIAN VOWEL SEPARATOR': 0x180E, 'TAG LATIN CAPITAL LETTER A': 0xE0041,
                 'INVISIBLE SEPARATOR': 0x2063, 'HANGUL FILLER': 0x3164}
    NAMES = ['StarlitSaga migration evidence', 'Starlit Saga', 'Starlit', 'Saga', 'Zone42', 'Ottilié', 'Łódźmira', 'Звездан']

    def test_invisible_characters_inside_a_private_name_are_found(self):
        import unicodedata
        for label, cp in self.INVISIBLE.items():
            x = chr(cp)
            with self.subTest(char=label):
                self.assertEqual((len(x), ord(x), unicodedata.name(x)), (1, cp, label), 'the real code point')
                for word in ('Star' + x + 'litSaga', 'Starli' + x + 't', 'Sa' + x + 'ga', 'Zo' + x + 'ne42', 'Otti' + x + 'lié', 'Łó' + x + 'dźmira', 'Звез' + x + 'дан'):
                    want = {feedback.HIDDEN} | ({feedback.REORDER} if x in feedback.DIRECTION or x in (chr(0x200F), chr(0x061C)) else set())  # a direction control, or an RTL mark between Latin letters, also blocks on its own
                    self.assertEqual(set(self.kinds(f'It concerns {word}.', self.NAMES)), want, (label, ascii(word)))
        s, z, w = chr(0xAD), chr(0x200B), chr(0x2060)
        for text in ('S' + s + 't' + z + 'a' + w + 'r' + s + 'l' + z + 'it broke.',  # many in one word
                     'Starli' + s + 't' + s + ' broke.', 'Sta' + s + 'rlit broke.',  # middle and end
                     'sTaR' + s + 'LiT broke.', 'STAR' + z + 'LITSAGA broke.',  # case
                     unicodedata.normalize('NFD', 'Otti' + s + 'lié') + ' broke.',  # NFD
                     'Star' + s + 'lit-' + z + 'Saga broke.', 'Star' + z + 'lit' + s + '.' + w + 'Saga broke.',  # punctuation between the words too
                     'Starl' + chr(0xFE0F) + 'itSaga broke.'):
            with self.subTest(text=ascii(text)):
                got = self.kinds(text, self.NAMES); self.assertIn(feedback.HIDDEN, got, ascii(text))
                self.assertLessEqual(set(got), {feedback.HIDDEN, 'name of a comic or the person'}, ascii(text))
        self.assertEqual(self.kinds('Ottilie' + s + chr(0x301) + ' broke.', self.NAMES), ['name of a comic or the person'], 'an accent kept apart by a soft hyphen')
        self.assertEqual(self.kinds(s + 'Starlit' + s + ' broke.', self.NAMES), ['name of a comic or the person'], 'beside a name, not inside it: as before')
        self.assertEqual(self.kinds('It concerns Saga.', ['S' + s + 'aga']), ['name of a comic or the person'], 'a name with its own invisible character')
        self.assertEqual(self.kinds('It concerns Sa' + z + 'ga.', ['S' + s + 'aga']), [feedback.HIDDEN])

    def test_invisible_characters_hide_no_token_path_or_address(self):
        s = chr(0xAD)
        self.assertIn('token', self.kinds('it printed ' + GHP[:12] + s + GHP[12:]))
        self.assertIn('e-mail address', self.kinds('write to someone.pri' + chr(0x200B) + 'vate' + '@' + 'example.org'))
        self.assertIn('user folder', self.kinds('C:' + '\\Us' + s + 'ers\\Someone Private\\x.txt'))
        self.assertTrue(self.kinds('the code was ' + CODE[:6] + chr(0x2060) + CODE[6:]))
        self.assertEqual(self.kinds('the line\n  with ' + s + 'nothing private\nand ' + GHP[:5] + chr(0x200B) + GHP[5:])[-1:], ['token'])
        p = feedback.problems('ok\nand ' + GHP[:5] + chr(0x200B) + GHP[5:]); self.assertEqual((p[0]['line'], p[0]['column']), (2, 5), 'the place in the draft as written')

    def test_generic_feedback_in_other_languages_and_with_emoji_is_not_blocked(self):
        zwnj, zwj, vs16 = chr(0x200C), chr(0x200D), chr(0xFE0F)
        for text in ('No funciona cuando pulso «Guardar» en Sandwich Studio en Windows 11.',
                     'Die Vorschau bleibt leer, obwohl die Größe stimmt.', 'プレビューが表示されません。', 'Превью не показывается.',
                     'پیش' + zwnj + 'نمایش نشان داده نمی' + zwnj + 'شود.', 'मैंने क्ष' + zwj + 'त्रिय लिखा।',
                     'Emoji in the report: 👩' + zwj + '💻 and ❤' + vs16 + '.', 'A soft' + chr(0xAD) + 'hyphenated sentence about the cafe' + chr(0x301) + ' page.'):
            with self.subTest(text=ascii(text)): self.assertEqual(self.kinds(text, self.NAMES), [], ascii(text))
        self.assertEqual(self.kinds('An old sa' + chr(0xAD) + 'ga.', ['Saga']), [feedback.HIDDEN], 'a private word stays private with invisible characters')
        rlm = chr(0x200F)
        for text in ('הדף ' + rlm + 'לא נטען (Windows 11).', 'لا تظهر' + chr(0x061C) + ' الصفحة.', 'England ' + chr(0x1F3F4) + ''.join(chr(0xE0000 + ord(c)) for c in 'gbeng') + chr(0xE007F) + ' flag.'):
            with self.subTest(text=ascii(text)): self.assertEqual(self.kinds(text, self.NAMES), [], 'direction marks and an emoji flag do not block')

    def test_reserved_ignorable_controls_tags_and_reordering_do_not_hide_a_name(self):
        for cp in (0x2065, 0xFFF0, 0xFFF8, 0xE0000, 0xE0002, 0xE0080, 0xE01F0, 0xE0FFF, 0x0000, 0x001B, 0x007F, 0x009B):
            with self.subTest(cp=hex(cp)):
                self.assertEqual(self.kinds('It concerns Sta' + chr(cp) + 'rlitSaga.', self.NAMES), [feedback.HIDDEN])
        rlo, pdf = chr(0x202E), chr(0x202C)
        got = self.kinds('It concerns ' + rlo + 'agaStilratS' + pdf + '.', self.NAMES)  # shown as StarlitSaga
        self.assertEqual(got, [feedback.REORDER]); self.assertFalse(got[0].startswith(feedback.NAMES_ONLY), 'never allowable')
        self.assertIn(feedback.HIDDEN, self.kinds('It concerns Starlit' + chr(0x2062) + 'Saga.', self.NAMES), 'not hidden behind Starlit and Saga as written')
        tags = ''.join(chr(0xE0000 + ord(c)) for c in 'StarlitSaga')
        self.assertEqual(self.kinds('Look at the flag ' + chr(0x1F3F4) + tags + chr(0xE007F) + '.', self.NAMES), [feedback.HIDDEN], 'a name spelled in tag characters')
        self.assertEqual(self.kinds('It concerns Starlit' + chr(0x2062) + '.', self.NAMES), ['name of a comic or the person'], 'beside, not inside')

    def test_direction_marks_between_letters_of_the_other_direction_and_markup_do_not_hide_a_name(self):
        rlm, alm, lrm = chr(0x200F), chr(0x061C), chr(0x200E)
        for text in (rlm + 'lie' + rlm + 'Otti', alm + 'lie' + alm + 'Otti', 'שלום lie' + rlm + 'Otti', 'It is lie ' + rlm + ' Otti.',
                     'דן' + lrm + 'זבו'):  # shown as Ottilie; an LRM between two Hebrew runs shows them in the other order too
            with self.subTest(text=ascii(text)):
                got = self.kinds(text, ['Ottilie']); self.assertEqual(got, [feedback.REORDER], ascii(text))
                self.assertFalse(got[0].startswith(feedback.NAMES_ONLY), 'never allowable')
        for text in ('הדף ' + rlm + 'לא נטען (Windows 11).', 'גרסה 0.5.0' + rlm + ' של Sandwich Studio', 'Windows 11' + rlm + ' ו-Codex',
                     'لا تظهر' + alm + ' الصفحة.', 'Version 2' + lrm + ' works.'):
            with self.subTest(text=ascii(text)): self.assertEqual(self.kinds(text, self.NAMES), [], 'a mark beside its own direction, digits or punctuation')
        for text in ('Star&shy;litSaga broke.', 'Star&#8203;litSaga broke.', 'Star&#x200B;litSaga broke.', 'Star<!-- -->litSaga broke.',
                     'Star<b></b>litSaga broke.', 'Sta<span>rlit</span>Saga broke.', 'Star&#108;itSaga broke.'):
            with self.subTest(text=text): self.assertIn(feedback.HIDDEN, self.kinds(text, self.NAMES), text)
        for text in ('<bdo dir="rtl">agaStilratS</bdo>', '<p dir="rtl">agaStilratS</p>'):
            with self.subTest(text=text): self.assertEqual(self.kinds(text, self.NAMES), [feedback.REORDER], text)
        for text in ('Paste it into <my comic> and press <kbd>Enter</kbd>; AT&T and &lt;b&gt; are text.', 'A <!-- note --> comment, &amp; more.'):
            with self.subTest(text=text): self.assertEqual(self.kinds(text, self.NAMES), [], 'markup without a name blocks nothing')
        self.assertEqual(self.kinds('It concerns <b>StarlitSaga</b>.', self.NAMES), ['name of a comic or the person'], 'a whole name in markup: as before')
        for text in (rlm + 'lie' + rlm + rlm + 'Otti', rlm + 'lie' + rlm + alm + 'Otti', alm + 'lie' + alm + alm + 'Otti', 'lie' + lrm + rlm + 'Otti',  # a run of marks
                     '&#x202E;agaStilratS&#x202C;', '&#8238;agaStilratS', '&rlm;lie&rlm;Otti', '&#x200F;lie&#x200F;Otti'):  # written as references
            with self.subTest(text=ascii(text)): self.assertIn(feedback.REORDER, self.kinds(text, ['Ottilie', 'StarlitSaga']), ascii(text))
        rlo = chr(0x202E)
        for text in ('x <a ' + rlo + 'agaStilratS>', '<b ' + rlo + '>agaStilratS', 'x <!-- ' + rlo + 'agaStilratS'):  # markup GitHub shows literally
            with self.subTest(text=ascii(text)): self.assertIn(feedback.REORDER, self.kinds(text, ['StarlitSaga']), ascii(text))
        for text in ('<div>Star&shylitSaga</div>', 'Otti**lie** broke', 'Otti*lie* broke', 'Otti`lie` broke', 'Otti~~lie~~ broke', 'Otti[lie](x) broke', 'Otti[lie]() broke',
                     'Otti![](x)lie broke', 'Otti![lie](x) broke', 'Otti[lie][1] broke', 'Otti[lie] broke', 'Otti[l[i]e](x) broke', 'Otti[lie](a(b)c) broke'):
            with self.subTest(text=text): self.assertIn(feedback.HIDDEN, self.kinds(text, ['Ottilie', 'StarlitSaga']), text)
        for text in ('Use **bold** and `code` in snake_case_names and 2*3*4, see [the guide](docs/x.md), ![img](x.png), [1] and a [b] (c) d.', 'The *Studio* page and the `feedback check` command.'):
            with self.subTest(text=text): self.assertEqual(self.kinds(text, self.NAMES), [], 'ordinary markdown blocks nothing')

    def test_paths(self):
        for s in (r'~\Desktop\Tax Return\x.txt', r'$env:USERPROFILE\Documents', '$HOME/Documents/Private', r'..\..\Jane Personal\notes.txt',
                  'C:' + r'\Users\<you> Jane Doe\Desktop', 'C:' + r'\Users\<you>\OneDrive - Contoso\Jane', 'C:/Users/<you>/../Jane Q/Desktop'):
            self.assertIn('path', self.kinds(s), s)
        for s in ('C:' + r'\Users\<you>\...', 'C:' + r'\Users\<you>\Sandwich Studio.', r'..\<my comic>', r'C:\Program Files\nodejs\node.exe', 'press Home/End', 'users/groups'):
            self.assertEqual(self.kinds(s), [], s)

    def test_name_parts_protect_the_private_words_and_not_the_generic_ones(self):
        P = feedback.name_parts
        self.assertEqual(P('StarlitSaga migration evidence'), ['Saga', 'Starlit', 'Starlit Saga'])
        self.assertEqual(P('StarlitSaga_2026-11-30T12.45 v2 (copy)'), ['Saga', 'Starlit', 'Starlit Saga'], 'dates, times and versions are no name')
        self.assertEqual(P('notes for Quillon Vex and Harbor'), ['Harbor', 'Quillon', 'Quillon Vex', 'Vex'], 'a generic word separates two names')
        self.assertEqual(P('Ottilié%20Brask'), ['Brask', 'Ottilié', 'Ottilié Brask'])
        self.assertEqual(P('Город notes'), ['Город'], 'letters of any script')
        self.assertEqual(P('QXVExport'), ['QXV']); self.assertEqual(P('HTMLExport'), [], 'html and export are generic')
        self.assertEqual(P('starlitsaga'), ['starlitsaga'], 'one word in a single case cannot be split: only all of it counts')
        self.assertEqual(P('STARLITSAGA'), ['STARLITSAGA'])
        for generic in ('Migration evidence 2026-11-30', 'Old backup notes v3', 'legacy comic export', 'Sandwich Studio', 'my notes', 'Xy 12 ab'):
            self.assertEqual(P(generic), [], generic)
        self.assertTrue(self.kinds('A report about Starlit.', P('StarlitSaga migration evidence')))
        import unicodedata
        for folder, line in (('Zone42 notes', 'It concerns Zone42.'), ('Mars2049 backup', 'Seen in mars2049.'), ('Starlit2 Saga', 'The Starlit2 pages.'),
                             ('R2D2 notes', 'R2D2 broke.'), ('x StarlitSaga2 notes', 'StarlitSaga2 and Saga2.'), ('April notes', 'Ask April.'),
                             ('星海 notes', 'The 星海 page.'), ('STARLIT notes', 'starlit'),
                             (unicodedata.normalize('NFD', 'Renée notes'), 'It was Renée.'), ('Renée notes', unicodedata.normalize('NFD', 'It was Renée.')),
                             (unicodedata.normalize('NFD', 'Éowyn'), 'Éowyn wrote.')):
            with self.subTest(folder=ascii(folder)):  # digits glued to a name, a decomposed name from a Mac, two Chinese characters
                self.assertTrue(self.kinds(line, [folder] + P(folder)), (folder, P(folder)))
        for generic in ('beta2 notes', 'v2 x64 build', 'StarlitSaga.docx'):
            self.assertNotIn('docx', P(generic)); self.assertFalse([x for x in P(generic) if x.casefold().startswith(('beta', 'v2', 'x64'))], generic)
        self.assertEqual(self.kinds('A bug in Windows 11: the update shows an error.', P('Sandwich Studio Windows') + P('Bug notes')), [], 'ordinary report words')
        self.assertEqual(self.kinds('The migration evidence and the backup notes are kept; real users see it.', P('StarlitSaga migration evidence') + P('Sandwich Studio ThE REAL')), [])

    def test_the_user_name_comes_only_from_the_root_users_folder(self):
        from pathlib import PureWindowsPath as W
        self.assertEqual(feedback.user_name(W('C:' + r'\Users\Jane\Documents\Home\Sandwich Studio\X')), 'Jane')
        self.assertEqual(feedback.user_name(W('c:' + r'\users\Jane\x')), 'Jane')
        self.assertIsNone(feedback.user_name(W(r'D:\Comics\Home\Sandwich Studio\X')))

if __name__ == '__main__':
    unittest.main()
