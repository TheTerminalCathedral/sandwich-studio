# Information Buffet: Faster, Safe Test Qualification

Status: research notes (2026-12-02), written before the implementation in `qualification/`. Every number below is quoted from, and credited to, a named source; nothing here is a measurement of this project (those are in the development pull request that added `qualification/`, summed up in `qualification/README.md`). The sources were read on 2026-12-02; where a page could not be opened, that is said next to it.

What the experiments changed: the module stays the default unit, as recommended below, but four long modules without module fixtures run per test class, because one module alone bounded the whole run; per-worker temporary folders were dropped, because the suite runs within a few characters of the path limits of Windows; and every environment variable, not an allow-list, is part of the key. `qualification/README.md` says why.

## 0. Project context and constraints (as briefed)

- Windows-first, Python 3.12, plain stdlib `unittest`. About 394 tests in about 33 modules, roughly 90 minutes when run serially.
- Tests start real HTTP services on 127.0.0.1. Most use OS-assigned ports via `bind(0)`, but one launcher scans a fixed port range. Tests also spawn Python and Node.js subprocesses, use temp folders, and use a Windows named mutex.
- Release qualification needs three things: reproducible ZIP bytes; a candidate identity (sha256 over the sorted `path/bytes/sha256` lines of all shipped files); and proof that ALL required tests passed on that exact candidate.
- Constraints: local-first, no paid cloud, no CI service (GitHub Actions stays disabled), stdlib preferred (any new dependency needs a licence review). The process must never produce a false PASS.

Verdict scale (exactly one per item): **Applicable now** / **Worth benchmarking** / **Not applicable** / **Unsafe or incompatible with our release requirements**.

---

## A. Test sharding

**Sources**
- Bazel Test Encyclopedia, sharding protocol: https://bazel.build/reference/test-encyclopedia
- Bazel user manual (`--test_sharding_strategy`, `--runs_per_test`): https://bazel.build/docs/user-manual
- Python `unittest` `load_tests` protocol and `-k`: https://docs.python.org/3/library/unittest.html

**Key idea.** Bazel starts the test runner once per shard. It passes `TEST_TOTAL_SHARDS` and `TEST_SHARD_INDEX` (0-based), and the runner picks its own subset, for example round-robin. The runner must touch `TEST_SHARD_STATUS_FILE` to confirm it understood the protocol. Otherwise Bazel fails the sharded test, which guards against every shard silently running everything or nothing.

**Applicability.** A small stdlib runner can reproduce this. Enumerate test IDs with `unittest.TestLoader().discover()`, flatten the suites, sort them deterministically, and assign them to N shards. The useful part to copy is the acknowledgement: each shard writes a manifest listing exactly which test IDs it ran. The union of the shard manifests must then equal the full required set, with no duplicates and nothing missing. Splitting by module (file) is safer than splitting by test method here, because `setUpModule`/`setUpClass` fixtures and the named mutex are module- or class-scoped.

**Limitations.** Static round-robin ignores how long each test takes, so one slow module (for example a Node subprocess suite) can dominate wall time. Sharding by itself saves no time unless the shards run in parallel (see B). A shard that crashes before writing its manifest must count as a failure, never as "no tests".

**Verdict: Applicable now** (as module-level partitioning plus a mandatory per-shard manifest of executed test IDs).

## B. Parallel execution

**Sources**
- pytest-xdist distribution modes (`load`, `loadscope`, `loadfile`, `loadgroup`, `worksteal`): https://pytest-xdist.readthedocs.io/en/stable/distribution.html
- CPython regrtest command line (`-j/--multiprocess`, `--timeout`): https://raw.githubusercontent.com/python/cpython/main/Lib/test/libregrtest/cmdline.py and https://docs.python.org/3/library/test.html
- Python `concurrent.futures` / `subprocess`: https://docs.python.org/3/library/concurrent.futures.html , https://docs.python.org/3/library/subprocess.html

**Key idea.** Run independent work units in separate worker processes. xdist documents several grouping policies. `loadfile` keeps all tests from one file on one worker. `loadscope` keeps module functions together and class methods together. `loadgroup` co-locates tests that share an `xdist_group` mark. `worksteal` starts with an even split and then lets idle workers take queued tests from busy ones. CPython's regrtest `-j N` runs N test files at once, each in its own child process, and `--timeout` dumps a traceback and exits when a test overruns.

**Applicability.** The stdlib equivalent of "loadfile + worksteal" is a parent process that keeps a queue of test modules and starts `python -m unittest <module>` as a fresh subprocess for each one. It caps concurrency at `-j` and pulls the next module whenever a slot frees. That needs no new dependency. Running each module in its own process mirrors regrtest's isolation and prevents in-process global state from leaking between modules. Resources that cannot be shared need an explicit lock: the fixed-range port launcher and the named mutex (see I).

**Limitations.** Parallelism exposes hidden coupling such as fixed ports, a shared temp path, a global mutex name, or shared files in the repo. Many concurrent Node and Python subprocesses can saturate CPU, RAM or antivirus scanning on Windows, so the speedup must be measured, not assumed. pytest-xdist itself would mean moving from `unittest` to pytest, which adds a dependency and a runner change.

**Verdict: Worth benchmarking** (stdlib process-per-module pool; adopting pytest-xdist itself is **Not applicable** under the no-new-dependency preference).

## C. Dependency graphs and staged execution

**Sources**
- Bazel action graph and declared inputs (remote caching overview): https://bazel.build/remote/caching
- Nx task inputs and project graph: https://nx.dev/reference/inputs
- Gradle build cache: inputs and task cacheability: https://docs.gradle.org/current/userguide/build_cache.html

**Key idea.** Model the work as a DAG of tasks with declared inputs and outputs: build the ZIP, compute the candidate identity, run the test stages, then combine the results. A downstream task runs only when its upstream tasks succeeded, and its key derives from its inputs. Bazel says "Required inputs and expected outputs are declared explicitly for each action."

**Applicability.** The qualification pipeline is already naturally staged. Stage 0: build the ZIP deterministically and compute the candidate identity. Stage 1: fast smoke modules, so the run fails early on obvious breakage. Stage 2: the full parallel pool. Stage 3: serial-only modules (the mutex and fixed-port launcher tests). Stage 4: the aggregator. A static table in a Python file is enough; a general graph engine is not needed. Fail-fast staging shortens the time to the first red, not the time to a full green.

**Limitations.** The ~33 modules have no real build-dependency structure between them. The graph lives mainly at pipeline level, not test level. A wrong "depends on" edge can skip a stage, so the aggregator must check that every required stage reported in (see L).

**Verdict: Applicable now** (pipeline-level staging with a hard-coded stage table; per-test DAGs are not needed).

## D. Checkpointing

**Sources**
- Python `os.replace` (atomic rename on the same filesystem): https://docs.python.org/3/library/os.html#os.replace
- Python `unittest.TestResult` hooks (`addSuccess`, `addFailure`, `addDuration`, `collectedDurations`, new in 3.12): https://docs.python.org/3/library/unittest.html
- pytest cache plugin (persistent per-run state in `.pytest_cache`): https://docs.pytest.org/en/stable/how-to/cache.html

**Key idea.** Persist each finished work unit's result as soon as it completes, so a crash or reboot loses at most the unit that was running. Write each record to a temp file and then `os.replace` it into place, so a reader never sees a half-written record.

**Applicability.** One JSON record per finished module, stored under a directory named after the candidate identity, for example `runs/<candidate_id>/<run_key>/<module>.json`. Each record holds the module's test IDs, outcomes, durations, exit code, and the full cache key from F. A custom `TestResult` subclass (stdlib) can capture per-test outcomes and durations; `addDuration` exists from Python 3.12.

**Limitations.** A checkpoint is only as trustworthy as its key. A record written for another candidate, interpreter or environment must never be read as current (see F/G). Keep partial logs from the interrupted module for diagnosis, but never treat them as a result.

**Verdict: Applicable now.**

## E. Resuming interrupted or partially failed runs

**Sources**
- pytest `--lf`, `--ff`, `--sw` (stepwise), `--lfnf`: https://docs.pytest.org/en/stable/how-to/cache.html
- CPython regrtest `-w/--rerun` and `--fail-rerun`: https://raw.githubusercontent.com/python/cpython/main/Lib/test/libregrtest/cmdline.py
- Bazel `--cache_test_results` (`auto` reruns failed tests and changed tests): https://bazel.build/docs/user-manual

**Key idea.** pytest `--lf` reruns only the previous failures, `--ff` runs failures first and then everything, and `--sw` resumes from the last failure. In Bazel's default `auto` mode, a failed test always reruns, while unchanged passed tests can come from cache. Note `--lfnf`: when there are no known failures, `none` "runs nothing and exits successfully". That convenience is a false-green trap for release qualification.

**Applicability.** For a resume, compute the full required set and subtract the modules that already have a valid checkpoint under the same full cache key (F). Run the rest, which covers both the unfinished modules and the failed ones. A failed module must be rerun in full, as a whole module, not reduced to its single failing method, so `setUpModule`/class fixtures behave as in a full run. An `--lf`-style "only failures" mode is fine as a developer convenience. It never counts as qualification by itself, because the passing results it relies on have to be valid separately.

**Limitations.** A rerun that turns a FAIL into a PASS is evidence of flakiness, not evidence of correctness (see J). The record must keep both attempts.

**Verdict: Applicable now** (resume = "required set minus valid checkpoints", never "only last failures").

## F. Content-addressed result caching

**Sources**
- Go `go test` result cache rules: https://pkg.go.dev/cmd/go#hdr-Test_packages
- Bazel remote caching (action key, `--action_env`, untracked tools, concurrent-change hazard): https://bazel.build/remote/caching
- Nx computation hash: https://nx.dev/reference/inputs
- Turborepo task hashing: https://turborepo.dev/docs/crafting-your-repository/caching

**Key idea.** The result is stored under a hash of everything that can affect it. Go requires "the same test binary" and flags drawn only from a restricted cacheable set, and says tests "that open files within the package's module or that consult environment variables only match future runs in which the files and environment variables are unchanged". Any other flag makes the run uncacheable, and `-count=1` is "the idiomatic way to disable test caching". Bazel's action includes the command line, the declared inputs, and the environment variables passed explicitly ("Only environment variables explicitly whitelisted via `--action_env` are included"). It warns that "Bazel currently does not track tools outside a workspace", so two machines with different compilers can wrongly share a cache hit. Nx hashes source files, env vars, runtime values and command-line arguments, so the same task with an extra flag gets a different hash.

**Why "same git commit" is not enough.** A commit hash does not capture any of the following:
- Uncommitted or ignored files, including generated files and local fixtures.
- The interpreter build (3.12.x patch level, Windows build), the Node.js version, and installed packages.
- Environment variables (PATH, PYTHON*, NODE_OPTIONS, proxy variables, locale, TZ).
- Runner flags, test selection, and isolation conditions (parallel or serial, which resources were shared).
- External tools invoked by tests. Bazel's own docs admit it does not track tools outside the workspace, which is exactly the false-hit risk.

Go invalidates on env vars and files the test actually consulted for the same reason.

**Recommended cache key for this project.** sha256 over a canonical, sorted JSON document containing:
1. `candidate_id`: the existing sha256 over the shipped files (product bytes).
2. `tests_digest`: the same path/bytes/sha256 scheme over all test code, fixtures, test data, helper scripts, and runner/aggregator code (the whole `tests/` tree and any test-only directories, not only `test_*.py`).
3. `config_digest`: run configuration, required-test manifest, flags, `-j`, and stage table.
4. `runtime`: `sys.version`, `sys.executable` file hash, `platform.platform()`, `node --version` plus the hash of the node executable, and the versions of any vendored packages.
5. `env`: an allow-listed set of env vars with their values. Any variable the code reads that is not on the list makes the result non-cacheable.
6. `isolation`: process-per-module yes/no, the serial-lane membership, and the port strategy.
7. `schema_version` of the record format.

Store only results whose outcome is a clean, unflaky PASS (see J), together with the full key document, not just the hash, so a reader can audit it.

**Limitations.** Real HTTP servers, subprocesses and OS state (antivirus, firewall, free ports) are not fully captured by any key. Bazel's answer is the `external` tag, which disables caching. Hashing the whole tests tree means any test edit invalidates everything. That is coarse but safe. Bazel also warns that inputs modified during a run can poison the cache, so recompute the digests at the end of the run and discard the run if they changed.

**Verdict: Worth benchmarking** (implementation is stdlib-only and straightforward; the benefit depends on how often the inputs stay unchanged between qualification attempts).

## G. Safe reuse of unchanged results

**Sources**
- Bazel `--cache_test_results` (`auto`/`yes`/`no`) and the `external` tag: https://bazel.build/docs/user-manual , https://bazel.build/reference/test-encyclopedia
- Go test cache, non-cacheable flags and `-count=1`: https://pkg.go.dev/cmd/go#hdr-Test_packages
- Gradle build cache, non-cacheable conditions (`@DisableCachingByDefault`, `outputs.cacheIf`): https://docs.gradle.org/current/userguide/build_cache.html

**Key idea.** In `auto` mode Bazel reuses a passed result unless the test or its dependencies changed, the test is tagged `external`, multiple runs were requested, or the test failed. Mature tools default to not caching failures. They provide an explicit opt-out (`external`, `-count=1`, `--cache_test_results=no`) and treat any unrecognised flag as "do not cache".

**Applicability.** Reuse is safe only when ALL of the following hold:
- The full key (F) matches byte for byte.
- The stored record is a clean PASS with no rerun and no flaky label.
- The module is not marked `external` or uncacheable. Modules that probe real networking beyond loopback, or depend on wall clock, OS services or the named mutex, would be good candidates for that mark.
- The record was produced by the official runner, not a developer ad-hoc command.

For the final release gate, the conservative rule is: reuse may speed up iteration, but the gate requires that the qualification run on the exact candidate executed every required test. Alternatively, allow reuse only when the key also binds the same machine and runtime, and the release report lists every reused record explicitly. Which policy to choose is a project decision. The first rules out stale-environment false greens by construction.

**Limitations.** Every reuse transfers trust from a past run. If the key misses an input (the "untracked tool" problem), reuse produces a false PASS. The more of the suite touches OS state, the less there is to reuse.

**Verdict: Worth benchmarking** for development iterations. For the final release gate, **Unsafe or incompatible with our release requirements** unless the key is complete and every reuse is reported. Default to a full fresh run for release.

## H. Selective reruns from changed files (test impact analysis)

**Sources**
- pytest-testmon, coverage-based selection: https://testmon.org/blog/determining-affected-tests/
- coverage.py dynamic contexts (`dynamic_context = test_function`): https://coverage.readthedocs.io/en/latest/contexts.html
- Microsoft Azure DevOps Test Impact Analysis: https://learn.microsoft.com/en-us/azure/devops/pipelines/test/test-impact-analysis
- Meta, Predictive Test Selection: https://engineering.fb.com/2018/11/21/developer-tools/predictive-test-selection/ (paper: https://arxiv.org/abs/1810.05286)

**Key idea.** Record which code each test executes, and after a change rerun only the tests whose executed code changed. testmon stores checksums of the code blocks each test executes via coverage.py, and its reliability is bounded by coverage.py's own limits. Microsoft TIA always includes the impacted tests, previously failing tests and newly added tests. It "falls back to running all tests" for changes it cannot reason about, such as HTML/CSS files, and recommends a periodic full run. It also suggests validating TIA by running the selected tests and then all tests and comparing. Meta's blog reports that its ML-based selector catches "more than 99.9%" of regressions while running about a third of the transitively dependent tests. By that measure it is admittedly not complete.

**Applicability.** This project's tests drive behaviour across process boundaries: HTTP servers, Python and Node subprocesses, served static files, and the ZIP. In-process coverage misses code run in subprocesses unless subprocess measurement is set up, misses Node code entirely, and misses data files. A coarse, conservative manual map (module X depends on paths P*) with a fall-back to "run everything" for unmapped changes is possible with the stdlib. It is useful only as a developer fast-feedback loop.

**Limitations.** Selection is lossy by design. The Meta numbers state that a small fraction of regressions is missed. That is acceptable for pre-merge feedback but conflicts with "ALL required tests passed on that exact candidate". coverage.py is a new dependency and needs a licence review.

**Verdict: Unsafe or incompatible with our release requirements** as a qualification mechanism. As a developer-only pre-check with a run-all fall-back: **Worth benchmarking**.

## I. Test isolation and shared-state interference

**Sources**
- Bazel Test Encyclopedia (private `TEST_TMPDIR`, no fixed exclusive paths, unique paths if `/tmp` is unavoidable, hermeticity definition): https://bazel.build/reference/test-encyclopedia
- CPython regrtest `--fail-env-changed` ("if a test file alters the environment, mark the test as failed") and process-per-file `-j`: https://raw.githubusercontent.com/python/cpython/main/Lib/test/libregrtest/cmdline.py
- Windows `CreateMutexW` (named objects, `Local\` vs `Global\` namespaces): https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createmutexw
- Windows `SO_EXCLUSIVEADDRUSE` / `SO_REUSEADDR` semantics: https://learn.microsoft.com/en-us/windows/win32/winsock/using-so-reuseaddr-and-so-exclusiveaddruse

**Key idea.** Bazel defines hermeticity as an outcome that depends only on declared inputs and resources the runner keeps constant. Tests must not assume a constant path is reserved for their exclusive use. regrtest goes further: it detects tests that leave the environment changed (env vars, files, threads and so on) and can turn that into a failure.

**Applicability. Concrete hazards and stdlib fixes:**
- *Ports*: `bind(0)` is parallel-safe. The fixed-range scanning launcher is a time-of-check/time-of-use race under parallelism, and on Windows its socket-reuse options decide whether two processes can collide (see the Microsoft page). Either make it accept an injected port or `bind(0)`, or put its modules in a serial lane.
- *Named mutex*: one name system-wide (or per session in `Local\`) means parallel tests contend. Either give each test run a unique mutex name via an env var such as `<prefix>-<run_id>-<worker>`, or put mutex tests in the serial lane.
- *Temp folders*: one `tempfile.mkdtemp()` per test or worker, passed to subprocesses. Never a fixed path, never a repo-relative scratch folder.
- *Subprocess leaks*: every spawned server or Node process must be killed and waited on in `addCleanup`. A worker should fail if it still has child processes left when its module finishes. This is a regrtest-style "env changed" check, done with stdlib only where feasible.
- *Order dependence*: running each module in a fresh process removes inter-module leakage. Within a module, an occasional randomized order (regrtest `--randomize`/`--randseed`) exposes hidden coupling. stdlib `unittest` has no shuffle flag, but a custom loader can shuffle with a recorded seed.

**Limitations.** Windows antivirus and file locks (open handles blocking delete) cause interference that no test-level isolation fully removes. Serial lanes trade speed for safety.

**Verdict: Applicable now** (fix the fixed-port launcher and the mutex name, or lane them serially, before any parallel benchmark).

## J. Flaky-test identification and reproducible failure investigation

**Sources**
- Google Testing Blog, "Flaky Tests at Google and How We Mitigate Them" (2016): https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html
- Bazel `--flaky_test_attempts`, `--runs_per_test`, `--runs_per_test_detects_flakes`: https://bazel.build/docs/user-manual
- pytest-rerunfailures: https://github.com/pytest-dev/pytest-rerunfailures
- CPython regrtest `-w/--rerun` and `--fail-rerun`: https://raw.githubusercontent.com/python/cpython/main/Lib/test/libregrtest/cmdline.py
- Luo et al., "An Empirical Analysis of Flaky Tests" (FSE 2014): https://dl.acm.org/doi/10.1145/2635868.2635920 (the page refused automated reading; cited from the bibliographic record only)

**Key idea.** A flaky test shows both a pass and a fail on the same code. The Google post describes flakiness as a standing cost at its scale (its exact figures could not be re-read when these notes were checked, so none is quoted). Mature tools keep **FLAKY** separate from **PASSED**:
- Bazel reports a test that "initially fails but eventually succeeds" as `FLAKY` in the summary, but counts it as passed for the exit code. That is a deliberate tradeoff and a false-green risk if only the exit code is read.
- pytest-rerunfailures marks each retry as `R` and lists them under "rerun test summary info". A test that eventually passes is treated as passed.
- CPython regrtest `-w` reruns failures in verbose mode, and `--fail-rerun` exists precisely so that "if a test failed and then passed when re-run, mark the tests as failed".
- Google staff comments on the post say the rerun mechanism is used only for tests marked flaky or on explicit request.

**Applicability.** Automatic retry-until-pass can turn a real intermittent bug (a race in the server, a port collision, a subprocess start-up race) into a green. Rule for this project: the aggregator records every attempt, and any test with a failed attempt gets the outcome `FLAKY`, which **does not satisfy the release gate**. This matches regrtest `--fail-rerun`. Reproduction aids, all stdlib:
- Log the shuffle seed, worker ID, assigned ports, mutex name, temp dir, env-key document, and the start/stop times of each module.
- Provide a "repeat N times" mode (as with Bazel `--runs_per_test`) to measure flakiness out of band.
- Use `faulthandler.dump_traceback_later` as a per-test watchdog (regrtest's `--timeout` uses the same idea).
- Run `--durations` (3.12+) to spot slow, timing-sensitive tests.

Luo et al. classify common root causes (asynchronous waits, concurrency, test-order dependency, among others). These map directly onto the HTTP, subprocess and port patterns here.

**Limitations.** Quarantining flaky tests removes coverage. A quarantined required test means the gate cannot pass until it is fixed or formally re-scoped (see L).

**Verdict: Applicable now** (record all attempts; FLAKY is never PASS). Automatic retry that turns a FAIL into a PASS is **Unsafe or incompatible with our release requirements**.

## K. Resource-aware scheduling and bottleneck detection

**Sources**
- Bazel test `size`/`timeout` (short 60 s, moderate 300 s, long 900 s, eternal 3600 s; size also sets the assumed RAM and other resources when running locally): https://bazel.build/reference/test-encyclopedia
- Python `unittest --durations` and `TestResult.collectedDurations` (3.12): https://docs.python.org/3/library/unittest.html
- pytest-xdist `worksteal` (idle workers take tests from busy queues): https://pytest-xdist.readthedocs.io/en/stable/distribution.html
- CPython regrtest `-o/--slowest`: https://raw.githubusercontent.com/python/cpython/main/Lib/test/libregrtest/cmdline.py

**Key idea.** Schedule using known costs. Bazel attaches a size and timeout to each test and uses size to budget local resources. Duration data allows longest-processing-time-first ordering: start the slowest modules first, then fill the gaps with short ones, which reduces the tail where one long module runs alone.

**Applicability.** Capture per-module and per-test durations from each serial run (`--durations 0` or a `TestResult.addDuration` override) into a simple JSON history. Order the parallel queue by descending historical duration. Tag modules with a resource class such as `serial` (mutex/fixed port), `heavy` (spawns Node) or `light`, and cap how many `heavy` modules run at once, separately from `-j`. To find bottlenecks, compare each module's wall time in parallel against its serial time. A large inflation points to CPU, disk or antivirus contention, or to lock waits.

**Limitations.** Duration history goes stale. Use it only to order work, never to decide what to skip. Wall-time measurements on a machine running other baselines are noisy.

**Verdict: Applicable now** for duration capture and longest-first ordering. **Worth benchmarking** for the resource-class caps.

## L. Release qualification: combining results without weakening coverage

**Sources**
- Bazel sharding acknowledgement (`TEST_SHARD_STATUS_FILE`) and the rule that a runner must not report a pass after signalling the test: https://bazel.build/reference/test-encyclopedia
- Bazel FLAKY reporting vs exit code: https://bazel.build/docs/user-manual
- Microsoft TIA guidance: validate selection by running all tests and comparing; schedule periodic full runs: https://learn.microsoft.com/en-us/azure/devops/pipelines/test/test-impact-analysis
- Google, "Taming Google-Scale Continuous Testing" (Memon et al., ICSE 2017): https://research.google/pubs/taming-google-scale-continuous-testing/

**Key idea.** Shards, stages, resumes and cached records can be combined only through a strict aggregator that proves completeness and consistency. "No failures seen" is not the same as "all required tests passed".

**Applicability. Aggregator rules (stdlib, fail-closed):**
1. **Required set**: a checked-in manifest of required test IDs, plus a second enumeration via `TestLoader.discover()` on the candidate. A mismatch fails the gate, so tests cannot silently disappear and new tests cannot silently be left out.
2. **Single candidate**: every record must carry the same `candidate_id`, `tests_digest`, `config_digest`, `runtime` and `env` documents as the gate's own fresh computation. One mismatch fails the gate.
3. **Completeness**: each required ID appears exactly once with outcome `PASS`. Missing, duplicated, `SKIP` (unless pre-declared as allowed with a reason), `ERROR`, `FAIL`, `FLAKY`, or "unexpected success" all fail the gate.
4. **Process evidence**: each worker's exit code must agree with its record. A crashed worker, or a missing per-shard manifest, fails the gate (as in Bazel's shard-status file).
5. **Tamper resistance**: the final report lists every record file with its sha256 and the hash of the whole report, bound to `candidate_id`. Re-verifying the ZIP bytes after the tests finish confirms the candidate was not rebuilt mid-run.
6. **Reuse disclosure**: if any record came from a cache (G), the report says so per module. Under the conservative policy, the release gate rejects such records entirely.

**Limitations.** More machinery means more code that can itself be wrong. The aggregator needs its own negative tests: missing module, duplicate ID, flaky attempt, mismatched digest, crashed worker. Each must produce FAIL.

**Verdict: Applicable now.**

---

## Additional items considered

| Item | URL | Verdict | Why |
|---|---|---|---|
| Gradle Test Distribution / Develocity | https://docs.develocity.ai/test-distribution/ | Not applicable | Commercial, remote agents, JVM/Gradle-specific. |
| Bazel or Buck2 as the build/test system | https://bazel.build/ , https://buck2.build/ | Not applicable | Large migration, new toolchain, Windows plus Node plus real-network tests are hard to make hermetic. Copy the ideas, not the tool. |
| Nx / Turborepo remote cache | https://nx.dev/reference/inputs , https://turborepo.dev/docs/crafting-your-repository/caching | Not applicable (tool); idea reused in F | JS monorepo tooling plus new dependencies; remote cache conflicts with local-first. |
| Gradle `Test` `maxParallelForks` / `forkEvery` | https://docs.gradle.org/current/dsl/org.gradle.api.tasks.testing.Test.html | Not applicable (tool); idea reused in B/I | Fork-per-N-tests isolation is the same idea as process-per-module. |
| ML predictive test selection (Meta) | https://arxiv.org/abs/1810.05286 | Unsafe or incompatible with our release requirements | Deliberately lossy; needs large history; the gate needs ALL tests. |

---

## Synthesis

**Simplest combination likely to help, ranked (all stdlib, local, no CI):**
1. **Strict fail-closed aggregator + candidate-bound result records (L, D).** This is the precondition for everything else. Required-ID manifest, exactly-once PASS, the digest document from F embedded in every record, and FLAKY counted as not-pass. It protects against false PASS even before any speedup.
2. **Isolation fixes (I).** Inject or `bind(0)` the launcher port, use a unique per-run/per-worker mutex name, give each worker its own temp dir, and check for leaked child processes. Without these, parallelism risks new flakiness.
3. **Process-per-module parallel pool with a serial lane (A + B + K).** Longest-first ordering from `--durations` history, per-worker manifests, and a cap on "heavy" (Node) modules. The measured effect is in the development pull request.
4. **Checkpoint/resume (D + E).** Resume = required set minus valid same-key checkpoints. Failed modules are rerun whole and keep every attempt.
5. **Content-addressed reuse for development iterations only (F + G).** Full key: candidate_id + tests digest + config + runtime (Python and Node executables) + allow-listed env + isolation. The release gate defaults to a full fresh run.

**Reject (for release qualification):**
- Retry-until-pass that reports PASS (pytest-rerunfailures default reporting, Bazel `--flaky_test_attempts` exit code). Use regrtest `--fail-rerun` semantics instead.
- Test impact analysis and predictive selection as gate inputs (testmon, Azure TIA, Meta PTS). Developer feedback only, always with a run-all fall-back.
- Keying reuse on "same git commit". It misses uncommitted files, interpreter/Node versions, env vars, flags and isolation conditions, the same gaps Go and Bazel document.
- `--lfnf=none`-style "nothing known failing, so exit success" behaviour.
- Migrating to Bazel, Buck2, Nx, Turborepo, Gradle, or a remote or paid cache.
