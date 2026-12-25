"""The AIs rolecrawl can use: a row for each, and the question, the answer and the faults they all share.

llm.py puts each question here, through `ask`. The module named in the AI's row (`adapter`) turns it into what that
AI takes, and turns what comes back into an `Answer` or a `Failed`. So everything after that is the same for every AI.

This module starts nothing and imports nothing of rolecrawl's, so any other module can read the table.
docs/development/adding-an-ai.md says what a new row needs.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from importlib import import_module
from typing import Any


class Fault(Enum):
    """Why an AI gave no answer. llm.py turns each into an error with a message of rolecrawl's own (`llm.WORDS`)."""

    OFF = "calls are switched off"  # ROLECRAWL_NO_AI is set, as the tests set it
    MISSING = "its program or package is not here"  # `detail` says what to do, in rolecrawl's own words
    NO_KEY = "none of its keys is set"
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
    usd: float | None = None  # what the AI itself says it cost, in US dollars, used in place of the prices here
    also: tuple[Usage, ...] = ()  # what other models used for the same answer, as one that declined it first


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
    lowest: str = ""  # the oldest version of the program that rolecrawl starts: its ban on tools was tried there
    tested: str = ""  # the newest one it was tried on. A newer one is started too
    install: str = ""  # what to do when the program is not here
    on_windows: str = ""  # what to do when Windows has it only as a .cmd file, which rolecrawl never starts
    url: str = ""  # where it answers, when it is reached over HTTP. ai_url takes its place for a server of your own
    own_server: bool = False  # it runs on your own computer or network, so ai_url applies to it
    billed: bool = False  # each call costs money, so monthly_budget and data/models.toml's prices for it apply
    keys: tuple[str, ...] = ()  # the variables that can hold its key, best first. No program is given any (all_keys)
    key_optional: bool = False  # it answers without a key, as a server of your own can
    key_page: str = ""  # where to make a key, to follow "at"
    sign_in: str = ""  # how to sign in again, to follow "To fix it,"
    sign_in_server: str = ""  # sign_in in rolecrawl's container, where nobody can sign in to a program
    look: str = ""  # where to see why an account or a way in is not accepted
    sign_in_short: str = ""  # sign_in for an alert, as a sentence. "" when a key that works is all it takes
    look_short: str = "Status.md says where to look."  # look for an alert, as a sentence
    renewed: str = ""  # the variable with what its program uses ahead of a sign-in, and that you renew
    renew_short: str = ""  # sign_in_short while that is set, as signing in again changes nothing then
    money_page: str = ""  # where to add credit or raise a limit, to follow "at"
    status_page: str = ""  # where its maker says whether it has a fault
    first_know: str = ""  # what someone could regret not knowing before they choose it, in a sentence or two
    pick: str = ""  # rolecrawl's choice of model for it, used while no setting names one. "" means one has to
    models_start: tuple[str, ...] = ()  # how the names of its models start, to notice one left behind by another AI
    start: str = ""  # how to start a server of your own, said when nothing answers there
    room: str = ""  # how to give its model room for a whole question, said when it has too little
    web: bool = False  # it can search the web, and be kept off every site that rolecrawl never reads
    longest: int = 0  # the most bytes of a question that reach it whole. 0 when no limit is known
    a_day: str = ""  # what a full day costs when it is paid by use, to follow "about" (docs/choosing-an-ai.md)
    checked: bool = False  # it has rated rolecrawl's own test adverts, and well


def sign_in(row: Provider) -> str:
    """How to sign in to it again, to follow "To fix it,". In rolecrawl's container, a plan's sign-in is a token."""
    from . import files  # it imports this module

    if not (files.in_image() and row.sign_in_server):
        return row.sign_in
    return row.sign_in_server


CLAUDE_MODELS = ("claude", "sonnet", "opus", "haiku", "fable")  # by their full names, and by Claude's short ones

# The name of each row is what ai_provider, research_provider and draft_provider take.
PROVIDERS = {
    row.name: row
    for row in (
        Provider(
            name="claude-code",
            label="Claude",
            adapter="ai_claude_code",
            program="claude",
            program_name="Claude Code",
            install='Install it, or set ai_provider = "anthropic" in config.toml, which is paid by use.',
            on_windows="Install Claude Code with its Windows installer, which gives claude.exe: "
            "irm https://claude.ai/install.ps1 | iex",
            sign_in="run `claude` where rolecrawl runs and sign in, or renew CLAUDE_CODE_OAUTH_TOKEN with "
            "`claude setup-token`",
            sign_in_server="run `claude setup-token` on your own computer, put the token in .env on the server as "
            "CLAUDE_CODE_OAUTH_TOKEN, and run docker compose up -d there",
            look="Run `claude` where rolecrawl runs to see why, or sign in there with another account.",
            sign_in_short="Run claude on the computer with rolecrawl, and sign in.",
            look_short="Run claude on the computer with rolecrawl to see why.",
            renewed="CLAUDE_CODE_OAUTH_TOKEN",
            renew_short="Renew CLAUDE_CODE_OAUTH_TOKEN with claude setup-token.",
            money_page="https://claude.ai/settings/usage, or at https://platform.claude.com/spending/billing if you pay "
            "by use",
            status_page="https://status.claude.com",
            pick="sonnet",
            models_start=CLAUDE_MODELS,
            web=True,
            checked=True,
        ),
        Provider(
            name="anthropic",
            label="Claude",
            adapter="ai_anthropic",
            billed=True,
            keys=("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"),
            key_page="https://platform.claude.com/keys/api-keys",
            sign_in="set ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN where rolecrawl runs",
            look="Look at your key and your organisation in the Claude Console.",
            money_page="https://platform.claude.com/spending/billing",
            status_page="https://status.claude.com",
            pick="sonnet",
            models_start=CLAUDE_MODELS,
            web=True,
            a_day="$5",
            checked=True,
        ),
        Provider(
            name="openai",
            label="OpenAI",
            adapter="ai_responses",
            billed=True,
            url="https://api.openai.com/v1",
            keys=("OPENAI_API_KEY",),
            key_page="https://platform.openai.com/settings/organization/api-keys",
            money_page="https://platform.openai.com/settings/organization/billing/overview",
            sign_in="put a key that works in OPENAI_API_KEY where rolecrawl runs. Make one at "
            "https://platform.openai.com/settings/organization/api-keys",
            look="Look at your organisation, and at the countries and addresses it may be used from, at "
            "https://platform.openai.com/settings/organization/general",
            status_page="https://status.openai.com",
            pick="gpt-6.2-sol",
            models_start=("gpt-", "chatgpt-", "o1", "o3", "o4"),
            web=True,
            a_day="$5",
        ),
        Provider(
            name="gemini",
            label="Gemini",
            adapter="ai_gemini",
            billed=True,
            url="https://generativelanguage.googleapis.com/v1",
            keys=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
            key_page="https://aistudio.google.com/apikey",
            money_page="https://aistudio.google.com/billing",
            sign_in="put a key that works in GEMINI_API_KEY where rolecrawl runs. Make one at "
            "https://aistudio.google.com/apikey",
            look="Look at your project's status and its billing at https://aistudio.google.com/projects",
            status_page="https://aistudio.google.com/status",
            first_know="Turn billing on first. On the free tier, Google uses what you send to improve its products, and "
            "people may read it.",
            pick="gemini-helium",
            models_start=("gemini-",),
            a_day="$2",
        ),
        Provider(
            name="codex",
            label="ChatGPT",
            adapter="ai_codex",
            program="codex",
            program_name="Codex",
            lowest="0.180.0",
            tested="0.180.0",
            install="Install it as https://learn.chatgpt.com/docs/codex/cli says, then run `codex login`.",
            on_windows="Install Codex with its Windows installer, which gives codex.exe: "
            "irm https://chatgpt.com/codex/install.ps1 | iex",
            sign_in="run `codex login` where rolecrawl runs",
            sign_in_short="Run codex login on the computer with rolecrawl.",
            look="Look at your plan at https://chatgpt.com/#settings, or ask the person who looks after your "
            "organisation's. It may not include Codex, or not in the country you are in.",
            money_page="https://chatgpt.com/settings/usage",
            first_know="Codex can spend ChatGPT credits you have bought once your plan's limit is reached, and "
            "monthly_budget does not see that.",
            pick="gpt-6.2-sol",
            models_start=("gpt-",),
        ),
        Provider(
            name="xai",
            label="Grok",
            adapter="ai_responses",
            billed=True,
            url="https://api.grok.com/v1",
            keys=("XAI_API_KEY",),
            key_page="https://console.x.ai",
            money_page="https://console.x.ai",
            status_page="https://status.x.ai",
            sign_in="put a key that works in XAI_API_KEY where rolecrawl runs. Make one at https://console.x.ai",
            look="Look at your team, and at what your key may do, at https://console.x.ai",
            pick="grok-4.7",
            models_start=("grok-",),
            a_day="$2",
        ),
        Provider(
            name="deepseek",
            label="DeepSeek",
            adapter="ai_responses",
            billed=True,
            url="https://api.deepseek.com",
            keys=("DEEPSEEK_API_KEY",),
            key_page="https://platform.deepseek.com/api_keys",
            money_page="https://platform.deepseek.com/top_up",
            status_page="https://status.deepseek.com",
            first_know="DeepSeek stores what you send in China, and trains its models on it unless you opt out.",
            sign_in="put a key that works in DEEPSEEK_API_KEY where rolecrawl runs. Make one at "
            "https://platform.deepseek.com/api_keys",
            look="Look at your account at https://platform.deepseek.com",
            pick="deepseek-flash",
            models_start=("deepseek-",),
            a_day="$0.30",
        ),
        Provider(
            name="mistral",
            label="Mistral",
            adapter="ai_responses",
            billed=True,
            url="https://api.mistral.ai/v1",
            keys=("MISTRAL_API_KEY",),
            key_page="https://console.mistral.ai/api-keys",
            money_page="https://admin.mistral.ai/organization/billing",
            status_page="https://status.mistral.ai",
            first_know="Mistral trains its models on what you send unless you turn that off in its Admin panel.",
            sign_in="put a key that works in MISTRAL_API_KEY where rolecrawl runs. Make one at "
            "https://console.mistral.ai/api-keys",
            look="Look at your organisation, and at what your plan and your key may do, at https://admin.mistral.ai",
            pick="mistral-large-4",
            models_start=(
                "mistral-",
                "ministral-",
                "magistral-",
                "codestral-",
                "devstral-",
                "zai-glm-",
                "deepseek-v4-",
            ),
            a_day="$0.70",
        ),
        Provider(
            name="openrouter",
            label="OpenRouter",
            adapter="ai_responses",
            billed=True,
            url="https://openrouter.ai/api/v1",
            keys=("OPENROUTER_API_KEY",),
            key_page="https://openrouter.ai/settings/keys",
            money_page="https://openrouter.ai/settings/credits",
            status_page="https://status.openrouter.ai",
            sign_in="put a key that works in OPENROUTER_API_KEY where rolecrawl runs. Make one at "
            "https://openrouter.ai/settings/keys",
            look="Look at your key, and at the rules set for your account, at https://openrouter.ai/settings/privacy",
            pick="anthropic/claude-sonnet-5.6",  # it has every maker's models, so no name shows one left behind
            web=True,
            a_day="$5",
        ),
        # Servers of your own. Each can hold any model, so there is none to pick and none to take for another AI's.
        Provider(
            name="ollama",
            label="Ollama",
            adapter="ai_responses",
            url="http://localhost:11434/v1",
            own_server=True,
            key_optional=True,  # it takes none
            sign_in="have its server answer without a key, as rolecrawl sends it none",
            start="Open its app, or run `ollama serve`. If it is on another computer, put its address in ai_url in "
            "config.toml.",
            room="Set its context length to 32,768 tokens or more, in the settings of its app or by starting it with "
            "`OLLAMA_CONTEXT_LENGTH=32768 ollama serve`.",
        ),
        Provider(
            name="lm-studio",
            label="LM Studio",
            adapter="ai_responses",
            url="http://localhost:1234/v1",
            own_server=True,
            keys=("LM_API_TOKEN",),
            key_optional=True,
            sign_in="put a token from its server settings in LM_API_TOKEN where rolecrawl runs",
            look="Look at what your token may do, in its server settings.",
            start="Start the server in its Developer page, or run `lms server start`. If it is on another computer, put "
            "its address in ai_url in config.toml.",
            room="Load the model again with a context length of 32,768 tokens or more.",
        ),
        Provider(
            name="llama-cpp",
            label="llama.cpp",
            adapter="ai_responses",
            url="http://localhost:9931/v1",
            own_server=True,
            keys=("LLAMA_API_KEY",),
            key_optional=True,
            sign_in="put the key that llama-server was started with in LLAMA_API_KEY where rolecrawl runs",
            look="Look at the key that llama-server was started with.",
            start="Start `llama-server` with your model. If it has another port or is on another computer, put its "
            "address in ai_url in config.toml.",
            room="Start `llama-server` again with `--ctx-size 32768` or more.",
        ),
        Provider(
            name="openai-compatible",
            label="Your AI server",
            adapter="ai_responses",
            own_server=True,  # with no address of its own, so the settings ask for ai_url
            keys=("ROLECRAWL_AI_KEY",),
            key_optional=True,
            sign_in="put a key that it takes in ROLECRAWL_AI_KEY where rolecrawl runs",
            look="Look at what your key may do on that server.",
            start="Start it, and check that address.",
            room="Give the model a context of 32,768 tokens or more there.",
        ),
    )
}


def all_keys() -> frozenset[str]:
    """Every variable that holds a key of any AI here. A key never decides which AI is used, or what a program bills."""
    return frozenset(name for row in PROVIDERS.values() for name in row.keys)


# The steps of the work, and the settings that name the AI and the model of each. An empty one follows the review's.
STEPS = {
    "review": ("ai_provider", "review_model"),
    "research": ("research_provider", "research_model"),
    "drafts": ("draft_provider", "draft_model"),
}
OLDER_NAMES = {"api": "anthropic"}  # what claude_backend calls an AI that has another name in ai_provider


def named(settings: Mapping[str, Any], step: str = "review") -> tuple[str, str]:
    """The setting that says which AI does a step, and that AI's name. Nothing else reads those settings (a test)."""
    for setting in (STEPS[step][0], "ai_provider", "claude_backend"):
        if name := str(settings.get(setting) or ""):
            return setting, OLDER_NAMES.get(name, name) if setting == "claude_backend" else name
    return "ai_provider", "claude-code"


def model_named(settings: Mapping[str, Any], step: str) -> tuple[str, str]:
    """The setting that says which model does a step, and its value. "" means rolecrawl's choice for the step's AI."""
    setting = STEPS[step][1]
    if not settings.get(setting) and named(settings, step)[1] == named(settings)[1]:  # another AI lacks that model
        setting = STEPS["review"][1]
    return setting, str(settings.get(setting) or "")


def key(provider: Provider) -> tuple[str, str]:
    """The name and the value of the first of the AI's keys that is set. NO_KEY when none is, unless it can do without.

    It is read for each call, as the watcher reads your key file again when you change it.
    """
    for name in provider.keys:
        if value := os.environ.get(name):
            return name, value
    if provider.key_optional:
        return "", ""
    raise Failed(Fault.NO_KEY)


def no_web(settings: Mapping[str, Any]) -> str:
    """Why nothing is looked up on the web with these settings, and what to do about it. "" when the AI for it can."""
    row = PROVIDERS[named(settings, "research")[1]]
    return "" if row.web else NO_WEB.format(row.label)


NO_WEB = "{} does no research on the web here. Name an AI that does in research_provider."


def signed_in(provider: Provider, wait: float = 20) -> bool | None:
    """Whether an AI's program says that you are signed in to it, or None when it does not say within `wait` seconds.

    Asked of the program alone, so it is no call. An adapter whose AI cannot say has no `signed_in`, and a key is judged
    by its first call.
    """
    asked: Callable[[Provider, float], bool | None] | None = getattr(
        import_module(f".{provider.adapter}", __package__), "signed_in", None
    )
    return asked(provider, wait) if asked else None


def signed_out(provider: Provider) -> bool:
    """Whether an AI's program says that nobody is signed in to it. Only a clear no counts."""
    return signed_in(provider) is False


def ask(provider: Provider, question: Ask) -> Answer:
    """One request to one AI, or Failed. Only llm.py calls this, inside its count of the day's calls."""
    adapter: Callable[[Provider, Ask], Answer] = import_module(f".{provider.adapter}", __package__).ask
    return adapter(provider, question)
