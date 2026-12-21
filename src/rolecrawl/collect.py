"""Stage 1, collect: pull listings from job boards and feeds into one list.

Every listing comes out in the same shape:
  {src, co, title, loc, date, url, pay, employment, text}

Sources are public APIs and feeds. LinkedIn and Indeed are left out on purpose:
their terms ban automated collection.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import urllib.parse as up
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any

# Feeds are untrusted XML: the expat bundled with Python 3.12+ refuses entity-expansion bombs, and
# ElementTree never fetches external entities, so the S314 warnings on its parse calls are waived.
from xml.etree import ElementTree

from . import files, places, ui
from .common import Config, Job, clean, config, get, get_json, load_companies, load_state, save_state, setup_logging
from .settings import matcher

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
        _inc, _exc = matcher(_cfg["job_titles"]), matcher(_cfg["title_exclude"])
        _core, _core_exc = matcher(_cfg["core_titles"]), matcher(_cfg["core_title_exclude"])
        QUERIES = list(_cfg["search_terms"])
        _LOADED.set()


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
    """One listing in the shared shape; every value from a board is coerced to text.

    `based` is where the employer or its office is, when the board says so apart from the
    role's location. It never drops a listing: an office address isn't a hiring rule.
    """
    return {
        "src": src,
        "co": (co or "").strip(),
        "title": (title or "").strip(),
        "loc": str(loc or ""),
        "date": posted_on(date),
        "url": url or "",
        "pay": str(pay or ""),
        "employment": str(employment or ""),
        "text": clean(text),
        "based": based_in(based),
    }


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
    """A source didn't answer, as opposed to answering with no jobs."""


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


def workday_search(slug: str, queries: tuple[str, ...] | list[str] | None = None) -> list[dict[str, Any]]:
    """Workday career sites have no full list endpoint for us, so search them for your search_terms.
    slug is tenant/wdN/site, as in the career-ops registry. Raises SourceDownError if the site fails."""
    _load()
    tenant, wd, site = slug.split("/")
    url = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
    found: dict[str, dict[str, Any]] = {}
    ok = False
    for q in queries or QUERIES[:4]:
        body = json.dumps({"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": q}).encode()
        d = get_json(url, data=body, headers={"Content-Type": "application/json", "Accept": "application/json"})
        if d is None:
            continue
        ok = True
        for j in d.get("jobPostings") or []:
            found.setdefault(j.get("externalPath"), j)
    if not ok:
        raise SourceDownError(url)
    return [j for k, j in found.items() if k]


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
    out = []
    d = must_json(f"https://boards-api.greenhouse.io/v1/boards/{s}/jobs?content=true&pay_transparency=true") or {}
    for j in d.get("jobs", []):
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
        out.append(
            job(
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
        )
    return out


def _ashby(s: str) -> list[Job]:
    """Ashby's posting API, leaving out postings it marks as unlisted."""
    out = []
    d = must_json(f"https://api.ashbyhq.com/posting-api/job-board/{s}?includeCompensation=true") or {}
    for j in d.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location") or ""] + [x.get("location") or "" for x in j.get("secondaryLocations") or []]
        out.append(
            job(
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
        )
    return out


def _lever(s: str) -> list[Job]:
    """Lever's postings API, trying the EU instance when the global one gives no answer."""
    out = []
    d = get_json(f"https://api.lever.co/v0/postings/{s}?mode=json")
    if d is None:
        d = must_json(f"https://api.eu.lever.co/v0/postings/{s}?mode=json")
    for j in d if isinstance(d, list) else []:
        c = j.get("categories") or {}
        lists = " ".join(x.get("text", "") + " " + x.get("content", "") for x in j.get("lists") or [])
        out.append(
            job(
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
        )
    return out


def _workable(s: str) -> list[Job]:
    """A Workable account's widget API."""
    out = []
    d = must_json(f"https://apply.workable.com/api/v1/widget/accounts/{s}?details=true") or {}
    for j in d.get("jobs", []):
        out.append(
            job(
                "workable",
                s,
                j["title"],
                where([j.get("city"), j.get("country")], "Remote" if j.get("telecommuting") else ""),
                j.get("published_on"),
                j.get("url"),
                employment=j.get("employment_type"),
                text=j.get("description"),
            )
        )
    return out


def _recruitee(s: str) -> list[Job]:
    """A Recruitee careers site's offers API."""
    out = []
    d = must_json(f"https://{s}.recruitee.com/api/offers/") or {}
    for j in d.get("offers", []):
        out.append(
            job(
                "recruitee",
                s,
                j["title"],
                recruitee_location(j),
                j.get("published_at"),
                j.get("careers_url"),
                employment=j.get("employment_type_code"),
                text=(j.get("description") or "") + (j.get("requirements") or ""),
            )
        )
    return out


def _pinpoint(s: str) -> list[Job]:
    """A Pinpoint careers site's postings feed."""
    out = []
    d = must_json(f"https://{s}.pinpointhq.com/postings.json") or {}
    for j in d.get("data", []):
        comp = ""
        if j.get("compensation_minimum"):
            comp = pay_text(j["compensation_minimum"], j.get("compensation_maximum"), j.get("compensation_currency"))
        out.append(
            job(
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
        )
    return out


def _smartrecruiters(s: str) -> list[Job]:
    """SmartRecruiters' postings API, reading the advert only for titles that could pass the gate."""
    out = []
    d = must_json(f"https://api.smartrecruiters.com/v1/companies/{s}/postings?limit=100") or {}
    for j in d.get("content", []):
        if not title_ok(j.get("name") or ""):
            continue  # the advert text needs a call per job, so only fetch titles that could pass the gate
        loc = j.get("location") or {}
        detail = get_json(j.get("ref") or "") or {}
        sections = (detail.get("jobAd") or {}).get("sections") or {}
        text = " ".join((v or {}).get("text", "") for v in sections.values() if isinstance(v, dict))
        out.append(
            job(
                "smartrecruiters",
                s,
                j.get("name"),
                where([loc.get("city"), loc.get("country")], "Remote" if loc.get("remote") else ""),
                j.get("releasedDate"),
                detail.get("postingUrl") or f"https://jobs.smartrecruiters.com/{s}/{j.get('id')}",
                employment=(j.get("typeOfEmployment") or {}).get("label"),
                text=text,
            )
        )
    return out


def _workday(s: str) -> list[Job]:
    """A Workday career site, searched for your search_terms, with details only for titles that could pass."""
    out = []
    for j in workday_search(s):
        if not title_ok(j["title"]):
            continue  # details need a call per job, so only fetch titles that could pass the gate
        tenant, wd, site = s.split("/")
        d = (
            get_json(
                f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{j['externalPath']}",
                headers={"Accept": "application/json"},
            )
            or {}
        ).get("jobPostingInfo") or {}
        out.append(
            job(
                "workday",
                tenant,
                j["title"],
                where([d.get("location") or j.get("locationsText")], d.get("remoteType")),
                workday_date(j.get("postedOn")),
                d.get("externalUrl") or f"https://{tenant}.{wd}.myworkdayjobs.com/{site}{j['externalPath']}",
                employment=d.get("timeType") or j.get("timeType"),
                text=d.get("jobDescription"),
            )
        )
    return out


def _teamtailor(s: str) -> list[Job]:
    """A Teamtailor careers site's RSS feed."""
    out = []
    body = must(f"https://{s}.teamtailor.com/jobs.rss")
    try:
        for it in ElementTree.fromstring(body or "").iter("item"):  # noqa: S314 - see the import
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
    except ElementTree.ParseError:
        pass
    return out


def _personio(s: str) -> list[Job]:
    """A Personio careers site's XML feed."""
    out = []
    body = must(f"https://{s}.jobs.personio.de/xml?language=en")
    try:
        for p in ElementTree.fromstring(body or "").iter("position"):  # noqa: S314 - see the import
            combined = p.find("jobDescriptionCombined")
            parts = combined.itertext() if combined is not None else (t for d in p.iter("value") for t in d.itertext())
            text = " ".join(parts) + f"\nYears of experience: {p.findtext('yearsOfExperience') or ''}"
            out.append(
                job(
                    "personio",
                    s,
                    p.findtext("name"),
                    p.findtext("office"),
                    p.findtext("createdAt"),
                    f"https://{s}.jobs.personio.de/job/{p.findtext('id')}",
                    employment=f"{p.findtext('employmentType') or ''} {p.findtext('schedule') or ''}".strip(),
                    text=text,
                )
            )
    except ElementTree.ParseError:
        pass
    return out


def _hibob(s: str) -> list[Job]:
    """A HiBob careers site, from the endpoint its pages load their jobs from."""
    out = []
    # HiBob careers sites (slug.careers.hibob.com) load their jobs from this endpoint.
    d = get_json(f"https://{s}.careers.hibob.com/api/job-ad", headers={"companyIdentifier": s})
    if d is None:
        raise SourceDownError(s)
    for j in d.get("jobAdDetails") or []:
        lo, hi = j.get("payTransparencyMinSalary"), j.get("payTransparencyMaxSalary")
        pay = f"{lo}-{hi} {j.get('payTransparencySalaryCurrency') or ''}".strip() if lo and hi else ""
        text = "\n".join(j.get(k) or "" for k in ("description", "responsibilities", "requirements", "benefits"))
        out.append(
            job(
                "hibob",
                s,
                j.get("title"),
                f"{j.get('site') or ''} {j.get('workspaceType') or ''} {j.get('country') or ''}".strip(),
                j.get("publishedAt"),
                f"https://{s}.careers.hibob.com/jobs/{j.get('id')}",
                pay=pay,
                employment=j.get("employmentType") or "",
                text=text,
            )
        )
    return out


def _breezy(s: str) -> list[Job]:
    """A Breezy HR careers site's JSON feed."""
    out = []
    d = must_json(f"https://{s}.breezy.hr/json")
    for j in d if isinstance(d, list) else []:
        loc = j.get("location") or {}
        out.append(
            job(
                "breezy",
                s,
                j.get("name"),
                where([loc.get("name")], "Remote" if loc.get("is_remote") else ""),
                j.get("published_date"),
                j.get("url"),
                (j.get("salary") or ""),
                (j.get("type") or {}).get("name", ""),
            )
        )
    return out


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

    Raises SourceDownError when the board gives no answer.
    """
    ats, s = entry["ats"], entry["slug"]
    if ats == "careers":
        return careers_page(s, entry.get("name", ""))
    read = READERS.get(ats)
    return read(s) if read else []


# ---------- careers pages on no supported ATS: schema.org JobPosting ----------

LD_JSON = re.compile(r'(?is)<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>')
JOB_LINK = re.compile(
    r'(?i)href=["\']([^"\'#]*/(?:jobs?|careers?|positions?|roles?|vacanc(?:y|ies)|openings?)/[^"\'#]+)["\']'
)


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

    for block in LD_JSON.findall(html or ""):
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
    return job(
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


def careers_page(url: str, company: str = "", max_pages: int = 30) -> list[Job]:
    """Listings from a careers page that marks its jobs up with schema.org JobPosting.

    Reads the page itself, then up to `max_pages` job links on the same site, since many
    careers pages only put the markup on each job's own page.
    """
    html = must(url)
    jobs = [posting_job(p, url, company) for p in job_postings(html)]
    if jobs:
        return jobs
    host = up.urlsplit(url).netloc
    links = []
    for href in JOB_LINK.findall(html):
        link = up.urljoin(url, href)
        if up.urlsplit(link).netloc == host and link.rstrip("/") != url.rstrip("/") and link not in links:
            links.append(link)
    for link in links[:max_pages]:
        jobs += [posting_job(p, link, company) for p in job_postings(get(link) or "")]
    return jobs


# ---------- feeds and search APIs ----------


def himalayas(q: str, page: int) -> list[Job]:
    _load()
    d = get_json(f"https://himalayas.app/jobs/api/search?q={up.quote(q)}&country={_home['code']}&page={page}") or {}
    return [
        job(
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
        for j in d.get("jobs", [])
    ]


def jobicy(tag: str) -> list[Job]:
    _load()
    geo = f"&geo={_home['jobicy']}" if _home["jobicy"] else ""
    d = (
        get_json("https://jobicy.com/api/v2/remote-jobs?count=100" + geo + (f"&tag={up.quote(tag)}" if tag else ""))
        or {}
    )
    return [
        job(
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
        for j in d.get("jobs", [])
    ]


def remotive(_: object) -> list[Job]:
    d = get_json("https://remotive.com/api/remote-jobs?category=software-dev") or {}
    return [
        job(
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
        for j in d.get("jobs", [])
    ]


def wwr(_: object) -> list[Job]:
    body = get("https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss")
    out = []
    try:
        for it in ElementTree.fromstring(body or "").iter("item"):  # noqa: S314 - see the import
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
                    text=it.findtext("description"),
                )
            )
    except ElementTree.ParseError:
        pass
    return out


def remoteok(_: object) -> list[Job]:
    d = get_json("https://remoteok.com/api")
    return [
        job(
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
        for j in (d if isinstance(d, list) else [])
        if j.get("position")
    ]


def arbeitnow(_: object) -> list[Job]:
    out = []
    for page in (1, 2, 3):
        d = get_json(f"https://www.arbeitnow.com/api/job-board-api?page={page}") or {}
        for j in d.get("data", []):
            if j.get("remote"):
                out.append(
                    job(
                        "arbeitnow",
                        j.get("company_name"),
                        j.get("title"),
                        where([j.get("location")], "Remote"),
                        epoch(j.get("created_at")),
                        j.get("url"),
                        employment=", ".join(j.get("job_types") or []),
                        text=j.get("description"),
                    )
                )
    return out


def hn_hiring(_: object) -> list[Job]:
    """The latest Hacker News "Who is hiring?" thread, via the Algolia HN API."""
    s = (
        get_json("https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&query=who%20is%20hiring")
        or {}
    )
    story = next((h for h in s.get("hits", []) if "who is hiring" in (h.get("title") or "").lower()), None)
    if not story:
        return []
    out = []
    for page in range(5):
        d = (
            get_json(
                f"https://hn.algolia.com/api/v1/search?tags=comment,story_{story['objectID']}&hitsPerPage=1000&page={page}"
            )
            or {}
        )
        for c in d.get("hits", []):
            if c.get("parent_id") != int(story["objectID"]):
                continue  # replies to comments, not postings
            text = clean(c.get("comment_text"))
            head = text.split("\n")[0]
            parts = [p.strip() for p in head.split("|")]
            if len(parts) < 3:
                continue
            out.append(
                job(
                    "hn",
                    parts[0][:60],
                    " | ".join(parts[1:3])[:120],
                    head,
                    c.get("created_at"),
                    f"https://news.ycombinator.com/item?id={c['objectID']}",
                    text=text,
                )
            )
        if page + 1 >= d.get("nbPages", 0):
            break
    return out


def workable_search(q: str) -> list[Job]:
    _load()
    out, tok = [], None
    for _ in range(4):
        u = f"https://jobs.workable.com/api/v1/jobs?query={up.quote(q)}&location={up.quote(_home['name'])}" + (
            f"&pageToken={up.quote(tok)}" if tok else ""
        )
        d = get_json(u) or {}
        for j in d.get("jobs", []):
            out.append(
                job(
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
                    text=(j.get("description") or "")
                    + (j.get("requirementsSection") or "")
                    + (j.get("benefitsSection") or ""),
                )
            )
        tok = d.get("nextPageToken")
        if not tok:
            break
    return out


Task = tuple[Callable[[Any], list[Job]], Any]


def feeds_due() -> bool:
    """Whether the job feeds may be read again: not within data/hosts.toml's min_hours of the last time.

    Saying yes records the time, so a run that reads them counts as reading them.
    """
    last = float(load_state("feeds.json", {}).get("read", 0))
    if time.time() - last < files.reference("hosts")["feeds"]["min_hours"] * 3600:
        return False
    save_state("feeds.json", {"read": time.time()})
    return True


def collect(extra: Iterable[dict[str, str]] = ()) -> tuple[list[Job], dict[str, dict[str, Any]]]:
    """Every listing from the company boards, feeds and search sites, and each source's health."""
    _load()
    companies = load_companies()
    have = {(c["ats"], c["slug"].lower()) for c in companies}
    companies += [c for c in extra if (c["ats"], c["slug"].lower()) not in have]
    tasks: list[Task] = [(board, c) for c in companies]
    if feeds_due():
        # Job feeds publish how often they may be read (data/hosts.toml), so a second run the same day leaves them out.
        tasks += [(lambda a: himalayas(*a), (q, p)) for q in QUERIES for p in (1, 2, 3)]
        tasks += [(jobicy, t) for t in ("", *QUERIES[:5])]
        tasks += [(remotive, None), (wwr, None), (remoteok, None), (arbeitnow, None), (hn_hiring, None)]
        tasks += [(workable_search, q) for q in QUERIES[:7]]

    def name(t: Task) -> str:
        a = t[1]
        if isinstance(a, dict):
            return f"{a['ats']}:{a['slug']}"
        return f"{t[0].__name__ if hasattr(t[0], '__name__') and t[0].__name__ != '<lambda>' else 'himalayas'}:{a}"

    def run(t: Task) -> tuple[str, list[Job], bool]:
        try:
            out = t[0](t[1])
            return name(t), out, True
        except Exception:  # noqa: BLE001 - one bad source never stops the run
            return name(t), [], False

    results: list[tuple[str, list[Job], bool]] = []
    shown = time.monotonic()
    with ThreadPoolExecutor(24) as ex:
        for done in as_completed([ex.submit(run, t) for t in tasks]):
            results.append(done.result())
            if time.monotonic() - shown >= PROGRESS_EVERY:  # a long silence reads as a hang (clig.dev)
                shown = time.monotonic()
                log.info("read %s of %s job boards and feeds", f"{len(results):,}", f"{len(tasks):,}")
    health = {n: {"count": len(out), "ok": ok} for n, out, ok in results}
    jobs = [j for _, out, _ in results for j in out]
    return [j for j in jobs if j["url"] and j["title"]], health


def main() -> None:
    ui.parser(
        "Download today's adverts from every job board and feed, and count them. Nothing is reviewed or saved.",
        [f"{files.program()} collect"],
    ).parse_args()
    _load()  # a mistake in config.toml stops it before anything is printed
    setup_logging()
    ui.say("Reading every job board and feed. This takes a few minutes.")
    jobs, health = collect()
    down = sum(not h["ok"] for h in health.values())
    ui.ok(
        f"{len(jobs):,} listings", f"{down} source{'s' if down != 1 else ''} down" if down else "every source answered"
    )


if __name__ == "__main__":
    main()
