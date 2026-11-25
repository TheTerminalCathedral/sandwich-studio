# Changelog and status

Nothing has been released. Earlier versions were private candidates and are not part of this history.

## 0.4.0-beta.1 (beta candidate, laboratory-qualified, not released)

Identity `6c5a3e3279c998cee1d0f921e6d71c1a4eb6a53cf327bc6e5b8c8a4c99989718`.

- **Connect Codex**: one message to paste; the connection is bound to one comic, its folder and the program version, and a
  wrong comic is refused before anything is changed.
- **Review**: before and after, one sentence about the change, then approve, change something or not now.
- **Double-click start** and *Close Studio*.
- Quieter screens; technical details under *Details*.
- FINAL references are optional and recorded as not given; research notes are shown and recorded separately from accepted
  warnings.
- The 66 agent operations are kept.

### Open findings

| | Severity | Finding |
|---|---|---|
| 1 | minor (0.4.0) | Ctrl+C during an agent operation, with the lettering editor closed, can end it: a preview is not saved, or a change **is saved but reported as failed**. The draft stays consistent |
| 2 | minor (0.4.0) | The sentence about the change can name a new stacking order or connection when nothing visible changed |
| 3 | minor (historical) | Recovery of a project of 0.3.2 after two crashes in a row has an unhandled edge case |
| 4 | minor (historical) | When a story source was confirmed but its event could not be written, the error misleadingly suggests that it was not |

Smaller observations: a second Ctrl+C ends at once and this is not documented; an artwork upload can begin while the
Studio closes; the words about a first version; two simultaneous requests to end the editor.

### Wording to update in the next version

The guides inside `studio/` are frozen with the candidate. They do not mention the later private pilots (README), one calls 0.2.0
the previous version, some still describe stopping with Ctrl+C next to *Close Studio*, and one test holds a literal
bidirectional control character that GitHub points out.

### Not verified

A real person and real Codex with this version; a double-click in Explorer; closing the console window, signing out or power
loss; network or cloud folders; another machine.
