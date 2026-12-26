"""Reads a job board on Greenhouse, from its public job board API."""

from __future__ import annotations

from typing import Any

from . import listings, sources
from .listings import Job


def read(s: str) -> list[Job]:
    """Greenhouse's job board API, with pay ranges where the board gives them."""
    d = sources.must_list(
        f"https://boards-api.greenhouse.io/v1/boards/{s}/jobs?content=true&pay_transparency=true", "jobs"
    )

    def one(j: dict[str, Any]) -> Job:
        pay = "; ".join(
            listings.pay_text(
                r["min_cents"] // 100,
                r["max_cents"] // 100 if r.get("max_cents") else None,
                r.get("currency_type"),
                f"({r['title']})" if r.get("title") else "",
            )
            for r in j.get("pay_input_ranges") or []
            if r.get("min_cents")
        )
        listing = listings.job(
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
        return listings.with_closing(listing, j.get("application_deadline"))

    return sources.read_each(d.get("jobs", []), one)
