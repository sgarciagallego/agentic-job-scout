<!-- Diátaxis: explanation -->
# 0007. Lower the complexity limits after splitting the largest functions

## Status

Accepted, 2026-12-21

## Context

Ruff limits how complex one function may get, in `pyproject.toml`. The limits were set at the worst function on 21 December 2026, so nothing could get worse. The [workflow](../workflow.md#keeping-the-standard) says they only go down, as the coverage floor only goes up. One is lowered when a refactor brings the worst case under it.

The planned change is issue #69. No format or convention changes: the rules are [Ruff's](https://docs.astral.sh/ruff/settings/#lintmccabe), and only their numbers fall.

The limits were these, each at the worst function of its day:

| Ruff rule | Setting | Limit | Worst function then |
|---|---|---|---|
| C901 | `max-complexity` | 52 | `settings._check` |
| PLR0912 | `max-branches` | 50 | `settings._check` |
| PLR0911 | `max-returns` | 16 | `settings._check` |
| PLR0913 | `max-args` | 10 | `collect.job` |
| PLR0915 | `max-statements` | 92 | `init.main` |

The branch `refactor/split-the-largest-functions` splits `settings._check`, `collect.board`, `init.main`, `run.run` and `migrate.main`, without changing what they do. Tests that pin their behaviour went in first.

Before that split, `check` in `scripts/check_change.py` was more complex than `run.run` and `migrate.main` (18 against 17). It also had more branches than `run.run`. It is the script CI uses to judge a pull request, so a change to it is Ask tier. It is split here, in this Ask change, so the Show refactor stays Show. The tests in `tests/test_check_change.py` pin it, and they are unchanged.

Two comments also say something untrue. `scripts/sandboxed.sh` and `.claude/agents/verifier.md` say a sandboxed `run` waits ten minutes for the network, and needs `--from` to avoid it. Since pull request 54, a run stops at once when someone is watching it. It also stops at once on a machine whose only network interface is loopback, as in the sandbox. The message names the host it tried.

## Decision

We will lower each limit to the worst function left after the split:

| Ruff rule | Setting | New limit | Worst function now |
|---|---|---|---|
| C901 | `max-complexity` | 14 | `settings.upgrade` and `calibrate.report` |
| PLR0912 | `max-branches` | 15 | `calibrate.report` |
| PLR0911 | `max-returns` | 10 | `gate.drop_reason` |
| PLR0913 | `max-args` | 10, unchanged | `collect.job` |
| PLR0915 | `max-statements` | 54 | `calibrate.report` |

We will split `check` in `scripts/check_change.py` into one function per group of rules first, in its own commit. The errors and their order stay the same.

We will name the worst functions in the comment above the limits in `pyproject.toml`, as it does today. [Standards](../standards.md) and the workflow state no numbers, so they keep their wording.

We will make `scripts/sandboxed.sh` and the verifier say what `run.py` does now. In the sandbox a run with `--no-review` stops at once with the "No network" message. A run without it first stops on the missing evidence file, because the sandbox has none. Saved listings with `--from` skip the network check altogether.

This was checked against the dependencies and releases checklist, for `pyproject.toml`, and the documentation checklist.

## Consequences

- A function can no longer grow back to the size the split took it from. A change that makes one more complex than the new limits fails Ruff, and must be split before it merges.
- `collect.job` keeps the limit on arguments at 10. Its arguments are the fields of a listing, and every board reader calls it by position, so it stays as it is.
- The next candidates to split are `calibrate.report`, `settings.upgrade`, `publish.write_run_note` and `gate.drop_reason`. Splitting them would let the limits fall again.
- Anyone reading the sandbox script or the verifier learns that an offline `run` stops at once, instead of expecting a ten-minute wait.
- Nothing changes for someone using rolecrawl.
