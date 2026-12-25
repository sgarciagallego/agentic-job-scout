"""Tests for pdf_properties.py: a PDF names you and not a browser, and its pages stay as they were."""

from __future__ import annotations

import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from rolecrawl import check_docs, fonts, pdf_properties, render, theme

from .support import CFG, browser_or_skip

PDFS = Path(__file__).parent / "pdfs"
CHROMIUM = sorted(PDFS.glob("chromium-*.pdf"))
DC = "{http://purl.org/dc/elements/1.1/}"
NAMES = {f"{DC}title": "title", f"{DC}creator": "author", "{http://www.aiim.org/pdfua/ns/id/}part": "PDF/UA"}


def small(info: bytes, link: bytes = b"") -> bytes:
    """A PDF of one page as Chromium lays one out, with these properties and this link's address."""
    things = [
        b"<<" + info + b">>",
        b"<</Type /Catalog\n/Pages 3 0 R>>",
        b"<</Type /Pages\n/Count 1\n/Kids [4 0 R]>>",
        b"<</Type /Page\n/Parent 3 0 R\n/Annots [5 0 R]>>",
        b"<</Type /Annot\n/Subtype /Link\n/A <</Type /Action\n/S /URI\n/URI "
        + (link or b"(https://a.example)")
        + b">>>>",
        b"<</Length 27>>\nstream\n/URI (not a link) >> endobj \nendstream",
    ]
    out, table = bytearray(b"%PDF-1.4\n%\xd3\xeb\xe9\xe1\n"), b"0000000000 65535 f \n"
    for n, thing in enumerate(things, 1):
        table += b"%010d 00000 n \n" % len(out)
        out += b"%d 0 obj\n%s\nendobj\n" % (n, thing)
    start = len(out)
    out += b"xref\n0 %d\n%strailer\n<</Size %d\n/Root 2 0 R\n/Info 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (
        7,
        table,
        7,
        start,
    )
    return bytes(out)


def metadata(data: bytes) -> dict[str, str]:
    """What a PDF's metadata says, by the name of each element: its title, its author and the mark of PDF/UA."""
    found = re.search(rb"/Subtype /XML\n/Length (\d+)>>\nstream\n(.*?)\nendstream", data, re.DOTALL)
    assert found
    assert int(found[1]) == len(found[2])
    said = {}
    for element in ET.fromstring(found[2]).iter():  # noqa: S314 - written by the code under test
        words = "".join(element.itertext()).strip()
        if words and element.tag in NAMES:
            said[NAMES[element.tag]] = words
    return said


def link_texts(data: bytes) -> list[str]:
    return [bytes.fromhex(t.decode()).decode("utf-16") for t in re.findall(rb"/Contents <([0-9A-F]+)>", data)]


class Properties(unittest.TestCase):
    def test_a_pdf_names_you_and_no_browser(self) -> None:
        self.assertTrue(CHROMIUM)
        for pdf in CHROMIUM:
            with self.subTest(pdf.name):
                self.assertIn(b"HeadlessChrome", pdf.read_bytes())
                data = pdf_properties.finished(pdf.read_bytes(), "Zoë O'Brien & Co")
                self.assertNotIn(b"HeadlessChrome", data)
                self.assertNotIn(b"/Creator", data)
                self.assertIn(b"/Author <" + "\ufeffZoë O'Brien & Co".encode("utf-16-be").hex().upper().encode(), data)
                said = metadata(data)
                self.assertEqual(said["author"], "Zoë O'Brien & Co")
                self.assertTrue(said["title"])

    def test_its_pages_and_fonts_are_as_they_were_and_its_table_is_right(self) -> None:
        for pdf in CHROMIUM:
            with self.subTest(pdf.name), tempfile.TemporaryDirectory() as tmp:
                done = Path(tmp) / "a.pdf"
                done.write_bytes(pdf.read_bytes())
                self.assertTrue(pdf_properties.finish(done, "Alex Example"))
                self.assertEqual(check_docs.page_count(done), check_docs.page_count(pdf))
                self.assertEqual(fonts.printed(done), fonts.printed(pdf))
                self.assertEqual(check_docs.last_page_used(str(done)), check_docs.last_page_used(str(pdf)))
                before, _ = pdf_properties._objects(pdf.read_bytes())
                after, _ = pdf_properties._objects(done.read_bytes())  # which reads each object where the table says
                self.assertEqual(len(after), len(before) + 1)
                streams = [n for n, thing in before.items() if b"stream" in thing]
                self.assertEqual([after[n] for n in streams], [before[n] for n in streams])

    def test_a_link_says_where_it_goes(self) -> None:
        for address, said in (
            (b"(mailto:alex@example.org)", "alex@example.org"),
            (b"(https://alex.example/)", "alex.example"),
            (b"(https://alex.example/my%20work\\(1\\))", "alex.example/my work(1)"),
            (b"(tel:+441134960142)", "+441134960142"),
            (b"(https://alex.example/Contents/1)", "alex.example/Contents/1"),
        ):
            with self.subTest(said):
                data = pdf_properties.finished(small(b"/Title (CV)", address), "Alex")
                self.assertEqual(link_texts(data), [said])
                self.assertIn(b"/URI (not a link) >> endobj ", data)

    def test_a_title_in_any_writing_is_kept(self) -> None:
        hexadecimal = b"/Title <" + "\ufeffZoë, CV (株式会社)".encode("utf-16-be").hex().encode() + b">"
        for info, title in (
            (hexadecimal, "Zoë, CV (株式会社)"),
            (b"/Title (Alex, CV \\(Tom \\& Co\\)\\041)", "Alex, CV (Tom & Co)!"),
            (b"/Producer (Skia)", ""),
        ):
            with self.subTest(title):
                data = pdf_properties.finished(small(info), "Alex")
                self.assertEqual(metadata(data).get("title", ""), title)
                self.assertIn(info, data)

    def test_the_mark_of_an_accessible_pdf_is_only_for_a_page_like_those_that_a_checker_passed(self) -> None:
        top = f'<html lang="en"><head><title>CV</title><style>{theme.MARK.format("clear")}</style></head>'
        plain = f"{top}<h1>Alex</h1><h2>Work</h2><h3>Engineer</h3><h2>More</h2>"
        for page, follows in (
            (plain, True),
            (f'{plain}<img class="logo" src="a.svg" alt="Alex">', True),
            (f'{plain}<img class="logo" src="a.svg" alt="">', False),
            (plain.replace(' lang="en"', ""), False),
            (plain.replace('"en"', '" "'), False),
            (plain.replace("<title>CV</title>", ""), False),
            (plain.replace("<title>CV</title>", "<title> </title>"), False),
            (f'{plain}<img src="chart.png" alt="A chart">', False),
            (f"{plain}<h4>Skipped</h4>", False),
            (plain.replace("h1", "h2"), False),
            (f"{plain}<table><tr><td>1</td></tr></table>", False),
            (f"{plain}<figure><p>1</p></figure>", False),
            (f"{plain}<pre>1</pre>", False),
            (plain.replace(theme.MARK.format("clear"), "h1 { color: teal }"), False),
            ("", False),
        ):
            with self.subTest(page[-60:]):
                self.assertEqual(pdf_properties.follows(page), follows)

    def test_a_link_that_cannot_be_described_takes_the_mark_away(self) -> None:
        for link, marked in ((b"", 1), (b"null", 0)):
            for accessible in (True, False):
                data = pdf_properties.finished(small(b"/Title (CV)", link), "Alex", accessible)
                self.assertEqual(metadata(data).get("PDF/UA"), "1" if marked and accessible else None)

    def test_with_no_name_given_no_author_is_invented(self) -> None:
        data = pdf_properties.finished(small(b"/Title (CV)"), "")
        self.assertNotIn(b"/Author", data)
        self.assertNotIn("author", metadata(data))

    def test_a_pdf_it_cannot_follow_is_left_as_it_is(self) -> None:
        plain = small(b"/Title (CV)")
        done = pdf_properties.finished(plain, "Alex")
        for why, data in (
            ("object streams", (PDFS / "object-streams.pdf").read_bytes()),
            ("no PDF", b"no PDF"),
            ("cut short", plain[:-60]),
            ("a table that is wrong", plain.replace(b"%PDF-1.4\n", b"%PDF-1.4\n\n")),
            ("changed since it was printed", plain.replace(b"/Size 7", b"/Size 7\n/Prev 10")),
            ("metadata already", done),
        ):
            with self.subTest(why), tempfile.TemporaryDirectory() as tmp:
                pdf = Path(tmp) / "a.pdf"
                pdf.write_bytes(data)
                self.assertFalse(pdf_properties.finish(pdf, "Alex"))
                self.assertEqual(pdf.read_bytes(), data)


class PrintedForReal(unittest.TestCase):
    def test_what_is_printed_has_your_name_and_only_a_theme_has_the_mark(self) -> None:
        browser_or_skip(self)
        body = '<h1>Alex</h1><p><a href="mailto:alex@example.org">Write to me</a></p><h2>Work</h2><p>Some.</p>'
        with tempfile.TemporaryDirectory() as tmp:
            master = Path(tmp) / "Master CV.html"
            for look, css in (("theme", ""), ("own styles", "<style>h1 { color: teal }</style>")):
                with self.subTest(look):
                    page = f'<!doctype html><html lang="en"><head><title>Alex, CV</title>{css}</head><body>{body}</body></html>'
                    master.write_text(page, encoding="utf-8")
                    cfg = CFG | {
                        "master_cv_path": master,
                        "secrets_file": "",
                        "applicant_name": "Alex Example",
                        "look_set": (),
                    }
                    cv = Path(tmp) / "cv.html"
                    cv.write_text(theme.dressed(page, cfg, page), encoding="utf-8")
                    data = render.to_pdf(cv, cfg).read_bytes()
                    self.assertNotIn(b"HeadlessChrome", data)
                    self.assertEqual(link_texts(data), ["alex@example.org"])
                    said = metadata(data)
                    self.assertEqual(said["title"], "Alex, CV")
                    self.assertEqual(said.get("PDF/UA"), "1" if look == "theme" else None)
