"""Reads a job board on SmartRecruiters, from its postings API: a whole board, or one posting."""

from __future__ import annotations

import re
import urllib.parse as up
from typing import Any

from . import listings, sources, wanted_jobs, web
from .listings import Job


def read(s: str) -> list[Job]:
    """SmartRecruiters' postings API, reading the advert only for titles that could pass the gate."""
    d = sources.must_list(f"https://api.smartrecruiters.com/v1/companies/{s}/postings?limit=100", "content")

    def one(j: dict[str, Any]) -> Job | None:
        if not wanted_jobs.title_ok(j.get("name") or ""):
            return None  # the advert text needs a call per job, so only fetch titles that could pass the gate
        return _smartrecruiters_job(s, j, sources.detail(j.get("ref") or "", "jobAd"))

    return sources.read_with_details(d.get("content", []), one)


def _smartrecruiters_job(s: str, j: dict[str, Any], detail: dict[str, Any]) -> Job:
    """One SmartRecruiters posting as a listing, from its summary and its details (one answer can be both)."""
    loc = j.get("location") or {}
    sections = (detail.get("jobAd") or {}).get("sections") or {}
    text = " ".join((v or {}).get("text", "") for v in sections.values() if isinstance(v, dict))
    return listings.job(
        "smartrecruiters",
        s,
        j.get("name"),
        listings.where([loc.get("city"), loc.get("country")], "Remote" if loc.get("remote") else ""),
        j.get("releasedDate"),
        detail.get("postingUrl") or f"https://jobs.smartrecruiters.com/{s}/{j.get('id')}",
        employment=(j.get("typeOfEmployment") or {}).get("label"),
        text=text,
    )


SMARTRECRUITERS_ID = re.compile(r"^/[^/]+/(\d+)(?=[-/]|$)")  # /<company>/<posting id>-<title>


def posting(slug: str, url: str) -> Job | None:
    """The SmartRecruiters posting at `url`, read from its own API address, as the reader skips titles outside your
    job_titles."""
    m = SMARTRECRUITERS_ID.search(up.urlsplit(url).path)
    d = web.get_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{m.group(1)}") if m else None
    return _smartrecruiters_job(slug, d, d) if isinstance(d, dict) and d.get("name") else None
