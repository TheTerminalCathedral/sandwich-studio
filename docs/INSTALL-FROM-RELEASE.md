# Installing a release

Sandwich Studio **`v0.5.0-beta.1`** is published as a **public GitHub pre-release** at
<https://github.com/TheTerminalCathedral/sandwich-studio/releases/tag/v0.5.0-beta.1>.
No GitHub account or login is required to download the release assets.

The product guides inside the package are `../studio/INSTALL-HUMAN.md`, `../studio/INSTALL-CODEX.md`, and
`../studio/UPGRADE.md`. This page explains where the public release files come from, how to verify them, and how to install
or troubleshoot on Windows.

**Already installed?** Use **Upgrade with Codex** in [`../README.md`](../README.md#upgrade-with-codex) instead.

**With OpenAI Codex:** create an empty home folder (for example `Documents\Sandwich Studio`), start Codex in that folder
with its normal approval permissions, and paste the **Install with Codex** prompt from [`../README.md`](../README.md).
Codex downloads the public release assets (or gives you the two URLs if its sandbox blocks network access), checks the
SHA-256 checksum and product identity, installs into a separate application directory, starts Sandwich Studio once, and
waits in the same conversation for your *Connect Codex* message.

The steps below perform the exact same process manually.

## What a release holds

| File | Use |
|---|---|
| `sandwich-studio-<version>.zip` | the program, the only archive to install |
| `SHA256SUMS.txt` | the published SHA-256 checksum of the ZIP |
| release notes | version, expected product identity, what is new, known beta limitations, and what was not tested |

The *Source code* archives that GitHub adds automatically to every release are for reading, not for installing.

### Current public pre-release (`v0.5.0-beta.1`)

- Release page: <https://github.com/TheTerminalCathedral/sandwich-studio/releases/tag/v0.5.0-beta.1>
- Approved ZIP: <https://github.com/TheTerminalCathedral/sandwich-studio/releases/download/v0.5.0-beta.1/sandwich-studio-0.5.0-beta.1.zip>
- Checksums: <https://github.com/TheTerminalCathedral/sandwich-studio/releases/download/v0.5.0-beta.1/SHA256SUMS.txt>
- ZIP SHA-256: `66059eaf3339669feac23102ab5d546936a223a31af54400efcf1e8aa12b8638`
- Product identity (305 files): `64e8405f62b5a07a2b03c18d9831ceb3df080ad9f88d513839e5a8b062840f4b`

## Check, install, verify (Windows 11 x64)

Prerequisites: Windows 11 (64-bit), Python 3.12, Node.js 20.9 or newer, and about 2 GB of disk space. Administrator rights
are not required. Always use `-LiteralPath` in PowerShell so paths containing spaces, apostrophes, `$`, or Unicode
characters work safely.

1. Create an empty home folder for Sandwich Studio (for example `Documents\Sandwich Studio`) and download
   `sandwich-studio-0.5.0-beta.1.zip` and `SHA256SUMS.txt` into it from the release page.
2. Compare the checksum before unpacking anything:

   ```powershell
   Get-FileHash -Algorithm SHA256 -LiteralPath ".\sandwich-studio-0.5.0-beta.1.zip"
   ```

   The hash must equal the line in `SHA256SUMS.txt` and the value in the release notes.

   **What this proves:** that the ZIP you downloaded matches the checksum published on that release page, complete and
   undamaged. It is **not** independent proof of publisher identity: the ZIP, `SHA256SUMS.txt`, and the release notes live
   on the same release page, so anyone who could alter one could alter all three. Releases are not cryptographically signed.
   If the maintainer gave you the identity or checksum through an independent channel, compare with that as well.
3. Check that your home folder does not already contain a `sandwich-studio-0.5.0-beta.1\` folder, then extract the ZIP in
   your home folder:

   ```powershell
   Expand-Archive -LiteralPath ".\sandwich-studio-0.5.0-beta.1.zip" -DestinationPath "."
   ```

   The ZIP contains one top-level folder, so this creates `sandwich-studio-0.5.0-beta.1\` directly in your home folder,
   separate from your comic folders.
   - Never extract over an existing program folder or into a comic folder.
   - *Extract All* in File Explorer proposes a subfolder named after the ZIP, which would put the program one level too deep;
     if you use it, choose the home folder itself as the destination.
4. Change into the new application directory and verify its manifest and product identity before installing:

   ```powershell
   Set-Location -LiteralPath ".\sandwich-studio-0.5.0-beta.1"
   py -3.12 -B -m sandwich_studio upgrade verify-package --package . --expect-identity 64e8405f62b5a07a2b03c18d9831ceb3df080ad9f88d513839e5a8b062840f4b
   ```

   It must report `"verified": true`.
   If it reports `MANIFEST_MISSING` or `No module named sandwich_studio`, you are one folder level too high or too deep.
5. Install the hash-locked dependencies and verify the installed copy:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
   .venv\Scripts\python -m sandwich_studio version --install .
   ```

   It must report `"verified": true` and the approved product identity from the release notes.
6. Launch Sandwich Studio:
   - **New installation:** double-click `Start-Sandwich-Studio.cmd` inside `sandwich-studio-0.5.0-beta.1\`, or from the home
     folder run:

     ```powershell
     Start-Process -FilePath ".\sandwich-studio-0.5.0-beta.1\Start-Sandwich-Studio.cmd"
     ```

     Your browser opens with **Create a new comic** and **Continue an existing comic** (`../studio/INSTALL-HUMAN.md`).
     Each comic lives in its own folder beside `sandwich-studio-0.5.0-beta.1\`, never inside the application directory.
   - **Upgrading from an earlier version:** use the **Upgrade with Codex** prompt in [`../README.md`](../README.md#upgrade-with-codex),
     or follow `../studio/UPGRADE.md` in order yourself: preflight, backup, **snapshot before `upgrade select`**, then
     verify. Going back uses `upgrade rollback`, also in `../studio/UPGRADE.md`.

## Troubleshooting

- **Codex sandbox blocks network access:** Codex cannot always download from GitHub or run `scripts\install-windows.ps1`
  inside a network-restricted sandbox. Do not grant Full access; instead, download the two release files yourself in your
  browser or run `powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1` once in your own PowerShell window,
  then continue in the same Codex conversation.
- **Paths with spaces, `'`, `$`, or Unicode:** use PowerShell `-LiteralPath` (as shown above) so PowerShell does not
  interpret `$` or wildcards.
- **`MANIFEST_MISSING` or `No module named sandwich_studio`:** check that your current directory is
  `sandwich-studio-0.5.0-beta.1\` directly containing `DISTRIBUTION_MANIFEST.json` and `sandwich_studio\`.

## For the maintainer: making a pre-release

Only after the owner's decision, and only from an approved commit on `main`:

1. Build in a fresh clone of that commit: `py -3.12 -B tools/build_release.py ..\release-<version>`. The identity and the
   ZIP checksum must equal those that were tested and reviewed; otherwise stop.
2. Create the tag `v<version>` on a verified commit containing the approved product source, and publish a release marked
   **pre-release**, with the ZIP, `SHA256SUMS.txt`, and English release notes.
3. Download the ZIP anonymously from the published release and verify its SHA-256 checksum matches.
4. A published ZIP is never replaced. A correction is a new version.
