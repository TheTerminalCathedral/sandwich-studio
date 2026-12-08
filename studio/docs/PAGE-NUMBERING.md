# Book page numbering: renumbering and inserting pages

A page keeps its id for ever: every draft, approval, work order and run names it by that id. Its **book number** is,
until the HUMAN decides otherwise, the number at the end of its id (`PAGE_007` is book page 7).

## A new numbering

- **An agent proposes, the HUMAN confirms.**
  - `pages.insert at=4 reason=...` proposes a new book page 4. The pages from 4 on move one on, and an id is reserved
    for the new page: the stem of the nearest page with the new number, and a letter when that id is taken
    (`PAGE_004B`).
  - `pages.renumber numbers=PAGE_009=8,PAGE_008=9 reason=...` proposes other numbers for named pages.
  - Either one checks that no two pages would have one number, keeps the proposal content-addressed under
    `sources/numbering/proposals/`, and files the decision `PAGE_NUMBERING`. Nothing is renumbered until the HUMAN
    confirms it in the **Inbox**, or arranges the book directly in Production (*Arrange the book*); the Studio shows every page that moves, from and to.
- **Epochs.** A confirmed numbering is an epoch, `sources/numbering/epochs/<NNNN>.json`. It is written once, names the
  previous epoch by hash, and lists every number it changed. The epochs are the crosswalk between numberings
  (**Production → Book numbering**, `pages.numbering`). A damaged chain is refused, never guessed around.
- **Stale proposals.** A proposal made on an earlier numbering is stale once another numbering is confirmed; propose
  again.

## What a new numbering changes

- **Nothing is renamed, moved or rewritten.** Pages, drafts, approvals and work orders keep their ids and their bytes.
- **Preparations follow it.** The preparation of a book page reads the new numbers, so work orders prepared before go
  stale. The reserved id is the page the next image work order makes.
- **Documents written for the earlier numbering stop the pages that moved.** The appointed page map, and the appointed
  page direction pack of a page whose number changed, are for the earlier numbering if they are the versions that were
  appointed when the numbering was confirmed. They block the preparation (`PAGE_MAP_FOR_EARLIER_NUMBERING`,
  `DIRECTION_FOR_EARLIER_NUMBERING`) until the HUMAN appoints versions for the new numbering. A proposal can name
  documents already written for the new numbering (`numbered_documents=`); the HUMAN sees that in the decision.
- **A number held by a renumbered page.** If a page was moved away from a number and a new page is wanted there, the
  preparation says `PAGE_ID_TAKEN`: insert the page instead, which reserves a free id.

## Limits

- The Studio's page list keeps its own order; the book number is shown in Production.
- Two pages with one number (for example a page added later whose id ends in a number already given) block both until
  the HUMAN confirms a numbering that separates them.
- Spreads (one heading for two pages) are not supported in direction packs; each page has its own number.
