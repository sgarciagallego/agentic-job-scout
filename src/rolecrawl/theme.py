"""The look of a CV and its letter, made from the ten settings in LOOK (settings.py).

A master CV without styles gets a theme: one style sheet in the head of each draft, and what stands above its first
<h2> in one box. The style sheet is written into the draft and never into your master CV. So a draft keeps the look it
was made with, and a later one can be better.

Styles of your own always win. While none of the ten is in config.toml, a master CV that has some is left exactly as
it is. Once one is set, it is given the accent and the fonts as CSS variables, which it may use or not.

The template that `init` copies had styles until version 5.14.0. One whose styles nobody changed prints as it did
until one of the ten is set, and then gets the theme.
"""

from __future__ import annotations

import colorsys
import hashlib
import html
import re
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

from . import files, fonts, master_cv, places, typefaces, ui
from .safe_html import VOID
from .settings_file import Config

# A comment or a style block, whichever starts first: Word writes a page's styles inside a comment in the block.
STYLE = re.compile(r"(?is)<!--.*?-->|<style\b[^>]*>(.*?)</style\s*>")
MARK = "/* rolecrawl's {} theme, from the settings in config.toml. */"
MARKED = re.compile(r"/\* rolecrawl's (\w+) theme, ")
# The style blocks that templates/master-cv.html has shipped with, as style_key gives them. It has none now.
SHIPPED_STYLES = frozenset(
    (
        "8029fe67e1f0bf997b97c75838f07bceaa0bfdd68193340258d3065e8ab71be9",  # up to 5.14.0
        "8e9fc730e7cf0e0914bf338a6ca69a9366b2f9ed22af179a474b77c62a66cc4b",  # after it, until themes came
    )
)
AS_LETTER = re.compile(r"(?i)@page\s*\{\s*size:\s*letter\b")
IMAGES = (".svg", ".png", ".jpg", ".jpeg", ".webp")
LEAST = 4.5  # the contrast that text needs: https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html
FALLBACK = {"Public Sans": "Arial, 'Liberation Sans', sans-serif", "Newsreader": "Georgia, 'Liberation Serif', serif"}


@dataclass(frozen=True)
class Theme:
    """What one theme brings: its font for headings and for text, and its colour. Its styles are in templates/themes/."""

    heading: str
    body: str
    accent: str


THEMES = {
    "clear": Theme("Public Sans", "Public Sans", "#1F5673"),
    "classic": Theme("Newsreader", "Newsreader", "#7A2E2E"),
    "banner": Theme("Public Sans", "Public Sans", "#1E4D43"),
}
# spacing: the height of a line, how much of each gap is kept, and the page's margins in mm: above and below, at a side.
SPACING = {"compact": (1.36, 0.82, 15, 17), "normal": (1.46, 1.0, 17, 20), "roomy": (1.58, 1.2, 20, 23)}
LEAST_FOOT = 12  # mm


# ---------- whose styles a master CV has ----------


def style_key(css: str) -> str:
    """A style block as one short text that stays the same when only its spaces or its paper differ.

    The template asked people in the United States and Canada to change A4 to letter, so that is no style of theirs.
    """
    plain = re.sub(r"\s+", "", css).lower().replace("@page{size:letter;", "@page{size:a4;")
    return hashlib.sha256(plain.encode()).hexdigest()


def _style_blocks(page: str) -> list[re.Match[str]]:
    """The style blocks of a page that say anything, with what each says as its first group. Not one in a comment."""
    return [m for m in STYLE.finditer(page) if (m[1] or "").strip()]


def styles_end(page: str) -> int:
    """Where the first style block of a page ends, so where to add to it. Not that of one in a comment."""
    return _style_blocks(page)[0].end(1)


def only_shipped(page: str) -> bool:
    """Whether a page's one style block is one that rolecrawl's template came with."""
    blocks = _style_blocks(page)
    return len(blocks) == 1 and style_key(blocks[0][1]) in SHIPPED_STYLES


def paper(cfg: Config) -> str:
    """The paper of a page in a theme, as CSS names it: `paper` if set, then Letter where you wrote that in the
    template's styles, as it once asked you to, and otherwise the country's own.
    """
    master = master_cv.master_html(cfg)
    kept = "paper" not in is_set(cfg) and only_shipped(master)
    return "letter" if kept and AS_LETTER.search(_style_blocks(master)[0][1]) else places.paper(cfg)


def styled_by_hand(master: str) -> bool:
    """Whether a master CV has a style on a single element. The template never had one, so each is yours."""
    return any(element.attributes.get("style", "").strip() for element in fonts.Page(master).elements)


def is_set(cfg: Config) -> tuple[str, ...]:
    """Which of the ten settings config.toml has."""
    return tuple(cfg.get("look_set") or ())


def has_own_styles(cfg: Config) -> bool:
    """Whether your master CV has styles that win over a theme: any but those the template came with."""
    master = master_cv.master_html(cfg)
    return bool(_style_blocks(master)) and not only_shipped(master)


def applies(cfg: Config, master: str) -> bool:
    """Whether a master CV is given a theme: it has no styles, or one of the ten is set and it has no more than the
    template's, or styles written on single elements, which win over a theme's anyway.
    """
    if not master:
        return False
    if _style_blocks(master):
        return bool(is_set(cfg)) and only_shipped(master)
    return bool(is_set(cfg)) or not styled_by_hand(master)


# ---------- colours ----------


def rgb(colour: str) -> tuple[float, float, float]:
    """A colour's red, green and blue, each from 0 to 1."""
    digits = colour.lstrip("#")
    digits = "".join(d * 2 for d in digits) if len(digits) == 3 else digits
    red, green, blue = (int(digits[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return red, green, blue


def luminance(colour: str) -> float:
    """How light a colour is, by WCAG 2.2's definition of relative luminance."""
    red, green, blue = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb(colour))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one: str, other: str) -> float:
    """The contrast of two colours, from 1 to 21, by WCAG 2.2."""
    darker, lighter = sorted((luminance(one), luminance(other)))
    return (lighter + 0.05) / (darker + 0.05)


def readable(colour: str) -> str:
    """A colour as text on white: itself when it can be read, or else made darker until it can."""
    hue, light, saturation = colorsys.rgb_to_hls(*rgb(colour))
    while contrast(colour, "#FFFFFF") < LEAST:
        light = max(0.0, light - 0.005)
        parts = colorsys.hls_to_rgb(hue, light, saturation)
        colour = "#" + "".join(f"{round(min(1, max(0, v)) * 255):02X}" for v in parts)
    return colour


# ---------- the look ----------


def _quoted(name: str) -> str:
    """A font's name as CSS has it, without what could end it or the style block it stands in."""
    return "'" + re.sub(r"[\\'<>\r\n]", "", name) + "'"


@dataclass(frozen=True)
class Font:
    """One of the two fonts of a look: the name you gave, its files, and the theme's own in case it is not found."""

    setting: str
    name: str
    own: str
    faces: tuple[typefaces.Face, ...]
    yours: bool = False  # its files are in your fonts folder

    @property
    def missing(self) -> bool:
        """Whether it has no file here, so that only an installed one can be printed."""
        return not self.faces

    @property
    def stack(self) -> str:
        """The font as CSS lists it: yours, then the theme's own, then what a computer has."""
        listed = dict.fromkeys((self.name, self.own))
        return ", ".join((*map(_quoted, listed), FALLBACK[self.own]))


class Look:
    """The look that the settings give a master CV."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.name = str(cfg.get("theme") or "clear")
        self.theme = THEMES[self.name]
        self.root = master_cv.cv_folder(cfg)
        self.spacing = str(cfg.get("spacing") or "normal")
        self.accent = str(cfg.get("accent") or self.theme.accent)
        self.accent_text = readable(self.accent)
        self.on_accent = "#FFFFFF" if contrast(self.accent, "#FFFFFF") >= LEAST else "#000000"

    @cached_property
    def fonts(self) -> tuple[Font, Font]:
        """The fonts of the headings and of the text."""
        named = self.cfg.get("heading_font") or self.cfg.get("body_font")
        inside = self.root.resolve()  # a link to a file elsewhere is not followed, as printing does not follow it
        mine = (
            [f for f in typefaces.in_folder(self.root / "fonts") if f.path.resolve().is_relative_to(inside)]
            if named
            else []
        )

        def one(setting: str, own: str) -> Font:
            name = str(self.cfg.get(setting) or "").strip() or own
            if faces := typefaces.named(name, mine):
                return Font(setting, name, own, tuple(typefaces.chosen(faces)), yours=True)
            return Font(setting, name, own, tuple(typefaces.shipped(name)))

        return one("heading_font", self.theme.heading), one("body_font", self.theme.body)

    def face_rules(self) -> str:
        """The @font-face rules of the fonts, and of the theme's own where the one you name has no file."""
        rules: dict[str, None] = {}
        for font in self.fonts:
            for face in font.faces or typefaces.shipped(font.own):
                family = _quoted(font.name if font.faces else font.own)
                address = (
                    quote(face.path.relative_to(self.root).as_posix())
                    if font.yours
                    else typefaces.FONTS + face.path.name
                )
                weight = "{} {}".format(*face.weights) if face.weights else str(face.weight)
                slope = "italic" if face.italic else "normal"
                rules[
                    f"@font-face {{ font-family: {family}; font-weight: {weight}; font-style: {slope}; "
                    f'src: url("{address}"); }}'
                ] = None
        return "\n".join(rules)

    def variables(self) -> str:
        """The colours and fonts as CSS variables, which styles of your own may use."""
        heading, body = self.fonts
        return (
            f":root {{\n  --accent: {self.accent}; --accent-text: {self.accent_text}; --on-accent: {self.on_accent};\n"
            f"  --heading: {heading.stack};\n  --body: {body.stack};\n}}"
        )

    def sizes(self, spacing: str = "", smaller: float = 0) -> str:
        """The page and its measures, for `spacing` as set or for the one given, with text `smaller` by some points.

        A closer one than is set leaves the top and the sides alone, so that a CV that is set closer still starts where
        its letter does. The room comes from the foot instead.
        """
        leading, gap, edge, _ = SPACING[spacing or self.spacing]
        _, _, top, side = SPACING[self.spacing]
        foot = max(LEAST_FOOT, 2 * edge - top)
        size = float(self.cfg.get("text_size") or 10.5)
        letter = max(size, 11.0)
        return (
            f"@page {{ size: {paper(self.cfg)}; margin: {top}mm 0 {foot}mm; }}\n"
            f":root {{ --size: {max(10.0, size - smaller):g}pt; --letter-size: {max(10.0, letter - smaller):g}pt; "
            f"--leading: {leading}; --gap: {gap}; --side: {side}mm; }}"
        )

    def css(self) -> str:
        """The whole style sheet of a theme."""
        parts = [files.find(f"templates/themes/{name}.css").read_text(encoding="utf-8") for name in ("base", self.name)]
        return "\n".join(
            (
                MARK.format(self.name),
                self.face_rules(),
                self.variables(),
                self.sizes(),
                *(part.strip("\n") for part in parts),
            )
        )


def image(cfg: Config, setting: str) -> str:
    """The logo or the photo as its path in your master CV's folder, or "" when it is not set or is outside it."""
    typed = str(cfg.get(setting) or "").strip()
    if not typed:
        return ""
    root = master_cv.cv_folder(cfg).resolve()
    try:
        path = (root / Path(typed).expanduser()).resolve()
    except RuntimeError:  # "~name", and this computer has nobody of that name
        return ""
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else ""


def images(cfg: Config) -> str:
    """The logo and the photo that are set, as each page has them above your name."""
    # Your name, in any language: a picture without a text is left out of the PDF's structure, which PDF/UA-1 forbids.
    named = html.escape(str(cfg.get("applicant_name") or ""))
    return "".join(
        f'<img class="{name}" src="{html.escape(quote(address))}" alt="{named}">\n'
        for name in ("logo", "photo")
        if (address := image(cfg, name))
    )


# ---------- the look put on a page ----------


class _Open(HTMLParser):
    """The elements that a piece of a page opens and does not close."""

    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.left: list[str] = []
        self.feed(text.replace("<![", "&lt;!["))  # which can stop html.parser (safe_html._read)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:  # noqa: ARG002 - its signature
        if tag not in VOID:
            self.left.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.left:
            del self.left[len(self.left) - 1 - self.left[::-1].index(tag) :]


# For a master CV with styles of its own, which come after these and win: the parts that a setting adds have no
# style there.
ADDED = """\
.logo, .photo { float: right; margin: 0 0 4mm 8mm; }
.logo { height: 11mm; }
.photo { height: 27mm; width: 27mm; border-radius: 50%; object-fit: cover; }
.opening { margin-bottom: 1.5em; }
.opening .subject { font-weight: bold; }"""


def dressed(top: str, cfg: Config, master: str, letter: bool = False) -> str:
    """`top`, what stands above your master CV's first section, with the look that the settings give it.

    Unchanged when `master` has styles of its own and none of the ten is set. A page is never written with a theme
    twice, so give it `top` as your master CV has it.
    """
    if applies(cfg, master):
        return _themed(top, cfg, letter)
    if not master or not is_set(cfg):
        return top
    look = Look(cfg)
    style = f"<style>\n{look.face_rules()}\n{look.variables()}\n{ADDED}\n</style>\n"
    head, inner = master_cv.parts(top)
    at = min((m.start() for m in _style_blocks(head)), default=_end_of_head(head))
    return f"{head[:at]}{style}{head[at:]}{f'\n{images(cfg)}' if images(cfg) else ''}{inner}"


def _end_of_head(head: str) -> int:
    """Where a style block goes in the part of a page that stands before its content."""
    ends = [m.start() for m in re.finditer(r"(?i)</head\s*>|<body\b", head)]
    return ends[0] if ends else len(head)


def without_styles(page: str) -> str:
    """A page without its style blocks."""
    for block in reversed(_style_blocks(page)):
        page = page[: block.start()] + page[block.end() :].lstrip("\n")
    return page


def _themed(top: str, cfg: Config, letter: bool) -> str:
    """`top` in the theme that is set: its style sheet, and one box around the name, the contact details and images."""
    head, inner = master_cv.parts(top)
    head = without_styles(head)
    if letter:  # which may be in another language than the CV
        lang = r"""(?i)(<html\b[^>]*\slang\s*=\s*)(["']).*?\2"""
        head = re.sub(lang, lambda m: f"{m[1]}{m[2]}{language(cfg)}{m[2]}", head, count=1)
    at = _end_of_head(head)
    head = f"{head[:at]}<style>\n{Look(cfg).css()}\n</style>\n{head[at:]}"
    if not re.search(r"(?i)<body\b[^>]*>\s*\Z", head):
        head += "<body>"
    inner = inner.strip("\n")
    closing = "".join(f"</{tag}>" for tag in reversed(_Open(inner).left))
    # A header is part of the PDF's structure, with the line or band it draws. A plain box is not. But no header may
    # stand inside another.
    box = "div" if re.search(r"(?i)<header\b", inner) else "header"
    return f'{head.rstrip()}\n<{box} class="head">\n{images(cfg)}{inner}{closing}\n</{box}>\n'


# What `opening` wrote in a saved letter. It says nothing of you, and the AI cannot change a word of it.
OPENING = re.compile(r'(?s)<div class="opening">.*?</div>(?=\s*<div class="letter">)')


def language(cfg: Config) -> str:
    """The code of the language that letters are written in, for a page's `lang`."""
    return html.escape(str(cfg.get("locale") or "en-GB").strip().replace("_", "-"))


def opening(cfg: Config, master: str, company: str, title: str, today: date | None = None) -> str:
    """What a letter has above its greeting, as letter_parts says: written here, and never by the AI.

    With styles of your own, only once letter_parts is in config.toml.
    """
    if not applies(cfg, master) and (not master or "letter_parts" not in is_set(cfg)):
        return ""
    today = today or date.today()
    said = places.long_date(today, language(cfg))
    lines = {
        "date": f'<p class="date"><time datetime="{today.isoformat()}">{said}</time></p>',
        "company": f'<p class="company">{html.escape(company)}</p>' if company else "",
        "subject": f'<p class="subject">{html.escape(title)}</p>' if title else "",
    }
    wanted = [line for name, line in lines.items() if name in (cfg.get("letter_parts") or ()) and line]
    return '<div class="opening">\n' + "\n".join(wanted) + "\n</div>\n" if wanted else ""


# ---------- what the settings ask for and cannot have ----------


def guide(section: str, page: str = "your-cv.md") -> str:
    """Where to read how to give your CV this part of its look, for the end of a message."""
    return f"See {files.page(f'{page}#{section}')}."


def css_guide() -> str:
    """Where to read about styles of your own, for the end of a message."""
    return guide("write-your-own-css", "your-own-css.md")


def faults(cfg: Config, master: str) -> list[str]:
    """What the settings name for your CV and is not there, to be put right before the AI is paid for a draft."""
    if not is_set(cfg) or not master:
        return []
    root = master_cv.cv_folder(cfg)
    out = []
    for setting in ("logo", "photo"):
        if not (typed := str(cfg.get(setting) or "").strip()):
            continue
        where, address, more = ui.short(root), image(cfg, setting), guide("add-a-logo-or-a-photo")
        if not address:
            out.append(
                f"{setting} is {typed}, outside your master CV's folder. Copy it to {where}, and give its name there. {more}"
            )
        elif Path(address).suffix.lower() not in IMAGES:
            out.append(f"{setting} is {typed}, a kind of file that is not used. Use one of {', '.join(IMAGES)}. {more}")
        elif not (root / address).is_file():
            out.append(
                f"{setting} is {typed}, and there is no such file in {where}. Put it there, or take the line out of "
                f"config.toml. {more}"
            )
    return out


def unwise(cfg: Config) -> list[str]:
    """A warning for a photo in a country where an official source speaks against one. It is still yours to choose."""
    country = str(cfg.get("country") or "")
    if not cfg.get("photo") or country not in places.NO_PHOTO:
        return []
    said = (
        f"photo is set, and country is {country}. Think twice about one there. To send your CV without it, take the "
        f"line out of config.toml. {guide('add-a-logo-or-a-photo')}"
    )
    return [said]


def idle(cfg: Config, master: str) -> list[str]:
    """The settings that do nothing, as your master CV has styles of its own, each with what would let it work."""
    given = is_set(cfg)
    if not given or not master or applies(cfg, master):
        return []
    who, more, out = Path(cfg["master_cv_path"]).name, css_guide(), []
    if of_a_theme := [name for name in ("theme", "text_size", "spacing", "paper") if name in given]:
        does = "does" if len(of_a_theme) == 1 else "do"
        out.append(
            f"{who} has styles of its own, so {ui.joined(of_a_theme)} {does} nothing. To use a theme, delete its "
            f"<style> block. {more}"
        )
    for setting, variable in (("accent", "--accent"), ("heading_font", "--heading"), ("body_font", "--body")):
        value = str(cfg.get(setting) or "")
        if setting in given and value and f"var({variable}" not in master and value.casefold() not in master.casefold():
            out.append(f"{setting} does nothing until a style in {who} says var({variable}). {more}")
    return out
