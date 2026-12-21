# Contributing

Thanks for helping. Bug reports, fixes and new job sources are all welcome.

## Reporting a problem

Open an issue with the bug report form: what you ran, what you expected and what happened, the output of `./rolecrawl --version`, and the relevant lines from `~/.local/state/rolecrawl/logs/pipeline.log`. Leave out your settings and anything personal: a job title and a country are usually enough to reproduce a problem. For a security problem, follow [SECURITY.md](SECURITY.md) instead.

## Making a change

Every change follows [the workflow](docs/development/workflow.md), whoever makes it. In short:

1. **Find its tier.** Ship (`docs`, `chore`, `style`, with no change to the Python in `src/rolecrawl/`), Show (a fix or a small feature in one module) or Ask (a new command or setting, a prompt, a new job source, a dependency, a workflow, a breaking change, a convention). The workflow's table decides it from the paths you change, and `scripts/check_change.py` tells you. That is the least it can be: raise it yourself when a checklist says to, such as for personal data handled in a new way.
2. **For Ask, write a design note first,** from [the template](docs/development/decisions/template.md), and wait for the maintainer to accept it before writing code.
3. **For Show and Ask, open an issue** with the Planned change form, with acceptance criteria someone else can check.
4. **Set up the checks once,** as [Setting up and checking your work](#setting-up-and-checking-your-work) below describes.
5. **Follow the conventions and boundaries in [AGENTS.md](AGENTS.md).** They're written for coding agents, but they're the project's rules for everyone. Go through the [checklist](docs/development/workflow.md#checklists) for each area you touch; each item gives its rule and its source.
6. **Add or update tests** in the module's own test file, `tests/test_<module>.py`, such as `tests/test_gate.py` for `gate.py`. Shared helpers are in `tests/support.py`. A test never uses the network, Claude or your own settings. New functionality comes with tests; CI fails a `feat` or `fix` that changes code without them.
7. **Update the docs in the same change,** as [Documentation](docs/development/documentation.md) says: a reference entry for every new command, option, setting, status, role property, file location and error message, and a how-to for every new task. Don't edit [CHANGELOG.md](CHANGELOG.md): it's written from commit messages when a release is made.
8. **Check it:** `pre-commit run --all-files` must pass. After changing the review prompt, `review.py`, `llm.py` or a model, push, then run the golden review cases on that commit (`ROLECRAWL_REVIEW=1 python3 -m unittest`, which uses your Claude plan) and paste the result in the pull request.
9. **Write commit messages as [Conventional Commits](https://www.conventionalcommits.org/),** such as `fix(gate): keep remote roles that a board tags Hybrid`. The commit-msg hook checks them. A `feat` or `fix` summary becomes a line in the changelog, so write it for someone using the tool, and put what they must do after a breaking change in the `BREAKING CHANGE:` footer.
10. **Open the pull request from the template,** naming the tier, the issue, the design note for Ask, the pages you changed and the checklists you went through.

## Setting up and checking your work

`.venv/` isn't tracked. Nothing you or the pipeline write lives in the project: your settings and data are in the XDG folders described under [Where your files live](docs/customising.md#where-your-files-live). Tests save to a temporary folder instead.

```sh
python3 -m unittest                          # rules and helpers, instant
ROLECRAWL_REVIEW=1 python3 -m unittest    # also Claude's verdicts on the golden cases (a minute, uses your login)
ruff check . && ruff format --check .        # lint and format
mypy                                         # type check, strict (settings in pyproject.toml)
```

Git hooks run Ruff, mypy, the JSON and TOML checks and the tests before each commit, and check the commit message follows [Conventional Commits](https://www.conventionalcommits.org/) with commitlint's standard rules (`fix(gate): …`, `feat: …`, `docs: …`). GitHub Actions runs the same checks on every push and pull request, on Python 3.12 to 3.15, and installs the wheel to check it works outside a clone. Set the hooks up once:

```sh
sudo dnf install ruff python3-mypy pre-commit   # or: pip install ruff mypy pre-commit
pre-commit install
```

- **VS Code:** open the folder and accept the recommended extensions (Ruff and Mypy Type Checker). `.vscode/settings.json` turns off Pylance's own type checks, so the editor reports exactly what Ruff and mypy report, and formats with Ruff on save.
- **Checks:** mypy runs in strict mode, so every function needs type hints. Ruff adds rules for security, unused arguments, blind `except Exception` and `subprocess` calls without `check`. Where a rule is broken on purpose, the line says why in its `noqa` comment.
- **Style:** PEP 8 and PEP 257, type hints on every function, `logging` for diagnostics, and `ui.py` for what a person reads (see [Terminal output and prompts](docs/development/terminal-output.md)). Ruff's and mypy's settings are in `pyproject.toml`.
- **Standards:** [docs/development/standards.md](docs/development/standards.md) lists the standard each part follows and what enforces it.
- **Tests use their own settings** (`tests/config.toml`, a frontend engineer in the UK, with the evidence in `tests/evidence.md`) and the shipped prompts and lists, never your own, so they give the same results on any machine. The golden review cases are judged against that evidence too.
- **After adding or changing a setting** in `settings.py`, run `python3 scripts/build_reference.py` to rebuild `config.example.toml` and `config.schema.json`. See [`docs/customising.md`](docs/customising.md#for-contributors).
- **After changing a rule or the review prompt,** run both test commands, the second on a pushed commit.
- **When the pipeline gets a role wrong,** add the listing from `~/.cache/rolecrawl/listings/<date>_listings.json` to `tests/golden.json` with `expect_gate` and `expect_review`.
- **Layout:** the code is one package in `src/rolecrawl/` (the src layout), with `cli.py` mapping each `./rolecrawl` command to a module. `./rolecrawl` only puts `src/` on the import path, so nothing needs installing to run or test it.
- **To add a company,** add its board to `~/.local/share/rolecrawl/companies.json`, or to `data/companies.json` if it belongs in the list everyone starts from (see [`docs/configuration.md`](docs/configuration.md#company-lists)).

## Releases

[release-please](https://github.com/googleapis/release-please) keeps a release pull request open, updated on every push to `main`. It works out the next version from the commits (`fix` a patch, `feat` a minor version, `!` a major one), bumps `pyproject.toml` and adds the changelog entry. Tidy the entry in that pull request if it needs it, then merge it: that tags the version and publishes the GitHub Release.

Open a pull request against `main`. CI runs the same checks on Python 3.12 to 3.15 and checks every commit message.

## Code of conduct

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Licence

By contributing, you agree that your contribution is released under the [MIT licence](LICENCE).
