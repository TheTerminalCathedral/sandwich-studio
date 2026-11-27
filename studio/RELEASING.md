# Making a release (for the maintainer)

Status: a procedure for a future event. No public repository exists, nothing has been uploaded, and each publishing
step needs its own explicit decision by the creator.

## Recommended first method

Attach an **explicitly built ZIP** to a GitHub release, marked as a pre-release, together with `SHA256SUMS.txt` and
the release notes. Do not rely on the source archives GitHub generates from a tag as the thing users install:

| | Built ZIP attached to the release | Generated source archive |
|---|---|---|
| Content | exactly the listed files, with `DISTRIBUTION_MANIFEST.json` | whatever the tag contains; the manifest must be committed too |
| Checksum | fixed file, can be listed in `SHA256SUMS.txt` | the archive bytes are generated; do not publish a checksum that depends on them staying equal |
| Line endings | fixed when the ZIP is built | depend on repository attributes; a change breaks every file hash |
| Use | install and upgrade | reading the source |

What counts is the identity and the ZIP checksum in the release notes: `upgrade verify-package` refuses anything that
does not match the identity the user was given. `.gitattributes` (`* -text`) keeps file bytes unchanged in the repository.

## Versions and tags

Semantic versions: `MAJOR.MINOR.PATCH`, with `-beta.N` while experimental. Patch: fixes only. Minor: new features, the
same project format. Major: a project format or workflow that older versions cannot read; needs a tested, explicit and
non-destructive migration. `sandwich_studio/version.py`, `package.json` and `package-lock.json` carry the same number (`sandwich_lettering`
keeps the Python spelling of it),
and the tag is `v` plus that number. A published tag or ZIP is never replaced: fix it with a new version.

## Steps

1. Start from a **standalone clean repository** created for this product, with a new history. Never push a private
   repository, its history, branches, tags, worktrees or metadata.
2. Copy files by a **positive list** (only named files and folders). Never copy a whole folder and then remove things.
3. Check that the five licence files are the approved ones, and that the lockfiles are the tested ones.
4. Build the manifest and the candidate identity, then the ZIP with one top folder named
   `sandwich-studio-<version>`.
5. Install that exact ZIP in a fresh folder, run `doctor` and the full test suite.
6. Run the upgrade from the previous release on a synthetic project, including a refused and an interrupted upgrade,
   and going back (`UPGRADE.md`).
7. Have someone independent read the ZIP for private data. A word search is not enough.
8. Write the release notes: version, identity, what is new, upgrade notes, what an older version can read, known
   limits, what was **not** tested.
9. Ask the creator for the publishing decision. Only then create the tag and the release.

## Never in a release

Private or customer projects and their artwork, dialogue or decisions; their backups and handoff packages; private adapters; test evidence and lab
folders; credentials, tokens or local settings; local paths; another repository's history; `.venv`, `node_modules`,
caches; anything not on the positive list.

## Trust

A checksum next to a download proves that the file is complete. It does not prove who made it. The first releases are
not signed; say so in the release notes.
