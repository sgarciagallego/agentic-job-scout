#!/usr/bin/env python3
"""Check a commit message follows Conventional Commits (the commit-msg hook).

The types are those of @commitlint/config-conventional, as in the other projects:
  feat(review): rate soft skills as soft gaps
  fix: keep duplicate adverts from looking edited
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

TYPES = ("build", "chore", "ci", "docs", "feat", "fix", "perf", "refactor", "revert", "style", "test")
HEADER = re.compile(rf"^({'|'.join(TYPES)})(\([a-z0-9-]+\))?!?: \S")
SKIP = re.compile(r"^(Merge|Revert|fixup!|squash!|amend!) ")


def main() -> int:
    lines = [ln for ln in Path(sys.argv[1]).read_text().splitlines() if not ln.startswith("#")]
    header = next((ln for ln in lines if ln.strip()), "")
    if SKIP.match(header) or (HEADER.match(header) and len(header) <= 100):
        return 0
    print(
        f'Commit message "{header}" isn\'t a Conventional Commit.\n'
        f"Write it as <type>(<optional scope>): <summary>, at most 100 characters,\n"
        f"where type is one of: {', '.join(TYPES)}.\n"
        "Example: fix(gate): keep remote roles that a board tags Hybrid",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
