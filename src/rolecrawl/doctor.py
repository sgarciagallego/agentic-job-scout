#!/usr/bin/env python3
"""Whether rolecrawl can work here: each part of your setup, tried now, and what puts right the ones that fail.

`status` reads what has happened, and this finds out what will. It asks each program and connection itself, side by
side and for a few seconds at most. It changes nothing, installs nothing and asks the AI nothing. `init` ends with the
same checks.

A check's `text` is all that `--report` prints of it, for a public bug report. So it is always rolecrawl's own words,
with no name, path or value of yours, and none of another program's either. Those go in `said`, `fix` or `each`.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import sys
import time
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

from . import (
    ai,
    ai_claude_code,
    ai_program,
    answers,
    choose_ai,
    common,
    draft,
    files,
    llm,
    render,
    research,
    run,
    schedule,
    scratch,
    settings,
    status,
    ui,
)
from .common import Config
from .status import counted, in_two

FINE, WRONG, LOOK, ASIDE = "fine", "wrong", "look", "aside"
TRY = 6.0  # seconds that each program and connection has to answer
ALL_TRIES = 8.0  # and all of them, side by side


class Check(NamedTuple):
    """One part of the setup, as it is now. Its words follow the name of its group and a colon, as in "Draft: …"."""

    mark: str  # FINE, WRONG for a part that cannot work, LOOK for one that needs you, ASIDE for neither
    text: str  # public: nothing of yours in it
    fix: str = ""  # for your screen alone, as are the rest: what puts it right, in whole sentences
    said: str = ""  # what your screen says in place of `text`
    each: tuple[str, ...] = ()  # each mistake
    first: str = ""  # what `init` calls it when it says what to fix first, and "" for what stops no setup
    later: bool = False  # whether `init` has it among its next steps, so that it leaves it out here


Group = tuple[str, list[Check]]
FIND, RATE, DRAFT, SEE, DAILY = "Find jobs", "Rate them", "Draft a CV and letter", "See them", "Run every day"
TRYING = "Trying each part, which takes a few seconds."


def mid(said: str) -> str:
    """A sentence of another module's, to follow "Find jobs: ". A name keeps its capital."""
    opens = said.partition(" ")[0] in ("The", "Your", "No", "You", "A")
    return (said[:1].lower() + said[1:] if opens else said).rstrip(".")


# ---------- what is tried side by side ----------


class Tries:
    """Each part that a program, a drive or a connection answers for, asked at once. What is late is left behind."""

    def __init__(self) -> None:
        self.end = time.monotonic() + ALL_TRIES

    def start[T](self, ask: Callable[[], T], late: T) -> Callable[[], T]:
        """Ask now. What comes back waits for the answer, and gives `late` when there is none in time."""
        work: Future[T] = status.beside(ask)

        def answer() -> T:
            try:
                return work.result(max(0.0, self.end - time.monotonic()))
            except TimeoutError:
                if work.done():  # the work raised it itself
                    raise
                return late

        return answer


NO_JOB_BOARD = Check(WRONG, "no job board answers", "Check your internet connection, and any firewall or proxy.")


def job_boards() -> Check:
    return Check(FINE, "job boards answer") if run.reachable() else NO_JOB_BOARD


def ais(cfg: Config, *steps: str) -> dict[str, llm.Chosen]:
    """What does each of these steps, once for each AI."""
    return {by.provider.name: by for by in llm.asked_in(cfg, steps)}


# What an AI lacks, in a report's words. On your screen, the error of a call says it.
LACKS = {
    ai.Fault.MISSING: "{} is not here, or cannot be used as it is",
    ai.Fault.NO_KEY: "there is no key for {}",
    ai.Fault.SIGNED_OUT: "{} is signed out",
}


def no_word(by: llm.Chosen) -> Check:
    name, fix = choose_ai.title(by.provider), f"Run {by.provider.program} to see."
    if schedule.in_image():  # where nobody can start it by hand
        fix = f"To be sure, {ai.sign_in(by.provider)}."
    return Check(LOOK, f"{name} did not say whether you are signed in", fix)


def the_ai(by: llm.Chosen) -> Check:
    """Whether an AI is ready to be asked as you, as far as that shows without a question to it."""
    row, name = by.provider, choose_ai.title(by.provider)
    if ai_program.switched_off():
        return Check(WRONG, "calls to the AI are switched off", "Unset ROLECRAWL_NO_AI, then try again.")
    try:
        signed_in = llm.signed_in(by, TRY)
    except llm.ClaudeError as e:
        said, fix = in_two(str(e))
        lacks = LACKS.get(e.fault, "{} cannot be used yet").format(name)
        first = ""
        if e.fault in (ai.Fault.MISSING, ai.Fault.BLOCKED):  # a key or a sign-in can follow the setup
            first = name if row.program else "the anthropic package"
        return Check(WRONG, lacks, fix, mid(said), first=first)
    if row.own_server:
        return server(by)
    if not row.program:  # whether the key is taken, only a call can say
        return Check(FINE, f"there is a key for {name}")
    if signed_in:
        return Check(FINE, f"you are signed in to {name}")
    if row.renewed and os.environ.get(row.renewed):
        return Check(FINE, f"there is a token for {name}")
    return no_word(by)


def server(by: llm.Chosen) -> Check:
    """Whether anything answers where a server of your own should be."""
    with suppress(ValueError):
        at = urlsplit(by.provider.url)
        if at.hostname and run.reachable((at.hostname, at.port or (443 if at.scheme == "https" else 80))):
            return Check(FINE, f"{mid(by.provider.label)} answers")
    where = " at the address in ai_url" if by.provider.url != ai.PROVIDERS[by.provider.name].url else ""
    return Check(WRONG, f"{mid(by.provider.label)} does not answer{where}", by.provider.start)


OUT_OF_ENV = "Take it out of .env on the server, then run docker compose up -d there."
NO_PDF_YET = Check(
    LOOK, f"the browser made no PDF within {TRY:.0f} seconds", "The computer may be busy. Try again in a minute."
)


def pdf_printer(cfg: Config) -> Check:
    """Whether the browser is here and prints a page, tried with one that has nothing of yours."""
    try:
        program = render.browser()
    except render.RenderError as e:
        fix = to_install("browser")
        if given := os.environ.get("CHROME_PATH"):
            fix = f"{str(e)[0].upper()}{str(e)[1:]}."
            if schedule.in_image():
                fix = f"CHROME_PATH is {given}, which is not a file in the container. {OUT_OF_ENV}"
        return Check(WRONG, "there is no browser to make PDFs with", fix)
    try:
        with scratch.folder(scratch.PRINT) as work:
            files.write_text(work / "try.html", "<!doctype html><title>Test</title><p>Test</p>")
            nothing: Config = {"master_cv_path": None, "writing_guides": [], "secrets_file": None, "applicant_name": ""}
            render.to_pdf(work / "try.html", cfg | nothing, limit=TRY)
    except render.SlowError:
        return NO_PDF_YET
    except (OSError, render.RenderError) as e:
        last = str(e).partition("Try again. ")[2] or f"It failed with: {e}"
        other = to_install("browser") if schedule.in_image() else "To use another browser, put its path in CHROME_PATH."
        fix = f"{last.rstrip('.')}. {other}"
        return Check(WRONG, "the browser makes no PDF", fix, f"{ui.short(program)} makes no PDF")
    return Check(FINE, "the browser makes PDFs", said=f"{Path(program).stem} makes PDFs")


def to_install(program: str) -> str:
    """How to install a program, as a sentence. The container has each of them in its image."""
    from .init import hint  # here: init imports this module

    if schedule.in_image():
        return "The image has it: build or download the image again, outside the container."
    return f"To install it: {hint(program)}."


# ---------- each group, by what you can do with it ----------


def setup(problems: list[status.Problem]) -> list[Check]:
    """Your settings, and a step that init has left."""
    checks = []
    for p in problems:
        text = "an update left a step for init"
        if p.label == status.SETTINGS:
            text = f"your settings have a mistake{in_which(p.each)}"
        elif p.what == status.NOT_SET_UP_HERE:
            text = "rolecrawl is not set up here yet"
        checks.append(Check(WRONG, text, p.fix, mid(p.what), p.each))
    return checks or [Check(FINE, "your settings have no mistake")]


def in_which(mistakes: tuple[str, ...]) -> str:
    """', in salary_floor and work_setup': the settings by name, and never one that you made up, or its value."""
    known = sorted({m.partition(":")[0] for m in mistakes} & settings.SETTINGS.keys())
    return f", in {ui.joined(known)}" if known else ""


def own_files(vault: Path | None = None) -> list[Check]:
    """The folders rolecrawl keeps its own files in, and the disk they are on, unless your `vault` is on it too."""
    folders = {"data": common.DATA, "state": common.STATE, "cache": common.CACHE}
    checks = []
    if locked := [name for name, folder in folders.items() if not can_write(folder)]:
        where = ui.joined([ui.short(folders[name]) for name in locked])
        fix = f"Let your account write to {where}, and check that the disk is not read-only."
        if schedule.in_image():
            fix = f"On the server, give the data folder to the container's user. See {ui.page('deployment.md#cannot-be-written-to')}"
        text = f"rolecrawl cannot write to its {ui.joined(locked)} folder{'s' if locked[1:] else ''}"
        checks.append(Check(WRONG, text, fix))
    disk, full = status.made(common.CACHE), None
    if not (full := status.disk_full(disk, "the adverts that a run saves", status.ROOM_FOR_ADVERTS)):
        disk = status.made(common.STATE)
        full = status.disk_full(disk, "rolecrawl's own files")
    if full and not (vault and on_one_disk(vault, disk)):  # one repair is enough
        checks.append(Check(WRONG, "the disk with rolecrawl's files is full", full.fix, mid(full.what)))
    return checks


def on_one_disk(one: Path, other: Path) -> bool:
    """Whether two folders are on the same disk, as far as the system says."""
    with suppress(OSError):
        return one.stat().st_dev == other.stat().st_dev
    return False


def can_write(folder: Path) -> bool:
    """Whether files can be made in `folder`, or it can be made. Nothing is written to find out."""
    return os.access(status.made(folder), os.W_OK | os.X_OK)


NO_EVIDENCE_YET = Check(
    WRONG, "your evidence file did not answer", "Check the drive that it is on, or what syncs it. Then try again."
)


def your_evidence(cfg: Config) -> Check:
    """Your evidence file, by the words that a run stops with."""
    path = Path(cfg["evidence_file"])
    if stop := status.no_evidence(cfg):
        text = "your evidence file cannot be used" if path.is_file() else "your evidence file is not there"
        still = path.is_file() and "placeholders" in stop.what
        text = "your evidence is still the template, so no run starts" if still else text
        return Check(WRONG, text, stop.fix, mid(stop.what), later=still)
    try:
        left = run.unfilled_evidence(cfg)
    except OSError as e:
        fix = f"{ui.short(path)}: {e.strerror}. Let your account read it."
        return Check(WRONG, "your evidence file cannot be read", fix)
    if left:
        text = f"your evidence still has {counted(len(left), 'placeholder')} of the template"
        return Check(LOOK, text, f"Put your own facts there: {ui.short(path)}.")
    return Check(FINE, "your evidence is filled in")


def own_copies() -> list[Check]:
    """Your own copies of the prompts and lists that rolecrawl ships, whose names are its own."""
    checks, fine = [], []
    for rel in files.overrides():
        if found := mistakes_in(rel):
            text, fix = f"your own copy of {rel} has a mistake", f"Correct it in {ui.short(files.user_dir() / rel)}."
            checks.append(Check(WRONG, text, fix, each=tuple(found), first=f"your copy of {rel}"))
        else:
            fine.append(rel)
    if fine:
        checks.append(Check(FINE, f"your own copy of {ui.joined(fine)} is used"))
    if research.old_prompt():
        text = f"your own copy of {research.OLD_DEEP_PROMPT} is no longer read"
        checks.append(Check(LOOK, text, research.OLD_PROMPT_FIX))
    return checks


def copies_to_mend() -> list[str]:
    """What `init` calls each of your own copies that has a mistake, as no advert can be rated until it is mended."""
    return [c.first for c in own_copies() if c.first]


def mistakes_in(rel: str) -> list[str]:
    """What stops rolecrawl from reading your own copy of a prompt or a list."""
    mine = files.user_dir() / rel
    try:
        if rel.startswith("prompts/"):
            return files.prompt_problems(Path(rel).stem)
        if mine.suffix == ".toml":
            files.reference(mine.stem)
        elif mine.suffix == ".json":
            json.loads(files.own_text(mine))
    except SystemExit as e:
        return [str(e)]
    except OSError as e:
        return [f"{ui.short(mine)} cannot be read: {e.strerror}"]
    except json.JSONDecodeError as e:
        return [f"{ui.short(mine)} is not JSON any more on line {e.lineno}"]
    return []


def key_not_used(cfg: Config) -> list[Check]:
    """A key in rolecrawl's own key file that no AI here takes. One that is set for other programs is no matter."""
    saved = files.read_env(files.env_file())[0] or {}
    if not ai_claude_code.key_unused(cfg) or not any(saved.get(name) for name in ai_claude_code.API_CREDENTIALS):
        return []
    said, fix = in_two(ai_claude_code.KEY_UNUSED)
    return [Check(ASIDE, "there is a key that Claude Code is not given", fix, mid(said))]


def master_cv(cfg: Config) -> Check:
    path = Path(cfg["master_cv_path"])
    if path.suffix.lower() not in answers.HTML:
        return Check(WRONG, "your master CV is not an HTML file", "Correct master_cv in config.toml.")
    if not path.is_file():
        fix = f"{files.program()} init makes a new one, or correct master_cv in config.toml."
        return Check(WRONG, "your master CV is not there", fix, f"there is no file at {ui.short(path)}")
    try:
        draft.master_parts(cfg)
    except (OSError, ValueError, SystemExit, draft.DraftError) as e:
        said, fix = in_two(str(e))
        return Check(LOOK, "your master CV is not ready for a draft", fix, mid(said), later=True)
    return Check(FINE, "your master CV is filled in")


NO_MASTER_YET = Check(
    WRONG, "your master CV did not answer", "Check the drive that it is on, or what syncs it. Then try again."
)


def drafting(master: Check, browser: Check, writers: list[Check]) -> list[Check]:
    if browser.mark == WRONG and master.mark == LOOK:  # drafting is set up once your master CV is filled in
        browser = browser._replace(mark=LOOK, text=f"{browser.text}, which your first draft needs")
    checks = [master, browser, *writers]
    for program, package, what in (
        (files.program_path("pdftotext"), "poppler", "pdftotext is not here, so a draft is checked in its HTML alone"),
        (
            files.program_path("node", ai_program.ENV["PATH"]),
            "node",
            "Node.js is not here, so a letter's prose is not checked",
        ),
    ):
        if not program:
            checks.append(Check(ASIDE, what, to_install(package)))
    return checks


def the_board(cfg: Config, vault: status.Vault) -> list[Check]:
    """Your vault, and what the board needs in it."""
    from . import tracker  # here: it imports status, through publish

    checks = []
    for p in vault.problems:
        if p.label == status.VAULT:
            checks.append(Check(WRONG, "your vault is away, or cannot be used", p.fix, mid(p.what)))
        elif p.label == status.DISK:
            checks.append(Check(WRONG, "the disk with your vault is full", p.fix, mid(p.what)))
    if checks:
        return checks
    base, snippet, types = tracker.paths(cfg)
    if not base.is_file():
        checks.append(Check(WRONG, "the board's file is missing", f"{files.program()} tracker writes it again."))
    if snippet.is_file() and not switched_on(snippet, types):
        fix = (
            f"To turn them on, open Settings, Appearance in Obsidian, and switch on {snippet.stem} under CSS snippets."
        )
        checks.append(Check(ASIDE, "the board's colours are off", fix, later=True))
    return [Check(FINE, "your vault is there, and can be written to"), *checks]


def switched_on(snippet: Path, types: Path) -> bool:
    """Whether Obsidian has the snippet on, by its own file. True when that cannot be told.

    So it is where Obsidian keeps no file of its own, as on a server that gets your notes and not its settings. `types`
    is there all the same, as rolecrawl writes it.
    """
    look = types.with_name("appearance.json")
    with suppress(OSError, ValueError, AttributeError):
        return snippet.stem in (json.loads(look.read_text(encoding="utf-8")).get("enabledCssSnippets") or [])
    return look.is_file() or not [f for f in types.parent.glob("*.json") if f != types]


def every_day(cfg: Config, vault: status.Vault, system: status.System, twice: bool, stopped: bool) -> list[Check]:
    """The schedule and the watcher, by what `status` knows of them, and whether systemd has the timer `stopped`."""
    now, lines = datetime.now(), vault.lines
    watching = status.watcher(vault.board or status.Board(), lines or {}, system, now)
    plan = status.next_run(cfg, lines, system, watching, now, schedule.watcher_runs())
    checks = [c for c in (scheduled_copy(system),) if c]
    if twice:
        fix = "Remove its rolecrawl lines with crontab -e."
        checks.append(Check(LOOK, "your crontab starts the runs too, so each one happens twice", fix))
    if long := status.long_run(now):
        checks.append(Check(LOOK, "a run has gone on for too long", long.fix, mid(long.what)))
    if stopped:
        fix = f"{files.program()} schedule starts it, or says why systemd will not."
        checks.append(Check(WRONG, "the timer is installed but not started, so it starts no run", fix))
    elif plan.problem:
        off = not plan.at
        text = "the timer that starts the runs is off" if off else "a run is overdue, or the runs keep older times"
        checks.append(Check(WRONG if off else LOOK, text, plan.problem.fix, mid(plan.problem.what)))
    elif plan.at:
        checks.append(Check(FINE, "the next run is planned", said=f"the next run is {status.on(plan.at, now)}"))
    elif system.cron:
        checks.append(Check(FINE, "cron starts the runs"))
    elif plan.words.startswith(status.NOT_KNOWN):
        checks.append(Check(ASIDE, "when the next run is could not be found out", said=f"the next run is {plan.words}"))
    elif watching.state != status.STOPPED:
        checks.append(Check(ASIDE, "no runs are planned, so each starts only when you start it", status.steps().runs))
    if watching.problem:
        text = {
            status.STOPPED: "the watcher has stopped",
            status.RUNNING: "the watcher runs, and does not read every card",
        }.get(watching.state, "cards wait, and nothing watches the board")
        text = "the watcher was not started yet" if watching.words == status.NOT_STARTED else text
        mark = LOOK if watching.state == status.NOT_SET_UP else WRONG
        # In the container, `docker compose up -d` comes after init, whose next steps say so
        checks.append(Check(mark, text, watching.problem.fix, mid(watching.problem.what), later=schedule.in_image()))
    elif watching.state == status.RUNNING:
        checks.append(Check(FINE, "the board is watched"))
    elif watching.state == status.NOT_SET_UP and (plan.at or system.cron):
        checks.append(Check(ASIDE, "nothing watches the board, so the cards you move wait", status.steps().watcher))
    if render.system() == "linux" and at_a_desktop() and not shutil.which("notify-send"):
        fix = "To get them, install libnotify, or name an address in notify_url."
        checks.append(Check(ASIDE, "notify-send is not here, so you get no alerts on your desktop", fix))
    return checks


def at_a_desktop() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def scheduled_copy(system: status.System) -> Check | None:
    """What is wrong with the copy of rolecrawl that the schedule starts. None when it is this one, or there is no saying."""
    if not (started := schedule.what_it_starts(system.cron or [])):
        return None
    python, code = started
    again = f"To start this one, run {files.program()} schedule."
    if system.cron:
        again = f"{files.program()} schedule gives the lines for your crontab."
    if not (code / "rolecrawl" / "__main__.py").is_file():
        return Check(
            WRONG, "the schedule starts a copy of rolecrawl that is gone", f"It looks in {ui.short(code)}. {again}"
        )
    if not shutil.which(python):
        return Check(WRONG, "the schedule starts a Python that is gone", f"It starts {ui.short(python)}. {again}")
    if code.resolve() != files.SHIPPED.parent.resolve():
        text = "the schedule starts another copy of rolecrawl than this"
        return Check(LOOK, text, f"It looks in {ui.short(code)}. {again}")
    return None


def runs_twice() -> bool:
    """Whether your crontab starts the runs beside a timer or a watcher that does."""
    others = schedule.timer_installed() or schedule.watcher_runs()
    return bool(others and not schedule.in_image() and schedule.cron_runs(schedule.ASK_WITHIN))


# ---------- the command ----------


def look(cfg: Config | None, problems: list[status.Problem]) -> list[Group]:
    """Every check, in the groups they are shown in. Without your settings, only what does not need them."""
    tries = Tries()
    network = tries.start(job_boards, NO_JOB_BOARD)
    if not cfg:
        return [(FIND, [*setup(problems), network(), *own_files()])]
    drafts = bool(cfg.get("master_cv_path"))
    raters, writers = ais(cfg, "review", "research"), ais(cfg, "drafts") if drafts else {}
    asked = {name: tries.start(asking(by), no_word(by)) for name, by in (writers | raters).items()}
    evidence = tries.start(lambda: your_evidence(cfg), NO_EVIDENCE_YET)
    vault = tries.start(status.Vault(cfg).read_in_time, status.Vault(cfg))
    system = tries.start(status.ask_system, status.System(None, None))
    twice = tries.start(runs_twice, late=False)
    stopped = tries.start(schedule.timer_stopped, late=False)
    if drafts:
        master = tries.start(lambda: master_cv(cfg), NO_MASTER_YET)
        browser = tries.start(lambda: pdf_printer(cfg), NO_PDF_YET)
        only = [asked[name]() for name in writers if name not in raters]
        documents = drafting(master(), browser(), only)
    else:
        fix = "To start, set master_cv in config.toml."
        documents = [Check(ASIDE, "no master CV is set, so nothing is drafted", fix)]
    found = vault()
    if found.step and not problems:
        problems = [status.Problem("Setup", *found.step)]
    full = any(p.label == status.DISK for p in found.problems)
    return [
        (FIND, [*setup(problems), network(), *own_files(Path(cfg["vault"]) if full else None)]),
        (RATE, [*(asked[name]() for name in raters), evidence(), *own_copies(), *key_not_used(cfg)]),
        (DRAFT, documents),
        (SEE, the_board(cfg, found)),
        (DAILY, every_day(cfg, found, system(), twice(), stopped())),
    ]


def asking(by: llm.Chosen) -> Callable[[], Check]:
    return lambda: the_ai(by)


def about() -> str:
    """This rolecrawl and what it runs on, as a bug report needs it."""
    from .cli import version  # here: it starts this module
    from .init import linux  # and init imports it

    if schedule.in_image():
        kind = "the container"
    else:
        kind = "a clone" if (files.ROOT / "rolecrawl").is_file() else "installed"
    system = {"darwin": f"macOS {platform.mac_ver()[0]}", "win32": f"Windows {platform.version()}"}.get(sys.platform)
    here = linux()
    system = system or " ".join(filter(None, (here.get("NAME", platform.system()), here.get("VERSION_ID"))))
    return f"rolecrawl {version()} ({kind}), {system}, Python {platform.python_version()}"


SHOWN: dict[str, Callable[[str, str], None]] = {FINE: ui.ok, WRONG: ui.fail, LOOK: ui.warn, ASIDE: ui.aside}


def show(groups: list[Group], report: bool = False) -> None:
    """A line for each group that works, and one for each thing in it that does not. A report has both, and no more than
    each `text`."""
    for title, checks in groups:
        fine = [c.text if report else c.said or c.text for c in checks if c.mark == FINE]
        if fine and (report or not any(c.mark in (WRONG, LOOK) for c in checks)):
            ui.ok(f"{title}: {ui.joined(fine)}")
        for c in checks:
            if c.mark == FINE:
                continue
            fix = "" if report else c.fix
            SHOWN[c.mark](f"{title}: {c.text if report else c.said or c.text}{'.' if fix else ''}", fix)
            for mistake in () if report else c.each:
                ui.item(mistake)


def verdict(groups: list[Group]) -> str:
    """The last line: how much there is to do."""
    marks = [c.mark for _, checks in groups for c in checks]
    wrong, worth = marks.count(WRONG), marks.count(LOOK)
    if not wrong:
        said = "Everything you have set up works."
        return f"{said} {counted(worth, 'thing')} need{'s' if worth == 1 else ''} a look." if worth else said
    return f"{counted(wrong, 'thing')} to fix" + (f", and {worth:,} to look at." if worth else ".")


A_MOMENT = 5.0  # seconds a watcher that init has just started has to take its lock


def at_the_end_of_init(cfg: Config) -> list[str]:
    """The same checks for `init`, shown, and what it has to say is to be fixed first."""
    ui.heading("Your setup")
    ui.hint(TRYING)
    end = time.monotonic() + A_MOMENT
    while (
        not schedule.in_image() and schedule.watcher_installed() and not schedule.at_work() and time.monotonic() < end
    ):
        time.sleep(0.1)
    groups = [(title, [c for c in checks if not c.later]) for title, checks in look(cfg, [])]
    show(groups)
    return [c.first for _, checks in groups for c in checks if c.first]


def main() -> None:
    me = files.program()
    ap = ui.parser(
        "Try each part of your setup now, and say what puts right the ones that do not work",
        [f"{me} doctor", f"{me} doctor --report   # to paste into a bug report"],
    )
    ap.add_argument(
        "--report",
        action="store_true",
        help="print it for a bug report, without your names, files, addresses or settings",
    )
    args = ap.parse_args()
    ui.hint(TRYING)
    groups = look(*status.trouble())
    with ui.result():
        ui.say(ui.paint(about(), ui.BOLD))
        ui.say()
        show(groups, args.report)
        ui.say()
        ui.say(verdict(groups))
    if args.report:
        ui.hint("It leaves out your names, files, addresses and settings. Read it before you post it all the same.")
    if any(c.mark == WRONG for _, checks in groups for c in checks):
        sys.exit(1)


if __name__ == "__main__":
    main()
