# Developing Sandwich Studio

## The way of working

feature branch → local checks → review → pull request → merge to `main`

`main` is for reviewed work. Nothing is published automatically. Contributions are under Apache-2.0
(`studio/LICENSE_POLICY.md`). What GitHub enforces and what is only agreed: `docs/CI_PLAN.md`.

## Start locally

Work on a copy outside the repository, so that no environment, comic or test output ends up in it:

```powershell
git archive --format=zip --output ..\dev.zip HEAD studio
Expand-Archive ..\dev.zip ..\sandwich-dev
cd ..\sandwich-dev\studio
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
.venv\Scripts\python -m sandwich_studio init --demo --project "..\Demo Comic" --id DEMO --name "Demo comic"
```

Then double-click `Start-Sandwich-Studio.cmd` in that copy. A development copy says that it cannot be verified as a
release, because it has no `DISTRIBUTION_MANIFEST.json`; that is expected.

## Checks

| Check | Command |
|---|---|
| Repository, licences, secrets, paths, language | `py -3.12 -B tools/verify_repository.py` (stage your change first) |
| Is `studio/` still the frozen candidate? | add `--frozen 0.4.0-beta.1` (stops being true with the first product change) |
| Tests of the repository tools (a few minutes; stage your change first) | `py -3.12 -B -m unittest discover -s tools/tests` |
| Tests (about 90 minutes; in the copy) | `.venv\Scripts\python -B -m unittest discover -s tests` |
| Language of the product only | `.venv\Scripts\python -B -m unittest discover -s tests -p "test_english*.py"` |
| Build (of the commit; commit your change first) | `py -3.12 -B tools/build_release.py ..\build-1` |
| Verify a build | in the installed build: `.venv\Scripts\python -m sandwich_studio version --install .` |

The tests start local services on 127.0.0.1, mostly with the Windows confirmation window replaced by a file. They use synthetic
projects in the temp folder, and no Codex or paid service.

## Changing the product

- Keep the version the same in `studio/package.json`, `studio/package-lock.json` and
  `studio/sandwich_studio/version.py`. Any change to a file in `studio/` gives a new identity; a qualified version is
  never changed, it gets a new number.
- A change to project files must keep older projects readable, and must be tested with upgrade, interruption and rollback
  (`studio/UPGRADE.md`).
- A new file in `studio/` must be on the positive list in `tools/release_files.py`; a licence text is named in
  `tools/licence_texts.txt`.
- Test data is synthetic and says so.

## Releasing

`studio/RELEASING.md` is the procedure. Release packages are built, never committed. Publishing is a separate decision.
