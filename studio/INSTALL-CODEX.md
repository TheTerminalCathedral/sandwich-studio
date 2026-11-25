# Installing and operating Sandwich Studio with Codex

For Codex (or any agent acting for the user). Follow `AGENTS.md`. Every product command below exists and was run during
qualification on Windows 11 x64. Commands run from the product folder in PowerShell.

## Supported versions

| Component | Version | How it is locked |
|---|---|---|
| Windows | 11 x64 | qualified platform |
| Python | 3.12.x 64-bit | — |
| uharfbuzz, fonttools, pillow | 0.52.0, 4.60.1, 11.3.0 | `requirements.txt` with SHA-256 hashes (`--require-hashes`) |
| Node.js | 20.9 or newer | required by sharp 0.35.5 |
| sharp, @napi-rs/canvas | 0.35.5, 0.1.100 | `package-lock.json` (`npm ci`) |

## 1. Inspect before installing

Tell the user what you will install and where: a `.venv` folder and a `node_modules` folder **inside the product
folder**, nothing else. Check prerequisites without changing anything:

```powershell
py -3.12 --version
node --version
npm --version
```

If one is missing, stop and ask the user to install it (see `INSTALL-HUMAN.md`). Do not install system software
without the user's permission.

## 2. Install

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
```

Same steps by hand:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --require-hashes -r requirements.txt
npm ci --no-audit --no-fund
```

`npm ci` may print `allow-scripts` warnings; the packages use prebuilt binaries and need no install scripts.

## 3. Check

```powershell
.venv\Scripts\python -m sandwich_studio doctor
```

`overall: READY` means every required check passed. Each check has a status: `READY`, `MISSING_PREREQUISITE`,
`OPTIONAL_FEATURE_UNAVAILABLE`, `UNSUPPORTED_PLATFORM`, `PROJECT_INVALID` or `CONFIGURATION_REQUIRED`, plus a `fix`.
The doctor is read-only: no network, no credentials, no Codex task, no paid call. Its `codex CLI` check only looks for
`codex` on PATH. `image-generation provider` is always `OPTIONAL_FEATURE_UNAVAILABLE` in this beta.

## 4. Create the user's project (outside the product folder)

```powershell
.venv\Scripts\python -m sandwich_studio init --project "..\My Comic" --id MY_COMIC --name "My comic"
.venv\Scripts\python -m sandwich_studio doctor --project "..\My Comic"
```

Ask the user where the project should live; never put it inside the product folder (`PROJECT_INSIDE_PRODUCT`).

## 5. Tell the user how to start and reopen the Studio

Do not start it yourself: its decision windows must belong to the user. Tell the user to double-click
`Start-Sandwich-Studio.cmd` in the program folder; it finds the comic next to it and opens the browser. To stop: *Close Studio*.

## Work in the project afterwards

The user presses *Connect Codex* in the Studio and pastes its message into a new conversation started **in the comic project
folder** (or the folder that directly holds it), not in the program folder. `init`
writes an `AGENTS.md` there. It names this program folder when the project is made beside it; otherwise the user tells
the new conversation where the program is. Check the start before anything else (with your own program
folder name):

```powershell
powershell -ExecutionPolicy Bypass -File "..\sandwich-studio-0.4.0-beta.1\scripts\studio.ps1" --connection SC-... status
```

Say which comic it answers (`you_are_in`). If it answers `WRONG_PROJECT`, `CONNECTION_*` or `WRONG_START_FOLDER`, stop: nothing was changed. Everything you can do is in `AGENT-ACTIONS.md`.

## Safe failure handling

- Every failure prints one line `sandwich-studio <command>: <CODE>: detail` and exits with code 2 (exceptions in
  `OPERATIONS.md`: `doctor` exits 1 when BLOCKED; `serve` prints `cannot start`). Report the code
  and the detail; `OPERATIONS.md` → *Errors* lists what each family means.
- Never delete `.venv` or `node_modules` of another installation, and never "fix" a project by editing its files.
- A half-finished install is fixed by running the installer again.

## Upgrading

Follow `UPGRADE.md` exactly: new version in its own folder, `upgrade verify-package`, installer, read-only
`upgrade preflight`, explain, **ask the HUMAN**, `upgrade snapshot`, `upgrade select`, `upgrade verify`. Never install
over an existing version, never stop the user's programs, never remove the old version, and do not copy `.venv` or
`node_modules` between folders.

A page with bold or italic text may need an explicit font renewal afterwards (`UPGRADE.md` section 4); do it only when
the HUMAN asks:

```powershell
.venv\Scripts\python -m sandwich_lettering.qualify_faces --project "..\My Comic" --page PAGE_001 --replace
```

## Using Codex itself

The Codex CLI documents `AGENTS.md` discovery (repository root down to the working directory) and a non-interactive
mode, `codex exec "<task>"`, with `--sandbox workspace-write` and `--cd <path>`. These were taken from the official
Codex documentation on 2026-11-21. **No Codex CLI was installed on the qualification machine, so none of these Codex
commands were run here.** A work order writes to the project folder, which is outside the product folder. With `--sandbox workspace-write` Codex
may therefore refuse or ask: give it the project folder as an additional writable folder in the way the Codex version you
have documents, and never switch the sandbox off for this. The simplest start is the text from *COPY CODEX TASK* in the Studio, pasted into
an interactive Codex conversation.
