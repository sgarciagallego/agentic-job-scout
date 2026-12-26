"""Countries, regions and currencies: where you live decides what counts as reachable and how pay reads.

`country` in config.toml picks an entry in data/places.toml. Its currency is the default for pay
(the salary floor, estimates and conversions) unless `currency` names another. Accepted and
blocked places default from the country too, unless `locations_ok` or `locations_blocked`
are set by hand.

Exchange rates are rough and only used to check foreign pay against your floor. Override
any of them with `fx_to_usd` in config.toml (units of US dollars per unit of the currency).
"""

from __future__ import annotations

import os
import re
import zoneinfo
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any

from . import files, ui


def read() -> dict[str, Any]:
    """places.toml as it is now. What is below was loaded once, and the watcher runs for weeks."""
    return files.reference("places")


def tables(ref: dict[str, Any]) -> dict[str, Any]:
    """Each table below by its name, made of places.toml as `ref` has it.

    Your copy can be older than some parts of the file, which come from the shipped one. Its languages are added to the
    shipped ones.
    """
    shipped, currencies = files.read_toml(files.SHIPPED / "data/places.toml"), ref["currencies"]
    return {name.upper(): ref.get(name, part) for name, part in shipped.items()} | {
        "_REF": ref,
        "LANGUAGES": shipped["languages"] | ref.get("languages", {}),
        "SYMBOL_PATTERNS": {code: c["pattern"] for code, c in currencies.items()},
        "OTHER_DOLLARS": [code for code, c in currencies.items() if c["symbol"].endswith("$") and code != "USD"],
    }


# The tables themselves are in data/places.toml (or your copy of it), with a comment on each field.
_LOADED = tables(read())
_REF: dict[str, Any] = _LOADED["_REF"]
CURRENCIES: dict[str, dict[str, Any]] = _LOADED["CURRENCIES"]
REGIONS: dict[str, list[str]] = _LOADED["REGIONS"]
ANYWHERE: list[str] = _LOADED["ANYWHERE"]
COUNTRIES: dict[str, dict[str, Any]] = _LOADED["COUNTRIES"]
# Locale codes and the language each names, for the review and research prompts.
LANGUAGES: dict[str, str] = _LOADED["LANGUAGES"]
# How each currency is written before a number in adverts, as a regular expression.
SYMBOL_PATTERNS: dict[str, str] = _LOADED["SYMBOL_PATTERNS"]
# Names that are surely outside every listed country, the countries that share a name, and states by country.
ELSEWHERE: list[str] = _LOADED["ELSEWHERE"]
SHARED_NAMES: dict[str, list[str]] = _LOADED["SHARED_NAMES"]
STATES: dict[str, list[str]] = _LOADED["STATES"]
STATE_CODES: dict[str, list[str]] = _LOADED["STATE_CODES"]
SAME_TOWN: list[list[str]] = _LOADED["SAME_TOWN"]
# Where paper is US Letter, where an official source speaks against a photo on a CV, and how each language writes a date.
LETTER_PAPER: list[str] = _LOADED["LETTER_PAPER"]
NO_PHOTO: list[str] = _LOADED["NO_PHOTO"]
DATES: dict[str, dict[str, Any]] = _LOADED["DATES"]
ALSO_CALLED: dict[str, list[str]] = _LOADED["ALSO_CALLED"]  # read by init's question alone, never in an advert
# Currencies written with a "$" besides the US dollar, so a plain "$" may mean one of them.
OTHER_DOLLARS: list[str] = _LOADED["OTHER_DOLLARS"]


def find_country(answer: str) -> str | None:
    """A country's name from what someone typed: its name, short name or two-letter code, any case."""
    a = answer.strip().lower()
    for name, c in COUNTRIES.items():
        if a in (name.lower(), c["short"].lower(), c["code"].lower()):
            return name
    return None


# Names among a country's `places` for all of it or for one of its parts, where the others are towns.
NO_TOWN = (
    "Britain", "Great Britain", "England", "Scotland", "Wales", "Northern Ireland", "Deutschland", "España", "Holland",
    "USA", "U.S.",
)  # fmt: skip
PARTS = ("England", "Scotland", "Wales", "Northern Ireland")  # of the United Kingdom, as a state is of its country
# Names of a state or country that are a town's too, so that after another town they could be either.
TOWN_TOO = ("New York", "Washington", "Quebec", "Québec", "Singapore", "Luxembourg", "Monaco", "Hong Kong", "Macau")


def area(name: str) -> tuple[set[str], bool]:
    """The countries `name` can stand in when it is a country, a state or its code, and whether it is a whole country.

    WA is a state's code in two of them, and CA is Canada as well as California. No country at all for a town.
    """
    text = name.strip().lower()
    text = text.removeprefix("the ")
    whole = {n for n in COUNTRIES if n == find_country(text)} | {n for n in ELSEWHERE if n.lower() == text}
    if text in {n.lower() for n in NO_TOWN}:
        whole |= {n for n, entry in COUNTRIES.items() if text in {p.lower() for p in entry["places"]}}
    is_part = text in {n.lower() for n in PARTS}
    states = {n for n, listed in STATES.items() if text in {s.lower() for s in listed}}
    states |= {n for n, codes in STATE_CODES.items() if text.upper() in codes}
    return whole | states, bool(whole) and not is_part


def homes_of(town: str) -> set[str]:
    """The countries this file puts a town in; none for the many towns it does not name."""
    listed = {n for n, entry in COUNTRIES.items() if town.lower() in {p.lower() for p in every_name(entry["places"])}}
    return listed | {home for name, homes in SHARED_NAMES.items() if name.lower() == town.lower() for home in homes}


CLOCK = Path("/etc/localtime")  # a link to the time zone's file (localtime(5)), on macOS too; Windows has none


def here() -> str:
    """The country this computer's time zone is in, or "" when it names none of COUNTRIES. Nothing is looked up online.

    TZ wins over the clock's own link, as it does for the time. The system's zone.tab gives each zone's country.
    """
    zone = os.environ.get("TZ", "").removeprefix(":")
    file = CLOCK
    # One link at a time: where two zones keep the same time, a system can link one to the other, in another country.
    for _ in range(0 if zone else 5):
        if not file.is_symlink():
            break
        file = file.parent / file.readlink()
        if found := re.search(r"/zoneinfo/(.+)", file.as_posix()):
            zone = found[1]
            break
    for folder in zoneinfo.TZPATH if zone else ():
        table = Path(folder, "zone.tab")  # code, coordinates, zone, comments
        if table.is_file():
            rows = (line.split("\t") for line in table.read_text(encoding="utf-8").splitlines() if line[:1] != "#")
            return next((find_country(row[0]) or "" for row in rows if row[2:3] == [zone]), "")
    return ""


def floor(cfg: dict[str, Any]) -> int:
    """The salary floor in the pay currency (`salary_floor_gbp` is read too, from older configs)."""
    return int(cfg.get("salary_floor") or cfg.get("salary_floor_gbp") or 0)


def not_there(what: str, instead: str = "") -> SystemExit:
    """A stop for what your settings name and your copy of places.toml has not, as the settings themselves are checked."""
    mine = ui.short(files.user_dir() / "data" / "places.toml")
    instead = instead or f"choose another with {files.program()} init"
    return SystemExit(f"{mine} has no {what}. Add it there, or {instead}.")


def own_line(name: str, line: str, ref: dict[str, Any] | None = None) -> Any:
    """What your country's entry says there, or a stop. files.IN_EACH leaves it out, as no other country's is read."""
    entry = (ref or _REF)["countries"][name]
    if line not in entry:
        mine, shipped = (ui.short(folder / "data" / "places.toml") for folder in (files.user_dir(), files.SHIPPED))
        raise SystemExit(
            f"{mine} has no line for {line} in [countries.{files.toml_key(name)}]. Write it as in {shipped}."
        )
    return entry[line]


def country(cfg: dict[str, Any], ref: dict[str, Any] | None = None) -> dict[str, Any]:
    """The configured country's entry, with its name and the currency in use, from `ref` or the tables in use."""
    name, known = cfg.get("country") or "United Kingdom", (ref or _REF)["countries"]
    if name not in known:
        raise not_there(f"country {name!r}")
    if (region := known[name]["region"]) not in (ref or _REF)["regions"]:
        raise not_there(f"region {region!r}", f"correct the region of {name!r}")
    own = {"eu": own_line(name, "eu", ref), "currency": currency(cfg, ref)}
    return {"name": name, "jobicy": "", **known[name], **own}


def language(cfg: dict[str, Any]) -> str:
    """The language `locale` names, in words Claude reads, such as "British English" for en-GB.

    The code is matched in any case, with "-" or "_". A locale missing from [languages] gets
    its language with the code after it ("English (en-ZA)"), and an unknown language the code
    alone, which Claude reads as well. An empty locale means the shipped default, en-GB.
    """
    code = (cfg.get("locale") or "").strip().replace("_", "-") or "en-GB"
    names = {k.lower(): v for k, v in LANGUAGES.items()}
    if name := names.get(code.lower()):
        return name
    if name := names.get(code.split("-")[0].lower()):
        return f"{name} ({code})"
    return code


def paper(cfg: dict[str, Any]) -> str:
    """The paper a CV is printed on, as CSS names it: `paper` if set, otherwise the country's own."""
    chosen = str(cfg.get("paper") or "auto")
    if chosen == "auto":
        return "letter" if (cfg.get("country") or "United Kingdom") in LETTER_PAPER else "A4"
    return chosen


def long_date(day: date, locale: str) -> str:
    """A date as a letter gives it in the language of `locale`, such as "24 December 2026" for en-GB."""
    forms = {code.lower(): form for code, form in DATES.items()}
    code = (locale or "en-GB").replace("_", "-").lower()
    known = forms.get(code.split("-")[0], {}) | forms.get(code, {})
    if not known:
        return day.isoformat()
    return str(known["form"]).format(day=day.day, month=known["months"][day.month - 1], year=day.year)


def currency(cfg: dict[str, Any], ref: dict[str, Any] | None = None) -> str:
    """The currency for pay: `currency` if set, otherwise the country's own."""
    code: str = (cfg.get("currency") or own_line(cfg.get("country") or "United Kingdom", "currency", ref)).upper()
    if code not in (ref or _REF)["currencies"]:
        raise not_there(f"currency {code!r}")
    return code


def rates(cfg: dict[str, Any]) -> dict[str, float]:
    """US dollars per unit of each currency, with any `fx_to_usd` overrides."""
    return {code: c["usd"] for code, c in CURRENCIES.items()} | dict(cfg.get("fx_to_usd") or {})


def convert(amount: float, from_code: str, to_code: str, usd: dict[str, float]) -> float:
    return amount if from_code == to_code else amount * usd[from_code] / usd[to_code]


def money(amount: int | float | None, code: str) -> str:
    """'£60,000', 'CHF 120,000' or '' for no amount."""
    return "" if amount is None else f"{CURRENCIES[code]['symbol']}{round(amount):,}"


# What adverts call the European Union and its wider single market.
EU_TERMS = ["EU", "European Union", "EEA", "European Economic Area"]


def region_terms(c: dict[str, Any]) -> list[str]:
    return REGIONS[c["region"]] + (["EU", "European Union"] if c["eu"] else [])


def locations_ok(c: dict[str, Any]) -> list[str]:
    """Places that count as reachable: the country, its region, anywhere, and plain 'Remote'."""
    return [*c["places"], *region_terms(c), *ANYWHERE, "Remote"]


def other_regions(c: dict[str, Any]) -> list[str]:
    """What adverts call the regions you don't live in."""
    out = [t for region, terms in REGIONS.items() if region != c["region"] for t in terms]
    return [*out, "LATAM", "Latin America"]


def not_yours(c: dict[str, Any], places: list[str]) -> list[str]:
    """These places without the names that your country has too: London, for someone in Canada."""
    return [p for p in places if c["name"] not in SHARED_NAMES.get(p, [])]


def locations_blocked(c: dict[str, Any]) -> list[str]:
    """Places outside the region that drop a listing when they're the only ones named."""
    out = [p for other in COUNTRIES.values() if other["region"] != c["region"] for p in other["places"]]
    return [*out, *other_regions(c)]


def elsewhere(c: dict[str, Any]) -> list[str]:
    """Names that are surely outside your country and region. A name in none of these lists is only unknown."""
    out = [p for name, other in COUNTRIES.items() if name != c["name"] for p in other["places"]]
    out += [s for name, states in STATES.items() if name != c["name"] for s in states]
    out += [*ELSEWHERE, *other_regions(c), *([] if c["eu"] else EU_TERMS)]
    return not_yours(c, every_name(out))


def lives_elsewhere(c: dict[str, Any], near: re.Pattern[str]) -> list[str]:
    """Countries and towns outside yours that an advert can ask you to live in. States stay out: they are too common.

    A country with a place in reach of you (`near`) stays out as well.
    """
    states = {s for of_one in STATES.values() for s in of_one}
    others = [o["places"] for name, o in COUNTRIES.items() if name != c["name"]]
    out = [p for them in others if not any(near.search(p) for p in every_name(them)) for p in them if p not in states]
    return not_yours(c, every_name([*out, *ELSEWHERE]))


def reachable(c: dict[str, Any], states: bool = True) -> re.Pattern[str]:
    """Words that mean a location includes you: the country, its region or anywhere.

    With `states`, its states count too, and so do its towns by their other names. A name that is only the end of
    another place's does not, such as Ireland in "Northern Ireland".
    """
    words = [*region_terms(c), *ANYWHERE]
    return at_home(c, words) if states else place_pattern([*c["places"], *words])


def at_home(c: dict[str, Any], more: Iterable[str] = ()) -> re.Pattern[str]:
    """Names in your own country: its places, by every name they have, and its states. `more` are words to add."""
    return place_pattern([*every_name(c["places"]), *STATES.get(c["name"], []), *more], longer=every_place())


def in_text(c: dict[str, Any]) -> str:
    """An expression for your country's names in an advert's text: its places, and "U.K." for UK.

    "us" in small letters is a word there, never the country, and New England is in the US.
    """
    names = every_name(c["places"])
    dotted = [".".join(n) + "." for n in names if n.isalpha() and n.isupper()]
    return r"(?!(?-i:us\b))" + place_pattern([*dotted, *names], longer=[*every_place(), "New England"]).pattern


def every_name(towns: list[str]) -> list[str]:
    """These names, with the other names each town in SAME_TOWN has."""
    return [*towns, *(n for same in SAME_TOWN if set(same) & set(towns) for n in same if n not in towns)]


def every_place() -> list[str]:
    """Every name of a country, state or town in the file."""
    return [
        *(p for c in COUNTRIES.values() for p in c["places"]),
        *(s for states in STATES.values() for s in states),
        *ELSEWHERE,
    ]


def beyond(c: dict[str, Any]) -> list[str]:
    """Every name in the file but those of your own country's states, which hold its name rightly: "South Australia"."""
    mine = STATES.get(c["name"], [])
    return [p for p in every_place() if p not in mine]


def state_code(codes: Iterable[str]) -> re.Pattern[str]:
    """One of these state codes, in capitals and where an address has it: "Perth, WA", "Milton QLD 4064" or "NSW"."""
    codes = "|".join(codes)
    if not codes:
        return re.compile(r"(?!)")
    return re.compile(
        rf"(?:^|[,(/|]\s*|(?<=[A-Z])-|\s-\s|(?<=[a-z])\s)(?:{codes})(?=\s*(?:$|[,()/|]|\d{{4}})|\s-\s|-[A-Z][a-z])"
    )


def own_codes(c: dict[str, Any]) -> list[str]:
    """The codes of your own country's states."""
    return STATE_CODES.get(c["name"], [])


def other_codes(c: dict[str, Any]) -> list[str]:
    """The codes of other countries' states, without any that is also a state's of yours or your country's own code."""
    mine = {*own_codes(c), c["code"]}
    return [code for name, codes in STATE_CODES.items() if name != c["name"] for code in codes if code not in mine]


def place_pattern(words: list[str], longer: Iterable[str] = ()) -> re.Pattern[str]:
    """Any of these place names as whole words, but not as the end of one of the `longer` names.

    Lookarounds, not \\b: \\b needs a letter after the last character, so "U.S." would never match
    before a space or a bracket.
    """
    apart = {
        w: "".join(rf"(?<!{re.escape(n[: -len(w)])})" for n in sorted(set(longer) - set(words)) if n.endswith(f" {w}"))
        for w in words
    }
    return re.compile(r"(?<!\w)(" + "|".join(apart[w] + re.escape(w) for w in words) + r")(?!\w)", re.I)
