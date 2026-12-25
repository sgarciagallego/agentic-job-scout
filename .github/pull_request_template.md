## 💡 What and why

<!-- What changes for someone using the tool, and why. Leave out your settings and anything personal. -->

Tier: <!-- Ship, Show or Ask, from docs/development/workflow.md. CI works it out too and fails a lower one. -->

Closes #<!-- the Planned change issue, for Show and Ask. Keep the keyword (Closes, Fixes or Resolves) and the number: CI checks for them. -->

Design note: <!-- Ask only: docs/development/decisions/NNNN-title.md, with its Status set to Accepted. Either add it in this pull request, or link one the maintainer already accepted on main. -->

## 📚 Docs

<!-- The pages this changes, each read again from top to bottom, and the Diátaxis kind of any new page (tutorial, how-to, reference or explanation). -->

## ✅ Checklists gone through

<!-- Tick each one this change touches once you have gone through it. When one it touches does not apply, leave it
empty and say why after its name, such as "- [ ] Personal data: typo fix". "N/A" gives no reason. Leave the rest as
they are.
CI works out which this change touches, and names the lines it needs (docs/development/workflow.md, Checklists). -->

- [ ] Code and tests
- [ ] Prompts and golden cases
- [ ] Settings and migration
- [ ] Fetching and site terms
- [ ] Personal data
- [ ] Vault writes and sync safety
- [ ] The board, notes and alerts
- [ ] CVs and cover letters
- [ ] Fonts
- [ ] Dependencies, workflows and releases
- [ ] Terminal output and commands
- [ ] Documentation
- [ ] Contributing and checks

## 🏁 Done

- [ ] `pre-commit run --all-files` passes
- [ ] Tests cover the change, without the network, Claude or anyone's own folders (Show, Ask)
- [ ] Every new or changed command, option, setting, status, role property and file location has its reference entry (Show, Ask)
- [ ] Every new error message says what to do (Show, Ask)
- [ ] Every new task has a how-to (Show, Ask)
- [ ] The reviewer subagent, or another independent reading, checked it against the issue's acceptance criteria, and what it found is fixed or answered here (Show, Ask)
- [ ] The title is a Conventional Commit, with a `feat` or `fix` summary written for someone using the tool

<!-- A change to the review prompt, review.py, llm.py, an ai*.py module or a model setting: push first, run
ROLECRAWL_REVIEW=1 python3 -m unittest on that commit, and paste the result under a line
"Golden run on <commit>:" here. CI checks the commit is the last one, or comes after the last change
to those files. -->
