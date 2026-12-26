"""One advert in the shape that every stage passes on, made from what a source gives.

Each part is cleaned and cut to a length, and the sites that it links to are kept beside it. `key` finds the same role
on several boards.
"""

from __future__ import annotations

import bisect
import hashlib
import html
import re
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any

from . import figures, places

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


def tables(of_places: dict[str, Any]) -> dict[str, re.Pattern[str]]:
    """What this module makes of places.tables, by name."""
    names = [p for c in of_places["COUNTRIES"].values() for p in c["places"]]
    names += [t for terms in of_places["REGIONS"].values() for t in terms] + of_places["ANYWHERE"] + ["remote", "EU"]
    words = "|".join(sorted({re.escape(n.lower()) for n in names}, key=len, reverse=True))
    return {"_PLACE_WORDS": re.compile(rf"\b({words})\b")}


# Words in a title that say where a role is, not what it is: every country and region in data/places.toml.
_PLACE_WORDS = tables(vars(places))["_PLACE_WORDS"]


# The `src` of an advert from a job feed or a search site, not from an employer's own job board
FEEDS = {"himalayas", "jobicy", "remotive", "wwr", "remoteok", "arbeitnow", "hn", "workable-search"}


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


def with_closing(listing: Job, day: Any) -> Job:
    """A listing with the day on which its advert closes, when the job board writes it as an ISO date.

    In any other form it is left out: "12/01/2027" is a day in January or in December.
    """
    try:
        return listing | {"closes": date.fromisoformat(day[:10]).isoformat()} if isinstance(day, str) else listing
    except ValueError:
        return listing


def fingerprint(job: Job) -> str:
    """A short hash of the advert's title, location, pay and text, ignoring links and spacing.

    A listing that direct.resolve made of two copies has the hash of the one at its link.
    """
    if kept := job.get("fingerprint"):
        return str(kept)
    raw = " | ".join(str(job.get(f) or "") for f in ("title", "loc", "pay", "text"))
    norm = re.sub(r"\s+", " ", re.sub(r"https?://\S+", "", raw)).strip().lower()
    return hashlib.sha1(norm.encode(), usedforsecurity=False).hexdigest()[:16]


def job(
    src: str,
    co: Any,
    title: Any,
    loc: Any,
    date: Any,
    url: Any,
    pay: Any = "",
    employment: Any = "",
    text: Any = "",
    based: Any = "",
) -> Job:
    """One listing in the shared shape; every value from a board is coerced to text, with no control characters.

    A company, title, link or advert text that is there and is not text raises TypeError: written out as text, a
    list would name a role or a link that does not exist. So does a link over MAX_FACT, which would lead nowhere cut
    short. `read_each` leaves that advert out and keeps the rest. Any other part that is too long is cut, and the
    advert goes on with its start.

    `based` is where the employer or its office is, when the board says so apart from the
    role's location. It never drops a listing: an office address isn't a hiring rule. Every reader passes the
    first arguments by position, so their order stays.

    The text does not say where a link in it goes. So the sites it links to are kept apart (with_links).
    """
    if not all(isinstance(part or "", str) for part in (co, title, url, text)):
        raise TypeError("the company, title, link or text of an advert is not text")
    if len(url or "") > MAX_FACT:
        raise ValueError("the link of an advert is too long to be one")
    # The table first, as cleaning would trim one of its characters as a space
    words, marked = map(printable, with_marks((text or "").translate(WINDOWS_1252)))
    listing = {
        "src": src,
        "co": printable(co).strip()[:MAX_NAME].rstrip(),
        "title": printable(title).strip()[:MAX_NAME].rstrip(),
        "loc": printable(loc)[:MAX_FACT],
        "date": posted_on(date),
        "url": printable(url),
        "pay": printable(pay)[:MAX_NAME],
        "employment": printable(employment)[:MAX_NAME],
        "text": words,
        "based": printable(based_in(based))[:MAX_FACT],
        **({"shape": found} if (found := shape(words, marked)) else {}),
    }
    return with_links(listing, text)


def once_read(listing: Job, **before: Any) -> Job:
    """A listing with the fingerprint it had when its reader gave its place, pay or text as in `before`.

    A reader that gives one of them in another way needs it. Without it, every advert there that a run has seen would
    look edited, and go to the AI again (changes.read_before). One that had no text then has no fingerprint either,
    and was reviewed by its title. `first_text` says that it has some now, so that it is reviewed once more.

    The readers that use it changed after 5.17.5. The first run of a later version stores the new fingerprints, so
    this can go in 6.0.0, with all that names it.
    """
    was = job("", "", "", **({"loc": "", "date": "", "url": ""} | before))
    found = listing | {"fingerprint_before": fingerprint(listing | {part: was[part] for part in before})}
    had_none = "text" in before and not was["text"].strip()
    return found | {"first_text": True} if had_none and listing["text"].strip() else found


def with_links(listing: Job, *said: Any) -> Job:
    """A listing with the sites that these parts of its advert link to. One of them can be the company's own (website.py).

    A board can give an advert's text without its links, and its HTML beside it.
    """
    html = unescape(unescape(" ".join(part for part in said if isinstance(part, str) and "://" in part)))
    found = list(dict.fromkeys([*listing.get("links", []), *sites(html)]))[:MOST_SITES]
    return listing | {"links": found} if found else listing


# Characters kept of a company, a title, the pay or the employment, and of a place: the rules search each of them with
# patterns that take longer the longer it is. A place can honestly name every country, in about 3,000 characters.
MAX_NAME, MAX_FACT = 500, 5_000
MOST_SITES = 50  # kept of those that one advert links to
# A page in Windows-1252 read as Latin-1 has these where its euro sign, quotation marks and dashes were.
WINDOWS_1252 = {c: found for c in range(0x80, 0xA0) if (found := bytes([c]).decode("cp1252", "ignore"))}
# What no note, screen or file name should hold: control characters but tab and newline, U+FFFE and U+FFFF, which YAML
# 1.2 leaves out of its printable characters (5.1), and half of a surrogate pair, which cannot be written as UTF-8.
UNPRINTABLE = (*range(0x09), *range(0x0E, 0x20), *range(0x7F, 0xA0), *range(0xD800, 0xE000), 0xFFFE, 0xFFFF)
# What `printable` makes of each character it changes: None leaves it out.
PRINTABLE: dict[int, str | None] = {
    **dict.fromkeys(UNPRINTABLE),
    **dict.fromkeys(map(ord, "\r\v\f"), " "),
    **WINDOWS_1252,
}


def printable(value: Any) -> str:
    """`value` as text a note can hold. A character that separates words, such as a form feed, becomes a space."""
    return str(value or "").replace("\r\n", "\n").translate(PRINTABLE)


LONGEST_HEADING = 80  # characters: a longer line that is all in bold is a paragraph that somebody stressed


def shape(text: str, marked: str) -> str:
    """Which lines of an advert's text are headings ("#") and which are points of a list ("-"): a character for each.

    The rules and the AI read the text, which has neither: so it stays as it is, and only the Ad note shows them
    (roles.shaped). `marked` is the text with a mark for each tag (with_marks). "" when no line has a shape, or
    when the two do not match for certain.
    """
    found, waiting = [], ""
    for line, plain in zip(marked.split("\n"), marked.translate(_NO_MARKS).split("\n"), strict=True):
        said = plain.strip()
        if len(line) != len(plain):
            opens = line[: line.find(said[0])] if said else line  # a tag further on starts no line
            waiting = "-" if POINT in opens else waiting or ("#" if HEADING in opens else "")
        if not said:  # its tag can stand on a line of its own, and may have nothing in it
            waiting = "" if ENDS in line else waiting
            continue
        found.append((said, waiting or ("#" if len(line) != len(plain) and _all_bold(line, said) else " ")))
        waiting = ""
    kept = [line.strip() for line in text.split("\n")]
    *whole, last = found[: len(kept)] or [("", "")]  # the last can be cut short, at MAX_ADVERT
    if [said for said, _ in whole] != kept[:-1] or not last[0].startswith(kept[-1]):
        return ""
    shapes = "".join(mark for _, mark in (*whole, last))
    return shapes if shapes.strip() else ""


_NO_MARKS = dict.fromkeys(map(ord, (HEADING, POINT, ENDS, BOLD, BOLD_ENDS)))


def _all_bold(line: str, said: str) -> bool:
    """Whether a line is one short text in bold and nothing else, as many adverts write a heading."""
    bold = re.fullmatch(rf"\s*{BOLD}+([^{BOLD}{BOLD_ENDS}]+){BOLD_ENDS}+[\s:]*", line)
    return bool(bold) and len(said) <= LONGEST_HEADING and any(map(str.isalpha, said)) and said[-1] not in ".,;"


def posted_on(value: Any) -> str:
    """A source's posting date as an ISO date (YYYY-MM-DD), or '' when it cannot be read.

    Most sources write ISO 8601, whose first ten characters are the date as the source gave it.
    RSS feeds (Teamtailor, We Work Remotely) write RFC 822 dates, "Fri, 04 Dec 2026 10:00:00 +0100",
    read as the calendar date in their own time zone like the ISO ones. Anything else is left
    empty, which the gate and the role's note treat as a source that gives no date.
    """
    text = str(value or "").strip()
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError, IndexError, OverflowError):  # a feed is untrusted: any bad date reads as none
        return ""


def based_in(parts: Any) -> str:
    """The places a board gives for the employer, as one line without repeats or blanks.

    A two-letter country code (Lever's "IN") is spelt out when places.toml knows it, so it
    isn't read as a word.
    """
    codes = {c["code"]: name for name, c in places.COUNTRIES.items()}
    out: list[str] = []
    for part in [parts] if isinstance(parts, str) else list(parts or []):
        text = codes.get(str(part or "").strip(), str(part or "").strip())
        if text and text not in out:
            out.append(text)
    return "; ".join(out)


def where(places: Iterable[Any], setup: Any = "", sep: str = ", ") -> str:
    """A role's location from the parts a board gives, the blank or missing ones left out: "Leeds, UK (Remote)"."""
    named = sep.join(dict.fromkeys(str(p).strip() for p in places if p is not None and str(p).strip()))
    return f"{named} ({setup})".strip() if setup else named


def pay_text(low: Any, high: Any, currency: Any = "", note: Any = "") -> str:
    """A pay range as one line the pay stage reads ("40000-60000 USD per year"), leaving out missing parts.

    A figure at both ends is given once. A lower end by itself is "from 40000", as the pay can be any amount more.
    Gives '' when neither end is known, so a range with no figures never reads as pay.
    """
    ends = [str(n) if str(n or "").strip("0.") else "" for n in (low, high)]
    span = f"from {ends[0]}" if ends[0] and not ends[1] else "-".join(dict.fromkeys(filter(None, ends)))
    return " ".join(str(x) for x in (span, currency, note) if x) if span else ""


def pay_before(low: Any, high: Any, currency: Any = "", note: Any = "") -> str:
    """The same as 5.17.5 gave it, for `once_read`."""
    span = "-".join(str(n) for n in (low, high) if n not in (None, ""))
    return " ".join(str(x) for x in (span, currency, note) if x) if span else ""


def with_pay(listing: Job, low: Any, high: Any, currency: Any) -> Job:
    """A listing with the pay that a source gives as two figures, when it names the lower one."""
    if not low:
        return listing
    pay = printable(pay_text(low, high, currency))[:MAX_NAME]  # as `job` does with what it is given
    return once_read(listing | {"pay": pay}, pay=pay_before(low, high, currency))


def pay_for(low: Any, high: Any, currency: Any, per: str, text: Callable[..., str] = pay_text) -> str:
    """`pay_text` with the time that the pay is for: "80000 USD per year", or "30-45 per hour (USD)".

    Only a yearly range keeps its currency beside the figures, so no hourly or monthly rate is taken for a year's
    pay. `per` is "" when the board names no time.
    """
    if per in ("", "per year"):
        return text(low, high, currency, per)
    return text(low, high, per, f"({currency})" if currency else "")


PER = {time: f"per {time}" for time in ("hour", "day", "week", "month", "year")}  # as Pinpoint and Recruitee name them


def pay_named(low: Any, high: Any, currency: Any, word: str, known: dict[str, str]) -> str:
    """`pay_for` where a source has words of its own for the time, each with ours in `known`.

    A year is not named. An employer can say it beside a month's pay, and the figures show by themselves whether they
    are a year's. A word that `figures` does not know goes between them and the currency, so that the floor drops
    nothing by them.
    """
    per = known.get(word, word)
    said = next((f.per for f in figures.figures(f"1 GBP {per}")), "")
    if said == "year":
        return pay_text(low, high, currency)
    if said and word not in known:  # such as "pro Monat"
        return pay_text(low, high, currency, word)
    return pay_for(low, high, currency, per)


def figure(n: Any) -> str:
    """A figure of pay without decimals that say nothing: "80000" for "80000.00" or 80000.0.

    Three digits after a dot are thousands, as in "70.000".
    """
    return re.sub(r"\.00?$", "", str(n or ""))


def epoch(v: Any) -> str:
    try:
        return datetime.fromtimestamp(int(v), UTC).date().isoformat()
    except (TypeError, ValueError):
        return str(v or "")[:10]


_SITE = re.compile(r"https?://[^\s<>\"'`\\/?#()\[\]{}|]+", re.I)  # the start of an address, up to its page


def sites(text: str) -> list[str]:
    """Each site that a text has an address on, once, as its scheme and host. The HTML of a page is read as text too."""
    return list(dict.fromkeys(m[0].rstrip(".,;:!?*_").lower() for m in _SITE.finditer(text)))
