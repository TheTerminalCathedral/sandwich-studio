# Lettering editing: defaults, several balloons, placement, line breaks, consistency

Edits that act on more than one property or more than one balloon. Each one is a new working revision of the draft
(one Undo takes it back), runs through the same checks and layout as every other edit, and approves nothing. An agent
uses them on a HUMAN instruction, recorded as its claim; an agent never unlocks anything or marks a property as set by
the HUMAN.

## Reset to defaults

*Reset to defaults* in the lettering editor (agent `lettering.reset_defaults`) gives a balloon what a new page gives
it: the NORMAL balloon style, no emphasis, the page's font family and size, the creation width, normal body size, an
automatic tail tip and attachment, and computed line breaks.

- **The creation width follows the words.** It is the width of the text on one line with some room around it, at least
  42 pt and at most the panel's width less a margin (150 pt at most, and 60 pt in a very narrow panel). A short answer
  gets a small balloon; a line that is longer than that gets the widest one and is broken into lines. Until
  0.8.0-beta.1 every balloon got the widest one, so resetting a balloon from an older page can make it narrower. One
  Undo takes it back.
- **A caption without a speaker stays a caption.** It has nobody to point at. A caption whose speaker has a known place
  in the panel becomes a balloon with a tail again.

- **Chosen line breaks are dropped** (also under a width lock); a later width change computes new ones.
- **Locks are kept.** A locked width, body size, tail tip or tail attachment stays as it is, and the record says which
  lock kept what (`kept_by_lock`).
- **The position stays.** Where a balloon sits is not a default.

## Several balloons at once

Under *Several balloons* in the editor, tick balloons and choose one change: reset to defaults, a text style for the
whole text, a balloon style, a text size (0 for the page default), or *Lock position*. The agent uses
`lettering.preview_batch_edit` and `lettering.batch_edit` (balloons, then `reset`, `family`, `size_pt`, `text_style`,
`balloon_style`, `lock`).

- **Preview first.** *Preview* makes the change on a copy. It shows what would change, and which findings it would add
  or remove. Nothing is saved.
- **One revision.** *Apply* checks the change as a whole and saves it as one revision; one Undo takes all of it back.
  If one part is refused (an unknown balloon, a face that is not qualified, a caption without a speaker that would get a
  tail), nothing is changed, and the message names the balloon.
- **Locks only go on.** A batch can lock; unlocking stays a HUMAN decision, one property at a time. An agent cannot
  undo a change that added locks.

## Captions

The style *Caption box* draws a box without a tail. It can be put on any balloon and taken off again: a balloon that has
a speaker gets its tail back. A caption that has no speaker, or whose speaker's place in the panel is not known, cannot
get a tail (`CAPTION_HAS_NO_SPEAKER`, `SPEAKER_PLACE_NOT_KNOWN`); set its speaker with *Edit dialogue* in Pages, also
when it is the same one: when the place is not known, you are asked where the tail points.

## Editing the dialogue of a page

*Edit dialogue* in Pages changes, adds or removes lines on a page that is already lettered. An assistant can only propose
it (`page.propose_dialogue_revision`, then `decision.request kind=DIALOGUE_REVISION`); you decide in the Inbox. The
appointed script is not rewritten.

- **You see every change first:** text, speaker, panel, reading order, additions, removals and where tails point. The
  window on the desktop says the same, shortened when it is long. What is applied is what you were shown; if anything
  is different by then, nothing is applied.
- **Everything else stays:** sizes, fonts, connections, layers and every balloon that is not edited. In the edited
  balloon, bold and italic stay on the words that are still there. What cannot be kept is listed under *What is lost*.
- **New words in a long line** (10 to 18 words) with emphasis, or in a font or size that is not the default: up to 12
  words keep the balloon when they fit its width. Otherwise the line gets a compact balloon, because this version cannot
  lay it out in a normal one in a reasonable time. The preview says so. A caption of that length loses its emphasis, and
  is refused in a font or size that is not the default. A page with such a line is slower to open and to edit.
- **Tails.** A tail points at the speaker's own place when that is certain. Otherwise you choose: a place on the page, a
  new place, or a caption without a tail. Nothing is applied before you have chosen.
- **Problems.** A technical problem that was already on the page is shown and does not stop you. A new one, or one that
  gets worse, does.
- **Locks.** A change that would move a locked balloon or tail is refused and names it.

## Automatic placement

*Place automatically* (agent `lettering.auto_place`, optionally for named balloons) places the balloons nobody has
placed: those still at the position a new page gave them, not locked, and not moved by the HUMAN. Fixture and imported
balloons, and every balloon the HUMAN placed, stay where they are.

- **Mechanical and deterministic.** The same page always gives the same placement; no model and no randomness are
  involved.
  - Each balloon, in reading order, is tried at a grid of positions in its panel.
  - It is placed where it covers least of the other balloons, the critical protected features, the contextual
    clearances, the speaker targets and the way the tails of the balloons already placed are likely to take.
  - It goes near and above its speaker target, and an earlier balloon is not put below a later one.
- **A proposal on the page.** The placed balloons are marked `AUTO_PLACEMENT`; the record says which were placed. Move
  any of them: what you (or Codex on your instruction) move is no longer placed automatically.

## Line breaks

*Line breaks…* (agent `lettering.reflow_options`) lists the line breaks a balloon can have at its width. Each option
passed the exact fitter, and the best come first: fewest lines, then least height. *Use these lines*
(`lettering.apply_reflow option=N`) keeps the chosen one. A later change of the width or the text computes new line
breaks; a dialogue revision says so before it is applied.

It is offered for balloons of the default type: the page's font and size, no emphasis, no compact layout. For other
balloons the line breaks are computed.

## Consistency

*Check lettering consistency* in Production (agent `production.lettering_consistency`, for all pages or named ones) reads the
saved draft of each page and reports:
- **Within a page:** balloons whose font family, text size, balloon style, emphasis, body size or layout (compact,
  chosen line breaks) differ from what most balloons of the page have, with where the value was set (the balloon, its
  panel, the page);
- **Across pages:** pages whose usual value differs from what most pages have;
- **Spacing in the text:** double spaces, spaces at the edges, a space before punctuation, tabs or non-breaking spaces.

It is advice: a difference can be intended, and you decide. Nothing is changed.

## Limits

- Compact shout envelopes (a fitted jagged shape for a long shout) are not created from scratch in this version: the
  compact search can refuse a jagged balloon (`FONT_REDUCTION_POLICY_REQUIRED`). Jagged balloons keep their normal
  shape.
- New balloons are not made compact when a page is created; *Make compact…* is used per balloon.
- Placement works with rectangles: the balloon's box and the regions' boxes. It does not look at the artwork.
- Line-break options are offered only for balloons of the default type.
