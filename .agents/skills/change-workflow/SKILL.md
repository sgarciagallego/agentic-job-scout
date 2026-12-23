---
name: change-workflow
description: Works out a rolecrawl change's tier (Ship, Show or Ask) and what it owes before it can merge. Use at the start of any change to rolecrawl, before writing code.
license: MIT
---

# Change workflow

The rules live in [`docs/development/workflow.md`](../../../docs/development/workflow.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/workflow.md` in full.
2. Find the tier from its table, or run `PR_TITLE="<title>" PR_BODY="Tier: <tier>" python3 scripts/check_change.py --base origin/main --head HEAD` on the branch.
3. For Ask, stop and write a design note from `docs/development/decisions/template.md` for the maintainer to accept before any code.
4. List the checklists the change touches, from the workflow's Checklists table, and go through each. For a kind of file, tool or technology new to the project, find its recognised standard first, as the workflow's "When no standard fits" says.
5. Before finishing, tick every line of the tier's definition of done.
