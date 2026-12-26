"""The applicant tracking systems (ATS) whose job boards rolecrawl reads, and the file that reads each."""

from __future__ import annotations

import logging
from collections.abc import Callable

from . import (
    ats_ashby,
    ats_breezy,
    ats_greenhouse,
    ats_hibob,
    ats_lever,
    ats_personio,
    ats_pinpoint,
    ats_recruitee,
    ats_smartrecruiters,
    ats_teamtailor,
    ats_workable,
    ats_workday,
    careers_pages,
)
from .job_boards import slug_ok
from .listings import Job

log = logging.getLogger(__name__)

# The reader for each ATS a company board can be on; careers pages are read by careers_pages.py.
READERS: dict[str, Callable[[str], list[Job]]] = {
    "greenhouse": ats_greenhouse.read,
    "ashby": ats_ashby.read,
    "lever": ats_lever.read,
    "workable": ats_workable.read,
    "recruitee": ats_recruitee.read,
    "pinpoint": ats_pinpoint.read,
    "smartrecruiters": ats_smartrecruiters.read,
    "workday": ats_workday.read,
    "teamtailor": ats_teamtailor.read,
    "personio": ats_personio.read,
    "hibob": ats_hibob.read,
    "breezy": ats_breezy.read,
}


def board(entry: dict[str, str]) -> list[Job]:
    """Every listing on one company's job board, read by the reader for its ATS ([] for an unknown one).

    Raises SourceDownError when the board gives no answer, and ValueError when its slug is one its ATS could never
    have (`job_boards.slug_ok`): the slug becomes part of the address, and could otherwise point it at another host.
    """
    ats, s = entry["ats"], entry["slug"]
    if ats == "careers":
        return careers_pages.careers_page(s, entry.get("name", ""))
    if ats in READERS and not slug_ok(entry):
        log.warning("skipped the %s job board %r: its name holds characters no %s address can", ats, s, ats)
        raise ValueError(f"{ats} job board {s!r} has a name its ATS could never have")
    read = READERS.get(ats)
    return read(s) if read else []


# What reads one posting from its address, on a platform whose reader may leave it out: it searches, or skips titles.
ONE_POSTING = {"workday": ats_workday.posting, "smartrecruiters": ats_smartrecruiters.posting}
