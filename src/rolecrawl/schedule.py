#!/usr/bin/env python3
"""Run the pipeline on a schedule.

Reads `run_days` and `run_times` from config.toml and installs a systemd user timer that
starts ./rolecrawl run at those times. Each run looks for new companies first when discovery is
due (`discover_every_days`), then collects and reviews straight after, so there's one
timer, not two.

  ./rolecrawl schedule          install or update the timer to match config.toml
  ./rolecrawl schedule --show   say when it would run, and change nothing
  ./rolecrawl schedule --off    stop the scheduled runs

Change run_days or run_times in config.toml, then run ./rolecrawl schedule again. Without systemd
(macOS, or Linux without it) it prints a crontab line to add with `crontab -e` instead.
"""

from __future__ import annotations

import shlex
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import files, names, ui
from .common import LOGS, ROOT, Config, config

UNITS = files.SHIPPED / "systemd"
USER_UNITS = Path.home() / ".config" / "systemd" / "user"
TIMER = "rolecrawl.timer"
WATCHER = "rolecrawl-watch.service"  # acts when you move a card; runs all the time, where the timer runs once a day
SERVICES = ("rolecrawl.service", "rolecrawl-failed.service", WATCHER)
# Units earlier versions installed, removed when these go in, and why.
RETIRED = {
    "agentic-job-scout-discover.timer": "discovery now runs at the start of each run",
    "agentic-job-scout-discover.service": "discovery now runs at the start of each run",
    "agentic-job-scout.timer": f"the project is called rolecrawl now: {TIMER} replaces it",
    "agentic-job-scout.service": "the project is called rolecrawl now: rolecrawl.service replaces it",
    "agentic-job-scout-failed.service": "the project is called rolecrawl now: rolecrawl-failed.service replaces it",
}
DEFAULT_REPO = "%h/Projects/rolecrawl"  # the clone the unit files are written for
DEFAULT_CODE = f"{DEFAULT_REPO}/src"  # and the folder holding the package in it
DEFAULT_LOGS = "%h/.local/state/rolecrawl/logs"  # and where they log, XDG_STATE_HOME's default
DEFAULT_ENV = "%h/.config/rolecrawl/env"  # and the key file they load, in XDG_CONFIG_HOME's default
# The same three in the unit files from before the rename, and where those logged.
OLD_REPO = "%h/Projects/agentic-job-scout"
OLD_CODE = f"{OLD_REPO}/src"
OLD_LOGS_DEFAULT = "%h/.local/state/agentic-job-scout/logs"
OLD_CLONE = Path.home() / "Projects" / files.OLD_APP  # where OLD_REPO points
OLD_LOGS = files.xdg("XDG_STATE_HOME", "~/.local/state") / files.OLD_APP / "logs"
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


def render_unit(
    text: str, repo: Path, python: str, logs: Path = LOGS, code: Path = files.SHIPPED.parent, env: Path | None = None
) -> str:
    """A unit file pointed at this copy of the code, the right Python, your log folder and your key file.

    `code` is the folder holding the package; `repo` only matters to unit files from older
    versions, which ran the ./scout launcher in a clone. `env` is the key file, files.env_file() unless
    given, so the unit loads the same file every command reads, wherever ROLECRAWL_HOME puts it.
    """
    home, env = str(Path.home()), env or files.env_file()

    def short(path: Path) -> str:
        return str(path).replace(home, "%h", 1) if str(path).startswith(home + "/") else str(path)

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
    return [
        f"{int(t[3:])} {int(t[:2])} * * {dow} cd && PYTHONPATH={shlex.quote(str(files.SHIPPED.parent))} "
        f"{shlex.quote(python)} -m rolecrawl run >> {shlex.quote(str(LOGS / 'pipeline.log'))} 2>&1"
        for t in cfg["run_times"]
    ]


def systemctl(*args: str, quiet: bool = False) -> bool:
    """Whether systemctl --user did it. Its own messages ("Created symlink ...") stay out of the
    output; a failure is shown as a warning unless `quiet`, for a step that may fail harmlessly."""
    r = subprocess.run(
        ["systemctl", "--user", *args], capture_output=True, text=True, check=False, encoding="utf-8", errors="replace"
    )
    if r.returncode and not quiet:
        ui.warn(f"systemctl {' '.join(args)} failed", r.stderr.strip()[-200:])
    return r.returncode == 0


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

# Unit files earlier versions wrote, so updating from one isn't taken for a hand edit.
PREVIOUS: dict[str, tuple[str, ...]] = {
    "rolecrawl-failed.service": (
        '[Unit]\nDescription=Tell me when the job search pipeline fails\n\n[Service]\nType=oneshot\nExecStart=/usr/bin/notify-send -u critical -a "Job search" "Job search failed" "The daily run stopped with an error. See ~/.local/state/rolecrawl/logs/pipeline.log"\n',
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
    templates = {*([shipped.read_text(encoding="utf-8")] if shipped.exists() else []), *PREVIOUS.get(name, ())}
    # This clone, and where it was before the rename: a unit written there is still one of ours.
    clones = {(ROOT, files.SHIPPED.parent), (OLD_CLONE, OLD_CLONE / "src")}
    # The key file as it is now, and the fixed one units named before they followed ROLECRAWL_HOME.
    envs = {files.env_file(), Path.home() / ".config" / files.APP / "env"}
    return {
        render_unit(t, repo, p, logs, code, env)
        for t in templates
        for p in pythons
        for repo, code in clones
        for env in envs
    }


def retired() -> list[str]:
    """The units from earlier versions still installed."""
    return [n for n in RETIRED if (USER_UNITS / n).exists() or (USER_UNITS / n).is_symlink()]


def is_on(timer: str = TIMER) -> bool:
    """Whether a timer is switched on."""
    return systemctl("is-enabled", timer, quiet=True)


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


def install(cfg: Config, python: str) -> None:
    """Write the units, retire the ones from earlier versions, and turn the timer on."""
    USER_UNITS.mkdir(parents=True, exist_ok=True)
    files.make_dir(LOGS)  # systemd appends to the log but won't create its folder
    retire()
    for name in SERVICES:
        target = USER_UNITS / name
        new = render_unit((UNITS / name).read_text(encoding="utf-8"), ROOT, python)
        if target.is_symlink():
            target.unlink(missing_ok=True)  # older installs linked into the repo; a real file can't change under it
        elif target.exists() and target.read_text(encoding="utf-8") not in generated(name):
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
    systemctl("daemon-reload")
    systemctl("enable", "--now", TIMER)
    systemctl("restart", TIMER)  # so a changed schedule takes effect now
    systemctl("enable", WATCHER)
    systemctl("restart", WATCHER)  # started, or started again on the code and settings as they are now
    ui.ok(
        "The board is being watched",
        f"cards you add to {names.TO_ADD} or move to {names.TO_DRAFT} or {names.NOT_APPLYING} are acted on; journalctl --user -u {WATCHER} shows what it did",
    )


def off() -> None:
    systemctl("disable", "--now", TIMER)
    systemctl("disable", "--now", WATCHER, quiet=True)  # not there on an install from before the watcher
    ui.ok("Scheduled runs and the board watcher are off", f"{files.program()} schedule turns them back on")


def python_for(cfg: Config) -> str:
    """The Python for scheduled runs: the project's .venv on the API backend, otherwise the one running this.

    Not a fixed /usr/bin/python3: on macOS that's Python 3.9, too old for the pipeline.
    """
    venv = ROOT / ".venv" / "bin" / "python"
    return str(venv) if cfg["claude_backend"] == "api" and venv.exists() else sys.executable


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
    if args.off:
        if not shutil.which("systemctl"):  # no timer here to turn off: a cron line is yours to remove
            ui.say(
                "No systemd here, so there's no timer to turn off. Remove rolecrawl's lines with crontab -e instead."
            )
            return
        off()
        return
    if args.show:
        with ui.result():  # what was asked for: stdout
            if shutil.which("systemctl") and is_on():
                ui.say(f"Runs {ui.paint(describe(cfg), ui.BOLD)}.")
                if when := next_run():
                    ui.ok(f"Next run: {when}")
                if systemctl("is-active", WATCHER, quiet=True):
                    ui.ok("The board is being watched")
                else:
                    ui.warn("Nothing is watching the board", f"{files.program()} schedule starts the watcher")
            else:
                when = describe(cfg).split(";")[0]
                ui.say(
                    f"Not scheduled. {files.program()} schedule would run it {when}, and watch the board for cards you move."
                )
        return
    ui.say(f"Runs {ui.paint(describe(cfg), ui.BOLD)}.")
    python = python_for(cfg)
    if not shutil.which("systemctl"):
        ui.say("No systemd here. Add these lines with crontab -e instead:")
        for line in cron_line(cfg, python):
            ui.out(f"  {line}")  # lines to copy: stdout, on their own
        sys.exit(0)
    install(cfg, python)
    if when := next_run():
        ui.ok(
            f"Next run: {when}",
            "up to 10 minutes after the time set, so runs are spread out rather than all starting at once",
        )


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
        encoding="utf-8",
        errors="replace",
    )
    raw = r.stdout.strip()  # such as "Sun 2026-12-20 07:03:34 GMT"
    try:
        at = datetime.strptime(" ".join(raw.split()[:3]), "%a %Y-%m-%d %H:%M:%S")
    except ValueError:
        return raw
    return f"{at:%A} {at.day} {at:%B} at {at:%H:%M}"


if __name__ == "__main__":
    main()
