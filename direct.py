"""Point roles found on job boards at the employer's own posting.

Applying on the company's own careers page or ATS tends to get more replies than applying
through a job board, so for each board listing that passes the gate:

1. If the board's link is already the employer's ATS (Himalayas often links to Ashby or
   Greenhouse), keep it and remember that board.
2. Otherwise look for the company's board on the ATS types `collect.board` reads, by
   guessing slugs from the company name, and swap in the matching posting if one exists.
3. A board is added to companies.json only when it holds the same role, so the company's
   later roles come direct and a wrong guess (another company with the same slug) isn't.
4. A role with no direct posting keeps the board link and is marked `board_only`.

Failed lookups are cached for a week in state/direct_misses.json, so the same company
isn't probed every day.
"""

from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from collect import board
from common import HERE, Job, key, load_state, save_state
from liveness import BOARD, slug_of

log = logging.getLogger(__name__)

# Sources that are job boards or feeds, not an employer's own board.
BOARD_SOURCES = {"himalayas", "jobicy", "remotive", "wwr", "remoteok", "arbeitnow", "hn", "workable-search"}
PROBE_ATS = ("ashby", "greenhouse", "lever", "workable", "recruitee", "teamtailor", "personio", "pinpoint", "hibob")
MISS_DAYS = 7


def ats_of(url: str) -> dict | None:
    """The {ats, slug} board an advert URL belongs to, or None if it isn't a known ATS."""
    for pat, ats in BOARD:
        if m := re.search(pat, url or "", re.I):
            return {"ats": ats, "slug": slug_of(m, ats)}
    return None


def slug_guesses(company: str) -> list[str]:
    """Likely board slugs for a company name: savemyexams, save-my-exams, save."""
    words = re.findall(r"[a-z0-9]+", (company or "").lower())
    words = [w for w in words if w not in {"ltd", "limited", "inc", "llc", "plc", "gmbh", "the"}]
    if not words:
        return []
    guesses = ["".join(words), "-".join(words), words[0]]
    return list(dict.fromkeys(g for g in guesses if len(g) > 2))


def same_role(a: Job, b: Job) -> bool:
    """Whether two listings are the same role at the same company, by normalised title."""
    ta, tb = key(a).split("|", 1)[1], key(b).split("|", 1)[1]
    return bool(ta) and (ta == tb or ta in tb or tb in ta)


def find_direct(j: Job) -> tuple[Job | None, dict | None]:
    """The employer's own posting of a board listing, and the board it's on."""
    for slug in slug_guesses(j["co"]):
        for ats in PROBE_ATS:
            entry = {"ats": ats, "slug": slug}
            try:
                jobs = board(entry)
            except Exception:  # a guessed slug that doesn't exist is the normal case
                continue
            if not jobs:
                continue
            # Only trust a guessed slug if the same role is on it: "talent" is not Talent Journey.
            if match := next((d for d in jobs if same_role(j, d)), None):
                return match, entry
    return None, None


def resolve(jobs: list[Job], workers: int = 8) -> list[Job]:
    """Swap board listings for the employer's posting where there is one, in place.

    Returns the listings that are still board-only. Boards found along the way are added
    to companies.json.
    """
    misses: dict[str, str] = load_state("direct_misses.json", {})
    cutoff = (date.today() - timedelta(days=MISS_DAYS)).isoformat()
    misses = {k: v for k, v in misses.items() if v >= cutoff}
    found_boards: list[dict] = []
    todo = []
    for j in jobs:
        if j["src"] not in BOARD_SOURCES:
            continue
        if entry := ats_of(j["url"]):
            j["via"], j["direct"] = j["src"], True
            found_boards.append(entry)
        elif j["co"].lower() in misses:
            j["board_only"] = True
        else:
            todo.append(j)

    with ThreadPoolExecutor(workers) as ex:
        results = list(ex.map(find_direct, todo))
    for j, (match, entry) in zip(todo, results, strict=True):
        if entry:
            found_boards.append(entry)
        if match:
            log.info("direct posting for %s, %s: %s", j["co"], j["title"], match["url"])
            j.update(
                {k: match[k] or j[k] for k in ("url", "loc", "pay", "employment", "text", "date")},
                via=j["src"],
                src=entry["ats"],
                direct=True,
            )
        else:
            j["board_only"] = True
            misses[j["co"].lower()] = date.today().isoformat()
    save_state("direct_misses.json", misses)
    add_boards(found_boards)
    return [j for j in jobs if j.get("board_only")]


def add_boards(entries: list[dict]) -> int:
    """Add boards to companies.json if they aren't there yet. Returns how many were added."""
    path = HERE / "companies.json"
    companies = json.loads(path.read_text())
    have = {(c["ats"], c["slug"].lower()) for c in companies}
    new = []
    for e in entries:
        k = (e["ats"], e["slug"].lower())
        if k not in have:
            have.add(k)
            new.append({"ats": e["ats"], "slug": e["slug"]})
    if new:
        path.write_text(json.dumps(companies + new, indent=0))
        log.info("added %d boards to companies.json: %s", len(new), ", ".join(f"{e['ats']}:{e['slug']}" for e in new))
    return len(new)
