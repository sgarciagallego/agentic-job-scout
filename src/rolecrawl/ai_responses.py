"""AIs that speak OpenAI's Responses protocol: `POST /responses`.

OpenAI's own, those of others who took it over (xAI, DeepSeek, Mistral and OpenRouter), and servers of your own, such as
Ollama. What each does in its own way is in `KINDS`, and the rest is the same for all.

One request for each question, never stored for later (`store`), and never streamed: nobody watches the words arrive.
The rules and your evidence come first, in one message that the AI keeps for the rest of the run. An answer counts only
when the AI says it is `completed`. A refusal and an answer that was cut short both come with HTTP 200, so the status of
the request says nothing about either.

For research, the AI is told which sites to leave alone (`common.NEVER_READ`). Then every address it reports is checked
against that list, as is every one it wrote, a bare "example.com" included. An answer that has one, or that came without
a search, is thrown away.

A server of your own may leave out the start of a question that is too long for it, or call an answer whole that stopped
at its limit. So both are found by the tokens it counted. The form of the answer is asked for in words too, as not every
server reads the field it goes in.

What each field means was read in December 2026 at https://developers.openai.com/api/reference/resources/responses, and
in the reference of each of the others, which is beside its line in `KINDS`.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import suppress
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any

from . import ai_http
from .ai import PROVIDERS, Answer, Ask, Failed, Fault, Provider, Signs, Usage
from .ai_anthropic import strict
from .ai_http import dict_in, number, rows
from .common import NEVER_READ, never_read

# The models that take a mark where the part to keep ends: GPT-5.6 and later. The ones before it refuse the request
# (https://developers.openai.com/api/docs/guides/prompt-caching). One that is not known here is asked without the mark,
# which costs a little more and always works. Claude keeps nothing without it, and OpenRouter passes it on
# (https://openrouter.ai/docs/guides/best-practices/prompt-caching).
TAKES_THE_MARK = re.compile(r"(openai/)?gpt-(5\.6|6(\.\d+)?)(-|$)|~?anthropic/claude-")
# An address as it is written: in full, or as "www.example.com/jobs" or "example.com". The name after an @ is no page.
ADDRESS = re.compile(r"""(?:https?://|(?<![@\w.%-])(?:[\w%-]+\.)+[\w%-])[^\s"'<>()\[\]{}\\|,;]+""")
# What ends a sentence or a quotation after an address, and is no part of it.
CLOSES = ".,:;!?*_`~\u2026\u201d\u2019\u00bb"
EFFORT = re.compile(r"reasoning[ ._]?effort|does not support thinking")  # the last is Ollama's
SEARCH_CALLS = ("web_search_call", "openrouter:web_search")

# What each error code means (https://developers.openai.com/api/docs/guides/error-codes). A code comes first and
# decides. Words and the HTTP status are for an error that has none.
SIGNS: Signs = (
    (Fault.CUT_SHORT, None, ("context_length_exceeded", "maximum context length")),
    (Fault.REFUSED, None, ("bio_policy", "policy_violation", "content_filter", "usage polic", "flagged as")),
    (Fault.SPENT, None, ("spend_limit", "usage_limit_exceeded", "billing_hard_limit")),
    (Fault.NO_CREDIT, 402, ("credit_balance", "billing_", "_billing", "quota_", "_quota")),
    (Fault.NO_CREDIT, None, ("exceeded your current quota", "billing details")),
    (Fault.NO_MODEL, None, ("model_not_found", "does not exist or you do not have access")),
    (Fault.NOT_ALLOWED, 403, ("unsupported_country", "member of an organization", "ip not authorized")),
    (Fault.NOT_ALLOWED, None, ("ip_not_authorized",)),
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
# OpenRouter has the model, and nobody who runs it does so in the way that rolecrawl asks.
NOBODY = ("data policy", "guardrail", "requested parameters", "routing requirements")

# For a server of your own. A question and an answer of this many tokens each fit in 32,768 together, which is the room
# that a row's `room` and docs/choosing-an-ai.md ask for.
OWN_MOST = 16_000
OWN_TIME = 1200  # seconds: the first question waits for the model to load, and some servers answer one at a time
SPARSE = 6  # characters for each token, more than any language has. A server that counted fewer tokens left some out
NO_ROOM = ("context length", "context size", "context_length", "context_size", "context window")
FORM = "Answer with one JSON object that fits this schema, and nothing else:"
THOUGHTS = re.compile(r"\A\s*<think>.*?</think>\s*", re.DOTALL)
FENCED = re.compile(r"\A\s*```(?:json)?\s*(\{.*\})\s*```\s*\Z", re.DOTALL)


def blocked_domains(question: Ask) -> dict[str, Any]:
    """OpenAI's own search, kept off every site rolecrawl never reads."""
    return {
        "tools": [{"type": "web_search", "filters": {"blocked_domains": list(NEVER_READ)}}],
        "tool_choice": "required",  # left to choose, it can answer from memory
        "max_tool_calls": question.searches,  # opening a page counts as one too
        "include": ["web_search_call.action.sources"],  # every address it was given, not only those it cites
    }


def excluded_domains(question: Ask) -> dict[str, Any]:
    """OpenRouter's search, kept off the same sites (https://openrouter.ai/docs/guides/features/server-tools/web-search).

    Its engine is named, as the one it picks by itself can be one that ignores the list. Its pages do not say whether a
    search can be made compulsory, or would then be made again and again. So the AI chooses, and an answer without a
    search is thrown away.
    """
    kept_off = {"engine": "exa", "excluded_domains": list(NEVER_READ), "max_uses": question.searches}
    return {
        "tools": [{"type": "openrouter:web_search", "parameters": kept_off}],
        "max_tool_calls": question.searches,
    }


@dataclass(frozen=True, kw_only=True)
class Kind:
    """What one AI does in its own way."""

    rules_from: str = "system"  # who the rules come from
    signs: Signs = ()  # what its own errors mean, read before `SIGNS`
    keeps_by_key: bool = False  # it finds what it kept by a key we give it, and needs no mark
    thinks_apart: bool = False  # what it says it wrote leaves out its thinking, which is paid for as well
    search: Callable[[Ask], dict[str, Any]] | None = None
    away: tuple[str, ...] = ()  # how the names of models end that a server of your own passes on to its maker's
    more: Mapping[str, Any] = field(default_factory=dict)  # what no other takes


KINDS = {
    "openai": Kind(rules_from="developer", search=blocked_domains),
    # https://docs.grok.com/developers/rest-api-reference/inference/responses and https://docs.grok.com/developers/debugging.
    # It says that a key is wrong with the status and the code of a bad request, and that the credit is used up with
    # those of a missing permission. So its words come first.
    "xai": Kind(
        keeps_by_key=True,
        thinks_apart=True,
        signs=(
            (Fault.REFUSED, None, ("safety_check_type", "violates usage guidelines", "help with that request")),
            (Fault.NO_CREDIT, 402, ("available credits", "have any credits", "monthly spending limit")),
            (Fault.CUT_SHORT, None, ("maximum prompt length",)),
        ),
    ),
    # https://api-docs.deepseek.com/api/create-response and https://api-docs.deepseek.com/quick_start/error_codes
    "deepseek": Kind(
        signs=(
            (Fault.REFUSED, None, ("content exists risk",)),
            (Fault.NO_CREDIT, 402, ("insufficient balance",)),
            (Fault.NO_MODEL, None, ("model not exist",)),
        ),
    ),
    # https://docs.mistral.ai/inference/conversations/responses and https://docs.mistral.ai/resources/error-glossary
    "mistral": Kind(
        keeps_by_key=True,
        signs=(
            (Fault.CUT_SHORT, None, ("prompt_too_long",)),
            (Fault.NOT_ALLOWED, None, ("organization_inactive", "api_tier_pending", "spend_check_denied")),
            (Fault.SPENT, None, ("spending_limit", "spend_limit")),
            (Fault.NO_MODEL, None, ("invalid_model",)),
            (Fault.BUSY, None, ("out_of_capacity",)),
            (Fault.LIMIT, None, ("rate_limited",)),
        ),
    ),
    # https://openrouter.ai/docs/api/api-reference/responses/create-a-response and
    # https://openrouter.ai/docs/api_reference/errors-and-debugging
    "openrouter": Kind(
        keeps_by_key=True,  # it takes the next question to the same company, which has what it kept
        search=excluded_domains,
        signs=(
            (Fault.CUT_SHORT, None, ("max_tokens_exceeded", "string_too_long", "payload_too_large")),
            (Fault.REFUSED, None, ("content_policy_violation", "refusal", "input was flagged")),
            (Fault.TOO_MANY, None, ("in_flight_budget",)),  # what runs now holds the credit, and gives it back
            (Fault.LIMIT, None, ("rate_limit", "rate limit exceeded")),
            (Fault.SPENT, None, ("key_limit", "guardrail_budget", "workspace_budget", "limit exceeded")),
            (Fault.NO_CREDIT, 402, ("payment_required", "openrouter_credits", "token_limit_exceeded")),
            (Fault.SIGNED_OUT, None, ("authentication",)),
            (Fault.NOT_ALLOWED, None, ("permission_denied",)),
            (Fault.NO_MODEL, None, ("not_found", "not a valid model")),
            (Fault.OVERLOADED, None, ("provider_overloaded", "provider_unavailable", "timeout")),
        ),
        # Nobody who trains on what you send, and nobody who would leave out a field he does not know, such as the form
        # of the answer (https://openrouter.ai/docs/guides/routing/provider-selection).
        more={"provider": {"data_collection": "deny", "require_parameters": True}},
    ),
    # https://github.com/ollama/ollama/blob/main/openai/responses.go: "disabled" makes it refuse a question that is too
    # long, where it would drop the start. https://docs.ollama.com/cloud has the names of the models it does not run here.
    "ollama": Kind(more={"truncation": "disabled"}, away=("-cloud", ":cloud")),
    "lm-studio": Kind(),  # https://lmstudio.ai/docs/developer/openai-compat/responses
    "llama-cpp": Kind(),  # https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md
    "openai-compatible": Kind(),
}


def ask(provider: Provider, question: Ask) -> Answer:
    """One request, and the answer in it."""
    kind = KINDS[provider.name]
    if question.searches and not kind.search:
        raise Failed(Fault.NO_SEARCH, "its search cannot be kept off every site rolecrawl never reads")
    if question.model.endswith(kind.away):
        raise Failed(
            Fault.BLOCKED,
            f'"{question.model}" runs on the servers of {provider.label}, and not on this computer, so nothing was sent. '
            "Name a model that you have downloaded.",
        )
    if provider.own_server:
        question = for_own_server(question)
    body = request(provider, question)
    said, read = partial(refused, provider, question), partial(read_answer, provider, question)
    try:
        return ai_http.send(provider, "/responses", body, question, said, read)
    except Failed as e:
        if not provider.own_server or e.fault is not Fault.UNREACHED:
            raise
        words = f"{provider.label} does not answer at {address(provider)}. {provider.start}"
        raise Failed(Fault.BLOCKED, words, said=e.detail) from None


def address(provider: Provider) -> str:
    """Where a server of your own was looked for. What you wrote in ai_url is not repeated, as it can hold a password."""
    return provider.url if provider.url == PROVIDERS[provider.name].url else "the address in ai_url"


def for_own_server(question: Ask) -> Ask:
    """The question for a model of your own: with its form in words, more time, and an answer that fits beside it."""
    form = f"\n\n{FORM}\n{json.dumps(strict(question.schema))}" if question.schema else ""
    most, time = min(question.max_tokens, OWN_MOST), max(question.timeout, OWN_TIME)
    return replace(question, rules=question.rules + form, max_tokens=most, timeout=time)


def length(question: Ask) -> int:
    """The characters of a question."""
    return len(question.rules) + len(question.context) + len(question.prompt)


def request(provider: Provider, question: Ask) -> dict[str, Any]:
    """The body of the request."""
    kind = KINDS[provider.name]
    body: dict[str, Any] = {
        "model": question.model,
        "store": False,
        "max_output_tokens": question.max_tokens if provider.own_server else max(question.max_tokens, ai_http.ROOM),
        "input": [{"role": kind.rules_from, "content": question.rules}, {"role": "user", "content": question.prompt}],
        **kind.more,
    }
    if question.context:
        rules = {"type": "input_text", "text": question.rules}
        context: dict[str, Any] = {"type": "input_text", "text": question.context}
        if (
            TAKES_THE_MARK.match(question.model) and not provider.own_server
        ):  # keep all up to here, and pay for keeping nothing after it
            context["prompt_cache_breakpoint"] = {"mode": "explicit"}
            if "gpt-" in question.model:
                body["prompt_cache_options"] = {"mode": "explicit"}
        body["input"][0]["content"] = [rules, context]
        if kind.keeps_by_key:  # the same for the same rules and evidence, and it says nothing of either
            body["prompt_cache_key"] = hashlib.sha256(f"{question.rules}{question.context}".encode()).hexdigest()[:32]
    if question.effort:
        body["reasoning"] = {"effort": question.effort}
    if question.schema:
        form = {"type": "json_schema", "name": "answer", "strict": True, "schema": strict(question.schema)}
        body["text"] = {"format": form}
    if question.searches and kind.search:
        body |= kind.search(question)
    return body


def refused(provider: Provider, question: Ask, said: ai_http.Refusal) -> Failed:
    """What an error answer means. The codes are the AI's own, and its words are kept for the log alone."""
    words = said.words.lower()
    if provider.own_server and any(sign in f"{said.codes} {words}" for sign in NO_ROOM):
        return no_room(provider, question)
    if provider.own_server and "model" not in words and (said.status in (404, 405) or "unexpected endpoint" in words):
        return Failed(
            Fault.BLOCKED,
            f"{provider.label} does not know the kind of request that rolecrawl sends to {address(provider)}. The address "
            "most often ends in /v1. If it is right, update the server: it has to speak OpenAI's Responses protocol.",
        )
    if TOO_LARGE in words:
        return Failed(Fault.CUT_SHORT, str(said))
    if said.status in (400, 422) and question.effort and ("reasoning" in said.param or EFFORT.search(words)):
        return ai_http.other_effort(question)
    if question.searches and ("not supported with" in words or "support tool use" in words):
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
    if said.status in (404, 503) and any(sign in words for sign in NOBODY):
        return Failed(
            Fault.BLOCKED,
            f"No company on {provider.label} runs {question.model} in the way rolecrawl asks: without training on what "
            "you send, and with its answer in the form asked for. Name another model in config.toml, such as "
            f'"{provider.pick}".',
        )
    return Failed(said.fault((*KINDS[provider.name].signs, *SIGNS)), str(said))


def no_room(provider: Provider, question: Ask, usage: Usage | None = None) -> Failed:
    """The stop for a model of your own that has no room for a question, or CUT_SHORT for a question that is very long."""
    if length(question) // ai_http.TOKEN > OWN_MOST:
        return Failed(Fault.CUT_SHORT, "the question does not fit in its context", usage)
    words = f"{question.model} has too little room in {provider.label} to read a whole question. {provider.room}"
    return Failed(Fault.BLOCKED, words, usage)


def read_answer(provider: Provider, question: Ask, found: Mapping[str, Any]) -> Answer:
    """The answer in a response, or the failure that came in its place with HTTP 200."""
    usage = usage_of(provider, question.model, found)
    status, output = found.get("status"), rows(found.get("output"))
    if status == "failed" or found.get("error"):  # OpenRouter can send the error alone, its status inside it
        failed = refused(provider, question, ai_http.refusal(number(dict_in(found, "error"), "code") or 200, found))
        raise Failed(failed.fault, failed.detail, usage)
    if status == "incomplete":
        why = str(dict_in(found, "incomplete_details").get("reason"))
        raise Failed(Fault.REFUSED if why == "content_filter" else Fault.CUT_SHORT, f"incomplete: {why}", usage)
    if status != "completed":
        raise Failed(Fault.UNREADABLE, f"a response with the status {str(status)[:40]!r}", usage)
    if provider.own_server and usage:
        if 0 < usage.sent + usage.cached < length(question) // SPARSE:
            raise no_room(provider, question, usage)
        if usage.written >= question.max_tokens:
            raise Failed(Fault.CUT_SHORT, "it wrote as much as it may", usage)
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
    if provider.own_server:  # not each takes the thinking of its model out, or leaves the JSON bare
        text = THOUGHTS.sub("", text)
        text = fenced[1] if (fenced := FENCED.match(text)) else text
    if question.searches:
        check_research(question, found, parts, text, usage)
    if not text.strip():
        raise Failed(Fault.UNREADABLE, "an empty answer", usage)
    return Answer(text=text, usage=usage)


def check_research(
    question: Ask, answer: Mapping[str, Any], parts: list[dict[str, Any]], text: str, usage: Usage | None
) -> None:
    """Throw research away that came without a search, or that names a site rolecrawl never reads."""
    if not searches_in(answer):
        raise Failed(Fault.NO_SEARCH, "no search was made", usage)
    wrote = {url for url in written(text) if url not in question.prompt}  # the advert's own can be on one
    found = {
        url if "://" in url else f"https://{url}" for url in {*addresses(rows(answer.get("output")), parts), *wrote}
    }
    if banned := sum(map(never_read, found)):
        raise Failed(Fault.NO_SEARCH, f"{banned} addresses on sites rolecrawl never reads", usage)


def searches_in(found: Mapping[str, Any]) -> int:
    """The searches that were made: opening a page or looking through one is no search.

    OpenRouter's pages do not say whether its answer shows each search, or only how many there were.
    """
    if calls := [row for row in rows(found.get("output")) if row.get("type") in SEARCH_CALLS]:
        return sum(c.get("status") == "completed" and dict_in(c, "action").get("type") == "search" for c in calls)
    return number(dict_in(dict_in(found, "usage"), "server_tool_use_details"), "web_search_requests")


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


def usage_of(provider: Provider, model: str, found: Mapping[str, Any]) -> Usage | None:
    """What the response says it used. Its input counts what was read from the cache and what was stored there."""
    if not (used := dict_in(found, "usage")):
        return None
    details = dict_in(used, "input_tokens_details")
    cached, stored = number(details, "cached_tokens"), number(details, "cache_write_tokens")
    written = number(used, "output_tokens")  # thinking included, but for one
    if KINDS[provider.name].thinks_apart:
        written += number(dict_in(used, "output_tokens_details"), "reasoning_tokens")
    # Only the searches it bills are counted there, so none is no sign that it made none. Without it, count what it did.
    web = dict_in(dict_in(found, "tool_usage"), "web_search")
    return Usage(
        model=model,
        sent=max(0, number(used, "input_tokens") - cached - stored),
        written=written,
        stored=stored,
        cached=cached,
        searches=number(web, "num_requests") if web else searches_in(found),
        usd=0.0 if provider.own_server else cost_said(used),
    )


def cost_said(used: Mapping[str, Any]) -> float | None:
    """What the AI itself says the answer cost, in US dollars, or None when it does not say."""
    if (ticks := amount(used.get("cost_in_usd_ticks"))) is not None:  # xAI
        return ticks / 10_000_000_000
    if (cost := amount(used.get("cost"))) is None:
        return None
    # OpenRouter. With your own key for the company behind it, that is only its fee, and the company bills you the rest.
    return cost + (
        (amount(dict_in(used, "cost_details").get("upstream_inference_cost")) or 0) if used.get("is_byok") else 0
    )


def amount(value: Any) -> float | None:
    """A sum of money, or None for what cannot be one."""
    return float(value) if type(value) in (int, float) and 0 <= value < 1e15 else None
