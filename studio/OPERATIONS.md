# Operations

All commands run from the product folder: `.venv\Scripts\python -m sandwich_studio <command> …`.
Output is JSON on success. A failure prints `sandwich-studio <command>: <CODE>: detail` (some codes have no detail) and exits with code 2.
Exceptions: `doctor` exits with 1 when `overall` is `BLOCKED` (its JSON says why), and `serve` prints
`sandwich-studio: cannot start: <CODE>: …`.
Commands marked **lease** need the Studio to be closed on that project (one writer per project).

## Setup

| Command | Does |
|---|---|
| `doctor [--project P] [--port N]` | diagnostics (`INSTALL-CODEX.md` §3); `P` may be a relative or a whole path. It writes one test file in the system temp folder and, only when `P\cache\` exists, one there; both are removed at once. It never creates `cache\` |
| `init --project P --id ID --name NAME` / `init --demo --project P` | new empty project / the fictional demo; also writes `SANDWICH-STUDIO.md` and `AGENTS.md` into the new project |
| `open [--project P] [--home H] [--port N] [--no-browser] [--welcome]` | what `Start-Sandwich-Studio.cmd` runs: name the comic and version, start the Studio once, show it in the browser. With no comic in the home folder (and no `--project`), or with `--welcome`, it shows the first page: *Create a new comic* or *Continue an existing comic* |
| `serve --project P [--port 47870] [--editor-port N]` | start the Studio on 127.0.0.1 |
| `version [--install DIR]` | name and verify this or another program folder (reads only) |
| `project-note --project P --connection CODE [--create-agents]` | write `SANDWICH-STUDIO.md` (and `AGENTS.md` only if there is none); never overwrites |

## Upgrade (see `UPGRADE.md`)

| Command | Does |
|---|---|
| `upgrade verify-package --package DIR --expect-identity HEX` | check an unpacked release (reads only) |
| `upgrade preflight --from OLD --project P` | what would happen (reads only); exits with 1 when `BLOCKED` |
| `upgrade snapshot --project P --to DIR` | **lease**; verified copy into a new folder |
| `upgrade select --home DIR --from OLD --project P --snapshot DIR --expect-identity HEX --confirm "SWITCH TO V"` | make this version active; writes only `ACTIVE_STUDIO.json`; HUMAN decides |
| `upgrade verify --project P --snapshot DIR` | compare (reads only): `IDENTICAL`, `EXPECTED_PROJECT_CONTENT_CHANGE`, `RECOVERABLE_INCOMPLETE_TRANSACTION`, `UNEXPECTED_APPLICATION_CHANGE` or `INTEGRITY_OR_MIGRATION_FAILURE`; the last three exit with 1 |
| `upgrade restore --snapshot DIR --to DIR` | copy a snapshot into a new folder |
| `upgrade rollback --home DIR --confirm "SWITCH BACK TO V"` | make the previous version active; HUMAN decides |
| `upgrade status --home DIR` | which version is active (reads only) |

## Backups, comics from elsewhere (see `PROJECTS.md`)

| Command | Does |
|---|---|
| `backup make --project P [--to FILE]` | **lease**; write a backup `.zip` of the whole comic; nothing in the comic changes (it only takes the comic's writer lock, `cache\STUDIO_WRITER.lock`). Default: `Sandwich backups\<name> <date> <time>.zip` in the folder that holds the comic. Never overwrites. Reported only after the finished file passed the same checks as a restore; a comic a restore would refuse gets no backup (`PROJECT_NEEDS_ATTENTION`) |
| `backup inspect --file F [--home H]` | what a backup holds, after every safety check; extracts nothing. With `--home`: what would collide there |
| `backup restore --file F --home H [--folder NAME] [--keep-both]` | restore into a new folder in `H`; never merges, never overwrites, never changes the backup. `--keep-both`: a separate copy when the same comic is already there |
| `import --from P --home H [--folder NAME] [--keep-both]` | copy a comic folder from elsewhere into `H` as a new, checked folder; the original is only read. A comic already directly in `H` is opened, not copied |

## Handoff packages and Layer 1 prompts

| Command | Does |
|---|---|
| `handoff preview --project P [--story-text] [--documents] [--previews]` | show the files a handoff package would hold; writes nothing |
| `handoff create --project P [--story-text] [--documents] [--previews] [--home H]` | `--documents` adds the text of the CURRENT version of each creative document (`documents/<DOCUMENT>/CURRENT.*`, cleaned like every text, at most 512 KB each and 8 MB in all); write the package into `Sandwich handoffs` in `H` (default: the folder that holds the comic); never overwrites; the comic is only read |
| `handoff validate --file F` | check a handoff package (reads only) |
| `layer1 prompt --project P [--handoff F]` | print the first message for a Layer 1 chat as plain text (not JSON): without `--handoff` the new-comic text, but only for a comic with nothing in it yet (otherwise `HANDOFF_REQUIRED`); with `--handoff` the text that continues an existing comic with that package (checked first when the file is there). Like *Start Layer 1* |

A handoff package is not a backup. It is meant for the HUMAN to attach to a new Layer 1 chat; an agent never creates
or sends one (`AGENTS.md`). In the Studio, *Start Layer 1* and *Continue with new AI chats* do the same.

## Product feedback

| Command | Does |
|---|---|
| `feedback check --draft F (--title T \| --comment) [--project P] [--home H] [--source S ...]` | before Codex submits a public issue or a follow-up comment (`AGENTS.md`, rule 13): says whether the creator's permission in `Sandwich feedback\FEEDBACK-PERMISSION.txt` is `on`, `off` or `missing`, and lists by line and column (line 0: the title) what this check recognizes as private in the title and the draft: paths, the user's folder, and the names, ids, folders and story titles of every comic in the home folder (default: the folder that holds `P`) and of `P`, with their character (also first names), scene and page names; connection codes, tokens, keys, e-mail addresses. Names also match with `-`, `_`, `.`, `+`, `%20` or nothing between their words, and without accents; the forms' headings, the title prefixes and the product's names never block. An issue title must start with `Bug: ` or `Feature: `. The permission is read beside `P` when it is given. A draft inside a comic or a `S`, a folder that looks like a comic without its project file, or names that cannot be read (a damaged comic) mean not ready. A home folder with no comic and nothing but the program (verified against its own manifest, with nothing added), its release ZIP and `Sandwich feedback` (a new creator, or a failed import) does not block a generic report; the release ZIP and `SHA256SUMS.txt` or `SHA256SUMS-<version>.txt` count as the program only by their name and their form. Another item there that is given as `S` (the creator's own notes, a comic made with another program) does not block either; anything else there, such as a hidden folder left by a stopped restore, a backup, a folder or file not given as `S`, or a link, means not ready; with any comic, give it as `P`. Then the home folder's name, the user folder and the name of each `S` (a folder or file that is not Sandwich Studio material: one the creator tried to import or continue, or such an item; its contents are not read) count, and an `S` whose names show a comic's project file or a handoff's or backup's manifest (also in a ZIP), `sources\story`, `sources\masters` or `work-orders`, a link, an archive it cannot look into (7z, rar, tar, a ZIP inside a ZIP), a file or folder that cannot be read, or more than 20000 entries means not ready. The name of an `S`, of the home folder, of the user folder and of another item in the home folder counts as a whole, with or without its extensions, and so does every word of it that is not a number, not shorter than three letters (two for a script without case) and not a generic folder or product word (`GENERIC` in `feedback.py`), on its own and with its neighbouring such words; a word with digits counts as written (`Zone42`); the same holds for a comic's folder, name and titles; names are compared in Unicode NFC form. `"ready": true` only when the permission is on and nothing was found; `"human_may_allow": true` when the permission is on and only names are left, so that the HUMAN may allow that one report. Reads only; sends nothing; it cannot recognize story text, dialogue or descriptions of artwork |

## Agent operations (see `AGENT-ACTIONS.md`)

`agent` is what `scripts\studio.ps1` runs: `status`, `list`, `describe OP`, `run OP key=value …`. It prints one JSON
object and exits with 0 or 2. It works with the Studio open (through it) or closed (with the lease). `run` and a full `status`
need `--connection CODE` from *Connect Codex*. The plain commands that change a project (`story import`, `character`, `reference`,
`art`, `page add`, `work-order prepare/start/submit/validate`) need `--connection CODE` too.

## Story

| Command | Does |
|---|---|
| `story validate --package DIR` | check a handoff package; no project needed |
| `story import --project P --package DIR` | **lease**; add it as a proposal (never an appointment) |
| `story status --project P` | appointed version, proposals, differences, consequences |

Only the HUMAN appoints a proposal, in the Studio (Story view).

## Characters, references, artwork, pages

| Command | Does |
|---|---|
| `character add --project P --id ID --name N [--role R] [--description D]` | **lease**; new character (never overwrites) |
| `character from-story --project P` | **lease**; add the appointed story's missing characters |
| `reference add --project P --character ID --file IMG` | **lease**; copy a reference image (PNG/JPEG ≤ 20 MB) |
| `art import --project P --file IMG` | **lease**; copy artwork into `assets/art/<sha256>.<ext>` |
| `page add --project P --page PAGE_001 --title T (--art IMG \| --art-asset assets/art/…) (--from-plan \| --dialogue ID,ID) [--panels x,y,w,h;…] [--assign ID=P2,…]` | **lease**; new page from artwork + dialogue of the appointed story |

Imported originals are read once and never modified. The page's balloons start at default positions.

## Work orders (Codex side)

| Command | Does |
|---|---|
| `work-order prepare --project P --operation OP [--page ID] [--note TEXT] [--language TAG]` | new work order, state PREPARED |
| `work-order list --project P` / `show --project P --id ID` | read |
| `work-order start --project P --id ID` | AUTHORIZED → EXECUTING (refused if stale) |
| `work-order submit --project P --id ID --result FILE_OR_DIR` | copy the result into `work-orders/ID/result/` → RESULT_READY |
| `work-order validate --project P --id ID` | product checks → VALIDATED, or REJECTED with the problems |

Operations: `PAGE_LETTERING_REVIEW_NOTES` (result: exactly `NOTES.md`), `ARTWORK_CANDIDATE_FOR_PAGE` (one PNG/JPEG;
accepting copies it into `assets/art/`, no page changes), `STORY_HANDOFF_IMPORT` (one package folder; accepting
creates a proposal only), and the production work orders `PANEL_REPAIR`, `PAGE_REWORK`, `ARTWORK_NORMALIZATION` (one
PNG/JPEG of the page artwork's exact pixel size plus a text of what was done, named after the operation; accepting copies
the image into `assets/art/`; `artwork.replace work_order=ID` then puts it on the page and records the artwork successor,
see `docs/PRODUCTION-WORK-ORDERS.md`), and `PAGE_ARTWORK_FROM_DIRECTION` with `--book-page N` (the artwork of a new book page
from its appointed page direction and page map row: one PNG/JPEG plus a text of how it was made; accepting copies it into
`assets/art/`, and the page is then made from it with `page add --work-order ID`), and `COMPOSITION_PROPOSAL` with
`--book-page N` (a layout sketch plus `COMPOSITION.json` panel boxes; accepting it approves the composition the image
work order then draws to); see `docs/PAGE-PREPARATION.md`. Image work orders take `--cast` (the characters whose identity files Codex gets) and
`--reference-limit` (how many images the image tool takes in one call), and `PANEL_REPAIR` takes `--region`; see
`docs/IMAGE-METHOD.md`. Review, authorize, reject and accept are HUMAN actions in the Studio (Work orders view).
Work-order commands do not need the lease. The agent's result goes only into `work-orders/<ID>/result/`; the product
itself keeps the record and event journal in `reviews/work-orders/<ID>/`.

## Studio lifecycle

- One Studio per project (`SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING`), ports bound exclusively (`PORT_IN_USE`).
- `Start-Sandwich-Studio.cmd` starts it by double-click (with no comic yet: the first page); *Close Studio* and Ctrl+C finish what is being saved, also in the lettering editor, and end both (at most a few minutes; an open decision window is waited for). When its window is closed, Windows allows only a few seconds (saved work is on disk).
- The lettering editor runs as a child process on the next port and cannot outlive the Studio.
- The workspace and where everything is: `docs/WORKSPACE.md`. The **AI workspace** has *Connect Codex*, *Start Layer 1*,
  *Continue with new AI chats* and *Ask Codex*; **Settings** has *Back up*, *Other comic* and *Close Studio*.
  *Continue with new AI chats* shows a first message for a new Codex chat with the comic's current connection code
  (the same one *Connect Codex* gives) and makes a handoff package and a Layer 1 prompt; nothing ends. *Back up* writes a
  backup into `Sandwich backups` beside the comic. *Other comic* opens the first page in a new window; this comic stays
  open. *End all connections* (under *Connect Codex*) ends every connection code of this comic.
- The top bar shows what is running (each task with its step and seconds, never started twice), whether everything is saved, and the observed editor state: open (`EDITOR_READY`: it answered just now), starting (`EDITOR_STARTING`), closed (`EDITOR_STOPPED`)
  (closed or not opened) or stopped (`EDITOR_FAILED`: it ended by itself, does not answer, or could not start), and whether a
  saved revision is available. *Details* on a page holds the technical record. *Restart editor* stops only the editor this Studio started and opens the same page at
  its current saved revision. Reload an editor tab that was open before the restart.
- *Replace artwork, keep lettering* (page view): a PNG or JPEG with exactly the same pixel size, a preview with the
  existing lettering, and a typed confirmation create one new draft revision (agents: `artwork.replace`). Nothing is approved; earlier artwork and
  revisions stay, and Undo in the editor returns to them. Close the editor first. Refused when the page has data bound
  to its current artwork (for example a panel border layer).
- The **Inbox** (earlier: Decisions) lists what an agent asked you to decide, and what you put there with *Decide later*.
  Every decision, there or where you look at it, is confirmed in a small window that the Studio opens on your desktop;
  several selected in the Inbox are confirmed in one window, and each is still checked and recorded on its own
  (`reviews/decision-batches/`). An agent can ask, not answer.
- The lettering editor opens inside the Studio (**Lettering**); only the Studio that started it may show it in a frame.
  *Open in its own tab* still works.
- *COPY CODEX TASK* (Work orders) copies a task text for an AUTHORIZED, current work order. Copying changes nothing
  and authorizes nothing.
- Every drag in the editor is saved as a revision; *Save checkpoint + preview* makes a **saved revision**: a
  checkpoint of that state with its preview images, in `exports/<state>/`.
- Stop with *Close editor* and Ctrl+C. Nothing is lost: everything is written as it happens.

## Errors (families)

| Prefix | Meaning | Next step |
|---|---|---|
| `HANDOFF_*` (story) | the story package is not acceptable | fix the package (`STORY-HANDOFF.md` §2) |
| `STORY_*`, `STALE_STORY_APPOINTMENT_RELOAD` | story area or appointment conflict | reload the Studio; re-read the proposal |
| `IMAGE_*` | artwork/reference file refused | supply a PNG or JPEG within the limits |
| `EDIT_NOT_SAVED` | the edit did not happen; the page is as it was | close the named program, then make the edit again |
| `EDIT_STATE_UNKNOWN`, `PAGE_HISTORY_WAITING` | an interrupted edit waits because a file is in use | close the named program and open the page; it is completed or taken back as a whole |
| `WRONG_PROJECT`, `CONNECTION_REQUIRED`, `CONNECTION_INVALID`, `CONNECTION_STALE`, `CONNECTION_VERSION_MISMATCH` | an agent or command is not connected to exactly this comic; nothing was changed | stop; the HUMAN presses *Connect Codex* in the comic they mean |
| `SELECTED_NOT_RECORDED`, `FINAL_NOT_RECORDED`, `DECISION_NOT_RECORDED` | no decision was recorded | solve the named cause; the HUMAN can decide again |
| `DECISION_COPY_WAITING` | an interrupted step waits for a program; the message says which decision is recorded, and a recorded one stands | close that program and refresh before anything else; a recorded decision is not asked for again |
| `DECISION_STATE_UNKNOWN` | it cannot be read now whether a decision was recorded | look at the page before anything else |
| `LINK_REFUSED` | a file or folder of the project is a link (for a lock file: it has a second name) | use an ordinary file or folder there; a lock file holds no work and can be moved away while the Studio is closed |
| `FOLDER_WHERE_A_FILE_BELONGS` | a folder has the name of a file of the program | move that folder out of the project |
| `PAGE_*`, `NO_APPOINTED_STORY_SOURCE`, `FONT_MISSING_GLYPHS` | page creation refused | confirm a story first; check ids; the font lacks a character |
| `WORK_ORDER_*`, `STALE_WORK_ORDER_SOURCE`, `RESULT_*` | work-order state, scope or result problem | report to HUMAN; prepare a new work order if stale |
| `STALE_FACE_QUALIFICATION_*` | the page's font qualification was made with another product version | `python -m sandwich_lettering.qualify_faces --project P --page ID --replace` (`INSTALL-CODEX.md`, Upgrading) |
| `STALE_*`, `DIALOGUE_*`, `BORDER_*` | a bound source changed; the page fails closed | restore the file, or start a new page |
| `PROJECT_FILE_LOCKED` | another program has the named file open | close that program, then try again; never delete the file |
| `PROJECT_FILE_ACCESS_DENIED` | your Windows account may not use the named file or folder | check write protection and permissions |
| `PROJECT_FILE_MISSING`, `PROJECT_FILE_DAMAGED` | a project file is gone or cut off | check the folder; restore a backup or snapshot into a new folder |
| `PROJECT_CHANGE_*`, `PAGE_NOT_CREATED` | the change was not made; earlier work is unchanged | solve the named cause, then make it again |
| `PAGE_STATE_UNKNOWN` | page creation was interrupted and the project cannot be read now | run `status` and look before trying again |
| `CHARACTER_CATALOG_ALTERED` | the catalog was changed outside the Studio | restore a backup or snapshot into a new folder |
| `PROJECT_NEEDS_ATTENTION` | a backup or copy-in was refused, because a restore of it would be refused (for example artwork changed outside the Studio) | open the comic in the Studio and settle what it shows; nothing was changed |
| `PROJECT_*` | project folder or path problem | run `doctor --project` |
| `SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING` | a Studio or command holds the project | use the open Studio, or close it and retry |
| `PAGE_DRAFT_WRITER_ALREADY_RUNNING`, `DRAFT_HISTORY_*` | another editor has the page open, or a page history is damaged | close the other editor; restore a backup |
| `ARTWORK_*`, `LETTERING_WOULD_CHANGE`, `PREVIEW_IS_STALE`, `CLOSE_THE_LETTERING_EDITOR_FIRST`, `STATE_CONFLICT_STALE_WRITE` | artwork replacement refused | read the message; use an image of the same size; close the editor; preview again |
| upgrade codes (`PREFLIGHT_BLOCKED`, `SNAPSHOT_*`, `CONFIRMATION_REQUIRED`, …) | upgrade step refused; nothing was switched | `UPGRADE.md` |
| `BACKUP_NOT_READABLE`, `BACKUP_UNSAFE`, `BACKUP_TOO_LARGE`, `BACKUP_FORMAT`, `BACKUP_FROM_NEWER_VERSION` | the backup file was refused before anything was unpacked | use another copy, or a backup made by this or an older version |
| `DESTINATION_*`, `PROJECT_ID_IN_USE`, `INCOMPLETE_BACKUP_EXISTS`, `RESTORE_*`, `BACKUP_FAILED`, `PROJECT_CONTAINS_LINKS` | a backup, restore or import was not made; nothing else was changed | read the message: choose a free name, `--keep-both`, or close the Studio |
| `FEEDBACK_DRAFT_MISSING`, `FEEDBACK_DRAFT_TOO_LARGE`, `FEEDBACK_DRAFT_NOT_TEXT`, `FEEDBACK_TITLE_INVALID` | `feedback check` could not read the draft or the title | give a UTF-8 draft of at most 64 KB and a one-line title of at most 200 characters |
| `HANDOFF_FOLDER_*`, `HANDOFF_TOO_LARGE`, `HANDOFF_UNSAFE`, `HANDOFF_TAMPERED`, `HANDOFF_FORMAT`, `HANDOFF_OTHER_COMIC` | a handoff package was not made, or a package file was refused | read the message; make a new package in the Studio |
| `NOT_CONFIRMED_BY_HUMAN`, other `DECISION_*` | the HUMAN did not press OK in the window, or the request is stale, answered or interrupted | check the current state; the agent may ask again |
| `WRONG_START_FOLDER`, `SEVERAL_PROJECTS`, `NOT_THE_ACTIVE_VERSION`, `PROJECT_BUSY`, `PATH_*`, `INSTRUCTION_*`, `ARGUMENT_*`, `OPERATION_UNKNOWN`, `OUTCOME_UNKNOWN`, `REFLOW_TIME_LIMIT` | an agent operation was refused before anything changed (`OUTCOME_UNKNOWN`: look first) | `AGENT-ACTIONS.md` |
| `PREVIEW_*`, `SAVED_PREVIEW_INCOMPLETE`, `EXPORT_*` | a preview was not saved, or is not complete | your draft and earlier previews are unchanged; read the reason and save again |
| `PORT_IN_USE`, `EDITOR_PORT_*`, `LETTERING_EDITOR_*` | a port is taken or the editor could not start | use another `--port`; see `cache/lettering-editor.log` |
| `APPROVAL_*`, `FINAL_*`, `REVIEW_*`, `STALE_APPROVAL_STATE_RELOAD` | a page decision was refused (shown in the Studio) | reload the page; read the message |
| any other code (for example `CHARACTER_*`, `PANEL*`, `ASSIGN_INVALID`, `ART_ASSET_*`, `DESTINATION_NOT_EMPTY`, `NOTES_*`, `LINK_REFUSED`) | the request itself was not acceptable | the code names the problem; fix the input and retry |

## Provider capabilities

No image-generation provider is implemented or connected in this beta. Artwork comes from your own files, or from Codex's
own tools under an image work order the HUMAN authorized (`docs/IMAGE-METHOD.md`).

## A decision and its files

`page.show` and the page in the Studio keep two things apart. `decision_state`: `RECORDED`, `NONE`, or after an error `NOT_RECORDED`
or `UNKNOWN`. `output_state` is about the SELECTED or FINAL copy made from it: `COMPLETE`, `FAILED` (missing or changed),
`RECOVERY_REQUIRED` (an interrupted step waits for a file that is in use), `NOT_CHECKED` (the copy is in use) or `NONE`. A recorded
decision is never asked for again because its files wait: free the file and look at the page again.
