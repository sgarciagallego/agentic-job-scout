"""Tests for settings_file.py: a command with no settings, and one whose settings change while it works."""

from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import (
    add,
    draft,
    files,
    research,
    run,
    settings_file,
    ui,
)


class NoSettings(unittest.TestCase):
    def test_a_missing_settings_file_says_how_to_make_one_and_what_to_do_with_a_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gone = Path(tmp) / "config.toml"
            with (
                mock.patch.object(settings_file, "config_path", return_value=gone),
                self.assertRaises(SystemExit) as stop,
            ):
                settings_file.config()
        self.assertEqual(
            str(stop.exception.code),
            f"There are no settings at {ui.short(gone)}. Run {files.program()} init to make them. If you had settings "
            "before, put your backup of them there instead: your roles and history are kept.",
        )

    def test_settings_still_in_the_config_json_of_an_older_version_are_named_with_what_moves_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            new, old = Path(tmp) / "config.toml", Path(tmp) / "config.json"
            files.write_text(old, "{}")
            with (
                mock.patch.object(settings_file, "config_path", return_value=new),
                mock.patch.object(settings_file, "LEGACY_CONFIG", old),
                self.assertRaises(SystemExit) as stop,
            ):
                settings_file.config()
        self.assertEqual(
            str(stop.exception.code),
            f"Your settings are still in {ui.short(old)}: run {files.program()} init to move them to {ui.short(new)}",
        )


class OneSetOfSettings(unittest.TestCase):
    """A command that takes minutes, with config.toml changed while it works."""

    def setUp(self) -> None:
        self.shipped = settings_file.config_path().read_text(encoding="utf-8")  # the tests' own
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / "config.toml"
        self.enterContext(mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(self.file)}))
        self.addCleanup(settings_file.keep_settings, None)
        self.read: list[tuple[str, int]] = []
        self.change("model-1", "60")

    def change(self, model: str, calls: str) -> None:
        kept = [x for x in self.shipped.splitlines() if not x.startswith(("draft_model", "max_calls_per_day"))]
        said = [f'draft_model = "{model}"', f"max_calls_per_day = {calls}"]
        files.write_text(self.file, "\n".join(said + kept) + "\n")

    def look(self) -> None:
        cfg = settings_file.config()
        self.read.append((cfg["draft_model"], cfg["max_calls_per_day"]))

    def work(self, *_args: object, **_more: object) -> None:
        self.look()
        self.change("model-2", "5")
        self.look()
        files.write_text(self.file, "draft_mod")  # half saved
        self.look()
        self.change("model-3", "7")
        self.look()

    def test_a_command_ends_with_the_settings_it_began_with_and_the_limits_there_are_now(self) -> None:
        settings_file.keeps_settings(self.work)()
        self.assertEqual(self.read, [("model-1", 60), ("model-1", 5), ("model-1", 60), ("model-1", 7)])
        self.look()
        self.assertEqual(self.read[-1], ("model-3", 7))  # and the next one reads the file

    def test_a_command_that_stops_leaves_nothing_kept(self) -> None:
        def stops() -> None:
            self.look()
            sys.exit("stopped")

        with self.assertRaises(SystemExit):
            settings_file.keeps_settings(stops)()
        self.change("model-2", "5")
        self.look()
        self.assertEqual(self.read[-1], ("model-2", 5))

    def test_each_command_that_works_for_minutes_keeps_them(self) -> None:
        commands: list[tuple[types.ModuleType, object, str]] = [
            (run, run, "run"),
            (add, add, "options"),
            (draft, ui, "parser"),
            (research, ui, "parser"),
        ]
        for module, where, first in commands:
            with (
                self.subTest(module.__name__),
                mock.patch("sys.argv", [module.__name__]),
                mock.patch.object(run, "setup_logging"),
                mock.patch.object(run, "report_stop"),
                mock.patch.object(where, first, side_effect=self.stop_after_work),
            ):
                self.read = []
                self.change("model-1", "60")
                with self.assertRaises(SystemExit):
                    module.main()
                self.assertEqual({model for model, _ in self.read}, {"model-1"})

    def stop_after_work(self, *_args: object) -> None:
        self.work()
        sys.exit("done")
