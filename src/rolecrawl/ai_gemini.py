"""Gemini, reached with a key: Google's Interactions API, `POST /interactions`.

One request for each question, and none is stored for later (`store`). The rules and your evidence go in
`system_instruction`, which Gemini reads first. It keeps them for the rest of the run when they are long enough: 4,096
tokens. An answer counts only when Gemini says it is `completed`.

It researches nothing. Its search cannot be kept off the sites that rolecrawl never reads, and Google's terms do not let
what it finds be kept as rolecrawl keeps it (decision 0049). So it is sent no tool, ever.

What each field means was read in December 2026 at https://aistudio.google.com/api-reference/interactions-api.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import partial
from typing import Any

from . import ai_http
from .ai import Answer, Ask, Failed, Fault, Provider, Signs, Usage, fault_in
from .ai_anthropic import strict
from .ai_http import dict_in, number, rows

# What each error code means (https://aistudio.google.com/docs/api-errors). A code comes first and decides. Words and
# the HTTP status are for an error that has none.
SIGNS: Signs = (
    (Fault.CUT_SHORT, None, ("exceeds the maximum number of tokens",)),
    (Fault.NO_CREDIT, 402, ("payment_required", "credits are depleted")),
    (Fault.SIGNED_OUT, 401, ("authentication", "api key not valid", "api key expired")),
    (Fault.NO_MODEL, 404, ("model_not_found",)),
    (Fault.NOT_ALLOWED, 403, ("permission_denied", "failed_precondition")),
    (Fault.LIMIT, None, ("quota_exceeded", "rate_limit_exceeded")),
    (Fault.TOO_MANY, 429, ()),
    (Fault.SLOW, 504, ("deadline_exceeded",)),
    (Fault.OVERLOADED, None, ("api_error", "service_unavailable")),
)
# What it says in words alone, under the code of something that passes or that a new key does not mend.
IN_WORDS: Signs = (
    (Fault.SPENT, None, ("spending cap", "spend cap")),
    (Fault.SIGNED_OUT, None, ("reported as leaked",)),
)
# Its codes for an answer that its filters stopped, and for a tool that nobody offered it.
FILTERED = frozenset(
    {"safety", "jailbreak", "recitation", "language", "prohibited_content", "spii", "blocklist", "content_blocked"}
)
TOOLS = frozenset({"malformed_function_call", "malformed_tool_call", "unexpected_tool_call", "too_many_tool_calls"})
EFFORT = {"max": "xhigh"}  # its names for how much it thinks, where they differ from the settings'


def ask(provider: Provider, question: Ask) -> Answer:
    """One request, and the answer in it."""
    if question.searches:
        raise Failed(Fault.NO_SEARCH, "it may not search")
    said = partial(refused, question)
    read = partial(read_answer, question, said)
    return ai_http.send(provider, "/interactions", request(question), question, said, read, headers=signed)


def signed(key: str) -> dict[str, str]:
    """The header that Google takes a key in."""
    return {"x-goog-api-key": key}


def request(question: Ask) -> dict[str, Any]:
    """The body of the request."""
    config: dict[str, Any] = {"max_output_tokens": max(question.max_tokens, ai_http.ROOM)}
    if question.effort:
        config["thinking_level"] = EFFORT.get(question.effort, question.effort)
    body: dict[str, Any] = {
        "model": question.model,
        "store": False,
        "system_instruction": "\n\n".join(part for part in (question.rules, question.context) if part),
        "input": question.prompt,
        "generation_config": config,
    }
    if question.schema:
        body["response_format"] = {"type": "text", "mime_type": "application/json", "schema": strict(question.schema)}
    if not question.context:  # nothing here is asked twice, and storing it costs a quarter more from January 2027
        body["cache_control"] = {"mode": "off"}
    return body


def refused(question: Ask, said: ai_http.Refusal) -> Failed:
    """What an error answer means. The codes are Gemini's own, and its words are kept for the log alone."""
    codes = set(said.codes.split())
    if codes & FILTERED:
        return Failed(Fault.REFUSED, str(said))
    if codes & TOOLS:
        return Failed(Fault.USED_TOOLS, str(said))
    if (found := fault_in(said.words, None, IN_WORDS)) is not Fault.BROKEN:
        return Failed(found, str(said))
    if said.status == 400 and question.effort and "thinking_level" in said.words:
        return ai_http.other_effort(question)
    return Failed(said.fault(SIGNS), str(said))


def read_answer(question: Ask, said: partial[Failed], found: Mapping[str, Any]) -> Answer:
    """The answer in an interaction, or the failure that came in its place with HTTP 200."""
    usage = usage_of(question, found)
    status, steps = found.get("status"), rows(found.get("steps"))
    if status == "failed":
        failed = said(ai_http.refusal(200, next(iter(rows(found.get("errors"))), None)))
        raise Failed(failed.fault, failed.detail, usage)
    if status in ("incomplete", "requires_continuation"):
        raise Failed(Fault.CUT_SHORT, str(status), usage)
    if used := {str(step.get("type")) for step in steps} - {"user_input", "thought", "model_output"}:
        raise Failed(Fault.USED_TOOLS, ", ".join(sorted(used)), usage)
    if status != "completed":
        raise Failed(Fault.UNREADABLE, f"an interaction with the status {str(status)[:40]!r}", usage)
    parts = [part for step in steps if step.get("type") == "model_output" for part in rows(step.get("content"))]
    text = "".join(str(part.get("text") or "") for part in parts)
    if not text.strip():
        raise Failed(Fault.UNREADABLE, "an empty answer", usage)
    return Answer(text=text, usage=usage)


def usage_of(question: Ask, found: Mapping[str, Any]) -> Usage | None:
    """What the interaction says it used. Its input counts what was read from the cache, and thinking is counted apart.

    From 12 January 2027, what Gemini stores costs a quarter more, and it does not say how much that was
    (https://aistudio.google.com/docs/caching). So all it could have stored is priced as stored.
    """
    if not (used := dict_in(found, "usage")):
        return None
    cached = number(used, "total_cached_tokens")
    sent = max(0, number(used, "total_input_tokens") - cached) + number(used, "total_tool_use_tokens")
    return Usage(
        model=question.model,
        sent=0 if question.context else sent,
        stored=sent if question.context else 0,
        cached=cached,
        written=number(used, "total_output_tokens") + number(used, "total_thought_tokens"),
    )
