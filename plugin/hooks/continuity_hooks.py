#!/usr/bin/env python3
"""session-continuity hooks: worklog menu, context-fullness nudge, compaction gate.

Dispatches on the event name passed as argv[1]. Every handler is fail-open:
any unexpected error is reported on stderr and the hook exits 0 with no
directives, so a bug here can never wedge a prompt or a compaction.

Needs Python 3.8+ and nothing outside the standard library.

Where things live
-----------------
Everything is under one folder, HOME below:
    $SESSION_CONTINUITY_HOME, else <claude dir>/session-continuity
where <claude dir> is $CLAUDE_CONFIG_DIR, else ~/.claude. The folder is the
same whether this script runs from a plugin or from settings.json, so the
skills can name it without the hook's help.

    HOME/worklogs/<project-key>/<slug>.md   work state, written by Claude
                                            during /handoff and /pickup
    HOME/worklogs/<project-key>/history/    automatic copies of worklogs,
                                            <slug>.<UTC time>.md
    HOME/worklogs/<project-key>/archive/    what a trim cut, written by Claude
    HOME/sessions/session-<id>.jsonl        this script's event log
    HOME/config.json                        optional settings (see CONFIG)

<project-key> is the project's absolute path, lowercased on Windows (so
d:\\x and D:\\x are one project), with every character outside
[A-Za-z0-9_-] replaced by "-".

What each event does
--------------------
SessionStart      Tells the model what kind of boundary this is (new
                  process, resume, /clear, compaction), this session's id,
                  where the worklogs are and which are in progress, with
                  who holds each and whether it is over the size limit.
                  Tells the user only how many there are. Copies changed
                  worklogs to history/.
UserPromptSubmit  Records that a prompt happened (its kind and length, never
                  its text). Then reads the last reply's token usage from
                  the transcript and, the first time the context passes
                  each nudge level, tells the model and the user that a
                  handoff is due. A prompt that mentions a handoff also
                  copies changed worklogs to history/ before the rewrite.
UserPromptExpansion  Records a typed /handoff.
PreCompact        The gate. Blocks a compaction once when work has been done
                  since the last handoff; see gate_decision.
PostCompact       Reminds the user that /pickup re-orients.

A handoff is recognised two ways: a typed /handoff, or a worklog of this
project whose frontmatter last_session_id is this session (so a handoff
asked for in plain words counts too, as long as the model knew its id).
A worklog marked "released: no" is one a /pickup took over, not a handoff.

Known limits
------------
- Context fullness is read from the transcript file, an internal format.
  If it changes, the nudge silently stops; nothing else is affected.
- The context window is not given to hooks. It is taken from config.json,
  else modelSettings.<model>.autoCompactWindow in the user's settings.json,
  else $CLAUDE_CODE_AUTO_COMPACT_WINDOW, else the size settings.json gives
  its other models when they all agree (a new model has no entry yet), else
  200,000. The nudge states the number it assumed so a wrong guess is
  visible.
- "Handoff happened" is what can be seen, not "handoff done well".
"""

import json
import os
import re
import sys
import time

GRACE_SECONDS = 60
PROMPT_FUZZ_SECONDS = 5
HANDOFF_COMMANDS = {"/handoff", "/session-continuity:handoff"}
COMPACT_COMMANDS = {"/compact"}
HANDOFF_KINDS = {"handoff_prompt", "handoff_expansion"}
WORKLOG_SHOWN_STATUSES = {"active", "paused"}
WORKLOG_MENU_LIMIT = 8
FOCUS_SHOWN_CHARS = 200
SESSION_LOG_MAX_AGE_DAYS = 30
TRANSCRIPT_TAIL_BYTES = 1 << 20
DEFAULT_CONTEXT_WINDOW = 200_000
URGENT_PERCENT = 85

# CONFIG: defaults for HOME/config.json. Any key may be left out.
#   nudge_percent   first level at which to suggest a handoff; 0 turns it off
#   nudge_step      repeat every this many percent after the first level
#   context_window  tokens; null means work it out (see "Known limits")
#   worklog_limit_kb  size above which the menu says a worklog needs
#                   trimming; 0 turns that off
#   history_keep    automatic copies kept per worklog; 0 turns copying off
#   gate            "block" (defer a compaction once), "warn" (allow, but say
#                   so) or "off"
DEFAULT_CONFIG = {
    "nudge_percent": 60,
    "nudge_step": 10,
    "context_window": None,
    "worklog_limit_kb": 24,
    "history_keep": 6,
    "gate": "block",
}


# --- locations -----------------------------------------------------------

def claude_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(
        os.path.expanduser("~"), ".claude")


def home_dir():
    return os.environ.get("SESSION_CONTINUITY_HOME") or os.path.join(
        claude_dir(), "session-continuity")


def sessions_dir():
    return os.path.join(home_dir(), "sessions")


def session_log_path(session_id):
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", session_id)
    return os.path.join(sessions_dir(), f"session-{safe_id}.jsonl")


def project_dir(payload):
    return os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ""


def project_key(path):
    path = (path or "").rstrip("/\\") or "unknown-project"
    if os.name == "nt":
        path = path.lower()
    return re.sub(r"[^A-Za-z0-9_-]", "-", path)


def worklog_dir(path):
    # Path computation only. Creating the folder here would scatter empty
    # worklog folders wherever any session starts, including the short-lived
    # background sessions the harness runs. Whoever writes a worklog makes it.
    return os.path.join(home_dir(), "worklogs", project_key(path))


def read_json_file(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load_config():
    config = dict(DEFAULT_CONFIG)
    config.update(read_json_file(os.path.join(home_dir(), "config.json")))
    return config


# --- the event log -------------------------------------------------------
# One append-only JSONL file per session. Appending single lines avoids
# read-modify-write races between hooks that fire together for one input.

def append_event(session_id, kind, **fields):
    os.makedirs(sessions_dir(), exist_ok=True)
    record = {"ts": time.time(), "kind": kind, **fields}
    with open(session_log_path(session_id), "a", encoding="utf-8") as log:
        log.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_events(session_id):
    try:
        with open(session_log_path(session_id), encoding="utf-8") as log:
            return [json.loads(line) for line in log if line.strip()]
    except FileNotFoundError:
        return []


def prune_old_session_logs(now):
    cutoff = now - SESSION_LOG_MAX_AGE_DAYS * 86400
    try:
        names = os.listdir(sessions_dir())
    except OSError:
        return
    for name in names:
        if not (name.startswith("session-") and name.endswith(".jsonl")):
            continue
        path = os.path.join(sessions_dir(), name)
        try:
            if os.path.getmtime(path) < cutoff:
                os.remove(path)
        except OSError:
            pass


def latest_ts(events, kinds):
    stamps = [e["ts"] for e in events if e.get("kind") in kinds]
    return max(stamps) if stamps else None


# --- worklogs ------------------------------------------------------------

def parse_frontmatter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip().strip("\"'")
    return fields


def worklog_summary(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            fields = parse_frontmatter(f.read(4096))
        return {
            "slug": os.path.basename(path)[: -len(".md")],
            "status": fields.get("status", "unknown"),
            "focus": fields.get("focus", "(no focus line)"),
            "last_session_id": fields.get("last_session_id", ""),
            "released": fields.get("released", "").lower(),
            "size": os.path.getsize(path),
            "mtime": os.path.getmtime(path),
        }
    except (OSError, UnicodeDecodeError):
        return None


def worklogs(path):
    directory = worklog_dir(path)
    try:
        names = os.listdir(directory)
    except OSError:
        return []
    logs = [worklog_summary(os.path.join(directory, name))
            for name in names if name.endswith(".md")]
    return [log for log in logs if log]


def in_progress(logs):
    return sorted(
        (log for log in logs if log["status"] in WORKLOG_SHOWN_STATUSES),
        key=lambda log: log["mtime"], reverse=True,
    )


def humanize_age(seconds):
    if seconds < 3600:
        return f"{max(0, int(seconds // 60))}m"
    if seconds < 86400:
        return f"{int(seconds // 3600)}h"
    return f"{int(seconds // 86400)}d"


def last_prompt_ts(session_id):
    try:
        return latest_ts(read_events(session_id),
                         {"prompt", "compact_prompt"} | HANDOFF_KINDS)
    except (OSError, ValueError, KeyError):
        return None


def holder_note(log, session_id, now):
    """Who holds a worklog. Its age cannot tell: a normal handoff is also
    only minutes old when the next session starts."""
    if log["released"] == "yes":
        return "released, free to pick up"
    if log["released"] != "no":
        return "no release mark"
    owner = log["last_session_id"]
    if owner == session_id:
        return "held by this session"
    seen = last_prompt_ts(owner) if owner else None
    when = f"{humanize_age(now - seen)} ago" if seen else "at an unknown time"
    return f"NOT released, its session's last prompt was {when}"


def shorten(text, limit):
    return text if len(text) <= limit else text[:limit].rstrip() + "..."


def worklog_menu_line(log, session_id, now, limit_kb):
    session = (log["last_session_id"] or "unknown")[:8]
    size_kb = log["size"] / 1024
    size = (f", {size_kb:.0f} KB: over the {limit_kb:g} KB limit"
            if 0 < limit_kb < size_kb else "")
    return (
        f"- {log['slug']} ({log['status']}, updated "
        f"{humanize_age(now - log['mtime'])} ago, last session {session}, "
        f"{holder_note(log, session_id, now)}{size}): "
        f"{shorten(log['focus'], FOCUS_SHOWN_CHARS)}"
    )


def as_number(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


# Copies are named <slug>.<UTC time>.md. The time has a fixed width, so
# sorting by name is sorting by age, and a slug that starts with another
# slug is not mistaken for it.
HISTORY_NAME = re.compile(r"^(?P<slug>.+)\.\d{8}-\d{6}\.md$")


def snapshot_worklogs(path, now, keep):
    """Copy each worklog that changed since its newest copy, and drop copies
    beyond the newest `keep`. Deletes only files it named itself."""
    keep = int(keep)
    if keep <= 0:
        return
    directory = worklog_dir(path)
    history = os.path.join(directory, "history")
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime(now))
    for log in worklogs(path):
        if log["status"] == "unknown":
            continue
        slug = log["slug"]
        try:
            with open(os.path.join(directory, slug + ".md"), "rb") as f:
                content = f.read()
            os.makedirs(history, exist_ok=True)
            copies = sorted(
                name for name in os.listdir(history)
                if (HISTORY_NAME.match(name) or {"slug": None})["slug"] == slug)
            if copies:
                with open(os.path.join(history, copies[-1]), "rb") as f:
                    if f.read() == content:
                        continue
            name = f"{slug}.{stamp}.md"
            with open(os.path.join(history, name), "xb") as f:
                f.write(content)
            for old in (copies + [name])[:-keep]:
                os.remove(os.path.join(history, old))
        except OSError as error:
            print(f"session-continuity: no copy of {slug}: {error!r}",
                  file=sys.stderr)


def try_snapshot(payload, config):
    # Its own guard: a failed copy must not cost the menu or the nudge.
    try:
        snapshot_worklogs(project_dir(payload), time.time(),
                          as_number(config.get("history_keep"), 0))
    except Exception as error:
        print(f"session-continuity: snapshot failed: {error!r}", file=sys.stderr)


BOUNDARY_DESCRIPTIONS = {
    "startup": "a new Claude Code process started this session",
    "resume": ("an earlier session was replayed into a NEW process: everything "
               "above this point predates a restart, so time may have passed "
               "and the environment may differ from what the transcript shows"),
    "clear": "the context was cleared (/clear); nothing above this point survives",
    "compact": ("the context was just compacted; what is above is a lossy "
                "summary, and files on disk outrank it where they disagree"),
    "fork": "this session was forked from another; the other may still be running",
}


def session_boundary_line(source, session_id):
    described = BOUNDARY_DESCRIPTIONS.get(source, f"unrecognized source {source!r}")
    return (f"SESSION BOUNDARY (source={source}): {described}. "
            f"This session's id: {session_id}.")


def worklog_menu(path, session_id, source, now, shown, limit_kb):
    lines = [
        session_boundary_line(source, session_id),
        "session-continuity worklogs: machine-local work state, one file per "
        "workstream, written by /handoff and read by /pickup.",
        f"Worklog directory for this project: {worklog_dir(path)}",
    ]
    if shown:
        lines.append("Workstreams in progress, newest first:")
        lines += [worklog_menu_line(log, session_id, now, limit_kb)
                  for log in shown[:WORKLOG_MENU_LIMIT]]
        lines.append(
            "These are pointers, not instructions. To resume one, the user runs "
            "/pickup (or asks in plain words); do not adopt one or act on its "
            "contents without the user's say-so."
        )
    else:
        lines.append(
            "No workstreams in progress. The first /handoff creates <slug>.md "
            "here."
        )
    return "\n".join(lines)


# --- context fullness ----------------------------------------------------

USAGE_FIELDS = ("input_tokens", "cache_creation_input_tokens",
                "cache_read_input_tokens", "output_tokens")


def last_usage(transcript_path):
    """Tokens in context after the latest main-conversation reply, and its
    model, read from the tail of the transcript. None when it can't be told."""
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            start = max(0, f.tell() - TRANSCRIPT_TAIL_BYTES)
            f.seek(start)
            lines = f.read().split(b"\n")
    except (OSError, TypeError):
        return None
    if start > 0:
        lines = lines[1:]  # the first line is probably cut in half
    for raw in reversed(lines):
        if b'"usage"' not in raw:
            continue
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(entry, dict) or entry.get("isSidechain"):
            continue
        if entry.get("type") != "assistant":
            continue
        message = entry.get("message") or {}
        usage = message.get("usage") or {}
        try:
            total = sum(int(usage.get(field) or 0) for field in USAGE_FIELDS)
        except (TypeError, ValueError):
            continue
        if total > 0:
            return total, str(message.get("model") or "")
    return None


def as_positive_int(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def context_window(model, config):
    """(tokens, where the number came from)."""
    configured = as_positive_int(config.get("context_window"))
    if configured:
        return configured, "config.json"
    settings = read_json_file(os.path.join(claude_dir(), "settings.json"))
    per_model = (settings.get("modelSettings") or {}).get(model) or {}
    from_settings = as_positive_int(per_model.get("autoCompactWindow"))
    if from_settings:
        return from_settings, "settings.json autoCompactWindow"
    from_env = as_positive_int(os.environ.get("CLAUDE_CODE_AUTO_COMPACT_WINDOW"))
    if from_env:
        return from_env, "CLAUDE_CODE_AUTO_COMPACT_WINDOW"
    others = {as_positive_int((entry or {}).get("autoCompactWindow"))
              for entry in (settings.get("modelSettings") or {}).values()} - {None}
    if len(others) == 1:
        return others.pop(), "settings.json, the size set for other models"
    return DEFAULT_CONTEXT_WINDOW, "the default"


def nudge_level(percent, config):
    """The highest nudge level at or below percent, or None."""
    try:
        first = float(config.get("nudge_percent") or 0)
        step = float(config.get("nudge_step") or 0)
    except (TypeError, ValueError):
        return None
    if first <= 0 or percent < first:
        return None
    if step <= 0:
        return first
    return first + step * int((percent - first) // step)


def levels_already_nudged(events):
    since = latest_ts(events, {"post_compact"}) or 0
    return [e.get("level", 0) for e in events
            if e.get("kind") == "nudge" and e["ts"] > since]


def thousands(tokens):
    return f"{tokens / 1000:,.0f}k"


def context_nudge(payload, session_id, config):
    found = last_usage(payload.get("transcript_path"))
    if not found:
        return {}
    tokens, model = found
    window, window_source = context_window(model, config)
    percent = 100.0 * tokens / window
    level = nudge_level(percent, config)
    if level is None:
        return {}
    if any(level <= done for done in levels_already_nudged(read_events(session_id))):
        return {}
    append_event(session_id, "nudge", level=level, tokens=tokens, window=window)
    size = (f"about {percent:.0f}% full ({thousands(tokens)} of an assumed "
            f"{thousands(window)}-token window, from {window_source})")
    if percent >= URGENT_PERCENT:
        advice = ("Before starting anything large, tell the user the context is "
                  "nearly full and suggest running /handoff now, then continuing "
                  "in a fresh session with /pickup.")
    else:
        advice = ("When the current task reaches a natural stopping point, tell "
                  "the user and suggest /handoff, then a fresh session with "
                  "/pickup. Do not cut the current task short for this.")
    return {
        "systemMessage": f"session-continuity: context is {size}. /handoff soon.",
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": (
                f"session-continuity: this conversation's context is {size}. "
                "The user prefers handing off to a fresh session over "
                f"compaction, which loses more. {advice} "
                "Do not run /handoff unasked."
            ),
        },
    }


# --- the compaction gate -------------------------------------------------

HANDOFF_WORDS = re.compile(r"\bhand(?:ing)?(?:[\s-]+(?:it|this|that|things))?[\s-]*off\b",
                           re.IGNORECASE)


def classify_prompt(prompt):
    words = (prompt or "").strip().split()
    first_word = words[0] if words else ""
    if first_word in HANDOFF_COMMANDS:
        return "handoff_prompt"
    if first_word in COMPACT_COMMANDS:
        return "compact_prompt"
    return "prompt"


def work_prompts_after(events, since_ts):
    cutoff = since_ts + PROMPT_FUZZ_SECONDS
    return sum(1 for e in events if e.get("kind") == "prompt" and e["ts"] > cutoff)


def worklog_handoff_ts(path, session_id):
    stamps = [log["mtime"] for log in worklogs(path)
              if log["last_session_id"] == session_id
              and log["released"] != "no"]
    return max(stamps) if stamps else None


def gate_decision(events, now, worklog_ts=None):
    """Rules, in order:
    1. Allow if a handoff exists and no work-prompts came after it.
    2. Allow if the last handoff was under GRACE_SECONDS ago.
    3. Allow if we blocked before and there are no work-prompts since, or the
       block was under GRACE_SECONDS ago. An immediate retry means "proceed
       anyway", and this also means an AUTO compaction is deferred at most
       once, never held off until the context hits its hard limit.
    4. Otherwise block, saying why and how to proceed.
    Hook order is not guaranteed, so a prompt within PROMPT_FUZZ_SECONDS of
    a handoff or block counts as part of it, not as work after it.
    """
    stamps = [ts for ts in (latest_ts(events, HANDOFF_KINDS), worklog_ts)
              if ts is not None]
    handoff_ts = max(stamps) if stamps else None
    if handoff_ts is not None:
        if work_prompts_after(events, handoff_ts) == 0:
            return "allow", "no user prompts since the last handoff"
        if now - handoff_ts < GRACE_SECONDS:
            return "allow", f"last handoff was only {int(now - handoff_ts)}s ago"
    block_ts = latest_ts(events, {"block"})
    if block_ts is not None:
        if work_prompts_after(events, block_ts) == 0:
            return "allow", "compaction retried with no user prompts since the previous block"
        if now - block_ts < GRACE_SECONDS:
            return "allow", f"previous block was only {int(now - block_ts)}s ago"
    if handoff_ts is None:
        return "block", "no handoff recorded this session"
    return "block", (
        f"{work_prompts_after(events, handoff_ts)} user prompt(s) since the last handoff"
    )


# --- handlers ------------------------------------------------------------

def user_message(event_label, text):
    return {"systemMessage": f"session-continuity [{event_label}]: {text}"}


def on_user_prompt_submit(payload, session_id):
    prompt = payload.get("prompt") or ""
    kind = classify_prompt(prompt)
    append_event(session_id, kind, prompt_len=len(prompt))
    config = load_config()
    if kind == "handoff_prompt" or HANDOFF_WORDS.search(prompt):
        try_snapshot(payload, config)
    if kind != "prompt":
        return {}
    return context_nudge(payload, session_id, config)


def on_user_prompt_expansion(payload, session_id):
    command = payload.get("command_name") or ""
    if "handoff" in command:
        append_event(session_id, "handoff_expansion", command=command)
    return {}


def on_pre_compact(payload, session_id):
    trigger = payload.get("trigger")
    label = f"PreCompact ({trigger})" if trigger else "PreCompact"
    mode = load_config().get("gate")
    if mode == "off":
        return {}
    verdict, why = gate_decision(
        read_events(session_id), time.time(),
        worklog_handoff_ts(project_dir(payload), session_id))
    if verdict == "block" and mode == "warn":
        append_event(session_id, "allow", reason=f"warn only: {why}", trigger=trigger)
        return user_message(label, f"compacting without a handoff ({why}).")
    append_event(session_id, verdict, reason=why, trigger=trigger)
    if verdict == "allow":
        return user_message(label, f"allowing compaction: {why}.")
    return {
        "decision": "block",
        "reason": (
            f"session-continuity [{label}]: holding this compaction once: {why}. "
            "Run /handoff to save the session's state first, or retry /compact "
            "to go ahead anyway."
        ),
    }


def on_post_compact(payload, session_id):
    append_event(session_id, "post_compact")
    return user_message(
        "PostCompact",
        "context was just compacted; /pickup re-orients from the files on disk.",
    )


def on_session_start(payload, session_id):
    now = time.time()
    source = payload.get("source")
    append_event(session_id, "session_start", source=source)
    prune_old_session_logs(now)
    path = project_dir(payload)
    config = load_config()
    try_snapshot(payload, config)
    shown = in_progress(worklogs(path))
    limit_kb = as_number(config.get("worklog_limit_kb"), 0)
    result = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": worklog_menu(
                path, session_id, source, now, shown, limit_kb),
        },
    }
    if shown:
        # A count only: worklog names and focus lines stay out of the user's
        # view, since a project may have rules about what is shown in chat.
        plural = "worklog" if len(shown) == 1 else "worklogs"
        result.update(user_message(
            "SessionStart",
            f"{len(shown)} {plural} in progress for this project; /pickup resumes.",
        ))
    return result


HANDLERS = {
    "UserPromptSubmit": on_user_prompt_submit,
    "UserPromptExpansion": on_user_prompt_expansion,
    "PreCompact": on_pre_compact,
    "PostCompact": on_post_compact,
    "SessionStart": on_session_start,
}


def read_payload():
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def main():
    try:
        event = sys.argv[1] if len(sys.argv) > 1 else ""
        payload = read_payload()
        # From the payload only: with no readable payload, do nothing at all.
        session_id = payload.get("session_id")
        handler = HANDLERS.get(event)
        if handler is None or not session_id:
            print(f"session-continuity: no handler/session for {event!r}", file=sys.stderr)
            print("{}")
            return
        print(json.dumps(handler(payload, str(session_id))))
    except Exception as error:  # fail open: never wedge a prompt or a compaction
        print(f"session-continuity hook failed: {error!r}", file=sys.stderr)
        print("{}")


if __name__ == "__main__":
    main()
