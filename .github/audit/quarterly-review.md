The quarterly review, for what no check can judge ([decision 0015](https://github.com/sgarciagallego/rolecrawl/blob/main/docs/development/decisions/0015-scheduled-audits.md)). The last review was opened on {last_review}. Tick each box, or answer it in a comment, then close this issue.

1. [ ] Run the golden cases on `main`'s tip with `ROLECRAWL_REVIEW=1 python3 -m unittest`, and paste the result here under `Golden run on <commit>:`.
2. [ ] Run `GITHUB_TOKEN=$(gh auth token) python3 scripts/audit.py repository --admin`, for the settings only an admin can read.
3. [ ] Compare Fedora's Ruff, mypy and coverage (`dnf info ruff python3-mypy python3-coverage`) with `requirements/lint.txt` and `requirements/test.txt`. Merge the `fedora-tools` pull request once Fedora has them.
4. [ ] Follow the tutorial and the README's quick start in `scripts/sandboxed.sh` as a newcomer would, and note anything unclear. Better still, watch someone who has never seen rolecrawl follow a guide, and write down where they stop.
5. [ ] List the changes since the last review to the modules that fetch, the watcher, the prompts and the settings (`git log --since=<date>`). Check that each new input, output or outbound request has its row in the threat model. Check that the table of gaps is still true.
6. [ ] Read each checklist and Standards. Each rule is still followed, and each "Enforced by" still names what enforces it. Propose removing a rule nothing needs, in an Ask change.
7. [ ] AGENTS.md: add a line for a mistake agents made twice since the last review. Remove one a tool now enforces, as its own last section says.
8. [ ] List design notes still Proposed, and accepted notes whose pull requests are not all merged.
9. [ ] Decide each audit issue open since before the last review: fix it, or change its rule in an Ask change that says why.
10. [ ] Read Scorecard's published report and the open code scanning alerts once.
11. [ ] Check GitHub's community profile for the repository is complete.
12. [ ] Turn back on any workflow the 60-day rule turned off (`gh workflow list --all`).

Items 3 and 5 to 9 can go to a fresh agent session on your own machine, as the workflow's Review section describes. Read what it reports. Items 1, 2 and 4 stay with you: the first two need your login, and the fourth is a newcomer's reading.
