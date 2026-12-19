"""Tests always run against tests/config.toml: a frontend engineer in the UK, whatever your own config says.

They also ignore your own copies of prompts and data files in ~/.config/agentic-job-scout/, so they
test the files that ship with the code.

They import the package from src/, so `python3 -m unittest` works from a clone without installing it.
"""

import os
import sys
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_root / "src"))
os.environ.setdefault("JOB_SCOUT_CONFIG", str(_root / "tests" / "config.toml"))
os.environ["JOB_SCOUT_HOME"] = str(_root / "tests" / "no-user-folder")  # never read: no overrides
