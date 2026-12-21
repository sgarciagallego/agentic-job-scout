"""Tests for research.py: deep research filing its answer into a role's notes, with Claude faked."""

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


if __name__ == "__main__":
    unittest.main()
