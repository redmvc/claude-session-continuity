# Contributing

Bug reports and suggestions are welcome as [issues](https://github.com/redmvc/claude-session-continuity/issues). For a hook problem, include your operating system, your Claude Code version (`claude --version`) and your Python version. Worklogs can hold private project details, so check anything you paste from one.

## Layout

```
.claude-plugin/marketplace.json     makes this repository a plugin marketplace
plugin/                             the plugin; only this folder is installed
  .claude-plugin/plugin.json        name, version and description
  LICENSE                           a copy of the one at the top, installed with the plugin
  skills/handoff/SKILL.md           the /handoff instructions
  skills/pickup/SKILL.md            the /pickup instructions
  hooks/hooks.json                  hook registration for the plugin
  hooks/continuity_hooks.py         the hook script
tests/test_continuity_hooks.py      tests for the hook script
manual-install/settings-hooks.json  hook registration for an install by hand
optional/rules/scratchpad-usage.md  a rule about temporary files
optional/claude-notes-convention.md an in-project notes convention
```

`plugin/hooks/hooks.json` and `manual-install/settings-hooks.json` register the same five hooks with different paths. Change them together.

## Testing a change

Run the hook tests, which need only Python 3.8 or later and touch nothing under `~/.claude`:

```
python tests/test_continuity_hooks.py
```

Check the manifests:

```
claude plugin validate . --strict
claude plugin validate ./plugin --strict
```

Try the plugin in a live session without installing it:

```
claude --plugin-dir ./plugin
```

If you already have session-continuity installed by hand, its hooks will run as well as the plugin's.

The hook script uses only the standard library, and every hook must fail open: an error may never block a prompt or a compaction.

## Making a release

Installed copies update only when `version` changes, so every change to `plugin/` that should reach users needs a new version.

1. Set `version` in `plugin/.claude-plugin/plugin.json`.
2. Add a section for that version to `CHANGELOG.md`. It becomes the release notes.
3. Commit and push to `main`.
4. Run `claude plugin tag ./plugin --push`. It creates and pushes the tag `session-continuity--v<version>`.

The tag starts the release workflow, which runs the tests again and publishes the GitHub release.
