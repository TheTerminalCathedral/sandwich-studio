# Sandwich Studio

**Create comics with AI. Keep humans in charge.**

Sandwich Studio is a local workspace on your Windows PC for making your own comic with AI help. You make the creative
decisions; **Codex** (OpenAI's coding agent, running on your PC) does the technical work in the Studio; a normal **AI chat**
helps you think and plan. Your comic lives in its own folder and outlives every AI conversation.

> **Private beta.** Released privately: **0.4.0-beta.1** (a pre-release for invited testers). In development:
> **0.5.0-beta.1** (a laboratory candidate in development; not released). There is **no public download**; public distribution has not been approved.

## Install with Codex

You need Windows 11 (64-bit), Python 3.12, Node.js 20.9 or newer, about 2 GB of disk space, and Codex. Codex is a separate
service with its own account, terms and possible cost.

1. Make an empty folder for Sandwich Studio, for example `Documents\Sandwich Studio`. This is your home folder: the
   program and your comics go into it.
2. **Private beta:** download the release ZIP and `SHA256SUMS.txt` from the release page with your own GitHub access, and
   put them in that folder. (A public release would let Codex find them; there is none yet.)
3. Start Codex **in that folder**, with its normal permissions, and paste this:

```text
Install Sandwich Studio for me in this folder and start it. Rules: work only in this folder; keep your normal sandbox; never ask for full access or administrator rights; never run anything from the download before its checksum and identity are checked; if a step needs a permission you do not have, stop and tell me the one command to run myself.
1. The release ZIP and SHA256SUMS.txt are in this folder (private beta: I downloaded them; do not ask for my GitHub login). Ask me for the identity from the release notes.
2. Compare Get-FileHash -Algorithm SHA256 -LiteralPath <the ZIP> with SHA256SUMS.txt and the release notes. Tell me this proves the download is complete, not who made it.
3. If no sandwich-studio-<version> folder exists here yet: Expand-Archive -LiteralPath .\sandwich-studio-<version>.zip -DestinationPath .
4. In that folder: py -3.12 -B -m sandwich_studio upgrade verify-package --package . --expect-identity <identity>. It must say "verified": true.
5. Install: powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1 (it downloads locked packages once; if your sandbox blocks the network, ask me to run that line). Then .venv\Scripts\python -m sandwich_studio version --install . must say "verified": true.
6. Back in this folder, start it: Start-Process -FilePath ".\sandwich-studio-<version>\Start-Sandwich-Studio.cmd". My browser shows CREATE A NEW COMIC and CONTINUE AN EXISTING COMIC. I choose; you do not choose for me.
7. When my comic is open, I press Connect Codex in the Studio and paste its message here. From then on you help me with that comic in this conversation, as its AGENTS.md says.
```

Codex then waits for you in the same conversation. Installing gives Codex no access to any comic: only **Connect Codex**,
pressed by you in the Studio, does that, for one comic.

## Start a new comic

In the browser: **Create a new comic**, type its name. The Studio makes its folder next to the program and opens it. Press
**Connect Codex** and paste the message into the same Codex conversation.

## Continue an existing comic

**Continue an existing comic**: open one of your comics, or paste the folder of a comic or a Sandwich Studio backup
(`.zip`). It is checked and copied in as a new folder; the original is only read. This is also how you move a comic to a new PC
(so far tested only between separate folders on one PC). Make a backup any time with **Back up** in the Studio.

## Start Layer 1

Press **Start Layer 1** in the Studio and paste the text into a new conversation in your chat AI. For a comic that already
has work in it, the Studio first makes a small **handoff package** (`.zip`) that you attach yourself; nothing is uploaded.
When your AI chats become long, press **Continue with new AI chats**: it gives a first message for a new Codex
conversation, with the comic's current connection, and a handoff package and prompt for a new Layer 1 chat. You choose
which chats you use; nothing ends, and an older chat keeps working too. To stop every Codex connection to the comic,
press **End all connections** under *Connect Codex*.

## Report a bug or request a feature

[New issue](../../issues/new/choose): **Bug report** or **Feature request**. Codex can prepare a cleaned draft
([how](docs/feedback/CODEX-FEEDBACK.md)); you read it and submit it yourself. Security problems: do not open an issue; no
private reporting channel is set up yet, so contact the owner directly.

## Status

| | |
|---|---|
| **Implemented** | 0.5.0-beta.1: the first page (create a new comic, continue an existing one), backup and restore, bringing in a comic folder from elsewhere, handoff packages for a new Layer 1 chat, Start Layer 1, Continue with new AI chats, the read-only agent operation `handoff.prepare` (67 operations), a doctor that no longer creates `cache\` |
| **Tested automatically** | automated tests on Windows 11 x64 with simulated people and a stand-in for Codex; results in the qualification report |
| **Simulated only** | in those tests the person and Codex were played by scripts |
| **Verified with a real person and real Codex** | only earlier versions, in private pilots (0.3.3) |
| **Not verified** | a real person and real Codex with 0.5.0; moving a comic to a second physical PC (tested only between separate folders on one PC); a reinstall of Windows; other machines |

Known findings: `CHANGELOG.md`. The method behind the Studio: [`studio/HUMAN-SANDWICH.md`](studio/HUMAN-SANDWICH.md) and
[AI Madpakken](https://github.com/TheTerminalCathedral/AI-Madpakken). You do not need to know it to use the Studio.

## What is where

| Folder | Content |
|---|---|
| `studio/` | the product: exactly the files of a release. Guides for people and for Codex are inside it |
| `provenance/` | the manifest of each frozen candidate: which bytes were qualified |
| `tools/` | build a release ZIP, check the repository |
| `docs/` | architecture, development, provenance, installing from a release, feedback |

Comics never belong in this repository. Installation, comics, feedback and development source are kept apart
(`CONTRIBUTING.md`).

## For developers

Read [`CONTRIBUTING.md`](CONTRIBUTING.md). For agents that develop the product: [`AGENTS.md`](AGENTS.md).
For Codex that helps a person with a comic: [`studio/AGENTS.md`](studio/AGENTS.md).

```powershell
py -3.12 -B tools/verify_repository.py
py -3.12 -B tools/build_release.py ..\build-1
```

## Licence and credits

Apache License 2.0 (`LICENSE`, `NOTICE`); what it covers and what it does not: [`studio/LICENSE_POLICY.md`](studio/LICENSE_POLICY.md).
Created by Dan Almer Jensen / TheTerminalCathedral. Attribution: [`studio/ATTRIBUTION.md`](studio/ATTRIBUTION.md).
Third-party software and fonts: [`studio/THIRD_PARTY_NOTICES.md`](studio/THIRD_PARTY_NOTICES.md).
