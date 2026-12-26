"""Reads a job board on Ashby, from its public posting API."""

from __future__ import annotations

from typing import Any

from . import listings, sources
from .listings import Job


def ashby_country(posting: dict[str, Any]) -> str:
    """The country in an Ashby posting's address, or ''."""
    return str(((posting.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or "")


def read(s: str) -> list[Job]:
    """Ashby's posting API, leaving out postings it marks as unlisted."""
    d = sources.must_list(f"https://api.ashbyhq.com/posting-api/job-board/{s}?includeCompensation=true", "jobs")

    def one(j: dict[str, Any]) -> Job | None:
        if j.get("isListed") is False:
            return None
        locs = [j.get("location") or ""] + [x.get("location") or "" for x in j.get("secondaryLocations") or []]
        listing = listings.job(
            "ashby",
            s,
            j["title"],
            listings.where(locs, j.get("workplaceType"), "; "),
            j.get("publishedAt"),
            j["jobUrl"],
            (j.get("compensation") or {}).get("compensationTierSummary") or "",
            j.get("employmentType"),
            j.get("descriptionPlain"),
            based=[ashby_country(j), *(ashby_country(x) for x in j.get("secondaryLocations") or [])],
        )
        return listings.with_links(listing, j.get("descriptionHtml"))

    return sources.read_each(d.get("jobs", []), one)
