---
name: code-checklist
description: Checks a change to rolecrawl's Python or shell code and its tests, for what Ruff, mypy and the tests cannot see. Use when editing any .py or .sh file in src/, scripts/, tests/, deploy/ or .claude/hooks/.
license: MIT
---

# Code and tests checklist

The rules live in [`docs/development/checklists/code.md`](../../../docs/development/checklists/code.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/checklists/code.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item does not apply.
4. Tick the checklist's name in the pull request template.
