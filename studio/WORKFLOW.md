# From an idea to a reviewed comic page

Who does what is in `HUMAN-SANDWICH.md`; exact commands are in `OPERATIONS.md`.

A worked example with a fictional story is in `HUMAN-SANDWICH.md` §3; its handoff package is
`examples/story-handoff-kettle-lighthouse/` (import it into a new, empty project; `init --demo` is a separate,
ready-made sample). Codex steps were tested with a deterministic stand-in. One real
Codex work order was carried out with the previous version (0.2.0); this version has not been run with a real Codex. Image generation is not available: you supply the artwork.

| # | Step | Who | How |
|---|---|---|---|
| 1 | Have an idea, develop the story | you + Layer 1 | your Layer 1 conversation |
| 2 | Get a story handoff package | Layer 1, read by you | `STORY-HANDOFF.md` §1 |
| 3 | Install, check, create the project | Codex | `INSTALL-CODEX.md` |
| 4 | Import the package as a proposal | Codex | `story import` |
| 5 | **Confirm the story source** | **you** | Studio → Story |
| 6 | Add characters from the story, attach reference images | Codex (your images) | `character from-story`, `reference add` |
| 7 | Make a page from your artwork with its planned dialogue | Codex | `page add --art <your image> --from-plan` |
| 8 | Arrange balloons, tails, styles | **you** | Studio → page → *Open in lettering editor* |
| 9 | Save a checkpoint + preview | you | editor button |
| 10 | Optional: a bounded Codex task, e.g. review notes | Codex or the Studio prepares, **you** review + authorize, Codex executes, the product validates, **you** accept | Studio → Work orders; `work-order …` |
| 11 | Review: before, after, what changed | you | Studio → *Review this page* |
| 12 | **Approve → SELECTED** | **you** | *Approve this page*, one confirmation in a Windows window |
| 13 | **FINAL** (separate) | **you** | Studio → page; layout and QA references are optional; the product records what you enter, it does not check it, and records the rest as not given |
| 14 | Close, reopen later | you | *Close Studio*; double-click `Start-Sandwich-Studio.cmd` |

Things to know:

- If you revise the artwork later: page view → *Replace artwork, keep lettering*. It makes a new draft; look at it,
  save a preview and decide again. An earlier SELECTED or FINAL stays as it was.
- *COPY CODEX TASK* on an authorized work order gives you the text to paste into a fresh Codex conversation.
- New pages start with *default* positions and placeholder speaker targets. Drag balloons and tail tips to where they
  belong. Every drop is saved as a revision; Undo/Redo walk the history.
- Codex can do steps 4, 6–9 and 11 with the Studio open or closed (`AGENT-ACTIONS.md`); the plain commands need it
  closed (one writer per project). For 5, 12 and 13 Codex can only ask: you answer in the Studio.
- A later story change never rewrites a page: the page shows `STORY_SOURCE_CHANGED`, and you decide what to do.
