"""Stage 5, publish: write each approved role as a folder of notes the Bases tracker shows.

Each role gets Index.md (the tracker's note), Ad.md, Company.md and Application.md in its
own folder (see roles.py). New roles arrive with status "Shortlisted", or "To draft" when
added by hand with --draft (see add.py).
Existing notes are never overwritten, so statuses and notes you've edited stay as they are.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from . import ai, cards, common, files, gate, names, reasons, roles, settings, status, ui, yaml_text
from . import notify as alerts
from .changes import set_aside
from .common import Config, Job, key, locked, note_lock, today
from .liveness import EMPLOYER_PAGE, FOUND_ON, employer_page, frontmatter
from .notify import desktop
from .settings import matcher, title_matcher
from .status import save_status, status_lines

log = logging.getLogger(__name__)

# Every role note's properties, in this order: the ones you edit first, then what the role is, then the rest
# (decision 0039). Notes from the older one-file layout are moved into folders by ./rolecrawl migrate, which
# keeps their properties as they are.
PROPERTIES = [
    "status", names.MOTIVATION.key, names.DEALBREAKER.key, "applied",  # yours to edit
    "company", "role", "location", "advert",                      # the role
    "pay_min", "pay_max", "pay_advertised", "pay_basis",         # pay, a year, in your currency
    "skills", "values", "confidence", "employment",              # fit and terms
    "closes", "listing", "advert_changed", "found", "source",    # the advert
]  # fmt: skip
# Properties a note gets only once there is something to say: changes.mark_tracked adds this one.
WHEN_KNOWN = {"advert_changed"}
DATES = {"found", "closes", "applied", "advert_changed"}
RATINGS = ("High", "Medium", "Low")
BY_HAND = "by hand"  # the Index's source for a role you added (add.py); calibrate.py counts these apart
# What the tracker shows for where a role can be done from, when the review gave only its remote value.
LOCATION_LABELS = {"Worldwide": "Remote, worldwide", "Unclear": "Remote, country not stated"}


def frontmatter_block(props: dict[str, Any]) -> list[str]:
    """YAML frontmatter lines for a role note, every property in PROPERTIES order.

    Text is JSON-quoted, numbers and booleans bare, dates bare (YYYY-MM-DD), and a
    missing value is left empty so the property still shows in Obsidian, unless it is in WHEN_KNOWN.
    """
    lines = ["---"]
    for k in PROPERTIES:
        v = props.get(k)
        if v is None and k in WHEN_KNOWN:
            continue
        if v is None or (v == "" and k in DATES):
            lines.append(f"{k}:")
        elif isinstance(v, bool):
            lines.append(f"{k}: {str(v).lower()}")
        elif isinstance(v, int) or k in DATES:
            lines.append(f"{k}: {v}")
        else:
            # Templater reads a note's whole text, properties too: "<%" is broken up wherever it came from
            lines.append(f"{k}: {json.dumps(str(v).replace('<%', '<\\%'), ensure_ascii=False)}")
    return [*lines, "---", ""]


@dataclass(frozen=True)
class Role:
    """One tracked role, as its Index note held it when read: a snapshot, never written back."""

    index: Path  # the role's Index.md
    archived: bool  # whether its folder is in Archive/
    text: str  # the Index note's text

    @property
    def name(self) -> str:
        """The role's name: its folder's."""
        return roles.name_of(self.index)

    def get(self, key: str) -> str:
        """One property as the pipeline reads it (liveness.frontmatter): the text after `key: `.

        One optional double quote is dropped at each end. Single quotes and JSON escapes are kept as written.
        A `status` that Obsidian saved as a list of one is read from the line below, as that status.
        """
        return frontmatter(self.text, key)

    def value(self, key: str) -> str:
        """One property as a person reads it in Obsidian, for the CSV export (files.md, CSV export).

        As yaml_text.read gives it, on one line however it was written. What that cannot read for certain is
        what the pipeline reads (Role.get), or every line of it as it was typed when there are several.
        """
        said = yaml_text.read(self.text, key)
        if said is not None:
            return said
        lines = yaml_text.as_written(self.text, key)
        return " ".join(lines) if len(lines) > 1 else self.get(key) or "".join(lines)

    @property
    def dealbreaker(self) -> str:
        """Why you decided against the role, under the property's name or its earlier one, or both when they differ."""
        return both_reasons(self.value(names.DEALBREAKER.key), self.value(names.WHY_NOT))


def both_reasons(said: str, earlier: str) -> str:
    """Two reasons on one line, or the first alone when it already says the second."""
    return said if not earlier or f"; {earlier}; " in f"; {said}; " else "; ".join(filter(None, (said, earlier)))


def tracked_roles(
    cfg: Config, archived: bool = True, *, on_error: Callable[[Path, BaseException], None] | None = None
) -> Iterator[Role]:
    """Every tracked role, in Roles/ by folder name, then with `archived` in Archive/ by folder name.

    Each Index note is read only when it is reached, so a caller that stops early reads no further. A note
    that cannot be read (OSError, files.NotTextError, or files.InCloud for one only in the cloud) is raised, or with
    `on_error` passed to it and skipped. So a note never counts as empty, and a role is never tracked twice.
    Only the export passes `on_error`.

    Two readers keep to liveness.frontmatter: liveness.py, which this module imports, so the reverse would be a
    cycle, and changes.mark_tracked, which reads a note and writes it in one step.
    """
    archive = roles.archive_dir(cfg)
    for p, text in roles.read_notes(cfg, archived, on_error):
        yield Role(p, archive in p.parents, text)


def known_roles(cfg: Config) -> set[str]:
    """Company|title keys and advert URLs of every role already in the vault, archived ones included.

    A role whose advert's link is a feed's own is known by the employer's page too.

    A role you passed on stays known, so it isn't added again when its advert is edited.
    """
    known = set()
    for r in tracked_roles(cfg):
        known.add(key({"co": r.get("company"), "title": r.get("role")}))
        if advert := r.get(names.ADVERT.key):
            known.add(advert)
        if page := employer_page(r.text):
            known.add(page)
    return known


def tracked_as(cfg: Config, job: Job, addresses: tuple[str, ...] = ()) -> Path | None:
    """The Index note of the role already tracked for this listing, archived ones included, or None.

    Matched as known_roles matches: by the listing's address, any of `addresses` (such as the one you
    typed), or its company and title. A folder of the same name counts too, as write_note would refuse it.
    """
    wanted = {job["url"], key(job), *(a for a in (*addresses, job.get("employer_page")) if a)}
    for r in tracked_roles(cfg):
        links = {r.get(names.ADVERT.key), employer_page(r.text)}
        if links & wanted or key({"co": r.get("company"), "title": r.get("role")}) in wanted:
            return r.index
    same_name: Path = cfg["roles_dir"] / note_name(job) / f"{roles.INDEX}.md"
    return same_name if same_name.exists() else None


def advert_name(name: str, advert: str, url: str) -> str:
    """An employer's name when the advert holds it word for word, or its link does, else "".

    The review writes the names it gives, and it has read your evidence, which an advert could make it copy.
    So a name of its own never names a role, as research sends that name to calls with web tools. Case and
    spacing may differ. In a link, anything but letters and digits may stand between the words, or nothing.
    """
    words = name.split()
    if not words:
        return ""
    text = re.search(rf"(?<!\w){r'\s+'.join(map(re.escape, words))}(?!\w)", advert, re.I)
    link = re.search(rf"(?<![^\W_]){r'[\W_]*'.join(re.findall(r'[^\W_]+', name)) or '$^'}(?![^\W_])", url, re.I)
    return name if text or link else ""


# What a review writes when the advert names no employer. An advert can hold the same words about something else.
NO_NAME = re.compile(
    r"\W*(?:not (?:stated|given|named|known|specified|provided|disclosed)|none|unknown|n/?a|confidential)?\W*", re.I
)
SHORTEST_START = 4  # letters of a name that a board's ID may start with: "go" would match "goodco" by accident


def host_of(url: str) -> str:
    """A link's host without its "www.", or "" for a link that cannot be read."""
    try:
        return (urlsplit(url).hostname or "").removeprefix("www.")
    except ValueError:
        return ""


def company_of(job: Job) -> str:
    """The company's name from Claude's review when the advert has it too, or the name the advert was collected under.

    The collected name counts with the link: a job board's ID, "acmehealth", lets the review's "Acme Health" through,
    and so does one that starts with it, "acmehealthhq". With no name at all, it is the link's host.
    """
    claimed, co = str((job.get("verdict") or {}).get("company_name") or ""), str(job["co"])
    if NO_NAME.fullmatch(claimed):
        claimed = ""
    letters, board = ("".join(re.findall(r"[^\W_]+", x)).lower() for x in (claimed, co))
    if len(letters) >= SHORTEST_START and board.startswith(letters):
        return claimed
    return (
        advert_name(claimed, job.get("text") or "", f"{job['url']} {co}")
        or co
        or host_of(job["url"])
        or str(job["src"])
    )


def note_name(job: Job) -> str:
    """The role's folder name: "Company, Title - Location" (see roles.folder_name)."""
    return roles.folder_name(company_of(job), job["title"], roles.where_label((job.get("verdict") or {}).get("remote")))


def location_of(job: Job) -> str:
    """Where the role can be done from, in a few words: the review's own wording, or one built from its remote value."""
    v = job.get("verdict") or {}
    if v.get("location"):
        return str(v["location"])
    remote = v.get("remote") or "Unclear"
    return LOCATION_LABELS.get(remote, f"Remote, {remote}")


def values_of(job: Job) -> tuple[str, str]:
    """The values rating and its reason: from the research when it rated them, otherwise from the review.

    The research has read the company's own pages, where the review has only the advert.
    """
    r, v = job.get("research") or {}, job.get("verdict") or {}
    if r.get("values_fit") in RATINGS:
        return r["values_fit"], str(r.get("values_why") or "")
    return (v["values"] if v.get("values") in RATINGS else ""), str(v.get("values_why") or "")


def a_date(value: Any) -> str | None:
    """A YYYY-MM-DD date, or None for anything else."""
    return value if isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}$", value) else None


def bullets(text: str) -> str:
    """A run of points separated by semicolons as a list, one point a line."""
    points = [p.strip().rstrip(".") for p in re.split(r";\s+|\n+", text or "") if p.strip()]
    return "\n".join(f"- {p[0].upper()}{p[1:]}" for p in points)


def by_hand_points(job: Job) -> list[str]:
    """The points a role you added by hand starts "Before you apply" with: what a run would have held against it.

    Built from fixed words and the reasons add.py gave, each naming its setting, so nothing
    Claude wrote reads as the tool's own statement.
    """
    points = []
    if why := job.get("left_out_because") if job.get("by_hand") else None:
        points.append(f"**Added by hand:** A run would have left this out: {'; '.join(why)}.")
    if job.get("by_hand") and job.get("location_unchecked"):
        points.append("**Location rules:** The location rules were not checked: the advert gives no location.")
    return points


def listed(points: list[str]) -> str:
    """Points as a Markdown list."""
    return "\n".join(f"- {x}" for x in points)


def before_you_apply(job: Job) -> str:
    """Index's "Before you apply" section: only what you must check or do, one point a line, or "" for nothing."""
    v = job["verdict"]
    points = by_hand_points(job)
    if v.get("open_to_home") == "Not stated":
        doubt = f" ({job['where_doubt']})" if job.get("where_doubt") else ""
        points.append(
            f"**Location:** the advert never says which countries it's open to{doubt}. Confirm before applying."
        )
    if v.get("eligibility_note"):
        points.append(f"**Terms:** {v['eligibility_note']}")
    if (job.get("pay_info") or {}).get("check"):
        points.append(f"**Pay:** {job['pay_info']['check']} Check it before applying.")
    if job.get("via") and job.get("employer_page"):
        points.append(f"**Apply through:** the advert link, as the terms of {job['via']} ask.")
    elif job.get("board_only") and not job.get("via"):
        points.append(
            f"**Employer's advert:** this one is on {job['src']} only. None was found on the employer's own careers "
            "page: look for it before applying. It is the original, and shows whether the job is still open."
            + (
                f" They seem to post on {job['platform']}, which the pipeline has no reader for yet."
                if job.get("platform")
                else ""
            )
        )
    if job.get("age") and job["age"] > 90:
        points.append(
            f"**Advert age:** posted {job['age']} days ago. An advert open this long may be filled, or "
            "never have been for one opening. Check that it is live before you apply."
        )
    for check in re.split(r";\s+", v.get("would_change") or ""):
        # The location question is already the first point when the advert doesn't say.
        if check.strip() and not (v.get("open_to_home") == "Not stated" and "applicants in" in check):
            points.append(f"**Check:** {check.strip().rstrip('.')}.")
    return listed(points)


def details(job: Job) -> str:
    """Index's Details section: how the pay was worked out, where the advert was found, and other background."""
    v = job["verdict"]
    points = [f"**Pay:** {job['pay_info']['detail']}"]
    if v.get("location_evidence") and v.get("open_to_home") != "Not stated":
        points.append(f'**Location:** the advert says "{v["location_evidence"]}".')
    if job.get("years") is not None:
        points.append(f"**Years asked:** {job['years']}")
    if posted := a_date(job.get("date")):
        points.append(f"**Posted:** {posted}")
    if job.get("via"):
        found = f"[{job['via']}]({md_url(job['via_url'])})" if job.get("via_url") else job["via"]
        if page := job.get("employer_page"):
            points.append(f"**{FOUND_ON}:** {found}")
            points.append(
                f"**{EMPLOYER_PAGE}:** [{job['text_from']}]({md_url(page)}). The advert's text is from there."
            )
        else:
            points.append(f"**{FOUND_ON}:** {found}. The advert link leads to the employer's own page.")
    if job.get("edited"):
        points.append(
            f"**Advert edited:** reviewed again on {today()} because the advert changed after an earlier review."
        )
    if job.get("by_hand") and not job.get("left_out_because"):
        points.append("**Added by hand:** A run would have added it too.")
    if job.get("by_hand") and job.get("off_board"):
        points.append(
            "**Later runs:** Its company's adverts are not on a job board rolecrawl reads. "
            "Add its careers page to `watchlist` to have it checked every run."
        )
    return listed(points)


# Under Fit in each new role's Index note. The words are the review prompt's, so that both say the same.
WHAT_RATINGS_MEAN = (
    "Skills are High when the core of the job is your proven strengths. They are Medium when it is your field, with one "
    "or more small gaps, and Low when something it must have is missing. "
    f"[What the ratings mean]({ui.PAGES}how-it-works.md#skills-fit-on-skills-alone)"
)


def index_body(job: Job) -> dict[str, str]:
    """Index.md's sections, in order (see roles.py). Each fact is said once; values are in the properties.

    A section with nothing to say is left out. My notes is always there, and last.
    """
    v = job["verdict"]
    rating, why = values_of(job)
    fit = [f"- **Skills ({v['skills_fit']}):** {v['reason']}"]
    fit.append(f"- **Values ({rating}):** {why or 'No reason given.'}" if rating else "- **Values:** not rated.")
    fit += [f"- **Gap:** {gap.removeprefix('- ')}" for gap in bullets(v["gaps"]).splitlines() if not roles.nothing(gap)]
    facts = roles.company_facts(job.get("research") or {})
    # Claude's words, steered by the advert: nothing in them may load, run or start a section (roles.inert)
    body = {
        roles.SUMMARY: "\n\n".join(filter(None, (roles.inert(v["what_they_do"]), facts))),
        roles.FIT: f"{roles.inert(chr(10).join(fit))}\n\n{WHAT_RATINGS_MEAN}",
        roles.BEFORE: roles.inert(before_you_apply(job)),
        roles.DETAILS: roles.inert(details(job)),
    }
    return {h: text for h, text in body.items() if text.strip()} | {roles.MY_NOTES: roles.YOUR_NOTES}


def write_note(job: Job, cfg: Config, status: str = names.SHORTLISTED) -> Path | None:
    """Write a new role's folder, with its Index.md at `status`. None if it already exists.

    Returns the Index.md path. Each file is written once: every write is a new revision for
    sync tools such as Obsidian LiveSync. A role added by hand has `source` "by hand" in its
    Index; its Ad note keeps where the advert was read from.
    """
    name = note_name(job)
    folder: Path = cfg["roles_dir"] / name
    # Windows with long paths off: stop before any write, never with half a folder written
    files.stop_if_too_long(
        [folder / f"{note}.md" for note in (roles.AD, roles.COMPANY, roles.APPLICATION, roles.INDEX)]
    )
    v, p = job["verdict"], job["pay_info"]
    props = {
        "company": company_of(job),
        "role": job["title"],
        names.ADVERT.key: job["url"],
        "source": BY_HAND if job.get("by_hand") else job["src"],
        "location": location_of(job),
        "employment": v.get("employment") or "Not stated",
        "pay_min": p["pay_min"],
        "pay_max": p["pay_max"],
        "pay_basis": p["pay_basis"],
        "pay_advertised": p["pay_advertised"],
        "skills": v["skills_fit"],
        "values": values_of(job)[0],
        "confidence": v.get("confidence", ""),
        "status": status,
        "listing": "Open",
        "found": today(),
        "closes": a_date(job.get("closes")) or a_date(v.get("closes")),
    }
    links = " · ".join(
        f"[[{cfg['roles_folder']}/{name}/{note}|{label}]]"
        for note, label in ((roles.AD, "Advert"), (roles.COMPANY, "Company"), (roles.APPLICATION, "Application"))
    )
    top = "\n".join([*frontmatter_block(props), links, ""])
    index = folder / f"{roles.INDEX}.md"
    if index.exists():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    ad = roles.ad_note(job)
    common.write_note(folder / f"{roles.AD}.md", ad)
    light = roles.light_sections(job["research"]) if job.get("research") else None
    company = roles.company_note(light, "light" if light else "")
    if why := ai.no_web(cfg):
        company = roles.not_on_the_web(company, why)
    common.write_note(folder / f"{roles.COMPANY}.md", company)
    common.write_note(folder / f"{roles.APPLICATION}.md", roles.application_note(cfg, name))
    text = roles.with_sections(top, index_body(job))
    cards.added(name)
    cards.told(name, status, text)
    common.write_note(index, text)
    cards.wrote(name, {roles.AD: roles.ad_text(ad)} | roles.sections(company)[1])
    return index


def publish(job: Job, cfg: Config, status: str = names.SHORTLISTED, addresses: tuple[str, ...] = ()) -> Path | None:
    """Write a new role's notes, unless the tracker has it already. Returns the Index.md path, or None.

    The check and the write are one step under the state lock, so a role another process added
    since the gate ran, by its advert's address or its company and title, is never added twice. A role
    that is refused is logged with the reason, as a wrong match would hide it.
    `addresses` are other addresses the role is known by, such as the one you gave `add`. Raises roles.VaultAwayError
    when the vault has gone since the work began, as the role would be lost in a new folder in its place.
    """
    with locked():
        roles.board_can_be_written(cfg)
        known = known_roles(cfg)
        if job["url"] in known or any(a in known for a in (*addresses, job.get("employer_page")) if a):
            why = "its link"
        elif key(job) in known:
            why = "its company and title"
        elif index := write_note(job, cfg, status):
            return index
        else:
            why = "its folder's name"
    log.info("not added: %s, %s: the tracker already has a role with %s", job["co"], job["title"], why)
    return None


def md_text(s: str) -> str:
    """Text from a job board, safe inside Markdown emphasis or link text.

    An address in it loses its scheme, as Obsidian makes a link of a bare one, and "%%" would start a comment.
    """
    s = s or ""
    while "://" in s:  # again, as what is taken out can bring another together
        s = re.sub(r"(?:[A-Za-z][A-Za-z0-9+.-]*)?://", "", s)
    s = re.sub(r"([\\`*_\[\]()<>#|])", r"\\\1", s)
    return re.sub(r"%(?=%)", r"%\\", s).replace("<%", "<\\%")  # Templater: see inert


def quoted(text: object) -> str:
    """Words that are not the tool's own, on one line, in quotation marks and with their Markdown escaped."""
    return md_text(reasons.quoted(str(text or "")))


def md_url(u: str) -> str:
    """A URL safe as a Markdown link target, even with spaces or brackets in it."""
    return "<" + (u or "").replace("<", "%3C").replace(">", "%3E").replace(" ", "%20") + ">"


class ReviewFailure(NamedTuple):
    """Why a review failed, and what to do about it in a run in which every one did, "" for nothing in particular.

    `its_own` says that the advert may be the cause, as another one can be reviewed all the same.
    """

    why: str
    fix: str = ""
    its_own: bool = False


# What to do when an advert that fails for a reason of its own is one of many, and none was reviewed.
SENT_TOO = (
    "Check what goes with every advert: your evidence, your settings, and your own review prompt if you made one."
)

# Why a review failed, by its fault, in the only words a note, an alert or a log says it with. The verdict's reason is
# never shown: it comes from the AI's tool, and can quote what the AI was sent, a key or a path. A fault that would
# repeat for every advert is not here, as the run stops at it and says why (llm.WORDS).
REVIEW_FAILURES = {
    ai.Fault.SLOW.name: ReviewFailure("the AI took too long to answer"),
    ai.Fault.OVERLOADED.name: ReviewFailure("the AI was too busy to answer"),
    ai.Fault.DROPPED.name: ReviewFailure("the connection to the AI was lost"),
    ai.Fault.UNREADABLE.name: ReviewFailure("the AI's answer could not be read"),
    ai.Fault.REFUSED.name: ReviewFailure("the AI declined to answer", SENT_TOO, True),
    ai.Fault.CUT_SHORT.name: ReviewFailure("the AI stopped before it finished", SENT_TOO, True),
    ai.Fault.USED_TOOLS.name: ReviewFailure("the AI tried to use a tool, which it may not", SENT_TOO, True),
}
REVIEW_ERROR = ReviewFailure("the AI reported an error")  # any other
LISTED = 25  # adverts named under one heading of a run note: a longer list is not read


def review_failure(job: Job) -> ReviewFailure:
    """Why an advert's review failed, in fixed words."""
    return REVIEW_FAILURES.get(str((job.get("verdict") or {}).get("fault")), REVIEW_ERROR)


def adverts(n: int) -> str:
    """ "1 advert", "2 adverts"."""
    return f"{n:,} advert{'s' if n != 1 else ''}"


def advert_link(job: Job) -> str:
    """A link to an advert, by its company and title."""
    return f"[{md_text(company_of(job))}, {md_text(job['title'])}]({md_url(job['url'])})"


def first_of(items: list[str]) -> list[str]:
    """A Markdown list of the first of these, how many more there are, and an empty line. Nothing for none."""
    more = [f"{len(items) - LISTED} more"] if len(items) > LISTED else []
    return [*(f"- {item}" for item in [*items[:LISTED], *more]), ""] if items else []


def declined_twice(n: int) -> str:
    """What becomes of adverts the AI declined in two runs, for the run note and the log."""
    return f"The AI declined {adverts(n)} for the second time, so no later run asks about {'it' if n == 1 else 'them'}."


def not_reviewed_lines(stats: dict[str, Any]) -> list[str]:
    """The run note's first section, when it has one: the adverts nobody has judged, so that they never pass for poor fits."""
    failed, left = stats.get("failed") or [], stats.get("left_for_next") or 0
    if not failed and not left:
        return []
    aside, again = [j for j in failed if set_aside(j)], [j for j in failed if not set_aside(j)]
    lines, whys = ["## Adverts that were not reviewed", ""], [review_failure(j).why for j in again]
    same = len(set(whys)) == 1  # said once, above the list, rather than on every line
    if stats.get("none_reviewed"):
        lines += [stats["none_reviewed"], ""]
    elif again:
        because, them = f": {whys[0]}" if same else "", "it" if len(again) == 1 else "them"
        lines += [f"{adverts(len(again))} could not be reviewed{because}. The next run tries {them} again.", ""]
    lines += first_of([advert_link(j) + ("" if same else f": {why}") for j, why in zip(again, whys, strict=True)])
    if aside:
        lines += [f"{declined_twice(len(aside))} Read {'it' if len(aside) == 1 else 'them'} yourself:", ""]
        lines += [*(f"- {advert_link(j)}" for j in aside), ""]  # all of them, as nothing names them again
    if failed:
        errors = f"`{common.REVIEWS.name}/{today()}_reviewed.json`"  # by its name: a full path would go to every device
        lines += [f"The error for each is in {errors}, in rolecrawl's data folder on the computer that ran this.", ""]
    if left:
        lines += [f"The AI went out of reach partway, so {adverts(left)} are left for the next run.", ""]
    return lines


def no_new_roles(stats: dict[str, Any]) -> str:
    """What a run that added nothing says. That nothing fits is said only when every advert was judged.

    "" when no advert was: the note's first section says so, and why.
    """
    reviewed = stats["reviewed"]
    if not reviewed and (stats.get("failed") or stats.get("left_for_next")):
        return ""
    if not stats["gated"]:
        return "No new advert passed your rules today, so there was nothing to review."
    if not reviewed:
        return "No advert was reviewed today. `max_reviews_per_run` in `config.toml` sets how many a run takes."
    if reviewed == stats["gated"] and not stats.get("unwritten"):
        return "No new roles fit your skills today."
    return f"No role was added from the {adverts(reviewed)} that {'was' if reviewed == 1 else 'were'} reviewed."


def coverage_lines(stats: dict[str, Any]) -> list[str]:
    """How today's roles were found, and what the pipeline cannot see: nothing on a rerun from saved adverts."""
    c = stats.get("coverage")
    if c is None:
        return []
    lines, total = [], sum(c.values())
    if total:
        seen_direct = c["employer"] + c["board_and_direct"]

        def were(n: int) -> str:
            return "was" if n == 1 else "were"

        lines += [
            (
                f"Of the {total} role{'s' if total != 1 else ''} that passed the rules today, {seen_direct} "
                f"({seen_direct * 100 // total}%) {were(seen_direct)} on an employer's own job board the pipeline reads "
                f"({c['employer']} found there, {c['board_and_direct']} found on a job board and then matched), and "
                f"{c['board_only']} {were(c['board_only'])} only on job boards. A falling share means employers are "
                "posting where the pipeline cannot look."
            ),
            "",
        ]
    history = sorted(
        (stats.get("board_only_history") or {}).values(), key=lambda h: (-len(h["days"]), h["name"].lower())
    )
    if history:
        lines += [
            "### Only seen on job boards (last 30 days)",
            "",
            (
                "Find where these employers post. If it's a careers page, add it to `watchlist`; if it's a platform "
                "the pipeline has no reader for, it's a candidate for a new one."
            ),
            "",
        ]
        for h in history[:15]:
            where = f"posts on {md_text(h['platform'])}" if h.get("platform") else "platform unknown"
            days = len(h["days"])
            lines.append(
                f"- **{md_text(h['name'])}**, {days} day{'s' * (days != 1)}; "
                f"latest [{md_text(h['title'])}]({md_url(h['url'])}); {where}"
            )
        counts: dict[str, int] = {}
        for h in history:
            if h.get("platform"):
                name = h["platform"].split(":")[0]
                counts[name] = counts.get(name, 0) + 1
        if counts:
            lines += [
                "",
                "Platforms the pipeline has no reader for yet, by employers seen on them: "
                + ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
                + ".",
            ]
        lines.append("")
    return lines


def by_hand_lines(cfg: Config) -> list[str]:
    """The run note's links to the careers pages in manual_check, which only you can read."""
    if not cfg.get("manual_check"):
        return []
    lines = ["## Check by hand", "", "Careers pages the pipeline cannot read:", ""]
    lines += [
        f"- [{md_text(m['name'])}]({md_url(m['url'])})" + (f": {m['note']}" if m.get("note") else "")
        for m in cfg["manual_check"]
    ]
    return [*lines, ""]


def role_link(cfg: Config, job: Job) -> str:
    """A link to the role a listing is tracked as, in whichever folder it is, or its name when there is none."""
    if index := tracked_as(cfg, job):
        return roles.link(cfg, roles.name_of(index))
    return f"{md_text(company_of(job))}, {md_text(job['title'])}"


def source_lines(h: dict[str, Any]) -> list[str]:
    """What run.source_health found, for the run note's Sources: each kind's counts, and which gave nothing."""
    if not h:
        return []
    lines = ["| Source | Checked | Adverts | Not read |", "|---|---|---|---|"]
    lines += [f"| {k} | {n} | {c} | {d} |" for k, (n, c, d) in sorted(h["by_kind"].items(), key=lambda x: -x[1][1])]
    lines += [""]
    if h["went_empty"]:
        lines += ["**Answered with no adverts today, and had some last run:**", ""]
        lines += [f"- {n}" for n in h["went_empty"][:20]] + [""]
    if h.get("feeds_down"):
        lines += ["**These job feeds gave no answer today** (they are tried again in a later run):", ""]
        for kind in sorted({n.split(":")[0] for n in h["feeds_down"]}):
            down = [n.partition(":")[2] for n in h["feeds_down"] if n.split(":")[0] == kind]
            which = f" ({', '.join(down)})" if len(down) <= 4 and down != ["None"] else ""
            lines.append(f"- {kind}: {len(down)} of {h['by_kind'][kind][0]}{which}")
        lines.append("")
    if unread := h.get("unread"):
        lines += ["**Company job boards that were not read:**", ""]
        for kind, whys in sorted(unread.items(), key=lambda x: (-sum(x[1].values()), x[0])):
            for why, n in sorted(whys.items(), key=lambda x: -x[1]):
                said = NOT_READ.get(why, "an address or an answer that rolecrawl cannot read.")
                lines.append(f"- {names.PLATFORMS.get(kind, kind)}, {n} of {h['by_kind'][kind][0]}: {said}")
        lines.append("")
    return lines


# What to say of a job board that was not read, by the reason (common.Refusal)
NOT_READ = {
    str(common.Refusal.BUSY): "the site asked for fewer requests. The next run asks these first.",
    str(common.Refusal.NO_ANSWER): "no answer. The next run asks these first.",
    str(common.Refusal.ODD): "an answer that rolecrawl cannot read. The next run asks these first.",
    str(common.Refusal.UNREACHED): "no connection to the site. The next run asks these first.",
    str(common.Refusal.NO_RULES): "its robots.txt could not be read. The next run asks these first.",
    str(common.Refusal.GONE): "the job board is not there. The company closed, moved or renamed it.",
    str(common.Refusal.ROBOTS): "its robots.txt lets no automated reader in, so rolecrawl leaves it alone.",
}
MISSED_FROM = 3  # this many job boards of one platform unread, and at least half of them, is a gap in the day's adverts


def platforms_missed(h: dict[str, Any]) -> list[tuple[str, int, int]]:
    """The platforms that a run mostly could not read, for a reason that passes: each with how many boards, of how many.

    One that is closed to every reader, or a job board that is gone, is no gap of this run: every run is without it.
    """
    missed = []
    for kind, whys in (h.get("unread") or {}).items():
        n, of = sum(c for why, c in whys.items() if why in common.FOR_NOW), h["by_kind"][kind][0]
        if n >= MISSED_FROM and 2 * n >= of:
            missed.append((names.PLATFORMS.get(kind, kind), n, of))
    return sorted(missed, key=lambda m: -m[1])


def missed_in_words(h: dict[str, Any]) -> list[str]:
    """What Status.md says of each platform that a run mostly could not read."""
    return [f"{n:,} of the {of:,} {platform} job boards could not be read" for platform, n, of in platforms_missed(h)]


def missed_lines(h: dict[str, Any]) -> list[str]:
    """The run note's first section when a platform was mostly not read, as its adverts are missing from the run."""
    if not (missed := platforms_missed(h)):
        return []
    lines = ["## Job boards that could not be read", ""]
    lines += [f"- **{platform}:** {n:,} of its {of:,} job boards" for platform, n, of in missed]
    then = "The adverts there are missing from this run. The next run asks these job boards first. Sources says why."
    return [*lines, "", then, ""]


def write_run_note(
    cfg: Config,
    stats: dict[str, Any],
    added: list[Path],
    near: list[Job],
    borderline: list[Job] | tuple[Any, ...] = (),
    *,
    started: datetime,
) -> Path:
    """Write the run's own note in Runs/, named by when the run started (new_run_note).

    What needs you comes first: what was not reviewed, what was added, and what to check. What was left out and the
    numbers come last. A section with nothing to say is left out. Raises roles.VaultAwayError when the vault has gone
    since the last role was written, as Runs/ would be a new folder in its place.
    """
    roles.board_can_be_written(cfg)
    cfg["runs_dir"].mkdir(parents=True, exist_ok=True)
    lines = ["---", f"date: {started:%Y-%m-%d}", "---", ""]
    lines += not_reviewed_lines(stats)
    lines += missed_lines(stats.get("health") or {})
    lines += new_role_lines(cfg, stats, added)
    lines += research_lines(cfg, stats, added)
    lines += tracked_role_lines(cfg, stats)
    lines += borderline_lines(borderline)
    lines += rule_lines(cfg, stats.get("discards", []), stats.get("adverts", []))
    lines += by_hand_lines(cfg)
    lines += left_out_lines(near, stats.get("edited") or [])
    lines += number_lines(stats, len(added))
    lines += source_section(cfg, stats)
    with note_lock():  # from finding the name free to writing the note
        p = new_run_note(cfg["runs_dir"], started)
        common.write_note(p, "\n".join(lines))
    return p


def new_role_lines(cfg: Config, stats: dict[str, Any], added: list[Path]) -> list[str]:
    """The run note's new roles, those that could not be written, and those with no advert of the employer's own."""
    lines = []
    if unwritten := stats.get("unwritten") or []:
        lines += [
            "## Roles that could not be written",
            "",
            "The AI chose these, and their notes could not be written: the log says why. The next run tries them again.",
            "",
            *[f"- {advert_link(j)}" for j in unwritten[:LISTED]],
            *([f"- {len(unwritten) - LISTED} more"] if len(unwritten) > LISTED else []),
            "",
        ]
    if added:
        lines += ["## New roles", ""] + [f"- {roles.link(cfg, roles.name_of(p))}" for p in added] + [""]
    elif none := no_new_roles(stats):
        lines += ["## New roles", "", none, ""]
    if stats.get("board_only"):
        lines += [
            "## Only on job boards",
            "",
            "No advert found on these employers' own careers pages. Look for one before applying.",
            "",
        ]
        lines += [f"- {role_link(cfg, j)} ({j['src']})" for j in stats["board_only"]] + [""]
    return lines


def research_lines(cfg: Config, stats: dict[str, Any], added: list[Path]) -> list[str]:
    """The run note's reasons that new roles have no company research, each once, and what to do about it."""
    if added and (why := ai.no_web(cfg)):  # then nothing looked for what the advert left out
        whys = [why]
        then = (
            "So nothing has checked that these employers hire where you live. Look at that yourself before you apply."
        )
    elif whys := stats.get("unresearched") or []:
        then = f"They are added without it. Moving one into {names.TO_DRAFT} researches its company first."
    else:
        return []
    return ["## Roles whose company was not researched", "", *(f"- {md_text(why)}" for why in whys), "", then, ""]


def tracked_role_lines(cfg: Config, stats: dict[str, Any]) -> list[str]:
    """The run note's roles on the board that need another look: their advert changed, or has closed."""
    lines = []
    if stats.get("changed"):
        lines += [
            "## Tracked adverts that changed",
            "",
            "Reread these before applying: the employer edited the advert.",
            "",
        ]
        lines += [f"- {roles.link(cfg, n)}" for n in stats["changed"]] + [""]
    if closed := stats.get("live", (0, []))[1]:
        lines += ["## Tracked roles that closed", ""] + [f"- {roles.link(cfg, c)}" for c in closed] + [""]
    return lines


def borderline_lines(borderline: list[Job] | tuple[Any, ...]) -> list[str]:
    """The run note's roles under tracker_min_fit, each with its reason and its gaps."""
    if not borderline:
        return []
    return [
        "## Borderline, not added",
        "",
        "These fit on paper but lean on gaps. Add one by hand if it appeals.",
        "",
        *[
            f"- {advert_link(j)}: {roles.inline(j['verdict'].get('reason', ''))} "
            f"Gaps: {roles.inline(j['verdict'].get('gaps', ''))}"
            for j in borderline
        ],
        "",
    ]


def left_out_lines(near: list[Job], edited: list[Job]) -> list[str]:
    """The run note's adverts the AI judged and left out, then those it judged again as they were edited."""
    lines = []
    if near:
        lines += ["## Reviewed but left out", ""]
        lines += [
            f"- {md_text(company_of(j))}, {md_text(j['title'])}: {roles.inline(j['verdict'].get('reason', ''))}"
            for j in near[:15]
        ]
        lines += [""]
    if edited:
        lines += ["## Reviewed again after an edit", ""]
        lines += [
            f"- {md_text(company_of(j))}, {md_text(j['title'])}: {j['verdict'].get('decision', '')} ({j['verdict'].get('skills_fit', '')})"
            for j in edited
        ]
        lines += [""]
    return lines


def number_lines(stats: dict[str, Any], added: int) -> list[str]:
    """The run note's counts, in the order an advert goes through them, and what each rule dropped."""
    failed, checked = len(stats.get("failed") or []), stats.get("live", (0, []))[0]
    lines = [
        "## The numbers",
        "",
        f"- Adverts collected: {stats['collected']}",
        f"- Passed the rules: {stats['gated']}",
        f"- Reviewed: {stats['reviewed']}",
        *([f"- Reviews that failed: {failed}"] if failed else []),
        f"- Added to the tracker: {added}",
        *([f"- Tracked roles looked up, to see if they are still open: {checked}"] if checked else []),
        "",
    ]
    if stats["dropped"]:
        lines += ["### Dropped by the rules", ""]
        lines += [f"- {k}: {v}" for k, v in sorted(stats["dropped"].items(), key=lambda x: -x[1])] + [""]
    return lines


def source_section(cfg: Config, stats: dict[str, Any]) -> list[str]:
    """The run note's Sources section: how each did, what to correct in the watchlist, and what they cannot show."""
    lines = source_lines(stats.get("health") or {})
    if lines and (skipped := [md_text(t) for t in settings.corrections(cfg) if t.startswith("watchlist:")]):
        lines += ["**To correct in config.toml:**", "", *[f"- {t}" for t in skipped], ""]
    lines += coverage_lines(stats)
    return ["## Sources", "", *lines] if lines else []


def new_run_note(folder: Path, started: datetime) -> Path:
    """A name no note has yet: 2026-12-23-1830.md, with the seconds when that one is taken.

    A note that is there is never replaced: it can hold your own words, or have come from another computer. If the
    name with seconds is taken too, the next free second is used.
    """
    p = folder / f"{started:%Y-%m-%d-%H%M}.md"
    while os.path.lexists(p):
        p = folder / f"{started:%Y-%m-%d-%H%M%S}.md"
        started += timedelta(seconds=1)
    return p


def rule_lines(cfg: Config, discards: list[dict[str, Any]], adverts: Iterable[Job] = ()) -> list[str]:
    """ "Check the rules": dropped roles that look like your kind, so a wrong rule shows instead of losing jobs silently.

    The run stopped at the first rule each one breaks, so its advert, from `adverts`, is read again here for them all.
    One that is closed to you besides is only counted, as no change to a rule would let it through. A role dropped for its
    place is listed only when the place is on none of the lists: one line for each place, and at most PLACES_SHOWN of
    them.
    """
    yours = matcher(cfg["core_titles"]) if cfg["core_titles"] else title_matcher(cfg["job_titles"])
    drops = [d for d in discards if yours.search(d["title"]) and d["rule"] != gate.LISTED_TWICE]
    not_place = [d for d in drops if d["rule"] not in gate.PLACE_RULES]
    may_fit = [
        (d, found)
        for d, found in every_rule(cfg, not_place[:DROPS_READ], adverts)
        if not any(b.closed for b in found if b.rule != d["rule"])
    ]
    read = min(len(not_place), DROPS_READ)
    risky = may_fit[:DROPS_SHOWN]
    not_listed = [
        said.format(n)
        for n, said in (
            (read - len(may_fit), "{} also closed to people where you live, which no setting changes"),
            (len(may_fit) - len(risky), "{} more like these"),
            (len(not_place) - read, f"{{}} not read, as only the first {DROPS_READ} are"),
        )
        if n
    ]
    unknown: dict[str, list[dict[str, Any]]] = {}
    for d in drops:
        if d["rule"] in gate.PLACE_RULES and d.get("place") == "unknown":
            unknown.setdefault(d["loc"], []).append(d)

    def role(d: dict[str, Any]) -> str:
        return f"[{md_text(d['co'])}, {md_text(d['title'])}]({md_url(d['url'])})"

    lines = ["## Check the rules", ""] if risky or not_listed or unknown else []
    if risky:
        lines += [
            (
                "Your rules left these out, though their titles look like yours. To let roles like one of them through, "
                "change every setting its line names, in `config.toml`. To add only that one, run "
                f'`{files.program()} add "<link>"` with its link.'
            ),
            "",
            *[f"- {role(d)}: {'; '.join(rules_broken(found))}." for d, found in risky],
            "",
        ]
    if not_listed:
        lines += [
            (
                f"Roles with titles like yours that are not listed: {'; '.join(not_listed)}. "
                "The day's discards file has them."
            ),
            "",
        ]
    if unknown:
        lines += [
            (
                "Roles dropped for a place rolecrawl does not know. If you could reach one, add it to `commutable`, and "
                "its kind of work, hybrid or on-site, to `work_setup`. Places it knows are left out."
            ),
            "",
        ]
        for place, there in list(unknown.items())[:PLACES_SHOWN]:
            more = f", and {len(there) - 1} more there" if len(there) > 1 else ""
            lines.append(f"- {md_text(place)}: {role(there[0])}{more}")
        if len(unknown) > PLACES_SHOWN:
            lines.append(f"- {len(unknown) - PLACES_SHOWN} more places, in the day's discards file")
        lines.append("")
    return lines


def every_rule(
    cfg: Config, drops: list[dict[str, Any]], adverts: Iterable[Job]
) -> Iterator[tuple[dict[str, Any], list[gate.Broken]]]:
    """Each of these drops with every rule its advert breaks, or the first alone when its advert is not there."""

    def which(j: dict[str, Any]) -> tuple[str, str, str]:
        return j["url"], j["title"], j["loc"]  # one job for two places can have one address

    wanted = {which(d) for d in drops}
    whole = {which(j): j for j in adverts if which(j) in wanted}
    rules = gate.Rules(cfg) if whole else None
    for d in drops:
        advert = whole.get(which(d))
        found = gate.broken(dict(advert), rules) if advert and rules else []
        yield d, found if found and found[0].rule == d["rule"] else reasons.saved(d)


def rules_broken(found: list[gate.Broken]) -> list[str]:
    """Each rule that a role broke, as a note says it: `title_exclude` has "junior"."""
    return reasons.said(found, setting="`{}`".format, words=quoted)


def nothing_through(cfg: Config, stats: dict[str, Any]) -> str:
    """What to say of a run whose adverts your rules left out, every one, or "" when no setting is to blame.

    To blame is the setting that alone kept the most of them out. An advert that got through on an earlier day counts
    as seen, so then your rules work.
    """
    if stats["gated"] or stats["dropped"].get("already seen") or len(stats["discards"]) < 20:
        return ""
    # The rule "title" stands for the titles you exclude too, and an advert that one of those kept out has a title of yours
    titled = [
        d
        for d in stats["discards"]
        if d["rule"] != "title" or any(b.setting != "job_titles" for b in reasons.saved(d)[:1])
    ]
    if not titled:
        return (
            f"None of the {stats['collected']:,} adverts collected has a title of yours. "
            f"{files.program()} init asks for the titles you look for."
        )
    alone: Counter[str] = Counter()
    for _, found in every_rule(cfg, titled[:RULES_READ], stats["adverts"]):
        if found and len({b.rule for b in found}) == 1 and all(b.setting for b in found):
            alone[reasons.both(list(dict.fromkeys(b.setting for b in found)))] += 1
    setting, n = max(alone.items(), key=lambda x: x[1], default=("", 0))
    if n < 3 or n * 2 <= alone.total():
        return ""
    return (
        f"None of the {len(titled):,} adverts with a title of yours got through your rules. "
        f"{'At least ' if len(titled) > RULES_READ else ''}{n} of them would have, but for {setting}. "
        f"If that is wrong, {how_to_change(setting)}."
    )


def how_to_change(setting: str) -> str:
    """How to change one of your rules: by the part of init that asks for it, or in config.toml when none does."""
    if setting == "office_days_max":
        return f"run {files.program()} init"
    if setting in ("salary_floor", "title_exclude"):
        return f"run {files.program()} init --only jobs"
    return "change it in config.toml"


RULES_READ = 300  # adverts read whole to find the setting that let nothing through: about two seconds of work
DROPS_SHOWN, DROPS_READ = 25, 100  # in "Check the rules", and how many are read whole to find them: a few ms each
PLACES_SHOWN = 10  # in "Check the rules": a list much longer than this is not read


def write_status(
    cfg: Config,
    when: str,
    added: int | None = None,
    problem: str = "",
    failed: int = 0,
    unresearched: Iterable[str] = (),
    rules: str = "",
) -> Path:
    """Record a run in Status.md beside the tracker: one that finished, or an attempt that stopped and why.

    A notification can fail to arrive, so this is the health signal in the place you already
    look. A run that stops says why here, and a next run in the past says that the runs themselves
    have stopped. `failed` is how many reviews failed, `unresearched` why companies were not researched, and `rules`
    what to say when your rules let nothing through.
    """
    system, settings_right = status.ask_system(), False
    with suppress(OSError, ValueError, SystemExit):
        settings_right = bool(common.read_config())
    with locked():  # from reading its lines to writing them, so the watcher's lines are never lost
        lines = status_lines(status.status_file(cfg))
        if settings_right:  # what the watcher said of them is over
            lines.pop(status.SETTINGS, None)
        if added is None:  # this attempt stopped: keep what the last finished run said
            lines.setdefault(status.LAST_RUN, "none has finished yet")
            stopped = problem.startswith("Stopped ")  # a problem can open with the word: said once
            lines[status.LAST_ATTEMPT] = f"{when}, {'s' + problem[1:] if stopped else 'stopped: ' + problem}"
        else:
            lines[status.LAST_RUN] = f"{when}, {added} role{'s' if added != 1 else ''} added" + (
                f", {reviews_failed(failed)}" if failed else ""
            )
            lines[status.LAST_RUN] += "".join(f". {why[0].upper()}{why[1:].rstrip('.')}" for why in unresearched)
            lines.pop(status.LAST_ATTEMPT, None)
            lines[status.RULES] = rules
        return save_status(cfg, lines, system)


def reviews_failed(n: int) -> str:
    """ "1 review failed", "2 reviews failed"."""
    return f"{n:,} review{'s' if n != 1 else ''} failed"


def tell_hung_run(cfg: Config, when: str) -> bool:
    """Say in Status.md, and once in an alert, that a run has gone on for too long. Whether one has."""
    why, first = common.hung_run()
    if first:
        alerts.send(cfg, names.ALERT + names.RUN_STOPPED, names.short(why))
        alerts.heartbeat(cfg, ok=False, detail=why)
        try:
            write_status(cfg, when, problem=why)
        except (OSError, ValueError, common.StateBusyError):
            log.exception("could not write in the status note that a run goes on for too long")
    return bool(why)


def write_watcher_status(
    cfg: Config,
    when: str,
    drafting: list[str],
    waiting: str = "",
    what: str = names.WAITING,
    settings_wrong: str = "",
    runs: bool = False,
) -> Path:
    """Record in Status.md that the board is being watched, and what is being drafted or why work is waiting.

    `what` says which work waits, in the words of its alert. `settings_wrong` says why a change to config.toml is not in
    use, and `runs` whether this watcher starts the runs.
    """
    system = status.ask_system(watched=True, runs=runs)
    with locked():  # from reading its lines to writing them, so a run's lines are never lost
        lines = status_lines(status.status_file(cfg))
        lines[status.WATCHER] = f"last checked the board at {when}"
        label = status.WAITS[what]
        if (label, waiting) != status.waits(lines):  # the same reason keeps the time it was first seen
            lines |= dict.fromkeys(status.WAITS.values(), "")
            lines[label] = f"since {when}, {waiting}" if waiting else ""
        lines[status.DRAFTING] = (
            f"{', '.join(sorted(drafting))}. A draft usually takes {names.DRAFT_TAKES}." if drafting else ""
        )
        lines[status.SETTINGS] = settings_wrong
        written = save_status(cfg, lines, system, watched=True, runs=runs)
        with suppress(OSError):  # only to tell it from the watcher of another computer later
            common.save_state("status.json", {"watcher": when})
        return written


def rated_high(index: Path) -> bool:
    """Whether a role's Index says that its skills fit is High. False when it cannot be read."""
    with suppress(OSError, ValueError):
        return frontmatter(index.read_text(encoding="utf-8"), "skills") == "High"
    return False


def notify(cfg: Config, added: list[Path], stats: dict[str, Any] | None = None, watched: bool = False) -> None:
    """Tell you how a run ended: its summary on the desktop, where the system has one (notify.desktop).

    A run that added roles tells notify_url how many too, unless you `watched` it end at a terminal.
    """
    if not alerts.wanted(cfg, names.NEW_ROLES):
        return
    n, high = len(added), sum(rated_high(index) for index in added)
    if n and not watched:
        alerts.new_roles(cfg, n, high)
    title, message = alerts.about_new_roles(n, high)
    stats = stats or {}
    if closed := len(stats.get("live", (0, []))[1]):
        message += f" {closed:,} role{'s' if closed != 1 else ''} you track {'have' if closed != 1 else 'has'} closed."
    health = stats.get("health") or {}
    wrong = [
        reviews_failed(len(stats["failed"])) if stats.get("failed") else "",
        "Some roles could not be written" if stats.get("unwritten") else "",
        "Some job boards could not be read" if platforms_missed(health) else "",
        "Some sources gave no adverts" if health.get("went_empty") or health.get("feeds_down") else "",
    ]
    if any(wrong):
        message += f" {'. '.join(filter(None, wrong))}: the run note says more."
    desktop(title, message, urgent=False)
