<!-- Diátaxis: explanation -->
# 0016. Claude Code is never given an API key

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

rolecrawl reaches Claude through the backend that `claude_backend` names. `claude-code` runs `claude -p` on the user's plan. `api` uses an API key, and is billed for each call.

Claude Code uses an API key ahead of a plan. In print mode, "the key is always used when present" ([authentication](https://code.claude.com/docs/en/authentication.md#authentication-precedence)). A token in `ANTHROPIC_AUTH_TOKEN` comes before the key. `CLAUDE_CODE_OAUTH_TOKEN` is fifth in that order, and the login is seventh.

Every command reads the key file ([decision 0012](0012-linux-macos-and-windows.md)). So a key saved for the `api` backend also reached Claude Code. The API account was then billed, with no message, while the settings said to use the plan.

## 🎯 Decision

We will never pass `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` to Claude Code, whatever set them. `claude_backend` is the only switch, so what rolecrawl spends follows the setting. This replaces what decision 0012 and [decision 0011](0011-claude-code-carries-only-what-rolecrawl-sends.md) assumed about the key.

- **`CLAUDE_CODE_OAUTH_TOKEN` is always passed,** because it uses the plan.
- **While a key or token is set, the gateway's address and headers are left out too.** Without its token, a gateway would receive the user's subscription sign-in.
- **`init` says when a key is set but not used.** So does the message that Claude is signed out.

[Reference](../../reference.md#the-key-file) describes the key file.

We rejected:

- **Withholding a key only when it matches the key file.** A rule that depends on where a value came from could not be made safe. Four cases let the key through:
  - a watcher that started before the file changed
  - a file that rolecrawl cannot read
  - a line that systemd reads in another way
  - a service that uses another settings folder
- **Letting a key switch the backend.** Money would then follow whatever happens to be in the environment.

## 📈 Consequences

- A key saved for the `api` backend costs nothing while `claude-code` is set.
- Someone who ran Claude Code on a key or a gateway's token must sign in, or change to the `api` backend. That was a breaking change, released in 5.0.0.
- The `api` backend is untested against a gateway.
- Cloud providers and managed settings still apply to Claude Code. A provider that signs in through `ANTHROPIC_AUTH_TOKEN` is untested.
