# Architecture

Everything runs on the user's computer. Two Python packages, two local web pages, two small Node.js scripts for drawing.

```text
Codex ── scripts/studio.ps1 ──┐
                              ▼
HUMAN ── browser ──► sandwich_studio (127.0.0.1) ──► the comic's folder
                              │
                              └─ starts, per page ─► sandwich_lettering (127.0.0.1) ──► pages/<PAGE>/
```

| Part | Responsibility |
|---|---|
| `sandwich_studio/server.py`, `web/` | the Studio, its HUMAN session, closing in order |
| `actions.py`, `agent` journal | the 66 operations Codex may ask for; every change is journaled |
| `connection.py` | the connection code: bound to project id, folder and program version |
| `decisions.py`, `sandwich_lettering/native.py` | requests to the HUMAN, and the confirmation window |
| `approvals.py` | review versions, SELECTED, FINAL: immutable, chained events |
| `review.py` | before, after and the sentence about the change |
| `story.py`, `work_orders.py`, `authoring.py`, `artwork.py` | story sources, work orders, pages, artwork |
| `upgrade.py`, `version.py` | side-by-side versions, snapshots, verification, rollback, identity |
| `launch.py`, `scripts/open-studio.ps1` | the double-click start |
| `workspace.py`, `sandwich_lettering/safe_files.py` | reading and writing project files safely |
| `sandwich_lettering/` | balloons, tails, text fitting, revisions, previews |

Principles: one writer per comic (a file lock); paths never leave the project; write once, then publish by rename; damaged or
changed files stop the work instead of being guessed; an agent asks and a HUMAN decides. The confirmation window is a
confirmation, not proof of who pressed it. The trust model and its limits: `../studio/SECURITY.md`.

The program folder never holds a comic, and a comic never holds the program.

## Codex

The contract is in the product: `../studio/AGENTS.md` (rules), `../studio/AGENT-ACTIONS.md` (operations),
`../studio/INSTALL-CODEX.md` (setup). Codex normally works with its usual sandbox, in the folder of the comic. It does not get
the HUMAN session and has no approving operation. A program with full access to the file system could bypass the Studio.
