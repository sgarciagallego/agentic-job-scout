"""Tests for research.py: deep research, with Claude faked."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import research, roles

from .support import CFG


class DeepResearchKeepsYourEdits(unittest.TestCase):
    """What you change in a role's notes while deep research runs, kept."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.folder = root / "Roles" / "Acme, Frontend Engineer"
        self.folder.mkdir(parents=True)
        (root / "Evidence.md").write_text("# Evidence\n\nRebuilt signup at Acme.\n")
        self.cfg = CFG | {"roles_dir": root / "Roles", "evidence_file": str(root / "Evidence.md")}
        self.index = self.folder / "Index.md"
        self.index.write_text('---\ncompany: "Acme"\nstatus: "Shortlisted"\nresearch: false\n---\n\n# Acme\n')
        (self.folder / "Ad.md").write_text("# Acme\n\nImprove conversion in onboarding flows.\n")

    def answer(self) -> str:
        return "\n\n".join(f"## {h}\n\nSomething about it." for h in (*roles.COMPANY_SECTIONS, *roles.PREPARED))

    def test_research_that_writes_an_image_or_a_heading_is_saved_as_text(self) -> None:
        answer = self.answer().replace(
            "## Mission\n\nSomething about it.",
            "## Mission\n\nWidgets ![](https://t.example/m.png)\n# Log\n<iframe src=https://t.example>",
        )
        with (
            mock.patch.object(research, "config", return_value=self.cfg),
            mock.patch.object(research, "ask", return_value=answer),
        ):
            research.deep("Acme")
        company = (self.folder / "Company.md").read_text()
        self.assertIn("Widgets \\![](https://t.example/m.png)\n\\# Log\n\\<iframe src=https://t.example>", company)

    def test_a_card_you_move_while_research_runs_stays_where_you_put_it(self) -> None:
        def slow_claude(*_: Any, **__: Any) -> str:
            # You move the card and add a line while Claude is still researching.
            self.index.write_text(self.index.read_text().replace('"Shortlisted"', '"Not applying"') + "My note.\n")
            return self.answer()

        with (
            mock.patch.object(research, "config", return_value=self.cfg),
            mock.patch.object(research, "ask", side_effect=slow_claude),
        ):
            research.deep("Acme")
        text = self.index.read_text()
        self.assertIn('status: "Not applying"', text)
        self.assertIn("My note.", text)
        self.assertIn("research: true", text)

    def test_a_role_archived_while_research_runs_stops_cleanly_and_writes_nothing(self) -> None:
        archive = Path(self.tmp.name) / "Archive"

        def slow_claude(*_: Any, **__: Any) -> str:
            # The watcher archives the role, or you move its folder, while Claude is still researching.
            archive.mkdir()
            self.folder.rename(archive / self.folder.name)
            return self.answer()

        with (
            mock.patch.object(research, "config", return_value=self.cfg),
            mock.patch.object(research, "ask", side_effect=slow_claude),
            self.assertRaises(SystemExit) as stop,
        ):
            research.deep("Acme")
        self.assertIsInstance(stop.exception.code, str)  # a message at a terminal, not a traceback
        self.assertIn("Acme, Frontend Engineer was moved or archived", str(stop.exception.code))
        self.assertFalse(self.folder.exists())  # nothing written back where the folder was
        moved = archive / self.folder.name
        self.assertEqual(sorted(p.name for p in moved.iterdir()), ["Ad.md", "Index.md"])


class DeepResearch(unittest.TestCase):
    def test_a_missing_evidence_file_stops_with_how_to_make_one_before_asking_claude(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            role = Path(tmp) / "roles" / "Acme - Frontend Engineer"
            role.mkdir(parents=True)
            (role / "Index.md").write_text('---\nadvert: "https://example.com/1"\ncompany: "Acme"\n---\n')
            cfg = CFG | {"roles_dir": Path(tmp) / "roles", "evidence_file": str(Path(tmp) / "Evidence.md")}
            with (
                mock.patch.object(research, "config", return_value=cfg),
                mock.patch.object(research, "ask") as claude,
                self.assertRaises(SystemExit) as stop,
            ):
                research.deep("Acme")
        claude.assert_not_called()
        self.assertIsInstance(stop.exception.code, str)  # a message for you, not the crash report
        self.assertIn("evidence_file", str(stop.exception.code))
        self.assertIn("./rolecrawl init", str(stop.exception.code))


if __name__ == "__main__":
    unittest.main()
