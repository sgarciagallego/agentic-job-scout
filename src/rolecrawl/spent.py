"""A card you added goes to the bin once its role is in the tracker (decision 0048).

The watcher writes each such card down in watch.json, as Spent, before the card says Added. Once it has been there for
a minute, take() puts its note in the bin and says in the role's Log where it is. A card that is not certain to be
spent stays where it is, for good.

The entry in watch.json goes last, when take() or gone() has ended. What either raises means that it is to be tried
again. So a stop after the note has moved and before the Log says so goes on from there: gone() finds it in the bin.
"""

from __future__ import annotations

import hashlib
import html
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import binned, cards, files, layout, names, roles, ui, vault_files, yaml_text
from .settings_file import Config
from .yaml_text import frontmatter, set_field

log = logging.getLogger("watch")
WHAT = "Card you added"  # what it is called in the bin
WHY = "You added an advert with this card, and its role is in the tracker."
# Seconds a card stays at Added, so that a sync tool has carried that change before the note goes. Two changes within
# seconds can leave it with a conflict.
AFTER = 60.0
OURS = ("status", names.WHY_FAILED.key, names.ADDED_LINK.key)  # the properties the watcher writes in a card
DAY = 24 * 3600.0


@dataclass(frozen=True)
class Spent:
    """A card whose note is to go to the bin: its role's name, a fingerprint of what it says, and since when."""

    role: str
    says: str
    since: float


def is_sound(entry: Any) -> bool:
    """Whether an entry of watch.json has all that a Spent holds. One with a time to come is from a wrong clock."""
    return (
        isinstance(entry, dict)
        and entry.keys() == {"role", "says", "since"}
        and all(isinstance(entry[key], str) and entry[key] for key in ("role", "says"))
        and isinstance(entry["since"], int | float)
        and 0 <= entry["since"] <= time.time() + DAY
    )


def from_saved(entries: dict[str, Any]) -> dict[str, Spent]:
    """The cards that watch.json holds, by their files' names, from the entries that are sound."""
    return {name: Spent(**due) for name, due in entries.items()}


def said(text: str) -> str:
    """A fingerprint of a card's whole text without what the watcher writes in it: its status and two properties."""
    for field in OURS:
        text = set_field(text, field, "")  # on one line, however it was written
    head, sep, body = text.partition("\n---")
    yours = [line for line in head.split("\n") if line not in {f'{field}: ""' for field in OURS}]
    return hashlib.sha256("\n".join([*yours, sep + body]).encode()).hexdigest()[:16]


def take(cfg: Config, stub: Path, due: Spent) -> None:
    """Put the note of a card at Added in the bin, and say so in the Log of its role.

    It stays when it is not certain to be spent: it left Added, you typed in it since it was taken for adding, its role
    is not there, or that role lacks something of yours in it. So does one that has come back since yesterday, the same
    to the byte, or a sync tool and rolecrawl could pass it back and forth without end. Raises binned.BinError or
    files.PathTooLong when it cannot be moved, with nothing changed.
    """
    text, home = files.note_text(stub), _home(cfg, due.role)
    if home is None or frontmatter(text, "status") != names.ADDED or said(text) != due.says:
        log.info("%s stays in Roles/: you changed it since it was added, or its role is not there", stub.name)
        return
    if not _role_has_all(home, text):
        log.info("%s stays in Roles/: it holds something that its role does not have", stub.name)
        return
    _stop_if_away(cfg)
    if _came_back(cfg, stub, due):
        log.info("%s stays in Roles/: it is in the bin already, and has come back", stub.name)
        return
    _say(cfg, home, stub.name, binned.put(cfg, home, WHAT, WHY, [stub], back=stub.parent))


def gone(cfg: Config, name: str, due: Spent) -> None:
    """End a card whose note is no longer in Roles/. If it is in the bin, a stop came before the Log said so.

    Otherwise you moved, renamed or deleted it. Raises binned.BinError while the bin is away, as nobody can tell then.
    """
    _stop_if_away(cfg)
    item, home = binned.put_since(cfg, due.role, WHAT, due.since, file=name), _home(cfg, due.role)
    if item and home:
        _say(cfg, home, name, item)


def cannot_take(cfg: Config, name: str, due: Spent, why: str) -> None:
    """Say in the role's Log that a card could not be moved yet. The watcher says it once, and keeps trying."""
    line = f'your card "{Path(name).stem}" was for this role, and could not be moved to the bin yet. {why} rolecrawl keeps trying.'
    try:
        if home := _home(cfg, due.role):
            _log(cfg, home, line)
    except (OSError, ValueError, SystemExit) as e:
        log.warning("the Log of %s could not be written: %s", due.role, e)


def _role_has_all(home: Path, text: str) -> bool:
    """Whether a role has all that you put in its card. `home` is the folder with its notes, and `text` the card's.

    The text below the properties must be the advert in the Ad note, to the letter: cleaning an advert takes out what
    looks like a tag, such as an address in <...>, and all past its limit. A property of your own with a value, or a
    comment beside one, is nowhere else.
    """
    head = text.partition("\n---")[0]
    own = {"status", *roles.STUB_PROPERTIES}
    if re.search(r"(?m)(?:^|\s)#", head) or any(
        key not in own and not yaml_text.is_empty(text, key) for key in yaml_text.keys(text)
    ):
        return False
    ad = home / f"{roles.AD}.md"
    pasted = _letters(html.unescape(html.unescape(roles.stub_body(text))))  # twice, as listings.clean does
    return not pasted or pasted == _letters(roles.ad_text(files.note_text(ad) if ad.is_file() else ""))


def _letters(text: str) -> str:
    """The letters and digits of a text, in any script, with nothing between them."""
    return "".join(filter(str.isalnum, text))


def _came_back(cfg: Config, stub: Path, due: Spent) -> bool:
    """Whether the bin has this very note since yesterday, from before it was added this time.

    One from since then is no such note: a move to another disk was cut off once its copy was there.
    """
    return bool(
        binned.put_since(cfg, due.role, WHAT, time.time() - DAY, [stub])
        and not binned.put_since(cfg, due.role, WHAT, due.since, [stub])
    )


def _home(cfg: Config, role: str) -> Path | None:
    """The folder with a role's notes, on the board or in Archive/, or None when it is in neither."""
    homes = (Path(cfg["roles_dir"]) / role, roles.archive_dir(cfg) / role)
    return next((home for home in homes if (home / f"{roles.INDEX}.md").is_file()), None)


def _stop_if_away(cfg: Config) -> None:
    """Raise binned.BinError when documents_dir, where the bin is, is out of reach. init makes it, so it was there.

    binned.put would make it again, and the drive would hide the note once it is back. A folder that is itself the place
    of a drive is there and empty then. That counts as away only while a card on the board is in a column that a draft
    leads to. Otherwise the note goes there, and nothing is lost: the advert is in the role's Ad note.
    """
    docs = Path(cfg["apps_dir"]) if cfg.get("apps_dir") else None
    if docs and not (docs.is_dir() and (any(docs.iterdir()) or not _any_drafted(cfg))):
        raise binned.BinError(f"documents_dir, {ui.short(docs)}, is not there, or its drive is not. {binned.STAYED}")


def _any_drafted(cfg: Config) -> bool:
    """Whether a card on the board was last known in a column that a draft leads to."""
    known = (cards.known(roles.name_of(index)) for index in roles.index_notes(cfg))
    return any(card and card.status in (*cards.DRAFTED, *names.SENT) for card in known)


def _say(cfg: Config, home: Path, name: str, item: binned.Item) -> None:
    where = binned.where(cfg, item.folder)
    line = f'your card "{Path(name).stem}" was for this role. It and the text in it are in the bin, `{where}`. {item.until}.'
    _log(cfg, home, line)
    log.info("the card %s went to the bin, as its role is there: %s", name, home.name)


def _log(cfg: Config, home: Path, line: str) -> None:
    """Add a line to a role's Log, once however often it is given.

    The rest of the note stays as it is. An archived role's list of documents would be emptied by making it again.
    """
    path = home / f"{roles.APPLICATION}.md"

    def logged(now: str) -> str:
        if not now and not layout.fixed(home):
            return roles.log_line(roles.application_note(cfg, home.name), line)
        old = now or layout.application_note(cfg, home.name)
        return now if layout.is_logged(old, line) else layout.log_line(old, line)

    vault_files.change_note(path, logged, make=True)
