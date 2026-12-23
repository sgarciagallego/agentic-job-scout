#!/usr/bin/env python3
"""Rebuild the files made from the code's tables: config.example.toml and config.schema.json from
settings.py, the sections Names and Short options of docs/reference.md from names.py, and its section
"Linux, macOS and Windows" from systems.py. The Checklists section of docs/development/workflow.md
comes from scripts/areas.toml.

Run it after adding or changing a setting, a name or an area, from the project folder:

  python3 scripts/build_reference.py

The example keeps its values; only its comments and layout follow settings.py. The reference
page and the workflow page keep everything outside those sections. The tests fail while any of them is out of date.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
PACKAGE = ROOT / "src" / "rolecrawl"

from rolecrawl import files, names, settings, systems  # noqa: E402 - after the path is set

REFERENCE = ROOT / "docs" / "reference.md"
WORKFLOW = ROOT / "docs" / "development" / "workflow.md"
AREAS_HEADING = "Checklists"
AREAS_INTRO = (
    "Every file in the repository belongs to one area or more. Each area follows a recognised standard, and its "
    "checklist holds a change to it. [The map](../../scripts/areas.toml) lists the files of each."
)
NAMES_HEADING = "Names"
INTRO = "Each action has one name on the board and on the command line, so the words you learn on one route find you the other."
SHORT_HEADING = "Short options"
SHORT_INTRO = (
    "Every option can also be typed as one letter, except those that start with `--no-`. A letter means one thing in "
    "every command, and does what the full name does. In a script, use the full name: it explains itself."
)
JOINED = (
    "**Joining letters.** After the command, letters can share one hyphen: `run -nq` is "
    "`run --dry-run --quiet`. One that takes a value goes last, with its value after it: "
    "`run -nl 5` or `run -nl5`. Keep the equals sign for the full name: `--limit=5`. "
    "A full name with one hyphen, such as `-limit`, is refused, even when cut short."
)
SYSTEMS_HEADING = "Linux, macOS and Windows"
# The README's prerequisites say the same, and tests/test_systems.py checks both.
SYSTEMS_INTRO = (
    "rolecrawl runs on Linux, macOS and Windows. Linux is tested in CI and by hand. "
    "macOS and Windows are tested in CI only: "
    "[Tested on](operations.md#tested-on) lists what is still to be tried on a real machine. "
    "Developing rolecrawl itself needs Linux or macOS. "
    "This table lists everything that differs between the three systems. "
    "Each change that makes a system behave differently changes its row."
)


def example_text() -> str:
    """config.example.toml as it should be: its current values, with settings.py's comments."""
    values = files.read_toml(PACKAGE / "config.example.toml")
    return settings.to_toml(values, "./config.schema.json")


def schema_text() -> str:
    return json.dumps(settings.schema(), indent=2, ensure_ascii=False) + "\n"


def names_section() -> str:
    """The Names section's body, from its heading to the next: a row for each of names.NAMES."""
    rows = [f"| {n.what} | {n.board} | {n.command_line.format(program='./rolecrawl')} |" for n in names.NAMES]
    return "\n".join(
        [
            "",
            "<!-- Written from src/rolecrawl/names.py by scripts/build_reference.py: change it there, then run that. -->",
            "",
            INTRO,
            "",
            "| Action | On the board | On the command line |",
            "|---|---|---|",
            *rows,
            "",
            "",
        ]
    )


def commands_with(option: str) -> str:
    """The commands that take `option`, as the Short options section names them."""
    if option == "--version":
        return "`./rolecrawl` alone"
    if option in names.EVERY_COMMAND:
        return "Every command"
    rows = [n.command for n in names.NAMES if n.option == option]
    rows += [command for command, options in names.COMMAND_LINE_ONLY.items() if option in options]
    return ", ".join(f"`{c}`" for c in rows)


def short_section() -> str:
    """The Short options section's body: a row for each of names.SHORT, then one for each of names.NO_SHORT."""
    return "\n".join(
        [
            "",
            "<!-- Written from src/rolecrawl/names.py by scripts/build_reference.py: change it there, then run that. -->",
            "",
            SHORT_INTRO,
            "",
            "| Full name | Letter | Taken by |",
            "|---|---|---|",
            *(f"| `{option}` | `{letter}` | {commands_with(option)} |" for option, letter in names.SHORT.items()),
            "",
            JOINED,
            "",
            "These have no letter:",
            "",
            "| Option | Taken by | Why |",
            "|---|---|---|",
            *(f"| `{option}` | {commands_with(option)} | {why} |" for option, why in names.NO_SHORT.items()),
            "",
            "",
        ]
    )


def systems_section() -> str:
    """The section "Linux, macOS and Windows", from its heading to the next: a row for each of systems.DIFFERENCES."""
    rows = [f"| {d.what} | {d.linux} | {d.macos} | {d.windows} |" for d in systems.DIFFERENCES]
    return "\n".join(
        [
            "",
            "<!-- Written from src/rolecrawl/systems.py by scripts/build_reference.py: change it there, then run that. -->",
            "",
            SYSTEMS_INTRO,
            "",
            "| | Linux | macOS | Windows |",
            "|---|---|---|---|",
            *rows,
            "",
            "",
        ]
    )


def areas_section() -> str:
    """The workflow page's Checklists section, from its heading to the next: a row for each area in the map."""
    rows = [
        f"| {a['touches']} | [{a['name']}](checklists/{a['checklist']}) | {a['standards']} |"
        for a in files.read_toml(ROOT / "scripts" / "areas.toml")["area"]
    ]
    return "\n".join(
        [
            "",
            "<!-- Written from scripts/areas.toml by scripts/build_reference.py: change it there, then run that. -->",
            "",
            AREAS_INTRO,
            "",
            "| The change touches | Checklist | Standards |",
            "|---|---|---|",
            *rows,
            "",
            "",
        ]
    )


def with_section(text: str, heading: str, body: str, level: int = 2) -> str:
    """`text` with the section under `heading` replaced by `body`, up to the next section of its level or above.

    `heading` is the words alone: an emoji before them stays, and so does the anchor above the next heading.
    """
    start = re.search(rf"^{'#' * level} (?:[^\w\s]+ )?{re.escape(heading)}\n", text, re.M)
    if not start:
        raise SystemExit(f"The page has no section called {heading}: put its {'#' * level} heading back")
    end = re.compile(rf'^(?:<a id="[^"]+"></a>\n+)*#{{2,{level}}} ', re.M).search(text, start.end())
    return text[: start.end()] + body + (text[end.start() :] if end else "")


def reference_text() -> str:
    """docs/reference.md as it should be: as it is, with the sections that come from tables written."""
    text = REFERENCE.read_text(encoding="utf-8")
    text = with_section(text, NAMES_HEADING, names_section())
    text = with_section(text, SHORT_HEADING, short_section(), level=3)
    return with_section(text, SYSTEMS_HEADING, systems_section())


def workflow_text() -> str:
    """docs/development/workflow.md as it should be: as it is, with its Checklists section written."""
    return with_section(WORKFLOW.read_text(encoding="utf-8"), AREAS_HEADING, areas_section())


def main() -> None:
    (PACKAGE / "config.example.toml").write_text(example_text(), encoding="utf-8", newline="\n")
    (PACKAGE / "config.schema.json").write_text(schema_text(), encoding="utf-8", newline="\n")
    REFERENCE.write_text(reference_text(), encoding="utf-8", newline="\n")
    WORKFLOW.write_text(workflow_text(), encoding="utf-8", newline="\n")
    print(
        "Rebuilt config.example.toml, config.schema.json, the sections Names, Short options and "
        '"Linux, macOS and Windows" of docs/reference.md, and the Checklists section of docs/development/workflow.md'
    )


if __name__ == "__main__":
    main()
