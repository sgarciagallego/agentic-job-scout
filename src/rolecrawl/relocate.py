"""Move what older versions saved to where this version looks for it.

Two moves, both offered by `./rolecrawl init`, which shows the plan and asks first:
- the XDG folders named agentic-job-scout, from before the project was renamed, to rolecrawl;
- the project's own state/ and runs/ folders, from before the XDG folders, to those.

For the XDG folders: a folder with no new one yet is renamed whole. Otherwise its files move one
by one, and a file the new folder already has stays where it is and is listed.

For state/ and runs/: Each file goes where a current run would write it
(saved_files.SAVED_IN, REVIEWS, LISTINGS, LOGS, BACKUPS). A file is never written over: when the new
place already has one, the old file stays where it is and is listed, to sort out by hand. The old
folders are removed only once they're empty, so running it again does nothing.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import files
from .common import saved
from .saved_files import BACKUPS, LISTINGS, LOGS, REVIEWS, ROOT, STATE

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


def renamed() -> list[tuple[Path, Path]]:
    """Each XDG folder still under the old name, and its new name."""
    bases = [files.xdg(variable, default) for variable, default in files.XDG_BASES]
    return [(base / files.OLD_APP, base / files.APP) for base in bases if (base / files.OLD_APP).is_dir()]


def rename() -> tuple[list[tuple[Path, Path]], list[tuple[Path, Path]]]:
    """Move the old-named XDG folders. Returns (folders moved, files left because the new folder has one)."""
    moved, clashes = [], []
    for old, new in renamed():
        if not new.exists():
            old.rename(new)  # same parent folder, so one rename keeps every file and its permissions
            moved.append((old, new))
            continue
        for path in sorted(p for p in old.rglob("*") if p.is_file()):
            target = new / path.relative_to(old)
            if target.exists():
                clashes.append((path, target))
                continue
            files.make_dir(target.parent)
            shutil.move(path, target)
        remove_empty(old)
        moved.append((old, new))
    return moved, clashes


def plan() -> list[tuple[Path, Path]]:
    """Each old file and where it goes, leaving out half-written temporary files."""
    old = [p for folder in (OLD_STATE, OLD_RUNS) if folder.is_dir() for p in sorted(folder.rglob("*")) if p.is_file()]
    return [(p, destination(p)) for p in old if not (p.name.startswith(".") and p.name.endswith(".tmp"))]


def pending() -> bool:
    """Whether anything is still in the old folders."""
    return bool(renamed() or plan())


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
