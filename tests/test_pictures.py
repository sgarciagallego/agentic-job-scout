"""Tests for pictures.py: a CV does not tell an employer where your photo was taken."""

from __future__ import annotations

import base64
import re
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from rolecrawl import pictures, render

from .support import CFG, browser_or_skip

PLACE = b"N 53.8008"
# A grey JPEG of 8 by 8 pixels, with none of its own metadata.
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDACgcHiMeGSgjISMtKygwPGRBPDc3PHtYXUlkkYCZlo+AjIqgtObDoKrarYqMyP/L2u71////m8H////6/+b9"
    "//j/wAALCAAIAAgBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAABP/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AK//Z"
)


def exif(way: int, order: str = "<") -> bytes:
    """What a phone writes into a photo: which way up it is, and in a table of its own, where it was taken."""
    head = struct.pack(f"{order}2sHIH", b"II" if order == "<" else b"MM", 42, 8, 2)
    turned = struct.pack(f"{order}HHIHH", 0x0112, 3, 1, way, 0)
    return head + turned + struct.pack(f"{order}HHIII", 0x8825, 4, 1, 38, 0) + PLACE


def segment(kind: int, data: bytes) -> bytes:
    return struct.pack(">BBH", 0xFF, kind, 2 + len(data)) + data


def jpeg(way: int = 1, order: str = "<") -> bytes:
    """A photo as a phone saves it, with a comment, a caption, a colour profile and a film after its end."""
    added = segment(0xE1, b"Exif\0\0" + exif(way, order)) + segment(0xE1, b"http://ns.adobe.com/xap/1.0/\0" + PLACE)
    added += segment(0xED, b"Photoshop 3.0\0" + PLACE) + segment(0xFE, PLACE) + segment(0xE2, b"MPF\0" + PLACE)
    return JPEG[:2] + added + segment(0xE2, b"ICC_PROFILE\0 colours") + JPEG[2:] + b"a film " + PLACE


def png(*chunks: tuple[bytes, bytes]) -> bytes:
    header = (b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
    listed = (header, *chunks, (b"IDAT", zlib.compress(b"\0\0")), (b"IEND", b""))
    return pictures.PNG + b"".join(
        struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data)) for kind, data in listed
    )


def webp(flags: int, *chunks: tuple[bytes, bytes]) -> bytes:
    listed = ((b"VP8X", bytes((flags, *[0] * 9))), (b"VP8L", b"a picture"), *chunks)
    inside = b"WEBP" + b"".join(k + struct.pack("<I", len(d)) + d + b"\0" * (len(d) % 2) for k, d in listed)
    return b"RIFF" + struct.pack("<I", len(inside)) + inside


class WhatACameraWrote(unittest.TestCase):
    def test_a_photo_loses_its_place_and_keeps_which_way_up_it_is(self) -> None:
        for way, order in ((1, "<"), (3, ">"), (6, "<"), (8, ">")):
            for kind, photo in (
                ("jpeg", jpeg(way, order)),
                ("png", png((b"eXIf", exif(way, order)), (b"tEXt", b"Comment\0" + PLACE), (b"tIME", PLACE[:7]))),
                ("webp", webp(0b1100, (b"EXIF", exif(way, order)), (b"XMP ", PLACE))),
            ):
                with self.subTest(kind, way=way):
                    self.assertIn(PLACE, photo)
                    done = pictures.plain(photo)
                    self.assertNotIn(PLACE, done)
                    at = done.find(b"MM\0*")
                    self.assertEqual(pictures.turned(done[at:]) if at >= 0 else 1, way)
                    self.assertEqual(pictures.plain(done), done)

    def test_what_makes_the_picture_is_kept_byte_for_byte(self) -> None:
        self.assertEqual(pictures.plain(JPEG), JPEG)
        self.assertIn(b"ICC_PROFILE\0 colours", pictures.plain(jpeg()))
        self.assertEqual(pictures.plain(jpeg()).replace(segment(0xE2, b"ICC_PROFILE\0 colours"), b""), JPEG)
        colours = ((b"gAMA", b"\0\0\xb1\x8f"), (b"pHYs", b"\0\0\x0b\x13\0\0\x0b\x13\1"))
        self.assertEqual(pictures.plain(png(*colours, (b"iTXt", PLACE))), png(*colours))
        self.assertEqual(pictures.plain(webp(0b10100, (b"XMP ", PLACE))), webp(0b10000))
        self.assertEqual(pictures.plain(webp(0b1000, (b"EXIF", exif(6)))), webp(0b1000, (b"EXIF", pictures.only_turned(exif(6)))))  # fmt: skip

    def test_a_scan_in_several_parts_is_kept_whole(self) -> None:
        scan = segment(0xDA, b"\x01") + b"\x12\xff\x00\x34\xff\xd0\x56"
        photo = b"\xff\xd8" + scan + segment(0xC4, b"a table") + scan
        self.assertEqual(pictures.plain(photo + b"\xff\xd9" + PLACE), photo + b"\xff\xd9")

    def test_a_damaged_file_or_another_kind_never_stops_a_print(self) -> None:
        for whole in (jpeg(6), png((b"eXIf", exif(6))), webp(0b1000, (b"EXIF", exif(6)))):
            for end in range(len(whole)):
                self.assertNotIn(PLACE, pictures.plain(whole[:end])[:-1] if end > 24 else b"")
        for other in (b"", b"GIF89a", b"<svg/>", b"RIFF", b"\xff\xd8"):
            self.assertEqual(pictures.plain(other), other)
        for damaged in (b"", b"MM", b"II*\0\xff\xff\xff\xff", exif(9), b"II*\0\x08\0\0\0\xff\xff"):
            self.assertEqual(pictures.turned(damaged), 1)

    def test_every_picture_written_into_a_page_is_cleared(self) -> None:
        photo = base64.b64encode(jpeg()).decode()
        clear = base64.b64encode(pictures.plain(jpeg())).decode()
        inside = f'<svg xmlns="http://www.w3.org/2000/svg"><image href="data:image/jpeg;base64,{photo}"/></svg>'
        for page, said in (
            (
                f'<img src="data:image/jpeg;base64,{photo}" alt="">',
                f'<img src="data:image/jpeg;base64,{clear}" alt="">',
            ),
            (f"p {{ background: url(data:image/jpg;base64,{photo}) }}", f"url(data:image/jpg;base64,{clear}) }}"),
            (f"<img src='data:image/jpeg;base64,{photo[:76]}\n{photo[76:]}'>", f"base64,{clear}'>"),
            ('<img src="data:image/png;base64,AAAA%2B">', '<img src="data:image/png;base64,AAAA%2B">'),
            ('<img src="data:image/png;base64,AAA">', '<img src="data:image/png;base64,AAA">'),
        ):
            with self.subTest(said[:60]):
                self.assertIn(said, pictures.without_metadata(page))
        drawn = pictures.without_metadata(f'"data:image/svg+xml;base64,{base64.b64encode(inside.encode()).decode()}"')
        self.assertIn(clear, base64.b64decode(drawn.split(",")[1].strip('"')).decode())


class PrintedForReal(unittest.TestCase):
    def test_the_place_a_photo_was_taken_is_not_in_the_pdf(self) -> None:
        browser_or_skip(self)
        with tempfile.TemporaryDirectory() as tmp:
            master, page = Path(tmp) / "Master CV.html", Path(tmp) / "cv.html"
            (Path(tmp) / "me.jpg").write_bytes(jpeg())
            master.write_text('<html><body><img src="me.jpg" alt="Alex"><h1>Alex</h1></body></html>', encoding="utf-8")
            page.write_bytes(master.read_bytes())
            data = render.to_pdf(page, CFG | {"master_cv_path": master, "secrets_file": ""}).read_bytes()
            self.assertEqual((Path(tmp) / "me.jpg").read_bytes(), jpeg())  # your own file is never changed
        unpacked = [zlib.decompressobj().decompress(data[m.end() :]) for m in re.finditer(rb"stream\r?\n(?=x)", data)]
        self.assertIn(b"/DCTDecode", data)  # carried as the file is, so this is the case that matters
        self.assertNotIn(PLACE, data + b"".join(unpacked))
