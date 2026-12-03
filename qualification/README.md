# Qualification runner

`qualification/qualify.py` runs the whole product suite of an installed candidate in parallel, keeps every finished unit as a
checkpoint, continues after an interruption or a failure without repeating valid work, and writes a result record that can be
checked again later. It is repository tooling: it is not part of the product ZIP and changes nothing in `studio/`. Standard
library only, local only, no network, no CI service.

The original command stays valid and is still the reference:

```
.venv\Scripts\python -B -m unittest discover -s tests
```

## Commands

Run them from the repository root, in the same kind of shell each time (see "What is reused"). `<program>` is an installed
program folder (the release ZIP unpacked and `scripts/install-windows.ps1` run in it); `<state>` is a folder of your choice
outside the program folder and outside the repository. The state folder holds checkpoints, logs and the result record; keep
one per candidate you are qualifying.

| Purpose | Command |
|---|---|
| Qualify (start or continue) | `py -3.12 -B qualification/qualify.py run --install <program> --state <state>` |
| What would run, and the verdict now | `py -3.12 -B qualification/qualify.py status --install <program> --state <state>` |
| Check a result record again | `py -3.12 -B qualification/qualify.py verify --install <program> --state <state>` |
| Tests of the runner itself (a few minutes) | `py -3.12 -B -m unittest discover -s qualification/tests` |

`run` takes `--jobs N` (default from `units.json`) and `--timeout S` (seconds per unit, instead of `units.json`). With no state
folder yet, or an empty one, `run` runs everything; nothing else is needed.

Exit codes and verdicts:

| Exit | Verdict | Meaning |
|---|---|---|
| 0 | `QUALIFIED` | Every test of the suite passed (or was skipped by the suite itself) for exactly this candidate, environment and runner, and no unit failed in an earlier attempt recorded in this state folder. |
| 3 | `QUALIFIED AFTER RETRY` | As above, but a unit failed in an earlier attempt for this candidate (or a record of an earlier attempt is damaged) and passed later. Read its logs before you rely on it: flaky test, or a changed machine state? It is never shown as a plain pass. |
| 1 | `NOT QUALIFIED` | At least one unit has no valid passing result. The output names each one and why. `verify` also gives 1, with `NOT VERIFIED`, when `QUALIFICATION.json` is missing or says something else than the checkpoints give now. |
| 2 | `REFUSED` | The program folder is not the candidate of its manifest (a file missing, changed or added), it is not installed, the state folder is in a wrong place, another run holds the state folder, a test module cannot be loaded, a test file has no tests, or `units.json` names a module or class the suite does not have. Nothing is reported as passed. |
| 130 | interrupted | Ctrl+C or Ctrl+Break. The runner ends its workers at once; the units that finished are kept, the ones that were running leave no record (an interruption is neither a pass nor a failure). The verdict of an earlier run is removed when a run starts, so it never stands beside an interrupted one. Run again to continue. |

## Release gate

The verdicts mean this for a release:

* `QUALIFIED`: every required check passed with valid evidence.
* `QUALIFIED AFTER RETRY`: every required check passes now, but an earlier failure is recorded. It is never turned into a plain
  pass, and a release is never approved on it alone: someone reviews the failure history (the logs under `attempts/`) first.
* `NOT QUALIFIED`: a required check failed or has no valid result.
* `REFUSED`: the evidence is invalid or not enough to judge.

An interrupted or incomplete run never gives a qualified result. Two things are kept apart:

* **Resume**: run again after an interruption. Valid finished units are reused and the unfinished ones run. An interruption
  writes no failure, so a resume after an interruption alone is not a retry and still ends in `QUALIFIED`.
* **Retry**: a unit that failed runs again. If it passes, the verdict is `QUALIFIED AFTER RETRY`, and the earlier failure stays
  recorded.

The failure history is kept per state folder. A fresh state folder starts a new qualification run: everything runs again,
and its `QUALIFIED` means that complete run passed. It does not prove that earlier failures elsewhere never happened. Choosing
a new state folder is not a way to turn a `QUALIFIED AFTER RETRY` into a release approval: keep the state folder of a failed
attempt, and consider every relevant earlier failure in the final release review.

## How it works

1. **The candidate.** Every file of `DISTRIBUTION_MANIFEST.json` is read and checked (bytes and SHA-256), the folder may hold
   nothing else (only bytecode caches of listed modules, and the installer's `.venv` and `node_modules`), and the identity is
   computed again with the release algorithm. Anything else refuses. Bytecode caches are used as Python uses them in the
   original command (it checks each one against its source); redirecting them changed the outcome of `test_upgrade`, which
   plants bytecode on purpose, so the runner does not.
2. **The environment.** Unknown inputs count as inputs: every file of the virtual environment and of `node_modules` (bytes),
   the Python installation the virtual environment uses (its files, without its own site-packages), the Python version, the
   Node.js executable (path and bytes) and version, Windows, every environment variable except a few that shells set per
   window or per folder (`PWD`, `OLDPWD`, `SHLVL`, `_`, `PROMPT`, `WT_SESSION`, `WT_PROFILE_ID`, `TERM_SESSION_ID`), where it
   runs (the program folder and the temporary folder), and which comics stand beside the program folder (one test opens the
   only comic there).
3. **Discovery.** The program's own Python lists every test exactly as `unittest discover -s tests` does. A module that cannot
   be loaded, a test file without tests and an empty suite refuse. The unit of work is the test module, because the suite uses
   module and class fixtures. A few long modules without module fixtures run as one unit per test class (`split_by_class` in
   `units.json`, each with the reason that was checked), so the longest unit, which bounds the time of the whole run, is
   shorter; the tests of the runner check that these modules have no module fixture.
4. **The key** of a unit is the SHA-256 of: the candidate identity, the environment, the hash of this runner (`qualify.py`,
   `worker.py`, `units.json`), the unit name, the hash of its list of test ids, and its isolation (shared, exclusive or its
   group). One changed byte anywhere in the candidate, tests included, changes every key. This is deliberate (see "What is
   reused"). When a key differs, the output names what differs, for example `environment.variables.PATHEXT`.
5. **Planning.** A unit is taken from its checkpoint only when the checkpoint is readable, its seal is intact, its key is the
   same, its status is `PASS`, it holds exactly the unit's tests, each with outcome pass, skip or expected failure, and its log
   is there with the hash the record names. Everything else runs, longest first (from the history of this state folder, else
   from `expected_seconds` in `units.json`).
6. **Running.** Each unit runs in its own process of the program's Python, with the program folder as working folder and the
   temporary folder of the original command (see "Findings"). Modules named `exclusive` in `units.json` run alone after the
   others; units of one of its `groups` never run at the same time (the units that start the product's launcher, which takes
   ports from a fixed range). All workers belong to a Windows job object, so they end when the runner ends in any way, also
   when it is killed; the runner warns when it cannot make one. A worker over its time limit is ended with the processes it
   started (`taskkill /T`; a process that left its parent's tree is ended with the job object, when the runner ends).
7. **Recording.** The worker records the outcome of every test, also of subtests and of class or module fixtures. The runner
   turns it into a record: `PASS` only when the worker ended with exit 0, wrote its outcome, ran exactly the discovered tests,
   gave each an outcome, none failed, and unittest itself reported success for that number of tests. Each attempt keeps its
   record and log under `attempts/<attempt>/<unit>/`. A `PASS` is also written as the checkpoint `results/<unit>.json`; a
   failure removes an older checkpoint of the unit. Files are written whole (temporary file, flush, rename) and sealed with the
   SHA-256 of their content.
8. **The verdict.** `QUALIFICATION.json` is written only after everything is computed again (candidate, environment, discovery,
   keys, every checkpoint and its log). It lists every unit with the SHA-256 of its checkpoint, the attempt it came from and
   the tests the suite itself skipped. `verify` computes all of it again and fails when `QUALIFICATION.json` is missing or
   says something else.

The seal finds damage and accidents, not a deliberate forgery: anyone who can write the state folder can write a matching
seal. The record is evidence for the person who ran it, not a signature.

## What is reused, and what is not

Reuse is safe only when the result is valid for the exact source, tests, fixtures, dependencies, configuration, runtime,
environment and isolation. The suite does not let us know what a module depends on:

* Several tests read the whole program folder (the English gate, the third-party inventory, the independence and
  start-and-docs checks), so they depend on every file, other tests included.
* Most tests start the product as a separate process, which loads files the test never names.

So the runner treats every unit as depending on every byte of the candidate. After any change to the candidate, all units
run again. Within one candidate, it reuses exactly what an interruption, a failure or a crash left valid. This gives up the
time a dependency map could save after a small change, in exchange for never reusing a result whose inputs were not checked.
Unknown dependencies are treated as dependencies.

Every environment variable is part of the key, so continue a run from the same kind of shell: PowerShell and Git Bash, for
example, give different values of `PATHEXT`, and the terminal of an editor sets variables of its own per window; then nothing
is reused (the output says which variables differ). The environment is computed again after the run: a test that writes into
`.venv` or `node_modules`, or a comic folder that appears beside the program during the run, makes every key differ, and the
verdict is `NOT QUALIFIED` with the name of what changed. A matching Git commit is not used
at all: the key is computed from the installed bytes and the environment.

The history of failures is the one of the state folder (see "Release gate" for what that means for a release).

## Findings that shaped it

Measured on one machine (AMD Ryzen 7 5800X3D, 8 cores, 32 GB, Windows 11, Python 3.12.10, Node.js 24); the numbers and the
drills are in the development pull request that added this folder. In short:

* **The suite runs close to the path limits of Windows.** A temporary folder of its own per module, below the state folder
  (about 60 characters longer than `%TEMP%`), made `test_approvals`, `test_feedback` and `test_creator_tools` fail. One only
  9 characters longer still made `test_wo25_studio` and `test_wo25_backup` fail: the product refuses a restore or an import
  whose paths would reach 250 characters, and the suite's own paths come within those 9 characters of it. So every worker keeps
  the temporary folder of the original command, and the program folder and the temporary folder are part of the key: the
  same bytes in another folder are another run. The same limit applies to the original command on a machine whose `%TEMP%`
  or program folder is longer than the one the suite was written on.
* **One module looks at the whole temporary folder.** `test_wo25_backup` checks that no restore folder is left in it, which a
  backup check of another module running at the same time would break. It is `exclusive`: it runs alone, after the others.
  Every other module makes its own folders with unique names.
* **The longest unit bounds the run.** Without splitting, `test_agent_parity` (about 21 minutes alone) was the whole run's
  lower bound, and more jobs did not help. Split by class, the longest unit is a class of about 12 to 17 minutes.
* **The runner is part of the key.** Changing `qualify.py`, `worker.py` or `units.json` during a run makes every result of
  that run stand for another runner, and the final check says `NOT QUALIFIED` (this happened during development).

## Limits

* The time a unit takes depends on the machine and on what else runs on it; a unit over its limit (`units.json`, default
  3600 s) fails. Raise the limit for a slow machine; never to hide a hang. A failure is recorded as a failure, never
  retried into a pass.
* Issue #9: under load, the lettering edit parity test of `test_agent_parity` failed at RESIZE because a HUMAN edit in the
  open editor must finish within 3 seconds (an agent edit within 30) and most of that time went to checking the same font
  files again for every line tried. Faces are now checked once per edit (`test_lettering_time_limit`); an edit still has
  a wall-clock limit (that also counts waiting for another edit), so a much slower or busier machine could still see it;
  the margin on the development machine is about ten times (an estimate from one measurement, not a tested limit).
* A test that fails, then passes in a later attempt, makes the verdict `QUALIFIED AFTER RETRY`, never `QUALIFIED`. A new
  state folder gives a new run of everything, not a clean history (see "Release gate").
* The runner checks the program folder before and after, not during, the run. Do not change it while a run is going.
* Running modules side by side is not the same as the original single process. Each module gets a fresh interpreter (as the
  original command never does), and modules share the machine at the same time. Rules in `units.json` cover the shared state
  that was found (the temporary folder, the launcher's port range); `doctor` checks of port 47870 in some modules only probe it
  for a moment. A new kind of shared state needs a new rule.
* A test that skips inside a subtest, or a skip raised by a class or module fixture, is recorded under a fixture or subtest id
  and fails the unit, where the original command would report a skip. The suite has no such skip now.
* The job object is Windows only; elsewhere the runner works without it.
* A module that leaves processes or files behind leaves them as the original command does; the runner does not clean the
  temporary folder.
