# Reporting a problem with Codex

Codex can help you write a good bug report. It **prepares a cleaned draft**; **you** read it and submit it yourself in the
browser. During normal use and testing, Codex gets no GitHub account, no token and no permission to create issues or to
publish anything, and it never changes the program to make a problem go away.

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
Something in Sandwich Studio did not work. Help me write a bug report. Rules:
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
   Shorten long output to the lines that matter. If the problem cannot be described without such a thing, ask me first.
5. If you may write to "Sandwich feedback" beside my comic with your usual settings, save the draft there as
   "<date> <short title>.md". Otherwise show it to me in the chat. Then show me the whole draft and stop.
6. Never create the issue yourself, never sign in to GitHub, never send anything anywhere.
```

## Then

1. Read the whole draft yourself. Remove whatever you do not want to share. Codex can miss things.
2. Open **New issue → Bug report** in this repository, and copy the sections in.
3. The checkboxes at the end of the form are **your** confirmation that you read and cleaned it. They do not check the
   content.
4. Keep the draft as long as the issue is open. A developer may ask for more.

Feature requests work the same way, with the *Feature request* form.
