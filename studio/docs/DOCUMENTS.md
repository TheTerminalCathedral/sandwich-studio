# Documents: versioned scripts, story bible, maps, notes and CANON

A comic is written as well as drawn. Scene scripts, the story bible, the outline, the scene map and the page map, project
documents, notes and CANON documents change many times. **Documents** keeps every version of them in the project, shows
the differences, and lets **only the HUMAN** appoint the version that counts.

## The rules

- **A version is never changed.** Editing makes a new version from a base version. Earlier versions stay, byte for byte.
- **Adding a version is not an appointment.** An agent may import or add versions; the HUMAN appoints one as CURRENT in
  the Studio (decision `DOCUMENT_APPOINT`: *Make current* in the Library, or in the Inbox).
- **An imported label is not a decision.** When existing versions are imported, a CURRENT label from the older tool
  (for example its manifest) is recorded as an *imported label*, with the HUMAN decision it rests on as text when there is
  one, and only on a document that the same import creates. It is never a new Studio decision, it is never put on a
  document that already exists, and it never replaces a version the HUMAN appointed. The HUMAN can **confirm** it: an
  appointment of the same version, which then counts as the HUMAN's.
- **Verified on every read.** A version's id is the digest of all its metadata, and its text is bound by hash; a change to
  either is reported (`DOCUMENT_VERSION_CHANGED`). The **event log decides** what is CURRENT: its last appointment, and a
  HUMAN appointment must have its confirmed decision, or it is reported (`DOCUMENT_CURRENT_UNVERIFIED`). `CURRENT.json`
  is only a copy for readers; a lost or changed copy changes nothing. Nothing
  under `sources/documents` is read or written through a link.
- **A label names one version.** A label already used for another version of the document is refused.
- **Text stays as written.** A document keeps its own language and its bytes (line ends included). The Studio never
  rewrites, completes or generates it. The Studio's own words are English.
- **Every change is an event** in the document's hash-chained event log.

## Types

`SCENE_SCRIPT`, `STORY_BIBLE`, `OUTLINE`, `SCENE_MAP`, `PAGE_MAP`, `PAGE_DIRECTION`, `PROJECT_DOCUMENT`, `NOTE`, `CANON`.

A `PAGE_DIRECTION` document is a page direction pack: its pages are its own page headings, and it directs them only
through a CURRENT version the HUMAN appointed (see PAGE-PREPARATION.md).

### The CANON store

A `CANON` document may have a **category**: `STORY`, `CHARACTERS`, `SYSTEMS` (the rules your world runs on, such as
magic, technology or institutions), `WORLD` or `VISUAL`; a category is optional
(`document.create … category=…`, or `category` in a document package). Each category holds versioned documents with
appointment, exactly as every other document: only the HUMAN appoints a version, and an imported CURRENT label is kept
as an imported label until the HUMAN confirms it. `document.list category=WORLD` (CLI `document list --category WORLD`)
lists one category. A category is given when the document is created and never changes; a package that puts an existing
document in another category is refused.

## In the Studio

**Documents** lists every document with its CURRENT version (or "none appointed", or "imported label"). Open one to:

- read any version, and see what changed from the CURRENT one;
- edit the text and **Save as a new version** (it appoints nothing; it keeps the base version's file type and line ends);
- **Appoint…** a version (or **Confirm…** an imported label): this files a decision request. You answer it under
  **Inbox** (or with *Make current* in the Library), where you see the text or the changes and the pages whose dialogue would no longer match.

## For agents

| Operation | Class | What it does |
|---|---|---|
| `document.list`, `document.show`, `document.read`, `document.diff` | READ | documents, versions, text, line differences |
| `document.page_map` | READ | the pages of a page map |
| `document.consequences` | READ | which linked pages a version would change |
| `document.import_check` | READ | check a document package |
| `document.import` | IMPORT_SOURCE | import existing versions byte for byte |
| `document.create`, `document.add_version` | IMPORT_SOURCE | a new document; a new version from a text file |
| `document.link_page` | EDIT_DRAFT | link a page to the script version its dialogue came from |
| `decision.request kind=DOCUMENT_APPOINT document=… version_id=…` | REQUEST_HUMAN_DECISION | ask the HUMAN to appoint |

The command line has `document import-check`, `document import`, `document list`, `document show`, `document diff` and
`document page-map`.

## Where it is kept

```
sources/documents/<DOC_ID>/DOCUMENT.json                         type, title, language, category (CANON)
sources/documents/<DOC_ID>/versions/<VERSION_ID>/CONTENT<ext>    the text, byte for byte
sources/documents/<DOC_ID>/versions/<VERSION_ID>/VERSION.json    label, author, when, source, base version
sources/documents/<DOC_ID>/CURRENT.json                          the appointed version and by what
sources/documents/<DOC_ID>/events/                               the hash-chained event log
```

A version id is derived from the document, the text's SHA-256, the label and the base version, so the same version is never
made twice. Every read checks the text against its hash; a changed version is reported (`DOCUMENT_VERSION_CHANGED`). Backups
and upgrade snapshots include the documents; the feedback check treats them, and a document package, as comic material.

## Importing existing versions

A document package (`DOCUMENT_PACKAGE.json`, schema `SANDWICH_DOCUMENT_PACKAGE/v1`) follows the package rules of the
import contract (`IMPORT-CONTRACT.md`): files under `files/`, read once, hash-bound, no links, no unknown fields.

```
{schema, source: {label, tool},
 documents: [{id, type, title, language?, category? (CANON),
              versions: [{label, file, sha256, hash_convention?, author?, created_utc?, recorded_path?, derived_from?, historical_label?}],
              current?: {label, label_source, decision_ref?}}]}
```

- `hash_convention` is `RAW_BYTES` (the default), or `CANONICAL_LF_UTF8_V1` / `LEGACY_RAW_CRLF_UTF8_V0` as in the import
  contract. The bytes are kept as they are.
- `derived_from` names an earlier version of the same document: the base of this version. Parallel versions may share a base.
- `recorded_path` is kept as information and follows the import contract's recorded-path rule.
- `current` becomes an imported label only when nothing is appointed yet. Importing a package again adds nothing new.

## Page maps

`document.page_map` reads the first Markdown table whose header names the page and panel columns: `BOOK PAGE` (or
`PAGE`), `PANELS`, and when present `SCENE ID`, `SCENE PAGE`, `ACTIVE SCRIPT VERSION` and `SCRIPT STATUS`. Pages must run
1, 2, 3, ... It returns every page with its panels and the totals.

## Scripts and page dialogue

`document.link_page` records, in `pages/<PAGE>/SCRIPT_LINK.json`, the scene script a page's dialogue came from. Every
dialogue line of the page must be in that version's text: inside one of its lines (a dialogue text of n lines inside at
most n consecutive lines), spaces aside. A page may be linked again. Afterwards, the page's dialogue **as it is now** is compared with the CURRENT script version:

- a page whose lines are all in it is `CURRENT`; one with a line that is not (changed or removed in the script, or edited
  on the page) is `SCRIPT_CHANGED`, with those entries. Changing either side back makes it `CURRENT` again;
- the Pages view, `page.show`, `project.status` and the page list show the state;
- before an appointment, `document.consequences` and the decision itself list exactly the pages that would change.

The page's lettering is never changed by this: it is shown, so the HUMAN can decide.

## Limits of this version

- A script line is matched by its text, not by its position: the same text quoted on another line of the script (for
  example in a note) still counts.
- Page maps are Markdown tables whose rows have as many cells as the header.
- History of documents from older tools (branch-only versions, appointments made elsewhere) is kept in the history store
  (`HISTORY-STORE.md`); Documents holds the versions themselves.
- CANON checks (candidates, superseded versions, the style authority, who is on each page) are in `CANON.md`; the Documents view in the Studio does not group CANON documents by category (Production → Check canon does).
