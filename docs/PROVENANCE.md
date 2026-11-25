# Where this source comes from

`studio/` was imported from the frozen candidate 0.4.0-beta.1, file by file, from the 295 entries of its
`DISTRIBUTION_MANIFEST.json`. No other file was imported, and no earlier Git history.

| | |
|---|---|
| Identity | `6c5a3e3279c998cee1d0f921e6d71c1a4eb6a53cf327bc6e5b8c8a4c99989718` (295 files, 2,613,449 bytes) |
| ZIP, SHA-256 | `45302ebc84a72f13c790c21a5b446a444d26367883ff8cd6a6c60db00c201588` |
| Manifest | `provenance/0.4.0-beta.1/DISTRIBUTION_MANIFEST.json` (the frozen file, unchanged) |

The build reads the commit, not the working files. Verified at import: every imported file is byte-identical to the candidate, and `tools/build_release.py` gave the same folder
and the **same ZIP, byte for byte**, on the maintainer's machine (Python 3.12, Windows 11). Another Python or zlib version may
compress differently and give another ZIP checksum; the identity does not depend on that. The build was not repeated on another
machine, and this is not a claim about the dependencies that the installer downloads (those are locked by hash).

The files around `studio/` (this folder, `tools/`, the root guides) were written for this repository. They are not part of the
candidate and were not part of its qualification.

Check it yourself, as long as `studio/` has not changed:

```powershell
py -3.12 -B tools/verify_repository.py --frozen 0.4.0-beta.1
py -3.12 -B tools/build_release.py ..\build-1
```

Test evidence of the candidate is kept privately and is not in this repository. The numbers in the README are the maintainer's
statement of it; rerun the tests to check them.

## Dependencies

Versions and hashes are locked in `studio/requirements.txt` and `studio/package-lock.json`. Their licences, and those of the
native code inside them, are listed in `studio/THIRD_PARTY_NOTICES.md`, `studio/LICENSES/` and `studio/third_party/INVENTORY.json`,
with consistency tests in `studio/tests/test_third_party_inventory.py`. It is a technical inventory, not a legal review.
Nothing from PyPI or npm is committed here; the only bundled third-party binaries are the Comic Neue fonts (SIL OFL 1.1).
