"""Reads the CV you already have, and starts Evidence.md from it word for word (decision 0050).

A Word, OpenDocument, HTML, text or PDF file is read on this computer, with no AI. What kind of file it is comes from
what it holds, never from its name. A file can come from anywhere, so each part is read up to a limit, and one that
cannot be read ends in a sentence that says what to give instead (UnreadableError).
"""

from __future__ import annotations

import re
import subprocess
import unicodedata
import zipfile
import zlib
from collections.abc import Callable, Iterable, Iterator
from contextlib import suppress
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath

# Untrusted XML, as in sources.py: ElementTree fetches nothing, and _Tree refuses the entities a small file can grow by.
from xml.etree import ElementTree as ET

from . import files, systems, ui

FILE_MOST = 50_000_000  # bytes: a CV with photographs in it is a few million
PART_MOST = 20_000_000  # bytes of one part of a Word or OpenDocument file, once unpacked
PAGES_MOST = 40
WORDS_MOST = 10_000  # every advert is rated against all of them
WORDS_LEAST = 30
PDF_SECONDS = 60

GIVE = "Save your CV as Word (.docx) or PDF, and give that file."
# What begins a file that is no CV this can read, and what to say. The first that fits counts.
NOT_READ: tuple[tuple[bytes, str], ...] = (
    (b"{\\rtf", "rolecrawl cannot read .rtf files. Open it, save it as .docx, and give that file."),
    (b"\x89PNG", "This is a picture, with no text in it. Give the Word file or the PDF instead."),
    (b"\xff\xd8\xff", "This is a picture, with no text in it. Give the Word file or the PDF instead."),
    (b"GIF8", "This is a picture, with no text in it. Give the Word file or the PDF instead."),
)
OLD_WORD = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # a .doc, and the wrapping of a .docx that has a password
PAGES_FILE = "rolecrawl cannot read Pages files. In Pages, choose File, Export To, Word, and give that file."
GOOGLE_DOC = (
    "This is only a link to a Google Doc. In Google Docs, choose File, Download, Microsoft Word, and give that file."
)
PASSWORD = "This file has a password. Save a copy without one, and give that."  # noqa: S105 - a sentence, no password
DAMAGED = f"This file is damaged, or is not what its name says. {GIVE}"
TOO_MUCH = "This file holds far more than a CV does. Give the CV on its own."
SCAN = "This PDF is a picture of a page, with no text in it. Give the Word file instead."


class UnreadableError(ValueError):
    """A file that is no CV rolecrawl can read. The message says why, and what to give instead."""


class NoPopplerError(UnreadableError):
    """A PDF, where the program that reads one is not installed."""


def read(path: Path) -> list[str]:
    """The lines of the CV in `path`, in its own words: "## " starts a heading and "- " an item of a list."""
    lines = "\n".join(_tidy(_reader(path)(path))).strip().split("\n")
    if (count := words(lines)) > WORDS_MOST:
        raise UnreadableError(
            f"This file holds {count:,} words, and every advert is rated against all of them. {TOO_MUCH}"
        )
    if count < WORDS_LEAST:
        raise UnreadableError(f"This file holds only {count} words. Give your whole CV.")
    return lines


def words(lines: Iterable[str]) -> int:
    """How many words the lines hold."""
    return sum(bool(re.search(r"\w", word)) for line in lines for word in line.split())


def place(typed: str) -> str:
    """The path of the CV that was given. In the container, a name alone is one in /profile, where setup says to put it."""
    name = typed.strip().strip("'\"")
    return f"/profile/{name}" if systems.in_image() and name and "/" not in name else typed


def _reader(path: Path) -> Callable[[Path], Iterable[str]]:
    """What reads this file, by its first bytes, or UnreadableError."""
    if path.suffix.lower() == ".pages":  # a folder on some disks
        raise UnreadableError(PAGES_FILE)
    if path.is_dir():
        raise UnreadableError(f"{ui.short(path)} is a folder. Give the file of your CV.")
    if not path.is_file():
        put = "put it in the profile folder beside compose.yaml, and give its name, such as cv.docx"
        how = put if systems.in_image() else "drag the file onto this window"
        raise UnreadableError(f"There is no file at {ui.short(path)}. Check the name, or {how}.")
    if path.stat().st_size > FILE_MOST:
        raise UnreadableError(TOO_MUCH)
    with path.open("rb") as f:
        head = f.read(4096)
    start = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    if b"%PDF-" in head[:1024]:
        return _pdf
    if head.startswith(b"PK"):
        return _zipped
    if head.startswith(OLD_WORD):
        locked = "EncryptedPackage".encode("utf-16-le") in path.read_bytes()
        raise UnreadableError(PASSWORD if locked else NOT_READ[0][1].replace(".rtf", ".doc"))
    if said := next((said for magic, said in NOT_READ if start.startswith(magic)), ""):
        raise UnreadableError(said)
    if re.search(rb"^\s*\\documentclass", head, re.M):
        raise UnreadableError("This is LaTeX. Give the PDF that it makes.")
    if path.suffix.lower() == ".gdoc":
        raise UnreadableError(GOOGLE_DOC)
    if path.suffix.lower() in (".html", ".htm", ".xhtml") or re.match(rb"<(?:!doctype\s+html|html)\b", start, re.I):
        return _html
    return _text


# ---------- Word and OpenDocument: XML in a zip ----------


class _Tree(ET.TreeBuilder):
    """Refuses a document type, which no CV has: the entities one declares can make a small file fill the memory."""

    def doctype(self, *_: str | None) -> None:
        raise UnreadableError(DAMAGED)


def _zipped(path: Path) -> list[str]:
    """The lines of a Word or OpenDocument file."""
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if any(i.flag_bits & 1 for i in z.infolist()):
                raise UnreadableError(PASSWORD)
            if "[Content_Types].xml" in names and any(n.startswith("word/") for n in names):
                return _word(z)
            if "mimetype" in names and _part(z, "mimetype").startswith(b"application/vnd.oasis.opendocument.text"):
                return _open_document(z)
            if "Index/Document.iwa" in names:
                raise UnreadableError(PAGES_FILE)
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, NotImplementedError, ET.ParseError) as e:
        raise UnreadableError(DAMAGED) from e  # RuntimeError covers a tree nested too deep to walk
    raise _not_read(path)


def _not_read(path: Path) -> UnreadableError:
    """The refusal of a file that holds nothing rolecrawl reads. A .docx or .odt is damaged: its kind is one it reads."""
    if path.suffix.lower() in (".docx", ".odt"):
        return UnreadableError(DAMAGED)
    return UnreadableError(f"rolecrawl cannot read {path.suffix or 'this kind of'} files. {GIVE}")


def _part(archive: zipfile.ZipFile, name: str) -> bytes:
    """One part of the file, unpacked up to PART_MOST: what the zip says of its size may be untrue.

    Never ZipFile.read, which unpacks up to 2 GB of a part before it cuts it to the size the zip gives.
    """
    with archive.open(name) as f:
        data = f.read(PART_MOST + 1)
    if len(data) > PART_MOST:
        raise UnreadableError(TOO_MUCH)
    return data


def _xml(z: zipfile.ZipFile, name: str) -> ET.Element:
    parser = ET.XMLParser(target=_Tree())  # noqa: S314 - see the import
    parser.feed(_part(z, name))
    root: ET.Element = parser.close()
    return root


def _name(node: ET.Element) -> str:
    """An element's name without its namespace, as Word has two for the same elements."""
    return node.tag.rpartition("}")[2]


def _attribute(node: ET.Element | None, name: str) -> str:
    """An attribute by its name without its namespace, or an empty string."""
    return next((v for k, v in node.items() if k.rpartition("}")[2] == name), "") if node is not None else ""


def _find(node: ET.Element, *path: str) -> ET.Element | None:
    """The element down a path of names, or None."""
    found: ET.Element | None = node
    for name in path:
        found = next((child for child in found if _name(child) == name), None) if found is not None else None
    return found


# Never shown on the page: deleted text, a field's code, and the second copy of a shape for older programs.
UNSHOWN = {"del", "delText", "moveFrom", "instrText", "Fallback", "tracked-changes", "annotation", "note", "sectPr"}


def _word(z: zipfile.ZipFile) -> list[str]:
    """The lines of a .docx: its header, where many templates keep the name, then its text and its footer."""
    main, names = "word/document.xml", z.namelist()
    if "_rels/.rels" in names:  # some programs call it word/document2.xml
        for link in _xml(z, "_rels/.rels"):
            if _attribute(link, "Type").endswith("/officeDocument"):
                main = _attribute(link, "Target").lstrip("/")
    if main not in names:
        raise UnreadableError(DAMAGED)
    styles: dict[str, str] = {}
    if (known := str(PurePosixPath(main).with_name("styles.xml"))) in names:
        for style in _xml(z, known):
            styles[_attribute(style, "styleId")] = _mark(
                _find(style, "pPr"), {}, _attribute(_find(style, "name"), "val")
            )
    around = {
        kind: sorted(n for n in names if re.fullmatch(rf"word/{kind}\d*\.xml", n)) for kind in ("header", "footer")
    }
    body = list(_blocks(_xml(z, main), styles))
    seen = set(body)
    top, bottom = (
        [line for name in around[kind] for line in _blocks(_xml(z, name), styles) if line not in seen]
        for kind in ("header", "footer")
    )
    return [*dict.fromkeys(top), *body, *dict.fromkeys(bottom)]


def _mark(properties: ET.Element | None, styles: dict[str, str], style: str = "") -> str:
    """What a paragraph starts with: "## " or "### " for a heading, "- " for an item of a list, or nothing."""
    listed = None
    if properties is not None:
        style = style or styles.get(_attribute(_find(properties, "pStyle"), "val"), "")
        if (level := _attribute(_find(properties, "outlineLvl"), "val")) and level.isdigit() and int(level) < 9:
            return "## " if level == "0" else "### "
        listed = _find(properties, "numPr")
    mark = style if style in ("## ", "### ", "- ") else _named(style)
    if listed is None or "#" in mark:  # a numbered heading is still a heading
        return mark
    return "" if _attribute(_find(listed, "numId"), "val") == "0" else "- "  # 0 takes it out of its style's list


def _named(style: str) -> str:
    """The mark a style's name stands for. Word and LibreOffice keep these names in English, whatever they show."""
    if m := re.fullmatch(r"title|heading (\d+)", style.lower()):
        return "## " if m[1] in (None, "1") else "### "
    return "- " if style.lower().startswith("list bullet") else ""


def _blocks(node: ET.Element, styles: dict[str, str]) -> Iterator[str]:
    """The paragraphs and tables under `node`, one line each, in the order they are read."""
    for child in node:
        name = _name(child)
        if name == "p":
            yield from _paragraph(child, styles)
        elif name in ("tr", "table-row"):
            yield from _row(child, styles)
        elif name == "h":
            yield from _paragraph(child, styles, "## " if _attribute(child, "outline-level") in ("", "1") else "### ")
        elif name == "list-item":
            yield from (line if line.startswith("- ") else f"- {line}" for line in _blocks(child, styles))
        elif name not in UNSHOWN:
            yield from _blocks(child, styles)


def _row(row: ET.Element, styles: dict[str, str]) -> Iterator[str]:
    """A table's row: on one line when each cell holds one, and else cell after cell, as in a page of two columns."""
    cells = [lines for cell in row if (lines := [line for line in _blocks(cell, styles) if line.strip()])]
    if all(len(lines) == 1 for lines in cells):
        yield " | ".join(line for (line,) in cells)
    else:
        for lines in cells:
            yield from lines


def _paragraph(node: ET.Element, styles: dict[str, str], mark: str = "") -> Iterator[str]:
    """A paragraph's lines, then those of the text boxes that hang from it."""
    boxes: list[str] = []
    text = _inline(node, styles, boxes)
    mark = mark or _mark(_find(node, "pPr"), styles) or styles.get(_attribute(node, "style-name"), "")
    lines = [line for line in text.split("\n") if line.strip()]
    yield from (f"{mark if n == 0 else ''}{line.strip()}" for n, line in enumerate(lines))
    yield from boxes


SIGNS = {"tab": "\t", "br": "\n", "cr": "\n", "line-break": "\n", "noBreakHyphen": "-"}


def _inline(node: ET.Element, styles: dict[str, str], boxes: list[str]) -> str:
    """The text in a paragraph as the page shows it. The lines of a text box go to `boxes`."""
    out = [node.text or ""]
    for child in node:
        name = _name(child)
        hidden = _find(child, "rPr", "vanish")
        if name in ("txbxContent", "text-box"):
            boxes += _blocks(child, styles)
        elif name in SIGNS:
            out.append(SIGNS[name])
        elif name == "s":
            out.append(" " * min(int(_attribute(child, "c") or 1), 100))
        elif name not in UNSHOWN and (hidden is None or _attribute(hidden, "val") in ("0", "false")):
            out.append(_inline(child, styles, boxes))
        out.append(child.tail or "")
    return "".join(out)


def _open_document(z: zipfile.ZipFile) -> list[str]:
    """The lines of an .odt: its header, its text and its footer."""
    if b"encryption-data" in (_part(z, "META-INF/manifest.xml") if "META-INF/manifest.xml" in z.namelist() else b""):
        raise UnreadableError(PASSWORD)
    if "content.xml" not in z.namelist():
        raise UnreadableError(DAMAGED)
    content = _xml(z, "content.xml")
    parents = {_attribute(s, "name"): _attribute(s, "parent-style-name") for s in content.iter() if _name(s) == "style"}
    # A paragraph's own style has a name such as P1, and points to the one it was made from: Heading_20_1.
    styles = {name: _named((parents.get(name) or name).replace("_20_", " ")) for name in (*parents, "Title")}
    text = _find(content, "body", "text")
    body = list(_blocks(text, styles)) if text is not None else []
    around: dict[str, list[str]] = {"header": [], "footer": []}
    if "styles.xml" in z.namelist():
        for node in _xml(z, "styles.xml").iter():
            if _name(node) in around:
                around[_name(node)] += [line for line in _blocks(node, {}) if line not in body]
    return [*dict.fromkeys(around["header"]), *body, *dict.fromkeys(around["footer"])]


# ---------- PDF, HTML and text ----------


def _poppler() -> str | None:
    """Where poppler's pdftotext is, or None. The one that comes with Git for Windows runs a page's lines together."""
    if tool := files.program_path("pdftotext"):
        with suppress(OSError, subprocess.TimeoutExpired):
            done = subprocess.run(
                [tool, "-v"],
                capture_output=True, text=True, check=False, timeout=PDF_SECONDS, encoding="utf-8", errors="replace",
            )  # fmt: skip
            if "poppler" in f"{done.stdout}{done.stderr}".lower():
                return tool
    return None


def _pdf(path: Path) -> list[str]:
    """The lines of a PDF, from poppler's pdftotext, in the order it works out for columns."""
    tool = _poppler()
    if tool is None:
        raise NoPopplerError("Reading a PDF needs poppler, which is not installed. Or give the Word file.")
    try:
        done = subprocess.run(
            [tool, "-enc", "UTF-8", "-l", str(PAGES_MOST + 1), str(path), "-"],
            capture_output=True, text=True, check=False, timeout=PDF_SECONDS, encoding="utf-8", errors="replace",
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as e:
        raise UnreadableError(DAMAGED) from e
    if done.returncode:
        raise UnreadableError(PASSWORD if "password" in done.stderr.lower() else DAMAGED)
    pages = done.stdout.split("\f")
    if len(pages) > PAGES_MOST + 1:
        raise UnreadableError(f"This PDF has more than {PAGES_MOST} pages. {TOO_MUCH}")
    if words(pages) < WORDS_LEAST:
        raise UnreadableError(SCAN)
    out = []
    for page in pages:
        lines = page.strip().split("\n")
        numbered = {n for n in (0, len(lines) - 1) if PAGE_NUMBER.fullmatch(lines[n].strip())}
        out += ["", *(line for n, line in enumerate(lines) if n not in numbered)]
    return out


# "3", "Page 1 of 2", "Seite 2 von 3" and "- 2 -", which stand at the top or the foot of a page.
PAGE_NUMBER = re.compile(r"[-\u2013\s]*(?:[^\W\d]+\.?\s)?\d{1,2}(?:\s*(?:/|[^\W\d]{1,4})\s*\d{1,2})?[-\u2013\s]*")


class _Page(HTMLParser):
    """The text of an HTML page as lines, without what is never shown."""

    HIDDEN = ("head", "title", "style", "script", "template", "noscript", "svg")
    BREAKS = re.compile(
        "address|article|aside|blockquote|br|d[dlt]|div|fieldset|figcaption|figure|footer|form|h[1-6]|header|hr|li|main"
        "|nav|ol|p|pre|section|table|tr|ul"
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines = [""]
        self.hidden = ""

    def handle_starttag(self, tag: str, _attrs: list[tuple[str, str | None]]) -> None:
        if tag == "body":  # a page may leave </head> out
            self.hidden = ""
        if self.hidden:
            return
        if tag in self.HIDDEN:
            self.hidden = tag
        elif tag in ("td", "th"):  # the next cell of a row, unless this is the first
            self.lines[-1] += "\t" if self.lines[-1].strip() else ""
        elif self.BREAKS.fullmatch(tag):
            mark = (
                "- " if tag == "li" else "## " if tag in ("h1", "h2") else "### " if re.fullmatch("h[3-6]", tag) else ""
            )
            # A <p> just inside an <li> is still that item.
            self.lines += [] if not mark and self.lines[-1] in ("- ", "## ", "### ") else [mark]

    def handle_endtag(self, tag: str) -> None:
        if tag == self.hidden:
            self.hidden = ""
        elif self.BREAKS.fullmatch(tag) and not self.hidden:
            self.lines.append("")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.lines[-1] += re.sub(r"\s+", " ", data if self.lines[-1].strip() else data.lstrip())


def _html(path: Path) -> list[str]:
    """The lines of a web page."""
    page = _Page()
    page.feed(_decoded(path))
    page.close()
    return page.lines


def _text(path: Path) -> list[str]:
    """The lines of a text or Markdown file."""
    text = _decoded(path)
    if "\0" in text:
        raise _not_read(path)
    return text.splitlines()


def _decoded(path: Path) -> str:
    """The file's text, in UTF-8, in UTF-16 when it says so, or in the encoding a web page names."""
    data = path.read_bytes()
    named = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", data[:4096], re.I)
    encodings = ["utf-16"] if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ["utf-8-sig"]
    for encoding in [*encodings, *([named[1].decode()] if named else [])]:
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    if b"\0" in data or path.suffix.lower() in (".docx", ".odt"):
        raise _not_read(path)
    raise UnreadableError(
        "This file is saved in another encoding. Save it again as UTF-8, or give the Word file or the PDF."
    )


# ---------- the words themselves ----------

BULLET = re.compile(
    r"\s*(?:[-*\u2010-\u2015](?=\s)|[\u2022\u2023\u2043\u2219\u25aa-\u25ab\u25a0-\u25a1\u25b8\u25ba\u25c6\u25cb\u25cf\u25e6\u2756\u27a2\uf0a7\uf0b7\u00b7])\s*"
)
# Characters nobody sees: marks of direction, soft hyphens and zero-width spaces. The two joiners stay, as Persian and
# many Indian languages spell words with them. The private ones are the pictures of an icon font.
UNSEEN = re.compile(
    "[\x00-\x08\x0b\x0e-\x1f\x7f\u00ad\u200b\u200e\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\ufffd\ue000-\uf8ff]"
)
LIGATURES = re.compile("[\ufb00-\ufb06]")  # "fi" as one letter, which no advert writes


def _tidy(lines: Iterable[str]) -> Iterator[str]:
    """The lines without what no reader sees, with one mark for every kind of bullet and one empty line between parts."""
    empty = True
    for raw in lines:
        mark = next((m for m in ("### ", "## ", "- ") if raw.startswith(m)), "")
        text = raw.removeprefix(mark)
        if not mark and (m := BULLET.match(text)) and text[m.end() :].strip():
            mark, text = "- ", text[m.end() :]
        text = LIGATURES.sub(lambda m: unicodedata.normalize("NFKC", m[0]), UNSEEN.sub("", text))
        # A tab, or three spaces, sets two things apart: "Developer      2019 to 2021".
        text = re.sub(r"\s+", lambda m: " | " if "\t" in m[0] or len(m[0]) > 2 else " ", text.strip())
        text = unicodedata.normalize("NFC", text)
        text = BULLET.sub("", " ".join(text.split()), count=1) if mark == "- " else " ".join(text.split())
        if not re.search(r"\w", text):  # a rule, or a picture of an icon font
            text = ""
        if text and mark.startswith("#") and not empty:
            yield ""
        if text or not empty:
            yield mark + text if text else ""
        empty = not text


# ---------- how to reach you ----------

LABELS = (
    r"(?:\b(?:e-?mail|mail|correo(?:\s+electr[o\u00f3]nico)?|courriel|tele(?:ph|f)on[eo]?|t[e\u00e9]l[e\u00e9](?:phone|fono)|telefoon"
    r"|telefone|tel|t[e\u00e9]l|phone|mobile?|mobil(?:nummer|telefon)?|m[o\u00f3]vil|telem[o\u00f3]vel|cell|handy|fax|address|adress|adresse|anschrift"
    r"|direcci[o\u00f3]n|domicilio|morada|endere[c\u00e7]o|adres)\b\.?\s*:?\s*)"
)
# Each pattern that takes a run of letters starts only where the run does. From every place in it, a long one would take
# minutes, and a file can come from anywhere.
EMAIL = re.compile(rf"(?<![\w.+-]){LABELS}?(?:mailto:)?[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.I)
PHONE_LABELS = re.compile(rf"{LABELS}\+?\(?\d[\d\s().\u2013/-]{{5,18}}\d", re.I)
# A number with its country, or one that starts with the 0 of a call at home.
PHONE = re.compile(
    r"(?<![\w.,/+-])(?:\+|00)\s?\(?[1-9][\d\s().\u2013/-]{6,20}\d(?!\w)|(?<![\w.,/+-])\(?0[\d\s().\u2013/-]{7,18}\d(?!\w)"
)
# One with neither is only a phone number when nothing else stands with it.
PHONE_ALONE = re.compile(r"\(?\d{2,4}\)?(?:[\s.-]?\d{2,4}){1,4}")
DATED = re.compile(
    r"(?:^|\D)(?:\d{1,2}\s?[./-]\s?)?(?:19|20)\d\d(?:\s?[./\u2013-]\s?(?:\d{1,2}\s?[./-]\s?)?(?:19|20)\d\d)?(?:\D|$)"
)

_CAPITAL, _LETTER = "(?-i:[A-Z\u00c0-\u00de])", r"[\w\u00c0-\u024f.'\u2019-]"
_NUMBER = r"\d{1,4}(?:\s?[-/]\s?\d+)?(?:\s?[a-z]\b)?"
_FLAT = r"(?:flat|apt\.?|apartment|unit|suite|#)\s*(?:no\.?\s*)?\w{1,5}(?:-\d{1,4})?\b"
# The ways an address is written where rolecrawl is used, each with its number: a street alone is no address.
STREET = re.compile(
    "|".join((
        # Flat 3, 12 High Street | 12b St John's Road | 350 5th Avenue East, Apt 4
        (rf"(?:{_FLAT},?\s*)?\b\d{{1,5}}[a-z]?(?:\s?[-/]\s?\d+)?,?\s+(?:(?-i:[A-Z\d]){_LETTER}*\s+){{1,4}}"
        r"(?:street|st|road|rd|avenue|ave|lane|ln|drive|dr|close|court|ct|crescent|cres|way|place|pl|square|sq|terrace"
        r"|boulevard|blvd|parade|grove|gardens|row|walk|mews|highway|hwy|quay)\b\.?(?:\s+(?:east|west|north|south|[nsew])\b)?"
        rf"(?:,?\s*{_FLAT})?"),
        # Hauptstra\u00dfe 12 | Karl-Marx-Str. 5a | Keizersgracht 12 | Storgatan 3 | Alte Schönhauser Stra\u00dfe 5
        (rf"(?<!{_LETTER})(?:{_CAPITAL}{_LETTER}*\s){{0,2}}{_CAPITAL}{_LETTER}*(?:stra(?:\u00df|ss)e|str\.|weg|platz|allee|gasse|ring|damm|ufer"
        rf"|straat|laan|plein|gracht|kade|singel|gatan|v\u00e4gen|gr\u00e4nd)\s+{_NUMBER}"),
        rf"(?<!{_LETTER})(?:{_CAPITAL}{_LETTER}*\s){{1,2}}(?:stra(?:\u00df|ss)e|str\.|weg|platz|allee|ring|damm)\s+{_NUMBER}",
        # 12 bis rue de la Paix | 5, avenue Foch
        r"\b\d{1,4}(?:\s?(?:bis|ter))?,?\s+(?:rue|avenue|av\.|boulevard|bd|all[e\u00e9]e|chemin|impasse|place|quai|cours)\s+[^,|\u2022\u00b7\d]{2,40}",
        # Calle Mayor 5, 3\u00ba B | C/ Alcal\u00e1, 12 | Rua das Flores, n.\u00ba 12 | ul. Prosta 5/7
        (r"(?<!\w)(?:calle|c/|avda?\.?|avenida|plaza|paseo|carrer|ronda|rua|travessa|largo|praceta|estrada|ul\.|al\.|pl\.|os\.)\s*[^,|\u2022\u00b7\d]{2,40}"
        rf",?\s*(?:n[.\u00ba\u00b0o]*\s*)?{_NUMBER}(?:,?\s*\d{{1,2}}\s?[.\u00ba\u00aa\u00b0]{{1,2}}\s?[\w\u00ba\u00aa]{{0,4}})?"),
    )),
    re.I,
)  # fmt: skip
# A code only beside a street: 10115 Berlin, LS1 4AB, M5V 2T6, 00-001 Warszawa. The town itself stays.
POSTCODE = re.compile(
    r"\b[A-Z]{1,2}\d[A-Z\d]?\s\d[A-Z]{2}\b|\b[A-Z]\d[A-Z]\s?\d[A-Z]\d\b|\b\d{2}-\d{3}\b|\b\d{4}\s?(?-i:[A-Z]{2})\b|\b\d{3}\s\d{2}\b|\b\d{4,6}(?:-\d{3,4})?\b"
)
EDGES = " \t|,;:/\u2022\u00b7\u2013\u2014-"
KINDS = ["email", "phone", "street"]
TOP, NEAR = 15, 2  # a street is looked for in the first lines, and this near an email address or a phone number


def without_contact(lines: list[str]) -> tuple[list[str], list[str]]:
    """The lines without what looks like an email address, a phone number or a street, and which of the three it held.

    Found by their shape, so one can be missed. A reference's own number goes too, as it should.
    """
    found: dict[str, None] = {}
    reached = {n for n, line in enumerate(lines) if EMAIL.search(line) or PHONE.search(line)}
    out = []
    for n, line in enumerate(lines):
        text, emails = EMAIL.subn("", line)
        text, phones = _phones(text, n < TOP)
        streets = 0
        if n < TOP or any(abs(n - other) <= NEAR for other in reached):
            text, streets = STREET.subn("", text)
            text = POSTCODE.sub("", text) if streets else text
        found |= {kind: None for kind, count in (("email", emails), ("phone", phones), ("street", streets)) if count}
        if not (emails or phones or streets):
            out.append(line)
        elif rest := _joined(text):
            out.append(rest)
    return out, [kind for kind in KINDS if kind in found]


def _phones(text: str, at_the_top: bool) -> tuple[str, int]:
    """The text without its phone numbers, and how many there were. Two years with a dash are none."""
    count = 0

    def gone(m: re.Match[str]) -> str:
        nonlocal count
        digits = len(re.sub(r"\D", "", m[0]))
        if not 7 <= digits <= 15 or (DATED.search(m[0]) and not m[0].lstrip().startswith(("+", "00"))):
            return m[0]
        count += 1
        return ""

    text = PHONE.sub(gone, PHONE_LABELS.sub(gone, text))
    if at_the_top:
        parts = re.split(r"(\s*[|\u2022\u00b7,;]\s*)", text)
        for n, part in enumerate(parts):
            digits = len(re.sub(r"\D", "", part))
            if 9 <= digits <= 11 and PHONE_ALONE.fullmatch(part.strip()) and not DATED.search(part):
                parts[n] = ""
                count += 1
        text = "".join(parts)
    return text, count


def _joined(text: str) -> str:
    """What is left of a line once something was taken out: no label alone, and no two separators in a row."""
    mark = next((m for m in ("### ", "## ", "- ") if text.startswith(m)), "")
    text = re.sub(
        rf"(^|[|\u2022\u00b7,;])\s*{LABELS}(?=\s*(?:$|[|\u2022\u00b7,;]))", r"\1", text.removeprefix(mark), flags=re.I
    )
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(
        r"\s*[|\u2022\u00b7,;](?:\s*[|\u2022\u00b7,;\u2013\u2014-])+\s*",
        lambda m: next((f" {c} " for c in m[0] if c in "|\u2022\u00b7"), ", "),
        text,
    )
    text = re.sub(r"\s{2,}", " ", re.sub(r"\.\s+,\s*", ". ", text)).strip(EDGES)
    return mark + text if re.search(r"\w", text) else ""


# ---------- what a CV says about you ----------

# Words of a heading, or of a line that is no name: "Curriculum Vitae", "About me", "Persönliche Daten".
NO_NAME = frozenset(
    [
        "about",
        "background",
        "career",
        "contact",
        "contacto",
        "curriculum",
        "cv",
        "daten",
        "datos",
        "details",
        "education",
        "employment",
        "experience",
        "experiencia",
        "formación",
        "hoja",
        "informationen",
        "key",
        "kontakt",
        "kontaktdaten",
        "lebenslauf",
        "me",
        "objective",
        "overview",
        "perfil",
        "personal",
        "personales",
        "persönliche",
        "portfolio",
        "professional",
        "profil",
        "profile",
        "qualifications",
        "resume",
        "résumé",
        "skills",
        "statement",
        "summary",
        "vida",
        "vitae",
        "work",
    ]
)
PARTICLES = frozenset(
    [
        "al",
        "bin",
        "da",
        "das",
        "de",
        "del",
        "della",
        "der",
        "di",
        "do",
        "dos",
        "du",
        "el",
        "la",
        "le",
        "ten",
        "ter",
        "van",
        "von",
        "y",
        "zu",
    ]
)
# What the last word of a job title is. Without one of these a line is not taken for a title, so none is guessed.
JOBS = (
    "Accountant|Administrator|Analyst|Architect|Assistant|Baker|Buyer|Carpenter|Chef|Consultant|Coordinator|Designer"
    "|Developer|Director|Driver|Editor|Electrician|Engineer|Lecturer|Librarian|Manager|Mechanic|Midwife|Nurse"
    "|Pharmacist|Physiotherapist|Plumber|Producer|Programmer|Recruiter|Researcher|Scientist|Specialist|Teacher"
    "|Technician|Tester|Translator|Welder|Writer"
)
TITLE = re.compile(rf"((?:[A-Z][\w+#./&-]*\s){{0,3}}(?:{JOBS}))(?:\s(?:I{{1,3}}|IV|V|\d))?")
RANK = re.compile(r"(?:(?:Senior|Junior|Lead|Principal|Staff|Trainee|Graduate|Deputy|Head|Sr\.?|Jr\.?)\s+)+")


def name(lines: list[str]) -> str:
    """Your name, from the first lines, or "" when none of them is surely one."""
    for line in [text for line in lines if (text := line.lstrip("#- ").strip())][:6]:
        words_ = line.split()
        plain = {w.casefold().strip(".") for w in words_}
        if not 2 <= len(words_) <= 5 or plain & NO_NAME or re.search(rf"\b(?:{JOBS})\b", line, re.I):
            continue
        letters = all(re.fullmatch(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*\.?", w) for w in words_)
        if letters and all(w[0].isupper() or w in PARTICLES for w in words_):
            return line.title() if line.isupper() else line
    return ""


def titles(lines: list[str]) -> list[str]:
    """The job titles you have had, newest first and three at most, without "Senior" and the like.

    Only from a short line that is no sentence, where a title stands by itself between commas, bars or dashes. So a
    CV written another way gives none, and none is ever made up.
    """
    found: dict[str, str] = {}
    for line in lines:
        text = line.lstrip("# ")
        if line.startswith("- ") or len(text.split()) > 14 or text.endswith("."):
            continue
        for part in re.split(r"\s*[|,;:(\u2022\u00b7]\s*|\s+[\u2013\u2014-]\s+|\s+at\s+", text):
            if (m := TITLE.fullmatch(part.strip())) and (title := RANK.sub("", m[1])):
                found.setdefault(title.casefold(), title)
    return list(found.values())[:3]


_TOWN = r"([A-Z\u00c0-\u00de][\w'\u2019.-]+(?:[ -][A-Z\u00c0-\u00de][\w'\u2019.-]+){0,2})"
# A town beside its code: "Leeds LS1 4AB", "Austin, TX 78701", and "12, 04109 Leipzig" in most of Europe.
BESIDE_CODE = re.compile(
    rf"{_TOWN},?\s+[A-Z]{{1,2}}\d[A-Z\d]?\s\d[A-Z]{{2}}\b|{_TOWN},\s+[A-Z]{{2}}\s+(?:\d{{5}}|[A-Z]\d[A-Z])\b"
    rf"|\d[a-z]?,\s+(?:\d{{4,5}}|\d{{2}}-\d{{3}}|\d{{3}}\s\d{{2}}|\d{{4}}\s[A-Z]{{2}})\s+{_TOWN}"
)


def town(lines: list[str], towns: Iterable[str]) -> str:
    """The town the top of the CV names: one of `towns`, or one that stands beside its postcode. "" when neither does."""
    top = "\n".join(lines[:TOP])
    at = {t: m.start() for t in towns if (m := re.search(rf"(?<!\w){re.escape(t)}(?!\w)", top))}
    beside = BESIDE_CODE.search(top)
    return min(at, key=lambda t: (at[t], -len(t)), default=next(filter(None, beside.groups())) if beside else "")


# ---------- Evidence.md ----------


def untouched(evidence: Path) -> bool:
    """Whether an Evidence.md is still the template, as this version or 5.14.0 copied it out, or empty."""
    template = files.read_text(files.find("templates/Evidence.md"), errors="replace")  # it may be a copy of yours
    older = template.replace("The AI rates each advert", "Claude rates each advert")
    blank: tuple[list[str], ...] = ([], template.split(), older.split())
    return not evidence.exists() or files.read_text(evidence, errors="replace").split() in blank


def evidence(lines: list[str], source: str) -> str:
    """Evidence.md as it starts: the CV's own lines, and an empty Known gaps section."""
    return (
        "# Evidence\n\n"
        f"This file began as {source}, word for word. Every advert is rated against it, and every draft is checked "
        "with it. So correct what is wrong here, add what is missing, and give each number its source.\n\n"
        + "\n".join(lines).strip()
        + "\n\n## Known gaps\n\n"
        "Everything in this section is a gap, never proof. List what adverts ask for and you have never used at work.\n"
    )
