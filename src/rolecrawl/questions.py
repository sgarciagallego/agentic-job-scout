"""What ./rolecrawl init asks: six questions, which AI when that is not plain, and a page to check (decision 0050).

Each question is a Step: what it asks, and how its line on the page to check reads. asking.py says how one is asked,
answers.py reads the answers, and init.py writes them to config.toml. The questions that wait until they matter are in
parts.py, and the settings that nothing asks for are in BY_HAND, each described in docs/configuration.md.
"""

from __future__ import annotations

import contextlib
import copy
import json
import os
import re
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from . import (
    answers,
    asking,
    choose_ai,
    cv,
    draft,
    files,
    places,
    saved_files,
    settings,
    settings_file,
    systems,
    ui,
)
from .verify_claims import TOOLS, tool_re

COMMAS = "Separate several with commas."
EXAMPLE_NAME = "Alex Example"  # the made-up person --defaults writes settings for
STOPPED_FILE = "init_answers.json"
CV_FILE = "cv.json"  # where your CV is, in the state folder: its path, and never its text
# What only you can say, and no question asks for: each has a good default, or waits until you draft a letter.
BY_HAND = (
    *("home", "elevator_pitch", "personal_values", "personal_interests", "right_to_work", "doc_bans", "locale"),
    *("writing_guides", "tracker_folder", "evidence_file", "master_cv", "documents_dir", "run_days", "run_times"),
    "max_calls_per_day",
)


class Given(NamedTuple):
    """The CV you gave: where it is, and its lines."""

    path: Path
    lines: list[str]


@dataclass
class Setup:
    """A setup that is going on: the settings as they will be written, and the CV once one is given.

    Its answers are saved in STOPPED_FILE after each question, so one that ends halfway, however it ends, goes on where
    it was the next time. config.toml is not written until the page to check is accepted: a file with half the
    settings would be taken for a finished one.
    """

    have: dict[str, Any]
    before: dict[str, Any] = field(default_factory=dict)  # what config.toml holds: nothing in a first setup
    part: str = ""  # the part --only names, or "" for the setup itself
    how_to_install: Callable[[str], str] = str  # systems.hint, for the one program a question may need
    cv: Given | None = None
    name_from: str = ""  # what your name rests on, when you did not type it
    checking: bool = False  # the page to check is on the screen, and a line of it is being changed
    answered: list[str] = field(default_factory=list)  # the steps that need no asking again

    @property
    def country(self) -> dict[str, Any]:
        return country_of(self.have)

    @property
    def kind(self) -> str:
        """What this setup is, as answers to one are of no use to another."""
        return self.part or ("again" if self.before else "first")

    def keep(self) -> str:
        """Save the answers so far, readable only by you. Why that failed, or "": it never stops a question."""
        now = {
            "part": self.kind,
            "answered": self.answered,
            "settings": {k: v for k, v in self.have.items() if self.before.get(k) != v},
            "cv": str(self.cv.path) if self.cv else "",
            "name_from": self.name_from,
        }
        try:
            # STOPPED_FILE, as a literal for the test of shared files
            saved_files.save_state("init_answers.json", now, private=True)
        except OSError as e:
            return e.strerror or type(e).__name__
        return ""

    def whole(self) -> dict[str, Any]:
        """The settings so far as a whole config.toml, to try an AI with before there is one."""
        return self.have if self.before else new(self.have)

    def go_on(self) -> None:
        """Take up the answers of a setup that was stopped, when there is one of the same part and it can be read."""
        try:
            kept = saved_files.load_state(STOPPED_FILE, {})
            if kept["part"] != self.kind or not kept["settings"]:
                return
            have = {k: answers.setting(k, v) for k, v in kept["settings"].items()}
            answered, name_from, source = list(kept["answered"]), str(kept["name_from"]), str(kept["cv"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return  # damaged, or from an older version
        self.have |= have
        self.answered, self.name_from = answered, name_from
        if source and not self.cv:
            try:
                self.cv = the_cv(self, source)
            except ValueError:  # it has gone since, so it is asked for again
                self.answered = [label for label in answered if label != CV_STEP.label]
        ui.hint("Going on from the setup you stopped. Any answer you gave can be changed at the end.")

    @contextlib.contextmanager
    def keeping(self) -> Iterator[None]:
        """Say that the answers are kept when the setup ends before they are written."""
        try:
            yield
        except BaseException:  # Ctrl+C, a folder that cannot be written to, or a fault in setup itself
            with contextlib.suppress(OSError):  # Ctrl+C stops a program that reads this too, and the answers are kept
                print(file=sys.stderr)
            if self.have == self.before:
                ui.say("Nothing was changed.")
            elif why := self.keep():  # once more: a disk that was full at an answer may have room now
                ui.warn(f"Your answers could not be kept ({why}), and nothing was changed")
            else:
                again = f"{files.program()} init{f' --only {self.part}' if self.part else ''}"
                ui.say(f"Nothing was changed. Your answers are kept: run {again} to go on.")
            raise


def forget() -> None:
    """Take the saved answers away, once config.toml holds them."""
    with contextlib.suppress(OSError):  # the settings are written, so a file left here does no harm
        saved_files.saved(STOPPED_FILE).unlink(missing_ok=True)


def country_of(have: dict[str, Any]) -> dict[str, Any]:
    """What places.py knows about the country in these settings, or about the default one."""
    name = have["country"] if have.get("country") in places.COUNTRIES else "United Kingdom"
    entry = {"locale": "en-GB", "currency": "", **places.COUNTRIES[name]}
    return entry if have.get("currency") else entry | {"currency": places.own_line(name, "currency")}


class Step(NamedTuple):
    """One question, with those that hang on its answer, and its line on the page to check."""

    label: str
    asks: tuple[Callable[[Setup], None], ...]
    line: Callable[[Setup], str]
    lacks: Callable[[Setup], bool] = lambda _: False  # whether an older config.toml has to be asked for it

    def ask(self, s: Setup, first: int = 0) -> None:
        """Ask its questions from this one on."""

        def one(ask: Callable[[Setup], None]) -> None:
            ask(s)
            s.keep()  # at once: when the terminal is closed, setup ends with no time to do it

        asking.in_turn([partial(one, ask) for ask in self.asks], first)
        s.answered = [*dict.fromkeys([*s.answered, self.label])]
        s.keep()


# ---------- the six ----------


def the_cv(s: Setup, answer: str) -> Given | None:
    """The CV at this path, or none when there is none yet."""
    if not answers.optional(answer):
        return None
    path = answers.on_disk(answers.path(cv.place(answer)))
    try:
        return Given(path, cv.read(path))
    except cv.NoPopplerError:
        raise ValueError(
            f"Reading a PDF needs poppler: {s.how_to_install('poppler')}. Or give the Word file."
        ) from None
    except OSError as e:
        raise ValueError(f"{ui.short(path)} cannot be read: {e.strerror}.") from None


def ask_cv(s: Setup) -> None:
    here, give = "on this computer", "You can drag the file onto this window."
    if systems.in_image():
        here, give = "on this server", "Put it in the profile folder beside compose.yaml, then type its name here."
    asking.explain(
        f"rolecrawl reads your CV {here}, and starts your evidence file from its own words. A Word file (.docx) "
        f"reads best, and PDF works too. {give}"
    )
    now = ui.short(s.cv.path) if s.cv else ""
    s.cv = asking.ask("Where is your CV?", now, partial(the_cv, s), "optional", told=lambda *_: "")
    if s.cv:
        text = "\n".join(s.cv.lines)
        known = sum(bool(tool_re(tool).search(text)) for tool in TOOLS)
        tools = f", {known} {'tool' if known == 1 else 'tools'} it knows" if known else ""
        ui.ok(f"Read {s.cv.path.name}", f"{cv.words(s.cv.lines):,} words{tools}")
    elif not s.before:
        add = f"{files.program()} init --from <your CV>"
        ui.say(f"Without a CV, rolecrawl can find adverts and cannot rate them. Add it later: {add}", indent="  ")


def find_name(s: Setup) -> None:
    """Your name in a first setup, from the CV or from your account on this computer. It is asked when neither has one."""
    if s.before:
        return
    if s.name_from == "you":  # typed before, and "back" has returned to it
        if not s.checking:
            ask_name(s)
        return
    found = {"your CV": cv.name(s.cv.lines) if s.cv else "", "your account on this computer": account_name()}
    s.name_from = next((where for where, name in found.items() if name), "")
    if s.name_from:
        s.have["applicant_name"] = found[s.name_from]
    else:
        ask_name(s)


def ask_name(s: Setup) -> None:
    now = s.have.get("applicant_name", "")
    hint = "As it should stand on your CV and letters."
    s.have["applicant_name"] = asking.ask("What's your full name?", now, answers.needed, hint=hint)
    s.name_from = "you"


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


def cv_line(s: Setup) -> str:
    """The CV that setup was given. Without one, the files of an earlier setup that stand in for it."""
    known = s.cv.path if s.cv else remembered_cv() if s.before else None
    if known or not s.before:
        return known.name if known else "none yet"
    # Only these two are read: an answer that settings.load would refuse must not end the page where it is corrected.
    evidence, master = (Path(settings.expand(s.have.get(k) or "")) for k in ("evidence_file", "master_cv"))
    rated = has(evidence, lambda: not cv.untouched(evidence))
    if master_filled_in(master):
        return f"{master.name}, your master CV" + ("" if rated else f". {evidence.name} is not filled in yet")
    return f"none needed, as {evidence.name} is filled in" if rated else "none yet"


def master_filled_in(master: Path) -> bool:
    """Whether a master CV is there, and is neither empty nor still the template."""
    page = partial(files.read_text, master, errors="replace")
    return has(master, lambda: bool(page().strip()) and draft.UNFILLED not in page())


def has(path: Path, filled_in: Callable[[], bool]) -> bool:
    """Whether a file of yours is there and filled in. One that cannot be read is named later, where it is needed."""
    try:
        return path.is_file() and filled_in()
    except OSError:
        return False


def name_line(s: Setup) -> str:
    return str(s.have.get("applicant_name", "")) + (f", from {s.name_from}" if s.name_from not in ("", "you") else "")


def ask_country(s: Setup) -> None:
    now = s.have.get("country", "")
    guess = now or places.here()
    clock = " The guess comes from this computer's time zone." if guess and not now else ""
    s.have["country"] = asking.ask(
        "Which country do you live in?", guess, answers.country, hint=f"One of: {', '.join(places.COUNTRIES)}.{clock}"
    )


def country_line(s: Setup) -> str:
    return f"{s.have.get('country') or 'United Kingdom'}. Pay in {s.have.get('currency') or s.country['currency']}"


WORK_SETUPS = ("remote", "hybrid", "on-site")
OFFICE = {"hybrid", "on-site"}  # the ones that need a place you could get to
KINDS = settings.SETTINGS["employment_types"].choices
SEVERAL = "Type one or more numbers, such as 1, 2."


def numbers(chosen: list[str], of: tuple[str, ...]) -> str:
    """What is chosen now, as the numbers of the list on the screen: "1, 2"."""
    return ", ".join(str(of.index(c) + 1) for c in chosen if c in of)


def ask_ways(s: Setup) -> None:
    asking.explain(rows=("Remote", "Hybrid: some days in an office", "On-site"))
    s.have["work_setup"] = asking.ask(
        "Which would you take?",
        numbers(s.have.get("work_setup") or ["remote"], WORK_SETUPS),
        lambda a: answers.options(a, WORK_SETUPS),
        hint=SEVERAL,
    )


def in_an_office(s: Setup) -> bool:
    return bool(OFFICE & set(s.have.get("work_setup") or []))


def ask_towns(s: Setup) -> None:
    if not in_an_office(s):
        return
    shown, reader = asking.as_it_is(s.have.get("commutable") or [], answers.towns)
    s.have["commutable"] = asking.ask(
        "Which towns could you get to for work?",
        shown or likely_town(s),
        reader,
        hint="Adverts name the office's town, so list each one, and each spelling: Munich, München.",
    )
    if wide := answers.reach(s.have["commutable"]):
        ui.say(wide, indent="  ")
    if not s.have.get("home"):
        s.have["home"] = s.have["commutable"][0]


def likely_town(s: Setup) -> str:
    """The town you live in, from the settings or the top of the CV. No whole country or region is offered."""
    if home := s.have.get("home"):
        return answers.nearby(home)
    towns = [place for place in s.country["places"] if not answers.reach([place])]
    return cv.town(s.cv.lines, towns) if s.cv else ""


def ask_office_days(s: Setup) -> None:
    """How many office days: 2 in a first setup, which the page to check says and lets you change."""
    if "hybrid" not in (s.have.get("work_setup") or []):
        return
    now = s.have.setdefault("office_days_max", 2)
    if s.checking:
        s.have["office_days_max"] = asking.ask(
            "At most, how many office days a week for a hybrid role?",
            str(now),
            answers.office_days,
            hint="A number from 1 to 5. A hybrid advert that asks for more is dropped.",
        )


def ways_line(s: Setup) -> str:
    ways = s.have.get("work_setup") or ["remote"]
    text = ", ".join(ways).capitalize()
    if in_an_office(s):
        text += f", near {', '.join(s.have.get('commutable') or ['no place yet'])}"
    if "hybrid" in ways:
        days = s.have.get("office_days_max", 2)
        text += f". Up to {days} office {'day' if days == 1 else 'days'} a week"
    return text


def kinds(answer: str) -> list[str]:
    """The kinds of employment, with a kind of contract among them."""
    if (chosen := answers.options(answer, KINDS)) == ["part-time"]:
        raise ValueError("Part-time says the hours. Pick the kind of contract too, such as 1, 4.")
    return chosen


def ask_kinds(s: Setup) -> None:
    asking.explain(
        rows=(
            "Permanent",
            "Fixed-term: an employee until an end date",
            "Contract: freelance, or paid by the day",
            "Part-time",
            "Internship",
        )
    )
    now = numbers(s.have.get("employment_types") or ["permanent"], KINDS)
    s.have["employment_types"] = asking.ask("Which kinds of job would you take?", now, kinds, hint=SEVERAL)


# A word that by itself finds other jobs too, and two that it finds.
BROAD = {
    "administrator": "Database Administrator and School Administrator",
    "analyst": "Credit Analyst and Policy Analyst",
    "architect": "Landscape Architect and Solutions Architect",
    "assistant": "Shop Assistant and Legal Assistant",
    "consultant": "Sales Consultant and Tax Consultant",
    "coordinator": "Events Coordinator and Transport Coordinator",
    "designer": "Interior Designer and Fashion Designer",
    "engineer": "Civil Engineer and Sales Engineer",
    "manager": "Shop Manager and Account Manager",
    "specialist": "Payroll Specialist and Marketing Specialist",
    "technician": "Dental Technician and Lift Technician",
}
SOFTWARE = re.compile(
    r"\b(?:android|back[ -]?end|developer|devops|front[ -]?end|full[ -]?stack|ios|programmer|software|sre|web)\b", re.I
)


def ask_titles(s: Setup) -> None:
    now = s.have.get("job_titles") or []
    from_cv = cv.titles(s.cv.lines) if s.cv and not now else []
    shown, reader = asking.as_it_is(now or from_cv, answers.titles)
    s.have["job_titles"] = asking.ask(
        "Which job titles do you want?",
        shown,
        reader,
        hint="An advert is kept when its title has all the words of one of these. Fewer words find more: developer "
        f"finds Web Developer and Python Developer. {COMMAS}{' The guess comes from your CV.' if from_cv else ''}",
    )
    for title in s.have["job_titles"]:
        if found := BROAD.get(title.casefold()):
            ui.say(f"{title} alone also finds {found}.", indent="  ")


def ask_searches(s: Setup) -> None:
    """Asked only when no job title is in plain words, as a site would search for the * of one."""
    hint = f"In plain words, such as nurse or data engineer. {COMMAS}"
    s.have["search_terms"] = asking.ask("What should job sites be asked for?", "", answers.searches, hint=hint)


def find_field(s: Setup) -> None:
    """Your field: software engineering when a title says so, and asked otherwise, as an advert outside it is rated low."""
    if s.have.get("field"):
        return
    if any(SOFTWARE.search(title) for title in s.have["job_titles"]):
        s.have["field"] = "software engineering"
    else:
        ask_field(s)


def ask_field(s: Setup) -> None:
    hint = "In a few words, such as nursing or data engineering. An advert outside it is rated low."
    s.have["field"] = asking.ask("What's your field?", s.have.get("field", ""), answers.needed, hint=hint)


def ask_notes(s: Setup) -> None:
    now: str = s.have.get("vault", "")
    server = systems.in_image()
    new = "/vault" if server else "~/Notes"
    last = f"{'Your vault' if server else 'A new folder'}: {new}"
    folders = [now] if now else [*map(ui.short, vaults()), new]

    def folder(answer: str) -> str:
        """The folder of this number on the list, or the one typed."""
        text = answer.strip().rstrip(".")
        if now or not text.isdecimal():
            path = answers.folder(answer)
            if server and path != now and not files.shared_with_server(Path(path)):
                if not files.shared_with_server(Path(new)):
                    raise ValueError(
                        f"No folder of the server's is at {new} yet. Press Ctrl+C, which keeps your answers. Name your "
                        f"vault's folder as VAULT_DIR in .env, and run {files.program()} init again."
                    )
                raise ValueError(
                    f"Notes in {path} would be lost with the container. Your vault is {new}, so give that, or a folder "
                    "in it."
                )
            return path
        if not 1 <= int(text) <= len(folders):
            raise ValueError(f"{text} is not on the list. Type a number from 1 to {len(folders)}, or a folder.")
        return folders[int(text) - 1]

    asking.explain(
        "Each match is saved as a note. Obsidian, a free app, shows them as cards in columns.",
        rows=() if now else (*(f"{Path(f).name}: {f}" for f in folders[:-1]), last),
    )
    s.have["vault"] = asking.ask(
        "Where should your matches go?",
        now or "1",
        folder,
        hint="An Obsidian vault, or any folder." if now else "Type a number, or another folder.",
        told=lambda typed, chosen: "" if typed == chosen else f"Read as {chosen}.",
    )


def notes_line(s: Setup) -> str:
    return ui.short(Path(s.have["vault"]).expanduser() / (s.have.get("tracker_folder") or "Job search"))


def vaults() -> list[Path]:
    """Obsidian's own list of vaults, the open one first and then the last used. It is read, and never written.

    Obsidian keeps it in its system folder ("Data storage" in its help), and as a Flatpak or a Snap in that one's own.
    """
    home = Path.home()
    kept = [
        Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config"),
        home / ".var/app/md.obsidian.Obsidian/config",
        home / "snap/obsidian/current/.config",
    ]
    if sys.platform == "darwin":
        kept = [home / "Library/Application Support"]
    elif sys.platform == "win32":
        kept = [Path(os.environ.get("APPDATA") or home / "AppData/Roaming")]
    found: list[tuple[bool, float, Path]] = []
    for folder in kept:
        try:
            listed = json.loads(files.read_text(folder / "obsidian" / "obsidian.json"))["vaults"].values()
            found += [(not v.get("open"), -float(v.get("ts") or 0), Path(v["path"])) for v in listed]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue  # none there, or in a shape this version does not know: the question goes on without it
    return list(dict.fromkeys(path for _, _, path in sorted(found) if path.is_dir()))


CV_STEP = Step("Your CV", (ask_cv, find_name), cv_line)
NAME = Step("Your name", (ask_name,), name_line)
COUNTRY = Step("Where you live", (ask_country,), country_line)
WAYS = Step(
    "How you want to work",
    (ask_ways, ask_towns, ask_office_days),
    ways_line,
    lambda s: "work_setup" not in s.have or (in_an_office(s) and not s.have.get("commutable")),
)
KIND = Step(
    "Kinds of job",
    (ask_kinds,),
    lambda s: ", ".join(s.have.get("employment_types") or ["permanent"]).capitalize(),
    lambda s: "employment_types" not in s.have,
)
TITLES = Step("Job titles", (ask_titles, find_field), lambda s: ", ".join(s.have["job_titles"]))
FIELD = Step("Your field", (ask_field,), lambda s: s.have.get("field", ""))
NOTES = Step("Where your matches go", (ask_notes,), notes_line)
AI = Step("The AI", (lambda s: choose_ai.ask_ai(s.have, s.whole),), lambda s: choose_ai.ai_line(s.have))

SEARCHES = Step(
    "What job sites are asked for",
    (ask_searches,),
    lambda s: ", ".join(s.have.get("search_terms") or []),
    lambda s: not s.have.get("search_terms"),
)

SIX = (CV_STEP, COUNTRY, WAYS, KIND, TITLES, NOTES)
PAGE = (CV_STEP, NAME, COUNTRY, WAYS, KIND, TITLES, FIELD, NOTES, AI)


# ---------- going through them ----------


def first_setup(s: Setup) -> None:
    """The six questions and the page to check, for someone who has no settings yet."""
    steps = [step for step in SIX if step is not CV_STEP or s.cv is None]
    if s.cv:  # given with --from
        steps[0] = COUNTRY._replace(asks=(find_name, ask_country))
    if choose_ai.ready() != ["claude-code"]:
        steps.append(AI)
    ui.say(
        f"{len(steps)} questions, then a page to check your answers: about five minutes. Enter takes the answer in "
        "brackets, back returns to the question before, and Ctrl+C stops and keeps your answers.",
        indent="  ",
    )
    s.go_on()
    go_through(s, steps)
    s.have.setdefault("ai_provider", "claude-code")
    calls = settings.SETTINGS["max_calls_per_day"].default
    check(s, PAGE, f"Not asked, and used as they are: any salary, and up to {calls} calls to the AI a day.", steps[-1])


def go_through(s: Setup, steps: list[Step]) -> None:
    """Ask each step that has no answer yet, under a heading that says how far along it is."""

    done, first = next((n for n, step in enumerate(steps) if step.label not in s.answered), len(steps)), 0
    while done < len(steps):
        step = steps[done]
        ui.heading(f"{done + 1} of {len(steps)}. {step.label}" if len(steps) > 1 else step.label)
        try:
            step.ask(s, first)
        except asking.BackError:
            first = 0
            if done == 0:
                ui.warn("This is the first question.")
                continue
            done -= 1
            if find_name in steps[done].asks and s.name_from == "you":  # the CV was the question before your name
                first = 1
        else:
            done, first = done + 1, 0


def check(s: Setup, steps: tuple[Step, ...], note: str, last: Step | None = None) -> None:
    """Show every answer, and change any line by its number, until you say that it is right.

    `last` is the question that was asked last, which "back" returns to.
    """
    s.checking = True
    while True:
        ui.heading("Check your answers")
        for n, step in enumerate(steps, 1):
            ui.step(n, f"{step.label}: {step.line(s) or 'nothing yet'}")
        hint = f"{note} Type a number to change that line."
        while True:
            typed = ui.ask("Is this right?", "yes", hint=hint).strip().casefold().rstrip(".")
            if typed in ui.YES:
                return
            if typed.isdecimal() and 1 <= int(typed) <= len(steps):
                change(s, steps[int(typed) - 1])
                break
            if typed == asking.BACK and last:
                change(s, last)
                break
            ui.warn(f"Type a number from 1 to {len(steps)} to change that line, or press Enter when it is right.")
            hint = ""


def change(s: Setup, step: Step) -> None:
    """Ask one step again. "back" leaves its line as it was."""
    was = copy.deepcopy(s.have), s.cv, s.name_from
    ui.heading(step.label)
    try:
        step.ask(s)
    except asking.BackError:
        s.have, s.cv, s.name_from = was
        s.keep()


def fill_gaps(s: Setup) -> None:
    """Ask for what an older config.toml lacks and nothing can stand in for."""
    if not s.have.get("search_terms") and (plain := settings.plain_titles(s.have.get("job_titles"))):
        s.have["search_terms"] = plain
    if lacking := [step for step in (*PAGE, SEARCHES) if step.lacks(s)]:
        ui.say("Your settings lack an answer that only you can give.")
        go_through(s, lacking)


def again(s: Setup) -> None:
    """The page to check, for someone who is set up already."""
    more = f"{files.program()} init --only jobs asks about pay and what to leave out, --only skills about your skills"
    check(s, PAGE, f"The other settings are in {ui.short(settings_file.config_path())}. {more}.")


# ---------- what follows from the answers ----------


def worked_out(have: dict[str, Any]) -> dict[str, Any]:
    """The settings that follow from others, until you write them yourself."""
    titles, country = have["job_titles"], have.get("country") or "United Kingdom"
    plain = searches(titles) or titles
    return {
        "first_name": answers.first_name(have["applicant_name"]),
        "candidate": f"{article(plain[0])} {plain[0]} in {answers.the(country)}",
        "search_terms": plain,
        "locale": country_of(have)["locale"],
    }


def followed(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """`after`, with each setting that followed from the old answers following from the new ones. Your own words stay."""
    if not before:
        return worked_out(after) | after
    old = worked_out(before)
    return after | {k: v for k, v in worked_out(after).items() if before.get(k) == after.get(k) == old[k]}


def searches(titles: list[str]) -> list[str]:
    """What job sites are asked for, from the job titles: without a *, which a site would search for, and "a or b" as two."""
    plain = [part.replace("*", "") for title in titles for part in re.split(r"\s+or\s+", title, flags=re.I)]
    return settings.plain_titles(plain)


def article(words: str) -> str:
    """The "a" or "an" that goes before these words, by their first letter: right for "iOS developer" and "UX designer"."""
    return "an" if words[:1].lower() in "aeio" else "a"


def remembered_cv() -> Path | None:
    """Where the CV you gave last is, or None when none was or the file is damaged."""
    try:
        return Path(saved_files.load_state(CV_FILE, {})["path"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def remember_cv(path: Path) -> None:
    """Keep where your CV is, to offer it later. Its text is never kept there."""
    with contextlib.suppress(OSError):  # it only saves typing
        saved_files.save_state("cv.json", {"path": str(path.absolute())}, private=True)


# ---------- with nobody to ask ----------


def unasked(have: dict[str, Any]) -> dict[str, Any]:
    """Each setting that nobody has to answer, at its default. These are the ones a new config.toml writes out."""
    lists: tuple[str, ...] = (
        "personal_values",
        "personal_interests",
        "never",
        "off_stack_must_haves",
        "adjacent_stack",
        "outside_field",
    )
    lists += ("title_exclude", "claim_rules", "writing_guides", "watchlist")
    return {k: [] for k in lists} | {
        "elevator_pitch": "",
        "right_to_work": "",
        "employment": "",
        "doc_bans": settings.SETTINGS["doc_bans"].default,
        "locale": country_of(have)["locale"],
        "max_calls_per_day": settings.SETTINGS["max_calls_per_day"].default,
        "documents_dir": "",
    }


def new(have: dict[str, Any]) -> dict[str, Any]:
    """A first config.toml with these answers, and the default of everything else in it."""
    files_go = "/profile" if systems.in_image() else "~/Career"
    return {
        **unasked(have),
        **files.read_toml(files.SHIPPED / "config.example.toml"),
        **{"home": "", "currency": "", "salary_floor": 0, "strengths": [], "ai_provider": "claude-code"},
        **{"tracker_folder": "Job search", "run_days": "daily", "run_times": ["07:00"]},
        **{"evidence_file": f"{files_go}/Evidence.md", "master_cv": f"{files_go}/Master CV.html"},
        **followed({}, have),
    }


def defaults() -> dict[str, Any]:
    """The settings of --defaults, which are about a made-up person: nobody is there to say who they are for."""
    titles = ["software engineer", "software developer"]
    return new(
        {
            "applicant_name": EXAMPLE_NAME,
            "country": "United Kingdom",
            "work_setup": ["remote"],
            "employment_types": ["permanent"],
            "job_titles": titles,
            "strengths": titles,
            "field": "software engineering",
            "vault": "/vault" if systems.in_image() else "~/Notes",
        }
    )


def filled_in(raw: dict[str, Any]) -> dict[str, Any]:
    """What an older config.toml lacks, at its default, for --defaults. A stop when only you can say it."""
    out = {k: v for k, v in unasked(raw).items() if k not in raw}
    if not raw.get("search_terms") and (plain := settings.plain_titles(raw.get("job_titles"))):
        out["search_terms"] = plain
    ways = raw.get("work_setup") or ["remote"]
    out |= {
        k: v
        for k, v in {"home": "", "work_setup": ["remote"], "employment_types": ["permanent"]}.items()
        if k not in raw
    }
    if (office := OFFICE & set(ways)) and "commutable" not in raw:
        if not raw.get("home"):
            sys.exit(
                f"{' and '.join(sorted(office)).capitalize()} roles need a place you could get to. Add commutable to "
                f'{ui.short(settings_file.config_path())}, such as commutable = ["Leeds"], or run {files.program()} init '
                "without --defaults to be asked."
            )
        out["commutable"] = answers.towns(answers.nearby(raw["home"]))
    if "hybrid" in ways and "office_days_max" not in raw:
        out["office_days_max"] = 2
    return out
