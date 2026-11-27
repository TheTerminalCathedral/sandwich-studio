# Installing a release

**There is no public release.** 0.5.0-beta.1 is in development and has not been released. This is the procedure for a
private pre-release and later ones. The product guides are `../studio/INSTALL-HUMAN.md`, `../studio/INSTALL-CODEX.md` and
`../studio/UPGRADE.md`; this page adds where the files come from and how to check them.

**With Codex:** put the ZIP and `SHA256SUMS.txt` in your home folder yourself (private beta: with your own GitHub access;
never give Codex your login), start Codex in that folder with its normal permissions, and paste the prompt from *Install
with Codex* in `../README.md`. It runs the steps below, starts the Studio once, and waits for the message of *Connect
Codex* in the same conversation. The steps below are the same by hand.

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
   Get-FileHash -Algorithm SHA256 -LiteralPath .\sandwich-studio-<version>.zip
   ```

   It must equal the line in `SHA256SUMS.txt` and the number in the release notes.

   **What this proves:** that the file you have is the file on the release page, complete and undamaged. It does **not**
   prove who made it: the ZIP, `SHA256SUMS.txt` and the notes come from the same page, so whoever could change one could
   change all three. Releases are not signed. If the owner gave you the identity or the checksum in another way, compare
   with that too.
3. Copy the ZIP into your Sandwich Studio home folder, the folder that holds your comics, and extract it there. In PowerShell,
   in that folder:

   ```powershell
   Expand-Archive -LiteralPath .\sandwich-studio-<version>.zip -DestinationPath .
   ```

   The ZIP holds one folder, so this creates `sandwich-studio-<version>\` directly in the home folder, beside your comics.
   Check first that the home folder has no `sandwich-studio-<version>\` yet. In an existing folder, Expand-Archive does not
   overwrite files, but it does not stop either: it reports an error for each file and fills in the missing ones. Never
   extract over an existing program folder or into a comic.
   *Extract All* in Explorer proposes a folder named after the ZIP, which would put the program one level too deep: if you
   use it, choose the home folder itself as the destination.
4. Go into the new folder and check it before installing:

   ```powershell
   cd .\sandwich-studio-<version>
   py -3.12 -B -m sandwich_studio upgrade verify-package --package . --expect-identity <identity from the release notes>
   ```

   If it says `MANIFEST_MISSING` or `No module named sandwich_studio`, you are one level too high or too deep.

5. Install, then verify the installed copy:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
   .venv\Scripts\python -m sandwich_studio version --install .
   ```

   It must say `"verified": true` and the identity from the release notes.
6. A new installation: double-click `Start-Sandwich-Studio.cmd` in the program folder (or, from the home folder,
   `Start-Process -FilePath ".\sandwich-studio-<version>\Start-Sandwich-Studio.cmd"`). The browser shows *Create a new
   comic* and *Continue an existing comic* (`INSTALL-HUMAN.md`). An upgrade: follow `UPGRADE.md` in this order: preflight,
   **snapshot before `upgrade select`**, then verify. Going back: `upgrade rollback`, also in `UPGRADE.md`.

## For the maintainer: making the pre-release

Only after the owner's decision, and only from an approved commit on `main`:

1. Build in a fresh clone of that commit: `py -3.12 -B tools/build_release.py ..\release-<version>`. The identity and the
   ZIP checksum must equal those that were tested and reviewed; otherwise stop.
2. Create the tag `v<version>` on that commit and a release marked **pre-release**, with the ZIP, `SHA256SUMS.txt` and the
   release notes.
3. Download the ZIP again from the release and compare its checksum. Install it in a new test home and run steps 4 and 5,
   then an upgrade and a rollback on a synthetic comic.
4. A published ZIP is never replaced. A correction is a new version.
