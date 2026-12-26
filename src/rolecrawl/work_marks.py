"""Which work is going on, on this computer, or was cut off: a run, the watcher, a draft of one role."""

from __future__ import annotations

import hashlib
import os
import time
from datetime import datetime
from pathlib import Path

from . import files, names, saved_files

# In STATE: one small file for each draft, and one for the watcher. Its lock says that the work is going on, and the
# system lets go of it however the program ends. What it holds, a 1 and the program's process number, says that the
# work began and has not ended. So a card in Drafting that another computer is working on, which leaves nothing here, is
# never taken for one left behind.
WORKING = "working"


def _work_file(name: str) -> Path:
    return (
        saved_files.STATE / WORKING / f"{hashlib.sha256(name.encode('utf-8', 'surrogateescape')).hexdigest()[:32]}.lock"
    )


def start_work(name: str) -> int | None:
    """Say that this program is at work on `name`, until end_work. None when it, or another program, already is."""
    files.make_dir(saved_files.STATE / WORKING)
    fd = os.open(_work_file(name), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        saved_files._take_os_lock(fd)
        os.ftruncate(fd, 0)  # work cut off left its number here, and it can be longer than this one
        os.write(fd, b"1%d" % os.getpid())
    except OSError as e:
        os.close(fd)
        if e.errno in saved_files._BUSY:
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
        saved_files._give_back_os_lock(fd)
    finally:
        os.close(fd)


def work_on(name: str) -> str:
    """ "going" while a program on this computer is at work on `name`, "cut" when one stopped partway, else ""."""
    try:
        fd = os.open(_work_file(name), os.O_RDWR)
    except FileNotFoundError:
        return ""
    try:
        saved_files._take_os_lock(fd)
        cut = os.fstat(fd).st_size > 0
        saved_files._give_back_os_lock(fd)
    except OSError as e:
        if e.errno in saved_files._BUSY:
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
