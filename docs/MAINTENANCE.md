# Maintenance

- **Keep apart:** source (this repository), release packages (built, never committed) and comics (the user's own folders).
- **Versions** live side by side in one home folder; `upgrade select` and `upgrade rollback` switch between them
  (`../studio/UPGRADE.md`). A frozen version is never changed.
- **A new version:** change on a branch, test, set the version, add its reviewed manifest to `provenance/<version>/` (written by the
  build, its text reviewed) and to `FROZEN` in `tools/release_files.py`, build, install that exact ZIP, run the full suite and the upgrade from the previous
  version, have the exact files read independently, then ask for the decision (`../studio/RELEASING.md`).
- **Dependencies:** change a lockfile only on purpose; update `THIRD_PARTY_NOTICES.md`, `LICENSES/` and the inventory with it, and
  get the licence files approved again.
- **History is permanent.** If something that must not be here was committed, stop and tell the owner before pushing anything.
  Deleting a file later does not remove it from the history.
- **Going public** needs its own decision. Before it: read the complete history again, confirm that the language fingerprints in `studio/tests/` hold ordinary words only, check issues and pull requests, the settings,
  a private way to report security problems, and everything the README says.
- **Known findings** are in `../CHANGELOG.md`. Close one only with a test that shows it.
