---
name: handoff
description: "Save this session's state to files so a fresh session can take over, instead of relying on compaction. For use when the context is getting full, before /clear or /compact, or when wrapping up a work session. Sweeps the whole conversation for anything not yet recorded durably, writes the workstream's worklog, and brings the project's notes, documentation, task list and (where there is one) version control up to date. ONLY invoked by the user or at the user's direct request, never automatically."
---

# Session handoff

After a session ends, is cleared, or is compacted, the only things that reliably survive are files on disk. The goal of this command is that a fresh session, starting from nothing but the files, could pick this work up cleanly **and cheaply**. Judge every step against both halves of that test. Every line you leave in a file that is read at pickup is paid for by every later session, and once those files grow too large, sessions start skipping them, including the parts that mattered.

A handoff grants no new permissions. The user's and the project's standing rules keep applying while you do it: what needs asking first, what may be committed or pushed, what may be said in chat, which files are off limits. Where a step below conflicts with such a rule, the rule wins, and you say in the final report what you left undone because of it.

## 1. Find where this project keeps things

There are two kinds of knowledge to save, and they go to different places.

**Knowledge about the work** (what is in progress, what is done, what comes next) goes in a **worklog**: one file per workstream, kept outside the project on this machine. Step 4 covers it.

**Knowledge about the project** (how it is built, design decisions, durable gotchas, how the user wants things done here) goes wherever this project already keeps such notes. Use the first of these that applies, and do not start a second system next to one that exists:

1. Instructions already in your context (CLAUDE.md, rules files, the system prompt) name a place for notes. Follow them.
2. The project has a `claude-notes/` directory, or a single `claude-notes.md`. Use it, following the rules file that describes it.
3. This session has Claude Code's memory directory. Use it, following the memory rules in your context, including its rules about what is worth saving.
4. None of these. Put the project knowledge in the worklog for now under a heading "Project notes with no home yet", and tell the user in the final report so they can choose a convention.

## 2. Sweep the conversation for anything not yet recorded

Go back through the whole conversation, not only the recent part, and look for:

- **Decisions and their reasons**: what was chosen, what was rejected, and why.
- **What the user said about how they want things done**: corrections, preferences, feedback. Keep their words where the wording matters, and mark your own interpretations as yours.
- **What the user has approved that is not finished yet**, in their words, with its scope and any cost limit.
- **Constraints and gotchas** that were not obvious from the files and had to be learned the hard way.
- **The state of work in progress**: what is done, what is verified as opposed to merely written, what is untested, and the exact next steps.
- **Questions waiting on the user**, and answers the user gave that have not been acted on yet.
- **Dead ends** a later session could plausibly try again, and why they fail.
- **Working methods that proved unusually valuable**: a way of checking, testing or debugging that clearly shaped this session's results. Most sessions produce none, so do not invent one.
- **Things built outside the project**: scripts, tools and generated files in the scratchpad or another session-scoped folder. Version control cannot see these, so look in the scratchpad directly. Anything a later session would rerun instead of rewriting, or that the notes or worklog refer to, must move into the project now, wherever its conventions put such things. Remove absolute paths to session-scoped folders from it first.

Each item that exists only in the conversation or in a session-scoped file must be written somewhere durable before you finish:

- Work state goes in the worklog (step 4).
- Project knowledge goes in the project's notes (step 5).
- Facts for people using the project go in its README or other documentation (step 7).
- Observations about the user that reach beyond this project (general preferences, practices worth using elsewhere) have no home in a project. Name them in the final report and offer to write them where the user chooses, such as their user-level CLAUDE.md or a file in `~/.claude/rules/`. Do not write them there unasked.

Skip anything a reader could get from the files themselves or from version-control history. Recording that adds noise.

## 3. Check what is still running

Look; do not answer from memory. List this session's background tasks and agents with whatever tool shows them, and the operating system's processes for scripts this session or its agents started. A finished agent can leave worker processes behind.

- Stop what this session started and no longer needs.
- Leave alone what you did not start, and what the user asked to keep running.
- Record the rest under "Running now" in the worklog.

What happens to a running thing depends on how the user continues, so work it out for each one:

- After `/clear` in the same window, background agents and tasks normally stay attached, and their reports arrive in the cleared session.
- In a new session or window they do not: an agent's report cannot reach it, and the agent is lost when the old session closes. Only what it writes to a file can be picked up.
- A process started detached from the session keeps running either way.

## 4. Write the worklog

**Where.** The session-start context names the folder: "Worklog directory for this project: ...". If that line is absent, the folder is `~/.claude/session-continuity/worklogs/<key>/`, where `<key>` is the project's absolute path, lowercased on Windows, with every character outside `[A-Za-z0-9_-]` replaced by `-`. So `D:\My Project` gives `d--my-project`, and `/home/ana/api-server` gives `-home-ana-api-server`. Create the folder if it does not exist.

**Which file.** One file per workstream, `<slug>.md`, so two sessions working on different things in one project never collide. If this session picked up an existing worklog, update that one. If it started new work, create one with a short slug that names the work. If the session did no real work, skip this step; do not create an empty worklog.

**Check before overwriting.** Read the existing file in full first. If its `last_session_id` is not this session's, another session has taken it since. With `released: no`, that session holds it: tell the user instead of overwriting. With `released: yes`, it has handed off: fold your changes into what it wrote.

**Backups.** Do not make your own `.bak` copies. The hooks copy changed worklogs into `history/` beside them at each session start and when a handoff is asked for, and keep the newest few. If there is no `history/` folder because the hooks are not installed, keep one copy there yourself, named `<slug>.<UTC time as YYYYMMDD-HHMMSS>.md`.

**Frontmatter**, plain `key: value` lines between `---` markers:

```
---
workstream: <slug>
status: active
focus: <one plain line saying what this work is>
created: <UTC time, ISO 8601>
updated: <UTC time, ISO 8601>
last_session_id: <this session's id>
released: no
---
```

- `status` is `active`, `paused` if the work is being set aside, or `done` if it is finished. Done worklogs drop out of the list shown to new sessions.
- `focus` is shown to every new session in this project. Say what the work is, in at most 200 characters; the rest is cut off. State and next steps belong in the body.
- `last_session_id` is in the session-start context ("This session's id: ..."). If it is not there, try the `CLAUDE_CODE_SESSION_ID` environment variable in a shell command. If neither gives it, write `unknown`.
- `released` stays `no` until the last step of the handoff. It tells the next session whether the file is free to take.
- Take times from a command, not from feel.

**Body.** Rewrite it so it describes the work as it now stands, for a reader who has seen none of this conversation:

- **Focus**: what this work is and why it is being done.
- **State of play**: what is done; what is verified and how; what is written but untested.
- **Re-check at pickup**: every fact you rely on that can change without this session, such as a file the user edits, a program's saved state, whether something is open, a remote branch. For each, give the value, when you read it, and the command that reads it again. Do not state such a fact as settled anywhere else in the worklog.
- **Running now**: from step 3. For each: what it is and what it is for, its task or process id and command line, how to check on it, where its output goes, when it ends by itself, and whether it survives `/clear`, a new session, or both. If nothing is running, say so and say that you looked.
- **Approved by the user**: go-aheads not yet used up. For each: the user's exact words, the date, what they were answering, what the approval covers, any cost limit and what has been spent of it, and any condition ("once it is closed"). Record only what they said. A plan of yours they did not answer, or a remark that was not an answer, is not an approval. If there are none, say so.
- **Next steps**: in order, specific enough to start on without asking. Mark each one as covered by an approval above or as needing a go-ahead.
- **Open questions**: including anything waiting on the user.
- **Dead ends**: one or two lines each, what was tried and why it fails. Only those someone could plausibly try again.
- **Read at pickup**: the few files, or sections of files, the next session needs before it can start on the next steps. This list is what a pickup will actually read, so keep it short and exact.
- **Look up when needed**: other files worth knowing about, one line each, saying when to open it.
- **Open tasks**: a copy of any unfinished task-list items (step 6).
- **Unfinished changes**: anything left half done in the project's files, and why, so the next session does not misread it.

The worklog holds only the living state of the work. Something in it that has hardened into lasting project knowledge moves to the project's notes in step 5.

**Trim it.** Aim for under 24 KB, the point at which the session-start list flags it. Check the size with a command. Go through every section, not only the parts this session touched, and take out what the next steps no longer need:

- finished work, beyond a line saying it is finished and where the result is;
- dead ends nobody would now try, and the story behind those that stay;
- pointers a folder listing or a search would give just as well;
- methods and facts that are also in the project's notes.

Do not throw away what cannot be recovered from elsewhere: append it, under a dated heading, to `archive/<slug>.md` in the worklog folder, and name that file once under "Look up when needed". A pickup does not read the archive; it is there to be searched.

**If the worklog was already far over the limit when this session began**, do not attempt the whole trim now, with the context nearly full. Trim what this session touched, leave the file no larger than you found it, and put the size in the final report with an offer to do the trim as a job of its own.

## 5. Update the project's notes

Use the place found in step 1. Whatever it is:

- Read before you edit. Read the index or always-loaded file in full, and read in full every note you are going to change. Editing a note you have only partly read produces duplicates and contradictions. For a long file, check its length and keep reading until you have seen every line.
- Fix what this session made stale or found to be wrong.
- Fold this session's durable learnings into the note they belong to. Add a new note, with its index line, only for a new topic.
- **Change the line that covers the subject; do not append an entry for the session.** A note that grows by one dated entry per handoff turns into a diary that nobody can afford to read. If a learning confirms what a note already says, change nothing.
- **Keep the user's own words apart from your lessons.** What they said goes where it is read first. A lesson of yours goes in only if it would change what a later session does, written as a one- or two-line rule without the story behind it. Most sessions earn between none and three.
- **Keep what is always needed apart from what is looked up.** If a note is read at every pickup and holds reference material as well, put the reference material in a note of its own and say in the index when to open it. As a guide, everything a pickup reads, worklog included, should stay under about 80 KB.
- As with the worklog, do not start a large reorganisation of existing notes unasked. Report the size and offer it.

## 6. Review the task list

If this session has task or todo tools:

- Mark finished tasks finished.
- Copy the unfinished ones into the worklog with enough detail to resume without this conversation. The task list may not survive into the next session; the worklog copy is the durable one.

If it has none, list open work items in the worklog directly.

## 7. Update documentation the session made stale

If the project has a README, read it in full and correct anything this session's work made untrue: features, usage, architecture, commands to build or run. Do the same for any other document this session's work touched, such as a changelog or design document. If the project has none of these, skip the step; do not create them for the handoff's sake.

## 8. Check version control, if the project uses it

If the project is not under version control, skip this step.

Otherwise look at the working tree's status. Commit work that is in a committable state only if the project's conventions or the user's standing instructions have you make commits. Push only if they have you push. In every other case leave the tree as it is, and record in the worklog what is uncommitted and why, so a fresh session does not mistake it for abandoned work.

## 9. Final check, release and report

Ask yourself: if a fresh session started right now with only the files on disk, could it resume this work cleanly, avoid repeating this session's mistakes, and know what it is already allowed to do? If something is missing, go back and record it.

Then **release the worklog, as the very last write**: set `released: yes` and `updated` to the current time. Until then a new session sees that the handoff is not finished. If this session goes on working after the handoff, set `released` back to `no` first and hand off again at the end.

Then tell the user the handoff is complete, in one short paragraph: which worklog was written, which notes and documents were updated, anything from step 2 that has no durable home yet, and anything left undone because a standing rule required asking first. Add the size of the worklog, and of the pickup reading as a whole, if either is over its limit.

End by saying how to continue: run `/clear`, or start a new session in this project, and then run `/pickup`. If something is still running for which the two differ, say which to use and what the other would lose.
