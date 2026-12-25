"""Tests for read_back.py: a CV that a program would read wrongly is said to be, and one that reads right is not."""

from __future__ import annotations

import re
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import draft, files, read_back, render, theme

from .support import CFG, browser_or_skip

JOBS = "".join(
    f'<h3>Engineer at {name}</h3>\n<p class="meta">{name} Ltd • {year} – {year + 2}</p>\n<ul><li>Moved the {thing} from '
    f"nightly files to a queue, and wrote the runbooks for it.</li></ul>\n"
    for name, year, thing in (
        ("Tallow", 2020, "readings"),
        ("Quayside", 2017, "orders"),
        ("Brightwater", 2014, "bills"),
    )
)
PAGE = (
    '<body><h1>Alex Example</h1>\n<p class="contact">Leeds • <a href="mailto:a@b.example">a@b.example</a> • '
    f'<a href="https://github.com/al-ex">github.com/al-ex</a></p>\n<h2>Skills</h2>\n<p>Python, Go, SQL</p>\n'
    f"<h2>Experience</h2>\n{JOBS}<h2>Education</h2>\n<p>BSc Physics, Leeds.</p></body>"
)
RIGHT = "\n".join(
    line for line in re.sub(r"<[^>]+>", "\n", PAGE.replace("</a>", "").replace("<a", "<i")).split("\n") if line
)
RIGHT = re.sub(r"\n(a@b|github)", r" \1", RIGHT)


SKILLS = (
    '<dl class="skills"><dt>Languages</dt><dd>Python, Go, SQL</dd><dt>Tools</dt><dd>PostgreSQL, Kafka, Terraform</dd>'
    "<dt>Ways of working</dt><dd>On call, code review, mentoring</dd></dl>"
)
TEMPLATE = (files.SHIPPED / "templates" / "master-cv.html").read_text(encoding="utf-8")
# The template of 5.14.0. Its styles are those of each release from 4.2.0 on, so most master CVs have them.
EARLIER = (Path(__file__).parent / "masters" / "template-5.14.0.html").read_text(encoding="utf-8")


class ReadBack(unittest.TestCase):
    def faults(self, plain: str, raw: str | None = None, page: str = PAGE) -> list[read_back.Fault]:
        with mock.patch.object(read_back, "extracted", return_value=[plain, raw or RIGHT]):
            return read_back.faults(page, Path("cv.pdf"))

    def test_a_cv_that_reads_as_it_is_written_has_nothing_to_say(self) -> None:
        self.assertEqual(self.faults(RIGHT), [])

    def test_capitals_joined_letters_bullets_and_page_numbers_are_no_faults(self) -> None:
        for text in (
            RIGHT.replace("Experience", "EXPERIENCE").replace("Moved", "• Moved"),
            RIGHT.replace("files", "\ufb01les"),
            RIGHT.replace("Engineer at Quayside", "Page 1 of 2\n\fEngineer at Quayside") + "\nPage 2 of 2",
        ):
            with self.subTest(text):
                self.assertEqual(self.faults(text), [])

    def test_letters_set_too_far_apart_are_named(self) -> None:
        found = self.faults(RIGHT.replace("Experience", "E X P E R I E N C E"))
        self.assertEqual(len(found), 1, found)
        self.assertIn('may read "E X P E R I E N C E" for "Experience". Lower letter-spacing', found[0])

    def test_words_that_run_together_are_named(self) -> None:
        found = self.faults(RIGHT.replace("Alex Example", "AlexExample"))
        self.assertEqual(len(found), 1, found)
        self.assertIn('may read "AlexExample" for "Alex Example"', found[0])
        # In the order it was drawn, pdftotext joins words that every other program reads apart.
        self.assertEqual(self.faults(RIGHT, RIGHT.replace("nightly files", "nightlyfiles")), [])

    def test_a_gap_that_the_page_or_the_end_of_a_line_makes_is_no_fault(self) -> None:
        page = PAGE.replace("Python, Go", "Python<span>, Go</span>").replace("BSc", "<b>B</b>Sc")
        self.assertEqual(self.faults(RIGHT.replace("Python, Go", "Python , Go").replace("BSc", "B Sc"), page=page), [])
        self.assertEqual(self.faults(RIGHT.replace("github.com/al-ex", "github.com/\nal-ex")), [])
        self.assertEqual(self.faults(RIGHT.replace("nightly", "night-\nly").replace("runbooks", "run\nbooks")), [])

    def test_an_address_that_loses_its_hyphen_is_named(self) -> None:
        found = self.faults(RIGHT.replace("github.com/al-ex", "github.com/alex"))
        self.assertEqual(len(found), 1, found)
        self.assertIn('"github.com/alex" for "github.com/al-ex"', found[0])
        self.assertIn("white-space: nowrap", found[0])

    def test_a_heading_read_after_its_own_text_is_named(self) -> None:
        text = RIGHT.replace("Skills\nPython, Go, SQL", "Python, Go, SQL\nSkills")
        for found in (self.faults(text), self.faults(RIGHT, text)):
            self.assertEqual(len(found), 1, found)
            self.assertIn('another order: "Skills" comes after "Python, Go, SQL', found[0])

    def test_dates_read_long_before_their_jobs_are_named_and_a_swap_on_one_line_is_not(self) -> None:
        dates = [f"{y} – {y + 2}" for y in (2020, 2017, 2014)]
        text = "\n".join(dates) + "\n" + re.sub(r" • \d{4} – \d{4}", "", RIGHT)
        self.assertIn('"2020 – 2022" comes before', self.faults(RIGHT, text)[0])
        self.assertEqual(self.faults(re.sub(r"(\w+ Ltd) • (\d{4} – \d{4})", r"\2 • \1", RIGHT)), [])

    def test_a_font_that_gives_no_letters_is_named(self) -> None:
        text = re.sub(r"(?m)^(Moved.*|Engineer.*)$", "\ue001\ue002 \ue003", RIGHT)
        self.assertIn("% of its text", self.faults(text, text)[0])

    def test_an_address_that_loses_one_of_its_hyphens_is_named(self) -> None:
        full = "linkedin.com/in/al-example-12ab34"
        page, right = (text.replace("github.com/al-ex", full) for text in (PAGE, RIGHT))
        for read in ("linkedin.com/in/alexample-12ab34", "linkedin.com/in/al-example12ab34"):
            with self.subTest(read):
                found = self.faults(right.replace(full, read), right, page)
                self.assertEqual(len(found), 1, found)
                self.assertIn(f'"{read}" for "{full}"', found[0])
        page, right = (text.replace("runbooks", "on-call rotas") for text in (PAGE, RIGHT))
        self.assertEqual(self.faults(right.replace("on-call", "oncall"), right, page), [])

    def test_words_with_a_hyphen_beside_a_dot_or_a_slash_are_no_address(self) -> None:
        for word in ("Node.js-based", "front-end/back-end", "CI/CD-driven", "part-time."):
            with self.subTest(word):
                page, right = (text.replace("runbooks", word) for text in (PAGE, RIGHT))
                self.assertEqual(self.faults(right.replace(word, word.replace("-", "")), right, page), [])
        for address in ("al-ex@mail.example", "al-ex.example", "example.com/al-ex", "https://al-ex.example/cv"):
            with self.subTest(address):
                page, right = (text.replace("runbooks", address) for text in (PAGE, RIGHT))
                found = self.faults(right.replace(address, address.replace("-", "")), right, page)
                self.assertEqual(len(found), 1, found)

    def test_a_page_that_never_closes_its_head_is_read_all_the_same(self) -> None:
        for head in ("<head><title>CV</title><style>p { margin: 0 }</style>", "<head><title>CV</title></head>"):
            with self.subTest(head):
                self.assertEqual(self.faults(RIGHT, page=f"<!doctype html><html>{head}{PAGE}</html>"), [])
                apart = self.faults(RIGHT.replace("Skills", "S k i l l s"), page=f"<html>{head}{PAGE}</html>")
                self.assertEqual(len(apart), 1, apart)
        words = read_back.Text("<head><title>CV</title><h1>Alex</h1><p>Leeds</p>").words  # nor opens its body
        self.assertEqual([w.text for w in words], ["Alex", "Leeds"])

    def test_a_long_cv_in_a_font_that_gives_wrong_letters_is_named_beside_another_fault(self) -> None:
        words = [f"word{i}" for i in range(3000)]
        read = " ".join(["w o r d 0", *(f"\ue001\ue002{chr(0xE100 + i)}" for i in range(2999))])
        found = self.faults(read, read, f"<body><p>{' '.join(words)}</p></body>")
        self.assertIn("% of its text", found[-1])

    def test_marks_that_only_say_which_way_text_runs_are_no_fault(self) -> None:
        marked = "\n".join(f"\u202b{line}\u202c" for line in RIGHT.split("\n")).replace("Go", "\u200eGo\u2069")
        self.assertEqual(self.faults(marked, marked), [])

    def test_in_a_script_that_poppler_gives_back_in_pieces_only_the_letters_count(self) -> None:
        for whole, read in (
            ("مهندسة برمجيات أولى في قطاع الطاقة", "مهن دسة برمج يات أولى ف ي قطاع الط اقة"),
            ("מהנדסת תוכנה, תל אביב.", "\u202bמהנדסת תוכנה\u202a ,\u202cתל אביב\u202a.\u202c\u202c"),
            ("后端工程师，在能源和公共服务行业工作八年。", "后端工程师，在能源和公\n共服务行业工作八年。"),
            ("कंप्यूटर विज्ञान में स्नातक", "कं प्यूटर विज्ञान में स्नातक"),
        ):
            with self.subTest(whole):
                page = f"<body><h1>Alex</h1><p>{whole}</p></body>"
                self.assertEqual(self.faults(f"Alex\n{read}", f"{read}\nAlex", page), [])
                self.assertIn("% of its text", self.faults("Alex", "Alex", page)[0])

    def test_text_that_a_style_hides_in_print_is_not_missed(self) -> None:
        note = "Notes to myself about this version of the page, which nobody but me should ever read in print. " * 2
        for css, hidden in (
            (".note { display: none }", '<p class="note">'),
            ("@media print { .note { display: none } }", '<div class="note">'),
            ("", "<p hidden>"),
            ("", '<p style="visibility: hidden">'),
        ):
            with self.subTest(css, hidden=hidden):
                page = f"<style>{css}</style>" + PAGE.replace("<h2>Skills", f"{hidden}{note}</p></div><h2>Skills")
                self.assertEqual(self.faults(RIGHT, page=page), [])
        page = PAGE.replace("<h2>Skills", f'<p class="far-off">{note}</p><h2>Skills')
        self.assertIn("may be hidden by a style", self.faults(RIGHT, page=page)[0])

    def test_a_long_page_of_which_little_matches_is_compared_quickly(self) -> None:
        words = [f"w{i % 700}" for i in range(5000)]
        page = f"<body><p>{' '.join(words)}</p></body>"
        read = " ".join(f"{w[0]} {w[1:]}" for w in reversed(words))
        started = time.process_time()
        self.assertTrue(self.faults(read, read, page))
        self.assertLess(time.process_time() - started, 5)

    def test_what_goes_to_a_log_quotes_no_word_of_the_page(self) -> None:
        dates = [f"{y} – {y + 2}" for y in (2020, 2017, 2014)]
        for text in (
            RIGHT.replace("Alex Example", "A L E X Example"),
            RIGHT.replace("Alex Example", "AlexExample"),
            RIGHT.replace("github.com/al-ex", "github.com/alex"),
            RIGHT.replace("Skills\nPython, Go, SQL", "Python, Go, SQL\nSkills"),
            "\n".join(dates) + "\n" + re.sub(r" • \d{4} – \d{4}", "", RIGHT),
        ):
            with self.subTest(text):
                found = self.faults(text)
                self.assertTrue(found)
                for fault in found:
                    self.assertIn('"', fault)
                    self.assertNotIn('"', fault.plain)
                    self.assertNotRegex(fault.plain, r"(?i)alex|al-ex|skills|python|20\d\d")
                    self.assertIn("application-rules.md#what-a-program-reads", fault.plain)

    def test_a_private_value_is_never_quoted(self) -> None:
        page = PAGE.replace("BSc Physics", "BSc Physics [password]")
        for value in ("hunter2", "h u n t e r 2", "hunter2,Leeds"):
            with self.subTest(value):
                text = RIGHT.replace("BSc Physics", f"BSc Physics {value}")
                said = "".join(self.faults(text, text, page))
                self.assertNotIn("hunter", said.replace(" ", ""))

    def test_without_pdftotext_nothing_is_said(self) -> None:
        with mock.patch.object(files, "program_path", return_value=None):
            self.assertEqual(read_back.extracted(Path("cv.pdf")), [])
            self.assertEqual(read_back.faults(PAGE, Path("cv.pdf")), [])


class PrintedForReal(unittest.TestCase):
    def faults(self, css: str, contact: str = "", template: str = TEMPLATE, **given: Any) -> list[read_back.Fault]:
        browser_or_skip(self)
        if not files.program_path("pdftotext"):
            self.skipTest("needs pdftotext, from poppler")
        with tempfile.TemporaryDirectory() as tmp:
            master, page = Path(tmp) / "Master CV.html", Path(tmp) / "cv.html"
            text = template.replace("[Your name]", "Alex Example").replace("</head>", f"<style>{css}</style></head>")
            master.write_text(text.replace("[Town or city]", contact or "Leeds"), encoding="utf-8")
            cfg = CFG | {"master_cv_path": master, "secrets_file": ""} | given
            body = PAGE[PAGE.index("<h2>") : PAGE.index("</body>")].replace("<p>Python, Go, SQL</p>", SKILLS)
            page.write_text(draft.cv_html(cfg, "Acme", body), encoding="utf-8")
            return read_back.faults(page.read_text(encoding="utf-8"), render.to_pdf(page, cfg))

    def test_the_template_reads_back_in_every_theme_and_its_addresses_stay_on_one_line(self) -> None:
        for name in theme.THEMES:
            for town in ("Leeds", "Newcastle upon Tyne, England", "A place with a long name, in a long-named county"):
                with self.subTest(name, town=town):
                    self.assertEqual(self.faults("", town, theme=name, look_set=("theme",)), [])

    def test_the_styles_that_people_have_from_before_read_back_too(self) -> None:
        self.assertTrue(theme.only_shipped(EARLIER))
        self.assertIn("display: grid", EARLIER)
        self.assertEqual(self.faults("", template=EARLIER), [])

    def test_headings_beside_their_text_are_found_out(self) -> None:
        found = self.faults("h2 { float: left; width: 30mm; clear: both; } h2 ~ *:not(h2) { margin-left: 36mm; }")
        self.assertIn("in another order", "".join(found))
