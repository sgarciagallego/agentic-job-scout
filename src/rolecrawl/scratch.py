"""Temporary folders for what must not stay on the disk, and the removal of those a killed process left.

A folder is in the system's temporary folder, readable by you alone, and gone when the work in it ends. A
process that is killed, or stopped by systemd, cannot remove its own. So each folder is locked for as long
as it is used, the system frees the lock however its process ends, and the next command removes each
folder it can lock.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import stat
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from . import saved_files

logger = logging.getLogger(__name__)
# A page being printed, a letter being read by the prose check, and what an AI's program starts in.
PRINT, CHECK, AI = "print", "check", "ai"
# mkdtemp's own names: these and nothing else that starts with rolecrawl-, which could be a folder of yours.
OURS = re.compile(rf"rolecrawl-(?:{PRINT}|{CHECK}|{AI})-[a-z0-9_]{{8}}")
# Up to version 5.1.1 a page was printed in a folder with this name and no lock. A print stops after two minutes.
UNLOCKED = re.compile(r"rolecrawl-render-[a-z0-9_]{8}")
UNLOCKED_AGE = 3600.0  # seconds
LOCK = "in-use"  # the file locked on Windows, where a folder cannot be
# What opens a folder, and never a link to one: 0 on Windows. Read once, as saved_files._take_os_lock is chosen once.
FOLDER = getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)


def _lock(path: Path, make: bool) -> int:
    """Lock a folder without waiting, never through a link. OSError when it is in use, gone or not a folder."""
    if FOLDER:
        fd = os.open(path, os.O_RDONLY | FOLDER)
    else:
        fd = os.open(path / LOCK, os.O_RDWR | (os.O_CREAT if make else 0), 0o600)
    try:
        saved_files._take_os_lock(fd)
        # Removed by another process, or another folder by now: the lock is on something else.
        if FOLDER and not os.path.samestat(os.fstat(fd), os.lstat(path)):
            raise FileNotFoundError(path)
    except BaseException:
        os.close(fd)
        raise
    return fd


@contextmanager
def folder(kind: str) -> Iterator[Path]:
    """A new, private (0700) temporary folder, locked while in use and removed after."""
    while True:
        # An AI's answer is worth more than a folder that something still holds: sweep() removes that one later.
        made = tempfile.TemporaryDirectory(prefix=f"rolecrawl-{kind}-", ignore_cleanup_errors=kind == AI)
        try:
            fd = _lock(Path(made.name), make=True)
            break
        except FileNotFoundError:  # another process, starting at this instant, took it for one left behind
            made.cleanup()
        except OSError as e:
            if e.errno in saved_files._BUSY:  # the same, and it is being removed now
                with suppress(OSError):  # Windows refuses while the other process has the file open
                    made.cleanup()
                continue
            fd = -1  # a disk with no locks: go on without one, and sweep() cannot take it either
            break
    try:
        yield Path(made.name)
    finally:
        if fd >= 0:
            os.close(fd)  # first: Windows removes no open file
        made.cleanup()


def _yours(path: Path) -> bool:
    """Whether this is a real folder, not a link to one, and belongs to you."""
    found = path.lstat()
    return stat.S_ISDIR(found.st_mode) and (not hasattr(os, "getuid") or found.st_uid == os.getuid())


def _old(path: Path) -> bool:
    """Whether no print can still be using an unlocked folder. One dated in the future was made before the clock changed."""
    age = time.time() - path.lstat().st_mtime
    return age > UNLOCKED_AGE or age < -60


def sweep() -> int:
    """Remove the folders of yours that a stopped process left behind. Returns how many. Never raises OSError."""
    removed = 0
    try:
        names = [e.name for e in os.scandir(tempfile.gettempdir()) if e.name.startswith("rolecrawl-")]
    except OSError:
        return 0
    for name in names:
        path = Path(tempfile.gettempdir()) / name
        with suppress(OSError):  # gone, in use or not yours to remove: the next start looks again
            if OURS.fullmatch(name) and _yours(path):
                fd = _lock(path, make=False)
                try:
                    if not FOLDER:  # Windows removes no open file
                        os.close(fd)
                        fd = -1
                    shutil.rmtree(path)  # follows no link, inside it or in place of it
                finally:
                    if fd >= 0:
                        os.close(fd)
                removed += 1
            elif UNLOCKED.fullmatch(name) and _yours(path) and _old(path):
                shutil.rmtree(path)
                removed += 1
    if removed:
        logger.info("removed %d temporary folders a stopped print or check left behind", removed)
    return removed
