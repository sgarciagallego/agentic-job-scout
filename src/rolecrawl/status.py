#!/usr/bin/env python3
"""How things stand: what needs you, the last and next run, the watcher, the board and the AI.

`status` prints it, and Status.md beside the tracker opens with it, from the same functions. They read files: they connect
to nothing, never call the AI, and `status` writes nothing. It also asks the AI's own program whether you are signed in,
which is no call. So a problem is what was last seen of it, and never a claim that something works now. One is listed only
when there is something for you to do about it, and what could not be read is "not known", never "none".
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import Future
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple

from . import (
    after_update,
    ai,
    evidence_file,
    files,
    job_boards,
    llm,
    names,
    places,
    publish,
    reasons,
    roles,
    saved_files,
    schedule,
    settings,
    settings_file,
    systems,
    tracker,
    ui,
    vault_files,
    work_marks,
)
from . import notify as alerts
from .saved_files import CACHE, LOGS, STATE, locked
from .settings_file import Config
from .yaml_text import frontmatter

log = logging.getLogger(__name__)

# ---------- the lines of Status.md ----------

LAST_RUN, LAST_ATTEMPT, NEXT_RUN, WATCHER = "Last run", "Last attempt", "Next run", "Watcher"
NO_START = "A watcher cannot start"  # for a list of its computer's own
RULES, SETTINGS, DRAFTING, AI = "Your rules", "Settings", "Drafting now", "AI"
# Which work waits for the AI: the line of each alert's words
WAITS = {what: what[0].upper() + what[1:] for what in (names.WAITING, names.DRAFT_WAITING, names.ADD_WAITING)}
VAULT, DISK = "Vault", "Disk"
NOT_SET_UP_HERE = "rolecrawl is not set up here yet."
NOT_KNOWN = "not known"  # what a line says of what could not be read or asked, which is never "none"
# What a run or the watcher leaves in the note for the other, and for `status`, in the order the note has them. The
# rest of the note is worked out each time it is written.
KEPT = (LAST_RUN, LAST_ATTEMPT, NEXT_RUN, WATCHER, NO_START, *WAITS.values(), RULES, SETTINGS, DRAFTING, AI)
# At the end of a stop, hidden in Obsidian: the code of the computer whose own files are the reason (decision 0081)
COMPUTER, WHOSE = "computer", " %%computer {}%%"
# Also as a version that does not know it writes it back: with a backslash between the signs
MARK = re.compile(r"\s*%\\?%\s*computer\b")
MARKED = re.compile(MARK.pattern + r"\s+([0-9a-f]{6})\s*%\\?%\s*$")
# A watcher that cannot start is tried every half minute: it looks at the note once an hour, and renews its line once a
# day. GONE is how old a line can be, for "Last attempt" one of another computer.
LOOKS, AGAIN = timedelta(hours=1), timedelta(days=1)
GONE = {NO_START: timedelta(days=2), LAST_ATTEMPT: timedelta(days=7)}
WRITTEN = "%Y-%m-%d %H:%M"  # how the note gives a time
TIME = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d")
STALE = timedelta(minutes=30)  # a Watcher line older than this is of a watcher that has stopped

LATE = timedelta(hours=1)  # after a run was due, before it counts as missed: it can start late, and takes a while
SETTLED = 60.0  # seconds a note is left alone before its status counts as a slip: you may be typing it
AHEAD = timedelta(hours=2)  # a time further ahead of the clock than this was saved while the clock was wrong
ROOM, ROOM_FOR_ADVERTS = 50_000_000, 400_000_000  # bytes a disk needs: a run saves the adverts it reads, some 350 MB
ANSWER_WITHIN = 5.0  # seconds the vault has to answer: it can be on a drive that hangs
NAMED = 3  # cards named in one line, before the rest are counted


class Problem(NamedTuple):
    """Something for you to do."""

    label: str  # its line in Status.md
    what: str
    fix: str
    each: tuple[str, ...] = ()  # each mistake in the settings, for the screen alone, as one can quote a value


@dataclass
class Board:
    """The cards, as their notes say now."""

    counts: dict[str, int] = field(default_factory=dict)  # by status, in the order of the columns
    named: dict[str, list[str]] = field(default_factory=dict)  # the cards at each status
    slips: dict[str, str] = field(default_factory=dict)  # the status of each card that no column shows
    cloud: int = 0  # notes only in the cloud, which are left there
    drafting_since: datetime | None = None

    def waiting(self, label: str = "") -> int:
        """How many cards wait for the watcher and the AI: those that this line of WAITS is for, or all of them."""
        drafts, adds = self.counts.get(names.TO_DRAFT, 0), self.counts.get(names.TO_ADD, 0)
        return {WAITS[names.DRAFT_WAITING]: drafts, WAITS[names.ADD_WAITING]: adds}.get(label, drafts + adds)


class Watching(NamedTuple):
    """Whether something watches the board."""

    state: str  # RUNNING, STOPPED, NOT_SET_UP or UNKNOWN
    words: str
    problem: Problem | None = None
    elsewhere: bool = False  # on another computer that shares the vault, by what Status.md says


RUNNING, STOPPED, NOT_SET_UP, UNKNOWN = "running", "stopped", "not set up", ""
NOT_STARTED = "not started yet"  # the words for one that is STOPPED in a container that nobody has started


class Plan(NamedTuple):
    """The next run."""

    at: datetime | None
    words: str = ""  # why there is no time, or what to know beside it
    problem: Problem | None = None


class System(NamedTuple):
    """What the system's own programs say of the schedule. None for one that did not answer."""

    watcher: bool | None  # whether it starts the watcher by itself
    cron: list[str] | None  # the lines of your crontab that start the runs


def ask_system(watched: bool = False, runs: bool | None = None) -> System:
    """Ask before anything holds the lock on the shared files, as such a program can take some seconds to answer.

    `watched` and `runs` are the watcher's own word that it is at work and starts the runs. Nothing is asked that they
    answer, as on Windows each question opens a window when nothing has one.
    """
    if llm.saved:  # the demo schedules nothing, and starts no program
        return System(watcher=False, cron=[])
    by_itself = schedule.watcher_is_scheduler()
    watched = watched or schedule.at_work()
    others = by_itself or schedule.timer_installed() or (schedule.watcher_runs() if runs is None else runs)
    return System(
        True if watched and by_itself else schedule.watcher_installed(),
        [] if others else schedule.cron_runs(schedule.ASK_WITHIN),
    )


class Steps(NamedTuple):
    """What starts the watcher and the runs on this computer, as whole sentences."""

    again: str
    watcher: str
    runs: str


def steps() -> Steps:
    me = files.program()
    if systems.in_image():
        up = "docker compose up -d, outside the container"
        return Steps(
            "Run docker compose restart, outside the container.",
            f"Run {up}.",
            f"Take the command line out of compose.yaml, then run {up}.",
        )
    if not schedule.can_install():
        watch = f"Keep {me} watch running, as this system has no systemd to start it."
        return Steps(
            f"Stop it, then start {me} watch again.", watch, f"{me} schedule gives the lines for your crontab."
        )
    return Steps(
        f"{me} schedule starts it again.",
        f"{me} schedule sets up the watcher and the runs.",
        f"{me} schedule sets them up.",
    )


@dataclass
class Standing:
    """How things stand. None for the lines or the board that could not be read."""

    lines: dict[str, str] | None
    now: datetime
    problems: list[Problem]
    watching: Watching
    plan: Plan
    board: Board | None
    ai: str


# ---------- times and counts, as a person says them ----------


def on(at: datetime, now: datetime) -> str:
    """'today at 07:04', 'tomorrow at 07:00', or 'Sunday 20 December at 07:03'."""
    day = {-1: "yesterday", 0: "today", 1: "tomorrow"}.get((at.date() - now.date()).days)
    return f"{day} at {at:%H:%M}" if day else schedule.in_words(at)


def ago(seconds: float) -> str:
    """'20 seconds ago', '3 minutes ago', '2 hours ago'."""
    n, unit = int(max(seconds, 0)), "second"
    for size, larger in ((60, "minute"), (60, "hour"), (24, "day")):
        if n < size:
            break
        n, unit = n // size, larger
    return f"{counted(n, unit)} ago"


def counted(n: int, thing: str) -> str:
    return f"{n:,} {thing}{'' if n == 1 else 's'}"


def listed(cards: list[str]) -> str:
    """The first cards by name, and how many more."""
    more = f" and {len(cards) - NAMED} more" if len(cards) > NAMED else ""
    return "; ".join(cards[:NAMED]) + more


def when_said(line: str) -> datetime | None:
    """The first time that a line of Status.md gives."""
    found = TIME.search(line)
    with suppress(ValueError):  # a date that no month has, typed by hand
        return datetime.strptime(found[0], WRITTEN) if found else None
    return None


def when_was(line: str, now: datetime) -> datetime | None:
    """The time that a line gives for something that has happened, but for one that was saved while the clock was wrong."""
    at = when_said(line)
    return at if at and at <= now + AHEAD else None


def in_two(said: str) -> tuple[str, str]:
    """A message's first sentence, which says what is wrong, and the rest of it, which says what to do.

    Where a mistake in a file was noticed is no fix, so that sentence stays with the first.
    """
    first, _, rest = said.partition(". ")
    if rest.startswith(files.NOTICED):
        noticed, _, rest = rest.partition(". ")
        first = f"{first}. {noticed}"
    return first.rstrip(".") + ".", rest


# ---------- Status.md ----------

CLOSING = (
    f"If {NEXT_RUN} is in the past, the runs have stopped. If {WATCHER} is more than half an hour old, nothing acts on "
    "the board. `{me} status` says more, on the computer that runs it."
)


def status_file(cfg: Config) -> Path:
    path: Path = cfg["tracker_dir"] / "Status.md"
    return path


def whose(label: str) -> str:
    """Where status_lines puts the code at the end of that line."""
    return f"{COMPUTER}, {label}"


def status_lines(path: Path) -> dict[str, str]:
    """What Status.md says now, by label, so a run and the watcher each change their own lines only."""
    found = {}
    for line in files.note_text(path).splitlines() if path.exists() else []:
        m = re.match(r"- \*\*(.+?):\*\* (.*)$", line)
        if m and m.group(1) in KEPT:
            code = MARKED.search(m.group(2))
            found[m.group(1)] = as_said(MARK.split(m.group(2), maxsplit=1)[0])
            found[whose(m.group(1))] = code[1] if code else ""
    return found


CODE = re.compile(r"(`[^`]+`)")  # a command or a name in a message, which the note shows as code


def in_markdown(said: str) -> str:
    """A message for the note, with nothing in it but `code` read as Markdown, as it can quote a file's name."""
    return "".join(part if i % 2 else publish.md_text(part) for i, part in enumerate(CODE.split(said)))


def as_said(line: str) -> str:
    """The message that in_markdown wrote."""
    return "".join(part if i % 2 else re.sub(r"\\([\W_])", r"\1", part) for i, part in enumerate(CODE.split(line)))


def save_status(
    cfg: Config, lines: dict[str, str], system: System, watched: bool = False, runs: bool | None = None
) -> Path:
    """Write Status.md from its lines and how things stand, only when something changed, and never while the vault is away.

    `watched` and `runs` are the watcher's own word that the board is watched, and that it starts the runs.
    """
    path = status_file(cfg)
    try:
        roles.board_can_be_written(cfg)
    except roles.VaultAwayError as e:
        log.warning("Status.md was left as it was: %s", e.plain)
        return path
    text = note(standing(cfg, Vault(cfg).read(lines), system, watched=watched, runs=runs))
    if not path.exists() or files.note_text(path) != text:  # every write is a revision for a sync tool
        path.parent.mkdir(parents=True, exist_ok=True)
        vault_files.write_note(path, text)
    forget_right_lists()
    return path


def note(s: Standing) -> str:
    """Status.md: what needs you, then how things stand."""
    kept, planned = s.lines or {}, s.plan.words if s.plan.words.startswith(NOT_KNOWN) else f"none, {s.plan.words}"
    if s.plan.at:
        planned = ", ".join(filter(None, (s.plan.at.strftime(WRITTEN), s.plan.words)))
    lines = kept | {NEXT_RUN: planned, AI: s.ai}
    needs = {p.label: kept.get(p.label) or f"{p.what} {p.fix}" for p in s.problems}
    marks = {label: WHOSE.format(code) for label in KEPT if (code := kept.get(whose(label)))}
    out = [f"**Needs you:** {counted(len(needs), 'thing')}." if needs else nothing_needed(s), ""]
    if needs:
        out += [*(f"- **{label}:** {in_markdown(text)}{marks.get(label, '')}" for label, text in needs.items()), ""]
    rest = [label for label in KEPT if lines.get(label) and label not in needs]
    out += [f"- **{label}:** {in_markdown(lines[label])}{marks.get(label, '')}" for label in rest]
    return "\n".join([*out, "", CLOSING.format(me=files.program()), ""])


def nothing_needed(s: Standing) -> str:
    return "Nothing needs you." + ("" if s.plan.at or s.plan.words.startswith(NOT_KNOWN) else " No run is planned.")


def write_status(
    cfg: Config,
    when: str,
    added: int | None = None,
    problem: str = "",
    failed: int = 0,
    unresearched: Iterable[str] = (),
    rules: str = "",
) -> Path:
    """Record a run in Status.md beside the tracker: one that finished, or an attempt that stopped and why.

    A notification can fail to arrive, so this is the health signal in the place you already
    look. A run that stops says why here, and a next run in the past says that the runs themselves
    have stopped. `failed` is how many reviews failed, `unresearched` why companies were not researched, and `rules`
    what to say when your rules let nothing through.
    """
    system, settings_right = ask_system(), False
    with suppress(OSError, ValueError, SystemExit):
        settings_right = bool(settings_file.read_config())
    with locked():  # from reading its lines to writing them, so the watcher's lines are never lost
        lines = status_lines(status_file(cfg))
        if settings_right:  # what the watcher said of them is over
            lines.pop(SETTINGS, None)
        if added is None:  # this attempt stopped: keep what the last finished run said
            lines.setdefault(LAST_RUN, "none has finished yet")
            stopped = problem.startswith("Stopped ")  # a problem can open with the word: said once
            lines[LAST_ATTEMPT] = f"{when}, {'s' + problem[1:] if stopped else 'stopped: ' + problem}"
            lines[whose(LAST_ATTEMPT)] = this_computer() if for_own_files(cfg, problem) else ""
        else:
            lines[LAST_RUN] = f"{when}, {added} role{'s' if added != 1 else ''} added" + (
                f", {publish.reviews_failed(failed)}" if failed else ""
            )
            lines[LAST_RUN] += "".join(f". {why[0].upper()}{why[1:].rstrip('.')}" for why in unresearched)
            if not elsewhere(lines):
                lines.pop(LAST_ATTEMPT, None)
            lines[RULES] = rules
        return save_status(cfg, lines, system)


def tell_hung_run(cfg: Config, when: str) -> bool:
    """Say in Status.md, and once in an alert, that a run has gone on for too long. Whether one has."""
    why, first = work_marks.hung_run()
    if first:
        alerts.send(cfg, names.ALERT + names.RUN_STOPPED, names.short(why))
        alerts.heartbeat(cfg, ok=False, detail=why)
        try:
            write_status(cfg, when, problem=why)
        except (OSError, ValueError, saved_files.StateBusyError):
            # publish.log, as this function was there: a line in the log keeps the name it had
            publish.log.exception("could not write in the status note that a run goes on for too long")
    return bool(why)


# The starts at which the watcher sends the alert about a mistaken list, until it reaches you, and then each time that many
# more: a computer can wake with no network, and a service is started again every half minute. A run sends it at each start.
TRIES, THEN_EACH = (1, 2, 5, 20), 60


def tell_mistaken_lists(cfg: Config, mistakes: dict[str, str], until: str, by_run: bool = False) -> None:
    """Say in one alert, and in the log, which lists of your own to correct. `until` is what does not happen till then.

    Each mistake is told once, until its list is right. notices.json counts the starts for which nobody was reached.
    """
    if (telling := work_marks.start_work("lists")) is None:  # a run and the watcher can start in the same seconds
        alerts.leave_word()  # as the other one is telling you now
        return
    starts: dict[str, int] = {}

    def keep(notices: dict[str, Any]) -> dict[str, Any]:
        told = notices.get("lists", {})
        for name, why in mistakes.items():
            before, count = told.get(name, ("", 0))
            starts.setdefault(name, 1 if before != why else count and count + 1)
        return notices | {"lists": told | {name: [why, starts[name]] for name, why in mistakes.items()}}

    try:  # to remember it first, as an alert that nothing remembers would come back for ever
        try:
            saved_files.update_state("notices.json", keep, {})
        except (ValueError, TypeError, AttributeError):  # damaged: without it you are only told once more
            with saved_files.locked():
                saved_files.saved("notices.json").unlink(missing_ok=True)
                saved_files.update_state("notices.json", keep, {})
        if due := [name for name, n in starts.items() if n and (by_run or n in TRIES or n % THEN_EACH == 0)]:
            log.error("%s", " ".join(mistakes[name] for name in due))
            alert = names.ALERT + names.LISTS_WRONG, correct_lists(due, until)
            ways: list[Callable[[], bool]] = [lambda: alerts.post(cfg, *alert), lambda: alerts.desktop(*alert)]
            for arrived in ways if alerts.wanted(cfg, names.PROBLEMS) else ():
                if arrived():  # kept at once, as the next one can take ten seconds
                    starts |= dict.fromkeys(due, 0)
                    saved_files.update_state("notices.json", keep, {})
        if not any(starts.values()):
            alerts.leave_word()
    finally:
        work_marks.end_work(telling)


def correct_lists(wrong: Iterable[str], until: str) -> str:
    """Which lists to correct, as an alert says it: by their files' names, with nothing from what they hold."""
    if not os.access(files.user_dir() / "data", os.X_OK):
        return f"The data folder of your settings cannot be opened. {until} Status.md says what to do."
    which = [f"{name}.toml" for name in wrong]
    return f"Correct {ui.joined(which)}. {until} Status.md says what is wrong in {'it' if len(which) == 1 else 'them'}."


def forget_right_lists() -> None:
    """Forget what was told of each list that is right by now, so that a mistake which comes back is told again."""
    with suppress(
        OSError, ValueError, TypeError, AttributeError, saved_files.StateBusyError
    ):  # at the next write, then
        if told := saved_files.load_state("notices.json", {}).get("lists"):
            wrong = {name for name in told if files.list_problems(name)}
            if wrong != told.keys():
                saved_files.update_state("notices.json", lambda n: n | {"lists": {w: n["lists"][w] for w in wrong}}, {})


def write_no_start(cfg: Config, mistakes: dict[str, str]) -> None:
    """Say in Status.md that the watcher here cannot start for these lists, once your settings were found right.

    For the same mistakes, it looks at the note once an hour. For a day, it leaves a line of another computer there, or
    a note that another one's watcher keeps: the two would write over each other.
    """
    now, which, why = datetime.now(), [f"{name}.toml" for name in mistakes], " ".join(mistakes.values())
    them = "it" if len(which) == 1 else "them"
    said = f" for {ui.joined(which)}. Correct {them} on the computer where {files.program()} status names {them}."
    with locked():  # from reading its lines to writing them, so a run's lines are never lost
        at, _, before = str(own_words().get("no_start", "")).partition(", ")
        last = when_was(at, now) if before == why else None
        if last and now - last <= LOOKS:
            return
        lines, system = status_lines(status_file(cfg)), ask_system()
        theirs, line, seen = elsewhere(lines, NO_START), lines.get(NO_START, ""), watcher(Board(), lines, system, now)
        since = when_was(line, now)
        stays = not theirs and line.endswith(said) and since and now - since <= AGAIN
        if last and now - last <= AGAIN and (theirs or (stays and seen.elsewhere and seen.state == RUNNING)):
            return
        if not stays:
            lines |= {NO_START: f"it stopped at {now:{WRITTEN}}{said}", whose(NO_START): this_computer()}
        lines.pop(SETTINGS, None)
        if status_lines(save_status(cfg, lines, system)).get(NO_START) == lines[NO_START]:  # the vault was there
            keep_own(no_start=f"{now:{WRITTEN}}, {why}")


def write_watcher_status(
    cfg: Config,
    when: str,
    drafting: list[str],
    waiting: str = "",
    what: str = names.WAITING,
    settings_wrong: str = "",
    runs: bool = False,
) -> Path:
    """Record in Status.md that the board is being watched, and what is being drafted or why work is waiting.

    `what` says which work waits, in the words of its alert. `settings_wrong` says why a change to config.toml is not in
    use, and `runs` whether this watcher starts the runs.
    """
    system = ask_system(watched=True, runs=runs)
    with locked():  # from reading its lines to writing them, so a run's lines are never lost
        lines = status_lines(status_file(cfg))
        lines[WATCHER] = f"last checked the board at {when}"
        if not elsewhere(lines, NO_START):
            lines.pop(NO_START, None)
        label = WAITS[what]
        if (label, waiting) != waits(lines):  # the same reason keeps the time it was first seen
            lines |= dict.fromkeys(WAITS.values(), "")
            lines[label] = f"since {when}, {waiting}" if waiting else ""
        lines[DRAFTING] = (
            f"{', '.join(sorted(drafting))}. A draft usually takes {names.DRAFT_TAKES}." if drafting else ""
        )
        lines[SETTINGS] = settings_wrong
        written = save_status(cfg, lines, system, watched=True, runs=runs)
        keep_own(watcher=when, no_start="")  # so that a mistake which comes back is written again
        return written


def own_words() -> dict[str, Any]:
    """What this computer wrote last in Status.md, where another one that shares the vault writes too."""
    with suppress(OSError, ValueError, TypeError):
        return dict(saved_files.load_state("status.json", {}))
    return {}


def this_computer() -> str:
    """The code of this computer, made once at random: its name would say whose it is, in a note that others may see."""
    if not own_words().get(COMPUTER):
        keep_own(computer=secrets.token_hex(3))
    return str(own_words().get(COMPUTER, ""))


def keep_own(**wrote: str) -> None:
    """Remember this for own_words, under the lock that it was written with."""
    with suppress(OSError):  # a file that cannot be opened is left as it is, with this computer's code in it
        try:
            kept = dict(saved_files.load_state("status.json", {}))
        except (ValueError, TypeError):
            kept = {}
        saved_files.save_state("status.json", {k: v for k, v in (kept | wrote).items() if v != ""})


# ---------- the vault, which can be on a drive that hangs ----------


@dataclass
class Vault:
    """What status reads in the vault. None for what could not be read, which is never the same as none."""

    cfg: Config
    lines: dict[str, str] | None = None  # of Status.md
    board: Board | None = None
    tracker: Path | None = None
    problems: list[Problem] = field(default_factory=list)
    step: tuple[str, str] | None = None  # what init has left to do in it

    def read(self, lines: dict[str, str] | None = None) -> Vault:
        """Read it all, with these lines when they were read before."""
        self.lines = lines
        if gone := vault_away(self.cfg, roles.board_is_there):
            self.problems = [gone]
            return self
        found = (disk_full(Path(self.cfg["vault"]), "your vault"), vault_away(self.cfg, roles.board_can_be_written))
        self.problems = [p for p in found if p]
        if lines is None:
            self.problems += [p for p in (no_evidence(self.cfg),) if p]
            with suppress(OSError, ValueError, files.InCloud):
                self.lines = status_lines(status_file(self.cfg))
            self.step = after_update.init_step(self.cfg)
            self.tracker = tracker.base_path(self.cfg)
        with suppress(OSError):
            self.board = board(self.cfg)
        return self

    def read_in_time(self) -> Vault:
        """Read it all, or what can be read within ANSWER_WITHIN. A read that hangs is left behind."""
        if whole := in_time(beside(self.read)):
            return whole
        so_far = replace(self)
        what = f"Your vault at {ui.short(self.cfg['vault'])} did not answer within {ANSWER_WITHIN:.0f} seconds."
        so_far.problems = [Problem(VAULT, what, "Check the drive that it is on, or what syncs it. Then try again.")]
        return so_far


def beside[T](work: Callable[[], T]) -> Future[T]:
    """Do this work beside the rest. In no pool, as one waits at the end for what hangs."""
    ended: Future[T] = Future()

    def do() -> None:
        try:
            ended.set_result(work())
        except (Exception, SystemExit) as e:  # noqa: BLE001 - raised by result(), where the command's own errors are
            ended.set_exception(e)

    threading.Thread(target=do, daemon=True).start()
    return ended


def in_time[T](work: Future[T]) -> T | None:
    """What the work gives within ANSWER_WITHIN, or None when it takes longer."""
    try:
        return work.result(ANSWER_WITHIN)
    except TimeoutError:
        if work.done():  # the work raised it itself
            raise
        return None


def disk_full(folder: Path, what: str, need: int = ROOM) -> Problem | None:
    """A disk with no room for a run. One that reports no size, as some network drives do, is passed over."""
    with suppress(OSError):
        disk = shutil.disk_usage(folder)
        if disk.total and disk.free < need:
            return Problem(
                DISK,
                f"The disk with {what} has {disk.free // 1_000_000} MB left, and it needs {need // 1_000_000} MB.",
                "Free some space there, as the runs and the drafts stop without it.",
            )
    return None


def made(folder: Path) -> Path:
    """The folder, or before the first run made it the nearest above it, which is on the disk where it will be."""
    return next((f for f in (folder, *folder.parents) if f.is_dir()), folder)


def vault_away(cfg: Config, look: Callable[[Config], bool]) -> Problem | None:
    """What a look at the vault says when it is away or cannot be used, in the words that every command has for it."""
    try:
        look(cfg)
    except roles.VaultAwayError as e:
        what = f"{e.what}, so no run starts and nothing acts on your cards."
        return Problem(
            VAULT, what, e.says("no run starts and nothing acts on your cards", "").removeprefix(what).strip()
        )
    return None


def no_evidence(cfg: Config) -> Problem | None:
    """An evidence file that no run can rate adverts against, in the words that a run stops with."""
    try:
        with suppress(OSError):
            evidence_file.stop_for_unfilled_evidence(cfg)
    except SystemExit as e:  # files.NotTextError too
        return Problem("Your evidence", *in_two(str(e.code).removesuffix(" Nothing was changed.")))
    return None


# ---------- what needs you ----------


def mistakes_in(rel: str) -> list[str]:
    """What stops rolecrawl from reading your own copy of a prompt or a list, for `doctor` too. It never raises."""
    folder, name = Path(rel).parent.name, Path(rel).stem
    if folder == "prompts":
        return files.what_stops(rel, lambda: files.prompt_problems(name))
    found = files.list_problems(name) if folder == "data" else []
    more = {"models": wrong_prices, "places": own_country}.get(name)
    return found or (files.what_stops(rel, more) if more else [])


def wrong_prices() -> list[str]:
    """A stop for a price that no answer could be counted with, of any AI. [] when there is none."""
    for name in ai.PROVIDERS:
        llm.prices(name)
    return []


def own_country() -> list[str]:
    """A stop for what your own country lacks in places.toml, by your settings. [] when there is none."""
    try:
        cfg = settings_file.config()
    except (OSError, ValueError, SystemExit):  # a mistake in them is said by itself
        return []
    places.country(cfg, places.read())  # as it is now, and not as the watcher loaded it weeks ago
    return []


def correct_it(rel: str) -> str:
    return f"Correct it in {ui.short(files.user_dir() / rel)}."


def mistaken_lists() -> list[Problem]:
    """Each list of your own that has a mistake, in the words that a command stops for it with."""
    found: dict[str, Problem] = {}  # one for all, when their folder cannot be opened
    for name in files.own_lists():
        rel = f"data/{name}.toml"
        for what, fix in map(in_two, mistakes_in(rel)):
            found.setdefault(what, Problem(f"Your copy of {rel}", what, fix or correct_it(rel)))
    return list(found.values())


def damaged_files() -> list[Problem]:
    """Each saved file that is damaged, as most of them stop a run, and the job boards of your own that no run can read."""
    found, mine = [], saved_files.saved("companies.json")
    there = {*saved_files.STATE.glob("*.json"), *mine.parent.glob("*.json")}
    for path in sorted(path for path in there if path.name not in saved_files.FETCHED_AGAIN):
        with suppress(OSError):  # one that is gone since, or that your account cannot open
            try:
                saved_files.load_state(path.name, [] if path.name in (mine.name, "seen.json") else {})
                if path == mine and (names_of := job_boards.never_read()):
                    known = reasons.both(sorted(job_boards.SLUGS))
                    found.append(
                        Problem(
                            path.name,
                            f"{ui.short(path)} has {counted(len(names_of), 'job board')} that no run can read: "
                            f"{listed(names_of)}.",
                            f"Correct the platform or the name there. This version knows {known}.",
                        )
                    )
            except saved_files.DamagedError as e:
                found.append(Problem(path.name, f"{e.what}.", e.fix))
    return found


def standing(
    cfg: Config,
    vault: Vault,
    system: System,
    watched: bool = False,
    runs: bool | None = None,
    ai_away: Problem | None = None,
) -> Standing:
    """How things stand, from what the vault holds and the files that the schedule and the watcher leave.

    `ai_away` is what a look at the AI just now said, for `status` alone.
    """
    now, lines, cards = datetime.now(), dict(vault.lines or {}), vault.board or Board()
    watching = Watching(RUNNING, lines.get(WATCHER, "")) if watched else watcher(cards, lines, system, now)
    if over(lines, watching, now):
        for label in WAITS.values():
            lines.pop(label, None)
    if watching.state in (STOPPED, NOT_SET_UP):
        lines.pop(DRAFTING, None)
    for label, kept in GONE.items():
        at = when_said(lines.get(label, ""))  # by a clock that can be hours ahead of this one, or behind
        if (label == NO_START or elsewhere(lines, label)) and not (at and abs(now - at) <= kept):
            lines.pop(label, None)
    runs = schedule.watcher_runs() if runs is None else runs
    plan = next_run(cfg, None if vault.lines is None else lines, system, watching, now, runs)
    lists = [*mistaken_lists(), *damaged_files()]
    if ai_away and ai_away.what in [p.what for p in lists]:  # your own prices
        ai_away = None
    named = [p.what for p in (ai_away, *lists) if p]  # what can stop a run or a card too, and one repair is enough
    wrong = lines.get(SETTINGS, "")
    found = [
        disk_full(made(CACHE), "the adverts that a run saves", ROOM_FOR_ADVERTS),
        disk_full(made(STATE), "rolecrawl's own files"),
        *lists,
        *vault.problems,
        Problem(SETTINGS, *in_two(wrong)) if wrong and not any(what in wrong for what in named) else None,
        long_run(now),
        ai_away,
        None if any(what in stopped_why(lines) for what in named) else stopped_run(lines, now),
        Problem(RULES, *in_two(lines[RULES])) if lines.get(RULES) else None,
        None if any(what in waits(lines)[1] for what in named) else waiting(cards, lines, now),
        watching.problem,
        Problem(NO_START, *in_two(f"{NO_START}: {lines[NO_START]}")) if elsewhere(lines, NO_START) else None,
        plan.problem,
        *card_problems(cards),
    ]
    problems = list({(p.label, p.what): p for p in found if p}.values())
    if (full := [p for p in problems if p.label == DISK])[1:]:  # one disk can hold it all, and one repair is enough
        problems = [p for p in problems if p.label != DISK or p is full[0]]
    said = None if vault.lines is None else lines
    return Standing(said, now, problems, watching, plan, vault.board, ai_words(cfg))


def over(lines: dict[str, str], watching: Watching, now: datetime) -> bool:
    """Whether what drafting waited for is over: nothing watches the board, or a run has worked with the AI since."""
    since, ended = when_said(lines.get(waits(lines)[0], "")), when_was(lines.get(LAST_RUN, ""), now)
    return watching.state in (STOPPED, NOT_SET_UP) or bool(since and ended and ended > since)


def long_run(now: datetime) -> Problem | None:
    """A run that has gone on for longer than a run may."""
    with suppress(OSError):
        if found := work_marks.long_run():
            began, number = found
            return Problem(
                "The run",
                f"The run that began {on(datetime.fromtimestamp(began), now)} {work_marks.STILL_GOING}.",
                f"If it hangs, end process {number}, or restart the computer. The next run then starts as usual.",
            )
    return None


def goes_away(why: str) -> bool:
    """Whether what stopped a run or the AI ends by itself, such as a plan's limit, by the words that llm.py and run.py use."""
    signs = ("Calls will work again when", "Calls start again at", "That is over in")
    return any(sign in why for sign in (*signs, work_marks.ALREADY_GOING, work_marks.STILL_GOING))


def stopped_run(lines: dict[str, str], now: datetime) -> Problem | None:
    """The last run, when it stopped for something that you can put right."""
    at, why = when_was(lines.get(LAST_ATTEMPT, ""), now), stopped_why(lines).removesuffix(" Nothing was changed.")
    # What the watcher waits for is said by its own line, and one repair is enough for both
    held = waits(lines)[1]
    if not why or goes_away(why) or (held and held in why) or corrected(lines):
        return None
    what, fix = in_two(why)
    run = f"The run {on(at, now)}" if at else "The last run"
    if elsewhere(lines):
        run += " on another computer"
        fix = (
            f"Run {files.program()} status there to see what to do. If you no longer use that computer for this, delete "
            f"the {LAST_ATTEMPT} line in Status.md."
        )
    what = f"{run} s{what[1:]}" if what.startswith("Stopped ") else f"{run} stopped. {what}"
    log = f"The log can say more: {ui.short(LOGS / 'pipeline.log')}."
    return Problem(LAST_ATTEMPT, what, fix or f"{log} To try again, run {files.program()} run.")


def for_own_files(cfg: Config, why: str) -> bool:
    """Whether a run stopped for what one computer has, and another may not: also your copy of a prompt or your evidence."""
    return looked_at(why) or any(words in why for words in ("prompts/", "prompts\\", Path(cfg["evidence_file"]).name))


def looked_at(why: str) -> bool:
    """Whether a run stopped for lists of your own or a saved file, which `standing` looks at each time."""
    return any(words in why for words in (ui.short(files.user_dir() / "data"), "cannot be read, so this stopped"))


def elsewhere(lines: dict[str, str], label: str = LAST_ATTEMPT) -> bool:
    """Whether that line is of another computer that shares the vault, and a stop for that one's own files."""
    return bool(lines.get(label)) and lines.get(whose(label), "") not in ("", own_words().get(COMPUTER))


def corrected(lines: dict[str, str]) -> bool:
    """Whether a run here stopped for files of its own. They are right now, or have their own line.

    Another computer that shares the vault can have the same paths, and nothing here says how its files are.
    """
    attempt = lines[LAST_ATTEMPT]
    here = not elsewhere(lines) if lines.get(whose(LAST_ATTEMPT)) else attempt == own_words().get("attempt")
    return here and looked_at(attempt)  # without a code, it is as earlier versions wrote it


def stopped_why(lines: dict[str, str]) -> str:
    """Why the last attempt stopped, as publish.write_status was told it: a reason that opens with "Stopped" is said once."""
    said = lines.get(LAST_ATTEMPT, "").partition(", ")[2]
    return said.removeprefix("stopped: ") if said.startswith("stopped: ") else said[:1].upper() + said[1:]


def waits(lines: dict[str, str]) -> tuple[str, str]:
    """The line that says which work waits for the AI, and why, without the time that the watcher first saw it."""
    label = next((label for label in WAITS.values() if lines.get(label)), "")
    return label, lines.get(label, "").partition(", ")[2]


def waiting(cards: Board, lines: dict[str, str], now: datetime) -> Problem | None:
    """What the watcher found when it last asked the AI, unless it ends by itself."""
    label, why = waits(lines)
    if not why or goes_away(why):
        return None
    what, fix = in_two(why)
    who = f"{counted(n, 'card')} wait{'s' if n == 1 else ''}" if (n := cards.waiting(label)) else label
    at = when_said(lines[label])
    seen = f" (seen {on(at, now)})" if at else ""
    return Problem(label, f"{who}: {what[:-1]}{seen}.", fix)


def no_ai(cfg: Config) -> Problem | None:
    """An AI that cannot be reached as you: no program, no key or no sign-in, by a look on this computer. It is no call."""
    if not (why := llm.signed_out(cfg, ai.STEPS)):
        return None
    what, fix = in_two(str(why))
    return Problem(
        "The AI",
        what,
        f"{fix} Or run {files.program()} init --only ai, which sets up this AI with you, or another.".strip(),
    )


def card_problems(cards: Board) -> list[Problem]:
    """The cards that wait for you to put something right."""
    found = []
    if failed := cards.named.get(names.DRAFT_FAILED):
        found.append(
            Problem(
                names.DRAFT_FAILED,
                f"{counted(len(failed), 'draft')} failed: {listed(failed)}.",
                f"The Application note says why. Put that right, then move the card into {names.TO_DRAFT} again.",
            )
        )
    if failed := cards.named.get(names.ADD_FAILED):
        found.append(
            Problem(
                names.ADD_FAILED,
                f"{counted(len(failed), 'advert')} could not be added: {listed(failed)}.",
                f"The card says why. Put that right, then move it into {names.TO_ADD} again.",
            )
        )
    slips = {name: status for name, status in cards.slips.items() if names.meant(status) or not status}
    if slips:
        said = [f"{name} is on no column: {no_column_why(status)}" for name, status in sorted(slips.items())]
        more = f" {len(slips) - 1} more cards are on none either." if len(slips) > 1 else ""
        what = said[0] + ("" if said[0].endswith("?") else ".") + more
        found.append(Problem("On no column", what, "Correct the status in the note."))
    if cards.cloud:
        found.append(Problem("Only in the cloud", *cloud(cards.cloud)))
    return found


def no_column_why(status: str) -> names.Reason:
    """Why a card with this status is on no column, and the status that was probably meant."""
    if not status:
        return names.Reason(
            f"its status is empty. With {names.SHORTLISTED}, it is back on the board",
            f"its status is empty. Set it to {names.SHORTLISTED} to bring the card back.",
        )
    said = f'"{status[:40]}"'
    if meant := names.meant(status):
        why = f"its status is {said}. Did you mean {meant}?"
        return names.Reason(why)
    return names.Reason(
        f"its status is {said}, which is none of the board's",
        f"its status, {said}, is none of the board's. If you meant it, leave it.",
    )


def cloud(n: int) -> tuple[str, str]:
    """What to say of the notes the watcher skips because they are only in the cloud, and how to fix it."""
    notes, them = ("1 note is", "it") if n == 1 else (f"{n:,} notes are", "them")
    return (
        f"{notes} only in the cloud, so the watcher skips {them}.",
        f"Keep the vault downloaded: {files.IN_THE_CLOUD}.",
    )


# ---------- the board, the watcher, the next run and the AI ----------


def board(cfg: Config) -> Board:
    """Every card, by its status now. A note that cannot be read is left out, as `watch.log` names it."""
    found = Board()
    at: dict[str, list[str]] = {}
    for index in roles.index_notes(cfg):
        if files.in_cloud(index):
            found.cloud += 1
            continue
        try:
            changed, text = index.stat().st_mtime, index.read_text(encoding="utf-8")
        except (OSError, ValueError):
            continue
        name = roles.name_of(index)
        status = names.current(frontmatter(text, "status"))
        if status not in names.STATUSES:
            if time.time() - changed < SETTLED:
                continue
            found.slips[name] = status
        at.setdefault(status, []).append(name)
        if status == names.DRAFTING:
            began = datetime.fromtimestamp(changed)  # its last change was the move to Drafting
            found.drafting_since = min(began, found.drafting_since or began)
    only_there: list[Path] = []
    slips: list[Path] = []
    for stub in roles.stubs(cfg, only_there, slips):
        with suppress(OSError, ValueError):
            status = frontmatter(stub.read_text(encoding="utf-8"), "status")
            if status != names.ADDED:  # its role has a card of its own
                at.setdefault(status, []).append(stub.stem)
    for note in slips:
        with suppress(OSError, ValueError):
            status, changed = frontmatter(note.read_text(encoding="utf-8"), "status"), note.stat().st_mtime
            if time.time() - changed >= SETTLED:
                found.slips[note.name] = status
    found.cloud += len(only_there)
    order = [*names.STATUSES, *sorted(set(at) - set(names.STATUSES))]
    found.named = {status: at[status] for status in order if status in at}
    found.counts = {status: len(cards) for status, cards in found.named.items()}
    return found


def last_beat(now: datetime) -> datetime | None:
    """When the watcher on this computer last read the whole board."""
    with suppress(OSError):
        beat = datetime.fromtimestamp((LOGS / "watch.alive").stat().st_mtime)
        return beat if beat <= now + AHEAD else None
    return None


def at_work(name: str) -> bool | None:
    """Whether a program on this computer is at work on `name`, or None when its lock cannot be opened."""
    with suppress(OSError):
        return work_marks.work_on(name) == "going"
    return None


def of_this_computer(said: datetime, beat: datetime | None) -> bool:
    """Whether the watcher of this computer wrote the Watcher line that gives this time, by its own word in status.json."""
    if wrote := when_said(str(own_words().get("watcher"))):
        return said <= wrote
    return beat is not None and said - beat <= timedelta(minutes=1)


def watcher(cards: Board, lines: dict[str, str], system: System, now: datetime) -> Watching:
    """Whether something watches the board: a watcher here, or one on another computer that shares the vault."""
    beat, said, going = last_beat(now), when_was(lines.get(WATCHER, ""), now), at_work("watcher")
    looked = f" It last looked at the board {on(beat, now)}." if beat else ""
    log = f"Its log says why: {ui.short(LOGS / 'watch.log')}."
    fresh = beat and now - beat < timedelta(seconds=schedule.ALIVE_WITHIN)
    # One that an older version started may hold no lock, and does not say whether it starts the runs
    if beat and fresh and (going is not False or schedule.watcher_runs() is None):
        return Watching(RUNNING, f"looked at the board {ago((now - beat).total_seconds())}")
    if going:
        return stuck(beat, now, log)
    if said and not of_this_computer(said, beat):
        if now - said < STALE:
            return Watching(RUNNING, f"looked at the board {on(said, now)}, on another computer", elsewhere=True)
        if not system.watcher:
            seen = f"The watcher on another computer last looked at the board {on(said, now)}"
            fix = (
                f"Start that computer, or run {files.program()} status on it to see why it stopped. If you no longer use "
                f"it for this, delete the {WATCHER} line in Status.md."
            )
            quiet = Problem("The watcher", f"{seen}, so nothing acts on the cards you move.", fix)
            return Watching(STOPPED, "stopped, on another computer", quiet, elsewhere=True)
    if going is None or system.watcher is None:
        return Watching(
            UNKNOWN, "not known, as " + ("its lock cannot be opened" if going is None else "the system did not answer")
        )
    if system.watcher:
        if systems.in_image() and not (beat or said):  # a new container, set up and not started yet
            what = "The watcher has not been started yet, so nothing acts on the cards you move."
            return Watching(STOPPED, NOT_STARTED, Problem("The watcher", what, steps().watcher))
        what = f"The watcher has stopped, so nothing acts on the cards you move.{looked}"
        return Watching(STOPPED, "stopped", Problem("The watcher", what, f"{steps().again} {log}"))
    problem = None
    if n := cards.waiting():
        what = f"{counted(n, 'card')} wait{'s' if n == 1 else ''}, and nothing watches the board."
        problem = Problem("The watcher", what, steps().watcher)
    return Watching(NOT_SET_UP, "not set up. " + steps().watcher.rstrip("."), problem)


def stuck(beat: datetime | None, now: datetime, log: str) -> Watching:
    """A watcher that is at work, and has not read the whole board for longer than it may take."""
    with suppress(OSError):
        began = work_marks.work_began("watcher")
        if now - max(began, beat or began) < timedelta(seconds=2 * schedule.ALIVE_WITHIN):
            return Watching(RUNNING, "just started")
    since = f"since {on(beat, now)}" if beat else "yet"
    words = f"running, but has not read every card {since}"
    return Watching(RUNNING, words, Problem("The watcher", f"The watcher is {words}.", f"{log} {steps().again}"))


def next_run(
    cfg: Config, lines: dict[str, str] | None, system: System, watching: Watching, now: datetime, runs: bool | None
) -> Plan:
    """When the next run starts, by what starts the runs here: the watcher, a timer, cron, or another computer.

    `runs` is whether the watcher here starts them, and `lines` is None when Status.md could not be read.
    """
    me = files.program()
    if watching.state == RUNNING and not watching.elsewhere and runs:
        return Plan(schedule.next_slot(cfg, now), problem=missed(cfg, lines, BY_WATCHER, planned_since(), now))
    if schedule.timer_installed():
        times = schedule.timer_times() or cfg
        if schedule.on_calendar(times) != schedule.on_calendar(cfg):
            what = "The runs keep their old times, as run_days or run_times has changed since."
            changed = Problem("The runs", what, f"Run {me} schedule to use the new ones.")
            return Plan(schedule.next_slot(times, now), problem=changed)
        return Plan(schedule.next_slot(cfg, now), problem=missed(cfg, lines, BY_TIMER, schedule.timer_set(), now))
    said = (lines or {}).get(NEXT_RUN, "")
    if (at := when_said(said)) and at > now and (watching.elsewhere or "on another computer" in said):
        return Plan(at, "on another computer")
    if system.cron != []:
        return by_cron(cfg, lines, system.cron, now)
    if schedule.timer_off() and system.watcher:  # `schedule --off` switches off both, so this was not asked for
        what = "The timer that starts the runs is switched off, so no run starts."
        return Plan(None, "as the timer is off", Problem("The runs", what, f"{me} schedule switches it on again."))
    if watching.state == UNKNOWN:
        return Plan(None, "not known, as the system did not answer")
    if watching.state == STOPPED:
        return Plan(None, "until the watcher runs again")
    return Plan(None, "as the runs are not scheduled. " + steps().runs.rstrip("."))


def by_cron(cfg: Config, lines: dict[str, str] | None, cron: list[str] | None, now: datetime) -> Plan:
    """The next run by the lines of your crontab, or None when crontab did not answer."""
    if cron is None:
        return Plan(None, "not known, as crontab did not answer")
    if schedule.cron_times(cron) == schedule.cron_times(schedule.cron_line(cfg, "")):
        return Plan(schedule.next_slot(cfg, now), "by cron", missed(cfg, lines, BY_CRON, settings_saved(), now))
    return Plan(None, "at the times in your crontab")


BY_TIMER, BY_WATCHER, BY_CRON = "the timer", "the watcher", "cron"


def planned_since() -> datetime | None:
    """When the watcher met the run_days and run_times that it has now, by watch.json."""
    with suppress(OSError, ValueError, TypeError, AttributeError):
        return when_said(str(saved_files.load_state("watch.json", {}).get("plan", {}).get("since")))
    return None


def settings_saved() -> datetime | None:
    """When config.toml was last saved. No crontab says when it got its lines, and init prints them once it has saved it."""
    with suppress(OSError):
        return datetime.fromtimestamp(settings_file.config_path().stat().st_mtime)
    return None


def missed(cfg: Config, lines: dict[str, str] | None, by: str, since: datetime | None, now: datetime) -> Problem | None:
    """A run that was due and never ended, by what Status.md says. `since` is when the schedule came to be as it is."""
    due = schedule.last_slot(cfg, now - LATE)
    if lines is None or since is None or not due or due < since or run_began():
        return None
    ended = [at for at in (when_was(lines.get(label, ""), now) for label in (LAST_RUN, LAST_ATTEMPT)) if at]
    if any(at >= due for at in ended):
        return None
    run = f"run {files.program()} run, and see what stops it."
    fix = f"If this computer was off or asleep then, one starts by itself. Otherwise, {run}"
    if by == BY_CRON or (by == BY_WATCHER and due.date() != now.date()):
        only = "cron makes up for none" if by == BY_CRON else "The watcher makes up for one on the same day alone"
        fix = f"{only}. For a run now, {run}"
    return Problem("The runs", f"No run has ended since the one that was due {on(due, now)}.", fix)


def run_began() -> datetime | None:
    """When the run that is going on now began, if one is."""
    with suppress(OSError):
        return work_marks.work_began("run") if work_marks.work_on("run") == "going" else None
    return None


def calls(cfg: Config) -> tuple[int | None, int | None]:
    """The calls to the AI today, or None when their count cannot be read, and the most a day may have, if any."""
    limit = int(cfg.get("max_calls_per_day") or 0) or None
    with suppress(OSError, ValueError, TypeError, AttributeError):  # a usage.json that is not as it was written
        return llm.calls_on(saved_files.load_state("usage.json", {}), llm.today()), limit
    return None, limit


def cost(cfg: Config) -> tuple[float | None, float | None]:
    """What the AI cost this month in US dollars, and monthly_budget. None for a cost when it is not paid by use, or its
    record cannot be read, and for a budget when none is set."""
    if not llm.billed(cfg):
        return None, None
    budget = float(cfg.get("monthly_budget") or 0) or None
    with suppress(OSError, ValueError, TypeError, AttributeError):
        return llm.spent(), budget
    return None, budget


def called(name: str) -> str:
    """An AI as a person knows it, and whether it is paid by use: Claude is both on a plan and by use."""
    row = ai.PROVIDERS[name]
    return row.label + (" (paid by use)" if row.billed else "")


def ai_words(cfg: Config) -> str:
    """Which AI does the work, what it cost this month when it is paid by use, and its calls today."""
    by = {step: did["provider"] if did else "" for step, did in llm.current(cfg).items()}
    who, others = called(by["review"]), dict.fromkeys(name for name in by.values() if name not in ("", by["review"]))
    does = [f"{called(other)} for {' and '.join(s for s, name in by.items() if name == other)}" for other in others]
    if does:
        who += f", with {' and '.join(does)}"
    if not by["research"]:
        who += ", with no company research"
    done, limit = calls(cfg)
    spent, budget = cost(cfg)
    said = [] if spent is None else [f"${spent:,.2f}" + (f" of ${budget:,.2f}" if budget else "") + " this month"]
    if done is None:
        said.append("today's calls are not known, as usage.json cannot be read")
    elif limit and done >= limit:
        said.append(f"all {limit:,} calls of today used. Calls start again at midnight")
    else:
        said.append(f"{done:,} of {limit:,} calls used today" if limit else f"{counted(done, 'call')} today")
    counts = ", ".join(said)
    return f"{who}. {counts[0].upper()}{counts[1:]}"


# ---------- the command ----------


def trouble() -> tuple[Config | None, list[Problem]]:
    """Your settings, or None and why there are none to work with, and whether init has a move left to make."""
    path, me, step = settings_file.config_path(), files.program(), []
    with suppress(OSError):
        step = [Problem("Setup", *said)] if (said := after_update.to_move()) else []
    if not path.is_file():
        return None, step or [Problem("Setup", NOT_SET_UP_HERE, f"Run {me} init to do that.")]
    try:
        raw = files.read_toml(path)
        if "places" in files.left_out:  # what these can be is in your copy, so whether they are right is not known
            raw = {name: value for name, value in raw.items() if name not in settings.BY_PLACES}
        return settings.load(raw, str(path)), step
    except settings.ConfigError as e:
        mistakes = settings.problems(raw) or [str(e)]
        wrong = sorted({m.partition(":")[0] for m in mistakes if ":" in m})  # never the rest, which quotes the value
        what = f"{ui.short(path)} has a mistake, in: {', '.join(wrong)}."
        fix = f"The runs stop until you correct it there. {me} init checks it, and asks for what is missing."
        return None, [*step, Problem(SETTINGS, what, fix, tuple(mistakes))]
    except SystemExit as e:  # no TOML
        what, fix = in_two(str(e.code))
        return None, [*step, Problem(SETTINGS, what, fix or "The runs stop until you correct it there.")]


@settings_file.keeps_settings
def main() -> None:
    ap = ui.parser(
        "Say how things stand: what needs you, the last and next run, the watcher, the board and the AI",
        [f"{files.program()} status", f"{files.program()} status --json   # for a script or a monitor"],
    )
    ap.add_argument("--json", action="store_true", help="print it as JSON, for a program to read")
    args = ap.parse_args()
    cfg, problems = trouble()
    settings_file.keep_settings(cfg)  # a second reading of config.toml would judge what trouble() leaves unjudged
    s, tracker = None, None
    if cfg:
        signed = beside(lambda: no_ai(cfg))  # its program can take a second to answer
        vault = Vault(cfg).read_in_time()
        tracker = vault.tracker or status_file(cfg).parent
        if vault.lines:
            vault.lines.pop(SETTINGS, None)  # read just now, and right
        s = standing(cfg, vault, ask_system(), ai_away=in_time(signed))
        if vault.step and not problems:
            problems = [Problem("Setup", *vault.step)]
        s.problems[:0] = problems
        problems = s.problems
    else:
        problems += [*mistaken_lists(), *damaged_files()]
    if args.json:
        ui.out(json.dumps(as_json(cfg, s, problems), indent=2, ensure_ascii=False))
        return
    with ui.result():
        show(tracker, s, problems)


def stamp(at: datetime | None) -> str | None:
    """A time as ISO 8601 has it, with its offset."""
    return at.astimezone().isoformat(timespec="seconds") if at else None


def as_json(cfg: Config | None, s: Standing | None, problems: list[Problem]) -> dict[str, Any]:
    """What `--json` prints. Its fields stay from one minor version to the next, and new ones may be added."""
    done, limit = calls(cfg) if cfg else (None, None)
    spent, budget = cost(cfg) if cfg else (None, None)
    return {
        "ok": not problems,
        "problems": [{"what": p.what, "fix": p.fix} for p in problems],
        "last_run": stamp(when_was((s.lines or {}).get(LAST_RUN, ""), s.now)) if s else None,
        "next_run": stamp(s.plan.at) if s else None,
        "watcher": s.watching.state or None if s else None,
        "board": s.board.counts if s and s.board else None,
        "ai": llm.current(cfg)
        | {"calls_today": done, "calls_limit": limit, "cost_this_month": spent, "monthly_budget": budget}
        if cfg
        else None,
    }


def show(tracker: Path | None, s: Standing | None, problems: list[Problem]) -> None:
    """The screen: what needs you, then how things stand, then where your files are."""
    if problems:
        ui.say(ui.paint(f"{counted(len(problems), 'thing')} need{'s' if len(problems) == 1 else ''} you", ui.BOLD))
        for p in problems:
            ui.warn(p.what, p.fix)
            for mistake in p.each:
                ui.item(mistake)
    elif s:
        ui.say(ui.paint(nothing_needed(s), ui.BOLD))
    ui.say()
    rows = [("Last run", last_run_words(s)), ("Next run", next_run_words(s))] if s else []
    if s:
        rows += [("Watcher", s.watching.words), ("Cards", card_words(s)), ("AI", s.ai)]
    rows.append(("Settings", ui.short(settings_file.config_path())))
    if tracker:
        rows.append(("Tracker file", ui.short(tracker)))
    rows.append(("Logs", ui.short(LOGS)))
    ui.say_listing(rows)
    if problems:
        ui.say()
        ui.say(f"To try each part of your setup now, run {files.program()} doctor.")


def last_run_words(s: Standing) -> str:
    """The last run that ended, after the one that is going on now or that stopped."""
    lines = s.lines or {}
    line, stop = lines.get(LAST_RUN, ""), when_was(lines.get(LAST_ATTEMPT, ""), s.now)
    at, what = when_was(line, s.now), line.partition(", ")[2]
    done = f"{on(at, s.now)}: {what}" if at else ""
    if began := run_began():
        return f"one is going on, since {on(began, s.now)}" + (f". The last to end was {done}" if done else "")
    if s.lines is None:
        return "not known, as Status.md could not be read"
    if stop and not (elsewhere(lines) and at and at > stop):  # that one stays, though a run has ended here since
        why = stopped_why(lines)
        stopped = f"stopped {on(stop, s.now)}" + (f": {why.rstrip('.')}" if goes_away(why) else "")
        return f"{stopped}. The last to finish was {done}" if done else f"{stopped}. None has finished yet"
    return done or "none has finished yet"


def next_run_words(s: Standing) -> str:
    if not s.plan.at:
        return s.plan.words if s.plan.words.startswith(NOT_KNOWN) else f"none, {s.plan.words}"
    return on(s.plan.at, s.now) + (f", {s.plan.words}" if s.plan.words else "")


def card_words(s: Standing) -> str:
    """How many cards are on each column, but for the ones where nothing is left to do."""
    if s.board is None:
        return "not known, as the vault could not be read"
    said = []
    for status, n in s.board.counts.items():
        since = s.board.drafting_since if status == names.DRAFTING else None
        said.append(f"{n:,} {status or 'with no status'}" + (f" since {since:%H:%M}" if since else ""))
    return ", ".join(said) or "no card yet"


if __name__ == "__main__":
    main()
