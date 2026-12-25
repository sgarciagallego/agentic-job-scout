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
budget, the day's count, the cost of each answer and the message for each fault.

Every answer that is billed is priced (data/models.toml) and added to usage.json in your state folder, by month. Once
a month's total reaches `monthly_budget`, or the AI says the credit has run out, calls stop with a BudgetError, which
ends the run instead of failing one advert at a time.

Each `verdict`, `writing` and `research` call counts as one call that day, however many requests it makes, in
usage.json too. It is counted before it is made, and once the day's count reaches `max_calls_per_day`, calls stop
with a CallLimitError until midnight (`count_call`).
"""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Any

from . import ai, ai_anthropic, ai_claude_code, ai_program, files
from .common import Config, StateBusyError, config, load_state, update_state
from .settings import SETTINGS

MOST_REQUESTS = 12  # in one research call: each time the AI pauses and goes on, and one reminder to hand its answer in

# What answers in the AI's place, once `demo` has set it to its saved answers. No request is then made or counted.
# A global, as a question can come from any thread of a run.
saved: Callable[[ai.Ask], str] | None = None


class ClaudeError(RuntimeError):
    """A call that came back without a usable answer."""


class UnavailableError(ClaudeError):
    """No call will work until something outside this run changes, so there is no point trying the next one.

    Whoever catches it stops the run or pauses the drafting and says why once, instead of
    failing every advert or every card with the same message.
    """


class BudgetError(UnavailableError):
    """No more calls this month: the budget is spent, or Anthropic says the credit has run out."""


class CallLimitError(BudgetError):
    """No more calls today: the day's count of calls has reached max_calls_per_day."""

    def __init__(self, limit: int) -> None:
        super().__init__(
            f"today's limit of {limit} calls to Claude is reached. Calls start again at midnight, local time, "
            "or raise max_calls_per_day in config.toml."
        )


class SignInError(UnavailableError):
    """Claude can't be reached as you: not signed in, or the key or token was refused."""


class LimitError(UnavailableError):
    """A limit is reached for now: your plan's, one on spending, or one on how many requests Claude's servers take."""


def explained(provider: ai.Provider, failed: ai.Failed) -> ClaudeError:
    """The error for a fault, with the message you read: what happened, and what to do about it."""
    ai_, said = provider.label, failed.detail[:200]
    unused = f" {ai_claude_code.KEY_UNUSED}" if provider.program and ai_claude_code.key_unused() else ""
    error, words = {
        ai.Fault.OFF: (UnavailableError, "No AI is asked while ROLECRAWL_NO_AI is set. Unset it, then try again."),
        ai.Fault.MISSING: (SignInError if provider.program else ClaudeError, failed.detail),
        ai.Fault.BLOCKED: (UnavailableError, failed.detail),
        ai.Fault.SIGNED_OUT: (SignInError, f"{ai_} is signed out. To fix it, {provider.sign_in}.{unused}"),
        ai.Fault.WAY_IN: (
            SignInError,
            (
                f"{ai_} could not be used with the sign-in or key that is set up ({said}). Do what those words say, where "
                "rolecrawl runs. If a cloud provider, a gateway or your organisation is in between, the person who looks "
                f"after that can help.{unused}"
            ),
        ),
        ai.Fault.NOT_ALLOWED: (SignInError, f"{ai_} does not accept your account for now ({said}). {provider.look}"),
        ai.Fault.NO_CREDIT: (
            BudgetError,
            f"Anthropic stopped the request because the account is out of credit ({said}).",
        ),
        ai.Fault.SPENT: (
            LimitError,
            (
                f"{ai_} stopped at a limit on spending ({said}). Someone has to raise that limit or add credits, "
                "unless the message says when it resets."
            ),
        ),
        ai.Fault.LIMIT: (
            LimitError,
            f"{ai_}'s usage limit is reached for now ({said}). Calls will work again when it resets.",
        ),
        ai.Fault.BUSY: (
            LimitError,
            (
                f"{ai_}'s servers are taking fewer requests for now. This is not your plan's limit. "
                "Calls will work again when it passes."
            ),
        ),
        ai.Fault.TOO_MANY: (
            LimitError,
            (
                f"{ai_}, or a gateway on the way to it, takes no more requests for now ({said}). "
                "Calls will work again when it does."
            ),
        ),
        ai.Fault.NO_MODEL: (
            UnavailableError,
            (
                f"Your Claude plan does not include this model without usage credits ({said}). Turn them on in Claude Code "
                "with /usage-credits, or name another model in config.toml."
            ),
        ),
    }.get(failed.fault, (ClaudeError, failed.detail))
    return error(words)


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


def _ask(question: ai.Ask) -> str:
    """The answer to one question, in one request or as many as the AI needs to finish it.

    Each request is refused when the month's budget is spent, counted just before it is made, and its cost recorded
    when it answers, whether or not the answer can be used.
    """
    if saved:
        return saved(question)
    provider = ai.PROVIDERS["anthropic" if backend() == "api" else "claude-code"]
    for _ in range(MOST_REQUESTS):
        if provider.billed:
            within_budget()
        try:
            with counted_request():
                answer = ai.ask(provider, question)
        except ai.Failed as e:
            record(e.usage)
            raise explained(provider, e) from e
        record(answer.usage)
        if answer.unfinished is None:
            return answer.text
        question = replace(question, so_far=answer.unfinished)
    raise ClaudeError("research stopped before it finished")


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
    found: dict[str, Any] = json.loads(_ask(question))
    return found


@one_call()
def writing(
    rules: str, prompt: str, *, model: str, effort: str | None = None, max_tokens: int = 16000, timeout: float = 600
) -> str:
    """Markdown from one request with no tools, as `verdict` runs: the AI can search, fetch and run nothing.

    For a prompt that holds your own data beside text from outside, so nothing in that text
    can get the AI to send your data anywhere (decision 0010).
    """
    return _ask(
        ai.Ask(rules=rules, prompt=prompt, model=model, effort=effort or "", max_tokens=max_tokens, timeout=timeout)
    )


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
    text = _ask(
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
    if not schema:
        return text
    found: dict[str, Any] = json.loads(text)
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
