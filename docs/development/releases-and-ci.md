<!-- Diátaxis: reference -->
# Commits, releases and CI

Read this before writing a commit, changing a workflow or making a release.

<a id="commit-messages"></a>

## 💬 Commit messages

Commits follow [Conventional Commits 1.0](https://www.conventionalcommits.org/en/v1.0.0/) with commitlint's [`config-conventional`](https://github.com/conventional-changelog/commitlint/tree/master/%40commitlint/config-conventional) rules. `scripts/check_commit_msg.py` checks them as a commit-msg hook, and CI checks every commit in a pull request.

```text
fix(gate): keep remote roles that a job board tags Hybrid

Ashby marks some remote roles Hybrid when the office is optional, so the
gate dropped them. The workplace field is now read with the advert's wording.
```

- **The type** is one of `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`, `revert`, `style` or `test`, in lowercase.
- **The scope** is the module or area, in lowercase: `gate`, `init`, `cli`, `release`.
- **The summary** never starts like a sentence (`add …`, not `Add …`) and has no full stop. The whole header is at most 100 characters.
- **The body** says why, after a blank line. None of its lines is over 100 characters.
- **A breaking change** gets `!` after the type or scope, and a `BREAKING CHANGE:` footer saying what the user must run, such as `./rolecrawl init`.

A `feat` or `fix` summary becomes a line in the changelog, so write it for someone using the tool.

<a id="releases"></a>

## 🚢 Releases

[release-please](https://github.com/googleapis/release-please) keeps a release pull request open, updated on every push to `main`.

| Commit type | Version change | Changelog section |
|---|---|---|
| `fix` | Patch: 2.0.1 to 2.0.2 | Fixed |
| `feat` | Minor: 2.0.1 to 2.1.0 | Added |
| `perf`, `revert` | Patch | Changed |
| `!` or `BREAKING CHANGE:` | Major: 2.0.1 to 3.0.0 | Its type's section, marked breaking |
| `docs`, `refactor`, `test`, `build`, `ci`, `chore`, `style` | None on their own | Left out |

Merging the release pull request bumps `pyproject.toml` and `.release-please-manifest.json`, writes the `CHANGELOG.md` entry, tags `vX.Y.Z` and publishes the GitHub Release. Nobody edits `CHANGELOG.md` by hand. Before merging the release pull request, look at [the last macOS result](#when-the-tests-fail-on-macos), which no merge waits for. Settings are in `release-please-config.json`.

The workflow uses the `RELEASE_PLEASE_TOKEN` secret, a fine-grained token for this repository only (Contents and Pull requests: read and write). A pull request opened with the default token starts no workflows, so without it CI would never run on the release pull request.

### When one pull request holds several changes

A squash merge makes one commit, so release-please writes one line in the changelog, from the pull request's title. To give each change its own line in the changelog, put this at the end of the pull request's body ([release-please](https://github.com/googleapis/release-please#how-can-i-fix-release-notes)):

```
BEGIN_COMMIT_OVERRIDE
fix(gate): keep an advert whose pay notice is for one place

feat(preview): show the letter beside the CV
END_COMMIT_OVERRIDE
```

It is read from the body, so it can also be added after the merge. The release pull request takes it in at the next push to `main`.

### When it lists changes that are already released

release-please looks for the commit of the last release on `main`. When that commit is not there, it takes every commit since the first, and proposes a version that is far too high. That happens after the history of `main` is rewritten, since each rewritten commit gets a new ID ([decision 0056](decisions/0056-tell-release-please-where-the-last-release-is.md)).

1. Do not merge the release pull request.
2. Run `git fetch origin`. Then find the commit on GitHub's `main` that made the last release: `git log origin/main --grep "^chore(main): release" --format="%H %s" -1`.
3. Set [`last-release-sha`](https://github.com/googleapis/release-please/blob/main/docs/manifest-releaser.md#configfile) in `release-please-config.json` to that full ID, and merge the change. The release pull request then lists only what is new.
4. Once that release is out, take the setting away, as release-please's documentation asks. From then on release-please finds the last release by itself.

<a id="ci-in-detail"></a>

## 🔬 CI in detail

`.github/workflows/ci.yml` runs on every push to `main` and every pull request. It also runs every Wednesday at 06:11 UTC, so `main` is tested when nothing has changed. A new runner image or a Python point release can break it with no commit here. A pull request merges only once every job passes, but for the tests on macOS, which [are optional](#when-the-tests-fail-on-macos). A newer push to a pull request stops its older run. No push stops a run on `main`, as GitHub marks the commit of a stopped run as failed ([decision 0072](decisions/0072-every-run-on-main-finishes.md)).

| Job | Checks |
|---|---|
| Lint and types | Ruff and mypy from `requirements/lint.txt`. [Pinned and hashed packages](#pinned-and-hashed-packages) says which versions |
| Tests | `scripts/run_tests.py --coverage` on Python 3.12 to 3.14, and `coverage run -m unittest` on 3.15. They are the versions `requires-python` and the classifiers name. Then `coverage report` compares the total with the floor. Coverage is measured on Linux only |
| Tests on macOS and Windows | `scripts/run_tests.py --verbose` on `macos-latest` and `windows-latest`, on Python 3.12 and 3.15, with nothing installed ([decision 0012](decisions/0012-linux-macos-and-windows.md)). A text read or write that names no encoding is an error there. The first step prints the Python, the system and its encodings. A run that reaches the first time limit below prints every thread's stack and stops (`ROLECRAWL_TEST_WATCHDOG`, read by `tests/__init__.py`) |
| Install the wheel | `requirements/build.txt` with its hashes, then `pip install --no-deps --no-build-isolation .`. From outside the clone, it runs `rolecrawl --help`, fills in the review and research prompts and loads the places list. It checks the company list, two templates and the settings template and schema are present |
| Install the wheel on Windows | The same on `windows-latest` and Python 3.12, through `rolecrawl.exe`, the console script pip makes there ([decision 0012](decisions/0012-linux-macos-and-windows.md)). Its steps run in Git for Windows' bash, not PowerShell, so its script is the Linux job's. A test keeps the two the same |
| Hashed requirements | `scripts/lock_requirements.py --check`: every file in `requirements/` downloads with `--require-hashes` for each Python, system and architecture it serves. Every package in `requirements/image.txt` has a licence that can ship beside MIT |
| Commit messages | Every commit in a pull request |

`.github/workflows/change-rules.yml` runs `scripts/check_change.py` on every pull request, and again when its body is edited. It works out the change's tier, and fails a pull request that owes something that tier needs ([Workflow](workflow.md)). It reads the title and body through environment variables, never inside the command. It runs the base branch's copy of the script on the pull request, so a pull request cannot change the rules it is judged by. It checks the base branch out by name, so it judges against the base as it is when the check runs. The event's own base commit is the base at the last push, and a re-run keeps it.

- **Tests side by side.** `scripts/run_tests.py` runs up to four files of tests at once, each in a process of its own. A test that leaves something behind for another file stays hidden that way. So the job on Python 3.15 runs every test in one process, and so does `python3 -m unittest` ([decision 0069](decisions/0069-tests-run-side-by-side.md)).
- **Two Pythons on macOS and Windows.** They are the oldest and the newest supported. The versions between them behave like their neighbours there, and Linux tests them. On Windows each has a job. On macOS both share one, one after the other, since GitHub often has no second Mac free ([decision 0069](decisions/0069-tests-run-side-by-side.md)). A failure on the first never stops the second.
- **How an unnamed encoding becomes an error.** The macOS and Windows jobs set `PYTHONWARNDEFAULTENCODING=1` and `PYTHONWARNINGS=error::EncodingWarning`. From Python 3.15, UTF-8 is the default and the warning cannot fire. So the tests on the oldest Python carry this check. Once that is 3.15 or later, the check proves nothing.
- **Three time limits for the tests.** A file of tests stops itself after 10 minutes, and names the test that was running. On Linux with Python 3.15 one process runs the whole suite, and stops itself after 15. Should that fail, the step stops after 20 minutes. The job stops after 25, and after 45 on macOS, which has a step for each Python. GitHub shows the job as failed after either of the first two, and as cancelled after the third. The step has twice the time of a file, so a file that starts last and hangs is still named. A step that passes should take 8 minutes at most, or 12 as one process. When one takes more, look for what is slow, or raise all three limits and `OPTIONAL_MINUTES` in `scripts/audit.py`. A test keeps the first at 10 minutes or more, and each limit well below the next.
- **A new system.** Add its runner to `ci.yml` and its `Operating System` classifier to `pyproject.toml` together. A test checks that they match.
- **Only standard runners.** "The use of standard GitHub-hosted runners is free" in a public repository ([billing](https://docs.github.com/api/article/body?pathname=/en/billing/concepts/product-billing/github-actions)).

### See a failure of another system on Linux

Most tests that fail only on macOS or Windows expect something that Linux alone does. Each of these makes Linux behave like the other, for one test:

| What differs | Try it with |
|---|---|
| Windows runs a clone as `python rolecrawl` | `ROLECRAWL_PROGRAM="python rolecrawl" python3 -m unittest <test>` |
| macOS keeps its temporary folder behind a link | `ln -s "$(mktemp -d)" /tmp/linked`, then `TMPDIR=/tmp/linked python3 -m unittest <test>` |
| A new computer has no nvm | `NVM_DIR="$(mktemp -d)" python3 -m unittest <test>` |
| An encoding that is not named is an error, before Python 3.15 | `PYTHONWARNDEFAULTENCODING=1 PYTHONWARNINGS=error::EncodingWarning python3.12 -m unittest <test>` |

### When the tests fail on macOS

`Tests on macos-latest` runs on every pull request, and a pull request may merge without it. "During periods of high demand, jobs that run on macOS runners may take longer to start" ([GitHub](https://docs.github.com/api/article/body?pathname=/en/actions/reference/limits)). When GitHub has no Mac free, it cancels the job before its first step, after about 15 minutes. [Decision 0032](decisions/0032-macos-tests-are-optional-for-merging.md) says why no merge waits for that.

GitHub marks a commit as failed for a cancelled job as for a failed one. "Successful check statuses are `success`, `skipped`, and `neutral`" ([GitHub](https://docs.github.com/api/article/body?pathname=/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)). So check first that every other job passed: one that failed is a real failure, with or without a Mac. Then open the macOS job to see which it was:

| The macOS job | What it means | What to do |
|---|---|---|
| Is still queued | No Mac is free yet | Merge without it |
| Was cancelled, and has no steps | No Mac came free | Merge without it. To try again, re-run that job from the run's page, "up to 30 days after its initial run" ([GitHub](https://docs.github.com/api/article/body?pathname=/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)) |
| Was cancelled after its first step, by a newer push to the pull request | Nothing about the code, unless one of its steps failed | Look at the newer run |
| Failed, or was cancelled at its limit of 45 minutes | The tests fail or hang on macOS | Read its log: the name of the step says which Python. Fix the cause in the same pull request. If `main` fails there too, open an issue, or use the audit's |

After a merge, the weekly [repository audit](#what-counts-as-a-finding) reads the last macOS results on `main`. It keeps a failure in its issue until a later run passes. A release does not wait for macOS either. So before merging a release pull request, look at the last macOS result on `main`:

```sh
python3 scripts/audit.py repository
```

It prints a finding for each optional check that last failed, or that has no result in 15 days. Fix a failure before the release, or say in the release pull request why it can wait.

### When a new Python is released

Add it to the matrix and the classifiers together; a test checks they match. The test reads the first `python:` list in `ci.yml`, which is the Linux job's, so keep that job first. On Windows, move the newer of the two Pythons up to it. On macOS, do the same in the steps of `test-macos`. Add it to the `test` lock in `scripts/lock_requirements.py` too, and run the script. When a Python reaches its end of life, take it out of all three, and raise `requires-python` past it. The weekly dependencies audit reports either, from [Python's release cycle](https://peps.python.org/api/release-cycle.json). A version joins once its status is `bugfix` or `security`, and leaves at `end-of-life`.

### Pinned and hashed packages

Every Python package a workflow or the image installs comes from a file in `requirements/`, with every version pinned and every file of it hashed. It's installed with `pip install --require-hashes --only-binary ':all:'` ([pip's secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/)). So a file that was changed or replaced on PyPI stops the build. A source distribution where a wheel was expected stops it too.

The project itself is then installed with `--no-deps --no-build-isolation`: pip cannot hash a local folder, and an isolated build would fetch `setuptools` unchecked. One package with no hash fails the whole install: "when at least one requirement has hashes, hashes become required for all requirements" ([pip](https://raw.githubusercontent.com/pypa/pip/main/docs/html/topics/secure-installs.md)). [Decision 0004](decisions/0004-pinned-and-hashed-supply-chain.md) says why it is done this way.

A tool's version is never put in a workflow, where Dependabot cannot read it. It goes in one of these files:

| File | Installed by |
|---|---|
| `requirements/lint.txt` | Lint and types, and the ratchets audit: Ruff and mypy |
| `requirements/test.txt` | Tests, and the ratchets audit: coverage, on every Python in the matrix |
| `requirements/build.txt` | Both Install the wheel jobs, and `publish-package.yml`: `build` and `setuptools`, for Linux and Windows. `colorama` is marked for Windows, the only system `build` needs it on |
| `requirements/image.txt` | The `Dockerfile`: the `api` extra's packages and `setuptools`, for amd64 and arm64 |

Nobody edits them by hand. `scripts/lock_requirements.py` writes them, using only pip and PyPI's JSON API. It keeps each version that a file already pins, so one that Dependabot moved stays moved. It checks each file by downloading it with `--require-hashes` for every Python, system and architecture it serves:

```sh
python3 -m venv /tmp/lock && /tmp/lock/bin/python scripts/lock_requirements.py
```

Dependabot moves a version and its hashes. When a new version needs a package missing from the file, CI's Hashed requirements job fails; run the script again. Run it too after changing its `LOCKS` table.

Ruff, mypy and coverage stay at the versions Fedora ships. That is a project choice: the hooks run your system's own tools, so on Fedora they agree with CI. On another system the versions can differ, so install the pinned ones with pipx ([Environment setup](../../CONTRIBUTING.md#environment-setup)). Dependabot proposes them in a pull request of their own, the `fedora-tools` group. Merge it only when Fedora ships those versions, or close it. `dnf info ruff python3-mypy python3-coverage` shows them, on a Fedora machine.

The script cannot lock a dependency that only one architecture needs (a `platform_machine` marker), and stops if it meets one.

pip reads a marker on the machine running it, whatever `--platform` says. So for Windows the script reads each `os_name`, `sys_platform` or `platform_system` marker itself. It asks pip for a dependency that only Windows needs, and writes it with a `sys_platform == "win32"` marker. It stops on a dependency this machine needs and Windows does not. `--check` reads each line's marker for every Python and system, and gives pip only the lines that one needs.

Two things are not pinned:

- **pip itself.** `actions/setup-python` provides it, and that action is pinned by SHA. In the image, it comes with the base image, and is removed after the install.
- **The image's Debian packages,** such as git and Chromium. The `Dockerfile` installs Debian's current version at each build, so a rebuild picks up security fixes.

The image ships the packages in `requirements/image.txt` beside rolecrawl's MIT licence, and other software under its own ([Licences in the image](container.md#licences-in-the-image)). So `--check` also reads each one's licence from PyPI's JSON API, and stops on one that cannot ship beside it. No audit looks for a changed licence, because the licence of a published version never changes. The other files hold CI's own tools, which nobody receives, so they are not checked.

| Rule | What the script does |
|---|---|
| Allowed | MIT, BSD-2-Clause, BSD-3-Clause, Apache-2.0, ISC, PSF-2.0, MPL-2.0 |
| Read from | `license_expression` ([PEP 639](https://peps.python.org/pep-0639/)). If that is empty, `license` when it is an expression of the allowed identifiers. Otherwise the licence classifiers |
| `OR` and `AND` | `OR` passes when one side is allowed, and `AND` when both are |
| More than one classifier | A choice: one allowed classifier passes |

Anything else stops the check, naming the package, so read that package's licence by hand. The allowed licences are `ALLOWED` and `CLASSIFIERS` in the script, and changing the script is Ask tier.

<a id="tested-on-macos-and-windows"></a>

## 🧪 Tested on macOS and Windows

Linux is tested in CI on every change, and by hand. macOS and Windows are tested in CI only. CI is the project's set of automatic checks. GitHub often has no Mac free, so a change may merge before its tests have run there. This is what CI proves, and what is still to be tried on a real machine. If you use rolecrawl on a Mac or a Windows machine, please [report](https://github.com/sgarciagallego/rolecrawl/issues) what works and what fails. When someone confirms an item on a real machine, it leaves the last column. It goes in the list under the table, with who tried it and when.

What CI runs for real on macOS and Windows:

- the whole test suite, on GitHub's macOS and Windows runners, on Python 3.12 and 3.15. On 3.12, any text read or written without naming UTF-8 fails
- the built package, installed on Windows and run as `rolecrawl.exe --help`, with its prompts, templates, lists and settings files read from it
- one page printed to PDF by the runner's own browser, and its pages counted, on both
- two processes sharing the lock, a file held open while it is moved, and a file made for every name Windows reserves, on both
- the LaunchAgent's file, checked with Apple's `plutil -lint`, on macOS
- the Windows task as `schedule` writes it, registered with `schtasks`, read back and deleted, on Windows. CI's account is an administrator, and the task is registered turned off, so it never starts there
- Windows' own long-paths setting, read from the registry, and its console asked whether it takes colour, on Windows. CI's output is no console, so no colour was seen

The rest of the tests fake what each system's own programs would answer.

| Part | Tested in CI | Not yet tried on a real Mac or Windows machine |
|---|---|---|
| Installing | The package on Windows, from its wheel. How a clone names its command on each system, faked | `pipx install rolecrawl` on a Mac or Windows machine. `python rolecrawl <command>` from a clone on a real Windows machine. Where only the `py` launcher is on `PATH`, a message's `python rolecrawl` would not run as printed |
| Folders, encoding, line endings | Where each kind of file goes, and UTF-8 with LF line endings, on each runner | |
| File names and long paths | Names Windows reserves, made as real files | A deep vault with Windows' long paths off |
| Files another program holds | Two processes, and a file held open, on each runner | Obsidian, OneDrive or antivirus really holding a file. A role's folder really held for two hours, and the alert that follows |
| Finding a browser and printing | One page printed and counted with the runner's browser | A browser installed for one user only. Whether the Windows task sees a `CHROME_PATH` set with `setx`. Edge printing a CV that matches the Linux PDF. Chrome on a Mac printing without a keychain prompt |
| Claude Code | That `claude.exe` is found, and `claude.cmd` refused, with the program faked | A real draft through `claude.exe` on Windows. Whether an npm install there gives `claude.cmd` |
| The key file and logs | Reading the key file, and writing `watch.log` and `pipeline.log`, in the suite on each runner | The watcher's log when Task Scheduler starts it under `pythonw.exe` |
| Scheduling on macOS | The LaunchAgent's file, accepted by `plutil -lint`, and the `launchctl` calls, faked | The LaunchAgent starting at login and starting again after a crash. A run starting after the Mac wakes. The Login Items notice. `launchctl bootstrap` straight after `bootout` |
| Scheduling on Windows | The task's file accepted by `schtasks` and deleted again, as an administrator. Its other `schtasks` calls, faked | Registering the task from a standard account. The task starting at logon, running past 72 hours and starting again after a crash. No console window showing, for the watcher or for a program a run starts |
| Desktop alerts on macOS | That `osascript` is called with the right arguments, faked | The banner showing, under which app's name, and whether macOS asks permission first |
| The terminal | That Windows' console is asked for colour, for real, though CI has no console to show it | Colour in the classic Windows console and in Windows Terminal. Line editing at `init`'s questions on a Mac, where Python may use libedit |
| Notes only in the cloud | That a note marked as a placeholder is left unread, faked | That the watcher leaves a real iCloud Drive or OneDrive placeholder in the cloud, and the marks a real one carries |
| The container | | Docker Desktop on a Mac or Windows machine |

Tried on a real Mac or Windows machine: nothing yet.

<a id="what-a-release-publishes"></a>

## 📦 What a release publishes

Publishing a GitHub Release starts two workflows:

| Workflow | Publishes |
|---|---|
| `publish-package.yml` | The sdist and wheel, attached to the release with a `SHA256SUMS` file. They are published to [PyPI](https://pypi.org/project/rolecrawl/) with Trusted Publishing, which needs no token and records the build's provenance ([PEP 740](https://peps.python.org/pep-0740/)) |
| `publish-image.yml` | The container image, to GitHub's registry |

PyPI shows the README on its own page, where a relative link opens nothing. So `setup.py` points each one, in Markdown or in HTML, at the release's tag on GitHub as the package is built. `README.md` itself keeps its relative links ([decision 0025](decisions/0025-readme-links-that-open-on-pypi.md)).

The images:

| Image | For |
|---|---|
| `ghcr.io/sgarciagallego/rolecrawl:<version>` | Any AI with a key, or a server of your own |
| `ghcr.io/sgarciagallego/rolecrawl:<version>-claude-code` | A Claude plan as well. It is the same image with the Claude Code CLI (`CLAUDE_CODE=1`), installed from its pinned npm package and checked against a pinned SHA-512 |

The Claude Code CLI's version and both hashes are `ARG` lines in the `Dockerfile`, which Dependabot cannot see. So the weekly dependencies audit compares the pin with npm's `time` field. It reports a pin published over 30 days before the newest version that is at least 7 days old, on both architectures. The 7 days match [Dependabot's cooldown](#workflow-security). To move it, follow the `Dockerfile`'s comment.

Each also gets `<major>.<minor>`, `<major>` and `latest` tags, for amd64 and arm64. Before anything is pushed, `scripts/check_image.sh` runs the image ([decision 0017](decisions/0017-git-in-the-image-and-a-check-that-it-runs.md)). It runs as the image's own user, with no network and no AI, and fails unless:

- each digest pinned in the `Dockerfile` and `deploy/compose.yaml` is an index, which lists every architecture
- `python3`, `git`, `node` and Claude Code are built for the image's own architecture
- `git`, `chromium`, `pdfinfo`, `pdftotext`, `node` and `rolecrawl` are found
- `rolecrawl --help` exits 0
- Python prints nothing on stderr as it starts

Add a program to the script's list when the image needs a new one. The script only looks for each program, so try two things by hand in the container:

| After a change to | Try |
|---|---|
| git, or finding new companies | `rolecrawl discover --dry-run`: it downloads the registry |
| Chromium, or printing | Print a CV to PDF |

The image is then scanned with [Trivy](https://github.com/aquasecurity/trivy-action), and a critical or high vulnerability with a fix available stops the release. What is pushed carries an SBOM and signed build provenance, which anyone can check:

```sh
gh attestation verify oci://ghcr.io/sgarciagallego/rolecrawl:<version> --owner sgarciagallego
```

By default, the command accepts an attestation only when it is [SLSA provenance](https://cli.github.com/manual/gh_attestation_verify).

A fix that Debian or Python publishes after a release reaches the image only when it is rebuilt. The weekly dependencies audit scans both `latest` images on each architecture with Trivy, as before a push. It reports any critical or high vulnerability with a fix, and a provenance that fails to verify. What to do with a stale image depends on Dependabot's pull request for the base image's digest:

| When | Then |
|---|---|
| It is open | Merge it with `Release-As: <next patch>` in its body. The body becomes the commit's, so release-please opens a release for it |
| It is merged, but no release has followed | Release a patch: merge a pull request with `Release-As: <next patch>` in its body. Rebuilding the old tag would keep the old base image |
| Otherwise | Run `publish image` by hand with the latest release's tag, never an earlier one. The run updates the packages the `Dockerfile` installs, and Trivy scans it before the push. The base image stays at the tag's digest |

Set up once for the repository:

- **PyPI:** on pypi.org, open your account, then Publishing, and add a pending publisher. Give the project `rolecrawl`, this repository, the workflow `publish-package.yml` and the environment `pypi`. Then create the `pypi` environment under the repository's Settings, Environments.
- **The image's visibility:** GitHub makes a new package private. After the first release, open it under the repository's Packages and set its visibility to public, or `docker pull` asks for a login.
- **The card for a link to the repository:** GitHub takes a PNG under 1 MB, and only by hand ([GitHub](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/customizing-your-repositorys-social-media-preview)). Make it from the drawing with Chrome or Chromium, from the project root. In place of `chromium`, put the name your browser has ([the names to try](../install.md#finding-the-browser)):

  ```sh
  chromium --headless --hide-scrollbars --window-size=1280,640 --screenshot="$HOME/social-preview.png" "file://$PWD/docs/images/social-preview.svg"
  ```

  Then open the repository's Settings. Under Social preview, choose Edit and then Upload an image. Pick `social-preview.png` in your home folder. Do it again when the drawing changes ([The mark](documentation.md#the-mark)).
- **The release token:** a release published with the default token starts no workflows. So both rely on the `RELEASE_PLEASE_TOKEN` secret, as CI on the release pull request does. Without it, run each workflow by hand with the tag. `publish package` never replaces a file the release already has: it stops. If a run stopped part way, delete the files it attached, then run it again.

### Versions

A major version means the user has to do something, such as run `./rolecrawl init` to convert their notes. Keep them rare. Change a format behind a deprecation in a minor release where you can. Gather breaking changes into one major release rather than several in a row.

What a rename costs depends on where the name is stored:

| Name | Stored in | Release |
|---|---|---|
| A status | Every role's note, in `Roles/` and `Archive/`, and any view the user made | Major. `init` rewrites the notes after a backup |
| A property key | The same, and the CSV export | Minor while the earlier key is read too and keeps its column. `init` offers to rewrite the notes. A major release drops the earlier key ([decision 0044](decisions/0044-properties-with-clear-names.md)) |
| A command or an option | The user's scripts, timers and habits | The new name comes with the old one [deprecated](terminal-output.md#deprecating-a-command-or-option). A major release removes the old one |
| A label, a view's name, help text or a message | The tracker file and the code | Any minor release |

- **A status is an interface,** because [The board and its notes](../board-reference.md#statuses) documents it. A view the user made that filters on the old name stops matching, even once `init` has rewritten the notes.
- **A renamed status goes in `names.RENAMED`,** with its new name and, in a comment, the release that renamed it.
- **A new label reaches a user only when they rewrite the tracker's views.** They run `./rolecrawl tracker`, or accept the offer in `init`. So the summary of such a change says to.
- **An earlier name that rolecrawl still finds is supported until a major release drops it.** `tracker.EARLIER_BASE`, the tracker file's, is one, and `names.WHY_NOT`, a property's, is another.

<a id="checks-on-the-code"></a>

## ✅ Checks on the code

| Workflow | When | Checks |
|---|---|---|
| `ci.yml` | Every pull request and push to `main`, and weekly | The jobs under [CI in detail](#ci-in-detail) |
| `change-rules.yml` | Every pull request, and each edit to one | The tier, and what it owes: tests, docs, an issue, an accepted design note, a golden run. Each area's checklist is ticked or answered. No generated file is edited by hand |
| `image.yml` | A pull request that changes the `Dockerfile`, `.dockerignore`, `requirements/image.txt`, `deploy/install-claude-code.py`, `scripts/check_image.sh` or this workflow | Both images build for amd64 and pass `scripts/check_image.sh`. It is not a required check: one that a path filter skips would block every other pull request |
| `codeql.yml` | Every pull request, push to `main`, and weekly | CodeQL on the Python code and the workflows |
| `scorecard.yml` | Every push to `main`, and weekly | [OpenSSF Scorecard](https://scorecard.dev), published so anyone can read the result |
| `audit.yml` | Daily, weekly, monthly or quarterly, depending on the audit, and by hand | The [scheduled audits](#scheduled-audits): what drifts from these rules with no commit |

The coverage floor only goes up: raise `fail_under` in `pyproject.toml` when tests raise the figure. The monthly ratchets audit measures it on Python 3.15, the one version that both `requirements/lint.txt` and `requirements/test.txt` are locked for. When the total is 2 points or more over the floor, it asks for the floor at the total less 1. The 1-point margin covers small differences between Pythons. It is this project's choice, not a published standard. The modules with least coverage talk to the network or to the AI (`discover.py`, `run.py`, `research.py`), where tests fake the other side.

<a id="scheduled-audits"></a>

## ⏰ Scheduled audits

Some drift needs no commit: a setting changed in GitHub's interface, a workflow GitHub turned off, a score that fell. A check on each change cannot see it. So `scripts/audit.py` looks on a schedule, and `.github/workflows/audit.yml` runs it. [Decision 0015](decisions/0015-scheduled-audits.md) says why these audits and no others.

| Audit | When (UTC) | Checks |
|---|---|---|
| `repository` | Mondays at 07:23 | The two rulesets against [the settings below](#the-repositorys-settings), and private vulnerability reporting. Every workflow is active, and the scheduled runs of `ci.yml`, `codeql.yml` and `scorecard.yml` passed in the last 15 days. So did the tests on macOS, the last time they ran on `main`. Each audit job passed last time. No CodeQL alert is open, no Scorecard score is under its floor, and no Dependabot pull request has waited over 14 days. The `fedora-tools` group is left out, as it waits for Fedora |
| `dependencies` | Mondays at 07:37 | No action a workflow uses is archived. The Claude Code pin is under 30 days behind, and CI tests every supported Python. The alias the review uses gives the model in `REVIEWED_MODELS`. The published images have no fixed critical or high vulnerability, and their provenance verifies |
| `links` | The 2nd of each month at 07:41 | Every outside link in the written pages, apart from the decisions, answers and has not moved for good. A decision's sources are listed in [Sources](sources.md), which is checked. A quotation of 12 characters or more in the development pages and checklists is in the words of the next outside link on its line. Some sites refuse the audit (401, 403 or 429), fail after three tries or disallow it in robots.txt. The run's log lists them, and they are not reported |
| `platforms` | Every day at 05:17 | A few real job boards on every platform, every job feed and the registry of companies can still be read. They give adverts, and on most job boards at least half of those have a title, a link, a place, a date and a text |
| `ratchets` | The 2nd of each month at 07:47 | Each of Ruff's five complexity limits fails one lower, so it sits at the worst function. The coverage floor is less than 2 points under the total |
| `quarterly` | The 3rd of January, April, July and October at 07:53 | Checks nothing itself. It opens "Quarterly review, `<year>` Q`<n>`", assigned to the maintainer, with the checklist in `.github/audit/quarterly-review.md`. It fills in the day the last review was opened, or "none", and links that review if it is still open. It opens one issue a quarter, and never edits or closes it |

GitHub can start a scheduled run hours after its time, so nothing may count on its hour. Do not take a late run for a missing one.

Each audit is a subcommand, a job and a line of the schedule. The rules, such as `SCORECARD_FLOORS`, are constants in `scripts/audit.py`, so changing one is Ask tier.

### How the audits run

| Part | Rule |
|---|---|
| The script | One file, `scripts/audit.py`, on the standard library. The links audit also uses rolecrawl's own guarded openers, in `web.py` and `connections.py`. The platforms audit reads with `collect.py` itself |
| Isolation | It runs with `python3 -I`, so neither the environment nor the working folder adds to the import path |
| Forks | Every job has `if: github.repository == 'sgarciagallego/rolecrawl'`, so none runs in a fork |
| Permissions | None at the top of the workflow. Each job has `contents: read` and `issues: write`, and any other read it needs, with the reason beside it |
| Secrets | None but the job's own `GITHUB_TOKEN` |
| An AI | Never called, and no agent runs from CI. The maintainer runs the golden cases, and may give the quarterly review's reading to an agent session of their own ([Workflow](workflow.md#keeping-the-standard)) |
| Text from outside | A fetched page is only compared, never run |
| Two runs at once | One concurrency group for each audit, with `cancel-in-progress: false`. A run that has started finishes |
| Time | 30 minutes for each job, and 60 for the platforms audit. A site can ask for a rest of 15 minutes before the second try, which has up to 20 |

GitHub also turns off the schedules of a new fork: "When a public repository is forked, scheduled workflows are disabled by default" ([GitHub](https://docs.github.com/api/article/body?pathname=/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows)).

### What counts as a finding

The table of audits says what each one checks. These rules settle the less obvious cases.

**Repository**

- **A cancelled or skipped run counts as neither passed nor failed.** Someone stopped it, or it had nothing to do.
- **An optional check is judged on its own,** by its last result in any run of `ci.yml` on `main`. A failure is a finding, and so is no result in 15 days. A job counts as soon as it ends, though the rest of its run still waits. When a run was tried more than once, every try counts, the newest first. A job that GitHub cancelled before its first step is no result, and nor is one that someone stopped. If its tests had failed on the older Python by then, it is a failure. One stopped at its time limit is a failure, shown as `timed_out`.
- **Runs of a pull request are left out.** GitHub lists them by the name of their branch, so one from a fork's `main` would count as this repository's.
- **A scheduled run of `ci.yml` that only optional checks kept from passing is not a finding.** If another job failed too, it is.
- **An audit job is judged by its latest finished run,** among the last 100 runs of `audit.yml`.
- **A floor in `SCORECARD_FLOORS` is a score the project has accepted.** A score under it is a finding. So is a check with no floor, and a floor whose check Scorecard no longer reports.
- **A score of -1 is skipped,** because Scorecard gives it when a check is inconclusive.
- **Scorecard's own code scanning alerts are not read.** The floors stand for them, and the quarterly review reads them once.

**Dependencies**

- **A page or an answer that has changed shape is not a pass.** When the script cannot read the alias in Claude Code's model table, that is a finding.
- **Each image is scanned by its digest,** for `linux/amd64` and `linux/arm64`. A missing architecture is a finding.
- **All the vulnerabilities of one image on one architecture are one finding.**

**Links**

- **Broken at the first try:** a 404 or 410, a name that does not resolve, a certificate that fails or a refused connection.
- **Tried up to three times, 30 seconds apart:** a timeout, a reset or a 5xx. Each try has 20 seconds. A site that fails every try is listed, and its other links are not fetched.
- **Listed, and not a finding:** a site that refuses automated readers. Nothing in this repository can fix that.
- **One request at a time to each site,** at least a second apart, and up to eight sites at once. A longer `Crawl-delay` in robots.txt is kept, and a site that asks for over 30 seconds is listed instead.
- **robots.txt is read first.** The audit never fetches an address it disallows, nor anything from a site whose robots.txt is out of reach.
- **The user agent names the audit** and links to its script, so a site can see who is asking.
- **It collects no adverts.** It is a tool for the pages, not part of rolecrawl, and it refuses the sites in `sites.NEVER_READ`.

**Platforms**

- **It reads as a run does:** the same readers, robots.txt, pauses and second try, in an empty home with the tests' made-up person ([decision 0066](decisions/0066-a-daily-check-of-every-job-board-platform.md)).
- **Six job boards on each platform a day,** and others the next day, so no company is asked daily. Pinpoint has 15, as about half its companies turn readers away. The registry lists none on HiBob, so the two known ones there are asked every day.
- **One job board that fails is not a finding.** A platform or a feed with no advert at all is one. So is a part, such as the date, that most of a platform's job boards no longer give.
- **Most of a platform's job boards that stop partway are a finding.** The adverts that did come in would hide it.
- **A platform is listed in the log, and is not a finding, when nothing can be said of it.** Either none of its job boards is known, or the few that are known have no advert now.
- **With the network out, it could not run.** It says so and exits 2, as any audit does.
- **A platform in `CLOSED` is one that turns every reader away.** It is a finding when one of its job boards answers again, so that the guides can say so.
- **A platform in `REFUSES_GITHUB` turns away GitHub's network, and answers others.** The log lists it, and an answer in a new form is a finding all the same. Read it from your own machine, with the command below.
- **What a site does to one person's address does not show here.** Each run looks after that itself ([When a job board cannot be read](pipeline.md#when-a-job-board-cannot-be-read)).

**Ratchets**

- **A finding on a complexity limit** gives the lowest value that passes, and the function that sets it.

### Where findings go

Each audit but the quarterly one keeps one issue, labelled `audit` and assigned to the maintainer. They are "Audit: repository", "Audit: dependencies", "Audit: links and sources", "Audit: job boards and feeds" and "Audit: ratchets". The script creates the label if it is missing.

It finds its issue by a hidden marker at the start of the body, such as `<!-- audit: links -->`, so a new title does no harm. It counts only an issue opened by the workflow or the repository owner's account. Each finding also has a key that stays the same from run to run. It is in a comment at the end of the finding's line, such as `<!-- key: ruleset:strict -->`. To read the keys, open the issue's body as if to edit it.

| Situation | What the script does |
|---|---|
| Findings, and no open issue | Opens one, with each finding as a checkbox, linking the audit's last closed issue |
| Findings, and an open issue | Rewrites the body, and comments only on findings the body did not list, so nobody is notified twice |
| No findings, and an open issue | Comments "All clear" with the run's link, and closes it |
| No findings, and no open issue | Nothing |
| A finding returns after its issue closed | Opens a new issue that links the old one. A closed issue is never reopened |

A finding is a state. It goes when a run no longer sees it, and ticking its box changes nothing. Each finding says how to fix it. [Keeping the standard](workflow.md#keeping-the-standard) says how a finding becomes a change.

Text from outside reaches an issue only inside a code span on one line. That covers a pull request's title, a redirect's address and an answer from npm, Trivy or Scorecard. So it cannot add a checkbox, link or mention anyone.

### What red means

A finding never turns a run red: it goes to the issue. A run is red only when the audit could not run. That means an API failed after three tries, an answer could not be read, or the token was missing. GitHub emails a failed scheduled run to whoever created the workflow, last changed its schedule or turned it back on. The next repository audit also lists it in its issue.

### The 60-day rule

GitHub turns off every scheduled workflow in a public repository after 60 days with no activity, this one too. It does not say what counts as activity. The repository audit reports any other workflow turned off, but it cannot report itself.

GitHub can also drop a run when it is busy, so a schedule with no completed run in 15 days is a finding. After a quiet spell, turn each one back on:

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
python3 scripts/audit.py platforms                            # real job boards on every platform, about a minute
python3 scripts/audit.py ratchets                             # needs Ruff and coverage installed
python3 scripts/audit.py quarterly                            # what the quarter's review issue would say
```

The platforms audit reads every job feed each time, and some allow only a few readings a day. So leave six hours between two runs of it.

Each audit exits 1 when there are findings, 0 when there are none and 2 when it could not run. Without a token it skips the CodeQL alerts and says so. By hand, the dependencies audit skips the image scan, and the provenance when `gh` is missing. `--issue` updates the issue, as the workflow does, and needs a token. In the Actions tab, run `audit` by hand to confirm a fix without waiting. Its `audit` input picks one audit, or all of them.

<a id="the-repositorys-settings"></a>

## 🔧 The repository's settings

The repository audit checks these. GitHub shows some of them only to an admin, which the job's token is not. So the maintainer checks those by hand with `--admin`, in each quarterly review. A test compares this table with the settings the script expects, so change both together.

| Setting | Why | Checked |
|---|---|---|
| Ruleset "Protect main": no deletion, no force-push, changes only through a pull request with no approval needed. Every job in `ci.yml` and `change-rules.yml` is a required check, `What the change owes` included. The exception is `Tests on macos-latest`, which is optional (`OPTIONAL_CHECKS` in `scripts/audit.py`) | So nothing reaches `main` untested on Linux and Windows, including from the maintainer. [macOS is optional](#when-the-tests-fail-on-macos), because GitHub often has no Mac free. A macOS check that is required again is a finding. So is a required check that no job reports, because it blocks every merge | Weekly |
| "Protect main" also requires a branch to be up to date with `main` before it merges | Two pull requests can each pass and still break `main` together. Each is tested with the other's changes before it merges | Weekly |
| Ruleset "Protect release tags" on `v*` tags: no deletion, no force-push, no update | A published version can never be moved or deleted | Weekly |
| Squash merging only, with the pull request's title and body as the commit | One Conventional Commit per change, which is what release-please reads | `--admin` |
| Merged branches deleted | No stale branches | `--admin` |
| Secret scanning and push protection | A key pushed by mistake is caught before it's public | `--admin` |
| Dependabot alerts and security updates | A vulnerable dependency is reported and patched | `--admin` |
| Private vulnerability reporting | Reports reach the maintainer privately ([SECURITY.md](../../SECURITY.md)) | Weekly |
| Issue forms in `.github/ISSUE_TEMPLATE/`, blank issues off | Reports ask people to leave out their settings and anything personal | A file in the repository |

A ruleset that is missing, inactive or aimed at another branch or tag is a finding, as is one that lacks a rule.

The project has one maintainer, so pull requests need no approving review, and Scorecard's Code-Review check stays low until there are two.

<a id="workflow-security"></a>

## 🔒 Workflow security

Workflows follow [GitHub's security hardening guide](https://docs.github.com/en/actions/reference/security/secure-use), and the audits of [zizmor](https://docs.zizmor.sh/audits/):

- **Pin every action to a full commit SHA**, with its version in a comment: `actions/checkout@3d3c42e… # v7.0.1`. A tag can be moved; a SHA cannot. GitHub also offers a lockfile for a workflow's dependencies, which it calls "the strongest protection available, and supersedes SHA pinning for repositories that adopt it" ([secure use](https://docs.github.com/api/article/body?pathname=/en/actions/reference/security/secure-use)). Leaving it out is a project choice.
- **Pin every image to a digest.** Docker: "By pinning your images to a digest, you're guaranteed to always use the same image version" ([build best practices](https://docs.docker.com/build/building/best-practices.md)). To take a digest by hand, download the image's index from its registry and hash it with SHA-256. The result must be the digest that the registry names.
- **Grant the least the job needs.** `permissions` is read-only, or empty at the top of a workflow, with any writes granted to the one job that needs them.
- **Leave no token behind.** Every checkout sets `persist-credentials: false` unless the job pushes.
- **Keep actions current** with [Dependabot](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/secure-your-dependencies/auto-update-actions): `.github/dependabot.yml` opens one grouped pull request a week, titled `ci(deps): bump …`, and updates both the SHA and the version comment. It also watches `requirements/` (`build(deps)`), the `Dockerfile` and `deploy/compose.yaml`, whose images are pinned to digests.
- **Wait a week for a new release.** Every Dependabot entry has `cooldown: default-days: 7`, as zizmor's `dependabot-cooldown` audit recommends, so a compromised release has time to be caught and pulled. Security updates are never delayed.
- **Pass values through `env:`.** No `${{ }}` expression goes inside a `run:` script, even one GitHub sets, such as a commit SHA (zizmor: `template-injection`). Quote the variable in the script: `"$BASE_SHA"`.
- **Schedule off the hour.** GitHub: "High load times include the start of every hour. If the load is sufficiently high enough, some queued jobs may be dropped" ([schedule](https://docs.github.com/api/article/body?pathname=/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)).
- **Run and scan what is pushed.** `publish-image.yml` builds, runs and scans amd64 and arm64 separately before the multi-architecture push, which reuses those builds.
