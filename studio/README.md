# Sandwich Studio

**Create comics with AI. Keep humans in charge.**

Sandwich Studio is a local creative workspace for making your own comic with AI help, built so that **you** make the
creative decisions. It is designed to be driven day to day by **Codex** (an AI coding agent) and applies the
**Human Sandwich** approach from **AI Madpakken** (an openly licensed method project, CC BY 4.0) to comic production: story development, manuscript
handoff, scene and page planning, character references, artwork candidates, lettering, source and revision history,
review, SELECTED and FINAL.

> **Status: experimental beta, published as a public GitHub pre-release.** Licence: Apache License 2.0, selected by
> the creator (`LICENSE`, `LICENSE_POLICY.md`).
> Nothing is ever approved automatically.

## Where it fits

```text
AI MADPAKKEN          canonical method and foundation (upstream, CC BY 4.0)
      │
      ▼
HUMAN SANDWICH        human-directed AI collaboration: COULD → SHOULD → DID
      │
      ▼
SANDWICH STUDIO       this product: the method applied to making comics
      │
      ▼
YOUR COMIC PROJECTS   your own folders, your own content
```

Sandwich Studio is an independent adaptation of the method. It does not replace or redefine AI Madpakken, it is not
part of or an official version of AI Madpakken, and it is not endorsed by that project.

## How it works

| Who | Does |
|---|---|
| **You (HUMAN / SHOULD)** | develop and approve: you decide the story, authorize tasks, accept results, approve pages |
| **Layer 1 / COULD** (a separate chat assistant) | proposes and plans: premise, characters, scenes, dialogue, page plans, the story handoff |
| **Codex (Layer 2 / DID)** | executes bounded operations: install, validate, import, build pages from your artwork, carry out authorized work orders |
| **Sandwich Studio** | organizes the project and its history, and is where you review and decide |

### Who decides: you have the final creative authority

The Studio never vetoes a creative decision of yours. Everything it finds about a page (balloons that collide, a
balloon over a protected face, text that does not fit, a balloon outside its panel, a long tail) is advice: it detects,
explains, highlights and suggests a fix, and you may approve the page anyway. An approval with open findings asks you
to confirm that you saw them, and the record keeps them as accepted by you, never as fixed. Only technical problems
(the page cannot be drawn as it is saved), security and the rules about who may decide what can stop an action. No
agent can acknowledge a finding or approve for you.

Read `HUMAN-SANDWICH.md` (one page: the roles and what you control). `WORKFLOW.md` walks from an idea to a reviewed page.

## How to start

1. **Install** — easiest through Codex (`INSTALL-HUMAN.md`), exact steps for Codex in `INSTALL-CODEX.md`. Codex is started
   in your Sandwich Studio home folder: the folder that holds the program folder and, later, your comics.
2. **Start the Studio**: double-click `Start-Sandwich-Studio.cmd` in the program folder (at the end of the installation
   Codex starts it once for you). With no comic yet, the browser shows two choices: **Create a new comic** and **Continue an
   existing comic** (a comic folder or a backup `.zip`).
3. **Make it yourself, or with help.** Write the story under **Story**, add characters and pictures under **Visuals**,
   and make a page from your own artwork under **Pages** (*New page*); letter it under **Lettering**. Where everything
   is: `docs/WORKSPACE.md`.
4. **Optional AI help** (the **AI workspace**): press *Connect Codex* and paste the message into your Codex
   conversation. Installing gives Codex no access to a comic; only this button does, for one comic. *Start Layer 1*
   opens a planning chat: bring your story back from it (`STORY-HANDOFF.md`) and appoint it in the Studio.
5. **Decide**: approve pages in their review, or answer several in the **Inbox** at once. Only you decide.

The same by hand, from the program folder:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
.venv\Scripts\python -m sandwich_studio init --project "..\My Comic" --id MY_COMIC --name "My comic"
```

Working in ordinary words through Codex: `AGENT-ACTIONS.md`. Later versions: `UPGRADE.md` (your comics stay where they are).

The Studio opens on **Start** for a new comic; it walks you through these steps. Other buttons in its header:
**Back up** (one `.zip` with the whole comic), **Continue with new AI chats** (when your chats have become long) and
**Other comic**. To try the fictional demo instead:

```powershell
.venv\Scripts\python -m sandwich_studio init --demo --project "..\Kettle Lighthouse"
```

## What works today, and what does not (beta)

| | |
|---|---|
| Works and tested (Windows 11 x64) | story handoff import and HUMAN confirmation, versioned story sources, characters and references, pages from your own PNG/JPEG artwork, lettering editor with revisions and previews, review versions, SELECTED, FINAL, work orders, diagnostics, two clean installations (one in a path with spaces) |
| New in 0.5.0, tested only automatically | the first page (create or continue a comic), backup and restore, bringing in a comic from another folder, the handoff package, Start Layer 1, Continue with new AI chats. Tested with simulated people and a stand-in for Codex, not with a real person or real Codex |
| Designed for, not yet verified | a real Codex session using this version's agent operations (tested with a deterministic stand-in; one real Codex work order was done with 0.2.0) |
| Not verified | moving a comic to another PC: tested only between separate folders on one PC |
| Not available | image generation inside the Studio (Codex makes images under work orders you authorize), other page formats, macOS / Linux qualification |
| Not done | a usability study with real users (browser flows were tested by automated, synthetic test actions) |

## Your content is yours

The Studio's software licence is about the program, not about what you make with it. Your manuscripts, characters,
dialogue, artwork, drafts and pages live in your own project folder, and using the Studio does not require
you to publish them. Services you use alongside it (for example your Layer 1 assistant or Codex) have their own
terms. See `PRIVACY.md` → *Your content*.

## Documentation

| File | For | Content |
|---|---|---|
| `HUMAN-SANDWICH.md` | everyone | the method in the Studio, roles, what you control |
| `INSTALL-HUMAN.md` | you | installing, first comic, data, backup, costs, offline, help |
| `INSTALL-CODEX.md` | Codex | verified commands, doctor, failures, upgrades |
| `AGENTS.md` | Codex | the rules Codex follows in this product |
| `WORKFLOW.md` | everyone | idea to reviewed page, step by step; new AI chats |
| `STORY-HANDOFF.md` | you, Layer 1, Codex | the story handoff format and confirmation |
| `PROJECTS.md` | everyone | where comics, backups and handoffs live; backup and restore; moving; page format |
| `AGENT-ACTIONS.md` | Codex, you | what you can ask Codex to do in your project, and what stays yours |
| `OPERATIONS.md` | Codex, you | every command, the Studio lifecycle, errors |
| `SECURITY.md`, `PRIVACY.md` | everyone | trust model, data, your content, limits |
| `LICENSE`, `NOTICE`, `LICENSE_POLICY.md` | everyone | the Apache-2.0 licence, its notices, what it covers and what it does not |
| `ATTRIBUTION.md` | everyone | who made what: creator, AI Madpakken, fonts |
| `THIRD_PARTY_NOTICES.md` | everyone | dependencies and their licences (not a legal review) |
| `LICENSES/`, `third_party/` | everyone | verbatim third-party licence texts and the native-code inventory |
| `docs/PHASE_NOTES.md` | developers | engineering history |

## Credits

- **Sandwich Studio:** Created by Dan Almer Jensen / TheTerminalCathedral. Licence: Apache License 2.0
  (`LICENSE`, `NOTICE`, `LICENSE_POLICY.md`).
- **Method:** the Human Sandwich Model from **AI Madpakken**, created by Dan Almer Jensen —
  https://github.com/TheTerminalCathedral/AI-Madpakken (CC BY 4.0). Sandwich Studio summarizes it, adapts one figure
  and quotes its role descriptions and one question in `HUMAN-SANDWICH.md`; elsewhere it uses only the method's terms
  (Layer 1 / Layer 2, COULD → SHOULD → DID), not its text.
- **Third-party software and fonts:** `THIRD_PARTY_NOTICES.md` (for example Comic Neue, SIL OFL 1.1).

## Tests

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
```
