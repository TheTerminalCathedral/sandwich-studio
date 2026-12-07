# Creator tools: the story at a glance, ideas, change impact, sources of truth, history, the reader

Views that bring together what the records already hold. Only adding an idea and recording a checkpoint write anything,
and neither decides anything.

## The story at a glance

At the top of **Story** (agent `story.dashboard`):
- **the appointed story's scenes:** their lines, their speakers and the book pages mapped to them;
- **the scripts:** each with its CURRENT version, and whether that version was appointed or is only an imported label;
- **the book page by page:** its page map row (scene, script version, panels), its project page with the draft
  revision and stage, and *Continue editing*, which opens the page in the lettering editor.

## Working ideas

*Add idea* on the Story view (agent `ideas.add text=…`, read with `ideas.show`) adds one dated line to the working
ideas. They are a `NOTE` document (`WORKING_IDEAS`): each idea is a new version, earlier versions are kept, and it is
never appointed. Ideas direct nothing.

The working ideas, every document version, the creative images and the HUMAN's decisions also appear in the Creative
Archive under **History** (`CREATIVE-DEVELOPMENT.md`).

## What an appointment would change

`document.impact document=… version_id=…`, also shown in the Decisions card of a document appointment, says what
appointing that version would change:
- **a script:** the linked pages whose dialogue would no longer match;
- **a page map:** the book pages whose row changes;
- **a direction pack:** the book pages whose section, scene context or common part changes;
- **the visual canon:** the open image work orders bound to the style.

It also lists the open work orders that would go stale. It reads only.

## Sources of truth

**Production → Sources of truth** (agent `project.index`) lists, in one place:
- the appointed story;
- every document with its CURRENT version and who appointed it (the HUMAN, or an imported label);
- the style authority, the page map and the numbering;
- the library by kind, and the pages by stage.

## Page history and checkpoints

**History and checkpoints** on a page (agent `page.timeline`) shows, newest first, everything recorded for it: draft
revisions, review versions, SELECTED and FINAL records, checkpoints, runs and work orders, with links to the pictures of
review versions.

*Record checkpoint* (agent `page.checkpoint page=… label=…`) names exactly where a page stands: its draft revision and
state, its artwork, its SELECTED version and approval record, its FINAL record. A checkpoint is written once
(`reviews/checkpoints/<PAGE>/<NNNN>.json`) and names the one before by hash. It is a reference: nothing is flattened,
selected or made final.

## The reader

**Reader** (agent `book.reader`) shows the pages in book order (the numbering of `PAGE-NUMBERING.md`). Each page shows
its SELECTED version, else its latest saved preview, else its artwork, and says which.
- *Previous* and *Next*, or the arrow keys, turn the pages.
- *Fit / full width* changes the size, and *Open the picture* shows it alone.
- The reader remembers the page you were on.

## Limits

- **Collaboration packages:** packages for collaborators are the Layer 1 handoff with its creative documents
  (`STORY-HANDOFF.md`, handoff); there is no separate soundtrack or upload package.
- **The book list:** the story overview lists the book from the page map and the project pages; scenes are matched to
  page map rows by their scene id.
- **Timeline order:** the timeline is ordered by the times the records carry; runs carry none and come last.
