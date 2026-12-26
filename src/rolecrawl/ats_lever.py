"""Reads a job board on Lever, from its postings API: the global one, or the EU's."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from . import listings, sources, web
from .listings import Job
from .web import Refusal


def lever_pay(posting: dict[str, Any], text: Callable[..., str] = listings.pay_text) -> str:
    """A Lever posting's pay: its salaryRange (min, max, currency, interval), else its salaryDescription.

    The interval is kept in words ("per-hour-wage" as "per hour").
    """
    salary = posting.get("salaryRange")
    if isinstance(salary, dict):
        interval = re.sub(r"-(salary|wage)$", "", str(salary.get("interval") or "")).replace("-", " ")
        if found := listings.pay_for(salary.get("min"), salary.get("max"), salary.get("currency"), interval, text):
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
        # The plain text can be empty beside its HTML
        opens, ends = (j.get(f"{part}Plain") or j.get(part) or "" for part in ("description", "additional"))
        places, setup = c.get("allLocations") or [c.get("location")], j.get("workplaceType")
        listing = listings.job(
            "lever",
            s,
            j["text"],
            listings.where(places, "" if setup == "unspecified" else setup),
            listings.epoch(j["createdAt"] // 1000) if isinstance(j.get("createdAt"), int) else "",
            j["hostedUrl"],
            lever_pay(j).removesuffix(" per year"),  # `listings.pay_named` says why
            c.get("commitment"),
            f"{opens}\n{lists}\n{ends}",
            based=[j.get("country") or "", c.get("department") or ""],
        )
        listing = listings.with_links(listing, j.get("description"))
        before = {"loc": listings.where(places, setup), "text": f"{j.get('descriptionPlain') or ''}\n{lists}"}
        return listings.once_read(listing, pay=lever_pay(j, listings.pay_before), **before)

    return sources.read_each(d, one)
