---
name: prompts-checklist
description: Checks a change to rolecrawl's prompts, the schemas the AI answers in, llm.py, an ai*.py module, a model setting or the golden cases. Use when editing anything in src/rolecrawl/prompts/, review.py, research.py's or draft.py's schemas, llm.py, an ai*.py module or tests/golden.json.
license: MIT
---

# Prompts checklist

The rules live in [`docs/development/checklists/prompts.md`](../../../docs/development/checklists/prompts.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/checklists/prompts.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item does not apply.
4. Tick the checklist's name in the pull request template.
