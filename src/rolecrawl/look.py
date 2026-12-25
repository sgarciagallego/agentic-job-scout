"""How a CV and letter are laid out when their styles are rolecrawl's own.

Styles you wrote are yours: nothing here changes a page that has them. A page in a theme (theme.py), or in the
styles that the shipped template used to have, unchanged, may be set a little tighter when it runs over its limit
of pages by a few lines. That is quicker than having it written again, and no word is lost.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import files, render, scratch, theme
from .common import Config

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


def tighter(page: str, cfg: Config) -> list[tuple[str, str]]:
    """What sets a page tighter, first tried first, as (how it is said, its styles). None for styles of your own."""
    page = FITTED.sub("", page)
    if theme.MARKED.search(page):
        look = theme.Look(cfg)
        spacings = list(theme.SPACING)[: list(theme.SPACING).index(look.spacing)]  # compact comes first there
        steps = [(f"{spacing} spacing", look.sizes(spacing) + "\n") for spacing in reversed(spacings)]
        smaller = look.sizes("compact", smaller=0.5) + "\n"
        if smaller != look.sizes("compact") + "\n":  # text is never under 10 points
            steps.append((f"{'compact spacing and ' if steps else ''}smaller text", smaller))
        return steps
    if not theme.only_shipped(page):
        return []
    steps = [("compact spacing", COMPACT)]
    if '<div class="letter">' in page:  # a CV's text is 10 points already
        steps.append(("compact spacing and smaller text", COMPACT + SMALLER))
    return steps


def fitted(page: Path) -> str:
    """How a saved page was made to fit, as a sentence without its full stop, or nothing."""
    m = FITTED.search(page.read_text(encoding="utf-8", errors="replace")) if page.is_file() else None
    return f"fitted to {m[1]} page{'s' * (m[1] != '1')} with {m[2]}" if m else ""


def fit(page: Path, most: int, cfg: Config) -> None:
    """Print a page, and when it takes more than `most` pages, set it tighter if that is enough to make it fit.

    Only for a page in rolecrawl's own styles. In a theme, a last page with next to nothing on it is taken back too.
    The tighter styles are saved in the page, so that it prints the same after you edit it. A page that would still
    run over is left as it was, for the checks to report.
    """
    from .check_docs import LAST_PAGE_LEAST, last_page_used, page_count  # here, as check_docs imports what draws a page

    pdf = render.to_pdf(page, cfg)
    text = page.read_text(encoding="utf-8") if page.is_file() else ""
    if theme.styled_by_hand(render.master_html(cfg)) or not (steps := tighter(text, cfg)):
        return
    count = page_count(pdf) or 0
    if 1 < count <= most and theme.MARKED.search(text):
        used = last_page_used(str(pdf))
        most = count - 1 if used is not None and used < LAST_PAGE_LEAST else most
    if count <= most:
        return
    text = FITTED.sub("", text)
    end = theme.styles_end(text)
    with scratch.folder(scratch.PRINT) as work:
        for how, css in steps:
            said = f"\n/* Fitted to {most} page{'s' * (most != 1)} with {how}. */\n{css}"
            shorter = f"{text[:end]}{said}{text[end:]}"
            files.write_text(work / page.name, shorter)
            count = page_count(render.to_pdf(work / page.name, cfg)) or 0
            if 0 < count <= most:
                files.write_text(page, shorter)
                render.to_pdf(page, cfg)
                return
