"""Stage 2, filter: drop listings that break a hard rule, then rank the rest for review.

No AI here, so this stage is cheap and repeatable. It only drops a listing when a rule is
clear from the title, location or advert text. Judging must-haves against the evidence is
stage 3's job. Missing information is never a reason to drop.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from itertools import islice
from typing import Any

from . import figures, places
from .listings import Job, key
from .settings import NEVER, each_regex, kinds_named, matcher, plain, title_matcher, words_regex
from .settings_file import Config

# Full-time in plain() words. "Full or part time" is both.
FULL_TIME = re.compile(r"\bfull(?: ?time| (?:or |and |\| )?part ?time)\b|\btemps (?:plein|complet)\b")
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
    r"(this|the) (role|position|job) is (fully )?remote|fully remote|remote[- ]first|100\s?% (remote|home-?office)",
    re.I,
)
REMOTE_ANYWHERE = ("remote", "anywhere", "worldwide", "work from home", "distributed")  # in lower case
# The same in a location, where it can say nothing else.
REMOTE_PLACE = re.compile(r"remote|work(?:ing)? from home|\bwfh\b|\bhome-?office\b|t[e\u00e9]l[e\u00e9]travail", re.I)
HYBRID = re.compile(r"\bhybrid\b|on-?site", re.I)
ONSITE = re.compile(r"on-?site|in[- ]office|office[- ]based|in[- ]person", re.I)
EITHER_WAY = re.compile(r"\bhybrid(?: or |\s?/\s?)on-?site\b|\bon-?site(?: or |\s?/\s?)hybrid\b", re.I)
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
    r"work from home|working from home|wfh|home-?office|t[e\u00e9]l[e\u00e9]travail|distributed|timezone|office|with)\b|[^\w]+",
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
# An advert is a stranger's text, so nothing here may take long on any of it. Each list is read a step at a time with
# atomic groups, (?>...) and *+, which never go back for a second way to read the same words: "OR" as a name, say.
A_WORD = r"(?!(?:AND|And|OR|Or) )[A-Z][\w'\u2019-]*+"
A_PLACE = rf"(?>(?:the )?(?-i:(?:(?:[A-Z]\.){{2,}}|{A_WORD})(?: {A_WORD})*+))"
BETWEEN = r"(?>(?:\s*+[,/;|&(]\s*+(?:(?:and|or) )?| (?:and/or|and|or) )(?:(?:in|from) )?)"
NEW_LINE = r"(?>[ \t]*+[,;]?[ \t]*+\n\s*+(?:[-*\u2022\u2013]\s*+)?)"
# "a country where we employ people - the UK, Germany": the words before a list.
COUNTRIES = r"(?:[\w'\u2019]+ ){0,5}?(?:countr(?:y|ies)|locations?)\b[^.;:\n\u2013\u2014(]{0,80}?"
# How far after "you must be based in" a list is read, and how many times in one advert: room for every country in
# Europe, and more often than any real advert says it.
LIST_LENGTH, TIMES_READ = 1000, 100
# After a country's name, these make it an office, a market or a working day there, or leave the country out.
NOT_TO_LIVE_IN = (
    r"(?:[ -](?:based|time)\b|"
    r"[ -](?:(?!(?:and|as|at|by|for|from|in|near|on|or|to|who|with) )[a-z]+ )?"
    r"(?:clients?|customers?|headquarters|hours|hq|hub|market|offices?|teams?|time ?zones?|users?)\b|"
    r"[ ,(]*(?:is |are )?(?:excluded|excepted|not (?:accepted|available|eligible|included|possible)))"
)
LIVING = r"(?:based|located|resident|reside|residing|live|living|work|working)"
# What comes before the places in wording that says who may do the job: where they live, or their right to work.
MAY_APPLY = (
    r"(?:\b(?:must|should|can|could|may|you will|(?:need|needs|have|has|able|required|expected|free|welcome) to)|"
    r"\byou['\u2019]ll) (?:(?:also|already|\w+ly) )?"
    rf"(?:be(?: \w+ly)?(?: {LIVING})?|{LIVING})(?: (?:and|or) {LIVING})?(?: remotely)?(?: from)?(?: anywhere)? (?:in|within|from)|"
    r"\b(?:right|eligible|eligibility|authori[sz]ed|authori[sz]ation|permit|permitted|permission|entitled|visa) to "
    r"(?:(?:live|reside) and |legally )?work(?: and (?:live|reside))?(?: remotely)? (?:in|within|from)|"
    r"\bwork(?:ing)? (?:permit|visa|rights|authori[sz]ation) (?:in|for)|"
    rf"\b(?:open|available|limited|restricted) (?:only )?to (?:candidates|applicants|applications|people|those|anyone) "
    rf"(?:who (?:are |live )?)?(?:currently )?(?:{LIVING} )?(?:in|within|from)|"
    r"\b(?:work|live|living|based)(?: remotely)?(?: from)? anywhere in|"
    rf"\b(?:candidates|applicants) (?:who (?:are )?)?(?:currently )?{LIVING} (?:in|within)|"
    rf"(?<!if )\byou(?: are|['\u2019]re) (?:currently |already )?{LIVING} (?:in|within)"
)
# The same at the start of a line, where the rest of the line has to show that it is not about the company.
STARTS = re.compile(
    rf"(?P<line>^[ \t*\u2022\u2013-]*+(?:based|located|resident|residing|living) (?:in|within)(?=[ :]))|{MAY_APPLY}",
    re.I | re.M,
)
# A no just before such wording, in the same clause: "not open to people in the UK". "We cannot sponsor, so you must
# have the right to work in the UK" and "do not apply unless you live in the UK" say yes.
NOT_OPEN = re.compile(
    r"(?:\b(?:not|no|never|nor|cannot|unable)\b|n['\u2019]t\b)(?!(?: \w+)? have (?!to\b))"
    r"(?:(?!\b(?:unless|without|only|so|and|but|must|should)\b)[^.,;:!?\n]){0,60}$",
    re.I,
)
# Wording that employers put in every advert, about whoever they hire: a check just before it ("we are required to verify
# your right to work in the UK"), or a privacy notice in the rest of the sentence. It does not open this job to anyone.
CHECKED = re.compile(
    r"\b(?:verify|verifies|verifying|verification of|(?:check|checks|checking) (?:your|their|the))\b"
    r"(?:(?!\b(?:must|so|you)\b)[^.,;:!?\n]){0,60}$",
    re.I,
)
PRIVACY = re.compile(r"[^.!?\n]{0,150}?\b(?:privacy|data protection)\b", re.I)
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d+\s*)?years", re.I)
MIN_TEXT_FOR_STACK_CHECK = 300  # shorter adverts are often truncated feeds: not evidence of anything
STALE_PENALTY = 4
# The rules that drop a role for where it is, though the place may only be one the lists lack.
PLACE_RULES = ("location", "not remote", "not in reach")
LISTED_TWICE = "listed twice"  # not a rule: another advert for the same role passed in the same run
LOC_SHOWN = 80  # characters of a location that the discards file keeps


@dataclass(frozen=True)
class Broken:
    """A rule that a listing breaks, through one setting of yours.

    `words` are your own entries that matched, when the setting lists what to leave out. Otherwise they are the
    advert's own words that broke it, or nothing when it broke the rule by leaving something out. `setting` is empty
    when there is none to change: the advert gives no location, or takes nobody who lives where you do.
    """

    rule: str
    setting: str
    words: tuple[str, ...] = ()

    @property
    def closed(self) -> bool:
        """Whether the advert takes nobody who lives where you do, so no setting would let it through."""
        return not self.setting and bool(self.words)

    def saved(self) -> dict[str, Any]:
        """It as a discards file has it. The rule is under "by", as "rule" is the line's own: the first one broken."""
        return {"by": self.rule, "setting": self.setting, "words": list(self.words)}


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
        self.title_include = title_matcher(c["job_titles"])
        self.title_exclude = matcher(c["title_exclude"])
        # A title that plainly names your speciality only gets the narrow exclusions, so "Frontend
        # Platform Engineer, Design Systems" isn't dropped for "platform".
        self.core_title = matcher(c["core_titles"])
        self.core_title_exclude = matcher(c["core_title_exclude"])
        # Each entry by itself, to say which one it was, with a word that a title it matches surely holds ("" when none
        # is sure), as trying every pattern on every title is slow. A list of one may be plain text in config.toml.
        self.exclusions = {
            name: {e: (sure_word(e), matcher([e])) for e in ([c[name]] if isinstance(c[name], str) else c[name])}
            for name in ("title_exclude", "core_title_exclude")
        }
        home = places.country(c)
        self.currency, self.usd, self.floor = home["currency"], places.rates(c), places.floor(c)
        self.us_based, self.us_hours = home["code"] == "US", home["region"] == "North America"
        self.work_setup = set(c["work_setup"])
        self.employment = set(c["employment_types"])
        self.commutable = towns_matcher(c["commutable"])
        self.office_days_max = c["office_days_max"]
        ok = c.get("locations_ok") or places.locations_ok(home)
        # A list of your own says exactly what counts, so nothing is read more loosely around it. The built-in
        # one cannot name every town.
        self.own_places = bool(c.get("locations_ok"))
        self.own_blocked = [p for p in c.get("locations_blocked") or [] if p.strip()]
        built_in = places.locations_blocked(home)
        blocked = c.get("locations_blocked") or (built_in if self.own_places else places.not_yours(home, built_in))
        self.location_ok = places.place_pattern(ok, longer=() if self.own_places else places.beyond(home))
        self.location_blocked = places.place_pattern(blocked)
        self.reachable = places.reachable(home, states=not self.own_places)
        self.elsewhere = places.place_pattern(places.elsewhere(home))
        self.near = towns_matcher([p for p in (c["home"], *c["commutable"]) if p.strip()])
        self.home = places.place_pattern(home["places"]) if self.own_places else places.at_home(home)
        self.home_town = towns_matcher([c["home"]] if c["home"].strip() else [])
        self.own_code = places.state_code(places.own_codes(home))
        self.other_code = places.state_code(places.other_codes(home))
        self.country_named = places.place_pattern([home["name"], home["short"]], longer=places.beyond(home))
        self.country_code = places.state_code([home["code"]])
        # Places an advert can limit a role to that leave you out: everywhere blocked, and the EU from outside it.
        eu = [] if home["eu"] else places.EU_TERMS
        self.restricted = restriction_pattern([*blocked, *eu])
        self.not_home = [*built_in, *eu]
        # With a list of your own, what the text rules out stays as it was too.
        self.lives_elsewhere = NEVER if self.own_places else residence_pattern(places.lives_elsewhere(home, self.near))
        # With a list of your own, only that list says which places you take.
        self.open_here = None if self.own_places else OpenHere(places.in_text(home))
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

    def blocked_by_you(self, words: str) -> tuple[str, ...]:
        """The entries of your own locations_blocked that these words name. The built-in list is not yours to change."""
        return tuple(p for p in self.own_blocked if places.place_pattern([p]).search(words))

    def abroad_too(self, words: str) -> bool:
        """Whether these words name a place outside your own by the built-in list, so they leave you out in any case."""
        return bool(places.place_pattern(self.not_home).search(words))


def sure_word(entry: str) -> str:
    """The first letters of a word-list entry, in lower case, or "" for one that can match in several ways."""
    several = entry.strip().lower().startswith("re:") or re.search(r"\sor\s", entry, re.I)
    found = None if several else re.match(r"\s*(\w+)", entry)
    return found.group(1).lower() if found else ""


def towns_matcher(entries: list[str]) -> re.Pattern[str]:
    """A word list of towns, where each also stands for the town's other names: Bengaluru for Bangalore."""
    given = matcher(entries)
    also = [n for same in places.SAME_TOWN if any(given.search(n) for n in same) for n in same]
    return matcher([*entries, *also])


def abroad(loc: str, r: Rules) -> bool:
    """Whether a location names a place known to be abroad, or another country's state by its code.

    Your own country, by name or code, wins over a state's code: TN is Tamil Nadu in "Chennai, TN, IN".
    """
    if r.elsewhere.search(loc):
        return True
    return bool(r.other_code.search(loc)) and not (r.country_named.search(loc) or r.country_code.search(loc))


def in_your_country(loc: str, r: Rules) -> bool:
    """Whether a location surely is in your own country: it names it, a town or state of it or your home, and none abroad."""
    here = r.home.search(loc) or r.own_code.search(loc) or r.home_town.search(loc)
    return bool(here) and not abroad(loc, r)


def unknown_place(loc: str, r: Rules) -> bool:
    """Whether a location names a place on none of the lists, and nothing that puts it abroad.

    Such a place may be one you could reach, under a name the lists lack. A state alone is known.
    """
    if abroad(loc, r) or ANY_PLACE.search(loc):
        return False
    for known in (r.own_code, r.reachable, r.near, NOT_A_PLACE):
        loc = known.sub(" ", loc)
    return bool(re.search(r"[^\W\d_]", loc))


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


def residence_pattern(names: list[str]) -> re.Pattern[str]:
    """Wording that asks you to live in one of these places: "must be based in Germany". A doubt, never a reason to drop.

    It cannot tell a rule for you from one for other applicants, or a country from its time zones.
    """
    place = rf"(?:the )?(?:{'|'.join(map(re.escape, names))})(?!\w)"
    return re.compile(
        rf"must (?:currently )?(?:be (?:based|located|resident)|reside|live)(?: and work)? (?:in|within) {place}|"
        rf"(?:based|located|residing|resident) in {place} only|"
        rf"only (?:open|available) to (?:candidates|applicants|people|those) (?:based |located |residing |living )?in {place}",
        re.I,
    )


class OpenHere:
    """Wording that says people in your country may do the job: they are to live there, or have the right to work there.

    `home` is an expression for your country's names. A mere mention does not count: an office, customers, a team
    or working hours there.
    """

    def __init__(self, home: str) -> None:
        more = rf"(?:{BETWEEN}{A_PLACE}){{0,10}}"
        here = rf"(?:the )?(?:(?:republic of|mainland|greater) )?{home}(?!['\u2019]s\b)(?!{more}{NOT_TO_LIVE_IN})"
        in_a_row = rf"(?:(?:either|one of|any of) )?(?>{A_PLACE}{BETWEEN})*{here}"
        after_words = rf"{COUNTRIES}(?: ?[\u2013\u2014(] ?| - )(?>{A_PLACE}{BETWEEN})*{here}"
        after_colon = rf"(?:{COUNTRIES})? ?:\s*+(?:[-*\u2022\u2013]\s*+)?(?>{A_PLACE}(?:{NEW_LINE}|{BETWEEN}))*{here}"
        listed = rf",?(?: {after_words}|(?: |(?=:)){after_colon}| {in_a_row}"
        # A line of its own, "Based in the UK or Ireland", is a requirement; "Based in London, we build" is the company.
        rest = rf"(?>{BETWEEN}{A_PLACE})*[ ,]*+(?:[.;]?[ \t]*+$|(?:[\u2013\u2014-] ?)?(?:with|and able|and eligible)\b)"
        self.named = re.compile(home, re.I)
        self.list = re.compile(f"{listed})", re.I)
        self.line = re.compile(rf"{listed}{rest})", re.I | re.M)
        self.phrase = re.compile(
            rf"(?:\bbe {home}[- ]based|"
            rf"{home}[- ](?:right to work|work(?:ing)? (?:permit|visa|rights|authori[sz]ation)|based (?:candidates|applicants)))\b",
            re.I,
        )

    def said(self, text: str) -> str:
        """The first words in an advert's text that say so, or '' when none do."""
        if not self.named.search(text):
            return ""
        lists = (
            (start, (self.line if start["line"] else self.list).match(text, start.end(), start.end() + LIST_LENGTH))
            for start in islice(STARTS.finditer(text), TIMES_READ)
        )
        found = [(start.start(), m.end()) for start, m in lists if m]
        found += [m.span() for m in islice(self.phrase.finditer(text), TIMES_READ)]
        return next((text[a:b] for a, b in found if not self.unsaid(text, a, b)), "")

    def unsaid(self, text: str, start: int, end: int) -> bool:
        """Whether the words around some that match take them back, or show that they are not about this job."""
        before = max(0, start - 80)
        return bool(
            NOT_OPEN.search(text, before, start) or CHECKED.search(text, before, start) or PRIVACY.match(text, end)
        )


def open_to_you(text: str, r: Rules) -> bool:
    """Whether the advert's own text says that people in your country may do the job."""
    return bool(r.open_here and r.open_here.said(text))


# Just before "if you are based in New York", these make the job hang on it. With none of them it is a notice for the
# people there, about their pay or their privacy, and closes the job to nobody.
HANGS_ON_IT = re.compile(
    r"\b(?:remote(?:ly)?|only|apply|hire|employ|consider(?:ed)?|eligible|open)\b[^,;:(]{0,40}$", re.I
)


def restricted_elsewhere(text: str, r: Rules) -> str:
    """The advert's words that limit the role to somewhere that leaves you out, or "" when none do.

    A sentence that also names a place you can work from ("based in the US or the UK") is
    passed over: the advert is listing where it hires, and you're on the list. So is an advert that
    says elsewhere in its text that people in your country may do the job.
    """
    if open_to_you(text, r):
        return ""
    for sentence in SENTENCE_END.split(text):
        for m in r.restricted.finditer(sentence):
            if m.group(0)[:3].lower() == "if " and not HANGS_ON_IT.search(sentence[max(0, m.start() - 60) : m.start()]):
                continue
            rest = sentence[: m.start()] + " " + sentence[m.end() :]
            if not r.reachable.search(rest):
                return m.group(0)
    return ""


def where_doubt(j: Job, r: Rules) -> str:
    """Why it's unsure the role is open to you though no rule drops it, or '' when the location names a place for you.

    A location of plain "Remote" passes the gate, and so does one with an unknown place, because
    missing information is never a reason to drop. This carries the doubt forward for the review
    and the tracker.
    """
    loc = j["loc"]
    signs = []
    if asked := r.lives_elsewhere.search(j["text"]):
        signs.append(f'the advert says "{asked.group(0)}"')
    if r.reachable.search(loc) or (not r.own_places and in_your_country(loc, r)):
        return "; ".join(signs)
    known = r.own_places or r.near.search(loc) or ANY_PLACE.search(loc)
    if abroad(loc, r) and open_to_you(j["text"], r):
        signs.append(
            "the location names another country or region, and only the advert's text says people in yours can apply"
        )
    elif not known and names_a_place(loc):
        signs.append("rolecrawl cannot tell which country the location is in")
    based = j.get("based", "")
    if based and not r.home.search(based):
        signs.append(f"the job board gives the employer's place as {based}")
    if not r.us_based and US_BENEFITS.search(j["text"]):
        signs.append("the benefits include a 401(k), a US pension")
    if not r.us_hours and US_HOURS.search(j["text"]):
        signs.append("the advert asks for working hours on a US clock")
    return "; ".join(signs)


def remote_reason(j: Job, r: Rules) -> str | None:
    """Why a role doesn't pass as remote from where you live, or None if it does."""
    loc, text = j["loc"], j["text"]
    plainly_remote = says_remote(text, r.remote_here)
    if not r.location_ok.search(loc) and may_be_remote(loc, plainly_remote, r):
        return None
    # The advert's own words on who may apply win over its location, for a role that is plainly remote.
    if not ((plainly_remote or REMOTE_PLACE.search(loc)) and open_to_you(text, r)):
        if not r.location_ok.search(loc) or (r.location_blocked.search(loc) and not r.reachable.search(loc)):
            return "location"
        if remote_elsewhere(loc, r):
            return "remote elsewhere"
    return None if reads_remote(j, plainly_remote) else "not remote"


@lru_cache(maxsize=1)  # asked again of the same advert when it is dropped for its place
def says_remote(text: str, here: re.Pattern[str]) -> bool:
    """Whether an advert's text says plainly that the role is remote. `here` is Rules.remote_here."""
    return bool(REMOTE_IN_TEXT.search(text) or here.search(text))


def reads_remote(j: Job, plainly_remote: bool) -> bool:
    """Whether a role reads as remote at all, by its board, its location or its text (says_remote)."""
    loc = j["loc"]
    if HYBRID.search(loc) and "remote" not in loc.lower() and not plainly_remote:
        return False
    if plainly_remote or REMOTE_PLACE.search(loc) or j["src"] in REMOTE_ONLY_BOARDS:
        return True
    words = f"{loc} {j['text']}".lower()
    return any(said in words for said in REMOTE_ANYWHERE)


def may_be_remote(loc: str, plainly_remote: bool, r: Rules) -> bool:
    """Whether a location with no accepted place in it can still be a remote role for you: "Perth, WA" or "Leipzig".

    The advert has to say plainly that it is remote, and the place must not be known to be abroad. where_doubt then
    carries an unknown place to the review. With `locations_ok` set, your list alone decides.
    """
    if r.own_places or not (plainly_remote or REMOTE_PLACE.search(loc)):
        return False
    return in_your_country(loc, r) or unknown_place(loc, r) or (bool(loc.strip()) and not names_a_place(loc))


def in_reach(loc: str, r: Rules) -> bool:
    """Whether an office or hybrid role is in a place you could get to, and a way you'd work.

    A location that says neither hybrid nor on-site passes if you'd take either; the review reads
    the advert for the details.
    """
    if not ({"hybrid", "on-site"} & r.work_setup) or not r.commutable.search(loc):
        return False
    return takes_office(office_way(loc), r)


def office_way(loc: str) -> str:
    """What a location says of the days in an office, by the word that work_setup has for it.

    It is "" when it says nothing, or offers both ways, as then nobody who takes one of them should lose the role.
    """
    if EITHER_WAY.search(loc):
        return ""
    if re.search(r"\bhybrid\b", loc, re.I):
        return "hybrid"
    return "on-site" if ONSITE.search(loc) else ""


def takes_office(way: str, r: Rules) -> bool:
    """Whether you would work this way, or either way when a location does not say which."""
    return way in r.work_setup if way else bool({"hybrid", "on-site"} & r.work_setup)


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


def other_employment(j: Job, accepted: set[str]) -> set[str]:
    """The kinds of employment that the advert surely names, when you accept none of them (employment_types).

    The board's field comes first. The text is read when the field names no kind of contract, or lists full-time as a
    choice of its own ("Full-time, Contract"), which is often a permanent job. Anything less sure passes, and Claude
    reads it next. The title is left to Claude too: "Contract Automation" can be what the job is about.
    """
    field, text = ALSO_PERMANENT.sub("permanent", plain(j["employment"])), j["text"]
    named = kinds_named(field)
    if "part-time" in named and "part-time" not in accepted and not FULL_TIME.search(field):
        return {"part-time"}
    kinds = named - {"part-time"}
    if kinds & accepted or fixed_term_contract(kinds, accepted):
        return set()
    a_choice = any(FULL_TIME.search(part) and not kinds_named(part) for part in re.split(r" \| | or ", field))
    if "permanent" in kinds or (kinds and not a_choice):
        return kinds
    if "permanent" in accepted and "permanent" in text.lower():
        return set()
    said = (
        m["kind"] or "contract" for m in TERMS.finditer(text) if not REFUSED.search(text, m.start() - 70, m.start())
    )
    named = {kind for words in said for kind in kinds_named(plain(words))}
    if "part-time" in named and FULL_TIME.search(f"{field} | {plain(text)}"):
        named.remove("part-time")
    return set() if named & accepted or fixed_term_contract(named, accepted) else named


def fixed_term_contract(named: set[str], accepted: set[str]) -> bool:
    """Whether a role is only called fixed-term or temporary, and you take contract work: many employers mean the same."""
    return named == {"fixed-term"} and "contract" in accepted


def advert_pay(j: Job, r: Rules) -> figures.Reading:
    """What the advert says it pays. A plain "$" is your own dollar when the role is in your own country."""
    return figures.read(j, r.currency, r.usd, own_dollar=in_your_country(j.get("loc", ""), r))


def asked_for(text: str, r: Rules) -> tuple[list[str], int | None]:
    """The skills you lack and the years of experience that an advert's requirement lines ask for.

    Only lines that read as requirements count: before any nice-to-have heading, and not softened.
    """
    required = "\n".join(line for line in NICE_HEADING.split(text)[0].splitlines() if not SOFT.search(line))
    years = [int(m.group(1)) for m in YEARS.finditer(required) if int(m.group(1)) < 20]
    return sorted({m.group(0) for m in r.off_stack.finditer(required)}, key=str.lower), max(years, default=None)


def requirements(j: Job, r: Rules) -> None:
    """Set off_stack and years on the listing (asked_for), whatever rule it breaks.

    The off-stack rule, the ranking and the role's notes all read them.
    """
    j["off_stack"], j["years"] = asked_for(j["text"], r)


def drop_reason(j: Job, r: Rules, check_location: bool = True) -> str | None:
    """The first hard rule the listing breaks, or None if it passes (see each_broken)."""
    found = first_broken(j, r, check_location)
    return found[0].rule if found else None


def first_broken(j: Job, r: Rules, check_location: bool = True) -> list[Broken]:
    """The first rule the listing breaks, once for each setting behind it, or nothing if it passes. No more is read."""
    return next(each_broken(j, r, check_location), [])


def broken(j: Job, r: Rules, check_location: bool = True) -> list[Broken]:
    """Every rule the listing breaks and the setting behind each, in the rules' order, or nothing if it passes.

    The first is the one it is dropped for. The rest say what else would drop it once that one is changed. That reads
    the whole advert, several times slower than first_broken, so it is for the few whose reasons are shown.
    """
    return [b for rule in each_broken(j, r, check_location) for b in rule]


def each_broken(j: Job, r: Rules, check_location: bool = True) -> Iterator[list[Broken]]:
    """The rules a listing breaks, in order, each worked out only when it is asked for.

    Sets off_stack and years on the listing (see requirements) when no earlier rule is broken,
    because the off-stack rule and the ranking both need them. With check_location
    False, the rules that read the location field are skipped: within reach, office days, not
    in reach and the remote rules. An advert that gives no location is gated that way, because
    missing information is never a reason to drop.
    """
    text, passes = j["text"], True
    if not r.title_include.search(j["title"]):
        passes = False
        yield [Broken("title", "job_titles")]
    if found := title_excluded(j["title"], r):
        passes = False
        yield found
    if check_location and (rule := location_reason(j, r)):
        passes = False
        yield place_broken(rule, j, r)
    if kinds := other_employment(j, r.employment):
        passes = False
        yield [Broken("employment type", "employment_types", tuple(sorted(kinds)))]
    if said := restricted_elsewhere(text, r):
        passes = False
        own = r.blocked_by_you(said)
        blocked = [Broken("restricted elsewhere", "locations_blocked", own)] if own else []
        yield [*blocked, *([] if own and not r.abroad_too(said) else [Broken("restricted elsewhere", "", (said,))])]
    if r.must_mention and len(text) > MIN_TEXT_FOR_STACK_CHECK and not r.must_mention.search(text):
        passes = False
        yield [Broken("missing a must-mention word", "advert_must_mention")]
    pay = advert_pay(j, r)
    if pay.most and pay.most < r.floor:
        passes = False
        yield [Broken("pay under floor", "salary_floor", (pay.words,) if pay.words else ())]
    off_stack, years = asked_for(text, r)
    if passes:
        j["off_stack"], j["years"] = off_stack, years
    if len(off_stack) > r.cfg["max_off_stack_terms"]:
        yield [Broken("off-stack must-haves", "off_stack_must_haves", tuple(off_stack))]


def title_excluded(title: str, r: Rules) -> list[Broken]:
    """The entries of the exclusions that rule a title out, or nothing.

    The other list of exclusions is named too when it has the same entry, as only a change to both lets titles like
    this one through.
    """
    core = bool(r.core_title.search(title))
    if not (r.core_title_exclude if core else r.title_exclude).search(title):
        return []
    used, other = ("core_title_exclude", "title_exclude") if core else ("title_exclude", "core_title_exclude")
    low = title.lower()
    words = tuple(e for e, (word, pattern) in r.exclusions[used].items() if word in low and pattern.search(title))
    there = {entry.strip().lower() for entry in r.exclusions[other]}
    same = tuple(entry for entry in words if entry.strip().lower() in there)
    return [Broken("title", used, words), *([Broken("title", other, same)] if same else [])]


def place_broken(rule: str, j: Job, r: Rules) -> list[Broken]:
    """Everything that a rule on where a role is (location_reason) turns it away for, and the setting behind each.

    All of them, as changing one alone would let the next turn it away. A role that reads as remote is judged as one,
    and any other by whether you could get to it.
    """
    loc = j["loc"]
    if not loc.strip():
        return [Broken(rule, "")]
    if rule not in ("too many office days", "not remote"):
        why = remote_reason(j, r) if rule == "not in reach" else rule
        if why != "not remote" and reads_remote(j, says_remote(j["text"], r.remote_here)):
            closed = closed_to_you(rule, loc, r) if why else []
            if closed or not why:
                return [*([] if "remote" in r.work_setup else [Broken(rule, "work_setup", ("remote",))]), *closed]
    found, way = [], office_way(loc)
    if not takes_office(way, r):
        found.append(Broken(rule, "work_setup", (way,) if way else ()))
    if not r.commutable.search(loc):
        found.append(Broken(rule, "commutable", (loc[:LOC_SHOWN],)))
    limited = r.office_days_max < 5 and "on-site" not in r.work_setup and way != "on-site"
    if limited and (days := office_days(j["text"]) or 0) > r.office_days_max:
        found.append(Broken(rule, "office_days_max", (str(days),)))
    return found


def closed_to_you(rule: str, loc: str, r: Rules) -> list[Broken]:
    """What turns a remote role's location away. Nothing for a place that is on no list, as that is no reason by itself.

    A place abroad has no setting: `country` is where you live, and changing it would change every other place too.
    """
    here = (loc[:LOC_SHOWN],)
    blocked = bool(r.location_blocked.search(loc)) and not r.reachable.search(loc)
    yours = r.blocked_by_you(loc) if blocked else ()
    found = [Broken(rule, "locations_blocked", yours)] if yours else []
    if r.own_places:
        if not r.location_ok.search(loc) or remote_elsewhere(loc, r):
            found.insert(0, Broken(rule, "locations_ok", here))
        if blocked and not r.own_blocked:
            found.append(Broken(rule, "locations_blocked"))
    elif abroad(loc, r) or (blocked and not yours):
        found.append(Broken(rule, "", here))
    return found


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
    appended to it, so each rule can be audited: "rule" is the first one broken, and "matched" has the settings
    behind it and what matched. An advert a rule drops never stands in for another of the same company and title, which may be
    open to you. Of several that pass, the first with no doubt about its place is kept, and each other is logged as
    "listed twice".
    """
    rules = Rules(cfg)
    passed: dict[str, Job] = {}
    dropped: dict[str, int] = {}

    def drop(j: Job, why: str, found: list[Broken] | None = None) -> None:
        dropped[why] = dropped.get(why, 0) + 1
        if log is None:
            return
        line = {"rule": why, **{k: j[k] for k in ("src", "co", "title")}, "loc": j["loc"][:LOC_SHOWN], "url": j["url"]}
        if why in PLACE_RULES and unknown_place(j["loc"], rules):
            line["place"] = "unknown"
        if found:
            line["matched"] = [b.saved() for b in found]
        log.append(line)

    for j in jobs:
        k = key(j)
        if ((j["url"] in seen or k in seen) and not j.get("edited")) or k in known or j["url"] in known:
            dropped["already seen"] = dropped.get("already seen", 0) + 1
            continue
        if found := first_broken(j, rules):  # a run reads thousands of adverts, so no more of each than this needs
            drop(j, found[0].rule, found)
            continue
        j["where_doubt"] = where_doubt(j, rules)
        if k in passed:
            if j["where_doubt"] or not passed[k]["where_doubt"]:
                drop(j, LISTED_TWICE)
                continue
            drop(passed.pop(k), LISTED_TWICE)
        score(j, rules)
        passed[k] = j
    # Best fit first; among equals, the newest (early applicants are seen first).
    best = sorted(passed.values(), key=lambda j: (-j["score"], j["age"] if j["age"] is not None else 99))
    return best, dropped
