"""Reads a careers site on HiBob, from the address that its own pages load their jobs from."""

from __future__ import annotations

from typing import Any

from . import listings, sources, web
from .listings import Job

# HiBob's words for the time that pay is for
PERIODS = {
    "Annual": "per year",
    "Monthly": "per month",
    "Weekly": "per week",
    "Daily": "per day",
    "Hourly": "per hour",
}


def read(s: str) -> list[Job]:
    """A HiBob careers site, from the endpoint its pages load their jobs from."""
    # HiBob careers sites (slug.careers.hibob.com) load their jobs from this endpoint.
    d = web.get_json(f"https://{s}.careers.hibob.com/api/job-ad", headers={"companyIdentifier": s})
    if not isinstance(d, dict) or "jobAdDetails" not in d:  # it can be null for a company with no open jobs
        raise sources.SourceDownError(f"https://{s}.careers.hibob.com")

    def one(j: dict[str, Any]) -> Job:
        lo, hi, currency, period = (
            j.get(f"payTransparency{part}") or ""
            for part in ("MinSalary", "MaxSalary", "SalaryCurrency", "SalaryPayPeriod")
        )
        ends = listings.figure(lo), listings.figure(hi)
        per = PERIODS.get(period, "")
        pay = listings.pay_for(*ends, currency, per)
        if period and not per:  # a word that we do not know: the figures say by themselves whether they are a year's
            pay = listings.pay_text(*ends, currency, period)
        before = f"{lo}-{hi} {currency}".strip() if lo and hi else ""
        text = "\n".join(j.get(k) or "" for k in ("description", "responsibilities", "requirements", "benefits"))
        listing = listings.job(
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
        return listings.once_read(listing, pay=before)

    return sources.read_each(d.get("jobAdDetails") or [], one)
