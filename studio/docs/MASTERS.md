# Masters with roles

A character can have more than one reference that counts at the same time: an identity master that pictures must match,
and a design master that sets the look, or a shared design for two characters. **Masters** keeps every file of a
character with its **role**, its **status**, and where that status came from, so that none of them is chosen silently.

## What a file entry says

The project's masters catalog (`sources/masters/MASTERS.json`, `SANDWICH_MASTERS/v0.1`) is extended, not replaced. A
character's file may carry:

| Field | Meaning |
|---|---|
| `role` | what the file is for, in capitals: for example `IDENTITY`, `DESIGN`, `GENERATION`, `LOOK`, `CANDIDATE` |
| `label` | a name for it |
| `status` | `CANDIDATE`, `SELECTED` or `APPROVED` |
| `authority` | for `SELECTED` and `APPROVED`: `{by: IMPORTED_LABEL, label_source, decision_ref?, import_id, package_source}`: what the import said, and which import said it |

A file without a role is a plain reference, as before.

## The rules

- **Only added, never changed.** Entries are added and never changed or removed (an upgrade checks this). A file that has
  a second role gets a second entry.
- **Several at once.** One character may have several files that count together, one per role. Every view, the agent's
  `masters.list` and the Studio's **Masters** show all of them with their roles; nothing picks one.
- **Shared files.** A file named by two characters (a shared design) is stored once; each character's entry says who else
  uses it.
- **No approval by the Studio.** The Studio never approves a master, and an agent adds a file only as a `CANDIDATE`
  (`reference.add role=…`). `SELECTED` and `APPROVED` come only from an import, as imported labels with the decision they
  rest on as text. They are not Studio decisions.

## From a creative image to the library

`reference.add character=<id> file=<image name> role=… work_order=<WO>` takes one image of a `CREATIVE_IMAGE` work order
the HUMAN accepted (`CREATIVE-DEVELOPMENT.md`) into the library.
- It is a `CANDIDATE` like every added file, and its entry records its `origin`: the work order, the HUMAN's acceptance
  and the creative image.
- A rejected result cannot be taken in this way, and an image of `assets/creative/` is refused without its work order.
  Nothing else of the exploration is in the library.

## Importing an existing registry

`master import-check` / `master import` (agent operations `master.import_check`, `master.import`) read a master package
(`MASTER_PACKAGE.json`, schema `SANDWICH_MASTER_PACKAGE/v1`), with the package rules of the import contract
(`IMPORT-CONTRACT.md`): files under `files/`, read once, hash-bound, no links, no unknown fields.

```
{schema, source: {label, tool},
 characters: [{id, name, role?, description?,
               files: [{file, sha256, role, label?, status?, authority?: {label_source, decision_ref?}, recorded_path?}]}]}
```

- Images are checked like every other image (format, size, upright) and stored byte for byte in `assets/masters/`.
- A character that exists keeps its name and description; only new file entries are added, and a package that gives the
  same id another name is refused before anything is stored. Importing again adds nothing, also when the manifest of
  the same registry was written again (another `import_id`).
- Visuals (earlier: Masters) warns about a `SELECTED` or `APPROVED` entry without an imported label (one written by hand), and
  about a status it does not know.
- `import_id` and `package_source` say which import brought a label in; they do not say who made the package. A label
  from a package an agent made looks the same in the catalog as one from an older tool's registry.
- `status` is `CANDIDATE` by default; `SELECTED` or `APPROVED` needs `authority`.

## The library: groups, locations and props

The catalog keeps more than characters. `master.add id=… kind=GROUP|LOCATION|PROP name=…` (and `members=A,B` for a
group) adds an entry, never overwritten; its files are added with `reference.add` like a character's. The Studio's
**Masters** shows each entry with its kind.

- **In image work orders:** a cast may name groups, locations and props (`cast=CREW,HARBOUR`). A group stands for its
  members. A location or prop gives its approved or selected files (else its candidates, with a warning), after the
  identities and LOOKs, each with its legend: "what this place looks like; not a character".

## Rulings: approve, select, reject, style

Only the HUMAN rules on a reference, in the Studio (**Masters**: *Approve*, *Select*, *Reject*, *Fits the style*,
*Does not fit*), confirmed in one window where you look at it in **Visuals**, or later in the **Inbox** (decision `REFERENCE_RULING`; an agent can only ask, with
`decision.request kind=REFERENCE_RULING entity=… sha256=… role=… ruling=… reason=…`).

- **Kept.** Each ruling is written once (`sources/masters/rulings/<NNNN>.json`), names the one before by hash, and is
  never changed. A damaged chain refuses: no status is guessed.
- **What counts.** A file's status for its role is the HUMAN's latest status ruling, else the imported label, else
  `CANDIDATE`. A style ruling is recorded beside it.
- **Rejected is never used.** A `REJECTED` file is never given to a work order.
- **The latest choice.** Visuals marks, per role, the file the HUMAN selected or approved last, else the one
  an import labelled. A work order is given every SELECTED or APPROVED identity file of a character, not only the
  latest.
- **Each ruling rests on its decision.** A ruling file that names no confirmed HUMAN decision of its kind with the same
  facts is refused as damaged, as is a numbering epoch.

## Continuity crops

`reference.from_page entity=… page=… panel=P2` cuts a panel of an earlier page into the library as a `CANDIDATE`
(role `CONTINUITY` unless given). It is cut from the page's SELECTED version when the page has one, else from its
current artwork. Its provenance names the page, the panel, the box, the artwork and the approved version.

## Limits of this version

- Runs and attempts per character (the history of generation) are not part of this version.
- Rulings are per file and role; there is no ruling on a whole entity.
- A continuity crop is a rectangle around the panel's box.
