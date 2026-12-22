"""robots.txt as RFC 9309 reads it, with the same answer on every Python (decision 0022).

`urllib.robotparser` differs from version to version, so the rules are read here. An address and a rule are
compared as they are spelt, with percent-escapes in one form: "/" and "%2F" are two different characters.
"""

from __future__ import annotations

import re
import string
import urllib.parse

LIMIT = 500 * 1024  # bytes read of a robots.txt: RFC 9309 (2.5) asks for at least 500 KiB
UNRESERVED = frozenset(string.ascii_letters + string.digits + "-._~")
PRODUCT_TOKEN = re.compile(r"[a-z_-]+|\*", re.I)
SECONDS = re.compile(r"\d{1,6}(\.\d+)?", re.ASCII)


def _plain(path: str) -> str:
    """A path with its escapes in one form, so two spellings of it compare equal (RFC 9309, 2.2.2)."""

    def one(m: re.Match[str]) -> str:
        char = chr(int(m[0][1:], 16))
        return char if char in UNRESERVED else m[0].upper()

    return re.sub(r"%[0-9a-fA-F]{2}", one, urllib.parse.quote(path, safe="%/?:@!$&'()*+,;=[]"))


def _matches(pattern: str, path: str) -> bool:
    """Whether a rule covers a path: * is any text, and a last $ is the path's end.

    Each piece between two * is searched for once, with no regular expression, so no pattern is slow.
    """
    end = pattern.endswith("$")
    first, *rest = pattern.removesuffix("$").split("*")
    if not path.startswith(first):
        return False
    if not rest:
        return not end or path == first
    at, last = len(first), rest.pop() if end else ""
    for piece in rest:
        if (found := path.find(piece, at)) < 0:
            return False
        at = found + len(piece)
    return len(path) - len(last) >= at and path.endswith(last)


class Robots:
    """One site's rules for one crawler, and the Crawl-delay it asks for, in seconds."""

    def __init__(self, text: str, agent: str) -> None:
        groups: dict[str, list[tuple[str, bool]]] = {}  # each name's rules, from every group that names it
        delays: dict[str, float] = {}
        names: list[str] = []
        naming = False  # whether only names have come since the group began, so that the next one joins it
        for line in re.split(r"[\r\n]+", text.removeprefix("\ufeff")):
            field, _, value = (part.strip() for part in line.partition("#")[0].partition(":"))
            field = field.lower()
            if field == "user-agent":
                names = names if naming else []
                naming = True
                if m := PRODUCT_TOKEN.match(value):
                    names.append(m[0].lower())
                    groups.setdefault(names[-1], [])
            elif field in ("allow", "disallow"):
                naming = False
                if value:  # "Disallow:" with no path closes nothing
                    for name in names:
                        groups[name].append((_plain(value), field == "allow"))
            elif field == "crawl-delay" and SECONDS.fullmatch(value):  # no part of the RFC, so it ends no group
                for name in names:
                    delays[name] = max(delays.get(name, 0.0), float(value))
        mine = agent.lower() if agent.lower() in groups else "*"
        self.rules, self.delay = groups.get(mine, []), delays.get(mine, 0.0)

    def allows(self, url: str) -> bool:
        """Whether an address may be read: the longest rule that covers it decides, and an allow wins a tie."""
        parts = urllib.parse.urlsplit(url)
        path = _plain((parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
        if path == "/robots.txt":
            return True
        path = path.replace("*", "%2A").replace("$", "%24")  # in an address these are plain characters
        covering = [(len(rule), allow) for rule, allow in self.rules if _matches(rule, path)]
        return max(covering, default=(0, True))[1]
