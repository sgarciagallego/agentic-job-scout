#!/usr/bin/env python3
"""Run the pipeline on a schedule.

Reads `run_days` and `run_times` from config.toml. On Linux it installs a systemd user timer that
starts ./rolecrawl run at those times, and a service that watches the board. Each run collects and
reviews, then looks for new companies when discovery is due (`discover_every_days`), so there's one
timer, not two.

On macOS and Windows the watcher is the scheduler (decision 0012): a LaunchAgent, or
a Task Scheduler task, starts `watch --runs` at login and starts it again if it stops, and the
watcher starts each run itself.

  ./rolecrawl schedule          install or update the schedule to match config.toml
  ./rolecrawl schedule --show   say when it would run, and change nothing
  ./rolecrawl schedule --off    stop the scheduled runs

Change run_days or run_times in config.toml, then run ./rolecrawl schedule again. On Linux without
systemd it prints a crontab line to add with `crontab -e` instead.
"""

from __future__ import annotations

import functools
import getpass
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from contextlib import suppress
from datetime import date, datetime, timedelta
from pathlib import Path

from . import ai, common, files, names, ui
from .common import LOGS, ROOT, Config, config
from .files import in_image as in_image

UNITS = files.SHIPPED / "systemd"
# Where systemd looks, whatever XDG_CONFIG_HOME your shell has: systemd may not have the same value.
USER_UNITS = Path.home() / ".config" / "systemd" / "user"
TIMER = "rolecrawl.timer"
WATCHER = "rolecrawl-watch.service"  # acts when you move a card; runs all the time, where the timer runs once a day
SERVICES = ("rolecrawl.service", "rolecrawl-failed.service", WATCHER)
# Units earlier versions installed, removed when these go in, and why.
RETIRED = {
    "agentic-job-scout-discover.timer": "discovery now runs with each run",
    "agentic-job-scout-discover.service": "discovery now runs with each run",
    "agentic-job-scout.timer": f"the project is called rolecrawl now: {TIMER} replaces it",
    "agentic-job-scout.service": "the project is called rolecrawl now: rolecrawl.service replaces it",
    "agentic-job-scout-failed.service": "the project is called rolecrawl now: rolecrawl-failed.service replaces it",
}
DEFAULT_REPO = "%h/Projects/rolecrawl"  # the clone the unit files are written for
DEFAULT_CODE = f"{DEFAULT_REPO}/src"  # and the folder holding the package in it
DEFAULT_ICON = f"file://{DEFAULT_CODE}/rolecrawl/images/icon.svg"  # the mark, which the failed run's alert shows
DEFAULT_LOGS = "%h/.local/state/rolecrawl/logs"  # and where they log, XDG_STATE_HOME's default
DEFAULT_ENV = "%h/.config/rolecrawl/env"  # and the key file they load, in XDG_CONFIG_HOME's default
# The same three in the unit files from before the rename, and where those logged.
OLD_REPO = "%h/Projects/agentic-job-scout"
OLD_CODE = f"{OLD_REPO}/src"
OLD_LOGS_DEFAULT = "%h/.local/state/agentic-job-scout/logs"
OLD_CLONE = Path.home() / "Projects" / files.OLD_APP  # where OLD_REPO points
OLD_LOGS = files.xdg("XDG_STATE_HOME", "~/.local/state") / files.OLD_APP / "logs"
CRON_DAYS = {"Mon": 1, "Tue": 2, "Wed": 3, "Thu": 4, "Fri": 5, "Sat": 6, "Sun": 0}
WEEK = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")  # in date.weekday() order, whatever the locale

# macOS: one LaunchAgent that keeps `watch --runs` going while you are logged in (decision 0012).
LABEL = "rolecrawl.watch"  # after the systemd unit's name: a reverse-domain label would name a domain not ours
LAUNCH_AGENTS = Path.home() / "Library" / "LaunchAgents"  # "Per-user agents provided by the user", launchd.plist(5)
THROTTLE = 30  # seconds launchd waits before starting the watcher again, as RestartSec=30 does on Linux
# Windows: one Task Scheduler task, started at logon in your own session (decision 0012).
TASK = "rolecrawl\\watch"
TASK_XMLNS = "http://schemas.microsoft.com/windows/2004/02/mit/task"
RESTARTS = 255  # the most RestartOnFailure's Count takes (an unsignedByte), one a minute: never a tight loop
ALIVE_WITHIN = 120  # seconds: watch.alive older than this means the watcher is not answering


def day_list(cfg: Config) -> list[str]:
    """run_days as a list of three-letter day names."""
    days = cfg["run_days"]
    if days == "daily":
        return list(CRON_DAYS)
    if days == "weekdays":
        return ["Mon", "Tue", "Wed", "Thu", "Fri"]
    return [d[:3].title() for d in days]


def on_calendar(cfg: Config) -> list[str]:
    """systemd OnCalendar values: one per time of day."""
    days = day_list(cfg)
    prefix = "" if len(days) == 7 else ",".join(days) + " "
    return [f"{prefix}*-*-* {t}:00" for t in cfg["run_times"]]


def slots(cfg: Config, day: date) -> list[datetime]:
    """The run times on `day`, earliest first; none on a day run_days leaves out.

    Shared by next_slot and watch.Watcher.due, so what --show says and what the watcher does agree.
    """
    if WEEK[day.weekday()] not in day_list(cfg):
        return []
    return sorted(datetime.combine(day, datetime.strptime(t, "%H:%M").time()) for t in cfg["run_times"])


def next_slot(cfg: Config, now: datetime) -> datetime | None:
    """When the watcher starts the next run: the first slot after `now`, within a week; None with no run_times."""
    for ahead in range(8):
        for slot in slots(cfg, now.date() + timedelta(days=ahead)):
            if slot > now:
                return slot
    return None


def last_slot(cfg: Config, now: datetime) -> datetime | None:
    """The last time before `now` that a run was due, within a week; None with no run_times."""
    for back in range(8):
        for slot in reversed(slots(cfg, now.date() - timedelta(days=back))):
            if slot <= now:
                return slot
    return None


def in_words(at: datetime) -> str:
    """A time as a person would say it: 'Sunday 20 December at 07:03'."""
    return f"{at:%A} {at.day} {at:%B} at {at:%H:%M}"


def describe(cfg: Config) -> str:
    """When it runs, in words: 'Mon, Thu at 07:00 and 13:00'."""
    days = day_list(cfg)
    when = (
        "every day"
        if len(days) == 7
        else ("weekdays" if days == day_list({"run_days": "weekdays"}) else ", ".join(days))
    )
    every = cfg["discover_every_days"]
    disc = (
        "never looks for new companies"
        if not every
        else "looks for new companies afterwards" + ("" if every == 1 else f", every {every} days")
    )
    return f"{when} at {' and '.join(cfg['run_times'])}; {disc}"


def timer_text(cfg: Config) -> str:
    lines = [
        "[Unit]",
        "Description=Run rolecrawl (written by schedule.py from run_days and run_times in config.toml)",
        "",
        "[Timer]",
        *[f"OnCalendar={c}" for c in on_calendar(cfg)],
        "Persistent=true",
        "RandomizedDelaySec=10min",
        "",
        "[Install]",
        "WantedBy=timers.target",
        "",
    ]
    return "\n".join(lines)


PIPX_ENV = "pipx_metadata.json"  # in every environment pipx makes
# The system's own folders for temporary files on Linux, macOS and Windows, looked for in a path and never written to.
SYSTEM_TEMP = ("/tmp", "/var/tmp", "/var/folders", os.path.expandvars("${LOCALAPPDATA}/Temp"))  # noqa: S108


def temporary_copy() -> Path | None:
    """The folder that makes this copy of rolecrawl a temporary one, or None for a copy that stays.

    uvx and pipx run start a program from a cache, which each may empty, and a clone can sit in the system's folder for
    temporary files. uv's cache holds its environments in archive-v0 and the like, and a CACHEDIR.TAG. pipx names one
    in its cache by 15 digits of a hash, and one it installed after its package. A CACHEDIR.TAG alone proves nothing: uv
    puts one in an installed copy as well, and people put them in folders their backups leave out. Nor does TMPDIR,
    which can name a folder that stays.
    """
    env = Path(sys.prefix).resolve()
    if (env / PIPX_ENV).is_file() and re.fullmatch("[0-9a-f]{15}", env.name):
        return env.parent
    if re.fullmatch(r"\w+-v\d+", env.parent.name) and (env.parent.parent / "CACHEDIR.TAG").is_file():
        return env.parent.parent
    temporary = {Path(p).resolve() for p in SYSTEM_TEMP}
    return next((p for p in (*env.parents, *files.SHIPPED.resolve().parents) if p in temporary), None)


def make_it_last() -> str:
    """How to turn a temporary copy into one that stays, as a sentence with no full stop."""
    if (ROOT / "rolecrawl").is_file():  # a clone's launcher
        return "Move it to a folder that stays"
    return f"Install it: {'pipx' if (Path(sys.prefix) / PIPX_ENV).is_file() else 'uv tool'} install rolecrawl"


def not_from_here(folder: Path) -> str:
    """Why nothing is scheduled from the temporary copy in `folder`, and what to do instead."""
    return (
        f"This copy of rolecrawl is temporary, so a schedule would stop working: {ui.short(folder)} can be emptied at "
        f"any time. {make_it_last()}. Then run {files.program()} schedule."
    )


def render_unit(
    text: str, repo: Path, python: str, logs: Path = LOGS, code: Path = files.SHIPPED.parent, env: Path | None = None
) -> str:
    """A unit file pointed at this copy of the code, the right Python, your log folder and your key file.

    `code` is the folder holding the package; `repo` only matters to unit files from older versions
    (render_as_before). `env` is the key file, files.env_file() unless given, so the unit loads the same file every
    command reads, wherever ROLECRAWL_HOME puts it.

    systemd reads % as the start of a specifier (systemd.unit(5)). In a value it splits into words, it takes quotes off
    and reads escapes (systemd.syntax(7)), and in a command $ starts a variable (systemd.service(5)). It starts no
    program whose own path holds a quote or a backslash, whatever stands round it, so env starts that one.
    """
    home = str(Path.home())
    icon = (code / "rolecrawl" / "images" / "icon.svg").as_uri()
    put = {DEFAULT_LOGS: logs, DEFAULT_CODE: code, DEFAULT_ENV: env or files.env_file(), DEFAULT_REPO: repo}
    each = re.compile("|".join(map(re.escape, sorted([DEFAULT_ICON, "/usr/bin/python3", *put], key=len, reverse=True))))

    by_env = bool(re.search(r"""['"\\]""", python))
    if by_env:
        text = text.replace('ExecStart="/usr/bin/python3"', 'ExecStart=/usr/bin/env "/usr/bin/python3"')

    def filled(line: str) -> str:
        setting = line.partition("=")[0]

        def written(found: re.Match[str]) -> str:
            if found[0] == DEFAULT_ICON:  # an address writes a space as %20
                return icon.replace("%", "%%")
            path = str(put.get(found[0], python))
            under = found[0] in put and path.startswith(home + "/")
            path = path.removeprefix(home if under else "").replace("%", "%%")
            if setting in ("Environment", "ExecStart"):  # the others take the rest of the line as it is
                path = path.replace("\\", "\\\\").replace('"', '\\"')
            if setting == "ExecStart" and (by_env or found[0] in put):  # the program itself is never a variable
                path = path.replace("$", "$$")
            return "%h" + path if under else path

        return each.sub(written, line)

    return "\n".join(map(filled, text.split("\n")))


def render_as_before(
    text: str, repo: Path, python: str, logs: Path = LOGS, code: Path = files.SHIPPED.parent, env: Path | None = None
) -> str:
    """A unit file as versions up to 5.14 wrote it, so one of theirs is known (generated) and never taken for an edit.

    A space or a % in a folder's name went in as it was, and systemd read something else. `repo` is the clone, where
    the oldest ran their launcher.
    """
    home, env = str(Path.home()), env or files.env_file()

    def short(path: Path) -> str:
        return str(path).replace(home, "%h", 1) if str(path).startswith(home + "/") else str(path)

    if DEFAULT_ICON in text:  # a file address writes a space as %20, and systemd reads %% as one %
        icon = (code / "rolecrawl" / "images" / "icon.svg").as_uri()
        text = text.replace(DEFAULT_ICON, icon.replace("%", "%%"))
    # Each code folder before the repo it starts with; the old names for unit files from before the rename.
    out = text
    swaps = (((DEFAULT_LOGS, OLD_LOGS_DEFAULT), logs), ((DEFAULT_CODE, OLD_CODE), code), ((DEFAULT_ENV,), env))
    for placeholders, path in swaps:
        for placeholder in placeholders:
            out = out.replace(placeholder, short(path))
    for placeholder in (DEFAULT_REPO, OLD_REPO):
        out = out.replace(placeholder, short(repo))
    return out.replace("/usr/bin/python3", python)


def cron_line(cfg: Config, python: str) -> list[str]:
    days = day_list(cfg)
    dow = "*" if len(days) == 7 else ",".join(str(CRON_DAYS[d]) for d in days)
    command = (
        f"cd && PYTHONPATH={_cron_quote(files.SHIPPED.parent)} {_cron_quote(python)} -m rolecrawl run "
        f">> {_cron_quote(LOGS / 'pipeline.log')} 2>&1"
    )
    return [f"{int(t[3:])} {int(t[:2])} * * {dow} {command}" for t in cfg["run_times"]]


def _cron_quote(path: Path | str) -> str:
    r"""A path for the shell in a cron line, where a % ends the command unless a \ stands before it, even in quotes.

    That \ stands outside the quotes. Most crons take it off (crontab(5)), and where BusyBox's leaves it, the shell does.
    """
    return "\\%".join(shlex.quote(part) if part else "" for part in str(path).split("%"))


def systemctl(*args: str, quiet: bool = False) -> bool:
    """Whether systemctl --user did it. Its own messages ("Created symlink ...") stay out of the
    output; a failure is shown as a warning unless `quiet`, for a step that may fail harmlessly."""
    return tool("systemctl", "--user", *args, quiet=quiet).returncode == 0


# The units version 2 shipped, before the rename.
OLD_SERVICE = """[Unit]
Description=agentic-job-scout: look for new companies when due, then collect, filter, review and add to the tracker
Wants=network-online.target
After=network-online.target
OnFailure=agentic-job-scout-failed.service

[Service]
Type=oneshot
# Only for claude_backend "api": a file with ANTHROPIC_API_KEY=... (chmod 600). Optional.
EnvironmentFile=-%h/.config/agentic-job-scout/env
# The folder holding the agentic_job_scout package: src/ in a clone, site-packages in an install.
Environment=PYTHONPATH=%h/Projects/agentic-job-scout/src
WorkingDirectory=%h
ExecStart=/usr/bin/python3 -m agentic_job_scout run
StandardOutput=append:%h/.local/state/agentic-job-scout/logs/pipeline.log
StandardError=append:%h/.local/state/agentic-job-scout/logs/pipeline.log
# Discovery stops itself after 40 minutes; collecting and reviewing take up to 45 more.
TimeoutStartSec=150min
Nice=10
"""
OLD_FAILED = """[Unit]
Description=Tell me when the job search pipeline fails

[Service]
Type=oneshot
ExecStart=/usr/bin/notify-send -u critical -a "Job search" "Job search failed" "The daily run stopped with an error. See ~/.local/state/agentic-job-scout/logs/pipeline.log"
"""

# The run's and the watcher's units as 4.x and 5.0 shipped them, whose comment said the key file was
# "Only for claude_backend "api"". Every command reads it now (decision 0012).
KEY_FOR_API_ONLY = (
    '# Only for claude_backend "api": a file with ANTHROPIC_API_KEY=... (chmod 600). Optional.\n'
    "EnvironmentFile=-%h/.config/rolecrawl/env\n"
    "# The folder holding the rolecrawl package: src/ in a clone, site-packages in an install.\n"
    "Environment=PYTHONPATH=%h/Projects/rolecrawl/src\n"
    "WorkingDirectory=%h\n"
)
SERVICE_KEY_FOR_API_ONLY = (
    "[Unit]\nDescription=rolecrawl: look for new companies when due, then collect, filter, review and add to the "
    "tracker\nWants=network-online.target\nAfter=network-online.target\nOnFailure=rolecrawl-failed.service\n\n"
    "[Service]\nType=oneshot\n" + KEY_FOR_API_ONLY + "ExecStart=/usr/bin/python3 -m rolecrawl run\n"
    "StandardOutput=append:%h/.local/state/rolecrawl/logs/pipeline.log\n"
    "StandardError=append:%h/.local/state/rolecrawl/logs/pipeline.log\n"
    "# Discovery stops itself after 40 minutes; collecting and reviewing take up to 45 more.\n"
    "TimeoutStartSec=150min\nNice=10\n"
)
WATCH_KEY_FOR_API_ONLY = (
    "[Unit]\nDescription=rolecrawl: act when you move a card on the job search board\n"
    "Wants=network-online.target\nAfter=network-online.target\n\n"
    "[Service]\nType=simple\n" + KEY_FOR_API_ONLY + "ExecStart=/usr/bin/python3 -m rolecrawl watch\n"
    "# Started again if it stops with an error, after a pause so a fault that repeats can't spin.\n"
    "Restart=on-failure\nRestartSec=30\nNice=10\n\n[Install]\nWantedBy=default.target\n"
)

# The units' comment on the key file, and the one before Claude Code stopped getting its key, which main shipped
# before 5.0.0. A unit installed with that comment is still rolecrawl's own (generated).
KEY_KEPT_FROM_CLAUDE_CODE = (
    '# The key file every command reads too (chmod 600). Optional. On claude_backend "claude-code", rolecrawl\n'
    "# never passes ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN to Claude Code.\n"
)
KEY_BILLED_BY_CLAUDE_CODE = (
    '# The key file every command reads too (chmod 600). Optional. Keep an API key in it only on claude_backend "api":\n'
    '# on "claude-code", Claude Code bills a key it is given instead of your plan.\n'
)

# The run's and the watcher's units as 5.0 to 5.14 shipped them, with no quotes round a folder.
KEY_ONLY_FOR_THE_API = '# Only for claude_backend "api": a file with ANTHROPIC_API_KEY=... (chmod 600). Optional.\n'
SERVICE_UNQUOTED = SERVICE_KEY_FOR_API_ONLY.replace(KEY_ONLY_FOR_THE_API, KEY_KEPT_FROM_CLAUDE_CODE)
WATCH_UNQUOTED = WATCH_KEY_FOR_API_ONLY.replace(KEY_ONLY_FOR_THE_API, KEY_KEPT_FROM_CLAUDE_CODE)

# What the run's unit said up to 5.16, when the search for new companies came first, beside what it says now
SEARCH_FIRST = {
    "collect, filter, review and add to the tracker, then look for new companies when due": (
        "look for new companies when due, then collect, filter, review and add to the tracker"
    ),
    "# A run that has taken 90 minutes looks for no new companies, and a search is stopped after an hour.": (
        "# Discovery stops itself after 40 minutes; collecting and reviewing take up to 45 more."
    ),
}

# Unit files earlier versions wrote, so updating from one isn't taken for a hand edit. render_as_before fills them in.
PREVIOUS: dict[str, tuple[str, ...]] = {
    "rolecrawl.service": (SERVICE_KEY_FOR_API_ONLY, SERVICE_UNQUOTED),
    "rolecrawl-watch.service": (WATCH_KEY_FOR_API_ONLY, WATCH_UNQUOTED),
    "rolecrawl-failed.service": (
        '[Unit]\nDescription=Tell me when the job search pipeline fails\n\n[Service]\nType=oneshot\nExecStart=/usr/bin/notify-send -u critical -a "Job search" "Job search failed" "The daily run stopped with an error. See ~/.local/state/rolecrawl/logs/pipeline.log"\n',
        '[Unit]\nDescription=Tell me when the job search pipeline fails\n\n[Service]\nType=oneshot\nExecStart=/usr/bin/notify-send -u critical -a "rolecrawl" "rolecrawl: the run stopped" "The daily run stopped with an error. Status.md beside the tracker says why; the log is ~/.local/state/rolecrawl/logs/pipeline.log"\n',  # 5.12 and earlier, before the alert had an icon
        '[Unit]\nDescription=Tell me when the job search pipeline fails\n\n[Service]\nType=oneshot\nExecStart=/usr/bin/notify-send -u critical -a "rolecrawl" -i "file://%h/Projects/rolecrawl/src/rolecrawl/images/icon.svg" "rolecrawl: the run stopped" "The daily run stopped with an error. Status.md beside the tracker says why; the log is ~/.local/state/rolecrawl/logs/pipeline.log"\n',  # up to 5.14, which said so of a rolecrawl that was gone too
    ),
    "agentic-job-scout-failed.service": (
        OLD_FAILED,
        '[Unit]\nDescription=Tell me when the job search pipeline fails\n\n[Service]\nType=oneshot\nExecStart=/usr/bin/notify-send -u critical -a "Job search" "Job search failed" "The daily run stopped with an error. See ~/Projects/agentic-job-scout/runs/pipeline.log"\n',
    ),
    "agentic-job-scout.service": (
        OLD_SERVICE,
        '[Unit]\nDescription=agentic-job-scout: look for new companies when due, then collect, filter, review and add to the tracker\nWants=network-online.target\nAfter=network-online.target\nOnFailure=agentic-job-scout-failed.service\n\n[Service]\nType=oneshot\n# Only for claude_backend "api": a file with ANTHROPIC_API_KEY=... (chmod 600). Optional.\nEnvironmentFile=-%h/.config/agentic-job-scout/env\nWorkingDirectory=%h/Projects/agentic-job-scout\nExecStart=/usr/bin/python3 %h/Projects/agentic-job-scout/scout run\nStandardOutput=append:%h/.local/state/agentic-job-scout/logs/pipeline.log\nStandardError=append:%h/.local/state/agentic-job-scout/logs/pipeline.log\n# Discovery stops itself after 40 minutes; collecting and reviewing take up to 45 more.\nTimeoutStartSec=150min\nNice=10\n',
        '[Unit]\nDescription=agentic-job-scout: look for new companies when due, then collect, filter, review and add to the tracker\nWants=network-online.target\nAfter=network-online.target\nOnFailure=agentic-job-scout-failed.service\n\n[Service]\nType=oneshot\n# Only for claude_backend "api": a file with ANTHROPIC_API_KEY=... (chmod 600). Optional.\nEnvironmentFile=-%h/.config/agentic-job-scout/env\nWorkingDirectory=%h/Projects/agentic-job-scout\nExecStart=/usr/bin/python3 %h/Projects/agentic-job-scout/scout run\nStandardOutput=append:%h/Projects/agentic-job-scout/runs/pipeline.log\nStandardError=append:%h/Projects/agentic-job-scout/runs/pipeline.log\n# Discovery stops itself after 40 minutes; collecting and reviewing take up to 45 more.\nTimeoutStartSec=150min\nNice=10\n',
        """[Unit]
Description=Job search pipeline: collect, filter, review, add to the Obsidian tracker
Wants=network-online.target
After=network-online.target
OnFailure=agentic-job-scout-failed.service

[Service]
Type=oneshot
# Only for claude_backend "api": a file with ANTHROPIC_API_KEY=... (chmod 600). Optional.
EnvironmentFile=-%h/.config/agentic-job-scout/env
WorkingDirectory=%h/Projects/agentic-job-scout
ExecStart=/usr/bin/python3 %h/Projects/agentic-job-scout/run.py
StandardOutput=append:%h/Projects/agentic-job-scout/runs/pipeline.log
StandardError=append:%h/Projects/agentic-job-scout/runs/pipeline.log
TimeoutStartSec=45min
Nice=10
""",
    ),
}


def generated(name: str, logs: Path = LOGS) -> set[str]:
    """What this script writes for a unit with any Python it might pick, so its own files aren't taken for edits."""
    pythons = {sys.executable, "/usr/bin/python3", str(ROOT / ".venv" / "bin" / "python")}
    shipped = UNITS / name
    before = PREVIOUS.get(name, ())
    before += tuple(t.replace(KEY_KEPT_FROM_CLAUDE_CODE, KEY_BILLED_BY_CLAUDE_CODE) for t in before)
    templates = [(render_as_before, t) for t in before]
    now = shipped.read_text(encoding="utf-8") if shipped.exists() else ""
    was = functools.reduce(lambda unit, said: unit.replace(*said), SEARCH_FIRST.items(), now)
    templates += [(render_unit, now), (render_unit, was)] if now else []
    # This clone, and where it was before the rename: a unit written there is still one of ours.
    clones = {(ROOT, files.SHIPPED.parent), (OLD_CLONE, OLD_CLONE / "src")}
    # The key file as it is now, and the fixed one units named before they followed ROLECRAWL_HOME.
    envs = {files.env_file(), Path.home() / ".config" / files.APP / "env"}
    return {
        render(t, repo, p, logs, code, env)
        for render, t in templates
        for p in pythons
        for repo, code in clones
        for env in envs
    }


def what_it_starts(cron: list[str]) -> tuple[str, Path] | None:
    """The Python that the schedule here starts, and the folder of the rolecrawl package that it gives it.

    By what was installed, which can be from a copy that has been moved or removed since, or by `cron`, the lines of
    your crontab. None when nothing is scheduled, on Windows, and for a schedule written by hand in another way.
    """
    if sys.platform == "darwin":
        with suppress(OSError, ValueError, LookupError, TypeError, plistlib.InvalidFileException):
            agent = plistlib.loads(agent_file().read_bytes())
            return agent["ProgramArguments"][0], Path(agent["EnvironmentVariables"]["PYTHONPATH"])
    elif timer_installed():
        with suppress(OSError, ValueError):
            unit = (USER_UNITS / "rolecrawl.service").read_text(encoding="utf-8")
            words = shlex.split(" ".join(re.findall(r"^(?:Environment|ExecStart)=(.*)$", unit, re.M)))
            put = {"%h": str(Path.home()), "%%": "%", "$$": "$"}  # what render_unit writes in their place
            return started_by([re.sub(r"%h|%%|\$\$", lambda mark: put[mark[0]], word) for word in words])
    for line in cron:
        with suppress(ValueError):
            return started_by(shlex.split(line.replace("\\%", "%")))
    return None


def started_by(words: list[str]) -> tuple[str, Path] | None:
    """The Python and the PYTHONPATH in the words of a command that starts `python -m rolecrawl`."""
    code = [word.removeprefix("PYTHONPATH=") for word in words if word.startswith("PYTHONPATH=")]
    python = [
        before
        for before, option, module in zip(words, words[1:], words[2:], strict=False)
        if (option, module) == ("-m", "rolecrawl")
    ]
    return (python[0], Path(code[0])) if code and python else None


def retired() -> list[str]:
    """The units from earlier versions still installed."""
    return [n for n in RETIRED if (USER_UNITS / n).exists() or (USER_UNITS / n).is_symlink()]


def is_on(timer: str = TIMER) -> bool:
    """Whether the schedule is switched on: on Linux a timer (`timer`), on macOS the LaunchAgent, on Windows the task."""
    if sys.platform == "darwin":
        return launchd_is_on()
    if sys.platform == "win32":
        return task_is_on()
    return systemctl("is-enabled", timer, quiet=True)


def switched_on(unit: str, target: str) -> bool:
    """Whether a systemd unit is switched on, by the link that `systemctl enable` makes.

    Read from the disk, so it answers where systemctl does not: under su, from cron, or in a session with no bus.
    """
    return sys.platform not in ("darwin", "win32") and (USER_UNITS / f"{target}.wants" / unit).is_symlink()


def timer_installed() -> bool:
    """Whether a systemd timer starts the runs here."""
    return switched_on(TIMER, "timers.target")


def timer_stopped() -> bool:
    """Whether systemd says that the timer is not started, though it is switched on. False when it does not answer."""
    if not timer_installed():
        return False
    r = tool("systemctl", "--user", "is-active", TIMER, quiet=True, limit=ASK_WITHIN)
    return bool(r.returncode and r.stdout.strip())  # a state, such as inactive


def timer_off() -> bool:
    """Whether a systemd timer is there and switched off."""
    return (USER_UNITS / TIMER).is_file() and not timer_installed()


def watcher_installed() -> bool | None:
    """Whether the watcher starts by itself here: at login, or with the container. None when the system did not say."""
    if in_image() or not watcher_is_scheduler():
        return in_image() or switched_on(WATCHER, "default.target")
    if sys.platform == "darwin" and not agent_file().is_file():
        return False
    ask = (
        ("launchctl", "print", f"{domain()}/{LABEL}")
        if sys.platform == "darwin"
        else ("schtasks", "/query", "/tn", TASK)
    )
    code = tool(*ask, quiet=True, limit=ASK_WITHIN).returncode
    return None if code in (TOO_LONG, NOT_STARTED) else code == 0


def timer_times() -> Config | None:
    """The run_days and run_times that the installed timer has, or None when it is not as timer_text writes it."""
    try:
        text = (USER_UNITS / TIMER).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None
    found = re.findall(r"^OnCalendar=(?:([A-Za-z,]+) )?\*-\*-\* (\d\d:\d\d):00$", text, re.M)
    if not found or len(found) != text.count("OnCalendar="):
        return None
    days = found[0][0]
    return {"run_days": days.split(",") if days else "daily", "run_times": [at for _, at in found]}


def timer_set() -> datetime:
    """When the timer was last written, as each `schedule` does."""
    try:
        return datetime.fromtimestamp((USER_UNITS / TIMER).stat().st_mtime)
    except OSError:
        return datetime.now()


def was_on() -> bool:
    """Whether a timer from an earlier version is switched on."""
    return any(is_on(n) for n in retired() if n.endswith(".timer"))


def retire() -> None:
    """Stop and remove the units from earlier versions, keeping a copy of any you edited."""
    old = retired()
    timers = [n for n in old if n.endswith(".timer")]
    for timer in timers:
        systemctl("disable", "--now", timer)
    for name in old:
        path = USER_UNITS / name
        edited = path.is_file() and not path.is_symlink() and name in PREVIOUS
        if edited and path.read_text(encoding="utf-8") not in generated(name, OLD_LOGS) | generated(name):
            kept = path.with_name(f"{name}.{datetime.now():%Y-%m-%d-%H%M%S}.bak")
            shutil.copy(path, kept)
            ui.warn(f"Kept your edited {name} as {kept.name}", "copy any lines you added into its new unit")
        path.unlink(missing_ok=True)
        ui.ok(f"Removed {name}", RETIRED[name])
    for timer in timers:
        # Or systemd keeps listing the removed timer; it says "not loaded" when there's nothing to clear.
        systemctl("reset-failed", timer, quiet=True)


def without_folder(unit: str) -> str:
    """A unit with the folder of the code and its Python left out, so one written from another copy is no edit.

    Only a folder that holds code: a clone's src/, or an install's site-packages/. A picture anywhere else is the user's,
    and so is a command that does more than start a Python.
    """
    holds_code = r"/(?:src|(?:site|dist)-packages)"
    unit = re.sub(rf'^Environment=("?)PYTHONPATH=.*{holds_code}\1$', "Environment=PYTHONPATH=", unit, flags=re.M)
    # Up to 5.14 a space in the path stood there with no quotes round it. " /" starts another word.
    python = r"""(?:/usr/bin/env )?(?:"(?:[^"\\]|\\.)*/python[\d.]*"|/(?:(?! /)[^"\n])*/python[\d.]*)"""
    unit = re.sub(rf"^ExecStart={python}(?= -m )", "ExecStart=", unit, flags=re.M)
    unit = re.sub(rf'(?<="file://)[^"]*{holds_code}(?=/rolecrawl/images/icon\.svg")', "", unit)
    return re.sub(rf'(?<= sh ")(?:[^"\\]|\\.)*{holds_code}(?=/rolecrawl/__main__\.py")', "", unit)


def install(cfg: Config, python: str) -> str:
    """Write the units, retire the ones from earlier versions, and turn the timer and the watcher on.

    Returns what to do when systemd refused a step, or "". The warnings before it give systemd's own words.
    """
    USER_UNITS.mkdir(parents=True, exist_ok=True)
    files.make_dir(LOGS)  # systemd appends to the log but won't create its folder
    retire()
    for name in SERVICES:
        target = USER_UNITS / name
        new = render_unit((UNITS / name).read_text(encoding="utf-8"), ROOT, python)
        if target.is_symlink():
            target.unlink(missing_ok=True)  # older installs linked into the repo; a real file can't change under it
        elif target.exists() and without_folder(target.read_text(encoding="utf-8")) not in {
            without_folder(unit) for unit in generated(name)
        }:
            # Edited by hand: keep it under a dated name, so a later run can't overwrite the backup.
            kept = target.with_name(f"{target.name}.{datetime.now():%Y-%m-%d-%H%M%S}.bak")
            shutil.copy(target, kept)
            ui.warn(f"Kept your edited copy as {kept.name}", "copy back any lines you added")
        files.write_text(target, new)
        ui.ok(f"Wrote {ui.short(target)}")
    timer = USER_UNITS / TIMER
    if timer.is_symlink():
        timer.unlink(missing_ok=True)
    files.write_text(timer, timer_text(cfg))
    ui.ok(f"Wrote {ui.short(timer)}")
    done = [  # every step is tried: one that works still leaves you nearer to a working schedule
        systemctl("daemon-reload"),
        systemctl("enable", "--now", TIMER),
        systemctl("restart", TIMER),  # so a changed schedule takes effect now
        systemctl("enable", WATCHER),
        systemctl("restart", WATCHER),  # started, or started again on the code and settings as they are now
    ]
    if not all(done):
        return (
            "systemd refused part of the schedule, so the runs, the board watcher or both may be off: see the warnings "
            f"above. The unit files are written. Put right what systemd says, then run {files.program()} schedule again."
        )
    ui.ok(
        "The board is being watched",
        f"cards you add in {names.TO_ADD}, move into {names.TO_DRAFT} or {names.NOT_APPLYING}, or move back are acted on; journalctl --user -u {WATCHER} shows what it did",
    )
    return ""


def off() -> str:
    """Turn the timer and the watcher off. Returns which systemd kept on and why, or ""."""
    kept = []
    for unit in (TIMER, WATCHER):
        # A refusal is harmless when the unit is not there, as with a watcher on an install from before it.
        r = tool("systemctl", "--user", "disable", "--now", unit, quiet=True)
        if r.returncode and still_on(unit):
            kept.append(f"{unit} ({reason(r)})")
    if kept:
        return (
            f"systemd did not turn off {' or '.join(kept)}, so it may still run. Put right what systemd says, then "
            f"run {files.program()} schedule --off again."
        )
    say_off()
    return ""


def still_on(unit: str) -> bool:
    """Whether systemd has `unit` running or enabled. When it will not say, whether the unit's file is there.

    systemctl show answers in fixed words on every system, and exits 0 for a unit that does not exist.
    """
    r = tool("systemctl", "--user", "show", unit, "-p", "ActiveState", "-p", "UnitFileState", quiet=True)
    if r.returncode:
        return (USER_UNITS / unit).exists()
    state = dict(line.partition("=")[::2] for line in r.stdout.splitlines())
    running = state.get("ActiveState") not in ("inactive", "failed")
    return running or state.get("UnitFileState", "").startswith("enabled")


def say_off() -> None:
    ui.ok("Scheduled runs and the board watcher are off", f"{files.program()} schedule turns them back on")


def python_for(cfg: Config) -> str:
    """The Python for scheduled runs: the project's .venv when the anthropic package is needed, or the one running this.

    Not a fixed /usr/bin/python3: on macOS that's Python 3.9, too old for the pipeline. A virtual
    environment on Windows keeps it in Scripts\\python.exe.
    """
    venv = ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    needed = any(ai.named(cfg, step)[1] == "anthropic" for step in ai.STEPS)
    return str(venv) if needed and venv.exists() else sys.executable


def main() -> None:
    ap = ui.parser(
        __doc__.splitlines()[0],
        [
            f"{files.program()} schedule          # run every day and watch the board",
            f"{files.program()} schedule --show",
            f"{files.program()} schedule --off",
        ],
    )
    ap.add_argument("--show", action="store_true", help="say when it would run, change nothing")
    ap.add_argument("--off", action="store_true", help="stop the scheduled runs")
    args = ap.parse_args()
    cfg = config()
    if in_image():
        in_container(cfg, args.show)
        return
    if watcher_is_scheduler():
        watcher_schedule(cfg, args.show, args.off)
        return
    if args.off:
        if not shutil.which("systemctl"):  # no timer here to turn off: a cron line is yours to remove
            ui.say(
                "No systemd here, so there's no timer to turn off. Remove rolecrawl's lines with crontab -e instead."
            )
            return
        stop_for(off())
        return
    if args.show:
        with ui.result():  # what was asked for: stdout
            show_linux(cfg)
        return
    if folder := temporary_copy():
        sys.exit(not_from_here(folder))
    python = python_for(cfg)
    if not shutil.which("systemctl"):
        ui.say(f"Runs {ui.paint(describe(cfg), ui.BOLD)}.")
        ui.say("No systemd here. Add these lines with crontab -e instead:")
        for line in cron_line(cfg, python):
            ui.out(f"  {line}")  # lines to copy: stdout, on their own
        ui.say(watch_yourself())
        sys.exit(0)
    stop_for(install(cfg, python))
    ui.say(f"Runs {ui.paint(describe(cfg), ui.BOLD)}.")
    if when := next_run():
        ui.ok(
            f"Next run: {when}",
            "up to 10 minutes after the time set, so runs are spread out rather than all starting at once",
        )


def show_linux(cfg: Config) -> None:
    """What starts the runs on Linux, as systemd and your crontab say now: the timer, cron lines, both or neither."""
    cron = cron_runs() or []
    on = tool("systemctl", "--user", "is-enabled", TIMER, quiet=True) if shutil.which("systemctl") else None
    # With no answer at all, as under su, a timer file still says that it may be on.
    if on and (on.returncode == 0 or (not on.stdout.strip() and (USER_UNITS / TIMER).exists())):
        r = tool("systemctl", "--user", "is-active", TIMER, quiet=True)
        if r.returncode == 0:
            ui.say(f"Runs {ui.paint(describe(cfg), ui.BOLD)}.")
            if when := next_run():
                ui.ok(f"Next run: {when}")
            if systemctl("is-active", WATCHER, quiet=True) or watcher_alive():
                ui.ok("The board is being watched")
            else:
                not_watched(f"{files.program()} schedule starts the watcher")
            warn_of_two(cron)
            return
        if r.stdout.strip():  # a state, such as inactive: systemd answered
            ui.warn(
                "The timer is installed but not started, so it starts no run",
                f"{files.program()} schedule starts it, or says why systemd will not",
            )
        else:
            ui.warn(f"systemd did not answer, so whether the timer runs is not known ({reason(r)})")
        if not cron:
            return
    if not cron:
        not_installed(cfg)
        return
    ui.say("cron starts the runs, by these lines of your crontab. run_days and run_times do not change them:")
    for line in cron:
        ui.out(f"  {line}")
    ui.hint("Whether the cron service itself is running is not checked here.")
    if watcher_alive():
        ui.ok("The board is being watched")
    else:
        not_watched(f"keep {files.program()} watch running for the cards you move")


def in_container(cfg: Config, show: bool) -> None:
    """schedule in rolecrawl's own container: what the container does already, and with --show whether it does."""
    if not show:
        ui.say(IN_IMAGE)
        return
    with ui.result():  # what was asked for: stdout
        if not watcher_alive():
            if at_work():
                not_answering()
            else:
                ui.say(f"Not running. {IN_IMAGE}")
        elif watcher_runs() is None:
            runs_not_known("docker compose restart rolecrawl")
        elif watcher_runs():
            ui.say(f"Runs {ui.paint(describe(cfg), ui.BOLD)}.")
            ui.ok("The board is being watched")
        else:
            line = "delete the command: line under rolecrawl in compose.yaml"
            runs_paused(cfg, line, "docker compose up -d")
            ui.hint(f"More: {ui.page('deployment.md#pause-the-daily-runs')}")


def not_watched(way_on: str) -> None:
    """What --show says where no watcher has read the board of late: one is at work all the same, or there is none."""
    if at_work():
        not_answering()
    else:
        ui.warn("Nothing is watching the board", way_on)


def not_answering() -> None:
    ui.warn(f"The watcher is not answering: see {ui.short(LOGS / 'watch.log')}")


def runs_not_known(restart: str) -> None:
    """What --show says of a watcher whose watch.alive does not say whether it starts the runs."""
    ui.say("Whether scheduled runs are on is not known.")
    ui.ok("The board is being watched")
    ui.hint("The watcher has not recorded it.")
    ui.hint(f"To find out, restart it: {restart}")


def runs_paused(cfg: Config, resume: str, command: str) -> None:
    """What --show says where the watcher should start the runs and does not: the state, what works, the way on."""
    ui.say(f"Scheduled runs are {ui.paint('paused', ui.BOLD)}.")
    ui.ok("The board is being watched", "cards you add or move are still acted on")
    ui.hint(f"To resume, {resume}.")
    ui.hint(f"Then run: {command}")
    ui.hint(f"Runs then start {describe(cfg).split(';')[0]}.")


def not_installed(cfg: Config) -> None:
    """What --show says with no schedule installed: a watcher you started yourself may watch the board all the same."""
    if not watcher_alive():
        if not (quiet := at_work()) or not watcher_runs():
            not_scheduled(cfg)
        if quiet:
            not_answering()
    elif watcher_runs():
        ui.say(f"Runs {ui.paint(describe(cfg), ui.BOLD)}.")
        ui.ok("The board is being watched", "by a watcher you started yourself: the runs stop when it stops")
    elif watcher_runs() is None:
        runs_not_known(f"stop it, then run {files.program()} watch as you did before")
    else:
        not_scheduled(cfg)
        ui.ok("The board is being watched", "by a watcher you started yourself, which starts no runs")


def stop_for(problem: str) -> None:
    """Stop the command when there is a problem to say."""
    if problem:
        sys.exit(problem)


def not_scheduled(cfg: Config) -> None:
    when = describe(cfg).split(";")[0]
    ui.say(f"Not scheduled. {files.program()} schedule would run it {when}, and watch the board for cards you move.")


def watcher_is_scheduler() -> bool:
    """Whether the watcher starts the runs on this system, started at login, rather than a systemd timer or cron."""
    return sys.platform in ("darwin", "win32")


IN_IMAGE = (
    "In the container, docker compose up -d starts the runs and watches the board, so there is nothing to schedule."
)


def watch_yourself() -> str:
    """What cron leaves to you: it starts the runs, and cannot keep the watcher going."""
    return f"cron starts the runs only. For the cards you add or move, keep {files.program()} watch running too."


def can_install() -> bool:
    """Whether `schedule` can set up the runs and the watcher here, rather than print lines for crontab."""
    return watcher_is_scheduler() or shutil.which("systemctl") is not None


def install_for_system(cfg: Config) -> str:
    """Install the schedule the way this system runs things: systemd on Linux, a LaunchAgent on macOS, a task on Windows.

    Returns what stopped it, or "". schedule stops with it; init says it and carries on to its summary.
    """
    if sys.platform == "darwin":
        return launchd_install(cfg)
    if sys.platform == "win32":
        return task_install(cfg)
    return install(cfg, python_for(cfg))


def off_for_system() -> str:
    """Turn off what install_for_system set up, and only that. Returns what is still on and why, or "".

    schedule --off stops with it; init says it and carries on to its summary.
    """
    if sys.platform == "darwin":
        return launchd_off()
    if sys.platform == "win32":
        return task_off()
    return off()


def watcher_schedule(cfg: Config, show: bool, turn_off: bool) -> None:
    """schedule, --show and --off where the watcher is the scheduler (decision 0012)."""
    if turn_off:
        stop_for(off_for_system())
        return
    if show:
        with ui.result():  # what was asked for: stdout
            if not is_on():
                not_installed(cfg)
                return
            if watcher_alive() and watcher_runs() is None:
                runs_not_known(f"{files.program()} schedule. Stop it first if you started it yourself")
                return
            if watcher_alive() and not watcher_runs():  # it was started by hand, and keeps the scheduled one out
                program = files.program()
                runs_paused(cfg, f"stop the {program} watch you started yourself", f"{program} schedule")
                return
            ui.say(f"Runs {ui.paint(describe(cfg), ui.BOLD)}.")
            if slot := next_slot(cfg, datetime.now()):
                ui.ok(f"Next run: {in_words(slot)}")
            if watcher_alive():
                ui.ok("The board is being watched")
            else:
                not_answering()
        return
    if folder := temporary_copy():
        sys.exit(not_from_here(folder))
    stop_for(install_for_system(cfg))
    ui.say(f"Runs {ui.paint(describe(cfg), ui.BOLD)}.")
    if slot := next_slot(cfg, datetime.now()):
        ui.ok(
            f"Next run: {in_words(slot)}",
            "the watcher starts it, and catches up a run it missed earlier the same day",
        )


def watcher_alive() -> bool:
    """Whether the watcher read the whole board in the last two minutes, and is still at work.

    watch.beat writes watch.alive when it does. A watcher that stopped leaves the file behind, so its lock is asked
    too. One an older version started, which writes no runs= line, may hold no lock: the file's age decides.
    """
    try:
        fresh = time.time() - (LOGS / "watch.alive").stat().st_mtime < ALIVE_WITHIN
    except OSError:
        return False
    return fresh and (watcher_runs() is None or at_work())


def at_work() -> bool:
    """Whether a watcher is running on this computer, by its lock.

    It can go on for hours with an old watch.alive: when a card cannot be read, or the disk is full.
    """
    try:
        return common.work_on("watcher") == "going"
    except OSError:
        return False


def watcher_runs() -> bool | None:
    """Whether the watcher starts the runs, as watch --runs does, by its own word in watch.alive (watch.beat).

    None when it does not say, as one an older version started does not.
    """
    try:
        said = (LOGS / "watch.alive").read_text(encoding="utf-8").splitlines()[1:]
    except (OSError, ValueError):
        return None
    return {"runs=yes": True, "runs=no": False}.get(said[0]) if said else None


def reason(r: subprocess.CompletedProcess[str]) -> str:
    """Why a system program failed, in its own words."""
    words = (r.stderr or r.stdout or "").strip()
    if len(words) > 400:  # the end says why, from a whole word on
        words = "… " + words[-400:].partition(" ")[2]
    return words or f"exit code {r.returncode}"


TOO_LONG, NOT_STARTED = 124, 127  # what tool gives for a program that did not answer, as a shell does
ASK_WITHIN = 5.0  # seconds that a question about how things stand may take


def tool(name: str, *args: str, quiet: bool = False, limit: float = 60) -> subprocess.CompletedProcess[str]:
    """Run a system program by the path files.program_path finds, with its arguments as a list, never through a shell.

    Only its exit code is read, but for crontab -l and systemctl show: the rest answer in the system's language. A
    failure is shown as a warning unless `quiet`, for a step that may fail harmlessly. A program that takes longer than
    `limit` seconds is stopped.
    """
    program = files.program_path(name)
    cmd = [program or name, *args]
    try:
        if not program:  # never started by its bare name
            raise FileNotFoundError(f"{name} is missing")
        r = subprocess.run(
            cmd, capture_output=True, text=True, check=False, encoding="utf-8", errors="replace", timeout=limit
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        code = TOO_LONG if isinstance(e, subprocess.TimeoutExpired) else NOT_STARTED
        r = subprocess.CompletedProcess(cmd, code, "", str(e))
    if r.returncode and not quiet:
        ui.warn(f"{name} {' '.join(args)} failed", reason(r))
    return r


def launchctl(*args: str, quiet: bool = False) -> bool:
    """Whether launchctl did it. Start and stop with bootstrap and bootout: load and unload are its legacy commands."""
    return tool("launchctl", *args, quiet=quiet).returncode == 0


def domain() -> str:
    """Your login session's launchd domain, as launchctl(1) names it."""
    return f"gui/{os.getuid()}"


def agent_file() -> Path:
    return LAUNCH_AGENTS / f"{LABEL}.plist"


def launch_agent(cfg: Config) -> dict[str, object]:
    """The LaunchAgent: `watch --runs` at login and whenever it stops, logging to watch.log.

    launchd expands no ~ and starts jobs with a bare PATH, so every folder is written out in full:
    Homebrew's on Apple silicon and on Intel, then where Claude Code's installer puts `claude`.
    """
    home = Path.home()
    path = [
        "/opt/homebrew/bin",
        "/usr/local/bin",
        str(home / ".local" / "bin"),
        "/usr/bin",
        "/bin",
        "/usr/sbin",
        "/sbin",
    ]
    log = str(LOGS / "watch.log")
    return {
        "Label": LABEL,
        "ProgramArguments": [python_for(cfg), "-m", "rolecrawl", "watch", "--runs"],
        "EnvironmentVariables": {"PYTHONPATH": str(files.SHIPPED.parent), "PATH": ":".join(path)},
        "WorkingDirectory": str(home),  # as the systemd units' WorkingDirectory=%h and the cron line's cd
        "RunAtLoad": True,
        "KeepAlive": True,  # started again however it stops, at most once every THROTTLE seconds
        "ThrottleInterval": THROTTLE,
        # A run the watcher started keeps going when the watcher is reloaded or stops: launchd would otherwise kill
        # its whole process group, and the day's slot, already counted as run, would never be caught up.
        "AbandonProcessGroup": True,
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }


def launchd_is_on() -> bool:
    """Whether the LaunchAgent is installed and loaded: its plist is there and launchctl print knows it."""
    return agent_file().is_file() and launchctl("print", f"{domain()}/{LABEL}", quiet=True)


def launchd_install(cfg: Config) -> str:
    """Write the LaunchAgent and load it now, replacing the one loaded before, so the watcher runs this code.

    Returns why launchd refused it, or "".
    """
    files.make_dir(LOGS)  # launchd opens watch.log, but makes no folder for it
    LAUNCH_AGENTS.mkdir(parents=True, exist_ok=True)
    target = agent_file()
    files.write_text(target, plistlib.dumps(launch_agent(cfg)).decode("utf-8"))
    target.chmod(0o644)  # launchd refuses an agent that others can write to
    ui.ok(f"Wrote {ui.short(target)}")
    service = f"{domain()}/{LABEL}"
    if launchctl("bootout", service, quiet=True):  # it was loaded: bootstrap fails until it has gone
        unloaded(service)
    if not launchctl("bootstrap", domain(), str(target)):
        return (
            f"launchd did not load {ui.short(target)}: see the warning above. Run {files.program()} schedule from a "
            "terminal on the Mac you are logged in at, as it cannot load an agent over SSH. If rolecrawl is turned "
            "off under System Settings, General, Login Items, turn it on there first."
        )
    ui.ok(
        "The board is being watched, and the watcher starts each run",
        f"cards you add in {names.TO_ADD}, move into {names.TO_DRAFT} or {names.NOT_APPLYING}, or move back are acted on; "
        f"{ui.short(LOGS / 'watch.log')} shows what it did",
    )
    cron_warning()
    return ""


def unloaded(service: str) -> bool:
    """Whether launchd no longer has `service`, waiting up to five seconds for it to go."""
    for _ in range(20):
        if not launchctl("print", service, quiet=True):
            return True
        time.sleep(0.25)
    return False


def launchd_off() -> str:
    """Unload the LaunchAgent and delete its plist: the one file `schedule` wrote on macOS.

    Returns why launchd kept the watcher running, or "".
    """
    service = f"{domain()}/{LABEL}"
    r = tool("launchctl", "bootout", service, quiet=True)  # refused too when it is not loaded
    agent_file().unlink(missing_ok=True)  # either way, so it never starts at your next login
    if r.returncode and not unloaded(service):
        return (
            f"launchd did not stop the watcher ({reason(r)}), so it runs until you log out. Its file is deleted, so it "
            f"does not start at your next login. To stop it now, run: launchctl bootout {service}"
        )
    say_off()
    return ""


# A cron line that starts rolecrawl's `run`, or its `watch` with what follows. Not a backup of rolecrawl's folder.
CRON_COMMAND = re.compile(r"rolecrawl['\"]?(?:\s+-\S+)*\s+(?:run(?=[\s;&|>]|$)|watch(?P<options>\s[^;&|]*))")


def starts_runs(line: str) -> bool:
    """Whether a cron line starts the runs: with `run`, or with `watch --runs`, however that option is typed.

    `watch` alone only acts on the board.
    """
    for command in CRON_COMMAND.finditer(line):
        options = command["options"]
        if options is None:
            return True
        for typed in re.split(r"[\s'\">]+", options):
            if (len(typed) > 2 and "--runs".startswith(typed)) or names.SHORT["--runs"][1] in names.split_letters(
                typed
            )[0]:
                return True
    return False


def cron_runs(limit: float = 60) -> list[str] | None:
    """The lines of your crontab that start the runs, or None when it took too long. It is read, never edited."""
    r = tool("crontab", "-l", quiet=True, limit=limit)  # exit 1 with no crontab at all
    if r.returncode == TOO_LONG:
        return None
    lines = r.stdout.splitlines() if r.returncode == 0 else []
    return [line.strip() for line in lines if starts_runs(line) and not line.lstrip().startswith("#")]


def cron_times(lines: list[str]) -> list[list[str]]:
    """The five fields of each of these lines that say when it runs."""
    return sorted(line.split()[:5] for line in lines)


def cron_warning() -> None:
    """Warn when your crontab runs rolecrawl too, from before, which would run each day twice."""
    warn_of_two(cron_runs() or [])


def warn_of_two(cron: list[str]) -> None:
    if cron:
        ui.warn(
            "Your crontab runs rolecrawl too, so each run would happen twice",
            "remove its rolecrawl lines with crontab -e",
        )


def schtasks(*args: str, quiet: bool = False) -> bool:
    """Whether schtasks did it."""
    return tool("schtasks", *args, quiet=quiet).returncode == 0


def task_is_on(name: str = TASK) -> bool:
    """Whether the task is registered: schtasks /query exits 0."""
    return schtasks("/query", "/tn", name, quiet=True)


def task_user() -> str:
    """You, as Task Scheduler names an account: DOMAIN\\name, from the variables Windows sets at logon."""
    name = os.environ.get("USERNAME") or getpass.getuser()
    domain = os.environ.get("USERDOMAIN")
    return f"{domain}\\{name}" if domain else name


def task_xml(pythonw: Path, user: str, name: str = TASK) -> str:
    """The task `name`, as Task Scheduler's XML: `watch --runs` under pythonw.exe at your logon, in your own session.

    Built with ElementTree, which escapes every value, so no path or name can change the XML around it.
    InteractiveToken runs it only in your session, with no password stored; LeastPrivilege, never elevated.
    S4U would run it while you are logged out, but with no access to the network.
    ExecutionTimeLimit PT0S, or Task Scheduler stops it after 72 hours. `name` is TASK but for the CI test that
    registers it for real under a name of its own (tests/test_schedule.py, TaskOnTheWindowsRunner).
    """

    def add(parent: ET.Element, tag: str, text: str = "", **attributes: str) -> ET.Element:
        element = ET.SubElement(parent, tag, attributes)
        element.text = text or None
        return element

    task = ET.Element("Task", {"version": "1.2", "xmlns": TASK_XMLNS})
    info = add(task, "RegistrationInfo")
    add(info, "Description", "rolecrawl: act when you move a card on the board, and start the daily run at run_times")
    add(info, "URI", "\\" + name)
    trigger = add(add(task, "Triggers"), "LogonTrigger")
    add(trigger, "Enabled", "true")
    add(trigger, "UserId", user)  # your own logon, never anyone's
    principal = add(add(task, "Principals"), "Principal", id="Author")
    add(principal, "UserId", user)
    add(principal, "LogonType", "InteractiveToken")
    add(principal, "RunLevel", "LeastPrivilege")
    settings = add(task, "Settings")
    for tag, value in (
        ("MultipleInstancesPolicy", "IgnoreNew"),
        ("DisallowStartIfOnBatteries", "false"),
        ("StopIfGoingOnBatteries", "false"),
        ("AllowStartOnDemand", "true"),
        ("Enabled", "true"),
        ("ExecutionTimeLimit", "PT0S"),
    ):
        add(settings, tag, value)
    restart = add(settings, "RestartOnFailure")
    add(restart, "Interval", "PT1M")
    add(restart, "Count", str(RESTARTS))
    run = add(add(task, "Actions", Context="Author"), "Exec")
    add(run, "Command", subprocess.list2cmdline([str(pythonw)]))  # quoted when it holds a space
    add(run, "Arguments", subprocess.list2cmdline(["-m", "rolecrawl", "watch", "--runs"]))
    add(run, "WorkingDirectory", str(files.SHIPPED.parent))  # so -m finds the package: a task sets no PYTHONPATH
    return '<?xml version="1.0" encoding="UTF-16"?>\n' + ET.tostring(task, encoding="unicode") + "\n"


def task_install(cfg: Config) -> str:
    """Register the task from XML in a temporary folder, ending the watcher it started before, then start it now.

    It runs pythonw.exe beside the Python python_for picks: the same Python, with no console window.
    Returns what stopped it, or "".
    """
    pythonw = Path(python_for(cfg)).with_name("pythonw.exe")
    if not pythonw.is_file():
        return (
            f"{pythonw} is missing, and the task needs it to run without a window. "
            f"Install Python from python.org, which includes it, then run {files.program()} schedule again."
        )
    files.make_dir(LOGS)
    if not register_task(task_xml(pythonw, task_user())):
        return f"Task Scheduler did not register {TASK}: see the warning above. Nothing was changed."
    schtasks("/end", "/tn", TASK, quiet=True)  # so the watcher starts again on this code; none may be running
    ui.ok(f"Registered the task {TASK}", "it starts the watcher when you log on, and starts it again if it fails")
    if not schtasks("/run", "/tn", TASK):
        return (
            f"Task Scheduler registered {TASK} but did not start it, so nothing watches the board until you next log "
            f"on: see the warning above. To start it now, run {files.program()} schedule again."
        )
    ui.ok(
        "The board is being watched, and the watcher starts each run",
        f"cards you add in {names.TO_ADD}, move into {names.TO_DRAFT} or {names.NOT_APPLYING}, or move back are acted on; "
        f"{ui.short(LOGS / 'watch.log')} shows what it did",
    )
    return ""


def register_task(xml: str, name: str = TASK) -> bool:
    """Whether schtasks registered `xml` as the task `name`, replacing one of that name, from a temporary file.

    The file is UTF-16 with its byte order mark, as task_xml's declaration says.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "rolecrawl-watch.xml"
        path.write_bytes(xml.encode("utf-16"))
        return schtasks("/create", "/xml", str(path), "/tn", name, "/f")


def task_off(name: str = TASK) -> str:
    """End the watcher and delete the task: the one thing `schedule` registered on Windows.

    Returns why Task Scheduler kept the task, or "".
    """
    schtasks("/end", "/tn", name, quiet=True)  # it may not be running
    r = tool("schtasks", "/delete", "/tn", name, "/f", quiet=True)
    if r.returncode and task_is_on(name):  # refused, rather than not there
        return (
            f"Task Scheduler did not delete {name}, so it still starts at logon. It said: {reason(r)} "
            f"Run: schtasks /delete /tn {name} /f"
        )
    say_off()
    return ""


def next_run() -> str:
    """When the timer fires next, as a person would say it, from systemd; empty if it won't say.

    Read with systemctl show, not printed with list-timers: that table ends with a hint to pass
    --all, which is systemctl's option, not this command's.
    """
    r = tool("systemctl", "--user", "show", TIMER, "-p", "NextElapseUSecRealtime", "--value", quiet=True)
    raw = r.stdout.strip()  # such as "Sun 2026-12-20 07:03:34 GMT"
    try:
        at = datetime.strptime(" ".join(raw.split()[:3]), "%a %Y-%m-%d %H:%M:%S")
    except ValueError:
        return raw
    return in_words(at)


if __name__ == "__main__":
    main()
