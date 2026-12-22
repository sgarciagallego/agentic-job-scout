<!-- Diátaxis: reference -->
# Commits, releases and CI

Read this before writing a commit, changing a workflow or making a release.

## Commit messages

Commits follow [Conventional Commits 1.0](https://www.conventionalcommits.org/en/v1.0.0/) with commitlint's [`config-conventional`](https://github.com/conventional-changelog/commitlint/tree/master/%40commitlint/config-conventional) rules. `scripts/check_commit_msg.py` checks them as a commit-msg hook, and CI checks every commit in a pull request.

```text
fix(gate): keep remote roles that a board tags Hybrid

Ashby marks some remote roles Hybrid when the office is optional, so the
gate dropped them. The workplace field is now read with the advert's wording.
```

- **The type** is one of `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`, `revert`, `style` or `test`, in lowercase.
- **The scope** is the module or area, in lowercase: `gate`, `init`, `cli`, `release`.
- **The summary** never starts like a sentence (`add …`, not `Add …`) and has no full stop. The whole header is at most 100 characters.
- **The body** says why, after a blank line, with no line over 100 characters.
- **A breaking change** gets `!` after the type or scope, and a `BREAKING CHANGE:` footer saying what the user must run, such as `./rolecrawl init`.

A `feat` or `fix` summary becomes a line in the changelog, so write it for someone using the tool.

## Releases

[release-please](https://github.com/googleapis/release-please) keeps a release pull request open, updated on every push to `main`.

| Commit type | Version change | Changelog section |
|---|---|---|
| `fix` | Patch: 2.0.1 to 2.0.2 | Fixed |
| `feat` | Minor: 2.0.1 to 2.1.0 | Added |
| `perf`, `revert` | Patch | Changed |
| `!` or `BREAKING CHANGE:` | Major: 2.0.1 to 3.0.0 | Its type's section, marked breaking |
| `docs`, `refactor`, `test`, `build`, `ci`, `chore`, `style` | None on their own | Left out |

Merging the release pull request bumps `pyproject.toml` and `.release-please-manifest.json`, writes the `CHANGELOG.md` entry, tags `vX.Y.Z` and publishes the GitHub Release. Nobody edits `CHANGELOG.md` by hand. Settings are in `release-please-config.json`.

The workflow uses the `RELEASE_PLEASE_TOKEN` secret, a fine-grained token for this repository only (Contents and Pull requests: read and write). A pull request opened with the default token starts no workflows, so without it CI would never run on the release pull request.

## CI in detail

`.github/workflows/ci.yml` runs on every push to `main` and every pull request. It also runs every Wednesday at 06:11 UTC, as pip runs its CI, so `main` is tested when nothing has changed. A new runner image or a Python point release can break it with no commit here.

| Job | Checks |
|---|---|
| Lint and types | Ruff and mypy, at the versions Fedora installs, so CI and the hooks agree (`requirements/lint.txt`) |
| Tests | `coverage run -m unittest` on Python 3.12 to 3.15, the versions `requires-python` and the classifiers name, then `coverage report` against the floor |
| Tests on macOS and Windows | `python -m unittest -v` on `macos-latest` and `windows-latest`, on Python 3.12 and 3.15, with nothing installed ([decision 0012](decisions/0012-linux-macos-and-windows.md)). A text read or write that names no encoding is an error there. The first step prints the Python, the system and its encodings. A run still going after five minutes prints every thread's stack and stops (`ROLECRAWL_TEST_WATCHDOG`, read by `tests/__init__.py`) |
| Install the wheel | `requirements/build.txt` with its hashes, then `pip install --no-deps --no-build-isolation .`. From outside the clone, it runs `rolecrawl --help`, fills in the review and research prompts and loads the places list. It checks the company list, two templates and the settings template and schema are present |
| Install the wheel on Windows | The same on `windows-latest` and Python 3.12, through `rolecrawl.exe`, the console script pip makes there ([decision 0012](decisions/0012-linux-macos-and-windows.md)). Its steps run in Git for Windows' bash, not PowerShell, so its script is the Linux job's. A test keeps the two the same |
| Hashed requirements | `scripts/lock_requirements.py --check`: every file in `requirements/` downloads with `--require-hashes` for each Python, system and architecture it serves. Every package in `requirements/image.txt` has a licence that can ship beside MIT |
| Commit messages | Every commit in a pull request |

`.github/workflows/change-rules.yml` runs `scripts/check_change.py` on every pull request, and again when its body is edited. It works out the change's tier, and fails a pull request that owes something that tier needs ([Workflow](workflow.md)). It reads the title and body through environment variables, never inside the command. It runs the base branch's copy of the script on the pull request, so a pull request cannot change the rules it is judged by. It checks the base branch out by name, so it judges against the base as it is when the check runs. The event's own base commit is the base at the last push, and a re-run keeps it. Only the pull request that adds the script, when the base branch has none, is judged by its own copy.

When a new Python is released, add it to the matrix and the classifiers together; a test checks they match. The test reads the first `python:` list in `ci.yml`, which is the Linux job's, so keep that job first. On macOS and Windows, move the newer of the two Pythons up to it. Add it to the `test` lock in `scripts/lock_requirements.py` too, and run the script. When a Python reaches its end of life, take it out of all three, and raise `requires-python` past it. The weekly dependencies audit reports either, from [Python's release cycle](https://peps.python.org/api/release-cycle.json). A version joins once it reaches `bugfix`, and leaves at `end-of-life`.

### Pinned and hashed packages

Every Python package a workflow or the image installs comes from a file in `requirements/`, with every version pinned and every file of it hashed. It's installed with `pip install --require-hashes --only-binary ':all:'` ([pip's secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/)). The project itself is then installed with `--no-deps --no-build-isolation`: pip cannot hash a local folder, and an isolated build would fetch `setuptools` unchecked ([decision 0004](decisions/0004-pinned-and-hashed-supply-chain.md)).

| File | Installed by |
|---|---|
| `requirements/lint.txt` | Lint and types: Ruff and mypy at Fedora's versions |
| `requirements/test.txt` | Tests: coverage, on every Python in the matrix |
| `requirements/build.txt` | Both Install the wheel jobs, and `publish-package.yml`: `build` and `setuptools`, for Linux and Windows. `colorama` is marked for Windows, the only system `build` needs it on |
| `requirements/image.txt` | The `Dockerfile`: the `api` extra's packages and `setuptools`, for amd64 and arm64 |

Nobody edits them by hand. `scripts/lock_requirements.py` writes them, using only pip and PyPI's JSON API. It checks each by downloading it with `--require-hashes` for every Python, system and architecture it serves:

```sh
python3 -m venv /tmp/lock && /tmp/lock/bin/python scripts/lock_requirements.py
```

Dependabot moves a version and its hashes. When a new version needs a package missing from the file, CI's Hashed requirements job fails; run the script again. Run it too after changing its `LOCKS` table. Ruff, mypy and coverage follow Fedora's versions, and Dependabot proposes them in a pull request of their own: merge it once Fedora ships them (`dnf info ruff`). The script cannot lock a dependency that only one architecture needs (a `platform_machine` marker), and stops if it meets one.

pip reads a marker on the machine running it, whatever `--platform` says. So for Windows the script reads each `os_name`, `sys_platform` or `platform_system` marker itself. It asks pip for a dependency that only Windows needs, and writes it with a `sys_platform == "win32"` marker. It stops on a dependency this machine needs and Windows does not. `--check` reads each line's marker for every Python and system, and gives pip only the lines that one needs.

The image ships the packages in `requirements/image.txt` beside rolecrawl's MIT licence. So the script also reads each one's licence from PyPI's JSON API, and stops on one that cannot ship beside it ([decision 0015](decisions/0015-scheduled-audits.md)). The other files hold CI's own tools, which nobody receives, so they are not checked.

| Rule | What the script does |
|---|---|
| Allowed | MIT, BSD-2-Clause, BSD-3-Clause, Apache-2.0, ISC, PSF-2.0, MPL-2.0 |
| Read from | `license_expression` ([PEP 639](https://peps.python.org/pep-0639/)). If that is empty, `license` when it is an expression of the allowed identifiers. Otherwise the licence classifiers |
| `OR` and `AND` | `OR` passes when one side is allowed, and `AND` when both are |
| More than one classifier | A choice: one allowed classifier passes |

Anything else stops the check, naming the package, so read that package's licence by hand. The allowed licences are `ALLOWED` and `CLASSIFIERS` in the script, and changing the script is Ask tier.

## What a release publishes

Publishing a GitHub Release starts two workflows:

| Workflow | Publishes |
|---|---|
| `publish-package.yml` | The sdist and wheel, attached to the release with a `SHA256SUMS` file. They're published to [PyPI](https://pypi.org/project/rolecrawl/) with Trusted Publishing, which needs no token and records the build's provenance ([PEP 740](https://peps.python.org/pep-0740/)) |
| `publish-image.yml` | The container image, to GitHub's registry |

The images:

| Image | For |
|---|---|
| `ghcr.io/sgarciagallego/rolecrawl:<version>` | The Anthropic API |
| `ghcr.io/sgarciagallego/rolecrawl:<version>-claude-code` | A Claude subscription: the same image with the Claude Code CLI (`CLAUDE_CODE=1`), installed from its pinned npm package and checked against a pinned SHA-512 |

The Claude Code CLI's version and both hashes are `ARG` lines in the `Dockerfile`, which Dependabot cannot see. So the weekly dependencies audit compares the pin with npm's `time` field. It reports a pin published over 30 days before the newest version that is at least 7 days old, on both architectures. To move it, follow the `Dockerfile`'s comment.

Each also gets `<major>.<minor>`, `<major>` and `latest` tags, for amd64 and arm64. Before anything is pushed, `scripts/check_image.sh` runs the image ([decision 0017](decisions/0017-git-in-the-image-and-a-check-that-it-runs.md)). It fails if a program rolecrawl needs is missing, or if Python prints anything on stderr as it starts. The image is then scanned with [Trivy](https://github.com/aquasecurity/trivy-action), and a critical or high vulnerability with a fix available stops the release. What is pushed carries an SBOM and signed build provenance, which anyone can check:

```sh
gh attestation verify oci://ghcr.io/sgarciagallego/rolecrawl:<version> --owner sgarciagallego
```

A fix that Debian or Python publishes after a release reaches the image only when it is rebuilt. The weekly dependencies audit scans both `latest` images on each architecture with Trivy, as before a push. It reports any critical or high vulnerability with a fix, and a provenance that fails to verify. A stale image has two routes:

| When | Then |
|---|---|
| Dependabot's pull request for the base image's digest is open | Merge it with `Release-As: <next patch>` in its body. The body becomes the commit's, so release-please opens a release for it |
| That pull request is merged, but no release has followed | Release a patch: merge a pull request with `Release-As: <next patch>` in its body. Rebuilding the old tag would keep the old base image |
| Otherwise | Run `publish image` by hand with the latest release's tag, such as `v5.0.1`. Tags before that cannot be rebuilt this way: they lack `scripts/check_image.sh`, so the run fails. It updates the packages the `Dockerfile` installs, and Trivy scans it before the push. The base image stays at the tag's digest |

Done once, by the maintainer:

- **PyPI:** add a trusted publisher at pypi.org, under Account, Publishing, add a pending publisher. Give the project `rolecrawl`, this repository, the workflow `publish-package.yml` and the environment `pypi`. Then create the `pypi` environment under the repository's Settings, Environments.
- **The image's visibility:** GitHub makes a new package private. After the first release, open it under the repository's Packages and set its visibility to public, or `docker pull` asks for a login.
- **The release token:** a release published with the default token starts no workflows. So both rely on the `RELEASE_PLEASE_TOKEN` secret, as CI on the release pull request does. Without it, run each workflow by hand with the tag.

### Versions

A major version means you have to do something, such as run `./rolecrawl init` to convert your notes. Keep them rare. Change a format behind a deprecation in a minor release where you can. Gather breaking changes into one major release rather than several in a row.

## Checks on the code

| Workflow | When | Checks |
|---|---|---|
| `ci.yml` | Every pull request and push to `main`, and weekly | Lint and types, and the tests on Python 3.12 to 3.15 with coverage, failing under the floor in `pyproject.toml`. The tests on macOS and Windows on Python 3.12 and 3.15. The wheel installed outside the clone, on Linux and Windows, the hashed requirements, and every commit message |
| `change-rules.yml` | Every pull request, and each edit to one | The tier, and what it owes: tests, docs, an issue, an accepted design note, a golden run; no hand edits to generated files |
| `image.yml` | A pull request that changes the `Dockerfile`, `.dockerignore`, `requirements/image.txt`, `deploy/install-claude-code.py`, `scripts/check_image.sh` or this workflow | Both images build for amd64 and pass `scripts/check_image.sh`. It is not a required check: one that a path filter skips would block every other pull request |
| `codeql.yml` | Every pull request, push to `main`, and weekly | CodeQL on the Python code and the workflows |
| `scorecard.yml` | Every push to `main`, and weekly | [OpenSSF Scorecard](https://scorecard.dev), published so anyone can read the result |
| `audit.yml` | Weekly, and by hand | The [scheduled audits](#scheduled-audits): what drifts from these rules with no commit |

The coverage floor only goes up: raise `fail_under` in `pyproject.toml` when tests raise the figure. The monthly ratchets audit measures it on Python 3.15. When the total is 2 points or more over the floor, it asks for the floor at the total less 1. The 1-point margin covers small differences between Pythons. The modules with least coverage are the ones that talk to the network or to Claude (`discover.py`, `run.py`, `research.py`), where tests fake the other side.

## Scheduled audits

Some drift needs no commit: a setting changed in GitHub's interface, a workflow GitHub turned off, a score that fell. A check on each change cannot see it. So `scripts/audit.py` looks on a schedule, and `.github/workflows/audit.yml` runs it ([decision 0015](decisions/0015-scheduled-audits.md)).

| Audit | When (UTC) | Checks |
|---|---|---|
| `repository` | Mondays at 07:23 | The two rulesets against [the settings below](#the-repositorys-settings), and private vulnerability reporting. Every workflow is active, and the scheduled runs of `ci.yml`, `codeql.yml` and `scorecard.yml` passed in the last 15 days. Each audit job passed last time. No CodeQL alert is open, no Scorecard score is under its floor, and no Dependabot pull request has waited over 14 days. The `fedora-tools` group is left out, as it waits for Fedora |
| `dependencies` | Mondays at 07:37 | No action a workflow uses is archived. The Claude Code pin is under 30 days behind, and CI tests every supported Python. The alias the review uses gives the model in `REVIEWED_MODELS`. The published images have no fixed critical or high vulnerability, and their provenance verifies |
| `links` | The 2nd of each month at 07:41 | Every outside link in the written pages, apart from the decisions, answers and has not moved for good. A quotation of 12 characters or more in the development pages and checklists is in the words of the next outside link on its line. Some sites refuse the audit (401, 403 or 429), fail after three tries or disallow it in robots.txt. The run's log lists them, and they are not reported |
| `ratchets` | The 2nd of each month at 07:47 | Each of Ruff's five complexity limits fails one lower, so it sits at the worst function. The coverage floor is less than 2 points under the total |
| `quarterly` | The 3rd of January, April, July and October at 07:53 | Checks nothing itself. It opens "Quarterly review, `<year>` Q`<n>`", assigned to the maintainer, with the checklist in `.github/audit/quarterly-review.md`. It opens one issue a quarter, and never edits or closes it |

Each audit is a subcommand, a job and a line of the schedule. The rules, such as `SCORECARD_FLOORS`, are constants in `scripts/audit.py`, so changing one is Ask tier.

### Where findings go

Each audit keeps one issue, such as "Audit: repository", labelled `audit` and assigned to the maintainer. The script creates the label if it is missing.

| Situation | What the script does |
|---|---|
| Findings, and no open issue | Opens one, with each finding as a checkbox, linking the audit's last closed issue |
| Findings, and an open issue | Rewrites the body, and comments only on findings the body did not list, so nobody is notified twice |
| No findings, and an open issue | Comments "All clear" with the run's link, and closes it |
| No findings, and no open issue | Nothing |
| A finding returns after its issue closed | Opens a new issue that links the old one. A closed issue is never reopened |

A finding is a state. It goes when a run no longer sees it, and ticking its box changes nothing. Each finding says how to fix it. [Keeping the standard](workflow.md#keeping-the-standard) says how a finding becomes a change.

Text from GitHub, such as a pull request's title, reaches an issue only inside a code span on one line. So it cannot add a checkbox, link or mention anyone.

### What red means

A finding never turns a run red: it goes to the issue. A run is red only when the audit could not run. That means an API failed after three tries, an answer could not be read, or the token was missing. GitHub emails a failed scheduled run to whoever last changed its schedule. The next repository audit also lists it in its issue.

### The 60-day rule

GitHub turns off every scheduled workflow in a public repository after 60 days with no activity, this one too. The repository audit reports any other workflow turned off, but it cannot report itself. After a quiet spell, turn each one back on:

```sh
gh workflow enable audit.yml
gh workflow list --all   # every other workflow marked disabled_inactivity
```

Every audit compares the state as it is, so the first run afterwards catches up.

### Run one by hand

```sh
python3 scripts/audit.py repository                           # print the findings, change nothing
python3 scripts/audit.py repository --issue --dry-run         # also say what it would do to the issue
GITHUB_TOKEN=$(gh auth token) python3 scripts/audit.py repository --admin   # the settings only an admin reads
python3 scripts/audit.py dependencies                         # everything but Trivy's scan, which runs in the workflow
python3 scripts/audit.py links                                # every outside link and quotation, a few minutes
python3 scripts/audit.py ratchets                             # needs Ruff and coverage installed
python3 scripts/audit.py quarterly                            # what the quarter's review issue would say
```

It exits 1 when there are findings, 0 when there are none and 2 when it could not run. Without a token it skips the CodeQL alerts and says so. By hand, the dependencies audit skips the image scan, and the provenance when `gh` is missing. `--issue` updates the issue, as the workflow does, and needs a token. In the Actions tab, run `audit` by hand to confirm a fix without waiting.

## The repository's settings

The repository audit checks these. The job's token cannot read some of them, so the maintainer checks those by hand with `--admin`, in each quarterly review.

| Setting | Why | Checked |
|---|---|---|
| Ruleset "Protect main": no deletion, no force-push, changes only through a pull request with no approval needed. Every job in `ci.yml` and `change-rules.yml` is a required check, "What the change owes" included | So nothing reaches `main` untested, including from the maintainer | Weekly |
| "Protect main" also requires a branch to be up to date with `main` before it merges. Turned on 2026-12-21 | Two pull requests that each passed broke `main` together. Each is now tested with the other's changes before it merges | Weekly |
| Ruleset "Protect release tags" on `v*` tags: no deletion, no force-push, no update | A published version can never be moved or deleted | Weekly |
| Squash merging only, with the pull request's title and body as the commit | One Conventional Commit per change, which is what release-please reads | `--admin` |
| Merged branches deleted | No stale branches | `--admin` |
| Secret scanning and push protection | A key pushed by mistake is caught before it's public | `--admin` |
| Dependabot alerts and security updates | A vulnerable dependency is reported and patched | `--admin` |
| Private vulnerability reporting | Reports reach the maintainer privately ([SECURITY.md](../../SECURITY.md)) | Weekly |
| Issue forms in `.github/ISSUE_TEMPLATE/`, blank issues off | Reports ask people to leave out their settings and anything personal | A file in the repository |

The project has one maintainer, so pull requests need no approving review, and Scorecard's Code-Review check stays low until there are two.

## Workflow security

Workflows follow [GitHub's security hardening guide](https://docs.github.com/en/actions/reference/security/secure-use), and the audits of [zizmor](https://docs.zizmor.sh/audits/):

- **Pin every action to a full commit SHA**, with its version in a comment: `actions/checkout@3d3c42e… # v7.0.1`. A tag can be moved; a SHA cannot.
- **Grant the least the job needs.** `permissions` is read-only, or empty at the top of a workflow, with any writes granted to the one job that needs them.
- **Leave no token behind.** Every checkout sets `persist-credentials: false` unless the job pushes.
- **Keep actions current** with [Dependabot](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/secure-your-dependencies/auto-update-actions): `.github/dependabot.yml` opens one grouped pull request a week, titled `ci(deps): bump …`, and updates both the SHA and the version comment. It also watches `requirements/` (`build(deps)`), the `Dockerfile` and `deploy/compose.yaml`, whose images are pinned to digests.
- **Wait a week for a new release.** Every Dependabot entry has `cooldown: default-days: 7`, as zizmor's `dependabot-cooldown` audit recommends, so a compromised release has time to be caught and pulled. Security updates are never delayed.
- **Pass values through `env:`.** No `${{ }}` expression goes inside a `run:` script, even one GitHub sets, such as a commit SHA (zizmor: `template-injection`).
- **Run and scan what is pushed.** `publish-image.yml` builds, runs and scans amd64 and arm64 separately before the multi-architecture push, which reuses those builds.
