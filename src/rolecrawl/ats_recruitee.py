"""Reads a careers site on Recruitee, from its offers API."""

from __future__ import annotations

from typing import Any

from . import listings, sources
from .listings import Job


def recruitee_location(offer: dict[str, Any]) -> str:
    """Where a Recruitee offer is: its cities and countries, which `location` often leaves out ("Remote job")."""
    spots = offer.get("locations") or [offer]
    named = [", ".join(x for x in (s.get("city"), s.get("country")) if x) for s in spots if isinstance(s, dict)]
    where = "; ".join(dict.fromkeys(n for n in named if n)) or str(offer.get("location") or "")
    return f"{where} {'(Remote)' if offer.get('remote') else ''}".strip()


def read(s: str) -> list[Job]:
    """A Recruitee careers site's offers API."""
    d = sources.must_list(f"https://{s}.recruitee.com/api/offers/", "offers")

    def one(j: dict[str, Any]) -> Job:
        return listings.job(
            "recruitee",
            s,
            j["title"],
            recruitee_location(j),
            j.get("published_at"),
            j.get("careers_url"),
            employment=j.get("employment_type_code"),
            text=(j.get("description") or "") + (j.get("requirements") or ""),
        )

    return sources.read_each(d.get("offers", []), one)
