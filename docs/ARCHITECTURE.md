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
| `actions.py`, `agent` journal | the 144 operations an assistant may ask for; every change is journaled |
| `connection.py` | the connection code: bound to project id, folder and program version |
| `decisions.py`, `sandwich_lettering/native.py` | requests to the HUMAN, and the confirmation window |
| `approvals.py` | review versions, SELECTED, FINAL: immutable, chained events |
| `review.py` | before, after and the sentence about the change |
| `story.py`, `work_orders.py`, `authoring.py`, `artwork.py` | story sources, work orders, pages, artwork |
| `upgrade.py`, `version.py` | side-by-side versions, snapshots, verification, rollback, identity |
| `launch.py`, `scripts/open-studio.ps1` | the double-click start |
| `welcome.py`, `web/welcome.html`, `web/welcome.js` | the first page: create a new comic, or continue an existing one (127.0.0.1, same rules as the Studio) |
| `backup.py` | backup ZIPs of a whole comic, safe inspection, restore into a new folder, import of a folder from elsewhere |
| `handoff.py` | the handoff package for a new Layer 1 chat: recorded facts with their sources, cleaned of paths and codes; not a backup |
| `feedback.py` | the read-only check of a product feedback draft before Codex submits it: the creator's one-time permission, and private material it recognizes; no network |
| `layer1.py` | the fixed first messages for a Layer 1 chat: a new comic, or an existing one with a handoff package |
| `workspace.py`, `sandwich_lettering/safe_files.py` | reading and writing project files safely |
| `sandwich_lettering/` | balloons, tails, text fitting, revisions, previews |

Principles: one writer per comic (a file lock); paths never leave the project; write once, then publish by rename; damaged or
changed files stop the work instead of being guessed; an agent asks and a HUMAN decides. The confirmation window is a
confirmation, not proof of who pressed it. The trust model and its limits: `../studio/SECURITY.md`.

The program folder never holds a comic, and a comic never holds the program. Backups and handoff packages are kept
beside the comic (`Sandwich backups`, `Sandwich handoffs`), never inside it or the program. The new readers (backup,
handoff) only read a comic; a restore only creates a new folder. The Studio does not know or manage AI conversations: a
connection is bound to a comic, its folder and the program version.

## Codex

The contract is in the product: `../studio/AGENTS.md` (rules), `../studio/AGENT-ACTIONS.md` (operations),
`../studio/INSTALL-CODEX.md` (setup). Codex normally works with its usual sandbox, started in the home folder or the folder of the comic. It does not get
the HUMAN session and has no approving operation. A program with full access to the file system could bypass the Studio.
