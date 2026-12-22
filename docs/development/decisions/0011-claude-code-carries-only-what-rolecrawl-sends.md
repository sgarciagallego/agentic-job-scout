<!-- Diátaxis: explanation -->
# 0011. Claude Code carries only what rolecrawl sends

## Status

Accepted, 2026-12-21

## Context

On the `claude-code` backend, `llm._claude_code` starts `claude -p` for every review, research step, letter, CV and coverage reading. [Decision 0010](0010-remaining-threats.md) split deep research so that the step with web search and fetch gets nothing personal. But the `claude` command adds context of its own to every request, whatever rolecrawl sends.

Claude Code's documentation says so plainly. Print mode "discovers and loads them as an interactive session would, including anything configured in the working directory or `~/.claude`" ([headless](https://code.claude.com/docs/en/headless.md#start-faster-with-bare-mode)). Replacing the system prompt does not stop it. CLAUDE.md content arrives as system reminders, which Claude Code "sends them in the conversation, not in the system prompt, so most reach Claude whether you use the `claude_code` preset or pass your own string as `systemPrompt`" ([modifying system prompts](https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts.md#context-claude-code-adds-outside-the-system-prompt)).

So a review that rolecrawl believes carries an advert could also carry your own instructions to Claude and Claude's notes about you. On the owner's machine, those notes cover a home server and job applications. On the web step, they sit beside tools that fetch pages. A scheduled run also starts in your home folder (`WorkingDirectory=%h` in `rolecrawl.service`), and a run you type starts wherever you are.

### What Claude Code adds, and what turns each off

Every source below was read on 2026-12-21, for Claude Code 2.1.353, the version the container pins.

| Context | What loads it, from where | What turns it off | Source |
|---|---|---|---|
| Your CLAUDE.md | `~/.claude/CLAUDE.md`, at user level | `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`, and `--setting-sources` without `user` | env-vars: "Set to `1` to prevent loading any CLAUDE.md memory files into context, including user, project, and auto memory files". Agent SDK features, `user` source: "User `settings.json`; user CLAUDE.md and `~/.claude/rules/*.md`; user skills, commands, and subagents" |
| A project's CLAUDE.md | The working folder and every folder above it | The same variable, and an empty working folder | memory: "CLAUDE.md and CLAUDE.local.md files in the directory hierarchy above the working directory are loaded at launch." |
| AGENTS.md and `.claude/rules/` | The working folder and every folder above it, and `~/.claude/rules/` | `instructionFiles` set to `managed-only` for the built-in plugin, under both its IDs (`cc-plugin-agents-md@builtin` and the earlier `agents-md@builtin`), passed in `--settings` | memory: "every `AGENTS.md` and `.claude/AGENTS.md` in your working directory and the directories above it". For `managed-only`: "Your project, local, and user `CLAUDE.md` files, your `.claude/rules/` files, and every `AGENTS.md` are excluded." It is read from "a `--settings` file" |
| Auto memory | `~/.claude/projects/<project>/memory/`, named from the working folder | `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` | env-vars: "When disabled, Claude does not create or load auto memory files" |
| User settings: hooks, plugins, output style, permissions, `env` | `~/.claude/settings.json` | `--setting-sources project`, with an empty working folder so the project source holds nothing | CLI reference: "Comma-separated list of setting sources to load (`user`, `project`, `local`)". Agent SDK features: "Project `settings.json` loads from `<cwd>/.claude/` with no parent-directory fallback." |
| Project hooks and settings, such as this repository's Stop hook | `.claude/settings.json` in the working folder | An empty working folder, and `disableAllHooks` in `--settings` | headless: "If you omit `--bare`, `claude -p` runs the hooks in a project's `.claude/settings.json` and connects the MCP servers in its `.mcp.json`, even in a folder you've never trusted." hooks: "pass `--settings '{"disableAllHooks": true}'`, which takes precedence over project and local settings" |
| MCP servers | `.mcp.json`, `~/.claude.json`, plugins | `--strict-mcp-config`, already passed | CLI reference: "Skip the MCP servers configured in places such as `.mcp.json`, `~/.claude.json`, or a plugin" |
| claude.ai connectors | Your claude.ai account, on a subscription login | `--strict-mcp-config`, and `disableClaudeAiConnectors` in `--settings` | Agent SDK features: "Loaded when the session authenticates with your claude.ai login." To turn them off: "Set `strictMcpConfig: true`, `disableClaudeAiConnectors: true` in settings" |
| Skills and commands, the skills synced from claude.ai included | `~/.claude/skills/`, the project's `.claude/skills/`, plugins, your claude.ai account | `--disable-slash-commands`, and `--setting-sources` without `user` | CLI reference: "Disable all skills and commands for this session". Skills: synced skills are skipped in "one you start with a `--setting-sources` list that omits `user`" |
| Plugins named in the environment | `CLAUDE_CODE_PLUGIN_DIRS` | Left out of the environment rolecrawl gives `claude` | env-vars: "Plugin directories to load for the session" |
| Files named with `@` in the prompt, such as `@~/.config/rolecrawl/env` written into an advert | Claude Code itself, while it builds the request | `CLAUDE_CODE_DISABLE_ATTACHMENTS=1` | hooks: "files you reference with `@` in your prompt are added without any tool call. Claude Code inserts their contents while building the prompt". env-vars: "File mentions with `@` syntax are sent as plain text instead of being expanded into file content" |
| Skill folders loaded as plugins (`<name>@skills-dir`), and the mods they carry | `~/.claude/skills/`, or the project's `.claude/skills/` | `--setting-sources` without `user`, an empty working folder, and `disableAllHooks`. The documentation does not say whether `disableAllHooks` stops a mod's own code, so the owner's check looks | skills: a skill folder with a plugin manifest loads as "a plugin named `<name>@skills-dir` with its own agents, hooks, and MCP servers". settings reference, `disableAllHooks` in other settings files: "the mods you installed stop" |
| Git status snapshot | The working folder's repository | `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS=1`, and a folder outside any repository | env-vars: "remove built-in commit and PR workflow instructions and the git status snapshot from Claude's context" |
| The working folder's path, platform, shell and OS version | Claude Code itself | Nothing documented. The path is now a random name in the system's temporary folder | modifying system prompts: "environment details such as the working directory, platform, shell, and OS version don't affect the system prompt cache, because Claude Code delivers them in the conversation" |
| Your account's email address, in a block tagged `userEmail` | Claude Code itself, from your claude.ai sign-in | Nothing documented. The `api` backend sends no such block | No page describes this block. The errors page lists a refusal for a call that "holds or reads the account's email address". `IS_DEMO` "hides your email and organization name from the header and `/status` output", which is the screen, not the request. Seen in the real calls below |
| Managed settings, managed CLAUDE.md and server-managed settings | Your organisation, or files an administrator installs | Nothing a user can set | Agent SDK features: "Endpoint-managed policy ... loads from the host", and server-managed settings "you can't disable them from the SDK" |

### Choices ruled out

- **`--bare`** turns most of this off, but "Claude Code doesn't use your claude.ai login, your Console login, or the `CLAUDE_CODE_OAUTH_TOKEN` variable" ([headless](https://code.claude.com/docs/en/headless.md#start-faster-with-bare-mode)). It would sign out both the desktop login and the server's token.
- **`CLAUDE_CONFIG_DIR`** moves the credentials too: "Claude Code keeps the `.credentials.json` file under that directory instead" ([authentication](https://code.claude.com/docs/en/authentication.md#credential-management)). It would sign out the desktop login.
- **`--safe-mode`** turns off much the same, and keeps sign-in working. But its page offers it "to troubleshoot a broken configuration" ([CLI reference](https://code.claude.com/docs/en/cli-reference.md)), and its help ends its list with "and more". The chosen flags each name what they turn off.
- **A folder under `~/.cache/rolecrawl/`** would put your home folder above the working folder. Claude Code reads instruction files from every folder above it.
- **`--setting-sources` with an empty list** is documented for the Agent SDK, not for the command line. `project` with an empty folder has the same effect in the documented form.

### Sign-in and prompts

- Sign-in is unchanged. "On Linux, credentials are stored in `~/.claude/.credentials.json`" ([authentication](https://code.claude.com/docs/en/authentication.md#credential-management)), and `CLAUDE_CODE_OAUTH_TOKEN` is an environment variable. Neither is a settings source, and neither moves.
- There is no trust prompt to hang on. "Claude Code shows the trust dialog in interactive terminal sessions, but not in `claude -p` or SDK sessions" ([permissions](https://code.claude.com/docs/en/permissions.md#project-allow-rules-and-workspace-trust)).

## Decision

We will start every `claude -p` from `llm._claude_code` with only what rolecrawl sends. That covers `verdict`, `research` and `writing`, and any later call through `_claude_code`.

- **The working folder** is a new, empty folder for each call, made with `tempfile.mkdtemp` in the system's temporary folder. Python makes it "readable, writable, and searchable only by the creating user ID" ([tempfile](https://docs.python.org/3/library/tempfile.html#tempfile.mkdtemp)). It is removed when the call ends, a timeout included. It is never the project folder, the vault or your home folder.
- **The environment** is `llm.CC_ENV`: `llm.ENV`, with `ROLECRAWL_HEADLESS=1` kept, plus `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`, `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`, `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS=1` and `CLAUDE_CODE_DISABLE_ATTACHMENTS=1`. `CLAUDE_CODE_PLUGIN_DIRS` is left out. `llm.ENV` itself is unchanged, as the prose check uses it too.
- **The flags** in `llm.CC_COMMON` gain `--setting-sources project`, `--disable-slash-commands` and `--settings`. The settings turn off hooks and claude.ai connectors, and load no instruction files but managed ones (`llm.CC_SETTINGS`).
- **The tools** stay as they were: none for `verdict` and `writing`, and web search and fetch for `research`, with the blocked sites denied.
- **`ROLECRAWL_HEADLESS`** stays. Project hooks no longer load in these calls, so it becomes a second guard behind the first.

It was checked against the [prompts](../checklists/prompts.md), [personal data](../checklists/personal-data.md) and [documentation](../checklists/documentation.md) checklists. No setting, prompt, schema or dependency changes.

## Consequences

- A review, research step or draft sends Claude the rules, the advert and what rolecrawl adds, and no instructions or notes of your own. Claude Code still adds its own system prompt, tool descriptions and environment details.
- On a claude.ai sign-in, Claude Code still adds your account's email address to every call. That includes research, which can read the web. No documented switch removes it without signing you out. The `api` backend sends only the request `llm.py` builds, so no account block.
- Your Claude Code setup no longer shapes these calls. A hook, output style, skill or plugin you rely on elsewhere has no effect on them. That is the point.
- A credential kept in Claude Code's user settings stops working for rolecrawl: an `apiKeyHelper`, or `CLAUDE_CODE_OAUTH_TOKEN` in the settings' `env` block. The authentication page names user settings as a place that "can set it". Keep the token in the environment, as [deployment](../../deployment.md#claude-on-a-server) already says. A provider such as Amazon Bedrock set in that `env` block stops working too.
- Managed settings, a managed CLAUDE.md and server-managed settings still apply. They come from an organisation, so a personal plan has none.
- On a server, nothing changes for the token route. The container already starts in its own home, and now each call starts in an empty folder in `/tmp` instead.
- Claude Code could have recorded each new folder in `~/.claude.json`, which holds "per-project state such as trust decisions" ([settings](https://code.claude.com/docs/en/settings.md)). The real calls below show it did not.
- If `TMPDIR` points inside your home folder, the working folder is there too. The variables and the `managed-only` setting still keep instruction files out.
- Turning off `@` expansion also drops the skill list and the notes about files changed on disk. These calls use neither.
- The tests cannot call Claude. The real calls below were run by the owner's assistant. The golden run is still owed before merging.

## Checked with real calls on 2026-12-21

The owner's assistant made five small calls on the desktop, with Claude Haiku and Claude Code 2.1.353, on this branch.

| Call | What was seen |
|---|---|
| The old way, from a scratch folder | The answer quoted a line found only in the user-level `~/.claude/CLAUDE.md`. Markers planted in the scratch folder's CLAUDE.md and AGENTS.md did not appear in two tries |
| A verdict through the new path | No planted marker and nothing from the user-level file. No sign-in error, a normal answer |
| Research through the new path | The same. The working folder Claude saw was `/tmp/rolecrawl-claude-<random>`, outside any git repository |
| A follow-up through the new path, asked yes or no without values | An email address is present, in a block tagged `userEmail`. No person's name, organisation, plan, home path or file text |

What this shows:

- User-level instructions reached a call before this change, and do not now.
- Every flag and settings key was accepted by Claude Code 2.1.353. No call stopped with an unknown option.
- Print mode recorded no temporary folder in `~/.claude.json`, and none under `~/.claude/projects/`.
- No `rolecrawl-claude-*` folder was left in `/tmp`.
- The account's email address still reaches every call on a claude.ai sign-in.

What it does not show:

- Whether a project's CLAUDE.md or AGENTS.md loaded the old way. The model may have declined to quote them, or a folder under `/tmp` may not load them. Project-level loading is not shown either way.
- Whether the server's token route adds the email address too. The skills page describes "a session with only `CLAUDE_CODE_OAUTH_TOKEN` and no account in `~/.claude.json`", so it may differ. Nobody has checked.

**Decided by the owner on 2026-12-21.** The account's email address still being sent on a claude.ai sign-in is accepted for now as a documented limit. One small call on the server will show whether the token route sends it too, once the server runs this change.
