"""How init reads what a person types: each reader returns the value, or raises ValueError saying what is wrong.

The message is what the person sees before the question comes again, so it gives an example. Only what is
certain is read: "$110,000" and "3.5 LPA" are, and an amount in another currency is not (see init.ask_until_read).
An answer is read whole or refused whole: a part that means nothing here is never dropped without a word.
"""

from __future__ import annotations

import contextlib
import difflib
import re
import sys
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import url2pathname

from . import figures, files, job_boards, places, settings, sites, ui

# Answers that say there is nothing to give. An optional question is left empty, and one that needs an answer comes again.
NOTHING = (
    "none", "no", "nothing", "n/a", "na", "n.a", "nil", "nope", "not applicable", "no thanks", "no thank you", "skip",
    "?", "-", "",
)  # fmt: skip
ANY = ("any", "anything", "all", "everything", "either", "anywhere")
UNSURE = (  # without the apostrophe, which people leave out too
    "dont know", "i dont know", "do not know", "not sure", "unsure", "no idea", "no limit", "no minimum", "no floor",
    "no preference", "open", "whatever",
)  # fmt: skip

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
    "office": "on-site", "temporary": "fixed-term", "temp": "fixed-term", "perm": "permanent", "freelance": "contract",
    "intern": "internship",
}  # fmt: skip
SPELT = (
    (r"\bfull[ -]?time\b", " "),  # the usual hours, so it chooses nothing
    (r"\bpart[ -]?time\b", "part-time"),
    (r"\bfixed(?:[ -]?term)?\b", "fixed-term"),
    (r"\bon[ -]?site\b|\bin[ -](?:the[ -])?office\b|\bin[ -]person\b", "on-site"),
    (r"\b(?:fully |100% )?remote(?:ly)?\b|\bwfh\b|\b(?:work(?:ing)? )?from home\b", "remote"),
    # A contract of one of the other kinds is not work as a contractor.
    (r"\b(perm(?:anent)?|fixed-term|temp(?:orary)?|part-time|intern(?:ship)?) contracts?\b", r"\1"),
    (r"\b(?:contract(?:or|ors|ing|s)|freelanc(?:er|ers|ing))\b", "contract"),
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
# Languages by name, in English and in their own words. English is read by the country (see locale).
LANGUAGE_NAMES = {
    name: code
    for code, names in {
        "de": "german deutsch", "es": "spanish español espanol castellano", "fr": "french français francais",
        "hi": "hindi", "it": "italian italiano", "nl": "dutch nederlands", "pl": "polish polski",
        "pt": "portuguese português portugues", "sv": "swedish svenska",
    }.items()
    for name in names.split()
}  # fmt: skip
KINDS_OF_ENGLISH = {
    **dict.fromkeys(("british", "uk english", "english (uk)"), "en-GB"),
    **dict.fromkeys(("american", "us english", "english (us)"), "en-US"),
}

# Currencies by name. "dollars" alone is no currency's: see currency.
MONEY = {
    name: code
    for code, names in {
        "EUR": ("euro", "euros"),
        "GBP": ("pound", "pounds", "sterling", "pounds sterling", "british pounds"),
        "USD": ("us$", "us dollar", "us dollars", "american dollars"),
        "CAD": ("c$", "canadian dollar", "canadian dollars"),
        "AUD": ("australian dollar", "australian dollars"),
        "NZD": ("new zealand dollar", "new zealand dollars"),
        "SGD": ("singapore dollar", "singapore dollars"),
        "CHF": ("franc", "francs", "swiss francs"),
        "PLN": ("zloty", "zlotys", "złoty", "złotych"),
        "SEK": ("krona", "kronor", "swedish krona", "swedish kronor"),
        "INR": ("rs", "rs.", "rupee", "rupees", "indian rupees"),
    }.items()
    for name in names
}
# What stands for each claude_backend, by its number in setup's hint or by what it uses, with spaces as hyphens.
BACKENDS = {
    word: backend
    for backend, words in {
        "claude-code": "1 claude claude-pro claude-max pro max subscription",
        "api": "2 api-key an-api-key claude-api anthropic-api anthropic",
    }.items()
    for word in words.split()
}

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
# Words round a figure that change nothing: the lowest you would take is a figure before tax, and at least that.
ABOUT = re.compile(
    r"^(?:about|around|roughly|approx\.?|approximately|circa|ca\.|~|at least|(?:a )?min(?:imum)?(?: of)?|from|over|above"
    r"|more than|>=?)\s*(?=\D?\d|[a-z]{3}\s?\d)"
)
OR_MORE = re.compile(
    r"\s*(?:\+|or (?:more|above|over|up)|and (?:above|over|up)|plus|min(?:imum)?|or so|gross|before tax)$"
)
# The time a figure is for, by its first letter: "/month", "a day", "weekly", "/hr" or "pm".
PERIOD = re.compile(
    r"\s*(?:/\s*([hdwm])(?:r|k|o)?|(?:/\s*|(?:per|an?|each)\s+)?([hdwm])(?:our|ay|eek|onth)(?:ly)?|(d)aily|(p)\.?m\.?)$"
)
PERIODS = {"h": "hour", "d": "day", "w": "week", "m": "month", "p": "month"}
A_YEAR_OF = {"hour": "40 hours in each of 52 weeks", "day": "260 days", "week": "52 weeks", "month": "12 months"}
# A careers page: a full address, or one typed without https:// that has a page after the site, or careers. before it.
# "<", ">" and a quotation mark stand round an address and are never in one.
ADDRESS = re.compile(
    r"""https?://[^\s/\[<>"][^\s<>"]*|(?<![\w@.-])(?:[\w-]+\.)+[a-z]{2,}/[^\s<>"]*"""
    r"""|(?<![\w@.-])(?:www|careers?|jobs?)\.(?:[\w-]+\.)+[a-z]{2,}""",
    re.I,
)
# What a list of companies is made of: an address, something in quotes, or what ends one company. An "and" ends one
# only beside an address, since Marks and Spencer is one company.
LISTED = re.compile(
    rf"""(?P<page>{ADDRESS.pattern})|"(?P<quoted>[^"]*)"|[,;]|\s(?:and|&)\s+(?=[<"]?(?:{ADDRESS.pattern}))""", re.I
)
# What can stand between a company's name and its address, before and after the name.
BETWEEN = re.compile(r"^(?:[\s:|=)>\]\u2013\u2014-]|(?:and|&)\s)+|(?:[\s:|=(<\[>\u2013\u2014-])+$", re.I)
# Regions and towns of the countries here with a name so like a country's that it would be taken for a slip.
NO_SLIPS = (
    "gelderland", "granada", "halland", "laois", "oland", "prussia", "southland", "sunderland", "sussex",
)  # fmt: skip
CLOCK_WORDS = {"noon": "12:00", "midday": "12:00", "midnight": "00:00"}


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
        no_brackets(entry)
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
    no_brackets(answer)
    return answer.strip()


def no_brackets(answer: str) -> None:
    """Refuse an answer in square brackets, which config.toml reads as an example that nobody filled in."""
    if settings.PLACEHOLDER.match(answer):
        raise ValueError("Leave the square brackets out.")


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


def country(answer: str) -> str:
    """A listed country's name, from its name, short name or code, or from a name only it has, such as Deutschland."""
    if not answer.strip():
        raise ValueError("This one needs an answer. Type a country from the list.")
    plain = re.sub(r"^(?:the\s+)?(?:(?:federal\s+)?republic\s+of\s+)?", "", answer.strip().lower())
    if found := places.find_country(answer) or places.find_country(plain):
        return found
    also = {word.lower(): name for name, words in places.ALSO_CALLED.items() for word in words}
    if also.get(plain) in places.COUNTRIES:
        return also[plain]
    shared = {name.lower(): (name, homes) for name, homes in places.SHARED_NAMES.items()}
    if plain in shared:
        name, homes = shared[plain]
        *others, last = map(the, homes)
        raise ValueError(f"{name} could be in {', '.join(others)} or {last}. Type the country.")
    if plain == "georgia":  # in no list: a state, and a country with no entry of its own
        raise ValueError("Georgia is a state of the United States and a country. Type United States if you live there.")
    if uncovered := next((name for name in places.ELSEWHERE if name.lower() == plain), ""):
        raise ValueError(
            f"rolecrawl does not cover {uncovered} yet. Ask for it at {ui.ISSUES}/new, or add it yourself in one file: "
            f"{files.page('customising.md#reference-lists')}. Ctrl+C stops here and keeps your answers so far."
        )
    homes = [
        name
        for name, entry in places.COUNTRIES.items()
        if plain in {p.lower() for p in [*entry["places"], *places.STATES.get(name, [])]}
    ]
    if len(homes) == 1:
        return homes[0]
    # Close to a name, not only a little like one: Bavaria is no slip for Bulgaria. Two letters the wrong way round are.
    known = {
        name.lower(): name
        for names in (places.COUNTRIES, *places.ALSO_CALLED.values(), places.ELSEWHERE)
        for name in names
    }
    turned = [plain[:i] + plain[i + 1] + plain[i] + plain[i + 2 :] for i in range(len(plain) - 1)]
    close = [name for name in turned if name in known] or difflib.get_close_matches(plain, known, n=1, cutoff=0.81)
    near = f" Did you mean {known[close[0]]}?" if close and plain not in NO_SLIPS else ""
    raise ValueError(
        f"There's no entry for {answer!r}.{near} Type the country itself, from the list. If yours is not there, stop "
        f"with Ctrl+C and add it first: {files.page('customising.md#reference-lists')}"
    )


def currency(answer: str, home: str = "") -> str:
    """A listed currency's code, from the code, its name, or a sign that only one of them has.

    "$" and "dollars" are the dollar of the country you live in, whose currency is `home`, when that is one.
    """
    text = " ".join(answer.lower().split())
    code = "$" if text in ("dollar", "dollars") else MONEY.get(text, text).upper()
    if code == "$" and home in places.CURRENCIES and places.CURRENCIES[home]["symbol"].endswith("$"):
        return home
    signs = [c for c, entry in places.CURRENCIES.items() if entry["symbol"].strip().upper() == code]
    if code in places.CURRENCIES or signs:
        return code if code in places.CURRENCIES else signs[0]
    raise ValueError(f"{answer!r} is not one of the currencies. Type a code from the list, such as EUR.")


def salary(answer: str, code: str) -> int:
    """A yearly figure in the currency `code`, from the ordinary ways to write one; 0 for no limit.

    "110000", "$110,000", "150k", "60.000 €", "3,50,000" and "3.5 LPA" are read, and the lowest figure of a range. Pay
    by the month, day, hour or week is refused with what it makes in a year. An amount in another currency, and a figure
    with two readings, are refused too.
    """
    text = " ".join(answer.replace("\u00a0", " ").replace("\u202f", " ").replace("\u2019", "'").lower().split())
    if text.strip(" .").replace("'", "") in (*NOTHING, *ANY, *UNSURE, "0"):
        return 0
    rupees = code == "INR"
    example = "350000 or 3.5 lakh" if rupees else "60000 or 60k"
    text, per = _around(text)
    least = _least(text, code, whole=not per)
    if least is None:
        raise ValueError(f"{answer!r} could not be read. Type one figure for a year in {code}, such as {example}.")
    if per:
        a_year = int(least * (52 if per == "week" else figures.IN_A_YEAR[per]))
        raise ValueError(
            f"That is pay for {'an' if per == 'hour' else 'a'} {per}, and this figure is for a year. {A_YEAR_OF[per]} "
            f"make {a_year} {code}. Type that, another yearly figure, or 0 for no limit."
        )
    if 0 < least < LEAST_A_YEAR:
        raise ValueError(f"{int(least)} {code} is too little for a year. Type the whole figure, such as {example}.")
    return int(least)


def _around(text: str) -> tuple[str, str]:
    """`text` without the words round its figure that change nothing, and the period it is for when that is no year."""
    per, before = "", None
    while text != before:
        before = text
        text = ABOUT.sub("", OR_MORE.sub("", A_YEAR.sub("", text)))
        if m := PERIOD.search(text):
            text, per = text[: m.start()], PERIODS[m[m.lastindex or 0]]
    return text, per


def _least(text: str, code: str, whole: bool) -> Decimal | None:
    """The one figure in `text`, or the lower of two such as "120-140k", or None. `whole`: with no part of a unit over."""
    ends = re.split(r"\s*(?:-|\u2013|\u2014|\bto\b|\band\b|\bor\b)\s*", text.removeprefix("between "))
    read = [m for end in ends if (m := re.fullmatch(r"(\d(?:[\d.,' ]*\d)?)\s*([a-z]*)", _bare(end, code)))]
    if len(ends) > 2 or len(read) < len(ends):
        return None
    units = THOUSAND | (INDIAN if code == "INR" else {})
    amounts = []
    for m in read:
        unit = m[2]
        if not unit and re.fullmatch(r"\d{1,3}(?:[.,]\d{1,2})?", m[1]):
            unit = read[-1][2]  # the k of 140k is for the 120 before it too
        amount = _figure(m[1], shortened=bool(unit))
        if amount is None and not whole:
            amount = _figure(m[1], shortened=True)  # 95.50 an hour
        if amount is None or (unit and unit not in units):
            return None
        amounts.append(amount * units.get(unit, 1))
    if (whole and any(a != int(a) for a in amounts)) or sorted(set(amounts)) != amounts:
        return None
    return amounts[0]


def _bare(text: str, code: str) -> str:
    """`text` without the currency's own sign or code at either end, and without the words for a year."""
    symbol = places.CURRENCIES[code]["symbol"].strip().lower()
    signs = {code.lower(), symbol} | ({"$", "dollars"} if symbol.endswith("$") else set())
    signs |= {name for name, named in MONEY.items() if named == code}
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
    """The most office days a week, from 1 to 5: the higher one of "2-3"."""
    text = " ".join(answer.lower().split())
    for number, word in enumerate(("one", "two", "three", "four", "five"), 1):
        text = re.sub(rf"\b{word}\b", str(number), text)
    m = re.fullmatch(
        r"(?:up to |at most |max(?:imum)?(?: of)? |no more than |about )?([1-5])(?:\s*(?:-|\u2013|to|or)\s*([1-5]))?"
        r"(?: ?days?)?(?:(?: an? | per | ?/ ?)(?:week|wk))?(?: at most| max(?:imum)?)?",
        text,
    )
    if not m or (m[2] and m[2] <= m[1]):
        raise ValueError("Type a number from 1 to 5.")
    return int(m[2] or m[1])


def times(answer: str) -> list[str]:
    """run_times: 24-hour times, from "07:00", "7am", "7.30 pm", "19h" or "noon". An hour alone says no half of the day."""
    found = []
    for typed in re.split(r"[,;&]|\band\b", answer.lower()):
        word = re.sub(r"^at\s+", "", typed.strip())
        if not word:
            continue
        m = re.fullmatch(r"(\d{1,2})(?:[:.h](\d{2})|(h))?(?:\s*([ap])\.?m\.?)?", word) or re.fullmatch(
            r"(\d\d)(\d\d)()()", word
        )
        hour, minute, half = (int(m[1]), int(m[2] or 0), m[4]) if m else (24, 0, "")
        if m and not (m[2] or m[3] or half) and 1 <= hour <= 12:
            raise ValueError(f"{word} could be {hour % 12:02}:00 or {hour % 12 + 12}:00. Type the one you mean.")
        if m and half:
            hour = hour % 12 + (12 if half == "p" else 0) if 1 <= hour <= 12 else 24
        if word not in CLOCK_WORDS and (hour > 23 or minute > 59):
            raise ValueError(f"{typed.strip()!r} is not a time. Type a 24-hour one, such as 07:00 or 18:30.")
        found.append(CLOCK_WORDS.get(word) or f"{hour:02}:{minute:02}")
    if not found:
        raise ValueError("No time was named. Type at least one, such as 07:00.")
    checked: list[str] = setting("run_times", list(dict.fromkeys(found)))
    return checked


def setting(name: str, value: Any) -> Any:
    """`value` as it is, once config.toml's own check for the setting `name` passes it."""
    if problems := settings.check(name, value):
        raise ValueError(" ".join(f"{p[:1].upper()}{p[1:]}{'' if p.endswith('?') else '.'}" for p in problems))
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
    """claude-code or api, by name or number, or from what each one uses: a Claude plan, or an API key."""
    text = "-".join(answer.lower().split())
    plan = re.sub(r"-(?:plan|subscription|login)$", "", text)
    named: str = setting("claude_backend", BACKENDS.get(plan, text))
    return named


def locale(answer: str, home: str = "en-GB") -> str:
    """A language code such as en-GB, or the code for a language's name. English alone is the kind `home` names.

    Any language's code will do: one without a name in places.toml reaches the AI as it is. On its own, a code that
    places.toml does not list is read only when it cannot be a country's or a word: "uk" is Ukrainian, and "no" Norwegian.
    """
    text = answer.strip()
    if listed := {code.lower(): code for code in places.LANGUAGES}.get(text.lower().replace("_", "-")):
        return listed
    named = " ".join(text.lower().split())
    if named == "english":
        return home if home.startswith("en") else "en-GB"
    kinds = KINDS_OF_ENGLISH | {name.lower(): code for code, name in places.LANGUAGES.items() if "-" in code}
    if found := kinds.get(named) or LANGUAGE_NAMES.get(named):
        return found
    if text.lower() not in LANGUAGES_ALONE and not re.fullmatch(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})+", text):
        raise ValueError(f"{answer!r} is not read as a language. Type its code and country, such as en-GB or de-DE.")
    return re.sub(r"(?i)^(en)[-_]uk$", r"\1-GB", text)  # the United Kingdom's code is GB


def path(answer: str) -> str:
    """A path that means the same wherever rolecrawl is started: from / or ~, or a drive on Windows.

    Quotes around it are left out, as a file dragged into a terminal can bring them, and a file:// address is read as
    the path it holds. "Documents/Notes" is the one in your home folder, when Documents is there.
    """
    text = answer.strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1]
    if text.lower().startswith("file://") and urlsplit(text).netloc in ("", "localhost"):
        text = url2pathname(urlsplit(text).path)
    elif sys.platform != "win32":
        text = text.replace("\\ ", " ")
    text = re.sub(r"^\$(?:HOME|\{HOME\})(?=/|$)", "~", text)
    if not settings.absolute_text(text):
        first = re.split(r"[/\\]" if sys.platform == "win32" else "/", text)[0]
        named = re.fullmatch(r"\w[^:$\\]*", first) and first.casefold() not in (*NOTHING, *ANY, *ui.YES)
        if named and (Path.home() / first).is_dir():
            return f"~/{text}"
        start = "~ or a drive, such as C:\\" if sys.platform == "win32" else "~ or /"
        near = f" For a new folder in your home folder, type ~/{text}." if named else ""
        raise ValueError(f"{answer!r} is not a full path. Start it with {start}.{near}")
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


def companies(answer: str) -> list[dict[str, str]]:
    """watchlist entries from "Acme https://acme.com/careers, Bolt". One given with no page to read has "" for its page.

    A name left out comes from the address, and one after its address is read too.
    """
    out = []
    for around, pages in [] if _empty(answer) else _listed(_marks(answer)):
        names = around
        if pages and not names[0]:  # https://acme.com/careers Acme
            if len(pages) > 1 and not names[-1] and any(names):
                name = next(filter(None, names))
                raise ValueError(f"{name!r} stands between two addresses. Put a comma after each company.")
            names = [*names[1:], ""]
        for name, url in zip(names, [*pages, ""], strict=True):
            if name:
                out.append({"name": name, "careers_url": "" if sites.never_read(url) else url})
            elif url:
                out.append({"name": _site(url), "careers_url": page(url)})
    return out


def _listed(text: str) -> list[tuple[list[str], list[str]]]:
    """Each entry of a list of companies: the names before, between and after its addresses, and the addresses."""
    entries: list[tuple[list[str], list[str]]] = [([""], [])]
    at = 0
    while m := LISTED.search(text, at):
        names, pages = entries[-1]
        names[-1] += text[at : m.start()]
        at = m.end()
        if m["page"]:
            pages.append(whole := _whole(m["page"]))
            names.append("")
            at = m.start() + len(whole)
            if joined := re.compile(r"[)>]*\s+(?:and|&)\s", re.I).match(text, at):
                entries.append(([""], []))
                at = joined.end()
        elif m["quoted"] and ADDRESS.fullmatch(m["quoted"]):
            pages.append(m["quoted"])
            names.append("")
        elif m["quoted"] is not None:
            names[-1] += m[0]
        else:
            entries.append(([""], []))
    entries[-1][0][-1] += text[at:]
    return [([_called(name) for name in names], [_full(address) for address in pages]) for names, pages in entries]


def _whole(address: str) -> str:
    """An address up to the comma or semicolon that ends it. One it holds itself is part of it: /jobs,12.html."""
    for m in re.finditer("[,;]", address):
        rest = address[m.end() :]
        if not rest or ADDRESS.match(rest):
            return address[: m.start()]
        after = re.split("[,;]", rest)[0].rstrip(".")
        site = re.fullmatch(r"(?:[\w-]+\.)+[a-z]{2,}", after, re.I) and not re.search(
            r"\.(?:html?|php|aspx?|jsp)$", after
        )
        if "?" not in address[: m.start()] and (after.isalpha() or site):
            raise ValueError(
                f"{address!r} could be one address or two companies. Put a space after the comma between two, or put "
                "one address in quotes."
            )
    return address


def _called(text: str) -> str:
    """A company's name, without what stood between it and its address: "Acme" for "[Acme](" and "Acme ->"."""
    name = BETWEEN.sub("", text)
    if name.count("(") > name.count(")"):  # (Acme https://acme.com/careers) and Booking (NL)
        name = name.removeprefix("(") if name.startswith("(") else f"{name})"
    if m := re.fullmatch(r"\[(.*)\]|\((.*)\)|\"(.*)\"", name):
        name = next(filter(None, m.groups()), "")
    name = _entry(name)[0]
    if name and not re.search(r"\w", name):
        raise ValueError(f"{name!r} has no letter or number in it. Leave it out, or type none.")
    return name


def page(answer: str) -> str:
    """The address of a company's careers page, with https:// put before one typed without it."""
    text = answer.strip(' <>"')
    if not ADDRESS.fullmatch(text) and not re.fullmatch(r"(?:[\w-]+\.)+[a-z]{2,}", text, re.I):
        raise ValueError(f"{answer!r} is not a page's address. Type one such as https://acme.com/careers.")
    url = _full(text)
    if sites.never_read(url):
        raise ValueError(
            f"rolecrawl never reads {urlsplit(url).hostname}. Give the company's own careers page, such as "
            "https://acme.com/careers."
        )
    return url


def _full(address: str) -> str:
    """An address with https:// before it, unless it has its own."""
    address = address.rstrip(".:") if "(" in address else address.rstrip(".:)")  # Acme (acme.com/careers).
    return address if re.match("https?://", address, re.I) else f"https://{address}"


def _site(url: str) -> str:
    """A company's name from its address: Acme for careers.acme.com, and for its page on a job board."""
    if board := job_boards.board_of(url):
        return board["slug"].split("/")[0].split(".")[0].replace("-", " ").title()
    host = re.sub(r"^(?:(?:www|careers?|jobs?)\.)+", "", urlsplit(url).hostname or "")
    return host.split(".")[0].title()
