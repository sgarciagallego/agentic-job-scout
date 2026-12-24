#!/usr/bin/env python3
"""Set up rolecrawl in a few minutes.

Asks a few plain questions (press Enter to take the default in brackets), then:

1. checks what's installed (Python, Claude Code or the API key, and the optional tools);
2. writes ~/.config/rolecrawl/config.toml with your answers, a comment on every setting;
3. creates your folders and an Evidence.md to fill in, if you don't have one, or starts it from your CV (--from);
4. optionally schedules the runs (see schedule.py).

Run it again at any time to check the setup. On an existing config.toml it checks every
setting and asks for anything missing, changing only those lines, so your own comments stay.
A config.json from an older version is moved into config.toml, and kept as a backup. It
never overwrites an Evidence.md.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

from . import (
    ai,
    ai_claude_code,
    ai_program,
    answers,
    binned,
    calibrate,
    common,
    cv,
    draft,
    files,
    headings,
    names,
    places,
    properties,
    publish,
    relocate,
    rename,
    render,
    research,
    restructure,
    roles,
    schedule,
    settings,
    theme,
    tracker,
    ui,
)
from .common import LEGACY_CONFIG, ROOT

SCHEMA = (files.SHIPPED / "config.schema.json").as_uri()  # for editors: see docs/customising.md


COMMAS = "Separate several with commas."
STRENGTHS_HINT = (
    "Three to six things you can show proof of, such as designing APIs, data pipelines in Python or test automation. "
    + COMMAS
)
SEARCH_HINT = "What job feeds and search sites search for, in plain words. " + COMMAS

# How to install each program rolecrawl can use, by system. Every message that
# says how to install one reads it from here, through hint().
HINTS: dict[str, dict[str, str]] = {
    "linux": {
        "browser": "sudo dnf install chromium, or sudo apt install chromium; on Ubuntu, Google Chrome from "
        "https://www.google.com/chrome/",
        "poppler": "sudo dnf install poppler-utils, or sudo apt install poppler-utils",
        "node": "sudo dnf install nodejs, or sudo apt install nodejs",
        "git": "sudo dnf install git, or sudo apt install git",
    },
    "darwin": {
        "browser": "brew install --cask google-chrome, or download Chrome from https://www.google.com/chrome/",
        "poppler": "brew install poppler",
        "node": "brew install node",
        "git": "xcode-select --install, or brew install git",
    },
    "win32": {
        "browser": "winget install Google.Chrome",
        "poppler": "conda install -c conda-forge poppler, or scoop install poppler",
        "node": "winget install OpenJS.NodeJS.LTS",
        "git": "winget install Git.Git",
    },
}


def hint(program: str) -> str:
    """How to install `program` (a key of HINTS' rows) on this system."""
    return HINTS[render.system()][program]


def ask(question: str, default: str, use_defaults: bool, note: str = "", hint: str = "") -> str:
    """Your answer, or `default` on Enter (or with --defaults). `note` shows instead of an empty default,
    and `hint` (examples, rules) on a dim line above the question, so the question itself stays short."""
    if use_defaults:
        return default
    # Asked again, as the answer before was refused, a question offers its own default.
    offered = default if question in ASKED else KEPT.get(question, default)
    ASKED.add(question)
    answer = ui.ask(question, offered, note, hint)
    if offered and answer.casefold() in ui.YES and answer != offered:  # yes, the one in brackets
        ui.say(f"Read as {offered}.", indent="  ")
        answer = offered
    return answer


# The answers typed so far, by question, and the questions asked in this setup. Each answer is saved in STOPPED_FILE
# once it is read, so a setup that ends halfway, however it ends, offers it as its question's default the next time.
KEPT: dict[str, str] = {}
ASKED: set[str] = set()
STOPPED_FILE = "init_answers.json"


@contextlib.contextmanager
def keeping_answers(d: bool) -> Iterator[None]:
    """Offer the answers of a setup that was stopped halfway, and say that this one's are kept when it is.

    config.toml is not written until every question is answered: a file with half the settings would be taken for a
    finished one. Once it is written, the saved answers go (forget_answers).
    """
    KEPT.clear()
    ASKED.clear()
    if not d and (before := stopped_answers()):
        KEPT.update(before)
        ui.hint("Your answers from the setup you stopped are the defaults below: press Enter to keep each.")
    try:
        yield
    except BaseException:  # Ctrl+C, a folder that cannot be written to, or a fault in setup itself
        if ASKED:
            say_kept()
        raise
    forget_answers()


def stopped_answers() -> dict[str, str]:
    """The answers a stopped setup saved, or none when there are none or the file is damaged."""
    try:
        saved = common.load_state(STOPPED_FILE, {})
    except (OSError, ValueError):
        return {}
    return {str(q): str(a) for q, a in saved.items() if a} if isinstance(saved, dict) else {}


def keep_answer(question: str, answer: str, default: str) -> None:
    """Save an answer at once: when the terminal is closed, setup ends with no time to do it.

    The default is not kept. It can change with an earlier answer, as the currency does with the country.
    """
    before = KEPT.pop(question, None)
    if answer != default:
        KEPT[question] = answer
    if KEPT.get(question) != before:
        save_answers()


def save_answers() -> str:
    """Save the answers so far, readable only by you. Why that failed, or "": it never stops a question."""
    try:
        # STOPPED_FILE, as a literal for the test of shared files
        common.save_state("init_answers.json", KEPT, private=True)
    except OSError as e:
        return e.strerror or type(e).__name__
    return ""


def forget_answers() -> None:
    """Take the saved answers away, once config.toml holds them or needed none."""
    KEPT.clear()
    ASKED.clear()
    with contextlib.suppress(OSError):  # the settings are written, so a file left here does no harm
        common.saved(STOPPED_FILE).unlink(missing_ok=True)


def say_kept() -> None:
    """Say that setup ended before any settings were written, and whether the answers typed so far are kept."""
    print(file=sys.stderr)
    if not KEPT:
        ui.say("No settings were written.")
    elif why := save_answers():  # once more: a disk that was full at an answer may have room now
        ui.warn(f"Your answers could not be kept ({why}), and no settings were written")
    else:
        ui.say(f"No settings were written. Your answers are kept: run {files.program()} init again to carry on.")


def ask_until_read[T](
    question: str,
    default: str,
    use_defaults: bool,
    read: Callable[[str], T],
    note: str = "",
    hint: str = "",
    told: Callable[[str, T], str] = answers.told,
) -> T:
    """What `read` makes of your answer. One it refuses is asked again, after the reason it gives.

    `told` gives the line that says what was understood, when that is not simply what you typed. A default that `read`
    refuses, taken with --defaults, stops setup: nobody is there to ask.
    """
    while True:
        try:
            answer = ask(question, default, use_defaults, note, hint)
            value = read(answer)
        except ValueError as e:
            if use_defaults:
                sys.exit(str(e))
            ui.warn(str(e))
            continue
        if not use_defaults:
            keep_answer(question, answer, default)
            if answer != default and (understood := told(answer, value)):
                ui.say(understood, indent="  ")
        return value


def yes(question: str, use_defaults: bool, default: bool = False) -> bool:
    return default if use_defaults else ui.confirm(question, default)


def check_ai(cfg: Mapping[str, Any], row: ai.Provider, line: Callable[[bool, str, str], None]) -> list[str]:
    """What an AI needs and does not find here, printing a line for each part."""
    problems = []
    if row.program:
        found = f"{row.program_name} ({row.program})"
        # Found as each call finds it, so setup never passes a claude.cmd that a call would refuse.
        try:
            ai_program.find(row)
            line(True, found, "")
        except ai.Failed as e:
            line(False, found, e.detail)
            problems.append(row.program_name)
        # Claude Code is never given a key, so say how one would be used.
        if row.name == "claude-code" and ai_claude_code.key_unused(cfg):
            ui.warn(ai_claude_code.KEY_UNUSED)
    if row.name == "anthropic":
        try:
            import anthropic  # noqa: F401

            sdk = True
        except ImportError:
            sdk = False
        fix = "python3 -m venv .venv && .venv/bin/pip install -e '.[api]', then run .venv/bin/python rolecrawl init"
        line(sdk, "anthropic SDK", fix)
        if not sdk:
            problems.append("the anthropic SDK")
    if row.keys and not row.key_optional:
        fix = f"make one at {row.key_page}, then put {row.keys[0]}=... in {ui.short(files.env_file())} (chmod 600)"
        line(any(os.environ.get(name) for name in row.keys), " or ".join(row.keys), fix)
    return problems


def check_tools(cfg: dict[str, Any]) -> list[str]:
    """Problems that stop the pipeline, printing a line for each tool checked."""
    problems = []

    def line(ok: bool, text: str, fix: str = "", optional: bool = False) -> None:
        if ok:
            ui.ok(text)
        elif optional:
            ui.warn(text, fix)
        else:
            ui.fail(text, fix)

    py_ok = sys.version_info >= (3, 12)
    line(py_ok, f"Python {sys.version.split()[0]}", "Python 3.12 or later is needed")
    if not py_ok:
        problems.append("Python 3.12 or later")
    for name in dict.fromkeys(ai.named(cfg, step)[1] for step in ai.STEPS):
        problems += check_ai(cfg, ai.PROVIDERS[name], line)
    tools = [
        (
            "pdftotext",
            f"the text checks in {files.program()} check, which read the HTML without it ({hint('poppler')})",
        ),
        ("node", f"the cover letter prose check ({hint('node')})"),
    ]
    if render.system() == "linux":  # desktop alerts and systemd are Linux's alone
        tools[1:1] = [("notify-send", "desktop alerts (libnotify)")]
        tools.append(("systemctl", f"scheduled runs (cron works too: see {files.program()} schedule)"))
    for tool, why in tools:
        line(shutil.which(tool) is not None, f"{tool} (optional)", f"needed only for {why}", optional=True)
    fix = f"it prints drafted CVs and letters to PDF: install one ({hint('browser')})"
    try:
        render.browser()
        printer = True
    except render.RenderError as e:
        printer = False
        fix = str(e) if os.environ.get("CHROME_PATH") else fix  # a mistyped CHROME_PATH, said as it is
    names = "Chromium or Chrome" if render.system() == "linux" else "Chrome, Chromium or Edge"
    line(printer, f"{names} (for drafting)", fix, optional=True)
    return problems


def check_own_files() -> list[str]:
    """List your own copies of shipped files, any mistakes in your prompts, and any old prompt. Returns the problems.

    A copy of the old research-deep.md matches no shipped file, so it is named on its own and left where it is.
    """
    mine = files.overrides()
    old_prompt = (files.user_dir() / research.OLD_DEEP_PROMPT).is_file()
    if not (mine or old_prompt):
        return []
    ui.heading(f"Your own copies, in {ui.short(files.user_dir())}")
    problems = []
    for rel in mine:
        found = files.prompt_problems(Path(rel).stem) if rel.startswith("prompts/") else []
        if found:
            ui.fail(rel, "; ".join(found))
        else:
            ui.ok(rel)
        problems += found
    if old_prompt:
        research.warn_old_prompt()
    return problems


def build_config(example: dict[str, Any], given: dict[str, Any], own: dict[str, Any] | None = None) -> dict[str, Any]:
    """config.example.toml with the answers filled in, and the answers in your own words."""
    c = dict(example) | (own or {})
    titles = given["titles"]
    c.update(
        applicant_name=given["name"],
        first_name=answers.first_name(given["name"]),
        candidate=given["candidate"],
        field=given["field"],
        country=given["country"],
        currency=given["currency"],
        salary_floor=given["floor"],
        job_titles=titles,
        search_terms=searches(titles) or titles,
        strengths=given["strengths"],
        evidence_file=given["evidence_file"],
        master_cv=given["master_cv"],
        documents_dir=given["documents_dir"],
        vault=given["notes_dir"],
        tracker_folder=given["tracker_folder"],
        run_days=given["days"],
        run_times=given["times"],
        ai_provider=ai.OLDER_NAMES.get(given["backend"], given["backend"]),
    )
    return c


# The questions only you can answer, as (setting, question). Empty answers are fine: each one
# just leaves that part out of your letters.
# (setting, question, hint): the question short, the hint the examples and rules shown above it.
OWN_WORDS = [
    (
        "elevator_pitch",
        "How would you introduce yourself to someone you've just met?",
        "Two or three sentences, as you'd say them. Your letters are written to sound like this.",
    ),
    ("personal_values", "What matters to you in work?", "Such as honesty or a mission you believe in. " + COMMAS),
    ("personal_interests", "What do you enjoy outside work?", "Things you'd happily talk about. " + COMMAS),
    (
        "right_to_work",
        "What's your right to work, as your CV should state it?",
        "Such as: Full right to work in the country, no sponsorship needed. Leave your nationality out.",
    ),
]


def calls_a_day(d: bool) -> int:
    """max_calls_per_day: the right number depends on your Claude plan and your other use of it, so it is asked."""
    return ask_until_read(
        "How many calls to Claude a day, at most?",
        str(settings.SETTINGS["max_calls_per_day"].default),
        d,
        answers.calls,
        hint=(
            "A brake on a fault or a flood of cards, on either way of reaching Claude. A full run makes about "
            "110 calls and a draft up to 14. 0 means no limit."
        ),
    )


def in_your_own_words(d: bool, only: set[str] | None = None) -> dict[str, Any]:
    """Ask the questions only you can answer, as settings; `only` limits them to those settings."""
    ui.heading("In your own words")
    ui.hint(
        "These make your cover letters sound like you, and let Claude find what you share with a company. "
        "Write them as you'd say them; Enter skips any of them."
    )
    out: dict[str, Any] = {}
    for setting, question, hint in OWN_WORDS:
        if only is None or setting in only:
            read: Callable[[str], Any] = answers.some_or_none if setting.startswith("personal_") else answers.optional
            out[setting] = ask_until_read(question, "", d, read, "optional", hint)
    return out


NEAR = (
    "Only adverts that name one of these pass, so add nearby towns, and every name a city goes by, such as Munich, "
    f"München. {COMMAS}"
)
OFFICE_DAYS = "A number from 1 to 5. A hybrid advert that asks for more is dropped."
WORK_SETUPS = ("remote", "hybrid", "on-site")
OFFICE = {"hybrid", "on-site"}  # the ones that need a place you could get to
KINDS = settings.SETTINGS["employment_types"].choices


def _kinds(answer: str) -> list[str]:
    """The kinds of employment, with a kind of contract among them."""
    if (kinds := answers.options(answer, KINDS)) == ["part-time"]:
        raise ValueError("Part-time says the hours. Pick the kind of contract too, such as 1, 4.")
    return kinds


def employment_types(d: bool) -> list[str]:
    """Ask which kinds of employment you'd take, until the answer names a kind of contract."""
    hint = (
        "1 permanent    2 fixed-term    3 contract    4 part-time    5 internship    Pick one or more, such as 1, 3. "
    )
    hint += "Contract is freelance or by the day. Fixed-term is an employee until an end date, whatever it is called."
    return ask_until_read("Which kinds of employment would you take?", "1", d, _kinds, hint=hint)


def lacks_where(raw: dict[str, Any]) -> bool:
    """Whether config.toml lacks one of the settings that where_you_work asks for."""
    needed = {"home", "work_setup", "employment_types"}
    if OFFICE & set(raw.get("work_setup") or []):
        needed |= {"commutable", "office_days_max"}
    return bool(needed - set(raw))


def where_you_work(d: bool, have: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ask how and where you'd work. A setting in `have`, what config.toml holds, is never asked for."""
    have = have or {}
    ui.heading("How and where you'd work")
    out: dict[str, Any] = {}
    home = have.get("home") or ""
    if "home" not in have:
        out["home"] = home = ask_until_read("Which town or area do you live in?", "", d, answers.town, "optional")
    setup = have.get("work_setup") or ["remote"]
    if "work_setup" not in have:
        hint = "1 remote    2 hybrid    3 on-site    Pick one or more, such as 1, 2."
        setup = ask_until_read(
            "Which ways of working would you take?", "1", d, lambda a: answers.options(a, WORK_SETUPS), hint=hint
        )
        out["work_setup"] = setup
    # Someone remote has an empty list, which is no answer once they have just said they would go to an office.
    placed = have.get("commutable") if "work_setup" in out else "commutable" in have
    if OFFICE & set(setup) and not placed:
        if d and not home:
            sys.exit(
                f"{' and '.join(sorted(OFFICE & set(setup))).capitalize()} roles need a place you could get "
                f'to. Add commutable to {ui.short(common.config_path())}, such as commutable = ["Leeds"], or run '
                f"{files.program()} init without --defaults to be asked."
            )
        question = "Which places could you get to for office days?"
        out["commutable"] = ask_until_read(question, answers.nearby(home), d, answers.towns, hint=NEAR)
        if wide := answers.reach(out["commutable"]):
            ui.say(wide, indent="  ")
    if "hybrid" in setup and "office_days_max" not in have:
        out["office_days_max"] = ask_until_read(
            "At most, how many office days a week for a hybrid role?", "2", d, answers.office_days, hint=OFFICE_DAYS
        )
    if "employment_types" not in have:
        out["employment_types"] = employment_types(d)
    return out


def offer_overlaps(raw: dict[str, Any], d: bool) -> dict[str, Any]:
    """Name each entry that leaves out employment you accept, and offer to take it out. Without a yes it stays.

    Returns the settings changed. Call it on settings with no mistakes in them.
    """
    changes: dict[str, Any] = {}
    found = settings.overlaps(raw)
    if found:
        ui.heading("Employment you accept")
    for o in found:
        ui.warn(common.overlap_text(o))
        if o.how != "remove":
            hint = common.overlap_hint(o)
            ui.hint(f"{hint[0].upper()}{hint[1:]}.")
        elif d:
            ui.hint(f"It stays. Run {files.program()} init without --defaults to be asked about it.")
        elif yes(f"Take it out of {o.setting}?", d, default=True):
            now = changes.get(o.setting, raw[o.setting])
            changes[o.setting] = (
                [e for e in now if e != o.entry]
                if isinstance(now, list)
                else type(settings.SETTINGS[o.setting].default)()
            )
    return changes


def searches(titles: list[str]) -> list[str]:
    """What job sites are asked for, from the job titles: without a *, which a site would search for, and "a or b" as two."""
    plain = [part.replace("*", "") for title in titles for part in re.split(r"\s+or\s+", title, flags=re.I)]
    return settings.plain_titles(plain)


def _claims(tools: list[str]) -> list[dict[str, Any]]:
    """Tools you've only tried, as claim rules: a sentence that says you haven't used one may still name it."""
    return [
        # Not \b, which finds no edge after the last sign of C++ or before the dot of .NET.
        {
            "pattern": rf"(?<!\w){re.escape(t)}(?!\w)",
            "message": f"claims {t}, which you've only tried",
            "skip_if_gap": True,
        }
        for t in tools
    ]


def _bans(words: list[str]) -> list[dict[str, Any]]:
    return [{"pattern": re.escape(w), "message": f"contains {w}"} for w in words]


def _watchlist(answer: str) -> list[dict[str, str]]:
    """The companies to check, once each has its careers page: one given by name alone is asked about."""
    out = answers.companies(answer)
    for company in out:
        if not company["careers_url"]:
            company["careers_url"] = ask_until_read(
                f"What's the careers page of {company['name']}?",
                "",
                False,
                lambda typed: typed and answers.page(typed),
                "optional",
                hint="On its own site, such as https://acme.com/careers. LinkedIn and Indeed are never read. Enter leaves "
                "this company out.",
                told=lambda *_: "",  # said with the rest of the list
            )
    return [company for company in out if company["careers_url"]]


# The rest of what only you can answer, as (setting, heading, question, how to read the answer).
# Lists of rules and companies are added to what's there; the rest replace it.
# (setting, heading, question, hint, how the answer is read). Lists get "Separate several with commas."
YOUR_RULES: list[tuple[str, str, str, str, Any]] = [
    (
        "off_stack_must_haves",
        "Your skills",
        "Which skills are you missing?",
        "Optional. An advert that requires one is a hard gap. Such as Java or Kubernetes.",
        answers.names_or_none,
    ),
    (
        "adjacent_stack",
        "Your skills",
        "Which tools could you pick up quickly?",
        "Ones close to what you know, so an advert requiring one is only a soft gap.",
        answers.some_or_none,
    ),
    (
        "outside_field",
        "Your skills",
        "Which disciplines are outside your field?",
        "Such as embedded for a web developer, or front end for a data engineer.",
        answers.some_or_none,
    ),
    (
        "never",
        "Roles to leave out",
        "Which kinds of role should always be left out?",
        "Such as gambling or defence.",
        answers.some_or_none,
    ),
    (
        "employment",
        "Roles to leave out",
        "Is there anything else about employment terms?",
        "Optional, in words, such as at least 30 hours a week or a lowest day rate.",
        answers.optional,
    ),
    (
        "title_exclude",
        "Roles to leave out",
        "Which words in a job title rule it out?",
        "Such as intern or lead.",
        answers.names_or_none,
    ),
    (
        "claim_rules",
        "Your CV and letters",
        "Which tools have you only tried?",
        "Your CV and letters will never claim experience with them.",
        answers.names_or_none,
    ),
    (
        "doc_bans",
        "Your CV and letters",
        "What must your CV and letters never contain?",
        "Words or punctuation.",
        answers.banned,
    ),
    (
        "locale",
        "Your CV and letters",
        "Which language and spelling should your letters use?",
        "Such as en-GB or en-US.",
        answers.locale,
    ),
    (
        "writing_guides",
        "Your CV and letters",
        "Which files say how you write?",
        "A voice profile, samples of your writing or your own rules, as paths. Every draft follows them.",
        answers.existing_files,
    ),
    (
        "watchlist",
        "Companies to watch",
        "Which companies should every run check?",
        "A name and careers page for each, such as Acme https://acme.com/careers.",
        _watchlist,
    ),
]
# The lists an answer is added to, and what makes entries of the answer read.
ADDED: dict[str, Callable[[Any], list[dict[str, Any]]]] = {"claim_rules": _claims, "doc_bans": _bans, "watchlist": list}


def your_rules(d: bool, start: dict[str, Any], only: set[str] | None = None) -> dict[str, Any]:
    """Ask the rest of what only you can answer; `start` gives the defaults shown. Enter keeps them."""
    out: dict[str, Any] = {}
    heading = ""
    for setting, group, question, hint, read in YOUR_RULES:
        if only is not None and setting not in only:
            continue
        if group != heading:
            heading = group
            ui.heading(group)
        current = start.get(setting, settings.SETTINGS[setting].default)
        reader = partial(answers.locale, home=str(current)) if setting == "locale" else read  # home: whose English

        def checked(answer: str, name: str = setting, read: Callable[[str], Any] = reader) -> Any:
            value = read(answer)
            answers.setting(name, ADDED[name](value) if name in ADDED else value)
            return value

        if setting in ADDED:
            new = ask_until_read(question, "", d, checked, "optional", f"{hint} {COMMAS}")
            out[setting] = list(current) + ADDED[setting](new)
        elif isinstance(current, list):
            now = ", ".join(map(answers.quoted, current))
            out[setting] = ask_until_read(question, now, d, checked, hint=f"{hint} {COMMAS}")
        else:
            out[setting] = ask_until_read(question, str(current), d, checked, hint=hint)
    return out


def article(words: str) -> str:
    """The "a" or "an" that goes before these words, by their first letter: right for "iOS developer" and "UX designer"."""
    return "an" if words[:1].lower() in "aeio" else "a"


def _documents(answer: str) -> str:
    """documents_dir from an answer: empty for none."""
    return answers.optional(answer) and answers.folder(answer)


EXAMPLE_NAME = "Alex Example"  # the made-up person --defaults writes settings for


def account_name() -> str:
    """The full name on your account on this computer, or "" when it holds none, as a server's or a container's does."""
    if sys.platform == "win32":
        return ""
    import pwd

    try:
        name = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
    except KeyError:
        return ""
    words = name.lower().split()
    return name if os.getuid() and len(words) > 1 and words[-1] not in ("user", "account", "administrator") else ""


def say_example(raw: dict[str, Any]) -> None:
    """Say that the settings are still about the made-up person, for as long as the name is theirs."""
    if raw.get("applicant_name") == EXAMPLE_NAME:
        ui.warn(
            f"These settings are about a made-up person, {EXAMPLE_NAME}",
            "before a run, make them yours in config.toml: applicant_name, first_name, candidate, country, field, "
            "job_titles, search_terms and strengths",
        )


def new_config(d: bool) -> dict[str, Any]:
    """Ask the setup questions and return the new config."""
    ui.heading("About you")
    # Only what this computer gives a reason for is offered: Enter would save anyone else's name or country.
    name = ask_until_read(
        "What's your full name?",
        EXAMPLE_NAME if d else account_name(),
        d,
        answers.needed,
        hint="As it appears on your CV.",
    )
    if (first := answers.first_name(name)) != name.split()[0]:
        ui.say(f"Your first name is taken to be {first}.", indent="  ")
    here = "United Kingdom" if d else places.here()
    question = "Which country do you live in?"
    clock = here and KEPT.get(question, here) == here  # not your own answer, kept from a setup you stopped
    country = ask_until_read(
        question,
        here,
        d,
        answers.country,
        hint=f"One of: {', '.join(places.COUNTRIES)}."
        + (" The one in brackets is where your computer's time zone is." if clock else ""),
    )
    home = places.COUNTRIES[country]
    currency = ask_until_read(
        "Which currency should pay be shown in?",
        home["currency"],
        d,
        lambda answer: answers.currency(answer, home["currency"]),
        hint=f"One of: {', '.join(places.CURRENCIES)}.",
    )
    floor = ask_until_read(
        f"What's the lowest yearly salary you'd take, in {currency}?",
        "0",
        d,
        lambda answer: answers.salary(answer, currency),
        hint=f"Before tax, such as {'3.5 lakh' if currency == 'INR' else '60000 or 60k'}; 0 means no limit.",
        told=lambda typed, least: "" if least or typed == "0" else "No limit.",  # a figure is said just below
    )
    if floor:
        ui.say(f"{country}, and at least {floor:,} {currency} a year.", indent="  ")

    ui.heading("What you're looking for")
    titles = ask_until_read(
        "Which job titles are you looking for?",
        "software engineer, software developer",
        d,
        answers.titles,
        hint=(
            "An advert's title must hold all the words of one of these, close together. Two or three words are found in any "
            f"order. Short ones find more: mobile finds Mobile App Developer. {COMMAS}"
        ),
    )
    field = ask_until_read("What's your field?", "software engineering", d, answers.needed, hint="In a few words.")
    # No default to press Enter on: it would be saved as your strength. With --defaults, the titles stand in.
    strengths = titles if d else ask_until_read("What are you best at?", "", d, answers.some, hint=STRENGTHS_HINT)
    first_title = titles[0]
    candidate = ask_until_read(
        "How would you sum yourself up in one line?",
        f"{article(first_title)} {first_title} in {answers.the(country)}",
        d,
        answers.needed,
        hint="Claude reads this alongside every advert.",
    )
    own = where_you_work(d)
    own |= in_your_own_words(d)
    example = files.read_toml(files.SHIPPED / "config.example.toml")
    own |= your_rules(d, example | {"locale": home["locale"]})

    ui.heading("Where things go")
    server = schedule.in_image()  # the image's own folders, which compose.yaml mounts
    notes = ask_until_read(
        "Where should the tracker's notes go?",
        "/vault" if server else "~/Notes",
        d,
        answers.folder,
        hint="An Obsidian vault, or any folder.",
    )
    tracker = ask_until_read(
        "Which folder inside it should the tracker use?", "Job search", d, lambda a: answers.inside(a, notes)
    )
    evidence = ask_until_read(
        "Where should your Evidence.md go?",
        "/profile" if server else "~/Career",
        d,
        answers.evidence,
        hint="A folder. Evidence.md lists your skills with proof; Claude judges every advert against it.",
    )
    master = ask_until_read(
        "Where's your master CV, as an HTML file?",
        f"{evidence[: max(evidence.rfind('/'), evidence.rfind(chr(92)))]}/Master CV.html",
        d,
        answers.master_cv,
        hint="Tailored CVs are chosen from it. If there's no file there, a template is put there for you to fill in.",
    )
    documents = ask_until_read(
        "Where should drafted CVs and cover letters go?",
        "none",
        d,
        _documents,
        hint="none keeps them in each role's folder with its notes, so they sync with your vault. Or a folder.",
    )

    ui.heading("When it runs")
    days = ask_until_read(
        "Which days should it run?",
        "daily",
        d,
        answers.days,
        hint="daily, weekdays, or days such as Mon, Thu.",
    )
    times = ask_until_read(
        "At what times?",
        "07:00",
        d,
        answers.times,
        hint="Such as 07:00 or 6:30 pm. " + COMMAS,
    )
    backend = ask_until_read(
        "How should it reach Claude?",
        "claude-code",
        d,
        answers.backend,
        hint="1 claude-code: your Claude plan, through Claude Code    2 api: an API key, paid by use",
    )
    own["max_calls_per_day"] = calls_a_day(d)

    return build_config(
        example,
        {
            "name": name,
            "country": country,
            # Empty means "the country's own", so changing country later changes the currency with it.
            "currency": "" if currency == home["currency"] else currency,
            "floor": floor,
            "titles": titles,
            "field": field,
            "strengths": strengths,
            "candidate": candidate,
            "notes_dir": notes,
            "tracker_folder": tracker,
            "evidence_file": evidence,
            "master_cv": master,
            "documents_dir": documents,
            "days": days,
            "times": times,
            "backend": backend,
        },
        own,
    )


def backup(path: Path) -> None:
    """Copy a file aside before changing it. The time as well as the date: a second save the same day keeps the first."""
    if path.exists():
        kept = path.with_name(f"{path.name}.{datetime.now():%Y-%m-%d-%H%M%S}.bak")
        shutil.copy(path, kept)
        ui.ok(f"Backed up {path.name} as {kept.name}")


def save(path: Path, cfg: dict[str, Any]) -> None:
    """Write the whole config.toml, a comment above every setting.

    A new one is readable only by you, and one that is there keeps the rights you gave it. When the disk is full
    there is no new one: the next setup would take an empty file for a finished one.
    """
    text = settings.to_toml(cfg, SCHEMA)
    if path.exists():
        rewrite(path, text)
    else:
        files.write_private(path, text)


def rewrite(path: Path, text: str) -> None:
    """Write over config.toml, or leave it as it was."""
    before = path.read_bytes()
    try:
        files.write_text(path, text, flush=True)
    except BaseException:
        files.put_back(path, before)
        raise


def update(path: Path, cfg: dict[str, Any], changes: dict[str, Any]) -> None:
    """Change only these settings in config.toml, keeping every other line and comment."""
    backup(path)
    text = files.set_toml(files.read_text(path), changes, settings.place)  # each in its own group
    if text is None:  # a changed setting spans several lines: write the file afresh
        ui.warn("Rewrote config.toml in full", "any comments of your own are in the backup")
        save(path, cfg)
    else:
        rewrite(path, text)


def shown(value: Any) -> str:
    """A setting's value on one line, as config.toml would read to a person."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, dict):
        return ", ".join(f"{k} = {shown(v)}" for k, v in value.items()) or "(none)"
    if isinstance(value, list):
        return ", ".join(shown(v) for v in value) or "(none)"
    if isinstance(value, str) and (value.startswith("~") or Path(value).is_absolute()):  # a drive on Windows
        return ui.short(Path(value).expanduser())
    return str(value) if value != "" else "(empty)"


def show_settings(raw: dict[str, Any], path: Path) -> None:
    """What's already set, grouped as config.toml groups it, so a rerun shows what it keeps before asking
    for what's missing (as npm init and aws configure do: existing values are kept, gaps are filled)."""
    groups: list[tuple[str, list[tuple[str, str]]]] = []
    for name in settings.SETTINGS:
        if name in settings.SECTIONS:
            groups.append((settings.SECTIONS[name][0], []))
        if name in raw and groups:
            hidden = raw[name] and name in settings.PRIVATE_URLS
            groups[-1][1].append((name, "set, and hidden as it can hold a secret" if hidden else shown(raw[name])))
    ui.heading("Already set")
    ui.hint(f"Kept as they are. To change one, edit {ui.short(path)}.")
    for title, rows in groups:
        if rows:
            ui.say()
            ui.say(f"  {ui.paint(title, ui.BOLD)}")
            ui.pairs(rows)
    if missing := [name for name in settings.SETTINGS if name not in raw]:
        ui.say()
        ui.say(
            f"{len(missing)} more are still unset, so they use their defaults. Any that only you can answer are asked next."
        )


def missing_searches(raw: dict[str, Any], d: bool) -> dict[str, Any]:
    """`search_terms` for a file that has none, offering the job titles that are plain words.

    With --defaults and no such title it stays unset, and the check that follows stops and names it.
    """
    if raw.get("search_terms"):
        return {}
    titles = settings.plain_titles(raw.get("job_titles"))
    if d:
        return {"search_terms": titles} if titles else {}
    question = "What should job sites be asked for?"
    offered = ", ".join(map(answers.quoted, titles))
    return {"search_terms": ask_until_read(question, offered, d, answers.searches, hint=SEARCH_HINT)}


def existing_config(raw: dict[str, Any], d: bool) -> tuple[dict[str, Any], dict[str, Any], bool]:
    """A config checked and completed: (the config, the settings changed, whether to rewrite it whole)."""
    changes: dict[str, Any] = {}
    whole = False
    if settings.OLD & set(raw):
        new, notes = settings.upgrade(raw)
        ui.heading("Old setting names")
        ui.say("It uses some old setting names. Updating it would:")
        for n in notes:
            ui.item(n)
        ui.say(
            "Your filters keep the patterns you wrote. A setting the file never had is asked for, or takes its default."
        )
        if not yes("Update the setting names?", d, default=True):
            sys.exit(
                f"Left as it is. The pipeline needs the new names, so run {files.program()} init again when you're ready."
            )
        raw, whole = new, True
    changes |= missing_searches(raw, d)
    current = raw.get("master_cv") or ""
    master = str(Path(current).expanduser()) if current else ""
    if not master or not Path(master).is_file():
        if master:
            # Kept unless you type a new path: the file may only be missing for now (a drive not mounted, a sync).
            ui.warn(f"There's no master CV at {ui.short(master)} right now.")
        answer = ask_until_read(
            "Where's your master CV?",
            current,
            d,
            lambda given: given if given in ("", current) else answers.master_cv(given),
            "optional",
            "The full CV that tailored ones start from, as an HTML file.",
        )
        if answer != current:
            changes["master_cv"] = answer
    if lacks_where(raw):
        changes |= where_you_work(d, raw)
    if missing := {setting for setting, *_ in OWN_WORDS if setting not in raw}:
        changes |= in_your_own_words(d, missing)
    if missing := {setting for setting, *_ in YOUR_RULES if setting not in raw}:
        home = places.COUNTRIES.get(raw.get("country") or "United Kingdom", {})
        changes |= your_rules(d, {"locale": home.get("locale", "en-GB")}, missing)
    if "max_calls_per_day" not in raw:
        changes["max_calls_per_day"] = calls_a_day(d)
    if "documents_dir" not in raw:
        changes["documents_dir"] = ask_until_read(
            "Where should tailored CVs and cover letters go?",
            "none",
            d,
            _documents,
            hint="One folder per role. Type none to skip.",
        )
    return raw | changes, changes, whole


def point_schema(path: Path) -> None:
    """Point config.toml's #:schema line at this version's schema, which moves with the code."""
    first, sep, rest = files.read_text(path).partition("\n")
    if first.startswith("#:schema ") and first != f"#:schema {SCHEMA}":
        rewrite(path, f"#:schema {SCHEMA}{sep}{rest}")
        ui.ok(f"Updated the schema line in {ui.short(path)}", "so your editor checks it against this version")


def settings_file(d: bool) -> tuple[dict[str, Any], bool]:
    """Your checked settings, written to config.toml when anything changed, and whether they existed before."""
    path = common.config_path()  # ROLECRAWL_CONFIG if set, as every other command reads
    legacy = not path.exists() and LEGACY_CONFIG.exists() and "ROLECRAWL_CONFIG" not in os.environ
    if not path.exists() and not legacy:
        # Tried before the first question, in the nearest folder there is, so nobody answers them all for nothing.
        tempfile.TemporaryFile(dir=next(p for p in path.parents if p.is_dir())).close()
        raw = new_config(d)
        if problems := settings.problems(raw):
            sys.exit("Those answers need changing first:\n" + "\n".join(f"  - {p}" for p in problems))
        raw |= offer_overlaps(raw, d)
        write(path, raw, {}, whole=True)
        ui.say()
        ui.ok(f"Wrote {ui.short(path)}")
        say_example(raw)
        common.say_one_day(raw, chosen=True)
        return raw, False
    if legacy:
        ui.say()
        ui.say(
            f"Your settings are in {ui.short(LEGACY_CONFIG)}, from an older version. They move to "
            f"{ui.short(path)}, with a comment on every setting; config.json is kept as a backup."
        )
        try:
            raw = json.loads(files.read_text(LEGACY_CONFIG))
        except ValueError as e:
            sys.exit(f"{LEGACY_CONFIG} has a mistake in its JSON: {e}. Fix it, then run {files.program()} init again.")
        raw = {k: v for k, v in raw.items() if not k.startswith("_")}  # its notes are comments in config.toml now
    else:
        point_schema(path)
        raw = files.read_toml(path)
        show_settings(raw, path)
    raw, changes, whole = existing_config(raw, d)
    if problems := settings.problems(raw):
        ui.heading("Your settings need fixing")
        for problem in problems:
            ui.fail(problem)
        ui.hint(f"Every setting is described in {ui.page('configuration.md')}.")
        if (legacy or changes or whole) and yes("Save your answers so far anyway?", d, default=True):
            write(path, raw, changes, legacy or whole)
        sys.exit(1)
    settled = offer_overlaps(raw, d)
    raw, changes = raw | settled, changes | settled
    if legacy or changes or whole:
        ui.say()
        write(path, raw, changes, legacy or whole)
        ui.ok(f"Updated {ui.short(path)}")
    elif not settings.corrections(raw):
        ui.ok("Every setting checks out")
    for text in settings.corrections(raw):
        ui.warn(text)
    say_example(raw)
    common.say_one_day(raw)
    if legacy:
        moved = LEGACY_CONFIG.with_name(f"config.json.{datetime.now():%Y-%m-%d-%H%M%S}.bak")
        LEGACY_CONFIG.rename(moved)
        ui.ok(f"Kept {LEGACY_CONFIG.name} as {moved.name}")
    return raw, True


def write(path: Path, raw: dict[str, Any], changes: dict[str, Any], whole: bool) -> None:
    """Write config.toml, whole or the `changes` alone. The answers saved for a setup that stops have then served."""
    if whole:
        backup(path)
        save(path, raw)
    else:
        update(path, raw, changes)
    forget_answers()


def move_renamed_folders(d: bool) -> None:
    """Offer to rename the XDG folders from before the project was called rolecrawl."""
    todo = relocate.renamed()
    if not todo:
        return
    ui.heading("Your folders")
    ui.say(
        f"This project was called {files.OLD_APP} before version 3, and your settings and data are still in "
        f"folders with that name. They move to folders named {files.APP}:"
    )
    for old, new in todo:
        ui.item(f"{ui.short(old)} to {ui.short(new)}")
    if not yes("Move them now?", d, default=True):
        sys.exit(
            f"Left where they are. Runs stop until they're moved, so run {files.program()} init again when you're ready."
        )
    moved, clashes = relocate.rename()
    ui.ok(f"Moved {len(moved)} folder{'s' if len(moved) != 1 else ''}")
    for old, new in clashes:
        ui.warn(f"Left {ui.short(old)}", f"{ui.short(new)} already exists: keep one and delete the other")
    if clashes:
        sys.exit(f"Runs stop until those are sorted out. Then run {files.program()} init again.")


def move_saved_files(d: bool) -> None:
    """Offer to move what an older version saved in the project's state/ and runs/ to the XDG folders."""
    todo = relocate.plan()
    if not todo:
        return
    ui.heading("Your data")
    ui.say(
        f"Older versions saved your data in the project, in {relocate.OLD_STATE.name}/ and "
        f"{relocate.OLD_RUNS.name}/. It now lives outside the code, so updating or deleting the project never loses it:"
    )
    for line in relocate.summary(todo):
        ui.item(line.strip())
    if not yes("Move your data now?", d, default=True):
        sys.exit(
            f"Left where it is. Runs stop until it's moved, so run {files.program()} init again when you're ready."
        )
    moved, clashes = relocate.move()
    ui.ok(f"Moved {len(moved)} files")
    for old, new in clashes:
        ui.warn(f"Left {old.relative_to(ROOT)}", f"{ui.short(new)} already exists: keep one and delete the other")
    if clashes:
        sys.exit(f"Runs stop until those are sorted out. Then run {files.program()} init again.")


def stop_for_cloud_notes(cfg: dict[str, Any], also: list[Path] | None = None) -> None:
    """Stop before a step that backs up and changes role notes while any of them is only in the cloud.

    Such a note is left unread by the checks that find the work (decision 0012), so it would be
    missing from the backup and left unchanged. Once it is downloaded, the step finds it. `also` names
    others the step would change.
    """
    roles_dir = Path(cfg["roles_dir"])
    cloud = also or [p for p in [*roles.index_notes(cfg), *sorted(roles_dir.glob("*.md"))] if files.in_cloud(p)]
    if cloud:
        sys.exit(
            f"{len(cloud)} of your {'notes' if also else 'role notes'} in {ui.short(roles_dir.parent if also else roles_dir)} {'is' if len(cloud) == 1 else 'are'} only in "
            f"the cloud, so init stops before it backs up and changes them. Keep the vault downloaded "
            f"({files.IN_THE_CLOUD}), then run {files.program()} init again."
        )


def convert_role_notes(cfg: dict[str, Any], d: bool, force: bool = False) -> None:
    """Offer to bring role folders in an older layout up to date, and rewrite the tracker to match."""
    todo = restructure.pending(cfg)
    if not todo:
        return
    stop_for_cloud_notes(cfg)
    ui.heading("Role notes")
    ui.say(
        f"{len(todo)} role folders use an older layout. Each will get a Company note and an Application note in "
        "place of Research and Application Documents, and its Index will be rewritten into fixed sections, "
        "with skills_fit, remote and mission becoming skills, location and values."
    )
    ui.hint(
        f"The whole Roles folder is copied to {ui.short(common.BACKUPS)} first. Anything you wrote in an Index "
        "is kept, under My notes. Until this is done, other commands stop. To undo it afterwards, replace the "
        "Roles folder with the copy."
    )
    if not force and (d or not yes("Convert the role notes now?", d, default=True)):
        ui.hint(
            f"Nothing changed. Run {files.program()} init again when you are ready, "
            f"or {files.program()} init --force from a script."
        )
        return
    backup, converted, relinked = restructure.apply(cfg)
    if backup:
        ui.ok(f"Backed up the Roles folder to {ui.short(backup)}")
    ui.ok(f"Converted {converted} role folders", f"links updated in {relinked} notes")
    if rename.pending_step(cfg):  # this version's views would mark the rename done before you agreed to it
        ui.hint("Tracker views: left for the rename of the statuses below, which writes them")
        return
    write_tracker_views(cfg, "rewritten for the new properties")


def rename_statuses(cfg: dict[str, Any], d: bool, force: bool = False) -> None:
    """Offer to rename, in the notes and the tracker's views, the statuses this version renamed (decision 0009)."""
    todo, board = rename.pending(cfg), rename.old_board(cfg)
    if not (todo or board):
        return
    stop_for_cloud_notes(cfg)
    renames = ", ".join(f"{old} becomes {new}" for old, new in names.RENAMED.items())
    ui.heading("Statuses")
    ui.say(f"This version renames a column of the board: {renames}. These change:")
    for index in todo:
        ui.item(f"{index.parent.name}: its status, and nothing else in the note")
    if board:
        ui.item("The tracker views: the base file, the CSS snippet and .obsidian/types.json, written again")
    ui.hint(
        f"The Roles folder and the tracker views are copied to {ui.short(common.BACKUPS)} first, with any edits "
        "of your own. A card you move meanwhile stays where you put it. Until this is done, other commands "
        "stop, and the watcher waits."
    )
    if not force and (d or not yes("Rename it now?", d, default=True)):
        ui.hint(
            f"Nothing changed. Run {files.program()} init again when you are ready, "
            f"or {files.program()} init --force from a script."
        )
        return
    done = rename.apply(cfg)
    if done.backup:
        ui.ok(f"Backed up the Roles folder and the tracker views to {ui.short(done.backup)}")
    ui.ok(f"Renamed the status of {len(done.renamed)} role{'s' if len(done.renamed) != 1 else ''}")
    for index in done.left:
        ui.warn(f"Left {index.parent.name} as it is", "it moved while this ran, so it stays where you put it")
    if done.board:
        ui.ok("Tracker views", "written again with the new column")
        say_elsewhere(cfg)
    if rename.pending(cfg):  # a card moved to an old name while this ran, from a device that had not synced yet
        ui.warn("A card reached an old status while this ran", f"run {files.program()} init again to rename it")
    else:
        ui.hint(f"Run {files.program()} schedule next, so the watcher restarts on this version.")


def command(*args: str) -> tuple[list[str], dict[str, str]]:
    """files.command, marked as started by init: the steps it runs for init go ahead while a status awaits renaming."""
    cmd, env = files.command(*args)
    return cmd, env | {rename.FROM_INIT: "1"}


def last_line(text: str) -> str:
    """The last line another command wrote to stderr: its error, after any messages it showed on the way."""
    return (text.strip().splitlines() or [""])[-1]


def main() -> None:
    args = options()
    d = args.defaults
    ui.say(ui.paint("rolecrawl setup", ui.BOLD))
    given = (
        read_cv(args.source) if args.source is not None else None
    )  # first, so nobody answers questions before a stop
    if given and common.config_path().exists():
        start_evidence(common.config(), *given)
        return
    if not d:
        ui.hint("Press Enter to take the default in brackets, and Ctrl+C to stop at any time.")
    move_renamed_folders(d or args.force)  # first: your config.toml may be in one of them
    with keeping_answers(d):
        raw, existed = settings_file(d)
    cfg = settings.load(raw)
    move_saved_files(d or args.force)
    anew = stop_for_vault_away(cfg, d or args.force)
    carried_on = carry_on_old_schedule(cfg)  # so the question at the end isn't asked again
    move_flat_notes(cfg, d, args.force)
    convert_role_notes(cfg, d, args.force)
    rename_statuses(cfg, d, args.force)

    ui.heading("Tools")
    problems = check_tools(cfg)
    problems += check_own_files()
    if not anew:
        stop_for_vault_away(cfg, True)  # again, as you may have taken long to answer
    problems += make_folders(cfg)
    evidence = Path(cfg["evidence_file"])
    if given and evidence.parent.is_dir() and not evidence.is_dir():  # copy_templates names either fault
        start_evidence(cfg, *given)
    problems += copy_templates(cfg)
    if not existed and not rename.pending_step(cfg):  # the tracker views; on an existing setup, only when you say yes
        write_tracker_views(cfg)
    else:
        offer_tracker_views(cfg, d)
        offer_board_colours(cfg, d)
        offer_status_values(cfg, d)
    say_earlier_files(cfg)
    move_earlier_drafts(cfg, d, args.force)
    offer_note_changes(cfg, d, args.force)

    ui.say()
    offer_schedule(cfg, d, carried_on)
    next_steps(cfg)
    if problems:
        sys.exit("Fix these first: " + ", ".join(problems) + ".")


def options() -> argparse.Namespace:
    """The command line: --defaults, and --force for the moves and conversions a script cannot confirm.

    A stop when there is no terminal to ask questions on and neither --defaults nor --no-input was given.
    """
    ap = ui.parser(
        __doc__.splitlines()[0],
        [
            f"{files.program()} init",
            f"{files.program()} init --from 'My CV.docx'    # start Evidence.md from your CV",
            f"{files.program()} init --defaults    # take every default without asking",
            f"{files.program()} init --defaults --force    # and move or convert older notes, from a script",
        ],
    )
    ap.add_argument("--defaults", action="store_true", help="take every default without asking (no schedule)")
    ap.add_argument(
        "--force", action="store_true", help="move and convert older data and notes without asking, for scripts"
    )
    ap.add_argument(
        "--from",
        dest="source",
        metavar="CV",
        help="start Evidence.md from your CV, word for word: a Word, OpenDocument, PDF, HTML or text file",
    )
    args = ap.parse_args()
    args.defaults = args.defaults or bool(os.environ.get("ROLECRAWL_NO_INPUT"))  # --no-input: never ask
    asks = not (args.source is not None and common.config_path().exists())
    if asks and not args.defaults and not ui.interactive():
        sys.exit(
            f"There's no terminal to answer questions on. Run {files.program()} init --defaults to take every default."
        )
    return args


def stop_for_vault_away(cfg: dict[str, Any], d: bool) -> bool:
    """Stop when the vault rolecrawl used is away, unless you say that the tracker's folders are to be made again.

    Made in the place of a drive that is not there, they would pass for your vault, and the runs would add roles there.
    So only a person can say it: not --defaults, nor --force, which a script gives after every update. A vault that is
    new is made without a question. One that is there and cannot be used is only a stop. Returns whether the folders
    are to be made in a vault that is not there.
    """
    try:
        roles.board_can_be_written(cfg)
    except roles.VaultAwayError as e:
        if e.is_new:
            return True
        init = f"{files.program()} init"
        if e.there:
            sys.exit(e.says("the setup stopped here", f", then run {init} again"))
        ui.say()
        ui.warn(f"{e.what}, and rolecrawl has used it before", f"{e.check}, then run {init} again")
        if not yes("Make the tracker's folders there again, with no roles?", d, default=False):
            moved = f" {e.moved} in {ui.short(common.config_path())}." if e.moved else ""
            again = f" If you took them away yourself, say yes in {init} at a terminal." if d else ""
            sys.exit(f"The tracker's folders were not made again, so the setup stopped here.{moved}{again}")
        return True
    return False


def carry_on_old_schedule(cfg: dict[str, Any]) -> str | None:
    """Take down the timers from before the rename, and put the schedule back under the new name if it was on.

    Returns None when it was not, "" when it is back, or what stopped it. Linux only, as every one of those timers
    is systemd's.
    """
    if not (shutil.which("systemctl") and schedule.retired()) or schedule.temporary_copy():
        return None  # a temporary copy leaves an old schedule to the copy you install (offer_schedule says so)
    # An old timer would start code that no longer exists, so it goes now. If it was on, the
    # schedule carries on under the new name; if it was off, it stays off.
    ui.heading("Schedule")
    if schedule.was_on():
        return schedule.install(cfg, schedule.python_for(cfg))
    schedule.retire()
    return None


def move_flat_notes(cfg: dict[str, Any], d: bool, force: bool = False) -> None:
    """Offer to move role notes in the older one-file layout into a folder each, with ./rolecrawl migrate."""
    flat = roles.flat_notes(cfg)
    if not flat:
        return
    stop_for_cloud_notes(cfg)
    ui.heading("Role notes")
    ui.say(
        f"{len(flat)} role notes use the older one-file layout, which runs no longer read. They need moving into "
        "one folder per role (backed up first). Until then, runs stop."
    )
    migrate, env = command("migrate", "--apply")
    if force or (not d and yes("Move the role notes now?", d, default=True)):
        # check=False: a failed move is reported here, and setup carries on to the tool checks.
        # stdout=stderr: migrate's plan is its result, but here it is a message of init's (decision 0003)
        if subprocess.run(migrate, env=env, check=False, stdout=sys.stderr).returncode:
            ui.fail("The move stopped", f"see the messages above; preview it with {files.program()} migrate")
    else:
        ui.hint(f"Preview it with {files.program()} migrate, then add --apply, or run {files.program()} init --force.")


def make_folders(cfg: dict[str, Any]) -> list[str]:
    """Make the data, state and cache folders and the ones your settings name; the ones that can't be made."""
    ui.heading("Folders")
    for folder in (common.DATA, common.REVIEWS, common.STATE, common.LOGS, common.LISTINGS):
        files.make_dir(folder)
    ui.ok(ui.short(common.DATA), "your job boards and Claude's verdicts: back this up")
    ui.ok(ui.short(common.STATE), "seen adverts, fingerprints, logs")
    ui.ok(ui.short(common.CACHE), "adverts a run can fetch again")
    folders = [Path(cfg["evidence_file"]).parent, cfg["roles_dir"], cfg["runs_dir"]]
    if cfg["apps_dir"]:
        folders.append(cfg["apps_dir"])
    problems = []
    for folder in folders:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            ui.ok(ui.short(folder))
        except OSError as e:
            ui.fail(ui.short(folder), f"cannot be created ({e.strerror}): check the path in config.toml")
            problems.append(f"the folder {ui.short(folder)}")
    return problems


def read_cv(source: str) -> tuple[str, list[str]]:
    """The name and the lines of the CV in this file, or a stop that says what to give instead."""
    path = Path(source).expanduser()
    try:
        return " ".join(path.name.split()), cv.read(path)
    except cv.NoPopplerError:
        sys.exit(f"Reading a PDF needs poppler: {hint('poppler')}. Or give the Word file. Nothing was changed.")
    except cv.UnreadableError as e:
        sys.exit(f"{e} Nothing was changed.")
    except OSError as e:
        sys.exit(f"{ui.short(path)} cannot be read: {e.strerror}. Nothing was changed.")


def start_evidence(cfg: dict[str, Any], name: str, lines: list[str]) -> None:
    """Start Evidence.md from the CV's lines, without how to reach you. One you have filled in stays: this goes beside it."""
    kept, left_out = cv.without_contact(lines)
    target = Path(cfg["evidence_file"])
    where = f"Correct evidence_file in {ui.short(common.config_path())}, then run this again. Nothing was changed."
    if target.is_dir():
        sys.exit(f"{ui.short(target)} is a folder, not Evidence.md itself. {where}")
    if not target.parent.is_dir():
        sys.exit(f"There is no folder at {ui.short(target.parent)}. {where}")
    ui.ok(f"Read {name}", f"{cv.words(lines):,} words")
    if yours := not untouched(target):
        ui.warn(f"{ui.short(target)} is filled in, so it stays as it is")
        beside, n = "Evidence from your CV", 2
        target = target.with_name(f"{beside}.md")
        while target.exists():
            target, n = target.with_name(f"{beside} {n}.md"), n + 1
    try:
        common.write_note(target, cv.evidence(kept, name))
    except OSError as e:
        sys.exit(
            f"{ui.short(target)} could not be written: {e.strerror}. Make its folder writable, then run this again."
        )
    ui.ok(f"Wrote {ui.short(target)}", "in your CV's own words")
    *more, last = left_out or [""]
    left = (
        f"Left out what looks like your {' and '.join([', '.join(more), last] if more else [last])}. " if last else ""
    )
    ui.say(
        f"{left}Read the file before you go on. "
        + (
            f"Copy what you want to keep into {Path(cfg['evidence_file']).name}: no other file is read."
            if yours
            else "Every rating and every draft rests on it. List what you have not used at work under Known gaps."
        ),
        indent="  ",
    )


def untouched(evidence: Path) -> bool:
    """Whether an Evidence.md is still the template, or empty."""
    template = files.read_text(files.find("templates/Evidence.md"))
    return not evidence.exists() or files.read_text(evidence, errors="replace").split() in ([], template.split())


def copy_templates(cfg: dict[str, Any]) -> list[str]:
    """Copy the Evidence.md and master CV templates where your settings name them, never over a file there."""
    master = cfg.get("master_cv_path")
    problems = []
    if master and Path(master).suffix.lower() not in answers.HTML:  # never a template under a name it does not have
        ui.fail(ui.short(Path(master)), "is not an HTML file, which drafting needs: correct master_cv in config.toml")
        problems.append("the master CV")
        master = None
    if (evidence := Path(cfg["evidence_file"])).is_dir():
        ui.fail(ui.short(evidence), "is a folder, not Evidence.md itself: correct evidence_file in config.toml")
        problems.append("Evidence.md")
    master_page = Path(master) if master else None
    for template, target, when in (
        ("templates/Evidence.md", Path(cfg["evidence_file"]), "before the first run"),
        ("templates/master-cv.html", master_page, "before drafting an application"),
    ):
        if target is None or target.exists():
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(files.find(template), target)
            if target == master_page:  # in the language of your letters, for screen readers and the claim check
                page, given = target.read_text(encoding="utf-8"), theme.language(cfg)
                files.write_text(target, page.replace('<html lang="en">', f'<html lang="{given}">', 1))
            ui.ok(f"Created {ui.short(target)}", f"fill this in {when}")
        except OSError as e:
            # A read-only folder, as a container's profile mount can be: say where to put it instead.
            ui.fail(
                f"Could not create {ui.short(target)} ({e.strerror})",
                f"make its folder writable, or point the setting at a folder that is, then run {files.program()} init again",
            )
            problems.append(f"the template at {ui.short(target)}")
    return problems


_said: set[str] = set()  # what this run of init has told you, and does not say again


def say_elsewhere(cfg: dict[str, Any]) -> None:
    """Say, once in a run, what a device that does not sync .obsidian needs before Status values.md reaches it.

    Each step that writes the tracker's views writes that note with them, unless a note of yours has its name.
    """
    if tracker.ELSEWHERE not in _said and tracker.values_state(cfg) != "yours":
        _said.add(tracker.ELSEWHERE)
        ui.hint(tracker.ELSEWHERE)


def yes_to_the_note(cfg: dict[str, Any], question: str, default: bool) -> bool:
    """yes(), for a question whose yes writes Status values.md: what your other devices need comes before it."""
    say_elsewhere(cfg)
    return yes(question, False, default=default)


def write_tracker_views(cfg: dict[str, Any], detail: str = "") -> None:
    """Write the tracker's Obsidian Bases views with ./rolecrawl tracker, and say how it went."""
    cmd, env = command("tracker")
    env |= {"ROLECRAWL_QUIET": "1"}  # only warnings, to pass on what it says about a snippet you changed
    r = subprocess.run(cmd, env=env, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode == 0:
        ui.ok("Tracker views", detail)
        for line in r.stderr.splitlines():
            if tracker.CSS in line:
                ui.warn(line.strip(" !"))
        say_elsewhere(cfg)  # the command says it too, but its hints are not shown here
    else:
        ui.fail("Tracker views", last_line(r.stderr) or f"run {files.program()} tracker")


def say_what_goes(cfg: dict[str, Any]) -> bool:
    """Say what a board loses with its Follow up view, and return whether a role uses it, or may."""
    ui.say(
        "This version has no Follow up view, and no table shows Follow up on, Contact, Referral, To check, "
        "Employment, Years asked, Posted or Found. What your notes hold there stays in them."
    )
    unread: list[Path] = []
    used = sum(
        bool(r.value("follow_up").strip() or r.value("contact").strip() or r.value("referral").lower() == "true")
        for r in publish.tracked_roles(cfg, on_error=lambda p, _: unread.append(p))
    )
    if used:
        ui.warn(f"{used} of your roles {'has' if used == 1 else 'have'} a follow-up date, a contact or a referral")
    if unread:
        ui.warn(f"{len(unread)} of your roles could not be read, and may have one of these")
    return bool(used or unread)


def tracker_copy() -> Path:
    """A new folder in backups/ for a copy of the tracker's views, never one that holds an earlier copy."""
    name = f"tracker-{datetime.now():%Y-%m-%d-%H%M%S}"
    kept, n = common.BACKUPS / name, 2
    while kept.exists():  # two questions answered within a second
        kept, n = common.BACKUPS / f"{name}-{n}", n + 1
    files.make_dir(kept)
    return kept


def offer_tracker_views(cfg: dict[str, Any], d: bool) -> None:
    """Offer to rewrite the tracker's views when they differ from this version's, keeping a copy of them first.

    They differ after an update that changed the board, or when you edited them yourself, so they are
    never rewritten without asking. For views you edited, the suggested answer is no. So it is when a role
    uses the Follow up view, which goes. With --defaults they are left as they are.
    """
    base = tracker.base_path(cfg)
    if rename.pending_step(cfg):  # the rename of the statuses writes them, once you agree to it
        return
    try:
        if not base.is_file():
            return
        text = base.read_text(encoding="utf-8")
        if tracker.same_views(text, cfg):
            return
    except (OSError, ValueError):
        return
    if shown := tracker.misses_roles(text, cfg):
        offer_board_folder(cfg, base, shown, d)
        return
    earlier = tracker.views_are_earlier(text, cfg)
    if not earlier and tracker.relabelled(text) != text:
        if offer_labels(base, d):  # the labels are today's now, so this asks about the views, in the same init
            offer_tracker_views(cfg, d)
        return
    ui.heading("Tracker views")
    if earlier:
        ui.say(f"{base.name} holds the views of an earlier version, with no change of yours.")
    else:
        ui.say(
            f"{base.name} differs from the views this version writes, and you have changed it. "
            "Rewriting it takes your changes off the board."
        )
    ui.hint(
        f"Rewriting it keeps a copy of it, the CSS snippet and .obsidian/types.json in {ui.short(common.BACKUPS)} "
        f"first. It also makes {names.DRAFT_WHEN_ADDED.key} a checkbox property, in every note of the vault."
    )
    goes = tracker.has_follow_up(text)
    in_use = goes and say_what_goes(cfg)
    properties.say_what_is_not_shown(cfg, "A later question")
    question = "Rewrite the tracker views, without the Follow up view?" if goes else "Rewrite the tracker views?"
    # Enter alone never takes a view you use or a change of yours: only a board nobody changed is rewritten by default
    if d or not yes_to_the_note(cfg, question, default=earlier and not in_use):
        by_hand = "" if earlier else f" To add only {names.MOTIVATION.label}, choose it in the view's Properties menu."
        ui.hint(f"Left as it is. Run {files.program()} init again whenever you are ready.{by_hand}")
        return
    now = base.read_text(encoding="utf-8", errors="replace") if base.is_file() else ""
    if earlier and not tracker.views_are_earlier(now, cfg):
        ui.warn(f"{base.name} changed during the question, so it is left as it is", f"run {files.program()} init again")
        return
    kept = tracker_copy()
    obsidian = Path(cfg["vault"]) / ".obsidian"
    for old in (base, obsidian / "snippets" / "job-tracker.css", obsidian / "types.json"):
        if old.is_file():
            shutil.copy2(old, kept / old.name)
    ui.ok(f"Kept a copy of the tracker views in {ui.short(kept)}")
    write_tracker_views(cfg)


def offer_board_colours(cfg: dict[str, Any], d: bool) -> None:
    """Offer this version's CSS snippet in place of an earlier version's. One you changed yourself is never touched."""
    css = tracker.paths(cfg)[1]
    try:
        if rename.pending_step(cfg) or not tracker.css_is_earlier(css):
            return
        ui.heading("Tracker colours")
        ui.say(f"{css.name} holds the colours of an earlier version, with no change of yours.")
        if d or not yes("Write this version's colours?", d, default=True):
            ui.hint(f"Left as it is. {files.program()} tracker writes them, and the views, whenever you are ready.")
            return
        if tracker.css_is_earlier(css):  # read again: you, or a sync, may have changed it during the question
            tracker.write_css(css)
            ui.ok(f"Wrote {ui.short(css)}", "the board's colours")
    except OSError as e:
        ui.fail(f"{css.name} could not be read or written", str(e))


def offer_status_values(cfg: dict[str, Any], d: bool) -> None:
    """Offer the note that makes Obsidian offer every status, to a tracker from before it (decision 0042)."""
    try:
        if (
            rename.pending_step(cfg)
            or not tracker.base_path(cfg).is_file()
            or tracker.values_state(cfg) not in ("missing", "earlier")
        ):
            return
        ui.heading("Status values")
        ui.say(
            "Obsidian offers a value for a property only once a note in the vault has it. A note beside the board, "
            f"{tracker.VALUES}, can hold every status, so that all of them are offered."
        )
        ui.hint(
            "It also makes status a text property in every note of the vault, in .obsidian/types.json, unless you gave "
            "it a type of your own."
        )
        if d or not yes_to_the_note(cfg, "Add that note?", default=True):
            ui.hint(f"Left out. {files.program()} init offers it again.")
            return
        if tracker.write_values(cfg):
            ui.ok(f"Wrote {ui.short(cfg['tracker_dir'] / tracker.VALUES)}", "Obsidian offers every status now")
    except (OSError, SystemExit) as e:  # a damaged types.json too: the steps after this one do not need it
        ui.fail(f"{tracker.VALUES} could not be read or written", str(e))


def offer_labels(base: Path, d: bool) -> bool:
    """Offer to change the labels an earlier version wrote, keeping a copy, and every view and label of your own.

    The file is read again after the answer, so what Obsidian or a sync wrote meanwhile is kept too.
    Returns whether they were changed.
    """
    ui.heading("Tracker views")
    ui.say(
        f"{base.name} has labels or a Pay column from an earlier version. Due is now Closes, and Pay now shows a day "
        "rate as the advert gives it."
    )
    if d or not yes("Change the labels?", d, default=True):
        ui.hint(f"Left as it is. {files.program()} tracker writes every view again with the new labels.")
        return False
    try:
        text = base.read_text(encoding="utf-8")
    except (OSError, ValueError) as e:
        ui.warn(f"{base.name} cannot be read now, so it is left as it is", str(e))
        return False
    kept = tracker_copy()
    files.write_text(kept / base.name, text)
    common.write_note(base, tracker.relabelled(text))
    ui.ok(f"{base.name} has the new labels", f"a copy of it as it was is in {ui.short(kept)}")
    return True


def offer_board_folder(cfg: dict[str, Any], base: Path, shown: str, d: bool) -> None:
    """Offer to point a board that shows another folder's roles at yours, keeping a copy, and any view you changed.

    Obsidian updates links when you rename a folder, never a board's filter, so the board goes empty.
    """
    ui.heading("Tracker views")
    ui.say(f"{base.name} shows the roles in {shown}, but yours are in {cfg['roles_folder']}, so it misses them.")
    if d or not yes(f"Point it at {cfg['roles_folder']}?", d, default=True):
        ui.hint(f"Left as it is. {files.program()} tracker writes the views again with the right folder.")
        return
    kept = tracker_copy()
    shutil.copy2(base, kept / base.name)
    common.write_note(base, tracker.showing(base.read_text(encoding="utf-8"), cfg))
    ui.ok(f"{base.name} shows {cfg['roles_folder']}", f"a copy of it as it was is in {ui.short(kept)}")


def say_earlier_files(cfg: dict[str, Any]) -> None:
    """What only you can rename or delete: a board with its earlier name, a second one, and the calibration note."""
    base = tracker.base_path(cfg)
    if base.name == tracker.EARLIER_BASE:
        ui.hint(
            f"{tracker.EARLIER_BASE} is called {tracker.BASE} in new trackers. To change yours, rename it in Obsidian, "
            "which updates your links to it. rolecrawl uses it under either name."
        )
    tracker.say_unused(cfg)
    if (cfg["tracker_dir"] / calibrate.EARLIER_NOTE).is_file():
        ui.hint(
            f"rolecrawl no longer updates {calibrate.EARLIER_NOTE}, so you can delete it: "
            f"{files.program()} calibrate prints the report."
        )


def move_earlier_drafts(cfg: dict[str, Any], d: bool, force: bool = False) -> None:
    """Offer to move what versions before the bin left in .earlier-drafts to it, where it goes for good after a while.

    No command waits for it: until then the old folders stay as they are. A role whose notes are in an older layout
    is left until they are converted, as its Index cannot say yet whether you applied.
    """
    old = binned.old_drafts(cfg)
    if not old or restructure.pending(cfg) or rename.pending_step(cfg):
        return
    days = cfg["keep_binned_days"]
    ui.heading("Earlier drafts")
    ui.say(
        f"{count(len(old), 'earlier draft is in a hidden folder', 'earlier drafts are in hidden folders')} called "
        f"{binned.OLD}, which nothing empties. An earlier draft goes to a bin now, "
        + (f"and is deleted for good after {days} days." if days else "and stays there until you delete it.")
    )
    ui.hint(
        f"The bin is {ui.short(binned.folder(cfg))}."
        + (" The days start when a draft is moved there." if days else "")
        + f' Drafts of a role you applied for, or archived, go to "{binned.KEPT}" in its folder. So does any other page '
        "or PDF in there. Nothing deletes those."
    )
    if not force and (d or not yes("Move them now?", d, default=True)):
        ui.hint(
            f"Nothing changed. Run {files.program()} init again when you are ready, "
            f"or {files.program()} init --force from a script."
        )
        return
    in_bin = kept = left = 0
    for folder in old:
        role = folder.parent.parent.name
        try:
            taken = binned.take_in(cfg, folder)
        except (binned.BinError, files.PathTooLong) as e:
            ui.warn(f"Left an earlier draft of {role} where it is", str(e))
            left += 1
            continue
        log_taken(cfg, folder.parent.parent, taken)  # before the next one moves, as a stop there must leave this said
        in_bin += bool(taken.binned)
        kept += bool(taken.kept)
        if taken.why:
            where = f'What may be yours is in "{binned.KEPT}" now, and the rest is where it was.'
            ui.warn(f"Moved part of an earlier draft of {role}", f"{where} {taken.why}")
            left += 1
    if in_bin:
        ui.ok(f"Moved {count(in_bin, 'earlier draft', 'earlier drafts')} to the bin")
    if kept:
        ui.ok(
            f'Moved files of {count(kept, "earlier draft", "earlier drafts")} to "{binned.KEPT}"',
            "nothing deletes them",
        )
    if left:
        ui.hint(f"Run {files.program()} init again to move the rest.")


def log_taken(cfg: dict[str, Any], home: Path, taken: binned.Taken) -> None:
    """Say in a role's Log where the files of an earlier draft are now. `home` is the folder they were in.

    An archived role's notes are left as they are, and so is a role's that has none.
    """
    role = cfg["roles_dir"] / home.name
    if home.parent == roles.archive_dir(cfg) or not (role / f"{roles.INDEX}.md").is_file():
        return
    said = []
    if taken.kept:
        said.append(f"files from an earlier draft are in `{binned.where(cfg, taken.kept.folder)}`. {taken.kept.until}.")
    if taken.binned:
        said.append(
            f"the files of an earlier draft are in the bin, `{binned.where(cfg, taken.binned.folder)}`. {taken.binned.until}."
        )
    try:
        for line in said:
            draft.log(cfg, role, line)
    except (OSError, SystemExit) as e:  # the drafts are safe, in the folders named on screen
        ui.warn(f"The Log of {home.name} does not say where they are", str(e))


def offer_note_changes(cfg: dict[str, Any], d: bool, force: bool = False) -> None:
    """Offer what changes notes that exist and that nothing waits for: clearer properties, then no title headings.

    Both are asked first, so a note that has both is copied and written once. Notes in an older layout are left to
    their own step.
    """
    if restructure.pending(cfg) or rename.pending_step(cfg):
        return
    wanted = [offer_clear_properties(cfg, d, force), offer_remove_headings(cfg, d or force)]
    todo = list(dict.fromkeys(note for w in wanted for note in w.notes))
    if not any(w.yes for w in wanted):
        return
    if cloud := list(dict.fromkeys(note for w in wanted for note in w.cloud)):
        stop_for_cloud_notes(cfg, cloud)
    if todo:
        try:
            done = headings.apply(cfg, todo, [w.change for w in wanted if w.yes])
        except headings.DiskError as e:
            sys.exit(disk_stop(e))
        ui.ok(f"Changed {count(len(done.changed), 'note', 'notes')}", f"copies in {ui.short(done.backup)}")
        if done.left:
            ui.warn(
                f"Left {count(len(done.left), 'note', 'notes')} as before",
                "changed a moment ago, moved, being drafted, or rolecrawl's own files were busy or could not be saved: "
                f"run {files.program()} init again later",
            )
    if wanted[0].yes:
        rename_column(tracker.base_path(cfg))


@dataclass
class Wanted:
    """A change to existing notes: how it is made, the notes it is for, those unread in the cloud, and your answer."""

    change: headings.Change
    notes: list[Path] = field(default_factory=list)
    cloud: list[Path] = field(default_factory=list)
    yes: bool = False


def offer_clear_properties(cfg: dict[str, Any], d: bool, force: bool) -> Wanted:
    """Ask about the properties that have a clearer name or are gone, in the notes and on the board (decision 0044)."""
    found, base = properties.find(cfg, headings.notes(cfg)), tracker.base_path(cfg)
    board, nothing = names_earlier(base), Wanted(properties.brought_up)
    if not found.notes and not board:
        return nothing
    ui.heading("Properties")
    ui.say("Some properties in your notes have a clearer name now, or are gone. These change:")
    old, new = names.WHY_NOT, names.DEALBREAKER
    if found.renamed:
        ui.item(f"{old} becomes {new.key} in {count(len(found.renamed), 'note', 'notes')}, with all you wrote there")
    if found.tags:
        ui.item(
            f"rolecrawl's own tag, such as job-role, goes from {count(len(found.tags), 'note', 'notes')}. Yours stay"
        )
    if found.depth:
        ui.item(
            f"depth goes from {count(len(found.depth), 'Company note', 'Company notes')}. The first sentence says "
            "Quick research or Full research instead"
        )
    if board:
        ui.item(
            f"The column for {old} in {base.name} becomes {new.label}. A filter or formula there that names {old} "
            "changes with it, and nothing else does"
        )
    if found.both:
        ui.hint(
            f"{count(len(found.both), 'note keeps', 'notes keep')} both {old} and {new.key}, as the two cannot be joined "
            "for certain. rolecrawl reads both."
        )
    ui.hint(
        f"It covers Roles, Archive and Runs. Each file is copied to {ui.short(common.BACKUPS)} first. Each change is a new "
        f"revision for a sync tool. A search or another file of your own that names {old} or one of those tags needs changing too."
    )
    if not force and (d or not yes("Change them now?", d, default=True)):
        ui.hint(
            f"Nothing changed, and nothing waits for it: a reason under {old} still counts. The board shows only one of "
            f"the two names. {files.program()} init asks again, or run {files.program()} init --force from a script."
        )
        return nothing
    return Wanted(properties.brought_up, found.notes, found.cloud, yes=True)


def names_earlier(base: Path) -> bool:
    """Whether the board names a property by its earlier name."""
    try:
        text = files.note_text(base) if base.is_file() else ""
    except (OSError, ValueError, SystemExit):
        return False
    return tracker.renamed(text) != text


def rename_column(base: Path) -> None:
    """Call the board's column by its new name, with a copy first. It is read again, so what was saved meanwhile stays.

    A board that another program holds, or that is read-only, stays as it is for the next init: the notes have changed
    by now, and the steps after this one do not need it.
    """
    if not names_earlier(base):
        return
    try:
        kept = tracker_copy()
        shutil.copy2(base, kept / base.name)
        with common.note_lock():
            common.write_note(base, tracker.renamed(base.read_bytes().decode("utf-8")))
    except (OSError, ValueError) as e:
        ui.warn(
            f"{base.name} could not be changed, and still names {names.WHY_NOT}",
            f"{e}. See that it can be written to and that no other program holds it, then run {files.program()} init again",
        )
        return
    ui.ok(f"{base.name} has the column {names.DEALBREAKER.label}", f"a copy of it as it was is in {ui.short(kept)}")


def offer_remove_headings(cfg: dict[str, Any], d: bool) -> Wanted:
    """Ask about taking out of existing notes the title headings rolecrawl wrote before 5.1.0 (decision 0018).

    Nothing needs it done, so --defaults and --force never do it.
    """
    nothing = Wanted(headings.title_out)
    if d:
        return nothing
    ours, others, cloud = headings.find(cfg)
    if not ours:
        return nothing
    ui.heading("Title headings")
    ui.say(
        f"{count(len(ours), 'note starts', 'notes start')} with a title rolecrawl wrote, such as "
        '"# Acme: Frontend Engineer". New notes have none, as Obsidian shows the file name above each note.'
    )
    ui.hint(
        "Taking them out removes that line and the blank line after it, and changes nothing else. It covers Roles, "
        f"Archive and Runs. Each note is copied to {ui.short(common.BACKUPS)} first. Each change is a new revision for a sync tool."
    )
    if others:
        ui.hint(f"{count(len(others), 'note starts', 'notes start')} with another heading, which stays.")
    if not yes("Take those titles out?", d, default=True):
        ui.hint(f"Nothing changed. {files.program()} init asks again.")
        return nothing
    return Wanted(headings.title_out, ours, cloud, yes=True)


def disk_stop(e: headings.DiskError) -> str:
    """What to say when a note or its copy could not be written: which note, what state it is in, and what to do."""
    why = e.why.strerror or type(e.why).__name__
    before = (
        f"{count(e.changed, 'note', 'notes')} before it {'was' if e.changed == 1 else 'were'} changed, and no other."
    )
    again = f"Check the disk has space and can be written to, then run {files.program()} init again."
    if e.note is None:
        return f"A folder for the copies could not be made in {ui.short(common.BACKUPS)} ({why}), so no note was changed. {again}"
    note = ui.short(e.note)
    if e.kept is None:
        return f"{note} could not be copied to the backups folder ({why}), so it was not changed. {before} {again}"
    if e.whole:
        return (
            f"{note} could not be written ({why}). It is as it was, with a copy in {ui.short(e.kept)}. {before} {again}"
        )
    return (
        f"{note} could not be written ({why}), and its text could not be put back: it may be empty or cut short. "
        f"Its whole text is in {ui.short(e.kept)}: copy that over it. {before} {again}"
    )


def count(n: int, one: str, many: str) -> str:
    """A number with its noun, such as "1 note" or "3 notes"."""
    return f"{n} {one if n == 1 else many}"


NOT_ON = "The schedule is not fully on"  # systemd may refuse one step and take the rest


def offer_schedule(cfg: dict[str, Any], d: bool, carried_on: str | None) -> None:
    """Say when runs happen, then keep, start or stop the schedule, or give the cron lines without systemd.

    The same questions on every system; schedule.install_for_system picks systemd, launchd or Task Scheduler. With
    --defaults nothing new is installed, and a schedule already on is kept.
    """
    when = schedule.describe(cfg)
    if schedule.in_image():
        ui.say(f"{when[0].upper()}{when[1:]}. {schedule.IN_IMAGE}")
        return
    if folder := schedule.temporary_copy():
        kept = schedule.can_install() and schedule.is_on()
        ui.warn("The schedule was left as it is" if kept else "No schedule was set", schedule.not_from_here(folder))
        return
    if not d:
        ui.hint(f"{when[0].upper()}{when[1:]}. Change the days and times in config.toml.")
    if carried_on:
        ui.fail(NOT_ON, carried_on)
    elif carried_on is not None:
        ui.ok("Runs on a schedule", f"{files.program()} schedule --off stops it")
    elif schedule.can_install() and schedule.is_on():
        if yes("Keep running it on a schedule?", d, default=True):
            install_schedule(cfg)
        elif problem := schedule.off_for_system():
            ui.fail("The schedule is not off", problem)
    elif yes("Run it on a schedule, and watch the board for cards you move?", d):
        if schedule.can_install():
            install_schedule(cfg)
        else:
            ui.say("No systemd here. Add these lines with crontab -e:")
            for cron in schedule.cron_line(cfg, schedule.python_for(cfg)):
                ui.out(f"  {cron}")  # lines to copy: stdout, on their own
            ui.say(schedule.watch_yourself())


def install_schedule(cfg: dict[str, Any]) -> None:
    """Install the schedule, saying what stopped it, so setup still ends with its summary."""
    if problem := schedule.install_for_system(cfg):
        ui.fail(NOT_ON, problem)


def next_steps(cfg: dict[str, Any]) -> None:
    """What to do next, numbered: fill in your files, read the settings, try a run, open the board."""
    ui.heading("Next")
    master = cfg.get("master_cv_path")
    steps = []
    if not schedule.in_image() and schedule.temporary_copy():
        steps.append(f"Keep rolecrawl, as this copy is temporary. {schedule.make_it_last()}. Your settings stay.")
    evidence = Path(cfg["evidence_file"])
    fill = f"Fill in {ui.short(evidence)}, or start it from your CV: {files.program()} init --from <your CV>"
    steps += [fill if untouched(evidence) else f"Read {ui.short(evidence)} once: every advert is rated against it."]
    if master:
        steps.append(f"Fill in {ui.short(Path(master))}: each tailored CV is chosen from it.")
    steps += [
        f"Read {ui.short(common.config_path())} once: each setting has a comment, and {ui.page('configuration.md')} says more.",
        f"Try it with {files.program()} run --no-discover --limit 10, which reviews 10 adverts and writes their notes.",
        f"Open {tracker.base_path(cfg).name} in Obsidian, and turn on the job-tracker snippet under Settings, Appearance.",
        f"Move a card to {names.TO_DRAFT} to have its CV and cover letter drafted. That needs the board watched: "
        + (
            "docker compose up -d starts the daily run and the watcher."
            if schedule.in_image()
            else f"{files.program()} schedule starts the daily run and the watcher, or run {files.program()} watch yourself."
        ),
    ]
    for n, step in enumerate(steps, 1):
        ui.step(n, step)
    ui.say()
    ui.say(f"See how your CV will look: {ui.command(f'{files.program()} preview --all')}")


if __name__ == "__main__":
    main()
