"""Spot adverts that changed after they were reviewed or added to the tracker.

Job boards can't say what's new or edited since yesterday, and their posting dates
reset on reposts, so each reviewed advert's fingerprint (title, location, pay and text)
is stored in fingerprints.json, in your state folder. A reviewed listing whose fingerprint changes is
sent back to Claude; a tracked role whose advert changes gets an `advert_changed` date.
"""

from __future__ import annotations

from . import names, roles
from .job_boards import job_ids
from .listings import Job, fingerprint
from .saved_files import load_state, today, update_state
from .settings_file import Config
from .vault_files import change_field
from .yaml_text import frontmatter

SKIP_STATUS = (names.REJECTED, names.NOT_APPLYING)


def load() -> dict[str, dict[str, str]]:
    """Stored fingerprints, by advert URL and by tracked note."""
    fps: dict[str, dict[str, str]] = load_state("fingerprints.json", {})
    return fps


def save(fps: dict[str, dict[str, str]], loaded: dict[str, dict[str, str]]) -> None:
    """Store what changed in `fps` since it was `loaded`, merged into the file as it is now.

    A run holds its fingerprints for minutes while Claude reviews. Writing the whole copy back would
    undo what another process stored meanwhile, so only the entries this one added, changed or
    removed are applied, under the state lock.
    """
    changed = {url: fp for url, fp in fps.items() if loaded.get(url) != fp}
    removed = loaded.keys() - fps.keys()

    def merge(now: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
        return {url: fp for url, fp in now.items() if url not in removed} | changed

    update_state("fingerprints.json", merge, {})


def flag_edited(jobs: list[Job], seen: set[str], fps: dict[str, dict[str, str]]) -> list[Job]:
    """Mark reviewed listings whose advert changed, so the gate lets them through again.

    A reviewed listing with no stored fingerprint just gets one (nothing to compare yet), but for one whose text its
    reader gives for the first time (listings.once_read). So does one that is the
    same advert, read in another way (read_before). One run can list the same URL more than once with slightly
    different text, so an advert only counts as edited when none of today's copies matches the stored fingerprint.
    """
    copies: dict[str, list[Job]] = {}
    for j in jobs:
        if j["url"] in seen and j.get("text"):  # no text usually means a detail fetch failed, not an edit
            copies.setdefault(j["url"], []).append(j)
    edited = []
    for url, js in copies.items():
        prints = {fingerprint(j) for j in js}
        old = fps.get(url)
        first_text = old is None and any(j.get("first_text") for j in js)
        if not first_text and (old is None or read_before(old, js)):
            fps[url] = {"fp": fingerprint(js[0]), "date": today()}
        elif old is None or old["fp"] not in prints:
            for j in js:  # every copy, so whichever one the gate keeps goes back to Claude
                j["edited"] = True
            edited.append(js[0])  # counted once
    return edited


def read_before(old: dict[str, str], copies: list[Job]) -> bool:
    """Whether an advert has the stored fingerprint only as the last version read it (listings.once_read).

    Then its reader has changed and the advert has not.
    """
    return old["fp"] in {j.get("fingerprint_before") for j in copies} - {fingerprint(j) for j in copies}


def set_aside(job: Job) -> bool:
    """Whether the AI has declined this advert in two runs. No later run asks about it, unless the advert changes."""
    return int(job.get("times_declined") or 0) > 1


def remember(batch: list[Job], fps: dict[str, dict[str, str]]) -> None:
    """Store the fingerprint of every listing that is done with: reviewed, or set aside. An error is tried again."""
    for j in batch:
        if (j["verdict"].get("decision") != "error" or set_aside(j)) and j.get("text"):
            fps[j["url"]] = {"fp": fingerprint(j), "date": today()}


def mark_tracked(cfg: Config, jobs: list[Job], fps: dict[str, dict[str, str]]) -> list[str]:
    """Set advert_changed on tracked roles whose advert changed. Returns the note names.

    Like flag_edited, a role only counts as changed when none of today's copies of its advert
    matches the stored fingerprint.
    """
    by_url: dict[str, list[Job]] = {}
    by_id: dict[str, list[Job]] = {}
    for j in jobs:
        if j.get("text"):  # no text usually means a detail fetch failed, not an edit
            by_url.setdefault(j["url"], []).append(j)
            for i in job_ids(j["url"]):
                by_id.setdefault(i, []).append(j)
    changed = []
    for p, text in roles.read_notes(cfg):
        if frontmatter(text, "status") in SKIP_STATUS:
            continue
        url = frontmatter(text, names.ADVERT.key)
        copies = by_url.get(url) or next((by_id[i] for i in job_ids(url) if i in by_id), [])
        if not copies:
            continue
        prints = {fingerprint(j) for j in copies}
        slot = f"tracked:{roles.name_of(p)}"
        old = fps.get(slot)
        if old and old["fp"] in prints:
            continue
        fps[slot] = {"fp": fingerprint(copies[0]), "date": today()}
        if old and not read_before(old, copies):
            with roles.left_if_gone(cfg):
                change_field(p, "advert_changed", today())
                changed.append(roles.name_of(p))
    return changed
