"""Reads a career site on Workday, which has no full list: by a search, or one posting."""

from __future__ import annotations

import json
import re
import urllib.parse as up
from datetime import date, timedelta
from typing import Any

from . import listings, sources, wanted_jobs, web
from .listings import Job
from .web import Refusal


def workday_search(slug: str, queries: tuple[str, ...] | list[str] | None = None) -> list[dict[str, Any]]:
    """Workday career sites have no full list endpoint for us, so search them for your search_terms.
    slug is tenant/wdN/site, as in the career-ops registry. Raises SourceDownError if a search fails, with the
    postings that the others found."""
    wanted_jobs.load()
    tenant, wd, site = slug.split("/")
    url = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
    found: dict[str, dict[str, Any]] = {}
    failed: Refusal | None = None
    for q in queries or wanted_jobs.QUERIES[:4]:
        body = json.dumps({"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": q}).encode()
        d = web.get_json(url, data=body, headers={"Content-Type": "application/json", "Accept": "application/json"})
        if not isinstance(d, dict) or not isinstance(d.get("jobPostings"), list):
            failed = web.why_no_answer()
            continue
        for j in d["jobPostings"]:  # one search can give a posting another gave; an odd one is kept to count
            path = j.get("externalPath") if isinstance(j, dict) else None
            found.setdefault(path if isinstance(path, str) else repr(j), j)
    if failed:
        raise sources.SourceDownError(url, list(found.values()), failed)
    return list(found.values())


def workday_date(posted: str | None) -> str:
    """'Posted Today', 'Posted 3 Days Ago', 'Posted 30+ Days Ago' to an ISO date.

    Only for a posting without details: with "30+", one that has been open for a year would always be 30 days old.
    """
    s = (posted or "").lower()
    if "today" in s:
        return date.today().isoformat()
    if "yesterday" in s:
        return (date.today() - timedelta(days=1)).isoformat()
    m = re.search(r"(\d+)", s)
    return (date.today() - timedelta(days=int(m.group(1)))).isoformat() if m else ""


MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
_LAST_DAY = re.compile(rf"\b({'|'.join(MONTHS)}) (\d{{1,2}}), (\d{{4}})$")


def last_day(said: Any) -> Any:
    """The day in "End Date: December 31, 2026" as an ISO date. Anything else comes back as it is."""
    m = _LAST_DAY.search(said) if isinstance(said, str) else None
    return f"{m[3]}-{MONTHS.index(m[1]) + 1:02}-{int(m[2]):02}" if m else said


def read(s: str) -> list[Job]:
    """A Workday career site, searched for your search_terms, with details only for titles that could pass."""

    def one(j: dict[str, Any]) -> Job | None:
        if not wanted_jobs.title_ok(j["title"]):
            return None  # details need a call per job, so only fetch titles that could pass the gate
        if not isinstance(j["externalPath"], str):
            raise TypeError("a posting's path is not text")
        return _workday_job(s, j, _workday_detail(s, j["externalPath"]))

    failed: sources.SourceDownError | None = None
    try:
        found = workday_search(s)
    except sources.SourceDownError as e:
        found, failed = e.jobs, e
    try:
        jobs = sources.read_with_details(found, one)
    except sources.SourceDownError as e:
        jobs, failed = e.jobs, failed or e
    if failed:
        raise sources.SourceDownError(str(failed), jobs, failed.why)
    return jobs


def _workday_detail(s: str, path: str) -> dict[str, Any]:
    """One Workday posting's details (jobPostingInfo), from its path on the site, such as /job/London/Title_R-1.

    Raises SourceDownError for a reason that passes, as `sources.detail` does.
    """
    tenant, wd, site = s.split("/")
    url = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{path}"
    info: dict[str, Any] = sources.detail(url, "jobPostingInfo", {"Accept": "application/json"}).get(
        "jobPostingInfo", {}
    )
    return info


def _workday_job(s: str, j: dict[str, Any], d: dict[str, Any]) -> Job:
    """One Workday posting as a listing, from what the search found (`j`) and its details (`d`)."""
    tenant, wd, site = s.split("/")
    listing = listings.job(
        "workday",
        tenant,
        j["title"],
        listings.where([d.get("location") or j.get("locationsText")], d.get("remoteType")),
        listings.posted_on(d.get("startDate")) or workday_date(j.get("postedOn")),
        d.get("externalUrl") or f"https://{tenant}.{wd}.myworkdayjobs.com/{site}{j['externalPath']}",
        employment=d.get("timeType") or j.get("timeType"),
        text=d.get("jobDescription"),
        based=[(d.get("country") or {}).get("descriptor") or ""],
    )
    return listings.with_closing(listing, last_day(d.get("jobPostingEndDateAsText")))


WORKDAY_PATH = re.compile(r"/job/[^/?#]+/[^/?#]+")  # a posting's path on a Workday site, as its externalPath


def posting(slug: str, url: str) -> Job | None:
    """The Workday posting at `url`. The reader only searches, so the details address is built from the advert's
    path, as `read` builds it from a search result's externalPath."""
    m = WORKDAY_PATH.search(up.urlsplit(url).path)
    if not m:
        return None
    d = _workday_detail(slug, m.group(0))
    found = {"title": d.get("title"), "externalPath": m.group(0), "postedOn": d.get("postedOn")}
    return _workday_job(slug, found, d) if d.get("title") else None
