"""Tests for answers.py: what init reads from an answer, and what it refuses with a reason."""

from __future__ import annotations

import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rolecrawl import answers

from .support import posix_only


class Refusals(unittest.TestCase):
    def refused(self, read: Callable[[str], Any], answer: str) -> str:
        with self.assertRaises(ValueError) as wrong:
            read(answer)
        return str(wrong.exception)


class Salary(Refusals):
    def test_the_ordinary_ways_to_write_a_yearly_figure_are_read(self) -> None:
        for typed, code, value in (
            ("0", "GBP", 0),
            ("none", "GBP", 0),
            ("60000", "GBP", 60000),
            ("60,000", "GBP", 60000),
            ("£60k p.a.", "GBP", 60000),
            ("60,000.00 a year", "GBP", 60000),
            ("$110,000", "CAD", 110000),
            ("CA$110,000", "CAD", 110000),
            ("$62.5k", "USD", 62500),
            ("150000 AUD per annum", "AUD", 150000),
            ("60.000 €", "EUR", 60000),
            ("60 000 €", "EUR", 60000),
            ("60.000,00 €", "EUR", 60000),
            ("60k EUR", "EUR", 60000),
            ("CHF 120'000", "CHF", 120000),
            ("3,50,000", "INR", 350000),
            ("3.5 LPA", "INR", 350000),
            ("₹3.5 lakh", "INR", 350000),
            ("Rs. 12,00,000", "INR", 1200000),
            ("1.2 crore", "INR", 12000000),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.salary(typed, code), value)

    def test_a_figure_that_is_not_certain_is_refused_with_an_example(self) -> None:
        for typed, code in (
            ("60-70k", "GBP"),
            ("5000 a month", "GBP"),
            ("£60k", "EUR"),  # another currency
            ("3.5 lakh", "GBP"),
            ("3.5", "INR"),
            ("1.500k", "EUR"),  # one and a half thousand, or a million and a half
            ("60,00", "GBP"),
            ("1,00", "INR"),
            ("-5", "GBP"),
            ("plenty", "GBP"),
        ):
            with self.subTest(typed), self.assertRaisesRegex(ValueError, f"for a year in {code}, such as"):
                answers.salary(typed, code)

    def test_a_figure_too_small_for_a_year_is_asked_about(self) -> None:
        self.assertIn("60 GBP is too little for a year", self.refused(lambda a: answers.salary(a, "GBP"), "60"))


class Country(Refusals):
    def test_a_country_is_known_by_its_names_and_codes(self) -> None:
        for typed, name in (
            ("australia", "Australia"),
            ("uk", "United Kingdom"),
            ("England", "United Kingdom"),
            ("Deutschland", "Germany"),
            ("Republic of Ireland", "Ireland"),
            ("the Netherlands", "Netherlands"),
            ("USA", "United States"),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.country(typed), name)

    def test_a_slip_is_refused_with_the_nearest_name_and_what_to_do(self) -> None:
        said = self.refused(answers.country, "Austrlia")
        self.assertIn("Did you mean Australia?", said)
        self.assertIn("customising.md#reference-lists", said)

    def test_a_name_that_two_countries_have_is_not_guessed(self) -> None:
        for typed in ("London", "Georgia"):
            with self.subTest(typed):
                self.refused(answers.country, typed)


class OtherAnswers(Refusals):
    def test_a_currency_is_known_by_its_code_or_a_sign_only_it_has(self) -> None:
        self.assertEqual([answers.currency(a) for a in ("eur", "€", "A$")], ["EUR", "EUR", "AUD"])
        self.assertIn("such as EUR", self.refused(answers.currency, "pounds sterling"))

    def test_config_tomls_own_checks_answer_without_the_settings_name(self) -> None:
        said = self.refused(lambda a: answers.setting("run_times", [a]), "7am")
        self.assertEqual(said, "'7am' should be a 24-hour time like '07:00'.")
        self.assertEqual(self.refused(answers.titles, " , "), "Needs at least one entry.")

    def test_the_backend_is_read_however_it_is_spaced(self) -> None:
        self.assertEqual([answers.backend(a) for a in ("Claude Code", "API")], ["claude-code", "api"])
        self.assertIn("api", self.refused(answers.backend, "chatgpt"))

    def test_a_language_is_a_code_never_a_path(self) -> None:
        self.assertEqual([answers.locale(a) for a in ("en-GB", "de-DE", "fr")], ["en-GB", "de-DE", "fr"])
        self.assertIn("en-GB", self.refused(answers.locale, "/vault"))

    def test_the_calls_a_day_are_a_whole_number(self) -> None:
        self.assertEqual([answers.calls(a) for a in ("400", "1,000", "0")], [400, 1000, 0])
        self.assertIn("such as 400, or 0 for no limit", self.refused(answers.calls, "lots"))


class Paths(Refusals):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_evidence_takes_a_folder_or_the_file_itself(self) -> None:
        (self.root / "Notes.md").mkdir()  # a folder, whatever its name says
        for typed, file in (
            ("~/Career", "~/Career/Evidence.md"),
            ("~/Career/", "~/Career/Evidence.md"),
            ("~/Career/Evidence.md", "~/Career/Evidence.md"),
            ("~/Career/skills.MD", "~/Career/skills.MD"),
            ("~/Career/notes.markdown", "~/Career/notes.markdown"),
            (f"{self.root}/Notes.md", f"{self.root}/Notes.md/Evidence.md"),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.evidence(typed), file)

    def test_evidence_refuses_another_kind_of_file(self) -> None:
        (self.root / "evidence").write_text("x", encoding="utf-8")
        for typed in ("~/Career/evidence.docx", str(self.root / "evidence")):
            with self.subTest(typed):
                self.assertIn("is not a Markdown file", self.refused(answers.evidence, typed))

    def test_the_master_cv_is_an_html_file(self) -> None:
        self.assertEqual(answers.master_cv("~/Career/Master CV.html"), "~/Career/Master CV.html")
        self.assertIn("is not an HTML file", self.refused(answers.master_cv, "~/Desktop/cv.docx"))
        self.assertIn("is a folder", self.refused(answers.master_cv, str(self.root)))

    def test_a_folder_is_never_a_file_that_is_there(self) -> None:
        (self.root / "a").write_text("x", encoding="utf-8")
        self.assertIn("is a file", self.refused(answers.folder, str(self.root / "a")))
        self.assertEqual(answers.folder("~/Not there yet"), "~/Not there yet")

    def test_a_path_that_depends_on_where_you_are_is_refused(self) -> None:
        self.assertIn("is not a full path", self.refused(answers.path, "Career/cv.html"))

    def test_quotes_around_a_path_are_left_out(self) -> None:
        self.assertEqual(answers.path("'~/My CV.html'"), "~/My CV.html")

    @posix_only("a backslash is part of a path on Windows")
    def test_a_space_escaped_for_the_shell_is_a_space(self) -> None:
        self.assertEqual(answers.path("~/My\\ CV.html"), "~/My CV.html")

    def test_guides_have_to_be_there(self) -> None:
        guide = self.root / "voice.md"
        guide.write_text("x", encoding="utf-8")
        self.assertEqual(answers.existing_files(f"{guide}, "), [str(guide)])
        self.assertEqual(answers.existing_files(""), [])
        self.assertIn("no file at", self.refused(answers.existing_files, f"{guide}, {self.root / 'gone.md'}"))
