# The Creative Workspace

How the Studio is laid out from 0.7.0-beta.1 (The Creative Workspace Update), and where everything is. Nothing that
earlier versions could do was removed. Some things moved, and some got new names.

## Finding your way

The rail on the left holds the destinations. `Alt+1` … `Alt+0` go to the numbered ones, but never while you are
typing. Hold the pointer over a destination to see its shortcut and its earlier name.

| Destination | What is there | Earlier name |
|---|---|---|
| **Overview** (`Alt+1`) | Where the comic stands: the page to continue, pages final and approved, what waits for you, the book, the story. An empty comic shows where you can start. | (new) |
| **Inbox** (`Alt+2`) | What waits for your decision. | Decisions |
| **Story** (`Alt+3`) | The story at a glance, working ideas, the story proposals and their versions. Write or edit the story here. | Story |
| **Visuals** (`Alt+4`) | Characters, groups, places and props, and the pictures that define them. | Masters |
| **Pages** (`Alt+5`) | The book as a strip, and the page itself in a large viewer. Under it: **Lettering** and **Production**. | Pages |
| **Library** (`Alt+6`) | Documents: scripts, story bible, maps, notes, CANON, with every version. | Documents |
| **Archive** (`Alt+7`) | The Creative Archive and the historical evidence. | History |
| **AI workspace** (`Alt+8`) | Connect Codex, Start Layer 1, Continue with new AI chats, Ask Codex, and the work in progress. Under it: **Work orders**. | (in the header) |
| **Reader** (`Alt+9`) | The book, page by page, with full screen. | Reader |
| **Settings** (`Alt+0`) | Back up, the theme, other comics, Close Studio. | (in the header) |
| **Guide** | How the Studio works, this comic's checklist, the guides, the licence. | Start |

The top bar shows where you are, whether everything is saved, the lettering editor, and anything that is running (for
example *Backup · Copying and checking every file · 12 s*). Something you started is never started twice. When it
ends you get a notice that says what happened; a problem stays until you close it.

**Themes.** Dark is the default, and light is one click away (the sun in the top bar, or Settings). Your choice is
kept in this browser.

## Making the comic yourself

You can make a whole comic here without an assistant. Every step below is yours. Each makes a draft or a candidate,
never a decision.

- **Story.** *Write the story* (or *Edit the story*): title, premise, synopsis, characters, and scenes with what
  happens and their lines, in reading order. *Save as a new version* puts it beside the current story and shows every
  difference. Nothing changes for your pages until you appoint it. Your saved versions can be continued with *Edit
  this version*. A line keeps its id when you change its words, so the pages that use it keep it. What the page plan
  uses stays in place.
- **Visuals.** *New character* and *New place, prop or group*. *Add a picture…* adds your own design, sketch or
  reference, with what it is for (identity, design, a look, style…). Each picture starts as a candidate until you rule
  on it.
- **Pages.** *New page*: choose your artwork, name the page, and tick the lines of the story that belong on it. Then
  letter it.
- **Lettering.** The complete lettering editor of the page opens inside the Studio, with every tool it has. *Open in
  its own tab* still works. Every edit is saved as you make it. Press *Save checkpoint + preview* in the editor when a
  version is ready to look at.
- **Library.** *New document*, *Write a new version*, and *Make current*.

## Looking at pages

The page viewer fits the page to the window. Zoom with the wheel, the `+` and `−` buttons or the keys `+`, `-`, `0`
(fit) and `1` (actual size); move with the pointer or the arrow keys; double-click for actual size; use *Full screen*.
*Side by side* and *Slider* compare any two versions: now, approved, final, the artwork without lettering, earlier
artwork, and every saved revision. The details panel beside the page holds what you can do with it, its history and
its technical details; you can hide it, and hide the strip of the book too.

*Download* beside the viewer saves the version shown at full quality (the 400 dpi page as the Studio rendered it; the
artwork as it was brought in). Pictures in Visuals, the Creative Archive and work order results have a *Download* link
too. Nothing is a screenshot of the Studio.

## Exporting the comic

*Export…* in Pages (beside the strip of the book) and in the Reader opens **Export**. Choose:

- **Which pages:** the whole comic in book order, positions such as `1-4, 7`, or the pages you ticked after *Select pages* (then *Export N…*).
- **Which version:** the working version (its latest saved preview), approved pages (SELECTED) or final pages, with or
  without lettering.
- **As:** PDF, CBZ (a digital comic), PNG images or JPEG images, a quality, and whether to keep the bleed.

The list shows each page before you export: ready, or *left out* and why (no preview saved yet, not approved, not final,
a number with no page). A page that has no image of what you asked for is left out and listed; the bare artwork is never
put in place of a lettered page. Findings never stop an export.

The files go into a new folder in `Sandwich exports` beside your comic (an earlier export is never overwritten), named
in reading order (`001 <title>.png` …). *Download* saves the file wherever your browser asks you; *Show in folder* opens
the folder. Nothing you made changes (no page, decision or history), and the files hold only the pictures: no records, history or settings. The
pages are 400 dpi, 6.625 × 10.25 in (with the bleed 6.875 × 10.5 in). A PDF here is an ordinary digital PDF: it is not
checked for print production, so ask your printer what they need.

## Deciding

Only you decide. Every decision is confirmed in a small window that the Studio opens on your desktop (*Sandwich Studio -
your decision*). Nothing is decided until you press OK there. A decision needs no typed phrase; the window is the confirmation.
(Replacing the artwork of a page still asks you to type a phrase, because it changes the draft at once.)

- **Where you look at it.** Approve a page in its review. Make a document version current in the Library. Rule on a
  picture in Visuals. Renumber the book in Production (*Arrange the book*). For a document or a picture, choose *Decide
  later* to put it in the Inbox instead.
- **The Inbox.** Requests from your assistant, and the ones you put there yourself. Each says in plain words what
  happens if you say yes. Filter and search them. Answer one at a time, or tick several (after you have looked at
  them) and *Confirm selected*: Windows asks you once for all of them.
- **Several pages at once.** In Pages, *Select pages*, tick the pages, and *Look at N and approve…*: you see
  each page's preview, and one window approves them as SELECTED (not FINAL). A page with findings to accept, or that
  changed since you looked, is not approved this way; the full before-and-after review stays one click away.
- **Each one is still its own decision.** It is checked again before it is recorded, with its own record. One that
  changed after you looked is *skipped*, and nothing is decided for it. The Inbox shows what came of each, and the
  batch is kept in `reviews/decision-batches/`.
- **Answered on its own.** Some decisions are answered on their own, and the Inbox says why: FINAL, a story source,
  accepting a work order result, a new numbering, an unlock, and a page with findings to accept.

## Working with AI

AI is optional. In the **AI workspace**:
- *Connect Codex* lets Codex work on this comic only.
- *Start Layer 1* opens a planning chat.
- *Continue with new AI chats* starts fresh conversations.
- *Ask Codex…* (also on a page and in Visuals) gives you a message with exactly what you are looking at, to paste into
  your Codex conversation. Copying it decides nothing.

Work orders are prepared, authorized by you, carried out by Codex and accepted or rejected by you, as before. A
creative experiment (designs, styles, concept art) can be prepared from Visuals.

When an assistant or another window changes something, the open view is drawn again by itself. It never redraws
while you are typing or have unsaved text there; it says so instead, and you choose when to see the latest.
