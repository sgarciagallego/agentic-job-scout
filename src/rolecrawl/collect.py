"""Stage 1, collect: pull listings from job boards and feeds into one list.

Every listing comes out in the same shape:
  {src, co, title, loc, date, url, pay, employment, text}

Sources are public APIs and feeds. The sites in sites.NEVER_READ, such as LinkedIn and Indeed,
are left out on purpose: their terms ban automated collection.

`ats.py` reads the company job boards, `job_feeds.py` the feeds, and `one_advert.py` one advert that you give it.
"""

from __future__ import annotations

import contextlib
import logging
import math
import sys
import time
import urllib.parse as up
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from . import (
    ats,
    files,
    job_feeds,
    names,
    pace,
    sources,
    ui,
    wanted_jobs,
    web,
    work_marks,
)
from .connections import got_through
from .job_boards import load_companies, readable
from .listings import Job
from .log_lines import setup_logging
from .saved_files import load_state, save_state
from .web import Refusal

log = logging.getLogger("rolecrawl.collect")
PROGRESS_EVERY = 15  # seconds between progress lines while reading
Task = tuple[Callable[[Any], list[Job]], Any]
READING = "read"  # the mark of a program that is reading the job boards (work_marks.start_work)


def collect(extra: Iterable[dict[str, str]] = (), feeds: bool = True) -> tuple[list[Job], dict[str, dict[str, Any]]]:
    """Every listing from the company boards, feeds and search sites, and each source's health.

    `feeds` is off for the `collect` command: a feed allows only a few readings a day, and they are kept for the runs.
    A search for new companies gives way to it, also when it is not for a run (discover.py).
    """
    work = work_marks.start_work_soon(READING)  # None beside another reading, whose mark does for both
    try:
        return read_sources(extra, feeds)
    finally:
        if work is not None:
            work_marks.end_work(work)


def read_sources(extra: Iterable[dict[str, str]], feeds: bool) -> tuple[list[Job], dict[str, dict[str, Any]]]:
    """What `collect` gives."""
    wanted_jobs.load()
    companies = load_companies()
    have = {(c["ats"], c["slug"].lower()) for c in companies}
    companies += [c for c in extra if (c["ats"], c["slug"].lower()) not in have]
    tasks: list[Task] = [(ats.board, c) for c in companies]
    last_read = load_state("feeds.json", {}) if feeds else {}
    with_feeds = feeds and job_feeds.feeds_due()
    if with_feeds:
        # Job feeds publish how often they may be read (data/hosts.toml), so a second run the same day leaves them out.
        tasks += [(lambda a: job_feeds.himalayas(*a), (q, p)) for q in wanted_jobs.QUERIES for p in (1, 2, 3)]
        tasks += [(job_feeds.jobicy, t) for t in ("", *wanted_jobs.QUERIES[:5])]
        tasks += [
            (job_feeds.remotive, None),
            (job_feeds.remoteok, None),
            (job_feeds.arbeitnow, None),
            (job_feeds.hn_hiring, None),
        ]
        tasks += [(job_feeds.wwr, feed) for feed in job_feeds.WWR_FEEDS]
        tasks += [(job_feeds.workable_search, q) for q in wanted_jobs.QUERIES[:7]]

    def name(t: Task) -> str:
        a = t[1]
        if isinstance(a, dict):
            return f"{a['ats']}:{a['slug']}"
        return f"{t[0].__name__ if hasattr(t[0], '__name__') and t[0].__name__ != '<lambda>' else 'himalayas'}:{a}"

    unreached: set[str] = set()  # each source whose site no connection was made to
    refused_by: dict[str, set[str]] = {}  # the hosts that could have refused, for each source that failed

    def run(t: Task) -> Read:
        sent, ok, why = begin_source(), True, ""
        try:
            out = t[0](t[1])
        except sources.SourceDownError as e:
            out, ok, why = e.jobs, False, str(e.why)  # the pages read before it stopped are kept
            if e.why == Refusal.ODD:
                log.warning("could not read %s: its answer was in a form rolecrawl does not know", name(t))
            refused_by[name(t)] = pace.refused_by() | {up.urlsplit(str(e)).netloc.lower()}
            if not got_through(str(e)):
                unreached.add(name(t))
        except Exception:  # noqa: BLE001 - one bad source never stops the run
            if not isinstance(t[1], dict) or readable(t[1]):  # ats.board has said why another was not asked
                log.warning("could not read %s: its answer was in a form rolecrawl does not know", name(t))
            out, ok = [], False
        whole = [j for j in out if j["url"] and j["title"]]
        unasked = why == Refusal.BUSY and web.requests_sent() == sent  # as its site rests since before
        found = {"count": len(out), "ok": ok} | ({"why": why} if why else {}) | ({"asked": False} if unasked else {})
        if pace.had_no_turn():
            found["cut"] = True  # by the end of the second try (ask_again)
        if left_out := sources.unread.count + len(out) - len(whole):
            log.warning(
                "left out %d advert%s from %s: the title, the link or another part was missing or in an odd form",
                left_out,
                "s" if left_out != 1 else "",
                name(t),
            )
            # With nothing readable, the source is as good as down. liveness.check never closes a role for one left out.
            found |= {"ok": ok and bool(whole), "left_out": left_out, "usable": len(whole)}
        return (
            name(t),
            whole,
            found | ({"until": rest} if (rest := pace.rests_until(refused_by.get(name(t), ()))) else {}),
        )

    # What the last run could not read goes first, so a site that stops answering partway never leaves out the same ones
    last = load_state("source_health.json", {})
    tasks.sort(key=lambda t: last.get(name(t), {}).get("why") not in web.FOR_NOW)
    results = {n: (n, out, found) for n, out, found in read_all([tasks], run)}
    boards = [t for t in tasks if isinstance(t[1], dict)]
    if again := to_ask_again(boards, {n: found for n, (_, _, found) in results.items()}, name):
        results |= ask_again(again, results, run, set().union(*(refused_by[name(t)] for t in again)))
    health = {n: found for n, _, found in results.values()}
    if with_feeds and unreached.issuperset(n for n in health if n.split(":")[0] in job_feeds.JOB_FEEDS):
        save_state("feeds.json", last_read)  # no feed was asked, so the run after this one reads them
    return job_feeds.each_once([j for _, out, _ in results.values() for j in out]), health


def begin_source() -> int:
    """Forget what an earlier source left on this thread. How many requests it has sent, to tell whether this one asks."""
    sources.unread.count = 0
    pace.refused_by()
    pace.had_no_turn()
    return web.requests_sent()


Read = tuple[str, list[Job], dict[str, Any]]  # a source's name, its adverts, and its health


def read_all(
    lanes: list[list[Task]], run: Callable[[Task], Read], threads: int = 24, ends: float = math.inf
) -> list[Read]:
    """What each source gave, many read at once, with a line now and then to say how far it is.

    Each lane has `threads` of its own, so none waits for another. A source whose turn comes after `ends`, by
    time.monotonic, is not asked, and is left out of the answer.
    """
    results: list[Read] = []
    shown, total = time.monotonic(), sum(map(len, lanes))

    def in_time(t: Task) -> Read | None:
        return run(t) if time.monotonic() < ends else None

    with contextlib.ExitStack() as stack:
        pools = [stack.enter_context(ThreadPoolExecutor(threads)) for _ in lanes]
        for done in as_completed([ex.submit(in_time, t) for ex, lane in zip(pools, lanes, strict=True) for t in lane]):
            if (read := done.result()) is None:
                continue
            results.append(read)
            if time.monotonic() - shown >= PROGRESS_EVERY:  # a long silence reads as a hang (clig.dev)
                shown = time.monotonic()
                log.info("read %s of %s job boards and feeds", f"{len(results):,}", f"{total:,}")
    return results


SECOND_TRY_SECONDS = 1200  # nothing is asked in a second try after this, so a run never waits long for a few


def to_ask_again(boards: list[Task], health: dict[str, dict[str, Any]], name: Callable[[Task], str]) -> list[Task]:
    """The company job boards to ask a second time, once the sites that refused have had their rest.

    A site can be busy for a minute, or answer too late. Without a second try, that costs a day of its adverts. A job
    board that is gone, or that robots.txt closes, is not asked again, and nor is a feed, which sets how often it may
    be read. With most of them unread the network is the likely cause, and the run stops for that (network_fault).
    """
    again = [t for t in boards if health[name(t)].get("why") in web.FOR_NOW]
    down, asked = sources_down(health, network=True)
    return again if down <= MAX_SOURCES_DOWN * asked else []


def ask_again(
    again: list[Task], first: dict[str, Read], run: Callable[[Task], Read], refused_by: set[str]
) -> dict[str, Read]:
    """What these job boards give the second time, once the hosts that refused have had their rest."""
    rest = pace.rest_left(refused_by)
    wait = f" in {math.ceil(rest / 60)} minutes, as some sites asked for fewer requests" if rest else ""
    log.info("asking %s job board%s again%s", f"{len(again):,}", "s" if len(again) != 1 else "", wait)
    time.sleep(rest)
    lanes: dict[str, list[Task]] = {}  # one for each platform, so a slow one never uses up the time of the others
    for t in again:
        lanes.setdefault(t[1]["ats"], []).append(t)
    second = {}
    with web.second_try(SECOND_TRY_SECONDS) as ends:
        for n, out, found in read_all(list(lanes.values()), run, threads=6, ends=ends):
            cut = found.pop("cut", False) or time.monotonic() >= ends
            if not found["ok"]:  # what either try gave
                if first[n][2].get("asked", True):
                    found.pop("asked", None)
                read = {j["url"] for j in out}
                out.extend(j for j in first[n][1] if j["url"] not in read)
                found["count"] = len(out)
                if "usable" in found:
                    found["usable"] = len(out)
                if cut:  # by our own limit, so the first reason is the site's
                    found["why"] = first[n][2]["why"]
            second[n] = n, out, found
    answered = sum(found.get("why") not in web.FOR_NOW for _, _, found in second.values())
    log.info("read %s of those %s on the second try", f"{answered:,}", f"{len(again):,}")
    return second


REACHED = {Refusal.BUSY, Refusal.REFUSED}  # the site itself said so: this computer's network is not at fault
MAX_SOURCES_DOWN = 0.8  # above this share, assume our network failed rather than the boards


def source_of(name: str) -> str:
    """The one source that a name in a run's health is for: a job feed has a name for each search."""
    kind = name.split(":")[0]
    return kind if kind in job_feeds.JOB_FEEDS else name


def sources_down(health: dict[str, dict[str, Any]], network: bool = False) -> tuple[int, int]:
    """How many sources gave no answer at all, and how many there are.

    With `network`, only what says something of this computer's own: a site that answered "wait" or "no" was reached,
    and one that rests since before was not asked.

    A job feed is one source however many searches it was asked: with a short company list, one feed's
    searches outnumber the rest, and that feed being down would look like a lost network.
    """
    answered: dict[str, bool] = {}
    for name, h in health.items():
        source = source_of(name)
        reached = network and h.get("why") in REACHED
        if reached and not h.get("asked", True):
            continue
        answered[source] = answered.get(source, False) or bool(h.get("ok")) or reached
    return sum(not ok for ok in answered.values()), len(answered)


def network_fault(jobs: list[Job], health: dict[str, dict[str, Any]]) -> str:
    """What to say when so few sources answered that this computer's network is the likely cause, or ""."""
    down, asked = sources_down(health, network=True)
    reached = jobs or any(h.get("why") in REACHED and h.get("asked", True) for h in health.values())
    if not down or (reached and down <= MAX_SOURCES_DOWN * asked):
        return ""
    came = f"Only {len(jobs):,} advert{'s' if len(jobs) != 1 else ''} came in" if jobs else "No advert came in"
    boards = (
        "job boards and feeds" if any(name.split(":")[0] in job_feeds.JOB_FEEDS for name in health) else "job boards"
    )
    none = f"{down:,} of {asked:,} {boards} gave no answer. Check your internet connection"
    return names.Reason(f"{came}: {none}, then run this again.", f"{none}. The next run tries again.")


def none_came_in(health: dict[str, dict[str, Any]]) -> names.Reason:
    """What to say when no advert came in, and the network is not the cause (network_fault)."""
    refused, resting = (
        {source_of(name) for name, h in health.items() if h.get("why") == why}
        for why in (Refusal.REFUSED, Refusal.BUSY)
    )
    silent, _ = sources_down(health, network=True)
    if not (refused or resting or silent):
        return names.Reason(
            "No advert came in, though the job boards and feeds were reached. Nothing was changed. Try again later.",
            "No job board gave an advert, which is unusual. The next run tries again.",
        )
    did = {"refused to answer": len(refused), "gave no answer": silent, "asked rolecrawl to wait": len(resting)}
    (what, n), *more = [(what, n) for what, n in did.items() if n]
    of = f"{n:,} of {len(set(map(source_of, health))):,} job boards and feeds {what}"
    asked = ui.joined([of, *(f"{n:,} {what}" for what, n in more)])
    until = max((h.get("until", 0.0) for h in health.values() if h.get("why") == Refusal.BUSY), default=0.0)
    by = f", the longest until {pace.in_words(until)}" if until else ""
    return names.Reason(
        f"No advert came in: {asked}{by}. Nothing was changed. Run this again {'then' if until else 'later'}.",
        f"{asked}. The next run tries again.",
    )


def main() -> None:
    ui.parser(
        "Download today's adverts from every job board, and count them. Nothing is reviewed or saved. "
        "The job feeds are left for the runs, as a feed allows only a few readings a day.",
        [f"{files.program()} collect"],
    ).parse_args()
    wanted_jobs.load()  # a mistake in config.toml stops it before anything is printed
    setup_logging()
    ui.say("Reading every job board. This takes a few minutes.")
    ui.say("The job feeds are not read: a feed allows only a few readings a day, and they are kept for the runs.")
    jobs, health = collect(feeds=False)
    if why := network_fault(jobs, health):
        sys.exit(why)
    down, _ = sources_down(health)
    with ui.result():  # the count is what was asked for: stdout
        ui.ok(
            f"{len(jobs):,} adverts",
            f"{down} source{'s' if down != 1 else ''} down" if down else "every source answered",
        )


if __name__ == "__main__":
    main()
