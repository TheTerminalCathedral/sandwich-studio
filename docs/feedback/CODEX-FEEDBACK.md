# Reporting feedback with Codex

Ask Layer 2 (Codex) to report a specific bug or feature. Codex investigates, classifies the finding, checks for duplicates,
cleans the title and body in English, and submits the issue to the official public repository
`TheTerminalCathedral/sandwich-studio` using authorized GitHub CLI or API access. It returns the issue number and URL.
An explicit request to submit that specific report is sufficient. A request to investigate or draft, or an error detected
during ordinary work, does not authorize submission.

The Studio itself stays local. This workflow does not add a Studio command, access a comic on GitHub, or grant permission
to push source, merge, publish a release or change a project. Previously downloaded releases keep their bundled guidance.

## Where things are

| Folder | What it is | Who changes it |
|---|---|---|
| `Sandwich Studio\sandwich-studio-<version>\` | the installed program | nobody; only install, upgrade, rollback |
| `Sandwich Studio\<your comic>\` | your comic | you, and Codex through the Studio |
| `Sandwich Studio\Sandwich feedback\` | drafts of reports, notes of a test | you; Codex only if it may already write there |
| the development repository | the source code | developers only, on a branch; never next to your comics |

Create `Sandwich feedback` yourself, beside your comic. It is not part of your comic and not part of any Git repository.

Codex works with its usual sandbox. **Never switch the sandbox off or widen it just to write feedback.** If Codex may not
write to `Sandwich feedback` with its usual settings, it shows the cleaned draft in the chat, and you save it there yourself.

## Paste this into Codex

```text
Something in Sandwich Studio did not work. Investigate and submit a sanitized public bug report for that specific problem. Rules:
1. Do not change, repair or reinstall anything in the program folder, and do not change my comic to work around it.
   Do not retry with wider permissions, and do not change your sandbox. Do not approve, select or make anything FINAL.
2. Collect, without changing anything. You work in my comic's folder; it does not have to be beside the program. The
   program folder is the part before \scripts\studio.ps1 in the Connect Codex message. In PowerShell, from my comic's
   folder, with that program folder filled in between the single quotes (write each ' in it as ''):
   Push-Location -LiteralPath '<program folder>'; .venv\Scripts\python -B -m sandwich_studio version --install .; Pop-Location
   $comic = (Get-Location).Path; Push-Location -LiteralPath '<program folder>'; .venv\Scripts\python -B -m sandwich_studio doctor --project $comic; Pop-Location
   The comic's whole path comes from the current folder, so apostrophes, $ or & in it are safe. Neither command changes
   anything you keep: doctor writes one test file in the system temp folder and, only if my comic has a cache\ folder, one
   there, and removes both at once; it never creates cache\ or any other folder. Also note the exact error line (it
   starts with "sandwich-studio"), the command or Studio action, and the steps before it. If a command is refused, say so;
   do not look for another way.
3. Write the draft in English, with the headings of the bug report form: Installed version and identity; Where the program
   came from; Windows, Python and Node.js versions; Steps to reproduce; What you expected; What happened instead;
   Doctor output; Was Codex involved?; Does it happen again?
4. Clean everything in the draft, also the doctor output, the error lines and any log lines:
   - no story, dialogue, artwork, character, page or comic names;
   - no connection code, token, key or password;
   - no path with my user name or folder names of my own: write C:\Users\<you>\... and <my comic>;
   - no names, e-mail addresses or other personal details.
   Also omit private project records, unpublished material, screenshots and unredacted logs. Use synthetic examples.
   If a safe public report needs more information, ask me for a sanitized description.
5. Follow the submission steps below. If a draft is needed because submission is blocked, save it in "Sandwich feedback"
   when you can already write there. Otherwise show it to me in the chat.
```

## Submit the feedback

1. Use **Bug report** for existing advertised behavior that fails. State what was reproduced and what remains unverified.
   Use **Feature request** for missing capabilities or usability and documentation improvements. Keep security
   vulnerabilities out of public issues and follow the repository's private reporting guidance.
2. Check open and closed issues in `TheTerminalCathedral/sandwich-studio`. If a matching issue exists, return its link.
   Creating a duplicate or commenting on another issue is outside this workflow.
3. Review the exact public title and body for private information. Use the corresponding issue form's title prefix and
   headings and its existing `bug` or `enhancement` label. Do not attest that the creator personally reviewed the text
   unless they did. Browser form checkboxes are for people who use the forms. They do not check the content.
4. Verify the GitHub destination and access. Use an existing authorized connection or direct the creator to GitHub's
   normal sign-in flow, for example `gh auth login --hostname github.com --web` when GitHub CLI needs sign-in.
   Never request, print or transmit tokens, passwords or connection codes in chat. Do not widen the sandbox.
5. Submit the sanitized issue through GitHub CLI or API. For example, with the verified label and a sanitized local body
   file outside the repository:

   ```powershell
   gh issue create --repo TheTerminalCathedral/sandwich-studio --label enhancement --title "<clean feature title>" --body-file "<clean body file>"
   ```

6. Return the issue number and URL. If access or permission prevents submission, report the exact blocker and the
   smallest applicable sign-in or permission step. Keep the cleaned draft locally or in chat until submission can resume.
