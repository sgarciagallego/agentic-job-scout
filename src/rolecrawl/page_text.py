"""The words of a CV or a cover letter saved as HTML, as each check reads them."""

from __future__ import annotations

import html
import re
from collections.abc import Iterable
from pathlib import Path

from . import (
    render,
    theme,
)

NOT_A_TITLE = "".join(rf"(?<!\b{t}\.)" for t in ("Mr", "Mrs", "Ms", "Dr", "Prof"))  # "Ms. Lee" is no sentence end


def text_of(path: Path) -> list[str]:
    """Visible text of an HTML file, one sentence or list item per entry."""
    h = path.read_text(encoding="utf-8")
    h = re.sub(r"(?is)<(style|script|head)\b.*?</\1>", " ", h)
    if "Cover letter" in path.name:
        h = theme.OPENING.sub(" ", h, count=1)
    return sentences(h)


def sentences(h: str) -> list[str]:
    """The text of some HTML, one sentence or list item per entry."""
    h = re.sub(r'(?is)<span class="todo">.*?</span>', " ", h)
    h = re.sub(r"(?i)</(p|li|h\d|dd|dt|div|tr)>|<br[^>]*>", "\n", h)
    t = html.unescape(re.sub(r"<[^>]+>", " ", h))
    out = []
    for raw in t.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if line:
            out += [s.strip() for s in re.split(rf"{NOT_A_TITLE}(?<=[.!?])\s+(?=[A-Z])", line) if s.strip()]
    return out


def letter_paragraphs(page: str) -> list[str]:
    """The paragraphs of a cover letter's HTML as plain text, without the greeting and sign-off."""
    body = page.split('<div class="letter">', 1)[-1]
    paras = [
        html.unescape(re.sub(r"<[^>]+>", "", p)).strip()
        for p in re.findall(r"(?s)<p(?![^>]*class=\"sig\")[^>]*>(.*?)</p>", body)
    ]
    return [p for p in paras if len(p.split()) > 6]


# Inline elements, whose tags join the words either side, as a PDF shows them; any other tag breaks the line.
INLINE = "a|abbr|b|bdi|bdo|cite|code|data|dfn|em|i|kbd|mark|q|s|samp|small|span|strong|sub|sup|time|u|var|wbr"


def html_text(page: Path, names: Iterable[str] = ()) -> str:
    """The words in a document's HTML, for the text checks when pdftotext gives none.

    The head, styles, scripts and comments are left out, as they never print. Unlike the PDF's text, this
    keeps any text a style hides. Each placeholder in `names`, those secrets_file has a value for, becomes
    its own name, so [password] reads "password": no value is ever put in. Any other [name] stays.
    """
    h = render.filled(page.read_text(encoding="utf-8", errors="replace"), {n: n for n in names})
    h = re.sub(r"(?s)<!--.*?-->", " ", h)
    h = re.sub(r"(?is)<(head|style|script|template|noscript)\b.*?</\1\s*>", " ", h)
    h = re.sub(rf"(?i)</?(?:{INLINE})\b[^>]*>", "", h)
    return html.unescape(re.sub(r"<[^>]*>", "\n", h))


def without_opening(text: str, page: Path) -> str:
    """A letter's text without the date, the company and the job's title that rolecrawl put above its greeting.

    The advert chose the last two, so a word you ban may be in them, and no other draft could leave it out.
    """
    opening = theme.OPENING.search(page.read_text(encoding="utf-8", errors="replace"))
    for line in re.findall(r"(?s)<p\b[^>]*>(.*?)</p>", opening[0]) if opening else []:
        words = html.unescape(re.sub(r"<[^>]*>", "", line)).split()
        text = re.sub(r"\s+".join(map(re.escape, words)), " ", text, count=1) if words else text
    return text
