"""Tests always run against tests/config.json: a frontend engineer in the UK, whatever your own config says.

They import the package from src/, so `python3 -m unittest` works from a clone without installing it.
"""

import os
import sys
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_root / "src"))
os.environ.setdefault("JOB_SCOUT_CONFIG", str(_root / "tests" / "config.json"))
