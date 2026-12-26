"""What a source answered: each advert it gave, read by itself, and whether it is down or has none."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable
from typing import Any

# Feeds are untrusted XML: the expat bundled with Python 3.12+ refuses entity-expansion bombs, and
# ElementTree never fetches external entities, so the S314 warnings on its parse calls are waived.
from xml.etree import ElementTree

from . import web
from .listings import Job
from .web import Refusal

unread = threading.local()  # `count`: adverts this thread's source gave that could not be read


def read_each(adverts: Iterable[Any], read: Callable[[Any], Job | None]) -> list[Job]:
    """The listing `read` makes of each advert a source gave, without those it returns None for.

    One it cannot read is counted for `collect`, which names the source, and never costs the others.
    """
    out = []
    for advert in adverts:
        try:
            listing = read(advert)
        except Exception:  # noqa: BLE001 - a board's answer is untrusted: any part can be missing or odd
            unread.count = getattr(unread, "count", 0) + 1
            continue
        if listing:
            out.append(listing)
    return out


class SourceDownError(Exception):
    """A source didn't answer, as opposed to answering with no jobs. `jobs` is what it gave before it stopped.

    `why` is the reason for the last request of this thread, unless another is given.
    """

    def __init__(self, url: str, jobs: list[Job] | None = None, why: Refusal | None = None) -> None:
        super().__init__(url)
        self.jobs = jobs or []
        self.why = why or web.why_no_answer()


def must(url: str) -> str:
    body = web.get(url)
    if body is None:
        raise SourceDownError(url)
    return body


def must_json(url: str) -> Any:
    d = web.get_json(url)
    if d is None:
        raise SourceDownError(url)
    return d


def detail(url: str, key: str, headers: dict[str, str] | None = None) -> dict[str, Any]:
    """The details of one posting, which hold an object under `key`, or {} when the source has none for it.

    Raises SourceDownError when they could not be read for a reason that passes. Without its text an advert would be
    reviewed on its title alone, and then remembered as reviewed.
    """
    d = web.get_json(url, headers=headers)
    if isinstance(d, dict) and isinstance(d.get(key), dict):
        return d
    if web.why_no_answer() in web.FOR_NOW:  # an answer without them too: ODD
        raise SourceDownError(url)
    return {}


def read_with_details(found: list[Any], read: Callable[[Any], Job | None]) -> list[Job]:
    """`read_each` for a board whose adverts each take a request more (`detail`).

    Raises SourceDownError with the whole ones when any could not be read, so the board is asked again.
    """
    lost: list[SourceDownError] = []

    def one(advert: Any) -> Job | None:
        try:
            return read(advert)
        except SourceDownError as e:
            lost.append(e)
            return None

    jobs = read_each(found, one)
    if lost:
        raise SourceDownError(str(lost[0]), jobs, lost[0].why)
    return jobs


def must_list(url: str, key: str) -> dict[str, Any]:
    """An answer that holds a list under `key`, empty or not. Anything else is an error page, or a new form.

    Taken for a job board with no adverts, such a page would have the roles you track there closed (liveness.check).
    """
    d = must_json(url)
    if not isinstance(d, dict) or not isinstance(d.get(key), list):
        raise SourceDownError(url)
    return d


def must_xml(url: str, root: str) -> ElementTree.Element:
    """An answer that is XML under `root`. Anything else is unread, as for `must_list`."""
    try:
        found = ElementTree.fromstring(must(url))  # noqa: S314 - see the import
    except ElementTree.ParseError as e:
        raise SourceDownError(url) from e
    if found.tag != root:
        raise SourceDownError(url)
    return found
