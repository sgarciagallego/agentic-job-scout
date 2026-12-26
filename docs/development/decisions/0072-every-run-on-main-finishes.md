<!-- Diátaxis: explanation -->
# 0072. Every run on main finishes

## 🚦 Status

Accepted, 2026-12-26.

## 🧩 Context

GitHub marks a commit as failed when a job of its run was cancelled, and not when one was skipped ([GitHub](https://docs.github.com/api/article/body?pathname=/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)). So a commit can be marked though nothing failed. These are the 34 runs of CI on `main` between 24 and 26 December 2026:

| How the run ended | Runs |
|---|---|
| Passed | 9 |
| Marked as failed: a newer push stopped it | 12 |
| Marked as failed: GitHub had no Mac for it | 10 |
| Marked as failed: a job failed | 3 |

All runs on `main` shared one concurrency group, so each push stopped the run before it. GitHub documents a group that only the runs of one pull request share. Any other run falls back to its own ID ([GitHub](https://docs.github.com/api/article/body?pathname=/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)).

## 🎯 Decision

**1. We will let every run on `main` finish.** The group in `ci.yml` is the pull request's number, or else the run's own ID. A newer push to a pull request still stops its older run.

**2. The repository audit reads every try of a run.** Someone can run a failed macOS job again and get no Mac. The failure of the first try then stays a finding.

**3. A commit that got no Mac stays marked as failed.** [When the tests fail on macOS](../releases-and-ci.md#when-the-tests-fail-on-macos) says how to tell it from a real failure.

### Rejected

| Option | Why not |
|---|---|
| A workflow that asks for a Mac again, as [unordered_dense](https://github.com/martinus/unordered_dense/blob/main/.github/workflows/rerun-unacquired.yml) has | Its token needs `actions: write`, which can also start a workflow as an older tag has it. Those that publish build whatever they are told to. So someone who got hold of the token could publish code that nobody merged. Only an approval by hand for each release would close that |
| Macs with an Intel processor (`macos-26-intel`) | In 33 other projects, all 210 such jobs had a machine. But the tests would no longer cover Apple's own processors, and GitHub ends these Macs in 2027 ([GitHub](https://github.blog/changelog/2025-09-19-github-actions-macos-13-runner-image-is-closing-down/)) |

## 📈 Consequences

- Each commit on `main` has a result of its own, and more of them are tested on a Mac.
- A red mark on `main` can still mean that no Mac came. Some of the 12 runs would have ended so too.
- More runs finish, so on a busy day jobs may wait longer for a machine.
- It was checked against the checklists for code, contributing, documentation, and dependencies and releases. Nobody who uses rolecrawl has to do anything.
