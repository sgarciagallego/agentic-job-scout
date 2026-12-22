"""Tests for systems.py: each row of the table of differences between systems says what the code does.

Every row has a check here, found by its key. A check runs the code with each system faked on Linux and
describes what it saw in the row's words, so a row that no longer matches the code fails, and so does a
row with no check. The reference page is written from the table (tests/test_documentation.py).
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import sys
import tempfile
import tomllib
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from rolecrawl import files, llm, settings, systems, ui

from .support import TEST_CONFIG, FakeClock, on_system

SYSTEMS = {"linux": "linux", "macos": "darwin", "windows": "win32"}
ROOT = Path(__file__).resolve().parent.parent
# What pyproject.toml's classifier for each system will be, once pull request P adds it (decision 0012).
CLASSIFIERS = {
    "linux": "Operating System :: POSIX :: Linux",
    "macos": "Operating System :: MacOS",
    "windows": "Operating System :: Microsoft :: Windows",
}

Check = Callable[[str], str]  # sys.platform's value, then the row's cell for what the code does there


def supported(platform: str) -> str:
    """Yes once pyproject.toml names the system in a classifier, which pull request P adds."""
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    system = next(k for k, v in SYSTEMS.items() if v == platform)
    return "Yes" if CLASSIFIERS[system] in meta["project"]["classifiers"] else systems.NOT_YET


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


def claude_code(platform: str) -> str:
    """Whether nvm's newest Node folder is searched, and whether an npm install's claude.cmd is refused."""
    with tempfile.TemporaryDirectory() as nvm:
        Path(nvm, "versions", "node", "v22.1.0", "bin").mkdir(parents=True)
        with mock.patch.object(sys, "platform", platform), mock.patch.dict(os.environ, {"NVM_DIR": nvm}):
            from_nvm = bool(llm.node_dirs())
            with mock.patch("rolecrawl.llm.shutil.which", return_value=str(Path(nvm, "claude.cmd"))):
                try:
                    llm.claude_program()
                    refused = False
                except llm.SignInError:
                    refused = True
    return {
        (True, False): "On `PATH`, and in the newest Node that nvm installed",
        (False, True): "`claude.exe` on `PATH`. An npm install's `claude.cmd` stops with how to install `claude.exe`",
    }[from_nvm, refused]


# The runner CI gives each system, by sys.platform's value.
RUNNERS = {"linux": "ubuntu-latest", "darwin": "macos-latest", "win32": "windows-latest"}


def tested(platform: str) -> str:
    """In CI when a job of ci.yml that runs the tests runs on that system's runner. Daily use is Linux's alone."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    runners: set[str] = set()
    for job in re.split(r"\n(?=  [\w-]+:\n)", ci.split("\njobs:\n", 1)[1]):
        if "-m unittest" in job:
            runners |= set(re.findall(r"runs-on: ([\w-]+)", job))
            if listed := re.search(r"^\s+os: \[(.*)\]", job, re.MULTILINE):
                runners |= {name.strip() for name in listed[1].split(",")}
    words = "In CI on every change" if RUNNERS[platform] in runners else "Not tested"
    return f"{words}, and in daily use" if platform == "linux" else words


CHECKS: dict[str, Check] = {
    "supported": supported,
    **{kind: folder(kind) for kind in files.KINDS},
    "tracker_folder": tracker_folder,
    "other_users_home": other_users_home,
    "key_file": key_file,
    "held_file": held_file,
    "long_paths": long_paths,
    "tested": tested,
    "claude_code": claude_code,
    "colour": colour,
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

    def test_until_macos_and_windows_are_supported_the_reference_says_so(self) -> None:
        reference = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
        row = next(r for r in systems.DIFFERENCES if r.key == "supported")
        if systems.NOT_YET in (row.macos, row.windows):
            self.assertIn("macOS and Windows are not supported yet", reference)

    def test_the_folders_table_in_where_your_files_live_matches_the_table_of_differences(self) -> None:
        reference = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
        lines = reference.split("## Where your files live", 1)[1].split("\n## ", 1)[0].splitlines()
        for row in (r for r in systems.DIFFERENCES if r.key in files.KINDS):
            with self.subTest(row.key):
                self.assertEqual(row.macos, row.linux, "that table has one column for Linux and macOS")
                self.assertTrue(any(line.startswith(f"| {row.linux} | {row.windows} |") for line in lines), row)
