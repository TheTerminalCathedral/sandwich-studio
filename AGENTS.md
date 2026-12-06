# AGENTS.md: rules for agents that develop Sandwich Studio

This file is for work on the program in this repository. `studio/AGENTS.md` is a part of the product: it is for Codex when
it helps a person with their comic, in an installed copy. Do not follow it for development, and do not weaken it: keep
its project, creative approval, privacy and feedback protections intact.

1. A HUMAN decides what is built, merged, pushed, published and approved. Do only the task you were given. Pushing,
   merging, changing repository settings or visibility, tags, releases and deployments each need their own authorization.
2. Work on a branch, never directly on `main`.
3. Treat every commit as if it becomes public. Never commit a comic, artwork, dialogue or decisions of a project, a
   snapshot, a log, test evidence, a conversation, a credential, a personal path or a binary archive.
   Use synthetic test material only.
4. Never run a development copy on a real comic. Never install, run or make comics inside this repository.
5. Do not change the five licence files (`LICENSE`, `NOTICE`, `ATTRIBUTION.md`, `LICENSE_POLICY.md`,
   `THIRD_PARTY_NOTICES.md`) or anything in `provenance/`. A new dependency needs a licence review and the HUMAN's agreement.
6. `engine.py`, `expressive.py`, `qualify_faces.py` and `raster.cjs` in `studio/sandwich_lettering/` are locked: changing
   them changes how existing pages are drawn. Ask first.
7. Human authority is the product. Never add a way for an agent to approve, select, make FINAL, confirm a story source,
   or create a connection.
8. Product text is English only.
9. Automated tests simulate people and Codex. Say *simulated*; never report that as a real test, and never hide a
   failure or an unverified point. No real Codex or other paid service in tests without authorization.
10. Run `py -3.12 -B tools/verify_repository.py`, the tests in `tools/tests` and the tests of the product before you hand over. Details: `CONTRIBUTING.md`.
11. Product feedback: with a creator's one-time permission (`docs/feedback/CODEX-FEEDBACK.md`), Layer 2 submits checked,
    cleaned bug reports and feature requests to this public repository without asking again for each, and follow-ups on
    its own issues. That permission covers those issues only: no source change, branch, push, pull request, merge, label
    of its own, release or other repository, and reporting a problem never authorizes fixing it.
12. Sandwich Studio provides the creative environment. Each comic project provides its own creative identity. No
    project's characters, world, style, page grammar, process names or conventions go into code, defaults, prompts,
    docs, examples or tests. A recommended method stays a default the creator can override, never an absolute creative
    restriction.
