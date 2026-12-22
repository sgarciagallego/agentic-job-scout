"""Tests for systems.py: each row of the table of differences between systems says what the code does.

Every row has a check here, found by its key. A check runs the code with each system faked on Linux and
describes what it saw in the row's words, so a row that no longer matches the code fails, and so does a
row with no check. The reference page is written from the table (tests/test_documentation.py).
"""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import tomllib
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from rolecrawl import files, notify, settings, systems, ui, watch

from .support import CFG, TEST_CONFIG, FakeClock, on_system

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
                path = str(files.app_dir(kind))
            if platform == "win32":
                for name, value in given.items():
                    path = path.replace(value, f"%{name}%")
                return f"`{path.replace('/', chr(92))}{chr(92)}`"
            return f"`{path.replace(str(Path.home()), '~', 1)}/`"

    return where


def tracker_folder(platform: str) -> str:
    with mock.patch.object(sys, "platform", platform):
        roles = settings.load(files.read_toml(TEST_CONFIG) | {"tracker_folder": "Jobs\\Tracker"})["roles_folder"]
    return {"Jobs/Tracker/Roles": "Between folders, as `/` is", "Jobs\\Tracker/Roles": "Part of a folder's name"}[roles]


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
    if [c.args[2] for c in alert.call_args_list] == [watch.held_for_good("Acme")]:
        return "One alert naming the folder, and it is still tried at every look"
    if titles[:1] == ["rolecrawl: a card is being skipped"] and "rolecrawl: a card cannot be archived" not in titles:
        return "Never: a refused move is reported as an error at once"
    return f"alerts: {titles}"


CHECKS: dict[str, Check] = {
    "supported": supported,
    **{kind: folder(kind) for kind in files.KINDS},
    "tracker_folder": tracker_folder,
    "key_file": key_file,
    "held_file": held_file,
    "long_paths": long_paths,
    "colour": colour,
    "held_for_good": held_for_good,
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
