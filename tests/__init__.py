"""Tests always run against tests/config.toml: a frontend engineer in the UK, whatever your own config says.

They also ignore your own copies of prompts and data files in ~/.config/agentic-job-scout/, so they
test the files that ship with the code.

Everything they save goes in a temporary folder, never your own data, state or cache folders.

They import the package from src/, so `python3 -m unittest` works from a clone without installing it.
"""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_root / "src"))
os.environ.setdefault("JOB_SCOUT_CONFIG", str(_root / "tests" / "config.toml"))
os.environ["JOB_SCOUT_HOME"] = str(_root / "tests" / "no-user-folder")  # never read: no overrides
_saved = tempfile.mkdtemp(prefix="job-scout-tests-")
atexit.register(shutil.rmtree, _saved, ignore_errors=True)
for _kind in ("DATA", "STATE", "CACHE"):
    os.environ[f"XDG_{_kind}_HOME"] = str(Path(_saved) / _kind.lower())
