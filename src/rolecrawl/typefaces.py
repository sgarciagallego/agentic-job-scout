"""Font files: what each calls itself, and which of them make up a font that you name.

A font is found by the name inside its files, so you type the name you know it by, whatever the files are called. The
standard library cannot unpack WOFF2, so one of those is known by its file's name: "Lora-Bold.woff2".
"""

from __future__ import annotations

import re
import struct
import zlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from . import files

FONTS = "rolecrawl-fonts/"  # how a page names a font that ships with rolecrawl, which stays the same on every computer
KINDS = (".otf", ".ttf", ".woff", ".woff2")
MOST_FILES = 500  # looked at in one fonts/ folder, so a whole collection of fonts does not hold up a print
SHIPPED = {"Public Sans": "PublicSans", "Newsreader": "Newsreader"}  # a font that comes with rolecrawl: its files' name
WEIGHTS = {
    "thin": 100, "hairline": 100, "extralight": 200, "ultralight": 200, "light": 300, "regular": 400, "normal": 400,
    "book": 400, "roman": 400, "medium": 500, "semibold": 600, "demibold": 600, "demi": 600, "bold": 700,
    "extrabold": 800, "ultrabold": 800, "heavy": 800, "black": 900,
}  # fmt: skip
STYLE = re.compile(
    rf"(?i)(?:{'|'.join(sorted(WEIGHTS, key=len, reverse=True))}|italic|oblique|variablefont|\[[a-z,]+\]|(?<!\d)[1-9]00(?!\d))"
)
SIZED = re.compile(r"\d+pt$")  # Google's download of some fonts has one family for each size: "Inter 18pt"


@dataclass(frozen=True)
class Face:
    """One font file."""

    path: Path
    family: str
    weight: int
    italic: bool
    weights: tuple[int, int] | None = None  # the lightest and boldest a variable font has, or None for one weight
    restricted: bool = False  # its maker does not let a document carry it


def key(name: str) -> str:
    """A font's name as it is compared: letters and digits alone, in lower case."""
    return re.sub(r"[\W_]", "", name).casefold()


def _tables(data: bytes) -> dict[str, bytes]:
    """The tables of a TTF, OTF or WOFF file that name and describe it. ValueError or struct.error when it is damaged."""
    wanted = {"name", "OS/2", "fvar"}
    found = {}
    if data[:4] == b"wOFF":
        for i in range(struct.unpack(">H", data[12:14])[0]):
            tag, start, packed, size = struct.unpack(">4sLLL", data[44 + 20 * i : 60 + 20 * i])
            if (name := tag.decode("latin-1")) in wanted:
                raw = data[start : start + packed]
                found[name] = raw if packed == size else zlib.decompressobj().decompress(raw, 1 << 20)
        return found
    for i in range(struct.unpack(">H", data[4:6])[0]):
        tag, _, start, size = struct.unpack(">4sLLL", data[12 + 16 * i : 28 + 16 * i])
        if (name := tag.decode("latin-1")) in wanted:
            found[name] = data[start : start + size]
    return found


def _family(table: bytes) -> str:
    """The family in a font's name table: the name that holds every weight (16) when it has one, or else name 1."""
    _, count, strings = struct.unpack(">HHH", table[:6])
    found: dict[int, str] = {}
    for i in range(count):
        platform, _, language, number, size, start = struct.unpack(">6H", table[6 + 12 * i : 18 + 12 * i])
        if number in (1, 16) and (number not in found or (platform, language) == (3, 0x409)):  # Windows, US English
            raw = table[strings + start : strings + start + size]
            found[number] = raw.decode("latin-1" if platform == 1 else "utf-16-be", errors="replace")
    return found.get(16) or found.get(1, "")


def _range(table: bytes) -> tuple[int, int]:
    """The weights that a variable font has, from its fvar table."""
    start, _, count, size = struct.unpack(">4H", table[4:12])
    for i in range(count):
        tag, least, _, most = struct.unpack(">4slll", table[start + size * i : start + size * i + 16])
        if tag == b"wght":
            return least >> 16, most >> 16
    return 400, 400


def from_name(path: Path) -> Face:
    """What a font file's name says of it: "Lora-BoldItalic", "lora-v35-latin-700" and "Lora[wght]" are all Lora."""
    stem = re.split(r"(?i)-(?:v\d+|latin|cyrillic|greek|vietnamese)-", path.stem)[
        0
    ]  # as Google and Fontsource name them
    styles = [m.lower() for m in STYLE.findall(path.stem)]
    family = STYLE.split(stem)[0].strip(" -_") or stem
    weight = next((int(s) if s.isdigit() else WEIGHTS[s] for s in styles if s.isdigit() or s in WEIGHTS), 400)
    variable = (100, 900) if any(s.startswith(("[", "variable")) for s in styles) else None
    return Face(
        path, re.sub(r"(?<=[a-z])(?=[A-Z])", " ", family), weight, bool({"italic", "oblique"} & {*styles}), variable
    )


def face(path: Path) -> Face | None:
    """A font file, or None when it is none."""
    try:
        data = path.read_bytes()
        if data[:4] == b"wOF2":
            return from_name(path)
        if data[:4] not in (b"wOFF", b"\x00\x01\x00\x00", b"OTTO", b"true"):
            return None
        tables = _tables(data)
        about = tables["OS/2"]
        weight, _, allowed = struct.unpack(">HHH", about[4:10])
        italic = bool(struct.unpack(">H", about[62:64])[0] & 0b1000000001)  # italic, or oblique
        weights = _range(tables["fvar"]) if "fvar" in tables else None
        # Its lowest four bits say what a document may do with it, and 2 alone is "nothing without permission".
        return Face(path, _family(tables["name"]), weight, italic, weights, allowed & 0xF == 2)
    except (OSError, KeyError, ValueError, struct.error, zlib.error):
        return None


def in_folder(folder: Path) -> list[Face]:
    """The fonts in a folder and those below it, in the order of their paths."""
    paths = (
        (p for p in sorted(folder.rglob("*")) if p.suffix.lower() in KINDS and p.is_file()) if folder.is_dir() else ()
    )
    return [found for _, path in zip(range(MOST_FILES), paths, strict=False) if (found := face(path))]


def shipped(name: str) -> list[Face]:
    """The files of a font that comes with rolecrawl, or none."""
    start = next((stem for font, stem in SHIPPED.items() if key(font) == key(name)), "")
    folder = files.SHIPPED / "templates" / "fonts"
    return [from_name(p) for p in sorted(folder.glob(f"{start}-*.woff2"))] if start else []


def named(name: str, faces: Iterable[Face]) -> list[Face]:
    """The faces of the font you name. One that comes in sizes gives the size nearest to that of a CV's text."""
    faces, wanted = list(faces), key(name)
    if exact := [f for f in faces if key(f.family) == wanted]:
        return exact
    sized = {f.family for f in faces if SIZED.search(key(f.family)) and SIZED.sub("", key(f.family)) == wanted}
    if not sized:
        return []
    nearest = min(sized, key=lambda family: abs(int(re.findall(r"\d+", family)[-1]) - 12))
    return [f for f in faces if f.family == nearest]


def chosen(faces: Iterable[Face]) -> list[Face]:
    """One file for each weight and style that a CV uses, a plain one before a variable one."""
    best: dict[tuple[int, bool], Face] = {}
    faces = sorted(faces, key=lambda f: (f.weights is not None, f.path.suffix.lower() != ".woff2", f.path))
    if all(f.weights for f in faces):
        return list({f.italic: f for f in reversed(faces)}.values())
    for f in faces:
        if f.weights is None and 400 <= f.weight <= 700:
            best.setdefault((f.weight, f.italic), f)
    return list(best.values()) or [f for f in faces if f.weights is None][:1]
