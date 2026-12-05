# Dialogue extensions, dialogue successors and artwork successors

A page's dialogue is its script, bound by hash (`pages/<PAGE>/DIALOGUE_BINDING.json`). Sometimes the HUMAN adds a line to
one panel without rewriting the script, revises a page's dialogue, or accepts a new artwork as the successor of an
earlier one. The Studio keeps each of these as a **record**, made from a **HUMAN authorization document**, and checks it
with the lettering core's own validators.

## The HUMAN authorization document

The authorization is a project document (`docs/DOCUMENTS.md`), for example a note with the HUMAN's order. It counts
only when its CURRENT version was **appointed by the HUMAN in the Studio** (`decision.request kind=DOCUMENT_APPOINT`, then
the HUMAN confirms). An imported label is not enough until the HUMAN confirms it. The record binds that version's exact
bytes. An agent can write a version of the order; only the HUMAN appoints it.

The appointed version must **name what it authorizes**, so that one order cannot stand for another:

- the page id, as a whole word (for example `PAGE_004`; `PAGE_0040` does not name it);
- for an extension, every new line, word for word and in quotes (`"…"`, `“…”` or `'…'`); for a dialogue successor,
  every line that is new or changed in the same way, and the entry id of every line it removes;
- the panel of a new line must be a panel of the page;
- for an artwork successor, the earlier and then the new artwork (their sha256, the first 12 characters are enough; the
  earlier one first, so that an order for one direction does not authorize the other) and the extension it keeps, if
  any.

The Studio checks what an order **names**, not what it **says**: an order reading "do NOT add "Run!"" still names that
line. Appointing the order is the HUMAN's authorization, so the HUMAN reads it before appointing it.

A later appointment of the same document does not revoke a record already made: records are history. `authority.list`
shows, for each record, whether its authorization version is still CURRENT (`authorization_still_current`).

## The records

Records are written once, content-addressed, under `sources/authority/<KIND>_<SHA256>.json`. `authority.list` lists
them, with what they name, and reports a file whose bytes no longer match its name.

| Record | Operation | What it says |
|---|---|---|
| `DIALOGUE_EXTENSION/v1` | `extension.create` | New lines after the page's script, for named panels. Each line has a new id; no script line is replaced. It names the script it extends (hash) and the artwork it was authorized against. |
| `DIALOGUE_SUCCESSOR/v1` | `successor.create_dialogue` | The revised dialogue of a page as a whole, beside the script it revises (hash), with what was added, removed and changed. |
| `ARTWORK_SUCCESSOR/v1` | `successor.create_artwork`, and every `artwork.replace` | The page's current artwork succeeds an earlier one (`parent_source_sha256`). It approves no dialogue, regions or lettering. It names the regions kept from the earlier artwork (`RETAINED_FROM_PARENT_ARTWORK`). It may name an extension made against the earlier artwork. |

An entry file for `extension.create` and `successor.create_dialogue` is a JSON list of
`{entry_id, panel, reading_order, speaker, text}`, the same shape as the script's entries.

## Rules

- **The script is never rewritten.** The dialogue binding, the scripts and every page state stay as they are. Creating a
  record appoints nothing on a page.
- **Validated by the core.** A record is checked with the validator the lettering core uses when a page appoints it
  (`sandwich_lettering/dialogue_extensions.py`). A record it refuses is not kept.
- **An extension made against an earlier artwork works only through a successor that names it.** After the artwork of a
  page changes, its extension is refused, unless an `ARTWORK_SUCCESSOR/v1` for that change names the extension.
- **A replacement by the HUMAN leaves a record.** *Replace artwork: use* in the Studio writes an `ARTWORK_SUCCESSOR/v1`
  before the new draft revision. Its acceptance record is that replacement (the confirmation phrase, the preview it was
  based on). Its evidence is the check the replacement was based on, and it names the regions kept from the earlier
  artwork. The page does not appoint it: the lettering and regions are unchanged, as before.
- **A replacement an agent carries out under a HUMAN authorization** (`artwork.replace authorization=<document>`)
  writes the successor too. HUMAN authorization and agent execution are separate: the authorization is a document whose
  CURRENT version the HUMAN appointed and that names the page and both artworks; that version is the successor's
  acceptance, and the replacement's own record (the agent, its claimed instruction, the preview) is kept as evidence with
  `carried_out_by: AGENT`. An authorization that does not hold refuses the replacement. Without one, an agent's
  replacement is a draft edit on its claimed instruction and writes no successor.
- **A replacement under a work order** (`artwork.replace work_order=WO-…`): an artwork work order of the page that the
  HUMAN authorized and accepted, whose accepted image is the new artwork and whose bound source is the artwork it
  replaces, is the HUMAN authorization. Its `ACCEPTED` event is the successor's acceptance
  (`PRODUCTION-WORK-ORDERS.md`).
- **Written once.** A record that exists is never changed or removed. A record whose check fails is removed only when
  the same call wrote it. A replacement that fails after its records were written leaves them unused; they appoint
  nothing.

## Limits of this version

- Appointing a record on a page (adding the new lines as balloons, re-checking the fonts for them, using a revised
  dialogue as the page's dialogue) is not part of this version. Pages imported with an appointed extension or successor
  keep working as they did (`docs/IMPORT-CONTRACT.md`).
- Records have no Studio view yet; `authority.list` reads them.
