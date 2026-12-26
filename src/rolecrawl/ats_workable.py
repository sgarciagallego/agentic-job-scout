"""Reads a job board on Workable, from the API of its widget."""

from __future__ import annotations

from typing import Any

from . import listings, sources
from .listings import Job


def read(s: str) -> list[Job]:
    """A Workable account's widget API."""
    d = sources.must_list(f"https://apply.workable.com/api/v1/widget/accounts/{s}?details=true", "jobs")

    def one(j: dict[str, Any]) -> Job:
        return listings.job(
            "workable",
            s,
            j["title"],
            listings.where([j.get("city"), j.get("country")], "Remote" if j.get("telecommuting") else ""),
            j.get("published_on"),
            j.get("url"),
            employment=j.get("employment_type"),
            text=j.get("description"),
        )

    return sources.read_each(d.get("jobs", []), one)
