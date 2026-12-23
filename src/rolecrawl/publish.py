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
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import takewhile
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import common, files, gate, names, roles, settings
from . import notify as alerts
from .common import Config, Job, key, locked, note_lock, today
from .liveness import EMPLOYER_PAGE, employer_page, frontmatter
from .notify import desktop
from .settings import matcher, title_matcher

log = logging.getLogger(__name__)

# Every role note's properties, in this order: the ones you edit first, then what the role is, then the rest
# (decision 0039). Notes from the older one-file layout are moved into folders by ./rolecrawl migrate, which
# keeps their properties as they are.
PROPERTIES = [
    "status", names.MOTIVATION.key, "why_not", "applied",        # yours to edit
    "company", "role", "location", "advert",                      # the role
    "pay_min", "pay_max", "pay_advertised", "pay_basis",         # pay, a year, in your currency
    "skills", "values", "confidence", "employment",              # fit and terms
    "closes", "listing", "advert_changed", "found", "source",    # the advert
    "tags",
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
        if k == "tags":
            lines += ["tags:"] + [f"  - {tag}" for tag in (v or ["job-role"])]
        elif v is None or (v == "" and k in DATES):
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
        """
        return frontmatter(self.text, key)

    def value(self, key: str) -> str:
        """One property as a person reads it in Obsidian, for the CSV export (reference.md, CSV export).

        Text in double quotes is decoded as JSON, in single quotes with '' made ', and a list's items are
        joined with "; ". Text on the lines below the key, after | or >, is joined with spaces. A missing or
        empty property is "". No YAML parser: the pipeline reads lines too.
        """
        lines = self.text.split("\n---", 1)[0].split("\n")
        for i, line in enumerate(lines):
            if not (m := re.match(rf"{re.escape(key)}:(.*)$", line)):
                continue
            rest = m.group(1).strip()
            if re.fullmatch(r"[|>][+-]?", rest):
                block = takewhile(lambda x: not x.strip() or x[0] in " \t", lines[i + 1 :])
                return " ".join(" ".join(block).split())
            if rest:
                return self._scalar(rest, key)
            items = []
            for below in lines[i + 1 :]:
                if not (item := re.match(r"\s+-\s?(.*)$", below)):
                    break
                items.append(self._scalar(item.group(1).strip()))
            return "; ".join(items)
        return ""

    def _scalar(self, text: str, key: str = "") -> str:
        """A YAML scalar's text: JSON's rules in double quotes, '' for ' in single quotes, otherwise as it is.

        Double quotes JSON refuses (an escape only YAML has) fall back to what the pipeline reads: Role.get of the
        property, or for a list's item the item with one quote dropped at each end, as liveness.frontmatter does.
        """
        if len(text) >= 2 and text[0] == text[-1] == '"':
            try:
                decoded = json.loads(text)
            except json.JSONDecodeError:
                return self.get(key) if key else text[1:-1]
            return decoded if isinstance(decoded, str) else text[1:-1]
        if len(text) >= 2 and text[0] == text[-1] == "'":
            return text[1:-1].replace("''", "'")
        return text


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
    for p in roles.index_notes(cfg, archived):
        try:
            text = files.read_note(p)
        except (OSError, files.NotTextError, files.InCloud) as e:
            if on_error is None:
                raise
            on_error(p, e)
            continue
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

    Built from fixed words and the reasons add.py gave, each naming its rule and setting, so nothing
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
            points.append(f"**Found on:** {found}")
            points.append(
                f"**{EMPLOYER_PAGE}:** [{job['text_from']}]({md_url(page)}). The advert's text is from there."
            )
        else:
            points.append(f"**Found on:** {found}. The advert link leads to the employer's own page.")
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
        roles.FIT: roles.inert("\n".join(fit)),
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
    common.write_note(folder / f"{roles.AD}.md", roles.ad_note(job))
    light = roles.light_sections(job["research"]) if job.get("research") else None
    common.write_note(folder / f"{roles.COMPANY}.md", roles.company_note(light, "light" if light else ""))
    common.write_note(folder / f"{roles.APPLICATION}.md", roles.application_note(cfg, name))
    common.write_note(index, roles.with_sections(top, index_body(job)))
    return index


def publish(job: Job, cfg: Config, status: str = names.SHORTLISTED, addresses: tuple[str, ...] = ()) -> Path | None:
    """Write a new role's notes, unless the tracker has it already. Returns the Index.md path, or None.

    The check and the write are one step under the state lock, so a role another process added
    since the gate ran, by its advert's address or its company and title, is never added twice. A role
    that is refused is logged with the reason, as a wrong match would hide it.
    `addresses` are other addresses the role is known by, such as the one you gave `add`.
    """
    with locked():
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
    """Text from a job board, safe inside Markdown emphasis or link text."""
    return re.sub(r"([\\`*_\[\]()<>#|])", r"\\\1", s or "").replace("<%", "<\\%")  # Templater: see inert


def md_url(u: str) -> str:
    """A URL safe as a Markdown link target, even with spaces or brackets in it."""
    return "<" + (u or "").replace("<", "%3C").replace(">", "%3E").replace(" ", "%20") + ">"


def coverage_lines(cfg: Config, stats: dict[str, Any]) -> list[str]:
    """The run note's Coverage section: how today's roles were found, and what the pipeline can't see."""
    c = stats.get("coverage")
    lines = ["## Coverage", ""]
    if c is None:
        return [*lines, "Not measured on a rerun from saved adverts.", ""]
    total = sum(c.values())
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
    if cfg.get("manual_check"):
        lines += ["### Check by hand", "", "Careers pages the pipeline cannot read:", ""]
        lines += [
            f"- [{md_text(m['name'])}]({md_url(m['url'])})" + (f": {m['note']}" if m.get("note") else "")
            for m in cfg["manual_check"]
        ] + [""]
    return lines


def role_link(cfg: Config, job: Job) -> str:
    """A link to the role a listing is tracked as, in whichever folder it is, or its name when there is none."""
    if index := tracked_as(cfg, job):
        return roles.link(cfg, roles.name_of(index))
    return f"{md_text(company_of(job))}, {md_text(job['title'])}"


def source_lines(h: dict[str, Any]) -> list[str]:
    """The run note's Sources section from run.source_health: each kind's counts, and which gave nothing."""
    if not h:
        return []
    lines = ["## Sources", "", "| Source | Checked | Adverts | Down |", "|---|---|---|---|"]
    lines += [f"| {k} | {n} | {c} | {d} |" for k, (n, c, d) in sorted(h["by_kind"].items(), key=lambda x: -x[1][1])]
    lines += [""]
    if h["went_empty"]:
        lines += ["**Returned nothing today but had adverts last run** (check these still work):", ""]
        lines += [f"- {n}" for n in h["went_empty"][:20]] + [""]
    if h.get("feeds_down"):
        lines += ["**These job feeds gave no answer today** (they are tried again in a later run):", ""]
        for kind in sorted({n.split(":")[0] for n in h["feeds_down"]}):
            down = [n.partition(":")[2] for n in h["feeds_down"] if n.split(":")[0] == kind]
            which = f" ({', '.join(down)})" if len(down) <= 4 and down != ["None"] else ""
            lines.append(f"- {kind}: {len(down)} of {h['by_kind'][kind][0]}{which}")
        lines.append("")
    if h["down"]:
        lines += [
            f"{len(h['down'])} of {h['boards']} company job boards gave no answer (moved, renamed or down). They're kept and retried.",
            "",
        ]
    return lines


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

    It says what was added, left out, closed and edited, and how the sources did.
    """
    cfg["runs_dir"].mkdir(parents=True, exist_ok=True)
    lines = [
        "---",
        f"date: {started:%Y-%m-%d}",
        "tags:",
        "  - job-run",
        "---",
        "",
        f"- Adverts collected: {stats['collected']}",
        f"- Passed the rules: {stats['gated']}",
        f"- Reviewed by Claude: {stats['reviewed']}",
        f"- Added to the tracker: {len(added)}",
        *(
            [f"- Left for the next run, as Claude was out of reach: {left}"]
            if (left := stats.get("left_for_next"))
            else []
        ),
        "",
    ]
    if added:
        lines += ["## New roles", ""] + [f"- {roles.link(cfg, roles.name_of(p))}" for p in added] + [""]
    else:
        lines += ["No new roles fit your skills today.", ""]
    if stats.get("changed"):
        lines += [
            "## Tracked adverts that changed",
            "",
            "Reread these before applying: the employer edited the advert.",
            "",
        ]
        lines += [f"- {roles.link(cfg, n)}" for n in stats["changed"]] + [""]
    if stats.get("board_only"):
        lines += [
            "## Only on job boards",
            "",
            "No advert found on these employers' own careers pages. Look for one before applying.",
            "",
        ]
        lines += [f"- {role_link(cfg, j)} ({j['src']})" for j in stats["board_only"]] + [""]
    lines += coverage_lines(cfg, stats)
    if stats.get("edited"):
        lines += ["## Reviewed again after an edit", ""]
        lines += [
            f"- {md_text(company_of(j))}, {md_text(j['title'])}: {j['verdict'].get('decision', '')} ({j['verdict'].get('skills_fit', '')})"
            for j in stats["edited"]
        ] + [""]
    if borderline:
        lines += [
            "## Borderline, not added",
            "",
            "These fit on paper but lean on gaps. Add one by hand if it appeals.",
            "",
        ]
        lines += [
            f"- [{md_text(company_of(j))}, {md_text(j['title'])}]({md_url(j['url'])}): "
            f"{roles.inline(j['verdict'].get('reason', ''))} Gaps: {roles.inline(j['verdict'].get('gaps', ''))}"
            for j in borderline
        ] + [""]
    if near:
        lines += (
            ["## Reviewed but left out", ""]
            + [
                f"- {md_text(company_of(j))}, {md_text(j['title'])}: {roles.inline(j['verdict'].get('reason', ''))}"
                for j in near[:15]
            ]
            + [""]
        )
    checked, closed = stats.get("live", (0, []))
    if checked:
        lines += ["## Tracked roles", "", f"Checked {checked} roles not yet applied for."]
        lines += [f"- Closed: {roles.link(cfg, c)}" for c in closed] or ["All still open."]
        lines += [""]
    if sources := source_lines(stats.get("health") or {}):
        lines += sources
        if skipped := [md_text(t) for t in settings.corrections(cfg) if t.startswith("watchlist:")]:
            lines += ["**To correct in config.toml:**", "", *[f"- {t}" for t in skipped], ""]
    if stats["dropped"]:
        lines += (
            ["## Dropped by the rules", ""]
            + [f"- {k}: {v}" for k, v in sorted(stats["dropped"].items(), key=lambda x: -x[1])]
            + [""]
        )
    lines += rule_lines(cfg, stats.get("discards", []))
    with note_lock():  # from finding the name free to writing the note
        p = new_run_note(cfg["runs_dir"], started)
        common.write_note(p, "\n".join(lines))
    return p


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


def rule_lines(cfg: Config, discards: list[dict[str, Any]]) -> list[str]:
    """ "Check the rules": dropped roles that look like your kind, so a wrong rule shows instead of losing jobs silently.

    A role dropped for its place is listed only when the place is on none of the lists: one line for each place, and
    at most PLACES_SHOWN of them.
    """
    yours = matcher(cfg["core_titles"]) if cfg["core_titles"] else title_matcher(cfg["job_titles"])
    drops = [d for d in discards if yours.search(d["title"]) and d["rule"] != gate.LISTED_TWICE]
    risky = [d for d in drops if d["rule"] not in gate.PLACE_RULES][:25]
    unknown: dict[str, list[dict[str, Any]]] = {}
    for d in drops:
        if d["rule"] in gate.PLACE_RULES and d.get("place") == "unknown":
            unknown.setdefault(d["loc"], []).append(d)

    def role(d: dict[str, Any]) -> str:
        return f"[{md_text(d['co'])}, {md_text(d['title'])}]({md_url(d['url'])})"

    lines = ["## Check the rules", ""] if risky or unknown else []
    if risky:
        lines += [
            "Roles a rule dropped today whose titles look like yours. If one should have passed, the rule in `config.toml` needs changing.",
            "",
            *[f"- {d['rule']}: {role(d)}" for d in risky],
            "",
        ]
    if unknown:
        lines += [
            "Roles dropped for a place rolecrawl does not know. If you could reach one, add it to `commutable`. Places it knows are left out.",
            "",
        ]
        for place, there in list(unknown.items())[:PLACES_SHOWN]:
            more = f", and {len(there) - 1} more there" if len(there) > 1 else ""
            lines.append(f"- {md_text(place)}: {role(there[0])}{more}")
        if len(unknown) > PLACES_SHOWN:
            lines.append(f"- {len(unknown) - PLACES_SHOWN} more places, in the day's discards file")
        lines.append("")
    return lines


def schedule_words(cfg: Config) -> str:
    """When runs are due, as a person would say it: "every day at 10:00", "on weekdays at 07:00 and 13:00"."""
    days = cfg["run_days"]
    when = "every day" if days == "daily" else ("on weekdays" if days == "weekdays" else "on " + ", ".join(days))
    return f"{when} at {' and '.join(cfg['run_times'])}"


PLACES_SHOWN = 10  # in "Check the rules": a list much longer than this is not read
STATUS_LINES = ("Last run", "Last attempt", "Claude API this month", "Watcher", "Drafting now", "Only in the cloud")


def status_lines(path: Path) -> dict[str, str]:
    """What Status.md says now, by label, so a run and the watcher each change their own lines only."""
    found = {}
    for line in files.note_text(path).splitlines() if path.exists() else []:
        m = re.match(r"- \*\*(.+?):\*\* (.*)$", line)
        if m and m.group(1) in STATUS_LINES:
            found[m.group(1)] = m.group(2)
    return found


def save_status(cfg: Config, lines: dict[str, str]) -> Path:
    """Write Status.md from its lines, in a fixed order, only when something in it changed."""
    path: Path = cfg["tracker_dir"] / "Status.md"
    out = ["---", "tags:", "  - job-status", "---", ""]
    out += [f"- **{label}:** {lines[label]}" for label in STATUS_LINES if lines.get(label)]
    out += [
        "",
        (
            f"Runs are due {schedule_words(cfg)}. If Last run is more than a day old and no Last attempt says why, "
            "the runs have stopped. If Watcher is more than half an hour old, nothing is acting on the board. "
            f"Either way, check that rolecrawl is still running: {files.program()} schedule --show on a computer, "
            "docker compose ps on a server."
        ),
        "",
    ]
    text = "\n".join(out)
    if not path.exists() or files.note_text(path) != text:  # every write is a revision for a sync tool
        path.parent.mkdir(parents=True, exist_ok=True)
        common.write_note(path, text)
    return path


def write_status(
    cfg: Config, when: str, added: int | None = None, spent: float | None = None, problem: str = ""
) -> Path:
    """Record a run in Status.md beside the tracker: one that finished, or an attempt that stopped and why.

    A notification can fail to arrive, so this is the health signal in the place you already
    look. A run that stops says why here; a date that is days old says the runs themselves
    have stopped. `spent` is the month's API use, on that backend.
    """
    with locked():  # from reading its lines to writing them, so the watcher's lines are never lost
        lines = status_lines(cfg["tracker_dir"] / "Status.md")
        if added is None:  # this attempt stopped: keep what the last finished run said
            lines.setdefault("Last run", "none has finished yet")
            lines["Last attempt"] = f"{when}, stopped: {problem}"
        else:
            lines["Last run"] = f"{when}, {added} role{'s' if added != 1 else ''} added"
            lines.pop("Last attempt", None)
        if spent is not None:
            budget = float(cfg.get("monthly_budget") or 0)
            lines["Claude API this month"] = f"${spent:.2f}" + (f" of ${budget:.2f}" if budget else "")
        return save_status(cfg, lines)


def tell_hung_run(cfg: Config, when: str) -> bool:
    """Say in Status.md, and once in an alert, that a run has gone on for too long. Whether one has."""
    why, first = common.hung_run()
    if first:
        alerts.send(cfg, names.ALERT + names.RUN_STOPPED, why)
        alerts.heartbeat(cfg, ok=False, detail=why)
        try:
            write_status(cfg, when, problem=why)
        except (OSError, ValueError, common.StateBusyError):
            log.exception("could not write in the status note that a run goes on for too long")
    return bool(why)


def write_watcher_status(cfg: Config, when: str, drafting: list[str], waiting: str = "", cloud: int = 0) -> Path:
    """Record in Status.md that the board is being watched, and what is being drafted or why drafting and adding are waiting.

    `cloud` is how many notes the watcher left unread because they are only in the cloud (decision 0012).
    """
    with locked():  # from reading its lines to writing them, so a run's lines are never lost
        lines = status_lines(cfg["tracker_dir"] / "Status.md")
        lines["Watcher"] = f"last checked the board at {when}" + (
            f". {names.WAITING[0].upper()}{names.WAITING[1:]}: {waiting}" if waiting else ""
        )
        if drafting:
            lines["Drafting now"] = ", ".join(sorted(drafting)) + ". A draft usually takes 5 to 15 minutes."
        else:
            lines.pop("Drafting now", None)
        if cloud:
            lines["Only in the cloud"] = cloud_line(cloud)
        else:
            lines.pop("Only in the cloud", None)
        return save_status(cfg, lines)


def cloud_line(n: int) -> str:
    """Status.md's line for the notes the watcher skips because they are only in the cloud, and how to fix it."""
    notes = "1 note is" if n == 1 else f"{n} notes are"
    return (
        f"{notes} only in the cloud, so the watcher skips {'it' if n == 1 else 'them'}. "
        f"Keep the vault downloaded: {files.IN_THE_CLOUD}."
    )


def notify(added: list[Path], stats: dict[str, Any] | None = None) -> None:
    """A desktop notification summarising the run, where the system has one (notify.desktop)."""
    msg = f"{len(added)} new role{'s' if len(added) != 1 else ''} in your tracker" if added else "No new roles today"
    stats = stats or {}
    closed = stats.get("live", (0, []))[1]
    if closed:
        msg += f". {len(closed)} tracked role{'s' if len(closed) != 1 else ''} closed"
    health = stats.get("health") or {}
    if health.get("went_empty") or health.get("feeds_down") or stats.get("errors"):
        msg += ". Some sources or reviews failed: see the run note"
    desktop("rolecrawl", msg, urgent=False)
