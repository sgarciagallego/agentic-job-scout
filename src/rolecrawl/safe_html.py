"""Clean the part of a CV or letter that the AI wrote, by a list of what is allowed.

A draft is shaped by advert text a stranger wrote, so nothing in it is taken as it stands. It is read with
the standard library's html.parser, and written again from what was read: a tag, an attribute or an address
is kept only when a list here names it. Text and values are escaped as they are written. So every "<" in
what comes out starts a tag this module wrote, however odd the HTML that went in, and however another
parser would have read it.

Your own master CV is trusted. An element, an attribute's value or a style sheet that stands in it as it is
may stand in a draft too, even when no list names it. What runs code or loads a page is never kept.

A style sheet is kept only when it is your own. Its text cannot be escaped, and a browser reads the text of
one inside an <svg> as markup, where html.parser does not.
"""

from __future__ import annotations

import functools
import html
import re
from html.parser import HTMLParser


def _names(text: str) -> frozenset[str]:
    return frozenset(text.split())


# Drawn icons. None of these can name another file, hold HTML or change over time.
ICONS = _names("svg g path circle ellipse line polygon polyline rect")
ELEMENTS = ICONS | _names(
    """
    a abbr address article aside b bdi bdo big blockquote br caption center cite code col colgroup data dd del
    dfn div dl dt em figcaption figure font footer h1 h2 h3 h4 h5 h6 header hgroup hr i img ins kbd li
    main mark nav ol p pre q s samp section small span strike strong sub sup table tbody td tfoot th
    thead time tr tt u ul var wbr
    """
)
VOID = _names("area base br col embed hr img input link meta param source track wbr")
ATTRIBUTES = _names(
    """
    abbr align alt border cellpadding cellspacing class color colspan datetime dir face height hidden
    href id itemprop itemscope itemtype lang rel reversed role rowspan scope size span src start style
    tabindex target title translate type valign value width cx cy d fill fill-opacity fill-rule clip-rule
    focusable opacity points preserveaspectratio r rx ry stroke stroke-dasharray stroke-linecap stroke-linejoin
    stroke-opacity stroke-width transform version viewbox x x1 x2 xmlns y y1 y2
    """
)
NAMED_BY_YOU = re.compile(r"(?:data|aria)-[a-z0-9_.-]+")  # inert whatever they hold, but for these
# Attributes that take text from another element, which may be a hidden one, into the PDF. Never kept.
FROM_ELSEWHERE = _names(
    """
    aria-labelledby aria-describedby aria-details aria-owns aria-controls aria-flowto aria-activedescendant
    aria-errormessage
    """
)
# An icon's label and description print nowhere, and reach the PDF as its alternative text or its title. So one
# is kept only when its whole text is your own, and holds no placeholder.
LABELS = _names("title desc metadata")
# Attributes read as CSS, so checked as CSS.
CSS = frozenset(("style", "fill", "stroke", "transform"))
# Never kept, not even from your master CV. The first set goes with everything inside it.
WITH_CONTENTS = _names(
    """
    script iframe frameset object applet portal template form noscript noembed noframes xmp plaintext
    """
)
NEVER = WITH_CONTENTS | _names("html head body title meta base link frame embed style") | LABELS
ELEMENT_NAME = re.compile(r"[a-z][a-z0-9-]*")
ATTRIBUTE_NAME = re.compile(r"[a-z_][a-z0-9_:.-]*")

# What draft.py adds to your master CV's first style sheet for a letter, so that sheet still counts as yours.
LETTER_STYLE = ".letter { font-size: 10.5pt; line-height: 1.5; }\n.letter p { margin: 0 0 8pt; }\n.letter .sig { margin-top: 10pt; }"
LINK_SCHEMES = ("http", "https", "mailto", "tel")
SCHEME = re.compile(r"([a-z][a-z0-9+.-]*):", re.I)
CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
EMBEDDED = re.compile(r"data:image/(?:png|jpe?g|gif|webp|svg\+xml)[;,][^\"'()<>\\\s]*", re.I)
# The CSS functions that compute, colour, draw or place. None can name an address.
FUNCTIONS = _names(
    """
    calc min max clamp var env counter counters rgb rgba hsl hsla hwb lab lch oklab oklch color color-mix repeat
    minmax fit-content linear-gradient radial-gradient conic-gradient repeating-linear-gradient
    repeating-radial-gradient translate translatex translatey scale scalex scaley rotate skew skewx skewy matrix
    cubic-bezier
    """
)
CALL = re.compile(r"([^\s(){}\[\]:;,!+*/<>=\"'.#]*)\(")


def link(value: str) -> bool:
    """Whether an address may be linked to: a web, mail or phone address, or a place in the page.

    A relative one would put the path of the page's temporary folder in the PDF.
    """
    value = value.strip(" \t\n\r\f")
    if CONTROLS.search(value):
        return False
    if scheme := SCHEME.match(value):
        return scheme.group(1).lower() in LINK_SCHEMES
    return value.startswith("#")


def css(value: str) -> bool:
    """Whether an attribute's CSS loads nothing.

    An escape or a comment could spell or split a function's name another way, so CSS with one is refused.
    """
    if re.search(r"[@{}<\\]|/\*", value):
        return False
    return all(not name or name.lower() in FUNCTIONS for name in CALL.findall(value))


def allowed(tag: str, name: str, value: str) -> bool:
    """Whether the lists let this element have this attribute with this value."""
    if name == "href":
        return tag == "a" and link(value)
    if name == "src":
        return tag == "img" and bool(EMBEDDED.fullmatch(value))  # a file only when your master CV names it
    if name in CSS:
        return css(value)
    return name in ATTRIBUTES or bool(NAMED_BY_YOU.fullmatch(name))


class _Own(HTMLParser):
    """What stands in your master CV: its elements, each attribute with its value, its style sheets and its text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: set[str] = set()
        self.values: set[tuple[str, str, str]] = set()
        self.sheets: set[str] = set()
        self.labels: set[str] = set()
        self.text: list[str] = []
        self._label: list[str] | None = None
        self._sheet: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.elements.add(tag)
        self.values.update((tag, name, value or "") for name, value in attrs)
        self._sheet = [] if tag == "style" else None
        if tag in LABELS:
            self._label = []

    def handle_data(self, data: str) -> None:
        if self._sheet is not None:
            self._sheet.append(data)
            return
        self.text.append(data)
        if self._label is not None:
            self._label.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "style" and self._sheet is not None:
            self.sheets.add("".join(self._sheet).strip())
            self._sheet = None
        elif tag in LABELS and self._label is not None:
            self.labels.add("".join(self._label).strip())
            self._label = None


@functools.lru_cache(maxsize=4)
def _own(master: str) -> _Own:
    return _read(_Own(), master)


def _read[P: HTMLParser](parser: P, text: str) -> P:
    # A NUL is dropped by a browser in text. "<![" can stop html.parser with an AssertionError, and is only
    # ever a comment in HTML.
    parser.feed(text.replace("\x00", "").replace("<![", "&lt;!["))
    parser.close()
    return parser


class _Cleaner(HTMLParser):
    """Writes again what it reads, keeping only what is allowed or your own (see the module)."""

    def __init__(self, own: _Own, printing: bool) -> None:
        super().__init__(convert_charrefs=True)
        self.own = own
        self.printing = printing
        self.out: list[str] = []
        self.open: dict[str, int] = {}  # how many of each element are open, so no stray end tag is written
        self.held: list[str] = []  # the values of attributes the lists let through that are not your own
        self._skip, self._depth = "", 0  # inside an element left out with its contents
        self._sheet: list[str] | None = None
        self._sheet_tag = ""
        self._label: list[str] | None = None
        self._label_tag = self._label_name = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._skip:
            self._depth += tag == self._skip
        elif tag in WITH_CONTENTS:
            self._skip, self._depth = tag, 1
        elif self._label is not None:
            return  # an element inside a label: only its text counts
        elif tag in LABELS:
            self._label, self._label_name = [], tag
            self._label_tag = f"<{tag}{''.join(self._attributes(tag, attrs))}>"
        elif tag == "style":
            self._sheet = []
            self._sheet_tag = f"<style{''.join(self._attributes(tag, attrs))}>"
        elif self._keeps(tag):
            self.out.append(f"<{tag}{''.join(self._attributes(tag, attrs))}>")
            if tag not in VOID:
                self.open[tag] = self.open.get(tag, 0) + 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # "/>" ends an element inside an <svg> only. Anywhere else a browser reads it as a start tag.
        self.handle_starttag(tag, attrs)
        if (self.open.get("svg") and tag not in VOID) or tag in LABELS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self._skip:
            self._depth -= tag == self._skip
            self._skip = self._skip if self._depth else ""
        elif self._label is not None:
            if tag == self._label_name:
                label, self._label = "".join(self._label), None
                if self.open.get("svg") and label.strip() in self.own.labels and "[" not in label:
                    self.out.append(f"{self._label_tag}{html.escape(label, quote=False)}</{tag}>")
        elif tag == "style" and self._sheet is not None:
            sheet = "".join(self._sheet)
            self._sheet = None
            if sheet.strip().removesuffix(LETTER_STYLE).strip() in self.own.sheets:
                self.out.append(self._sheet_tag + sheet.replace("&lt;![", "<![") + "</style>")  # as _read found it
        elif self.open.get(tag):
            self.open[tag] -= 1
            self.out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        if self._label is not None:
            self._label.append(data)
        elif self._sheet is not None:
            self._sheet.append(data)
        else:
            self.out.append(html.escape(data, quote=False).replace("\xa0", "&nbsp;"))

    def _keeps(self, tag: str) -> bool:
        return tag in ELEMENTS or (tag in self.own.elements - NEVER and bool(ELEMENT_NAME.fullmatch(tag)))

    def _attributes(self, tag: str, attrs: list[tuple[str, str | None]]) -> list[str]:
        kept: dict[str, str] = {}
        seen = set()
        for name, given in attrs:
            value = given or ""
            if name in seen or not ATTRIBUTE_NAME.fullmatch(name):  # a browser keeps the first of two
                continue
            seen.add(name)
            yours = (tag, name, value) in self.own.values
            if name.startswith("on") or name in FROM_ELSEWHERE or (yours and runs(value)):
                continue
            if not (yours or allowed(tag, name, value)):
                if name == "href" and tag == "a":
                    kept[name] = ' href="#"'  # still a link to look at, going nowhere
                continue
            safe = html.escape(value).replace("&#x27;", "'").replace("\xa0", "&nbsp;")
            if not yours:
                self.held.append(value)
                if self.printing:  # so no private value is filled in here (render.filled)
                    safe = safe.replace("[", "&#91;")
            kept[name] = f" {name}" if given is None else f' {name}="{safe}"'
        return list(kept.values())


def runs(value: str) -> bool:
    """Whether an address runs code or reads a local file."""
    return bool(re.match(r"(?i)(?:javascript|vbscript|file|data:text/html)", re.sub(r"[\x00-\x20]", "", value)))


def cleaned(text: str, master: str = "", printing: bool = False) -> str:
    """HTML that the AI wrote with only what is allowed, or stands in `master`, your master CV.

    With `printing`, the "[" of a placeholder in an attribute is written as a character reference, so
    render.filled finds placeholders only in text and in what your master CV holds.
    """
    return "".join(_read(_Cleaner(_own(master), printing), text).out)


def words(page: str) -> str:
    """All the text and attribute values of your master CV, without its comments and style sheets."""
    own = _own(page)
    return "\n".join(["".join(own.text), *(value for _, _, value in own.values)])


def in_attributes(text: str, names: set[str], master: str = "") -> set[str]:
    """The placeholders among `names` that stand in an attribute of the HTML, and not so in your master CV."""
    held = _read(_Cleaner(_own(master), printing=False), text).held
    return {name for name in names if any(f"[{name}]" in value for value in held)}
