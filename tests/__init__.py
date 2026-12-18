"""Tests run against config.json when there is one, otherwise config.example.json (a fresh clone, CI)."""

import os
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
if not (_root / "config.json").exists():
    os.environ.setdefault("JOB_SCOUT_CONFIG", str(_root / "config.example.json"))
