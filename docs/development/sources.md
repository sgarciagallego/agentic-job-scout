<!-- Diátaxis: reference -->
# Sources

The standards that the checklists and development pages cite, and other pages that a project choice rests on. Each is in the form an agent reads fastest, with the ordinary page beside it for people. Link the readable form in an agent's instructions and the ordinary page in user-facing docs.

Each source was fetched and read on the date in the last column. When a checklist cites a source for a rule, the rule was checked against that copy. The monthly links audit reports a link that breaks or moves, and a quotation no longer in its source ([Scheduled audits](releases-and-ci.md#scheduled-audits)).

For a source not listed here, look for a readable form before falling back to HTML. That can be an `llms.txt`, or a `.md` or `.md.txt` form of the page. It can also be a `_sources/` text file, or the raw file in the project's own repository.

<a id="working-practice"></a>

## 🔀 Working practice

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| Ship / Show / Ask, Rouan Wilsenach | None found: HTML only | <https://martinfowler.com/articles/ship-show-ask.html> | 2026-12-21 |
| The Scrum Guide, Definition of Done | None found: HTML only | <https://scrumguides.org/scrum-guide.html> | 2026-12-21 |
| Documenting architecture decisions, Michael Nygard | None found: HTML only | <https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions> | 2026-12-21 |
| Nygard's template, as reproduced by Joel Parker Henderson | <https://raw.githubusercontent.com/joelparkerhenderson/architecture-decision-record/main/locales/en-001/templates/decision-record-template-by-michael-nygard/index.md> | <https://github.com/architecture-decision-record/architecture-decision-record> | 2026-12-21 |
| Architecture decision record, Martin Fowler | Not looked for: the ordinary page was read | <https://martinfowler.com/bliki/ArchitectureDecisionRecord.html> | 2026-12-22 |
| Architectural decision record process, AWS Prescriptive Guidance | Not looked for: the ordinary page was read | <https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html> | 2026-12-22 |
| Architecture decision record, Joel Parker Henderson's README | <https://raw.githubusercontent.com/joelparkerhenderson/architecture-decision-record/main/README.md> | <https://github.com/architecture-decision-record/architecture-decision-record> | 2026-12-22 |
| Documenting architecture decisions, the GDS Way | Not looked for: the ordinary page was read | <https://gds-way.digital.cabinet-office.gov.uk/standards/architecture-decisions.html> | 2026-12-22 |
| OpenSSF, Security-Focused Guide for AI Code Assistant Instructions | <https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md> | <https://best.openssf.org/Security-Focused-Guide-for-AI-Code-Assistant-Instructions> | 2026-12-21 |
| OpenSSF Best Practices badge criteria | <https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md> | <https://www.bestpractices.dev/en/criteria/0> | 2026-12-21 |
| Google, engineering practices: what to look for in a review, the standard of review, small changes, change descriptions | <https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/looking-for.md>, and `reviewer/standard.md`, `developer/small-cls.md`, `developer/cl-descriptions.md` in the same folder | <https://google.github.io/eng-practices/> | 2026-12-23 |
| GitHub, Open Source Guides, best practices for maintainers | <https://raw.githubusercontent.com/github/opensource.guide/main/_articles/best-practices.md> | <https://opensource.guide/best-practices/> | 2026-12-23 |
| GitHub, about code owners | <https://docs.github.com/api/article/body?pathname=/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners> | <https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners> | 2026-12-23 |
| GitHub, setting guidelines for repository contributors | <https://docs.github.com/api/article/body?pathname=/en/communities/setting-up-your-project-for-healthy-contributions/setting-guidelines-for-repository-contributors> | <https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/setting-guidelines-for-repository-contributors> | 2026-12-23 |
| OpenSSF Scorecard checks | <https://raw.githubusercontent.com/ossf/scorecard/main/docs/checks.md> | <https://scorecard.dev/> | 2026-12-21 |

<a id="agents"></a>

## 🤖 Agents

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
| Claude Code, data usage (metrics, error reports, the web fetch check) | <https://code.claude.com/docs/en/data-usage.md> | <https://code.claude.com/docs/en/data-usage> | 2026-12-22 |
| Claude Code, headless mode and bare mode (print mode loads what is in the working directory and `~/.claude`, as an interactive session does) | <https://code.claude.com/docs/en/headless.md> | <https://code.claude.com/docs/en/headless> | 2026-12-21 |
| Claude Code, LLM gateways | <https://code.claude.com/docs/en/llm-gateway.md> | <https://code.claude.com/docs/en/llm-gateway> | 2026-12-22 |
| Claude Code, environment variables | <https://code.claude.com/docs/en/env-vars.md> | <https://code.claude.com/docs/en/env-vars> | 2026-12-21 |
| Claude Code, settings and their precedence | <https://code.claude.com/docs/en/settings.md> | <https://code.claude.com/docs/en/settings> | 2026-12-21 |
| Claude Code, settings reference (`disableAllHooks`) | <https://code.claude.com/docs/en/settings-reference.md> | <https://code.claude.com/docs/en/settings-reference> | 2026-12-21 |
| Claude Code, authentication and where credentials live (`~/.claude/.credentials.json` on Linux) | <https://code.claude.com/docs/en/authentication.md> | <https://code.claude.com/docs/en/authentication> | 2026-12-21 |
| Claude Code, MCP and claude.ai connectors | <https://code.claude.com/docs/en/mcp.md> | <https://code.claude.com/docs/en/mcp> | 2026-12-21 |
| Claude Code, debug your configuration (`--safe-mode`) | <https://code.claude.com/docs/en/debug-your-config.md> | <https://code.claude.com/docs/en/debug-your-config> | 2026-12-21 |
| Claude Code, the `.claude` directory | <https://code.claude.com/docs/en/claude-directory.md> | <https://code.claude.com/docs/en/claude-directory> | 2026-12-21 |
| Claude Agent SDK, Claude Code features and setting sources | <https://code.claude.com/docs/en/agent-sdk/claude-code-features.md> | <https://code.claude.com/docs/en/agent-sdk/claude-code-features> | 2026-12-21 |
| Claude Agent SDK, modifying system prompts | <https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts.md> | <https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts> | 2026-12-21 |
| Claude Agent SDK, secure deployment | <https://code.claude.com/docs/en/agent-sdk/secure-deployment.md> | <https://code.claude.com/docs/en/agent-sdk/secure-deployment> | 2026-12-21 |
| Anthropic API, web fetch tool | <https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool.md> | <https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool> | 2026-12-21 |
| Anthropic API, web search tool | <https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool.md> | <https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool> | 2026-12-21 |
| Anthropic, prompting best practices | <https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices.md> | <https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices> | 2026-12-23 |
| Anthropic, reduce hallucinations | <https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations.md> | <https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations> | 2026-12-23 |
| Anthropic, prompting Claude Sonnet 5.6 | <https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md> | <https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6> | 2026-12-23 |
| Obsidian help, HTML content, embeds and external images | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Editing%20and%20formatting/HTML%20content.md>, and `Embed web pages.md`, `Basic formatting syntax.md` in the same folder | <https://obsidian.md/help/Editing+and+formatting/HTML+content> | 2026-12-21 |
| Dataview, default settings (JavaScript queries off) | <https://raw.githubusercontent.com/blacksmithgu/obsidian-dataview/master/src/settings.ts> | <https://blacksmithgu.github.io/obsidian-dataview/> | 2026-12-21 |
| Agent Skills specification | <https://agentskills.io/specification.md> (index: <https://agentskills.io/llms.txt>) | <https://agentskills.io/specification> | 2026-12-21 |
| Codex, skills | <https://learn.chatgpt.com/docs/build-skills.md> | <https://learn.chatgpt.com/docs/build-skills> | 2026-12-21 |
| Codex, AGENTS.md | <https://learn.chatgpt.com/docs/agent-configuration/agents-md.md> | <https://learn.chatgpt.com/docs/agent-configuration/agents-md> | 2026-12-21 |
| GitHub Copilot, agent skills | <https://docs.github.com/api/article/body?pathname=/en/copilot/concepts/agents/about-agent-skills> | <https://docs.github.com/en/copilot/concepts/customizations/agent-skills> | 2026-12-21 |

<a id="security"></a>

## 🔒 Security

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| GitHub Actions, secure use reference | <https://docs.github.com/api/article/body?pathname=/en/actions/reference/security/secure-use> | <https://docs.github.com/en/actions/reference/security/secure-use> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM01 prompt injection (its second scenario: a page's hidden instructions make the model send private text to an address) | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM01_PromptInjection.md> | <https://genai.owasp.org/llmrisk/llm01-prompt-injection/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM02 sensitive information disclosure | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM02_SensitiveInformationDisclosure.md> | <https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM03 supply chain | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM03_SupplyChain.md> | <https://genai.owasp.org/llmrisk/llm032025-supply-chain/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM05 improper output handling (its second scenario is the same attack) | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM05_ImproperOutputHandling.md> | <https://genai.owasp.org/llmrisk/llm052025-improper-output-handling/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM06 excessive agency | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM06_ExcessiveAgency.md> | <https://genai.owasp.org/llmrisk/llm062025-excessive-agency/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM09 misinformation | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM09_Misinformation.md> | <https://genai.owasp.org/llmrisk/llm092025-misinformation/> | 2026-12-21 |
| OWASP Top 10 for LLM applications, LLM10 unbounded consumption | <https://raw.githubusercontent.com/OWASP/www-project-top-10-for-large-language-model-applications/main/2_0_vulns/LLM10_UnboundedConsumption.md> | <https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/> | 2026-12-21 |
| OWASP, Server-Side Request Forgery Prevention Cheat Sheet | <https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.md> | <https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html> | 2026-12-21 |
| OWASP, Input Validation Cheat Sheet | <https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Input_Validation_Cheat_Sheet.md> | <https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html> | 2026-12-22 |
| OWASP, Cross-Site Scripting Prevention Cheat Sheet | <https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.md> | <https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html> | 2026-12-22 |
| W3C, Content Security Policy Level 3 | Not looked for: the ordinary page was read | <https://www.w3.org/TR/CSP3/> | 2026-12-22 |
| Chromium, proxy support (the `<-loopback>` rule) | Not looked for: the ordinary page was read | <https://chromium.googlesource.com/chromium/src/+/HEAD/net/docs/proxy.md> | 2026-12-22 |
| RFC 6761, special-use domain names (`.invalid`) | <https://www.rfc-editor.org/rfc/rfc6761.txt> | <https://www.rfc-editor.org/rfc/rfc6761.html> | 2026-12-22 |
| RFC 4291, IP version 6 addressing (the network's 64 bits, section 2.5.4) | <https://www.rfc-editor.org/rfc/rfc4291.txt> | <https://www.rfc-editor.org/rfc/rfc4291.html#section-2.5.4> | 2026-12-26 |
| WHATWG, Fetch standard (the ports that browsers refuse) | Not looked for: the ordinary page was read | <https://fetch.spec.whatwg.org/#port-blocking> | 2026-12-26 |
| curl, `--max-time` | <https://raw.githubusercontent.com/curl/curl/master/docs/cmdline-opts/max-time.md> | <https://curl.se/docs/manpage.html> | 2026-12-26 |
| OWASP, CSV injection | <https://raw.githubusercontent.com/OWASP/www-community/master/pages/attacks/CSV_Injection.md> | <https://community.owasp.org/attacks/CSV_Injection> | 2026-12-22 |
| GitHub, CodeQL queries for workflows | <https://docs.github.com/api/article/body?pathname=/en/code-security/reference/code-scanning/codeql/codeql-queries/actions-built-in-queries> | <https://docs.github.com/en/code-security/reference/code-scanning/codeql/codeql-queries/actions-built-in-queries> | 2026-12-22 |
| zizmor audits | None found: HTML only | <https://docs.zizmor.sh/audits/> | 2026-12-21 |
| GitHub, Dependabot options reference (cooldown) | <https://docs.github.com/api/article/body?pathname=/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference> | <https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference> | 2026-12-21 |
| GitHub, ecosystems Dependabot supports | <https://docs.github.com/api/article/body?pathname=/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories> | <https://docs.github.com/en/code-security/reference/supply-chain-security/supported-ecosystems-and-repositories> | 2026-12-21 |
| pip, secure installs (hash-checking mode) | <https://raw.githubusercontent.com/pypa/pip/main/docs/html/topics/secure-installs.md> | <https://pip.pypa.io/en/stable/topics/secure-installs/> | 2026-12-21 |
| Dependabot's pip updater rewriting `--hash` lines (dependabot-core source; the docs say nothing) | <https://raw.githubusercontent.com/dependabot/dependabot-core/main/python/lib/dependabot/python/file_updater/requirement_replacer.rb> | <https://github.com/dependabot/dependabot-core/blob/main/python/lib/dependabot/python/file_updater/requirement_replacer.rb> | 2026-12-21 |
| PyPI JSON API | <https://raw.githubusercontent.com/pypi/warehouse/main/docs/user/api/json.md> | <https://docs.pypi.org/api/json/> | 2026-12-21 |
| Docker, build best practices (pin base images) | <https://docs.docker.com/build/building/best-practices.md> | <https://docs.docker.com/build/building/best-practices/> | 2026-12-21 |
| Docker, test before push with GitHub Actions | <https://docs.docker.com/build/ci/github-actions/test-before-push.md> | <https://docs.docker.com/build/ci/github-actions/test-before-push/> | 2026-12-21 |
| Docker Engine, security (capabilities) | <https://docs.docker.com/engine/security.md> | <https://docs.docker.com/engine/security/> | 2026-12-22 |
| OCI image specification, annotations (`licenses`) | <https://raw.githubusercontent.com/opencontainers/image-spec/main/annotations.md> | <https://github.com/opencontainers/image-spec/blob/main/annotations.md> | 2026-12-22 |
| SPDX, licence expressions (`LicenseRef-`) | <https://raw.githubusercontent.com/spdx/spdx-spec/development/v3.0.1/docs/annexes/spdx-license-expressions.md> | <https://spdx.github.io/spdx-spec/v3.0.1/annexes/spdx-license-expressions/> | 2026-12-22 |
| RFC 9309, Robots Exclusion Protocol | <https://www.rfc-editor.org/rfc/rfc9309.txt> | <https://www.rfc-editor.org/rfc/rfc9309.html> | 2026-12-22 |
| RFC 9110, HTTP semantics (Retry-After, section 10.2.3) | <https://www.rfc-editor.org/rfc/rfc9110.txt> | <https://www.rfc-editor.org/rfc/rfc9110.html#section-10.2.3> | 2026-12-22 |
| RFC 9111, HTTP caching (which stored answer fits a request, section 4.1) | <https://www.rfc-editor.org/rfc/rfc9111.txt> | <https://www.rfc-editor.org/rfc/rfc9111.html#section-4.1> | 2026-12-26 |
| RFC 3986, URI generic syntax (the host and the port, section 3.2) | <https://www.rfc-editor.org/rfc/rfc3986.txt> | <https://www.rfc-editor.org/rfc/rfc3986.html#section-3.2> | 2026-12-26 |
| RFC 6585, additional HTTP status codes (429, section 4) | <https://www.rfc-editor.org/rfc/rfc6585.txt> | <https://www.rfc-editor.org/rfc/rfc6585.html#section-4> | 2026-12-25 |
| Crawlee for Python, request throttling | Not looked for: the ordinary page was read | <https://crawlee.dev/python/docs/guides/request-throttling> | 2026-12-25 |
| Apache Nutch, default settings (a page is skipped when its Crawl-delay is over 30 seconds) | <https://raw.githubusercontent.com/apache/nutch/master/conf/nutch-default.xml> | <https://github.com/apache/nutch/blob/master/conf/nutch-default.xml> | 2026-12-26 |
| Heritrix, `DispositionProcessor` (a Crawl-delay is kept up to 300 seconds) | <https://raw.githubusercontent.com/internetarchive/heritrix3/master/engine/src/main/java/org/archive/crawler/postprocessor/DispositionProcessor.java> | <https://github.com/internetarchive/heritrix3/blob/master/engine/src/main/java/org/archive/crawler/postprocessor/DispositionProcessor.java> | 2026-12-26 |
| Himalayas, API terms | <https://himalayas.app/api> | <https://himalayas.app/api> | 2026-12-22 |

<a id="the-vault-and-sync-tools"></a>

## 📓 The vault and sync tools

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| Obsidian help, how Obsidian stores data | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Files%20and%20folders/How%20Obsidian%20stores%20data.md> | <https://obsidian.md/help/Files+and+folders/How+Obsidian+stores+data> | 2026-12-21 |
| Syncthing, understanding synchronisation | <https://raw.githubusercontent.com/syncthing/docs/main/users/syncing.rst> | <https://docs.syncthing.net/users/syncing.html> | 2026-12-21 |
| Syncthing, what things are synced | <https://raw.githubusercontent.com/syncthing/docs/main/users/faq-parts/general.rst> | <https://docs.syncthing.net/users/faq.html#what-things-are-synced> | 2026-12-23 |
| LiveSync Bridge, `PeerStorage.ts` (a written file gets the time it had where it was saved) | <https://raw.githubusercontent.com/vrtmrz/livesync-bridge/main/PeerStorage.ts> | <https://github.com/vrtmrz/livesync-bridge/blob/main/PeerStorage.ts> | 2026-12-23 |
| Self-hosted LiveSync, settings | <https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/settings.md> | <https://github.com/vrtmrz/obsidian-livesync/blob/main/docs/settings.md> | 2026-12-21 |
| Self-hosted LiveSync, Hidden File Sync | <https://raw.githubusercontent.com/vrtmrz/obsidian-livesync/main/docs/tips/hidden-file-sync.md> | <https://github.com/vrtmrz/obsidian-livesync/blob/main/docs/tips/hidden-file-sync.md> | 2026-12-21 |
| Python, `os.replace` | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/os.rst> | <https://docs.python.org/3/library/os.html#os.replace> | 2026-12-21 |
| FreeDesktop.org, Trash specification 1.0 | None found: HTML only | <https://specifications.freedesktop.org/trash/1.0/> | 2026-12-23 |
| Obsidian help, Note composer (a merged note is removed) | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Plugins/Note%20composer.md> | <https://obsidian.md/help/plugins/note-composer> | 2026-12-24 |
| Paperless-ngx, usage (the consumption directory) | <https://raw.githubusercontent.com/paperless-ngx/paperless-ngx/main/docs/usage.md> | <https://docs.paperless-ngx.com/usage/> | 2026-12-24 |
| RFC 8621, JMAP for Mail (a sent draft leaves its folder, section 7.5.1) | <https://www.rfc-editor.org/rfc/rfc8621.txt> | <https://www.rfc-editor.org/rfc/rfc8621.html#section-7.5.1> | 2026-12-24 |
| Google Drive, delete and restore files | None found: HTML only | <https://support.google.com/drive/answer/2375102> | 2026-12-23 |
| Apple, delete files and folders on Mac | None found: HTML only | <https://support.apple.com/guide/mac-help/mchlp1093/mac> | 2026-12-23 |
| ICO, storage limitation | None found: HTML only | <https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-protection-principles/a-guide-to-the-data-protection-principles/storage-limitation/> | 2026-12-23 |

<a id="writing-and-documentation"></a>

## 📝 Writing and documentation

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| How GitHub makes a heading's address, html-pipeline 2.14.3 | <https://raw.githubusercontent.com/gjtorikian/html-pipeline/v2.14.3/lib/html/pipeline/toc_filter.rb> | <https://github.com/gjtorikian/html-pipeline> | 2026-12-22 |
| Diátaxis | <https://diataxis.fr/_sources/index.rst.txt>, and per page, such as `_sources/compass.rst.txt`, `_sources/reference.rst.txt` | <https://diataxis.fr/> | 2026-12-21 |
| GOV.UK, writing to GOV.UK standards (content design) | None found: HTML only, and the content API now returns only a redirect | <https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/> | 2026-12-21 |
| GOV.UK, use clear language | None found: HTML only | <https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/> | 2026-12-25 |
| GOV.UK, add links | None found: HTML only | <https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/add-links/> | 2026-12-21 |
| GOV.UK, A to Z style guide | None found: HTML only | <https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/> | 2026-12-21 |
| Nielsen Norman Group, how users read on the web | None found: HTML only | <https://www.nngroup.com/articles/how-users-read-on-the-web/> | 2026-12-25 |
| Microsoft Writing Style Guide, scannable content | <https://raw.githubusercontent.com/MicrosoftDocs/microsoft-style-guide/main/styleguide/scannable-content/index.md> | <https://learn.microsoft.com/en-us/style-guide/scannable-content/> | 2026-12-25 |
| US government, plain language guidelines, write short paragraphs | <https://raw.githubusercontent.com/GSA/plainlanguage.gov/main/_pages/guidelines/concise/write-short-paragraphs.md> | <https://github.com/GSA/plainlanguage.gov> | 2026-12-25 |
| Google developer documentation style guide | Add `.md.txt` to a page: <https://developers.google.com/style/highlights.md.txt>, `/style/code-in-text.md.txt`, `/style/placeholders.md.txt`, `/style/cross-references.md.txt`, `/style/timeless-documentation.md.txt`, `/style/procedures.md.txt`, `/style/images.md.txt` | <https://developers.google.com/style> | 2026-12-26 |
| Home Assistant, topic-based authoring | <https://raw.githubusercontent.com/home-assistant/developers.home-assistant/master/docs/documenting/topic-based-authoring.md> | <https://github.com/home-assistant/developers.home-assistant> | 2026-12-26 |
| Vue, writing guide for its documentation | <https://raw.githubusercontent.com/vuejs/docs/main/.github/contributing/writing-guide.md> | <https://github.com/vuejs/docs> | 2026-12-26 |
| Django, tutorial, part 1 | <https://raw.githubusercontent.com/django/django/main/docs/intro/tutorial01.txt> | <https://github.com/django/django> | 2026-12-26 |
| Syncthing, configuration | <https://raw.githubusercontent.com/syncthing/docs/main/users/config.rst> | <https://github.com/syncthing/docs> | 2026-12-26 |
| ASD-STE100 Simplified Technical English | Its own site refuses automated readers, so its rules were read second-hand, in Wikipedia's article | <https://en.wikipedia.org/wiki/Simplified_Technical_English> | 2026-12-26 |
| Write the Docs, documentation principles | <https://raw.githubusercontent.com/writethedocs/www/master/docs/guide/writing/docs-principles.rst> | <https://www.writethedocs.org/guide/writing/docs-principles/> | 2026-12-23 |
| GitHub, about READMEs | <https://docs.github.com/api/article/body?pathname=/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes> | <https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes> | 2026-12-21 |
| GitHub, a repository's social media preview | <https://docs.github.com/api/article/body?pathname=/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/customizing-your-repositorys-social-media-preview> | <https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/customizing-your-repositorys-social-media-preview> | 2026-12-24 |
| GitHub, basic writing and formatting syntax (relative links, and how many callouts to use) | <https://docs.github.com/api/article/body?pathname=/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax> | <https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax> | 2026-12-25 |
| GitHub, collapsed sections | <https://docs.github.com/api/article/body?pathname=/en/get-started/writing-on-github/working-with-advanced-formatting/organizing-information-with-collapsed-sections> | <https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/organizing-information-with-collapsed-sections> | 2026-12-25 |
| uv, README (one picture for light and dark, with a caption) | <https://raw.githubusercontent.com/astral-sh/uv/main/README.md> | <https://github.com/astral-sh/uv> | 2026-12-25 |
| Atuin, README (a centred opening, and pictures for light and dark) | <https://raw.githubusercontent.com/atuinsh/atuin/main/README.md> | <https://github.com/atuinsh/atuin> | 2026-12-25 |
| career-ops, README (the order of its parts, and folded lists) | <https://raw.githubusercontent.com/career-ops-hq/career-ops/main/README.md> | <https://github.com/career-ops-hq/career-ops> | 2026-12-25 |
| GitHub, community health files | <https://docs.github.com/api/article/body?pathname=/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file> | <https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file> | 2026-12-21 |
| GitHub, syntax for issue forms | <https://docs.github.com/api/article/body?pathname=/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-issue-forms> | <https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-issue-forms> | 2026-12-21 |
| GitHub, pull request templates | <https://docs.github.com/api/article/body?pathname=/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/creating-a-pull-request-template-for-your-repository> | <https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/creating-a-pull-request-template-for-your-repository> | 2026-12-21 |
| GitHub Docs index | <https://docs.github.com/llms.txt> | <https://docs.github.com/> | 2026-12-21 |
| The Good Docs Project templates | <https://gitlab.com/tgdp/templates/-/raw/main/README.md>, and per template, such as `how-to/guide_how-to.md`, `contributing-guide/guide_contributing-guide.md` | <https://gitlab.com/tgdp/templates> | 2026-12-21 |
| WCAG 2.2, as data | <https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json> | <https://www.w3.org/TR/WCAG22/> | 2026-12-21 |
| Command Line Interface Guidelines (clig.dev) | <https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md> | <https://clig.dev/> | 2026-12-21 |
| NO_COLOR | <https://raw.githubusercontent.com/jcs/no_color/master/index.md> | <https://no-color.org/> | 2026-12-21 |
| FORCE_COLOR | None found: HTML only | <https://force-color.org/> | 2026-12-21 |

<a id="usability-and-accessibility"></a>

## 🧭 Usability and accessibility

WCAG 2.2 itself is under [Writing and documentation](#writing-and-documentation).

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| Nielsen Norman Group, 10 usability heuristics for user interface design | None found: HTML only | <https://www.nngroup.com/articles/ten-usability-heuristics/> | 2026-12-23 |
| Nielsen Norman Group, user control and freedom | None found: HTML only | <https://www.nngroup.com/articles/user-control-and-freedom/> | 2026-12-23 |
| Nielsen Norman Group, aesthetic and minimalist design | None found: HTML only | <https://www.nngroup.com/articles/aesthetic-minimalist-design/> | 2026-12-23 |
| Nielsen Norman Group, recognition and recall | None found: HTML only | <https://www.nngroup.com/articles/recognition-and-recall/> | 2026-12-23 |
| Nielsen Norman Group, progressive disclosure | None found: HTML only | <https://www.nngroup.com/articles/progressive-disclosure/> | 2026-12-23 |
| Nielsen Norman Group, the Pareto principle | None found: HTML only | <https://www.nngroup.com/articles/pareto-principle/> | 2026-12-23 |
| Nielsen Norman Group, indicators, validations and notifications | Not looked for: the ordinary page was read | <https://www.nngroup.com/articles/indicators-validations-notifications/> | 2026-12-25 |
| Nielsen Norman Group, error-message guidelines | Not looked for: the ordinary page was read | <https://www.nngroup.com/articles/error-message-guidelines/> | 2026-12-25 |
| Obsidian help, Kanban view | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Bases/Layouts/Kanban%20view.md> | <https://obsidian.md/help/bases/views/kanban> | 2026-12-23 |
| Obsidian help, Bases functions | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Bases/Functions.md> | <https://obsidian.md/help/bases/functions> | 2026-12-23 |
| Obsidian help, Mobile app | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Getting%20started/Mobile%20app.md> | <https://obsidian.md/help/mobile> | 2026-12-23 |
| Himalayas, job application tracker | None found: HTML only | <https://himalayas.app/docs/job-application-tracker> | 2026-12-23 |
| Huntr, understanding the job card | None found: HTML only | <https://help.huntr.co/en/articles/12640406-understanding-the-job-card> | 2026-12-23 |
| Teal, how to track your job applications | None found: HTML only. It refuses some automated readers | <https://help.tealhq.com/en/articles/14435727-how-to-track-your-job-applications> | 2026-12-23 |
| W3C, WCAG2ICT: applying WCAG 2.2 to documents and software outside the web | None found: HTML only | <https://www.w3.org/TR/wcag2ict-22/> | 2026-12-23 |
| W3C, Understanding 1.4.3 Contrast (Minimum): 4.5 to 1 for text, which `accent` is held to | None found: HTML only | <https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html> | 2026-12-24 |
| W3C, Understanding 1.4.11 Non-text Contrast (graphics, and why logos are left out) | None found: HTML only | <https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html> | 2026-12-24 |
| Obsidian, colour variables and their default values | <https://raw.githubusercontent.com/obsidianmd/obsidian-developer-docs/main/en/Reference/CSS%20variables/Foundations/Colors.md> | <https://docs.obsidian.md/Reference/CSS+variables/Foundations/Colors> | 2026-12-23 |

<a id="code-files-and-releases"></a>

## 📁 Code, files and releases

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| PEP 8 | <https://raw.githubusercontent.com/python/peps/main/peps/pep-0008.rst>, and the same pattern by number | <https://peps.python.org/pep-0008/> | 2026-12-21 |
| PEP 257 | <https://raw.githubusercontent.com/python/peps/main/peps/pep-0257.rst> | <https://peps.python.org/pep-0257/> | 2026-12-21 |
| PEP 20 | <https://raw.githubusercontent.com/python/peps/main/peps/pep-0020.rst> | <https://peps.python.org/pep-0020/> | 2026-12-23 |
| Google, Python style guide | <https://raw.githubusercontent.com/google/styleguide/gh-pages/pyguide.md> | <https://google.github.io/styleguide/pyguide.html> | 2026-12-23 |
| Google, shell style guide | <https://raw.githubusercontent.com/google/styleguide/gh-pages/shellguide.md> | <https://google.github.io/styleguide/shellguide.html> | 2026-12-23 |
| Python, `unittest` (a test case on its own) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/unittest.rst> | <https://docs.python.org/3/library/unittest.html> | 2026-12-23 |
| CPython, tests split into files by feature (`SPLITTESTDIRS`, and `Lib/test/test_concurrent_futures/`) | <https://raw.githubusercontent.com/python/cpython/main/Lib/test/libregrtest/findtests.py> | <https://github.com/python/cpython/issues/108388> | 2026-12-26 |
| pytest, good integration practices (names of test files) | <https://raw.githubusercontent.com/pytest-dev/pytest/main/doc/en/explanation/goodpractices.rst> | <https://docs.pytest.org/en/stable/explanation/goodpractices.html> | 2026-12-26 |
| Python, `unittest.mock` (where to patch) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/unittest.mock.rst> | <https://docs.python.org/3/library/unittest.mock.html> | 2026-12-23 |
| VCR.py, answers recorded once for tests, and what to filter out before they are committed | Not looked for: the ordinary page was read | <https://vcrpy.readthedocs.io/en/latest/advanced.html> | 2026-12-26 |
| Python, `unittest`, `TestCase.addCleanup` (what runs after a test, and in which order) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/unittest.rst> | <https://docs.python.org/3/library/unittest.html> | 2026-12-26 |
| PEP 578 (audit hooks) | <https://raw.githubusercontent.com/python/peps/main/peps/pep-0578.rst> | <https://peps.python.org/pep-0578/> | 2026-12-26 |
| Python, `sys.addaudithook` | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/sys.rst> | <https://docs.python.org/3/library/sys.html> | 2026-12-26 |
| Python, the audit events of `socket` | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/socket.rst> | <https://docs.python.org/3/library/audit_events.html> | 2026-12-26 |
| Python, `site` (`sitecustomize`) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/site.rst> | <https://docs.python.org/3/library/site.html> | 2026-12-26 |
| Python, `test` (resources such as the network) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/test.rst> | <https://docs.python.org/3/library/test.html> | 2026-12-26 |
| pytest-socket | <https://raw.githubusercontent.com/miketheman/pytest-socket/main/README.md> | <https://github.com/miketheman/pytest-socket> | 2026-12-26 |
| Django, `SimpleTestCase` (`DatabaseOperationForbidden`) | <https://raw.githubusercontent.com/django/django/main/django/test/testcases.py> | <https://github.com/django/django/blob/main/django/test/testcases.py> | 2026-12-26 |
| Homebrew, the `sitecustomize.py` of its Python | <https://raw.githubusercontent.com/Homebrew/homebrew-core/main/Formula/p/python@3.13.rb> | <https://github.com/Homebrew/homebrew-core/blob/main/Formula/p/python%403.13.rb> | 2026-12-26 |
| Import Linter 2.18: the layers and acyclic siblings contracts, `ignored_imports`, and `exclude_type_checking_imports` | <https://raw.githubusercontent.com/seddonym/import-linter/main/docs/contract_types/layers.md>, and `acyclic_siblings.md` and `index.md` in the same folder; <https://raw.githubusercontent.com/seddonym/import-linter/main/docs/get_started/configure.md> | <https://import-linter.readthedocs.io/en/stable/contract_types/layers/> | 2026-12-26 |
| ArchUnit, freezing rules (a record of known violations that only shrinks) | <https://raw.githubusercontent.com/TNG/ArchUnit/main/docs/userguide/008_The_Library_API.adoc> | <https://www.archunit.org/userguide/html/000_Index.html> | 2026-12-26 |
| Packwerk, the package todo file | <https://raw.githubusercontent.com/Shopify/packwerk/main/USAGE.md> | <https://github.com/Shopify/packwerk/blob/main/USAGE.md> | 2026-12-26 |
| Rust, the check that the paths named in `triagebot.toml` exist | <https://raw.githubusercontent.com/rust-lang/rust/main/src/tools/tidy/src/triagebot.rs> | <https://github.com/rust-lang/rust/blob/main/src/tools/tidy/src/triagebot.rs> | 2026-12-26 |
| PyPA, writing pyproject.toml | <https://packaging.python.org/en/latest/_sources/guides/writing-pyproject-toml.rst.txt> | <https://packaging.python.org/en/latest/guides/writing-pyproject-toml/> | 2026-12-21 |
| PyPA, making a PyPI-friendly README (relative paths do not resolve on PyPI) | <https://packaging.python.org/en/latest/_sources/guides/making-a-pypi-friendly-readme.rst.txt> | <https://packaging.python.org/en/latest/guides/making-a-pypi-friendly-readme/> | 2026-12-22 |
| setuptools, dynamic metadata | <https://setuptools.pypa.io/en/latest/_sources/userguide/pyproject_config.rst.txt> | <https://setuptools.pypa.io/en/latest/userguide/pyproject_config.html> | 2026-12-22 |
| readme_renderer 46.0, which PyPI renders descriptions with: `_prefix_relative_links`, and the tags and attributes it keeps (`ALLOWED_TAGS`) | The installed package's `markdown.py` and `clean.py` | <https://github.com/pypa/readme_renderer> | 2026-12-25 |
| TorchMetrics' `setup.py`, which points README paths at the release | <https://raw.githubusercontent.com/Lightning-AI/torchmetrics/HEAD/setup.py> | <https://github.com/Lightning-AI/torchmetrics> | 2026-12-22 |
| PyPA, core metadata (`License-Expression`) | <https://packaging.python.org/en/latest/_sources/specifications/core-metadata.rst.txt> | <https://packaging.python.org/en/latest/specifications/core-metadata/> | 2026-12-22 |
| PyPA, src layout | <https://packaging.python.org/en/latest/_sources/discussions/src-layout-vs-flat-layout.rst.txt> | <https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/> | 2026-12-21 |
| TOML 1.0 | <https://raw.githubusercontent.com/toml-lang/toml/main/toml.md> | <https://toml.io/en/v1.0.0> | 2026-12-21 |
| W3C, SVG 1.1 (Second Edition) | None found: HTML only | <https://www.w3.org/TR/SVG11/> | 2026-12-24 |
| W3C, SVG 2 (its status only) | None found: HTML only | <https://www.w3.org/TR/SVG2/> | 2026-12-24 |
| SIL Open Font License 1.1, for Bricolage Grotesque, Public Sans and Newsreader | <https://openfontlicense.org/documents/OFL.txt> | <https://openfontlicense.org/open-font-license-official-text/> | 2026-12-24 |
| SIL, OFL FAQ (shipping a font, cutting one down, a font inside a PDF) | <https://openfontlicense.org/documents/OFL-FAQ.txt> | <https://openfontlicense.org/ofl-faq/> | 2026-12-24 |
| W3C, PNG (Third Edition): its parts, and the place that a photo's Exif data may hold | None found: HTML only | <https://www.w3.org/TR/png-3/> | 2026-12-24 |
| IETF, RFC 9649, WebP: its parts | <https://www.rfc-editor.org/rfc/rfc9649.txt> | <https://www.rfc-editor.org/rfc/rfc9649> | 2026-12-24 |
| ITU-T, T.81, JPEG: its markers | None found: PDF only | <https://www.w3.org/Graphics/JPEG/itu-t81.pdf> | 2026-12-24 |
| W3C, WOFF 2.0 | None found: HTML only | <https://www.w3.org/TR/WOFF2/> | 2026-12-24 |
| Microsoft, OpenType, the OS/2 table (`fsType`: what a document may do with a font) | None found: HTML only | <https://learn.microsoft.com/en-us/typography/opentype/spec/os2> | 2026-12-24 |
| Unicode, CLDR, how each language writes a date and which paper a country uses | <https://github.com/unicode-org/cldr-json> | <https://cldr.unicode.org/> | 2026-12-24 |
| atipo, font licence, for Wotfard | None found: HTML only | <https://www.atipofoundry.com/license> | 2026-12-24 |
| XDG Base Directory specification | None found: the raw file on freedesktop's GitLab sits behind a bot check | <https://specifications.freedesktop.org/basedir/latest/> | 2026-12-21 |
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
| Obsidian help, Bases syntax | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Bases/Bases%20syntax.md>, and the same repository for other pages | <https://obsidian.md/help/bases/syntax> | 2026-12-21 |

<a id="naming"></a>

## 🔤 Naming

What other tools call an action or a thing. clig.dev and GOV.UK's A to Z style guide are under Writing and documentation.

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
| npm CLI commands (`init`, `run`, `doctor`, `dry-run`) | None found: HTML only | <https://docs.npmjs.com/cli/v10/commands/> | 2026-12-21 |
| npm, `npm init` (`-y`) | <https://raw.githubusercontent.com/npm/cli/latest/docs/lib/content/commands/npm-init.md> | <https://docs.npmjs.com/cli/commands/npm-init/> | 2026-12-23 |
| GitHub CLI, the options of `gh pr create` | <https://raw.githubusercontent.com/cli/cli/trunk/pkg/cmd/pr/create/create.go> | <https://cli.github.com/manual/gh_pr_create> | 2026-12-23 |
| git, `git commit` | <https://raw.githubusercontent.com/git/git/master/Documentation/git-commit.adoc> | <https://git-scm.com/docs/git-commit> | 2026-12-23 |
| wget manual (`-i`) | <https://www.gnu.org/software/wget/manual/wget.txt> | <https://www.gnu.org/software/wget/manual/wget.html> | 2026-12-23 |
| fswatch (`-1`) | <https://raw.githubusercontent.com/emcrisostomo/fswatch/master/fswatch/src/fswatch.cpp> | <https://github.com/emcrisostomo/fswatch> | 2026-12-23 |
| Cargo commands (`add`, `check`, `run`, `init`) | None found: HTML only | <https://doc.rust-lang.org/cargo/commands/index.html> | 2026-12-21 |
| Homebrew manpage | <https://raw.githubusercontent.com/Homebrew/brew/main/docs/Manpage.md> | <https://docs.brew.sh/Manpage> | 2026-12-21 |
| systemctl | None found: HTML only | <https://www.freedesktop.org/software/systemd/man/latest/systemctl.html> | 2026-12-21 |
| Terraform CLI commands | None found: HTML only | <https://developer.hashicorp.com/terraform/cli/commands> | 2026-12-21 |
| apt-get | None found: HTML only | <https://manpages.debian.org/bookworm/apt/apt-get.8.en.html> | 2026-12-21 |
| dnf5 | None found: HTML only | <https://dnf5.readthedocs.io/en/latest/dnf5.8.html> | 2026-12-21 |
| Helm, `install` | None found: HTML only | <https://helm.sh/docs/helm/helm_install/> | 2026-12-21 |
| Ansible, check mode | None found: HTML only | <https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html> | 2026-12-21 |
| Angular, `ng generate` | None found: HTML only | <https://angular.dev/cli/generate> | 2026-12-21 |
| Rails, migrations | <https://raw.githubusercontent.com/rails/rails/main/guides/source/active_record_migrations.md> | <https://guides.rubyonrails.org/active_record_migrations.html> | 2026-12-21 |
| Django, `migrate` | <https://raw.githubusercontent.com/django/django/main/docs/ref/django-admin.txt> | <https://docs.djangoproject.com/en/stable/ref/django-admin/> | 2026-12-21 |
| GitHub Docs, archiving a repository; creating and closing an issue; a pull request's stage | <https://docs.github.com/api/article/body?pathname=/en/repositories/archiving-a-github-repository/archiving-repositories>, and the same form for each page | <https://docs.github.com/en/repositories/archiving-a-github-repository/archiving-repositories> | 2026-12-21 |
| AWS, launching an instance and `run-instances` | None found: HTML only | <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-launch-instance-wizard.html>, <https://docs.aws.amazon.com/cli/latest/reference/ec2/run-instances.html> | 2026-12-21 |
| Google Cloud, creating an instance and `gcloud compute instances create` | None found: HTML only | <https://docs.cloud.google.com/compute/docs/instances/create-start-instance>, <https://docs.cloud.google.com/sdk/gcloud/reference/compute/instances/create> | 2026-12-21 |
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
| Workable, pipeline stages | None found: HTML only | <https://help.workable.com/hc/en-us/articles/115011967408-Customizing-the-recruiting-pipeline> | 2026-12-21 |
| schema.org, JobPosting, whose `baseSalary` is a number, an amount or a price | None found: HTML only | <https://schema.org/JobPosting>, <https://schema.org/MonetaryAmount>, <https://schema.org/PriceSpecification> | 2026-12-26 |
| schema.org, QuantitativeValue and `unitText`, which names no fixed words | None found: HTML only | <https://schema.org/QuantitativeValue>, <https://schema.org/unitText> | 2026-12-26 |
| Google Search, job posting structured data, with the words of `unitText` (HOUR, DAY, WEEK, MONTH, YEAR) | None found: HTML only | <https://developers.google.com/search/docs/appearance/structured-data/job-posting> | 2026-12-26 |
| GOV.UK, managing vacancies and applicants; advertise a job | None found: HTML only | <https://www.gov.uk/guidance/managing-vacancies-and-applicants>, <https://www.gov.uk/advertise-job> | 2026-12-21 |
| Reed and Totaljobs, recruiter pages | None found: HTML only | <https://www.reed.co.uk/recruiter>, <https://www.totaljobs.com/recruiters/> | 2026-12-21 |
| GOV.UK Design System, button, checkboxes, tag, task list, complete multiple tasks | <https://raw.githubusercontent.com/alphagov/govuk-design-system/main/src/components/tag/index.md>, and `components/button`, `components/checkboxes`, `components/task-list`, `patterns/complete-multiple-tasks` | <https://design-system.service.gov.uk/components/tag/> | 2026-12-21 |
| Apple Human Interface Guidelines, buttons and toggles | <https://developer.apple.com/tutorials/data/design/human-interface-guidelines/buttons.json>, and `toggles.json` | <https://developer.apple.com/design/human-interface-guidelines/buttons> | 2026-12-21 |
| Material 3 buttons, as Android publishes them (m3.material.io renders only in JavaScript) | None found: HTML only | <https://developer.android.com/design/ui/tv/guides/components/buttons> | 2026-12-21 |
| Microsoft Writing Style Guide (capitalisation, check box, add, restore) | <https://raw.githubusercontent.com/MicrosoftDocs/microsoft-style-guide/main/styleguide/capitalization.md>, and the same repository for the word list | <https://learn.microsoft.com/en-us/style-guide/capitalization> | 2026-12-21 |
| Microsoft, Windows app buttons and check boxes | None found: HTML only | <https://learn.microsoft.com/en-us/windows/apps/develop/ui/controls/buttons>, <https://learn.microsoft.com/en-us/windows/apps/develop/ui/controls/checkbox> | 2026-12-21 |
| Atlassian Design System, lozenge, button, language and grammar | None found: HTML only | <https://atlassian.design/components/lozenge/usage>, <https://atlassian.design/components/button/usage>, <https://atlassian.design/foundations/content/language-and-grammar> | 2026-12-21 |

<a id="linux-macos-and-windows"></a>

## 🌍 Linux, macOS and Windows

Where files live, scheduling, printing, encoding and the other differences between systems.

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| Apple, File System Programming Guide (Application Support, Caches, Logs, Preferences) | None found: HTML only | <https://developer.apple.com/library/archive/documentation/FileManagement/Conceptual/FileSystemProgrammingGuide/MacOSXDirectories/MacOSXDirectories.html> | 2026-12-21 |
| Microsoft, known folder IDs (`%APPDATA%`, `%LOCALAPPDATA%`) | <https://raw.githubusercontent.com/MicrosoftDocs/win32/docs/desktop-src/shell/knownfolderid.md> | <https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid> | 2026-12-21 |
| Microsoft, CSIDL (roaming and local application data) | <https://raw.githubusercontent.com/MicrosoftDocs/win32/docs/desktop-src/shell/csidl.md> | <https://learn.microsoft.com/en-us/windows/win32/shell/csidl> | 2026-12-21 |
| Microsoft, store and retrieve app data (packaged apps) | None found: HTML only | <https://learn.microsoft.com/en-us/windows/apps/develop/data/store-and-retrieve-app-data> | 2026-12-21 |
| platformdirs, macOS, Windows, Unix and XDG code | <https://raw.githubusercontent.com/tox-dev/platformdirs/main/src/platformdirs/macos.py>, and `windows.py`, `unix.py`, `_xdg.py` beside it | <https://github.com/tox-dev/platformdirs> | 2026-12-21 |
| platformdirs, changelog (XDG variables on macOS, 4.6.0) | <https://raw.githubusercontent.com/tox-dev/platformdirs/main/docs/changelog.rst> | <https://platformdirs.readthedocs.io/en/latest/changelog.html> | 2026-12-21 |
| Ruff 0.5.0 changelog and pull request 11115 (user settings moved to `~/.config` on macOS) | <https://raw.githubusercontent.com/astral-sh/ruff/main/changelogs/0.5.x.md> | <https://github.com/astral-sh/ruff/pull/11115> | 2026-12-21 |
| jj changelog, pull request 6300 and issue 3434 (settings moved to `~/.config` on macOS) | <https://raw.githubusercontent.com/jj-vcs/jj/main/CHANGELOG.md> | <https://github.com/jj-vcs/jj/pull/6300> | 2026-12-21 |
| uv, configuration files | <https://raw.githubusercontent.com/astral-sh/uv/main/docs/concepts/configuration-files.md> | <https://docs.astral.sh/uv/concepts/configuration-files/> | 2026-12-21 |
| GitHub CLI, config directory (`ConfigDir`) | <https://raw.githubusercontent.com/cli/go-gh/trunk/pkg/config/config.go> | <https://github.com/cli/go-gh> | 2026-12-21 |
| Neovim, `stdpath` table | <https://raw.githubusercontent.com/neovim/neovim/master/runtime/doc/starting.txt> | <https://neovim.io/doc/user/starting.html> | 2026-12-21 |
| Helix, configuration | <https://raw.githubusercontent.com/helix-editor/helix/master/book/src/configuration.md> | <https://docs.helix-editor.com/configuration.html> | 2026-12-21 |
| fish, configuration files | <https://raw.githubusercontent.com/fish-shell/fish-shell/master/doc_src/language.rst> | <https://fishshell.com/docs/current/language.html> | 2026-12-21 |
| Alacritty, configuration (alacritty(5)) | <https://raw.githubusercontent.com/alacritty/alacritty/master/extra/man/alacritty.5.scd> | <https://alacritty.org/config-alacritty.html> | 2026-12-21 |
| Starship, configuration | <https://raw.githubusercontent.com/starship/starship/master/docs/config/README.md> | <https://starship.rs/config/> | 2026-12-21 |
| git, `git config` files | <https://raw.githubusercontent.com/git/git/master/Documentation/git-config.adoc> | <https://git-scm.com/docs/git-config> | 2026-12-21 |
| Go, `os.UserConfigDir` | <https://raw.githubusercontent.com/golang/go/master/src/os/file.go> | <https://pkg.go.dev/os#UserConfigDir> | 2026-12-21 |
| Rust `dirs` crate, and pull request 40 (XDG on macOS refused) | <https://raw.githubusercontent.com/dirs-dev/dirs-rs/main/README.md> | <https://github.com/dirs-dev/dirs-rs/pull/40> | 2026-12-21 |
| Rust `etcetera` crate (base and native strategies) | <https://raw.githubusercontent.com/lunacookies/etcetera/master/README.md> | <https://github.com/lunacookies/etcetera> | 2026-12-21 |
| lazygit, config location | <https://raw.githubusercontent.com/jesseduffield/lazygit/master/docs/Config.md> | <https://github.com/jesseduffield/lazygit/blob/master/docs/Config.md> | 2026-12-21 |
| k9s, config location | <https://raw.githubusercontent.com/derailed/k9s/master/README.md> | <https://k9scli.io/> | 2026-12-21 |
| Nushell, configuration | <https://raw.githubusercontent.com/nushell/nushell.github.io/main/book/configuration.md> | <https://www.nushell.sh/book/configuration.html> | 2026-12-21 |
| pip, configuration file locations | <https://raw.githubusercontent.com/pypa/pip/main/docs/html/topics/configuration.md> | <https://pip.pypa.io/en/stable/topics/configuration/> | 2026-12-21 |
| pip, `replace` with retries | <https://raw.githubusercontent.com/pypa/pip/main/src/pip/_internal/utils/filesystem.py> | <https://github.com/pypa/pip/blob/main/src/pip/_internal/utils/filesystem.py> | 2026-12-21 |
| systemd, timer, service, unit and loginctl man pages | <https://raw.githubusercontent.com/systemd/systemd/main/man/systemd.timer.xml>, and `systemd.service.xml`, `systemd.unit.xml`, `loginctl.xml` beside it | <https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html> | 2026-12-21 |
| launchd.plist(5) and launchctl(1) | A text copy: <https://keith.github.io/xcode-man-pages/launchd.plist.5.html>, <https://keith.github.io/xcode-man-pages/launchctl.1.html> | Run `man launchd.plist` on a Mac | 2026-12-21 |
| Apple, creating launch daemons and agents | None found: HTML only | <https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html> | 2026-12-21 |
| Apple, manage login items and background tasks | None found: HTML only | <https://support.apple.com/guide/deployment/manage-login-items-background-tasks-mac-depdca572563/web> | 2026-12-21 |
| Microsoft, `schtasks /create` | <https://raw.githubusercontent.com/MicrosoftDocs/windowsserverdocs/main/WindowsServerDocs/administration/windows-commands/schtasks-create.md> | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-create> | 2026-12-21 |
| Microsoft, `schtasks /query` and `schtasks /delete` | <https://raw.githubusercontent.com/MicrosoftDocs/windowsserverdocs/main/WindowsServerDocs/administration/windows-commands/schtasks-query.md>, and `schtasks-delete.md` in the same folder | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-query> | 2026-12-22 |
| GitHub Actions, variables reference (CI, GITHUB_ACTIONS, RUNNER_ENVIRONMENT, RUNNER_OS) | <https://docs.github.com/api/article/body?pathname=/en/actions/reference/workflows-and-actions/variables> | <https://docs.github.com/en/actions/reference/workflows-and-actions/variables> | 2026-12-22 |
| Microsoft, Task Scheduler settings and schema (ExecutionTimeLimit, StartWhenAvailable, RestartOnFailure, LogonTrigger, LogonType, Enabled) | <https://raw.githubusercontent.com/MicrosoftDocs/win32/docs/desktop-src/TaskSchd/tasksettings-executiontimelimit.md>, and the other `TaskSchd/` pages | <https://learn.microsoft.com/en-us/windows/win32/taskschd/task-scheduler-start-page> | 2026-12-21 |
| Microsoft, `New-ScheduledTaskSettingsSet` and `New-ScheduledTaskTrigger` | None found: HTML only | <https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtasksettingsset> | 2026-12-21 |
| Syncthing, starting Syncthing automatically | <https://raw.githubusercontent.com/syncthing/docs/main/users/autostart.rst> | <https://docs.syncthing.net/users/autostart.html> | 2026-12-21 |
| Homebrew, `brew services` and the formula cookbook | <https://raw.githubusercontent.com/Homebrew/brew/main/docs/Manpage.md>, and `Formula-Cookbook.md` beside it | <https://docs.brew.sh/Manpage> | 2026-12-21 |
| pm2 and kardianos/service (native services from one definition) | <https://raw.githubusercontent.com/Unitech/pm2/master/README.md>, https://raw.githubusercontent.com/kardianos/service/master/README.md | <https://github.com/kardianos/service> | 2026-12-21 |
| Chrome, headless mode and its flags | <https://developer.chrome.com/docs/chromium/headless.md.txt>, <https://developer.chrome.com/docs/automation-and-testing/headless-cli.md.txt> | <https://developer.chrome.com/docs/automation-and-testing/headless> | 2026-12-21 |
| Chromium, headless switches and Windows installer | <https://raw.githubusercontent.com/chromium/chromium/main/components/headless/command_handler/headless_command_switches.cc> | <https://chromium.googlesource.com/chromium/src/+/main/chrome/installer/mini_installer/README.md> | 2026-12-21 |
| chrome-launcher, finding Chrome (`CHROME_PATH`) | <https://raw.githubusercontent.com/GoogleChrome/chrome-launcher/main/src/chrome-finder.ts> | <https://github.com/GoogleChrome/chrome-launcher> | 2026-12-21 |
| Playwright, browsers, their cache and install paths | <https://raw.githubusercontent.com/microsoft/playwright/main/docs/src/browsers.md>, and `packages/playwright-core/src/server/registry/index.ts` | <https://playwright.dev/docs/browsers> | 2026-12-21 |
| winget, Homebrew and Scoop package names (`Google.Chrome`, `OpenJS.NodeJS.LTS`, `Git.Git`; `google-chrome`, `node`, `poppler`) | <https://api.github.com/repos/microsoft/winget-pkgs/contents/manifests/g/Google/Chrome>, <https://formulae.brew.sh/api/cask/google-chrome.json>, <https://formulae.brew.sh/api/formula/node.json> | <https://github.com/microsoft/winget-pkgs> | 2026-12-22 |
| winget and Homebrew names for installing rolecrawl's prerequisites (`Python.Python.3.15`, Homebrew's `python` alias; its `chromium` cask disabled on 2026-09-01) | <https://api.github.com/repos/microsoft/winget-pkgs/contents/manifests/p/Python/Python/3>, <https://raw.githubusercontent.com/Homebrew/homebrew-core/main/Aliases/python>, <https://formulae.brew.sh/api/cask/chromium.json> | <https://formulae.brew.sh/> | 2026-12-22 |
| winget, installing several packages in one command | None found: HTML only | <https://learn.microsoft.com/en-us/windows/package-manager/winget/install> | 2026-12-22 |
| pipx, installing it on macOS and Windows | <https://raw.githubusercontent.com/pypa/pipx/main/docs/how-to/install-pipx.rst> | <https://pipx.pypa.io/stable/how-to/install-pipx.html> | 2026-12-22 |
| ISO 32000-1:2008, PDF (page tree, object streams, ToUnicode, properties, metadata, a link's description) | None found: a PDF only | <https://opensource.adobe.com/dc-acrobat-sdk-docs/pdfstandards/PDF32000_2008.pdf> | 2026-12-24 |
| veraPDF, its rules for PDF/UA-1 (ISO 14289-1) | <https://raw.githubusercontent.com/veraPDF/veraPDF-validation-profiles/integration/PDF_UA/PDFUA-1.xml> | <https://github.com/veraPDF/veraPDF-validation-profiles/wiki/PDFUA-Part-1-rules> | 2026-12-24 |
| Skia, PDF writer (`SkPDFDocument.cpp`, `SkPDFFont.cpp`, `SkPDFTypes.cpp`) | <https://raw.githubusercontent.com/google/skia/main/src/pdf/SkPDFDocument.cpp> | <https://skia.org/docs/user/sample/pdf/> | 2026-12-21 |
| poppler and its builds (Homebrew, conda-forge, poppler-windows, Scoop, MSYS2) | <https://formulae.brew.sh/api/formula/poppler.json>, https://raw.githubusercontent.com/oschwartz10612/poppler-windows/master/README.md, https://raw.githubusercontent.com/ScoopInstaller/Main/master/bucket/poppler.json | <https://poppler.freedesktop.org/> | 2026-12-21 |
| pypdf, pdfminer.six and PyMuPDF licences | <https://pypi.org/pypi/pypdf/json>, and the same for the others | <https://pypi.org/project/pypdf/> | 2026-12-21 |
| libnotify, `notify-send` | <https://raw.githubusercontent.com/GNOME/libnotify/master/docs/notify-send.xml> | <https://github.com/GNOME/libnotify> | 2026-12-21 |
| freedesktop.org, Desktop Notifications Specification, icons and images | None found: HTML only | <https://specifications.freedesktop.org/notification/latest/icons-and-images.html> | 2026-12-24 |
| KDE Plasma, how it reads an alert's icon | <https://raw.githubusercontent.com/KDE/plasma-workspace/master/libnotificationmanager/notification.cpp> | <https://github.com/KDE/plasma-workspace/blob/master/libnotificationmanager/notification.cpp> | 2026-12-24 |
| GNOME Shell, how it reads an alert's icon | <https://raw.githubusercontent.com/GNOME/gnome-shell/main/js/ui/notificationDaemon.js> | <https://github.com/GNOME/gnome-shell/blob/main/js/ui/notificationDaemon.js> | 2026-12-24 |
| dunst, how it reads an alert's icon | <https://raw.githubusercontent.com/dunst-project/dunst/master/src/icon.c> | <https://github.com/dunst-project/dunst/blob/master/src/icon.c> | 2026-12-24 |
| mako, how it reads an alert's icon | <https://raw.githubusercontent.com/emersion/mako/master/icon.c> | <https://github.com/emersion/mako/blob/master/icon.c> | 2026-12-24 |
| Apple, `osascript(1)` (arguments to the run handler, `-e`) | <https://keith.github.io/xcode-man-pages/osascript.1.html>, a copy of the manual page Xcode installs | `man 1 osascript` on a Mac | 2026-12-22 |
| Apple, Mac Automation Scripting Guide, displaying notifications | None found: HTML only | <https://developer.apple.com/library/archive/documentation/LanguagesUtilities/Conceptual/MacAutomationScriptingGuide/DisplayNotifications.html> | 2026-12-21 |
| GNOME Human Interface Guidelines, notifications | Not looked for: the ordinary page was read | <https://developer.gnome.org/hig/patterns/feedback/notifications.html> | 2026-12-25 |
| KDE Human Interface Guidelines, communicating status changes | Not looked for: the ordinary page was read | <https://develop.kde.org/hig/status_changes/> | 2026-12-25 |
| Apple Human Interface Guidelines, notifications | <https://developer.apple.com/design/human-interface-guidelines/notifications.md> | <https://developer.apple.com/design/human-interface-guidelines/notifications> | 2026-12-25 |
| Android, notifications on the home and lock screens | Not looked for: the ordinary page was read | <https://developer.android.com/design/ui/mobile/guides/home-screen/notifications> | 2026-12-25 |
| Microsoft, notifications in the Windows 7 user experience guidelines (how long a title and a message may be) | Not looked for: the ordinary page was read | <https://learn.microsoft.com/en-us/windows/win32/uxguide/mess-notif> | 2026-12-25 |
| Google, Site Reliability Engineering, monitoring distributed systems (every page should be actionable) | Not looked for: the ordinary page was read | <https://sre.google/sre-book/monitoring-distributed-systems/> | 2026-12-25 |
| Microsoft, toast notifications from desktop apps (`CreateToastNotifier`) | <https://raw.githubusercontent.com/MicrosoftDocs/winrt-api/docs/windows.ui.notifications/toastnotificationmanager_createtoastnotifier_163337301.md> | <https://learn.microsoft.com/en-us/uwp/api/windows.ui.notifications.toastnotificationmanager.createtoastnotifier> | 2026-12-21 |
| PEP 686 and PEP 597 (UTF-8 by default, `EncodingWarning`) | <https://raw.githubusercontent.com/python/peps/main/peps/pep-0686.rst>, and `pep-0597.rst` | <https://peps.python.org/pep-0686/> | 2026-12-21 |
| PEP 528 (Windows console in UTF-8) | <https://raw.githubusercontent.com/python/peps/main/peps/pep-0528.rst> | <https://peps.python.org/pep-0528/> | 2026-12-21 |
| Python, `io`, `subprocess`, `os`, `os.path`, `shutil`, `stat`, `sys`, `tempfile`, `readline`, `time` and What's New 3.13 and 3.15 | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/io.rst>, and the same folder for the others | <https://docs.python.org/3/library/> | 2026-12-21 |
| Python, using Python on Windows (long paths, the install manager, `pythonw`) | <https://raw.githubusercontent.com/python/cpython/main/Doc/using/windows.rst> | <https://docs.python.org/3/using/windows.html> | 2026-12-21 |
| CPython issues 90161 (`os.replace` on Windows) and 114539 (batch files) | `gh issue view 90161 -R python/cpython` | <https://github.com/python/cpython/issues/90161> | 2026-12-21 |
| Python, What's New in 3.12 (`os.mkdir` and `tempfile.mkdtemp` limit a `0o700` folder to its creator on Windows from 3.12.4) | <https://raw.githubusercontent.com/python/cpython/3.12/Doc/whatsnew/3.12.rst> | <https://docs.python.org/3.12/whatsnew/3.12.html> | 2026-12-22 |
| Python, `subprocess` security considerations (batch files on Windows) and `tempfile.gettempdir` (where the temporary folder is) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/subprocess.rst>, and `tempfile.rst` | <https://docs.python.org/3/library/subprocess.html#security-considerations> | 2026-12-22 |
| Ruff, `PLW1514` unspecified-encoding | <https://raw.githubusercontent.com/astral-sh/ruff/main/crates/ruff_linter/src/rules/pylint/rules/unspecified_encoding.rs> | <https://docs.astral.sh/ruff/rules/unspecified-encoding/> | 2026-12-21 |
| Ruff, settings (`lint.mccabe`) | <https://raw.githubusercontent.com/astral-sh/ruff/main/crates/ruff_workspace/src/options.rs> | <https://docs.astral.sh/ruff/settings/> | 2026-12-22 |
| Microsoft, naming files, paths and namespaces | <https://raw.githubusercontent.com/MicrosoftDocs/win32/docs/desktop-src/FileIO/naming-a-file.md> | <https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file> | 2026-12-21 |
| Microsoft, maximum path length | <https://raw.githubusercontent.com/MicrosoftDocs/win32/docs/desktop-src/FileIO/maximum-file-path-limitation.md> | <https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation> | 2026-12-21 |
| Microsoft, `CreateFileW` (sharing modes) and `CreateProcessW` | <https://raw.githubusercontent.com/MicrosoftDocs/sdk-api/docs/sdk-api-src/content/fileapi/nf-fileapi-createfilew.md>, and `processthreadsapi/nf-processthreadsapi-createprocessw.md` | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew> | 2026-12-21 |
| Microsoft, console virtual terminal sequences and console modes | <https://raw.githubusercontent.com/MicrosoftDocs/Console-Docs/main/docs/console-virtual-terminal-sequences.md> | <https://learn.microsoft.com/en-us/windows/console/console-virtual-terminal-sequences> | 2026-12-21 |
| Microsoft, file attribute constants (RECALL_ON_DATA_ACCESS) | <https://raw.githubusercontent.com/MicrosoftDocs/win32/docs/desktop-src/FileIO/file-attribute-constants.md> | <https://learn.microsoft.com/en-us/windows/win32/fileio/file-attribute-constants> | 2026-12-21 |
| Microsoft, building a cloud file sync engine (placeholders) | <https://raw.githubusercontent.com/MicrosoftDocs/win32/docs/desktop-src/cfApi/build-a-cloud-file-sync-engine.md> | <https://learn.microsoft.com/en-us/windows/win32/cfapi/build-a-cloud-file-sync-engine> | 2026-12-21 |
| Apple, `chflags(2)` and `getiopolicy_np(3)` (dataless files) | <https://raw.githubusercontent.com/apple-oss-distributions/xnu/main/bsd/man/man2/chflags.2>, and `bsd/man/man3/getiopolicy_np.3` | <https://github.com/apple-oss-distributions/xnu> | 2026-12-21 |
| Apple, xnu `vfs_materialize_file` (what materialises a dataless file: a read, a write, a link, a delete, a truncation or a rename) | <https://raw.githubusercontent.com/apple-oss-distributions/xnu/main/bsd/vfs/vfs_syscalls.c> | <https://github.com/apple-oss-distributions/xnu> | 2026-12-22 |
| Microsoft, Cloud Files callbacks (`CF_CALLBACK_TYPE`) and hydration policies | <https://raw.githubusercontent.com/MicrosoftDocs/sdk-api/docs/sdk-api-src/content/cfapi/ne-cfapi-cf_callback_type.md>, and `ne-cfapi-cf_hydration_policy_primary.md` | <https://learn.microsoft.com/en-us/windows/win32/api/cfapi/ne-cfapi-cf_callback_type> | 2026-12-22 |
| CPython, `os.stat` on Windows (`win32_xstat_impl`: `GetFileInformationByName`, else `CreateFileW` with `FILE_READ_ATTRIBUTES`) | <https://raw.githubusercontent.com/python/cpython/3.12/Modules/posixmodule.c> | <https://github.com/python/cpython/blob/3.12/Modules/posixmodule.c> | 2026-12-22 |
| Apple, iCloud Drive folders and files (Optimise Mac Storage) | None found: HTML only | <https://support.apple.com/en-au/guide/mac-help/mchl1a02d711/mac> | 2026-12-21 |
| CodeMirror 6, `lineSeparator` | <https://raw.githubusercontent.com/codemirror/state/main/src/state.ts> | <https://codemirror.net/docs/ref/#state.EditorState^lineSeparator> | 2026-12-21 |
| Obsidian forum, line endings re-saved as LF | <https://forum.obsidian.md/raw/37955> | <https://forum.obsidian.md/t/viewing-a-file-with-different-line-endings-causes-file-to-save-with-new-line-endings/37955> | 2026-12-21 |
| Obsidian forum, links to files whose names start with a dot | <https://forum.obsidian.md/raw/43105> | <https://forum.obsidian.md/t/links-to-files-starting-with-dot-break/43105> | 2026-12-22 |
| git, `gitattributes` | <https://raw.githubusercontent.com/git/git/master/Documentation/gitattributes.adoc> | <https://git-scm.com/docs/gitattributes> | 2026-12-21 |
| GitHub, configuring Git to handle line endings | <https://docs.github.com/api/article/body?pathname=/en/get-started/git-basics/configuring-git-to-handle-line-endings> | <https://docs.github.com/en/get-started/git-basics/configuring-git-to-handle-line-endings> | 2026-12-21 |
| Git for Windows installer (`core.autocrlf` default) | <https://raw.githubusercontent.com/git-for-windows/build-extra/main/installer/install.iss> | <https://gitforwindows.org/> | 2026-12-21 |
| GitHub Actions, workflow syntax (`defaults.run.shell`: bash on Windows is Git for Windows', PowerShell the default) | <https://docs.github.com/api/article/body?pathname=/en/actions/reference/workflows-and-actions/workflow-syntax> | <https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax> | 2026-12-22 |
| pip download (`--platform`, `--python-version`; markers not covered) | <https://raw.githubusercontent.com/pypa/pip/main/docs/html/cli/pip_download.rst> | <https://pip.pypa.io/en/stable/cli/pip_download/> | 2026-12-22 |
| GitHub Actions runner images | <https://raw.githubusercontent.com/actions/runner-images/main/README.md> | <https://github.com/actions/runner-images> | 2026-12-21 |
| GitHub, GitHub-hosted runners and Actions billing | <https://docs.github.com/api/article/body?pathname=/en/actions/reference/runners/github-hosted-runners> | <https://docs.github.com/en/actions/reference/runners/github-hosted-runners> | 2026-12-21 |
| actions/setup-python | <https://raw.githubusercontent.com/actions/setup-python/main/README.md> | <https://github.com/actions/setup-python> | 2026-12-21 |
| Claude Code, setup (native Windows installer) | <https://code.claude.com/docs/en/setup.md> | <https://code.claude.com/docs/en/setup> | 2026-12-21 |
| python-dotenv (existing variables win) | <https://raw.githubusercontent.com/theskumar/python-dotenv/main/README.md> | <https://github.com/theskumar/python-dotenv> | 2026-12-21 |

<a id="tracker-interface-and-csv-export"></a>

## 📤 Tracker interface and CSV export

How other tools show a table in a terminal and write a CSV. OWASP's CSV injection page is under Security, clig.dev under Writing and documentation, and PowerShell's approved verbs under Naming.

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| Alistair Cockburn, Hexagonal architecture (ports and adapters) | Not looked for: the ordinary page was read | <https://alistair.cockburn.us/hexagonal-architecture> | 2026-12-22 |
| Martin Fowler, Contract test | None found: HTML only | <https://martinfowler.com/bliki/ContractTest.html> | 2026-12-25 |
| Spidermon, the number of items and field coverage | <https://raw.githubusercontent.com/scrapinghub/spidermon/master/docs/howto/required-fields-coverage-validation.rst> | <https://spidermon.readthedocs.io/en/latest/howto/required-fields-coverage-validation.html> | 2026-12-25 |
| Martin Fowler, Yagni | Not looked for: the ordinary page was read | <https://martinfowler.com/bliki/Yagni.html> | 2026-12-22 |
| Sandi Metz, The Wrong Abstraction | Not looked for: the ordinary page was read | <https://sandimetz.com/blog/2016/1/20/the-wrong-abstraction> | 2026-12-22 |
| PEP 544, Protocols: structural subtyping | <https://raw.githubusercontent.com/python/peps/main/peps/pep-0544.rst> | <https://peps.python.org/pep-0544/> | 2026-12-22 |
| PyPA, Creating and discovering plugins | <https://packaging.python.org/en/latest/_sources/guides/creating-and-discovering-plugins.rst.txt> | <https://packaging.python.org/en/latest/guides/creating-and-discovering-plugins/> | 2026-12-22 |
| RFC 4180, Common Format and MIME Type for CSV Files | <https://www.rfc-editor.org/rfc/rfc4180.txt> | <https://www.rfc-editor.org/info/rfc4180/> | 2026-12-22 |
| Python, `csv` (the `excel` dialect, `lineterminator`, `newline=''`) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/csv.rst> | <https://docs.python.org/3/library/csv.html> | 2026-12-22 |
| Python, `codecs` (`utf-8-sig` and the BOM) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/codecs.rst> | <https://docs.python.org/3/library/codecs.html> | 2026-12-22 |
| Python, `tempfile.mkstemp` (readable only by its creator) | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/tempfile.rst> | <https://docs.python.org/3/library/tempfile.html> | 2026-12-22 |
| Python, `signal`, note on SIGPIPE | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/signal.rst> | <https://docs.python.org/3/library/signal.html#note-on-sigpipe> | 2026-12-22 |
| Unicode FAQ, UTF-8, UTF-16, UTF-32 and BOM | Not looked for: the ordinary page was read | <https://www.unicode.org/faq/utf_bom.html> | 2026-12-22 |
| Microsoft, Opening CSV UTF-8 files correctly in Excel | Not looked for: the ordinary page was read | <https://support.microsoft.com/en-us/excel/opening-csv-utf-8-files-correctly-in-excel> | 2026-12-22 |
| LibreOffice help, Text Import | Not looked for: the ordinary page was read | <https://help.libreoffice.org/latest/en-US/text/shared/00/00000208.html> | 2026-12-22 |
| Google, Import data sets and spreadsheets | Not looked for: the ordinary page was read. It says nothing about encoding | <https://support.google.com/docs/answer/40608?hl=en> | 2026-12-22 |
| YAML 1.2.2 (printable characters, double-quoted and single-quoted scalars) | <https://raw.githubusercontent.com/yaml/yaml-spec/main/spec/1.2.2/spec.md> | <https://yaml.org/spec/1.2.2/> | 2026-12-22 |
| Scrapy, download time and size limits | <https://raw.githubusercontent.com/scrapy/scrapy/master/docs/topics/settings.rst> | <https://docs.scrapy.org/en/latest/topics/settings.html> | 2026-12-22 |
| Requests, what `timeout` covers | <https://raw.githubusercontent.com/psf/requests/main/docs/user/quickstart.rst> | <https://requests.readthedocs.io/en/latest/user/quickstart/#timeouts> | 2026-12-22 |
| Linux, the longest file name | <https://raw.githubusercontent.com/torvalds/linux/master/include/uapi/linux/limits.h> | <https://github.com/torvalds/linux/blob/master/include/uapi/linux/limits.h> | 2026-12-22 |
| Obsidian help, Properties | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Editing%20and%20formatting/Properties.md> | <https://obsidian.md/help/properties> | 2026-12-23 |
| Obsidian help, Tags | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Editing%20and%20formatting/Tags.md> | <https://obsidian.md/help/tags> | 2026-12-22 |
| Obsidian help, Accepted file formats | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Files%20and%20folders/Accepted%20file%20formats.md> | <https://obsidian.md/help/file-formats> | 2026-12-22 |
| Obsidian help, Settings (inline title, where a deleted file goes) | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/User%20interface/Settings.md> | <https://obsidian.md/help/settings> | 2026-12-23 |
| Obsidian help, Manage notes (renaming updates links) | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Files%20and%20folders/Manage%20notes.md> | <https://obsidian.md/help/manage-notes> | 2026-12-22 |
| Obsidian help, Internal links | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Linking%20notes%20and%20files/Internal%20links.md> | <https://obsidian.md/help/links> | 2026-12-22 |
| Obsidian help, Create a base | <https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Bases/Create%20a%20base.md> | <https://obsidian.md/help/bases/create-base> | 2026-12-22 |
| Obsidian Web Clipper, default template | <https://raw.githubusercontent.com/obsidianmd/obsidian-clipper/main/src/managers/template-manager.ts> | <https://github.com/obsidianmd/obsidian-clipper> | 2026-12-22 |
| Readwise, export to Obsidian | None found: HTML only | <https://docs.readwise.io/highlights/docs/exporting-highlights/obsidian> | 2026-12-22 |
| markdownlint, MD041 | <https://raw.githubusercontent.com/DavidAnson/markdownlint/main/doc/md041.md> | <https://github.com/DavidAnson/markdownlint/blob/main/doc/md041.md> | 2026-12-22 |
| WCAG 2.2, Understanding 2.2.2 Pause, Stop, Hide | None found: HTML only | <https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide> | 2026-12-25 |
| GitHub, option to prevent animated images from playing automatically | None found: HTML only | <https://github.blog/changelog/2022-05-19-option-to-prevent-animated-images-from-playing-automatically/> | 2026-12-25 |
| WCAG 2.2, Understanding 2.4.6 Headings and Labels | None found: HTML only | <https://www.w3.org/WAI/WCAG22/Understanding/headings-and-labels.html> | 2026-12-22 |
| WAI, page structure: headings | None found: HTML only | <https://www.w3.org/WAI/tutorials/page-structure/headings/> | 2026-12-22 |
| PowerShell, Export-Csv (`-NoClobber`, `utf8NoBOM`) | <https://raw.githubusercontent.com/MicrosoftDocs/PowerShell-Docs/main/reference/7.5/Microsoft.PowerShell.Utility/Export-Csv.md> | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/export-csv> | 2026-12-22 |
| Docker, `docker container export` | <https://raw.githubusercontent.com/docker/cli/master/docs/reference/commandline/container_export.md> | <https://docs.docker.com/reference/cli/docker/container/export/> | 2026-12-22 |
| SQLite, command line shell (Export to CSV) | Not looked for: the ordinary page was read | <https://sqlite.org/cli.html> | 2026-12-22 |
| jq 1.8 manual (`@csv`) | <https://raw.githubusercontent.com/jqlang/jq/master/docs/content/manual/v1.8/manual.yml> | <https://jqlang.org/manual/> | 2026-12-22 |
| GitHub CLI, help formatting (`--json`) | <https://raw.githubusercontent.com/cli/cli/trunk/pkg/cmd/root/help_topic.go> | <https://cli.github.com/manual/gh_help_formatting> | 2026-12-22 |
| kubectl reference (output formats) | <https://raw.githubusercontent.com/kubernetes/website/main/content/en/docs/reference/kubectl/_index.md> | <https://kubernetes.io/docs/reference/kubectl/> | 2026-12-22 |

<a id="scheduled-audits"></a>

## ⏰ Scheduled audits

What drifts with no change, and how other projects check it on a timer. Scorecard's checks, the Best Practices passing criteria, Claude Code's best practices and the GitHub secure use reference are listed above.

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| GitHub Actions, events that trigger workflows (`schedule`: delays, dropped jobs, the 60-day rule) | <https://docs.github.com/api/article/body?pathname=/en/actions/reference/workflows-and-actions/events-that-trigger-workflows> | <https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows> | 2026-12-22 |
| GitHub Actions, disabling and enabling a workflow (forks, inactivity) | <https://docs.github.com/api/article/body?pathname=/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows> | <https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows> | 2026-12-22 |
| GitHub Actions, notifications for workflow runs (who a scheduled run notifies) | <https://docs.github.com/api/article/body?pathname=/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs> | <https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs> | 2026-12-22 |
| GitHub, about notifications (default subscriptions) | <https://docs.github.com/api/article/body?pathname=/en/subscriptions-and-notifications/concepts/about-notifications> | <https://docs.github.com/en/subscriptions-and-notifications/concepts/about-notifications> | 2026-12-22 |
| GitHub Actions, workflow syntax (`permissions`) | <https://docs.github.com/api/article/body?pathname=/en/actions/reference/workflows-and-actions/workflow-syntax> | <https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax> | 2026-12-22 |
| GitHub Actions, limits (macOS jobs at once, waits at busy times, queue time) | <https://docs.github.com/api/article/body?pathname=/en/actions/reference/limits> | <https://docs.github.com/en/actions/reference/limits> | 2026-12-23 |
| GitHub Actions, re-running workflows and jobs | <https://docs.github.com/api/article/body?pathname=/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs> | <https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs> | 2026-12-23 |
| GitHub Actions, controlling the concurrency of workflows and jobs (a group that falls back to the run's ID) | <https://docs.github.com/api/article/body?pathname=/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency> | <https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency> | 2026-12-26 |
| GitHub changelog, the end of macOS on Intel processors | None found: HTML only | <https://github.blog/changelog/2025-09-19-github-actions-macos-13-runner-image-is-closing-down/> | 2026-12-26 |
| unordered_dense, workflow that asks again for a machine | <https://raw.githubusercontent.com/martinus/unordered_dense/main/.github/workflows/rerun-unacquired.yml> | <https://github.com/martinus/unordered_dense/blob/main/.github/workflows/rerun-unacquired.yml> | 2026-12-26 |
| GitHub, available rules for rulesets (required status checks) | <https://docs.github.com/api/article/body?pathname=/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets> | <https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets> | 2026-12-23 |
| GitHub, troubleshooting required status checks (which results let a pull request merge) | <https://docs.github.com/api/article/body?pathname=/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks> | <https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks> | 2026-12-23 |
| GitHub REST API, workflow jobs (`conclusion`, `steps`) | <https://docs.github.com/api/article/body?pathname=/en/rest/actions/workflow-jobs> | <https://docs.github.com/en/rest/actions/workflow-jobs> | 2026-12-23 |
| GitHub Actions, billing (free in public repositories) | <https://docs.github.com/api/article/body?pathname=/en/billing/concepts/product-billing/github-actions> | <https://docs.github.com/en/billing/concepts/product-billing/github-actions> | 2026-12-22 |
| GitHub REST API, rules (rulesets) | <https://docs.github.com/api/article/body?pathname=/en/rest/repos/rules> | <https://docs.github.com/en/rest/repos/rules> | 2026-12-22 |
| GitHub REST API, repositories (`security_and_analysis` needs admin) | <https://docs.github.com/api/article/body?pathname=/en/rest/repos/repos> | <https://docs.github.com/en/rest/repos/repos> | 2026-12-22 |
| GitHub REST API, workflows (`disabled_inactivity`) | <https://docs.github.com/api/article/body?pathname=/en/rest/actions/workflows> | <https://docs.github.com/en/rest/actions/workflows> | 2026-12-22 |
| GitHub REST API, workflow runs | <https://docs.github.com/api/article/body?pathname=/en/rest/actions/workflow-runs> | <https://docs.github.com/en/rest/actions/workflow-runs> | 2026-12-22 |
| GitHub REST API, code scanning | <https://docs.github.com/api/article/body?pathname=/en/rest/code-scanning/code-scanning> | <https://docs.github.com/en/rest/code-scanning/code-scanning> | 2026-12-22 |
| GitHub REST API, issues | <https://docs.github.com/api/article/body?pathname=/en/rest/issues/issues> | <https://docs.github.com/en/rest/issues/issues> | 2026-12-22 |
| GitHub REST API, pull requests | <https://docs.github.com/api/article/body?pathname=/en/rest/pulls/pulls> | <https://docs.github.com/en/rest/pulls/pulls> | 2026-12-22 |
| PEP 740, index support for digital attestations | <https://raw.githubusercontent.com/python/peps/main/peps/pep-0740.rst> | <https://peps.python.org/pep-0740/> | 2026-12-22 |
| pip, Flask and Requests, workflows that lock closed threads | <https://raw.githubusercontent.com/pypa/pip/main/.github/workflows/lock-threads.yml>, <https://raw.githubusercontent.com/pallets/flask/main/.github/workflows/lock.yaml>, <https://raw.githubusercontent.com/psf/requests/main/.github/workflows/lock-issues.yml> | <https://github.com/pallets/flask/blob/main/.github/workflows/lock.yaml> | 2026-12-22 |
| pytest, workflow that closes issues waiting for information | <https://raw.githubusercontent.com/pytest-dev/pytest/main/.github/workflows/stale.yml> | <https://github.com/pytest-dev/pytest/blob/main/.github/workflows/stale.yml> | 2026-12-22 |
| GitHub CLI, `gh attestation verify` | None found: HTML only | <https://cli.github.com/manual/gh_attestation_verify> | 2026-12-22 |
| OpenSSF Best Practices, silver and gold criteria (`dependency_monitoring`, `documentation_current`, `security_review`) | <https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/other.md> | <https://www.bestpractices.dev/en/criteria/1> | 2026-12-22 |
| OpenSSF Scorecard, README (its REST API) | <https://raw.githubusercontent.com/ossf/scorecard/main/README.md> | <https://api.scorecard.dev/> | 2026-12-22 |
| SLSA, verifying artifacts | <https://raw.githubusercontent.com/slsa-framework/slsa/main/spec/verifying-artifacts.md> | <https://slsa.dev/spec/v1.0/verifying-artifacts> | 2026-12-22 |
| Software Engineering at Google, chapter 10, documentation (freshness dates) | None found: HTML only | <https://abseil.io/resources/swe-book/html/ch10.html> | 2026-12-22 |
| Software Engineering at Google, chapter 15, deprecation (actionable and relevant warnings, owners) | None found: HTML only | <https://abseil.io/resources/swe-book/html/ch15.html> | 2026-12-22 |
| Software Engineering at Google, chapter 20, static analysis (effective false positives) | None found: HTML only | <https://abseil.io/resources/swe-book/html/ch20.html> | 2026-12-22 |
| Software Engineering at Google, chapter 22, large-scale changes | None found: HTML only | <https://abseil.io/resources/swe-book/html/ch22.html> | 2026-12-22 |
| Google Research, State of Mutation Testing at Google (the abstract only) | None found: HTML only | <https://research.google/pubs/state-of-mutation-testing-at-google/> | 2026-12-22 |
| DORA, 2024 report (the summary page's key findings, not the report) | None found: HTML only | <https://dora.dev/research/2024/dora-report/> | 2026-12-22 |
| GOV.UK, manage existing GOV.UK content | None found: HTML only | <https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/plan-manage-content/manage-existing-govuk-content/> | 2026-12-22 |
| Diátaxis, how to use Diátaxis (small iterations) | <https://diataxis.fr/_sources/how-to-use-diataxis.rst.txt> | <https://diataxis.fr/how-to-use-diataxis/> | 2026-12-22 |
| Renovate, Dependency Dashboard | <https://raw.githubusercontent.com/renovatebot/renovate/main/docs/usage/key-concepts/dashboard.md> | <https://docs.renovatebot.com/key-concepts/dashboard/> | 2026-12-22 |
| Python, release cycle as JSON | <https://peps.python.org/api/release-cycle.json> | <https://devguide.python.org/versions/> | 2026-12-22 |
| npm registry API (`dist-tags` and `time`) | <https://raw.githubusercontent.com/npm/registry/main/docs/REGISTRY-API.md> | <https://github.com/npm/registry> | 2026-12-22 |
| Fedora package API (mdapi), which can list a build still in testing | Not looked for: the JSON was read | <https://mdapi.fedoraproject.org/> | 2026-12-22 |
| Claude Code, model configuration (what each alias gives) | <https://code.claude.com/docs/en/model-config.md> | <https://code.claude.com/docs/en/model-config> | 2026-12-22 |
| Anthropic, model deprecations | <https://platform.claude.com/docs/en/about-claude/model-deprecations.md> | <https://platform.claude.com/docs/en/about-claude/model-deprecations> | 2026-12-22 |
| Trivy action, inputs | <https://raw.githubusercontent.com/aquasecurity/trivy-action/master/README.md> | <https://github.com/aquasecurity/trivy-action> | 2026-12-22 |
| release-please, `Release-As` | <https://raw.githubusercontent.com/googleapis/release-please/main/README.md> | <https://github.com/googleapis/release-please> | 2026-12-22 |
| release-please, several changes in one pull request | <https://raw.githubusercontent.com/googleapis/release-please/main/README.md> | <https://github.com/googleapis/release-please#how-can-i-fix-release-notes> | 2026-12-25 |
| release-please, `last-release-sha` | <https://raw.githubusercontent.com/googleapis/release-please/main/docs/manifest-releaser.md> | <https://github.com/googleapis/release-please/blob/main/docs/manifest-releaser.md> | 2026-12-24 |
| Python, `urllib.robotparser` | <https://raw.githubusercontent.com/python/cpython/main/Doc/library/urllib.robotparser.rst> | <https://docs.python.org/3/library/urllib.robotparser.html> | 2026-12-22 |
| mutmut, README | <https://raw.githubusercontent.com/boxed/mutmut/main/README.rst> | <https://github.com/boxed/mutmut> | 2026-12-22 |
| vulture, README | <https://raw.githubusercontent.com/jendrikseipp/vulture/main/README.md> | <https://github.com/jendrikseipp/vulture> | 2026-12-22 |
| lychee, README | <https://raw.githubusercontent.com/lycheeverse/lychee/master/README.md> | <https://github.com/lycheeverse/lychee> | 2026-12-22 |
| pip, CI workflow (weekly run) | <https://raw.githubusercontent.com/pypa/pip/main/.github/workflows/ci.yml> | <https://github.com/pypa/pip/blob/main/.github/workflows/ci.yml> | 2026-12-22 |
| pytest, link check workflow | <https://raw.githubusercontent.com/pytest-dev/pytest/main/.github/workflows/doc-check-links.yml> | <https://github.com/pytest-dev/pytest/blob/main/.github/workflows/doc-check-links.yml> | 2026-12-22 |
| urllib3, Scorecard workflow | <https://raw.githubusercontent.com/urllib3/urllib3/main/.github/workflows/scorecards.yml> | <https://github.com/urllib3/urllib3/blob/main/.github/workflows/scorecards.yml> | 2026-12-22 |
| pipx, tests workflow (daily run) | <https://raw.githubusercontent.com/pypa/pipx/main/.github/workflows/tests.yml> | <https://github.com/pypa/pipx/blob/main/.github/workflows/tests.yml> | 2026-12-22 |

<a id="reference-lists"></a>

## 📇 Reference lists

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| Stack Overflow, Developer Survey 2025, technology (the tools in `data/tools.toml`) | None found: HTML only | <https://survey.stackoverflow.co/2025/technology> | 2026-12-22 |
| O*NET 31.1 Database, software skills (the same) | <https://www.onetcenter.org/dl_files/database/db_31_1_csv/software_skills.csv> | <https://www.onetcenter.org/database.html> | 2026-12-22 |
| Unicode CLDR 48, how each language writes a number: `decimal` and `group` (the lists in `verify_claims.py`) | <https://raw.githubusercontent.com/unicode-org/cldr-json/48.0.0/cldr-json/cldr-numbers-full/main/de/numbers.json>, and the same file in each language's folder | <https://github.com/unicode-org/cldr-json> | 2026-12-23 |
| O*NET, content licence | None found: HTML only | <https://www.onetcenter.org/license_db.html> | 2026-12-22 |

<a id="job-sources"></a>

## 📡 Job sources

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| We Work Remotely, RSS feed: anyone can use it, with a link back | None found: HTML only. It answers 403 to some automated readers | <https://weworkremotely.com/remote-job-rss-feed> | 2026-12-22 |
| Lever, postings API: what each field of a posting holds | Not looked for: the ordinary page was read | <https://github.com/lever/postings-api/blob/master/README.md> | 2026-12-26 |
| Ashby, job postings API: the words of `workplaceType` (OnSite, Remote, Hybrid) | Not looked for: the ordinary page was read | <https://developers.ashbyhq.com/docs/public-job-posting-api> | 2026-12-26 |
| SmartRecruiters, the objects and endpoints of its Posting API | <https://developers.smartrecruiters.com/docs/objects.md>, and `endpoints.md` in the same folder | <https://developers.smartrecruiters.com/docs/objects> | 2026-12-26 |
| HiBob, salaries: the words for a pay period | <https://apidocs.hibob.com/reference/post_people-id-salaries.md> | <https://apidocs.hibob.com/reference/post_people-id-salaries> | 2026-12-26 |
| Teamtailor, job boards: the four words for a remote status | Not looked for: the ordinary page was read | <https://partner.teamtailor.com/job_boards> | 2026-12-26 |

<a id="cover-letters"></a>

## 💌 Cover letters

Some of the sources for the shape of the letter and the CV. The table in [Where the letter's shape comes from](drafting.md#where-the-letters-shape-comes-from) links the others.

| Source | Readable form | Ordinary page | Read |
|---|---|---|---|
| The Careers Group, University of London, cover letters guide (2020, on UCL's site): no flattery, and specific enough to fail the competitor test | None found: PDF only. It answers 403 to a request with no user agent | <https://www.ucl.ac.uk/study/sites/study/files/cover_letters_and_personal_statements.pdf> | 2026-12-22 |
| The Careers Group, effective cover letters (2019, on UCL's site): the same advice in other words | None found: PDF only | <https://www.ucl.ac.uk/study/sites/study/files/effective_cover_letters_ucg_2019.pdf> | 2026-12-22 |
| Prospects, cover letters: use the advert's keywords, and do not draw attention to weaknesses | None found: HTML only | <https://www.prospects.ac.uk/careers-advice/cvs-and-cover-letters/cover-letters/> | 2026-12-23 |
| Prospects, how to write a CV: do not exaggerate, as claims are tested at interview. No longer than two A4 pages, and a concise profile | None found: HTML only | <https://www.prospects.ac.uk/careers-advice/cvs-and-cover-letters/how-to-write-a-cv> | 2026-12-23 |
| National Careers Service, CV sections: two pages or fewer, and a profile of a few short lines | None found: HTML only | <https://nationalcareers.service.gov.uk/careers-advice/cv-sections> | 2026-12-23 |
| Digital Trade blog, GOV.UK, what a good job application looks like: be clear about your own part in a team's work | None found: HTML only | <https://digitaltrade.blog.gov.uk/2020/07/15/getting-hired-in-the-digital-data-and-technology-team-what-does-a-good-job-application-look-like/> | 2026-12-23 |
| Government of Canada, Job Bank, how to write a good resume: "Don't include a picture of yourself" | None found: HTML only | <https://www.jobbank.gc.ca/findajob/resources/write-good-resume> | 2026-12-24 |
| United States EEOC, prohibited employment policies and practices: "employers should not ask for a photograph of an applicant" | None found: HTML only | <https://www.eeoc.gov/prohibited-employment-policiespractices> | 2026-12-24 |
| University of St Andrews, cover letters: support claims with evidence and outcomes | None found: HTML only | <https://www.st-andrews.ac.uk/careers/how-to-apply/cover-letters/> | 2026-12-22 |
| University of Pennsylvania, cover letter writing guide: describe your experience in the employer's language | None found: HTML only | <https://careerservices.upenn.edu/cover-letter-writing-guide/> | 2026-12-22 |
| University of North Carolina, flow: ideas connected at the sentence level, and what is known before what is new | None found: HTML only. It answers some automated readers with an empty page | <https://writingcenter.unc.edu/tips-and-tools/flow/> | 2026-12-23 |
| Gopen and Swan, The Science of Scientific Writing (1990, on the University of Michigan's site): start a sentence with what links back | None found: PDF only | <https://prod.lsa.umich.edu/content/dam/sweetland-assets/sweetland-documents/Graduates/DWG/The-Science-of-Scientific-Writing.pdf> | 2026-12-23 |
| MIT, guidelines for technical writing: vary sentence patterns and length, and space out key ideas | None found: HTML only | <https://web.mit.edu/21w732/www/Handouts/guideline-tech-write.htm> | 2026-12-23 |
| Wikipedia, signs of AI writing (CC BY-SA): observations, not rules | <https://en.wikipedia.org/w/index.php?title=Wikipedia:Signs_of_AI_writing&action=raw> | <https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing> | 2026-12-23 |
| Reinhart and others, Do LLMs write like humans? (2025): models write in a dense, noun-heavy style | <https://arxiv.org/html/2410.16107v2> | <https://pnas.org/doi/10.1073/pnas.2422455122>, not read | 2026-12-23 |
| Amy Gallo, How to Write a Cover Letter, Harvard Business Review, on the University of Virginia's site: start with why you want the job | None found: HTML only | <https://economics.virginia.edu/node/1791> | 2026-12-23 |
| Lily Zhang, The Muse (2020): do not point out the experience you lack | None found: HTML only. It answers 403 to some automated readers | <https://www.themuse.com/advice/dear-job-seekers-stop-apologizing-for-the-experience-you-dont-have> | 2026-12-23 |
| Adam Grant, how to acknowledge your weaknesses: the case for naming a gap | None found: HTML only | <https://adamgrant.substack.com/p/in-a-job-interview-this-is-how-to> | 2026-12-23 |

<a id="not-yet-found-in-a-readable-form"></a>

## 🔎 Not yet found in a readable form

| Source | Where it was looked for |
|---|---|
| Material Design 3 (m3.material.io) | Renders only in JavaScript. Android's pages stand in |
| Microsoft, which app data belongs in `%APPDATA%` and which in `%LOCALAPPDATA%` for an unpackaged program | Microsoft Learn and the MicrosoftDocs repositories: only the packaged-app page was found. The folders in `files.app_dir` rest on the known-folder descriptions |
| Apple, notifications from `osascript` and any permission they need | Apple's scripting guide mentions only scripts and Script Editor |
| Microsoft, Edge's `--print-to-pdf` and `--no-pdf-header-footer` | Microsoft Learn, MicrosoftDocs/edge-developer and Edge-Enterprise: no page documents them |
| Microsoft, Windows Terminal turning on virtual-terminal processing by itself | Only a user's post in microsoft/terminal discussion 14802 |
| Google Sheets, how it reads a UTF-8 CSV and whether a byte order mark matters | Google's import help (`support.google.com/docs/answer/40608`) says nothing about encoding. Open an export there to check. If the mark shows as a character, say so in [Export your roles to a spreadsheet](../look-back.md#export-your-roles-to-a-spreadsheet) |
| LibreOffice, how its Text Import treats a byte order mark | Its Text Import help page names the character set only. Check it in the same way |
| Microsoft Excel, how it reads a UTF-8 CSV with a byte order mark | Microsoft's page says that it opens normally. Nobody has checked it in Excel for this project |
| Obsidian, what an open tab does when its file is renamed | No page was found. Check it by hand in Obsidian |
