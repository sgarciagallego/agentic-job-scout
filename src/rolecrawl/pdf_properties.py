"""What a PDF says of itself: whose it is, its title, and where each link goes.

A browser writes its own name and version where a program looks for what made the document, no author, and links
that a screen reader can only read out as "link". This writes the file again with those put right, and every page as
it was. It reads only the plain PDF that Chromium writes. Any other, or one it does not follow, is left as it is.

The parts are named in PDF 32000-1:2008: 14.3.3 has the author and the title, 14.3.2 the same as metadata, and
12.5.2 a link's `Contents`. PDF/UA-1 (ISO 14289-1) asks for the last two, and for a mark that the document follows it.
"""

from __future__ import annotations

import html
import itertools
import re
from pathlib import Path
from urllib.parse import unquote

from . import fonts, theme

START = re.compile(rb"startxref\s+(\d+)\s+%%EOF\s*\Z")
TABLE = re.compile(rb"xref\s+0 (\d+)\s+((?:\d{10} \d{5} [nf][ \r\n]{2})+)trailer\s*(<<.*?>>)\s*startxref", re.DOTALL)
STRING = rb"(\((?:\\.|[^\\()])*+\)|<[0-9A-Fa-f\s]*>)"  # in brackets with escapes, or in hexadecimal
MADE_BY = re.compile(rb"\s*/(?:Creator|Author)\s*" + STRING, re.DOTALL)
TITLE = re.compile(rb"/Title\s*" + STRING, re.DOTALL)
ADDRESS = re.compile(rb"/URI\s*(\((?:\\.|[^\\()])*+\))", re.DOTALL)
LINK = re.compile(rb"\d+ 0 obj\s*<<\s*/Type /Annot\s*/Subtype /Link\b")
ESCAPE = re.compile(rb"\\([0-7]{1,3}|\r\n|.)", re.DOTALL)
ESCAPED = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"\n": b"", b"\r": b"", b"\r\n": b""}
UNREADABLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")  # what XML cannot hold
METADATA = """\
<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{title}</rdf:li></rdf:Alt></dc:title>
{author}</rdf:Description>{mark}
</rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>"""
AUTHOR = "<dc:creator><rdf:Seq><rdf:li>{}</rdf:li></rdf:Seq></dc:creator>\n"
MARK = """
<rdf:Description rdf:about="" xmlns:pdfuaid="http://www.aiim.org/pdfua/ns/id/">
<pdfuaid:part>1</pdfuaid:part>
</rdf:Description>"""
# The elements of the pages whose prints a checker passed: the CVs and the letter it comes with, in each theme. Beside
# them, those that only set words apart. Any other, such as a table, may need more than a program can judge.
TRIED = frozenset((
    "html", "head", "meta", "title", "style", "link", "body", "header", "div", "img", "h1", "h2", "h3", "p",
    "ul", "li", "dl", "dt", "dd", "a", "br", "time", "span", "b", "em", "i", "small", "strong"
))  # fmt: skip
TITLED = re.compile(r"(?i)<title\b[^>]*>\s*[^\s<]")


def follows(page: str) -> bool:
    """Whether a page may be marked as PDF/UA-1, which is a promise that a program checks only in part.

    Only one in a theme, whose prints a checker passed. It says its language and its title, and has no element that
    the themes were not tried with, no image but your logo and photo, and no heading that skips a level.
    """
    if not theme.MARKED.search(page) or not TITLED.search(page):
        return False
    elements = fonts.Page(page).elements
    levels = [int(e.tag[1]) for e in elements if re.fullmatch("h[1-6]", e.tag)]
    pictures = [e for e in elements if e.tag == "img"]
    return (
        any(e.tag == "html" and e.attributes.get("lang", "").strip() for e in elements)
        and levels[:1] == [1]
        and all(below - above <= 1 for above, below in itertools.pairwise(levels))
        and all(e.tag in TRIED for e in elements)
        and all({"logo", "photo"} & e.classes and e.attributes.get("alt") for e in pictures)
    )


def _text(string: bytes) -> str:
    """A PDF's string as text (7.9.2)."""
    if string.startswith(b"<"):
        digits = re.sub(rb"\s", b"", string[1:-1])
        raw = bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode())
    else:
        raw = ESCAPE.sub(
            lambda m: bytes([int(m[1], 8) & 255]) if m[1][:1].isdigit() else ESCAPED.get(m[1], m[1]), string[1:-1]
        )
    if raw.startswith((b"\xfe\xff", b"\xff\xfe")):
        return raw.decode("utf-16")
    return raw.decode("latin-1")


def _string(text: str) -> bytes:
    """Text as a PDF's string, in hexadecimal, so that nothing in it needs an escape."""
    return b"<" + ("\ufeff" + text).encode("utf-16-be").hex().upper().encode() + b">"


def _with(thing: bytes, entry: bytes) -> bytes:
    """An object with one more entry in its dictionary."""
    at = thing.rindex(b">>")
    return thing[:at] + b"\n" + entry + thing[at:]


def _objects(data: bytes) -> tuple[dict[int, bytes], bytes]:
    """The objects of a PDF by number, in the order of the file, and its trailer. A ValueError when it is not plain."""
    start = START.search(data)
    table = TABLE.match(data, int(start[1])) if start else None
    if not start or not table or b"/Prev" in table[3] or b"/Encrypt" in table[3]:
        raise ValueError("not a PDF with one plain table of its objects")
    entries = [table[2][i : i + 20].split() for i in range(0, len(table[2]), 20)]
    places = sorted((int(at), n) for n, (at, _, kind) in enumerate(entries) if kind == b"n")
    ends = [at for at, _ in places[1:]] + [int(start[1])]
    objects = {n: data[at:end] for (at, n), end in zip(places, ends, strict=True)}
    if any(not thing.startswith(b"%d 0 obj" % n) or b"endobj" not in thing[-12:] for n, thing in objects.items()):
        raise ValueError("an object is not where the table says")
    return objects, table[3]


def finished(data: bytes, author: str, accessible: bool = False) -> bytes:
    """A PDF from Chromium with its author, its title as metadata and what each link goes to.

    `accessible` marks it as a PDF/UA-1 document, when each of its links could be described. A ValueError when it cannot be read, or has metadata already.
    """
    objects, trailer = _objects(data)
    number = {name: re.search(rb"/%s\s+(\d+) 0 R" % name, trailer) for name in (b"Root", b"Info")}
    if not (root := number[b"Root"]) or not (info := number[b"Info"]):
        raise ValueError("no catalogue or no properties")
    about, catalogue = int(info[1]), int(root[1])
    if b"/Metadata" in objects[catalogue]:
        raise ValueError("it has metadata already")
    named = TITLE.search(objects[about])
    title = UNREADABLE.sub("", _text(named[1])) if named else ""
    objects[about] = MADE_BY.sub(b"", objects[about])
    if author := UNREADABLE.sub("", author):
        objects[about] = _with(objects[about], b"/Author " + _string(author))
    for n, thing in objects.items():
        if not LINK.match(thing) or b"/Contents" in ADDRESS.sub(b"", thing):  # an address may have that word in it
            continue
        if address := ADDRESS.search(thing):
            where = re.sub(r"(?i)^(?:mailto:|tel:|https?://)", "", unquote(_text(address[1]))).rstrip("/")
            objects[n] = _with(thing, b"/Contents " + _string(where))
        else:  # to another place in the document, which has no address to give
            accessible = False
    said = METADATA.format(
        title=html.escape(title),
        author=AUTHOR.format(html.escape(author)) if author else "",
        mark=MARK if accessible else "",
    )
    xmp, new = said.encode(), max(objects) + 1
    objects[catalogue] = _with(objects[catalogue], b"/Metadata %d 0 R" % new)
    objects[new] = b"%d 0 obj\n<</Type /Metadata\n/Subtype /XML\n/Length %d>>\nstream\n%s\nendstream\nendobj\n" % (
        new,
        len(xmp),
        xmp,
    )
    return _file(data[: min(data.index(b"%d 0 obj" % n) for n in objects if n != new)], objects, trailer)


def _file(head: bytes, objects: dict[int, bytes], trailer: bytes) -> bytes:
    """A PDF file of these objects, with a table that says where each is."""
    out, where = bytearray(head), {}
    for n, thing in objects.items():
        where[n] = len(out)
        out += thing
    size, start = max(objects) + 1, len(out)
    rows = [b"%010d 00000 n \n" % where[n] if n in where else b"0000000000 65535 f \n" for n in range(size)]
    out += b"xref\n0 %d\n%s" % (size, b"".join(rows))
    out += b"trailer\n%s\nstartxref\n%d\n%%%%EOF\n" % (re.sub(rb"/Size \d+", b"/Size %d" % size, trailer), start)
    return bytes(out)


def finish(pdf: Path, author: str, accessible: bool = False) -> bool:
    """Put right what a PDF says of itself, or leave it exactly as the browser wrote it. Returns whether it did."""
    try:
        pdf.write_bytes(finished(pdf.read_bytes(), author, accessible))
    except (ValueError, KeyError):
        return False
    return True
