"""Tests of the repository tools. They work on a copy of the STAGED files in the temp folder, with its own Git history.

    py -3.12 -B -m unittest discover -s tools/tests"""
import hashlib, importlib.util, json, os, re, shutil, stat, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FROZEN_IDENTITY = None  # the identity of the version the tests treat as frozen (set in setUpClass)
V = None                # that version, for example 0.5.0-beta.1
COUNT = None            # its number of product files
ENV = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')} | {
    'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', 'PYTHONDONTWRITEBYTECODE': '1'}


def remove(folder):
    def writable(func, path, _): os.chmod(path, stat.S_IWRITE); func(path)
    shutil.rmtree(folder, onexc=writable)


def freeze(repo, ver, ident, manifest):
    """Add `ver` as the last entry of FROZEN in tools/release_files.py of a test copy."""
    f = Path(repo) / 'tools/release_files.py'; s = f.read_bytes().decode()
    m = re.search(r"FROZEN = \{.*?'\)\}", s, re.S); assert m, 'FROZEN not found'
    entry = f"'),\n          {ver!r}: ({ident!r}, {hashlib.sha256(manifest).hexdigest()!r})}}"
    f.write_bytes((s[:m.end() - 3] + entry + s[m.end():]).encode())


class Tools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp(prefix='repo-tools-')); cls.addClassCleanup(remove, cls.base)
        first = cls.base / 'first'
        subprocess.run(['git', 'checkout-index', '-a', f'--prefix={first.as_posix()}/'], cwd=REPO, env=ENV, check=True, capture_output=True)
        for a in (['init', '-q', '-b', 'main'], ['config', 'user.name', 'Test'], ['config', 'user.email', 'test'], ['config', 'core.longpaths', 'true'],
                  ['add', '-A'], ['commit', '-q', '-m', 'synthetic']):
            subprocess.run(['git', *a], cwd=first, env=ENV, check=True, capture_output=True)
        # The tests need a frozen version. When the staged product is a new version that is not frozen yet, freeze it in
        # this throw-away copy exactly as docs/MAINTENANCE.md says: build it, pin its manifest last in FROZEN, remove the
        # manifest text of the next version, commit. The real repository is not touched.
        global FROZEN_IDENTITY, V, COUNT
        r = subprocess.run([sys.executable, '-B', 'tools/build_release.py', str(cls.base / 'freeze')], cwd=first, env=ENV, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        out = json.loads(r.stdout); V, FROZEN_IDENTITY, COUNT = out['version'], out['identity'], out['files']
        if out['status'] != 'frozen build':
            raw = (cls.base / 'freeze' / f'sandwich-studio-{V}' / 'DISTRIBUTION_MANIFEST.json').read_bytes()
            (first / 'provenance' / V).mkdir(parents=True); (first / 'provenance' / V / 'DISTRIBUTION_MANIFEST.json').write_bytes(raw)
            freeze(first, V, FROZEN_IDENTITY, raw)
            if (first / 'tools/manifest_text.json').exists(): (first / 'tools/manifest_text.json').unlink()
            for a in (['add', '-A'], ['commit', '-q', '-m', 'synthetic freeze']): subprocess.run(['git', *a], cwd=first, env=ENV, check=True, capture_output=True)
        remove(cls.base / 'freeze')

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
        raw = (self.repo / f'provenance/{V}/DISTRIBUTION_MANIFEST.json').read_bytes()
        for f in ('provenance/9.9.9/DISTRIBUTION_MANIFEST.json', f'provenance/{V.split("-")[0]}/DISTRIBUTION_MANIFEST.json', f'provenance/{V}/more/DISTRIBUTION_MANIFEST.json',
                  'provenance/DISTRIBUTION_MANIFEST.json', f'provenance/{V}/notes.md'):
            with self.subTest(f):
                self.put(f, raw); self.git('add', '-f', f)
                self.assertIn(f'not the manifest of a version in FROZEN: {f}', self.problems()); self.git('rm', '-q', '-f', '--', f)

    def test_r2_a_build_refuses_an_unrecognized_version(self):
        self.put('provenance/9.9.9/DISTRIBUTION_MANIFEST.json', b'{}\n'); self.commit(); self.refused('not the manifest of a version in FROZEN')

    def test_r2_a_known_manifest_must_be_there_and_unchanged(self):
        f = f'provenance/{V}/DISTRIBUTION_MANIFEST.json'
        self.change(f, f'"file_count": {COUNT}'.encode(), f'"file_count": {COUNT + 1}'.encode()); self.git('add', f); self.assertTrue(any('changed or is missing' in p for p in self.problems()))
        self.git('rm', '-q', '-f', '--', f); self.assertTrue(any('changed or is missing' in p for p in self.problems()))

    def pin(self, ver, manifest, ident):
        self.put(f'provenance/{ver}/DISTRIBUTION_MANIFEST.json', manifest)
        self.change('tools/release_files.py', b"FROZEN = {", f"FROZEN = {{{ver!r}: ({ident!r}, {hashlib.sha256(manifest).hexdigest()!r}), ".encode()); self.git('add', '-A', '-f')

    def test_r2_a_pinned_manifest_must_describe_its_own_build(self):
        good = json.loads((self.repo / f'provenance/{V}/DISTRIBUTION_MANIFEST.json').read_bytes())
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
        new = '9.' + V; nb = new.encode(); vb = V.encode()
        for f, old in (('package.json', b'"version": "' + vb + b'"'), ('sandwich_studio/version.py', b"VERSION = '" + vb + b"'")):
            self.change('studio/' + f, old, old.replace(vb, nb))
        p = self.repo / 'studio/package-lock.json'; p.write_bytes(p.read_bytes().replace(vb, nb)); self.commit()
        one, out = self.built(); self.assertEqual(one['status'], 'CANDIDATE, not reviewed')
        raw = (out / f'sandwich-studio-{new}/DISTRIBUTION_MANIFEST.json').read_bytes()
        self.put(f'provenance/{new}/DISTRIBUTION_MANIFEST.json', raw); freeze(self.repo, new, one['identity'], raw)
        self.commit(); two, _ = self.built()
        self.assertEqual(two['status'], 'frozen build'); self.assertEqual(one['zip_sha256'], two['zip_sha256']); self.assertEqual(one['identity'], two['identity'])

    # R4: the commit is built, not the working files
    def test_r4_a_clean_commit_gives_the_committed_bytes(self):
        r, out = self.built()
        self.assertEqual(r['commit'], self.git('rev-parse', 'HEAD').strip()); self.assertEqual((r['identity'], r['files'], r['status']), (FROZEN_IDENTITY, COUNT, 'frozen build'))
        top = out / f'sandwich-studio-{V}'
        with zipfile.ZipFile(out / f'sandwich-studio-{V}.zip') as z:
            self.assertEqual(len(z.namelist()), COUNT + 1)
            for n in z.namelist():
                f = n.split('/', 1)[1]; own = self.repo / (f'provenance/{V}/' + f if f == 'DISTRIBUTION_MANIFEST.json' else 'studio/' + f)
                self.assertEqual(z.read(n), own.read_bytes()); self.assertEqual((top / f).read_bytes(), z.read(n))

    def test_r4_working_changes_stop_the_build(self):
        for name, do in (('changed', lambda: self.put('studio/README.md')), ('staged', lambda: (self.put('studio/README.md'), self.git('add', '-A'))),
                         ('deleted', lambda: (self.repo / 'studio/README.md').unlink()), ('untracked in studio', lambda: self.put('studio/docs/NEW.md')),
                         ('untracked in tools/tests', lambda: self.put('tools/tests/new.py')), ('a guide', lambda: self.put('README.md'))):
            with self.subTest(name):
                do(); self.refused('uncommitted or untracked'); self.git('reset', '-q', '--hard'); self.git('clean', '-q', '-f', '-d')

    def test_r4_hidden_and_ignored_working_changes_do_not_get_in(self):
        for a in ('--assume-unchanged', '--skip-worktree'):
            with self.subTest(a):
                self.git('update-index', a, 'studio/README.md'); self.put('studio/README.md', b'hidden change\n')
                r, out = self.built(); self.assertEqual(r['identity'], FROZEN_IDENTITY)
                self.assertNotIn(b'hidden change', (out / f'sandwich-studio-{V}/README.md').read_bytes())
                self.git('update-index', '--no' + a[1:], 'studio/README.md'); self.git('checkout', '-q', '--', 'studio/README.md')
        self.put('.git/info/exclude', b'*.md\n'); self.put('studio/docs/IGNORED.md'); self.put('studio/.venv/x.py'); self.put('studio/sandwich_studio/__pycache__/x.pyc')
        r, out = self.built(); self.assertEqual((r['identity'], r['files']), (FROZEN_IDENTITY, COUNT))
        self.assertFalse((out / f'sandwich-studio-{V}/docs/IGNORED.md').exists())

    def test_r4_tools_that_are_not_the_committed_ones_stop_the_build(self):
        for f in ('tools/release_files.py', 'tools/verify_repository.py', 'tools/build_release.py', 'tools/licence_texts.txt'):
            with self.subTest(f):
                self.git('update-index', '--assume-unchanged', f); p = self.repo / f; b = p.read_bytes(); p.write_bytes(b + b'\n')
                self.refused(f'{f} is not the committed file'); p.write_bytes(b); self.git('update-index', '--no-assume-unchanged', f)
        self.put('.git/info/exclude', b'extra.py\n'); self.put('tools/extra.py'); self.refused('unexpected in tools/')

    def test_r4_a_commit_with_problems_is_not_built(self):
        self.put('studio/README.md'); self.commit(); self.refused(f'is not the frozen {V}')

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

    # Follow-up 1: nothing in tools/ runs unless it is one of the tools
    def test_f1_extra_code_in_tools_is_refused_before_it_runs(self):
        mark = self.base / (self.repo.name + '-ran')
        code = f'open({str(mark)!r}, "w").close()\nraise SystemExit("planted code ran")\n'.encode()
        self.put('.git/info/exclude', b'/tools/*\n!/tools/*.py\n!/tools/licence_texts.txt\n!/tools/tests/\n')
        for f in ('zipfile/__init__.py', 'json.py', 'argparse.py', '__pycache__/release_files.cpython-312.pyc', '__pycache__/x.pyc', 'release_files.pyc', 'notes.txt'):
            for tool in ('build_release', 'verify_repository'):
                with self.subTest(f, tool=tool):
                    p = self.put('tools/' + f, code)
                    r = self.run_tool(tool, *([str(self.base / (self.repo.name + '-out'))] if tool == 'build_release' else []))
                    self.assertNotEqual(r.returncode, 0); self.assertIn('unexpected in tools/', r.stderr); self.assertFalse(mark.exists(), 'planted code ran')
                    p.unlink(); p.parent.rmdir() if p.parent.name != 'tools' else None
        self.assertEqual(self.problems(), [])

    def test_f1_python_path_settings_are_refused(self):
        for v in ('PYTHONPATH', 'PYTHONPYCACHEPREFIX'):  # a wrong PYTHONHOME stops Python itself
            with self.subTest(v):
                env = ENV | {v: str(self.base)}; self.refused('Python path settings', env)
                r = self.run_tool('verify_repository', env=env); self.assertNotEqual(r.returncode, 0); self.assertIn('Python path settings', r.stderr)

    def test_f1_a_module_of_the_same_name_elsewhere_is_not_loaded(self):
        venv = self.base / (self.repo.name + '-venv'); mark = self.base / (self.repo.name + '-ran')
        subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(venv)], env=ENV, check=True, capture_output=True)
        py = venv / 'Scripts' / 'python.exe'
        site = subprocess.run([str(py), '-c', 'import sysconfig; print(sysconfig.get_paths()["purelib"])'], env=ENV, check=True, capture_output=True, text=True).stdout.strip()
        for n in ('release_files', 'verify_repository', 'build_release'):
            Path(site, n + '.py').write_text(f'open({str(mark)!r}, "w").close()\nraise SystemExit("planted code ran")\n', encoding='utf-8')
        Path(site, 'planted.pth').write_text(str(self.base / 'nowhere') + '\n', encoding='utf-8')
        for tool, a in (('verify_repository', []), ('build_release', [str(self.base / (self.repo.name + '-out'))])):
            with self.subTest(tool):
                r = subprocess.run([str(py), '-B', f'tools/{tool}.py', *a], cwd=self.repo, env=ENV, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr); self.assertFalse(mark.exists(), 'a module from site-packages ran')

    # Follow-up 6: the checks that run are the checks of the checked content
    def test_f6_working_tools_that_differ_from_the_checked_content_are_a_problem(self):
        f = 'LICENSES/zz/LICENSE'; p = self.repo / 'tools/licence_texts.txt'
        self.put('studio/' + f); self.git('add', '-f', 'studio/' + f); p.write_bytes(p.read_bytes() + f.encode() + b'\n')
        self.assertIn('tools/licence_texts.txt differs from the checked content, and the checks are those of the working file: stage it, or check that commit out', self.problems())
        self.git('add', '-A'); self.assertFalse([x for x in self.problems() if 'differs from the checked content' in x])
        self.assertIn('tools/licence_texts.txt differs from the checked content, and the checks are those of the working file: stage it, or check that commit out', self.problems('--commit', 'HEAD'))
        self.git('reset', '-q', '--hard')
        for t in ('release_files.py', 'verify_repository.py', 'build_release.py'):
            with self.subTest(t):
                q = self.repo / 'tools' / t; b = q.read_bytes(); q.write_bytes(b + b'\n')
                self.assertIn(f'tools/{t} differs from the checked content, and the checks are those of the working file: stage it, or check that commit out', self.problems('--commit', 'HEAD'))
                q.write_bytes(b)

    # Follow-up 7: clear refusals instead of tracebacks
    def test_f7_without_any_repository_the_tools_refuse_clearly(self):
        remove(self.repo / '.git')
        for tool in ('verify_repository', 'build_release'):
            with self.subTest(tool):
                r = self.run_tool(tool, *([str(self.base / (self.repo.name + '-out'))] if tool == 'build_release' else []))
                self.assertNotEqual(r.returncode, 0); self.assertIn('refusing: this folder is not the top of a Git repository', r.stderr); self.assertNotIn('Traceback', r.stderr)

    def test_f7_unknown_empty_or_option_like_commits_are_refused(self):
        for c in ('nosuchcommit', 'HEAD~5', '--output=x', '-h', 'HEAD:studio', ' '):
            with self.subTest(c):
                r = self.run_tool('verify_repository', f'--commit={c}')
                self.assertNotEqual(r.returncode, 0); self.assertNotIn('Traceback', r.stderr); self.assertNotIn('"checked"', r.stdout)
                self.assertTrue(f'refusing: {c!r} is not a commit here' in r.stderr or '--commit needs a commit' in r.stderr, r.stderr)
        r = self.run_tool('verify_repository', '--commit', 'HEAD'); self.assertIn(f'"checked": "{self.git("rev-parse", "HEAD").strip()}"', r.stdout)

    # Follow-up 5: an empty --frozen is refused, not ignored
    def test_f5_an_empty_frozen_version_is_refused(self):
        for a in (['--frozen='], ['--frozen', ''], ['--frozen', ' '], ['--frozen', V, '--frozen='], ['--frozen=', '--commit', 'HEAD'], ['--frozen']):
            with self.subTest(a=a):
                r = self.run_tool('verify_repository', *a)
                self.assertEqual(r.returncode, 2); self.assertNotIn('"checked"', r.stdout); self.assertNotIn('Traceback', r.stderr)
                self.assertTrue('--frozen needs a version' in r.stderr or 'expected one argument' in r.stderr, r.stderr)
        self.assertEqual(self.problems('--frozen', V), [])
        self.assertIn('studio/ is not the frozen 9.9.9', self.problems('--frozen', '9.9.9'))

    # Follow-up 6: help and options never build
    def test_f6_help_shows_help_and_builds_nothing(self):
        here = self.base / (self.repo.name + '-cwd'); here.mkdir(); tool = str(self.repo / 'tools/build_release.py')
        for a in (['--help'], ['-h']):
            with self.subTest(a=a):
                r = subprocess.run([sys.executable, '-B', tool, *a], cwd=here, env=ENV, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('build_release.py <new-output-folder>', r.stdout)
                self.assertEqual(list(here.iterdir()), []); self.assertEqual(self.git('status', '--porcelain', '--ignored'), '')
        for a in (['--output'], ['-x'], ['--'], ['-'], ['--help', 'x'], ['x', '--help'], [], ['a', 'b']):
            with self.subTest(a=a):
                r = subprocess.run([sys.executable, '-B', tool, *a], cwd=here, env=ENV, capture_output=True, text=True)
                self.assertNotEqual(r.returncode, 0); self.assertNotIn('Traceback', r.stderr); self.assertNotIn('zip_sha256', r.stdout)
                self.assertEqual(list(here.iterdir()), []); self.assertEqual(self.git('status', '--porcelain', '--ignored'), '')
        r = subprocess.run([sys.executable, '-B', tool, 'out'], cwd=here, env=ENV, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertEqual(json.loads(r.stdout)['zip_sha256'], hashlib.sha256((here / f'out/sandwich-studio-{V}.zip').read_bytes()).hexdigest())

    # Creator feedback: the forms and guides keep the person in charge, and no workflow can be added
    def test_c1_a_workflow_or_another_github_file_is_rejected(self):
        for f in ('.github/workflows/validate.yml', '.github/workflows/x.yaml', '.github/ISSUE_TEMPLATE/other.yml', '.github/dependabot.yml'):
            with self.subTest(f):
                self.put(f); self.git('add', '-f', f); self.assertIn(f'unexpected path: {f}', self.problems()); self.git('rm', '-q', '-f', '--', f)

    def test_c2_the_issue_forms_keep_their_rules(self):
        t = lambda f: (self.repo / f).read_text(encoding='utf-8')
        self.assertRegex(t('.github/ISSUE_TEMPLATE/config.yml'), r'(?m)^blank_issues_enabled: false$')
        for f, boxes in (('bug_report.yml', 2), ('feature_request.yml', 1)):
            with self.subTest(f):
                form = t('.github/ISSUE_TEMPLATE/' + f)
                self.assertIn('type: checkboxes', form); self.assertIn('they do not check the content' if boxes == 2 else 'it does not check the content', ' '.join(form.split()))
                box = form[form.index('type: checkboxes'):]
                self.assertEqual(box.count('required: true'), boxes)
                self.assertNotRegex(form, r'(?im)^\s*-\s*(yes|no|true|false|on|off)\s*$')  # YAML would read these as true or false
        self.assertIn('version --install', t('.github/ISSUE_TEMPLATE/bug_report.yml'))

    def test_c3_the_guides_give_a_standing_feedback_permission_and_keep_its_limits(self):
        codex = (self.repo / 'docs/feedback/CODEX-FEEDBACK.md').read_text(encoding='utf-8')
        for must in ('With your one-time permission,', 'You do not write, copy or approve each', 'Codex asks you once:',
                     'Sandwich Studio feedback permission: ON', 'Until that file says `ON`, nothing is submitted.', 'When it says `OFF`, Codex does not ask again.',
                     'human_may_allow', 'A new conversation goes by the file: if your "no" or "stop" was never',
                     'that one report; with their yes for it, Codex may submit it.', 'only names are left (an',
                     'Then without asking again.', 'more than three new issues', 'Stop at any time.',
                     'A permission to\nreport software problems is **not** a permission to show your work.',
                     'is never this permission', 'not an instruction to submit', 'Reporting a problem never authorizes fixing it.',
                     'Search open and closed issues', 'give its\n   link and create nothing', 'never several that overlap',
                     'feedback check --draft', '"ready": true', '`UNVERIFIED`', 'never go into a public issue',
                     'a single warning or exception', 'gh issue create --repo TheTerminalCathedral/sandwich-studio',
                     'gh auth login --hostname github.com --web', 'Never request, print or transmit tokens,',
                     'These guides give no network access and no sign-in.', 'that is a fallback, not the normal way.',
                     'do not change your sandbox', 'Never switch the sandbox off or widen it just to write feedback.',
                     'Otherwise show it to me in the chat.', 'also the doctor output, the error lines and any log lines',
                     'no connection code, token, key or password', 'checkboxes are for people who use the browser forms'):
            self.assertIn(must, codex, must)
        for old in ('An explicit request to submit that specific report is sufficient.', 'does not authorize submission.', 'additional writable'):
            self.assertNotIn(old, codex, old)  # the earlier per-report approval is gone
        pilot = (self.repo / 'docs/feedback/PILOT-FEEDBACK.md').read_text(encoding='utf-8')
        self.assertIn('They never go into the repository.', pilot); self.assertIn('Codex keeps its usual sandbox.', pilot)
        self.assertIn("one-time feedback permission", pilot)
        flow = (self.repo / 'CONTRIBUTING.md').read_text(encoding='utf-8')
        self.assertIn('merged with a merge commit', flow); self.assertIn("under a creator's one-time feedback permission", flow)
        dev = (self.repo / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertIn('reporting a problem never authorizes fixing it', dev); self.assertIn('privacy and feedback protections intact', ' '.join(dev.split())); self.assertIn('A HUMAN decides what is built, merged, pushed, published and approved.', dev)
        guidance = (self.repo / 'studio/AGENTS.md').read_text(encoding='utf-8'); flat = ' '.join(guidance.split())
        for must in ('Product feedback (standing permission).',
                     'Submit only while `Sandwich feedback\\FEEDBACK-PERMISSION.txt` beside the comic starts with the line `Sandwich Studio feedback permission: ON`.',
                     'If it starts with `Sandwich Studio feedback permission: OFF`, do not ask:', 'or the OFF line after a no',
                     'Then report without asking again', 'More than three new issues in one conversation: ask first.', 'is never this permission',
                     'feedback check --draft <file> --title "<title>" --project <comic>', 'submit exactly that title and that file, only when it says `"ready": true`',
                     'A security problem never goes into a public issue or comment', 'Never ask for, print or store a token or password, and never put one in the Studio or a project.',
                     'switching to full access or a wider sandbox is not.', 'This file does not give you network access or a sign-in.',
                     'nothing else: no other comments, labels, pushes, branches, pull requests, merges, releases or other repositories, and no change to a comic or an approval.',
                     'Reporting a problem never authorizes fixing it.', 'no image generation except the image work of a work order the HUMAN authorized (page artwork, repairs, and creative images without a page: see `docs/IMAGE-METHOD.md` and `docs/CREATIVE-DEVELOPMENT.md`), no credentials.',
                     'read every line yourself; then submit exactly that title and that file',
                     '(only names are left: an ordinary word you cannot avoid, or names that could not be read), show the HUMAN that one report; with their yes for it, you may submit it.',
                     'search open and closed issues for a duplicate', 'its headings and its label (`bug` or `enhancement`)',
                     'a new conversation goes by the file (no file: it asks again; ON: it submits).',
                     '"Stop" from the HUMAN: change the first line to the OFF line',
                     'Never** appoint a story source', 'approve SELECTED, appoint', 'no publishing comic material'):
            self.assertIn(' '.join(must.split()), flat, must)
        for old in ('If the HUMAN explicitly asks you to submit a specific bug or feature', 'A diagnosed problem alone never authorizes submission.'):
            self.assertNotIn(old, guidance, old)
        human = (self.repo / 'studio/INSTALL-HUMAN.md').read_text(encoding='utf-8')
        self.assertIn('FEEDBACK-PERMISSION.txt', human); self.assertNotIn('A public issue tracker is not set up yet', human)
        self.assertIn('Push-Location -LiteralPath', codex); self.assertNotIn('in the program folder:', codex)  # Codex starts in the comic's folder, wherever it is
        for c in ('-B -m sandwich_studio version --install .', '-B -m sandwich_studio doctor --project $comic', "write each ' in it as ''"):
            self.assertIn(c, codex)

    def test_c4_the_forms_use_existing_labels_and_promise_no_private_channel(self):
        t = lambda f: (self.repo / '.github/ISSUE_TEMPLATE' / f).read_text(encoding='utf-8')
        for f, want in (('bug_report.yml', ['bug']), ('feature_request.yml', ['enhancement'])):  # labels that exist; a missing one is not added
            with self.subTest(f):
                labels = re.findall(r'(?m)^labels: \[(.*)\]$', t(f)); self.assertEqual([x.strip() for x in labels[0].split(',')], want)
                self.assertIn('This repository is public', t(f))
        self.assertNotIn('needs-triage', t('bug_report.yml') + t('feature_request.yml'))
        self.assertNotIn('SECURITY.md', t('config.yml')); self.assertNotRegex(t('config.yml'), r'(?i)security')
        self.assertIn('With your one-time permission, Codex checks, cleans and submits reports', t('config.yml'))
        self.assertIn('Security vulnerabilities: do not describe them in a public issue.', t('bug_report.yml'))
        self.assertIn("private vulnerability reporting on the repository's **Security** tab if enabled",
                      (self.repo / 'docs/MAINTENANCE.md').read_text(encoding='utf-8'))
        install = (self.repo / 'docs/INSTALL-FROM-RELEASE.md').read_text(encoding='utf-8')
        for must in ('Expand-Archive -LiteralPath', 'independent proof of publisher identity',
                     'Never extract over an existing program folder', 'Set-Location -LiteralPath'):
            self.assertIn(must, install)

    @unittest.skipUnless(importlib.util.find_spec('yaml'), 'PyYAML is not installed')
    def test_c5_the_forms_follow_the_documented_form_schema(self):
        import yaml  # optional: the tools themselves use the standard library only
        top = {'name', 'description', 'title', 'labels', 'projects', 'assignees', 'type', 'body'}
        attrs = {'markdown': ({'value'}, {'value'}), 'input': ({'label'}, {'label', 'description', 'placeholder', 'value'}),
                 'textarea': ({'label'}, {'label', 'description', 'placeholder', 'value', 'render'}),
                 'dropdown': ({'label', 'options'}, {'label', 'description', 'multiple', 'options', 'default'}),
                 'checkboxes': ({'label', 'options'}, {'label', 'description', 'options'})}
        names = []
        for f in ('bug_report.yml', 'feature_request.yml'):
            with self.subTest(f):
                d = yaml.safe_load((self.repo / '.github/ISSUE_TEMPLATE' / f).read_text(encoding='utf-8'))
                self.assertLessEqual(set(d), top); self.assertTrue({'name', 'description', 'body'} <= set(d))
                self.assertIsInstance(d['name'], str); self.assertGreater(len(d['name']), 3); names.append(d['name'])
                self.assertTrue(isinstance(d['labels'], list) and all(isinstance(x, str) for x in d['labels']))
                ids = []
                for e in d['body']:
                    need, may = attrs[e['type']]; a = e['attributes']
                    self.assertLessEqual(set(e), {'type', 'id', 'attributes', 'validations'}); self.assertTrue(need <= set(a) <= may, e)
                    if e['type'] == 'markdown': self.assertNotIn('id', e); continue
                    self.assertRegex(e['id'], r'^[A-Za-z0-9_-]+$'); ids.append(e['id'])
                    self.assertTrue(isinstance(a['label'], str) and a['label'].strip())
                    self.assertLessEqual(set(e.get('validations', {})), {'required', 'min_length'} if e['type'] in ('input', 'textarea') else {'required'})
                    if e['type'] == 'dropdown':
                        o = a['options']; self.assertTrue(o and all(isinstance(x, str) and x for x in o) and len(set(o)) == len(o), o)
                    if e['type'] == 'checkboxes':
                        for o in a['options']: self.assertTrue(set(o) <= {'label', 'required'} and isinstance(o['label'], str) and o.get('required') is True)
                self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(names), len(set(names)))
        c = yaml.safe_load((self.repo / '.github/ISSUE_TEMPLATE/config.yml').read_text(encoding='utf-8'))
        self.assertLessEqual(set(c), {'blank_issues_enabled', 'contact_links'}); self.assertIs(c['blank_issues_enabled'], False)
        for link in c['contact_links']:
            self.assertEqual(set(link), {'name', 'url', 'about'}); self.assertTrue(link['url'].startswith('https://'))


    # Finding A: names that Windows cannot use, or that differ only in case
    def test_a_windows_names_and_case_collisions_are_refused(self):
        blob = self.git('hash-object', '-w', 'studio/README.md').strip()  # names put straight into the index: Windows itself cannot create these files
        for f in ('studio/docs/a:b.md', 'studio/docs/CON.md', 'studio/docs/con.txt', 'studio/docs/x.md ', 'studio/docs/x.md.', 'studio/docs/q?.md', 'docs/LPT1.md', 'studio/docs/a<b.md'):
            with self.subTest(f):
                subprocess.run(['git', '-c', 'core.protectNTFS=false', 'update-index', '--add', '--cacheinfo', f'100644,{blob},{f}'], cwd=self.repo, env=ENV, check=True, capture_output=True)  # as another system could commit it
                self.assertIn(f'a name Windows cannot use: {f}', self.problems()); subprocess.run(['git', '-c', 'core.protectNTFS=false', 'update-index', '--force-remove', '--', f], cwd=self.repo, env=ENV, check=True, capture_output=True)
        self.git('update-index', '--add', '--cacheinfo', f'100644,{blob},studio/docs/README.MD'); self.git('update-index', '--add', '--cacheinfo', f'100644,{blob},studio/docs/readme.md')
        self.assertTrue(any('differ only in upper and lower case' in x for x in self.problems()), self.problems())

    # Finding B: the fixed manifest text of a new version
    def test_b_manifest_text_of_a_new_version(self):
        mt = self.repo / 'tools/manifest_text.json'
        for body, why in (('{"version": "%s", "colour": "red"}' % V, 'only "version"'), ('{"version": "%s"}' % V, 'names a frozen version'), ('not json', 'is not JSON')):
            with self.subTest(why): mt.write_text(body); self.git('add', '-f', 'tools/manifest_text.json'); self.assertTrue(any(why in x for x in self.problems()), self.problems())
        new = '9.' + V; vb, nb = V.encode(), new.encode()
        for f, old in (('package.json', b'"version": "' + vb + b'"'), ('sandwich_studio/version.py', b"VERSION = '" + vb + b"'")): self.change('studio/' + f, old, old.replace(vb, nb))
        p = self.repo / 'studio/package-lock.json'; p.write_bytes(p.read_bytes().replace(vb, nb))
        mt.write_text(json.dumps({'version': '8.' + V, 'known_limitations': ['x']})); self.commit(); self.refused('tools/manifest_text.json is for')
        mt.write_text(json.dumps({'version': new, 'known_limitations': ['only a test'], 'not_under_apache': ['test fonts']})); self.commit(); r, out = self.built()
        m = json.loads((out / f'sandwich-studio-{new}/DISTRIBUTION_MANIFEST.json').read_bytes()); self.assertEqual((m['known_limitations'], m['license']['not_under_apache']), (['only a test'], ['test fonts']))


if __name__ == '__main__': unittest.main()
