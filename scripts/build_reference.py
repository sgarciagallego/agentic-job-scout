#!/usr/bin/env python3
"""Rebuild the files made from settings.py: config.example.toml and config.schema.json.

Run it after adding or changing a setting, from the project folder:

  python3 scripts/build_reference.py

The example keeps its values; only its comments and layout follow settings.py. The tests
fail while either file is out of date.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
PACKAGE = ROOT / "src" / "agentic_job_scout"

from agentic_job_scout import files, settings  # noqa: E402 - after the path is set


def example_text() -> str:
    """config.example.toml as it should be: its current values, with settings.py's comments."""
    values = files.read_toml(PACKAGE / "config.example.toml")
    return settings.to_toml(values, "./config.schema.json")


def schema_text() -> str:
    return json.dumps(settings.schema(), indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    (PACKAGE / "config.example.toml").write_text(example_text())
    (PACKAGE / "config.schema.json").write_text(schema_text())
    print("Rebuilt config.example.toml and config.schema.json")


if __name__ == "__main__":
    main()
