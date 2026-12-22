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
    """A WCAG version or level the evidence never names fails when plainly claimed as yours, and is reread in doubt."""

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

    def assert_fails(self, sentence: str, named: str, evidence: str = NONE, name: str = LETTER) -> None:
        with self.subTest(sentence, evidence=evidence):
            fails, warns = self.check(sentence, evidence, name)
            self.assertEqual(len(fails), 1, (fails, warns))
            self.assertTrue(fails[0].startswith(f"{named} is in neither Evidence.md nor the master CV: remove"), fails)
            self.assertEqual(warns, [])

    def assert_reread(self, sentence: str, evidence: str = NONE, name: str = LETTER) -> None:
        with self.subTest(sentence, evidence=evidence):
            fails, warns = self.check(sentence, evidence, name)
            self.assertEqual(fails, [])
            self.assertEqual(len(warns), 1, warns)
            self.assertIn("is in neither Evidence.md nor the master CV: reread", warns[0])

    def assert_passes(self, sentence: str, evidence: str = NONE, name: str = LETTER) -> None:
        with self.subTest(sentence, evidence=evidence):
            self.assertEqual(self.check(sentence, evidence, name), ([], []))

    def test_a_standard_the_evidence_never_names_fails_when_claimed_as_yours(self) -> None:
        for sentence, named in [
            ("I fixed the product pages towards WCAG 2.2 AA.", "WCAG 2.2 AA"),
            ("My fixes brought the pages to WCAG 2.2 level AA.", "WCAG 2.2 AA"),
            ("I tested every page against WCAG AA.", "WCAG AA"),
            ("I tested every page against WCAG 2.1.", "WCAG 2.1"),
            ("I met Level AA of WCAG 2.2 on every page.", "WCAG 2.2 AA"),
            ("I tested every page against version 2.2 of WCAG.", "WCAG 2.2"),
            ("I worked to wcag 2.2 aa on every page.", "WCAG 2.2 AA"),
            ("I ran WCAG 2.2 checks on every page, to level AA.", "WCAG 2.2 AA"),
            ("I worked to WCAG 2.1 and 2.2 on every page.", "WCAG 2.1 and 2.2"),
            ("I worked to the Web Content Accessibility Guidelines 2.2.", "WCAG 2.2"),
            ("WCAG 2.2 AA was my target at Northwind.", "WCAG 2.2 AA"),
            ("In my last role I took the pages to WCAG 2.2 AA.", "WCAG 2.2 AA"),
        ]:
            self.assert_fails(sentence, named)
            self.assert_fails(sentence, named, self.BARE)

    def test_a_cv_line_fails_without_a_first_person(self) -> None:
        for line in (
            "Brought the product pages to WCAG 2.2 AA.",
            "Led the team that took the pages to WCAG 2.2 AA.",
            "Closed the accessibility gaps and took the pages to WCAG 2.2 AA.",
        ):
            self.assert_fails(line, "WCAG 2.2 AA", name=self.CV)
        self.assert_passes("Brought the product pages to WCAG 2.2 AA.", self.FULL, self.CV)

    def test_every_sentence_two_reviews_found_misjudged(self) -> None:
        rows = [  # what the check must say, and the sentence; none may pass in silence
            ("fail", "I closed the accessibility gaps and took the pages to WCAG 2.2 AA."),
            ("reread", "The checkout was not accessible, so I rebuilt it to WCAG 2.2 AA."),
            ("reread", "I would bring your team WCAG 2.2 AA experience."),
            ("reread", "I took the role of accessibility lead and brought the pages to WCAG 2.2 AA."),
            ("reread", "I like that you hold every page to WCAG 2.2 AA."),
            ("reread", "I have worked on accessibility, but not to WCAG 2.2 AA."),
            ("reread", "I have no WCAG 2.2 AA experience."),
            ("reread", "I read that the team works to WCAG 2.2 AA."),
            ("reread", "The pages did not meet WCAG 2.2 AA until I rebuilt them."),
            ("reread", "I rebuilt pages that did not meet WCAG 2.2 AA."),
            (
                "reread",
                "I inherited a site that had never been tested against WCAG 2.2 AA and brought it up to standard.",
            ),
            ("reread", "The fixes took the product pages to WCAG 2.2 AA, the standard your advert asks for."),
            ("reread", "At Northwind we took every page to WCAG 2.2 AA, as you ask."),
            ("reread", "I cannot claim WCAG 2.2 AA."),
            ("reread", "I lack WCAG 2.2 AA experience."),
            ("reread", "I admire the organisation's commitment to WCAG 2.2 AA."),
        ]
        for result, sentence in rows:
            if result == "fail":
                self.assert_fails(sentence, "WCAG 2.2 AA")
            else:
                self.assert_reread(sentence)

    def test_the_employers_requirement_and_an_honest_gap_are_reread(self) -> None:
        for sentence in [
            "You ask for WCAG 2.2 AA.",
            "Your advert asks for WCAG 2.2 level AA.",
            "Acme holds its sites to WCAG 2.2 AA.",
            "The role needs someone who knows WCAG 2.2 AA.",
            "You ask for WCAG 2.2 AA, which I have met before.",
            "I would bring WCAG 2.2 AA experience to your team.",
            "The fixes took the product pages towards WCAG 2.2 AA.",
            "I didn\u2019t test against WCAG 2.2 AA.",
            "WCAG 2.2 AA would be new to me.",
            "I am learning WCAG 2.2 AA.",
            "My work is yet to be audited against level AA of WCAG 2.2.",
        ]:
            self.assert_reread(sentence)
        self.assert_reread("Rebuilt pages that did not meet WCAG 2.2 AA.", name=self.CV)

    def test_the_employer_is_known_by_the_first_word_of_its_name(self) -> None:
        from rolecrawl.verify_claims import wcag_problems

        for sentence, employer, fails in [
            ("I like that Acme holds every page to WCAG 2.2 AA.", "Acme Software", False),
            ("I like that Acme Software meets WCAG 2.2 AA.", "Acme Software", False),
            ("The pages I built met WCAG 2.2 AA.", "The Acme Company", True),
            ("My pages met WCAG 2.2 AA.", "My Acme", True),
            ("My pages met WCAG 2.2 AA.", "", True),
        ]:
            with self.subTest(sentence, employer=employer):
                self.assertEqual(bool(wcag_problems(sentence, self.NONE, False, employer)[0]), fails)

    def test_only_the_part_the_evidence_leaves_out_is_named(self) -> None:
        self.assert_fails("I worked to WCAG 2.2 AA.", "WCAG AA", "Worked to WCAG 2.2 at Northwind.")
        self.assert_fails("I worked to WCAG 2.2 AA.", "WCAG 2.2", "Worked to WCAG 2.1 level AA at Northwind.")
        self.assert_fails("I worked to WCAG 2.2 AAA.", "WCAG AAA", self.FULL)

    def test_a_true_claim_passes_however_it_is_written(self) -> None:
        for sentence in [
            "I made the components meet WCAG 2.2 AA.",
            "I made the components meet WCAG 2.2, level AA.",
            "I worked to WCAG.",
            "I worked to WCAG AA.",
            "I worked to WCAG 2.1 AA.",  # content that conforms to 2.2 also conforms to 2.1 and 2.0
            "I worked to WCAG 2.2 level A.",
            "I ran WCAG audits for 3 teams.",
        ]:
            for evidence in (self.FULL, "Components meet WCAG AA 2.2.", "Components meet level AA of WCAG 2.2."):
                self.assert_passes(sentence, evidence)

    def test_a_version_and_a_level_the_evidence_never_puts_together_are_not_covered(self) -> None:
        self.assert_fails("I worked to WCAG 2.2 AA.", "WCAG 2.2 AA", "One met WCAG 2.2 A. Another met WCAG 2.1 AA.")

    def test_a_version_covers_only_earlier_ones_of_the_same_standard(self) -> None:
        self.assert_fails("I worked to WCAG 2.2.", "WCAG 2.2", "Read the draft of WCAG 3.0.")
        self.assert_fails("I worked to WCAG 1.0.", "WCAG 1.0", "Worked to WCAG 2.0, not 1.0.")
        self.assert_passes("I read the draft of WCAG 3.", "Read the draft of WCAG 3.0.")

    def test_a_count_later_in_the_sentence_is_not_a_version(self) -> None:
        for sentence in ("Met WCAG 2.2 AA (3 products).", "I tested with WCAG 2.2 AA and 3 screen readers."):
            self.assert_passes(sentence, self.FULL)
            self.assert_passes(sentence, self.FULL, self.CV)

    def test_a_version_before_a_colon_and_a_whole_version_are_read(self) -> None:
        self.assert_fails("I worked to WCAG 2.2: every page passed.", "WCAG 2.2")
        self.assert_fails("I worked to WCAG 2.", "WCAG 2.0")
        self.assert_fails("I worked to WCAG 2 AA.", "WCAG 2.0 AA")
        self.assert_fails("I worked to version 2 of WCAG.", "WCAG 2.0")
        self.assert_fails("I worked to WCAG 3.", "WCAG 3.0", self.FULL)
        self.assert_passes("I worked to WCAG 2.", self.FULL)

    def test_a_level_with_no_space_before_it_is_read(self) -> None:
        self.assert_fails("I worked to WCAG 2.2AA.", "WCAG AA", "Worked to WCAG 2.2 at Northwind.")
        self.assert_fails("I worked to WCAG 2.2AA.", "WCAG 2.2 AA")
        self.assert_passes("I worked to WCAG 2.2 AA.", "Worked to WCAG 2.2AA at Northwind.")

    def test_a_success_criterion_or_a_contrast_ratio_is_not_a_version(self) -> None:
        self.assert_passes("I fixed contrast under WCAG 1.4.3.", "Fixed contrast (1.4.3).")
        self.assert_passes("I raised contrast to WCAG AA (4.5:1).", "Met WCAG 2.2 AA, with 4.5:1 contrast.")
        self.assert_passes("I raised contrast to WCAG AA 3:1.", "Met WCAG 2.2 AA, with 3:1 contrast.")
        self.assert_fails("I worked to WCAG 2.2 AA.", "WCAG 2.2", "Raised contrast to WCAG AA (4.5:1).")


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
