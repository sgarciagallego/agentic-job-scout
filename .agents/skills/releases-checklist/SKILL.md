---
name: releases-checklist
description: Checks a rolecrawl change to dependencies, GitHub workflows, hooks, the container, commit messages or releases. Use when editing pyproject.toml's project table, the Dockerfile, deploy/compose.yaml, requirements/, anything in .github/, .pre-commit-config.yaml or .claude/, and before writing a commit message.
license: MIT
---

# Releases checklist

The rules live in [`docs/development/checklists/dependencies-and-releases.md`](../../../docs/development/checklists/dependencies-and-releases.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/checklists/dependencies-and-releases.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item does not apply.
4. Tick the checklist's name in the pull request template.
