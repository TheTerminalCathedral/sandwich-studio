# Installing a release

**No release exists yet.** This is the procedure for the first private pre-release and later ones. The product guides
are `../studio/INSTALL-HUMAN.md` and `../studio/UPGRADE.md`; this page adds where the files come from and how to check them.

## What a release holds

| File | Use |
|---|---|
| `sandwich-studio-<version>.zip` | the program, the only thing to install |
| `SHA256SUMS.txt` | the checksum of the ZIP |
| release notes | version, identity, what is new, known limits, what was not tested |

The *Source code* archives that GitHub adds to every release are for reading, not for installing.

## Check, install, verify

1. Download the ZIP and `SHA256SUMS.txt` from the release page.
2. Compare the checksum before you unpack anything:

   ```powershell
   Get-FileHash -Algorithm SHA256 .\sandwich-studio-<version>.zip
   ```

   It must equal the line in `SHA256SUMS.txt` and the number in the release notes.
3. Unpack it into a **new** folder inside your Sandwich Studio home folder, beside your comics, never into an existing program
   folder or a comic.
4. In that folder, before installing:

   ```powershell
   py -3.12 -B -m sandwich_studio upgrade verify-package --package . --expect-identity <identity from the release notes>
   ```

5. Install, then verify the installed copy:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
   .venv\Scripts\python -m sandwich_studio version --install .
   ```

   It must say `"verified": true` and the identity from the release notes.
6. A new installation: create a comic as in `INSTALL-HUMAN.md`. An upgrade: follow `UPGRADE.md` (preflight, snapshot,
   `upgrade select`, verify). Going back: `upgrade rollback`, also in `UPGRADE.md`.

## For the maintainer: making the pre-release

Only after the owner's decision, and only from an approved commit on `main`:

1. Build in a fresh clone of that commit: `py -3.12 -B tools/build_release.py ..\release-<version>`. The identity and the
   ZIP checksum must equal those that were tested and reviewed; otherwise stop.
2. Create the tag `v<version>` on that commit and a release marked **pre-release**, with the ZIP, `SHA256SUMS.txt` and the
   release notes.
3. Download the ZIP again from the release and compare its checksum. Install it in a new test home and run steps 4 and 5,
   then an upgrade and a rollback on a synthetic comic.
4. A published ZIP is never replaced. A correction is a new version.
