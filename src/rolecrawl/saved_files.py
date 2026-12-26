"""The files that rolecrawl keeps for itself: the folders they are in, and how each is read and saved.

A run, the watcher and an add can change the same ones at the same time (SHARED_STATE). One lock guards those, so no
program loses what another has saved.
"""

from __future__ import annotations

import copy
import errno
import json
import logging
import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager, suppress
from datetime import date
from pathlib import Path
from typing import Any

from . import files, listings, ui

_log = logging.getLogger(__name__)

# The project folder holds only the code and the files that ship with it. Everything the pipeline
# writes for you goes in the folders files.app_dir gives: the XDG Base Directory folders on Linux and
# macOS, Microsoft's known folders on Windows. So deleting or updating the project never touches it
# (see docs/files.md, "Where your files live"). On Linux and macOS:
#   files.user_dir()  ~/.config/rolecrawl       your settings and your copies of shipped files
#   DATA              ~/.local/share/rolecrawl  what's worth backing up: your boards, the AI's verdicts
#   STATE             ~/.local/state/rolecrawl  history between runs: seen adverts, fingerprints, logs
#   CACHE             ~/.cache/rolecrawl        anything a run can fetch again: listings, the registry
ROOT = files.ROOT
DATA = files.app_dir("data")
STATE = files.app_dir("state")
CACHE = files.app_dir("cache")
REVIEWS = DATA / "reviews"  # <date>_reviewed.json: the AI's verdicts, kept for calibration
BACKUPS = DATA / "backups"
LOGS = STATE / "logs"  # pipeline.log and discover.log
LISTINGS = CACHE / "listings"  # <date>_listings.json and _discards.jsonl, deleted after keep_run_files_days
# Which folder each saved file belongs in; anything not named here is state.
SAVED_IN = {
    "companies.json": DATA,
    "market_pay.json": DATA,
    "registry.json": CACHE,  # the career-ops registry, downloaded again weekly
}


def saved(name: str) -> Path:
    """Where a saved file lives: DATA, STATE or CACHE, as SAVED_IN says."""
    return SAVED_IN.get(name, STATE) / name


class DamagedError(ValueError):
    """A saved file that cannot be read: `what` is wrong, and the `fix`. `short` names no folder of yours, for an alert.

    `where` is the place of the damage, or its cause, when that is known, such as " on line 3".
    """

    def __init__(self, path: Path, where: str = "") -> None:
        lost = LOST_WITHOUT.get(path.name, "rolecrawl makes a new one")
        self.what = f"{ui.short(path)} is damaged{where} and cannot be read"
        or_put = "Correct it there, or put" if where else "Put"
        self.fix = f"{or_put} back a copy of it if you have one. If not, delete it: {lost}."
        super().__init__(f"{self.what}, so this stopped. {self.fix}")
        self.short = f"{path.name} is damaged and cannot be read."
        self.summary = f"{self.short} Status.md says what to do."


# What a saved file's loss means, for the ones where that costs something.
LOST_WITHOUT = {
    "seen.json": "the next run then has the AI rate adverts again that it has rated before",
    "fingerprints.json": "adverts that were edited since they were rated are then noticed from the next run on",
    "usage.json": "today's calls and this month's cost are then counted from 0",
    "companies.json": "the job boards that your runs found are then looked for again",
}

# What a site said, and says again when it is asked
FETCHED_AGAIN = frozenset({"market_pay.json", "registry.json", "rests.json", "robots.json"})


def load_state(name: str, default: Any) -> Any:
    """Read a saved file, or return `default` if it doesn't exist yet or is a damaged one of FETCHED_AGAIN.

    Any other that is damaged stops it (DamagedError).
    """
    p = saved(name)
    if not p.exists():
        return default
    try:
        found = json.loads(files.read_text(p))
    except (ValueError, RecursionError) as e:
        if name not in FETCHED_AGAIN:
            where = ""
            if name == "companies.json":  # which people edit by hand
                if isinstance(e, json.JSONDecodeError):
                    where = f" on line {e.lineno}"
                elif isinstance(e, UnicodeDecodeError):
                    where = ", as it is not saved as UTF-8,"
            raise DamagedError(p, where) from e
        found = None
    if default is None or isinstance(found, type(default)):
        return found
    if name not in FETCHED_AGAIN:  # in another form than rolecrawl's, such as null, from another tool
        raise DamagedError(p)
    _log.warning("%s is damaged, so it is started again", name)
    return default


def save_state(name: str, value: Any, private: bool = False) -> None:
    """Write a saved file through a temporary file and a rename, so a crash of rolecrawl can't corrupt it.

    A file that a run, the watcher and an add all change (SHARED_STATE) goes through update_state instead.
    `private`: only you can read it.
    """
    files.write_whole(saved(name), json.dumps(value, ensure_ascii=False, indent=1), private)


def read_reviews(path: Path) -> list[listings.Job]:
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
        "rests.json",
        "bin.json",
        "cards.json",
        "notices.json",
    }
)
# Every file that rolecrawl saves in those folders. Any other there is yours, such as a copy that you made of one.
OURS = frozenset(
    {
        *SHARED_STATE,
        *SAVED_IN,
        "board_only.json",
        "cv.json",
        "direct_misses.json",
        "discover_last.json",
        "feeds.json",
        "init_answers.json",
        "missing.json",
        "older-notes.json",
        "registry_status.json",
        "source_health.json",
        "status.json",
        "watch.json",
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


def today() -> str:
    """Today's date as YYYY-MM-DD."""
    return date.today().isoformat()
