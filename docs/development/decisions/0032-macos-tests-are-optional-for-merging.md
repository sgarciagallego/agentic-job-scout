<!-- Diátaxis: explanation -->
# 0032. The tests on macOS are optional for merging

## 🚦 Status

Accepted, 2026-12-23. It changes part of [0012](0012-linux-macos-and-windows.md).

## 🧩 Context

CI runs the tests on macOS twice for each change, on the oldest and the newest Python. Both were required checks, so a pull request could not merge until a Mac had run them.

GitHub often has no Mac free. In this repository's runs, such a job waited 15 minutes or more. GitHub then cancelled it before its first step, and the whole run counted as failed. That held up changes that had nothing to do with macOS.

What GitHub documents:

| Page | What it says |
|---|---|
| [Limits](https://docs.github.com/api/article/body?pathname=/en/actions/reference/limits) | "During periods of high demand, jobs that run on macOS runners may take longer to start." Every plan below Enterprise runs at most 5 macOS jobs at once. The page gives a queue time of 24 hours for self-hosted runners, and none for GitHub's own |
| [Rules for rulesets](https://docs.github.com/api/article/body?pathname=/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets) | "all required status checks must pass before collaborators can merge changes into the branch or tag" |
| [Troubleshooting required checks](https://docs.github.com/api/article/body?pathname=/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) | "Successful check statuses are `success`, `skipped`, and `neutral`". So a cancelled check blocks the merge |
| [Workflow syntax](https://docs.github.com/api/article/body?pathname=/en/actions/reference/workflows-and-actions/workflow-syntax) | `timeout-minutes` is how long "to let a job run". No setting for how long a job may wait was found |

## 🎯 Decision

**1. The tests on macOS run on every change, and none waits for them.** The ruleset "Protect main" requires every other job. macOS stays a [supported system](0012-linux-macos-and-windows.md).

**2. One constant names what is optional.** `OPTIONAL_CHECKS` in `scripts/audit.py` holds how the names of those checks start. The audit still reports a required check that goes missing. It also reports a macOS check that is required again.

**3. The weekly repository audit looks for a failure on macOS.** It reads the last result of each optional check in CI's runs on `main`, unfinished runs included. A failure is a finding until a later run passes, and so is no result in 15 days.

**4. A job that never had a machine is not a failure.** GitHub lists it as cancelled, with no steps. The audit skips it, and looks further back for a result. It also skips a job that a newer push stopped. GitHub lists a job stopped at its time limit as cancelled too. The audit goes by how long the job ran, and counts that one as a failure.

**5. A release asks for a look, and is not blocked.** The [checklist](../checklists/dependencies-and-releases.md#commits-and-releases) has a line for it.

[When the tests fail on macOS](../releases-and-ci.md#when-the-tests-fail-on-macos) says what to do.

### Rejected

| Option | Why not |
|---|---|
| A longer wait | GitHub ends the wait, and no setting for it was found. A longer one would also hold up each change for longer |
| Retries | A new try joins the same queue. Something would have to watch each run and start the job again, with a token that can write |
| No tests on macOS | The project has no Mac, so CI is the only proof that rolecrawl works there |
| macOS only on a schedule | A contributor would not see a failure on their own pull request, where it is cheapest to fix |
| `continue-on-error` on the macOS jobs | The run would pass when the tests fail there, so nothing would show it |
| A release that waits for macOS | A security fix could wait for a Mac |

## 📈 Consequences

**What becomes easier.** A change merges once Linux and Windows pass, whether or not a Mac is free.

**What is lost.** A fault that only macOS shows can reach `main`, and a release. The audit runs once a week, so a fault may be in a release for days before anyone is told. While no Mac is free, it can take 15 days to hear that nothing was tested.

**What becomes harder:**

- A run shows as failed when only a Mac was missing, so someone has to open the job to tell.
- The audit makes a few more requests to GitHub, up to 100 when no recent run had a Mac.
- A new macOS job is required unless its name starts as `OPTIONAL_CHECKS` says.

Nobody who uses rolecrawl has to do anything.
