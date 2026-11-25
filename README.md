# Sandwich Studio

**Create comics with AI. Keep humans in charge.**

Sandwich Studio is a local workspace for making your own comic with AI help. You talk to Codex (an AI agent that runs on
your computer); Codex does the technical work; **only you make the creative decisions**, in the Studio, after you have seen
the page before and after. It applies the Human Sandwich approach from
[AI Madpakken](https://github.com/TheTerminalCathedral/AI-Madpakken).

> **Private development repository.** The current version is **0.4.0-beta.1, a beta candidate**. Public distribution has
> **not** been approved, and there is no release to download.

## Status

| | |
|---|---|
| **Implemented** | story import, characters, pages from your own artwork, lettering editor, revisions, previews, before/after review, SELECTED and FINAL decisions, work orders, Connect Codex, double-click start, upgrade, rollback and recovery |
| **Tested automatically** | 317 tests on the frozen candidate (Windows 11 x64); 233 upgrade and rollback steps in each of two installations; independent review of the exact files: no blocking and no major finding. The candidate is **laboratory-qualified** |
| **Simulated only** | in those tests the person and Codex were played by scripts |
| **Verified with a real person and real Codex** | only earlier versions, in private pilots: one creative session with 0.3.3, and one guided upgrade from 0.3.2 to 0.3.3. The guides inside `studio/` were frozen before this was written: they mention only one real Codex work order with 0.2.0 |
| **Not verified** | the simplified workflow of 0.4.0 (Connect Codex, before/after review, double-click start) **has not yet passed its real HUMAN + real Codex pilot**; nor have other machines, network or cloud folders, or a power loss |

**Four known minor findings are open** (`CHANGELOG.md`): two from the work on 0.4.0 and two historical ones.
In short: do not press Ctrl+C in the Studio window while Codex works.

## What you need

A Windows 11 computer (64-bit), Python 3.12, Node.js 20.9 or newer, about 2 GB of disk space, and internet during
installation. Codex is a separate service with its own account, terms and possible cost. The Studio itself makes no paid calls.

## The journey this repository is built for

1. Find Sandwich Studio here and read what it does.
2. Download one verified release ZIP (*none exists yet*) and compare its checksum.
3. Install it once, and start it with a double-click on `Start-Sandwich-Studio.cmd`.
4. Press *Connect Codex* and paste the message into your own Codex.
5. Make your comic in a folder of your own, next to the program.
6. Upgrade to a later version without losing your project.

Each step is described in [`studio/README.md`](studio/README.md) and [`studio/INSTALL-HUMAN.md`](studio/INSTALL-HUMAN.md).
The complete journey has not passed a test with real users.

## What is where

| Folder | Content |
|---|---|
| `studio/` | the product: exactly the files of a release. Guides for people and for Codex are inside it |
| `provenance/` | the manifest of each frozen candidate: which bytes were qualified |
| `tools/` | build a release ZIP, check the repository |
| `docs/` | architecture, development, provenance, planned automation |

Comics never belong in this repository. At the top of this folder, only named files and folders are tracked.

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
