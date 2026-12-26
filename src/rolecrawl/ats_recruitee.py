"""Reads a careers site on Recruitee, from its offers API."""

from __future__ import annotations

from typing import Any

from . import listings, sources
from .listings import Job


def recruitee_location(offer: dict[str, Any]) -> str:
    """Where a Recruitee offer is: its cities and countries, which `location` often leaves out ("Remote job")."""
    spots = offer.get("locations") or [offer]
    named = [", ".join(x for x in (s.get("city"), s.get("country")) if x) for s in spots if isinstance(s, dict)]
    return "; ".join(dict.fromkeys(n for n in named if n)) or str(offer.get("location") or "")


def recruitee_setup(offer: dict[str, Any]) -> str:
    """The way to work that a Recruitee offer names: remote when it can be, or the only other one.

    With both of the others it stays empty. The rules read one way from a place, so "Hybrid, On-site" would drop the
    role for someone who works on site.
    """
    if offer.get("remote"):
        return "Remote"
    ways = [name for way, name in (("hybrid", "Hybrid"), ("on_site", "On-site")) if offer.get(way)]
    return ways[0] if len(ways) == 1 else ""


def recruitee_pay(offer: dict[str, Any]) -> str:
    """A Recruitee offer's pay, for the time that it names. When it names none, neither do we."""
    salary = offer.get("salary")
    if not isinstance(salary, dict):
        return ""
    low, high = (listings.figure(salary.get(end)) for end in ("min", "max"))
    period = salary.get("period")
    return listings.pay_for(low, high, salary.get("currency"), f"per {period}" if period else "")


def read(s: str) -> list[Job]:
    """A Recruitee careers site's offers API."""
    d = sources.must_list(f"https://{s}.recruitee.com/api/offers/", "offers")

    def one(j: dict[str, Any]) -> Job:
        where = recruitee_location(j)
        listing = listings.job(
            "recruitee",
            s,
            j["title"],
            listings.where([where.replace(" ,", ",")], recruitee_setup(j)),  # a city can end with a space
            j.get("published_at"),
            j.get("careers_url"),
            recruitee_pay(j),
            employment=j.get("employment_type_code"),
            text=(j.get("description") or "") + (j.get("requirements") or ""),
        )
        before = listings.where([where], "Remote" if j.get("remote") else "")
        listing = listings.with_closing(listing, j.get("close_at"))
        return listings.once_read(listing, pay="", loc=before)

    return sources.read_each(d.get("offers", []), one)
