"""What rolecrawl knows of each role on the board from one look to the next: cards.json (decision 0042).

The watcher reads a status, never a move. To tell that you moved a card back it must know where the card was, and
that nobody else put it where it is. So this keeps, by the name of the role's folder:

- the last status known, when the note was saved with it, and a fingerprint of the note's other text;
- what a card that was moved back waits to have undone;
- what came of asking Claude while a company is researched again, so nothing is paid for twice;
- a fingerprint of each section of research rolecrawl wrote, so what you typed there is told from it;
- the day you moved a card to Applied, until its note has that date, and whether a card ever left Applied or a later
  column with no date there (decision 0043).

moved_back() is the one place that decides what a move undoes. Wherever it is not certain, nothing is taken away.
A cards.json that is lost, damaged or cannot be saved makes it uncertain, and stops nothing else. What came of asking
Claude is held in memory until it can be saved. So is that a card may have left Applied with no date.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

from . import common, names, roles, yaml_text
from .binned import SENT
from .liveness import frontmatter

log = logging.getLogger("cards")
CARDS = "cards.json"  # in the state folder
LOCK_WAIT = 5.0  # seconds to wait for the state lock: a look at the board never hangs on another program
AHEAD = 60.0  # a note's time further ahead of the clock than this was set by a clock that was wrong
# The watcher saw a move happen when it had read the note this many seconds ago or less, and the note was saved this
# many seconds ago or less. Long enough for a sync tool, and for a watcher that starts again after an update.
WATCHED = 2 * 60.0
SLIP = 60.0  # seconds: a card dragged to Applied or a later column and out of it within this had slipped
# Seconds that what waits for a role is kept once its folder is gone, from when its note was last saved. You may have
# deleted the role, and Claude's answer is not kept for good then.
GONE_FOR = 30 * 24 * 3600.0
DRAFTED = (names.READY_TO_APPLY, names.DRAFT_FAILED)  # the columns a finished draft leaves a card in
# What becomes of the documents of a card that was moved back
TAKE = "take"
LATE = "late"  # they stay: the card could have been in Applied while nobody looked
UNSURE = "unsure"  # they stay: it may not have been you who moved it


@dataclass(frozen=True)
class Back:
    """A card that was moved back: the column it came from, when, and what to undo once its minute is over.

    `came_from` is "" when it is not known. `documents` is "" when there are none to take, and otherwise TAKE, LATE or
    UNSURE. `research` says that the company is to be researched again: only for a card at To add that you moved there.
    """

    came_from: str
    since: float
    documents: str = ""
    research: bool = False


@dataclass(frozen=True)
class Card:
    """Where a role's card was last known to be: its status, when its note was saved, and its other text (rest_of).

    `link` says which advert it is about (advert_in). By that a role is known again once you rename its folder, and is
    told from another that gets the name. `applied` is the day you moved it to Applied, until its note has that date, or
    "". `sent` is when it came to Applied or a later column, or 0 when it is in none of them or nobody knows. `undated`
    says that it has left those columns with no date in its note: it may be an application of long ago, so it is never
    dated.
    """

    status: str
    saved: float
    rest: str
    back: Back | None = None
    link: str = ""
    applied: str = ""
    sent: float = 0.0
    undated: bool = False


def moved_back(before: Card | None, after: Card, seen: float, now: float, drafting: bool = False) -> Back | None:
    """What a card's new status undoes, or None for nothing. `before` is what was known of it, None when nothing was.

    `after.saved` is the note's own time, and `seen` is when the watcher last read the note. It counts as your move when
    the note was saved after the last time known, and nothing else in it changed. An old copy that a sync tool brings
    late is older, and one edited on a device that was behind has other changes too. For the documents the watcher
    must also have been looking. A card that is moved back during its draft keeps what that draft writes.

    No card belongs in Adding, so one you put there is sent back. Where it came from is kept, as from To add: it can
    go on from either within its minute, and nothing is taken yet.
    """
    to_add, on_the_way = after.status == names.TO_ADD, (names.TO_ADD, names.ADDING)
    if after.status not in (names.SHORTLISTED, *on_the_way):
        return None
    if before is None:
        return Back("", after.saved) if to_add else None
    waits = before.back.documents if before.back else ""
    came_from = before.status
    if before.status in on_the_way:
        came_from = before.back.came_from if before.back else ""
    drafted = not drafting and (before.status in DRAFTED or waits != "")
    if not drafted and after.status == names.SHORTLISTED:
        return None
    yours = before.saved < after.saved <= now + AHEAD and before.rest == after.rest
    watched = _was_looking(after, seen, now)
    documents = "" if not drafted else UNSURE if not yours else (waits or TAKE) if watched else LATE
    return Back(came_from, after.saved, documents, research=to_add and yours)


def _was_looking(after: Card, seen: float, now: float) -> bool:
    """Whether the watcher saw a move happen: it had just read the note, and the note was saved just now."""
    return now - WATCHED <= seen <= now + AHEAD and after.saved >= now - WATCHED


def still_watched(back: Back, seen: float, now: float) -> Back:
    """What waits for a card that has not moved since. When nobody looked for a while, it could have moved meanwhile."""
    unseen = back.documents == TAKE and not now - WATCHED <= seen <= now + AHEAD
    return replace(back, documents=LATE) if unseen else back


def clock_put_right(card: Card, now: float) -> Card:
    """A card with no time far ahead of the clock: one was kept while this computer's clock was ahead.

    Until that time came, no move of yours would be later than it. An old copy is still older than now, or has a time
    ahead itself, which counts for nothing.
    """
    if card.saved <= now + AHEAD:
        return card
    back = card.back and replace(card.back, since=min(card.back.since, now))
    return replace(card, saved=now, back=back, applied="")  # nobody knows the day of a move by that clock


def with_day_applied(before: Card | None, after: Card, text: str, seen: float, now: float) -> Card:
    """The card as it is now, with the day you moved it to Applied when that is known. `text` is its note.

    `before`, `seen` and `now` are as in moved_back(). It is the day the note was saved with the move, which a sync
    tool keeps. Nobody knows the day for a card that was in Applied or a later column before, nor for an old copy that
    arrives late. Nor for one that moved while the watcher was not looking, when the note has other changes too, or may
    have: the last of them set its time, days after the move perhaps.
    """
    after = _followed(before, after, text)
    if before is None or after.status != names.APPLIED:
        return after
    if before.status in SENT:
        return replace(after, applied=before.applied)
    only_moved = before.rest == after.rest and not _moments_of_yours(text)
    if after.undated or after.saved <= before.saved or not (only_moved or _was_looking(after, seen, now)):
        return after
    return replace(after, applied=date.fromtimestamp(after.saved).isoformat())


def _followed(before: Card | None, after: Card, text: str) -> Card:
    """The card as it is now, with when it came to Applied or a later column, and whether it has left them undated.

    A card that was there for less than a minute had slipped. With no known time, or one still to come, which a clock
    that was ahead gave it, it counts as there for long.
    """
    if before is None:  # was_there_undated() has said what is known of it
        return after
    was_sent, is_sent = before.status in SENT, after.status in SENT
    sent = 0.0 if not is_sent else before.sent if was_sent else after.saved
    left = was_sent and not is_sent and not 0 <= after.saved - before.sent < SLIP
    return replace(after, sent=sent, undated=before.undated or after.undated or (left and _has_no_date(text)))


def _has_no_date(text: str) -> bool:
    return yaml_text.read(text, "applied") == ""


def rest_of(text: str) -> str:
    """A fingerprint of an Index note without its status: every other property, yours too, and the text below them.

    Letters and digits alone count. Obsidian writes every property again when you drag a card, with other quotes.
    A date or a time in a property that is not rolecrawl's is left out, as a plugin may date each save in one.

    What init changes in an older note (decision 0044) changes nothing here. The reason counts under its earlier name
    whichever the note has, and rolecrawl's own tag whether or not it is there still: so it was in every note when the
    version before kept its fingerprints. `website`, which came later, counts once there is something in it.
    """
    from .layout import CSS_CLASS  # here: all three import this module
    from .properties import OWN_TAGS
    from .publish import PROPERTIES, Role

    apart = {"status", "tags", names.DEALBREAKER.key, names.WHY_NOT, *_moments_of_yours(text)}
    values = {key: _value(text, key) for key in {*PROPERTIES, *yaml_text.keys(text)} - apart}
    values[names.WHY_NOT] = Role(Path(), False, text).dealbreaker
    own = OWN_TAGS[roles.INDEX]
    yours = re.sub(rf"(?<![\w/-]){own}(?![\w/-])", " ", _value(text, "tags"))
    values["tags"] = f"{own} {yours}"  # first, wherever it is among them
    if CSS_CLASS in values.get("cssclasses", ""):  # rolecrawl's own, which only a note from decision 0067 on has
        values["cssclasses"] = values["cssclasses"].replace(CSS_CLASS, " ")
    newer = {"cssclasses", names.WEBSITE.key}
    said = [f"{key} {value}" for key, value in sorted(values.items()) if key not in newer or _words(value)]
    return _hash(_words(" ".join([*said, text.partition("\n---")[2]])))


def _moments_of_yours(text: str) -> set[str]:
    """The properties that are not rolecrawl's and hold a date or a time. Their changes are not in rest_of()."""
    from .publish import PROPERTIES  # here: publish imports this module

    yours = {*yaml_text.keys(text)} - {*PROPERTIES, "tags", names.WHY_NOT}
    return {key for key in yours if is_moment(_value(text, key))}


def _value(text: str, key: str) -> str:
    """What a property says, or the lines it is written in when that is not one value."""
    said = yaml_text.read(text, key)
    return " ".join(yaml_text.as_written(text, key)) if said is None else said


def _names(full: str) -> set[str]:
    return {name for word in full.split() for name in (word, word[:3])}


_MONTHS = _names("january february march april may june july august september october november december")
_IN_A_MOMENT = _MONTHS | _names("monday tuesday wednesday thursday friday saturday sunday")
_IN_A_MOMENT |= {"st", "nd", "rd", "th", "t", "z", "am", "pm", "utc", "gmt"}
_DATE_OR_TIME = re.compile(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4}|\d{1,2}:\d{2}")


def is_moment(text: str) -> bool:
    """Whether a property's text is a date or a time and nothing else, in digits or with English names."""
    words = re.findall(r"\d+|[^\W\d_]+", text.lower())
    if re.search(r"[^\w\s,:./+-]", text) or not all(word.isdecimal() or word in _IN_A_MOMENT for word in words):
        return False
    month_and_year = not _MONTHS.isdisjoint(words) and any(word.isdecimal() and len(word) == 4 for word in words)
    return month_and_year or bool(_DATE_OR_TIME.search(text))


def same_words(a: str, b: str) -> bool:
    """Whether two texts have the same letters and digits in the same order, whatever stands between them."""
    return _words(a) == _words(b)


def _words(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text))


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()[:16]


# ---------- what is kept ----------


def known(role: str) -> Card | None:
    """What was last known of a role's card, or None when nothing sound is kept."""
    return _card({} if role in _lost else _entry(role))


def _card(kept: Mapping[str, Any]) -> Card | None:
    """The card an entry describes, or None when it is damaged."""
    try:
        card = Card(
            status=str(kept["status"]),
            saved=float(kept["saved"]),
            rest=str(kept["rest"]),
            back=Back(**kept["back"]) if kept.get("back") else None,
            link=str(kept.get("link") or ""),
            applied=date.fromisoformat(kept["applied"]).isoformat() if kept.get("applied") else "",
            sent=float(kept.get("sent", 0)),
            undated=kept.get("undated") is True,
        )
    except (KeyError, TypeError, ValueError):
        return None
    return card if card.status in names.STATUSES else None


def keep(role: str, card: Card) -> None:
    """Keep what is known of a card now. At Adding, that Claude was asked stays known: a stopped watcher left it so."""

    def change(kept: dict[str, Any]) -> dict[str, Any]:
        entry = _without(kept, "back") if card.status == names.ADDING else _over(kept)
        return entry | {k: v for k, v in asdict(card).items() if v is not None}

    _know(role, change)


def added(role: str) -> None:
    """A new role is about to get this name: what is kept of an older one, which is in Archive, is not about it."""
    _held.pop(role, None)
    _lost.pop(role, None)
    if not _change(role, lambda _: {"undated": False}):  # said, so nobody asks the bin, which counts the older one's
        _lost[role] = False


def met(role: str, text: str) -> None:
    """Drop what is kept under this name if it is about another advert than this Index note.

    You can give a folder the name of a role you deleted, and nothing that waits for that one may be done to this one.
    A role whose link you change looks the same, and loses what waits for it too. An answer that says what it is `for`
    stays, as undo.research_again compares that itself. That a card of this name may have left Applied with no date
    stays, and so do the fingerprints of research: neither ever takes anything away.
    """
    entry = _entry(role)
    card = _card(entry)
    if card is None or card.link == advert_in(text):
        return
    past, answer = _past(role, entry), again(role)[1]
    answer = answer if answer and "for" in answer else None
    stays = ({"wrote": entry["wrote"]} if "wrote" in entry else {}) | ({"undated": True} if past else {})
    stays |= _answer(answer)
    if _save(lambda table: table | {role: stays}):
        _held.pop(role, None)
        _lost.pop(role, None)
    else:
        _held[role], _lost[role] = answer, past


def told(role: str, status: str, text: str, was: str = "") -> None:
    """rolecrawl itself is about to set this status, in a note with this text: so it is known, and is no move of yours.

    draft.set_status calls it for every status it writes. What waits for a card at To add stays while it is researched.
    `was` is the status the note has until then, which the watcher may not have seen: you can have moved it since.
    """
    met(role, text)

    def change(kept: dict[str, Any]) -> dict[str, Any]:
        entry = kept if status in (names.TO_ADD, names.ADDING) else _over(kept)
        before = None if role in _lost else _card(kept)
        old = _past(role, kept) if before is None else before.undated
        unseen = was in SENT and (before is None or before.status not in SENT)
        undated = (old or unseen) and _has_no_date(text)
        card = Card(status, time.time(), rest_of(text), link=advert_in(text), undated=undated)
        card = _followed(before, card, text)
        not_said = {"undated"} if _nobody_said(kept) and not card.undated else set()
        return entry | {k: v for k, v in asdict(card).items() if k not in {"back", "applied", *not_said}}

    _know(role, change)


def as_known(role: str) -> Callable[[], None]:
    """Keep what is known of a role's card now. Call what comes back when a write that was `told` came to nothing.

    Without that, a card you moved at that very moment would look like one you moved back, and its draft would go.
    """
    entry, lost = _entry(role), _lost.get(role)

    def put_back() -> None:
        if lost is None:
            _know(role, lambda _: entry)
        else:  # nothing was known of it, as the file could not be saved
            _lost[role] = lost

    return put_back


def advert_in(text: str) -> str:
    """Which advert an Index note is about: its link, or the company and the job title where the note has none."""
    link, company, title = (yaml_text.read(text, key) or "" for key in (names.ADVERT.key, "company", "role"))
    return link or ", ".join(filter(None, (company, title)))


def role_in(text: str, ad: str) -> str:
    """Which role an Index note is about whatever its link says: a fingerprint of the company, the job title and the Ad.

    "" when any of them is missing. An employer can have two adverts for one title, so the title alone tells nothing.
    """
    said = [yaml_text.read(text, "company") or "", yaml_text.read(text, "role") or "", _words(ad)]
    return _hash("\n".join(said)) if all(said) else ""


def was_there_undated(role: str, text: str, sent: Callable[[], bool]) -> bool:
    """Whether a card may have left Applied or a later column before, with no date in its note.

    What the file says of it, when that is out of date or damaged, is still enough for this. When it says nothing, as
    for a role from before this was kept, `sent` is asked: binned.was_sent, which goes by the mark beside the documents.
    """
    entry = _entry(role)
    return _has_no_date(text) and (_past(role, entry) or (_nobody_said(entry) and sent()))


def asked(role: str, before: Card | None, after: Card, text: str, sent: Callable[[], bool]) -> Card:
    """The card as it is now, with whether it has left Applied or a later column undated. `sent` is as above.

    One that is there, as far as is known, has not left yet: whether it does so undated shows then.
    """
    if (before or after).status in SENT:
        return after
    return replace(after, undated=was_there_undated(role, text, sent))


def unasked(role: str) -> bool:
    """Whether nobody has said yet if this card left Applied or a later column with no date."""
    return _nobody_said(_entry(role))


def restored(role: str, text: str) -> None:
    """A role is about to leave Archive, with this Index note. You may have applied for it long ago.

    That is so unless its card is known: by its advert too, as a later role can have had its name.
    """
    card = known(role)
    if card is None or card.link != advert_in(text):
        _know(role, lambda kept: kept | {"undated": True})


def before_a_rewrite(role: str, text: str, saved: float, seen: float, sent: Callable[[], bool]) -> bool:
    """Keep what is known of a card whose note init is about to write again. False when the note has to wait.

    `text` is the note as files.note_text reads it, `saved` when it was saved, and `seen` when the watcher last read it.
    `sent` is as in was_there_undated(), and asked here too: what is kept says of every card whether it left undated.
    A move that the watcher has not seen yet is judged by that time, and kept. By the time of init's own write, any move,
    and any old copy a sync tool brought late, would look like one you made just now. So a note is not written while
    that cannot be saved. A card of which nothing is known stays so.
    """
    kept, status, now = known(role), frontmatter(text, "status"), time.time()
    if kept is not None and status in names.STATUSES:
        before = clock_put_right(kept, now)
        # As the watcher does at its next look (watch.moved_back)
        card = Card(status, max(before.saved, min(saved, now)), rest_of(text), before.back, advert_in(text))
        card = asked(role, before, card, text, sent)
        if status != before.status:
            card = replace(card, back=moved_back(before, replace(card, saved=saved), seen, now))
        keep(role, with_day_applied(before, card, text, seen, now))
    return role not in _lost


def after_a_rewrite(role: str, text: str, saved: float) -> None:
    """Keep that init has written this text in a card's note, at this time: so the write is no move of yours."""
    card = known(role)
    if card is not None and card.status == frontmatter(text, "status"):
        keep(role, replace(card, saved=saved, rest=rest_of(text)))


def settled(role: str) -> None:
    """Nothing waits to be undone for this card any more."""
    _know(role, _over)


def taken(role: str) -> None:
    """The documents of a card that was moved back are dealt with. Its research may still wait."""

    def change(kept: dict[str, Any]) -> dict[str, Any]:
        back = _dict(kept.get("back")) | {"documents": ""}
        return kept | {"back": back} if back.get("research") else _over(kept)

    _know(role, change)


def dated(role: str) -> None:
    """The note of a card in Applied has its date, or there is none to give it, so nothing waits to be written there."""
    _know(role, lambda kept: _without(kept, "applied"))


def forget_all_but(there: Collection[str], at_work: Collection[str] = ()) -> None:
    """Forget the roles that are gone. `there` names those in Roles/ and Archive/: none at all is a vault that is away.

    One in `at_work` is not gone, nor is one for which something waits: you may have renamed its folder, and carry()
    takes what is kept of it to the new name.
    """
    if not there:
        return
    gone = {role for role in {*_table(), *_held, *_lost} - {*there, *at_work} if not _waits(role)}
    if gone and _save(lambda table: {role: entry for role, entry in table.items() if role not in gone}):
        for role in gone:
            _held.pop(role, None)
            _lost.pop(role, None)


def _waits(role: str) -> bool:
    """Whether an answer of Claude's or a move still has to reach this role's notes, from less than GONE_FOR ago."""
    card = _card(_entry(role))
    return card is not None and time.time() - card.saved < GONE_FOR and waits(role)


def waits(role: str) -> bool:
    """Whether an answer of Claude's, a move or a date is still to be dealt with for this role."""
    card = _card(_entry(role))
    return any(again(role)) or (card is not None and (card.back is not None or card.applied != ""))


def any_known() -> bool:
    """Whether a role was ever on the board, as far as cards.json knows."""
    return bool(_table())


def once_called(advert: str, is_there: Callable[[str], bool]) -> str:
    """The name a role had before you renamed its folder, or "": one that is gone, and had this advert (advert_in)."""
    gone = (name for name, entry in _table().items() if advert and entry.get("link") == advert and not is_there(name))
    return next(gone, "")


def carry(was: str, role: str) -> None:
    """Keep what is known of a role under the new name of its folder, what came of asking Claude above all.

    When that cannot be saved, it is called again at each look. An answer held for the new name by then is the later one.
    """
    entry, past = _entry(was), _lost.get(was)
    if role in _held:
        entry = _without(entry, "again") | _answer(_held[role])
    if _save(lambda table: {name: kept for name, kept in table.items() if name != was} | {role: entry}):
        _held.pop(role, None)
        since = _lost.pop(role, False)  # what the card did under its new name before this
        if past is not None or since:
            _lost[role] = past or since
        _lost.pop(was, None)
    else:
        _lost[role] = _lost.get(role, False) or _past(was, entry)
        if came := _dict(entry.get("again")).get("answer"):
            _held[role] = came
    _held.pop(was, None)


# ---------- a company that is researched again ----------


def ask(role: str) -> bool:
    """Say that Claude is about to be asked, before it is. False when that cannot be saved: then it must not be asked."""
    return _change(role, lambda kept: kept | {"again": {"asked": True}})


def answered(role: str, answer: Mapping[str, Any]) -> None:
    """Keep what came of asking Claude until the notes have it: in memory, when cards.json cannot take it."""
    if not _change(role, lambda kept: _without(kept, "again") | _answer(answer)):
        _held[role] = dict(answer)


def ended(role: str) -> None:
    """The notes have the answer, or there is none to come. Known in memory too, so it is never written there twice."""
    if not _change(role, lambda kept: _without(kept, "again")):
        _held[role] = None


def again(role: str) -> tuple[bool, dict[str, Any] | None]:
    """Whether Claude was asked with no answer kept, and the answer when there is one."""
    kept = _entry(role).get("again")
    if not isinstance(kept, dict):
        return False, None
    answer = kept.get("answer")
    return (False, answer) if isinstance(answer, dict) else (kept.get("asked") is True, None)


# ---------- what rolecrawl wrote ----------


def wrote(role: str, sections: Mapping[str, str]) -> None:
    """Keep a fingerprint of text rolecrawl has just written in a role's notes, by its section's heading."""
    marks = {heading: _hash(text.strip()) for heading, text in sections.items()}
    _change(role, lambda kept: kept | {"wrote": _dict(kept.get("wrote")) | marks})


def is_ours(role: str, heading: str, text: str) -> bool:
    """Whether a section is word for word what rolecrawl last wrote there. Anything else may hold words of yours."""
    return _dict(_entry(role).get("wrote")).get(heading) == _hash(text.strip())


def is_yours(role: str, heading: str, text: str) -> bool:
    """Whether rolecrawl wrote this section and its words are others now, so some are yours.

    False too for a section it kept nothing of, as in a role from before it did: then nobody knows.
    """
    mark = _dict(_entry(role).get("wrote")).get(heading)
    return mark is not None and mark != _hash(text.strip())


# ---------- the file ----------

# These stand for the file, which draft, publish and the watcher all reach by a role's name alone: so they are the
# module's, as the file is.
# cards.json as last read, and which file that was: the watcher asks for every card at each look
_read: dict[str, Any] = {}
# What came of asking Claude that cards.json could not take yet, by role, or None once the notes have it. It counts
# before what the file says, and goes there with the role's next change.
_held: dict[str, dict[str, Any] | None] = {}
# Roles whose last known place could not be saved. What the file says of them is out of date, so nothing is known but
# this: whether each may have left Applied or a later column before, as such a card is never dated.
_lost: dict[str, bool] = {}
# Set while cards.json cannot be saved, so that the log says it once, and again only after a save has worked.
_refused = threading.Event()


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _without(kept: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {k: v for k, v in kept.items() if k not in keys}


def _answer(answer: Mapping[str, Any] | None) -> dict[str, Any]:
    return {} if answer is None else {"again": {"answer": dict(answer)}}


def _over(kept: dict[str, Any]) -> dict[str, Any]:
    """An entry with nothing left to undo. An answer of Claude's stays until the notes have it, as it is paid for."""
    return _without(kept, "back", *([] if "answer" in _dict(kept.get("again")) else ["again"]))


def _table() -> dict[str, dict[str, Any]]:
    """Every role's entry in cards.json, without any that is damaged. Read again only once the file has changed."""
    path = common.saved(CARDS)
    try:
        st = path.stat()
        now_is = (str(path), st.st_ino, st.st_mtime_ns, st.st_size)
        if _read.get("is") != now_is:
            _read.update({"is": now_is, "table": _sound(common.load_state(CARDS, {}))})
    except (OSError, ValueError):
        return {}
    table: dict[str, dict[str, Any]] = _read["table"]
    return table


def _sound(table: Any) -> dict[str, dict[str, Any]]:
    return {role: entry for role, entry in _dict(table).items() if isinstance(entry, dict)}


def _entry(role: str) -> dict[str, Any]:
    entry = _table().get(role, {})
    return _without(entry, "again") | _answer(_held[role]) if role in _held else entry


def _change(role: str, change: Callable[[dict[str, Any]], dict[str, Any]]) -> bool:
    """Change one role's entry, with what is held in memory for it. Says whether that was saved."""
    waits = role in _held
    held = _held.get(role)

    def whole(table: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        entry = table.get(role, {})
        return table | {role: change(_without(entry, "again") | _answer(held) if waits else entry)}

    saved = _save(whole)
    if saved and waits and _held.get(role) is held:
        _held.pop(role, None)
    return saved


def _know(role: str, change: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
    """Change what is known of where a card is. When that cannot be saved, nothing is known of it until it can."""
    if _change(role, change):
        _lost.pop(role, None)
    else:
        _lost[role] = _lost.get(role, False) or _was_there(change(_entry(role)))


def _nobody_said(entry: Mapping[str, Any]) -> bool:
    return "undated" not in entry


def _was_there(entry: Mapping[str, Any]) -> bool:
    return entry.get("status") in SENT or entry.get("undated") is True


def _past(role: str, entry: Mapping[str, Any]) -> bool:
    """Whether a role was ever known in Applied or a later column: from memory when the file is out of date."""
    return _lost.get(role, _was_there(entry))


def _save(change: Callable[[dict[str, dict[str, Any]]], dict[str, dict[str, Any]]]) -> bool:
    """Change cards.json, and say whether that was done. A failure is logged: it only makes the watcher uncertain."""
    try:
        with common.locked(LOCK_WAIT):
            before = _table()
            try:
                after = common.update_state(CARDS, lambda table: change(_sound(table)), {})
            except ValueError:  # damaged: started again, so nothing is known of any card
                common.saved(CARDS).unlink(missing_ok=True)
                after = common.update_state(CARDS, lambda table: change(_sound(table)), {})
    except (OSError, common.StateBusyError) as e:
        if not _refused.is_set():  # the watcher tries again at each look, for every card
            log.info("%s could not be saved, so a card that is moved back now may keep its documents: %s", CARDS, e)
        _refused.set()
        return False
    if after != before:  # with nothing to change nothing is written, which says nothing of the disk
        _refused.clear()
    return True
