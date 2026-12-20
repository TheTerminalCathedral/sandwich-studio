# Installing and Operating Sandwich Studio with Google Antigravity

For Google Antigravity (App, IDE, or `agy` CLI) acting as Layer 2 (DID) for a HUMAN comic creator.
Follow `AGENTS.md` and `.agents/skills/sandwich-studio/SKILL.md` in the Sandwich Studio program
folder. Every command below runs on Windows 11 x64 with zero extra third-party dependencies.

## 1. Four-Place Layout & Antigravity Workspace Boundary

Sandwich Studio keeps the program and your comics separate in one **Studio home folder**:

```text
<Studio home folder>\
  sandwich-studio-<version>\     <- program folder (contains AGENTS.md, scripts\studio.ps1, .agents\skills\)
  My Comic\                      <- one comic project folder
  Sandwich backups\              <- backups
  Sandwich handoffs\             <- Layer 1 handoff packages
  Sandwich exports\              <- exported PDF / CBZ / PNG / JPEG
  ACTIVE_STUDIO.json             <- which installed version is active
```

**Important for Google Antigravity users:**
- Antigravity discovers `.agents/skills/` and `AGENTS.md` by walking **upward** from the active
  workspace folder, and restricts file/shell access outside the workspace unless permitted.
- **Recommended setup:** Open the **Studio home folder** as your Antigravity project/workspace
  (or grant Antigravity sibling-folder access to `sandwich-studio-<version>\`).
- **Exposing the portable skill:** The Studio program folder ships
  `sandwich-studio-<version>\.agents\skills\sandwich-studio\SKILL.md`. When working from the
  Studio home folder or a comic folder, either:
  1. Tell Antigravity in the Connect message (already included automatically) to read
     `AGENTS.md`, `AGENT-ACTIONS.md`, and `.agents/skills/sandwich-studio/SKILL.md` inside the
     program folder; or
  2. Copy `.agents\skills\sandwich-studio\SKILL.md` into `<Studio home folder>\.agents\skills\sandwich-studio\SKILL.md`
     so Antigravity discovers it automatically in every conversation under that home folder
     (update that copy after upgrading Studio).

## 2. Installing Sandwich Studio

Installation is identical to `INSTALL-CODEX.md`:

1. Verify prerequisites (`py -3.12 --version`, `node --version`, `npm --version`).
2. Verify the release ZIP SHA-256 against `SHA256SUMS.txt` and unpack into
   `<Studio home folder>\sandwich-studio-<version>\`.
3. From the unpacked program folder, verify the package before installing:
   ```powershell
   py -3.12 -B -m sandwich_studio upgrade verify-package --package . --expect-identity <identity>
   ```
4. Install locked Python and Node dependencies inside the program folder:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
   ```
5. Verify with the read-only doctor:
   ```powershell
   .venv\Scripts\python -m sandwich_studio doctor
   ```
6. Start Sandwich Studio once (`Start-Sandwich-Studio.cmd`) so the HUMAN can create or open their
   comic and press **Connect AI Assistant**.

## 3. Connecting Antigravity to One Comic

1. In the Studio browser, open **AI workspace -> Connect AI Assistant** and copy the message.
2. Paste it into your Antigravity conversation.
3. Antigravity runs `scripts\studio.ps1 --connection <CODE> status` from the comic folder, confirms
   the comic name and Studio version in one line, and waits for your instructions.

## 4. Image Generation Work Orders (Antigravity `image-generator` / Nano Banana)

Antigravity App provides built-in image generation and editing via its `image-generator` subagent
(powered by Nano Banana). Unlike OpenAI image tools that may return arbitrary pixel dimensions,
Nano Banana outputs `.jpg` files into the Antigravity artifact directory using fixed aspect-ratio
presets (for example `2:3`, which is +3.14% wider than the US Comic `477:738` page ratio).

- **`PAGE_ARTWORK_FROM_DIRECTION`, `COMPOSITION_PROPOSAL`, `CREATIVE_IMAGE`:** Pass the bound
  reference images and `WORK_ORDER.md` legend lines to `image-generator`, copy the saved `.jpg`
  (or convert to `.png`) into `cache/agent-results/<WID>/` with the required markdown/JSON record,
  then run `workorder.submit` and `workorder.validate`.
- **`PANEL_REPAIR` and `PAGE_REWORK`:** Use Studio's deterministic Pillow helpers so exact page
  pixel dimensions and untouched pixels are preserved with zero distortion:
  1. `workorder.prepare_crop id=<WID>` — prepares a model-friendly aspect-ratio crop (for
     `PANEL_REPAIR`) or neutral-grey padded canvas (for `PAGE_REWORK`) inside
     `cache/agent-crops/<WID>/`.
  2. Call `image-generator` with that prepared image and any bound character references, then
     copy the returned image into `cache/agent-crops/<WID>/`.
  3. `workorder.stitch_crop id=<WID> generated="cache/agent-crops/<WID>/<file>"` — checks aspect ratio,
     resamples cleanly with Lanczos, unpads/stitches back onto a copy of the bound page artwork at
     exact pixel dimensions, and writes the submission PNG into `cache/agent-results/<WID>/`.
  4. Run `workorder.submit` and `workorder.validate`.

## 5. Opt-In Decision Wakeup (Issue #67)

When you want Antigravity to resume automatically after you confirm a decision in the Studio Inbox:

1. In Studio (**AI workspace -> Connect AI Assistant**), turn ON
   **Wake connected assistant after decisions** (default is **OFF**).
2. After Antigravity files a decision request, it starts:
   ```powershell
   powershell -ExecutionPolicy Bypass -File "<program folder>\scripts\studio.ps1" --connection <CODE> wait-news --since <next> --timeout 300
   ```
   as a background task (`IsDaemon=False`) and ends its turn.
3. When you click **Confirm** (or **Decline** / **Request changes**) in Studio, `wait-news` exits
   immediately with a zero-authority hint and Antigravity wakes the exact same conversation.
4. Antigravity calls `decision.news` and `decision.show` to verify live state before continuing.
   Turning the toggle **OFF** (or closing Studio) immediately releases any waiting `wait-news`
   process so Studio shutdown and `upgrade close-studios` are never blocked.
