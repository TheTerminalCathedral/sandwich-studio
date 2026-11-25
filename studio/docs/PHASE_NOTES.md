# Phase notes (engineering history of the candidate; the user guide is ../README.md)

> **Historical engineering notes, superseded.** They describe earlier phases and may contradict the current
> guides (for example the install command, which is now hash-locked, and the Codex integration). The current
> documentation is `../README.md` and the guides it lists.

A local comic workspace for one project. **Pages**, **Story** and **Masters** views, the
qualified speech-balloon editor (`sandwich_lettering`) for each page, saved revisions with
previews, and a read-only **Review** of the exact saved revision.

**Status:** experimental. Nothing is ever approved automatically. A page becomes SELECTED only through
an explicit HUMAN page-review approval of one exact version, and FINAL only through a separate explicit
HUMAN decision. The approval is made in the local browser, which is not proof of a person's identity. Not a release. Product code licence:
Apache License 2.0 (`LICENSE_POLICY.md`); this beta has not been published. The browser is for navigation,
editing, preview and review. Installation, generation and agent work will later be driven by Codex.
This candidate has no Codex or image-provider connection.

## Requirements

- Python 3.12 (Windows native is the qualified target for this proof)
- Node.js 20.9 or newer with npm (for the preview raster step; required by the pinned `sharp` 0.35.5)
- Network access once, to install the pinned packages from PyPI and npm

## Install (any folder; spaces in the path are fine)

PowerShell, from this directory:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
npm ci
```

## Start Sandwich Studio (one documented way)

1. **Create a project** in a folder *outside* this product folder. The folder must be new or empty;
   an existing project is never overwritten:

   ```powershell
   .venv\Scripts\python -m sandwich_studio init --demo --project "..\Kettle Lighthouse"
   ```

   `--demo` creates the fictional demo *The Kettle Lighthouse*: two pages, a scene and two
   characters. Everything is original and generated locally. For an empty project, use
   `init --project <folder> --id MY_COMIC --name "My comic"`.
2. **Start the Studio** for that project:

   ```powershell
   .venv\Scripts\python -m sandwich_studio serve --project "..\Kettle Lighthouse" --port 47870
   ```

   Open `http://127.0.0.1:47870/`. Ports are bound exclusively, and a port that is in use fails
   with `PORT_IN_USE`. The lettering editor uses the next port (`--editor-port` to choose).
3. **Work.** Pick a page, then *Open in lettering editor*. Every edit in the editor is saved as a
   revision. *Save checkpoint + preview* creates a saved revision. Back in the Studio, press
   *Refresh*, then *Review* on a saved revision. It shows the source artwork, the preview, the exact
   revision identity, consistency checks (they detect damaged or mismatched files; they are not proof against tampering) and validation findings.
4. **Close** with *Close editor* and Ctrl+C in the terminal. The project is saved continuously. The
   editor process cannot outlive the Studio.
5. **Reopen**: run the same `serve` command again. The pages, revisions, saved previews, story and
   masters come back exactly as saved.

Project layout (all paths relative, and all inside the project folder):

| Path | Content |
|---|---|
| `sandwich-project.json` | versioned configuration (`SANDWICH_STUDIO_PROJECT/v0.1-EXPERIMENT` + `studio` section) |
| `sources/` | story scene, page plan, masters catalogue, lettering style (hash-bound) |
| `assets/` | page artwork, master reference images, project fonts |
| `pages/<PAGE_ID>/` | page lettering input, `draft/` (revisions) and `exports/` (saved revisions + previews) |
| `reviews/`, `cache/` | review records (none are written in this phase), editor log |

The lettering editor alone is still available, for example for the older examples:
`.venv\Scripts\python -m sandwich_lettering --project <copied example> --port 8765`.

## Phase 3B — page decisions (SELECTED and FINAL)

In a page's **Page review & decisions** section:

1. **Prepare review version.** This is possible when the current draft has a saved preview. It
   creates an immutable copy in `reviews/<PAGE>/versions/<id>/`, whose id is the digest of the exact
   project, page, draft hash and revision, artwork hash, composite and SVG hashes, engine identity and
   checks.
2. **Approve this exact version → SELECTED.** You can approve only while that version is still the
   current draft, the artwork still matches, and there are no blockers. Visual findings must be
   acknowledged first. The result is `selected/<PAGE>.png` plus `<PAGE>_SELECTION_RECORD.md`.
3. **Later edits** never change an approval. The page shows that a newer working draft exists; to
   change the selection, review and approve the new version (supersession).
4. **Withdraw active approval.** All work and history are kept. The selected copy stays, and its record
   says the approval is withdrawn.
5. **FINAL (Gate E)** is a separate decision. It needs an active SELECTED approval. FINAL is a
   byte-for-byte copy of that SELECTED page (`final/<PAGE>.png` + `_FINAL_RECORD.md`) with the approver,
   date, the "Supersedes" trail, and your layout and QA references. Those references are recorded as you
   enter them; the product does not check them. FINAL has no withdrawal. A later FINAL of another
   SELECTED copy supersedes it, and the older one stays in the history.

Every decision is an immutable event in `reviews/<PAGE>/` (`events/`, `final/events/`, `CURRENT.json`).
Each event is chained to the one before it and checked again on every read. A browser retry or a stale
page is refused (`STALE_APPROVAL_STATE_RELOAD`) instead of creating a second decision. An interrupted
write is completed or rolled back on the next read. Projects without any decisions keep working.

Limits, stated plainly:

- **One Studio per project.** A second Studio on the same project, even on another port, refuses
  to start with `SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING`. The guard is an operating-system lock on
  `cache/STUDIO_WRITER.lock`, so it is released automatically if the Studio crashes.
- **The HUMAN channel is a local browser session, not identity.** Approval actions need the Studio's
  session token, the Studio's own Origin and a same-origin browser request. Any program running as
  you on this computer could still read the token and imitate the browser. Use the Studio only on a
  machine you control.
- **Findings come only from the lettering scene.** The core has no separate validator report.
- **No artwork selection.** There is no choosing of generated artwork runs (the product has no
  generation runs). Artwork is project input bound by its hash.

## Phase 3D — panel-border layers (render only)

- A page state may appoint an existing **panel-border layer** (`panel_border_layer`, schema
  `PANEL_BORDER_LAYER/v1`): a PNG with transparency inside the project folder, named `<sha256>.png`,
  bound by its SHA-256, the artwork source hash and the registration hash. The editor draws it as the
  first SVG element (behind all lettering, not clickable). Because previews are rasterised from that
  SVG, the border appears in the exported LETTERING and COMPOSITE layers. The ART layer, the border file
  and the source state are never changed or flattened.
- Validation fails closed, and the page does not open (`BORDER_LAYER_*`, `BORDER_IMAGE_*`,
  `BORDER_ASSET_*`) for any of: wrong or malformed schema; changed bytes; a changed artwork or
  registration; a path outside the project; a symbolic link, junction or hard link; wrong dimensions;
  an image without transparency; or a file over 32 MiB (checked before reading). The file is read once,
  and the embedded bytes are the hashed bytes. Phase 2A reported a border layer with
  `UNSUPPORTED_STATE_FEATURE` instead.
- `panel_image_scales` is metadata, and nothing is rendered from it. Every referenced source file is
  checked under the same path, link, size and hash rules (`PANEL_IMAGE_SCALE_SOURCE_*`), whether or not
  a border layer is set.
- A border layer is embedded in the scene as base64. Each export writes it into `scene.json`,
  `raster-input.json` and `lettering.svg`, so a large layer makes those files large.
- The core does not create, draw or edit panel borders. An edit keeps the appointed layer verbatim.
- The recorded-decisions panel now separates **ORIGINAL RECORDED DECISION** (the project's own review
  policy) from **CURRENT GENERIC VALIDATION FINDINGS** (the Studio's checks) and states the policy
  difference.

## Phase 3C — optional read-only project provider

A project that keeps its story, character references and earlier page decisions in its own formats
can be shown in the Studio through a **provider**. A provider is a small Python module that you
keep *outside* this product and pass explicitly:

```powershell
.venv\Scripts\python -m sandwich_studio serve --project <project> --provider <folder\provider.py>
```

- The provider supplies Pages states, Story, Masters and the project's own recorded decisions in
  generic shapes (`sandwich_studio/providers.py` documents the contract,
  `SANDWICH_STUDIO_PROVIDER/v1`). The Studio shows the recorded decisions **read-only**, exactly as
  the project recorded them.
- If the provider declares decisions read-only, the Studio refuses every SELECTED/FINAL action for
  that project with `DECISIONS_READ_ONLY_FOR_THIS_PROJECT`.
- Lettering still uses the generic page workspaces of the project folder. Edits are written there
  and nowhere else.
- No provider ships with the product, and none is discovered automatically. Without `--provider`,
  the Studio behaves exactly as before.
- **Trust:** a provider is Python code that runs inside the Studio with your user rights, and the
  Studio cannot enforce that it stays read-only. Pass only a provider you wrote or trust.
- A provider's recorded decisions are independent of the Studio's own review checks. A page that its
  project approved under the project's own review policy can still show blocking findings in the
  generic Studio checks.

## Phase 3A notes

- New product package `sandwich_studio`: `workspace.py` (generic read model with path validation),
  `project_init.py` (skeleton and demo), `server.py` (workspace service and per-page editor
  supervisor), and `web/`. The lettering core `sandwich_lettering` is unchanged.
- The review is read-only. Approval transitions (SELECTED/FINAL) are deferred, because the original
  Studio's approval authority is project-specific. The review shows an inert "Codex handoff draft"
  that is never sent anywhere.
- No new runtime dependencies.

## Phase 2D notes (third-party inventory; no code or behaviour change)

- `third_party/INVENTORY.json`: machine-readable inventory of the Windows x64 native canvas stack
  (npm identity and provenance, Skia and its compiled libraries, Rust crates, vendored C, Rust std,
  static MSVC runtime), with an inclusion status and evidence for each entry.
- `third_party/canvas-0.1.100.RECONSTRUCTED.Cargo.lock`: a **reconstructed** crate resolution, not
  upstream's (upstream publishes none). `THIRD_PARTY_NOTICES.md` explains how it was made.
- `LICENSES/`: verbatim licence texts, listed with hashes in `LICENSES/SHA256SUMS.txt`.
- `tests/test_third_party_inventory.py`: technical consistency checks. These are not a legal review.

## Phase 2C candidate notes

- Tail tip, tail attachment and body scale use the original editor's commands and controls:
  `TAIL_TIP` (`tip_micropt`, or `null` = automatic), `TAIL_ATTACHMENT` (`segment_index`, or `null`),
  `BODY_SCALE` (`value_ppm` 900000–1200000). A missing field is an error, never an implicit "auto".
  In the browser: red handle = tail tip, orange = attachment, purple = body scale, plus the buttons in
  *Position and tail*.
- *Make compact…* runs the original joint compact proposal (`PREVIEW_COMPACT_BALLOON`) and applies it
  only with the fresh proposal hash (`APPLY_COMPACT_BALLOON`, HUMAN browser channel only).
- The legacy TV shout envelope (`balloons[].compact_envelope`, JAGGED only) is rendered as in the
  original. A stale or non-JAGGED envelope fails closed (`STALE_COMPACT_ENVELOPE`). As in the original,
  no current command creates new envelopes.
- Licences of the native canvas binary: see `THIRD_PARTY_NOTICES.md` and `LICENSES/native-canvas/`.

## Phase 2B candidate notes

- Connected balloons and stacking (`bubble_connections`, `bubble_layer_order`) use the original
  shared-editor implementation; the joined outline is a Skia PathOps union via `@napi-rs/canvas`,
  installed with `npm ci`. Controls: select a balloon, then *Layers and connection*.
- Bold / Italic / Bold Italic are available only after this product's own qualification:
  `.venv\Scripts\python -m sandwich_lettering.qualify_faces --project <root> [--replace]`.
  The receipt is bound to the exact faces and to this product's code; any change makes it stale.
  `examples/synthetic-connected-project` ships Comic Neue in all four faces, already qualified.

## Phase 2A candidate notes

- Joint compact layout plans (`balloons[].compact_layout`) and long-dialogue (>18 words) resize
  reflow are supported, using the same algorithms as the editor they were extracted from.
- State features this core does not render yet (bubble connections, bubble layer order, panel
  border layers, panel image scales, compact envelopes) are never ignored silently: the scene
  carries a `UNSUPPORTED_STATE_FEATURE` hard finding naming them. (Later phases added each of these;
  since Phase 3D no such field remains, and a malformed panel-border layer is refused.)

## Using the editor

- Click a balloon (or its entry in the side list) to select it.
- Drag the balloon to move it. Drag the blue handle at its right edge to change the width.
  Arrow keys nudge (Shift for 1 pt). The width field accepts an exact value in pt.
- Every drop is saved as a new immutable revision (`pages/<page>/draft/`). Undo/Redo walk
  the history.
- **Save checkpoint + preview** renders `exports/<state hash>/` with `REVIEW.png`,
  `COMPOSITE_400DPI.png`, `LETTERING_400DPI.png`, `lettering.svg` and a `RECEIPT.json` naming
  the exact state it was rendered from.

## Project layout

```text
sandwich-project.json          project id, lettering style + font bindings (sha256), pages
art/                           page artwork (bound by sha256 in the page registration)
fonts/<family>/                font files, OFL.txt, PROVENANCE.json
fonts/FONT_TEST_QUALIFICATION.json
lettering/LETTERING_STYLE.json text size and padding
pages/<PAGE>/INITIAL_STATE.json, DIALOGUE_BINDING.json, FONT_SOURCE_BINDING.json
pages/<PAGE>/draft/            written by the editor: snapshots/, head.json, history.jsonl
pages/<PAGE>/exports/          written by preview export
```

All paths inside project files (`sandwich-project.json`, page registration, font bindings and
font manifests) are relative to the project root; absolute paths, `..` and anything resolving
outside the root are rejected (`PROJECT_PATH_*`). Files the editor writes contain no absolute
paths. A changed artwork, font, style or dialogue file makes the page fail closed (`STALE_*`,
`DIALOGUE_AUTHORITY_CHANGED`) instead of silently refitting. Node.js must resolve `sharp` from
this product directory (`SHARP_NOT_PRODUCT_LOCAL` otherwise).

## Tests

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
```

The suite is split into unit (`test_unit`), HTTP/API (`test_http`), render (`test_render`) and
independence / missing-dependency tests (`test_independence`), Phase 2A features
(`test_compat_features`) and connections / stacking / face qualification (`test_connections_faces`). Phase 3A adds the Studio workspace and the integrated journey through a real Studio
process (`test_studio`), and Phase 2D added the third-party inventory checks (`test_third_party_inventory`). Phase 3B/3C add `test_approvals` and `test_providers`; Phase 3D adds `test_panel_borders`. Browser interaction is qualified
separately; the HTTP tests do not stand in for it.

## Regenerating the synthetic project

`tools/make_synthetic_project.py <font-dir> <destination>` draws the demo artwork from plain
shapes and writes the project files deterministically. `<font-dir>` must contain
`ComicNeue-Regular.ttf` and `OFL.txt`.
