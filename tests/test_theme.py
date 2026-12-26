"""Tests for theme.py: ten settings give a CV its look, and one with styles of its own prints as it always did."""

from __future__ import annotations

import hashlib
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    draft,
    files,
    fonts,
    master_cv,
    page_text,
    pdf_pages,
    render,
    safe_html,
    settings,
    theme,
    typefaces,
)

from .support import CFG, browser_or_skip
from .test_typefaces import made

MASTERS = Path(__file__).parent / "masters"
EARLIER = (MASTERS / "template-5.14.0.html").read_text(encoding="utf-8")
OWN = (MASTERS / "own-styles.html").read_text(encoding="utf-8")
PLAIN = (
    '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>Alex Example, CV</title>\n</head>\n'
    '<body>\n<h1>Alex Example</h1>\n<p class="contact">Leeds • <a href="mailto:alex@example.com">alex@example.com</a></p>\n'
    "<h2>Summary</h2>\n<p>I build calm software.</p>\n</body>\n</html>\n"
)
CV = "<h2>Work</h2>\n<p>I build calm software.</p>"
LETTER = {
    "greeting": "Dear Sam,",
    "paragraphs": ["I build [calm](https://example.com) software."],
    "sign_off": "Kind regards,",
}
# Each page as 5.14.0 made and printed it, from the two master CVs in tests/masters: the start of its SHA-256. Made by
# running `documents` below on the code of that release.
AS_IT_WAS = {
    "template": (
        ("e567b141eb22804363db9d25fd80e2de", "b86df11bf1f642b952fe78a483121a59"),
        ("8e98ac0791109536f44dc30c4c2f57a6", "7ec0eb027084568287cac3aa161a1af7"),
    ),
    "own styles": (
        ("d3c28891697053ceef3b6d3e7c2ebf57", "c2cf83959e6824f2bd5b2c4a9c6b6738"),
        ("19cc36ab5d61ffb07e90c30266fc26c4", "6fa46fa81abd8a07d58e4faf7066941a"),
    ),
}


class ThemeCase(unittest.TestCase):
    """A master CV in a folder of its own, with a logo and one font."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "Profile"
        (self.root / "fonts").mkdir(parents=True)
        self.master = self.root / "Master CV.html"
        (self.root / "fonts" / "Example.woff2").write_bytes(b"wOF2 an example")
        (self.root / "logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")

    def cfg(self, master: str = PLAIN, **given: Any) -> dict[str, Any]:
        """The settings, with `given` as what config.toml has of the ten."""
        self.master.write_text(master, encoding="utf-8")
        name = {"applicant_name": "Alex Example", "first_name": "Alex"}
        there = tuple(k for k in given if k in settings.LOOK)
        return CFG | {"master_cv_path": self.master, "secrets_file": "", "look_set": there} | name | given

    def documents(self, cfg: dict[str, Any], role: str = "Engineer") -> tuple[str, str]:
        return draft.cv_html(cfg, "Acme", CV), draft.letter_html(cfg, "Acme", LETTER, role)


class WhoseStyles(ThemeCase):
    def test_a_master_cv_with_styles_prints_byte_for_byte_as_it_did_while_no_setting_is_given(self) -> None:
        for name, master in (("template", EARLIER.replace("[Your name]", "Alex Example")), ("own styles", OWN)):
            cfg = self.cfg(master)
            for page, was in zip(self.documents(cfg), AS_IT_WAS[name], strict=True):
                with self.subTest(name, was=was):
                    own = render.yours(cfg)
                    printed = render.embed(render.safe_page(page, {}, own), self.root, own + master_cv.parts(page)[0])
                    now = [hashlib.sha256(text.encode()).hexdigest()[:32] for text in (page, printed)]
                    self.assertEqual(now, list(was))

    def test_a_theme_is_for_a_cv_without_styles_and_for_the_old_template_once_a_setting_is_given(self) -> None:
        by_hand = PLAIN.replace("<h1>", '<h1 style="color: teal">')
        for master, unset, given in (
            (PLAIN, True, True),
            (PLAIN.replace("</head>", "<!-- <style>h1 { color: red }</style> --></head>"), True, True),
            (PLAIN.replace("</head>", "<style>\n</style></head>"), True, True),
            (EARLIER, False, True),
            (EARLIER.replace("size: A4", "size: letter"), False, True),
            (EARLIER.replace("24pt", "26pt"), False, False),
            (OWN, False, False),
            (by_hand, False, True),
            ("", False, False),
        ):
            with self.subTest(master[:400]):
                self.assertEqual(theme.applies(self.cfg(master), master), unset)
                self.assertEqual(theme.applies(self.cfg(master, theme="clear"), master), given)

    def test_the_file_says_which_settings_are_given_even_when_a_value_is_the_default(self) -> None:
        raw = files.read_toml(Path(__file__).parent / "config.toml")
        self.assertEqual(settings.load(raw)["look_set"], ())
        self.assertEqual(settings.load(raw | {"paper": "auto", "theme": "clear"})["look_set"], ("theme", "paper"))

    def test_your_own_styles_come_last_and_can_use_the_colour_and_the_fonts(self) -> None:
        cv, letter = self.documents(self.cfg(OWN, accent="#1F5673", heading_font="Newsreader"))
        for page in (cv, letter):
            sheets = re.findall(r"(?s)<style>(.*?)</style>", page)
            self.assertEqual(len(sheets), 2)
            self.assertIn("--accent: #1F5673;", sheets[0])
            self.assertIn("--heading: 'Newsreader', ", sheets[0])
            self.assertIn('url("rolecrawl-fonts/Newsreader-Regular.woff2")', sheets[0])
            self.assertIn("border-bottom: 2px solid #b03060", sheets[1])
            self.assertNotIn("<div class=", page.replace('<div class="letter">', ""))

    def test_settings_that_do_nothing_are_named_with_what_would_let_them_work(self) -> None:
        cfg = self.cfg(OWN, theme="banner", paper="letter", accent="#1F5673", heading_font="Lora", logo="logo.svg")
        nothing, colour, font = theme.idle(cfg, OWN)
        self.assertIn("Master CV.html has styles of its own, so theme and paper do nothing. To use a theme, ", nothing)
        self.assertTrue(nothing.endswith("your-own-css.md#write-your-own-css."), nothing)
        self.assertIn("accent does nothing until a style in Master CV.html says var(--accent).", colour)
        self.assertIn("heading_font does nothing until", font)
        uses = OWN.replace("#222", "var(--accent-text)").replace("Example Sans", "Lora")
        self.assertEqual(theme.idle(self.cfg(uses, accent="#1F5673", heading_font="Lora"), uses), [])
        self.assertEqual(theme.idle(self.cfg(PLAIN, theme="banner"), PLAIN), [])
        self.assertEqual(theme.idle(self.cfg(OWN), OWN), [])


class Colours(ThemeCase):
    def test_a_colour_too_pale_to_read_is_made_darker_for_text_and_kept_for_lines(self) -> None:
        for colour, least in (("#E4572E", 4.5), ("#FFD400", 4.5), ("#abc", 4.5), ("#FFFFFF", 4.5)):
            with self.subTest(colour):
                look = theme.Look(self.cfg(accent=colour))
                self.assertGreaterEqual(theme.contrast(look.accent_text, "#FFFFFF"), least)
                self.assertLess(theme.contrast(look.accent_text, "#FFFFFF"), 4.8)
                self.assertIn(f"--accent: {colour};", look.css())
                self.assertIn(f"--accent-text: {look.accent_text};", look.css())
        self.assertEqual(theme.readable("#1F5673"), "#1F5673")

    def test_contrast_is_measured_as_wcag_does(self) -> None:
        self.assertAlmostEqual(theme.contrast("#000000", "#FFFFFF"), 21)
        self.assertAlmostEqual(theme.contrast("#777777", "#FFFFFF"), 4.48, places=2)  # WebAIM gives 4.47 to 4.48

    def test_words_on_the_band_are_white_or_black_whichever_can_be_read(self) -> None:
        for colour, on_it in (("#1E4D43", "#FFFFFF"), ("#FFD400", "#000000"), ("#E4572E", "#000000")):
            with self.subTest(colour):
                look = theme.Look(self.cfg(accent=colour))
                self.assertEqual(look.on_accent, on_it)
                self.assertGreaterEqual(theme.contrast(colour, on_it), 4.5)

    def test_the_themes_own_colours_can_be_read_as_they_are(self) -> None:
        for name, its in theme.THEMES.items():
            with self.subTest(name):
                self.assertEqual(theme.readable(its.accent), its.accent)


class TheLook(ThemeCase):
    def test_a_theme_is_one_style_sheet_and_one_box_around_what_stands_above_the_first_section(self) -> None:
        for name in theme.THEMES:
            for page in self.documents(self.cfg(theme=name, logo="logo.svg")):
                with self.subTest(name, page=page[-60:]):
                    self.assertEqual(theme.MARKED.findall(page), [name])
                    self.assertEqual(page.count("<style>"), 1)
                    self.assertLess(page.index("</style>"), page.index("</head>"))
                    head = page[page.index('<header class="head">') : page.index("alex@example.com</a></p>\n</header>")]
                    self.assertLess(
                        head.index('<img class="logo" src="logo.svg" alt="Alex Example">'), head.index("<h1>")
                    )

    def test_an_old_template_loses_its_styles_to_the_theme(self) -> None:
        cv, _ = self.documents(self.cfg(EARLIER.replace("[Your name]", "Alex Example"), theme="classic"))
        self.assertEqual(cv.count("<style>"), 1)
        self.assertNotIn("Helvetica", cv)
        self.assertEqual(theme.MARKED.findall(cv), ["classic"])

    def test_a_header_left_open_above_the_first_section_is_closed_in_the_theme(self) -> None:
        for before, after in (
            ('<body>\n<div class="page"><header>\n<h1>', '<body>\n<div class="head">\n<div class="page"><header>'),
            ("<body>\n<main>\n<h1>", '<body>\n<header class="head">\n<main>'),
        ):
            with self.subTest(before):
                cv, _ = self.documents(self.cfg(PLAIN.replace("<body>\n<h1>", before)))
                self.assertIn(after, cv)
                boxes = fonts.Page(cv).elements
                sections = [e for e in boxes if e.tag == "h2"]
                self.assertEqual([e.tag for e in sections[0].above()], ["h2", "body", "html"])

    def test_the_box_is_a_header_so_that_its_line_is_part_of_the_pdfs_structure(self) -> None:
        # Chromium leaves a plain <div> out of the structure, and PDF/UA-1 then fails the page for the line it draws.
        for page in self.documents(self.cfg()):
            self.assertEqual(page.count('<header class="head">'), 1)
            self.assertEqual(page.count("</header>"), 1)

    def test_the_size_the_spacing_and_the_paper_reach_the_page(self) -> None:
        for given, said in (
            ({}, "@page { size: A4; margin: 17mm 0 17mm; }"),
            ({"country": "Canada"}, "@page { size: letter; margin: 17mm 0 17mm; }"),
            ({"country": "Canada", "paper": "A4"}, "@page { size: A4; "),
            ({"paper": "letter", "spacing": "roomy"}, "@page { size: letter; margin: 20mm 0 20mm; }"),
            ({}, "--size: 10.5pt; --letter-size: 11pt; --leading: 1.46;"),
            ({"text_size": 12}, "--size: 12pt; --letter-size: 12pt;"),
            ({"text_size": 10, "spacing": "compact"}, "--size: 10pt; --letter-size: 11pt; --leading: 1.36;"),
        ):
            with self.subTest(given):
                self.assertIn(said, theme.Look(self.cfg(**given)).css())

    def test_the_paper_you_wrote_in_the_old_template_is_kept_until_you_set_another(self) -> None:
        for master, given, on in (
            (EARLIER.replace("size: A4", "size: letter"), {"theme": "clear"}, "letter"),
            (EARLIER.replace("size: A4", "size: letter"), {"paper": "A4"}, "A4"),
            (EARLIER.replace("size: A4", "size: letter"), {"paper": "auto"}, "A4"),
            (EARLIER, {"theme": "clear"}, "A4"),
            (EARLIER, {"theme": "clear", "country": "Canada"}, "letter"),
        ):
            with self.subTest(given, on=on):
                self.assertIn(f"@page {{ size: {on};", theme.Look(self.cfg(master, **given)).css())

    def test_a_font_is_taken_from_your_folder_then_from_those_that_ship_then_from_the_computer(self) -> None:
        (self.root / "fonts" / "my sans").mkdir()
        (self.root / "fonts" / "my sans" / "bold #1.ttf").write_bytes(made("Brand Sans", 700))
        look = theme.Look(self.cfg(heading_font="brand sans", body_font="Newsreader"))
        rules = look.face_rules()
        self.assertIn("font-family: 'brand sans'; font-weight: 700; font-style: normal; ", rules)
        self.assertIn('src: url("fonts/my%20sans/bold%20%231.ttf")', rules)
        self.assertIn('src: url("rolecrawl-fonts/Newsreader-Italic.woff2")', rules)
        self.assertNotIn("PublicSans", rules)
        look = theme.Look(self.cfg(body_font="Lora"))
        self.assertTrue(look.fonts[1].missing)
        self.assertIn("--body: 'Lora', 'Public Sans', Arial, ", look.css())
        self.assertIn("rolecrawl-fonts/PublicSans-Regular.woff2", look.css())  # for a computer without Lora

    def test_a_name_that_could_end_the_style_sheet_does_not(self) -> None:
        css = theme.Look(self.cfg(body_font="x'; } </style><script>")).css()
        self.assertIn("--body: 'x; } /stylescript', ", css)

    def test_every_font_that_a_theme_names_is_found_when_it_prints(self) -> None:
        for name in theme.THEMES:
            for page in self.documents(self.cfg(theme=name)):
                with self.subTest(name):
                    printed = render.embed(page, self.root, page)
                    self.assertNotIn(typefaces.FONTS, printed)
                    self.assertIn("data:font/woff2;base64,", printed)

    def test_a_photo_says_whose_it_is_and_a_logo_beside_your_name_says_nothing(self) -> None:
        (self.root / "me & co.jpg").write_bytes(b"\xff\xd8")
        cfg = self.cfg(photo="me & co.jpg", logo="logo.svg")
        self.assertEqual(
            theme.images(cfg),
            '<img class="logo" src="logo.svg" alt="Alex Example">\n'
            '<img class="photo" src="me%20%26%20co.jpg" alt="Alex Example">\n',
        )
        self.assertIn(theme.images(cfg), self.documents(self.cfg(OWN, photo="me & co.jpg", logo="logo.svg"))[0])

    def test_images_you_set_go_through_the_list_of_what_a_page_may_hold(self) -> None:
        cfg = self.cfg(logo="logo.svg")
        cv, _ = self.documents(cfg)
        printed = render.embed(render.safe_page(cv, {}, render.yours(cfg)), self.root, render.yours(cfg))
        self.assertRegex(printed, r'<img class="logo" src="data:image/svg\+xml;base64,[^"]+" alt="Alex Example">')

    def test_a_draft_you_edit_keeps_the_logo_it_was_made_with(self) -> None:
        for master in (PLAIN, OWN):
            for page in self.documents(self.cfg(master, logo="logo.svg")):
                with self.subTest(page[:300]):
                    (self.root / "new.svg").write_text("<svg/>", encoding="utf-8")
                    cfg = self.cfg(master, logo="new.svg")
                    own = render.yours(cfg, page)
                    printed = render.embed(render.safe_page(page, {}, own), self.root, own)
                    self.assertRegex(printed, r'<img class="logo" src="data:image/svg\+xml;base64,')

    def test_an_image_below_the_top_of_a_draft_is_none_of_yours(self) -> None:
        (self.root / "scan.png").write_bytes(b"yours, and not for an employer")
        cfg = self.cfg()
        for page in self.documents(cfg):
            for before in ("<h2>Work</h2>", '<div class="letter">'):
                with self.subTest(before=before):
                    own = render.yours(cfg, page.replace(before, f'{before}<img src="scan.png">'))
                    self.assertNotIn("scan.png", own)
        self.assertIsNone(render.beside(self.root, "../scan.png"))

    def test_what_is_not_there_stops_before_the_ai_is_paid(self) -> None:
        for given, said in (
            ({"logo": "brand.svg"}, "logo is brand.svg, and there is no such file in "),
            ({"photo": "../me.jpg"}, "photo is ../me.jpg, outside your master CV's folder. Copy it to "),
            ({"logo": "/etc/logo.svg"}, "outside your master CV's folder"),
            ({"logo": "~nobody-of-this-name/logo.svg"}, "outside your master CV's folder"),
            ({"logo": "logo.pdf"}, "a kind of file that is not used. Use one of .svg, .png, .jpg, .jpeg, .webp."),
        ):
            for master in (PLAIN, OWN):
                with self.subTest(given):
                    cfg = self.cfg(master, **given)
                    self.assertEqual(len(theme.faults(cfg, master)), 1)
                    self.assertIn(said, theme.faults(cfg, master)[0])
                    with self.assertRaises(draft.DraftError) as stop:
                        draft.look_first(cfg)
                    self.assertTrue(str(stop.exception).endswith("your-cv.md#add-a-logo-or-a-photo."))
        self.assertEqual(theme.faults(self.cfg(logo="logo.svg", photo=""), PLAIN), [])
        self.assertEqual(theme.images(self.cfg(logo="../logo.svg")), "")


class TheLetter(ThemeCase):
    def opening(self, master: str = PLAIN, **given: Any) -> list[str]:
        """The lines above a letter's greeting, as text."""
        with mock.patch.object(theme, "date", wraps=date) as today:
            today.today.return_value = date(2026, 12, 4)
            page = draft.letter_html(self.cfg(master, **given), "Smith & Co", LETTER, "Engineer <Platform>")
        lines = re.search(r'(?s)<div class="opening">\n(.*?)\n</div>', page)
        return [safe_html.words(line).split("\n")[0] for line in lines[1].split("\n")] if lines else []

    def test_a_letter_in_a_theme_has_the_date_the_company_and_your_full_name(self) -> None:
        self.assertEqual(self.opening(), ["4 December 2026", "Smith & Co"])
        self.assertIn("Kind regards,<br>Alex Example</p>", self.documents(self.cfg())[1])

    def test_letter_parts_says_which_stand_there(self) -> None:
        every = ["4 December 2026", "Smith & Co", "Engineer <Platform>"]
        self.assertEqual(self.opening(letter_parts=["subject", "company", "date"]), every)
        self.assertEqual(self.opening(letter_parts=["subject"]), every[2:])
        self.assertEqual(self.opening(letter_parts=[]), [])

    def test_a_letter_with_your_own_styles_gets_them_only_when_you_ask(self) -> None:
        self.assertEqual(self.opening(OWN), [])
        self.assertEqual(self.opening(OWN, accent="#1F5673"), [])
        self.assertEqual(self.opening(OWN, letter_parts=["date"]), ["4 December 2026"])
        self.assertIn("Kind regards,<br>Alex</p>", self.documents(self.cfg(OWN, letter_parts=["date"]))[1])

    def test_the_page_and_its_date_are_in_the_language_of_your_letters(self) -> None:
        for locale, said in (
            ("de_DE", "4. Dezember 2026"),
            ("en-US", "December 4, 2026"),
            ("fr-FR", "4 décembre 2026"),
        ):
            with self.subTest(locale):
                self.assertEqual(self.opening(locale=locale)[0], said)
                _, letter = self.documents(self.cfg(locale=locale))
                self.assertIn(f'<html lang="{locale.replace("_", "-")}">', letter)
                self.assertIn('<html lang="en">', self.documents(self.cfg(locale=locale))[0])

    def test_what_rolecrawl_writes_above_the_greeting_is_no_claim_of_yours(self) -> None:
        _, letter = self.documents(
            self.cfg(letter_parts=["date", "company", "subject"]), "Kubernetes engineer, 40 hours"
        )
        page = self.root / "Alex Example - Cover letter (Acme).html"
        page.write_text(letter, encoding="utf-8")
        text = page_text.text_of(page)
        self.assertNotIn("Kubernetes", text)
        self.assertIn("I build calm software.", text)


class PrintedForReal(ThemeCase):
    def test_each_theme_prints_on_its_paper_in_its_own_font(self) -> None:
        browser_or_skip(self)
        for name, its in theme.THEMES.items():
            for paper, width in (("A4", 595), ("letter", 612)):
                with self.subTest(name, paper=paper):
                    cfg = self.cfg(theme=name, paper=paper)
                    page = self.root / f"{name}.html"
                    page.write_text(self.documents(cfg)[0], encoding="utf-8")
                    pdf = render.to_pdf(page, cfg)
                    self.assertEqual(pdf_pages.page_count(pdf), 1)
                    box = re.search(rb"/MediaBox\s*\[0 0 ([\d.]+)", pdf.read_bytes())
                    assert box is not None
                    self.assertEqual(round(float(box[1])), width)
                    self.assertTrue(any(fonts.same(its.body, n) for n in fonts.printed(pdf)), fonts.printed(pdf))


class TheTemplate(unittest.TestCase):
    def test_it_has_no_styles_so_it_takes_a_theme(self) -> None:
        text = (files.SHIPPED / "templates" / "master-cv.html").read_text(encoding="utf-8")
        self.assertTrue(theme.applies(CFG | {"look_set": ()}, text))
