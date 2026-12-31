# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). Dates are when each version was made.

## [0.8.1] - 2026-12-31

First version published on GitHub. The skills and the hook script are the same as in 0.8.0.

### Added

- The MIT licence, with Glenn Willen's agreement.
- Installation straight from GitHub.
- Author, repository and keywords in the plugin manifest.
- Automated tests on Windows, macOS and Linux, and automated releases.
- This changelog and a contributing guide.

### Changed

- The marketplace is now called `session-continuity` (it was `session-continuity-local`).
- The hook tests moved from `plugin/hooks/` to `tests/`, so they are no longer installed with the plugin.

## [0.8.0] - 2026-12-28

### Added

- A `released` line in each worklog, so a new session can tell whether another session still holds it.
- Automatic copies of changed worklogs in `history/`, with the `history_keep` setting.
- A size limit for worklogs, flagged at session start, with the `worklog_limit_kb` setting. A handoff now trims the worklog and moves what it cuts to `archive/`.
- Worklogs record what is still running, what the user has approved, and which facts to re-check at pickup.

### Changed

- A pickup goes on to the next step without asking when the user had already approved that step before the handoff.
- A pickup reads the notes the worklog names, not all of the project's notes.
- The assumed context size can come from the size set for your other models, when they all have the same one.

### Fixed

- A session that had only picked up a worklog was treated as having handed off, so its compaction was not held.

## [0.7.0] - 2026-12-11

First version of this adaptation, based on session-continuity 0.6.4 by Glenn Willen ([@gwillen](https://github.com/gwillen)).
