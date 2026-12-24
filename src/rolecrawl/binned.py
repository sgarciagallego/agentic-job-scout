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

What an employer may have never goes in. mark() leaves MARK, a hidden text file, beside the documents of a role
you may have applied for, and was_sent() looks for it. It is there and not in a list of roles, so it moves with its
folder. Only while it cannot be written does a list have the role: unmarked().
"""

from __future__ import annotations

import errno
import logging
import re
import shutil
import stat
import unicodedata
import uuid
from collections.abc import Collection, Sequence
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
KEPT = "Earlier documents"  # in a role's documents folder: what a new draft took the place of, but may not be binned
MARK = ".applied"  # in a role's documents folder, or beside its notes: the employer may have its documents
OLD = ".earlier-drafts"  # where versions before the bin put an earlier draft, for good
DRAFT = "CV and cover letter"  # what a draft is called there
RESEARCH = "Research"  # what the research of a company is called there: copies of the notes it was in
LOOKS = "bin.json"  # in the state folder: the day of the last look
STAMP = "%Y-%m-%d-%H%M%S"
_DATED = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{6})(?: .+)?")
# The two lines of About this.txt that empty() reads. The one that names the folder is the last of the file, so a
# file cut short never counts.
_LIST, _FOLDER = "Files:", "Folder: "
_DAY = timedelta(days=1)
STAYED = "The files stayed where they were."
DISK_FULL = "The disk is full, so the files stayed where they were. Free some space first."
# The statuses of a role you applied for: its documents may be the ones the employer has.
SENT = (names.APPLIED, names.INTERVIEWING, names.OFFER, names.REJECTED)
# What MARK says. It counts by being there, whatever is in it, so one that a full disk left empty does too.
MARKED = """You may have applied for this role, so the employer may have its CV and cover letter.
rolecrawl never puts them in its bin while this file is here.

If you did not apply, delete this file. First move the card back if it is in Applied or a later column, and clear
its "applied" date.
"""
# A second role of a name goes to Archive with the date after it (roles.archive).
_DATE_ADDED = r" \([0-9]{4}-[0-9]{2}-[0-9]{2}\)"


class BinError(Exception):
    """Something could not be moved. Its text says why and what to do, and every file it was about is where it was."""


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


def put(
    cfg: Config,
    home: Path,
    what: str,
    why: str,
    old: Sequence[Path],
    copies: bool = False,
    back: Path | None = None,
) -> Item:
    """Move files of a role to the bin together, and say there what they are and why they went.

    `home` is the folder of the role they belong to, and are put back to, unless `back` is another. `what` names them in a few words, such as
    "CV and cover letter", and `why` is a sentence. All of them move or none does. With `copies` they stay where they
    are and copies go: for a note that loses some of its text, and keeps what you wrote in it. Raises BinError when
    they cannot be moved, and files.PathTooLong before anything is.
    """
    role, when, called = home.name, now(), _names(old)
    until, reason, sure = _until(cfg, when, _clock_is_behind(old, when))
    files.stop_if_too_long(paths(cfg, home, what, list(called.values())), to_shorten(cfg))
    item = _new_folder([folder(cfg), folder(cfg) / role], files.safe_name(f"{when:{STAMP}} {what}"))
    about = [
        what,
        "",
        f"rolecrawl put these {'copies' if copies else 'files'} in the bin on {_said(when.date())} at {when:%H:%M}. {why}",
        "",
        f"{until.replace(' there ', ' here ')}{reason}.",
        "",
        "To put them back, move them to this folder:"
        if back
        else "To put them back, move them to the role's folder. It was this one, and may have moved since:",
        where(cfg, back or home),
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
    _fill(item, called, "\n".join(about) + "\n", copies)
    return Item(item, until)


def put_since(
    cfg: Config, role: str, what: str, when: float, copied: Sequence[Path] = (), file: str = ""
) -> Item | None:
    """What put() moved there for a role since `when`, the last of it: for work that was stopped before it said so.

    A stop, or a drive that drops out, can leave a folder with its text and not its files. So one counts only with every
    file it lists, and with a copy of each of the notes `copied` that is the same to the byte. With `file`, only one that
    has a file of that name counts, as a role can have several cards there.
    """
    since = datetime.fromtimestamp(when).replace(microsecond=0)  # a folder's name has whole seconds
    for item in reversed(_folders(folder(cfg) / role)):
        then = _binned_at(item.name)
        named = item.name.partition(" ")[2].startswith(what) and (not file or _real_file(item / file))
        if then and then >= since and named and _whole(item, copied):
            return Item(item, _until(cfg, then, clock_is_behind=_listed(item) is None)[0])
    return None


def _whole(item: Path, copied: Sequence[Path]) -> bool:
    """Whether a folder of the bin has all the files it lists, and the notes `copied` as they are now."""
    listed = _names_in(_list_in(item))
    if not listed or not all(_real_file(item / name) for name in listed):
        return False
    try:
        return all((item / name).read_bytes() == p.read_bytes() for p, name in _names(copied).items())
    except OSError:  # no copy of one, or it cannot be read: then it is not known to be there
        return False


def keep(cfg: Config, home: Path, old: Sequence[Path], dated: str = "") -> Item:
    """Move what may not be binned to a folder in `home` that you can see and nothing deletes.

    The folder is named by the time now, or as `dated` says. All of them move or none does, as with put().
    """
    called, dated = _names(old), dated or f"{now():{STAMP}}"
    files.stop_if_too_long(kept_paths(home, list(called.values()), dated), to_shorten(cfg))
    item = _new_folder([home / KEPT], dated)
    _fill(item, called)
    return Item(item, "They are never deleted")


def paths(cfg: Config, home: Path, what: str, called: Sequence[str]) -> list[Path]:
    """The paths put() would write for files with these names: for a check of their length before any work."""
    item = folder(cfg) / home.name / files.safe_name(f"0000-00-00-000000 {what}")
    return [item / ABOUT, *(item / name for name in called)]


def kept_paths(home: Path, called: Sequence[str], dated: str = "0000-00-00-000000") -> list[Path]:
    """The paths keep() would write, for the same check."""
    return [home / KEPT / dated / name for name in called]


def stop_if_held(old: Sequence[Path]) -> None:
    """Raise BinError when another program holds one of these files, before any work that would end in moving them.

    Only on Windows can a held file not be moved. There, giving a file the name it has is refused as a move would be.
    """
    if not files.held_here():
        return
    for p in old:
        try:
            files.replace(p, p)
        except PermissionError as e:
            raise BinError(_why(e, p.name)) from e
        except OSError:  # the move itself will say what is wrong
            continue


def stop_if_refused(cfg: Config, home: Path, to_bin: bool, to_keep: bool) -> None:
    """Raise BinError when new files could not be saved in `home`, or those before them not moved: before any work.

    `to_bin` and `to_keep` say whether put() and keep() will be called. A folder that neither needs stops nothing.
    """
    in_bin = [folder(cfg), folder(cfg) / home.name] if to_bin else []
    kept = [home / KEPT] if to_keep else []
    for parent in [*in_bin, *kept]:
        _stop_unless_real(parent)
    for place in [home, *in_bin[-1:], *kept]:
        _try(place)


def _try(place: Path) -> None:
    """Raise BinError unless a folder can be made in `place`, or in the nearest folder above it that exists.

    One is made there and removed: a folder's permissions say little on Windows, and nothing of a disk or a share
    that only reads.
    """
    nearest = next((p for p in (place, *place.parents) if p.exists()), place)
    trial = nearest / f".rolecrawl-{uuid.uuid4().hex[:8]}"
    try:
        trial.mkdir()
    except OSError as e:
        raise BinError(
            DISK_FULL
            if common.disk_full(e)
            else f"rolecrawl cannot write to {ui.short(nearest)}: {e.strerror or e}. It needs that folder, so it stopped "
            "before any work. Check its permissions and its disk first."
        ) from e
    with suppress(OSError):
        trial.rmdir()


def to_shorten(cfg: Config) -> str:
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
                DISK_FULL if common.disk_full(e) else f"{ui.short(item)} could not be made: {e.strerror}. {STAYED}"
            ) from e
        else:
            return item
    raise BinError(f"No folder called {name} could be made in {ui.short(parents[-1])}. {STAYED}")


def _make_real(parent: Path) -> None:
    """Make one of the bin's own folders if it is missing."""
    _stop_unless_real(parent)
    parent.mkdir(parents=True, exist_ok=True)


def _stop_unless_real(parent: Path) -> None:
    """Raise BinError when a link or a file has the place of one of the bin's own folders: nothing moves through one."""
    if parent.is_symlink() or parent.is_junction() or parent.is_file():
        raise BinError(
            f"{ui.short(parent)} is a link or a file, and rolecrawl needs a folder there. Rename it first. {STAYED}"
        )


def _fill(item: Path, called: dict[Path, str], about: str = "", copies: bool = False) -> None:
    """Move or copy files into their new folder, after the text that says what they are. A failure leaves all as it was."""
    try:
        if about:
            # First, as the Trash specification has it: a stop after this leaves nothing unexplained
            files.write_text(item / ABOUT, about, flush=True)
        for p, name in called.items():
            try:
                if copies:
                    shutil.copyfile(p, item / name)  # with the time now: what is in the bin is dated by its folder
                else:
                    _move(p, item / name)
            except OSError as e:
                raise BinError(_why(e, p.name)) from e
    except BaseException as e:  # Ctrl+C too
        if copies:
            for name in called.values():
                with suppress(OSError):
                    (item / name).unlink(missing_ok=True)
        elif stuck := _put_back(item, called):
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
        return f"{name} is open in another program, so the files stayed where they were. Close it first."
    return DISK_FULL if common.disk_full(e) else f"{name} could not be moved: {e.strerror or e}. {STAYED}"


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

    def look(kept: Any) -> dict[str, str]:
        looks.append(_looked(kept))
        return {"looked": today.isoformat()}

    try:
        common.update_state(LOOKS, look, {})
    except ValueError:  # damaged: started again, which only makes what is in the bin wait for another look
        common.saved(LOOKS).unlink(missing_ok=True)
        common.update_state(LOOKS, look, {})
    before = looks[-1]
    return None if before is None or before == today else min(before, today - _DAY)


def _looked(kept: Any) -> date | None:
    """The day of the last look that bin.json holds, or None when it holds none."""
    try:
        return date.fromisoformat(kept["looked"])
    except (KeyError, TypeError, ValueError):
        return None


def _binned_on(name: str) -> date | None:
    """The day a folder's name says it was put in the bin, or None when it begins with no real date and time."""
    then = _binned_at(name)
    return then and then.date()


def _binned_at(name: str) -> datetime | None:
    """The time a folder's name begins with, or None when that is no real date and time."""
    m = _DATED.fullmatch(name)
    try:
        return datetime.strptime(m[1], STAMP) if m else None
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
    lines = _list_in(item)
    return _names_in(lines) if _plain(f"{_FOLDER}{item.parent.name}/{item.name}") in lines else None


def _list_in(item: Path) -> list[str]:
    """The lines of About this.txt from its list of files on. None of them when there is no list, or it is not read."""
    about = item / ABOUT
    try:
        if not _real_file(about) or files.in_cloud(about):  # never downloaded to find out
            return []
        lines = _plain(about.read_text(encoding="utf-8")).split("\n")
        return lines[lines.index(_LIST) :]
    except (OSError, ValueError):
        return []


def _names_in(lines: list[str]) -> set[str]:
    return {x[2:] for x in lines if x.startswith("- ")} - {ABOUT}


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


def was_sent(cfg: Config, role: str, index: str) -> bool:
    """Whether an employer may have the documents of the role in the folder `role`. `index` is its Index note.

    By its status or `applied` date, by the mark, which is there once its card has been in Applied or it came back
    from Archive, or by a role of the same name in Archive. When any of these cannot be read, the answer is yes. So it
    is while the watcher still owes the mark.
    """
    if frontmatter(index, "applied") or frontmatter(index, "status") in SENT:
        return True
    try:
        marked = any(_is_there(home / MARK) for home in _homes(cfg, role))
        return marked or role in unmarked() or _in_archive(cfg, role)
    except OSError:
        return True


def mark(cfg: Config, role: str, own: Path | None = None) -> None:
    """Leave MARK beside the documents of a role you may have applied for.

    With its documents folder away or not to be written to, it goes beside the role's notes: in `own`, or its folder
    on the board. Raises OSError when neither takes it. A role whose folder is gone has moved, and is marked where it is.
    """
    refused = None
    for home in dict.fromkeys([roles.documents_folder(cfg, role), own or Path(cfg["roles_dir"]) / role]):
        path = home / MARK
        try:
            if not _is_there(home):
                continue
            if not _is_there(path) or not path.stat(follow_symlinks=False).st_size:
                files.write_text(path, MARKED, flush=True)
        except OSError as e:
            refused = e
        else:
            return
    if refused:
        raise refused


def mark_restored(cfg: Config, folder: Path) -> None:
    """Mark a role before it leaves Archive, where it counted without a mark. `folder` is its folder there.

    One archived with a date after its name had its documents in documents_dir under the name alone. A new role of
    that name has them there too, so they are marked as well. Raises OSError as mark() does.
    """
    mark(cfg, folder.name, folder)
    first = re.sub(f"{_DATE_ADDED}$", "", folder.name)
    if cfg.get("apps_dir") and _is_there(roles.documents_folder(cfg, first)):
        mark(cfg, first, folder)


def not_marked(cfg: Config, own: Path, e: OSError, so: str) -> str:
    """What a command says when mark() failed. `own` is the folder with the role's notes, and `so` what was not done."""
    return (
        f"{where(cfg, own / MARK)} could not be written: {e.strerror or e}. It keeps what you may have sent out of the "
        f"bin, so {so}. Check that you can write to that folder, then run the command again."
    )


def unmarked() -> set[str]:
    """The roles whose mark the watcher still owes, as it keeps them in watch.json. None when that is damaged."""
    try:
        kept = common.load_state("watch.json", {})
    except ValueError:
        return set()
    owed = kept.get("unmarked") if isinstance(kept, dict) else None
    return {name for name in owed if isinstance(name, str)} if isinstance(owed, list) else set()


def _homes(cfg: Config, role: str) -> dict[Path, None]:
    """Where a role's documents can be: its documents folder, and its own folder from before documents_dir was set."""
    return dict.fromkeys([roles.documents_folder(cfg, role), Path(cfg["roles_dir"]) / role])


def _is_there(path: Path) -> bool:
    """Whether a path is there, as a file or anything else. Raises OSError when that cannot be known."""
    try:
        path.stat(follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def _in_archive(cfg: Config, role: str) -> bool:
    """Whether Archive has a role of this name, which can share its documents folder. OSError when it cannot be read.

    Any such role counts, as its status there is Not applying and no longer says whether you applied.
    """
    called = re.compile(re.escape(_plain(role).casefold()) + f"(?:{_DATE_ADDED})?")
    try:
        return any(called.fullmatch(_plain(p.name).casefold()) for p in roles.archive_dir(cfg).iterdir())
    except FileNotFoundError:
        return False


# ---------- drafts, and what earlier versions left ----------


def drafts_among(found: Sequence[Path], drafted: Collection[str]) -> list[Path]:
    """The files a draft wrote: each page (.html) with one of the names in `drafted`, and the PDF printed from it.

    Any other may be one you made: a page with a name of its own, or a PDF with no page beside it.
    """
    called = {_plain(name) for name in drafted}
    pages = {_plain(p.stem) for p in found if _plain(p.name) in called and _real_file(p)}
    return [p for p in found if p.suffix in (".html", ".pdf") and _plain(p.stem) in pages and _real_file(p)]


def in_the_way(found: Sequence[Path], new: Collection[str]) -> list[Path]:
    """What has a name in `new` already, on any system: Windows and macOS take "a.html" and "A.html" for one file."""
    called = {_plain(name).casefold() for name in new}
    return [p for p in found if _plain(p.name).casefold() in called]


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


@dataclass(frozen=True)
class Taken:
    """What became of one of old_drafts(): what went to the bin, what went to "Earlier documents", and what stopped the rest."""

    binned: Item | None = None
    kept: Item | None = None
    why: str = ""


def take_in(cfg: Config, old: Path) -> Taken:
    """Move one of old_drafts() to the bin, where its days start now, and remove its folder once that is empty.

    What may not be binned goes to "Earlier documents" beside it: the drafts of a role you applied for, of an archived
    one and of one with no Index to tell, and any file with a name no draft gives. That goes first, as nothing deletes
    it. Raises BinError or files.PathTooLong when nothing has moved.
    """
    home, found = old.parent.parent, _written(old)
    drafts = drafts_among(found, _may_go(cfg, home))
    binned = kept = None
    if yours := [p for p in found if p not in drafts]:
        kept = keep(cfg, home, yours, old.name)
    if drafts:
        since = _said(_binned_on(old.name) or now().date())
        why = f"This earlier draft was set aside on {since}, when a newer one took its place."
        try:
            binned = put(cfg, home, DRAFT, why, drafts)
        except (BinError, files.PathTooLong) as e:
            if kept is None:
                raise
            return Taken(None, kept, str(e))
    with suppress(OSError):
        old.rmdir()
        old.parent.rmdir()  # only when it holds nothing else
    return Taken(binned, kept)


def _may_go(cfg: Config, home: Path) -> set[str]:
    """The names of the drafts that may be binned from a documents folder: none, unless its role is on the board and
    was not applied for. An archived role's are kept, whatever role of its name is on the board now.
    """
    if home.parent == roles.archive_dir(cfg):
        return set()
    try:
        index = files.read_note(cfg["roles_dir"] / home.name / f"{roles.INDEX}.md")
    except (OSError, SystemExit):
        return set()
    if was_sent(cfg, home.name, index):
        return set()
    return roles.drafted_names(cfg["applicant_name"], frontmatter(index, "company") or home.name)
