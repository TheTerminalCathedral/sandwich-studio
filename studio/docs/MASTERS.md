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
- The Masters view warns about a `SELECTED` or `APPROVED` entry without an imported label (one written by hand), and
  about a status it does not know.
- `import_id` and `package_source` say which import brought a label in; they do not say who made the package. A label
  from a package an agent made looks the same in the catalog as one from an older tool's registry.
- `status` is `CANDIDATE` by default; `SELECTED` or `APPROVED` needs `authority`.

## Limits of this version

- Runs and attempts per character (the history of generation) are not part of this version.
- Reference approval, rejection and style rulings in the Studio, location and prop references and a master library with
  categories come with the rest of the masters work.
