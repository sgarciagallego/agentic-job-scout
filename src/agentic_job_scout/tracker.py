#!/usr/bin/env python3
"""Write the Obsidian tracker: the Bases file, its CSS snippet and the property types.

Usage:
  ./scout tracker     run after changing views or columns

It overwrites `Job search tracker.base` (in the tracker folder, next to Roles/), the vault's
`job-tracker.css` snippet and the tracker's entries in `.obsidian/types.json`. It never
touches the role notes.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import places
from .common import config

STATUSES = ["Shortlisted", "Ready to apply", "Applied", "Interviewing", "Offer", "Rejected", "Not applying"]
DONE = ["Applied", "Rejected", "Not applying", "Interviewing", "Offer"]


def q(s: str) -> str:
    """A YAML-safe quoted string (JSON strings are valid YAML)."""
    return json.dumps(s, ensure_ascii=False)


def pill(prop: str, prefix: str) -> str:
    """A Bases formula that shows a property as a coloured pill, styled by its value."""
    return (
        f'if(note.{prop}, html("<span class=\'jt-pill jt-{prefix}-" + note.{prop}.lower().replace(" ", "-") + '
        f'"\'>" + note.{prop} + "</span>"), "")'
    )


def flag(prop: str, css: str, label: str) -> str:
    return f'if(note.{prop}, html("<span class=\'jt-pill {css}\'>{label}</span>"), "")'


FORMULAS = {
    # Every role's note is called Index, so the role's name comes from its properties instead.
    "role": 'file.asLink(note.company + ", " + note.role)',
    "listing_pill": pill("listing", "l"),
    "follow_up_due": 'if(note.follow_up && note.follow_up <= today(), html("<span class=\'jt-pill jt-due\'>Follow up</span>"), "")',
    "status_pill": pill("status", "s"),
    "mission_pill": pill("mission", "r"),
    "fit_pill": pill("skills_fit", "r"),
    "flags": " + ".join(
        [
            flag("needs_check", "jt-check", "Needs a look"),
            flag("advert_changed", "jt-changed", "Advert changed"),
            flag("research", "jt-researched", "Researched"),
        ]
    ),
    "advert_link": 'if(note.advert, link(note.advert, "Open advert"), "")',
}


def pay_formula(symbol: str) -> str:
    """'£60k to £85k', 'Up to £75k' or 'Unknown', from the pay_min and pay_max numbers."""
    s = symbol.replace('"', "")
    return (
        f'if(note.pay_max, if(note.pay_min, "{s}" + (note.pay_min / 1000).toFixed(0) + "k to {s}", "Up to {s}") '
        '+ (note.pay_max / 1000).toFixed(0) + "k" + if(note.pay_basis == "Market rate", " (market)", ""), "Unknown")'
    )


COLUMN_NAMES = {
    "formula.role": "Role",
    "formula.status_pill": "Status",
    "formula.mission_pill": "Mission",
    "formula.fit_pill": "Skills fit",
    "formula.advert_link": "Advert",
    "formula.pay": "Pay",
    "note.pay_basis": "Pay based on",
    "note.pay_advertised": "Advertised pay",
    "note.remote": "Remote",
    "note.employment": "Employment",
    "note.found": "Found",
    "note.applied": "Applied",
    "note.status": "Status (edit)",
    "note.mission": "Mission (edit)",
    "note.skills_fit": "Skills fit (edit)",
    "formula.listing_pill": "Listing",
    "formula.follow_up_due": "Due",
    "note.posted": "Posted",
    "note.follow_up": "Follow up on",
    "note.contact": "Contact",
    "note.referral": "Referral",
    "note.years_asked": "Years asked",
    "note.confidence": "Confidence",
    "note.why_not": "Why not",
    "formula.flags": "Flags",
    "note.needs_check": "Needs a look",
    "note.advert_changed": "Advert changed on",
}

PROPERTY_TYPES = {
    "found": "date",
    "applied": "date",
    "posted": "date",
    "follow_up": "date",
    "referral": "checkbox",
    "years_asked": "number",
    "pay_min": "number",
    "pay_max": "number",
    "needs_check": "checkbox",
    "advert_changed": "date",
    "research": "checkbox",
}

# Text is mixed towards the theme's normal text colour so every pill keeps readable contrast
# (WCAG 1.4.3, 4.5:1) in light and dark themes; the tint and border carry the colour.
CSS = """/* Job search tracker: coloured badges for the Bases table and Kanban cards. Written by tracker.py. */
.jt-pill {
  display: inline-block;
  padding: 0.05em 0.65em;
  border-radius: 999px;
  font-size: var(--font-ui-smaller);
  font-weight: var(--font-semibold);
  line-height: 1.7;
  white-space: nowrap;
  --jt: var(--color-base-50-rgb, 128, 128, 128);
  color: color-mix(in srgb, rgb(var(--jt)) 55%, var(--text-normal));
  background-color: rgba(var(--jt), 0.14);
  border: 1px solid rgba(var(--jt), 0.45);
}
.jt-s-shortlisted { --jt: var(--color-cyan-rgb); }
.jt-s-ready-to-apply { --jt: var(--color-blue-rgb); }
.jt-s-applied { --jt: var(--color-purple-rgb); }
.jt-s-interviewing { --jt: var(--color-yellow-rgb); }
.jt-s-offer { --jt: var(--color-green-rgb); }
.jt-s-rejected { --jt: var(--color-red-rgb); }
.jt-s-not-applying { --jt: var(--color-orange-rgb); }
.jt-r-high { --jt: var(--color-green-rgb); }
.jt-r-medium { --jt: var(--color-yellow-rgb); }
.jt-r-low { --jt: var(--color-base-50-rgb, 128, 128, 128); }
.jt-l-open { --jt: var(--color-green-rgb); }
.jt-l-closed { --jt: var(--color-red-rgb); }
.jt-due { --jt: var(--color-orange-rgb); }
.jt-check { --jt: var(--color-yellow-rgb); }
.jt-changed { --jt: var(--color-purple-rgb); }
.jt-researched { --jt: var(--color-cyan-rgb); }
"""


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
    y = ["filters:", "  and:", f"    - {q('file.inFolder(' + q(roles_folder) + ')')}"]
    y += [f"    - {q('file.basename == ' + q('Index'))}", "formulas:"]
    y += [f"  {k}: {q(v)}" for k, v in (FORMULAS | {"pay": pay_formula(symbol)}).items()]
    y += ["properties:"]
    for k, v in COLUMN_NAMES.items():
        y += [f"  {k}:", f"    displayName: {q(v)}"]
    y += ["views:"]
    y += view(
        "kanban",
        "Pipeline",
        [
            "formula.role",
            "formula.fit_pill",
            "formula.flags",
            "formula.listing_pill",
            "formula.follow_up_due",
            "formula.pay",
            "note.remote",
            "formula.advert_link",
        ],
        group="note.status",
        group_order=STATUSES,
    )
    y += view(
        "table",
        "Open roles",
        [
            "formula.role",
            "formula.status_pill",
            "formula.listing_pill",
            "formula.fit_pill",
            "formula.flags",
            "formula.mission_pill",
            "formula.pay",
            "note.remote",
            "note.employment",
            "note.years_asked",
            "formula.advert_link",
            "note.posted",
            "note.found",
        ],
        filters=still_open,
        sort=[("note.status", "ASC")],
    )
    y += view(
        "table",
        "Applied",
        ["formula.role", "formula.status_pill", "note.applied", "note.remote", "formula.advert_link"],
        filters=['note.status != "Shortlisted"', 'note.status != "Ready to apply"'],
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
        filters=['note.status == "Applied" || note.status == "Interviewing"'],
        sort=[("note.follow_up", "ASC")],
    )
    y += view(
        "table",
        "All roles",
        [
            "formula.role",
            "formula.status_pill",
            "formula.fit_pill",
            "formula.mission_pill",
            "formula.pay",
            "note.pay_basis",
            "note.remote",
            "note.employment",
            "note.confidence",
            "note.why_not",
            "formula.advert_link",
            "note.found",
        ],
        sort=[("note.status", "ASC")],
    )
    return "\n".join(y) + "\n"


def main() -> None:
    cfg = config()
    vault = Path(cfg["vault"])
    cfg["tracker_dir"].mkdir(parents=True, exist_ok=True)
    (cfg["tracker_dir"] / "Job search tracker.base").write_text(
        base_yaml(cfg["roles_folder"], places.CURRENCIES[places.currency(cfg)]["symbol"])
    )
    snippets = vault / ".obsidian" / "snippets"
    snippets.mkdir(parents=True, exist_ok=True)
    (snippets / "job-tracker.css").write_text(CSS)
    types_file = vault / ".obsidian" / "types.json"
    types = json.loads(types_file.read_text()) if types_file.exists() else {"types": {}}
    types["types"].update(PROPERTY_TYPES)
    types_file.write_text(json.dumps(types, indent=2))
    print("tracker written")


if __name__ == "__main__":
    main()
