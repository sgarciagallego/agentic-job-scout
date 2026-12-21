---
name: settings-checklist
description: Checks a new or changed rolecrawl setting, a change to what init asks, or a change to a saved file's layout or a breaking change. Use when editing SETTINGS in settings.py, init.py, or anything that moves user data.
license: MIT
---

# Settings checklist

The rules live in [`docs/development/checklists/settings.md`](../../../docs/development/checklists/settings.md); this skill only points there, so it can't drift from them.

1. Read `docs/development/checklists/settings.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item doesn't apply.
4. Tick the checklist's name in the pull request template.
