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
            cv.write_text(html, encoding="utf-8")
            return verify_claims.check_file(cv, evidence, advert, [])

    def test_a_number_the_evidence_does_not_hold_fails_and_one_it_holds_passes(self) -> None:
        letter = "<p>I moved 1,200 product pages to the new templates.</p>"
        fails, _ = self.check(letter, "Moved 900 product pages to the new templates.")
        self.assertEqual(len(fails), 1, fails)
        self.assertIn("number 1200", fails[0])
        self.assertEqual(self.check(letter, "Moved 1,200 product pages to the new templates.")[0], [])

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
            cv.write_text(
                "<p>+44 7700 900123</p><p>Raised conversion +350% with a GraphQL rewrite.</p>", encoding="utf-8"
            )
            fails, _ = verify_claims.check_file(cv, "Built React sites.", "", [])
        self.assertTrue(any("number 350" in f for f in fails), fails)
        self.assertTrue(any("GraphQL" in f for f in fails), fails)
        self.assertFalse(any("7700" in f or "900123" in f for f in fails), fails)  # a phone line is skipped

    def test_a_small_number_that_makes_a_claim_is_checked(self) -> None:
        evidence = "Rebuilt the product pages in React."
        for claim, number in [
            ("I cut load times by 42% on the product pages.", "42"),
            ("I cut load times by 42 per cent on the product pages.", "42"),
            ("The rebuild made the pages 3x faster.", "3"),
            ("The rebuild made the pages 2.5× faster.", "2.5"),
            ("I saved the team £40k a year in licences.", "40k"),
            ("The platform served 2m users a month.", "2m"),
            ("The API handled 1bn requests a year.", "1bn"),
            ("I won a $2m contract for the agency.", "2m"),
            ("I saved the team $50 a month in hosting.", "50"),
            ("I saved the team £2000 a year in hosting.", "2000"),
            ("I cut the build time by 12 minutes.", "12"),
            ("I grew sign-ups to 500k a month.", "500k"),
            ("I cut the backlog by 12 decisions a week.", "12"),
            ("I sped up the build by 5 junior developers' estimates.", "5"),
        ]:
            with self.subTest(claim):
                fails, _ = self.check(f"<p>{claim}</p>", evidence)
                self.assertEqual(len(fails), 1, fails)
                self.assertIn(f"number {number} ", fails[0])

    def test_a_small_claim_the_evidence_holds_passes(self) -> None:
        letter = "<p>I cut load times by 42% and made the pages 3x faster.</p>"
        self.assertEqual(self.check(letter, "Cut load times by 42 per cent, 3x faster.")[0], [])

    def test_a_size_matches_the_same_number_written_out_in_full(self) -> None:
        self.assertEqual(
            self.check("<p>I saved £40k and served 2.5m users.</p>", "Saved £40,000; 2,500,000 users.")[0], []
        )
        self.assertEqual(self.check("<p>I saved £40,000 a year.</p>", "Saved £40k a year.")[0], [])

    def test_small_counts_years_and_dates_stay_allowed(self) -> None:
        letter = (
            "<p>I have 3 years of React and led 2 teams.</p><p>I shipped it by 2024, by 12 May and by 3 September.</p>"
        )
        self.assertEqual(self.check(letter, "Built React sites.")[0], [])

    def test_a_number_the_advert_and_the_evidence_both_hold_passes(self) -> None:
        advert = "Our best hires have cut page load times by 47%."
        letter = "<p>I cut page load times by 47% at Northwind.</p>"
        self.assertEqual(self.check(letter, "Cut page load times by 47 per cent.", advert), ([], []))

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


class AdvertNumbers(unittest.TestCase):
    """A number only the advert holds is the employer's: it fails when claimed as yours, and is a warning otherwise."""

    EVIDENCE = "Rebuilt the product pages in React at Northwind. Saved £40,000 a year in licences."
    ADVERT = (
        "Our best hires have cut page load times by 47%. Join a team of 300 engineers on our £2m platform. "
        "The role pays £40k."
    )

    def check(self, html: str, name: str = "Ada Lovelace - Cover letter (Acme).html") -> tuple[list[str], list[str]]:
        from rolecrawl import verify_claims

        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / name
            page.write_text(html, encoding="utf-8")
            return verify_claims.check_file(page, self.EVIDENCE, self.ADVERT, [])

    def assert_fails_as_the_adverts(self, sentence: str, number: str) -> None:
        fails, warns = self.check(f"<p>{sentence}</p>")
        self.assertEqual(len(fails), 1, fails)
        self.assertTrue(fails[0].startswith(f"number {number} comes only from the advert"), fails)
        self.assertIn("remove it or use a figure from your evidence", fails[0])
        self.assertEqual(warns, [])

    def assert_warns(self, sentence: str, number: str) -> None:
        fails, warns = self.check(f"<p>{sentence}</p>")
        self.assertEqual(fails, [])
        self.assertEqual(len(warns), 1, warns)
        self.assertTrue(warns[0].startswith(f"number {number} comes only from the advert"), warns)

    def test_a_letter_claiming_the_adverts_number_in_the_first_person_fails(self) -> None:
        for sentence in [
            "I cut load times by 47% on the product pages.",
            "My rebuild cut load times by 47%.",
            "The rebuild gave me a 47% drop in load times.",
            "I've cut load times by 47% before.",
            "You mention a 47% drop, and I have done the same.",
            "I would help your 300 staff.",
            "I have not yet led a team of 300 engineers.",
        ]:
            with self.subTest(sentence):
                self.assert_fails_as_the_adverts(sentence, "47" if "47" in sentence else "300")

    def test_a_letter_quoting_the_employers_own_figure_only_warns(self) -> None:
        for sentence, number in [
            ("Your team of 300 engineers is growing fast.", "300"),
            ("The £2m platform you are building is the reason for this letter.", "2m"),
            ("Your 300 engineers, i.e. the whole team, ship every week.", "300"),
        ]:
            with self.subTest(sentence):
                self.assert_warns(sentence, number)

    def test_a_letter_claim_made_with_we_is_a_warning_not_a_failure(self) -> None:
        # Decision 0010 names "I", "my" and "me" only: "we" can be the employer and you together.
        self.assert_warns("We reduced load times by 47% at Northwind.", "47")

    def test_the_warning_quotes_only_the_number_and_the_drafts_own_sentence(self) -> None:
        _, warns = self.check("<p>Your team of 300 engineers is growing fast.</p>")
        expected = (
            "number 300 comes only from the advert: reread that this sentence quotes the employer "
            'and claims nothing for you: "Your team of 300 engineers is growing fast."'
        )
        self.assertEqual(warns, [expected])
        self.assertNotIn("best hires", warns[0])

    def test_a_cv_line_with_a_number_only_the_advert_holds_fails(self) -> None:
        for bullet, number in [
            ("Cut page load times by 47% across the product pages.", "47"),
            ("Led a team of 300 engineers.", "300"),
        ]:
            with self.subTest(bullet):
                fails, warns = self.check(f"<ul><li>{bullet}</li></ul>", name="Ada Lovelace - Acme.html")
                self.assertEqual(len(fails), 1, fails)
                self.assertTrue(fails[0].startswith(f"number {number} comes only from the advert"), fails)
                self.assertEqual(warns, [])

    def test_a_number_the_evidence_writes_another_way_still_passes(self) -> None:
        self.assertEqual(self.check("<p>I saved £40k a year in licences.</p>"), ([], []))
        self.assertEqual(
            self.check("<ul><li>Saved £40k a year in licences.</li></ul>", name="Ada Lovelace - Acme.html"), ([], [])
        )

    def test_a_number_in_neither_the_evidence_nor_the_advert_fails_as_before(self) -> None:
        fails, warns = self.check("<p>Your team of 450 engineers is growing fast.</p>")
        self.assertEqual(len(fails), 1, fails)
        self.assertIn("number 450 is in none of Evidence.md, the master CV or the advert", fails[0])
        self.assertEqual(warns, [])


class AccessibilityStandard(unittest.TestCase):
    """A WCAG version or level the evidence never names fails when claimed as yours (W3C: 2.2 covers 2.1, AA covers A)."""

    NONE = "Fixed accessibility faults on the product pages at Northwind."
    BARE = "Fixed accessibility faults against WCAG at Northwind."
    FULL = "Made the components at Northwind meet WCAG 2.2 AA."
    LETTER, CV = "Ada Lovelace - Cover letter (Acme).html", "Ada Lovelace - Acme.html"

    def check(self, sentence: str, evidence: str, name: str = LETTER) -> tuple[list[str], list[str]]:
        from rolecrawl import verify_claims

        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / name
            page.write_text(f"<p>{sentence}</p>", encoding="utf-8")
            return verify_claims.check_file(page, evidence, "We work to WCAG 2.2 AA.", [], "Acme")

    def test_a_standard_the_evidence_never_names_fails_when_claimed_as_yours(self) -> None:
        for sentence, named in [
            ("I fixed the product pages towards WCAG 2.2 AA.", "WCAG 2.2 AA"),
            ("My fixes brought the pages to WCAG 2.2 level AA.", "WCAG 2.2 AA"),
            ("I tested every page against WCAG AA.", "WCAG AA"),
            ("I tested every page against WCAG 2.1.", "WCAG 2.1"),
            ("I met Level AA of WCAG 2.2 on every page.", "WCAG 2.2 AA"),
            ("I worked to WCAG 2.1 and 2.2 on every page.", "WCAG 2.1 and 2.2"),
            ("I worked to the Web Content Accessibility Guidelines 2.2.", "WCAG 2.2"),
            ("I would bring WCAG 2.2 AA experience to your team.", "WCAG 2.2 AA"),
            ("As you ask, my work meets WCAG 2.2 AA.", "WCAG 2.2 AA"),
            ("WCAG 2.2 AA was my target at Northwind.", "WCAG 2.2 AA"),
        ]:
            for evidence in (self.NONE, self.BARE):
                with self.subTest(sentence, evidence=evidence):
                    fails, warns = self.check(sentence, evidence)
                    self.assertEqual(len(fails), 1, fails)
                    self.assertTrue(fails[0].startswith(f"{named} is in neither Evidence.md nor the master CV"), fails)
                    self.assertEqual(warns, [])

    def test_a_cv_line_fails_without_a_first_person(self) -> None:
        fails, _ = self.check("Brought the product pages to WCAG 2.2 AA.", self.NONE, self.CV)
        self.assertEqual(len(fails), 1, fails)
        self.assertEqual(self.check("Brought the product pages to WCAG 2.2 AA.", self.FULL, self.CV), ([], []))

    def test_only_the_part_the_evidence_leaves_out_is_named(self) -> None:
        fails, _ = self.check("I worked to WCAG 2.2 AA.", "Worked to WCAG 2.2 at Northwind.")
        self.assertTrue(fails[0].startswith("WCAG AA is in neither"), fails)
        fails, _ = self.check("I worked to WCAG 2.2 AA.", "Worked to WCAG 2.1 level AA at Northwind.")
        self.assertTrue(fails[0].startswith("WCAG 2.2 is in neither"), fails)
        fails, _ = self.check("I worked to WCAG 2.2 AAA.", self.FULL)
        self.assertTrue(fails[0].startswith("WCAG AAA is in neither"), fails)

    def test_a_true_claim_passes_however_it_is_written(self) -> None:
        for sentence in [
            "I made the components meet WCAG 2.2 AA.",
            "I made the components meet WCAG 2.2, level AA.",
            "I worked to WCAG.",
            "I worked to WCAG AA.",
            "I worked to WCAG 2.1 AA.",  # content that conforms to 2.2 also conforms to 2.1 and 2.0
            "I worked to WCAG 2.2 level A.",
        ]:
            with self.subTest(sentence):
                self.assertEqual(self.check(sentence, self.FULL), ([], []))

    def test_a_success_criterion_is_not_taken_for_a_version(self) -> None:
        self.assertEqual(self.check("I fixed contrast under WCAG 1.4.3.", "Fixed contrast (1.4.3)."), ([], []))

    def test_saying_you_have_not_worked_to_it_is_not_a_claim(self) -> None:
        for sentence in [
            "I have not worked to WCAG 2.2 AA.",
            "I haven't worked to WCAG 2.2 AA.",
            "WCAG 2.2 AA would be new to me.",
            "My work was not audited against WCAG 2.2 AA.",
            "I didn\u2019t test against WCAG 2.2 AA.",
        ]:
            with self.subTest(sentence):
                self.assertEqual(self.check(sentence, self.NONE), ([], []))
        self.assertEqual(len(self.check("My work was not only tested but met WCAG 2.2 AA.", self.NONE)[0]), 1)

    def test_the_employers_own_requirement_is_not_reported(self) -> None:
        for sentence in [
            "You ask for WCAG 2.2 AA.",
            "Your advert asks for WCAG 2.2 level AA.",
            "The role needs someone who knows WCAG AA.",
            "Acme holds its sites to WCAG 2.2 AA.",
            "I like that you hold every page to WCAG 2.2 AA.",
            "WCAG 2.2 AA is what you ask for.",
        ]:
            with self.subTest(sentence):
                self.assertEqual(self.check(sentence, self.NONE), ([], []))

    def test_a_sentence_that_could_be_either_is_a_warning_to_reread(self) -> None:
        for sentence in [
            "You ask for WCAG 2.2 AA, which I have met before.",
            "The fixes took the product pages towards WCAG 2.2 AA.",
        ]:
            with self.subTest(sentence):
                fails, warns = self.check(sentence, self.NONE)
                self.assertEqual(fails, [])
                self.assertEqual(len(warns), 1, warns)
                self.assertIn("reread that this sentence claims nothing for you", warns[0])


class Command(unittest.TestCase):
    """The claim check alone, as check --claims runs it."""

    def test_the_report_is_on_stdout_and_nothing_else_is(self) -> None:
        import contextlib
        import io
        import os
        from unittest import mock

        from rolecrawl import check_docs, verify_claims

        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(check_docs, "find", return_value=Path("Acme, Engineer, Remote")),
            mock.patch.object(verify_claims, "check_folder", return_value={"CV.html": (["9 years of Rust"], [])}),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            verify_claims.check_roles(["Acme"])
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("9 years of Rust", out.getvalue())
        self.assertEqual(err.getvalue(), "")
