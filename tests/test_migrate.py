"""Tests for migrate.py's command: the plan is its result, and --dry-run is the preview it always was."""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import changes, files, migrate, saved_files
from tests.support import CFG, own_state_folder


class Command(unittest.TestCase):
    MOVE: ClassVar[dict[str, Any]] = {
        "old": Path("Acme, Engineer.md"),
        "name": "Acme, Engineer, Remote",
        "skip": "",
        "docs_old": None,
        "docs_new": None,
    }

    def run_main(self, *argv: str) -> tuple[str, str]:
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(migrate, "config", return_value=CFG),
            mock.patch.object(migrate, "plan", return_value=[self.MOVE]),
            mock.patch.object(migrate, "relink", return_value=0),
            mock.patch("sys.argv", ["migrate", *argv]),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            migrate.main()
        return out.getvalue(), err.getvalue()

    def test_the_plan_is_on_stdout_and_nothing_changed_on_stderr(self) -> None:
        for argv in ((), ("--dry-run",)):
            with self.subTest(argv=argv):
                out, err = self.run_main(*argv)
                self.assertIn("Acme, Engineer", out)
                self.assertIn("1 roles to move", out)
                self.assertIn("Nothing changed", err)
                self.assertNotIn("Acme", err)

    def test_links_are_updated_before_any_note_moves(self) -> None:
        with (
            mock.patch.object(migrate, "relink", return_value=1) as relink,
            mock.patch.object(migrate, "config", return_value=CFG),
            mock.patch.object(migrate, "plan", return_value=[self.MOVE]),
            mock.patch.object(migrate, "move", side_effect=KeyboardInterrupt),
            mock.patch.object(migrate, "load_state", return_value={}),
            mock.patch.object(changes, "save"),
            mock.patch.object(shutil, "copytree"),
            mock.patch.object(files, "make_dir"),
            mock.patch("sys.argv", ["migrate", "--apply"]),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(KeyboardInterrupt),
        ):
            migrate.main()
        self.assertEqual(relink.call_args.args[2], {"Acme, Engineer": "Acme, Engineer, Remote"})
        self.assertTrue(relink.call_args.kwargs["apply"])

    def test_a_vault_that_is_away_never_passes_for_one_with_nothing_to_move(self) -> None:
        own_state_folder(self)
        saved_files.save_state("seen.json", ["https://example.com/1"])
        away = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Notes"
        cfg = CFG | {"vault": str(away), "tracker_dir": away / "Jobs", "roles_dir": away / "Jobs" / "Roles"}
        for argv in (["migrate"], ["migrate", "--apply"]):
            with (
                mock.patch.object(migrate, "config", return_value=cfg),
                mock.patch("sys.argv", argv),
                self.assertRaisesRegex(SystemExit, "Your vault is not at .*, so nothing was done"),
            ):
                migrate.main()

    def test_apply_and_dry_run_together_is_a_usage_mistake(self) -> None:
        for typed in (["--apply", "--dry-run"], ["-a", "-n"], ["-an"], ["-na"]):
            err = io.StringIO()
            with self.subTest(typed=typed):
                with (
                    mock.patch("sys.argv", ["migrate", *typed]),
                    contextlib.redirect_stderr(err),
                    self.assertRaises(SystemExit) as stop,
                ):
                    migrate.main()
                self.assertEqual(stop.exception.code, 2)
                self.assertIn("opposite things", err.getvalue())


if __name__ == "__main__":
    unittest.main()
