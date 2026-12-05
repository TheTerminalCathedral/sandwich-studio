# Page direction and next-page preparation

How Codex draws a new page of the comic: from the page map and the page direction the HUMAN appointed, continuing from
the previous page, under a work order the HUMAN authorizes and accepts. The Studio says what to draw from and keeps the
record; the drawing is Codex's own.

## Page direction packs

A page direction pack is a versioned document of type `PAGE_DIRECTION` (see DOCUMENTS.md): the creative direction
for a run of pages, kept exactly as written.

- **Its pages are its own headings.** A section that starts with a heading such as `# PAGE 7`, `## BOOK PAGE 7` or
  `### Page 007` (levels 1 to 3) is the section of page 7. It runs to the next heading of the same or a higher level.
  The text before the first page section is the pack's common part: what applies to every page in it. A heading up to
  three spaces in counts; one inside fenced code is text. A pack is refused, and blocks every page it would direct, when
  it has two sections for one page, a page 0, a page number with letters (`PAGE 1A`), or one heading for several
  pages (a spread such as `PAGE 7-8` or `PAGES 7-8`: give each page its own heading). Only `#` headings count, not
  underlined ones.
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
- **The direction:** the appointed pack with a section for the page, the section itself and the pack's common part,
  each bound by hash.
- **The previous page:** the project page for book page N-1. A page's book number is the number its id ends with
  (`BOOK_PAGE_007` is page 7). When that page is SELECTED, its approved artwork and lettered page are the continuity
  inputs. When it is not, its current artwork is given, marked NOT SELECTED, with a warning.
- **The new page's id** follows the nearest page's prefix and width (`BOOK_PAGE_008` after `BOOK_PAGE_007`).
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
  inputs, with their hashes. The page section and the common part are written next to the work order, in its folder, as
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
- **Accepting** copies the image into `assets/art/` as an artwork candidate. No page is made and nothing is selected.
  The page is then made from it with `page.add page=<new page> art_asset=<the candidate>`.

## Limits

- The Studio does not read the direction's meaning: it finds the page's section by its heading and passes it on.
  Whether the drawing follows it is for the HUMAN to judge when accepting.
- Batch preparation of several pages, working-art acceptance as its own record and composition proposals come later.
- Like every local record, these are protected by checks, not by cryptography.
