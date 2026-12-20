"""Stage 5, publish: write each approved role as a folder of notes the Bases tracker shows.

Each role gets Index.md (the tracker's note), Ad.md, Research.md and Application
Documents.md in its own folder (see roles.py). New roles arrive with status "Shortlisted".
Existing notes are never overwritten, so statuses and notes you've edited stay as they are.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from . import roles
from .common import Config, Job, key, today
from .liveness import frontmatter
from .research import light_section
from .settings import matcher

# Every role note's properties, in this order. Notes from the older one-file layout are moved
# into folders by ./rolecrawl migrate, which keeps their properties as they are.
PROPERTIES = [
    "company", "role", "advert", "source",                       # the role
    "remote", "employment",                                       # where and on what terms
    "pay_min", "pay_max", "pay_basis", "pay_advertised",         # pay, a year, in your currency
    "skills_fit", "mission", "confidence", "years_asked", "needs_check", "research",  # fit
    "status", "listing", "found", "posted", "applied", "advert_changed",              # progress
    "follow_up", "contact", "referral", "why_not",               # follow-up
    "tags",
]  # fmt: skip
DATES = {"found", "posted", "applied", "advert_changed", "follow_up"}


def frontmatter_block(props: dict[str, Any]) -> list[str]:
    """YAML frontmatter lines for a role note, every property in PROPERTIES order.

    Text is JSON-quoted, numbers and booleans bare, dates bare (YYYY-MM-DD), and a
    missing value is left empty so the property still shows in Obsidian.
    """
    lines = ["---"]
    for k in PROPERTIES:
        v = props.get(k)
        if k == "tags":
            lines += ["tags:"] + [f"  - {tag}" for tag in (v or ["job-role"])]
        elif v is None or (v == "" and k in DATES):
            lines.append(f"{k}:")
        elif isinstance(v, bool):
            lines.append(f"{k}: {str(v).lower()}")
        elif isinstance(v, int) or k in DATES:
            lines.append(f"{k}: {v}")
        else:
            lines.append(f"{k}: {json.dumps(str(v), ensure_ascii=False)}")
    return [*lines, "---", ""]


def known_roles(cfg: Config) -> set[str]:
    """Company|title keys and advert URLs of every role already in the vault."""
    known = set()
    for p in roles.index_notes(cfg):
        text = p.read_text()
        known.add(key({"co": frontmatter(text, "company"), "title": frontmatter(text, "role")}))
        if advert := frontmatter(text, "advert"):
            known.add(advert)
    return known


def company_of(job: Job) -> str:
    """The company's own name from Claude's review, or the job board's ID if it gave none."""
    return str((job.get("verdict") or {}).get("company_name") or job["co"])


def note_name(job: Job) -> str:
    """The role's folder name: "Company, Title - Location" (see roles.folder_name)."""
    return roles.folder_name(company_of(job), job["title"], roles.where_label((job.get("verdict") or {}).get("remote")))


def write_note(job: Job, cfg: Config) -> Path | None:
    """Write a new role's folder, with its Index.md at status Shortlisted. None if it already exists.

    Returns the Index.md path. Each file is written once: every write is a new revision for
    sync tools such as Obsidian LiveSync.
    """
    v, p = job["verdict"], job["pay_info"]
    props = {
        "company": company_of(job),
        "role": job["title"],
        "advert": job["url"],
        "source": job["src"],
        "remote": v.get("remote") or "Unclear",
        "employment": v.get("employment") or "Not stated",
        "pay_min": p["pay_min"],
        "pay_max": p["pay_max"],
        "pay_basis": p["pay_basis"],
        "pay_advertised": p["pay_advertised"],
        "skills_fit": v["skills_fit"],
        "mission": v["mission"],
        "confidence": v.get("confidence", ""),
        "years_asked": job.get("years"),
        "needs_check": bool(v.get("needs_check")),
        "research": bool(job.get("research")),
        "status": "Shortlisted",
        "listing": "Open",
        "found": today(),
        "posted": job["date"] if re.match(r"\d{4}-\d{2}-\d{2}$", job.get("date", "")) else None,
        "referral": False,
    }
    fm = frontmatter_block(props)
    eligibility = [f"- **Listed as:** {job['loc'] or 'no location given'}"]
    if v.get("eligibility_note"):
        eligibility.append(f"- **Note:** {v['eligibility_note']}")
    eligibility.append(f"- **Pay:** {p['detail']}")
    if job.get("via"):
        eligibility.append(f"- **Found on:** {job['via']}. The advert link is the employer's own posting.")
    elif job.get("board_only"):
        eligibility.append(
            f"- **Found on:** {job['src']} only. No posting found on the employer's own careers page: "
            "look for one before applying, as applying direct tends to work better."
            + (
                f" They seem to post on {job['platform']}, which the pipeline can't read yet."
                if job.get("platform")
                else ""
            )
        )
    body = [
        f"# {company_of(job)}: {job['title']}",
        "",
        "## Eligibility and pay",
        "",
        *eligibility,
        "",
        "## What they do",
        "",
        v["what_they_do"],
        "",
        "## Why it fits",
        "",
        v["reason"],
        "",
        "## Gaps and notes",
        "",
        v["gaps"] or "None found.",
        "",
    ]
    if job.get("age") and job["age"] > 90:
        body += [
            "## Listing age",
            "",
            f"Posted {job['age']} days ago. Long-open adverts are often evergreen or ghost jobs: confirm it's a live opening before tailoring.",
            "",
        ]
    if job.get("edited"):
        body += [
            "## Advert edited",
            "",
            f"Reviewed again on {today()} because the advert changed after an earlier review.",
            "",
        ]
    if v.get("would_change"):
        body += ["## Check before applying", "", v["would_change"], ""]
    name = note_name(job)
    body += [
        "## In this folder",
        "",
        f"- {roles.link(cfg, name, roles.AD, 'The advert, word for word')}",
        f"- {roles.link(cfg, name, roles.RESEARCH, 'Company research')}",
        f"- {roles.link(cfg, name, roles.DOCUMENTS, 'Application documents')}",
        "",
    ]
    folder: Path = cfg["roles_dir"] / name
    index = folder / f"{roles.INDEX}.md"
    if index.exists():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{roles.AD}.md").write_text(roles.ad_note(job, company_of(job)))
    light = light_section(job["research"]) if job.get("research") else None
    (folder / f"{roles.RESEARCH}.md").write_text(roles.research_note(name, light))
    (folder / f"{roles.DOCUMENTS}.md").write_text(roles.documents_note(cfg, name))
    index.write_text("\n".join(fm + body))
    return index


def md_text(s: str) -> str:
    """Text from a job board, safe inside Markdown emphasis or link text."""
    return re.sub(r"([\\`*_\[\]()<>#|])", r"\\\1", s or "")


def md_url(u: str) -> str:
    """A URL safe as a Markdown link target, even with spaces or brackets in it."""
    return "<" + (u or "").replace("<", "%3C").replace(">", "%3E").replace(" ", "%20") + ">"


def coverage_lines(cfg: Config, stats: dict[str, Any]) -> list[str]:
    """The run note's Coverage section: how today's roles were found, and what the pipeline can't see."""
    c = stats.get("coverage")
    lines = ["## Coverage", ""]
    if c is None:
        return [*lines, "Not measured on a rerun from saved listings.", ""]
    total = sum(c.values())
    if total:
        seen_direct = c["employer"] + c["board_and_direct"]

        def were(n: int) -> str:
            return "was" if n == 1 else "were"

        lines += [
            (
                f"Of the {total} role{'s' if total != 1 else ''} that passed the rules today, {seen_direct} "
                f"({seen_direct * 100 // total}%) {were(seen_direct)} on an employer's own board the pipeline reads "
                f"({c['employer']} found there, {c['board_and_direct']} found on a job board and then matched), and "
                f"{c['board_only']} {were(c['board_only'])} only on job boards. A falling share means employers are "
                "posting where the pipeline can't look."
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
                "the pipeline can't read, it's a candidate for a new reader."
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
                "Platforms the pipeline can't read yet, by employers seen on them: "
                + ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
                + ".",
            ]
        lines.append("")
    if cfg.get("manual_check"):
        lines += ["### Check by hand", "", "Careers pages the pipeline can't read:", ""]
        lines += [
            f"- [{md_text(m['name'])}]({md_url(m['url'])})" + (f": {m['note']}" if m.get("note") else "")
            for m in cfg["manual_check"]
        ] + [""]
    return lines


def write_run_note(
    cfg: Config, stats: dict[str, Any], added: list[Path], near: list[Job], borderline: list[Job] | tuple[Any, ...] = ()
) -> Path:
    """Write Runs/<date>.md: what was added, left out, closed, edited, and how the sources did."""
    cfg["runs_dir"].mkdir(parents=True, exist_ok=True)
    lines = [
        "---",
        f"date: {today()}",
        "tags:",
        "  - job-run",
        "---",
        "",
        f"# Job search run, {today()}",
        "",
        f"- Listings collected: {stats['collected']}",
        f"- Passed the rules: {stats['gated']}",
        f"- Reviewed by Claude: {stats['reviewed']}",
        f"- Added to the tracker: {len(added)}",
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
            "No posting found on these employers' own careers pages. Look for one before applying.",
            "",
        ]
        lines += [f"- {roles.link(cfg, note_name(j))} ({j['src']})" for j in stats["board_only"]] + [""]
    lines += coverage_lines(cfg, stats)
    if stats.get("edited"):
        lines += ["## Reviewed again after an edit", ""]
        lines += [
            f"- {company_of(j)}, {j['title']}: {j['verdict'].get('decision', '')} ({j['verdict'].get('skills_fit', '')})"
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
            f"- [{company_of(j)}, {j['title']}]({j['url']}): {j['verdict'].get('reason', '')} Gaps: {j['verdict'].get('gaps', '')}"
            for j in borderline
        ] + [""]
    if near:
        lines += (
            ["## Reviewed but left out", ""]
            + [f"- {company_of(j)}, {j['title']}: {j['verdict'].get('reason', '')}" for j in near[:15]]
            + [""]
        )
    checked, closed = stats.get("live", (0, []))
    if checked:
        lines += ["## Tracked roles", "", f"Checked {checked} roles you haven't applied for yet."]
        lines += [f"- Closed: {roles.link(cfg, c)}" for c in closed] or ["All still open."]
        lines += [""]
    h = stats.get("health") or {}
    if h:
        lines += ["## Sources", "", "| Source | Checked | Listings | Down |", "|---|---|---|---|"]
        lines += [
            f"| {k} | {n} | {c} | {d} |" for k, (n, c, d) in sorted(h["by_kind"].items(), key=lambda x: -x[1][1])
        ] + [""]
        if h["went_empty"]:
            lines += ["**Returned nothing today but had listings last run** (check these still work):", ""]
            lines += [f"- {n}" for n in h["went_empty"][:20]] + [""]
        if h["down"]:
            lines += [
                f"{len(h['down'])} of {h['boards']} company boards didn't answer (moved, renamed or down). They're kept and retried."
            ]
            lines += [""]
    if stats["dropped"]:
        lines += (
            ["## Dropped by the rules", ""]
            + [f"- {k}: {v}" for k, v in sorted(stats["dropped"].items(), key=lambda x: -x[1])]
            + [""]
        )
    # Audit: drops that look like your kind of role, so a wrong rule shows up instead of losing jobs silently.
    yours = matcher(cfg["core_titles"] or cfg["job_titles"])
    risky = [
        d
        for d in stats.get("discards", [])
        if yours.search(d["title"]) and d["rule"] not in ("location", "not remote", "not in reach")
    ]
    if risky:
        lines += [
            "## Check the rules",
            "",
            "Roles a rule dropped today whose titles look like yours. If one should have passed, the rule in `config.toml` needs changing.",
            "",
        ]
        lines += [f"- {d['rule']}: [{d['co']}, {d['title']}]({d['url']})" for d in risky[:25]] + [""]
    p: Path = cfg["runs_dir"] / f"{today()}.md"
    p.write_text("\n".join(lines))
    return p


def notify(added: list[Path], stats: dict[str, Any] | None = None) -> None:
    """A desktop notification summarising the run, if notify-send is available."""
    if not shutil.which("notify-send"):
        return
    msg = f"{len(added)} new role{'s' if len(added) != 1 else ''} in your tracker" if added else "No new roles today"
    stats = stats or {}
    closed = stats.get("live", (0, []))[1]
    if closed:
        msg += f". {len(closed)} tracked role{'s' if len(closed) != 1 else ''} closed"
    empty = (stats.get("health") or {}).get("went_empty") or []
    if empty or stats.get("errors"):
        msg += ". Some sources or reviews failed: see the run note"
    subprocess.run(["notify-send", "-a", "Job search", "Job search", msg], check=False)
