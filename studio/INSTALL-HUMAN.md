# Getting started with Sandwich Studio (for people)

**Create comics with AI. Keep humans in charge.** You do not need to be a programmer. The easiest way is to let
**Codex** do the technical parts (step 3).

## Who it is for

People who want to make a comic with help from AI — to develop the story, prepare pages and do the fiddly parts —
while keeping every creative decision for themselves. You bring the story and the artwork; the Studio keeps the
project in order; you decide what is good.

## What Codex does, and what you still control

- **Codex** (an AI agent that runs commands on your computer) installs the Studio, checks it, imports your story
  material, builds pages from your images and carries out tasks you authorize. It reports what it did.
- **You** decide the story, confirm the story source, authorize and accept Codex's tasks, arrange the lettering,
  and approve pages (SELECTED, FINAL). No Codex command can approve anything. See `HUMAN-SANDWICH.md`.
- **Beta note:** the Codex steps are designed and documented, and were tested with a deterministic stand-in program.
  One real Codex work order was done with 0.2.0; this version has not yet been verified with a real Codex. Everything also works if you run the commands yourself.

## 1. What you need

- A Windows 11 computer (64-bit). Other systems are not tested yet.
- At least 2 GB of free disk space (the program needs about 1 GB), plus room for your comic (each saved preview is about 30–60 MB).
- An internet connection during installation.
- Recommended: **Codex**, an AI agent app from OpenAI that can run commands on your computer (install and sign in
  as its own website explains; it may need a paid plan), and a chat assistant for developing your story (Layer 1).

## 2. Install two free tools (once)

1. **Python 3.12** from python.org. In the installer, tick **"Add python.exe to PATH"**.
2. **Node.js** (the "LTS" version, 20.9 or newer) from nodejs.org.

Close and reopen any terminal window afterwards.

## 3. Install Sandwich Studio

First put the Sandwich Studio folder somewhere simple, for example `Documents\Comics\sandwich-studio`. (The
beta is not published yet; you receive the folder from the maintainer.) Your comic projects will be created
*next to* this folder, not inside it.

**With Codex (recommended):** open Codex in the Sandwich Studio folder and say:

> Install Sandwich Studio following INSTALL-CODEX.md, then create my project in the folder "My Comic" next to it,
> and tell me when I can double-click Start-Sandwich-Studio.cmd.

Codex should tell you what it installs before it does it. Everything goes into the Sandwich Studio folder.

**Yourself:** open the Sandwich Studio folder, click the address bar, type `powershell` and press Enter. Then run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
```

It ends with a check (the "doctor"). If something is missing, it says exactly what to do next.

## 4. Start your first project

```powershell
.venv\Scripts\python -m sandwich_studio init --project "..\My Comic" --id MY_COMIC --name "My comic"
```

`..\My Comic` means: a folder called *My Comic* next to the Sandwich Studio folder. Then **double-click
`Start-Sandwich-Studio.cmd`** in the Sandwich Studio folder. A small window says which comic and version it starts, and
your browser opens. Leave the window open while you work. With several comics next to the program it asks which one; a comic
kept elsewhere is opened by dragging its folder into that window when it asks. Double-clicking again shows the comic that is already
open. A new project opens on **Start**, with a short checklist. To look around first, make the demo instead:

```powershell
.venv\Scripts\python -m sandwich_studio init --demo --project "..\Kettle Lighthouse"
```

**Connect Codex.** Press *Connect Codex* in the Studio, copy the message, start a new Codex conversation in the folder of
your comic with its normal permissions, and paste it. Codex answers with the name of your comic. It can then change that comic only.

## 5. Bring in your story

Develop the story with your Layer 1 assistant, then ask it for a *story handoff package* (`STORY-HANDOFF.md` has the
exact request to paste). Ask the assistant to give each file in its own code block, and save each one with its exact
name (for example in Notepad: *Save as type: All files*, name `story-handoff.json`) into one folder, for example
`my-handoff` next to your project. Then ask Codex (connected to your comic) to import the
folder. The plain command is in `OPERATIONS.md`.

Start the Studio if it is not open, open **Story**, read what changes, and confirm it (the Studio calls this
*appoint*: you type `APPOINT THIS STORY SOURCE`). A small window then asks you to confirm. Codex can work with
the Studio open or closed; you review and decide while it is open (`AGENT-ACTIONS.md`).

## 6. Your first page

Ask Codex for example: *"Add the characters from my story, then make PAGE_001 from the
story plan using my image page1.png."* (`AGENT-ACTIONS.md`; the plain commands are in `OPERATIONS.md`.)
Open the page in the Studio, click *Open in lettering editor*, drag the balloons and tails where they
belong, and press *Save checkpoint + preview*. When you are happy: *Review this page*. You see the page before
and after and what changed; *Approve this page* makes it SELECTED after one confirmation in a Windows window. FINAL is a later, separate decision (`WORKFLOW.md`, steps 11–13).

## Stopping, reopening and where your data is

- Stop: *Close Studio* in the browser, or close the small window. Every edit is already saved.
- Reopen: double-click `Start-Sandwich-Studio.cmd`. Everything comes back as you left it.
- Everything about your comic lives in **your project folder** (here `My Comic`), never inside the program folder.

## Backing up

Close the Studio and copy the whole project folder (for example to an external drive or a cloud folder you trust).
A copy opens anywhere, even with another installation of the Studio. See `PROJECTS.md`.

## What can cost money

- **Sandwich Studio itself:** nothing. It makes no paid calls and contacts no service while it runs.
- **Codex and your Layer 1 assistant** are separate services; their use may be covered by a subscription or be
  billed by the provider. Check their terms. Image generation is not part of this beta.

## What works offline

After installation, the Studio, the editor, previews, reviews and decisions all work without internet. You need
internet only to install, and for whatever Codex or your Layer 1 assistant need.

## If something goes wrong

- Run `.venv\Scripts\python -m sandwich_studio doctor --project "..\My Comic"`. It changes nothing and says what to fix.
- "The browser did not show Sandwich Studio": open the address that the small window names.
- "Another window or command is using this comic": wait until it has finished, or close it, and double-click again.
- If the program folder is damaged, install it again in a new folder; your project is not affected.
- After installing a newer version, a page may say `STALE_FACE_QUALIFICATION_…`: ask Codex to re-qualify it
  (`INSTALL-CODEX.md`, *Upgrading*). Your lettering and decisions are not changed by this.
- **Reporting a problem:** note the exact error line (it starts with `sandwich-studio …:`) and the doctor output,
  and send them to the project maintainer. *A public issue tracker is not set up yet (the product is not released).*
  Do not include your story or artwork unless you want to share them.

## Your content

Your story, characters, artwork and pages are yours and stay in your project folder. Using the Studio does not
require you to publish them. See `PRIVACY.md` → *Your content*.

## Where the method comes from

The Human Sandwich approach is documented in **AI Madpakken**: https://github.com/TheTerminalCathedral/AI-Madpakken.
`HUMAN-SANDWICH.md` explains the part you need, on one page.
