"""How init reads what a person types: each reader returns the value, or raises ValueError saying what is wrong.

The message is what the person sees before the question comes again, so it gives an example. Only what is
certain is read: "$110,000" and "3.5 LPA" are, and an amount in another currency is not (see init.ask_until_read).
An answer is read whole or refused whole: a part that means nothing here is never dropped without a word.
"""

from __future__ import annotations

import contextlib
import re
import sys
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import common, places, settings, ui

# Answers that say there is nothing to give. An optional question is left empty, and one that needs an answer comes again.
NOTHING = (
    "none", "no", "nothing", "n/a", "na", "n.a", "nil", "nope", "not applicable", "no thanks", "no thank you", "skip",
    "?", "-", "",
)  # fmt: skip
ANY = ("any", "anything", "all", "everything", "either", "anywhere")

DAYS = tuple(settings.DAYS)
WEEK = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
# Every way to write one day that is read: the name, its plural and the usual short forms. T and S alone are two days each.
DAY_NAMES = {
    word: number
    for number, short in enumerate((
        "mo mon mons m", "tu tue tues", "we wed weds w", "th thu thur thurs", "fr fri fris f", "sa sat sats", "su sun suns",
    ))
    for word in (*short.split(), WEEK[number].lower(), f"{WEEK[number].lower()}s")
}  # fmt: skip
SEVERAL_DAYS = {
    **dict.fromkeys(("daily", "everyday"), range(7)),
    **dict.fromkeys(("weekday", "weekdays", "workdays"), range(5)),
    **dict.fromkeys(("weekend", "weekends"), range(5, 7)),
}

# Other words for one of the choices of work_setup and employment_types, once SPELT has put each choice into one word.
SAME_AS = {
    "office": "on-site", "temporary": "fixed-term", "freelance": "contract", "intern": "internship",
}  # fmt: skip
SPELT = (
    (r"\bfull[ -]?time\b", " "),  # the usual hours, so it chooses nothing
    (r"\bpart[ -]?time\b", "part-time"),
    (r"\bfixed(?:[ -]?term)?\b", "fixed-term"),
    (r"\bon[ -]?site\b", "on-site"),
    # A contract of one of the other kinds is not work as a contractor.
    (r"\b(permanent|fixed-term|temporary|part-time) contracts?\b", r"\1"),
)

LANGUAGES_ALONE = (
    "cs",
    "da",
    "de",
    "el",
    "en",
    "es",
    "fi",
    "fr",
    "hi",
    "hu",
    "it",
    "ja",
    "nl",
    "pl",
    "pt",
    "ro",
    "sv",
    "tr",
    "zh",
)

# Words that end in a full stop of their own. After any other, a last full stop only ends what was typed.
ABBREVIATED = ("bros.", "co.", "corp.", "dept.", "etc.", "inc.", "jr.", "ltd.", "mt.", "no.", "sr.", "st.", "vs.")
# Between two names without a comma. "CI/CD" is one name, so a "/" counts only with a space beside it.
JOINED = re.compile(r"\s(?:and|&)\s|\s/|/\s", re.I)
# Punctuation by its name without spaces or hyphens, as people ask for a letter without it.
SIGNS = {"emdash": "\u2014", "endash": "\u2013", "semicolon": ";", "exclamationmark": "!", "exclamationpoint": "!"}
# The capital of the United States by the code of its district: "Washington" is the state too, on the other coast.
CAPITAL = re.compile(r'"?\bWashington,?\s+D\.?\s?C\b\.?"?', re.I)
# What stands before a first name.
COURTESY = ("mr", "mrs", "ms", "miss", "mx", "dr", "prof", "professor", "sir", "dame", "rev")

HTML = (".html", ".htm", ".xhtml")
# Files that are certainly no folder and no Markdown, for a path given where Evidence.md or its folder is wanted.
DOCUMENTS = (*HTML, ".doc", ".docx", ".odt", ".pdf", ".rtf", ".txt")
# Words after a figure, by how many it stands for. Lakh and crore are read for pay in rupees only.
THOUSAND = {"k": 1000}
INDIAN = {
    **dict.fromkeys(("l", "lpa", "lakh", "lakhs", "lac", "lacs"), 100_000),
    **dict.fromkeys(("cr", "crore", "crores"), 10_000_000),
}
A_YEAR = re.compile(r"\s*(?:(?:/|per|a)?\s*(?:year|annum|yr)|yearly|annually|(?<![a-z])p\.?\s?a\.?)$")
LEAST_A_YEAR = 1000  # in any currency: a smaller figure is a slip, such as 60 for 60k


def told(typed: str, value: Any) -> str:
    """What to say an answer was understood as, or "" when that is simply what was typed."""
    entries = value if isinstance(value, list) else [value]
    text = ", ".join(" ".join(map(str, e.values())) if isinstance(e, dict) else str(e) for e in entries)

    def plain(words: str) -> str:
        return re.sub(r"\s*,\s*", ", ", " ".join(words.split())).strip(" ,").casefold()

    if plain(typed) == plain(text):
        return ""
    return f"Read as {text}." if text else "Left empty."


def days(answer: str) -> str | list[str]:
    """run_days: "daily", "weekdays" or a list such as ["Mon", "Thu"], once every word of the answer is a day.

    "Monday to Friday", "Mon-Wed, Sat" and "weekends" are read. "weekly" and "daily except Sunday" are not.
    """
    text = re.sub(r"\bevery day\b", "daily", " ".join(answer.lower().split()))
    text = re.sub(r"\b(?:week|work|working) days?\b", "weekdays", text)
    text = re.sub(r"\s*(?:[-\u2013\u2014]|\b(?:to|till|until|through|thru)\b)\s*", "-", text)
    chosen: set[int] = set()
    for word in re.split(r"[\s,;/&+.]+", text):
        if word in ("", "and", "on", "every", "each"):
            continue
        first, *last = word.split("-")
        if word in SEVERAL_DAYS:
            chosen |= set(SEVERAL_DAYS[word])
        elif first in DAY_NAMES and not last:
            chosen.add(DAY_NAMES[first])
        elif first in DAY_NAMES and len(last) == 1 and last[0] in DAY_NAMES and DAY_NAMES[first] != DAY_NAMES[last[0]]:
            start, length = DAY_NAMES[first], (DAY_NAMES[last[0]] - DAY_NAMES[first]) % 7
            chosen |= {(start + n) % 7 for n in range(length + 1)}  # Friday to Monday goes over the weekend
        else:
            near = (
                ui.suggest(word.title(), WEEK) if len(word) > 3 and "-" not in word and not word.endswith("ly") else ""
            )
            raise ValueError(f"{word!r} is not a day.{near} Type daily, weekdays, or days such as Mon, Thu.")
    if not chosen:
        raise ValueError("No day was named. Type daily, weekdays, or days such as Mon, Thu.")
    whole = {tuple(range(7)): "daily", tuple(range(5)): "weekdays"}
    return whole.get(tuple(sorted(chosen))) or [DAYS[n] for n in sorted(chosen)]


def options(answer: str, choices: tuple[str, ...]) -> list[str]:
    """'1, 2', '1-3', 'remote or hybrid' or 'any' as some of `choices`, in their own order, once every word is one."""
    text = " ".join(answer.lower().split()).rstrip(".")
    if text in ANY:
        return list(choices)
    for pattern, word in SPELT:
        text = re.sub(pattern, word, text)
    text = re.sub(
        r"\b(\d)\s*(?:-|\u2013|to)\s*(\d)\b", lambda m: " ".join(map(str, range(int(m[1]), int(m[2]) + 1))), text
    )
    named = set()
    for word in re.split(r"[\s,;/&+]+", text):
        if word in ("", "and", "or", "both", "only"):
            continue
        option = choices[int(word) - 1] if word in tuple("123456789"[: len(choices)]) else SAME_AS.get(word, word)
        if option not in choices:
            near = ui.suggest(option, (*choices, *SAME_AS))
            raise ValueError(f"{word!r} is not one of them.{near} Type only the ones you would take, such as 1, 2.")
        named.add(option)
    if not named:
        raise ValueError(f"Pick one or more, from 1 to {len(choices)}.")
    return [c for c in choices if c in named]


def _marks(answer: str) -> str:
    """The answer with plain quotation marks, and a comma between two names that each stand in them."""
    text = re.sub("[\u201c\u201d]", '"', answer)
    text = re.sub(r"""(?<![^\s,;])'([^'"]+)'(?=\s*(?:$|[,;.]|(?:and|or)\b|&))""", r'"\1"', text)  # not the one in don't
    return re.sub(r'(?<=")\s+(?:and|or|&)\s+(?=")', ", ", text, flags=re.I)


def _entry(item: str) -> tuple[str, bool]:
    """One entry of a list without its quotes or a last full stop, and whether it stood in quotes and so is one name."""
    entry = re.sub(r"^(?:and|or|&)\s+", "", item.strip(), flags=re.I)  # Java, Kubernetes, and Go
    if m := re.fullmatch(r'"([^"]+)"\.?', entry):
        return m[1].strip(), True
    last = entry.split()[-1] if entry else ""
    if re.search(r"\w\.$", last) and "." not in last[:-1] and last.casefold() not in ABBREVIATED:
        entry = entry[:-1]  # Data engineer. is no other title, and U.S. and Acme Inc. keep theirs
    return entry, False


def _entries(answer: str) -> list[tuple[str, bool]]:
    """The entries of a list, told apart by commas or semicolons, and whether each stands in quotes and so is one name."""
    out = [_entry(item) for item in re.findall(r"""(?:"[^"]*"|[^,;])+""", _marks(answer)) if item.strip()]
    for entry, _ in out:
        if entry and not re.search(r"\w", entry):
            raise ValueError(f"{entry!r} has no letter or number in it. Leave it out, or type none.")
    return [(entry, quoted) for entry, quoted in out if entry]


def _empty(answer: str) -> bool:
    """Whether the answer says there is nothing to give. A bare yes is no answer to a question that asks what."""
    text = answer.strip(" .,;").casefold()
    if text in ui.YES:
        raise ValueError("Type the answer itself, not yes.")
    return text in NOTHING


def words(answer: str) -> list[str]:
    """The entries of a list, separated by commas or semicolons."""
    return [entry for entry, _ in _entries(answer)]


def some_or_none(answer: str) -> list[str]:
    """A list the AI reads as words, or nothing."""
    return [] if _empty(answer) else words(answer)


def _one_or_two(entry: str, joined: re.Pattern[str]) -> str:
    """What to type for an entry that could be two names or one."""
    plain = entry.replace('"', "")
    two = ", ".join(part.strip() for part in joined.split(plain) if part.strip())
    return (
        f'{entry!r} would be looked for as one name. If it is more than one, type {two}. If it is one, type "{plain}".'
    )


def _looked_for(answer: str, joined: re.Pattern[str], apart: str) -> list[tuple[str, bool]]:
    """Names to search for, each with whether it stood in quotes. `joined` could make one name of two, and is refused."""
    out = []
    for entry, quoted in [] if _empty(answer) else _entries(answer):
        if quoted:
            out.append((entry, True))
        elif joined.search(entry):
            raise ValueError(_one_or_two(entry, joined))
        elif '"' in entry:
            raise ValueError(
                f'{entry!r} has a quotation mark inside it. Put a whole name in quotes, such as "R and D".'
            )
        else:
            out += [(part, False) for part in re.split(apart, entry, flags=re.I) if part]
    return out


def names_or_none(answer: str) -> list[str]:
    """A list of names that adverts or letters are searched for, or nothing.

    "Leeds and Bradford" would be searched for as it stands and never found, so two names need a comma between them.
    """
    return [name for name, _ in _looked_for(answer, JOINED, r"\s+or\s+")]


def quoted(name: str) -> str:
    """One name as it is typed to be read back whole: in quotes when it holds an "and", as "Brighton and Hove" does."""
    return f'"{name}"' if re.search(r"\s(?:and|or|&)\s|\s/|/\s", name, re.I) and '"' not in name else name


def optional(answer: str) -> str:
    """An answer in your own words, or nothing."""
    return "" if _empty(answer) else answer.strip()


def needed(answer: str) -> str:
    """An answer in your own words, with at least one word in it."""
    if _empty(answer) or not re.search(r"\w", answer):
        raise ValueError("This one needs an answer.")
    return answer.strip()


def first_name(name: str) -> str:
    """The first name in a full one, after a title such as Dr or a surname with a comma."""
    parts = name.split()
    if parts[0].endswith(",") and len(parts) > 1:
        parts.pop(0)
    while len(parts) > 1 and parts[0].casefold().rstrip(".") in COURTESY:
        parts.pop(0)
    return parts[0]


def some(answer: str) -> list[str]:
    """A list the AI reads as words, with at least one entry."""
    return words(needed(answer))


def _asks_nothing(answer: str) -> bool:
    """Whether an answer names nothing to search for. "any" does not: it would be searched for as the word it is."""
    return answer.strip(" .").casefold() in ANY or not re.search(r"\w", answer)


def _names(answer: str, example: str) -> list[str]:
    """At least one name to search for."""
    found = [] if _asks_nothing(answer) else names_or_none(answer)
    if not found:
        raise ValueError(f"Type at least one, such as {example}.")
    return found


def the(place: str) -> str:
    """A place's name as it stands in a sentence, such as "the United Kingdom"."""
    the_ones = ("Netherlands", "Philippines", "UK", "US", "USA", "UAE")
    return f"the {place}" if place.startswith("United ") or place in the_ones else place


def town(answer: str) -> str:
    """Where you live, or nothing. An advert says "Leeds", so "Leeds, UK" is read as the town."""
    if _empty(answer) or CAPITAL.search(answer):
        return optional(answer)
    found = [entry for entry, _ in map(_entry, answer.split(",")) if entry]
    while len(found) > 1 and places.area(found[-1])[0]:
        found.pop()
    return ", ".join([_alone(found[0]), *found[1:]])


def _alone(name: str) -> str:
    """A town without the country or state after it: Leeds for "Leeds UK", Austin for "Austin (TX)"."""
    m = re.fullmatch(r"(.+?)\s+(?:\((.+)\)|([A-Z]{2,3}))", name)
    return m[1] if m and places.area(m[2] or m[3])[0] else name


def nearby(home: str) -> str:
    """The town or area you live in, as the answer to offer when towns asks which places you could get to."""
    if not CAPITAL.search(home):
        with contextlib.suppress(ValueError):  # a config.toml can hold anything, and towns reads the answer again
            return ", ".join(map(quoted, words(town(home).replace("/", ", "))))
    return home


def towns(answer: str) -> list[str]:
    """The places you could travel to, as commutable takes them.

    A town with its country or state after it is one place, as it is written in an address: with "UK" beside "Leeds",
    every office in the country would be within reach. A country typed by itself stays: it can be meant.
    """
    joined = re.compile(r"\s(?:and|&)\s", re.I)
    text = CAPITAL.sub("DC, D.C.", answer)
    for (before, _), (entry, whole) in [] if _asks_nothing(answer) else pairwise(_entries(text)):
        if not whole and (plain := _without_home(before, joined.split(entry))):
            raise ValueError(f"{entry!r} would be looked for as one name. Type {plain}.")
    entries = [] if _asks_nothing(answer) else _looked_for(text, joined, r"\s+or\s+|\s*/\s*")
    found: list[str] = []
    beside = ""  # the town just read, which a country or state can follow
    given: set[str] = set()  # the countries that what followed it can stand in, once something did
    for name, quoted in entries:
        homes, whole = (set(), False) if quoted else places.area(name)
        # After "Leeds, England" the UK is the same place still, and Wales or Ireland is another.
        if beside and homes and (not given or (whole and homes & given)):
            if not given:
                _certain(name, beside, homes)
            given = homes & given or homes
            continue
        beside, given = "" if homes else name, set()
        found.append(name if quoted else _alone(name))
    if not found:
        raise ValueError("Type at least one, such as Leeds or Munich.")
    checked: list[str] = setting("commutable", found)
    return checked


def _without_home(town: str, parts: list[str]) -> str:
    """What to type for `town` and the names after it, when the first of several only says where the town is, or "".

    "Cambridge, UK and Oxford" is Cambridge, Oxford: with "UK" as a place of its own, all of it would be within reach.
    """
    homes = places.area(parts[0])[0]
    if len(parts) > 1 and homes and not places.area(town)[0]:
        with contextlib.suppress(ValueError):  # it could be a place of its own, and is asked about once it stands alone
            _certain(parts[0], town, homes)
            wide = [part for part in parts[1:] if places.area(part)[0]]  # after the town, one would say where that is
            return ", ".join([*wide, quoted(town), *(part for part in parts[1:] if part not in wide)])
    return ""


def _certain(name: str, town: str, homes: set[str]) -> None:
    """A stop when `name`, typed after `town`, could be a place of its own: New York after Boston, Germany after Basel."""
    known = set() if len(name) < 4 else places.homes_of(town)  # a code after a town is only written in an address
    if name.casefold() in {n.casefold() for n in places.TOWN_TOO} or (known and not known & homes):
        raise ValueError(
            f"Is {town} in {the(name)}, or is that another place? If {town} is in it, type {town} alone. If not, type "
            f"{name} first: {name}, {town}."
        )


def reach(chosen: list[str]) -> str:
    """What to say when a whole country or state is among the places you could get to, or ""."""
    also_towns = {n for listed in places.STATES.values() for n in listed} & set(places.TOWN_TOO)
    wide = [name for name in chosen if places.area(name)[0] and name not in also_towns]
    if not wide:
        return ""
    names = " and in ".join(the(name.upper() if len(name) < 4 else name) for name in wide)
    return f"Every office in {names} then counts as within reach."


def banned(answer: str) -> list[str]:
    """The words or punctuation a letter never contains, or nothing. A sign such as ; or - is an entry too.

    Commas tell entries apart, and so does a semicolon between two words.
    """
    if not answer.strip() or (re.search(r"\w", answer) and _empty(answer)):
        return []
    text = _marks(answer)

    def apart(m: re.Match[str]) -> str:
        sides = text[: m.start()].rstrip()[-1:], text[m.end() :].lstrip()[:1]
        return "," if m[0] == ";" and re.fullmatch(r'[\w"][\w"]?', "".join(sides)) and sides[0] else m[0]

    out = []
    for item in re.findall(r"""(?:"[^"]*"|[^,])+""", re.sub(r'"[^"]*"|;', apart, text)):
        entry, whole = _entry(item)
        joined = re.compile(r"\s(?:and|or|&)\s|;", re.I)
        if not whole and re.search(r"\w", entry) and joined.search(entry):
            raise ValueError(_one_or_two(entry, joined))
        name = re.sub(r"^(?:no|any)\s|[\s-]", "", entry.casefold())
        sign = next((SIGNS[n] for n in (name, name.removesuffix("s"), name.removesuffix("es")) if n in SIGNS), "")
        out += [sign or entry] if entry else []
    return out


def companies(answer: str) -> list[dict[str, str]]:
    """watchlist entries from "Acme https://acme.com/careers, https://jobs.example.org", or nothing.

    A name left out comes from the address. A company with no page to read is refused, so none is dropped.
    """
    example = "such as Acme https://acme.com/careers"
    out = []
    for item in some_or_none(answer):
        # The words before each address, the address, and what is left.
        *found, rest = re.split(r"(https?://[^\s/]\S*)", item, flags=re.I)
        if left := rest.strip(" ().:-"):
            raise ValueError(
                f"{left!r} has no careers page after it. Give each company its name and then its page, {example}."
            )
        for before, address in zip(found[::2], found[1::2], strict=True):
            url = address.rstrip(".:>") if "(" in address else address.rstrip(".:>)")
            host = (urlsplit(url).hostname or "").removeprefix("www.")
            if common.never_read(url):
                raise ValueError(f"rolecrawl never reads {host}. Give the company's own careers page, {example}.")
            name = re.sub(r"^\s*(?:and|&)\s", "", before).strip(" :-(<")
            out.append({"name": name or host.split(".")[0].title(), "careers_url": url})
    return out


def country(answer: str) -> str:
    """A listed country's name, from its name, short name or code, or from a name only it has, such as Deutschland."""
    if not answer.strip():
        raise ValueError("This one needs an answer. Type a country from the list.")
    if found := places.find_country(answer):
        return found
    plain = re.sub(r"^(?:the\s+)?(?:(?:federal\s+)?republic\s+of\s+)?", "", answer.strip().lower())
    if found := places.find_country(plain):
        return found
    shared = {name.lower() for name in places.SHARED} | {"georgia"}  # a country too, with no entry of its own
    homes = [
        name
        for name, entry in places.COUNTRIES.items()
        if plain in {p.lower() for p in [*entry["places"], *places.STATES.get(name, [])]}
    ]
    if len(homes) == 1 and plain not in shared:
        return homes[0]
    near = ui.suggest(answer.strip().title(), list(places.COUNTRIES))
    raise ValueError(
        f"There's no entry for {answer!r}.{near} Type a country from the list. If yours is not there, stop with "
        f"Ctrl+C and add it first: {ui.page('customising.md#reference-lists')}"
    )


def currency(answer: str, home: str = "") -> str:
    """A listed currency's code, from the code or from a sign that only one of them has.

    "$" is the dollar of the country you live in, whose currency is `home`, when that is one.
    """
    code = answer.strip().upper()
    if code == "$" and home in places.CURRENCIES and places.CURRENCIES[home]["symbol"].endswith("$"):
        return home
    signs = [c for c, entry in places.CURRENCIES.items() if entry["symbol"].strip().upper() == code]
    if code in places.CURRENCIES or signs:
        return code if code in places.CURRENCIES else signs[0]
    raise ValueError(f"{answer!r} is not one of the currencies. Type a code from the list, such as EUR.")


def salary(answer: str, code: str) -> int:
    """A yearly figure in the currency `code`, from the ordinary ways to write one; 0 for no limit.

    "110000", "$110,000", "150k", "60.000 €", "3,50,000" and "3.5 LPA" are read. A range, an amount by the month
    or in another currency, and a figure with two readings are not.
    """
    text = " ".join(answer.replace("\u00a0", " ").replace("\u202f", " ").lower().split())
    if text in ("no", "none", "0"):
        return 0
    rupees = code == "INR"
    example = "350000 or 3.5 lakh" if rupees else "60000 or 60k"
    wrong = ValueError(f"{answer!r} could not be read. Type one figure for a year in {code}, such as {example}.")
    m = re.fullmatch(r"(\d(?:[\d.,' ]*\d)?)\s*([a-z]*)", _bare(text, code))
    units = THOUSAND | (INDIAN if rupees else {})
    if not m or (m[2] and m[2] not in units):
        raise wrong
    amount = _figure(m[1], shortened=bool(m[2]))
    if amount is None:
        raise wrong
    value = amount * units.get(m[2], 1)
    if value != int(value):
        raise wrong
    if 0 < value < LEAST_A_YEAR:
        raise ValueError(f"{int(value)} {code} is too little for a year. Type the whole figure, such as {example}.")
    return int(value)


def _bare(text: str, code: str) -> str:
    """`text` without the currency's own sign or code at either end, and without the words for a year."""
    symbol = places.CURRENCIES[code]["symbol"].strip().lower()
    signs = {code.lower(), symbol} | ({"$"} if symbol.endswith("$") else set())
    signs |= {"EUR": {"euro", "euros"}, "GBP": {"pounds"}, "INR": {"rs.", "rs", "rupees"}}.get(code, set())
    any_sign = "|".join(re.escape(s) for s in sorted(signs, key=len, reverse=True))
    before = None
    while text != before:
        before = text
        text = A_YEAR.sub("", text)
        text = re.sub(rf"^(?:{any_sign})\s*(?=\d)|(?<=[\dk])\s*(?:{any_sign})$|(?<=[a-z])\s+(?:{any_sign})$", "", text)
    return text


def _figure(text: str, shortened: bool) -> Decimal | None:
    """The number `text` writes, or None when it has two readings. `shortened`: a word such as k follows it."""
    if text.isdecimal():
        return Decimal(text)
    if shortened:  # 3.5 or 60,5: three digits after the sign could be thousands
        return Decimal(text.replace(",", ".")) if re.fullmatch(r"\d+[.,]\d{1,2}", text) else None
    thousands = re.fullmatch(r"(\d{1,3}(?:([.,' ])\d{3})(?:\2\d{3})*)(?:(?!\2)[.,](\d{2}))?", text)
    lakhs = re.fullmatch(r"(\d{1,2}(?:(,)\d{2})+,\d{3})(?:\.(\d{2}))?", text)
    if m := thousands or lakhs:
        return Decimal(re.sub(r"\D", "", m[1]) + "." + (m[3] or "0"))
    return Decimal(text.replace(",", ".")) if re.fullmatch(r"\d{4,}[.,]\d{2}", text) else None


def calls(answer: str) -> int:
    """A whole number of calls to Claude a day."""
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:[., ][0-9]{3})+", answer.strip()):  # 1,000 is one, and 1,5 is not
        raise ValueError(f"{answer!r} is not a whole number. Type one such as 400, or 0 for no limit.")
    return int(re.sub(r"[., ]", "", answer))


def office_days(answer: str) -> int:
    """The most office days a week, from 1 to 5."""
    if answer.strip() not in tuple("12345"):
        raise ValueError("Type a number from 1 to 5.")
    return int(answer)


def setting(name: str, value: Any) -> Any:
    """`value` as it is, once config.toml's own check for the setting `name` passes it."""
    if problems := settings.check(name, value):
        raise ValueError(". ".join(f"{p[:1].upper()}{p[1:]}" for p in problems) + ".")
    return value


def titles(answer: str) -> list[str]:
    """The job titles, once at least one is there and each can be matched."""
    checked: list[str] = setting("job_titles", _names(answer, "data engineer"))
    return checked


def searches(answer: str) -> list[str]:
    """What job sites are asked for: one name at a time, as a site searches for the words it is given."""
    checked: list[str] = setting("search_terms", _names(answer, "data engineer"))
    return checked


def backend(answer: str) -> str:
    """claude-code or api, however it is spaced or capitalised."""
    named: str = setting("claude_backend", "-".join(answer.lower().split()))
    return named


def locale(answer: str) -> str:
    """A language code such as en-GB. Any language's will do: one without a name in places.toml reaches Claude as it is.

    On its own, a code that places.toml does not list is read only when it cannot be a country's or a word: "uk" is
    Ukrainian, and "no" Norwegian.
    """
    text = answer.strip()
    if listed := {code.lower(): code for code in places.LANGUAGES}.get(text.lower().replace("_", "-")):
        return listed
    if text.lower() not in LANGUAGES_ALONE and not re.fullmatch(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})+", text):
        raise ValueError(f"{answer!r} is not read as a language. Type its code and country, such as en-GB or de-DE.")
    return text


def path(answer: str) -> str:
    """A path that means the same wherever rolecrawl is started: from / or ~, or a drive on Windows.

    Quotes around it are left out, as a file dragged into a terminal can bring them.
    """
    text = answer.strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1]
    if sys.platform != "win32":
        text = text.replace("\\ ", " ")
    if not settings.absolute_text(text):
        start = "~ or a drive, such as C:\\" if sys.platform == "win32" else "~ or /"
        raise ValueError(f"{answer!r} is not a full path. Start it with {start}.")
    return text


def on_disk(text: str) -> Path:
    """Where a path leads on this computer. ~jo is the home folder of jo, and refused when nobody here is called that."""
    try:
        return Path(text).expanduser()
    except RuntimeError:
        name = re.split(r"[/\\]", text[1:])[0]
        if not name:
            raise ValueError(
                f"Your home folder could not be found, so {text} leads nowhere. Type the full path."
            ) from None
        raise ValueError(f"No user here is called {name}. Did you mean ~/{text[1:]}?") from None


def folder(answer: str) -> str:
    """A path to a folder, there or not yet."""
    text = path(answer)
    if on_disk(text).is_file():
        raise ValueError(f"{text} is a file. Give a folder.")
    return text


def inside(answer: str, vault: str) -> str:
    """The tracker's folder, as a path inside `vault`. A full path is taken when it leads there."""
    text = answer.strip().strip("'\"")
    text = text.replace("\\", "/") if sys.platform == "win32" else text.replace("\\ ", " ")
    if settings.absolute_text(text):
        with contextlib.suppress(ValueError):
            text = on_disk(text).relative_to(on_disk(vault)).as_posix()
    text = text.removeprefix("./").rstrip("/")
    wrong = text.casefold() in (*NOTHING, *ui.YES, ".") or text[0] in "/~" or ".." in text.split("/")
    if wrong or re.search(r"[:\\]", text):
        raise ValueError(
            f"{answer!r} is not a folder inside {ui.short(on_disk(vault))}. Type its name, such as Job search."
        )
    return text


def evidence(answer: str) -> str:
    """The path of Evidence.md, from the folder it goes in or from the path of a Markdown file itself."""
    text = path(answer)
    real = on_disk(text)
    if not real.is_dir():
        if real.suffix.lower() in (".md", ".markdown"):
            return text
        if real.is_file() or real.suffix.lower() in DOCUMENTS:
            raise ValueError(f"{text} is not a Markdown file. Give the folder Evidence.md goes in, such as ~/Career.")
    # Only "/": without its "\", C:\ would become C:, which Windows reads as a relative path.
    return f"{text.rstrip('/')}/Evidence.md"


def master_cv(answer: str) -> str:
    """The path of the master CV, which has to be an HTML file: drafting reads it as one. Nothing when there is none yet."""
    if _empty(answer):
        return ""
    text = path(answer)
    real = on_disk(text)
    if real.is_dir():
        raise ValueError(f"{text} is a folder. Give the file, such as {text.rstrip('/')}/Master CV.html.")
    if real.suffix.lower() not in HTML:
        raise ValueError(
            f"{real.name} is not an HTML file, and drafting reads the CV as HTML. Give a name that ends in .html. "
            "If no file is there, you get a template to copy your CV into."
        )
    return text


def existing_files(answer: str) -> list[str]:
    """Paths of files that are there, separated by commas, or nothing."""
    found = [] if _empty(answer) else [path(p) for p in answer.split(",") if p.strip()]
    if missing := [p for p in found if not on_disk(p).is_file()]:
        raise ValueError(f"There's no file at {', '.join(missing)}. Correct the path, or leave it out for now.")
    return found
