# History store: a comic's earlier history, kept as evidence

A comic that was made with other tools before Sandwich Studio has a history. Pages were reviewed and approved, versions
were selected, some were marked FINAL and later superseded, characters had masters, scripts went through versions, and
the creator gave orders. The history store keeps that history **inside the project**, as evidence, so that it stays
visible and checkable next to the work.

**History is never a Studio decision.** Nothing in the store approves, selects, finalizes, appoints or makes current
anything in the Studio. Studio approvals, decisions, the story source and masters never read the store as their state.
Only the HUMAN decides, in the Studio. Every view of the store says: *Historical, not a Studio decision*.

The **Creative Archive** (`CREATIVE-DEVELOPMENT.md`) is something else: the significant creative journey of the comic
made in the Studio, for looking back and for bonus material. It is shown in the same view, above the evidence.

## Commands

| Command | Agent operation | What it does |
|---|---|---|
| `history import-check --package <folder>` | `history.import_check` (READ) | Checks a history package. Reads only. |
| `history import --project <comic> --package <folder>` | `history.import` (IMPORT_SOURCE) | Keeps the package's history as evidence in the project. |
| `history show --project <comic> [--subject TYPE:ID]` | `history.show` (READ) | The history by subject, every file verified again. |

The Studio shows the same in **History**. `project.status` and `doctor` report how much history there is and whether
every file of it is unchanged.

## Where it is kept

```
sources/history/evidence/<RAW_SHA256><ext>                every evidence file, byte for byte, written once
sources/history/imports/<HISTORY_ID>/HISTORY_RECORD.json  one record per package (HISTORY_RECORD/v1)
sources/history/imports/<HISTORY_ID>/HISTORY_PACKAGE.json the package manifest as it was given
```

- **Write-once.** There is no command to change or remove history. A correction is a new package with a new entry
  and a relation to the old one.
- **Content-addressed.** The same bytes are stored once, whichever package or id names them.
- **Verified every time it is read.** A changed or missing file is reported as `HISTORY_EVIDENCE_CHANGED` or
  `HISTORY_EVIDENCE_MISSING`. Each record is also made again from its stored package manifest and evidence, by the
  builder of its own schema; a record that differs, or whose folder, id and package do not belong together, is reported
  as `HISTORY_RECORD_CHANGED`, and one of the wrong form as `HISTORY_RECORD_UNREADABLE`. A record whose files are
  unchanged but which this version cannot build again (a schema it does not know, or a check that has become stricter) is
  reported as `HISTORY_RECORD_NOT_VERIFIABLE`, which is not a sign of change. **A record with any problem is
  not shown at all**, so a changed claim is never displayed next to a missing file.
  Nothing is repaired or deleted. Restore the project from a backup. A damaged store never stops `project.status` or
  `doctor`.
- **Only its own files.** Reading the store opens only its own content-addressed evidence files (and a page import's own
  evidence folder); a record that names any other path is reported, never opened. The store is never read or written
  through a link.
- **A failed import leaves the store as it was.** Files that were already there are never touched, and folders the
  attempt made are removed again.
- **Backups, restores and upgrade snapshots** include the store, like every other durable file. The feedback check
  treats the store, and a history package, as comic material.
- The history of a page import (`sources/imports/*/IMPORT_RECORD.json`, see `IMPORT-CONTRACT.md`) is shown in the same
  view.

## The package

```
<package>/HISTORY_PACKAGE.json   schema SANDWICH_HISTORY_PACKAGE/v1
<package>/files/...
```

The package follows the rules of the import contract (`IMPORT-CONTRACT.md`, "The package"): relative paths under
`files/`, no links, every file read once and hash-bound, size limits, no unknown fields and no repeated JSON keys.

| Field | Required | Meaning |
|---|---|---|
| `schema` | yes | `SANDWICH_HISTORY_PACKAGE/v1` |
| `source` | yes | `{label, tool}`: names, not folder paths. |
| `evidence` | no | `[{id, file, sha256, hash_convention, historical?, recorded_path?}]`, exactly as in the import contract, with the same hash conventions (`RAW_BYTES`, `CANONICAL_LF_UTF8_V1`, `LEGACY_RAW_CRLF_UTF8_V0`) and the same recorded-path rule. |
| `history` | no | History entries, exactly as in the import contract. |
| `chains` | no | Hash-chained event logs (below). |
| `draft_histories` | no | Draft histories in the Studio's draft format (below). |

A package gives at least one history entry, chain or draft history.

### History entries

The entries, their kinds, `authority_status`, `decision_ref`, `evidence_status`, roles, shared subjects and relations
are those of the import contract, with every rule it checks:

- **Several authorities at once:** `role` keeps, for example, an `IDENTITY` and a `DESIGN` master of one character
  current together.
- **Shared references:** one entry may name several subjects; it is stored once and shown under each of them.
- **Versions** form a graph, not a list: parallel successors (`PARALLEL_SUCCESSOR_OF`), the same content with several
  provenance references (`SAME_CONTENT_AS`), but never a cycle.
- **Decisions made outside the Studio** are carried only as `decision_ref` with `CURRENT_PER_HUMAN_DECISION` or
  `SUPERSEDED_PER_HUMAN_DECISION`. A historical FINAL superseded by a later HUMAN decision is recorded as superseded;
  no withdrawal record is made up.
- **Open questions stay open:** `UNRESOLVED`, `UNVERIFIED`, `CONFLICTING` and `MISSING` are shown as open questions,
  never as resolved. Two current claims for one subject, kind and role are refused unless all are `CONFLICTING`.

The history store adds four kinds, also accepted by the import contract: `REVIEW_VERSION`, `DRAFT_HISTORY`,
`HUMAN_ORDER` and `PRESERVATION_RECEIPT`.

### Chains: hash-chained event logs

```
{id, subject: {type, id}, events: [evidence ids, oldest first], head?, versions?, history?}
```

Each event is a JSON evidence file bound by `RAW_BYTES` with a `recorded_path`. The import checks:

- **The file name is the hash.** The name in `recorded_path` (without its extension) is the SHA-256 of the event's bytes.
- **Each event follows the one before.** Its `previous` is the hash of the event before it (`null` for the first).
- **No gaps.** `revision` runs 1, 2, 3, ... in order.
- **The head.** A `head` (a JSON evidence file with `hash` and optionally `revision`) names the last event.
- **Versions.** Each of `versions` (`{version, files}`) names a version manifest (a JSON evidence file with `files`:
  name to SHA-256) and the evidence files the package holds for it; each must have the hash its manifest gives. Files
  the manifest names but the package does not hold are an open question.
- `history` may name the history entry the chain supports.

Any other order, a changed event, a broken link, a gap or another head is refused. An evidence file plays one part in
one chain: it is never an event twice, or an event and a head.

### Draft histories

```
{id, subject: {type, id}, history: evidence id, snapshots?: [evidence ids], head?, note?}
```

The draft history is `history.jsonl` in the Studio's draft format: one JSON line per step with `base_hash` and
`new_hash`, each line ended by one LF (no CR, no empty lines). The import replays it:

- **Each line starts where the line before it ended** (`base_hash` equals the previous `new_hash`). Revision numbers
  (`base_revision`, `revision`, the head's `revision`) are kept as given and not used: older editors counted undo and redo
  steps differently. The chain is verified by its hashes.
- **Snapshots** are the states, each the digest of its canonical JSON. A snapshot must be a state the history
  reaches, and a snapshot with a `recorded_path` must be named by that digest.
- **The head**, when given, names the last state.
- States without a snapshot in the package are an open question.

## The record

`HISTORY_RECORD/v1` is deterministic: the same package gives the same record, with no timestamps. It holds:

- `acceptance`: `NOT_ACCEPTED`; `creates_studio_decisions: false`; the label *Historical, not a Studio decision*;
- every evidence file with its path in the store, raw hash, declared hash and the convention it matched; `same_content`;
- the history entries, each with the sentence that it is not a Studio decision;
- the verified chains and draft histories;
- `open_questions`.

## Four layers that are never mixed

1. **Source evidence:** files and hashes as they were found.
2. **Earlier HUMAN decisions documented in the source:** for example approval events. The tool that wrote them may not
   prove who acted.
3. **HUMAN decisions recorded outside the Studio:** carried only as `decision_ref`.
4. **Studio decisions:** made only by the HUMAN in the Studio. The history store never creates one.

## Limits of this version

- **No git.** Commit, blob, branch or stash ids may be given as text in notes or labels; the store does not read a
  repository.
- **No native documents, masters or runs.** Manuscripts, CANON, masters with roles and earlier runs are recorded as
  history and evidence, not as native Studio documents, library entries or runs.
- **Chains in one format.** Event logs must use integer `revision` and `previous` as described; other event formats
  are kept as plain evidence with history entries.
- **One package, one record.** A package cannot add to an earlier record; it adds a new one.
- **A record schema is frozen.** `HISTORY_RECORD/v1` records are verified by building them again with the v1 builder,
  whose output is pinned by a test. A later version that records more makes a new schema and keeps verifying v1 records
  with the v1 builder; a record of a schema this version does not know is reported, not shown. The shared package checks
  of the import contract take part in that rebuild: a later version that makes them stricter must keep accepting the
  packages of existing v1 records, or report them as not verifiable.
- **Verification costs time.** Every read verifies every record in full: a store with long chains or many snapshots makes
  `history show`, `project.status` and `doctor` slower (about 3 seconds for a 1000-event chain).
- **Page-import records** (`IMPORT_RECORD/v1`) are verified by their files and manifest, not built again.
