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
- **Every artwork replacement leaves a record.** `artwork.replace` (and *Replace artwork: use* in the Studio) writes an
  `ARTWORK_SUCCESSOR/v1` before the new draft revision. Its acceptance record names who replaced it (the HUMAN, or an
  agent with its claimed instruction). Its evidence is the check the replacement was based on, and it names the regions
  kept from the earlier artwork. The page does not appoint it: the lettering and regions are unchanged, as before.

## Limits of this version

- Appointing a record on a page (adding the new lines as balloons, re-checking the fonts for them, using a revised
  dialogue as the page's dialogue) is not part of this version. Pages imported with an appointed extension or successor
  keep working as they did (`docs/IMPORT-CONTRACT.md`).
- Records have no Studio view yet; `authority.list` reads them.
