"""Spot adverts that changed after they were reviewed or added to the tracker.

Job boards can't say what's new or edited since yesterday, and their posting dates
reset on reposts, so each reviewed advert's fingerprint (title, location, pay and text)
is stored in fingerprints.json, in your state folder. A reviewed listing whose fingerprint changes is
sent back to Claude; a tracked role whose advert changes gets an `advert_changed` date.
"""

from __future__ import annotations

from . import names, roles
from .job_boards import job_ids
from .listings import FEEDS, Job, fingerprint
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
            for j in js:  # every copy, so whichever one the gate keeps goes back to Claude
                j["edited"] = True
            edited.append(js[0])  # counted once
        else:
            fps[url] = now
    return edited


def stored(job: Job) -> dict[str, str]:
    """An advert's fingerprint as it is kept, with whose words it is of."""
    return {"fp": fingerprint(job), "date": today(), "of": "feed" if job["src"] in FEEDS else "employer"}


def compared(old: dict[str, str] | None, copies: list[Job]) -> tuple[dict[str, str], bool]:
    """What to keep of an advert that is there today, and whether it was edited since `old` was kept.

    A job feed can link to the employer's own address, in words of its own. So a fingerprint of theirs is compared with
    their copies alone, and one of a feed's gives way to the first copy of theirs. Up to 5.17.5 none said whose it was.

    One run can list the same advert more than once with slightly different text, so it only counts as edited when no
    copy matches. One that a reader now gives in another way is the same (read_before).
    """
    theirs = [j for j in copies if j["src"] not in FEEDS]
    now = stored((theirs or copies)[0])
    of = old.get("of") if old else None
    if old is None or read_before(old, copies) or (of == "feed" and theirs):
        return now, False
    beside = theirs if of == "employer" else copies
    return (now, True) if beside and old["fp"] not in {fingerprint(j) for j in beside} else (old, False)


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
            if at_the_feed := j.get("via_fingerprint"):  # the next run finds the feed's own copy at its link
                fps[j["via_url"]] = {"fp": at_the_feed, "date": today(), "of": "feed"}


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
        copies = by_url.get(url) or next((by_id[i] for i in job_ids(url) if i in by_id), [])
        if not copies:
            continue
        slot = f"tracked:{roles.name_of(p)}"
        fps[slot], edited = compared(fps.get(slot), copies)
        if edited:
            with roles.left_if_gone(cfg):
                change_field(p, "advert_changed", today())
                changed.append(roles.name_of(p))
    return changed
