"""Tests for review.py: Claude's verdicts on the golden cases (ROLECRAWL_REVIEW=1 only)."""

from __future__ import annotations

import os
import unittest
from pathlib import Path

from rolecrawl import files

from .support import CFG, GOLDEN


@unittest.skipUnless(os.environ.get("ROLECRAWL_REVIEW"), "set ROLECRAWL_REVIEW=1 to ask Claude")
class GoldenReview(unittest.TestCase):
    """Claude's include or exclude on each golden case with an expected verdict."""

    def test_golden_reviews(self) -> None:
        from rolecrawl.review import review

        # The expected verdicts were recorded against a real evidence file: yours, from your own config.toml.
        own = Path(os.environ.get("XDG_CONFIG_HOME") or "~/.config").expanduser() / "rolecrawl" / "config.toml"
        evidence = files.read_toml(own).get("evidence_file", "") if own.exists() else ""
        if not evidence or not Path(evidence).expanduser().exists():
            self.skipTest("needs your own config.toml with an evidence_file")
        cfg = CFG | {"evidence_file": str(Path(evidence).expanduser())}
        todo = [dict(c["job"], expect=c["expect_review"]) for c in GOLDEN if c["expect_review"]]
        for job in review(todo, cfg):
            with self.subTest(f"{job['co']}, {job['title']}"):
                v = job["verdict"]
                self.assertEqual(v.get("decision"), job["expect"], f"{v.get('skills_fit')}: {v.get('reason')}")
