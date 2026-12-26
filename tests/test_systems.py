"""Tests for systems.py: each row of the table of differences between systems says what the code does.

Every row has a check here, found by its key. A check runs the code with each system faked on Linux and
describes what it saw in the row's words, so a row that no longer matches the code fails, and so does a
row with no check. The reference page is written from the table (tests/test_documentation.py).
"""

from __future__ import annotations

import contextlib
import io
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import ai, ai_program, files, notify, render, schedule, settings, systems, ui, watch

from .support import CFG, TEST_CONFIG, FakeClock, SystemTools, on_system, scheduling_on, section

SYSTEMS = {"linux": "linux", "macos": "darwin", "windows": "win32"}
ROOT = Path(__file__).resolve().parent.parent
# pyproject.toml's classifier for each system (decision 0012).
CLASSIFIERS = {
    "linux": "Operating System :: POSIX :: Linux",
    "macos": "Operating System :: MacOS",
    "windows": "Operating System :: Microsoft :: Windows",
}

Check = Callable[[str], str]  # sys.platform's value, then the row's cell for what the code does there


def supported(platform: str) -> str:
    """Yes when pyproject.toml names the system in a classifier. On Windows only to run it, while the commit hooks
    call `python3`, which the python.org installer for Windows leaves out, and the Stop hook is bash (0012, 12)."""
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    system = next(k for k, v in SYSTEMS.items() if v == platform)
    if CLASSIFIERS[system] not in meta["project"]["classifiers"]:
        return "No"
    hooks = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    posix_tooling = "entry: python3 " in hooks and (ROOT / ".claude" / "hooks" / "check-before-stop.sh").is_file()
    return systems.RUN_ONLY if platform == "win32" and posix_tooling else "Yes"


def install(platform: str) -> str:
    """How you get it: uv and pipx install the `rolecrawl` command pyproject.toml declares, as `rolecrawl.exe` on Windows,
    and a clone runs from its launcher. How a clone's command is typed is the `command` row's (decision 0012)."""
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert meta["project"]["scripts"]["rolecrawl"] == "rolecrawl.cli:main", (
        "uv and pipx would give no rolecrawl command"
    )
    assert (ROOT / "rolecrawl").is_file(), "a clone has no launcher"
    both = "`uv tool install rolecrawl` or `pipx install rolecrawl`"
    if platform == "win32":
        return f"{both}, which give `rolecrawl.exe`; or a clone of the repository"
    return f"{both}, or a clone of the repository"


def folder(kind: str) -> Check:
    """The folder app_dir gives for `kind`, written as the table writes it: ~ for home, %APPDATA% and so on."""

    def where(platform: str) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            given = {"APPDATA": str(Path(tmp) / "Roaming"), "LOCALAPPDATA": str(Path(tmp) / "Local")}
            with on_system(platform, **given):
                found = files.app_dir(kind)
            if platform == "win32":
                path = str(found)
                for name, value in given.items():
                    path = path.replace(value, f"%{name}%")
                return f"`{path.replace('/', chr(92))}{chr(92)}`"
            return f"`~/{found.relative_to(Path.home()).as_posix()}/`"  # as / on whichever system runs this

    return where


def command(platform: str) -> str:
    """What every message names as the command, from this clone, as its launcher was started."""
    env = {k: v for k, v in os.environ.items() if k != "ROLECRAWL_PROGRAM"}  # worked out afresh here
    with (
        mock.patch.object(sys, "platform", platform),
        mock.patch.dict(os.environ, env, clear=True),
        mock.patch.object(sys, "argv", [str(files.ROOT / "rolecrawl")]),
    ):
        typed = files.program()
    return {"./rolecrawl": "`./rolecrawl <command>`"}.get(
        typed, f"`{typed} <command>`, since Windows runs no shebang line"
    )


def tracker_folder(platform: str) -> str:
    with mock.patch.object(sys, "platform", platform):
        roles = settings.load(files.read_toml(TEST_CONFIG) | {"tracker_folder": "Jobs\\Tracker"})["roles_folder"]
    return {"Jobs/Tracker/Roles": "Between folders, as `/` is", "Jobs\\Tracker/Roles": "Part of a folder's name"}[roles]


def other_users_home(platform: str) -> str:
    with mock.patch.object(sys, "platform", platform):
        refused = settings.csv_file_problems("~root/roles.csv")
    return "Refused, since Windows only guesses where it is" if refused else "That user's folder"


def key_file(platform: str) -> str:
    with tempfile.TemporaryDirectory() as tmp, mock.patch.object(sys, "platform", platform):
        env = Path(tmp) / "env"
        files.write_text(env, "ANTHROPIC_API_KEY=x\n")
        env.chmod(0o644)
        with mock.patch.object(files, "_warned_shared", set()):
            return "Yes" if files.shared_warning(env) else "No: Windows keeps no such permission"


def held_file(platform: str) -> str:
    clock = FakeClock()
    refuse = mock.Mock(side_effect=PermissionError(13, "The process cannot access the file"))
    with (
        mock.patch.object(sys, "platform", platform),
        mock.patch.object(files, "time", clock),
        mock.patch.object(Path, "replace", refuse),
        contextlib.suppress(PermissionError),  # refused every time, so raised in the end on every system
    ):
        files.replace(Path("a"), Path("b"))
    return "Done at once" if clock.now == 0 else f"Tried again for up to {clock.now:g} seconds"


def long_paths(platform: str) -> str:
    registry = mock.MagicMock()  # winreg, with LongPathsEnabled 0 and then 1
    found = []
    for enabled in (0, 1):
        registry.QueryValueEx.return_value = (enabled, 4)
        with mock.patch.object(sys, "platform", platform), mock.patch.dict(sys.modules, {"winreg": registry}):
            found.append(files.too_long(Path("/" + "a" * (files.MAX_PATH - 1))))
    stop, on = found
    if stop and not on:
        return "Stops the command, unless long paths are on"
    return "Written" if not stop else "Stops the command"


def colour(platform: str) -> str:
    terminal = mock.Mock(spec=io.TextIOWrapper)
    terminal.isatty.return_value = True
    terminal.fileno.return_value = 1
    env = {k: v for k, v in os.environ.items() if k not in ("FORCE_COLOR", "NO_COLOR", "TERM")}
    seen = []
    for takes in (True, False):
        with (
            mock.patch.object(sys, "platform", platform),
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.dict(ui._CONSOLES, clear=True),
            mock.patch.object(ui, "_virtual_terminal", return_value=takes),
        ):
            seen.append(ui.styled(terminal))
    return {(True, True): "At a terminal", (True, False): "At a console that takes escape codes"}[seen[0], seen[1]]


def held_for_good(platform: str) -> str:
    """A role in Not applying whose folder every rename refuses, looked at once, then once more after HELD_LIMIT."""
    clock = [0.0]
    with (
        tempfile.TemporaryDirectory() as tmp,
        mock.patch.object(sys, "platform", platform),
        mock.patch.object(files, "time", FakeClock()),
        mock.patch.object(Path, "replace", side_effect=PermissionError(13, "The process cannot access the file")),
        mock.patch.object(notify, "send") as alert,
        mock.patch.object(watch.log, "exception"),
        mock.patch.object(watch.log, "warning"),
        mock.patch.object(watch.log, "error"),
    ):
        index = Path(tmp) / "Roles" / "Acme" / "Index.md"
        index.parent.mkdir(parents=True)
        files.write_text(index, '---\nstatus: "Not applying"\n---\n')
        os.utime(index, (0, 0))
        w = watch.Watcher(CFG | {"roles_dir": Path(tmp) / "Roles"})
        w.clock = lambda: clock[0]
        for _ in range(2):
            w.look()
            clock[0] += watch.HELD_LIMIT
        w.pool.shutdown()
    titles = [c.args[1] for c in alert.call_args_list]
    if [c.args[2] for c in alert.call_args_list] == [watch.held_for_good("Acme").short]:
        return "One alert naming the folder, and it is still tried at every look"
    if titles[:1] == ["rolecrawl: a card is being skipped"] and "rolecrawl: a card cannot be archived" not in titles:
        return "Never: a refused move is reported as an error at once"
    return f"alerts: {titles}"


def cloud_notes(platform: str) -> str:
    both = mock.Mock(st_flags=files.DATALESS, st_file_attributes=files.RECALL_ON_DATA_ACCESS | files.OFFLINE)
    with mock.patch.object(sys, "platform", platform):
        return "Left unread by the watcher until it is downloaded" if files.placeholder(both) else "Read as any note"


def desktop_alerts(platform: str) -> str:
    env = {k: v for k, v in os.environ.items() if k != "ROLECRAWL_NO_ALERTS"}  # the tests mute alerts: faked here
    with (
        mock.patch.object(sys, "platform", platform),
        mock.patch.dict(os.environ, env, clear=True),
        mock.patch.object(notify, "_said", set()),
        mock.patch("shutil.which", side_effect=lambda name: f"/usr/bin/{name}"),
        mock.patch("subprocess.run") as shown,
    ):
        notify.desktop("rolecrawl: a draft failed", "Acme")
    if not shown.called:
        return "None: alerts go to `notify_url`"
    program = Path(shown.call_args.args[0][0]).name
    mark = "with rolecrawl's mark" if notify.ICON in shown.call_args.args[0] else "without the mark"
    where = {"notify-send": "`notify-send`, where it is installed", "osascript": "`osascript`"}[program]
    return f"Through {where}, {mark}"


def scheduled(platform: str, systemctl: bool) -> tuple[str, Any]:
    """What `schedule` sets up on `platform`, with every program faked: its kind, and what it wrote."""
    with (
        tempfile.TemporaryDirectory() as tmp,
        scheduling_on(platform, SystemTools({"launchctl print": 113}), Path(tmp), systemctl=systemctl),
        contextlib.redirect_stdout(io.StringIO()),
        contextlib.redirect_stderr(io.StringIO()),
    ):
        root = Path(tmp)
        if not schedule.can_install():
            return "cron", schedule.cron_line(CFG, "python3")
        python = root / "Python" / "python.exe"  # with pythonw.exe beside it, as the task needs
        python.parent.mkdir()
        for name in ("python.exe", "pythonw.exe"):
            (python.parent / name).write_bytes(b"")
        with (
            mock.patch.object(tempfile, "TemporaryDirectory", return_value=contextlib.nullcontext(tmp)),
            mock.patch.object(schedule, "python_for", return_value=str(python)),
        ):
            schedule.install_for_system(CFG)
        if (root / "units" / schedule.TIMER).exists():
            return "systemd", {p.name: p.read_text(encoding="utf-8") for p in (root / "units").iterdir()}
        if (root / "rolecrawl-watch.xml").exists():
            xml = (root / "rolecrawl-watch.xml").read_bytes().decode("utf-16").split("?>", 1)[1]
            return "task", ET.fromstring(xml)  # noqa: S314 - XML schedule.py wrote here, not from outside
        return "launchd", plistlib.loads((root / "LaunchAgents" / "rolecrawl.watch.plist").read_bytes())


def kinds(platform: str) -> list[tuple[str, Any]]:
    """What `schedule` sets up with systemd and without, on Linux; elsewhere systemd is never there."""
    return (
        [scheduled(platform, True), scheduled(platform, False)] if platform == "linux" else [scheduled(platform, False)]
    )


def schedule_row(platform: str) -> str:
    words = {
        "systemd": "A systemd timer for the runs and a service for the watcher",
        "launchd": "A LaunchAgent that starts the watcher at login, and the watcher starts the runs",
        "cron": "Lines for `crontab -e`",
        "task": "A Task Scheduler task that starts the watcher at logon, and the watcher starts the runs",
    }
    said = [words[kind] for kind, _ in kinds(platform)]
    return said[0] if len(said) == 1 else f"{said[0]}, or {said[1][0].lower()}{said[1][1:]} without systemd"


def logged_out(platform: str) -> str:
    """Whether what `schedule` sets up runs with nobody logged in: systemd's user manager does only with lingering,
    cron always, a LaunchAgent never, and a task with InteractiveToken only in that user's session."""
    said = []
    for kind, wrote in kinds(platform):
        if kind == "systemd":
            assert "WantedBy=default.target" in wrote[schedule.WATCHER], "a user service, started with your session"
            said.append("With `loginctl enable-linger`, run once")
        elif kind == "cron":
            said.append("yes")
        elif kind == "launchd":
            assert "UserName" not in wrote, "a LaunchAgent of your own, not a daemon"
            said.append("No: a LaunchAgent runs only while you are logged in")
        else:
            logon = next(e.text for e in wrote.iter() if e.tag.endswith("LogonType"))
            assert logon == "InteractiveToken", logon
            said.append("No: the task runs only in your own session, while you are logged on")
    return "; with cron, ".join(said)


def caught_up_the_same_day_only() -> bool:
    """Whether Watcher.due runs a slot missed earlier today, and leaves one missed yesterday."""
    w = watch.Watcher(CFG | {"run_days": "daily", "run_times": ["07:00"], "draft_workers": 1})
    w.pool.shutdown()
    w.add_pool.shutdown()
    with mock.patch.object(watch, "load_state", return_value={"last_run": "2026-12-20 07:00"}):
        today = w.due(datetime(2026, 12, 21, 15, 0)) == "2026-12-21 07:00"
        yesterday = w.due(datetime(2026, 12, 22, 6, 0)) is None  # the 21st's slot, missed, is not run on the 22nd
    return today and yesterday


def missed_run(platform: str) -> str:
    said = [missed_run_with(kind, made) for kind, made in kinds(platform)]
    if len(said) == 1:
        return said[0]
    return f"{said[0]}; skipped with cron" if said[1].startswith("Skipped") else "Not known"


def missed_run_with(kind: str, made: Any) -> str:
    if kind == "systemd" and "Persistent=true" in made[schedule.TIMER]:
        return "Run at the next start or login"
    if kind == "launchd" and "--runs" in made["ProgramArguments"] and caught_up_the_same_day_only():
        return "Run on waking or at the next login, the same day only"
    if kind == "task" and task_runs(made, "-m rolecrawl watch --runs") and caught_up_the_same_day_only():
        return "Run on waking or at the next logon, the same day only"
    return "Skipped: cron catches up nothing" if kind == "cron" else "Not known"


def watcher_restart(platform: str) -> str:
    said = [watcher_restart_with(kind, made) for kind, made in kinds(platform)]
    if len(said) == 1:
        return said[0]
    return f"{said[0]}; with cron, left stopped" if said[1].startswith("Left stopped") else "Not known"


def watcher_restart_with(kind: str, made: Any) -> str:
    if kind == "systemd":
        unit = made[schedule.WATCHER]
        if "Restart=on-failure" in unit and "RestartSec=30" in unit:
            return "Started again after 30 seconds, if it stopped with an error"
    if kind == "launchd" and made["KeepAlive"] is True:
        return f"Started again after {made['ThrottleInterval']} seconds, however it stopped"
    if kind == "task":
        ns = {"t": schedule.TASK_XMLNS}
        interval = made.findtext("t:Settings/t:RestartOnFailure/t:Interval", namespaces=ns)
        count = made.findtext("t:Settings/t:RestartOnFailure/t:Count", namespaces=ns)
        if interval == "PT1M":
            return f"Started again every minute, up to {count} times, if Task Scheduler counts it as failed"
    return "Left stopped: run `rolecrawl watch` yourself" if kind == "cron" else "Not known"


def task_runs(task: ET.Element, arguments: str) -> bool:
    """Whether the task's one action runs pythonw.exe with `arguments`."""
    ns = {"t": schedule.TASK_XMLNS}
    command = task.findtext("t:Actions/t:Exec/t:Command", namespaces=ns) or ""
    return "pythonw.exe" in command and task.findtext("t:Actions/t:Exec/t:Arguments", namespaces=ns) == arguments


def installed_words(home: Path, installed: list[Path]) -> str | None:
    """How the row words the installers' folders the search tries, or None when there are none."""
    kinds = [next(k for k in ("Edge", "Chromium", "Chrome") if k in p.parts[-3] + p.parts[-4]) for p in installed]
    if list(dict.fromkeys(kinds)) != ["Chrome", "Chromium", "Edge"]:
        return None
    if all(p.is_relative_to(home / "Applications") for p in installed):  # where the tests put /Applications
        return "Chrome, Chromium or Edge in `/Applications`"
    return "Chrome, Chromium or Edge where their installers put them"


def browser(platform: str) -> str:
    """Each place the search looks, in order, each found by making a browser there and nowhere else."""
    from .test_render import searching

    stages = []
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        roots = {name: str(home / f"root-{n}") for n, name in enumerate(render.WINDOWS_ROOTS)}

        def finds(present: Path, **variables: str) -> bool:
            with searching(platform, home, present, **roots, **variables):
                found = Path(render.browser()) == present
            present.unlink()
            return found

        if finds(home / "given", CHROME_PATH=str(home / "given")):
            stages.append("`CHROME_PATH`")
        with (
            searching(platform, home, **roots),
            mock.patch("shutil.which", side_effect={"chromium": "/x"}.get),
            contextlib.suppress(render.RenderError),
        ):
            if render.browser() == "/x":
                stages.append("`PATH`")
        with searching(platform, home, **roots):
            installed, cache = render.installed(), render.playwright_caches()[-1]
            pattern = render.PLAYWRIGHT[systems.system()]
        words = installed_words(home, installed)
        if installed and words and all(finds(p) for p in installed):
            stages.append(words)
        if finds(cache / pattern.replace("*", "1")):
            stages.append("Playwright's copy")
    return ", then ".join(stages)


def pdf_text(platform: str) -> str:
    """pdftotext's text when it is found, and else none, which check answers by reading the HTML."""
    from rolecrawl import pdf_pages, systems

    pdf = str(ROOT / "tests" / "pdfs" / "chromium-twelve-pages.pdf")
    done = subprocess.CompletedProcess([], 0, "text", "")
    with mock.patch.object(sys, "platform", platform), mock.patch("subprocess.run", return_value=done):
        with mock.patch("shutil.which", return_value="/x/pdftotext"):
            given = pdf_pages.pdf(pdf)[1]
        with mock.patch("shutil.which", return_value=None):
            missing = pdf_pages.pdf(pdf)[1]
        hint = systems.hint("poppler")
    if (given, missing) != ("text", None):
        return "something else"
    if "poppler-utils" in hint:
        source = "`poppler-utils`"
    elif "brew install poppler" in hint:
        source = "`brew install poppler`"
    else:
        source = "poppler from conda-forge or Scoop" if "conda-forge" in hint and "scoop" in hint else hint
    return f"`pdftotext` ({source}), else the HTML"


def claude_code(platform: str) -> str:
    """Whether nvm's newest Node folder is searched, and whether an npm install's claude.cmd is refused."""
    with tempfile.TemporaryDirectory() as nvm:
        Path(nvm, "versions", "node", "v22.1.0", "bin").mkdir(parents=True)
        with mock.patch.object(sys, "platform", platform), mock.patch.dict(os.environ, {"NVM_DIR": nvm}):
            from_nvm = bool(ai_program.node_dirs())
            npm = {"claude.cmd": str(Path(nvm, "claude.cmd"))}
            with mock.patch("rolecrawl.files.shutil.which", side_effect=lambda name, **_: npm.get(name)):
                try:
                    ai_program.find(ai.PROVIDERS["claude-code"])
                    refused = False
                except ai.Failed as stop:  # elsewhere nothing is found: a claude.cmd is no program there
                    refused = "claude.cmd" in str(stop)
    return {
        (True, False): "On `PATH`, and in the newest Node that nvm installed",
        (False, True): "`claude.exe` on `PATH`. An npm install's `claude.cmd` stops with how to install `claude.exe`",
    }[from_nvm, refused]


# The runner CI gives each system, by sys.platform's value.
RUNNERS = {"linux": "ubuntu-latest", "darwin": "macos-latest", "win32": "windows-latest"}


def tested(platform: str) -> str:
    """In CI when a job of ci.yml that runs the tests runs on that system's runner. Only Linux is tested by hand too."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    runners: set[str] = set()
    for job in re.split(r"\n(?=  [\w-]+:\n)", ci.split("\njobs:\n", 1)[1]):
        if "run_tests.py" in job:
            runners |= set(re.findall(r"runs-on: ([\w-]+)", job))
            if listed := re.search(r"^\s+os: \[(.*)\]", job, re.MULTILINE):
                runners |= {name.strip() for name in listed[1].split(",")}
    words = "In CI on every change" if RUNNERS[platform] in runners else "Not tested"
    return f"{words}, and by hand" if platform == "linux" else words


CHECKS: dict[str, Check] = {
    "supported": supported,
    "install": install,
    "command": command,
    **{kind: folder(kind) for kind in files.KINDS},
    "tracker_folder": tracker_folder,
    "other_users_home": other_users_home,
    "key_file": key_file,
    "held_file": held_file,
    "long_paths": long_paths,
    "schedule": schedule_row,
    "logged_out": logged_out,
    "missed_run": missed_run,
    "watcher_restart": watcher_restart,
    "tested": tested,
    "claude_code": claude_code,
    "colour": colour,
    "held_for_good": held_for_good,
    "cloud_notes": cloud_notes,
    "desktop_alerts": desktop_alerts,
    "browser": browser,
    "pdf_text": pdf_text,
}


class DifferencesBetweenSystems(unittest.TestCase):
    def test_every_row_says_what_the_code_does_on_each_system(self) -> None:
        for row in systems.DIFFERENCES:
            for column, platform in SYSTEMS.items():
                with self.subTest(row.key, system=column):
                    self.assertEqual(getattr(row, column), CHECKS[row.key](platform))

    def test_every_row_has_a_check_and_every_check_a_row(self) -> None:
        keys = [row.key for row in systems.DIFFERENCES]
        self.assertEqual(len(keys), len(set(keys)), "two rows share a key")
        self.assertEqual(set(keys), set(CHECKS), "give each row a check in CHECKS, by its key")

    def test_the_readme_and_the_reference_name_the_systems_the_supported_row_names(self) -> None:
        row = next(r for r in systems.DIFFERENCES if r.key == "supported")
        named = [
            name
            for name, cell in (("Linux", row.linux), ("macOS", row.macos), ("Windows", row.windows))
            if cell != "No"
        ]
        claim = (
            f"rolecrawl runs on {', '.join(named[:-1])} and {named[-1]}."
            if len(named) > 1
            else f"rolecrawl runs on {named[0]}."
        )
        for page in ("README.md", "docs/files.md"):
            with self.subTest(page):
                text = (ROOT / page).read_text(encoding="utf-8")
                self.assertTrue(claim in text, f"{page} should say: {claim}")
                self.assertNotIn("not supported yet", text)
                if row.windows == systems.RUN_ONLY:
                    self.assertIn("Developing rolecrawl itself needs Linux or macOS", text)

    def test_the_folders_table_in_where_your_files_live_matches_the_table_of_differences(self) -> None:
        page = (ROOT / "docs" / "files.md").read_text(encoding="utf-8")
        lines = section(page, "Where your files live").splitlines()
        for row in (r for r in systems.DIFFERENCES if r.key in files.KINDS):
            with self.subTest(row.key):
                self.assertEqual(row.macos, row.linux, "that table has one column for Linux and macOS")
                self.assertTrue(any(line.startswith(f"| {row.linux} | {row.windows} |") for line in lines), row)
