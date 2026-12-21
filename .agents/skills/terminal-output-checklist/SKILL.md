---
name: terminal-output-checklist
description: Checks a new rolecrawl command or option, or a change to what a command prints or asks. Use when editing cli.py, ui.py, a command's main() or its argument parser.
license: MIT
---

# Terminal output checklist

The rules live in [`docs/development/checklists/terminal-output.md`](../../../docs/development/checklists/terminal-output.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/checklists/terminal-output.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item does not apply.
4. Tick the checklist's name in the pull request template.
