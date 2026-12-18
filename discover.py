#!/usr/bin/env python3
"""Daily: find companies worth checking in full, from the career-ops employer registry.

The registry (github.com/career-ops-hq/career-ops, folder employers/) lists tens of
thousands of company job boards on the ATS types this pipeline reads. Every day this script
checks each board not yet in companies.json, titles and locations only, and adds any board
with a role the gate's title and location rules would keep. The daily run (an hour later)
then polls those boards in full. Boards that didn't answer are skipped for a week, and the
registry itself is downloaded again once a week.

  ./discover.py              sweep the registry (stops after 40 minutes; the rest wait a day)
  ./discover.py --dry-run    sweep, but don't change companies.json

Data credit, as the licences require: employer registry by career-ops contributors,
CC BY 4.0 (https://github.com/career-ops-hq/career-ops/tree/main/employers). Some rows
come from lists it credits in employers/THIRD_PARTY_NOTICES.md: ATS Company Directory by
LastRound AI (CC BY 4.0), ATS Career Page URLs by Latmay (CC BY 4.0), and kalil0321/
ats-scrapers (MIT). Only board addresses are used.
"""

import argparse
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from collect import SourceDownError, board, workday_search
from common import HERE, config, get_json, load_state, save_state, setup_logging

RETRY_DOWN_DAYS = 7  # a board that didn't answer is tried again after this
REFRESH_REGISTRY_DAYS = 7
TIME_LIMIT = 40 * 60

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
log = logging.getLogger("discover")


def registry():
    """Shallow, sparse download of just the boards we can read."""
    tmp = Path(tempfile.mkdtemp(prefix="career-ops-registry-"))

    def run(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp, check=True, capture_output=True)

    run("clone", "--depth", "1", "--filter=blob:none", "--sparse", REPO, ".")
    run("sparse-checkout", "set", *[f"employers/boards/{t}" for t in TYPES])
    rows = []
    for f in (tmp / "employers/boards").rglob("*.ndjson"):
        for line in f.read_text().splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("ats") in TYPES and r.get("board"):
                rows.append({"ats": r["ats"], "slug": r["board"], "name": r.get("name", "")})
    subprocess.run(["rm", "-rf", str(tmp)], check=False)
    return rows


def cached_registry():
    """The registry rows, downloaded again when the copy in state/ is a week old."""
    reg = load_state("registry.json", {})
    if not reg or time.time() - reg.get("fetched", 0) > REFRESH_REGISTRY_DAYS * 86400:
        reg = {"fetched": time.time(), "rows": registry()}
        save_state("registry.json", reg)
    return reg["rows"]


def light(entry):
    """Titles and locations only. Greenhouse without content keeps each call small."""
    if entry["ats"] == "workday":
        try:
            return [
                {"title": j.get("title", ""), "loc": j.get("locationsText", "")}
                for j in workday_search(entry["slug"], ("frontend", "front end", "react"))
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
    except Exception:
        return None


def main() -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="report what would be added, change nothing")
    dry = parser.parse_args().dry_run
    cfg, t0 = config(), time.time()
    inc, exc = re.compile(cfg["title_include"], re.I), re.compile(cfg["title_exclude"], re.I)
    fe, exc_fe = re.compile(cfg["frontend_title"], re.I), re.compile(cfg["title_exclude_frontend"], re.I)
    loc_ok = re.compile(
        r"\b(uk|united kingdom|london|england|scotland|wales|europe|emea|remote|anywhere|worldwide|global)\b", re.I
    )

    def keeps(j):
        t = j["title"]
        return inc.search(t) and not (exc_fe if fe.search(t) else exc).search(t) and loc_ok.search(j.get("loc") or "")

    companies = json.loads((HERE / "companies.json").read_text())
    have = {(c["ats"], c["slug"].lower()) for c in companies}
    status = load_state("registry_status.json", {})
    now = time.time()

    def fresh_down(r: dict) -> bool:
        """Whether a board was down within the last RETRY_DOWN_DAYS, so it's skipped today."""
        s = status.get(f"{r['ats']}:{r['slug'].lower()}")
        return bool(s) and s["s"] == "down" and now - s["t"] < RETRY_DOWN_DAYS * 86400

    every = [r for r in cached_registry() if (r["ats"], r["slug"].lower()) not in have]
    rows = [r for r in every if not fresh_down(r)]
    # Never-checked boards first, then those checked longest ago, so a sweep cut short by the
    # time limit picks up where it stopped tomorrow instead of rechecking the same boards.
    rows.sort(key=lambda r: (status.get(f"{r['ats']}:{r['slug'].lower()}") or {"t": 0})["t"])
    log.info(
        f"{len(every)} registry boards not in companies.json; checking {len(rows)} "
        f"(skipping {len(every) - len(rows)} that didn't answer this week) ({time.time() - t0:.0f}s)"
    )

    def check(r):
        jobs = light(r)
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
                log.info(f"  {done}/{len(rows)} checked, {len(found)} kept ({time.time() - t0:.0f}s)")
    except TimeoutError:
        log.info(f"  stopped at the time limit after {done} boards; the rest are checked tomorrow")
    ex.shutdown(wait=False, cancel_futures=True)
    log.info(
        f"checked {done} of {len(rows)}, {down} didn't answer, {len(found)} have a matching role ({time.time() - t0:.0f}s)"
    )
    save_state("registry_status.json", status)
    save_state("discover_last.json", {"date": time.strftime("%Y-%m-%d"), "checked": len(rows), "kept": found})
    if not dry and found:
        (HERE / "companies.json").write_text(json.dumps(companies + found, indent=0))
        log.info(f"companies.json now has {len(companies) + len(found)} boards")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)  # don't wait for any board still hanging past the time limit
