"""The CV you have, read into lines, and Evidence.md started from it."""

from __future__ import annotations

import contextlib
import subprocess
import tempfile
import time
import unittest
import zipfile
from collections.abc import Mapping
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape

from rolecrawl import cv

from .support import in_the_container

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
STRICT = 'xmlns:w="http://purl.oclc.org/ooxml/wordprocessingml/main"'
MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
ODF = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"'
)
FILLER = [f"Line {n} of a CV that has quite enough words in it to be read." for n in range(4)]


def p(text: str, style: str = "", properties: str = "") -> str:
    """A paragraph of a Word file."""
    named = f'<w:pStyle w:val="{style}"/>' if style else ""
    return f"<w:p><w:pPr>{named}{properties}</w:pPr><w:r><w:t>{escape(text)}</w:t></w:r></w:p>"


STYLES = (
    f"<w:styles {W}>"
    '<w:style w:styleId="berschrift1"><w:name w:val="heading 1"/></w:style>'
    '<w:style w:styleId="Titre2"><w:name w:val="heading 2"/></w:style>'
    '<w:style w:styleId="Titel"><w:name w:val="Title"/></w:style>'
    '<w:style w:styleId="Punkt"><w:name w:val="Mine"/><w:pPr><w:numPr><w:numId w:val="3"/></w:numPr></w:pPr></w:style>'
    "</w:styles>"
)


class Files(unittest.TestCase):
    """Makes the files a person could give."""

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def zipped(self, name: str, parts: Mapping[str, str | bytes]) -> Path:
        path = self.folder / name
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for part, data in parts.items():
                z.writestr(part, data)
        return path

    def docx(self, body: str, namespace: str = W, filler: bool = True, **more: str) -> Path:
        body += "".join(p(line) for line in FILLER) if filler else ""
        main = f"<w:document {namespace} {MC}><w:body>{body}</w:body></w:document>"
        parts = {"[Content_Types].xml": "<Types/>", "word/document.xml": main, "word/styles.xml": STYLES}
        return self.zipped("CV.docx", parts | {f"word/{k}.xml": v for k, v in more.items()})

    def odt(self, body: str, styles: str = "", **more: str | bytes) -> Path:
        body += "".join(f"<text:p>{line}</text:p>" for line in FILLER)
        content = f"<office:document-content {ODF}>{styles}<office:body><office:text>{body}</office:text></office:body></office:document-content>"
        return self.zipped(
            "CV.odt", {"mimetype": "application/vnd.oasis.opendocument.text", "content.xml": content, **more}
        )

    def file(self, name: str, data: str | bytes) -> Path:
        path = self.folder / name
        path.write_bytes(data.encode() if isinstance(data, str) else data)
        return path

    def read(self, path: Path) -> list[str]:
        """The lines read, without the ones that only make the file long enough."""
        return [line for line in cv.read(path) if line not in FILLER]

    def refused(self, path: Path) -> str:
        with self.assertRaises(cv.UnreadableError) as stop:
            cv.read(path)
        return str(stop.exception)


class WordFiles(Files):
    def test_headings_lists_and_tables_keep_their_shape_and_their_words(self) -> None:
        cell = "<w:tc>{}</w:tc>".format
        table = f"<w:tbl><w:tr>{cell(p('English'))}{cell(p('C2'))}</w:tr></w:tbl>"
        columns = f"<w:tbl><w:tr>{cell(p('Skills', 'Titre2') + p('Go'))}{cell(p('Work', 'Titre2') + p('Acme'))}</w:tr></w:tbl>"
        body = (
            p("Lena Hartmann", "Titel")
            + p("Berufserfahrung", "berschrift1")
            + p("Cut latency & cost", "Punkt")
            + p("Led 4 people", properties='<w:numPr><w:numId w:val="1"/></w:numPr>')
            + p("No list any more", "Punkt", '<w:numPr><w:numId w:val="0"/></w:numPr>')
            + table
            + columns
        )
        for namespace in (W, STRICT):
            self.assertEqual(
                self.read(self.docx(body, namespace)),
                [
                    "## Lena Hartmann", "", "## Berufserfahrung", "- Cut latency & cost", "- Led 4 people",
                    "No list any more", "English | C2", "", "### Skills", "Go", "", "### Work", "Acme",
                ],
            )  # fmt: skip

    def test_what_the_page_does_not_show_is_left_out_and_a_text_box_is_read_once(self) -> None:
        run = "<w:r>{}</w:r>".format
        box = f"<w:txbxContent>{p('Python, Go')}</w:txbxContent>"
        body = (
            "<w:p>"
            + run("<w:t>Backend </w:t><w:tab/><w:t>2019</w:t><w:noBreakHyphen/><w:t>2021</w:t>")
            + f"<w:del>{run('<w:delText>Frontend</w:delText>')}</w:del>"
            + run("<w:rPr><w:vanish/></w:rPr><w:t>hidden</w:t>")
            + run('<w:rPr><w:vanish w:val="0"/></w:rPr><w:t> shown</w:t>')
            + run("<w:instrText>PAGE</w:instrText>")
            + run(
                f"<mc:AlternateContent><mc:Choice>{box}</mc:Choice><mc:Fallback>{box}</mc:Fallback></mc:AlternateContent>"
            )
            + "</w:p>"
        )
        self.assertEqual(self.read(self.docx(body)), ["Backend | 2019-2021 shown", "Python, Go"])

    def test_the_header_where_a_template_keeps_the_name_comes_first_and_once(self) -> None:
        header, footer = f"<w:hdr {W}>{p('Lena Hartmann')}</w:hdr>", f"<w:ftr {W}>{p('Berlin')}{p('Work')}</w:ftr>"
        path = self.docx(p("Work"), header1=header, header2=header, footer1=footer)
        self.assertEqual(cv.read(path), ["Lena Hartmann", "Work", *FILLER, "Berlin"])

    def test_a_heading_stays_one_when_it_is_numbered_or_taken_out_of_a_list(self) -> None:
        for number in ("0", "4"):
            listed = f'<w:numPr><w:numId w:val="{number}"/></w:numPr>'
            self.assertEqual(self.read(self.docx(p("Skills", "Titre2", listed)))[0], "### Skills")

    def test_a_heading_of_an_opendocument_file_is_known_by_the_style_it_was_made_from(self) -> None:
        style = '<style:style style:name="{}" style:parent-style-name="{}"/>'.format
        styles = f"<office:automatic-styles>{style('P1', 'Heading_20_1')}{style('P2', 'Text_20_body')}</office:automatic-styles>"
        body = '<text:p text:style-name="{}">{}</text:p>'.format
        path = self.odt(body("P1", "Lena") + body("P2", "Berlin") + body("Title", "CV"), styles=styles)
        self.assertEqual([line for line in self.read(path) if line], ["## Lena", "Berlin", "## CV"])

    def test_the_main_part_is_found_under_another_name(self) -> None:
        link = '<Relationship Type="http://x/officeDocument" Target="/word/document2.xml"/>'
        main = f"<w:document {W}><w:body>{''.join(map(p, FILLER))}</w:body></w:document>"
        parts = {
            "[Content_Types].xml": "",
            "_rels/.rels": f"<Relationships>{link}</Relationships>",
            "word/document2.xml": main,
        }
        self.assertEqual(cv.read(self.zipped("CV.docx", parts)), FILLER)

    def test_an_opendocument_file_is_read_the_same_way(self) -> None:
        cell = "<table:table-cell><text:p>{}</text:p></table:table-cell>".format
        body = (
            '<text:h text:outline-level="1">Experience</text:h><text:h text:outline-level="2">Acme</text:h>'
            '<text:p>Built<text:s text:c="1"/>the <text:span>API</text:span> for<text:line-break/>300 shops</text:p>'
            "<text:list><text:list-item><text:p>Led 4 people</text:p></text:list-item></text:list>"
            f"<table:table><table:table-row>{cell('English')}{cell('C2')}</table:table-row></table:table>"
            "<text:tracked-changes><text:p>gone</text:p></text:tracked-changes>"
        )
        self.assertEqual(
            self.read(self.odt(body)),
            ["## Experience", "", "### Acme", "Built the API for", "300 shops", "- Led 4 people", "English | C2"],
        )


class HostileFiles(Files):
    """A file can come from anywhere. Each of these ends in a sentence, at once and in little memory."""

    def test_a_part_that_unpacks_to_far_more_than_a_cv_is_refused(self) -> None:
        bomb = f"<w:document {W}><w:body>{' ' * (cv.PART_MOST + 10)}</w:body></w:document>"
        path = self.docx("")
        with zipfile.ZipFile(path, "a", zipfile.ZIP_DEFLATED) as z, contextlib.suppress(UserWarning):
            z.writestr("word/header1.xml", bomb)
        self.assertLess(path.stat().st_size, 100_000)
        self.assertEqual(self.refused(path), cv.TOO_MUCH)

    def test_entities_that_grow_are_refused_before_they_do(self) -> None:
        levels = "".join(f'<!ENTITY a{n} "{f"&a{n - 1};" * 10}">' for n in range(1, 9))
        bomb = f'<!DOCTYPE d [<!ENTITY a0 "aaaaaaaaaa">{levels}]><w:document {W}><w:body><w:p>&a8;</w:p></w:body></w:document>'
        path = self.zipped("CV.docx", {"[Content_Types].xml": "", "word/document.xml": bomb})
        started = time.process_time()
        self.assertEqual(self.refused(path), cv.DAMAGED)
        self.assertLess(time.process_time() - started, 2)

    def test_a_file_of_the_computers_own_is_never_read_through_an_entity(self) -> None:
        secret = self.file("secret.txt", "the secret word " * 20)
        doc = f'<!DOCTYPE d [<!ENTITY x SYSTEM "{secret.as_uri()}">]><w:document {W}><w:body><w:p><w:r><w:t>&x;</w:t></w:r></w:p></w:body></w:document>'
        self.assertEqual(
            self.refused(self.zipped("CV.docx", {"[Content_Types].xml": "", "word/document.xml": doc})), cv.DAMAGED
        )

    def test_a_tree_nested_too_deep_is_refused(self) -> None:
        self.assertEqual(self.refused(self.docx("<w:sdt>" * 50_000 + "</w:sdt>" * 50_000)), cv.DAMAGED)

    def test_a_damaged_or_renamed_file_is_refused_by_what_it_holds(self) -> None:
        whole = self.docx("").read_bytes()
        sheet = self.zipped("sheet.zip", {"[Content_Types].xml": "", "xl/workbook.xml": ""}).read_bytes()
        pages = self.zipped("pages.zip", {"Index/Document.iwa": ""}).read_bytes()
        png = b"\x89PNG\r\n\x1a\n" + b"\0" * 50
        for name, data, said in (
            ("half.docx", whole[: len(whole) // 2], cv.DAMAGED),
            ("empty.zip.docx", b"PK\x05\x06" + b"\0" * 18, "is damaged, or is not what its name says"),
            ("CV.docx", sheet, "is damaged, or is not what its name says"),
            ("CV.xlsx", sheet, "cannot read .xlsx files"),
            ("CV.docx", pages, "cannot read Pages files"),
            ("CV.pages", pages, "cannot read Pages files"),
            ("CV.docx", png, "This is a picture"),
            ("CV.pdf", b"\xff\xd8\xff\xe0", "This is a picture"),
            ("CV.docx", b"{\\rtf1 hello}", "cannot read .rtf files. Open it, save it as .docx"),
            ("CV.doc", cv.OLD_WORD + b"\0" * 600, "cannot read .doc files. Open it, save it as .docx"),
            ("CV.docx", cv.OLD_WORD + "EncryptedPackage".encode("utf-16-le"), "has a password"),
            ("CV.tex", b"% mine\n\\documentclass{article}", "Give the PDF"),
            ("CV.gdoc", b'{"url": "https://docs.google.com/open?id=1"}', "only a link to a Google Doc"),
            ("CV", b"\x00\x01\x02" * 40, "cannot read this kind of files"),
            ("CV.txt", ("José " * 40).encode("latin-1"), "another encoding"),
            ("CV.txt", b"", "only 0 words"),
        ):
            with self.subTest(name, data=data[:12]):
                self.assertIn(said, self.refused(self.file(name, data)))

    def test_a_word_file_that_lacks_its_parts_is_called_damaged_and_never_unreadable_by_kind(self) -> None:
        for name in ("CV.docx", "CV.odt"):
            with self.subTest(name):
                self.assertEqual(self.refused(self.zipped(name, {"word/document.xml": "<w/>"})), cv.DAMAGED)
        bare = {"mimetype": "application/vnd.oasis.opendocument.text"}  # what an .odt says it is, without its text
        self.assertEqual(self.refused(self.zipped("CV.odt", bare)), cv.DAMAGED)
        for data in (b"\0" * 600, b"\xff\xf0\x9f" * 200):  # a disk's empty blocks, and bytes that are no text
            for name in ("CV.docx", "CV.odt"):
                with self.subTest(name, data=data[:3]):
                    self.assertEqual(self.refused(self.file(name, data)), cv.DAMAGED)
        self.assertIn("cannot read .zip files", self.refused(self.zipped("CV.zip", {"notes.txt": "x"})))

    def test_a_password_is_named_whichever_way_the_file_keeps_it(self) -> None:
        manifest = "<manifest><encryption-data/></manifest>"
        self.assertEqual(self.refused(self.odt("", **{"META-INF/manifest.xml": manifest})), cv.PASSWORD)
        locked = bytearray(self.docx("").read_bytes())
        for at in (locked.find(b"PK\x03\x04") + 6, locked.find(b"PK\x01\x02") + 8):
            locked[at] |= 1
        self.assertEqual(self.refused(self.file("CV.docx", bytes(locked))), cv.PASSWORD)

    def test_in_the_container_the_cv_goes_in_the_profile_folder_and_its_name_is_enough(self) -> None:
        self.assertIn("drag the file onto this window", self.refused(self.folder / "gone.docx"))
        self.assertEqual(cv.place("cv.docx"), "cv.docx")
        with in_the_container("/profile"):
            said = self.refused(self.folder / "gone.docx")
            for typed, path in (("cv.docx", "/profile/cv.docx"), ("'My CV.pdf' ", "/profile/My CV.pdf"), ("", "")):
                self.assertEqual(cv.place(typed), path)
            self.assertEqual(cv.place("/vault/cv.docx"), "/vault/cv.docx")
        self.assertIn("put it in the profile folder beside compose.yaml, and give its name", said)
        self.assertNotIn("drag", said)

    def test_a_folder_a_missing_file_and_a_book_are_refused(self) -> None:
        self.assertIn("is a folder", self.refused(self.folder))
        self.assertIn("There is no file at", self.refused(self.folder / "gone.docx"))
        self.assertIn("holds 12,000 words", self.refused(self.file("CV.txt", "word " * 12_000)))
        with mock.patch.object(cv, "FILE_MOST", 10):
            self.assertEqual(self.refused(self.file("CV.txt", "word " * 40)), cv.TOO_MUCH)


def pdf(pages: list[list[str]]) -> bytes:
    """A small PDF with these lines on its pages, or with none, as a scan has."""
    streams = [
        "BT /F1 11 Tf 50 800 Td 14 TL " + " ".join(f"({line}) Tj T*" for line in lines) + " ET" for lines in pages
    ]
    first = 4
    kids = " ".join(f"{first + 2 * n} 0 R" for n in range(len(pages)))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for n, stream in enumerate(streams):
        page = f"/MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {first + 2 * n + 1} 0 R"
        objects += [
            f"<< /Type /Page /Parent 2 0 R {page} >>",
            f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        ]
    out, at = "%PDF-1.4\n", []
    for n, text in enumerate(objects, 1):
        at.append(len(out))
        out += f"{n} 0 obj\n{text}\nendobj\n"
    table = "".join(f"{offset:010d} 00000 n \n" for offset in at)
    size = len(objects) + 1
    end = f"xref\n0 {size}\n0000000000 65535 f \n{table}trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF"
    return (out + end).encode("latin-1")


class PdfFiles(Files):
    def test_without_poppler_it_says_so_and_offers_the_word_file(self) -> None:
        path = self.file("CV.pdf", pdf([FILLER]))
        with (
            mock.patch("rolecrawl.files.program_path", return_value=None),
            self.assertRaises(cv.NoPopplerError) as stop,
        ):
            cv.read(path)
        self.assertIn("Or give the Word file", str(stop.exception))

    @unittest.skipUnless(cv._poppler(), "needs poppler")
    def test_a_pdf_is_read_without_its_page_numbers_and_a_scan_is_named(self) -> None:
        path = self.file("CV.pdf", pdf([["Lena Hartmann", *FILLER, "Page 1 of 2"], ["Education 2017", "- 2 -"]]))
        self.assertEqual(self.read(path), ["Lena Hartmann", "", "Education 2017"])
        self.assertEqual(self.refused(self.file("scan.pdf", pdf([[]]))), cv.SCAN)
        self.assertIn("more than 40 pages", self.refused(self.file("book.pdf", pdf([FILLER] * 80))))
        self.assertEqual(self.refused(self.file("CV.docx", b"%PDF-1.4 nothing more")), cv.DAMAGED)

    def test_a_password_and_a_program_that_hangs_end_in_a_sentence(self) -> None:
        path = self.file("CV.pdf", pdf([FILLER]))
        locked = subprocess.CompletedProcess([], 1, "", "Command Line Error: Incorrect password")
        with mock.patch("rolecrawl.cv._poppler", return_value="/usr/bin/pdftotext"):
            with mock.patch("rolecrawl.cv.subprocess.run", return_value=locked):
                self.assertEqual(self.refused(path), cv.PASSWORD)
            with mock.patch("rolecrawl.cv.subprocess.run", side_effect=subprocess.TimeoutExpired("pdftotext", 60)):
                self.assertEqual(self.refused(path), cv.DAMAGED)

    def test_another_program_of_that_name_is_not_taken_for_poppler(self) -> None:
        path = self.file("CV.pdf", pdf([FILLER]))
        gits = subprocess.CompletedProcess([], 0, "", "pdftotext version 4.00\nCopyright 1996-2017 Glyph & Cog, LLC\n")
        hangs = subprocess.TimeoutExpired("pdftotext", 60)
        with mock.patch("rolecrawl.files.program_path", return_value=r"C:\Program Files\Git\mingw64\bin\pdftotext.exe"):
            for said in ([gits], hangs):
                with (
                    self.subTest(said=said),
                    mock.patch("rolecrawl.cv.subprocess.run", side_effect=said) as run,
                    self.assertRaises(cv.NoPopplerError),
                ):
                    cv.read(path)
                self.assertEqual(run.call_args.args[0][1:], ["-v"])


class PlainFiles(Files):
    def test_a_web_page_is_read_as_it_is_shown(self) -> None:
        page = (
            "<!doctype html><html><head><title>CV</title><style>p {}</style></head><body><h1>Lena <b>Hartmann</b></h1>"
            "<h3>Acme</h3><ul><li><p>Cut latency\n by 40&nbsp;%</p></li><li>Led 4 people</li></ul><script>x()</script>"
            f"<p>{'</p><p>'.join(FILLER)}</p></body></html>"
        )
        read = ["## Lena Hartmann", "", "### Acme", "- Cut latency by 40 %", "- Led 4 people"]
        for name in ("CV.html", "CV.txt"):  # told by what it holds
            self.assertEqual(
                [line for line in self.read(self.file(name, page)) if line], [line for line in read if line]
            )
        old = page.replace("<title>", '<meta charset="iso-8859-1"><title>').replace("Lena", "José").encode("latin-1")
        self.assertIn("## José Hartmann", self.read(self.file("CV.html", old)))

    def test_a_table_of_a_web_page_keeps_its_rows_and_a_page_may_leave_out_the_end_of_its_head(self) -> None:
        page = (
            "<html><head><title>CV</title><body><table><tr><td>Languages</td><td>Go, Python</td></tr>"
            f"<tr><td><p>Berlin</p></td><td><h2>Work</h2></td></tr></table><p>{'</p><p>'.join(FILLER)}</p>"
        )
        read = [line for line in self.read(self.file("CV.html", page)) if line]
        self.assertEqual(read, ["Languages | Go, Python", "Berlin", "## Work"])

    def test_a_text_file_keeps_its_words_and_loses_what_nobody_sees(self) -> None:
        body = "\n".join(FILLER)
        for typed, read in (
            ("\u2022 Led 4 people", "- Led 4 people"),
            ("\uf0b7\tLed 4 people", "- Led 4 people"),
            ("\u2013 Led 4 people", "- Led 4 people"),
            ("Certi\ufb01ed, o\ufb03ce", "Certified, office"),
            ("Jose\u0301 Mun\u0303oz", "José Muñoz"),
            ("soft\u00adware \u200beng\u200bineer", "software engineer"),
            ("\u202bعنوان\u202c", "عنوان"),  # right to left: the letters, without the marks
            ("نرم\u200cافزار", "نرم\u200cافزار"),  # this one spells a Persian word
            ("Developer      2019 to 2021", "Developer | 2019 to 2021"),
            ("-5 % cost", "-5 % cost"),
        ):
            for encoding in ("utf-8", "utf-8-sig", "utf-16"):
                with self.subTest(typed, encoding=encoding):
                    self.assertEqual(self.read(self.file("CV.txt", f"{typed}\n{body}".encode(encoding))), [read])


class ContactDetails(unittest.TestCase):
    def left(self, line: str) -> tuple[str, list[str]]:
        lines, found = cv.without_contact([line])
        return "".join(lines), found

    def test_an_email_address_a_phone_number_and_a_street_are_left_out_and_the_town_stays(self) -> None:
        for line, kept, found in (
            ("Hauptstra\u00dfe 12, 10115 Berlin", "Berlin", ["street"]),
            ("Karl-Marx-Str. 5a | 12043 Berlin | +49 170 1234567 | lena@example.org", "Berlin", cv.KINDS),
            ("12 High Street, Leeds LS1 4AB", "Leeds", ["street"]),
            ("Flat 3, 12b St John's Road, Bristol, BS1 2AB, UK", "Bristol, UK", ["street"]),
            ("350 5th Avenue, New York, NY 10118", "New York, NY", ["street"]),
            ("416-555-0142 | sam@example.ca | Toronto, ON", "Toronto, ON", ["email", "phone"]),
            ("612 345 678 \u00b7 maria@example.es \u00b7 Valencia", "Valencia", ["email", "phone"]),
            ("C/ Alcal\u00e1, 12, 3\u00ba B, 28009 Madrid", "Madrid", ["street"]),
            ("12 bis rue de la Paix, 75002 Paris", "Paris", ["street"]),
            ("Rua das Flores, n.\u00ba 12, 1200-195 Lisboa", "Lisboa", ["street"]),
            ("ul. Prosta 5/7, 00-838 Warszawa", "Warszawa", ["street"]),
            ("Keizersgracht 12, 1015 CX Amsterdam", "Amsterdam", ["street"]),
            ("Storgatan 3, 211 42 Malm\u00f6", "Malm\u00f6", ["street"]),
            ("Tel.: 0341 / 123 45 67", "", ["phone"]),
            ("Phone: (416) 555-0142", "", ["phone"]),
            ("- Email: jo@example.com", "", ["email"]),
            ("Engineer, Berlin. jo@example.com, github.com/jo", "Engineer, Berlin. github.com/jo", ["email"]),
        ):
            with self.subTest(line):
                self.assertEqual(self.left(line), (kept, found))

    def test_dates_figures_and_versions_are_no_contact_details(self) -> None:
        for line in (
            "Senior Developer | Jan 2019 \u2013 Dec 2021",
            "01/2017 \u2013 03/2020",
            "2017-2019, 2020-2022",
            "Served 120 000 000 users in 30 countries",
            "Cut costs by 1,200,000 EUR a year",
            "Python 3.12, Django 5.1, 2 years",
            "ISO 27001, ISO 9001:2015",
            "Certificate 0123-4567-8901 (2019)",
            "Led 3 teams across 12 countries on the way to launch",
        ):
            with self.subTest(line):
                self.assertEqual(self.left(line), (line, []))

    def test_a_run_of_letters_as_long_as_a_book_takes_no_time(self) -> None:
        for line in ("1" * 60_000, "a." * 30_000 + "@", "A" * 60_000, "A.'" * 20_000, "-" * 60_000, " " * 60_000 + "x"):
            with self.subTest(line[:6]):
                started = time.process_time()
                tidy = "".join(cv._tidy([line]))
                self.assertEqual(self.left(tidy), (tidy, []))
                self.assertLess(time.process_time() - started, 2)

    def test_a_street_far_from_how_to_reach_you_is_part_of_the_work(self) -> None:
        lines = [f"Line {n}" for n in range(30)]
        lines[25] = "Fitted the shop at 12 High Street, Leeds"
        self.assertEqual(cv.without_contact(lines), (lines, []))
        lines[27] = "jo@example.com"
        self.assertEqual(cv.without_contact(lines)[1], ["email", "street"])


class StartingTheEvidence(unittest.TestCase):
    def test_it_holds_every_line_of_the_cv_and_an_empty_section_for_the_gaps(self) -> None:
        text = cv.evidence(["## Work", "- Led 4 people"], "Lena CV.docx")
        self.assertTrue(text.startswith("# Evidence\n\nThis file began as Lena CV.docx, word for word."))
        self.assertIn("\n## Work\n- Led 4 people\n\n## Known gaps\n", text)


class WhatACvSays(unittest.TestCase):
    """The name, the job titles and the town that setup offers from a CV: right, or none at all."""

    def test_your_name_is_the_line_that_is_surely_one(self) -> None:
        for lines, name in (
            (["Curriculum Vitae", "# Marta Ruiz Soler", "Nurse"], "Marta Ruiz Soler"),
            (["LENA VON DER HEIDE"], "Lena Von Der Heide"),
            (["Lena von der Heide"], "Lena von der Heide"),
            (["Jean-Luc O'Neil"], "Jean-Luc O'Neil"),
            (["Senior Software Engineer", "About me", "I build things."], ""),
            (["Marta", "marta@example.com"], ""),
            ([], ""),
        ):
            with self.subTest(lines):
                self.assertEqual(cv.name(lines), name)

    def test_job_titles_come_from_lines_that_hold_one_and_never_from_a_sentence(self) -> None:
        lines = [
            "## Experience",
            "Senior Data Engineer, Acme, 2020 to now",
            "Staff Nurse | Clinic | 2015 to 2019",
            "Data Engineer at Bolt",
            "- Trained a Junior Developer",
            "I worked as a Project Manager for two years at a large hospital in the north of the country.",
            "Lecturer",
            "Baker",
        ]
        self.assertEqual(cv.titles(lines), ["Data Engineer", "Nurse", "Lecturer"])
        self.assertEqual(cv.titles(["Enfermera de cuidados intensivos"]), [])

    def test_the_town_is_one_it_knows_or_one_beside_its_postcode(self) -> None:
        for line, town in (
            ("Calle Mayor 14, 46001 Valencia", "Valencia"),
            ("5 High Street, Leeds LS1 4AB", "Leeds"),
            ("Austin, TX 78701", "Austin"),
            ("Karl-Heine-Str. 12, 04229 Leipzig", "Leipzig"),
            ("I like Leipzigers", ""),
        ):
            with self.subTest(line):
                self.assertEqual(cv.town(["A Name", line], []), town)
        self.assertEqual(cv.town(["A Name", "Berlin, Germany"], ["Munich", "Berlin"]), "Berlin")
