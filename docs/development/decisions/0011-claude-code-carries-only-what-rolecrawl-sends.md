<!-- Diátaxis: explanation -->
# 0011. Claude Code carries only what rolecrawl sends

## 🚦 Status

Accepted, 2026-12-21. [0049](0049-any-ai-can-do-the-work.md) widens it to every AI.

## 🧩 Context

On the `claude-code` backend, rolecrawl starts `claude -p` for each review, research step, letter, CV and coverage reading. Claude Code adds context of its own to every such request. Print mode "discovers and loads them as an interactive session would, including anything configured in the working directory or `~/.claude`" ([headless](https://code.claude.com/docs/en/headless.md)). Replacing the system prompt does not stop it.

So a review could also carry the user's own instructions and Claude's notes about them. In the web step of research, they would sit beside tools that fetch pages. A scheduled run also starts in the home folder, so files there could be read as instructions.

## 🎯 Decision

We will start every `claude -p` with only what rolecrawl sends. Each call runs in a new, empty folder that only the user can open. It is in the system's temporary folder, and is removed when the call ends. The call has no tools, except web search and fetch for research.

`llm.claude_env` and `llm.CC_COMMON` turn off the rest. Claude Code documents each switch in the page given:

| What Claude Code would add | What turns it off | Page |
|---|---|---|
| Your `CLAUDE.md`, and a project's | `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` | [Environment variables](https://code.claude.com/docs/en/env-vars.md) |
| Its notes about you (auto memory) | `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` | The same |
| Git status, and its Git instructions | `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS=1` | The same |
| A file named with `@` in an advert | `CLAUDE_CODE_DISABLE_ATTACHMENTS=1` | The same |
| Plugins named in the environment | `CLAUDE_CODE_PLUGIN_DIRS` is left out | The same |
| `AGENTS.md` and `.claude/rules/` | `instructionFiles` is `managed-only`, in `--settings` | [Memory](https://code.claude.com/docs/en/memory.md) |
| Your settings, with their hooks, plugins and `env` | `--setting-sources project`, with an empty folder | [CLI reference](https://code.claude.com/docs/en/cli-reference.md) |
| Hooks | `disableAllHooks`, in `--settings` | [Hooks](https://code.claude.com/docs/en/hooks.md) |
| MCP servers | `--strict-mcp-config` | [CLI reference](https://code.claude.com/docs/en/cli-reference.md) |
| Connectors from claude.ai | `disableClaudeAiConnectors`, in `--settings` | [Agent SDK features](https://code.claude.com/docs/en/agent-sdk/claude-code-features.md) |
| Skills and commands | `--disable-slash-commands` | [CLI reference](https://code.claude.com/docs/en/cli-reference.md) |

Signing in works as before. API keys are left out too, as [decision 0016](0016-claude-code-is-never-given-an-api-key.md) says. `ROLECRAWL_HEADLESS` stays as a second guard against this project's own hooks. There is no trust prompt for a call to hang on, because print mode shows none.

We rejected:

- **`--bare`.** It turns most of this off, but it also signs out the login and `CLAUDE_CODE_OAUTH_TOKEN`.
- **`CLAUDE_CONFIG_DIR`.** The credentials move with it, so it signs out the login.
- **`--safe-mode`.** It is meant for troubleshooting, and its list is open-ended. Each switch above names what it turns off.
- **A working folder in `~/.cache`.** The home folder would be above it, and Claude Code reads instructions from every folder above.
- **An empty `--setting-sources`.** That is documented for the Agent SDK, not for the command line.

## 📈 Consequences

- The user's Claude Code setup has no effect on these calls. A hook, a style, a skill or a plugin they use elsewhere does nothing here.
- A credential kept in Claude Code's user settings is not read. It must be in the environment.
- Some things still reach Claude, and no documented switch stops them. They are Claude Code's own system prompt, some details of the system, and the account's email address on a claude.ai sign-in. The `api` backend sends no such block.
- Whether a call on `CLAUDE_CODE_OAUTH_TOKEN` alone sends the email address is not known.
- Managed settings from an organisation still apply.
- Turning off `@` also drops the list of skills and the notes about changed files. These calls use neither.
- Claude Code 2.1.353 accepts every switch. A call then carries nothing from the user's instructions, and leaves no folder recorded in `~/.claude.json`. Whether a project's `CLAUDE.md` or `AGENTS.md` would load without the switches is not known.
- The switches must be checked again when the pinned version of Claude Code moves.
