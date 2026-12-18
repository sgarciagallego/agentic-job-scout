"""Stage 2, gate: drop listings that break a hard rule, then rank the rest for review.

No AI here, so this stage is cheap and repeatable. It only drops a listing when a rule is
clear from the title, location or advert text. Judging must-haves against the evidence is
stage 3's job. Missing information is never a reason to drop.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from common import Config, Job, key

STRENGTHS = {
    "next": r"next\.?js",
    "cms": r"headless|storyblok|prismic|contentful|datocms|\bcms\b",
    "a11y": r"accessib|wcag",
    "ds": r"design system|design tokens|component librar",
    "sb": r"storybook",
    "seo": r"\bseo\b|core web vitals|lighthouse|structured data|redirects",
    "ts": r"typescript",
    "tw": r"tailwind",
    "web": r"marketing (web)?site|website|landing page",
}
CONTRACT = re.compile(
    r"(contract|freelance) (role|position|basis|engagement)|\b(fixed[- ]term|day rate|ir35|part[- ]time|hourly rate|per hour|/hr)\b",
    re.I,
)
US_ONLY = re.compile(
    r"must (be|reside|live) (in|within) (the )?(us|united states)|us[- ]based only|located in the (us|united states)|"
    r"(est|pst|cst) (hours|time ?zone)",
    re.I,
)
# Boards often tag a role "Hybrid" while the advert says it's remote (Bjak); plain wording like this wins.
REMOTE_IN_TEXT = re.compile(
    r"(this|the) (role|position|job) is (fully )?remote|fully remote|remote[- ]first|100% remote|"
    r"remote,? but (candidates|applicants) must be based in (the )?uk|remote (within|in|from) (the )?uk",
    re.I,
)
REMOTE_ANYWHERE = re.compile(r"remote|anywhere|worldwide|work from home|distributed", re.I)
HYBRID = re.compile(r"\bhybrid\b|on-?site", re.I)
REMOTE_ONLY_BOARDS = {"himalayas", "jobicy", "remotive", "wwr"}
# Words in a location that aren't places, so "Remote (Remote)" or "Remote job (None)" name no country.
NOT_A_PLACE = re.compile(
    r"\b(remote|hybrid|on-?site|onsite|fully|full|time|or|and|first|friendly|only|job|none|home|based|"
    r"work from home|wfh|distributed|timezone|office|with)\b|[^\w]+",
    re.I,
)
ANY_PLACE = re.compile(r"any ?where|any location|global|international", re.I)
UK_OR_EUROPE = re.compile(r"\b(uk|united kingdom|london|england|europe|emea|worldwide|anywhere|global)\b", re.I)
# A requirement line softened by one of these isn't a must-have.
SOFT = re.compile(
    r"familiar|exposure|bonus|a plus|nice to|desirable|ideally|willing(ness)? to|interest in|keen to|"
    r"not required|any of",
    re.I,
)
NICE_HEADING = re.compile(
    r"(?i)nice[- ]to[- ]have|bonus points|preferred qualifications|plus if|it would be great|"
    r"extra credit|bonus\b"
)
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d+\s*)?years", re.I)
MIN_TEXT_FOR_STACK_CHECK = 300  # shorter adverts are often truncated feeds: not evidence of anything
STALE_PENALTY = 4


def gbp_range(job: Job, rates: dict[str, float] | None = None) -> tuple[int | None, int | None]:
    """The stated pay range in pounds as (low, high), or (None, None) if the listing gives none.

    Pounds are read from the pay field and the start of the advert. With `rates`, a dollar
    or euro range in the pay field alone is converted (adverts often quote US pay in the text).
    A single figure ("up to £75,000") gives no low end.
    """
    s = job["pay"] + " " + job["text"][:6000]
    nums = [
        int(m.group(1)) * 1000 if not m.group(2) else int(m.group(1) + m.group(2))
        for m in re.finditer(r"£\s?(\d{2,3})(?:,(\d{3})|k)", s, re.I)
    ]
    if m := re.search(r"(\d{4,6})\s*-\s*(\d{4,6})\s*GBP", job["pay"]):
        nums += [int(m.group(1)), int(m.group(2))]
    nums = [n for n in nums if 15000 <= n <= 400000]
    if nums or not rates:
        return _low_high(nums)
    for currency, pattern in (
        ("USD", r"(?:\$\s?(\d[\d,.]*)\s?(k?))|(?:(\d[\d,.]*)\s?(k?)\s*USD)"),
        ("EUR", r"(?:€\s?(\d[\d,.]*)\s?(k?))|(?:(\d[\d,.]*)\s?(k?)\s*EUR)"),
    ):
        vals = []
        for m in re.finditer(pattern, job["pay"], re.I):
            num, thousands = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            n = float(num.replace(",", "")) * (1000 if thousands else 1)
            if 15000 <= n <= 600000:
                vals.append(n)
        # "48000-70000 USD": the low end has no symbol, so the pattern above only finds the top.
        # It's added only when the top was found, so the top figure is exactly as before.
        m = re.search(rf"(\d{{4,6}})\s*-\s*\d{{4,6}}\s*{currency}", job["pay"])
        if vals and m and 15000 <= float(m.group(1)) <= 600000:
            vals.append(float(m.group(1)))
        if vals:
            return _low_high([int(v * rates[currency]) for v in vals])
    return None, None


def _low_high(nums: list[int]) -> tuple[int | None, int | None]:
    if not nums:
        return None, None
    return (min(nums) if min(nums) < max(nums) else None), max(nums)


def gbp_max(job: Job, rates: dict[str, float] | None = None) -> int | None:
    """The top of the stated pay range in pounds, if the listing gives one (see gbp_range)."""
    return gbp_range(job, rates)[1]


def age_days(job: Job) -> int | None:
    """Days since the listing was posted, or None if the source doesn't say."""
    try:
        return (date.today() - date.fromisoformat(job["date"][:10])).days
    except (ValueError, TypeError):
        return None


@dataclass
class Rules:
    """The gate's rules from config.json, compiled once per run."""

    cfg: Config

    def __post_init__(self) -> None:
        c = self.cfg
        self.title_include = re.compile(c["title_include"], re.I)
        self.title_exclude = re.compile(c["title_exclude"], re.I)
        # A title that says frontend or React only gets the narrow exclusions, so "Frontend Platform
        # Engineer, Design Systems" isn't dropped for "platform".
        self.frontend_title = re.compile(c["frontend_title"], re.I)
        self.title_exclude_frontend = re.compile(c["title_exclude_frontend"], re.I)
        self.location_ok = re.compile(r"\b(" + "|".join(map(re.escape, c["locations_ok"])) + r")\b", re.I)
        self.location_blocked = re.compile(r"\b(" + "|".join(map(re.escape, c["locations_blocked"])) + r")\b", re.I)
        # Case-sensitive, so "go deep" isn't read as Go and "rails" isn't read as Rails.
        self.off_stack = re.compile(
            r"(?<![\w.])(" + "|".join(map(re.escape, c["off_stack_must_haves"])) + r")(?![\w#])"
        )
        self.must_mention = re.compile(c["advert_must_mention"], re.I)


def remote_elsewhere(loc: str, r: Rules) -> bool:
    """Whether a location is remote only within somewhere else, like "France (remote)".

    "Remote" counts as an accepted location, so without this, any country's remote role
    passes. A location passes if it also names an accepted place (UK, Europe, EMEA,
    worldwide and so on) or says anywhere, and is dropped if it names any other place.
    """
    if {m.group(0).lower() for m in r.location_ok.finditer(loc)} - {"remote"} or ANY_PLACE.search(loc):
        return False
    return bool(NOT_A_PLACE.sub(" ", loc).strip())


def drop_reason(j: Job, r: Rules) -> str | None:
    """The first hard rule the listing breaks, or None if it passes.

    Sets off_stack and years on the listing along the way, because the off-stack rule and
    the ranking both need them.
    """
    title, loc, text = j["title"], j["loc"], j["text"]
    exclude = r.title_exclude_frontend if r.frontend_title.search(title) else r.title_exclude
    if not r.title_include.search(title) or exclude.search(title):
        return "title"
    if not r.location_ok.search(loc) or (r.location_blocked.search(loc) and not UK_OR_EUROPE.search(loc)):
        return "location"
    if remote_elsewhere(loc, r):
        return "remote elsewhere"
    if HYBRID.search(loc) and "remote" not in loc.lower() and not REMOTE_IN_TEXT.search(text):
        return "not remote"
    if j["src"] not in REMOTE_ONLY_BOARDS and not REMOTE_ANYWHERE.search(loc + " " + text):
        return "not remote"
    if re.search(r"contract|part|temporary|intern", j["employment"], re.I) or (
        CONTRACT.search(text) and "permanent" not in text.lower()
    ):
        return "contract or part-time"
    if US_ONLY.search(text):
        return "US only"
    if len(text) > MIN_TEXT_FOR_STACK_CHECK and not r.must_mention.search(text):
        return "no React or Next.js"
    top = gbp_max(j, r.cfg.get("fx_to_gbp"))
    if top and top < r.cfg["salary_floor_gbp"]:
        return "pay under floor"
    # Only lines that read as requirements: before any nice-to-have heading, and not softened.
    required = "\n".join(line for line in NICE_HEADING.split(text)[0].splitlines() if not SOFT.search(line))
    j["off_stack"] = sorted({m.group(0) for m in r.off_stack.finditer(required)}, key=str.lower)
    if len(j["off_stack"]) > r.cfg.get("max_off_stack_terms", 1):
        return "off-stack must-haves"
    years = [int(m.group(1)) for m in YEARS.finditer(required) if int(m.group(1)) < 20]
    j["years"] = max(years) if years else None
    return None


def score(j: Job, cfg: Config) -> None:
    """Rank a passing listing: more of the strengths first, off-stack terms and stale adverts last."""
    j["age"] = age_days(j)
    j["strengths"] = [name for name, p in STRENGTHS.items() if re.search(p, j["title"] + " " + j["text"], re.I)]
    j["score"] = len(j["strengths"]) * 2 - len(j["off_stack"]) * 3
    if j["age"] is not None and j["age"] > cfg.get("max_age_days", 180):
        j["score"] -= STALE_PENALTY  # open for months: often a ghost or evergreen advert


def gate(
    jobs: list[Job], cfg: Config, seen: set[str], known: set[str], log: list[dict[str, Any]] | None = None
) -> tuple[list[Job], dict[str, int]]:
    """Return the listings that pass, best first, and drop counts by rule.

    `seen` holds reviewed URLs and keys (an edited advert gets through again); `known` holds
    roles already in the tracker. If `log` is a list, every drop except "already seen" is
    appended to it, so each rule can be audited.
    """
    rules = Rules(cfg)
    passed: list[Job] = []
    dropped: dict[str, int] = {}
    dupes: set[str] = set()
    for j in jobs:
        k = key(j)
        already = ((j["url"] in seen or k in seen) and not j.get("edited")) or k in known or j["url"] in known
        if already or k in dupes:
            dropped["already seen"] = dropped.get("already seen", 0) + 1
            continue
        dupes.add(k)
        if why := drop_reason(j, rules):
            dropped[why] = dropped.get(why, 0) + 1
            if log is not None:
                log.append(
                    {
                        "rule": why,
                        "src": j["src"],
                        "co": j["co"],
                        "title": j["title"],
                        "loc": j["loc"][:80],
                        "url": j["url"],
                    }
                )
            continue
        score(j, cfg)
        passed.append(j)
    # Best fit first; among equals, the newest (early applicants are seen first).
    passed.sort(key=lambda j: (-j["score"], j["age"] if j["age"] is not None else 99))
    return passed, dropped
