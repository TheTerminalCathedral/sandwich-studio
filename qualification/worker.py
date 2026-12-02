"""Runs inside the installed program's own Python (.venv), started by qualify.py. Standard library only.

    python -B -c "<bootstrap>" list <out.json>
    python -B -c "<bootstrap>" run <module>[.<Class>] <out.json>

The bootstrap keeps sys.path as `python -m unittest discover -s tests` has it (the program folder first, then tests/), so a
test sees the same imports as in the original command. `list` loads every test module the way discover does and writes all
test ids. `run` loads one module the same way, runs it and writes the outcome of every test. Nothing is written into the
program folder."""
import json, os, sys, time, traceback, unittest


def load(pattern='test*.py'):
    return unittest.TestLoader().discover('tests', pattern=pattern)


def flat(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite): yield from flat(t)
        else: yield t


def ids(suite): return (t.id() for t in flat(suite))


class Result(unittest.TextTestResult):
    """Every test's outcome, also of subtests and of class or module fixtures (they appear as ids of their own)."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k); self.out = {}; self.began = {}

    def _put(self, test, outcome, detail=''):
        i = test.id(); old = self.out.get(i)
        if old and old['outcome'] in ('fail', 'error'): return  # a failed subtest stays failed
        self.out[i] = {'outcome': outcome, 'seconds': round(time.perf_counter() - self.began.get(i, time.perf_counter()), 3), 'detail': detail[-4000:]}

    def startTest(self, test):
        self.began[test.id()] = time.perf_counter(); super().startTest(test)

    def addSuccess(self, test):
        super().addSuccess(test)
        if test.id() not in self.out: self._put(test, 'pass')

    def addSubTest(self, test, sub, err):
        super().addSubTest(test, sub, err)
        if err is not None: self._put(test, 'fail' if issubclass(err[0], test.failureException) else 'error', self._exc_info_to_string(err, test))

    def addFailure(self, test, err): super().addFailure(test, err); self._put(test, 'fail', self._exc_info_to_string(err, test))
    def addError(self, test, err): super().addError(test, err); self._put(test, 'error', self._exc_info_to_string(err, test))
    def addSkip(self, test, reason): super().addSkip(test, reason); self._put(test, 'skip', reason)
    def addExpectedFailure(self, test, err): super().addExpectedFailure(test, err); self._put(test, 'expected_failure')
    def addUnexpectedSuccess(self, test): super().addUnexpectedSuccess(test); self._put(test, 'unexpected_success')


def main(argv):
    what, out = argv[0], argv[-1]
    if what == 'list':
        suite = load(); found = sorted(ids(suite))
        broken = [i for i in found if i.startswith('unittest.loader._FailedTest')]
        data = {'tests': found, 'broken': broken}
    elif what == 'run':
        unit = argv[1]; module, _, cls = unit.partition('.'); suite = load(module + '.py')
        if cls:  # one class of the module, in the order discover gives; class fixtures run as in the whole module
            suite = unittest.TestSuite([t for t in flat(suite) if t.id().split('.')[1] == cls])
        want = sorted(ids(suite))
        runner = unittest.TextTestRunner(stream=sys.stderr, verbosity=2, resultclass=Result)
        t0 = time.perf_counter(); r = runner.run(suite)
        data = {'module': module, 'expected': want, 'results': r.out, 'testsRun': r.testsRun, 'seconds': round(time.perf_counter() - t0, 3),
                'wasSuccessful': r.wasSuccessful()}
    else: raise SystemExit(f'unknown command {what!r}')
    tmp = out + '.partial'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(data, f, indent=1)
    os.replace(tmp, out)  # the outcome appears whole or not at all


if __name__ == '__main__':
    try: main(sys.argv[1:])
    except SystemExit: raise
    except BaseException: traceback.print_exc(); sys.exit(3)
