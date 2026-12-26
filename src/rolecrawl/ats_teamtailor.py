"""Reads a careers site on Teamtailor, from its RSS feed."""

from __future__ import annotations

from . import listings, sources
from .listings import Job

# Its words for a way to work that no rule would know. "none" is what most adverts have, whatever their text says, so
# it names no way. A "temporary" one is remote for a time only: it must not pass for remote, nor for a short contract.
SETUPS = {"none": "", "fully": "Fully remote", "temporary": "Hybrid or on-site, from home for a time"}


def read(s: str) -> list[Job]:
    """A Teamtailor careers site's RSS feed."""
    out = []
    for it in sources.must_xml(f"https://{s}.teamtailor.com/jobs.rss", "rss").iter("item"):
        spots = [x.text for x in it.iter() if x.tag.endswith(("city", "country"))]
        setup = (it.findtext("remoteStatus") or "").strip()
        setup = SETUPS.get(setup, setup)
        listing = listings.job(
            "teamtailor",
            s,
            it.findtext("title"),
            listings.where(spots, setup),
            it.findtext("pubDate"),
            it.findtext("link"),
            text=it.findtext("description"),
        )
        parts = [x.text for x in it.iter() if x.tag.endswith(("city", "country", "remoteStatus"))]
        out.append(listings.once_read(listing, loc=" ".join(p.strip() for p in parts if p and p.strip())))
    return out
