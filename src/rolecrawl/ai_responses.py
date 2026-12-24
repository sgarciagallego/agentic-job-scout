"""AIs that speak OpenAI's Responses protocol, reached with a key: `POST /responses`.

One request for each question, never stored for later (`store`), and never streamed: nobody watches the words arrive.
The rules and your evidence come first, in one message that the AI keeps for the rest of the run. An answer counts only
when the AI says it is `completed`. A refusal and an answer that was cut short both come with HTTP 200, so the status of
the request says nothing about either.

For research, the AI is told which sites to leave alone (`common.NEVER_READ`). Then every address it reports is checked
against that list, as is every one it wrote, a bare "example.com" included. An answer that has one, or that came without
a search, is thrown away.

What each field means was read in December 2026 at https://developers.openai.com/api/reference/resources/responses.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from contextlib import suppress
from functools import partial
from typing import Any

from . import ai_http
from .ai import Answer, Ask, Failed, Fault, Provider, Signs, Usage
from .ai_anthropic import strict
from .ai_http import dict_in, number, rows
from .common import NEVER_READ, never_read

# The models that take a mark where the part to keep ends: GPT-5.6 and later. The ones before it refuse the request
# (https://developers.openai.com/api/docs/guides/prompt-caching). One that is not known here is asked without the mark,
# which costs a little more and always works.
TAKES_THE_MARK = re.compile(r"gpt-(5\.6|6(\.\d+)?)(-|$)")
# An address as it is written: in full, or as "www.example.com/jobs" or "example.com". The name after an @ is no page.
ADDRESS = re.compile(r"""(?:https?://|(?<![@\w.%-])(?:[\w%-]+\.)+[\w%-])[^\s"'<>()\[\]{}\\|,;]+""")
CLOSES = (
    ".,:;!?*_`~\u2026\u201d\u2019\u00bb"  # what ends a sentence or a quotation after an address, and is no part of it
)

# What each error code means (https://developers.openai.com/api/docs/guides/error-codes). A code comes first and
# decides. Words and the HTTP status are for an error that has none.
SIGNS: Signs = (
    (Fault.CUT_SHORT, None, ("context_length_exceeded", "maximum context length")),
    (Fault.REFUSED, None, ("bio_policy", "policy_violation", "content_filter", "usage polic", "flagged as")),
    (Fault.SPENT, None, ("spend_limit", "usage_limit_exceeded", "billing_hard_limit")),
    (
        Fault.NO_CREDIT,
        402,
        (
            "credit_balance",
            "billing_",
            "_billing",
            "quota_",
            "_quota",
            "exceeded your current quota",
            "billing details",
        ),
    ),
    (Fault.NO_MODEL, None, ("model_not_found", "does not exist or you do not have access")),
    (
        Fault.NOT_ALLOWED,
        403,
        ("unsupported_country", "member of an organization", "ip not authorized", "ip_not_authorized"),
    ),
    (Fault.SIGNED_OUT, 401, ("invalid_api_key", "incorrect api key")),
    (Fault.NO_MODEL, 404, ()),  # nothing else is looked up by its name here
    (Fault.BUSY, None, ("slow_down",)),
    (Fault.LIMIT, None, ("rate_limit_exceeded", "rate limit reached")),
    (Fault.TOO_MANY, 429, ()),
    (Fault.OVERLOADED, None, ("server_error", "server_is_overloaded", "service_unavailable")),
)
# A request that is larger than all the account may send in a minute. Its code is that of a limit that passes, and this
# one never does.
TOO_LARGE = "request too large"


def ask(provider: Provider, question: Ask) -> Answer:
    """One request, and the answer in it."""
    said = partial(refused, provider, question)
    return ai_http.send(provider, "/responses", request(question), question, said, partial(read_answer, question, said))


def request(question: Ask) -> dict[str, Any]:
    """The body of the request."""
    body: dict[str, Any] = {
        "model": question.model,
        "store": False,
        "max_output_tokens": max(question.max_tokens, ai_http.ROOM),
        "input": [{"role": "developer", "content": question.rules}, {"role": "user", "content": question.prompt}],
    }
    if question.context:
        rules = {"type": "input_text", "text": question.rules}
        context: dict[str, Any] = {"type": "input_text", "text": question.context}
        if TAKES_THE_MARK.match(question.model):  # keep all up to here, and pay for keeping nothing after it
            context["prompt_cache_breakpoint"] = {"mode": "explicit"}
            body["prompt_cache_options"] = {"mode": "explicit"}
        body["input"][0]["content"] = [rules, context]
    if question.effort:
        body["reasoning"] = {"effort": question.effort}
    if question.schema:
        form = {"type": "json_schema", "name": "answer", "strict": True, "schema": strict(question.schema)}
        body["text"] = {"format": form}
    if question.searches:
        body |= {
            "tools": [{"type": "web_search", "filters": {"blocked_domains": list(NEVER_READ)}}],
            "tool_choice": "required",  # left to choose, it can answer from memory
            "max_tool_calls": question.searches,  # opening a page counts as one too
            "include": ["web_search_call.action.sources"],  # every address it was given, not only those it cites
        }
    return body


def refused(provider: Provider, question: Ask, said: ai_http.Refusal) -> Failed:
    """What an error answer means. The codes are the AI's own, and its words are kept for the log alone."""
    if TOO_LARGE in said.words.lower():
        return Failed(Fault.CUT_SHORT, str(said))
    if said.status == 400 and (said.param.startswith("reasoning") or "reasoning.effort" in said.words):
        return ai_http.other_effort(question)
    if said.status == 400 and said.param.startswith("tool") and "not supported with" in said.words:
        return Failed(
            Fault.BLOCKED,
            f"{question.model} cannot search the web, so it researches nothing. Set research_model in config.toml to a "
            f'model that can, such as "{provider.pick}".',
        )
    if said.status == 400 and said.param.startswith("tools"):
        return Failed(
            Fault.BLOCKED,
            f"{provider.label} did not take the list of sites that rolecrawl never reads, so it researches nothing. "
            "Update rolecrawl, or name another AI in research_provider.",
        )
    return Failed(said.fault(SIGNS), str(said))


def read_answer(question: Ask, said: partial[Failed], found: Mapping[str, Any]) -> Answer:
    """The answer in a response, or the failure that came in its place with HTTP 200."""
    usage = usage_of(question.model, found)
    status, output = found.get("status"), rows(found.get("output"))
    if status == "failed":
        failed = said(ai_http.refusal(200, found.get("error")))
        raise Failed(failed.fault, failed.detail, usage)
    if status == "incomplete":
        why = str(dict_in(found, "incomplete_details").get("reason"))
        raise Failed(Fault.REFUSED if why == "content_filter" else Fault.CUT_SHORT, f"incomplete: {why}", usage)
    if status != "completed":
        raise Failed(Fault.UNREADABLE, f"a response with the status {str(status)[:40]!r}", usage)
    if not question.searches and (used := {str(row.get("type")) for row in output} - {"message", "reasoning"}):
        raise Failed(Fault.USED_TOOLS, ", ".join(sorted(used)), usage)
    # A message can be a remark on the way to the answer, and says so.
    parts = [
        part
        for row in output
        if row.get("type") == "message" and row.get("phase") != "commentary"
        for part in rows(row.get("content"))
    ]
    if any(part.get("type") == "refusal" for part in parts):
        raise Failed(Fault.REFUSED, "a refusal in place of the answer", usage)
    texts = [str(part.get("text") or "") for part in parts if part.get("type") == "output_text"]
    text = next((t for t in reversed(texts) if t.strip()), "") if question.schema else "".join(texts)
    if question.searches:
        check_research(question, output, parts, text, usage)
    if not text.strip():
        raise Failed(Fault.UNREADABLE, "an empty answer", usage)
    return Answer(text=text, usage=usage)


def check_research(
    question: Ask, output: list[dict[str, Any]], parts: list[dict[str, Any]], text: str, usage: Usage | None
) -> None:
    """Throw research away that came without a search, or that names a site rolecrawl never reads."""
    if not searches_in(output):
        raise Failed(Fault.NO_SEARCH, "no search was made", usage)
    wrote = {url for url in written(text) if url not in question.prompt}  # the advert's own can be on one
    found = {url if "://" in url else f"https://{url}" for url in {*addresses(output, parts), *wrote}}
    if banned := sum(map(never_read, found)):
        raise Failed(Fault.NO_SEARCH, f"{banned} addresses on sites rolecrawl never reads", usage)


def searches_in(output: list[dict[str, Any]]) -> int:
    """The searches that were made: opening a page or looking through one is no search."""
    calls = [row for row in output if row.get("type") == "web_search_call" and row.get("status") == "completed"]
    return sum(dict_in(call, "action").get("type") == "search" for call in calls)


def addresses(output: list[dict[str, Any]], parts: list[dict[str, Any]]) -> Iterator[str]:
    """Every address the AI reports: what its searches gave it, the pages it opened and those it cites."""
    for action in (dict_in(row, "action") for row in output):
        yield str(action.get("url") or "")
        yield from (str(source.get("url") or "") for source in rows(action.get("sources")))
    for part in parts:
        yield from (str(note.get("url") or "") for note in rows(part.get("annotations")))


def written(text: str) -> Iterator[str]:
    """Every address in what the AI wrote. A JSON answer is read as JSON first, as its text can spell a slash as \\/."""
    parts: list[Any] = [text]
    with suppress(ValueError, RecursionError):  # it is prose
        parts = [json.loads(text)]
    while parts:
        part = parts.pop()
        if isinstance(part, str):
            yield from (url.rstrip(CLOSES) for url in ADDRESS.findall(part))
        elif isinstance(part, dict | list):
            parts += part.values() if isinstance(part, dict) else part


def usage_of(model: str, found: Mapping[str, Any]) -> Usage | None:
    """What the response says it used. Its input counts what was read from the cache and what was stored there."""
    if not (used := dict_in(found, "usage")):
        return None
    details = dict_in(used, "input_tokens_details")
    cached, stored = number(details, "cached_tokens"), number(details, "cache_write_tokens")
    # Only the searches it bills are counted there, so none is no sign that it made none. Without it, count what it did.
    web = dict_in(dict_in(found, "tool_usage"), "web_search")
    return Usage(
        model=model,
        sent=max(0, number(used, "input_tokens") - cached - stored),
        written=number(used, "output_tokens"),  # thinking included
        stored=stored,
        cached=cached,
        searches=number(web, "num_requests") if web else searches_in(rows(found.get("output"))),
    )
