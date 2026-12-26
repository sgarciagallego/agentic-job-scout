"""Stage 4, pay: the advertised pay, or an estimate with what it's based on.

In order:
1. pay stated in the listing (including Greenhouse and Ashby pay fields);
2. the same company's other adverts that state pay, from this run's listings;
3. where published salary data covers your country and currency (data/market-pay.toml: so far the UK,
   from ITJobsWatch): the market rate for the kind of role, by its title and seniority. This is a
   market figure, not the company's, and says so.

Figures are in the pay currency from config.toml (see data/places.toml).

Levels.fyi is not used: its terms (27 Nov 2026) ban automated access.
ITJobsWatch data is CC BY-NC-SA; this is personal, non-commercial use, credited in
each estimate. Pages are fetched at most once every 30 days.
"""

from __future__ import annotations

import html
import logging
import re
import time
import urllib.parse as up
from typing import Any

from . import figures, files, places, settings
from .gate import Rules, advert_pay, in_your_country
from .listings import Job
from .saved_files import StateBusyError, load_state, update_state
from .settings import matcher
from .settings_file import Config
from .web import get

# data/market-pay.toml: where the salary source applies, and which of its pages fits a title.
_MARKET = files.reference("market-pay")
SENIOR = re.compile(r"\b(senior|sr\.?|lead|staff|principal)\b", re.I)


def round5k(n: float) -> int:
    """Round to the nearest 5,000, so estimates don't look more precise than they are."""
    return round(n / 5000) * 5000


def itjobswatch(title: str) -> dict[str, Any] | None:
    """UK permanent salary percentiles for a job title, cached for 30 days."""
    cache: dict[str, dict[str, Any]] = load_state("market_pay.json", {})
    hit = cache.get(title)
    if hit and time.time() - hit["fetched"] < 30 * 86400:
        return hit
    page = get(f"https://www.itjobswatch.co.uk/jobs/uk/{up.quote(title)}.do", timeout=20)
    if not page:
        return hit  # the site didn't answer: keep what was known, and ask again next time
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))

    def first(label: str) -> int | None:
        m = re.search(label + r"\s+£([\d,]+)", text)
        return int(m.group(1).replace(",", "")) if m else None

    n = re.search(r"Number of salaries quoted\s+([\d,]+)", text)
    period = re.search(r"(6 months to \d+ \w+ \d{4})", text)
    data = {
        "p25": first(r"25 th Percentile"),
        "median": first(r"Median annual salary \(50 th Percentile\)"),
        "p75": first(r"75 th Percentile"),
        "n": int(n.group(1).replace(",", "")) if n else None,
        "period": period.group(1) if period else "",
        "fetched": time.time(),
        "title": title,
    }
    # A page with no figures is remembered too, so a title the source doesn't cover isn't asked for every run.
    # Merged into the file as it is now, under the state lock, which the fetch above never holds.
    try:
        update_state("market_pay.json", lambda now: now | {title: data}, {})
    except StateBusyError as e:  # only a cache: use the figures now, and fetch them again next time
        logging.getLogger(__name__).warning("salary figures were not cached: %s", e)
    return data


def market(job_title: str) -> dict[str, Any] | None:
    """Published figures for the page that fits this title, or None when none fits or it has too few salaries.

    The senior page is tried first for a senior title, then the page for the role at any level.
    """
    for entry in _MARKET["pages"]:
        if not matcher(entry["titles"]).search(job_title):
            continue
        names = [entry["page"]]
        if SENIOR.search(job_title):
            names.insert(0, f"senior {entry['page']}")
        for name in names:
            found = itjobswatch(name)
            if found and found.get("median") and (found.get("n") or 0) >= _MARKET["min_salaries"]:
                return found
        return None  # the first entry that fits decides: a broader page would be a different job
    return None


def dollar_note(job: Job, rules: Rules) -> str:
    """What to say of a "$" that names no dollar, read as advert_pay reads it. Nothing when yours is no dollar."""
    if rules.currency not in places.OTHER_DOLLARS or not figures.unnamed_dollar(job):
        return ""
    if in_your_country(job["loc"], rules):
        home = places.country(rules.cfg)["name"]
        return f'The advert gives only "$", read as {rules.currency} because the role is in {home}.'
    return 'The advert gives only "$", read as US dollars.' if "$" in job["pay"] else ""


NOT_GIVEN = "Not given"  # as layout.py has it for every fact
MARKET_SOURCE = "https://www.itjobswatch.co.uk"
# The fixed values of a note's pay_basis property.
ADVERTISED, COMPANY, MARKET, UNKNOWN = (
    "Advertised",
    "Company's other adverts",
    "Market rate",
    "Unknown",
)


def in_words(low: int | None, high: int | None, code: str) -> str:
    """A range for a year as a sentence has it: "£60,000 to £75,000 a year", "Up to £75,000 a year" or "From" one."""
    if not high:
        return f"From {places.money(low, code)} a year"
    start = f"{places.money(low, code)} to" if low else "Up to"
    return f"{start} {places.money(high, code)} a year"


def stated(said: figures.Reading, advertised: str, code: str) -> str:
    """The pay that an advert states, for the note: for a year where it can be, with its own words when they differ."""
    if said.per in ("day", "hour"):
        if not said.high:
            return advertised
        most = places.money(said.high * figures.IN_A_YEAR[said.per], code)
        how = "260 days" if said.per == "day" else "40 hours in each of 52 weeks"
        converted = f", converted to {code}" if said.converted else ""
        return f"{advertised}. That is at most {most} a year, for {how}{converted}"
    low, high = said.yearly
    amount = in_words(low, high, code)
    if said.converted:
        return f"{amount}, converted to {code}. The advert says {advertised}"
    return f"{amount}, for 12 months. The advert says {advertised}" if said.per == "month" else amount


def market_rate(title: str, low: int, high: int) -> str:
    """What others pay, for the table in Index, with the credit that the figures' licence asks for.

    Rounded figures say so, as market_basis() gives the exact ones a few lines below.
    """
    about = "" if (round5k(low), round5k(high)) == (low, high) else "about "
    return (
        f"The middle half of UK adverts for {'an' if title[0] in 'aeiou' else 'a'} {title} pay "
        f"{about}£{round5k(low):,} to £{round5k(high):,} ([ITJobsWatch]({MARKET_SOURCE}), CC BY-NC-SA)"
    )


def market_basis(low: int, high: int, median: int, adverts: int, period: str) -> str:
    """The exact figures that market_rate() rounds, and what they are from, for the fold below the table."""
    when = f" in the {period}" if period else ""
    return (
        f"The middle half is £{low:,} to £{high:,} and the median £{median:,}, "
        f"from {adverts:,} permanent adverts{when}. The rate is the market's, not this company's"
    )


def pay(job: Job, all_jobs: list[Job], cfg: Config | None = None) -> dict[str, Any]:
    """Pay for an included role, in the note's standard form.

    Returns pay_min and pay_max (a year, in the pay currency, or None), pay_basis (one of the values
    above), pay_advertised (the advert's own wording, or ""), detail (the pay in words, or that it is not given and
    what others say, for the table in Index) and, with a figure of the company's own, check
    (a currency that was assumed, for you to confirm, or ""). A market rate has more: the figures it is from.
    """
    rules = Rules(settings.with_defaults({"job_titles": []} | (cfg or {})))
    home = places.country(rules.cfg)
    code = home["currency"]
    advertised = job["pay"].strip()
    said = advert_pay(job, rules)
    low, high = said.yearly
    if said.low or said.high:
        advertised = advertised or (said.words if said.per != "year" or not said.high else "")
        return {
            "pay_min": low,
            "pay_max": high,
            "pay_basis": ADVERTISED,
            "pay_advertised": advertised,
            "detail": stated(said, advertised, code),
            "check": dollar_note(job, rules),
        }
    advertised = advertised or said.words
    # "Not given" would be wrong of an advert that states pay in a way that cannot be read
    ungiven = (
        f'The advert says "{said.words}", which rolecrawl could not read as a year\'s pay' if said.words else NOT_GIVEN
    )
    same: list[tuple[str, str, tuple[int | None, int | None]]] = []
    doubts: list[str] = []
    for j in all_jobs:
        if j["co"] != job["co"] or j["url"] == job["url"] or len(same) == 3:
            continue
        r = advert_pay(j, rules).yearly
        if r[0] or r[1]:
            words = f"up to {places.money(r[1], code)}" if r[1] else f"from {places.money(r[0] or 0, code)}"
            same.append((j["title"], j["pay"] or words, r))
            doubts.append(dollar_note(j, rules).replace("The advert gives", "Another advert of theirs gives"))
    if same:
        lows = [r[0] or r[1] or 0 for _, _, r in same]
        highs = [r[1] or 0 for _, _, r in same]
        starts = [r[0] or 0 for _, _, r in same if not r[1]]  # those that only say where their pay starts
        detail = f"{ungiven}. The same company's other adverts: {'; '.join(f'{t}: {p}' for t, p, _ in same)}"
        return {
            "pay_min": min(lows),
            "pay_max": None if max(starts, default=0) >= max(highs) else max(highs),
            "pay_basis": COMPANY,
            "pay_advertised": advertised,
            "detail": detail,
            "check": " ".join(filter(None, dict.fromkeys(doubts))),
        }
    covered = home["code"] == _MARKET["country"] and code == _MARKET["currency"]
    m = market(job["title"]) if covered else None
    if m and m.get("median"):
        return {
            "pay_min": round5k(m["p25"]),
            "pay_max": round5k(m["p75"]),
            "pay_basis": MARKET,
            "pay_advertised": advertised,
            "detail": f"{ungiven}. {market_rate(m['title'], m['p25'], m['p75'])}",
            "more": market_basis(m["p25"], m["p75"], m["median"], m["n"], m["period"]),
        }
    return {
        "pay_min": None,
        "pay_max": None,
        "pay_basis": UNKNOWN,
        "pay_advertised": advertised,
        "detail": ungiven,
    }
