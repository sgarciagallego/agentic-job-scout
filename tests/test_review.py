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


class LocationAnswer(unittest.TestCase):
    """The verdict is held to its own answer on whether the role is open to where you live."""

    def verdict(self, **over: object) -> dict[str, object]:
        return {"decision": "include", "needs_check": False, "would_change": "", "reason": "React."} | over

    def test_not_open_to_your_country_is_excluded_with_the_evidence(self) -> None:
        from rolecrawl.review import settle_location

        v = settle_location(self.verdict(open_to_home="No", location_evidence="Remote (US)"), "United Kingdom")
        self.assertEqual(v["decision"], "exclude")
        self.assertIn("Remote (US)", str(v["reason"]))

    def test_unstated_location_is_kept_and_marked_to_check(self) -> None:
        from rolecrawl.review import settle_location

        v = settle_location(self.verdict(open_to_home="Not stated"), "United Kingdom")
        self.assertEqual(v["decision"], "include")
        self.assertTrue(v["needs_check"])
        self.assertIn("applicants in United Kingdom", str(v["would_change"]))

    def test_open_to_your_country_is_left_alone(self) -> None:
        from rolecrawl.review import settle_location

        self.assertEqual(
            settle_location(self.verdict(open_to_home="Yes"), "United Kingdom"), self.verdict(open_to_home="Yes")
        )

    def test_the_gates_doubt_and_the_employers_place_reach_claude(self) -> None:
        from rolecrawl.review import advert_block

        from .support import listing

        block = advert_block(listing(based="United States", where_doubt="the benefits include a 401(k)"))
        self.assertIn("Employer's place, from the job board (not a hiring rule): United States", block)
        self.assertIn("Doubt about the location: the benefits include a 401(k)", block)
        self.assertNotIn("Doubt", advert_block(listing()))

    def test_research_that_finds_the_role_closed_excludes_it(self) -> None:
        from rolecrawl.research import closed_to_home

        open_job = {"verdict": {"decision": "include"}, "research": {"open_to_home": "Not found"}}
        closed_job = {"verdict": {"decision": "include"}, "research": {"open_to_home": "No", "hires_from": "US only"}}
        unresearched = {"verdict": {"decision": "include"}}
        self.assertEqual(closed_to_home([open_job, closed_job, unresearched], "United Kingdom"), [closed_job])
        self.assertEqual(closed_job["verdict"]["decision"], "exclude")
        self.assertIn("US only", closed_job["verdict"]["reason"])
        self.assertEqual(open_job["verdict"]["decision"], "include")
