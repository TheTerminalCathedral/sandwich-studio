# Creative development: from a first idea to production, and the Creative Archive

**Sandwich Studio provides the creative environment. Each comic project provides its own creative identity.** A comic
can start with nothing but an idea. Story, style, characters, a Visual Bible and a page map are things the HUMAN and the
AI collaborators develop together, here, in any order. Exploring stays possible for the whole life of the comic.
Nothing is a mandatory stage, and nothing has to be appointed before you can try things.

**Start anywhere:** with a story, a visual style, a character, a world, a single image or any other inspiration. The
methods in this guide are recommendations from practice, not stages: use, combine, skip or revisit them as the comic
needs.

## Who does what

- **The HUMAN** decides. What becomes authoritative, what is kept, rejected or published is always the HUMAN's call,
  in the Studio.
- **Layer 1** (a creative AI conversation) explores with the HUMAN: ideas, alternatives, critique, proposals.
  - A recommendation is labelled as one, and a weak idea is called weak, with the reason.
  - Layer 1 writes briefs and directions; it changes nothing in the project.
- **Layer 2** (Codex, connected with *Connect Codex*) carries out authorized work through the Studio's operations. It
  turns a creative direction into documents, library entries and work orders, and makes images only under a work order
  the HUMAN authorized.
- **The Studio** keeps the tools, the durable project state and the shared context. It is not an AI provider and makes no
  creative decision.

## Working material and authority

Everything below can exist at the same time. Only the last rows are used by production automatically.

| What | Where it lives | Reaches an image work order? |
|---|---|---|
| Ideas, story directions, drafts | `ideas.add`; NOTE and other documents (`DOCUMENTS.md`) | Never by itself |
| Experiments: style tests, designs, concept art | results of `CREATIVE_IMAGE` work orders, in `assets/creative/` | Only when a new creative work order names it (`from_images`) |
| Rejected alternatives | rejected creative results; library files the HUMAN rejected | Never by itself: a library file the HUMAN rejected is never given. To revisit one, a new creative work order names it as an earlier image, marked `REJECTED` there, and the HUMAN authorizes that order |
| Working references | library files with status `CANDIDATE` (`MASTERS.md`) | Yes, with a warning, while a character or place has nothing approved |
| HUMAN-approved references and identity masters | library files the HUMAN approved or selected (a `REFERENCE_RULING`) | Yes: a character's approved IDENTITY files, LOOKs by label, places and props |
| Active visual CANON | the appointed CANON `VISUAL` document: the style authority (`CANON.md`) | Yes, to every image work order, bound by its version |
| The Creative Archive | `sources/archive/` and the records it reads | Never: historical material only |

Material moves up only through its own workflow:
- a `reference.add` makes a library candidate;
- a ruling by the HUMAN approves or selects it;
- a new document version that the HUMAN appoints becomes CURRENT.

Nothing moves up because it was archived, accepted as an experiment, or generated again and again. Consistent results
from the image tool are evidence, never approval.

## A journey, in no fixed order

One possible path. Begin at whichever point holds your inspiration, and go back and forth as you like.

1. **Ideas and story.**
   - Add ideas as they come (`ideas.add`, Story: *Add idea*).
   - Keep alternative directions side by side as NOTE documents, or as versions of an outline or story bible.
   - Scene scripts, a scene map and a page map come when they are useful. Appointing a version is the HUMAN's decision;
     earlier versions stay.
   - When revising, prefer the smallest layer that solves the problem: page, then script, scene map, CANON, then visual
     production.
2. **Visual style.**
   - Ask for several directions of the same subject in one `CREATIVE_IMAGE` work order (`purpose=STYLE`), so that they
     can be compared: one scene, several looks.
   - Inspiration images can be kept in the archive with their source and rights (`archive.keep file=… rights=…`), then
     named as `from_images`. Never assume third-party material is cleared for publication.
   - The HUMAN accepts or rejects, best with a reason. The next round works from the images worth pursuing.
   - Write what was learned into a CANON `VISUAL` document (the Visual Bible): qualities, an *avoid* list, the images it
     is built on. Each change is a new version that also says what did not change.
   - The HUMAN decides when it becomes authoritative, by appointing a version. Until then every look is an experiment.
3. **Characters, places, props and other entities.**
   - Add them to the library (`character.add`, `master.add kind=LOCATION|PROP|GROUP`).
   - Develop each with `CREATIVE_IMAGE purpose=CHARACTER|IDENTITY_MASTER|LOCATION|PROP|CONCEPT subject=<id>`, with
     `cast` for the references that must hold and `from_images` for the round before.
   - A useful split, which held up in practice: a rich design image of the character, and a clean identity master made
     from it for production. Wardrobe and styling are LOOKs, never identity.
   - Take an accepted image into the library (only this way: an image of `assets/creative/` without its work order is refused) with `reference.add character=<id> file=<image name> role=IDENTITY|DESIGN|LOOK
     work_order=<WO>`: it is a CANDIDATE that records its origin. The HUMAN approves, selects or rejects it under
     **Masters** (`REFERENCE_RULING`).
   - Make references when a need shows, not ahead of it.
4. **Into production.**
   - A page map, a page direction and, if wanted, an approved composition prepare a page (`PAGE-PREPARATION.md`).
   - `PAGE_ARTWORK_FROM_DIRECTION` then gets exactly the active authority: the appointed style, and the approved
     identities and LOOKs of its cast. No experiment and no archived alternative reaches it.
5. **Back to exploring, at any time.** A new location halfway through the book, a costume change, a second look at the
   style: each is the same loop. Production does not have to stop for it.

## Creative image work orders (`CREATIVE_IMAGE`)

For images that belong to no page yet: style experiments, character designs, identity master candidates, concept art of
places, props, creatures or anything else the HUMAN authorizes. No artificial page is needed.

`workorder.prepare operation=CREATIVE_IMAGE note="<the brief>"` (also in the Studio's Work orders view) takes:

| Argument | What it is |
|---|---|
| `note` | required: the brief (what to make, how many options, what must hold and why, what is free) |
| `purpose` | `STYLE`, `CHARACTER`, `IDENTITY_MASTER`, `LOCATION`, `PROP`, `CONCEPT` (default) or `OTHER`; the archive groups by it |
| `subject` | optional: the library entry it is about |
| `cast`, `reference_limit` | optional: references in their roles, as for every image work order (`IMAGE-METHOD.md`) |
| `from_images` | optional: up to 8 earlier images of this project to work from (`assets/creative/…`, `assets/art/…`, `assets/masters/…`) |

How it runs:
- **The same rules as every work order.** Preparing authorizes nothing; the HUMAN reviews, authorizes and accepts or
  rejects it in the Studio. The appointed style authority is an input when there is one. The order is bound to no
  story version and no page.
- **The result:** 1 to 8 PNG or JPEG images plus `CREATIVE.md`, which says what each image is, how it was made and what
  of the brief was not followed.
- **Accepting** keeps the images in `assets/creative/` as working material. No page, library entry or CANON changes.
- **Rejecting** keeps them too, as a rejected alternative for the archive, also when the result was not valid (the archive says so). They are never given to a work order, unless a new creative work order names one again to revisit it: it is marked `REJECTED` there.

A good brief:
- says what must stay identifiable and *why*;
- gives the latitude (how free the designer is), changes one thing per comparison set, and names the defect a retry is
  meant to fix.

## The Creative Archive

The significant creative journey of the comic, kept by default, for looking back and for bonus material later. It is
historical material, never active creative authority.

**What is archived automatically** (read from records the Studio keeps anyway, so nothing is copied):
- creative images, accepted and rejected, with the brief and the HUMAN's reason;
- the before and after of page artwork from work orders: new artwork, compositions, repairs, reworks;
- rejected page artwork and other page-production results, with their work order, page, the HUMAN's reason and the
  agent's record (also an artwork candidate the HUMAN rejected for a page). Their images are kept at the rejection,
  while automatic archiving is on. An image of `assets/creative/` never becomes page artwork through a file path
  (`page.add`, `artwork.import`): only through a new work order that names it, where it is marked `REJECTED`. Only safe, readable images
  of exactly the submitted result are kept;
- every version of the creative documents: ideas, outlines, scripts, CANON (including the Visual Bible);
- the HUMAN's confirmed decisions: story and document appointments, reference rulings, approved and FINAL pages;
- page checkpoints.

Page maps, lettering edits and other minor steps are left out.

**Agents take part.** An agent that sees a significant development keeps it explicitly: `archive.keep category=…
title=… items=WO-…,DOC:<DOCUMENT>@<version>,DR-…,PAGE:<page>,assets/…png summary=… rights=…`, or `file=` for a local
image.
- Its summary is labelled as written by an agent. The entry says whether the agent kept it on its own judgement or at
  the HUMAN's request.
- A *rationale* is only ever the HUMAN's own words: typed by the HUMAN, or the reason recorded with a HUMAN decision.
- Nothing is inferred, and no intention is invented.

**The HUMAN curates**, under **History → Creative Archive**:
- keep an item by hand, with your rationale;
- add notes;
- exclude or include an entry (excluded is hidden, never deleted);
- put entries into collections such as `MAKING_OF`.

An agent can propose collection entries (`archive.collect`) and add notes (`archive.note`). It cannot exclude anything.

**The setting.** Automatic archiving is on for every comic, new or existing, until the HUMAN switches it off under
History.
- **Off:** nothing is taken automatically from then on, and agents add nothing on their own judgement. Everything
  archived before stays.
- **Explicit requests still work.** The HUMAN keeps items in the Studio, or asks an agent to archive a particular item.
  - The agent then passes `at_human_request=true`, with the HUMAN's words as the instruction.
  - The entry records them as the HUMAN's request, as the agent passed them on. The Studio cannot verify them, and says
    so.
  - An agent never uses this for its own idea of what is significant.
- **On again:** what happened while it was off is not taken in afterwards.
- The setting never touches the technical history: journals, revisions, decisions, runs and backups.

**Browsing.** `archive.list category=STORY|VISUAL_STYLE|CHARACTER|CONCEPT_ART|ARTWORK_ALTERNATIVE|DECISION|MILESTONE
collection=… show_excluded=true`. The Studio shows the same, with the pictures.

**Storage and integrity.**
- Kept entries, notes, curation and the setting are written once each in `sources/archive/<NNNN>.json`, each naming the
  one before by hash. A damaged chain is reported, never guessed around.
- Images are content-addressed in `assets/`. Documents, work orders and decisions are written once in their own stores.
- So archived material stays when the working material moves on. Every item is checked again when it is shown: a
  missing or changed file is reported.
- The archive is part of every backup and restore.

**Not surveillance.** No conversations, no hidden reasoning, no credentials or connection records, nothing from
`cache/`, and no personal information beyond what you write into it.

## Bonus material

The archive is the source for supplementary material such as a making-of, character evolution, visual development,
concept art collections, alternative artwork, changed scenes, behind-the-panels notes or creator commentary.

1. Collect the entries in a collection: the HUMAN in the Archive, or an agent proposing with `archive.collect`.
2. Hand it to Layer 1 for editorial curation, in a context handoff that includes the collection: **Start Layer 1** in the
   Studio, or `handoff create --archive MAKING_OF`.
   - `archive/<COLLECTION>/ARCHIVE.md` and `ARCHIVE.json` carry each entry with its history, its labels (the HUMAN's
     words or written by an agent) and its known rights.
   - The pictures come as PNG files without metadata.
3. Layer 1 proposes; the HUMAN decides. **Nothing is published automatically**, and nothing in a handoff is cleared for
   publication. Check the rights of every item, above all inspiration material.

## Limits of this version

- A rejected creative image is always kept: it is creative working material that can be revisited. A rejected
  page-production result is kept only while automatic archiving is on. A result rejected while it is off
  can still be named in a kept entry (its work order), but its images are not preserved.
- There is no layout tool for an artbook. A collection is handed on as files and text.
- A creative work order makes up to 8 images per call. A larger exploration is several work orders.
- The setting is applied by the time a record gives: a document version imported later with an earlier date counts
  by that date.
- The archive checks every picture again when it is shown or served, so a very large archive takes longer to open.
- A handoff carries at most 200 entries of a collection (the newest) and as many pictures as its size limit allows; it
  says what it left out.
- A damaged archive record is reported and nothing archived is shown until the comic is restored from a backup.
