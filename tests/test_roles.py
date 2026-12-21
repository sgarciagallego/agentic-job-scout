"""Tests for roles.py: restoring an archived role, with its status changed only from what it was."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import draft, roles

from .support import CFG


class Restore(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / "Roles").mkdir()
        self.cfg = CFG | {"roles_dir": root / "Roles"}
        self.folder = root / "Archive" / "Acme"
        self.folder.mkdir(parents=True)
        (self.folder / "Index.md").write_text('---\ncompany: "Acme"\nstatus: "Not applying"\n---\n')

    def test_a_restored_role_changes_status_only_from_the_one_it_had(self) -> None:
        with mock.patch.object(draft, "set_status", wraps=draft.set_status) as set_status:
            back = roles.restore(self.cfg, "acme")
        set_status.assert_called_once_with(self.folder / "Index.md", "Shortlisted", only_from="Not applying")
        self.assertIn('status: "Shortlisted"', (back / "Index.md").read_text())

    def test_a_role_that_changed_as_it_was_restored_stays_in_the_archive(self) -> None:
        with mock.patch.object(draft, "set_status", return_value=False), self.assertRaises(SystemExit):
            roles.restore(self.cfg, "acme")
        self.assertTrue(self.folder.exists())


if __name__ == "__main__":
    unittest.main()
