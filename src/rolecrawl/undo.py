"""A card moved back on the board undoes the work that moving it forward did (decision 0042).

  Ready to apply or Draft failed, to Shortlisted    the CV and cover letter go to the bin
  Shortlisted, into To add                          the company is researched again, and the old research goes there
  Ready to apply or Draft failed, into To add       both

cards.moved_back() decides whether a move counts. The watcher waits a minute, then calls take_documents(), and
research_again() in the thread that adds the cards you add. Whatever is taken away goes through binned.put(), and what
an employer may have never does. Every outcome is a line in the role's Log.

The new research is ready before the old goes. Of the notes it was in, only the sections that cards.is_ours() knows
are taken. Any other may hold words of yours, so it stays in its note, under "Earlier research". The notes of a role from
before decision 0067 are in another layout, and stay in it.

Asking Claude is what costs, so everything that can stop the work is tried before it. What comes of asking is kept in
cards.json until the notes have it, whatever happens to them meanwhile.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import (
    ai,
    binned,
    cards,
    draft,
    files,
    index_note,
    layout,
    llm,
    names,
    one_advert,
    pace,
    places,
    publish,
    research,
    roles,
    vault_files,
    website,
)
from .add import READ_PROBLEMS, asked_to_wait
from .listings import Job
from .liveness import employer_page
from .names import Reason
from .one_advert import Outcome
from .saved_files import note_lock
from .settings_file import Config
from .yaml_text import frontmatter

log = logging.getLogger("watch")
UNDO_AFTER = 60.0  # seconds a card stays where it was moved back to before anything is undone, so a slip can be mended
PASTED = "pasted"  # an Ad note's `source` when you gave the advert's text yourself
# Where a card at To add goes back to when it is not certain that you moved it there. A role was never at To add before.
STAYS = (names.SHORTLISTED, *cards.DRAFTED, *names.SENT)
NOT_CERTAIN = "rolecrawl was not certain that you moved it"

# Why a company was not researched again, in fixed words, each with what an alert says after the role's name.
STAYED = "The earlier research stays."
MAY_HAVE_CLOSED = Reason("The advert may have closed. ", f"its advert may have closed. {STAYED}")
NOT_READ = f"its advert's page could not be read. {STAYED}"
NOT_TEXT = "{} is not UTF-8 text. Save it again as UTF-8."
NO_ADVERT = Reason(
    "The role has no advert to read: its Index note has no link.",
    f"its Index note has no link to the advert. {STAYED}",
)
ONCE_MORE = f"Move the card into {names.TO_ADD} to try again."
FAILED = Reason(f"The AI's research failed. {ONCE_MORE}", f"the AI's research failed. {ONCE_MORE}")
UNEXPECTED = Reason(
    f"Something in rolecrawl went wrong. {ONCE_MORE} If it fails again, report it as a bug: the end of the watcher's log "
    "says what happened.",
    f"something in rolecrawl went wrong. {ONCE_MORE}",
)
# A check before work, such as one of a setting or a prompt, is yours to mend, and no fault of rolecrawl's.
TO_MEND = "The end of the watcher's log says which, and what to do. Once that is mended,"
CHECK_STOPPED = Reason(
    f"A check stopped it. {TO_MEND} move the card into {names.TO_ADD} to try again.",
    "a check stopped it. The end of the watcher's log says which.",
)
NOT_YET = "Something in rolecrawl went wrong, and the end of the watcher's log says what."  # and it is tried again
CUT_OFF = Reason(
    f"rolecrawl stopped while the AI was at work on it. {ONCE_MORE}", f"rolecrawl stopped halfway. {ONCE_MORE}"
)
NOT_SAVED = Reason(
    "rolecrawl could not save that it asks the AI, so it did not. Check that the disk is not full.",
    "rolecrawl could not save its work. Check that the disk is not full.",
)
NO_BIN = Reason(
    "The bin cannot be used. The Log in the role's Application note says why.",
    "the bin cannot be used. The Log in its Application note says why.",
)
# What an alert says of new research that has waited long for its notes. The reason can name files: the role's Log and the
# watcher's log have it.
STILL_WAITS = "close its notes in other programs, and check that the disk is not full. rolecrawl keeps trying."


# ---------- the CV and cover letter ----------


def take_documents(cfg: Config, folder: Path, status: str, back: cards.Back, owed: bool) -> bool:
    """Put the draft of a role that was moved back in the bin, or say in its Log why it stays.

    `owed` says that the mark for a role you applied for could not be written yet. Returns False, with nothing done,
    when the card has moved on this moment. Raises binned.BinError or files.PathTooLong when the files cannot be
    moved: then nothing has changed.
    """
    index = files.note_text(folder / f"{roles.INDEX}.md")
    if frontmatter(index, "status") != status:
        return False
    drafts, _ = draft.earlier(cfg, folder, draft.company_of(folder, index))
    if not drafts:
        if aside := binned.put_since(cfg, folder.name, binned.DRAFT, back.since):  # stopped before the Log said so
            _say_binned(cfg, folder, status, aside)
        elif back.came_from == names.READY_TO_APPLY:  # it had a draft, so its folder is away, or you moved the files
            where = binned.where(cfg, roles.documents_folder(cfg, folder.name))
            _log(
                cfg,
                folder,
                f"the card moved back into {status}. Its CV and cover letter are not in `{where}`, so none moved.",
            )
        return True
    edited = [p.name for p in drafts if p.suffix == ".html" and p.stat().st_mtime > back.since]
    if owed or binned.was_sent(cfg, folder.name, index):
        line = f"you moved the card back into {status}. The employer may have its CV and cover letter, so they stay where they are."
    elif back.documents == cards.LATE:
        line = (
            f"the card moved back into {status} while rolecrawl was not watching. It could have been in {names.APPLIED} "
            f"meanwhile, so its CV and cover letter stay. {draft.TO_BIN_THEM}"
        )
    elif back.documents == cards.UNSURE:
        line = f"the card moved back into {status}. {NOT_CERTAIN}, so its CV and cover letter stay. {draft.TO_BIN_THEM}"
    elif edited:
        line = f"`{edited[0]}` changed after you moved the card back into {status}, so the CV and cover letter stay."
    else:
        why = f"You moved the card back into {status}."
        aside = binned.put(cfg, roles.documents_folder(cfg, folder.name), binned.DRAFT, why, drafts)
        _say_binned(cfg, folder, status, aside)
        return True
    _log(cfg, folder, line)
    log.info("%s moved back into %s, and its CV and cover letter stay: its Log says why", folder.name, status)
    return True


def _say_binned(cfg: Config, folder: Path, status: str, aside: binned.Item) -> None:
    line = f"you moved the card back into {status}, so its CV and cover letter are in the bin, {_where(cfg, aside)}"
    _log(cfg, folder, line, letter_gone=True)
    log.info("%s was moved back into %s, so its CV and cover letter went to the bin", folder.name, status)


def send_back(cfg: Config, index: Path, status: str, back: cards.Back | None) -> str:
    """Move a card away from To add or Adding, as it is not certain that you moved it there. Returns what to say, or ""."""
    to = back.came_from if back and back.came_from in STAYS else names.SHORTLISTED
    if not draft.set_status(index, to, only_from=status):
        return ""
    line = (
        f"the card was in {status}. {NOT_CERTAIN}, so nothing was taken away, and it is in {to} now. To have the company "
        f"researched again, move it into {names.TO_ADD} once more."
    )
    _log(cfg, index.parent, line)
    return Reason(line, f"{NOT_CERTAIN}. If you did, move it into {names.TO_ADD} once more.")


def cannot_take(cfg: Config, folder: Path, why: str) -> None:
    """Say in the Log that the documents could not be moved yet. The watcher says it once, and keeps trying."""
    _log(cfg, folder, f"its CV and cover letter could not be moved to the bin yet. {why} rolecrawl keeps trying.")


def _where(cfg: Config, aside: binned.Item) -> str:
    return f"`{binned.where(cfg, aside.folder)}`. {aside.until}."


def _log(cfg: Config, folder: Path, line: str, letter_gone: bool = False) -> bool:
    """Add a line to the role's Log, and with `letter_gone` take out what the note said of the letter.

    In a role from before decision 0067, what the letter used moves under "Earlier research" instead. That line names
    the letter's place in the bin, so it is there once however often it is given. A Log that cannot be written stops
    nothing: what it says has happened. Returns whether it was.
    """
    path = folder / f"{roles.APPLICATION}.md"

    def logged(old: str) -> str:
        if layout.fixed(folder):
            had = layout.without_letter(folder.name, old) if letter_gone and old else old
            if letter_gone and layout.is_logged(old, line):
                return layout.with_documents(cfg, folder.name, had)
            return layout.with_log_line(cfg, folder, had, line)
        reasons = roles.sections(old)[1].get(roles.REASONS, "")
        stays = draft.USED.split(reasons)[0].strip()
        gone = {roles.REASONS: stays} if letter_gone and stays != reasons else None
        text = roles.application_note(cfg, folder.name, gone, old)
        there = letter_gone and roles.inline(line) in roles.sections(old)[1].get(roles.LOG, "")
        return text if there else roles.log_line(text, line)

    try:
        vault_files.change_note(path, logged, make=True)
    except (OSError, ValueError, SystemExit) as e:
        log.warning("the Log of %s could not be written: %s", folder.name, e)
        return False
    return True


# ---------- the research ----------


@dataclass(frozen=True)
class Ended:
    """How researching a company again ended: DONE, KEPT, PAUSED, WAITS or MOVED, and why, in words for an alert."""

    how: str
    why: str = ""
    for_the_day: bool = False  # PAUSED for the day's limit of calls


DONE = "done"  # the notes have the new research
KEPT = "kept"  # the old research stays, for the reason given
PAUSED = "paused"  # Claude is out of reach, so the card waits at To add
WAITS = "waits"  # the notes cannot take what came of it yet: the watcher tries again, with no second call
MOVED = "moved"  # you moved the card or the role before Claude was asked, or deleted it, so there is nothing to do


@dataclass
class _Notes:
    """The notes of a role as they are to be: their new text, the ones that lose text of rolecrawl's, and what to log."""

    new: dict[Path, str] = field(default_factory=dict)
    loses: list[Path] = field(default_factory=list)
    yours: bool = False  # something that may be yours stays under "Earlier research"
    said: str = ""  # more for the Log


def research_again(cfg: Config, folder: Path) -> Ended:
    """Research the company of a role at Adding again, and move its card on.

    A card you moved meanwhile stays where you put it, and still gets the new research, as that is paid for. What came
    of asking Claude, a failure too, is kept until the notes and the card have it. So a vault that goes away, a full
    disk or a stop never has it asked twice.
    """
    name, index = folder.name, folder / f"{roles.INDEX}.md"
    answer = cards.again(name)[1]
    about = ["", ""]
    try:
        if answer is None:
            about = _about(folder, index)
            answer = _asked(cfg, folder, index)
    except FileNotFoundError:  # the role or the vault went away before Claude was asked
        answer = None
    except llm.UnavailableError as e:
        cards.ended(name)  # first, as it was never asked
        with suppress(OSError, ValueError):  # a note that is held or gone: the card is at Adding, and starts again
            draft.set_status(index, names.TO_ADD, only_from=names.ADDING)
        return Ended(PAUSED, e.why, isinstance(e, llm.CallLimitError))
    except SystemExit as e:
        log.error("%s could not be researched again: %s", name, e.code)
        answer = _stays(CHECK_STOPPED)
    except Exception:
        log.exception("%s could not be researched again", name)
        answer = _stays(UNEXPECTED)
    if answer is None:
        return Ended(MOVED)
    if any(about):
        answer = answer | {"for": about}
    cards.answered(name, answer)
    try:
        said = answer.get("for")
        if said is None or any(was and was == now for was, now in zip(said, _about(folder, index), strict=False)):
            ended = _filed(cfg, folder, index, answer)
        else:  # you deleted the role before the notes had it, and gave its name to this one
            log.warning("the new research for %s is dropped: its folder has another advert now", name)
            ended = Ended(MOVED)
    except (binned.BinError, files.PathTooLong, files.NotTextError, OSError) as e:
        return Ended(WAITS, _why(e))
    except (Exception, SystemExit) as e:  # it would be the same at each try
        if "stays" in answer:
            raise
        log.exception("the new research of %s could not be written", name)
        cards.answered(name, _stays(CHECK_STOPPED if isinstance(e, SystemExit) else UNEXPECTED))
        return research_again(cfg, folder)
    cards.ended(name)
    return ended


def _about(folder: Path, index: Path) -> list[str]:
    """Which role this folder is, in two ways: by its advert's link, and by the rest, for when you correct the link."""
    text, ad = files.note_text(index), folder / f"{roles.AD}.md"
    advert = ad.read_text(encoding="utf-8", errors="replace") if ad.is_file() else ""  # _asked says when it is no text
    return [cards.advert_in(text), cards.role_in(text, roles.ad_text(advert))]


def cut_off(role: str) -> None:
    """Have the try end that a stopped watcher left while Claude was being asked: it may be paid for, so no second one."""
    cards.answered(role, _stays(CUT_OFF))


def say_it_waits(cfg: Config, role: str, why: str) -> None:
    """Say in the Log that new research has waited long for its notes, unless the Log is in the one that is held."""
    folder = Path(cfg["roles_dir"]) / role
    line = f"the company was researched again, and what came of it is not in its notes yet. {why} rolecrawl keeps trying, and a draft waits for it."
    if folder.is_dir():
        _log(cfg, folder, line)


def _why(e: BaseException) -> str:
    """Why the notes could not take the new research, in words for the Log."""
    if isinstance(e, FileNotFoundError):
        return "The role's folder is not there."
    if isinstance(e, files.NotTextError):
        return e.summary
    if not isinstance(e, OSError):
        return str(e)
    if files.disk_full(e):
        return "The disk is full."
    name = Path(str(e.filename)).name if e.filename else "One of its notes"
    held = " Another program may have it open." if isinstance(e, PermissionError) else ""
    return f"{name} could not be written: {e.strerror or e}.{held}"


def _stays(why: str, in_full: str = "") -> dict[str, Any]:
    """What came of it when the old research stays: why, the same for an alert, and `in_full` for the role's Log.

    Each is a text of its own, as cards.json keeps them until the notes and the alert have them (names.Reason).
    """
    return {"stays": why, "short": names.short(why), "in_full": in_full or why}


def _asked(cfg: Config, folder: Path, index: Path) -> dict[str, Any] | None:
    """Claude's new research of a role, or _stays() with the reason for none. None when you have moved the card since."""
    text = files.note_text(index)
    try:  # before Claude is paid: whether the notes can be read and written again, and the old research moved
        advert, why = _advert(folder, text)
        if advert is None:
            return _stays(why)
        _notes(cfg, folder, text, {"research": {}, "advert": roles.shaped(advert)})
        called = [f"{name}.md" for name in (roles.AD, roles.COMPANY, roles.APPLICATION, roles.PREPARATION)]
        files.stop_if_too_long(binned.paths(cfg, folder, binned.RESEARCH, called), binned.to_shorten(cfg))
        binned.stop_if_refused(cfg, folder, to_bin=True, to_keep=False)
    except files.NotTextError as e:
        return _stays(Reason(e.summary, NOT_TEXT.format(e.note)), str(e))
    except (binned.BinError, files.PathTooLong) as e:
        return _stays(NO_BIN, str(e))
    if why := ai.no_web(cfg):
        return _stays(why)
    if frontmatter(files.note_text(index), "status") not in (names.ADDING, names.TO_ADD):
        return None
    asked = time.time()
    if not cards.ask(folder.name):
        return _stays(NOT_SAVED)
    try:
        research.research_one(advert, cfg)
    except llm.UnavailableError:
        raise
    except Exception:
        log.exception("the research of %s failed", folder.name)
        return _stays(FAILED)
    if not layout.from_light(advert["research"]):
        return _stays(FAILED)
    reads = "" if advert["src"] == PASTED else roles.shaped(advert)
    return {"asked": asked, "research": advert["research"], "advert": reads}


def _filed(cfg: Config, folder: Path, index: Path, answer: Mapping[str, Any]) -> Ended:
    """Put what came of asking Claude in the role's notes, and move its card on."""
    site = ""
    if why := answer.get("stays"):
        files.note_text(index)  # a role that is away is logged once it is back
        if not answer.get("said"):
            _log(
                cfg,
                folder,
                f"the company was not researched again, so the research from before stays. {answer['in_full']}",
            )
            cards.answered(folder.name, dict(answer) | {"said": True})
    else:
        _write(cfg, folder, index, answer)
        site = research.website_in(files.note_text(index), answer["research"].get(names.WEBSITE.key))
    for was in (names.ADDING, names.TO_ADD):  # To add: dragged there again meanwhile, which asks for nothing new
        # In one write with the status. A card you moved on gets its website from the research before its draft
        draft.set_status(index, names.SHORTLISTED, only_from=was, also=lambda text: website.filled(text, site))
    return Ended(KEPT, Reason(str(why), str(answer.get("short") or ""))) if why else Ended(DONE)


def _advert(folder: Path, index: str) -> tuple[Job | None, str]:
    """The role's advert as it is now, under the names its Index has, or None and why it cannot be read.

    An advert you pasted is taken from the Ad note: its page is one rolecrawl could not read.
    """
    role = index_note.Role(folder / f"{roles.INDEX}.md", False, index)
    link = frontmatter(index, names.ADVERT.key)
    job: Job = {"co": role.value("company") or folder.name, "title": role.value("role"), "url": link}
    ad = folder / f"{roles.AD}.md"
    note = files.note_text(ad) if ad.is_file() else ""
    if frontmatter(note, "source") == PASTED:
        return job | {"src": PASTED, "text": roles.ad_text(note)}, ""
    if not (page := employer_page(index) or link):
        return None, NO_ADVERT
    pace.refused_by()  # what an earlier advert left there
    found = one_advert.advert(page, company=job["co"])
    if found.outcome != Outcome.FOUND or found.job is None:
        if wait := asked_to_wait():
            back = f"Then move the card into {names.TO_ADD} to try again."
            return None, Reason(f"This {wait} {back}", f"its {wait} {back}")
        gone = found.outcome in (Outcome.NO_POSTING, Outcome.NO_ANSWER)
        again = f" {ONCE_MORE}" if found.outcome == Outcome.UNREACHED else ""
        why = f"{MAY_HAVE_CLOSED if gone else ''}{READ_PROBLEMS[found.outcome]}{again}"
        return None, Reason(why, names.short(MAY_HAVE_CLOSED) if gone else NOT_READ)
    return job | {k: found.job.get(k) or "" for k in ("src", "text", "shape")}, ""


def _write(cfg: Config, folder: Path, index: Path, answer: Mapping[str, Any]) -> None:
    """Put the new research in the role's notes, once copies of those that lose text are in the bin.

    The line for the Log is kept with the answer once the copies are there. So a stop at any point after that goes on
    from it, with no second copies and no second line.
    """
    with note_lock():  # from reading the notes to writing them, so nothing rolecrawl writes in between is lost
        was = {note: note.read_bytes() for note in folder.glob("*.md") if note.is_file()}
        text = files.note_text(index)
        notes = _notes(cfg, folder, text, answer)
        line = str(answer.get("line") or "") or _binned(cfg, folder, text, answer, notes)
        cards.answered(folder.name, dict(answer) | {"line": line})
        application = folder / f"{roles.APPLICATION}.md"
        if not layout.is_logged(notes.new[application], line):
            notes.new[application] = layout.log_line(notes.new[application], line)
        for (
            path,
            new,
        ) in notes.new.items():  # one that you saved meanwhile stops this, and the next look goes on from it
            research.write_if_changed(path, new, was.get(path))
        company = notes.new[folder / f"{roles.COMPANY}.md"]
        if layout.fixed(folder):
            written = layout.marks(roles.COMPANY, company)
        else:
            light = layout.light_in_earlier_sections(answer["research"])
            written = {h: t for h, t in roles.sections(company)[1].items() if h in light}
        if (ad := folder / f"{roles.AD}.md") in notes.new:
            written[roles.AD] = roles.ad_text(notes.new[ad])
        cards.wrote(folder.name, written)
    log.info("%s was researched again", folder.name)


def _notes(cfg: Config, folder: Path, index: str, answer: Mapping[str, Any]) -> _Notes:
    """The role's notes as this answer makes them. Nothing is written, so it also shows that each can be read."""
    notes = _Notes()
    if layout.fixed(folder):
        _in_format(cfg, folder, index, answer["research"], notes)
    else:
        _company(folder, answer["research"], notes)
        _application(cfg, folder, notes)
    _ad(cfg, folder, index, str(answer.get("advert") or ""), notes)
    return notes


def _binned(cfg: Config, folder: Path, index: str, answer: Mapping[str, Any], notes: _Notes) -> str:
    """Put copies of the notes that lose text in the bin. Returns what to log of the whole."""
    asked = float(answer["asked"])
    line = "the company was researched again."
    if notes.loses:
        why = f"You moved the card back into {names.TO_ADD}, and the company was researched again."
        there = binned.put_since(cfg, folder.name, binned.RESEARCH, asked, notes.loses)  # since a stop
        aside = there or binned.put(cfg, folder, binned.RESEARCH, why, notes.loses, copies=True)
        line += f" Copies of its notes from before are in the bin, {_where(cfg, aside)}"
    if notes.yours:
        line += f' What may hold words of yours is under "{roles.EARLIER}" in its note.'
    return line + notes.said + _differs(cfg, folder, index, answer["research"])


def _in_format(cfg: Config, folder: Path, index: str, found: dict[str, Any], notes: _Notes) -> None:
    """The Company note with the new research, and Preparation as a new role has it, so the next draft prepares it again.

    Application changes only in its Log: what it says of a letter that is still there stays, as it is about that letter.
    """

    def now(note: str) -> tuple[Path, str]:
        path = folder / f"{note}.md"
        return path, files.note_text(path) if path.is_file() else ""

    company = index_note.Role(folder / f"{roles.INDEX}.md", False, index).value("company") or folder.name
    profile, had = now(roles.COMPANY)
    prepared, was = now(roles.PREPARATION)
    for path, renewed in (
        (profile, layout.company_again(folder.name, company, layout.from_light(found), had)),
        (prepared, layout.unprepared(folder.name, was)),
    ):
        notes.new[path] = renewed.text
        notes.yours |= renewed.yours
        if renewed.loses:
            notes.loses.append(path)
    application, old = now(roles.APPLICATION)
    notes.new[application] = layout.with_documents(cfg, folder.name, old or layout.application_note(cfg, folder.name))


def _company(folder: Path, found: dict[str, Any], notes: _Notes) -> None:
    """The Company note with the new research. Your own sections stay, and so does what you changed."""
    path = folder / f"{roles.COMPANY}.md"
    old = files.note_text(path) if path.is_file() else ""
    top, had = roles.sections(old)
    ours = {h for h in roles.COMPANY_SECTIONS if h in had and cards.is_ours(folder.name, h, had[h])}
    left = {h: text for h, text in had.items() if h not in ours}
    if ours:
        notes.loses.append(path)
    yours = [h for h in roles.COMPANY_SECTIONS if h in left]
    notes.yours |= bool(yours)
    without = roles.with_sections(top, left) if old else ""
    # A section of yours moves under EARLIER even when Claude found nothing for it: it is about research that is gone
    new = dict.fromkeys(yours, "") | layout.light_in_earlier_sections(found)
    notes.new[path] = roles.company_note(new, "light", existing=without)


def _application(cfg: Config, folder: Path, notes: _Notes) -> None:
    """The Application note without what was prepared, so the next draft researches the role in depth again.

    What a letter that is still there used stays, as it is about that letter.
    """
    path = folder / f"{roles.APPLICATION}.md"
    old = files.note_text(path) if path.is_file() else ""
    top, had = roles.sections(old)
    reasons = had.get(roles.REASONS, "")
    prepared = draft.USED.split(reasons)[0].strip()
    used = reasons[len(prepared) :].strip() if reasons.startswith(prepared) else ""
    if reasons:
        had[roles.REASONS] = prepared
    ours = {h for h in roles.PREPARED if h in had and cards.is_ours(folder.name, h, had[h])}
    yours = {h for h in roles.PREPARED if had.get(h, "").strip() not in ("", roles.NOT_PREPARED)} - ours
    left = roles.with_sections(top, {h: text for h, text in had.items() if h not in ours}) if old else ""
    text = roles.application_note(cfg, folder.name, dict.fromkeys(yours, ""), left)
    if used:
        top, body = roles.sections(text)
        text = roles.application_note(cfg, folder.name, existing=roles.with_sections(top, body | {roles.REASONS: used}))
    if ours:
        notes.loses.append(path)
    notes.yours |= bool(yours)
    notes.new[path] = text


def _ad(cfg: Config, folder: Path, index: str, advert: str, notes: _Notes) -> None:
    """The Ad note with the advert as it reads now, when its words have changed.

    One you wrote in stays, and so does one you may have applied to: it is your only copy of what they asked for.
    """
    path = folder / f"{roles.AD}.md"
    old = files.note_text(path) if path.is_file() else ""
    if not advert.strip() or not old:
        return
    role = index_note.Role(path, False, index)
    title = roles.title_line(role.value("company"), role.value("role"))
    now, before = roles.ad_note_again(old, advert), roles.without_title(old, title)
    if cards.same_words(roles.ad_text(now), roles.ad_text(before)):
        return
    notes.said += " The advert's text has changed since."
    if binned.was_sent(cfg, folder.name, index):
        notes.said += " The Ad note keeps the text from before, as it is the one you may have applied to."
    elif cards.is_ours(folder.name, roles.AD, roles.ad_text(old)):
        notes.loses.append(path)
        notes.new[path] = now
        notes.said += (
            " The Ad note has it as it reads now, and the ratings and the pay in Index are from the text before."
        )
    else:
        notes.said += " The Ad note keeps the text from before, as it may hold words of yours."


def _differs(cfg: Config, folder: Path, index: str, found: dict[str, Any]) -> str:
    """Where the new research says something else than the Index note, which is not changed: you may have corrected it."""
    said = ""
    rates, has = found.get("values_fit"), frontmatter(index, "values")
    if rates in publish.RATINGS and rates != has:
        said += f" It rates their values {rates}, and `values` in this role's Index is {has or 'empty'}."
    if found.get("open_to_home") == "No":
        said += (
            f" It found the role closed to someone living in {places.country(cfg)['name']}: see "
            f"{layout.closed_to_you_in(folder)}."
        )
    return said
