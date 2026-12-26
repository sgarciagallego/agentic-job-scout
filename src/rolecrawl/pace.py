"""The pace of each site: when it may be asked next, and when it is left alone because it refused."""

from __future__ import annotations

import contextlib
import email.utils
import logging
import math
import threading
import time
import urllib.error
import urllib.parse
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from typing import Any

from . import files, saved_files

_log = logging.getLogger(__name__)
HOSTS = files.reference("hosts")
# Your own copy of hosts.toml can be older than an entry here, so the shipped ones are always read too.
SHIPPED_HOSTS = files.read_toml(files.SHIPPED / "data/hosts.toml")
_pace_lock = threading.Lock()
_next_slot: dict[str, float] = {}  # by site (site_of), so all the addresses of one site share its turns
_slowed: set[str] = set()  # the sites that web.second_try lets a run ask once more, at SLOWER times their gap
_all_slowed = False  # during web.second_try, every site
_closes = math.inf  # during web.second_try, when it ends, by time.monotonic
out_of_time = False  # whether an address had no turn left before then
SLOWER = 4
_least_gap = 0.0  # seconds: what unhurried() sets for the whole process
LEFT_FOR = 3600  # seconds after which the watcher takes a site's refusal for a first one again
# What each host answered to "too many requests" (429) or "unavailable" (503), under _pace_lock. By time.monotonic, but
# for the end of a rest: that is a time of day, as every program has to know it, and a computer that slept too.
LONGEST_WAIT = 60  # seconds: a site that asks for more is left alone instead
_paused: dict[str, float] = {}  # until when no thread asks it, after its first refusal
_left: dict[str, float] = {}  # since when it is left alone, after its second. Also a place (place_of) as a whole
_refused_in_a_row: dict[str, int] = {}  # by place, the addresses left alone since one there last answered
REFUSED_IN_A_ROW = 3  # this many and the place is left alone, so no more of its addresses are asked in vain
_not_before: dict[str, float] = {}  # the time of day from which such a site may be asked again
ASK_AGAIN_AFTER = 300  # seconds a run leaves a site that named no time, before it asks once more
LONGEST_REST = 900  # seconds: a site that asks for more is not asked again in the same run
RESTS = "rests.json"  # _not_before for every program, and after a restart
A_DAY = 86400  # seconds: the longest rest, so that no odd answer, and no wrong clock, closes a site for good
_rests: dict[str, float] = {}  # what RESTS said when it was last read
_rests_read: tuple[int, ...] = ()  # which RESTS that was: () for none
_my_slots = threading.local()  # this thread's last turn on each host, to tell a second refusal from the same burst
_my_turns = threading.local()  # since this thread last asked: the hosts that turned it away, and whether it had no turn


def forget_old_refusals() -> None:
    """Let each site that had its rest be asked again, and count refusals in a row from the start."""
    with _pace_lock:
        now = time.monotonic()
        for host in [h for h, until in _paused.items() if until <= now - LEFT_FOR]:
            del _paused[host]
        for host in [h for h in _left if not _to_go(_not_before.get(h, 0.0))]:
            _ask_anew(host)
        _refused_in_a_row.clear()


def _ask_anew(host: str) -> None:
    """Let a site that was left alone be asked again. Called with _pace_lock held."""
    for kept in (_left, _paused, _not_before):
        kept.pop(host, None)


def _to_go(until: float) -> float:
    """The seconds until this time of day: 0 once it is past, or when it is over a day ahead, as a wrong clock gave it."""
    now = time.time()
    return until - now if now < until <= now + A_DAY else 0.0


def _still_on(rests: Any) -> dict[str, float]:
    """The rests in RESTS that are not over yet."""
    untils = rests.items() if isinstance(rests, dict) else ()
    return {host: until for host, until in untils if isinstance(until, int | float) and _to_go(until)}


def _read_rests() -> None:
    """Read RESTS again when it has changed, with _pace_lock held. It is replaced whole, so no request waits to read it."""
    global _rests_read  # noqa: PLW0603 - what this process has read
    found: tuple[int, ...] = ()
    rests: dict[str, float] = {}
    try:
        there = saved_files.saved(RESTS).stat()
        found = there.st_mtime_ns, there.st_size, there.st_ino
        if found == _rests_read:
            return
        rests = _still_on(saved_files.load_state(RESTS, {}))
    except (FileNotFoundError, saved_files.DamagedError):  # each program still knows its own
        pass
    except OSError:  # what it said before holds, and the next request tries again
        return
    _rests_read = found
    _rests.clear()
    _rests.update(rests)


def _keep_rests(hosts: list[str], until: float) -> None:
    """Have every program leave these alone until this time of day, and forget each rest that is over."""

    def keep(rests: Any) -> dict[str, float]:
        on = _still_on(rests)
        return on | {host: max(on.get(host, 0.0), until) for host in hosts}

    try:
        saved_files.update_state(RESTS, keep, {})
    except (saved_files.StateBusyError, OSError, ValueError) as e:  # this process knows it all the same
        _log.warning("other programs were not told to leave %s alone: %s", ", ".join(hosts), e)


def refused_by() -> set[str]:
    """The hosts at rest that this thread met since it last asked, such as one that a redirect led to."""
    hosts: set[str] = getattr(_my_turns, "refused_by", set())
    _my_turns.refused_by = set()
    return hosts


def had_no_turn() -> bool:
    """Whether this thread went without a turn since it last asked, as the second try was about to end."""
    missed = bool(getattr(_my_turns, "no_turn", False))
    _my_turns.no_turn = False
    return missed


def note_refused_by(host: str) -> None:
    _my_turns.refused_by = {*getattr(_my_turns, "refused_by", ()), host}


def rest_left(hosts: Iterable[str]) -> float:
    """The seconds until these hosts may be asked once more (web.second_try): 0 with none to wait for.

    Any other site that was left alone is not waited for, and nor is one that asks for over LONGEST_REST.
    """
    rests = [_rest_of(host) for host in hosts]
    return max((rest + 1 for rest in rests if 0 < rest <= LONGEST_REST), default=0.0)  # as clocks can differ a little


def _rest_of(host: str) -> float:
    """The seconds that an address is still left alone for, by itself or with its whole place: 0 when it is not."""
    with _pace_lock:
        _read_rests()
        return max(_to_go(kept.get(name, 0.0)) for name in (host, place_of(host)) for kept in (_not_before, _rests))


def rests_until(hosts: Iterable[str]) -> float:
    """The time of day at which the last of these hosts may be asked again: 0 when none of them is left alone."""
    longest = max(map(_rest_of, hosts), default=0.0)
    return time.time() + longest if longest else 0.0


@contextlib.contextmanager
def slower_turns(seconds: float) -> Iterator[float]:
    """The turns of a second try (see `web.second_try`): the sites left alone that had their rest have one again."""
    global _all_slowed, _closes, out_of_time
    with _pace_lock:
        for host in [h for h in _left if not _to_go(_not_before.get(h, 0.0))]:
            _ask_anew(host)
            _slowed.add(site_of(host))
        _refused_in_a_row.clear()
        _all_slowed, _closes, out_of_time = True, time.monotonic() + seconds, False
    try:
        yield _closes
    finally:
        with _pace_lock:
            _all_slowed, _closes = False, math.inf


def discover_gap() -> float:
    """The least seconds between two requests to one site while looking for new companies (data/hosts.toml)."""
    return float(HOSTS.get("discover_gap", SHIPPED_HOSTS["discover_gap"]))


def feed_hours() -> float:
    """The least hours between two readings of the job feeds (data/hosts.toml)."""
    return float(HOSTS["feeds"].get("min_hours", SHIPPED_HOSTS["feeds"]["min_hours"]))


def unhurried(gap: float) -> None:
    """Leave at least `gap` seconds between this process's requests to any one site, whatever hosts.toml says."""
    global _least_gap  # noqa: PLW0603 - one pace for the process, set once as it starts
    _least_gap = gap


def site_of(host: str) -> str:
    """The site behind an address: recruitee.com for acme.recruitee.com, else the address itself.

    Some job sites give each company an address of its own (`one_site` in data/hosts.toml). To the site, requests to a
    thousand of them are a thousand requests, so they share its pace.
    """
    names = [*SHIPPED_HOSTS["one_site"], *HOSTS.get("one_site", [])]
    return next((name for name in names if host.endswith(f".{name}")), host)


def place_of(host: str) -> str:
    """The part of a site that refuses as one: recruitee.com for acme.recruitee.com, else the address itself.

    Workday has a place for each of its data centres, such as wd5.myworkdayjobs.com: one can refuse while others answer.
    """
    return host.split(".", 1)[1] if site_of(host) != host else host


def in_words(until: float) -> str:
    """When a rest is over, with its day, as a card or a note is read later too: "18:45 on 26 December"."""
    at = datetime.fromtimestamp(math.ceil(until / 60) * 60)
    return f"{at:%H:%M} on {at.day} {at:%B}"


def _is_left(host: str) -> bool:
    """Whether an address is left alone, by itself or with its whole place, which refused_by then names.

    Called with _pace_lock held.
    """
    _read_rests()
    if left := any(name in _left or _to_go(_rests.get(name, 0.0)) for name in (host, place_of(host))):
        note_refused_by(host)
    return left


def left_alone(host: str) -> bool:
    """Whether an address is left alone, as `_is_left` says, for a caller that does not hold _pace_lock."""
    with _pace_lock:
        return _is_left(host)


def gap_of(host: str, delay: float = 0.0) -> float:
    """The least seconds between two requests to the site of an address, whose robots.txt asks for `delay`."""
    site, gaps = site_of(host), SHIPPED_HOSTS["gaps"] | HOSTS["gaps"]
    gap = max(float(gaps.get(host, gaps.get(site, HOSTS["default_gap"]))), delay, _least_gap)
    return gap * SLOWER if _all_slowed or site in _slowed else gap


def take_turn(host: str, gap: float) -> bool:
    """Wait for the next turn on the site of `host`. False when that address is left alone (see `note_refusal`).

    False too when the turn would come after the end of a second try.
    """
    global out_of_time  # noqa: PLW0603 - it says something of the whole second try
    site = site_of(host)
    while True:
        with _pace_lock:
            if _is_left(host):
                return False
            now = time.monotonic()
            pause = _paused.get(host, now) - now
            slot = max(now, _next_slot.get(site, now))
            if max(slot, now + pause) >= _closes:
                _my_turns.no_turn = out_of_time = True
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


def take_robots_turn(host: str) -> bool:
    """Note the request for an address's robots.txt as this thread's last turn there. False when it has no turn.

    It goes at once, but for a site that asked for time: it gets that first. One of a site's many addresses waits for the
    site's next turn too, as each has a robots.txt.
    """
    with _pace_lock:
        if _is_left(host):
            return False
        now = _my_slots.__dict__[host] = time.monotonic()
        at_once = site_of(host) == host and _paused.get(host, now) <= now
    return at_once or take_turn(host, gap_of(host))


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
    (`web.second_try`). A 503 that names no time is one failed request, as any other error is: a hiccup must not
    cost a whole job board. After REFUSED_IN_A_ROW addresses of one place, the place is left alone as they are.
    """
    if e.code not in (429, 503):
        return False
    wait = retry_after(e)
    if wait is None and e.code == 503:
        return False
    host = urllib.parse.urlsplit(e.url or url).netloc.lower()  # where a redirect led, when it was that site
    with _pace_lock:
        known = _is_left(host)  # and it may ask for longer than before
        paused = _paused.get(host)
        again = paused is not None and _my_slots.__dict__.get(host, paused) >= paused
        if wait is not None and wait <= LONGEST_WAIT and not again and not known:
            _paused[host] = max(paused or 0.0, time.monotonic() + wait)
            if site_of(host) == host:  # else its other addresses did not ask for time, and go on
                _next_slot[host] = max(_next_slot.get(host, 0.0), _paused[host])
            return True
        note_refused_by(host)
        left, place = [host], place_of(host)
        if place != host and not known:
            _refused_in_a_row[place] = _refused_in_a_row.get(place, 0) + 1
            left += [place] if _refused_in_a_row[place] >= REFUSED_IN_A_ROW else []
        until = time.time() + min(max(ASK_AGAIN_AFTER, wait or 0.0), A_DAY)
        for name in left:
            _left[name] = time.monotonic()
            _not_before[name] = max(until, _not_before.get(name, 0.0))
    _keep_rests(left, until)
    for name in left if not known else ():
        _log.warning("%s asked for fewer requests, so it is left alone for now", name)
    return False


def note_answer(url: str) -> None:
    """Note that an address gave a page, so its place does not refuse everyone."""
    with _pace_lock:
        _refused_in_a_row.pop(place_of(urllib.parse.urlsplit(url).netloc.lower()), None)
