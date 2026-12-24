"""A picture as a PDF may carry it: without what the camera or a program wrote into its file.

A phone writes into each photo where it was taken, which for a portrait is often a home. A browser puts a JPEG in a PDF
as the file is, so all of that would go to the employer with the CV. Only what decides how a picture looks is kept.
For a photo, that includes which way up it is.
"""

from __future__ import annotations

import base64
import binascii
import re
import struct
import zlib
from collections.abc import Iterator

# A picture written into a page, to the quote or bracket that ends it. It may have line breaks. One that goes on in
# another way, such as with a "%", is not plain base64.
IN_PAGE = re.compile(r"(?i)(data:image/([a-z.+-]+);base64,)([a-z0-9+/\s]++=*+\s*+)(?=[\"'()<>&]|$)")
EXIF = b"Exif\0\0"
# The parts of a JPEG with a use of their own that a program adds: its density, its colours and how these are stored.
JPEG_KEPT = {0xE0: b"JFIF\0", 0xE2: b"ICC_PROFILE\0", 0xEE: b"Adobe"}
JPEG_COMMENT = 0xFE
PNG = b"\x89PNG\r\n\x1a\n"
# Beside those a PNG cannot do without, whose names start with a capital: colours, clear parts, density and movement.
PNG_KEPT = frozenset(b"tRNS gAMA cHRM sRGB iCCP sBIT bKGD pHYs sPLT hIST cICP mDCV cLLI acTL fcTL fdAT".split())
WEBP_KEPT = frozenset((b"VP8X", b"VP8 ", b"VP8L", b"ALPH", b"ANIM", b"ANMF", b"ICCP"))


def turned(exif: bytes) -> int:
    """Which way up a photo is by its EXIF data, from 1 to 8. 1 is as it was stored, and what stands for no answer."""
    exif = exif.removeprefix(EXIF)
    order = {b"II": "<", b"MM": ">"}.get(exif[:2])
    try:
        if order:
            at = struct.unpack_from(f"{order}I", exif, 4)[0]
            for n in range(struct.unpack_from(f"{order}H", exif, at)[0]):
                tag, _, _, value = struct.unpack_from(f"{order}HHIH", exif, at + 2 + 12 * n)
                if tag == 0x0112:
                    return value if 1 <= value <= 8 else 1
    except struct.error:
        pass
    return 1


def only_turned(exif: bytes) -> bytes:
    """EXIF data that says nothing but which way up the photo is, or nothing when that is as it was stored."""
    way = turned(exif)
    return struct.pack(">2sHIHHHIHHI", b"MM", 42, 8, 1, 0x0112, 3, 1, way, 0, 0) if way > 1 else b""


def _segments(data: bytes) -> Iterator[tuple[int, bytes]]:
    """The parts of a JPEG up to its end, each with its kind. What comes after the end is another file's."""
    at = 2
    while (at := data.find(b"\xff", at)) >= 0 and at + 1 < len(data):
        kind = data[at + 1]
        if kind in (0x00, 0xFF):  # a stray byte, or one that fills
            at += 1
        elif kind == 0xD9:
            return
        elif kind == 0x01 or 0xD0 <= kind <= 0xD8:
            at += 2
        else:
            end = at + 2 + int.from_bytes(data[at + 2 : at + 4])
            if kind == 0xDA:  # the picture itself follows, to the next part that is none of its own
                more = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]").search(data, end)
                end = more.start() if more else len(data)
            yield kind, data[at:end]
            at = max(end, at + 2)


def _jpeg(data: bytes) -> bytes:
    out, way = [], b""
    for kind, segment in _segments(data):
        said = segment[4:]
        if kind == 0xE1 and said.startswith(EXIF):
            way = way or only_turned(said)
        added = 0xE0 <= kind <= 0xEF or kind == JPEG_COMMENT
        if not added or (kind in JPEG_KEPT and said.startswith(JPEG_KEPT[kind])):
            out.append(segment)
    first = b"\xff\xe1" + struct.pack(">H", 2 + len(EXIF + way)) + EXIF + way if way else b""
    at = 1 if out and out[0][1] == 0xE0 else 0  # the density comes first, where there is one
    return b"\xff\xd8" + b"".join((*out[:at], first, *out[at:])) + b"\xff\xd9"


def _png(data: bytes) -> bytes:
    out, way, at = [], b"", len(PNG)
    while at + 8 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, at)
        end = at + 12 + size
        if kind == b"eXIf":
            way = only_turned(data[at + 8 : end - 4])
        elif kind[:1].isupper() or kind in PNG_KEPT:
            out.append(data[at:end])
        at = len(data) if kind == b"IEND" else end
    said = b"eXIf" + way
    first = struct.pack(">I", len(way)) + said + struct.pack(">I", zlib.crc32(said)) if way else b""
    return PNG + b"".join((*out[:1], first, *out[1:]))  # after the header, which comes first


def _webp(data: bytes) -> bytes:
    out, way, at = [], b"", 12
    while at + 8 <= len(data):
        kind, size = struct.unpack_from("<4sI", data, at)
        end = at + 8 + size + size % 2
        chunk = data[at:end]
        if kind == b"EXIF":
            way = only_turned(chunk[8:])
        elif kind in WEBP_KEPT:
            out.append(chunk)
        at = end
    if out and out[0][:4] == b"VP8X" and len(out[0]) > 8:  # its first byte says what follows: EXIF data is 8, XMP is 4
        out[0] = out[0][:8] + bytes((out[0][8] & ~0b1100 | 0b1000 * bool(way),)) + out[0][9:]
    inside = b"WEBP" + b"".join(out) + (b"EXIF" + struct.pack("<I", len(way)) + way if way else b"")
    return b"RIFF" + struct.pack("<I", len(inside)) + inside


def plain(data: bytes) -> bytes:
    """A JPEG, PNG or WebP file without its metadata, and any other file as it is."""
    if data.startswith(b"\xff\xd8\xff"):
        return _jpeg(data)
    if data.startswith(PNG):
        return _png(data)
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP" and len(data) > 24:
        return _webp(data)
    return data


def without_metadata(page: str) -> str:
    """A page with the metadata taken out of every picture it holds, those inside an SVG image too."""

    def cleared(m: re.Match[str]) -> str:
        try:
            data = base64.b64decode(re.sub(r"\s", "", m[3]), validate=True)
        except binascii.Error:
            return m[0]
        if m[2].lower() == "svg+xml":
            data = without_metadata(data.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape")
        return m[1] + base64.b64encode(plain(data)).decode()

    return IN_PAGE.sub(cleared, page)
