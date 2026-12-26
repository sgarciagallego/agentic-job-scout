"""Check that roles you haven't applied for yet are still open.

A role is only marked Closed when its company's job board answered successfully on two
runs in a row and the job wasn't on it. A board that fails to answer never counts, so a
network blip can't close a role. Only the `listing` property of a note is changed.
"""

from __future__ import annotations

import re
from typing import Any

from . import job_boards, names, roles, vault_files, yaml_text
from .listings import Job
from .saved_files import load_state, save_state
from .settings_file import Config

# Every status before you apply: these are the roles worth knowing have closed.
CHECKED = (names.SHORTLISTED, names.TO_DRAFT, names.DRAFTING, names.DRAFT_FAILED, names.READY_TO_APPLY)
EMPLOYER_PAGE = "Employer's own page"  # the label of that link in Index, where the advert's link is a feed's own
FOUND_ON = "Found on"  # the label of the job feed's link there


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
        if entry := job_boards.board_of(employer_page(text) or yaml_text.frontmatter(text, names.ADVERT.key)):
            out.append(entry)
    return out


def check(cfg: Config, jobs: list[Job], health: dict[str, dict[str, Any]]) -> tuple[int, list[str]]:
    """Mark tracked roles Closed after two misses on a board that answered. Returns (checked, closed)."""
    live = {i for j in jobs for i in job_boards.job_ids(j["url"])}
    # One advert that could not be read may be the role's own, so that board proves nothing today
    ok_boards = {k.lower() for k, h in health.items() if h["ok"] and not h.get("left_out")}
    misses = load_state("missing.json", {})
    closed, checked = [], 0
    for p, text in roles.read_notes(cfg):
        if names.current(yaml_text.frontmatter(text, "status")) not in CHECKED:
            continue
        url = employer_page(text) or yaml_text.frontmatter(text, names.ADVERT.key)
        entry = job_boards.board_of(url)
        board = f"{entry['ats']}:{entry['slug']}".lower() if entry else None
        ids = job_boards.job_ids(url)
        if not board or board not in ok_boards or not ids or board.startswith(job_boards.PARTIAL):
            continue  # can't check this one today: the board was down, or its reader lists only some roles
        checked += 1
        if ids & live:
            misses.pop(url, None)
            state = "Open"
        else:
            misses[url] = misses.get(url, 0) + 1
            state = "Closed" if misses[url] >= 2 else "Open"
        if yaml_text.frontmatter(text, "listing") != state:
            with roles.left_if_gone(cfg):
                vault_files.change_field(p, "listing", state)
                if state == "Closed":
                    closed.append(roles.name_of(p))
    save_state("missing.json", misses)
    return checked, closed
