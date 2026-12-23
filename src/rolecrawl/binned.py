"""The bin: what rolecrawl takes away waits here for keep_binned_days, then goes for good (decision 0041).

It is in the documents folder: documents_dir, or the tracker's folder when that is not set.

  .bin/
    <the role's folder name>/
      2026-12-23-193500 CV and cover letter/     one for each time something was taken away
        About this.txt                           what it is, why, when it goes, how to put it back
        <the files, under their own names>

put() is the one way in, and empty() the one way out. The watcher and a run call empty() every day, so it
deletes files on someone's own computer by itself. Wherever it is not sure that a file is one put() moved
there, the file stays: a test in tests/test_binned.py holds each such case.
"""

from __future__ import annotations

import errno
import logging
import re
import shutil
import stat
import unicodedata
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from . import common, files, names, roles, ui
from .common import Config
from .liveness import frontmatter

log = logging.getLogger("bin")
NAME = ".bin"
ABOUT = "About this.txt"
KEPT = "Earlier documents"  # in a role's documents folder: what a role you applied for had before a new draft
OLD = ".earlier-drafts"  # where versions before the bin put an earlier draft, for good
DRAFT = "CV and cover letter"  # what a draft is called there
LOOKS = "bin.json"  # in the state folder: the day of the last look, and the roles seen as applied for
STAMP = "%Y-%m-%d-%H%M%S"
_DATED = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{6})(?: .+)?")
# The two lines of About this.txt that empty() reads. The one that names the folder is the last of the file, so a
# file cut short never counts.
_LIST, _FOLDER = "Files:", "Folder: "
_DAY = timedelta(days=1)
NOTHING_MOVED = "Nothing was moved."
DISK_FULL = "The disk is full, so nothing was moved. Free some space first."
# The statuses of a role you applied for: its documents may be the ones the employer has.
SENT = (names.APPLIED, names.INTERVIEWING, names.OFFER, names.REJECTED)


class BinError(Exception):
    """Something could not be moved. Its text says why and what to do, and every file is where it was."""


@dataclass(frozen=True)
class Item:
    """Files that were moved together: the folder they are in, and how long they stay, as a sentence with no stop."""

    folder: Path
    until: str


def now() -> datetime:
    """The computer's date and time, in one place so that a test can set it."""
    return datetime.now()


def folder(cfg: Config) -> Path:
    """Where the bin is. It may not exist yet."""
    return Path(cfg.get("apps_dir") or cfg["tracker_dir"]) / NAME


def where(cfg: Config, path: Path) -> str:
    """A path to show in a note or a file: from the vault's top folder, or from your home folder."""
    vault = Path(cfg["vault"])
    return path.relative_to(vault).as_posix() if path.is_relative_to(vault) else ui.short(path)


# ---------- putting something in ----------


def put(cfg: Config, home: Path, what: str, why: str, old: Sequence[Path]) -> Item:
    """Move files of a role to the bin together, and say there what they are and why they went.

    `home` is the folder of the role they belong in, and are put back to. `what` names them in a few words, such as
    "CV and cover letter", and `why` is a sentence. All of them move or none does. Raises BinError when they
    cannot be moved, and files.PathTooLong before anything is.
    """
    role, when, called = home.name, now(), _names(old)
    until, reason, sure = _until(cfg, when, _clock_is_behind(old, when))
    files.stop_if_too_long(paths(cfg, role, what, list(called.values())), _to_shorten(cfg))
    item = _new_folder([folder(cfg), folder(cfg) / role], files.safe_name(f"{when:{STAMP}} {what}"))
    about = [
        what,
        "",
        f"rolecrawl put these files in the bin on {_said(when.date())} at {when:%H:%M}. {why}",
        "",
        f"{until.replace(' there ', ' here ')}{reason}.",
        "",
        "To put them back, move them to the role's folder. It was this one, and may have moved since:",
        where(cfg, home),
        "Newer files there can have the same names. Move those away first.",
        "",
        "To keep them, move them out of the bin, or rename this folder.",
        "To delete them now, delete this folder.",
        "",
        _LIST,
        *(f"- {name}" for name in called.values()),
    ]
    if sure:  # without the last line, nothing here is ever deleted by itself
        about += [
            "",
            "rolecrawl deletes only the files listed here, and only while this folder keeps its name.",
            f"{_FOLDER}{role}/{item.name}",
        ]
    _fill(item, called, "\n".join(about) + "\n")
    return Item(item, until)


def keep(cfg: Config, home: Path, old: Sequence[Path], dated: str = "") -> Item:
    """Move the documents of a role you applied for to a folder in `home` that you can see and nothing deletes.

    The folder is named by the time now, or as `dated` says. All of them move or none does, as with put().
    """
    called, dated = _names(old), dated or f"{now():{STAMP}}"
    files.stop_if_too_long([home / KEPT / dated / name for name in called.values()], _to_shorten(cfg))
    item = _new_folder([home / KEPT], dated)
    _fill(item, called)
    return Item(item, "They are never deleted")


def paths(cfg: Config, role: str, what: str, called: Sequence[str]) -> list[Path]:
    """The paths put() would write for files with these names: for a check of their length before any work."""
    item = folder(cfg) / role / files.safe_name(f"0000-00-00-000000 {what}")
    return [item / ABOUT, *(item / name for name in called)]


def _to_shorten(cfg: Config) -> str:
    """What to move to a shorter path when one is too long for Windows, as files.too_long says it."""
    return "documents_dir" if cfg.get("apps_dir") else "the vault"


def _said(day: date) -> str:
    """A date as it is written in a sentence: 23 December 2026."""
    return f"{day.day} {day:%B %Y}"


def _until(cfg: Config, when: datetime, clock_is_behind: bool) -> tuple[str, str, bool]:
    """How long something binned at `when` stays, the reason, and whether it is ever deleted by itself."""
    if clock_is_behind:
        return "They stay there until you delete them, as this computer's clock looked wrong", "", False
    days = cfg["keep_binned_days"]
    setting = f", as keep_binned_days in config.toml is {days}"
    if days == 0:
        return "They stay there until you delete them", setting, True
    try:
        return f"They go for good after {_said(when.date() + timedelta(days=days))}", setting, True
    except OverflowError:  # past the last year a date can have
        return f"They go for good after {days} days", setting, True


def _clock_is_behind(old: Sequence[Path], when: datetime) -> bool:
    """Whether the clock says a day before the files were last changed, or before the bin was last looked at.

    What is binned then would have a date long past once the clock is right, and go within days.
    """
    changed = []
    for p in old:
        with suppress(OSError):
            changed.append(p.stat().st_mtime)
    if changed and max(changed) > (when + _DAY).timestamp():
        return True
    with suppress(OSError, ValueError):
        looked = _looked(common.load_state(LOOKS, {}))
        return looked is not None and looked > when.date() + _DAY
    return False


def _names(old: Sequence[Path]) -> dict[Path, str]:
    """What each file is called once moved: its own name, unless another has it or it does not fit on one line."""
    called: dict[Path, str] = {}
    taken = {ABOUT.casefold()}
    for p in old:
        own = p if _fits_a_line(p.name) else Path(files.safe_name(p.name, 250))
        name, n = own.name, 1
        while _plain(name).casefold() in taken:
            n += 1
            name = f"{own.stem} {n}{own.suffix}"
        taken.add(_plain(name).casefold())
        called[p] = name
    return called


def _fits_a_line(name: str) -> bool:
    """Whether a file's name can stand on one line of a UTF-8 text, as Linux and macOS allow others."""
    try:
        return b"\n" not in name.replace("\r", "\n").encode("utf-8")
    except UnicodeEncodeError:
        return False


def _plain(name: str) -> str:
    """A name in one form: macOS can give "é" as two characters, where it was written as one."""
    return unicodedata.normalize("NFC", name)


def _new_folder(parents: Sequence[Path], name: str) -> Path:
    """Make a new folder in the last of `parents`, which are made too. A second of the same name gets " 2"."""
    n = 1
    for _ in range(1000):
        item = parents[-1] / (name if n == 1 else f"{name} {n}")
        try:
            for parent in parents:
                _make_real(parent)
            item.mkdir()
        except FileExistsError:  # binned in the same second, or by another program at this moment
            n += 1
        except FileNotFoundError:  # empty() took the role's folder, which was empty, in between: made again
            continue
        except OSError as e:
            raise BinError(
                DISK_FULL
                if common.disk_full(e)
                else f"{ui.short(item)} could not be made: {e.strerror}. {NOTHING_MOVED}"
            ) from e
        else:
            return item
    raise BinError(f"No folder called {name} could be made in {ui.short(parents[-1])}. {NOTHING_MOVED}")


def _make_real(parent: Path) -> None:
    """Make one of the bin's own folders if it is missing. A link or a file in its place stops: nothing moves through one."""
    if parent.is_symlink() or parent.is_junction() or parent.is_file():
        raise BinError(
            f"{ui.short(parent)} is a link or a file, and rolecrawl needs a folder there. So nothing was moved to it. "
            "Rename it first."
        )
    parent.mkdir(parents=True, exist_ok=True)


def _fill(item: Path, called: dict[Path, str], about: str = "") -> None:
    """Move files into their new folder, after the text that says what they are. A failure leaves all as it was."""
    try:
        if about:
            # First, as the Trash specification has it: a stop after this leaves nothing unexplained
            files.write_text(item / ABOUT, about, flush=True)
        for p, name in called.items():
            try:
                _move(p, item / name)
            except OSError as e:
                raise BinError(_why(e, p.name)) from e
    except BaseException as e:  # Ctrl+C too
        if stuck := _put_back(item, called):
            if isinstance(e, Exception):
                raise BinError(
                    f"{stuck} is in {ui.short(item)} now, and could not be moved back. Move it first."
                ) from e
            raise
        with suppress(OSError):
            (item / ABOUT).unlink(missing_ok=True)
            item.rmdir()
            item.parent.rmdir()  # only when it holds nothing else
        if isinstance(e, OSError):
            raise BinError(_why(e, ABOUT)) from e
        raise


def _put_back(item: Path, called: dict[Path, str]) -> str:
    """Move back every file that had moved. Returns the name of one that could not be, or ""."""
    stuck = ""
    for p, name in called.items():
        moved = item / name
        if not moved.exists(follow_symlinks=False):
            continue
        try:
            if p.exists(follow_symlinks=False):  # another program made one there meanwhile, which is never written over
                raise FileExistsError(errno.EEXIST, "a newer file has its place", str(p))
            _move(moved, p)
        except OSError as e:
            log.warning("could not move %s back: %s", moved, e.strerror or e)
            stuck = p.name
    return stuck


def _move(src: Path, dst: Path) -> None:
    """Rename a file, or copy it when the new place is on another disk. The first goes only once the copy is whole."""
    try:
        files.replace(src, dst)
        return
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
    try:
        shutil.copy2(src, dst)
        src.unlink()
    except BaseException:
        if src.exists(follow_symlinks=False):  # a stop just after it went must not take the copy as well
            dst.unlink(missing_ok=True)
        raise


def _why(e: OSError, name: str) -> str:
    """Why a move failed, and what to do about it."""
    if isinstance(e, PermissionError) and files.held_here():
        return f"{name} is open in another program, so nothing was moved. Close it first."
    return DISK_FULL if common.disk_full(e) else f"{name} could not be moved: {e.strerror or e}. {NOTHING_MOVED}"


# ---------- emptying it ----------


def empty(cfg: Config) -> None:
    """Delete for good what has been in the bin for longer than keep_binned_days. Once a day, whoever calls it.

    Something goes only when it was already past its date at the look before this one, on an earlier day. So a
    clock that is wrong for a moment deletes nothing. It never raises: what goes wrong is logged, and tried again
    the next day.
    """
    days = cfg.get("keep_binned_days")
    if not isinstance(days, int) or isinstance(days, bool) or days <= 0:
        return
    try:
        if not _real_folder(folder(cfg)) or (before := _look_before()) is None:
            return
        for role in _folders(folder(cfg)):
            for item in _folders(role):
                day = _binned_on(item.name)
                if day and (before - day).days >= days:
                    _delete(item, day)
            with suppress(OSError):
                role.rmdir()  # only when it holds nothing
    except (OSError, ValueError, common.StateBusyError) as e:
        log.warning("the bin was not emptied today: %s", e)


def _look_before() -> date | None:
    """Save that the bin is looked at today, and return the day of the look before, never later than yesterday.

    None when the bin is to be left alone: it was looked at today already, or no earlier look is known.
    """
    today = now().date()
    looks: list[date | None] = []

    def look(kept: Any) -> dict[str, Any]:
        looks.append(_looked(kept))
        return (kept if isinstance(kept, dict) else {}) | {"looked": today.isoformat()}

    _remember(look)
    before = looks[-1]
    return None if before is None or before == today else min(before, today - _DAY)


def _remember(change: Callable[[Any], dict[str, Any]]) -> None:
    """Change what bin.json holds. A damaged one is started again."""
    try:
        common.update_state(LOOKS, change, {})
    except ValueError:
        common.saved(LOOKS).unlink(missing_ok=True)
        common.update_state(LOOKS, change, {})


def _looked(kept: Any) -> date | None:
    """The day of the last look that bin.json holds, or None when it holds none."""
    try:
        return date.fromisoformat(kept["looked"])
    except (KeyError, TypeError, ValueError):
        return None


def _binned_on(name: str) -> date | None:
    """The day a folder's name says it was put in the bin, or None when it begins with no real date and time."""
    m = _DATED.fullmatch(name)
    try:
        return datetime.strptime(m[1], STAMP).date() if m else None
    except ValueError:
        return None


def _delete(item: Path, day: date) -> None:
    """Delete the files put() moved to one folder, then the folder when nothing else is in it.

    Never a folder and all it holds: each file is deleted by its name, so what someone added stays.
    """
    listed = _listed(item)
    if listed is None:
        return
    # A link or a folder that someone put in a file's place is theirs, and stays
    ours = [p for p in item.iterdir() if _plain(p.name) in listed and _real_file(p)]
    gone = [_deleted(p) for p in ours]  # each is tried, whatever happens to the one before
    if not all(gone) or not _deleted(item / ABOUT):
        return
    with suppress(OSError):
        item.rmdir()  # only when it holds nothing
    log.info("deleted for good from the bin: %s/%s, there since %s", item.parent.name, item.name, day)


def _deleted(p: Path) -> bool:
    """Delete one file, and say whether it is gone. One that is not is logged, and tried again the next day."""
    if files.in_cloud(p):  # deleting it could download it first
        log.warning("%s is only in the cloud, so it stays in the bin until it is downloaded", _in_bin(p))
        return False
    try:
        p.unlink(missing_ok=True)
    except OSError as e:
        log.warning("%s could not be deleted from the bin today: %s", _in_bin(p), e.strerror or e)
        return False
    return True


def _in_bin(p: Path) -> str:
    """A file in the bin as a log names it: its role's folder, the folder it is in and its name."""
    return p.relative_to(p.parents[2]).as_posix()


def _listed(item: Path) -> set[str] | None:
    """The names About this.txt lists, or None when it does not say that rolecrawl may delete them.

    It must name the folder it is in, so one that someone renamed, moved or copied is theirs.
    """
    about = item / ABOUT
    try:
        if not _real_file(about) or files.in_cloud(about):  # never downloaded to find out
            return None
        lines = _plain(about.read_text(encoding="utf-8")).split("\n")
        start = lines.index(_LIST)
    except (OSError, ValueError):
        return None
    if _plain(f"{_FOLDER}{item.parent.name}/{item.name}") not in lines[start:]:
        return None
    return {x[2:] for x in lines[start:] if x.startswith("- ")} - {ABOUT}


def _folders(parent: Path) -> list[Path]:
    """The folders in `parent`, in order, without any link that leads to one. None when it cannot be read."""
    try:
        return [p for p in sorted(parent.iterdir()) if _real_folder(p)]
    except OSError:
        return []


def _real_folder(path: Path) -> bool:
    """Whether a path is a folder itself, not a link or a Windows junction to one."""
    try:
        return stat.S_ISDIR(path.stat(follow_symlinks=False).st_mode) and not path.is_junction()
    except OSError:
        return False


def _real_file(path: Path) -> bool:
    """Whether a path is a file itself, not a link to one."""
    try:
        return stat.S_ISREG(path.stat(follow_symlinks=False).st_mode)
    except OSError:
        return False


# ---------- roles you applied for ----------


def was_sent(role: str, index: str) -> bool:
    """Whether a role was applied for: by its Index note's status or `applied` date, or because it was seen so before.

    A card that leaves Applied for a new draft no longer says it. When what was seen cannot be read, the
    answer is yes, so nothing is binned that should not be.
    """
    if frontmatter(index, "applied") or frontmatter(index, "status") in SENT:
        return True
    try:
        return role in _sent(common.load_state(LOOKS, {}))
    except (OSError, ValueError):
        return True


def note_sent(role: str) -> None:
    """Remember that a role was applied for, for as long as bin.json is kept."""

    def add(kept: Any) -> dict[str, Any]:
        return (kept if isinstance(kept, dict) else {}) | {"sent": sorted({*_sent(kept), role})}

    _remember(add)


def _sent(kept: Any) -> set[str]:
    """The roles that bin.json says were applied for."""
    sent = kept.get("sent") if isinstance(kept, dict) else None
    return {name for name in sent if isinstance(name, str)} if isinstance(sent, list) else set()


# ---------- drafts, and what earlier versions left ----------


def drafts_among(found: Sequence[Path], new: Sequence[Path] = ()) -> list[Path]:
    """The files a draft wrote: each page (.html), and the PDF printed from it.

    A PDF with no page beside it may be one you made, so it is left out, unless it has the place of a `new` one.
    """
    pages = {p.with_suffix("") for p in found if p.suffix == ".html"} | {p.with_suffix("") for p in new}
    return [p for p in found if p.suffix in (".html", ".pdf") and p.with_suffix("") in pages]


def old_drafts(cfg: Config) -> list[Path]:
    """Each dated folder that versions before the bin left in a role's documents, in .earlier-drafts, with a draft in it."""
    homes = dict.fromkeys([cfg["roles_dir"], roles.archive_dir(cfg), Path(cfg.get("apps_dir") or cfg["roles_dir"])])
    return [
        old
        for home in homes
        for role in _folders(home)
        if _real_folder(role / OLD)
        for old in _folders(role / OLD)
        if _binned_on(old.name) and _written(old)
    ]


def _written(old: Path) -> list[Path]:
    """The pages and PDFs in one folder of old drafts. None when it cannot be read."""
    try:
        return [p for p in sorted(old.iterdir()) if _real_file(p) and p.suffix in (".html", ".pdf")]
    except OSError:
        return []


def take_in(cfg: Config, old: Path) -> Item | None:
    """Move one of old_drafts() to the bin, where its 30 days start now, and remove its folder once that is empty.

    What may not be binned goes to "Earlier documents" beside it: the drafts of a role you applied for, of an archived
    one and of one with no Index to tell, and a PDF that may be yours. Returns None when that is all there was.
    """
    home, found = old.parent.parent, _written(old)
    drafts = drafts_among(found) if _may_go(cfg, home.name) else []
    item = None
    if drafts:
        since = _said(_binned_on(old.name) or now().date())
        item = put(
            cfg, home, DRAFT, f"This earlier draft was set aside on {since}, when a newer one took its place.", drafts
        )
    if yours := [p for p in found if p not in drafts]:
        keep(cfg, home, yours, old.name)
    with suppress(OSError):
        old.rmdir()
        old.parent.rmdir()  # only when it holds nothing else
    return item


def _may_go(cfg: Config, role: str) -> bool:
    """Whether a role's old drafts may be binned: it is on the board, and was not applied for."""
    try:
        return not was_sent(role, files.read_note(cfg["roles_dir"] / role / f"{roles.INDEX}.md"))
    except (OSError, SystemExit):
        return False
