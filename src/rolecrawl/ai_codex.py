"""ChatGPT through OpenAI's own program, Codex (`codex exec`), on the plan you have.

Codex is made to run commands and change files. Here it answers from the question alone: BAN turns each tool off by
name, and an answer that came with a tool all the same is thrown away. scripts/check_ai_tools.py tries the ban on the
program itself. What Codex cannot be told is which sites to leave alone, so it does no research.

It has no limit on the length of an answer to set, so `max_tokens` is not used.
"""

from __future__ import annotations

import json
import os
import re
import tomllib
from pathlib import Path
from typing import Any

from . import ai_program, files, scratch
from .ai import Answer, Ask, Failed, Fault, Provider, Signs, Usage, fault_in
from .ai_anthropic import strict

# Each tool, by the name of what turns it on. Codex stops at a name it does not know, so one that is renamed is noticed.
TOOLS_OFF = (
    *("shell_tool", "unified_exec", "view_image", "sleep_tool", "multi_agent", "multi_agent_v2", "apps", "hooks"),
    *("plugins", "tool_suggest", "image_generation", "goals", "memories", "shell_snapshot"),
)
# And the settings that keep out the rest: instruction files, skills, what Codex says of your computer, and its reports.
# Its current models work through a script they write (Code Mode), whatever is turned off above. With the namespace
# `functions` taken out of it, that script can reach a clock and nothing else.
SETTINGS = (
    'approval_policy="never"',
    "project_doc_max_bytes=0",
    "skills.include_instructions=false",
    "skills.bundled.enabled=false",
    "include_environment_context=false",
    "include_permissions_instructions=false",
    "include_collaboration_mode_instructions=false",
    "include_apps_instructions=false",
    "analytics.enabled=false",
    "feedback.enabled=false",
    "check_for_update_on_startup=false",
    'history.persistence="none"',
    "tools.update_plan.enabled=false",
    "tools.experimental_request_user_input.enabled=false",
    'features.code_mode={excluded_tool_namespaces=["functions"]}',
)
BAN = (
    *("--ephemeral", "--ignore-user-config", "--ignore-rules", "--sandbox", "read-only", "--web-search", "disabled"),
    *("--no-subagents", "--no-read-memories"),
    *(part for name in TOOLS_OFF for part in ("--disable", name)),
    *(part for setting in SETTINGS for part in ("-c", setting)),
)
# A second ban, which holds whatever a tool is called: with no place to run anything, a command and a patch both fail,
# even with every tool on (exec-server/src/environment.rs in Codex 0.180.0, and tried).
NOWHERE = {"CODEX_EXEC_SERVER_URL": "none"}
# What stays in rolecrawl's folder for Codex between calls. Everything else there is deleted after each one.
KEPT = frozenset(
    {
        *("auth.json", "auth.lock", "auth.json.lock"),  # the sign-in, or the links to yours
        *("config.toml", "installation_id", "models_cache.json", ".sandbox_migration"),  # Codex's own, and no question
        "tmp",  # links to Codex itself, which a call that is still going on uses
    }
)
# The items that are no tool. An `error` is a warning here: a failure has an event of its own.
NO_TOOL = ("agent_message", "reasoning", "error")
IN_KEYRING = (
    "Codex keeps your sign-in in the system keyring, where rolecrawl cannot use it. "
    'Add cli_auth_credentials_store = "file" to config.toml in Codex\'s own folder (~/.codex, unless CODEX_HOME names '
    "another), then run `codex login` again."
)
# What Codex says when it fails (protocol/src/error.rs and codex-api/src/api_bridge.rs in 0.180.0). The plan's limit is
# first, as its text can speak of credits too, and what is about one advert is before what stops a run.
SIGNS: Signs = (
    (Fault.LIMIT, None, ("hit your usage limit",)),
    (Fault.REFUSED, None, ("flagged", "content_filter", "content policy", "usage polic", "policy violation")),
    (Fault.CUT_SHORT, None, ("max_output_tokens", "ran out of room")),
    (Fault.SPENT, None, ("spend cap", "spend limit")),
    (Fault.NO_CREDIT, 402, ("out of credits", "quota exceeded")),
    (Fault.NOT_ALLOWED, None, ("to use codex with your chatgpt plan", "blocked by cloudflare")),
    (Fault.SIGNED_OUT, 401, ("could not be refreshed", "not logged in", "sign in again", "unauthorized")),
    (Fault.NO_MODEL, None, ("model is not supported", "model_not_found", "does not exist or you do not have access")),
    (Fault.NOT_ALLOWED, 403, ()),
    (Fault.TOO_MANY, 429, ("rate limit",)),
    (Fault.OVERLOADED, None, ("at capacity", "capacity is unavailable", "capacity unavailable", "high demand")),
    (Fault.UNREACHED, None, ("connection failed", "workspace routing discovery")),
    (Fault.DROPPED, None, ("stream disconnected", "error while reading the server response", "error sending request")),
    (Fault.SLOW, None, ("request timed out",)),
)
# What it says at once, on stderr alone, when it does not know a switch.
UNKNOWN = ("unknown feature flag", "unknown configuration field", "unexpected argument", "invalid value")
STATUS = re.compile(r"(?:unexpected|last) status:? (\d{3})")  # the HTTP status, which Codex gives in its text alone


def ask(provider: Provider, question: Ask) -> Answer:
    """One `codex exec`: its rules and the form of the answer in files of its own folder, and the question on stdin."""
    if question.searches:
        raise Failed(Fault.NO_SEARCH)
    ai_program.check_version(provider)
    home = ai_program.home(provider)
    with ai_program.first_alone(provider), scratch.folder(scratch.AI) as here:
        share_sign_in(home)
        command = [ai_program.find(provider), "exec", "--json", "--skip-git-repo-check", *BAN, "-m", question.model]
        files.write_text(here / "rules.md", question.rules)
        command += ["-c", f"model_instructions_file={files.toml_string(str(here / 'rules.md'))}"]
        if question.schema:
            files.write_text(here / "schema.json", json.dumps(strict(question.schema)))
            command += ["--output-schema", str(here / "schema.json")]
        if question.effort:
            command += ["--effort", question.effort]
        # Its databases go in the call's folder, so none is left, and calls at the same time do not wait for each other.
        env = ai_program.bare_env(CODEX_HOME=str(home), CODEX_SQLITE_HOME=str(here), **NOWHERE)
        if own := os.environ.get("CODEX_CA_CERTIFICATE"):
            env["CODEX_CA_CERTIFICATE"] = own
        prompt = f"{question.context}\n\n{question.prompt}" if question.context else question.prompt
        try:
            done = ai_program.run(provider, [*command, "-"], prompt, here=here, env=env, timeout=question.timeout)
        finally:
            ai_program.sweep(home, KEPT)
    if not done.stdout.strip():  # it stopped before it asked anything
        said = done.stderr.strip()
        raise ai_program.changed(provider) if any(sign in said.lower() for sign in UNKNOWN) else failure(said[-300:])
    return read_answer(done, question.model)


def signed_in(provider: Provider, _wait: float) -> bool | None:
    """Whether there is a sign-in where Codex keeps it. Only the file is looked for: nothing is started, read or made.

    Failed when Codex is not here, or keeps your sign-in where rolecrawl cannot use it.
    """
    if ai_program.switched_off():
        return None
    ai_program.find(provider)
    if (ai_program.own_folder(provider) / "auth.json").is_file() or (your_codex() / "auth.json").is_file():
        return True
    if in_keyring(your_codex()):
        raise Failed(Fault.BLOCKED, IN_KEYRING)
    return False


def your_codex() -> Path:
    """The folder of your own Codex, which holds your sign-in and settings."""
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").absolute()


def share_sign_in(home: Path) -> None:
    """Let the Codex of rolecrawl's folder use your own Codex's sign-in, or stop and say how to sign in.

    It is linked and never copied: Codex renews it now and then, and the older of two copies no longer works. The lock
    is linked too, so that your Codex and this one take turns. A sign-in made in rolecrawl's folder itself is a file and
    no link, and is used as it is.
    """
    here = home / "auth.json"
    if here.is_file() and not here.is_symlink():
        return
    yours = your_codex()
    if not (yours / "auth.json").is_file():
        raise Failed(Fault.BLOCKED, IN_KEYRING) if in_keyring(yours) else Failed(Fault.SIGNED_OUT)
    for name in ("auth.json", "auth.lock"):
        link, target = home / name, yours / name
        if link.is_symlink() and link.readlink() == target:
            continue
        link.unlink(missing_ok=True)
        try:
            link.symlink_to(target)
        except FileExistsError:  # another rolecrawl made it in this moment
            continue
        except OSError:  # Windows gives the right to make links to few
            raise Failed(Fault.BLOCKED, own_sign_in(home)) from None


def own_sign_in(home: Path) -> str:
    """How to sign in for rolecrawl alone, where your own Codex's sign-in cannot be linked."""
    return (
        "This computer does not let rolecrawl link to your own Codex's sign-in. Sign in once for rolecrawl alone: set "
        f"CODEX_HOME to {home} in a terminal, and run `codex login` there."
    )


def in_keyring(yours: Path) -> bool:
    """Whether your own Codex is told to keep its sign-in in the system keyring."""
    try:
        told = tomllib.loads((yours / "config.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return told.get("cli_auth_credentials_store") in ("keyring", "auto")


def read_answer(done: ai_program.Done, model: str) -> Answer:
    """The answer in Codex's events, one in JSON on each line, or the failure they end with."""
    text, tools, ended = "", False, dict[str, Any]()
    for line in done.stdout.split("\n"):  # splitlines would break a line at characters that JSON leaves as they are
        try:
            event = json.loads(line)
        except ValueError:
            continue  # an empty line, or one that was cut off with the program
        item = event.get("item") or {}
        tools = tools or bool(item and item.get("type") not in NO_TOOL)
        if item.get("type") == "agent_message" and item.get("phase") != "commentary":
            text = item.get("text") or ""
        if event.get("type") in ("turn.completed", "turn.failed"):
            ended = event
    if tools:
        raise Failed(Fault.USED_TOOLS)
    if ended.get("type") == "turn.failed":
        raise failure(str((ended.get("error") or {}).get("message") or ""))
    if not ended:  # it was stopped half way
        raise Failed(Fault.DROPPED, done.stderr.strip()[-300:])
    used = usage(ended.get("usage") or {}, model)
    if not text.strip():
        raise Failed(Fault.UNREADABLE, usage=used)
    return Answer(text=text, usage=used)


def usage(used: dict[str, int], model: str) -> Usage:
    """Codex counts what it read from its cache, and what it stored there, in its input as well."""
    cached, stored = used.get("cached_input_tokens", 0), used.get("cache_write_input_tokens", 0)
    sent = max(0, used.get("input_tokens", 0) - cached - stored)
    return Usage(model=model, sent=sent, written=used.get("output_tokens", 0), stored=stored, cached=cached)


def failure(said: str) -> Failed:
    """What Codex's words, or the HTTP status in them, say went wrong."""
    status = STATUS.search(said)
    return Failed(fault_in(said, int(status[1]) if status else None, SIGNS), said.strip()[:300])
