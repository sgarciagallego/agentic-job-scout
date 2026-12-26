"""Reads a job board on Lever, from its postings API: the global one, or the EU's."""

from __future__ import annotations

import re
from typing import Any

from . import listings, sources, web
from .listings import Job
from .web import Refusal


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
            found = listings.pay_text(salary.get("min"), salary.get("max"), currency, interval)
        else:
            found = listings.pay_text(
                salary.get("min"), salary.get("max"), interval, f"({currency})" if currency else ""
            )
        if found:
            return found
    return str(posting.get("salaryDescription") or "")


def read(s: str) -> list[Job]:
    """Lever's postings API, or its EU instance for a company that the global one does not have."""
    d = web.get_json(url := f"https://api.lever.co/v0/postings/{s}?mode=json")
    if d is None and web.why_no_answer() != Refusal.GONE:  # a refusal is no reason to ask elsewhere
        raise sources.SourceDownError(url)
    if d is None:
        d = sources.must_json(url := f"https://api.eu.lever.co/v0/postings/{s}?mode=json")
    if not isinstance(d, list):
        raise sources.SourceDownError(url)

    def one(j: dict[str, Any]) -> Job:
        c = j.get("categories") or {}
        lists = " ".join(x.get("text", "") + " " + x.get("content", "") for x in j.get("lists") or [])
        listing = listings.job(
            "lever",
            s,
            j["text"],
            listings.where(c.get("allLocations") or [c.get("location")], j.get("workplaceType")),
            listings.epoch(j["createdAt"] // 1000) if isinstance(j.get("createdAt"), int) else "",
            j["hostedUrl"],
            lever_pay(j),
            c.get("commitment"),
            (j.get("descriptionPlain") or "") + "\n" + lists,
            based=[j.get("country") or "", c.get("department") or ""],
        )
        return listings.with_links(listing, j.get("description"))

    return sources.read_each(d, one)
