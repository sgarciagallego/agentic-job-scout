---
name: personal-data-checklist
description: Checks a rolecrawl change that reads, stores, logs or sends anything about the user or people named in an advert. Use for changes to settings, logging, tests' fixtures or anything sent to Claude.
license: MIT
---

# Personal data checklist

The rules live in [`docs/development/checklists/personal-data.md`](../../../docs/development/checklists/personal-data.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/checklists/personal-data.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item does not apply.
4. Tick the checklist's name in the pull request template.
