"""Tests always run against tests/config.toml: a frontend engineer in the UK, whatever your own config says.

They also ignore your own copies of prompts and data files in ~/.config/rolecrawl/, so they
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

from . import no_network

# Its modules work out your folders as they are loaded, so what is set below would come too late for them.
if any(name.startswith("rolecrawl.") for name in sys.modules):
    sys.exit(
        "rolecrawl was loaded before its tests, so it would read and write in your own folders. Nothing was run. "
        "Start the tests with python3 -m unittest, or import tests first."
    )
# First, so that nothing below or after it reaches another computer unseen. A test that tries fails.
NETWORK = no_network.start()
_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_root / "src"))
os.environ.setdefault("ROLECRAWL_CONFIG", str(_root / "tests" / "config.toml"))
os.environ["ROLECRAWL_HOME"] = str(_root / "tests" / "no-user-folder")  # never read: no overrides
_saved = tempfile.mkdtemp(prefix="rolecrawl-tests-")
atexit.register(shutil.rmtree, _saved, ignore_errors=True)
# Their temporary folders go in it too, so a command under test never tidies those in the system's (scratch.py).
tempfile.tempdir = str(Path(_saved) / "tmp")
Path(tempfile.tempdir).mkdir()
# No test may reach you: no desktop notification, no message to notify_url, no heartbeat (see notify.py).
os.environ["ROLECRAWL_NO_ALERTS"] = "1"
# Nor may one start Claude or ask its API, on the account of whoever runs them (see ai_program.switched_off). A test that puts a
# stand-in where the program is started takes this off for itself, and so do the golden cases.
os.environ["ROLECRAWL_NO_AI"] = "1"
for _kind in ("DATA", "STATE", "CACHE"):
    os.environ[f"XDG_{_kind}_HOME"] = str(Path(_saved) / _kind.lower())
# Nor may a test reach this repository through git. A commit hook runs the tests with GIT_DIR,
# GIT_INDEX_FILE and the like set for the commit, and a test's `git init` in a temporary folder would
# then re-initialise this repository instead and set core.bare, which stops git working in the checkout.
for _name in [n for n in os.environ if n.startswith("GIT_")]:
    del os.environ[_name]
# Nor may one ask about your own schedule, from systemd's folder or the system's programs, such as crontab. ASK_SYSTEM is
# the function that asks them, for its own tests.
from rolecrawl import schedule, status  # noqa: E402 - once the folders above are set, as the package reads them when imported

schedule.USER_UNITS = Path(_saved) / "units"
ASK_SYSTEM = status.ask_system
status.ask_system = lambda *_args, **_known: status.System(watcher=False, cron=[])
# A test that hangs names itself: with ROLECRAWL_TEST_WATCHDOG set to some seconds, as CI sets it, a run still going
# that long after this import prints every thread's stack and stops, so the log shows where it waited.
if _watchdog := os.environ.get("ROLECRAWL_TEST_WATCHDOG"):
    import faulthandler

    faulthandler.dump_traceback_later(float(_watchdog), exit=True)
