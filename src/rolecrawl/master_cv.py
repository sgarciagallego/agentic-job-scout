"""Your master CV as a page: its folder, its HTML and its parts."""

from __future__ import annotations

import re
from pathlib import Path

from . import files
from .settings_file import Config

# Up to and including the first real <body> tag: one in a comment, a style or a title is passed over.
TO_BODY = re.compile(
    r"(?is)\A(?:<!--.*?-->|<(style|title|script)\b.*?</\1\s*>|(?!<body\b).)*+"
    r"<body\b(?:\"[^\"]*\"|'[^']*'|[^'\">])*+>"
)
# A page with no <body> tag: the elements of a head it starts with, each written so plainly that no browser
# could end it elsewhere. Claude's part comes after them, so anything less plain counts as Claude's.
_PLAIN = r"(?:\s+[a-z:-]+(?:=(?:\"[^\"<>]*\"|'[^'<>]*'|[^\s\"'<>=`]+))?)*+\s*/?>"
TO_CONTENT = re.compile(
    r"(?is)\A(?:\s+|<!doctype(?:\s+[\w./:-]+|\s+\"[^\"<>]*\")*+\s*>|<!--(?!-?>)(?:(?!--).)*+-->|</(?:html|head)\s*>"
    rf"|<(?:html|head){_PLAIN}|<meta(?![^>]*http-equiv){_PLAIN}|<title>[^<]*+</title>|<style{_PLAIN}[^<]*+</style>)*+"
)


def parts(text: str) -> tuple[str, str]:
    """A saved draft as (its head, from your master CV; the rest, which holds what Claude wrote).

    The rest starts at the <body> tag, so it has your name and contact details too. A page is always written
    head first (draft.py), and Claude's part can hold no <body> tag, so nothing in it can move the split.
    """
    m = (TO_BODY.match(text) if re.search(r"(?i)<body\b", text) else None) or TO_CONTENT.match(text)
    end = m.end() if m else 0
    return text[:end], text[end:]


def cv_folder(cfg: Config) -> Path:
    """Where the fonts and images of a master CV are: beside it, unless `preview` prints another in its place."""
    return Path(cfg.get("cv_folder") or Path(cfg["master_cv_path"]).parent)


def master_html(cfg: Config) -> str:
    """Your master CV's HTML, or nothing when there is none to read."""
    path = cfg.get("master_cv_path")
    try:
        return files.read_text(Path(path), errors="replace") if path else ""
    except OSError:
        return ""
