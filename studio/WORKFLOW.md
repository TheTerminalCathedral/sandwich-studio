# From an idea to a reviewed comic page

Who does what is in `HUMAN-SANDWICH.md`; exact commands are in `OPERATIONS.md`.

A worked example with a fictional story is in `HUMAN-SANDWICH.md` §3; its handoff package is
`examples/story-handoff-kettle-lighthouse/` (import it into a new, empty project; `init --demo` is a separate,
ready-made sample). Codex steps were tested with a deterministic stand-in. One real
Codex work order was carried out with the previous version (0.2.0); this version has not been run with a real Codex. The Studio does not generate images: you supply the artwork, or Codex makes it under a work order you authorize (`docs/IMAGE-METHOD.md`).

| # | Step | Who | How |
|---|---|---|---|
| 1 | Have an idea, develop the story | you + Layer 1 | Studio → *Start Layer 1*, then your Layer 1 conversation |
| 2 | Get a story handoff package | Layer 1, read by you | `STORY-HANDOFF.md` §1 |
| 3 | Install and check; then **you** create or continue the comic on the first page | Codex, then you | `INSTALL-CODEX.md`; *Create a new comic* |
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
  A page whose dialogue you revised shows `PAGE_DIALOGUE_REVISED` while the story itself is unchanged.

## Start Layer 1

Press **Start Layer 1** in the Studio. Layer 1 is a normal AI chat that helps you think, plan and review; it has no
access to your computer.

- **A new comic** (no pages, no story, no characters yet): the Studio shows a prompt. Copy it, open a new conversation in
  your chat AI, paste it and send it.
- **A comic with work in it**: the Studio first makes a **handoff package**, so that the chat continues instead of
  starting over. Choose whether to include the story text, the creative documents (scripts, canon, page maps and page directions, in
  their current versions) and one review picture per page, read the files it will hold,
  then make it. The prompt that follows starts with "THIS IS AN EXISTING PROJECT. DO NOT START OVER." Attach the
  package yourself and paste the prompt.

The handoff package is a small `.zip` in `Sandwich handoffs` beside your comic. It is not a backup and cannot restore the
comic. Nothing is uploaded: you decide where it goes (`PRIVACY.md`).

## Continue with new AI chats

When your AI chats have become long, press **Continue with new AI chats**. Your comic, its history and your decisions stay
as they are.

1. **A new Codex chat:** *Show the message for a new Codex chat*. It holds the comic's current connection code (the same
   one *Connect Codex* gives while the Studio is open) and tells Codex that this is an existing comic. Open a new Codex
   conversation in the home folder or the folder of your comic, paste it and send it.
2. **A new Layer 1 chat:** make the handoff package as above, then *Show the prompt for the new Layer 1 chat*.

You choose which chats you use. The Studio does not know or manage AI conversations, and nothing ends: an older chat keeps
working too. To end every Codex connection to this comic, press *End all connections* under *Connect Codex*; afterwards
press *Connect Codex* again for the chat you want to keep using.
