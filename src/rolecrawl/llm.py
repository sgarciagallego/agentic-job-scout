"""Calls to Claude for the review and research stages, through one of two backends.

`claude_backend` in config.toml picks it:

- "claude-code" (default): headless Claude Code (`claude -p`) on your own login. Uses the
  Claude plan you already have (Pro, Max, Team), with no API key and no extra bill.
- "api": the Anthropic API through the official `anthropic` SDK. Needs the SDK installed
  (`pip install anthropic`, or the `api` extra) and a key in `ANTHROPIC_API_KEY`; the
  daily timer loads it from `~/.config/rolecrawl/env`. Billed per token by the
  Claude Console, separately from any claude.ai plan.

Two kinds of call, the same on both backends:

- `verdict`: one request, no tools, answer constrained to a JSON schema. Used to review adverts.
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
import os
import subprocess
import threading
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

from . import files
from .common import config, load_state, save_state

# Short names kept from the `claude -p` days, so an old config still works.
ALIASES = {"sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5", "haiku": "claude-haiku-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Sites whose terms ban automated collection.
BLOCKED = ["glassdoor.com", "glassdoor.co.uk", "linkedin.com", "indeed.com", "indeed.co.uk"]


class ClaudeError(RuntimeError):
    """A call that came back without a usable answer."""


class BudgetError(ClaudeError):
    """No more calls this month: the budget is spent, or Anthropic says the credit has run out."""


# What Anthropic's API says when the account, not the request, is the problem.
OUT_OF_CREDIT = ("credit balance is too low", "reached your specified api usage limits", "enforced_spend_limit")
_usage_lock = threading.Lock()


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
    with _usage_lock:
        log = load_state("usage.json", {})
        m = log.setdefault(month(), {"usd": 0.0, "calls": 0, "input_tokens": 0, "output_tokens": 0})
        m["usd"] = round(m["usd"] + cost(model, usage), 6)
        m["calls"] += 1
        m["input_tokens"] += sum(
            int(getattr(usage, f, 0) or 0)
            for f in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )
        m["output_tokens"] += int(getattr(usage, "output_tokens", 0) or 0)
        save_state("usage.json", log)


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
        if any(sign in str(e).lower() for sign in OUT_OF_CREDIT):
            raise BudgetError(f"Anthropic stopped the request because the account is out of credit: {e}") from e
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

# The daily timer starts with a bare PATH. Add Node (from nvm, if that's where it is) so
# Claude Code's plugin hooks can run instead of failing noisily.
_node = sorted(str(p) for p in (Path.home() / ".nvm/versions/node").glob("*/bin"))
# ROLECRAWL_HEADLESS marks every claude -p this starts, so the project's own Claude Code hooks
# (.claude/hooks/) do nothing inside it. Without it, a headless run in this folder fires the Stop
# hook, which runs the tests, which can start more headless runs, without end.
ENV = dict(
    os.environ,
    PATH=os.pathsep.join([*_node[-1:], os.environ.get("PATH", "/usr/bin:/bin")]),
    ROLECRAWL_HEADLESS="1",
)
CC_COMMON = ["--strict-mcp-config", "--no-session-persistence"]
CC_WEB = ["--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch", "WebFetch"]


def _claude_code(args: list[str], prompt: str, schema: dict[str, Any] | None, timeout: float) -> dict[str, Any] | str:
    cmd = ["claude", "-p", "--output-format", "json", *args, *CC_COMMON]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    # check=False: a failure is read from the JSON on stdout, which has the useful message.
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, env=ENV, check=False)
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        raise ClaudeError(f"claude -p gave no JSON ({(r.stderr or r.stdout).strip()[:200]})") from e
    if out.get("is_error"):
        raise ClaudeError(str(out.get("result") or "claude -p failed")[:300])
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
    raise ClaudeError("research didn't finish")
