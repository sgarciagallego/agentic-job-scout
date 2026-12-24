"""Calls to the AI for the review, research and drafting stages.

`claude_backend` in config.toml picks how Claude is reached: "claude-code" (default) is headless Claude Code on your
own login (ai_claude_code.py), and "api" the Anthropic API with a key (ai_anthropic.py). ai.py holds the table of both.

Three kinds of call, the same whatever answers:

- `verdict`: one request, no tools, an answer in the form of a JSON schema. Used to review adverts.
- `writing`: one request, no tools, Markdown back. Used by the writing step of deep research,
  which holds your evidence.
- `research`: the AI may search and read the web and hands back its findings, either as
  Markdown or, given a schema, as a dict matching it.

All three end in `_ask`, the one place that reaches an AI. What it needs is the same for every AI, so it is here: the
budget, the day's count, the cost of each answer and the message for each fault (`WORDS`). An answer in the form of a
schema is checked here too, and asked for once more when it does not fit (`usable`).

Every answer that is billed is priced (data/models.toml) and added to usage.json in your state folder, by month. Once
a month's total reaches `monthly_budget`, or the AI says the credit has run out, calls stop with a BudgetError, which
ends the run instead of failing one advert at a time.

Each `verdict`, `writing` and `research` call counts as one call that day, however many requests it makes, in
usage.json too. Asking once more, when an answer did not fit, is a call of its own. Each is counted before it is made, and once the day's count reaches `max_calls_per_day`, calls stop
with a CallLimitError until midnight (`count_call`).
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from . import ai, ai_anthropic, ai_claude_code, ai_program, common, files, ui
from .common import Config, StateBusyError, config, load_state, update_state
from .settings import SETTINGS

MOST_REQUESTS = 12  # in one research call: each time the AI pauses and goes on, and one reminder to hand its answer in

# What answers in the AI's place, once `demo` has set it to its saved answers. No request is then made or counted.
# A global, as a question can come from any thread of a run.
saved: Callable[[ai.Ask], str] | None = None


class ClaudeError(RuntimeError):
    """A call that came back without a usable answer. Its text is rolecrawl's own, so a note, an alert or a log can hold it.

    `fault` is what went wrong. `said` is what the AI said of it, which can quote what it was sent, a key or a path:
    only the day's file in reviews/ and the file `keep` writes have it.
    """

    def __init__(self, words: str, fault: ai.Fault = ai.Fault.BROKEN, said: str = "") -> None:
        super().__init__(words)
        self.fault, self.said = fault, said


class UnavailableError(ClaudeError):
    """No call will work until something outside this run changes, so there is no point trying the next one.

    Whoever catches it stops the run or pauses the drafting and says why once, instead of
    failing every advert or every card with the same message.
    """


class BudgetError(UnavailableError):
    """No more calls this month: the budget is spent, or the AI says the credit has run out."""


class CallLimitError(BudgetError):
    """No more calls today: the day's count of calls has reached max_calls_per_day."""

    def __init__(self, limit: int) -> None:
        super().__init__(
            f"today's limit of {limit} calls to Claude is reached. Calls start again at midnight, local time, "
            "or raise max_calls_per_day in config.toml."
        )


class SignInError(UnavailableError):
    """The AI can't be reached as you: not signed in, or the key or token was refused."""


class LimitError(UnavailableError):
    """A limit is reached for now: your plan's, one on spending, or one on how many requests the AI's servers take."""


Fault = ai.Fault
# The stop each fault is. Any other is an UnavailableError, or a ClaudeError when it is about one question alone.
KINDS_OF_STOP: dict[ai.Fault, type[ClaudeError]] = {
    Fault.MISSING: SignInError,
    Fault.SIGNED_OUT: SignInError,
    Fault.WAY_IN: SignInError,
    Fault.NOT_ALLOWED: SignInError,
    Fault.NO_CREDIT: BudgetError,
    Fault.SPENT: LimitError,
    Fault.LIMIT: LimitError,
    Fault.BUSY: LimitError,
    Fault.TOO_MANY: LimitError,
}
# What you read for each fault: what happened, and what to do about it. The AI's own words are never in it (`keep`).
WORDS: dict[ai.Fault, str] = {
    Fault.OFF: "No AI is asked while ROLECRAWL_NO_AI is set. Unset it, then try again.",
    Fault.MISSING: "{detail}{kept}",
    Fault.BLOCKED: "{detail}",
    Fault.UNREACHED: "{ai} cannot be reached from this computer. Check that it is online, and that no firewall or proxy is "
    "in the way.",
    Fault.SIGNED_OUT: "{ai} is signed out. To fix it, {row.sign_in}.{unused}",
    Fault.WAY_IN: "The sign-in or key that is set up for {ai} was refused. If a cloud provider, a gateway or your "
    "organisation gives it, the person who looks after that can help. {row.look}{unused}",
    Fault.NOT_ALLOWED: "{ai} does not accept your account for now. {row.look}",
    Fault.NO_CREDIT: "{ai} stopped the request, as the account is out of credit. Add some at {row.money_page}.",
    Fault.SPENT: "{ai} stopped at a limit on spending. Raise it at {row.money_page}, or ask the person who looks after your "
    "organisation's plan. Some of these limits reset by themselves.",
    Fault.LIMIT: "{ai}'s usage limit is reached for now{when}. Calls will work again when it resets.",
    Fault.BUSY: "{ai}'s servers are taking fewer requests for now. This is not your plan's limit. Calls will work again "
    "when it passes.",
    Fault.TOO_MANY: "{ai}, or a gateway on the way to it, takes no more requests for now. Calls will work again when it "
    "does.",
    Fault.NO_MODEL: '{ai} has no model called "{model}", or your account cannot use it. Correct {settings} in config.toml, '
    "or remove {lines} to use the default.",
    Fault.REFUSED: "{ai} declined to answer this one.",
    Fault.CUT_SHORT: "{ai} stopped before it finished, as this one took more than fits in one call.",
    Fault.SLOW: "{ai} took too long to answer, so the call was stopped.",
    Fault.OVERLOADED: "{ai}'s servers had a fault, or were too busy to answer.",
    Fault.DROPPED: "The connection to {ai} was lost before its answer was whole.",
    Fault.UNREADABLE: "{ai}'s answer did not have the form rolecrawl asked for: {wrong}.",
    Fault.USED_TOOLS: "{ai} tried to use a tool where it may use none, so its answer was thrown away.",
    Fault.NO_SEARCH: "{ai} did not search the web, or read a site that rolecrawl never reads, so its answer was thrown "
    "away.",
    Fault.BROKEN: "{ai} reported an error that rolecrawl does not know. What it said is in {file}.",
}
# When a limit resets, as an AI says it: "resets 3:45pm", "resets Mon 12:00am". Nothing else of its words is kept.
RESETS = re.compile(r"\bresets(?:,? (?:at|on|[A-Z][a-z]{2}|\d{1,4}(?::\d\d)?(?:[ap]m)?)(?![\w/]))+")


def wrong_with(failed: ai.Failed) -> str:
    """What is wrong with an answer that cannot be used. An adapter that throws one away does not say."""
    return failed.wrong if isinstance(failed, Misfit) else "it was empty, or not whole"


def explained(provider: ai.Provider, failed: ai.Failed, question: ai.Ask) -> ClaudeError:
    """The error for a fault, in rolecrawl's own words."""
    said = failed.said
    cfg = config() if failed.fault is Fault.NO_MODEL else {}
    named = [key for key in ("review_model", "research_model", "draft_model") if cfg.get(key) == question.model]
    when = RESETS.search(said)
    file = ui.short(keep(provider, said))
    words = WORDS[failed.fault].format(
        ai=provider.label,
        row=provider,
        detail=failed.detail,
        unused=f" {ai_claude_code.KEY_UNUSED}"
        if provider.name == "claude-code" and ai_claude_code.key_unused()
        else "",
        when=f" ({when[0]})" if when else "",
        model=question.model,
        settings=" and ".join(named) or "review_model",
        lines="those lines" if len(named) > 1 else "that line",
        wrong=wrong_with(failed),
        kept=f" What it said is in {file}." if said else "",
        file=file,
    )
    ordinary = ClaudeError if failed.fault in ai.ONE_QUESTION else UnavailableError
    return KINDS_OF_STOP.get(failed.fault, ordinary)(words, failed.fault, said)


def keep(provider: ai.Provider, said: str) -> Path:
    """Write what the AI said to a file of its own, over what it said the time before, and return the file.

    It can quote anything, so nothing else repeats it. It is there for an error that rolecrawl does not know.
    """
    file = common.LOGS / "ai-error.log"
    if said:
        with suppress(OSError):  # the message that this is part of matters more
            files.make_dir(common.LOGS)
            files.write_text(file, f"{datetime.now():%Y-%m-%d %H:%M}, {provider.label} ({provider.name}):\n\n{said}\n")
    return file


def month() -> str:
    return date.today().strftime("%Y-%m")


def spent(when: str | None = None) -> float:
    """US dollars of API use recorded for a month (this one by default)."""
    log: dict[str, dict[str, float]] = load_state("usage.json", {})
    return float(log.get(when or month(), {}).get("usd", 0.0))


def cost(usage: ai.Usage) -> float:
    """What one answer cost in US dollars, from its token counts and data/models.toml."""
    ref = files.reference("models")
    price = ref["models"].get(usage.model) or ref["models"]["default"]
    tokens = (
        usage.sent * price["input"]
        + usage.written * price["output"]
        + usage.stored * price["cache_write"]
        + usage.cached * price["cache_read"]
    )
    return float(tokens / 1_000_000 + usage.searches * ref["web_search"])


def record(usage: ai.Usage | None) -> None:
    """Add one answer's tokens and cost to this month's total in usage.json."""
    if usage is None:
        return
    usd = cost(usage)

    def add(log: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        m = log.setdefault(month(), {})
        for field, zero in (("usd", 0.0), ("calls", 0), ("input_tokens", 0), ("output_tokens", 0)):
            m.setdefault(field, zero)  # a month the day's count started holds only calls_by_day
        m["usd"] = round(m["usd"] + usd, 6)
        m["calls"] += 1
        m["input_tokens"] += usage.sent + usage.stored + usage.cached
        m["output_tokens"] += usage.written
        return log

    # Under the state lock, which also keeps threads apart: a run and the watcher's drafts both add to it.
    try:
        update_state("usage.json", add, {})
    except StateBusyError as e:  # the answer is paid for: keep it, and say the count is short
        logging.getLogger(__name__).warning("usage.json is missing $%.4f of API use: %s", usd, e)


# --- The day's count of calls (decision 0010) ------------------------------------
#
# A day is the local calendar day, as the schedule and you count them. Each count goes in usage.json
# under its month, as calls_by_day; earlier months' counts are dropped when a call is counted.
UNCOUNTED_LIMIT = 3  # calls made while the state lock stayed busy, before calls stop until one is counted
_scope = threading.local()  # this thread's open call: how deep inside one_call, and whether it is counted yet
_uncounted = {"calls": 0}  # calls this process made that the lock kept out of usage.json
_uncounted_lock = threading.Lock()


def today() -> date:
    """The local calendar day. Its own function, so tests can set the date."""
    return date.today()


def calls_limit() -> int:
    """max_calls_per_day, or its default when the settings leave it out; 0 means no limit."""
    return int(config().get("max_calls_per_day", SETTINGS["max_calls_per_day"].default) or 0)


def calls_on(log: dict[str, Any], day: date) -> int:
    """The calls counted on `day` in a usage.json already read."""
    return int(log.get(day.strftime("%Y-%m"), {}).get("calls_by_day", {}).get(day.isoformat(), 0))


def next_midnight() -> float:
    """The start of the next local day, as a time.time() value: when the day's count starts again."""
    return datetime.combine(today() + timedelta(days=1), datetime.min.time()).timestamp()


def calls_resume_at() -> float:
    """When calls start again, as a time.time() value, if today's limit is reached; 0 when it is not.

    Raises what config() or a damaged usage.json raises, so a caller never takes a file it could
    not read for an answer that the limit is lifted.
    """
    limit, day = calls_limit(), today()
    with _uncounted_lock:
        owed = _uncounted["calls"]
    if not limit or calls_on(load_state("usage.json", {}), day) + owed < limit:
        return 0.0
    return next_midnight()


def unreadable(e: ValueError) -> UnavailableError:
    """The stop for a usage.json that cannot be read, so no call can be counted. Names no folder of yours."""
    return UnavailableError(
        f"usage.json in the state folder cannot be read ({e}), so calls to Claude cannot be counted. "
        "Move the file aside, and a new one is started."
    )


def count_call() -> bool:
    """Count one call against today's limit before it is made, or refuse it with CallLimitError.

    The check and the count are one change under the state lock, so a crash after it can only
    over-count. When the lock stays busy, the call goes ahead uncounted and is added to the next
    count; after UNCOUNTED_LIMIT such calls, calls stop until one can be counted. Returns whether
    it was written to usage.json, rather than owed.
    """
    limit, day = calls_limit(), today()
    taken = [0]  # the uncounted calls this count adds, taken under the state lock

    def add(log: dict[str, Any]) -> dict[str, Any]:
        key = day.strftime("%Y-%m")
        for other, m in log.items():  # old days are pruned: only this month's are kept
            if other != key and isinstance(m, dict):
                m.pop("calls_by_day", None)
        days = log.setdefault(key, {}).setdefault("calls_by_day", {})
        if limit and days.get(day.isoformat(), 0) >= limit:
            raise CallLimitError(limit)
        with _uncounted_lock:
            taken[0], _uncounted["calls"] = _uncounted["calls"], 0
        days[day.isoformat()] = days.get(day.isoformat(), 0) + 1 + taken[0]
        return log

    try:
        update_state("usage.json", add, {})
    except StateBusyError as e:
        busy_call(limit, day, e)
        return False
    except ValueError as e:  # usage.json is not JSON
        raise unreadable(e) from e
    except BaseException:  # nothing was saved: the calls taken are still owed
        with _uncounted_lock:
            _uncounted["calls"] += taken[0]
        raise
    return True


def give_back(day: date, in_file: bool) -> None:
    """Take one call off `day`'s count: Claude refused it before doing any work, so it used nothing up.

    Best effort: when the lock stays busy or the file is damaged, the call stays counted, which only over-counts.
    """
    if not in_file:
        with _uncounted_lock:
            _uncounted["calls"] = max(0, _uncounted["calls"] - 1)
        return

    def take(log: dict[str, Any]) -> dict[str, Any]:
        days = log.get(day.strftime("%Y-%m"), {}).get("calls_by_day", {})
        if days.get(day.isoformat(), 0) > 0:
            days[day.isoformat()] -= 1
        return log

    try:
        update_state("usage.json", take, {})
    except (StateBusyError, ValueError) as e:
        logging.getLogger(__name__).warning("a call Claude refused stays counted: %s", e)


def busy_call(limit: int, day: date, e: StateBusyError) -> None:
    """Let a call go ahead uncounted while the state lock stays busy, up to UNCOUNTED_LIMIT of them."""
    try:
        done = calls_on(load_state("usage.json", {}), day)  # read without the lock: saves are whole files
    except ValueError as bad:
        raise unreadable(bad) from bad
    with _uncounted_lock:
        if limit and done + _uncounted["calls"] >= limit:
            raise CallLimitError(limit) from e
        if _uncounted["calls"] >= UNCOUNTED_LIMIT:
            raise UnavailableError(
                f"calls to Claude stopped: {UNCOUNTED_LIMIT} calls could not be counted against max_calls_per_day, "
                "as another rolecrawl process held the shared files. Try again in a minute."
            ) from e
        _uncounted["calls"] += 1
        owed = _uncounted["calls"]
    logging.getLogger(__name__).warning("a call to Claude went uncounted (%d so far): %s", owed, e)


@contextmanager
def one_call() -> Iterator[None]:
    """One call to Claude, however many requests it makes inside: `verdict` and `research` are one each.

    Only a second try, after an answer that did not fit, is a call more (`count_again`).

    It is counted by the first request inside it (`counted_request`), so a call refused before it
    reaches Claude, by the budget or a missing key, is never counted.
    """
    outermost = not getattr(_scope, "depth", 0)
    if outermost:
        _scope.depth, _scope.counted = 0, False
    _scope.depth += 1
    try:
        yield
    finally:
        _scope.depth -= 1


def count_again() -> None:
    """Make the next request a call of its own: it is counted, and refused when the day has no room for it."""
    _scope.counted = False


@contextmanager
def counted_request() -> Iterator[None]:
    """Count a request to Claude just before it is made, unless the call it belongs to is counted already.

    `_ask`, the only place that reaches an AI, uses it. So a new kind of call that forgets `one_call`
    is still counted, once for each request. When the request that counted the call is refused with
    no work done (signed out, the plan's limit, no credit, no `claude` command), the count is given
    back: an outage never uses up the day.
    """
    inside = getattr(_scope, "depth", 0) > 0
    if inside and _scope.counted:
        yield
        return
    day = today()
    in_file = count_call()
    if inside:
        _scope.counted = True
    try:
        yield
    except ai.Failed as e:
        if e.fault not in ai.ONE_QUESTION:
            give_back(day, in_file)
            if inside:
                _scope.counted = False
        raise


def take_keys() -> None:
    """Make the calls still to come use the keys that os.environ has now, in place of those the watcher started with."""
    for name in files.ENV_NAMES:
        ai_program.ENV.pop(name, None)
        if name in os.environ:
            ai_program.ENV[name] = os.environ[name]
    kept = ai_claude_code.claude_env(ai_program.ENV)
    ai_claude_code.CC_ENV.clear()
    ai_claude_code.CC_ENV.update(kept)
    ai_anthropic.forget_key()


# --- The form of an answer ------------------------------------------------------
#
# What a schema here can say: "type", "properties", "required", "items", "enum" and "description", which every AI's own
# check of an answer takes (a test pins it). Some AIs check nothing, so each answer is held to its schema here.
KINDS: dict[str, tuple[type, str]] = {
    "object": (dict, "an object"),
    "array": (list, "a list"),
    "string": (str, "text"),
    "boolean": (bool, "true or false"),
}
ONCE_MORE = "An earlier answer to this could not be used: {}. Answer again, in full and in the form you were given."


class Misfit(ai.Failed):
    """An answer in another form than the one asked for. `wrong` says how, and quotes nothing of the answer."""

    def __init__(self, wrong: str) -> None:
        super().__init__(Fault.UNREADABLE)
        self.wrong = wrong


def fitted(value: Any, schema: Mapping[str, Any], name: str = "it") -> Any:
    """`value` as the schema wants it, or Misfit. A choice in other letters is given the schema's spelling."""
    kind, called = KINDS[schema["type"]]
    if not isinstance(value, kind):
        raise Misfit(f"{name} is not {called}")
    if choices := schema.get("enum"):
        same = [choice for choice in choices if choice.casefold() == str(value).strip().casefold()]
        if not same:
            raise Misfit(f"{name} is none of its choices")
        return same[0]
    if isinstance(value, list):
        return [fitted(part, schema["items"], f"number {n} of {name}") for n, part in enumerate(value, 1)]
    if not isinstance(value, dict):
        return value
    if missing := [key for key in schema.get("required", ()) if key not in value]:
        raise Misfit(f"{name} has no {', '.join(missing)}")
    parts = schema.get("properties", {})
    return {key: fitted(part, parts[key], key) if key in parts else part for key, part in value.items()}


def usable(text: str, schema: Mapping[str, Any] | None) -> Any:
    """The answer that `text` holds: the text itself, or with a schema its JSON in that form. Misfit when it is neither."""
    if not text.strip():
        raise Misfit("it is empty")
    if not schema:
        return text
    try:
        found = json.loads(text)
    except ValueError:
        raise Misfit("it is not JSON") from None  # its own message can hold a part of the answer
    return fitted(found, schema)


def backend() -> str:
    b = str(config().get("claude_backend", "claude-code"))
    if b not in ("claude-code", "api"):
        raise ClaudeError(f'claude_backend must be "claude-code" or "api", not {b!r}')
    return b


def within_budget() -> None:
    """Refuse a request that would be billed once the month's total has reached monthly_budget."""
    budget = float(config().get("monthly_budget") or 0)
    if budget and spent() >= budget:
        raise BudgetError(
            f"this month's API use has reached monthly_budget (${budget:.2f}). Calls start again next month, "
            "or raise monthly_budget in config.toml."
        )


def _ask(question: ai.Ask) -> Any:
    """The answer to one question: Markdown, or a dict in the form of its schema.

    It takes one request, or as many as the AI needs to finish. An answer in another form is asked for once more, told
    what was wrong with it, which counts as another call. With no room left for it in the day, you hear of that limit.
    Each request is refused when the month's budget is spent, counted just before it is made, and its cost recorded
    when it answers, whether or not the answer can be used.
    """
    if saved:
        return usable(saved(question), question.schema)
    provider = ai.PROVIDERS["anthropic" if backend() == "api" else "claude-code"]
    asked = question
    for _ in range(MOST_REQUESTS):
        if provider.billed:
            within_budget()
        try:
            with counted_request():
                answer = ai.ask(provider, asked)
            record(answer.usage)
            if answer.unfinished is None:
                return usable(answer.text, question.schema)
        except ai.Failed as e:
            record(e.usage)
            if e.fault is not Fault.UNREADABLE or not question.schema or asked.prompt != question.prompt:
                raise explained(provider, e, question) from None  # a log would show the AI's words with it
            asked = replace(question, prompt=f"{question.prompt}\n\n{ONCE_MORE.format(wrong_with(e))}")
            count_again()
        else:
            asked = replace(asked, so_far=answer.unfinished)
    raise explained(provider, ai.Failed(Fault.CUT_SHORT), question)


@one_call()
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
    question = ai.Ask(
        rules=rules,
        prompt=prompt,
        context=context,
        schema=schema,
        model=model,
        effort=effort or "",
        max_tokens=max_tokens,
        timeout=timeout,
    )
    found: dict[str, Any] = _ask(question)
    return found


@one_call()
def writing(
    rules: str, prompt: str, *, model: str, effort: str | None = None, max_tokens: int = 16000, timeout: float = 600
) -> str:
    """Markdown from one request with no tools, as `verdict` runs: the AI can search, fetch and run nothing.

    For a prompt that holds your own data beside text from outside, so nothing in that text
    can get the AI to send your data anywhere (decision 0010).
    """
    text: str = _ask(
        ai.Ask(rules=rules, prompt=prompt, model=model, effort=effort or "", max_tokens=max_tokens, timeout=timeout)
    )
    return text


@one_call()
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

    `timeout` applies to the Claude Code backend; the SDK has its own.
    """
    found: dict[str, Any] | str = _ask(
        ai.Ask(
            rules=rules,
            prompt=prompt,
            schema=schema,
            searches=max_searches,
            model=model,
            effort=effort or "",
            max_tokens=max_tokens,
            timeout=timeout,
        )
    )
    return found


def out_of_reach(cfg: Config, settings: Iterable[str]) -> UnavailableError | None:
    """Why a piece of work cannot start yet, or None once Claude answers: one short question to each model it needs.

    `settings` are the settings that name those models. The watcher asks when a pause is over, before it moves a card,
    so a reason that lasts for days writes nothing in the vault. The question holds nothing of yours, and a refused
    one is not counted, as for any call.
    """
    models = [str(cfg.get(key) or cfg["review_model"]) for key in settings]
    for model in dict.fromkeys(models):
        try:
            writing(
                "Answer with the word OK, and nothing else.", "Do you answer?", model=model, max_tokens=64, timeout=120
            )
        except UnavailableError as e:
            return e
        except (Exception, SystemExit) as e:  # noqa: BLE001 - an ordinary failure: the work itself meets and reports it
            logging.getLogger(__name__).info("a question to see whether Claude answers failed: %s", type(e).__name__)
    return None
