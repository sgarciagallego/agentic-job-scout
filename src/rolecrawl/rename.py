"""Rename in your notes the statuses a major release renamed: in 5.0.0, Generate becomes To draft.

Offered by `rolecrawl init`, which lists what will change and asks first (decision 0012, section 16).
Until it is done, every other command stops, and the watcher waits without acting on a card: a card
at Generate would otherwise sit in a column the board no longer has, and never be drafted.

What it changes, and nothing else:

- each role's Index.md whose `status` is exactly an old name, one note at a time, through
  draft.set_status(..., only_from=<old name>). That reads the note again just before writing, and
  changes the status line alone, so a card you moved meanwhile stays where you put it;
- the tracker's views (the base file, the CSS snippet and .obsidian/types.json), which tracker.py
  writes again, when the base file or the snippet still names an old status.

Before anything changes, the Roles folder and those three files are copied to
backups/rename-statuses-<date>-<time>/ in your data folder. Running it again changes only what is
still left, after a backup of its own, so an interrupted run is finished by the next.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import files, names, roles, tracker
from .common import BACKUPS, Config, config
from .liveness import frontmatter

# Set by init on the commands it starts, migrate and tracker, so they run while the rename waits for init.
FROM_INIT = "ROLECRAWL_FROM_INIT"


def message() -> str:
    """What every command but init says while a note still has an old status: what to run, and that it asks."""
    renames = " and ".join(f"the {old} column to {new}" for old, new in names.RENAMED.items())
    return f"Run {files.program()} init to rename {renames} (it backs up first and asks)."


def old_status(index: Path) -> str:
    """The note's status when it is a renamed one, else "". A note that cannot be read is left to the reader that needs it."""
    try:
        text = index.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return ""
    status = frontmatter(text, "status")
    return status if status in names.RENAMED else ""


def pending(cfg: Config) -> list[Path]:
    """Each role's Index.md whose status is one a major release renamed, by folder name."""
    if not cfg["roles_dir"].is_dir():
        return []
    return [index for index in roles.index_notes(cfg) if old_status(index)]


def pending_now() -> bool:
    """Whether any note still needs renaming, for the check before each command. False when there are no settings yet."""
    try:
        return bool(pending(config()))
    except SystemExit:
        return False


def old_board(cfg: Config) -> bool:
    """Whether the base file or the CSS snippet still names a renamed status, as an earlier version wrote them."""
    base, css, _ = tracker.paths(cfg)
    olds = names.RENAMED
    try:
        return (base.is_file() and any(json.dumps(old) in base.read_text(encoding="utf-8") for old in olds)) or (
            css.is_file() and any(names.status_class(old) in css.read_text(encoding="utf-8") for old in olds)
        )
    except (OSError, ValueError):
        return False


def backup(cfg: Config) -> Path:
    """Copy the Roles folder and the tracker's views into a new folder in backups/, never over an earlier one."""
    files.make_dir(BACKUPS)
    stamp = f"rename-statuses-{datetime.now():%Y-%m-%d-%H%M%S}"
    kept, n = BACKUPS / stamp, 1
    while kept.exists():  # a second run in the same second keeps the first copy
        n += 1
        kept = BACKUPS / f"{stamp}-{n}"
    files.make_dir(kept)
    if cfg["roles_dir"].is_dir():
        shutil.copytree(cfg["roles_dir"], kept / cfg["roles_dir"].name)
    for path in tracker.paths(cfg):
        if path.is_file():
            shutil.copy2(path, kept / path.name)
    return kept


@dataclass
class Done:
    """What apply did: where the copy is, the notes renamed, those left as they were, and whether the views were rewritten."""

    backup: Path | None = None
    renamed: list[Path] = field(default_factory=list)
    left: list[Path] = field(default_factory=list)
    board: bool = False


def apply(cfg: Config) -> Done:
    """Back up, then rename each listed note's status and rewrite the tracker's views. Nothing to do: no backup.

    A note is renamed only if its status is still the old name when it is written. One you moved,
    or that moved or went meanwhile, is left as it is and listed in `left`.
    """
    todo, board = pending(cfg), old_board(cfg)
    if not (todo or board):
        return Done()
    done = Done(backup=backup(cfg))
    from .draft import set_status  # here: the check before each command imports this module, and needs none of draft

    for index in todo:
        old = old_status(index)
        try:
            changed = bool(old) and set_status(index, names.RENAMED[old], only_from=old)
        except FileNotFoundError:
            changed = False
        (done.renamed if changed else done.left).append(index)
    if board:
        tracker.write(cfg)
        done.board = True
    return done
