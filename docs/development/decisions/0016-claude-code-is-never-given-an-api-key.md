<!-- Diátaxis: explanation -->
# 0016. Claude Code is never given an API key

## Status

Accepted, 2026-12-22

The owner chose this rule on 2026-12-22, in the words "Go with A", after an independent review of a first version.

It supersedes the statements in [decision 0011](0011-claude-code-carries-only-what-rolecrawl-sends.md) and [decision 0012](0012-linux-macos-and-windows.md) that the key reaches every `claude -p`.

## Context

rolecrawl reaches Claude through one of two backends, chosen by `claude_backend`. On `claude-code` it runs `claude -p`, on your Claude plan or on `CLAUDE_CODE_OAUTH_TOKEN`. On `api` it uses the `anthropic` package with `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN`.

[Decision 0012, section 4](0012-linux-macos-and-windows.md) had every command read the key file, `env` in the settings folder. Before that, only the systemd services loaded it. So a key saved there now reached every command, and through `llm.CC_ENV`, every `claude -p`.

Claude Code uses such a key ahead of your plan. Its authentication precedence puts cloud providers first, `ANTHROPIC_AUTH_TOKEN` second and `ANTHROPIC_API_KEY` third. `CLAUDE_CODE_OAUTH_TOKEN` is fifth, and the `/login` subscription is seventh. Of the key it says: "In non-interactive mode (`-p`), the key is always used when present" ([authentication](https://code.claude.com/docs/en/authentication.md#authentication-precedence)). So someone who saved a key before switching backends was billed on the API account at once, with no message.

The owner asked whether a key should switch the backend. It was agreed that the setting stays the only switch, and that Claude Code is not given the saved key.

### The first version, and why it failed

The first version withheld a key only when its value equalled the one in the key file. A key exported with any other value was passed on, as a deliberate choice. An independent review found four ways the file's key still reached Claude Code:

1. **A watcher started before the file changed.** It keeps the key it loaded. After the file changes, or the line goes, its commands inherit a value that no longer matches.
2. **A key file rolecrawl cannot read.** The comparison found nothing to withhold, though systemd may have loaded the key from it.
3. **Lines the two parsers read differently.** systemd's `EnvironmentFile=` joins quotes in the middle of a value, takes backslash escapes and continues lines. rolecrawl's reader does none of these, so the values differ.
4. **Another settings folder.** The unit names the key file chosen when it was installed. The process may resolve a different folder, with no key file in it.

Each was an edge case, but each billed the API without a word. A rule that depends on where a value came from could not be made safe.

## Decision

We will never pass `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` to Claude Code, whatever set them (`llm.API_CREDENTIALS`, `llm.claude_env`). `CLAUDE_CODE_OAUTH_TOKEN` is always passed. `llm.ENV` keeps both, so the `api` backend and every other program get them as before.

While either is set, we will also leave out `ANTHROPIC_BASE_URL` and `ANTHROPIC_CUSTOM_HEADERS` (`llm.GATEWAY`). With only the address left, "Requests still route through the gateway, but a saved claude.ai login remains the active credential" ([LLM gateway](https://code.claude.com/docs/en/llm-gateway.md)). So the subscription sign-in would go to an address meant for the withheld token. With no token set, both are passed as they are.

When either credential is set on `claude-code`, `./rolecrawl init` says so in one line. The "Claude is signed out" stop adds the same line:

> You have an API key or token set, which Claude Code is not given. To use it with the Anthropic API, set claude_backend = "api" in config.toml.

`init`'s check on the `api` backend accepts either credential, as `llm.client` does.

### What this does not cover

- **A cloud provider in your environment.** `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX` or `CLAUDE_CODE_USE_FOUNDRY`, with their credentials, are passed on. Claude Code ranks them first. Withholding them was outside what the owner decided, and is put to them separately.
- **A cloud provider that authenticates through `ANTHROPIC_AUTH_TOKEN`.** If such a setup exists, the token is withheld while the provider settings pass, so it would stop working. Nobody has confirmed that Claude Code uses the token that way, and it is untested.
- **Managed settings.** They apply whatever rolecrawl passes, an `apiKeyHelper` there included.
- **User settings** are already excluded. `--setting-sources project`, with an empty working folder, keeps out any `apiKeyHelper` or `env` block in `~/.claude/settings.json` ([decision 0011](0011-claude-code-carries-only-what-rolecrawl-sends.md)).

## Consequences

- A key saved before switching backends costs nothing on the API.
- This is a breaking change in 5.0.0. Someone who ran Claude Code on an API key, with no Claude login, sees runs that worked stop with "Claude is signed out". They switch to the `api` backend, or sign in to Claude Code to use their plan. The commit's footer and the upgrade notes in [operations.md](../../operations.md#upgrade) say so.
- Someone who ran Claude Code through a gateway token loses that route. The `api` backend is supported against Anthropic's own API. Against a gateway it is untested: the key file ignores `ANTHROPIC_BASE_URL`, and rolecrawl's requests use beta features a gateway may refuse.
- A key in a container's `.env` is unused on the `claude-code` backend. It is named only by the signed-out stop, or by `init` if run there.
- Docs changed: the reference's key file section and environment variables, the operations guide, the deployment guide, SECURITY.md, the threat model and how-it-works.
