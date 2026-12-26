"""Company job boards: which one an address is on, what its slug may hold, and the two lists of them."""

from __future__ import annotations

import json
import re
from typing import Any

from . import files, saved_files

# The company job boards each run reads in full: a shared starting list that ships with the code,
# plus the boards your own runs found, because they follow your job titles (companies.json in saved_files.DATA).
COMPANIES = files.SHIPPED / "data" / "companies.json"
# What a board's slug may hold on each ATS. A slug is put into the board's address, so anything else could point a
# fetch at another host or path: "x.example/?" in https://{slug}.recruitee.com/api/offers/ reaches x.example. Each
# pattern fits the place its reader puts the slug, and every entry in the shipped list and the career-ops registry.
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"  # a host name's first label: <slug>.recruitee.com
_SEGMENT = r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}"  # one path segment, never "." or "..": jobs.ashbyhq.com/<slug>
SLUGS = {
    **dict.fromkeys(("greenhouse", "ashby", "lever", "workable", "smartrecruiters"), re.compile(_SEGMENT)),
    **dict.fromkeys(("recruitee", "pinpoint", "personio", "hibob", "teamtailor", "breezy"), re.compile(_LABEL)),
    "workday": re.compile(rf"{_LABEL}/wd[0-9]{{1,3}}/[A-Za-z0-9_-]{{1,100}}"),  # tenant/wdN/site
}


def slug_ok(entry: dict[str, Any]) -> bool:
    """Whether a board's slug is one its ATS can have, so its address stays on that ATS's own host."""
    pattern = SLUGS.get(str(entry.get("ats", "")))
    slug = entry.get("slug")
    return bool(pattern and isinstance(slug, str) and pattern.fullmatch(slug))


def board_key(entry: dict[str, Any]) -> tuple[str, str]:
    """A board's identity: its ATS and its slug, ignoring case."""
    return entry["ats"], entry["slug"].lower()


def whole(mine: list[Any]) -> list[dict[str, Any]]:
    """Your own list as it is, or a stop that says which entry names no board. People add to it by hand."""
    for n, e in enumerate(mine, 1):
        if not (isinstance(e, dict) and all(isinstance(e.get(part), str) for part in ("ats", "slug"))):
            where = f" in entry {n}, which needs an ats and a slug in quotes,"
            raise saved_files.DamagedError(saved_files.saved("companies.json"), where)
    return mine


def load_companies() -> list[dict[str, str]]:
    """Every board to read: the shipped list, then the ones your runs added, without repeats."""
    shipped = json.loads(COMPANIES.read_text(encoding="utf-8")) if COMPANIES.exists() else []
    out: dict[tuple[str, str], dict[str, str]] = {}
    for e in shipped + whole(saved_files.load_state("companies.json", [])):
        out.setdefault(board_key(e), e)
    return list(out.values())


def readable(entry: dict[str, str]) -> bool:
    """Whether ats.board can read this board at all, by its platform and its slug."""
    return entry["ats"] == "careers" or slug_ok(entry)


def never_read() -> list[str]:
    """The boards in your own list that no run can read: on a platform it does not know, or with a slug none has there."""
    mine = whole(saved_files.load_state("companies.json", []))
    return [f"{e['ats']}/{e['slug']}" for e in mine if not readable(e)]


def add_companies(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add boards to your own companies.json (in DATA) unless either list has them already. Returns the ones added.

    A board whose slug its ATS could never have (`slug_ok`) is left out, so it never becomes an address.
    """
    new: list[dict[str, Any]] = []

    def add(mine: list[dict[str, Any]]) -> list[dict[str, Any]]:
        shipped = json.loads(COMPANIES.read_text(encoding="utf-8")) if COMPANIES.exists() else []
        have = {board_key(e) for e in shipped + whole(mine)}
        for e in filter(slug_ok, entries):
            if board_key(e) not in have:
                have.add(board_key(e))
                new.append(e)
        return mine + new

    saved_files.update_state("companies.json", add, [])
    return new


# Each job board's address, from its host on. A change here reaches board_of, and through it liveness.tracked_boards,
# liveness.check, direct.resolve, run.watchlist_boards, how one_advert.advert reads one address, and the name that init
# finds in one.
BOARD = [
    (r"jobs\.ashbyhq\.com/([^/?#]+)", "ashby"),
    (r"(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/([^/?#]+)", "greenhouse"),
    (r"jobs(?:\.eu)?\.lever\.co/([^/?#]+)", "lever"),
    # Its short link (apply.workable.com/j/<code>), which is the one its list gives, names no company.
    (r"apply\.workable\.com/(?!j(?:/|$))([^/?#]+)", "workable"),
    (r"([a-z0-9-]+)\.recruitee\.com(?=[/:?#]|$)", "recruitee"),
    (r"([a-z0-9-]+)\.pinpointhq\.com(?=[/:?#]|$)", "pinpoint"),
    (r"([a-z0-9-]+)\.jobs\.personio\.de(?=[/:?#]|$)", "personio"),
    (r"([a-z0-9-]+)\.careers\.hibob\.com(?=[/:?#]|$)", "hibob"),
    (r"([a-z0-9-]+\.wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([^/?#]+)", "workday"),
    # jobs.smartrecruiters.com/<company>/<posting id>-<title>
    # Its one-click apply pages (jobs.smartrecruiters.com/oneclick-ui/company/<company>/...) name no company first.
    (r"jobs\.smartrecruiters\.com/(?!oneclick-ui/)([^/?#]+)", "smartrecruiters"),
    # <company>.teamtailor.com/jobs/<id>-<title>. Only the first label of the host, so a regional or mail host such
    # as <company>.na.teamtailor.com never reads as a company called "na"; Teamtailor's own sites are left out.
    (r"(?!(?:app|api|docs|support|partner)\.)([a-z0-9-]+)\.teamtailor\.com(?=[/:?#]|$)", "teamtailor"),
    # <company>.breezy.hr/p/<id>-<title>; Breezy's own sites are left out.
    (r"(?!(?:app|api|help|developer|resources)\.)([a-z0-9-]+)\.breezy\.hr(?=[/:?#]|$)", "breezy"),
]
# Boards whose reader lists only some roles, so a role missing from them proves nothing: Workday is only
# searched, and SmartRecruiters' reader skips titles outside your job_titles.
PARTIAL = ("workday:", "smartrecruiters:")
ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|\d{6,}|/j/[A-Z0-9]{6,}", re.I)


def slug_of(m: re.Match[str], ats: str) -> str:
    """Board slug from a URL match; Workday's is tenant/wdN/site, as in companies.json."""
    if ats == "workday":
        tenant, wd = m.group(1).split(".")
        return f"{tenant}/{wd}/{m.group(2)}"
    return m.group(1)


def board_of(url: str) -> dict[str, str] | None:
    """The {ats, slug} job board an advert's address belongs to, or None when it is on no board rolecrawl reads."""
    # From the start of the host alone: evil.example/jobs.ashbyhq.com/acme is no page of Ashby's
    address = re.sub(r"\A(?:(?:https?:)?//)?(?:www\.)?", "", (url or "").strip("'\"<> \t\r\n"), flags=re.I)
    for pat, ats in BOARD:
        if m := re.match(pat, address, re.I):
            return {"ats": ats, "slug": slug_of(m, ats)}
    return None


def job_ids(url: str) -> set[str]:
    """The job ids in an advert URL (UUIDs, long numbers), to find the job on its board."""
    return {m.group(0).lower() for m in ID.finditer(url or "")}
