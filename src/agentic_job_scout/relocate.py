"""Move what older versions saved in the project's state/ and runs/ folders to the XDG folders.

`./scout init` shows the plan and asks first. Each file goes where a current run would write it
(common.SAVED_IN, REVIEWS, LISTINGS, LOGS, BACKUPS). A file is never written over: when the new
place already has one, the old file stays where it is and is listed, to sort out by hand. The old
folders are removed only once they're empty, so running it again does nothing.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import files
from .common import BACKUPS, LISTINGS, LOGS, REVIEWS, ROOT, STATE, saved

OLD_STATE = ROOT / "state"
OLD_RUNS = ROOT / "runs"


def destination(old: Path) -> Path:
    """Where a file from the old state/ or runs/ folder belongs now."""
    if old.is_relative_to(OLD_STATE / "backups"):
        return BACKUPS / old.relative_to(OLD_STATE / "backups")
    if old.parent == OLD_STATE:
        return saved(old.name)
    if old.name.endswith("_reviewed.json"):
        return REVIEWS / old.name
    if old.name.endswith(("_listings.json", "_discards.jsonl")):
        return LISTINGS / old.name
    if old.suffix == ".log":
        return LOGS / old.name
    return STATE / "from-older-version" / old.relative_to(ROOT)  # anything unexpected, kept


def plan() -> list[tuple[Path, Path]]:
    """Each old file and where it goes, leaving out half-written temporary files."""
    old = [p for folder in (OLD_STATE, OLD_RUNS) if folder.is_dir() for p in sorted(folder.rglob("*")) if p.is_file()]
    return [(p, destination(p)) for p in old if not (p.name.startswith(".") and p.name.endswith(".tmp"))]


def pending() -> bool:
    """Whether anything is still in the old folders."""
    return bool(plan())


def move() -> tuple[list[tuple[Path, Path]], list[tuple[Path, Path]]]:
    """Move every file that has nowhere to clash. Returns (moved, left because the new place has one)."""
    moved, clashes = [], []
    for old, new in plan():
        if new.exists():
            clashes.append((old, new))
            continue
        files.make_dir(new.parent)
        shutil.move(old, new)  # a rename on the same drive; a copy then delete across drives
        moved.append((old, new))
    for folder in (OLD_STATE, OLD_RUNS):
        remove_empty(folder)
    return moved, clashes


def remove_empty(folder: Path) -> None:
    """Remove a folder and its subfolders, but only those left empty (and stray .tmp files)."""
    if not folder.is_dir():
        return
    for p in sorted(folder.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if p.is_file() and p.name.startswith(".") and p.name.endswith(".tmp"):
            p.unlink()
        elif p.is_dir() and not any(p.iterdir()):
            p.rmdir()
    if not any(folder.iterdir()):
        folder.rmdir()


def summary(pairs: list[tuple[Path, Path]]) -> list[str]:
    """How many files go to each folder, one line each."""
    counts: dict[Path, int] = {}
    for _, new in pairs:
        top = next((f for f in (REVIEWS, LISTINGS, LOGS, BACKUPS) if f == new.parent or f in new.parents), new.parent)
        counts[top] = counts.get(top, 0) + 1
    return [f"{n:>5} file{'s' if n > 1 else ' '} to {folder}" for folder, n in sorted(counts.items())]
