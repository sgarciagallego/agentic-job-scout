"""Tests for restore.py: bringing an archived role back, with its status changed only from what it was."""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import draft, files, restore

from .support import CFG, TEST_CONFIG, held_files, vault_hashes


class Restore(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / "Roles").mkdir()
        self.cfg = CFG | {"roles_dir": root / "Roles"}
        self.folder = root / "Archive" / "Acme"
        self.folder.mkdir(parents=True)
        (self.folder / "Index.md").write_text('---\ncompany: "Acme"\nstatus: "Not applying"\n---\n', encoding="utf-8")

    def test_a_restored_role_changes_status_only_from_the_one_it_had(self) -> None:
        with mock.patch.object(draft, "set_status", wraps=draft.set_status) as set_status:
            back = restore.restore(self.cfg, "acme")
        set_status.assert_called_once_with(self.folder / "Index.md", "Shortlisted", only_from="Not applying")
        self.assertIn('status: "Shortlisted"', (back / "Index.md").read_text(encoding="utf-8"))

    def test_a_role_that_changed_as_it_was_restored_stays_in_the_archive(self) -> None:
        with mock.patch.object(draft, "set_status", return_value=False), self.assertRaises(SystemExit):
            restore.restore(self.cfg, "acme")
        self.assertTrue(self.folder.exists())

    def test_a_role_already_on_the_board_stops_a_restore_and_neither_is_changed(self) -> None:
        on_board = self.cfg["roles_dir"] / "Acme"
        on_board.mkdir()
        (on_board / "Index.md").write_text('---\nstatus: "Applied"\n---\n', encoding="utf-8")
        before = vault_hashes(self.folder.parent.parent)
        with self.assertRaises(SystemExit) as stop:
            restore.restore(self.cfg, "acme")
        self.assertIn("already has Acme, so the archived one cannot be restored over it.", str(stop.exception))
        self.assertIn("Rename or remove one of the two folders, then restore again.", str(stop.exception))
        self.assertEqual(vault_hashes(self.folder.parent.parent), before)

    def test_a_role_held_open_by_another_program_stays_archived_as_it_was(self) -> None:
        index = self.folder / "Index.md"
        with held_files(None), self.assertRaises(SystemExit) as stop:
            restore.restore(self.cfg, "acme")
        self.assertIn("Acme could not be moved back: a file in it is open in another program.", str(stop.exception))
        self.assertIn("restore again", str(stop.exception))
        self.assertIn('status: "Not applying"', index.read_text(encoding="utf-8"))  # the status it had, put back
        self.assertEqual(list((self.folder.parent.parent / "Roles").iterdir()), [])

    def test_off_windows_a_refused_restore_is_a_real_permission_error(self) -> None:
        with held_files(None, windows=False), self.assertRaises(PermissionError):
            restore.restore(self.cfg, "acme")
        self.assertTrue(self.folder.exists())

    def test_a_role_held_for_a_moment_is_restored_once_it_is_let_go(self) -> None:
        with held_files(3):
            back = restore.restore(self.cfg, "acme")
        self.assertIn('status: "Shortlisted"', (back / "Index.md").read_text(encoding="utf-8"))
        self.assertFalse(self.folder.exists())

    def test_a_mistake_in_your_list_of_market_pay_does_not_stop_the_command(self) -> None:
        root = Path(self.tmp.name)
        (root / "data").mkdir()
        files.write_text(root / "data" / "market-pay.toml", "pages = [")
        settings = TEST_CONFIG.read_text(encoding="utf-8").replace('"~/Notes"', files.toml_value(str(root.parent)))
        files.write_text(root / "config.toml", settings.replace('"Job Search"', files.toml_value(root.name)))
        yours = {"ROLECRAWL_HOME": str(root), "ROLECRAWL_CONFIG": str(root / "config.toml")}
        done = subprocess.run(  # in a process of its own, as a list is read when its module is loaded
            [sys.executable, "-c", "from rolecrawl import cli; cli.main()", "restore", "acme"],
            env=os.environ | yours | {"XDG_STATE_HOME": str(root / "state"), "PYTHONPATH": str(files.SHIPPED.parent)},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((root / "Roles" / "Acme" / "Index.md").exists())


class TheCommand(unittest.TestCase):
    def test_restore_says_what_it_did_on_stderr_and_prints_nothing_on_stdout(self) -> None:
        import io

        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(restore, "config", return_value=CFG),
            mock.patch.object(restore, "restore", return_value=Path("Roles/Acme, Engineer")),
            mock.patch("sys.argv", ["restore", "Acme"]),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            restore.main()
        self.assertEqual(out.getvalue(), "")
        self.assertIn("Restored Acme, Engineer", err.getvalue())
