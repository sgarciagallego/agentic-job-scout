#!/usr/bin/env python3
"""Run the pipeline on a schedule: ./scout schedule

Reads `run_days` and `run_times` from config.toml and installs a systemd user timer that
starts ./scout run at those times. Each run looks for new companies first when discovery is
due (`discover_every_days`), then collects and reviews straight after, so there's one
timer, not two.

  ./scout schedule          install or update the timer to match config.toml
  ./scout schedule --show   say when it would run, and change nothing
  ./scout schedule --off    stop the scheduled runs

Change run_days or run_times in config.toml, then run ./scout schedule again. Without systemd
(macOS, or Linux without it) it prints a crontab line to add with `crontab -e` instead.
"""

from __future__ import annotations

import argparse
import shlex
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import files, ui
from .common import LOGS, ROOT, Config, config

UNITS = files.SHIPPED / "systemd"
USER_UNITS = Path.home() / ".config" / "systemd" / "user"
TIMER = "agentic-job-scout.timer"
SERVICES = ("agentic-job-scout.service", "agentic-job-scout-failed.service")
# The separate discovery timer from before discovery joined the daily run.
RETIRED = ("agentic-job-scout-discover.timer", "agentic-job-scout-discover.service")
DEFAULT_REPO = "%h/Projects/agentic-job-scout"  # the clone the unit files are written for
DEFAULT_CODE = f"{DEFAULT_REPO}/src"  # and the folder holding the package in it
DEFAULT_LOGS = "%h/.local/state/agentic-job-scout/logs"  # and where they log, XDG_STATE_HOME's default
CRON_DAYS = {"Mon": 1, "Tue": 2, "Wed": 3, "Thu": 4, "Fri": 5, "Sat": 6, "Sun": 0}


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
        else "looks for new companies first" + ("" if every == 1 else f" every {every} days")
    )
    return f"{when} at {' and '.join(cfg['run_times'])}; {disc}"


def timer_text(cfg: Config) -> str:
    lines = [
        "[Unit]",
        "Description=Run agentic-job-scout (written by schedule.py from run_days and run_times in config.toml)",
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


def render_unit(text: str, repo: Path, python: str, logs: Path = LOGS, code: Path = files.SHIPPED.parent) -> str:
    """A unit file pointed at this copy of the code, the right Python and your log folder.

    `code` is the folder holding the package; `repo` only matters to unit files from older
    versions, which ran the ./scout launcher in a clone.
    """
    home = str(Path.home())

    def short(path: Path) -> str:
        return str(path).replace(home, "%h", 1) if str(path).startswith(home + "/") else str(path)

    # DEFAULT_CODE before DEFAULT_REPO, which it starts with.
    out = text.replace(DEFAULT_LOGS, short(logs)).replace(DEFAULT_CODE, short(code)).replace(DEFAULT_REPO, short(repo))
    return out.replace("/usr/bin/python3", python)


def cron_line(cfg: Config, python: str) -> list[str]:
    days = day_list(cfg)
    dow = "*" if len(days) == 7 else ",".join(str(CRON_DAYS[d]) for d in days)
    return [
        f"{int(t[3:])} {int(t[:2])} * * {dow} cd && PYTHONPATH={shlex.quote(str(files.SHIPPED.parent))} "
        f"{shlex.quote(python)} -m agentic_job_scout run >> {shlex.quote(str(LOGS / 'pipeline.log'))} 2>&1"
        for t in cfg["run_times"]
    ]


def systemctl(*args: str) -> None:
    subprocess.run(["systemctl", "--user", *args], check=False)


# Unit files earlier versions wrote, so updating from one isn't taken for a hand edit.
PREVIOUS: dict[str, tuple[str, ...]] = {
    "agentic-job-scout-failed.service": (
        '[Unit]\nDescription=Tell me when the job search pipeline fails\n\n[Service]\nType=oneshot\nExecStart=/usr/bin/notify-send -u critical -a "Job search" "Job search failed" "The daily run stopped with an error. See ~/Projects/agentic-job-scout/runs/pipeline.log"\n',
    ),
    "agentic-job-scout.service": (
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


def generated(name: str) -> set[str]:
    """What this script writes for a unit with any Python it might pick, so its own files aren't taken for edits."""
    pythons = {sys.executable, "/usr/bin/python3", str(ROOT / ".venv" / "bin" / "python")}
    templates = {(UNITS / name).read_text(), *PREVIOUS.get(name, ())}
    return {render_unit(t, ROOT, p) for t in templates for p in pythons}


def install(cfg: Config, python: str) -> None:
    """Write the units, retire the old discovery timer, and turn the timer on."""
    USER_UNITS.mkdir(parents=True, exist_ok=True)
    files.make_dir(LOGS)  # systemd appends to the log but won't create its folder
    old = [n for n in RETIRED if (USER_UNITS / n).exists() or (USER_UNITS / n).is_symlink()]
    if old:
        systemctl("disable", "--now", RETIRED[0])
        for n in old:
            (USER_UNITS / n).unlink(missing_ok=True)
            ui.ok(f"Removed {n}", "discovery now runs at the start of each run")
        systemctl("reset-failed", RETIRED[0])  # or systemd keeps listing the removed timer
    for name in SERVICES:
        target = USER_UNITS / name
        new = render_unit((UNITS / name).read_text(), ROOT, python)
        if target.is_symlink():
            target.unlink(missing_ok=True)  # older installs linked into the repo; a real file can't change under it
        elif target.exists() and target.read_text() not in generated(name):
            # Edited by hand: keep it under a dated name, so a later run can't overwrite the backup.
            kept = target.with_name(f"{target.name}.{datetime.now():%Y-%m-%d-%H%M%S}.bak")
            shutil.copy(target, kept)
            ui.warn(f"Kept your edited copy as {kept.name}", "copy back any lines you added")
        target.write_text(new)
        ui.ok(f"Wrote {ui.short(target)}")
    timer = USER_UNITS / TIMER
    if timer.is_symlink():
        timer.unlink(missing_ok=True)
    timer.write_text(timer_text(cfg))
    ui.ok(f"Wrote {ui.short(timer)}")
    systemctl("daemon-reload")
    systemctl("enable", "--now", TIMER)
    systemctl("restart", TIMER)  # so a changed schedule takes effect now


def off() -> None:
    systemctl("disable", "--now", TIMER)
    ui.ok("Scheduled runs are off", "./scout schedule turns them back on")


def python_for(cfg: Config) -> str:
    """The Python for scheduled runs: the project's .venv on the API backend, otherwise the one running this.

    Not a fixed /usr/bin/python3: on macOS that's Python 3.9, too old for the pipeline.
    """
    venv = ROOT / ".venv" / "bin" / "python"
    return str(venv) if cfg["claude_backend"] == "api" and venv.exists() else sys.executable


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--show", action="store_true", help="say when it would run, change nothing")
    ap.add_argument("--off", action="store_true", help="stop the scheduled runs")
    args = ap.parse_args()
    cfg = config()
    if args.off:
        off()
        return
    print(f"Runs {ui.paint(describe(cfg), ui.BOLD)}.")
    if args.show:
        return
    python = python_for(cfg)
    if not shutil.which("systemctl"):
        ui.say("No systemd here. Add these lines with crontab -e instead:")
        for line in cron_line(cfg, python):
            print(f"  {line}")
        sys.exit(0)
    install(cfg, python)
    if when := next_run():
        ui.ok(f"Next run: {when}", "up to 10 minutes after the time set, so runs don't all start at once")


def next_run() -> str:
    """When the timer fires next, as a person would say it, from systemd; empty if it won't say.

    Read with systemctl show, not printed with list-timers: that table ends with a hint to pass
    --all, which is systemctl's option, not this command's.
    """
    r = subprocess.run(
        ["systemctl", "--user", "show", TIMER, "-p", "NextElapseUSecRealtime", "--value"],
        capture_output=True,
        text=True,
        check=False,
    )
    raw = r.stdout.strip()  # such as "Sun 2026-12-20 07:03:34 GMT"
    try:
        at = datetime.strptime(" ".join(raw.split()[:3]), "%a %Y-%m-%d %H:%M:%S")
    except ValueError:
        return raw
    return f"{at:%A} {at.day} {at:%B} at {at:%H:%M}"


if __name__ == "__main__":
    main()
