"""Tests for schedule.py: the daily timer and the board watcher."""

from __future__ import annotations

import contextlib
import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import common, schedule

from .support import CFG


class WithoutSystemd(unittest.TestCase):
    """On a machine without systemd, schedule says what to do with cron instead of crashing."""

    def run_schedule(self, *args: str) -> str:
        out = io.StringIO()
        gone = FileNotFoundError(2, "No such file or directory", "systemctl")
        with (
            mock.patch.object(sys, "argv", ["schedule", *args]),
            mock.patch.object(schedule, "config", return_value=CFG),
            mock.patch("shutil.which", return_value=None),
            mock.patch("subprocess.run", side_effect=gone),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
            contextlib.suppress(SystemExit),  # scheduling stops with exit code 0 once it has printed the cron lines
        ):
            schedule.main()
        return " ".join(out.getvalue().split())  # as one line, however the terminal wraps it

    def test_turning_it_off_says_to_remove_the_cron_lines(self) -> None:
        self.assertIn("crontab -e", self.run_schedule("--off"))

    def test_scheduling_it_prints_lines_for_crontab_and_changes_nothing(self) -> None:
        out = self.run_schedule()
        self.assertIn("crontab -e", out)
        self.assertIn("rolecrawl run", out)  # the line itself, to paste

    def test_showing_it_says_it_is_not_scheduled(self) -> None:
        self.assertIn("Not scheduled", self.run_schedule("--show"))


class KeyFileInTheUnits(unittest.TestCase):
    """The units load the same key file every command reads, wherever it is (decision 0012, section 4)."""

    def test_the_units_load_the_key_file_from_your_own_folder(self) -> None:
        moved = Path.home() / "elsewhere" / "rolecrawl"
        with mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(moved)}):
            for name in ("rolecrawl.service", "rolecrawl-watch.service"):
                shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
                self.assertIn(f"EnvironmentFile=-{schedule.DEFAULT_ENV}\n", shipped)
                out = schedule.render_unit(shipped, common.ROOT, "python3")
                self.assertIn("EnvironmentFile=-%h/elsewhere/rolecrawl/env\n", out)
                self.assertNotIn(schedule.DEFAULT_ENV, out)

    def test_a_unit_written_with_the_old_fixed_key_file_is_not_taken_for_an_edit(self) -> None:
        name = "rolecrawl.service"
        shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
        before = schedule.render_unit(shipped, common.ROOT, sys.executable, env=Path.home() / ".config/rolecrawl/env")
        self.assertIn(f"EnvironmentFile=-{schedule.DEFAULT_ENV}", before)
        with mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(Path.home() / "elsewhere")}):
            self.assertIn(before, schedule.generated(name))
