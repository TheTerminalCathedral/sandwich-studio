# Changelog and status

Sandwich Studio **`0.9.1-beta.1`** is the latest public GitHub pre-release; `0.9.0-beta.1`, `0.8.0-beta.1`, `0.7.0-beta.1`, `0.6.0-beta.3`, `0.6.0-beta.2`, `0.6.0-beta.1`, `0.5.0-beta.3`,
`0.5.0-beta.2` and `0.5.0-beta.1` before it. Earlier versions (`0.4.0-beta.1` and prior) were private beta candidates/pre-releases
kept for historical provenance.

## 0.9.1-beta.1 — Safe dialogue editing (public pre-release)

Fixes for editing the dialogue of a page that is already lettered, found in a review of 0.9.0-beta.1. Anyone who revises
dialogue should use this version instead of 0.9.0-beta.1. The comic format is unchanged, and font qualifications that were
renewed for 0.9.0-beta.1 stay valid.

**Validated with simulated people, simulated assistants and synthetic comics only.** Real creator use of this version is not
yet verified.

- **A dialogue revision changes what it says and nothing else.** Sizes, fonts, bold and italic, connected balloons, layers and
  chosen widths stay, on every balloon. In the edited balloon, emphasis stays on the words that are still there. Whatever
  cannot be kept is listed before you confirm. Connected balloons no longer stop an unrelated edit.
- **You see every change before you confirm it:** text, speaker, panel, reading order, additions, removals and tails, in
  Pages, in the Inbox and in the window on the desktop.
- **What is applied is what you were shown** (security fix). Confirming a dialogue revision is refused when it no longer comes
  to exactly that.
- **Tails.** A tail points at the speaker's own place when that is certain. Otherwise the Studio does not guess: you choose the
  place, a new place, or a caption without a tail. A tail that already points at somebody else is shown.
- **Errors that were on the page before**, and do not get worse, are shown and no longer stop a revision. New ones do. Line
  breaks chosen for the old words are computed again.
- **Captions** can be reset and given another style, alone or with other balloons. When a caption cannot get a tail, the
  message says why. A change to several balloons that is refused names the balloon that stopped it.
- **Script and story status** compare the dialogue the page has now, not the dialogue it was made with. A page made from a scene
  script also opens in a comic that has an appointed story.
- **Lines that are not in the script** are allowed on a page made from a scene script, marked as such, and no longer recorded as
  coming from the script.
- **Your change request reaches the follow-up work order whole;** it was cut at 500 characters.
- **Guides.** `studio/UPGRADE.md` says what 0.8.0-beta.1 does with captions, dialogue revisions, alternate pages and dependent
  requests. `studio/docs/LETTERING-EDITING.md` describes the reset widths, captions and dialogue editing.

**Known limits.**

- The lettering core is slow with lines of 10 to 18 words with emphasis, or in a font or size that is not the default: each
  word more doubles the time, and a page with a line of 14 such words takes about half a minute to open. When a dialogue
  revision gives such a line new words, up to 12 words keep the balloon if they fit its width; otherwise the line gets a
  compact balloon, and the preview says so. The width of such a balloon may not be changeable in the editor. With 15 words
  or more the time limit can stop a dialogue revision of that page.
- As in 0.9.0-beta.1, a script line with two spaces in a row inside it gives a page whose lettering cannot be opened. Use
  single spaces in the script; for a page that was already made, correct the script and make the page under another page ID.

## 0.9.0-beta.1 — Assistant-Agnostic Studio, Google Antigravity Compatibility & Production Workflows (public pre-release)

Assistant-agnostic workflows with first-class Google Antigravity support (alongside existing OpenAI Codex compatibility),
opt-in local decision wakeup, tail-free caption boxes, page-scoped dialogue editing, combined revision/source review,
and production bug fixes from practical beta use. Existing 0.5.0-beta.1–0.8.0-beta.1 comics remain readable.

**Evidence & validation status (kept strictly separate):**
- **SIMULATED qualification:** Automated repository checks (`tools/verify_repository.py`, `tools/tests`), the official
  `qualification/qualify.py` suite against the installed candidate ZIP, and 0.8.0-beta.1 -> 0.9.0-beta.1 upgrade/rollback
  checks run with simulated people, simulated assistants, and synthetic comics only.
- **Bounded `LIVE_SMOKE_TEST`:** During development, two live calls to Google Antigravity's built-in `image-generator`
  subagent were executed strictly against a disposable `init --demo` synthetic comic outside the repository (measuring
  Windows path ingestion, 2:3 vs US Comic aspect behavior, and an end-to-end `PANEL_REPAIR` crop/stitch/validate + live
  `wait-news` wakeup + safe shutdown flow). No real comic was touched.
- **Not yet verified in real creator use:** A fresh cold Google Antigravity session opened from a real Studio home folder,
  `image-generator` behavior with more than two simultaneous reference images, real multi-page comic production, and
  print production output from exported PDFs.

**Upgrade note for existing 0.8.0-beta.1 comics (font face-qualification receipts):**
Because tail-free caption boxes (#73) and page-scoped dialogue revisions (#78) updated the lettering core
(`expressive.py` and `engine.py`), existing 0.8.0-beta.1 comics that carry a `BOLD_FACE_QUALIFICATION.json` receipt
trigger a warning in `upgrade preflight` and fail closed on open until you renew the receipt once using
`qualify_faces --replace` (see `studio/UPGRADE.md` §4). No lettering, saved revisions, or approvals are changed, and
rollback to 0.8.0-beta.1 stays intact.

- **Assistant-agnostic Studio & Google Antigravity compatibility.**
  - User-facing UI labels, onboarding prompts, `AGENTS.md`, `HUMAN-SANDWICH.md`, and `doctor` diagnostics are now
    assistant-agnostic (checking both `codex` and `agy` non-blockingly) while keeping all existing OpenAI Codex routes
    (`/human/connect`, `/human/new-ai-chats`, `/api/work-order/codex-task`), CLI flags, `SC-...` connection codes, and
    `INSTALL-CODEX.md` backward-compatible.
  - Added `studio/INSTALL-ANTIGRAVITY.md` (covering Studio's four-place layout and Antigravity's workspace boundary) and
    a portable Agent Skill at `studio/.agents/skills/sandwich-studio/SKILL.md`.
- **Fixed-aspect image generator helpers (Antigravity / Nano Banana).**
  - Added deterministic Pillow helpers `workorder.prepare_crop` and `workorder.stitch_crop` (with confined `generated`
    path checks) for `PANEL_REPAIR` context crops and `PAGE_REWORK` neutral-grey pad/unpad canvases, plus explicit opt-in
    `PAGE_REWORK` `size_fit` (1% aspect tolerance, Lanczos resampling, recorded in acceptance history). Existing exact-pixel
    validation for OpenAI Codex workflows is unchanged.
- **Opt-in local decision wakeup (issue #67).**
  - Added a per-project opt-in toggle in *AI workspace → Connect AI Assistant* (*Wake connected assistant after decisions*,
    default **OFF**, stored in `cache/DECISION_WAKE.json` outside comic authority and backups).
  - Added local `127.0.0.1` long-poll `GET /agent/wait-news` and `studio.ps1 wait-news --since <next> --timeout <sec>`,
    returning a zero-authority invalidation hint (no comic text or decision notes leaked) and releasing immediately on
    decision commit, toggle OFF, or Studio shutdown without blocking `upgrade close-studios` (#76).
- **Tail-free caption and narration boxes (issue #73).**
  - Added `CAPTION` balloon style (rectangular tail-free box) in the lettering engine, editor UI, and agent actions while
    preserving `NORMAL`, `JAGGED`, and `WHISPER` rendering unchanged.
- **Dialogue-free pages and covers (issue #88).**
  - Creating a page with an empty dialogue list (from an appointed plan, an appointed scene script, or the *New page*
    form) now creates a normal 0-balloon draft using the accepted artwork and its panel geometry — with no extra opt-in
    flag, no placeholder dialogue, and no automatic approval — while preserving all existing dialogue-ID validation when
    dialogue is supplied. Covers and wordless pages participate in preview, review, lettering/edit (including later adding
    dialogue via #78), book numbering, and export.
- **Replace artwork while the lettering editor is open & native confirmation window (issues #89, #90).**
  - Creators can now preview and apply an accepted artwork replacement while Studio's managed lettering editor stays open:
    intervening edits are detected via `expected_state_hash`/`expected_revision`, Studio cleanly pauses, applies, and
    auto-restarts its managed editor (refreshing the embedded editor view) with failure recovery if apply fails, while
    external standalone editors continue to be refused with `CLOSE_THE_LETTERING_EDITOR_FIRST`.
  - Replaced the clipped confirmation-phrase text box in the artwork replacement sidebar with Studio's strict native
    desktop confirmation window (`ask_human`, zero phrase bypass, refusing with `NOT_CONFIRMED_BY_HUMAN` on Cancel).
- **Page-scoped dialogue editing (issue #78).**
  - Added `DIALOGUE_REVISION/v1` records (authored by HUMAN or proposed via `page.propose_dialogue_revision` and confirmed
    in the Inbox) to add, replace, or remove dialogue lines on an existing page without rewriting the appointed story or
    erasing `INITIAL_STATE.json` or unaffected balloon layout.
- **Combined revision and source review (issue #79).**
  - Added a read-only *Combined Revision & Source Review* panel in Pages (`page.combined_review`) showing page preview/diff
    alongside affected source document diffs and Inbox decision dependencies, plus `document.propose_from_page` to create
    a candidate script version (never auto-appointed; every authority decision stays separate).
- **Withdraw superseded requests & request changes on work order results (issues #82, #83, #84).**
  - Added `decision.retract` so assistants can retract their own unanswered Inbox requests additively (never deleting history).
  - Added `REQUEST_CHANGES` (`CHANGES_REQUESTED`) on work order result reviews with `workorder.draft_revision_notes`,
    panel-scoped `PANEL_REPAIR` vs full `PAGE_REWORK` selection, and one-click linked follow-up work order preparation
    (`predecessor=<id>`). Updated `studio/docs/IMAGE-METHOD.md` and `studio/AGENTS.md` to present the first usable full-page
    preview before extra creative attempts and to separate measured checks from visual review observations.
- **Build new-page lettering from an appointed scene script (issue #85).**
  - Added deterministic `page.parse_script` marking each line `CONFIDENT` or `NEEDS_REVIEW` without guessing, and
    `page.add` support for binding new-page dialogue to an appointed scene-script document SHA-256.
- **Rebuild a draft page without shifting book numbers (issue #87).**
  - Added `replace_page=<PAGE_ID>` on `COMPOSITION_PROPOSAL` / `PAGE_ARTWORK_FROM_DIRECTION` to create unnumbered alternate
    drafts (`<PAGE_ID>_ALT_<n>`), side-by-side comparison (`page.alternates`), and single-decision promotion via
    `pages.propose_alternate_swap` (`PAGE_NUMBERING`) keeping later book numbers and history intact.
- **Close Studio safely from the upgrade workflow (issue #76).**
  - Added lightweight `/api/status` dirty-tab/task tracking and `upgrade close-studios --home <dir>` with one native
    confirmation dialog naming every running Studio, closing only idle clean sessions and refusing busy or dirty tabs by name.
- **Beta fixes from practical use (issues #75, #77, #81, #86).**
  - Fixed Windows upgrade snapshot/folder handling, lettering/work-order edge cases, `run.add_attempt` / production run
    tracking, and Inbox/UI reliability reported in beta testing.

## 0.8.0-beta.1 — The Comic Export Update (public pre-release)

Get the comic out of the Studio, and a round of fixes from GitHub feedback. The comic format is unchanged.

**Validated with simulated people and synthetic comics only:** two qualification runs, each on its own fresh installation
of the exact ZIP, 586 tests in 73 units, all passed, none skipped. Export and the other changes have not yet been used by a
real person or a real Codex conversation.

- **Export** (issue #64). *Export…* in Pages and in the Reader.
  - The whole comic, positions such as `1-4, 7`, or the pages you ticked, in the appointed book order.
  - The working version, approved pages (SELECTED) or final pages, with or without lettering.
  - PDF, CBZ, PNG images or JPEG images, made from the 400 dpi pages the Studio already rendered and checked, trimmed or
    with the bleed.
  - Before you export, each page shows whether it is ready or left out and why. A lettered page is never replaced by the
    bare artwork. Findings never stop an export.
  - Into a new folder in `Sandwich exports` beside the comic, never overwriting, with names in reading order. Only the
    pictures go into the files. *Download* and *Show in folder*. No page, decision or history changes.
  - A PDF is an ordinary digital PDF; it is not checked for print production.
- **Download single pictures.** Beside the page viewer (the version shown, at full quality), and in Visuals, the
  Creative Archive and work order results.
- **Approve several pages at once** (issue #62). Tick pages in the strip, look at their previews, and approve them as
  SELECTED with one window. Each is checked again and recorded on its own; a page that changed, or has findings to
  accept, is not approved this way.
- **Keep several findings on purpose in one step** (issue #61), each recorded on its own, and *Explain* for each finding
  in the lettering editor.
- **Reference rulings no longer form one chain** (issue #63). A ruling no longer makes the open requests about other
  characters, places or roles stale; one in the same slot (the same entry and role) or on the same picture still does.
- **A faster Inbox** (issue #65). The Inbox read the whole character library again for every open request about a
  picture; it now reads it once. On a synthetic comic with 90 decision records, 10 of them open, listing them went from
  about 0.63 s to 0.2 s. After you answer, the Inbox is refreshed first and says so.
- **Faster lettering edits by an assistant** (issue #66). Before an agent edit, the page was laid out once more with every
  font file checked again for each line the text wrap tried: on a page with bold or italic words, more than a thousand
  file checks for one edit, slow on a busy disk. That layout now checks each font once; the edit itself still checks
  every font before it saves. On a synthetic page, one such edit went from about 5.6 s to 1.8 s.
- **What was decided, for the assistant** (issue #67). `decision.news` lists what you decided since your assistant last
  looked (answers and batches, each once and in order), so it can continue when you come back to the conversation. It
  is only a record: it grants no permission, and the assistant checks each answer first. The Studio cannot wake a Codex
  conversation by itself; nothing is sent anywhere.
- **A new page says which planned text it did not place** (issue #69). Only spoken dialogue becomes balloons. A new
  page now lists the lines it placed and the captions, narration, sound effects or signs that its page plan notes or
  the page direction ask for on that page, so that you add them yourself instead of finding a gap later.
- **Tails without a hook** (issue #68). A tail whose tip turns sharply towards its speaker curled back just before its tip.
  Its last stretch now turns at most 45° from the way the tail comes in, so it tapers smoothly; other tails are drawn
  exactly as before. Saved previews and approvals are not changed; such a page looks different when it is next drawn.
- **Several comics and their AI conversations across an upgrade** (issue #71). The Studio is upgraded once per home;
  preflight lists comics in the home folder that were not given. A conversation from before the upgrade is refused
  before anything changes. From this version on, the refusal names the active version, the program folder to use and
  how to reconnect (the HUMAN presses *Connect Codex* and pastes the message into the same conversation); a conversation
  still on 0.7.0-beta.1 gets that version's shorter `NOT_THE_ACTIVE_VERSION`, and with the new program folder
  `CONNECTION_VERSION_MISMATCH`, which says how to reconnect. The same after a rollback.
- **Preflight checks the planned snapshot folders** (issue #48): `upgrade preflight --snapshot "<folder>"` says when a
  folder exists already or its path is too long, and by how much, before anything is made.
- **The welcome screen says what can be opened** (issue #7): a Sandwich Studio comic folder or backup, and how to bring
  in material made with other programs.

## 0.7.0-beta.1 — The Creative Workspace Update (public pre-release)

A redesigned Studio: a creative workspace in which every step of making a comic can be done by you, without an
assistant, and AI help stays optional. Where everything is: `studio/docs/WORKSPACE.md`. The comic format is unchanged
(`UPGRADE.md`: what 0.6.0-beta.3 can read after 0.7.0-beta.1).

**Validated with simulated people, a scripted browser and synthetic comics only.** The redesign has not yet been
evaluated by a real person, and no real Codex conversation has used its new screens.

- **A workspace shell.**
  - A left rail with task-oriented destinations: Overview, Inbox, Story, Visuals, Pages (with Production), Library,
    Archive, AI workspace (with Work orders), Reader, Settings and Guide.
  - A top bar that shows where you are, the lettering editor and save status, and the theme.
  - `Alt+1` … `Alt+0` go to the main destinations. A skip link and visible focus are included.
- **Overview.** Where the comic stands, read from its own records:
  - the page to continue;
  - pages final and approved;
  - decisions waiting;
  - the book as pictures;
  - what needs you;
  - the story.

  An empty comic gets start-anywhere choices instead.
- **Themes.** A shared visual system with a dark theme by default and a light theme. The choice is kept in the browser.
- **The Inbox** (issue #50), formerly Decisions.
  - Requests are grouped, can be filtered and searched, and each says in plain words what happens if you say yes.
  - Select several and confirm them with one window on your desktop. Each is still checked again and recorded on its
    own; one that changed since you looked is skipped, and nothing is decided for it. A batch record keeps the exact
    selection and every outcome (`reviews/decision-batches/`).
  - What depends on seeing a result first, or would change a whole chain (FINAL, a story source, accepting a work
    order result, a new numbering, an unlock), is answered on its own, and the Inbox says why.
- **Decide directly.** Appointing a document version, ruling on a reference and renumbering the book are decided where
  you look at them, with one window and no round trip through the Inbox. For documents and rulings, "Decide later"
  puts them in the Inbox instead.
  The record is the same as for any other decision.
- **Arrange the book** in Production: move pages earlier or later, then renumber with one decision. Pages keep their
  ids.
- **Pages, artwork first.**
  - The strip of the book on the left, with thumbnails, states, a filter and search; it can be hidden.
  - The page itself in a large viewer: fit, zoom with the wheel, buttons or keys, pan by dragging or with the arrows,
    double-click for actual size, and full screen.
  - Compare any two versions side by side or with a slider: now, approved, final, the artwork alone, earlier artwork,
    and every saved revision.
  - Everything you can do with the page is in a details panel beside it, which can be hidden; all earlier controls
    are kept.
- **A new page from your own artwork**, without an assistant: choose the image, name the page and tick the lines of
  the story that belong on it. It is a draft; nothing is approved.
- **Write the story yourself.** Title, premise, synopsis, characters, and scenes with their text and lines, in reading
  order. Each save is a new version beside the current one, with every difference shown. You appoint it with one
  decision, without typing a phrase. Lines keep their ids when you edit them, so pages keep them.
- **Library.** Documents with a kind filter and search, and a reader with every version. Write a new version, make
  one current directly, or decide later in the Inbox. New documents, including CANON, can be written here.
- **Visuals.** Characters, groups, places and props as a gallery with a filter and search.
  - Each one has its pictures, with their roles, statuses and your rulings.
  - Add your own designs, sketches and references; each starts as a candidate.
  - Make new characters, places, props and groups here.
  - Prepare a creative experiment for Codex from here; preparing it authorizes nothing.
- **Work in progress** (issue #52). Backups, batches of decisions, handoff packages, work orders, prepared batches,
  new pages, renumbering and starting the lettering editor are acknowledged at once. Each shows its step and how long
  it has been running, is never started twice, and ends with a clear result or failure. Nothing shows a made-up
  percentage.
- **Lettering inside the Studio.** The complete lettering editor of a page opens in the Studio's window, with every
  tool it has, next to the page selector; it can still open in its own tab. Only the Studio that started it may show
  it in a frame.
- **The view follows the comic.** When an assistant, another window or you change something, the open view is drawn
  again: never while you are typing or have unsaved text there (then it says so and you choose).
- **Ask Codex from where you are.** From a page, a character or the AI workspace: a message with exactly what you are
  looking at, to copy into your Codex conversation. Copying decides nothing.
- **AI workspace.** Whether Codex is connected, and the work orders in progress with their state in plain words.
- **Work orders, Archive and Reader.** Authorizing and accepting need no typed phrase (the window on your desktop
  confirms). The Archive is a gallery. The Reader has full screen and the book as thumbnails.
- **Nothing removed.** Every earlier view and control is still reachable, as a compatibility view under its new
  destination:
  - Connect Codex, Start Layer 1 and new AI chats are in the AI workspace;
  - Back up, Other comic and Close Studio are in Settings;
  - Start is now the Guide.

## 0.6.0-beta.3 (public pre-release)

Creative development and the Creative Archive (`studio/docs/CREATIVE-DEVELOPMENT.md`). A comic can start with nothing
but an idea. Story, style, characters and concept art are developed in the Studio, and exploring stays possible
throughout. The comic format is unchanged (`UPGRADE.md`: what 0.6.0-beta.2 can read after 0.6.0-beta.3).

**Validated with simulated people and stand-in pictures only.** Making creative images with a real Codex is to be
validated in practical beta use. No image tool was called in its development.

- **Creative images without a page:** the work order `CREATIVE_IMAGE`, for style experiments, character designs,
  identity master candidates and concept art.
  - It takes a brief (the note), a purpose, an optional library subject, a cast and up to 8 earlier images to work from.
  - It is bound to no page and no story version. The usual authorization, validation and acceptance by the HUMAN apply.
  - The results are kept in `assets/creative/`, accepted or rejected, and never reach the library, CANON or a page by
    themselves.
- **From exploration to the library:** `reference.add … work_order=<WO>` takes an accepted creative image into the
  library as a CANDIDATE that records its origin.
- **The Creative Archive:**
  - It is on by default. Its automatic entries come from the existing records: creative images, artwork alternatives,
    document and idea versions, the HUMAN's decisions and checkpoints.
  - Agents keep developments explicitly (`archive.keep`, `archive.note`, `archive.collect`), and their text is labelled
    as theirs.
  - The HUMAN curates under **History**: keep, notes, exclude or include, collections, and switching automatic
    archiving off and on.
  - It is written once, hash-chained, and part of backups. It is never creative authority.
- **Bonus material:** a context handoff can carry one archive collection (`archive/<COLLECTION>/`, pictures without
  metadata), for editorial curation by Layer 1. Nothing is cleared for publication.
- **HUMAN decisions after review:**
  - The archive stays on by default for new and existing comics.
  - While it is off, an agent still archives a particular item when the HUMAN explicitly asks (`at_human_request=true`,
    recorded as the HUMAN's request, not verified).
  - Rejected page artwork and other rejected page-production results are archived with their work order, page, the
    HUMAN's reason and the agent's record.
  - The creative methods are recommendations: a comic may start from a story, a style, a character, a world or anything
    else.
- **Agent instructions:** the startup message, the Layer 1 prompt, `AGENTS.md`, `IMAGE-METHOD.md` and `MASTERS.md` name
  these capabilities. The outdated statements that image generation is not available are corrected.
- **Fix:** *Add idea* and *Record checkpoint* in the Studio were refused by the Studio's own writer lease (agents were
  not affected).

## 0.6.0-beta.2 (public pre-release, earlier)

A corrective beta after a project-agnosticism audit: the Studio provides the creative environment, and each comic
provides its own creative identity. No legacy characters, places or plot were found in the product; these defaults
were corrected. The comic format is unchanged (`UPGRADE.md`: what 0.6.0-beta.1 can read after 0.6.0-beta.2).

- **The Connect Codex message** and the project's agent note now say that an operation that changes something needs
  `project_id=<the project id>` and `"instruction=..."`, and a read needs neither. The refusal (`PROJECT_ID_REQUIRED`)
  is unchanged.
- **Art first** is the recommended default in page artwork and rework work orders, not an absolute rule: where the page
  direction or the HUMAN's note asks for text in the art (drawn sound effects, hand lettering), Codex follows it and says
  so in its record (`studio/docs/IMAGE-METHOD.md`).
- **A new page** of a project with no numbered page is `PAGE_<number>` (`PAGE_001`), as everywhere else (was
  `BOOK_PAGE_<number>`).
  Later pages still follow the prefix of the nearest page.
- **The FINAL confirmation** no longer carries a legacy process name: new FINAL records use
  `APPOINT_FINAL_FOR_EXACT_SELECTED_PAGE` and the scope `FINAL_PAGE_HUMAN_DECISION`. The earlier phrase is still
  accepted, and earlier records are read unchanged.
- **Docs:** the principle is in the README and both `AGENTS.md` files; the welcome page and the README name the one page
  format of this beta before a comic is created; PAGE-PREPARATION.md says which heading forms the Studio reads and uses
  neutral examples; DOCUMENTS.md explains the optional `SYSTEMS` canon category.
- **Publication status:** the About screen, the start status, the program README, PHASE_NOTES.md, the licence policy,
  THIRD_PARTY_NOTICES.md and the distribution manifest no longer say that the beta is not published. The licence terms
  and third-party attributions are unchanged.

Planned for a later beta (known limits of this one):
- **Page formats:** one page format is supported (US comic book, 6.625 × 10.25 in, previews at 400 dpi); other formats
  are to be configurable per comic.
- **Chapter page maps:** a page map must list the book from page 1; a page map for one chapter or volume on its own is
  refused (`PAGE_MAP_PAGES_NOT_IN_ORDER`).
- **Long Windows paths:** past the Windows path limit, `page.add` can refuse with a missing file (`PAGE_NOT_CREATED`)
  instead of saying that the path is too long. Keep the comic's folder path short.

## 0.6.0-beta.1 (public pre-release, earlier)

The first release in which the Studio carries the whole creative production workflow: from the story and the page
direction to Codex image work orders, repairs, borders, lettering and approval, with the master library and canon
checks around it. It also carries the image-generation method recovered from the production practice before the Studio.
The comic format is unchanged (`UPGRADE.md`: what 0.5.0-beta.3 can read after 0.6.0-beta.1). The changes since
0.5.0-beta.3, newest first:

- **Creator tools** (`studio/docs/CREATOR-TOOLS.md`): *Story at a glance* (scenes, scripts, the book page by page with
  its draft and *Continue editing*); *working ideas* (a NOTE, never appointed); what a document appointment would change
  (`document.impact`, also in the Decisions card); *Sources of truth* in Production (`project.index`); a page's
  *History and checkpoints* (`page.timeline`, `page.checkpoint`: a named reference, no approval); and the **Reader**,
  the book in its order.
- **CANON checks** (`studio/docs/CANON.md`): `canon.status` and *Check canon* in Production list every CANON document by
  category with its CURRENT version, candidates and superseded versions. The one appointed CANON VISUAL document is the
  style authority: image work orders get it, bound by its version. `canon.sweep` says who is on each page and scene and
  whether the library has them; `page.set_cast` sets a page's visible cast; `master.link_source` links a library entry
  to a section of a document version.
- **The master library** (`studio/docs/MASTERS.md`): groups, locations and props beside characters (`master.add`); a
  cast may name them, and locations and props reach image work orders after the identities and LOOKs. The HUMAN rules
  on reference files in the Masters view (approve, select, reject, fits the style or not), confirmed under Decisions
  (`REFERENCE_RULING`), kept as an append-only chain; a rejected file is never given to a work order, and the file in
  use for a role is the one last selected or approved. `reference.from_page` makes a continuity reference from a panel
  of an earlier page, with its provenance.
- **Panel borders and panel size** (`studio/docs/PANEL-BORDERS.md`): a work order `PANEL_BORDER` asks Codex for the border
  of one or more panels, one image call per panel, from a frozen crop and mask of each. Each panel is judged on its own;
  on the HUMAN's acceptance only the pixels inside each mask are kept, and `borders.apply` puts them into the page's
  border layer as a new draft revision that Undo takes back. A border style catalog (`border_style.add`, `.list`) gives
  Codex a look and an intensity; a size-only fit can be allowed. *Panel size* in the lettering editor
  (`lettering.panel_scale`) shows a panel's art at 25 to 100 percent in its slot. The artwork is never changed.
- **Lettering editing** (`studio/docs/LETTERING-EDITING.md`):
  - *Reset to defaults* for a balloon, with locked components kept.
  - *Several balloons*: one change (reset, text style, balloon style, size, lock) for the ticked balloons, previewed and
    saved as one revision that one Undo takes back.
  - *Place automatically*: deterministic, mechanical placement of the balloons nobody placed.
  - *Line breaks…*: the checked line-break options of a balloon, and choosing one.
  - *Check lettering consistency* in Production: differences within and across pages, and spacing in the text, as
    advice.
- **Production state and batch preflight** (`studio/docs/PRODUCTION-STATE.md`): a new **Production** view and
  `production.state` list every book page with its stage, approval, work orders and runs, compiled from the records.
  **Check pages** (`production.preflight`) checks a set of pages for one kind of work order without stopping at the first
  problem, and gives each ready page its closure: exactly what its work order would be bound to. **Prepare work orders
  for the ready pages** (`workorder.prepare_batch`) prepares one per ready page; each still needs the HUMAN's
  authorization. Runs are shown in the Studio, with their ART images.
- **Renumbering and page insertion** (`studio/docs/PAGE-NUMBERING.md`): `pages.insert` and `pages.renumber` propose a new
  book numbering, which only the HUMAN confirms (decision `PAGE_NUMBERING`). Pages keep their ids; the confirmed
  numberings are kept as epochs, the crosswalk between numberings. Page maps and direction packs written for the
  earlier numbering stop the pages that moved until the HUMAN appoints versions for the new one.
- **Repair source** (`studio/docs/IMAGE-METHOD.md`): a panel repair with a region can name an earlier artwork of the page,
  or an ART file of a run attempt, to repair the region from. The current artwork stays the target.
- **Region proposals for a page** (`studio/docs/PRODUCTION-WORK-ORDERS.md`): a work order `PAGE_REGION_PROPOSAL` in
  which Codex proposes speaker targets and protected regions from the page artwork (`REGIONS.json`, in artwork pixels,
  checked against the panels and targets). After the HUMAN accepts it, `regions.apply` puts exactly those regions into
  the lettering as a new draft revision that can be undone. It replaces only placeholder targets and earlier proposals,
  and findings against the regions are advice.
- **Creative documents in the Layer 1 handoff:** PROJECT-STATE.json and CREATIVE-CONTEXT.md list every creative document
  with its CURRENT version and who appointed it. A new option (*Also include the creative documents*, `--documents`,
  `documents=true`) adds the text of each CURRENT version, cleaned and capped like the story text, so that a new Layer 1
  conversation has the scripts, canon, page maps and page directions.
- **Page direction packs with scenes** (`studio/docs/PAGE-PREPARATION.md`): checked against the structure of real
  production packs. A scene heading over page headings now gives each of its pages a scene context. Before, the first
  scene's heading was read as part of the common part, and later scene headings fell into no section. The common part ends
  at the first scene. Text in no section, such as a record after the last page, is named with its lines and size
  instead of being dropped silently. PAGE_DIRECTION.md carries the scene context in its own section, marked as not
  image prompt text.
- **Import contract for an existing lettering page** (`studio/docs/IMPORT-CONTRACT.md`):
  - New commands `page import-check` and `page import-existing`, and agent operations `page.import_check` and
    `page.import_existing`.
  - A page lettered elsewhere, prepared as an import package, arrives as a `TEST_ONLY` draft in `WORKING` state. It
    goes through the editor's own validation and face qualification first, and with a reference it must draw its
    lettering byte for byte as it did in its source.
  - Every file is hash-bound. Evidence may use the canonical-LF text convention, and the historical CRLF exception
    only for historical records.
  - A binding to a live path, a link or an undeclared binding is refused.
  - One documented research record conversion is recomputed on every import.
  - History (earlier approvals, selections, FINAL records, appointments, versions) is recorded as evidence, with its
    roles, relations and evidence quality, and never becomes a Studio decision. Missing or conflicting evidence stays
    an open question.
  - A failed import leaves the project as it was, apart from the content-addressed artwork copy.
  - The feedback check treats import packages as comic material.
  - Found while importing a real page with connected balloons: the import's editor check now binds the Studio's Node.js
    as the editor does, so like the editor every import needs it (a page with connected balloons was refused with
    `NODE_REQUIRED_FOR_CONNECTED_BALLOONS`); a dialogue
    binding written by an older editor may leave out its page id; a binding to the artwork is its path and hash, so a
    record that also gives the artwork's dimensions is no longer refused.
  - Provenance references: a historical reference kept inside the byte-for-byte dialogue binding (its source script, a
    closure, a predecessor) is declared in the package under `provenance_references`, recorded as inactive and never
    followed. It must be a relative path and may never be inside the parts the Studio reads (`entries`, `story_source`);
    every other undeclared reference is still refused.

- **The HUMAN has the final creative authority.** Every creative finding is advice, HARD ones included (balloon and
  tail collisions, protected regions, panel bounds, text overflow): the Studio shows and explains it, and the HUMAN may
  approve the page anyway after confirming that they saw it; the approval records the findings as acknowledged, not
  resolved, and the findings stay. A HARD finding can be kept on purpose in finding review. Only a technical finding
  (the page uses something this version cannot draw), security and authorization checks still stop an action. Review
  versions made before keep their record and are read under the new rule. Agents still cannot acknowledge findings or
  approve.
- **Image method: references, limits and repairs** (`studio/docs/IMAGE-METHOD.md`): the reference practice that held
  up in production before the Studio, as method and in the work orders. An image work order takes a `cast` and the image
  tool's `reference_limit`: Codex gets the characters' identity files (approved or selected first) and named LOOKs, in a
  fixed order with a legend line per image. Over the limit, identity files of two characters share a neutral reference
  sheet; nothing is dropped, split or resized, and a plan that cannot fit is refused for the HUMAN to decide. A repair
  names only the characters in its region, or none. `PANEL_REPAIR region=` bounds a repair: on acceptance only the region
  is taken from the result into a copy of the page artwork, and the record says what the result changed outside it.
  The agent rules now allow image generation only as the image work of a work order the HUMAN authorized.
- **Composition proposals and working-art acceptance** (`studio/docs/PAGE-PREPARATION.md`): the work order
  `COMPOSITION_PROPOSAL` has Codex propose a page layout (a sketch and its panel boxes, as many as the page map row);
  the HUMAN's acceptance approves it, and the image work order for the page then draws to it. `page.add work_order=`
  makes the new page from the working art the HUMAN accepted, takes the panels from the approved composition, and
  records the work order, the HUMAN's acceptance event and the composition with the page.
- **Page direction and next-page preparation** (`studio/docs/PAGE-PREPARATION.md`): page direction packs as
  versioned `PAGE_DIRECTION` documents whose page sections direct pages once the HUMAN appoints them;
  `page.prepare_next` (and **Check preparation** in the Work orders view) shows what a book page would be drawn from,
  with blockers; the work order `PAGE_ARTWORK_FROM_DIRECTION` has Codex draw a new page from it, bound to that
  preparation, and the accepted image becomes an artwork candidate for `page.add`. `direction.list` lists the packs.
- **Production work orders** (`studio/docs/PRODUCTION-WORK-ORDERS.md`): `PANEL_REPAIR`, `PAGE_REWORK` and
  `ARTWORK_NORMALIZATION`, carried out by Codex under a work order the HUMAN authorized. The result is one image of the
  page artwork's exact size plus a text of what was done, checked by the product. After the HUMAN accepts it,
  `artwork.replace work_order=…` puts it on the page and records the artwork successor with the HUMAN's acceptance, and
  `run.add_attempt` archives the try. The Studio's Work orders view has a note field for the request.
- **CANON store** (`studio/docs/DOCUMENTS.md`): CANON documents by category (STORY, CHARACTERS, SYSTEMS, WORLD,
  VISUAL), versioned with HUMAN appointment like every document; import keeps the bytes and imported labels
  (`document.create category=…`, `document.list category=…`, `document list --category`).
- **Production runs and attempts** (`studio/docs/RUNS.md`): an append-only archive per page of the tries at it, each
  attempt with its art, receipts, work order, QA, review and past HUMAN approval documents, hash-chained and never
  overwritten (`run.list`, `run.show`, `run.create`, `run.add_attempt`, `run.import_check`, `run.import`; CLI `runs`).
  A Studio attempt comes from a work order of the page; imported runs are read-only history and keep their hashes.
  An agent's artwork replacement under a HUMAN authorization (`artwork.replace authorization=…`) now writes the artwork
  successor, with the authorization as its acceptance. 95 operations.
- **Dialogue extensions, dialogue successors and artwork successors** (`studio/docs/SUCCESSORS.md`): records of lines
  added to a page, a revised page dialogue, or a successor artwork, made from a document whose CURRENT version the HUMAN
  appointed, and checked with the lettering core's own validators (`extension.create`, `successor.create_dialogue`,
  `successor.create_artwork`, `authority.list`; 89 operations). The script is never rewritten, and no page appoints a
  record. The appointed order must name the page and quote the lines, or name the artworks. A replacement of the artwork by
  the HUMAN now writes an `ARTWORK_SUCCESSOR/v1` with its evidence and the regions it kept.
- **Finding review in the lettering editor** (`studio/docs/FINDING-REVIEW.md`): the HUMAN can keep a warning on
  purpose and reopen it. The decision is part of the draft (history, undo, redo), goes stale when the finding or its
  balloons change, accepts no page and waives no check. An agent cannot review; `lettering.show` gives each finding's id
  and review state. A decision counts only when the draft's own history shows the HUMAN made it; decisions that came
  with a page or from an earlier checker are carried unchanged and listed.
- **Masters with roles** (`studio/docs/MASTERS.md`): several files per character, each with a role (for example
  IDENTITY, DESIGN), a status (CANDIDATE, SELECTED, APPROVED) and where that status came from; all are shown, none is
  chosen. The masters catalog is extended, never replaced; a shared file is stored once. An agent adds only candidates
  (`reference.add role=…`); SELECTED and APPROVED come only from an import (`master.import`, `master import`), as imported
  labels with their source. 85 operations.
- **Documents** (`studio/docs/DOCUMENTS.md`): versioned scene scripts, story bible, outline, scene and page maps, project
  documents, notes and CANON documents.
  - Every version is kept byte for byte; an edit is a new version. Line differences between versions.
  - Only the HUMAN appoints a version as CURRENT, under Decisions (new decision `DOCUMENT_APPOINT`); the Studio's
    **Documents** view reads, compares, saves an edit as a new version and asks to appoint.
  - Import of existing versions (`SANDWICH_DOCUMENT_PACKAGE/v1`, the import contract's package rules); an imported CURRENT
    label is recorded as an imported label, never as a new decision, and never replaces an appointment.
  - Page maps are read from their table; a page can be linked to the script version its dialogue came from, and an
    appointment shows exactly the pages whose dialogue would no longer match.
  - Agent operations `document.list`, `document.show`, `document.read`, `document.diff`, `document.page_map`,
    `document.consequences`, `document.import_check`, `document.import`, `document.create`, `document.add_version`,
    `document.link_page` (83 operations); commands `document import-check`, `import`, `list`, `show`, `diff`, `page-map`.
- **History store** (`studio/docs/HISTORY-STORE.md`): a comic's earlier history kept as evidence in the project.
  - New commands `history import-check`, `history import` and `history show`, agent operations `history.import_check`,
    `history.import` and `history.show` (72 operations), and a read-only **History** view in the Studio.
  - A history package (`SANDWICH_HISTORY_PACKAGE/v1`) follows the rules of the import contract and carries evidence,
    history entries, hash-chained event logs (file name = hash, `previous` links, no gaps, head) with their version
    manifests, and draft histories in the Studio's draft format, which are replayed.
  - Kept write-once in `sources/history/`, verified again every time it is read and reported by `project.status` and
    `doctor`; changed or missing evidence is reported, never repaired. Backups and snapshots include it; the feedback
    check treats it as comic material.
  - History is never a Studio decision: nothing is approved, selected, finalized, appointed or made current.
  - Four history kinds are added to the import contract: `REVIEW_VERSION`, `DRAFT_HISTORY`, `HUMAN_ORDER`,
    `PRESERVATION_RECEIPT`.

## 0.5.0-beta.3 (public pre-release, earlier)

Identity `d565da46fec175d70539d2e1107ebda8c1cdbb06511e7139c57b2af6405aba54` (308 files).
ZIP SHA-256 `adc19fe18aaf670e9aa3c0443dfafddaa327f4acf71fb982f4b75e6493148445`.

Tested automatically on Windows 11 x64 with simulated people and a stand-in for Codex (the full qualification twice, 417
tests). Installing, upgrading and feedback with a real person and real Codex are not yet verified.

- **Feedback without a comic, after an upgrade.** `feedback check` could not say ready for a generic report in a home
  folder without a Sandwich Studio comic as soon as the folder held the checksum file of a second version or the
  creator's own material (notes, a comic made with another program), even with the permission ON. Now
  `SHA256SUMS-<version>.txt` counts as the program beside `SHA256SUMS.txt`; both, and the release ZIP, count only when
  their content has the release form, never by their name alone. An item of the creator's own that Codex gives with
  `--source` is treated like a `--source` anywhere: its name counts as private and its contents are not read. A
  `--source` whose names show a Sandwich Studio comic, backup or handoff (also inside a ZIP), a link, an archive the
  check cannot look into, a file or folder that cannot be read or more than 20000 entries still fails closed, and so
  does everything not given with `--source`. The release ZIP counts only when it holds exactly the files its manifest
  lists.
- The name of a `--source`, of the home folder, of the user folder and of another item in the home folder no longer
  counts only as a whole: every word of it that is not a number, not shorter than three letters and not a generic folder
  or product word counts on its own and with its neighbours ("StarlitSaga migration evidence" also blocks `Starlit`),
  a word with digits counts as written (`Zone42`), and so do the parts of a comic's folder, name and titles. Names are
  compared in Unicode NFC form, so a decomposed name from a Mac matches.
- Invisible characters no longer hide a name, a token, a key, a path or an e-mail address, also inside a single word
  (`Star` + soft hyphen + `litSaga`): for the comparison only, the check leaves out Unicode's format and
  default-ignorable characters and control characters, and reads tag characters as the letters they spell. The draft
  is not changed. A name found only that way must be rewritten; the HUMAN cannot allow it. Names are also compared as
  GitHub shows the draft's HTML comments, tags, character references and emphasis marks inside a word
  (`Star&shy;litSaga`, `Otti**lie**`). A direction override, embedding or isolate, HTML that sets a direction, or a
  direction mark (or a run of them) between letters of the other direction, also written as a character reference,
  which can show letters in another order than they are written, makes a draft not ready either.
- A ZIP or archive under another name inside a `--source` (`story.dat`, a `.zip.part` download) is found by its first
  bytes and fails closed like one with its usual name; so does a file that cannot be opened or is not an ordinary file.
- The upgrade prompt and `UPGRADE.md` keep an earlier `SHA256SUMS.txt` and save the new one as `SHA256SUMS-<version>.txt`.
- **Lettering editor: a resize in the editor is no longer refused on a busy machine** (issue #9). Each edit in the open
  editor must finish within 3 seconds. Before, most of that time went to checking the same font files again for every
  line the wrap search tried (about 300 times for one resize, slower when the disk and processor were busy), so a resize
  could be refused with `REFLOW_TIME_LIMIT` while the same edit through Codex (30 seconds) succeeded. Each font face is now
  checked once per edit and again just before the edit is saved; a changed font, licence or qualification file is still
  refused. The time limits are unchanged, and so is what the editor saves; the drawing engine and its font qualification
  receipts are untouched, so no comic needs to renew a receipt.
- The comic format is the same as in 0.5.0-beta.2.

## 0.5.0-beta.2 (public pre-release, earlier)

Identity `31544f182c2f4d0a3fba22fdd960a293436e402e624f7822e8792d42b4dad7c0` (307 files).
ZIP SHA-256 `43ae333be8cd138603bab996d84ff1191ab54272b6290e859938564086fdb723`.

Tested automatically on Windows 11 x64 with simulated people and a stand-in for Codex. A real Codex has only checked an
existing 0.5.0-beta.1 installation and the release state, without changing anything; installing, upgrading and feedback
with a real person and real Codex are not yet verified.

- **Product feedback with Codex** (`docs/feedback/CODEX-FEEDBACK.md`): after the creator's one-time permission, Codex checks,
  cleans and submits bug reports and feature requests with the creator's own GitHub sign-in. `feedback check` (reads only)
  checks a draft for names, paths and secrets, and for the permission, before anything is submitted. A home folder without a
  comic can report a generic problem.
- **Install and upgrade with Codex**: the README has two prompts side by side. Both find the newest published release
  themselves and check its SHA-256 and product identity; the install prompt stops when Sandwich Studio is already installed.
  The upgrade prompt installs beside the old version, makes a checked backup and a snapshot of every comic, switches only
  after the creator's yes, and reports how to go back.
- **Guides**: `INSTALL-HUMAN.md` and `INSTALL-CODEX.md` point to the published releases and recognise an existing
  installation; `UPGRADE.md` adds what to do with no comic yet, a backup before the upgrade and its size limits, and the
  difference between going back to an older program and restoring a comic.
- The comic format is the same as in 0.5.0-beta.1; nothing inside a comic changes.

## 0.5.0-beta.1 (public pre-release, earlier)

Identity `64e8405f62b5a07a2b03c18d9831ceb3df080ad9f88d513839e5a8b062840f4b` (305 files).
ZIP SHA-256 `66059eaf3339669feac23102ab5d546936a223a31af54400efcf1e8aa12b8638`.

Laboratory-qualified public pre-release. The new functions were tested automatically on Windows 11 x64 with simulated users
and a deterministic stand-in for Codex. This release has not yet completed its intended real-user + real-Codex installation
pilot.

- **First page**: with no comic yet, the browser shows *Create a new comic* and *Continue an existing comic*. A new comic is
  made in a hidden folder and then given its name. *Other comic* in the Studio opens this page again; `open --welcome` too.
- **Backup and restore**: *Back up* writes one `.zip` with the whole comic into `Sandwich backups`; `backup make`,
  `backup inspect`, `backup restore`. A backup is checked before anything is unpacked and always becomes a new folder;
  nothing is merged or overwritten. A backup is reported as made only after it passed the same checks as a restore; a
  comic that a restore would refuse gets no backup (`PROJECT_NEEDS_ATTENTION`) and is not changed.
- **A comic from elsewhere**: *Continue an existing comic* or `import` makes a checked copy in the home folder; the original is
  only read.
- **Handoff package**: a small `.zip` for a new Layer 1 chat with what is recorded about the comic, never the work itself,
  connection codes or paths. Not a backup. `handoff preview`, `handoff create`, `handoff validate`.
- **Start Layer 1**: the first message for a Layer 1 chat; for a comic with work in it, after a handoff package.
  `layer1 prompt`.
- **Continue with new AI chats**: a first message for a new Codex chat with the comic's current connection code, and a
  handoff package and prompt for a new Layer 1 chat. The Studio does not manage AI conversations and ends nothing;
  *End all connections* stays the person's choice.
- **Agent operation `handoff.prepare`** (reads only): what a handoff package would contain. 67 operations.
- **doctor** no longer creates `cache\`. It writes one temporary file in the system temp folder and, only when `cache\`
  exists, one test file there; both are removed at once.
- **Install with Codex**: one prompt in the README. Codex is started in the home folder and starts the Studio once.
- Repository tools refuse names Windows cannot use and names that differ only in upper and lower case; the manifest text of
  a new version comes from `tools/manifest_text.json`.

### Open findings

The four product findings of 0.4.0 below stay open: 0.5.0 does not change the code they are about.

### Not verified

A real person and real Codex with this version; moving a comic between two physical PCs (tested only between separate
folders on one PC); a reinstall of Windows; other machines.

## 0.4.0-beta.1 (historical private pre-release)

Identity `6c5a3e3279c998cee1d0f921e6d71c1a4eb6a53cf327bc6e5b8c8a4c99989718`.

- **Connect Codex**: one message to paste; the connection is bound to one comic, its folder and the program version, and a
  wrong comic is refused before anything is changed.
- **Review**: before and after, one sentence about the change, then approve, change something or not now.
- **Double-click start** and *Close Studio*.
- Quieter screens; technical details under *Details*.
- FINAL references are optional and recorded as not given; research notes are shown and recorded separately from accepted
  warnings.
- The 66 agent operations are kept.

### Open findings

| | Severity | Finding |
|---|---|---|
| 1 | minor (0.4.0) | Ctrl+C during an agent operation, with the lettering editor closed, can end it: a preview is not saved, or a change **is saved but reported as failed**. The draft stays consistent |
| 2 | minor (0.4.0) | The sentence about the change can name a new stacking order or connection when nothing visible changed |
| 3 | minor (historical) | Recovery of a project of 0.3.2 after two crashes in a row has an unhandled edge case |
| 4 | minor (historical) | When a story source was confirmed but its event could not be written, the error misleadingly suggests that it was not |

Smaller observations: a second Ctrl+C ends at once and this is not documented; an artwork upload can begin while the
Studio closes; the words about a first version; two simultaneous requests to end the editor.

### Wording to update in the next version

The guides inside `studio/` are frozen with the candidate. They do not mention the later private pilots (README), one calls 0.2.0
the previous version, some still describe stopping with Ctrl+C next to *Close Studio*, and one test holds a literal
bidirectional control character that GitHub points out.

### Not verified

A real person and real Codex with this version; a double-click in Explorer; closing the console window, signing out or power
loss; network or cloud folders; another machine.
