# Image method: references, limits and repairs

How Codex makes the images of a comic under a work order: which references it gets, how they fit the image tool, and
how a repair changes only what it repairs. It is the method that held up in real production before the Studio, kept
here as practice, not as a tool's limits. The Studio prepares and records; Codex makes the images with its own tools,
under a work order the HUMAN authorizes and accepts (see PRODUCTION-WORK-ORDERS.md and PAGE-PREPARATION.md).

## Art first

The recommended default: the artwork of a page is drawn without its lettering, and the Studio letters it afterwards.
The creator decides: where the page direction or the HUMAN's note asks for text in the art (sound effects drawn into
the art, hand lettering, a caption that is part of the picture), Codex follows it and says so in the work order's record.

- No balloons, captions, speech, sound effects as lettering, speaker names or planning labels in the art, and never the
  prompt itself.
- Leave clear space where the dialogue will go, most where the dialogue is densest.
- Text that is part of the scene (a sign, a screen, a label on an object) is drawn exactly as the direction gives it,
  on its surface and in its perspective. Nothing else is written.

## What the prompt carries

- **Only what is meant for the image.** A page section of a direction pack can hold more than drawing instructions:
  what the reader should understand, questions to test the page with, what must be preserved, change notes. Give the
  image tool the parts meant for the drawing (the page prompt, the panel direction, what is shown and what changes);
  keep the rest for judging the result. A question that tests the page is never sent with the page it tests.
- **Dialogue is not sent as text.** Exact words reach the page through the lettering, not through the image.
- **A useful order:** the format and the panels (count and reading order, from the approved composition); the art-first
  rules; one line per reference image with its role (the work order's legend); the style; the closed cast, one body per
  character; the direction as written; panel by panel; continuity; and what this call may do (one candidate).
- **A prompt carries panel count and reading order, not layout.** Sizes, gutters, borders and the page grid come from
  the approved composition and the editor, not from words.

## References have roles

Every reference image Codex gets has one role, and the work order says it next to the image (`IMAGE 1, ...`):

- **IDENTITY:** a character's master files (see MASTERS.md): who the character is. Only identity files carry identity.
  Several files of one character are one person, never more people.
- **LOOK:** what a character wears or how it is styled on these pages: never who it is, never pose or placement.
- **Composition:** the approved composition's sketch and boxes: where things are on the page. Only the composition
  decides the layout; references never do.
- **Continuity:** the previous page (its SELECTED artwork, or its current artwork marked NOT SELECTED): what has to
  carry over (place, light, objects, clothes). Not its layout, cast or text.
- **The page artwork** (repairs): what is kept.

The order is fixed: identity files, then LOOKs, then the work order's own inputs. The creative direction is the page
direction's own text, given apart from the references (PAGE-PREPARATION.md); the legend of the images is written by the
Studio, not mixed into the direction.

## The cast

`cast` names the characters whose references Codex gets: `CHARACTER_ID`, or `CHARACTER_ID/<LOOK label>` for a LOOK
file of that character, separated by commas (agent `workorder.prepare cast=...`, CLI `--cast`, or the Studio's Work
orders view).

- A character's APPROVED or SELECTED identity files are used when there are any; otherwise its candidates, with a
  warning in the work order (`IDENTITY_NOT_APPROVED`). A character with no identity file is refused.
- **Name everyone who is seen.** Every person who is visible on the page should be in the cast, or be an anonymous
  extra. A character that is drawn without its identity files drifts.
- **A repair names only the characters in the region it repairs.** A repair without a cast has no reference images at
  all: the surrounding artwork carries identity and style, and extra images invite changes nobody asked for.

## The image tool's limit

Image tools accept a limited number of images in one call, and the number differs between tools and changes over
time. It is given with the task (`reference_limit`, CLI `--reference-limit`), never assumed. Without it, every reference
is its own image.

- **Over the limit, identity files share sheets.** Two identity files of two different characters are put on one
  reference sheet: stacked, each at its own pixels (no scaling, cropping, rotation or recolouring), on neutral grey, with
  nothing written on it. The fewest sheets needed are made, from the end of the order. The work order's legend says
  which cell is whose identity, and that the sheet is transport only: its layout means nothing.
- **Nothing else is packed.** LOOKs, the composition, continuity and the page artwork are always their own images.
- **Nothing is dropped, split or resized to fit.** If pairing cannot bring the count within the limit, the work order is
  refused (`REFERENCE_BUDGET_EXCEEDED`). The HUMAN decides: a smaller cast, another tool, or the work in more than one
  order.
- The sheets are written next to the work order (`work-orders/<id>/references/`) and bound by hash; a result is
  refused if one was changed.

Say every image in the prompt. The legend lines of the work order are written so that they can be given to the tool as
they are. An image the prompt does not mention may be ignored, and a character may be drawn from text alone.

## Repairs

A repair is an image call too, and the most common one. What made repairs work:

- **The least destructive route first:** a size or border problem is normalization (`ARTWORK_NORMALIZATION`); one
  defect in one place is a panel repair (`PANEL_REPAIR`) with a region; a panel that has to be redrawn is a panel repair
  of the whole panel, with the masters of the characters in it; several panels or the page's structure is a rework
  (`PAGE_REWORK`). One named defect per repair.
- **The region is the repair.** `PANEL_REPAIR region=x,y,w,h` (artwork pixels) or `region=P3` (that panel's box)
  bounds it. Codex may work on a larger crop for context (a tool often returns a canvas of its own shape; choose a crop
  of that shape around the region, and put the result back at the crop's place and size), but delivers the whole page
  artwork at its exact size. On acceptance the Studio takes only the region from the result, into a copy of the bound
  artwork: everything outside the region is the artwork's own, by construction. The record says how many pixels the
  result had changed outside the region, and whether it changed the region at all.
- **Faces, expressions, pose and who stands where are not small repairs.** They change a character's identity or the
  page's staging: give them the character's identity files and look at the result closely, or rework the panel.
- **The current page is what is kept.** A repair starts from the bound page artwork, the current one, not from an
  older attempt; an earlier version is a source only for its own region, when the HUMAN says so.
- **The repair source.** `PANEL_REPAIR region=... repair_source=<path>` (CLI `--repair-source`, the Studio's Work
  orders view) names that earlier version: an artwork the page was bound to before, or an ART file of a run attempt of
  the page (Production → Runs shows its path). It must have exactly the current artwork's pixel size, so that the region
  is the same place in both. It is given to Codex as a read-only input ("take from it only inside the repair region"),
  bound by its hash, and recorded in the work order and in the effect of the HUMAN's acceptance. A source that changes
  after the order was prepared is refused (`REPAIR_SOURCE_CHANGED`). The current artwork stays the target: on acceptance
  only the region is taken from the result, as for every region repair.
- **Rectangular panels only.** A region repair works on a panel or a rectangle inside one. Overlapping or inset panels
  are reworked, because a rectangle around one of them takes part of its neighbours.
- **A few tries, then a person.** Make one or two attempts per defect. If they do not hold, write what each attempt
  fixed and broke, and the HUMAN decides how to go on; do not keep rerolling.
- **Never feed a rejected result back in,** and never widen the region after the call to make a result fit. A new
  attempt starts from the bound artwork again.

## First usable preview and revision scope

- **Show the first usable full-page preview first.** When an authorized new-page work order produces a usable full-page
  image, submit and present that preview for the HUMAN to review before starting further creative image attempts, unless
  the HUMAN explicitly authorized multiple drafts or passes up front. Permission for the first image is not permission
  for unsolicited creative retries. Brief automatic retries for failed file generation or format validation remain
  acceptable within an authorized order.
- **Separate constraints, visual intent and creator-reserved criteria.** In the work order, identify explicit
  constraints and cite their bound sources; keep them separate from the intended visual effect and from criteria
  reserved for the HUMAN's judgment.
- **Separate measured checks from visual review observations.** When presenting the first preview, clearly distinguish:
  1. checks performed by Studio or measured directly (dimensions, file format, input hashes, region bounds);
  2. observations from Codex's visual review of the image; and
  3. anything that could not be verified.
  For each relevant visual discrepancy, identify the panel, the bound source requirement, what is visible, and its
  consequence. Never present a visual inference as a validation result.
- **Recommend the smallest usable scope; the HUMAN chooses.** Recommend keeping the draft when its overall read holds,
  `PANEL_REPAIR` for a localized issue (leaving unselected panels untouched), or `PAGE_REWORK` for structural changes.
  The HUMAN chooses both acceptance and revision scope in the Studio review.
- **Repair retry limits apply only inside an authorized repair scope.** The guidance below to try one or two attempts
  per defect applies within an already authorized repair order; it does not authorize reworking a new page candidate
  before the HUMAN has seen the full preview.

## Judging the result

- **Checks first, eyes second.** What the record can say (size, region, inputs, which references were sent) is not
  asked of a person.
- **Read it cold first.** Before reading what the page was meant to say, look at it as a reader: what happens, why the
  next thing happens, what changed, what is unclear. Then compare it with the direction and its questions.
- **No scores.** A good category never makes up for a failed one. A missing beat the story needs is a gap; what cannot
  be told from the picture is written as not verifiable, never as a pass.
- **Say why a failure happened.** If the direction never reached the call (missing or unclear in what was sent), fix the
  order and try again: it is not a failed attempt. If it was sent and not followed, it is.
- **A passing check is not acceptance.** A repair whose region is clean can still look wrong at its edges. Look at the
  result at full size, with the page's lettering over it, beside the bound inputs: the identity of every character,
  the LOOK, the composition, the continuity with the previous page, and (for a repair) the region's edges. Name the
  balloons and tails that will have to move.
- Write in the work order's record what was asked, what was given, and anything that was not followed.
- Accepting a result is the HUMAN's decision in the Studio. A rejected result stays in the work order's history; an
  accepted one is a candidate until the page uses it, and the earlier artwork stays in the page's history.

## Images outside pages

Style experiments, character designs, identity master candidates and concept art are `CREATIVE_IMAGE` work orders
(`CREATIVE-DEVELOPMENT.md`). The same method holds, with these differences:
- **The brief is the direction.** Read the work order's note. Make what it asks, as many options as it asks for, up to
  eight.
- **Comparable options.** When options are to be compared, keep everything the same but the thing being explored: one
  scene in several looks, one character in several designs.
- **Inputs keep their roles.**
  - An earlier image named in the work order is a starting point, not an approval.
  - Identity files carry identity; a LOOK carries wardrobe.
  - The appointed style authority is the look of the book. Follow it, unless the brief asks to explore away from it.
- **No art-first rule.** These images are not lettered, but draw no labels or prompt text into them unless the brief
  asks.
- **Write `CREATIVE.md`:** what each image is, by its file name; how it was made; and what of the brief was not followed.

## Google Antigravity (`image-generator` / Nano Banana)

When Google Antigravity carries out an authorized image work order using its built-in `image-generator` subagent
(powered by Nano Banana), observe these verified runtime traits:

- **Reference ingestion:** Pass the exact local Windows paths of the bound reference images and neutral-grey sheets
  from `WORK_ORDER.md` along with their `IMAGE 1, IMAGE 2, ...` legend lines. (Multi-image local path ingestion was
  verified in live smoke testing; the exact maximum reference count enforced by the `image-generator` subagent wrapper
  compared to Nano Banana's 14-image API limit has not yet been stress-tested.)
- **Output location & format:** `image-generator` writes `.jpg` files into Antigravity's artifact directory rather than
  directly into the comic folder. Copy or stitch the returned image into `cache/agent-results/<WID>/` before calling
  `workorder.submit`.
- **Fixed aspect-ratio presets vs US Comic pages:** `image-generator` snaps outputs to fixed aspect-ratio presets (for
  example `2:3` at `832x1248`, which is +3.14% wider than the US Comic `477:738` page ratio):
  - `PAGE_ARTWORK_FROM_DIRECTION`, `COMPOSITION_PROPOSAL`, and `CREATIVE_IMAGE` accept any valid upright dimensions
    directly (lettering fits via `UNIFORM_CONTAIN_NO_STRETCH`).
  - For `PANEL_REPAIR` and `PAGE_REWORK`, run `workorder.prepare_crop id=<WID>` to produce a model-friendly aspect-ratio
    context crop (for `PANEL_REPAIR`) or neutral-grey padded canvas (for `PAGE_REWORK`), pass that prepared image to
    `image-generator`, and run `workorder.stitch_crop id=<WID> generated="<path>"` to verify aspect ratio (refusing >1.5%
    distortion), resample cleanly with Lanczos, and stitch/unpad back to exact bound page pixel dimensions before
    `workorder.submit`. `PAGE_REWORK` also supports opt-in `size_fit=true` (1% aspect tolerance, recording original vs
    fitted dimensions on acceptance) when the generator already matches within 1%.

## Limits

- The Studio does not look at the images: it binds them, plans the references and keeps the record. Whether a drawing
  keeps a character's identity is for the HUMAN to judge.
- Locations and props are named in the cast like characters (docs/MASTERS.md); their files come after the identities and LOOKs and are never paired on a sheet.
- Continuity crops of single panels are made by Codex when needed, from the continuity image it is given.
