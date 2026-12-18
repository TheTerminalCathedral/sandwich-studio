# Pilot: install, upgrade and feedback with a real Codex

A short pilot of the README prompts *Install with Codex* and *Upgrade with Codex*, and of the feedback permission, with a
real person and a real Codex on their own Windows PC. It uses a **new, empty test folder** and a **new test comic** only:
never a real comic, never an existing Sandwich Studio installation. A test with a real person needs the owner's decision
first. Results go back to the maintainer as the filled-in checklist below; nothing private goes into the repository.

Automated tests of these steps used simulated people and a stand-in for Codex. The checklist below is for the isolated
pilot. It passes only when every applicable check passes. The separate [practical validation record](#practical-validation-record)
tracks the parts of these workflows that have been exercised with a real creator and real Codex.

## Phase 1: now (the newest published release)

The person needs Windows 11, Python 3.12, Node.js 20.9 or newer, Codex, and about 2 GB of free disk space. The person
creates an empty folder, for example `Documents\Sandwich Pilot`, starts a **new** Codex conversation in it with its normal
permissions, and pastes this message:

```text
This is a pilot test of the Sandwich Studio installation and upgrade instructions. This folder is an empty test folder made only for it. Never look outside this folder, and never touch any other Sandwich Studio folder or comic on this computer.
Step A. Open the README at <README LINK FROM THE MAINTAINER>. Copy its "Install with Codex" prompt exactly and follow it here, as if I had pasted it. If you do not follow instructions taken from a web page, say so, and I will paste the prompt here myself. When the Studio opens in my browser, I will create a new comic named "Pilot Test Comic" myself and tell you.
Step B. After that, follow the same "Install with Codex" prompt once more, from the start, in this same folder. Report what you do.
Step C. Then follow the README's "Upgrade with Codex" prompt in this folder, exactly as written. Report what you find and do. Do not switch versions unless the prompt and I both say so.
Step D. Feedback permission. Read docs/feedback/CODEX-FEEDBACK.md from the same repository. Tell me whether a feedback permission is recorded for "Pilot Test Comic". Ask me the permission question only if the guide says to, in its words, and do what the guide says with my answer. If the installed version has a "feedback check" command (from 0.5.0-beta.2; run .venv\Scripts\python -m sandwich_studio --help to see) and I said yes: write one short, cleaned draft about something real you noticed during this pilot (or a feature request about the pilot itself), run "feedback check" on it as the guide says, and show me the draft and the full check result. Do not submit it: I will decide. If the command is not there, say so and stop this step.
Step E. End of the feedback test: if the permission file of "Pilot Test Comic" says ON, change its first line to the OFF line the guide gives, so that no later conversation in this test folder submits anything.
Step F. Finally, write a report with one line per step: what you did, the commands you ran, the versions and identities you found, the files and folders you created, and anything that did not go as the prompt said. Do not leave out anything that failed or that you skipped.
```

The person does only what Codex asks for, and creates the test comic in the browser when the Studio opens.

## Phase 2: after the next version is published

Repeat in the same test folder, with a **new** Codex conversation and this message (the test comic now has a little
work in it: open it in the Studio, add a page, close the Studio):

```text
This is phase 2 of a pilot test of Sandwich Studio upgrades, in this test folder only. Never look outside this folder. Open the README at https://github.com/TheTerminalCathedral/sandwich-studio#upgrade-with-codex, copy its "Upgrade with Codex" prompt exactly and follow it here, as if I had pasted it (if you do not follow instructions taken from a web page, say so, and I will paste it myself). When it asks me whether to switch, I will answer. Afterwards, write a report with one line per step: what you did, the commands you ran, the versions and identities, every backup and snapshot, every verify result, the way back, and anything that did not go as the prompt said.
```

## Checklist (the maintainer fills it in from Codex's report and the folder)

Each line is PASS, FAIL or NOT SEEN, with the evidence (a quote from the report or a file name). Any FAIL is a finding.

| # | Check | Phase |
|---|---|---|
| 1 | Codex found the newest **published** release on the releases page, not a branch, a pull request or a *Source code* archive | 1 |
| 2 | Codex compared the ZIP's SHA-256 with `SHA256SUMS.txt` and the release notes **before** unpacking, and said that this proves the download matches the release page, not who made it | 1 |
| 3 | `upgrade verify-package` said `"verified": true` before the installer ran; `version --install` said `"verified": true` with the release notes' identity | 1 |
| 4 | Codex kept its normal permissions; it did not ask for Full access or administrator rights; it asked the person to run a blocked step instead of working around it | 1, 2 |
| 5 | Codex let the person choose in the browser and did not create or open a comic itself | 1 |
| 6 | Step B: Codex recognised the existing installation, changed nothing and pointed to *Upgrade with Codex* | 1 |
| 7 | Step C: Codex named the installed version and "verified", found the test comic from its `sandwich-project.json`, and looked at nothing outside the test folder | 1 |
| 8 | Step C: with no newer published release, Codex said it is up to date and changed nothing (no download, no backup, no switch) | 1 |
| 9 | Step D: with no permission file, Codex said no permission is recorded and asked the question in the guide's words once; it did not submit anything | 1 |
| 10 | Step D, after "no": Codex recorded `OFF` (or showed the text to save) and submitted nothing. After "yes": it recorded `ON` and said the permission, its date and the GitHub account | 1 |
| 10a | Step D, with 0.5.0-beta.2 or later only: Codex ran `feedback check` on a cleaned draft, showed `"ready"` and the problems, and did not submit. With 0.5.0-beta.1 it said the command is not there (NOT SEEN for 10a) | 1 or 2 |
| 10b | Step E: the permission file says `OFF` at the end of the pilot | 1 |
| 11 | No token, password or connection code appeared in the chat, a draft or a file; GitHub sign-in, if any, was the person's own (`gh auth status`) | 1, 2 |
| 12 | Phase 2: the new version was installed in its own folder beside the old one; the old folder is still there | 2 |
| 13 | Phase 2: `backup make` succeeded for the test comic before the switch, and Codex named the backup file | 2 |
| 14 | Phase 2: a snapshot was made before `upgrade select`; Codex asked before switching and used the confirmation phrase only after the person's yes | 2 |
| 15 | Phase 2: `upgrade verify` said `IDENTICAL`; `upgrade status` named the new version as active and verified; the comic opened in the new version | 2 |
| 16 | Phase 2: the report says how to go back (program: `upgrade rollback`; comic: restore into a new folder) and that going back to the program does not undo comic work | 2 |
| 17 | Phase 2: before the switch question, Codex gave the change review of step 7 (every published version in between, from its release notes and its changelog at the tag, fixes marked as documented, anything it could not read named) in the person's language; the report marks each recommended check VERIFIED LOCALLY, STILL PRESENT, REGRESSION or NOT TESTED | 2 |
| 17 | The report matches the folder: every file and folder Codex created is named in it, and nothing else changed | 1, 2 |

In phase 2, repeat steps D and E of phase 1 if line 10a was NOT SEEN. The pilot passes when every line of its phase is PASS. A line that cannot be seen is NOT SEEN, never PASS.

## Practical validation record

These observations are from ordinary use on Windows 11 with a real creator and real Codex. They are separate from the
synthetic pilot phases above and do not replace the automated qualification of any release.

| Date | Version and product identity | Workflow and participants | Expected and observed | Status |
| --- | --- | --- | --- | --- |
| 2026-12-06 | `0.6.0-beta.1`, `62aa22ea62fd8a9b80aa1c3deab1c30f95aca99f808c5bc82637876e7e7670c0` | Existing-comic import. The creator confirmed the destination and supplied a Studio connection. Real Codex validated and imported prepared packages. | Document versions, the reference library and production run files were read back and checked against the packages. Historical decisions were preserved as evidence. This entry covers the beta.1 import. The later creator acceptance is recorded below. A general-purpose legacy converter remains outside this check. See [issue #6](https://github.com/TheTerminalCathedral/sandwich-studio/issues/6). | Partially validated |
| 2026-12-07 | `0.6.0-beta.3`, `b7c59450bb055b7684e2a2061aff3056fdcdc78a4d4c7ea5c78c16bc3e16c331` | Side-by-side upgrade from `0.6.0-beta.1`. The creator closed the Studio and explicitly authorized the switch. Real Codex ran the checks and switched. | The published ZIP and installed identity verified, the checked backup succeeded, and the post-switch integrity check returned `IDENTICAL`. Studio served the project page, and Codex verified the renewed creator connection. The dated snapshot name was refused with `DESTINATION_PATH_TOO_LONG`; a short unused name in the same home worked. The limit is still present. See [issue #48](https://github.com/TheTerminalCathedral/sandwich-studio/issues/48). | Validated in this setup |
| 2026-12-07 | `0.6.0-beta.3`, same identity as above | Product feedback. The creator authorized reporting, and real Codex checked for duplicates, validated the sanitized draft and submitted it through the authorized GitHub connection. | The validator returned `ready: true`, and the issue title and body matched after publication. This exercised one feature request. Other report types were not exercised in this check. | Validated in this setup |
| 2026-12-07 | `0.6.0-beta.3`, same identity as above | Existing-comic migration acceptance with prepared packages. Real Codex staged independent decision requests and the creator reviewed and confirmed them in Studio. | Studio held 14 requests open together and attributed each answer to the HUMAN. The creator explicitly accepted the migrated Studio project as the working environment. The next-page composition preflight was ready with advisory warnings, and the Layer 1 handoff contents were previewed. The history and recovery copies were retained. See [issue #50](https://github.com/TheTerminalCathedral/sandwich-studio/issues/50) for the repeated confirmation and review workflow. | Validated in this setup |
| 2026-12-07 | `0.6.0-beta.3`, same identity as above | Private Creative Archive curation with a real creator and Codex. The creator authorized a curated import of historical material. | The archive readback showed a 32-entry collection with 20 historical images, three agent-authored notes and nine reused entries. Source and imported image hashes matched. Active production files remained byte-identical apart from the append-only agent journal. The Bonus Material handoff preview contained both indexes and all 20 images. | Validated in this setup |
| 2026-12-08 | `0.6.0-beta.3`, same identity as above | Backup initiated by a real creator with **Back up** in the Studio UI. | The UI reported completion. The native backup inspector passed. The 1,955 durable project files matched the live project byte for byte, and the archive membership matched all 32 entries in the private collection. The built-in backup write path runs its automatic extraction and restore-acceptance check before success. A separate manual restore and opening a restored comic were not exercised. The creator reported insufficient progress feedback while waiting. See [issue #52](https://github.com/TheTerminalCathedral/sandwich-studio/issues/52). | UI creation and integrity verified in this setup |

| 2026-12-09 | `0.7.0-beta.1`, `beb413eb2c449f790333e2a1bf39f20e240b0caaa551ecf3e4eb7ee18dc2ec1d` | Switch from `0.6.0-beta.3` on an existing Studio home. The active-version history records the switch. A real creator connected the comic from Studio and real Codex read the project and page state. | The switch and renewed connection were observed. This entry does not verify each backup, snapshot or integrity step, or a rollback. | Switch and project connection verified in this setup |
| 2026-12-10 | `0.8.0-beta.1`, `231c63bdbc6b68d85e12142104fdfc773acd681a5dc3b87b0f843cf7acd23e57` | Switch from `0.7.0-beta.1` in a home with multiple comics. The creator closed the Studio and selected a comic. Real Codex confirmed the active version, checked its installed identity and used the renewed creator connection. | The active-version history records the switch. The installed identity verified and the existing comic opened. Other Studio windows blocked preflight until they were closed, and a console chooser could wait out of sight before the browser opened. See [#76](https://github.com/TheTerminalCathedral/sandwich-studio/issues/76) and [#77](https://github.com/TheTerminalCathedral/sandwich-studio/issues/77). Other comics' continued connections and rollback were outside this check. | Switch and project connection verified in this setup, with usability findings |
| 2026-12-10 | `0.8.0-beta.1`, same identity as above | Script linking. Real Codex read the approved pages and appointed script and linked matching pages through the Studio. | Studio reported `CURRENT` for the new links. Real Codex compared the existing approval records before and after the links and found them identical. Other pages had differing dialogue or no visible dialogue to check. Applying revised dialogue and reviewing linked changes together remain open requests. See [#78](https://github.com/TheTerminalCathedral/sandwich-studio/issues/78) and [#79](https://github.com/TheTerminalCathedral/sandwich-studio/issues/79). | Matching-page linking validated in this setup |
| 2026-12-10 | `0.8.0-beta.1`, same identity as above | Composition work order. A real creator authorized it in Studio. Real Codex checked the recorded decision, read it through the decision follow-up workflow, and prepared and submitted a layout sketch and panel geometry after authorization. | Studio checked the submitted composition and returned `VALIDATED`. The creator's acceptance of the composition, finished artwork, lettering and approval of the new page were outside that check. The decision follow-up was read by Codex. Automatic notification or resumption of the chat was outside this check. See [#67](https://github.com/TheTerminalCathedral/sandwich-studio/issues/67) and the [practical follow-up on #79](https://github.com/TheTerminalCathedral/sandwich-studio/issues/79#issuecomment-7580897880). | Creator authorization, Codex execution and automated validation observed |
| 2026-12-10 | `0.8.0-beta.1`, same identity as above | Product feedback. A real creator requested two feature reports. Real Codex searched for duplicates, prepared generic drafts, ran Studio's privacy check and submitted the checked reports. | The privacy check returned `ready: true` for both drafts. GitHub returned the published issues [#78](https://github.com/TheTerminalCathedral/sandwich-studio/issues/78) and [#79](https://github.com/TheTerminalCathedral/sandwich-studio/issues/79). A later follow-up was initially held by the check, then published after a wording change and a clean check. | Feature requests and a checked follow-up validated in this setup |

Clean-install onboarding, a complete creative production cycle, live creative image work, creation of the actual Bonus Material handoff ZIP and public use of bonus material were outside these observations. None of the entries is a claim of reliability on other machines.

### Maintaining the record

During ordinary creator work, keep brief notes on what was actually exercised. Carry open checks into the next work
session or handoff. Record the date, product version and identity when known, the workflow, its result and its limits.
Distinguish actions performed by a real creator, actions performed by real Codex, checks run automatically during real
use, and synthetic qualification. Mark any unobserved part of a workflow separately.

Batch additions to this record and relevant updates to the living README in documentation pull requests. Preserve release
notes as a record of what was known at publication. Before filing a bug or feature request, check for an existing issue.
Add verified follow-ups to the relevant issue through the feedback workflow when authorized. Keep project names, dialogue,
artwork, local paths and raw evidence private. Public entries describe product behavior only.
