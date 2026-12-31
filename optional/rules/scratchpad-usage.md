# Scratchpad usage

The harness provides a session-scoped scratchpad directory for temporary files. It can disappear when the session ends, so treat it accordingly.

- Never store anything there that should last. If a file matters beyond the current session, it belongs in the project (or another durable home that suits its content) from the start.
- Watch for scratchpad files that outgrow "temporary": something gets rerun or updated repeatedly, becomes a maintained test suite or tool, or gets referred to in notes, worklogs or documentation. Any of those is the signal to promote it: work out the right durable place, following the project's conventions, and move it there.
- When promoting a file, make it location-independent first: no absolute paths to the project folder or to session-scoped directories.
- A durable file that refers to a scratchpad path is a red flag. Either the file it refers to should be promoted, or the reference should say how to recreate it.
