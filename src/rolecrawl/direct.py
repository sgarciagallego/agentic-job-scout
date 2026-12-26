"""Point roles found on job boards at the employer's own posting.

The employer's own page has the original advert, and shows whether it is still open. So for each
job feed's listing that passes the gate, look for it on the employer's job board (its applicant
tracking system, ATS):

1. If the board's link is already the employer's ATS, keep it and remember that board.
2. Otherwise look for the company's board on the ATS types `ats.board` reads, by
   guessing slugs from the company name, and swap in the matching posting if one exists.
   A feed in `job_feeds.KEEPS_LINK` keeps its own link as the one to apply with: only the
   posting's text and facts are used, and its address is kept as `employer_page`.
3. A board is added to companies.json only when it holds the same role, so the company's
   later roles come direct and a wrong guess (another company with the same slug) isn't.
4. A role with no direct posting keeps the board link and is marked `board_only`.

Failed lookups are cached for a week in direct_misses.json, so the same company
isn't probed every day. One that a site left out, as it asked for fewer requests, is not.

To show what the pipeline can't see, a board-only company is also checked against hiring
platforms the pipeline can't read yet (UNREAD), and every board-only company is kept in
board_only.json with the days it was seen. The run note reports both, with a
coverage figure from `coverage`.
"""

from __future__ import annotations

import logging
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any

from . import listings
from .ats import board
from .connections import NO_REDIRECT_OPENER
from .job_boards import add_companies, board_of
from .job_feeds import KEEPS_LINK
from .listings import Job, key
from .pace import note_refusal, refused_by
from .saved_files import load_state, save_state
from .sites import is_web, without_own_port
from .web import allowed, at_rest, user_agent, wait_turn

log = logging.getLogger(__name__)

# Sources that are job boards or feeds, not an employer's own board.
BOARD_SOURCES = {"himalayas", "jobicy", "remotive", "wwr", "remoteok", "arbeitnow", "hn", "workable-search"}
PROBE_ATS = ("ashby", "greenhouse", "lever", "workable", "recruitee", "teamtailor", "personio", "pinpoint", "hibob")
MISS_DAYS = 7
HISTORY_DAYS = 30

# Hiring platforms the pipeline can't read yet, with a page that answers 200 only when the
# company has an account there (checked against real and made-up companies). Platforms that
# answer the same either way (BambooHR, Homerun, Factorial) or block scripts (Rippling)
# can't be detected like this, so they're left out.
UNREAD = {
    "Join": "https://join.com/companies/{slug}",
    "Jobvite": "https://jobs.jobvite.com/{slug}/jobs",
}


def status(url: str, timeout: float = 15) -> int | None:
    """The HTTP status of a URL without following redirects, or None if it can't be reached.

    Paced and checked against robots.txt as web.get is, and connecting only to public addresses. It opens
    through NO_REDIRECT_OPENER only to see redirects: here a redirect means "no such company".
    """
    url = without_own_port(url)
    if not is_web(url):
        return None
    if not allowed(url):
        at_rest(url)  # so that all_asked knows of it
        return None
    if not wait_turn(url):
        return None
    for attempt in (1, 2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": user_agent()})  # noqa: S310 - is_web
            with NO_REDIRECT_OPENER.open(req, timeout=timeout) as r:
                code: int = r.status
                return code
        except urllib.error.HTTPError as e:
            if note_refusal(url, e) and attempt == 1 and wait_turn(url):  # too many requests: wait as asked, once
                continue
            return e.code
        except Exception:  # noqa: BLE001 - unreachable for any reason means "can't tell"
            return None
    return None


def unread_platform(company: str) -> str | None:
    """'Join: https://join.com/companies/acme' if the company seems to post on a platform we can't read."""
    slugs = slug_guesses(company)[:2]  # the full name only: a first word alone matches other companies
    for name, template in UNREAD.items():
        for slug in slugs:
            url = template.format(slug=slug)
            if status(url) == 200:
                return f"{name}: {url}"
    return None


def ats_of(url: str) -> dict[str, Any] | None:
    """The {ats, slug} board an advert URL belongs to, or None if it isn't a known ATS."""
    return board_of(url)


def slug_guesses(company: str) -> list[str]:
    """Likely board slugs for a company name: acmehealthcare, acme-health-care, acme for "Acme Health Care"."""
    words = re.findall(r"[a-z0-9]+", (company or "").lower())
    words = [w for w in words if w not in {"ltd", "limited", "inc", "llc", "plc", "gmbh", "the"}]
    if not words:
        return []
    guesses = ["".join(words), "-".join(words), words[0]]
    return list(dict.fromkeys(g for g in guesses if len(g) > 2))


def same_role(a: Job, b: Job) -> bool:
    """Whether two listings are the same role at the same company, by normalised title."""
    ta, tb = key(a).split("|", 1)[1], key(b).split("|", 1)[1]
    return bool(ta) and (ta == tb or ta in tb or tb in ta)


def find_direct(j: Job) -> tuple[Job | None, dict[str, Any] | None]:
    """The employer's own posting of a board listing, and the board it's on."""
    for slug in slug_guesses(j["co"]):
        for ats in PROBE_ATS:
            entry = {"ats": ats, "slug": slug}
            try:
                jobs = board(entry)
            except Exception:  # noqa: BLE001, S112 - a guessed slug that doesn't exist is the normal case
                continue
            if not jobs:
                continue
            # Only trust a guessed slug if the same role is on it: "acme" may be another Acme.
            if match := next((d for d in jobs if same_role(j, d)), None):
                return match, entry
    return None, None


def all_asked[T, R](look_up: Callable[[T], R]) -> Callable[[T], tuple[R, bool]]:
    """`look_up`, which then also says whether it asked every site: one that is left alone may have had the answer."""

    def looked_up(one: T) -> tuple[R, bool]:
        refused_by()  # what the company before this one left there
        return look_up(one), not refused_by()

    return looked_up


def resolve(jobs: list[Job], workers: int = 8) -> list[Job]:
    """Swap board listings for the employer's posting where there is one, in place (its text alone for KEEPS_LINK).

    Returns the listings that are still board-only. Boards found along the way are added
    to companies.json.
    """
    misses: dict[str, str] = load_state("direct_misses.json", {})
    cutoff = (date.today() - timedelta(days=MISS_DAYS)).isoformat()
    misses = {k: v for k, v in misses.items() if v >= cutoff}
    found_boards: list[dict[str, Any]] = []
    todo = []
    for j in jobs:
        if j["src"] not in BOARD_SOURCES:
            continue
        if entry := ats_of(j["url"]):
            j["via"], j["via_url"], j["direct"] = j["src"], j["url"], True
            found_boards.append(entry)
        elif j["co"].lower() in misses:
            j["board_only"] = True
        else:
            todo.append(j)

    with ThreadPoolExecutor(workers) as ex:
        results = list(ex.map(all_asked(find_direct), todo))
    for j, ((match, entry), asked) in zip(todo, results, strict=True):
        if entry:
            found_boards.append(entry)
        if match and entry:
            log.info("direct posting for %s, %s: %s", j["co"], j["title"], match["url"])
            facts = {k: match[k] or j[k] for k in ("loc", "pay", "employment", "text", "date")}
            facts |= {k: match[k] for k in ("closes",) if match.get(k)}
            if match["text"]:  # the lines of the feed's text are not those of the employer's
                facts["shape"] = match.get("shape", "")
            facts["links"] = list(dict.fromkeys([*j.get("links", []), *match.get("links", [])]))
            via = {"via": j["src"], "via_url": j["url"], "direct": True}
            keeps = j["src"] in KEEPS_LINK or not match["url"]
            # Of the copy that the next run finds at the link that stays: with a part of the other one, it would look
            # edited
            kept = j if keeps else match
            facts |= {"fingerprint": listings.fingerprint(kept), "fingerprint_before": kept.get("fingerprint_before")}
            if j["src"] in KEEPS_LINK:
                j.update(facts, **via, employer_page=match["url"], text_from=entry["ats"])
            else:
                j.update(facts, **via, url=match["url"] or j["url"], src=entry["ats"])
        else:
            j["board_only"] = True
            if asked:
                misses[j["co"].lower()] = date.today().isoformat()
    save_state("direct_misses.json", misses)
    add_boards(found_boards)
    only = [j for j in jobs if j.get("board_only")]
    remember_board_only(only, workers)
    return only


def remember_board_only(jobs: list[Job], workers: int = 8) -> dict[str, Any]:
    """Record board-only companies in board_only.json, checking them for unread platforms.

    Only the last HISTORY_DAYS are kept, day by day. A company with no platform found is
    checked again after MISS_DAYS, so one failed check doesn't hide its platform for good.
    """
    history: dict[str, dict[str, Any]] = load_state("board_only.json", {})
    today = date.today()
    cutoff = (today - timedelta(days=HISTORY_DAYS)).isoformat()
    recheck = (today - timedelta(days=MISS_DAYS)).isoformat()
    for h in history.values():
        h["days"] = [d for d in h["days"] if d >= cutoff]
    history = {k: v for k, v in history.items() if v["days"]}
    todo = {
        j["co"].lower(): j
        for j in jobs
        if j["co"].lower() not in history
        or (not history[j["co"].lower()].get("platform") and history[j["co"].lower()].get("probed", "") < recheck)
    }
    with ThreadPoolExecutor(workers) as ex:
        found = dict(zip(todo, ex.map(all_asked(unread_platform), [j["co"] for j in todo.values()]), strict=True))
    now = today.isoformat()
    for j in jobs:
        co = j["co"].lower()
        h = history.setdefault(co, {"name": j["co"], "first": now, "days": [], "platform": None})
        platform, asked = found.get(co, (None, False))
        if platform or asked:
            h.update(platform=platform, probed=now)
        if now not in h["days"]:
            h["days"].append(now)
        h.update(last=now, title=j["title"], url=j["url"], src=j["src"])
        if h.get("platform"):
            j["platform"] = h["platform"]
    save_state("board_only.json", history)
    return history


def coverage(batch: list[Job]) -> dict[str, int]:
    """How today's roles were found: on an employer's board, on a job board and also direct, or only on a job board."""
    return {
        "employer": sum(1 for j in batch if j["src"] not in BOARD_SOURCES and not j.get("via")),
        "board_and_direct": sum(1 for j in batch if j.get("via")),
        "board_only": sum(1 for j in batch if j.get("board_only")),
    }


def add_boards(entries: list[dict[str, Any]]) -> int:
    """Add boards to your companies list if they aren't there yet. Returns how many were added."""
    new = add_companies([{"ats": e["ats"], "slug": e["slug"]} for e in entries])
    if new:
        log.info(
            "added %d %s to your company list: %s",
            len(new),
            "job board" if len(new) == 1 else "job boards",
            ", ".join(f"{e['ats']}:{e['slug']}" for e in new),
        )
    return len(new)
