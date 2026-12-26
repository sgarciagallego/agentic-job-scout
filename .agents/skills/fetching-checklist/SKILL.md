---
name: fetching-checklist
description: Checks a new job source or any outbound request in rolecrawl against robots.txt, pacing and site terms. Use when editing ats*.py, careers_pages.py, collect.py, connections.py, direct.py, discover.py, job_boards.py, job_feeds.py, listings.py, liveness.py, one_advert.py, pace.py, robots.py, sites.py, sources.py, wanted_jobs.py, web.get or data/hosts.toml.
license: MIT
---

# Fetching checklist

The rules live in [`docs/development/checklists/fetching.md`](../../../docs/development/checklists/fetching.md); this skill only points there, so it never drifts from them.

1. Read `docs/development/checklists/fetching.md` in full.
2. Go through every item against the change: for each, say whether the change keeps it, with the file and line, or what it breaks.
3. Fix what it breaks, or say in the pull request why an item does not apply.
4. Tick the checklist's name in the pull request template.
