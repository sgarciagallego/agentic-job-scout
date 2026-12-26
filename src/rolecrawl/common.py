"""Shared helpers for the job pipeline: settings, paths, logging, HTTP, text cleaning and state."""

from __future__ import annotations

import atexit
import bisect
import contextlib
import copy
import email.utils
import errno
import functools
import hashlib
import html
import http.client
import ipaddress
import json
import logging
import math
import os
import re
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from typing import IO, Any, ClassVar, Literal, LiteralString

from . import files, names, robots, settings, ui

# The project folder holds only the code and the files that ship with it. Everything the pipeline
# writes for you goes in the folders files.app_dir gives: the XDG Base Directory folders on Linux and
# macOS, Microsoft's known folders on Windows. So deleting or updating the project never touches it
# (see docs/files.md, "Where your files live"). On Linux and macOS:
#   files.user_dir()  ~/.config/rolecrawl       your settings and your copies of shipped files
#   DATA              ~/.local/share/rolecrawl  what's worth backing up: your boards, the AI's verdicts
#   STATE             ~/.local/state/rolecrawl  history between runs: seen adverts, fingerprints, logs
#   CACHE             ~/.cache/rolecrawl        anything a run can fetch again: listings, the registry
ROOT = files.ROOT
LEGACY_CONFIG = ROOT / "config.json"  # where settings lived before config.toml
DATA = files.app_dir("data")
STATE = files.app_dir("state")
CACHE = files.app_dir("cache")
REVIEWS = DATA / "reviews"  # <date>_reviewed.json: the AI's verdicts, kept for calibration
BACKUPS = DATA / "backups"
LOGS = STATE / "logs"  # pipeline.log and discover.log
LISTINGS = CACHE / "listings"  # <date>_listings.json and _discards.jsonl, deleted after keep_run_files_days
# The company job boards each run reads in full: a shared starting list that ships with the code,
# plus the boards your own runs found, because they follow your job titles.
COMPANIES = files.SHIPPED / "data" / "companies.json"
MY_COMPANIES = DATA / "companies.json"
# Which folder each saved file belongs in; anything not named here is state.
SAVED_IN = {
    "companies.json": DATA,
    "market_pay.json": DATA,
    "registry.json": CACHE,  # the career-ops registry, downloaded again weekly
}
PROJECT_URL = "https://github.com/sgarciagallego/rolecrawl"
ROBOTS_DAYS = 1  # RFC 9309: a cached robots.txt should not be used for more than 24 hours
ROBOTS_OLDEST = 30  # days: how old a copy may stand in while the site cannot give a new one, as Google's crawler has it

# A listing as every stage passes it on: src, co, title, loc, date, url, pay, employment and text,
# plus whatever later stages add (score, verdict, pay_info and so on).
Job = dict[str, Any]
Config = dict[str, Any]


class Plain(names.Reason):
    """A check's failure built only from fixed text and numbers, by `plain`: safe for a log or an alert.

    It quotes nothing from your letter, CV, evidence or settings, so a draft alert can show it.
    """


def plain(
    label: Literal["CV", "Cover letter"], template: LiteralString, *numbers: int, short: LiteralString = ""
) -> Plain:
    """A failure such as "CV: 3 pages, expected at most 2". The templates must be literals, and only numbers fill them.

    `short` is what the alert of a failed draft says of it, and is needed only for what can fail one: "the CV has 3
    pages, and may have 2".
    """
    if not all(type(n) is int for n in numbers):
        raise TypeError("only whole numbers can fill a plain failure")
    what = "the CV" if label == "CV" else "the cover letter"
    told = f"{short.format(*numbers, what=what)}. Its Application note says what to fix." if short else ""
    return Plain(f"{label}: " + template.format(*numbers), told)


def config_path() -> Path:
    """~/.config/rolecrawl/config.toml, or the file ROLECRAWL_CONFIG names (the tests use tests/config.toml)."""
    return Path(os.environ.get("ROLECRAWL_CONFIG") or files.user_dir() / "config.toml")


_kept: Config | None = None  # the settings that this process works with, whatever config.toml says now
_keeps = False  # whether the first ones that config() reads are kept
LIMITS = ("monthly_budget", "max_calls_per_day")  # someone who lowers one means now, for the work in progress too


def keep_settings(cfg: Config | None) -> None:
    """Have config() answer with these settings, whatever becomes of config.toml meanwhile. None ends it.

    The watcher takes new ones between two pieces of work, and any other command keeps its first (keeps_settings).
    """
    global _kept  # noqa: PLW0603 - one process works with one set of settings
    _kept = cfg


def keeps_settings(command: Callable[[], None]) -> Callable[[], None]:
    """Have a command that takes minutes end with the settings it began with.

    A change half way is for the next one, and a slip in it, or a file that is half saved, loses no work that was paid.
    """

    @functools.wraps(command)
    def on_one_set() -> None:
        global _keeps  # noqa: PLW0603 - as in keep_settings
        _keeps = True
        try:
            command()
        finally:
            _keeps = False
            keep_settings(None)

    return on_one_set


def config() -> Config:
    """Your settings, as read_config gives them, or those that were kept, with the LIMITS that the file has now."""
    if (kept := _kept) is None:
        cfg = read_config()
        if _keeps:
            keep_settings(cfg)
        return cfg
    cfg = dict(kept)
    with suppress(OSError, ValueError, SystemExit):  # half saved, or with a mistake: the limits from before
        now = read_config()
        cfg |= {name: now[name] for name in LIMITS}
    return cfg


def read_config() -> Config:
    """Load config.toml, check every setting, and add defaults and the absolute paths the stages use.

    A mistake stops the run with a list of what to fix (see settings.py), rather than
    letting a typo switch a rule off without anyone noticing.
    """
    path = config_path()
    if not path.exists():
        if LEGACY_CONFIG.exists():
            raise SystemExit(
                f"Your settings are still in {ui.short(LEGACY_CONFIG)}: run {files.program()} init to move them to "
                f"{ui.short(path)}"
            )
        raise SystemExit(
            f"There are no settings at {ui.short(path)}. Run {files.program()} init to make them. If you had settings "
            "before, put your backup of them there instead: your roles and history are kept."
        )
    loaded = settings.load(files.read_toml(path), ui.short(path))
    say_overlaps(loaded)
    say_corrections(loaded)
    say_one_day(loaded)
    return loaded


_said_overlaps: set[settings.Overlap] = set()


def say_overlaps(cfg: Config) -> None:
    """Say, once in each process, which entries still leave out employment you accept.

    At a terminal it quotes the entry. A log gets the setting's name alone, as a mistake in the settings does.
    """
    new = [o for o in settings.overlaps(cfg) if o not in _said_overlaps]
    _said_overlaps.update(new)
    if new and not ui.watched(sys.stderr):
        logging.getLogger(__name__).warning(
            "%s and employment_types disagree about the employment you accept. Run %s init to see how.",
            " and ".join(sorted({o.setting for o in new})),
            files.program(),
        )
        return
    for o in new:
        ui.warn(overlap_text(o), overlap_hint(o))


_said_corrections: set[str] = set()


def say_corrections(cfg: Config) -> None:
    """Say, once in each process, what to correct in the settings that stops nothing."""
    shown = ui.watched(sys.stderr)
    for text in settings.corrections(cfg, quote=shown):
        if text not in _said_corrections:
            _said_corrections.add(text)
            if shown:
                ui.warn(text)
            else:
                logging.getLogger(__name__).warning("%s", text)


def say_one_day(cfg: Config, chosen: bool = False) -> None:
    """Say, once ever and only at a terminal, that runs start on a single day a week. The setting is never changed.

    Setup used to save "Monday to Friday" as ["Mon"], which reads the same as a choice of Mondays. `chosen`: setup has
    just asked, so there is nothing to say then or later.
    """
    days = cfg.get("run_days")
    if not (isinstance(days, list) and len(days) == 1 and days[0] in settings.DAYS):
        return
    if not (chosen or ui.watched(sys.stderr)):
        return
    from . import schedule  # here: schedule imports this module

    with contextlib.suppress(OSError, ValueError):  # where it cannot be noted that this was said, it is not said
        if load_state("notices.json", {}).get("one_run_day"):
            return
        save_state("notices.json", {"one_run_day": True})
        if not chosen:
            restart = "docker compose restart rolecrawl" if schedule.in_image() else f"{files.program()} schedule"
            ui.warn(
                f"Runs start on {days[0]} only",
                'if you chose that, there is nothing to do, and this is said once. Setup used to read "Monday to Friday" '
                'as its first day alone: if that was your answer, set run_days = "weekdays" in config.toml, then run '
                + restart,
            )


def overlap_text(o: settings.Overlap) -> str:
    says = f'{o.setting} has "{o.entry}"'
    if o.how == "unset":
        return f"{says}, but employment_types is not set, so {o.kind} work is still left out"
    if o.how == "unlisted":
        return f"{says}, but employment_types leaves {o.kind} work out"
    return f"{says}, so {o.kind} work is still left out, though employment_types accepts it"


def overlap_hint(o: settings.Overlap) -> str:
    """What to do about it: init is named only when it will ask."""
    return {
        "remove": f"take it out of config.toml, or run {files.program()} init, which offers to",
        "edit": f"change it in config.toml: it is in {o.setting}, and may say more than that",
        "unlisted": f"add {o.kind} to employment_types in config.toml, or change those words",
        "unset": f"run {files.program()} init, which asks for it",
    }[o.how]


def read_evidence(path: Path) -> str:
    """The text of your evidence file, or a stop that says how to make one."""
    if not path.is_file():
        raise SystemExit(
            f"evidence_file in config.toml names {ui.short(path)}, and there's no file there. {files.program()} init creates one to fill in."
        )
    return files.own_text(path)


class LogFormatter(logging.Formatter):
    """Says in a line that the disk is full. A traceback would hide the one thing to do, and is no sign of a bug."""

    def formatException(self, ei: Any) -> str:  # noqa: N802 - the name logging calls it by
        return "The disk is full." if disk_full(ei[1]) else super().formatException(ei)


class TerminalFormatter(LogFormatter):
    """Log lines for a person at a terminal: no time or level label, as clig.dev asks ("Don't treat
    stderr like a log file"), and warnings and errors marked as ui.py marks them, ! and ✗."""

    MARKS: ClassVar[dict[int, tuple[str, str, str]]] = {
        logging.WARNING: ("!", "!", ui.YELLOW),
        logging.ERROR: ("✗", "x", ui.RED),
        logging.CRITICAL: ("✗", "x", ui.RED),
    }

    def format(self, record: logging.LogRecord) -> str:
        text = record.getMessage()
        if mark := self.MARKS.get(record.levelno):
            fancy, plain, colour = mark
            symbol = ui.paint(ui.symbol(fancy, plain, sys.stderr), colour, ui.BOLD, stream=sys.stderr)
            text = f"{symbol} {text}"
        if record.exc_info:
            text += "\n" + self.formatException(record.exc_info)
        return text


# Each line in full, with the date, level and module: in a log file, and on stderr off a terminal.
LOG_FORMAT = LogFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S")


class LogFile(logging.FileHandler):
    """A log that says nothing of a full disk: Python's own would print a traceback for each line, over the message."""

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802 - the name logging calls it by
        if not disk_full(sys.exc_info()[1]):
            super().handleError(record)


def setup_logging(log: Path | None = None) -> None:
    """Log to stderr, and append to `log` when given: `run` keeps LOGS/pipeline.log and `watch` LOGS/watch.log.

    On stderr in a terminal, short and in colour, with no time or level label; elsewhere in full
    (LOG_FORMAT), as is the file. Under --quiet, stderr shows only warnings and errors, while the file
    keeps every line. The file is left out when stderr already goes to it, as under the systemd unit,
    the cron line and a run the watcher starts, so no line is written twice.
    """
    if logging.root.handlers:  # set up already, when basicConfig would do nothing: open no file for it
        return
    handler = logging.StreamHandler()
    handler.setFormatter(TerminalFormatter() if ui.styled(sys.stderr) else LOG_FORMAT)
    to_log = log is not None and same_file(sys.stderr, log)  # stderr is the log file: keep every line in it
    if ui.quiet() and not to_log:  # -q hides what only says how things are going (clig.dev, Output)
        handler.setLevel(logging.WARNING)
    handlers: list[logging.Handler] = [handler]
    if log is not None and not to_log:
        files.make_dir(log.parent)
        to_file = LogFile(log, encoding="utf-8")
        to_file.setFormatter(LOG_FORMAT)
        handlers.append(to_file)
    logging.basicConfig(level=logging.INFO, handlers=handlers)


def same_file(stream: IO[str] | None, path: Path) -> bool:
    """Whether `stream` writes to the file at `path`. Not when either is missing, or the stream has no file."""
    if stream is None:
        return False
    try:
        return os.path.samestat(os.fstat(stream.fileno()), path.stat())
    except (AttributeError, OSError, ValueError):  # no fileno, a stream with no file or a closed one, no file yet
        return False


def is_web(url: str) -> bool:
    """Whether a URL is http or https, the only schemes the pipeline fetches."""
    return url.lower().startswith(("https://", "http://"))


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


# Every read of another site connects only to public addresses, over http or https (decision 0008).
# Addresses reach a fetch from adverts, careers pages, feeds and redirects, and rolecrawl runs on your home
# network, so one of them could otherwise point a fetch at a router or a server there (OWASP SSRF cheat sheet).
_log = logging.getLogger(__name__)
MAX_BODY = 50 * 1024 * 1024  # bytes: well above a whole board with every advert's text; past it, no answer
MAX_REDIRECTS = 5
ANSWER_SECONDS = 120  # for one whole answer: MAX_BODY needs 3.5 Mbit/s, and a board of 5 MB a tenth of that
READ_CHUNK = 64 * 1024  # bytes read at a time, so a body is cut off within one chunk of MAX_BODY
# Named because Python judges them differently from version to version: NAT64 and 6to4 reach IPv4 hosts,
# a private one included, through a gateway (OWASP's SSRF cheat sheet lists NAT64).
TRANSLATED = tuple(ipaddress.ip_network(n) for n in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16"))


class NotPublicError(OSError):
    """A host that resolves to an address on a private, local or special-purpose network: never connected to."""

    def __init__(self, host: str) -> None:
        super().__init__(f"{host} resolves to an address that is not public")
        self.host = host


class UnreachedError(OSError):
    """A host that no connection was made to: this computer is offline, or nothing answers under that name."""

    def __init__(self, host: str) -> None:
        super().__init__(f"{host} could not be reached")
        self.host = host


_connected: set[str] = set()  # each host that connect_public made a connection to


def is_public(address: str) -> bool:
    """Whether an IP address is globally reachable, judged in its IPv4 form when it is an IPv4-mapped IPv6 one.

    Every class `ipaddress` knows is checked, not only `is_global`, because Python 3.12 to 3.15 count some
    multicast, reserved and NAT64 addresses as global.
    """
    try:
        ip: ipaddress.IPv4Address | ipaddress.IPv6Address = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip.is_site_local or any(ip in net for net in TRANSLATED):
            return False
    special = ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
    return ip.is_global and not (special or ip.is_reserved or ip.is_unspecified)


def connect_public(
    address: tuple[str, int], timeout: object = None, source_address: tuple[str, int] | None = None
) -> socket.socket:
    """A socket connected to the host, refused unless every address it resolves to is public.

    The host is looked up once, and the socket connects to an address from that same answer. So a name that
    answers differently the second time, or a redirect, cannot reach a private address. It replaces
    `socket.create_connection` in the guarded connections below, which would look the host up again. UnreachedError
    is for these two steps alone: a site that resets or stalls what follows, such as the TLS handshake, was reached.
    """
    host, port = address
    try:
        answers = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
    except OSError as e:
        raise UnreachedError(host) from e
    if not all(is_public(str(sockaddr[0])) for *_, sockaddr in answers):
        _log.warning("Refused to connect to %s: it resolves to an address that is not public", host)
        raise NotPublicError(host)
    last: OSError = OSError(f"{host} resolves to no address")
    for family, kind, proto, _, sockaddr in answers:
        sock = socket.socket(family, kind, proto)
        try:
            if timeout is None or isinstance(timeout, int | float):
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(sockaddr)
        except OSError as e:
            sock.close()
            last = e
            continue
        _connected.add(host.lower())
        return sock
    raise UnreachedError(host) from last


def got_through(url: str) -> bool:
    """Whether this process ever made a connection to the site of an address, whatever the site then answered."""
    return (urllib.parse.urlsplit(url).hostname or "") in _connected


class GuardedHTTPConnection(http.client.HTTPConnection):
    """An HTTP connection that opens its socket through `connect_public`."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # CPython opens the socket through this private name; GuardedConnections in tests/test_web.py pins it.
        self._create_connection = connect_public


class GuardedHTTPSConnection(http.client.HTTPSConnection):
    """An HTTPS connection that opens its socket through `connect_public`, then checks the certificate as usual.

    `HTTPSConnection.connect` wraps the socket with `server_hostname` set to the host name, so the
    certificate is still checked against the name, not the address connected to.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._create_connection = connect_public


class _GuardedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(GuardedHTTPConnection, req)


class _GuardedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self) -> None:
        # The same as urllib's default: the certificate is required and must match the host name.
        self.tls = ssl.create_default_context()
        self.tls.set_alpn_protocols(["http/1.1"])
        super().__init__(context=self.tls)

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(GuardedHTTPSConnection, req, context=self.tls)


class RobotsRefusedError(Exception):
    """A redirect to an address its site's robots.txt does not let rolecrawl read, or not for now: `why` says which."""

    def __init__(self, host: str, why: Refusal) -> None:
        super().__init__(host)
        self.why = why


class UncheckedRequest(urllib.request.Request):  # noqa: S310 - fetch and _robots_for check the scheme
    """A request whose redirects are followed without asking robots.txt: for a robots.txt itself, whose redirects
    RFC 9309 (2.3.1.2) says to follow, and for a public API read under its operator's terms."""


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
        if not is_web(newurl):
            _log.warning("Refused a redirect from %s to an address that is not http or https", req.host)
            raise urllib.error.HTTPError(
                req.full_url, code, "redirect to a scheme other than http or https", headers, fp
            )
        if never_read(newurl):  # a short link or a closed advert can lead to a site whose terms ban bots
            _log.warning("Refused a redirect from %s to a site rolecrawl never reads", req.host)
            raise urllib.error.HTTPError(req.full_url, code, "redirect to a site rolecrawl never reads", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            fp.close()  # urllib would read a redirect's whole body, of any size, only to drop it
            if isinstance(req, UncheckedRequest):
                return UncheckedRequest(new.full_url, headers=dict(new.header_items()))
            if private_site(new.full_url):  # refused as a connection to it is, not as robots.txt's answer
                raise urllib.error.URLError(NotPublicError(new.host))
            if not allowed(new.full_url):
                if (why := _why_not_allowed(new.full_url)) == Refusal.UNREACHED:  # nobody there to have a robots.txt
                    _log.warning("A redirect from %s leads to %s, which could not be reached", req.host, new.host)
                    raise urllib.error.URLError(UnreachedError(new.host))
                _log.warning(
                    "Refused a redirect from %s to %s: its robots.txt does not allow it, or could not be read",
                    req.host,
                    new.host,
                )
                raise RobotsRefusedError(new.host, why)
            if not wait_turn(new.full_url):
                raise RobotsRefusedError(new.host, Refusal.BUSY)
        return new


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Follows no redirect: urllib then raises it as an HTTPError with the redirect's status."""

    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
        return None


def _guarded_opener(redirects: urllib.request.HTTPRedirectHandler) -> urllib.request.OpenerDirector:
    """An opener built by hand, not by `build_opener`: no proxy from the environment, no FTP, files or data URLs."""
    opener = urllib.request.OpenerDirector()
    for handler in (
        urllib.request.UnknownHandler(),
        _GuardedHTTPHandler(),
        _GuardedHTTPSHandler(),
        urllib.request.HTTPDefaultErrorHandler(),
        redirects,
        urllib.request.HTTPErrorProcessor(),
    ):
        opener.add_handler(handler)
    return opener


OPENER = _guarded_opener(_WebRedirects())
NO_REDIRECT_OPENER = _guarded_opener(_NoRedirects())  # for direct.status, where a redirect means "no such company"


def in_time(r: http.client.HTTPResponse, url: str) -> Iterator[bytes]:
    """A response's body as it arrives, or TimeoutError once it has taken ANSWER_SECONDS.

    `read1` hands over what has arrived. `read` waits for a whole piece, so a site that sends a byte a second
    would keep the clock from ever being looked at.
    """
    end = time.monotonic() + ANSWER_SECONDS
    while piece := r.read1(READ_CHUNK):
        yield piece
        if time.monotonic() > end:
            host = urllib.parse.urlsplit(url).hostname
            _log.warning("Stopped reading %s: its answer took over %d seconds", host, ANSWER_SECONDS)
            raise TimeoutError


def read_capped(r: http.client.HTTPResponse, url: str) -> bytes | None:
    """A response's body, read a piece at a time, or None once it passes MAX_BODY, so it never fills the memory."""
    pieces: list[bytes] = []
    size = 0
    for piece in in_time(r, url):
        size += len(piece)
        if size > MAX_BODY:
            _log.warning(
                "Stopped reading %s: its answer is over %d MB", urllib.parse.urlsplit(url).hostname, MAX_BODY >> 20
            )
            return None
        pieces.append(piece)
    return b"".join(pieces)


_HOSTS = files.reference("hosts", "default_gap", "max_gap", "gaps", "feeds")
# Your own copy of hosts.toml can be older than an entry here, so the shipped ones are always read too.
_SHIPPED_HOSTS = files.read_toml(files.SHIPPED / "data/hosts.toml")
_SHIPPED_APIS = _SHIPPED_HOSTS["documented_apis"]
_pace_lock = threading.Lock()
_next_slot: dict[str, float] = {}  # by site (site_of), so all the addresses of one site share its turns
_slowed: set[str] = set()  # the sites that second_try lets a run ask once more, at SLOWER times their gap
_all_slowed = False  # during second_try, every site
_closes = math.inf  # during second_try, when it ends, by time.monotonic
_out_of_time = False  # whether an address had no turn left before then
SLOWER = 4
_least_gap = 0.0  # seconds: what unhurried() sets for the whole process
# What each host answered to "too many requests" (429) or "unavailable" (503), under _pace_lock, by time.monotonic.
LONGEST_WAIT = 60  # seconds: a site that asks for more is left alone instead
LEFT_FOR = 3600  # seconds the watcher leaves such a site; a run leaves it until its end
_paused: dict[str, float] = {}  # until when no thread asks it, after its first refusal
_left: dict[str, float] = {}  # since when it is left alone, after its second. Also a place (place_of) as a whole
_refused_in_a_row: dict[str, int] = {}  # by place, the addresses left alone since one there last answered
REFUSED_IN_A_ROW = 3  # this many and the place is left alone, so no more of its addresses are asked in vain
_not_before: dict[str, float] = {}  # the earliest time to ask such a site again
ASK_AGAIN_AFTER = 300  # seconds a run leaves a site that named no time, before it asks once more
LONGEST_REST = 900  # seconds: a site that asks for more is not asked again in the same run
_my_slots = threading.local()  # this thread's last turn on each host, to tell a second refusal from the same burst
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
    body = b""
    for piece in in_time(r, origin):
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


# _fetch_robots' status for a site on a private or local network, and for one that no connection was made to
PRIVATE, UNREACHED = -1, -2


def requests_sent() -> int:
    """How many requests this thread has sent. The same number after a fetch says that nothing was asked."""
    return int(getattr(_last_fetch, "sent", 0))


def _count_request() -> None:
    _last_fetch.sent = requests_sent() + 1


def _fetch_robots(origin: str) -> tuple[str, int]:
    """A site's robots.txt and the status it came with: 0 when it gave no answer, or PRIVATE or UNREACHED."""
    parts = urllib.parse.urlsplit(origin)
    host = parts.netloc.lower()
    with _pace_lock:
        if _is_left(host):
            return "", 429
        _my_slots.__dict__[host] = time.monotonic()
    if site_of(host) != host and not _take_turn(host, _gap(host)):  # one of many addresses, each with a robots.txt
        return "", 429
    req = UncheckedRequest(f"{origin}/robots.txt", headers={"User-Agent": user_agent()})
    _count_request()
    try:
        with OPENER.open(req, timeout=10) as r:
            return _robots_text(r, origin), r.status
    except urllib.error.HTTPError as e:
        if note_refusal(req.full_url, e):
            _robots_until[origin] = time.time() + (retry_after(e) or 0.0)
        return "", e.code
    except urllib.error.URLError as e:
        # The site itself, not one its robots.txt redirects to: that site answered, with no robots.txt to read.
        if isinstance(e.reason, NotPublicError | UnreachedError) and e.reason.host.lower() == parts.hostname:
            return "", PRIVATE if isinstance(e.reason, NotPublicError) else UNREACHED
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
            _robots[origin] = _rules(origin, found)
            return _robots[origin]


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
        return before | {"fetched": asked - ROBOTS_DAYS * 86400 + 3600}
    return found


def _robots_on_disk() -> dict[str, Any]:
    """robots.json, read again only when it has changed: it holds thousands of sites once companies were looked for."""
    global _robots_file  # noqa: PLW0603 - one copy for the process
    path = STATE / "robots.json"
    with _robots_file_lock:
        try:
            now = (path, path.stat().st_mtime_ns)
        except OSError:
            return {}
        if _robots_file[0] != now:
            _robots_file = (now, load_state("robots.json", {}))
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
    return rules, min(rules.delay, float(_HOSTS["max_gap"]))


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
        update_state(
            "robots.json",
            lambda now: {o: r for o, r in (now | new).items() if r.get("fetched", 0) > oldest or o in new},
            {},
        )
    except (StateBusyError, OSError) as e:  # only a cache: the answers are used now, and fetched again next run
        _log.warning("robots.txt for %s was not cached: %s", ", ".join(sorted(new)[:3]), e)
    with _robots_lock:
        for origin, found in new.items():
            if _robots_unsaved.get(origin) is found:
                del _robots_unsaved[origin]


atexit.register(save_robots)


def forget_closed_sites() -> None:
    """Let a process that runs for weeks ask a site again: one out of reach, or left alone LEFT_FOR ago.

    A run leaves such a site until its end. The watcher calls this before each advert it adds.
    """
    with _pace_lock:
        long_ago = time.monotonic() - LEFT_FOR
        for host in [h for h, until in _paused.items() if until <= long_ago]:
            del _paused[host]
        for host in [h for h, since in _left.items() if since <= long_ago]:
            _ask_anew(host)
        _refused_in_a_row.clear()
    _forget_closed_robots()


def _ask_anew(host: str) -> None:
    """Let a site that was left alone be asked again. Called with _pace_lock held."""
    for kept in (_left, _paused, _not_before):
        kept.pop(host, None)


def _forget_closed_robots() -> None:
    """Let the robots.txt of every site that was out of reach be asked for again."""
    with _robots_lock:
        for origin in [o for o, (rules, _) in _robots.items() if isinstance(rules, _ClosedSite)]:
            del _robots[origin]


def refused_by() -> set[str]:
    """The hosts that turned this thread away since it last asked, such as one that a redirect led to."""
    hosts: set[str] = getattr(_last_fetch, "refused_by", set())
    _last_fetch.refused_by = set()
    return hosts


def had_no_turn() -> bool:
    """Whether this thread went without a turn since it last asked, as the second try was about to end."""
    missed = bool(getattr(_last_fetch, "no_turn", False))
    _last_fetch.no_turn = False
    return missed


def _note_refused_by(host: str) -> None:
    _last_fetch.refused_by = {*getattr(_last_fetch, "refused_by", ()), host}


def rest_left(hosts: Iterable[str]) -> float:
    """The seconds until these hosts may be asked once more (second_try): 0 with none to wait for.

    Any other site that was left alone is not waited for, and nor is one that asks for over LONGEST_REST.
    """
    with _pace_lock:
        now = time.monotonic()
        waits = [_not_before.get(host, now) - now for h in hosts for host in (h, place_of(h)) if host in _left]
    return max((w for w in waits if 0 < w <= LONGEST_REST), default=0.0)


@contextlib.contextmanager
def second_try(seconds: float) -> Iterator[float]:
    """Let a run ask the sites it left alone once more, now that they had their rest. Gives when it ends.

    Every request inside keeps SLOWER times the usual gap, and a site that was left alone keeps it from then on. One
    that asked for a time still to come stays left alone. After `seconds`, no request has a turn.
    """
    global _all_slowed, _closes, _out_of_time
    with _pace_lock:
        now = time.monotonic()
        for host in [h for h in _left if _not_before.get(h, now) <= now]:
            _ask_anew(host)
            _slowed.add(site_of(host))
        _refused_in_a_row.clear()
        _all_slowed, _closes, _out_of_time = True, now + seconds, False
    _forget_closed_robots()
    try:
        yield _closes
    finally:
        with _pace_lock:
            _all_slowed, _closes = False, math.inf
        if _out_of_time:  # a robots.txt that had no turn is not one the site could not give
            _forget_closed_robots()


def discover_gap() -> float:
    """The least seconds between two requests to one site while looking for new companies (data/hosts.toml)."""
    return float(_HOSTS.get("discover_gap", _SHIPPED_HOSTS["discover_gap"]))


def feed_hours() -> float:
    """The least hours between two readings of the job feeds (data/hosts.toml)."""
    return float(_HOSTS["feeds"].get("min_hours", _SHIPPED_HOSTS["feeds"]["min_hours"]))


def unhurried(gap: float) -> None:
    """Leave at least `gap` seconds between this process's requests to any one site, whatever hosts.toml says."""
    global _least_gap  # noqa: PLW0603 - one pace for the process, set once as it starts
    _least_gap = gap


def documented_api(url: str) -> bool:
    """Whether an address is a public API, read under the terms its operator publishes (data/hosts.toml)."""
    parts = urllib.parse.urlsplit(url)
    apis = [*_SHIPPED_APIS, *_HOSTS.get("documented_apis", [])]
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


def site_of(host: str) -> str:
    """The site behind an address: recruitee.com for acme.recruitee.com, else the address itself.

    Some job sites give each company an address of its own (`one_site` in data/hosts.toml). To the site, requests to a
    thousand of them are a thousand requests, so they share its pace.
    """
    names = [*_SHIPPED_HOSTS["one_site"], *_HOSTS.get("one_site", [])]
    return next((name for name in names if host.endswith(f".{name}")), host)


def place_of(host: str) -> str:
    """The part of a site that refuses as one: recruitee.com for acme.recruitee.com, else the address itself.

    Workday has a place for each of its data centres, such as wd5.myworkdayjobs.com: one can refuse while others answer.
    """
    return host.split(".", 1)[1] if site_of(host) != host else host


def _is_left(host: str) -> bool:
    """Whether an address is left alone, by itself or with its whole place. Called with _pace_lock held."""
    return host in _left or place_of(host) in _left


def _gap(host: str, delay: float = 0.0) -> float:
    """The least seconds between two requests to the site of an address, whose robots.txt asks for `delay`."""
    site, gaps = site_of(host), _SHIPPED_HOSTS["gaps"] | _HOSTS["gaps"]
    gap = max(float(gaps.get(host, gaps.get(site, _HOSTS["default_gap"]))), delay, _least_gap)
    return gap * SLOWER if _all_slowed or site in _slowed else gap


def _take_turn(host: str, gap: float) -> bool:
    """Wait for the next turn on the site of `host`. False when that address is left alone (see `note_refusal`).

    False too when the turn would come after the end of a second try.
    """
    global _out_of_time  # noqa: PLW0603 - it says something of the whole second try
    site = site_of(host)
    while True:
        with _pace_lock:
            if _is_left(host):
                return False
            now = time.monotonic()
            pause = _paused.get(host, now) - now
            slot = max(now, _next_slot.get(site, now))
            if max(slot, now + pause) >= _closes:
                _last_fetch.no_turn = _out_of_time = True
                return False
            if pause <= 0:
                _next_slot[site] = slot + gap
        if pause > 0:  # its own wait, so it takes no turn from the site's other addresses
            time.sleep(pause)
            continue
        if slot > now:
            time.sleep(slot - now)
        with _pace_lock:
            if _is_left(host):
                return False
            if slot >= _paused.get(host, slot):  # else the site asked for time meanwhile: take a later turn
                _my_slots.__dict__[host] = slot
                return True


def wait_turn(url: str) -> bool:
    """Leave at least the site's gap between requests to it, however many threads are fetching.

    A site that asked for time gets it from every thread. False when the site is left alone (see `note_refusal`).
    """
    parts = urllib.parse.urlsplit(url)
    host = parts.netloc.lower()
    _, delay = _robots_for(f"{parts.scheme}://{parts.netloc}")
    return _take_turn(host, _gap(host, delay))


def retry_after(e: urllib.error.HTTPError) -> float | None:
    """The seconds a site asks to be left for, given as a number or a date (RFC 9110, 10.2.3), or None."""
    value = (e.headers.get("Retry-After") or "").strip()
    if value.isascii() and value.isdigit():
        return float(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (ValueError, OverflowError):  # no date at all, or one no calendar holds
        return None
    when = when if when.tzinfo else when.replace(tzinfo=UTC)
    return max(0.0, math.ceil((when - datetime.now(UTC)).total_seconds()))


def note_refusal(url: str, e: urllib.error.HTTPError) -> bool:
    """Note a site's "too many requests" or "unavailable" for every thread; whether to ask it once more.

    The first time, every thread waits as long as it asks. It is left alone after a second refusal, when it asks for
    more than LONGEST_WAIT, or when it says "too many requests" and names no time. A run asks it once more, later
    (`second_try`). A 503 that names no time is one failed request, as any other error is: a hiccup must not cost a
    whole job board. After REFUSED_IN_A_ROW addresses of one place, the place is left alone as they are.
    """
    if e.code not in (429, 503):
        return False
    wait = retry_after(e)
    if wait is None and e.code == 503:
        return False
    host = urllib.parse.urlsplit(e.url or url).netloc.lower()  # where a redirect led, when it was that site
    _note_refused_by(host)
    with _pace_lock:
        if _is_left(host):
            return False
        paused = _paused.get(host)
        again = paused is not None and _my_slots.__dict__.get(host, paused) >= paused
        if wait is not None and wait <= LONGEST_WAIT and not again:
            _paused[host] = max(paused or 0.0, time.monotonic() + wait)
            if site_of(host) == host:  # else its other addresses did not ask for time, and go on
                _next_slot[host] = max(_next_slot.get(host, 0.0), _paused[host])
            return True
        left, place = [host], place_of(host)
        if place != host:
            _refused_in_a_row[place] = _refused_in_a_row.get(place, 0) + 1
            left += [place] if _refused_in_a_row[place] >= REFUSED_IN_A_ROW else []
        for name in left:
            _left[name] = time.monotonic()
            _not_before[name] = _left[name] + max(ASK_AGAIN_AFTER, wait or 0.0)
    for name in left:
        _log.warning("%s asked for fewer requests, so it is left alone for now", name)
    return False


def _note_answer(url: str) -> None:
    """Note that an address gave a page, so its place does not refuse everyone."""
    with _pace_lock:
        _refused_in_a_row.pop(place_of(urllib.parse.urlsplit(url).netloc.lower()), None)


class Refusal(StrEnum):
    """Why a fetch gave no body: what `fetch` reports beside it."""

    NONE = ""  # it answered
    NOT_WEB = "not http or https"
    ROBOTS = "robots.txt says no"  # to the address, or to one it redirects to
    NO_RULES = "its robots.txt could not be read"  # so the site is closed for now
    TOO_LONG = "too long to check"  # against the site's robots.txt (robots.LONGEST_ADDRESS)
    NOT_PUBLIC = "not a public address"
    UNREACHED = "not reached"  # no connection to the site, or to one it redirects to (UnreachedError)
    BUSY = "asked for fewer requests"  # so it is left alone for now (note_refusal)
    GONE = "not there"  # 404 or 410: a job board that was closed or renamed
    NO_ANSWER = "no answer"  # an error status, no answer in time, a refused redirect or a body over MAX_BODY
    ODD = "an answer rolecrawl cannot read"  # such as a maintenance page in place of a list of jobs


# The reasons that can be over an hour later, or tomorrow. The others are the site's answer.
FOR_NOW = frozenset({Refusal.NO_RULES, Refusal.UNREACHED, Refusal.BUSY, Refusal.NO_ANSWER, Refusal.ODD})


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
        with _pace_lock:
            return Refusal.BUSY if _is_left(parts.netloc.lower()) else Refusal.NO_RULES
    return Refusal.TOO_LONG if rules and rules.too_long(url) else Refusal.ROBOTS


def _why_error(status: int, wait: float | None) -> Refusal:
    """The reason in an error status, whose answer asked to be left for `wait` seconds."""
    if status in (404, 410):
        return Refusal.GONE
    return Refusal.BUSY if status == 429 or wait is not None else Refusal.NO_ANSWER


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
    if not is_web(url):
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
                body = read_capped(r, url)
                if body is None:
                    return Fetched(None, Refusal.NO_ANSWER)
                _note_answer(r.geturl())  # where a redirect led, as a refusal is noted there
                return Fetched(body.decode("utf-8", "replace"), url=r.geturl())
        except RobotsRefusedError as e:
            _note_refused_by(str(e).lower())
            return Fetched(None, e.why)
        except urllib.error.HTTPError as e:
            if polite and note_refusal(url, e) and attempt == 1 and wait_turn(url):
                continue
            wait = retry_after(e) if e.code in (429, 503) else None
            if not polite and attempt == 1 and wait is not None and wait <= LONGEST_WAIT:
                time.sleep(wait)
                continue
            return Fetched(None, _why_error(e.code, wait))
        except urllib.error.URLError as e:  # urllib wraps the socket's error, NotPublicError included
            why = Refusal.UNREACHED if isinstance(e.reason, UnreachedError) else Refusal.NO_ANSWER
            return Fetched(None, Refusal.NOT_PUBLIC if isinstance(e.reason, NotPublicError) else why)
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


DISK_FULL = names.Reason(
    "The disk is full, so this stopped. Free some space, then run it again.",
    "The disk is full. Free some space, and the next run catches up.",
)


def disk_full(e: BaseException | None) -> bool:
    """Whether an error is the system refusing a write for want of room: a full disk, or your quota on it."""
    return isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT)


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


def saved(name: str) -> Path:
    """Where a saved file lives: DATA, STATE or CACHE, as SAVED_IN says."""
    return SAVED_IN.get(name, STATE) / name


class DamagedError(ValueError):
    """A saved file that cannot be read: which it is, and what to do. `summary` names no folder of yours, for an alert."""

    def __init__(self, path: Path) -> None:
        lost = LOST_WITHOUT.get(path.name, "rolecrawl makes a new one")
        super().__init__(
            f"{ui.short(path)} is damaged and cannot be read, so this stopped. Put back a copy of it if you have one. "
            f"If not, delete it: {lost}."
        )
        self.summary = f"{path.name} is damaged and cannot be read. Status.md says what to do."


# What a saved file's loss means, for the ones where that costs something.
LOST_WITHOUT = {
    "seen.json": "the next run then has the AI rate adverts again that it has rated before",
    "fingerprints.json": "adverts that were edited since they were rated are then noticed from the next run on",
    "usage.json": "today's calls and this month's cost are then counted from 0",
    "companies.json": "the job boards that your runs found are then looked for again",
}


def load_state(name: str, default: Any) -> Any:
    """Read a saved file, or return `default` if it doesn't exist yet. One that is damaged stops it (DamagedError)."""
    p = saved(name)
    if not p.exists():
        return default
    try:
        found = json.loads(files.read_text(p))  # companies.json can be edited by hand
    except (ValueError, RecursionError) as e:
        raise DamagedError(p) from e
    emptied = default is not None and not isinstance(found, type(default))  # such as null, from another tool
    if emptied and name in LOST_WITHOUT:
        raise DamagedError(p)
    return found


def save_state(name: str, value: Any, private: bool = False) -> None:
    """Write a saved file through a temporary file and a rename, so a crash of rolecrawl can't corrupt it.

    A file that a run, the watcher and an add all change (SHARED_STATE) goes through update_state instead.
    `private`: only you can read it.
    """
    files.write_whole(saved(name), json.dumps(value, ensure_ascii=False, indent=1), private)


def read_reviews(path: Path) -> list[Job]:
    """The verdicts in one day's reviews file, or none when there is no file yet.

    A damaged file is renamed to end in .damaged, with a warning, so that it stops nothing and its text is kept.
    """
    try:
        verdicts = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except ValueError:
        verdicts = None
    if isinstance(verdicts, list) and all(isinstance(j, dict) for j in verdicts):
        return verdicts
    aside, n = path.with_name(f"{path.name}.damaged"), 1
    while aside.exists():
        n += 1
        aside = path.with_name(f"{path.name}.damaged-{n}")
    files.replace(path, aside)
    _log.warning("%s is damaged, so its verdicts are left out. It is kept as %s", path, aside.name)
    return []


# One lock for the files more than one process reads, changes and writes: a run, the watcher (and the run
# it starts), and an add (docs/development/decisions/0008-add-an-advert-by-hand.md). It is held
# only while those files are read and written, never while waiting for the network or Claude.
LOCK_FILE = "state.lock"  # in STATE; never deleted, or two processes could lock two different files
LOCK_WAIT = 60  # seconds a second process waits; what the lock guards takes milliseconds
LOCK_POLL = 0.2
# The state files saved only through update_state. A test fails if save_state names one of them anywhere else.
SHARED_STATE = frozenset(
    {
        "seen.json",
        "fingerprints.json",
        "companies.json",
        "usage.json",
        "market_pay.json",
        "robots.json",
        "bin.json",
        "cards.json",
    }
)


class StateBusyError(Exception):
    """Another process held the state lock for LOCK_WAIT seconds, so this piece of work stopped."""


def _os_lock(system: str = os.name) -> tuple[Callable[[int], None], Callable[[int], None]]:
    """How this system takes and releases a lock on an open file without waiting: msvcrt on Windows, fcntl elsewhere.

    Only that system's module is imported, so this loads on both. Either releases the lock when the
    process ends, however it ends. Taking it raises OSError while another process holds it.
    """
    import importlib  # here: only the module for this system exists

    if system == "nt":
        msvcrt = importlib.import_module("msvcrt")

        def take(fd: int) -> None:
            os.lseek(fd, 0, os.SEEK_SET)  # msvcrt locks bytes from the current position: always byte 0
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

        def give_back(fd: int) -> None:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

        return take, give_back
    fcntl = importlib.import_module("fcntl")
    return (lambda fd: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)), (lambda fd: fcntl.flock(fd, fcntl.LOCK_UN))


_take_os_lock, _give_back_os_lock = _os_lock()
_BUSY = {errno.EACCES, errno.EAGAIN, errno.EDEADLK}  # what flock and msvcrt.locking raise when it is held
# Threads of one process take turns through the RLock. Only the thread holding it touches _holder, and only
# its outermost locked() opens and locks the file: a second lock on the same file from one process would
# wait on itself.
_state_lock = threading.RLock()
_holder: dict[str, int] = {"depth": 0, "fd": -1, "thread": 0}


def busy() -> StateBusyError:
    """The error for a lock held too long, saying what to do."""
    return StateBusyError(
        "Another part of rolecrawl, such as a run or the watcher, kept its shared files busy for "
        f"{LOCK_WAIT} seconds, so this step stopped. Nothing was half written. Try again in a minute."
    )


def _lock_file(deadline: float) -> int:
    """Open and lock STATE/state.lock, trying every LOCK_POLL seconds until `deadline`. Returns the open file."""
    files.make_dir(STATE)
    fd = os.open(STATE / LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o600)  # not inherited by a child process (PEP 446)
    while True:
        try:
            _take_os_lock(fd)
            return fd
        except OSError as e:
            if e.errno not in _BUSY:
                os.close(fd)
                raise
            if time.monotonic() >= deadline:
                os.close(fd)
                raise busy() from e
        time.sleep(LOCK_POLL)


@contextmanager
def locked(wait: float | None = None) -> Iterator[None]:
    """Hold the state lock: others wait up to `wait` seconds (LOCK_WAIT unless given), then get StateBusyError.

    Re-entrant: a thread already holding it can take it again, and the file stays locked until its
    outermost locked() ends. Never fetch or call Claude inside it.
    """
    wait = LOCK_WAIT if wait is None else wait
    deadline = time.monotonic() + wait
    if not _state_lock.acquire(timeout=wait):
        raise busy()
    try:
        if _holder["depth"] == 0:
            _holder["fd"], _holder["thread"] = _lock_file(deadline), threading.get_ident()
        _holder["depth"] += 1
        try:
            yield
        finally:
            _holder["depth"] -= 1
            if _holder["depth"] == 0:
                fd, _holder["fd"], _holder["thread"] = _holder["fd"], -1, 0
                try:
                    _give_back_os_lock(fd)
                finally:
                    os.close(fd)  # closing releases it too, should giving it back fail
    finally:
        _state_lock.release()


NOTE_LOCK_WAIT = 10.0  # seconds: many times what `init` needs to clean one note


@contextmanager
def note_lock() -> Iterator[None]:
    """Hold the state lock from reading a note to writing it, so `init` cleaning the notes loses nothing (headings.py).
    The same goes for watch.json, which the watcher and `init` both change.

    `init` holds it for one note at a time. A lock held for longer is something else, such as a hung run, and must
    not stop a card's status, a finished draft or its Log from being written. So the work goes on without it then.
    """
    with ExitStack() as held:
        with suppress(StateBusyError):
            held.enter_context(locked(NOTE_LOCK_WAIT))
        yield


# ---------- work that takes minutes ----------

# In STATE: one small file for each draft, and one for the watcher. Its lock says that the work is going on, and the
# system lets go of it however the program ends. What it holds, a 1 and the program's process number, says that the
# work began and has not ended. So a card in Drafting that another computer is working on, which leaves nothing here, is
# never taken for one left behind.
WORKING = "working"


def _work_file(name: str) -> Path:
    return STATE / WORKING / f"{hashlib.sha256(name.encode('utf-8', 'surrogateescape')).hexdigest()[:32]}.lock"


def start_work(name: str) -> int | None:
    """Say that this program is at work on `name`, until end_work. None when it, or another program, already is."""
    files.make_dir(STATE / WORKING)
    fd = os.open(_work_file(name), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        _take_os_lock(fd)
        os.ftruncate(fd, 0)  # work cut off left its number here, and it can be longer than this one
        os.write(fd, b"1%d" % os.getpid())
    except OSError as e:
        os.close(fd)
        if e.errno in _BUSY:
            return None
        raise
    return fd


def start_work_soon(name: str) -> int | None:
    """start_work, tried a second time after a moment, as `status` looks at a mark by taking its lock."""
    if (work := start_work(name)) is None:
        time.sleep(LOOK_AGAIN)
        work = start_work(name)
    return work


def end_work(fd: int, cut: bool = False) -> None:
    """Say that the work start_work gave `fd` for has ended, or with `cut` that it stopped partway (work_on)."""
    try:
        if not cut:
            os.ftruncate(fd, 0)
        _give_back_os_lock(fd)
    finally:
        os.close(fd)


def work_on(name: str) -> str:
    """ "going" while a program on this computer is at work on `name`, "cut" when one stopped partway, else ""."""
    try:
        fd = os.open(_work_file(name), os.O_RDWR)
    except FileNotFoundError:
        return ""
    try:
        _take_os_lock(fd)
        cut = os.fstat(fd).st_size > 0
        _give_back_os_lock(fd)
    except OSError as e:
        if e.errno in _BUSY:
            return "going"
        raise
    finally:
        os.close(fd)
    return "cut" if cut else ""


def work_began(name: str) -> datetime:
    """When the program that is, or last was, at work on `name` began. Raises OSError when none has been."""
    return datetime.fromtimestamp(_work_file(name).stat().st_mtime)


LOOK_AGAIN = 0.5  # seconds before the second try of start_work_soon
# Why a run stops for another one, which `status` tells from a stop that needs you
ALREADY_GOING, STILL_GOING = "A run is already going on this computer", "is still going, so no other run can start"
HUNG_AFTER = 150 * 60  # seconds: the same limit as watch.RUN_LIMIT and the systemd timer's


def long_run() -> tuple[float, str] | None:
    """When a run that is still going after HUNG_AFTER began, and the number of its process. Raises OSError."""
    path = _work_file("run")
    if not path.exists():
        return None
    began = path.stat().st_mtime
    if time.time() - began < HUNG_AFTER or work_on("run") != "going":
        return None
    with path.open("rb", buffering=0) as f:
        f.seek(1)  # Windows locks the first byte
        return began, f.read(20).decode("ascii", "replace")


def hung_run() -> tuple[str, bool]:
    """What to say of a run still going after HUNG_AFTER, or "", and whether it is said for the first time.

    A file beside its lock remembers which run was told of, as each later run is a program of its own.
    """
    try:
        if not (found := long_run()):
            return "", False
        began, number = found
        told, run = _work_file("run").with_suffix(".told"), f"{number} {began}"
        first = not told.exists() or told.read_text(encoding="utf-8") != run
        if first:
            files.write_whole(told, run)
    except OSError:
        return "", False
    start = datetime.fromtimestamp(began)
    why = names.Reason(
        f"A run started at {start:%Y-%m-%d %H:%M} {STILL_GOING}. "
        f"If it hangs, end process {number}, or restart the computer. The next run then starts as usual.",
        f"The run from {start:%H:%M} is still going, so no other can start. If it hangs, restart the computer.",
    )
    return why, first


def forget_work(name: str) -> None:
    """Take away the mark of work on `name` that was cut off, once nothing waits for it any more."""
    try:
        cut = _work_file(name).stat().st_size > 0
    except FileNotFoundError:
        return
    if cut and (fd := start_work(name)) is not None:  # None: the work is going on
        end_work(fd)


# ---------- writing a note ----------

# In STATE: the text of each note being written, and the text it replaces, for as long as the write takes (decision
# 0023). It is a role's private text, so only you can read it.
WRITING = "writing"
RETRY_AFTER = 60.0  # seconds before a note the disk refused is tried again: each try is a revision for a sync tool
_refused: dict[str, float] = {}  # saved texts that could not be dealt with, by file name, and when


@dataclass
class _Saved:
    """A note's saved text: where the note is, the text it had (None for a new note), and the text it is to have."""

    note: Path
    old: bytes | None
    new: bytes

    def kept(self) -> dict[str, str | None]:
        """The same, as JSON can hold it."""
        old = None if self.old is None else self.old.decode("utf-8", "surrogateescape")
        return {"note": str(self.note), "old": old, "new": self.new.decode("utf-8")}

    @classmethod
    def read(cls, path: Path) -> _Saved | None:
        """The saved text in `path`, or None when it is damaged."""
        try:
            return cls._of(json.loads(path.read_bytes()))
        except (ValueError, RecursionError):
            return None

    @classmethod
    def read_together(cls, path: Path) -> list[_Saved]:
        """The saved texts that write_together put in `path`, or none when it is damaged."""
        try:
            found = [cls._of(saved) for saved in json.loads(path.read_bytes())["together"]]
        except (ValueError, TypeError, KeyError, RecursionError):
            return []
        whole = [saved for saved in found if saved]
        return whole if len(whole) == len(found) else []

    @classmethod
    def _of(cls, saved: Any) -> _Saved | None:
        try:
            note, old, new = Path(saved["note"]), saved["old"], saved["new"].encode("utf-8")
            old = None if old is None else old.encode("utf-8", "surrogateescape")
        except (ValueError, TypeError, KeyError, AttributeError):
            return None
        return cls(note, old, new) if note.is_absolute() and "\0" not in str(note) else None

    def cut(self, now: bytes) -> bool:
        """Whether `now` is what a write that was cut off leaves: nothing, or the start of either text.

        However old it is: every word in it stands in the saved text, so finishing it loses none. NULs at the end are left out, as a file system can put them there when the power goes.
        """
        left = now.rstrip(b"\0")
        return now not in (self.old, self.new) and (self.new.startswith(left) or (self.old or b"").startswith(left))


def _saved_text(note: Path) -> Path:
    """Where the text of a note is saved while the note is written."""
    return STATE / WRITING / f"{hashlib.sha256(os.fsencode(note.absolute())).hexdigest()[:32]}.json"


TOGETHER = ".together.json"  # what the file with the texts of several notes ends in
ANY: Any = object()  # for `was`: whatever the note holds


def write_note(path: Path, text: str, was: bytes | None = ANY) -> None:
    """Write a note, or any other file in the vault, so that a write that fails or is cut off loses nothing (decision 0023).

    Writing in place empties the note first. So its text is saved in the state folder before the note is touched. A
    write that fails puts the old text back. One cut off by a stopped program is finished by finish_writes.

    `was` is what the note held when `text` was worked out from it. When it holds something else by now, nothing is
    written, and NoteChangedError says so.
    """
    new = text.encode("utf-8")  # text that UTF-8 cannot hold stops here, with nothing touched
    with note_lock():
        old = path.read_bytes() if path.exists() else None
        copy = _saved_text(path)
        if copy.exists() and (left := _Saved.read(copy)) and old not in (left.old, left.new):
            # The caller read a note that was cut off, so its text lacks what the saved one has.
            raise OSError(
                errno.EBUSY, "an earlier write of this note was cut off, and has to be finished first", str(path)
            )
        files.write_private(copy, json.dumps(_Saved(path.absolute(), old, new).kept()))
        # As late as can be: saving the copy takes milliseconds, and a save by you or a sync tool fits in them.
        if was is not ANY and (path.read_bytes() if path.exists() else None) != was:
            _forget(copy)
            raise NoteChangedError(path)
        try:
            files.write_text(path, text, flush=True)
        except BaseException as e:  # Ctrl+C too
            # Not found: the note's folder moved at that moment, so nothing was opened and nothing emptied.
            if isinstance(e, FileNotFoundError) or _undone(path, old):
                _forget(copy)
            else:
                _log.error("%s may be cut short: the disk refused its text back. rolecrawl will write it again", path)
            raise
        _forget(copy)


def write_together(notes: Sequence[tuple[Path, str, bytes | None]]) -> None:
    """Write several notes of a role so that all of them have their new text or none does, whatever stops it.

    Each is a note, its new text, and what it held when that was worked out: None for one to be made. When any holds
    something else by now, nothing is written, and NoteChangedError names it. As in write_note, the texts are saved
    first, here in one file. So a write that fails puts back the notes before it, and finish_writes writes the rest
    when the program was stopped. Hold locked() from reading the notes to the end of this.

    You can save one of them while the others are written. So each is compared once more just before its own write,
    and before it is put back: one that you saved keeps what you wrote, and the others go back as after a failed write.
    """
    all_of = [_Saved(path.absolute(), was, text.encode("utf-8")) for path, text, was in notes]
    copy = _saved_text(notes[0][0]).with_suffix(TOGETHER)
    files.write_private(copy, json.dumps({"together": [saved.kept() for saved in all_of]}))
    try:  # as late as can be, as in write_note
        if changed := [saved.note for saved in all_of if _held(saved.note) != saved.old]:
            raise NoteChangedError(changed[0])
    except OSError:
        _forget(copy)
        raise
    touched: list[_Saved] = []
    try:
        for saved in all_of:
            if _held(saved.note) != saved.old:
                raise NoteChangedError(saved.note)
            touched.append(saved)
            files.write_text(saved.note, saved.new.decode("utf-8"), flush=True)
    except BaseException:  # Ctrl+C too
        back = [_taken_back(saved) for saved in touched]
        if all(back):
            _forget(copy)
        else:
            _log.error(
                "%s may be cut short: the disk refused its text back. rolecrawl will write it again", notes[0][0]
            )
        raise
    _forget(copy)


def _taken_back(saved: _Saved) -> bool:
    """Leave a note as it was before write_together, unless you saved it since. Whether it needs nothing more."""
    try:
        now = _held(saved.note)
    except OSError:
        return False
    if now in (saved.old, saved.new) or (now is not None and saved.cut(now)):
        return _undone(saved.note, saved.old)
    _log.warning("%s was saved while rolecrawl wrote it, so it keeps what was saved", saved.note)
    return True


def _held(note: Path) -> bytes | None:
    return note.read_bytes() if note.exists() else None


class NoteChangedError(OSError):
    """Somebody saved the note between rolecrawl reading it and writing it, so it was left as it is."""

    def __init__(self, path: Path) -> None:
        super().__init__(errno.EBUSY, "another program keeps changing this note", str(path))


CHANGE_TRIES = 5  # each takes milliseconds, so more than one save in that time is no person typing


def change_note(path: Path, change: Callable[[str], str], make: bool = False) -> bool:
    """Read a note, apply `change` to its text, and write what comes back unless it is the same. Whether it was written.

    You or a sync tool can save the note while its new text is worked out. Then it is read and changed again, so what
    was typed is never written over. So `change` can be called more than once, and only computes. A note that is not
    there raises FileNotFoundError, or with `make` starts from "".
    """
    with note_lock():  # from reading the note to writing it, so no other change rolecrawl makes to it is lost
        for left in reversed(range(CHANGE_TRIES)):
            was = None if make and not path.exists() else path.read_bytes()
            old = "" if was is None else files.note_text(path)
            new = change(old)
            if was is not None and new == old:  # every write is a new revision for a sync tool
                return False
            try:
                write_note(path, new, was)
                return True
            except NoteChangedError:
                if not left:
                    raise
    return False


def _undone(path: Path, old: bytes | None) -> bool:
    """Leave a note as it was before a write that failed. Whether that worked."""
    if old is not None:
        return files.put_back(path, old)
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return False
    return True


def _forget(copy: Path) -> None:
    """Remove a saved text. One that cannot be removed is found again by finish_writes, and does no harm."""
    with suppress(OSError):
        copy.unlink(missing_ok=True)


def finish_writes() -> None:
    """Finish each note that a stopped program or a full disk left cut short, from its saved text (decision 0023).

    Every command calls this as it starts, and the watcher at each look. It writes only in the vault config.toml names
    now, and only over a note that is still cut short. A note that somebody changed since, or that has gone, is left
    alone: its text goes to the backups folder, and a warning and an alert name both. While the vault is away, by the
    rule of roles.board_is_there, every text waits: the mount point of a drive has none of its notes. It never raises:
    a saved text it cannot deal with is logged and left for later.
    """
    if not _saved_texts():
        return
    from . import roles  # here: it imports this module

    try:
        cfg = files.read_toml(config_path())  # not config(): settings with a mistake elsewhere still name the vault
        vault = Path(str(cfg.get("vault") or "")).expanduser()
        if not vault.is_absolute() or not vault.is_dir():  # such as a drive that is not connected: it may come back
            return
        roles.board_is_there(settings.board_in(cfg))
        with locked(NOTE_LOCK_WAIT):  # another program may be in the middle of a write
            told = [text for copy in _saved_texts() if (text := _finish_or_log(copy, vault))]
    except (OSError, RuntimeError, SystemExit, StateBusyError):  # no settings yet, or no lock: the next start tries
        return
    from . import notify  # here: notify imports this module

    for text in told:  # after the lock, as an alert can wait for the network
        _tell(ui.warn, logging.WARNING, text)
        notify.send(cfg, names.ALERT + names.NOTE_KEPT, names.short(text))


def _saved_texts() -> list[Path]:
    return sorted((STATE / WRITING).glob("*.json"))


def _tell(show: Callable[[str], object], level: int, text: str) -> None:
    """Say something in the log, or on screen for a command, which has not set its log up yet."""
    if logging.root.handlers or not ui.watched(sys.stderr):
        _log.log(level, "%s", text)
    else:
        show(text)


def _finish_or_log(copy: Path, vault: Path) -> str:
    """_finish, with a text it cannot deal with logged once and left for RETRY_AFTER seconds."""
    if time.monotonic() - _refused.get(copy.name, float("-inf")) < RETRY_AFTER:
        return ""
    try:
        told = (_finish_together if copy.name.endswith(TOGETHER) else _finish)(copy, vault)
    except Exception as e:  # noqa: BLE001 - one bad file must never stop a command
        if copy.name not in _refused:
            _tell(ui.warn, logging.WARNING, _waits(copy, e))
            _log.debug("why", exc_info=e)
        _refused[copy.name] = time.monotonic()
        return ""
    _refused.pop(copy.name, None)
    return told


def _waits(copy: Path, e: Exception) -> str:
    """One line for a note that cannot be finished yet, naming it, or its saved text when that cannot be read."""
    saved = None
    with suppress(OSError):
        saved = next(iter(_Saved.read_together(copy)), None) or _Saved.read(copy)
    name = f"{saved.note.parent.name}/{saved.note.name}" if saved else ui.short(copy)
    why = getattr(e, "strerror", None) or type(e).__name__
    return (
        f"{name} was being written when rolecrawl stopped, and cannot be finished yet ({why}). Its text is safe, and "
        "rolecrawl tries again at its next start"
    )


def _finish(copy: Path, vault: Path) -> str:
    """Deal with one saved text. Returns what to tell the person, or "" when there is nothing to tell."""
    saved = _Saved.read(copy)
    if saved is None:  # cut off itself, and it is whole on the disk before its note is touched: so the note is well
        copy.unlink(missing_ok=True)
        return ""
    note, name = saved.note, f"{saved.note.parent.name}/{saved.note.name}"
    if files.in_cloud(note):  # reading it would download it: it waits
        return ""
    target = note.resolve()  # so a link that leads out of the vault is never written through
    if not target.is_relative_to(vault.resolve()):
        return _keep(copy, saved, "is not in your vault now")
    try:
        now = target.read_bytes()
    except (FileNotFoundError, NotADirectoryError):  # deleted or moved since, or stopped before it was made
        return _keep(copy, saved, "is not there now")
    if now not in (saved.old, saved.new):
        if not saved.cut(now):
            return _keep(copy, saved, "has changed since", ", so it was left as it is")
        files.write_text(target, saved.new.decode("utf-8"), flush=True)
        text = "was being written when rolecrawl stopped, and has its full text now"
        if now.strip(b"\0"):
            text += ". If you deleted lines from its end since then, they are back"
        _tell(ui.say, logging.INFO, f"{name} {text}")
    copy.unlink(missing_ok=True)
    return ""


def _finish_together(copy: Path, vault: Path) -> str:
    """The same for the texts of several notes: each that has not its new text yet gets it, so all of them have.

    One that somebody changed since is left as it is, with its new text in the backups folder.
    """
    all_of = _Saved.read_together(copy)
    if any(files.in_cloud(saved.note) for saved in all_of):
        return ""
    wrote, others = False, []
    for saved in all_of:
        target = saved.note.resolve()
        if not target.is_relative_to(vault.resolve()):
            others.append((saved, "is not in your vault now", ""))
        elif not target.parent.is_dir():  # the role was archived, renamed or deleted since
            others.append((saved, "is not there now", ""))
        elif (now := _held(target)) == saved.old or (now is not None and saved.cut(now)):
            files.write_text(target, saved.new.decode("utf-8"), flush=True)
            wrote = True
        elif now != saved.new:
            others.append((saved, "has changed since", ", so it was left as it is"))
    if wrote:
        name = all_of[0].note.parent.name
        _tell(ui.say, logging.INFO, f"The notes of {name} were being written when rolecrawl stopped, and are whole now")
    told = [_keep(copy, *other) for other in others]
    copy.unlink(missing_ok=True)
    return told[0] if told else ""


def _keep(copy: Path, saved: _Saved, now: str, so: str = "") -> names.Reason:
    """Move a saved text to the backups folder, and say where, and what the note is `now`."""
    note, stamp = saved.note, f"{datetime.now():%Y-%m-%d-%H%M%S}"
    name, n = f"{note.parent.name}, {note.stem}"[:90], 0
    while (
        kept := BACKUPS / "unfinished-notes" / files.safe_name(f"{name} {stamp}{n or ''}", suffix=note.suffix)
    ).exists():
        n -= 1
    files.write_private(kept, saved.new.decode("utf-8"))
    copy.unlink(missing_ok=True)
    called = f"{note.parent.name}/{note.name}"
    return names.Reason(
        f"{called} was being written when rolecrawl stopped, and {now}{so}. The full text is in {ui.short(kept)}",
        f"{called} was cut short, and {now}. Its full text is in {ui.short(kept.parent)}/",
    )


def holding_lock() -> bool:
    """Whether this thread holds the state lock now."""
    return _holder["depth"] > 0 and _holder["thread"] == threading.get_ident()


def update_state(name: str, change: Callable[[Any], Any], default: Any) -> Any:
    """Read a saved file, apply `change` to it and save what it returns, all under the state lock.

    `change` gets the file as it is now, never a copy read before, so what another process saved
    meanwhile is kept. It must only compute: no network, no Claude. Returns the value saved.
    """
    with locked():
        before = load_state(name, default)
        after = change(copy.deepcopy(before))
        if after != before:  # every write is a change to back up or sync: none when nothing changed
            save_state(name, after)
    return after


# What a board's slug may hold on each ATS. A slug is put into the board's address, so anything else could point a
# fetch at another host or path: "x.example/?" in https://{slug}.recruitee.com/api/offers/ reaches x.example. Each
# pattern fits the place its reader puts the slug, and every entry in the shipped list and the career-ops registry.
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"  # a host name's first label: <slug>.recruitee.com
_SEGMENT = r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}"  # one path segment, never "." or "..": jobs.ashbyhq.com/<slug>
SLUGS = {
    **dict.fromkeys(("greenhouse", "ashby", "lever", "workable", "smartrecruiters"), re.compile(_SEGMENT)),
    **dict.fromkeys(("recruitee", "pinpoint", "personio", "hibob", "teamtailor", "breezy"), re.compile(_LABEL)),
    "workday": re.compile(rf"{_LABEL}/wd[0-9]{{1,3}}/[A-Za-z0-9_-]{{1,100}}"),  # tenant/wdN/site
}


def slug_ok(entry: dict[str, Any]) -> bool:
    """Whether a board's slug is one its ATS can have, so its address stays on that ATS's own host."""
    pattern = SLUGS.get(str(entry.get("ats", "")))
    slug = entry.get("slug")
    return bool(pattern and isinstance(slug, str) and pattern.fullmatch(slug))


def board_key(entry: dict[str, Any]) -> tuple[str, str]:
    """A board's identity: its ATS and its slug, ignoring case."""
    return entry["ats"], entry["slug"].lower()


def load_companies() -> list[dict[str, str]]:
    """Every board to read: the shipped list, then the ones your runs added, without repeats."""
    out: list[dict[str, str]] = []
    have: set[tuple[str, str]] = set()
    for path in (COMPANIES, MY_COMPANIES):
        for e in json.loads(path.read_text(encoding="utf-8")) if path.exists() else []:
            if board_key(e) not in have:
                have.add(board_key(e))
                out.append(e)
    return out


def add_companies(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add boards to your own companies.json (in DATA) unless either list has them already. Returns the ones added.

    A board whose slug its ATS could never have (`slug_ok`) is left out, so it never becomes an address.
    """
    new: list[dict[str, Any]] = []

    def add(mine: list[dict[str, Any]]) -> list[dict[str, Any]]:
        shipped = json.loads(COMPANIES.read_text(encoding="utf-8")) if COMPANIES.exists() else []
        have = {board_key(e) for e in shipped + mine}
        for e in filter(slug_ok, entries):
            if board_key(e) not in have:
                have.add(board_key(e))
                new.append(e)
        return mine + new

    update_state("companies.json", add, [])
    return new


def today() -> str:
    """Today's date as YYYY-MM-DD."""
    return date.today().isoformat()
