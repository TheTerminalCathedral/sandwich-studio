"""Tests of qualification/qualify.py on a SYNTHETIC installed program: a few tiny test modules, a manifest, a real venv. Each
test runs its own copy of the runner with its own units.json, so the isolation rules can be tried on the synthetic modules;
the last class checks the real units.json against the real suite in studio/tests.

    py -3.12 -B -m unittest discover -s qualification/tests"""
import hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, time, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
SUITE = HERE.parent / 'studio' / 'tests'
MODULES = {
    'test_alpha.py': 'import unittest\nclass A(unittest.TestCase):\n    def test_one(self): pass\n    def test_two(self): self.assertTrue(True)\n',
    'test_beta.py': 'import os, unittest\nclass B(unittest.TestCase):\n'
                    '    def test_env(self):\n        if os.environ.get("SYNTH_FAIL") == "beta": self.fail("asked to fail")\n'
                    '    @unittest.skip("skipped by the suite itself")\n    def test_skipped(self): pass\n',
    'test_gamma.py': 'import tempfile, unittest\nfrom pathlib import Path\nclass G(unittest.TestCase):\n'
                     '    def test_own_temp(self): Path(tempfile.gettempdir(), "mark").write_text("x")\n',
}
NO_RULES = {'exclusive': [], 'reasons': {}, 'split_by_class': {}, 'groups': {}, 'default_jobs': 2, 'default_timeout_seconds': 600, 'timeout_seconds': {}, 'expected_seconds': {}}
SLOW = 'import time, unittest\nclass {c}(unittest.TestCase):\n    def test_slow(self): time.sleep({s})\n'


def sha(b): return hashlib.sha256(b).hexdigest()


def write_manifest(root):
    files = []
    for p in sorted(root.rglob('*')):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not rel.startswith(('.venv/', 'node_modules/')) and rel != 'DISTRIBUTION_MANIFEST.json' and '__pycache__' not in rel:
            b = p.read_bytes(); files.append({'path': rel, 'bytes': len(b), 'sha256': sha(b)})
    ident = sha(''.join(f"{x['path']}\t{x['bytes']}\t{x['sha256']}\n" for x in files).encode())
    (root / 'DISTRIBUTION_MANIFEST.json').write_text(json.dumps({'version': '9.9.9-synthetic.1', 'candidate_identity': {'value': ident}, 'files': files}))
    return ident


def workers_of(case):
    """How many worker processes of this test case are alive."""
    return subprocess.run(['powershell', '-NoProfile', '-Command', f"@(Get-CimInstance Win32_Process | Where-Object {{ $_.Name -eq 'python.exe' -and $_.CommandLine -like '*worker.py*' -and $_.CommandLine -like '*{case.name}*' }}).Count"],
                          capture_output=True, text=True).stdout.strip()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = Path(tempfile.mkdtemp(prefix='qualify-test-')); cls.venv = cls.top / 'venv'
        subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(cls.venv)], check=True)

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.top, ignore_errors=True)

    def setUp(self):
        self.case = Path(tempfile.mkdtemp(dir=self.top)); self.install = self.case / 'sandwich-studio-9.9.9'; t = self.install / 'tests'; t.mkdir(parents=True)
        for n, src in MODULES.items(): (t / n).write_text(src)
        (self.install / 'package.json').write_text('{"version": "9.9.9-synthetic.1"}')
        shutil.copytree(self.venv, self.install / '.venv'); self.ident = write_manifest(self.install); self.state = self.case / 'state'
        self.temp = self.case / 'temp'; self.temp.mkdir()  # the temporary folder of the original command, here a private one
        self.env = {k: v for k, v in os.environ.items() if k != 'SYNTH_FAIL'} | {'TEMP': str(self.temp), 'TMP': str(self.temp)}
        self.runner = self.case / 'runner'; self.runner.mkdir()
        for f in ('qualify.py', 'worker.py'): shutil.copyfile(HERE / f, self.runner / f)
        self.rules()

    def rules(self, **more): (self.runner / 'units.json').write_text(json.dumps(NO_RULES | more))

    def cmd(self, *a): return [sys.executable, '-B', str(self.runner / 'qualify.py'), *a]

    def q(self, *a, env=None, install=None):
        r = subprocess.run(self.cmd(*a, '--install', str(install or self.install), '--state', str(self.state)), capture_output=True, text=True, env=env or self.env, timeout=600)
        return r.returncode, r.stdout + r.stderr

    def run_(self, *more, env=None): return self.q('run', '--jobs', '2', *more, env=env)

    def change_module(self, name, src):
        (self.install / 'tests' / name).write_text(src); return write_manifest(self.install)

    def records(self): return {f.parent.name: json.loads(f.read_text()) for f in (self.state / 'attempts').glob('*/*/record.json')}

    def wait_for(self, path, seconds=120):
        until = time.time() + seconds
        while time.time() < until and not path.exists(): time.sleep(.3)
        self.assertTrue(path.exists(), path)


class Qualify(Base):
    def test_a_clean_run_qualifies_and_a_second_run_reuses_everything(self):
        rc, out = self.run_(); self.assertEqual(rc, 0, out); self.assertIn('QUALIFIED: candidate', out); self.assertIn('5 tests in 3 units', out)
        q = json.loads((self.state / 'QUALIFICATION.json').read_text()); self.assertEqual((q['verdict'], q['identity'], q['tests']), ('QUALIFIED', self.ident, 5))
        self.assertEqual(q['passed_modules']['test_beta']['skipped'], ['test_beta.B.test_skipped'], 'a skip of the suite itself is recorded')
        rc, out = self.run_(); self.assertEqual(rc, 0, out); self.assertIn('3 taken from valid checkpoints, 0 to run', out)
        rc, out = self.q('verify'); self.assertEqual(rc, 0, out); self.assertIn('QUALIFIED', out)
        self.assertTrue((self.temp / 'mark').is_file(), 'a module keeps the temporary folder of the original command')
        self.assertFalse(list(self.install.rglob('mark')), 'nothing is written into the program folder')
        (self.state / 'QUALIFICATION.json').unlink(); rc, out = self.q('verify'); self.assertEqual(rc, 1, out); self.assertIn('NOT VERIFIED', out)

    def test_a_failed_module_is_never_qualified_and_only_it_runs_again(self):
        rc, out = self.run_(env=self.env | {'SYNTH_FAIL': 'beta'}); self.assertEqual(rc, 1, out)
        self.assertIn('FAIL test_beta', out); self.assertIn('NOT QUALIFIED', out); self.assertIn('not qualified: test_beta', out)
        self.assertFalse((self.state / 'results/test_beta.json').exists(), 'a failure leaves no checkpoint')
        self.assertEqual(json.loads((self.state / 'QUALIFICATION.json').read_text())['verdict'], 'NOT QUALIFIED')
        rc, out = self.q('verify', env=self.env | {'SYNTH_FAIL': 'beta'}); self.assertEqual(rc, 1, out)
        rc, out = self.run_(env=self.env | {'SYNTH_FAIL': 'beta'}); self.assertEqual(rc, 1, out); self.assertIn('2 taken from valid checkpoints, 1 to run', out)
        env = self.env | {'SYNTH_FAIL': ''}  # every variable is in the key: the same set of variables, now without the failure
        rc, out = self.run_(env=env); self.assertIn('0 taken from valid checkpoints', out, 'a changed variable changes every key')
        self.assertEqual(rc, 3, out); self.assertIn('QUALIFIED AFTER RETRY', out)
        self.assertIn('failed in an earlier attempt for this candidate, passed later: test_beta', out)
        self.assertEqual(json.loads((self.state / 'QUALIFICATION.json').read_text())['verdict'], 'QUALIFIED AFTER RETRY', 'a pass after a failure is never a plain pass')
        rc, out = self.q('verify', env=env); self.assertEqual(rc, 3, out)

    def test_changed_damaged_or_foreign_checkpoints_are_run_again(self):
        self.assertEqual(self.run_()[0], 0)
        cp = self.state / 'results/test_alpha.json'; d = json.loads(cp.read_text()); d['status'] = 'PASS'; d['seconds'] = 1.0; cp.write_text(json.dumps(d))
        rc, out = self.run_(); self.assertIn('run test_alpha: no readable checkpoint', out, 'an edited checkpoint breaks its seal')
        (self.state / 'results/test_gamma.json').write_bytes(b'{"schema": "SANDWICH_QUALIFICATION/v1", "status": "PASS"')
        rc, out = self.run_(); self.assertIn('run test_gamma: no readable checkpoint', out); self.assertIn('2 taken from', out)
        (self.state / 'results/test_beta.json').unlink(); rc, out = self.run_(); self.assertIn('run test_beta: no readable checkpoint', out)
        log = self.state / json.loads((self.state / 'results/test_alpha.json').read_text())['log']; log.write_text('another log')
        rc, out = self.run_(); self.assertIn('run test_alpha: its log changed', out)
        self.assertEqual(rc, 0, out)
        other = self.case / 'other'; shutil.copytree(self.state, other)  # checkpoints of this candidate ...
        self.change_module('test_alpha.py', MODULES['test_alpha.py'] + '# another candidate\n')
        shutil.rmtree(self.state); shutil.copytree(other, self.state)  # ... offered to another candidate
        rc, out = self.run_(); self.assertEqual(rc, 0, out); self.assertIn('0 taken from valid checkpoints, 3 to run', out)
        self.assertEqual(out.count('made for something else: identity'), 3, 'a changed file of the candidate changes every key, not only its own')

    def test_a_newer_failure_always_wins_over_an_older_pass(self):
        self.change_module('test_beta.py', 'import os, tempfile, unittest\nclass B(unittest.TestCase):\n'
                           '    def test_state(self): self.assertFalse(os.path.exists(os.path.join(tempfile.gettempdir(), "fail-now")))\n')
        self.assertEqual(self.run_()[0], 0); cp = self.state / 'results/test_beta.json'; log = self.state / json.loads(cp.read_text())['log']; kept = log.read_bytes()
        log.unlink(); (self.temp / 'fail-now').write_text('')  # machine state outside the key: the same key, now failing
        rc, out = self.run_(); self.assertEqual(rc, 1, out); self.assertIn('FAIL test_beta', out)
        log.write_bytes(kept)  # even with the old log back, the old pass does not return
        rc, out = self.q('status'); self.assertEqual(rc, 1, out); self.assertIn('test_beta: no readable checkpoint', out)

    def test_a_damaged_record_of_an_earlier_attempt_counts_as_a_failure(self):
        self.assertEqual(self.run_()[0], 0)
        rec = next((self.state / 'attempts').glob('*/test_beta/record.json')); rec.write_bytes(rec.read_bytes()[:100])
        rc, out = self.q('status'); self.assertEqual(rc, 3, out); self.assertIn('QUALIFIED AFTER RETRY', out)

    def test_status_shows_the_plan_and_a_second_run_of_the_same_state_is_refused(self):
        rc, out = self.q('status'); self.assertEqual(rc, 1, out); self.assertIn('`run` would run 3', out); self.assertIn('NOT QUALIFIED', out)
        self.change_module('test_gamma.py', SLOW.format(c='G', s=30))
        p = subprocess.Popen(self.cmd('run', '--install', str(self.install), '--state', str(self.state)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=self.env)
        self.wait_for(self.state / 'results/test_alpha.json')
        rc, out = self.run_(); self.assertEqual(rc, 2, out); self.assertIn('another run is using the state folder', out)
        rc, out = self.q('status'); self.assertIn('test_gamma: no readable checkpoint', out, 'status reads while a run goes on')
        self.assertEqual(p.wait(120), 0); p.stdout.close()
        rc, out = self.q('status'); self.assertEqual(rc, 0, out); self.assertIn('`run` would run 0', out)

    def test_an_exclusive_module_runs_alone_after_the_others(self):
        self.rules(exclusive=['test_alpha'], reasons={'test_alpha': 'synthetic'})
        rc, out = self.run_(); self.assertEqual(rc, 0, out)
        recs = self.records(); alone = recs.pop('test_alpha'); self.assertEqual(alone['key_inputs']['isolation'], 'exclusive')
        self.assertTrue(all(r['started'] + r['seconds'] <= alone['started'] + 0.5 for r in recs.values()), 'it starts after every other module ended')

    def test_a_split_module_runs_per_class_and_a_group_never_runs_at_the_same_time(self):
        self.rules(split_by_class={'test_split': 'synthetic'}, groups={'ports': {'units': ['test_split.Y', 'test_gamma'], 'reason': 'synthetic'}})
        self.change_module('test_split.py', 'import time, unittest\nclass X(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls): cls.ready = True\n'
                           '    def test_a(self): self.assertTrue(self.ready)\n    def test_b(self): pass\nclass Y(unittest.TestCase):\n    def test_c(self): time.sleep(3)\n')
        self.change_module('test_gamma.py', SLOW.format(c='G', s=3))
        rc, out = self.q('run', '--jobs', '4'); self.assertEqual(rc, 0, out); self.assertIn('8 tests in 5 units (4 modules)', out)
        recs = self.records()
        self.assertEqual(sorted(recs['test_split.X']['results']), ['test_split.X.test_a', 'test_split.X.test_b'], 'one unit per class, with its class fixture')
        self.assertEqual(sorted(recs['test_split.Y']['results']), ['test_split.Y.test_c']); self.assertNotIn('test_split', recs)
        a, b = recs['test_split.Y'], recs['test_gamma']
        self.assertTrue(a['started'] + a['seconds'] <= b['started'] + 0.5 or b['started'] + b['seconds'] <= a['started'] + 0.5, 'the group ran one at a time')
        self.assertEqual(a['key_inputs']['isolation'], 'group:ports')
        for what, src in {'fixture': 'import unittest\nclass X(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls): raise RuntimeError("no")\n    def test_a(self): pass\n'
                                     'class Y(unittest.TestCase):\n    def test_c(self): pass\n',
                          'module fixture': 'import unittest\ndef setUpModule(): raise RuntimeError("no")\nclass X(unittest.TestCase):\n    def test_a(self): pass\n'
                                            'class Y(unittest.TestCase):\n    def test_c(self): pass\n'}.items():
            with self.subTest(what):
                self.change_module('test_split.py', src); rc, out = self.run_(); self.assertEqual(rc, 1, out); self.assertIn('FAIL test_split.X', out)

    def test_units_json_and_test_files_that_do_not_match_the_suite_are_refused(self):
        self.rules(exclusive=['test_gone'], reasons={'test_gone': 'synthetic'})
        rc, out = self.run_(); self.assertEqual(rc, 2, out); self.assertIn("units.json names what the suite does not have (any more): ['test_gone']", out)
        self.rules(); self.change_module('test_empty.py', 'import unittest\n')
        rc, out = self.run_(); self.assertEqual(rc, 2, out); self.assertIn("test files without any test: ['test_empty']", out)
        self.change_module('test_empty.py', 'import nothing_of_this_name\n')
        rc, out = self.run_(); self.assertEqual(rc, 2, out); self.assertIn('test modules that cannot be loaded', out)

    def test_the_environment_and_the_test_list_are_part_of_the_key(self):
        self.assertEqual(self.run_()[0], 0)
        rc, out = self.run_(env=self.env | {'PYTHONHASHSEED': '7'}); self.assertIn('0 taken from valid checkpoints, 3 to run', out)
        self.assertIn('made for something else: environment.variables.PYTHONHASHSEED differ', out, 'it names what changed')
        rc, out = self.run_(env=self.env | {'PYTHONHASHSEED': '7', 'ANY_OTHER_VARIABLE': 'x'}); self.assertIn('0 taken from valid checkpoints', out, 'unknown variables count')
        rc, out = self.run_(env=self.env | {'PYTHONHASHSEED': '7', 'ANY_OTHER_VARIABLE': 'x', 'PWD': '/elsewhere'}); self.assertIn('3 taken from valid checkpoints', out, 'shell variables do not')
        e2 = self.env | {'PYTHONHASHSEED': '7', 'ANY_OTHER_VARIABLE': 'x'}
        t2 = self.case / 'temp2'; t2.mkdir()
        rc, out = self.run_(env=e2 | {'TEMP': str(t2), 'TMP': str(t2)}); self.assertIn('0 taken from valid checkpoints', out, 'another temporary folder')
        e2 |= {'TEMP': str(t2), 'TMP': str(t2)}
        (self.install / '.venv' / 'Lib' / 'site-packages' / 'extra.pth').write_text('')
        rc, out = self.run_(env=e2); self.assertIn('environment.virtual_environment differ', out, 'any file in the environment counts')
        comic = self.case / 'A comic'; comic.mkdir(); (comic / 'sandwich-project.json').write_text('{}')
        rc, out = self.q('status', env=e2); self.assertIn('environment.comics_beside_the_program differ', out)
        moved = self.case / 'sandwich-studio-9.9.9-copy'; shutil.copytree(self.install, moved)  # the same bytes, in another folder
        rc, out = self.q('status', env=e2, install=moved); self.assertIn('`run` would run 3', out, 'checkpoints of the same candidate in another folder are not reused')
        self.change_module('test_gamma.py', MODULES['test_gamma.py'] + '    def test_new(self): pass\n')
        rc, out = self.run_(env=e2); self.assertEqual(rc, 0, out); self.assertIn('6 tests in 3 units', out)

    def test_a_program_folder_that_is_not_its_candidate_is_refused(self):
        (self.install / 'tests/test_alpha.py').write_text(MODULES['test_alpha.py'] + 'x = 1\n')
        rc, out = self.run_(); self.assertEqual(rc, 2, out); self.assertIn('REFUSED', out); self.assertIn('changed: tests/test_alpha.py', out)
        write_manifest(self.install); (self.install / 'tests/test_extra.py').write_text('')
        rc, out = self.run_(); self.assertIn('added: tests/test_extra.py', out)
        (self.install / 'tests/test_extra.py').unlink(); (self.install / 'package.json').unlink(); rc, out = self.run_(); self.assertIn('missing: package.json', out)
        rc = subprocess.run(self.cmd('run', '--install', str(self.install), '--state', str(self.install / 'state')), capture_output=True, text=True).returncode
        self.assertEqual(rc, 2, 'the state folder never lies inside the program folder'); self.assertFalse((self.install / 'state').exists())
        self.assertFalse((self.state / 'QUALIFICATION.json').exists())

    def test_fixture_errors_subtest_failures_crashes_and_timeouts_fail(self):
        cases = {'fixture': 'import unittest\nclass F(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls): raise RuntimeError("no")\n    def test_x(self): pass\n',
                 'subtest': 'import unittest\nclass S(unittest.TestCase):\n    def test_x(self):\n        for i in range(3):\n            with self.subTest(i=i): self.assertNotEqual(i, 1)\n',
                 'crash': 'import os, unittest\nclass C(unittest.TestCase):\n    def test_x(self): os._exit(0)\n',
                 'unexpected': 'import unittest\nclass U(unittest.TestCase):\n    @unittest.expectedFailure\n    def test_x(self): pass\n'}
        for what, src in cases.items():
            with self.subTest(what):
                self.change_module('test_alpha.py', src); rc, out = self.run_(); self.assertEqual(rc, 1, out); self.assertIn('FAIL test_alpha', out); self.assertIn('NOT QUALIFIED', out)
        self.change_module('test_alpha.py', SLOW.format(c='T', s=120))
        rc, out = self.run_('--timeout', '5'); self.assertEqual(rc, 1, out); self.assertIn('timed out after 5 s', out)
        self.assertEqual(self.change_module('test_alpha.py', MODULES['test_alpha.py']), self.ident)
        rc, out = self.run_(); self.assertEqual(rc, 0, 'the failures were of other candidates, not of this one: ' + out)

    def test_a_killed_runner_leaves_no_worker_and_no_checkpoint_of_what_did_not_finish(self):
        self.change_module('test_gamma.py', SLOW.format(c='G', s=300))
        p = subprocess.Popen(self.cmd('run', '--jobs', '3', '--install', str(self.install), '--state', str(self.state)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=self.env)
        self.wait_for(self.state / 'results/test_alpha.json'); time.sleep(2)
        subprocess.run(['taskkill', '/F', '/PID', str(p.pid)], capture_output=True); p.wait(30); p.stdout.close(); time.sleep(3)
        self.assertEqual(workers_of(self.case), '0', 'the job object ended the workers with the runner')
        self.assertTrue((self.state / 'results/test_alpha.json').exists()); self.assertFalse((self.state / 'results/test_gamma.json').exists())
        self.assertNotIn('test_gamma', self.records(), 'an unfinished unit has no record: it neither passed nor failed')

    def test_ctrl_break_stops_at_once_and_keeps_only_what_finished(self):
        self.assertEqual(self.run_()[0], 0); self.assertTrue((self.state / 'QUALIFICATION.json').exists())
        self.change_module('test_gamma.py', SLOW.format(c='G', s=300)); self.change_module('test_beta.py', SLOW.format(c='B', s=300))
        p = subprocess.Popen(self.cmd('run', '--jobs', '1', '--install', str(self.install), '--state', str(self.state)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, env=self.env, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        until = time.time() + 60
        while time.time() < until and workers_of(self.case) == '0': time.sleep(.5)
        time.sleep(3)  # a unit of 300 s is running, the other waits in the queue
        t0 = time.time(); p.send_signal(signal.CTRL_BREAK_EVENT); rc = p.wait(60); out = p.stdout.read(); p.stdout.close()
        self.assertEqual(rc, 130, out); self.assertLess(time.time() - t0, 30, 'it does not wait for the queued units'); self.assertIn('interrupted', out)
        time.sleep(2); self.assertEqual(workers_of(self.case), '0')
        self.assertFalse((self.state / 'QUALIFICATION.json').exists(), 'the verdict of the earlier run does not stand while this one was interrupted')
        last = max((self.state / 'attempts').iterdir(), key=lambda d: d.name)
        self.assertFalse([d.name for d in last.iterdir() if d.name in ('test_beta', 'test_gamma') and (d / 'record.json').exists()], 'interrupted units leave no record')
        rc, out = self.q('status'); self.assertEqual(rc, 1, out); self.assertNotIn('AFTER RETRY', out, 'an interruption is not a failure')

    def test_it_agrees_with_the_original_command_on_coverage_and_failures(self):
        self.change_module('test_alpha.py', MODULES['test_alpha.py'] + '    def test_three(self): self.assertEqual(1, 2)\n')
        py = self.install / '.venv/Scripts/python.exe'
        orig = subprocess.run([str(py), '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-v'], cwd=str(self.install), capture_output=True, text=True, env=self.env)
        lines = [l for l in orig.stderr.splitlines() if ' ... ' in l]
        want = {l.split(' (')[1].split(')')[0]: l.rsplit(' ... ', 1)[1] for l in lines}  # 3.12: 'test_x (module.Class.test_x) ... ok'
        rc, out = self.run_(); self.assertEqual(rc, 1, out)
        got = {}
        for r in self.records().values(): got.update(r['results'])
        self.assertEqual(set(got), set(want), 'the same tests')
        word = {'pass': 'ok', 'fail': 'FAIL', 'error': 'ERROR'}
        self.assertEqual({i: (word.get(r['outcome']) or r['outcome']) for i, r in got.items() if r['outcome'] != 'skip'},
                         {i: o for i, o in want.items() if not o.startswith('skipped')}, 'the same outcomes')


class RealUnits(unittest.TestCase):
    """units.json against the real suite: every name it uses exists, and every rule says why."""
    def test_every_name_exists_and_every_rule_has_a_reason(self):
        units = json.loads((HERE / 'units.json').read_text(encoding='utf-8'))
        classes = {f.stem: set(re.findall(r'(?m)^class (\w+)\(', f.read_text(encoding='utf-8'))) for f in SUITE.glob('test*.py')}
        for m in units['exclusive']: self.assertIn(m, classes); self.assertTrue(units['reasons'].get(m))
        for m, why in units['split_by_class'].items():
            self.assertIn(m, classes); self.assertTrue(why)
            self.assertNotRegex((SUITE / f'{m}.py').read_text(encoding='utf-8'), r'(?m)^def (setUpModule|tearDownModule)\b', 'a split module has no module fixture')
        for g in units['groups'].values():
            self.assertTrue(g['reason'])
            for u in g['units']:
                m, _, c = u.partition('.'); self.assertIn(m, classes)
                if c: self.assertIn(c, classes[m]); self.assertIn(m, units['split_by_class'], 'a class of a group belongs to a split module')


if __name__ == '__main__': unittest.main()
