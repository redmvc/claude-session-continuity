# session-continuity

Hand work off to a fresh Claude Code session instead of compacting the old one.

Compaction replaces a long conversation with a summary, and the summary drops detail. This package takes the other route: before the context runs out, the session writes what it knows to files, and a new session rebuilds from those files.

## Install

In a Claude Code session:

```
/plugin install session-continuity --marketplace redmvc/claude-session-continuity
```

On a Claude Code version older than 2.1.275, run these two commands in a terminal instead:

```
claude plugin marketplace add redmvc/claude-session-continuity
claude plugin install session-continuity@session-continuity
```

Then start a new session. The hooks need Python 3.8 or later and, on Windows, [Git for Windows](https://git-scm.com/downloads/win). Without them the two commands still work.

[INSTALL.md](INSTALL.md) covers installing by hand, checking that it works, updating and removing it. You can also give Claude that file and ask it to do the installation.

## How you use it

1. Work as usual. When the context passes 60% full, a one-line notice appears and Claude suggests a handoff at the next natural stopping point.
2. Run `/handoff`. Claude goes back through the whole conversation, writes a **worklog** for the piece of work (state, what is running, what you have approved, next steps, open questions, dead ends), trims what is no longer needed, and brings the project's notes up to date.
3. Start a new session in the same project, or run `/clear`.
4. Run `/pickup`. The new session reads the worklog and the notes it names in full, checks them against the files, and reports where things stand. It then waits for your word, unless the next step is one you had already approved before the handoff.

You can ask for either step in plain words instead of typing the command. Neither runs on its own.

Installed as a plugin, the commands appear in the menu as `/session-continuity:handoff` and `/session-continuity:pickup`. The short names work too, unless another command already uses them.

## What goes where

| Kind of knowledge | Where it is kept |
|---|---|
| The state of work in progress | A worklog: `~/.claude/session-continuity/worklogs/<project>/<workstream>.md`, on this machine, outside the project |
| Lasting knowledge about the project | Wherever the project already keeps notes: a place its instructions name, a `claude-notes/` folder, or Claude Code's memory |
| Facts for people using the project | Its README and other documentation |

One worklog per workstream means two sessions on different work in one project do not overwrite each other. Worklogs stay out of the project folder, so nothing needs adding to `.gitignore` and nothing lands in a shared repository.

## Keeping it small

Everything a pickup reads is paid for by every session, so the skills aim for a worklog under 24 KB and under about 80 KB of pickup reading in all.

- A handoff trims the worklog. What it cuts and cannot be found elsewhere goes to `archive/<workstream>.md` beside the worklogs, which a pickup does not read.
- A worklog or note that is already far over the limit is reported, not reorganised unasked.

## Who holds a worklog

A worklog's `released` line is `yes` once a handoff is finished and `no` from the moment a session picks it up. A new session takes a released worklog without asking. It asks only if another session still holds it and had a prompt in the last half hour.

## What the hooks do

The two commands work without the hooks. The hooks add four things, and need Python 3.8 or later:

- **At session start**, the new session is told what kind of start this is (new process, resumed, cleared, compacted), its own session id, and which worklogs are in progress, with who holds each and whether it is over the size limit. You see only a count.
- **As the context fills**, a notice at 60%, then every 10% after. Above 85% Claude is told to suggest the handoff before starting anything large.
- **At session start and when a prompt mentions a handoff**, worklogs that changed are copied to `history/` beside them. The newest six copies of each are kept.
- **Before a compaction**, if work has been done since the last handoff, the compaction is held once with a message. Retry `/compact` to go ahead anyway. An automatic compaction is deferred at most once.

Every hook fails open: on any error it does nothing and lets the prompt or compaction through.

## Settings

Optional file `~/.claude/session-continuity/config.json`. Leave out any key to keep its default.

```json
{
  "nudge_percent": 60,
  "nudge_step": 10,
  "context_window": null,
  "worklog_limit_kb": 24,
  "history_keep": 6,
  "gate": "block"
}
```

- `nudge_percent`: the first level at which to suggest a handoff. `0` turns the notices off.
- `nudge_step`: repeat every this many percent after the first.
- `context_window`: the context size in tokens. Hooks are not told the real size. With `null` it is taken from `autoCompactWindow` for the model in `~/.claude/settings.json`, then the `CLAUDE_CODE_AUTO_COMPACT_WINDOW` environment variable, then the size that file gives your other models if they all have the same one, then 200,000. Each notice states the size it assumed; if that is wrong, set it here.
- `worklog_limit_kb`: the size above which the list at session start flags a worklog. `0` turns that off.
- `history_keep`: how many automatic copies to keep of each worklog. `0` turns copying off.
- `gate`: `"block"` holds a compaction once, `"warn"` lets it through with a message, `"off"` does nothing.

## What is recorded

Under `~/.claude/session-continuity/sessions/` the hooks keep one small log per session: the time and kind of each event (a prompt, a handoff, a compaction, a notice). The text of prompts is never stored. Logs older than 30 days are deleted. Nothing is sent anywhere.

The copies in `worklogs/<project>/history/` are whole worklogs, so they hold whatever the worklogs hold.

## Limits

- The fullness notice reads token counts from Claude Code's transcript file, which is an internal format. If it changes, the notices stop without an error. Nothing else depends on it.
- A session cannot start its successor. Opening the new session and running `/pickup` is a manual step.
- The hooks can see that a handoff happened, not whether it was a good one.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the repository layout, the tests and how releases are made. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Credits and licence

Adapted from session-continuity 0.6.4 by Glenn Willen ([@gwillen](https://github.com/gwillen)), which is where the handoff and pickup commands, the worklogs and the compaction hold come from. The two files in `optional/` are adapted from notes in the same original set.

Both versions were written largely by Claude: the original working with Glenn, and this adaptation working with Red Magnos.

Released under the [MIT licence](LICENSE).
