"""Tests for look.py: a page in rolecrawl's own styles is set tighter before it is written again."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import check_docs, draft, look, render, theme

from .support import CFG, browser_or_skip

# The template as 5.14.0 shipped it, with the styles that most master CVs have.
TEMPLATE = (Path(__file__).parent / "masters" / "template-5.14.0.html").read_text(encoding="utf-8")
PLAIN = "<!doctype html>\n<html lang='en'>\n<head>\n<title>CV</title>\n</head>\n<body>\n<h1>Alex</h1>\n<h2>Work</h2>\n"
LETTER = {"greeting": "Dear Sam,", "paragraphs": ["I build calm software."], "sign_off": "Kind regards,"}


class Fitting(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.master, self.page = Path(tmp.name) / "Master CV.html", Path(tmp.name) / "Alex - Acme.html"
        self.cfg: dict[str, Any] = CFG | {"master_cv_path": self.master, "secrets_file": ""}

    def saved(self, master: str = TEMPLATE, letter: bool = False) -> str:
        """A document drafted from this master CV, saved as the page to print."""
        self.master.write_text(master.replace("[Your name]", "Alex Example"), encoding="utf-8")
        made = (
            draft.letter_html(self.cfg, "Acme", LETTER) if letter else draft.cv_html(self.cfg, "Acme", "<h2>Work</h2>")
        )
        self.page.write_text(made, encoding="utf-8")
        return made

    def fit(self, pages: list[int | None], most: int = 2) -> int:
        """Fit the page, its prints taking these pages one after another. How many times it was printed."""
        with (
            mock.patch.object(render, "to_pdf", side_effect=lambda page, _cfg: page.with_suffix(".pdf")) as printed,
            mock.patch.object(check_docs, "page_count", side_effect=pages),
        ):
            look.fit(self.page, most, self.cfg)
        return printed.call_count

    def test_the_styles_the_template_ships_with_are_known(self) -> None:
        self.assertTrue(theme.only_shipped(TEMPLATE))

    def test_a_page_that_runs_over_is_set_tighter_and_says_so(self) -> None:
        before = self.saved()
        self.fit([3, 2])
        after = self.page.read_text(encoding="utf-8")
        self.assertEqual(look.fitted(self.page), "fitted to 2 pages with compact spacing")
        self.assertEqual(look.FITTED.sub("", after), before)  # no word is changed, only the styles

    def test_a_letter_may_have_smaller_text_too_and_a_cv_is_at_its_smallest(self) -> None:
        self.saved(letter=True)
        self.fit([2, 2, 1], most=1)
        self.assertEqual(look.fitted(self.page), "fitted to 1 page with compact spacing and smaller text")
        self.saved()
        self.assertEqual(self.fit([2, 2], most=1), 2)

    def test_a_page_that_fits_or_that_nothing_would_make_fit_is_left_as_it_was(self) -> None:
        for pages in ([2], [1], [None], [4, 3], [3, None]):
            with self.subTest(pages=pages):
                before = self.saved()
                self.fit(list(pages))
                self.assertEqual(self.page.read_text(encoding="utf-8"), before)
                self.assertEqual(look.fitted(self.page), "")

    def test_styles_that_are_yours_are_never_changed(self) -> None:
        for master in (
            TEMPLATE.replace("24pt", "26pt"),
            TEMPLATE.replace("</style>", "h2 { color: teal; }</style>"),
            TEMPLATE.replace("</head>", "<style>h2 { color: teal; }</style></head>"),
        ):
            before = self.saved(master)
            with self.subTest(before[:900]):
                self.assertEqual(self.fit([3]), 1)
                self.assertEqual(self.page.read_text(encoding="utf-8"), before)

    def test_a_style_on_one_element_of_the_master_cv_is_yours_too(self) -> None:
        for given, tighter in (
            ('<p class="contact" style="margin-bottom: 20pt">', False),
            ("<p class=contact STYLE='color: teal'>", False),
            ('<!-- <p style="margin: 0"> --><p class="contact">', True),
            ('<p class="contact" title="a style = b">', True),
        ):
            with self.subTest(given):
                self.saved(TEMPLATE.replace('<p class="contact">', given))
                self.assertEqual(self.fit([3, 2]), 3 if tighter else 1)
                self.assertEqual(bool(look.fitted(self.page)), tighter)

    def test_letter_paper_and_other_spaces_are_no_styles_of_yours(self) -> None:
        self.assertTrue(theme.only_shipped(TEMPLATE.replace("size: A4;", "size: letter;")))
        self.assertTrue(theme.only_shipped(TEMPLATE.replace("size: A4;", "size: Letter;").replace("\n", "\r\n")))

    def test_a_page_already_set_tighter_can_be_fitted_again(self) -> None:
        self.saved()
        self.fit([3, 2])
        once = self.page.read_text(encoding="utf-8")
        self.fit([2])
        self.assertEqual(self.page.read_text(encoding="utf-8"), once)
        self.fit([3, 2])
        self.assertEqual(self.page.read_text(encoding="utf-8"), once)

    def test_a_page_in_a_theme_is_set_tighter_a_step_at_a_time(self) -> None:
        for given, steps in (
            ({}, ["compact spacing", "compact spacing and smaller text"]),
            ({"spacing": "roomy"}, ["normal spacing", "compact spacing", "compact spacing and smaller text"]),
            ({"spacing": "compact"}, ["smaller text"]),
            ({"text_size": 10}, ["compact spacing", "compact spacing and smaller text"]),  # a letter's is 11
        ):
            with self.subTest(given):
                self.cfg = {**self.cfg, "look_set": (), "spacing": "normal", "text_size": 10.5} | given
                self.saved(PLAIN, letter=True)
                self.assertEqual(self.fit([3, *[3] * len(steps)]), len(steps) + 1)
                self.assertEqual(look.fitted(self.page), "")
                self.fit([3, *[3] * (len(steps) - 1), 2])
                self.assertEqual(look.fitted(self.page), f"fitted to 2 pages with {steps[-1]}")

    def test_a_cv_set_closer_still_starts_where_its_letter_does(self) -> None:
        for name in theme.THEMES:
            for spacing in theme.SPACING:
                self.cfg = {**self.cfg, "theme": name, "spacing": spacing, "look_set": ("theme", "spacing")}
                letter, cv = self.saved(PLAIN, letter=True), self.saved(PLAIN)
                steps = look.tighter(cv, self.cfg)
                self.assertTrue(steps)
                for how, css in steps:
                    with self.subTest(name, spacing=spacing, how=how):
                        for place in (r"@page \{ size: A4; margin: (\w+) 0 ", r"--side: (\w+);"):
                            starts = {re.findall(place, text)[-1] for text in (letter, cv, cv + css)}
                            self.assertEqual(len(starts), 1, starts)
                        self.assertGreaterEqual(int(re.findall(r"margin: \d+mm 0 (\d+)mm", css)[0]), theme.LEAST_FOOT)

    def test_a_style_block_in_a_comment_is_not_the_one_that_is_set_tighter(self) -> None:
        said = "<!-- once: <style>h1 { color: red }</style> -->\n"
        for master in (PLAIN.replace("<title>", f"{said}<title>"), TEMPLATE.replace("<style>", f"{said}<style>", 1)):
            with self.subTest(master[:200]):
                self.saved(master)
                self.fit([3, 2])
                after = self.page.read_text(encoding="utf-8")
                self.assertIn(said, after)
                self.assertGreater(after.index("/* Fitted to 2 pages"), after.index(said))

    def test_text_in_a_theme_is_never_set_under_ten_points(self) -> None:
        self.cfg = {**self.cfg, "text_size": 10, "look_set": ("text_size",)}
        for _, css in look.tighter(self.saved(PLAIN), self.cfg):
            sizes = [float(n) for n in re.findall(r"size: ([\d.]+)pt", css)]
            self.assertGreaterEqual(min(sizes), 10)

    def test_next_to_nothing_on_a_last_page_is_taken_back_in_a_theme_alone(self) -> None:
        for master, used, printed, said in (
            (PLAIN, 10, 3, "fitted to 1 page with compact spacing"),
            (PLAIN, 60, 1, ""),
            (PLAIN, None, 1, ""),
            (TEMPLATE, 10, 1, ""),
        ):
            with self.subTest(used=used), mock.patch.object(check_docs, "last_page_used", return_value=used):
                self.saved(master)
                self.assertEqual(self.fit([2, 1]), printed)
                self.assertEqual(look.fitted(self.page), said)

    def test_a_cv_a_few_lines_too_long_really_fits_once_it_is_tighter(self) -> None:
        browser_or_skip(self)
        self.saved()
        line = "<li>Moved the intake of meter readings from files to a queue, one district at a time.</li>\n"
        lines = "<h2>Work</h2>\n<ul>\n" + line * 43 + "</ul>\n"
        self.page.write_text(draft.cv_html(self.cfg, "Acme", lines), encoding="utf-8")
        self.assertEqual(check_docs.page_count(render.to_pdf(self.page, self.cfg)), 2)
        look.fit(self.page, 1, self.cfg)
        self.assertEqual(check_docs.page_count(self.page.with_suffix(".pdf")), 1)
        self.assertEqual(look.fitted(self.page), "fitted to 1 page with compact spacing")
