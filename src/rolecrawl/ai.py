"""The AIs rolecrawl can use: a row for each, and the question, the answer and the faults they all share.

llm.py puts each question here, through `ask`. The module named in the AI's row (`adapter`) turns it into what that
AI takes, and turns what comes back into an `Answer` or a `Failed`. So everything after that is the same for every AI.

This module starts nothing and imports nothing of rolecrawl's, so any other module can read the table.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from importlib import import_module
from typing import Any


class Fault(Enum):
    """Why an AI gave no answer. llm.py turns each into an error with a message of rolecrawl's own (`llm.WORDS`)."""

    OFF = "calls are switched off"  # ROLECRAWL_NO_AI is set, as the tests set it
    MISSING = "its program, package or key is not here"  # `detail` says what to do, in rolecrawl's own words
    BLOCKED = "something has to be put right first"  # for what an adapter knows the words for: they are in `detail`
    UNREACHED = "nothing answers at its address, or there is no network"
    SIGNED_OUT = "the sign-in, key or token was refused"
    WAY_IN = "a cloud provider, a gateway or an organisation in between refused it"
    NOT_ALLOWED = "the account is not accepted"  # signing in again does not help
    NO_CREDIT = "the account is out of money"
    SPENT = "a limit on spending is reached, which someone has to raise"
    LIMIT = "the plan is at its limit, which resets by itself"
    BUSY = "its servers are busy, whatever your plan is"
    TOO_MANY = "too many requests, and nothing says whose limit it is"
    NO_MODEL = "it does not have this model, or the account cannot use it"
    REFUSED = "it declined this one"
    CUT_SHORT = "it ran out of turns or tokens"
    SLOW = "it took too long"
    OVERLOADED = "its servers failed, or had no room"
    DROPPED = "the connection was lost before the answer was whole"
    UNREADABLE = "an empty answer, or one in another form"
    USED_TOOLS = "it tried a tool where it may use none"
    NO_SEARCH = "research without a search, or from a site rolecrawl never reads"
    BROKEN = "any other failure"


# These are about one question alone. With any other, no call will work until something changes, and none was used up.
ONE_QUESTION = frozenset(
    {
        Fault.REFUSED,
        Fault.CUT_SHORT,
        Fault.SLOW,
        Fault.OVERLOADED,
        Fault.DROPPED,
        Fault.UNREADABLE,
        Fault.USED_TOOLS,
        Fault.NO_SEARCH,
        Fault.BROKEN,
    }
)


# What an AI says when it fails: a fault, the HTTP status that means it, and words that do, in lower case.
Signs = tuple[tuple[Fault, int | None, tuple[str, ...]], ...]


def fault_in(said: str, status: int | None, signs: Signs) -> Fault:
    """The first fault whose status or words are there. With none, OVERLOADED for a server's own error, or BROKEN."""
    low = said.lower()
    other = Fault.OVERLOADED if status and status >= 500 else Fault.BROKEN
    return next((f for f, code, words in signs if (code and code == status) or any(w in low for w in words)), other)


@dataclass(frozen=True, kw_only=True)
class Usage:
    """What one request used, in tokens. `cached` were read again and `stored` kept for reuse: `sent` has neither."""

    model: str  # the one it is priced as
    sent: int = 0
    written: int = 0
    stored: int = 0
    cached: int = 0
    searches: int = 0


class Failed(Exception):  # noqa: N818 - what an adapter reports; llm.py makes the error you see from it
    """No answer, and why. `usage` is what was paid for anyway.

    `detail` is what the AI said, which nobody is shown, as it can quote anything (llm.explained). For MISSING and
    BLOCKED it is what you read, in rolecrawl's own words, and `said` is what a package or program said. Neither ever
    holds a key, the question or an answer.
    """

    def __init__(self, fault: Fault, detail: str = "", usage: Usage | None = None, *, said: str = "") -> None:
        super().__init__(detail)
        self.fault, self.detail, self.usage = fault, detail, usage
        self.said = said if fault in (Fault.MISSING, Fault.BLOCKED) else detail  # for ai-error.log alone


@dataclass(frozen=True, kw_only=True)
class Ask:
    """One question. Each adapter decides how each part is sent."""

    rules: str
    prompt: str
    model: str
    context: str = ""  # the same for every advert of a run, for an AI that can keep it between calls
    schema: Mapping[str, Any] | None = None  # the form of the answer; None asks for Markdown
    searches: int = 0  # the most web searches it may make; 0 means no tool of any kind
    effort: str = ""
    max_tokens: int = 16000
    timeout: float = 240  # seconds
    so_far: Any = None  # the `unfinished` of the answer before, to go on from


@dataclass(frozen=True, kw_only=True)
class Answer:
    """What came back. llm.py reads the JSON from `text`, so every AI is held to the same form.

    `unfinished` is set when the AI stopped half way and can go on. It is the adapter's own, and comes back to it
    in the `so_far` of the same question.
    """

    text: str = ""
    usage: Usage | None = None
    unfinished: Any = None


@dataclass(frozen=True, kw_only=True)
class Provider:
    """One row: what rolecrawl knows about an AI without asking it."""

    name: str
    label: str  # in a sentence: "Claude is signed out."
    adapter: str  # the module that speaks to it
    program: str = ""  # its command, when it is reached through a program
    program_name: str = ""  # what its maker calls that program
    install: str = ""  # what to do when the program is not here
    on_windows: str = ""  # what to do when Windows has it only as a .cmd file, which rolecrawl never starts
    billed: bool = False  # each call costs money, so monthly_budget and the prices apply
    sign_in: str = ""  # how to sign in, to follow "To fix it,"
    look: str = ""  # where to see why an account or a way in is not accepted
    keys: tuple[str, ...] = ()  # the variables that hold its key or token. No program is given any of them (all_keys)
    money_page: str = ""  # where to add credit or raise a limit, to follow "at"


PROVIDERS = {
    row.name: row
    for row in (
        Provider(
            name="claude-code",
            label="Claude",
            adapter="ai_claude_code",
            program="claude",
            program_name="Claude Code",
            install='Install it, or set claude_backend = "api".',
            on_windows="Install Claude Code with its Windows installer, which gives claude.exe: "
            "irm https://claude.ai/install.ps1 | iex",
            sign_in="run `claude` where rolecrawl runs and sign in, or renew CLAUDE_CODE_OAUTH_TOKEN with "
            "`claude setup-token`",
            look="Run `claude` where rolecrawl runs to see why, or sign in there with another account.",
            money_page="https://claude.ai/settings/usage, or at https://platform.claude.com/settings/billing if you pay "
            "by use",
        ),
        Provider(
            name="anthropic",
            label="Claude",
            adapter="ai_anthropic",
            billed=True,
            sign_in="set ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN where rolecrawl runs",
            keys=("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"),
            look="Look at your key and your organisation in the Claude Console.",
            money_page="https://platform.claude.com/settings/billing",
        ),
    )
}


def all_keys() -> frozenset[str]:
    """Every variable that holds a key of any AI here. A key never decides which AI is used, or what a program bills."""
    return frozenset(name for row in PROVIDERS.values() for name in row.keys)


def ask(provider: Provider, question: Ask) -> Answer:
    """One request to one AI, or Failed. Only llm.py calls this, inside its count of the day's calls."""
    adapter: Callable[[Provider, Ask], Answer] = import_module(f".{provider.adapter}", __package__).ask
    return adapter(provider, question)
