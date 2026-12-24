#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools[woff]==4.69.1"]
# ///
"""Make the font files that ship with rolecrawl again, from the ones Google Fonts publishes.

    pipx run scripts/cut_fonts.py

Nothing runs this but a person who wants to change a font or check where one came from. It is the only thing here
that needs fontTools, which pipx puts in a folder of its own (the lines above name the version).

It fetches Public Sans and Newsreader at one commit of https://github.com/google/fonts, and stops when a file is not
the one that was read then. Each is a variable font, with every weight in one file. A browser prints those in an old
format (Type 3), so one plain file is made for each weight, holding only the letters of the languages of Western and
Central Europe. Nothing about a letter's shape is changed. The same files come out each time.

Both fonts are under the SIL Open Font License 1.1, which allows this. Neither reserves its name, so a cut-down copy
may keep it (https://openfontlicense.org/ofl-faq/). Each licence is saved beside its fonts, as it has to travel with
them.
"""

from __future__ import annotations

import hashlib
import io
import urllib.request
from pathlib import Path
from urllib.parse import quote

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

FONTS = Path(__file__).resolve().parent.parent / "src" / "rolecrawl" / "templates" / "fonts"
COMMIT = "ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"  # google/fonts, read on 24 December 2026
SOURCE = f"https://raw.githubusercontent.com/google/fonts/{COMMIT}/ofl/"
SHA256 = {
    "publicsans/PublicSans[wght].ttf": "d75a7dc1a27eb9e336d5b33f55489d2ecb5621bf694d5c43b2415bce2ca830a8",
    "publicsans/PublicSans-Italic[wght].ttf": "6ce292b05aa8c66bc644bedff834b4d0ddee9af75c55f98dcb28faa32a81056f",
    "publicsans/OFL.txt": "157a9e77f7580246e97c769490e2e977ae94399f9d30f4556015c41fe8c28bac",
    "newsreader/Newsreader[opsz,wght].ttf": "8a08d13f8a6c0d51be379a60af84f945f65369a67e509ee3c3bdcc421254d7c1",
    "newsreader/Newsreader-Italic[opsz,wght].ttf": "796668611f80b64d5adf182fde3b6f29ed83b4e7cbec7b96937e84ac01364792",
    "newsreader/OFL.txt": "fdfad38143ec470553cae82a1e45320bdd1b9ec70415d37bd0171051d8a4ded8",
}
# Each file made: its family, its style and weight, what it is made from, and the design size where the font has one.
CUTS: tuple[tuple[str, str, int, str, dict[str, int]], ...] = (
    ("Public Sans", "Regular", 400, "publicsans/PublicSans[wght].ttf", {}),
    ("Public Sans", "Italic", 400, "publicsans/PublicSans-Italic[wght].ttf", {}),
    ("Public Sans", "SemiBold", 600, "publicsans/PublicSans[wght].ttf", {}),
    ("Public Sans", "Bold", 700, "publicsans/PublicSans[wght].ttf", {}),
    ("Newsreader", "Regular", 400, "newsreader/Newsreader[opsz,wght].ttf", {"opsz": 14}),
    ("Newsreader", "Italic", 400, "newsreader/Newsreader-Italic[opsz,wght].ttf", {"opsz": 14}),
    ("Newsreader", "SemiBold", 600, "newsreader/Newsreader[opsz,wght].ttf", {"opsz": 14}),
)
LICENCES = {"publicsans/OFL.txt": "PublicSans-OFL.txt", "newsreader/OFL.txt": "Newsreader-OFL.txt"}
# Latin with every accent of Western and Central Europe, then the marks, arrows and currency signs a CV may hold.
LETTERS = [
    *range(0x20, 0x7F),
    *range(0xA0, 0x180),
    *(0x192, 0x2BB, 0x2BC, 0x2C6, 0x2DA, 0x2DC, 0x1E9E, 0x1EF2, 0x1EF3),
    *range(0x218, 0x21C),
    *range(0x1E80, 0x1E86),
    *range(0x2010, 0x2016),
    *range(0x2018, 0x201F),
    *(0x2020, 0x2021, 0x2022, 0x2026, 0x202F, 0x2030, 0x2032, 0x2033, 0x2039, 0x203A, 0x2044, 0x20AC, 0x20B9, 0x20BA),
    *(0x2116, 0x2122, 0x2190, 0x2191, 0x2192, 0x2193, 0x2212, 0x2248, 0x2260, 0x2264, 0x2265, 0x25CF),
]
FEATURES = [
    "kern",
    "liga",
    "calt",
    "ccmp",
    "locl",
    "mark",
    "mkmk",
    "lnum",
    "pnum",
    "tnum",
    "case",
    "cpsp",
    "smcp",
    "c2sc",
]
FAMILY, STYLE, FULL, POSTSCRIPT = (1, 16), (2, 17), 4, 6  # the numbers of these names in a font's name table


def fetched(name: str) -> bytes:
    """One file of google/fonts at COMMIT, or a stop when it is not the file that was read then."""
    with urllib.request.urlopen(SOURCE + quote(name), timeout=60) as r:  # noqa: S310 - SOURCE is https
        data: bytes = r.read()
    if hashlib.sha256(data).hexdigest() != SHA256[name]:
        raise SystemExit(f"{name} is not the file this script was written for: read it, then change SHA256.")
    return data


def cut(source: bytes, family: str, style: str, weight: int, axes: dict[str, int]) -> bytes:
    """One weight of a variable font as a WOFF2 file, with only LETTERS and its own name."""
    font = instancer.instantiateVariableFont(
        TTFont(io.BytesIO(source), recalcTimestamp=False), {**axes, "wght": weight}
    )
    whole = {FULL: f"{family} {style}", POSTSCRIPT: f"{family.replace(' ', '')}-{style}"}
    whole |= dict.fromkeys(FAMILY, family) | dict.fromkeys(STYLE, style)
    for record in list(font["name"].names):
        if record.nameID in whole:
            record.string = whole[record.nameID]
        elif record.nameID in (21, 22, 25):  # names that only a variable font has
            font["name"].names.remove(record)
    font["OS/2"].usWeightClass = weight
    options = Options()
    options.flavor, options.hinting, options.notdef_outline = "woff2", False, True
    options.layout_features = FEATURES
    options.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14, 16, 17]  # its copyright and licence stay in the file
    subsetter = Subsetter(options)
    subsetter.populate(unicodes=LETTERS)
    subsetter.subset(font)
    font.flavor = "woff2"
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def main() -> None:
    sources = {name: fetched(name) for name in SHA256}
    FONTS.mkdir(exist_ok=True)
    for name, saved in LICENCES.items():
        (FONTS / saved).write_bytes(sources[name])
    for family, style, weight, name, axes in CUTS:
        path = FONTS / f"{family.replace(' ', '')}-{style}.woff2"
        path.write_bytes(cut(sources[name], family, style, weight, axes))
        print(f"{path.name}  {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
