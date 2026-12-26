#!/usr/bin/env python3
"""Watch the board and act when you move a card.

Usage:
  ./rolecrawl watch           act on cards at To add, To draft, Applied and Not applying, or back at Shortlisted, until stopped
  ./rolecrawl watch --runs    also start the daily run at run_times, for a machine with no systemd timer
  ./rolecrawl watch --once    look once, wait for the work that starts, and stop

Dragging a card to another column in Obsidian rewrites the `status` property of that role's
Index note. Every couple of seconds this reads the status of every Index note and of every card
you add, and acts on these:

- To add: a card you add with the plus on that column, a note directly in Roles/ with the
  advert's link in `advert`. Once it has been unchanged for 30 seconds, it moves to Adding
  and add.add_advert fetches, reviews, prices and researches the advert, one at a time. The card then
  moves to Added, with a link to the new role, or to Add failed with the reason in
  `why_failed`. At Added it leaves the board, and a minute later its note goes to the bin
  (spent.py, decision 0048).
- To draft: the card moves to Drafting, the CV and cover letter are drafted and checked
  (draft.py), and it moves to Ready to apply, or to Draft failed with the reason in the role's
  Application note. Several cards are drafted at once, up to `draft_workers`.
- Not applying: after a minute, so a slip can be dragged back, the role's folder moves to
  Archive/, beside Roles/. It leaves the board, and
  is still remembered, so it isn't found again and still counts in the calibration report.
  `./rolecrawl restore "<Company>"` brings one back.
- Applied: after a minute too, an empty `applied` in the role's note gets the day you moved the card there
  (decision 0043). A date you typed is never changed.
- A role moved back, to Shortlisted or To add: after a minute too, what moving it forward made goes to the
  bin (undo.py, decision 0042). From Ready to apply or Draft failed that is its CV and cover letter. At To add
  its company is researched again, and it returns to Shortlisted. When it is not certain that you moved the
  card, nothing is taken away.

It also notices when you edit a draft: an HTML file newer than its PDF is printed again and
checked, and the result goes in the role's Application note.

It reads status by polling, not by file events: with a few dozen small notes that costs
nothing, it behaves the same on every file system and inside a container, and it can't miss
a note written into a folder created a moment before, which event watchers are known to do.

A note is left alone until it has been still for a few seconds, so a sync tool has finished
writing it. Your own moves always win: a status is only changed if it is still the one the
work started from.

When config.toml, your places.toml or the key file changes, it reads them again once no card is being
worked on. While one of the first two has a mistake it keeps the settings from before, and tells you.
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Collection, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timedelta
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import Any

from . import (
    add,
    binned,
    cards,
    check_docs,
    draft,
    evidence_file,
    figures,
    files,
    listings,
    llm,
    names,
    notify,
    pace,
    pay,
    places,
    rename,
    restructure,
    roles,
    run,
    settings,
    spent,
    ui,
    undo,
    verify_claims,
    wanted_jobs,
    yaml_text,
)
from .log_lines import setup_logging
from .names import Plain, Reason, short
from .one_advert import Outcome, text_helps
from .saved_files import LOGS, DamagedError, StateBusyError, load_state, note_lock, save_state
from .schedule import day_list, slots
from .settings_file import Config, config, config_path, keep_settings, read_config
from .status import (
    no_column_why,
    tell_hung_run,
    tell_mistaken_lists,
    trouble,
    write_no_start,
    write_status,
    write_watcher_status,
)
from .unfinished_notes import finish_writes
from .vault_files import change_note
from .web import forget_closed_sites
from .work_marks import HUNG_AFTER, end_work, forget_work, start_work, start_work_soon, work_on
from .yaml_text import frontmatter, set_field

log = logging.getLogger("watch")
POLL = 2.0  # seconds between looks at the board
MARK_AGAIN = 60.0  # seconds before it is tried again to mark the documents of a role you applied for
UNDO_AGAIN = 60.0  # seconds before it is tried again to move what a card moved back takes away, such as a held file
SAY_IT_WAITS = 10 * 60.0  # seconds new research waits for its notes, a held file above all, before you are told
AWAY_FOR = 10 * 60.0  # seconds the vault is away before you are told that a run waits for it
DATE_AGAIN = 60.0  # seconds before it is tried again to write the day you applied in a note
KNOWN_WITHIN = 60 * 60.0  # seconds that forgetting the roles that are gone waits for a card nothing is known of
JUDGE_AGAIN = 60.0  # seconds before settings with a mistake are read again, though no file has another time or size
SETTLE = 3.0  # a note changed more recently than this may still be syncing, and config.toml may still be being saved
NO_COLUMN_AFTER = 60.0  # seconds a card has a status that no column has before you are told, as you may be typing it
ARCHIVE_AFTER = (
    60.0  # a card stays in Not applying this long before its role is archived, so a slip can be dragged back
)
TELL_BY = 10 * 60.0  # seconds after which you are told of cards that could not be added, though others still are
PAUSE = 30 * 60  # seconds to hold new drafts and adds after Claude couldn't be reached, before asking it again
QUOTED = re.compile(r" \(.*\)", re.DOTALL)  # in a reason: when a limit resets, which changes, or the name of a command
# The work that waits for the AI, each kind apart, and the steps it goes through, for the models it asks (llm.chosen).
# Claude's plans have limits for one family of models: with Opus at its limit, a card is still added with Sonnet.
DRAFTS, ADDS, AGAIN = "drafting", "adding", "researching a company again"
FIRST = "researching a role before its draft"  # apart, so an AI for research that is out holds no role that has it
STEPS = {
    DRAFTS: ("drafts", "reading"),
    FIRST: ("research", "write-up"),
    ADDS: ("review",),  # with its light research refused, a role is added without it
    AGAIN: ("research",),  # the light research alone
}
STATUS_EVERY = 10 * 60  # how often Status.md's Watcher line is refreshed while nothing else changes
TO_DRAFT, DRAFTING, NOT_APPLYING = names.TO_DRAFT, names.DRAFTING, names.NOT_APPLYING
# A card you add unchanged this long, by the watcher's own clock, is one you have finished typing into. Measured
# from when the watcher first saw it as it is now, as Obsidian keeps a file's modification time when it renames it.
STUB_SETTLE = 30.0
SHOWN_LEFT = 5  # cards that --once names of those it left, so its line stays short on a board where many wait
# While init has notes to convert or statuses to rename, the watcher looks this often, by its own clock, to see
# whether it has run. It acts on no card meanwhile, and never exits: a service manager would only start it again.
INIT_EVERY = 60.0
TO_ADD, ADDING, ADD_FAILED, ADDED = names.TO_ADD, names.ADDING, names.ADD_FAILED, names.ADDED
# Where the cards of each alert stay
STAY = {names.DRAFT_WAITING: TO_DRAFT, names.ADD_WAITING: TO_ADD}
SHORTLISTED = names.SHORTLISTED

# What a stub's why_failed says, in fixed words that quote nothing from the advert or from Claude.
# The short form of each is what an alert says after the card's name.
NO_LINK = Reason(
    f"Paste the advert's link into {names.ADVERT.label}. Paste its text below if the page cannot be read.",
    f"it has no link. Paste the advert's address into {names.ADVERT.label}, then move the card back into {TO_ADD}.",
)
UNEXPECTED = Reason(
    undo.UNEXPECTED, f"something in rolecrawl went wrong. Move the card back into {TO_ADD} to try again."
)
CHECK_STOPPED = Reason(
    f"A check stopped it three times in a row. {undo.TO_MEND} move the card back into {TO_ADD}.",
    "a check stopped it three times. The end of the watcher's log says which.",
)
TOO_LONG = Reason(
    "The role's folder would have a path too long for Windows. Move the vault to a shorter path, or turn on long "
    f"paths. Then move the card back into {TO_ADD}. The watcher's log has the path.",
    "its folder's path is too long for Windows. The card says what to do.",
)
INTERRUPTED = Reason(
    "The watcher stopped after the AI's review and before the role was added. If the role is not on your board, "
    f"move the card back into {TO_ADD} to have it reviewed again.",
    f"rolecrawl stopped halfway. If the role is not on your board, move the card back into {TO_ADD}.",
)
CARD_SAYS = "the card says why."  # of a reason that watch.json has from a rolecrawl that saved no short form of it
PASTE = f" Paste the advert's text below the properties, then move the card back into {TO_ADD}."
OR_WAIT = f" To go ahead now, {PASTE[1].lower()}{PASTE[2:]} Or wait until then, and move it back."
ONCE_REACHED = f" Then move the card back into {TO_ADD}."
# A busy lock is tried again at the next look, but each try repeats Claude's review and research before it
# meets the lock. So a card that meets it this many times in a row fails.
BUSY_LIMIT = 3
# A role's folder Windows refuses to move this long, by the watcher's own clock, is held for good: a file left open,
# or a folder Windows refuses for a lasting reason. One alert names it. Two hours, so a
# PDF left open over lunch never alerts; the watcher keeps trying after it.
HELD_LIMIT = 2 * 60 * 60
VAULT_WENT = Reason(
    "The vault went away three times in a row while this was added, and each try can cost a review. Check its drive or "
    f"its sync tool. Then move the card back into {TO_ADD}.",
    f"your vault kept going away. Check its drive or its sync tool, then move the card back into {TO_ADD}.",
)
# A run the watcher started is stopped after this long, or one that never ends would hold up every later one. The
# same limit as TimeoutStartSec in systemd/rolecrawl.service.
RUN_LIMIT = HUNG_AFTER
AHEAD = 60.0  # a file's time further ahead of the clock than this was set by a clock that was wrong
BUSY_TOO_LONG = Reason(
    "Another rolecrawl process held the shared files for too long, three times in a row. Check for a run that "
    f"has hung, and that the state folder is on a local disk, not a network drive. Then move the card back into {TO_ADD}.",
    "another part of rolecrawl was busy for too long. The card says what to check.",
)


# What a failed draft's log line says. Neither it nor the alert has the failures themselves, which can quote your
# letter or CV: a log or an alert sent to notify_url is no place for them. The role's Application
# note, in your own vault, has them in full, and this log the traceback of a draft that stopped first.
FAILED = "the draft did not pass its checks, or it stopped. Its Application note says what to fix"


def failed(out: draft.Outcome) -> str:
    """FAILED, and the first failure when it was built as Plain: fixed text and numbers, quoting nothing of yours."""
    first = out.bad[0] if out.bad else None
    return f"{FAILED}. The first: {first}" if isinstance(first, Plain) else FAILED


def failed_in_short(out: draft.Outcome) -> str:
    """What an alert says of a failed draft after the role's name: its first failure too, when that is Plain."""
    first = out.bad[0] if out.bad else None
    note_says = "its Application note says what to fix."
    return short(first, note_says) if isinstance(first, Plain) else note_says


@dataclass
class Wait:
    """One kind of work that waits for Claude."""

    until: float = 0.0  # no new work of this kind before it
    for_the_day: bool = False  # whether that is for the day's limit of calls, which a raised limit ends
    why: str = ""  # for the status note, until Claude answers again
    # The reason you were last told, until this work ends or no card needs it, so one that lasts for days is told once
    told: str = ""
    asked: Future[llm.UnavailableError | None] | None = None  # whether Claude answers, asked when a pause is over


class Watcher:
    """The board's state between looks: which roles are being drafted, and the run in progress."""

    away_since: float | None = None  # since when, by self.clock, the vault has been away
    told_waiting = ""  # the run you were last told waits for the vault

    def __init__(self, cfg: Config, runs: bool = False, read: SettingsFiles | None = None) -> None:
        self.cfg, self.runs = cfg, runs
        self.pool = draft_pool(cfg)
        self.drafting: dict[str, Future[draft.Outcome]] = {}
        # Each edited draft tried, by its HTML's time, so one that can't be printed isn't retried forever.
        self.rechecked: dict[Path, float] = {}
        # Roles whose edited draft waits until config.toml has no mistake, logged once each.
        self.unchecked: set[str] = set()
        self.run: subprocess.Popen[bytes] | None = None
        # When it was started, by self.clock. Then whether a run this watcher did not start was going on at the last
        # look, and whether that look left a card at To draft, as draft_workers roles were being drafted.
        self.run_began, self.other_run, self.queued = 0.0, False, False
        # The slot of a run that was still going when an earlier watcher stopped, and so was cut off with it.
        self.cut_run = str(watch_state().get("run_started") or "")
        # run_days and run_times as they were at the last look, and a run that was due by the ones before them
        self.plan, self.owed_run = saved_plan(), ""
        # Roles whose draft was cut off once and queued again: a second time in a row, the card goes to Draft failed.
        cut = watch_state().get("cut_drafts")
        self.cut_drafts = {str(name) for name in cut} if isinstance(cut, list) else set()
        self.waits = {kind: Wait() for kind in STEPS}
        self.unreadable: set[str] = set()  # cards already reported as unreadable, so each is reported once
        # Roles whose archive waits for a file another program holds, logged once each, with when it was first refused
        # by self.clock; and those already alerted, once each, until the role is archived or leaves Not applying. Kept
        # in memory only, as self.busy is: a restarted watcher waits HELD_LIMIT afresh.
        self.held: dict[str, float] = {}
        self.held_alerted: set[str] = set()
        # Files whose time is ahead of the clock, with that time and when each was first seen with it, by self.clock.
        self.ahead: dict[Path, tuple[int, float]] = {}
        # Notes only in the cloud, left unread so a look downloads nothing (decision 0012): each logged once,
        # and those the last look skipped, for Status.md. Then the role cards it left for --once to name: those that had
        # changed a moment before, and those moved to Not applying less than a minute before.
        self.cloud: set[Path] = set()
        self.skipped, self.too_new, self.may_be_a_slip = set[Path](), set[str](), set[str]()
        self.unrecovered: set[Path] = set()  # notes recover() left unread, so put back in the queue once downloaded
        self.started = time.time()  # a Drafting written after this is a draft running elsewhere, never one to recover
        self.shown: tuple[Any, ...] | None = None  # what Status.md last said
        # When that was last tried, and whether the log has said that it cannot be written
        self.shown_at, self.status_refused = 0.0, False
        # Cards you add are added one at a time, in a pool of their own, so drafting and the run never wait on them.
        self.add_pool = ThreadPoolExecutor(1, thread_name_prefix="add")
        self.adding: tuple[Path, Future[AddEnded]] | None = None
        self.adding_advert = ""  # the link of the card being added, or of the last one
        self.add_paused_until = 0.0  # no stub is added before this time: a check before work stopped
        # Each stub as last seen (modification time, size and text), with when it was first seen so, by self.clock.
        self.stub_seen: dict[Path, tuple[tuple[int, int, str], float]] = {}
        # How many times in a row each stub met a busy lock. Kept in memory only: a restart starts it at zero,
        # which allows at most BUSY_LIMIT more tries, as a busy lock never stops the watcher.
        self.busy: dict[Path, int] = {}
        # Cards that went to Add failed, each with why, until you are told, and since when the first has waited for that,
        # by self.clock. The cards are kept in watch.json too: a watcher that is started again tells you at once.
        self.not_added, self.not_added_since = saved("not_added", is_text), float("-inf")
        # The status each card in Adding is to be given if it is ever found left there, by its file's name: the one its
        # note could not be given, or INTERRUPTED once its review is paid for. So no card is paid for twice. Kept in
        # watch.json too, and changed from the adding thread as well, under a lock of its own.
        self.owed: dict[str, dict[str, Any]] = saved("owed", is_due)
        # Cards whose note goes to the bin once it has been at Added for a minute, by their files' names. Then the role
        # that each link you added became, so that a card a sync tool brings back is not paid for again (spent.py).
        # Both are changed and kept as self.owed is.
        self.spent, self.added = spent.from_saved(saved("spent", spent.is_sound)), saved("added", is_text)
        # The lock, and whether watch.json could not take one of these three, so that each look tries again
        self.saving, self.owed_unsaved = threading.RLock(), False
        self.clock = time.monotonic  # the watcher's own clock, never a file's time, which a sync or a rename can keep
        self.recover_owed = False  # the first look that can does recover(): not while init has work, or with no Roles/
        # What init must do first, while the watcher waits for it (rename.py), and when, by self.clock, it last looked
        self.for_init, self.init_checked = "", float("-inf")
        # Roles whose card came at an old status name, and the status their draft ended at ("" until it has), so a
        # stale device writing the old name again never has a role drafted twice. Kept in watch.json across restarts.
        self.from_old: dict[str, str] = saved("from_old", is_text)
        self.emptied: date | None = None  # the day it last looked at the bin, so bin.json is not read at every look
        # Roles you applied for whose documents could not be marked as sent, and when to try again, by self.clock. Their
        # names are kept in watch.json too, so that a restarted watcher and ./rolecrawl draft know them.
        self.unmarked = dict.fromkeys(binned.unmarked(), float("-inf"))
        self.unmarked_saved = set(self.unmarked)
        # Cards that are moved back (cards.py). When each card's note was last read, or, for one this watcher has not
        # read yet, when an earlier watcher last read them all. Then, by self.clock, when each card's minute is over, and
        # when to try again to move its documents, or to write its new research, after a held file or a full disk. The
        # note of a card you added is tried again by undo_again too, under its file's name.
        self.seen: dict[str, float] = {}
        self.seen_before = last_look()
        self.undo_at: dict[str, float] = {}
        self.undo_again: dict[str, float] = {}
        self.again_at: dict[str, float] = {}
        self.again_since: dict[str, float] = {}  # when new research was first kept waiting, or inf once you were told
        self.again: tuple[str, Future[undo.Ended]] | None = None  # the role whose company is researched again
        self.pruned: date | None = None  # the day roles that are gone were last forgotten
        self.prune_since: float | None = None  # when, by self.clock, the first look came that was to forget them
        # Cards you moved to Applied: when, by self.clock, to write the day in each one's note, and those it could not be
        # written in yet.
        self.date_at: dict[str, float] = {}
        self.date_refused: set[str] = set()
        # config.toml and the key file, to use them again once they change, and the cards whose status no column has
        self.settings, self.no_column = read or SettingsFiles(), NoColumn()
        # Roles whose draft is ready, until you are told. Kept in watch.json too, for a watcher that is started again.
        # And whether you see this one end, as --once does at a terminal: then there is nothing to tell.
        self.ready, self.seen_to_end = ready_before(), False

    def recover(self) -> None:
        """Put back in the queue any role left in Drafting, and any stub left in Adding, by a stopped watcher.

        A watcher started while today's limit of calls is reached starts paused until midnight, without
        an alert: the one that stopped already sent it, and no card is moved to be refused again.
        """
        for index in roles.index_notes(self.cfg):
            if files.in_cloud(index):  # never read here; card() puts it back in the queue once it is downloaded
                self.only_in_cloud(index)
                self.unrecovered.add(index)
                continue
            try:
                if (
                    frontmatter(index.read_text(encoding="utf-8"), "status") == DRAFTING
                    and work_on(draft.work_name(index.parent)) != "going"  # ./rolecrawl draft is at it now
                ):
                    self.draft_again(index)
            except (OSError, ValueError):
                continue  # look() reports a note that can't be read
        for stub in roles.stubs(self.cfg):
            try:
                text = stub.read_text(encoding="utf-8")
                if frontmatter(text, "status") == ADDING:
                    self.left_in_adding(stub, text)
            except (OSError, ValueError):
                continue
        if resume := calls_resume_at():
            why = day_limit_reached()
            self.waits = {kind: Wait(until=resume, for_the_day=True, why=why) for kind in STEPS}
            log.info("drafting and adding wait until midnight: %s", why)
        self.recover_owed = False  # not before: when this fails, the next look starts it again

    def look(self) -> bool:
        """One look at the board: act on each card, report drafts that ended, start a run that is due.

        Each card is handled on its own, so one note that can't be read never stops the
        others, the drafts in progress or the daily run. Returns whether every card was read.
        Raises the VaultAwayError of a vault that is not there, or cannot be listed or written to. It would look like a
        board with no card, or each card would fail by itself.
        """
        self.new_settings()  # first, as they may name another vault than one that cannot be listed
        self.queued = False
        finish_writes()  # a note this watcher or another program left cut short is whole before it is read
        try:
            there = roles.board_can_be_written(self.cfg)  # each look changes notes: a read-only vault fails every card
        except roles.VaultAwayError as e:
            self.work_ended()
            self.run_waits(e)
            raise
        self.away_since = None
        if self.waiting_for_init():
            self.work_ended()
            self.show()
            return True
        if self.recover_owed and there:
            self.recover()
        now, clean = time.time(), True
        self.limit_raised(now)
        self.save_unmarked()
        self.skipped, self.too_new, self.may_be_a_slip = set(), set(), set()
        for index in roles.index_notes(self.cfg):
            try:
                self.card(index, now)
                self.unreadable.discard(roles.name_of(index))
            except FileNotFoundError:
                continue  # moved or archived since the folder was listed
            except Exception as e:
                clean = False
                name = roles.name_of(index)
                if name not in self.unreadable:
                    self.unreadable.add(name)
                    why = (
                        e.summary
                        if isinstance(e, files.NotTextError)  # it names the note, which can be another than Index
                        else Reason(
                            f"rolecrawl cannot read the properties of {name}/Index.md. Open the note and check the lines "
                            "between the --- at the top, the status line above all.",
                            f"rolecrawl cannot read {name}/Index.md. Check the lines between the --- at its top.",
                        )
                    )
                    log.exception("cannot act on %s, and every other card is still handled. %s", name, why)
                    notify.send(self.cfg, names.ALERT + names.SKIPPING, short(why))
        on_board = {roles.name_of(index) for index in roles.index_notes(self.cfg)}
        for name in set(self.held) - on_board:  # gone from Roles/ some other way: a new role of its name waits afresh
            self.let_go(name)
        slips = self.stub_cards()
        for name in set(self.no_column.cards) - on_board - slips:
            self.on_a_column(name)
        self.answered()
        self.finished()
        self.tell_ready()
        self.finished_adding()
        self.tell_not_added()
        self.finished_again()
        self.forget_gone()
        if self.runs:
            self.daily_run()
        self.empty_bin()
        self.show()
        return clean

    def run_waits(self, away: roles.VaultAwayError) -> None:
        """Alert, once for each run that is due, when the vault has been away for AWAY_FOR.

        The run starts when the vault is back the same day. After that, the next run that is due is the next one.
        Only a watcher that starts the runs has one waiting. A run started by a timer stops and says so itself.
        """
        self.away_since = self.clock() if self.away_since is None else self.away_since
        if not self.runs or self.clock() - self.away_since < AWAY_FOR:
            return
        if (slot := self.due(datetime.now())) is None or slot == self.told_waiting:
            return
        self.told_waiting = slot
        then = ". If it is back today, the run starts then. If not, the next run is the next one due"
        why = away.says("the run that is due has not started", then, paths=False)
        log.warning("%s", why)
        told = f"It is waiting. {short(away)} Fix that today, and the run still starts."
        notify.send(self.cfg, names.ALERT + names.RUN_STOPPED, told)
        notify.heartbeat(self.cfg, ok=False, detail=why)

    def work_ended(self) -> None:
        """Report work already started that has ended, so --once can stop, while nothing new may start."""
        self.finished()
        self.finished_adding()
        self.finished_again()
        self.run_ended()

    def empty_bin(self) -> None:
        """Delete what is past its date in the bin, once a day.

        keep_binned_days is read again first: you may have raised it, or set it to 0, since the watcher started. While
        the settings cannot be read, nothing is deleted.
        """
        if self.emptied == (day := binned.now().date()):
            return
        self.emptied = day
        try:
            days = read_config()["keep_binned_days"]
        except (OSError, SystemExit):
            log.warning("the bin was not emptied today: config.toml cannot be read, or has a mistake")
            return
        binned.empty(self.cfg | {"keep_binned_days": days})

    # ---------- your settings, when they change ----------

    def new_settings(self) -> None:
        """Use config.toml, your own LISTS and the key file as they are now, once one has changed and no card is worked on.

        No other card is started while they wait, or it would be made with settings you have replaced. With a mistake
        in config.toml or a list all that was in use stays, which Status.md and one alert say at once, and no run
        starts until it is right.
        """
        if not self.settings.changed(self.clock()):
            return
        try:
            cfg, tables = as_they_are()
        except (OSError, ValueError, SystemExit) as e:
            saved = self.settings.waiting  # or else the same files are only read again
            self.settings.taken()
            self.settings.judged = self.clock()
            self.tell_settings_wrong(getattr(e, "summary", str(e)), saved)  # which quotes nothing of yours
            return
        if self.settings.wrong:  # a run that waited for this reads them for itself, so it need not wait for the work
            log.info("your settings have no mistake any more")
            self.settings.wrong = ""
        if self.drafting or self.adding or self.again:
            if not self.settings.said_wait:
                log.info(
                    "your settings changed. They are used once the work in progress ends, and no other card is "
                    "started until then"
                )
            self.settings.said_wait = True
            self.settings.read = []  # not in use yet, also when a mistake went without another time or size
            return
        self.settings.taken()
        before, self.settings.keys = self.settings.keys, self.keys_now()
        moved = any(vars(module).get(name) != table for module, made in tables for name, table in made.items())
        if moved or cfg != self.cfg or self.settings.keys != before:
            for module, made in tables:
                vars(module).update(made)
            self.use(cfg)

    def keys_now(self) -> dict[str, str]:
        """Take the keys that the key file has now, and return them. Nothing that it holds is logged."""
        now, warnings = files.load_env_again(self.settings.keys)
        for warning in warnings:
            log.warning("%s", warning)
        return now

    def use(self, cfg: Config) -> None:
        """Work with these settings from now on, as a watcher that is started again would."""
        before, self.cfg = self.cfg, cfg
        keep_settings(cfg)
        for module in (wanted_jobs, check_docs, verify_claims):
            module.forget_settings()
        log.info("Your settings changed, and are in use from now on.")
        if cfg.get("draft_workers") != before.get("draft_workers"):
            self.pool.shutdown(wait=False)  # it has no work
            self.pool = draft_pool(cfg)
        if cfg["roles_dir"] != before["roles_dir"]:
            log.info("watching %s", cfg["roles_dir"])
            self.recover_owed, self.init_checked = True, float("-inf")
        if not self.runs and any(cfg.get(k) != before.get(k) for k in ("run_days", "run_times")):
            log.warning("the runs keep their old times until you run %s schedule", files.program())
        # What stopped the work may be what you have changed. A pause for the day's calls ends by itself (limit_raised).
        self.add_paused_until = 0.0
        self.waits = {kind: wait if wait.for_the_day else Wait() for kind, wait in self.waits.items()}
        self.rechecked.clear()
        self.unchecked.clear()
        self.shown = None

    def tell_settings_wrong(self, why: str, saved: bool = True) -> None:
        """Say in the log, in Status.md and in one alert that your settings cannot be used, in words that quote none.

        The log has it once for each time that you `saved` them, and when the reason is another one.
        """
        first, said = not self.settings.wrong, self.settings.wrong
        self.settings.wrong = (
            "Your last change is not in use, and the settings from before still are. The runs stop until it is put "
            f"right. {why}"
        )
        if saved or self.settings.wrong != said:
            log.warning("%s", self.settings.wrong)
        if first:
            folder = "the data folder" if f"{ui.short(files.user_dir() / 'data')} cannot" in why else "config.toml"
            file = next((f"{name}.toml" for name in LISTS if f"{name}.toml" in why), folder)
            other = f"Your last change to {file} cannot be used. No run starts until it is right. Status.md says why."
            notify.send(self.cfg, names.ALERT + names.SETTINGS_WRONG, short(why, other))

    def show(self) -> None:
        """Keep Status.md saying what is being drafted, and that the watcher is alive.

        It's written when what's drafting changes, and otherwise every ten minutes, so a stopped
        watcher shows as a time that has gone stale, without a write on every look.
        """
        what, waiting = (names.WAITING, self.for_init) if self.for_init else self.held_back()
        now = (
            tuple(sorted(self.drafting)),
            waiting,
            what,
            len(self.skipped),
            self.settings.wrong,
            tuple(sorted(self.no_column.cards.items())),
        )
        if now != self.shown or time.time() - self.shown_at >= STATUS_EVERY:
            self.shown, self.shown_at = now, time.time()
            when = datetime.now().strftime("%Y-%m-%d %H:%M")
            try:
                write_watcher_status(self.cfg, when, list(now[0]), waiting, what, self.settings.wrong, self.runs)
                self.status_refused = False
            except (OSError, ValueError, StateBusyError) as e:
                if not self.status_refused:
                    why = getattr(e, "summary", e)  # with no path to the vault
                    log.warning("cannot write Status.md; trying again within ten minutes: %s", why)
                self.status_refused = True

    def waiting_for_init(self) -> bool:
        """Whether init must convert notes or rename statuses first. Looked at once every INIT_EVERY, said once each way.

        Until then no card is acted on and no run started, as every other command stops. The watcher
        carries on by itself once init has run, so a service never restarts it in a loop.
        """
        if self.clock() - self.init_checked < INIT_EVERY:
            return bool(self.for_init)
        self.init_checked = self.clock()
        why = init_first(self.cfg)
        if why and why != self.for_init:
            log.warning("waiting, acting on no card: %s", why)
        elif self.for_init and not why:
            log.info("init has run, so the board is watched again")
            # The cards init renamed, so an old name written again for one of them is never drafted twice.
            self.from_old = saved("from_old", is_text) | self.from_old
        self.for_init = why
        return bool(why)

    def card(self, index: Path, now: float) -> None:
        """Act on one card: draft it, archive it, undo what it was moved back from, or check a draft you edited."""
        name, st = roles.name_of(index), index.stat()
        if self.only_in_cloud(index, st):
            return
        at_work = name in self.drafting or (self.again is not None and self.again[0] == name)
        if self.still(index, st, now) < SETTLE:
            if not at_work:
                self.too_new.add(name)
                self.read_early(index, name, st, now)
            return
        text = index.read_text(encoding="utf-8")
        status = frontmatter(text, "status")
        self.mark_sent(name, status)  # during its draft too, as you can move the card on before that ends
        cards.met(name, text)
        if at_work or (cards.known(name) is None and self.renamed(name, text)):
            self.seen[name] = now
            return
        back = self.moved_back(index, name, status, text, st, now)
        self.fill_in_applied(index, name, st, now)
        self.check_column(index, name, status, st, now)
        if cards.again(name)[1] is not None:  # Claude has answered, and the notes do not have it yet
            self.research_again(index, name, status)
            # A held file holds up no other move than a draft, which would use the research from before
            if name not in self.again_at or status in (TO_ADD, ADDING, TO_DRAFT):
                return
        self.act(index, name, status, st, now, back)

    def act(self, index: Path, name: str, status: str, st: os.stat_result, now: float, back: cards.Back | None) -> None:
        """Do what this card's column asks for, and forget what was kept for the one it has left."""
        if self.from_old.get(name) and status not in (*names.RENAMED, TO_DRAFT, DRAFTING, self.from_old[name]):
            self.remember(name, status)  # you moved it on: an old name written again brings it back here
        self.forget_past(index, name, status)
        if index in self.unrecovered:
            self.unrecovered.discard(index)
            left = (
                st.st_mtime <= self.started and work_on(draft.work_name(index.parent)) != "going"
            )  # left by a stopped watcher, not set since by a draft running elsewhere
            if status == DRAFTING and left:
                self.draft_again(index)
                return
        if status in names.RENAMED:
            self.repair(index, name, status)
        elif status == TO_DRAFT:
            self.to_draft(index, name)
        elif status == DRAFTING:
            if work_on(draft.work_name(index.parent)) == "cut":
                self.draft_again(index)
        elif status == NOT_APPLYING:
            self.archive_later(index, name, now)
        elif back or status in (TO_ADD, ADDING):
            if self.still(index, st, now) >= undo.UNDO_AFTER or status == ADDING:
                self.undo(index, name, status, back)
        else:
            self.edited_drafts(index.parent, now)

    def archive_later(self, index: Path, name: str, now: float) -> None:
        """Archive a role in Not applying, once its card has been there long enough not to be a slip."""
        if self.still(index, index.stat(), now) >= ARCHIVE_AFTER:
            self.archive(index.parent)
        else:
            self.may_be_a_slip.add(name)

    # ---------- cards moved back ----------

    def read_early(self, index: Path, name: str, st: os.stat_result, now: float) -> None:
        """Keep what a note says while you type in it, as long as its card has not moved.

        A card can be dragged a moment after you type in its note, and those words are not part of the move then.
        """
        with suppress(OSError, ValueError):  # it may be half written: read again once it is still
            text = index.read_text(encoding="utf-8")
            before = cards.known(name)
            # With another link it may be another role that got the name: its own past is then taken over once it is still
            same = before and (before.link == cards.advert_in(text) or not (cards.waits(name) or self.old_name(text)))
            if before and same and before.status == frontmatter(text, "status"):
                self.moved_back(index, name, before.status, text, st, now)

    def moved_back(
        self, index: Path, name: str, status: str, text: str, st: os.stat_result, now: float
    ) -> cards.Back | None:
        """What this card waits to have undone, or None. Keeps what is known of the card for the next look."""
        first = name not in self.seen
        seen, self.seen[name] = self.seen.get(name, self.seen_before), now
        if status not in names.STATUSES:  # half typed, or an old name: no column, so the card has not left the last one
            return None
        kept = cards.known(name)
        before = kept and cards.clock_put_right(kept, now)
        unasked = cards.unasked(name)
        if before and (before.status, before.saved) == (status, st.st_mtime):
            # The version before this one may have made another fingerprint of the same text
            card = replace(before, rest=cards.rest_of(text)) if first else before
        else:
            saved = max(before.saved if before else 0.0, min(st.st_mtime, now))
            back = before.back if before else None
            card = cards.Card(status, saved, cards.rest_of(text), back, cards.advert_in(text))
        card = cards.asked(name, before, card, text, lambda: binned.was_sent(self.cfg, name, text))
        if before is None or before.status != status:
            going = work_on(draft.work_name(index.parent)) == "going"  # ./rolecrawl draft is at it
            back = cards.moved_back(before, replace(card, saved=st.st_mtime), seen, now, drafting=going)
        else:
            back = card.back and cards.still_watched(card.back, seen, now)
        card = cards.with_day_applied(before, replace(card, back=back), text, seen, now)
        moved_on = before is None or replace(before, saved=card.saved) != card or before.saved < card.saved < now
        if moved_on or before is not kept or unasked:
            cards.keep(name, card)
        waits = back is not None or status in (TO_ADD, ADDING)
        if not waits or before is None or before.status != status:
            self.undo_at.pop(name, None)
            self.undo_again.pop(name, None)
        if waits:
            self.undo_at.setdefault(name, self.clock() + undo.UNDO_AFTER)
        return back

    def renamed(self, name: str, text: str) -> bool:
        """Carry what is known of a role over to the new name of its folder. True while work under the old one goes on."""
        was = self.old_name(text)
        if was and (was in self.drafting or (self.again is not None and self.again[0] == was)):
            return True
        if was:
            cards.carry(was, name)
        return False

    def old_name(self, text: str) -> str:
        """The name that the role of this Index note had before you renamed its folder, or ""."""
        places = (self.cfg["roles_dir"], roles.archive_dir(self.cfg))
        return cards.once_called(cards.advert_in(text), lambda name: any((place / name).exists() for place in places))

    def undo(self, index: Path, name: str, status: str, back: cards.Back | None) -> None:
        """Undo what a card was moved back from, once it has been there for a minute by the watcher's own clock too.

        A note that a sync tool brings late has an old time, and the copy that puts it right can be a moment behind.
        """
        if status == ADDING and back and back.research:  # a watcher that stopped left it there
            if cards.again(name)[0]:
                undo.cut_off(name)
            self.research_again(index, name, status)
            return
        if self.clock() < self.undo_at.get(name, 0.0):
            return
        if status in (TO_ADD, ADDING) and not (back and back.research):
            if said := undo.send_back(self.cfg, index, status, back):
                self.tell_not_again(name, said)
            return
        if back and back.documents and not self.took_documents(index, name, status, back):
            return
        if status == TO_ADD:
            self.research_again(index, name, status)
        else:
            cards.settled(name)

    def took_documents(self, index: Path, name: str, status: str, back: cards.Back) -> bool:
        """Put a role's draft in the bin, or log why it stays. False while a file cannot be moved: tried again later."""
        if self.clock() < self.undo_again.get(name, 0.0):
            return False
        if (work := start_work(draft.work_name(index.parent))) is None:
            return False  # ./rolecrawl draft has just started, and moves the card itself
        try:
            if not undo.take_documents(self.cfg, index.parent, status, back, owed=name in self.unmarked):
                return False
        except (binned.BinError, files.PathTooLong) as e:
            if name not in self.undo_again:  # said once
                log.warning("cannot move the documents of %s to the bin yet; trying again. Its Log says why", name)
                undo.cannot_take(self.cfg, index.parent, str(e))
            self.undo_again[name] = self.clock() + UNDO_AGAIN
            return False
        finally:
            end_work(work)
        cards.taken(name)
        return True

    def research_again(self, index: Path, name: str, status: str) -> None:
        """Research a role's company again in the pool that adds the cards you add, one at a time with them."""
        answered = cards.again(name)[1] is not None  # paid for already, so it waits for nothing but a held file
        if self.adding or self.again or self.clock() < self.again_at.get(name, 0.0):
            return
        if not answered and (self.settings.waiting or time.time() < self.add_paused_until or self.out_of_reach(AGAIN)):
            return
        if (work := start_work(draft.work_name(index.parent))) is None:
            return
        try:
            if status == TO_ADD and not draft.set_status(index, ADDING, only_from=TO_ADD):
                end_work(work)
                return
        except BaseException:
            end_work(work)
            raise
        log.info("researching the company of %s again", name)

        def again() -> undo.Ended:
            forget_closed_sites()  # as for a card you add: the watcher runs for weeks, and each is a new try
            try:
                return undo.research_again(self.cfg, index.parent)
            finally:
                end_work(work)

        self.again = name, self.add_pool.submit(again)

    def finished_again(self) -> None:
        """Report the company that was researched again, once that has ended."""
        if self.again is None or not self.again[1].done():
            return
        name, future = self.again
        self.again = None
        try:
            ended = future.result()
        except BaseException:  # the next look goes on from what cards.json has of it
            log.exception("researching the company of %s again ended without a result", name)
            ended = undo.Ended(undo.WAITS, undo.NOT_YET)
        if ended.how != undo.WAITS:
            self.again_at.pop(name, None)
            self.again_since.pop(name, None)
        if ended.how == undo.PAUSED:
            self.wait_for_claude(AGAIN, ended.why, ended.for_the_day)
            return
        self.worked(AGAIN)
        if ended.how == undo.KEPT:
            self.tell_not_again(name, Reason(f"{ended.why} The research from before stays.", short(ended.why)))
        elif ended.how == undo.WAITS:
            if name not in self.again_at:  # said once
                log.warning("the new research of %s is not in its notes yet; trying again: %s", name, ended.why)
            self.again_at[name] = self.clock() + UNDO_AGAIN
            since = self.again_since.setdefault(name, self.clock())
            if self.clock() - since >= SAY_IT_WAITS:
                self.again_since[name] = float("inf")  # once
                undo.say_it_waits(self.cfg, name, ended.why)
                notify.send(self.cfg, names.ALERT + names.RESEARCH_WAITING, f"{name}: {undo.STILL_WAITS}")

    def tell_not_again(self, name: str, why: str) -> None:
        """One alert for a role whose research stays as it was, in fixed words that quote nothing."""
        log.warning("%s was not researched again: %s", name, why)
        notify.send(self.cfg, names.ALERT + names.NOT_AGAIN, f"{name}: {short(why)}")

    def forget_gone(self) -> None:
        """Forget what is known of the cards of roles that are gone from Roles/ and Archive/, once a day.

        It waits until each card on the board is known: one that is not may be such a role under a new name (renamed).
        But no longer than KNOWN_WITHIN, as a card with a mistyped status or a note only in the cloud never is.
        """
        if self.pruned == (day := date.today()):
            return
        self.prune_since = self.clock() if self.prune_since is None else self.prune_since
        unknown = any(cards.known(roles.name_of(index)) is None for index in roles.index_notes(self.cfg))
        if unknown and self.clock() - self.prune_since < KNOWN_WITHIN:
            return
        self.pruned, self.prune_since = day, None
        there = {roles.name_of(index) for index in roles.index_notes(self.cfg, archived=True)}
        cards.forget_all_but(there, at_work=self.drafting)  # a company researched again waits for its answer there

    # ---------- cards in Applied ----------

    def fill_in_applied(self, index: Path, name: str, st: os.stat_result, now: float) -> None:
        """Give a note the day you moved its card to Applied, once it has been still for a minute and has no date.

        Only a move the watcher knows of has a day (cards.with_day_applied). It is written once: a date you clear
        afterwards stays cleared. The minute is by the watcher's own clock too, as in undo().
        """
        card = cards.known(name)
        if card is None or not card.applied:
            self.date_at.pop(name, None)
            self.date_refused.discard(name)
            return
        due = self.date_at.setdefault(name, self.clock() + cards.SLIP)
        if self.clock() < due or self.still(index, st, now) < cards.SLIP:
            return
        try:
            self.write_applied(index, name, date.fromisoformat(card.applied))
        except OSError as e:
            if name not in self.date_refused:  # said once
                log.warning("cannot fill in the day you applied for %s yet; trying again: %s", name, e)
            self.date_refused.add(name)
            self.date_at[name] = self.clock() + DATE_AGAIN
        else:
            cards.dated(name)

    def write_applied(self, index: Path, name: str, day: date) -> None:
        """Write the day in `applied`, unless you have moved the card on or something is there already."""
        now = ""

        def dated(text: str) -> str:
            nonlocal now
            if frontmatter(text, "status") == names.APPLIED and yaml_text.is_empty(text, "applied"):
                text = set_field(text, "applied", day)
            now = text
            return text

        with note_lock():
            if not change_note(index, dated):  # first: on a full disk neither is written, and the day is still known
                return
            cards.told(name, names.APPLIED, now)  # so a move you make next is not taken for a change of this text
        log.info("%s was moved to %s on %s, so its note has that date now", name, names.APPLIED, day)

    # ---------- a status that no column has ----------

    def check_column(self, index: Path, name: str, status: str, st: os.stat_result, now: float) -> None:
        """Say that a card is on no column, once its status has been none of the board's for a minute.

        Never corrected, as it can be a word of your own. You are told once of each card with a slip, and once of each
        word that is close to none of the board's, across restarts too.
        """
        if status in names.STATUSES or status in names.RENAMED:
            self.on_a_column(name)
            return
        if self.still(index, st, now) < NO_COLUMN_AFTER or self.no_column.cards.get(name) == status:
            return
        self.no_column.cards[name] = status
        about = f"{name}: {status}" if names.meant(status) or not status else status
        if about in self.no_column.told:
            return
        said = no_column_why(status)
        why = f"{name} is on no column: {said}"
        why += "" if why.endswith("?") else "."
        log.warning("%s", why)
        notify.send(self.cfg, names.ALERT + names.NO_COLUMN, f"{name}: {short(said)}")
        self.keep_told(self.no_column.told | {about})

    def on_a_column(self, name: str) -> None:
        """Forget that a card was on no column, so that you are told when it happens to it again."""
        self.no_column.cards.pop(name, None)
        self.keep_told({each for each in self.no_column.told if not each.startswith(f"{name}: ")})

    def keep_told(self, told: set[str]) -> None:
        """Keep in watch.json what you were told of. At worst, after a full disk, you are told again."""
        if told != self.no_column.told:
            self.no_column.told = told
            with suppress(OSError):
                self.save(no_column=dict.fromkeys(told, "told"))

    # ---------- what is kept about a card ----------

    def mark_sent(self, name: str, status: str) -> None:
        """Mark the documents of a role you applied for, so they are never binned once its card has moved on.

        Until that is done its name is in self.unmarked, and it is tried again every MARK_AGAIN in any column.
        """
        never = float("-inf")
        again = self.unmarked.get(name, never)
        if (status not in names.SENT and name not in self.unmarked) or self.clock() < again:
            return
        try:
            binned.mark(self.cfg, name)
        except OSError as e:
            if again == never:  # said once by each watcher
                log.warning(
                    "cannot mark the documents of %s as sent, so it is not drafted again until that works: %s", name, e
                )
            self.unmarked[name] = self.clock() + MARK_AGAIN
        else:
            self.unmarked.pop(name, None)
        self.save_unmarked()

    def save_unmarked(self) -> None:
        """Keep the names in self.unmarked in watch.json. When the disk refuses that too, the next look tries again."""
        if self.unmarked_saved == (owed := set(self.unmarked)):
            return
        with suppress(OSError):  # the warning about the mark is said already
            self.save(unmarked=sorted(owed))
            self.unmarked_saved = owed

    def forget_past(self, index: Path, name: str, status: str) -> None:
        """Drop what was kept about a card for a column it has left."""
        if status != DRAFTING:  # an old mark must never take the draft another computer starts later for this one's
            forget_work(draft.work_name(index.parent))
        if status not in (TO_DRAFT, DRAFTING) and name in self.cut_drafts:
            self.count_cut(name, False)  # you moved it on, so a later draft has its second try
        if status != NOT_APPLYING:
            self.let_go(name)  # moved out of Not applying: a later move back there waits afresh

    def draft_again(self, index: Path) -> None:
        """Queue a card whose draft was cut off, once. The second time in a row it goes to Draft failed.

        Each try is paid for, and a draft that brings the watcher or the computer down would do so at every start.
        """
        name = roles.name_of(index)
        if name not in self.cut_drafts:
            self.count_cut(name, True)  # saved first, so a stop just after this still counts it
            if draft.set_status(index, TO_DRAFT, only_from=DRAFTING):
                log.warning("%s was left in %s; queued again", name, DRAFTING)
            return
        if draft.set_status(index, names.DRAFT_FAILED, only_from=DRAFTING):
            why = "the draft was cut off twice, so it is not tried again by itself."
            log.warning("%s: %s Move the card into %s to try again", name, why, TO_DRAFT)
            forget_work(draft.work_name(index.parent))
            with suppress(OSError, ValueError):
                draft.say_stopped(self.cfg, index.parent, why)
            told = f"{name}: it was cut off twice. Move the card into {TO_DRAFT} to try again."
            notify.send(self.cfg, names.ALERT + names.A_DRAFT_FAILED, told)
        self.count_cut(name, False)

    def count_cut(self, name: str, cut: bool) -> None:
        """Keep in watch.json that a role's draft was cut off, or, with `cut` false, forget it."""
        names_cut = self.cut_drafts | {name} if cut else self.cut_drafts - {name}
        try:
            self.save(cut_drafts=sorted(names_cut))
        except OSError:
            if cut:  # not queued again uncounted, as each draft is paid for: the next look tries
                raise
            log.exception("cannot save that the draft of %s has ended", name)
        self.cut_drafts = names_cut

    def to_draft(self, index: Path, name: str) -> None:
        """Start a draft, or leave the card at To draft while drafts wait, or draft_workers of them are being made.

        So a card that waits is drafted with the settings there are when it starts.
        """
        # Not one with documents still to be marked: the draft could bin what you sent
        if self.settings.waiting or name in self.unmarked or self.out_of_reach(DRAFTS):
            return
        if self.waits[FIRST].why and draft.needs_research(index.parent) and self.out_of_reach(FIRST):
            return
        if len(self.drafting) >= workers(self.cfg):
            self.queued = True
            return
        self.start_draft(index, name)

    def start_draft(self, index: Path, name: str) -> None:
        """Move a card to Drafting and draft it in the pool, unless ./rolecrawl draft is still at work on it."""
        if (work := start_work(draft.work_name(index.parent))) is None:
            return
        try:
            if not draft.set_status(index, DRAFTING, only_from=TO_DRAFT):
                end_work(work)
                return
        except BaseException:
            end_work(work)
            raise
        log.info("drafting %s", name)
        if name in self.from_old:
            self.remember(name, "")

        def generate() -> draft.Outcome:
            ended = None
            try:
                ended = draft.generate(self.cfg, index.parent)
                return ended
            finally:  # with no note to write its end to, it was cut off: act() finds the mark once the vault is back
                end_work(work, cut=ended is None or ended.away is not None)

        self.drafting[name] = self.pool.submit(generate)

    def still(self, path: Path, st: os.stat_result, now: float) -> float:
        """How many seconds a file has been unchanged: by its time, or by the watcher's own clock when that is ahead.

        A device whose clock is wrong can give a file a time days from now, and it would wait until then.
        """
        if st.st_mtime <= now + AHEAD:
            self.ahead.pop(path, None)
            return now - st.st_mtime
        seen = self.ahead.get(path)
        if seen is None or seen[0] != st.st_mtime_ns:
            seen = self.ahead[path] = (st.st_mtime_ns, self.clock())
        return self.clock() - seen[1]

    def only_in_cloud(self, note: Path, st: os.stat_result | None = None) -> bool:
        """Whether to leave a note unread at this look: it is only in the cloud, or was downloaded since the last look.

        A note only in the cloud is logged once and counted for Status.md, never read, so the watcher downloads
        nothing. Once downloaded it waits one more look, at which whether init has work is asked again, so it is
        acted on once, and as any other note is.
        """
        try:
            cloud = files.placeholder(st or note.stat())
        except OSError:  # gone, or its attributes cannot be read: the reader that comes next says so
            return False
        if cloud:
            self.skipped.add(note)
            if note not in self.cloud:
                self.cloud.add(note)
                log.warning(
                    "leaving %s unread: it is only in the cloud, so it waits until it is downloaded",
                    note.name if note.parent == self.cfg["roles_dir"] else f"{note.parent.name}/{note.name}",
                )
            return True
        if note in self.cloud:
            self.cloud.discard(note)
            self.init_checked = float("-inf")  # a note just downloaded may be one init has to convert or rename
            log.info("%s is downloaded now, so it is read again from the next look", note.name)
            return True
        return False

    def repair(self, index: Path, name: str, old: str) -> None:
        """Give a card at an old status name its new one, or, once its draft has ended, the status it ended at.

        Only a device that has not synced the new board writes an old name, so the card is acted on as at
        the new name, once: renamed now, and drafted at a later look. If the same device writes the old name
        again after that draft ended, the card goes back to where the draft left it, never to a second draft.
        One single-field write, only from the old name, so a card you moved meanwhile stays where you put it.
        """
        ended = self.from_old.get(name, "")
        if not draft.set_status(index, ended or names.RENAMED[old], only_from=old):
            return
        stale = f"{name} was at {old}, from a device that has not synced the board since the update"
        if ended:
            log.info(
                "%s. It was drafted already, so it is back in %s: move it to %s for a new draft", stale, ended, TO_DRAFT
            )
        else:
            log.info("%s: it is at %s now, and is drafted once", stale, names.RENAMED[old])
            self.remember(name, "")

    def remember(self, name: str, ended: str) -> None:
        """Keep where the draft of a card that came at an old name ended, in memory and in watch.json.

        Merged with what watch.json holds, which init adds to for each card it renames.
        """
        self.from_old = saved("from_old", is_text) | self.from_old | {name: ended}
        self.save(from_old=self.from_old)

    def save(self, **changes: Any) -> None:
        """Change what watch.json holds, one thread at a time, and never while init changes it too (rename.apply).

        `saving` is always taken first, and never by code that holds the state lock, so the two never wait on each other.
        """
        with self.saving, note_lock():
            save_state("watch.json", watch_state() | changes)

    def archive(self, folder: Path) -> None:
        """Move a role in Not applying to Archive/, or leave it for the next look while a file in it is held.

        Only Windows refuses a move for a held file (roles.BusyError). A folder still refused after HELD_LIMIT
        gets one alert naming it, and is tried again at every look after that, as before it.
        """
        name = folder.name
        try:
            called = roles.archive(self.cfg, folder).name
            log.info("archived %s", called)
        except roles.BusyError:
            # Not the alert for a note it cannot read: the note is fine, another program has a file open.
            if name not in self.held:
                self.held[name] = self.clock()
                log.warning("cannot archive %s yet: a file in it is open in another program; trying again", name)
            elif self.clock() - self.held[name] >= HELD_LIMIT and name not in self.held_alerted:
                self.held_alerted.add(name)
                why = held_for_good(name)
                log.error("%s", why)
                notify.send(self.cfg, names.ALERT + names.CANNOT_ARCHIVE, short(why))
            return
        if called != name:  # an older role has the name there, and what is kept is about this one
            cards.carry(name, called)
        self.let_go(name)

    def let_go(self, name: str) -> None:
        """Forget that a role's folder was held: it was archived, or its card left Not applying."""
        self.held.pop(name, None)
        self.held_alerted.discard(name)

    def edited_drafts(self, folder: Path, now: float) -> None:
        """Print and check again the drafts of this role that you've edited and finished saving."""
        pages = [
            p
            for p in draft.edited(self.cfg, folder)
            if not files.placeholder(p.stat())  # an edited draft only in the cloud waits until it is downloaded
            and self.still(p, p.stat(), now) >= SETTLE
            and self.rechecked.get(p) != p.stat().st_mtime
        ]
        if not pages:
            return
        for p in pages:
            self.rechecked[p] = p.stat().st_mtime
        try:
            out = draft.recheck(self.cfg, folder)
        except files.NotTextError:  # a stop too, but one of the role's notes: an alert names it, as for any other
            raise
        except (
            SystemExit
        ) as e:  # a file the check needs has a mistake: the edit is still to be printed, so it tries again
            for p in pages:
                del self.rechecked[p]
            if folder.name not in self.unchecked:
                why = getattr(e, "summary", e)  # which quotes nothing of yours
                log.error("cannot check the draft of %s that you edited; trying again: %s", folder.name, why)
            self.unchecked.add(folder.name)
            return
        self.unchecked.discard(folder.name)
        # How many checks failed, never what they quote: a failure can hold a line of your letter.
        log.info("%s: edited draft %s", folder.name, "passes" if out.ok else f"fails: {failed(out)}")

    def finished(self) -> None:
        """Report each draft that has ended: tell you about a failure, and pause once if Claude can't be reached."""
        for name, future in list(self.drafting.items()):
            if not future.done():
                continue
            del self.drafting[name]
            folder = self.cfg["roles_dir"] / name
            try:
                out = future.result()
            except BaseException:
                log.exception("the draft of %s ended without a result", name)
                why = Plain(
                    "the draft ended without finishing, and only the watcher's log says why",
                    "it stopped before it finished. The end of the watcher's log says why.",
                )
                failed_so = draft.Outcome(bad=[why])
                out = draft.no_note_left(self.cfg, folder) or failed_so
                if out is failed_so and not self.to_draft_failed(name, folder):
                    continue
            if out.away:  # its card is still in Drafting, and draft_again counts this as a draft cut off
                so = f"the draft of {name} stopped"
                log.warning("%s", out.away.says(so, ". The watcher then drafts it again, once"))
                continue
            if name in self.cut_drafts:
                self.count_cut(name, False)
            if name in self.from_old and not out.paused and not out.moved:
                self.remember(name, ended_at(self.cfg, name, out))
            if out.paused:
                # With no AI and model of its own, what stopped the research stops every draft
                own = set(llm.asked_in(self.cfg, STEPS[FIRST])) - set(llm.asked_in(self.cfg, STEPS[DRAFTS]))
                kind = FIRST if out.researching and own else DRAFTS
                self.wait_for_claude(kind, out.paused, out.paused_for_day)
                continue
            self.worked(DRAFTS)
            self.worked(FIRST)
            if out.moved:
                log.info("%s", out.moved)  # you moved it yourself, so there's nothing to tell you
            elif out.ok:
                log.info("%s is ready to apply", name)
                self.keep_ready([*dict.fromkeys([*self.ready, name])])  # once, also when it was drafted twice
            else:
                log.warning("draft failed for %s: %s", name, failed(out))
                notify.send(self.cfg, names.ALERT + names.A_DRAFT_FAILED, f"{name}: {failed_in_short(out)}")

    def tell_ready(self) -> None:
        """One alert for the drafts that are ready, once no other is being written or waits for its turn.

        None for a card you moved on. `queued` is as this look found it, so cards that a pause holds are not waited for.
        """
        if not self.ready or self.drafting or self.queued:
            return
        ready = [name for name in self.ready if self.status_now(name) == names.READY_TO_APPLY]
        self.keep_ready([])  # first, so that nothing is told twice
        if ready and not self.seen_to_end:
            notify.drafts_ready(self.cfg, ready)

    def keep_ready(self, ready: list[str]) -> None:
        """Keep which drafts you are still to be told of. When the disk refuses that, a stop now would lose them."""
        self.ready = ready
        with suppress(OSError):
            self.save(drafts_ready=ready)

    def status_now(self, name: str) -> str:
        """The column of a role's card, or "" when its note is gone or cannot be read."""
        index = self.cfg["roles_dir"] / name / f"{roles.INDEX}.md"
        with suppress(OSError, ValueError):
            return frontmatter(index.read_text(encoding="utf-8"), "status")
        return ""

    def to_draft_failed(self, name: str, folder: Path) -> bool:
        """Move the card of a draft that raised out of Drafting. False when its note cannot be written now.

        start_draft left the mark of a draft that was cut off. So draft_again takes the card at a later look, and counts
        it: each draft is paid for, and one that ends so twice in a row is not tried again.
        """
        try:
            draft.set_status(folder / f"{roles.INDEX}.md", names.DRAFT_FAILED, only_from=DRAFTING)
        except (OSError, ValueError) as e:
            log.warning("%s is still in %s, as its note cannot be written. It counts as cut off: %s", name, DRAFTING, e)
            return False
        return True

    def wait_for_claude(self, kind: str, why: str, for_the_day: bool = False) -> None:
        """Hold new work of this kind for PAUSE: Claude is out of reach. Said once for each reason, however long it lasts.

        For the day's limit of calls (`for_the_day`, from the error's type), every kind is held until
        midnight instead, so the limit is never tried again every half hour.
        """
        until = max(time.time() + PAUSE, llm.next_midnight() if for_the_day else 0.0)
        minutes, reason = round((until - time.time()) / 60), QUOTED.sub("", why)
        # Another kind of work met it first, with the same words, or this kind did before
        known = reason == self.waits[kind].told or any(wait.why == why for wait in self.waits.values())
        for held in self.waits if for_the_day else (kind,):
            self.waits[held] = Wait(until, for_the_day, why, told=reason)
        if known:
            log.info("The AI is still out of reach for %s: asked again in %d minutes", kind, minutes)
            return
        what = names.WAITING if for_the_day else names.DRAFT_WAITING if kind in (DRAFTS, FIRST) else names.ADD_WAITING
        log.warning("%s for %d minutes: %s", what, minutes, why)
        waiting = "Cards that are not researched yet" if kind == FIRST else "Your cards"
        then = "Your cards wait until midnight." if for_the_day else f"{waiting} wait in {STAY[what]}."
        notify.send(self.cfg, names.ALERT + what, f"{short(why, llm.COULD_NOT)} {then}")

    def held_back(self) -> tuple[str, str]:
        """Which work waits for Claude, in the words of its alert, and why. The reason is empty while none does."""
        now = time.time()
        held = {kind: wait.why for kind, wait in self.waits.items() if wait.why and (now < wait.until or wait.asked)}
        drafts, adds = held.keys() & {DRAFTS, FIRST}, held.keys() & {ADDS, AGAIN}
        what = names.WAITING if drafts and adds else names.DRAFT_WAITING if drafts else names.ADD_WAITING
        return what, " ".join(dict.fromkeys(held.values()))

    def out_of_reach(self, kind: str) -> bool:
        """Whether a card has to wait for Claude: during a pause, and after it until a short question is answered.

        The question comes before any card is moved. So while a limit lasts for days, the vault is left alone.
        """
        wait = self.waits[kind]
        if time.time() < wait.until:
            return True
        if not wait.why:
            return False
        if wait.asked is None:
            pool = (
                self.pool if kind in (DRAFTS, FIRST) else self.add_pool
            )  # its own, so adding never waits for a long draft
            wait.asked = pool.submit(llm.out_of_reach, self.cfg, STEPS[kind])
        return True

    def answered(self) -> None:
        """Start work again once Claude has answered its question, or hold it for another PAUSE."""
        adds = self.adding or self.again  # these two take turns
        at_work = {DRAFTS: self.drafting, FIRST: self.drafting, ADDS: adds, AGAIN: adds}
        for kind, wait in self.waits.items():
            if wait.asked is None:
                if time.time() >= wait.until and not at_work[kind]:  # no card needed Claude for it at this look
                    wait.why = wait.told = ""
                continue
            if not wait.asked.done():
                continue
            stop, wait.asked = wait.asked.result(), None
            if stop is not None:
                self.wait_for_claude(kind, stop.why, isinstance(stop, llm.CallLimitError))
                continue
            log.info("The AI answers again, so %s starts again", kind)
            wait.why = ""

    def worked(self, kind: str) -> None:
        """Forget the reason you were told, as Claude did its part. During a pause it stays: that work began before it."""
        if time.time() >= self.waits[kind].until:
            self.waits[kind].told = ""

    def limit_raised(self, now: float) -> None:
        """End a pause for the day's limit of calls once max_calls_per_day is raised above today's count."""
        held = [kind for kind, wait in self.waits.items() if wait.for_the_day and now < wait.until]
        if held and calls_resume_at() == 0.0:
            log.info("max_calls_per_day is above today's count now, so drafting and adding start again")
            self.waits |= {kind: Wait() for kind in held}

    # ---------- cards you add ----------

    def stub_cards(self) -> set[str]:
        """Act on each card you add that has settled: add it, fail it for want of a link, or put it back.

        Each stub is handled on its own, so one that cannot be read never stops the others. Returns the files' names of
        those at a status that no column has.
        """
        if self.owed_unsaved:
            self.save_owed()
        seen: dict[Path, tuple[tuple[int, int, str], float]] = {}
        cloud: list[Path] = []
        slips: list[Path] = []
        for stub in roles.stubs(self.cfg, cloud, slips):
            try:
                self.stub_card(stub, seen)
                self.unreadable.discard(stub.name)
            except FileNotFoundError:
                continue  # renamed or deleted since the folder was listed: seen afresh at its new name
            except Exception:
                if stub.name not in self.unreadable:
                    self.unreadable.add(stub.name)
                    log.exception("cannot act on %s, a card you added", stub.name)
        for note in cloud:
            self.only_in_cloud(note)
        for note in slips:
            with suppress(OSError, ValueError):  # gone, or half written: read again at the next look
                status = frontmatter(note.read_text(encoding="utf-8"), "status")
                self.check_column(note, note.name, status, note.stat(), time.time())
        for name in list(self.spent):
            if self.clock() >= self.undo_again.get(name, 0.0):
                self.spent_card(name, seen)
        self.stub_seen = seen
        return {note.name for note in slips}

    def stub_card(self, stub: Path, seen: dict[Path, tuple[tuple[int, int, str], float]]) -> None:
        """Act on one card you add once it has been unchanged for long enough, by the watcher's own clock."""
        st = stub.stat()
        if self.only_in_cloud(stub, st):  # downloaded since the last look: seen afresh at the next
            return
        text = stub.read_text(encoding="utf-8")
        now_is = (st.st_mtime_ns, st.st_size, text)
        before = self.stub_seen.get(stub)
        since = before[1] if before and before[0] == now_is else self.clock()
        seen[stub] = (now_is, since)
        still = self.clock() - since
        status = frontmatter(text, "status")
        if status == ADDING and self.adding is None and still >= SETTLE:
            # Nothing is being added, so this was left by a stop, or renamed while it was added.
            self.left_in_adding(stub, text)
        elif status == TO_ADD and still >= STUB_SETTLE:
            self.start_adding(stub, text)

    def spent_card(self, name: str, seen: Mapping[Path, tuple[tuple[int, int, str], float]]) -> None:
        """Put the note of a card in the bin once it has been at Added for a minute, by the watcher's own clock.

        `seen` has each card that this look read. What cannot be done yet is tried again every UNDO_AGAIN.
        """
        stub, due = self.cfg["roles_dir"] / name, self.spent[name]
        if self.adding and self.adding[0] == stub:  # how its add ended is read first
            return
        try:
            if stub in seen:
                (_, _, text), since = seen[stub]
                if frontmatter(text, "status") != ADDED:
                    return
                self.owe(name, None)  # it is written: a stop just after that left it owed
                if self.clock() - since < spent.AFTER:
                    return
                spent.take(self.cfg, stub, due)
            elif not stub.exists():
                spent.gone(self.cfg, name, due)
                if not any(self.is_owed(name, card, text) for card, ((_, _, text), _) in seen.items()):
                    self.owe(name, None)
            elif files.in_cloud(stub) or not self.left_adding(stub):
                return
        except (binned.BinError, OSError, ValueError, SystemExit) as e:
            if name not in self.undo_again:  # said once
                log.warning("the bin, or the Log of its role, cannot take the card %s yet; trying again: %s", name, e)
                if stub.exists():  # not when it has moved, and only the Log could not be written
                    spent.cannot_take(self.cfg, name, due, str(e))
            self.undo_again[name] = self.clock() + UNDO_AGAIN
            return
        self.undo_again.pop(name, None)
        with self.saving:
            self.spent.pop(name, None)
            self.save_owed()

    def is_owed(self, name: str, card: Path, text: str) -> bool:
        """Whether a card in Adding is the one that was called `name`, and is still to be given what is owed to it."""
        return frontmatter(text, "status") == ADDING and self.debt_of(card, advert_of(text)) == name

    def left_adding(self, stub: Path) -> bool:
        """Whether you moved a card to a column that is not for adding. A note that is half written says nothing."""
        return frontmatter(stub.read_text(encoding="utf-8"), "status") not in ("", *roles.STUB_STATUSES)

    def spend(self, stub: Path, says: str, advert: str, index: Path) -> None:
        """Write down that a card is spent, and which role its link became. Called before the card says Added.

        It is owed that status in the same save, in place of INTERRUPTED: from here on a stop leaves nothing in doubt.
        """
        fields = {names.ADDED_LINK.key: roles.index_link(self.cfg, index)}
        with self.saving:
            self.owed[stub.name] = {"advert": advert, "status": ADDED, "fields": fields, "told": False}
            self.added[advert] = roles.name_of(index)
            self.spent[stub.name] = spent.Spent(roles.name_of(index), says, time.time())
            self.save_owed()

    def left_in_adding(self, stub: Path, text: str) -> None:
        """Give a card left in Adding the status its work ended at, or put it back in To add when none is owed."""
        name = self.debt_of(stub, advert_of(text))
        owed = self.owed.get(name)
        if owed is None:
            if draft.set_status(stub, TO_ADD, only_from=ADDING):
                log.info("%s was left in %s; queued again", stub.name, ADDING)
        elif draft.set_status(stub, owed["status"], only_from=ADDING, fields=owed["fields"]):
            log.info("%s is at %s now, as its work ended before its note was written", stub.name, owed["status"])
            self.owe(name, None)
            if owed["status"] == ADD_FAILED and not owed["told"]:  # it was renamed, so no alert has named it
                why = str(owed["fields"].get(names.WHY_FAILED.key, UNEXPECTED))
                self.tell_failed(stub, Reason(why, str(owed.get("short") or CARD_SAYS)))

    def debt_of(self, stub: Path, advert: str) -> str:
        """The name a card's owed status is kept under: its own, or the one it had before it was renamed; or ""."""
        same = [name for name, due in self.owed.copy().items() if due["advert"] == advert]  # the adding thread may owe
        renamed = [name for name in same if not (stub.parent / name).exists()]
        return stub.name if stub.name in same else next(iter(renamed), "")

    def owe(self, name: str, due: dict[str, Any] | None) -> None:
        """Remember the status a card is still to be given, or forget it with None, in memory and in watch.json."""
        with self.saving:
            if due is None and name not in self.owed:
                return
            self.owed.pop(name, None)
            if due is not None:
                self.owed[name] = due
            self.save_owed()

    def save_owed(self) -> None:
        """Save what is still to be done for the cards you add. What the disk refuses stays in memory for the next look."""
        try:
            going = {name: asdict(due) for name, due in self.spent.items()}
            self.save(owed=self.owed, spent=going, added=self.added)
            self.owed_unsaved = False
        except OSError:
            if not self.owed_unsaved:
                log.exception("cannot save what is still to be done for a card you added; trying again at each look")
            self.owed_unsaved = True

    def start_adding(self, stub: Path, text: str) -> None:
        """Move a settled stub to Adding and add it, or to Add failed when it gives no link.

        It waits while another stub is added, while Claude is out of reach, and while a check before
        work stops, which it says once in an alert.
        """
        advert = advert_of(text)
        if not advert:
            if draft.set_status(stub, ADD_FAILED, only_from=TO_ADD, fields={names.WHY_FAILED.key: NO_LINK}):
                self.tell_failed(stub, NO_LINK)
            return
        paused = self.settings.waiting or time.time() < self.add_paused_until
        if self.adding or self.again or paused or self.out_of_reach(ADDS):
            return
        try:
            run.stop_for_flat_notes(self.cfg)
            evidence_file.stop_for_unfilled_evidence(self.cfg)
        except SystemExit as e:
            self.wait_to_add(e.code)
            return
        said = spent.said(text)
        clear = {k: "" for k in (names.WHY_FAILED.key, names.ADDED_LINK.key) if frontmatter(text, k)}
        if not draft.set_status(stub, ADDING, only_from=TO_ADD, fields=clear):
            return
        self.owe(stub.name, None)  # you asked for it again, so what the last try left is over
        self.keep_not_added({name: why for name, why in self.not_added.items() if name != stub.stem})
        why = frontmatter(text, names.WHY_FAILED.key)
        # The card asked whether you want the role again, in today's words or an earlier version's, and this is your yes.
        if any(cards.same_words(why, asked) for asked in (add.ADDED_BEFORE, add.ADDED_BEFORE_ONCE)):
            with self.saving:
                self.added.pop(advert, None)
                self.save_owed()
        card = Card(
            advert,
            roles.stub_body(text),
            roles.stub_company(stub),
            frontmatter(text, names.DRAFT_WHEN_ADDED.key) == "true",
            self.added.get(advert, ""),
        )
        log.info("adding %s", stub.name)
        self.adding_advert = advert
        paid = due_as(ADD_FAILED, INTERRUPTED, {names.WHY_FAILED.key: INTERRUPTED}) | {"advert": advert, "told": False}
        self.adding = (
            stub,
            self.add_pool.submit(
                add_card,
                self.cfg,
                stub,
                card,
                self.busy.get(stub, 0),
                lambda: self.owe(stub.name, paid),
                lambda index: self.spend(stub, said, advert, index),
            ),
        )

    def wait_to_add(self, why: object) -> None:
        """Hold adding for PAUSE, as a check before work stopped it. Said once in an alert, not once a look."""
        if time.time() >= self.add_paused_until:
            log.warning("adding paused for %d minutes: %s", PAUSE // 60, why)
            told = short(why, "A check stopped it. The end of the watcher's log says which.")
            notify.send(self.cfg, names.ALERT + names.ADD_WAITING, f"{told} Your cards wait in {TO_ADD}.")
        self.add_paused_until = time.time() + PAUSE

    def tell_failed(self, stub: Path, problem: str) -> None:
        """Say in the log that a stub went to Add failed, with the fixed reason, and keep its short form for the alert."""
        log.warning("%s could not be added: %s", stub.name, problem)
        if not self.not_added:
            self.not_added_since = self.clock()
        self.keep_not_added({**self.not_added, stub.stem: short(problem)})

    def tell_not_added(self) -> None:
        """One alert for the cards that went to Add failed, once no other can be added now, or after TELL_BY.

        So five cards that meet one outage make one alert.
        """
        if not self.not_added:
            return
        held = time.time() < self.add_paused_until or self.waits[ADDS].why
        others = (text for stub, ((_, _, text), _) in self.stub_seen.items() if stub.stem not in self.not_added)
        more = self.adding or (not held and any(frontmatter(text, "status") == TO_ADD for text in others))
        if more and self.clock() - self.not_added_since < TELL_BY:
            return
        why = self.not_added
        self.keep_not_added({})  # first, so that nothing is told twice
        notify.not_added(self.cfg, why)

    def keep_not_added(self, why: dict[str, str]) -> None:
        """Keep which cards you are still to be told of. When the disk refuses that, a stop now would lose them."""
        if why != self.not_added:
            self.not_added = why
            with suppress(OSError):
                self.save(not_added=why)

    def finished_adding(self) -> None:
        """Report the add that has ended, if it has: an alert for a failure, a pause for Claude."""
        if self.adding is None or not self.adding[1].done():
            return
        stub, future = self.adding
        self.adding = None
        try:
            out = future.result()
        except BaseException:  # it may have paid for Claude's review, so it fails rather than being tried again
            log.exception("adding %s ended without a result", stub.name)
            out = end(stub, ADD_FAILED, UNEXPECTED)
        self.owe(stub.name, out.due and out.due | {"advert": self.adding_advert, "told": out.ended == ADD_FAILED})
        if out.ended in (BUSY, STOPPED, AWAY):  # each can come after Claude's review, which is paid for: counted
            self.busy[stub] = self.busy.get(stub, 0) + 1
        else:  # a success, another failure or an outage ends a run of busy locks and stops
            self.busy.pop(stub, None)
        if out.ended == PAUSED:
            self.wait_for_claude(ADDS, out.why, out.for_the_day)
            return
        self.worked(ADDS)
        if out.ended == ADD_FAILED:
            self.tell_failed(stub, out.why)
        elif out.ended == STOPPED:
            self.wait_to_add(out.why)
        elif out.ended == BUSY and out.left is not None:
            self.stub_seen[stub] = (out.left, float("-inf"))  # its own write, not yours: tried again at the next look
            log.info("%s went back to %s: %s", stub.name, TO_ADD, out.why)
        else:
            log.info("%s: %s", stub.name, out.why)

    def meet_plan(self, now: datetime) -> None:
        """Take new run_days or run_times: a slot of theirs that has passed today counts as done.

        So changing the time of the runs never starts one. A run that was due by the ones before, and has not started,
        stays due. They are kept in watch.json, as a watcher can be started again just after you change them.
        """
        plan = {name: self.cfg[name] for name in PLAN}
        if plan == self.plan:
            return
        if self.plan:
            self.owed_run = self.due(now, self.plan) or ""
            passed = passed_slots(plan, now)
            if passed and not self.owed_run:
                self.save(last_run=max(passed[-1], last_run(watch_state(), now)))
        with suppress(OSError):  # at worst, a watcher started again today takes these for the ones it knew
            self.save(plan=plan | {"since": f"{now:%Y-%m-%d %H:%M}"})  # `status` calls no run before it missed
        self.plan = plan

    def due(self, now: datetime, plan: Config | None = None) -> str | None:
        """The run slot ("2026-12-21 10:00") that is due and hasn't run, if there is one, by `plan` or your settings.

        A slot missed while this wasn't running is caught up once, the same day only. So is a run that was cut off
        with an earlier watcher, at most once a day, so a run that brings the computer down is not repeated without
        end. The slots are schedule.slots, which schedule --show reads too, through schedule.next_slot.
        """
        passed, state, today = passed_slots(plan or self.cfg, now), watch_state(), f"{now:%Y-%m-%d}"
        if passed and passed[-1] > last_run(state, now):
            return passed[-1]
        if self.owed_run.startswith(today):
            return self.owed_run
        if not passed:
            return None
        return passed[-1] if self.cut_run.startswith(today) and state.get("run_repeated") != today else None

    def daily_run(self) -> None:
        """Start the daily run when one is due. The run reports its own failure (see run.py), so this only logs."""
        now = datetime.now()
        self.meet_plan(now)  # also during a run, or a slot that passes before it ends would count as done
        if not self.run_ended():
            return
        if work_on("run") == "going":  # yours, or one that outlived its watcher: a second would stop at once
            if not self.other_run:
                log.info("a run this watcher did not start is going on, so none is started until it ends")
            self.other_run = True
            tell_hung_run(self.cfg, datetime.now().strftime("%Y-%m-%d %H:%M"))
            return
        self.other_run = False
        if self.cut_run and work_on("run") != "cut":
            self.cut_run = ""  # it outlived its watcher and ended by itself, so there is nothing to start again
        # Not while init has work, or your settings a mistake: the run would stop at once, and the slot count as run.
        if self.settings.wrong or self.settings.settling(self.clock()):
            return
        if (slot := self.due(now)) and not init_first(self.cfg):
            done = last_run(watch_state(), now)
            again = {} if slot > done else {"run_repeated": slot[:10]}  # saved before it starts, so it is never a loop
            self.save(last_run=max(slot, done), run_started=slot, **again)
            if again:
                log.warning("the run for %s was cut off when the watcher stopped, so it is started again", self.cut_run)
            self.cut_run = self.owed_run = ""
            cmd, env = files.command("run")
            env.pop("ROLECRAWL_QUIET", None)  # pipeline.log is a record: -q on the watcher never thins it
            log.info("starting the run for %s", slot)
            files.make_dir(LOGS)
            with (LOGS / "pipeline.log").open("ab") as out:
                self.run = subprocess.Popen(cmd, env=env, stdout=out, stderr=subprocess.STDOUT)
            self.run_began = self.clock()

    def run_ended(self) -> bool:
        """Whether no run is in progress, logging how the last one ended once it has. One past RUN_LIMIT is stopped."""
        if self.run is None:
            return True
        code, late = self.run.poll(), self.clock() - self.run_began >= RUN_LIMIT
        if code is None:
            if not late:
                return False
            self.run.kill()
            with suppress(subprocess.TimeoutExpired):
                self.run.wait(10)
        self.run = None
        try:
            self.save(run_started="")
        except OSError:  # at worst, a watcher started again today repeats this run once
            log.exception("cannot save that the run has ended")
        if code is None:
            self.tell_run_stopped()
        elif code:
            log.error("the run stopped with exit code %d", code)
        else:
            log.info("the run finished")
        return True

    def tell_run_stopped(self) -> None:
        """Say that a run went on past RUN_LIMIT, every way a run says that it stopped. It cannot say so itself."""
        why = (
            f"The run was still going after {RUN_LIMIT // 60} minutes, so it was stopped. The next run reads the "
            "adverts it did not finish. pipeline.log shows how far it came."
        )
        log.error("%s", why)
        told = f"It was still going after {RUN_LIMIT // 60} minutes. The next run reads what it missed."
        notify.send(self.cfg, names.ALERT + names.RUN_STOPPED, told)
        notify.heartbeat(self.cfg, ok=False, detail=why)
        try:
            write_status(self.cfg, datetime.now().strftime("%Y-%m-%d %H:%M"), problem=why)
        except (OSError, ValueError, StateBusyError):
            log.exception("cannot write in the status note that the run was stopped")

    def in_their_minute(self) -> set[str]:
        """The cards whose move back, day applied or place in the bin waits for a minute by this watcher's own clock."""
        now = self.clock()
        waits = {name for due_at in (self.undo_at, self.date_at) for name, due in due_at.items() if now < due}
        added = {
            stub.name for stub, ((_, _, text), _) in self.stub_seen.items() if frontmatter(text, "status") == ADDED
        }
        return waits | {Path(name).stem for name in added & set(self.spent)}

    def idle(self) -> bool:
        at_work = self.drafting or self.run is not None or self.adding is not None or self.again is not None
        return not at_work and not self.queued and not any(wait.asked for wait in self.waits.values())


PLAN = ("run_days", "run_times")


def saved_plan() -> Config:
    """run_days and run_times as watch.json has them, or nothing when it has none that can be used."""
    found = watch_state().get("plan")
    plan = found if isinstance(found, dict) else {}
    with suppress(KeyError, TypeError, ValueError, AttributeError):  # anyone can edit the file
        datetime.fromisoformat(plan["since"])
        day_list(plan)
        for t in plan["run_times"]:
            datetime.strptime(t, "%H:%M")
        return {name: plan[name] for name in PLAN}
    return {}


def passed_slots(plan: Config, now: datetime) -> list[str]:
    """The run slots of today that have come, as "2026-12-21 10:00", the first one first."""
    return [f"{slot:%Y-%m-%d %H:%M}" for slot in slots(plan, now.date()) if slot <= now]


def workers(cfg: Config) -> int:
    """How many roles are drafted at once."""
    return max(1, int(cfg.get("draft_workers") or 1))


def draft_pool(cfg: Config) -> ThreadPoolExecutor:
    """Where drafts are made, draft_workers at once."""
    return ThreadPoolExecutor(workers(cfg), thread_name_prefix="draft")


# The lists of your own that a card needs. Of the others, models.toml is read at each use, and gap-labels.toml is for
# calibrate alone.
LISTS = ("hosts", "market-pay", "places", "tools")


def as_they_are() -> tuple[Config, list[tuple[ModuleType, dict[str, Any]]]]:
    """config.toml as it is now, and what each module makes of your LISTS. Nothing of it is in use yet.

    A mistake in any raises, also when places.toml only lacks what the country in config.toml needs.
    """
    of_places = places.tables(ref := places.read())
    try:
        cfg = read_config(ref)
    except settings.ConfigError:
        with suppress(settings.ConfigError):  # right by the tables in use? Then places.toml has lost what it names
            places.country(read_config(), ref)
        raise
    places.country(cfg, ref)
    return cfg, [
        (places, of_places),
        *((module, module.tables(of_places)) for module in (figures, listings)),
        (pace, {"HOSTS": files.reference("hosts")}),
        (pay, {"_MARKET": files.reference("market-pay")}),
        (verify_claims, verify_claims.tables(files.reference("tools"))),
    ]


class SettingsFiles:
    """config.toml, your own LISTS and the key file as the watcher last read them, to see when one has changed.

    Made before config.toml is first read, so a change made while the watcher starts is seen.
    """

    def __init__(self) -> None:
        self.read = self.last = self.stamps()  # when the settings were taken from them, and at the last look
        self.since = 0.0  # when, by the watcher's clock, they were first seen as they were at the last look
        self.keys = files.read_env(files.env_file())[0] or {}  # what the key file held
        self.judged = 0.0  # when, by the watcher's clock, a mistake was last found in them
        self.said_wait = False  # whether the log says that this change waits for the work in progress
        self.wrong = ""  # why config.toml as it is now cannot be used, for Status.md

    @staticmethod
    def stamps() -> list[tuple[int, int] | None]:
        """The time and size of each, or None for one that is not there."""
        found: list[tuple[int, int] | None] = []
        lists = (files.user_dir() / "data" / f"{name}.toml" for name in LISTS)
        for path in (config_path(), *lists, files.env_file()):
            try:
                st = path.stat()
            except OSError:
                found.append(None)
            else:
                found.append((st.st_mtime_ns, st.st_size))
        return found

    @property
    def waiting(self) -> bool:
        """Whether a change is not in use yet, so no other card is to start."""
        return self.last != self.read

    def changed(self, clock: float) -> bool:
        """Whether one has changed since it was read, and all have been still for SETTLE: one may be half saved.

        After a mistake they count as changed once in JUDGE_AGAIN too. A file that could not be read for a moment, or
        whose rights you put right, has the time and size that it had.
        """
        if (now := self.stamps()) != self.last:
            self.last, self.since = now, clock
        again = bool(self.wrong) and clock - self.judged >= JUDGE_AGAIN
        return (self.waiting or again) and clock - self.since >= SETTLE

    def settling(self, clock: float) -> bool:
        """Whether one changed a moment ago, and may be half saved."""
        return self.waiting and clock - self.since < SETTLE

    def taken(self) -> None:
        """Note that they were read as they are, so that they are not read again until the next change."""
        self.read, self.said_wait = self.last, False


@dataclass
class NoColumn:
    """The status of each card that no column shows, for Status.md, and what you were told of, kept in watch.json."""

    cards: dict[str, str] = field(default_factory=dict)
    told: set[str] = field(default_factory=lambda: set(saved("no_column", is_text)))


def watch_state() -> dict[str, Any]:
    """What watch.json holds, or nothing when it is damaged: the watcher must start, and write it afresh."""
    try:
        state = load_state("watch.json", {})
    except ValueError:
        log.warning("watch.json is damaged, so it is started again")
        return {}
    return state if isinstance(state, dict) else {}


def last_run(state: dict[str, Any], now: datetime) -> str:
    """The slot of the last run that was started, or "" for one far ahead, saved while the clock was wrong.

    One up to two hours ahead still counts: the clocks went back after it, and it has run.
    """
    done = str(state.get("last_run") or "")
    return done if done <= f"{now + timedelta(hours=2):%Y-%m-%d %H:%M}" else ""


def saved(name: str, sound: Callable[[Any], bool]) -> dict[str, Any]:
    """The entries of one table in watch.json that are `sound`. A damaged one is dropped."""
    table = watch_state().get(name)
    return {k: v for k, v in table.items() if sound(v)} if isinstance(table, dict) else {}


def ready_before() -> list[str]:
    """The roles whose draft was ready when an earlier watcher stopped, before it told you."""
    kept = watch_state().get("drafts_ready")
    return [name for name in kept if isinstance(name, str)] if isinstance(kept, list) else []


def is_text(entry: Any) -> bool:
    return isinstance(entry, str)


def is_due(entry: Any) -> bool:
    """Whether an entry of watch.json's `owed` has all that owe() writes."""
    return (
        isinstance(entry, dict)
        and isinstance(entry.get("advert"), str)
        and entry.get("status") in (ADDED, ADD_FAILED)
        and isinstance(entry.get("fields"), dict)
        and all(isinstance(v, str) for v in entry["fields"].values())
        and isinstance(entry.get("told"), bool)
        and isinstance(entry.get("short", ""), str)  # which an entry from an earlier rolecrawl has not
    )


def advert_of(text: str) -> str:
    """The advert's link in a card you add, without the quotes Obsidian may put round it."""
    return frontmatter(text, names.ADVERT.key).strip().strip("'").strip()


def held_for_good(name: str) -> Reason:
    """What to say of a role whose folder Windows has refused to move for HELD_LIMIT, naming the folder."""
    return Reason(
        f"{name} has waited in {NOT_APPLYING} for {HELD_LIMIT // 3600} hours: Windows still refuses to move its folder "
        "to Archive. A file in it may be open in another program, or the folder may be read-only. Close the file, "
        "or check the folder's permissions. The watcher keeps trying.",
        f"{name}: Windows refuses to move its folder. Close any of its files that are open. rolecrawl keeps trying.",
    )


def ended_at(cfg: Config, name: str, out: draft.Outcome) -> str:
    """Where a draft left its card: the status it set, or the one you moved it to meanwhile."""
    meant = names.READY_TO_APPLY if out.ok else names.DRAFT_FAILED
    try:
        now = frontmatter((cfg["roles_dir"] / name / f"{roles.INDEX}.md").read_text(encoding="utf-8"), "status")
    except (OSError, ValueError):
        return meant
    return meant if now in (*names.RENAMED, DRAFTING, "") else now


def init_first(cfg: Config) -> str:
    """What init must do before the board is acted on, in the words every other command stops with, or ""."""
    try:
        older = restructure.pending(cfg, skip_cloud=True)  # every minute: a note only in the cloud is left unread
    except (OSError, ValueError, files.InCloud):  # a note that cannot be read is reported by the look that meets it
        older = []
    if older:
        return f"Run {files.program()} init to convert your role notes to the current layout (it backs them up and asks first)."
    try:
        renamed = rename.pending_step(cfg, skip_cloud=True)
    except files.InCloud:  # sent to the cloud between its stat and its read: skipped, as the look skips it
        renamed = False
    if renamed:
        return rename.message()
    return ""


def calls_resume_at() -> float | None:
    """llm.calls_resume_at, read from config.toml and usage.json as they are now; None when either cannot be read.

    None is never 0.0, which means the limit no longer binds: a config.toml saved with a mistake, or
    read half saved, keeps a pause for the day's limit as it is.
    """
    try:
        return llm.calls_resume_at()
    except (OSError, ValueError, SystemExit):  # a settings mistake or a broken file is reported where it is used
        return None


def day_limit_reached() -> str:
    """The stop for today's limit of calls, in its fixed words, as the status note shows it."""
    try:
        return str(llm.CallLimitError(llm.calls_limit()))
    except (OSError, ValueError, SystemExit):
        return "today's limit of calls to the AI is reached. Calls start again at midnight, local time."


# How an add ended, besides the statuses a stub can reach.
PAUSED, STOPPED, BUSY, MOVED, AWAY = "paused", "stopped", "busy", "moved", "away"


@dataclass
class Card:
    """What a card you add gives: the advert's link, any pasted text, the company from its title, and draft_when_added.

    `added_as` is the role that a card with this link became before, or "".
    """

    advert: str
    text: str
    company: str
    draft_when_added: bool
    added_as: str = ""


@dataclass
class AddEnded:
    """How adding one stub ended: the status it reached or why it went back, a fixed reason, and its text then."""

    ended: str
    why: str = ""
    left: tuple[int, int, str] | None = None  # the stub as the watcher left it, when it went back into To add
    due: dict[str, Any] | None = None  # the status and fields the note could not be given, to write at a later look
    for_the_day: bool = False  # it went back for the day's limit of calls, so adding waits until midnight


def add_card(
    cfg: Config,
    stub: Path,
    card: Card,
    busy_before: int = 0,
    reviewed: Callable[[], None] = lambda: None,
    spend: Callable[[Path], None] = lambda _: None,
) -> AddEnded:
    """Add one card's advert with add.add_advert, then move the card: to Added, Add failed, or back into To add.

    Runs in the adding pool. The stub's new status and its properties go in one write, and only
    while it is still in Adding, so a card you moved meanwhile stays where you put it. `busy_before`
    is how many times in a row it met a busy lock or a stop: at BUSY_LIMIT it fails instead of going back.
    `reviewed` is called once Claude's review is paid for, and `spend` with the role's Index note, before the card is
    moved to Added.
    """
    forget_closed_sites()  # the watcher runs for weeks, and each add is a new try
    try:
        if card.added_as:
            r = add.added_before(cfg, card.advert, card.added_as, card.text)
        else:
            r = add.add_advert(cfg, card.advert, card.text, card.company, card.draft_when_added, reviewed=reviewed)
    except llm.UnavailableError as e:
        back = back_to_to_add(stub, PAUSED, e.why)
        back.for_the_day = isinstance(e, llm.CallLimitError)
        return back
    except (StateBusyError, roles.VaultAwayError) as e:
        return try_again(stub, e, last=busy_before + 1 >= BUSY_LIMIT)
    except files.PathTooLong as e:  # Windows cannot hold the role's folder: trying again would change nothing
        log.error("adding %s stopped: %s", stub.name, e.code)
        return end(stub, ADD_FAILED, TOO_LONG)  # in fixed words: the path names the role, and holds backslashes
    except DamagedError as e:  # its words say which saved file, and what to do. A property cannot hold a backslash
        log.error("adding %s stopped: %s", stub.name, e)
        why = f"{e} Then move the card back into {TO_ADD}.".replace("\\", "/")
        return end(stub, ADD_FAILED, Reason(why, f"{e.short} The card says what to do."))
    except SystemExit as e:  # a check before work made again, or a stop after Claude's review
        if busy_before + 1 >= BUSY_LIMIT:  # it may come after the review, so it is not tried without end
            log.error("adding %s stopped %d times in a row: %s", stub.name, BUSY_LIMIT, e.code)
            return end(stub, ADD_FAILED, CHECK_STOPPED)
        return back_to_to_add(stub, STOPPED, e.code if isinstance(e.code, str) else str(e.code))
    except Exception:
        log.exception("adding %s stopped", stub.name)
        return end(stub, ADD_FAILED, UNEXPECTED)
    if r.outcome in (add.ADDED, add.TRACKED) and r.index is not None:
        link = roles.index_link(cfg, r.index)
        if r.problem:  # it may be about another job, so the card stays on the board and says what to do
            why = Reason(f"{r.problem} The link in {names.ADDED_LINK.key} opens the role it has.", short(r.problem))
            return end(stub, ADD_FAILED, why, {names.ADDED_LINK.key: link})
        spend(r.index)
        return end(stub, ADDED, f"{r.outcome}: {r.index.parent.name}", {names.ADDED_LINK.key: link})
    problem = r.problem or UNEXPECTED
    if text_helps(r.read) and not card.text:
        # pasting the text of a page nobody could read gets round it
        problem = Reason(problem + (OR_WAIT if r.resting else PASTE), short(problem))
    elif r.read == Outcome.UNREACHED:
        problem = Reason(problem + ONCE_REACHED, short(problem))
    return end(stub, ADD_FAILED, problem)


def try_again(stub: Path, e: StateBusyError | roles.VaultAwayError, last: bool) -> AddEnded:
    """Keep a card for another try, when the shared files stayed busy or the vault went, or fail it at the `last` one."""
    if isinstance(e, StateBusyError):
        if last:
            return end(stub, ADD_FAILED, BUSY_TOO_LONG)
        return back_to_to_add(stub, BUSY, "the state lock stayed busy")
    if last:
        # Its note cannot be written now, so the status is owed to it, and left_in_adding writes it and tells you.
        return AddEnded(MOVED, VAULT_WENT, due=due_as(ADD_FAILED, VAULT_WENT, {names.WHY_FAILED.key: VAULT_WENT}))
    # The card cannot be moved now either. A look finds it in Adding once the vault is back, and puts it in To add.
    return AddEnded(AWAY, e.says("it was not added", f". The card then goes back into {TO_ADD}"))


def due_as(status: str, why: str, fields: Mapping[str, str | bool] | None) -> dict[str, Any]:
    """The status and fields a card is still to be given, for watch.json, with the short form of why for the alert."""
    return {"status": status, "fields": dict(fields or {}), "short": short(why)}


def end(stub: Path, status: str, why: str, fields: Mapping[str, str | bool] | None = None) -> AddEnded:
    """Move a stub from Adding to `status`, with `fields`, or to Add failed with `why` as its problem too.

    It never raises for a note it cannot write. It returns the status as `due` instead, for the watcher to
    write later: left in Adding with nothing owed, the card would be added, and paid for, a second time.
    """
    if status == ADD_FAILED:
        fields = {**(fields or {}), names.WHY_FAILED.key: why}
    moved = AddEnded(MOVED, f"moved or renamed while it was added, so it was left as it is ({status} was due)")
    due = due_as(status, why, fields)
    try:
        return AddEnded(status, why) if draft.set_status(stub, status, only_from=ADDING, fields=fields) else moved
    except FileNotFoundError:
        moved.due = due  # renamed: the card is met again under its new name
        return moved
    except draft.UnsafeTextError:  # words that can never be written, now or later
        log.exception("%s could not be set to %s", stub.name, status)
        return end(stub, ADD_FAILED, UNEXPECTED)
    except (OSError, ValueError):
        log.exception("%s could not be set to %s; trying again", stub.name, status)
        return AddEnded(status, why, due=due)


def back_to_to_add(stub: Path, ended: str, why: str) -> AddEnded:
    """Put a stub back in To add, unchanged but for its status, and say why.

    When the card was moved or renamed meanwhile it is left as it is, and `ended` still says why the
    work stopped, so a Claude outage pauses adding whatever became of the card.
    """
    try:
        if draft.set_status(stub, TO_ADD, only_from=ADDING):
            st = stub.stat()
            return AddEnded(ended, why, (st.st_mtime_ns, st.st_size, stub.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (OSError, ValueError):  # left in Adding: a later look puts it back, and this try still counts
        log.exception("%s could not be put back in %s; trying again", stub.name, TO_ADD)
    return AddEnded(ended, why)


def beat(runs: bool, looked: float = 0.0) -> None:
    """Record that the watcher is alive, for a container's health check, and whether it starts the runs (`runs`).

    schedule.watcher_runs reads the second line, for schedule --show. `looked` is when every card was last read, for
    the next watcher (last_look): 0 when some were not.
    """
    now = datetime.now().isoformat(timespec="seconds")
    line = f"looked={datetime.fromtimestamp(looked).astimezone().isoformat()}\n" if looked else ""
    files.write_whole(Path(LOGS / "watch.alive"), f"{now}\nruns={'yes' if runs else 'no'}\n{line}")


def last_look() -> float:
    """When a watcher last read every card, by its own word in watch.alive, or 0 when it does not say."""
    try:
        said = (LOGS / "watch.alive").read_text(encoding="utf-8").splitlines()[2]
        return datetime.fromisoformat(said.removeprefix("looked=")).timestamp()
    except (OSError, ValueError, IndexError, OverflowError):
        return 0.0


def options() -> argparse.Namespace:
    """The watcher's options from the command line."""
    ap = ui.parser(
        __doc__.splitlines()[0],
        [
            f"{files.program()} watch",
            f"{files.program()} watch --runs       # also start the daily run, where there is no timer",
        ],
    )
    ap.add_argument("--runs", action="store_true", help="also start the daily run at run_times")
    ap.add_argument("--once", action="store_true", help="look once, wait for the work that starts, then stop")
    return ap.parse_args()


def cannot_start(mistakes: dict[str, str]) -> None:
    """Say that nothing watches the board until these lists of your own are right. cli.run ends the command."""
    args = options()  # first, as in run.cannot_start
    if run.attended():
        return
    setup_logging(LOGS / "watch.log")
    if cfg := trouble()[0]:
        until = f"Nothing acts on your cards{', and no run starts,' if args.runs else ''} until then."
        alert = partial(tell_mistaken_lists, cfg, mistakes, until)
        run.each_way({"an alert": alert, "Status.md": partial(write_no_start, cfg, mistakes)})


def main() -> None:
    args = options()
    setup_logging(LOGS / "watch.log")
    read = SettingsFiles()
    read.read = []  # your LISTS were read while the modules loaded, so the first look reads all of them again
    cfg = config()
    if (work := start_work_soon("watcher")) is None:
        sys.exit(
            f"The board is already being watched on this computer, by the watcher that {files.program()} schedule "
            "started or by one in another terminal. There is nothing to do: it acts on every card. To watch from here "
            "instead, stop that one first."
        )
    keep_settings(cfg)
    try:
        watch(cfg, args.runs, args.once, read)
    finally:
        keep_settings(None)
        end_work(work)


def cards_left(names: Collection[str], why: str) -> str:
    """Which cards one look left and why, as "2 cards changed a moment ago: Acme; Bolt": five of them by name."""
    listed = "; ".join(sorted(names)[:SHOWN_LEFT])
    if len(names) > SHOWN_LEFT:
        listed += f"; and {len(names) - SHOWN_LEFT} more"
    return f"{len(names)} card{'' if len(names) == 1 else 's'} {why}: {listed}"


def say_left(watcher: Watcher, too_new: set[str]) -> None:
    """With --once, say which cards were left and what acts on them, so that a look never ends in silence."""
    texts = {stub.stem: text for stub, ((_, _, text), _) in watcher.stub_seen.items()}
    to_add = [name for name, text in texts.items() if frontmatter(text, "status") == TO_ADD]
    keep_on = f"Leave {files.program()} watch running for that"
    for names_left, why, then in (
        (too_new, "changed a moment ago, so left alone", "Run this again in a few seconds"),
        (
            watcher.may_be_a_slip,
            f"moved to {NOT_APPLYING} in the last minute, so left alone",
            "Run this again in a minute",
        ),
        (watcher.in_their_minute(), "left alone, as what comes next waits for a minute and one look does not", keep_on),
        (to_add, f"in {TO_ADD} left alone, as one look never adds a card", keep_on),
    ):
        if names_left:
            log.info("%s. %s", cards_left(names_left, why), then)


def watch(cfg: Config, runs: bool, once: bool, read: SettingsFiles | None = None) -> None:
    """Look at the board every POLL seconds, for good, or with `once` until the work that starts has ended."""
    files.make_dir(LOGS)
    watcher = Watcher(cfg, runs=runs, read=read)
    watcher.recover_owed = True
    watcher.seen_to_end = once and sys.stderr.isatty()
    stop = "" if once or not sys.stderr.isatty() else ". Press Ctrl+C to stop"
    log.info("watching your board in %s%s", ui.short(cfg["tracker_dir"]), stop)
    too_new: set[str] | None = None
    last_beat, beat_refused, failed_with = 0.0, False, ""
    away: roles.VaultAwayError | None = None
    while True:
        try:
            clean = watcher.look()
            too_new = watcher.too_new if too_new is None else too_new & watcher.too_new
            if away:
                log.info("the vault is back, so the board is watched again")
            failed_with, away = "", None
        except roles.VaultAwayError as e:
            if once and watcher.idle():
                raise roles.VaultAwayStop(e) from e
            why = e.says("no card is acted on until it is back", "")
            if why != failed_with:
                log.error("%s", why)
            clean, failed_with, away = False, why, e
        except (Exception, SystemExit) as e:  # a stop is for a command you run, never for the watcher
            if repr(e) != failed_with:  # said once, as every look fails while a vault or a disk is away
                trace = not isinstance(e, DamagedError)  # that one says what to do
                log.error("a look at the board failed; trying again%s", "" if trace else f": {e}", exc_info=trace)
            clean, failed_with = False, repr(e)
        if once and watcher.idle():
            if watcher.for_init:  # typed by hand, so a stop that says what to run, not a wait
                sys.exit(watcher.for_init)
            if failed_with:
                sys.exit("The look at the board failed. The lines above say why.")
            say_left(watcher, too_new or set())
            return
        # Alive means the board is being read: a watcher that fails every look must show as unhealthy.
        if clean and time.time() - last_beat > 30:
            read_all = not watcher.for_init and not watcher.skipped
            try:
                beat(runs, looked=time.time() if read_all else 0.0)
                last_beat, beat_refused = time.time(), False
            except OSError as e:  # a full disk above all: the cards are still acted on, and the next look tries again
                if not beat_refused:
                    log.warning("cannot write watch.alive, so the watcher seems not to answer; trying again: %s", e)
                beat_refused = True
        time.sleep(POLL)


if __name__ == "__main__":
    main()
