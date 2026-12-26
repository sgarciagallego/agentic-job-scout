"""Tests for check_look.py: what did not load in a CV or letter is said, with what to do about it."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import check_docs, check_look, draft, fonts, pdf_pages, render

from .support import CFG, browser_or_skip
from .test_typefaces import made

HEAD = '<!doctype html>\n<html lang="en">\n<head>\n<title>CV</title>\n{}</head>\n<body>\n'
CONTACT = (
    '<h1>Alex Example</h1>\n<p class="contact">Leeds • <a href="mailto:alex@example.org">alex@example.org</a></p>\n'
)
BODY = "<h2>Summary</h2>\n<p>Frontend engineer.</p>\n<h2>Education</h2>\n<p>A course.</p>\n</body>\n</html>\n"
LETTER = {"greeting": "Dear Sam,", "paragraphs": ["I build calm software."], "sign_off": "Kind regards,"}
WOFF2 = b"wOF2 and the rest"


class LookCase(unittest.TestCase):
    """A master CV in a folder of its own, drafted from with the AI's part stood in for."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name) / "Profile"
        (self.profile / "fonts").mkdir(parents=True)
        self.docs = Path(tmp.name) / "Acme"
        self.docs.mkdir()
        self.master = self.profile / "Master CV.html"
        self.cfg: dict[str, Any] = CFG | {"master_cv_path": self.master, "secrets_file": "", "applicant_name": "Alex"}

    def warnings(self, head: str = "", contact: str = CONTACT, fonts: str = "ArialMT", body: str = BODY) -> list[str]:
        """What `check` warns of for a CV and letter drafted from this master CV and printed in these fonts."""
        self.master.write_text(HEAD.format(head) + contact + body, encoding="utf-8")
        cv, letter = self.docs / "Alex - Acme.html", self.docs / "Alex - Cover letter (Acme).html"
        tailored = draft.master_parts(self.cfg)[1].split("</body>")[0]
        cv.write_text(draft.cv_html(self.cfg, "Acme", tailored), encoding="utf-8")
        letter.write_text(draft.letter_html(self.cfg, "Acme", LETTER), encoding="utf-8")
        for page in (cv, letter):
            page.with_suffix(".pdf").write_bytes(b" ".join(b"/FontName /AAAAAA+%s" % f.encode() for f in fonts.split()))
        with (
            mock.patch.object(pdf_pages, "pdf", return_value=(1, "I build calm software.")),
            mock.patch.object(check_docs, "check_folder", return_value={}),
            mock.patch.object(check_docs, "PROSE", None),
            mock.patch.dict(check_docs._cfg, {**self.cfg, "doc_bans": [], "right_to_work": ""}),
        ):
            bad, warn = check_docs.check(self.docs, (cv, letter))
        self.assertEqual(bad, [])
        return warn


class WhatDidNotLoad(LookCase):
    def test_a_font_from_a_web_address_is_named_once_for_both_documents_with_what_to_do(self) -> None:
        link = '<link href="https://fonts.googleapis.com/css2?family=Fraunces:wght@600&family=Lora" rel="stylesheet">\n'
        css = "<style>body { font-family: Lora, serif } h1 { font-family: Fraunces, serif }</style>\n"
        found = self.warnings(link + css, fonts="LiberationSerif")
        self.assertEqual(len(found), 2, found)
        for font, said in zip(("Fraunces", "Lora"), found, strict=True):
            self.assertTrue(
                said.startswith(f"CV and cover letter: Master CV.html asks fonts.googleapis.com for {font}.")
            )
            self.assertIn(str(self.profile / "fonts"), said)
            self.assertIn("@font-face", said)

    def test_a_font_that_both_documents_miss_is_named_once_when_only_one_of_them_misses_another(self) -> None:
        link = '<link href="https://fonts.googleapis.com/css2?family=Lora&family=Inter" rel="stylesheet">\n'
        css = "<style>body { font-family: Lora, serif } h2 { font-family: Inter, serif }</style>\n"
        found = self.warnings(link + css, fonts="LiberationSerif")
        self.assertEqual([w.split(".html")[0] for w in found], ["CV and cover letter: Master CV", "CV: Master CV"])

    def test_a_second_font_is_not_named_when_the_first_was_printed(self) -> None:
        link = '<link href="https://fonts.googleapis.com/css2?family=Lora" rel="stylesheet">\n'
        css = "<style>body { font-family: Georgia, Lora, serif }</style>\n"
        self.assertEqual(self.warnings(link + css, fonts="Gelasio-Regular"), [])

    def test_an_icon_font_from_a_web_address_is_named_as_its_icons_print_as_words(self) -> None:
        link = '<link href="https://fonts.googleapis.com/icon?family=Material+Icons" rel="stylesheet">\n'
        icon = '<p><span class="material-icons">phone</span> 0113 496 0142</p>\n'
        found = self.warnings(link, contact=CONTACT + icon)
        self.assertEqual(len(found), 1, found)
        self.assertIn("asks fonts.googleapis.com for Material Icons.", found[0])
        self.assertEqual(self.warnings(link), [])

    def test_what_is_not_for_paper_is_not_named(self) -> None:
        for head, contact in (
            ('<link rel="stylesheet" href="screen.css" media="screen">', ""),
            ('<link rel="alternate stylesheet" href="dark.css">', ""),
            ('<style media="screen">h1 { background: url(a.png) }</style>', ""),
            ('<style>@import url("screen.css") screen;</style>', ""),
            ("<style>@media screen { h1 { background: url(a.png) } }</style>", ""),
            ("<style>@media print { .web { display: none } }</style>", '<img class="web" src="a.png" alt="">'),
            ("<style>.web { display: none; background: url(a.png) }</style>", '<p class="web">Print this</p>'),
            ("<style>.old { background: url(a.png) }</style>", ""),
            ("", '<p hidden style="background: url(a.png)">Print this</p>'),
        ):
            with self.subTest(head + contact):
                self.assertEqual(self.warnings(head, contact=CONTACT + contact), [])

    def test_a_font_from_a_web_address_that_was_printed_all_the_same_is_not_named(self) -> None:
        link = '<link href="https://fonts.googleapis.com/css2?family=lora:wght@400;700&family={}" rel="stylesheet">\n'
        css = "<style>body {{ font-family: Lora, {}, serif }}</style>\n"
        self.assertEqual(self.warnings(link.format("Inter") + css.format("Arial"), fonts="Lora-Regular"), [])
        found = self.warnings(link.format("Inter") + css.format("Inter"), fonts="LiberationSerif")
        self.assertEqual(len(found), 2, found)
        found = self.warnings(link.format("Inter") + css.format("Georgia"), fonts="Georgia")
        self.assertEqual(len(found), 1, found)
        self.assertIn("googleapis.com for lora. Printing is offline", found[0])

    def test_an_import_and_a_style_sheet_of_its_own_are_named(self) -> None:
        lora = "body { font-family: Lora }</style>"
        for head, said in (
            (
                f'<style>@import url("https://fonts.example/css?family=Lora:wght@400;700");{lora}',
                "asks fonts.example for Lora",
            ),
            (
                f"<style>@import url(https://fonts.example/css?family=Inter:wght@400;700&family=Lora);{lora}",
                "asks fonts.example for Lora",
            ),
            ("<style>@import 'https://use.example/kit.css';</style>", "asks use.example for a style sheet"),
            ('<link rel="stylesheet" href="cv.css">', "loads cv.css, and a separate style sheet is not read"),
            ('<style>@import "cv.css";</style>', "loads cv.css, and a separate style sheet is not read"),
        ):
            with self.subTest(head):
                self.assertIn(said, "\n".join(self.warnings(head)))

    def test_a_message_that_needs_css_says_where_to_read_how(self) -> None:
        for head in (
            '<link rel="stylesheet" href="https://fonts.example/css?family=Lora"><style>p { font-family: Lora }</style>',
            "<style>p { font-family: Lora }</style>",
            '<link rel="stylesheet" href="cv.css">',
        ):
            with self.subTest(head):
                found = self.warnings(head, fonts="LiberationSerif")
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].endswith("your-own-css.md#its-fonts-images-and-layout."), found)

    def face(self, name: str) -> str:
        return f'<style>@font-face {{ font-family: "Brand"; src: url("{name}") }} h1 {{ font-family: Brand }}</style>'

    def test_a_font_file_that_cannot_be_used_is_named_with_what_is_there(self) -> None:
        (self.profile / "fonts" / "Lora-Regular.woff2").write_bytes(WOFF2)
        (self.profile / "fonts" / "Page.woff2").write_bytes(b"<!doctype html>")
        (self.profile / "fonts" / "old.eot").write_bytes(b"LP")
        for name, said in (
            ("fonts/Lora.ttf", "there is no such file. "),
            (
                "fonts/Lora.ttf",
                "has Lora-Regular.woff2, Page.woff2. Name one of those, put the file there, or take the line out.",
            ),
            ("FONTS/lora-regular.woff2", "There is fonts/Lora-Regular.woff2, and capitals count: write it that way."),
            ("type/Lora.woff2", "There is no folder "),
            ("type/Lora.woff2", " either. Make it and put the file there, or take the line out."),
            ("fonts/Page.woff2", "that file is no font"),
            ("fonts/old.eot", "a kind of file that is not used. For a font, use .woff2, .woff, .ttf or .otf."),
            ("../Lora.woff2", "outside its own folder"),
            ("/home/alex/Lora.woff2", "a path that only works on this computer"),
            ("file:///home/alex/Lora.woff2", "a path that only works on this computer"),
            ("https://cdn.example/Lora.woff2", "asks cdn.example for a font"),
        ):
            with self.subTest(name):
                if name.startswith("FONTS") and (self.profile / "FONTS").is_dir():
                    continue  # a disk that takes both for the same, as macOS and Windows have
                found = self.warnings(self.face(name), fonts="LiberationSerif")
                self.assertEqual(len(found), 1, found)
                self.assertIn(said, found[0])

    def test_a_font_with_one_file_that_loads_is_fine(self) -> None:
        (self.profile / "fonts" / "Brand Sans.woff2").write_bytes(WOFF2)
        for src in ("fonts/Brand Sans.woff2", "fonts/Brand%20Sans.woff2", "./fonts/Brand Sans.woff2"):
            with self.subTest(src):
                self.assertEqual(self.warnings(self.face(src), fonts="BrandSans-Bold"), [])
        both = (
            '<style>@font-face { font-family: Brand; src: url("fonts/a.eot"), url("fonts/Brand Sans.woff2") }</style>'
        )
        self.assertEqual(self.warnings(both), [])

    def test_the_two_src_lines_of_a_font_kit_are_one_font(self) -> None:
        (self.profile / "fonts" / "brand.woff2").write_bytes(WOFF2)
        kit = """<style>@font-face { font-family: 'brand sans'; src: url('fonts/brand.eot');
            src: url('fonts/brand.eot?#iefix') format('embedded-opentype'), url('fonts/brand.woff2') format('woff2') }
            body { font-family: 'Brand Sans', serif }</style>"""
        self.assertEqual(self.warnings(kit, fonts="BrandSans-Regular"), [])

    def test_a_bold_file_that_is_not_there_is_named_beside_a_regular_one_that_is(self) -> None:
        (self.profile / "fonts" / "Lora-Regular.woff2").write_bytes(WOFF2)
        css = """<style>@font-face { font-family: Lora; src: url("fonts/Lora-Regular.woff2") }
            @font-face { font-family: Lora; font-weight: 700; src: url("fonts/Lora-Bold.woff2") }
            body { font-family: Lora }</style>"""
        found = self.warnings(css, fonts="Lora-Regular")
        self.assertEqual(len(found), 1, found)
        self.assertIn("names fonts/Lora-Bold.woff2, and there is no such file.", found[0])

    def test_a_font_rule_that_no_text_uses_is_not_named(self) -> None:
        (self.profile / "fonts" / "Lora-Regular.woff2").write_bytes(WOFF2)
        regular = '@font-face { font-family: Lora; src: url("fonts/Lora-Regular.woff2") }'
        text = "body, h1, h2 { font-family: Lora; font-weight: 400 }"
        for name, face in (
            ("an italic", '@font-face { font-family: Lora; font-style: italic; src: url("fonts/Lora-Italic.woff2") }'),
            ("a bold", '@font-face { font-family: Lora; font-weight: bold; src: url("fonts/Lora-Bold.woff2") }'),
            ("another font", '@font-face { font-family: Inter; src: url("fonts/Inter.woff2") }'),
            (
                "another alphabet",
                '@font-face { font-family: Lora; src: url("fonts/Lora-Cyrillic.woff2"); unicode-range: U+0400-045F }',
            ),
        ):
            with self.subTest(name):
                self.assertEqual(self.warnings(f"<style>{face} {regular} {text}</style>", fonts="Lora-Regular"), [])
        italic = '@font-face { font-family: Lora; font-style: italic; src: url("fonts/Lora-Italic.woff2") }'
        found = self.warnings(f"<style>{italic} {regular} {text} p {{ font-style: italic }}</style>", fonts="Lora")
        self.assertEqual(len(found), 1, found)
        self.assertIn("names fonts/Lora-Italic.woff2", found[0])

    def test_an_image_that_is_not_there_is_named(self) -> None:
        found = self.warnings(contact='<img src="logo.svg" alt="">\n' + CONTACT)
        self.assertEqual(len(found), 1, found)
        self.assertIn("Master CV.html names logo.svg, and there is no such file.", found[0])
        (self.profile / "logo.svg").write_text("<svg/>", encoding="utf-8")
        for src in ("logo.svg", " logo.svg "):
            self.assertEqual(self.warnings(contact=f'<img src="{src}" alt="">\n' + CONTACT), [])
        self.assertIn(
            "asks x.example for an image", self.warnings("<style>h1 { background: url(//x.example/a.png) }</style>")[0]
        )

    def test_what_is_commented_out_or_only_linked_to_is_not_named(self) -> None:
        head = '<!-- <link rel="stylesheet" href="cv.css"> -->\n<link rel="preconnect" href="https://fonts.example">\n'
        head += "<style>/* @import 'cv.css'; h1 { background: url(a.png) } */ h1 { color: black }</style>"
        self.assertEqual(
            self.warnings(head, contact=CONTACT + '<p><a href="https://alex.example">alex.example</a></p>'), []
        )

    def test_a_font_that_is_not_installed_is_named_with_what_was_printed(self) -> None:
        css = '<style>body { font-family: "Söhne", serif }</style>'
        found = self.warnings(css, fonts="LiberationSerif LiberationSerif-Bold")
        self.assertEqual(len(found), 1, found)
        self.assertIn("asks for the font Söhne, and it was printed in Liberation Serif", found[0])
        self.assertEqual(self.warnings(css, fonts="Soehne-Buch"), [])

    def test_with_no_master_cv_there_is_nothing_to_say(self) -> None:
        page = self.docs / "Alex - Cover letter (Acme).html"
        page.write_text("<style>body { font-family: Lora }</style><p>Dear Sam,</p>", encoding="utf-8")
        self.assertEqual(check_look.check({"Cover letter": page}, self.cfg | {"master_cv_path": None}), [])


class TheSettings(LookCase):
    """What the look that is set in config.toml names and cannot have."""

    def test_a_font_that_is_set_and_not_found_is_named_by_its_setting(self) -> None:
        self.cfg |= {"heading_font": "Lora", "look_set": ("heading_font",)}
        found = self.warnings(fonts="PublicSans-Regular PublicSans-Bold")
        self.assertEqual(len(found), 1, found)
        self.assertIn("heading_font is Lora, and it was printed in Public Sans, as Lora was not found.", found[0])
        self.assertIn(str(self.profile / "fonts"), found[0])
        self.assertTrue(found[0].endswith("your-cv.md#use-your-font."), found)

    def test_a_font_that_is_set_and_printed_is_not_named(self) -> None:
        for given, printed in (("Lora", "Lora-Regular PublicSans-Regular"), ("Arial", "LiberationSans PublicSans")):
            with self.subTest(given):
                self.cfg |= {"heading_font": given, "look_set": ("heading_font",)}
                self.assertEqual(self.warnings(fonts=printed), [])

    def test_a_theme_that_was_printed_in_its_own_fonts_has_nothing_to_say(self) -> None:
        for name, font in (("clear", "PublicSans"), ("classic", "Newsreader"), ("banner", "PublicSans")):
            with self.subTest(name):
                self.cfg |= {"theme": name, "look_set": ("theme",)}
                self.assertEqual(self.warnings(fonts=f"{font}-Regular {font}-Bold"), [])

    def test_a_logo_that_is_gone_is_named_by_its_setting(self) -> None:
        self.cfg |= {"logo": "logo.svg", "look_set": ("logo",)}
        found = self.warnings(fonts="PublicSans-Regular")
        self.assertEqual(len(found), 1, found)
        self.assertIn("logo in config.toml names logo.svg, and there is no such file.", found[0])

    def test_a_logo_that_a_saved_draft_was_made_with_is_named_when_it_is_gone(self) -> None:
        (self.profile / "new.svg").write_text("<svg/>", encoding="utf-8")
        self.cfg |= {"logo": "old.svg", "look_set": ("logo",)}
        self.warnings(fonts="PublicSans-Regular")
        page = self.docs / "Alex - Acme.html"
        self.cfg["logo"] = "new.svg"
        found = check_look.check({"CV": page}, self.cfg)
        self.assertEqual(len(found), 1, found)
        self.assertIn("CV: the page names old.svg, and there is no such file.", found[0])

    def test_a_photo_where_official_advice_is_against_one_is_a_warning_before_the_ai_is_paid(self) -> None:
        (self.profile / "me.jpg").write_bytes(b"\xff\xd8\xff")
        self.master.write_text(HEAD.format("") + CONTACT + BODY, encoding="utf-8")
        for country, photo, warned in (
            ("United States", "me.jpg", True),
            ("Canada", "me.jpg", True),
            ("Germany", "me.jpg", False),
            ("Canada", "", False),
        ):
            with self.subTest(country, photo=photo), mock.patch.object(render, "to_pdf"):
                self.cfg |= {"country": country, "photo": photo, "look_set": ("photo",)}
                stop, warnings = check_look.before_drafting(self.cfg, *draft.master_parts(self.cfg))
                self.assertEqual(stop, "")
                self.assertEqual(any(f"photo is set, and country is {country}." in w for w in warnings), warned)

    def test_a_font_whose_maker_does_not_let_a_document_carry_it_is_named(self) -> None:
        (self.profile / "fonts" / "b.ttf").write_bytes(made("Brand Sans", allowed=2))
        css = '<style>@font-face { font-family: Brand; src: url("fonts/b.ttf") } h1 { font-family: Brand }</style>'
        self.cfg |= {"heading_font": "Brand Sans"}
        for head, given in (("", ("heading_font",)), (css, ())):
            with self.subTest(given=given):
                self.cfg["look_set"] = given
                found = self.warnings(head, fonts="BrandSans PublicSans-Regular")
                self.assertEqual(len(found), 1, found)
                self.assertIn("without its maker's permission, and a PDF carries its fonts.", found[0])

    def test_settings_that_do_nothing_are_named_before_the_ai_is_paid(self) -> None:
        self.cfg |= {"theme": "banner", "look_set": ("theme",)}
        self.master.write_text(HEAD.format("<style>h1 { color: teal }</style>") + CONTACT + BODY, encoding="utf-8")
        with mock.patch.object(render, "to_pdf"):
            stop, warnings = check_look.before_drafting(self.cfg, *draft.master_parts(self.cfg))
        self.assertEqual(stop, "")
        self.assertIn("so theme does nothing", "".join(warnings))

    def test_a_font_that_is_set_and_not_there_is_named_before_the_ai_is_paid(self) -> None:
        self.cfg |= {"heading_font": "Lora", "look_set": ("heading_font",)}
        self.master.write_text(HEAD.format("") + CONTACT + BODY, encoding="utf-8")
        with (
            mock.patch.object(render, "to_pdf"),
            mock.patch.object(fonts, "printed", return_value=["PublicSans-Regular", "PublicSans-Bold"]),
        ):
            _, warnings = check_look.before_drafting(self.cfg, *draft.master_parts(self.cfg))
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("heading_font is Lora, and it was printed in Public Sans", warnings[0])

    def test_a_date_some_days_old_is_named_until_you_change_it(self) -> None:
        self.cfg["locale"] = "en-GB"
        line = '<p class="date"><time datetime="2026-12-01">{}</time></p>'
        for shown, today, said in (
            ("1 December 2026", 3, ""),
            ("1 December 2026", 4, "Cover letter: dated 1 December 2026, 3 days ago. Change it if you send it today."),
            ("6 December 2026", 6, ""),
            ("early in December", 9, ""),
        ):
            with self.subTest(shown, today=today):
                found = check_look.old_date(line.format(shown), self.cfg, date(2026, 12, today))
                self.assertEqual("".join(found), said)
        self.assertEqual(check_look.old_date("<p>Dear Sam,</p>", self.cfg), [])
        self.assertEqual(check_look.old_date(line.format("x").replace("12-01", "13-41"), self.cfg), [])


class HowToReply(LookCase):
    def test_a_letter_that_lost_your_contact_details_to_a_heading_says_so(self) -> None:
        found = self.warnings(contact=CONTACT.replace("</h1>\n", "</h1>\n<h2>Frontend engineer</h2>\n"))
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("Cover letter: it has no email address or phone number."), found)
        self.assertIn("above the first <h2> of Master CV.html", found[0])
        self.assertTrue(found[0].endswith("your-own-css.md#its-fonts-images-and-layout."), found)

    def test_a_phone_number_is_enough_and_a_master_cv_with_neither_is_left_alone(self) -> None:
        phone = "<h1>Alex</h1>\n<p>0113 496 0142</p>\n<h2>Contact</h2>\n<p>alex@example.org</p>\n"
        self.assertEqual(self.warnings(contact=phone), [])
        self.assertEqual(self.warnings(contact="<h1>Alex</h1>\n<h2>Work</h2>\n<p>2016 - 2018, 2019 - 2021</p>\n"), [])


SIDE = '<div class="page">\n<aside>\n' + CONTACT + "<h2>Skills</h2>\n<p>CSS</p>\n</aside>\n<main>\n"


class ABoxAroundTheCv(LookCase):
    def test_a_box_that_closes_before_a_later_section_is_found_and_one_around_everything_is_not(self) -> None:
        page = HEAD.format("")
        for master, box in (
            (page + SIDE + BODY.replace("</body>", "</main></div></body>"), "aside"),
            (page + "<header>" + CONTACT + "<h2>Engineer</h2></header>" + BODY, "header"),
            (page + '<div class="page">' + CONTACT + BODY.replace("</body>", "</div></body>"), ""),
            (page + "<header>" + CONTACT + "</header><main>" + BODY.replace("</body>", "</main></body>"), ""),
            (page + CONTACT.replace("</p>", "") + BODY, ""),
            (page + CONTACT + BODY, ""),
        ):
            with self.subTest(master):
                self.assertEqual(check_look.box_around(master), box)

    def before(self, pages: dict[str, int | None], master: str = "") -> tuple[str, list[str]]:
        """Why a draft from this side-by-side master CV is stopped, or what is warned of, when its prints have these pages."""
        side = SIDE + BODY.replace("</body>", "</main></div></body>")
        yours = "<style>.page { display: grid; }</style>"
        self.master.write_text(HEAD.format(yours) + (master or side), encoding="utf-8")
        printed = {self.master.stem: "as-drafted", f"alone {self.master.stem}": "alone"}
        with (
            mock.patch.object(render, "to_pdf"),
            mock.patch.object(pdf_pages, "page_count", side_effect=lambda pdf: pages[printed[pdf.stem]]),
        ):
            return check_look.before_drafting(self.cfg, *draft.master_parts(self.cfg))

    def test_a_browser_that_prints_nothing_stops_it_under_the_name_of_your_cv(self) -> None:
        self.master.write_text(HEAD.format("") + CONTACT + BODY, encoding="utf-8")
        with (
            mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "")),
            mock.patch.object(render, "browser", return_value="/usr/bin/chromium"),
            self.assertRaises(render.RenderError) as stop,
        ):
            check_look.before_drafting(self.cfg, *draft.master_parts(self.cfg))
        self.assertIn(f"the browser made no PDF of {self.master.name}. Try again.", str(stop.exception))

    def test_a_cv_that_would_print_inside_a_side_column_is_stopped_with_the_reason(self) -> None:
        self.cfg["cv_pages"] = 2
        stop, _ = self.before({"as-drafted": 3, "alone": 2})
        self.assertIn("Master CV.html opens a box (<aside>) above its first section", stop)
        self.assertIn("3 pages in place of 2", stop)
        self.assertTrue(stop.endswith("your-own-css.md#its-fonts-images-and-layout."), stop)

    def test_a_box_that_a_draft_may_still_fit_in_is_a_warning_and_stops_nothing(self) -> None:
        self.cfg["cv_pages"] = 2
        header = "<header>" + CONTACT + "<h2>Engineer</h2></header>" + BODY
        for master, inside, alone in (("", 2, 1), (header, 2, 1), ("", 6, 4), (header, 3, 3)):
            with self.subTest(inside=inside, alone=alone):
                stop, warnings = self.before({"as-drafted": inside, "alone": alone}, master)
                self.assertEqual(stop, "")
                boxes = [w for w in warnings if "opens a box" in w]
                self.assertEqual(len(boxes), int(inside > alone), warnings)
                self.assertEqual(["one column" in w for w in boxes], [not master] * len(boxes))

    def test_a_box_that_changes_nothing_or_pages_that_cannot_be_counted_stop_no_draft(self) -> None:
        self.assertEqual(self.before({"as-drafted": 2, "alone": 2})[0], "")
        self.assertEqual(self.before({"as-drafted": None, "alone": 2})[0], "")


class PrintedForReal(LookCase):
    def test_a_font_that_this_computer_does_not_have_is_found_out_by_printing(self) -> None:
        browser_or_skip(self)
        css = "<style>body { font-family: 'No Such Font', serif } h1 { font-family: serif }</style>"
        self.master.write_text(HEAD.format(css) + CONTACT + BODY, encoding="utf-8")
        stop, warnings = check_look.before_drafting(self.cfg, *draft.master_parts(self.cfg))
        self.assertEqual(stop, "")
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("asks for the font No Such Font", warnings[0])
