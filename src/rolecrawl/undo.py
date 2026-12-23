"""A card moved back on the board undoes the work that moving it forward did (decision 0042).

  Ready to apply or Draft failed, to Shortlisted    the CV and cover letter go to the bin
  Shortlisted, to To add                            the company is researched again, and the old research goes there
  Ready to apply or Draft failed, to To add         both

cards.moved_back() decides whether a move counts. The watcher waits a minute, then calls take_documents(), and
research_again() in the thread that adds the cards you add. Whatever is taken away goes through binned.put(), and what
an employer may have never does. Every outcome is a line in the role's Log.

The new research is ready before the old goes. Of the notes it was in, only the sections that cards.is_ours() knows
are taken. Any other may hold words of yours, so it stays in its note, under "Earlier research".
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import binned, cards, collect, draft, files, llm, names, places, publish, research, roles
from .add import READ_PROBLEMS
from .collect import Outcome
from .common import Config, Job, note_lock
from .liveness import employer_page, frontmatter

log = logging.getLogger("watch")
UNDO_AFTER = 60.0  # seconds a card stays where it was moved back to before anything is undone, so a slip can be mended
PASTED = "pasted"  # an Ad note's `source` when you gave the advert's text yourself
# Where a card at To add goes back to when it is not certain that you moved it there. A role was never at To add before.
STAYS = (names.SHORTLISTED, *cards.DRAFTED, *binned.SENT)
NOT_CERTAIN = "rolecrawl was not certain that you moved it"
ONCE_MORE = f"To put them in the bin, move the card to {names.READY_TO_APPLY}, wait ten seconds, and move it back."

# Why a company was not researched again, in fixed words, as they go in an alert too.
MAY_HAVE_CLOSED = "The advert may have closed. "
NO_ADVERT = "The role has no advert to read: its Index note has no link."
FAILED = f"Claude's research failed. Move the card to {names.TO_ADD} to try again."
UNEXPECTED = "Something unexpected stopped it. The watcher's log has the details."
CUT_OFF = f"rolecrawl stopped while Claude was at work on it. Move the card to {names.TO_ADD} to try again."
NOT_SAVED = "rolecrawl could not save that it asks Claude, so it did not. Check that the disk is not full."
NO_BIN = "The bin cannot be used. The Log in the role's Application note says why."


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
        if back.came_from == names.READY_TO_APPLY:  # it had a draft, so its folder is away, or you moved the files
            where = binned.where(cfg, roles.documents_folder(cfg, folder.name))
            _log(
                cfg,
                folder,
                f"the card moved back to {status}. Its CV and cover letter are not in `{where}`, so none moved.",
            )
        return True
    edited = [p.name for p in drafts if p.suffix == ".html" and p.stat().st_mtime > back.since]
    if owed or binned.was_sent(cfg, folder.name, index):
        line = f"you moved the card back to {status}. The employer may have its CV and cover letter, so they stay where they are."
    elif back.documents == cards.LATE:
        line = (
            f"the card moved back to {status} while rolecrawl was not watching. It could have been in {names.APPLIED} "
            f"meanwhile, so its CV and cover letter stay. {ONCE_MORE}"
        )
    elif back.documents == cards.UNSURE:
        line = f"the card moved back to {status}. {NOT_CERTAIN}, so its CV and cover letter stay. {ONCE_MORE}"
    elif edited:
        line = f"`{edited[0]}` changed after you moved the card back to {status}, so the CV and cover letter stay."
    else:
        why = f"You moved the card back to {status}."
        aside = binned.put(cfg, roles.documents_folder(cfg, folder.name), binned.DRAFT, why, drafts)
        line = f"you moved the card back to {status}, so its CV and cover letter are in the bin, {_where(cfg, aside)}"
        _log(cfg, folder, line, letter_gone=True)
        log.info("%s was moved back to %s, so its CV and cover letter went to the bin", folder.name, status)
        return True
    _log(cfg, folder, line)
    log.info("%s moved back to %s, and its CV and cover letter stay: its Log says why", folder.name, status)
    return True


def send_back(cfg: Config, index: Path, status: str, back: cards.Back | None) -> str:
    """Move a card away from To add or Adding, as it is not certain that you moved it there. Returns what to say, or ""."""
    to = back.came_from if back and back.came_from in STAYS else names.SHORTLISTED
    if not draft.set_status(index, to, only_from=status):
        return ""
    line = (
        f"the card was in {status}. {NOT_CERTAIN}, so nothing was taken away, and it is in {to} now. To have the company "
        f"researched again, move it to {names.TO_ADD} once more."
    )
    _log(cfg, index.parent, line)
    return line


def cannot_take(cfg: Config, folder: Path, why: str) -> None:
    """Say in the Log that the documents could not be moved yet. The watcher says it once, and keeps trying."""
    _log(cfg, folder, f"its CV and cover letter could not be moved to the bin yet. {why} rolecrawl keeps trying.")


def _where(cfg: Config, aside: binned.Item) -> str:
    return f"`{binned.where(cfg, aside.folder)}`. {aside.until}."


def _log(cfg: Config, folder: Path, line: str, letter_gone: bool = False) -> None:
    """Add a line to the role's Log, and with `letter_gone` move what the letter used under "Earlier research".

    A Log that cannot be written stops nothing: what it says has happened.
    """
    path = folder / f"{roles.APPLICATION}.md"
    try:
        with note_lock():  # from reading the note to writing it, so no other line in its Log is lost
            old = files.note_text(path) if path.is_file() else ""
            reasons = roles.sections(old)[1].get(roles.REASONS, "")
            stays = draft.USED.split(reasons)[0].strip()
            gone = {roles.REASONS: stays} if letter_gone and stays != reasons else None
            text = roles.application_note(cfg, folder.name, gone, old)
            research.write_if_changed(path, roles.log_line(text, line))
    except (OSError, ValueError, SystemExit) as e:
        log.warning("the Log of %s could not be written: %s", folder.name, e)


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
WAITS = "waits"  # Claude has answered, and the notes cannot take it yet: the watcher tries again, with no second call
MOVED = "moved"  # you moved the card or the role before Claude was asked, so there is nothing to do


@dataclass
class _Notes:
    """The notes of a role as they are to be: their new text, the ones that lose text of rolecrawl's, and what to log."""

    new: dict[Path, str] = field(default_factory=dict)
    loses: list[Path] = field(default_factory=list)
    yours: bool = False  # something that may be yours stays under "Earlier research"
    said: str = ""  # more for the Log


def research_again(cfg: Config, folder: Path) -> Ended:
    """Research the company of a role at Adding again, and move its card on. It never raises for what can go wrong.

    A card you moved meanwhile stays where you put it, and still gets the new research, as that is paid for.
    """
    index = folder / f"{roles.INDEX}.md"
    try:
        ended = _again(cfg, folder, index)
    except FileNotFoundError:
        ended = Ended(MOVED)
    except (Exception, SystemExit):
        log.exception("%s could not be researched again", folder.name)
        ended = _kept(cfg, folder, UNEXPECTED)
    if ended.how == WAITS:
        return ended
    if ended.how == PAUSED:
        draft.set_status(index, names.TO_ADD, only_from=names.ADDING)
    elif index.exists():
        for was in (names.ADDING, names.TO_ADD):  # To add: dragged there again meanwhile, which asks for nothing new
            draft.set_status(index, names.SHORTLISTED, only_from=was)
    cards.ended(folder.name)
    return ended


def cut_off(cfg: Config, folder: Path) -> Ended:
    """End what a stopped watcher left while Claude was being asked: it may be paid for, so it is not asked again."""
    ended = _kept(cfg, folder, CUT_OFF)
    draft.set_status(folder / f"{roles.INDEX}.md", names.SHORTLISTED, only_from=names.ADDING)
    return ended


def _again(cfg: Config, folder: Path, index: Path) -> Ended:
    answer = cards.again(folder.name)[1]
    if answer is None:
        text = files.note_text(index)
        advert, why = _advert(folder, text)
        if advert is None:
            return _kept(cfg, folder, why)
        try:  # before Claude is paid, whether the old research could be moved
            called = [f"{name}.md" for name in (roles.AD, roles.COMPANY, roles.APPLICATION)]
            files.stop_if_too_long(binned.paths(cfg, folder, binned.RESEARCH, called), binned.to_shorten(cfg))
            binned.stop_if_refused(cfg, folder, to_bin=True, to_keep=False)
        except (binned.BinError, files.PathTooLong) as e:
            return _kept(cfg, folder, NO_BIN, str(e))
        if frontmatter(files.note_text(index), "status") not in (names.ADDING, names.TO_ADD):
            return Ended(MOVED)
        if not cards.ask(folder.name):
            return _kept(cfg, folder, NOT_SAVED)
        try:
            research.research_one(advert, cfg)
        except llm.UnavailableError as e:
            return Ended(PAUSED, str(e), isinstance(e, llm.CallLimitError))
        except Exception:
            log.exception("the research of %s failed", folder.name)
            return _kept(cfg, folder, FAILED)
        if not roles.light_sections(advert["research"]):
            return _kept(cfg, folder, FAILED)
        answer = {"research": advert["research"], "advert": "" if advert["src"] == PASTED else advert.get("text") or ""}
        cards.answered(folder.name, answer)
    try:
        _write(cfg, folder, index, answer)
    except FileNotFoundError:
        raise
    except (binned.BinError, files.PathTooLong, OSError) as e:
        return Ended(WAITS, str(e))
    return Ended(DONE)


def _kept(cfg: Config, folder: Path, why: str, in_full: str = "") -> Ended:
    """Say in the Log that the old research stays, with the reason `in_full` when an alert is no place for it."""
    if folder.is_dir():
        _log(cfg, folder, f"the company was not researched again, so the research from before stays. {in_full or why}")
    return Ended(KEPT, why)


def _advert(folder: Path, index: str) -> tuple[Job | None, str]:
    """The role's advert as it is now, under the names its Index has, or None and why it cannot be read.

    An advert you pasted is taken from the Ad note: its page is one rolecrawl could not read.
    """
    role = publish.Role(folder / f"{roles.INDEX}.md", False, index)
    link = frontmatter(index, names.ADVERT.key)
    job: Job = {"co": role.value("company") or folder.name, "title": role.value("role"), "url": link}
    ad = folder / f"{roles.AD}.md"
    note = files.note_text(ad) if ad.is_file() else ""
    if frontmatter(note, "source") == PASTED:
        return job | {"src": PASTED, "text": roles.ad_text(note)}, ""
    if not (page := employer_page(index) or link):
        return None, NO_ADVERT
    found = collect.advert(page, company=job["co"])
    if found.outcome != Outcome.FOUND or found.job is None:
        gone = found.outcome in (Outcome.NO_POSTING, Outcome.NO_ANSWER)
        return None, (MAY_HAVE_CLOSED if gone else "") + READ_PROBLEMS[found.outcome]
    return job | {"src": found.job["src"], "text": found.job.get("text") or ""}, ""


def _write(cfg: Config, folder: Path, index: Path, answer: Mapping[str, Any]) -> None:
    """Put the new research in the role's notes, once copies of those that lose text are in the bin.

    The line for the Log is kept with the answer once the copies are there. So a stop at any point after that goes on
    from it, with no second copies and no second line.
    """
    with note_lock():  # from reading the notes to writing them, so nothing rolecrawl writes in between is lost
        text = files.note_text(index)
        notes = _Notes()
        _company(folder, answer["research"], notes)
        _application(cfg, folder, notes)
        _ad(cfg, folder, text, str(answer.get("advert") or ""), notes)
        line = str(answer.get("line") or "") or _binned(cfg, folder, text, answer["research"], notes)
        cards.answered(folder.name, dict(answer) | {"line": line})
        application = folder / f"{roles.APPLICATION}.md"
        if roles.inline(line) not in roles.sections(notes.new[application])[1].get(roles.LOG, ""):
            notes.new[application] = roles.log_line(notes.new[application], line)
        for path, new in notes.new.items():
            research.write_if_changed(path, new)
        light, company = roles.light_sections(answer["research"]), notes.new[folder / f"{roles.COMPANY}.md"]
        written = {h: t for h, t in roles.sections(company)[1].items() if h in light}
        if (ad := folder / f"{roles.AD}.md") in notes.new:
            written[roles.AD] = roles.ad_text(notes.new[ad])
        cards.wrote(folder.name, written)
    log.info("%s was researched again", folder.name)


def _binned(cfg: Config, folder: Path, index: str, found: dict[str, Any], notes: _Notes) -> str:
    """Put copies of the notes that lose text in the bin. Returns what to log of the whole."""
    line = "the company was researched again."
    if notes.loses:
        why = f"You moved the card back to {names.TO_ADD}, and the company was researched again."
        aside = binned.put(cfg, folder, binned.RESEARCH, why, notes.loses, copies=True)
        line += f" Copies of its notes from before are in the bin, {_where(cfg, aside)}"
    if notes.yours:
        line += f' What may hold words of yours is under "{roles.EARLIER}" in its note.'
    return line + notes.said + _differs(cfg, index, found)


def _company(folder: Path, found: dict[str, Any], notes: _Notes) -> None:
    """The Company note with the new research. Your own sections stay, and so does what you changed."""
    path = folder / f"{roles.COMPANY}.md"
    old = files.note_text(path) if path.is_file() else ""
    top, had = roles.sections(old)
    ours = {h for h in roles.COMPANY_SECTIONS if h in had and cards.is_ours(folder.name, h, had[h])}
    left = {h: text for h, text in had.items() if h not in ours}
    if ours:
        notes.loses.append(path)
    notes.yours |= any(h in left for h in roles.COMPANY_SECTIONS)
    without = roles.with_sections(top, left) if old else ""
    notes.new[path] = roles.company_note(roles.light_sections(found), "light", existing=without)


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
    role = publish.Role(path, False, index)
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


def _differs(cfg: Config, index: str, found: dict[str, Any]) -> str:
    """Where the new research says something else than the Index note, which is not changed: you may have corrected it."""
    said = ""
    rates, has = found.get("values_fit"), frontmatter(index, "values")
    if rates in publish.RATINGS and rates != has:
        said += f" It rates their values {rates}, and `values` in this role's Index is {has or 'empty'}."
    if found.get("open_to_home") == "No":
        said += (
            f" It found the role closed to someone living in {places.country(cfg)['name']}: see Where they hire in the "
            "Company note."
        )
    return said
