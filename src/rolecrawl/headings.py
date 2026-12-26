"""Take out of existing notes the title headings rolecrawl wrote before 5.1.0 (decision 0018).

Offered by `rolecrawl init`, once, and never needed: nothing reads a title, and no command waits for this.
Obsidian shows a note's file name above it, so the heading said the same twice.

A heading goes only when it is the first line after the properties, and is character for character the line
rolecrawl gave that note, rebuilt from the role's own company, title and folder, or the run's date. That line
and one blank line after it go. Every other byte stays, My notes and the Log included.

apply() makes the changes init has for existing notes, this one and those of properties.py: each note is copied
first, and written once with all of them.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import binned, cards, files, names, roles
from .draft import work_name
from .index_note import Role
from .saved_files import BACKUPS, StateBusyError, locked
from .settings_file import Config
from .vault_files import NoteChangedError, write_note
from .watch import SETTLE, last_look
from .work_marks import work_on

Change = Callable[[Config, Path, str], str]  # a note's text as one of init's changes leaves it

# Named by the date alone, or by the date and time the run started (publish.new_run_note).
RUN_NOTE = re.compile(r"\d{4}-\d{2}-\d{2}(?:-\d{4}(?:\d{2})?)?")


def notes(cfg: Config) -> list[Path]:
    """Every note that may hold a title rolecrawl wrote: each role's first four, archived ones too, and the run notes.

    Preparation came after the titles and the tags had gone, so it never had either.
    """
    first = [note for note in roles.NOTES if note != roles.PREPARATION]
    found = [index.parent / f"{note}.md" for index in roles.index_notes(cfg, archived=True) for note in first]
    # By stem: with ".md" on, a note named by its date alone would come after the timed ones of that day.
    runs = sorted((p for p in cfg["runs_dir"].glob("*.md") if RUN_NOTE.fullmatch(p.stem)), key=lambda p: p.stem)
    return [p for p in [*found, *runs] if p.is_file()]


def title_of(cfg: Config, note: Path) -> str:
    """The title line rolecrawl gave this note, or "" when its role's Index no longer says enough to tell."""
    if note.parent == cfg["runs_dir"]:
        return f"# Job search run, {note.stem}"
    if note.stem == roles.APPLICATION:
        return f"# {note.parent.name}: application"
    index = note.parent / f"{roles.INDEX}.md"
    role = Role(index, False, files.read_note(index))
    company, title = role.value("company"), role.value("role")
    if note.stem == roles.COMPANY:
        return f"# {roles.inline(company)}" if company else ""
    return roles.title_line(company, title) if company and title else ""


def being_drafted(cfg: Config, note: Path) -> bool:
    """Whether the note's role is in Drafting, or a program is at work on it wherever its card is.

    The watcher tells a stopped draft by when its Index last changed.
    """
    if note.parent == cfg["runs_dir"]:
        return False
    if work_on(work_name(note.parent)) == "going":
        return True
    index = note.parent / f"{roles.INDEX}.md"
    return Role(index, False, files.read_note(index)).get("status") == names.DRAFTING


def find(cfg: Config) -> tuple[list[Path], list[Path], list[Path]]:
    """The notes that open with rolecrawl's title, those that open with another, and those only in the cloud, unread."""
    ours, others, cloud = [], [], []
    for note in notes(cfg):
        if files.in_cloud(note) or files.in_cloud(note.parent / f"{roles.INDEX}.md"):
            cloud.append(note)
            continue
        try:
            text = text_of(note.read_bytes())
            title = title_of(cfg, note)
        except (OSError, ValueError):  # gone since the folder was listed, or not text: nothing of ours to take out
            continue
        if title and roles.without_title(text, title) != text:
            ours.append(note)
        elif roles.first_title(text):
            others.append(note)
    return ours, others, cloud


def title_out(cfg: Config, note: Path, text: str) -> str:
    """A note's text without the title rolecrawl gave it."""
    title = title_of(cfg, note)
    return roles.without_title(text, title) if title else text


def as_read(text: str) -> str:
    """A note's text as the watcher reads it (files.note_text): a line saved on Windows ends as any other."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def text_of(raw: bytes) -> str:
    """A note's text with its line endings as they are, so what is written back differs only by what was taken out."""
    return raw.decode("utf-8")


@dataclass
class Done:
    """What apply did: where the copies are, the notes changed, and those left for the next init."""

    backup: Path
    changed: list[Path] = field(default_factory=list)
    left: list[Path] = field(default_factory=list)


class DiskError(Exception):
    """A copy or a note could not be written, so the changes stopped there and no further note was changed."""

    def __init__(self, note: Path | None, kept: Path | None, whole: bool, why: OSError) -> None:
        super().__init__(f"{note or BACKUPS}: {why}")  # no note: the folder for the copies could not be made
        self.note, self.kept, self.whole, self.why = note, kept, whole, why  # kept: its copy; whole: note as it was
        self.changed = 0  # how many notes were changed before it


def apply(cfg: Config, todo: list[Path], changes: Sequence[Change] = (title_out,)) -> Done:
    """Copy each note into backups/, then write it with `changes` made, one note at a time.

    Each is changed under the state lock the watcher and the runs write notes under, from the text it has then.
    One changed in the last few seconds, or while it was copied, or whose role is being drafted, is left.
    A write that fails, as on a full disk, stops it all with DiskError: the next note would fail the same way.
    """
    stamp = f"change-notes-{datetime.now():%Y-%m-%d-%H%M%S}"
    backup, n = BACKUPS / stamp, 1
    try:
        while backup.exists():  # a second run in the same second keeps the first copies
            n += 1
            backup = BACKUPS / f"{stamp}-{n}"
        done = Done(files.make_dir(backup))
    except OSError as e:
        raise DiskError(None, None, True, e) from e
    for i, note in enumerate(todo):
        try:
            with locked():
                changed = rewrite(cfg, note, backup, changes)
        except StateBusyError:  # each of the rest would wait as long: all are for the next init
            done.left += todo[i:]
            break
        except DiskError as e:
            e.changed = len(done.changed)
            raise
        except (OSError, ValueError):  # moved or archived meanwhile: found at its new place by the next init
            changed = False
        (done.changed if changed else done.left).append(note)
    return done


def unchanged(note: Path, before: bytes) -> bool:
    try:
        return note.read_bytes() == before
    except OSError:
        return False


def is_kept(cfg: Config, note: Path, text: str, saved: float) -> bool:
    """Keep what is known of a card before its Index note, with this text, gets a new time. False when it has to wait."""
    name, places = roles.name_of(note), (cfg["roles_dir"], roles.archive_dir(cfg))
    cards.met(name, text)
    if cards.known(name) is None:  # you may have renamed the role's folder since the watcher last looked
        was = cards.once_called(cards.advert_in(text), lambda name: any((place / name).exists() for place in places))
        if was and work_on(work_name(Path(was))) == "going":
            return False
        if was:
            cards.carry(was, name)
    return cards.before_a_rewrite(name, text, saved, last_look(), lambda: binned.was_sent(cfg, name, text))


def rewrite(cfg: Config, note: Path, backup: Path, changes: Sequence[Change]) -> bool:
    """Copy one note to `backup` and write it with `changes` made. False, and nothing written, if it is in use."""
    saved = note.stat().st_mtime
    if time.time() - saved < SETTLE or being_drafted(cfg, note):
        return False
    before = note.read_bytes()
    after = text = text_of(before)
    for change in changes:
        after = change(cfg, note, after)
    if after == text:
        return False
    kept = backup / note.relative_to(cfg["tracker_dir"])
    try:
        files.make_dir(kept.parent)
        kept.write_bytes(before)
    except OSError as e:
        raise DiskError(note, None, True, e) from e
    if note.read_bytes() != before:  # Obsidian or a sync tool wrote it while it was copied: theirs wins
        return False
    is_card = note.stem == roles.INDEX and note.parent.parent == cfg["roles_dir"]
    if is_card and not is_kept(cfg, note, as_read(text), saved):
        return False
    try:
        write_note(note, after, before)
    except NoteChangedError:  # you saved it in the meantime: yours wins
        return False
    except FileNotFoundError:  # its folder moved at that moment, so nothing was written
        raise
    except OSError as e:  # write_note has put the text back, unless the disk refused that too
        raise DiskError(note, kept, unchanged(note, before), e) from e
    if is_card:
        cards.after_a_rewrite(roles.name_of(note), as_read(after), note.stat().st_mtime)
    return True
