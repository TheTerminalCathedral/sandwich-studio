# Production state and batch preflight

Where every page of the book stands, and which pages are ready for the next kind of work, checked all at once. Both
are read from the records every time; nothing is stored, generated or decided.

## The production state

`production.state` (Studio: **Production**) lists every book page: the rows of the appointed page map and every
project page with a book number. For each it gives:

- the page id (or the id an insertion reserved for it), and whether the page is in the project and in the page map;
- its **stage**: `PLANNED` (in the page map only), `IN_WORK` (a work order is open for it), `COMPOSITION_APPROVED`,
  `ART_ACCEPTED` (the HUMAN accepted its working art; the page is not made yet), `LETTERING` (a project page), `SELECTED`
  or `FINAL`;
- its approval, its current artwork, its work orders with their states, and the number of its runs.

Pages without a book number are listed apart. The whole state is bound by one hash (`state_sha256`): the same records
give the same hash. One page that cannot be read is marked `UNREADABLE` and never hides the others.

## The batch preflight

`production.preflight operation=<work order> pages=<targets>` (Studio: **Production → Check pages**) checks every
target page for one kind of work order and never stops at the first problem:

- **Targets** are book numbers (`4-8`, `4,6`; at most 24 pages) or, for work on existing pages, page ids. For
  `COMPOSITION_PROPOSAL` and `PAGE_ARTWORK_FROM_DIRECTION` no target means the next book page.
- **Each page** gets its blockers and warnings: the preparation's (page map, direction, previous page, numbering),
  a page already in the project or not in it, a work order of the same kind already open for it, a cast that does not
  close (an unknown character, a reference budget that pairing cannot meet), a missing note for a repair.
- **A ready page gets its closure:** exactly what its work order will be bound to (story version, page head or
  preparation, approved composition, numbering, every input with its hash, the reference plan) and its hash. The closure
  comes from the same fail-closed assembly that prepares a work order, run without writing anything (this is the frozen
  assembly of the earlier production practice).
- An approved composition that is missing is a warning (advice), never a blocker.

## Preparing the ready pages

`workorder.prepare_batch` (Studio: **Prepare work orders for the ready pages**) runs the preflight again and prepares
one work order for each ready page, up to the open limit (20 work orders waiting for review). Each is checked again as
it is prepared, and the result says whether its closure is the one the preflight showed (`same_as_preflight`). Every
work order is **prepared, not authorized**: the HUMAN reviews and authorizes each one under Work orders, or answers a
decision request for each.

## Runs in the Studio

**Production → Runs** on a project page shows its runs (`docs/RUNS.md`): every attempt with its actor, its work order and
its files by role, and the ART images of runs that read without a problem. The path under each image is what a panel
repair takes as its repair source (`docs/IMAGE-METHOD.md`).

## Limits

- The state and the preflight are computed on every read. With many work orders this takes a moment; nothing is cached.
- A batch prepares work orders of one kind with one cast and note for all its pages. Pages that need different casts are
  prepared in separate batches.
- A batch does not take a region or a repair source: a region repair is prepared for its own page.
