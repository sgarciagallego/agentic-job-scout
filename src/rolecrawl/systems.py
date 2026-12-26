"""What differs between Linux, macOS and Windows, typed once: the rows of docs/files.md's section on them.

rolecrawl runs on all three (decision 0012). A change that makes a system behave differently adds or
changes a row here, then runs scripts/build_reference.py,
which writes the section "Linux, macOS and Windows" of docs/files.md from DIFFERENCES.

Each row has a `key`, and tests/test_systems.py holds a check for every key that compares the row with what
the code does on each system, faked on Linux. A row with no check fails the tests, so a row is added with
its check, and a row the code no longer matches fails too.

Below the table is what the code asks about the system it runs on. This module imports nothing from the package.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Difference:
    """One thing that differs between systems, as each system does it: a row of the reference's table."""

    key: str  # the name tests/test_systems.py finds this row's check by
    what: str
    linux: str
    macos: str
    windows: str


# Windows is run-only (decision 0012): the commit hooks call python3 and the agents' Stop hook is bash.
RUN_ONLY = "Yes, to run it. Developing rolecrawl needs Linux or macOS"

DIFFERENCES = (
    Difference("supported", "Supported", "Yes", "Yes", RUN_ONLY),
    Difference(
        "install",
        "How to get it",
        "A clone of the repository, or `pipx install rolecrawl`",
        "A clone of the repository, or `pipx install rolecrawl`",
        "`pipx install rolecrawl`, which gives `rolecrawl.exe` and is recommended; or a clone of the repository",
    ),
    Difference(
        "command",
        "How a command is typed from a clone, and how messages name it",
        "`./rolecrawl <command>`",
        "`./rolecrawl <command>`",
        "`python rolecrawl <command>`, since Windows runs no shebang line",
    ),
    Difference(
        "config",
        "Your settings, the key file and your own copies",
        "`~/.config/rolecrawl/`",
        "`~/.config/rolecrawl/`",
        "`%APPDATA%\\rolecrawl\\`",
    ),
    Difference(
        "data",
        "Data worth backing up",
        "`~/.local/share/rolecrawl/`",
        "`~/.local/share/rolecrawl/`",
        "`%LOCALAPPDATA%\\rolecrawl\\data\\`",
    ),
    Difference(
        "state",
        "History between runs, and the logs",
        "`~/.local/state/rolecrawl/`",
        "`~/.local/state/rolecrawl/`",
        "`%LOCALAPPDATA%\\rolecrawl\\state\\`",
    ),
    Difference(
        "cache",
        "The cache",
        "`~/.cache/rolecrawl/`",
        "`~/.cache/rolecrawl/`",
        "`%LOCALAPPDATA%\\rolecrawl\\cache\\`",
    ),
    Difference(
        "tracker_folder",
        "A `\\` in `tracker_folder`",
        "Part of a folder's name",
        "Part of a folder's name",
        "Between folders, as `/` is",
    ),
    Difference(
        "other_users_home",
        "`~name` in `tracker_csv_file`, for another user's folder",
        "That user's folder",
        "That user's folder",
        "Refused, since Windows only guesses where it is",
    ),
    Difference(
        "key_file",
        "A warning when the key file can be read by other users",
        "Yes",
        "Yes",
        "No: Windows keeps no such permission",
    ),
    Difference(
        "held_file",
        "Moving a file another program has open",
        "Done at once",
        "Done at once",
        "Tried again for up to 2 seconds",
    ),
    Difference(
        "long_paths",
        "A path of 260 characters or more",
        "Written",
        "Written",
        "Stops the command, unless long paths are on",
    ),
    Difference(
        "schedule",
        "What `rolecrawl schedule` sets up",
        "A systemd timer for the runs and a service for the watcher, or lines for `crontab -e` without systemd",
        "A LaunchAgent that starts the watcher at login, and the watcher starts the runs",
        "A Task Scheduler task that starts the watcher at logon, and the watcher starts the runs",
    ),
    Difference(
        "logged_out",
        "Runs and the watcher while you are logged out",
        "With `loginctl enable-linger`, run once; with cron, yes",
        "No: a LaunchAgent runs only while you are logged in",
        "No: the task runs only in your own session, while you are logged on",
    ),
    Difference(
        "missed_run",
        "A run missed while the computer was off or asleep",
        "Run at the next start or login; skipped with cron",
        "Run on waking or at the next login, the same day only",
        "Run on waking or at the next logon, the same day only",
    ),
    Difference(
        "watcher_restart",
        "The watcher, when it stops",
        "Started again after 30 seconds, if it stopped with an error; with cron, left stopped",
        "Started again after 30 seconds, however it stopped",
        "Started again every minute, up to 255 times, if Task Scheduler counts it as failed",
    ),
    Difference(
        "browser",
        "Where the browser that prints PDFs is looked for",
        "`CHROME_PATH`, then `PATH`, then Playwright's copy",
        "`CHROME_PATH`, then `PATH`, then Chrome, Chromium or Edge in `/Applications`, then Playwright's copy",
        "`CHROME_PATH`, then Chrome, Chromium or Edge where their installers put them, then Playwright's copy",
    ),
    Difference(
        "pdf_text",
        "The text `check` reads from a PDF",
        "`pdftotext` (`poppler-utils`), else the HTML",
        "`pdftotext` (`brew install poppler`), else the HTML",
        "`pdftotext` (poppler from conda-forge or Scoop), else the HTML",
    ),
    Difference(
        "tested",
        "How it is tested",
        "In CI on every change, and by hand",
        "In CI on every change",
        "In CI on every change",
    ),
    Difference(
        "claude_code",
        "How Claude Code (`claude`) is found",
        "On `PATH`, and in the newest Node that nvm installed",
        "On `PATH`, and in the newest Node that nvm installed",
        "`claude.exe` on `PATH`. An npm install's `claude.cmd` stops with how to install `claude.exe`",
    ),
    Difference(
        "colour",
        "Colour and bold text",
        "At a terminal",
        "At a terminal",
        "At a console that takes escape codes",
    ),
    Difference(
        "held_for_good",
        "A role's folder still refused a move to Archive after 2 hours",
        "Never: a refused move is reported as an error at once",
        "Never: a refused move is reported as an error at once",
        "One alert naming the folder, and it is still tried at every look",
    ),
    Difference(
        "cloud_notes",
        "A note only in the cloud, such as an iCloud Drive or OneDrive placeholder",
        "Read as any note",
        "Left unread by the watcher until it is downloaded",
        "Left unread by the watcher until it is downloaded",
    ),
    Difference(
        "desktop_alerts",
        "Desktop alerts",
        "Through `notify-send`, where it is installed, with rolecrawl's mark",
        "Through `osascript`, without the mark",
        "None: alerts go to `notify_url`",
    ),
)


def in_image() -> bool:
    """Whether this is rolecrawl's own container, where watch --runs starts the runs and nothing can be installed.

    Told by the state folder the Dockerfile sets, together with the file Docker or Podman leaves in a container.
    """
    marked = any(Path(p).exists() for p in ("/.dockerenv", "/run/.containerenv"))
    return marked and os.environ.get("XDG_STATE_HOME") == "/data/state"
