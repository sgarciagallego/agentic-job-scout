"""Stage 1, collect: pull listings from job boards and feeds into one list.

Every listing comes out in the same shape:
  {src, co, title, loc, date, url, pay, employment, text}

Sources are public APIs and feeds. The sites in sites.NEVER_READ, such as LinkedIn and Indeed,
are left out on purpose: their terms ban automated collection. `advert` reads one advert you
give it by its address.
"""

from __future__ import annotations

import contextlib
import json
import logging
import math
import re
import sys
import threading
import time
import urllib.parse as up
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from enum import StrEnum
from functools import partial
from html import unescape
from typing import Any

# Feeds are untrusted XML: the expat bundled with Python 3.12+ refuses entity-expansion bombs, and
# ElementTree never fetches external entities, so the S314 warnings on its parse calls are waived.
from xml.etree import ElementTree

from . import changes, common, files, names, places, ui, website, work_marks
from .common import (
    BOLD,
    BOLD_ENDS,
    ENDS,
    HEADING,
    POINT,
    Config,
    Job,
    Refusal,
    allowed,
    clean,
    config,
    feed_hours,
    fetch,
    get,
    get_json,
    got_through,
    load_companies,
    load_state,
    save_state,
    slug_ok,
    with_marks,
)
from .liveness import ID, board_of
from .log_lines import setup_logging
from .settings import matcher, title_matcher
from .sites import is_web, never_read

log = logging.getLogger("rolecrawl.collect")
PROGRESS_EVERY = 15  # seconds between progress lines while reading
# Read from the settings when first needed, not on import, so --help works whatever config.toml holds.
_cfg: Config
_home: dict[str, Any]
_inc: re.Pattern[str]
_exc: re.Pattern[str]
_core: re.Pattern[str]
_core_exc: re.Pattern[str]
# What job feeds and search sites are asked for (config "search_terms").
QUERIES: list[str]
SETTINGS_NAMES = ("_cfg", "_home", "_inc", "_exc", "_core", "_core_exc", "QUERIES")
_LOADING, _LOADED = threading.Lock(), threading.Event()


def _load() -> None:
    """Read the settings this module needs, the first time any of them is needed."""
    global _cfg, _home, _inc, _exc, _core, _core_exc, QUERIES  # noqa: PLW0603 - set once, here, not on import
    with _LOADING:  # board readers run in threads: one reads the settings, the others wait
        if _LOADED.is_set():
            return
        _cfg = config()
        _home = places.country(_cfg)
        _inc, _exc = title_matcher(_cfg["job_titles"]), matcher(_cfg["title_exclude"])
        _core, _core_exc = matcher(_cfg["core_titles"]), matcher(_cfg["core_title_exclude"])
        QUERIES = list(_cfg["search_terms"])
        _LOADED.set()


def forget_settings() -> None:
    """Read these settings again at their next use. The watcher asks for it once your settings have changed."""
    with _LOADING:
        _LOADED.clear()
        for name in SETTINGS_NAMES:
            globals().pop(name, None)


def __getattr__(name: str) -> Any:
    """A setting read by name from outside, such as collect.QUERIES, read from config.toml on first use."""
    if name in SETTINGS_NAMES:
        _load()
        if name in globals():  # unittest.mock deletes a patched name, then asks for it, on its way out
            return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def title_ok(title: str) -> bool:
    """Whether a title could pass the gate; used to skip per-job detail calls for the rest."""
    _load()
    return bool(_inc.search(title)) and not (_core_exc if _core.search(title) else _exc).search(title)


def job(
    src: str,
    co: Any,
    title: Any,
    loc: Any,
    date: Any,
    url: Any,
    pay: Any = "",
    employment: Any = "",
    text: Any = "",
    based: Any = "",
) -> Job:
    """One listing in the shared shape; every value from a board is coerced to text, with no control characters.

    A company, title, link or advert text that is there and is not text raises TypeError: written out as text, a
    list would name a role or a link that does not exist. So does a link over MAX_FACT, which would lead nowhere cut
    short. `read_each` leaves that advert out and keeps the rest. Any other part that is too long is cut, and the
    advert goes on with its start.

    `based` is where the employer or its office is, when the board says so apart from the
    role's location. It never drops a listing: an office address isn't a hiring rule. Every reader passes the
    first arguments by position, so their order stays.

    The text does not say where a link in it goes. So the sites it links to are kept apart (with_links).
    """
    if not all(isinstance(part or "", str) for part in (co, title, url, text)):
        raise TypeError("the company, title, link or text of an advert is not text")
    if len(url or "") > MAX_FACT:
        raise ValueError("the link of an advert is too long to be one")
    # The table first, as cleaning would trim one of its characters as a space
    words, marked = map(printable, with_marks((text or "").translate(WINDOWS_1252)))
    listing = {
        "src": src,
        "co": printable(co).strip()[:MAX_NAME].rstrip(),
        "title": printable(title).strip()[:MAX_NAME].rstrip(),
        "loc": printable(loc)[:MAX_FACT],
        "date": posted_on(date),
        "url": printable(url),
        "pay": printable(pay)[:MAX_NAME],
        "employment": printable(employment)[:MAX_NAME],
        "text": words,
        "based": printable(based_in(based))[:MAX_FACT],
        **({"shape": found} if (found := shape(words, marked)) else {}),
    }
    return with_links(listing, text)


def with_links(listing: Job, *said: Any) -> Job:
    """A listing with the sites that these parts of its advert link to. One of them can be the company's own (website.py).

    A board can give an advert's text without its links, and its HTML beside it.
    """
    html = unescape(unescape(" ".join(part for part in said if isinstance(part, str) and "://" in part)))
    found = list(dict.fromkeys([*listing.get("links", []), *website.sites(html)]))[:MOST_SITES]
    return listing | {"links": found} if found else listing


# Characters kept of a company, a title, the pay or the employment, and of a place: the rules search each of them with
# patterns that take longer the longer it is. A place can honestly name every country, in about 3,000 characters.
MAX_NAME, MAX_FACT = 500, 5_000
MOST_SITES = 50  # kept of those that one advert links to
# A page in Windows-1252 read as Latin-1 has these where its euro sign, quotation marks and dashes were.
WINDOWS_1252 = {c: found for c in range(0x80, 0xA0) if (found := bytes([c]).decode("cp1252", "ignore"))}
# What no note, screen or file name should hold: control characters but tab and newline, U+FFFE and U+FFFF, which YAML
# 1.2 leaves out of its printable characters (5.1), and half of a surrogate pair, which cannot be written as UTF-8.
UNPRINTABLE = (*range(0x09), *range(0x0E, 0x20), *range(0x7F, 0xA0), *range(0xD800, 0xE000), 0xFFFE, 0xFFFF)
# What `printable` makes of each character it changes: None leaves it out.
PRINTABLE: dict[int, str | None] = {
    **dict.fromkeys(UNPRINTABLE),
    **dict.fromkeys(map(ord, "\r\v\f"), " "),
    **WINDOWS_1252,
}


def printable(value: Any) -> str:
    """`value` as text a note can hold. A character that separates words, such as a form feed, becomes a space."""
    return str(value or "").replace("\r\n", "\n").translate(PRINTABLE)


LONGEST_HEADING = 80  # characters: a longer line that is all in bold is a paragraph that somebody stressed


def shape(text: str, marked: str) -> str:
    """Which lines of an advert's text are headings ("#") and which are points of a list ("-"): a character for each.

    The rules and the AI read the text, which has neither: so it stays as it is, and only the Ad note shows them
    (roles.shaped). `marked` is the text with a mark for each tag (common.with_marks). "" when no line has a shape, or
    when the two do not match for certain.
    """
    found, waiting = [], ""
    for line, plain in zip(marked.split("\n"), marked.translate(_NO_MARKS).split("\n"), strict=True):
        said = plain.strip()
        if len(line) != len(plain):
            opens = line[: line.find(said[0])] if said else line  # a tag further on starts no line
            waiting = "-" if POINT in opens else waiting or ("#" if HEADING in opens else "")
        if not said:  # its tag can stand on a line of its own, and may have nothing in it
            waiting = "" if ENDS in line else waiting
            continue
        found.append((said, waiting or ("#" if len(line) != len(plain) and _all_bold(line, said) else " ")))
        waiting = ""
    kept = [line.strip() for line in text.split("\n")]
    *whole, last = found[: len(kept)] or [("", "")]  # the last can be cut short, at MAX_ADVERT
    if [said for said, _ in whole] != kept[:-1] or not last[0].startswith(kept[-1]):
        return ""
    shapes = "".join(mark for _, mark in (*whole, last))
    return shapes if shapes.strip() else ""


_NO_MARKS = dict.fromkeys(map(ord, (HEADING, POINT, ENDS, BOLD, BOLD_ENDS)))


def _all_bold(line: str, said: str) -> bool:
    """Whether a line is one short text in bold and nothing else, as many adverts write a heading."""
    bold = re.fullmatch(rf"\s*{BOLD}+([^{BOLD}{BOLD_ENDS}]+){BOLD_ENDS}+[\s:]*", line)
    return bool(bold) and len(said) <= LONGEST_HEADING and any(map(str.isalpha, said)) and said[-1] not in ".,;"


_unread = threading.local()  # `count`: adverts this thread's source gave that could not be read


def read_each(adverts: Iterable[Any], read: Callable[[Any], Job | None]) -> list[Job]:
    """The listing `read` makes of each advert a source gave, without those it returns None for.

    One it cannot read is counted for `collect`, which names the source, and never costs the others.
    """
    out = []
    for advert in adverts:
        try:
            listing = read(advert)
        except Exception:  # noqa: BLE001 - a board's answer is untrusted: any part can be missing or odd
            _unread.count = getattr(_unread, "count", 0) + 1
            continue
        if listing:
            out.append(listing)
    return out


def posted_on(value: Any) -> str:
    """A source's posting date as an ISO date (YYYY-MM-DD), or '' when it cannot be read.

    Most sources write ISO 8601, whose first ten characters are the date as the source gave it.
    RSS feeds (Teamtailor, We Work Remotely) write RFC 822 dates, "Fri, 04 Dec 2026 10:00:00 +0100",
    read as the calendar date in their own time zone like the ISO ones. Anything else is left
    empty, which the gate and the role's note treat as a source that gives no date.
    """
    text = str(value or "").strip()
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError, IndexError, OverflowError):  # a feed is untrusted: any bad date reads as none
        return ""


def based_in(parts: Any) -> str:
    """The places a board gives for the employer, as one line without repeats or blanks.

    A two-letter country code (Lever's "IN") is spelt out when places.toml knows it, so it
    isn't read as a word.
    """
    codes = {c["code"]: name for name, c in places.COUNTRIES.items()}
    out: list[str] = []
    for part in [parts] if isinstance(parts, str) else list(parts or []):
        text = codes.get(str(part or "").strip(), str(part or "").strip())
        if text and text not in out:
            out.append(text)
    return "; ".join(out)


def ashby_country(posting: dict[str, Any]) -> str:
    """The country in an Ashby posting's address, or ''."""
    return str(((posting.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or "")


def recruitee_location(offer: dict[str, Any]) -> str:
    """Where a Recruitee offer is: its cities and countries, which `location` often leaves out ("Remote job")."""
    spots = offer.get("locations") or [offer]
    named = [", ".join(x for x in (s.get("city"), s.get("country")) if x) for s in spots if isinstance(s, dict)]
    where = "; ".join(dict.fromkeys(n for n in named if n)) or str(offer.get("location") or "")
    return f"{where} {'(Remote)' if offer.get('remote') else ''}".strip()


def where(places: Iterable[Any], setup: Any = "", sep: str = ", ") -> str:
    """A role's location from the parts a board gives, the blank or missing ones left out: "Leeds, UK (Remote)"."""
    named = sep.join(dict.fromkeys(str(p).strip() for p in places if p is not None and str(p).strip()))
    return f"{named} ({setup})".strip() if setup else named


def pay_text(low: Any, high: Any, currency: Any = "", note: Any = "") -> str:
    """A pay range as one line the pay stage reads ("40000-60000 USD per year"), leaving out missing parts.

    Gives '' when neither end is known, so a range with no figures never reads as pay.
    """
    figures = "-".join(str(n) for n in (low, high) if n not in (None, ""))
    if not figures:
        return ""
    return " ".join(str(x) for x in (figures, currency, note) if x)


def lever_pay(posting: dict[str, Any]) -> str:
    """A Lever posting's pay: its salaryRange (min, max, currency, interval), else its salaryDescription.

    The interval is kept in words ("per-hour-wage" as "per hour"). Only a yearly range keeps its currency
    beside the figures, where the pay stage reads it: any other is written "30-45 per hour (USD)", which it
    leaves alone, so an hourly or monthly rate is never read as a year's pay.
    """
    salary = posting.get("salaryRange")
    if isinstance(salary, dict):
        interval = re.sub(r"-(salary|wage)$", "", str(salary.get("interval") or "")).replace("-", " ")
        currency = salary.get("currency")
        if interval in ("", "per year"):
            found = pay_text(salary.get("min"), salary.get("max"), currency, interval)
        else:
            found = pay_text(salary.get("min"), salary.get("max"), interval, f"({currency})" if currency else "")
        if found:
            return found
    return str(posting.get("salaryDescription") or "")


def epoch(v: Any) -> str:
    try:
        return datetime.fromtimestamp(int(v), UTC).date().isoformat()
    except (TypeError, ValueError):
        return str(v or "")[:10]


# ---------- company job boards ----------


class SourceDownError(Exception):
    """A source didn't answer, as opposed to answering with no jobs. `jobs` is what it gave before it stopped.

    `why` is the reason for the last request of this thread, unless another is given.
    """

    def __init__(self, url: str, jobs: list[Job] | None = None, why: Refusal | None = None) -> None:
        super().__init__(url)
        self.jobs = jobs or []
        self.why = why or common.why_no_answer()


def must(url: str) -> str:
    body = get(url)
    if body is None:
        raise SourceDownError(url)
    return body


def must_json(url: str) -> Any:
    d = get_json(url)
    if d is None:
        raise SourceDownError(url)
    return d


def detail(url: str, key: str, headers: dict[str, str] | None = None) -> dict[str, Any]:
    """The details of one posting, which hold an object under `key`, or {} when the source has none for it.

    Raises SourceDownError when they could not be read for a reason that passes. Without its text an advert would be
    reviewed on its title alone, and then remembered as reviewed.
    """
    d = get_json(url, headers=headers)
    if isinstance(d, dict) and isinstance(d.get(key), dict):
        return d
    if common.why_no_answer() in common.FOR_NOW:  # an answer without them too: ODD
        raise SourceDownError(url)
    return {}


def read_with_details(found: list[Any], read: Callable[[Any], Job | None]) -> list[Job]:
    """`read_each` for a board whose adverts each take a request more (`detail`).

    Raises SourceDownError with the whole ones when any could not be read, so the board is asked again.
    """
    lost: list[SourceDownError] = []

    def one(advert: Any) -> Job | None:
        try:
            return read(advert)
        except SourceDownError as e:
            lost.append(e)
            return None

    jobs = read_each(found, one)
    if lost:
        raise SourceDownError(str(lost[0]), jobs, lost[0].why)
    return jobs


def must_list(url: str, key: str) -> dict[str, Any]:
    """An answer that holds a list under `key`, empty or not. Anything else is an error page, or a new form.

    Taken for a job board with no adverts, such a page would have the roles you track there closed (liveness.check).
    """
    d = must_json(url)
    if not isinstance(d, dict) or not isinstance(d.get(key), list):
        raise SourceDownError(url)
    return d


def workday_search(slug: str, queries: tuple[str, ...] | list[str] | None = None) -> list[dict[str, Any]]:
    """Workday career sites have no full list endpoint for us, so search them for your search_terms.
    slug is tenant/wdN/site, as in the career-ops registry. Raises SourceDownError if a search fails, with the
    postings that the others found."""
    _load()
    tenant, wd, site = slug.split("/")
    url = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
    found: dict[str, dict[str, Any]] = {}
    failed: Refusal | None = None
    for q in queries or QUERIES[:4]:
        body = json.dumps({"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": q}).encode()
        d = get_json(url, data=body, headers={"Content-Type": "application/json", "Accept": "application/json"})
        if not isinstance(d, dict) or not isinstance(d.get("jobPostings"), list):
            failed = common.why_no_answer()
            continue
        for j in d["jobPostings"]:  # one search can give a posting another gave; an odd one is kept to count
            path = j.get("externalPath") if isinstance(j, dict) else None
            found.setdefault(path if isinstance(path, str) else repr(j), j)
    if failed:
        raise SourceDownError(url, list(found.values()), failed)
    return list(found.values())


def workday_date(posted: str | None) -> str:
    """'Posted Today', 'Posted 3 Days Ago', 'Posted 30+ Days Ago' to an ISO date."""
    s = (posted or "").lower()
    if "today" in s:
        return date.today().isoformat()
    if "yesterday" in s:
        return (date.today() - timedelta(days=1)).isoformat()
    m = re.search(r"(\d+)", s)
    return (date.today() - timedelta(days=int(m.group(1)))).isoformat() if m else ""


def _greenhouse(s: str) -> list[Job]:
    """Greenhouse's job board API, with pay ranges where the board gives them."""
    d = must_list(f"https://boards-api.greenhouse.io/v1/boards/{s}/jobs?content=true&pay_transparency=true", "jobs")

    def one(j: dict[str, Any]) -> Job:
        pay = "; ".join(
            pay_text(
                r["min_cents"] // 100,
                r["max_cents"] // 100 if r.get("max_cents") else None,
                r.get("currency_type"),
                f"({r['title']})" if r.get("title") else "",
            )
            for r in j.get("pay_input_ranges") or []
            if r.get("min_cents")
        )
        return job(
            "greenhouse",
            s,
            j["title"],
            (j.get("location") or {}).get("name"),
            j.get("first_published"),
            j["absolute_url"],
            pay,
            text=j.get("content"),
            based=[o.get("location") or "" for o in j.get("offices") or []],
        )

    return read_each(d.get("jobs", []), one)


def _ashby(s: str) -> list[Job]:
    """Ashby's posting API, leaving out postings it marks as unlisted."""
    d = must_list(f"https://api.ashbyhq.com/posting-api/job-board/{s}?includeCompensation=true", "jobs")

    def one(j: dict[str, Any]) -> Job | None:
        if j.get("isListed") is False:
            return None
        locs = [j.get("location") or ""] + [x.get("location") or "" for x in j.get("secondaryLocations") or []]
        listing = job(
            "ashby",
            s,
            j["title"],
            where(locs, j.get("workplaceType"), "; "),
            j.get("publishedAt"),
            j["jobUrl"],
            (j.get("compensation") or {}).get("compensationTierSummary") or "",
            j.get("employmentType"),
            j.get("descriptionPlain"),
            based=[ashby_country(j), *(ashby_country(x) for x in j.get("secondaryLocations") or [])],
        )
        return with_links(listing, j.get("descriptionHtml"))

    return read_each(d.get("jobs", []), one)


def _lever(s: str) -> list[Job]:
    """Lever's postings API, or its EU instance for a company that the global one does not have."""
    d = get_json(url := f"https://api.lever.co/v0/postings/{s}?mode=json")
    if d is None and common.why_no_answer() != Refusal.GONE:  # a refusal is no reason to ask elsewhere
        raise SourceDownError(url)
    if d is None:
        d = must_json(url := f"https://api.eu.lever.co/v0/postings/{s}?mode=json")
    if not isinstance(d, list):
        raise SourceDownError(url)

    def one(j: dict[str, Any]) -> Job:
        c = j.get("categories") or {}
        lists = " ".join(x.get("text", "") + " " + x.get("content", "") for x in j.get("lists") or [])
        listing = job(
            "lever",
            s,
            j["text"],
            where(c.get("allLocations") or [c.get("location")], j.get("workplaceType")),
            epoch(j["createdAt"] // 1000) if isinstance(j.get("createdAt"), int) else "",
            j["hostedUrl"],
            lever_pay(j),
            c.get("commitment"),
            (j.get("descriptionPlain") or "") + "\n" + lists,
            based=[j.get("country") or "", c.get("department") or ""],
        )
        return with_links(listing, j.get("description"))

    return read_each(d, one)


def _workable(s: str) -> list[Job]:
    """A Workable account's widget API."""
    d = must_list(f"https://apply.workable.com/api/v1/widget/accounts/{s}?details=true", "jobs")

    def one(j: dict[str, Any]) -> Job:
        return job(
            "workable",
            s,
            j["title"],
            where([j.get("city"), j.get("country")], "Remote" if j.get("telecommuting") else ""),
            j.get("published_on"),
            j.get("url"),
            employment=j.get("employment_type"),
            text=j.get("description"),
        )

    return read_each(d.get("jobs", []), one)


def _recruitee(s: str) -> list[Job]:
    """A Recruitee careers site's offers API."""
    d = must_list(f"https://{s}.recruitee.com/api/offers/", "offers")

    def one(j: dict[str, Any]) -> Job:
        return job(
            "recruitee",
            s,
            j["title"],
            recruitee_location(j),
            j.get("published_at"),
            j.get("careers_url"),
            employment=j.get("employment_type_code"),
            text=(j.get("description") or "") + (j.get("requirements") or ""),
        )

    return read_each(d.get("offers", []), one)


def _pinpoint(s: str) -> list[Job]:
    """A Pinpoint careers site's postings feed."""
    d = must_list(f"https://{s}.pinpointhq.com/postings.json", "data")

    def one(j: dict[str, Any]) -> Job:
        comp = ""
        if j.get("compensation_minimum"):
            comp = pay_text(j["compensation_minimum"], j.get("compensation_maximum"), j.get("compensation_currency"))
        return job(
            "pinpoint",
            s,
            j.get("title"),
            where([(j.get("location") or {}).get("name")], j.get("workplace_type")),
            "",  # the feed has a closing date (deadline_at) but no posting date
            j.get("url"),
            comp,
            j.get("employment_type"),
            (j.get("description") or "")
            + (j.get("key_responsibilities") or "")
            + (j.get("skills_knowledge_expertise") or ""),
        )

    return read_each(d.get("data", []), one)


def _smartrecruiters(s: str) -> list[Job]:
    """SmartRecruiters' postings API, reading the advert only for titles that could pass the gate."""
    d = must_list(f"https://api.smartrecruiters.com/v1/companies/{s}/postings?limit=100", "content")

    def one(j: dict[str, Any]) -> Job | None:
        if not title_ok(j.get("name") or ""):
            return None  # the advert text needs a call per job, so only fetch titles that could pass the gate
        return _smartrecruiters_job(s, j, detail(j.get("ref") or "", "jobAd"))

    return read_with_details(d.get("content", []), one)


def _smartrecruiters_job(s: str, j: dict[str, Any], detail: dict[str, Any]) -> Job:
    """One SmartRecruiters posting as a listing, from its summary and its details (one answer can be both)."""
    loc = j.get("location") or {}
    sections = (detail.get("jobAd") or {}).get("sections") or {}
    text = " ".join((v or {}).get("text", "") for v in sections.values() if isinstance(v, dict))
    return job(
        "smartrecruiters",
        s,
        j.get("name"),
        where([loc.get("city"), loc.get("country")], "Remote" if loc.get("remote") else ""),
        j.get("releasedDate"),
        detail.get("postingUrl") or f"https://jobs.smartrecruiters.com/{s}/{j.get('id')}",
        employment=(j.get("typeOfEmployment") or {}).get("label"),
        text=text,
    )


def _workday(s: str) -> list[Job]:
    """A Workday career site, searched for your search_terms, with details only for titles that could pass."""

    def one(j: dict[str, Any]) -> Job | None:
        if not title_ok(j["title"]):
            return None  # details need a call per job, so only fetch titles that could pass the gate
        if not isinstance(j["externalPath"], str):
            raise TypeError("a posting's path is not text")
        return _workday_job(s, j, _workday_detail(s, j["externalPath"]))

    failed: SourceDownError | None = None
    try:
        found = workday_search(s)
    except SourceDownError as e:
        found, failed = e.jobs, e
    try:
        jobs = read_with_details(found, one)
    except SourceDownError as e:
        jobs, failed = e.jobs, failed or e
    if failed:
        raise SourceDownError(str(failed), jobs, failed.why)
    return jobs


def _workday_detail(s: str, path: str) -> dict[str, Any]:
    """One Workday posting's details (jobPostingInfo), from its path on the site, such as /job/London/Title_R-1.

    Raises SourceDownError for a reason that passes, as `detail` does.
    """
    tenant, wd, site = s.split("/")
    url = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{path}"
    info: dict[str, Any] = detail(url, "jobPostingInfo", {"Accept": "application/json"}).get("jobPostingInfo", {})
    return info


def _workday_job(s: str, j: dict[str, Any], d: dict[str, Any]) -> Job:
    """One Workday posting as a listing, from what the search found (`j`) and its details (`d`)."""
    tenant, wd, site = s.split("/")
    return job(
        "workday",
        tenant,
        j["title"],
        where([d.get("location") or j.get("locationsText")], d.get("remoteType")),
        workday_date(j.get("postedOn")),
        d.get("externalUrl") or f"https://{tenant}.{wd}.myworkdayjobs.com/{site}{j['externalPath']}",
        employment=d.get("timeType") or j.get("timeType"),
        text=d.get("jobDescription"),
    )


def must_xml(url: str, root: str) -> ElementTree.Element:
    """An answer that is XML under `root`. Anything else is unread, as for `must_list`."""
    try:
        found = ElementTree.fromstring(must(url))  # noqa: S314 - see the import
    except ElementTree.ParseError as e:
        raise SourceDownError(url) from e
    if found.tag != root:
        raise SourceDownError(url)
    return found


def _teamtailor(s: str) -> list[Job]:
    """A Teamtailor careers site's RSS feed."""
    out = []
    for it in must_xml(f"https://{s}.teamtailor.com/jobs.rss", "rss").iter("item"):
        parts = [x.text for x in it.iter() if x.tag.endswith(("city", "country", "remoteStatus"))]
        loc = " ".join(p.strip() for p in parts if p and p.strip())
        out.append(
            job(
                "teamtailor",
                s,
                it.findtext("title"),
                loc,
                it.findtext("pubDate"),
                it.findtext("link"),
                text=it.findtext("description"),
            )
        )
    return out


def personio_text(position: ElementTree.Element) -> str:
    """The words of one Personio advert, or "" when it has none in the language the feed was asked for."""
    combined = position.find("jobDescriptionCombined")
    parts = combined.itertext() if combined is not None else (t for d in position.iter("value") for t in d.itertext())
    if not (text := " ".join(parts).strip()):  # a line of ours would pass for the advert's own words
        return ""
    return f"{text}\nYears of experience: {position.findtext('yearsOfExperience') or ''}"


def personio_feed(s: str, language: str = "") -> list[ElementTree.Element]:
    """Each position in a Personio careers site's XML feed, with its words in `language`, or in the company's own."""
    asked = f"?language={language}" if language else ""
    return list(must_xml(f"https://{s}.jobs.personio.de/xml{asked}", "workzag-jobs").iter("position"))


def _personio(s: str) -> list[Job]:
    """A Personio careers site, read in English, and in the company's own language when an advert has no English words.

    Raises SourceDownError with the adverts that have their words when the second answer fails for a reason that passes.
    """
    positions, own = personio_feed(s, "en"), {}
    failed: SourceDownError | None = None
    if not all(map(personio_text, positions)):
        try:
            own = {p.findtext("id"): personio_text(p) for p in personio_feed(s)}
        except SourceDownError as e:
            failed = e
    out = []
    for p in positions:
        number = p.findtext("id")
        out.append(
            job(
                "personio",
                s,
                p.findtext("name"),
                p.findtext("office"),
                p.findtext("createdAt"),
                f"https://{s}.jobs.personio.de/job/{number}" if number else "",
                employment=f"{p.findtext('employmentType') or ''} {p.findtext('schedule') or ''}".strip(),
                text=personio_text(p) or own.get(number, ""),
            )
        )
    if failed and failed.why in common.FOR_NOW:
        raise SourceDownError(str(failed), [j for j in out if j["text"]], failed.why)
    return out


def _hibob(s: str) -> list[Job]:
    """A HiBob careers site, from the endpoint its pages load their jobs from."""
    # HiBob careers sites (slug.careers.hibob.com) load their jobs from this endpoint.
    d = get_json(f"https://{s}.careers.hibob.com/api/job-ad", headers={"companyIdentifier": s})
    if not isinstance(d, dict) or "jobAdDetails" not in d:  # it can be null for a company with no open jobs
        raise SourceDownError(f"https://{s}.careers.hibob.com")

    def one(j: dict[str, Any]) -> Job:
        lo, hi = j.get("payTransparencyMinSalary"), j.get("payTransparencyMaxSalary")
        pay = f"{lo}-{hi} {j.get('payTransparencySalaryCurrency') or ''}".strip() if lo and hi else ""
        text = "\n".join(j.get(k) or "" for k in ("description", "responsibilities", "requirements", "benefits"))
        return job(
            "hibob",
            s,
            j.get("title"),
            f"{j.get('site') or ''} {j.get('workspaceType') or ''} {j.get('country') or ''}".strip(),
            j.get("publishedAt"),
            f"https://{s}.careers.hibob.com/jobs/{j['id']}" if j.get("id") else "",
            pay=pay,
            employment=j.get("employmentType") or "",
            text=text,
        )

    return read_each(d.get("jobAdDetails") or [], one)


def _breezy(s: str) -> list[Job]:
    """A Breezy HR careers site's JSON feed."""
    d = must_json(url := f"https://{s}.breezy.hr/json")
    if not isinstance(d, list):
        raise SourceDownError(url)

    def one(j: dict[str, Any]) -> Job:
        loc = j.get("location") or {}
        return job(
            "breezy",
            s,
            j.get("name"),
            where([loc.get("name")], "Remote" if loc.get("is_remote") else ""),
            j.get("published_date"),
            j.get("url"),
            (j.get("salary") or ""),
            (j.get("type") or {}).get("name", ""),
        )

    return read_each(d, one)


# The reader for each ATS a company board can be on; careers pages are read by careers_page.
READERS: dict[str, Callable[[str], list[Job]]] = {
    "greenhouse": _greenhouse,
    "ashby": _ashby,
    "lever": _lever,
    "workable": _workable,
    "recruitee": _recruitee,
    "pinpoint": _pinpoint,
    "smartrecruiters": _smartrecruiters,
    "workday": _workday,
    "teamtailor": _teamtailor,
    "personio": _personio,
    "hibob": _hibob,
    "breezy": _breezy,
}


def board(entry: dict[str, str]) -> list[Job]:
    """Every listing on one company's job board, read by the reader for its ATS ([] for an unknown one).

    Raises SourceDownError when the board gives no answer, and ValueError when its slug is one its ATS could never
    have (`common.slug_ok`): the slug becomes part of the address, and could otherwise point it at another host.
    """
    ats, s = entry["ats"], entry["slug"]
    if ats == "careers":
        return careers_page(s, entry.get("name", ""))
    if ats in READERS and not slug_ok(entry):
        log.warning("skipped the %s job board %r: its name holds characters no %s address can", ats, s, ats)
        raise ValueError(f"{ats} job board {s!r} has a name its ATS could never have")
    read = READERS.get(ats)
    return read(s) if read else []


# ---------- careers pages on no supported ATS: schema.org JobPosting ----------

SCRIPT = re.compile(r"(?i)<script([^>]*)>")
LD_JSON = re.compile(r'(?is).type=["\']application/ld\+json["\']')
HREF = re.compile(r'(?i)href=["\']([^"\'#]*)["\']')
JOB_PATH = re.compile(r"(?is)/(?:jobs?|careers?|positions?|roles?|vacanc(?:y|ies)|openings?)/.")


def ld_json(html: str) -> Iterator[str]:
    """What each JSON-LD script in a page holds, going over the page once, however many scripts it opens."""
    for part in re.split(r"(?i)</script>", html)[:-1]:  # what follows the last closing tag closes no script
        tags = part.rfind(">") + 1  # an opening tag past here never ends
        if opened := next((m for m in SCRIPT.finditer(part, 0, tags) if LD_JSON.search(m[1])), None):
            yield part[opened.end() :]


def job_links(html: str) -> list[str]:
    """The address of each link in a page whose path looks like a job's."""
    return [href for href in HREF.findall(html) if JOB_PATH.search(href)]


def job_postings(html: str) -> list[dict[str, Any]]:
    """Every schema.org JobPosting in a page's JSON-LD, including inside lists and @graph."""
    found: list[dict[str, Any]] = []

    def walk(node: object) -> None:
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            kind = node.get("@type")
            if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
                found.append(node)
            for v in node.values():
                if isinstance(v, (list, dict)):
                    walk(v)

    for block in ld_json(html or ""):
        try:
            walk(json.loads(block.strip()))
        except ValueError:
            continue
    return found


def posting_job(p: dict[str, Any], page_url: str, company: str) -> Job:
    """One JobPosting as a listing."""
    org = p.get("hiringOrganization")
    co = (org.get("name") if isinstance(org, dict) else org) or company
    places = []
    for loc in p.get("jobLocation") or []:
        addr = (loc or {}).get("address") if isinstance(loc, dict) else None
        if isinstance(addr, dict):
            places.append(", ".join(str(addr.get(k)) for k in ("addressLocality", "addressCountry") if addr.get(k)))
        elif isinstance(addr, str):
            places.append(addr)
    for req in p.get("applicantLocationRequirements") or []:
        if isinstance(req, dict) and req.get("name"):
            places.append(f"Remote ({req['name']})")
    if p.get("jobLocationType") == "TELECOMMUTE" and not any("Remote" in x for x in places):
        places.append("Remote")
    salary = p.get("baseSalary") or {}
    value = salary.get("value") if isinstance(salary, dict) else None
    pay = ""
    if isinstance(value, dict) and (value.get("minValue") or value.get("value")):
        lo, hi = value.get("minValue") or value.get("value"), value.get("maxValue") or ""
        pay = pay_text(lo, hi, salary.get("currency"))
    kind = p.get("employmentType")
    listing = job(
        "careers",
        co,
        p.get("title"),
        "; ".join(places),
        p.get("datePosted"),
        p.get("url") or page_url,
        pay,
        ", ".join(kind) if isinstance(kind, list) else kind,
        p.get("description"),
    )
    return with_links(listing, *(str(org.get(k)) for k in ("sameAs", "url") if isinstance(org, dict)))


def careers_page(url: str, company: str = "", max_pages: int = 30) -> list[Job]:
    """Listings from a careers page that marks its jobs up with schema.org JobPosting.

    Reads the page itself, then up to `max_pages` job links on the same site, since many
    careers pages only put the markup on each job's own page. When robots.txt closes the site a job link
    redirects to, or that site cannot be reached, SourceDownError carries the jobs that were read: the source answered
    only in part, so no role of it is taken for closed.
    """
    if never_read(url):  # run.watchlist_boards leaves one out; a row in companies.json reaches here
        log.warning("Skipped the careers page of %s: it is on a site rolecrawl never reads", company or "a company")
        raise SourceDownError(url, why=Refusal.ROBOTS)
    html = must(url)
    jobs = read_each(job_postings(html), lambda p: posting_job(p, url, company))
    if jobs:
        return jobs
    host = up.urlsplit(url).netloc
    links = []
    for href in job_links(html):
        link = up.urljoin(url, href)
        if up.urlsplit(link).netloc == host and link.rstrip("/") != url.rstrip("/") and link not in links:
            links.append(link)
    closed: Refusal | None = None
    for link in links[:max_pages]:
        if not allowed(link):  # the page's own robots.txt leaves this one out, such as a form to apply
            continue
        found = fetch(link)
        # One that passes is worth a second try, whatever the others say
        if found.refused in {Refusal.ROBOTS, *common.FOR_NOW} and closed not in common.FOR_NOW:
            closed = found.refused
        jobs += read_each(job_postings(found.body or ""), partial(posting_job, page_url=link, company=company))
    if closed:
        raise SourceDownError(url, jobs, closed)
    return jobs


# ---------- one advert from its address (docs/development/decisions/0008-add-an-advert-by-hand.md) ----------

TITLE_MAX = 120  # characters of pasted text's first line kept as the title
# The board token in the address of Greenhouse's embed script, as an employer's page loads it. The page's own address
# does not hold the token. Greenhouse does not
# document this address, so reading a board from it is a best effort.
GREENHOUSE_EMBED = re.compile(r"greenhouse\.io/embed/job_(?:board|app)(?:/js)?\?(?:[^\"'<>\s?]*&)?for=([A-Za-z0-9_-]+)")
WORKDAY_PATH = re.compile(r"/job/[^/?#]+/[^/?#]+")  # a posting's path on a Workday site, as its externalPath
WORKABLE_SHORT = re.compile(r"https?://apply\.workable\.com/j/", re.I)  # the link its list gives: no company
# The code in either of its links, with the /j/ that posting_ids keeps before it
WORKABLE_CODE = re.compile(r"https?://apply\.workable\.com(?:/[^/?#]+)?(/j/[^/?#]+)", re.I)
SMARTRECRUITERS_ID = re.compile(r"^/[^/]+/(\d+)(?=[-/]|$)")  # /<company>/<posting id>-<title>


class Outcome(StrEnum):
    """How reading one advert ended. `text_helps` says which of them the advert's own text, pasted, gets round."""

    FOUND = "found"
    BAD_ADDRESS = "bad address"  # not an http or https address
    NEVER_READ = "never read"  # a site in sites.NEVER_READ
    ROBOTS = "robots"  # the page's robots.txt turns rolecrawl away
    TOO_LONG = "too long"  # the link is too long to compare with its site's robots.txt
    NOT_PUBLIC = "not public"  # the address resolves to a private or local address
    UNREACHED = "not reached"  # no connection to the site: this computer is offline, or no such host is there
    NO_ANSWER = "no answer"  # an error status, no answer in time, or one over MAX_BODY
    NO_POSTING = "no posting"  # the page was read, and no posting on it matched the address
    EMPTY_TEXT = "empty text"  # the pasted text holds no words once cleaned


def text_helps(outcome: Outcome | None) -> bool:
    """Whether to ask for the advert's text. Not for a link to correct, nor for a site to try again once it is reached."""
    return outcome not in (None, Outcome.FOUND, Outcome.BAD_ADDRESS, Outcome.UNREACHED)


class Route(StrEnum):
    """Where a found advert was read from."""

    PASTED = "pasted"  # the text you gave; nothing was fetched
    BOARD = "board"  # a job board rolecrawl reads, so its company can be added to your list
    CAREERS = "careers"  # schema.org JobPosting markup on the page


@dataclass(frozen=True)
class Advert:
    """What `advert` found: an outcome always, and for FOUND the listing, how it was read and the board's listings.

    `others` holds every listing of the board, for the pay stage, or those a page has of this job (`entries_of`). It is
    empty for pasted text, and when a board was asked for the one posting.
    `board` is the {ats, slug} job board the advert's address is on, for direct.add_boards, on every route that
    found a listing; None when the address is on no board rolecrawl reads.
    """

    outcome: Outcome
    job: Job | None = None
    route: Route | None = None
    others: list[Job] = field(default_factory=list)
    board: dict[str, str] | None = None


def normalised(url: str) -> str:
    """An address as advert compares it: scheme and host in lower case, no fragment, no trailing slash, and no
    query but Greenhouse's gh_jid, which names the posting on an employer's page."""
    parts = up.urlsplit(url.strip())
    query = up.urlencode([(k, v) for k, v in up.parse_qsl(parts.query) if k == "gh_jid"])
    return up.urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), query, ""))


def posting_ids(url: str) -> set[str]:
    """The job ids `liveness.job_ids` finds in an address's path and gh_jid, each widened to the whole word it sits
    in, so 123456abcdef and 123456fedcba are two ids, never one shared "123456"."""
    parts = up.urlsplit(normalised(url))
    where_ids = f"{parts.path}?{parts.query}"
    out = set()
    for m in ID.finditer(where_ids):
        start, end = m.start(), m.end()
        if not m.group(0).startswith("/"):  # Workable's /j/<code> starts at its slash
            while start > 0 and where_ids[start - 1].isalnum():
                start -= 1
        while end < len(where_ids) and where_ids[end].isalnum():
            end += 1
        out.add(where_ids[start:end].lower())
    return out


def once_a_job(jobs: list[Job]) -> list[Job]:
    """These listings with a job that is there once for each place, all at one address, made one that names them all.

    Workable's list gives a job so. Only the same title and the same words show that it is one job: any others at one
    address stay apart, and so do those with no text to tell by.
    """
    copies: dict[object, list[Job]] = {}
    for n, j in enumerate(jobs):
        told = j.get("title") and j.get("text")
        copies.setdefault((normalised(j.get("url") or ""), j["title"], j["text"]) if told else n, []).append(j)
    return [in_every_place(same) if len(same) > 1 else same[0] for same in copies.values()]


def in_every_place(copies: list[Job]) -> Job:
    """One job from its listings for each place, with every place and pay they give, as a reader joins several.

    It is for reading: `add.gate_it` judges the listings one by one, as a run does. It keeps the fingerprint of the first,
    or the next run would take the job for an edited one.
    """

    def every(part: str, most: int) -> str:
        return "; ".join(dict.fromkeys(j[part] for j in copies if j[part]))[:most]

    joined = {"loc": every("loc", MAX_FACT), "pay": every("pay", MAX_NAME)}
    return copies[0] | joined | {"fingerprint": changes.fingerprint(copies[0])}


def entries_of(j: Job, jobs: list[Job]) -> list[Job]:
    """The listings among `jobs` that `pick` made `j` of: itself, or one for each place."""
    return [o for o in jobs if o is j or normalised(o["url"]) == normalised(j["url"])]


def pick(url: str, jobs: list[Job], slug: str = "") -> Job | None:
    """The one listing among `jobs` that is the advert at `url`, or None when none is, or several could be.

    In order: the same address once normalised; an id in the address that one listing alone holds; the one
    listing whose address the given one starts with, up to a "/", as an apply page's does. An id found in
    several listings' addresses, or in the board's own name (`slug`), never counts. A job listed once for each
    place is one listing (`once_a_job`).
    """
    jobs = once_a_job(jobs)
    want = normalised(url)
    same = [j for j in jobs if normalised(j.get("url") or "") == want]
    if same:
        return same[0] if len(same) == 1 else None
    held = Counter(i for j in jobs for i in posting_ids(j.get("url") or ""))
    ids = {i for i in posting_ids(url) if held[i] == 1 and i not in slug.lower()}
    if hits := [j for j in jobs if ids & posting_ids(j.get("url") or "")]:
        return hits[0] if len(hits) == 1 else None
    path = up.urlsplit(want)._replace(query="").geturl()
    under = [j for j in jobs if (u := normalised(j.get("url") or "")) and path.startswith(f"{u}/")]
    return under[0] if len(under) == 1 else None


def _workday_posting(slug: str, url: str) -> Job | None:
    """The Workday posting at `url`. The reader only searches, so the details address is built from the advert's
    path, as `_workday` builds it from a search result's externalPath."""
    m = WORKDAY_PATH.search(up.urlsplit(url).path)
    if not m:
        return None
    d = _workday_detail(slug, m.group(0))
    found = {"title": d.get("title"), "externalPath": m.group(0), "postedOn": d.get("postedOn")}
    return _workday_job(slug, found, d) if d.get("title") else None


def _smartrecruiters_posting(slug: str, url: str) -> Job | None:
    """The SmartRecruiters posting at `url`, read from its own API address, as the reader skips titles outside your
    job_titles."""
    m = SMARTRECRUITERS_ID.search(up.urlsplit(url).path)
    d = get_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{m.group(1)}") if m else None
    return _smartrecruiters_job(slug, d, d) if isinstance(d, dict) and d.get("name") else None


ONE_POSTING = {"workday": _workday_posting, "smartrecruiters": _smartrecruiters_posting}


def _from_board(entry: dict[str, str], url: str) -> Advert | None:
    """The advert at `url` read through its board's own reader, or None to try the page itself next.

    A slug read from the address is checked first (`common.slug_ok`), so an odd one never becomes a board's address.
    """
    if not slug_ok(entry):
        return None
    others: list[Job] = []
    try:
        if read_one := ONE_POSTING.get(entry["ats"]):
            found = read_one(entry["slug"], url)
        else:
            others = board(entry)
            found = pick(url, others, entry["slug"])
    except Exception:  # noqa: BLE001 - a board's answer is untrusted, and a bad one only means trying the page
        return None
    if not found or not found["title"] or not is_web(found["url"]):
        return None
    return Advert(Outcome.FOUND, found, Route.BOARD, others, entry)


# Markdown's marks round a whole line, as text copied from a web page into Obsidian has them. A heading's come first,
# with a space after them, and more may close it, with a space before those. So "C#" and "#1" are no headings.
_HEADING = re.compile(r"#{1,6}(?:\s+|$)")
_EMPHASIS = re.compile(r"(\*{1,3})([^*]+)\1|(_{1,3})([^_]+)\3")
# What ends a line besides a newline. `printable` would make a space of it, or leave it out
_LINE_ENDS = re.compile(r"\r\n?|[\v\f\x1c-\x1e]")


def plain_title(line: str) -> str:
    """A line of Markdown without the marks round the whole of it: those of a heading, and of bold or italics."""
    for _ in range(3):  # a heading, bold and italics can each hold another
        line = line.strip()
        if m := _HEADING.match(line):
            line = line[m.end() :]
            opened = line.rstrip("#")
            line = line if opened and not opened[-1].isspace() else opened
        elif m := _EMPHASIS.fullmatch(line):
            line = m[2] or m[4]
    return line.strip()


def _pasted(url: str, text: str, company: str) -> Advert:
    """The advert from text you pasted: its first line with a letter or digit is the title, and nothing is fetched.

    That line loses the Markdown round it, and the advert begins with it. On a job board rolecrawl reads, the company
    falls back to the board's name and the address is normalised, as a run's crawl of that board names them, so the role
    is known again when a run finds it.
    """
    words = printable(_LINE_ENDS.sub("\n", clean(text.translate(WINDOWS_1252))))  # in the order that job() has them
    titles = ((line, plain_title(line)) for line in words.splitlines())
    first, title = next((t for t in titles if any(map(str.isalnum, t[1]))), ("", ""))
    if not title:
        return Advert(Outcome.EMPTY_TEXT)
    entry = None if never_read(url) else board_of(normalised(url))
    host = (up.urlsplit(url).hostname or "").removeprefix("www.")
    co = company.strip() or (entry["slug"].split("/")[0] if entry else host)
    address = normalised(url) if entry or WORKABLE_SHORT.match(url.strip()) else url.strip()
    listing = job("pasted", co, title[:TITLE_MAX], "", "", address)
    listing["text"] = title + words.partition(first)[2]  # with your own Markdown in it, so it has no other shape
    return Advert(Outcome.FOUND, listing, Route.PASTED, board=entry)


def _from_page(url: str, company: str) -> Advert:
    """The advert from the page itself: a Greenhouse board it embeds, else its schema.org JobPosting markup.

    Workable's short link leads to the page that names the company, so its board is read first. When the
    board lacks the advert, a Workable page may show another job: markup counts only if its address holds the link's code.
    """
    page = common.fetch(url)
    if page.body is None:
        return Advert(REFUSED[page.refused])
    short = WORKABLE_SHORT.match(url)
    entry = board_of(normalised(page.url if short else url))
    if short and entry and (found := _from_board(entry, url)):
        return found
    token = GREENHOUSE_EMBED.search(page.body) if "gh_jid" in up.urlsplit(url).query else None
    if token and (found := _from_board({"ats": "greenhouse", "slug": token.group(1)}, url)):
        return found
    code = WORKABLE_CODE.match(url)

    def one(p: dict[str, Any]) -> Job | None:
        if code and code[1].lower() not in posting_ids(p.get("url") or ""):
            return None
        return posting_job(p, url, company)

    jobs = read_each(job_postings(page.body), one)
    chosen = jobs[0] if len(jobs) == 1 else pick(url, jobs)
    if not chosen or not chosen["title"]:
        return Advert(Outcome.NO_POSTING)
    entries = entries_of(chosen, jobs)
    # The markup's own url is untrusted: a relative or odd one gives way to yours
    if not is_web(chosen["url"]) or keeps_link(url):
        for j in (chosen, *entries):
            j["url"] = url.strip()
    # A board address whose reader missed still names its board, so its company is added like any other.
    return Advert(Outcome.FOUND, chosen, Route.CAREERS, entries, entry)


def keeps_link(url: str) -> bool:
    """Whether an address is on a job feed whose terms ask that its own link stays the one to apply with."""
    host = up.urlsplit(url.strip()).hostname or ""
    return any(host == site or host.endswith(f".{site}") for site in KEEPS_LINK.values())


REFUSED = {
    common.Refusal.NOT_WEB: Outcome.BAD_ADDRESS,
    common.Refusal.ROBOTS: Outcome.ROBOTS,
    common.Refusal.NO_RULES: Outcome.ROBOTS,
    common.Refusal.TOO_LONG: Outcome.TOO_LONG,
    common.Refusal.NOT_PUBLIC: Outcome.NOT_PUBLIC,
    common.Refusal.UNREACHED: Outcome.UNREACHED,
    common.Refusal.BUSY: Outcome.NO_ANSWER,
    common.Refusal.GONE: Outcome.NO_ANSWER,
    common.Refusal.NO_ANSWER: Outcome.NO_ANSWER,
    common.Refusal.ODD: Outcome.NO_ANSWER,
    common.Refusal.NONE: Outcome.NO_ANSWER,  # never given with no body, named so every reason has an outcome
}


def advert(url: str, text: str = "", company: str = "") -> Advert:
    """One advert from its address, or from text you pasted, in the shared listing shape, tried in this order:

    1. A site in sites.NEVER_READ is never fetched: its text has to be pasted.
    2. Pasted text is used as it is, and nothing is fetched.
    3. On a job board rolecrawl reads, its reader reads the board and the posting is picked out, so the
       listing keeps the address a later run's crawl gives it.
    4. Otherwise the page itself, through common.fetch: robots.txt and the public-address rule apply. Workable's
       short link names no company, so the page it leads to tells whose job board to read as in 3.
    5. Nothing found: the outcome says why.

    `company` names the company where the page or text does not; pasted text falls back to the address's host.
    """
    if not is_web(url.strip()):
        return Advert(Outcome.BAD_ADDRESS)
    if never_read(url) and not text.strip():
        return Advert(Outcome.NEVER_READ)
    if text.strip():
        return _pasted(url, text, company)
    # Normalised first, so a host typed in capitals names the same board as a run's lower-case one
    if (entry := board_of(normalised(url))) and (found := _from_board(entry, url.strip())):
        return found
    return _from_page(url.strip(), company)


# ---------- feeds and search APIs ----------

# The feeds whose terms ask that their own link is the one to apply with, each with its site. Himalayas: "Use the
# applicationLink for every Apply button, unchanged" (https://himalayas.app/api, decision 0022).
KEEPS_LINK = {"himalayas": "himalayas.app"}


def himalayas(q: str, page: int) -> list[Job]:
    _load()
    d = must_list(f"https://himalayas.app/jobs/api/search?q={up.quote(q)}&country={_home['code']}&page={page}", "jobs")

    def one(j: dict[str, Any]) -> Job:
        return job(
            "himalayas",
            j.get("companyName"),
            j.get("title"),
            ", ".join(j.get("locationRestrictions") or []) or "Worldwide",
            epoch(j.get("pubDate")),
            j.get("applicationLink") or j.get("guid"),
            pay_text(j["minSalary"], j.get("maxSalary"), j.get("currency")) if j.get("minSalary") else "",
            j.get("employmentType"),
            j.get("description"),
        )

    return read_each(d.get("jobs", []), one)


def jobicy(tag: str) -> list[Job]:
    _load()
    geo = f"&geo={_home['jobicy']}" if _home["jobicy"] else ""
    d = must_list(
        "https://jobicy.com/api/v2/remote-jobs?count=100" + geo + (f"&tag={up.quote(tag)}" if tag else ""), "jobs"
    )

    def one(j: dict[str, Any]) -> Job:
        return job(
            "jobicy",
            j["companyName"],
            j["jobTitle"],
            j.get("jobGeo"),
            j.get("pubDate"),
            j["url"],
            pay_text(j["salaryMin"], j.get("salaryMax"), j.get("salaryCurrency")) if j.get("salaryMin") else "",
            j.get("jobType"),
            j.get("jobDescription"),
        )

    return read_each(d.get("jobs", []), one)


def remotive(_: object) -> list[Job]:
    """Every active job on Remotive, whatever its category: the gate keeps the titles you want."""
    d = must_list("https://remotive.com/api/remote-jobs", "jobs")

    def one(j: dict[str, Any]) -> Job:
        return job(
            "remotive",
            j["company_name"],
            j["title"],
            j.get("candidate_required_location"),
            j.get("publication_date"),
            j["url"],
            j.get("salary"),
            j.get("job_type"),
            j.get("description"),
        )

    return read_each(d.get("jobs", []), one)


# We Work Remotely's feeds for software jobs, by the name each has in its address. Its "All Programming" feed is
# left out: it holds only the newest adverts, where these hold every open one.
WWR_FEEDS = ("front-end-programming", "back-end-programming", "full-stack-programming", "devops-sysadmin")


def wwr(feed: str) -> list[Job]:
    """One of We Work Remotely's feeds (WWR_FEEDS). An advert can be in more than one: see each_once.

    Raises SourceDownError when it gives no answer or something that is no feed, so the run note names it.
    """
    url = f"https://weworkremotely.com/categories/remote-{feed}-jobs.rss"
    out = []
    try:
        root = ElementTree.fromstring(get(url) or "")  # noqa: S314 - see the import
        if root.find("channel") is None:
            raise SourceDownError(url)
        for it in root.iter("item"):
            t = it.findtext("title") or ""
            co, _, title = t.partition(": ")
            out.append(
                job(
                    "wwr",
                    co,
                    title or t,
                    it.findtext("region") or "Anywhere",
                    it.findtext("pubDate"),
                    it.findtext("link"),
                    employment=it.findtext("type"),
                    text=it.findtext("description"),
                )
            )
    except ElementTree.ParseError as e:
        raise SourceDownError(url) from e
    return out


def each_once(jobs: list[Job]) -> list[Job]:
    """These listings with an advert that several We Work Remotely feeds carry kept once.

    Copies whose words differ all stay: changes.flag_edited needs every one, to tell an edit from a feed that is
    behind the others. The gate then keeps one of them, by company and title.
    """
    seen: set[tuple[str, ...]] = set()
    out = []
    for j in jobs:
        if j["src"] == "wwr":
            copy = tuple(j[k] for k in ("url", "title", "loc", "pay", "text"))
            if copy in seen:
                continue
            seen.add(copy)
        out.append(j)
    return out


def remoteok(_: object) -> list[Job]:
    d = must_json("https://remoteok.com/api")
    if not isinstance(d, list):
        raise SourceDownError("https://remoteok.com/api")

    def one(j: dict[str, Any]) -> Job | None:
        if "position" not in j:  # the first is their terms, not an advert
            return None
        return job(
            "remoteok",
            j.get("company"),
            j.get("position"),
            j.get("location") or "Worldwide",
            j.get("date"),
            j.get("url"),
            pay_text(j["salary_min"], j.get("salary_max"), "USD") if j.get("salary_min") else "",
            "",
            (j.get("description") or "") + " " + " ".join(j.get("tags") or []),
        )

    return read_each(d, one)


def arbeitnow(_: object) -> list[Job]:
    def one(j: dict[str, Any]) -> Job | None:
        if not j.get("remote"):
            return None
        return job(
            "arbeitnow",
            j.get("company_name"),
            j.get("title"),
            where([j.get("location")], "Remote"),
            epoch(j.get("created_at")),
            j.get("url"),
            employment=", ".join(j.get("job_types") or []),
            text=j.get("description"),
        )

    out: list[Job] = []
    for page in (1, 2, 3):
        try:
            d = must_list(f"https://www.arbeitnow.com/api/job-board-api?page={page}", "data")
        except SourceDownError as e:
            raise SourceDownError(str(e), out, e.why) from e
        out += read_each(d.get("data", []), one)
    return out


def hn_hiring(_: object) -> list[Job]:
    """The latest Hacker News "Who is hiring?" thread, via the Algolia HN API."""
    s = must_list(
        "https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&query=who%20is%20hiring", "hits"
    )
    story = next((h for h in s.get("hits", []) if "who is hiring" in (h.get("title") or "").lower()), None)
    if not story:
        return []

    def one(c: dict[str, Any]) -> Job | None:
        if c.get("parent_id") != int(story["objectID"]):
            return None  # replies to comments, not postings
        text = clean(c.get("comment_text"))
        head = text.split("\n")[0]
        parts = [p.strip() for p in head.split("|")]
        if len(parts) < 3:
            return None
        return job(
            "hn",
            parts[0][:60],
            " | ".join(parts[1:3])[:120],
            head,
            c.get("created_at"),
            f"https://news.ycombinator.com/item?id={c['objectID']}",
            text=text,
        )

    out: list[Job] = []
    for page in range(5):
        try:
            d = must_list(
                f"https://hn.algolia.com/api/v1/search?tags=comment,story_{story['objectID']}&hitsPerPage=1000&page={page}",
                "hits",
            )
        except SourceDownError as e:
            raise SourceDownError(str(e), out, e.why) from e
        out += read_each(d.get("hits", []), one)
        if page + 1 >= d.get("nbPages", 0):
            break
    return out


def workable_search(q: str) -> list[Job]:
    _load()

    def one(j: dict[str, Any]) -> Job:
        return job(
            "workable-search",
            (j.get("company") or {}).get("title"),
            j.get("title"),
            where(
                j["locations"] if isinstance(j.get("locations"), list) else [j.get("locations")],
                j.get("workplace"),
                "; ",
            ),
            j.get("created"),
            j.get("url"),
            employment=j.get("employmentType"),
            text=(j.get("description") or "") + (j.get("requirementsSection") or "") + (j.get("benefitsSection") or ""),
        )

    out: list[Job] = []
    tok = None
    for _ in range(4):
        u = f"https://jobs.workable.com/api/v1/jobs?query={up.quote(q)}&location={up.quote(_home['name'])}" + (
            f"&pageToken={up.quote(tok)}" if tok else ""
        )
        try:
            d = must_list(u, "jobs")
        except SourceDownError as e:
            raise SourceDownError(str(e), out, e.why) from e
        out += read_each(d.get("jobs", []), one)
        tok = d.get("nextPageToken")
        if not tok:
            break
    return out


Task = tuple[Callable[[Any], list[Job]], Any]


# The job feeds and search sites, by the name collect() gives each in its health report.
JOB_FEEDS = ("himalayas", "jobicy", "remotive", "wwr", "remoteok", "arbeitnow", "hn_hiring", "workable_search")


def feeds_due() -> bool:
    """Whether the job feeds may be read again: not within data/hosts.toml's min_hours of the last time.

    Saying yes records the time, so a run that reads them counts as reading them.
    """
    last = float(load_state("feeds.json", {}).get("read", 0))
    # A time still to come was saved while the clock was ahead, and would hold the feeds until then.
    if 0 <= time.time() - last < feed_hours() * 3600:
        return False
    save_state("feeds.json", {"read": time.time()})
    return True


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
    _load()
    companies = load_companies()
    have = {(c["ats"], c["slug"].lower()) for c in companies}
    companies += [c for c in extra if (c["ats"], c["slug"].lower()) not in have]
    tasks: list[Task] = [(board, c) for c in companies]
    last_read = load_state("feeds.json", {}) if feeds else {}
    with_feeds = feeds and feeds_due()
    if with_feeds:
        # Job feeds publish how often they may be read (data/hosts.toml), so a second run the same day leaves them out.
        tasks += [(lambda a: himalayas(*a), (q, p)) for q in QUERIES for p in (1, 2, 3)]
        tasks += [(jobicy, t) for t in ("", *QUERIES[:5])]
        tasks += [(remotive, None), (remoteok, None), (arbeitnow, None), (hn_hiring, None)]
        tasks += [(wwr, feed) for feed in WWR_FEEDS]
        tasks += [(workable_search, q) for q in QUERIES[:7]]

    def name(t: Task) -> str:
        a = t[1]
        if isinstance(a, dict):
            return f"{a['ats']}:{a['slug']}"
        return f"{t[0].__name__ if hasattr(t[0], '__name__') and t[0].__name__ != '<lambda>' else 'himalayas'}:{a}"

    unreached: set[str] = set()  # each source whose site no connection was made to
    refused_by: dict[str, set[str]] = {}  # the hosts that could have refused, for each source that failed

    def run(t: Task) -> Read:
        _unread.count = 0
        common.refused_by(), common.had_no_turn()  # what an earlier source on this thread left there
        ok, why = True, ""
        try:
            out = t[0](t[1])
        except SourceDownError as e:
            out, ok, why = e.jobs, False, str(e.why)  # the pages read before it stopped are kept
            if e.why == Refusal.ODD:
                log.warning("could not read %s: its answer was in a form rolecrawl does not know", name(t))
            refused_by[name(t)] = common.refused_by() | {up.urlsplit(str(e)).netloc.lower()}
            if not got_through(str(e)):
                unreached.add(name(t))
        except Exception:  # noqa: BLE001 - one bad source never stops the run
            log.warning("could not read %s: its answer was in a form rolecrawl does not know", name(t))
            out, ok = [], False
        whole = [j for j in out if j["url"] and j["title"]]
        found = {"count": len(out), "ok": ok} | ({"why": why} if why else {})
        if common.had_no_turn():
            found["cut"] = True  # by the end of the second try (ask_again)
        if left_out := _unread.count + len(out) - len(whole):
            log.warning(
                "left out %d advert%s from %s: the title, the link or another part was missing or in an odd form",
                left_out,
                "s" if left_out != 1 else "",
                name(t),
            )
            # With nothing readable, the source is as good as down. liveness.check never closes a role for one left out.
            found |= {"ok": ok and bool(whole), "left_out": left_out, "usable": len(whole)}
        return name(t), whole, found

    # What the last run could not read goes first, so a site that stops answering partway never leaves out the same ones
    last = load_state("source_health.json", {})
    tasks.sort(key=lambda t: last.get(name(t), {}).get("why") not in common.FOR_NOW)
    results = {n: (n, out, found) for n, out, found in read_all([tasks], run)}
    boards = [t for t in tasks if isinstance(t[1], dict)]
    if again := to_ask_again(boards, {n: found for n, (_, _, found) in results.items()}, name):
        results |= ask_again(again, results, run, set().union(*(refused_by[name(t)] for t in again)))
    health = {n: found for n, _, found in results.values()}
    if with_feeds and unreached.issuperset(n for n in health if n.split(":")[0] in JOB_FEEDS):
        save_state("feeds.json", last_read)  # no feed was asked, so the run after this one reads them
    return each_once([j for _, out, _ in results.values() for j in out]), health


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
    again = [t for t in boards if health[name(t)].get("why") in common.FOR_NOW]
    down, asked = sources_down(health)
    return again if down <= MAX_SOURCES_DOWN * asked else []


def ask_again(
    again: list[Task], first: dict[str, Read], run: Callable[[Task], Read], refused_by: set[str]
) -> dict[str, Read]:
    """What these job boards give the second time, once the hosts that refused have had their rest."""
    rest = common.rest_left(refused_by)
    wait = f" in {math.ceil(rest / 60)} minutes, as some sites asked for fewer requests" if rest else ""
    log.info("asking %s job board%s again%s", f"{len(again):,}", "s" if len(again) != 1 else "", wait)
    time.sleep(rest)
    lanes: dict[str, list[Task]] = {}  # one for each platform, so a slow one never uses up the time of the others
    for t in again:
        lanes.setdefault(t[1]["ats"], []).append(t)
    second = {}
    with common.second_try(SECOND_TRY_SECONDS) as ends:
        for n, out, found in read_all(list(lanes.values()), run, threads=6, ends=ends):
            cut = found.pop("cut", False) or time.monotonic() >= ends
            if not found["ok"]:  # what either try gave
                read = {j["url"] for j in out}
                out.extend(j for j in first[n][1] if j["url"] not in read)
                found["count"] = len(out)
                if "usable" in found:
                    found["usable"] = len(out)
                if cut:  # by our own limit, so the first reason is the site's
                    found["why"] = first[n][2]["why"]
            second[n] = n, out, found
    answered = sum(found.get("why") not in common.FOR_NOW for _, _, found in second.values())
    log.info("read %s of those %s on the second try", f"{answered:,}", f"{len(again):,}")
    return second


MAX_SOURCES_DOWN = 0.8  # above this share, assume our network failed rather than the boards


def sources_down(health: dict[str, dict[str, Any]]) -> tuple[int, int]:
    """How many sources gave no answer at all, and how many there are.

    A job feed is one source however many searches it was asked: with a short company list, one feed's
    searches outnumber the rest, and that feed being down would look like a lost network.
    """
    answered: dict[str, bool] = {}
    for name, h in health.items():
        kind = name.split(":")[0]
        source = kind if kind in JOB_FEEDS else name
        answered[source] = answered.get(source, False) or bool(h.get("ok"))
    return sum(not ok for ok in answered.values()), len(answered)


def network_fault(jobs: list[Job], health: dict[str, dict[str, Any]]) -> str:
    """What to say when so few sources answered that this computer's network is the likely cause, or ""."""
    down, asked = sources_down(health)
    if not down or (jobs and down <= MAX_SOURCES_DOWN * asked):
        return ""
    came = f"Only {len(jobs):,} advert{'s' if len(jobs) != 1 else ''} came in" if jobs else "No advert came in"
    boards = "job boards and feeds" if any(name.split(":")[0] in JOB_FEEDS for name in health) else "job boards"
    none = f"{down:,} of {asked:,} {boards} gave no answer. Check your internet connection"
    return names.Reason(f"{came}: {none}, then run this again.", f"{none}. The next run tries again.")


def main() -> None:
    ui.parser(
        "Download today's adverts from every job board, and count them. Nothing is reviewed or saved. "
        "The job feeds are left for the runs, as a feed allows only a few readings a day.",
        [f"{files.program()} collect"],
    ).parse_args()
    _load()  # a mistake in config.toml stops it before anything is printed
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
