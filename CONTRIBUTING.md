# Developing Sandwich Studio

## The way of working

feature branch → local checks → independent review → the owner's approval → merge commit to `main`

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
| Full qualification, parallel and resumable (measured about 23 minutes with the default 6 jobs on 8 cores, longer when other programs load the machine; from the repository, state folder outside it) | `py -3.12 -B qualification/qualify.py run --install <copy> --state <folder>`; details: `qualification/README.md` |
| Tests of the qualification runner (about 2 minutes) | `py -3.12 -B -m unittest discover -s qualification/tests` |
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

## From an issue to a merged change

1. **Triage**: the owner reads each new issue; the forms add `bug` or `enhancement`. Other labels, such as `needs-triage`
   or `pilot`, are used only after a separate decision creates them.
   Can it be reproduced? Most issues come from Layer 2 (Codex) under a creator's one-time feedback permission: it checks
   for duplicates, cleans the report, runs `feedback check` and submits it with the creator's own GitHub sign-in, without
   asking the creator about each one ([Codex feedback](docs/feedback/CODEX-FEEDBACK.md)). The browser forms remain
   available for people who submit their own feedback.
2. **Branch**: `fix/<issue number>-<short-name>` or `feat/<issue number>-<short-name>`, from `main`.
3. **Test first**: a regression test that fails before the change.
4. **Pull request** with `Refs #<issue number>` (not *Fixes*, so the issue is not closed by the merge alone), and the checks
   of the template.
5. **Review**: an independent read of the exact commit.
6. **Decision**: the owner approves, then the change is merged with a merge commit. Nobody else, and no automation.
7. **Close** the issue when the change is in a release that was tried, with a link to that release.

A change to `studio/` always means a new version number, built and frozen in the order of `docs/MAINTENANCE.md`.
This repository is public: write issues, pull requests, and release notes accordingly.

Commits made locally use the owner's GitHub noreply address. A merge commit that GitHub makes carries the address of
the owner's account as its author; the owner has accepted this, and history is not rewritten for it.

## Four places, kept apart

| Place | Holds | Never |
|---|---|---|
| installed program, `sandwich-studio-<version>\` | one release, unchanged | edited, or used for development |
| comic folders, beside the program, with `Sandwich backups\` and `Sandwich handoffs\` beside them | the creator's work, its backups and its handoff packages (a backup holds the whole comic) | in a repository or a release, or opened by a development copy |
| `Sandwich feedback\`, beside the comics | drafts and test notes | in a repository |
| this repository | source, documents, tools | a comic, a backup or handoff package, a log, test notes, a release ZIP |

## Security problems

Do not describe a security vulnerability in a public issue. Use GitHub's private vulnerability reporting on the repository's
**Security** tab if enabled, or contact the repository owner privately through an existing channel.

## Releasing

`studio/RELEASING.md` is the procedure. Release packages are built, never committed. Publishing is a separate decision.
