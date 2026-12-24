"""Why your rules left an advert out, in words: the setting behind each rule, and the entry of it that matched.

gate.broken finds every rule an advert breaks. A run stops at the first, and saves its settings and what matched in the
day's discards file. The run note, the note of a role you added by hand and what a command prints all take their words
from here.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from .gate import Broken
from .settings import SETTINGS

# What is said of a rule broken through a setting, or through that setting whatever the rule (""). {words} is what
# matched, and each setting's name is in braces.
WORDING: dict[tuple[str, str], str] = {
    ("", "job_titles"): "its title has none of your {job_titles}",
    ("", "title_exclude"): "{title_exclude} has {words}",
    ("", "core_title_exclude"): "{core_title_exclude} has {words}",
    ("", "office_days_max"): "it asks for {words} office days a week, over your {office_days_max}",
    ("", "work_setup"): "it is {words}, which your {work_setup} leaves out",
    ("", "commutable"): "it does not plainly read as remote, and its location, {words}, is not in your {commutable}",
    ("not in reach", "commutable"): "its location, {words}, is not in your {commutable}",
    ("", "locations_ok"): "its location, {words}, is not in your {locations_ok}",
    ("", "locations_blocked"): "{locations_blocked} has {words}",
    ("restricted elsewhere", "locations_blocked"): "it takes only people in {words}, which {locations_blocked} has",
    # No setting: `country` says where you live, so changing it for one job would change every other place too.
    ("", ""): "it is closed to people where you live: its location is {words}",
    ("restricted elsewhere", ""): "it is closed to people where you live: it says {words}",
    ("", "employment_types"): "it is {words} work, which your {employment_types} leave out",
    ("", "advert_must_mention"): "it mentions none of your {advert_must_mention}",
    ("", "salary_floor"): "its pay, {words}, is under your {salary_floor}",
    ("", "off_stack_must_haves"): "it requires {words}, and {max_off_stack_terms} allows fewer of your "
    "{off_stack_must_haves}",
}
# The same by setting where nothing in particular matched: an entry of yours that only matches beside the others, or
# an advert that does not say how the work is done.
WITHOUT_WORDS: dict[str, str] = {
    "title_exclude": "{title_exclude} rules out its title",
    "core_title_exclude": "{core_title_exclude} rules out its title",
    "work_setup": "your {work_setup} takes remote work alone",
    "locations_blocked": "your {locations_blocked} is empty, and the list used in its place has its location",
    "salary_floor": "its pay is under your {salary_floor}",
    "": "it gives no location",
}
UNMARKED = ("employment_types", "office_days_max", "work_setup")  # what matched is one of a few words, so no quotes


def both(items: list[str]) -> str:
    """A list as a person says it: "a", "a and b", or "a, b and c"."""
    return " and ".join(filter(None, (", ".join(items[:-1]), *items[-1:])))


def quoted(words: str) -> str:
    """Words in quotation marks on one line, with any of their own inside as single ones."""
    return '"' + re.sub(r'["\u201c\u201d]', "'", " ".join(words.split())) + '"'


def saved(line: dict[str, Any]) -> list[Broken]:
    """The rules that a line of a discards file says were broken, or nothing for a file that an older version wrote."""
    return [Broken(m["by"], m["setting"], tuple(m["words"])) for m in line.get("matched") or []]


def said(found: list[Broken], setting: Callable[[str], str] = str, words: Callable[[str], str] = quoted) -> list[str]:
    """Each rule broken as a clause, such as: title_exclude has "junior".

    `setting` and `words` mark a setting's name and what matched, as the place they are shown in needs. The two lists of
    exclusions share a clause when they share an entry.
    """
    clauses: list[str] = []
    for i, b in enumerate(found):
        if i and _same_entries(found[i - 1], b):
            both_lists = both([setting(found[i - 1].setting), setting(b.setting)])
            clauses[-1] = f"{both_lists} have {both([words(w) for w in b.words])}"
        else:
            clauses.append(_clause(b, setting, words))
    return clauses


def _same_entries(one: Broken, other: Broken) -> bool:
    """Whether these are the two lists of exclusions, with the same entries."""
    lists = {"title_exclude", "core_title_exclude"}
    return bool(one.words) and one.words == other.words and {one.setting, other.setting} == lists


def _clause(b: Broken, setting: Callable[[str], str], words: Callable[[str], str]) -> str:
    """One rule broken, in words. One with no wording here is named, as a file from another version may hold it."""
    template = None if b.words else WITHOUT_WORDS.get(b.setting)
    template = template or WORDING.get((b.rule, b.setting)) or WORDING.get(("", b.setting))
    if template is None:
        return f"your rule {quoted(b.rule)} left it out"
    matched = both([w if b.setting in UNMARKED else words(w) for w in b.words])
    return template.format(words=matched, **{s: setting(s) for s in SETTINGS})
