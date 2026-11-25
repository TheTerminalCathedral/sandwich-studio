"""Tests of the repository tools. They work on a copy of the STAGED files in the temp folder, with its own Git history.

    py -3.12 -B -m unittest discover -s tools/tests"""
import hashlib, json, os, shutil, stat, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FROZEN_IDENTITY = '6c5a3e3279c998cee1d0f921e6d71c1a4eb6a53cf327bc6e5b8c8a4c99989718'
ENV = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')} | {
    'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', 'PYTHONDONTWRITEBYTECODE': '1'}


def remove(folder):
    def writable(func, path, _): os.chmod(path, stat.S_IWRITE); func(path)
    shutil.rmtree(folder, onexc=writable)


class Tools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp(prefix='repo-tools-')); cls.addClassCleanup(remove, cls.base)
        first = cls.base / 'first'
        subprocess.run(['git', 'checkout-index', '-a', f'--prefix={first.as_posix()}/'], cwd=REPO, env=ENV, check=True, capture_output=True)
        for a in (['init', '-q', '-b', 'main'], ['config', 'user.name', 'Test'], ['config', 'user.email', 'test'], ['config', 'core.longpaths', 'true'],
                  ['add', '-A'], ['commit', '-q', '-m', 'synthetic']):
            subprocess.run(['git', *a], cwd=first, env=ENV, check=True, capture_output=True)

    def setUp(self):
        self.repo = self.base / self._testMethodName[-40:]; shutil.copytree(self.base / 'first', self.repo)
        self.builds = 0

    def git(self, *a): return subprocess.run(['git', *a], cwd=self.repo, env=ENV, check=True, capture_output=True, text=True).stdout

    def put(self, path, data=b'synthetic\n'):
        p = self.repo / path; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return p

    def change(self, path, old, new):
        p = self.repo / path; b = p.read_bytes(); self.assertEqual(b.count(old), 1, path); p.write_bytes(b.replace(old, new))

    def commit(self): self.git('add', '-A', '-f'); self.git('commit', '-q', '-m', 'synthetic')

    def run_tool(self, name, *a, env=ENV):
        return subprocess.run([sys.executable, '-B', f'tools/{name}.py', *a], cwd=self.repo, env=env, capture_output=True, text=True)

    def problems(self, *a):
        r = self.run_tool('verify_repository', *a); self.assertTrue(r.stdout, r.stderr)
        bad = json.loads(r.stdout)['problems']; self.assertEqual(r.returncode, 2 if bad else 0); return bad

    def build(self, env=ENV):
        self.builds += 1; out = self.base / f'{self.repo.name}-build{self.builds}'
        return self.run_tool('build_release', str(out), env=env), out

    def refused(self, why, env=ENV):
        r, out = self.build(env); self.assertNotEqual(r.returncode, 0, r.stdout); self.assertIn(why, r.stderr); self.assertIn('refusing', r.stderr)
        self.assertFalse(out.exists(), 'a refused build left files')

    def built(self, env=ENV):
        r, out = self.build(env); self.assertEqual(r.returncode, 0, r.stderr); return json.loads(r.stdout), out

    # The repository as it is
    def test_staged_content_and_commit_pass(self):
        self.assertEqual(self.problems(), []); self.assertEqual(self.problems('--commit', 'HEAD'), [])

    # R1: licence texts and nested paths
    def test_r1_unintended_nested_paths_are_rejected(self):
        for f in ('LICENSES/more/LICENSE', 'LICENSES/NEW.txt', 'LICENSES/mimalloc/notes.txt', 'third_party/more/x.json', 'third_party/x.json',
                  'docs/more/x.md', 'scripts/more/x.ps1', 'tools/more/x.py', 'tests/more/x.py', 'sandwich_lettering/more/x.py', 'sandwich_lettering/web/more/x.js',
                  'sandwich_lettering/inherited/more/x.py', 'sandwich_studio/more/x.py', 'sandwich_studio/web/more/x.js', 'unknown/mimalloc/LICENSE'):
            with self.subTest(f):
                self.put('studio/' + f); self.git('add', '-f', 'studio/' + f)
                self.assertIn(f'not on the positive list: studio/{f}', self.problems()); self.git('rm', '-q', '-f', '--', 'studio/' + f)

    def test_r1_a_missing_licence_text_is_found(self):
        self.git('rm', '-q', '--', 'studio/LICENSES/mimalloc/LICENSE')
        self.assertTrue(any('licence texts differ' in p for p in self.problems()))

    def test_r1_a_licence_path_that_became_a_folder_is_found(self):
        self.git('rm', '-q', '--', 'studio/LICENSES/mimalloc/LICENSE'); self.put('studio/LICENSES/mimalloc/LICENSE/x'); self.git('add', '-A', '-f')
        self.assertIn('not on the positive list: studio/LICENSES/mimalloc/LICENSE/x', self.problems())

    def test_r1_one_named_licence_text_can_be_added_on_purpose(self):
        f = 'LICENSES/new/LICENSE'; p = self.repo / 'tools/licence_texts.txt'
        p.write_bytes(p.read_bytes() + f.encode() + b'\n'); self.put('studio/' + f); self.git('add', '-A')
        self.assertFalse([x for x in self.problems() if 'positive list' in x or 'licence texts' in x])

    def test_r1_a_build_refuses_a_nested_path(self):
        self.put('studio/LICENSES/more/LICENSE'); self.commit(); self.refused('not on the positive list: studio/LICENSES/more/LICENSE')

    # R2: versions in provenance/
    def test_r2_an_unrecognized_version_is_rejected(self):
        raw = (self.repo / 'provenance/0.4.0-beta.1/DISTRIBUTION_MANIFEST.json').read_bytes()
        for f in ('provenance/9.9.9/DISTRIBUTION_MANIFEST.json', 'provenance/0.4.0/DISTRIBUTION_MANIFEST.json', 'provenance/0.4.0-beta.1/more/DISTRIBUTION_MANIFEST.json',
                  'provenance/DISTRIBUTION_MANIFEST.json', 'provenance/0.4.0-beta.1/notes.md'):
            with self.subTest(f):
                self.put(f, raw); self.git('add', '-f', f)
                self.assertIn(f'not the manifest of a version in FROZEN: {f}', self.problems()); self.git('rm', '-q', '-f', '--', f)

    def test_r2_a_build_refuses_an_unrecognized_version(self):
        self.put('provenance/9.9.9/DISTRIBUTION_MANIFEST.json', b'{}\n'); self.commit(); self.refused('not the manifest of a version in FROZEN')

    def test_r2_a_known_manifest_must_be_there_and_unchanged(self):
        f = 'provenance/0.4.0-beta.1/DISTRIBUTION_MANIFEST.json'
        self.change(f, b'"file_count": 295', b'"file_count": 296'); self.git('add', f); self.assertTrue(any('changed or is missing' in p for p in self.problems()))
        self.git('rm', '-q', '-f', '--', f); self.assertTrue(any('changed or is missing' in p for p in self.problems()))

    def pin(self, ver, manifest, ident):
        self.put(f'provenance/{ver}/DISTRIBUTION_MANIFEST.json', manifest)
        self.change('tools/release_files.py', b"FROZEN = {", f"FROZEN = {{{ver!r}: ({ident!r}, {hashlib.sha256(manifest).hexdigest()!r}), ".encode()); self.git('add', '-A', '-f')

    def test_r2_a_pinned_manifest_must_describe_its_own_build(self):
        good = json.loads((self.repo / 'provenance/0.4.0-beta.1/DISTRIBUTION_MANIFEST.json').read_bytes())
        for i, (edit, ident, why) in enumerate([(lambda m: None, 'f' * 64, 'describes another build'),
                                                (lambda m: m['files'].pop(), FROZEN_IDENTITY, 'describes another build'),
                                                (lambda m: m.update(schema='SOMETHING/v9'), FROZEN_IDENTITY, 'unrecognized schema'),
                                                (lambda m: m['lockfiles'].update({'package.json': 'f' * 64}), FROZEN_IDENTITY, 'contradicts itself'),
                                                (lambda m: m.pop('files'), FROZEN_IDENTITY, 'unreadable manifest')]):
            with self.subTest(why, n=i):
                m = json.loads(json.dumps(good)); edit(m); self.pin(f'9.9.{i}', json.dumps(m).encode(), ident)
                self.assertTrue(any(f'9.9.{i}' in p and why in p for p in self.problems()), self.problems())

    # R3: first tested and read, then frozen
    def test_r3_the_documented_order(self):
        t = (self.repo / 'docs/MAINTENANCE.md').read_text(encoding='utf-8')
        steps = ['Build that commit', 'Install that exact ZIP', 'read independently', 'decision to freeze', 'in `FROZEN`', 'Build the freezing commit', 'Publishing is another decision']
        at = [t.index(s) for s in steps]; self.assertEqual(at, sorted(at))

    def test_r3_the_documented_order_works(self):
        for f, old in (('package.json', b'"version": "0.4.0-beta.1"'), ('sandwich_studio/version.py', b"VERSION = '0.4.0-beta.1'")):
            self.change('studio/' + f, old, old.replace(b'0.4.0', b'0.4.1'))
        p = self.repo / 'studio/package-lock.json'; p.write_bytes(p.read_bytes().replace(b'0.4.0-beta.1', b'0.4.1-beta.1')); self.commit()
        one, out = self.built(); self.assertEqual(one['status'], 'CANDIDATE, not reviewed')
        raw = (out / 'sandwich-studio-0.4.1-beta.1/DISTRIBUTION_MANIFEST.json').read_bytes()
        self.put('provenance/0.4.1-beta.1/DISTRIBUTION_MANIFEST.json', raw)
        self.change('tools/release_files.py', b"7dda9d280c3ab0ebe1af')}", f"7dda9d280c3ab0ebe1af'),\n          '0.4.1-beta.1': ({one['identity']!r}, {hashlib.sha256(raw).hexdigest()!r})}}".encode())
        self.commit(); two, _ = self.built()
        self.assertEqual(two['status'], 'frozen build'); self.assertEqual(one['zip_sha256'], two['zip_sha256']); self.assertEqual(one['identity'], two['identity'])

    # R4: the commit is built, not the working files
    def test_r4_a_clean_commit_gives_the_committed_bytes(self):
        r, out = self.built()
        self.assertEqual(r['commit'], self.git('rev-parse', 'HEAD').strip()); self.assertEqual((r['identity'], r['files'], r['status']), (FROZEN_IDENTITY, 295, 'frozen build'))
        top = out / 'sandwich-studio-0.4.0-beta.1'
        with zipfile.ZipFile(out / 'sandwich-studio-0.4.0-beta.1.zip') as z:
            self.assertEqual(len(z.namelist()), 296)
            for n in z.namelist():
                f = n.split('/', 1)[1]; own = self.repo / ('provenance/0.4.0-beta.1/' + f if f == 'DISTRIBUTION_MANIFEST.json' else 'studio/' + f)
                self.assertEqual(z.read(n), own.read_bytes()); self.assertEqual((top / f).read_bytes(), z.read(n))

    def test_r4_working_changes_stop_the_build(self):
        for name, do in (('changed', lambda: self.put('studio/README.md')), ('staged', lambda: (self.put('studio/README.md'), self.git('add', '-A'))),
                         ('deleted', lambda: (self.repo / 'studio/README.md').unlink()), ('untracked in studio', lambda: self.put('studio/docs/NEW.md')),
                         ('untracked at the top of tools', lambda: self.put('tools/new.py')), ('a guide', lambda: self.put('README.md'))):
            with self.subTest(name):
                do(); self.refused('uncommitted or untracked'); self.git('reset', '-q', '--hard'); self.git('clean', '-q', '-f', '-d')

    def test_r4_hidden_and_ignored_working_changes_do_not_get_in(self):
        for a in ('--assume-unchanged', '--skip-worktree'):
            with self.subTest(a):
                self.git('update-index', a, 'studio/README.md'); self.put('studio/README.md', b'hidden change\n')
                r, out = self.built(); self.assertEqual(r['identity'], FROZEN_IDENTITY)
                self.assertNotIn(b'hidden change', (out / 'sandwich-studio-0.4.0-beta.1/README.md').read_bytes())
                self.git('update-index', '--no' + a[1:], 'studio/README.md'); self.git('checkout', '-q', '--', 'studio/README.md')
        self.put('.git/info/exclude', b'*.md\n'); self.put('studio/docs/IGNORED.md'); self.put('studio/.venv/x.py'); self.put('studio/sandwich_studio/__pycache__/x.pyc')
        r, out = self.built(); self.assertEqual((r['identity'], r['files']), (FROZEN_IDENTITY, 295))
        self.assertFalse((out / 'sandwich-studio-0.4.0-beta.1/docs/IGNORED.md').exists())

    def test_r4_tools_that_are_not_the_committed_ones_stop_the_build(self):
        for f in ('tools/release_files.py', 'tools/verify_repository.py', 'tools/build_release.py', 'tools/licence_texts.txt'):
            with self.subTest(f):
                self.git('update-index', '--assume-unchanged', f); p = self.repo / f; b = p.read_bytes(); p.write_bytes(b + b'\n')
                self.refused(f'{f} is not the committed file'); p.write_bytes(b); self.git('update-index', '--no-assume-unchanged', f)
        self.put('.git/info/exclude', b'extra.py\n'); self.put('tools/extra.py'); self.refused('tools/extra.py is not the committed file')

    def test_r4_a_commit_with_problems_is_not_built(self):
        self.put('studio/README.md'); self.commit(); self.refused('is not the frozen 0.4.0-beta.1')

    def test_r4_a_mode_change_is_not_built(self):
        self.git('update-index', '--chmod=+x', 'studio/README.md'); self.git('commit', '-q', '-m', 'synthetic'); self.refused('not an ordinary file: studio/README.md')

    def test_r4_replaced_objects_and_git_variables_do_not_get_in(self):
        first = self.git('rev-parse', 'HEAD:studio/README.md').strip(); p = self.put('.git/other', b'replaced\n')
        other = self.git('hash-object', '-w', str(p)).strip(); self.git('replace', first, other)
        self.assertEqual(self.problems(), [])
        r, _ = self.built(); self.assertEqual(r['identity'], FROZEN_IDENTITY)
        wrong = self.base / (self.repo.name + '-wrong'); subprocess.run(['git', 'init', '-q', str(wrong)], env=ENV, check=True)
        r, _ = self.built(ENV | {'GIT_DIR': str(wrong / '.git'), 'GIT_INDEX_FILE': str(wrong / 'index')}); self.assertEqual(r['identity'], FROZEN_IDENTITY)

    def test_r4_without_its_own_repository_nothing_is_built(self):
        remove(self.repo / '.git'); subprocess.run(['git', 'init', '-q', str(self.base)], env=ENV, check=True); self.addCleanup(remove, self.base / '.git')
        self.refused('not the top of a Git repository')

    def test_r4_an_existing_or_inner_folder_is_refused(self):
        for out in (self.base / 'first', self.repo / 'build'):
            r = self.run_tool('build_release', str(out)); self.assertNotEqual(r.returncode, 0); self.assertIn('name a new folder', r.stderr)


if __name__ == '__main__': unittest.main()
