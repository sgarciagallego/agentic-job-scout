"""Tests for fonts.py: which fonts a page's text asks for, and what a PDF was printed in."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from rolecrawl import fonts

PDFS = Path(__file__).parent / "pdfs"


def asked(css: str, body: str) -> list[tuple[str, ...]]:
    """The font lists the text of a page with these styles is set in."""
    return fonts.asked(
        fonts.Page(f"<html><head><title>CV</title><style>{css}</style></head><body>{body}</body></html>")
    )


class WhatAPageAsksFor(unittest.TestCase):
    def test_text_takes_the_font_of_what_it_stands_in_and_a_heading_its_own(self) -> None:
        css = 'body { font-family: "Brand Sans", Arial, sans-serif } h1, h2 { font: 700 13pt/1.2 Brand, serif }'
        self.assertEqual(
            asked(css, "<h1>Alex</h1><div><p>Leeds</p></div>"),
            [("Brand", "serif"), ("Brand Sans", "Arial", "sans-serif")],
        )

    def test_a_rule_that_no_text_uses_asks_for_nothing(self) -> None:
        for css in (
            "code { font-family: Mono } p { font-family: Lora }",  # no code in the page
            "p { font-family: Arial } p { font-family: Lora }",  # the later of two
            "p.contact { font-family: Lora } p { font-family: Arial }",  # the more exact of two
            "p { font-family: Lora !important } .contact { font-family: Arial }",
            "body { font-family: Arial } * { font-family: Lora }",
            "@media screen { p { font-family: Arial } } p { font-family: Lora }",
            "p::before { font-family: Arial } p { font-family: Lora }",
            "aside p { font-family: Arial } main > p { font-family: Lora } body > p { font-family: Arial }",
            "/* p { font-family: Arial !important } */ p { font-family: Lora }",
        ):
            with self.subTest(css):
                self.assertEqual(asked(css, '<main><p class="contact">Leeds</p></main>'), [("Lora",)])

    def test_a_font_is_found_through_a_variable_a_print_rule_and_a_style_attribute(self) -> None:
        for css, body in (
            (":root { --body: 'Lora', serif } p { font-family: var(--body) }", "<p>Leeds</p>"),
            ("p { font-family: var(--none, Lora, serif) }", "<p>Leeds</p>"),
            ("@media print { p { font-family: Lora, serif } }", "<p>Leeds</p>"),
            ("p { font-family: Arial }", '<p style="font-family: Lora, serif">Leeds</p>'),
            ("p { font: italic 10pt / 1.4 Lora, serif }", "<p>Leeds</p>"),
        ):
            with self.subTest(css):
                self.assertEqual(asked(css, body), [("Lora", "serif")])

    def test_text_that_is_not_printed_or_that_the_font_has_no_letters_for_asks_for_nothing(self) -> None:
        for css, body in (
            (".x { display: none } p { font-family: Lora }", '<div class="x"><p>Leeds</p></div>'),
            ("p { font-family: Lora; visibility: hidden }", "<p>Leeds</p>"),
            ("@media print { p { display: none } } p { font-family: Lora }", "<p>Leeds</p>"),
            ("p { font-family: Lora }", '<p style="display:none">Leeds</p>'),
            ("p { font-family: Lora }", "<p hidden>Leeds</p>"),
            ("p { font-family: Lora }", "<p>私は東京で働いています。</p><p>أعمل في دبي</p><p>मैं दिल्ली में हूँ</p><p>•</p>"),
        ):
            with self.subTest(css + body):
                self.assertEqual(asked(css, body), [])
        for css, body in (
            ("p { font-family: Lora } p { display: none } p { display: block }", "<p>Leeds</p>"),
            ("@media screen { p { display: none } } p { font-family: Lora }", "<p>Leeds</p>"),
            ("p { font-family: Lora }", "<p>2019 年から東京</p>"),
        ):
            with self.subTest(css + body):
                self.assertEqual(asked(css, body), [("Lora",)])

    def test_every_src_of_a_font_face_is_read_and_each_rule_stands_by_itself(self) -> None:
        css = """@font-face { font-family: Lora; src: url(a.eot); src: url("a.eot?#iefix"), url("a.woff2") }
                 @font-face { font-family: Lora; font-weight: 700; src: url(b.woff2) }"""
        regular, bold = fonts.styles([css]).faces
        self.assertEqual(regular.sources, ("url(a.eot)", 'url("a.eot?#iefix"), url("a.woff2")'))
        self.assertEqual((bold.family, bold.sources, bold.weights), ("Lora", ("url(b.woff2)",), (700, 700)))

    def test_text_has_the_style_and_the_weight_that_it_is_printed_in(self) -> None:
        for css, body, italic, weight in (
            ("", "<p>Leeds</p>", False, 400),
            ("", "<h1>Alex</h1>", False, 700),
            ("", "<p><em>Leeds</em></p>", True, 400),
            ("em { font-style: normal }", "<p><em>Leeds</em></p>", False, 400),
            ("p { font: italic 600 10pt/1.4 Lora }", "<p>Leeds</p>", True, 600),
            ("h1 { font: 13pt Lora }", "<h1>Alex</h1>", False, 400),
            ("h1 { font-weight: var(--w) } :root { --w: 500 }", "<h1>Alex</h1>", False, 500),
            ("", '<p style="font-weight: 300">Leeds</p>', False, 300),
        ):
            with self.subTest(css + body):
                page = fonts.Page(f"<style>body {{ font-family: Lora }} {css}</style><body>{body}</body>")
                self.assertEqual([(t.italic, t.weight) for t in fonts.texts(page)], [(italic, weight)])

    def test_the_rule_for_a_text_is_the_one_a_browser_takes(self) -> None:
        light, regular, bold = (fonts.Face("Lora", (), weights=(w, w)) for w in (300, 400, 700))
        italic, every = fonts.Face("Lora", (), italic=True), fonts.Face("Lora", (), weights=(100, 900))
        for faces, slanted, weight, taken in (
            ([regular, bold, italic], False, 400, regular),
            ([regular, bold, italic], False, 600, bold),
            ([regular, bold, italic], True, 700, italic),
            ([regular, bold], True, 400, regular),
            ([light, bold], False, 400, light),
            ([light, regular], False, 700, regular),
            ([regular, bold], False, 300, regular),
            ([every], False, 550, every),
        ):
            with self.subTest(slanted=slanted, weight=weight):
                self.assertEqual(fonts.taken(faces, slanted, weight), [taken])

    def test_what_is_only_for_a_screen_is_not_for_paper(self) -> None:
        for media, paper in (
            ("", True), ("print", True), ("all", True), ("screen, print", True), ("not screen", True),
            ("(min-width: 40em)", True), ("screen", False), ("only screen and (min-width: 40em)", False),
            ("not print", False), ("(prefers-color-scheme: dark)", False), ("speech, screen", False),
        ):  # fmt: skip
            with self.subTest(media):
                self.assertEqual(fonts.on_paper(media), paper)

    def test_code_is_set_in_the_browsers_own_font_unless_a_rule_says_otherwise(self) -> None:
        body = "<p>Ran <code>make</code></p>"
        self.assertEqual(asked("p { font-family: Lora }", body), [("Lora",), ("monospace",)])
        self.assertEqual(asked("p, code { font-family: Lora }", body), [("Lora",)])

    def test_broken_styles_are_read_as_far_as_they_go(self) -> None:
        for css in ("p { font-family: Lora", "} p { font-family: Lora }", "p { font-family: ; font-family: Lora }"):
            with self.subTest(css):
                self.assertIsInstance(asked(css, "<p>Leeds</p>"), list)
        self.assertEqual(asked("p { font-family: }", "<p>Leeds</p>"), [])


class WhatAPdfWasPrintedIn(unittest.TestCase):
    def test_the_fonts_of_a_pdf_from_chromium_are_read_and_those_of_no_pdf_are_none(self) -> None:
        self.assertIn("LiberationSans", {name for pdf in PDFS.glob("*.pdf") for name in fonts.printed(pdf)})
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(fonts.printed(Path(tmp) / "none.pdf"), [])
            pdf = Path(tmp) / "one.pdf"
            pdf.write_bytes(b"/FontName /AAAAAA+S#C3#B6hne-Buch /Flags 4 /FontName /BAAAAA+Inter/Flags 4")
            self.assertEqual(fonts.printed(pdf), ["Inter", "Söhne-Buch"])

    def test_a_font_is_named_as_people_write_it(self) -> None:
        for name, said in (
            ("LiberationSerif-Bold", "Liberation Serif"),
            ("DejaVuSans", "DejaVu Sans"),
            ("TimesNewRomanPSMT", "Times New Roman"),
            ("ArialMT", "Arial"),
        ):
            with self.subTest(name):
                self.assertEqual(fonts.shown(name), said)


class TheTwoCompared(unittest.TestCase):
    def test_a_font_that_was_not_printed_is_reported_with_what_was(self) -> None:
        printed = ["LiberationSerif", "LiberationSerif-Bold"]
        self.assertEqual(fonts.missing([("Söhne", "serif")], printed), [("Söhne", ["Liberation Serif"])])
        both = [("Söhne", "serif"), ("Arial",)]
        self.assertEqual(fonts.missing(both, [*printed, "LiberationSans"]), [("Söhne", ["Liberation Serif"])])

    def test_a_pdf_whose_fonts_cannot_be_read_says_nothing_of_any(self) -> None:
        self.assertEqual(fonts.missing([("Söhne", "serif")], []), [])

    def test_a_list_of_the_fonts_that_systems_ship_may_print_in_any_of_them(self) -> None:
        for first in ("Georgia", "Segoe UI", "Calibri", "Helvetica Neue", "Avenir Next", "Palatino Linotype"):
            with self.subTest(first):
                self.assertEqual(fonts.missing([(first, "Times New Roman", "serif")], ["LiberationSerif"]), [])

    def test_a_font_no_system_ships_is_missing_even_when_the_next_one_you_named_was_printed(self) -> None:
        brand = [("Söhne", "Helvetica", "Arial", "sans-serif")]
        self.assertEqual(fonts.missing(brand, ["LiberationSans"]), [("Söhne", ["Liberation Sans"])])
        body_too = [("Fraunces", "Arial"), ("Arial",)]
        self.assertEqual(fonts.missing(body_too, ["LiberationSans"]), [("Fraunces", ["Liberation Sans"])])
        loaded = frozenset(("Lora", "Lora-Regular"))
        self.assertEqual(fonts.missing([("Söhne", "Lora")], ["Lora-Regular"], loaded), [("Söhne", ["Lora"])])

    def test_a_font_whose_name_starts_with_that_of_a_loaded_one_is_found(self) -> None:
        both, loaded = [("Roboto", "sans-serif"), ("Roboto Mono", "monospace")], frozenset(("Roboto",))
        self.assertEqual(fonts.missing(both, ["Roboto-Regular", "RobotoMono-Regular"], loaded), [])
        self.assertEqual(
            fonts.missing(both, ["Roboto-Regular", "LiberationMono"], loaded), [("Roboto Mono", ["Liberation Mono"])]
        )

    def test_capitals_in_a_fonts_name_make_no_difference(self) -> None:
        self.assertEqual(fonts.missing([("brand sans",)], ["LiberationSerif"], frozenset(("Brand Sans",))), [])

    def test_a_heading_font_that_fell_back_to_the_font_of_the_text_is_still_missing(self) -> None:
        both = [("Fraunces", "sans-serif"), ("Arial", "sans-serif")]
        self.assertEqual(fonts.missing(both, ["LiberationSans", "LiberationSans-Bold"]), [("Fraunces", [])])

    def test_what_stands_for_the_font_or_leaves_the_choice_is_not_missing(self) -> None:
        for asks, printed in (
            ("Arial", "LiberationSans"),
            ("Helvetica Neue", "NimbusSans-Regular"),
            ("Times New Roman", "LiberationSerif-Bold"),
            ("Calibri", "Carlito"),
            ("system-ui", "NotoSans-Regular"),
            ("sans-serif", "DejaVuSans"),
            ("Söhne", "Soehne-Buch"),
            ("Source Sans 3", "SourceSans3-Regular"),
        ):
            with self.subTest(asks):
                self.assertEqual(fonts.missing([(asks,)], [printed]), [])

    def test_a_font_whose_file_calls_it_something_else_is_not_reported(self) -> None:
        self.assertEqual(fonts.missing([("Adobe Garamond Pro", "serif")], ["AGaramondPro-Regular"]), [])

    def test_a_font_the_page_loads_itself_accounts_for_what_it_printed(self) -> None:
        asks, printed = [("Brand", "serif"), ("Söhne", "serif")], ["LiberationSerif", "Lora-Regular"]
        self.assertEqual(fonts.missing(asks, printed, frozenset(("Brand", "Lora"))), [("Söhne", ["Liberation Serif"])])
