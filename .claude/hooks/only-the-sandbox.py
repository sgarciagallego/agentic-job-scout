#!/usr/bin/env python3
"""Claude Code PreToolUse hook for the verifier subagent: run scripts/sandboxed.sh and nothing else.

The verifier (.claude/agents/verifier.md) runs rolecrawl commands to see what they print and write.
Its instructions say to do that only through scripts/sandboxed.sh, which gives the command a throwaway
home, no network and no Claude. An instruction holds most of the time, not every time, so this hook,
set in the verifier's own front matter, refuses any other shell command while the verifier runs
(Claude Code: hooks in a subagent's front matter run only while that subagent is active).

A command passes only when it is the sandbox script, by any path that leads to this project's copy,
with plain arguments: no shell operators, substitutions, redirections or globs, so nothing else can
run alongside it. SANDBOX_SECONDS=<n> may come first, as the script reads it.
"""

from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SANDBOX = ROOT / "scripts" / "sandboxed.sh"
SHELL = re.compile(r"[;&|<>$`(){}\n\r*?\[\]~\\]")  # anything the shell would treat as more than a word
WHY = "The verifier runs commands only as scripts/sandboxed.sh <command> [options], with plain arguments."


def refusal(event: dict[str, object]) -> str | None:
    """Why this command must not run, or None to let it through."""
    tool_input = event.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command.strip():
        return WHY
    if SHELL.search(command):
        return f"{WHY} Shell operators, substitutions, redirections and globs aren't allowed."
    try:
        words = shlex.split(command)
    except ValueError:
        return WHY
    if words and re.fullmatch(r"SANDBOX_SECONDS=\d+", words[0]):
        words = words[1:]
    if not words:
        return WHY
    cwd = Path(str(event.get("cwd") or ROOT))
    program = Path(words[0]) if Path(words[0]).is_absolute() else cwd / words[0]
    if "/" not in words[0] or program.resolve() != SANDBOX:
        return WHY
    return None


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}
    reason = refusal(event if isinstance(event, dict) else {})
    if reason:
        decision = {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}
        print(json.dumps({"hookSpecificOutput": decision}))


if __name__ == "__main__":
    main()
