"""Calls to Claude for the review and research stages, through one of two backends.

`claude_backend` in config.toml picks it:

- "claude-code" (default): headless Claude Code (`claude -p`) on your own login. Uses the
  Claude plan you already have (Pro, Max, Team), with no API key and no extra bill.
- "api": the Anthropic API through the official `anthropic` SDK. Needs the SDK installed
  (`pip install anthropic`, or the `api` extra) and a key in `ANTHROPIC_API_KEY`; the
  daily timer loads it from `~/.config/rolecrawl/env`. Billed per token by the
  Claude Console, separately from any claude.ai plan.

Three kinds of call, the same on both backends:

- `verdict`: one request, no tools, answer constrained to a JSON schema. Used to review adverts.
- `writing`: one request, no tools, Markdown back. Used by the writing step of deep research,
  which holds your evidence.
- `research`: Claude may search and read the web and hands back its findings, either as
  Markdown or, given a schema, as a dict matching it.

On the API, both opt into server-side refusal fallbacks, so a request a safety classifier
declines is re-run on the model Anthropic recommends instead of failing. The SDK retries
rate limits and server errors itself.

Every API answer's token counts are priced (data/models.toml) and added to usage.json in
your state folder, by month. Once a month's total reaches `monthly_budget`, or Anthropic
says the credit has run out, calls stop with a BudgetError, which ends the run instead of
failing one advert at a time.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

from . import files
from .common import NEVER_READ, StateBusyError, config, load_state, update_state

# Short names kept from the `claude -p` days, so an old config still works.
ALIASES = {"sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5", "haiku": "claude-haiku-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Sites whose terms ban automated collection: research is blocked from them on both backends.
BLOCKED = list(NEVER_READ)


class ClaudeError(RuntimeError):
    """A call that came back without a usable answer."""


class UnavailableError(ClaudeError):
    """No call will work until something outside this run changes, so there is no point trying the next one.

    Whoever catches it stops the run or pauses the drafting and says why once, instead of
    failing every advert or every card with the same message.
    """


class BudgetError(UnavailableError):
    """No more calls this month: the budget is spent, or Anthropic says the credit has run out."""


class SignInError(UnavailableError):
    """Claude can't be reached as you: not signed in, or the key or token was refused."""


class LimitError(UnavailableError):
    """Your plan's usage limit is reached for now."""


SIGNED_OUT = ("not logged in", "please run /login", "invalid api key", "authentication_error", "oauth token")
AT_LIMIT = ("usage limit", "limit reached", "rate_limit_error", "rate limit")


def unavailable(message: str) -> UnavailableError | None:
    """The reason no call will work, read from an error's text, or None when it's an ordinary failure."""
    low = message.lower()
    if any(sign in low for sign in OUT_OF_CREDIT):
        return BudgetError(f"Anthropic stopped the request because the account is out of credit: {message[:200]}")
    if any(sign in low for sign in SIGNED_OUT):
        how = (
            "set ANTHROPIC_API_KEY where rolecrawl runs"
            if backend() == "api"
            else "run `claude` where rolecrawl runs and sign in, or renew CLAUDE_CODE_OAUTH_TOKEN with `claude setup-token`"
        )
        return SignInError(f"Claude is signed out. To fix it, {how}.")
    if any(sign in low for sign in AT_LIMIT):
        return LimitError(
            f"Claude's usage limit is reached for now ({message[:120]}). Calls will work again when it resets."
        )
    return None


# What Anthropic's API says when the account, not the request, is the problem.
OUT_OF_CREDIT = ("credit balance is too low", "reached your specified api usage limits", "enforced_spend_limit")


def month() -> str:
    return date.today().strftime("%Y-%m")


def spent(when: str | None = None) -> float:
    """US dollars of API use recorded for a month (this one by default)."""
    log: dict[str, dict[str, float]] = load_state("usage.json", {})
    return float(log.get(when or month(), {}).get("usd", 0.0))


def cost(model: str, usage: Any) -> float:
    """What one answer cost in US dollars, from its token counts and data/models.toml."""
    ref = files.reference("models")
    price = ref["models"].get(model) or ref["models"]["default"]

    def n(field: str) -> int:
        return int(getattr(usage, field, 0) or 0)

    searches = int(getattr(getattr(usage, "server_tool_use", None), "web_search_requests", 0) or 0)
    tokens = (
        n("input_tokens") * price["input"]
        + n("output_tokens") * price["output"]
        + n("cache_creation_input_tokens") * price["cache_write"]
        + n("cache_read_input_tokens") * price["cache_read"]
    )
    return float(tokens / 1_000_000 + searches * ref["web_search"])


def record(model: str, usage: Any) -> None:
    """Add one answer's tokens and cost to this month's total in usage.json."""
    if usage is None:
        return
    usd = cost(model, usage)

    def add(log: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        m = log.setdefault(month(), {"usd": 0.0, "calls": 0, "input_tokens": 0, "output_tokens": 0})
        m["usd"] = round(m["usd"] + usd, 6)
        m["calls"] += 1
        m["input_tokens"] += sum(
            int(getattr(usage, f, 0) or 0)
            for f in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )
        m["output_tokens"] += int(getattr(usage, "output_tokens", 0) or 0)
        return log

    # Under the state lock, which also keeps threads apart: a run and the watcher's drafts both add to it.
    try:
        update_state("usage.json", add, {})
    except StateBusyError as e:  # the answer is paid for: keep it, and say the count is short
        logging.getLogger(__name__).warning("usage.json is missing $%.4f of API use: %s", usd, e)


def create(**request: Any) -> Any:
    """One API request: refused when the month's budget is spent, and its cost recorded when it answers."""
    budget = float(config().get("monthly_budget") or 0)
    if budget and spent() >= budget:
        raise BudgetError(
            f"this month's API use has reached monthly_budget (${budget:.2f}). Calls start again next month, "
            "or raise monthly_budget in config.toml."
        )
    try:
        resp = client().beta.messages.create(**request)
    except Exception as e:
        if stop := unavailable(str(e)):
            raise stop from e
        raise
    record(str(request.get("model", "")), getattr(resp, "usage", None))
    return resp


@cache
def client() -> Any:
    """One shared client. Imported here so the rest of the pipeline and its tests run without the SDK."""
    try:
        import anthropic
    except ImportError as e:
        raise ClaudeError(
            'claude_backend is "api" but the anthropic package is missing: run '
            "`python3 -m venv .venv && .venv/bin/pip install anthropic` and use .venv/bin/python"
        ) from e
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        raise ClaudeError('claude_backend is "api" but ANTHROPIC_API_KEY is not set')
    return anthropic.Anthropic(max_retries=3, timeout=600)


def model_id(name: str) -> str:
    return ALIASES.get(name, name)


def backend() -> str:
    b = str(config().get("claude_backend", "claude-code"))
    if b not in ("claude-code", "api"):
        raise ClaudeError(f'claude_backend must be "claude-code" or "api", not {b!r}')
    return b


# --- Claude Code backend -------------------------------------------------------------


def nvm_dir() -> Path:
    """Where nvm keeps its Nodes: NVM_DIR, nvm's own setting, or else its default, ~/.nvm."""
    return Path(os.environ.get("NVM_DIR") or Path.home() / ".nvm")


def newest_node(nvm: Path) -> list[str]:
    """The bin folder of the newest Node that nvm installed in `nvm`, or nothing if it installed none.

    Newest by version number, not by name: v9 sorts after v22 as text.
    """

    def version(path: Path) -> tuple[int, ...]:
        return tuple(int(n) for n in re.findall(r"\d+", path.parent.name))

    return [str(p) for p in sorted((nvm / "versions/node").glob("*/bin"), key=version)][-1:]


# The daily timer starts with a bare PATH. Add Node (from nvm, if that's where it is) so
# Claude Code's plugin hooks can run instead of failing noisily.
_node = newest_node(nvm_dir())
# ROLECRAWL_HEADLESS marks every claude -p this starts, so the project's own Claude Code hooks
# (.claude/hooks/) do nothing inside it. Without it, a headless run in this folder fires the Stop
# hook, which runs the tests, which can start more headless runs, without end.
ENV = dict(
    os.environ,
    PATH=os.pathsep.join([*_node, os.environ.get("PATH", "/usr/bin:/bin")]),
    ROLECRAWL_HEADLESS="1",
)


def claude_env(env: dict[str, str]) -> dict[str, str]:
    """`env` for a claude -p: your memory, CLAUDE.md files, git status and @file expansion off, and sign-in as it was.

    What each variable turns off, and where Claude Code documents it, is in
    docs/development/decisions/0011-claude-code-carries-only-what-rolecrawl-sends.md.
    """
    kept = {k: v for k, v in env.items() if k != "CLAUDE_CODE_PLUGIN_DIRS"}  # plugins named in your environment
    off = (
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY",
        "CLAUDE_CODE_DISABLE_CLAUDE_MDS",
        "CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS",
        "CLAUDE_CODE_DISABLE_ATTACHMENTS",  # an @path in an advert stays text, never a file's contents
    )
    return kept | dict.fromkeys(off, "1")


CC_ENV = claude_env(ENV)  # ENV itself is unchanged: the prose check runs with it too
# Your own Claude Code setup stays out of rolecrawl's calls (decision 0011). User settings are left out,
# with their hooks, plugins, output style and synced skills; the project source is the call's empty
# folder. The settings below turn off hooks and claude.ai connectors, and every AGENTS.md and rule file.
# Sign-in is untouched: --bare would drop it, and so would moving CLAUDE_CONFIG_DIR.
CC_SETTINGS = {
    "disableAllHooks": True,
    "disableClaudeAiConnectors": True,
    # The plugin's ID from Claude Code 2.1.285, and the one before it, which those versions still read
    "pluginConfigs": {
        plugin: {"options": {"instructionFiles": "managed-only"}}
        for plugin in ("cc-plugin-agents-md@builtin", "agents-md@builtin")
    },
}
CC_COMMON = [
    "--strict-mcp-config",
    "--no-session-persistence",
    "--setting-sources",
    "project",
    "--disable-slash-commands",
    "--settings",
    json.dumps(CC_SETTINGS),
]
# Claude Code reads the blocked sites' pages only through WebFetch, so each is denied there, the site and
# every subdomain (https://code.claude.com/docs/en/permissions). A deny wins over the allow before it.
# Its WebSearch takes no domain filter, so a blocked site can still appear in results; it can't be read.
CC_BLOCKED = [rule for d in BLOCKED for rule in (f"WebFetch(domain:{d})", f"WebFetch(domain:*.{d})")]
CC_WEB = ["--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch", "WebFetch", "--disallowedTools", *CC_BLOCKED]


def _claude_code(args: list[str], prompt: str, schema: dict[str, Any] | None, timeout: float) -> dict[str, Any] | str:
    cmd = ["claude", "-p", "--output-format", "json", *args, *CC_COMMON]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    # A new, empty folder readable by you alone, in the system's temporary folder: no CLAUDE.md, AGENTS.md,
    # hooks or memory of the folder rolecrawl started in, or of any folder above it, reaches Claude.
    cwd = tempfile.mkdtemp(prefix="rolecrawl-claude-")
    # check=False: a failure is read from the JSON on stdout, which has the useful message.
    try:
        r = subprocess.run(
            cmd, input=prompt, capture_output=True, text=True, timeout=timeout, env=CC_ENV, cwd=cwd, check=False
        )
    except subprocess.TimeoutExpired:
        # Its own message holds the whole command, prompt included, which must never reach a note or an alert.
        raise ClaudeError(f"Claude took longer than {timeout / 60:.0f} minutes to answer.") from None
    except FileNotFoundError:
        raise SignInError(
            'Claude Code (the `claude` command) is missing where rolecrawl runs. Install it, or set claude_backend = "api".'
        ) from None
    finally:  # after a timeout too: subprocess.run has ended the call by then
        shutil.rmtree(cwd, ignore_errors=True)
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        said = (r.stderr or r.stdout).strip()[:200]
        raise unavailable(said) or ClaudeError(f"Claude Code answered with something unreadable ({said})") from e
    if out.get("is_error"):
        said = str(out.get("result") or "Claude Code reported an error")[:300]
        raise unavailable(said) or ClaudeError(said)
    if schema:
        found: dict[str, Any] = out.get("structured_output") or json.loads(out.get("result") or "{}")
        return found
    return out.get("result") or ""


# --- API backend -------------------------------------------------------------------


def strict(schema: dict[str, Any]) -> dict[str, Any]:
    """The schema with `additionalProperties: false` on every object, as structured outputs require."""
    s = copy.deepcopy(schema)

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object":
                node.setdefault("additionalProperties", False)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(s)
    return s


def _options(model: str, effort: str | None) -> dict[str, Any]:
    opts: dict[str, Any] = {"model": model_id(model), "betas": [FALLBACK_BETA], "fallbacks": "default"}
    if effort:
        opts["output_config"] = {"effort": effort}
    return opts


def _system(rules: str, context: str = "") -> list[dict[str, Any]]:
    """System prompt blocks, cached: the rules and evidence are the same for every advert in a run."""
    blocks: list[dict[str, Any]] = [{"type": "text", "text": rules}]
    if context:
        blocks.append({"type": "text", "text": context})
    blocks[-1]["cache_control"] = {"type": "ephemeral"}
    return blocks


def _check(resp: Any) -> None:
    if resp.stop_reason == "refusal":
        category = getattr(resp.stop_details, "category", None) if resp.stop_details else None
        raise ClaudeError(f"declined by a safety classifier ({category or 'no category'})")
    if resp.stop_reason == "max_tokens":
        raise ClaudeError("ran out of output tokens")


def verdict(
    rules: str,
    prompt: str,
    schema: dict[str, Any],
    *,
    model: str,
    context: str = "",
    effort: str | None = None,
    max_tokens: int = 16000,
    timeout: float = 240,
) -> dict[str, Any]:
    """One structured answer: the response is JSON matching `schema`.

    `context` is cached on the API, so put what stays the same between calls there (the
    evidence, the writing guides) and what changes in `prompt`.
    """
    if backend() == "claude-code":
        args = ["--model", model, "--tools", "", "--system-prompt", rules]
        full = f"{context}\n\n{prompt}" if context else prompt
        return _claude_code(args, full, schema, timeout=timeout)  # type: ignore[return-value]
    opts = _options(model, effort)
    opts["output_config"] = {
        **opts.get("output_config", {}),
        "format": {"type": "json_schema", "schema": strict(schema)},
    }
    resp = create(
        max_tokens=max_tokens,
        system=_system(rules, context),
        messages=[{"role": "user", "content": prompt}],
        **opts,
    )
    _check(resp)
    text = next((b.text for b in resp.content if b.type == "text"), "")
    found: dict[str, Any] = json.loads(text)
    return found


def writing(
    rules: str, prompt: str, *, model: str, effort: str | None = None, max_tokens: int = 16000, timeout: float = 600
) -> str:
    """Markdown from one request with no tools, as `verdict` runs: Claude can search, fetch and run nothing.

    For a prompt that holds your own data beside text from outside, so nothing in that text
    can get Claude to send your data anywhere (decision 0010).
    """
    if backend() == "claude-code":
        return str(_claude_code(["--model", model, "--tools", "", "--system-prompt", rules], prompt, None, timeout))
    resp = create(
        max_tokens=max_tokens,
        system=_system(rules),
        messages=[{"role": "user", "content": prompt}],
        **_options(model, effort),
    )
    _check(resp)
    return "".join(b.text for b in resp.content if b.type == "text")


def research(
    rules: str,
    prompt: str,
    schema: dict[str, Any] | None = None,
    *,
    model: str,
    effort: str | None = None,
    max_searches: int = 10,
    max_tokens: int = 16000,
    timeout: float = 300,
) -> dict[str, Any] | str:
    """Research with web search and fetch. Markdown back, or a dict matching `schema`.

    Structured outputs can't be combined with the citations web search adds, so a schema
    is enforced through a strict `submit` tool that Claude calls once it's done.
    `timeout` applies to the Claude Code backend; the SDK has its own.
    """
    if backend() == "claude-code":
        return _claude_code(["--model", model, *CC_WEB, "--append-system-prompt", rules], prompt, schema, timeout)
    tools: list[dict[str, Any]] = [
        {"type": "web_search_20260318", "name": "web_search", "max_uses": max_searches, "blocked_domains": BLOCKED},
        {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": max_searches, "blocked_domains": BLOCKED},
    ]
    if schema:
        tools.append(
            {
                "name": "submit",
                "description": "Hand back the finished research. Call this exactly once, when you are done.",
                "input_schema": strict(schema),
                "strict": True,
            }
        )
        prompt += "\n\nWhen you have finished, call the submit tool with your findings."
    messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
    opts = _options(model, effort)
    container = None
    nudged = False
    for _ in range(12):  # resumes after pause_turn, plus one reminder to submit
        extra: dict[str, Any] = {"container": container} if container else {}
        resp = create(max_tokens=max_tokens, system=_system(rules), tools=tools, messages=messages, **opts, **extra)
        _check(resp)
        if getattr(resp, "container", None):
            container = resp.container.id
        if resp.stop_reason == "pause_turn":  # the server-side tool loop hit its limit: carry on
            messages.append({"role": "assistant", "content": resp.content})
            continue
        if not schema:
            return "".join(b.text for b in resp.content if b.type == "text")
        for b in resp.content:
            if b.type == "tool_use" and b.name == "submit":
                return dict(b.input)
        if nudged:
            raise ClaudeError("finished without submitting its research")
        nudged = True
        messages += [
            {"role": "assistant", "content": resp.content},
            {"role": "user", "content": "Call the submit tool now with what you found."},
        ]
    raise ClaudeError("research stopped before it finished")
