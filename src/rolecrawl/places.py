"""Countries, regions and currencies: where you live decides what counts as reachable and how pay reads.

`country` in config.toml picks an entry in data/places.toml. Its currency is the default for pay
(the salary floor, estimates and conversions) unless `currency` names another. Accepted and
blocked places default from the country too, unless `locations_ok` or `locations_blocked`
are set by hand.

Exchange rates are rough and only used to check foreign pay against your floor. Override
any of them with `fx_to_usd` in config.toml (units of US dollars per unit of the currency).
"""

from __future__ import annotations

import re
from typing import Any

from . import files

# The tables themselves are in data/places.toml (or your copy of it), with a comment on each field.
_REF = files.reference("places")
CURRENCIES: dict[str, dict[str, Any]] = _REF["currencies"]
REGIONS: dict[str, list[str]] = _REF["regions"]
ANYWHERE: list[str] = _REF["anywhere"]
COUNTRIES: dict[str, dict[str, Any]] = _REF["countries"]


def languages(ref: dict[str, Any]) -> dict[str, str]:
    """Locale codes and the language each names: the shipped [languages], with any of your own on top.

    Your copy of places.toml may predate [languages], so the shipped names stay underneath it.
    """
    shipped: dict[str, str] = files.read_toml(files.SHIPPED / "data/places.toml").get("languages", {})
    mine: dict[str, str] = ref.get("languages", {})
    return shipped | mine


# Locale codes and the language each names, for the review and research prompts.
LANGUAGES: dict[str, str] = languages(_REF)
# How each currency is written before a number in adverts, as a regular expression.
SYMBOL_PATTERNS: dict[str, str] = {code: c["pattern"] for code, c in CURRENCIES.items()}


def names(key: str) -> Any:
    """A list of names from your copy of places.toml, or the shipped one when your copy was made before the list."""
    return _REF[key] if key in _REF else files.read_toml(files.SHIPPED / "data/places.toml")[key]


# Names that are surely outside every listed country, the countries that share a name, and states by country.
ELSEWHERE: list[str] = names("elsewhere")
SHARED: dict[str, list[str]] = names("shared_names")
STATES: dict[str, list[str]] = names("states")


# Currencies written with a "$" besides the US dollar, so a plain "$" may mean one of them.
OTHER_DOLLARS = [code for code, c in CURRENCIES.items() if c["symbol"].endswith("$") and code != "USD"]


def find_country(answer: str) -> str | None:
    """A country's name from what someone typed: its name, short name or two-letter code, any case."""
    a = answer.strip().lower()
    for name, c in COUNTRIES.items():
        if a in (name.lower(), c["short"].lower(), c["code"].lower()):
            return name
    return None


def floor(cfg: dict[str, Any]) -> int:
    """The salary floor in the pay currency (`salary_floor_gbp` is read too, from older configs)."""
    return int(cfg.get("salary_floor") or cfg.get("salary_floor_gbp") or 0)


def country(cfg: dict[str, Any]) -> dict[str, Any]:
    """The configured country's entry, with its name and the currency in use."""
    name = cfg.get("country") or "United Kingdom"
    if name not in COUNTRIES:
        raise SystemExit(f"country {name!r} is unknown: use one of {', '.join(COUNTRIES)}")
    return {"name": name, **COUNTRIES[name], "currency": currency(cfg)}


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


def currency(cfg: dict[str, Any]) -> str:
    """The currency for pay: `currency` if set, otherwise the country's own."""
    code: str = (cfg.get("currency") or COUNTRIES[cfg.get("country") or "United Kingdom"]["currency"]).upper()
    if code not in CURRENCIES:
        raise SystemExit(f"currency {code!r} is unknown: use one of {', '.join(CURRENCIES)}")
    return code


def rates(cfg: dict[str, Any]) -> dict[str, float]:
    """US dollars per unit of each currency, with any `fx_to_usd` overrides."""
    return {code: c["usd"] for code, c in CURRENCIES.items()} | dict(cfg.get("fx_to_usd") or {})


def convert(amount: float, from_code: str, to_code: str, usd: dict[str, float]) -> float:
    return amount * usd[from_code] / usd[to_code]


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
    return [p for p in places if c["name"] not in SHARED.get(p, [])]


def locations_blocked(c: dict[str, Any]) -> list[str]:
    """Places outside the region that drop a listing when they're the only ones named."""
    out = [p for other in COUNTRIES.values() if other["region"] != c["region"] for p in other["places"]]
    return [*out, *other_regions(c)]


def elsewhere(c: dict[str, Any]) -> list[str]:
    """Names that are surely outside your country and region. A name in none of these lists is only unknown."""
    out = [p for name, other in COUNTRIES.items() if name != c["name"] for p in other["places"]]
    out += [s for name, states in STATES.items() if name != c["name"] for s in states]
    out += [*ELSEWHERE, *other_regions(c), *([] if c["eu"] else EU_TERMS)]
    return not_yours(c, out)


def reachable(c: dict[str, Any], states: bool = True) -> re.Pattern[str]:
    """Words that mean a location includes you: the country, its states if asked, its region or anywhere."""
    words = [*c["places"], *(STATES.get(c["name"], []) if states else []), *region_terms(c), *ANYWHERE]
    return place_pattern(words)


def place_pattern(words: list[str]) -> re.Pattern[str]:
    """Any of these place names as whole words.

    Lookarounds, not \\b: \\b needs a letter after the last character, so "U.S." would never match
    before a space or a bracket.
    """
    return re.compile(r"(?<!\w)(" + "|".join(map(re.escape, words)) + r")(?!\w)", re.I)
