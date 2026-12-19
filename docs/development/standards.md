# Standards this project follows

Each part of the project follows an established standard. This page lists them, with the source and what enforces each one, so a change can be checked against the standard and not against memory. Where a check enforces a standard, the check wins: fix the code, not the check.

## Code

| Area | Standard | Enforced by |
|---|---|---|
| Layout | The [src layout](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/): one package in `src/agentic_job_scout/` | `pyproject.toml` (`packages.find`) |
| Packaging | [PyPA's pyproject.toml guide](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/): name, version, SPDX licence ([PEP 639](https://peps.python.org/pep-0639/)), authors, keywords, classifiers, urls | A test checks the classifiers match the Pythons CI tests |
| Shipped files | Package data inside the package, read through `importlib.resources` | A test checks every shipped file is in `package-data`; CI installs the wheel and reads them |
| Style | [PEP 8](https://peps.python.org/pep-0008/) and [PEP 257](https://peps.python.org/pep-0257/) | Ruff (`pyproject.toml`) |
| Types | [PEP 484](https://peps.python.org/pep-0484/) hints on every function, with postponed annotations ([PEP 563](https://peps.python.org/pep-0563/)) | mypy in strict mode, Ruff's required import |
| Tests | `unittest`, one test file per module (`tests/test_gate.py` for `gate.py`, as CPython's `Lib/test/` does), one `TestCase` class per feature, each test named after the behaviour it checks | pre-commit and CI run them on Python 3.12 to 3.15 |
| Dependencies | Standard library only; `anthropic` is optional for the `api` backend | AGENTS.md: ask before adding one |

## Files and settings

| Area | Standard | Enforced by |
|---|---|---|
| Where files live | The [XDG Base Directory specification](https://specifications.freedesktop.org/basedir-spec/latest/): settings in `$XDG_CONFIG_HOME`, data in `$XDG_DATA_HOME`, state and logs in `$XDG_STATE_HOME`, cache in `$XDG_CACHE_HOME` | `common.py` and `files.py`; tests check each kind of file goes to its own folder |
| Settings people edit | [TOML 1.0](https://toml.io/en/v1.0.0), with a comment on every setting and a [JSON Schema](https://json-schema.org/) for editors ([Taplo](https://taplo.tamasfe.dev/) and Even Better TOML read the `#:schema` line) | `scripts/build_reference.py` writes both from `SETTINGS`; a test compares them |
| Files the program writes | JSON | `common.save_state` |
| Your own copies | A file in `~/.config/agentic-job-scout/` wins over the shipped one, as Git and systemd overrides do | `files.find()` |

## Terminal output

The command line follows the [Command Line Interface Guidelines](https://clig.dev/), [NO_COLOR](https://no-color.org/) and [FORCE_COLOR](https://force-color.org/), plus the [GNU coding standards](https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html) for `--help` and `--version`. The details are in [Terminal output and prompts](terminal-output.md).

## Commits, releases and GitHub

| Area | Standard | Enforced by |
|---|---|---|
| Commit messages | [Conventional Commits 1.0](https://www.conventionalcommits.org/en/v1.0.0/), with commitlint's `config-conventional` rules | `scripts/check_commit_msg.py`, as a commit-msg hook and in CI |
| Versions | [Semantic Versioning 2.0](https://semver.org/) | release-please works the version out from the commits |
| Changelog | [Keep a Changelog 1.1](https://keepachangelog.com/en/1.1.0/) headings | release-please writes it; nobody edits it by hand |
| Workflows | [GitHub's security hardening guide](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions): actions pinned to a commit SHA, least-privilege tokens, no stored credentials | Review, and the [zizmor](https://docs.zizmor.sh/) audits named in the workflow comments |
| Action updates | [Dependabot version updates](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/keeping-your-actions-up-to-date-with-dependabot), weekly and grouped | `.github/dependabot.yml` |
| Community files | [GitHub's community profile](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/about-community-profiles-for-public-repositories): README, licence, contributing guide, code of conduct ([Contributor Covenant 3.0](https://www.contributor-covenant.org/version/3/0/)), security policy, issue forms and a pull request template | GitHub's community profile page |
| Security reports | [Private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/configuring-private-vulnerability-reporting-for-a-repository) | `SECURITY.md`; the issue forms link to it |

The details are in [Commits, releases and CI](releases-and-ci.md).

## Writing

| Area | Standard | Enforced by |
|---|---|---|
| Docs and messages | British English, plain words, short sections and tables, no em dashes | Review |
| CVs and cover letters | The rules in [docs/applications.md](../applications.md) | `./scout check` |
| Agent instructions | [AGENTS.md](https://agents.md/): one root file of facts needed in every session, under 200 lines ([Claude Code's guidance](https://code.claude.com/docs/en/memory)) and well under Codex's 32 KiB limit ([OpenAI](https://developers.openai.com/codex/guides/agents-md)), linking to these pages for the rest | Review; see "Keeping this file useful" in [AGENTS.md](../../AGENTS.md) |
