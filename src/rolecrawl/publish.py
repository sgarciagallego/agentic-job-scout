"""Stage 5, publish: write each approved role as a folder of notes the Bases tracker shows.

Each role gets Index.md (the tracker's note), Ad.md, Company.md, Application.md and Preparation.md
in its own folder (see roles.py), each with the headings that layout.py gives it. New roles arrive with status "Shortlisted", or "To draft" when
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
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from . import (
    ai,
    cards,
    common,
    files,
    gate,
    layout,
    names,
    places,
    reasons,
    roles,
    settings,
    status,
    website,
    yaml_text,
)
from . import notify as alerts
from .changes import set_aside
from .common import Config, Job, key, locked, note_lock, today
from .liveness import EMPLOYER_PAGE, FOUND_ON, employer_page
from .notify import desktop
from .settings import matcher, title_matcher
from .status import save_status, status_lines
from .yaml_text import frontmatter

log = logging.getLogger(__name__)

# Every role note's properties, in this order: the ones you edit first, then what the role is, then the rest
# (decision 0039). Notes from the older one-file layout are moved into folders by ./rolecrawl migrate, which
# keeps their properties as they are.
PROPERTIES = [
    "status", names.MOTIVATION.key, names.DEALBREAKER.key, "applied",  # yours to edit
    "company", "role", "location", "advert", names.WEBSITE.key,   # the role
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
        """One property as the pipeline reads it (yaml_text.frontmatter): the text after `key: `.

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

    Two readers keep to yaml_text.frontmatter: liveness.py, which this module imports, so the reverse would be a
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


def website_of(job: Job) -> str:
    """The company's own home page: from the advert, else as the research answered it, or "" when nobody is sure."""
    company, advert = company_of(job), str(job["url"])
    links = [str(job.get("employer_page") or ""), *(job.get("links") or []), *website.sites(job.get("text") or "")]
    answer = (job.get("research") or {}).get(names.WEBSITE.key)
    return website.from_links(company, advert, links) or website.from_answer(company, advert, answer)


def note_name(job: Job) -> str:
    """The role's folder name: "Company, Title - Location" (see roles.folder_name)."""
    return roles.folder_name(company_of(job), job["title"], roles.where_label((job.get("verdict") or {}).get("remote")))


_WAY_OF_WORKING = re.compile(
    r"(?i)\b(?:remote|hybrid|on[- ]?site|in[- ]person|office|based|fully|first|or|and|not|given)\b"
)


def names_a_place(location: str) -> bool:
    """Whether a role's location says where, and not only how, as "Hybrid" and "Remote, country not stated" do."""
    return "not stated" not in location.lower() and bool(re.search(r"\w", _WAY_OF_WORKING.sub("", location)))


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
    """A YYYY-MM-DD date, or None for anything else, such as the 30th of February."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value, re.ASCII):
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def bullets(text: str) -> list[str]:
    """A run of points separated by semicolons, each with a capital at its start, or none when it says there are none."""
    points = [p.strip().rstrip(".").removeprefix("- ") for p in re.split(r";\s+|\n+", text or "")]
    return [f"{p[0].upper()}{p[1:]}" for p in points if p and not layout.nothing(p)]


def listed(points: Iterable[str]) -> str:
    """Points as a Markdown list."""
    return "\n".join(f"- {x}" for x in points)


CONTRACTS = {  # the review's kinds of employment, as a sentence has them
    "Permanent full-time": "Permanent, full time",
    "Fixed-term": "Fixed term",
    "Part-time": "Part time",
    "Not stated": layout.NOT_GIVEN,
}


def long_date(value: str) -> str:
    """A YYYY-MM-DD date as a person writes it: 10 December 2026."""
    day = datetime.strptime(value, "%Y-%m-%d")
    return f"{day.day} {day:%B %Y}"


# What each setting that a reason names is about, for the table in Index
RULED_BY = {
    "its title": ("job_titles", "title_exclude", "core_title_exclude"),
    "its place": ("commutable", "locations_ok", "locations_blocked"),
    "its office days": ("office_days_max",),
    "its kind of contract": ("employment_types",),
    "its pay": ("salary_floor",),
    "what it requires": ("off_stack_must_haves",),
    "what it does not mention": ("advert_must_mention",),
    "its skills fit": ("tracker_min_fit",),
}


def left_out_for(why: Iterable[str]) -> str:
    """The kinds of rule that would have left a role out, from the full reasons, which name their settings."""
    of_it: list[str] = []  # for its title
    as_it: list[str] = []  # because it is hybrid
    for reason in why:
        way = re.match(r"it is ([\w-]+), which your `work_setup`", reason)
        if about := next((a for a, by in RULED_BY.items() if any(f"`{name}`" in reason for name in by)), ""):
            of_it.append(about)
        elif "`work_setup`" in reason:
            as_it.append(f"it is {way[1]}" if way else "it is not fully remote")
        elif re.search(r"\bclosed to\b|\bwhere you live\b", reason):
            as_it.append("it is closed to people where you live")
        elif "review excluded it" in reason:
            remote = re.search(r"\bnot (?:fully |100% )?remote\b", reason)
            as_it.append("it is not fully remote" if remote else "the review excluded it")
        elif reason == "it gives no location":
            as_it.append(reason)
        else:
            of_it.append("another of your rules")
    parts = [
        f"{word} {reasons.both(list(dict.fromkeys(of)))}" for word, of in (("for", of_it), ("because", as_it)) if of
    ]
    return f"A run would have left it out, {' and '.join(parts)}"


# Only when the row for the place names none either, as the two would contradict each other
PLACE_UNCHECKED = ". Its place was not checked, as the advert gives none"


def your_rules(job: Job) -> tuple[str, str]:
    """Whether a run would have added this role, a question only for one you added by hand, and the full reasons.

    Built from fixed words and the reasons add.py gave, each naming its setting, so nothing
    the AI wrote reads as the tool's own statement.
    """
    why = job.get("left_out_because") if job.get("by_hand") else None
    said = left_out_for(why) if why else "Passes"
    if job.get("by_hand") and job.get("location_unchecked") and not names_a_place(location_of(job)):
        said += PLACE_UNCHECKED
    if job.get("edited"):
        said += f". Reviewed again on {long_date(today())}, as the advert changed after an earlier review"
    return said, f"A run would have left it out: {'; '.join(why)}" if why else ""


# Words round a place that say nothing of it
_NO_PLACE = re.compile("a|an|fully|in|includes|is|job|list|locations?|role|the|this")


def same_place(said: str, again: str) -> bool:
    """Whether `again` names nothing that `said` does not, such as "Location: United Kingdom (Remote)" after "Remote, UK"."""

    def words(text: str) -> set[str]:
        for name, country in places.COUNTRIES.items():
            text = re.sub(rf"\b{re.escape(name)}\b", country["short"], text, flags=re.I)
        return {word for word in re.findall(r"\w+", text.lower()) if not _NO_PLACE.fullmatch(word)}

    return words(re.sub(r"(?i)^\W*the advert says\b", "", again)) <= words(said)


def place(location: str, more: str) -> str:
    """Where the job can be done from, then what else is said of that. Neither is there when the other says all of it."""
    if layout.nothing(more) or same_place(location, more):
        return location
    return more if same_place(more, location) and '"' not in more else f"{location}. {more}"


def closing(job: Job) -> str:
    """When the advert closes and when it was posted, as far as it says."""
    closes, posted = a_date(job.get("closes")) or a_date(job["verdict"].get("closes")), a_date(job.get("date"))
    said = long_date(closes) if closes else layout.NOT_GIVEN
    if posted:
        return f"{said}. Posted {long_date(posted)}"
    if days := job.get("age"):
        return f"{said}. Posted {days} day{'s' if days != 1 else ''} ago"
    return said


def at_a_glance(job: Job) -> str:
    """Index's table of facts. Each is a property too, or what explains one."""
    v, pay_info = job["verdict"], job["pay_info"]
    rules, reasons_in_full = your_rules(job)
    years = f". The advert asks for {job['years']} years" if job.get("years") is not None else ""
    employment = v.get("employment") or "Not stated"
    values = {
        "Your rules": rules,
        "Place": place(location_of(job), str(v.get("eligibility_note") or "")),
        "Pay": pay_info["detail"],
        "Contract": CONTRACTS.get(employment, employment),
        "Closes": closing(job),
        "Skills": f"{v['skills_fit']}{years}",
        "Values": values_of(job)[0] or "Not rated",
    }
    facts = layout.facts(company_of(job), layout.ROWS[roles.INDEX, layout.GLANCE], values, layout.NOT_GIVEN)
    return layout.with_more(facts, {"Your rules": reasons_in_full, "Pay": pay_info.get("more") or ""})


def why_it_fits(job: Job) -> str:
    """Index's paragraph on why the role fits: your skills first, then what you value in work."""
    v = job["verdict"]
    return " ".join(filter(None, map(layout.sentence, (v.get("why_it_fits") or v["reason"], values_of(job)[1]))))


_EVIDENCE_OF = re.compile(r"(?i)^(?:(?:no|any) )?(?:evidence (?:so far )?of|evidenced) ")


def _things(gaps: Iterable[Any] | None) -> str:
    """Gaps in one sentence, each by the thing itself, as "evidence of" before every one of them says nothing."""
    return layout.listed([_EVIDENCE_OF.sub("", str(gap).strip()) for gap in gaps or []])


def where_you_fall_short(job: Job, none: str = "nothing", no_extras: str = "the advert names none") -> str:
    """Index's sentence on what is missing, then what the advert asks for, in part and in whole, and what is only nice to have.

    `none` is said for a kind that has no gap, and `no_extras` for the last kind. Only a review that read the advert
    knows that there is none.
    """
    v = job["verdict"]
    gaps = layout.listed(bullets(v.get("gaps") or ""))
    said = "" if layout.nothing(v.get("falls_short") or "") else v["falls_short"]
    said = said or (f"The review names {gaps}" if gaps else "")
    if not said and not any(v.get(kind) for kind in ("lacks", "has_in_part", "nice_to_have")):
        said = "The review names nothing that you lack"
    return "\n\n".join(
        filter(
            None,
            (
                layout.sentence(said),
                listed(
                    (
                        f"**Asked for, and you lack:** {_things(v.get('lacks')) or none}",
                        f"**Asked for, and you have in part:** {_things(v.get('has_in_part')) or none}",
                        f"**Nice to have, and you lack:** {_things(v.get('nice_to_have')) or no_extras}",
                    )
                ),
            ),
        )
    )


def to_check(job: Job) -> list[str]:
    """What to ask or look up before you apply: the review's questions, then what the advert itself leaves open."""
    v = job["verdict"]
    asks = v.get("to_check")
    if asks is None:  # a review from before it had them as a list
        asks = bullets(v.get("would_change") or "")
    points = [layout.sentence(str(a)) for a in asks if not layout.nothing(str(a))]
    if v.get("open_to_home") == "Not stated" and job.get("where_doubt"):
        points.append(f"Where do they hire? {layout.sentence(job['where_doubt'])}")
    if check := (job.get("pay_info") or {}).get("check"):
        points.append(f"Is the currency right? {check}")
    if job.get("via") and job.get("employer_page"):
        points.append(f"Apply through the advert link, as the terms of {job['via']} ask.")
    elif job.get("board_only") and not job.get("via"):
        points.append(
            f"Look for the employer's own advert first. This one is on {job['src']} only, and the original shows "
            "whether the job is still open."
            + (
                f" They seem to post on {job['platform']}, which rolecrawl has no reader for yet."
                if job.get("platform")
                else ""
            )
        )
    if job.get("age") and job["age"] > 90:
        points.append(
            f"Is it still open? It was posted {job['age']} days ago, so it may be filled, or never have been for one "
            "opening."
        )
    if job.get("by_hand") and job.get("off_board"):
        points.append(
            "Add its careers page to `watchlist` to have it checked every run. Its adverts are not on a job board "
            "that rolecrawl reads."
        )
    return points


def what_next(application: str) -> str:
    """Index's three ways on, the same in every role. `application` is a link to its Application note."""
    return listed(
        (
            f"**You want it:** write why in `{names.MOTIVATION.key}`, and move the card to {names.TO_DRAFT}.",
            f"**You do not:** write what put you off in `{names.DEALBREAKER.key}`, and move it to {names.NOT_APPLYING}.",
            f"**It is already drafted:** open {application}.",
        )
    )


def index_body(job: Job, application: str = roles.APPLICATION) -> dict[str, str]:
    """Index.md's sections, in order (layout.HEADINGS). `application` is a link to the role's Application note."""
    # The AI's words, steered by the advert: nothing in them may load, run or start a section (roles.inline, inert)
    ticks = "\n".join(f"- [ ] {roles.inline(p)}" for p in to_check(job))
    return {
        layout.GLANCE: at_a_glance(job),
        layout.FITS: why_it_fits(job),
        layout.SHORT: roles.inert(where_you_fall_short(job)),
        layout.CHECK: ticks or f"{layout.NONE}.",
        layout.NEXT: what_next(application),
        roles.MY_NOTES: roles.YOUR_NOTES,
    }


def index_links(job: Job, cfg: Config, name: str) -> str:
    """The line of links that opens an Index note: the role's other notes, then where the advert was found.

    A job feed asks to be named and linked as the source. liveness.py reads its link and the employer's own from here.
    """
    links = [
        f"[[{cfg['roles_folder']}/{name}/{note}|{label}]]"
        for note, label in (
            (roles.APPLICATION, roles.APPLICATION),
            (roles.PREPARATION, roles.PREPARATION),
            (roles.COMPANY, roles.COMPANY),
            (roles.AD, "Advert"),
        )
    ]
    if job.get("via"):
        found = f"{FOUND_ON} {md_text(job['via'])}"
        links.append(f"[{found}]({md_url(job['via_url'])})" if job.get("via_url") else found)
        if page := job.get("employer_page"):
            links.append(f"[{EMPLOYER_PAGE}]({md_url(page)})")
    return " · ".join(links)


def write_note(job: Job, cfg: Config, status: str = names.SHORTLISTED) -> Path | None:
    """Write a new role's folder of notes, with its Index.md at `status`. None if it already exists.

    Returns the Index.md path. Each file is written once: every write is a new revision for
    sync tools such as Obsidian LiveSync. A role added by hand has `source` "by hand" in its
    Index; its Ad note keeps where the advert was read from.
    """
    name = note_name(job)
    folder: Path = cfg["roles_dir"] / name
    # Windows with long paths off: stop before any write, never with half a folder written
    files.stop_if_too_long([folder / f"{note}.md" for note in roles.NOTES])
    v, p = job["verdict"], job["pay_info"]
    props = {
        "company": company_of(job),
        "role": job["title"],
        names.ADVERT.key: job["url"],
        names.WEBSITE.key: website_of(job) or None,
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
    says = layout.sentence(v.get("hiring_for") or v.get("what_they_do") or "")
    head = [*frontmatter_block(props)[:-2], "cssclasses:", f"  - {names.INDEX_CLASS}", "---", ""]
    top = "\n".join([*head, index_links(job, cfg, name), "", says, ""])
    index = folder / f"{roles.INDEX}.md"
    if index.exists():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    ad = roles.ad_note(job)
    common.write_note(folder / f"{roles.AD}.md", ad)
    light = layout.from_light(job.get("research") or {})
    company = layout.company_note(props["company"], light, ai.no_web(cfg))
    common.write_note(folder / f"{roles.COMPANY}.md", company)
    common.write_note(folder / f"{roles.APPLICATION}.md", layout.application_note(cfg, name))
    common.write_note(folder / f"{roles.PREPARATION}.md", layout.preparation_note())
    text = roles.with_sections(top, index_body(job, roles.link(cfg, name, roles.APPLICATION, roles.APPLICATION)))
    cards.added(name)
    cards.told(name, status, text)
    common.write_note(index, text)
    cards.wrote(name, {roles.AD: roles.ad_text(ad)} | layout.marks(roles.COMPANY, company))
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
LISTED = 25  # adverts named in one list of a run note: a longer list is not read
SHOWN = 5  # of them before the rest is folded, so that a run's note is read in a minute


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
    """The first LISTED of these, and how many more there are."""
    return [*items[:LISTED], *([f"{len(items) - LISTED} more"] if len(items) > LISTED else [])]


def in_line(items: list[str]) -> str:
    """The first few of these in a sentence, and how many more there are."""
    more = [f"{len(items) - SHOWN} more"] if len(items) > SHOWN else []
    return reasons.both([*items[:SHOWN], *more])


def declined_twice(n: int) -> str:
    """What becomes of adverts the AI declined in two runs, for the run note and the log."""
    return f"The AI declined {adverts(n)} for the second time, so no later run asks about {'it' if n == 1 else 'them'}."


def not_reviewed(stats: dict[str, Any]) -> list[str]:
    """The adverts nobody has judged, for Worth knowing, so that they never pass for poor fits."""
    failed, left = stats.get("failed") or [], stats.get("left_for_next") or 0
    aside, again = [j for j in failed if set_aside(j)], [j for j in failed if not set_aside(j)]
    points, whys = [], [review_failure(j).why for j in again]
    if stats.get("none_reviewed"):
        points.append(f"**No advert was reviewed.** {stats['none_reviewed']}")
    elif again:
        because = f" {layout.sentence(whys[0])}" if len(set(whys)) == 1 else ""
        them = "it" if len(again) == 1 else "them"
        points.append(f"**{adverts(len(again))} could not be reviewed.**{because} The next run tries {them} again.")
    if points:
        points[0] += f' "{NOT_REVIEWED}", at the end, lists {"it" if len(again) == 1 else "them"}.'
    if aside:  # all of them, as nothing names them again
        read = f"Read {'it' if len(aside) == 1 else 'them'} yourself: {reasons.both([advert_link(j) for j in aside])}."
        points.append(f"**{declined_twice(len(aside))}** {read}")
    if left:
        them, are = ("it", "is") if left == 1 else ("them", "are")
        points.append(f"**{adverts(left)} {are} left for the next run,** as the AI went out of reach before {them}.")
    return points


NOT_REVIEWED = "Adverts that were not reviewed"  # the folded list of them


def not_reviewed_list(stats: dict[str, Any]) -> str:
    """Each advert whose review failed, with why, and where the error is. "" for none."""
    failed = stats.get("failed") or []
    if not failed:
        return ""
    errors = f"`{common.REVIEWS.name}/{today()}_reviewed.json`"  # by its name: a full path would go to every device
    where = f"The error for each is in {errors}, in rolecrawl's data folder on the computer that ran this."
    return f"{listed(first_of([f'{advert_link(j)}: {review_failure(j).why}' for j in failed]))}\n\n{where}"


def no_new_roles(stats: dict[str, Any]) -> str:
    """What a run that added nothing says. That nothing fits is said only when every advert was judged.

    Only "None." when no advert was: Worth knowing says so, and why.
    """
    reviewed = stats["reviewed"]
    if not reviewed and (stats.get("failed") or stats.get("left_for_next")):
        return f"{layout.NONE}."
    if not stats["gated"]:
        why = "No new advert passed your rules today, so there was nothing to review."
    elif not reviewed:
        why = "No advert was reviewed today. `max_reviews_per_run` in `config.toml` sets how many a run takes."
    elif reviewed == stats["gated"] and not stats.get("unwritten"):
        why = "No new roles fit your skills today."
    else:
        why = f"No role was added from the {adverts(reviewed)} that {'was' if reviewed == 1 else 'were'} reviewed."
    return f"{layout.NONE}. {why}"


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
            "**Only seen on job boards, in the last 30 days:**",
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


def pages_by_hand(cfg: Config) -> list[str]:
    """The careers pages in manual_check, which only you can read, for Worth knowing."""
    pages = [
        f"[{md_text(m['name'])}]({md_url(m['url'])})" + (f" ({str(m['note']).rstrip('.')})" if m.get("note") else "")
        for m in cfg.get("manual_check") or []
    ]
    n = f"{len(pages)} careers page{'s' if len(pages) != 1 else ''}"
    return (
        [
            f"**{n} to look at yourself,** as rolecrawl cannot read {'them' if len(pages) != 1 else 'it'}: {reasons.both(pages)}."
        ]
        if pages
        else []
    )


def role_link(cfg: Config, job: Job) -> str:
    """A link to the role a listing is tracked as, in whichever folder it is, or its name when there is none."""
    if index := tracked_as(cfg, job):
        return company_link(cfg, roles.name_of(index))
    return f"{md_text(company_of(job))}, {md_text(job['title'])}"


def company_link(cfg: Config, name: str) -> str:
    """A link to a role that shows its company alone, for a sentence that names several."""
    return roles.link(cfg, name, label=name.split(", ")[0])


def source_lines(h: dict[str, Any]) -> list[str]:
    """What run.source_health found, for the run note's numbers: each kind's counts, and which gave nothing."""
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
# The same for Worth knowing, of the reasons that pass: what those job boards did
BOARDS_DID = {
    str(common.Refusal.BUSY): "asked for fewer requests",
    str(common.Refusal.NO_ANSWER): "gave no answer",
    str(common.Refusal.ODD): "gave an answer that rolecrawl cannot read",
    str(common.Refusal.UNREACHED): "could not be reached",
    str(common.Refusal.NO_RULES): "gave no robots.txt that could be read",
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


def missed(h: dict[str, Any]) -> list[str]:
    """Each platform that was mostly not read, for Worth knowing, as its adverts are missing from the run."""
    points = []
    for platform, n, of in platforms_missed(h):
        whys = next(w for kind, w in h["unread"].items() if names.PLATFORMS.get(kind, kind) == platform)
        did = [(BOARDS_DID.get(why, "gave no answer"), c) for why, c in whys.items() if why in common.FOR_NOW]
        did.sort(key=lambda x: -x[1])
        said = did[0][0] if len(did) == 1 else reasons.both([f"{c:,} {what}" for what, c in did])
        which = f"All {n:,} of its job boards" if n == of else f"{n:,} of its {of:,} job boards"
        points.append(
            f"**{platform} was {'' if n == of else 'mostly '}not read.** {which}{' ' if len(did) == 1 else ': '}{said}. "
            "Their adverts are missing from this run, and the next run asks them first."
        )
    return points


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

    Its headings are the same in every run (layout.HEADINGS). What needs you comes first, and what was left out and the
    numbers come last. What most people never need is folded there. Raises roles.VaultAwayError when the vault has gone
    since the last role was written, as Runs/ would be a new folder in its place.
    """
    roles.board_can_be_written(cfg)
    cfg["runs_dir"].mkdir(parents=True, exist_ok=True)
    shown, more = kept_out(cfg, stats.get("discards", []), stats.get("adverts", []))
    counts = (len(added), stats["collected"], stats["gated"], stats["reviewed"])
    rows = layout.ROWS[layout.RUN, layout.RESULT]
    result = [[f"**{label}**", f"{n:,}"] for label, n in zip(rows, counts, strict=True)]
    body = {
        layout.RESULT: layout.table(["Fact", "This run"], result),
        layout.WORTH: listed(worth_knowing(cfg, stats, added, borderline)) or f"{layout.NONE}.",
        layout.NEW: listed(roles.link(cfg, roles.name_of(p)) for p in added) or no_new_roles(stats),
        layout.DECLINED: turned_down(near, borderline),
        layout.KEPT_OUT: shown,
        layout.NUMBERS: numbers(stats, more),
    }
    text = roles.with_sections(f"---\ndate: {started:%Y-%m-%d}\n---\n", body)
    with note_lock():  # from finding the name free to writing the note
        p = new_run_note(cfg["runs_dir"], started)
        common.write_note(p, text)
    return p


def worth_knowing(
    cfg: Config, stats: dict[str, Any], added: list[Path], borderline: list[Job] | tuple[Any, ...]
) -> list[str]:
    """What needs you after a run, one point each: what is missing from it, what changed, and what to look at yourself."""
    points = [*not_reviewed(stats), *missed(stats.get("health") or {})]
    if unwritten := stats.get("unwritten") or []:
        n, them = ("1 role", "it") if len(unwritten) == 1 else (f"{len(unwritten)} roles", "them")
        points.append(
            f"**{n} could not be written:** {in_line([advert_link(j) for j in unwritten])}. The log says why, and the "
            f"next run tries {them} again."
        )
    points += unresearched(cfg, stats, added)
    if changed := stats.get("changed"):
        n, its = ("1 employer", "its") if len(changed) == 1 else (f"{len(changed)} employers", "their")
        links = reasons.both([company_link(cfg, name) for name in changed])
        points.append(f"**{n} changed {its} advert:** {links}. Reread it before you apply.")
    if closed := stats.get("live", (0, []))[1]:
        n, has = ("1 role you track", "has") if len(closed) == 1 else (f"{len(closed)} roles you track", "have")
        points.append(f"**{n} {has} closed:** {reasons.both([company_link(cfg, name) for name in closed])}.")
    if board_only := stats.get("board_only"):
        n, are = ("1 new role", "is") if len(board_only) == 1 else (f"{len(board_only)} new roles", "are")
        links = reasons.both([f"{role_link(cfg, j)} ({j['src']})" for j in board_only])
        points.append(f"**{n} {are} only on job boards:** {links}. Look for the employer's own advert first.")
    if borderline:
        one = len(borderline) == 1
        n, so = ("1 advert fits", "it is") if one else (f"{len(borderline)} adverts fit", "they are")
        points.append(
            f"**{n} on paper but lean{'s' if one else ''} on gaps,** so {so} not added: "
            f"{in_line([advert_link(j) for j in borderline])}. Add one by hand if it appeals."
        )
    points += pages_by_hand(cfg)
    if wrong := [md_text(t) for t in settings.corrections(cfg) if t.startswith("watchlist:")]:
        points.append(f"**To correct in `config.toml`:** {'; '.join(w.rstrip('.') for w in wrong)}.")
    return points


def unresearched(cfg: Config, stats: dict[str, Any], added: list[Path]) -> list[str]:
    """Why new roles have no company research, each reason once, and what to do about it, for Worth knowing."""
    if added and (why := ai.no_web(cfg)):  # then nothing looked for what the advert left out
        whys = [why]
        then = "Nothing has checked that these employers hire where you live, so look at that before you apply."
    elif whys := stats.get("unresearched") or []:
        then = f"They are added without it. Moving one into {names.TO_DRAFT} researches its company first."
    else:
        return []
    said = " ".join(layout.sentence(md_text(why)) for why in whys)
    return [f"**Some new roles have no company research.** {said} {then}"]


def turned_down(near: list[Job], borderline: list[Job] | tuple[Any, ...]) -> str:
    """The adverts the AI judged and left out, each with its reason. The first few are shown, and the rest is folded."""

    def says(j: Job, name: str) -> str:
        return f"{name}: {layout.sentence(j['verdict'].get('reason') or 'no reason given')}"

    lines = [says(j, f"**{md_text(company_of(j))},** {md_text(j['title'])}") for j in near]
    parts = [listed(lines[:SHOWN]) or f"{layout.NONE}."]
    if rest := lines[SHOWN:]:
        title = (
            "The other one that was turned down" if len(rest) == 1 else f"The other {len(rest)} that were turned down"
        )
        parts.append(roles.folded(title, listed(first_of(rest))))
    if borderline:
        title = f"{len(borderline)} that fit{'s' if len(borderline) == 1 else ''} on paper, under your tracker_min_fit"
        gaps = [
            f"{says(j, advert_link(j))} Gaps: {roles.inline(j['verdict'].get('gaps') or 'none')}" for j in borderline
        ]
        parts.append(roles.folded(title, listed(gaps)))
    return "\n\n".join(parts)


def numbers(stats: dict[str, Any], more_kept_out: tuple[str, str]) -> str:
    """The end of a run's note, folded: what was not reviewed, what else your rules kept out, and every number."""
    folds = [(NOT_REVIEWED, not_reviewed_list(stats)), more_kept_out]
    folds.append(("Every number and job board", "\n".join([*number_lines(stats), *source_lines_of(stats)])))
    return "\n\n".join(roles.folded(title, text) for title, text in folds if text.strip())


def number_lines(stats: dict[str, Any]) -> list[str]:
    """The run's counts that its table does not have, what each rule dropped, and the adverts judged again."""
    failed, checked = len(stats.get("failed") or []), stats.get("live", (0, []))[0]
    lines = [
        f"- Reviews that failed: {failed:,}",
        f"- Roles you track, looked up to see if they are open: {checked:,}",
        "",
    ]
    if stats["dropped"]:
        lines += ["**Kept out by each rule:**", ""]
        lines += [f"- {k}: {v:,}" for k, v in sorted(stats["dropped"].items(), key=lambda x: -x[1])] + [""]
    if edited := stats.get("edited") or []:
        lines += ["**Reviewed again, as the advert was edited:**", ""]
        lines += [
            f"- {md_text(company_of(j))}, {md_text(j['title'])}: {j['verdict'].get('decision', '')} ({j['verdict'].get('skills_fit', '')})"
            for j in edited
        ]
        lines += [""]
    return lines


def source_lines_of(stats: dict[str, Any]) -> list[str]:
    """How each source did, and what the pipeline cannot see."""
    return [*source_lines(stats.get("health") or {}), *coverage_lines(stats)]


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


def kept_out(cfg: Config, discards: list[dict[str, Any]], adverts: Iterable[Job] = ()) -> tuple[str, tuple[str, str]]:
    """Dropped roles that look like your kind, so a wrong rule shows instead of losing jobs silently.

    Returns what stands under "Kept out by your rules", and the title and the text of what is folded below the numbers.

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

    lines = [
        f"**{md_text(d['co'])},** [{md_text(d['title'])}]({md_url(d['url'])}): {'; '.join(rules_broken(found))}"
        for d, found in risky
    ]
    shown = f"{layout.NONE}."
    if lines:
        shown = (
            f'These have titles like yours. To add one, run `{files.program()} add "<link>"`. If the same rule keeps out '
            f"jobs you want, change every setting its line names, in `config.toml`.\n\n{listed(lines[:SHOWN])}"
        )
    more = [listed(lines[SHOWN:])]
    if not_listed:
        more.append(
            f"Roles with titles like yours that are not listed: {'; '.join(not_listed)}. The day's discards file has them."
        )
    if unknown:
        more.append(
            "Roles kept out for a place rolecrawl does not know. If you could reach one, add it to `commutable`, and "
            "its kind of work, hybrid or on-site, to `work_setup`. Places it knows are left out."
        )
        places = [
            f"{md_text(place)}: {role(there[0])}" + (f", and {len(there) - 1} more there" if len(there) > 1 else "")
            for place, there in list(unknown.items())[:PLACES_SHOWN]
        ]
        if len(unknown) > PLACES_SHOWN:
            places.append(f"{len(unknown) - PLACES_SHOWN} more places, in the day's discards file")
        more.append(listed(places))
    count = len(lines[SHOWN:]) + sum(map(len, unknown.values()))
    title = f"{count:,} more kept out by your rules" if count else "More that your rules kept out"
    return shown, (title, "\n\n".join(filter(None, more)))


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
DROPS_SHOWN, DROPS_READ = (
    25,
    100,
)  # among "Kept out by your rules", and how many are read whole to find them: a few ms each
PLACES_SHOWN = 10  # among them: a list much longer than this is not read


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
