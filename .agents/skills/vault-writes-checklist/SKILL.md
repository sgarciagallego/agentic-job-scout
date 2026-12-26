---
name: vault-writes-checklist
description: Checks a rolecrawl change that writes, moves or deletes a note in the user's Obsidian vault, for sync safety. Use when editing vault_files.py, publish.py, index_note.py, roles.py, restore.py, status.py, watch.py, draft.py's status changes, research.py's writes or tracker.py.
license: MIT
---

# Vault writes checklist

The rules live in [`docs/development/checklists/vault-writes.md`](../../../docs/development/checklists/vault-writes.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/checklists/vault-writes.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item does not apply.
4. Tick the checklist's name in the pull request template.
