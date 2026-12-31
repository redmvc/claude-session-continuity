#!/usr/bin/env python3
"""Tests for continuity_hooks.py.

Runs the hook script as a subprocess the way Claude Code would (event name
on argv, payload on stdin), against a temporary folder, so nothing under the
real ~/.claude is read or written. Time-dependent gate cases are set up by
writing crafted event logs directly.

Usage: python tests/test_continuity_hooks.py     (python3 on macOS and Linux)
"""

import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS_DIR = os.path.join(os.path.dirname(HERE), "plugin", "hooks")
HOOK = os.path.join(HOOKS_DIR, "continuity_hooks.py")
sys.path.insert(0, HOOKS_DIR)
sys.dont_write_bytecode = True  # keep __pycache__ out of the plugin folder
import continuity_hooks  # noqa: E402  (for project_key only)

failures = []


def check(condition, label):
    print(("PASS  " if condition else "FAIL  ") + label)
    if not condition:
        failures.append(label)


def run_hook(data_dir, event, payload):
    env = {**os.environ,
           "SESSION_CONTINUITY_HOME": data_dir,
           "CLAUDE_CONFIG_DIR": os.path.join(data_dir, "claude")}
    env.pop("CLAUDE_PROJECT_DIR", None)
    env.pop("CLAUDE_CODE_AUTO_COMPACT_WINDOW", None)
    result = subprocess.run(
        [sys.executable, HOOK, event], input=json.dumps(payload),
        capture_output=True, text=True, env=env,
    )
    check(result.returncode == 0, f"{event} exits 0 (stderr: {result.stderr!r})")
    return json.loads(result.stdout)


def log_path(data_dir, session_id):
    return os.path.join(data_dir, "sessions", f"session-{session_id}.jsonl")


def events_of(data_dir, session_id):
    with open(log_path(data_dir, session_id), encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def write_events(data_dir, session_id, events):
    os.makedirs(os.path.join(data_dir, "sessions"), exist_ok=True)
    with open(log_path(data_dir, session_id), "w", encoding="utf-8") as f:
        f.writelines(json.dumps(e) + "\n" for e in events)


def precompact(data_dir, session_id, trigger="manual", cwd="/fake/gate-project"):
    return run_hook(data_dir, "PreCompact",
                    {"session_id": session_id, "trigger": trigger, "cwd": cwd})


def write_worklog(data_dir, cwd, slug, status, focus, session="abcdef1234567890",
                  released=None, body=""):
    directory = os.path.join(data_dir, "worklogs", continuity_hooks.project_key(cwd))
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, f"{slug}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"---\nworkstream: {slug}\nstatus: {status}\nfocus: {focus}\n"
                f"last_session_id: {session}\n"
                + (f"released: {released}\n" if released else "")
                + f"---\n\n## State of play\n{body}")
    return path


def write_transcript(data_dir, name, tokens, model="test-model"):
    path = os.path.join(data_dir, f"{name}.jsonl")
    entries = [
        {"type": "user", "message": {"role": "user", "content": "hi"}},
        {"type": "assistant", "message": {"model": model, "usage": {
            "input_tokens": 10, "cache_read_input_tokens": tokens - 110,
            "cache_creation_input_tokens": 50, "output_tokens": 50}}},
        # A subagent's reply must not be mistaken for the main conversation.
        {"type": "assistant", "isSidechain": True, "message": {"model": model, "usage": {
            "input_tokens": 999_999, "output_tokens": 1}}},
        {"type": "user", "message": {"role": "user", "content": "next"}},
    ]
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(e) + "\n" for e in entries)
    return path


def prompt(data_dir, sid, text="do some work", transcript=None):
    payload = {"session_id": sid, "prompt": text}
    if transcript:
        payload["transcript_path"] = transcript
    return run_hook(data_dir, "UserPromptSubmit", payload)


def test_project_key():
    key = continuity_hooks.project_key
    check(key("/home/me/My Project/") == ("-home-me-my-project" if os.name == "nt"
                                         else "-home-me-My-Project"),
          "project key replaces odd characters and drops a trailing slash")
    if os.name == "nt":
        check(key("D:\\Some Folder") == key("d:\\some folder") == "d--some-folder",
              "project key ignores drive-letter and path case on Windows")


def test_classification(data_dir):
    sid = "classify"
    for text in ["hello there", "/handoff", "/session-continuity:handoff",
                 "/compact focus on the refactor"]:
        prompt(data_dir, sid, text)
    run_hook(data_dir, "UserPromptExpansion",
             {"session_id": sid, "command_name": "handoff"})
    events = events_of(data_dir, sid)
    kinds = [e["kind"] for e in events]
    check(kinds == ["prompt", "handoff_prompt", "handoff_prompt", "compact_prompt",
                    "handoff_expansion"], f"classification kinds: {kinds}")
    check("hello" not in json.dumps(events), "prompt text is not stored")


def test_no_handoff_then_retry(data_dir):
    sid = "no-handoff"
    prompt(data_dir, sid)
    first = precompact(data_dir, sid)
    check(first.get("decision") == "block", "no handoff: first compaction blocked")
    check("no handoff recorded" in first.get("reason", ""), "block reason mentions no handoff")
    second = precompact(data_dir, sid)
    check("decision" not in second and "systemMessage" in second,
          "no handoff: immediate retry allowed")
    check("previous block" in second["systemMessage"], "retry reason mentions previous block")


def test_current_handoff_allows(data_dir):
    sid = "handoff-current"
    now = time.time()
    write_events(data_dir, sid, [
        {"ts": now - 7200, "kind": "prompt"},
        {"ts": now - 3600, "kind": "handoff_prompt"},
        {"ts": now - 3599, "kind": "prompt"},  # within fuzz of the handoff: not work
        {"ts": now - 3500, "kind": "compact_prompt"},  # never counts
    ])
    verdict = precompact(data_dir, sid)
    check("systemMessage" in verdict and "no user prompts since" in verdict["systemMessage"],
          "old handoff with no work after it: allowed")


def test_stale_handoff_blocks(data_dir):
    sid = "handoff-stale"
    now = time.time()
    write_events(data_dir, sid, [
        {"ts": now - 3600, "kind": "handoff_prompt"},
        {"ts": now - 1800, "kind": "prompt"},
    ])
    verdict = precompact(data_dir, sid, trigger="auto")
    check(verdict.get("decision") == "block", "work after handoff: blocked")
    check("1 user prompt(s)" in verdict.get("reason", ""), "block reason counts prompts")
    check("(auto)" in verdict.get("reason", ""), "block reason includes trigger")


def test_grace_window_allows(data_dir):
    sid = "handoff-grace"
    now = time.time()
    write_events(data_dir, sid, [
        {"ts": now - 30, "kind": "handoff_prompt"},
        {"ts": now - 10, "kind": "prompt"},  # work, but handoff was <60s ago
    ])
    verdict = precompact(data_dir, sid)
    check("systemMessage" in verdict and "only" in verdict["systemMessage"],
          "work after handoff but within 60s grace: allowed")


def test_stale_block_does_not_pass(data_dir):
    sid = "block-stale"
    now = time.time()
    write_events(data_dir, sid, [
        {"ts": now - 3600, "kind": "block"},
        {"ts": now - 1800, "kind": "prompt"},
    ])
    verdict = precompact(data_dir, sid)
    check(verdict.get("decision") == "block", "old block + work since: blocks again")


def test_worklog_counts_as_handoff(data_dir):
    """A handoff asked for in plain words leaves no typed command, only a
    worklog stamped with this session's id."""
    cwd = "/fake/plain-words"
    now = time.time()
    for sid in ("plain-mine", "plain-other"):
        write_events(data_dir, sid, [{"ts": now - 3600, "kind": "prompt"}])
    write_worklog(data_dir, cwd, "feature", "active", "x", session="plain-mine")
    mine = precompact(data_dir, "plain-mine", cwd=cwd)
    check("decision" not in mine, "worklog stamped by this session: allowed")
    other = precompact(data_dir, "plain-other", cwd=cwd)
    check(other.get("decision") == "block",
          "worklog stamped by a different session: still blocked")


def test_gate_modes(data_dir):
    config = os.path.join(data_dir, "config.json")
    try:
        for mode, sid in (("warn", "mode-warn"), ("off", "mode-off")):
            with open(config, "w", encoding="utf-8") as f:
                json.dump({"gate": mode}, f)
            prompt(data_dir, sid)
            verdict = precompact(data_dir, sid)
            check("decision" not in verdict, f"gate {mode!r}: never blocks")
            check(("systemMessage" in verdict) == (mode == "warn"),
                  f"gate {mode!r}: {'says so' if mode == 'warn' else 'stays silent'}")
    finally:
        os.remove(config)


def context_of(result):
    return result.get("hookSpecificOutput", {}).get("additionalContext", "")


def test_worklog_menu_empty(data_dir):
    cwd = "/fake/empty-project"
    result = run_hook(data_dir, "SessionStart",
                      {"session_id": "menu-empty", "cwd": cwd, "source": "clear"})
    context = context_of(result)
    expected_dir = os.path.join(data_dir, "worklogs", continuity_hooks.project_key(cwd))
    check(expected_dir in context, "empty menu names the worklog directory")
    check("No workstreams in progress" in context, "empty menu says no workstreams")
    check("SESSION BOUNDARY (source=clear)" in context and "menu-empty" in context,
          "menu leads with the session boundary line (source + session id)")
    check("systemMessage" not in result, "nothing in progress: the user sees nothing")
    check(not os.path.isdir(expected_dir),
          "reading the menu does NOT create the worklog directory")
    for source, tell in (("resume", "NEW process"), ("compact", "lossy summary")):
        text = context_of(run_hook(
            data_dir, "SessionStart",
            {"session_id": f"menu-{source}", "cwd": cwd, "source": source}))
        check(f"SESSION BOUNDARY (source={source})" in text and tell in text,
              f"{source} boundary is described")


def test_worklog_menu_lists_in_progress(data_dir):
    cwd = "/fake/project"
    old = write_worklog(data_dir, cwd, "old-active", "active", "older workstream")
    write_worklog(data_dir, cwd, "finished", "done", "completed work")
    write_worklog(data_dir, cwd, "fresh-paused", "paused", "newer workstream")
    with open(os.path.join(os.path.dirname(old), "garbage.md"), "w") as f:
        f.write("no frontmatter at all")
    os.utime(old, (time.time() - 7200, time.time() - 7200))
    result = run_hook(data_dir, "SessionStart",
                      {"session_id": "menu-full", "cwd": cwd, "source": "startup"})
    context = context_of(result)
    check("fresh-paused" in context and "old-active" in context,
          "menu lists active and paused worklogs")
    check("finished" not in context, "menu omits done worklogs")
    check("garbage" not in context, "menu omits unparseable worklogs")
    check(context.index("fresh-paused") < context.index("old-active"),
          "menu sorts newest first")
    check("2h ago" in context, "menu shows humanized age")
    check("last session abcdef12" in context, "menu shows truncated last session id")
    shown_to_user = result.get("systemMessage", "")
    check("2 worklogs in progress" in shown_to_user, "the user is told how many")
    check("fresh-paused" not in shown_to_user and "newer workstream" not in shown_to_user,
          "the user-visible line carries no worklog names or focus text")


def start(data_dir, cwd, sid):
    return context_of(run_hook(data_dir, "SessionStart",
                               {"session_id": sid, "cwd": cwd, "source": "startup"}))


def test_release_marks(data_dir):
    cwd = "/fake/release"
    now = time.time()
    write_events(data_dir, "live-owner", [{"ts": now - 300, "kind": "prompt"}])
    write_worklog(data_dir, cwd, "free", "active", "x", released="yes")
    write_worklog(data_dir, cwd, "taken", "active", "x", session="live-owner",
                  released="no")
    write_worklog(data_dir, cwd, "orphan", "active", "x", session="never-seen",
                  released="no")
    write_worklog(data_dir, cwd, "mine", "active", "x", session="me", released="no")
    write_worklog(data_dir, cwd, "older", "active", "x")
    lines = {line[2:].split(" ")[0]: line for line in
             start(data_dir, cwd, "me").splitlines() if line.startswith("- ")}
    check("released, free to pick up" in lines["free"], "a released worklog is free")
    check("NOT released" in lines["taken"] and "last prompt was 5m ago" in lines["taken"],
          "a held worklog shows when its session last had a prompt")
    check("at an unknown time" in lines["orphan"], "a holder with no log is said so")
    check("held by this session" in lines["mine"], "one's own worklog is not a warning")
    check("no release mark" in lines["older"], "a worklog from before the marks is said so")


def test_pickup_stamp_is_not_a_handoff(data_dir):
    cwd = "/fake/pickup-stamp"
    now = time.time()
    for sid, mark in (("stamp-pickup", "no"), ("stamp-handoff", "yes")):
        write_events(data_dir, sid, [{"ts": now - 3600, "kind": "prompt"}])
        write_worklog(data_dir, cwd, sid, "active", "x", session=sid, released=mark)
    check(precompact(data_dir, "stamp-pickup", cwd=cwd).get("decision") == "block",
          "a worklog only picked up does not count as a handoff")
    check("decision" not in precompact(data_dir, "stamp-handoff", cwd=cwd),
          "a worklog released by this session counts as a handoff")


def test_menu_limits(data_dir):
    cwd = "/fake/limits"
    write_worklog(data_dir, cwd, "big", "active", "f" * 500, body="x" * (30 * 1024 - 600))
    write_worklog(data_dir, cwd, "small", "active", "short focus")
    text = start(data_dir, cwd, "limits")
    check("30 KB: over the 24 KB limit" in text, "an oversized worklog is flagged")
    check(text.count("over the") == 1, "a small worklog is not flagged")
    check("f" * 200 + "..." in text and "f" * 201 not in text, "a long focus is cut")
    check("short focus" in text and "short focus..." not in text, "a short focus is whole")


def test_history(data_dir):
    cwd = "/fake/history"
    path = write_worklog(data_dir, cwd, "work", "active", "x", body="v0")
    write_worklog(data_dir, cwd, "work.more", "active", "x", body="other slug")
    history = os.path.join(os.path.dirname(path), "history")

    def copies():
        return sorted(n for n in os.listdir(history)
                      if n.startswith("work.") and not n.startswith("work.more"))

    start(data_dir, cwd, "h1")
    check(len(copies()) == 1, "session start copies a worklog")
    start(data_dir, cwd, "h2")
    check(len(copies()) == 1, "an unchanged worklog is not copied again")
    with open(os.path.join(history, copies()[0]), "rb") as a, open(path, "rb") as b:
        check(a.read() == b.read(), "the copy equals the worklog")

    for name in copies():
        os.remove(os.path.join(history, name))
    for day in range(1, 9):
        with open(os.path.join(history, f"work.202601{day:02d}-000000.md"), "w") as f:
            f.write(str(day))
    for name in ("work.202601-notes.md", "keep-me.txt"):
        with open(os.path.join(history, name), "w") as f:
            f.write("not ours")
    payload = {"session_id": "h3", "cwd": cwd, "prompt": "yeah let's do a handoff"}
    run_hook(data_dir, "UserPromptSubmit", payload)
    ours = [n for n in copies() if "notes" not in n]
    check(len(ours) == 6 and "work.20260108-000000.md" in ours
          and "work.20260103-000000.md" not in ours,
          "a handoff asked for in plain words copies, and the newest six stay")
    check(os.path.exists(os.path.join(history, "work.202601-notes.md"))
          and os.path.exists(os.path.join(history, "keep-me.txt")),
          "files the hook did not name are left alone")
    check(any(n.startswith("work.more.") for n in os.listdir(history)),
          "a slug that starts with another slug keeps its own copies")

    with open(path, "a", encoding="utf-8") as f:
        f.write("changed")
    before = sorted(os.listdir(history))
    run_hook(data_dir, "UserPromptSubmit", {**payload, "prompt": "carry on please"})
    check(sorted(os.listdir(history)) == before, "an ordinary prompt copies nothing")
    config = os.path.join(data_dir, "config.json")
    try:
        with open(config, "w", encoding="utf-8") as f:
            json.dump({"history_keep": 0, "worklog_limit_kb": 0}, f)
        start(data_dir, cwd, "h4")
        check(sorted(os.listdir(history)) == before, "history_keep 0 turns copying off")
    finally:
        os.remove(config)


def test_handoff_words():
    found = continuity_hooks.HANDOFF_WORDS.search
    for text in ("let's do a handoff", "do the hand-off now", "hand this off",
                 "we can hand off", "handing it off"):
        check(found(text), f"recognised as about a handoff: {text!r}")
    for text in ("pick it up", "on the other hand, offer both", "handle it"):
        check(not found(text), f"not about a handoff: {text!r}")


def test_context_nudge(data_dir):
    sid = "nudge"
    # No settings.json in the temp config dir, so the window is the 200k default.
    quiet = prompt(data_dir, sid, transcript=write_transcript(data_dir, "t-low", 100_000))
    check(quiet == {}, "50% full: no nudge")
    first = prompt(data_dir, sid, transcript=write_transcript(data_dir, "t-mid", 130_000))
    check("65% full" in first.get("systemMessage", ""), "65% full: the user is told")
    check("natural stopping point" in context_of(first), "65% full: the model is told")
    check("130k of an assumed 200k" in context_of(first), "nudge states the numbers it used")
    again = prompt(data_dir, sid, transcript=write_transcript(data_dir, "t-mid2", 135_000))
    check(again == {}, "same level again: no repeat")
    higher = prompt(data_dir, sid, transcript=write_transcript(data_dir, "t-high", 175_000))
    check("nearly full" in context_of(higher), "87% full: nudged again, more firmly")
    run_hook(data_dir, "PostCompact", {"session_id": sid})
    after = prompt(data_dir, sid, transcript=write_transcript(data_dir, "t-after", 130_000))
    check("systemMessage" in after, "levels reset after a compaction")
    missing = prompt(data_dir, "nudge-none",
                     transcript=os.path.join(data_dir, "no-such-file.jsonl"))
    check(missing == {}, "unreadable transcript: silent")


def test_context_window_sources(data_dir):
    transcript = write_transcript(data_dir, "t-window", 130_000, model="big-model")
    settings_dir = os.path.join(data_dir, "claude")
    os.makedirs(settings_dir, exist_ok=True)
    settings = os.path.join(settings_dir, "settings.json")
    config = os.path.join(data_dir, "config.json")
    try:
        with open(settings, "w", encoding="utf-8") as f:
            json.dump({"modelSettings": {"big-model": {"autoCompactWindow": 1_000_000}}}, f)
        check(prompt(data_dir, "window-settings", transcript=transcript) == {},
              "window from settings.json: 130k of 1M is no nudge")
        unlisted = write_transcript(data_dir, "t-new", 130_000, model="new-model")
        check(prompt(data_dir, "window-new", transcript=unlisted) == {},
              "a model with no entry takes the size its siblings agree on")
        with open(settings, "w", encoding="utf-8") as f:
            json.dump({"modelSettings": {"big-model": {"autoCompactWindow": 1_000_000},
                                         "other": {"autoCompactWindow": 400_000},
                                         "new-model": {"effortLevel": "high"}}}, f)
        check("from the default" in context_of(
            prompt(data_dir, "window-split", transcript=unlisted)),
              "siblings that disagree: back to the default")
        with open(config, "w", encoding="utf-8") as f:
            json.dump({"context_window": 150_000}, f)
        result = prompt(data_dir, "window-config", transcript=transcript)
        check("from config.json" in context_of(result), "config.json outranks settings.json")
        with open(config, "w", encoding="utf-8") as f:
            json.dump({"context_window": 150_000, "nudge_percent": 0}, f)
        check(prompt(data_dir, "window-off", transcript=transcript) == {},
              "nudge_percent 0 turns the nudge off")
    finally:
        for path in (settings, config):
            if os.path.exists(path):
                os.remove(path)


def test_fail_open(data_dir):
    env = {**os.environ, "SESSION_CONTINUITY_HOME": data_dir}
    for event, stdin in (("PreCompact", "not json"), ("NoSuchEvent", "{}"),
                         ("UserPromptSubmit", "[1, 2]")):
        result = subprocess.run([sys.executable, HOOK, event], input=stdin,
                                capture_output=True, text=True, env=env)
        check(result.returncode == 0 and result.stdout.strip() == "{}",
              f"bad input to {event}: exits 0 with no directives")


def main():
    test_project_key()
    test_handoff_words()
    with tempfile.TemporaryDirectory() as data_dir:
        test_classification(data_dir)
        test_no_handoff_then_retry(data_dir)
        test_current_handoff_allows(data_dir)
        test_stale_handoff_blocks(data_dir)
        test_grace_window_allows(data_dir)
        test_stale_block_does_not_pass(data_dir)
        test_worklog_counts_as_handoff(data_dir)
        test_gate_modes(data_dir)
        test_worklog_menu_empty(data_dir)
        test_worklog_menu_lists_in_progress(data_dir)
        test_release_marks(data_dir)
        test_pickup_stamp_is_not_a_handoff(data_dir)
        test_menu_limits(data_dir)
        test_history(data_dir)
        test_context_nudge(data_dir)
        test_context_window_sources(data_dir)
        test_fail_open(data_dir)
    print(f"\n{'ALL TESTS PASSED' if not failures else f'{len(failures)} FAILURE(S)'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
