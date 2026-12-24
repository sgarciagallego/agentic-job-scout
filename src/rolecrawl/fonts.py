"""Which fonts a page asks for, and which ones its PDF was printed in.

A browser that cannot find a font prints in another one and says nothing. So the two are compared after a
print (check_look.py): what each piece of text asks for, read from the page's own styles, and what the PDF holds.

The styles are read as far as a CV needs: the last rule wins, by weight, and a font passes down to what is
inside. A selector that is not understood here is left out, so a page is never blamed for what it may not ask. Text
that is not printed is left out too, and so is text with no letter or number that a font for English would have: a
browser takes another font for each letter that the one it was given lacks.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

from .safe_html import VOID, _names

# Font names that leave the choice to the computer, and the words that pass on what is above.
GENERIC = _names(
    """
    serif sans-serif monospace cursive fantasy system-ui ui-serif ui-sans-serif ui-monospace ui-rounded math emoji
    fangsong -apple-system blinkmacsystemfont
    """
)
PASSED_DOWN = frozenset(("inherit", "initial", "unset", "revert", "revert-layer"))
# Fonts made to take the same room as one that few systems but its own may ship, so each stands for the other. From
# fontconfig's list (conf.d/30-metric-aliases.conf), which is what gives a Linux computer its Arial.
ALIKE = (
    ("arial", "helvetica", "helveticaneue", "liberationsans", "arimo", "nimbussans", "texgyreheros", "albany"),
    ("times", "timesnewroman", "liberationserif", "tinos", "nimbusroman", "texgyretermes", "thorndale"),
    ("courier", "couriernew", "liberationmono", "cousine", "nimbusmono", "texgyrecursor", "cumberland"),
    ("calibri", "carlito"),
    ("cambria", "caladea"),
    ("georgia", "gelasio"),
)
# How the names of fonts start that come with Windows, macOS, Microsoft Office or a Linux desktop. A list that begins
# with one is meant to print in another of its fonts on a computer without it. From Microsoft's and Apple's own lists:
# learn.microsoft.com/en-us/typography/fonts/windows_11_font_list and support.apple.com/en-gb/120414.
SHIPPED = tuple(
    _names(
        """
        americantypewriter aptos arial athelas avenir bahnschrift baskerville bigcaslon bodoni72 bookantiqua calibri
        cambria candara cantarell centurygothic charter cochin comicsans consolas constantia copperplate corbel courier
        dejavu didot franklingothic futura garamond geneva georgia gillsans helvetica hoeflertext impact iowanoldstyle
        liberation lucida marion menlo microsoftsansserif monaco newyork noto optima palatino ptmono ptsans ptserif
        rockwell segoe seravek sfmono sfpro sitka superclarendon sylfaen tahoma times trebuchet ubuntu verdana
        """
    )
)
# What a browser prints in when nothing the page names is there, on the systems rolecrawl runs on.
LAST_RESORT = ("arial", "courier", "dejavu", "helvetica", "liberation", "menlo", "nimbus", "noto", "times")
FONT_NAME = re.compile(rb"/FontName\s*/([^\s/<>\[\]()]+)")
MAX_PDF = 32 * 1024 * 1024  # as check_docs.MAX_PDF: a document Chromium prints is well under a megabyte
SIZE = r"(?:[\d.]+(?:%|[a-z]+)|(?:xx?-|xxx-)?(?:small|large)|medium|smaller|larger|calc\([^)]*\)|var\([^)]*\))"
SHORTHAND = re.compile(rf"(?is)(?:^|\s){SIZE}(?:\s*/\s*(?:[\d.]+(?:%|[a-z]+)?|normal|var\([^)]*\)))?\s+(.+)$")
COMPOUND = re.compile(r"([a-z][\w-]*|\*)?((?:[.#][\w-]+|::?[\w-]+)*)", re.I)
# Media that are not paper, at the start of what a <link> or an @media is for.
NOT_PAPER = re.compile(
    r"(?i)\s*(?:(?:only\s+)?(?:screen|speech|aural|braille|embossed|handheld|projection|tty|tv)\b|not\s+(?:print|all)\b"
    r"|.*prefers-color-scheme\s*:\s*dark)"
)
SLANTED = ("address", "cite", "dfn", "em", "i", "var")  # what a browser sets in italics and in bold by itself
BOLD = ("b", "h1", "h2", "h3", "h4", "h5", "h6", "strong", "th")
WEIGHTS = {"normal": 400, "bold": 700, "bolder": 700, "lighter": 300}
IN_HEAD = frozenset(("title", "style", "script", "noscript", "template"))  # that may hold text
NO_TEXT = IN_HEAD | {"head"}
IN_MOST_FONTS = re.compile(r"[A-Za-z0-9\u00c0-\u024f]")  # Latin letters, plain and with accents, and the numbers


# ---------- what the PDF was printed in ----------


def printed(pdf: Path) -> list[str]:
    """The fonts inside a PDF by the names their files give them, such as "LiberationSerif-Bold". Empty when unread.

    Chromium writes each font's description uncompressed, so nothing has to be unpacked.
    """
    try:
        with pdf.open("rb") as f:
            data = f.read(MAX_PDF)
    except OSError:
        return []
    names = (re.sub(rb"#([0-9a-fA-F]{2})", lambda m: bytes([int(m[1], 16)]), n) for n in FONT_NAME.findall(data))
    return sorted({n.decode("utf-8", "replace").split("+")[-1] for n in names})


def shown(name: str) -> str:
    """A font's name as people write it: "LiberationSerif-Bold" is "Liberation Serif"."""
    family = re.sub(r"(?:PS)?MT$", "", name.split("-")[0])
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", family).replace("Deja Vu", "DejaVu")


# ---------- what the page asks for ----------


@dataclass
class Element:
    """One element of a page, with its attributes and the element it stands in."""

    tag: str
    attributes: dict[str, str]
    parent: Element | None
    text: str = ""  # its own, without that of the elements in it
    ids: frozenset[str] = field(init=False)
    classes: frozenset[str] = field(init=False)

    def __post_init__(self) -> None:
        self.ids, self.classes = (frozenset(self.attributes.get(name, "").split()) for name in ("id", "class"))

    def above(self) -> Iterator[Element]:
        """This element and each one it stands in, from the inside out."""
        at: Element | None = self
        while at:
            yield at
            at = at.parent


class Page(HTMLParser):
    """A page's elements, and the text of the style sheets that count in print."""

    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: list[Element] = []
        self.sheets: list[str] = []
        self._on_paper: list[bool] = []
        self._at: Element | None = None
        self.feed(text.replace("<![", "&lt;!["))  # which can stop html.parser with an AssertionError (safe_html._read)
        self.close()
        printed = [sheet for sheet, used in zip(self.sheets, self._on_paper, strict=True) if used]
        self.sheets = [re.sub(r"(?s)/\*.*?\*/|<!--|-->", " ", sheet) for sheet in printed]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._at and self._at.tag == "head" and tag not in IN_HEAD | {"base", "link", "meta"}:
            self._at = self._at.parent  # HTML lets a page leave out </head>: what cannot stand in it closes it
        # A browser keeps the first of two attributes with one name.
        element = Element(tag, {name: value or "" for name, value in reversed(attrs)}, self._at)
        self.elements.append(element)
        if tag == "style":
            self.sheets.append("")
            self._on_paper.append(on_paper(element.attributes.get("media", "")))
        if tag not in VOID:
            self._at = element

    def handle_endtag(self, tag: str) -> None:
        for element in self._at.above() if self._at else ():
            if element.tag == tag:
                self._at = element.parent
                return

    def handle_data(self, data: str) -> None:
        if self._at and self._at.tag == "style":
            self.sheets[-1] += data
        elif self._at and data.strip() and self._at.tag not in NO_TEXT:
            self._at.text += data


@dataclass(frozen=True)
class Rule:
    """What one selector gives, and what decides between it and another: (important, ids, classes, tags, order)."""

    parts: tuple[tuple[str, str, frozenset[str], frozenset[str]], ...]  # (what joins it to the last, tag, ids, classes)
    given: tuple[str, ...]  # the fonts, or the one value of another property
    weight: tuple[int, int, int, int, int]

    def chooses(self, element: Element) -> bool:
        """Whether the selector's last part is this element, and the parts before it stand around it."""
        return self._from(len(self.parts) - 1, element)

    def _from(self, n: int, element: Element) -> bool:
        joined, tag, ids, classes = self.parts[n]
        if tag not in ("", "*", element.tag) or not (ids <= element.ids and classes <= element.classes):
            return False
        if n == 0:
            return True
        around = list(element.above())[1:]
        return any(self._from(n - 1, e) for e in (around[:1] if joined == ">" else around))


@dataclass(frozen=True)
class Face:
    """One @font-face rule: the font it is part of, every src it gives, and the text it is for."""

    family: str
    sources: tuple[str, ...]
    italic: bool = False
    weights: tuple[int, int] = (400, 400)  # the lightest and the heaviest


def taken(faces: Sequence[Face], italic: bool, weight: int) -> list[Face]:
    """The rules of one font that a browser takes for text of this style and weight: more than one when each has other
    letters. By https://www.w3.org/TR/css-fonts-4/#font-style-matching.
    """

    def far(face: Face) -> tuple[int, int]:
        light, heavy = face.weights
        if light <= weight <= heavy:
            return -2, 0
        lighter = heavy < weight
        first = not lighter if weight > 500 else lighter
        if 400 <= weight <= 500 and not lighter and light <= 500:
            return -1, light - weight
        return int(not first), weight - heavy if lighter else light - weight

    of_style = [face for face in faces if face.italic == italic] or list(faces)
    nearest = min(map(far, of_style), default=None)
    return [face for face in of_style if far(face) == nearest]


@dataclass(frozen=True)
class Drawn:
    """How some text of a page is set: the fonts it asks for, in order, and its style and weight."""

    fonts: tuple[str, ...]
    italic: bool
    weight: int


def _by_itself(tags: Iterable[str], value: str) -> list[Rule]:
    """What a browser gives these elements before any style of the page."""
    return [Rule((("", tag, frozenset(), frozenset()),), (value,), (0, 0, 0, 0, -1)) for tag in tags]


@dataclass
class Styles:
    """What a page's style sheets say about fonts, and about what is not printed."""

    rules: list[Rule] = field(default_factory=lambda: _by_itself(("code", "kbd", "pre", "samp", "tt"), "monospace"))
    faces: list[Face] = field(default_factory=list)
    variables: dict[str, str] = field(default_factory=dict)
    seen: dict[str, list[Rule]] = field(
        default_factory=lambda: {
            "display": [],
            "visibility": [],
            "font-style": _by_itself(SLANTED, "italic"),
            "font-weight": _by_itself(BOLD, "bold"),
        }
    )

    def drawn(self, element: Element, fonts: tuple[str, ...]) -> Drawn:
        """How an element's text is set, in these fonts."""
        style, weight = (
            next(filter(None, (self._value(at, name) for at in element.above())), "normal")
            for name in ("font-style", "font-weight")
        )
        return Drawn(fonts, style.startswith(("italic", "oblique")), _weight(weight))

    def may_print(self, selector: str, elements: Iterable[Element]) -> bool:
        """Whether a rule is for any of these elements. One that is not followed here may be."""
        parts = [_parts(one) for one in selector.split(",")]
        rules = [Rule(p, (), (0, 0, 0, 0, 0)) for p in parts if p]
        return len(rules) < len(parts) or any(rule.chooses(element) for rule in rules for element in elements)

    def printed(self, element: Element) -> bool:
        """Whether an element's text is printed: nothing hides it, or what it stands in."""
        shown = ""
        for at in element.above():
            if (self._value(at, "display") or ("none" if "hidden" in at.attributes else "")) == "none":
                return False
            shown = shown or self._value(at, "visibility")  # the nearest one decides
        return shown not in ("hidden", "collapse")

    def _value(self, element: Element, name: str) -> str:
        """What an element's own styles give for one of the properties in `seen`, or ""."""
        own = {n: value for n, value, _ in _longhand(element.attributes.get("style", ""), self.variables)}.get(name)
        rules = [r for r in self.seen[name] if r.chooses(element)]
        best = max(rules, key=lambda r: r.weight) if rules else None
        given = own.lower() if own and not (best and best.weight[0]) else best.given[0] if best else ""
        return "" if name.startswith("font") and given in PASSED_DOWN else given


def _weight(value: str) -> int:
    """A font-weight as a number, and as 400 when it cannot be told."""
    return WEIGHTS.get(value) or (int(value) if re.fullmatch(r"[1-9]\d{0,2}", value) else 400)


def on_paper(media: str) -> bool:
    """Whether what a <link> or an @media is for takes in a printed page. Yes when that cannot be told."""
    return any(not NOT_PAPER.match(one) for one in media.split(","))


def rules(css: str) -> Iterator[tuple[str, str]]:
    """Each rule of a style sheet as (what stands before its braces, what is between them), print rules opened up."""
    start = at = 0
    while (opened := css.find("{", at)) >= 0:
        depth, end = 1, opened + 1
        while depth and end < len(css):
            depth += {"{": 1, "}": -1}.get(css[end], 0)
            end += 1
        before, inside = css[start:opened].rsplit(";", 1)[-1].strip(), css[opened + 1 : end - (not depth)]
        if m := re.match(r"(?i)@(media|supports|layer)\b", before):
            if m[1].lower() != "media" or on_paper(before[m.end() :]):
                yield from rules(inside)
        else:
            yield before, inside
        start = at = end


def _declared(block: str) -> Iterator[tuple[str, str, bool]]:
    """Each property of a rule as (name, value, whether it is important)."""
    for part in re.findall(r"""(?:"[^"]*"|'[^']*'|\([^)]*\)|[^;"'(])+""", re.sub(r"\{[^{}]*\}", ";", block)):
        name, colon, value = part.partition(":")
        if colon:
            important = re.sub(r"(?i)\s*!\s*important\s*$", "", value)
            yield (
                name.strip() if name.strip().startswith("--") else name.strip().lower(),
                important.strip(),
                (important != value),
            )


def _longhand(block: str, variables: dict[str, str]) -> Iterator[tuple[str, str, bool]]:
    """What `_declared` gives, with the style and the weight that a `font` sets besides the font."""
    for name, given, important in _declared(block):
        value = _filled(given, variables)
        yield name, value, important
        if name == "font" and (font := SHORTHAND.search(value)):
            words = value[: font.start()].lower().split()
            yield "font-style", next((w for w in words if w in ("italic", "oblique")), "normal"), important
            yield "font-weight", next((w for w in words if w in WEIGHTS or w.isdecimal()), "normal"), important


def names(value: str) -> tuple[str, ...]:
    """The fonts a `font-family` lists, without their quotes."""
    listed = re.findall(r"""\s*("[^"]*"|'[^']*'|[^,]+)\s*(?:,|$)""", value)
    return tuple(re.sub(r"\s+", " ", n.strip().strip("\"'")).strip() for n in listed)


def _filled(value: str, variables: dict[str, str]) -> str:
    """A value with each var() in it replaced by what the variable holds, which may name another."""

    def held(m: re.Match[str]) -> str:
        return variables.get(str(m[1]), str(m[2] or "inherit"))

    for _ in range(3):
        value = re.sub(r"var\(\s*(--[\w-]+)\s*(?:,([^()]*))?\)", held, value)
    return value


def _fonts(block: str, variables: dict[str, str]) -> tuple[tuple[str, ...], bool] | None:
    """The fonts a rule gives, and whether it is important, or None when it says nothing of fonts."""
    found = None
    for name, value, important in _declared(block):
        if name not in ("font", "font-family"):
            continue
        listed = _filled(value, variables)
        if name == "font":
            shorthand = SHORTHAND.search(listed)
            listed = shorthand[1] if shorthand else "inherit"
        given = names(listed)
        if given and given[0].lower() not in PASSED_DOWN:
            found = given, important
    return found


def _parts(selector: str) -> tuple[tuple[str, str, frozenset[str], frozenset[str]], ...] | None:
    """A selector's parts, or None for one this module does not follow."""
    parts, joined = [], ""
    for word in re.sub(r"\s*>\s*", " > ", selector.strip()).split():
        if word == ">":
            joined = ">"
            continue
        m = COMPOUND.fullmatch(word)
        if not m:
            return None
        tag, rest = (m[1] or "").lower(), m[2]
        if ":root" in rest and not tag:
            tag, rest = "html", rest.replace(":root", "")
        if ":" in rest:
            return None
        parts.append(
            (joined, tag, frozenset(re.findall(r"#([\w-]+)", rest)), frozenset(re.findall(r"\.([\w-]+)", rest)))
        )
        joined = ""
    return tuple(parts) or None


def styles(sheets: list[str]) -> Styles:
    """What a page's style sheets give, after what every browser has for some elements."""
    out = Styles()
    blocks = [b for sheet in sheets for b in rules(sheet)]
    out.variables = {name: value for _, b in blocks for name, value, _ in _declared(b) if name.startswith("--")}
    for order, (before, block) in enumerate(blocks):
        declared = list(_longhand(block, out.variables))
        if before.lower() == "@font-face":
            last = {name: value.lower() for name, value, _ in declared}
            family = names(next((value for name, value, _ in declared if name == "font-family"), ""))
            weights = [_weight(w) for w in last.get("font-weight", "").split()] or [400]
            if family:  # with every src, as a font kit gives a second one for all browsers but the oldest
                sources = tuple(value for name, value, _ in declared if name == "src")
                italic = last.get("font-style", "").startswith(("italic", "oblique"))
                out.faces.append(Face(family[0], sources, italic, (min(weights), max(weights))))
            continue
        if before.startswith("@"):
            continue
        given: list[tuple[list[Rule], tuple[str, ...], bool]] = [
            (out.seen[name], (value.lower(),), important) for name, value, important in declared if name in out.seen
        ]
        if fonts := _fonts(block, out.variables):
            given.append((out.rules, *fonts))
        for parts in filter(None, map(_parts, before.split(",") if given else ())):
            ids, classes = sum(len(p[2]) for p in parts), sum(len(p[3]) for p in parts)
            tags = sum(p[1] not in ("", "*") for p in parts)
            for chosen, value, important in given:
                chosen.append(Rule(parts, value, (int(important), ids, classes, tags, order)))
    return out


def texts(page: Page) -> list[Drawn]:
    """Each way that the page's printed text is set, once."""
    found = styles(page.sheets)
    drawn: dict[Drawn, None] = {}
    for element in page.elements:
        if not IN_MOST_FONTS.search(element.text) or not found.printed(element):
            continue
        for at in element.above():
            own = _fonts(at.attributes.get("style", ""), found.variables)
            rules = [r for r in found.rules if r.chooses(at)]
            best = max(rules, key=lambda r: r.weight) if rules else None
            if own and not (best and best.weight[0] and not own[1]):
                drawn[found.drawn(element, own[0])] = None
                break
            if best:
                drawn[found.drawn(element, best.given)] = None
                break
    return list(drawn)


def asked(page: Page) -> list[tuple[str, ...]]:
    """The font lists that the page's printed text is set in, each once."""
    return list(dict.fromkeys(text.fonts for text in texts(page)))


# ---------- the two compared ----------


def _plain(name: str) -> set[str]:
    """A name's spellings to compare by: lower case, letters and digits only, and "ö" both as "o" and as "oe"."""
    german = "".join({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}.get(c, c) for c in name.lower())
    bare = "".join(c for c in unicodedata.normalize("NFKD", name.lower()) if not unicodedata.combining(c))
    return {re.sub(r"[\W_]", "", spelling) for spelling in (german, bare)} - {""}


def same(asked_for: str, name: str) -> bool:
    """Whether a printed font is the one asked for, or made to stand for it."""
    wanted = _plain(asked_for)
    for group in ALIKE:
        if wanted & set(group):
            wanted |= set(group)
    return any(given.startswith(w) for given in _plain(name) for w in wanted)


def among(name: str, others: Iterable[str]) -> bool:
    """Whether a font is one of these, whatever their capitals and spaces: CSS takes "lora" for "Lora"."""
    return any(_plain(name) & _plain(other) for other in others)


def missing(
    lists: Sequence[tuple[str, ...]], names_printed: Sequence[str], loaded: frozenset[str] = frozenset()
) -> list[tuple[str, list[str]]]:
    """The fonts asked for first that are not among the printed ones, each with what was printed in its place.

    Nothing when no font could be read from the PDF. Nothing either when the list begins with a font that some system
    ships, and the one printed is another that it names: such a list is made to do that.

    `loaded` has the names of the fonts the page loads itself, and of their files. A font's file may call it
    something else than the page does. So when the PDF has a font that nothing accounts for, and that no browser
    falls back on, it is taken to be the one asked for, and nothing is said.
    """
    if not names_printed:
        return []
    every = names_printed
    names_printed = [n for n in names_printed if not any(same(f, n) for f in loaded)]
    firsts = {fonts[0]: fonts for fonts in lists if fonts[0].lower() not in GENERIC and not among(fonts[0], loaded)}
    gone = {f: rest[1:] for f, rest in firsts.items() if not any(same(f, n) for n in every)}
    out = []
    for font, others in gone.items():
        named = (o for o in others if o.lower() not in GENERIC)
        instead = next(filter(None, ([n for n in every if same(o, n)] for o in named)), [])
        if instead and any(p.startswith(SHIPPED) for p in _plain(font)):
            continue
        left = [n for n in names_printed if not any(same(f, n) for f in firsts if f not in gone) and n not in instead]
        if all(any(p.startswith(LAST_RESORT) for p in _plain(n)) for n in left):
            out.append((font, sorted({shown(n) for n in instead or left})))
    return out
