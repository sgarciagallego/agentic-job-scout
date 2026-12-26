"""Pay as adverts write it: which figures are pay, in which currency, and for a year, a month, a day or an hour.

The gate's floor and the note's pay both read adverts here, so they never disagree. Which places mean your own
country, and so your own dollar, is the caller's to say.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import zip_longest
from typing import Any

from . import places

# How many of each make a year, at most: 12 months, 260 working days, and 40 hours in each of 52 weeks.
IN_A_YEAR = {"year": 1, "month": 12, "day": 260, "hour": 2080}
# Months of pay in a year where a 13th or a 14th is usual, as in Austria and Spain. Only the floor allows for them.
MOST_MONTHS = 14
# A figure that names no year must be worth this many US dollars to be one, so that a rate or a headcount is not
# read as a salary. Rupee salaries start lower: `yearly_from` in data/places.toml.
YEARLY_FROM, YEARLY_TO = 15_000, 750_000
SAID_YEARLY_FROM = 1_000  # the same for a figure in the pay field that says it is for a year

# "55.000", "55 000" and "55'000" are thousands where they are written that way (most of Europe); "55,000",
# "15,00,000" and "90.5" as in English. A dot, space or apostrophe counts only with three digits after it.
_NUMBER = r"\d{1,3}(?:\.\d{3})+(?:,\d\d?)?(?!\d|,\d)|\d{1,3}(?:[ \u00a0\u202f'\u2019]\d{3})+(?!\d)|\d[\d,]*(?:\.\d+)?"
_SCALES = {"k": 1e3, "l": 1e5, "lpa": 1e5, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "crore": 1e7, "cr": 1e7}
_WORDS = {"EUR": "euros?"}  # a currency's everyday name after a number

# A word is a word of its own: the Dutch "aan" is no "a" with the French "an" after it.
_PER = r"(?:(?:per|an?|each|every|pro|par|je)[ /]|p[ /]?|/ ?)"
# The words straight after a figure that say what it is for, in English, German, French and Dutch.
_AFTER = re.compile(
    r"\s?(?:/-|,-)?\s?[+(]?\s?(?:(?:gross|brutto|bruto|brut)\s)?(?:"
    rf"(?P<year>{_PER}(?:annum|year|yr|jahr|jaar|an)\b|p\.?\s?a\b|annually\b|yearly\b|a year\b|lpa\b|ctc\b)|"
    rf"(?P<month>{_PER}(?:month|mth|mo|monat|maand|mois)\b|pcm\b|monthly\b)|"
    rf"(?P<day>{_PER}(?:day|tag|dag|jour|d)\b|daily\b|tagessatz\b)|"
    rf"(?P<hour>{_PER}(?:hour|hr|h|stunde|std|uur|u|heure)\b|hourly\b|stundensatz\b))",
    re.I,
)
# The words just before one that do.
_BEFORE = re.compile(
    r"\b(?:(?P<year>annual salary|yearly salary|jahresgehalt|jaarsalaris|ctc)|(?P<month>monthly (?:salary|pay|rate)|monatsgehalt|maandsalaris)|"
    r"(?P<day>da(?:y|ily) rate|tagessatz|dagtarief)|(?P<hour>hourly (?:rate|pay)|stundensatz|uurtarief))\b[^\d.;\n]{0,15}$",
    re.I,
)
# A word that makes a figure beside it pay, even one that cannot be read as a year's.
_PAY_WORD = (
    r"\b(?:salary|pay|rate|compensation|remuneration|ctc|stipend|gehalt|salaire|\w*salaris|dagtarief|uurtarief)\b"
)
_ABOUT_PAY = re.compile(_PAY_WORD + r"(?:[^.;,]|,(?=\d)){0,60}$", re.I)
_PAY_AFTER = re.compile(r"\s(?:\w+ )?" + _PAY_WORD, re.I)
# Words that give a figure another purpose, such as "a learning budget of £1000/year". Some do so only after it, as
# "£50 a month towards your gym" is no pay, and "Fitness coach: £900 per month" is.
_NOT_PAY = (
    r"budget|zuschuss|reiskosten|\b(?:(?<!internship )allowance|contribution|reimburse\w*|vouchers?|membership|"
    r"relocat\w+|sign(?:ing|[- ]?on)|referral)\b"
)
_NOT_PAY_BEFORE = re.compile(_NOT_PAY, re.I)
_NOT_PAY_AFTER = re.compile(
    _NOT_PAY + r"|\b(?:towards?|to spend|to learn|gym|fitness|wellness|well-?being|lunch|meals?|home office|"
    r"for (?:your )?(?:own )?(?:learning|training(?! period)|courses|books|equipment|travel))\b",
    re.I,
)
# Words that say a figure is only where the pay starts, in the same languages: "from £50,000", "£50k+", "ab 50.000 €".
_STARTS = re.compile(
    r"(?<![\w-])(?:from|start(?:s|ing)?(?: (?:salary|pay|rate))?(?: (?:at|from|of|is))?|at least|(?:no|not) less than|"
    r"min(?:imum|imaal|imal|\.)?(?: (?:\w+ )?(?:salary|pay|rate|wage))?(?: (?:of|is))?|minstens|mindestens|"
    r"(?:more|higher) than|over|above|upwards of|in excess of|ab|vanaf|\u00e0 partir de|d\u00e8s|au moins)"
    r"\s?:?\s?(?:(?:around|about|approx\.?|circa|ca?\.)\s)?$",
    re.I,
)
# Words close behind a figure that say the next one is the most: "min £50,000, max £60,000".
_AT_MOST = re.compile(
    r"^[^.;\n]{0,20}\b(?:max(?:imum|imaal|imal|\.)?|up to|(?:rising|increasing) to|tot|bis(?: zu)?|jusqu['\u2019]\u00e0)"
    r"\s?:?\s?$",
    re.I,
)
_OR_MORE = re.compile(
    r"\+(?!\w)|\.?\s?\(?(?:or (?:more|above|over|higher|up(?:wards?)?)|and (?:above|up(?:wards?)?)|upwards?|onwards?|"
    r"min(?:imum|imaal)?)\b(?! to\b)",
    re.I,
)
# "We pay up to £20,000 towards relocation": there "pay" is what the company does, and the figure is no salary. The
# words for what it is stand between the two, or behind the figure with nothing that parts them. Behind a bracket, a
# comma, a colon or a dash they can say what the sum is for, "£20,000 (to help with relocation)", or what comes with a
# salary, "£70,000 (relocation included)". No list of words tells the two apart.
_WE_PAY = re.compile(
    r"\b(?:we|will|can|also|to|['\u2019]ll) (?:\w+ )?pay\b(?:(?!salary|compensation|remuneration|rate)[^.;,]){0,60}$",
    re.I,
)
_ASIDE = re.compile(r"[,(:]|\s[-\u2013\u2014]\s")
# Where the words beside a figure go on to something else: "£900 per month and a learning budget", but not
# "£1,000 a year learning and development budget", nor at the full stop of "approx. £1,000".
_AND = r"(?:,|\b(?:and|plus|with|including|excluding|und|mit|en|inclusief|exclusief|et|avec)\b)"
_PART = re.compile(
    r"[;+?!\n]|(?<!\bca)(?<!\bapprox)(?<!\bmax)(?<!\bmin)\.(?!\d)|"
    rf"^\s?{_AND}|{_AND}(?:\s(?:an?|the|eine[nr]?|een|une?)\b|\s?$)",
    re.I,
)
# Lever's own way: "30-45 per hour (USD)".
_CODE_LAST = re.compile(r"(\d)( per [\w-]+) \(([A-Z]{3})\)")


def tables(of_places: dict[str, Any]) -> dict[str, re.Pattern[str]]:
    """What this module makes of places.tables, by name."""
    codes = "|".join(["USD", *of_places["OTHER_DOLLARS"]])
    return {
        # An advert that says which dollar it means, by a code or a symbol such as "US$" or "CA$"
        "NAMED_DOLLAR": re.compile(rf"\b(?:{codes})|(?<![A-Za-z])(?:US|CA|C|AU|A|NZ|S)\$"),
        "_FIGURE": _pattern(of_places["SYMBOL_PATTERNS"]),
    }


def _pattern(symbols: dict[str, str]) -> re.Pattern[str]:
    """One figure, or a range, with its currency before or after either end: "€40-50k", "40.000 € - 50.000 €"."""

    def currency(i: int) -> str:
        every = {
            code: rf"(?<![A-Za-z]){code}(?![A-Za-z])(?:\s?\$)?|{p}" + (rf"|{_WORDS[code]}\b" if code in _WORDS else "")
            for code, p in symbols.items()
        }
        return "(?:" + "|".join(f"(?P<{code}{i}>{p})" for code, p in every.items()) + ")"

    def number(i: int) -> str:
        scales = "|".join(sorted(_SCALES, key=len, reverse=True))
        return rf"(?P<n{i}>{_NUMBER})(?:\s?(?P<s{i}>{scales})(?![^\W_]))?(?:\s?{currency(i + 1)}(?!\s?\d))?"

    to = r"\s?(?:-|\u2013|\u2014|to|tot|bis|\u00e0)\s?"
    return re.compile(rf"(?:{currency(0)}\s?|(?<![\w.,])){number(1)}(?:{to}(?:{currency(3)}\s?)?{number(4)})?", re.I)


NAMED_DOLLAR, _FIGURE = tables(vars(places)).values()


@dataclass(frozen=True)
class Figure:
    """One figure or range in an advert: each end with its currency, what it is for ("" when unsaid), and its words.

    `about_pay` says that it may be pay, as one "a year" may, and `aside` that its own words give it another purpose.
    `spent` says that the company pays it for that purpose, so that it is no salary in any case, and `doubtful` that it
    can be a salary or not.
    `open` says that the pay can be more than its last end, as "from £50,000" and "£50k+" do. `caps` says that this
    one is the most, and the one before it the least.
    """

    ends: tuple[tuple[float, str], ...]
    per: str
    words: str
    about_pay: bool
    aside: bool
    spent: bool
    doubtful: bool
    open: bool
    caps: bool


@dataclass(frozen=True)
class Reading:
    """An advert's pay in your currency: the range for one `per`, and what the advert says word for word.

    `high` alone is None when the advert names only where the pay starts. Both are when it states pay that could not be
    read, and `words` then quotes it. Neither is rounded, as an hour's pay is multiplied by 2,080.
    `converted` says another currency was read, and `sure` that the pay can be no more, so the floor may use it.
    """

    low: float | None = None
    high: float | None = None
    per: str = "year"
    words: str = ""
    converted: bool = False
    sure: bool = True

    @property
    def yearly(self) -> tuple[int | None, int | None]:
        """The range for a year: a month's pay twelve times. A day's or an hour's gives none, as nobody says how many."""
        if self.per not in ("year", "month"):
            return None, None
        n = IN_A_YEAR[self.per]
        low, high = (None if end is None else round(end * n) for end in (self.low, self.high))
        return low, high

    @property
    def most(self) -> int | None:
        """The most the top of the range can come to in a year, for the floor. None when it is not sure to be the pay."""
        if self.high is None or not self.sure:
            return None
        return round(self.high * (MOST_MONTHS if self.per == "month" else IN_A_YEAR[self.per]))


def number(s: str) -> float:
    """A number as written in an advert: "55,000", "55.000", "55 000", "55'000" and "90.5" all read as intended."""
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d\d?)?", s):
        return float(s.replace(".", "").replace(",", "."))
    return float(re.sub(r"[, \u00a0\u202f'\u2019]", "", s))


def figures(text: str, dollar: str = "USD") -> list[Figure]:
    """Every figure in the text that has a currency, or is in lakh, which only rupees are. A plain "$" is `dollar`."""
    text, last = _CODE_LAST.sub(r"\1 \3\2", text), 0
    found: list[Figure] = []
    for m in _FIGURE.finditer(text):
        codes = [next((c for c in places.CURRENCIES if m[f"{c}{i}"]), "") for i in (0, 2, 3, 5)]
        codes = [dollar if c == "USD" and m[f"USD{i}"] == "$" else c for c, i in zip(codes, (0, 2, 3, 5), strict=True)]
        scales = [(m[f"s{i}"] or "").lower() for i in (1, 4)]
        lakh = any(_SCALES.get(s, 0) >= 1e5 for s in scales)
        any_code = next((c for c in codes if c), "INR" if lakh else "")
        if not any_code or (lakh and any_code != "INR"):
            continue
        first, second = number(m["n1"]), number(m["n4"]) if m["n4"] else None
        shared = second is not None and not scales[0] and first < 1000 and (codes[0] or not codes[2])
        ends = [(first * _SCALES.get(scales[1] if shared else scales[0], 1), codes[0] or codes[1] or any_code)]
        if second is not None:
            ends.append((second * _SCALES.get(scales[1], 1), codes[2] or codes[3] or any_code))
        after = _AFTER.match(text, m.end())
        said = after or _BEFORE.search(text[max(0, m.start() - 40) : m.start()])
        per = "year" if "lpa" in scales else (said.lastgroup or "") if said else ""
        end = after.end() if after else m.end()
        pay_word = _ABOUT_PAY.search(text[max(0, m.start() - 80) : m.start()]) or _PAY_AFTER.match(text, m.end())
        about = bool(pay_word or "lpa" in scales or (per and any(codes)))
        before, behind = text[max(0, m.start() - 80) : m.start()], text[end : end + 80]
        purpose = _NOT_PAY_BEFORE.search(_PART.split(before)[-1]) or _NOT_PAY_AFTER.search(_PART.split(behind)[0])
        aside = bool(purpose) and not lakh  # a "budget" in lakh is how adverts in India name the pay
        starts = _STARTS.search(before) if second is None else None
        more = _OR_MORE.match(text, m.end()) or _OR_MORE.match(text, end)
        words = f"{starts[0] if starts else ''}{text[m.start() : max(end, more.end() if more else 0)]}".strip()
        spent = doubtful = False
        if aside and (paid := _WE_PAY.search(before)):
            part = _PART.split(behind)[0]
            spent = bool(_NOT_PAY_BEFORE.search(paid[0]) or _NOT_PAY_AFTER.search(_ASIDE.split(part)[0]))
            doubtful = not spent and bool(_NOT_PAY_AFTER.search(part))
        caps = bool(found and _AT_MOST.search(text[last : m.start()]))
        last = end
        found.append(Figure(tuple(ends), per, words, about, aside, spent, doubtful, bool(starts or more), caps))
    return found


def _yearly(f: Figure, usd: dict[str, float], in_text: bool) -> list[tuple[float, str]]:
    """The ends of a figure that are pay for a year."""
    if f.per not in ("", "year"):
        return []
    kept = []
    for n, code in f.ends:
        start = places.CURRENCIES[code].get("yearly_from")
        if f.per and not in_text:
            enough = n * usd[code] >= SAID_YEARLY_FROM
        elif start and (f.per or not in_text):
            enough = n >= start
        else:
            enough = n * usd[code] >= YEARLY_FROM
        if enough and n * usd[code] <= YEARLY_TO:
            kept.append((n, code))
    return kept


def _rate(f: Figure, usd: dict[str, float]) -> list[tuple[float, str]]:
    """The ends of a figure that are pay by the month, day or hour: what a year of it comes to is a year's pay."""
    if f.per in ("", "year"):
        return []
    n_a_year = IN_A_YEAR[f.per]
    return [
        (n, code)
        for n, code in f.ends
        if min(YEARLY_FROM, places.CURRENCIES[code].get("yearly_from", 1e9) * usd[code])
        <= n * n_a_year * usd[code]
        <= YEARLY_TO
    ]


def _rates_of(
    in_text: list[Figure], currency: str, usd: dict[str, float]
) -> list[tuple[Figure, list[tuple[float, str]]]]:
    """The pay by the month, day or hour that a text gives in your currency, with its ends."""
    return [(f, ends) for f in in_text if f.about_pay and (ends := [e for e in _rate(f, usd) if e[1] == currency])]


def _starts(said: list[Figure], pay: list[tuple[float, str]]) -> list[Figure]:
    """The figures that only say where the pay starts: not one that the next figure caps with a higher sum of that pay."""
    return [
        f
        for f, then in zip_longest(said, said[1:])
        if f.open and not f.spent and not (then and then.caps and any(e in pay and e > f.ends[-1] for e in then.ends))
    ]


def field_dollar(field: str) -> str:
    """The currency of a plain "$" in a pay field: the one dollar it names, so "$80,000 - $100,000 CAD" is all Canadian."""
    named = [code for code in ("USD", *places.OTHER_DOLLARS) if re.search(rf"(?<![A-Za-z]){code}(?![A-Za-z])", field)]
    return named[0] if len(named) == 1 else "USD"


def unnamed_dollar(job: dict[str, Any]) -> bool:
    """Whether the advert's pay has a "$" and nothing says which dollar. A filled pay field answers for itself."""
    stated = job["pay"] if job["pay"].strip() else job["text"][:6000]
    return "$" in stated and not NAMED_DOLLAR.search(stated)


def read(job: dict[str, Any], currency: str, usd: dict[str, float], own_dollar: bool = False) -> Reading:
    """What the advert says the job pays, in `currency`.

    Amounts in your own currency are read from the pay field, and from the start of the advert where a word beside one
    says it is pay. Other currencies are read
    from the pay field alone, as adverts often quote US pay in the text, and converted at the rates in `usd`. With
    `own_dollar`, a "$" that names no dollar is yours, and otherwise it is the US one. A yearly figure comes before a
    rate, unless the rate is in the pay field and the yearly figure is not. A single figure is the high end, or the
    low one when its words say that the pay only starts there. A sum in the text that may be for something else counts
    only when no other pay is as high, and then the reading is not sure.
    """
    stated = job["pay"].strip()
    mine = own_dollar and currency in places.OTHER_DOLLARS and unnamed_dollar(job)
    in_field = figures(stated, currency if mine else field_dollar(stated)) if stated else []
    in_text = figures(job["text"][:6000], currency if mine and not stated else "USD")

    def reading(found: list[tuple[float, str]], per: str, words: str, sure: bool) -> Reading:
        ends = sorted({places.convert(n, code, currency, usd) for n, code in found})
        converted = any(code != currency for _, code in found)
        starts = [f for f in _starts(in_field, found) if f.ends[-1] in found]
        # One in the text says nothing of a range in the field that already goes higher
        of_field = any(end in found for f in in_field for end in f.ends)
        starts += [f for f in _starts(in_text, found) if f.ends[-1] in ([max(found)] if of_field else found)]
        if starts and len(ends) == 1:
            return Reading(ends[0], None, per, words or starts[0].words, converted, sure)
        return Reading(ends[0] if len(ends) > 1 else None, ends[-1], per, words, converted, sure and not starts)

    def pick(found: list[tuple[float, str]]) -> list[tuple[float, str]]:
        """The ends in your currency, or else in the first other one."""
        for code in (currency, *places.CURRENCIES):
            if of_it := [e for e in found if e[1] == code]:
                return of_it
        return []

    yearly = pick([e for f in in_field for e in _yearly(f, usd, in_text=False)])

    def of_text(doubtful: bool) -> list[tuple[float, str]]:
        said = [f for f in in_text if f.about_pay and not f.spent and f.doubtful == doubtful]
        return [e for f in said for e in _yearly(f, usd, in_text=True) if e[1] == currency]

    own_text = of_text(doubtful=False)
    clear = [places.convert(n, code, currency, usd) for n, code in (*yearly, *own_text)]
    text_rates = _rates_of(in_text, currency, usd)
    if not clear:  # a rate in the text is read when no pay is for a year
        clear = [n * IN_A_YEAR[f.per] for f, ends in text_rates for n, _ in ends]
    in_doubt = [e for e in of_text(doubtful=True) if e[0] > max(clear, default=0)]
    own_text += in_doubt
    other_sums = [n for f in in_text for n, code in _yearly(f, usd, in_text=True) if code == currency]
    rates = [(f, ends) for f in in_field if (ends := pick(_rate(f, usd)))]
    if own_text and not rates and (not yearly or yearly[0][1] == currency):
        yearly += own_text
    elif own_text and not rates:  # yours in the text wins over another currency in the field, as it needs no rate
        yearly = own_text
    if yearly:
        # A higher sum in the text may be the pay for another place, so a figure from the text alone is not sure then.
        top = max(places.convert(n, code, currency, usd) for n, code in yearly)
        # Nor is one beside a higher sum that was left out, as that can be the salary after all
        aside = [f for f in in_text if f.spent or f.doubtful]
        left_out = [n for f in aside for n, code in _yearly(f, usd, in_text=True) if code == currency]
        sure = not in_doubt and max(left_out if in_field else other_sums, default=0) <= top
        return reading(yearly, "year", stated, sure)
    if rates:
        same = [e for f, ends in rates if f.per == rates[0][0].per for e in ends if e[1] == rates[0][1][0][1]]
        return reading(same, rates[0][0].per, stated, sure=True)
    if text_rates:  # it can be for being on call, or for a gym
        by_rate, ends = text_rates[0]
        return reading(ends, by_rate.per, by_rate.words, sure=False)
    if re.search(r"\d", stated):
        return Reading(words=stated)
    # What is left is too little or too much for a year's pay, so it is often a budget to learn, or for a gym.
    unread = (f.words for f in in_text if f.about_pay and not f.aside and f.ends[0][1] == currency)
    return Reading(words=next(unread, ""))
