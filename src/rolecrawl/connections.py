"""Connects only to public addresses, over http or https, and stops reading a body that is too long or too slow."""

from __future__ import annotations

import functools
import http.client
import ipaddress
import logging
import socket
import ssl
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from typing import Any

# Every read of another site connects only to public addresses, over http or https (decision 0008).
# Addresses reach a fetch from adverts, careers pages, feeds and redirects, and rolecrawl runs on your home
# network, so one of them could otherwise point a fetch at a router or a server there (OWASP SSRF cheat sheet).
_log = logging.getLogger(__name__)
MAX_BODY = 50 * 1024 * 1024  # bytes: well above a whole board with every advert's text; past it, no answer
ANSWER_SECONDS = 120  # for one whole answer: MAX_BODY needs 3.5 Mbit/s, and a board of 5 MB a tenth of that
READ_CHUNK = 64 * 1024  # bytes read at a time, so a body is cut off within one chunk of MAX_BODY
# Named because Python judges them differently from version to version: NAT64 and 6to4 reach IPv4 hosts,
# a private one included, through a gateway (OWASP's SSRF cheat sheet lists NAT64).
TRANSLATED = tuple(ipaddress.ip_network(n) for n in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16"))
# The ports of other services, such as 22 for SSH and 25 for email, where no browser sends a request either: a page could
# speak to one through it. The list is https://fetch.spec.whatwg.org/#port-blocking.
REFUSED_PORTS = frozenset({
    0, 1, 7, 9, 11, 13, 15, 17, 19, 20, 21, 22, 23, 25, 37, 42, 43, 53, 69, 77, 79, 87, 95, 101, 102, 103, 104, 109,
    110, 111, 113, 115, 117, 119, 123, 135, 137, 139, 143, 161, 179, 389, 427, 465, 512, 513, 514, 515, 526, 530,
    531, 532, 540, 548, 554, 556, 563, 587, 601, 636, 989, 990, 993, 995, 1719, 1720, 1723, 2049, 3659, 4045, 4190,
    5060, 5061, 6000, 6566, 6665, 6666, 6667, 6668, 6669, 6679, 6697, 10080,
})  # fmt: skip


class NotPublicError(OSError):
    """A host that resolves to an address on a private, local or special-purpose network, or on yours: never read."""

    def __init__(self, host: str) -> None:
        super().__init__(f"{host} resolves to an address that is not public, or is on your own network")
        self.host = host


class UnreachedError(OSError):
    """A host that no connection was made to: this computer is offline, or nothing answers under that name."""

    def __init__(self, host: str) -> None:
        super().__init__(f"{host} could not be reached")
        self.host = host


_connected: set[str] = set()  # each host that connect_public made a connection to


def _ip(address: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """An IP address, in its IPv4 form when it is an IPv4-mapped IPv6 one, or ValueError for any other text."""
    ip = ipaddress.ip_address(address)
    return getattr(ip, "ipv4_mapped", None) or ip


def is_public(address: str) -> bool:
    """Whether an IP address is globally reachable, judged in its IPv4 form when it is an IPv4-mapped IPv6 one.

    Every class `ipaddress` knows is checked, not only `is_global`, because Python 3.12 to 3.15 count some
    multicast, reserved and NAT64 addresses as global.
    """
    try:
        ip = _ip(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and (ip.is_site_local or any(ip in net for net in TRANSLATED)):
        return False
    special = ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
    return ip.is_global and not (special or ip.is_reserved or ip.is_unspecified)


def is_at_home(family: int, address: tuple[Any, ...]) -> bool:
    """Whether an address is this computer's own, or on its IPv6 network, where every device can have a public one.

    The system says which address it would send from, and nothing is sent. That is the same address when it is this
    computer's own. On the same IPv6 network the first 64 bits are the same.
    """
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as asked:
            asked.connect(address)
            own = asked.getsockname()
    except OSError:
        return False  # this computer has no way to such an address
    return _ip(own[0]).packed[:8] == _ip(address[0]).packed[:8]  # an IPv4 address has 4 bytes, so all of it


class Limit(float):
    """The seconds that one step of a request may take. In `left`, those that its whole answer has, headers included.

    urllib gives a request's timeout to the redirect that it follows. So the answers of every address that leads to a
    page share these seconds, and the pauses between them take none.
    """

    left = float(ANSWER_SECONDS)

    def __new__(cls, seconds: object) -> Limit:
        if isinstance(seconds, Limit):
            return seconds
        return super().__new__(cls, seconds if isinstance(seconds, int | float) else 15)

    def step[T](self, sock: socket.socket, host: str, do: Callable[..., T], *args: Any) -> T:
        """What `do` gives, a connection or one read, or TimeoutError once either limit is over."""
        if self.left <= 0:
            raise TimeoutError
        sock.settimeout(min(self, self.left))
        began = time.monotonic()
        try:
            return do(*args)
        finally:
            self.left -= time.monotonic() - began
            if self.left <= 0:
                _log.warning("Stopped reading %s: its answer took over %d seconds", host, ANSWER_SECONDS)
                raise TimeoutError


def connect_public(
    address: tuple[str, int], timeout: object = None, source_address: tuple[str, int] | None = None
) -> socket.socket:
    """A socket connected to the host, refused unless every address it resolves to is public, and none is yours.

    The host is looked up once, and the socket connects to an address from that same answer. So a name that
    answers differently the second time, or a redirect, cannot reach a private address. It replaces
    `socket.create_connection` in the guarded connections below, which would look the host up again. UnreachedError
    is for these two steps alone: a site that resets or stalls what follows, such as the TLS handshake, was reached.
    """
    host, port = address
    if port in REFUSED_PORTS or not 0 < port < 65536:  # a system can keep the low 16 bits, which make 65558 port 22
        _log.warning("Refused to connect to %s: port %d belongs to a service other than the web", host, port)
        raise OSError(f"port {port} of {host} belongs to a service other than the web")
    try:
        answers = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
    except OSError as e:
        raise UnreachedError(host) from e
    if "%" in host or any(  # % comes before a network card of this computer
        to[1] != port or not is_public(str(to[0])) or is_at_home(family, to) for family, *_, to in answers
    ):
        _log.warning("Refused to connect to %s: its address is not public, or is on your own network", host)
        raise NotPublicError(host)
    last: OSError = OSError(f"{host} resolves to no address")
    for family, kind, proto, _, sockaddr in answers:
        sock = socket.socket(family, kind, proto)
        try:
            if source_address:
                sock.bind(source_address)
            Limit(timeout).step(sock, host, sock.connect, sockaddr)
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


class _Answer(http.client.HTTPResponse):
    """An answer whose every read is a step of its request's limit: http.client reads the headers by itself."""

    def __init__(self, sock: socket.socket, *args: Any, limit: Limit, host: str, **kwargs: Any) -> None:
        super().__init__(sock, *args, **kwargs)
        read = functools.partial(limit.step, sock, host, sock.recv_into)
        self.fp.raw.readinto = read  # type: ignore[method-assign]  # of this answer alone, below its buffer


class GuardedHTTPConnection(http.client.HTTPConnection):
    """An HTTP connection that opens its socket through `connect_public`, and keeps its request's limits."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # CPython opens the socket through this private name; GuardedConnections in tests/test_connections.py pins it.
        self._create_connection = connect_public
        read = functools.partial(_Answer, limit=Limit(self.timeout), host=self.host)
        self.response_class = read  # type: ignore[assignment]  # http.client does no more than call it


class GuardedHTTPSConnection(GuardedHTTPConnection, http.client.HTTPSConnection):
    """The same over HTTPS, which then checks the certificate as usual.

    `HTTPSConnection.connect` wraps the socket with `server_hostname` set to the host name, so the
    certificate is still checked against the name, not the address connected to.
    """


class _GuardedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        req.timeout = Limit(req.timeout)  # which urllib gives to the redirect that it follows
        return self.do_open(GuardedHTTPConnection, req)


class _GuardedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self) -> None:
        # The same as urllib's default: the certificate is required and must match the host name.
        self.tls = ssl.create_default_context()
        self.tls.set_alpn_protocols(["http/1.1"])
        super().__init__(context=self.tls)

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        req.timeout = Limit(req.timeout)
        return self.do_open(GuardedHTTPSConnection, req, context=self.tls)


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Follows no redirect: urllib then raises it as an HTTPError with the redirect's status."""

    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
        return None


def guarded_opener(redirects: urllib.request.HTTPRedirectHandler) -> urllib.request.OpenerDirector:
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


NO_REDIRECT_OPENER = guarded_opener(_NoRedirects())  # for direct.status, where a redirect means "no such company"


def in_time(r: http.client.HTTPResponse, url: str) -> Iterator[bytes]:
    """A response's body as it arrives, or TimeoutError once it has taken ANSWER_SECONDS, or IncompleteRead.

    That is for your own addresses, read through Python's own connection. `Limit` stops any other answer sooner.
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
    if r.length:  # what is still to come of the length that the site gave, which read1 says nothing of
        raise http.client.IncompleteRead(b"", r.length)


def read_capped(r: http.client.HTTPResponse, url: str) -> bytes | None:
    """A response's body, read a piece at a time, or None once it passes MAX_BODY, so it never fills the memory."""
    body = bytearray()  # not a list of the pieces, which takes 80 times the memory when a site sends a byte at a time
    for piece in in_time(r, url):
        body += piece
        if len(body) > MAX_BODY:
            _log.warning(
                "Stopped reading %s: its answer is over %d MB", urllib.parse.urlsplit(url).hostname, MAX_BODY >> 20
            )
            return None
    return bytes(body)
