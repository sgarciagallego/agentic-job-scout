---
name: notes-and-alerts-checklist
description: Checks what a rolecrawl user sees outside the terminal, for ease of use and accessibility. Use when editing tracker.py, publish.py, index_note.py, roles.py, restore.py, status.py, notify.py, export.py, job-tracker.css, or anything the board, a note, an alert or the CSV file shows.
license: MIT
---

# The board, notes and alerts: checklist

The rules live in [`docs/development/checklists/board.md`](../../../docs/development/checklists/board.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/checklists/board.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item does not apply.
4. Tick the checklist's name in the pull request template.
