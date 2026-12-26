"""Writes a note, or other text in the vault. The text is saved first, so a note left cut short can be made whole."""

from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import files, saved_files, yaml_text

_log = logging.getLogger("rolecrawl.common")  # the name that its lines have in the logs

# In STATE: the text of each note being written, and the text it replaces, for as long as the write takes (decision
# 0023). It is a role's private text, so only you can read it.
WRITING = "writing"


@dataclass
class _Saved:
    """A note's saved text: where the note is, the text it had (None for a new note), and the text it is to have."""

    note: Path
    old: bytes | None
    new: bytes

    def kept(self) -> dict[str, str | None]:
        """The same, as JSON can hold it."""
        old = None if self.old is None else self.old.decode("utf-8", "surrogateescape")
        return {"note": str(self.note), "old": old, "new": self.new.decode("utf-8")}

    @classmethod
    def read(cls, path: Path) -> _Saved | None:
        """The saved text in `path`, or None when it is damaged."""
        try:
            return cls._of(json.loads(path.read_bytes()))
        except (ValueError, RecursionError):
            return None

    @classmethod
    def read_together(cls, path: Path) -> list[_Saved]:
        """The saved texts that write_together put in `path`, or none when it is damaged."""
        try:
            found = [cls._of(saved) for saved in json.loads(path.read_bytes())["together"]]
        except (ValueError, TypeError, KeyError, RecursionError):
            return []
        whole = [saved for saved in found if saved]
        return whole if len(whole) == len(found) else []

    @classmethod
    def _of(cls, saved: Any) -> _Saved | None:
        try:
            note, old, new = Path(saved["note"]), saved["old"], saved["new"].encode("utf-8")
            old = None if old is None else old.encode("utf-8", "surrogateescape")
        except (ValueError, TypeError, KeyError, AttributeError):
            return None
        return cls(note, old, new) if note.is_absolute() and "\0" not in str(note) else None

    def cut(self, now: bytes) -> bool:
        """Whether `now` is what a write that was cut off leaves: nothing, or the start of either text.

        However old it is: every word in it stands in the saved text, so finishing it loses none. NULs at the end are left out, as a file system can put them there when the power goes.
        """
        left = now.rstrip(b"\0")
        return now not in (self.old, self.new) and (self.new.startswith(left) or (self.old or b"").startswith(left))


def _saved_text(note: Path) -> Path:
    """Where the text of a note is saved while the note is written."""
    return saved_files.STATE / WRITING / f"{hashlib.sha256(os.fsencode(note.absolute())).hexdigest()[:32]}.json"


TOGETHER = ".together.json"  # what the file with the texts of several notes ends in
ANY: Any = object()  # for `was`: whatever the note holds


def write_note(path: Path, text: str, was: bytes | None = ANY) -> None:
    """Write a note, or any other file in the vault, so that a write that fails or is cut off loses nothing (decision 0023).

    Writing in place empties the note first. So its text is saved in the state folder before the note is touched. A
    write that fails puts the old text back. One cut off by a stopped program is finished by unfinished_notes.finish_writes.

    `was` is what the note held when `text` was worked out from it. When it holds something else by now, nothing is
    written, and NoteChangedError says so.
    """
    new = text.encode("utf-8")  # text that UTF-8 cannot hold stops here, with nothing touched
    with saved_files.note_lock():
        old = path.read_bytes() if path.exists() else None
        copy = _saved_text(path)
        if copy.exists() and (left := _Saved.read(copy)) and old not in (left.old, left.new):
            # The caller read a note that was cut off, so its text lacks what the saved one has.
            raise OSError(
                errno.EBUSY, "an earlier write of this note was cut off, and has to be finished first", str(path)
            )
        files.write_private(copy, json.dumps(_Saved(path.absolute(), old, new).kept()))
        # As late as can be: saving the copy takes milliseconds, and a save by you or a sync tool fits in them.
        if was is not ANY and (path.read_bytes() if path.exists() else None) != was:
            _forget(copy)
            raise NoteChangedError(path)
        try:
            files.write_text(path, text, flush=True)
        except BaseException as e:  # Ctrl+C too
            # Not found: the note's folder moved at that moment, so nothing was opened and nothing emptied.
            if isinstance(e, FileNotFoundError) or _undone(path, old):
                _forget(copy)
            else:
                _log.error("%s may be cut short: the disk refused its text back. rolecrawl will write it again", path)
            raise
        _forget(copy)


def write_together(notes: Sequence[tuple[Path, str, bytes | None]]) -> None:
    """Write several notes of a role so that all of them have their new text or none does, whatever stops it.

    Each is a note, its new text, and what it held when that was worked out: None for one to be made. When any holds
    something else by now, nothing is written, and NoteChangedError names it. As in write_note, the texts are saved
    first, here in one file. So a write that fails puts back the notes before it, and unfinished_notes writes the rest
    when the program was stopped. Hold locked() from reading the notes to the end of this.

    You can save one of them while the others are written. So each is compared once more just before its own write,
    and before it is put back: one that you saved keeps what you wrote, and the others go back as after a failed write.
    """
    all_of = [_Saved(path.absolute(), was, text.encode("utf-8")) for path, text, was in notes]
    copy = _saved_text(notes[0][0]).with_suffix(TOGETHER)
    files.write_private(copy, json.dumps({"together": [saved.kept() for saved in all_of]}))
    try:  # as late as can be, as in write_note
        if changed := [saved.note for saved in all_of if _held(saved.note) != saved.old]:
            raise NoteChangedError(changed[0])
    except OSError:
        _forget(copy)
        raise
    touched: list[_Saved] = []
    try:
        for saved in all_of:
            if _held(saved.note) != saved.old:
                raise NoteChangedError(saved.note)
            touched.append(saved)
            files.write_text(saved.note, saved.new.decode("utf-8"), flush=True)
    except BaseException:  # Ctrl+C too
        back = [_taken_back(saved) for saved in touched]
        if all(back):
            _forget(copy)
        else:
            _log.error(
                "%s may be cut short: the disk refused its text back. rolecrawl will write it again", notes[0][0]
            )
        raise
    _forget(copy)


def _taken_back(saved: _Saved) -> bool:
    """Leave a note as it was before write_together, unless you saved it since. Whether it needs nothing more."""
    try:
        now = _held(saved.note)
    except OSError:
        return False
    if now in (saved.old, saved.new) or (now is not None and saved.cut(now)):
        return _undone(saved.note, saved.old)
    _log.warning("%s was saved while rolecrawl wrote it, so it keeps what was saved", saved.note)
    return True


def _held(note: Path) -> bytes | None:
    return note.read_bytes() if note.exists() else None


class NoteChangedError(OSError):
    """Somebody saved the note between rolecrawl reading it and writing it, so it was left as it is."""

    def __init__(self, path: Path) -> None:
        super().__init__(errno.EBUSY, "another program keeps changing this note", str(path))


CHANGE_TRIES = 5  # each takes milliseconds, so more than one save in that time is no person typing


def change_note(path: Path, change: Callable[[str], str], make: bool = False) -> bool:
    """Read a note, apply `change` to its text, and write what comes back unless it is the same. Whether it was written.

    You or a sync tool can save the note while its new text is worked out. Then it is read and changed again, so what
    was typed is never written over. So `change` can be called more than once, and only computes. A note that is not
    there raises FileNotFoundError, or with `make` starts from "".
    """
    # from reading the note to writing it, so no other change rolecrawl makes to it is lost
    with saved_files.note_lock():
        for left in reversed(range(CHANGE_TRIES)):
            was = None if make and not path.exists() else path.read_bytes()
            old = "" if was is None else files.note_text(path)
            new = change(old)
            if was is not None and new == old:  # every write is a new revision for a sync tool
                return False
            try:
                write_note(path, new, was)
                return True
            except NoteChangedError:
                if not left:
                    raise
    return False


def change_field(note: Path, field: str, value: str | bool) -> None:
    """Set one property in a note as it is now, so no other change to it is lost."""
    change_note(note, lambda text: yaml_text.set_field(text, field, value))


def _undone(path: Path, old: bytes | None) -> bool:
    """Leave a note as it was before a write that failed. Whether that worked."""
    if old is not None:
        return files.put_back(path, old)
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return False
    return True


def _forget(copy: Path) -> None:
    """Remove a saved text. One that cannot be removed is found again by unfinished_notes, and does no harm."""
    with suppress(OSError):
        copy.unlink(missing_ok=True)
