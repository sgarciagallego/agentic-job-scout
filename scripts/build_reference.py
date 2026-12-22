#!/usr/bin/env python3
"""Rebuild the files made from the code's tables: config.example.toml and config.schema.json from
settings.py, the Names section of docs/reference.md from names.py, and its section "Linux, macOS and
Windows" from systems.py.

Run it after adding or changing a setting or a name, from the project folder:

  python3 scripts/build_reference.py

The example keeps its values; only its comments and layout follow settings.py. The reference
page keeps everything outside those two sections. The tests fail while any of them is out of date.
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
NAMES_HEADING = "Names"
INTRO = "Each action has one name on the board and on the command line, so the words you learn on one route find you the other."
SYSTEMS_HEADING = "Linux, macOS and Windows"
# The README's prerequisites say the same (decision 0012, section 12), and tests/test_systems.py checks both.
SYSTEMS_INTRO = (
    "rolecrawl runs on Linux, macOS and Windows. Linux is where it is used every day. "
    "macOS and Windows are tested by the project's automatic checks on every change. "
    "Nobody working on rolecrawl uses them day to day yet: "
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


def with_section(text: str, heading: str, body: str) -> str:
    """`text` with the section under `heading` replaced by `body`, up to the next section of the same level.

    `heading` is the words alone: an emoji before them stays, and so does the anchor above the next heading.
    """
    start = re.search(rf"^## (?:[^\w\s]+ )?{re.escape(heading)}\n", text, re.M)
    if not start:
        raise SystemExit(f"docs/reference.md has no section called {heading}: put its ## heading back")
    end = re.compile(r'^(?:<a id="[^"]+"></a>\n+)*## ', re.M).search(text, start.end())
    return text[: start.end()] + body + (text[end.start() :] if end else "")


def reference_text() -> str:
    """docs/reference.md as it should be: as it is, with its Names section and its systems section written."""
    text = REFERENCE.read_text(encoding="utf-8")
    text = with_section(text, NAMES_HEADING, names_section())
    return with_section(text, SYSTEMS_HEADING, systems_section())


def main() -> None:
    (PACKAGE / "config.example.toml").write_text(example_text(), encoding="utf-8", newline="\n")
    (PACKAGE / "config.schema.json").write_text(schema_text(), encoding="utf-8", newline="\n")
    REFERENCE.write_text(reference_text(), encoding="utf-8", newline="\n")
    print(
        "Rebuilt config.example.toml, config.schema.json, and the Names section and the section "
        '"Linux, macOS and Windows" of docs/reference.md'
    )


if __name__ == "__main__":
    main()
