"""How a CV and letter are laid out when their styles are rolecrawl's own.

Styles you wrote are yours: nothing here changes a page that has them. A page in the styles of the shipped
template, unchanged, may be set a little tighter when it runs over its limit of pages by a few lines. That is
quicker than having it written again, and no word is lost.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from . import files, fonts, render, scratch
from .common import Config

# The style blocks that templates/master-cv.html has shipped with, today's too (a test checks), as style_key gives them.
SHIPPED_STYLES = frozenset(
    (
        "8029fe67e1f0bf997b97c75838f07bceaa0bfdd68193340258d3065e8ab71be9",  # up to 5.14.0
        "8e9fc730e7cf0e0914bf338a6ca69a9366b2f9ed22af179a474b77c62a66cc4b",
    )
)
STYLE = re.compile(r"(?is)<style\b[^>]*>(.*?)</style\s*>")
FITTED = re.compile(r"\n/\* Fitted to (\d+) pages? with ([a-z ]+)\. \*/\n.*?(?=</style)", re.DOTALL)
# What sets a page in the shipped styles tighter, first tried first. Body text is never under 10 points.
COMPACT = """\
@page { margin: 14mm; }
body { line-height: 1.34; }
h2 { margin: 9pt 0 3pt; }
.contact { margin-bottom: 4pt; }
.role { margin-bottom: 6pt; }
li { margin-bottom: 1pt; }
.letter { line-height: 1.4; }
.letter p { margin-bottom: 6.5pt; }
"""
SMALLER = ".letter { font-size: 10pt; }\n"


def style_key(css: str) -> str:
    """A style block as one short text that stays the same when only its spaces or its paper differ.

    The template asks people in the United States and Canada to change A4 to letter, so that is no style of theirs.
    """
    plain = re.sub(r"\s+", "", css).lower().replace("@page{size:letter;", "@page{size:a4;")
    return hashlib.sha256(plain.encode()).hexdigest()


def is_shipped(page: str) -> bool:
    """Whether a page's one style block is one that rolecrawl shipped, whatever `fit` added to it."""
    blocks = STYLE.findall(FITTED.sub("", page))
    return len(blocks) == 1 and style_key(blocks[0]) in SHIPPED_STYLES


def styled_by_hand(master: str) -> bool:
    """Whether a master CV has a style on a single element. The template never had one, so each is yours."""
    return any(element.attributes.get("style", "").strip() for element in fonts.Page(master).elements)


def fitted(page: Path) -> str:
    """How a saved page was made to fit, as a sentence without its full stop, or nothing."""
    m = FITTED.search(page.read_text(encoding="utf-8", errors="replace")) if page.is_file() else None
    return f"fitted to {m[1]} page{'s' * (m[1] != '1')} with {m[2]}" if m else ""


def fit(page: Path, most: int, cfg: Config) -> None:
    """Print a page, and when it takes more than `most` pages, set it tighter if that is enough to make it fit.

    Only for a page in rolecrawl's own styles. The tighter styles are saved in the page, so that it prints the
    same after you edit it. A page that would still run over is left as it was, for the checks to report.
    """
    from .check_docs import page_count  # here, as check_docs imports what draws a page

    render.to_pdf(page, cfg)
    text = page.read_text(encoding="utf-8") if page.is_file() else ""
    if (
        not is_shipped(text)
        or styled_by_hand(render.master_html(cfg))
        or (page_count(page.with_suffix(".pdf")) or 0) <= most
    ):
        return
    text = FITTED.sub("", text)
    steps = [("compact spacing", COMPACT)]
    if '<div class="letter">' in text:  # a CV's text is 10 points already
        steps.append(("compact spacing and smaller text", COMPACT + SMALLER))
    with scratch.folder(scratch.PRINT) as work:
        for how, css in steps:
            said = f"\n/* Fitted to {most} page{'s' * (most != 1)} with {how}. */\n{css}"
            tighter = text.replace("</style>", f"{said}</style>", 1)
            files.write_text(work / page.name, tighter)
            count = page_count(render.to_pdf(work / page.name, cfg))
            if count and count <= most:
                files.write_text(page, tighter)
                render.to_pdf(page, cfg)
                return
