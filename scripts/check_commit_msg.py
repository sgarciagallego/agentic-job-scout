#!/usr/bin/env python3
"""Check commit messages follow Conventional Commits, with @commitlint/config-conventional's rules.

The commit-msg hook checks each new message; CI checks every commit in a pull request:
  python3 scripts/check_commit_msg.py .git/COMMIT_EDITMSG
  python3 scripts/check_commit_msg.py --range origin/main..HEAD

The errors, as config-conventional has them:
- the header is type(scope): summary, at most 100 characters, with ! for a breaking change;
- the type is one of TYPES, in lowercase, and the scope is lowercase;
- the summary isn't empty, doesn't start like a sentence ("Add ..."), and has no full stop at the end;
- no line of the body or footer is over 100 characters;
- a breaking change footer, in the last paragraph, is written "BREAKING CHANGE: what to do".
A body or footer that doesn't start after a blank line is a warning, as it is there.
Messages git writes itself (merges, reverts, fixups) are let through.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

TYPES = ("build", "chore", "ci", "docs", "feat", "fix", "perf", "refactor", "revert", "style", "test")
HEADER = re.compile(r"^(?P<type>\w+)(?:\((?P<scope>[^()]*)\))?(?P<bang>!)?: (?P<summary>.*)$")
SKIP = re.compile(r"^(Merge|Revert|fixup!|squash!|amend!) ")
SENTENCE = re.compile(r"^[A-Z][a-z]")  # "Add ...", but not "AGENTS.md ..." or "CI ..."
BREAKING = re.compile(r"^BREAKING[ -]CHANGE\b")
MAX = 100


def problems(message: str) -> tuple[list[str], list[str]]:
    """The errors and the warnings in one commit message."""
    lines = [ln for ln in message.splitlines() if not ln.startswith("#")]  # git's own comment lines
    while lines and not lines[-1].strip():
        lines.pop()
    header = next((ln for ln in lines if ln.strip()), "")
    if SKIP.match(header):
        return [], []
    errors: list[str] = []
    m = HEADER.match(header)
    if not m:
        return [f'the header "{header}" isn\'t type(scope): summary'], []
    if m["type"] not in TYPES:
        errors.append(f"the type {m['type']!r} isn't one of: {', '.join(TYPES)}")
    if m["scope"] is not None and (not m["scope"] or m["scope"] != m["scope"].lower()):
        errors.append(f"the scope {m['scope']!r} should be a lowercase word, such as gate or review")
    summary = m["summary"].strip()
    if not summary:
        errors.append("the summary is empty")
    elif SENTENCE.match(summary):
        errors.append(f"the summary starts like a sentence: write {summary[0].lower() + summary[1:]!r}")
    if summary.endswith("."):
        errors.append("the summary ends with a full stop")
    if len(header) > MAX:
        errors.append(f"the header is {len(header)} characters, over {MAX}")
    rest = lines[lines.index(header) + 1 :]
    errors += [f"line {i} is {len(ln)} characters, over {MAX}" for i, ln in enumerate(rest, 2) if len(ln) > MAX]
    # Footers are the last paragraph, so a body line that only mentions breaking changes isn't one.
    footer = "\n".join(rest).rsplit("\n\n", 1)[-1].splitlines() if rest else []
    errors += [
        f'write "{ln[:15]}" as "BREAKING CHANGE: what to do"'
        for ln in footer
        if BREAKING.match(ln) and not re.match(r"^BREAKING[ -]CHANGE: \S", ln)
    ]
    warnings = ["leave a blank line after the header"] if rest and rest[0].strip() else []
    return errors, warnings


def messages(revisions: str) -> list[tuple[str, str]]:
    """(short hash, message) for each commit in a range such as origin/main..HEAD."""
    out = subprocess.run(
        ["git", "log", "--format=%h%x00%B%x01", revisions],
        capture_output=True,
        text=True,
        check=True,
        encoding="utf-8",
        errors="replace",
    ).stdout
    return [tuple(c.strip("\n").split("\0", 1)) for c in out.split("\1") if c.strip()]  # type: ignore[misc]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("file", nargs="?", help="a commit message file, as the commit-msg hook passes")
    ap.add_argument("--range", dest="revisions", help="check every commit in a git range instead")
    args = ap.parse_args()
    if args.revisions:
        todo = messages(args.revisions)
    elif args.file:
        todo = [("this commit", Path(args.file).read_text(encoding="utf-8"))]
    else:
        ap.error("give a message file or --range")
    failed = False
    for name, message in todo:
        errors, warnings = problems(message)
        header = next((ln for ln in message.splitlines() if ln.strip()), "")
        for w in warnings:
            print(f"{name} ({header}): warning: {w}", file=sys.stderr)
        if errors:
            failed = True
            print(f"{name} ({header}) isn't a Conventional Commit:", file=sys.stderr)
            print("\n".join(f"  - {e}" for e in errors), file=sys.stderr)
    if failed:
        print(
            f"\nWrite it as <type>(<optional scope>): <summary>, where type is one of: {', '.join(TYPES)}.\n"
            "Example: fix(gate): keep remote roles that a board tags Hybrid",
            file=sys.stderr,
        )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
