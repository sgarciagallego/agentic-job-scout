"""Tests for typefaces.py: a font is found by the name you know it by, whatever its files are called."""

from __future__ import annotations

import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from rolecrawl import files, typefaces


def made(
    family: str,
    weight: int = 400,
    italic: bool = False,
    allowed: int = 0,
    weights: tuple[int, int] | None = None,
    old_family: str = "",
    kind: bytes = b"\x00\x01\x00\x00",
) -> bytes:
    """The smallest font file that says what it is: its tables of names and measures, and no letters."""
    names = [(1, old_family or family), *([(16, family)] if old_family else [])]
    strings, records = b"", b""
    for number, name in names:
        raw = name.encode("utf-16-be")
        records += struct.pack(">6H", 3, 1, 0x409, number, len(raw), len(strings))
        strings += raw
    tables = {
        b"OS/2": struct.pack(">HhHHH", 4, 500, weight, 5, allowed)
        + bytes(52)
        + struct.pack(">H", int(italic))
        + bytes(32),
        b"name": struct.pack(">HHH", 0, len(names), 6 + len(records)) + records + strings,
    }
    if weights:
        axis = struct.pack(">4slllHH", b"wght", weights[0] << 16, 400 << 16, weights[1] << 16, 0, 256)
        tables[b"fvar"] = struct.pack(">HHHHHHHH", 1, 0, 16, 2, 1, 20, 0, 0) + axis
    listed, body = b"", b""
    if kind == b"wOFF":
        start = 44 + 20 * len(tables)
        for tag, data in tables.items():
            packed = min(zlib.compress(data), data, key=len)
            listed += struct.pack(">4s4L", tag, start + len(body), len(packed), len(data), 0)
            body += packed
        return kind + bytes(8) + struct.pack(">H", len(tables)) + bytes(30) + listed + body
    start = 12 + 16 * len(tables)
    for tag, data in tables.items():
        listed += struct.pack(">4s3L", tag, 0, start + len(body), len(data))
        body += data
    return kind + struct.pack(">H", len(tables)) + bytes(6) + listed + body


class FontFiles(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def saved(self, name: str, data: bytes) -> Path:
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_a_font_says_its_name_weight_and_slope_whatever_its_file_is_called(self) -> None:
        for kind in (b"\x00\x01\x00\x00", b"OTTO", b"wOFF"):
            with self.subTest(kind):
                path = self.saved("download (3).ttf", made("Brand Sans", 600, italic=True, kind=kind))
                self.assertEqual(typefaces.face(path), typefaces.Face(path, "Brand Sans", 600, italic=True))

    def test_the_name_of_the_whole_family_wins_over_that_of_one_weight(self) -> None:
        path = self.saved("a.ttf", made("Inter", 600, old_family="Inter SemiBold"))
        found = typefaces.face(path)
        assert found is not None
        self.assertEqual(found.family, "Inter")

    def test_only_a_font_that_allows_nothing_without_permission_is_restricted(self) -> None:
        # The lowest four bits say what is allowed, and the others are about something else (OpenType, OS/2, fsType).
        for allowed, restricted in ((0, False), (2, True), (4, False), (8, False), (0x0102, True), (0x0104, False)):
            with self.subTest(allowed):
                found = typefaces.face(self.saved("a.otf", made("Brand", allowed=allowed)))
                assert found is not None
                self.assertEqual(found.restricted, restricted)

    def test_a_variable_font_says_which_weights_it_has(self) -> None:
        found = typefaces.face(self.saved("a.ttf", made("Brand", weights=(200, 800))))
        assert found is not None
        self.assertEqual(found.weights, (200, 800))

    def test_a_file_that_is_no_font_or_a_damaged_one_is_passed_over(self) -> None:
        whole = made("Brand")
        for data in (b"", b"<!doctype html>", whole[:20], whole[:90], b"wOFF", b"\x00\x01\x00\x00\xff\xff"):
            with self.subTest(data[:12]):
                self.assertIsNone(typefaces.face(self.saved("a.ttf", data)))
        self.assertIsNone(typefaces.face(self.folder / "gone.ttf"))

    def test_a_woff2_file_is_known_by_its_name(self) -> None:
        for name, family, weight, italic, weights in (
            ("Lora-Regular.woff2", "Lora", 400, False, None),
            ("Lora-SemiBoldItalic.woff2", "Lora", 600, True, None),
            ("LibreFranklin-Bold.woff2", "Libre Franklin", 700, False, None),
            ("lora-v35-latin-700italic.woff2", "lora", 700, True, None),
            ("source-sans-3-latin-600-normal.woff2", "source-sans-3", 600, False, None),
            ("Inter[wght].woff2", "Inter", 400, False, (100, 900)),
            ("Fraunces-VariableFont_SOFT,WONK,opsz,wght.woff2", "Fraunces", 400, False, (100, 900)),
            ("Brand Sans.woff2", "Brand Sans", 400, False, None),
        ):
            with self.subTest(name):
                found = typefaces.face(self.saved(name, b"wOF2 and the rest"))
                assert found is not None
                self.assertEqual(
                    (typefaces.key(found.family), found.weight, found.italic, found.weights),
                    (typefaces.key(family), weight, italic, weights),
                )

    def test_a_font_is_found_by_its_name_in_any_folder_and_spelling(self) -> None:
        self.saved("static/one.ttf", made("Libre Franklin"))
        self.saved("static/two.ttf", made("Libre Franklin", 700))
        self.saved("other.ttf", made("Libre Baskerville"))
        self.saved("OFL.txt", b"the licence")
        there = typefaces.in_folder(self.folder)
        for name in ("Libre Franklin", "libre franklin", "LibreFranklin", " Libre-Franklin"):
            with self.subTest(name):
                self.assertEqual([f.path.name for f in typefaces.named(name, there)], ["one.ttf", "two.ttf"])
        self.assertEqual(typefaces.named("Libre", there), [])
        self.assertEqual(typefaces.in_folder(self.folder / "none"), [])

    def test_a_font_that_comes_in_sizes_gives_the_one_for_text(self) -> None:
        for size in (9, 14, 36, 72):
            self.saved(f"{size}.ttf", made(f"Fraunces {size}pt"))
        there = typefaces.in_folder(self.folder)
        self.assertEqual([f.path.name for f in typefaces.named("Fraunces", there)], ["14.ttf"])
        self.assertEqual([f.path.name for f in typefaces.named("Fraunces 72pt", there)], ["72.ttf"])

    def test_one_file_is_taken_for_each_weight_and_a_plain_one_before_a_variable_one(self) -> None:
        self.saved("Brand[wght].ttf", made("Brand", weights=(100, 900)))
        for name, weight in (("Thin", 100), ("Regular", 400), ("Bold", 700), ("Black", 900)):
            self.saved(f"Brand-{name}.ttf", made("Brand", weight))
        self.saved("Brand-Bold.woff2", b"wOF2")
        chosen = typefaces.chosen(typefaces.in_folder(self.folder))
        self.assertEqual(sorted(f.path.name for f in chosen), ["Brand-Bold.woff2", "Brand-Regular.ttf"])

    def test_a_variable_font_or_a_lone_weight_is_used_when_there_is_no_other(self) -> None:
        upright = self.saved("Brand[wght].ttf", made("Brand", weights=(100, 900)))
        slanted = self.saved("Brand-Italic[wght].ttf", made("Brand", italic=True, weights=(100, 900)))
        self.assertEqual({f.path for f in typefaces.chosen(typefaces.in_folder(self.folder))}, {upright, slanted})
        light = typefaces.Face(self.folder / "light.ttf", "Brand", 300, italic=False)
        self.assertEqual(typefaces.chosen([light]), [light])


class TheFontsThatShip(unittest.TestCase):
    def test_each_has_the_weights_the_themes_use_with_its_licence_beside_it(self) -> None:
        for name, start in typefaces.SHIPPED.items():
            with self.subTest(name):
                found = {(f.weight, f.italic) for f in typefaces.shipped(name)}
                self.assertLessEqual({(400, False), (400, True), (600, False)}, found)
                self.assertEqual({typefaces.key(f.family) for f in typefaces.shipped(name)}, {typefaces.key(name)})
                licence = files.SHIPPED / "templates" / "fonts" / f"{start}-OFL.txt"
                self.assertIn("SIL OPEN FONT LICENSE Version 1.1", licence.read_text(encoding="utf-8"))
        self.assertEqual(typefaces.shipped("Lora"), [])

    def test_every_file_of_theirs_is_one_that_a_browser_reads(self) -> None:
        for path in (files.SHIPPED / "templates" / "fonts").glob("*.woff2"):
            with self.subTest(path.name):
                data = path.read_bytes()
                self.assertEqual(data[:4], b"wOF2")
                self.assertEqual(struct.unpack(">L", data[8:12])[0], len(data))  # WOFF 2.0: the length of the file
