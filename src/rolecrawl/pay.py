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

from . import files, places
from .common import Config, Job, StateBusyError, get, load_state, update_state
from .gate import amounts, as_dollars, coded_dollars, pay_range
from .settings import matcher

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


# An advert that says which dollar it means, by a code or a symbol such as "US$" or "CA$".
NAMED_DOLLAR = re.compile(rf"\b(?:{'|'.join(['USD', *places.OTHER_DOLLARS])})|(?<![A-Za-z])(?:US|CA|C|AU|A|NZ|S)\$")


def your_dollars(job: Job, home: dict[str, Any]) -> tuple[Job, str]:
    """The listing with a plain "$" read as your own dollar when the role is in your country, and what to say of it.

    For the note alone: the gate never guesses, as a wrong guess could drop an advert. Nothing changes when
    your currency is no dollar or is the US one, or when the advert names a dollar.
    """
    code, field, text = home["currency"], job["pay"], job["text"][:6000]
    stated = field if field.strip() else text
    if code not in places.OTHER_DOLLARS or "$" not in stated or NAMED_DOLLAR.search(f"{field} {text}"):
        return job, ""
    here = places.place_pattern([*home["places"], *places.STATES.get(home["name"], [])]).search(job["loc"])
    if here and not places.place_pattern(places.elsewhere(home)).search(job["loc"]):
        mine = job | ({"pay": as_dollars(field, code)} if field.strip() else {"text": as_dollars(text, code)})
        return mine, f' The advert gives only "$", read as {code} because the role is in {home["name"]}: check it.'
    return job, ' The advert gives only "$", read as US dollars: check it.' if "$" in field else ""


# The fixed values of a note's pay_basis property.
ADVERTISED, COMPANY, REPORTED, MARKET, UNKNOWN = (
    "Advertised",
    "Company's other adverts",
    "Reported salaries",
    "Market rate",
    "Unknown",
)


def pay(job: Job, all_jobs: list[Job], cfg: Config | None = None) -> dict[str, Any]:
    """Pay for an included role, in the note's standard form.

    Returns pay_min and pay_max (a year, in the pay currency, or None), pay_basis (one of the values
    above), pay_advertised (the advert's own wording, or "") and detail (a sentence on
    where the figures came from, for the note's body).
    """
    cfg = cfg or {}
    home = places.country(cfg)
    code, usd = home["currency"], places.rates(cfg)
    advertised = job["pay"].strip()
    read, unsure = your_dollars(job, home)
    low, high = pay_range(read, code, usd)
    if high:
        converted = bool(advertised) and not amounts(coded_dollars(read["pay"]), code, usd)
        detail = f"Stated in the advert ({advertised}), converted to {code}." if converted else "Stated in the advert."
        detail += unsure
        return {
            "pay_min": low,
            "pay_max": high,
            "pay_basis": ADVERTISED,
            "pay_advertised": advertised,
            "detail": detail,
        }
    same: list[tuple[str, str, tuple[int | None, int | None]]] = []
    doubts: list[str] = []
    for j in all_jobs:
        if j["co"] != job["co"] or j["url"] == job["url"] or len(same) == 3:
            continue
        read, unsure = your_dollars(j, home)
        r = pay_range(read, code, usd)
        if r[1]:
            same.append((j["title"], j["pay"] or f"up to {places.money(r[1], code)}", r))
            doubts.append(unsure.replace("The advert gives", "One gives"))
    if same:
        lows = [r[0] or r[1] or 0 for _, _, r in same]
        detail = "The same company's other adverts: " + "; ".join(f"{t}: {p}" for t, p, _ in same) + "."
        detail += "".join(dict.fromkeys(doubts))
        return {
            "pay_min": min(lows),
            "pay_max": max(r[1] or 0 for _, _, r in same),
            "pay_basis": COMPANY,
            "pay_advertised": advertised,
            "detail": detail,
        }
    covered = home["code"] == _MARKET["country"] and code == _MARKET["currency"]
    m = market(job["title"]) if covered else None
    if m and m.get("median"):
        detail = (
            f"UK market rate, not this company's: ITJobsWatch '{m['title']}', permanent adverts, {m['period']}: "
            f"median £{m['median']:,}, middle half £{m['p25']:,} to £{m['p75']:,}, {m['n']} salaries quoted. "
            f"Data CC BY-NC-SA, itjobswatch.co.uk."
        )
        return {
            "pay_min": round5k(m["p25"]),
            "pay_max": round5k(m["p75"]),
            "pay_basis": MARKET,
            "pay_advertised": advertised,
            "detail": detail,
        }
    return {
        "pay_min": None,
        "pay_max": None,
        "pay_basis": UNKNOWN,
        "pay_advertised": advertised,
        "detail": "No pay data found: ask on the first call.",
    }
