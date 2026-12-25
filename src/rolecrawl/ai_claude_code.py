"""Claude through headless Claude Code (`claude -p`), on your own login.

It uses the Claude plan you already have (Pro, Max, Team), with no API key and no extra bill. ANTHROPIC_API_KEY and
ANTHROPIC_AUTH_TOKEN are never passed to it, whatever set them (`claude_env`). A cloud provider set up in your
environment, or your organisation's managed settings, can still choose what it bills.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Mapping
from typing import Any

from . import ai_program
from .ai import PROVIDERS, STEPS, Answer, Ask, Failed, Fault, Provider, fault_in, named
from .ai_anthropic import SIGNS
from .common import NEVER_READ, NEVER_READ_NAMES

# The two credentials Claude Code takes from the environment ahead of your plan and CLAUDE_CODE_OAUTH_TOKEN:
# the bearer token second and the key third, "In non-interactive mode (`-p`), the key is always used when
# present" (https://code.claude.com/docs/en/authentication.md#authentication-precedence). Neither is passed to
# it, whatever set it. First in that order are the cloud providers (CLAUDE_CODE_USE_BEDROCK and the like): they
# are passed through, as your own setup. An apiKeyHelper or env block in your user settings is never read
# (CC_COMMON's --setting-sources project); managed settings still apply.
API_CREDENTIALS = PROVIDERS["anthropic"].keys
# Where a withheld token was meant to go. With only the address set, "Requests still route through the gateway,
# but a saved claude.ai login remains the active credential" (https://code.claude.com/docs/en/llm-gateway.md),
# so your sign-in would be sent to it. They are left out with the token, and kept when no token was set.
GATEWAY = ("ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS")
KEY_UNUSED = (
    "You have an API key or token set, which Claude Code is not given. "
    'To use it with the Anthropic API, set ai_provider = "anthropic" in config.toml.'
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


def key_unused(settings: Mapping[str, Any]) -> bool:
    """Whether ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN is set and no step uses it: Claude Code is never given either."""
    used = {key for step in STEPS for key in PROVIDERS[named(settings, step)[1]].keys}
    return any(os.environ.get(name) for name in API_CREDENTIALS if name not in used)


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
CC_SITES = [*NEVER_READ, *(f"{name}.{ending}" for name in NEVER_READ_NAMES for ending in ("*", "co.*", "com.*"))]
CC_BLOCKED = [rule for d in CC_SITES for rule in (f"WebFetch(domain:{d})", f"WebFetch(domain:*.{d})")]
CC_WEB = ["--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch", "WebFetch", "--disallowedTools", *CC_BLOCKED]
# The most turns one research call takes on Claude Code (decision 0010), light or deep. It is a brake on
# a call that loops, set well above what a research should need; it is no budget. A call that reaches it
# ends as an ordinary error, so that research fails and the rest carries on.
MAX_TURNS = 50
RENEW_WAIT = 5.0  # seconds before the one more try, once another Claude Code was renewing the sign-in
# What rolecrawl knows better words for than the fault's own: the parts of what it says then, and what you read.
CREDITS = (
    ("usage credits required", "requires usage credits", "uses usage credits"),
    (
        "Your Claude plan does not include this model without usage credits. Turn them on in Claude Code with "
        "/usage-credits, or name another model in config.toml."
    ),
)
TOO_OLD = (
    ("does not support this model",),
    "The Claude Code here is too old for the model it was asked for. Update it, or name another model in config.toml.",
)
RENEWING = (
    ("another claude code process",),
    (
        "Claude Code could not renew its sign-in, as another Claude Code was renewing it. That is over in a minute. "
        "If it goes on, close the other Claude Code windows, or run `claude` where rolecrawl runs and sign in again."
    ),
)
DISK_FULL = (
    ("disk that holds the claude code config",),
    (
        "Claude Code could not renew its sign-in, as the disk with its settings folder is full, or your quota there is "
        "used up. Delete files you no longer need on that disk. Signing in again does not help."
    ),
)


def ask(provider: Provider, question: Ask) -> Answer:
    """One `claude -p`, with web search and fetch when it may search, and no tool at all when it may not."""
    if question.searches:
        args = [*CC_WEB, "--max-turns", str(MAX_TURNS), "--append-system-prompt", question.rules]
    else:
        args = ["--tools", "", "--system-prompt", question.rules]
    # By its full path, found for each call. On Windows a bare name finds only an .exe.
    command = [ai_program.find(provider), "-p", "--output-format", "json", "--model", question.model, *args, *CC_COMMON]
    if question.schema:
        command += ["--json-schema", json.dumps(question.schema)]
    prompt = f"{question.context}\n\n{question.prompt}" if question.context else question.prompt

    def run() -> dict[str, Any]:
        env = claude_env(ai_program.environment())
        return read_answer(ai_program.run(provider, command, prompt, env=env, timeout=question.timeout))

    try:
        out = run()
    except Failed as e:
        if e.detail != RENEWING[1]:
            raise
        time.sleep(RENEW_WAIT)  # rolecrawl starts three calls at once, so the other one can be its own
        out = run()
    if question.schema and (found := out.get("structured_output")):
        return Answer(text=json.dumps(found))
    return Answer(text=out.get("result") or "")


def signed_in(provider: Provider, wait: float) -> bool | None:
    """What `claude auth status` says, or None when it does not. Nothing else it prints, such as your address, is read.

    A token that a server signs in with is judged by its first call, as this command can know only that there is one.
    Failed when the program is not here.
    """
    if ai_program.switched_off() or not (program := ai_program.find(provider)):
        return None
    if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return None
    try:
        command = [program, "auth", "status"]
        done = ai_program.run(provider, command, "", env=claude_env(ai_program.environment()), timeout=wait)
        said = json.loads(done.stdout)
    except (Failed, OSError, ValueError):  # a version that answers in another way, or none in time
        return None
    answer = said.get("loggedIn") if isinstance(said, dict) else None
    return answer if isinstance(answer, bool) else None


def read_answer(r: ai_program.Done) -> dict[str, Any]:
    """Claude Code's JSON answer, or the failure it reports there: its exit code says nothing more."""
    try:
        out: dict[str, Any] = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        failed = failure((r.stderr or r.stdout).strip()[:300], None)
        if failed.fault is not Fault.BROKEN:
            raise failed from e
        if r.stdout.strip():  # only an answer that is there can be asked for again
            raise Failed(Fault.UNREADABLE, failed.detail) from e
        if (
            r.returncode < 0 or r.returncode > 128
        ):  # a signal ended it, as Ctrl+C does. A launcher adds 128 to its number
            raise Failed(Fault.DROPPED, failed.detail) from e
        said = failed.detail or f"Claude Code ended with exit code {r.returncode} and printed nothing"
        raise Failed(Fault.BROKEN, said) from e
    if out.get("subtype") == "error_max_turns":
        raise Failed(Fault.CUT_SHORT, f"Claude Code used all {MAX_TURNS} of its turns")
    if out.get("is_error"):
        raise failure(str(out.get("result") or "Claude Code reported an error")[:300], out.get("api_error_status"))
    return out


def failure(said: str, status: int | None) -> Failed:
    """What Claude Code's own words, or the HTTP status it passes on, say went wrong."""
    for signs, words in (CREDITS, TOO_OLD, DISK_FULL, RENEWING):
        if any(sign in said.lower() for sign in signs):
            return Failed(Fault.BLOCKED, words)
    return Failed(fault_in(said, status, SIGNS), said)
