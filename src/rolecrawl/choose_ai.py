"""Which AI does the work: the seventh question of ./rolecrawl init, and all that init --only ai asks (decision 0050).

What it says of each AI comes from its row in ai.PROVIDERS, so a new row is offered here by itself.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from . import ai, answers, asking, files, llm, settings, settings_file, systems, ui

# The ways to have an AI, as a person thinks of them, and the rows that are each.
GROUPS: tuple[tuple[str, Callable[[ai.Provider], bool]], ...] = (
    ("With a plan you already pay for", lambda row: bool(row.program_name)),
    ("With a key, which you pay for by use", lambda row: not row.program_name and not row.own_server),
    ("On your own computer, which has to be a strong one", lambda row: row.own_server),
)
REFUSED = (ai.Fault.SIGNED_OUT, ai.Fault.WAY_IN)
AGAIN = "init --only ai"


def title(row: ai.Provider) -> str:
    """What a person calls it: "Claude Code", or "Gemini"."""
    return row.program_name or row.label


def first_know(row: ai.Provider) -> str:
    """What someone could regret not knowing before they choose it, or "" when its row says nothing."""
    return str(getattr(row, "first_know", ""))


def has_key(row: ai.Provider) -> bool:
    return any(os.environ.get(name) for name in row.keys)


def needs_key(row: ai.Provider) -> bool:
    """Whether it cannot work without a key. A server of your own can, until it refuses."""
    return bool(row.keys) and not row.key_optional and not row.own_server


def not_ready(row: ai.Provider) -> tuple[str, str]:
    """What an AI lacks on this computer, and what to do about it. Two empty texts when it lacks nothing."""
    if row.program_name:
        try:
            if ai.signed_out(row):
                return f"{title(row)} is signed out", f"to fix it, {ai.sign_in(row)}"
        except ai.Failed as e:
            here = "cannot be used in the container" if systems.in_image() else "is not on this computer"
            lacks = here if e.fault is ai.Fault.MISSING else "cannot be used yet"
            return f"{title(row)} {lacks}", e.detail
    elif needs_key(row) and not has_key(row):
        return f"{title(row)} has no key yet", f"make one at {row.key_page}"
    return "", ""


def ready() -> list[str]:
    """The AIs that can work at once: one that is signed in, or has its key. One of your own computer is never known to."""
    return [name for name, row in ai.PROVIDERS.items() if not row.own_server and not not_ready(row)[0]]


def about(row: ai.Provider, is_ready: bool) -> str:
    """One line on an AI: what it costs, what it cannot do, and whether it was checked here."""
    if row.program_name:
        costs = "Counts towards your plan's limits"
    elif row.own_server:
        costs = "Costs nothing"
    else:
        costs = f"About {row.a_day} for a full day" if row.a_day else "You pay for what is used"
    line = f"{title(row)}: {costs}.{'' if row.web else ' No company research.'}"
    if not row.checked:
        line += " Not checked yet."
    return line + (" Ready to use." if is_ready else "")


def chosen(have: dict[str, Any]) -> ai.Provider:
    return ai.PROVIDERS[ai.named(have)[1]]


def ai_line(have: dict[str, Any]) -> str:
    """The AI on the page to check, with what it still lacks."""
    row = chosen(have)
    others = {title(ai.PROVIDERS[ai.named(have, step)[1]]): step for step in ("research", "drafts")}
    others.pop(title(row), None)
    text = title(row) + ("" if row.program_name or row.own_server else ", paid by use")
    text += "".join(f". {name} does the {step}" for name, step in others.items())
    lacks = not_ready(row)[0]
    return f"{text}. {lacks}" if lacks else text


def ask_ai(have: dict[str, Any], whole: Callable[[], dict[str, Any]]) -> None:
    """Ask which AI does the work, put it in `have`, and see that it answers.

    `whole` gives the settings so far as a whole config.toml, for the one short question that tries it.
    """
    can = ready()
    rows: list[ai.Provider] = []
    for group, belongs in GROUPS:
        if some := [row for row in ai.PROVIDERS.values() if belongs(row)]:
            asking.explain(f"{group}:")
            for row in some:
                rows.append(row)
                ui.step(len(rows), about(row, row.name in can))
    now = ai.named(have)[1] if have.get("ai_provider") or have.get("claude_backend") else next(iter(can), "")

    def pick(answer: str) -> ai.Provider:
        """The row with this number or this name."""
        text = answers.needed(answer).rstrip(".").casefold()
        if text.isdecimal() and 1 <= int(text) <= len(rows):
            return rows[int(text) - 1]
        if named := [row for row in rows if text in (row.name, title(row).casefold())]:
            return named[0]
        raise ValueError(f"Type a number from 1 to {len(rows)}.")

    row = asking.ask(
        "Which AI should do the work?",
        str([r.name for r in rows].index(now) + 1) if now else "",
        pick,
        hint="It rates adverts and writes drafts, so it is sent your evidence. A full day is 100 adverts, 10 companies "
        "and 2 applications. Not checked yet means that nobody has tried it on rolecrawl's own test adverts. "
        f"{files.page('choosing-an-ai.md')} compares them.",
        told=lambda _typed, picked: f"{title(picked)}.",
    )
    if know := first_know(row):
        ui.warn(know)
    was = dict(have)
    use(have, row)
    if row.own_server:
        ask_server(have, row, row.name == now)
    if not get_ready(have, row, whole) and row.name != now and now in can:
        have.clear()
        have.update(was)
        if not (have.get("ai_provider") or have.get("claude_backend")):
            have["ai_provider"] = now
        ui.say(f"{title(chosen(have))} goes on doing the work until then.", indent="  ")


def use(have: dict[str, Any], row: ai.Provider) -> None:
    """Name this AI in the settings, and take out a model or an address that only another AI has."""
    have["ai_provider"] = row.name
    if have.get("claude_backend"):
        have["claude_backend"] = ""  # the older name of ai_provider
    for step, (_, model) in ai.STEPS.items():
        if have.get(model) and settings.another_ai(have[model], ai.PROVIDERS[ai.named(have, step)[1]]):
            ui.say(
                f"{model} was {have[model]}, which {title(row)} does not have. rolecrawl picks one instead.",
                indent="  ",
            )
            have[model] = ""
    if have.get("ai_url") and not any(ai.PROVIDERS[ai.named(have, step)[1]].own_server for step in ai.STEPS):
        have["ai_url"] = ""


SERVER = "host.docker.internal"  # the name compose.yaml gives the server, inside the container


def address(typed: str) -> str:
    """Where a server of your own answers, whole."""
    if not typed.lower().startswith(("http://", "https://")):
        host = SERVER if systems.in_image() else "localhost"
        raise ValueError(f"Give the whole address, such as http://{host}:11434/v1.")
    if settings.in_the_clear(typed):
        raise ValueError("Use https:// there, or your evidence would cross the internet unencrypted.")
    return typed


def ask_server(have: dict[str, Any], row: ai.Provider, same: bool) -> None:
    """Where an AI on your own computer answers, and which of its models to use when rolecrawl has no choice for it.

    `same` says that it did the work before, so the settings hold its own address and model.
    """
    now, usual, hint = have.get("ai_url") if same else "", row.url, ""
    if systems.in_image():
        usual = usual.replace("localhost", SERVER)
        hint = (
            f"In a container, localhost is the container itself. {SERVER} is this server, and the AI on it has to "
            "answer on more than its own localhost."
        )
    have["ai_url"] = asking.ask("At which address does it answer?", now or usual, address, hint=hint)
    if not row.pick:
        now = have.get("review_model") if same else ""
        have["review_model"] = asking.ask("Which of its models should it use?", now or "", answers.needed)


def get_ready(have: dict[str, Any], row: ai.Provider, whole: Callable[[], dict[str, Any]]) -> bool:
    """Take its key when it needs one, and try it at once. What is wrong is said, and setup goes on.

    Returns False when it has no program, sign-in or key, so it can do nothing yet.
    """
    if row.program_name:
        lacks, fix = not_ready(row)
        if lacks:
            ui.warn(lacks, f"{fix.rstrip('.')}. Then run {files.program()} {AGAIN}")
            return False
        if row.name == "claude-code":  # signed in, which it has just said itself
            return True
    typed, needed = "", needs_key(row)
    while True:
        if needed and not has_key(row) and not (typed := ask_key(row)):
            return False
        ui.say(f"Asking {title(row)} one short question.", indent="  ")
        why = try_out(whole())
        if why and why.fault in REFUSED and row.keys and not row.program_name:
            if has_key(row):
                ui.warn(f"{title(row)} refused that key", "copy the whole of it, or make another")
            else:
                ui.warn(f"{title(row)} asks for a key", "it is the one you gave that server")
            for name in row.keys:
                os.environ.pop(name, None)
            needed = True
            continue
        if typed:
            keep_key(row, typed)
        if why:
            ui.warn(f"{title(row)} is set, and did not answer", str(why))
            ui.say(f"Run {files.program()} {AGAIN} to try it again.", indent="  ")
        else:
            ui.ok(f"{title(row)} answers")
            if row.billed and not have.get("monthly_budget"):
                ui.say("To stop it at an amount each month, set monthly_budget in config.toml.", indent="  ")
        return True


def ask_key(row: ai.Provider) -> str:
    """The key you paste, set for this process, or "" when you have none yet."""
    file = ui.short(files.env_file())
    make = f"Make one at {row.key_page}. " if row.key_page else ""
    hint = (
        f"{make}It is saved in {file}, which only you can read, and sent to {title(row)} alone. "
        "Nothing shows while you paste it."
    )
    later = f"Without a key it rates nothing. Once you have one, run {files.program()} {AGAIN}."
    while True:
        typed = ui.ask_hidden(f"What is your {title(row)} key?", "optional", hint)
        if typed is None:
            ui.warn("This terminal would show the key, so it is not asked for", f"put {row.keys[0]}=<key> in {file}")
            return ""
        if typed.strip("'\"").casefold() == asking.BACK:
            raise asking.BackError
        key = typed.strip("'\" ")
        if not key:
            ui.say(later, indent="  ")
            return ""
        if key.isascii() and key.isprintable() and " " not in key:
            os.environ[row.keys[0]] = key
            return key
        ui.warn("That is no key: it has a space or another sign that none has")
        hint = ""


def keep_key(row: ai.Provider, key: str) -> None:
    """Save the key in the key file, and nowhere else."""
    file = ui.short(files.env_file())
    try:
        files.save_key(row.keys[0], key)
    except OSError as e:
        ui.warn(f"The key could not be saved in {file}: {e.strerror}", f"put {row.keys[0]}=<key> there yourself")
    else:
        ui.ok(f"Saved the key in {file}", "readable only by you")


def try_out(raw: dict[str, Any]) -> llm.ClaudeError | None:
    """What is wrong when the AI in these settings, which may not be written yet, is asked one short question."""
    cfg = settings.load(raw)
    settings_file.keep_settings(cfg)
    try:
        return llm.first_question(cfg)
    finally:
        settings_file.keep_settings(None)
