"""What rolecrawl knows of each role on the board from one look to the next: cards.json (decision 0042).

The watcher reads a status, never a move. To tell that you moved a card back it must know where the card was, and
that nobody else put it where it is. So this keeps, by the name of the role's folder:

- the last status known, when the note was saved with it, and a fingerprint of the note's other text;
- what a card that was moved back waits to have undone;
- Claude's answer while a company is researched again, so a stop never pays for it twice;
- a fingerprint of each section of research rolecrawl wrote, so what you typed there is told from it.

moved_back() is the one place that decides what a move undoes. Wherever it is not certain, nothing is taken away.
A cards.json that is lost, damaged or cannot be saved makes it uncertain, and stops nothing else.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import asdict, dataclass, replace
from typing import Any

from . import common, names, yaml_text

log = logging.getLogger("cards")
CARDS = "cards.json"  # in the state folder
LOCK_WAIT = 5.0  # seconds to wait for the state lock: a look at the board never hangs on another program
AHEAD = 60.0  # a note's time further ahead of the clock than this was set by a clock that was wrong
# The watcher saw a move happen when it had read the note this many seconds ago or less, and the note was saved this
# many seconds ago or less. Long enough for a sync tool, and for a watcher that starts again after an update.
WATCHED = 2 * 60.0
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
    """Where a role's card was last known to be: its status, when its note was saved, and its other text (rest_of)."""

    status: str
    saved: float
    rest: str
    back: Back | None = None


def moved_back(before: Card | None, after: Card, seen: float, now: float, drafting: bool = False) -> Back | None:
    """What a card's new status undoes, or None for nothing. `before` is what was known of it, None when nothing was.

    `after.saved` is the note's own time, and `seen` is when the watcher last read the note. It counts as your move when
    the note was saved after the last time known, and nothing else in it changed. An old copy that a sync tool brings
    late is older, and one edited on a device that was behind has other changes too. For the documents the watcher
    must also have been looking. A card that is moved back during its draft keeps what that draft writes.
    """
    to_add = after.status == names.TO_ADD
    if after.status != names.SHORTLISTED and not to_add:
        return None
    if before is None:
        return Back("", after.saved) if to_add else None
    waits = before.back.documents if before.back else ""  # moved back twice within the minute: nothing is taken yet
    drafted = not drafting and (before.status in DRAFTED or waits != "")
    if not drafted and not to_add:
        return None
    yours = before.saved < after.saved <= now + AHEAD and before.rest == after.rest
    watched = now - WATCHED <= seen <= now + AHEAD and after.saved >= now - WATCHED
    documents = "" if not drafted else UNSURE if not yours else (waits or TAKE) if watched else LATE
    return Back(before.status, after.saved, documents, research=to_add and yours)


def still_watched(back: Back, seen: float, now: float) -> Back:
    """What waits for a card that has not moved since. When nobody looked for a while, it could have moved meanwhile."""
    unseen = back.documents == TAKE and not now - WATCHED <= seen <= now + AHEAD
    return replace(back, documents=LATE) if unseen else back


def rest_of(text: str) -> str:
    """A fingerprint of an Index note without its status: rolecrawl's own properties, and the text below them.

    Letters and digits alone count. Obsidian writes every property again when you drag a card, with other quotes.
    A property that is not rolecrawl's is left out, as a plugin may date each save in one.
    """
    from .publish import PROPERTIES  # here: publish imports this module

    values = []
    for key in PROPERTIES:
        if key not in ("status", "tags"):
            said = yaml_text.read(text, key)
            values.append(f"{key} {' '.join(yaml_text.as_written(text, key)) if said is None else said}")
    return _hash(_words(" ".join([*values, text.partition("\n---")[2]])))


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
    kept = _entry(role)
    try:
        back = Back(**kept["back"]) if kept.get("back") else None
        card = Card(str(kept["status"]), float(kept["saved"]), str(kept["rest"]), back)
    except (KeyError, TypeError, ValueError):
        return None
    return card if card.status in names.STATUSES else None


def keep(role: str, card: Card) -> None:
    """Keep what is known of a card now. At Adding, that Claude was asked stays known: a stopped watcher left it so."""

    def change(kept: dict[str, Any]) -> dict[str, Any]:
        entry = _without(kept, "back") if card.status == names.ADDING else _over(kept)
        return entry | {k: v for k, v in asdict(card).items() if v is not None}

    _change(role, change)


def told(role: str, status: str, text: str) -> None:
    """rolecrawl itself is about to set this status, in a note with this text: so it is known, and is no move of yours.

    draft.set_status calls it for every status it writes. What waits for a card at To add stays while it is researched.
    """

    def change(kept: dict[str, Any]) -> dict[str, Any]:
        entry = kept if status in (names.TO_ADD, names.ADDING) else _over(kept)
        return entry | {"status": status, "saved": time.time(), "rest": rest_of(text)}

    _change(role, change)


def settled(role: str) -> None:
    """Nothing waits to be undone for this card any more."""
    _change(role, _over)


def taken(role: str) -> None:
    """The documents of a card that was moved back are dealt with. Its research may still wait."""

    def change(kept: dict[str, Any]) -> dict[str, Any]:
        back = _dict(kept.get("back")) | {"documents": ""}
        return kept | {"back": back} if back.get("research") else _over(kept)

    _change(role, change)


def forget_all_but(there: Collection[str]) -> None:
    """Forget the roles that are gone. `there` names those in Roles/ and Archive/: none at all is a vault that is away."""
    if there and set(_table()) - set(there):
        _save(lambda table: {name: entry for name, entry in table.items() if name in there})


# ---------- a company that is researched again ----------


def ask(role: str) -> bool:
    """Say that Claude is about to be asked, before it is. False when that cannot be saved: then it must not be asked."""
    return _change(role, lambda kept: kept | {"again": {"asked": True}})


def answered(role: str, answer: Mapping[str, Any]) -> None:
    """Keep what Claude answered, until the notes have it."""
    _change(role, lambda kept: kept | {"again": {"answer": dict(answer)}})


def ended(role: str) -> None:
    """The notes have the answer, or there is none to come."""
    _change(role, lambda kept: _without(kept, "again"))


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


# ---------- the file ----------

# cards.json as last read, and which file that was: the watcher asks for every card at each look
_read: dict[str, Any] = {}


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _without(kept: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {k: v for k, v in kept.items() if k not in keys}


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
    return _table().get(role, {})


def _change(role: str, change: Callable[[dict[str, Any]], dict[str, Any]]) -> bool:
    return _save(lambda table: table | {role: change(table.get(role, {}))})


def _save(change: Callable[[dict[str, dict[str, Any]]], dict[str, dict[str, Any]]]) -> bool:
    """Change cards.json, and say whether that was done. A failure is logged: it only makes the watcher uncertain."""
    try:
        with common.locked(LOCK_WAIT):
            try:
                common.update_state(CARDS, lambda table: change(_sound(table)), {})
            except ValueError:  # damaged: started again, so nothing is known of any card
                common.saved(CARDS).unlink(missing_ok=True)
                common.update_state(CARDS, lambda table: change(_sound(table)), {})
    except (OSError, common.StateBusyError) as e:
        log.info("%s could not be saved, so a card that is moved back now may keep its documents: %s", CARDS, e)
        return False
    return True
