"""Spot adverts that changed after they were reviewed or added to the tracker.

Job boards can't say what's new or edited since yesterday, and their posting dates
reset on reposts, so each reviewed advert's fingerprint (title, location, pay and text)
is stored in fingerprints.json, in your state folder. A reviewed listing whose fingerprint changes is
sent back to the AI; a tracked role whose advert changes gets an `advert_changed` date.
"""

from __future__ import annotations

import urllib.parse as up

from . import names, roles
from .job_boards import job_ids
from .listings import FEEDS, Job, fingerprint
from .saved_files import load_state, today, update_state
from .settings_file import Config
from .vault_files import change_field
from .yaml_text import frontmatter

SKIP_STATUS = (names.REJECTED, names.NOT_APPLYING)
EMPLOYER = "employer"  # whose words an advert on their own job board is in


def load() -> dict[str, dict[str, str]]:
    """Stored fingerprints, by advert URL and by tracked note."""
    fps: dict[str, dict[str, str]] = load_state("fingerprints.json", {})
    return fps


def save(fps: dict[str, dict[str, str]], loaded: dict[str, dict[str, str]]) -> None:
    """Store what changed in `fps` since it was `loaded`, merged into the file as it is now.

    A run holds its fingerprints for minutes while the AI reviews. Writing the whole copy back would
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
    reader gives for the first time (listings.once_read).
    """
    copies: dict[str, list[Job]] = {}
    for j in jobs:
        if j["url"] in seen and j.get("text"):  # no text usually means a detail fetch failed, not an edit
            copies.setdefault(j["url"], []).append(j)
    edited = []
    for url, js in copies.items():
        now, changed = compared(fps.get(url), js)
        if changed or (url not in fps and any(j.get("first_text") for j in js)):
            for j in js:  # every copy, so whichever one the gate keeps goes back to the AI
                j["edited"] = True
            edited.append(js[0])  # counted once
        else:
            fps[url] = now
    return edited


def whose(job: Job) -> str:
    """Whose words an advert is in: the job feed's, by its name, or the employer's."""
    return str(job["src"]) if job["src"] in FEEDS else EMPLOYER


def stored(job: Job) -> dict[str, str]:
    """An advert's fingerprint as it is kept, with whose words it is of."""
    return {"fp": fingerprint(job), "date": today(), "of": whose(job)}


def compared(old: dict[str, str] | None, copies: list[Job]) -> tuple[dict[str, str], bool]:
    """What to keep of an advert that is there today, and whether it was edited since `old` was kept.

    A job feed can link to the employer's own address, in words of its own. So a fingerprint is compared with the
    copies of the one whose words it is of, and a feed's gives way to the first copy of the employer's. Up to 5.17.5
    none said whose it was: a copy that matches does.

    One run can list the same advert more than once with slightly different text, so it only counts as edited when no
    copy matches. One that a reader now gives in another way is the same (read_before).
    """
    theirs = [j for j in copies if whose(j) == EMPLOYER]
    if old is None:
        return stored((theirs or copies)[0]), False
    matching = (whose(j) for j in (*theirs, *copies) if old["fp"] in (fingerprint(j), j.get("fingerprint_before")))
    of = old.get("of") or next(matching, "")
    if theirs and of not in ("", EMPLOYER):
        return stored(theirs[0]), False
    beside = [j for j in copies if whose(j) == of] if of else theirs or copies
    if not beside:
        return old, False
    if read_before(old, beside):
        return stored(beside[0]), False
    same = old["fp"] in {fingerprint(j) for j in beside}
    return (old | {"of": of}, False) if same else (stored(beside[0]), True)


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
            fps[j["url"]] = stored(j)
            # The next run finds the feed's own copy at its link, unless that is the employer's address
            if (at_the_feed := j.get("via_fingerprint")) and j["via_url"] != j["url"]:
                fps[j["via_url"]] = {"fp": at_the_feed, "date": today(), "of": j["via"]}


def mark_tracked(cfg: Config, jobs: list[Job], fps: dict[str, dict[str, str]]) -> list[str]:
    """Set advert_changed on tracked roles whose advert changed. Returns the note names."""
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
        copies, site = by_url.get(url, []), up.urlsplit(url).netloc
        # A feed's link to the employer's address can have more behind it. A number can be another job's on another site
        same_id = [j for i in sorted(job_ids(url)) for j in by_id.get(i, [])]
        copies = [*copies, *(j for j in same_id if not copies or up.urlsplit(j["url"]).netloc == site)]
        if not copies:
            continue
        slot = f"tracked:{roles.name_of(p)}"
        fps[slot], edited = compared(fps.get(slot), copies)
        if edited:
            with roles.left_if_gone(cfg):
                change_field(p, "advert_changed", today())
                changed.append(roles.name_of(p))
    return changed
