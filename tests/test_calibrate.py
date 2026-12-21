"""Tests for calibrate.py: the calibration note."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from rolecrawl import calibrate

from .support import CFG


class CalibrationNote(unittest.TestCase):
    def test_your_own_sections_survive_a_rewrite(self) -> None:
        report = "# Pipeline calibration\n\n## Do you agree with the review?\n\n- new\n"
        old = report.replace("new", "old") + "\n## TODO\n\n- my note\n"
        self.assertEqual(calibrate.own_sections(old, report), "\n## TODO\n\n- my note\n")

    def test_a_missing_tracker_folder_stops_with_what_to_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gone = Path(tmp) / "Notes" / "Job Tracker"
            cfg = CFG | {"tracker_dir": gone, "roles_dir": gone / "Roles"}
            with self.assertRaises(SystemExit) as stop:
                calibrate.write(cfg)
            self.assertFalse(gone.exists())  # nothing made in a vault that may be the wrong one
        self.assertIsInstance(stop.exception.code, str)  # a message for you, not the crash report
        self.assertIn("tracker_folder", str(stop.exception.code))
