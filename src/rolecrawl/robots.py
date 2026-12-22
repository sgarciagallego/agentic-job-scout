"""robots.txt as RFC 9309 reads it, with the same answer on every Python (decision 0022).

`urllib.robotparser` differs from version to version, so the rules are read here. Where a rule or an address can be
read in two ways, such as "%2F" for "/", the site's wish wins: a Disallow covers both, an Allow only what it spells.
A file is untrusted, so only the rules for this crawler and for "*" are kept, each once.
"""

from __future__ import annotations

import posixpath
import re
import string
import urllib.parse

LIMIT = 500 * 1024  # bytes read of a robots.txt: RFC 9309 (2.5) asks for at least 500 KiB
LONGEST_ADDRESS = 2000  # characters: a longer one is refused, as matching it with every rule takes time
UNRESERVED = frozenset(string.ascii_letters + string.digits + "-._~")
SAFE = "/?:@!&'()+,;=[]#"  # characters an address may hold as they are, apart from the unreserved
PRODUCT_TOKEN = re.compile(r"[a-z_-]+|\*", re.I)
SECONDS = re.compile(r"\d{1,6}(\.\d+)?", re.ASCII)
ESCAPE = re.compile(r"%(?:[0-9a-fA-F]{2})?")
TARGET = re.compile(r"[^:/?#]+://[^/?#]*(.*)", re.S)


def _spelt(text: str, plain: frozenset[str]) -> str:
    """Text with the escapes of `plain` characters undone, and every other escape in capitals."""

    def one(m: re.Match[str]) -> str:
        if len(m[0]) == 1:
            return "%25"  # a % that begins no escape
        char = chr(int(m[0][1:], 16))
        return char if char in plain else m[0].upper()

    text = ESCAPE.sub(one, text) if "%" in text else text
    return urllib.parse.quote(text, safe=SAFE + "%*$", errors="replace")


def _sent(url: str) -> str:
    """The path and query of an address as urllib sends them, an empty query too, with * and $ as plain characters."""
    m = TARGET.match(url.strip())
    sent = m[1] if m else ""
    sent = sent.rpartition("#")[0] if "#" in sent else sent
    return (sent if sent.startswith("/") else f"/{sent}").replace("*", "%2A").replace("$", "%24")


def _loose(path: str) -> str:
    """A path in the form where "%2F" is "/", as is every escape but those of %, * and $."""
    return _spelt(path, UNRESERVED | frozenset(SAFE))


def _strict(path: str) -> str:
    """A path in the form where "%2F" is not "/". After the "?" they are the same (RFC 9309, 2.2.2, figure 4)."""
    head, mark, query = path.partition("?")
    return _spelt(head, UNRESERVED) + mark + _loose(query)


def _tidy(path: str) -> str:
    """The path a server may serve for one with "..", "." or "//" in it, however they are spelt."""
    head, mark, query = path.partition("?")
    head = _loose(head)
    page = posixpath.normpath(head).lstrip("/")
    slash = "/" if page and head.endswith(("/", "/.", "/..")) else ""
    return path if f"/{page}{slash}" == head else f"/{page}{slash}{mark}{query}"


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
        agent = agent.lower()
        # The rules of each group: how long the rule is, whether it allows, and the rule. A dict keeps each once.
        groups: dict[str, dict[tuple[int, bool, str], None]] = {}
        delays: dict[str, float] = {}
        names: set[str] = set()
        naming = False  # whether only names have come since the group began, so that the next one joins it
        for line in re.split(r"[\r\n]+", text.removeprefix("\ufeff")):
            field, _, value = (part.strip() for part in line.partition("#")[0].partition(":"))
            field = field.lower()
            if field == "user-agent":
                names = names if naming else set()
                naming = True
                if (m := PRODUCT_TOKEN.match(value)) and (name := m[0].lower()) in (agent, "*"):
                    names.add(name)
                    groups.setdefault(name, {})
            elif field in ("allow", "disallow"):
                naming = False
                if value and names:  # "Disallow:" with no path closes nothing
                    rule = self._rule(value, field == "allow")
                    for name in names:
                        groups[name][rule] = None
            elif field == "crawl-delay" and SECONDS.fullmatch(value):  # no part of the RFC, so it ends no group
                for name in names:
                    delays[name] = max(delays.get(name, 0.0), float(value))
        mine = agent if agent in groups else "*"
        self.rules = sorted(groups.get(mine, {}), reverse=True)  # the longest first, and an allow before its equal
        self.delay = delays.get(mine, 0.0)

    @staticmethod
    def _rule(value: str, allow: bool) -> tuple[int, bool, str]:
        """A rule with its length. A $ that is not its last character is a plain one."""
        if not allow and value[0] not in "/*":
            value = f"/{value}"  # "Disallow: private" can only mean /private
        end = "$" if value.endswith("$") else ""
        path = value.removesuffix("$").replace("$", "%24")
        loose = _loose(path) + end
        return len(loose), allow, _strict(path) + end if allow else loose

    def allows(self, url: str) -> bool:
        """Whether an address may be read: the longest rule that covers it decides, and an allow wins a tie."""
        if not self.rules:
            return True
        if self.too_long(url):
            return False
        sent = _sent(url)
        if _loose(sent) == "/robots.txt":
            return True
        return all(self._allows(path) for path in {sent, _tidy(sent)})

    def too_long(self, url: str) -> bool:
        """Whether an address is refused for its length alone: there are rules, and it is too long to match."""
        return bool(self.rules) and len(_sent(url)) > LONGEST_ADDRESS

    def _allows(self, path: str) -> bool:
        loose, strict = _loose(path), _strict(path)
        for _, allow, rule in self.rules:
            if _matches(rule, strict if allow else loose):
                return allow
        return True
