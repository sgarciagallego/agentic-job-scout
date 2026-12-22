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

from . import files, names, places, roles, ui
from .common import Config, config

# The board's columns, in order: names.py holds them, with who sets each.
STATUSES = names.STATUSES
BEFORE_APPLYING = STATUSES[: STATUSES.index(names.APPLIED)]
DONE = [names.APPLIED, names.REJECTED, names.NOT_APPLYING, names.INTERVIEWING, names.OFFER]
# The columns a card you add shows in: you add an advert with the plus on To add (roles.stubs). Added is left
# out, so a stub the watcher has finished with leaves the board.
STUB_COLUMNS = [names.TO_ADD, names.ADDING, names.ADD_FAILED]
BASE = "Job search tracker.base"
CSS = "job-tracker.css"  # the snippet, in the vault's .obsidian/snippets/
INDEX_ONLY = f"file.basename == {json.dumps(roles.INDEX)}"


def q(s: str) -> str:
    """A YAML-safe quoted string (JSON strings are valid YAML)."""
    return json.dumps(s, ensure_ascii=False)


def pill(prop: str, prefix: str) -> str:
    """A Bases formula that shows a property as a coloured pill, styled by its value.

    The pill's class is `prefix` and then the value in lower case with hyphens, as names.status_class
    makes it. The pill holds the value alone: a card prints each property's display name above it.
    """
    return (
        f'if(note.{prop}, html("<span class=\'jt-pill {prefix}" + note.{prop}.lower().replace(" ", "-") + '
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
    "status_pill": pill("status", names.STATUS_CLASS),
    "skills_pill": pill("skills", "jt-r-"),
    "values_pill": pill("values", "jt-r-"),
    "listing_pill": pill("listing", "jt-l-"),
    "due": CLOSES,
    "follow_up_due": 'if(note.follow_up && note.follow_up <= today(), html("<span class=\'jt-pill jt-due\'>Follow up</span>"), "")',
    "flags": " + ".join(
        [
            flag("needs_check", "jt-check", "Needs a look"),
            flag("advert_changed", "jt-changed", "Advert changed"),
        ]
    ),
    "advert_link": f'if({names.ADVERT.column}, link({names.ADVERT.column}, "Open advert"), "")',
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
    names.ADVERT.column: names.ADVERT.label,
    names.DRAFT_WHEN_ADDED.column: names.DRAFT_WHEN_ADDED.label,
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
    names.DRAFT_WHEN_ADDED.key: "checkbox",  # a card you add: draft the role once it is added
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
    names.ADVERT.column,
    names.DRAFT_WHEN_ADDED.column,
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
        filters=[INDEX_ONLY, f"note.status == {q(names.APPLIED)} || note.status == {q(names.INTERVIEWING)}"],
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


def paths(cfg: Config) -> tuple[Path, Path, Path]:
    """Where the tracker's views go: the base file, the CSS snippet and the vault's property types."""
    obsidian = Path(cfg["vault"]) / ".obsidian"
    return cfg["tracker_dir"] / BASE, obsidian / "snippets" / CSS, obsidian / "types.json"


def write(cfg: Config) -> tuple[Path, Path, Path]:
    """Write the base file and the CSS snippet over the earlier ones, and add rolecrawl's types to types.json."""
    base, css, types_file = paths(cfg)
    base.parent.mkdir(parents=True, exist_ok=True)
    files.write_text(base, base_for(cfg))
    css.parent.mkdir(parents=True, exist_ok=True)
    files.write_text(css, files.find(f"templates/{CSS}").read_text(encoding="utf-8"))
    types = json.loads(types_file.read_text(encoding="utf-8")) if types_file.exists() else {}
    types.setdefault("types", {}).update(PROPERTY_TYPES)
    files.write_text(types_file, json.dumps(types, indent=2))
    return base, css, types_file


def main() -> None:
    ap = ui.parser(
        "Write the tracker's views, its colours and its property types into your vault, replacing earlier ones.",
        [f"{files.program()} tracker --dry-run", f"{files.program()} tracker"],
    )
    ap.add_argument("--dry-run", action="store_true", help="list the files it would write, change nothing")
    args = ap.parse_args()
    cfg = config()
    base, css, types_file = paths(cfg)
    if args.dry_run:  # the files it would write are the preview's result: stdout
        with ui.result():
            ui.item(f"{ui.short(base)}  replaced")
            ui.item(f"{ui.short(css)}  replaced")
            ui.item(f"{ui.short(types_file)}  rolecrawl's property types added, yours kept")
        ui.hint("Nothing changed. Run it without --dry-run to write them.")
        return
    write(cfg)
    ui.ok(f"Wrote {ui.short(base)}", "the board and its views")
    ui.ok(f"Wrote {ui.short(css)}", "the board's colours")
    ui.ok(f"Updated {ui.short(types_file)}", "the role properties' types")


if __name__ == "__main__":
    main()
