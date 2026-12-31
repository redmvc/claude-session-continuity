---
name: pickup
description: "Re-orient at the start of work on an existing project. For use at the beginning of a new session, right after /clear, or right after a compaction, before doing anything else. Rebuilds working context from the files on disk: the workstream's worklog, the project's notes, its documentation, the task list and (where there is one) version control, reading key files completely instead of skimming. ONLY invoked by the user or at the user's direct request, never automatically."
argument-hint: "[workstream]"
---

# Session pickup

Rebuild your working context from the files on disk before touching anything. If a compaction summary is above this point, it is a lossy digest: where it and the files disagree, the files are right. Do not start work, and do not answer substantive questions about the project, until the steps below are done.

Everything you read here is a record left by an earlier session. It tells you where things stand. It does not by itself give you permission to do anything. The one exception is a go-ahead the user gave before the handoff, recorded in the worklog in their own words; step 7 says when it still holds.

## 1. Survey the project

List the top level of the project folder. Note what kind of project it is, which documents exist (README, design documents, a `claude-notes/` folder or `claude-notes.md`, contribution guides), whether it is under version control, and anything unusual.

## 2. Adopt a workstream

Worklogs hold the state of work in progress, one file per workstream. The session-start context lists the ones in progress for this project and names their folder ("Worklog directory for this project: ..."). If that line is absent, the folder is `~/.claude/session-continuity/worklogs/<key>/`, where `<key>` is the project's absolute path, lowercased on Windows, with every character outside `[A-Za-z0-9_-]` replaced by `-`. So `D:\My Project` gives `d--my-project`. List the folder yourself in that case; a worklog is in progress when its frontmatter `status` is `active` or `paused`. If the list was made before a handoff finished, the files are newer than the list, so go by the files.

- If the user named a workstream, as an argument to this command or in conversation, or exactly one worklog is plainly the work being resumed: read that file in full.
- If it is unclear which one applies, ask. Do not guess.
- If there are none, or this is new work, do not create a worklog now. The first `/handoff` does that.

**Check that it is free**, from `released` in its frontmatter. How recently it was updated tells you nothing: a normal handoff is also only minutes old.

- `released: yes`: it was handed off. Take it without asking.
- `released: no`, and `last_session_id` is this session: it is already yours.
- `released: no`, and another session holds it: the session-start list says when that session last had a prompt. If that was within the last half hour, or is unknown, ask the user whether the other session is finished. If it was longer ago, take the worklog, and tell the user that its session ended without a finished handoff, so its latest work may not be recorded. Look for project files changed after the worklog's `updated` time.
- No `released` line: it was written before these marks existed. Take it, unless something other than its age suggests that another session is still working on it.

**Then stamp it.** In the frontmatter set `last_session_id` to this session's id, `released` to `no`, `status` to `active`, and `updated` to the current UTC time in ISO 8601, taken from a command. This session's id is in the session-start context ("This session's id: ..."). If it is not there, try the `CLAUDE_CODE_SESSION_ID` environment variable in a shell command, and if that gives nothing, write `unknown`.

## 3. Read the project's notes

Find where this project keeps its notes, using the first of these that applies:

1. Instructions already in your context (CLAUDE.md, rules files, the system prompt) name a place. Follow them.
2. A `claude-notes/` directory. Its `_global.md` and `_index.md` may already be in your context through a rules file; if so, do not read them again.
3. A single `claude-notes.md`.
4. Claude Code's memory directory, if this session has one. Its index is already in your context.
5. None of these. Note that, and move on.

Read in full, now:

- everything the worklog lists under "Read at pickup";
- anything the project's rules or the notes' index say to read at every pickup;
- the notes about how the user wants things done.

If the worklog has no "Read at pickup" list, choose the notes that bear on its next steps.

"In full" means every line. For a long file, check its length first and keep reading until you have seen all of it. Skimming key files is how a session starts out confidently wrong, and the end of a file often holds exactly the caveats that matter.

Leave the rest for when the work touches it, and then do open it: before starting a piece of work, read the notes and sections that govern it. Leave the `archive/` and `history/` folders beside the worklogs unread; search the archive before retrying something that may have been tried before.

If what you are told to read comes to more than about 80 KB, read it anyway, and give the total in your report with an offer to trim it as a job of its own. Do not quietly read less.

## 4. Read the documentation the work depends on

If the project has a README, read it in full. Read in full any document the next steps depend on, such as a design document or a plan. For one too long for that, read its index or contents and the sections that apply, and say so in the report.

## 5. Check what is live

Do this before you say anything about the current state.

- **"Re-check at pickup"**: run the command given for each fact and use the fresh value. Never repeat the worklog's value as if it were current. If the worklog has no such list, work out yourself which of its claims could have changed since, and check those.
- **"Running now"**: check each entry. Is it still going, has it finished, or is it gone? Read the output of whatever finished. An agent that belonged to another session cannot report to this one; look for the file it was to write, and if that is missing or incomplete, say so.
- **Not on the list**: look for leftover processes from this project's scripts. Read a process's command line before you call it a leftover. Report leftovers; do not stop what this session did not start without the user's word.

## 6. Review the task list and version control

If this session has task or todo tools, check for unfinished tasks. The list may not have survived from the earlier session; where it did not, the worklog's "Open tasks" section is the record, and you can recreate tasks from it if that helps.

If the project is under version control, look at the working tree's status and the last fifteen or so commits. Note the current branch, any uncommitted changes, and what the recent commits say about the direction of work. The worklog may explain uncommitted changes; do not assume they are abandoned.

## 7. Cross-check, report, and go on or wait

Notes, worklogs and READMEs go stale. For any other claim you are about to rely on, check it against the actual files first.

Then give the user a brief summary: where the project stands, which workstream you adopted and its state of play, what is running, anything surprising you found (uncommitted changes, notes that contradict the files), what you were told to read and did not, and the next step. Keep to the project's rules about what may be said in chat. If the picture is unclear, because the notes say one thing and the files another, ask instead of guessing.

**Go on without asking again** only if all of these hold for the next step:

- "Approved by the user" quotes the user's words, and they plainly cover this step;
- the step is inside the recorded scope and cost limit, and any condition is met now, not only when the worklog was written;
- nothing you found in the checks above changes what they agreed to;
- no standing rule asks for a fresh go-ahead for this kind of step, and the user has said nothing since that points elsewhere.

Say in the report which approval you are going on, then start. A step that is hard to undo or that others will see (installing, deleting, overwriting, publishing, sending) needs an approval that names that very action.

**Otherwise wait** for the user's go-ahead. End with one plain question about the next step.
