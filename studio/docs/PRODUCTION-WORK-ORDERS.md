# Production work orders: repair, rework, normalization

A page's artwork often needs another try: a hand with six fingers, a sky that is too dark, panel borders that are
uneven. The image work is done by Codex with its own tools. The Studio says exactly what is to be done, from which
artwork, checks what comes back, and keeps the record. **HUMAN authorization and agent execution are separate:** the
HUMAN authorizes the work and accepts the result in the Studio; Codex carries it out.

## The work orders

| Operation | The note | Result |
|---|---|---|
| `PANEL_REPAIR` | required: which panel(s), what is wrong, what to repair | the page artwork with those panels repaired, plus `REPAIR.md` |
| `PAGE_REWORK` | required: what to change | a reworked page artwork, plus `REWORK.md` |
| `ARTWORK_NORMALIZATION` | optional: what to normalize | the page artwork normalized (colour, levels, borders), every panel kept as drawn, plus `NORMALIZATION.md` |

Every one is bound to the page's artwork as it is when the work order is prepared: that is the **repair source**. The
result is one PNG or JPEG of exactly that artwork's pixel size, and a short UTF-8 text saying what was done. The
product checks both (`workorder.validate`); anything else rejects the result.

## The flow

1. **Prepare.** In the Studio (Work orders: operation, page, the note) or by the agent (`workorder.prepare operation=PANEL_REPAIR page=… note=…`).
2. **Authorize.** The HUMAN reviews and authorizes it in the Studio. Preparing authorizes nothing.
3. **Execute.** Codex starts it, makes the image, and submits it (`workorder.start`, `workorder.submit`, `workorder.validate`).
4. **Accept.** The HUMAN accepts the result in the Studio. The image is copied into `assets/art/` as a candidate; no page
   changes yet. For these three work orders, accepting also lets Codex put that image on the page: the Studio says so
   next to the Accept button, and the work order says so in its deliverable.
5. **Use.** The agent previews the candidate on the page (`artwork.preview_replacement`) and puts it on the page with the
   work order: `artwork.replace … work_order=WO-…`. This is a new draft revision, with balloons and dialogue unchanged.
   It also writes the `ARTWORK_SUCCESSOR/v1` (`SUCCESSORS.md`):
   - its acceptance is the HUMAN's `ACCEPTED` event of the work order;
   - its evidence is the work order, its result receipt, the check the replacement was based on, and the replacement's
     own record (the agent, its claimed instruction);
   - it names the regions kept from the earlier artwork for a fresh look.
6. **Archive.** `run.add_attempt … work_order=WO-…` keeps the try in the page's runs (`RUNS.md`): the order, the journal,
   the image (`ART`) and its text (`RECEIPT`).

A work order authorizes this replacement only when all of these hold:
- its journal went through the HUMAN in the Studio, in order: prepared, reviewed, authorized, executing, result ready,
  validated, accepted (the review, the authorization and the acceptance by the HUMAN, on the Studio's browser channel);
- it is one of the three work orders above, for this page (an `ARTWORK_CANDIDATE_FOR_PAGE` order says that it is not
  placed on the page, so it authorizes no replacement);
- its accepted image is exactly the new artwork;
- its repair source is exactly the artwork being replaced;
- it was not used before on this page (after an undo, a new try needs a new work order).

Otherwise the replacement is refused (`WORK_ORDER_DOES_NOT_AUTHORIZE_IT`). Nothing here selects, finalizes or approves a
page.

## References and regions

How the image work itself is done (references in their roles, the image tool's limit, the least destructive repair) is
in IMAGE-METHOD.md. A repair or rework can name a `cast` (the characters in the region, whose identity files Codex
gets) and a `reference_limit`; without a cast it has no reference images. `PANEL_REPAIR region=x,y,w,h` or `region=P3`
bounds a repair: on acceptance only the region is taken from the result, into a copy of the bound artwork, and the
acceptance records how much the result had changed outside it.

## Limits of this version

- Like every local record, the work order's journal is protected by checks, not by cryptography: a program running as
  the user that rewrites a whole journal consistently cannot be told apart from the HUMAN's own.
- Repair-source selection is the page's current artwork when the work order is prepared; choosing an earlier attempt as
  the source comes later.
- Batch preflight is not part of this version (composition proposals and working-art acceptance: PAGE-PREPARATION.md).
