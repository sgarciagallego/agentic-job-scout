"""Each name a user meets in more than one place, typed once: one vocabulary (decision 0009).

The board's columns, the card's fields and their labels, the options and result words of
`rolecrawl add` that do the same things, the alerts, the options' letters, and the rows of the Names
section of docs/commands.md. A rename here reaches every place below:

- tracker.py builds the base file's columns, filters and card labels from it;
- roles.py, watch.py, add.py, draft.py and publish.py read statuses, fields, alerts and result words from it;
- ui.py gives each option its short form from SHORT, and cli.py reads joined ones with it;
- scripts/build_reference.py writes the Names and Short options sections of docs/commands.md;
- tests/test_documentation.py holds the CSS snippet, the help, every command's options and the
  pages of the reference to it.

A name with one home and one use stays where it is used: a setting in settings.py, a command in
cli.COMMANDS, a role property with no label of its own in index_note.PROPERTIES. This module imports
nothing from the package, so any module can import it.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Literal, LiteralString, Self


@dataclass(frozen=True)
class Field:
    """A property of a note, and the label the board shows above its value: "" where no view shows one."""

    key: str
    label: str = ""

    @property
    def column(self) -> str:
        """How the base file names the property: note.<key>."""
        return f"note.{self.key}"


# On an Index note: the stylesheet shows five of its properties there. publish.py and layout.py write it, and cards.py
# leaves it out of a card's fingerprint.
INDEX_CLASS = "rolecrawl-index"
# The tag that rolecrawl gave an Index note before decision 0044. That fingerprint counts it still.
INDEX_TAG = "job-role"

# A status's pill has this class, then the status in lower case with hyphens: tracker.pill makes it so in the
# base's formula, and templates/job-tracker.css colours each one.
STATUS_CLASS = "jt-s-"


def status_class(status: str) -> str:
    """The CSS class of a status's pill: "To add" is jt-s-to-add."""
    return STATUS_CLASS + status.lower().replace(" ", "-")


# ---------- Adding an advert: the plus on To add, or rolecrawl add LINK ----------

# The column a card you add starts in, and the statuses the watcher moves it through.
TO_ADD = "To add"  # you, with the plus on it: add this advert
ADDING = "Adding"  # the watcher: the advert is being added
ADD_FAILED = "Add failed"  # the watcher: the reason is in the card's why_failed
ADDED = "Added"  # the watcher: the role exists, and the card's `added` links to it. No column: it leaves the board

# The card's fields, each beside the command line's word for the same thing.
ADVERT = Field("advert", "Advert link")  # the advert's link: a role's `advert` too
LINK = "LINK"  # how add's --help names an advert's link
DRAFT_WHEN_ADDED = Field("draft_when_added", "Draft when added")  # the card's checkbox
DRAFT_OPTION = "--draft"  # add's option for the same: the role is added at To draft
COMPANY_OPTION = "--company"  # the card's title
TEXT_OPTION = "--text"  # the card's body
DRY_RUN = "--dry-run"  # the rules only, writing nothing: on the command line only
CLAIMS_OPTION = "--claims"  # check's option for the claim check alone, which replaced the `claims` command
WHY_FAILED = Field("why_failed")  # the watcher's reason, at Add failed
ADDED_LINK = Field("added")  # the watcher's link to the role, at Added

# What rolecrawl add prints first on each result line. The card says the same by its status.
RESULT_ADDED = "added"  # the card goes to Added
RESULT_TRACKED = "already tracked"  # the card goes to Added, linking to the role the tracker had
RESULT_WOULD_ADD = "would add"  # --dry-run: nothing written
RESULT_FAILED = "failed"  # the card goes to Add failed
RESULT_SKIPPED = "skipped"  # Claude was out of reach, so the rest of the links were left
RESULTS = (RESULT_ADDED, RESULT_TRACKED, RESULT_WOULD_ADD, RESULT_FAILED, RESULT_SKIPPED)

# ---------- Drafting: a card moved into To draft, or rolecrawl draft ----------

TO_DRAFT = (
    "To draft"  # you, or add --draft: draft the CV and cover letter. Called Generate before 5.0.0 (decision 0009)
)
DRAFTING = "Drafting"  # the watcher: a draft is being written
DRAFT_FAILED = "Draft failed"  # the watcher: the reason is in the role's Application note
READY_TO_APPLY = "Ready to apply"  # the watcher: the drafts are written and checked
DRAFT_TAKES = "5 to 15 minutes"  # how long one usually takes. The README and the docs say it too: a test compares them

# Statuses a major release renamed, each with its new name. `rolecrawl init` renames them in the notes, after a
# backup, and every other command stops while a role's Index still has one (rename.py; decision 0009).
RENAMED = {"Generate": TO_DRAFT}  # 5.0.0 (decision 0009)


def current(status: str) -> str:
    """A status by its current name: an old one from RENAMED as its new one, any other as it is.

    After init's step, a device that has not synced the new board can still write an old name, which the
    watcher repairs. A reader that compares statuses before that goes through here.
    """
    return RENAMED.get(status, status)


# ---------- The rest of the board ----------

MOTIVATION = Field("motivation", "Motivation")  # you: one sentence on why you want the job, read by each draft
DEALBREAKER = Field("dealbreaker", "Dealbreaker")  # you: why you decided against it, counted by calibrate
# The company's own site: the advert or the research (website.py). What you type there is never changed.
WEBSITE = Field("website")
# What `dealbreaker` was called before decision 0044. It is read as well, until a major release drops it.
WHY_NOT = "why_not"

SHORTLISTED = "Shortlisted"  # a run, add or restore: a new role that fits
APPLIED = "Applied"
INTERVIEWING = "Interviewing"
OFFER = "Offer"
REJECTED = "Rejected"
NOT_APPLYING = "Not applying"  # you: the role leaves the board and is kept in Archive/
# The statuses of a role you applied for: its documents may be the ones the employer has.
SENT = (APPLIED, INTERVIEWING, OFFER, REJECTED)

# The board's columns, in order. scripts/check_change.py reads this list by its syntax tree, each name to its value.
STATUSES = [
    TO_ADD,
    ADDING,
    ADD_FAILED,
    SHORTLISTED,
    TO_DRAFT,
    DRAFTING,
    DRAFT_FAILED,
    READY_TO_APPLY,
    APPLIED,
    INTERVIEWING,
    OFFER,
    REJECTED,
    NOT_APPLYING,
]


def meant(status: str) -> str:
    """The status that someone who typed this one probably meant, or "" when none is close."""
    by_lower = {s.lower(): s for s in STATUSES}
    close = difflib.get_close_matches(status.lower(), by_lower, n=1, cutoff=0.75)
    return by_lower[close[0]] if close else ""


# The columns the watcher acts on when a card arrives in one: its help names each. In Shortlisted, one moved back.
WATCHED = (TO_ADD, SHORTLISTED, TO_DRAFT, APPLIED, NOT_APPLYING)

# ---------- Alerts: each title starts with ALERT ----------

ALERT = "rolecrawl: "
RUN_STOPPED = "the run stopped"
A_DRAFT_FAILED = "a draft failed"  # the name of its column
WAITING = "drafting and adding are waiting"  # the AI is out of reach. Status.md has a line of each of these names
DRAFT_WAITING = "drafting is waiting"  # it is for drafting alone, as at the limit of the model that drafts
ADD_WAITING = "adding is waiting"  # it is for adding alone, or a check before work stops adding
COULD_NOT_ADD = "an advert could not be added"
SKIPPING = "a card is being skipped"
CANNOT_ARCHIVE = "a card cannot be archived"  # Windows: a role's folder still refused after HELD_LIMIT
NOT_AGAIN = "a company was not researched again"  # a role moved back into To add keeps the research it had
RESEARCH_WAITING = "new research is waiting"  # a role's notes could not take it for watch.SAY_IT_WAITS
NO_COLUMN = "a card is on no column"  # its status is none of the board's, so the Pipeline does not show it
SETTINGS_WRONG = "your settings need fixing"  # the watcher keeps the ones from before until then
LISTS_WRONG = "your lists need fixing"  # a run or the watcher cannot start, as one of your own has a mistake
NOTE_KEPT = (
    "a note could not be finished"  # cut off by a stop, and changed or moved since: unfinished_notes.finish_writes
)
DRAFT_READY = "draft ready"  # one, by its role's name. More make "3 drafts ready" (notify.drafts_ready)
ALERTS = (
    RUN_STOPPED,
    A_DRAFT_FAILED,
    WAITING,
    DRAFT_WAITING,
    COULD_NOT_ADD,
    NOT_AGAIN,
    RESEARCH_WAITING,
    ADD_WAITING,
    SKIPPING,
    CANNOT_ARCHIVE,
    NO_COLUMN,
    SETTINGS_WRONG,
    LISTS_WRONG,
    NOTE_KEPT,
    DRAFT_READY,
)
# What an alert is about, as the setting notify_about names it. Every title above is a problem but for DRAFT_READY.
PROBLEMS = "problems"
# What each platform of company job boards is called in a sentence, by its name in companies.json
PLATFORMS = {
    "ashby": "Ashby",
    "breezy": "Breezy",
    "careers": "Careers pages",
    "greenhouse": "Greenhouse",
    "hibob": "HiBob",
    "lever": "Lever",
    "personio": "Personio",
    "pinpoint": "Pinpoint",
    "recruitee": "Recruitee",
    "smartrecruiters": "SmartRecruiters",
    "teamtailor": "Teamtailor",
    "workable": "Workable",
    "workday": "Workday",
}
NEW_ROLES = "new roles"
DRAFTS = "drafts"
NOTIFY_ABOUT = (PROBLEMS, NEW_ROLES, DRAFTS)
ONCE_FIXED = "Once that is fixed, the next run catches up."


class Reason(str):
    """Why something stopped or waits, as the terminal, a log and a note say it, with `short`, as an alert says it.

    An alert is read on a lock screen, so `short` is what happened in a few words, and one next step when there is one
    (decision 0059). It holds no text from the settings, no path to the vault and none of an AI's own words. An f-string,
    a str method and JSON give back the long text alone. So make what is built from a reason a Reason again, and save
    `short` beside a text that an alert may need later.
    """

    short: str

    def __new__(cls, text: str, short: str = "") -> Self:
        self = super().__new__(cls, text)
        self.short = short
        return self


def short(why: object, otherwise: str = "") -> str:
    """What an alert says of a reason or an error: its short form, or `otherwise`, or, with neither, its own text."""
    return str(getattr(why, "short", "") or otherwise or why)


class Plain(Reason):
    """A check's failure built only from fixed text and numbers, by `plain`: safe for a log or an alert.

    It quotes nothing from your letter, CV, evidence or settings, so a draft alert can show it.
    """


def plain(
    label: Literal["CV", "Cover letter"], template: LiteralString, *numbers: int, short: LiteralString = ""
) -> Plain:
    """A failure such as "CV: 3 pages, expected at most 2". The templates must be literals, and only numbers fill them.

    `short` is what the alert of a failed draft says of it, and is needed only for what can fail one: "the CV has 3
    pages, and may have 2".
    """
    if not all(type(n) is int for n in numbers):
        raise TypeError("only whole numbers can fill a plain failure")
    what = "the CV" if label == "CV" else "the cover letter"
    told = f"{short.format(*numbers, what=what)}. Its Application note says what to fix." if short else ""
    return Plain(f"{label}: " + template.format(*numbers), told)


# ---------- The Names section of docs/commands.md ----------


@dataclass(frozen=True)
class Name:
    """One row of the Names table: a thing you do or meet, on the board and on the command line.

    `board` and `command_line` are the row's cells, with {program} where the command is typed.
    `command` and `option` are what the row names on the command line, so a test can hold every
    option of every command to a row or to COMMAND_LINE_ONLY. `field` is the card field the
    option matches, whose label holds the option's word.
    """

    what: str
    board: str
    command_line: str
    command: str
    option: str = ""
    field: Field | None = None


NOT_ON_BOARD = "Not on the board"

NAMES = (
    Name("Add an advert you found", f"The plus on the {TO_ADD} column", "`{program} add <link>`", "add"),
    Name("The advert's link", f'The card\'s "{ADVERT.label}" field (`{ADVERT.key}`)', f"`{LINK}`", "add", LINK, ADVERT),
    Name(
        "Draft the role once it is added",
        f'The card\'s "{DRAFT_WHEN_ADDED.label}" checkbox (`{DRAFT_WHEN_ADDED.key}`). The role is added at {TO_DRAFT}',
        f"`{DRAFT_OPTION}`, which also adds it at {TO_DRAFT}",
        "add",
        DRAFT_OPTION,
        DRAFT_WHEN_ADDED,
    ),
    Name("The company's name", "The card's title", f"`{COMPANY_OPTION}`", "add", COMPANY_OPTION),
    Name(
        "The advert's text, when the page cannot be read",
        "The card's body, below the properties",
        f"`{TEXT_OPTION}`",
        "add",
        TEXT_OPTION,
    ),
    Name("Apply the rules only, writing nothing", NOT_ON_BOARD, f"`{DRY_RUN}`", "add", DRY_RUN),
    Name(
        "The role was written",
        f"The card goes to {ADDED}, with a link in `{ADDED_LINK.key}`",
        f"`{RESULT_ADDED}`",
        "add",
    ),
    Name(
        "The tracker has the role already",
        f"The card goes to {ADDED}, with a link to that role",
        f"`{RESULT_TRACKED}`",
        "add",
    ),
    Name(
        "It could not be added",
        f"The card goes to {ADD_FAILED}, with the reason in `{WHY_FAILED.key}`",
        f"`{RESULT_FAILED}`",
        "add",
    ),
    Name("Draft the CV and cover letter", f"Move the card into {TO_DRAFT}", '`{program} draft "<Company>"`', "draft"),
    Name("Bring back an archived role", NOT_ON_BOARD, '`{program} restore "<Company>"`', "restore"),
    Name(
        "Check only an application's claims",
        NOT_ON_BOARD,
        f'`{{program}} check {CLAIMS_OPTION} "<Company>"`',
        "check",
        CLAIMS_OPTION,
    ),
)

# Every other option of every command, which the board has no way to do: each is in no row above.
COMMAND_LINE_ONLY = {
    "demo": ("--folder",),
    "init": ("--defaults", "--force", "--from", "--only"),
    "run": ("--discover", "--dry-run", "--from", "--limit", "--no-discover", "--no-review"),
    "schedule": ("--off", "--show"),
    "discover": ("--dry-run",),
    "watch": ("--once", "--runs"),
    "migrate": ("--apply", "--dry-run"),
    "tracker": ("--dry-run",),
    "export": ("--output",),
    "preview": ("--all", "--no-open", "--theme", "--watch"),
    "status": ("--json",),
    "doctor": ("--report",),
}

# The letter of each option, by its long name. ui.Parser adds it to every command that has the option, so one letter
# means one thing in the whole program (decision 0031). A command's code names the long form only.
SHORT: dict[str, str] = {
    "--help": "-h",
    "--version": "-V",
    "--quiet": "-q",
    DRY_RUN: "-n",
    "--force": "-f",
    "--output": "-o",
    "--folder": "-F",
    "--defaults": "-y",
    "--from": "-i",
    "--only": "-O",
    "--limit": "-l",
    "--discover": "-D",
    DRAFT_OPTION: "-d",
    TEXT_OPTION: "-t",
    COMPANY_OPTION: "-c",
    CLAIMS_OPTION: "-C",
    "--show": "-s",
    "--off": "-x",
    "--runs": "-r",
    "--once": "-1",
    "--apply": "-a",
    "--theme": "-T",
    "--all": "-A",
    "--watch": "-w",
    "--json": "-j",
    "--report": "-R",
}

# The options every command takes: --help from argparse, the rest from cli.GLOBAL_OPTIONS.
EVERY_COMMAND = ("--help", "--no-color", "--no-input", "--quiet")

# The options whose short form is followed by a value: what comes after the letter is the value, not more letters.
WITH_VALUE = ("--output", "--folder", "--from", "--only", "--limit", TEXT_OPTION, COMPANY_OPTION, "--theme")

# The options with no letter, and why: only those that start with --no-. The words go in the reference.
NO_SHORT: dict[str, str] = {
    "--no-color": "By custom, an option that turns something off is typed in full",
    "--no-input": "The same",
    "--no-review": "The same. The obvious letter, `-n`, is `--dry-run`, which does review",
    "--no-discover": "The same",
    "--no-open": "The same",
}


def with_letter(option: str) -> str:
    """An option as the help shows it: "-q, --quiet", or the long name alone, set in as far, when it has no letter."""
    return f"{SHORT[option]}, {option}" if option in SHORT else f"    {option}"


def split_letters(typed: str) -> tuple[str, str]:
    """The letters in a short option or in several joined, and the value after them: -nq is ("nq", ""), -l5 ("l", "5").

    Two empty strings when it is anything else, such as a long option, a lone - or a letter no option has.
    """
    if not typed.startswith("-") or typed.startswith("--"):
        return "", ""
    known, with_value = set(SHORT.values()), {SHORT[o] for o in WITH_VALUE}
    for at, letter in enumerate(typed[1:], 1):
        if f"-{letter}" not in known:
            return "", ""
        if f"-{letter}" in with_value:
            return typed[1 : at + 1], typed[at + 1 :]
    return typed[1:], ""


# Deprecated aliases stay in cli.DEPRECATED, and removed commands, such as `claims` for `check --claims`, in
# cli.REMOVED: one home and one use each, read by cli.py and by the tests.
