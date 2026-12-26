#!/usr/bin/env python3
"""Write the Obsidian tracker: the Bases file, its CSS snippet and the property types.

Usage:
  ./rolecrawl tracker     run after changing views or columns

It overwrites `Tracker.base` (in the tracker folder, next to Roles/), or `Job search tracker.base`
while your board still has that earlier name, the vault's `job-tracker.css` snippet and the tracker's entries in `.obsidian/types.json`. It leaves
a snippet you changed in the vault as it is, and never touches the role notes.

It also writes `Status values.md` beside the board. Obsidian has no list of options for a property, and offers the
values that notes in the vault already have. That note has every status, so all of them are offered (decision 0042).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from . import files, names, places, properties, roles, saved_files, ui
from .settings_file import Config, config
from .vault_files import write_note

# The board's columns, in order: names.py holds them, with who sets each.
STATUSES = names.STATUSES
# Holds the statuses of a card you add too, so the Applied view leaves those out.
BEFORE_APPLYING = STATUSES[: STATUSES.index(names.APPLIED)]
DONE = [names.APPLIED, names.REJECTED, names.NOT_APPLYING, names.INTERVIEWING, names.OFFER]
# The columns a card you add shows in: you add an advert with the plus on To add (roles.stubs). Added is left
# out, so a stub the watcher has finished with leaves the board.
STUB_COLUMNS = [names.TO_ADD, names.ADDING, names.ADD_FAILED]
BASE = "Tracker.base"
EARLIER_BASE = "Job search tracker.base"  # the board's name before 5.1.0, used until you rename it (decision 0018)
CSS = "job-tracker.css"  # the snippet, in the vault's .obsidian/snippets/
# The SHA-256 of each released snippet and of today's, so one you changed yourself is told from an earlier version's.
# Add a line whenever the template changes, and keep the others: a test asks for it.
SHIPPED_CSS = {
    "6726aea8ea9f21393fb23cc0fa87493aeb73fc3a12ab0dfc855d3aaac16fc5f1",  # 2.0.0
    "8a2b79a8b94b7026c696b2c78b94b5dc4ace4bdff437abba55b2c9cbcdb33547",  # 4.0.0
    "521f4c8620f4949857099fee208dd33924041c4d5b3baa88791d0e1770687acf",  # 4.4.0
    "dc55e2fa96cf1ed8d909ddba74b73156ffad829fff32f2872249da501543108c",  # 5.0.0 to 5.5.0
    "b7db74f5ba05671375f23f5711661c068a45ea643686ccf1697ce22f49acb3c6",  # 5.1.0
    "59d9345b9311a94e8183cda9cd0442c664881d3dd48e27fb0ebab0d3531721a5",  # 5.3.1 to 5.14.0
    "3b123ce32ae7922d49a8769687fbae65cb95e267913f87750c4f8f8b43b37953",  # after 5.14.0, to 5.16.4
    "2dc3a32ca7cfd6f7189c7c394de07308620a0fc7f0cb59e70eba72c8254a40b5",  # after 5.16.4
}
# The views_digest of the base file each version wrote, from 5.0.0: an older one is rewritten by the rename of the
# statuses (rename.py). So one you changed is told from an earlier version's. Add a line whenever the views change,
# and keep the others: a test asks for it.
SHIPPED_VIEWS = {
    "979f957e2c7e1ddb16e94f80a866c0268ee92c5823961e460155fae7dc78ce3d",  # 5.0.0 to 5.5.0
    "c2a45d1bd9dd48cc8ef2da0a2ffd3231f1bfd9182ef61b3a5dd5392ac6b1a04a",  # after 5.5.0, to 5.10.0
    "83b1c7030eafc78966496c85380e3e685d7280a21f6612676c4324cf7d0f55d1",  # 5.0.0 to 5.5.0, its why_not since renamed
    "fb8ecb5d4892258cbf4550083c2869b56100e5e8a465466a0a141c8031345972",  # 5.12.0 to 5.14.0
    "72859fc55f3d4b7bc1e40697ebd968acc6ade4afb06dd359561e526caed41f26",  # after 5.14.0
}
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


def rating(prop: str, label: str) -> str:
    """The HTML of one rating's pill, as text for an html() formula, or "" when there is none: "Skills High"."""
    return f'if(note.{prop}, "<span class=\'jt-pill jt-r-" + note.{prop}.lower() + "\'>{label} " + note.{prop} + "</span> ", "")'


# What follows the pay in a card's Pay field when the advert is closed, has a closing date or has changed, and nothing for
# most. A field of its own would show an empty line on every other card (decision 0039). The date is grey when it is
# more than a week off, orange inside a week, red once it has passed.
NOTICE = (
    'if(note.listing == "Closed", "<span class=\'jt-pill jt-l-closed\'>Advert closed</span> ", if(note.closes, '
    '"<span class=\'jt-pill " + if(note.closes < today(), "jt-late", '
    'if(note.closes <= (today() + "7d"), "jt-due", "jt-soon")) + "\'>" + '
    'if(note.closes < today(), "Closed ", "Closes ") + note.closes.format("D MMM") + "</span> ", "")) + '
    'if(note.advert_changed, "<span class=\'jt-pill jt-changed\'>Advert changed</span> ", "")'
)

FORMULAS = {
    # Every role's note is called Index, so the role's name comes from its properties instead. A card you add
    # has neither, so it shows its own title: the company you typed.
    "role": 'if(note.company, file.asLink(note.company + ", " + note.role), file.asLink(file.basename))',
    "status_pill": pill("status", names.STATUS_CLASS),
    # One html() for both: adding two of them together gives their tags as text
    "fit": f'if(note.skills || note.values, html({rating("skills", "Skills")} + {rating("values", "Values")}), "")',
    # What an advert says of its pay is a stranger's text, and yours is plain text: neither is ever read as HTML
    "pay_card": f'if(note.listing == "Closed" || note.closes || note.advert_changed, html('
    f'escapeHTML(formula.pay.toString()) + " · " + {NOTICE}), formula.pay)',
    "motivation": f'if({names.MOTIVATION.column}, {names.MOTIVATION.column}, if(note.status == "{names.SHORTLISTED}", '
    'html("<span class=\'jt-pill jt-check\'>Add motivation</span>"), ""))',
    "advert_link": f'if({names.ADVERT.column}, link({names.ADVERT.column}, "Open advert"), "")',
}


def pay_formula(symbol: str) -> str:
    """'£60k to £85k' or 'Up to £75k' from the pay_min and pay_max numbers, else the advert's words or 'Pay unknown'."""
    s = symbol.replace('"', "")
    return (
        f'if(note.pay_max, if(note.pay_min, "{s}" + (note.pay_min / 1000).toFixed(0) + "k to {s}", "Up to {s}") '
        '+ (note.pay_max / 1000).toFixed(0) + "k" + if(note.pay_basis == "Market rate", " (market)", ""), '
        'if(note.pay_advertised, note.pay_advertised, "Pay unknown"))'
    )


def earlier_pay_formula(symbol: str) -> str:
    """The same as written before it showed the advert's own words, for a base file that still has it (relabelled)."""
    return pay_formula(symbol).replace('if(note.pay_advertised, note.pay_advertised, "Pay unknown")', '"Pay unknown"')


COLUMN_NAMES = {
    "formula.role": "Role",
    "formula.status_pill": "Status",
    "formula.fit": "Fit",
    "note.location": "Location",
    "formula.pay_card": "Pay",
    "formula.pay": "Pay",
    "formula.motivation": names.MOTIVATION.label,
    names.MOTIVATION.column: names.MOTIVATION.label,
    "formula.advert_link": names.ADVERT.label,
    "note.pay_basis": "Pay based on",
    "note.pay_advertised": "Advertised pay",
    "note.employment": "Employment",
    "note.found": "Found",
    "note.closes": "Closes",
    "note.applied": "Applied",
    "note.status": "Status (edit)",
    "note.skills": "Skills (edit)",
    "note.values": "Values (edit)",
    "note.confidence": "Confidence",
    names.DEALBREAKER.column: names.DEALBREAKER.label,
    "note.advert_changed": "Advert changed on",
    names.ADVERT.column: names.ADVERT.label,
    names.DRAFT_WHEN_ADDED.column: names.DRAFT_WHEN_ADDED.label,
}

# The labels these columns had before 5.2.0 and from then on, for a base file that still has them (relabelled).
EARLIER_LABELS = {
    "formula.listing_pill": ("Listing", "Advert"),
    "formula.due": ("Due", "Closes"),
    "formula.advert_link": ("Advert", names.ADVERT.label),
}

# Without this, the list in VALUES makes Obsidian take `status` for a list in every note. Yours stays if you set one.
STATUS_TYPE = {"status": "text"}
VALUES = "Status values.md"  # in the tracker folder, outside Roles/, so no view, count or search takes it for a role
# types.json stays on this computer when the sync tool leaves .obsidian out, and VALUES does not. In the words of
# Obsidian's menu, whose other choice, Automatic (Text), sets nothing.
ELSEWHERE = (
    "On a device that does not sync .obsidian, do this before you use the board there: open any role's Index, click the "
    "icon beside status, and choose Property type, then Text."
)
VALUES_SAYS = "Obsidian offers a value for `status` once a note in the vault has it. This note has every one."

PROPERTY_TYPES = {
    "found": "date",
    "applied": "date",
    "closes": "date",
    "pay_min": "number",
    "pay_max": "number",
    "advert_changed": "date",
    names.DRAFT_WHEN_ADDED.key: "checkbox",  # a card you add: draft the role once it is added
}

# What a card on the board shows, top to bottom: only what decides your next move.
CARD = [
    "formula.role",
    "formula.fit",
    "note.location",
    "formula.pay_card",
    # The two fields of a card you add: Obsidian gives a note made with the plus an empty key for each, to fill in.
    names.ADVERT.column,
    # Last, as job-tracker.css leaves these two off a role's card while they are empty: Obsidian keeps their space.
    "formula.motivation",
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
    """The whole .base file: filters, formulas, column names and the four views."""
    still_open = [f'note.status != "{s}"' for s in DONE]
    y = ["filters:", "  and:", f"    - {q('file.inFolder(' + q(roles_folder) + ')')}", "    - or:"]
    # Every role's Index, and a card you add while it is in a column of its own (decision 0008).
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
            # These two are the properties, not their formulas: here you type in them. In a formula's cell, a click or
            # Enter opens the formula itself to edit. So the coloured status is in All roles alone.
            "note.status",
            names.MOTIVATION.column,
            "formula.fit",
            "note.location",
            "formula.pay_card",
            "formula.advert_link",
        ],
        filters=[INDEX_ONLY, *still_open],
        sort=[("note.status", "ASC"), ("note.found", "DESC")],
    )
    y += view(
        "table",
        "Applied",
        ["formula.role", "note.status", "note.applied", "note.location", "formula.advert_link"],
        filters=[INDEX_ONLY, *(f'note.status != "{s}"' for s in BEFORE_APPLYING)],
        sort=[("note.applied", "DESC")],
    )
    y += view(
        "table",
        "All roles",
        [
            "formula.role",
            "formula.status_pill",
            "formula.fit",
            "formula.pay",
            "note.pay_basis",
            "note.confidence",
            names.DEALBREAKER.column,
        ],
        filters=[INDEX_ONLY],
        sort=[("note.status", "ASC")],
    )
    return "\n".join(y) + "\n"


def base_for(cfg: Config) -> str:
    """The base file for these settings, as this version writes it."""
    return base_yaml(cfg["roles_folder"], places.CURRENCIES[places.currency(cfg)]["symbol"])


def base_path(cfg: Config) -> Path:
    """The board's base file: under its earlier name while that is the only one you have, so there is never a second.

    You rename it in Obsidian, which updates your links to it (decision 0018). rolecrawl never does.
    """
    folder: Path = cfg["tracker_dir"]
    new, earlier = folder / BASE, folder / EARLIER_BASE
    return earlier if earlier.is_file() and not new.is_file() else new


def unused_base(cfg: Config) -> Path | None:
    """The base file under its earlier name when `BASE` exists too, and so is the board; None otherwise."""
    earlier: Path = cfg["tracker_dir"] / EARLIER_BASE
    return earlier if earlier.is_file() and base_path(cfg) != earlier else None


def say_unused(cfg: Config) -> None:
    """Name a second base file nothing uses, for you to delete: rolecrawl deletes nothing in the vault."""
    if old := unused_base(cfg):
        ui.warn(
            f"{ui.short(old)} is not used", f"{BASE} is the tracker. Delete the other in Obsidian if you do not want it"
        )


def same_views(text: str, cfg: Config) -> bool:
    """Whether a base file holds the views this version writes, as written here or as Obsidian saves them.

    Obsidian writes the file again when you change a view, dropping the quotes YAML does not need and the
    `note.` of a property on its own. Neither is a change of yours, so neither counts.
    """
    return [_plain(line) for line in text.splitlines()] == [_plain(line) for line in base_for(cfg).splitlines()]


_IN_FOLDER = re.compile(r'\s*- file\.inFolder\((".*")\)')


def folder_shown(text: str) -> str:
    """The folder a base file takes its roles from, or "" when it names none or several: then it is your own design."""
    found = [m[1] for line in text.splitlines() if (m := _IN_FOLDER.fullmatch(_plain(line)))]
    try:
        return str(json.loads(found[0])) if len(found) == 1 else ""
    except json.JSONDecodeError:
        return ""


def misses_roles(text: str, cfg: Config) -> str:
    """The folder a base file shows when it is not yours or one above it, which shows yours too. Otherwise ""."""
    shown = folder_shown(text)
    return "" if f"{cfg['roles_folder']}/".startswith(f"{shown.strip('/')}/") or shown == "/" else shown


def showing(text: str, cfg: Config) -> str:
    """A base file with its folder changed to where these settings keep the roles, and every other line as it was."""
    ours = f"- {q('file.inFolder(' + q(cfg['roles_folder']) + ')')}"
    lines = [
        line[: len(line) - len(line.lstrip())] + ours if _IN_FOLDER.fullmatch(_plain(line)) else line
        for line in text.splitlines()
    ]
    return "\n".join(lines) + "\n"


def relabelled(text: str) -> str:
    """A base file with each earlier label and pay formula changed to today's, and every other line as it was."""
    column, lines = "", []
    pay = {f"pay: {earlier_pay_formula(c['symbol'])}": pay_formula(c["symbol"]) for c in places.CURRENCIES.values()}
    for line in text.splitlines(keepends=True):
        if now := pay.get(_plain(line.strip())):
            lines.append(f"{line[: len(line) - len(line.lstrip())]}pay: {q(now)}{line[len(line.rstrip()) :]}")
            continue
        if re.match(r" {0,2}\S", line):  # any key at this level, one of your own too, ends the column before it
            column = line.strip().removesuffix(":")
        earlier = EARLIER_LABELS.get(column)
        if earlier and _plain(line.strip()) == f"displayName: {earlier[0]}":
            lead, end = line[: len(line) - len(line.lstrip())], line[len(line.rstrip()) :]
            lines.append(f"{lead}displayName: {q(earlier[1])}{end}")
        else:
            lines.append(line)
    return "".join(lines)


def renamed(text: str) -> str:
    """A base file with `why_not` called `dealbreaker` wherever it names it, and its label too when it is the earlier one.

    Every other line stays, and so does a name or a label you typed. A file that names both already has your own
    column for the new one, so it stays whole: a second would break it.
    """
    earlier = rf"(?<![\w-]){names.WHY_NOT}(?![\w-])"
    if re.search(rf"(?<![\w-]){names.DEALBREAKER.key}(?![\w-])", text):
        return text
    out, column = [], ""
    for line in text.splitlines(keepends=True):
        said = _plain(line.strip())
        if re.match(r" {0,2}\S", line):  # as in relabelled(): the key a label below it belongs to
            column = said.removesuffix(":").removeprefix("note.")
        if column == names.WHY_NOT and said == "displayName: Why not":
            out.append(re.sub("Why not", names.DEALBREAKER.label, line))
        elif said.startswith(("name:", "displayName:")):
            out.append(line)
        else:
            out.append(re.sub(earlier, names.DEALBREAKER.key, line))
    return "".join(out)


def has_follow_up(text: str) -> bool:
    """Whether a base file has the Follow up view, which this version no longer writes (decision 0039)."""
    return any(_plain(line.strip()) == "name: Follow up" for line in text.splitlines())


def views_digest(text: str) -> str:
    """What SHIPPED_VIEWS holds for a base file: the same for any folder and currency, and once Obsidian has saved it.

    Labels and pay columns are compared as relabelled() leaves them. Anything else that differs gives another digest.
    """
    pay = {f"  pay: {pay_formula(c['symbol'])}" for c in places.CURRENCIES.values()}
    lines = ["file.inFolder" if _IN_FOLDER.fullmatch(x) else x for x in map(_plain, relabelled(text).splitlines())]
    return hashlib.sha256("\n".join("  pay" if x in pay else x for x in lines).encode()).hexdigest()


def views_are_earlier(text: str, cfg: Config) -> bool:
    """Whether a base file is one an earlier version wrote, with no change of yours but its folder or currency."""
    return views_digest(text) in SHIPPED_VIEWS - {views_digest(base_for(cfg))}


def _plain(line: str) -> str:
    """A base file's line with its value unquoted, and without the `note.` of a value that is one property."""
    m = re.match(r"(\s*(?:- )?(?:[\w.]+: )?)(.*)$", line)
    lead, value = (m[1], m[2]) if m else ("", line)
    if len(value) > 1 and value[0] == value[-1] == '"':
        try:
            value = str(json.loads(value))
        except json.JSONDecodeError:
            return line
    elif len(value) > 1 and value[0] == value[-1] == "'":
        value = value[1:-1].replace("''", "'")
    return lead + re.sub(r"^note\.(\w+)$", r"\1", value)


def paths(cfg: Config) -> tuple[Path, Path, Path]:
    """Where the tracker's views go: the base file, the CSS snippet and the vault's property types."""
    obsidian = Path(cfg["vault"]) / ".obsidian"
    return base_path(cfg), obsidian / "snippets" / CSS, obsidian / "types.json"


def property_types(types_file: Path) -> dict[str, Any]:
    """What the vault's types.json holds, or a stop that names it: it has your own types too, so it is never replaced."""
    try:
        types = json.loads(types_file.read_text(encoding="utf-8")) if types_file.exists() else {}
    except ValueError:
        types = None
    if not isinstance(types, dict) or not isinstance(types.get("types", {}), dict):
        raise SystemExit(
            f"{ui.short(types_file)} is damaged, so nothing was written. It holds the type of each property in your vault. "
            "Put back a copy of it, or delete it and set your own types again in Obsidian. Then run this again."
        )
    return types


def write_types(types_file: Path, types: dict[str, Any]) -> None:
    """Add rolecrawl's property types to what the vault's types.json holds."""
    types["types"] = STATUS_TYPE | types.get("types", {}) | PROPERTY_TYPES
    types_file.parent.mkdir(parents=True, exist_ok=True)
    write_note(types_file, json.dumps(types, indent=2))


def values_note() -> str:
    """Status values.md: a note with every status, and what it is for."""
    return "\n".join(
        [
            "---",
            "status:",
            *(f"  - {status}" for status in STATUSES),
            "---",
            "",
            f"{VALUES_SAYS} It is not a role, and no view shows it.",
            "",
            "Obsidian warns here that the property has another type. That is expected, as this note holds a list.",
            "",
            f"`{files.program()} tracker` writes this note again.",
            "",
        ]
    )


def values_state(cfg: Config) -> str:
    """Whether Status values.md is "missing", "current", "earlier" (it lacks a status), or "yours": a note of your own."""
    try:
        text = files.note_text(cfg["tracker_dir"] / VALUES)
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError, SystemExit):
        return "yours"
    if VALUES_SAYS not in text:
        return "yours"
    return "current" if all(re.search(rf'(?m)^\s*- "?{re.escape(s)}"?\s*$', text) for s in STATUSES) else "earlier"


def write_values(cfg: Config) -> bool:
    """Write Status values.md, unless a note of your own has its name. Its type goes into types.json first."""
    if values_state(cfg) == "yours":
        return False
    types_file = paths(cfg)[2]
    types = property_types(types_file)
    if "status" not in types.get("types", {}):
        write_types(types_file, types)
    write_note(cfg["tracker_dir"] / VALUES, values_note())
    return True


def css_digest(path: Path) -> str:
    """What SHIPPED_CSS holds for a snippet, whatever its line endings."""
    return hashlib.sha256(path.read_text(encoding="utf-8", errors="replace").encode()).hexdigest()


def own_template() -> bool:
    """Whether you have your own copy of the snippet's template in the settings folder, which then decides."""
    return files.find(f"templates/{CSS}") != files.SHIPPED / "templates" / CSS


def css_is_yours(css: Path) -> bool:
    """Whether you changed the snippet in the vault itself: it is no version's, nor your own template's."""
    shipped = SHIPPED_CSS | {css_digest(files.find(f"templates/{CSS}"))}
    return css.is_file() and css_digest(css) not in shipped


def css_stays(css: Path) -> str:
    """Why `tracker` leaves the snippet as it is, or "". Your own template replaces one you changed in the vault."""
    try:
        return "you changed it" if css_is_yours(css) and not own_template() else ""
    except (OSError, SystemExit):  # files.find stops when the folder of your templates cannot be opened
        return "it cannot be read"


def css_is_earlier(css: Path) -> bool:
    """Whether the vault's snippet is one an earlier version wrote, unchanged, and this version has another."""
    if not css.is_file() or own_template():
        return False
    return css_digest(css) in SHIPPED_CSS - {css_digest(files.find(f"templates/{CSS}"))}


def copy_css(css: Path) -> None:
    """Copy the vault's snippet to the backups, and say where."""
    kept = saved_files.BACKUPS / f"tracker-{datetime.now():%Y-%m-%d-%H%M%S}"
    files.make_dir(kept)
    shutil.copy2(css, kept / css.name)
    ui.warn(f"You had changed {css.name} in the vault", f"a copy of it as it was is in {ui.short(kept)}")


def write_css(css: Path) -> None:
    """Write the CSS snippet over the one in the vault, after copying one you changed there to the backups."""
    if css_is_yours(css):
        copy_css(css)
    css.parent.mkdir(parents=True, exist_ok=True)
    write_note(css, files.find(f"templates/{CSS}").read_text(encoding="utf-8"))


def write(cfg: Config, keep_css: bool = False) -> tuple[Path, Path, Path]:
    """Write the base file and the CSS snippet over the earlier ones, and add rolecrawl's types to types.json.

    `keep_css` leaves the snippet as it is. The rename of the statuses never does: a snippet that still names an
    old status would leave that step to do for ever.
    """
    base, css, types_file = paths(cfg)
    types = property_types(types_file)  # first, so a damaged file stops it with nothing written
    base.parent.mkdir(parents=True, exist_ok=True)
    write_note(base, base_for(cfg))
    if not keep_css:
        write_css(css)
    write_types(types_file, types)
    write_values(cfg)
    return base, css, types_file


def main() -> None:
    ap = ui.parser(
        "Write the tracker's views, its colours, its property types and the note that makes Obsidian offer every status into your vault, replacing earlier ones. A colour snippet you changed stays.",
        [f"{files.program()} tracker --dry-run", f"{files.program()} tracker"],
    )
    ap.add_argument("--dry-run", action="store_true", help="list the files it would write, change nothing")
    args = ap.parse_args()
    cfg = config()
    roles.stop_without_vault(cfg, preview=args.dry_run)
    base, css, types_file = paths(cfg)
    shown = misses_roles(base.read_text(encoding="utf-8", errors="replace"), cfg) if base.is_file() else ""
    if shown:  # you renamed the folder: Obsidian never changes a board's filter
        ui.warn(f"The board shows the roles in {shown}", f"these views show {cfg['roles_folder']}")
    stays = css_stays(css)
    css_fate = f"kept, as {stays}" if stays else "replaced"
    if not stays and css_is_yours(css):
        css_fate += ", after a copy of it goes to the backups, as you changed it"
    values, yours = cfg["tracker_dir"] / VALUES, values_state(cfg) == "yours"
    if args.dry_run:  # the files it would write are the preview's result: stdout
        with ui.result():
            ui.item(f"{ui.short(base)}  replaced")
            ui.item(f"{ui.short(css)}  {css_fate}")
            ui.item(f"{ui.short(types_file)}  rolecrawl's property types added, yours kept")
            ui.item(f"{ui.short(values)}  {'kept, as it is a note of your own' if yours else 'replaced'}")
        say_unused(cfg)
        ui.hint("Nothing changed. Run it without --dry-run to write them.")
        return
    write(cfg, keep_css=bool(stays))
    ui.ok(f"Wrote {ui.short(base)}", "the board and the other views")
    if stays:
        ui.warn(
            f"Left {ui.short(css)} as it is, because {stays}",
            f"for this version's colours, delete that file and run {files.program()} tracker again",
        )
    else:
        ui.ok(f"Wrote {ui.short(css)}", "the board's colours")
    ui.ok(f"Updated {ui.short(types_file)}", "the role properties' types")
    if yours:
        ui.warn(
            f"Left {ui.short(values)} as it is, because it is a note of your own",
            f"rename it and run {files.program()} tracker again, and Obsidian offers every status",
        )
    else:
        ui.ok(f"Wrote {ui.short(values)}", "so Obsidian offers every status")
        ui.hint(ELSEWHERE)
    properties.say_what_is_not_shown(cfg, f"{files.program()} init")
    say_unused(cfg)


if __name__ == "__main__":
    main()
