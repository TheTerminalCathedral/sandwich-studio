# Story handoff packages

A **story handoff package** carries the story you developed with Layer 1 (for example a separate ChatGPT
conversation) into your project. It is a small folder: one manifest, `story-handoff.json`, plus Markdown files.
A complete example: `examples/story-handoff-kettle-lighthouse/`.

## 1. Getting one from Layer 1

Paste this into your Layer 1 conversation when the story is ready:

> Please write a Sandwich Studio story handoff package (schema `SANDWICH_STORY_HANDOFF/v1`) for the story we agreed
> on, exactly as described in STORY-HANDOFF.md: a `story-handoff.json` manifest plus Markdown files for the synopsis,
> each scene and visual notes. Use only text we agreed on. Do not invent missing scenes, dialogue or characters;
> leave optional fields out instead. Set `human_confirmation.status` to `UNCONFIRMED`.

Save the files into one folder, keeping the file names the manifest uses. Read them. If they say what you meant,
the package is ready for import. Stating `CONFIRMED_IN_LAYER1_CONVERSATION` in the package is allowed, but it is
only the package's claim: the product never treats it as your confirmation.

## 2. The format (`SANDWICH_STORY_HANDOFF/v1`)

| Field | Required | Content |
|---|---|---|
| `schema` | yes | `SANDWICH_STORY_HANDOFF/v1` |
| `handoff_version` | yes | integer ≥ 1; increase it for each new handoff of the same draft |
| `draft_id` | yes | your name for the draft, e.g. `KETTLE-DRAFT-A` (`A-Z 0-9 _ -`) |
| `project_title` | yes | the comic's title |
| `premise` | no | one paragraph |
| `synopsis` | no | a `.md` file in the package |
| `characters` | yes | list of `{id, name, role?, description?}` |
| `scenes` | yes | list of `{id, order, title, content?, dialogue?}`; `content` is a `.md` file; `dialogue` is a list of `{id, speaker, text}` where `speaker` is a character id |
| `page_plan` | no | list of `{page, title?, scenes?, dialogue?, notes?}`; `page` like `PAGE_001`; ids must exist |
| `visual_notes` | no | a `.md` file |
| `source_documents` | no | list of `{name, sha256?, note?}`: references only, files are not included |
| `human_confirmation` | yes | `{status: UNCONFIRMED or CONFIRMED_IN_LAYER1_CONVERSATION, note?}` |
| `notes` | no | free text |

IDs must be unique across characters, scenes and dialogue. Dialogue text is used **byte for byte** on your pages.

Refused (`HANDOFF_*` errors): unknown fields or schema versions; duplicate or invalid ids; unknown speakers or page
references; empty or over-long text; control characters; files that the manifest does not mention; missing files;
paths outside the package; links, junctions or hard links; files over 1 MiB or packages over 8 MiB; Markdown
images or links whose target has a scheme (such as `https:`), starts with `/` or `\`, or goes up with `..`;
reference-style link definitions and autolinks; and HTML `img`/`script`/`iframe`-style tags.

## 3. Import (Codex or you)

```powershell
.venv\Scripts\python -m sandwich_studio story validate --package "..\my-handoff"
.venv\Scripts\python -m sandwich_studio story import --project "..\My Comic" --package "..\my-handoff"
```

Import copies the package into `sources/story/proposals/<id>/` unchanged. It is a **proposal**, not a story source.
Importing the same package again changes nothing (it only adds a log entry). Missing optional parts are listed as missing.
An older `handoff_version` of the appointed draft is refused, and so is a different package with the same version.

## 4. Confirm (you, in the Studio)

Open **Story**. Each waiting proposal shows the package's own claim, what is missing, the **before → after
difference** (characters, scenes, dialogue and scene text) and the **consequences** for your pages. To appoint it,
tick that you read them, type `APPOINT THIS STORY SOURCE` and press the button.

- The previous version is kept (*Version history*). Nothing is deleted.
- Pages made from the previous version keep their lettering. If their dialogue changed, they show
  `STORY_SOURCE_CHANGED`. SELECTED and FINAL decisions are never changed or withdrawn by a story change.
- If someone appointed another version in the meantime, the request is refused (`STALE_STORY_APPOINTMENT_RELOAD`).
- Existing manuscript or existing comic: turn it into a package the same way (Layer 1 can help); the format is the
  same. Pages you already lettered elsewhere are not imported.
