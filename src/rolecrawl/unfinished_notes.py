"""Finishes the writes of notes that a stop or a full disk left half done."""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from . import files, names, notify, roles, saved_files, settings, settings_file, ui, vault_files

_log = logging.getLogger("rolecrawl.common")  # the name that its lines have in the logs
RETRY_AFTER = 60.0  # seconds before a note the disk refused is tried again: each try is a revision for a sync tool
_refused: dict[str, float] = {}  # saved texts that could not be dealt with, by file name, and when


def finish_writes() -> None:
    """Finish each note that a stopped program or a full disk left cut short, from its saved text (decision 0023).

    Every command calls this as it starts, and the watcher at each look. It writes only in the vault config.toml names
    now, and only over a note that is still cut short. A note that somebody changed since, or that has gone, is left
    alone: its text goes to the backups folder, and a warning and an alert name both. While the vault is away, by the
    rule of roles.board_is_there, every text waits: the mount point of a drive has none of its notes. It never raises:
    a saved text it cannot deal with is logged and left for later.
    """
    if not _saved_texts():
        return
    try:
        # Not config(): settings with a mistake elsewhere still name the vault.
        cfg = files.read_toml(settings_file.config_path())
        vault = Path(str(cfg.get("vault") or "")).expanduser()
        if not vault.is_absolute() or not vault.is_dir():  # such as a drive that is not connected: it may come back
            return
        roles.board_is_there(settings.board_in(cfg))
        with saved_files.locked(saved_files.NOTE_LOCK_WAIT):  # another program may be in the middle of a write
            told = [text for copy in _saved_texts() if (text := _finish_or_log(copy, vault))]
    except (OSError, RuntimeError, SystemExit, saved_files.StateBusyError):
        return  # no settings yet, or no lock: the next start tries
    for text in told:  # after the lock, as an alert can wait for the network
        _tell(ui.warn, logging.WARNING, text)
        notify.send(cfg, names.ALERT + names.NOTE_KEPT, names.short(text))


def _saved_texts() -> list[Path]:
    return sorted((saved_files.STATE / vault_files.WRITING).glob("*.json"))


def _tell(show: Callable[[str], object], level: int, text: str) -> None:
    """Say something in the log, or on screen for a command, which has not set its log up yet."""
    if logging.root.handlers or not ui.watched(sys.stderr):
        _log.log(level, "%s", text)
    else:
        show(text)


def _finish_or_log(copy: Path, vault: Path) -> str:
    """_finish, with a text it cannot deal with logged once and left for RETRY_AFTER seconds."""
    if time.monotonic() - _refused.get(copy.name, float("-inf")) < RETRY_AFTER:
        return ""
    try:
        told = (_finish_together if copy.name.endswith(vault_files.TOGETHER) else _finish)(copy, vault)
    except Exception as e:  # noqa: BLE001 - one bad file must never stop a command
        if copy.name not in _refused:
            _tell(ui.warn, logging.WARNING, _waits(copy, e))
            _log.debug("why", exc_info=e)
        _refused[copy.name] = time.monotonic()
        return ""
    _refused.pop(copy.name, None)
    return told


def _waits(copy: Path, e: Exception) -> str:
    """One line for a note that cannot be finished yet, naming it, or its saved text when that cannot be read."""
    saved = None
    with suppress(OSError):
        saved = next(iter(vault_files.Saved.read_together(copy)), None) or vault_files.Saved.read(copy)
    name = f"{saved.note.parent.name}/{saved.note.name}" if saved else ui.short(copy)
    why = getattr(e, "strerror", None) or type(e).__name__
    return (
        f"{name} was being written when rolecrawl stopped, and cannot be finished yet ({why}). Its text is safe, and "
        "rolecrawl tries again at its next start"
    )


def _finish(copy: Path, vault: Path) -> str:
    """Deal with one saved text. Returns what to tell the person, or "" when there is nothing to tell."""
    saved = vault_files.Saved.read(copy)
    if saved is None:  # cut off itself, and it is whole on the disk before its note is touched: so the note is well
        copy.unlink(missing_ok=True)
        return ""
    note, name = saved.note, f"{saved.note.parent.name}/{saved.note.name}"
    if files.in_cloud(note):  # reading it would download it: it waits
        return ""
    target = note.resolve()  # so a link that leads out of the vault is never written through
    if not target.is_relative_to(vault.resolve()):
        return _keep(copy, saved, "is not in your vault now")
    try:
        now = target.read_bytes()
    except (FileNotFoundError, NotADirectoryError):  # deleted or moved since, or stopped before it was made
        return _keep(copy, saved, "is not there now")
    if now not in (saved.old, saved.new):
        if not saved.cut(now):
            return _keep(copy, saved, "has changed since", ", so it was left as it is")
        files.write_text(target, saved.new.decode("utf-8"), flush=True)
        text = "was being written when rolecrawl stopped, and has its full text now"
        if now.strip(b"\0"):
            text += ". If you deleted lines from its end since then, they are back"
        _tell(ui.say, logging.INFO, f"{name} {text}")
    copy.unlink(missing_ok=True)
    return ""


def _finish_together(copy: Path, vault: Path) -> str:
    """The same for the texts of several notes: each that has not its new text yet gets it, so all of them have.

    One that somebody changed since is left as it is, with its new text in the backups folder.
    """
    all_of = vault_files.Saved.read_together(copy)
    if any(files.in_cloud(saved.note) for saved in all_of):
        return ""
    wrote, others = False, []
    for saved in all_of:
        target = saved.note.resolve()
        if not target.is_relative_to(vault.resolve()):
            others.append((saved, "is not in your vault now", ""))
        elif not target.parent.is_dir():  # the role was archived, renamed or deleted since
            others.append((saved, "is not there now", ""))
        elif (now := vault_files.held(target)) == saved.old or (now is not None and saved.cut(now)):
            files.write_text(target, saved.new.decode("utf-8"), flush=True)
            wrote = True
        elif now != saved.new:
            others.append((saved, "has changed since", ", so it was left as it is"))
    if wrote:
        name = all_of[0].note.parent.name
        _tell(ui.say, logging.INFO, f"The notes of {name} were being written when rolecrawl stopped, and are whole now")
    told = [_keep(copy, *other) for other in others]
    copy.unlink(missing_ok=True)
    return told[0] if told else ""


def _keep(copy: Path, saved: vault_files.Saved, now: str, so: str = "") -> names.Reason:
    """Move a saved text to the backups folder, and say where, and what the note is `now`."""
    note, stamp = saved.note, f"{datetime.now():%Y-%m-%d-%H%M%S}"
    name, n = f"{note.parent.name}, {note.stem}"[:90], 0
    while (
        kept := saved_files.BACKUPS
        / "unfinished-notes"
        / files.safe_name(f"{name} {stamp}{n or ''}", suffix=note.suffix)
    ).exists():
        n -= 1
    files.write_private(kept, saved.new.decode("utf-8"))
    copy.unlink(missing_ok=True)
    called = f"{note.parent.name}/{note.name}"
    return names.Reason(
        f"{called} was being written when rolecrawl stopped, and {now}{so}. The full text is in {ui.short(kept)}",
        f"{called} was cut short, and {now}. Its full text is in {ui.short(kept.parent)}/",
    )
