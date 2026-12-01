# Collecting feedback from a test with a real person and Codex

For a planned test of an installed release, with a synthetic test comic. A test with a real person needs the owner's
decision first.

## Before

1. Install the release as described in `../INSTALL-FROM-RELEASE.md`. Note the version and identity.
2. Use a synthetic test comic, never a real one. Create `Sandwich feedback\` beside it, outside any Git repository.
   Codex keeps its usual sandbox. If it may not write there, it shows its notes and drafts in the chat, and the person saves them.
3. Write a short plan with three to five tasks, in `Sandwich feedback\PLAN.md`.

## During

- The person works; Codex helps as usual. Nobody changes the program.
- When something goes wrong, the person or Codex writes one line in `Sandwich feedback\LOG.md`: time, task, what
  happened, the error line. Codex may prepare a draft as in `CODEX-FEEDBACK.md`.
- Doctor output for the test comic: use the commands in `CODEX-FEEDBACK.md`, step 2. They work also when the comic is not
  beside the program, and with apostrophes or other special characters in its path. The doctor no longer creates the
  comic's `cache\` folder; it writes only one test file in the system temp folder and, when `cache\` exists, one there,
  and removes both at once.
- Backups and handoff packages of the test comic stay in `Sandwich backups\` and `Sandwich handoffs\` on that computer,
  like the comic.
- Unclear words, slow steps and surprises are findings too.

## After

1. Ten minutes together: read the log, one finding per line.
2. For each finding that should be fixed, prepare one cleaned draft (bug or feature), as in `CODEX-FEEDBACK.md`; log lines,
   doctor output and paths are cleaned too.
3. With the person's one-time feedback permission (`CODEX-FEEDBACK.md`), Layer 2 checks each finding, looks for
   duplicates, submits the cleaned reports and returns their issue numbers and links; the person may turn any one down.
   Without the permission, the drafts stay local. The owner adds the `pilot` label once it exists.
4. `LOG.md`, `PLAN.md` and the drafts stay on that computer. They never go into the repository.

## What goes where

| | Stays local | Goes to GitHub |
|---|---|---|
| Log, plan, notes, screenshots | yes | no |
| Cleaned issue drafts | yes | only checked reports, with the person's feedback permission |
| The comic, its backups and handoff packages | yes | never |
