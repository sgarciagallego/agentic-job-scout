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
| Claude Code, memory and CLAUDE.md size | <https://code.claude.com/docs/en/memory.md> | <https://code.claude.com/docs/en/memory> | 2026-12-21 |
| Claude Code, subagents | <https://code.claude.com/docs/en/sub-agents.md> | <https://code.claude.com/docs/en/sub-agents> | 2026-12-21 |
| Claude Code, skills | <https://code.claude.com/docs/en/skills.md> | <https://code.claude.com/docs/en/skills> | 2026-12-21 |
| Claude Code, hooks | <https://code.claude.com/docs/en/hooks.md> | <https://code.claude.com/docs/en/hooks> | 2026-12-21 |
| Claude Code, best practices | <https://code.claude.com/docs/en/best-practices.md> | <https://code.claude.com/docs/en/best-practices> | 2026-12-21 |
| Claude Code, GitHub Actions | <https://code.claude.com/docs/en/github-actions.md> | <https://code.claude.com/docs/en/github-actions> | 2026-12-21 |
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
| Linux man page, flock(2) | Not looked for: the ordinary page was read | <https://man7.org/linux/man-pages/man2/flock.2.html> | 2026-12-21 |
| Microsoft, LockFileEx (locks released when a process ends) | Not looked for: the ordinary page was read | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex> | 2026-12-21 |
| Greenhouse, job board API | Not looked for: the ordinary page was read | <https://docs.greenhouse.io/job-board.html> | 2026-12-21 |
| Obsidian help, Bases syntax | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Bases/Bases%20syntax.md>, and the same repository for other pages | <https://help.obsidian.md/bases/syntax> | 2026-12-21 |

## Not yet found in a readable form

| Source | Where it was looked for |
|---|---|
| SLSA | `slsa.dev/llms.txt` and the raw spec in `slsa-framework/slsa` both answered 404. No checklist cites it yet |
