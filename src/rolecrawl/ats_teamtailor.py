"""Reads a careers site on Teamtailor, from its RSS feed."""

from __future__ import annotations

from . import listings, sources
from .listings import Job

# Its words for a way to work that no rule would know. "temporary" stays as it is: such a role is remote for a time
# only, so it must not pass for a remote one.
SETUPS = {"none": "", "fully": "Fully remote"}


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
