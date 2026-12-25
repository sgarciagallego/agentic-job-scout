"""One JSON request to an AI that is reached over a network, with the standard library alone.

Every AI reached with a key, and every model on your own computer, goes through `send`, and nothing else in rolecrawl
opens a connection to one (a test checks). An adapter gives it the path, the body, what each error of its AI means and
how to read its answer.

- **A key goes to one address.** A redirect is never followed, so no key goes with one. The key is in a header and
  nowhere else: what an AI says went wrong is cleaned of it, and of your question, before anyone keeps it.
- **Money is spent once, as far as anyone can tell.** A request is sent again when nothing was used up: no connection
  was made, or the AI said that it did nothing. After a fault of its server nobody can say, so a question goes once more
  at most, and one that searches the web, the dearest, not at all. One that was sent and then lost is never sent again.
- **What may have been billed is counted.** An answer that never came whole says nothing of its cost. Its question is
  counted by its length, as the least it can have cost, and the log says that the month's total may be short.
- **The time is the whole time.** `timeout` covers every try and every wait between them. A socket's own timeout starts
  again with each byte, and some AIs send blank lines while they think. So the connection is cut when the time is over.
"""

from __future__ import annotations

import base64
import email.utils
import http.client
import json
import logging
import math
import random
import re
import socket
import ssl
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from . import ai
from .ai import Answer, Ask, Failed, Fault, Provider, Signs, Usage, fault_in
from .ai_program import switched_off
from .common import user_agent

CONNECT = 15  # seconds to reach the address and agree on TLS. The rest of the time is the AI's
WAITS = (2, 8, 30)  # seconds before each more try, when the AI does not say how long
LONGEST = 60  # seconds. An AI that asks for a longer wait is at a limit, which is for the run to stop at
ENOUGH = 1 / 3  # of the whole time. Another try with less is likely to be cut off, and paid for all the same
MOST = 20_000_000  # bytes, far above any answer, so a broken server cannot fill the memory
SAID = 300  # characters of what an AI said that are kept
QUOTED = 12  # characters in a row that your question has too: few enough for a phone number or most full names
TOKEN = 4  # characters, near enough, in English. It is for counting a question whose cost nobody told us
# Thinking counts towards the limit on an answer, and OpenAI advises room for at least this many tokens
# (https://developers.openai.com/api/docs/guides/reasoning). What is not used costs nothing.
ROOM = 25_000
# Another try can help with these.
FOR_NOW = frozenset({Fault.LIMIT, Fault.BUSY, Fault.TOO_MANY, Fault.OVERLOADED})
# "No room, come back later": a server that says so did nothing. After any other fault of a server, nobody can say.
DID_NOTHING = (503, 529)
# A gateway that gave up waiting (Cloudflare has 524). What it waited for is likely to be done by now, and billed.
GAVE_UP = (504, 524)
# A limit for the day, in the codes of an AI: no wait of a minute ends it.
FOR_TODAY = "quota_exceeded"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Refusal:
    """An error answer, whichever of their shapes it came in."""

    status: int
    codes: str = ""  # its code and type, in lower case, one space between them
    param: str = ""  # the part of the request it is about
    words: str = ""

    def fault(self, signs: Signs) -> Fault:
        """What it means by the adapter's table: by its codes, then by its status and its words."""
        if (found := fault_in(self.codes, None, signs)) is not Fault.BROKEN:
            return found
        if (found := fault_in(self.words, self.status, signs)) is not Fault.BROKEN:
            return found
        return Fault.OVERLOADED if self.status in (408, 409) else Fault.BROKEN  # it asks for the same request again

    def __str__(self) -> str:
        return ": ".join(part for part in (f"HTTP {self.status} {self.codes}".strip(), self.words) if part)


def refusal(status: int, body: Any) -> Refusal:
    """What an error answer says. Only its own fields are read: a server can send your whole request back beside them."""
    top = body if isinstance(body, dict) else {}
    error = top.get("error") or top.get("detail") or top.get("message") or body
    inner = error if isinstance(error, dict) else {}
    if isinstance(error, list):  # one entry for each field that is wrong
        words = "; ".join(f"{steps(e.get('loc'))} {e.get('msg', '')}".strip() for e in rows(error))
    else:
        words = str(inner.get("message") or "") if inner else str(error or "")
    places = (inner, top, dict_in(inner, "metadata"))
    found = [place.get(field) for place in places for field in ("code", "type", "status", "error_type", "limit_source")]
    codes = dict.fromkeys(str(code).lower() for code in found if isinstance(code, str | int) and code != "")
    codes.pop("error", None)
    if "<" in words and ">" in words:  # a page for people, from something in between
        words = "a web page in place of an answer"
    return Refusal(status, " ".join(codes), str(inner.get("param") or top.get("param") or ""), words)


def steps(loc: Any) -> str:
    """The way to the field that an error is about: "body.input"."""
    return ".".join(map(str, loc)) if isinstance(loc, list) else str(loc or "")


def bearer(key: str) -> dict[str, str]:
    """The header that most AIs take their key in."""
    return {"Authorization": f"Bearer {key}"} if key else {}


def send(
    provider: Provider,
    path: str,
    body: Mapping[str, Any] | None,
    question: Ask,
    refused: Callable[[Refusal], Failed],
    read: Callable[[dict[str, Any]], Answer],
    *,
    headers: Callable[[str], dict[str, str]] = bearer,
) -> Answer:
    """The AI's answer to one request, or Failed. With no body it only looks something up.

    `read` makes the answer of the JSON that came back, and `refused` makes the failure that an error answer stands for.
    Whatever either says went wrong is cleaned here, so no adapter has to remember it.
    """
    if switched_off():
        raise Failed(Fault.OFF)
    name, key = ai.key(provider)
    if not key.isascii() or not key.isprintable() or " " in key:  # http.client would quote it in its error
        raise Failed(
            Fault.BLOCKED,
            f"The key in {name} has a space, a line break or another character that no key has. Copy it again, whole.",
        )
    data = None if body is None else json.dumps(body).encode()
    sent = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": user_agent()}
    sent |= {"Connection": "close"} | headers(key)
    end = time.monotonic() + question.timeout
    unsure = 0  # times it was sent, and nobody can say whether that was billed
    first = None  # what the AI itself said was wrong, the first time
    for tries, pause in enumerate((*WAITS, None)):
        answered = None
        try:
            status, answered, raw = exchange(provider, path, data, sent, end)
            if status < 300:
                answer = read(read_json(raw))
                return replace(answer, usage=known(provider, question, answer.usage, unsure + (answer.usage is None)))
            failed = refused(said := refusal(status, error_body(raw)))
            did_nothing = status < 500 or status in DID_NOTHING
            passes = status not in GAVE_UP and FOR_TODAY not in said.codes and answered.get("x-should-retry") != "false"
            again = failed.fault in FOR_NOW and passes and (did_nothing or not (unsure or question.searches))
            unsure += not did_nothing
            first = first or failed
        except Failed as e:
            failed, again = e, e.fault is Fault.UNREACHED and tries == 0  # a network that was only just waking up
            unsure += e.usage is None and e.fault not in (Fault.UNREACHED, Fault.BLOCKED)
        wait = (asked_wait(answered) if answered else 0) or pause or 0
        if pause is None or not again or wait > LONGEST or end - time.monotonic() - wait < question.timeout * ENOUGH:
            break
        time.sleep(wait * random.uniform(1, 1.2))  # noqa: S311 - so calls made together do not come back together
    why = first if first and failed.fault is Fault.SLOW else failed  # it says more than that the time then ran out
    detail = why.detail if why.fault in (Fault.BLOCKED, Fault.MISSING) else clean(why.detail, key, question)
    raise Failed(why.fault, detail, known(provider, question, failed.usage, unsure))


def known(provider: Provider, question: Ask, usage: Usage | None, unsure: int) -> Usage | None:
    """`usage`, and the least that `unsure` more requests can have cost: the question's length, at the full price."""
    if not unsure or not provider.billed:
        return usage
    _log.warning(
        "%s never said what a question cost. It is counted as the least it can have cost, so this month's total may be "
        "short.",
        provider.label,
    )
    asked = len(question.rules) + len(question.context) + len(question.prompt)
    lost = Usage(model=question.model, sent=unsure * (asked // TOKEN))
    return replace(usage, also=(*usage.also, lost)) if usage else lost


def exchange(
    provider: Provider, path: str, data: bytes | None, headers: dict[str, str], end: float
) -> tuple[int, http.client.HTTPMessage, bytes]:
    """One request, sent once: the status, the headers and the body that came back, or Failed for the connection."""
    at = urllib.parse.urlsplit(provider.url + path)
    conn = connected(at)
    given_up = threading.Event()
    cut = threading.Timer(end - time.monotonic(), hang_up, (conn.sock, given_up))
    cut.daemon = True  # it never keeps rolecrawl from ending
    cut.start()
    try:
        keep_alive(conn.sock)
        conn.sock.settimeout(left(end))
        with suppress(BrokenPipeError):  # it answered before it had read everything: what it said is there to read
            conn.request("GET" if data is None else "POST", at.path, data, headers)
        with conn.getresponse() as answer:
            if 300 <= answer.status < 400:
                raise redirected(provider, answer.getheader("Location") or "")
            return answer.status, answer.headers, whole(answer, given_up)
    except (OSError, http.client.HTTPException) as e:
        # The clock alone cannot say it: on Windows before Python 3.13 it moves in steps of 16 ms, so it can still be early.
        over = given_up.is_set() or isinstance(e, TimeoutError) or time.monotonic() >= end
        raise Failed(Fault.SLOW if over else Fault.DROPPED, f"{at.hostname}: {type(e).__name__}") from None
    finally:
        cut.cancel()
        conn.close()


def hang_up(sock: socket.socket, given_up: threading.Event) -> None:
    """End a connection that another thread is reading, which then finds nothing more to read. `given_up` tells it why.

    It is the plain socket's own way. That of a TLS one takes away what the other thread is reading with.
    """
    given_up.set()  # first, as the other thread goes on the moment the connection ends
    with suppress(OSError):  # it is closed by now
        socket.socket.shutdown(sock, socket.SHUT_RDWR)


def connected(at: urllib.parse.SplitResult) -> http.client.HTTPConnection:
    """A connection to that address, with nothing sent yet. So whatever goes wrong here has cost nothing."""
    conn = None
    try:
        conn = connection(at)
        conn.connect()
        return conn
    except ssl.SSLCertVerificationError:
        failed = Failed(
            Fault.BLOCKED,
            f"The certificate of {at.hostname} could not be checked, so nothing was sent. On a Mac with Python from "
            'python.org, run "Install Certificates.command" in its folder once. On a network that reads what you send, '
            "set SSL_CERT_FILE to the certificate it gives you.",
        )
    except (OSError, ValueError, http.client.HTTPException) as e:  # ValueError: an address that is none
        why = f": {e}" if isinstance(e, OSError) else ""  # a ValueError quotes the address, a proxy's password included
        failed = Failed(Fault.UNREACHED, f"{at.hostname}: {type(e).__name__}{why}")
    if conn:
        conn.close()
    raise failed


def connection(at: urllib.parse.SplitResult) -> http.client.HTTPConnection:
    """A connection to that address, not made yet: through the proxy your environment names, when it is https."""
    host = at.hostname or ""
    if at.scheme != "https":  # a server of your own
        return http.client.HTTPConnection(host, at.port, timeout=CONNECT)
    tls = ssl.create_default_context()  # the certificate is required, and must be for this host
    proxy = "" if urllib.request.proxy_bypass(host) else urllib.request.getproxies().get("https", "")
    if not proxy:
        return http.client.HTTPSConnection(host, at.port, timeout=CONNECT, context=tls)
    by = urllib.parse.urlsplit(proxy if "://" in proxy else f"//{proxy}")
    conn = http.client.HTTPSConnection(by.hostname or "", by.port or 80, timeout=CONNECT, context=tls)
    login = f"{urllib.parse.unquote(by.username or '')}:{urllib.parse.unquote(by.password or '')}"
    signed_in = {"Proxy-Authorization": f"Basic {base64.b64encode(login.encode()).decode()}"} if by.username else {}
    conn.set_tunnel(host, at.port or 443, signed_in)  # the proxy passes bytes on, and sees no key
    return conn


def redirected(provider: Provider, to: str) -> Failed:
    """The stop for an answer that is only another address: a key sent there would be in someone else's hands."""
    where = ""
    with suppress(ValueError):  # it is no address at all
        where = urllib.parse.urlsplit(to).hostname or ""
    fix = (
        "Put the address it moved to in ai_url."
        if provider.own_server
        else "Something on your network may be answering in its place. If not, update rolecrawl."
    )
    return Failed(
        Fault.BLOCKED,
        f"{provider.label} answered with a redirect to {where or 'another address'}. rolecrawl did not follow it, so "
        f"nothing was sent there. {fix}",
    )


def keep_alive(sock: socket.socket) -> None:
    """Have the system ask now and then whether the other end is there: a router drops a connection that stays silent."""
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for option, value in (("TCP_KEEPIDLE", 60), ("TCP_KEEPALIVE", 60), ("TCP_KEEPINTVL", 60), ("TCP_KEEPCNT", 5)):
        if hasattr(socket, option):  # each system has its own
            sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, option), value)


def left(end: float) -> float:
    """The seconds until `end`, or TimeoutError when there are none."""
    if (seconds := end - time.monotonic()) <= 0:
        raise TimeoutError
    return seconds


def whole(answer: http.client.HTTPResponse, given_up: threading.Event) -> bytes:
    """The whole body, or an error: IncompleteRead when it stops short of its own length.

    One that gave no length ends where the connection did. That is a TimeoutError once `given_up` says it was cut there.
    """
    due = answer.length
    parts: list[bytes] = []
    size = 0
    while not answer.isclosed() and (part := answer.read1(65536)):  # it closes itself once it has everything
        parts.append(part)
        size += len(part)
        if size > MOST:
            raise Failed(Fault.UNREADABLE, f"an answer of over {MOST // 1_000_000} MB")
    if due is not None and size < due:
        raise http.client.IncompleteRead(b"", due - size)
    if due is None and given_up.is_set():
        raise TimeoutError
    return b"".join(parts)


def read_json(raw: bytes) -> dict[str, Any]:
    """The JSON object an answer has to be. What came in its place is not quoted, as it can hold anything."""
    try:
        found = json.loads(raw)
    except (ValueError, RecursionError):
        found = None
    if not isinstance(found, dict):
        raise Failed(Fault.UNREADABLE, f"an answer of {len(raw)} bytes that is not a JSON object")
    return found


def error_body(raw: bytes) -> Any:
    """The JSON of an error answer, or its text."""
    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        return raw[:2000].decode("utf-8", "replace").strip()


def asked_wait(headers: http.client.HTTPMessage) -> float | None:
    """The seconds the AI asks to be left for: in milliseconds first, which is finer, then as a number or a date."""
    for field, unit in (("retry-after-ms", 1000), ("retry-after", 1)):
        value = (headers.get(field) or "").strip()
        with suppress(ValueError):
            if math.isfinite(seconds := float(value) / unit) and seconds >= 0:
                return seconds
    with suppress(ValueError, OverflowError):  # no date at all, or one no calendar holds
        when = email.utils.parsedate_to_datetime(headers.get("retry-after") or "")
        when = when if when.tzinfo else when.replace(tzinfo=UTC)
        return max(0.0, (when - datetime.now(UTC)).total_seconds())
    return None


def clean(said: str, key: str, question: Ask) -> str:
    """What an AI said, without the key, any e-mail address, or what your question says too: some quote it back at you."""
    ends = (key[:4], key[-4:]) if len(key) >= 12 else ()  # "Incorrect API key provided: sk-a****1234"
    said = re.sub(r"\S+", lambda m: "[key]" if key and any(k in m[0] for k in (key, *ends)) else m[0], said[:2000])
    said = " ".join(EMAIL.sub("[address]", said).split())
    low = said.lower()
    said = said if len(said) == len(low) else low  # a few letters grow when they are made small
    asked = " ".join(f"{question.rules} {question.context} {question.prompt}".lower().split())
    kept, at = "", 0
    while at < len(said) and len(kept) < SAID:
        size = QUOTED
        while at + size <= len(low) and low[at : at + size] in asked:
            size += 1
        kept, at = (f"{kept}[...]", at + size - 1) if size > QUOTED else (kept + said[at], at + 1)
    return kept


def other_effort(question: Ask) -> Failed:
    """The stop for an effort setting that the model does not take."""
    return Failed(
        Fault.BLOCKED,
        f'{question.model} does not take "{question.effort}" for how much it thinks'
        f"{' when it searches the web' if question.searches else ''}. In config.toml, change the effort setting for this "
        "step, or remove it to use the model's own.",
    )


def rows(value: Any) -> list[dict[str, Any]]:
    """The objects in a list, or none when it is no list: nothing about an answer is certain."""
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def dict_in(found: Mapping[str, Any], field: str) -> dict[str, Any]:
    """The object in that field, or an empty one."""
    value = found.get(field)
    return value if isinstance(value, dict) else {}


def number(found: Mapping[str, Any], field: str) -> int:
    """The count in that field, or 0: also for what JSON takes for a number and no count can be."""
    value = found.get(field)
    return int(value) if isinstance(value, int | float) and 0 < value < 1e12 else 0
