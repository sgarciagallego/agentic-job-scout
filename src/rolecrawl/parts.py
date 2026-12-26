"""The questions that wait until they matter: ./rolecrawl init --only jobs, once you have seen a list, and --only
skills, once you have seen ratings (decision 0050).

Each part says why it asks, starts from what rolecrawl knows by then, and keeps what is set when you press Enter.
"""

from __future__ import annotations

import collections
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from . import answers, asking, calibrate, common, files, places, questions, saved_files, settings
from .questions import COMMAS, Setup, Step
from .verify_claims import TOOLS, tool_re

MOST = 8  # how many words, gaps or tools a question names


def now(s: Setup, setting: str) -> Any:
    """What the setting is, or its default."""
    return s.have.get(setting, settings.SETTINGS[setting].default)


def read_as(setting: str, read: Callable[[str], Any]) -> Callable[[str], Any]:
    """The reader of an answer, which also refuses what config.toml would."""
    return lambda typed: answers.setting(setting, read(typed))


def ask_list(
    s: Setup, setting: str, question: str, hint: str, read: Callable[[str], Any] = answers.some_or_none
) -> None:
    """A list you can write again, or empty with "none"."""
    current = now(s, setting)
    clear = " Type none to empty it." if current else ""
    shown, reader = asking.as_it_is(current, read_as(setting, read))
    s.have[setting] = asking.ask(
        question,
        shown,
        reader,
        "optional",
        f"{hint} {COMMAS}{clear}",
    )


def said(entries: list[dict[str, Any]]) -> str:
    """What was understood of the companies or rules you typed, a name or a message for each."""
    return f"{'; '.join(str(e.get('name') or e.get('message')) for e in entries)}." if entries else ""


def add_to(s: Setup, setting: str, question: str, hint: str, read: Callable[[str], list[dict[str, Any]]]) -> None:
    """More of a list of rules or companies: what config.toml holds stays, and can have fields that nobody types here."""
    held = s.before.get(setting, settings.SETTINGS[setting].default)
    new = asking.ask(
        question, "", read_as(setting, read), "optional", f"{hint} {COMMAS}", told=lambda _typed, got: said(got)
    )
    s.have[setting] = [*held, *(entry for entry in new if entry not in held)]


def verdicts() -> Iterator[dict[str, Any]]:
    """Every advert that was rated here, apart from those you added yourself."""
    for file in sorted(saved_files.REVIEWS.glob("*_reviewed.json")):
        yield from (job for job in common.read_reviews(file) if not job.get("by_hand"))


# ---------- jobs ----------


def ask_currency(s: Setup) -> None:
    home = s.country["currency"]
    chosen = asking.ask(
        "Which currency should pay be shown in?",
        now(s, "currency") or home,
        lambda typed: answers.currency(typed, home),
        hint=f"One of: {', '.join(places.CURRENCIES)}.",
    )
    s.have["currency"] = "" if chosen == home else chosen  # empty is the country's own, so it moves with the country


def ask_floor(s: Setup) -> None:
    code = now(s, "currency") or s.country["currency"]
    s.have["salary_floor"] = asking.ask(
        f"What's the lowest yearly salary you'd take, in {code}?",
        str(now(s, "salary_floor")),
        lambda typed: answers.salary(typed, code),
        hint=f"Before tax, such as {'3.5 lakh' if code == 'INR' else '60000 or 60k'}. 0 means any salary. An advert that "
        "names no pay is kept.",
        told=lambda _typed, least: f"At least {least:,} {code} a year." if least else "Any salary.",
    )


def pay_line(s: Setup) -> str:
    code = now(s, "currency") or s.country["currency"]
    floor = now(s, "salary_floor")
    return f"at least {floor:,} {code} a year" if floor else f"any salary, shown in {code}"


SMALL = frozenset(
    [
        "and",
        "for",
        "the",
        "with",
        "all",
        "from",
        "und",
        "der",
        "die",
        "das",
        "für",
        "mit",
        "para",
        "con",
        "los",
        "las",
        "del",
        "des",
        "les",
        "pour",
        "m",
        "w",
        "d",
        "f",
        "x",
    ]
)


def seen_in_titles(s: Setup) -> str:
    """The words that came up most in the titles you were shown, beside the ones you look for."""
    yours = {w for title in now(s, "job_titles") for w in re.findall(r"\w+", title.casefold())}
    words = collections.Counter(
        word
        for job in verdicts()
        for word in {w.casefold() for w in re.findall(r"[^\W\d_]{3,}", str(job.get("title") or ""))}
    )
    often = [(w, n) for w, n in words.most_common() if n > 1 and w not in yours | SMALL][:MOST]
    return f" Seen most so far: {', '.join(f'{w} ({n})' for w, n in often)}." if often else ""


def ask_title_words(s: Setup) -> None:
    ask_list(
        s,
        "title_exclude",
        "Which words in a job title rule it out?",
        f"Such as intern or lead. The advert is dropped before the AI sees it.{seen_in_titles(s)}",
        answers.names_or_none,
    )


def ask_never(s: Setup) -> None:
    ask_list(s, "never", "Which kinds of role should always be left out?", "Such as gambling or defence.")


def ask_terms(s: Setup) -> None:
    s.have["employment"] = asking.ask(
        "Is there anything else about employment terms?",
        now(s, "employment"),
        read_as("employment", answers.optional),
        "optional",
        "In words, such as at least 30 hours a week, or a lowest day rate.",
    )


def companies(typed: str) -> list[dict[str, Any]]:
    """The companies to check, once each has its careers page: one given by name alone is asked about."""
    found = answers.companies(typed)
    for company in found:
        if not company["careers_url"]:
            company["careers_url"] = asking.ask(
                f"What's the careers page of {company['name']}?",
                "",
                lambda given: given and answers.page(given),
                "optional",
                "On its own site, such as https://acme.com/careers. LinkedIn and Indeed are never read. Enter leaves this "
                "company out.",
                told=lambda *_: "",  # said with the rest of the list
            )
    return [company for company in found if company["careers_url"]]


def ask_watchlist(s: Setup) -> None:
    add_to(
        s,
        "watchlist",
        "Which companies should every run check?",
        "A name and careers page for each, such as Acme https://acme.com/careers.",
        companies,
    )


def words_line(setting: str) -> Callable[[Setup], str]:
    return lambda s: ", ".join(now(s, setting)) or "none"


def terms_line(s: Setup) -> str:
    return ", ".join(now(s, "never")) + (f". {now(s, 'employment')}" if now(s, "employment") else "") or "none"


# ---------- skills ----------


def ask_strengths(s: Setup) -> None:
    ask_list(
        s,
        "strengths",
        "What are you best at?",
        "A job whose core is one of these is a high match, so name what your evidence proves, such as wound care or React. "
        "While this is empty, your job titles stand in.",
    )


def ask_missing(s: Setup) -> None:
    _, gaps = calibrate.named_gaps(list(verdicts()), now(s, "outside_field"))
    often = ", ".join(f"{gap} ({n})" for gap, n in gaps.most_common(MOST))
    ask_list(
        s,
        "off_stack_must_haves",
        "Which skills are you missing?",
        f"An advert that requires one is rated low. Such as Java or Kubernetes."
        f"{f' Named most in adverts that were ruled out: {often}.' if often else ''}",
        answers.names_or_none,
    )


def ask_nearby(s: Setup) -> None:
    hint = "Ones close to what you know, so an advert that requires one is only a small gap."
    ask_list(s, "adjacent_stack", "Which tools could you pick up quickly?", hint)


def ask_outside(s: Setup) -> None:
    hint = "Such as embedded for a web developer, or paediatrics for an adult nurse."
    ask_list(s, "outside_field", "Which disciplines are outside your field?", hint)


def claims(typed: str) -> list[dict[str, Any]]:
    """Tools you've only tried, as claim rules: a sentence that says you haven't used one may still name it."""
    return [
        # Not \b, which finds no edge after the last sign of C++ or before the dot of .NET.
        {
            "pattern": rf"(?<!\w){re.escape(tool)}(?!\w)",
            "message": f"claims {tool}, which you've only tried",
            "skip_if_gap": True,
        }
        for tool in answers.names_or_none(typed)
    ]


def ask_tried(s: Setup) -> None:
    known = ""
    try:
        text = files.read_text(Path(now(s, "evidence_file")).expanduser())
        if named := [tool for tool in TOOLS if tool_re(tool).search(text)][:MOST]:
            known = f" Your evidence names {', '.join(named)}."
    except OSError:
        pass
    hint = f"Your CV and letters will never claim experience with them.{known}"
    add_to(s, "claim_rules", "Which tools have you only tried?", hint, claims)


def ask_summary(s: Setup) -> None:
    hint = "The AI reads this beside every advert."
    s.have["candidate"] = asking.ask(
        "How would you sum yourself up in one line?", now(s, "candidate"), answers.needed, hint=hint
    )


PARTS: dict[str, tuple[str, tuple[Step, ...]]] = {
    "ai": ("", (questions.AI,)),
    "jobs": (
        (
            "These rules drop adverts before the AI reads them, or tell it what to leave out. They are easier to answer "
            "once you have seen a list."
        ),
        (
            Step("Pay", (ask_currency, ask_floor), pay_line),
            Step("Words in a title that rule it out", (ask_title_words,), words_line("title_exclude")),
            Step("Roles to leave out", (ask_never, ask_terms), terms_line),
            Step(
                "Companies to watch",
                (ask_watchlist,),
                lambda s: ", ".join(str(c.get("name")) for c in now(s, "watchlist")) or "none",
            ),
        ),
    ),
    "skills": (
        (
            "Your evidence says what you have done. These say how to weigh it, so they are easier to answer once you have "
            "seen some ratings."
        ),
        (
            Step("Your strengths", (ask_strengths,), lambda s: ", ".join(now(s, "strengths")) or "your job titles"),
            Step("Skills you are missing", (ask_missing,), words_line("off_stack_must_haves")),
            Step("Tools you could pick up", (ask_nearby,), words_line("adjacent_stack")),
            Step("Outside your field", (ask_outside,), words_line("outside_field")),
            Step("Rules for what a letter may claim", (ask_tried,), lambda s: said(now(s, "claim_rules")) or "none"),
            Step("You in one line", (ask_summary,), lambda s: str(now(s, "candidate"))),
        ),
    ),
}


def go_through(s: Setup) -> None:
    """Ask the part that `s` is of, then show its answers to check. The one question on the AI needs no such page."""
    why, steps = PARTS[s.part]
    if why:
        asking.explain(why, "Enter keeps an answer as it is, and back returns to the question before.")
    s.go_on()
    questions.go_through(s, list(steps))
    if len(steps) > 1:
        questions.check(s, steps, "Nothing is written until you say so.", steps[-1])
