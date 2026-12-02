# Projects

A project is one folder that holds one comic. The product folder only holds the program, so you can reinstall or
upgrade the program without touching your work (`UPGRADE.md`). `SANDWICH-STUDIO.md` and, in new projects,
`AGENTS.md` are notes for Codex: its rules, and where the program is when it is beside the project.

## Where things live

```text
Sandwich Studio\                 the home folder
  sandwich-studio-<version>\     the program (one folder per version; never holds a comic)
  My Comic\                      a comic (one folder per comic)
  Sandwich backups\              backups made with Back up or backup make
  Sandwich handoffs\             handoff packages for a new Layer 1 chat
  Sandwich feedback\             your notes, report drafts and FEEDBACK-PERMISSION.txt (you make this folder)
```

The **home folder** is the folder that holds the program folder. *Create a new comic* and *Continue an existing comic*
put comics there. A comic may also live in any other folder outside a program folder; then *Back up* and handoff packages
go into `Sandwich backups` and `Sandwich handoffs` beside that comic, in the folder that holds it. The command line
`backup make` and `handoff create` put their files next to the comic (in the folder that holds it) unless you name another place. Folders whose names start with
`.` and the three `Sandwich ...` folders are never offered as comics.

## Create, open

The first page in the browser (`Start-Sandwich-Studio.cmd` with no comic yet, or **Other comic** in the Studio) has
**Create a new comic**: type a name; the folder and the project id are made from it. On the command line:

```powershell
.venv\Scripts\python -m sandwich_studio init --project "..\My Comic" --id MY_COMIC --name "My comic"
.venv\Scripts\python -m sandwich_studio open --project "..\My Comic"
```

`init` refuses a folder that is not empty and any folder inside the product folder. `--id` is 3–48 characters
`A-Z 0-9 _`, starting with a letter.

## Backup and restore

- **Back up** in the Studio writes one `.zip` with the whole comic into `Sandwich backups`, named after the comic, the
  date and the time (`My comic 2026-11-26 1430.zip`; a second one gets ` (2)`). The comic is only read. An existing file
  is never overwritten. On the command line: `backup make --project P [--to FILE]`; it refuses while the Studio or another
  command has the comic open, so use the button then.
- A backup holds every file of the comic (story, characters, pages, artwork, lettering, revisions, work orders, decisions
  and their history), except the contents of `cache/` and, in each page, `FACE_CATALOG.json`, `SERVICE_SESSION.json` and
  `draft/WRITER.lock`, which the program makes again. Its manifest lists every file with its SHA-256 and names what was
  left out. A comic that contains a link is not backed up.
- Before a backup is reported as made, the finished `.zip` is unpacked once into a hidden folder beside it (or in the
  system temporary folder when the paths would be too long there) and checked exactly as a restore checks it; that
  folder is always removed. A comic that a restore would refuse gets **no** backup
  (`PROJECT_NEEDS_ATTENTION`), for example when artwork or a story file was changed outside the Studio, or a SELECTED or
  FINAL copy no longer matches its record. Nothing in the comic is changed. Open the comic in the Studio and settle what
  it shows, then back up again; until then, a plain copy of the whole comic folder keeps everything. So every backup
  that is reported as made has passed the checks of a restore; a restore can still be refused for reasons of the place
  it goes to (a path too long there, or the same comic already there without keep both). The check needs about as much
  free space again beside the backup (or on the drive of the system temporary folder). A check folder that cannot be
  removed at once stays marked and is removed by the next backup or restore in that folder.
- **Restore**: *Continue an existing comic* and paste the path of the `.zip`, or `backup restore --file F --home H`.
  Before anything happens you see what it holds: the comic's name and project id, the version that made it, and the
  number of pages (`backup inspect` also counts the SELECTED and FINAL pages). The backup is checked
  first (`backup inspect` does only that), unpacked into a hidden folder, checked again, and then given its name in one
  step. It always becomes a **new folder**: nothing is merged into an existing folder or overwritten, and the backup file
  is never changed. If the same comic (the same project id) is already in the home folder, the restore is refused
  (`PROJECT_ID_IN_USE`): open the one you have, or make a separate copy with `--keep-both`. The two are never merged.
- A backup made by a newer version is refused (`BACKUP_FROM_NEWER_VERSION`). A backup from an older version that this
  version can read is restored as it is.
- Keep a copy of your backups somewhere else too, for example on a USB stick.

## Continue an existing comic

*Continue an existing comic* on the first page lists the comics in the home folder; choose one to open it. You can also
paste the path of a comic folder from elsewhere (in Explorer: right-click, *Copy as path*). That folder is only read: a
checked copy is made in the home folder as a new folder (`import --from P --home H` on the command line). If a comic with
the same project id is already there, the first page says so and offers *Keep both, as separate comics*. A comic that is
already directly in the home folder is opened, not copied.

A copy is another place: Codex needs a new *Connect Codex* for it.

## Moving to another PC

1. On the old PC: **Back up**, and copy the `.zip` to the new PC.
2. On the new PC: install Sandwich Studio, double-click `Start-Sandwich-Studio.cmd`, choose **Continue an existing comic**
   and paste the path of the `.zip`.
3. Press *Connect Codex* again; a connection belongs to one folder.

This was tested only between separate folders on one PC, not between two physical PCs and not after a reinstall of Windows.

## Layout (all paths inside a project are relative)

| Path | Content |
|---|---|
| `sandwich-project.json` | project configuration; hash bindings of style, font, masters, pages |
| `sources/story/` | `proposals/`, `versions/` (HUMAN-confirmed), `CURRENT.json` (appointed), `events/`, `STORY.lock`; `SCENE.md` and `PAGE_PLAN.json` (the simple story view used by `init` and the demo) |
| `sources/masters/MASTERS.json`, `assets/masters/` | characters and reference images |
| `sources/lettering/` | lettering style, font qualification records |
| `assets/art/`, `assets/IMPORTS.jsonl` | imported artwork (named by SHA-256) and the import log |
| `assets/fonts/` | the project's fonts (Comic Neue, OFL-1.1, by default) |
| `pages/<PAGE_ID>/` | page lettering input, `draft/` (every revision, including artwork replacements), `exports/` (saved revisions + previews; hidden `.kept-*` and `.damaged-*` folders hold earlier ones that were replaced); `SERVICE_SESSION.json` = URL and process id of the last editor start (no token; rewritten at each start) |
| `reviews/<PAGE_ID>/` | review versions and decision events (SELECTED; FINAL events in `final/`) |
| `selected/`, `final/` | the SELECTED and FINAL page copies with their records |
| `work-orders/<ID>/` | `WORK_ORDER.md` (for Codex) and `result/` (the only place an agent writes) |
| `reviews/work-orders/<ID>/` | the work order record, its event journal and the submitted-result record |
| `reviews/decision-requests/`, `reviews/agent-actions/` | what agents asked you to decide, with your answers; the journal of what agents did |
| `cache/` | writer lock, connection records, editor log, temporary agent images and results (with the Studio closed you may delete what is in it; keep the folder itself) |

## Page format

One format is supported: US comic book, trim 6.625 × 10.25 in (477 × 738 pt) with 9 pt bleed, previews at 400 dpi
(2750 × 4200 px). Your artwork (PNG or JPEG, 200–12000 px per side, up to 60 megapixels and 40 MB) is fitted into the
art area without stretching or cropping. An image that is upright only because of an EXIF rotation flag is refused; save an upright copy first. Panels are given in artwork pixels (`--panels x,y,w,h;…`); the default is
one panel covering the whole artwork. Other page sizes are not supported in this beta.

## Recovery

- **Interrupted writes** (crash, power loss) are completed or ignored on the next start; a preview is saved completely or
  not at all, and one damaged page never hides the others; half-written proposals,
  versions and events are never counted. An interrupted restore leaves a hidden `.<name>.restoring-<code>` folder,
  which the next restore removes; it is never used as a comic.
- **Damaged files** are reported, never repaired silently: a changed artwork, font, style or dialogue file makes the
  page refuse to open (`STALE_*`), and decision journals are checked on every read. Restore a backup into a new folder.
- Do not edit project files by hand; use the commands in `OPERATIONS.md`.
