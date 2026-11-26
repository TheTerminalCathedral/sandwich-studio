# Security

## Trust model

Sandwich Studio is a **local, single-user** program. It trusts the person at the computer and the operating-system
account it runs under. It does not try to protect you from other programs running as you.

- The Studio and the editor listen on **127.0.0.1 only**, on exclusively bound ports. There is no remote access and
  no external network listener.
- **HUMAN actions** (story appointment, work-order review / authorization / acceptance, page review approval,
  SELECTED, FINAL, withdrawal) need the Studio's per-start session token, the Studio's own `Origin` and a
  same-origin browser request, and a request may not name its own actor. The same holds for preparing work
  orders and review versions and for replacing artwork, which decide nothing. Every **decision** is also confirmed in a
  window that the Studio opens on your desktop and that names the exact decision; *Cancel* is the default and no answer
  means no. The same goes for unlocking a locked lettering property in the editor.
- **It is not identity verification.** The window blocks decisions made by a product command, a local web request or a web page.
  It does not stop a program that runs freely as you: such a program can control windows, run its own copy of this
  code, or rewrite your files. Only the operating system can stop that. Run an agent in its own sandbox, without full
  access, start the Studio yourself, and do not let an agent control your screen. The same limit holds for who made a
  draft edit in the editor: the record names the channel, not a person.
- **Connect Codex.** Every agent operation, and every plain command of `sandwich_studio` that changes a project's content, needs a connection code that the HUMAN
  made in the open Studio of that project. It is checked before the project is opened, recovered, locked or written, and again
  when the operation begins, and it fits one project id, one folder and one program version. The project keeps a hash, not the code. A wrong but valid project
  is therefore refused (`WRONG_PROJECT`). A copy, a restored backup or an imported folder is another place and needs a new
  *Connect Codex*. The project keeps up to 8 codes; older ones drop out. *End all connections* ends them at once; an operation already running is finished first. It prevents mistakes. It is not a password or an identity, gives no
  permission to decide anything, and does not stop a program that runs freely as you. `status` without a code only names the project.
  Two parts write derived font records without a connection: the font renewal that `UPGRADE.md` section 4 names (`qualify_faces`, only when the HUMAN asks for it) and the inner artwork check. They change no dialogue, draft or decision.
  The inner parts of the Studio (the lettering process and the raw channel of its editor) are bound to the same project and folder and refuse a request that does not name it; they are not commands for agents. (Starting a lettering editor by hand on a project opens that project, as before.) The `upgrade`
  commands do not use a connection: they change no content, and snapshot and switch only what the HUMAN names (a snapshot takes the project's writer lock).
- **Shown, acknowledged, approved** are recorded apart. Warnings must be ticked (`visual_findings_acknowledged`). Notes that the engine
  itself calls research are shown without a tick and recorded as shown (`research_notes_shown`), never as accepted. Findings that block stay blocking.
- Agents have their own channel (`AGENT-ACTIONS.md`) with its own per-start token in the project's `cache/`. It
  reaches the listed operations only, refuses browser requests, and has no operation that approves, authorizes,
  accepts, appoints or unlocks. It files requests; you answer them. What was done through them is in a hash-chained
  journal, with the HUMAN instruction the agent claims to follow, marked as not verified. The chain shows a changed
  entry; it cannot show that the newest entries were removed or that something was done another way.
- Files named in an agent operation must be in the project folder or the folder that holds it (a work-order result: in
  the project), and not links, network locations or another project.
- The plain commands (the CLI) have no command that approves, authorizes or accepts anything.

- **AI conversations.** The Studio cannot see, count or end an AI conversation, and it does not try to. A connection code
  is bound to a comic, not to a conversation: whoever has the code can use it on that comic while it is valid. *Continue
  with new AI chats* gives the comic's current code to a new Codex chat and ends nothing. To stop every conversation that
  has a code from working on the comic, press *End all connections*; then press *Connect Codex* for the conversation you
  want to keep. What protects the comic stays the same for every conversation: the comic, folder and version check before
  any write, one writer at a time (locks), refusing a stale revision or state, and decisions only by the HUMAN. Two agents on
  one comic are taken one after the other; the later one is refused if it works from an old revision.

## Backups and restore

- A backup is made only from the HUMAN's Studio (*Back up*, which holds the comic's writer lock while it reads) or by
  `backup make`, which takes that lock itself and refuses while the Studio or another command has the comic. It refuses a
  comic that holds a link or an interrupted write, reads each file once, and checks afterwards that nothing changed.
- A backup is opened as untrusted data. Before anything is unpacked it is refused if it is not a complete ZIP, if an entry
  has an absolute path, a drive, `..`, a backslash, a reserved Windows name, a forbidden or control character, a trailing dot
  or space, or a path over 240 characters, if an entry is a link, not an ordinary file or encrypted, if two names differ only
  in upper and lower case, if an entry is not in the manifest or a listed file is missing, if it is too large (over 20 000
  entries, 4 GiB in all, 1 GiB for one file, or compressed more than 200 to 1), if the manifest does not match, or if a newer
  version made it.
- A restore writes only into a new hidden folder, checks every file's SHA-256 and the whole comic (approval and FINAL chains
  included), and only then gives the folder its name in one step. It never merges, never overwrites and never changes the
  backup file. On any failure the hidden folder is removed. Restoring decides nothing: decisions come back as the records
  they were and are checked, not made.
- A handoff package is checked by the same rules when it is read (`handoff validate`), allows only its own file names, and
  is checked against its hashes.

## Files and paths

- Project paths are relative and must stay inside the project; `..`, absolute paths, symbolic links, junctions and
  (for bound assets, packages and results) hard links are refused.
- Imported files are size-bounded before reading, read once, and validated from those bytes; the hash recorded is
  the hash of the bytes used. Originals are never opened for writing.
- Writes are atomic: new bytes go into a new file with an unpredictable name, which then takes the place of the old entry.
  Nothing is written into a file that is already there, so a hard link planted in a project cannot turn a write into a write
  of another file. One exception: if a program keeps a journal from being replaced, the line is added in place, and only to
  a file that has this one name, is not a link and is where its path says. Below the project folder a symbolic link or junction is refused, also one
  that leads to another place in the same project. On Windows the folder is held during the write, so it cannot be exchanged
  between check and use. A lock file that is a link is refused. A file that only has a likely name is never removed to make room.
- This protects against what was planted in a project. A program that runs as you at the same time can change your files
  directly, and only the operating system can prevent that: give an agent its own account or sandbox (above).
- Interrupted writes are ignored, undone or completed on the next start. A file that is in use settles nothing: the step waits.
  Histories and records in a project are not signed. Whoever can write a project's files can also write its history.
- Decision, story and work-order journals are hash-chained and verified on every read.

## Pending changes

`sandwich-project.json` is the committed project; it is replaced in one step and binds the character catalog by hash. While
the catalog changes, `cache/PROJECT_COMMIT.next.json` waits beside it. That record has no authority: it can never bring a
change in, approve anything or take a lock. The only thing it can do is give back the catalog that the committed project itself binds,
proved by its hash. A record that is damaged, altered, forged, from another project or another program version is refused: it
changes nothing and is kept as `cache/PROJECT_COMMIT.set-aside-*.json` for you to look at. `upgrade verify` calls a project with such a
record a failure; afterwards `upgrade verify`, `status` and `doctor` name what was kept aside. When a catalog is taken back, the bytes and the record stay
as `cache/PROJECT_COMMIT.undone-*`. This does not stop a program that runs freely as you from rewriting the committed files
themselves (above); it stops a planted record from changing the project. A record cannot prove who wrote it. Steps that were interrupted
while a decision was copied to SELECTED or FINAL, a draft was saved or a preview was moved are held to the same rule: they may only finish or undo exactly what the
decision, the draft history or the preview already names, inside this project; an interrupted step of a recorded decision can also make its missing copy again (other bytes found there are kept in `prior_projections`);
anything else is refused and kept beside it (`REFUSED_*.json`, `commit.refused-*`, `commit.damaged-*`). A character catalog that does not match its
binding is not built on (`CHARACTER_CATALOG_ALTERED`).

## Untrusted content

Story packages, manuscripts, artwork metadata, work-order notes and results are **data**. They are never executed and
never interpreted as instructions. The Studio shows text as text (never as HTML), serves project files with a
sandboxing Content-Security-Policy and `nosniff`, and refuses Markdown images and links with a scheme, an absolute path or a parent path, and HTML tags
such as `script`, `img` and `iframe` in story packages.

## Secrets

The product reads no credentials, tokens or API keys and needs none. It makes no network requests when it runs
(installation downloads the locked packages once). No image provider is connected.

## Known limits

- Local HUMAN channel = not cryptographic identity (above).
- The SVG preview pipeline renders the product's own SVG only; artwork is embedded as an image.
- FINAL layout and QA references are optional and recorded as entered, not verified; FINAL does not mean ready for print.
- No independent security audit has been carried out. Report problems privately to the maintainer before any release.
