"""One advert in the shape that every stage passes on: its text cleaned, and the key that finds it on several boards."""

from __future__ import annotations

import bisect
import html
import re
from typing import Any

# A listing as every stage passes it on: src, co, title, loc, date, url, pay, employment and text,
# plus whatever later stages add (score, verdict, pay_info and so on).
Job = dict[str, Any]
MAX_ADVERT = 200_000  # characters kept of one advert's text: Claude is shown the first 14,000, or 16,000 in research
INVISIBLE = re.compile(r"(?i)display:\s*none|visibility:\s*hidden|font-size:\s*0")
INVISIBLE_CHARS = re.compile("[\u200b-\u200f\u2060-\u2064\ufeff\u00ad]")


def clean(text: str | None) -> str:
    """Turn advert HTML (sometimes double-escaped) into plain text, at most MAX_ADVERT characters of it.

    Text hidden from human readers is dropped, because it can carry instructions aimed at
    AI screeners: elements styled invisible, and zero-width characters. Each step goes over the text
    once, so an advert written to be slow to read cannot hold up a run.
    """
    return _joined(_lines(_seen(text)))


# Characters for private use, which mean nothing in a text. In with_marks() each stands where a tag of the advert is.
HEADING, POINT, ENDS, BOLD, BOLD_ENDS = "\ue000", "\ue001", "\ue002", "\ue003", "\ue004"
_TAGS = {
    HEADING: r"<h[1-6]\b[^>]*>",
    POINT: r"<li\b[^>]*>",
    ENDS: r"</(?:li|h[1-6])>",
    BOLD: r"<(?:strong|b)(?:\s[^>]*)?>",
    BOLD_ENDS: r"</(?:strong|b)>",
}


def with_marks(text: str | None) -> tuple[str, str]:
    """What clean() makes of an advert, and the same before empty lines go, with a mark for each tag that shapes a line."""
    t = _seen(text)
    marked = t.translate(dict.fromkeys(map(ord, _TAGS)))
    for mark, tag in _TAGS.items():
        marked = _replace_tags(tag, rf"{mark}\g<0>", marked)
    return _joined(_lines(t)), _lines(marked)


def _seen(text: str | None) -> str:
    """An advert's HTML without what a person never sees on its page."""
    t = html.unescape(html.unescape(text or ""))
    return INVISIBLE_CHARS.sub("", _without_hidden(_without_code(t)))


def _lines(t: str) -> str:
    """HTML as text, with a line for each paragraph, heading and point, and empty ones between them."""
    return _replace_tags(r"<[^>]+>", "", _replace_tags(r"</(p|li|h\d|div|tr)>|<br[^>]*>", "\n", t))


def _joined(t: str) -> str:
    return re.sub(r"\n\s*\n+", "\n", t).strip()[:MAX_ADVERT].rstrip()


def _replace_tags(pattern: str, by: str, t: str) -> str:
    """`t` with each tag that matches replaced, looking no further than the last ">".

    Past it every "<" would be followed to the end of the text and match nothing.
    """
    end = t.rfind(">") + 1
    return re.sub(pattern, by, t[:end]) + t[end:]


def _without_code(t: str) -> str:
    """`t` without its scripts and style sheets. One that is never closed stays."""
    kept, at = [], 0
    unclosed = set()  # with no closing tag after one opening tag, there is none after a later one either
    for tag in re.finditer(r"<(script|style)", t):
        name = tag[1]
        if tag.start() < at or name in unclosed:
            continue
        end = t.find(f"</{name}>", tag.end())
        if end < 0:
            unclosed.add(name)
            continue
        kept.append(t[at : tag.start()])
        at = end + len(f"</{name}>")
    return "".join([*kept, t[at:]])


def _without_hidden(t: str) -> str:
    """`t` without each element styled invisible, up to its first closing tag. One that is never closed stays."""
    if not INVISIBLE.search(t):
        return t
    closing: dict[str, list[tuple[int, int]]] = {}
    for tag in re.finditer(r"</(\w+)>", t):
        closing.setdefault(tag[1].lower(), []).append(tag.span())
    kept, at = [], 0
    looked = 0  # no tag that opens before here is still to be tried
    ends = 0
    for style in re.finditer(r'(?i)style="', t):
        if style.start() < at:
            continue
        quote = t.find('"', style.end())
        if quote < 0:
            break
        if not INVISIBLE.search(t, style.end(), quote):
            continue
        # The tag that holds the style opens after the last ">" before it, and ends at the first one after its value.
        opens = max(looked, t.rfind(">", looked, style.start()) + 1)
        looked = style.start()
        if ends < quote and (ends := t.find(">", quote)) < 0:
            break
        for tag in re.compile(r"<(\w+)").finditer(t, opens, looked):
            closes = closing.get(tag[1].lower(), [])
            if (n := bisect.bisect(closes, (ends, 0))) < len(closes):
                kept.append(t[at : tag.start()])
                at = looked = closes[n][1]
                break
    return "".join([*kept, t[at:]])


def _place_words() -> re.Pattern[str]:
    """Words in a title that say where a role is, not what it is: every country and region in data/places.toml."""
    from . import places  # here: places reads its reference file, which most callers of this module never need

    names = [p for c in places.COUNTRIES.values() for p in c["places"]]
    names += [t for terms in places.REGIONS.values() for t in terms] + places.ANYWHERE + ["remote", "EU"]
    return re.compile(r"\b(" + "|".join(sorted({re.escape(n.lower()) for n in names}, key=len, reverse=True)) + r")\b")


_PLACE_WORDS = _place_words()


def key(job: Job) -> str:
    """Company and title, normalised, to catch the same role posted on several boards.

    A name made only of place words, or of letters outside a to z, stays as it is: without one, every such employer
    would share a key.
    """

    def norm(s: str | None) -> str:
        whole = (s or "").lower()
        bare = _PLACE_WORDS.sub(" ", re.sub(r"\(.*?\)", " ", whole))
        return re.sub(r"[^a-z0-9]+", " ", bare).strip() or " ".join(whole.split())

    return f"{norm(job['co'])[:24]}|{norm(job['title'])[:60]}"
