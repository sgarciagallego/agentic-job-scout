"""Reads a careers site on Pinpoint, from its postings feed."""

from __future__ import annotations

from typing import Any

from . import listings, sources
from .listings import Job


def read(s: str) -> list[Job]:
    """A Pinpoint careers site's postings feed."""
    d = sources.must_list(f"https://{s}.pinpointhq.com/postings.json", "data")

    def one(j: dict[str, Any]) -> Job:
        comp = ""
        if j.get("compensation_minimum"):
            comp = listings.pay_text(
                j["compensation_minimum"], j.get("compensation_maximum"), j.get("compensation_currency")
            )
        return listings.job(
            "pinpoint",
            s,
            j.get("title"),
            listings.where([(j.get("location") or {}).get("name")], j.get("workplace_type")),
            "",  # the feed has a closing date (deadline_at) but no posting date
            j.get("url"),
            comp,
            j.get("employment_type"),
            (j.get("description") or "")
            + (j.get("key_responsibilities") or "")
            + (j.get("skills_knowledge_expertise") or ""),
        )

    return sources.read_each(d.get("data", []), one)
