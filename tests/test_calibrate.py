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


class AddedByHand(unittest.TestCase):
    """Roles you added yourself are counted apart, so your own picks never count as the pipeline's or as Claude's."""

    def role(
        self, roles_dir: Path, name: str, source: str, status: str = "Not applying", skills: str = "Medium"
    ) -> None:
        index = roles_dir / name / "Index.md"
        index.parent.mkdir(parents=True)
        index.write_text(f'---\nsource: "{source}"\nskills: "{skills}"\nstatus: "{status}"\n---\n', encoding="utf-8")

    def test_by_hand_roles_and_verdicts_are_left_out_of_the_pipelines_counts_and_counted_apart(self) -> None:
        import json
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = CFG | {"roles_dir": root / "Roles", "tracker_dir": root}
            self.role(cfg["roles_dir"], "Acme, Engineer", "ashby")
            self.role(cfg["roles_dir"], "Beta, Engineer", "by hand")
            self.role(cfg["roles_dir"], "Gamma, Engineer", "by hand")
            reviews = root / "reviews"
            reviews.mkdir()
            excluded = {"verdict": {"decision": "exclude", "gaps": "GraphQL", "reason": ""}}
            (reviews / "2026-12-21_reviewed.json").write_text(
                json.dumps(
                    [
                        excluded,
                        excluded | {"by_hand": True, "would_drop": ["excluded by the review", "pay under floor"]},
                        {"verdict": {"decision": "include"}, "by_hand": True, "would_drop": []},
                    ]
                ),
                encoding="utf-8",
            )
            with mock.patch.object(calibrate, "REVIEWS", reviews):
                text = calibrate.report(cfg)
        self.assertIn("Of 1 roles the pipeline added that you've decided on", text)
        self.assertIn("- 1 Medium-fit role added so far, 1 passed on.", text)
        self.assertIn("Across 1 adverts Claude excluded", text)
        section = text.split("## Roles you added by hand", 1)[1]
        self.assertIn("- 2 roles in the tracker you added yourself.", section)
        self.assertIn("- A run would have left out 1 of the 2 you added, for these reasons:", section)
        self.assertIn("  - pay under floor: 1", section)
