"""How many pages a PDF has, what it says, and how full its last page is."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from . import files

# The most of a PDF read to count its pages. A CV or letter Chromium prints is well under a megabyte.
MAX_PDF = 32 * 1024 * 1024
MAX_OBJECT = 64 * 1024  # the catalogue and the page tree's root are a few hundred bytes
MAX_TABLES = 32  # cross-reference tables followed through /Prev
XREF_START = re.compile(rb"startxref\s+(\d{1,10})\s+%%EOF")
SUBSECTION = re.compile(rb"\s*(\d{1,10}) (\d{1,10})[ \t]*\r?\n")
ENTRY = re.compile(rb"(\d{10}) (\d{5}) ([nf])")
PREV = re.compile(rb"/Prev\s+(\d{1,10})")


def _tables(data: bytes) -> tuple[dict[int, int], bytes] | None:
    """Each object's offset from the classic cross-reference tables, newest first, and the newest trailer."""
    tail = data[-2048:]
    starts = list(XREF_START.finditer(tail))
    if not starts:
        return None
    offsets: dict[int, int] = {}
    newest = b""
    at: int | None = int(starts[-1].group(1))
    seen: set[int] = set()
    for _ in range(MAX_TABLES):  # a bound however the tables point at each other
        if at is None or at in seen:
            break
        seen.add(at)
        if data[at : at + 4] != b"xref":  # a cross-reference stream, or a wrong offset
            return None
        pos = at + 4
        while sub := SUBSECTION.match(data, pos):
            first, count = int(sub.group(1)), int(sub.group(2))
            pos = sub.end()
            if count * 20 > len(data) - pos:
                return None
            for n in range(count):
                entry = ENTRY.match(data, pos + 20 * n)
                if not entry:
                    return None
                if entry.group(3) == b"n":
                    offsets.setdefault(first + n, int(entry.group(1)))
            pos += 20 * count
        trailer = data[pos : pos + MAX_OBJECT].lstrip()
        if not trailer.startswith(b"trailer"):
            return None
        trailer = trailer.split(b"startxref", 1)[0]
        newest = newest or trailer
        prev = PREV.search(trailer)
        at = int(prev.group(1)) if prev else None
    return offsets, newest


def _object(data: bytes, offsets: dict[int, int], ref: re.Match[bytes] | None) -> bytes | None:
    """The body of the object a reference names, between "N G obj" and "endobj", or None."""
    if ref is None or (at := offsets.get(int(ref.group(1)))) is None:
        return None
    head = re.compile(rb"\s*%d\s+\d+\s+obj\b" % int(ref.group(1))).match(data, at)
    if head is None:
        return None
    end = data.find(b"endobj", head.end(), head.end() + MAX_OBJECT)
    return data[head.end() : end] if end >= 0 else None


def page_count(path: Path) -> int | None:
    """How many pages a PDF has, read from its page tree, or None when that cannot be read for certain.

    Follows the classic cross-reference table to the trailer's /Root, the catalogue's /Pages and that
    node's /Count, the total (ISO 32000-1, 7.7.3.2). Chromium's printer writes PDFs this way at present.
    It puts at most 8 pages under each node, and outlines have a /Count too, so never search for one. A PDF with
    object streams or a cross-reference stream, one cut short or damaged, or one over MAX_PDF gives None,
    never a guess. Reads at most MAX_PDF bytes and never loops on a hostile file.
    """
    try:
        with path.open("rb") as f:
            data = f.read(MAX_PDF + 1)
    except OSError:
        return None
    if len(data) > MAX_PDF or not data.startswith(b"%PDF-") or b"/ObjStm" in data:
        return None
    found = _tables(data)
    if found is None:
        return None
    offsets, trailer = found
    catalogue = _object(data, offsets, re.search(rb"/Root\s+(\d{1,10})\s+\d+\s+R", trailer))
    if catalogue is None:
        return None
    tree = _object(data, offsets, re.search(rb"/Pages\s+(\d{1,10})\s+\d+\s+R", catalogue))
    if tree is None or not re.search(rb"/Type\s*/Pages\b", tree):
        return None
    count = re.search(rb"/Count\s+(\d{1,9})\b", tree)
    return int(count.group(1)) if count else None


def _output(cmd: list[str]) -> str | None:
    """What a poppler tool printed, or None when it failed to start, took over a minute or reported an error."""
    try:
        # check=False: a failure is read from the exit code here, and the caller falls back.
        done = subprocess.run(
            cmd, capture_output=True, text=True, check=False, timeout=60, encoding="utf-8", errors="replace"
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def pdf(path: str) -> tuple[int | None, str | None]:
    """A PDF's page count, or None when it cannot be counted, and its text, or None when pdftotext gives none.

    The pages are counted built in (page_count), then by poppler's pdfinfo when that fails and pdfinfo is
    installed. The text comes from poppler's pdftotext, found on PATH and started by its full path.
    It is asked for UTF-8, which is how _output reads it on every system.
    """
    pages = page_count(Path(path))
    if pages is None and (info := files.program_path("pdfinfo")):
        m = re.search(r"Pages:\s+(\d+)", _output([info, path]) or "")
        pages = int(m.group(1)) if m else None
    tool = files.program_path("pdftotext")
    return pages, (_output([tool, "-enc", "UTF-8", path, "-"]) if tool else None)


LAST_PAGE_LEAST = 25  # per cent: under this, a document's last page looks nearly empty


def last_page_used(path: str) -> int | None:
    """How far down its last page a PDF's text goes, in per cent of its fullest page. None without poppler, or one page.

    Read from the place of each word, which pdftotext gives. The fullest page stands for the space inside
    the margins, so it holds for any paper and any style. A footer is left out: words in the same place on
    every page, whatever their numbers, below all the other text. A line of the CV that happens to repeat has
    other text below it on some page, so it still counts.
    """
    tool = files.program_path("pdftotext")
    pages = ((_output([tool, "-bbox", "-enc", "UTF-8", path, "-"]) if tool else None) or "").split("<page ")[1:]
    placed = []
    for text in pages:
        words = re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="[\d.]+" yMax="([\d.]+)">(.*?)</word>', text)
        placed.append({(x, float(top), float(low), re.sub(r"\d+", "#", word)) for x, top, low, word in words})
    repeated = set.intersection(*placed) if placed else set()
    end = max(
        (low for page in placed for _, _, low, _ in page - repeated), default=0.0
    )  # where the document's own text ends
    used = []
    for page in placed:
        body = [(top, low) for _, top, low, _ in page if low <= end]
        used.append(max(low for _, low in body) - min(top for top, _ in body) if body else 0.0)
    return round(100 * used[-1] / max(used)) if len(used) > 1 and max(used) else None
