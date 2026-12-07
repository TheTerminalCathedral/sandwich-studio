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

Make an empty folder for Sandwich Studio, for example `Documents\Sandwich Studio`. This is your **home folder**: the
program folder (`sandwich-studio-<version>`) goes into it, and your comics, backups and handoff packages are kept beside
the program, never inside it.

**The release files:** each version is published at <https://github.com/TheTerminalCathedral/sandwich-studio/releases>,
without a GitHub login: the release ZIP, `SHA256SUMS.txt`, and release notes that give the product identity. Put the ZIP
and `SHA256SUMS.txt` in the home folder. Never give Codex your GitHub password or a token. If the home folder already holds
a `sandwich-studio-<version>` folder, you are upgrading: follow `UPGRADE.md` instead.

**With Codex (recommended):** start Codex **in the home folder**, with its normal permissions, and paste the prompt from
*Install with Codex* in the repository README. Codex checks the checksum and the identity, unpacks, verifies and
installs. Its normal sandbox covers the home folder; never give it full access or administrator rights. If its sandbox
blocks the network for the installer, Codex asks you to run that one line yourself. At the end it starts the Studio
for you.

**Yourself:** open the program folder, click the address bar, type `powershell` and press Enter. Then run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
```

It ends with a check (the "doctor"). If something is missing, it says exactly what to do next.

Installing is not permission. It gives Codex no access to any comic and no right to decide anything.

## 4. Start your first comic

**Double-click `Start-Sandwich-Studio.cmd`** in the program folder. A small window says what it starts, and your browser
opens. Leave the window open while you work. With no comic yet, the browser shows two choices:

- **Create a new comic**: type its name. The Studio makes its folder in the home folder and opens it.
- **Continue an existing comic**: open one of your comics, or paste the path of a comic folder or a Sandwich Studio
  backup (`.zip`). You see what it is before anything happens. It is checked and copied into the home folder as a new
  folder; the original is only read.

With one comic in the home folder, the double-click opens it. With several, the small window asks which one; to get the
two choices again, press **Other comic** in the Studio. Double-clicking again shows the comic that is already open. A new
comic opens on **Start**, with a short checklist. To look around first, make the demo instead:

```powershell
.venv\Scripts\python -m sandwich_studio init --demo --project "..\Kettle Lighthouse"
```

**Connect Codex.** Press *Connect Codex* in the Studio and copy the message. If Codex installed the Studio, paste it into
that same conversation. Otherwise start a new Codex conversation in the home folder or the folder of your comic, with its
normal permissions, and paste it there. Codex answers with the name of your comic. It can then change that comic only.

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

Press **Back up** in the Studio, then *Make a backup now*. It writes one `.zip` with the whole comic into
`Sandwich backups` beside your comic; the comic is only read. The backup is checked as a restore would check it before it is
reported as made; if something in the comic needs attention first (for example artwork changed outside the Studio), you
get no backup and a message that says what to settle. Keep a copy somewhere else too, for example on a USB stick.
To bring it back, on this PC or another one: **Continue an existing comic** and paste the path of the `.zip`. It becomes a
new folder; nothing is merged or overwritten. See `PROJECTS.md`.

## When your AI chats become long

Press **Continue with new AI chats** in the Studio. It gives you a first message for a new Codex conversation, with the
comic's current connection, and a small handoff package (`.zip`) plus a prompt for a new Layer 1 chat. You choose which
chats you use. Nothing ends: an older chat keeps working too. To end every Codex connection to the comic, press
*End all connections* under *Connect Codex*. See `WORKFLOW.md`.

## What can cost money

- **Sandwich Studio itself:** nothing. It makes no paid calls and contacts no service while it runs.
- **Codex and your Layer 1 assistant** are separate services; their use may be covered by a subscription or be
  billed by the provider. Check their terms. The Studio itself generates no images: images are made by Codex with its own tools, under work
  orders you authorize, and may be billed by the provider.

## What works offline

After installation, the Studio, the editor, previews, reviews and decisions all work without internet. You need
internet only to install, and for whatever Codex or your Layer 1 assistant need.

## If something goes wrong

- Run `.venv\Scripts\python -m sandwich_studio doctor --project "..\My Comic"` from the program folder (for a comic kept
  elsewhere, give its whole path). It changes nothing you keep and says what to fix. It writes one test file in the system
  temp folder and, if the comic has a `cache` folder, one there; it removes both at once and never creates a folder.
- "The browser did not show Sandwich Studio": open the address that the small window names.
- "Another window or command is using this comic": wait until it has finished, or close it, and double-click again.
- If the program folder is damaged, install it again in a new folder; your project is not affected.
- After installing a newer version, a page may say `STALE_FACE_QUALIFICATION_…`: ask Codex to re-qualify it
  (`INSTALL-CODEX.md`, *Upgrading*). Your lettering and decisions are not changed by this.
- **Reporting a problem:** Codex can do this for you. The first time, it asks once whether it may report problems and
  missing features of Sandwich Studio as public issues on GitHub (`TheTerminalCathedral/sandwich-studio`). If you say
  yes, it keeps your answer in `Sandwich feedback\FEEDBACK-PERMISSION.txt` beside your comic and, from then on, checks,
  cleans and submits ordinary reports without asking again; it tells you the number and link of each. Issues are public
  and appear under your own GitHub account; Codex needs your GitHub sign-in (`gh auth login --hostname github.com --web`, done by you) and never
  asks for a password or token. Your story, artwork, characters, names, paths and files never go into a report; if one
  would need something of yours, Codex asks you first. If you say no, or later say stop, it records `OFF` and does not ask again; change it back to `ON` yourself, or ask Codex, when you want it again.
  Until that file says `OFF`, a new conversation goes by the file, so save it if Codex asks you to. Without a GitHub
  account or GitHub CLI (`gh`, which you install yourself), Codex keeps the cleaned draft in `Sandwich feedback`, or shows it to you in the chat. You can also use
  the forms on GitHub yourself. Security problems never go into a public issue (`SECURITY.md`).

## Your content

Your story, characters, artwork and pages are yours and stay in your project folder. Using the Studio does not
require you to publish them. See `PRIVACY.md` → *Your content*.

## Where the method comes from

The Human Sandwich approach is documented in **AI Madpakken**: https://github.com/TheTerminalCathedral/AI-Madpakken.
`HUMAN-SANDWICH.md` explains the part you need, on one page.
