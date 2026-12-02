"""Full qualification of an installed Sandwich Studio candidate: the whole product suite, in parallel shards, resumable,
with a result record that can be checked again later. Standard library only; it publishes nothing and needs no network.

    py -3.12 -B qualification/qualify.py run    --install <installed program folder> --state <state folder> [--jobs N]
    py -3.12 -B qualification/qualify.py status --install <installed program folder> --state <state folder>
    py -3.12 -B qualification/qualify.py verify --install <installed program folder> --state <state folder>

`run` discovers every test exactly as `python -m unittest discover -s tests` does, runs each test module in its own process
and keeps the outcome of every finished module as a checkpoint. Run it again after an
interruption or a failure: a module is taken from a checkpoint only when its key is the same, and the key covers the bytes
of the whole candidate (its identity, tests included), the installed Python packages and Node.js modules, the Python and
Node.js versions, Windows, the environment variables that change how the tests run, this runner, the module's own list of
tests and how it must be isolated. Anything else (a failed, interrupted, changed, missing or damaged checkpoint) is run again.
`verify` recomputes all of it and says QUALIFIED only when every test of the suite passed (or was skipped by the suite
itself) for this exact candidate. Details: qualification/README.md."""
import argparse, concurrent.futures, hashlib, json, os, platform, re, shutil, signal, subprocess, sys, tempfile, threading, time, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA = 'SANDWICH_QUALIFICATION/v1'
UNITS = json.loads((HERE / 'units.json').read_text(encoding='utf-8'))
GENERATED = {'.venv', 'node_modules'}  # made by the installer; fingerprinted separately
# Every environment variable is part of the key, except these, which shells set per window or per folder and the suite never reads.
VOLATILE = {'PWD', 'OLDPWD', 'SHLVL', '_', 'PROMPT', 'WT_SESSION', 'WT_PROFILE_ID', 'TERM_SESSION_ID'}
GOOD = {'pass', 'skip', 'expected_failure'}
BOOT = ("import os, runpy, sys; sys.path[0] = os.getcwd(); w = sys.argv[1]; sys.argv = [w] + sys.argv[2:]; "
        "runpy.run_path(w, run_name='__main__')")


class Refused(Exception):
    """Something is not as qualification needs it; nothing is reported as passed."""


def sha(b): return hashlib.sha256(b).hexdigest()


def canon(x): return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def write_json(path, data):
    """Whole or not at all: a half-written checkpoint can never be read as a result."""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_name(path.name + f'.{uuid.uuid4().hex}.partial')
    with open(tmp, 'wb') as f: f.write(json.dumps(data, indent=1, sort_keys=True).encode()); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def sealed(data):
    """data with `seal`: the SHA-256 of everything else in it. It finds damage and accidents, not a deliberate forgery."""
    data = {k: v for k, v in data.items() if k != 'seal'}; return {**data, 'seal': sha(canon(data))}


def unsealed(path):
    """The content of a sealed file, or None when it is missing, unreadable or damaged."""
    try: data = json.loads(Path(path).read_bytes())
    except (OSError, ValueError): return None
    if not isinstance(data, dict) or data.get('schema') != SCHEMA or data.get('seal') != sha(canon({k: v for k, v in data.items() if k != 'seal'})): return None
    return data


# ---------------------------------------------------------------- what is being qualified

def candidate(install):
    """(identity, version) of the installed program, after checking every file against its manifest. A missing, changed or
    added file refuses: then the folder is not the candidate. Bytecode caches of listed modules are tolerated."""
    install = Path(install)
    try: m = json.loads((install / 'DISTRIBUTION_MANIFEST.json').read_bytes())
    except (OSError, ValueError) as e: raise Refused(f'no readable DISTRIBUTION_MANIFEST.json in {install}: {e}')
    files = {x['path']: x for x in m.get('files', [])}
    if not files: raise Refused('the manifest lists no files')
    bad = []
    for p, x in files.items():
        try: b = (install / p).read_bytes()
        except OSError: bad.append(f'missing: {p}'); continue
        if len(b) != x['bytes'] or sha(b) != x['sha256']: bad.append(f'changed: {p}')
    stems = {p.rsplit('.', 1)[0] for p in files if p.endswith('.py')}
    for dp, dn, fn in os.walk(install):
        rel = Path(dp).relative_to(install).as_posix(); rel = '' if rel == '.' else rel + '/'
        if not rel: dn[:] = [d for d in dn if d not in GENERATED]
        for f in fn:
            p = rel + f
            if p in files or p == 'DISTRIBUTION_MANIFEST.json': continue
            if Path(dp).name == '__pycache__' and f.endswith('.pyc') and rel[:-len('__pycache__/')] + f.split('.')[0] in stems: continue
            bad.append(f'added: {p}')
    if bad: raise Refused('the program folder is not the candidate of its manifest:\n  ' + '\n  '.join(bad[:20]))
    lines = ''.join(f"{x['path']}\t{x['bytes']}\t{x['sha256']}\n" for x in sorted(files.values(), key=lambda x: x['path']))
    ident = sha(lines.encode())
    if ident != m.get('candidate_identity', {}).get('value'): raise Refused('the manifest states another identity than its files give')
    return ident, m.get('version') or json.loads((install / 'package.json').read_bytes()).get('version')


def tree_hash(root, only=None):
    """SHA-256 over the relative paths and bytes of a folder (only the files `only` accepts)."""
    h = hashlib.sha256(); root = Path(root)
    if not root.is_dir(): return None
    for dp, dn, fn in os.walk(root):
        dn.sort(); dn[:] = [d for d in dn if d != '__pycache__']
        for f in sorted(fn):
            p = Path(dp) / f; rel = p.relative_to(root).as_posix()
            if only and not only(rel): continue
            h.update(rel.encode() + b'\0'); h.update(sha(p.read_bytes()).encode() + b'\n')
    return h.hexdigest()


def environment(install):
    """What else decides how the tests run. Unknown inputs count: every file of the virtual environment and of node_modules (bytes),
    the Python installation the environment uses, the Node.js executable, every environment variable but a few shell ones,
    Windows, where the program and the temporary folder are, and which comics stand beside the program folder (a test opens
    the only comic there)."""
    install = Path(install); venv = install / '.venv'; py = venv / 'Scripts' / 'python.exe'
    if not py.is_file(): raise Refused(f'not installed: {py} is missing (run scripts/install-windows.ps1 in the program folder)')
    pyv = subprocess.run([str(py), '-I', '-c', 'import sys, platform; print(sys.version); print(platform.platform()); print(sys.base_prefix)'], capture_output=True, text=True, timeout=120)
    lines = pyv.stdout.strip().splitlines()
    if pyv.returncode != 0 or len(lines) < 3: raise Refused(f'the Python of the program does not start: {(pyv.stderr or pyv.stdout).strip()[-300:]}')
    home = Path(lines[-1])
    if not home.is_dir(): raise Refused(f'the Python installation of the program is not readable: {home}')
    node = shutil.which('node'); nodev = subprocess.run([node, '--version'], capture_output=True, text=True, timeout=60).stdout.strip() if node else None
    beside = sorted(d.name for d in install.parent.iterdir() if d != install and d.is_dir() and (d / 'sandwich-project.json').is_file())
    return {
        'python': '\n'.join(lines[:-1]), 'virtual_environment': tree_hash(venv),
        'python_installation': tree_hash(home, lambda r: not r.lower().startswith('lib/site-packages/')) if home else None,
        'node': nodev, 'node_executable': [node, sha(Path(node).read_bytes())] if node else None, 'node_modules': tree_hash(install / 'node_modules'),
        'windows': platform.platform(), 'machine': platform.machine(),
        # where it runs: the suite makes paths close to the limits of Windows, so the same bytes in another folder are another run
        'program_folder': str(install.resolve()), 'temporary_folder': tempfile.gettempdir(), 'comics_beside_the_program': beside,
        'variables': {k: v for k, v in sorted(os.environ.items()) if k.upper() not in VOLATILE},
    }


def runner_hash():
    return sha(b''.join(sha((HERE / f).read_bytes()).encode() for f in ('qualify.py', 'worker.py', 'units.json')))


def worker(install, args, env, log, timeout):
    py = Path(install) / '.venv' / 'Scripts' / 'python.exe'
    with open(log, 'wb') as out:
        p = subprocess.Popen([str(py), '-B', '-c', BOOT, str(HERE / 'worker.py'), *args], cwd=str(install), env=env, stdout=out,
                             stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0))
        RUNNING.add(p)
        if STOPPING.is_set(): stop_tree(p)  # Ctrl+C came between the check and the start
        if JOB: JOB.add(p)
        try: return p.wait(timeout)
        except subprocess.TimeoutExpired: stop_tree(p); p.wait(60); return 'timeout'
        except BaseException: stop_tree(p); raise  # Ctrl+C: the worker ends with the runner
        finally: RUNNING.discard(p)


RUNNING = set()
STOPPING = threading.Event()  # set on Ctrl+C: what ends after it is not a result


class Job:
    """A Windows job object that ends every worker, and everything a worker started, when this runner ends in any way
    (also when it is killed). Elsewhere it does nothing."""
    def __init__(self):
        self.h = None
        if os.name != 'nt': return
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL('kernel32', use_last_error=True); self.k = k
        k.CreateJobObjectW.restype = wintypes.HANDLE; k.OpenProcess.restype = wintypes.HANDLE
        k.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE); k.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
        class Basic(ctypes.Structure):
            _fields_ = [('a', ctypes.c_int64), ('b', ctypes.c_int64), ('LimitFlags', wintypes.DWORD), ('c', ctypes.c_size_t), ('d', ctypes.c_size_t),
                        ('e', wintypes.DWORD), ('f', ctypes.c_size_t), ('g', wintypes.DWORD), ('h', wintypes.DWORD)]
        class IoC(ctypes.Structure): _fields_ = [(n, ctypes.c_uint64) for n in 'abcdef']
        class Ext(ctypes.Structure): _fields_ = [('Basic', Basic), ('Io', IoC), ('p', ctypes.c_size_t), ('j', ctypes.c_size_t), ('pp', ctypes.c_size_t), ('jp', ctypes.c_size_t)]
        info = Ext(); info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        h = k.CreateJobObjectW(None, None)
        if h and k.SetInformationJobObject(h, 9, ctypes.byref(info), ctypes.sizeof(info)): self.h = h  # 9: JobObjectExtendedLimitInformation
        else: say('warning: no Windows job object; if this runner is killed, end its workers yourself')

    def add(self, p):
        if not self.h: return
        ph = self.k.OpenProcess(0x0101, False, p.pid)  # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        ok = bool(ph) and self.k.AssignProcessToJobObject(self.h, ph)
        if ph: self.k.CloseHandle(ph)
        if not ok: say(f'warning: worker {p.pid} is not in the job object; if this runner is killed, it may stay')


JOB = None


def stop_tree(p):
    """Ends one worker this runner started, with everything it started itself. Nothing else is touched."""
    if p.poll() is None:
        if os.name == 'nt': subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True)
        else: p.kill()


def hold(state):
    """One `run` per state folder at a time. The lock is a byte range of state/LOCK held open by this process; Windows releases
    it when the process ends in any way, so a killed run never leaves a stale lock."""
    f = open(Path(state) / 'LOCK', 'a+b')
    try:
        if os.name == 'nt':
            import msvcrt; f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl; fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: f.close(); raise Refused(f'another run is using the state folder {state}; wait for it or use another --state')
    return f


def discover(install, state, env):
    where = Path(state) / 'discover'; where.mkdir(parents=True, exist_ok=True); n = uuid.uuid4().hex[:8]; out = where / f'list-{n}.json'; log = where / f'list-{n}.log'
    rc = worker(install, ['list', str(out)], env, log, 900)
    try: data = json.loads(out.read_bytes())
    except (OSError, ValueError): raise Refused(f'the tests could not be listed (exit {rc}); see {log}')
    if rc != 0 or data['broken']: raise Refused(f'test modules that cannot be loaded: {data["broken"] or rc}; see {log}')
    out.unlink(); log.unlink()
    units = {}
    for t in data['tests']: units.setdefault(unit_of(t), []).append(t)
    modules = {u.split('.')[0] for u in units}; files = {f.stem for f in (Path(install) / 'tests').glob('test*.py')}
    if not units: raise Refused('the suite has no tests')
    if files - modules: raise Refused(f'test files without any test: {sorted(files - modules)}')
    named = set(UNITS['exclusive']) | set(UNITS.get('split_by_class', {})) | {x for g in UNITS.get('groups', {}).values() for x in g['units']}
    unknown = sorted(x for x in named if x not in modules and x not in units)
    if unknown: raise Refused(f'units.json names what the suite does not have (any more): {unknown}; correct units.json')
    return units


def unit_of(test_id):
    """The unit of work of a test: its module, or `module.Class` for a module that units.json splits by class."""
    module, cls = test_id.split('.')[:2]
    return f'{module}.{cls}' if module in UNITS.get('split_by_class', {}) else module


def group_of(unit):
    """The group whose units never run at the same time, or None."""
    return next((g for g, x in UNITS.get('groups', {}).items() if unit in x['units'] or unit.split('.')[0] in x['units']), None)


def exclusive(unit): return unit.split('.')[0] in UNITS['exclusive']


# ---------------------------------------------------------------- one unit (a module, or a class of a split module)

def key(base, unit, tests):
    iso = 'exclusive' if exclusive(unit) else f'group:{group_of(unit)}' if group_of(unit) else 'shared'
    inputs = {**base, 'unit': unit, 'tests_sha256': sha('\n'.join(sorted(tests)).encode()), 'isolation': iso}
    return sha(canon(inputs)), inputs


def differences(old, new, at=''):
    """The names of the key inputs that differ, for example `identity` or `environment.variables.PATHEXT`."""
    if isinstance(old, dict) and isinstance(new, dict):
        return [d for n in sorted(set(old) | set(new)) for d in differences(old.get(n), new.get(n), f'{at}.{n}' if at else n)]
    return [] if old == new else [at]


def valid(record, k, tests, inputs=None, state=None):
    """Why this checkpoint cannot stand for the module, or None when it can."""
    if record is None: return 'no readable checkpoint'
    if record.get('key') != k:
        diff = differences(record.get('key_inputs') or {}, inputs) if inputs else []
        return 'made for something else' + (f': {", ".join(diff[:6])}{" ..." if len(diff) > 6 else ""} differ' if diff else ' (another candidate, environment, runner or test list)')
    if record.get('status') != 'PASS': return f"its outcome was {record.get('status')}"
    res = record.get('results', {})
    if sorted(res) != sorted(tests): return 'it does not hold exactly the tests of the module'
    if any(r.get('outcome') not in GOOD for r in res.values()): return 'it holds a test that did not pass'
    if state is not None:
        try: log = (Path(state) / record['log']).read_bytes()
        except (OSError, KeyError, TypeError): return 'its log is missing'
        if sha(log) != record.get('log_sha256'): return 'its log changed'
    return None


def run_unit(install, state, base, unit, tests, env, attempt, timeout):
    """Runs one module in a process of its own. It keeps the temporary folder of the original command on purpose: the suite
    makes paths close to the limits of Windows (measured: 9 more characters in the temporary folder made test_wo25_studio
    fail), so a folder of its own per module would change the outcome. Tests make their own folders in it with unique names;
    a module that looks at the whole temporary folder is `exclusive` in units.json."""
    k, inputs = key(base, unit, tests); where = Path(state) / 'attempts' / attempt / unit; where.mkdir(parents=True, exist_ok=True)
    out = where / 'outcome.json'; log = where / 'log.txt'
    t0 = time.time(); rc = worker(install, ['run', unit, str(out)], env, log, timeout); t1 = time.time()
    if STOPPING.is_set() or (rc != 0 and STOPPING.wait(3)): return None  # ended by Ctrl+C (also when it reached the worker first): neither a pass nor a failure
    try: got = json.loads(out.read_bytes())
    except (OSError, ValueError): got = None
    results = (got or {}).get('results', {}); problems = []
    if rc == 'timeout': problems.append(f'timed out after {timeout} s')
    elif rc != 0: problems.append(f'the worker ended with exit code {rc}')
    if got is None: problems.append('the worker wrote no outcome')
    else:
        if sorted(got['expected']) != sorted(tests): problems.append('the module now holds other tests than were discovered')
        missing = sorted(set(tests) - set(results)); extra = sorted(set(results) - set(tests))
        if missing: problems.append(f'{len(missing)} test(s) gave no outcome, first: {missing[0]}')
        if extra: problems.append(f'outcomes of something else (a class or module fixture?): {extra[:3]}')
        bad = sorted(i for i, r in results.items() if r['outcome'] not in GOOD)
        if bad: problems.append(f'{len(bad)} test(s) did not pass, first: {bad[0]}')
        elif not got.get('wasSuccessful') or got.get('testsRun') != len(tests): problems.append('unittest itself did not report success for all tests')
    status = 'PASS' if not problems else 'FAIL'
    record = sealed({'schema': SCHEMA, 'kind': 'unit', 'unit': unit, 'key': k, 'key_inputs': inputs, 'status': status, 'problems': problems,
                     'results': results, 'attempt': attempt, 'started': t0, 'seconds': round(t1 - t0, 1), 'exit': rc,
                     'log': str(log.relative_to(state)), 'log_sha256': sha(log.read_bytes()) if log.exists() else None})
    write_json(where / 'record.json', record)
    if status == 'PASS': write_json(Path(state) / 'results' / f'{unit}.json', record)  # the checkpoint
    else:
        cp = Path(state) / 'results' / f'{unit}.json'
        if cp.exists(): cp.unlink()  # an older pass of the module never stands beside a newer failure
    return record


# ---------------------------------------------------------------- the whole suite

def prepare(a):
    install = Path(a.install).resolve(); state = Path(a.state).resolve()
    if state == install or state.is_relative_to(install) or install.is_relative_to(state): raise Refused('keep --state outside the program folder')
    if (HERE.parent / '.git').exists() and state.is_relative_to(HERE.parent): raise Refused('keep --state outside the repository')
    ident, ver = candidate(install); env = dict(os.environ); env.pop('SANDWICH_STUDIO_PROJECT', None)
    empty = state / 'no-bytecode'; empty.mkdir(parents=True, exist_ok=True)
    env['PYTHONPYCACHEPREFIX'] = str(empty)  # bytecode left in the program folder is never used: the checked source is compiled
    base = {'schema': SCHEMA, 'identity': ident, 'version': ver, 'environment': environment(install), 'runner': runner_hash()}
    return install, state, ident, ver, env, base


def plan(units, state, base):
    """(reused, to_run): checkpoints that stand, and the modules to run, longest first."""
    history = {}
    try: history = json.loads((state / 'history.json').read_bytes())
    except (OSError, ValueError): pass
    reused, todo = {}, []
    for u, tests in sorted(units.items()):
        k, inputs = key(base, u, tests); why = valid(unsealed(state / 'results' / f'{u}.json'), k, tests, inputs, state)
        if why is None: reused[u] = unsealed(state / 'results' / f'{u}.json')
        else: todo.append((u, why))
    seed = UNITS.get('expected_seconds', {})
    todo.sort(key=lambda x: (-history.get(x[0], seed.get(x[0], 10 ** 6)), x[0]))  # longest first; unknown modules first: they may be long
    return reused, todo


def cmd_run(a):
    global JOB
    JOB = Job()
    install, state, ident, ver, env, base = prepare(a); held = hold(state)  # prepare checks where the state folder is, then makes it
    q = state / 'QUALIFICATION.json'
    if q.exists(): q.unlink()  # an older verdict never stands while this run goes on, or after it was interrupted
    units = discover(install, state, env); reused, todo = plan(units, state, base)
    attempt = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6]
    say(f'candidate {ver} {ident[:16]}…: {sum(map(len, units.values()))} tests in {len(units)} units; '
        f'{len(reused)} taken from valid checkpoints, {len(todo)} to run with {a.jobs} job(s). Attempt {attempt}.')
    for u, why in todo: say(f'  run {u}: {why}')
    shared = [u for u, _ in todo if not exclusive(u)]; alone = [u for u, _ in todo if exclusive(u)]
    done, lock = {}, threading.Lock(); history = {}; groups = {g: threading.Lock() for g in UNITS.get('groups', {})}
    try: history = json.loads((state / 'history.json').read_bytes())
    except (OSError, ValueError): pass

    def one(u):
        g = groups.get(group_of(u))
        if g: g.acquire()  # one unit of a group at a time
        try:
            if STOPPING.is_set(): return None
            r = run_unit(install, state, base, u, units[u], env, attempt, a.timeout or UNITS.get('timeout_seconds', {}).get(u, UNITS['default_timeout_seconds']))
        finally:
            if g: g.release()
        if r is None: return None
        with lock:
            done[u] = r; history[u] = r['seconds']; write_json(state / 'history.json', history)
            say(f"  {r['status']:4} {u} ({r['seconds']} s){': ' + '; '.join(r['problems']) if r['problems'] else ''}")
        return r
    def stop(*_): STOPPING.set(); raise KeyboardInterrupt  # at once, before any record of a unit the interruption ended is written
    for s in ('SIGINT', 'SIGBREAK'):
        if hasattr(signal, s): signal.signal(getattr(signal, s), stop)
    pool = concurrent.futures.ThreadPoolExecutor(max(1, a.jobs))
    try:
        futures = [pool.submit(one, u) for u in shared]
        while not all(f.done() for f in futures): concurrent.futures.wait(futures, timeout=1)  # short waits: Ctrl+C gets through
        for f in futures: f.result()
        pool.shutdown()
        for u in alone: one(u)  # nothing else runs beside these
    except KeyboardInterrupt:
        STOPPING.set(); pool.shutdown(wait=False, cancel_futures=True)
        for p in list(RUNNING): stop_tree(p)
        say('interrupted: the units that finished are kept; run again to continue'); return 130
    return report(install, state, write=True)


def report(install, state, write=False, show_plan=False, verify=False):
    """Recompute everything and say whether this exact candidate is qualified."""
    a = argparse.Namespace(install=install, state=state); install, state, ident, ver, env, base = prepare(a)
    units = discover(install, state, env)
    if show_plan:
        reused, todo = plan(units, state, base); say(f'{len(reused)} module(s) have a valid checkpoint; `run` would run {len(todo)}:')
        for u, why in todo: say(f'  {u}: {why}')
    rows, missing = {}, []
    for u, tests in sorted(units.items()):
        k, inputs = key(base, u, tests); rec = unsealed(state / 'results' / f'{u}.json'); why = valid(rec, k, tests, inputs, state)
        if why: missing.append(f'{u}: {why}')
        else: rows[u] = {'record_sha256': sha((state / 'results' / f'{u}.json').read_bytes()), 'attempt': rec['attempt'], 'seconds': rec['seconds'],
                         'tests': len(tests), 'skipped': sorted(i for i, r in rec['results'].items() if r['outcome'] == 'skip')}
    def failed(p):
        x = unsealed(p)
        return x is None or (x.get('key_inputs', {}).get('identity') == ident and x.get('status') != 'PASS')  # a damaged record counts as a failure
    failed_before = sorted({p.parent.name for p in (state / 'attempts').glob('*/*/record.json') if failed(p)})
    total = sum(map(len, units.values()))
    verdict = 'NOT QUALIFIED' if missing else 'QUALIFIED AFTER RETRY' if failed_before else 'QUALIFIED'  # a pass after a failure is not a plain pass
    rec = sealed({'schema': SCHEMA, 'kind': 'qualification', 'verdict': verdict, 'identity': ident, 'version': ver, 'base': base, 'tests': total,
                  'modules': len(units), 'tests_sha256': sha('\n'.join(sorted(t for ts in units.values() for t in ts)).encode()),
                  'passed_modules': rows, 'not_qualified': missing, 'modules_that_failed_in_an_earlier_attempt': failed_before, 'made': time.time()})
    if write: write_json(state / 'QUALIFICATION.json', rec)
    say(f'{verdict}: candidate {ver} {ident}', f'  {total} tests in {len(units)} units ({len({u.split(".")[0] for u in units})} modules); {len(rows)} units passed for exactly this candidate.')
    for m in missing: say(f'  not qualified: {m}')
    later = [m for m in failed_before if m in rows]
    if later: say(f'  failed in an earlier attempt for this candidate, passed later: {", ".join(later)}. Read their logs: flaky, or changed state?')
    if not write:
        old = unsealed(state / 'QUALIFICATION.json')
        if old is None: say('  no readable QUALIFICATION.json in the state folder')
        elif (old['verdict'], old['identity'], old['base'], old['passed_modules']) != (verdict, ident, base, rows): say('  QUALIFICATION.json says something else than the checkpoints now give; run again'); old = None
        if verify and old is None: say('NOT VERIFIED: the result record does not stand'); return 1
    return 1 if missing else 3 if failed_before else 0


def say(*lines): print('\n'.join(lines), flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0]); s = p.add_subparsers(dest='cmd', required=True)
    for n in ('run', 'status', 'verify'):
        q = s.add_parser(n); q.add_argument('--install', required=True); q.add_argument('--state', required=True)
        if n == 'run':
            q.add_argument('--jobs', type=int, default=UNITS['default_jobs'])
            q.add_argument('--timeout', type=int, default=None, help='seconds per module, instead of units.json')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'run': return cmd_run(a)
        return report(a.install, a.state, write=False, show_plan=a.cmd == 'status', verify=a.cmd == 'verify')
    except Refused as e: say(f'REFUSED: {e}'); return 2


if __name__ == '__main__': sys.exit(main())
