# The claude-notes convention (optional)

`/handoff` and `/pickup` use whatever notes a project already has. This file describes one convention a project can adopt when it has none: notes kept in the project itself, in a `claude-notes/` folder.

It suits a project under version control that is worked on from more than one machine or checkout, because the notes travel with the repository and show up in review. Claude Code's built-in memory is kept per machine and per project path, so it does not travel. A project that lives on one machine and already has useful memory gains little by switching.

Adopt it per project, and only when the user asks for it.

## Layout

- `claude-notes/_global.md`: notes that always matter. Loaded every session, so keep it terse.
- `claude-notes/_index.md`: one line per topic file, saying what it holds and when to read or edit it. Also loaded every session, also terse.
- `claude-notes/*.md`: the details, one file per topic, read when needed.
- `.claude/rules/include-notes.md`: a rules file that explains the convention and imports the two always-loaded files.

Content belongs in topic files; resist letting `_global.md` grow. The state of work in progress does not belong here at all. It goes in the worklog that `/handoff` writes.

## Setting it up in a project

Create `claude-notes/_global.md` and `claude-notes/_index.md`, then create `.claude/rules/include-notes.md` with the text below. Replace the last two lines with real import lines: an `@` immediately followed by the path. They are written as placeholders here so that nothing imports them from this file. Relative import paths resolve from the rules file, which is why they start with `../../`.

```
# Development notes (claude-notes/ convention)

This project keeps development notes in the `claude-notes/` directory:

- `claude-notes/_global.md`: always-relevant notes, imported below.
- `claude-notes/_index.md`: index of topic files, imported below. Read a topic file whenever its index line says it is relevant to the work at hand; read it in full before editing it.
- `claude-notes/*.md`: detailed notes, loaded on demand.

When recording new durable knowledge: put it in the matching topic file (or create a new one and add an index line), keep `_global.md` and `_index.md` terse, and prefer updating existing notes over duplicating them.

Use `claude-notes/` for project knowledge in place of the memory files that the Claude Code harness provides, because `claude-notes/` is checked into the project's repository and memory files are not.

`_global.md` and `_index.md` are always in the context through the imports below. If you edit them during a session, the copies at the start of the context go stale; your latest tool output has the current contents.

[import line for ../../claude-notes/_global.md]
[import line for ../../claude-notes/_index.md]
```

Add topic files only as real topics accumulate.

Two choices in that text are the adopting project's to make, so check them with the user: whether memory is set aside for project knowledge (as written), and whether Claude may edit the project's `CLAUDE.md`. The convention was designed for a setup where `CLAUDE.md` is reserved for the user's own edits, which is why the notes load through a rules file.

## A project with a single `claude-notes.md`

Work with the file as it is: read it from beginning to end before editing, fix stale content, add durable learnings. Offer to move it to the folder layout, but do not do so unasked.
