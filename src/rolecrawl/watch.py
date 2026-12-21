#!/usr/bin/env python3
"""Watch the board and act when you move a card.

Usage:
  ./rolecrawl watch           react to cards moved to Generate or Not applying, until stopped
  ./rolecrawl watch --runs    also start the daily run at run_times, for a machine with no systemd timer
  ./rolecrawl watch --once    look once, wait for the work that starts, and stop

Dragging a card to another column in Obsidian rewrites the `status` property of that role's
Index note. This reads every Index note's status every couple of seconds and acts on two of them:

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
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import draft, files, notify, roles, ui
from .common import LOGS, Config, Plain, config, load_state, save_state, setup_logging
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

    def recover(self) -> None:
        """Put back in the queue any role left in Drafting by a watcher that was stopped mid-draft."""
        for index in roles.index_notes(self.cfg):
            try:
                if frontmatter(index.read_text(), "status") == DRAFTING and draft.set_status(index, GENERATE, DRAFTING):
                    log.info("%s was left in Drafting; queued again", roles.name_of(index))
            except (OSError, ValueError):
                continue  # look() reports a note that can't be read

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
        self.finished()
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
                if time.time() >= self.paused_until:  # the first card to hit it: say so once, not once a card
                    log.warning("drafting paused for %d minutes: %s", PAUSE // 60, out.paused)
                    notify.send(
                        self.cfg,
                        "rolecrawl: drafting is waiting",
                        f"{out.paused} Cards in Generate stay there and are drafted once that's fixed.",
                    )
                self.paused_until = time.time() + PAUSE
                self.waiting = out.paused
            elif out.moved:
                log.info("%s", out.moved)  # you moved it yourself, so there's nothing to tell you
            elif out.ok:
                log.info("%s is ready to apply", name)
            else:
                log.warning("draft failed for %s: %s", name, failed(out))
                notify.send(self.cfg, "rolecrawl: a draft needs you", f"{name}: {failed(out)}.")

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
        return not self.drafting and self.run is None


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
