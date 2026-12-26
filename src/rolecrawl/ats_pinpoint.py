"""Reads a careers site on Pinpoint, from its postings feed."""

from __future__ import annotations

import re
from typing import Any

from . import listings, sources
from .listings import Job


def pinpoint_place(posting: dict[str, Any]) -> list[str]:
    """The name of a posting's place, which can be the company's own ("HQ"), and its city and province if not in it."""
    spot = posting.get("location") or {}
    name, *more = (str(spot.get(part) or "").strip() for part in ("name", "city", "province"))
    return [name, *(m for m in more if m and not re.search(rf"\b{re.escape(m)}\b", name, re.I))]


def read(s: str) -> list[Job]:
    """A Pinpoint careers site's postings feed."""
    d = sources.must_list(f"https://{s}.pinpointhq.com/postings.json", "data")

    def one(j: dict[str, Any]) -> Job:
        comp = before = ""
        if low := j.get("compensation_minimum"):
            high, currency, period = (j.get(f"compensation_{part}") for part in ("maximum", "currency", "frequency"))
            before = listings.pay_before(low, high, currency)
            ends = listings.figure(low), listings.figure(high)
            comp = listings.pay_for(*ends, currency, f"per {period}" if period else "")
        text = "".join(j.get(k) or "" for k in ("description", "key_responsibilities", "skills_knowledge_expertise"))
        listing = listings.job(
            "pinpoint",
            s,
            j.get("title"),
            listings.where(pinpoint_place(j), j.get("workplace_type")),
            "",  # the feed has a closing date (deadline_at) but no posting date
            j.get("url"),
            comp,
            j.get("employment_type"),
            text + (j.get("benefits") or ""),
        )
        name = (j.get("location") or {}).get("name")
        place = listings.where([name], j.get("workplace_type"))
        listing = listings.with_closing(listing, j.get("deadline_at"))
        return listings.once_read(listing, pay=before, loc=place, text=text)

    return sources.read_each(d.get("data", []), one)
