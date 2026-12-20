# The Human Sandwich in Sandwich Studio

**Create comics with AI. Keep humans in charge.**

Sandwich Studio applies one idea from **AI Madpakken**, an openly licensed method project (CC BY 4.0), to comic making: **AI may propose and AI may
execute, but you decide what becomes part of your comic.** This page explains that idea in plain words and shows
exactly where it lives in the Studio. You do not need to read anything else first.

This is a product-specific application profile. It is not the method itself, and it is not an official or canonical
version of it. The method is defined upstream in AI Madpakken (see *Where the method comes from*).

## 1. The idea in one picture

```text
   LAYER 1               HUMAN               LAYER 2
   COULD      ──────▶    SHOULD    ──────▶   DID
                            ║
                        AUTHORITY
```

The figure above is adapted from FIG. 01 of *The Human Sandwich Model* (AI Madpakken), which describes the three roles
like this (quoted):

```text
   LAYER 1 / COULD   :  explore, challenge, compare, recommend
   HUMAN   / SHOULD  :  decide, accept / reject, modify, authorise
   LAYER 2 / DID     :  execute, validate, record, stop / escalate
```

The important part is the line in the middle. A suggestion does not become part of your comic because an AI said it,
or because a check passed. It becomes part of your comic when **you** decide. The upstream model asks one question
about any AI workflow (quoted): "Who controlled the point where a proposal became authorised action?" Sandwich Studio is built
so that the answer is: you.

Three more points from the upstream model (paraphrased) that matter in practice:

- **The layers are roles, not particular programs.** In the Studio, Layer 1 is often a chat assistant and Layer 2 is
  a local coding/execution assistant (such as **Google Antigravity** or **OpenAI Codex**), but the roles are what count.
- **The handoff is a deliberate summary.** Layer 2 does not get your whole brainstorming conversation; it gets what
  you decided, with the limits that apply. In the Studio that is the *story handoff package* and the *work order*.
- **Work goes round.** What execution finds can change the next decision. In the Studio, Codex does not work
  around a failure: it reports it, and you decide what happens next.

## 2. Who does what in the Studio

| Role | In practice | Does | Does not |
|---|---|---|---|
| **You — HUMAN / SHOULD** | the comic's author | decides the story, confirms the story source, authorizes Codex tasks, accepts results, approves pages (SELECTED), makes FINAL decisions, decides about release | — |
| **Layer 1 / COULD** | a separate chat assistant you talk to (for example ChatGPT) | helps develop premise, characters, scenes, dialogue and page plans; writes the story handoff package | change your project; approve anything |
| **Layer 2 / DID** | a local AI assistant (**Google Antigravity**, **OpenAI Codex**, or compatible) | installs and checks the Studio, validates and imports packages, makes pages from your artwork, carries out authorized work orders, reports | approve, select, finalize, confirm a story source, authorize or accept its own work |
| **Sandwich Studio** | the workspace on your computer | keeps sources, artwork, lettering, revisions, reviews and decisions together, with their history | decide anything on its own |

**Status of the Codex part (beta):** the Studio is designed to be driven by Codex, and its commands and files are
what an agent uses. It has been tested with a deterministic stand-in that plays the agent. One real Codex work
order was done with 0.2.0; **a real Codex run with this version has not yet been verified.**

## 3. A small example: from an idea to a page

This walkthrough uses the fictional story *The Kettle Lighthouse*: its handoff package is included as
`examples/story-handoff-kettle-lighthouse/`; import it into a new, empty project. (The separate `init --demo` project
is a ready-made sample with two pages already made; it is not this walkthrough.) Anything not yet verified or not
available is marked.

1. **You have an idea.** A lighthouse keeper whose fog horn breaks uses a kettle instead.
2. **Layer 1 helps you develop it** into a premise, two characters (Ottilie the keeper, Pim the gull), two scenes
   with dialogue and a page plan. It proposes; you choose and change.
3. **You confirm what the story is** in that conversation, and Layer 1 writes it as a *story handoff package*
   (`STORY-HANDOFF.md`). The package may say you confirmed it, but that is only the package's claim.
4. **Codex validates the package** (`story validate`) and **imports it as a proposal** (`story import`). Nothing
   your pages use changes yet.
5. **You confirm it in the Studio** (Story view): you see what changes and what it affects, then appoint it as the
   project's story source.
6. **The Studio shows Story and Masters** (characters, and reference images Codex added from your files).
7. **Artwork:** you supply your own image file; Codex imports it and makes the page from it with the planned
   dialogue. Or Codex makes the artwork under an image work order you authorize (`docs/IMAGE-METHOD.md`). Before the
   pages, Codex can also make style experiments, character designs and concept art under creative image work orders
   (`docs/CREATIVE-DEVELOPMENT.md`).
8. **You letter the page** in the editor: drag balloons and tails, then *Save checkpoint + preview*.
9. **Optional Codex task**, for example review notes on the page: the Studio (or Codex) prepares a work order, you review and
   authorize it, then you ask Codex to carry it out (for example: "carry out work order WO-0001-…"), the product
   validates the result, and you accept or reject it in the Studio.
   *Tested with the stand-in only.*
10. **Review:** the Studio freezes an exact review version of your saved revision.
11. **SELECTED:** you approve that exact version for the page.
12. **FINAL:** a separate decision on an active SELECTED page, with your own layout and QA references if you have them (recorded as
    you enter them; the Studio does not check them).
13. **Later:** you reopen the project and see every revision, decision and story version, and whether a person
    (HUMAN) or an agent did each step.

## 4. What stays under your control

| Thing | What it means | Who moves it forward |
|---|---|---|
| Story proposal → **story source** | an imported package is only a proposal; the appointed version is what the project uses | you (Studio → Story) |
| Earlier story versions | kept; a newer version never rewrites pages made from an older one — they show `STORY_SOURCE_CHANGED` | you decide what to do |
| **Artwork candidate** → page artwork | an imported or Codex-delivered image is a candidate; a page uses one exact image, bound by its fingerprint (SHA-256) | you, or Codex on your instruction |
| **Working draft** | every edit is saved as a revision; Undo/Redo walk the history | you in the editor |
| **Saved revision** | an exact revision with a preview | you (*Save checkpoint + preview*) |
| **SELECTED** | your approval of one exact review version; later edits never change it | you only |
| **FINAL** | a separate decision on a SELECTED page | you only |
| **Work order** | a bounded task for Codex: prepared, reviewed, authorized, executed, validated, accepted or rejected | you authorize and accept; Codex executes |

A passing check means *well formed*. It never means *approved*. And a failed creative check never means *refused*:
every finding about how a page looks is advice, and you may approve the page anyway. The record then says you accepted
those findings; it never says they were fixed. Only technical, security and authorization checks can stop you.

## 5. What the Studio does not automate

- It never approves, selects or finalizes a page by itself, and no Codex command can.
- It never confirms a story source or accepts a Codex result by itself.
- It does not generate images itself, publish anything, or contact online services while it runs. Images are made by
  Codex with its own tools, only under a work order you authorized and accept (see `docs/IMAGE-METHOD.md`).
- It does not invent story content: missing parts stay missing until you add them.
- The local approval channel is a browser session on your computer, **not proof of who you are**. Use the Studio on
  a computer you control (`SECURITY.md`).

## 6. Where the method comes from

The Human Sandwich Model, and the workflow foundation around it, come from **AI Madpakken**:

- Upstream: https://github.com/TheTerminalCathedral/AI-Madpakken
- Creator (as stated in its README): Dan Almer Jensen
- Licence: Creative Commons Attribution 4.0 International (CC BY 4.0)
- Version this profile was written against: commit `ce47ae2e2dc3907702eba595c0553c120c25179b`
  (upstream `FOUNDATION.txt`: foundation 8, foundation commit `b9f7cdfd29ac26cc1a8cf3e77768727cfe615422`)
- Main document: `MADPAKKEN/The_Human_Sandwich_Model.md`

To learn more, start with the AI Madpakken README. It also explains how to use the method with any AI assistant,
not only for comics. You do not need it to use the Studio.

### Attribution

- Source: *The Human Sandwich Model*, from **AI Madpakken**, created by Dan Almer Jensen.
- Canonical upstream: https://github.com/TheTerminalCathedral/AI-Madpakken (commit `ce47ae2e2dc3907702eba595c0553c120c25179b`).
- AI Madpakken is licensed under CC BY 4.0, https://creativecommons.org/licenses/by/4.0/ ; it is provided as is,
  without warranties (see Section 5 of that licence).
- Changes: the figure in §1 is adapted from FIG. 01 (the role lines are shown separately and the AUTHORITY marker is
  moved); the three role descriptions and the question "Who controlled the point where a proposal became authorised
  action?" are quoted; everything else on this page is a new, product-specific summary and mapping written for
  Sandwich Studio. The adapted and quoted parts remain under CC BY 4.0.
- Sandwich Studio is an independent adaptation. It is not part of, or an official version of, AI Madpakken, and it is
  not endorsed by the AI Madpakken project.
- Sandwich Studio: Created by Dan Almer Jensen / TheTerminalCathedral. Its own software licence (Apache-2.0,
  `LICENSE_POLICY.md`) is separate from CC BY 4.0 and does not apply to the adapted and quoted parts.
