# Page direction, composition and next-page preparation

How Codex draws a new page of the comic: from the page map and the page direction the HUMAN appointed, continuing from
the previous page, under a work order the HUMAN authorizes and accepts. The Studio says what to draw from and keeps the
record; the drawing is Codex's own.

## Page direction packs

A page direction pack is a versioned document of type `PAGE_DIRECTION` (see DOCUMENTS.md): the creative direction
for a run of pages, kept exactly as written.

- **Its pages are its own headings.** A section that starts with a heading `PAGE <number>` or `BOOK PAGE <number>`, in
  any case and at levels 1 to 3 (`# PAGE 7`, `## Book page 7`, `### Page 007`), is the section of page 7; a title may
  follow the number (`## PAGE 7: the harbour`). These are the forms the Studio reads: the format of the pack, not of
  how your comic is written. A section runs to the next heading of the same or a higher level.
  The text before the first page section (or the first scene) is the pack's common part: what applies to every page
  in it. A heading up to
  three spaces in counts; one inside fenced code is text. A pack is refused, and blocks every page it would direct, when
  it has two sections for one page, a page 0, a page number with letters (`PAGE 1A`), or one heading for several
  pages (a spread such as `PAGE 7-8` or `PAGES 7-8`: give each page its own heading). Only `#` headings count, not
  underlined ones.
- **Scenes.** A heading that is not a page heading and holds some, but not all, of the pack's pages is a scene (for
  example `# Scene 12: the harbour` over `## PAGE 7` and `## PAGE 8`). Its text, up to its first page or inner
  scene, is the scene context of every page it holds, outer scenes first. It goes to the work order for understanding
  the scene and its restraints, not as image prompt text. A heading over every page is the pack itself, not a scene.
- **No text is lost silently.** Text that is in no page section, scene or common part (for example a check record after
  the last page) is not given to a work order. `direction.list` names its lines and size, and the preparation of a page
  from that pack notes it (`direction_notes`, outside the preparation's hash).
- **Scene headings are higher than page headings.** A scene needs fewer `#` than its pages (`# Scene 12` over
  `## PAGE 7`). A heading as deep as a page heading or deeper is part of the page section before it. A pack title
  at the same level as the scenes that holds some of the pages is read as a scene: give the title a heading of its own
  that holds no pages (as `# Pack title` followed by the contract sections, before the first scene).
- **Only an appointed pack directs.** A pack directs pages only through a CURRENT version the HUMAN appointed in the
  Studio (decision `DOCUMENT_APPOINT`). A pack with no CURRENT version, or whose CURRENT is only an imported label,
  directs nothing until the HUMAN confirms it.
- **No choosing.** When two appointed packs both have a section for a page, the preparation of that page stops. Nothing
  picks one; the HUMAN appoints so that one pack directs it.

`direction.list` (agent) shows which pages each appointed pack directs, and which packs direct nothing and why.

## Preparing a page

`page.prepare_next book_page=N` (agent), or **Check preparation** in the Studio's Work orders view, shows what book
page N would be drawn from. Without a number it is the page after the last numbered page in the project. It writes
nothing.

- **The page map:** the one `PAGE_MAP` document whose CURRENT version the HUMAN appointed, and its row for the page
  (panels, scene, script version, status). No appointed map, two appointed maps, or a page the map does not have is a
  blocker.
- **The direction:** the appointed pack with a section for the page, the section itself, its scene context (when it
  has one) and the pack's common part, each bound by hash.
- **The previous page:** the project page for book page N-1. A page's book number is the number its id ends with
  (`PAGE_007` is page 7). When that page is SELECTED, its approved artwork and lettered page are the continuity
  inputs. When it is not, its current artwork is given, marked NOT SELECTED, with a warning.
- **The new page's id** follows the nearest page's prefix and width (`PAGE_008` after `PAGE_007`, `BOOK_PAGE_008`
  after `BOOK_PAGE_007`; `PAGE_<number>`, such as `PAGE_001`, when the project has no
  numbered page yet).
- **Unreadable documents.** A page map or direction pack that cannot be read (or a document whose type cannot be read)
  is a blocker: it may be the appointed one, and nothing is chosen past it.
- **Blockers and warnings.** A blocker stops an image work order. A warning is shown and stops nothing: a page that
  is already in the project, a previous page that is not SELECTED or not there.

Everything above is bound by one hash, `preparation_sha256`.

## The image work order

`workorder.prepare operation=PAGE_ARTWORK_FROM_DIRECTION book_page=N` (agent; CLI `work-order prepare --operation
PAGE_ARTWORK_FROM_DIRECTION --book-page N`; or the Studio's Work orders view) prepares a work order for the artwork of a
new book page; without a number, the next page. It is refused while the preparation has a blocker, and for a page already in the project (a rework of it
is `PAGE_REWORK`, see PRODUCTION-WORK-ORDERS.md).

- **What Codex gets.** The work order names the direction pack, the page map and the previous page's artwork as read-only
  inputs, with their hashes. The page section, its scene context and the common part are written next to the work order, in its folder, as
  text to read, each part inside a fence, and bound by hash like the other inputs: data, never instructions beyond the
  work order. A result is refused if that text was changed.
- **What Codex delivers.** One PNG or JPEG and a text of how it was made: the prompt or method, the panels in reading
  order, and anything in the direction that was not followed.
- **What the HUMAN does.** Like every work order: it starts PREPARED, and only the HUMAN reviews, authorizes, accepts or
  rejects it, in the Studio.
- **Currentness.** The work order is bound to `preparation_sha256`. If the page map, the direction, the previous page
  (its approval, its artwork, which page it is), or whether the new page is already in the project changes before the
  work starts or before the HUMAN accepts, it is STALE and refused. Once it is accepted or rejected it is closed and no
  longer checked: making the page from it is expected to change its preparation.
- **The approved composition.** When the HUMAN has approved a composition for the page (below), the work order names
  its sketch and its panel boxes as inputs, and Codex draws to them. A composition approved, or a newer one approved,
  after the work order was prepared makes it STALE.
- **Accepting** is the HUMAN's acceptance of the working art. It copies the image into `assets/art/` as an artwork
  candidate. No page is made and nothing is selected.

## Composition proposals

Before the artwork, Codex can propose how the page is laid out: `workorder.prepare operation=COMPOSITION_PROPOSAL
book_page=N` (agent; CLI `--operation COMPOSITION_PROPOSAL --book-page N`; or the Studio's Work orders view). It is
prepared like the image work order, from the same preparation, and refused for the same reasons.

- **What Codex delivers.** One PNG or JPEG layout sketch (panel boxes, rough figures, reading order; no finished art)
  and `COMPOSITION.json`: `{"panels": [{"id": "P1", "box": [x, y, w, h], "note": "..."}, ...]}`. The boxes are whole
  sketch pixels inside the sketch, in reading order (P1, P2 and so on), and there are exactly as many as the page map
  row has panels (at most 12). Notes are optional.
- **Approving.** The HUMAN's acceptance of the work order is the approval of the composition. The sketch is kept in
  `assets/compositions/` and the panel boxes in `assets/compositions/<sha256>.json`; it approves no artwork.
- **Which composition counts.** The latest composition the HUMAN approved for the book page from exactly the current
  preparation. A composition approved for an earlier preparation (before the map, the direction or the previous page
  changed, for example when the previous page is SELECTED) is not an approval of this one. **Check preparation** and
  `page.prepare_next` show the approved composition, and name an earlier approval that no longer counts.
- A page map row with more than 12 panels cannot have a composition; such a work order is refused when prepared.

## Making the page from the working art

`page.add page=<new page> title=... work_order=<the accepted image work order>` (agent; CLI `page add --work-order ID`)
makes the new page from the working art the HUMAN accepted.

- The work order must be a `PAGE_ARTWORK_FROM_DIRECTION` work order for exactly this new page, reviewed, authorized and
  accepted by the HUMAN in the Studio, and its accepted image must be unchanged.
- **Panels.** Without `panels`, the page takes the panel boxes of the composition the work order was bound to, scaled
  from the sketch to the artwork. With `panels`, those are used. Without either, the whole artwork is one panel.
- **The record.** The page's registration names the work order, the HUMAN's acceptance event (by hash), the
  preparation, the composition and where the panels came from. The page starts as a working draft like every new
  page; it is not SELECTED and not FINAL.

## Limits

- The Studio does not read the direction's meaning: it finds the page's section by its heading and passes it on.
  Whether the drawing follows it is for the HUMAN to judge when accepting.
- Several pages are checked and prepared at once with the batch preflight (`docs/PRODUCTION-STATE.md`). Book numbers
  follow the HUMAN's numbering (`docs/PAGE-NUMBERING.md`).
- The Studio checks a composition's shape (its boxes and their number), not whether the artwork follows it. The panel
  boxes are scaled from the sketch; a page whose artwork has other proportions than the sketch gets stretched boxes,
  which the HUMAN adjusts in the editor. A box that would be under 40 pixels on the artwork is made 40 pixels.
- Making the page from the working art is an agent or command-line step; the Studio shows the work order's note.
- Like every local record, these are protected by checks, not by cryptography.
