"""Stage 4, pay: the advertised pay, or an estimate with what it's based on.

In order:
1. pay stated in the listing (including Greenhouse and Ashby pay fields);
2. the same company's other adverts that state pay, from this run's listings;
3. the UK market rate for the job title from ITJobsWatch (permanent adverts, last
   6 months), matched on seniority and React vs general frontend. This is a market
   figure, not the company's, and says so.

Levels.fyi is not used: its terms (27 Nov 2026) ban automated access.
ITJobsWatch data is CC BY-NC-SA; this is personal, non-commercial use, credited in
each estimate. Pages are fetched at most once every 30 days.
"""

from __future__ import annotations

import html
import re
import time
import urllib.parse as up

from common import Job, get, load_state, save_state
from gate import gbp_range

PAGES = {
    ("senior", "react"): "senior react developer",
    ("mid", "react"): "react developer",
    ("senior", "frontend"): "senior front-end developer",
    ("mid", "frontend"): "front-end developer",
}


def round5k(n: float) -> int:
    """Round to the nearest £5,000, so estimates don't look more precise than they are."""
    return round(n / 5000) * 5000


def itjobswatch(title: str) -> dict | None:
    """UK permanent salary percentiles for a job title, cached for 30 days."""
    cache = load_state("market_pay.json", {})
    hit = cache.get(title)
    if hit and time.time() - hit["fetched"] < 30 * 86400:
        return hit
    page = get(f"https://www.itjobswatch.co.uk/jobs/uk/{up.quote(title)}.do", timeout=20)
    if not page:
        return hit
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))

    def first(label):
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
    if not data["median"]:
        return hit
    cache[title] = data
    save_state("market_pay.json", cache)
    return data


def market(job_title: str, text: str) -> dict | None:
    """ITJobsWatch figures for the closest page: senior or not, React or general frontend."""
    level = "senior" if re.search(r"\b(senior|sr\.?|lead|staff)\b", job_title, re.I) else "mid"
    stack = "react" if re.search(r"react|next\.?js", job_title + " " + text[:3000], re.I) else "frontend"
    return itjobswatch(PAGES[(level, stack)])


# The fixed values of a note's pay_basis property.
ADVERTISED, COMPANY, REPORTED, MARKET, UNKNOWN = (
    "Advertised",
    "Company's other adverts",
    "Reported salaries",
    "Market rate",
    "Unknown",
)


def pay(job: Job, all_jobs: list[Job], rates: dict[str, float] | None = None) -> dict:
    """Pay for an included role, in the note's standard form.

    Returns pay_min and pay_max (pounds a year, or None), pay_basis (one of the values
    above), pay_advertised (the advert's own wording, or "") and detail (a sentence on
    where the figures came from, for the note's body).
    """
    advertised = job["pay"].strip()
    low, high = gbp_range(job, rates)
    if high:
        converted = advertised and "£" not in advertised and "GBP" not in advertised
        detail = f"Stated in the advert ({advertised}), converted to pounds." if converted else "Stated in the advert."
        return dict(pay_min=low, pay_max=high, pay_basis=ADVERTISED, pay_advertised=advertised, detail=detail)
    same = [
        (j["title"], j["pay"] or f"up to £{r[1]:,}", r)
        for j in all_jobs
        if j["co"] == job["co"] and j["url"] != job["url"] and (r := gbp_range(j, rates))[1]
    ][:3]
    if same:
        lows = [r[0] or r[1] or 0 for _, _, r in same]
        detail = "The same company's other adverts: " + "; ".join(f"{t}: {p}" for t, p, _ in same) + "."
        return dict(
            pay_min=min(lows),
            pay_max=max(r[1] or 0 for _, _, r in same),
            pay_basis=COMPANY,
            pay_advertised=advertised,
            detail=detail,
        )
    m = market(job["title"], job["text"])
    if m and m.get("median"):
        detail = (
            f"UK market rate, not this company's: ITJobsWatch '{m['title']}', permanent adverts, {m['period']}: "
            f"median £{m['median']:,}, middle half £{m['p25']:,} to £{m['p75']:,}, {m['n']} salaries quoted. "
            f"Data CC BY-NC-SA, itjobswatch.co.uk."
        )
        return dict(
            pay_min=round5k(m["p25"]),
            pay_max=round5k(m["p75"]),
            pay_basis=MARKET,
            pay_advertised=advertised,
            detail=detail,
        )
    return dict(
        pay_min=None,
        pay_max=None,
        pay_basis=UNKNOWN,
        pay_advertised=advertised,
        detail="No pay data found: ask on the first call.",
    )
