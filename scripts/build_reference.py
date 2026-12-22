#!/usr/bin/env python3
"""Rebuild the files made from the code's tables: config.example.toml and config.schema.json from
settings.py, and the Names section of docs/reference.md from names.py.

Run it after adding or changing a setting or a name, from the project folder:

  python3 scripts/build_reference.py

The example keeps its values; only its comments and layout follow settings.py. The reference
page keeps everything outside its Names section. The tests fail while any of them is out of date.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
PACKAGE = ROOT / "src" / "rolecrawl"

from rolecrawl import files, names, settings  # noqa: E402 - after the path is set

REFERENCE = ROOT / "docs" / "reference.md"
NAMES_HEADING = "\n## Names\n"
INTRO = "Each action has one name on the board and on the command line, so the words you learn on one route find you the other."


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


def reference_text() -> str:
    """docs/reference.md as it should be: as it is, with its Names section written from names.py."""
    text = REFERENCE.read_text(encoding="utf-8")
    before, rest = text.split(NAMES_HEADING, 1)
    after = rest[rest.index("\n## ") :] if "\n## " in rest else ""
    return before + NAMES_HEADING + names_section() + after.removeprefix("\n")


def main() -> None:
    (PACKAGE / "config.example.toml").write_text(example_text(), encoding="utf-8", newline="\n")
    (PACKAGE / "config.schema.json").write_text(schema_text(), encoding="utf-8", newline="\n")
    REFERENCE.write_text(reference_text(), encoding="utf-8", newline="\n")
    print("Rebuilt config.example.toml, config.schema.json and the Names section of docs/reference.md")


if __name__ == "__main__":
    main()
