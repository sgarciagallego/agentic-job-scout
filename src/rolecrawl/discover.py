#!/usr/bin/env python3
"""Find companies worth checking in full, from the career-ops employer registry.

The registry (github.com/career-ops-hq/career-ops, folder employers/) lists tens of
thousands of company job boards on the ATS types this pipeline reads. This script checks
each board not yet in either companies list (the shipped one and yours), titles and locations only, and adds any board with a
role the gate's title and location rules would keep. run.py starts it once a run has ended,
every `discover_every_days`, and the next run reads those boards in full. Boards that didn't answer are skipped for a
week, and the registry itself is downloaded again once a week.

  ./rolecrawl discover              sweep the registry (stops after 40 minutes; the rest wait a day)
  ./rolecrawl discover --dry-run    sweep, but don't change your companies.json

Data credit, as the licences require: employer registry by career-ops contributors,
CC BY 4.0 (https://github.com/career-ops-hq/career-ops/tree/main/employers). Some rows
come from lists it credits in employers/THIRD_PARTY_NOTICES.md: ATS Company Directory by
LastRound AI (CC BY 4.0), ATS Career Page URLs by Latmay (CC BY 4.0), and kalil0321/
ats-scrapers (MIT). Only board addresses are used.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

from . import files, pace, systems, ui, web, work_marks
from .ats import board
from .ats_personio import personio_feed
from .ats_workday import workday_search
from .collect import READING
from .gate import Rules
from .job_boards import add_companies, load_companies, slug_ok
from .listings import job
from .log_lines import setup_logging
from .saved_files import load_state, save_state, saved
from .settings_file import Config, config
from .sources import SourceDownError, must_list, read_each
from .wanted_jobs import title_ok
from .web import Refusal

RETRY_DOWN_DAYS = 7  # a board that didn't answer is tried again after this
REFRESH_REGISTRY_DAYS = 7
TIME_LIMIT = 40 * 60
SAVE_EVERY = 60  # seconds: how much of a sweep is lost when it is cut off
# This many refusals in a row, and a platform is asked nothing more today
REFUSED_IN_A_ROW = 3
# This many boards in a row with no answer at all is a fault of the network or the platform, not of each board
SILENT_IN_A_ROW = 25
SILENT = (Refusal.UNREACHED, Refusal.NO_ANSWER, Refusal.REFUSED, Refusal.NO_RULES, Refusal.ODD)
LOOK_FOR_A_RUN = 5  # seconds between two looks for a run that has started


def run_going() -> bool:
    """Whether a run is going on, or another command that reads the job boards, such as a preview of a run."""
    return any(work_marks.work_on(name) == "going" for name in ("run", READING))


GIT_SECONDS = 10 * 60  # for each git step of the registry download

TYPES = [
    "greenhouse",
    "ashby",
    "lever",
    "workable",
    "recruitee",
    "personio",
    "pinpoint",
    "smartrecruiters",
    "teamtailor",
    "breezy",
    "workday",
]
REPO = "https://github.com/career-ops-hq/career-ops.git"
CREDIT = "career-ops employer registry (CC BY 4.0)"
log = logging.getLogger(__name__)


def registry() -> list[dict[str, str]]:
    """Shallow, sparse download of just the boards we can read, or a stop that says what to check."""
    missing = (
        "Finding new companies needs git, which is missing or cannot start where rolecrawl runs. "
        f"{files.cmd_only('git')}"
        f"Install it ({systems.hint('git')}) and try again."
    )
    git = files.program_path("git")
    if not git:
        sys.exit(missing)
    # Removed however the download ends, a half-made clone included.
    with tempfile.TemporaryDirectory(prefix="career-ops-registry-") as name:
        tmp = Path(name)

        def run(*args: str) -> None:
            # A time limit, so a stalled download stops here, where the folder is removed, and not at run's.
            subprocess.run([git, *args], cwd=tmp, check=True, capture_output=True, timeout=GIT_SECONDS)

        try:
            # Never with submodules: git has had faults that a hostile one reaches (CVE-2026-111760).
            run("clone", "--depth", "1", "--filter=blob:none", "--sparse", REPO, ".")
            run("sparse-checkout", "set", *[f"employers/boards/{t}" for t in TYPES])
        except OSError:
            sys.exit(missing)
        except subprocess.TimeoutExpired:
            sys.exit(
                "The registry that new companies are found in could not be downloaded with git: it took more than "
                f"{GIT_SECONDS // 60} minutes. Check your internet connection, then try again. The companies you have "
                "are unchanged."
            )
        except subprocess.CalledProcessError as e:
            said = (e.stderr or b"").decode(errors="replace").strip().splitlines()[-1:] or ["no reason given"]
            sys.exit(
                f"The registry that new companies are found in could not be downloaded with git ({said[0]}). "
                "Check your internet connection, then try again. The companies you have are unchanged."
            )
        rows = []
        for f in (tmp / "employers/boards").rglob("*.ndjson"):
            for line in f.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                row = {"ats": r.get("ats"), "slug": r.get("board"), "name": r.get("name", "")}
                # Anyone can propose a row, and its slug becomes an address: one its ATS could never have is left out.
                if row["ats"] in TYPES and slug_ok(row):
                    rows.append(row)
    if not rows:  # said, and never saved as a registry with nothing in it
        sys.exit(
            "The registry that new companies are found in was downloaded, but rolecrawl knows none of its job boards. "
            "It may have a new layout, so look for a newer rolecrawl. The companies you have are unchanged."
        )
    return rows


def cached_registry() -> list[dict[str, str]]:
    """The registry rows, downloaded again when the saved copy is a week old."""
    reg = load_state("registry.json", {})
    if not reg or time.time() - reg.get("fetched", 0) > REFRESH_REGISTRY_DAYS * 86400:
        reg = {"fetched": time.time(), "rows": registry()}
        save_state("registry.json", reg)
    rows: list[dict[str, str]] = reg["rows"]
    return rows


def light(entry: dict[str, str], cfg: Config) -> list[dict[str, Any]]:
    """Titles and locations only. Greenhouse without content keeps each call small, and Personio takes just one.

    A row saved by an older version is checked again here, before its slug becomes an address. Raises SourceDownError
    when the board gives no answer, and another error when it gives one that cannot be read.
    """
    if not slug_ok(entry):
        raise ValueError("a name its ATS could never have")
    if entry["ats"] == "workday":
        found = workday_search(entry["slug"], tuple(cfg["search_terms"][:4]))
        return read_each(found, lambda j: job("", "", j["title"], j.get("locationsText"), "", ""))
    if entry["ats"] == "greenhouse":
        d = must_list(f"https://boards-api.greenhouse.io/v1/boards/{entry['slug']}/jobs", "jobs")
        return read_each(d["jobs"], lambda j: job("", "", j["title"], (j.get("location") or {}).get("name"), "", ""))
    if entry["ats"] == "personio":
        feed = personio_feed(entry["slug"], "en")
        return read_each(feed, lambda p: job("", "", p.findtext("name"), p.findtext("office"), "", ""))
    return board(entry)


Row = dict[str, str]


def name_of(r: Row) -> str:
    """What a registry row is called in registry_status.json."""
    return f"{r['ats']}:{r['slug'].lower()}"


def place(r: Row) -> str:
    """The platform of a board, with the data centre for Workday: "workday wd5"."""
    return f"{r['ats']} {r['slug'].split('/')[1]}" if r["ats"] == "workday" else r["ats"]


def had_enough() -> set[str]:
    """The places where a run in the last day left REFUSED_IN_A_ROW job boards or more, as they asked for fewer requests."""
    path = saved("source_health.json")
    if not path.exists() or time.time() - path.stat().st_mtime > 86400:
        return set()
    busy = (
        name.partition(":") for name, h in load_state("source_health.json", {}).items() if h.get("why") == Refusal.BUSY
    )
    at = Counter(place({"ats": ats, "slug": slug}) for ats, _, slug in busy)
    return {where for where, n in at.items() if n >= REFUSED_IN_A_ROW}


class Sweep:
    """One look through the registry, with a thread for each platform, so each is asked at its own pace.

    Workday has one for each of its data centres, as one can refuse while the others answer (pace.place_of).

    `status` has what each board said and when: "ok", "down" for one that is left for a week, or "busy" for one whose
    platform had enough for the day. A board that was not asked gets no entry, so the next sweep begins with it.
    """

    def __init__(self, cfg: Config, status: dict[str, Any], deadline: float, dry: bool = False) -> None:
        self.cfg, self.status, self.deadline, self.dry = cfg, status, deadline, dry
        self.loc_ok = Rules(cfg).location_ok  # the same places the gate accepts, your own locations_ok included
        self.found: list[dict[str, str]] = []
        self.added = 0  # how many of `found` are in companies.json
        self.asked: Counter[str] = Counter()  # by what they said
        self.cut = False  # whether a run that started ended it
        self.lock = threading.Lock()

    def run(self, rows: list[Row]) -> None:
        """Ask every board in `rows`, in their order on each platform, until the deadline."""
        lanes: dict[str, list[Row]] = {}
        for r in rows:
            lanes.setdefault(place(r), []).append(r)
        # Daemons, so a board that never answers cannot hold the process past its time
        threads = [threading.Thread(target=self.lane, args=(lane,), daemon=True) for lane in lanes.values()]
        for t in threads:
            t.start()
        saved = looked = time.time()
        try:
            while any(t.is_alive() for t in threads) and time.time() < self.deadline:
                time.sleep(0.2)
                if time.time() - looked >= LOOK_FOR_A_RUN:
                    looked = time.time()
                    if run_going():
                        log.info("a run has started, and it reads the same sites, so the rest wait for the next search")
                        self.cut = True
                        break
                if time.time() - saved >= SAVE_EVERY:
                    self.save()
                    saved = time.time()
        finally:  # Ctrl+C too
            self.deadline = 0  # so no thread asks another board
            self.save()

    def lane(self, rows: list[Row]) -> None:
        """Ask one platform's boards, one after the other. It ends early when the platform refuses or goes silent."""
        refused = waiting = 0
        silent: list[Row] = []  # the last boards in a row with no answer: written down once another one answers
        for r in rows:
            if time.time() >= self.deadline:
                break
            sent = web.requests_sent()
            said, hits = self.ask(r)
            if said in web.FOR_NOW and web.requests_sent() == sent:  # closed by an earlier answer: not asked
                waiting += 1
                continue
            if said in SILENT:
                silent.append(r)
                if len(silent) < SILENT_IN_A_ROW:
                    continue
                log.warning("%s gave no answer %d times in a row, so the rest wait", place(r), len(silent))
                break
            self.note(silent, "down")
            silent = []
            refused = refused + 1 if said == Refusal.BUSY else 0
            self.note([r], "busy" if refused else "down" if said else "ok", hits)
            if refused == REFUSED_IN_A_ROW:
                log.warning("%s asked for fewer requests, so the rest wait for the next search", place(r))
                break
        if waiting:
            log.warning("%s could not be asked for now. Job boards left for the next search: %d", place(r), waiting)
        # No board answered after these, so the fault may be the platform's or the network's: they are not "down"
        self.note(silent, "busy")

    def ask(self, r: Row) -> tuple[Refusal, list[dict[str, Any]]]:
        """Why a board gave no answer, or NONE with its roles that fit your title and place rules."""
        try:
            jobs = light(r, self.cfg)
        except SourceDownError as e:
            return e.why, []
        except Exception:  # noqa: BLE001 - an odd answer costs one board, which is tried again in a week
            return Refusal.GONE, []
        return Refusal.NONE, [j for j in jobs if title_ok(j["title"]) and self.loc_ok.search(j.get("loc") or "")]

    def note(self, rows: list[Row], said: str, hits: list[dict[str, Any]] | None = None) -> None:
        """Write down what these boards said, and the one with `hits` as a company to add."""
        with self.lock:
            for r in rows:
                self.status[name_of(r)] = {"s": said, "t": time.time()}
                self.asked[said] += 1
                if hits:
                    why = "; ".join(sorted({h["title"] for h in hits}))[:200]
                    self.found.append({"ats": r["ats"], "slug": r["slug"], "from": CREDIT, "why": why})

    def save(self) -> None:
        """Keep what was found so far. A preview changes nothing."""
        if self.dry:
            return
        with self.lock:
            status, new = dict(self.status), self.found[self.added :]
        if new:  # first, or a stop between the two would leave a found company marked as checked
            add_companies(new)
            self.added += len(new)
        save_state("registry_status.json", status)


def main() -> None:
    """One search, unless another is going on, or a run, which reads the same sites and comes first."""
    setup_logging()
    parser = ui.parser(
        __doc__.split("\n\n")[0], [f"{files.program()} discover --dry-run", f"{files.program()} discover"]
    )
    parser.add_argument("--dry-run", action="store_true", help="report what would be added, change nothing")
    dry = parser.parse_args().dry_run
    if run_going():
        sys.exit("A run is going on, and it reads the same job boards. Look for new companies when it has ended.")
    if (work := work_marks.start_work_soon("discover")) is None:
        sys.exit("Another search for new companies is going on. Wait until it has ended.")
    try:
        search(dry)
    finally:
        work_marks.end_work(work)


def search(dry: bool) -> None:
    """Look through the registry for TIME_LIMIT seconds, and add the companies with a role for you."""
    cfg, t0 = config(), time.time()
    log.info("looking for new companies; this stops itself after %d minutes", TIME_LIMIT // 60)
    pace.unhurried(pace.discover_gap())
    have = {(c["ats"], c["slug"].lower()) for c in load_companies()}
    status = load_state("registry_status.json", {})
    now = time.time()

    def fresh_down(r: Row) -> bool:
        """Whether a board was down within the last RETRY_DOWN_DAYS, so it's skipped today."""
        s = status.get(name_of(r))
        return bool(s) and s["s"] == "down" and now - s["t"] < RETRY_DOWN_DAYS * 86400

    every = [r for r in cached_registry() if (r["ats"], r["slug"].lower()) not in have]
    enough = had_enough() & set(map(place, every))
    rows = [r for r in every if not fresh_down(r) and place(r) not in enough]
    if enough:
        log.warning(
            "%s asked the last run for fewer requests, so the job boards there wait for the next search",
            ui.joined(sorted(enough)),
        )
    # Never-checked boards first, then those checked longest ago, so a sweep cut short by the
    # time limit picks up where it stopped tomorrow instead of rechecking the same boards.
    rows.sort(key=lambda r: (status.get(name_of(r)) or {"t": 0})["t"])
    log.info(
        "%d registry job boards not in companies.json; checking %d (skipping %d that gave no answer this week) (%.0fs)",
        len(every),
        len(rows),
        sum(map(fresh_down, every)),
        time.time() - t0,
    )
    sweep = Sweep(cfg, status, t0 + TIME_LIMIT, dry)
    sweep.run(rows)
    asked, found = sweep.asked.total(), sweep.found
    if left := len(rows) - asked:
        log.info("%d job boards were not asked, and come first in the next search", left)
    log.info(
        "checked %d of %d, %d gave no answer, %d have a matching role (%.0fs)",
        asked,
        len(rows),
        sweep.asked["down"] + sweep.asked["busy"],
        len(found),
        time.time() - t0,
    )
    if dry:  # a preview changes nothing, or the next run would think discovery had already run today
        for f in found:  # what would be added is the preview's result: one board a line, on stdout
            ui.out(f"{f['ats']}\t{f['slug']}\t{f['why']}")
        return
    if sweep.cut:  # the run that cut it off looks again at its end, as this one was no whole search
        return
    save_state("discover_last.json", {"date": time.strftime("%Y-%m-%d"), "checked": len(rows), "kept": found})
    if found:
        log.info(
            "your companies.json now has %d of the %d job boards",
            len(load_state("companies.json", [])),
            len(load_companies()),
        )


def cli() -> None:
    """main(), then exit at once: don't wait for any board still hanging past the time limit."""
    main()
    web.save_robots()  # os._exit skips what a process does at its end
    ui.let_go()
    os._exit(0)


if __name__ == "__main__":
    cli()
