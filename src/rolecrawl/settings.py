"""Every setting in config.toml: what it means, its default, and a check that it's right.

SETTINGS is the one place each setting is described. The comments in config.toml, the
template config.example.toml and the editor schema config.schema.json are all made from it
(see `to_toml` and `schema`), so they can't drift apart.

`load()` checks a config, fills in the defaults and checks every value. A mistake stops
the run with a message that names the setting and says how to fix it, so a typo can't
quietly switch a rule off. `./rolecrawl init` runs the same check.

Word lists
----------
Search rules are lists of plain words and phrases rather than regular expressions:

- Case doesn't matter, and an entry only matches whole words: "java" doesn't match "JavaScript".
- A space or hyphen inside a phrase matches a space, a hyphen or nothing: "front end"
  matches "front end", "front-end" and "frontend".
- A dot between letters is optional: "next.js" matches "Next.js" and "NextJS".
- `*` at the end of a word matches any ending: "engineer*" matches "engineers" and "engineering".
- " or " joins alternatives that count as one entry: "accessibility or wcag".
- An entry starting with `re:` is a regular expression, for anything the rules above can't say.
"""

from __future__ import annotations

import difflib
import ipaddress
import ntpath
import re
import sys
import textwrap
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import permutations
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from . import ai, files, names, places, sites, ui

REQUIRED = object()  # marks a setting with no default
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SIZES = (10, 10.5, 11, 11.5, 12)  # points: text under 10 is hard to read on paper, and over 12 looks large
COLOUR = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})")
EFFORTS = ("", "low", "medium", "high", "xhigh", "max")
PLACEHOLDER = re.compile(r"^\s*\[.*\]\s*$")  # "[Your strongest skill]" left in from the example


@dataclass(frozen=True)
class Setting:
    kind: str  # text, number, yes/no, words, list, choice, path, times, days, rules, places, money, colour, size
    default: Any
    help: str
    choices: tuple[str, ...] = ()
    not_empty: bool = False


S = Setting
SETTINGS: dict[str, Setting] = {
    # About you
    "applicant_name": S("text", REQUIRED, "your full name, as on your CV; CV and letter file names start with it"),
    "first_name": S("text", "", "how the prompts address you; empty means the first word of applicant_name"),
    "candidate": S("text", REQUIRED, "you in a few words, for the AI, such as 'a data engineer in Lyon'"),
    "field": S("text", "software engineering", "the kind of work you do, such as 'mobile development'"),
    "outside_field": S("list", [], "disciplines outside your field: a must-have in one of these is a hard gap"),
    # About you, in your own words: what makes a letter sound like you rather than anyone
    "elevator_pitch": S(
        "text", "", "who you are in two or three sentences, as you'd say it; also a sample of your voice for letters"
    ),
    "personal_values": S("list", [], "what matters to you in work, such as 'mentoring' or 'open source'"),
    "personal_interests": S("list", [], "interests outside work you'd happily talk about, such as 'climbing'"),
    "right_to_work": S(
        "text", "", "your right to work, as your CV should state it, without nationality; empty to leave it out"
    ),
    # Where you live and what you'll take
    "country": S("choice", "United Kingdom", "the country you live in", tuple(places.COUNTRIES)),
    "home": S("text", "", "where you live, as a town or area, such as 'Lyon'; for hybrid and office roles"),
    "work_setup": S(
        "list",
        ["remote"],
        "the kinds of work you'd take: any of remote, hybrid and on-site",
        ("remote", "hybrid", "on-site"),
        not_empty=True,
    ),
    "commutable": S("words", [], "places you could reach for office days; hybrid and on-site roles must be in one"),
    "office_days_max": S("number", 5, "for hybrid roles, the most office days a week you'd do, 1 to 5"),
    "currency": S("text", "", "currency for pay; empty means your country's own"),
    "salary_floor": S("number", 0, "the lowest yearly pay you'd take, in your currency; 0 for no floor"),
    "employment_types": S(
        "list",
        ["permanent"],
        "the kinds of employment you'd take: any of permanent, fixed-term, contract, part-time and internship",
        ("permanent", "fixed-term", "contract", "part-time", "internship"),
        not_empty=True,
    ),
    "employment": S("text", "", "anything else about employment terms, in words, for the AI; empty for nothing"),
    "locations_ok": S("list", [], "places that count as reachable; empty means worked out from your country"),
    "locations_blocked": S("list", [], "places that rule an advert out; empty means worked out from your country"),
    # What to search for
    "job_titles": S("words", REQUIRED, "a job title must contain one of these", not_empty=True),
    "title_exclude": S("words", [], "a job title containing any of these is dropped"),
    "core_titles": S("words", [], "titles that plainly name your speciality: only core_title_exclude applies to them"),
    "core_title_exclude": S("words", [], "the narrower exclusions for core_titles"),
    "search_terms": S("list", REQUIRED, "what job feeds and search sites are asked for", not_empty=True),
    "advert_must_mention": S("words", [], "every advert must mention one of these; empty for no check"),
    "boost_keywords": S("words", [], "adverts mentioning more of these are reviewed first"),
    "off_stack_must_haves": S("list", [], "skills you're missing: required in an advert, they're a hard gap"),
    "max_off_stack_terms": S("number", 1, "how many of those an advert may require before it's dropped"),
    "max_age_days": S("number", 180, "adverts open longer than this go to the back of the queue"),
    "never": S("list", [], "kinds of role the AI must always leave out, in words"),
    # How the AI reviews
    "strengths": S(
        "list", [], "your proven strengths: High fit means the job's core is these; empty means your job_titles"
    ),
    "adjacent_stack": S("list", [], "tools close to your stack: requiring one is a soft gap, not a hard one"),
    "mission_rule": S(
        "text",
        "Mission only decides between roles that already fit. Never include a role for its mission alone.",
        "how much the company's mission and values count",
    ),
    "ai_provider": S(
        "choice",
        "",
        'the AI that does the work: "claude-code" uses your Claude plan and "codex" your ChatGPT plan; "anthropic", '
        '"openai", "gemini" and others take a key; "ollama" and others run on your own computer; empty means '
        '"claude-code"; every name is at https://github.com/sgarciagallego/rolecrawl/blob/main/docs/choosing-an-ai.md',
        ("", *ai.PROVIDERS),
    ),
    "claude_backend": S(
        "choice",
        "",
        'the older name of ai_provider, which still works: "api" there is "anthropic" here; leave it empty',
        ("", "claude-code", "api"),
    ),
    "ai_url": S("text", "", "where the AI answers, only for one that runs on your own computer or network"),
    "review_model": S(
        "text",
        "",
        "the model for reviews, by the name its maker gives it, or for Claude also sonnet, opus or haiku; empty means "
        "rolecrawl's choice for your AI",
    ),
    "review_effort": S(
        "choice",
        "",
        "how much the AI thinks when it reviews: low, medium, high, xhigh or max; empty means its own default; Claude "
        "Code does not use it",
        EFFORTS,
    ),
    "max_reviews_per_run": S("number", 100, "adverts the AI reviews in one run"),
    "tracker_min_fit": S("choice", "Medium", "the lowest skills fit added to the tracker", ("High", "Medium")),
    "monthly_budget": S(
        "number",
        0,
        "only for an AI paid by use: whole US dollars a month at which every call to it stops; 0 for no limit",
    ),
    "max_calls_per_day": S(
        "number",
        400,
        "calls to the AI in one day at which calls stop until midnight; 0 for no limit",
    ),
    # Company research
    "max_research_per_run": S("number", 10, "new roles that get light company research in one run"),
    "research_minutes": S("number", 12, "time allowed for that research"),
    "research_provider": S(
        "choice",
        "",
        "the AI that researches companies on the web, which is never sent your evidence; empty means ai_provider",
        ("", *ai.PROVIDERS),
    ),
    "research_model": S(
        "text",
        "",
        "the model for research; empty means review_model, or rolecrawl's choice when research_provider is another AI",
    ),
    "research_effort": S("choice", "", "how much the AI thinks when it researches, as review_effort", EFFORTS),
    # Drafting
    "draft_provider": S(
        "choice",
        "",
        "the AI that writes your CVs, your letters and your notes on a role; empty means ai_provider",
        ("", *ai.PROVIDERS),
    ),
    "draft_model": S(
        "text",
        "",
        "the model that drafts CVs and cover letters; empty means review_model, or rolecrawl's choice when "
        "draft_provider is another AI",
    ),
    "draft_effort": S("choice", "", "how much the AI thinks when it drafts, as review_effort", EFFORTS),
    "writing_guides": S(
        "list",
        [],
        "files that say how you write (a voice profile, samples, rules), given to the AI with every draft",
    ),
    "draft_workers": S(
        "number", 3, f"roles drafted at the same time when you move several cards into {names.TO_DRAFT}"
    ),
    # Files and folders
    "vault": S("path", REQUIRED, "your Obsidian vault, or any folder for the notes"),
    "tracker_folder": S("text", "Job search", "the tracker's folder inside the vault: Roles/ and Runs/ go in it"),
    "evidence_file": S("path", REQUIRED, "Evidence.md: what the AI checks your skills against"),
    "master_cv": S("path", "", "your full master CV as an HTML file, which tailored CVs start from; drafting needs it"),
    "secrets_file": S(
        "path",
        "",
        "a private TOML file of values kept out of your HTML, such as password = '...', filled in when a PDF is made",
    ),
    "documents_dir": S(
        "path",
        "",
        "a folder outside the vault for tailored CVs and cover letters, such as '~/Career/Applications'; empty keeps "
        "them in each role's folder",
    ),
    "documents_url": S(
        "text",
        "",
        "the web address documents_dir is served at, if it is; a role's Application note then links there",
    ),
    "tracker_csv_file": S(
        "path",
        "",
        "a CSV copy of every role, for a spreadsheet, rewritten after each run, such as ~/Documents/roles.csv; "
        "empty for none",
    ),
    # When it runs
    "run_days": S("days", "daily", '"daily", "weekdays", or a list of days such as ["Mon", "Thu"]'),
    "run_times": S("times", ["07:00"], 'times of day to run, 24-hour, such as ["07:00"] or ["07:00", "13:00"]'),
    "discover_every_days": S("number", 1, "days between searches for new companies; 0 for never"),
    # Checks on your CV and cover letter
    "cv_pages": S("number", 2, "the most pages a CV may have"),
    "letter_pages": S("number", 1, "the most pages a cover letter may have"),
    "locale": S(
        "text",
        "en-GB",
        "the language and spelling the AI writes in, such as en-GB or en-US; a tailored CV keeps your master CV's language",
    ),
    "prose_check": S(
        "path",
        "",
        "optional: the path to prose-check.mjs, a script that looks for signs of AI writing in the letter. "
        "Empty looks for the copy Claude Code installed",
    ),
    "signature_phrases": S("list", [], "phrases you use on purpose, so the prose check leaves them alone"),
    "doc_bans": S("rules", [], "things a CV or letter must never contain"),
    "claim_rules": S("rules", [], "claims a CV or letter must never make"),
    # How your CV and letter look: LOOK has these names
    "theme": S(
        "choice", "clear", "the look of your CV and letters: clear, classic or banner", ("clear", "classic", "banner")
    ),
    "accent": S("colour", "", "your colour, for headings and lines, such as '#1F5673'; empty means the theme's own"),
    "heading_font": S(
        "text", "", "the font of your name and the headings, such as 'Lora'; empty means the theme's own"
    ),
    "body_font": S("text", "", "the font of everything else; empty means the theme's own"),
    "text_size": S("size", 10.5, "the size of the text in points, from 10 to 12 in halves; a letter's starts at 11"),
    "spacing": S(
        "choice",
        "normal",
        "how close lines and sections stand: compact, normal or roomy",
        ("compact", "normal", "roomy"),
    ),
    "paper": S(
        "choice",
        "auto",
        "auto, A4 or letter; auto means letter in the United States and Canada, and A4 elsewhere",
        ("auto", "A4", "letter"),
    ),
    "logo": S(
        "path", "", "an image for the top of both, in your master CV's folder, such as 'logo.svg'; empty for none"
    ),
    "photo": S("path", "", "a photo of you for the top of both, in your master CV's folder; empty for none"),
    "letter_parts": S(
        "list",
        ["date", "company"],
        "what a letter has above its greeting: any of date, company and subject, which is the job's title",
        ("date", "company", "subject"),
    ),
    # Extra sources
    "watchlist": S("places", [], "companies checked every run: name and careers_url"),
    "manual_check": S("places", [], "careers pages the run note reminds you to check by hand: name and url"),
    # Housekeeping
    "notify_url": S(
        "text",
        "",
        "a web address that is sent each alert as a short JSON message, such as a Home Assistant webhook",
    ),
    "notify_about": S(
        "list",
        list(names.NOTIFY_ABOUT),
        "which alerts you want, at notify_url and on the desktop; empty means none, not even that a run stopped",
        names.NOTIFY_ABOUT,
    ),
    "heartbeat_url": S(
        "text",
        "",
        "a monitoring address fetched after each run, with /fail added when a run stops, such as a Healthchecks.io check",
    ),
    "keep_run_files_days": S("number", 7, "days to keep each run's raw adverts"),
    "keep_binned_days": S(
        "number", 30, "days that what rolecrawl takes away waits in the bin, before it is deleted for good; 0 keeps it"
    ),
    "fx_to_usd": S(
        "money", {}, "exchange rate overrides, US dollars per unit, such as { GBP = 1.27 }", tuple(places.CURRENCIES)
    ),
}

# The settings that shape a CV and letter (theme.py). None is asked for by init, as each default works.
LOOK = (
    "theme",
    "accent",
    "heading_font",
    "body_font",
    "text_size",
    "spacing",
    "paper",
    "logo",
    "photo",
    "letter_parts",
)

# Where each group of settings starts in config.toml: its heading, and a note on the group.
SECTIONS: dict[str, tuple[str, str]] = {
    "applicant_name": ("About you", "Who you are, for your CV file names and for the AI."),
    "elevator_pitch": (
        "In your own words",
        (
            "What makes a cover letter sound like you, so write these yourself. The AI uses them to find what you "
            "share with a company, and the pitch as a sample of your voice. Any of them can stay empty."
        ),
    ),
    "country": (
        "Where you live and what you'll take",
        (
            "work_setup is any of remote, hybrid and on-site. Hybrid and on-site roles must be in one of the"
            " commutable places. The currency follows the country unless you set one."
        ),
    ),
    "job_titles": (
        "What to search for",
        (
            'Word lists: case is ignored, "part time" also matches part-time and parttime, engineer* matches '
            'engineers and engineering, and "a or b" counts as one entry. An entry starting re: is a regular '
            f"expression. More: {ui.PAGES}configuration.md#word-lists"
        ),
    ),
    "strengths": ("How the AI reviews", "How the AI rates each advert against your Evidence.md."),
    "max_research_per_run": ("Company research", "Light company research for each new role in the tracker."),
    "draft_provider": (
        "Drafting",
        f"The CV and cover letter written when you move a card into {names.TO_DRAFT}, or run the draft command.",
    ),
    "vault": ("Files and folders", "~ means your home folder."),
    "run_days": ("When it runs", "After changing these on Linux, run the schedule command."),
    "cv_pages": (
        "Checks on your CV and cover letter",
        (
            "What the check command tests before you send an application. Each rule is { words = [...] } or "
            "{ pattern = '...' }, with a message. The optional fields: "
            f"{ui.PAGES}configuration.md#checks-on-your-cv-and-cover-letter"
        ),
    ),
    "theme": (
        "How your CV and letter look",
        f"These shape both, unless your master CV has styles of its own, which win. More: {ui.PAGES}your-cv.md",
    ),
    "watchlist": (
        "Extra sources",
        'Companies to check every run, and careers pages to check by hand, as { name = "...", careers_url = "..." }.',
    ),
    "notify_url": ("Housekeeping", ""),
}

# Old names, from before word lists and role folders. upgrade() rewrites them.
RENAMED = {
    "salary_floor_gbp": "salary_floor",
    "title_include": "job_titles",
    "frontend_title": "core_titles",
    "title_exclude_frontend": "core_title_exclude",
}
OLD = {*RENAMED, "fx_to_gbp", "roles_folder", "runs_folder", "career_dir", "applications_folder"}
BY_PLACES = ("country", "currency", "fx_to_usd")  # which take only what places.toml, or your copy of it, has


NAMED_IN_ALERT = 2  # settings with a mistake that an alert names. It counts the rest


class ConfigError(SystemExit):
    """config.toml has mistakes; the message lists every one.

    The message can quote what you typed, which is fine on your own screen. `summary` names
    only the settings and where to look, for a log, the journal or heartbeat_url, and its short form is for an alert.
    """

    def __init__(self, message: str, summary: str = "") -> None:
        super().__init__(message)
        self.summary = summary or message


# ---------- word lists ----------


def phrase(entry: str) -> str:
    """One word-list entry as a regular expression (see the module docstring)."""
    entry = entry.strip()
    if entry.lower().startswith("re:"):
        return f"(?:{entry[3:].strip()})"
    alternatives = [a for a in re.split(r"\s+or\s+", entry, flags=re.I) if a.strip()]
    if len(alternatives) > 1:
        return "(?:" + "|".join(phrase(a) for a in alternatives) + ")"
    words = [w for w in re.split(r"[\s-]+", entry) if w]
    parts = []
    for word in words:
        wild = word.endswith("*")
        p = re.escape(word.rstrip("*"))
        p = re.sub(r"(?<=\w)\\\.(?=\w)", r"\\.?", p)  # next.js, node.js: the dot is optional
        parts.append(p + (r"\w*" if wild else ""))
    body = r"[\s-]?".join(parts)
    return rf"(?<!\w){body}(?!\w)"


def words_regex(entries: list[str] | str, flags: int = re.I) -> re.Pattern[str] | None:
    """A word list as one pattern, or None for an empty list (meaning "no rule")."""
    if isinstance(entries, str):  # a plain string is read as one entry
        entries = [entries]
    entries = [e for e in entries if e.strip()]
    if not entries:
        return None
    return re.compile("|".join(phrase(e) for e in entries), flags)


def each_regex(entries: list[str] | str) -> list[re.Pattern[str]]:
    """One pattern per entry, so each can be counted once. A plain string is one entry, as in words_regex."""
    if isinstance(entries, str):
        entries = [entries]
    return [p for e in entries if (p := words_regex([e])) is not None]


NEVER = re.compile(r"(?!)")  # matches nothing


def matcher(entries: list[str]) -> re.Pattern[str]:
    """Like words_regex, but an empty list gives a pattern that never matches."""
    return words_regex(entries) or NEVER


def title_matcher(entries: list[str] | str) -> re.Pattern[str]:
    """A list of job titles, each of two or three words in any order with at most one other word between them.

    So "iOS developer" also finds "Software Developer, iOS" and "iOS Software Developer". An entry of one word, of
    more than three, or that starts "re:", is read as anywhere else.
    """
    found = [phrase(e) for e in ([entries] if isinstance(entries, str) else entries) if e.strip()]
    for entry in list([entries] if isinstance(entries, str) else entries):
        for one in [] if entry.strip().lower().startswith("re:") else re.split(r"\s+or\s+", entry.strip(), flags=re.I):
            words = [phrase(w) for w in re.split(r"[\s-]+", one) if w]
            if 2 <= len(words) <= 3:
                found += [r"\W+(?:\w+\W+)?".join(order) for order in permutations(words)]
    return re.compile("|".join(found), re.I) if found else NEVER


# ---------- checking ----------


def _check(key: str, value: Any, s: Setting) -> list[str]:
    """Mistakes in one setting's value."""
    check = _CHECKS.get(s.kind)
    return check(key, value, s) if check else []


def check(key: str, value: Any) -> list[str]:
    """Mistakes in one setting's value, as init says them: without the setting's name and what it is for."""
    s = SETTINGS[key]
    return [p.removeprefix(f"{key}: ").removesuffix(f" ({s.help})") for p in _check(key, value, s)]


def _bad(key: str, s: Setting, why: str) -> list[str]:
    """One mistake in a setting, as a sentence that ends with what the setting is for."""
    return [f"{key}: {why} ({s.help})"]


def _check_text(key: str, value: Any, s: Setting) -> list[str]:
    """Mistakes in a text or path setting."""
    if not isinstance(value, str):
        return _bad(key, s, f"should be text in quotes, not {value!r}")
    if s.default is REQUIRED and not value.strip():
        return _bad(key, s, "is empty")
    if PLACEHOLDER.match(value):
        return _bad(key, s, f"still has the example's placeholder {value!r}")
    return []


def _check_number(key: str, value: Any, s: Setting) -> list[str]:
    """Mistakes in a whole-number setting."""
    if isinstance(value, bool) or not isinstance(value, int):
        return _bad(key, s, f"should be a whole number without quotes, not {value!r}")
    if value < 0:
        return _bad(key, s, "must be 0 or more")
    return []


def _check_size(key: str, value: Any, s: Setting) -> list[str]:
    """A size of text that is not 10, 10.5, 11, 11.5 or 12."""
    if isinstance(value, bool) or not isinstance(value, int | float) or value not in SIZES:
        return _bad(key, s, f"{value!r} should be one of {', '.join(f'{n:g}' for n in SIZES)}, without quotes")
    return []


def _check_colour(key: str, value: Any, s: Setting) -> list[str]:
    """A colour that is not written as the web writes it, or empty."""
    if isinstance(value, str) and (not value or COLOUR.fullmatch(value)):
        return []
    return _bad(key, s, f"{value!r} should be a # and six digits or letters from A to F, in quotes, such as '#1F5673'")


def _check_choice(key: str, value: Any, s: Setting) -> list[str]:
    """A choice that is not one of the setting's options, with the nearest one or the whole list."""
    if value not in s.choices:
        near = difflib.get_close_matches(str(value), [c for c in s.choices if c], n=1)
        hint = f"; did you mean {near[0]!r}?" if near else f"; use one of: {', '.join(repr(c) for c in s.choices if c)}"
        return _bad(key, s, f"{value!r} is not an option{hint}")
    return []


def _check_list(key: str, value: Any, s: Setting) -> list[str]:
    """Mistakes in a list of text, or in a word list, where each entry must also be a pattern that works."""
    if isinstance(value, str) and s.kind == "words":
        value = [value]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        return _bad(key, s, 'should be a list of text in square brackets, such as ["one", "two"]')
    if s.not_empty and not [v for v in value if v.strip()]:
        return _bad(key, s, "needs at least one entry")
    if s.choices and (wrong := [v for v in value if v not in s.choices]):
        return _bad(key, s, f"{', '.join(map(repr, wrong))} is not an option; use any of: {', '.join(s.choices)}")
    problems: list[str] = []
    for v in value:
        if PLACEHOLDER.match(v):
            problems += _bad(key, s, f"still has the example's placeholder {v!r}")
        elif s.kind == "words":
            try:
                pattern = words_regex([v])
            except re.error as e:
                problems += _bad(key, s, f"the entry {v!r} is not a valid pattern: {e}")
                continue
            if pattern is not None and pattern.search(""):
                problems += _bad(key, s, f"the entry {v!r} matches everything")
    return problems


def _check_times(key: str, value: Any, s: Setting) -> list[str]:
    """Mistakes in a list of 24-hour times."""
    if not isinstance(value, list) or not value:
        return _bad(key, s, 'should be a list of times, such as ["07:00"]')
    problems: list[str] = []
    for t in value:
        if not (isinstance(t, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t)):
            problems += _bad(key, s, f"{t!r} should be a 24-hour time like '07:00'")
    return problems


def _check_days(key: str, value: Any, s: Setting) -> list[str]:
    """Mistakes in 'daily', 'weekdays' or a list of days."""
    if value in ("daily", "weekdays"):
        return []
    if not isinstance(value, list) or not value:
        return _bad(key, s, f"{value!r} should be 'daily', 'weekdays' or a list of days")
    problems: list[str] = []
    for d in value:
        if not isinstance(d, str) or d[:3].title() not in DAYS:
            problems += _bad(key, s, f"{d!r} is not a day: use {', '.join(DAYS)}")
    return problems


def _check_rules(key: str, value: Any, s: Setting) -> list[str]:
    """Mistakes in a list of doc_bans or claim_rules tables, rule by rule."""
    if not isinstance(value, list):
        return _bad(key, s, "should be a list of rules")
    return [p for i, r in enumerate(value, 1) for why in _rule_mistakes(f"rule {i}", r) for p in _bad(key, s, why)]


def _rule_mistakes(where: str, r: Any) -> list[str]:
    """What is wrong with one rule table, each naming the rule by `where`."""
    if not isinstance(r, dict):
        return [f"{where} should be a table with a pattern or words, and a message"]
    found: list[str] = []
    if not r.get("message"):
        found.append(f"{where} has no message")
    if bool(r.get("pattern")) == bool(r.get("words")):
        found.append(f"{where} needs either a pattern or words, not both or neither")
    words = r.get("words")
    wrong = [f for f in ("pattern", "unless", "message") if f in r and not isinstance(r[f], str)] + (
        ["words"] if words is not None and not _text_list(words) else []
    )
    if wrong:
        found.append(f"{where}: {', '.join(wrong)} should be text (words: a list of text)")
        return found
    try:
        rule_regex(r)
    except re.error as e:
        found.append(f"{where}'s pattern has a mistake: {e}")
    try:
        re.compile(r.get("unless") or "")
    except re.error as e:
        found.append(f"{where}'s unless pattern has a mistake: {e}")
    if r.get("level", "fail") not in ("fail", "warn"):
        found.append(f"{where}'s level should be 'fail' or 'warn'")
    if r.get("in", "CV") not in ("CV", "Cover letter"):
        found.append(f"{where}'s 'in' should be 'CV' or 'Cover letter'")
    unknown = set(r) - {"pattern", "words", "message", "level", "skip_if_gap", "unless", "in"}
    if unknown:
        found.append(f"{where} has unknown fields: {', '.join(sorted(unknown))}")
    return found


def _check_places(key: str, value: Any, s: Setting) -> list[str]:
    """Entries in watchlist or manual_check without a name and a web address."""
    if not isinstance(value, list):
        return _bad(key, s, "should be a list")
    url = "careers_url" if key == "watchlist" else "url"
    problems: list[str] = []
    for i, p in enumerate(value, 1):
        if not isinstance(p, dict) or not p.get("name") or not str(p.get(url, "")).startswith("http"):
            problems += _bad(key, s, f"entry {i} needs a name and a {url} starting with http")
    return problems


def _check_money(key: str, value: Any, s: Setting) -> list[str]:
    """Unknown currencies and rates that are not positive numbers in an exchange rate table."""
    if not isinstance(value, dict):
        return _bad(key, s, "should be a table, such as { GBP = 1.27 }")
    problems: list[str] = []
    for code, rate in value.items():
        if code.startswith("_"):
            continue
        if code not in s.choices:
            problems += _bad(key, s, f"{code!r} is an unknown currency: use one of {', '.join(s.choices)}")
        elif isinstance(rate, bool) or not isinstance(rate, int | float) or rate <= 0:
            problems += _bad(key, s, f"the rate for {code} should be a positive number")
    return problems


# The check for each kind of setting; a kind not listed here has nothing to check.
_CHECKS: dict[str, Callable[[str, Any, Setting], list[str]]] = {
    "text": _check_text,
    "path": _check_text,
    "number": _check_number,
    "choice": _check_choice,
    "size": _check_size,
    "colour": _check_colour,
    "list": _check_list,
    "words": _check_list,
    "times": _check_times,
    "days": _check_days,
    "rules": _check_rules,
    "places": _check_places,
    "money": _check_money,
}


def _text_list(v: Any) -> bool:
    return isinstance(v, str) or (isinstance(v, list) and all(isinstance(x, str) for x in v))


def rule_regex(rule: dict[str, Any]) -> re.Pattern[str]:
    """A doc_bans or claim_rules entry's pattern, whether written as a regex or as words."""
    if rule.get("words"):
        return words_regex(rule["words"]) or NEVER
    return re.compile(rule.get("pattern") or "(?!)", re.I)


def problems(raw: dict[str, Any], ref: dict[str, Any] | None = None) -> list[str]:
    """Every mistake in a config, as sentences. An empty list means it's fine. `ref` is as in places.country."""
    out = []
    known = ref or {"countries": places.COUNTRIES, "currencies": places.CURRENCIES}
    named = {"country": known["countries"], "fx_to_usd": known["currencies"]}
    old = sorted(k for k in raw if k in OLD)
    if old:
        out.append(f"old setting names ({', '.join(old)}): run {files.program()} init to update them")
    for k in raw:
        if k.startswith("_") or k in SETTINGS or k in OLD:
            continue
        near = difflib.get_close_matches(k, list(SETTINGS), n=1)
        out.append(f"{k}: not a setting" + (f"; did you mean {near[0]!r}?" if near else ""))
    for k, s in SETTINGS.items():
        if k not in raw:
            if s.default is REQUIRED:
                out.append(f"{k}: missing ({s.help})")
            continue
        out += _check(k, raw[k], replace(s, choices=tuple(named[k])) if k in named else s)
    days = raw.get("office_days_max", 5)
    if isinstance(days, int) and not 1 <= days <= 5:
        out.append(f"office_days_max: {days} should be 1 to 5")
    setups, spots = raw.get("work_setup"), raw.get("commutable") or []  # of another type, _check has said so
    office = [way for way in ("hybrid", "on-site") if isinstance(setups, list) and way in setups]
    if office and isinstance(spots, list) and not [p for p in spots if str(p).strip()]:
        out.append(f"commutable: needed for {' and '.join(office)} roles (places you could reach for office days)")
    for k in (*PRIVATE_URLS, "documents_url", "ai_url"):
        if raw.get(k) and not str(raw[k]).lower().startswith(("http://", "https://")):
            shown = "" if k in PRIVATE_URLS else f"{raw[k]!r} "
            out.append(f"{k}: {shown}should be a web address starting with http:// or https://")
    if raw.get("employment_types") == ["part-time"]:
        out.append(
            "employment_types: only part-time, which says the hours. Add the kind of contract too, such as permanent"
        )
    out += csv_file_problems(raw.get("tracker_csv_file"))
    out += ai_problems(raw)
    cur = raw.get("currency") or ""
    if cur and str(cur).upper() not in known["currencies"]:
        out.append(f"currency: {cur!r} is unknown: use one of {', '.join(known['currencies'])}")
    return out


def ai_problems(raw: dict[str, Any]) -> list[str]:
    """Mistakes in the settings about the AI that no setting shows alone."""
    out = []
    in_use = []
    for step in ai.STEPS:
        said_by, name = ai.named(raw, step)
        row = ai.PROVIDERS.get(name)
        if row is None:  # the check of that setting says so
            continue
        in_use.append(row)
        key, model = ai.model_named(raw, step)
        if not model and not row.pick:
            out.append(f"{key}: missing. rolecrawl has no choice of model for {row.label}, so name one that it has")
        if said_by == "research_provider" and not row.web:
            out.append(f"{said_by}: {row.label} does no research on the web here. Name another AI, or remove the line")
        # Only for an AI set by its new name: a config from before may name the models of a gateway, and still loads.
        if model and raw.get(said_by) and said_by != "claude_backend" and (other := another_ai(model, row)):
            out.append(
                f'{key}: "{model}" is a model of {other}, but {said_by} is "{name}". Remove the {key} line to use '
                f"rolecrawl's choice for {row.label}{f' ({row.pick})' if row.pick else ''}, or name a model it has"
            )
    if raw.get("ai_url") and in_the_clear(str(raw["ai_url"])):
        out.append(
            "ai_url: it starts with http://, so your evidence would cross the internet unencrypted. Use https://, or an "
            "address on this computer or your own network"
        )
    if raw.get("ai_url") and not any(row.own_server for row in in_use):
        out.append("ai_url: no AI in use here takes an address, so nothing would go to that one. Remove the line")
    if not raw.get("ai_url") and (no_address := [row.name for row in in_use if row.own_server and not row.url]):
        out.append(
            f'ai_url: missing. "{no_address[0]}" needs the address of your server, such as http://localhost:8080/v1'
        )
    return list(dict.fromkeys(out))


# Names that are never on the internet: RFC 6761, RFC 6762, RFC 8375, and ICANN's reservation of .internal in 2024.
# The last five are those that RFC 6762 (appendix G) knows from private networks.
OWN_NETWORK = (".localhost", ".local", ".home.arpa", ".internal", ".intranet", ".private", ".corp", ".home", ".lan")


def in_the_clear(url: str) -> bool:
    """Whether what is sent to this address can be read on the way: http://, and not to this computer or your network."""
    try:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").rstrip(".")
    except ValueError:  # address_fault says what is wrong with it
        return False
    if parts.scheme.lower() != "http" or not host:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:  # a name. One without a dot, such as a container's, is only ever on your own network
        return "." in host and not host.endswith(OWN_NETWORK)


def another_ai(model: str, row: ai.Provider) -> str:
    """Whose model this is, when it is plainly another AI's. "" for one of its own, and when nobody can tell."""

    def has(maker: ai.Provider) -> bool:
        return model.lower().startswith(maker.models_start)

    if not row.models_start or has(row):
        return ""
    return next((maker.label for maker in ai.PROVIDERS.values() if maker.models_start and has(maker)), "")


PRIVATE_URLS = ("notify_url", "heartbeat_url")  # each can hold a secret, so no message ever shows its value


def address_fault(url: str) -> str:
    """What stops a web address from being opened, without quoting any of it, or "" when nothing does.

    A space or a new line around it stops nothing, as it is left out before the address is opened.
    """
    url = url.strip()
    if re.search(r"[\x00-\x20\x7f]", url):
        return "it has a space or a control character in it"
    try:
        parts = urlsplit(url)
        return "" if parts.hostname and (parts.port is None or parts.port) else "its host or port is missing or wrong"
    except ValueError:  # brackets left open, or a port that is no number
        return "its host or port is missing or wrong"


def corrections(c: dict[str, Any], quote: bool = True) -> list[str]:
    """What to correct in the settings that stops nothing, as sentences. Without `quote`, for a log, no name of yours."""
    older = str(c.get("claude_backend") or "")
    disagree = older and c.get("ai_provider") and ai.OLDER_NAMES.get(older, older) != c["ai_provider"]
    remove = f'claude_backend: not used, as ai_provider is "{c.get("ai_provider")}". Remove the claude_backend line'
    out = [remove] if disagree else []
    out += [
        f"{k}: nothing is sent to it, as {fault}. Correct the web address"
        for k in PRIVATE_URLS
        if c.get(k) and (fault := address_fault(str(c[k])))
    ]
    out += [
        f"watchlist: entry {i}{f' ({p["name"]})' if quote else ''} is skipped, as its careers_url is on a site whose "
        "terms ban automated reading. Give the company's own careers page, or move the entry to manual_check"
        for i, p in enumerate(c.get("watchlist") or [], 1)
        if sites.never_read(str(p["careers_url"]))
    ]
    return out


# How a job board's field, or an entry of yours, names each kind in employment_types, once plain() has read it.
KIND_WORDS = {
    "permanent": re.compile(r"\bperm(?:anent)?\b"),
    # Not the French "temps plein", which is full-time, or "temps partiel".
    "fixed-term": re.compile(r"\b(?:fixed ?term|temporary|temps?(?! (?:plein|complet|partiel)\b))\b"),
    # Not a smart contract, a "permanent contract", or work on contracts themselves.
    "contract": re.compile(
        r"(?<!smart )(?<!permanent )(?<!fixed term )\b(?:(?:sub)?contract\w*|freelanc\w*)\b(?! (?:lifecycle|manage))"
    ),
    "part-time": re.compile(r"\bpart ?time\b|\btemps partiel\b"),
    "internship": re.compile(r"\bintern(?:s|ships?)?\b"),
}
# What an entry can say beside a kind of employment and still be about nothing else: "no contract work of any kind".
FILLER = re.compile(
    r"\b(?:no|not|or|and|of|any|all|kinds?|types?|contracts?|work|roles?|jobs?|positions?|basis)\b|[\s|]+"
)
# What `employment` said before employment_types: the old default, and the old example's text.
OLD_EMPLOYMENT = (
    "permanent full-time only",
    "permanent full-time only, no contract, freelance, part-time or fixed-term",
)


@dataclass(frozen=True)
class Overlap:
    """Words of yours that go against `employment_types`. They still apply until you change them.

    `how` says what can be done: "remove" when init can offer to take the entry out, as it says nothing else, and
    "edit" when only you can change it. "unlisted" is `employment` accepting a kind the list leaves out, and "unset"
    is the same with no list in the file.
    """

    setting: str
    entry: str
    kind: str
    how: Literal["remove", "edit", "unlisted", "unset"]


def plain(field: str) -> str:
    """Words without their marks: "fulltime_permanent" and "['Part-Time']" lose them, and a choice is split by " | "."""
    parts = re.split(
        r"[,;/|&+]|\s[-\u2013\u2014]\s", field.lower()
    )  # kept apart: "Permanent, Contract" is two kinds, not one
    return " | ".join(" ".join(re.sub(r"[\W_]", " ", part).split()) for part in parts)


def kinds_named(words: str) -> set[str]:
    """The kinds in employment_types that plain() words name."""
    return {kind for kind, pattern in KIND_WORDS.items() if pattern.search(words)}


def overlaps(c: dict[str, Any]) -> list[Overlap]:
    """The entries of a checked config that go against its employment_types, for a person to settle."""
    accepted = c.get("employment_types", SETTINGS["employment_types"].default)
    found = []
    for setting in ("title_exclude", "core_title_exclude", "never"):
        entries = c.get(setting) or []
        for entry in [entries] if isinstance(entries, str) else entries:
            regex = entry.strip().lower().startswith("re:")
            words = plain(re.sub(r"\\[a-zA-Z]", " ", entry) if regex else entry)
            named = kinds_named(words)
            if kind := next((k for k in accepted if k in named), None):
                for pattern in (*KIND_WORDS.values(), FILLER):
                    words = pattern.sub("", words)
                found.append(Overlap(setting, entry, kind, "edit" if regex or words else "remove"))
    own = c.get("employment") or ""
    refused = re.compile(
        r"\b(?:no|not|never|without)\b[^.;]*", re.I
    )  # to the end of the clause: "no contract, freelance"
    offered = kinds_named(plain(refused.sub("", own)))
    unset = c.get("employment_unset", "employment_types" not in c)
    if not unset and (kind := _ruled_out(own, offered, kinds_named(plain(" ".join(refused.findall(own)))), accepted)):
        found.append(Overlap("employment", own, kind, "remove" if own in OLD_EMPLOYMENT else "edit"))
    if kind := next((k for k in KIND_WORDS if k in offered and k not in accepted), None):
        found.append(Overlap("employment", own, kind, "unset" if unset else "unlisted"))
    return found


def _ruled_out(own: str, offered: set[str], refused: set[str], accepted: list[str]) -> str | None:
    """The first kind you accept that your words in `employment` leave out: contract, for "permanent only"."""
    only = re.search(r"\bonly\b", own, re.I)
    for kind in accepted:
        if kind == "part-time":
            left_out = kind not in offered and re.search(r"\bfull[- ]?time\b", own, re.I) is not None
        else:
            left_out = kind not in offered and bool(offered - {"part-time"})
        if kind in refused or (only and left_out):
            return kind
    return None


def csv_file_problems(value: Any) -> list[str]:
    """What is wrong with tracker_csv_file: it must be a full path to a .csv file outside rolecrawl's own folder."""
    if not value or not isinstance(value, str):
        return []
    # Windows guesses ~name's folder from your own folder's parent, whether or not that user exists, so ~name is
    # never taken for a full path there. Elsewhere ~name is that user's folder, when the user exists.
    named = re.match(r"~[^/\\]", value) is not None
    try:
        path = Path(value) if named and sys.platform == "win32" else Path(value).expanduser()
    except RuntimeError:  # ~name for a user this system has not got: no full path
        path = Path(value)
    if not path.is_absolute():
        return [
            (
                "tracker_csv_file: give a full path, such as ~/Documents/roles.csv. "
                "A timed run starts in a folder you do not choose."
            )
        ]
    if path.suffix.lower() != ".csv":
        return ["tracker_csv_file: give a file name that ends in .csv, such as ~/Documents/roles.csv."]
    try:
        inside = files.own_folder(path)
    except (OSError, RuntimeError, ValueError):  # a link loop, a null byte: each run's export logs why it failed
        inside = False
    if inside:
        return [
            (
                "tracker_csv_file: this is inside rolecrawl's own folder, which holds only its code. "
                "Give a path outside it, such as ~/Documents/roles.csv."
            )
        ]
    return []


def with_defaults(raw: dict[str, Any]) -> dict[str, Any]:
    """The config with every missing optional setting at its default."""
    c = {k: (list(s.default) if isinstance(s.default, list) else s.default) for k, s in SETTINGS.items()}
    c.update(raw)
    if not c.get("first_name"):
        c["first_name"] = str(c.get("applicant_name") or "").split(" ")[0]
    return c


def expand(p: str) -> str:
    return str(Path(p).expanduser()) if p else ""


def vault_folder(text: str) -> str:
    """A folder inside the vault as Obsidian writes it, with / between folders and none at either end.

    On Windows a \\ is read as / too, so Jobs\\Tracker is Jobs/Tracker. Elsewhere a \\ stays a character of a
    folder's name, as it always has.
    """
    return (text.replace("\\", "/") if sys.platform == "win32" else text).strip("/")


def absolute_text(path: str) -> bool:
    """Whether a path as typed in a setting stands on its own: from / or ~, and on Windows from \\, a drive or a share.

    Never joined to another folder, as a relative one is. On Windows that is read from the text, the same on
    every Python, so C:cv.html and \\cv.html are kept as they are.
    """
    if path.startswith(("/", "~")):
        return True
    return sys.platform == "win32" and (path.startswith("\\") or bool(ntpath.splitdrive(path)[0]))


def tracker_folders(vault: str, tracker_folder: str) -> dict[str, Any]:
    """The folders of the tracker in a vault, by the names config() gives them."""
    folder = vault_folder(tracker_folder)
    tracker = Path(vault) / folder if folder else Path(vault)
    return {
        "tracker_dir": tracker,
        # Relative to the vault, for the tracker's filter and wiki links; no leading slash when the tracker is at the top.
        "roles_folder": f"{folder}/Roles" if folder else "Roles",
        "roles_dir": tracker / "Roles",
        "runs_dir": tracker / "Runs",
    }


def board_in(raw: dict[str, Any]) -> dict[str, Any]:
    """The vault and the tracker's folders alone, from settings as they were read, which can have a mistake elsewhere."""
    vault = expand(str(raw.get("vault") or ""))
    folder = keep_old_tracker(raw).get("tracker_folder", SETTINGS["tracker_folder"].default)
    return {"vault": vault} | tracker_folders(vault, str(folder))


def resolve(c: dict[str, Any]) -> dict[str, Any]:
    """Add the absolute paths the stages use."""
    for k in (
        "evidence_file",
        "vault",
        "master_cv",
        "documents_dir",
        "secrets_file",
        "prose_check",
        "tracker_csv_file",
    ):
        c[k] = expand(c[k])
    c |= tracker_folders(c["vault"], c["tracker_folder"])
    c["apps_dir"] = Path(c["documents_dir"]) if c["documents_dir"] else None
    c["master_cv_path"] = Path(c["master_cv"]) if c["master_cv"] else None
    return c


def load(raw: dict[str, Any], where: str = "config.toml", ref: dict[str, Any] | None = None) -> dict[str, Any]:
    """Check a config and return it with defaults and paths, or stop with every mistake listed."""
    found = problems(raw, ref)
    if found:
        # Built from setting names alone, never from the problems' text, which quotes the values.
        named = sorted({k for k in [*SETTINGS, *raw, *OLD] if any(p.startswith(f"{k}:") for p in found)})
        if any(k in OLD for k in raw):
            named.append("old setting names")
        more = f" and {len(named) - NAMED_IN_ALERT} more" if len(named) > NAMED_IN_ALERT else ""
        raise ConfigError(
            f"{where} needs fixing before the pipeline can run:\n"
            + "\n".join(f"  - {p}" for p in found)
            + f"\nEvery setting is described in {files.page('configuration.md')}.",
            summary=names.Reason(
                f"{where} needs fixing before the pipeline can run, in: {', '.join(named) or 'its settings'}. "
                f"Run {files.program()} init at a terminal to see what is wrong with each.",
                f"Your last change to config.toml has a mistake, in: {', '.join(named[:NAMED_IN_ALERT]) or 'its settings'}{more}. "
                f"No run starts until it is right. {files.program()} init says what is wrong.",
            ),
        )
    c = resolve(with_defaults(keep_old_tracker(raw)))
    # Until the file has employment_types, its own words on employment go to Claude alone (review.employment_terms).
    c["employment_unset"] = "employment_types" not in raw
    # Which of LOOK the file has: with none, a master CV with styles of its own prints as it always did.
    c["look_set"] = tuple(k for k in LOOK if k in raw)
    return c


# The tracker folder's default before version 5, from the project's old name.
OLD_TRACKER_FOLDER = "Job Scout"


def keep_old_tracker(raw: dict[str, Any]) -> dict[str, Any]:
    """Keep the tracker where it is for a config that relied on the old default and already has a tracker there."""
    vault = raw.get("vault")
    if "tracker_folder" not in raw and vault and (Path(str(vault)).expanduser() / OLD_TRACKER_FOLDER).is_dir():
        return raw | {"tracker_folder": OLD_TRACKER_FOLDER}
    return raw


# ---------- writing config.toml and its schema ----------


def sentence(text: str) -> str:
    """A help fragment as a sentence: a capital first letter and a full stop."""
    text = text.strip()
    return (text[:1].upper() + text[1:] + ("" if text.endswith((".", "?", "!")) else ".")) if text else ""


def comment(text: str) -> list[str]:
    """Text as TOML comment lines. A web address is never cut, so that it can be opened or copied from the file."""
    return [f"# {line}" for line in textwrap.wrap(text, 98, break_long_words=False, break_on_hyphens=False)]


def to_toml(c: dict[str, Any], schema: str = "") -> str:
    """A config as config.toml, with a comment above every setting.

    Settings the config doesn't set are written commented out at their default, so the file
    shows every option without fixing defaults that a later version may improve. Anything
    that isn't a setting is kept at the end, where the next check will point it out.
    """
    lines = [f"#:schema {schema}", ""] if schema else []
    lines += [
        "# Settings for rolecrawl. Edit freely: every run checks this file first and says what",
        "# to fix. A line starting with # is a comment; remove the # in front of a setting to change it",
        "# from its default. Each setting is explained here:",
        f"# {ui.PAGES}configuration.md",
    ]
    for k, s in SETTINGS.items():
        if k in SECTIONS:
            heading, note = SECTIONS[k]
            lines += ["", "", f"# ---- {heading} ----"] + (["", *comment(note)] if note else [])
        lines += ["", *comment(sentence(s.help))]
        if k in c:
            lines.append(f"{k} = {files.toml_value(c[k])}")
        else:
            default = "" if s.default is REQUIRED else s.default
            lines += [f"# {line}" for line in f"{k} = {files.toml_value(default)}".splitlines()]
    extra = {k: v for k, v in c.items() if k not in SETTINGS and not k.startswith("_")}
    if extra:
        lines += ["", "", "# ---- Not settings: the next check will name these ----", ""]
        lines += [f"{files.toml_key(k)} = {files.toml_value(v)}" for k, v in extra.items()]
    return "\n".join(lines) + "\n"


def _section_of(key: str) -> str:
    """The setting that starts key's group in config.toml (a key of SECTIONS)."""
    group = ""
    for k in SETTINGS:
        group = k if k in SECTIONS else group
        if k == key:
            return group
    return ""


EARLIER_HEADINGS = {"strengths": "How Claude reviews"}  # of a group, in a config.toml that an older version wrote


def _headings(group: str) -> list[str]:
    """The line that starts a group in config.toml, and the one an older version wrote for it."""
    names = (SECTIONS[group][0], EARLIER_HEADINGS.get(group))
    return [f"# ---- {name} ----" for name in names if name]


def _heading(group: str) -> list[str]:
    heading, note = SECTIONS[group]
    return ["", "", f"# ---- {heading} ----"] + (["", *comment(note)] if note else [])


def place(lines: list[str], key: str, new: list[str]) -> bool:
    """Put a setting the file has no line for into its own group, in the order to_toml writes, with
    the comment to_toml gives it, so a file written by an older version reads like a new one.

    It goes after the nearest setting before it in the same group, or else before the nearest one
    after it; in an empty group, under the heading; with no group yet, as a new group in its place.
    Returns False for a key that isn't a setting, which the caller then adds at the end.
    """
    if key not in SETTINGS:
        return False
    block = ["", *comment(sentence(SETTINGS[key].help)), *new]
    names = list(SETTINGS)
    group = _section_of(key)
    same = [k for k in names if _section_of(k) == group]
    before, after = same[: same.index(key)], same[same.index(key) + 1 :]
    for k in reversed(before):
        if found := files.setting_lines(lines, k):
            lines[found[1] : found[1]] = block
            return True
    for k in after:
        if found := files.setting_lines(lines, k):
            i = found[0]
            while i > 0 and lines[i - 1].startswith("#"):  # up to the start of its own comment
                i -= 1
            lines[i:i] = [*block[1:], ""] if i > 0 and not lines[i - 1].strip() else [*block, ""]
            return True
    if heading := next(
        (h for h in _headings(group) if h in lines), ""
    ):  # the group is there but has none of its settings: under its heading and note
        i = lines.index(heading) + 1
        if i < len(lines) and not lines[i].strip() and SECTIONS[group][1]:
            i += 1
            while i < len(lines) and lines[i].startswith("#") and not lines[i].startswith("# ----"):
                i += 1
        lines[i:i] = block
        return True
    later = [h for g in list(SECTIONS)[list(SECTIONS).index(group) + 1 :] for h in _headings(g)]
    later.append("# ---- Not settings: the next check will name these ----")
    i = next((lines.index(h) for h in later if h in lines), len(lines))
    while i > 0 and not lines[i - 1].strip():
        i -= 1
    lines[i:i] = _heading(group) + block
    return True


def _schema_of(key: str, s: Setting) -> dict[str, Any]:
    text = {"type": "string"}
    rule = {
        "type": "object",
        "properties": {
            "words": {"type": "array", "items": text, "description": "A word list that the rule looks for."},
            "pattern": {"type": "string", "description": "A regular expression, instead of words."},
            "message": {"type": "string", "description": "What the check says when the rule is broken."},
            "level": {"enum": ["fail", "warn"], "description": "warn: a warning to reread, not a failure."},
            "skip_if_gap": {"type": "boolean", "description": "Allow it in a sentence that admits a gap."},
            "unless": {"type": "string", "description": "A regular expression that excuses the sentence."},
            "in": {"enum": ["CV", "Cover letter"], "description": "Check one document only (doc_bans)."},
        },
        "required": ["message"],
        "additionalProperties": False,
    }
    url = "careers_url" if key == "watchlist" else "url"
    kinds: dict[str, dict[str, Any]] = {
        "text": text,
        "path": text,
        "number": {"type": "integer", "minimum": 0},
        "choice": {"enum": list(s.choices)},
        "size": {"enum": list(SIZES)},
        "colour": {"type": "string", "pattern": f"^({COLOUR.pattern})?$"},
        "list": {"type": "array", "items": {"enum": list(s.choices)} if s.choices else text},
        "words": {"type": "array", "items": text},
        "times": {"type": "array", "items": {"type": "string", "pattern": "^([01][0-9]|2[0-3]):[0-5][0-9]$"}},
        "days": {"anyOf": [{"enum": ["daily", "weekdays"]}, {"type": "array", "items": {"enum": DAYS}}]},
        "rules": {"type": "array", "items": rule},
        "places": {
            "type": "array",
            "items": {"type": "object", "properties": {"name": text, url: text}, "required": ["name", url]},
        },
        "money": {"type": "object", "additionalProperties": {"type": "number", "exclusiveMinimum": 0}},
    }
    out = dict(kinds[s.kind]) | {"description": sentence(s.help)}
    if key == "office_days_max":
        out |= {"minimum": 1, "maximum": 5}
    if s.default is not REQUIRED:
        out["default"] = s.default
    return out


def schema() -> dict[str, Any]:
    """A JSON Schema for config.toml, so editors can complete settings and explain them on hover."""
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "rolecrawl settings (config.toml)",
        "type": "object",
        "properties": {k: _schema_of(k, s) for k, s in SETTINGS.items()},
        "required": [k for k, s in SETTINGS.items() if s.default is REQUIRED],
        "additionalProperties": False,
    }


# ---------- upgrading an older config ----------


def tracker_from_old_names(c: dict[str, Any]) -> list[str]:
    """roles_folder and runs_folder, together or alone, as tracker_folder."""
    notes: list[str] = []
    if "roles_folder" in c:
        roles = vault_folder(c.pop("roles_folder"))
        runs = vault_folder(c.pop("runs_folder", ""))
        parent, _, last = roles.rpartition("/")
        if last != "Roles":
            # The tracker now always reads <tracker_folder>/Roles. Pointing it anywhere else would leave every
            # existing role behind, with no error, so stop and say what to rename instead.
            raise ConfigError(
                f"Your role notes are in '{roles}', but the tracker now expects a folder called Roles. "
                f"Rename that folder to '{parent + '/' if parent else ''}Roles' in Obsidian (so links update), "
                f"change roles_folder in your config to match, then run {files.program()} init again."
            )
        c["tracker_folder"] = parent
        notes.append(f"roles_folder and runs_folder are now tracker_folder ('{parent}', with Roles/ and Runs/ in it)")
        if runs and runs.rsplit("/", 1)[0] != parent:
            notes.append(f"runs_folder was {runs!r}: run notes now go in '{parent}/Runs'")
    if "runs_folder" in c:  # on its own: its parent is the tracker only if the roles are there and nowhere it looks now
        runs = vault_folder(c.pop("runs_folder"))
        parent, _, last = runs.rpartition("/")
        tracker = keep_old_tracker(c).get("tracker_folder", SETTINGS["tracker_folder"].default)
        vault = Path(str(c.get("vault") or "")).expanduser()
        if c.get("vault") and "tracker_folder" not in c and not vault.is_dir():
            raise ConfigError(
                f"runs_folder in your config is an old setting, and which folder replaces it depends on where your "
                f"roles are. They are looked for in your vault, {vault}, which is not there. Connect or sync it, or "
                f"correct vault, then run {files.program()} init again."
            )
        beside = bool(c.get("vault")) and (vault / parent / "Roles").is_dir()
        if last == "Runs" and "tracker_folder" not in c and beside and not (vault / tracker / "Roles").is_dir():
            c["tracker_folder"] = parent
            notes.append(f"runs_folder is now tracker_folder ('{parent}', with Roles/ and Runs/ in it)")
        else:
            notes.append(f"runs_folder was {runs!r}: run notes now go in '{tracker}/Runs' (tracker_folder)")
    return notes


def documents_from_old_names(c: dict[str, Any]) -> list[str]:
    """career_dir and applications_folder, together or alone, as documents_dir."""
    notes: list[str] = []
    if "career_dir" in c:
        # Only "/": without its "\", C:\ would become C:, which Windows reads as a relative path.
        career = c.pop("career_dir").rstrip("/")
        apps = c.pop("applications_folder", "Applications")
        c["documents_dir"] = f"{career}/{apps}"
        mcv = c.get("master_cv", "")
        if mcv and not absolute_text(mcv):
            c["master_cv"] = f"{career}/{mcv}"
        notes.append(f"career_dir and applications_folder are now documents_dir ('{c['documents_dir']}')")
    if "applications_folder" in c:  # on its own
        apps = c.pop("applications_folder")
        if "documents_dir" not in c and absolute_text(apps):
            c["documents_dir"] = apps
            notes.append(f"applications_folder is now documents_dir ('{apps}')")
        elif "documents_dir" in c:
            notes.append("applications_folder is gone: documents_dir already says where documents go")
        else:
            notes.append(
                f"applications_folder was {apps!r}, inside a career_dir the file never names: to keep documents "
                "there, set documents_dir to its full path. Without it they go in each role's folder"
            )
    return notes


def upgrade(old: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """An older config in today's form, and a line for each change made.

    Regular expressions are kept exactly, as `re:` entries, so your filters match what they did. A setting the
    old file never had stays unset: init asks for it, or its default applies.
    """
    c = dict(old)
    notes = []
    for k in ("roles_folder", "runs_folder", "career_dir", "applications_folder"):
        if not isinstance(c.get(k, ""), str):
            raise ConfigError(
                f"{k} in your config must be text in quotes. Correct it, then run {files.program()} init again."
            )

    def regex_list(v: Any) -> Any:
        return [f"re:{v}"] if isinstance(v, str) and v else (v or [])

    for was, now in RENAMED.items():
        if was in c:
            v = c.pop(was)
            c[now] = regex_list(v) if now != "salary_floor" else v
            notes.append(f"{was} is now {now}")
    for k in ("title_exclude", "core_title_exclude", "advert_must_mention"):
        if isinstance(c.get(k), str):
            c[k] = regex_list(c[k])
            notes.append(f"{k} is now a word list (your pattern is kept as a re: entry)")
    if "fx_to_gbp" in c:
        c.pop("fx_to_gbp")
        notes.append("fx_to_gbp is replaced by built-in rates (override them with fx_to_usd)")
    notes += tracker_from_old_names(c) + documents_from_old_names(c)
    return c, notes


def plain_titles(job_titles: Any) -> list[str]:
    """The job titles that are plain words, so a job site can be asked for them as they are.

    A `re:` entry that is only words with | between them counts as those words. Any other pattern, a * or an
    " or " is left out: a job site would search for the signs themselves.
    """
    if isinstance(job_titles, str):
        job_titles = [job_titles]
    out: list[str] = []
    for entry in job_titles if isinstance(job_titles, list) else []:  # anything else is a mistake problems() names
        text = str(entry).strip()
        if text.lower().startswith("re:"):
            words = text[3:].split("|") if re.fullmatch(r"[\w |-]+", text[3:]) else []
        else:
            words = [text] if re.fullmatch(r"[\w .+#/&-]+", text) and not re.search(r"\sor\s", text, re.I) else []
        out += [w.strip() for w in words if w.strip()]
    return list(dict.fromkeys(out))


def order(c: dict[str, Any]) -> dict[str, Any]:
    """Settings in the documented order, notes (keys starting _) and unknown keys after."""
    known = {k: c[k] for k in SETTINGS if k in c}
    return known | {k: v for k, v in c.items() if k not in known}
