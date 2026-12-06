# Panel borders and panel size

A page can carry a **border layer**: one transparent image at the artwork's pixel size, drawn over the artwork and
behind the lettering (`PANEL_BORDER_LAYER/v1`). The artwork itself is never changed. Codex draws the borders under a
work order the HUMAN authorized; the Studio keeps only what the HUMAN accepted, and only inside each panel's border band.

## A border work order

`workorder.prepare operation=PANEL_BORDER page=… panels=P1,P3` (CLI `--panels`, the Studio's Work orders view; no
panels: every panel of the page). For each panel the Studio writes, next to the order and bound by hash:

- **the crop:** the panel as the page shows it now (the artwork with the page's border layer over it), cut at the
  panel's box in the artwork's pixels;
- **the mask:** white where the border may be drawn, a band along the panel's edge (5 % of the panel's shorter side, at
  least 6 pixels); black everywhere else.

WORK_ORDER.md lists every panel with its crop, mask and box, and the number of image calls: **one per panel, one after
another**. Codex returns `<panel>.png` per panel, of exactly its crop's size, and `BORDERS.md` (what was drawn, and any
panel that failed).

- **A style.** `border_style=<ID> intensity=<percent>` names a style of the catalog. Its base image goes to Codex as
  the look to follow, with its recipe and the intensity.
- **A size-only fit.** `size_fit=true` allows a return of the same proportions (within 1 %); it is scaled to the crop
  size, and nothing else is changed. Without it, a return of another size fails that panel.

## Each panel on its own

Validation checks the files (one image per named panel and BORDERS.md, nothing else), that the crops, the masks and the
page artwork are unchanged, and each panel's return:
- a missing, unreadable or wrongly sized return **fails that panel only**;
- the order is valid when at least one panel is usable.

## What the HUMAN accepts

Accepting the result keeps, for every usable panel, **only the pixels inside its mask**, as a transparent piece of the
crop's size (`assets/borders/pieces/<sha256>.png`). Nothing outside the mask can reach the page, by construction.
The acceptance records per panel:
- the fit (`EXACT` or `SIZE_ONLY`);
- how many pixels the return had changed outside the mask (advice: a rejected-looking return can still be accepted, and
  only its band is used);
- whether it changed the band at all;
- the failed panels with their reason.

Looking at a return before deciding: the Work orders card shows each panel as it is now beside what came back.

## Putting borders on the page

`borders.apply page=… work_order=… [panels=P1]` (agent) lays the accepted pieces over the page's border layer, at their
panels' places. It is a new draft revision that Undo takes back; applying panels one at a time gives one Undo each. It is
refused when the order was not accepted by the HUMAN, is for another page or another artwork, or a piece file changed, and for a panel that no longer shows what its border was drawn on (`BORDERS_PAGE_CHANGED`: its size or border changed since the order was prepared).

## Panel size

*Panel size* in the lettering editor (agent `lettering.panel_scale panel=P1 percent=60`) shows the art of one panel at
25 to 100 percent of its largest unclipped fit, centred in its slot on white, in the border layer. It is recorded in
`panel_image_scales` with the artwork it was made from. *As drawn* (no percent) removes it. A border drawn on that panel
is cleared by a size change: set the size first, then the border.

## The style catalog

`border_style.add id=INK_FRAME name=… file=<image> recipe=… intensities=25,50,100` keeps a style under
`sources/border-styles/<ID>/` (never overwritten); `border_style.list` lists them. A style is a base image, a recipe in
words and its intensity series.

## Limits

- A border layer holds at most 16 million pixels; larger artwork is refused when the order is prepared.
- Panels are rectangles: the mask is a band along the panel's box. Non-rectangular panels get a rectangular band.
- The Studio does not judge how a border looks: it keeps the band and records the rest. The HUMAN decides.
- A size change replaces the panel's area in the layer; borders on that panel are drawn again afterwards.
- Applying borders uses the accepted pieces as they are; a new border over an old one is laid on top of it.
