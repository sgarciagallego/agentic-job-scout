"""Which addresses rolecrawl may read, and the sites that it never does."""

from __future__ import annotations

import contextlib
import re
import urllib.parse

# A host that hides its port or a letter. Python reads %3A443, :+443, :4_43 and :0443 as port 443, so each would pass for
# one more site. An escape may stand for a letter outside English (RFC 3986, 3.2.2), and urllib writes one in a redirect.
_ODD_HOST = re.compile(r"(?i)%(?![89a-f][0-9a-f])|:(?!(?:[1-9][0-9]*)?$)[^:]*$")


def is_web(url: str) -> bool:
    """Whether a URL is http or https, the only schemes the pipeline fetches, with a host that is written plainly.

    An IPv6 address in its brackets is, whatever stands there. Your own can name a network card, as in [fe80::1%eth0],
    and connections.connect_public refuses anyone else's.
    """
    m = re.match(r"(?i)https?://(?:\[[^\[\]/?#]*\])?([^/?#]*)", url)
    return bool(m and not _ODD_HOST.search(m[1]))


def without_own_port(url: str) -> str:
    """The address without the port that its scheme has anyway: https://x.example:443/jobs is https://x.example/jobs.

    A full stop at the end of the host goes too, as x.example. is the same site.
    """
    for scheme, port in (("https", 443), ("http", 80)):
        url = re.sub(rf"(?i)^({scheme}://[^/?#]*):(0*{port})?(?=[/?#]|$)", r"\1", url)
    return re.sub(r"(?i)^(https?://[^/?#]*[^/?#.])\.(?=(?::[0-9]+)?(?:[/?#]|$))", r"\1", url)


# Sites whose terms ban automated collection, never read by rolecrawl and blocked from the AI's research (ai_*.py).
# A project rule, not a preference, so it lives here: a user's copy of data/hosts.toml replaces the shipped one whole,
# and a copy made to tune pacing would drop it. Each name covers its subdomains too. never_read and Claude Code know a
# country site by its name (NEVER_READ_NAMES). The block lists of the APIs take no wildcard, so they block those named here.
NEVER_READ = (
    "linkedin.com",
    "lnkd.in",  # LinkedIn's own short links
    "indeed.com",
    "indeed.co.uk",
    "glassdoor.com",
    "glassdoor.co.uk",
    "glassdoor.ca",
    "glassdoor.com.au",
    "glassdoor.de",
    "glassdoor.es",
    "glassdoor.fr",
    "glassdoor.ie",
    "glassdoor.at",
    "glassdoor.be",
    "glassdoor.ch",
    "glassdoor.co.in",
    "glassdoor.co.nz",
    "glassdoor.co.za",
    "glassdoor.com.ar",
    "glassdoor.com.br",
    "glassdoor.com.hk",
    "glassdoor.com.mx",
    "glassdoor.it",
    "glassdoor.nl",
    "glassdoor.pl",
    "glassdoor.pt",
    "glassdoor.se",
    "glassdoor.sg",
    "levels.fyi",
)
# Names that belong to one of those sites under any country's ending: .nl, .co.nz or .com.br. Two letters are always
# a country, so no list of them grows old. Levels.fyi has one address, and "levels" is anyone's word.
NEVER_READ_NAMES = ("linkedin", "indeed", "glassdoor")
_COUNTRY_SITE = re.compile(rf"(?:^|\.)(?:{'|'.join(NEVER_READ_NAMES)})\.(?:com?\.)?[a-z]{{2}}$")


def never_read(url: str) -> bool:
    """Whether an address is on a site in NEVER_READ, on its site for a country, or on a subdomain of either."""
    try:
        # As urllib connects: escapes in the host are undone first, so %6c is l and %3A443 is a port.
        netloc = urllib.parse.unquote(urllib.parse.urlsplit(url.strip()).netloc)
        host = urllib.parse.urlsplit(f"//{netloc}").hostname or ""
    except ValueError:  # no address at all, such as http://[: nothing can fetch it
        return False
    with contextlib.suppress(UnicodeError):  # as the name is looked up: wide letters and other full stops are plain
        host = host.encode("idna").decode("ascii").lower()
    host = host.rstrip(".")
    return any(host == site or host.endswith("." + site) for site in NEVER_READ) or bool(_COUNTRY_SITE.search(host))
