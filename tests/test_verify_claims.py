"""Tests for verify_claims.py: the claim check on CVs and letters."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path


class Claims(unittest.TestCase):
    def check(self, html: str, evidence: str, advert: str = "") -> tuple[list[str], list[str]]:
        from rolecrawl import verify_claims

        with tempfile.TemporaryDirectory() as tmp:
            cv = Path(tmp) / "cv.html"
            cv.write_text(html)
            return verify_claims.check_file(cv, evidence, advert, [])

    def test_a_number_the_evidence_does_not_hold_fails_and_one_it_holds_passes(self) -> None:
        letter = "<p>I moved 1,200 product pages to the new templates.</p>"
        fails, _ = self.check(letter, "Moved 900 product pages to the new templates.")
        self.assertEqual(len(fails), 1, fails)
        self.assertIn("number 1200", fails[0])
        self.assertEqual(self.check(letter, "Moved 1,200 product pages to the new templates.")[0], [])
        self.assertEqual(self.check(letter, "", advert="We have 1200 product pages.")[0], [])  # the advert's own

    def test_a_tool_the_evidence_does_not_hold_fails_even_when_the_advert_names_it(self) -> None:
        letter = "<p>I built the design system in Svelte.</p>"
        fails, _ = self.check(letter, "Built the design system in React.", advert="We use Svelte.")
        self.assertEqual(len(fails), 1, fails)
        self.assertIn("names Svelte", fails[0])
        self.assertIn("(it is in the advert)", fails[0])
        self.assertEqual(self.check(letter, "Built the design system in Svelte.")[0], [])

    def test_a_tool_named_as_a_gap_you_are_closing_is_not_a_claim(self) -> None:
        fails, _ = self.check("<p>Svelte would be new to me, and I am learning it now.</p>", "React.")
        self.assertEqual(fails, [])

    def test_a_figure_with_a_plus_sign_is_still_checked(self) -> None:
        from rolecrawl import verify_claims

        with tempfile.TemporaryDirectory() as tmp:
            cv = Path(tmp) / "cv.html"
            cv.write_text("<p>+44 7700 900123</p><p>Raised conversion +350% with a GraphQL rewrite.</p>")
            fails, _ = verify_claims.check_file(cv, "Built React sites.", "", [])
        self.assertTrue(any("number 350" in f for f in fails), fails)
        self.assertTrue(any("GraphQL" in f for f in fails), fails)
        self.assertFalse(any("7700" in f or "900123" in f for f in fails), fails)  # a phone line is skipped

    def test_a_missing_evidence_file_stops_with_how_to_make_one(self) -> None:
        from unittest import mock

        from rolecrawl import verify_claims

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(verify_claims, "EVIDENCE", Path(tmp) / "Evidence.md"),
            self.assertRaises(SystemExit) as stop,
        ):
            verify_claims.sources(Path(tmp))
        self.assertIsInstance(stop.exception.code, str)  # a message for you, not the crash report
        self.assertIn("evidence_file", str(stop.exception.code))
