# Production runs and attempts

A page is made in tries: artwork is generated, checked, repaired and tried again. **Runs** keep every try of a page in
an append-only archive, with what it produced and what was said about it, so no attempt is lost or overwritten.

## The archive

```
sources/runs/<PAGE>/<RUN_ID>/RUN.json                       a run, written once
sources/runs/<PAGE>/<RUN_ID>/attempts/<NNNN>/ATTEMPT.json   an attempt, written once
sources/runs/<PAGE>/<RUN_ID>/attempts/<NNNN>/files/...      its files, byte for byte
```

Every file of an attempt has a **role**: `ART`, `RECEIPT`, `WORK_ORDER`, `QA`, `REVIEW`, `HUMAN_APPROVAL` (a HUMAN
approval document of the past) or `OTHER`, with its sha256 and size.

## The rules

- **Never overwritten.** A run and an attempt are written once and never changed or removed.
- **Beside the old ones.** A new attempt is numbered after the last one and names that attempt's hash. Reading a run
  checks the numbers, the chain and every file's bytes, and reports any change, gap or later insertion. Nothing is
  added to a run with a problem.
- **From a work order.** A Studio attempt is archived from a work order of the page (`run.add_attempt`). It holds the
  order, its event journal, its result receipt and its result files, each checked again against the hashes recorded
  when the result was submitted, and the journal's own event files byte for byte. An image result is `ART`; the notes of
  a review work order are `REVIEW`. A work order is archived once its result was submitted (or it was rejected), and only
  once per run. A Studio attempt never holds a HUMAN approval document; reading a run reports an attempt that does not
  fit its run (a HUMAN approval in a Studio run, a Studio attempt in an imported run).
- **Imported runs are read-only history.** `run.import_check` / `run.import` (CLI `runs import-check|import`) read a run
  package (`RUN_PACKAGE.json`, schema `SANDWICH_RUN_PACKAGE/v1`) with the package rules of the import contract
  (`IMPORT-CONTRACT.md`): files under `files/`, read once, hash-bound, no links. The files keep their bytes and hashes,
  and no attempt is ever added to an imported run. Importing the same package again adds nothing; a run that an
  interrupted import left incomplete is reported, never completed or removed. The run records who imported it
  (`imported_by`: the agent or the command line). A HUMAN approval document in a package is what the package says,
  kept as imported evidence, whoever imported it.
- **Nothing is decided.** Archiving changes no page, selects nothing and approves nothing. A HUMAN approval document in an
  imported run is evidence of the past, not a Studio decision.

```
{schema, source: {label, tool}, page,
 runs: [{label, purpose?, created_utc?, recorded_path?,
         attempts: [{label?, created_utc?, note?, files: [{file, sha256, role, name?, recorded_path?}]}]}]}
```

## Reading

`run.list` gives the runs of a page with their attempts and problems; `run.show` gives one run with every attempt and
file. On the command line: `runs list|show --project … --page …`.

## Limits of this version

- The Studio shows runs read only, under Production (`docs/PRODUCTION-STATE.md`); runs are made and archived by the
  agent and the command line.
- Like every local record, the archive is protected by checks, not by cryptography: a program running as the user
  could still remove the newest attempt of a run, which leaves no gap to find.
- Attempts are archived from work orders (`docs/PRODUCTION-WORK-ORDERS.md`). An ART file of an attempt can be the repair
  source of a panel repair (`docs/IMAGE-METHOD.md`).
