<!-- Diátaxis: reference -->
# Standards this project follows

Each part of the project follows an established standard. This page lists them, with the source and what enforces each one, so a change can be checked against the standard and not against memory. The readable form of every source is in [Sources](sources.md). Where a check enforces a standard, the check wins: fix the code, not the check.

## Code

| Area | Standard | Enforced by |
|---|---|---|
| Layout | The [src layout](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/): one package in `src/rolecrawl/` | `pyproject.toml` (`packages.find`) |
| Packaging | [PyPA's pyproject.toml guide](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/): name, version, SPDX licence ([PEP 639](https://peps.python.org/pep-0639/)), authors, keywords, classifiers, urls | A test checks the classifiers match the Pythons CI tests. The weekly dependencies audit reports a supported Python missing from them, or one past its end ([Scheduled audits](releases-and-ci.md#scheduled-audits)) |
| Shipped files | Package data inside the package, read through `importlib.resources` | A test checks every shipped file is in `package-data`. CI installs the wheel and runs `rolecrawl --help` from outside the clone. It then fills in the review and research prompts and loads the places list. It also checks the company list, two templates and the settings template and schema are present. The other shipped files are not checked there |
| Style | [PEP 8](https://peps.python.org/pep-0008/) and [PEP 257](https://peps.python.org/pep-0257/) | Ruff (`pyproject.toml`) |
| Types | [PEP 484](https://peps.python.org/pep-0484/) hints on every function, with postponed annotations ([PEP 563](https://peps.python.org/pep-0563/)) | mypy in strict mode, Ruff's required import |
| Tests | `unittest`, with a module's tests in `tests/test_<module>.py` (`tests/test_gate.py` for `gate.py`, as CPython's `Lib/test/` does). Other test files are named after what they check. `test_web.py` checks how sites are read through `common.get`. `test_check_change.py`, `test_check_commit_msg.py` and `test_lock_requirements.py` check the scripts. `test_documentation.py`, `test_agent_setup.py` and `test_packaging.py` check the docs, the agents' setup and the package. `test_code_health.py` checks the code and the tests as a whole. A module with no file of its own, such as `run.py`, `cli.py`, `relocate.py` or `migrate.py`, is tested where its behaviour is. One `TestCase` class per feature, each test named after the behaviour it checks | pre-commit and CI run them on Python 3.12 to 3.15. `TestNames` in `tests/test_documentation.py` fails on a test name shorter than four words. `AssertingTests` in `tests/test_code_health.py` fails on a test that asserts nothing |
| Dependencies | Standard library only; `anthropic` is optional for the `api` backend. Every package the image ships has a licence that can ship beside MIT | AGENTS.md: ask before adding one. `scripts/lock_requirements.py --check` in CI reads each licence in `requirements/image.txt` |

## Files and settings

| Area | Standard | Enforced by |
|---|---|---|
| Where files live | The [XDG Base Directory specification](https://specifications.freedesktop.org/basedir/latest/) on Linux and macOS. On Windows, Microsoft's [known folders](https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid): `%APPDATA%` for settings, `%LOCALAPPDATA%` for the rest. The XDG variables win on every system ([decision 0012](decisions/0012-linux-macos-and-windows.md)) | `files.app_dir`, used by `common.py` and `files.py`. Tests check each kind of file goes to its own folder, on each system faked on Linux. They also check every folder on Linux and macOS is where it was |
| Settings people edit | [TOML 1.0](https://toml.io/en/v1.0.0), with a comment on every setting and a [JSON Schema](https://json-schema.org/) for editors ([Taplo](https://taplo.tamasfe.dev/) and Even Better TOML read the `#:schema` line) | `scripts/build_reference.py` writes both from `SETTINGS`; a test compares them |
| Files the program writes | JSON | `common.save_state` |
| Text encoding | UTF-8 and LF line endings for every text file read or written, on every system. [PEP 686](https://peps.python.org/pep-0686/) makes UTF-8 the default from Python 3.15 ([decision 0012](decisions/0012-linux-macos-and-windows.md)) | `files.write_text` for every write in `src/rolecrawl/`; Ruff's `PLW1514`; `Encoding` in `tests/test_files.py` checks every call in `src/rolecrawl/`, `scripts/` and `tests/` names UTF-8 |
| Your own copies | A file in `~/.config/rolecrawl/` wins over the shipped one, as Git and systemd overrides do | `files.find()` |

## Terminal output

The command line follows the [Command Line Interface Guidelines](https://clig.dev/), [NO_COLOR](https://no-color.org/) and [FORCE_COLOR](https://force-color.org/), plus the [GNU coding standards](https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html) for `--help` and `--version`. The details are in [Terminal output and prompts](terminal-output.md).

## Commits, releases and GitHub

| Area | Standard | Enforced by |
|---|---|---|
| Commit messages | [Conventional Commits 1.0](https://www.conventionalcommits.org/en/v1.0.0/), with commitlint's `config-conventional` rules | `scripts/check_commit_msg.py`, as a commit-msg hook and in CI |
| Versions | [Semantic Versioning 2.0](https://semver.org/) | release-please works the version out from the commits |
| Changelog | [Keep a Changelog 1.1](https://keepachangelog.com/en/1.1.0/) headings | release-please writes it; nobody edits it by hand |
| Workflows | [GitHub's security hardening guide](https://docs.github.com/en/actions/reference/security/secure-use): actions pinned to a commit SHA, least-privilege tokens, no stored credentials | The [zizmor](https://docs.zizmor.sh/audits/) audits named in the workflow comments, CodeQL's `actions` analysis and OpenSSF Scorecard; zizmor itself is not run (see the baseline audit). The weekly repository audit reports a workflow turned off or a failed scheduled run. It also reports an open CodeQL alert and a Scorecard score under its floor ([Scheduled audits](releases-and-ci.md#scheduled-audits)). The weekly dependencies audit reports an archived action |
| Action updates | [Dependabot version updates](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/secure-your-dependencies/auto-update-actions), weekly and grouped, a week after each release | `.github/dependabot.yml`; the weekly repository audit reports a Dependabot pull request left open over 14 days, apart from the `fedora-tools` group |
| Python packages in CI and the image | [pip's hash-checking mode](https://pip.pypa.io/en/stable/topics/secure-installs/): every version pinned and every file hashed, in `requirements/`; images pinned to digests ([Docker](https://docs.docker.com/build/building/best-practices/)) | `scripts/lock_requirements.py --check` in CI; `HashedInstalls` and `PinnedEverywhere` in `tests/test_packaging.py`; Dependabot. The weekly dependencies audit reports the Claude Code pin over 30 days behind. It also reports a fixed critical or high vulnerability in a published image, and provenance that fails to verify |
| Community files | [GitHub's community profile](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/about-community-profiles-for-public-repositories): README, licence, contributing guide, code of conduct ([Contributor Covenant 3.0](https://www.contributor-covenant.org/version/3/0/)), security policy, issue forms and a pull request template | GitHub's community profile page |
| Threats and mitigations | The [OWASP Top 10 for LLM applications](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md) and OWASP's [server-side request forgery cheat sheet](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md), applied in the [threat model](threat-model.md) | The fetching and prompts checklists; the reviewer subagent and the maintainer |
| Security reports | [Private vulnerability reporting](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository) | `SECURITY.md`; the issue forms link to it; the weekly repository audit reports the setting turned off |

The details are in [Commits, releases and CI](releases-and-ci.md).

## Writing

| Area | Standard | Enforced by |
|---|---|---|
| Docs and messages | Plain British English after the [GOV.UK style guide](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/), with no negative contractions. Code and placeholders follow the [Google developer documentation style guide](https://developers.google.com/style/highlights.md.txt). Short sections and tables, and no em dashes ([Documentation](documentation.md)) | `Writing` in `tests/test_documentation.py` checks spelling, em dashes, negative contractions and sentence length. The reviewer subagent and the maintainer check the rest |
| Kinds of page | [Diátaxis](https://diataxis.fr/_sources/index.rst.txt): each page in `docs/` is a tutorial, how-to, reference or explanation, and says which | `Kinds` in `tests/test_documentation.py` |
| Reference that matches the code | [OpenSSF Best Practices](https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md) `documentation_interface`, and [clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)'s help and documentation sections | `CommandsInReference`, `SettingsInConfiguration` and `BoardInReference` in `tests/test_documentation.py`; `scripts/check_change.py` in CI for new entries |
| Accessibility | [WCAG 2.2](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json): link text, alt text, heading order, no meaning by colour alone | `Links` checks every link inside the repository resolves. The monthly links audit checks every outside link ([Scheduled audits](releases-and-ci.md#scheduled-audits)). The rest by the reviewer subagent and the maintainer |
| CVs and cover letters | The rules in [docs/application-rules.md](../application-rules.md) | `./rolecrawl check` |
| Agent instructions | [AGENTS.md](https://agents.md/): one root file of facts needed in every session, linking to these pages for the rest. It stays under 200 lines ([Claude Code's guidance](https://code.claude.com/docs/en/memory.md)) and well under Codex's 32 KiB limit ([OpenAI](https://learn.chatgpt.com/docs/agent-configuration/agents-md.md)) | `AgentInstructions` in `tests/test_documentation.py`: the lines, the bytes, and that every file, command, function, setting, test and table it names exists |
| Skills and subagents | The [Agent Skills specification](https://agentskills.io/specification.md)'s portable fields; [Claude Code subagents](https://code.claude.com/docs/en/sub-agents.md); no personas ([OpenSSF's guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)) | `tests/test_agent_setup.py` |

## Changes

| Area | Standard | Enforced by |
|---|---|---|
| How much a change owes | Three tiers after [Ship / Show / Ask](https://martinfowler.com/articles/ship-show-ask.html), each with a definition of done after the [Scrum Guide](https://scrumguides.org/scrum-guide.html) ([Workflow](workflow.md)) | `scripts/check_change.py`, in the Change rules workflow on every pull request |
| Design notes | [Nygard's decision records](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions), in `docs/development/decisions/` | `scripts/check_change.py`: an Ask change links an accepted note |
| Generated files | `config.example.toml` and `config.schema.json` come from `SETTINGS`; `CHANGELOG.md` from release-please | A Claude Code hook refuses hand edits; `scripts/check_change.py` fails a pull request that changes them otherwise; a test compares the first two with `SETTINGS` |
| Complexity | Ruff's `C901` and `PLR0911` to `PLR0915` at today's worst function, and `ERA001` (no commented-out code). No dead code: every module-level function and class, and every setting, is used | Ruff (`pyproject.toml`); the limits only go down, and the monthly ratchets audit reports one that can ([Scheduled audits](releases-and-ci.md#scheduled-audits)). `DeadCode` and `UnreadSettings` in `tests/test_code_health.py` |
