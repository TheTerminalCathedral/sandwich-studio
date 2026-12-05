# Privacy

- **Your comic stays on your computer.** All story text, artwork, lettering, revisions and decisions are stored in
  your project folder. Nothing is uploaded by the product.
- **No telemetry, no accounts, no analytics.** The product contacts no server when it runs. Installation downloads
  packages from PyPI and npm once.
- **What is recorded locally:** imported file names (name only, not the folder) and hashes in `assets/IMPORTS.jsonl`;
  timestamps and actor labels (`HUMAN`, `CLI_AGENT`, …) in decision, story and work-order journals; what you told an agent to do, in the words it
  passed on, with the arguments (`reviews/agent-actions/`), and what it asked you to decide, which can hold dialogue and
  notes (`reviews/decision-requests/`); an editor log in `cache/`; the local editor URL and process id in `pages/<PAGE_ID>/SERVICE_SESSION.json`. Exports contain no absolute paths.
- **Codex and Layer 1 are separate services** with their own terms. Whatever you paste into a Layer 1 conversation or
  give to Codex is handled by those services, not by Sandwich Studio. Codex reads files in the folders you let it work
  in, so keep private material you do not want it to see outside those folders.
- **Sharing a project** shares everything in it, including history. Copy only what you want to share.
- **A backup holds the whole comic**: story, characters, pages, artwork, lettering, revisions, work orders, your decisions
  and their history, the agent journal and what agents asked you. Only `cache/` and a few files the program makes again
  are left out. Treat a backup `.zip` like the comic itself. It is written into `Sandwich backups` and goes nowhere else. To check it
  before it is reported as made, it is unpacked once into a hidden folder beside it (or, when the paths would be too long
  there, in your own system temporary folder), which is removed at once; one that cannot be removed at once stays marked
  and is removed by the next backup or restore in that folder.
- **A handoff package** (for a new Layer 1 chat) holds what is recorded about the comic, not the comic: its name and id,
  the Studio version, the story title and source, characters (names and roles; descriptions only with the story text),
  pages in order with their SELECTED and FINAL records, the creative documents with their current versions (titles and
  labels), work orders and open decision requests. Only if you tick them: the text of the appointed story source, the
  text of the current version of each creative document, and one review picture per page (at most 2 MB each, without text or time data in the
  file). It never holds artwork files, fonts, lettering drafts, saved previews, `cache/`, connection codes, the agent
  journal, logs, tokens, keys or passwords, or the absolute paths of your computer: every text in it is cleaned of paths,
  connection codes and common token patterns. You see each file before it is made. It is not a backup.
- **Nothing is uploaded.** Backups and handoff packages are files on your computer. You decide whether to attach a
  package to a chat; that chat service then handles it under its own terms.

## Your content

- Sandwich Studio's software licence (Apache-2.0, `LICENSE_POLICY.md`) is about the **program**. It does
  not license, claim or publish anything you make with it.
- Your manuscripts, characters, dialogue, artwork, project data, drafts, SELECTED pages and FINAL pages stay in
  your project folder. Using the Studio does not require you to publish them or to license them openly.
- Services you use alongside the Studio (your Layer 1 assistant, Codex, any image tool) have their own terms, which
  may say something about what you send them or what they produce. Read them.
- Whether AI-assisted material can be protected by copyright differs between countries. The Studio makes no promise
  about ownership of AI-generated material.
- You do not have to credit Sandwich Studio on comics you make with it. (The software licence's notice rules apply
  to copies of the software, not to your work.)
- Projects you keep private stay private: nothing in the Studio uploads or shares them.
