# Installing and operating Sandwich Studio with Codex

For Codex (or any agent acting for the user). Follow `AGENTS.md`. Every product command below exists. The steps of this
version were tested only automatically on Windows 11 x64, with simulated people and a stand-in for Codex, not with a real
Codex. Commands run in PowerShell from the program folder (also called the product folder), unless a step says the home
folder.

For product feedback, follow rule 13 in `AGENTS.md`: ask the creator once whether you may report problems and missing
features as public GitHub issues; after their yes, the permission is kept in `Sandwich feedback\FEEDBACK-PERMISSION.txt`
and you report without asking again, after `feedback check`; a recorded `OFF` means: do not ask again. This guide gives you no network access and no GitHub sign-in:
the creator's own `gh` sign-in does, outside the Studio. The comic and the program stay unchanged.

## Supported versions

| Component | Version | How it is locked |
|---|---|---|
| Windows | 11 x64 | qualified platform |
| Python | 3.12.x 64-bit | — |
| uharfbuzz, fonttools, pillow | 0.52.0, 4.60.1, 11.3.0 | `requirements.txt` with SHA-256 hashes (`--require-hashes`) |
| Node.js | 20.9 or newer | required by sharp 0.35.5 |
| sharp, @napi-rs/canvas | 0.35.5, 0.1.100 | `package-lock.json` (`npm ci`) |

## 0. Where you are started

The person starts you **in the home folder**: the folder that will hold the program folder (`sandwich-studio-<version>`)
and their comics. Your normal sandbox covers the home folder, the program and the comics in it. Keep it; never ask for
full access or administrator rights. If a step needs a permission you do not have, stop and tell the person the one
command to run themselves.

**The release files** are published at <https://github.com/TheTerminalCathedral/sandwich-studio/releases> and need no
GitHub login: the release ZIP, `SHA256SUMS.txt`, and release notes with the ZIP's SHA-256 and the product identity. Take
them only from a published release there, never from a branch or a *Source code* archive. If your sandbox cannot reach
GitHub, give the person the two file links and wait. Never ask for their GitHub login or a token.

**Already installed?** If the home folder already holds a `sandwich-studio-<version>` folder or `ACTIVE_STUDIO.json`, this
is an upgrade, not an installation: change nothing, tell the person, and follow `UPGRADE.md`.

**Installing is not authorization.** It gives you no access to any comic and no right to decide anything. Only the
message from *Connect Codex*, pasted by the person, connects you to one comic.

## 1. Inspect before installing

Tell the user what you will install and where: a `.venv` folder and a `node_modules` folder **inside the program
folder**, nothing else. Check prerequisites without changing anything:

```powershell
py -3.12 --version
node --version
npm --version
```

If one is missing, stop and ask the user to install it (see `INSTALL-HUMAN.md`). Do not install system software
without the user's permission.

Check the download before you unpack it, in the home folder:

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\sandwich-studio-<version>.zip
```

It must equal the line in `SHA256SUMS.txt` and the number in the release notes. Tell the person that this proves the
download is complete, not who made it. Then, only if no `sandwich-studio-<version>` folder exists yet:

```powershell
Expand-Archive -LiteralPath .\sandwich-studio-<version>.zip -DestinationPath .
```

From the new program folder, before anything is installed:

```powershell
py -3.12 -B -m sandwich_studio upgrade verify-package --package . --expect-identity <identity from the release notes>
```

It must say `"verified": true`.

## 2. Install

From the program folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
```

It downloads the locked packages once from PyPI and npm. If your sandbox blocks the network, ask the person to run
that one line themselves. Same steps by hand:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --require-hashes -r requirements.txt
npm ci --no-audit --no-fund
```

`npm ci` may print `allow-scripts` warnings; the packages use prebuilt binaries and need no install scripts.

## 3. Check

```powershell
.venv\Scripts\python -m sandwich_studio version --install .
.venv\Scripts\python -m sandwich_studio doctor
```

`version` must say `"verified": true` and the identity from the release notes. `overall: READY` means every required
check passed. Each check has a status: `READY`, `MISSING_PREREQUISITE`, `OPTIONAL_FEATURE_UNAVAILABLE`,
`UNSUPPORTED_PLATFORM`, `PROJECT_INVALID` or `CONFIGURATION_REQUIRED`, plus a `fix`. The doctor changes nothing you keep: no network, no
credentials, no Codex task, no paid call. It writes one test file in the system temp folder and, with `--project` and only
when the comic's `cache\` folder exists, one test file there; it removes both at once and never creates `cache\` or any other
folder. Its `codex CLI` check only looks for `codex` on PATH. `image-generation provider` is always
`OPTIONAL_FEATURE_UNAVAILABLE` in this beta.

## 4. Start the Studio once

From the home folder:

```powershell
Start-Process -FilePath ".\sandwich-studio-<version>\Start-Sandwich-Studio.cmd"
```

The person's browser shows the first page: **Create a new comic** or **Continue an existing comic**. The person chooses;
you do not choose for them, and you do not create a comic yourself. After this, the person starts the Studio by
double-clicking `Start-Sandwich-Studio.cmd`. To stop: *Close Studio*.

## 5. Connect to the comic

When the comic is open, the person presses *Connect Codex* and pastes its message into **this same conversation**. Read
the files it names. Check the start before anything else, from the comic's folder, with the program folder from the
message:

```powershell
powershell -ExecutionPolicy Bypass -File "..\<program folder>\scripts\studio.ps1" --connection SC-... status
```

Say which comic it answers (`you_are_in`). If it answers `WRONG_PROJECT`, `CONNECTION_*` or `WRONG_START_FOLDER`, stop:
nothing was changed. Everything you can do is in `AGENT-ACTIONS.md`.

A later conversation gets the same kind of message: from *Connect Codex*, or from *Continue with new AI chats*, which
gives the comic's current connection code. Start such a conversation in the home folder or in the comic's folder, not in
the program folder. A comic made with `init` has an `AGENTS.md`; it names the program folder when the comic was made
beside it.

## Create a comic on the command line (only when the person asks)

```powershell
.venv\Scripts\python -m sandwich_studio init --project "..\My Comic" --id MY_COMIC --name "My comic"
.venv\Scripts\python -m sandwich_studio doctor --project "..\My Comic"
```

Ask the user where the comic should live; never put it inside the program folder (`PROJECT_INSIDE_PRODUCT`).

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
