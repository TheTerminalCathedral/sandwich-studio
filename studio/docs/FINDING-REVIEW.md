# Finding review

The lettering editor checks every page and lists what it finds under **Validation**. A `HARD_INVALID` finding blocks
approval and is fixed. A `WARNING` may be intended: a reading order that only looks risky, a tail that is meant to
reach that far. **Finding review** lets the HUMAN say so for one warning, and take it back.

## In the editor

- **Keep on purpose** next to a warning marks it as intended. It is then shown as *kept on purpose (accepts nothing)*.
- **Reopen** shows it as an open finding again.
- When the finding changes, or any balloon it names changes (position, size, text, style, locks), the decision is
  *kept earlier, changed since: look again*. Reopen it and keep it again if it is still intended.
- Each decision is saved as a new revision of the working draft, with the draft's history, undo and redo.

## What a decision is not

A kept finding **accepts no page and waives no check**. Its counts, the page status and the approval rules stay exactly
as they are, and the approval still asks the HUMAN to confirm the findings were checked. A review only records which
warnings the HUMAN has looked at and meant.

## The record

Decisions are kept in the draft state, under `lettering_review_decisions`:

```
{"<finding id>": {"fingerprint": "<hex>", "decision": "INTENTIONAL_FINDING_ONLY", "actor": "HUMAN_UI",
                  "page_acceptance": false, "validator_waiver": false}}
```

- The **finding id** is a digest of the finding's code, panel and the balloons it names, so the same finding keeps its
  id while its wording or measurements change.
- The **fingerprint** is a digest of the finding as it is now and of the balloons it names. A different fingerprint
  makes the decision stale.
- Decisions recorded by an earlier checker, for example carried by an imported page, match no finding of this check.
  They are kept unchanged and counted under *match no finding of this check*; the HUMAN can reopen (remove) them.

## Agents

Only the HUMAN reviews, in the Studio. An editor command from an agent is refused with
`FINDING_REVIEW_IS_A_HUMAN_DECISION`, and there is no agent operation for it. An agent reads each finding's
`finding_id` and `review` state, and the page's `review` summary, in `lettering.show`.
