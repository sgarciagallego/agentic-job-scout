<!-- Diátaxis: explanation -->
# 0007. Lower the complexity limits after splitting the largest functions

## 🚦 Status

Accepted, 2026-12-21

## 🧩 Context

Ruff limits how complex one function may get. The settings are `max-complexity`, `max-branches`, `max-returns`, `max-args` and `max-statements` ([Ruff](https://docs.astral.sh/ruff/settings/#lintmccabe)). A limit at the worst function in the code stops that function from getting worse. It does little for the others: each of them may still grow to the same size.

When a few functions are far above the rest, limits set by them hold nothing else back. Tests that pin what they do make it safe to split them.

## 🎯 Decision

We will split the largest functions without changing what they do. Then we will set each limit at the worst function that is left.

The figures live only in `pyproject.toml`, where a comment names the worst functions. The pages state no numbers, so they stay true when a limit moves. The limits only go down, as [Workflow](../workflow.md#keeping-the-standard) says.

`check` in `scripts/check_change.py` is split into one function for each group of rules. Its errors and their order stay the same, because CI judges every pull request with it.

We rejected cutting the arguments of `collect.job`. They are the fields of a listing, and every job board's reader passes them by position. So that function sets the limit on arguments.

This was checked against the [dependencies, workflows and releases](../checklists/dependencies-and-releases.md) and the [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- A change that takes a function past a limit fails Ruff. The function must be split before the change merges.
- Each refactor that brings the worst case down lets a limit fall again. The monthly ratchets audit reports it ([Scheduled audits](../releases-and-ci.md#scheduled-audits)).
- Nothing changes for someone who runs rolecrawl.
