#!/usr/bin/env python3
"""Draft a role's CV and cover letter, check them, and say whether they're ready.

Usage:
  ./rolecrawl draft "<Company or part of the role folder name>"

Moving a card into To draft on the board does the same thing (see watch.py). One role at a
time, start to finish:

1. Research the role in depth if that hasn't been done: its Application note must say what
   the employer wants most, with your evidence for each item.
2. Draft the cover letter from the whole advert, that list, the company's profile, your
   evidence and your own words, following prompts/draft-letter.md and your writing guides.
3. Tailor your master CV to the role, following prompts/draft-cv.md.
4. Save both as HTML in the role's documents folder and print them to PDF.
5. Check them: the checks `./rolecrawl check` runs, then a separate reading of whether the
   letter answers the top three things the employer wants, as far as your evidence allows,
   and whether it or the CV goes against a limit in your evidence. Code looks for words the
   letter shares with another of your letters or with the prompt's examples, and for the place
   to see your work, when your master CV gives one with a private value.
6. If a check fails, draft again with the failures listed, up to twice.

Every draft starts from scratch: an earlier draft for the role is never read, and goes to the bin (binned.py) once
Claude has written both documents of the new one.
The reasons for wanting the job that a letter relies on are inferred, so they're listed at
the top of the Application note's "Reasons to want this job" for you to check.
"""

from __future__ import annotations

import errno
import html
import json
import logging
import re
import sys
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from . import (
    binned,
    cards,
    check_look,
    files,
    layout,
    llm,
    look,
    names,
    places,
    read_back,
    render,
    research,
    roles,
    safe_html,
    theme,
    ui,
    yaml_text,
)
from .common import Config, NoteChangedError, change_note, config, end_work, keeps_settings, start_work
from .files import disk_full
from .publish import Role
from .verify_claims import names_a_tool, sources, text_of, years_to_mend
from .yaml_text import frontmatter, set_field

logger = logging.getLogger("draft")
ATTEMPTS = 3  # the first draft, then up to two more with the failed checks listed
WORDS_A_PAGE = 330  # a one-page letter under a name and contact block, at the master CV's type size
LETTER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "plan": {"type": "string"},
        "greeting": {"type": "string"},
        "paragraphs": {"type": "array", "items": {"type": "string"}},
        "sign_off": {"type": "string"},
        "reasons_used": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["plan", "greeting", "paragraphs", "sign_off", "reasons_used"],
}
CV_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"body_html": {"type": "string"}},
    "required": ["body_html"],
}
COVERAGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "want": {"type": "string"},
                    "answered": {"type": "string", "enum": ["Yes", "Partly", "No"]},
                    "sentence": {"type": "string"},
                },
                "required": ["want", "answered", "sentence"],
            },
        },
        "specific": {"type": "boolean"},
        "why_generic": {"type": "string"},
        "beyond": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "document": {"type": "string", "enum": ["letter", "cv"]},
                    "statement": {"type": "string"},
                    "limit": {"type": "string"},
                    "denied": {"type": "boolean"},
                },
                "required": ["document", "statement", "limit", "denied"],
            },
        },
    },
    "required": ["items", "specific", "why_generic", "beyond"],
}
LETTER_STYLE = safe_html.LETTER_STYLE
PLAIN_HEAD = (
    '<!doctype html>\n<html lang="{lang}">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n<style>\n'
    "@page {{ size: A4; margin: 18mm; }}\nbody {{ font-family: Arial, sans-serif; font-size: 10.5pt; line-height: 1.5; }}\n"
    "h1 {{ font-size: 20pt; margin: 0 0 12pt; }}\n</style>\n</head>\n<body>\n<h1>{name}</h1>\n"
)
UNREAD = "unread"  # Outcome.yours when `motivation` holds something in a form that cannot be read for certain
# Above the reasons the letter used, in Application: whose they are, by what you had written (Outcome.yours).
USED_FROM = {
    names.MOTIVATION.key: "**Used in the letter, which was given your motivation:**",
    roles.MY_NOTES: "**Used in the letter. Each is the AI's unless you gave it under My notes:**",
    "": f"**Used in the letter. Each is the AI's, not yours, as {names.MOTIVATION.label} was empty:**",
    UNREAD: f"**Used in the letter, which did not have your motivation, as {names.MOTIVATION.label} could not be read. "
    "Each is the AI's unless you gave it under My notes:**",
}
LOGGED_FROM = {
    names.MOTIVATION.key: "",
    roles.MY_NOTES: f" {names.MOTIVATION.label} was empty, so a reason for wanting the job is the AI's unless you gave "
    "it under My notes.",
    "": f" {names.MOTIVATION.label} was empty, so the reason for wanting the job is the AI's, not yours.",
    UNREAD: f" {names.MOTIVATION.label} could not be read, so the letter did not have it. Write it on one line, "
    "between double quotes, and draft again.",
}
# The same in the format of decision 0067, as one more thing to reread
REREAD_FROM = {
    names.MOTIVATION.key: "",
    roles.MY_NOTES: f"**The reason for wanting the job may be the AI's,** as {names.MOTIVATION.label} was empty. It is "
    "yours only if you gave it under My notes.",
    "": f"**The reason for wanting the job is the AI's, not yours,** as {names.MOTIVATION.label} was empty.",
    UNREAD: f"**The letter does not have your reason,** as {names.MOTIVATION.label} could not be read. Write it on one "
    "line, between double quotes, and draft again.",
}
USED = re.compile(r"(?m)^\*\*Used in the letter\b.*:\*\*$")  # any of these, or the one before decision 0039
# A value kept out of the HTML, such as [password]: one lower-case word in square brackets, filled from secrets_file.
PLACEHOLDER = re.compile(r"\[([a-z][a-z0-9_]*)\]")
# A reason that would fit another company, when it is the one you wrote: a note to reread, never a failure
YOUR_REASON = (
    "Cover letter: the reason for applying is your own, and would fit another company too. "
    f"A detail about this company in {names.MOTIVATION.label} would make it stronger"
)
NEXT_STEP = (
    f"Edit the HTML and save it to have it checked again, or move the card into {names.TO_DRAFT} for a new draft."
)


class DraftError(RuntimeError):
    """A draft that can't be started or finished; the message is what to fix."""


# What to do about a CV and cover letter that stayed when their card was moved back (decision 0042)
TO_BIN_THEM = f"To put them in the bin, move the card to {names.READY_TO_APPLY}, wait ten seconds, and move it back."


@dataclass
class Outcome:
    """How a draft ended: the files written, what failed and what to reread."""

    files: list[Path] = field(default_factory=list)
    bad: list[str] = field(default_factory=list)
    warn: list[str] = field(default_factory=list)
    fitted: list[str] = field(default_factory=list)  # which documents were set tighter to fit, and how
    reasons: list[str] = field(default_factory=list)
    yours: str = ""  # what of yours the letter was given on why you want the job: a key of USED_FROM
    # Why no draft can be written right now (not signed in, a usage limit, the budget): the card waits in To draft.
    paused: str = ""
    paused_for_day: bool = False  # paused for the day's limit of calls: the watcher waits until midnight
    researching: bool = False  # it paused in the research before the draft, which a role that has its own does not need
    # The role was moved or archived while it was drafted: nothing was saved, and there's nothing for you to fix.
    moved: str = ""
    # The vault went away while it was drafted: the card is still in Drafting, and is drafted again once it is back.
    away: roles.VaultAwayError | None = None

    @property
    def ok(self) -> bool:
        return not self.bad and not self.moved and not self.away


# ---------- what the drafts are written from ----------


def guides(cfg: Config) -> str:
    """Your writing guides, one after another: how you write and what your writing must never do."""
    parts = []
    for entry in cfg.get("writing_guides") or []:
        path = Path(entry).expanduser()
        if not path.is_file():
            raise DraftError(
                f"writing_guides names {entry}, and there's no file there. Fix or remove it in config.toml."
            )
        parts.append(f'<guide file="{path.name}">\n{files.own_text(path).strip()}\n</guide>')
    return "\n\n".join(parts)


def want_rows(application: str) -> list[list[str]]:
    """The rows of the table under "What they want most", each as its cells: rank, want, evidence, strength."""
    table = roles.sections(application)[1].get(roles.WANT, "")
    rows = [
        [c.strip() for c in line.strip().strip("|").split("|")] for line in table.splitlines() if line.startswith("|")
    ]
    return [r for r in rows if len(r) >= 3 and not set(r[1]) <= set("-: ") and r[0].strip("# ").isdigit()]


def top_wants(application: str, most: int = 3) -> list[str]:
    """The first few things under "What they want most", each in the advert's words."""
    return [r[1] for r in want_rows(application)[:most]]


def lacked(application: str, answers_in: str = f'"{roles.LETTER_GAPS}" in the Application note') -> dict[str, str]:
    """The things under "What they want most" that the research rates a Gap, each with where its answer is.

    A note from before the research wrote an answer to have ready, or from your own older prompt, has none to point to.
    """
    ready = "**If they ask:**" in roles.sections(application)[1].get(roles.LETTER_GAPS, "")
    where = f". {answers_in} has an answer to have ready" if ready else ""
    return {r[1]: where for r in want_rows(application) if r[-1].strip("*_ ").lower() == "gap"}


UNFILLED = "[Your name]"  # in the template of a master CV, until you replace it


def master_parts(cfg: Config) -> tuple[str, str]:
    """The master CV split at its first section: (everything up to it, with the name and contact details; the rest)."""
    path = cfg.get("master_cv_path")
    if not path:
        raise DraftError("A CV is tailored from your master CV: set master_cv in config.toml to its HTML file.")
    if not Path(path).is_file():
        raise DraftError(
            f"Your master CV is not at {ui.short(Path(path))}, where master_cv in config.toml says it is. Put it back, "
            f"or run {files.program()} init for a new page to fill in."
        )
    text = files.own_text(Path(path))
    m = re.search(r"(?i)<h2\b", text)
    if not m:
        raise DraftError(
            f"{ui.short(path)} has no <h2> section headings, so there's nowhere to split the header from the CV."
        )
    if UNFILLED in text:
        raise DraftError(f"{ui.short(path)} is still the template. Fill in your master CV there, then try again.")
    return text[: m.start()], text[m.start() :]


def other_openings(cfg: Config, folder: Path) -> list[str]:
    """How your other cover letters open, so a new one doesn't open the same way."""
    out = []
    for other in sorted(roles.documents_folder(cfg, folder.name).parent.glob("*/* - Cover letter (*).html")):
        if other.parent.name != folder.name:
            paragraphs = letter_paragraphs(other.read_text(encoding="utf-8"))
            if paragraphs:
                out.append(paragraphs[0])
    return out


def letter_paragraphs(page: str) -> list[str]:
    """The paragraphs of a cover letter's HTML as plain text, without the greeting and sign-off."""
    body = page.split('<div class="letter">', 1)[-1]
    paras = [
        html.unescape(re.sub(r"<[^>]+>", "", p)).strip()
        for p in re.findall(r"(?s)<p(?![^>]*class=\"sig\")[^>]*>(.*?)</p>", body)
    ]
    return [p for p in paras if len(p.split()) > 6]


def brief(cfg: Config, folder: Path, index: str) -> tuple[str, str]:
    """What a draft is written from: (what stays the same for every role, what is about this one).

    `index` is the role's Index note, read once, so the letter and its checks are given the same words of yours.
    """

    def note(name: str) -> str:
        path = folder / f"{name}.md"
        return files.note_text(path) if path.is_file() else ""

    application = roles.sections(layout.working_notes(folder))[1]
    head, body = master_parts(cfg)
    same = "\n\n".join(
        part
        for part in (
            f"<about_them>\n{research.about_you(cfg)}\n</about_them>",
            f"<evidence>\n{files.read_text(Path(cfg['evidence_file']))}\n</evidence>",
            f"<master_cv>\n{head}{body}\n</master_cv>",
            guides(cfg),
        )
        if part
    )
    prepared = "\n\n".join(f"## {h}\n\n{application[h]}" for h in roles.PREPARED if application.get(h))
    mine = your_words(index)
    role = Role(folder / f"{roles.INDEX}.md", False, index)
    employer, title = role.value("company"), role.value("role")
    # On lines of their own, and out of an older Ad note's title, so every draft is told them once.
    told = [f"{label}: {value}\n" for label, value in (("Company", employer), ("Job title", title)) if value]
    advert = "".join([*told, "\n"] if told else []) + roles.without_title(
        note(roles.AD), roles.title_line(employer, title)
    )
    profile = "\n\n".join(f"## {h}\n\n{application[h]}" for h in layout.PROFILE if application.get(h))
    # The advert is a stranger's words, and pasted text can reach the Ad note: kept in a block it cannot close.
    # The research is Claude's words from web pages it read, so its two blocks are built the same way.
    this = (
        f"{outside('advert', advert[:20000])}\n\n{files.DATA.format('advert')}\n\n"
        f"{outside('application_notes', prepared)}\n\n{outside('company', profile)}"
    )
    if mine:
        this += f"\n\n<my_notes>\n{mine}\n</my_notes>"
    return same, this


# The blocks the drafting and checking prompts are made of, and the parts of draft-letter.md. None may open or close inside text you did not write,
# in any spelling Claude could take for it, with a full-width less-than sign (U+FF1C) too.
BLOCKS = re.compile(
    r"[<\uff1c](\s*/?\s*(?:about_them|evidence|master_cv|guide|advert|application_notes|company|my[\s_-]?notes"
    r"|other_openings|wants|letter|cv|task|structure|gaps|examples?|rules|answer|your_answer)\b)",
    re.I,
)


def unblocked(text: str) -> str:
    """Text you did not write, with every tag of the prompts' blocks escaped (BLOCKS)."""
    return BLOCKS.sub(r"&lt;\1", text)


def outside(tag: str, text: str) -> str:
    """Text you did not write, in a <tag> block it cannot close or open another in (files.as_data).

    Above all a <my_notes> block: the drafting prompts follow it as your own words.
    """
    return files.as_data(tag, unblocked(text))


def my_notes(index: str) -> str:
    """What you wrote under "My notes" in a role's Index, without the line a new note starts with.

    Read from below the last line that is that heading and nothing else: it is the Index's last section, and
    text Claude wrote above it could hold the same words, to pass itself off as yours.
    """
    parts = re.split(rf"(?m)^## {re.escape(roles.MY_NOTES)}[ \t]*$", index)
    text = parts[-1] if len(parts) > 1 else ""
    for placeholder in (roles.YOUR_NOTES, *roles.EARLIER_YOUR_NOTES):
        text = text.replace(placeholder, "")
    return text.strip()


def motivation(index: str) -> str:
    """The sentence you wrote in a role's `motivation`, on one line, unable to close or open a prompt's block.

    "" when it is empty, and when motivation_unread says it cannot be read.
    """
    return " ".join(unblocked(yaml_text.read(index, names.MOTIVATION.key) or "").split())


def motivation_unread(index: str) -> bool:
    """Whether `motivation` holds something in a form that cannot be read for certain: never the same as empty."""
    return yaml_text.read(index, names.MOTIVATION.key) is None


def whose_reason(index: str) -> str:
    """What of yours the letter has on why you want the job, as a key of USED_FROM."""
    if motivation_unread(index):
        return UNREAD
    return names.MOTIVATION.key if motivation(index) else roles.MY_NOTES if my_notes(index) else ""


def your_words(index: str) -> str:
    """What the drafting prompts get as <my_notes>: your motivation, labelled, then what is under My notes."""
    why = motivation(index)
    return "\n\n".join(filter(None, (f"Why I want this job: {why}" if why else "", my_notes(index))))


# ---------- the two documents as HTML ----------


def linked(text: str) -> str:
    """Plain text as HTML: escaped, with Markdown links as <a> and [name] placeholders kept for render.py to fill."""

    def words(part: str) -> str:
        return PLACEHOLDER.sub(r'<span class="todo">[\1]</span>', html.escape(part, quote=False))

    out, at = [], 0
    for m in re.finditer(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", text):
        # A placeholder in the address stays as it is, and fails the draft (render.misplaced).
        out += [words(text[at : m.start()]), f'<a href="{html.escape(m.group(2))}">{words(m.group(1))}</a>']
        at = m.end()
    return "".join([*out, words(text[at:])])


def letter_html(cfg: Config, company: str, letter: dict[str, Any], role: str = "") -> str:
    """The cover letter's page: your master CV's header and the look that is set, then the letter."""
    name = cfg["applicant_name"]
    title = f"{name}, Cover letter ({company})"
    master = render.master_html(cfg)
    try:
        head, _ = master_parts(cfg)
        head = re.sub(r"(?is)<title>.*?</title>", f"<title>{html.escape(title)}</title>", head, count=1)
        head = head.replace("</style>", f"\n{LETTER_STYLE}\n</style>", 1) if ".letter" not in head else head
        head = theme.dressed(head, cfg, master, letter=True) + theme.opening(cfg, master, company, role)
    except DraftError:
        head = PLAIN_HEAD.format(lang=cfg.get("locale", "en-GB"), title=html.escape(title), name=html.escape(name))
    first = name if theme.applies(cfg, master) else cfg.get("first_name") or name.split()[0]
    lines = [f"<p>{linked(letter['greeting'].strip())}</p>"]
    lines += [f"<p>{linked(p.strip())}</p>" for p in letter["paragraphs"] if p.strip()]
    lines.append(f'<p class="sig">{linked(letter["sign_off"].strip())}<br>{html.escape(first)}</p>')
    return head + '<div class="letter">\n' + "\n".join(lines) + "\n</div>\n</body>\n</html>\n"


def cv_html(cfg: Config, company: str, body: str) -> str:
    """The tailored CV's page: your master CV's header and the look that is set, then the tailored sections."""
    body = body.replace("\x00", "")  # a browser and the cleaner drop it, so it could split a name looked for here
    if re.search(r"(?i)<\s*(script|style|html|head|body|iframe|link)\b", body):
        raise DraftError("the CV came back with a script or other page parts it must not have, so it was not kept.")
    head, _ = master_parts(cfg)
    title = f"{cfg['applicant_name']}, CV ({company})"
    head = re.sub(r"(?is)<title>.*?</title>", f"<title>{html.escape(title)}</title>", head, count=1)
    # Cleaned as it's saved, not only as it's printed: you open this file, and a server may show it.
    master = render.master_html(cfg)
    return theme.dressed(head, cfg, master) + safe_html.cleaned(body.strip(), master) + "\n</body>\n</html>\n"


# ---------- the checks only a drafted letter needs ----------


@dataclass(frozen=True)
class Work:
    """What the reading compares the drafts with: the CV's text, your evidence file and your words on the role."""

    cv: str
    evidence: str
    notes: str = ""

    @classmethod
    def of(cls, cfg: Config, cv: Path, index: str) -> Work:
        """The work for one role: its drafted CV, your evidence file, and what you wrote in its Index."""
        evidence = files.read_text(Path(cfg["evidence_file"]))
        return cls("\n".join(text_of(cv)), evidence, your_words(index))

    def blocks(self) -> str:
        """Each as a block of data that nothing inside it can close."""
        given = [("cv", self.cv), ("evidence", self.evidence), ("my_notes", self.notes)]
        return "\n\n".join(outside(tag, text) for tag, text in given if text)


def read_coverage(
    cfg: Config, wants: list[str], paragraphs: list[str], work: Work | None = None
) -> tuple[dict[str, str | None], dict[str, Any]]:
    """One reading: each want's answer (None when the reading left it out), and the whole answer."""
    listed = "\n".join(f"{i}. {w}" for i, w in enumerate(wants, 1))
    # The wants come from research and the letter from Claude: neither may end its block and answer for the reading.
    blocks = [outside("wants", listed), outside("letter", "\n".join(paragraphs))]
    if work:
        blocks.insert(0, work.blocks())  # the long part first, as Anthropic's prompting guide asks
    prompt = "\n\n".join([*blocks, "Return the JSON."])
    found = llm.verdict(files.prompt("draft-check"), prompt, COVERAGE_SCHEMA, by=llm.chosen(cfg, "reading"))
    items = found.get("items") or []
    # Read by position, as the wants were numbered.
    return {w: items[i].get("answered") if i < len(items) else None for i, w in enumerate(wants)}, found


QUOTED_WORDS = 3  # fewer could stand anywhere, so they prove nothing: "Excel: one year" is three
NEARLY = 0.8  # how alike a stretch of a draft and a quotation of it must be, from 0 to 1, to be the same sentence


def words_of(text: str) -> list[str]:
    """A text's words in lower case, with every apostrophe the same, to compare two texts by."""
    return re.findall(r"\w+(?:'\w+)*", html.unescape(text).replace("\u2019", "'").lower())


def quoted(part: str, text: str) -> bool:
    """Whether `part`, of three words or more, is in `text` word for word. An ellipsis may stand for words left out."""
    whole = f" {' '.join(words_of(text))} "
    pieces = [" ".join(words_of(p)) for p in re.split(r"\.{3}|\u2026", part)]
    enough = len(" ".join(pieces).split()) >= QUOTED_WORDS
    return enough and all(f" {p} " in whole for p in pieces if p)


def nearly_quoted(part: str, text: str) -> bool:
    """Whether some stretch of `text` has nearly the words of `part`: one changed, or one or two left out."""
    words, whole = words_of(part), words_of(text)
    stretches = (whole[i : i + len(words)] for i in range(max(1, len(whole) - len(words) + 1)))
    return bool(words) and any(SequenceMatcher(None, words, s, autojunk=False).ratio() >= NEARLY for s in stretches)


def beyond_limits(found: dict[str, Any], paragraphs: list[str], work: Work) -> tuple[list[str], list[str]]:
    """Failures and warnings for the statements a reading says go against a limit in your evidence, each once.

    One fails only when the reading says it cannot be true and both its quotations are really there. A
    reading can be wrong, and a failure costs a draft, so anything less is a warning to reread. A statement
    that neither document makes, even nearly, is dropped: there is nothing to point at.
    """
    texts = {"Cover letter": "\n".join(paragraphs), "CV": work.cv}
    said_of: dict[tuple[str, str], tuple[bool, str]] = {}
    for item in found.get("beyond") or []:
        statement, limit = (" ".join(str(item.get(k) or "").split()) for k in ("statement", "limit"))
        labels = sorted(
            texts, key=lambda label: (label == "CV") != (item.get("document") == "cv")
        )  # the one named first
        exact = next((label for label in labels if quoted(statement, texts[label])), None)
        label = exact or next((label for label in labels if nearly_quoted(statement, texts[label])), None)
        if not label:
            continue
        sure = bool(exact) and item.get("denied") is True and quoted(limit, work.evidence)
        key = label, " ".join(words_of(statement))
        if key not in said_of or (sure and not said_of[key][0]):
            said_of[key] = sure, f'"{statement[:160]}" Your evidence says: "{limit[:200]}"'
    fails = [f"{key[0]}: goes against a limit in your evidence: {s}" for key, (sure, s) in said_of.items() if sure]
    warns = [
        f"{key[0]}: may go beyond your evidence, so read it again: {s}"
        for key, (sure, s) in said_of.items()
        if not sure
    ]
    return fails, warns


def coverage(
    cfg: Config,
    wants: list[str],
    paragraphs: list[str],
    work: Work | None = None,
    gaps: Mapping[str, str] | None = None,
    yours: str = "",
) -> tuple[list[str], list[str]]:
    """What a separate reading finds wrong with the drafts, as failures and warnings. Both empty when it finds nothing.

    It asks what the letter leaves unanswered and, given your `work`, what goes against its limits. A want in
    `gaps`, from `lacked`, is a warning when left out: with nothing near it in your evidence, silence is right.
    So is a reason for applying that would fit another company, when the letter had your motivation (`yours`, from
    `whose_reason`): a new draft would only be given the same sentence again.

    A want the reading leaves out is asked about once more on its own. One still left out
    fails the draft as the check's gap, not the letter's: it starts "Coverage check", so it
    isn't sent back to the writer as something to fix.
    """
    if not wants:
        return [], []
    gaps = gaps or {}
    if "`beyond`" not in files.prompt("draft-check"):
        work = None  # your own copy of the prompt, from before it asked about limits: it is not made to guess
    try:
        answers, found = read_coverage(cfg, wants, paragraphs, work)
        if missing := [w for w, a in answers.items() if a is None]:
            answers |= read_coverage(cfg, missing, paragraphs)[0]
    except llm.UnavailableError:
        raise
    except llm.ClaudeError as e:  # the drafts are written and paid for by now, so they are kept
        return [f"Coverage check: nothing compared the letter with what they want most. {e}"], []
    bad = []
    for want, answered in answers.items():
        if answered is None:
            bad.append(f'Coverage check: the check never said whether it answers something they want most: "{want}"')
        elif answered == "No" and want not in gaps:
            bad.append(f'Cover letter: leaves something they want most unanswered: "{want}"')
    fails, warns = beyond_limits(found, paragraphs, work) if work else ([], [])
    if found.get("specific") is False:
        if yours == names.MOTIVATION.key:
            warns.append(YOUR_REASON)
        else:
            why = found.get("why_generic", "")
            bad.append(f"Cover letter: the reason for applying would fit another company: {why}")
    left_out = [
        f"Cover letter: leaves out something they want most that your evidence lacks: {want}{gaps[want]}"
        for want, answered in answers.items()
        if answered == "No" and want in gaps
    ]
    return bad + fails, left_out + warns


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) >= 8 and "http" not in s]


def repeats(paragraphs: list[str], openings: list[str]) -> list[str]:
    """Failures for an opening that another of your letters already uses, sentence for sentence."""
    if not paragraphs:
        return []
    used = {re.sub(r"\W+", " ", s).lower().strip() for o in openings for s in sentences(o)}
    mine = [s for s in sentences(paragraphs[0]) if re.sub(r"\W+", " ", s).lower().strip() in used]
    return [f'Cover letter: opens with a sentence another of your letters uses: "{s[:90]}"' for s in mine]


# Words any letter may hold, which say nothing about where a run of words came from.
COMMON = frozenset(
    words_of(
        "a an the this that these those it its i i'm i've i'd i'll me my you your you're we our they their he she his her "
        "and or but so as if than then of in on at to for from with by into over about after before through between "
        "is are was were be been being am do does did done have has had having can could will would should may might "
        "not no more most one two three four five six seven eight nine ten all each every both other last latest next "
        "who which what when where how why there here now also just like want need make made making work working worked "
        "role job post position team applying apply application years year experience field help new know"
    )
)
ECHO_WORDS = 5  # the shortest run of words that counts
ECHO_OWN = 2  # how many of its words must be the example's own


def echoes(paragraphs: list[str], rules: str, given: str) -> list[str]:
    """Failures for a run of words the letter shares with the prompt's own examples, each run once and whole.

    A run counts from five words on when two of them are neither COMMON nor in what the letter was written from
    (`given`). One that stands in `given` as it is never counts: it's the person's or the advert's.
    """
    shown = [words_of(e.partition(":\n")[2]) for e in re.findall(r"(?s)<example>(.*?)</example>", rules)]
    sizes = range(ECHO_WORDS, max(map(len, shown), default=0) + 1)
    runs = {tuple(e[i : i + n]) for e in shown for n in sizes for i in range(len(e) - n + 1)}
    source = words_of(given)
    known, whole = COMMON | set(source), f" {' '.join(source)} "
    bad = []
    for words in map(words_of, paragraphs):
        at = 0
        while at < len(words):
            run = next((r for n in reversed(sizes) if (r := tuple(words[at : at + n])) in runs), ())
            if len(set(run) - known) >= ECHO_OWN and f" {' '.join(run)} " not in whole:
                bad.append(
                    f'Cover letter: uses words from the prompt\'s own examples: "{" ".join(run)}". Say it another way'
                )
            at += len(run) or 1
    return bad


# A web address in a page's text, in full or as "you.example/work". Never part of an email address, nor "Node.js".
ADDRESS = re.compile(
    r"(?<![\w@.-])(?:https?://)?(?:[\w-]+\.)+(?!js\b)[^\W\d_]{2,}\b(?![\w.+-]*@)(?:[/?#][^\s<>()\[\]\"\u2019\u201d]*)?",
    re.I,
)
BESIDE = 40  # the most characters before a private word, from its address or the private word before: " (password: "
DIVIDER = re.compile(r"[|\u2022\u00b7]")  # what sets the parts of a contact line apart: a bar, a bullet or a middle dot
# The names of private values that open something, alone or at the end of a longer one: [password], [site_login]. Any
# other name asks for nothing, so a [street] beside an address is never pushed into a letter. A pin counts only alone,
# as [nmc_pin] is a nurse's registration number.
OPENS = re.compile(
    r"(?:^|_)(?:pass(?:word|code|phrase|wd)?|pwd?|login|user(?:_?name)?|access_?code|key|token)(?:_?\d+)?$|^pin$"
)
LINK = re.compile(r"""(?is)<a\b[^>]*?\bhref\s*=\s*["'](https?://[^"'\[]+)["'][^>]*>(.*?)</a>""")


def shown(page: str) -> str:
    """A page's visible text, a line for each block, with each web link's address on both sides of the link's own text.

    An address in that text gives way to the link's: "you.example" may be all that a link to you.example/work shows.
    """
    from .check_docs import INLINE  # here, as draft does, so importing draft stays light

    page = re.sub(r"(?is)<!--.*?-->|<(style|script|head)\b.*?</\1>", " ", page)
    page = LINK.sub(lambda a: f" {a[1]} {ADDRESS.sub(lambda _: a[1], a[2])} {a[1]} ", page)
    page = re.sub(rf"(?i)</?(?:{INLINE})\b[^>]*>", "", re.sub(r"\s+", " ", page))
    return html.unescape(re.sub(r"<[^>]*>", "\n", page))


def same_address(address: str) -> str:
    """An address in the form its spellings share: no scheme, "www." or closing slash, in lower case."""
    return re.sub(r"^(?:https?://)?(?:www\.)?", "", address.lower()).rstrip("/.,;:!?")


def work_places(master: str, private: set[str]) -> list[tuple[str, str]]:
    """Each web address your master CV puts a private value beside, with the value's name: (address, "password").

    `private` has the names of your private values: any other word in square brackets is your own text. Only a name in
    OPENS counts. The two are in one block, the address first, and never in one piece. A value is beside the nearest
    address before it, and may follow another value of that address.
    """
    found: dict[tuple[str, str], str] = {}
    for line in shown(master).splitlines():
        last = 0  # where the last value that counted ends
        for word in PLACEHOLDER.finditer(line):
            before = [a for a in ADDRESS.finditer(line, 0, word.start()) if not names_a_tool(a[0])]
            if not before or word[1] not in private or not OPENS.search(word[1]):
                continue
            address, between = before[-1], line[max(before[-1].end(), last) : word.start()]
            if address.end() < word.start() and len(between) <= BESIDE and not DIVIDER.search(between):
                last = word.end()
                found.setdefault((same_address(address[0]), word[1]), address[0].rstrip(".,;:!?"))
    return [(address, word) for (_, word), address in found.items()]


def work_left_out(cfg: Config, letter: Path) -> list[str]:
    """Failures for a letter that leaves out one of your `work_places`, or the private word that opens it.

    Only the letter's own text counts, not your contact details above it. The word is named, never its value.
    """
    text = shown(letter.read_text(encoding="utf-8").split('<div class="letter">', 1)[-1])
    given = {same_address(a[0]) for a in ADDRESS.finditer(text)}
    bad = []
    for address, word in work_places(render.master_html(cfg), render.asked_for(cfg)):
        missing = [address] if same_address(address) not in given else []
        missing += [f"[{word}]"] if f"[{word}]" not in text else []
        if missing:
            bad.append(
                f"Cover letter: does not say where to see your work: add {' and '.join(missing)}, as your master CV "
                f"gives {address} with [{word}] beside it"
            )
    return bad


def said(e: BaseException) -> str:
    """What went wrong, in words for a note or an alert: our own messages as written, anything else named plainly."""
    if isinstance(e, (DraftError, binned.BinError, render.RenderError, llm.ClaudeError, SystemExit)):
        return str(e)
    if isinstance(e, FileNotFoundError) and e.filename:
        return f"{e.filename} is missing or not installed, and a draft needs it."
    if disk_full(e):  # a write that finds no room can name no file
        return "the disk is full. Free some space first."
    if isinstance(e, OSError) and e.filename and e.strerror:
        where = ui.short(Path(e.filename).parent)
        check = (
            " Check that you may write to that folder." if e.errno in (errno.EACCES, errno.EPERM, errno.EROFS) else ""
        )
        return f"A file in {where} could not be read or saved: {e.strerror}.{check}"
    logger.exception("the draft stopped unexpectedly")
    return "something unexpected went wrong. The log has the details, so this can be reported as a bug."


def preflight(cfg: Config, printed: bool = True) -> None:
    """Stop before any work or any file is moved if a draft couldn't finish: a setting or a tool is missing.

    One that is not to be `printed` needs no browser.
    """
    master_parts(cfg)
    guides(cfg)
    if not Path(cfg["evidence_file"]).is_file():
        raise DraftError(f"evidence_file in config.toml names {cfg['evidence_file']}, and there's no file there.")
    files.own_text(Path(cfg["evidence_file"]))
    if not printed:
        return
    try:
        render.browser()
    except render.RenderError as e:
        raise DraftError(str(e)) from e


def stop_if_unreachable(cfg: Config) -> None:
    """Stop when the AI's program, package, key or sign-in is missing. It asks nothing."""
    llm.signed_in(llm.chosen(cfg, "drafts"))


def stop_if_it_cannot_start(cfg: Config, folder: Path, index: str) -> None:
    """Stop before a role's card moves when no draft could come of it, so the card never says that one failed.

    `index` is the text of its Index note.
    """
    preflight(cfg)
    if needs_research(folder):
        research.advert_of(folder, index)
    stop_if_unreachable(cfg)


def needs_research(folder: Path) -> bool:
    """Whether draft() researches this role first: it was not yet, or before the ranked list of what they want existed."""
    return not top_wants(layout.working_notes(folder))


# ---------- one draft, start to finish ----------


def company_of(folder: Path, index: str) -> str:
    """The company in a role's Index note, or its folder's name when you cleared it."""
    return frontmatter(index, "company") or folder.name


def page_paths(cfg: Config, folder: Path, company: str) -> tuple[Path, Path]:
    """Where the pages of a role's CV and cover letter are saved."""
    docs = roles.documents_folder(cfg, folder.name)
    cv, letter = roles.draft_names(cfg["applicant_name"], company)
    return docs / cv, docs / letter


def earlier(cfg: Config, folder: Path, company: str) -> tuple[list[Path], list[Path]]:
    """What a new draft takes the place of: the pages and PDFs of the one before it, then any other file with a name
    it needs, which may be yours. Whatever else is in the folder is left alone.
    """
    docs = roles.documents_folder(cfg, folder.name)
    found = sorted(docs.iterdir()) if docs.is_dir() else []
    drafts = binned.drafts_among(found, roles.drafted_names(cfg["applicant_name"], company))
    new = {name for page in page_paths(cfg, folder, company) for name in (page.name, page.with_suffix(".pdf").name)}
    return drafts, [p for p in binned.in_the_way(found, new) if p not in drafts]


def look_first(cfg: Config) -> None:
    """Print the master CV as a draft would be: stop when none could be made, and warn of what does not load."""
    try:
        stop, warnings = check_look.before_drafting(cfg, *master_parts(cfg))
    except render.RenderError as e:
        raise DraftError(str(e)) from e
    if stop:
        raise DraftError(stop)
    for warning in warnings:  # without your words in the log: the report and the role's note quote them
        logger.warning("%s", warning.plain if isinstance(warning, read_back.Fault) else warning)


def stop_if_stuck(cfg: Config, folder: Path, company: str, printed: bool = True) -> None:
    """Stop before the AI is paid for anything when the new draft could not be saved or printed, or the earlier one
    not moved.

    A path can be too long for Windows with long paths off, and one that is moved goes deeper. There too, another
    program can hold a file of the earlier draft. On any system, a folder can refuse what is written, or not be one.
    """
    docs, pages = roles.documents_folder(cfg, folder.name), page_paths(cfg, folder, company)
    called = [p.name for p in pages]
    moved = [*binned.paths(cfg, docs, binned.DRAFT, called), *binned.kept_paths(docs, called)]
    files.stop_if_too_long([*pages, *moved], binned.to_shorten(cfg))
    drafts, others = earlier(cfg, folder, company)
    binned.stop_if_held([*drafts, *others])
    sent = bool(drafts) and binned.was_sent(cfg, folder.name, files.note_text(folder / f"{roles.INDEX}.md"))
    binned.stop_if_refused(cfg, docs, to_bin=bool(drafts) and not sent, to_keep=bool(others) or sent)
    if printed:
        look_first(cfg)


def set_aside(cfg: Config, folder: Path, company: str) -> None:
    """Take what is in the new draft's way out of it, so nothing is written over, and log where each part went.

    An earlier draft goes to the bin. That of a role you applied for, and any file that may be yours, go to a folder
    beside it instead, which nothing deletes. Those are moved first. `company` is the one the new draft is named
    after, so a name you change meanwhile hides nothing. The Index note is read now, as you may have applied since.
    """
    index = folder / f"{roles.INDEX}.md"
    if not index.exists():
        raise SystemExit(f"{folder.name} was moved or archived while it was being drafted.")
    docs = roles.documents_folder(cfg, folder.name)
    drafts, others = earlier(cfg, folder, company)
    if drafts and binned.was_sent(cfg, folder.name, files.note_text(index)):
        aside = binned.keep(cfg, docs, [*drafts, *others])
        log_aside(cfg, folder, "the employer may have the CV and cover letter from before, so they are in", aside)
        return
    if others:
        aside = binned.keep(cfg, docs, others)
        listed = " and ".join(f"`{p.name}`" for p in others)
        log_aside(cfg, folder, f"{listed} had the place of the new draft, and may be yours. It is now in", aside)
    if drafts:
        aside = binned.put(cfg, docs, binned.DRAFT, "A new draft was ready to take their place.", drafts)
        log_aside(cfg, folder, "the CV and cover letter from before are in the bin,", aside)


def log_aside(cfg: Config, folder: Path, said_so: str, aside: binned.Item) -> None:
    """Say in the Log where files were moved. A Log that cannot be written never stops the new draft from being saved."""
    line = f"{said_so} `{binned.where(cfg, aside.folder)}`. {aside.until}."
    try:
        log(cfg, folder, line)
    except (OSError, ValueError, SystemExit) as e:
        logger.warning("%s: %s The Log could not say so: %s", folder.name, line, e)


def in_place(cfg: Config, folder: Path) -> dict[Path, int]:
    """The role's draft as it is in its folder now, with when each file was changed. Empty when it cannot be read."""
    with suppress(OSError, ValueError, SystemExit):
        drafts, _ = earlier(cfg, folder, company_of(folder, files.note_text(folder / f"{roles.INDEX}.md")))
        return {p: p.stat().st_mtime_ns for p in drafts}
    return {}


def earlier_goes(cfg: Config, folder: Path, before: dict[Path, int]) -> str:
    """What becomes of the draft a role has now, `before`, once a new one is ready (set_aside)."""
    day = date.fromtimestamp(max(before.values()) / 1e9)
    earlier_one = f"Once the new one is ready, the draft from {day.day} {day:%B %Y}"
    if binned.was_sent(cfg, folder.name, files.note_text(folder / f"{roles.INDEX}.md")):
        return f"{earlier_one} is kept in a folder beside it, as the employer may have it."
    days = cfg["keep_binned_days"]
    stays = f"for {days} day{'' if days == 1 else 's'}" if days else "until you delete it"
    return f"{earlier_one} goes to the bin, where it stays {stays}."


def still_there(cfg: Config, folder: Path, before: dict[Path, int]) -> str:
    """What the Log adds when a draft stopped before it touched the earlier one, which was `before`."""
    return " The earlier draft is still where it was." if before and in_place(cfg, folder) == before else ""


def print_both(cv: Path, letter: Path, cfg: Config) -> list[str]:
    """Print the two documents, and say which were set tighter to keep to their pages (look.fit).

    A letter longer than its pages may hold in words is not: running over is what has it written shorter.
    """
    said = []
    words = sum(len(p.split()) for p in letter_paragraphs(letter.read_text(encoding="utf-8")))
    for label, page, most in (("CV", cv, cfg["cv_pages"]), ("Cover letter", letter, cfg["letter_pages"])):
        if page == letter and words > WORDS_A_PAGE * most:
            render.to_pdf(page, cfg)
            continue
        look.fit(page, most, cfg)
        if how := look.fitted(page):
            said.append(f"{label}: {how}")
    return said


def content_failures(bad: list[str]) -> list[str]:
    """The failures a new draft could fix: not a PDF whose pages cannot be counted, which is about the file."""
    from .check_docs import UNCOUNTED  # here, as draft does, so importing draft stays light

    return [b for b in bad if not b.endswith(UNCOUNTED)]


def to_fix(failed: list[str]) -> str:
    """The checks the last draft failed, for the request for the next one. Empty when there are none."""
    return (
        "\n\nThe last draft failed these checks:\n" + "\n".join(f"- {unblocked(b)}" for b in failed) if failed else ""
    )


def years_in(answer: dict[str, Any], supported: str) -> list[str]:
    """What to tell the AI of the years its letter or CV gives a tool beyond your evidence."""
    cv = "body_html" in answer
    markup = str(answer["body_html"]) if cv else "".join(f"<p>{linked(p)}</p>" for p in answer["paragraphs"])
    return years_to_mend(markup, supported, cv)


def written(
    ask: Callable[[str], dict[str, Any]], page: Callable[[dict[str, Any]], str], failed: list[str], supported: str
) -> tuple[dict[str, Any], str]:
    """The AI's answer for one document, and its page. Years of a career given to a tool are sent back once to mend.

    Nothing is saved yet, so a second answer that fails, cannot be used or is no better is left: the first is kept, and
    the checks warn you of its years. Code can read your evidence wrongly, so years never fail a draft (decision 0036).
    """
    answer = ask(to_fix(failed))
    first = page(answer)
    if said := years_in(answer, supported):
        lines = "\n".join(f"- {unblocked(s)}" for s in said)
        mine = outside("your_answer", json.dumps(answer, ensure_ascii=False))
        try:
            again = ask(f"\n\nYou have answered this. Give the whole answer again, and change only:\n{lines}\n\n{mine}")
            second = page(again)
        except (llm.ClaudeError, DraftError) as e:
            logger.warning("kept an answer that gives a tool too many years, as the second had a problem: %s", e)
        else:  # one much shorter is no whole answer
            whole = len(json.dumps(again)) > len(json.dumps(answer)) / 2
            if whole and len(years_in(again, supported)) < len(said):
                return again, second
    return answer, first


def draft(cfg: Config, folder: Path, printed: bool = True) -> Outcome:
    """Draft, render and check the CV and cover letter for the role in `folder`.

    Only `demo` asks for one that is not `printed`, where there is no browser: its pages stay as HTML.
    """
    from . import check_docs  # here: only drafting's own checks need it

    check_docs.load_settings()  # a mistake in config.toml stops it here, before anything is drafted

    preflight(cfg, printed)
    index = files.note_text(folder / f"{roles.INDEX}.md")
    company = company_of(folder, index)
    cv_path, letter_path = page_paths(cfg, folder, company)
    stop_if_stuck(cfg, folder, company, printed)
    if needs_research(folder):
        research.deep(folder.name)
    wants = top_wants(layout.working_notes(folder))
    if not wants:
        raise DraftError("the research came back incomplete, so nothing was drafted. The next try does it again.")
    if not (folder / f"{roles.INDEX}.md").exists():  # moved during the research: never make its folder again
        raise SystemExit(f"{folder.name} was moved or archived while it was being researched.")
    index = files.note_text(folder / f"{roles.INDEX}.md")  # again: you may have written in it during the research
    same, this = brief(cfg, folder, index)
    by = llm.chosen(cfg, "drafts")
    who = {"name": cfg["first_name"], "candidate": cfg["candidate"], "language": places.language(cfg)}
    letter_rules = files.prompt("draft-letter", words=str(WORDS_A_PAGE * cfg["letter_pages"]), **who)
    cv_rules = files.prompt("draft-cv", pages=str(cfg["cv_pages"]), **who)
    openings = other_openings(cfg, folder)
    avoid = "\n".join(f"- {o[:300]}" for o in openings[-12:]) or "None yet."
    out = Outcome(yours=whose_reason(index))
    supported = sources(folder)[0]

    def letter_from(note: str) -> dict[str, Any]:
        return llm.verdict(
            letter_rules,
            f"{this}\n\n{outside('other_openings', avoid)}{note}\n\nWrite the letter and return the JSON.",
            LETTER_SCHEMA,
            by=by,
            context=same,
            effort=cfg.get("draft_effort"),
            timeout=600,
        )

    def cv_from(note: str) -> dict[str, Any]:
        return llm.verdict(
            cv_rules,
            f"{this}{note}\n\nTailor the CV and return the JSON.",
            CV_SCHEMA,
            by=by,
            context=same,
            effort=cfg.get("draft_effort"),
            max_tokens=24000,
            timeout=600,
        )

    for attempt in range(ATTEMPTS):
        first = attempt == 0
        new: dict[Path, str] = {}  # what Claude writes, held until it has written all it was asked for
        failed = {name: [b for b in content_failures(out.bad) if b.startswith(name)] for name in ("Cover letter", "CV")}
        if first or not letter_path.exists() or failed["Cover letter"]:
            letter, new[letter_path] = written(
                letter_from,
                lambda said: letter_html(cfg, company, said, frontmatter(index, "role")),
                failed["Cover letter"],
                supported,
            )
            out.reasons = [str(r) for r in letter.get("reasons_used") or []]
        if first or not cv_path.exists() or failed["CV"]:
            _, new[cv_path] = written(
                cv_from, lambda said: cv_html(cfg, company, str(said["body_html"])), failed["CV"], supported
            )
        if first:  # only now does the earlier draft leave its place
            set_aside(cfg, folder, company)
            cv_path.parent.mkdir(parents=True, exist_ok=True)
        for page, text in new.items():
            files.write_text(page, text)
        out.fitted = print_both(cv_path, letter_path, cfg) if printed else []
        out.bad, out.warn = check_docs.check(cv_path.parent, (cv_path, letter_path), printed)
        paragraphs = letter_paragraphs(letter_path.read_text(encoding="utf-8"))
        out.bad += (
            repeats(paragraphs, openings)
            + echoes(paragraphs, letter_rules, f"{same}\n{this}")
            + work_left_out(cfg, letter_path)
        )
        gaps = lacked(layout.working_notes(folder), layout.answers_in(folder))
        read = coverage(cfg, wants, paragraphs, Work.of(cfg, cv_path, index), gaps, out.yours)
        out.bad, out.warn = out.bad + read[0], out.warn + read[1]
        if not any(b.startswith(("Cover letter", "CV")) for b in content_failures(out.bad)):
            break  # it passed, or only the coverage check or the page count fell short: a new draft would fix nothing
    out.files = [p for page in (cv_path, letter_path) for p in (page, page.with_suffix(".pdf")) if p.exists()]
    return out


def record(cfg: Config, folder: Path, out: Outcome) -> None:
    """Write a draft's result into the role's Application note: reasons to check, documents and a log line."""

    def recorded(now: str) -> str:
        text = roles.application_note(cfg, folder.name, existing=now)
        if out.reasons:
            kept = USED.split(roles.sections(text)[1].get(roles.REASONS, ""))[0].strip()
            used = "\n".join(
                [
                    USED_FROM[out.yours],
                    "",
                    *[f"- {roles.inline(r)}" for r in out.reasons],
                    "",
                    "Keep only the ones true for you, then edit the letter.",
                ]
            )
            reasons = f"{kept}\n\n{used}" if kept and kept != roles.NOT_PREPARED else used
            text = roles.application_note(cfg, folder.name, {roles.REASONS: reasons}, text)
        reread = f", with {len(out.warn)} to reread: " + "; ".join(out.warn) if out.warn else ""
        if out.ok:
            line = f"drafted the CV and cover letter; every check passed{reread}."
        else:  # with what to reread too: a recheck of your edit never asks again what the letter leaves out
            failed = "; ".join(out.bad).rstrip(".")
            line = f"the drafts were written but failed these checks: {failed}{reread}. {NEXT_STEP}"
        line = " ".join((f"{line.rstrip('.')}.", *(f"{how}." for how in out.fitted)))
        line = f"{line.rstrip('.')}.{LOGGED_FROM[out.yours]}" if out.reasons or out.yours == UNREAD else line
        return roles.log_line(text, line)

    if layout.fixed(folder):
        whose = REREAD_FROM[out.yours] if out.reasons or out.yours == UNREAD else ""
        layout.record(cfg, folder, layout.Drafted(out.bad, out.warn, out.fitted, out.reasons, whose, NEXT_STEP))
        return
    change_note(folder / f"{roles.APPLICATION}.md", recorded, make=True)


def edited(cfg: Config, folder: Path) -> list[Path]:
    """The role's drafts whose HTML you've changed since its PDF was made."""
    docs = roles.documents_folder(cfg, folder.name)
    pages = files.named(docs, cfg["applicant_name"], " - *.html") if docs.is_dir() else []
    return sorted(
        p
        for p in pages
        if not p.with_suffix(".pdf").exists() or p.stat().st_mtime > p.with_suffix(".pdf").stat().st_mtime
    )


def recheck(cfg: Config, folder: Path) -> Outcome:
    """Print a role's edited drafts to PDF again, run the checks, and log the result in its Application note.

    An edit is yours, so nothing is redrafted: a check that fails is reported for you to fix.
    A role in Draft failed whose drafts now pass moves to Ready to apply.
    """
    from . import check_docs  # here: only drafting's own checks need it

    check_docs.load_settings()  # a mistake in config.toml stops it here, before anything is drafted

    out = Outcome()
    try:
        pages = edited(cfg, folder)
        for page in pages:
            render.to_pdf(page, cfg)
        out.bad, out.warn = check_docs.check(roles.documents_folder(cfg, folder.name))
    except (Exception, SystemExit) as e:  # noqa: BLE001 - written where you'll see it, never lost in a log
        out.bad = [said(e)]
    line = "your edit was printed to PDF again; " + (
        "every check passed" + (f", with {len(out.warn)} to reread: " + "; ".join(out.warn) if out.warn else ".")
        if out.ok
        else "it fails these checks: " + "; ".join(out.bad) + " Fix them in the HTML and save it again."
    )
    if layout.fixed(folder):
        printed = "printed your edit to PDF again. " + (
            "Every check passed." if out.ok else f'It does not pass: "{layout.REREAD}" says why.'
        )
        layout.record(cfg, folder, layout.Drafted(out.bad, out.warn, next_step=NEXT_STEP, log=printed), again=True)
    else:
        log(cfg, folder, line)
    index = folder / f"{roles.INDEX}.md"
    if out.ok:
        set_status(index, names.READY_TO_APPLY, only_from=names.DRAFT_FAILED)
    else:  # a card in Ready to apply must mean the documents are ready
        set_status(index, names.DRAFT_FAILED, only_from=names.READY_TO_APPLY)
    return out


class UnsafeTextError(ValueError):
    """Text that would break a note's properties, refused before anything is written."""


def set_status(
    index: Path,
    new: str,
    only_from: str,
    fields: Mapping[str, str | bool] | None = None,
    also: Callable[[str], str] | None = None,
) -> bool:
    """Set a role's status only if it still has the status `only_from`, reading the note again first.

    You may have moved the card since the work started, so your move wins. Every status change
    goes through here: a test checks that nothing else writes `status`. `fields` are properties
    set in the same write, so a status and what goes with it are one sync revision. Their text
    must be fixed words with no quotation mark, backslash or line break, as set_field writes it
    inside quotes as it is. `also` changes the note's text in that write too, where that depends on what the note says.
    """
    for key, value in (fields or {}).items():
        if isinstance(value, str) and any(c in value for c in '"\\\n'):
            raise UnsafeTextError(f"{key} would break the note's properties: it holds a quotation mark or a line break")
    found, name = "", index.parent.name
    as_it_was: Callable[[], None] | None = None

    def with_status(text: str) -> str:
        nonlocal found, as_it_was
        if as_it_was:  # you saved the note first, so what cards.told heard of was not written
            as_it_was()
            as_it_was = None
        found = frontmatter(text, "status")
        if found != only_from:
            return text
        out = set_field(text, "status", new)
        for key, value in (fields or {}).items():
            out = set_field(out, key, value)
        out = also(out) if also else out
        if index.stem == roles.INDEX:  # before the write, so a stop between the two never makes it look like yours
            as_it_was = cards.as_known(name)
            cards.told(name, new, out, was=only_from)
        return out

    try:
        change_note(index, with_status)
    except NoteChangedError:
        if as_it_was:
            as_it_was()
        raise
    return found == only_from


def log(cfg: Config, folder: Path, line: str, instead_of: str = "") -> None:
    """Add one line to the Log of the role's Application note, in the place of `instead_of` when that is there."""
    change_note(
        folder / f"{roles.APPLICATION}.md",
        lambda now: layout.with_log_line(cfg, folder, now, line, instead_of),
        make=True,
    )


def say_stopped(cfg: Config, folder: Path, why: str, more: str = "") -> None:
    """Say why a draft stopped at the top of the role's Application note, which a line in its Log points to.

    A role from before decision 0067 has it all in its Log. `more` is what became of the earlier draft.
    """
    try_again = f"Move the card into {names.TO_DRAFT} to try again."
    if not layout.fixed(folder):
        log(cfg, folder, f"the draft stopped: {why.rstrip('.')}. {try_again}{more}")
        return
    said = f'the draft stopped. "{layout.REREAD}" says why.{more}'
    layout.record(cfg, folder, layout.Drafted([why], next_step=try_again, log=said, stopped=True), again=True)


def no_note_left(cfg: Config, folder: Path) -> Outcome | None:
    """How a draft ends when its role has no note left to write to: the vault has gone, or you moved the role. Else None.

    No note is made again in either case.
    """
    try:
        roles.board_can_be_written(cfg)
    except roles.VaultAwayError as e:
        return Outcome(away=e)
    if Path(folder / f"{roles.INDEX}.md").exists():
        return None
    return Outcome(
        moved=f"{folder.name} was moved or archived while it was drafted, so its notes were left as they are."
    )


def generate(cfg: Config, folder: Path, printed: bool = True) -> Outcome:
    """Draft a role's documents and move its card: to Ready to apply, or to Draft failed with the reason logged.

    When no draft can be written right now (Claude isn't signed in, a usage limit, the budget),
    the card goes back into To draft and the outcome says why, so it's drafted later, not failed. When the vault goes
    away meanwhile, the card cannot be moved, and the outcome says so in `away`.
    """
    index = folder / f"{roles.INDEX}.md"
    log(cfg, folder, f"drafting started at {datetime.now():%H:%M}. It usually takes {names.DRAFT_TAKES}.")
    before = in_place(cfg, folder)
    try:
        out = draft(cfg, folder, printed)
    except llm.UnavailableError as e:
        if gone := no_note_left(cfg, folder):
            return gone
        waits = f"drafting is waiting: {e} The card is back in {names.TO_DRAFT} and will be drafted once that's fixed."
        if layout.fixed(folder):  # the status note has the whole reason, and it can be the same one each day
            waits = (
                f"drafting is waiting, and the card is back in {names.TO_DRAFT}. {layout.sentence(names.short(e.why))}"
            )
        log(cfg, folder, f"{waits}{still_there(cfg, folder, before)}")
        researching = needs_research(folder)  # it writes nothing until all of it is there
        set_status(index, names.TO_DRAFT, only_from=names.DRAFTING)
        return Outcome(paused=e.why, paused_for_day=isinstance(e, llm.CallLimitError), researching=researching)
    except (Exception, SystemExit) as e:  # noqa: BLE001 - whatever stopped it is written where you'll see it
        if gone := no_note_left(cfg, folder):
            return gone
        why = said(e)  # once, as an error that nobody foresaw is logged there
        out = Outcome(bad=[why])
        say_stopped(cfg, folder, why, still_there(cfg, folder, before))
    else:
        if gone := no_note_left(cfg, folder):
            return gone
        record(cfg, folder, out)
    if not set_status(index, names.READY_TO_APPLY if out.ok else names.DRAFT_FAILED, only_from=names.DRAFTING):
        text = files.note_text(index)
        now_at = frontmatter(text, "status")
        if out.files and now_at in (names.SHORTLISTED, names.TO_ADD):  # from any other column these would go to the bin
            line = f"the card moved back into {now_at} during its draft, so this CV and cover letter stay."
            sent = binned.was_sent(cfg, folder.name, text)  # then they stay wherever the card goes
            log(cfg, folder, line if sent else f"{line} {TO_BIN_THEM}")
    return out


def work_name(folder: Path) -> str:
    """What the draft of a role is called in common.start_work, for the command and the watcher alike."""
    return f"draft {folder.name}"


def report(cfg: Config, folder: Path, out: Outcome, before: dict[Path, int]) -> None:
    """Print what a draft you asked for came to, or stop with why there is none to read.

    `before` is the draft the role had already: a page that differs from it is a new one, also when the work stopped
    after writing it.
    """
    if out.paused:
        sys.exit(
            f"No draft was written: {out.paused} The card waits in {names.TO_DRAFT}. The watcher drafts it once the AI "
            "answers again. Without the watcher, run this again then."
        )
    if out.away:
        raise roles.VaultAwayStop(
            out.away, f"the draft of {folder.name} stopped, and its card is still in {names.DRAFTING}"
        )
    if out.moved:
        sys.exit(out.moved)
    if not out.ok and not out.files and in_place(cfg, folder) == before:
        why = " ".join(f"{b.rstrip('.')}." for b in out.bad)
        sys.exit(
            f"Nothing was drafted: {why} The card is in {names.DRAFT_FAILED}. To try again, run this again, or move the "
            f"card into {names.TO_DRAFT}.{still_there(cfg, folder, before)}"
        )
    with ui.result():  # the report below is what was asked for: stdout
        ui.heading(folder.name)
        for b in out.bad:
            ui.fail(b)
        for w in out.warn:
            ui.warn(w)
        for how in out.fitted:
            ui.ok(how)
        for f in out.files:
            ui.item(ui.short(f))
        if not out.ok:
            sys.exit(
                f"The drafts need fixing before they're sent: the role is in {names.DRAFT_FAILED}, and its Application note says why."
            )
        ui.ok(
            names.READY_TO_APPLY,
            f'read "{layout.REREAD}" and "{layout.REASON}" in the Application note'
            if layout.fixed(folder)
            else f'check the reasons at the top of the Application note\'s "{roles.REASONS}"',
        )


@keeps_settings
def main() -> None:
    ap = ui.parser(__doc__.split("\n\n")[0], [f'{files.program()} draft "Acme"'])
    ap.add_argument("role", help="a company's name, or any unique part of the role's folder name")
    args = ap.parse_args()
    cfg = config()
    folder = research.find_role(cfg, args.role)
    index = folder / f"{roles.INDEX}.md"
    text = files.note_text(index)
    was = frontmatter(text, "status")
    try:  # before the card leaves that column, and with it the only sign that you applied
        if was in binned.SENT or folder.name in binned.unmarked():
            binned.mark(cfg, folder.name)
    except OSError as e:
        sys.exit(binned.not_marked(cfg, folder, e, "nothing was drafted"))
    research.stop_if_researched_again(folder)
    try:
        stop_if_it_cannot_start(cfg, folder, text)
    except (DraftError, llm.ClaudeError, SystemExit) as e:
        sys.exit(f"Nothing was drafted: {said(e).rstrip('.')}." + (f" The card stays in {was}." if was else ""))
    if (work := start_work(work_name(folder))) is None:
        if was == names.ADDING:
            sys.exit(f"{folder.name} is being researched again. Its card leaves {names.ADDING} when that ends.")
        sys.exit(
            f"{folder.name} is already being drafted, by the watcher or another command. Its card leaves "
            f"{names.DRAFTING} when that draft ends."
        )
    ui.say(f"Drafting {folder.name}. This usually takes {names.DRAFT_TAKES}.")
    before = in_place(cfg, folder)
    if before:
        ui.say(earlier_goes(cfg, folder, before))
    try:
        out = generate(cfg, folder) if set_status(index, names.DRAFTING, only_from=was) else None
    except BaseException:  # Ctrl+C above all. Should this fail or be stopped too, the watcher finds the work cut off
        with suppress(OSError, ValueError):
            # Where it was, not To draft: a running watcher would start the draft you stopped again.
            set_status(index, names.TO_DRAFT if was == names.DRAFTING else was, only_from=names.DRAFTING)
            end_work(work)
            log(cfg, folder, f"the draft was stopped before it finished.{still_there(cfg, folder, before)}")
        raise
    end_work(work, cut=bool(out and out.away))  # so the watcher drafts it again, once the vault is back
    if out is None:
        sys.exit(f"{folder.name} changed while the draft was starting. Run the command again.")
    report(cfg, folder, out, before)


if __name__ == "__main__":
    main()
