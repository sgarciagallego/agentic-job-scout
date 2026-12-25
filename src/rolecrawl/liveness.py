"""Check that roles you haven't applied for yet are still open.

A role is only marked Closed when its company's job board answered successfully on two
runs in a row and the job wasn't on it. A board that fails to answer never counts, so a
network blip can't close a role. Only the `listing` property of a note is changed.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

from . import names, roles
from .common import Config, Job, change_note, load_state, save_state

# Every status before you apply: these are the roles worth knowing have closed.
CHECKED = (names.SHORTLISTED, names.TO_DRAFT, names.DRAFTING, names.DRAFT_FAILED, names.READY_TO_APPLY)
# Each job board's address. A change here reaches tracked_boards, check and board_of, and through
# board_of also direct.resolve, run.watchlist_boards and how collect.advert reads one address.
BOARD = [
    (r"jobs\.ashbyhq\.com/([^/?#]+)", "ashby"),
    (r"(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/([^/?#]+)", "greenhouse"),
    (r"jobs(?:\.eu)?\.lever\.co/([^/?#]+)", "lever"),
    # Its short link (apply.workable.com/j/<code>), which is the one its list gives, names no company.
    (r"apply\.workable\.com/(?!j(?:/|$))([^/?#]+)", "workable"),
    (r"([a-z0-9-]+)\.recruitee\.com", "recruitee"),
    (r"([a-z0-9-]+)\.pinpointhq\.com", "pinpoint"),
    (r"([a-z0-9-]+)\.jobs\.personio\.de", "personio"),
    (r"([a-z0-9-]+)\.careers\.hibob\.com", "hibob"),
    (r"([a-z0-9-]+\.wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([^/?#]+)", "workday"),
    # jobs.smartrecruiters.com/<company>/<posting id>-<title>
    # Its one-click apply pages (jobs.smartrecruiters.com/oneclick-ui/company/<company>/...) name no company first.
    (r"jobs\.smartrecruiters\.com/(?!oneclick-ui/)([^/?#]+)", "smartrecruiters"),
    # <company>.teamtailor.com/jobs/<id>-<title>. Only the first label of the host, so a regional or mail host such
    # as <company>.na.teamtailor.com never reads as a company called "na"; Teamtailor's own sites are left out.
    (r"(?:^|//)(?!(?:www|app|api|docs|support|partner)\.)([a-z0-9-]+)\.teamtailor\.com(?=[/:?#]|$)", "teamtailor"),
    # <company>.breezy.hr/p/<id>-<title>; Breezy's own sites are left out.
    (r"(?:^|//)(?!(?:www|app|api|help|developer|resources)\.)([a-z0-9-]+)\.breezy\.hr(?=[/:?#]|$)", "breezy"),
]
EMPLOYER_PAGE = "Employer's own page"  # the label of that link in Index, where the advert's link is a feed's own
FOUND_ON = "Found on"  # the label of the job feed's link there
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
    for pat, ats in BOARD:
        if m := re.search(pat, url or "", re.I):
            return {"ats": ats, "slug": slug_of(m, ats)}
    return None


def job_ids(url: str) -> set[str]:
    """The job ids in an advert URL (UUIDs, long numbers), to find the job on its board."""
    return {m.group(0).lower() for m in ID.finditer(url or "")}


# A status that Obsidian saved as a list of one, as it does for a card you drag where `status` counts as a list
# (board-and-watcher.md, What the board relies on in Obsidian). With two there is no telling which you meant, so nothing
# more may be in the list, whatever blank lines and comments come before it. A comment of yours in it counts as more:
# set_field would take it away with the list.
LIST_OF_ONE = re.compile(
    r"""^status:[ \t]*\n[ \t]+-[ \t]+"?(.*?)"?[ \t]*$(?!(?:\n[ \t]*(?:#.*)?)*\n(?:[ \t]+\S|-))""", re.M
)


def frontmatter(text: str, field: str) -> str:
    """One frontmatter property of a note, unquoted, or "" if it isn't there. A status may also be a list of one."""
    top = text.split("\n---", 1)[0]
    m = re.search(rf'^{field}: "?(.*?)"?$', top, re.M)
    if field == "status" and not (m and m.group(1)):
        m = LIST_OF_ONE.search(top)
    return m.group(1) if m else ""


def set_field(text: str, field: str, value: str | bool | date) -> str:
    """Set one frontmatter property, adding it if missing. Booleans and dates are written bare, text quoted."""
    head, sep, body = text.partition("\n---")
    line = f"{field}: {str(value).lower()}" if isinstance(value, bool | date) else f'{field}: "{value}"'
    # The indented lines below it, when you or an editor wrapped the old value, go with it: they would join the new one
    whole = rf"(?m)^{field}:.*(?:\n(?:[ \t]*\n)*[ \t]+\S.*)*$"
    if re.search(whole, head):
        head = re.sub(whole, lambda _: line, head)
    else:
        head += "\n" + line
    return head + sep + body


def change_field(note: Path, field: str, value: str | bool) -> None:
    """Set one property in a note as it is now, so no other change to it is lost."""
    change_note(note, lambda text: set_field(text, field, value))


def employer_page(text: str) -> str:
    """The employer's own page an Index note shows beside its advert's link, or "" (publish.index_links)."""
    return _shown_link(text, EMPLOYER_PAGE)


def found_on(text: str) -> str:
    """The job feed's link that an Index note shows for an advert found there, or "" (publish.index_links)."""
    return _shown_link(text, FOUND_ON)


def _shown_link(text: str, label: str) -> str:
    """The link with this label in what an Index note says of the advert, or "".

    It is in the line of links that opens the note, which rolecrawl alone wrote. A note from before decision 0067 has it
    under "Details", and one from before decision 0039 under "Before you apply".
    """
    top, found = roles.sections(text)
    links = next((line for line in top.split("\n---\n")[-1].splitlines() if line.startswith("[[")), "")
    if m := re.search(rf" · \[{label}(?: [^\]]*)?\]\(<([^>\s]+)>\)", links):
        return m.group(1)
    shown = "\n".join(found.get(h, "") for h in (roles.DETAILS, roles.BEFORE))
    m = re.search(rf"^- \*\*{label}:\*\* \[[^\]]*\]\(<?([^>)\s]+)", shown, re.M)
    return m.group(1) if m else ""


def tracked_boards(cfg: Config) -> list[dict[str, str]]:
    """Job boards of every role in the tracker, so their roles can always be checked."""
    out = []
    for _, text in roles.read_notes(cfg):
        if entry := board_of(employer_page(text) or frontmatter(text, names.ADVERT.key)):
            out.append(entry)
    return out


def check(cfg: Config, jobs: list[Job], health: dict[str, dict[str, Any]]) -> tuple[int, list[str]]:
    """Mark tracked roles Closed after two misses on a board that answered. Returns (checked, closed)."""
    live = {i for j in jobs for i in job_ids(j["url"])}
    # One advert that could not be read may be the role's own, so that board proves nothing today
    ok_boards = {k.lower() for k, h in health.items() if h["ok"] and not h.get("left_out")}
    misses = load_state("missing.json", {})
    closed, checked = [], 0
    for p, text in roles.read_notes(cfg):
        if names.current(frontmatter(text, "status")) not in CHECKED:
            continue
        url = employer_page(text) or frontmatter(text, names.ADVERT.key)
        entry = board_of(url)
        board = f"{entry['ats']}:{entry['slug']}".lower() if entry else None
        ids = job_ids(url)
        if not board or board not in ok_boards or not ids or board.startswith(PARTIAL):
            continue  # can't check this one today: the board was down, or its reader lists only some roles
        checked += 1
        if ids & live:
            misses.pop(url, None)
            state = "Open"
        else:
            misses[url] = misses.get(url, 0) + 1
            state = "Closed" if misses[url] >= 2 else "Open"
        if frontmatter(text, "listing") != state:
            with roles.left_if_gone(cfg):
                change_field(p, "listing", state)
                if state == "Closed":
                    closed.append(roles.name_of(p))
    save_state("missing.json", misses)
    return checked, closed
