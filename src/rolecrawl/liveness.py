"""Check that roles you haven't applied for yet are still open.

A role is only marked Closed when its company's job board answered successfully on two
runs in a row and the job wasn't on it. A board that fails to answer never counts, so a
network blip can't close a role. Only the `listing` property of a note is changed.
"""

from __future__ import annotations

import re
from typing import Any

from . import roles
from .common import Config, Job, load_state, save_state

# Every status before you apply: these are the roles worth knowing have closed.
CHECKED = ("Shortlisted", "Generate", "Drafting", "Draft failed", "Ready to apply")
BOARD = [
    (r"jobs\.ashbyhq\.com/([^/?#]+)", "ashby"),
    (r"(?:job-boards|boards)(?:\.eu)?\.greenhouse\.io/([^/?#]+)", "greenhouse"),
    (r"jobs(?:\.eu)?\.lever\.co/([^/?#]+)", "lever"),
    (r"apply\.workable\.com/([^/?#]+)", "workable"),
    (r"([a-z0-9-]+)\.recruitee\.com", "recruitee"),
    (r"([a-z0-9-]+)\.pinpointhq\.com", "pinpoint"),
    (r"([a-z0-9-]+)\.jobs\.personio\.de", "personio"),
    (r"([a-z0-9-]+)\.careers\.hibob\.com", "hibob"),
    (r"([a-z0-9-]+\.wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([^/?#]+)", "workday"),
]
ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|\d{6,}|/j/[A-Z0-9]{6,}", re.I)


def slug_of(m: re.Match[str], ats: str) -> str:
    """Board slug from a URL match; Workday's is tenant/wdN/site, as in companies.json."""
    if ats == "workday":
        tenant, wd = m.group(1).split(".")
        return f"{tenant}/{wd}/{m.group(2)}"
    return m.group(1)


def job_ids(url: str) -> set[str]:
    """The job ids in an advert URL (UUIDs, long numbers), to find the job on its board."""
    return {m.group(0).lower() for m in ID.finditer(url or "")}


def frontmatter(text: str, field: str) -> str:
    """One frontmatter property of a note, unquoted, or "" if it isn't there."""
    m = re.search(rf'^{field}: "?(.*?)"?$', text.split("\n---", 1)[0], re.M)
    return m.group(1) if m else ""


def set_field(text: str, field: str, value: str | bool) -> str:
    """Set one frontmatter property, adding it if missing. Booleans are written bare, text quoted."""
    head, sep, body = text.partition("\n---")
    line = f"{field}: {str(value).lower()}" if isinstance(value, bool) else f'{field}: "{value}"'
    if re.search(rf"^{field}:", head, re.M):
        head = re.sub(rf"^{field}:.*$", line, head, flags=re.M)
    else:
        head += "\n" + line
    return head + sep + body


def tracked_boards(cfg: Config) -> list[dict[str, str]]:
    """Job boards of every role in the tracker, so their roles can always be checked."""
    out = []
    for p in roles.index_notes(cfg):
        url = frontmatter(p.read_text(), "advert")
        for pat, ats in BOARD:
            if m := re.search(pat, url, re.I):
                out.append({"ats": ats, "slug": slug_of(m, ats)})
                break
    return out


def check(cfg: Config, jobs: list[Job], health: dict[str, dict[str, Any]]) -> tuple[int, list[str]]:
    """Mark tracked roles Closed after two misses on a board that answered. Returns (checked, closed)."""
    live = {i for j in jobs for i in job_ids(j["url"])}
    ok_boards = {k.lower() for k, h in health.items() if h["ok"]}
    misses = load_state("missing.json", {})
    closed, checked = [], 0
    for p in roles.index_notes(cfg):
        text = p.read_text()
        if frontmatter(text, "status") not in CHECKED:
            continue
        url = frontmatter(text, "advert")
        board = next(
            (f"{ats}:{slug_of(m, ats)}".lower() for pat, ats in BOARD if (m := re.search(pat, url, re.I))), None
        )
        ids = job_ids(url)
        if not board or board not in ok_boards or not ids or board.startswith("workday:"):
            continue  # can't check this one today (Workday boards are only searched, not listed in full)
        checked += 1
        if ids & live:
            misses.pop(url, None)
            state = "Open"
        else:
            misses[url] = misses.get(url, 0) + 1
            state = "Closed" if misses[url] >= 2 else "Open"
        if frontmatter(text, "listing") != state:
            p.write_text(set_field(text, "listing", state))
            if state == "Closed":
                closed.append(roles.name_of(p))
    save_state("missing.json", misses)
    return checked, closed
