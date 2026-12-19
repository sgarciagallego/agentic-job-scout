"""Tests for calibrate.py: the calibration note."""

from __future__ import annotations

import unittest

from agentic_job_scout import calibrate


class CalibrationNote(unittest.TestCase):
    def test_your_own_sections_survive_a_rewrite(self) -> None:
        report = "# Pipeline calibration\n\n## Do you agree with the review?\n\n- new\n"
        old = report.replace("new", "old") + "\n## TODO\n\n- my note\n"
        self.assertEqual(calibrate.own_sections(old, report), "\n## TODO\n\n- my note\n")
