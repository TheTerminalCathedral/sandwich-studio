# Maintenance

- **Keep apart:** source (this repository), release packages (built, never committed) and comics (the user's own folders).
- **Versions** live side by side in one home folder; `upgrade select` and `upgrade rollback` switch between them
  (`../studio/UPGRADE.md`). A frozen version is never changed.
- **A new version**, in this order. Nothing is frozen before it was tested, read and decided:
  1. Change on a branch, test, set the version and commit. Do not touch `provenance/` or `FROZEN`. Write the fixed text of
     the new manifest (`status`, `known_limitations` and the other allowed keys, with `version`) in
     `tools/manifest_text.json`; the build takes it from there, and the rest from the manifest of the last frozen version.
  2. Build that commit. The result is marked as a candidate.
  3. Install that exact ZIP; run the full suite and the upgrade from the previous version.
  4. Have the exact files read independently, including the text of the manifest that the build wrote.
  5. Ask the owner for the decision to freeze.
  6. Freeze: in one commit that changes nothing else, put that manifest, unchanged, in `provenance/<version>/` and its identity
     and SHA-256 in `FROZEN` in `tools/release_files.py`, as the **last** entry (the build of a next version starts from the
     last one). Remove `tools/manifest_text.json` in the same commit: the check refuses it once it names a frozen version.
  7. Build the freezing commit. The ZIP must be byte for byte the one that was tested and read; otherwise start again.
  8. Publishing is another decision (`../studio/RELEASING.md`).

  If anything in `studio/` changes after step 2, the steps from 2 on start again.
- **File names:** the check refuses a path that Windows cannot use (a reserved name such as `CON` or `NUL`, a character
  such as `<>:"|?*` or `\`, a control character, a name ending in a dot or space, an empty part, or a path over 240
  characters) and two paths that differ only in upper and lower case.
- **Dependencies:** change a lockfile only on purpose; update `THIRD_PARTY_NOTICES.md`, `LICENSES/` and the inventory with it, and
  get the licence files approved again.
- **History is permanent.** If something that must not be here was committed, stop and tell the owner before pushing anything.
  Deleting a file later does not remove it from the history.
- **Going public** needs its own decision. Before it: read the complete history again, confirm that the language fingerprints in `studio/tests/` hold ordinary words only, check issues and pull requests, the settings,
  a private way to report security problems, and everything the README says.
- **Not set up yet: a private way to report security problems.** Private vulnerability reporting is not available for this
  repository, and no contact address is published. It is required before any public release; until then, people who have
  access contact the owner directly.
- **Known findings** are in `../CHANGELOG.md`. Close one only with a test that shows it.
