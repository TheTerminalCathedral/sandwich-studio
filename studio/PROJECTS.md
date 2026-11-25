# Projects

A project is one folder that holds one comic. The product folder only holds the program, so you can reinstall or
upgrade the program without touching your work (`UPGRADE.md`). `SANDWICH-STUDIO.md` and, in new projects,
`AGENTS.md` are notes for Codex: its rules, and where the program is when it is beside the project.

## Create, open

```powershell
.venv\Scripts\python -m sandwich_studio init --project "..\My Comic" --id MY_COMIC --name "My comic"
.venv\Scripts\python -m sandwich_studio serve --project "..\My Comic"
```

`init` refuses a folder that is not empty and any folder inside the product folder. `--id` is 3–48 characters
`A-Z 0-9 _`, starting with a letter.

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
| `cache/` | writer lock, editor log, temporary agent images and results (with the Studio closed you may delete it) |

## Page format

One format is supported: US comic book, trim 6.625 × 10.25 in (477 × 738 pt) with 9 pt bleed, previews at 400 dpi
(2750 × 4200 px). Your artwork (PNG or JPEG, 200–12000 px per side, up to 60 megapixels and 40 MB) is fitted into the
art area without stretching or cropping. An image that is upright only because of an EXIF rotation flag is refused; save an upright copy first. Panels are given in artwork pixels (`--panels x,y,w,h;…`); the default is
one panel covering the whole artwork. Other page sizes are not supported in this beta.

## Backup, moving, recovery

- **Backup**: close the Studio, copy the whole project folder. A copy opens anywhere, with another installation too.
- **Moving**: move the folder and start `serve` with the new path. Nothing inside refers to absolute paths.
- **Interrupted writes** (crash, power loss) are completed or ignored on the next start; a preview is saved completely or
  not at all, and one damaged page never hides the others; half-written proposals,
  versions and events are never counted.
- **Damaged files** are reported, never repaired silently: a changed artwork, font, style or dialogue file makes the
  page refuse to open (`STALE_*`), and decision journals are checked on every read.
- Do not edit project files by hand; use the commands in `OPERATIONS.md`.
