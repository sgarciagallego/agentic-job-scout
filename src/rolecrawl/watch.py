#!/usr/bin/env python3
"""Watch the board and act when you move a card.

Usage:
  ./rolecrawl watch           react to cards moved to Generate or Not applying, until stopped
  ./rolecrawl watch --runs    also start the daily run at run_times, for a machine with no systemd timer
  ./rolecrawl watch --once    look once, wait for the work that starts, and stop

Dragging a card to another column in Obsidian rewrites the `status` property of that role's
Index note. This reads every Index note's status every couple of seconds and acts on two of them:

- Assess: a stub card you made with the plus on that column, a note directly in Roles/ with the
  advert's link in `advert`. Once it has been unchanged for 30 seconds, it moves to Assessing
  and add.assess fetches, reviews, prices and researches the advert, one at a time. The stub then
  moves to Added, with a link to the new role, or to Assess failed with the reason in
  `assess_problem`. It stays where it is, and leaves the board (decision 0008, section 1).

- Generate: the card moves to Drafting, the CV and cover letter are drafted and checked
  (draft.py), and it moves to Ready to apply, or to Draft failed with the reason in the role's
  Application note. Several cards are drafted at once, up to `draft_workers`.
- Not applying: after a minute, so a slip can be dragged back, the role's folder moves to
  Archive/, beside Roles/. It leaves the board, and
  is still remembered, so it isn't found again and still counts in the calibration report.
  `./rolecrawl restore "<Company>"` brings one back.

It also notices when you edit a draft: an HTML file newer than its PDF is printed again and
checked, and the result goes in the role's Application note.

It reads status by polling, not by file events: with a few dozen small notes that costs
nothing, it behaves the same on every file system and inside a container, and it can't miss
a note written into a folder created a moment before, which event watchers are known to do.

A note is left alone until it has been still for a few seconds, so a sync tool has finished
writing it. Your own moves always win: a status is only changed if it is still the one the
work started from.
"""

from __future__ import annotations

import logging
import subprocess
import time
from collections.abc import Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import add, draft, files, llm, notify, roles, run, ui
from .collect import Outcome
from .common import LOGS, Config, Plain, StateBusyError, config, load_state, save_state, setup_logging
from .liveness import frontmatter
from .publish import write_watcher_status
from .schedule import day_list

log = logging.getLogger("watch")
POLL = 2.0  # seconds between looks at the board
SETTLE = 3.0  # a note changed more recently than this may still be syncing
ARCHIVE_AFTER = (
    60.0  # a card stays in Not applying this long before its role is archived, so a slip can be dragged back
)
PAUSE = 30 * 60
STATUS_EVERY = (
    10 * 60
)  # how often Status.md's Watcher line is refreshed while nothing else changes  # how long to hold new drafts after Claude couldn't be reached, before trying one again
GENERATE, DRAFTING, NOT_APPLYING = "Generate", "Drafting", "Not applying"
# A stub card unchanged this long, by the watcher's own clock, is one you have finished typing into. Measured
# from when the watcher first saw it as it is now, as Obsidian keeps a file's modification time when it renames it.
STUB_SETTLE = 30.0
ASSESS, ASSESSING, ASSESS_FAILED, ADDED = roles.ASSESS, roles.ASSESSING, roles.ASSESS_FAILED, roles.ADDED

# What a stub's assess_problem says, in fixed words that quote nothing from the advert or from Claude.
NO_ADDRESS = "Paste the advert's link into Advert link. Paste its text below if the page cannot be read."
UNEXPECTED = "Something unexpected stopped it. The watcher's log has the details."
PASTE = " Paste the advert's text below the properties, then move the card back to Assess."
# A busy lock is tried again at the next look, but each try repeats Claude's review and research before it
# meets the lock. So a card that meets it this many times in a row fails (owner's decision, 2026-12-21).
BUSY_LIMIT = 3
BUSY_TOO_LONG = (
    "Another rolecrawl process held the shared files for too long, three times in a row. Check for a run that "
    "has hung, and that the state folder is on a local disk, not a network drive. Then move the card back to Assess."
)


# What a failed draft's log line and alert say. Never the failures themselves, which can quote your
# letter or CV: a log or an alert sent to notify_url is no place for them. The role's Application
# note, in your own vault, has them in full, and this log the traceback of a draft that stopped first.
FAILED = "the draft failed its checks or stopped. The role's Application note says why, or the watcher's log"


def failed(out: draft.Outcome) -> str:
    """FAILED, and the first failure when it was built as Plain: fixed text and numbers, quoting nothing of yours."""
    first = out.bad[0] if out.bad else None
    return f"{FAILED}. The first: {first}" if isinstance(first, Plain) else FAILED


class Watcher:
    """The board's state between looks: which roles are being drafted, and the run in progress."""

    def __init__(self, cfg: Config, runs: bool = False) -> None:
        self.cfg, self.runs = cfg, runs
        self.pool = ThreadPoolExecutor(max(1, int(cfg.get("draft_workers") or 1)), thread_name_prefix="draft")
        self.drafting: dict[str, Future[draft.Outcome]] = {}
        # Each edited draft tried, by its HTML's time, so one that can't be printed isn't retried forever.
        self.rechecked: dict[Path, float] = {}
        self.run: subprocess.Popen[bytes] | None = None
        self.paused_until = 0.0  # no new drafts before this time: Claude can't be reached, and why was said once
        self.unreadable: set[str] = set()  # cards already reported as unreadable, so each is reported once
        self.waiting = ""  # why drafting is paused, for the status note
        self.shown: tuple[tuple[str, ...], str] | None = None  # what Status.md last said
        self.shown_at = 0.0
        # Stub cards are assessed one at a time, in a pool of their own, so drafting and the run never wait on them.
        self.assess_pool = ThreadPoolExecutor(1, thread_name_prefix="assess")
        self.assessing: tuple[Path, Future[Assessed]] | None = None
        self.assess_paused_until = 0.0  # no stub is assessed before this time: a check before work stopped
        # Each stub as last seen (modification time, size and text), with when it was first seen so, by self.clock.
        self.stub_seen: dict[Path, tuple[tuple[int, int, str], float]] = {}
        # How many times in a row each stub met a busy lock. Kept in memory only: a restart starts it at zero,
        # which allows at most BUSY_LIMIT more tries, as a busy lock never stops the watcher.
        self.busy: dict[Path, int] = {}
        self.clock = time.monotonic  # the watcher's own clock, never a file's time, which a sync or a rename can keep

    def recover(self) -> None:
        """Put back in the queue any role left in Drafting, and any stub left in Assessing, by a stopped watcher."""
        for index in roles.index_notes(self.cfg):
            try:
                if frontmatter(index.read_text(), "status") == DRAFTING and draft.set_status(index, GENERATE, DRAFTING):
                    log.info("%s was left in Drafting; queued again", roles.name_of(index))
            except (OSError, ValueError):
                continue  # look() reports a note that can't be read
        for stub in roles.stubs(self.cfg):
            try:
                if frontmatter(stub.read_text(), "status") == ASSESSING and draft.set_status(stub, ASSESS, ASSESSING):
                    log.info("%s was left in Assessing; queued again", stub.name)
            except (OSError, ValueError):
                continue

    def look(self) -> bool:
        """One look at the board: act on each card, report drafts that ended, start a run that is due.

        Each card is handled on its own, so one note that can't be read never stops the
        others, the drafts in progress or the daily run. Returns whether every card was read.
        """
        now, clean = time.time(), True
        for index in roles.index_notes(self.cfg):
            try:
                self.card(index, now)
                self.unreadable.discard(roles.name_of(index))
            except FileNotFoundError:
                continue  # moved or archived since the folder was listed
            except Exception:
                clean = False
                name = roles.name_of(index)
                if name not in self.unreadable:
                    self.unreadable.add(name)
                    log.exception("cannot act on %s", name)
                    notify.send(
                        self.cfg,
                        "rolecrawl: a card is being skipped",
                        f"rolecrawl cannot read the properties of {name}/Index.md. Open the note and check the lines "
                        "between the --- at the top, the status line above all. Every other card is still being handled.",
                    )
        self.stub_cards()
        self.finished()
        self.finished_assessing()
        if self.runs:
            self.daily_run()
        self.show()
        return clean

    def show(self) -> None:
        """Keep Status.md saying what is being drafted, and that the watcher is alive.

        It's written when what's drafting changes, and otherwise every ten minutes, so a stopped
        watcher shows as a time that has gone stale, without a write on every look.
        """
        waiting = self.waiting if time.time() < self.paused_until else ""
        now = (tuple(sorted(self.drafting)), waiting)
        if now != self.shown or time.time() - self.shown_at >= STATUS_EVERY:
            self.shown, self.shown_at = now, time.time()
            write_watcher_status(self.cfg, datetime.now().strftime("%Y-%m-%d %H:%M"), list(now[0]), waiting)

    def card(self, index: Path, now: float) -> None:
        """Act on one card: draft it, archive it, or check a draft you edited."""
        name = roles.name_of(index)
        if now - index.stat().st_mtime < SETTLE or name in self.drafting:
            return
        status = frontmatter(index.read_text(), "status")
        if status == GENERATE:
            if now >= self.paused_until and draft.set_status(index, DRAFTING, only_from=GENERATE):
                log.info("drafting %s", name)
                self.drafting[name] = self.pool.submit(draft.generate, self.cfg, index.parent)
        elif status == NOT_APPLYING:
            if now - index.stat().st_mtime >= ARCHIVE_AFTER:
                log.info("archived %s", roles.archive(self.cfg, index.parent).name)
        else:
            self.edited_drafts(index.parent, now)

    def edited_drafts(self, folder: Path, now: float) -> None:
        """Print and check again the drafts of this role that you've edited and finished saving."""
        pages = [
            p
            for p in draft.edited(self.cfg, folder)
            if now - p.stat().st_mtime >= SETTLE and self.rechecked.get(p) != p.stat().st_mtime
        ]
        if not pages:
            return
        for p in pages:
            self.rechecked[p] = p.stat().st_mtime
        out = draft.recheck(self.cfg, folder)
        # How many checks failed, never what they quote: a failure can hold a line of your letter.
        log.info("%s: edited draft %s", folder.name, "passes" if out.ok else f"fails: {failed(out)}")

    def finished(self) -> None:
        """Report each draft that has ended: tell you about a failure, and pause once if Claude can't be reached."""
        for name, future in list(self.drafting.items()):
            if not future.done():
                continue
            del self.drafting[name]
            try:
                out = future.result()
            except BaseException:
                log.exception("the draft of %s ended without a result", name)
                out = draft.Outcome(bad=["the draft ended without finishing. The watcher's log has the details."])
            if out.paused:
                self.wait_for_claude(out.paused)
            elif out.moved:
                log.info("%s", out.moved)  # you moved it yourself, so there's nothing to tell you
            elif out.ok:
                log.info("%s is ready to apply", name)
            else:
                log.warning("draft failed for %s: %s", name, failed(out))
                notify.send(self.cfg, "rolecrawl: a draft needs you", f"{name}: {failed(out)}.")

    def wait_for_claude(self, why: str) -> None:
        """Hold new drafts and assessments for PAUSE: Claude is out of reach. Said once, not once a card."""
        if time.time() >= self.paused_until:  # the first card to hit it
            log.warning("drafting and assessing paused for %d minutes: %s", PAUSE // 60, why)
            notify.send(
                self.cfg,
                "rolecrawl: drafting is waiting",
                f"{why} Cards in Generate and Assess stay there and are handled once that's fixed.",
            )
        self.paused_until = time.time() + PAUSE
        self.waiting = why

    # ---------- stub cards ----------

    def stub_cards(self) -> None:
        """Act on each stub card that has settled: assess it, fail it for want of a link, or put it back.

        Each stub is handled on its own, so one that cannot be read never stops the others.
        """
        seen: dict[Path, tuple[tuple[int, int, str], float]] = {}
        for stub in roles.stubs(self.cfg):
            try:
                self.stub_card(stub, seen)
                self.unreadable.discard(stub.name)
            except FileNotFoundError:
                continue  # renamed or deleted since the folder was listed: seen afresh at its new name
            except Exception:
                if stub.name not in self.unreadable:
                    self.unreadable.add(stub.name)
                    log.exception("cannot act on the stub card %s", stub.name)
        self.stub_seen = seen

    def stub_card(self, stub: Path, seen: dict[Path, tuple[tuple[int, int, str], float]]) -> None:
        """Act on one stub card once it has been unchanged for long enough, by the watcher's own clock."""
        st, text = stub.stat(), stub.read_text()
        now_is = (st.st_mtime_ns, st.st_size, text)
        before = self.stub_seen.get(stub)
        since = before[1] if before and before[0] == now_is else self.clock()
        seen[stub] = (now_is, since)
        still = self.clock() - since
        status = frontmatter(text, "status")
        if status == ASSESSING and self.assessing is None and still >= SETTLE:
            # Nothing is being assessed, so this was left by a stop, or renamed while it was assessed.
            if draft.set_status(stub, ASSESS, only_from=ASSESSING):
                log.info("%s was left in Assessing; queued again", stub.name)
        elif status == ASSESS and still >= STUB_SETTLE:
            self.start_assessing(stub, text)

    def start_assessing(self, stub: Path, text: str) -> None:
        """Move a settled stub to Assessing and assess it, or to Assess failed when it gives no link.

        It waits while another stub is assessed, while Claude is out of reach, and while a check before
        work stops, which it says once in an alert.
        """
        advert = frontmatter(text, "advert").strip().strip("'").strip()
        if not advert:
            if draft.set_status(stub, ASSESS_FAILED, only_from=ASSESS, fields={"assess_problem": NO_ADDRESS}):
                self.tell_failed(stub, NO_ADDRESS)
            return
        if self.assessing is not None or time.time() < max(self.paused_until, self.assess_paused_until):
            return
        try:
            run.stop_for_flat_notes(self.cfg)
            run.stop_for_unfilled_evidence(self.cfg)
        except SystemExit as e:
            self.wait_to_assess(str(e.code))
            return
        clear = {"assess_problem": ""} if frontmatter(text, "assess_problem") else {}
        if not draft.set_status(stub, ASSESSING, only_from=ASSESS, fields=clear):
            return
        card = Card(advert, roles.stub_body(text), roles.stub_company(stub), frontmatter(text, "generate") == "true")
        log.info("assessing %s", stub.name)
        self.assessing = (stub, self.assess_pool.submit(assess_stub, self.cfg, stub, card, self.busy.get(stub, 0)))

    def wait_to_assess(self, why: str) -> None:
        """Hold assessing for PAUSE, as a check before work stopped it. Said once in an alert, not once a look."""
        if time.time() >= self.assess_paused_until:
            log.warning("assessing paused for %d minutes: %s", PAUSE // 60, why)
            notify.send(
                self.cfg,
                "rolecrawl: assessing is waiting",
                f"{why} Cards in Assess stay there and are assessed once that is fixed.",
            )
        self.assess_paused_until = time.time() + PAUSE

    def tell_failed(self, stub: Path, problem: str) -> None:
        """One alert for a stub that went to Assess failed, naming the stub and the fixed reason, never the advert."""
        log.warning("%s could not be assessed: %s", stub.name, problem)
        notify.send(self.cfg, "rolecrawl: an advert could not be assessed", f"{stub.stem}: {problem}")

    def finished_assessing(self) -> None:
        """Report the assessment that has ended, if it has: an alert for a failure, a pause for Claude."""
        if self.assessing is None or not self.assessing[1].done():
            return
        stub, future = self.assessing
        self.assessing = None
        try:
            out = future.result()
        except BaseException:  # the stub stays in Assessing, and goes back to Assess at a later look
            log.exception("assessing %s ended without a result", stub.name)
            return
        if out.ended in (BUSY, STOPPED):  # a stop inside the work can come after Claude's review: counted too
            self.busy[stub] = self.busy.get(stub, 0) + 1
        else:  # a success, another failure or an outage ends a run of busy locks and stops
            self.busy.pop(stub, None)
        if out.ended == ASSESS_FAILED:
            self.tell_failed(stub, out.why)
        elif out.ended == PAUSED:
            self.wait_for_claude(out.why)
        elif out.ended == STOPPED:
            self.wait_to_assess(out.why)
        elif out.ended == BUSY and out.left is not None:
            self.stub_seen[stub] = (out.left, float("-inf"))  # its own write, not yours: tried again at the next look
            log.info("%s went back to Assess: %s", stub.name, out.why)
        else:
            log.info("%s: %s", stub.name, out.why)

    def due(self, now: datetime) -> str | None:
        """The run slot ("2026-12-21 10:00") that is due and hasn't run, if there is one.

        A slot missed while this wasn't running is caught up once, the same day only.
        """
        if now.strftime("%a") not in day_list(self.cfg):
            return None
        done = load_state("watch.json", {}).get("last_run", "")
        slots = [f"{now:%Y-%m-%d} {t}" for t in sorted(self.cfg["run_times"]) if f"{now:%H:%M}" >= t]
        return slots[-1] if slots and slots[-1] > done else None

    def daily_run(self) -> None:
        """Start the daily run when one is due. The run reports its own failure (see run.py), so this only logs."""
        if self.run is not None:
            code = self.run.poll()
            if code is None:
                return
            self.run = None
            if code:
                log.error("the run stopped with exit code %d", code)
            else:
                log.info("the run finished")
        if slot := self.due(datetime.now()):
            save_state("watch.json", load_state("watch.json", {}) | {"last_run": slot})
            cmd, env = files.command("run")
            log.info("starting the run for %s", slot)
            files.make_dir(LOGS)
            with (LOGS / "pipeline.log").open("ab") as out:
                self.run = subprocess.Popen(cmd, env=env, stdout=out, stderr=subprocess.STDOUT)

    def idle(self) -> bool:
        return not self.drafting and self.run is None and self.assessing is None


# How an assessment ended, besides the statuses a stub can reach.
PAUSED, STOPPED, BUSY, MOVED = "paused", "stopped", "busy", "moved"


@dataclass
class Card:
    """What a stub card gives: the advert's link, any pasted text, the company from its title, and generate."""

    advert: str
    text: str
    company: str
    generate: bool


@dataclass
class Assessed:
    """How assessing one stub ended: the status it reached or why it went back, a fixed reason, and its text then."""

    ended: str
    why: str = ""
    left: tuple[int, int, str] | None = None  # the stub as the watcher left it, when it went back to Assess


def assess_stub(cfg: Config, stub: Path, card: Card, busy_before: int = 0) -> Assessed:
    """Assess one stub's advert with add.assess, then move the stub: to Added, Assess failed, or back to Assess.

    Runs in the assessing pool. The stub's new status and its properties go in one write, and only
    while it is still in Assessing, so a card you moved meanwhile stays where you put it. `busy_before`
    is how many times in a row it met a busy lock or a stop: at BUSY_LIMIT it fails instead of going back.
    """
    try:
        r = add.assess(cfg, card.advert, card.text, card.company, card.generate)
    except llm.UnavailableError as e:
        return back_to_assess(stub, PAUSED, str(e))
    except StateBusyError:
        if busy_before + 1 >= BUSY_LIMIT:
            return end(stub, ASSESS_FAILED, BUSY_TOO_LONG)
        return back_to_assess(stub, BUSY, "the state lock stayed busy")
    except SystemExit as e:  # a check before work made again, or a stop after Claude's review
        if busy_before + 1 >= BUSY_LIMIT:  # it may come after the review, so it is not tried without end
            log.error("assessing %s stopped %d times in a row: %s", stub.name, BUSY_LIMIT, e.code)
            return end(stub, ASSESS_FAILED, UNEXPECTED)
        return back_to_assess(stub, STOPPED, str(e.code))
    except Exception:
        log.exception("assessing %s stopped", stub.name)
        return end(stub, ASSESS_FAILED, UNEXPECTED)
    if r.outcome in (add.ADDED, add.TRACKED) and r.index is not None:
        try:
            link = roles.index_link(cfg, r.index)
            return end(stub, ADDED, f"{r.outcome}: {r.index.parent.name}", {"added": link})
        except (OSError, ValueError):
            log.exception("%s: the role is written, and the stub could not be set to Added", stub.name)
            return end(stub, ASSESS_FAILED, UNEXPECTED)
    problem = r.problem or UNEXPECTED
    if r.read not in (None, Outcome.FOUND, Outcome.BAD_ADDRESS) and not card.text:
        problem += PASTE  # the page could not be read: the text pasted into the card is the way round
    return end(stub, ASSESS_FAILED, problem)


def end(stub: Path, status: str, why: str, fields: Mapping[str, str | bool] | None = None) -> Assessed:
    """Move a stub from Assessing to `status`, with `fields`, or to Assess failed with `why` as its problem."""
    if status == ASSESS_FAILED:
        fields = {"assess_problem": why}
    try:
        if draft.set_status(stub, status, only_from=ASSESSING, fields=fields):
            return Assessed(status, why)
    except FileNotFoundError:
        pass
    return Assessed(MOVED, f"moved or renamed while it was assessed, so it was left as it is ({status} was due)")


def back_to_assess(stub: Path, ended: str, why: str) -> Assessed:
    """Put a stub back in Assess, unchanged but for its status, and say why.

    When the card was moved or renamed meanwhile it is left as it is, and `ended` still says why the
    work stopped, so a Claude outage pauses assessing whatever became of the card.
    """
    try:
        if draft.set_status(stub, ASSESS, only_from=ASSESSING):
            st = stub.stat()
            return Assessed(ended, why, (st.st_mtime_ns, st.st_size, stub.read_text()))
    except FileNotFoundError:
        pass
    return Assessed(ended, why)


def restore() -> None:
    """./rolecrawl restore "<Company>": bring a role back from Archive/ to the board, as Shortlisted."""
    ap = ui.parser(
        "Bring a role you moved to Not applying back to the board, as Shortlisted.",
        [f'{files.program()} restore "Acme"'],
    )
    ap.add_argument("role", help="a company's name, or any unique part of the archived role's folder name")
    args = ap.parse_args()
    target = roles.restore(config(), args.role)
    ui.ok(f"Restored {target.name}", "it's back on the board under Shortlisted")


def beat() -> None:
    """Record that the watcher is alive, for a container's health check."""
    Path(LOGS / "watch.alive").write_text(datetime.now().isoformat(timespec="seconds"))


def main() -> None:
    ap = ui.parser(
        __doc__.splitlines()[0],
        [
            f"{files.program()} watch",
            f"{files.program()} watch --runs       # also start the daily run, where there is no timer",
        ],
    )
    ap.add_argument("--runs", action="store_true", help="also start the daily run at run_times")
    ap.add_argument("--once", action="store_true", help="look once, wait for the work that starts, then stop")
    args = ap.parse_args()
    setup_logging()
    cfg = config()
    files.make_dir(LOGS)
    watcher = Watcher(cfg, runs=args.runs)
    watcher.recover()
    log.info("watching %s", cfg["roles_dir"])
    last_beat = 0.0
    while True:
        try:
            clean = watcher.look()
        except Exception:
            log.exception("a look at the board failed; trying again")
            clean = False
        if args.once and watcher.idle():
            return
        # Alive means the board is being read: a watcher that fails every look must show as unhealthy.
        if clean and time.time() - last_beat > 30:
            beat()
            last_beat = time.time()
        time.sleep(POLL)


if __name__ == "__main__":
    main()
