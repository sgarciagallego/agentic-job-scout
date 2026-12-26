"""Reads a job board on Greenhouse, from its public job board API."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from . import listings, sources
from .listings import Job


def greenhouse_pay(job: dict[str, Any], text: Callable[..., str] = listings.pay_text) -> str:
    """The pay ranges of a Greenhouse job, each with its title, such as the place that it is for."""
    return "; ".join(
        text(
            r["min_cents"] // 100,
            r["max_cents"] // 100 if r.get("max_cents") else None,
            r.get("currency_type"),
            f"({r['title']})" if r.get("title") else "",
        )
        for r in job.get("pay_input_ranges") or []
        if r.get("min_cents")
    )


def read(s: str) -> list[Job]:
    """Greenhouse's job board API, with pay ranges where the board gives them."""
    d = sources.must_list(
        f"https://boards-api.greenhouse.io/v1/boards/{s}/jobs?content=true&pay_transparency=true", "jobs"
    )

    def one(j: dict[str, Any]) -> Job:
        listing = listings.job(
            "greenhouse",
            s,
            j["title"],
            (j.get("location") or {}).get("name"),
            j.get("first_published"),
            j["absolute_url"],
            greenhouse_pay(j),
            text=j.get("content"),
            based=[o.get("location") or "" for o in j.get("offices") or []],
        )
        listing = listings.with_closing(listing, j.get("application_deadline"))
        return listings.once_read(listing, pay=greenhouse_pay(j, listings.pay_before))

    return sources.read_each(d.get("jobs", []), one)
