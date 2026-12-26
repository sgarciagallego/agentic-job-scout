"""Reads a careers site on Recruitee, from its offers API."""

from __future__ import annotations

from typing import Any

from . import listings, sources
from .listings import Job


def recruitee_location(offer: dict[str, Any]) -> str:
    """Where a Recruitee offer is: its cities and countries, which `location` often leaves out ("Remote job")."""
    spots = offer.get("locations") or [offer]
    # A city can end with a space, or have its country's name ("Spain, Spain")
    parts = [[str(s.get(part) or "").strip() for part in ("city", "country")] for s in spots if isinstance(s, dict)]
    named = [listings.where(p) for p in parts]
    return "; ".join(dict.fromkeys(n for n in named if n)) or str(offer.get("location") or "")


def location_before(offer: dict[str, Any]) -> str:
    """The same as 5.17.5 gave it, for `listings.once_read`."""
    spots = offer.get("locations") or [offer]
    named = [", ".join(x for x in (s.get("city"), s.get("country")) if x) for s in spots if isinstance(s, dict)]
    where = "; ".join(dict.fromkeys(n for n in named if n)) or str(offer.get("location") or "")
    return listings.where([where], "Remote" if offer.get("remote") else "")


def recruitee_setup(offer: dict[str, Any]) -> str:
    """The way to work that a Recruitee offer names: remote when it can be, or else the others."""
    if offer.get("remote"):
        return "Remote"
    return " or ".join(way for way in ("hybrid", "on_site") if offer.get(way)).capitalize().replace("_", "-")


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
        listing = listings.job(
            "recruitee",
            s,
            j["title"],
            listings.where([recruitee_location(j)], recruitee_setup(j)),
            j.get("published_at"),
            j.get("careers_url"),
            recruitee_pay(j),
            employment=j.get("employment_type_code"),
            text=(j.get("description") or "") + (j.get("requirements") or ""),
        )
        listing = listings.with_closing(listing, j.get("close_at"))
        return listings.once_read(listing, pay="", loc=location_before(j))

    return sources.read_each(d.get("offers", []), one)
