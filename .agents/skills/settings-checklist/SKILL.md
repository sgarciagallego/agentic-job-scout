---
name: settings-checklist
description: Checks a new or changed rolecrawl setting, or a change to what init asks. Also a change to a saved file's layout, or a breaking change. Use when editing SETTINGS in settings.py, settings_file.py, init.py, or anything that moves user data.
license: MIT
---

# Settings checklist

The rules live in [`docs/development/checklists/settings.md`](../../../docs/development/checklists/settings.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/checklists/settings.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item does not apply.
4. Tick the checklist's name in the pull request template.
