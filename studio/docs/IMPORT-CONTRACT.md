# Import contract for an existing lettering page

Sandwich Studio can take in a page that was lettered somewhere else, for example in an older research editor, as long as another tool has first put the page into an **import package**.

The import never changes the package, nor the comic the package came from. It never decides anything on the HUMAN's behalf. The page arrives as a `TEST_ONLY` draft in `WORKING` state, and its history is kept as evidence.

```
python -m sandwich_studio page import-check    --package <folder> [--project <comic>]   # reads only
python -m sandwich_studio page import-existing --project <comic> --package <folder>     # one new page
```

Agents use the same two steps as operations:

| Operation | Class | What it does |
|---|---|---|
| `page.import_check` | `READ` | Checks a package. Writes nothing. |
| `page.import_existing` | `IMPORT_SOURCE` | Imports the page. Needs the HUMAN's instruction, as every import does. |

Both take `package=<folder>` (see `AGENT-ACTIONS.md`).

## What an import is not

**It is not an approval.** An imported page is never SELECTED or FINAL, even when the package says it was approved, selected or finalized before. No Studio approval, selection, FINAL record, master appointment, story appointment or decision is created.

**Historical records stay evidence.** Approvals, selections, FINAL records, appointments and document versions from the package are recorded with the label and status the package gives them. Each history entry in the record carries the note that it is not a Studio decision.

**It is not acceptance of a migration.** Whether an imported project or page becomes authoritative is the HUMAN's decision. The import record says `NOT_ACCEPTED`.

**It does not change bytes.** Every file is copied exactly as it is and bound by its SHA-256.

## The package

```
<package>/IMPORT_PACKAGE.json
<package>/files/...
```

- **Paths.** Every path in the manifest is relative to the package folder and lies under `files/`.
- **Refused paths.** A path with `..`, a drive, a backslash or an absolute form is refused. So is a link (symbolic link, junction or hard link).
- **Limits.** Each file is read once, with a size limit.
- **No extra fields.** Unknown fields are refused, so that nothing is ignored silently.
- **No repeated keys.** A JSON file that gives one key twice is refused, because two readers could take two different values.
- **Hashes.** Every SHA-256 is written in upper case.

### `IMPORT_PACKAGE.json` (schema `SANDWICH_IMPORT_PACKAGE/v1`)

| Field | Required | Meaning |
|---|---|---|
| `schema` | yes | `SANDWICH_IMPORT_PACKAGE/v1` |
| `page` | yes | `{id, title, lettering_options?}`. The page id must be new in the project. `lettering_options` are the documented per-page engine options; they are recorded in the import record. |
| `source` | yes | `{label, tool}`: a name for the source and for the tool that made the package. These must be names, not folder paths. |
| `artwork` | yes | `{file, sha256}`: the page artwork (PNG or JPEG, upright). |
| `state` | yes | `{file, sha256}`: the lettering state (`HUMAN_EXPRESSIVE_LETTERING_PLAN/v0.1-RESEARCH`, `status: TEST_ONLY`, `page` equal to `page.id`). |
| `dialogue_binding` | yes | `{file, sha256}`: the page's `DIALOGUE_BINDING.json`, kept byte for byte. A binding written by an older editor may leave out `page`; when it gives one, it must be `page.id`. |
| `page_files` | no | `[{file, sha256}]`: every other file the state refers to (border layer, extension record, authorization text, and so on). |
| `conversions` | no | `[{converter, original, converted}]`: documented record conversions (see below). |
| `reference` | no | `{svg_sha256, scene_sha256?}`: how the page drew in its source, for the comparison. |
| `evidence` | no | `[{id, file, sha256, hash_convention, historical?, recorded_path?}]`: evidence files. |
| `history` | no | `[...]`: history entries (see below). |
| `provenance_references` | no | `[{where, path, sha256, evidence?, note?}]`: historical references kept inside the dialogue binding (see below). |

### Bindings inside the state

The state may refer to files in only two ways:

- to the artwork, as `assets/art/<SHA256>.<ext>`. In a page file or the dialogue binding, a binding to the artwork is its `path` and `sha256`; a record may add information such as the dimensions. The state's own `registration.source` must still be exactly the package artwork;
- to package files, under the path they will have in the project: `pages/<PAGE>/imported/<SHA256><ext>`.

The same rule applies to every `path`/`sha256` binding inside the page files that are JSON, whatever their file name, and inside the dialogue binding. A record is read by its binding, not by its extension.

A binding to any other place is refused: an absolute path, a path into another folder or worktree, or a file the package does not hold. No binding to a live path survives an import. A historical reference kept inside the dialogue binding is provenance and is never followed (see Provenance references).

The state's style and font must be the project's own lettering bindings.

### Hash conventions for evidence

| `hash_convention` | How the file is verified |
|---|---|
| `RAW_BYTES` | SHA-256 of the exact bytes. |
| `CANONICAL_LF_UTF8_V1` | Strict UTF-8 text, with CRLF read as LF. A lone CR, or CRLF mixed with bare LF, is refused. The LF and CRLF forms of the same text have one identity. |
| `LEGACY_RAW_CRLF_UTF8_V0` | The canonical-LF identity, or, only for an entry marked `historical: true`, the CRLF form of that text. |

A current record never gets the historical CRLF exception.

Whatever the convention, the file is stored byte for byte, and the record names the convention that matched. Evidence with the same bytes under several ids is stored once, and its ids are listed under `same_content`.

### History entries

```
{id, kind, subjects: [{type, id}], role?, historical_label, authority_status, decision_ref?, evidence_status, evidence?: [ids], relations?: [{type, target}], note?}
```

| Field | Values |
|---|---|
| `kind` | `APPROVAL_EVENT`, `SELECTION_RECORD`, `FINAL_RECORD`, `WITHDRAWAL_RECORD`, `MASTER_APPROVAL`, `MASTER_APPOINTMENT`, `DOCUMENT_VERSION`, `MAPPING_VERSION`, `STYLE_VERSION`, `AUTHORIZATION`, `OTHER`, and from the history store (`HISTORY-STORE.md`) `REVIEW_VERSION`, `DRAFT_HISTORY`, `HUMAN_ORDER`, `PRESERVATION_RECEIPT` |
| `authority_status` | `HISTORICAL`, `CURRENT_PER_HUMAN_DECISION`, `SUPERSEDED_PER_HUMAN_DECISION`, `UNRESOLVED` |
| `evidence_status` | `VERIFIED` (at least one evidence file), `UNVERIFIED`, `CONFLICTING`, `MISSING` (no evidence file) |
| `relations` | `PREDECESSOR_OF`, `SUCCESSOR_OF`, `PARALLEL_SUCCESSOR_OF`, `SAME_CONTENT_AS`, `SUPERSEDES`, `SUPERSEDED_BY` |

- **Decision reference.** A `CURRENT_PER_HUMAN_DECISION` or `SUPERSEDED_PER_HUMAN_DECISION` entry must name, in `decision_ref`, the HUMAN decision it rests on. The import records that reference; it does not create the decision.
- **Roles.** `role` keeps several concurrent authorities apart, for example an `IDENTITY` master and a `DESIGN` master of one character.
- **Shared subjects.** One entry may name several subjects, for example a design authority shared by two characters.
- **Conflicting claims.** Two entries that both claim to be current for the same subject, kind and role are refused. The exception is when every one of them is marked `CONFLICTING`; they then stay open questions.
- **Versions.** Each ordering relation is read as one step from the older entry to the newer one:
  - `PREDECESSOR_OF` and `SUPERSEDED_BY` point from the older entry;
  - `SUCCESSOR_OF` and `SUPERSEDES` point from the newer entry.

  A version history may branch and run in parallel, but a cycle is refused.
- **A superseded entry is not current.** An entry that claims to be current while another entry supersedes it is refused, unless it is marked `CONFLICTING`.
- **The CRLF exception is never enough for a current entry.** A current entry may not rest only on evidence bound by the historical CRLF convention.
- **Recorded paths stay relative.** A `recorded_path` is kept as information. It follows the same rule as a provenance path (see Provenance references): relative, no drive, device, shell or environment form, and no user or home folder.

### Provenance references

A dialogue binding written by an older editor may name the files it came from: its source script, a closure record, a predecessor binding. The binding is kept byte for byte (an extension binds it by hash), so these references cannot be re-addressed, and the files they name are usually not part of the page. Such a reference is **provenance**, not a binding: it says where the dialogue came from, and nothing in the Studio ever opens it.

- **Declared one by one.** Each one is declared under `provenance_references` with `where`, the `path` and the `sha256` it holds. `where` is its place in the binding: `dialogue_binding` followed by keys and list indexes, for example `dialogue_binding.source` or `dialogue_binding.history[2].closure` (keys of letters, digits, `_` and `-`). The import refuses a declaration that does not match the binding exactly, one that is declared twice, one whose place holds no such reference, one that names a file of the package (that is a binding), and a binding in which two references have the same place.
- **Only where the Studio does not read.** A provenance reference may only be in the dialogue binding, and never inside `entries` or `story_source`, the parts the Studio reads. A reference in the state or in a page file is a binding and must be a file of the package. An undeclared reference is still refused.
- **Never a live path.** The path must be relative, like a `recorded_path`: no drive, no absolute or network path, no backslash, no empty, `.` or `..` part, no device name (`con`, `nul`, ...), no `~` at the start and no `$NAME`, `${NAME}` or `%NAME%` (shell and environment forms; a name may still hold `~`, `$` or `%`), and no user or home folder as its first part. A folder may end in one `/`. Nothing is made at that path in the project.
- **Text stays text.** Fields of the binding that are not `{path, sha256}` references are kept as they are, byte for byte, and never read as paths.
- **Its file, when the package holds it.** `evidence` may name an evidence entry with the same hash; the record then points to that stored copy. Without it, the record says `NOT_IN_PROJECT` and the reference is an open question.
- **In the record.** Each reference is listed under `provenance_references` with `active: false`, its target and the sentence that it is never followed.

### Record conversions

| Converter | Original | Converted |
|---|---|---|
| `PAGE_LOCAL_DIALOGUE_EXTENSION/v1.0->DIALOGUE_EXTENSION/v1` | a research page-local extension with one entry | the Studio's `DIALOGUE_EXTENSION/v1` |

- **Both records are kept.** The package holds the original and the converted record as page files, and the state refers to the converted one.
- **The conversion is recomputed.** The import runs the conversion again from the original and refuses any difference.
- **Other schemas are not converted.** Any other record schema must already be a Studio schema.

## What the import does

1. **It checks everything, and writes nothing yet.** This covers the manifest, every hash, paths and links, the state's shape and features, every binding, the conversions, the evidence conventions, the history, and the project's page id and typography.
2. **It copies the files.** The artwork is copied into `assets/art/` (content-addressed). The page files go into `pages/<PAGE>/imported/`, and the binding and state into `pages/<PAGE>/`.
3. **It qualifies the fonts and runs the editor's validation.** It runs the same face qualification as a new page. Then, in a separate copy of the page, it runs the editor's own validation and scene (`sandwich_lettering.import_check`), bound as the editor binds itself: like the editor, it needs the Studio's Node.js, which draws connected balloons. A validation error refuses the import.
4. **It compares the drawing.**
   - With a `reference`, the lettering SVG must be byte-identical; otherwise the import is refused.
   - A different `scene_sha256` (the canonical scene without its timings) does not refuse the import. It is recorded as an open question, because the drawing can match while the diagnostics differ.
5. **It writes the record and adds the page.** The record goes to `sources/imports/<IMPORT_ID>/IMPORT_RECORD.json`, with the package manifest and the evidence files beside it. Only then is the page added to the project.
6. **A failure leaves the project as it was.** If any step fails, the page folder, the record folder and the page's font check are removed. The content-addressed artwork copy and its line in `assets/IMPORTS.jsonl` may remain, as with `art import`.

The import record (`IMPORT_RECORD/v1`) is deterministic: the same package gives the same record, with no timestamps. It contains:

- the files and their hashes;
- the conversions;
- the validation result;
- the evidence and the convention each file matched;
- `same_content`;
- the history entries;
- the provenance references, each marked inactive;
- `open_questions`: unresolved authority, unverified, conflicting or missing evidence, the historical CRLF convention, a provenance reference whose file the package does not hold, a different scene, and the absence of a reference.

The page state and the project file get no new fields.

## Limits of this version

- **`page import-check` does not run the editor's validation.** It checks everything else. Its answer says `editor_validation: NOT_RUN_BY_THIS_CHECK`; `page import-existing` runs the validation and refuses a page that fails it.
- **Long imports while a Studio is open.** With a Studio open on the project, the import runs inside that Studio. The agent command waits up to 300 seconds, while face qualification and validation together may take longer on a slow computer. If the answer is `OUTCOME_UNKNOWN`, look at `project.status` before trying again.
- **One research record schema is converted.** Any other research schema must already be in a Studio schema in the package.
- **Provenance only in the dialogue binding.** A page file that names a file outside the package (other than in the dialogue binding, see Provenance references) is still refused. A binding whose historical reference is an absolute path cannot be imported.
- **One page at a time.** The import does not bring in history as native Studio history, manuscripts, CANON or masters; it records them as evidence for later packages.

## Privacy

An import package holds a comic's names. The feedback check (`feedback check --source`) treats an import package, and a comic's `sources/imports`, as Sandwich Studio material and never reads them as "not Studio material".

Packages and imported projects stay on the creator's computer.
