#!/usr/bin/env python3
"""Find companies worth checking in full, from the career-ops employer registry.

The registry (github.com/career-ops-hq/career-ops, folder employers/) lists tens of
thousands of company job boards on the ATS types this pipeline reads. This script checks
each board not yet in either companies list (the shipped one and yours), titles and locations only, and adds any board with a
role the gate's title and location rules would keep. run.py starts it before collecting,
every `discover_every_days`, and then polls those boards in full. Boards that didn't answer are skipped for a week, and the
registry itself is downloaded again once a week.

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
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from . import files, ui
from .collect import SourceDownError, board, title_ok, workday_search
from .common import (
    Config,
    add_companies,
    config,
    get_json,
    load_companies,
    load_state,
    save_state,
    setup_logging,
    slug_ok,
)
from .gate import Rules

RETRY_DOWN_DAYS = 7  # a board that didn't answer is tried again after this
REFRESH_REGISTRY_DAYS = 7
TIME_LIMIT = 40 * 60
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
    from .init import hint  # init imports most modules, so only when needed

    missing = (
        "Finding new companies needs git, which is missing or cannot start where rolecrawl runs. "
        f"{files.cmd_only('git')}"
        f"Install it ({hint('git')}) and try again."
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
                f"Could not download the employer registry with git: it took more than {GIT_SECONDS // 60} minutes. "
                "Check the internet connection and try again; your companies are unchanged."
            )
        except subprocess.CalledProcessError as e:
            said = (e.stderr or b"").decode(errors="replace").strip().splitlines()[-1:] or ["no reason given"]
            sys.exit(
                f"Could not download the employer registry with git ({said[0]}). "
                "Check the internet connection and try again; your companies are unchanged."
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
    return rows


def cached_registry() -> list[dict[str, str]]:
    """The registry rows, downloaded again when the saved copy is a week old."""
    reg = load_state("registry.json", {})
    if not reg or time.time() - reg.get("fetched", 0) > REFRESH_REGISTRY_DAYS * 86400:
        reg = {"fetched": time.time(), "rows": registry()}
        save_state("registry.json", reg)
    rows: list[dict[str, str]] = reg["rows"]
    return rows


def light(entry: dict[str, str], cfg: Config) -> list[dict[str, Any]] | None:
    """Titles and locations only, or None when the board gives no answer. Greenhouse without content keeps each call small.

    A row saved by an older version is checked again here, before its slug becomes an address.
    """
    if not slug_ok(entry):
        return None
    if entry["ats"] == "workday":
        try:
            return [
                {"title": j.get("title", ""), "loc": j.get("locationsText", "")}
                for j in workday_search(entry["slug"], tuple(cfg["search_terms"][:4]))
            ]
        except (SourceDownError, ValueError):
            return None
    if entry["ats"] == "greenhouse":
        d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{entry['slug']}/jobs")
        if d is None:
            return None
        return [{"title": j["title"], "loc": (j.get("location") or {}).get("name", "")} for j in d.get("jobs", [])]
    try:
        return board(entry)
    except Exception:  # noqa: BLE001 - any failure means the board didn't answer; it's retried in a week
        return None


def main() -> None:
    setup_logging()
    parser = ui.parser(
        __doc__.split("\n\n")[0], [f"{files.program()} discover --dry-run", f"{files.program()} discover"]
    )
    parser.add_argument("--dry-run", action="store_true", help="report what would be added, change nothing")
    dry = parser.parse_args().dry_run
    cfg, t0 = config(), time.time()
    log.info("looking for new companies; this stops itself after %d minutes", TIME_LIMIT // 60)
    loc_ok = Rules(cfg).location_ok  # the same places the gate accepts, your own locations_ok included

    def keeps(j: dict[str, Any]) -> bool:
        return title_ok(j["title"]) and bool(loc_ok.search(j.get("loc") or ""))

    have = {(c["ats"], c["slug"].lower()) for c in load_companies()}
    status = load_state("registry_status.json", {})
    now = time.time()

    def fresh_down(r: dict[str, Any]) -> bool:
        """Whether a board was down within the last RETRY_DOWN_DAYS, so it's skipped today."""
        s = status.get(f"{r['ats']}:{r['slug'].lower()}")
        return bool(s) and s["s"] == "down" and now - s["t"] < RETRY_DOWN_DAYS * 86400

    every = [r for r in cached_registry() if (r["ats"], r["slug"].lower()) not in have]
    rows = [r for r in every if not fresh_down(r)]
    # Never-checked boards first, then those checked longest ago, so a sweep cut short by the
    # time limit picks up where it stopped tomorrow instead of rechecking the same boards.
    rows.sort(key=lambda r: (status.get(f"{r['ats']}:{r['slug'].lower()}") or {"t": 0})["t"])
    log.info(
        "%d registry job boards not in companies.json; checking %d (skipping %d that gave no answer this week) (%.0fs)",
        len(every),
        len(rows),
        len(every) - len(rows),
        time.time() - t0,
    )

    def check(r: dict[str, str]) -> tuple[dict[str, str], list[dict[str, Any]] | None, list[dict[str, Any]]]:
        jobs = light(r, cfg)
        return r, jobs, [j for j in jobs or [] if keeps(j)]

    found, down, done = [], 0, 0
    deadline = t0 + TIME_LIMIT  # stop at the limit and keep what was found
    ex = ThreadPoolExecutor(16)  # modest concurrency: these are shared public APIs
    futures = [ex.submit(check, r) for r in rows]
    try:
        for fut in as_completed(futures, timeout=max(1, deadline - time.time())):
            r, jobs, hits = fut.result()
            done += 1
            down += jobs is None
            status[f"{r['ats']}:{r['slug'].lower()}"] = {"s": "down" if jobs is None else "ok", "t": time.time()}
            if hits:
                found.append(
                    {
                        "ats": r["ats"],
                        "slug": r["slug"],
                        "from": CREDIT,
                        "why": "; ".join(sorted({h["title"] for h in hits}))[:200],
                    }
                )
            if done % 2000 == 0:
                log.info("  %d/%d checked, %d kept (%.0fs)", done, len(rows), len(found), time.time() - t0)
    except TimeoutError:
        log.info("  stopped at the time limit after %d job boards; the rest are checked next time", done)
    ex.shutdown(wait=False, cancel_futures=True)
    log.info(
        "checked %d of %d, %d gave no answer, %d have a matching role (%.0fs)",
        done,
        len(rows),
        down,
        len(found),
        time.time() - t0,
    )
    if dry:  # a preview changes nothing, or the next run would think discovery had already run today
        for f in found:  # what would be added is the preview's result: one board a line, on stdout
            ui.out(f"{f['ats']}\t{f['slug']}\t{f['why']}")
        return
    save_state("registry_status.json", status)
    save_state("discover_last.json", {"date": time.strftime("%Y-%m-%d"), "checked": len(rows), "kept": found})
    if found:
        add_companies(found)
        log.info(
            "your companies.json now has %d of the %d job boards",
            len(load_state("companies.json", [])),
            len(load_companies()),
        )


def cli() -> None:
    """main(), then exit at once: don't wait for any board still hanging past the time limit."""
    main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    cli()
