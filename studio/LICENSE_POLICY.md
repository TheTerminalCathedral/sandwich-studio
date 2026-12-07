# Licence policy

> **Status: public pre-release.** The licence has been chosen by the creator; this beta is published as a public
> GitHub pre-release.

## The software: Apache License 2.0

Sandwich Studio's own source code and documentation are offered under the **Apache License, Version 2.0**
(`LICENSE`, the unmodified official text). In short, and without replacing the licence text:

- you may use, copy, modify and redistribute it, including commercially;
- when you redistribute it, include `LICENSE`, keep the copyright and attribution notices, mark files you changed,
  and carry the attribution notices of `NOTICE` (licence section 4);
- contributors grant a patent licence (section 3);
- contributions you submit for inclusion are under the same licence unless you state otherwise (section 5);
- the names "Sandwich Studio" and "TheTerminalCathedral" are not licensed, except as needed to describe where the
  work comes from and to reproduce `NOTICE` (section 6);
- the software is provided "as is", without warranties (sections 7 and 8).

There are no extra conditions: no advertising clause, no required logo or banner, no field-of-use limits.

Creator: Dan Almer Jensen / TheTerminalCathedral. Copyright © 2026 Dan Almer Jensen / TheTerminalCathedral.

## What is not under Apache-2.0

| Material | Licence |
|---|---|
| Adapted figure and quoted passages from *The Human Sandwich Model* in `HUMAN-SANDWICH.md` | CC BY 4.0 (AI Madpakken); see `ATTRIBUTION.md` |
| Comic Neue fonts (`examples/*/fonts/comic-neue/`, and the copies `sandwich_studio init` makes) | SIL Open Font License 1.1 (`OFL.txt` next to the fonts) |
| Third-party licence texts under `LICENSES/` | each text under its own terms, reproduced verbatim |
| Python and npm packages installed at setup time, and the native code inside them | their own licences; see `THIRD_PARTY_NOTICES.md` |

Applying Apache-2.0 to Sandwich Studio does not relicense any of these.

## Your comics and projects

- The licence covers the program, not what you make with it. Manuscripts, characters, dialogue, artwork, project
  data, drafts, SELECTED and FINAL pages are yours and stay in your project folder.
- You do not have to publish your comics, license them openly, or credit Sandwich Studio on them.
- Services you use alongside the Studio (your Layer 1 assistant, Codex, any image tool) have their own terms.

## How Sandwich Studio was made

Sandwich Studio is a human-directed project. Its creator set the direction, requirements and design decisions,
and selected, evaluated and approved the work; Claude and OpenAI Codex were used as coding and implementation
assistants.

## Distribution model

The source tree contains no third-party binaries other than the Comic Neue fonts. Python packages
(`requirements.txt`, hash-locked) and npm packages (`package-lock.json`, integrity-locked) are downloaded from PyPI
and the npm registry by the installer. Anyone who redistributes an installed copy, or builds a bundled installer,
takes on the extra notice and source obligations listed in `THIRD_PARTY_NOTICES.md` → *Obligations by distribution
form*.

This page is a summary, not legal advice. The licence texts govern.
