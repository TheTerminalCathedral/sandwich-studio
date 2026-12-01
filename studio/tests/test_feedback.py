"""Product feedback: the read-only check Codex runs before it submits a public issue (feedback.py), and the bundled rules
that describe the standing permission (AGENTS.md rule 13). SIMULATED: no real person, no real Codex, no GitHub and no
network. The comic is the WO25 fixture in a temporary folder whose name carries spaces, quotes, $, &, % and Unicode."""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY
from sandwich_studio import feedback, handoff
from test_wo25_handoff import ODD, tree
from wo25_fixture import project_with_decisions

GHP = 'ghp_' + 'Z9y8X7w6V5u4T3s2R1q0P9o8N7m6L5k4J3i2'  # built here so that the repository's secret check does not see a literal
CODE = 'SC-' + '1A2B3C4D-' + '0123456789ABCDEF01234567'
USER_PATH = 'C:' + '\\Users' + '\\Someone Private\\Desktop\\x.txt'
CLEAN = ('Title\nBug: The welcome screen shows a raw value for an unknown folder\n\nSteps to reproduce\n'
         '1. Start the Studio from C:\\Users\\<you>\\Sandwich Studio.\n2. Paste the path of an empty synthetic folder.\n'
         '3. Press Check.\n\nWhat happened instead\nThe page shows a raw value instead of an explanation.\n')


def run(*args):
    r = subprocess.run([PY, '-B', '-m', 'sandwich_studio', 'feedback', 'check', *map(str, args)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=300)
    return r.returncode, (json.loads(r.stdout) if r.returncode == 0 else r.stderr)


class Feedback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = project_with_decisions()
        cls.tmp = Path(tempfile.mkdtemp(prefix='feedback ')); cls.home = cls.tmp / ('home' + ODD); cls.home.mkdir()
        cls.comic = cls.home / ('Comic' + ODD); shutil.copytree(src, cls.comic); shutil.rmtree(src.parent, ignore_errors=True)
        cls.box = cls.home / feedback.FOLDER; cls.box.mkdir()

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        for p in self.box.iterdir(): p.unlink()

    def draft(self, text, name='draft.md'):
        p = self.box / name; p.write_text(text, encoding='utf-8'); return p

    def allow(self, first=feedback.ON):
        (self.box / feedback.PERMISSION).write_text(first + '\nGiven in chat on 2026-12-01: bug reports and feature requests.\n', encoding='utf-8')

    def test_nothing_may_be_submitted_before_the_one_time_permission_is_on(self):
        d = self.draft(CLEAN)
        rc, out = run('--draft', d, '--project', self.comic); self.assertEqual(rc, 0, out)
        self.assertEqual((out['permission'], out['ready'], out['problems']), ('missing', False, [])); self.assertIn('Do not submit', out['note'])
        for first in ('Sandwich Studio feedback permission: OFF', 'permission: ON', '', 'Sandwich Studio feedback permission: on please'):
            with self.subTest(first=first):
                self.allow(first); rc, out = run('--draft', d, '--project', self.comic)
                self.assertEqual((out['permission'], out['ready']), ('off', False))

    def test_once_on_an_ordinary_clean_report_needs_no_further_confirmation(self):
        self.allow(); d = self.draft(CLEAN)
        for args in (('--project', self.comic), ('--home', self.home)):
            with self.subTest(args=args[0]):
                rc, out = run('--draft', d, *args); self.assertEqual(rc, 0, out)
                self.assertEqual((out['permission'], out['problems'], out['ready']), ('on', [], True)); self.assertIn('Read every line yourself', out['note'])
        self.assertEqual(feedback.permission(self.home), 'on')  # the same file serves every later report and conversation

    def test_private_material_stops_the_submission(self):
        self.allow()
        r = handoff.Reader(self.comic); c = r.comic(); cast = r.characters(False)['items']
        pages = [x['title'] for x in r.config['pages'].values() if x.get('title')]
        self.assertTrue(cast and pages, 'the fixture has characters and page titles')
        private = {'path': USER_PATH, 'user folder': 'see \\Users\\someone\\Documents', 'e-mail address': 'write to someone.private' + '@' + 'example.org',
                   'token': 'it printed ' + GHP, 'connection code': 'the code was ' + CODE, 'key': '-----BEGIN RSA ' + 'PRIVATE KEY-----',
                   'path ': '\\\\server\\share\\comics', 'path  ': '%USERPROFILE%\\Pictures'}
        for i, name in enumerate([c['name'], c['id'], self.comic.name, cast[0]['name'], cast[0]['id'], pages[0]]):
            private[f'name of the comic or the person{" " * i}'] = f'The page of {name} did not render.'
        for kind, line in private.items():
            with self.subTest(kind=kind.strip()):
                d = self.draft(CLEAN + '\n' + line + '\n')
                rc, out = run('--draft', d, '--project', self.comic); self.assertEqual(rc, 0, out)
                self.assertFalse(out['ready'], line); self.assertIn(kind.strip(), [p['kind'] for p in out['problems']], out)
                self.assertTrue(all(p['line'] == CLEAN.count('\n') + 2 for p in out['problems']), out)
                self.assertNotIn(line.split()[-1], json.dumps(out, ensure_ascii=False), 'the result never repeats the private text')

    def test_the_check_reads_only(self):
        self.allow(); d = self.draft(CLEAN + '\n' + USER_PATH + '\n')
        before, times = tree(self.comic); box = {p.name: p.read_bytes() for p in self.box.iterdir()}
        for _ in range(2): self.assertEqual(run('--draft', d, '--project', self.comic)[0], 0)
        self.assertEqual(tree(self.comic), (before, times)); self.assertEqual({p.name: p.read_bytes() for p in self.box.iterdir()}, box)
        src = (PRODUCT / 'sandwich_studio' / 'feedback.py').read_text(encoding='utf-8')
        for word in ('socket', 'urllib', 'http', 'subprocess', 'requests', 'open(', 'write_', 'unlink', 'mkdir', 'gh '):
            self.assertNotIn(word, src, 'the check never writes, sends or starts anything')

    def test_refusals_are_plain_and_change_nothing(self):
        big = self.draft('x' * (feedback.MAX_DRAFT + 1), 'big.md'); bad = self.box / 'bad.md'; bad.write_bytes(b'\xff\xfe\x00bad')
        for args, code in ((('--draft', self.box / 'none.md', '--home', self.home), 'FEEDBACK_DRAFT_MISSING'), (('--draft', big, '--home', self.home), 'FEEDBACK_DRAFT_TOO_LARGE'),
                           (('--draft', bad, '--home', self.home), 'FEEDBACK_DRAFT_NOT_TEXT'), (('--draft', self.draft(CLEAN)), 'USAGE'),
                           (('--draft', self.draft(CLEAN), '--project', self.tmp / 'no comic'), 'PROJECT_NOT_READABLE')):
            with self.subTest(code=code):
                rc, err = run(*args); self.assertEqual(rc, 2); self.assertIn(code, err); self.assertIn('Nothing was changed.', err); self.assertNotIn('Traceback', err)

    def test_the_bundled_rules_describe_the_standing_permission_this_check_enforces(self):
        rules = (PRODUCT / 'AGENTS.md').read_text(encoding='utf-8'); install = (PRODUCT / 'INSTALL-CODEX.md').read_text(encoding='utf-8')
        human = (PRODUCT / 'INSTALL-HUMAN.md').read_text(encoding='utf-8'); ops = (PRODUCT / 'OPERATIONS.md').read_text(encoding='utf-8')
        for s in (feedback.ON, feedback.PERMISSION, 'feedback check', 'once', 'without asking again', 'TheTerminalCathedral/sandwich-studio',
                  'never a reason to submit', 'security', 'UNVERIFIED', 'duplicate', 'Never** appoint a story source', 'no publishing comic material'):
            self.assertIn(s, rules, s)
        self.assertIn('feedback check --draft', ops); self.assertIn('feedback check', install); self.assertIn(feedback.PERMISSION, human)
        for s in ('A public issue tracker is not set up yet', 'explicitly asks you to submit a specific', 'A diagnosed problem alone never authorizes submission'):
            self.assertNotIn(s, rules + install + human, s)


if __name__ == '__main__':
    unittest.main()
