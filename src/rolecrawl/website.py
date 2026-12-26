"""The company's own website, for `website` in a role's Index note.

You may open it in front of an interviewer, so an empty property is better than a wrong address. The advert comes
first: a link whose host is the company's name (from_links). Then comes the research, which can know a site of another
name (from_answer).

Nothing here opens an address. Each one is made again from its parts, so no more of a link than those gets into a note.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from contextlib import suppress
from urllib.parse import urlsplit

from . import common, names, yaml_text
from .settings import OWN_NETWORK
from .sites import never_read
from .yaml_text import set_field

# Sites that hold a page about a company, or its adverts. Each covers its subdomains. A company with the name of one
# gets no website, as "Medium" may be another company than the one at medium.com.
# sites.NEVER_READ and the job sites of data/hosts.toml (common.site_of) count as well.
NOT_THEIRS = (
    # Hiring platforms
    "applytojob.com", "ashbyhq.com", "avature.net", "bamboohr.com", "comeet.com", "eightfold.ai", "factorialhr.com",
    "freshteam.com", "greenhouse.io", "homerun.co", "icims.com", "jobscore.com", "jobvite.com", "join.com", "lever.co",
    "myworkdaysite.com", "oraclecloud.com", "paylocity.com", "polymer.co", "rippling.com", "smartrecruiters.com",
    "successfactors.com", "successfactors.eu", "taleo.net", "traffit.com", "ultipro.com", "welcomekit.co",
    "zohorecruit.com",
    # Job boards and feeds
    "adzuna.co.uk", "adzuna.com", "arbeitnow.com", "builtin.com", "cord.co", "cwjobs.co.uk", "dice.com",
    "himalayas.app", "hiring.cafe", "infojobs.net", "jobicy.com", "jooble.org", "monster.com", "otta.com",
    "reed.co.uk", "remoteok.com", "remotive.com", "simplyhired.com", "stepstone.de", "talent.com", "totaljobs.com",
    "welcometothejungle.com", "wellfound.com", "weworkremotely.com", "workingnomads.com", "xing.com",
    "ycombinator.com", "ziprecruiter.com",
    # Directories, registers and reviews
    "apollo.io", "bcorporation.net", "bloomberg.com", "capterra.com", "cbinsights.com", "comparably.com", "craft.co",
    "crunchbase.com", "dealroom.co", "dnb.com", "endole.co.uk", "f6s.com", "g2.com", "northdata.com",
    "opencorporates.com", "owler.com", "pitchbook.com", "producthunt.com", "rocketreach.co", "service.gov.uk",
    "tracxn.com", "trustpilot.com", "wikidata.org", "wikipedia.org", "zoominfo.com",
    # Pages that anyone can have, links made short, and the address in the question to the AI
    "about.me", "airtable.com", "apple.com", "archive.org", "behance.net", "bit.ly", "blogspot.com", "bsky.app",
    "calendly.com", "canva.com", "carrd.co", "discord.com", "discord.gg", "dribbble.com", "eventbrite.com", "example.com",
    "facebook.com", "fb.com", "fb.me", "flickr.com", "github.com", "github.io", "gitlab.com", "gitlab.io", "goo.gl",
    "google.com", "instagram.com", "issuu.com", "linktr.ee", "lnkd.in", "mastodon.social", "medium.com", "meetup.com",
    "netlify.app", "notion.site", "notion.so", "pages.dev", "patreon.com", "pinterest.co.uk", "pinterest.com",
    "quora.com", "reddit.com", "scribd.com", "slack.com", "slideshare.net", "snapchat.com", "soundcloud.com",
    "spotify.com", "stackoverflow.com", "substack.com", "t.co", "t.me", "telegram.me", "threads.com", "threads.net",
    "tiktok.com", "tinyurl.com", "tumblr.com", "twitch.tv", "twitter.com", "typeform.com", "vercel.app", "vimeo.com",
    "wa.me", "webflow.io", "weebly.com", "whatsapp.com", "wixsite.com", "wordpress.com", "x.com", "youtu.be",
    "youtube.com",
)  # fmt: skip
# A host for a company's adverts, such as jobs.acme.com or acme-careers.com, which is not its home page
_CAREERS = re.compile(
    r"careers?(?=[.-]|$)|(?:^|[.-])(?:apply|hiring|jobs?|recruit(?:ing|ment)?|talent|vacanc(?:y|ies))(?=[.-]|$)"
)
# A name on the internet, in the ASCII letters it is looked up with. Its last part is never a number, as an address's is.
_HOST = re.compile(r"(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})")
_SITE = re.compile(r"https?://[^\s<>\"'`\\/?#()\[\]{}|]+", re.I)  # the start of an address, up to its page
_ADDRESS = re.compile(r"https?://[^\s<>\"'`()\[\]{}|\\]+", re.I)
_LINKED = re.compile(r"\[[^\]\[]*\]\(<?(https?://[^)>\s]+)>?\)", re.I)
_LANGUAGE = re.compile(r"/?|/[a-z]{2}(?:[-_][a-z]{2})?/?", re.I)  # the path of a home page: none, or its language
# What comes before a country's ending, as in acme.co.uk
_SECOND = {"ac", "co", "com", "edu", "gov", "net", "or", "org"}
_LEGAL = {"gmbh", "inc", "limited", "llc", "ltd", "plc"}


def sites(text: str) -> list[str]:
    """Each site that a text has an address on, once, as its scheme and host. The HTML of a page is read as text too."""
    return list(dict.fromkeys(m[0].rstrip(".,;:!?*_").lower() for m in _SITE.finditer(text)))


def from_links(company: str, advert: str, links: Iterable[str]) -> str:
    """The home page of the one site among these links whose host is the company's name, or "".

    `advert` is the advert's own link, which counts as one of them. Two such sites, as acme.com and acme.org, leave
    nobody sure which is the company's.
    """
    called = _called(company, advert)
    homes: dict[str, str] = {}
    for link in (advert, *links):
        scheme, host = _parts(link)
        bare = host.removeprefix("www.")
        is_theirs = host and _is_called(bare, called) and not _is_another_s(host)
        if is_theirs and (bare not in homes or (scheme == "https" and homes[bare].startswith("http:"))):
            homes[bare] = f"{scheme}://{host}"
    return next(iter(homes.values())) if len(homes) == 1 else ""


def from_answer(company: str, advert: str, answer: object) -> str:
    """The home page in what the research answered, or "" when it gives none that can be the company's.

    The host may have another name than the company, as its product's or one that only begins like it. Then the address
    has to look like a home page: a page further down is more likely about the company, as one in a directory is.
    """
    said = str(answer or "")
    called = _called(company, advert)
    beside = _LINKED.sub(" ", said)
    links = _ADDRESS.findall(beside) or _LINKED.findall(said)
    if not called or not links or re.search(r"\w", _ADDRESS.sub(" ", beside)):  # words beside it are a doubt
        return ""
    found = {_parts(link)[1].removeprefix("www."): link for link in reversed(links)}
    if len(found) != 1:
        return ""
    [link] = found.values()
    scheme, host = _parts(link)
    if not host or _is_another_s(host):
        return ""
    path = urlsplit(link).path.rstrip(".,;:!?*_")
    if _is_called(host.removeprefix("www."), called) or _LANGUAGE.fullmatch(path):
        return f"{scheme}://{host}"
    page = re.fullmatch(r"/([\w-]+)/?", path, re.ASCII)  # a company that has one page on the site of its group
    return f"{scheme}://{host}/{page[1]}" if page and _letters(page[1]) in called else ""


def placed(text: str, address: str = "") -> str:
    """An Index note that has `website`, below `advert`, with this address in it unless something is there already."""
    key = names.WEBSITE.key
    if not re.match(r"\ufeff?---[ \t]*\n", text):  # a note that has no properties is nothing of ours to begin
        return text
    if key in yaml_text.keys(text):
        return set_field(text, key, address) if address and yaml_text.is_empty(text, key) else text
    line = f'{key}: "{address}"' if address else f"{key}:"
    head, sep, body = text.partition("\n---")
    below = re.compile(rf"(?m)^{names.ADVERT.key}:.*(?:\n[ \t]+\S.*)*$")
    if m := below.search(head):
        return f"{head[: m.end()]}\n{line}{head[m.end() :]}{sep}{body}"
    return f"{head}\n{line}{sep}{body}"


def filled(text: str, address: str) -> str:
    """An Index note with this address in `website`, or as it is when there is none, or when one is there already."""
    return placed(text, address) if address else text


# ---------- what an address and a name are made of ----------


def _parts(address: str) -> tuple[str, str]:
    """The scheme and host of a web address, both plain and in lower case, or "" for each when it can be no home page.

    Refused are an address with a name to sign in with, as "acme.com@other.com" leads elsewhere than it seems, one with
    a port, an IP address, and a name that only your own network has.
    """
    try:
        parts = urlsplit(address.strip())
        host, port = (parts.hostname or "").rstrip("."), parts.port
    except ValueError:
        return "", ""
    with suppress(UnicodeError):  # a letter that only looks like another shows in this form
        host = host.encode("idna").decode("ascii").lower()
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or port not in (None, 80, 443) or "@" in parts.netloc:
        return "", ""
    return (scheme, host) if _HOST.fullmatch(host) and not host.endswith(OWN_NETWORK) else ("", "")


def _is_another_s(host: str) -> bool:
    """Whether a host is one for a company's adverts, or a job board, a directory or a site where anyone has a page."""
    return bool(
        _CAREERS.search(host)
        or never_read(f"https://{host}")
        or common.site_of(below := f"x.{host}") != below  # so the job site's own address too
        or any(host == site or host.endswith(f".{site}") for site in NOT_THEIRS)
    )


def _called(company: str, advert: str) -> set[str]:
    """The company's name as a host has it, with and without an "and". None when the name is only the advert's own host.

    That is what stands for the name when nobody knows it (publish.company_of), and the host may be a job board's.
    """
    if company == _parts(advert)[1].removeprefix("www."):
        return set()
    said = re.sub(r"\(.*?\)", " ", company)
    found = set()
    for between in (" ", " and "):
        words = re.findall(r"[^\W_]+", _plain(said.replace("&", between)))
        while len(words) > 1 and words[-1] in _LEGAL:
            words.pop()
        found.add("".join(words))
    return found - {""}


def _is_called(bare: str, called: set[str]) -> bool:
    """Whether a host is one of these names and an ending. A name can hold the ending itself, such as Acme.ai."""
    own = _own_part(bare)
    is_whole = bare.split(".")[0] == own  # nothing stands before it, as in blog.acme.com
    return is_whole and (_letters(own) in called or _letters(bare) in called)


def _own_part(host: str) -> str:
    """The part of a host that its owner chose: "acme" in www.acme.com and in www.acme.co.uk."""
    parts = host.split(".")
    n = 3 if len(parts) > 2 and parts[-2] in _SECOND and len(parts[-1]) == 2 else 2
    return parts[-n]


def _letters(name: str) -> str:
    """The letters and digits of a part of a host, or of all of one."""
    with suppress(UnicodeError):
        name = name.encode("ascii").decode("idna")
    return "".join(re.findall(r"[^\W_]+", _plain(name)))


def _plain(text: str) -> str:
    """Text in lower case without its accents: Café is at cafe.com more often than at café.com."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()
