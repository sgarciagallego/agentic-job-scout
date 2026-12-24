"""Calls to Claude for the review and research stages, through one of two backends.

`claude_backend` in config.toml picks it:

- "claude-code" (default): headless Claude Code (`claude -p`) on your own login. Uses the
  Claude plan you already have (Pro, Max, Team), with no API key and no extra bill. ANTHROPIC_API_KEY
  and ANTHROPIC_AUTH_TOKEN are never passed to it, whatever set them (`claude_env`). A cloud provider
  set up in your environment, or your organisation's managed settings, can still choose what it bills.
- "api": the Anthropic API through the official `anthropic` SDK. Needs the SDK installed
  (`pip install anthropic`, or the `api` extra) and a key in `ANTHROPIC_API_KEY`, which
  every command loads from the `env` file in your settings folder (`files.load_env`) unless
  it is already set. Billed per token by the Claude Console, separately from any claude.ai plan.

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

On both backends, each `verdict` and `research` call counts as one call that day, however many
requests it makes, in usage.json too. It is counted before it is made, and once the day's count
reaches `max_calls_per_day`, calls stop with a CallLimitError until midnight (`count_call`).
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any

from . import files
from .common import NEVER_READ, NEVER_READ_NAMES, Config, StateBusyError, config, load_state, update_state
from .settings import SETTINGS

# The short names that `review_model` and the other model settings take, as the API's own model IDs.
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


class RenewingError(UnavailableError):
    """Another Claude Code was renewing the sign-in at that moment, which is over in a few seconds."""


# What Claude says when it fails: the reason, the HTTP status that means it, and words that do, in lower case. The first
# that fits counts. Anthropic lists Claude Code's texts at https://code.claude.com/docs/en/errors and the API's at
# https://platform.claude.com/docs/en/api/errors. They change often, so each entry is the part that has stayed the
# same, and none holds an apostrophe, which can be curly.
SIGNS: tuple[tuple[str, int | None, tuple[str, ...]], ...] = (
    ("", None, ("context limit reached",)),  # one long prompt, and no limit on the account
    ("disk full", None, ("disk that holds the claude code config",)),
    ("renewing", None, ("another claude code process",)),
    ("needs credits", None, ("usage credits required", "requires usage credits", "uses usage credits")),
    ("no credit", 402, ("credit balance is too low", "credit balance too low", "billing_error")),
    (
        "refused",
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
        "set up",  # what signs Claude Code in is a cloud provider, a gateway, an organisation or a script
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
        "signed out",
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
    ("set up", 401, ()),  # in words that are new here: they may not come from Claude at all
    ("busy", None, ("temporarily limiting requests",)),
    ("on the way", None, ("request rejected (429)", "spend limit unavailable")),  # a provider, a gateway or a proxy
    (
        "spent",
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
    ("limit", None, ("hit your", "usage limit", "limit reached", "rate_limit_error", "rate limit")),
    ("on the way", 429, ()),
)


def unavailable(message: str, status: int | None = None) -> UnavailableError | None:
    """The reason no call will work, or None when it's an ordinary failure.

    It is read from the error's text, and from the HTTP `status` of the answer where that has one. So a text
    reworded since still gives a reason.
    """
    low, said = message.lower(), message[:200]
    why = next((r for r, code, signs in SIGNS if (code and code == status) or any(sign in low for sign in signs)), "")
    if not why:
        return None
    api = backend() == "api"
    sign_in = (
        "set ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN where rolecrawl runs"
        if api
        else "run `claude` where rolecrawl runs and sign in, or renew CLAUDE_CODE_OAUTH_TOKEN with `claude setup-token`"
    )
    look = (
        "Look at your organisation in the Claude Console."
        if api
        else "Run `claude` where rolecrawl runs to see why, or sign in there with another account."
    )
    unused = f" {KEY_UNUSED}" if not api and key_unused() else ""
    error, words = {
        "disk full": (
            UnavailableError,
            (
                "Claude Code could not renew its sign-in, as the disk with its settings folder is full, or your quota there is "
                "used up. Delete files you no longer need on that disk. Signing in again does not help."
            ),
        ),
        "renewing": (
            RenewingError,
            (
                "Claude Code could not renew its sign-in, as another Claude Code was renewing it. That is over in a minute. "
                "If it goes on, close the other Claude Code windows, or run `claude` where rolecrawl runs and sign in again."
            ),
        ),
        "needs credits": (
            UnavailableError,
            (
                f"Your Claude plan does not include this model without usage credits ({said}). Turn them on in Claude Code "
                "with /usage-credits, or name another model in config.toml."
            ),
        ),
        "no credit": (
            BudgetError,
            f"Anthropic stopped the request because the account is out of credit ({said}).",
        ),
        "refused": (SignInError, f"Claude does not accept your account for now ({said}). {look}"),
        "set up": (
            SignInError,
            (
                f"Claude could not be used with the sign-in or key that is set up ({said}). Do what those words say, where "
                "rolecrawl runs. If a cloud provider, a gateway or your organisation is in between, the person who looks "
                f"after that can help.{unused}"
            ),
        ),
        "signed out": (SignInError, f"Claude is signed out. To fix it, {sign_in}.{unused}"),
        "busy": (
            LimitError,
            (
                "Claude's servers are taking fewer requests for now. This is not your plan's limit. "
                "Calls will work again when it passes."
            ),
        ),
        "on the way": (
            LimitError,
            (
                f"Claude, or a gateway on the way to it, takes no more requests for now ({said}). "
                "Calls will work again when it does."
            ),
        ),
        "spent": (
            LimitError,
            (
                f"Claude stopped at a limit on spending ({said}). Someone has to raise that limit or add credits, "
                "unless the message says when it resets."
            ),
        ),
        "limit": (
            LimitError,
            f"Claude's usage limit is reached for now ({said}). Calls will work again when it resets.",
        ),
    }[why]
    return error(words)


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
        m = log.setdefault(month(), {})
        for field, zero in (("usd", 0.0), ("calls", 0), ("input_tokens", 0), ("output_tokens", 0)):
            m.setdefault(field, zero)  # a month the day's count started holds only calls_by_day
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

    `create` and `_claude_code`, the only places that reach Claude, both use it. So a new kind of
    call that forgets `one_call` is still counted, once for each request. When the request that
    counted the call is refused with no work done (signed out, the plan's limit, no credit, no
    `claude` command), the count is given back: an outage never uses up the day.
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
    except UnavailableError:
        give_back(day, in_file)
        if inside:
            _scope.counted = False
        raise


def create(**request: Any) -> Any:
    """One API request: refused when the month's budget is spent, and its cost recorded when it answers."""
    budget = float(config().get("monthly_budget") or 0)
    if budget and spent() >= budget:
        raise BudgetError(
            f"this month's API use has reached monthly_budget (${budget:.2f}). Calls start again next month, "
            "or raise monthly_budget in config.toml."
        )
    api = client()  # a missing key or package stops here, before the call is counted
    with counted_request():
        try:
            resp = api.beta.messages.create(**request)
        except Exception as e:
            if stop := unavailable(str(e), getattr(e, "status_code", None)):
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
        raise ClaudeError('claude_backend is "api" but neither ANTHROPIC_API_KEY nor ANTHROPIC_AUTH_TOKEN is set')
    stop_if_off()
    return anthropic.Anthropic(max_retries=3, timeout=600)


def stop_if_off() -> None:
    """Refuse to go on to Claude while ROLECRAWL_NO_AI is set. The tests set it, so one that forgets a fake stops here."""
    if os.environ.get("ROLECRAWL_NO_AI"):
        raise UnavailableError("No AI is asked while ROLECRAWL_NO_AI is set. Unset it, then try again.")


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


def node_dirs() -> list[str]:
    """nvm's newest Node bin folder, off Windows only: nvm for Windows keeps a different layout."""
    return [] if sys.platform == "win32" else newest_node(nvm_dir())


# A scheduled run and the watcher start with a bare PATH. Add the newest Node from nvm, if that's where it
# is: an npm install of Claude Code puts `claude` in that folder, and the prose check runs `node` from it.
# Claude Code's own hooks and plugins no longer run in rolecrawl's calls (CC_SETTINGS, decision 0011).
_node = node_dirs()
# ROLECRAWL_HEADLESS marks every claude -p this starts, so the project's own Claude Code hooks
# (.claude/hooks/) do nothing inside it. Without it, a headless run in this folder fires the Stop
# hook, which runs the tests, which can start more headless runs, without end.
ENV = dict(
    os.environ,
    PATH=os.pathsep.join([*_node, os.environ.get("PATH", "/usr/bin:/bin")]),
    ROLECRAWL_HEADLESS="1",
)


# The two credentials Claude Code takes from the environment ahead of your plan and CLAUDE_CODE_OAUTH_TOKEN:
# the bearer token second and the key third, "In non-interactive mode (`-p`), the key is always used when
# present" (https://code.claude.com/docs/en/authentication.md#authentication-precedence). Neither is passed to
# it, whatever set it. First in that order are the cloud providers (CLAUDE_CODE_USE_BEDROCK and the like): they
# are passed through, as your own setup. An apiKeyHelper or env block in your user settings is never read
# (CC_COMMON's --setting-sources project); managed settings still apply.
API_CREDENTIALS = ("ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY")
# Where a withheld token was meant to go. With only the address set, "Requests still route through the gateway,
# but a saved claude.ai login remains the active credential" (https://code.claude.com/docs/en/llm-gateway.md),
# so your sign-in would be sent to it. They are left out with the token, and kept when no token was set.
GATEWAY = ("ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS")
KEY_UNUSED = (
    "You have an API key or token set, which Claude Code is not given. "
    'To use it with the Anthropic API, set claude_backend = "api" in config.toml.'
)


def claude_env(env: dict[str, str]) -> dict[str, str]:
    """`env` for a claude -p: your memory, CLAUDE.md files, git status and @file expansion off, and sign-in as it was.

    ANTHROPIC_API_KEY and ANTHROPIC_AUTH_TOKEN are left out, and with either of them set, the gateway address and
    headers meant for it too. So Claude Code signs in with your login or CLAUDE_CODE_OAUTH_TOKEN, unless a cloud
    provider in your environment or your managed settings say otherwise. What each variable turns off, and
    where Claude Code documents it, is in docs/development/decisions/0011-claude-code-carries-only-what-rolecrawl-sends.md.
    """
    token = any(env.get(name) for name in API_CREDENTIALS)
    left_out = {"CLAUDE_CODE_PLUGIN_DIRS", *API_CREDENTIALS, *(GATEWAY if token else ())}
    kept = {k: v for k, v in env.items() if k not in left_out}  # plugins named in your environment, and the above
    off = (
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY",
        "CLAUDE_CODE_DISABLE_CLAUDE_MDS",
        "CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS",
        "CLAUDE_CODE_DISABLE_ATTACHMENTS",  # an @path in an advert stays text, never a file's contents
    )
    return kept | dict.fromkeys(off, "1")


def key_unused() -> bool:
    """Whether ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN is set, which Claude Code is never given: from the key file or not."""
    return any(os.environ.get(name) for name in API_CREDENTIALS)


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
# A * after a name is the text between two dots, so glassdoor.co.* is every such country and never glassdoor.example.com.
CC_SITES = [*BLOCKED, *(f"{name}.{ending}" for name in NEVER_READ_NAMES for ending in ("*", "co.*", "com.*"))]
CC_BLOCKED = [rule for d in CC_SITES for rule in (f"WebFetch(domain:{d})", f"WebFetch(domain:*.{d})")]
CC_WEB = ["--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch", "WebFetch", "--disallowedTools", *CC_BLOCKED]
# The most turns one research call takes on Claude Code (decision 0010), light or deep. It is a brake on
# a call that loops, set well above what a research should need; it is no budget. A call that reaches it
# ends as an ordinary error, so that research fails and the rest carries on.
MAX_TURNS = 50


def _read_answer(r: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    """Claude Code's JSON answer, or the error it reports: a stop when no call can work, else a ClaudeError."""
    try:
        out: dict[str, Any] = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        said = (r.stderr or r.stdout).strip()[:200]
        raise unavailable(said) or ClaudeError(f"Claude Code answered with something unreadable ({said})") from e
    if out.get("subtype") == "error_max_turns":
        raise ClaudeError(f"Claude used all {MAX_TURNS} of its turns before it finished, so this call stopped.")
    if out.get("is_error"):
        said = str(out.get("result") or "Claude Code reported an error")[:300]
        raise unavailable(said, out.get("api_error_status")) or ClaudeError(said)
    return out


MISSING = (
    'Claude Code (the `claude` command) is missing where rolecrawl runs. Install it, or set claude_backend = "api".'
)


def claude_program() -> str:
    """The full path of the `claude` command, searched for on ENV's PATH, or a stop that says what to install.

    On Windows an npm install gives only claude.cmd, which Windows runs through cmd.exe and its shell rules,
    with no escaping from Python: the --json-schema argument holds quotes and braces. So that stops too.
    One in the folder you started in is passed over (files.program_path).
    """
    found = files.program_path("claude", ENV["PATH"])
    if found:
        return found
    if only := files.cmd_only("claude", ENV["PATH"]):
        raise SignInError(
            f"Claude Code here is an npm install. {only}"
            "Install Claude Code with its Windows installer, which gives claude.exe: irm https://claude.ai/install.ps1 | iex"
        )
    raise SignInError(MISSING)


RENEW_WAIT = 5.0  # seconds before the one more try, once another Claude Code was renewing the sign-in


def _claude_code(args: list[str], prompt: str, schema: dict[str, Any] | None, timeout: float) -> dict[str, Any] | str:
    # The answer is read inside the count too: a refusal found there gives the count back (counted_request).
    with counted_request():
        # By its full path, found for each call. On Windows a bare name finds only an .exe.
        cmd = [claude_program(), "-p", "--output-format", "json", *args, *CC_COMMON]
        if schema:
            cmd += ["--json-schema", json.dumps(schema)]
        for wait in (RENEW_WAIT, 0.0):
            # A new, empty folder readable by you alone, in the system's temporary folder: no CLAUDE.md, AGENTS.md,
            # hooks or memory of the folder rolecrawl started in, or of any folder above it, reaches Claude. Made
            # only once the call is counted, so a call the day's limit stops leaves no folder behind.
            stop_if_off()
            cwd = tempfile.mkdtemp(prefix="rolecrawl-claude-")
            # check=False: a failure is read from the JSON on stdout, which has the useful message.
            try:
                r = subprocess.run(
                    cmd,
                    input=prompt,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",  # Claude Code speaks UTF-8; Windows' own code page would garble the answer
                    errors="replace",
                    timeout=timeout,
                    env=CC_ENV,
                    cwd=cwd,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                # Its own message holds the whole command, prompt included, which must never reach a note or an alert.
                raise ClaudeError(f"Claude took longer than {timeout / 60:.0f} minutes to answer.") from None
            except FileNotFoundError:  # removed between finding it and starting it
                raise SignInError(MISSING) from None
            finally:  # after a timeout too: subprocess.run has ended the call by then
                shutil.rmtree(cwd, ignore_errors=True)
            try:
                out = _read_answer(r)
                break
            except RenewingError as e:  # rolecrawl starts three calls at once, so the other one can be its own
                if not wait:
                    raise UnavailableError(str(e)) from None
                time.sleep(wait)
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


@one_call()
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

    Structured outputs can't be combined with the citations web search adds, so a schema
    is enforced through a strict `submit` tool that Claude calls once it's done.
    `timeout` applies to the Claude Code backend; the SDK has its own.
    """
    if backend() == "claude-code":
        args = ["--model", model, *CC_WEB, "--max-turns", str(MAX_TURNS), "--append-system-prompt", rules]
        return _claude_code(args, prompt, schema, timeout)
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
