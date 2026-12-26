"""Rename in your notes the statuses a major release renamed: in 5.0.0, Generate becomes To draft.

Offered by `rolecrawl init`, which lists what will change and asks first (decision 0009).
Until it is done (pending_step), every other command stops, and the watcher waits without acting on a
card. Once it is done, a card at an old name comes from a device that has not synced the new board, and
the watcher repairs it (watch.Watcher.repair): one drag on such a device never stops the runs.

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
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import files, names, roles, tracker
from .saved_files import BACKUPS, load_state, note_lock, save_state
from .settings_file import Config, config
from .yaml_text import frontmatter

# Set by init on the commands it starts, migrate and tracker, so they run while the rename waits for init.
FROM_INIT = "ROLECRAWL_FROM_INIT"


def message() -> str:
    """What every command but init says while a note still has an old status: what to run, and that it asks."""
    renames = " and ".join(f"the {old} column to {new}" for old, new in names.RENAMED.items())
    return f"Run {files.program()} init to rename {renames} (it backs up first and asks)."


def old_status(index: Path, skip_cloud: bool = False) -> str:
    """The note's status when it is a renamed one, else "". A note that cannot be read is left to the reader that needs it.

    One only in the cloud is read through files.read_note, so it is downloaded or stops, naming it. With
    `skip_cloud`, for the watcher's check every minute, it is left unread instead, and counts once downloaded.
    """
    if skip_cloud and files.in_cloud(index):
        return ""
    try:
        text = files.read_note(index)
    except (OSError, ValueError):
        return ""
    except files.InCloud:
        if skip_cloud:  # sent to the cloud between its stat and its read: skipped, as the watcher skips it
            return ""
        raise
    status = frontmatter(text, "status")
    return status if status in names.RENAMED else ""


def pending(cfg: Config, skip_cloud: bool = False) -> list[Path]:
    """Each role's Index.md whose status is one a major release renamed, by folder name. `skip_cloud` as in old_status."""
    if not cfg["roles_dir"].is_dir():
        return []
    return [index for index in roles.index_notes(cfg) if old_status(index, skip_cloud)]


def pending_step(cfg: Config, skip_cloud: bool = False) -> bool:
    """Whether init's rename step is still to do, which stops every other command and holds the watcher.

    The tracker's views mark a vault moved to 5.0.0: while the base file or the CSS snippet names an old
    status, the step is to do. Once they name the new one, it is done, and a card at an old name later
    comes from a device that has not synced them yet: the watcher repairs it, and nothing stops. A vault
    whose views name neither, or that has none, has no such mark: there the step is to do while any
    note has an old status. Only that case reads the notes.
    """
    return old_board(cfg) or (not new_board(cfg) and bool(pending(cfg, skip_cloud)))


def pending_now() -> bool:
    """pending_step for the settings, for the check before each command. False when there are no settings yet."""
    try:
        return pending_step(config())
    except files.InCloud:  # a note to check that the system will not download: the command stops, naming it
        raise
    except (OSError, SystemExit):  # a vault that cannot be read: the command's own check says so
        return False


def views_name(cfg: Config, statuses: Iterable[str]) -> bool:
    """Whether the base file names one of `statuses` as a column, or the CSS snippet gives one a colour."""
    base, css, _ = tracker.paths(cfg)
    statuses = list(statuses)
    try:
        return (base.is_file() and any(json.dumps(s) in base.read_text(encoding="utf-8") for s in statuses)) or (
            css.is_file() and any(names.status_class(s) in css.read_text(encoding="utf-8") for s in statuses)
        )
    except (OSError, ValueError):
        return False


def old_board(cfg: Config) -> bool:
    """Whether the base file or the CSS snippet still names a renamed status, as an earlier version wrote them."""
    return views_name(cfg, names.RENAMED)


def new_board(cfg: Config) -> bool:
    """Whether the base file or the CSS snippet names a status by its new name, as this version writes them."""
    return views_name(cfg, names.RENAMED.values())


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
    if done.renamed:  # so the watcher never drafts one twice if a device writes the old name again
        moved = {roles.name_of(index): "" for index in done.renamed}
        with note_lock():  # from reading it to writing it, so nothing a watcher that runs saves in between is lost
            state = load_state("watch.json", {})
            save_state("watch.json", state | {"from_old": dict(state.get("from_old", {})) | moved})
    if board:
        tracker.write(cfg)
        done.board = True
    return done
