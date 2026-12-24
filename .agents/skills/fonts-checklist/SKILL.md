---
name: fonts-checklist
description: Checks a change to the fonts that ship with rolecrawl, how they are cut down, or how a person's own font files are read. Use when editing templates/fonts/, scripts/cut_fonts.py or typefaces.py.
license: MIT
---

# Fonts checklist

The rules live in [`docs/development/checklists/fonts.md`](../../../docs/development/checklists/fonts.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/checklists/fonts.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item does not apply.
4. Tick the checklist's name in the pull request template.
