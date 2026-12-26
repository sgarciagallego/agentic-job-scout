"""Whether a CV and letter look as their pages ask, said before they are called ready.

A browser prints what it can and says nothing about the rest. A font it does not find, a style sheet from
another site or a picture that is not there only changes how the page looks. So each print is compared with its
page: what was left out of it, which fonts it was printed in, and whether a program could read it back
(read_back.py). The letter is also checked for your contact details, which it takes from the top of your master CV.

These come with every draft, so nothing is said where the page may well look as you meant it to. All of it comes
from your master CV or your settings, so another draft cannot mend it. So these are warnings that say what to
change there, and never a reason to ask the AI again. `before_drafting` gives them before it is asked at all. It stops
the draft in two cases only: an image that is set and not there, and a box that takes the master CV over cv_pages.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from . import files, fonts, places, read_back, render, safe_html, scratch, theme, typefaces, ui
from .common import Config

FONT_TYPES = tuple(kind for kind, media in render.MEDIA.items() if media.startswith("font/"))
IMAGE_TYPES = tuple(kind for kind, media in render.MEDIA.items() if media.startswith("image/"))
FONT_STARTS = (b"wOF2", b"wOFF", b"\x00\x01\x00\x00", b"OTTO", b"true")  # how each kind of font file begins
# The address of an @import, to the end of its quotes or its bracket, and what it is for.
IMPORT = re.compile(
    r"""(?i)@import\s*(?:url\(\s*(?:"([^"\n]+)"|'([^'\n]+)'|([^"'()\s]+))\s*\)|"([^"\n]+)"|'([^'\n]+)')([^;{}]*)"""
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Nine digits or more that start as a number people dial does, so two years side by side are not one. On one line, as
# a letter's date can stand below it.
PHONE = re.compile(r"(?:(?<=tel:)|(?<![\w/.-])(?=[+(0]))\+?\(?\d(?:(?:[^\S\n]|[().-]){0,3}\d){8,14}(?![\w/-])")
OLD = 3  # days after which a letter's date is worth changing
NEVER_OPEN = safe_html.VOID | {"html", "body", "p", "li", "dt", "dd"}  # a browser closes these last ones by itself


def guide() -> str:
    """Where to read how it is done, for a message that asks for a change to your styles."""
    return f"See {files.page('your-own-css.md#its-fonts-images-and-layout')}."


def as_printed(text: str, master: str) -> str:
    """A saved page as it goes to the browser, with what is taken out of its head still there to be named."""
    head, body = render.parts(text)
    return head + safe_html.cleaned(body, master, printing=True)


# ---------- what was left out of the page ----------


class LeftOut:
    """What a page names and cannot have, each as a sentence that says how to give it that.

    `printed` has the fonts in its PDF. A font asked of a website that was printed all the same is not named.
    """

    def __init__(self, cfg: Config, page: fonts.Page, master: str, printed: Sequence[str] = ()) -> None:
        path = Path(cfg["master_cv_path"])
        self.root, self.master = render.cv_folder(cfg).resolve(), master
        self.who, self.folder = path.name, ui.short(render.cv_folder(cfg) / "fonts")
        self.said: dict[str, None] = {}  # in the order they were found, each once
        self.loaded: set[str] = set()  # fonts the page loads itself: their names on the page and in the folder
        self.explained: set[str] = set()  # fonts that a sentence here says are not there
        self.set = {quote(at): name for name in ("logo", "photo") if (at := theme.image(cfg, name))}
        self.own = {render.name_in(m) for m in render.NAMED.finditer(render.master_html(cfg))}
        self.printed = printed
        found = fonts.styles(page.sheets)
        paper = [element for element in page.elements if found.printed(element)]
        self.used = {name for element in paper for name in element.classes}  # as an icon font's own styles name it
        self.faces(page, found.faces)
        self.sheets(page)
        self.pictures(page, paper, found)

    def faces(self, page: fonts.Page, every: Sequence[fonts.Face]) -> None:
        """The @font-face rules that some printed text is set in, and whose files are not there or not to be used."""
        lacking = [face for face in every if not self.loads(face)]
        for text in fonts.texts(page):
            tried = self.tried(text.fonts)
            self.used.update(tried)
            for font in tried:
                faces = [face for face in every if fonts.among(font, [face.family])]
                taken = fonts.taken(faces, text.italic, text.weight)
                if taken and all(face in lacking for face in taken):
                    self.explained.add(font)
                    self.say(self.problem(self.files(taken[-1])[-1], FONT_TYPES) or "")
                for face in taken:
                    self.permission(face)

    def sheets(self, page: fonts.Page) -> None:
        """The style sheets that the page links to or imports."""
        for element in page.elements:
            rel = element.attributes.get("rel", "").lower().split()
            if element.tag == "link" and "stylesheet" in rel and "alternate" not in rel:
                self.sheet(element.attributes.get("href", "").strip(), element.attributes.get("media", ""))
        for sheet in page.sheets:
            for *address, media in IMPORT.findall(sheet):
                self.sheet("".join(address).strip(), media)

    def pictures(self, page: fonts.Page, paper: Sequence[fonts.Element], found: fonts.Styles) -> None:
        """The images of the elements that are printed, and of the styles that may be theirs."""
        for element in paper:
            if element.tag == "img":
                self.picture(element.attributes.get("src", "").strip())
            for name in self.names_in(element.attributes.get("style", "")):
                self.picture(name)
        for selector, block in [rule for sheet in page.sheets for rule in fonts.rules(render.without_imports(sheet))]:
            if (names := self.names_in(block)) and not selector.startswith("@") and found.may_print(selector, paper):
                for name in names:
                    self.picture(name)

    @staticmethod
    def names_in(css: str) -> list[str]:
        """What a piece of CSS loads by address."""
        return [render.name_in(m) for m in render.NAMED.finditer(css) if m[0].lower().startswith("url(")]

    def say(self, what: str, who: str = "") -> None:
        self.said[f"{who or self.who} {what}"] = None

    def sheet(self, name: str, media: str) -> None:
        """A style sheet kept anywhere but in the page, and what it is for."""
        if not fonts.on_paper(media):
            return
        if not (host := self.site(name)):
            self.say(
                f"loads {name}, and a separate style sheet is not read. Put its contents in a <style> block. {guide()}"
            )
            return
        # How Google Fonts, and the services that copy its addresses, name a font: ?family=Lora:wght@400|Inter
        listed = [n for given in parse_qs(urlsplit(name).query).get("family", []) for n in given.split("|")]
        named = [n.split(":")[0].strip() for n in listed]
        lost = [n for n in named if fonts.among(n, self.used) and not self.has(n)]
        if named and not lost:
            return
        self.explained.update(lost)
        for what in lost or ["a style sheet"]:  # each by itself, as the CV and the letter may use other fonts
            self.say(
                f"asks {host} for {what}. Printing is offline, so that was left out. "
                f"Download the font files into {self.folder}, and load them with @font-face. {guide()}"
            )

    def tried(self, listed: Sequence[str]) -> Sequence[str]:
        """The fonts of a list up to the first that is there, as a browser looks no further."""
        there = (n for n, font in enumerate(listed, 1) if font.lower() in fonts.GENERIC or self.has(font))
        return listed[: next(there, None)]

    def has(self, font: str) -> bool:
        """Whether the page has a font that a website was asked for: it was printed, or a file of it was loaded."""
        return fonts.among(font, self.loaded) or any(fonts.same(font, name) for name in self.printed)

    def files(self, face: fonts.Face) -> list[str]:
        """What one @font-face rule loads by address."""
        return [name for src in face.sources for name in self.names_in(src)]

    def loads(self, face: fonts.Face) -> bool:
        """Whether an @font-face rule, which gives a font one weight or style, has any of its files."""
        named = self.files(face)
        there = [name for name in named if name.startswith("data:") or self.problem(name, FONT_TYPES) is None]
        if named and not there and not any("local(" in src for src in face.sources):
            return False
        files = {Path(urlsplit(name).path).stem for name in there if not name.startswith("data:")}
        self.loaded |= {face.family, *files}
        return True

    def permission(self, face: fonts.Face) -> None:
        """Say so when the file of a font forbids a document to carry it."""
        for found in filter(None, (render.beside(self.root, name) for name in self.files(face))):
            if (known := typefaces.face(found)) and known.restricted:
                self.say(
                    f"uses the font {face.family}. Its file says that a document may not carry it without its maker's "
                    "permission, and a PDF carries its fonts. Ask for that, or use another font."
                )

    def picture(self, name: str) -> None:
        """An image in the page or its styles."""
        if name and not name.startswith(("data:", "#")) and (problem := self.problem(name, IMAGE_TYPES)):
            # One that was your logo or photo when this page was made, and is not now, is named by the page alone.
            other = "" if name in self.own else "the page"
            self.say(problem, f"{self.set[name]} in config.toml" if name in self.set else other)

    @staticmethod
    def site(name: str) -> str:
        """The site an address is on, or nothing when it is a file."""
        return urlsplit(name).netloc if re.match(r"(?i)(?:https?:)?//", name) else ""

    def problem(self, name: str, kinds: tuple[str, ...]) -> str | None:
        """Why a file a page names cannot be used, and what to do about it. None when it can."""
        a_font = kinds is FONT_TYPES
        kind, where = ("a font", self.folder) if a_font else ("an image", ui.short(self.root))
        example = f"fonts/{Path(name).name}" if a_font else Path(name).name
        if host := self.site(name):
            return (
                f"asks {host} for {kind}. Printing is offline, so that was left out. Save the file in {where}, "
                f"and name it there, such as {'fonts/Lora.woff2' if a_font else 'logo.svg'}."
            )
        path = Path(name.split("?")[0].split("#")[0])
        found = render.beside(self.root, name)
        if found:
            if a_font and found.read_bytes()[:4] not in FONT_STARTS:
                return f"names {name}, and that file is no font, whatever its name says. Download it again."
            return None
        away = "a path that only works on this computer" if render.ELSEWHERE.match(name) else ""
        away = away or ("outside its own folder" if ".." in path.parts else "")
        if away:
            return f"names {name}, {away}. Copy the file to {where}, and name it {example}."
        if path.suffix.lower() not in kinds:
            return f"names {name}, a kind of file that is not used. For {kind}, use {ui.joined(kinds, 'or')}."
        return f"names {name}, and there is no such file. {self.instead(path, kinds)}"

    def instead(self, path: Path, kinds: tuple[str, ...]) -> str:
        """What is there in place of a file that is not, and what to do."""
        if other := other_capitals(self.root, path):
            return f"There is {other}, and capitals count: write it that way."
        folder = self.root / path.parent
        if not folder.is_dir():
            return (
                f"There is no folder {ui.short(folder)} either. Make it and put the file there, or take the line out."
            )
        there = sorted(f.name for f in folder.iterdir() if f.suffix.lower() in kinds)
        more = f" and {len(there) - 6} more" if len(there) > 6 else ""
        if not there:
            return f"{ui.short(folder)} has none of its kind. Put the file there, or take the line out."
        listed = ", ".join(there[:6]) + more
        return f"{ui.short(folder)} has {listed}. Name one of those, put the file there, or take the line out."


def other_capitals(root: Path, path: Path) -> str:
    """The same relative path as it is on the disk when only its capitals differ, or nothing."""
    at = root
    for part in path.parts:
        same = [child for child in at.iterdir() if child.name.lower() == part.lower()] if at.is_dir() else []
        if not same:
            return ""
        at = same[0]
    return at.relative_to(root).as_posix() if at.is_file() else ""


# ---------- one print compared with its page ----------


def looks(text: str, pdf: Path, cfg: Config) -> list[str]:
    """What did not load in one printed page: files, style sheets and fonts, each as a sentence."""
    master = render.yours(cfg, text)
    if not master:
        return []
    page, printed = fonts.Page(as_printed(text, master)), fonts.printed(pdf)
    left = LeftOut(cfg, page, master, printed)
    out = list(left.said)
    asked = fonts.asked(page)
    given = {font.name: font for font in theme.Look(cfg).fonts if cfg.get(font.setting)} if theme.is_set(cfg) else {}
    for name, set_as in given.items():
        wanted = set_as.missing and any(listed[0] == name for listed in asked)
        if wanted and printed and not any(fonts.same(name, other) for other in printed):
            out.append(
                f"{set_as.setting} is {name}, and it was printed in {set_as.own}, as {name} was not found. Put its "
                f"files in {left.folder}. {theme.guide('use-your-font')}"
            )
    for font, instead in fonts.missing(asked, printed, frozenset(left.loaded)):
        if font not in given and not fonts.among(font, left.explained):
            out.append(
                f"{left.who} asks for the font {font}, and it was printed in {ui.joined(instead) or 'another'}, as "
                f"{font} was not found. Put its files in {left.folder}, and load them with @font-face. {guide()}"
            )
    return out


def contact_details(text: str) -> set[str]:
    """The email addresses and phone numbers in a page's text and links, phone numbers as digits."""
    words = safe_html.words(text)
    return {m.lower() for m in EMAIL.findall(words)} | {re.sub(r"\D", "", m) for m in PHONE.findall(words)}


def no_way_to_reply(letter: str, cfg: Config) -> list[str]:
    """A warning for a letter that has neither the email address nor the phone number that your master CV gives."""
    yours = contact_details(render.master_html(cfg))
    if not yours or yours & contact_details(letter):
        return []
    who = Path(cfg["master_cv_path"]).name
    said = (
        f"Cover letter: it has no email address or phone number. It takes them from above the first <h2> of {who}, "
        f'and yours come after it. Make that heading a <p class="headline">, or move them above it. {guide()}'
    )
    return [said]


def old_date(letter: str, cfg: Config, today: date | None = None) -> list[str]:
    """A warning for a letter whose date is some days old and is still the one it was written with."""
    m = re.search(r'<p class="date"><time datetime="(\d{4}-\d\d-\d\d)">([^<]*)</time>', letter)
    try:
        written = date.fromisoformat(m[1]) if m else None
    except ValueError:
        return []
    if not m or not written or m[2] != places.long_date(written, theme.language(cfg)):
        return []
    days = ((today or date.today()) - written).days
    return [f"Cover letter: dated {m[2]}, {days} days ago. Change it if you send it today."] if days >= OLD else []


def check(pages: dict[str, Path], cfg: Config) -> list[str]:
    """Warnings for a CV and its letter, by label, from each page and the PDF beside it. One for both is said once."""
    found: dict[str, list[str]] = {}
    for label, page in pages.items():
        if page.is_file():
            text = page.read_text(encoding="utf-8", errors="replace")
            pdf = page.with_suffix(".pdf")
            for warning in looks(text, pdf, cfg) + read_back.faults(text, pdf):
                found.setdefault(warning, []).append(label)
    both = "CV and cover letter"
    out = [f"{both if len(labels) > 1 else labels[0]}: {warning}" for warning, labels in found.items()]
    letter = pages.get("Cover letter")
    if letter and letter.is_file():
        text = letter.read_text(encoding="utf-8", errors="replace")
        out += no_way_to_reply(text, cfg) + old_date(text, cfg)
    return out


# ---------- before a draft is paid for ----------


class _Boxes(HTMLParser):
    """The first element opened above a page's first section that closes before another section starts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found = ""
        self._open: list[str] = []
        self._outside: int | None = None  # how many were open at the first section
        self._closed = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:  # noqa: ARG002 - its signature
        if tag == "h2":
            self._outside = len(self._open) if self._outside is None else self._outside
            self.found = self.found or self._closed
        if tag not in NEVER_OPEN:
            self._open.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag not in self._open:
            return
        at = len(self._open) - 1 - self._open[::-1].index(tag)
        if self._outside is not None and at < self._outside:
            self._closed, self._outside = self._closed or tag, at
        del self._open[at:]


def box_around(master: str) -> str:
    """The element of a master CV that a tailored CV would print inside, such as a side column. "" when there is none."""
    read = _Boxes()
    read.feed(render.parts(master)[1].replace("<![", "&lt;!["))
    return read.found


def before_drafting(cfg: Config, head: str, body: str) -> tuple[str, list[str]]:
    """Why no draft from this master CV could be made or keep to its pages, or "", and what does not print well.

    `head` and `body` are the master CV split at its first section, as each draft takes the head and replaces the
    body.
    """
    if faults := theme.faults(cfg, render.master_html(cfg)):
        return " ".join(faults), []
    with scratch.folder(scratch.PRINT) as work:
        return as_drafted(cfg, head, body, work)[1:]


def as_drafted(cfg: Config, head: str, body: str, work: Path) -> tuple[Path, str, list[str]]:
    """Your master CV printed in `work` as a draft would be, with the look that is set: the PDF, then what is wrong.

    A box around the body is only reported when that takes more pages than the master CV does by itself, as many
    boxes change nothing. It stops the draft only when the box is what takes the master CV over cv_pages. In any
    other case a tailored CV, which is shorter, may still fit. A theme has no such box.
    """
    from .check_docs import page_count  # here, as check_docs imports this module

    master, who = render.master_html(cfg), Path(cfg["master_cv_path"]).name
    drafted, alone = work / who, work / f"alone {who}"  # so that a stop while it prints names the file you know
    pdf = drafted.with_suffix(".pdf")
    head = theme.dressed(head, cfg, master)
    files.write_text(drafted, head + safe_html.cleaned(body, master) + "\n</body>\n</html>\n")
    render.to_pdf(drafted, cfg)
    warnings = theme.unwise(cfg) + theme.idle(cfg, master) + looks(head + body, pdf, cfg)
    faults = read_back.faults(drafted.read_text(encoding="utf-8"), pdf)
    warnings += [read_back.Fault(f"{who}: {f}", f"{who}: {f.plain}") for f in faults]
    if theme.applies(cfg, master) or not (box := box_around(master)):
        return pdf, "", warnings
    files.write_text(alone, master)
    render.to_pdf(alone, cfg)
    inside, by_itself = page_count(pdf), page_count(alone.with_suffix(".pdf"))
    if not inside or not by_itself or inside <= by_itself:
        return pdf, "", warnings
    cure = "Close the box above the first <h2>."
    if box != "header":
        cure = "A CV here has one column. Close the box above the first <h2>, and take its column out of the styles."
    said = (
        f"{who} opens a box (<{box}>) above its first section and closes it further down, so a tailored CV would "
        f"print inside that box: {inside} pages in place of {by_itself}. {cure} {guide()}"
    )
    stops = by_itself <= cfg["cv_pages"] < inside
    return (pdf, said, warnings) if stops else (pdf, "", [said, *warnings])
