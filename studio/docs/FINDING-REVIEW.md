# Finding review

The lettering editor checks every page and lists what it finds under **Validation**. Every finding about how the page
looks is advice: the HUMAN has the final creative authority (README, "Who decides"). A `HARD_INVALID` finding is a
strong one (balloons that collide, text that does not fit); a `WARNING` may well be intended: a reading order that only
looks risky, a tail that is meant to reach that far. **Finding review** lets the HUMAN say that a finding, of either
level, is intended, and take it back. Only a technical finding (`UNSUPPORTED_STATE_FEATURE`: the page uses something
this version cannot draw) cannot be kept; it is fixed.

## In the editor

- **Keep on purpose** next to a finding marks it as intended. It is then shown as *kept on purpose (accepts nothing)*.
- With several findings, tick them (or *Select all*) and *Keep N selected on purpose*: one step, and each is recorded on
  its own. One that blocks the page, was already reviewed, or is no longer there is skipped and said so. *Explain* under a
  finding says in plain words what it means and where it is.
- **Reopen** shows it as an open finding again.
- When the finding changes, a balloon it names changes (position, size, text, style, locks), or anything on the page
  that is not another balloon changes (regions, artwork, page style and typography, connections, layers), the
  decision is *kept earlier, changed since: look again*. Reopen it and keep it again if it is still intended.
- Each decision is saved as a new revision of the working draft, with the draft's history, undo and redo.

## What a decision is not

A kept finding **accepts no page and waives no check**. Its counts, the page status and the approval rules stay exactly
as they are, and the approval still asks the HUMAN to confirm the findings were checked. A review only records which
findings the HUMAN has looked at and meant. Approving a page with open findings is the HUMAN's right too: the approval
records them as acknowledged, not as fixed.

The review state is shown in the editor and in the agent's view. It is not part of an exported preview's `scene.json`
or of a review version's checks. A decision is part of the draft, though, so keeping or reopening a finding after a
review version was prepared makes a new revision, and a new review version is needed.

## The record

Decisions are kept in the draft state, under `lettering_review_decisions`:

```
{"<finding id>": {"fingerprint": "<hex>", "decision": "INTENTIONAL_FINDING_ONLY", "actor": "HUMAN_UI",
                  "page_acceptance": false, "validator_waiver": false}}
```

- The **finding id** is a digest of the finding's code, panel, the balloons it names, the region it is about, and its
  place among findings that share all of these. The same finding keeps its id while its wording or measurements
  change. When an earlier finding of the same kind goes away, the later ones get new ids, and their decisions are
  carried or shown as stale until the HUMAN looks at them again; none is shown as kept.
- The **fingerprint** is a digest of the finding as it is now, of the balloons it names and of the rest of the page
  except other balloons. A different fingerprint makes the decision stale. Font size and family overrides are kept for
  the whole page in one place, so changing them for any balloon makes every decision of the page stale.
- A decision of the HUMAN whose finding has gone away (the balloon was moved clear, for example) matches no finding
  any more and is listed with the carried ones.
- A decision counts only when **this draft's history** shows the HUMAN made it in the editor, with that id and
  fingerprint. Any other entry is **carried**: one that came with an imported page, was recorded by an earlier checker,
  or was written by hand. Carried entries are kept unchanged, listed in the editor and never shown as kept. The HUMAN
  can reopen (remove) them, and keep the finding again here.
- A review record of another form is never replaced; keeping a finding on such a page is refused.

## Agents

Only the HUMAN reviews, in the Studio. An editor command from an agent is refused with
`FINDING_REVIEW_IS_A_HUMAN_DECISION`, and there is no agent operation for it. An agent's undo or redo that would keep or
reopen a finding is refused the same way. An agent reads each finding's
`finding_id` and `review` state, and the page's `review` summary, in `lettering.show`.
