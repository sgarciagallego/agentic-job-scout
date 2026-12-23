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

from . import places
from .common import Config, Job, key
from .settings import NEVER, each_regex, kinds_named, matcher, plain, words_regex

# Full-time in plain() words. "Full or part time" is both.
FULL_TIME = re.compile(r"\bfull(?: ?time| (?:or |and |\| )?part ?time)\b")
# Other words that a job board's field has for permanent. Outside it, "unlimited" is mostly about holiday.
ALSO_PERMANENT = re.compile(r"\b(?:perm|unlimited|indefinite|open ended)\b")
# The one way an advert's text names this job's terms for sure: a kind just before a word for the job, or its IR35
# status. "Our interns", "a smart contract", pay by the day and pay by the hour are left for Claude to judge.
TERMS = re.compile(
    r"(?<!smart )\b(?:(?P<kind>permanent|contract|freelance|fixed[- ]term|part[- ]time) "
    r"(?:role|position|contract|basis|engagement)|(?:inside|outside) ir35)\b",
    re.I,
)
# "This is not a freelance, or contract role": the few words before a match, across commas.
REFUSED = re.compile(r"(?:\b(?:not|no|never|without)|n['\u2019]t)\b[^.;:!?\n]{0,60}$", re.I)
# Working hours on a US clock: a doubt for anyone outside the US, never a reason to drop.
US_HOURS = re.compile(r"\b(est|pst|cst) (hours|time ?zone)", re.I)
# Signs in an advert that the employer hires in the US, whatever the location field says.
US_BENEFITS = re.compile(r"401\s?\(?k\)?", re.I)
# Where one sentence ends and the next begins. A capital before the full stop ("U.S. or the UK") isn't an end.
SENTENCE_END = re.compile(r"\n|(?<=[a-z0-9)][.!?])\s+(?=[A-Z])")
# Boards often tag a role "Hybrid" while the advert says it's remote; plain wording like this wins.
REMOTE_IN_TEXT = re.compile(
    r"(this|the) (role|position|job) is (fully )?remote|fully remote|remote[- ]first|100% remote",
    re.I,
)
REMOTE_ANYWHERE = re.compile(r"remote|anywhere|worldwide|work from home|distributed", re.I)
HYBRID = re.compile(r"\bhybrid\b|on-?site", re.I)
ONSITE = re.compile(r"on-?site|in[- ]office|office[- ]based|in[- ]person", re.I)
NUMBER = r"([1-5]|one|two|three|four|five)"
# "3 days a week in the office", "in the office two days per week", "2 days a week on-site"
OFFICE_DAYS = re.compile(
    rf"\b{NUMBER}(?:\s*(?:-|to)\s*[1-5])?\s*days?\s*(?:a|per|each|/)\s*week\s*(?:in|at|on|from)[- ](?:[\w'-]+ ){{0,3}}?"
    r"(?:office|studio|site|hq|headquarters)|"
    rf"\b(?:in|at) (?:[\w'-]+ ){{0,3}}?(?:office|studio|hq)\s*{NUMBER}(?:\s*(?:-|to)\s*[1-5])?\s*days?\s*(?:a|per|each|/)\s*week",
    re.I,
)
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
REMOTE_ONLY_BOARDS = {"himalayas", "jobicy", "remotive", "wwr"}
# Words in a location that aren't places, so "Remote (Remote)" or "Remote job (None)" name no country.
NOT_A_PLACE = re.compile(
    r"\b(remote|hybrid|on-?site|onsite|fully|full|time|or|and|first|friendly|only|job|none|home|based|"
    r"work from home|wfh|distributed|timezone|office|with)\b|[^\w]+",
    re.I,
)
ANY_PLACE = re.compile(r"any ?where|any location|global|international", re.I)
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


def pay_range(job: Job, currency: str = "GBP", usd: dict[str, float] | None = None) -> tuple[int | None, int | None]:
    """The stated pay range in `currency` as (low, high), or (None, None) if the listing gives none.

    Amounts in your own currency are read from the pay field and the start of the advert.
    Other currencies are read from the pay field alone (adverts often quote US pay in the
    text) and converted at the rough rates in `usd` (see places.rates). A plain "$" is US
    dollars unless the pay field names another dollar. A single figure ("up to £75,000")
    gives no low end.
    """
    usd = usd or places.rates({})
    field = coded_dollars(job["pay"])
    own = amounts(field + " " + job["text"][:6000], currency, usd)
    if own:
        return _low_high([round(n) for n in own])
    for code in places.CURRENCIES:
        if code != currency and (found := amounts(field, code, usd)):
            return _low_high([round(places.convert(n, code, currency, usd)) for n in found])
    return None, None


def coded_dollars(field: str) -> str:
    """A pay field with its plain "$" read as the one dollar it names: "$80,000 - $100,000 CAD" is all Canadian."""
    named = [code for code in ("USD", *places.OTHER_DOLLARS) if re.search(rf"(?<![A-Za-z]){code}(?![A-Za-z])", field)]
    return as_dollars(field, named[0]) if len(named) == 1 and named != ["USD"] else field


def as_dollars(s: str, code: str) -> str:
    """The text with each plain "$" written as this currency's own symbol, such as "CA$"."""
    return re.sub(rf"(?<![A-Za-z])(?:{code}\s?)?\$", lambda _: places.CURRENCIES[code]["symbol"], s)


def amounts(s: str, code: str, usd: dict[str, float]) -> list[float]:
    """Yearly-looking amounts written in one currency: "£55,000", "$90K", "70000 EUR", "48000-70000 USD"."""
    # "55.000" and "55 000" are thousands where they're written that way (most of Europe); "55,000",
    # "15,00,000" and "90.5k" as in English. A dot or space only counts when exactly three digits follow it.
    num = r"(\d{1,3}(?:\.\d{3})+(?![\d,])|\d{1,3}(?: \d{3})+(?!\d)|\d[\d,]*(?:\.\d+)?)\s?(k\b)?"
    sym = places.SYMBOL_PATTERNS[code]
    found = []
    for pattern in (rf"(?:{sym})\s?{num}", rf"{num}\s*{code}\b", rf"{num}\s*-\s*\d[\d,]*\s*{code}\b"):
        for m in re.finditer(pattern, s, re.I):
            found.append(number(m.group(1)) * (1000 if m.group(2) else 1))
    # A year's pay: roughly 15,000 to 750,000 US dollars, so hourly rates and headcounts aren't read as salaries.
    return sorted({n for n in found if 15000 <= n * usd[code] <= 750000})


def number(s: str) -> float:
    """A number as written in an advert: "55,000", "55.000", "55 000" and "90.5" all read as intended."""
    if re.fullmatch(r"\d{1,3}(?:[. ]\d{3})+", s):
        return float(re.sub(r"[. ]", "", s))
    return float(s.replace(",", ""))


def _low_high(nums: list[int]) -> tuple[int | None, int | None]:
    if not nums:
        return None, None
    return (min(nums) if min(nums) < max(nums) else None), max(nums)


def pay_max(job: Job, currency: str = "GBP", usd: dict[str, float] | None = None) -> int | None:
    """The top of the stated pay range in `currency`, if the listing gives one (see pay_range)."""
    return pay_range(job, currency, usd)[1]


def age_days(job: Job) -> int | None:
    """Days since the listing was posted, or None if the source doesn't say."""
    try:
        return (date.today() - date.fromisoformat(job["date"][:10])).days
    except (ValueError, TypeError):
        return None


@dataclass
class Rules:
    """The gate's rules from config.toml, compiled once per run."""

    cfg: Config

    def __post_init__(self) -> None:
        c = self.cfg
        self.title_include = matcher(c["job_titles"])
        self.title_exclude = matcher(c["title_exclude"])
        # A title that plainly names your speciality only gets the narrow exclusions, so "Frontend
        # Platform Engineer, Design Systems" isn't dropped for "platform".
        self.core_title = matcher(c["core_titles"])
        self.core_title_exclude = matcher(c["core_title_exclude"])
        home = places.country(c)
        self.currency, self.usd, self.floor = home["currency"], places.rates(c), places.floor(c)
        self.us_based = home["code"] == "US"
        self.work_setup = set(c["work_setup"])
        self.employment = set(c["employment_types"])
        self.commutable = matcher(c["commutable"]) if c["commutable"] else NEVER
        self.office_days_max = c["office_days_max"]
        ok = c.get("locations_ok") or places.locations_ok(home)
        # A list of your own says exactly what counts, so nothing is read more loosely around it. The built-in
        # one cannot name every town.
        self.own_places = bool(c.get("locations_ok"))
        built_in = places.locations_blocked(home)
        blocked = c.get("locations_blocked") or (built_in if self.own_places else places.not_yours(home, built_in))
        self.location_ok = places.place_pattern(ok)
        self.location_blocked = places.place_pattern(blocked)
        self.reachable = places.reachable(home, states=not self.own_places)
        self.elsewhere = places.place_pattern(places.elsewhere(home))
        self.near = matcher([p for p in (c["home"], *c["commutable"]) if p.strip()])
        self.home = places.place_pattern(home["places"])
        # Places an advert can limit a role to that leave you out: everywhere blocked, and the EU from outside it.
        self.restricted = restriction_pattern([*blocked, *([] if home["eu"] else places.EU_TERMS)])
        in_country = "|".join(map(re.escape, home["places"]))
        self.remote_here = re.compile(
            rf"remote,? but (candidates|applicants) must be based in (the )?({in_country})|"
            rf"remote (within|in|from) (the )?({in_country})",
            re.I,
        )
        # Case-sensitive, so "go deep" isn't read as Go and "rails" isn't read as Rails.
        off = [t for t in c["off_stack_must_haves"] if t.strip()]
        self.off_stack = re.compile(r"(?<![\w.])(" + "|".join(map(re.escape, off)) + r")(?![\w#])") if off else NEVER
        self.must_mention = words_regex(c["advert_must_mention"])
        self.boosts = each_regex(c["boost_keywords"])


def remote_elsewhere(loc: str, r: Rules) -> bool:
    """Whether a location is remote only within somewhere else, like "France (remote)".

    "Remote" counts as an accepted location, so without this, any country's remote role
    passes. A location passes if it also names an accepted place (your country, its region,
    worldwide and so on) or says anywhere. Otherwise it is dropped only if it names a place
    known to be elsewhere: an unknown one goes on with a doubt (see where_doubt). With
    `locations_ok` set, any place outside that list is elsewhere.
    """
    if {m.group(0).lower() for m in r.location_ok.finditer(loc)} - {"remote"} or ANY_PLACE.search(loc):
        return False
    if r.own_places:
        return names_a_place(loc)
    return bool(r.elsewhere.search(loc)) and not r.reachable.search(loc)


def names_a_place(loc: str) -> bool:
    """Whether a location holds any word that could be a place, known or not: "Remote (Remote)" does not."""
    return bool(NOT_A_PLACE.sub(" ", loc).strip())


def restriction_pattern(names: list[str]) -> re.Pattern[str]:
    """Wording that limits a role to one of these places: residence, right to work, citizenship or "Remote (X)".

    Each phrase ties the place to a requirement, so a company that is merely based there, or
    "join us", doesn't match.
    """
    p = "|".join(map(re.escape, names))
    place = rf"(?:the )?(?:continental )?(?:{p})(?!\w)"
    return re.compile(
        rf"must (?:be|reside|live|be based|be located|be resident|currently reside)(?: and work)? (?:in|within) {place}|"
        rf"(?:authori[sz]ed|authori[sz]ation|eligible|eligibility|right|able|permitted|permission) to "
        rf"(?:live and )?work in {place}|"
        rf"(?:based|located|residing|resident) in {place} only|"
        rf"only (?:open|available) to (?:candidates|applicants|people|those) (?:based |located |residing |living )?in {place}|"
        rf"(?<!\w)(?:{p})[- ]based (?:candidates |applicants )?only|"
        rf"remote \((?:{p})(?: only)?\)|remote,? (?:{p}) only|"
        rf"(?<!\w)(?:{p}) (?:citizens?|residents?|citizenship|work authori[sz]ation)(?:[ /]\w+)? (?:only|required)|"
        rf"if you(?: are|'re) (?:located|based|resident) in {place}|"
        rf"anywhere in {place}",
        re.I,
    )


def restricted_elsewhere(text: str, r: Rules) -> bool:
    """Whether the advert limits the role to somewhere that leaves you out.

    A sentence that also names a place you can work from ("based in the US or the UK") is
    passed over: the advert is listing where it hires, and you're on the list.
    """
    for sentence in SENTENCE_END.split(text):
        for m in r.restricted.finditer(sentence):
            rest = sentence[: m.start()] + " " + sentence[m.end() :]
            if not r.reachable.search(rest):
                return True
    return False


def where_doubt(j: Job, r: Rules) -> str:
    """Why it's unsure the role is open to you though no rule drops it, or '' when the location names a place for you.

    A location of plain "Remote" passes the gate, and so does one with an unknown place, because
    missing information is never a reason to drop. This carries the doubt forward for the review
    and the tracker.
    """
    loc = j["loc"]
    if r.reachable.search(loc):
        return ""
    signs = []
    known = r.own_places or r.near.search(loc) or ANY_PLACE.search(loc)
    if not known and names_a_place(loc):
        signs.append("rolecrawl cannot tell which country the location is in")
    based = j.get("based", "")
    if based and not r.home.search(based):
        signs.append(f"the job board gives the employer's place as {based}")
    if not r.us_based and US_BENEFITS.search(j["text"]):
        signs.append("the benefits include a 401(k), a US pension")
    if not r.us_based and US_HOURS.search(j["text"]):
        signs.append("the advert asks for working hours on a US clock")
    return "; ".join(signs)


def remote_reason(j: Job, r: Rules) -> str | None:
    """Why a role doesn't pass as remote from where you live, or None if it does."""
    loc, text = j["loc"], j["text"]
    if not r.location_ok.search(loc) or (r.location_blocked.search(loc) and not r.reachable.search(loc)):
        return "location"
    if remote_elsewhere(loc, r):
        return "remote elsewhere"
    if (
        HYBRID.search(loc)
        and "remote" not in loc.lower()
        and not (REMOTE_IN_TEXT.search(text) or r.remote_here.search(text))
    ):
        return "not remote"
    if j["src"] not in REMOTE_ONLY_BOARDS and not REMOTE_ANYWHERE.search(loc + " " + text):
        return "not remote"
    return None


def in_reach(loc: str, r: Rules) -> bool:
    """Whether an office or hybrid role is in a place you could get to, and a way you'd work.

    A location that says neither hybrid nor on-site passes if you'd take either; the review reads
    the advert for the details.
    """
    if not ({"hybrid", "on-site"} & r.work_setup) or not r.commutable.search(loc):
        return False
    if re.search(r"\bhybrid\b", loc, re.I):
        return "hybrid" in r.work_setup
    if ONSITE.search(loc):
        return "on-site" in r.work_setup
    return True


def office_days(text: str) -> int | None:
    """The office days a week an advert asks for, the lower end of a range, or None if it doesn't say."""
    m = OFFICE_DAYS.search(text)
    if not m:
        return None
    n = m.group(1) or m.group(2)
    return int(n) if n.isdigit() else WORDS[n.lower()]


def location_reason(j: Job, r: Rules) -> str | None:
    """Why the listing's location rules it out, or None if it passes them.

    A place within reach needs few enough office days; anywhere else must pass as remote,
    if you'd work remotely at all.
    """
    if in_reach(j["loc"], r):
        days = office_days(j["text"])
        if days and days > r.office_days_max and "on-site" not in r.work_setup:
            return "too many office days"
        return None
    if "remote" not in r.work_setup:
        return "not in reach"
    return remote_reason(j, r)


def other_employment(j: Job, accepted: set[str]) -> bool:
    """Whether the advert surely names a kind of employment, and none you accept (employment_types).

    The board's field comes first. The text is read when the field names no kind of contract, or lists full-time as a
    choice of its own ("Full-time, Contract"), which is often a permanent job. Anything less sure passes, and Claude
    reads it next. The title is left to Claude too: "Contract Automation" can be what the job is about.
    """
    field, text = ALSO_PERMANENT.sub("permanent", plain(j["employment"])), j["text"]
    named = kinds_named(field)
    if "part-time" in named and "part-time" not in accepted and not FULL_TIME.search(field):
        return True
    kinds = named - {"part-time"}
    if kinds & accepted:
        return False
    a_choice = any(FULL_TIME.search(part) and not kinds_named(part) for part in re.split(r" \| | or ", field))
    if "permanent" in kinds or (kinds and not a_choice):
        return True
    if "permanent" in accepted and "permanent" in text.lower():
        return False
    said = (
        m["kind"] or "contract" for m in TERMS.finditer(text) if not REFUSED.search(text, m.start() - 70, m.start())
    )
    named = {kind for words in said for kind in kinds_named(plain(words))}
    if "part-time" in named and FULL_TIME.search(f"{field} | {plain(text)}"):
        named.remove("part-time")
    return bool(named and not named & accepted)


def requirements(j: Job, r: Rules) -> None:
    """Set off_stack and years on the listing, from the advert's requirement lines, whatever rule it breaks.

    Only lines that read as requirements count: before any nice-to-have heading, and not softened.
    The off-stack rule, the ranking and the role's notes all read them.
    """
    required = "\n".join(line for line in NICE_HEADING.split(j["text"])[0].splitlines() if not SOFT.search(line))
    j["off_stack"] = sorted({m.group(0) for m in r.off_stack.finditer(required)}, key=str.lower)
    years = [int(m.group(1)) for m in YEARS.finditer(required) if int(m.group(1)) < 20]
    j["years"] = max(years) if years else None


def drop_reason(j: Job, r: Rules, check_location: bool = True) -> str | None:
    """The first hard rule the listing breaks, or None if it passes.

    Sets off_stack and years on the listing (see requirements) once every earlier rule has
    passed, because the off-stack rule and the ranking both need them. With check_location
    False, the rules that read the location field are skipped: within reach, office days, not
    in reach and the remote rules. An advert that gives no location is gated that way, because
    missing information is never a reason to drop.
    """
    title, text = j["title"], j["text"]
    exclude = r.core_title_exclude if r.core_title.search(title) else r.title_exclude
    if not r.title_include.search(title) or exclude.search(title):
        return "title"
    if check_location and (drop := location_reason(j, r)):
        return drop
    if other_employment(j, r.employment):
        return "employment type"
    if restricted_elsewhere(text, r):
        return "restricted elsewhere"
    if r.must_mention and len(text) > MIN_TEXT_FOR_STACK_CHECK and not r.must_mention.search(text):
        return "missing a must-mention word"
    top = pay_max(j, r.currency, r.usd)
    if top and top < r.floor:
        return "pay under floor"
    requirements(j, r)
    if len(j["off_stack"]) > r.cfg["max_off_stack_terms"]:
        return "off-stack must-haves"
    return None


def score(j: Job, r: Rules) -> None:
    """Rank a passing listing: more boost keywords first, off-stack terms and stale adverts last."""
    j["age"] = age_days(j)
    words = j["title"] + " " + j["text"]
    j["strengths"] = [p.pattern[:40] for p in r.boosts if p.search(words)]
    j["score"] = len(j["strengths"]) * 2 - len(j["off_stack"]) * 3
    if j["age"] is not None and j["age"] > r.cfg["max_age_days"]:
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
        score(j, rules)
        j["where_doubt"] = where_doubt(j, rules)
        passed.append(j)
    # Best fit first; among equals, the newest (early applicants are seen first).
    passed.sort(key=lambda j: (-j["score"], j["age"] if j["age"] is not None else 99))
    return passed, dropped
