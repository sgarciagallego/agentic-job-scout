"""Countries, regions and currencies: where you live decides what counts as reachable and how pay reads.

`country` in config.json picks an entry in COUNTRIES. Its currency is the default for pay
(the salary floor, estimates and conversions) unless `currency` names another. Accepted and
blocked places default from the country too, unless `locations_ok` or `locations_blocked`
are set by hand.

Exchange rates are rough and only used to check foreign pay against your floor. Override
any of them with `fx_to_usd` in config.json (units of US dollars per unit of the currency).
"""

from __future__ import annotations

import re
from typing import Any

# Rough rates, US dollars per unit, December 2026.
CURRENCIES: dict[str, dict[str, Any]] = {
    "GBP": {"symbol": "£", "usd": 1.27},
    "EUR": {"symbol": "€", "usd": 1.08},
    "USD": {"symbol": "$", "usd": 1.0},
    "CAD": {"symbol": "CA$", "usd": 0.73},
    "AUD": {"symbol": "A$", "usd": 0.66},
    "NZD": {"symbol": "NZ$", "usd": 0.60},
    "CHF": {"symbol": "CHF ", "usd": 1.12},
    "SEK": {"symbol": "SEK ", "usd": 0.095},
    "NOK": {"symbol": "NOK ", "usd": 0.093},
    "DKK": {"symbol": "DKK ", "usd": 0.145},
    "PLN": {"symbol": "PLN ", "usd": 0.25},
    "INR": {"symbol": "₹", "usd": 0.012},
    "SGD": {"symbol": "S$", "usd": 0.74},
}

REGIONS: dict[str, list[str]] = {
    "Europe": ["Europe", "EMEA"],
    "North America": ["North America", "Americas"],
    "APAC": ["APAC", "Asia Pacific", "Asia-Pacific"],
}
ANYWHERE = ["Worldwide", "Anywhere", "Global"]

# short: how the review names it; places: words in a location that mean this country;
# eu: whether "EU" includes it (the UK isn't in the EU); jobicy: that board's geo filter.
COUNTRIES: dict[str, dict[str, Any]] = {
    "United Kingdom": {
        "code": "GB",
        "short": "UK",
        "currency": "GBP",
        "region": "Europe",
        "eu": False,
        "jobicy": "uk",
        "places": [
            "UK",
            "United Kingdom",
            "Great Britain",
            "Britain",
            "England",
            "Scotland",
            "Wales",
            "Northern Ireland",
            "London",
            "Manchester",
            "Edinburgh",
            "Bristol",
            "Cambridge",
        ],
    },
    "Ireland": {
        "code": "IE",
        "short": "Ireland",
        "currency": "EUR",
        "region": "Europe",
        "eu": True,
        "jobicy": "ireland",
        "places": ["Ireland", "Dublin", "Cork"],
    },
    "Germany": {
        "code": "DE",
        "short": "Germany",
        "currency": "EUR",
        "region": "Europe",
        "eu": True,
        "jobicy": "germany",
        "places": ["Germany", "Deutschland", "Berlin", "Munich", "Hamburg"],
    },
    "France": {
        "code": "FR",
        "short": "France",
        "currency": "EUR",
        "region": "Europe",
        "eu": True,
        "jobicy": "france",
        "places": ["France", "Paris", "Lyon"],
    },
    "Spain": {
        "code": "ES",
        "short": "Spain",
        "currency": "EUR",
        "region": "Europe",
        "eu": True,
        "jobicy": "spain",
        "places": ["Spain", "España", "Madrid", "Barcelona", "Valencia"],
    },
    "Portugal": {
        "code": "PT",
        "short": "Portugal",
        "currency": "EUR",
        "region": "Europe",
        "eu": True,
        "jobicy": "portugal",
        "places": ["Portugal", "Lisbon", "Porto"],
    },
    "Netherlands": {
        "code": "NL",
        "short": "Netherlands",
        "currency": "EUR",
        "region": "Europe",
        "eu": True,
        "jobicy": "netherlands",
        "places": ["Netherlands", "Holland", "Amsterdam", "Rotterdam"],
    },
    "Poland": {
        "code": "PL",
        "short": "Poland",
        "currency": "PLN",
        "region": "Europe",
        "eu": True,
        "jobicy": "poland",
        "places": ["Poland", "Warsaw", "Krakow", "Kraków"],
    },
    "Sweden": {
        "code": "SE",
        "short": "Sweden",
        "currency": "SEK",
        "region": "Europe",
        "eu": True,
        "jobicy": "sweden",
        "places": ["Sweden", "Stockholm"],
    },
    "Switzerland": {
        "code": "CH",
        "short": "Switzerland",
        "currency": "CHF",
        "region": "Europe",
        "eu": False,
        "jobicy": "switzerland",
        "places": ["Switzerland", "Zurich", "Zürich", "Geneva"],
    },
    "United States": {
        "code": "US",
        "short": "US",
        "currency": "USD",
        "region": "North America",
        "eu": False,
        "jobicy": "usa",
        "places": ["US", "USA", "U.S.", "United States", "New York", "San Francisco", "Seattle", "Austin"],
    },
    "Canada": {
        "code": "CA",
        "short": "Canada",
        "currency": "CAD",
        "region": "North America",
        "eu": False,
        "jobicy": "canada",
        "places": ["Canada", "Toronto", "Vancouver", "Montreal"],
    },
    "Australia": {
        "code": "AU",
        "short": "Australia",
        "currency": "AUD",
        "region": "APAC",
        "eu": False,
        "jobicy": "australia",
        "places": ["Australia", "Sydney", "Melbourne"],
    },
    "New Zealand": {
        "code": "NZ",
        "short": "New Zealand",
        "currency": "NZD",
        "region": "APAC",
        "eu": False,
        "jobicy": "",
        "places": ["New Zealand", "Auckland", "Wellington"],
    },
    "India": {
        "code": "IN",
        "short": "India",
        "currency": "INR",
        "region": "APAC",
        "eu": False,
        "jobicy": "india",
        "places": ["India", "Bangalore", "Bengaluru", "Hyderabad", "Pune"],
    },
    "Singapore": {
        "code": "SG",
        "short": "Singapore",
        "currency": "SGD",
        "region": "APAC",
        "eu": False,
        "jobicy": "singapore",
        "places": ["Singapore"],
    },
}


# How each currency is written before a number. "$" alone means US dollars, so "CA$" and "A$" aren't read as it.
# Prefixed symbols need a non-letter before them, so "US$" isn't read as "S$" and "CA$" isn't read as "A$".
SYMBOL_PATTERNS: dict[str, str] = {
    "GBP": r"£",
    "EUR": r"€",
    "USD": r"(?:US\$|(?<![A-Za-z])\$)",
    "CAD": r"(?<![A-Za-z])(?:CA|C)\$",
    "AUD": r"(?<![A-Za-z])(?:AU|A)\$",
    "NZD": r"(?<![A-Za-z])NZ\$",
    "CHF": r"CHF",
    "SEK": r"SEK",
    "NOK": r"NOK",
    "DKK": r"DKK",
    "PLN": r"PLN",
    "INR": r"₹|(?<![A-Za-z])Rs\.?(?=\s?\d)",  # "Rs 15,00,000", never the end of "years"
    "SGD": r"(?<![A-Za-z])S\$",
}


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
        raise SystemExit(f"country {name!r} isn't known: use one of {', '.join(COUNTRIES)}")
    return {"name": name, **COUNTRIES[name], "currency": currency(cfg)}


def currency(cfg: dict[str, Any]) -> str:
    """The currency for pay: `currency` if set, otherwise the country's own."""
    code: str = (cfg.get("currency") or COUNTRIES[cfg.get("country") or "United Kingdom"]["currency"]).upper()
    if code not in CURRENCIES:
        raise SystemExit(f"currency {code!r} isn't known: use one of {', '.join(CURRENCIES)}")
    return code


def rates(cfg: dict[str, Any]) -> dict[str, float]:
    """US dollars per unit of each currency, with any `fx_to_usd` overrides."""
    return {code: c["usd"] for code, c in CURRENCIES.items()} | dict(cfg.get("fx_to_usd") or {})


def convert(amount: float, from_code: str, to_code: str, usd: dict[str, float]) -> float:
    return amount * usd[from_code] / usd[to_code]


def money(amount: int | float | None, code: str) -> str:
    """'£60,000', 'CHF 120,000' or '' for no amount."""
    return "" if amount is None else f"{CURRENCIES[code]['symbol']}{round(amount):,}"


def region_terms(c: dict[str, Any]) -> list[str]:
    return REGIONS[c["region"]] + (["EU", "European Union"] if c["eu"] else [])


def locations_ok(c: dict[str, Any]) -> list[str]:
    """Places that count as reachable: the country, its region, anywhere, and plain 'Remote'."""
    return [*c["places"], *region_terms(c), *ANYWHERE, "Remote"]


def locations_blocked(c: dict[str, Any]) -> list[str]:
    """Places outside the region that drop a listing when they're the only ones named."""
    out = [p for name, other in COUNTRIES.items() if other["region"] != c["region"] for p in other["places"]]
    out += [t for region, terms in REGIONS.items() if region != c["region"] for t in terms]
    return [*out, "LATAM", "Latin America"]


def reachable(c: dict[str, Any]) -> re.Pattern[str]:
    """Words that mean a location includes you: the country, its region or anywhere."""
    words = [*c["places"], *region_terms(c), *ANYWHERE]
    return place_pattern(words)


def place_pattern(words: list[str]) -> re.Pattern[str]:
    """Any of these place names as whole words.

    Lookarounds, not \\b: \\b needs a letter after the last character, so "U.S." would never match
    before a space or a bracket.
    """
    return re.compile(r"(?<!\w)(" + "|".join(map(re.escape, words)) + r")(?!\w)", re.I)
