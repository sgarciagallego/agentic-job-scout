#!/usr/bin/env python3
"""Claude Code PreToolUse hook: refuse a hand edit to a file the project generates.

config.example.toml and config.schema.json are written by scripts/build_reference.py from SETTINGS,
and CHANGELOG.md by release-please from the commits. AGENTS.md says never to edit them by hand;
this makes it a rule the harness applies, not one the model remembers. It sees the Edit, Write,
MultiEdit and NotebookEdit tools. A shell command that writes one of them isn't caught here: the
tests and the change rules check in CI catch that.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

GENERATED = {
    "src/rolecrawl/config.example.toml": "change SETTINGS in settings.py, then run python3 scripts/build_reference.py",
    "src/rolecrawl/config.schema.json": "change SETTINGS in settings.py, then run python3 scripts/build_reference.py",
    "CHANGELOG.md": "release-please writes it from feat and fix commit summaries, so write those for a user instead",
}
ROOT = Path(__file__).resolve().parent.parent.parent


def refusal(event: dict[str, object]) -> str | None:
    """Why this tool call must not run, or None to let it through."""
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    raw = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(raw, str) or not raw:
        return None
    path = Path(raw)
    if not path.is_absolute():
        path = Path(str(event.get("cwd") or ROOT)) / path
    try:
        relative = path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return None
    if relative in GENERATED:
        return f"{relative} is generated, so it is never edited by hand: {GENERATED[relative]} (AGENTS.md)."
    return None


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    reason = refusal(event) if isinstance(event, dict) else None
    if reason:
        decision = {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}
        print(json.dumps({"hookSpecificOutput": decision}))


if __name__ == "__main__":
    main()
