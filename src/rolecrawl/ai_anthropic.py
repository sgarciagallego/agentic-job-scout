"""Claude through the Anthropic API, with the official `anthropic` package.

It needs the package (`pip install anthropic`, or the `api` extra) and a key in ANTHROPIC_API_KEY, or a token in
ANTHROPIC_AUTH_TOKEN, which every command loads from the `env` file in your settings folder (`files.load_env`) unless it
is already set. It is billed per token by the Claude Console, separately from any claude.ai plan.

Every request opts into server-side refusal fallbacks, so one that a safety classifier declines is run again on the
model Anthropic recommends instead of failing. The package retries rate limits and server errors itself.
"""

from __future__ import annotations

import copy
import json
import os
from collections.abc import Mapping
from functools import cache
from typing import Any

from .ai import Answer, Ask, Failed, Fault, Provider, Signs, Usage, fault_in
from .ai_program import switched_off
from .common import NEVER_READ

# The short names that `review_model` and the other model settings take, as the API's own model IDs.
ALIASES = {"sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5", "haiku": "claude-haiku-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# What Claude says when it fails, through the API and through Claude Code, which passes the API's own errors on beside its
# own. The first that fits counts. Anthropic lists Claude Code's texts at https://code.claude.com/docs/en/errors and the API's at
# https://platform.claude.com/docs/en/api/errors. They change often, so each entry is the part that has stayed the
# same, and none holds an apostrophe, which can be curly.
SIGNS: Signs = (
    (Fault.BROKEN, None, ("context limit reached",)),  # one long prompt, and no limit on the account
    (Fault.NO_MODEL, None, ("usage credits required", "requires usage credits", "uses usage credits")),
    (Fault.NO_CREDIT, 402, ("credit balance is too low", "credit balance too low", "billing_error")),
    (
        Fault.NOT_ALLOWED,
        None,
        (
            "account is on hold",
            "disabled organization",
            "organization has been disabled",
            "organization has disabled",
            "usage is paused for your organization",
        ),
    ),
    (
        Fault.WAY_IN,  # what signs Claude Code in is a cloud provider, a gateway, an organisation or a script
        None,
        (
            "aws credentials expired or invalid",
            "aws authentication failed",
            "could not load aws credentials",
            "aws default-chain credential resolve timed out",
            "google cloud credentials expired or invalid",
            "google cloud authentication failed",
            "could not load google cloud credentials",
            "microsoft foundry authentication failed",
            "cloud gateway",
            "gateway refused the request",
            "settings need an update",
            "load your organization",
            "restart claude code to finish signing in",
            "use your claude subscription",
            "authentication token belongs to organization",
            "sign-in to anthropic",
            "programs started in a claude app session",
            "run /status for details",
            "no usable credential",
            "apikeyhelper script is failing",
            "invalid anthropic_custom_headers",
            "invalid request header from the environment",
            "could not resolve authentication method",
        ),
    ),
    (
        Fault.SIGNED_OUT,
        None,
        (
            "not logged in",
            "please run /login",
            "failed to authenticate",
            "login expired",
            "login not accepted",
            "sign in again to continue",
            "invalid authentication credentials",
            "invalid api key",
            "invalid auth token",
            "authentication_error",
            "oauth token",
            "does not have access to claude",
        ),
    ),
    (Fault.WAY_IN, 401, ()),  # in words that are new here: they may not come from Claude at all
    (Fault.BUSY, None, ("temporarily limiting requests",)),
    (Fault.TOO_MANY, None, ("request rejected (429)", "spend limit unavailable")),  # a provider, a gateway or a proxy
    (
        Fault.SPENT,
        None,
        (
            "spend limit",
            "enforced_spend_limit",
            "reached your specified api usage limits",
            "individual usage limit",  # what an organisation billed by use calls its spend limit
            "shared budget",
            "exceeds your group",
            "usage credits",
        ),
    ),
    (Fault.LIMIT, None, ("hit your", "usage limit", "limit reached", "rate_limit_error", "rate limit")),
    (Fault.TOO_MANY, 429, ()),
)


@cache
def client() -> Any:
    """One shared client. Imported here so the rest of the pipeline and its tests run without the package."""
    try:
        import anthropic
    except ImportError as e:
        raise Failed(
            Fault.MISSING,
            'claude_backend is "api" but the anthropic package is missing: run '
            "`python3 -m venv .venv && .venv/bin/pip install anthropic` and use .venv/bin/python",
        ) from e
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        raise Failed(
            Fault.MISSING, 'claude_backend is "api" but neither ANTHROPIC_API_KEY nor ANTHROPIC_AUTH_TOKEN is set'
        )
    try:
        return anthropic.Anthropic(max_retries=3, timeout=600)
    except Exception as e:  # such as a SOCKS proxy without the package it needs: nothing was asked
        raise Failed(Fault.MISSING, str(e)[:300]) from e


def forget_key() -> None:
    """Make the next call read the key again, once the key file has another."""
    client.cache_clear()


def model_id(name: str) -> str:
    return ALIASES.get(name, name)


def send(**request: Any) -> Any:
    """One request to the API. Nothing else in rolecrawl sends one (a test checks)."""
    if switched_off():
        raise Failed(Fault.OFF)
    try:
        return client().beta.messages.create(**request)
    except Failed:
        raise
    except Exception as e:
        if (fault := fault_in(str(e), getattr(e, "status_code", None), SIGNS)) is Fault.BROKEN:
            raise
        raise Failed(fault, str(e)[:300]) from e


def strict(schema: Mapping[str, Any]) -> dict[str, Any]:
    """The schema with `additionalProperties: false` on every object, as structured outputs require."""
    s = copy.deepcopy(dict(schema))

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


def system(rules: str, context: str = "") -> list[dict[str, Any]]:
    """System prompt blocks, cached: the rules and evidence are the same for every advert in a run."""
    blocks: list[dict[str, Any]] = [{"type": "text", "text": rules}]
    if context:
        blocks.append({"type": "text", "text": context})
    blocks[-1]["cache_control"] = {"type": "ephemeral"}
    return blocks


def usage_of(model: str, resp: Any) -> Usage | None:
    """What the API says a request used, or None when it does not say."""
    if (u := getattr(resp, "usage", None)) is None:
        return None

    def n(field: str, of: Any = u) -> int:
        return int(getattr(of, field, 0) or 0)

    return Usage(
        model=model,
        sent=n("input_tokens"),
        written=n("output_tokens"),
        stored=n("cache_creation_input_tokens"),
        cached=n("cache_read_input_tokens"),
        searches=n("web_search_requests", getattr(u, "server_tool_use", None)),
    )


def web_tools(question: Ask) -> list[dict[str, Any]]:
    """Web search and fetch, kept off the sites rolecrawl never reads, and `submit` when the answer has a form.

    Structured outputs can't be combined with the citations web search adds, so a schema is enforced through a
    strict `submit` tool that Claude calls once it's done.
    """
    limits = {"max_uses": question.searches, "blocked_domains": list(NEVER_READ)}
    tools: list[dict[str, Any]] = [
        {"type": "web_search_20260318", "name": "web_search", **limits},
        {"type": "web_fetch_20260318", "name": "web_fetch", **limits},
    ]
    if question.schema:
        tools.append(
            {
                "name": "submit",
                "description": "Hand back the finished research. Call this exactly once, when you are done.",
                "input_schema": strict(question.schema),
                "strict": True,
            }
        )
    return tools


def ask(_provider: Provider, question: Ask) -> Answer:
    """One request. Research can take several: Claude pauses when the server's own tool loop is at its limit.

    What came back is paid for, so its usage goes with any failure to read it too.
    """
    submits = bool(question.searches and question.schema)
    first = question.prompt + (
        "\n\nWhen you have finished, call the submit tool with your findings." if submits else ""
    )
    talk = question.so_far or {"messages": [{"role": "user", "content": first}], "container": None, "reminded": False}
    more = {"container": talk["container"]} if talk["container"] else {}
    resp = send(messages=talk["messages"], **request(question), **more)
    usage = usage_of(model_id(question.model), resp)
    try:
        return read(resp, question, talk, usage)
    except Failed:
        raise
    except Exception as e:  # an answer in a shape that nobody expected
        raise Failed(Fault.BROKEN, str(e)[:300], usage) from e


def read(resp: Any, question: Ask, talk: Mapping[str, Any], usage: Usage | None) -> Answer:
    """The answer that one response holds, or Failed. `talk` is what was said before it."""
    submits = bool(question.searches and question.schema)
    if resp.stop_reason == "refusal":
        category = getattr(resp.stop_details, "category", None) if resp.stop_details else None
        raise Failed(Fault.REFUSED, f"declined by a safety classifier ({category or 'no category'})", usage)
    if resp.stop_reason == "max_tokens":
        raise Failed(Fault.CUT_SHORT, "ran out of output tokens", usage)
    paused = resp.stop_reason == "pause_turn"  # the server-side tool loop hit its limit: carry on
    if not paused and not submits:
        texts = [b.text for b in resp.content if b.type == "text"]
        return Answer(text=next(iter(texts), "") if question.schema else "".join(texts), usage=usage)
    submitted = [b for b in resp.content if b.type == "tool_use" and b.name == "submit"]
    if not paused and submitted:
        return Answer(text=json.dumps(dict(submitted[0].input)), usage=usage)
    if not paused and talk["reminded"]:
        raise Failed(Fault.BROKEN, "finished without submitting its research", usage)
    said = [{"role": "assistant", "content": resp.content}]
    if not paused:
        said.append({"role": "user", "content": "Call the submit tool now with what you found."})
    unfinished = {
        "messages": [*talk["messages"], *said],
        "container": resp.container.id if getattr(resp, "container", None) else talk["container"],
        "reminded": talk["reminded"] or not paused,
    }
    return Answer(usage=usage, unfinished=unfinished)


def request(question: Ask) -> dict[str, Any]:
    """What every request for this question holds, beside the messages so far."""
    parts: dict[str, Any] = {
        "model": model_id(question.model),
        "betas": [FALLBACK_BETA],
        "fallbacks": "default",
        "max_tokens": question.max_tokens,
        "system": system(question.rules, question.context),
    }
    output: dict[str, Any] = {"effort": question.effort} if question.effort else {}
    if question.searches:
        parts["tools"] = web_tools(question)
    elif question.schema:
        output["format"] = {"type": "json_schema", "schema": strict(question.schema)}
    return parts | ({"output_config": output} if output else {})
