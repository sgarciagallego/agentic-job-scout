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
- Not applying: the role's folder moves to Archive/, beside Roles/. It leaves the board, and
  is still remembered, so it isn't found again and still counts in the calibration report.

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

import argparse
import logging
import subprocess
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import draft, files, notify, roles
from .common import LOGS, Config, config, load_state, save_state, setup_logging
from .liveness import frontmatter
from .schedule import day_list

log = logging.getLogger("watch")
POLL = 2.0  # seconds between looks at the board
SETTLE = 3.0  # a note changed more recently than this may still be syncing
GENERATE, DRAFTING, NOT_APPLYING = "Generate", "Drafting", "Not applying"


class Watcher:
    """The board's state between looks: which roles are being drafted, and the run in progress."""

    def __init__(self, cfg: Config, runs: bool = False) -> None:
        self.cfg, self.runs = cfg, runs
        self.pool = ThreadPoolExecutor(max(1, int(cfg.get("draft_workers") or 1)), thread_name_prefix="draft")
        self.drafting: dict[str, Future[draft.Outcome]] = {}
        self.rechecked: dict[
            Path, float
        ] = {}  # each edited draft tried, by its HTML's time, so a failure isn't retried forever
        self.run: subprocess.Popen[bytes] | None = None

    def recover(self) -> None:
        """Put back in the queue any role left in Drafting by a watcher that was stopped mid-draft."""
        for index in roles.index_notes(self.cfg):
            if frontmatter(index.read_text(), "status") == DRAFTING and draft.set_status(index, GENERATE, DRAFTING):
                log.info("%s was left in Drafting; queued again", roles.name_of(index))

    def look(self) -> None:
        """One look at the board: start a draft for each card in Generate, archive each in Not applying."""
        now = time.time()
        for index in roles.index_notes(self.cfg):
            name = roles.name_of(index)
            try:
                if now - index.stat().st_mtime < SETTLE:
                    continue
                status = frontmatter(index.read_text(), "status")
            except OSError:
                continue  # moved or mid-write: it'll be there on the next look
            if status == GENERATE and name not in self.drafting:
                if draft.set_status(index, DRAFTING, only_from=GENERATE):
                    log.info("drafting %s", name)
                    self.drafting[name] = self.pool.submit(draft.generate, self.cfg, index.parent)
            elif status == NOT_APPLYING and name not in self.drafting:
                log.info("archived %s", roles.archive(self.cfg, index.parent).name)
            elif name not in self.drafting:
                self.edited_drafts(index.parent, now)
        self.finished()
        if self.runs:
            self.daily_run()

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
        log.info("%s: edited draft %s", folder.name, "passes" if out.ok else "fails: " + "; ".join(out.bad))

    def finished(self) -> None:
        """Report each draft that has ended, and tell you about the ones that failed."""
        for name, future in list(self.drafting.items()):
            if not future.done():
                continue
            del self.drafting[name]
            out = future.result()  # generate() catches whatever went wrong and returns it as a failure
            if out.ok:
                log.info("%s is ready to apply", name)
            else:
                log.warning("draft failed for %s: %s", name, "; ".join(out.bad))
                notify.send(self.cfg, "Draft failed", f"{name}: {out.bad[0]}")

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
        """Start the daily run when one is due, and report the last one when it ends."""
        if self.run is not None:
            code = self.run.poll()
            if code is None:
                return
            self.run = None
            if code:
                log.error("the run stopped with exit code %d", code)
                notify.send(self.cfg, "Job search run failed", f"It stopped with an error. See {LOGS / 'pipeline.log'}")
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


def beat() -> None:
    """Record that the watcher is alive, for a container's health check."""
    Path(LOGS / "watch.alive").write_text(datetime.now().isoformat(timespec="seconds"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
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
            watcher.look()
        except Exception:  # one bad note must not stop every other card being acted on
            log.exception("a look at the board failed; trying again")
        if args.once and watcher.idle():
            return
        if time.time() - last_beat > 30:
            beat()
            last_beat = time.time()
        time.sleep(POLL)


if __name__ == "__main__":
    main()
