<!-- Diátaxis: reference -->
# Standards this project follows

Each part of the project follows an established standard. This page lists them, with the source and what enforces each one, so a change can be checked against the standard. [Workflow](workflow.md#checklists) maps every file to its area, its standard and its checklist. When nothing here covers what you add, [find its standard first](workflow.md#when-no-standard-fits). The readable form of every source is in [Sources](sources.md). Where a check enforces a standard, the check wins: fix the code, not the check.

<a id="code"></a>

## 🐍 Code

| Area | Standard | Enforced by |
|---|---|---|
| Layout | The [src layout](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/): one package in `src/rolecrawl/` | `pyproject.toml` (`packages.find`) |
| Imports | Each module has a layer, and imports only from its own or a lower one, after [Import Linter's layers contract](https://import-linter.readthedocs.io/en/stable/contract_types/layers/). No loop is left inside a layer ([The code](pipeline.md#the-code)) | `ImportDirection` in `tests/test_code_health.py`, which reads `scripts/layers.toml` |
| Packaging | [PyPA's pyproject.toml guide](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/): name, version, SPDX licence ([PEP 639](https://peps.python.org/pep-0639/)), authors, keywords, classifiers, urls | A test checks the classifiers match the Pythons CI tests. The weekly dependencies audit reports a supported Python missing from them, or one past its end ([Scheduled audits](releases-and-ci.md#scheduled-audits)) |
| Shipped files | Package data inside the package, read through `importlib.resources` | A test checks every shipped file is in `package-data`. CI installs the wheel and runs `rolecrawl --help` from outside the clone. It then fills in the review and research prompts, and loads `places.toml` and `hosts.toml`. It also checks the company list, two templates and the settings template and schema are present. The other shipped files are not checked there |
| Style | [PEP 8](https://peps.python.org/pep-0008/), with lines wrapped at 120 characters, and a docstring on every module and package, from [PEP 257](https://peps.python.org/pep-0257/). Other docstrings are the author's choice | Ruff (`pyproject.toml`) |
| Types | [PEP 484](https://peps.python.org/pep-0484/) hints on every function, with postponed annotations ([PEP 563](https://peps.python.org/pep-0563/)) | mypy in strict mode, Ruff's required import |
| Tests | `unittest`, with a module's tests in `tests/test_<module>.py` (`tests/test_gate.py` for `gate.py`, as CPython's `Lib/test/` does). A module with many tests has one file per feature, such as `test_watch_drafts.py` for `watch.py`. CPython splits its large test files by feature too, into a folder. Here they stay side by side in `tests/`, where the checks look ([decision 0074](decisions/0074-tests-of-a-large-module-by-feature.md)). Other test files are named after what they check. `test_check_change.py`, `test_check_commit_msg.py` and `test_lock_requirements.py` check the scripts. `test_documentation.py`, `test_agent_setup.py` and `test_packaging.py` check the docs, the agents' setup and the package. `test_code_health.py` checks the code and the tests as a whole. A module with no file of its own, such as `relocate.py`, is tested where its behaviour is. One `TestCase` class per feature, each test named after the behaviour it checks. No test reaches another computer | pre-commit and CI run them on Python 3.12 to 3.15. `tests/no_network.py` fails a test that tries to reach another computer, even when the code catches the error ([decision 0073](decisions/0073-a-test-that-reaches-the-network-fails.md)). `TestNames` in `tests/test_documentation.py` fails on a test name shorter than four words. `AssertingTests` in `tests/test_code_health.py` fails on a test that asserts nothing |
| What no tool can judge | [PEP 20](https://peps.python.org/pep-0020/), and Google's guides to [Python](https://google.github.io/styleguide/pyguide.html), [shell](https://google.github.io/styleguide/shellguide.html) and [reviewing code](https://google.github.io/eng-practices/). They cover simple code, errors that show, comments that say why, and tests that fail without the change | The [code checklist](checklists/code.md); the reviewer subagent and the maintainer |
| Answers of a platform in tests | A real answer, recorded once, as [VCR.py](https://vcrpy.readthedocs.io/en/latest/advanced.html) does, with people taken out first. Another check asks the live platform once a day, as a [contract test](https://martinfowler.com/bliki/ContractTest.html) does ([Save an answer of a platform](pipeline.md#save-an-answer-of-a-platform)) | `tests/test_ats_answers.py`, and the daily check of the job boards |
| Refactors | A change that keeps behaviour starts with tests that pin what the code does. Those tests then pass unchanged | The reviewer subagent and the maintainer |
| Dependencies | Standard library only; `anthropic` is optional for the Anthropic API. Every Python package in `requirements/image.txt` has a licence that can ship beside MIT. The Debian packages and Claude Code in the image keep their own licences, which this check does not read | AGENTS.md: ask before adding one. `scripts/lock_requirements.py --check` in CI reads each licence in `requirements/image.txt` |
| Reading websites | [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html) for robots.txt, and [RFC 9110, section 10.2.3](https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3) for the wait a site asks for | `tests/test_robots.py`, and `RateLimits` and `OneSite` in `tests/test_pace.py` |

<a id="files-and-settings"></a>

## 📁 Files and settings

| Area | Standard | Enforced by |
|---|---|---|
| Where files live | The [XDG Base Directory specification](https://specifications.freedesktop.org/basedir/latest/) on Linux and macOS. On Windows, Microsoft's [known folders](https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid): `%APPDATA%` for settings, `%LOCALAPPDATA%` for the rest. The XDG variables win on every system ([decision 0012](decisions/0012-linux-macos-and-windows.md)). The tests rely on that: without it, they would write to the real profile on Windows | `files.app_dir` alone chooses rolecrawl's own folders, and `saved_files.py` and `files.py` take them from it. Tests check each kind of file goes to its own folder, on each system faked on Linux. They also pin every folder on Linux and macOS |
| Settings people edit | [TOML 1.0](https://toml.io/en/v1.0.0), with a comment on every setting and a [JSON Schema](https://json-schema.org/) for editors ([Taplo](https://taplo.tamasfe.dev/) and Even Better TOML read the `#:schema` line) | `scripts/build_reference.py` writes both from `SETTINGS`; a test compares them |
| Files the program writes | JSON | `saved_files.save_state` |
| Text encoding | UTF-8 and LF line endings for every text file read or written, on every system. [PEP 686](https://peps.python.org/pep-0686/) makes UTF-8 the default from Python 3.15 only ([decision 0012](decisions/0012-linux-macos-and-windows.md)) | The checks under [Text files](#text-files) |
| Drawings (`*.svg`) | [SVG 1.1](https://www.w3.org/TR/SVG11/), the latest version of SVG that is a full W3C Recommendation. [SVG 2](https://www.w3.org/TR/SVG2/) is a Candidate Recommendation (October 2026) | `TheMark` and `ReadmePictures` in `tests/test_packaging.py` for the drawing, its colours and its contrast; the reviewer subagent and the maintainer for the version |
| Fonts (`*.woff2`) | [WOFF 2.0](https://www.w3.org/TR/WOFF2/), a W3C Recommendation, with one weight in a file. A font file of the user's own is read by [OpenType](https://learn.microsoft.com/en-us/typography/opentype/spec/), Microsoft's and Adobe's specification. Each font that ships is under the [SIL Open Font License](https://openfontlicense.org/), with its licence beside it | `TheFontsThatShip` in `tests/test_typefaces.py`, and the [fonts checklist](checklists/fonts.md) |
| Your own copies | A file in `~/.config/rolecrawl/` wins over the shipped one, as Git and systemd overrides do | `files.find()` |

### Text files

- **Write through `files.write_text`** in `src/rolecrawl/`. It writes UTF-8 with LF. A test in `tests/test_files.py` fails on any other `.write_text(` there.
- **Name UTF-8 in every call that reads or writes text,** in `src/`, `scripts/` and `tests/`. Ruff's `PLW1514` checks what it can. It is a preview rule, so `pyproject.toml` turns on preview for the rules it names and no others. It misses `subprocess` and any call whose type it cannot work out. `Encoding` in `tests/test_files.py` covers those.
- **Fix a `PLW1514` finding by hand.** Ruff marks its own fix as unsafe.
- **Add `errors="replace"` to a `subprocess` call in text mode,** so an unexpected byte from another program never stops a run. `Encoding` checks this too.
- **`.gitattributes` keeps every checkout on LF,** on Windows too, so a test can compare a generated file with the one in the repository. It "overrides the `core.autocrlf` setting for all repository contributors" ([GitHub](https://docs.github.com/api/article/body?pathname=/en/get-started/git-basics/configuring-git-to-handle-line-endings)).
- **A new kind of binary file gets its line in `.gitattributes`,** such as `*.woff2 binary`.

<a id="linux-macos-and-windows"></a>

## 🌍 Linux, macOS and Windows

[Decision 0012](decisions/0012-linux-macos-and-windows.md) says why. [Files and folders](../files.md#linux-macos-and-windows) lists what differs for a user.

| Area | Standard | Enforced by |
|---|---|---|
| What each system gets | Linux and macOS are supported in full. Windows is for running rolecrawl: every command a user runs must work, with the schedule, the watcher and alerts by `notify_url`. The contributor tools, such as the Bash hooks and pre-commit, are for Linux and macOS | CI runs the whole test suite on all three. A pull request may merge without macOS, and the weekly repository audit reports a failure there ([When the tests fail on macOS](releases-and-ci.md#when-the-tests-fail-on-macos)) |
| Functions only Unix has | `fcntl`, `pwd`, `signal.SIGALRM` and `os.geteuid` do not exist on Windows. Import or call one only where the system has it: `hasattr(os, "geteuid")` | The tests on Windows, in CI |
| Starting a program | Find it with `files.program_path`, and start it by the full path that returns. On Windows, `shutil.which` alone looks in the current folder first, so a program there would run in place of the user's. A program that is there only as a `.cmd` file is refused by name (`files.cmd_only`), as Windows runs it in a shell | A test in `tests/test_files.py` that no program starts by its bare name. The reviewer subagent and the maintainer, for the rest |
| Answers from system tools | Go by the exit code of `schtasks` and `launchctl`, never by their words, which change with the system's language | `schedule.tool`, which starts both |
| Paths on disk | `Path.is_absolute()` tests for an absolute path, and `Path.as_uri()` makes a `file:` address. One exception: `settings.absolute_text` reads a path as it was typed, so that `C:cv.html` is kept as it is | The reviewer subagent and the maintainer |
| Paths in the vault | A setting such as `tracker_folder` is text with `/` between folders on every system, as Obsidian writes it. Do not build that text with `Path`, which uses `\` on Windows | `settings.vault_folder` |

<a id="terminal-output"></a>

## 💻 Terminal output

The command line follows the [Command Line Interface Guidelines](https://clig.dev/), [NO_COLOR](https://no-color.org/) and [FORCE_COLOR](https://force-color.org/), plus the [GNU coding standards](https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html) for `--help` and `--version`. The details are in [Terminal output and prompts](terminal-output.md).

<a id="the-board-notes-and-alerts"></a>

## 🧭 The board, notes and alerts

| Area | Standard | Enforced by |
|---|---|---|
| Ease of use | Nielsen's [ten usability heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/), for the board, notes, alerts and setup | The checklists for [the board](checklists/board.md) and [setup](checklists/settings.md#what-setup-asks); the reviewer subagent and the maintainer |
| Accessibility outside the docs | [WCAG 2.2](https://www.w3.org/TR/WCAG22/), as W3C's [WCAG2ICT](https://www.w3.org/TR/wcag2ict-22/) applies it to documents, software and text in a terminal | The checklists for the board, [the terminal](checklists/terminal-output.md#output) and [CVs](checklists/applications.md#drafting); the reviewer subagent and the maintainer |
| The picture in a desktop alert | freedesktop.org's [Desktop Notifications Specification](https://specifications.freedesktop.org/notification/latest/icons-and-images.html): a `file://` address | `AddressOfTheMark` in `tests/test_notify.py`, and `MarkInTheFailedRunsAlert` in `tests/test_schedule.py` |

<a id="commits-releases-and-github"></a>

## 🚢 Commits, releases and GitHub

| Area | Standard | Enforced by |
|---|---|---|
| Commit messages | [Conventional Commits 1.0](https://www.conventionalcommits.org/en/v1.0.0/), with commitlint's `config-conventional` rules | `scripts/check_commit_msg.py`, as a commit-msg hook and in CI |
| Versions | [Semantic Versioning 2.0](https://semver.org/) | release-please works the version out from the commits |
| Changelog | [Keep a Changelog 1.1](https://keepachangelog.com/en/1.1.0/) headings | release-please writes it; nobody edits it by hand |
| Workflows | [GitHub's security hardening guide](https://docs.github.com/en/actions/reference/security/secure-use): actions pinned to a commit SHA, least-privilege tokens, no stored credentials | The [zizmor](https://docs.zizmor.sh/audits/) audits named in the workflow comments, CodeQL's `actions` analysis and OpenSSF Scorecard. zizmor itself is not run. CodeQL looks for code injection, checkouts of untrusted code and missing permissions ([its queries](https://docs.github.com/api/article/body?pathname=/en/code-security/reference/code-scanning/codeql/codeql-queries/actions-built-in-queries)), and Scorecard for unpinned actions. `PinnedEverywhere` in `tests/test_packaging.py` checks for expressions in a script, images with no digest and Dependabot's week of waiting. The reviewer subagent and the maintainer check the rest. The weekly repository audit reports a workflow turned off or a failed scheduled run. It also reports an open CodeQL alert and a Scorecard score under its floor ([Scheduled audits](releases-and-ci.md#scheduled-audits)). The weekly dependencies audit reports an archived action |
| Action updates | [Dependabot version updates](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/secure-your-dependencies/auto-update-actions), weekly and grouped, a week after each release | `.github/dependabot.yml`; the weekly repository audit reports a Dependabot pull request left open over 14 days, apart from the `fedora-tools` group |
| Python packages in CI and the image | [pip's hash-checking mode](https://pip.pypa.io/en/stable/topics/secure-installs/): every version pinned and every file hashed, in `requirements/`; images pinned to digests ([Docker](https://docs.docker.com/build/building/best-practices/)) | `scripts/lock_requirements.py --check` in CI; `HashedInstalls` and `PinnedEverywhere` in `tests/test_packaging.py`; Dependabot. The weekly dependencies audit reports the Claude Code pin over 30 days behind. It also reports a fixed critical or high vulnerability in a published image, and provenance that fails to verify |
| The container | Docker's [build best practices](https://docs.docker.com/build/building/best-practices/), and OWASP's [Docker security cheat sheet](https://cheatsheetseries.owasp.org/cheatsheets/Docker_Security_Cheat_Sheet.html) | `scripts/check_image.sh` runs each image, and Trivy scans it. The [dependencies checklist](checklists/dependencies-and-releases.md#the-container-and-services) for the rest |
| Community files | [GitHub's community profile](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/about-community-profiles-for-public-repositories): README, licence, contributing guide, code of conduct ([Contributor Covenant 3.0](https://www.contributor-covenant.org/version/3/0/)), security policy, issue forms and a pull request template | GitHub's community profile page |
| Threats and mitigations | The [OWASP Top 10 for LLM applications](https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md) and OWASP's [server-side request forgery cheat sheet](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md), applied in the [threat model](threat-model.md) | The fetching and prompts checklists; the reviewer subagent and the maintainer |
| Security reports | [Private vulnerability reporting](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository) | `SECURITY.md`; the issue forms link to it; the weekly repository audit reports the setting turned off |

The details are in [Commits, releases and CI](releases-and-ci.md).

<a id="writing"></a>

## 📝 Writing

| Area | Standard | Enforced by |
|---|---|---|
| Docs and messages | Plain British English after the [GOV.UK style guide](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/), with no negative contractions. Code and placeholders follow the [Google developer documentation style guide](https://developers.google.com/style/highlights.md.txt). Pages that people can scan, and no em dashes ([Documentation](documentation.md#pages-that-people-can-scan)) | `Writing` in `tests/test_documentation.py` checks spelling, em dashes, negative contractions and sentence length. `Scannable` counts the words of each guide. The reviewer subagent and the maintainer check the rest |
| Kinds of page | [Diátaxis](https://diataxis.fr/_sources/index.rst.txt): each page in `docs/` is a tutorial, how-to, reference or explanation, and says which | `Kinds` in `tests/test_documentation.py` |
| Where something new is written | In the page and section where a reader would look for it, in the page's order, with each fact stated once. After Write the Docs' [documentation principles](https://raw.githubusercontent.com/writethedocs/www/master/docs/guide/writing/docs-principles.rst) and Google's [timeless documentation](https://developers.google.com/style/timeless-documentation.md.txt) ([Where a change goes](documentation.md#where-a-change-goes)) | `scripts/check_change.py` fails a `feat` that changes no page. The [documentation checklist](checklists/documentation.md#each-page), the reviewer subagent and the maintainer for the rest |
| Reference that matches the code | [OpenSSF Best Practices](https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md) `documentation_interface`, and [clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)'s help and documentation sections | `CommandsInReference`, `SettingsInConfiguration` and `BoardInReference` in `tests/test_documentation.py`; `scripts/check_change.py` in CI for new entries |
| Accessibility | [WCAG 2.2](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json): link text, alt text, heading order, no meaning by colour alone | `Links` checks every link inside the repository resolves. The monthly links audit checks every outside link ([Scheduled audits](releases-and-ci.md#scheduled-audits)). The rest by the reviewer subagent and the maintainer |
| The mark | One drawing and one orange, with a contrast of 3 to 1. The number is from [WCAG 2.2](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json), 1.4.11 ([The mark](documentation.md#the-mark)) | `TheMark` in `tests/test_packaging.py`; the contrast by the reviewer subagent and the maintainer |
| CVs and cover letters | The rules in [docs/application-rules.md](../application-rules.md) | `./rolecrawl check` |
| Prompts | Anthropic's [prompting guide](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices.md) and its page for [Claude Sonnet 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md). They guide a new prompt, or one changed for a fault or a tested gain ([How it is written](checklists/prompts.md#how-it-is-written)) | `tests/test_draft.py` checks the letter prompt's parts, examples, fields and placeholders. The reviewer subagent and the maintainer check the rest |
| Agent instructions | [AGENTS.md](https://agents.md/): one root file of facts needed in every session, linking to these pages for the rest. It stays under 200 lines ([Claude Code's guidance](https://code.claude.com/docs/en/memory.md)) and well under Codex's 32 KiB limit ([OpenAI](https://learn.chatgpt.com/docs/agent-configuration/agents-md.md)) | `AgentInstructions` in `tests/test_documentation.py`: the lines, the bytes, and that every file, command, function, setting, test and table it names exists |
| Skills and subagents | The [Agent Skills specification](https://agentskills.io/specification.md)'s portable fields; [Claude Code subagents](https://code.claude.com/docs/en/sub-agents.md); no personas ([OpenSSF's guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)) | `tests/test_agent_setup.py` |

<a id="changes"></a>

## 🔀 Changes

| Area | Standard | Enforced by |
|---|---|---|
| How much a change owes | Three tiers after [Ship / Show / Ask](https://martinfowler.com/articles/ship-show-ask.html), each with a definition of done after the [Scrum Guide](https://scrumguides.org/scrum-guide.html) ([Workflow](workflow.md)) | `scripts/check_change.py`, in the Change rules workflow on every pull request |
| Which standard a file follows | Every tracked file has an area in `scripts/areas.toml`, with its standard and its checklist | `EveryFile` in `tests/test_check_change.py`; `scripts/check_change.py` fails a pull request whose checklists are neither ticked nor answered |
| Contributing | Google's [engineering practices](https://google.github.io/eng-practices/) and GitHub's [Open Source Guides](https://opensource.guide/best-practices/) | The [contributing checklist](checklists/contributing.md); the reviewer subagent and the maintainer |
| Design notes | [Nygard's decision records](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions), in `docs/development/decisions/` | `scripts/check_change.py`: an Ask change links an accepted note |
| Generated files | `config.example.toml` and `config.schema.json` come from `SETTINGS`; `CHANGELOG.md` from release-please | A Claude Code hook refuses hand edits; `scripts/check_change.py` fails a pull request that changes them otherwise; a test compares the first two with `SETTINGS` |
| Complexity | Ruff's `C901` and `PLR0911` to `PLR0915` at the worst function in the code, and `ERA001` (no commented-out code). No dead code: every module-level function and class, and every setting, is used | Ruff (`pyproject.toml`); the limits only go down, and the monthly ratchets audit reports one that can ([Scheduled audits](releases-and-ci.md#scheduled-audits)). `DeadCode` and `UnreadSettings` in `tests/test_code_health.py` |
