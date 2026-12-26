"""Reads a careers site on Teamtailor, from its RSS feed."""

from __future__ import annotations

from . import listings, sources
from .listings import Job


def read(s: str) -> list[Job]:
    """A Teamtailor careers site's RSS feed."""
    out = []
    for it in sources.must_xml(f"https://{s}.teamtailor.com/jobs.rss", "rss").iter("item"):
        parts = [x.text for x in it.iter() if x.tag.endswith(("city", "country", "remoteStatus"))]
        loc = " ".join(p.strip() for p in parts if p and p.strip())
        out.append(
            listings.job(
                "teamtailor",
                s,
                it.findtext("title"),
                loc,
                it.findtext("pubDate"),
                it.findtext("link"),
                text=it.findtext("description"),
            )
        )
    return out
