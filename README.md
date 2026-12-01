# Sandwich Studio

A local Windows comic creation and editing studio with AI-assisted workflows and HUMAN creative control.

Sandwich Studio runs locally on your Windows PC. You make every creative decision; **OpenAI Codex** (running on your PC)
handles technical work in the Studio; a normal **AI chat** helps you plan and think. Your comic lives in its own folder
outside the application and outlives every AI conversation.

> **Public Beta (`v0.5.0-beta.1`).** Published as a [public GitHub pre-release](https://github.com/TheTerminalCathedral/sandwich-studio/releases/tag/v0.5.0-beta.1)
> — downloadable without a GitHub account. Tested automatically on Windows 11 x64 with simulated users and a deterministic
> Codex stand-in; **not yet verified in a real-user + real-Codex installation pilot**. See [Status](#status) and
> [`CHANGELOG.md`](CHANGELOG.md).

## Install with Codex

You need Windows 11 (64-bit), Python 3.12, Node.js 20.9 or newer, about 2 GB of disk space, and **OpenAI Codex** (a separate
service with its own account, terms, and possible cost). No GitHub login is required to download the release.

1. Create an empty home folder for Sandwich Studio, for example `Documents\Sandwich Studio` (spaces, apostrophes, `$`, and
   Unicode characters in the path are supported). The application (`sandwich-studio-0.5.0-beta.1\`) and your comic folders
   live side by side inside it, kept separate.
2. Start Codex **in that folder** with its normal approval permissions (do not grant Full access or administrator rights),
   and paste this prompt:

```text
Install Sandwich Studio v0.5.0-beta.1 for me in this folder and help me get started. Rules: work only in this folder; keep your normal approval permissions and sandbox; never ask for Full access or administrator rights; never bypass project authorization or my creative approvals; never run anything from the download before its SHA-256 checksum and product identity are verified; use PowerShell -LiteralPath so spaces, apostrophes, dollar signs, and Unicode characters in paths are safe; if your sandbox blocks a network or install step, stop and give me the smallest single command or direct URL to run myself.
1. Locate the official public v0.5.0-beta.1 pre-release at https://github.com/TheTerminalCathedral/sandwich-studio/releases/tag/v0.5.0-beta.1 (no GitHub login required).
2. Download the approved release ZIP (https://github.com/TheTerminalCathedral/sandwich-studio/releases/download/v0.5.0-beta.1/sandwich-studio-0.5.0-beta.1.zip) and SHA256SUMS.txt (https://github.com/TheTerminalCathedral/sandwich-studio/releases/download/v0.5.0-beta.1/SHA256SUMS.txt) into this folder. If your sandbox cannot access GitHub, give me those two URLs to download into this folder and wait for me.
3. Verify the downloaded ZIP with Get-FileHash -Algorithm SHA256 -LiteralPath ".\sandwich-studio-0.5.0-beta.1.zip" against SHA256SUMS.txt and the release notes (expected SHA-256: 66059eaf3339669feac23102ab5d546936a223a31af54400efcf1e8aa12b8638). Explain clearly that matching the checksum on the same release page verifies download consistency with that page, not independent proof of publisher identity.
4. Check that no sandwich-studio-0.5.0-beta.1 folder exists here yet, then extract into this folder so the application lives in its own separate directory: Expand-Archive -LiteralPath ".\sandwich-studio-0.5.0-beta.1.zip" -DestinationPath "."
5. Inside .\sandwich-studio-0.5.0-beta.1, verify the package manifest and product identity before installing: py -3.12 -B -m sandwich_studio upgrade verify-package --package . --expect-identity 64e8405f62b5a07a2b03c18d9831ceb3df080ad9f88d513839e5a8b062840f4b — it must report "verified": true.
6. Install into this application directory: powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1 (this downloads hash-locked dependencies once; if your sandbox blocks network access, ask me to run that one command in .\sandwich-studio-0.5.0-beta.1). Then run .venv\Scripts\python -m sandwich_studio version --install . and confirm "verified": true.
7. Keep all comic projects outside .\sandwich-studio-0.5.0-beta.1 (each comic belongs in its own folder beside the application directory).
8. Back in the home folder, launch Sandwich Studio using its supported Windows startup method: Start-Process -FilePath ".\sandwich-studio-0.5.0-beta.1\Start-Sandwich-Studio.cmd". My browser will open with "Create a new comic" and "Continue an existing comic" — let me choose; do not choose for me.
9. After I create a new comic or open/import an existing comic in the browser, I will press "Connect Codex" in the Studio and paste the connection message here. Continue in this same Codex conversation where technically possible and work with that comic only through its verified Studio connection and AGENTS.md rules.
10. Briefly explain the simple "Start Layer 1" workflow: pressing "Start Layer 1" in the Studio gives me a starter prompt for a planning/thinking AI chat (and creates a small handoff package if the comic already has work).
```

Codex then waits for you in the same conversation. Installing gives Codex no access to any comic: only **Connect Codex**,
pressed by you in the Studio, authorizes Codex for one comic.

Prefer to install manually or need troubleshooting? See **[Installing a release (`docs/INSTALL-FROM-RELEASE.md`)](docs/INSTALL-FROM-RELEASE.md)**.

## Start a new comic

In the browser: choose **Create a new comic** and type its name. The Studio creates its folder beside the application
directory and opens it. Press **Connect Codex** and paste the message into the same Codex conversation.

## Continue an existing comic

Choose **Continue an existing comic** to open one of your comics, or paste the path to a comic folder or a Sandwich Studio
backup (`.zip`). It is checked and copied in as a new folder; the original is only read. This is also how you move a comic
to a new PC (so far tested only between separate folders on one PC). Make a backup any time with **Back up** in the Studio.

## Start Layer 1

Press **Start Layer 1** in the Studio and paste the generated text into a new conversation in your planning/thinking AI chat.
For a comic that already has work in it, the Studio first creates a small **handoff package** (`.zip`) that you attach
yourself; nothing is uploaded automatically.

When your AI chats become long, press **Continue with new AI chats**: it gives a first message for a new Codex conversation
(using the comic's current connection) and a handoff package and prompt for a new Layer 1 chat. You choose which chats you
use; nothing ends automatically, and an older chat keeps working too. To stop every Codex connection to the comic, press
**End all connections** under *Connect Codex*.

## Report a bug or request a feature

- **[Bug report](https://github.com/TheTerminalCathedral/sandwich-studio/issues/new?template=bug_report.yml)**
- **[Feature request](https://github.com/TheTerminalCathedral/sandwich-studio/issues/new?template=feature_request.yml)**
- **[All issue templates](https://github.com/TheTerminalCathedral/sandwich-studio/issues/new/choose)**

You make the comic; Codex can report problems with the program for you. After your one-time permission, it checks each
finding, looks for duplicates, cleans the public report and submits it with your own GitHub sign-in, without asking
again each time, and gives you the issue number and link. Your story, artwork and files never go into a report.
[Codex feedback](docs/feedback/CODEX-FEEDBACK.md) explains the permission and what stays private. Previously downloaded
releases keep the instructions they shipped with.

**Security:** Do not open a public issue for a security vulnerability. Use GitHub's private vulnerability reporting on the
repository's **Security** tab if enabled, or contact the repository owner privately through an existing channel.

## Status

| | |
|---|---|
| **Public pre-release** | [`v0.5.0-beta.1`](https://github.com/TheTerminalCathedral/sandwich-studio/releases/tag/v0.5.0-beta.1) — identity `64e8405f62b5a07a2b03c18d9831ceb3df080ad9f88d513839e5a8b062840f4b` (305 files) |
| **Implemented** | First-run welcome page (create a new comic, continue an existing one), verified backup and restore, importing a comic folder from elsewhere, handoff packages for a new Layer 1 chat, Start Layer 1, Continue with new AI chats, read-only agent operation `handoff.prepare` (67 operations), and `doctor` without creating `cache\` |
| **Tested automatically** | Automated regression and upgrade/rollback suites on Windows 11 x64 with simulated users and a deterministic Codex stand-in |
| **Verified with a real person and real Codex** | Earlier versions only, in private pilots (`0.3.3`) |
| **Not yet verified** | Real-user + real-Codex installation pilot with `0.5.0-beta.1`; moving a comic between two physical PCs (tested only between separate folders on one PC); a reinstall of Windows; other machines |

Known findings: [`CHANGELOG.md`](CHANGELOG.md). The workflow method behind the Studio:
[`studio/HUMAN-SANDWICH.md`](studio/HUMAN-SANDWICH.md) and
[AI Madpakken](https://github.com/TheTerminalCathedral/AI-Madpakken). You do not need to know it to use the Studio.

## What is where

| Folder | Content |
|---|---|
| `studio/` | the product: exact files of the release. Guides for people and for Codex are inside it |
| `provenance/` | the manifest of each frozen candidate: which bytes were qualified |
| `tools/` | build a release ZIP, check the repository |
| `docs/` | architecture, development, provenance, installing from a release, feedback |

Comics never belong in this repository. Installation, comics, feedback, and development source are kept apart
([`CONTRIBUTING.md`](CONTRIBUTING.md)).

## For developers

Read [`CONTRIBUTING.md`](CONTRIBUTING.md). For agents that develop the product: [`AGENTS.md`](AGENTS.md).
For Codex helping a creator with a comic: [`studio/AGENTS.md`](studio/AGENTS.md).

```powershell
py -3.12 -B tools/verify_repository.py
py -3.12 -B tools/build_release.py ..\build-1
```

## Licence and credits

Apache License 2.0 ([`LICENSE`](LICENSE), [`NOTICE`](NOTICE)); what it covers and what it does not:
[`studio/LICENSE_POLICY.md`](studio/LICENSE_POLICY.md).
Created by Dan Almer Jensen / TheTerminalCathedral. Attribution: [`studio/ATTRIBUTION.md`](studio/ATTRIBUTION.md).
Third-party software and fonts: [`studio/THIRD_PARTY_NOTICES.md`](studio/THIRD_PARTY_NOTICES.md).
