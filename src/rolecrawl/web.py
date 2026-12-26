"""Fetching from the web: pages and JSON, each site's robots.txt, and why there was no answer."""

from __future__ import annotations

import atexit
import contextlib
import http.client
import json
import logging
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import IO, Any

from . import connections, files, pace, robots, saved_files, sites

PROJECT_URL = "https://github.com/sgarciagallego/rolecrawl"
ROBOTS_DAYS = 1  # RFC 9309: a cached robots.txt should not be used for more than 24 hours
ROBOTS_OLDEST = 30  # days: how old a copy may stand in while the site cannot give a new one, as Google's crawler has it


def version() -> str:
    """This copy's version: from pyproject.toml in a clone, else the installed package's."""
    pyproject = files.ROOT / "pyproject.toml"
    if pyproject.is_file():
        return str(files.read_toml(pyproject)["project"]["version"])
    from importlib.metadata import PackageNotFoundError
    from importlib.metadata import version as installed

    try:
        return installed("rolecrawl")
    except PackageNotFoundError:
        return "unknown"


def user_agent() -> str:
    """Who is asking, as RFC 9110 suggests: the product, its version and where to read about it."""
    return f"rolecrawl/{version()} (+{PROJECT_URL})"


_log = logging.getLogger(__name__)
MAX_REDIRECTS = 5


class RobotsRefusedError(Exception):
    """A redirect to an address its site's robots.txt does not let rolecrawl read, or not for now: `why` says which."""

    def __init__(self, host: str, why: Refusal) -> None:
        super().__init__(host)
        self.why = why


class UncheckedRequest(urllib.request.Request):  # noqa: S310 - fetch and _robots_for check the scheme
    """A request whose redirects are followed without asking robots.txt: for a robots.txt itself, whose redirects
    RFC 9309 (2.3.1.2) says to follow, and for a public API read under its operator's terms. One to another site still
    waits for its turn there."""


class _WebRedirects(urllib.request.HTTPRedirectHandler):
    """Follows at most MAX_REDIRECTS redirects, only to http or https, each under the rules of a first request."""

    max_redirections = MAX_REDIRECTS

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        newurl = sites.without_own_port(newurl)
        if not sites.is_web(newurl):
            _log.warning("Refused a redirect from %s to an address that is not plain http or https", req.host)
            raise urllib.error.HTTPError(
                req.full_url, code, "redirect to a scheme other than http or https", headers, fp
            )
        if sites.never_read(newurl):  # a short link or a closed advert can lead to a site whose terms ban bots
            _log.warning("Refused a redirect from %s to a site rolecrawl never reads", req.host)
            raise urllib.error.HTTPError(req.full_url, code, "redirect to a site rolecrawl never reads", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            fp.close()  # urllib would read a redirect's whole body, of any size, only to drop it
            if isinstance(req, UncheckedRequest):
                there = new.host.lower()
                if there != req.host.lower() and not pace.take_turn(there, pace.gap_of(there)):
                    raise RobotsRefusedError(new.host, Refusal.BUSY)
                return UncheckedRequest(new.full_url, headers=dict(new.header_items()))
            if private_site(new.full_url):  # refused as a connection to it is, not as robots.txt's answer
                raise urllib.error.URLError(connections.NotPublicError(new.host))
            if not allowed(new.full_url):
                if (why := _why_not_allowed(new.full_url)) == Refusal.UNREACHED:  # nobody there to have a robots.txt
                    _log.warning("A redirect from %s leads to %s, which could not be reached", req.host, new.host)
                    raise urllib.error.URLError(connections.UnreachedError(new.host))
                _log.warning(
                    "Refused a redirect from %s to %s: its robots.txt does not allow it, or could not be read",
                    req.host,
                    new.host,
                )
                raise RobotsRefusedError(new.host, why)
            if not wait_turn(new.full_url):
                raise RobotsRefusedError(new.host, Refusal.BUSY)
        return new


OPENER = connections.guarded_opener(_WebRedirects())


_SHIPPED_APIS = pace.SHIPPED_HOSTS["documented_apis"]
_robots_lock = threading.Lock()
_robots: dict[str, tuple[robots.Robots | None, float]] = {}
_robots_turns: dict[str, threading.Lock] = {}  # one for each site, so a slow one holds up no other
_robots_unsaved: dict[str, dict[str, Any]] = {}  # what robots.json does not have yet
_robots_saved_at = -math.inf  # time.monotonic of the last save
_robots_file_lock = threading.Lock()
_robots_file: tuple[object, dict[str, Any]] = (None, {})  # robots.json as last read, with its path and time
SAVE_ROBOTS_EVERY = 10  # seconds: the file grows large, and every save writes it whole
# When each answer above is a day old. A site out of reach has no time here, unless it said when to ask again.
_robots_until: dict[str, float] = {}
_robots_led_to: dict[str, str] = {}  # for a site whose robots.txt is a redirect to one at rest, that one's host


class _ClosedSite(robots.Robots):
    """The rules for a site whose robots.txt is out of reach: nothing on it may be read (RFC 9309, 2.3.1.4)."""

    def __init__(self) -> None:
        super().__init__("User-agent: *\nDisallow: /\n", "rolecrawl")


class _PrivateSite(_ClosedSite):
    """The rules for a site on a private or local network, never connected to: nothing on it may be read."""


class _UnreachedSite(_ClosedSite):
    """The rules for a site that no request got to: nothing on it may be read, and its robots.txt never said so."""


def _robots_text(r: http.client.HTTPResponse, origin: str) -> str:
    """A robots.txt's text. One over robots.LIMIT loses the line cut there, as half a rule could close too much."""
    body = bytearray()
    for piece in connections.in_time(r, origin):
        body += piece
        if len(body) > robots.LIMIT:
            body = body[: robots.LIMIT + 1]
            body = body[: max(body.rfind(b"\n"), body.rfind(b"\r")) + 1]
            break
    return body.decode("utf-8", "replace")


def _robots_for(origin: str) -> tuple[robots.Robots | None, float]:
    """A site's robots.txt rules and its Crawl-delay, read once a day; None when every path is allowed.

    A site out of reach is asked once in a process, unless forget_closed_sites is called. One that answers "too many
    requests" for its robots.txt is out of reach too, and is asked once more after the time it names.
    """
    found = _ask_robots(origin)
    if isinstance(found[0], _ClosedSite) and (until := _robots_until.get(origin)):
        time.sleep(max(0.0, until - time.time()))  # with no lock held, so other sites are read meanwhile
        found = _ask_robots(origin)
    return found


def _robots_kept(status: int) -> bool:
    """Whether robots.txt's answer holds for a day. A network or server error, or "too many requests", does not."""
    return 0 < status < 500 and status != 429


# _fetch_robots' status for a site on a private or local network, for one that no connection was made to, and for one
# that was not asked, as it is left alone or no turn was left
PRIVATE, UNREACHED, NOT_ASKED = -1, -2, -3


def requests_sent() -> int:
    """How many requests this thread has sent. The same number after a fetch says that nothing was asked."""
    return int(getattr(_last_fetch, "sent", 0))


def _count_request() -> None:
    _last_fetch.sent = requests_sent() + 1


def _fetch_robots(origin: str) -> tuple[str, int]:
    """A site's robots.txt and the status it came with: 0 when it gave no answer, or PRIVATE or UNREACHED."""
    parts = urllib.parse.urlsplit(origin)
    host = parts.netloc.lower()
    _robots_led_to.pop(origin, None)
    if not pace.take_robots_turn(host):
        return "", NOT_ASKED
    req = UncheckedRequest(f"{origin}/robots.txt", headers={"User-Agent": user_agent()})
    _count_request()
    try:
        with OPENER.open(req, timeout=10) as r:
            return _robots_text(r, origin), r.status
    except urllib.error.HTTPError as e:
        if pace.note_refusal(req.full_url, e):
            _robots_until[origin] = time.time() + (pace.retry_after(e) or 0.0)
        return "", e.code
    except RobotsRefusedError as e:  # it redirects to a site that is left alone, so this one waits for that too
        _robots_led_to[origin] = str(e).lower()
        pace.note_refused_by(_robots_led_to[origin])
        return "", 429
    except urllib.error.URLError as e:
        # The site itself, not one its robots.txt redirects to: that site answered, with no robots.txt to read.
        if (
            isinstance(e.reason, connections.NotPublicError | connections.UnreachedError)
            and e.reason.host.lower() == parts.hostname
        ):
            return "", PRIVATE if isinstance(e.reason, connections.NotPublicError) else UNREACHED
        return "", 0
    except Exception:  # noqa: BLE001 - unreachable: treated as RFC 9309 says
        return "", 0


def _ask_robots(origin: str) -> tuple[robots.Robots | None, float]:
    """What _robots_for returns, from memory, the file or the site. Only the threads that want this site wait for it."""
    with _robots_lock:
        if (known := _robots_known(origin)) is not None:
            return known
        turn = _robots_turns.setdefault(origin, threading.Lock())
    with turn:
        with _robots_lock:
            if (known := _robots_known(origin)) is not None:  # another thread asked meanwhile
                return known
            _robots_until.pop(origin, None)
            hit = _robots_unsaved.get(origin)
        hit = hit or _robots_on_disk().get(origin)
        # An older version could keep an answer that is not to be kept: it is asked again.
        if hit and _robots_kept(hit["status"]) and time.time() - hit["fetched"] < ROBOTS_DAYS * 86400:
            found = hit
        else:
            found = _new_robots(origin, hit)
        with _robots_lock:
            rules = _rules(origin, found)
            if found.get("asked", True):
                _robots[origin] = rules
            else:  # it is asked once its rest is over, and an old copy is not taken for a new one
                _robots.pop(origin, None)
            return rules


def _new_robots(origin: str, before: dict[str, Any] | None) -> dict[str, Any]:
    """What the site answers for its robots.txt now, or the copy from `before` when it cannot give one.

    A site that is there and gives no answer, a server error or "too many requests" is held to its last rules (RFC
    9309, 2.4), and is asked again an hour later or by the next run. With no such copy it is out of reach.
    """
    asked = time.time()
    text, status = _fetch_robots(origin)
    found = {"text": text, "status": status, "fetched": asked}
    if _robots_kept(status):
        _keep_robots(origin, found)
        return found
    holds = before and _robots_kept(before["status"]) and asked - before["fetched"] < ROBOTS_OLDEST * 86400
    if before and holds and status not in (PRIVATE, UNREACHED):
        found = before | {"fetched": asked - ROBOTS_DAYS * 86400 + 3600}
    return found | {"asked": status != NOT_ASKED}


def _sound(kept: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The entries of robots.json in the form of _new_robots. Any other counts as not there, so its site is asked."""
    forms = (("text", str), ("status", int), ("fetched", (int, float)))
    return {o: r for o, r in kept.items() if isinstance(r, dict) and all(isinstance(r.get(k), t) for k, t in forms)}


def _robots_on_disk() -> dict[str, Any]:
    """robots.json, read again only when it has changed: it holds thousands of sites once companies were looked for."""
    global _robots_file  # noqa: PLW0603 - one copy for the process
    path = saved_files.STATE / "robots.json"
    with _robots_file_lock:
        try:
            now = (path, path.stat().st_mtime_ns)
        except OSError:
            return {}
        if _robots_file[0] != now:
            _robots_file = (now, _sound(saved_files.load_state("robots.json", {})))
        return _robots_file[1]


def _robots_known(origin: str) -> tuple[robots.Robots | None, float] | None:
    """A site's rules from this process's memory, while they hold. Called with _robots_lock held."""
    return _robots.get(origin) if time.time() < _robots_until.get(origin, math.inf) else None


def _rules(origin: str, found: dict[str, Any]) -> tuple[robots.Robots | None, float]:
    """The rules and the Crawl-delay in one answer for a robots.txt, and in _robots_until how long they hold."""
    status, text = found["status"], found["text"]
    if not _robots_kept(status):
        return {PRIVATE: _PrivateSite, UNREACHED: _UnreachedSite}.get(status, _ClosedSite)(), 0.0
    _robots_until[origin] = found["fetched"] + ROBOTS_DAYS * 86400
    if not 200 <= status < 300 or not text.strip():
        return None, 0.0
    rules = robots.Robots(text, "rolecrawl")
    return rules, min(rules.delay, float(pace.HOSTS["max_gap"]))


def _keep_robots(origin: str, found: dict[str, Any]) -> None:
    """Keep an answer for robots.json, which is written at most every SAVE_ROBOTS_EVERY seconds, and at the end."""
    with _robots_lock:
        _robots_unsaved[origin] = found
        if time.monotonic() - _robots_saved_at < SAVE_ROBOTS_EVERY:
            return
    save_robots()


def save_robots() -> None:
    """Merge what this process read into robots.json as it is now, and drop what is too old to be of use.

    The state lock is never held while a site is asked.
    """
    global _robots_saved_at
    with _robots_lock:
        new, _robots_saved_at = dict(_robots_unsaved), time.monotonic()
    if not new:
        return
    oldest = time.time() - ROBOTS_OLDEST * 86400
    try:
        saved_files.update_state(
            "robots.json",
            lambda now: {o: r for o, r in (_sound(now) | new).items() if r["fetched"] > oldest or o in new},
            {},
        )
    except (saved_files.StateBusyError, OSError) as e:
        # only a cache: the answers are used now, and fetched again next run
        _log.warning("robots.txt for %s was not cached: %s", ", ".join(sorted(new)[:3]), e)
    with _robots_lock:
        for origin, found in new.items():
            if _robots_unsaved.get(origin) is found:
                del _robots_unsaved[origin]


atexit.register(save_robots)


def forget_closed_sites() -> None:
    """Let a process that runs for weeks ask a site again: one out of reach, or one that had its rest.

    A run leaves such a site until its end. The watcher calls this before each advert it adds.
    """
    pace.forget_old_refusals()
    _forget_closed_robots()


def _forget_closed_robots() -> None:
    """Let the robots.txt of every site that was out of reach be asked for again."""
    with _robots_lock:
        for origin in [o for o, (rules, _) in _robots.items() if isinstance(rules, _ClosedSite)]:
            del _robots[origin]


@contextlib.contextmanager
def second_try(seconds: float) -> Iterator[float]:
    """Let a run ask the sites it left alone once more, now that they had their rest. Gives when it ends.

    Every request inside keeps pace.SLOWER times the usual gap, and a site that was left alone keeps it from then on.
    One that asked for a time still to come stays left alone. After `seconds`, no request has a turn.
    """
    try:
        with pace.slower_turns(seconds) as ends:
            _forget_closed_robots()
            yield ends
    finally:
        if pace.out_of_time:  # a robots.txt that had no turn is not one the site could not give
            _forget_closed_robots()


def documented_api(url: str) -> bool:
    """Whether an address is a public API, read under the terms its operator publishes (data/hosts.toml)."""
    parts = urllib.parse.urlsplit(url)
    apis = [*_SHIPPED_APIS, *pace.HOSTS.get("documented_apis", [])]
    return any(parts.netloc.lower() == api["host"] and parts.path.startswith(api["path"]) for api in apis)


def private_site(url: str) -> bool:
    """Whether an address was found to be on a private or local network when its robots.txt was asked for."""
    if documented_api(url):
        return False
    parts = urllib.parse.urlsplit(url)
    return isinstance(_robots_for(f"{parts.scheme}://{parts.netloc}")[0], _PrivateSite)


def allowed(url: str) -> bool:
    """Whether the site's robots.txt lets rolecrawl read this address."""
    if documented_api(url):
        return True
    parts = urllib.parse.urlsplit(url)
    rules, _ = _robots_for(f"{parts.scheme}://{parts.netloc}")
    return rules is None or rules.allows(url)


def at_rest(url: str) -> bool:
    """Whether the site of an address that `allowed` refuses is left alone.

    pace.refused_by then names it, or the site at rest that its robots.txt leads to.
    """
    parts = urllib.parse.urlsplit(url)
    if there := _robots_led_to.get(f"{parts.scheme}://{parts.netloc}"):
        pace.left_alone(there)
    return pace.left_alone(parts.netloc.lower())


def wait_turn(url: str) -> bool:
    """Leave at least the site's gap between requests to it, however many threads are fetching.

    A site that asked for time gets it from every thread. False when the site is left alone (see `pace.note_refusal`).
    """
    parts = urllib.parse.urlsplit(url)
    host = parts.netloc.lower()
    _, delay = _robots_for(f"{parts.scheme}://{parts.netloc}")
    return pace.take_turn(host, pace.gap_of(host, delay))


class Refusal(StrEnum):
    """Why a fetch gave no body: what `fetch` reports beside it."""

    NONE = ""  # it answered
    NOT_WEB = "not http or https"
    ROBOTS = "robots.txt says no"  # to the address, or to one it redirects to
    NO_RULES = "its robots.txt could not be read"  # so the site is closed for now
    TOO_LONG = "too long to check"  # against the site's robots.txt (robots.LONGEST_ADDRESS)
    NOT_PUBLIC = "not a public address"
    UNREACHED = "not reached"  # no connection to the site, or to one it redirects to (UnreachedError)
    BUSY = "asked for fewer requests"  # so it is left alone for now (pace.note_refusal)
    GONE = "not there"  # 404 or 410: a job board that was closed or renamed
    NO_ANSWER = "no answer"  # an error status, no answer in time, a refused redirect or a body over MAX_BODY
    REFUSED = "refused to answer"  # 401 or 403, which it can give to a program or a network that it does not want
    ODD = "an answer rolecrawl cannot read"  # such as a maintenance page in place of a list of jobs


# The reasons that can be over an hour later, or tomorrow. The others are the site's answer.
FOR_NOW = frozenset(
    {Refusal.NO_RULES, Refusal.UNREACHED, Refusal.BUSY, Refusal.NO_ANSWER, Refusal.REFUSED, Refusal.ODD}
)


@dataclass(frozen=True)
class Fetched:
    """What one fetch gave: its body as text, or None and the reason in `refused`."""

    body: str | None
    refused: Refusal = Refusal.NONE
    url: str = ""  # the address that answered, after any redirect; "" with no body


def _why_not_allowed(url: str) -> Refusal:
    """The reason for an address that `allowed` refuses."""
    if private_site(url):
        return Refusal.NOT_PUBLIC
    parts = urllib.parse.urlsplit(url)
    rules, _ = _robots_for(f"{parts.scheme}://{parts.netloc}")
    if isinstance(rules, _UnreachedSite):
        return Refusal.UNREACHED
    if isinstance(rules, _ClosedSite):
        return Refusal.BUSY if at_rest(url) else Refusal.NO_RULES
    if rules and rules.too_long(url):
        return Refusal.TOO_LONG
    return Refusal.BUSY if allowed(url) else Refusal.ROBOTS  # its rest ended since it was turned away


def _why_error(status: int, wait: float | None) -> Refusal:
    """The reason in an error status, whose answer asked to be left for `wait` seconds."""
    if status in (404, 410):
        return Refusal.GONE
    if status == 429 or wait is not None:
        return Refusal.BUSY
    return Refusal.REFUSED if status in (401, 403) else Refusal.NO_ANSWER


_last_fetch = threading.local()


def why_no_answer() -> Refusal:
    """Why this thread's last fetch gave nothing to read, for callers of `get`, which only have None."""
    refused: Refusal = getattr(_last_fetch, "refused", Refusal.NONE)
    return refused or Refusal.ODD


def fetch(
    url: str,
    timeout: float = 15,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    polite: bool = True,
) -> Fetched:
    """Fetch a URL: its body as text, or None with the reason it was refused or failed (see `_fetch`)."""
    found = _fetch(url, timeout, data, headers, polite)
    _last_fetch.refused = found.refused
    return found


def _fetch(
    url: str,
    timeout: float,
    data: bytes | None,
    headers: dict[str, str] | None,
    polite: bool,
) -> Fetched:
    """What `fetch` gives, before it is remembered for why_no_answer.

    Only http and https: many URLs come from adverts and careers pages, and urllib would
    otherwise open a file: URL from one and read a local file. `polite` (every read of another
    site) follows robots.txt, paces requests, does both again for each redirect, and opens through
    OPENER, which connects only to public addresses. It's off for your own addresses, such as
    notify_url, often on your home network: those use the system's opener. A body over MAX_BODY is
    no answer either way.
    """
    url = sites.without_own_port(url)
    if not sites.is_web(url):
        return Fetched(None, Refusal.NOT_WEB)
    if polite:
        if not allowed(url):
            return Fetched(None, _why_not_allowed(url))
        if not wait_turn(url):
            return Fetched(None, Refusal.BUSY)
    kind = UncheckedRequest if polite and documented_api(url) else urllib.request.Request  # noqa: S310 - checked by is_web
    req = kind(url, data=data, headers={"User-Agent": user_agent(), **(headers or {})})
    for attempt in (1, 2):
        _count_request()
        try:
            with OPENER.open(req, timeout=timeout) if polite else urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - scheme checked by is_web
                body = connections.read_capped(r, url)
                if body is None:
                    return Fetched(None, Refusal.NO_ANSWER)
                pace.note_answer(r.geturl())  # where a redirect led, as a refusal is noted there
                return Fetched(body.decode("utf-8", "replace"), url=r.geturl())
        except RobotsRefusedError as e:
            pace.note_refused_by(str(e).lower())
            return Fetched(None, e.why)
        except urllib.error.HTTPError as e:
            if polite and pace.note_refusal(url, e) and attempt == 1 and wait_turn(url):
                continue
            wait = pace.retry_after(e) if e.code in (429, 503) else None
            if not polite and attempt == 1 and wait is not None and wait <= pace.LONGEST_WAIT:
                time.sleep(wait)
                continue
            return Fetched(None, _why_error(e.code, wait))
        except urllib.error.URLError as e:  # urllib wraps the socket's error, NotPublicError included
            why = Refusal.UNREACHED if isinstance(e.reason, connections.UnreachedError) else Refusal.NO_ANSWER
            return Fetched(None, Refusal.NOT_PUBLIC if isinstance(e.reason, connections.NotPublicError) else why)
        except Exception:  # noqa: BLE001 - any network or HTTP error means "no answer" to the callers
            return Fetched(None, Refusal.NO_ANSWER)
    return Fetched(None, Refusal.NO_ANSWER)


def get(
    url: str,
    timeout: float = 15,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    polite: bool = True,
) -> str | None:
    """Fetch a URL and return its body as text, or None on any failure, a refusal, or robots.txt saying no.

    The same fetch as `fetch`, for the callers that only need the body.
    """
    return fetch(url, timeout, data, headers, polite).body


def get_json(url: str, **kw: Any) -> Any:
    """Fetch a URL and parse it as JSON, or return None if either step fails."""
    body = get(url, **kw)
    try:
        return json.loads(body) if body else None
    except ValueError:
        return None
