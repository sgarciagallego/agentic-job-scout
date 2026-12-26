#!/usr/bin/env python3
"""Find adverts, review those your rules keep, and add the good ones to your board.

Once the run is over, discovery looks for new companies for the next one, when it's due
(every `discover_every_days`). It comes last, so a site that has had enough of it still gave you today's adverts.

Usage:
  ./rolecrawl run                 full run, as the timer does
  ./rolecrawl run --no-discover   skip discovery this time
  ./rolecrawl run --discover      run discovery afterwards even if it isn't due
  ./rolecrawl run --dry-run       everything except discovery, writing notes and remembering listings
  ./rolecrawl run --no-review     stop after the rules and show what would be reviewed, without discovery
  ./rolecrawl run --from FILE     reuse listings saved by an earlier run instead of collecting
  ./rolecrawl run --limit N       review at most N listings
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import logging
import socket
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from . import (
    ai,
    binned,
    changes,
    direct,
    evidence_file,
    export,
    files,
    layout,
    llm,
    names,
    places,
    research,
    roles,
    schedule,
    ui,
    web,
)
from . import notify as alerts
from .changes import set_aside
from .collect import collect, network_fault
from .files import DISK_FULL, disk_full
from .gate import gate
from .job_boards import slug_ok
from .job_feeds import JOB_FEEDS
from .listings import Job, key
from .liveness import check as check_live
from .liveness import tracked_boards
from .log_lines import setup_logging
from .pay import pay
from .publish import (
    declined_twice,
    known_roles,
    missed_in_words,
    note_name,
    nothing_through,
    notify,
    publish,
    review_failure,
    write_run_note,
)
from .review import KEPT, Kept, review
from .saved_files import (
    LISTINGS,
    LOGS,
    REVIEWS,
    DamagedError,
    StateBusyError,
    load_state,
    locked,
    read_reviews,
    save_state,
    saved,
    today,
    update_state,
)
from .settings import ConfigError
from .settings_file import Config, config, keeps_settings
from .sites import never_read
from .status import correct_lists, tell_hung_run, tell_mistaken_lists, trouble, write_status
from .work_marks import ALREADY_GOING, HUNG_AFTER, end_work, start_work_soon

log = logging.getLogger(__name__)

NETWORK_WAIT_SECONDS = 600
NETWORK_PROBE = ("boards-api.greenhouse.io", 443)
ALL_FAILED_FROM = 3  # this many failed reviews, and none that worked, is a fault to report rather than bad luck
DECLINED = "declined: "  # comes before an advert's address in seen.json once the AI has declined it
OF_THEIR_OWN_FROM = 10  # so is this many when the adverts may be the cause: they share what is sent with each
FIT_RANK = {"High": 3, "Medium": 2, "Low": 1}
DISCOVER_TIMEOUT = 60 * 60  # discovery stops itself at 40 minutes; this is the backstop
SEARCH_SAVES_IN = 15  # seconds a search that Ctrl+C stopped gets to save what it found


def source_health(health: dict[str, dict[str, Any]], next_run: datetime | None = None) -> dict[str, Any]:
    """Compare today's per-source counts with the last run, and say what broke.

    `busy` has each job board whose site asked to be left alone, and until when, if that is after the next run.
    """
    if not health:
        return {}
    prev = load_state("source_health.json", {})
    boards = {n: h for n, h in health.items() if n.split(":")[0] not in JOB_FEEDS}
    feeds_down = sorted(n for n, h in health.items() if n.split(":")[0] in JOB_FEEDS and not h["ok"])
    went_empty = sorted(
        n
        for n, h in health.items()
        if h["count"] == 0 and h["ok"] and prev.get(n, {}).get("count", 0) > 0  # one not read is named for that
    )
    down = sorted(n for n, h in boards.items() if not h["ok"])
    unread: dict[str, dict[str, int]] = {}  # for each platform, how many job boards were not read for each reason
    for n in down:
        reasons = unread.setdefault(n.split(":")[0], {})
        why = boards[n].get("why", "")
        reasons[why] = reasons.get(why, 0) + 1
    save_state("source_health.json", health)
    by_kind: dict[str, list[int]] = {}
    for n, h in health.items():
        counts = by_kind.setdefault(n.split(":")[0], [0, 0, 0])  # sources, listings, down
        counts[0] += 1
        counts[1] += h["count"]
        counts[2] += not h["ok"]
    return {
        "by_kind": by_kind,
        "went_empty": went_empty,
        "down": down,
        "unread": unread,
        "busy": {
            n: until if next_run and (until := boards[n].get("until", 0.0)) > next_run.timestamp() else 0.0
            for n in down
            if boards[n].get("why") == web.Refusal.BUSY
        },
        "feeds_down": feeds_down,
        "boards": len(boards),
    }


def prune(days: int) -> list[str]:
    """Delete daily listings and discards files older than `days`.

    After their run, only `why` and `migrate` read them. The AI's verdicts (*_reviewed.json) and the logs are
    kept, because calibration reads every verdict.
    """
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    gone = []
    for pattern in ("*_listings.json", "*_discards.jsonl"):
        for f in LISTINGS.glob(pattern):
            if f.name[:4].isdigit() and f.name[:10] < cutoff:
                f.unlink()
                gone.append(f.name)
    return gone


def reachable(at: tuple[str, int] = NETWORK_PROBE) -> bool:
    """Whether a job board answers now, or whatever else is at this address and port."""
    try:
        socket.create_connection(at, timeout=5).close()
        return True
    except OSError:
        return False


def wait_for_network(limit: float = NETWORK_WAIT_SECONDS) -> bool:
    """Wait up to `limit` seconds for a job board to answer.

    After the PC wakes from sleep the timer fires before Wi-Fi is back; without this, every
    source would be recorded as down.
    """
    end = time.time() + limit
    while not reachable():
        if time.time() > end:
            return False
        time.sleep(10)
    return True


def no_connection_to_wait_for() -> bool:
    """Whether this machine has no network but loopback, so no connection can come up (a sandbox, say).

    Wi-Fi that hasn't connected yet still has its interface, so a timer run after a wake still waits.
    """
    try:
        names = [name for _, name in socket.if_nameindex()]
    except OSError:
        return False  # can't tell: wait, as before
    return all(name.startswith("lo") for name in names)


def attended() -> bool:
    """Whether a person started this at a terminal, and so is watching what it prints.

    Judged by stderr alone, where every message goes: stdin may be a file, as with --from -.
    """
    return ui.watched(sys.stderr)


def network_problem(patient: bool) -> str:
    """Why the run can't collect, or "" once a job board answers.

    Only a `patient` run, one nobody is watching, waits: a timer can fire after a wake before
    the Wi-Fi is back. A run you started, or a preview, stops at once and says so.
    """
    if reachable():
        return ""
    host = NETWORK_PROBE[0]
    fix = "Check your network connection, then run again. Nothing was changed."
    told = "No internet connection. The next run catches up once it is back."
    if not patient:
        return names.Reason(f"No network: {host} gave no answer. {fix}", told)
    if no_connection_to_wait_for():
        why = f"No network: {host} gave no answer, and this computer has no network connection to wait for. {fix}"
        return names.Reason(why, told)
    log.info("waiting up to %d minutes for the network: %s gives no answer yet", NETWORK_WAIT_SECONDS // 60, host)
    if wait_for_network():
        return ""
    return names.Reason(f"No network after {NETWORK_WAIT_SECONDS // 60} minutes: {host} gave no answer. {fix}", told)


def watchlist_boards(cfg: Config) -> list[dict[str, str]]:
    """Boards for the companies in config "watchlist", checked every run whatever they use.

    One on a site never read is left out: settings.corrections names it.
    """
    out = []
    for w in cfg.get("watchlist", []):
        url = w.get("careers_url", "")
        if never_read(url):
            continue
        entry = direct.ats_of(url)
        # A board's slug that its ATS could never have is read as the careers page it is, never as a board.
        out.append(entry if entry and slug_ok(entry) else {"ats": "careers", "slug": url, "name": w.get("name", "")})
    return out


def discovery_due(cfg: Config) -> bool:
    """Whether discovery's last run is `discover_every_days` or more days ago (0 means never)."""
    every = cfg["discover_every_days"]
    if not every:
        return False
    last = load_state("discover_last.json", {}).get("date")
    return not last or (date.today() - date.fromisoformat(last)).days >= every


def discover() -> None:
    """Run discover.py to the end, logging to discover.log in LOGS.

    It runs as its own process because it stops itself abruptly at its time limit. A failed
    or slow discovery costs nothing but the companies it would have found.
    """
    log.info("looking for new companies for the next run, for up to 40 minutes (%s)", LOGS / "discover.log")
    discover_cmd, env = files.command("discover")
    env.pop("ROLECRAWL_QUIET", None)  # discover.log is a record: -q on this run never thins it
    with (
        (LOGS / "discover.log").open("a", encoding="utf-8") as out,
        subprocess.Popen(discover_cmd, env=env, stdout=out, stderr=subprocess.STDOUT) as search,
    ):
        try:
            if code := search.wait(DISCOVER_TIMEOUT):  # a failed search is logged, and never fails the run
                log.warning("the search for new companies stopped with exit code %d", code)
        except subprocess.TimeoutExpired:
            log.warning("the search for new companies ran past %d minutes and was stopped", DISCOVER_TIMEOUT // 60)
            search.kill()
        except KeyboardInterrupt:  # the search got it too, and saves what it found before it ends
            with contextlib.suppress(subprocess.TimeoutExpired):
                search.wait(SEARCH_SAVES_IN)
            search.kill()
            raise


def look_for_companies(args: argparse.Namespace, began: float) -> None:
    """Look for new companies, when that's due or asked for, once the run is over and has said what it found.

    Never before it: a search asks thousands of job boards, and a site that has had enough of it would refuse the
    boards you read every day. A preview (--dry-run, --no-review) or a run on saved adverts never looks. `began` is
    when the run did, by time.monotonic. Nothing that goes wrong here makes a run that ended well a failed one.
    """
    if args.dry_run or args.no_review or args.source or args.no_discover:
        return
    try:
        if not args.discover and not discovery_due(config()):
            return
        if time.monotonic() - began + DISCOVER_TIMEOUT > HUNG_AFTER:  # it would be stopped partway, as a run that hangs
            log.warning("the run took so long that the search for new companies waits for the next one")
            return
        if attended():
            ui.hint("The run is over. Ctrl+C stops the search for new companies, and keeps what it has found.")
        files.make_dir(LOGS)
        discover()
    except KeyboardInterrupt:
        ui.say("Stopped looking for new companies.")
    except (OSError, ValueError, SystemExit) as e:  # a full disk, a damaged file, settings changed meanwhile
        why = e.strerror if isinstance(e, OSError) and e.strerror else e
        log.warning("could not look for new companies: %s", why)


ADVERT_FIELDS = ("src", "co", "title", "loc", "date", "url", "pay", "employment", "text")  # what the gate reads


def saved_adverts(source: str) -> list[Job]:
    """The adverts in the file `source`, or on stdin for "-", or a stop that says what is wrong with them."""
    what = "What came on stdin" if source == "-" else source
    fix = f"Give a file rolecrawl saved in {ui.short(LISTINGS)}. Nothing was changed."
    try:
        if source == "-":  # from stdin, as clig.dev asks of a file option
            ui.say_paste("the adverts, as JSON")
            text = sys.stdin.read()
        else:
            text = Path(source).read_text(encoding="utf-8")
        adverts = json.loads(text)
    except OSError as e:
        sys.exit(f"{what} cannot be read: {e.strerror or e}. {fix}")
    except ValueError as e:  # not JSON, or not UTF-8
        sys.exit(f"{what} is not JSON: {e}. {fix}")
    if not isinstance(adverts, list):
        sys.exit(f"{what} is not a list of adverts. {fix}")
    for n, advert in enumerate(adverts, 1):
        fields = advert if isinstance(advert, dict) else {}
        if missing := [name for name in ADVERT_FIELDS if not isinstance(fields.get(name), str)]:
            sys.exit(f"{what} is not a list of adverts: number {n} has no {', '.join(missing)}. {fix}")
    return adverts


def collect_listings(cfg: Config, source: str | None) -> tuple[list[Job], dict[str, dict[str, Any]]]:
    """Today's listings and per-source health, or the listings saved in `source`."""
    if source:
        return saved_adverts(source), {}
    log.info("reading today's job boards and feeds")  # before the slow part, so the run never looks stuck
    jobs, health = collect(tracked_boards(cfg) + watchlist_boards(cfg))
    if why := network_fault(jobs, health):
        sys.exit(names.Reason(f"{why} Nothing was changed.", names.short(why)))
    if not jobs:
        why = names.Reason(
            "No advert came in, though every job board and feed answered. Nothing was changed. Try again later.",
            "No job board had an advert, which is unusual. The next run tries again.",
        )
        sys.exit(why)
    files.write_text(LISTINGS / f"{today()}_listings.json", json.dumps(jobs, ensure_ascii=False))
    return jobs, health


def save_verdicts(batch: list[Job]) -> None:
    """Add this run's verdicts to today's file; a same-day rerun replaces only what it redid.

    A run's verdict and one for the same advert added by hand (`by_hand`) are kept apart, so neither
    replaces the other: calibration reads both.
    """
    out = REVIEWS / f"{today()}_reviewed.json"
    redone = {(j["url"], bool(j.get("by_hand"))) for j in batch}
    with locked():  # from reading the day's file to writing it, so verdicts another process added stay
        kept = [j for j in read_reviews(out) if (j.get("url"), bool(j.get("by_hand"))) not in redone]
        files.write_whole(out, json.dumps(kept + batch, ensure_ascii=False, indent=1))


def publish_each(to_add: list[Job], unwritten: list[Job], cfg: Config) -> list[Path]:
    """Write each role to the tracker, and the Index notes written. One that cannot be written goes in `unwritten`.

    On Windows its path can be too long while long paths are off (files.PathTooLong), and any system can refuse a
    name or a folder. The rest are still written, and that advert is not remembered, so the next run tries it again.
    A full disk or a vault that has gone raises its error instead, as it would refuse them all: this role and those
    after it are unwritten too.
    """
    added: list[Path] = []
    waiting = list(to_add)
    try:
        roles.board_can_be_written(cfg)  # the reviews took a while, and a vault that has gone since would be made anew
        while waiting:
            j = waiting[0]
            try:
                if index := publish(j, cfg):
                    added.append(index)
            except files.PathTooLong as e:
                log.error("%s", e.code)
                leave_for_next(j, unwritten)
            except OSError as e:
                if disk_full(e) or isinstance(e, roles.VaultAwayError):
                    raise
                log.error(
                    "could not write the role %s, %s: %s. The next run tries it again.", j["co"], j["title"], e.strerror
                )
                leave_for_next(j, unwritten)
            waiting.pop(0)
    except OSError:
        for j in waiting:
            leave_for_next(j, unwritten)
        raise
    return added


def leave_for_next(job: Job, unwritten: list[Job]) -> None:
    """Keep a role that could not be written out of the adverts remembered, so the next run reviews it again."""
    job["verdict"]["decision"] = "error"
    unwritten.append(job)


NO_NOTE = "This run has no note."


def no_run_note(added: int) -> str:
    """What came of a run whose vault went after its last role was written."""
    came = f"after {added} role{'' if added == 1 else 's'} went on your board" if added else "and it had no role to add"
    return f"the note of this run could not be written, {came}"


def roles_kept_back(n: int) -> str:
    """What came of a vault that went away during a run which had `n` roles left to write."""
    if not n:
        return "this run could not write its note"
    was, them = ("role was", "it") if n == 1 else ("roles were", "them")
    return f"{n} {was} not added, and the next run reviews {them} again"


def decision(job: Job) -> str | None:
    """Claude's decision on a reviewed listing: include, exclude or error."""
    found = job["verdict"].get("decision")
    return None if found is None else str(found)


def log_without_reasons(jobs: list[Job], closed: bool) -> None:
    """Log reviews that failed, or roles research found closed to where you live: what happened and where to look.

    Never the reason itself. It can name the country you live in, or quote what the AI was sent. A failed review says
    why in one of publish.review_failure's fixed phrases, and its own error is in the day's file.
    """
    verdicts = ui.short(REVIEWS / f"{today()}_reviewed.json")
    for j in jobs:
        if closed:
            log.info("left out after research: %s, %s: closed to where you live (%s)", j["co"], j["title"], verdicts)
        else:
            log.error("%s, %s could not be reviewed: %s", j["co"], j["title"], review_failure(j).why)
    if closed or not jobs:
        return
    if again := sum(not set_aside(j) for j in jobs):
        them = "it" if again == 1 else "them"
        log.info("the next run tries %s again; the error for each is in %s", them, verdicts)


def count_declined(failed: list[Job], seen: set[str]) -> None:
    """Count in how many runs the AI has declined each of these adverts: set_aside is true from the second.

    One refusal can be chance. A second one is a rule of the AI's maker, and asking every day would only use up calls.
    """
    for j in failed:
        if j["verdict"].get("fault") == ai.Fault.REFUSED.name:
            j["times_declined"] = 2 if f"{DECLINED}{j['url']}" in seen else 1


def none_reviewed(failed: list[Job], cfg: Config) -> str:
    """What a run says when every one of its reviews failed: why, what happens to the adverts, and what to do.

    "" when that is no sign of a fault: fewer than ALL_FAILED_FROM, not counting those the advert itself may have caused.
    One the AI declines, or cannot finish, fails every day while the AI works. OF_THEIR_OWN_FROM or more are counted
    whatever the reason, as the evidence, the settings and the prompt go with every advert, and can be the cause.
    """
    every = Counter(review_failure(j) for j in failed)
    reasons = Counter({failure: n for failure, n in every.items() if not failure.its_own})
    if reasons.total() < ALL_FAILED_FROM:
        if len(failed) < OF_THEIR_OWN_FROM:
            return ""
        reasons = every
    (why, fix, _), times = reasons.most_common(1)[0]
    used = llm.chosen(cfg, "review").provider
    if not fix and used.program:
        fix = f"Run `{used.program}` where rolecrawl runs, to see whether it answers."
    elif not fix and used.status_page:
        fix = f"{used.status_page} says whether the AI has a fault."
    because = f": {why}" if times == len(failed) else f", {times} of them because {why}"
    none = f"None of the {len(failed)} adverts could be reviewed{because}."
    return names.Reason(
        f"{none} No role was added, and the next run tries them again. {fix.format(program=files.program())}",
        f"{none}{' Status.md says what to check.' if fix else ''} The next run tries again.",
    )


class AlreadyRunning(SystemExit):
    """A stop because another run is going on. It sends an alert only when that one has gone on for too long."""


@keeps_settings
def main() -> None:
    """A run, with any stop reported where you'll see it.

    A stop nobody is watching, as when a timer, cron or the watcher started the run, goes to Status.md,
    notify_url and heartbeat_url. One at a terminal (attended) is only shown there, and so is a preview's
    (--dry-run, --no-review), which is never reported.
    """
    args = options()  # read by the parser, so every way to type an option counts: -n, -nq, --dry
    preview, began = args.dry_run or args.no_review, time.monotonic()
    try:
        run(args)
    except AlreadyRunning as e:
        if not preview:
            report_other_run(str(e))
        raise
    except SystemExit as e:
        if isinstance(e.code, str) and not preview:
            report_stop(getattr(e, "summary", e.code))  # a settings error's summary leaves out your values
        if isinstance(e, AIStopped) and not attended():  # a person who waits is told of the stop at once instead
            look_for_companies(args, began)
        raise
    except DamagedError as e:
        if not preview:
            report_stop(names.Reason(str(e), e.summary))
        raise
    except StateBusyError as e:
        if not preview:
            told = "Another part of rolecrawl was busy for too long. The next run tries again."
            report_stop(names.Reason(str(e), told))
        raise
    except Exception as e:
        if not preview:
            unexpected = names.Reason(
                f"something unexpected went wrong. The log has the details: {ui.short(LOGS / 'pipeline.log')}",
                "Something unexpected went wrong. The end of pipeline.log says what.",
            )
            report_stop(DISK_FULL if disk_full(e) else unexpected)
        raise
    look_for_companies(args, began)


def report_other_run(why: str) -> None:
    """Say in the log and Status.md that an unattended run stopped for another one, which reports for the day."""
    if attended():
        return
    log.warning("%s", why)
    try:
        cfg, when = config(), datetime.now().strftime("%Y-%m-%d %H:%M")
        if not tell_hung_run(cfg, when):
            write_status(cfg, when, problem=why.splitlines()[0])
        if alerts.wanted(cfg, names.PROBLEMS):
            alerts.leave_word()  # another run is going, which is no failure of this one
    except (Exception, SystemExit):
        log.exception("could not write in the status note that the run stopped")


def tell_of_stop(cfg: Config, why: str) -> None:
    """The alert for a run that stopped. Once the desktop has shown it, systemd need not say it again."""
    if alerts.send(cfg, names.ALERT + names.RUN_STOPPED, why):
        alerts.leave_word()


STATUS_SAYS = "Something has to be put right first. Status.md says what."


def report_stop(why: str) -> None:
    """Say that a run stopped and why, every way that's set up. Never raises: the stop itself is what matters.

    An alert has the short form of the reason (names.Reason). A stop that has none is a check before work, which can
    quote a path, so the alert sends you to Status.md, which has the reason in full.

    A run you started at a terminal has already told you on screen, so only an unattended one
    (the timer, the watcher, cron) writes Status.md and sends alerts. Each is tried whatever became of the others,
    and Status.md comes last: on a full disk it cannot be written, and the alerts can still be sent.
    """
    if attended():
        return
    try:
        cfg = config()
    except ConfigError as e:  # the settings themselves are wrong: name them, never the values they quote
        log.error("could not report that the run stopped: %s", e.summary)
        return
    except SystemExit as e:  # no settings, or a mistake in their TOML: one line, as the command itself says it
        log.error("could not report that the run stopped: %s", e.code)
        return
    except Exception:
        log.exception("could not report that the run stopped")
        return
    when, first = datetime.now().strftime("%Y-%m-%d %H:%M"), why.splitlines()[0]
    ways: dict[str, Callable[[], object]] = {
        "an alert": lambda: tell_of_stop(cfg, names.short(why, STATUS_SAYS)),
        "the heartbeat": lambda: alerts.heartbeat(cfg, ok=False, detail=why),
        "Status.md": lambda: write_status(cfg, when, problem=first),
    }
    each_way(ways)


def each_way(ways: dict[str, Callable[[], object]]) -> None:
    """Report a stop, each way that there is. One that fails is logged, and the next is tried all the same."""
    for way, tell in ways.items():
        try:
            tell()
        except (Exception, SystemExit):
            log.exception("could not report the stop through %s", way)


def cannot_start(mistakes: dict[str, str]) -> None:
    """Say, as a stop is said, that no run starts until these lists of your own are right. cli.run ends the command."""
    args = options()  # first, as --help is answered and a wrong option named whatever your lists hold
    if args.dry_run or args.no_review or attended():
        return
    setup_logging(LOGS / "pipeline.log")
    if not (cfg := trouble()[0]):
        return
    when, until = datetime.now().strftime("%Y-%m-%d %H:%M"), "No run starts until then."
    each_way(
        {
            "an alert": lambda: tell_mistaken_lists(cfg, mistakes, until, by_run=True),
            "the heartbeat": lambda: alerts.heartbeat(cfg, ok=False, detail=correct_lists(mistakes, until)),
            "Status.md": lambda: write_status(cfg, when, problem=" ".join(mistakes.values())),
        }
    )


def run(args: argparse.Namespace) -> None:
    setup_logging(LOGS / "pipeline.log")
    if args.no_review:  # it pays for nothing, so it holds up no run
        whole_run(args)
        return
    if (work := start_work_soon("run")) is None:  # both would review the same adverts, and pay for them
        raise AlreadyRunning(f"{ALREADY_GOING}, so this one stopped. Try again when it has ended.")
    try:
        whole_run(args)
    finally:
        end_work(work)


class AIStopped(SystemExit):
    """A stop because the AI could not go on. A run nobody watches still looks for new companies after it."""


def whole_run(args: argparse.Namespace) -> None:
    """Every step of a run, in order."""
    cfg, t0 = config(), time.time()
    make_ready(cfg, args)
    jobs, health = collect_listings(cfg, args.source)
    # Again, as collecting takes minutes: with no role to compare with, the reviews are paid for and nothing is added
    so = "no advert was reviewed and no role was added"
    roles.stop_without_vault(cfg, preview=args.dry_run or args.no_review, so=so)
    seen = set(load_state("seen.json", []))
    fingerprints = changes.load()
    loaded = copy.deepcopy(fingerprints)  # changes.save stores only what this run changes
    edited = changes.flag_edited(jobs, seen, fingerprints)  # reviewed adverts that changed go back to Claude
    discards: list[dict[str, Any]] = []
    passed, dropped = gate(jobs, cfg, seen, known_roles(cfg), discards)
    files.write_text(
        LISTINGS / f"{today()}_discards.jsonl", "\n".join(json.dumps(d, ensure_ascii=False) for d in discards)
    )
    batch = passed[: args.limit or cfg["max_reviews_per_run"]]
    # Board listings: swap in the employer's own posting where there is one, or its text alone (job_feeds.KEEPS_LINK).
    board_only = direct.resolve(batch) if not (args.source or args.dry_run or args.no_review) else []
    log.info(
        "collected %s adverts, %s passed the rules (%s edited since they were reviewed), %s %s (%.0fs)",
        f"{len(jobs):,}",
        f"{len(passed):,}",
        len(edited),
        "would review" if args.no_review else "reviewing",
        len(batch),
        time.time() - t0,
    )

    if args.no_review:
        show_would_review(batch)
        return

    asked = len(batch)
    kept = Kept(None if args.dry_run else saved(KEPT))  # a preview remembers nothing
    with reviews_counted_if_stopped(batch, kept):
        batch, stopped = review_and_pay(batch, jobs, cfg, kept)
    to_add, borderline, left_out, failed = sort_verdicts(batch, cfg)
    none = none_reviewed(failed, cfg) if len(failed) == len(batch) else ""
    # With none reviewed, what goes with every advert can be the cause, and not these. A preview remembers nothing.
    if len(failed) < len(batch) and not args.dry_run:
        count_declined(failed, seen)
    log_without_reasons(failed, closed=False)
    if args.dry_run:
        log.info("dry run: nothing written")
        if stopped or none:
            raise AIStopped(none or stopped_partway(batch, asked, 0, stopped))
        return

    with reviews_counted_if_stopped(batch, kept):
        to_add, unresearched = research_new_roles(to_add, left_out, cfg)
    unwritten: list[Job] = []
    try:
        added = publish_each(to_add, unwritten, cfg)
    except OSError as e:  # the disk is full, or the vault has gone since the run began
        with suppress(OSError, StateBusyError):  # the state folder can be on that disk
            # What is written, or needs no note, is remembered, so it is not paid for again.
            remember_reviewed(batch, fingerprints)
            changes.save(fingerprints, loaded)
        if isinstance(e, roles.VaultAwayError):
            then = names.ONCE_FIXED if unwritten else NO_NOTE
            raise roles.VaultAwayStop(e, roles_kept_back(len(unwritten)), then) from e
        raise
    remember_reviewed(batch, fingerprints)
    kept.end(unwritten=bool(unwritten))
    changed = changes.mark_tracked(cfg, jobs, fingerprints) if not args.source else []
    changes.save(fingerprints, loaded)
    stats = {
        "collected": len(jobs),
        "gated": len(passed),
        "reviewed": len(batch) - len(failed),
        "failed": failed,
        "unwritten": unwritten,
        "unresearched": unresearched,
        "dropped": dropped,
        "health": source_health(health, schedule.next_slot(cfg, datetime.now())),
        "discards": discards,
        "adverts": jobs,
        "live": check_live(cfg, jobs, health) if health else (0, []),
        "edited": [j for j in batch if j.get("edited") and decision(j) != "error"],
        "changed": changed,
        "board_only": [j for j in board_only if j in to_add],
        # Only measured when direct.resolve ran (not on --from or --dry-run runs).
        "coverage": direct.coverage(batch) if not args.source else None,
        "none_reviewed": none,
        "board_only_history": load_state("board_only.json", {}) if not args.source else {},
    }
    if stopped:
        stats["left_for_next"] = asked - len(batch)
    finish(cfg, stats, added, left_out, borderline, t0, stopped and stopped_partway(batch, asked, len(added), stopped))


def finish(
    cfg: Config,
    stats: dict[str, Any],
    added: list[Path],
    left_out: list[Job],
    borderline: list[Job],
    t0: float,
    partway: str,
) -> None:
    """Report the run, then stop with the reason when no advert could be reviewed, or only some (`partway`)."""
    none = stats.get("none_reviewed", "")
    try:
        report_run(cfg, stats, added, left_out, borderline, t0)
    except roles.VaultAwayError as e:
        if none or partway:
            log.error("%s", none or partway)
        roles_are = "1 new role is" if len(added) == 1 else f"{len(added)} new roles are"
        then = f"{roles_are} in {names.SHORTLISTED}, and this run has no note." if added else NO_NOTE
        raise roles.VaultAwayStop(e, no_run_note(len(added)), then) from e
    if none:
        raise AIStopped(none)
    if partway:
        # Here, as report_stop says nothing of a run at a terminal, and Status.md would show this one as whole
        write_status(cfg, datetime.now().strftime("%Y-%m-%d %H:%M"), problem=partway.splitlines()[0])
        raise AIStopped(partway)


def make_ready(cfg: Config, args: argparse.Namespace) -> None:
    """Stop for what would make this run's work useless, before it costs anything."""
    roles.stop_without_vault(cfg, preview=args.dry_run or args.no_review)
    for folder in (LISTINGS, REVIEWS, LOGS):
        files.make_dir(folder)
    stop_for_flat_notes(cfg)
    if not args.no_review:
        evidence_file.stop_for_unfilled_evidence(cfg, then=names.ONCE_FIXED)
        llm.stop_if_signed_out(cfg, "review")
    if not args.source:
        stop_without_network(preview=args.dry_run or args.no_review)


def at_least_one(typed: str) -> int:
    """--limit's number. 0 or less is refused: as a slice, it would review more adverts than you asked for."""
    if not typed.isdecimal() or int(typed) < 1:
        raise argparse.ArgumentTypeError(f"{typed} is not a whole number of 1 or more")
    return int(typed)


def options() -> argparse.Namespace:
    """The run's options from the command line."""
    ap = ui.parser(
        __doc__.splitlines()[0],
        [
            f"{files.program()} run",
            f"{files.program()} run --no-discover --limit 10",
            f"{files.program()} run --no-review          # what the AI would review, without asking it",
        ],
    )
    ap.add_argument(
        "--dry-run", action="store_true", help="look for no new companies, write no notes and remember no adverts"
    )
    ap.add_argument("--no-review", action="store_true", help="stop after your rules, without looking for new companies")
    ap.add_argument("--from", dest="source", metavar="FILE", help="adverts saved by an earlier run; - reads stdin")
    ap.add_argument("--limit", type=at_least_one, help="review at most this many adverts, 1 or more")
    ap.add_argument("--discover", action="store_true", help="look for new companies afterwards, even if not due")
    ap.add_argument("--no-discover", action="store_true", help="skip looking for new companies this time")
    args = ap.parse_args()
    if args.discover and args.no_discover:
        ap.error("--discover and --no-discover ask for opposite things: give one of them")
    return args


def stop_for_flat_notes(cfg: Config) -> None:
    """Stop while role notes use the older one-file layout."""
    if flat := roles.flat_notes(cfg):
        # Unmoved notes are invisible to the pipeline, so a run would add every one of those roles again.
        why = names.Reason(
            f"{len(flat)} role notes in {cfg['roles_dir']} use the older one-file layout. Move them into "
            f"folders first: {files.program()} migrate (to preview), then add --apply. Nothing was changed.",
            f"{len(flat)} role note{'s use' if len(flat) != 1 else ' uses'} the older layout. "
            f"Run {files.program()} migrate to see the move, then add --apply.",
        )
        sys.exit(why)


def stop_without_network(preview: bool) -> None:
    """Stop when no job board answers. A run that nobody is watching waits for the network first."""
    if why := network_problem(patient=not (attended() or preview)):
        sys.exit(why)


def show_would_review(batch: list[Job]) -> None:
    """The listings Claude would review, best match first, for a run with --no-review."""
    if not batch:
        ui.say("No advert passed the rules today, so there's nothing to review.")
        return
    ui.say(f"The AI would review these {len(batch)}, best match first:")
    ui.out(f"  {'Match':>5}  {'Company':24} {'Role':52} {'Days open':>9}  Skills you lack")  # the result: stdout
    for j in batch:
        age = "" if j["age"] is None else str(j["age"])
        ui.out(f"  {j['score']:>5}  {j['co'][:24]:24} {j['title'][:52]:52} {age:>9}  {', '.join(j['off_stack'])}")
    ui.hint("Match counts your boost_keywords in the advert. Run without --no-review to have the AI review them.")


@contextmanager
def reviews_counted_if_stopped(batch: list[Job], kept: Kept) -> Iterator[None]:
    """On Ctrl+C, say how many reviews are finished, and whether they are `kept` for the next run."""
    try:
        yield
    except KeyboardInterrupt:
        if done := sum(bool(j.get("verdict")) and decision(j) != "error" for j in batch):
            were, them = ("review is", "that advert") if done == 1 else ("reviews are", "those adverts")
            if kept.unsaved:
                ui.warn("Not every finished review could be saved. The next run asks the AI about those adverts again.")
            elif kept.path:
                ui.say(f"{done} finished {were} kept, so the next run does not ask the AI about {them} again.")
            else:
                ui.warn(f"{done} finished {were} not kept, as a preview keeps nothing.")
        raise


def review_and_pay(batch: list[Job], jobs: list[Job], cfg: Config, kept: Kept) -> tuple[list[Job], str]:
    """Have Claude review the batch, then find the pay for each listing it includes.

    Returns the listings reviewed, and why Claude went out of reach partway, or "". Those left are not remembered as
    seen, so the next run reviews them. The run stops here when Claude reviewed none.
    """
    stopped = ""
    try:
        review(batch, cfg, kept=kept)
    except llm.UnavailableError as e:
        batch = [j for j in batch if j.get("verdict")]
        if not any(decision(j) != "error" for j in batch):
            told = f"{names.short(e.why)} {e.next_run()}".strip()
            raise AIStopped(names.Reason(f"Stopped before any role was added: {e}", told)) from None
        stopped = names.Reason(str(e), f"{names.short(e.why)} {e.next_run(partway=True)}".strip())
    if kept.again:
        log.info("%s of them rated already, by a run that was stopped, so the AI was not asked again", kept.again)
    for j in batch:
        if decision(j) == "include":
            j["pay_info"] = pay(j, jobs, cfg)
    return batch, stopped


def stopped_partway(batch: list[Job], asked: int, added: int, why: str) -> str:
    """What a run says when Claude went out of reach after some of its adverts were reviewed."""
    done = sum(decision(j) != "error" for j in batch)
    reviewed = f"{done} of {asked} adverts {'was' if done == 1 else 'were'} reviewed"
    return names.Reason(
        f"Stopped partway: {reviewed}, and {added} role{'s' if added != 1 else ''} added. The next run reviews the "
        f"rest. {why[:1].upper()}{why[1:]}",
        f"{reviewed}. {names.short(why)}",
    )


def sort_verdicts(batch: list[Job], cfg: Config) -> tuple[list[Job], list[Job], list[Job], list[Job]]:
    """Save the verdicts and log them; the roles to add, the borderline ones, those left out and the failed reviews."""
    floor = FIT_RANK[cfg["tracker_min_fit"]]
    included = [j for j in batch if decision(j) == "include"]
    to_add = [j for j in included if FIT_RANK.get(j["verdict"].get("skills_fit"), 0) >= floor]
    borderline = [j for j in included if j not in to_add]
    left_out = [j for j in batch if decision(j) == "exclude"]
    failed = [j for j in batch if decision(j) == "error"]
    save_verdicts(batch)
    for j in to_add:
        p = j["pay_info"]
        log.info(
            "include %-6s %s, %s: %s (%s)",
            j["verdict"]["skills_fit"],
            j["co"],
            j["title"],
            " to ".join(str(n) for n in (p["pay_min"], p["pay_max"]) if n)
            if p["pay_max"]
            else p["pay_advertised"] or "no pay given",
            p["pay_basis"],
        )
    return to_add, borderline, left_out, failed


def research_new_roles(to_add: list[Job], left_out: list[Job], cfg: Config) -> tuple[list[Job], list[str]]:
    """Research the roles that have no note yet: the roles still to add, and why some were not researched.

    Those that are closed to you move to `left_out`.
    """
    # Light research first, so each new note is written once with its research in it.
    new = [j for j in to_add if not (cfg["roles_dir"] / note_name(j) / f"{roles.INDEX}.md").exists()]
    problems = research.research_jobs(new, cfg)
    for problem in problems:
        log.warning("%s", problem)
    # Research can find what the advert left out: the employer doesn't hire where you live.
    if closed := research.closed_to_home(new, places.country(cfg)["name"]):
        log_without_reasons(closed, closed=True)
        to_add = [j for j in to_add if j not in closed]
        left_out += closed
        save_verdicts(closed)
    return to_add, problems


def remember_reviewed(batch: list[Job], fingerprints: dict[str, Any]) -> None:
    """Add the batch to the listings seen, and to the fingerprints of reviewed adverts. Not errors, so they're retried."""
    done = [j for j in batch if decision(j) != "error"]
    see(done, {f"{DECLINED}{j['url']}" for j in batch if j.get("times_declined")})
    changes.remember(done, fingerprints)


def remember_set_aside(failed: list[Job]) -> None:
    """Ask no more about the adverts the AI declined twice. Only once the run note, which alone names them, is written."""
    if aside := [j for j in failed if set_aside(j)]:
        see(aside, set())
        fingerprints: dict[str, dict[str, str]] = {}
        changes.remember(aside, fingerprints)
        changes.save(fingerprints, {})
        verdicts = ui.short(REVIEWS / f"{today()}_reviewed.json")
        log.info("%s The run note has the link, and %s the error", declined_twice(len(aside)), verdicts)


def see(jobs: list[Job], more: set[str]) -> None:
    """Add these listings to seen.json, each by its address and by company and title, and `more` beside them.

    Merged with the file as it is now, not as the run read it before reviewing: another process may have added to it.
    """
    names_of = {v for j in jobs for v in (j["url"], key(j), j.get("employer_page")) if v} | more
    update_state("seen.json", lambda now: sorted(set(now) | names_of), [])


def keep_csv_copy(cfg: Config) -> None:
    """Rewrite tracker_csv_file, when it is set, from every role in the vault (decision 0014).

    The file is only a copy, so a refused or failed write logs one warning and the run carries on.
    """
    if not cfg.get("tracker_csv_file"):
        return
    path = Path(cfg["tracker_csv_file"])
    try:
        done = export.export(cfg, path)
    except (export.ExportError, OSError, RuntimeError, ValueError) as e:  # a copy only: never stop the run
        log.warning("could not write the CSV copy to %s: %s", path, e)
        return
    for folder in done.skipped:
        log.warning("left %s out of the CSV copy at %s: its Index note could not be read", folder, path)


def report_run(
    cfg: Config, stats: dict[str, Any], added: list[Any], left_out: list[Job], borderline: list[Job], t0: float
) -> None:
    """Write the run note and the status, tidy up old files and the bin, and send the alerts."""
    write_run_note(cfg, stats, added, left_out, borderline, started=datetime.fromtimestamp(t0))
    remember_set_aside(stats["failed"])
    layout.refresh_documents(cfg)  # each role's Application note lists the files saved since
    keep_csv_copy(cfg)
    prune(cfg["keep_run_files_days"])
    binned.empty(cfg)
    if stats.get("none_reviewed"):  # it ends as a stop: report_stop tells you, and nothing says that no role is new
        return
    notify(cfg, added, stats, watched=attended())
    when = datetime.now().strftime("%Y-%m-%d %H:%M")
    write_status(
        cfg,
        when,
        len(added),
        failed=len(stats["failed"]),
        unresearched=[*missed_in_words(stats["health"]), *stats["unresearched"]],
        rules=nothing_through(cfg, stats),
    )
    if "left_for_next" not in stats:  # a run that stopped partway is reported as a stop, by report_stop
        alerts.heartbeat(cfg, ok=True)
    where = f": now in {names.SHORTLISTED} on your board" if added else ""
    log.info("added %d role%s in %.0fs%s", len(added), "" if len(added) == 1 else "s", time.time() - t0, where)


if __name__ == "__main__":
    main()
