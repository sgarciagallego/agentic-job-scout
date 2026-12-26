# Contributing to rolecrawl

Thanks for helping. This guide says how to report a problem, propose a change and make one, whoever or whatever makes it.

You can help by:

- [reporting a bug](#report-a-bug), or a job the pipeline judged wrongly
- [proposing a change](#share-ideas), such as a new job source or a better rule
- [fixing a bug or adding a feature](#contribution-workflow)
- improving the docs

rolecrawl only reads public job boards and feeds, within their terms. A change that reads LinkedIn, Indeed, Glassdoor or Levels.fyi, or applies for a job on the user's behalf, will not be accepted.

<a id="rolecrawl-overview"></a>

## 🔭 rolecrawl overview

rolecrawl is a job search pipeline you run for yourself. It collects adverts, drops the ones that break your rules, has an AI review the rest, and tracks them in Obsidian. The [README](README.md) says what it does and how to use it.

It's written in Python, standard library only, and almost all of it is written by AI coding agents. That's why every rule a change must follow is written down, and checked by a test where it can be.

<a id="ground-rules"></a>

## 🤝 Ground rules

- **Be kind.** Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
- **Follow the project's rules.** They're in [AGENTS.md](AGENTS.md). It's written for coding agents, but its conventions and boundaries are the rules for everyone.
- **Keep personal data out.** Leave your settings, CV and anything personal out of issues, commits and tests. A job title, a country and the advert's link are usually enough to reproduce a problem. `tests/config.toml`, `tests/evidence.md` and `tests/golden.json` hold a fictional user and public adverts only.
- **Report a security problem privately,** as [SECURITY.md](SECURITY.md) describes, never in a public issue.

<a id="share-ideas"></a>

## 💬 Share ideas

For anything bigger than a bug fix, open an issue first with the **Planned change** form. Say what changes for the user, and give acceptance criteria someone else could check.

Changes are sorted into three tiers, Ship, Show and Ask, by the paths they touch ([the workflow](docs/development/workflow.md#which-tier)). An Ask change needs a design note first. Write it from [the template](docs/development/decisions/template.md), and wait for the maintainer to accept it before writing code. Ask changes include a new command or setting, a prompt, a new job source, a dependency, a workflow, a breaking change and a convention.

<a id="before-you-start"></a>

## 📦 Before you start

You need:

- Linux or macOS. rolecrawl runs on Windows too. But its commit hooks call `python3`, the agents' hooks run through bash, and the capped test command uses systemd. So developing it is supported on Linux and macOS only. On Windows, WSL gives you a Linux system; it is untested.
- Python 3.12 or later, and Git
- a GitHub account, to open issues and pull requests
- for most code changes, nothing else: the tests mock the AI and need no network

You only need Claude Code or an API key to run the golden review cases, after changing the review prompt or a model.

<a id="environment-setup"></a>

## 🔧 Environment setup

1. Fork the repository on GitHub, then clone your fork:

   ```sh
   git clone https://github.com/<your-name>/rolecrawl.git
   cd rolecrawl
   ```

2. Install the checking tools from your system's packages. On Fedora, for example:

   ```sh
   sudo dnf install ruff python3-mypy pre-commit
   ```

   What counts are the versions of ruff and mypy in `requirements/lint.txt`, which CI installs. They follow Fedora's packages ([why](docs/development/releases-and-ci.md#pinned-and-hashed-packages)). On another distribution, install all three from its packages. Where one is missing or differs, use `pipx install` for that tool, at the pinned version. On macOS, install all three with pipx (`brew install pipx` first).

3. Set up the Git hooks once:

   ```sh
   pre-commit install
   ```

   Before each commit, they run Ruff, mypy, the JSON and TOML checks and the tests. They also check the commit message.

4. Check everything passes:

   ```sh
   pre-commit run --all-files
   ```

Nothing needs installing to run the code. `./rolecrawl` only puts `src/` on the import path. `.venv/` is untracked, and nothing you or the pipeline write lives in the project. Your settings and data are in the folders described under [Where your files live](docs/files.md#where-your-files-live), and tests save to a temporary folder.

- **VS Code:** open the folder and accept the recommended extensions (Python, Ruff, Mypy Type Checker and Even Better TOML). `.vscode/settings.json` turns off Pylance's own type checks. So the editor reports exactly what Ruff and mypy report, and formats with Ruff on save.
- **Trying a command safely,** on Linux only, since it needs `unshare`: `scripts/sandboxed.sh <command>` runs it in a throwaway home, with no network and no AI. It uses the fictional user in `tests/config.toml` and lists the files the command wrote.

### Troubleshoot

| Problem | What to do |
|---|---|
| `pre-commit: command not found` | Install it, as in step 2, then run `pre-commit install` again |
| A hook says `ruff` or `mypy` is missing | The hooks use the tools on your machine and download nothing. Install them, as in step 2 |
| The `unit tests` hook fails | It shows which test failed and why, and how to run that file of tests again |
| A test fails only when you run its file directly | Run tests through `python3 -m unittest`. `tests/__init__.py` sets the test settings and folders, and running a file with `python3` skips it |
| The commit message is refused | Write it as a Conventional Commit: `type(scope): summary`, a header of at most 100 characters, and body lines of at most 100 |
| A Ruff or mypy result differs from CI | Compare your versions (`ruff --version`, `mypy --version`) with those pinned in `requirements/lint.txt` |

<a id="best-practices"></a>

## 📐 Best practices

- **Conventions:** [AGENTS.md](AGENTS.md) has the conventions and boundaries. [Standards](docs/development/standards.md) lists the standard each part follows and what enforces it.
- **Checks:** mypy runs in strict mode, so every function needs type hints. Ruff adds rules for security, unused arguments, blind `except Exception` and `subprocess` calls without `check`. Where a rule is broken on purpose, the line says why in its `noqa` comment.
- **Style:** PEP 8 with lines wrapped at 120 characters, a docstring on every module, and type hints on every function ([Standards](docs/development/standards.md)). Use `logging` for diagnostics, and `ui.py` for what a person reads ([Terminal output and prompts](docs/development/terminal-output.md)). Ruff's and mypy's settings are in `pyproject.toml`.
- **Tests use their own settings** (`tests/config.toml`, a frontend engineer in the UK, with the evidence in `tests/evidence.md`) and the shipped prompts and lists. They never read your own, so they give the same results on any machine. The golden review cases are judged against that evidence too.
- **After adding or changing a setting** in `settings.py`, a name in `names.py`, a difference between systems in `systems.py` or an area in `scripts/areas.toml`, run `python3 scripts/build_reference.py`. It rebuilds `config.example.toml`, `config.schema.json`, the sections Names and Short options of `docs/commands.md`, and "Linux, macOS and Windows" of `docs/files.md`. It also rebuilds the Checklists section of the workflow page ([For contributors](docs/customising.md#for-contributors)).
- **To build the wheel as a release does,** install `requirements/build.txt` in a virtual environment. Then run `python -m build --no-isolation` with its Python. The files go in `dist/`, which Git ignores.
- **After changing a rule or the review prompt,** run both test commands, the second on a pushed commit:

  ```sh
  python3 scripts/run_tests.py           # every test, with no network and no AI
  ROLECRAWL_REVIEW=1 python3 -m unittest # also the AI's verdicts on the golden cases (a minute, uses your login)
  ```

- **When the pipeline gets a role wrong,** add the advert to `tests/golden.json`, with `expect_gate` and `expect_review`. Take it from `~/.cache/rolecrawl/listings/<date>_listings.json`.
- **To add a company** for everyone, add its job board to `data/companies.json` ([Company lists](docs/configuration.md#company-lists)). For yourself only, use your own `companies.json`.

<a id="content-style-guide"></a>

## 📝 Content style guide

Docs, `--help` and messages follow [Documentation](docs/development/documentation.md): plain British English after GOV.UK, the four Diátaxis kinds of page, and the accessibility rules. Short sections and tables, no em dashes, no negative contractions, and sentences of 25 words or fewer. A test checks the parts a test can.

<a id="contribution-workflow"></a>

## 🔀 Contribution workflow

Every change follows [the workflow](docs/development/workflow.md). In short:

1. **Find its tier.** It's Ship for `docs`, `chore` or `style` that changes no Python in `src/rolecrawl/`, and Show for a fix or a small feature in one module. The riskiest changes are Ask (a new command or setting, a prompt, a new job source, a dependency, a workflow, a breaking change, a convention).

   `scripts/check_change.py` tells you ([Which tier](docs/development/workflow.md#which-tier)). That is the least it can be: raise it yourself when a checklist says to, such as for personal data handled in a new way.
2. **For Ask, write a design note first,** and wait for it to be accepted ([Share ideas](#share-ideas)).
3. **For Show and Ask, open an issue** with the Planned change form, with acceptance criteria someone else can check.
4. **Read the [checklist](docs/development/workflow.md#checklists) for each area you touch.** Each item gives its rule and its source. Something new to the project, such as a kind of file or a tool, starts with [its recognised standard](docs/development/workflow.md#when-no-standard-fits).
5. **Make the change on its own branch,** with tests and docs in the same change.
6. **Check it,** then open the pull request.

### Report a bug

Open an issue with the **Bug report** form. Give what you ran, what you expected and what happened, and what `./rolecrawl doctor --report` prints. That has the version, your system and which parts work, and none of your names, files, addresses or settings. Add the relevant lines from `pipeline.log` in your logs folder: `~/.local/state/rolecrawl/logs/` on Linux and macOS, `%LOCALAPPDATA%\rolecrawl\state\logs\` on Windows. If the command said "That's a bug", attach the crash report it named.

### Read a crash report

When a command stops with "That's a bug, not something you did", it has written a crash report. The message names the file, `~/.local/state/rolecrawl/logs/crash-<date>-<time>.log`.

1. Open the file. The first line is the command and the version. The rest is the traceback: the chain of calls that led to the fault, with the last line naming it.
2. Check it for anything personal, such as a file path with your name, and replace that with `<removed>`.
3. Paste what is left in the issue.

To see the traceback on screen instead of in a file, run the command again with `ROLECRAWL_DEBUG=1` in front: `ROLECRAWL_DEBUG=1 ./rolecrawl run`.

### Tests

Add or update tests in the module's own test file, `tests/test_<module>.py`, such as `tests/test_gate.py` for `gate.py`. A module with many tests has a file for each feature, such as `tests/test_watch_drafts.py` for the drafts of `watch.py`. Shared helpers are in `tests/support.py`. A test never uses the network, an AI or your own settings. New functionality comes with tests; CI fails a `feat` or `fix` that changes code without them.

CI runs the tests on macOS and Windows too ([decision 0012](docs/development/decisions/0012-linux-macos-and-windows.md)). So a test builds paths with `Path`, compares `Path` objects, and names `encoding="utf-8"` on every read and write. Mark a test that can only work on Linux and macOS with `posix_only("why")` from `tests/support.py`, and one for Windows alone with `windows_only("why")`.

What to know before you write one:

- **Keep all three systems passing.** Someone on Linux cannot run the Windows tests, so a Windows failure shows only in CI. The tests on macOS are optional, as GitHub often has no Mac free. When they fail, open the job: one with no steps never ran, and you can leave it. Otherwise, fix what failed ([how](docs/development/releases-and-ci.md#when-the-tests-fail-on-macos)).
- **Test each system's branch on Linux too.** `on_system("win32")` from `tests/support.py` sets `sys.platform`. It also clears the variables that move rolecrawl's folders, such as `APPDATA`, and sets only those you pass.
- **Mark only what a system lacks,** such as file modes, systemd and cron paths, or the contributor tools. Windows has no file modes.
- **A test that changes the machine,** such as one that registers a real task, uses `github_windows_runner_only("why")`. It runs only on a Windows machine that GitHub hosts and throws away.
- **Never time anything under 16 milliseconds.** On Windows, Python 3.12's clock moves in steps of about 15.6.
- **Set a file's time with `os.utime`.** Some file systems keep times to the nearest second or two, so two writes can get the same one.
- **Close every file before its temporary folder goes,** or Windows refuses with `PermissionError`. Windows also cannot open a `NamedTemporaryFile` again by name, unless it has `delete_on_close=False`.
- **Fix a test that fails now and then.** Never skip it or put it on an ignore list.

### Docs

Update the docs in the same change, as [What every change owes](docs/development/documentation.md#what-every-change-owes) says. Give a reference entry for every new command, option, setting, status, role property and file location, and a how-to for every new task. An error message says by itself what to do. Write each into the page and section where a reader would look for it, then read the whole page again ([Where a change goes](docs/development/documentation.md#where-a-change-goes)). Leave [CHANGELOG.md](CHANGELOG.md) alone: it's written from commit messages when a release is made.

### Commit messages

Write them as [Conventional Commits](https://www.conventionalcommits.org/), such as `fix(gate): keep remote roles that a job board tags Hybrid`. The commit-msg hook checks them, with commitlint's standard rules. A `feat` or `fix` summary becomes a line in the changelog, so write it for someone using the tool. After a breaking change, put what the user must do in the `BREAKING CHANGE:` footer.

### Pull requests

1. **Check it:** `pre-commit run --all-files` must pass.
2. **After changing the review prompt, `review.py`, `llm.py`, an `ai*.py` module or a model,** push, then run the golden review cases on that commit. Paste the result in the pull request. The maintainer also runs them on `main` in each quarterly review. They run again when the weekly dependencies audit reports that the review's alias moved.
3. **Open the pull request against `main`** from the template. Name the tier, the issue, the design note for Ask and the pages you changed. Tick each checklist the change owes, or say after its name why it does not apply. CI names the ones it needs ([how](docs/development/workflow.md#which-checklists-a-pull-request-owes)).

GitHub Actions runs the same checks on every pull request, on Python 3.12 to 3.15. It also installs the wheel to check it works outside a clone, and checks every commit message. All of these must pass before a merge, but for [the tests on macOS](docs/development/releases-and-ci.md#when-the-tests-fail-on-macos). Show and Ask changes also get an independent review against their acceptance criteria, and the maintainer reads every Ask change. Replies can take a few days.

### Audit issues

Some drift needs no commit, such as a setting changed in GitHub or a workflow GitHub turned off. A scheduled audit looks for it and keeps one issue per audit, labelled `audit` ([Scheduled audits](docs/development/releases-and-ci.md#scheduled-audits)).

- **Each finding is a state.** It goes when the next run no longer sees it, and ticking its box changes nothing.
- **To fix one,** follow [the workflow](docs/development/workflow.md#from-a-finding-to-a-change). A pull request that fixes every finding closes the issue with `Closes #<n>`. One that fixes some says `Part of #<n>`.
- **There is no ignore list.** A finding is fixed, or its rule in `scripts/audit.py` is changed in an Ask change that says why.
- **The quarterly review** is an issue the maintainer works through each quarter, for what no check can judge. It opens on the 3rd of January, April, July and October.

### Releases

[release-please](https://github.com/googleapis/release-please) keeps a release pull request open, updated on every push to `main`. It works out the next version from the commits: `fix` for a patch, `feat` for a minor version, `!` for a major one. It bumps `pyproject.toml` and adds the changelog entry. Nobody edits the entry by hand. The maintainer looks at [the last macOS result](docs/development/releases-and-ci.md#when-the-tests-fail-on-macos), then merges the pull request, which tags the version and publishes the GitHub Release.

<a id="licence"></a>

## 📄 Licence

By contributing, you agree that your contribution is released under the [MIT licence](LICENCE).
