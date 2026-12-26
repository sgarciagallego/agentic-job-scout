"""Reads a careers site on Personio, from its XML feed, in English or in the company's own language."""

from __future__ import annotations

from xml.etree import ElementTree

from . import listings, sources, web
from .listings import Job


def personio_text(position: ElementTree.Element) -> str:
    """The words of one Personio advert, or "" when it has none in the language the feed was asked for."""
    combined = position.find("jobDescriptionCombined")
    parts = combined.itertext() if combined is not None else (t for d in position.iter("value") for t in d.itertext())
    if not (text := " ".join(parts).strip()):  # a line of ours would pass for the advert's own words
        return ""
    return f"{text}\nYears of experience: {position.findtext('yearsOfExperience') or ''}"


def personio_feed(s: str, language: str = "") -> list[ElementTree.Element]:
    """Each position in a Personio careers site's XML feed, with its words in `language`, or in the company's own."""
    asked = f"?language={language}" if language else ""
    return list(sources.must_xml(f"https://{s}.jobs.personio.de/xml{asked}", "workzag-jobs").iter("position"))


def read(s: str) -> list[Job]:
    """A Personio careers site, read in English, and in the company's own language when an advert has no English words.

    Raises SourceDownError with the adverts that have their words when the second answer fails for a reason that passes.
    """
    positions, own = personio_feed(s, "en"), {}
    failed: sources.SourceDownError | None = None
    if not all(map(personio_text, positions)):
        try:
            own = {p.findtext("id"): personio_text(p) for p in personio_feed(s)}
        except sources.SourceDownError as e:
            failed = e
    out = []
    for p in positions:
        number = p.findtext("id")
        out.append(
            listings.job(
                "personio",
                s,
                p.findtext("name"),
                p.findtext("office"),
                p.findtext("createdAt"),
                f"https://{s}.jobs.personio.de/job/{number}" if number else "",
                employment=f"{p.findtext('employmentType') or ''} {p.findtext('schedule') or ''}".strip(),
                text=personio_text(p) or own.get(number, ""),
            )
        )
    if failed and failed.why in web.FOR_NOW:
        raise sources.SourceDownError(str(failed), [j for j in out if j["text"]], failed.why)
    return out
