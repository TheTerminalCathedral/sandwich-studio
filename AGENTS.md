# AGENTS.md: rules for agents that develop Sandwich Studio

This file is for work on the program in this repository. `studio/AGENTS.md` is a part of the product: it is for Codex when
it helps a person with their comic, in an installed copy. Do not follow it for development. Keep its project and
creative approval protections intact.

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
11. A HUMAN may authorize Layer 2 to submit a specific sanitized feedback issue to this repository. Follow
    `docs/feedback/CODEX-FEEDBACK.md`. This authority is limited to creating the requested public issue.
