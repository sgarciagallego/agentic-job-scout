"""Reads a careers site on Breezy HR, from its JSON feed."""

from __future__ import annotations

from typing import Any

from . import listings, sources
from .listings import Job


def read(s: str) -> list[Job]:
    """A Breezy HR careers site's JSON feed."""
    d = sources.must_json(url := f"https://{s}.breezy.hr/json")
    if not isinstance(d, list):
        raise sources.SourceDownError(url)

    def one(j: dict[str, Any]) -> Job:
        loc = j.get("location") or {}
        return listings.job(
            "breezy",
            s,
            j.get("name"),
            listings.where([loc.get("name")], "Remote" if loc.get("is_remote") else ""),
            j.get("published_date"),
            j.get("url"),
            (j.get("salary") or ""),
            (j.get("type") or {}).get("name", ""),
        )

    return sources.read_each(d, one)
