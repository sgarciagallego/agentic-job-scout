"""Reads a careers site on HiBob, from the address that its own pages load their jobs from."""

from __future__ import annotations

from typing import Any

from . import listings, sources, web
from .listings import Job


def read(s: str) -> list[Job]:
    """A HiBob careers site, from the endpoint its pages load their jobs from."""
    # HiBob careers sites (slug.careers.hibob.com) load their jobs from this endpoint.
    d = web.get_json(f"https://{s}.careers.hibob.com/api/job-ad", headers={"companyIdentifier": s})
    if not isinstance(d, dict) or "jobAdDetails" not in d:  # it can be null for a company with no open jobs
        raise sources.SourceDownError(f"https://{s}.careers.hibob.com")

    def one(j: dict[str, Any]) -> Job:
        lo, hi = j.get("payTransparencyMinSalary"), j.get("payTransparencyMaxSalary")
        pay = f"{lo}-{hi} {j.get('payTransparencySalaryCurrency') or ''}".strip() if lo and hi else ""
        text = "\n".join(j.get(k) or "" for k in ("description", "responsibilities", "requirements", "benefits"))
        return listings.job(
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

    return sources.read_each(d.get("jobAdDetails") or [], one)
