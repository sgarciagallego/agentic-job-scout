<!-- Diátaxis: reference -->
# Sources

Every standard the checklists and development pages cite, in the form an agent reads fastest, with the ordinary page beside it for people. Link the readable form in an agent's instructions and the ordinary page in user-facing docs.

Each source was fetched and read on the date in the last column. When a checklist cites a source for a rule, the rule was checked against that copy. A source that changes is caught by the scheduled link check and the quarterly audit ([Workflow](workflow.md#keeping-the-standard)).

For a source not listed here, look for a readable form before falling back to HTML. That can be an `llms.txt`, or a `.md` or `.md.txt` form of the page. It can also be a `_sources/` text file, or the raw file in the project's own repository.

## Working practice

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| Ship / Show / Ask, Rouan Wilsenach | None found: HTML only | <https://martinfowler.com/articles/ship-show-ask.html> | 2026-12-21 |
| The Scrum Guide, Definition of Done | None found: HTML only | <https://scrumguides.org/scrum-guide.html> | 2026-12-21 |
| Documenting architecture decisions, Michael Nygard | None found: HTML only | <https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions> | 2026-12-21 |
| Nygard's template, as reproduced by Joel Parker Henderson | <https://raw.githubusercontent.com/joelparkerhenderson/architecture-decision-record/main/locales/en-001/templates/decision-record-template-by-michael-nygard/index.md> | <https://github.com/joelparkerhenderson/architecture-decision-record> | 2026-12-21 |
| OpenSSF, Security-Focused Guide for AI Code Assistant Instructions | <https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md> | <https://best.openssf.org/Security-Focused-Guide-for-AI-Code-Assistant-Instructions> | 2026-12-21 |
| OpenSSF Best Practices badge criteria | <https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md> | <https://www.bestpractices.dev/en/criteria/0> | 2026-12-21 |
| OpenSSF Scorecard checks | <https://raw.githubusercontent.com/ossf/scorecard/main/docs/checks.md> | <https://scorecard.dev/> | 2026-12-21 |

## Agents

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| AGENTS.md | <https://raw.githubusercontent.com/agentsmd/agents.md/main/README.md> | <https://agents.md/> | 2026-12-21 |
| Claude Code docs index | <https://code.claude.com/docs/llms.txt> | <https://code.claude.com/docs> | 2026-12-21 |
| Claude Code, memory, CLAUDE.md size, AGENTS.md and auto memory | <https://code.claude.com/docs/en/memory.md> | <https://code.claude.com/docs/en/memory> | 2026-12-21 |
| Claude Code, subagents | <https://code.claude.com/docs/en/sub-agents.md> | <https://code.claude.com/docs/en/sub-agents> | 2026-12-21 |
| Claude Code, skills | <https://code.claude.com/docs/en/skills.md> | <https://code.claude.com/docs/en/skills> | 2026-12-21 |
| Claude Code, hooks | <https://code.claude.com/docs/en/hooks.md> | <https://code.claude.com/docs/en/hooks> | 2026-12-21 |
| Claude Code, best practices | <https://code.claude.com/docs/en/best-practices.md> | <https://code.claude.com/docs/en/best-practices> | 2026-12-21 |
| Claude Code, GitHub Actions | <https://code.claude.com/docs/en/github-actions.md> | <https://code.claude.com/docs/en/github-actions> | 2026-12-21 |
| Claude Code, CLI reference (`--tools`, `--max-turns`, `--max-budget-usd`, `--bare`, `--setting-sources`, `--settings`, `--disable-slash-commands`, `--strict-mcp-config`) | <https://code.claude.com/docs/en/cli-reference.md> | <https://code.claude.com/docs/en/cli-reference> | 2026-12-21 |
| Claude Code, permissions (`WebFetch(domain:…)`, `dontAsk`, workspace trust in print mode) | <https://code.claude.com/docs/en/permissions.md> | <https://code.claude.com/docs/en/permissions> | 2026-12-21 |
| Claude Code, headless mode and bare mode | <https://code.claude.com/docs/en/headless.md> | <https://code.claude.com/docs/en/headless> | 2026-12-21 |
| Claude Code, environment variables | <https://code.claude.com/docs/en/env-vars.md> | <https://code.claude.com/docs/en/env-vars> | 2026-12-21 |
| Claude Code, settings and their precedence | <https://code.claude.com/docs/en/settings.md> | <https://code.claude.com/docs/en/settings> | 2026-12-21 |
| Claude Code, settings reference (`disableAllHooks`) | <https://code.claude.com/docs/en/settings-reference.md> | <https://code.claude.com/docs/en/settings-reference> | 2026-12-21 |
| Claude Code, authentication and where credentials live | <https://code.claude.com/docs/en/authentication.md> | <https://code.claude.com/docs/en/authentication> | 2026-12-21 |
| Claude Code, MCP and claude.ai connectors | <https://code.claude.com/docs/en/mcp.md> | <https://code.claude.com/docs/en/mcp> | 2026-12-21 |
| Claude Code, debug your configuration (`--safe-mode`) | <https://code.claude.com/docs/en/debug-your-config.md> | <https://code.claude.com/docs/en/debug-your-config> | 2026-12-21 |
| Claude Code, the `.claude` directory | <https://code.claude.com/docs/en/claude-directory.md> | <https://code.claude.com/docs/en/claude-directory> | 2026-12-21 |
| Claude Agent SDK, Claude Code features and setting sources | <https://code.claude.com/docs/en/agent-sdk/claude-code-features.md> | <https://code.claude.com/docs/en/agent-sdk/claude-code-features> | 2026-12-21 |
| Claude Agent SDK, modifying system prompts | <https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts.md> | <https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts> | 2026-12-21 |
| Claude Agent SDK, secure deployment | <https://code.claude.com/docs/en/agent-sdk/secure-deployment.md> | <https://code.claude.com/docs/en/agent-sdk/secure-deployment> | 2026-12-21 |
| Anthropic API, web fetch tool | <https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool.md> | <https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool> | 2026-12-21 |
| Anthropic API, web search tool | <https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool.md> | <https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool> | 2026-12-21 |
| Obsidian help, HTML content, embeds and external images | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Editing%20and%20formatting/HTML%20content.md>, and `Embed web pages.md`, `Basic formatting syntax.md` in the same folder | <https://obsidian.md/help/Editing+and+formatting/HTML+content> | 2026-12-21 |
| Dataview, default settings (JavaScript queries off) | <https://raw.githubusercontent.com/blacksmithgu/obsidian-dataview/master/src/settings.ts> | <https://blacksmithgu.github.io/obsidian-dataview/> | 2026-12-21 |
| Agent Skills specification | <https://agentskills.io/specification.md> (index: <https://agentskills.io/llms.txt>) | <https://agentskills.io/specification> | 2026-12-21 |
| Codex, skills | <https://developers.openai.com/codex/skills.md> | <https://developers.openai.com/codex/skills> | 2026-12-21 |
| Codex, AGENTS.md | <https://developers.openai.com/codex/guides/agents-md.md> | <https://developers.openai.com/codex/guides/agents-md> | 2026-12-21 |
| GitHub Copilot, agent skills | <https://docs.github.com/api/article/body?pathname=/en/copilot/concepts/agents/about-agent-skills> | <https://docs.github.com/en/copilot/concepts/agents/about-agent-skills> | 2026-12-21 |

## Security

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| GitHub Actions, secure use reference | <https://docs.github.com/api/article/body?pathname=/en/actions/reference/security/secure-use> | <https://docs.github.com/en/actions/reference/security/secure-use> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM01 prompt injection | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md> | <https://genai.owasp.org/llmrisk/llm01-prompt-injection/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM02 sensitive information disclosure | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM02_SensitiveInformationDisclosure.md> | <https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM03 supply chain | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM03_SupplyChain.md> | <https://genai.owasp.org/llmrisk/llm032025-supply-chain/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM05 improper output handling | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM05_ImproperOutputHandling.md> | <https://genai.owasp.org/llmrisk/llm052025-improper-output-handling/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM06 excessive agency | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM06_ExcessiveAgency.md> | <https://genai.owasp.org/llmrisk/llm062025-excessive-agency/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM09 misinformation | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM09_Misinformation.md> | <https://genai.owasp.org/llmrisk/llm092025-misinformation/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM10 unbounded consumption | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM10_UnboundedConsumption.md> | <https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/> | 2026-12-21 |
| OWASP, Server-Side Request Forgery Prevention Cheat Sheet | <https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md> | <https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html> | 2026-12-21 |
| OWASP, CSV injection | <https://raw.githubusercontent.com/OWASP/www-community/master/pages/attacks/CSV_Injection.md> | <https://owasp.org/www-community/attacks/CSV_Injection> | 2026-12-21 |
| zizmor audits | None found: `docs.zizmor.sh/llms.txt` answered 404, so HTML only | <https://docs.zizmor.sh/audits/> | 2026-12-21 |
| GitHub, Dependabot options reference (cooldown) | <https://docs.github.com/api/article/body?pathname=/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference> | <https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference> | 2026-12-21 |
| GitHub, ecosystems Dependabot supports | <https://docs.github.com/api/article/body?pathname=/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories> | <https://docs.github.com/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories> | 2026-12-21 |
| pip, secure installs (hash-checking mode) | <https://raw.githubusercontent.com/pypa/pip/main/docs/html/topics/secure-installs.md> | <https://pip.pypa.io/en/stable/topics/secure-installs/> | 2026-12-21 |
| Dependabot's pip updater rewriting `--hash` lines (dependabot-core source; the docs say nothing) | <https://raw.githubusercontent.com/dependabot/dependabot-core/main/python/lib/dependabot/python/file_updater/requirement_replacer.rb> | <https://github.com/dependabot/dependabot-core/blob/main/python/lib/dependabot/python/file_updater/requirement_replacer.rb> | 2026-12-21 |
| PyPI JSON API | <https://raw.githubusercontent.com/pypi/warehouse/main/docs/user/api/json.md> | <https://docs.pypi.org/api/json/> | 2026-12-21 |
| Docker, build best practices (pin base images) | <https://docs.docker.com/build/building/best-practices.md> | <https://docs.docker.com/build/building/best-practices/> | 2026-12-21 |
| Docker, test before push with GitHub Actions | <https://docs.docker.com/build/ci/github-actions/test-before-push.md> | <https://docs.docker.com/build/ci/github-actions/test-before-push/> | 2026-12-21 |
| RFC 9309, Robots Exclusion Protocol | <https://www.rfc-editor.org/rfc/rfc9309.txt> | <https://www.rfc-editor.org/rfc/rfc9309.html> | 2026-12-21 |

## The vault and sync tools

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| Obsidian help, how Obsidian stores data | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Files%20and%20folders/How%20Obsidian%20stores%20data.md> | <https://obsidian.md/help/Files+and+folders/How+Obsidian+stores+data> | 2026-12-21 |
| Syncthing, understanding synchronisation | <https://raw.githubusercontent.com/syncthing/docs/main/users/syncing.rst> | <https://docs.syncthing.net/users/syncing.html> | 2026-12-21 |
| Self-hosted LiveSync, settings | <https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/settings.md> | <https://github.com/vrtmrz/obsidian-livesync/blob/main/docs/settings.md> | 2026-12-21 |
| Self-hosted LiveSync, Hidden File Sync | <https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/tips/hidden-file-sync.md> | <https://github.com/vrtmrz/obsidian-livesync/blob/main/docs/tips/hidden-file-sync.md> | 2026-12-21 |
| Python, `os.replace` | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/os.rst> | <https://docs.python.org/3/library/os.html#os.replace> | 2026-12-21 |

## Writing and documentation

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| Diátaxis | <https://diataxis.fr/_sources/index.rst.txt>, and per page, such as `_sources/compass.rst.txt`, `_sources/reference.rst.txt` | <https://diataxis.fr/> | 2026-12-21 |
| GOV.UK, writing to GOV.UK standards (content design) | None found: HTML only, and the content API now returns only a redirect | <https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/> | 2026-12-21 |
| GOV.UK, use clear language | None found: HTML only | <https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/> | 2026-12-21 |
| GOV.UK, add links | None found: HTML only | <https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/add-links/> | 2026-12-21 |
| GOV.UK, A to Z style guide | None found: HTML only | <https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/> | 2026-12-21 |
| Google developer documentation style guide | Add `.md.txt` to a page: <https://developers.google.com/style/highlights.md.txt>, `/style/code-in-text.md.txt`, `/style/placeholders.md.txt`, `/style/cross-references.md.txt` | <https://developers.google.com/style> | 2026-12-21 |
| GitHub, about READMEs | <https://docs.github.com/api/article/body?pathname=/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes> | <https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes> | 2026-12-21 |
| GitHub, community health files | <https://docs.github.com/api/article/body?pathname=/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file> | <https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file> | 2026-12-21 |
| GitHub, syntax for issue forms | <https://docs.github.com/api/article/body?pathname=/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-issue-forms> | <https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-issue-forms> | 2026-12-21 |
| GitHub, pull request templates | <https://docs.github.com/api/article/body?pathname=/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/creating-a-pull-request-template-for-your-repository> | <https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/creating-a-pull-request-template-for-your-repository> | 2026-12-21 |
| GitHub Docs index | <https://docs.github.com/llms.txt> | <https://docs.github.com/> | 2026-12-21 |
| The Good Docs Project templates | <https://gitlab.com/tgdp/templates/-/raw/main/README.md>, and per template, such as `how-to/guide_how-to.md`, `contributing-guide/guide_contributing-guide.md` | <https://gitlab.com/tgdp/templates> | 2026-12-21 |
| WCAG 2.2, as data | <https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json> | <https://www.w3.org/TR/WCAG22/> | 2026-12-21 |
| Command Line Interface Guidelines (clig.dev) | <https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md> | <https://clig.dev/> | 2026-12-21 |
| NO_COLOR | <https://raw.githubusercontent.com/jcs/no_color/master/index.md> | <https://no-color.org/> | 2026-12-21 |
| FORCE_COLOR | None found: HTML only | <https://force-color.org/> | 2026-12-21 |

## Code, files and releases

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| PEP 8 | <https://raw.githubusercontent.com/python/peps/main/peps/pep-0008.rst>, and the same pattern by number | <https://peps.python.org/pep-0008/> | 2026-12-21 |
| PEP 257 | <https://raw.githubusercontent.com/python/peps/main/peps/pep-0257.rst> | <https://peps.python.org/pep-0257/> | 2026-12-21 |
| PyPA, writing pyproject.toml | <https://packaging.python.org/en/latest/_sources/guides/writing-pyproject-toml.rst.txt> | <https://packaging.python.org/en/latest/guides/writing-pyproject-toml/> | 2026-12-21 |
| PyPA, src layout | <https://packaging.python.org/en/latest/_sources/discussions/src-layout-vs-flat-layout.rst.txt> | <https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/> | 2026-12-21 |
| TOML 1.0 | <https://raw.githubusercontent.com/toml-lang/toml/main/toml.md> | <https://toml.io/en/v1.0.0> | 2026-12-21 |
| XDG Base Directory specification | None found: the raw file on freedesktop's GitLab sits behind a bot check | <https://specifications.freedesktop.org/basedir-spec/latest/> | 2026-12-21 |
| Conventional Commits 1.0 | <https://raw.githubusercontent.com/conventional-commits/conventionalcommits.org/master/content/v1.0.0/index.md> | <https://www.conventionalcommits.org/en/v1.0.0/> | 2026-12-21 |
| Semantic Versioning 2.0 | <https://raw.githubusercontent.com/semver/semver/master/semver.md> | <https://semver.org/> | 2026-12-21 |
| Keep a Changelog 1.1 | <https://raw.githubusercontent.com/olivierlacan/keep-a-changelog/main/source/en/1.1.0/index.html.haml> | <https://keepachangelog.com/en/1.1.0/> | 2026-12-21 |
| Python, `ipaddress` (`is_global`, `ipv4_mapped`) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/ipaddress.rst> | <https://docs.python.org/3/library/ipaddress.html> | 2026-12-21 |
| Python, `urllib.request` (redirects, default handlers) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/urllib.request.rst> | <https://docs.python.org/3/library/urllib.request.html> | 2026-12-21 |
| Python, `fcntl.flock` | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/fcntl.rst> | <https://docs.python.org/3/library/fcntl.html> | 2026-12-21 |
| Python, `msvcrt.locking` | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/msvcrt.rst> | <https://docs.python.org/3/library/msvcrt.html> | 2026-12-21 |
| Python, `tempfile.mkdtemp` (a folder readable by its creator alone) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/tempfile.rst> | <https://docs.python.org/3/library/tempfile.html#tempfile.mkdtemp> | 2026-12-21 |
| Linux man page, flock(2) | Not looked for: the ordinary page was read | <https://man7.org/linux/man-pages/man2/flock.2.html> | 2026-12-21 |
| Microsoft, LockFileEx (locks released when a process ends) | Not looked for: the ordinary page was read | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex> | 2026-12-21 |
| Greenhouse, job board API | Not looked for: the ordinary page was read | <https://docs.greenhouse.io/job-board.html> | 2026-12-21 |
| Obsidian help, Bases syntax | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Bases/Bases%20syntax.md>, and the same repository for other pages | <https://help.obsidian.md/bases/syntax> | 2026-12-21 |

## Naming

What other tools call an action or a thing, read for [decision 0009](decisions/0009-one-vocabulary.md). clig.dev and GOV.UK's A to Z style guide are under Writing and documentation.

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| PowerShell, approved verbs | <https://raw.githubusercontent.com/MicrosoftDocs/PowerShell-Docs/main/reference/docs-conceptual/developer/cmdlet/approved-verbs-for-windows-powershell-commands.md> | <https://learn.microsoft.com/en-us/powershell/scripting/developer/cmdlet/approved-verbs-for-windows-powershell-commands> | 2026-12-21 |
| GNU coding standards, table of long options | None found: HTML only | <https://www.gnu.org/prep/standards/html_node/Option-Table.html> | 2026-12-21 |
| GNU coding standards, command-line interfaces | None found: HTML only | <https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html> | 2026-12-21 |
| Heroku, CLI style guide | None found: HTML only | <https://devcenter.heroku.com/articles/cli-style-guide> | 2026-12-21 |
| POSIX, utility conventions | None found: HTML only | <https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/V1_chap12.html> | 2026-12-21 |
| git, commands, `git add`, `git restore`, `git archive` and `git maintenance` | None found: HTML only | <https://git-scm.com/docs/git>, <https://git-scm.com/docs/git-add>, <https://git-scm.com/docs/git-maintenance> | 2026-12-21 |
| OpenSSL, `genrsa` | <https://raw.githubusercontent.com/openssl/openssl/master/doc/man1/openssl-genrsa.pod.in> | <https://docs.openssl.org/master/man1/openssl-genrsa/> | 2026-12-21 |
| Rails, the command line (`rails generate`) | <https://raw.githubusercontent.com/rails/rails/main/guides/source/command_line.md> | <https://guides.rubyonrails.org/command_line.html> | 2026-12-21 |
| Alembic, tutorial (`alembic upgrade`) | <https://raw.githubusercontent.com/sqlalchemy/alembic/main/docs/build/tutorial.rst> | <https://alembic.sqlalchemy.org/en/latest/tutorial.html> | 2026-12-21 |
| cargo-watch | <https://raw.githubusercontent.com/watchexec/cargo-watch/main/README.md> | <https://github.com/watchexec/cargo-watch> | 2026-12-21 |
| Flutter CLI (`flutter doctor`) | None found: HTML only | <https://docs.flutter.dev/reference/flutter-cli> | 2026-12-21 |
| systemd timers, crontab and watch(1) | None found: HTML only | <https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html>, <https://man7.org/linux/man-pages/man1/crontab.1p.html>, <https://man7.org/linux/man-pages/man1/watch.1.html> | 2026-12-21 |
| GitHub CLI manual (`gh repo archive`, `gh issue close`, `gh pr create`, `gh pr ready`, `gh run watch`) | None found: HTML only | <https://cli.github.com/manual/gh> | 2026-12-21 |
| Docker CLI, container commands | <https://raw.githubusercontent.com/docker/cli/master/docs/reference/commandline/container.md> | <https://docs.docker.com/reference/cli/docker/> | 2026-12-21 |
| Docker Compose, `up` and `watch` | <https://raw.githubusercontent.com/docker/compose/main/docs/reference/compose_watch.md> | <https://docs.docker.com/reference/cli/docker/compose/watch/> | 2026-12-21 |
| Docker Desktop, containers | <https://raw.githubusercontent.com/docker/docs/main/content/manuals/desktop/use-desktop/container.md> | <https://docs.docker.com/desktop/use-desktop/container/> | 2026-12-21 |
| kubectl reference (`get --watch`, `apply --dry-run`, `create cronjob`) | None found: HTML only | <https://kubernetes.io/docs/reference/kubectl/> | 2026-12-21 |
| npm CLI commands (`init`, `run`, `doctor`, `dry-run`) | None found: HTML only | <https://docs.npmjs.com/cli/v10/commands> | 2026-12-21 |
| Cargo commands (`add`, `check`, `run`, `init`) | None found: HTML only | <https://doc.rust-lang.org/cargo/commands/index.html> | 2026-12-21 |
| Homebrew manpage | <https://raw.githubusercontent.com/Homebrew/brew/master/docs/Manpage.md> | <https://docs.brew.sh/Manpage> | 2026-12-21 |
| systemctl | None found: HTML only | <https://www.freedesktop.org/software/systemd/man/latest/systemctl.html> | 2026-12-21 |
| Terraform CLI commands | None found: HTML only | <https://developer.hashicorp.com/terraform/cli/commands> | 2026-12-21 |
| apt-get | None found: HTML only | <https://manpages.debian.org/bookworm/apt/apt-get.8.en.html> | 2026-12-21 |
| dnf5 | None found: HTML only | <https://dnf5.readthedocs.io/en/latest/dnf5.8.html> | 2026-12-21 |
| Helm, `install` | None found: the raw file in helm-www answered 404 | <https://helm.sh/docs/helm/helm_install/> | 2026-12-21 |
| Ansible, check mode | None found: HTML only | <https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_checkmode.html> | 2026-12-21 |
| Angular, `ng generate` | None found: the raw file in angular-cli answered 404 | <https://angular.dev/cli/generate> | 2026-12-21 |
| Rails, migrations | <https://raw.githubusercontent.com/rails/rails/main/guides/source/active_record_migrations.md> | <https://guides.rubyonrails.org/active_record_migrations.html> | 2026-12-21 |
| Django, `migrate` | <https://raw.githubusercontent.com/django/django/main/docs/ref/django-admin.txt> | <https://docs.djangoproject.com/en/stable/ref/django-admin/> | 2026-12-21 |
| GitHub Docs, archiving a repository; creating and closing an issue; a pull request's stage | <https://docs.github.com/api/article/body?pathname=/en/repositories/archiving-a-github-repository/archiving-repositories>, and the same form for each page | <https://docs.github.com/en/repositories/archiving-a-github-repository/archiving-repositories> | 2026-12-21 |
| AWS, launching an instance and `run-instances` | None found: the raw file in awsdocs answered 404 | <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-launch-instance-wizard.html>, <https://docs.aws.amazon.com/cli/latest/reference/ec2/run-instances.html> | 2026-12-21 |
| Google Cloud, creating an instance and `gcloud compute instances create` | None found: HTML only | <https://cloud.google.com/compute/docs/instances/create-start-instance>, <https://cloud.google.com/sdk/gcloud/reference/compute/instances/create> | 2026-12-21 |
| GitHub Projects, built-in automations, layouts and archiving items | <https://docs.github.com/api/article/body?pathname=/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-built-in-automations>, and the same form for each page | <https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-built-in-automations> | 2026-12-21 |
| Jira, workflows, statuses and transitions | None found: HTML only | <https://confluence.atlassian.com/adminjiraserver0819/working-with-workflows-1085206867.html>, <https://support.atlassian.com/jira-software-cloud/docs/transition-an-issue/> | 2026-12-21 |
| Trello, automations | None found: HTML only | <https://support.atlassian.com/trello/docs/create-and-manage-automations> | 2026-12-21 |
| The Kanban Guide | None found: HTML only | <https://kanbanguides.org/english/> | 2026-12-21 |
| Huntr, the job board and the Chrome extension | None found: HTML only | <https://help.huntr.co/en/articles/13413245-the-job-board>, <https://help.huntr.co/en/articles/9859408-the-huntr-chrome-extension> | 2026-12-21 |
| Simplify, using the job tracker | None found: HTML only | <https://help.simplify.jobs/en/articles/2140179-using-the-job-tracker> | 2026-12-21 |
| Careerflow, job tracker columns | None found: HTML only | <https://help.careerflow.ai/en/articles/11188383-adding-a-custom-column-on-the-job-tracker> | 2026-12-21 |
| LinkedIn and Indeed, saved jobs | None found: HTML only | <https://www.linkedin.com/help/linkedin/answer/a513247>, <https://www.indeed.com/help/job-seekers/articles/14087165677837-my-jobs-saving-a-job> | 2026-12-21 |
| Greenhouse, Harvest API (application statuses and actions) | Not looked for: the ordinary page was read | <https://docs.greenhouse.io/harvest.html> | 2026-12-21 |
| Lever, developer documentation (stages, archiving) | Not looked for: the ordinary page was read | <https://hire.lever.co/developer/documentation> | 2026-12-21 |
| Workable, pipeline stages | None found: HTML only | <https://help.workable.com/hc/en-us/articles/115011967408> | 2026-12-21 |
| schema.org, JobPosting | None found: HTML only | <https://schema.org/JobPosting> | 2026-12-21 |
| Google Search, job posting structured data | None found: HTML only | <https://developers.google.com/search/docs/appearance/structured-data/job-posting> | 2026-12-21 |
| GOV.UK, managing vacancies and applicants; advertise a job | None found: HTML only | <https://www.gov.uk/guidance/managing-vacancies-and-applicants>, <https://www.gov.uk/advertise-job> | 2026-12-21 |
| Reed and Totaljobs, recruiter pages | None found: HTML only | <https://reed.co.uk/recruiter/why>, <https://www.totaljobs.com/recruiters> | 2026-12-21 |
| GOV.UK Design System, button, checkboxes, tag, task list, complete multiple tasks | <https://raw.githubusercontent.com/alphagov/govuk-design-system/main/src/components/tag/index.md>, and `components/button`, `components/checkboxes`, `components/task-list`, `patterns/complete-multiple-tasks` | <https://design-system.service.gov.uk/components/tag/> | 2026-12-21 |
| Apple Human Interface Guidelines, buttons and toggles | <https://developer.apple.com/tutorials/data/design/human-interface-guidelines/buttons.json>, and `toggles.json` | <https://developer.apple.com/design/human-interface-guidelines/buttons> | 2026-12-21 |
| Material 3 buttons, as Android publishes them (m3.material.io renders only in JavaScript) | None found: `m3.material.io/llms.txt` answered 404 | <https://developer.android.com/design/ui/tv/guides/components/buttons> | 2026-12-21 |
| Microsoft Writing Style Guide (capitalisation, check box, add, restore) | <https://raw.githubusercontent.com/MicrosoftDocs/microsoft-style-guide/main/styleguide/capitalization.md>, and the same repository for the word list | <https://learn.microsoft.com/en-us/style-guide/capitalization> | 2026-12-21 |
| Microsoft, Windows app buttons and check boxes | None found: HTML only | <https://learn.microsoft.com/en-us/windows/apps/design/controls/buttons>, <https://learn.microsoft.com/en-us/windows/apps/design/controls/checkbox> | 2026-12-21 |
| Atlassian Design System, lozenge, button, language and grammar | None found: HTML only | <https://atlassian.design/components/lozenge/usage>, <https://atlassian.design/components/button/usage>, <https://atlassian.design/foundations/content/language-and-grammar> | 2026-12-21 |

## Not yet found in a readable form

| Source | Where it was looked for |
|---|---|
| SLSA | `slsa.dev/llms.txt` and the raw spec in `slsa-framework/slsa` both answered 404. No checklist cites it yet |
| Teal, job tracker | Every page answered 403 or 404, so its stage names in decision 0009 are from search snippets and unverified |
| Material Design 3 (m3.material.io) | Renders only in JavaScript, and `llms.txt` answered 404. Android's pages stand in |
