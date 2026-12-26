"""One advert, read from its address or from text you pasted (decision 0008)."""

from __future__ import annotations

import re
import urllib.parse as up
from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from . import ats, careers_pages, job_feeds, listings, sources, web
from .job_boards import ID, board_of, slug_ok
from .listings import Job, clean
from .sites import is_web, never_read

TITLE_MAX = 120  # characters of pasted text's first line kept as the title
# The board token in the address of Greenhouse's embed script, as an employer's page loads it. The page's own address
# does not hold the token. Greenhouse does not
# document this address, so reading a board from it is a best effort.
GREENHOUSE_EMBED = re.compile(r"greenhouse\.io/embed/job_(?:board|app)(?:/js)?\?(?:[^\"'<>\s?]*&)?for=([A-Za-z0-9_-]+)")
WORKABLE_SHORT = re.compile(r"https?://apply\.workable\.com/j/", re.I)  # the link its list gives: no company
# The code in either of its links, with the /j/ that posting_ids keeps before it
WORKABLE_CODE = re.compile(r"https?://apply\.workable\.com(?:/[^/?#]+)?(/j/[^/?#]+)", re.I)


class Outcome(StrEnum):
    """How reading one advert ended. `text_helps` says which of them the advert's own text, pasted, gets round."""

    FOUND = "found"
    BAD_ADDRESS = "bad address"  # not an http or https address
    NEVER_READ = "never read"  # a site in sites.NEVER_READ
    ROBOTS = "robots"  # the page's robots.txt turns rolecrawl away
    TOO_LONG = "too long"  # the link is too long to compare with its site's robots.txt
    NOT_PUBLIC = "not public"  # the address resolves to a private or local address
    UNREACHED = "not reached"  # no connection to the site: this computer is offline, or no such host is there
    NO_ANSWER = "no answer"  # an error status, no answer in time, or one over MAX_BODY
    NO_POSTING = "no posting"  # the page was read, and no posting on it matched the address
    EMPTY_TEXT = "empty text"  # the pasted text holds no words once cleaned


def text_helps(outcome: Outcome | None) -> bool:
    """Whether to ask for the advert's text. Not for a link to correct, nor for a site to try again once it is reached."""
    return outcome not in (None, Outcome.FOUND, Outcome.BAD_ADDRESS, Outcome.UNREACHED)


class Route(StrEnum):
    """Where a found advert was read from."""

    PASTED = "pasted"  # the text you gave; nothing was fetched
    BOARD = "board"  # a job board rolecrawl reads, so its company can be added to your list
    CAREERS = "careers"  # schema.org JobPosting markup on the page


@dataclass(frozen=True)
class Advert:
    """What `advert` found: an outcome always, and for FOUND the listing, how it was read and the board's listings.

    `others` holds every listing of the board, for the pay stage, or those a page has of this job (`entries_of`). It is
    empty for pasted text, and when a board was asked for the one posting.
    `board` is the {ats, slug} job board the advert's address is on, for direct.add_boards, on every route that
    found a listing; None when the address is on no board rolecrawl reads.
    """

    outcome: Outcome
    job: Job | None = None
    route: Route | None = None
    others: list[Job] = field(default_factory=list)
    board: dict[str, str] | None = None


def normalised(url: str) -> str:
    """An address as advert compares it: scheme and host in lower case, no fragment, no trailing slash, and no
    query but Greenhouse's gh_jid, which names the posting on an employer's page."""
    parts = up.urlsplit(url.strip())
    query = up.urlencode([(k, v) for k, v in up.parse_qsl(parts.query) if k == "gh_jid"])
    return up.urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), query, ""))


def posting_ids(url: str) -> set[str]:
    """The job ids `job_boards.job_ids` finds in an address's path and gh_jid, each widened to the whole word it sits
    in, so 123456abcdef and 123456fedcba are two ids, never one shared "123456"."""
    parts = up.urlsplit(normalised(url))
    where_ids = f"{parts.path}?{parts.query}"
    out = set()
    for m in ID.finditer(where_ids):
        start, end = m.start(), m.end()
        if not m.group(0).startswith("/"):  # Workable's /j/<code> starts at its slash
            while start > 0 and where_ids[start - 1].isalnum():
                start -= 1
        while end < len(where_ids) and where_ids[end].isalnum():
            end += 1
        out.add(where_ids[start:end].lower())
    return out


def once_a_job(jobs: list[Job]) -> list[Job]:
    """These listings with a job that is there once for each place, all at one address, made one that names them all.

    Workable's list gives a job so. Only the same title and the same words show that it is one job: any others at one
    address stay apart, and so do those with no text to tell by.
    """
    copies: dict[object, list[Job]] = {}
    for n, j in enumerate(jobs):
        told = j.get("title") and j.get("text")
        copies.setdefault((normalised(j.get("url") or ""), j["title"], j["text"]) if told else n, []).append(j)
    return [in_every_place(same) if len(same) > 1 else same[0] for same in copies.values()]


def in_every_place(copies: list[Job]) -> Job:
    """One job from its listings for each place, with every place and pay they give, as a reader joins several.

    It is for reading: `add.gate_it` judges the listings one by one, as a run does. It keeps the fingerprint of the first,
    or the next run would take the job for an edited one.
    """

    def every(part: str, most: int) -> str:
        return "; ".join(dict.fromkeys(j[part] for j in copies if j[part]))[:most]

    joined = {"loc": every("loc", listings.MAX_FACT), "pay": every("pay", listings.MAX_NAME)}
    return copies[0] | joined | {"fingerprint": listings.fingerprint(copies[0])}


def entries_of(j: Job, jobs: list[Job]) -> list[Job]:
    """The listings among `jobs` that `pick` made `j` of: itself, or one for each place."""
    return [o for o in jobs if o is j or normalised(o["url"]) == normalised(j["url"])]


def pick(url: str, jobs: list[Job], slug: str = "") -> Job | None:
    """The one listing among `jobs` that is the advert at `url`, or None when none is, or several could be.

    In order: the same address once normalised; an id in the address that one listing alone holds; the one
    listing whose address the given one starts with, up to a "/", as an apply page's does. An id found in
    several listings' addresses, or in the board's own name (`slug`), never counts. A job listed once for each
    place is one listing (`once_a_job`).
    """
    jobs = once_a_job(jobs)
    want = normalised(url)
    same = [j for j in jobs if normalised(j.get("url") or "") == want]
    if same:
        return same[0] if len(same) == 1 else None
    held = Counter(i for j in jobs for i in posting_ids(j.get("url") or ""))
    ids = {i for i in posting_ids(url) if held[i] == 1 and i not in slug.lower()}
    if hits := [j for j in jobs if ids & posting_ids(j.get("url") or "")]:
        return hits[0] if len(hits) == 1 else None
    path = up.urlsplit(want)._replace(query="").geturl()
    under = [j for j in jobs if (u := normalised(j.get("url") or "")) and path.startswith(f"{u}/")]
    return under[0] if len(under) == 1 else None


def _from_board(entry: dict[str, str], url: str) -> Advert | None:
    """The advert at `url` read through its board's own reader, or None to try the page itself next.

    A slug read from the address is checked first (`job_boards.slug_ok`), so an odd one never becomes a board's address.
    """
    if not slug_ok(entry):
        return None
    others: list[Job] = []
    try:
        if read_one := ats.ONE_POSTING.get(entry["ats"]):
            found = read_one(entry["slug"], url)
        else:
            others = ats.board(entry)
            found = pick(url, others, entry["slug"])
    except Exception:  # noqa: BLE001 - a board's answer is untrusted, and a bad one only means trying the page
        return None
    if not found or not found["title"] or not is_web(found["url"]):
        return None
    return Advert(Outcome.FOUND, found, Route.BOARD, others, entry)


# Markdown's marks round a whole line, as text copied from a web page into Obsidian has them. A heading's come first,
# with a space after them, and more may close it, with a space before those. So "C#" and "#1" are no headings.
_HEADING = re.compile(r"#{1,6}(?:\s+|$)")
_EMPHASIS = re.compile(r"(\*{1,3})([^*]+)\1|(_{1,3})([^_]+)\3")
# What ends a line besides a newline. `listings.printable` would make a space of it, or leave it out
_LINE_ENDS = re.compile(r"\r\n?|[\v\f\x1c-\x1e]")


def plain_title(line: str) -> str:
    """A line of Markdown without the marks round the whole of it: those of a heading, and of bold or italics."""
    for _ in range(3):  # a heading, bold and italics can each hold another
        line = line.strip()
        if m := _HEADING.match(line):
            line = line[m.end() :]
            opened = line.rstrip("#")
            line = line if opened and not opened[-1].isspace() else opened
        elif m := _EMPHASIS.fullmatch(line):
            line = m[2] or m[4]
    return line.strip()


def _pasted(url: str, text: str, company: str) -> Advert:
    """The advert from text you pasted: its first line with a letter or digit is the title, and nothing is fetched.

    That line loses the Markdown round it, and the advert begins with it. On a job board rolecrawl reads, the company
    falls back to the board's name and the address is normalised, as a run's crawl of that board names them, so the role
    is known again when a run finds it.
    """
    words = listings.printable(
        _LINE_ENDS.sub("\n", clean(text.translate(listings.WINDOWS_1252)))
    )  # in the order that job() has them
    titles = ((line, plain_title(line)) for line in words.splitlines())
    first, title = next((t for t in titles if any(map(str.isalnum, t[1]))), ("", ""))
    if not title:
        return Advert(Outcome.EMPTY_TEXT)
    entry = None if never_read(url) else board_of(normalised(url))
    host = (up.urlsplit(url).hostname or "").removeprefix("www.")
    co = company.strip() or (entry["slug"].split("/")[0] if entry else host)
    address = normalised(url) if entry or WORKABLE_SHORT.match(url.strip()) else url.strip()
    listing = listings.job("pasted", co, title[:TITLE_MAX], "", "", address)
    listing["text"] = title + words.partition(first)[2]  # with your own Markdown in it, so it has no other shape
    return Advert(Outcome.FOUND, listing, Route.PASTED, board=entry)


def _from_page(url: str, company: str) -> Advert:
    """The advert from the page itself: a Greenhouse board it embeds, else its schema.org JobPosting markup.

    Workable's short link leads to the page that names the company, so its board is read first. When the
    board lacks the advert, a Workable page may show another job: markup counts only if its address holds the link's code.
    """
    page = web.fetch(url)
    if page.body is None:
        return Advert(REFUSED[page.refused])
    short = WORKABLE_SHORT.match(url)
    entry = board_of(normalised(page.url if short else url))
    if short and entry and (found := _from_board(entry, url)):
        return found
    token = GREENHOUSE_EMBED.search(page.body) if "gh_jid" in up.urlsplit(url).query else None
    if token and (found := _from_board({"ats": "greenhouse", "slug": token.group(1)}, url)):
        return found
    code = WORKABLE_CODE.match(url)

    def one(p: dict[str, Any]) -> Job | None:
        if code and code[1].lower() not in posting_ids(p.get("url") or ""):
            return None
        return careers_pages.posting_job(p, url, company)

    jobs = sources.read_each(careers_pages.job_postings(page.body), one)
    chosen = jobs[0] if len(jobs) == 1 else pick(url, jobs)
    if not chosen or not chosen["title"]:
        return Advert(Outcome.NO_POSTING)
    entries = entries_of(chosen, jobs)
    # The markup's own url is untrusted: a relative or odd one gives way to yours
    if not is_web(chosen["url"]) or job_feeds.keeps_link(url):
        for j in (chosen, *entries):
            j["url"] = url.strip()
    # A board address whose reader missed still names its board, so its company is added like any other.
    return Advert(Outcome.FOUND, chosen, Route.CAREERS, entries, entry)


REFUSED = {
    web.Refusal.NOT_WEB: Outcome.BAD_ADDRESS,
    web.Refusal.ROBOTS: Outcome.ROBOTS,
    web.Refusal.NO_RULES: Outcome.ROBOTS,
    web.Refusal.TOO_LONG: Outcome.TOO_LONG,
    web.Refusal.NOT_PUBLIC: Outcome.NOT_PUBLIC,
    web.Refusal.UNREACHED: Outcome.UNREACHED,
    web.Refusal.BUSY: Outcome.NO_ANSWER,
    web.Refusal.GONE: Outcome.NO_ANSWER,
    web.Refusal.NO_ANSWER: Outcome.NO_ANSWER,
    web.Refusal.REFUSED: Outcome.NO_ANSWER,
    web.Refusal.ODD: Outcome.NO_ANSWER,
    web.Refusal.NONE: Outcome.NO_ANSWER,  # never given with no body, named so every reason has an outcome
}


def advert(url: str, text: str = "", company: str = "") -> Advert:
    """One advert from its address, or from text you pasted, in the shared listing shape, tried in this order:

    1. A site in sites.NEVER_READ is never fetched: its text has to be pasted.
    2. Pasted text is used as it is, and nothing is fetched.
    3. On a job board rolecrawl reads, its reader reads the board and the posting is picked out, so the
       listing keeps the address a later run's crawl gives it.
    4. Otherwise the page itself, through web.fetch: robots.txt and the public-address rule apply. Workable's
       short link names no company, so the page it leads to tells whose job board to read as in 3.
    5. Nothing found: the outcome says why.

    `company` names the company where the page or text does not; pasted text falls back to the address's host.
    """
    if not is_web(url.strip()):
        return Advert(Outcome.BAD_ADDRESS)
    if never_read(url) and not text.strip():
        return Advert(Outcome.NEVER_READ)
    if text.strip():
        return _pasted(url, text, company)
    # Normalised first, so a host typed in capitals names the same board as a run's lower-case one
    if (entry := board_of(normalised(url))) and (found := _from_board(entry, url.strip())):
        return found
    return _from_page(url.strip(), company)
