<!-- Diátaxis: explanation -->
# 0069. The tests run side by side

## 🚦 Status

Accepted, 2026-12-26.

## 🧩 Context

A pull request waits for the slowest of its required checks, and so does the release after it. In four pull requests on 25 December 2026, the tests on Windows took 10 to 15 minutes. Those on Linux took 3 to 9.

They ran one after another. On Windows, 4,544 tests took 703 seconds, and the longest file of them 145. GitHub's machines for a public repository have four processors on Linux and Windows, and three on macOS ([GitHub](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)).

The commit hook runs the same tests, in about 230 seconds on one computer. The agents' Stop hook gives every check together 280.

How established projects do it:

| Tool | What it does |
|---|---|
| CPython's own test runner | "By default, `-j0` runs tests in parallel using a number of worker processes based on the CPU count" ([developer's guide](https://raw.githubusercontent.com/python/devguide/main/testing/run-write-tests.rst)). Each file of tests goes to a worker |
| `unittest` | Runs tests one after another, and has no option for more |
| [unittest-parallel](https://pypi.org/project/unittest-parallel/) | Runs `unittest` in several processes, as a package to install |

## 🎯 Decision

**1. A script of our own runs up to four files of tests at once.** `scripts/run_tests.py` gives each file a new process, with the standard library alone. It fails when a file fails, when a process ends without a result, and when it finds no tests. The commit hook uses it, and so does CI on Python 3.12 to 3.14, macOS and Windows.

**2. One job in CI still runs every test in one process.** With a process for each file, nothing shows that a test leaves something behind for the next file. The job on Python 3.15 does that, as the fastest one on Linux.

**3. Both Pythons share one Mac.** They run one after the other, in a job of their own. Of 13 commits to `main` on 25 December, seven were marked as failed only because one of two jobs never got a Mac. In all seven, the other job had one. The tests take about three minutes for each Python.

**4. The names of the required checks stay the same.** So the ruleset that names them needs no change. The tests on macOS are optional ([decision 0032](0032-macos-tests-are-optional-for-merging.md)), so their job could be renamed.

### Rejected

| Option | Why not |
|---|---|
| Split each job into several on GitHub | The required checks get new names, and macOS has too few machines for more jobs |
| Install a package for it | Nothing is installed on macOS and Windows, which shows that rolecrawl needs nothing. The script is short |
| Run fewer tests on a pull request | A fault that only Windows has would reach `main` |

## 📈 Consequences

- On one computer the whole suite takes about 65 seconds, where it took 230.
- The output of a file comes when it is done, so a run shows nothing of a test that is still going. A file that hangs is stopped after 10 minutes on macOS and Windows, and its output names the test ([CI in detail](../releases-and-ci.md#ci-in-detail)).
- A test must not count on being alone on the computer. A fixed port, a time limit of a second, or a list of the files in the clone can fail by chance.
- It was checked against the checklists for code, contributing, documentation, and dependencies and releases.
