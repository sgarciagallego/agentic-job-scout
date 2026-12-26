"""Tests for calibrate.py: the calibration report."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import calibrate, saved_files
from rolecrawl.settings_file import Config

from .support import CFG, fixture_vault, one_day, own_state_folder


class AddedByHand(unittest.TestCase):
    """Roles you added yourself are counted apart, so your own picks never count as the pipeline's or as Claude's."""

    def role(
        self, roles_dir: Path, name: str, source: str, status: str = "Not applying", skills: str = "Medium"
    ) -> None:
        index = roles_dir / name / "Index.md"
        index.parent.mkdir(parents=True)
        index.write_text(f'---\nsource: "{source}"\nskills: "{skills}"\nstatus: "{status}"\n---\n', encoding="utf-8")

    def test_by_hand_roles_and_verdicts_are_left_out_of_the_pipelines_counts_and_counted_apart(self) -> None:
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
        self.assertIn("Of the 1 role a run added that you have decided on, you went ahead with 0 of 1", text)
        self.assertIn("- 1 Medium-fit role added so far, 1 passed on.", text)
        self.assertIn("Across 1 adverts the AI excluded", text)
        section = text.split("## Roles you added by hand", 1)[1]
        self.assertIn("- 2 roles in the tracker you added yourself.", section)
        self.assertIn("- A run would have left out 1 of the 2 you added, for these reasons:", section)
        self.assertIn("  - pay under floor: 1", section)


class NotDecidedYet(unittest.TestCase):
    def test_a_role_that_is_researched_again_is_no_decision_yet(self) -> None:
        from rolecrawl.index_note import Role

        def role(name: str, status: str) -> Role:
            text = f'---\nstatus: "{status}"\nskills: "High"\nsource: "ashby"\n---\n'
            return Role(Path(name) / "Index.md", False, text)

        waits = [role("a", "Shortlisted"), role("b", "To add"), role("c", "Adding")]
        with mock.patch.object(calibrate, "tracked_roles", return_value=[*waits, role("d", "Applied")]):
            self.assertIn("Of the 1 role a run added that you have decided on", calibrate.report(CFG))

    def test_a_role_you_asked_to_have_drafted_counts_as_one_you_went_ahead_with(self) -> None:
        from rolecrawl.index_note import Role

        drafts = [
            Role(Path(status) / "Index.md", False, f'---\nstatus: "{status}"\nskills: "High"\nsource: "ashby"\n---\n')
            for status in ("To draft", "Drafting", "Draft failed", "Ready to apply")
        ]
        with mock.patch.object(calibrate, "tracked_roles", return_value=drafts):
            self.assertIn("Of the 4 roles a run added", said := calibrate.report(CFG))
        self.assertIn("you went ahead with 4 of 4", said)


class Blockers(unittest.TestCase):
    """The gaps counted suit any field, and the ones that are yours alone come from your settings."""

    VERDICTS: ClassVar[list[dict[str, Any]]] = [
        {
            "verdict": {
                "decision": "exclude",
                "gaps": "Backend services in Kafka, 8 years, contract, US only",
                "reason": "The core is backend work with AI agents and A/B tests.",
            }
        }
    ]

    def test_a_discipline_counts_as_a_gap_only_when_it_is_outside_your_field(self) -> None:
        def counted(outside: list[str]) -> list[str]:
            return sorted(line for line in calibrate.blockers(self.VERDICTS, outside) if line.startswith("- "))

        self.assertEqual(counted([]), ["- Kafka: 1", "- years of experience: 1"])
        self.assertEqual(
            counted(["backend services", "native mobile"]),
            ["- Kafka: 1", "- backend services: 1", "- years of experience: 1"],
        )

    def test_a_tool_counts_whatever_its_first_letter_or_version(self) -> None:
        verdict = {"verdict": {"decision": "exclude", "gaps": "Pandas, C++17", "reason": ""}}
        lines = calibrate.blockers([verdict], [])
        self.assertIn("- pandas: 1", lines)
        self.assertIn("- C++: 1", lines)


class TheCommand(unittest.TestCase):
    """The report is the command's result, and nothing in the vault changes (decision 0018)."""

    def setUp(self) -> None:
        self.enterContext(one_day())
        self.cfg = fixture_vault(Path(self.enterContext(tempfile.TemporaryDirectory())))

    def printed(self, cfg: Config) -> tuple[str, str]:
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(calibrate, "config", return_value=cfg),
            mock.patch("sys.argv", ["calibrate"]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            calibrate.main()
        return out.getvalue(), err.getvalue()

    def test_the_report_goes_to_stdout_and_nothing_is_written(self) -> None:
        old = self.cfg["tracker_dir"] / "Calibration.md"
        old.write_text("# Pipeline calibration, 2026-12-21\n\n## TODO\n\n- my note\n", encoding="utf-8")

        def vault() -> dict[Path, bytes]:
            return {p: p.read_bytes() for p in self.cfg["tracker_dir"].rglob("*") if p.is_file()}

        before = vault()
        out, err = self.printed(self.cfg)
        self.assertEqual((out, err), (calibrate.report(self.cfg).rstrip("\n") + "\n", ""))
        self.assertNotIn("my note", out)
        self.assertEqual(vault(), before)

    def test_the_report_names_your_evidence_and_settings_as_where_to_change_a_rating(self) -> None:
        out, _ = self.printed(self.cfg)
        section = out.split("## Where to change it", 1)[1]
        for name in (Path(self.cfg["evidence_file"]).name, "`personal_values`", "`tracker_min_fit`"):
            self.assertIn(name, section)

    def test_a_missing_tracker_folder_stops_with_what_to_check(self) -> None:
        gone = self.cfg["tracker_dir"] / "Notes" / "Job Tracker"
        with self.assertRaises(SystemExit) as stop:
            self.printed(self.cfg | {"tracker_dir": gone, "roles_dir": gone / "Roles"})
        self.assertFalse(gone.exists())  # nothing made in a vault that may be the wrong one
        self.assertIn("tracker_folder", str(stop.exception.code))  # a message for you, not the crash report

    def test_a_vault_that_is_away_is_named_before_a_tracker_to_make(self) -> None:
        own_state_folder(self)
        saved_files.save_state("seen.json", ["https://example.com/1"])
        away = self.cfg["tracker_dir"] / "Notes"
        with self.assertRaises(SystemExit) as stop:
            self.printed(
                self.cfg | {"vault": str(away), "tracker_dir": away / "Jobs", "roles_dir": away / "Jobs" / "Roles"}
            )
        self.assertIn("Your vault is not at ", str(stop.exception.code))
        self.assertNotIn("tracker to make it", str(stop.exception.code))


# calibrate.report on the fixture vault (support.fixture_vault), with no saved verdicts. Recorded on main.
REPORT = (
    "How the AI's ratings compare with your decisions, on 2026-12-22. Rates appear from 5 roles up.\n"
    "\n"
    "## Do you agree with the review?\n"
    "\n"
    "- Of the 1 role a run added that you have decided on, you went ahead with 1 of 1 (too few to call).\n"
    "  - Medium confidence from the AI: went ahead with 1 of 1 (too few to call).\n"
    "\n"
    "## Is letting Medium fits through right?\n"
    "\n"
    "- 1 Medium-fit role added so far, 0 passed on. Nothing to change yet.\n"
    "\n"
    "## Do higher ratings get more interviews?\n"
    "\n"
    "- Medium fit: interviews from 0 decided; 1 still waiting.\n"
    "\n"
    "## What keeps ruling roles out?\n"
    "\n"
    "Across 0 adverts the AI excluded, these gaps came up most:\n"
    "\n"
    "- No exclusions yet.\n"
    "\n"
    "A skill near the top that you'd like to learn is worth adding to `Evidence.md` once you have proof of it.\n"
    "\n"
    "## Roles you added by hand\n"
    "\n"
    "- 1 role in the tracker you added yourself.\n"
    "- A run would have left out 0 of the 0 you added, for these reasons:\n"
    "  - None.\n"
    "\n"
    "A rule that keeps coming up here may be too strict for you: check its setting.\n"
)


class ReportOnTheFixtureVault(unittest.TestCase):
    def test_the_report_reads_every_role_archived_ones_included(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = fixture_vault(Path(tmp))
            (Path(tmp) / "reviews").mkdir()
            with (
                mock.patch.object(calibrate, "REVIEWS", Path(tmp) / "reviews"),
                mock.patch.object(calibrate, "today", return_value="2026-12-22"),
            ):
                text = calibrate.report(cfg)
        self.assertEqual(text.split("\n## Where to change it", 1)[0], REPORT)
