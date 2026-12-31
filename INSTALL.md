# Installing session-continuity

This note is written for a Claude Code session asked to install the package, and for the person it is working with. [README.md](README.md) says what the package does; read it first.

Installing changes the user's Claude Code setup for every project on the machine. Before changing anything, read the files you are about to install, tell the user which of the two routes below you intend to take and what it will change, and get their go-ahead. If the machine is managed by an organisation, its policy may forbid plugins or hooks; in that case install the two skills only (route B, steps 1 and 2).

## What has and has not been tested

As of 2026-12-31, on Windows 11 with Git Bash and Python 3.12:

- Tested: the hook script's test suite; both manifests with `claude plugin validate`; installing as a plugin from a local folder, with the session-start and prompt hooks firing.
- In daily use since 0.7.0: the by-hand route, with the hooks firing in live sessions.
- Not tested in a live session: macOS and Linux; Windows without Git Bash. The test suite is set up to run on macOS and Linux for every change on GitHub.

So verify after installing (last section), and report anything that does not behave as described.

## Updating

Route A: run `claude plugin marketplace update session-continuity`, then `claude plugin update session-continuity@session-continuity`, and start a new session.

Route B: copy the two skill folders and `continuity_hooks.py` over the installed ones (route B, steps 1 to 3). `settings.json` has needed no change since 0.7.0. Worklogs written by 0.7.0 work as they are; they gain a `released` line at their next pickup or handoff.

## Before either route

1. Check for Python 3.8 or later: `python --version`, and if that fails, `python3 --version`. On Windows, a `python` that only prints a pointer to the Microsoft Store is not an installed Python.
2. If you have a copy of this repository, run the tests from its top folder with whichever command worked:

   ```
   python tests/test_continuity_hooks.py
   ```

   The last line must be `ALL TESTS PASSED`. The tests use a temporary folder and touch nothing under `~/.claude`.

No Python: the hooks cannot run. Install the skills only (route B, steps 1 and 2). `/handoff` and `/pickup` work without the hooks; what is lost is the list of worklogs at session start, the context-fullness notice, and the hold on compaction.

## Route A: as a plugin

Two commands in a terminal:

```
claude plugin marketplace add redmvc/claude-session-continuity
claude plugin install session-continuity@session-continuity --scope user
```

In the VS Code extension the same can be done from the dialog that `/plugins` opens.

To install from a copy on disk instead, give the first command the path to this folder in place of `redmvc/claude-session-continuity`. Put the folder somewhere it can stay first, because the plugin may be read from there.

The commands are then `/handoff` and `/pickup`. If another command already uses one of those names, use the full name: `/session-continuity:handoff` or `/session-continuity:pickup`.

## Route B: by hand

Download or clone this repository, then:

1. Copy `plugin/skills/handoff/` to `~/.claude/skills/handoff/`.
2. Copy `plugin/skills/pickup/` to `~/.claude/skills/pickup/`.
3. Copy `plugin/hooks/continuity_hooks.py` to `~/.claude/session-continuity/hooks/continuity_hooks.py`.
4. Merge the `hooks` object from `manual-install/settings-hooks.json` into `~/.claude/settings.json`. Merge, do not replace: keep every key already in the file, and where an event already has hooks, append to its list. Show the user the resulting change before saving.

The commands are then `/handoff` and `/pickup`.

Use one route, not both, or every hook runs twice.

## Adjustments some machines need

**Windows without Git Bash.** The hook commands use `||`, which Windows PowerShell 5.1 cannot parse. Replace each command with the form that runs no shell, using whichever Python command worked above. For route A, install from a copy on disk and edit its `plugin/hooks/hooks.json` before installing:

```json
{
  "type": "command",
  "command": "python",
  "args": ["${CLAUDE_PLUGIN_ROOT}/hooks/continuity_hooks.py", "SessionStart"],
  "timeout": 10
}
```

For route B, use the absolute path to the copied script in place of the `${CLAUDE_PLUGIN_ROOT}` path. Change the event name in each of the five entries.

**An older Claude Code that rejects the hooks file.** `UserPromptExpansion` and `PostCompact` are the newest of the five events. Remove those two entries; neither is essential.

**Permission prompts when writing worklogs.** Worklogs are written under `~/.claude/session-continuity/worklogs/`, outside any project, so Claude Code may ask before each write. If the user wants to stop that, add an allow rule for edits under that folder to their settings. Check the permissions documentation for the rule syntax in the installed version, and add it only with the user's agreement.

## Optional extras

Neither is needed. Offer them; do not install them unasked.

- `optional/rules/scratchpad-usage.md`: copy to `~/.claude/rules/` to apply it in every project.
- `optional/claude-notes-convention.md`: a way to keep project notes inside a repository. It is adopted per project, and it replaces memory for project knowledge there, so it is a decision for the user each time.

## Verify

1. Start a new session in any project and ask Claude to quote the line in its context that begins `SESSION BOUNDARY`. If the hooks are running, it can. The line also carries the session's id.
2. Ask where the worklog directory for this project is. The answer should be a folder under `~/.claude/session-continuity/worklogs/`.
3. Check that `~/.claude/session-continuity/sessions/` now holds a log file for the session.

If none of that is there, the hooks are not firing. Run a hook by hand to see why, using the script's real path:

```
echo '{"session_id":"manual-test","cwd":".","source":"startup"}' | python /path/to/continuity_hooks.py SessionStart
```

It should print one line of JSON containing `SESSION BOUNDARY`.

The context-fullness notice assumes a context size, since hooks are not told the real one. When the first notice appears, compare the size it states with what Claude Code itself shows for the session. If they differ, set `context_window` in `~/.claude/session-continuity/config.json` (see README.md, "Settings").

## Removing it

- Route A: `claude plugin uninstall session-continuity@session-continuity`, then `claude plugin marketplace remove session-continuity`.
- Route B: delete the two skill folders, delete `~/.claude/session-continuity/hooks/`, and remove from `~/.claude/settings.json` the five hook entries whose command mentions `continuity_hooks.py`.

Worklogs stay in `~/.claude/session-continuity/worklogs/` either way. Delete that folder only if the user wants the saved work state gone.
