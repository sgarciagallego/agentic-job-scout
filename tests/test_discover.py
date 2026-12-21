"""Tests for discover.py: finding new companies in the employer registry."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import discover


class Registry(unittest.TestCase):
    def test_a_failed_download_stops_with_what_to_check_and_leaves_no_folder_behind(self) -> None:
        for failure in (
            subprocess.CalledProcessError(128, ["git", "clone"], stderr=b"fatal: unable to access the repository\n"),
            FileNotFoundError(2, "No such file or directory", "git"),
            subprocess.TimeoutExpired(["git", "clone"], 600),
        ):
            with (
                self.subTest(type(failure).__name__),
                tempfile.TemporaryDirectory() as tmp,
            ):
                with (
                    mock.patch.object(tempfile, "tempdir", tmp),
                    mock.patch("subprocess.run", side_effect=failure) as run,
                    self.assertRaises(SystemExit) as stop,
                ):
                    discover.registry()
                self.assertEqual(list(Path(tmp).iterdir()), [])  # the half-made clone is gone
                self.assertNotIn("rm", [c.args[0][0] for c in run.call_args_list])  # removed by Python, not rm -rf
                self.assertIsInstance(stop.exception.code, str)  # a message for you, not the crash report
                self.assertIn("git", str(stop.exception.code))
