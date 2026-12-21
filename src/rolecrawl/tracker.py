#!/usr/bin/env python3
"""Write the Obsidian tracker: the Bases file, its CSS snippet and the property types.

Usage:
  ./rolecrawl tracker     run after changing views or columns

It overwrites `Job search tracker.base` (in the tracker folder, next to Roles/), the vault's
`job-tracker.css` snippet and the tracker's entries in `.obsidian/types.json`. It never
touches the role notes.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import files, places, roles, ui
from .common import Config, config

# The board's columns, in order. You move a card between them; the ones marked "pipeline" are set for you.
STATUSES = [
    "To add",  # you: add this advert
    "Adding",  # pipeline: the advert is being added
    "Add failed",  # pipeline: the reason is in the card's `why_failed`
    "Shortlisted",  # pipeline: a new role that fits
    "Generate",  # you: draft the CV and cover letter for this one
    "Drafting",  # pipeline: a draft is being written
    "Draft failed",  # pipeline: the draft stopped; the reason is in the role's Application note
    "Ready to apply",  # pipeline: the drafts are written and checked
    "Applied",
    "Interviewing",
    "Offer",
    "Rejected",
    "Not applying",  # you: the role leaves the board and is kept in Archive/
]
BEFORE_APPLYING = STATUSES[: STATUSES.index("Applied")]
DONE = ["Applied", "Rejected", "Not applying", "Interviewing", "Offer"]
# The columns a card you add shows in: you add an advert with the plus on To add (roles.stubs). Added is left
# out, so a stub the watcher has finished with leaves the board.
STUB_COLUMNS = [roles.TO_ADD, roles.ADDING, roles.ADD_FAILED]
BASE = "Job search tracker.base"
INDEX_ONLY = f"file.basename == {json.dumps(roles.INDEX)}"


def q(s: str) -> str:
    """A YAML-safe quoted string (JSON strings are valid YAML)."""
    return json.dumps(s, ensure_ascii=False)


def pill(prop: str, prefix: str) -> str:
    """A Bases formula that shows a property as a coloured pill, styled by its value.

    The pill holds the value alone: a card prints each property's display name above it.
    """
    return (
        f'if(note.{prop}, html("<span class=\'jt-pill jt-{prefix}-" + note.{prop}.lower().replace(" ", "-") + '
        f'"\'>" + note.{prop} + "</span>"), "")'
    )


def flag(prop: str, css: str, label: str) -> str:
    return f'if(note.{prop}, html("<span class=\'jt-pill {css}\'>{label}</span>"), "")'


# The closing date as a pill: grey when it's more than a week off, orange inside a week, red once it has passed.
# Most adverts give none, and an empty field shows as a dash that reads as broken, so that case says so in words.
CLOSES = (
    'if(note.closes, html("<span class=\'jt-pill " + '
    'if(note.closes < today(), "jt-late", if(note.closes <= (today() + "7d"), "jt-due", "jt-soon")) + "\'>" + '
    'if(note.closes < today(), "Closed ", "Closes ") + note.closes.format("D MMM") + "</span>"), "None stated")'
)

FORMULAS = {
    # Every role's note is called Index, so the role's name comes from its properties instead. A card you add
    # has neither, so it shows its own title: the company you typed.
    "role": 'if(note.company, file.asLink(note.company + ", " + note.role), file.asLink(file.basename))',
    "status_pill": pill("status", "s"),
    "skills_pill": pill("skills", "r"),
    "values_pill": pill("values", "r"),
    "listing_pill": pill("listing", "l"),
    "due": CLOSES,
    "follow_up_due": 'if(note.follow_up && note.follow_up <= today(), html("<span class=\'jt-pill jt-due\'>Follow up</span>"), "")',
    "flags": " + ".join(
        [
            flag("needs_check", "jt-check", "Needs a look"),
            flag("advert_changed", "jt-changed", "Advert changed"),
        ]
    ),
    "advert_link": 'if(note.advert, link(note.advert, "Open advert"), "")',
}


def pay_formula(symbol: str) -> str:
    """'£60k to £85k', 'Up to £75k' or 'Pay unknown', from the pay_min and pay_max numbers."""
    s = symbol.replace('"', "")
    return (
        f'if(note.pay_max, if(note.pay_min, "{s}" + (note.pay_min / 1000).toFixed(0) + "k to {s}", "Up to {s}") '
        '+ (note.pay_max / 1000).toFixed(0) + "k" + if(note.pay_basis == "Market rate", " (market)", ""), "Pay unknown")'
    )


COLUMN_NAMES = {
    "formula.role": "Role",
    "formula.status_pill": "Status",
    "formula.skills_pill": "Skills",
    "formula.values_pill": "Values",
    "note.location": "Location",
    "formula.listing_pill": "Listing",
    "formula.due": "Due",
    "formula.pay": "Pay",
    "formula.advert_link": "Advert",
    "note.pay_basis": "Pay based on",
    "note.pay_advertised": "Advertised pay",
    "note.employment": "Employment",
    "note.found": "Found",
    "note.posted": "Posted",
    "note.closes": "Closes",
    "note.applied": "Applied",
    "note.status": "Status (edit)",
    "note.skills": "Skills (edit)",
    "note.values": "Values (edit)",
    "formula.follow_up_due": "Follow up",
    "note.follow_up": "Follow up on",
    "note.contact": "Contact",
    "note.referral": "Referral",
    "note.years_asked": "Years asked",
    "note.confidence": "Confidence",
    "note.why_not": "Why not",
    "formula.flags": "To check",
    "note.needs_check": "Needs a look",
    "note.advert_changed": "Advert changed on",
    "note.advert": "Advert link",
    "note.draft_when_added": "Draft when added",
}

PROPERTY_TYPES = {
    "found": "date",
    "applied": "date",
    "posted": "date",
    "closes": "date",
    "follow_up": "date",
    "referral": "checkbox",
    "years_asked": "number",
    "pay_min": "number",
    "pay_max": "number",
    "needs_check": "checkbox",
    "advert_changed": "date",
    "research": "checkbox",
    "draft_when_added": "checkbox",  # a card you add: draft the role once it is added
}

# What a card on the board shows, top to bottom: only what decides your next move.
CARD = [
    "formula.role",
    "formula.skills_pill",
    "formula.values_pill",
    "note.location",
    "formula.listing_pill",
    "formula.due",
    "formula.pay",
    # The two fields of a card you add: Obsidian gives a note made with the plus an empty key for each, to fill in.
    "note.advert",
    "note.draft_when_added",
]


def view(
    kind: str,
    name: str,
    columns: list[str],
    filters: list[str] | None = None,
    sort: list[tuple[str, str]] | None = None,
    group: str | None = None,
    group_order: list[str] | None = None,
) -> list[str]:
    """The YAML lines for one view of the base."""
    out = [f"  - type: {kind}", f"    name: {q(name)}"]
    if filters:
        out += ["    filters:", "      and:"] + [f"        - {q(f)}" for f in filters]
    if group:
        out += ["    groupBy:", f"      property: {group}", "      direction: ASC"]
    if group_order:
        out += ["    groupOrder:"] + [f"      - {q(g)}" for g in group_order]
    out += ["    order:"] + [f"      - {c}" for c in columns]
    if sort:
        out += ["    sort:"] + [f"      - property: {p}\n        direction: {d}" for p, d in sort]
    return out


def base_yaml(roles_folder: str, symbol: str = "£") -> str:
    """The whole .base file: filters, formulas, column names and the five views."""
    still_open = [f'note.status != "{s}"' for s in DONE]
    y = ["filters:", "  and:", f"    - {q('file.inFolder(' + q(roles_folder) + ')')}", "    - or:"]
    # Every role's Index, and a card you add while it is in a column of its own (decision 0008, section 7).
    y += [f"        - {q(f)}" for f in [INDEX_ONLY, *(f"note.status == {q(s)}" for s in STUB_COLUMNS)]]
    y += ["formulas:"]
    y += [f"  {k}: {q(v)}" for k, v in (FORMULAS | {"pay": pay_formula(symbol)}).items()]
    y += ["properties:"]
    for k, v in COLUMN_NAMES.items():
        y += [f"  {k}:", f"    displayName: {q(v)}"]
    y += ["views:"]
    y += view("kanban", "Pipeline", CARD, group="note.status", group_order=STATUSES)
    y += view(
        "table",
        "Open roles",
        [
            "formula.role",
            "formula.status_pill",
            "formula.skills_pill",
            "formula.values_pill",
            "note.location",
            "formula.listing_pill",
            "formula.due",
            "formula.pay",
            "formula.flags",
            "note.employment",
            "note.years_asked",
            "formula.advert_link",
            "note.posted",
            "note.found",
        ],
        filters=[INDEX_ONLY, *still_open],
        sort=[("note.status", "ASC")],
    )
    y += view(
        "table",
        "Applied",
        ["formula.role", "formula.status_pill", "note.applied", "note.location", "formula.advert_link"],
        filters=[INDEX_ONLY, *(f'note.status != "{s}"' for s in BEFORE_APPLYING)],
        sort=[("note.applied", "DESC")],
    )
    y += view(
        "table",
        "Follow up",
        [
            "formula.role",
            "formula.status_pill",
            "formula.follow_up_due",
            "note.applied",
            "note.follow_up",
            "note.contact",
            "note.referral",
            "formula.advert_link",
        ],
        filters=[INDEX_ONLY, 'note.status == "Applied" || note.status == "Interviewing"'],
        sort=[("note.follow_up", "ASC")],
    )
    y += view(
        "table",
        "All roles",
        [
            "formula.role",
            "formula.status_pill",
            "formula.skills_pill",
            "formula.values_pill",
            "formula.pay",
            "note.pay_basis",
            "note.location",
            "note.employment",
            "note.confidence",
            "note.why_not",
            "formula.advert_link",
            "note.found",
        ],
        filters=[INDEX_ONLY],
        sort=[("note.status", "ASC")],
    )
    return "\n".join(y) + "\n"


def base_for(cfg: Config) -> str:
    """The base file for these settings, as this version writes it."""
    return base_yaml(cfg["roles_folder"], places.CURRENCIES[places.currency(cfg)]["symbol"])


def main() -> None:
    ui.parser(
        "Write the tracker's views, its colours and its property types into your vault, replacing earlier ones.",
        [f"{files.program()} tracker"],
    ).parse_args()
    cfg = config()
    vault = Path(cfg["vault"])
    cfg["tracker_dir"].mkdir(parents=True, exist_ok=True)
    (cfg["tracker_dir"] / BASE).write_text(base_for(cfg))
    snippets = vault / ".obsidian" / "snippets"
    snippets.mkdir(parents=True, exist_ok=True)
    (snippets / "job-tracker.css").write_text(files.find("templates/job-tracker.css").read_text())
    types_file = vault / ".obsidian" / "types.json"
    types = json.loads(types_file.read_text()) if types_file.exists() else {}
    types.setdefault("types", {}).update(PROPERTY_TYPES)
    types_file.write_text(json.dumps(types, indent=2))
    ui.ok("Wrote the tracker views, CSS snippet and property types")


if __name__ == "__main__":
    main()
