"""The one format every note has: its headings, the rows of its tables, and what stands under each (decision 0067).

You learn where to look only when nothing moves. So the code writes every heading and every row, always in the same
order, and the AI fills them. A heading with nothing to say stays, and says so.

  Index         Do I want this job?
  Company       Who are they, and is anything wrong?
  Application   Is it ready to send?
  Preparation   What will they ask me? Folded at its end is all that the letter was written from.
  a run's note  What did the run find? (publish.py writes it)

Roles from before have an older layout, which roles.py still writes. A role keeps the layout its notes have, so each
function here that changes a note asks which it is first.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from itertools import dropwhile, takewhile
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from . import cards, files, names, roles, yaml_text
from .common import Config, change_note, note_lock, today

RUN = "Run"  # stands for the note of a run, which is named by its date
# Index
GLANCE = "At a glance"
FITS, SHORT, CHECK, NEXT = "Why it fits", "Where you fall short", "Check before you apply", "What to do next"
# Company
FLAGS, TEAM, INTERVIEW, WORKING = "Red flags", "The team", "How they interview", "Working there"
BENEFITS, EMPLOYEES, NEWS, MISSING = "Benefits", "What employees say", "News and awards", "Not found"
# Application
REREAD, DOCUMENTS, REASON, LOG = "Reread before you send", roles.DOCUMENTS, "The reason your letter gives", roles.LOG
# Preparation
WANT, ANSWERS, EXAMPLES = roles.WANT, "If they ask about a gap", "Your best examples"
QUESTIONS, WORKING_NOTES = roles.QUESTIONS, "What the letter was written from"
# A run's note
RESULT, WORTH, NEW, DECLINED = "Result", "Worth knowing", "New roles", "Turned down by the AI"
KEPT_OUT, NUMBERS = "Kept out by your rules", "Numbers and sources"

# Every heading of each note, in order
HEADINGS: dict[str, tuple[str, ...]] = {
    roles.INDEX: (GLANCE, FITS, SHORT, CHECK, NEXT, roles.MY_NOTES),
    roles.COMPANY: (GLANCE, FLAGS, TEAM, INTERVIEW, WORKING, BENEFITS, EMPLOYEES, NEWS, MISSING),
    roles.APPLICATION: (REREAD, DOCUMENTS, REASON, LOG),
    roles.PREPARATION: (WANT, ANSWERS, EXAMPLES, QUESTIONS, WORKING_NOTES),
    RUN: (RESULT, WORTH, NEW, DECLINED, KEPT_OUT, NUMBERS),
}
# Every row of each table that has the same ones in every note, in order
ROWS: dict[tuple[str, str], tuple[str, ...]] = {
    (roles.INDEX, GLANCE): ("Your rules", "Place", "Pay", "Contract", "Closes", "Skills", "Values"),
    (roles.COMPANY, GLANCE): ("What it does", "Size", "Stage", "Where it hires", "What it values"),
    (roles.COMPANY, BENEFITS): ("Pay", "Time off", "Money", "Health and family", "Learning"),
    (roles.APPLICATION, DOCUMENTS): ("CV", "Cover letter"),
    (RUN, RESULT): ("New roles", "Adverts read", "Passed your rules", "Reviewed by the AI"),
}
# How many words a section may have before it is long to read. The prompts ask for less, and a test holds the notes of
# the fictional roles to these. A real note is never cut or refused for its length. What is folded has no limit.
WORDS: dict[tuple[str, str], int] = {
    (roles.INDEX, GLANCE): 110,
    (roles.INDEX, FITS): 80,
    (roles.INDEX, SHORT): 100,
    (roles.INDEX, CHECK): 90,
    (roles.INDEX, NEXT): 60,
    (roles.COMPANY, GLANCE): 110,
    (roles.COMPANY, FLAGS): 130,
    (roles.COMPANY, TEAM): 60,
    (roles.COMPANY, INTERVIEW): 90,
    (roles.COMPANY, WORKING): 70,
    (roles.COMPANY, BENEFITS): 110,
    (roles.COMPANY, EMPLOYEES): 80,
    (roles.COMPANY, NEWS): 90,
    (roles.COMPANY, MISSING): 50,
    (roles.APPLICATION, REREAD): 150,
    (roles.APPLICATION, DOCUMENTS): 40,
    (roles.APPLICATION, REASON): 110,
    (roles.PREPARATION, WANT): 160,
    (roles.PREPARATION, ANSWERS): 450,
    (roles.PREPARATION, EXAMPLES): 160,
    (roles.PREPARATION, QUESTIONS): 160,
    (RUN, RESULT): 40,
    (RUN, WORTH): 200,
    (RUN, NEW): 250,
    (RUN, DECLINED): 200,
    (RUN, KEPT_OUT): 200,
}

NOT_FOUND, NOT_GIVEN, NONE = "Not found", "Not given", "None"
NOT_LOOKED_UP = "Not looked up yet."
NOT_DRAFTED = f"Not drafted yet. Moving the card to {names.TO_DRAFT} drafts the CV and cover letter."
NOT_KNOWN = "The Log does not say what the checks of these documents found."
NO_REASON = "Not drafted yet."
FOUND_BY_AI = (
    "Found on the web by the AI, so check anything you will rely on. A link shows where a fact came from."  # Company
)
NO_RESEARCH = f"Not researched yet. Moving the role to {names.TO_DRAFT} researches the company first."
READ_BEFORE = "Read this before an interview. Your side comes only from your evidence."  # Preparation
CSS_CLASS = "rolecrawl-index"  # on an Index note: the stylesheet shows five of its properties there
WORKING_TITLE = "Open the working notes"
NO_ANSWERS = "No answer was prepared. The gaps are in the working notes below."
MOST_WANTED = 6  # rows of "What they want most", as the research is asked for
MORE_TITLE = "Open the full reasons and figures"  # Index, below its table
IF_NOT_TRUE = f"If that is not true for you, change `{names.MOTIVATION.key}` and move the card to {names.TO_DRAFT}."  # Application


# ---------- the shapes ----------


def nothing(text: str) -> bool:
    """Whether an answer says that nothing was found or given, or is empty."""
    return not text.strip() or roles.nothing(text) or bool(re.fullmatch(r"\s*not (?:given|stated)\.?\s*", text, re.I))


def sentence(text: str) -> str:
    """Text on one line, with a capital at its start and a full stop at its end."""
    text = roles.inline(text).strip()
    text = text[:1].upper() + text[1:]
    return text if not text or re.search(r"[.!?:][\"'”’)*_]*$", text) else f"{text}."


def listed(items: Sequence[str]) -> str:
    """Several things as a person writes them: "a, b and c". A comma inside one of them needs more between them."""
    items = [item for item in (roles.inline(i).strip().rstrip(".") for i in items) if item and not nothing(item)]
    if len(items) > 2 and any("," in item for item in items):
        return f"{'; '.join(items[:-1])}; and {items[-1]}"
    if len(items) == 2 and "," in items[0]:
        return f"{items[0]}, and {items[1]}"
    return " and ".join(filter(None, (", ".join(items[:-1]), *items[-1:])))


def cell(text: str) -> str:
    """Text for one cell of a table: on one line, with nothing in it that ends the cell or that loads."""
    return re.sub(r"(?<!\\)\|", r"\\|", roles.inline(text).strip())


def table(head: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """A Markdown table. Its cells are as given: cell() makes each safe."""
    lines = [f"| {' | '.join(line)} |" for line in (head, *rows)]
    return "\n".join([lines[0], f"|{'---|' * len(head)}", *lines[1:]])


def facts(title: str, labels: Sequence[str], values: Mapping[str, str], none: str = NOT_FOUND) -> str:
    """A table of facts, with these rows and no others, each once."""

    def said(label: str) -> str:
        value = cell(values.get(label) or "").rstrip(".")
        first = value.split(" ", 1)[0]
        return none if nothing(value) else value[0].upper() + value[1:] if first.islower() else value

    return table(["Fact", cell(title)], [[f"**{label}**", said(label)] for label in labels])


def with_more(table: str, more: Mapping[str, str]) -> str:
    """A table of facts, and below it in a fold what was too long for the cells of these rows."""
    lines = [f"- **{label}:** {sentence(text)}" for label, text in more.items() if text.strip()]
    return "\n\n".join([table, *([roles.folded(MORE_TITLE, "\n".join(lines))] if lines else [])])


def read_rows(text: str, labels: Sequence[str]) -> tuple[dict[str, str], str]:
    """What an answer says for each of these rows, and what it says besides.

    A row is a line that starts with its name, as a point of a list, as a table's or on its own. What follows on the
    next lines is part of it. What comes before the first, and a row nobody asked for, is not lost but returned apart.
    """
    known = {label.lower(): label for label in labels}
    rows: dict[str, list[str]] = {}
    rest: list[str] = []
    into = rest
    for line in text.splitlines():
        bare = line.strip().strip("|").strip()
        if not bare or set(bare) <= set("-:| ") or bare.lower().startswith("fact |"):
            continue
        m = re.match(r"(?:[-*+] +)?(?:\*\*|__)?([^:|*]{2,40}?)(?::(?:\*\*|__)?|(?:\*\*|__)?\s*[:|])\s*(.*)$", bare)
        label = known.get(m[1].strip().lower()) if m else None
        if m and label and label not in rows:
            into = rows.setdefault(label, [])
            into.append(m[2])
        elif m and re.match(r"(?:[-*+] +)?\*\*", bare):  # a row of its own, that no table has
            into = rest
            into.append(line.strip())
        else:
            into.append(line.strip())
    return {label: " ".join(said).strip() for label, said in rows.items()}, "\n".join(rest).strip()


def points(items: Any) -> str:
    """An answer that is a list as Markdown points, one a line, or text as it came. "" when it says nothing."""
    if isinstance(items, str):
        return "" if nothing(items) else roles.inert(items.strip())
    said = [roles.inline(str(i)).strip().removeprefix("- ") for i in items or []]
    return "\n".join(f"- {i}" for i in said if not nothing(i))


def _demoted(text: str) -> str:
    return re.sub(r"(?m)^(#+)(?=\s)", r"#\1", text)


def _promoted(text: str) -> str:
    return re.sub(r"(?m)^#(#+)(?=\s)", r"\1", text)


# ---------- which layout a role has ----------


# The headings that rolecrawl gave each note before this format. Some of them are in it still
OLDER_HEADINGS: dict[str, tuple[str, ...]] = {
    roles.INDEX: (roles.SUMMARY, roles.FIT, roles.GAPS, roles.BEFORE, roles.DETAILS),
    roles.COMPANY: tuple(roles.COMPANY_SECTIONS),
    roles.APPLICATION: (*roles.PREPARED, roles.DOCUMENTS, roles.LOG),
    roles.PREPARATION: (),
}
# The headings that a note has only in this format
_NEW_HEADINGS: dict[str, set[str]] = {
    roles.INDEX: {GLANCE, FITS, SHORT, CHECK, NEXT},
    roles.COMPANY: {GLANCE, INTERVIEW, WORKING, NEWS},
    roles.APPLICATION: {REREAD, REASON},
    roles.PREPARATION: {ANSWERS, EXAMPLES, WORKING_NOTES},
}


def is_fixed(note: str, text: str) -> bool:
    """Whether the text of this note of a role has the fixed headings.

    One heading that no older layout has is enough, unless the note has one that only an older layout has as well. Then
    either can be a section of your own, such as "At a glance" in an older note or "Details" in a new one, and it is
    fixed when it has most of the new ones.
    """
    there = roles.sections(text)[1].keys()
    new = len(there & _NEW_HEADINGS[note])
    if there & (set(OLDER_HEADINGS[note]) - set(HEADINGS[note])):
        return new * 2 > len(_NEW_HEADINGS[note])
    return new > 0


def fixed(folder: Path) -> bool:
    """Whether a role's notes have the fixed format, by the headings of its Index.

    Preparation is new with the format, so it says so when you took every heading out of Index. It does not when Index
    has the older ones: you can have put the notes from before back, and left Preparation where it was.
    """
    text = _note(folder, roles.INDEX)
    if is_fixed(roles.INDEX, text) or roles.sections(text)[1].keys() & set(OLDER_HEADINGS[roles.INDEX]):
        return is_fixed(roles.INDEX, text)
    return (folder / f"{roles.PREPARATION}.md").is_file()


# ---------- what a note keeps when some of it is written again ----------


@dataclass
class Renewed:
    """A note with new text under some of its headings, and what became of the text that was there."""

    text: str
    loses: bool = False  # text of rolecrawl's is gone from it, so a copy belongs in the bin
    yours: bool = False  # something that may be yours is under "Earlier research" now


def with_class(text: str) -> str:
    """An Index note with rolecrawl's class among its properties. A class of yours stays before it."""
    head, end, below = text.partition("\n---")
    if not head.startswith("---\n") or not end or CSS_CLASS in head:
        return text
    lines, given = head.split("\n"), yaml_text.as_written(text, "cssclasses")
    if any("#" in line for line in given):  # a comment of yours: without the class, all the properties show
        return text
    yours = [c for line in given for c in re.findall(r"[^\s,\[\]\"']+", line) if c != "-"]
    if at := next((i for i, line in enumerate(lines) if line.startswith("cssclasses:")), 0):
        del lines[at : at + max(1, len(given) + (lines[at].strip() == "cssclasses:"))]
    lines[at or len(lines) : at or len(lines)] = ["cssclasses:", *(f"  - {c}" for c in (*yours, CSS_CLASS))]
    return f"{chr(10).join(lines)}{end}{below}"


def _placeholder(text: str) -> bool:
    """Whether a section says only that there is nothing yet, in words or in every row of its table."""
    said, none = text.strip(), NOT_LOOKED_UP.rstrip(".")
    if said in (NOT_LOOKED_UP, NOT_DRAFTED, NO_REASON, roles.NOT_PREPARED, roles.NOTHING_LOGGED) or nothing(said):
        return True
    rows = [_cells(line)[1:] for line in said.splitlines() if line.startswith("| **")]
    return bool(rows) and len(said.splitlines()) == len(rows) + 2 and all(r == [none] for r in rows)


def mark(note: str, heading: str) -> str:
    """What cards.json calls a section of a note: Index and Company both have one named At a glance."""
    return f"{note}: {heading}"


def marks(note: str, text: str, headings: Sequence[str] = ()) -> dict[str, str]:
    """The sections rolecrawl has just written in a note, for cards.wrote(), so words of yours are told from them."""
    body = roles.sections(text)[1]
    return {mark(note, h): body[h] for h in headings or HEADINGS[note] if h in body}


def renewed(role: str, note: str, existing: str, new: Mapping[str, str], top: str = "") -> Renewed:
    """A note with `new` under the headings it names. Nothing else in it changes, and nothing of yours is lost.

    What the headings had goes, as a copy of the note is in the bin by then. Only what cards.is_ours() does not know
    stays, under "Earlier research", as it may hold words of yours. So do your own sections, after rolecrawl's.
    """
    above, old = roles.sections(existing)
    out = Renewed("")
    kept: list[str] = []
    for h, text in new.items():
        was = old.get(h, "")
        if _placeholder(was) or was.strip() == text.strip():
            continue
        if cards.is_ours(role, mark(note, h), was):
            out.loses = True
        else:
            out.yours = True
            kept.append(f"### {h}\n\n{was.strip()}")
    body = old | {h: text.strip() for h, text in new.items()}
    if kept:
        body[roles.EARLIER] = roles.with_earlier(body.get(roles.EARLIER, ""), kept)
    in_order = {h: body[h] for h in HEADINGS[note] if h in body}
    out.text = roles.with_sections(top or above, roles.in_order(in_order, body))
    return out


# ---------- Company ----------

# Which field of the light research (research.LIGHT_SCHEMA) fills which row and which heading
LIGHT_ROWS: dict[str, dict[str, str]] = {
    GLANCE: {
        "What it does": "what_it_does",
        "Size": "size",
        "Stage": "stage",
        "Where it hires": "hires_from",
        "What it values": "values",
    },
    BENEFITS: {
        "Pay": "pay",
        "Time off": "time_off",
        "Money": "money",
        "Health and family": "health_and_family",
        "Learning": "learning",
    },
}
LIGHT_TEXTS: dict[str, str] = {
    FLAGS: "red_flags",
    TEAM: "team",
    INTERVIEW: "interview",
    WORKING: "working_there",
    EMPLOYEES: "employees_say",
    NEWS: "news",
    MISSING: "not_found",
}
_LINK = re.compile(r"\]\(<?(https?://[^)>\s]+)")


LONGEST_CELL = 25  # words: with more, a table is no quicker to read than the text it stands for
SENTENCE_ENDS = re.compile(r"(?<=[.!?])(?<!e\.g\.)(?<!i\.e\.)\s+(?=[\"“'(\[]*[A-Z0-9£$€])")
_TARGET = re.compile(r"\]\([^)]*\)")  # where a link leads, which nobody reads


def fitted(text: str) -> tuple[str, str]:
    """A text for a cell, and the sentences too many for one. No sentence is cut, so the first stays however long."""
    text = roles.inline(text).strip()
    fits, seen = "", 0
    for part in SENTENCE_ENDS.split(text):
        seen += len(_TARGET.sub("]", part).split())
        if fits and seen > LONGEST_CELL:
            break
        fits = f"{fits} {part}".strip()
    return fits, text[len(fits) :].strip()


def from_light(research: Mapping[str, Any], cells: bool = True) -> dict[str, str]:
    """The light research as the text under each heading that the deep research answers in, for company_sections().

    What is too long for a cell of a table goes below the table, unless `cells` says that there is to be none. An answer
    from before this format has other fields: they stand where they fit best.
    """
    earlier = {"what_it_does": "stands_for", "working_there": "culture"}

    def value(name: str) -> Any:
        return research.get(name) or research.get(earlier.get(name, ""), "")

    def row(label: str, text: str) -> list[str]:
        fits, more = fitted(text) if cells else (roles.inline(text), "")
        return [f"- **{label}:** {fits}", *([f"- **More on {label[0].lower()}{label[1:]}:** {more}"] if more else [])]

    found = {
        h: "\n".join(line for label, name in rows.items() if value(name) for line in row(label, str(value(name))))
        for h, rows in LIGHT_ROWS.items()
    }
    found |= {h: points(value(name)) for h, name in LIGHT_TEXTS.items()}
    if research.get("benefits"):
        found[BENEFITS] = f"{roles.inert(str(research['benefits']))}\n{found[BENEFITS]}"
    return {h: text for h, text in found.items() if text.strip()}


def _first_sentence(text: str) -> str:
    """The first sentence of a section, or of the first point when it is a list."""
    first = re.split(r"\n\s*\n|\n(?=\s*[-*+] )", text.strip())[0]
    flat = " ".join(re.sub(r"^[-*+] ", "", first).split())
    m = re.match(r".{20,}?[.!?](?=\s|$)", flat)
    return m[0] if m else flat


def company_sections(company: str, found: Mapping[str, str]) -> dict[str, str]:
    """Every section of a Company note, from what the research says under each heading.

    A row or a heading with nothing says so. A prompt of your own from before this format asks for other headings: what
    they hold goes where it belongs.
    """
    glance, besides = read_rows(found.get(GLANCE, ""), ROWS[roles.COMPANY, GLANCE])
    for label, heading in (
        ("What it does", "Mission"),
        ("Where it hires", "Where they hire"),
        ("What it values", "Values"),
    ):
        if nothing(glance.get(label, "")) and not nothing(found.get(heading, "")):
            glance[label] = _first_sentence(found[heading])
    has, more = read_rows(found.get(BENEFITS, ""), ROWS[roles.COMPANY, BENEFITS])
    news = [found.get(NEWS) or found.get("Recent news", ""), "" if NEWS in found else found.get("Certifications", "")]
    texts = {
        **{h: found.get(h, "") for h in (FLAGS, TEAM, INTERVIEW, EMPLOYEES, MISSING)},
        WORKING: found.get(WORKING) or found.get("Culture", ""),
        NEWS: "\n\n".join(n for n in news if not nothing(n)),
    }
    none = {FLAGS: "None found.", MISSING: f"{NONE}."}
    body = {h: text.strip() if not nothing(text) else none.get(h, f"{NOT_FOUND}.") for h, text in texts.items()}
    for h, rows, apart, nil in ((GLANCE, glance, besides, NOT_FOUND), (BENEFITS, has, more, NOT_GIVEN)):
        listing = facts(company, ROWS[roles.COMPANY, h], rows, nil)
        body[h] = listing if nothing(apart) else f"{listing}\n\n{apart}"
    return {h: body[h] for h in HEADINGS[roles.COMPANY]}


def company_note(company: str, found: Mapping[str, str] | None = None, why_not: str = "") -> str:
    """A new role's Company note. `why_not` says why nothing is looked up, when the AI does no research on the web."""
    if found:
        return roles.with_sections(_company_top("", True), company_sections(company, found))
    none = {
        h: facts(company, ROWS[roles.COMPANY, h], {}, NOT_LOOKED_UP.rstrip("."))
        if (roles.COMPANY, h) in ROWS
        else NOT_LOOKED_UP
        for h in HEADINGS[roles.COMPANY]
    }
    return roles.with_sections(_company_top("", False, why_not), none)


def _company_top(above: str, found: bool, why_not: str = "") -> str:
    """What stands above the first heading of Company: the day it was researched, today, and what to make of it."""
    said = FOUND_BY_AI if found else f"Not researched: {why_not}" if why_not else NO_RESEARCH
    when = f"researched: {today()}" if found else "researched:"
    m = re.match(r"---\n(.*?\n)---[ \t]*(?:\n|\Z)", above, re.S)
    if not m:
        rest = f"\n{above.strip()}\n" if above.strip() else ""
        return f"---\n{when}\n---\n\n{said}\n{rest}"
    head = re.sub(r"(?m)^researched:.*$", when, m[1]) if re.search(r"(?m)^researched:", m[1]) else f"{m[1]}{when}\n"
    after = above[m.end() :]
    earlier = re.compile(rf"(?m)^(?:{re.escape(FOUND_BY_AI)}|{re.escape(NO_RESEARCH)}|Not researched: [^\n]*)$")
    after = earlier.sub(lambda _: said, after, count=1) if earlier.search(after) else f"\n{said}\n{after}"
    return f"---\n{head}---\n{after}"


def company_again(role: str, company: str, found: Mapping[str, str], existing: str) -> Renewed:
    """A Company note with new research in place of what it had."""
    top = _company_top(roles.sections(existing)[0], True)
    if not existing:
        return Renewed(roles.with_sections(top, company_sections(company, found)))
    return renewed(role, roles.COMPANY, existing, company_sections(company, found), top)


def links_in(texts: Mapping[str, str]) -> list[str]:
    """Every web address these texts link to, each once."""
    return list(dict.fromkeys(url for text in texts.values() for url in _LINK.findall(text)))


# A line under News and awards about what the employer holds, which had a section of its own
HELD = re.compile(r"(?mi)^- \*\*(?:award|certifi)[^*\n]*\*\*.+$")


def in_earlier_sections(found: Mapping[str, str]) -> dict[str, str]:
    """The research under the headings that a Company note from before this format has (roles.COMPANY_SECTIONS)."""
    glance, _ = read_rows(found.get(GLANCE, ""), ROWS[roles.COMPANY, GLANCE])
    size = [f"{label}: {glance[label]}" for label in ("Size", "Stage") if not nothing(glance.get(label, ""))]
    out = {
        "Mission": found.get("Mission") or "\n".join(map(sentence, filter(None, (glance.get("What it does"), *size)))),
        "Values": found.get("Values") or glance.get("What it values", ""),
        "Culture": found.get("Culture") or found.get(WORKING, ""),
        "Benefits": found.get(BENEFITS, ""),
        "What employees say": found.get(EMPLOYEES, ""),
        "Certifications": found.get("Certifications") or "\n".join(HELD.findall(found.get(NEWS, ""))),
        "Recent news": found.get("Recent news") or found.get(NEWS, ""),
        "Red flags": found.get(FLAGS, ""),
        "Where they hire": found.get("Where they hire") or glance.get("Where it hires", ""),
        "Sources": found.get("Sources") or "\n".join(f"- <{url}>" for url in links_in(found)),
    }
    return {h: text for h, text in out.items() if text.strip()}


def light_in_earlier_sections(research: Mapping[str, Any]) -> dict[str, str]:
    """The light research under the headings of a Company note from before this format."""
    return in_earlier_sections(from_light(research, cells=False)) | roles.light_sections(dict(research))


# ---------- Preparation ----------

# What the drafting step reads of the employer, as the web step wrote it, beside roles.PREPARED
PROFILE = ("Mission", "Values", "Culture", "Recent news")
# What stays word for word in the folded part, in order. The questions are above it, as they came.
KEPT_WHOLE = (*(h for h in roles.PREPARED if h != roles.QUESTIONS), *PROFILE)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def want_rows(text: str) -> list[list[str]]:
    """The rows of the ranked table of what they want: rank, want, evidence, strength."""
    rows = [_cells(line) for line in text.splitlines() if line.startswith("|")]
    return [r for r in rows if len(r) >= 3 and not set(r[1]) <= set("-: ") and r[0].strip("# ").isdigit()]


_FIRST_QUOTED = re.compile(r"[*_\s]*[\"“](.+?)[\"”](?=[*_\s]*(?:$|[/;,+&(]|(?:and|plus)\b))")


def _plain_want(want: str) -> str:
    """What they want in the advert's words: the first of several quotations, without the marks round it."""
    if m := _FIRST_QUOTED.match(want):
        want = m[1]
    want = re.sub(r"^[*_\s]*[\"“”]|[\"“”][*_\s]*$", "", want.strip()).strip().rstrip(".")
    return want[:1].upper() + want[1:]


LABEL = 10  # words: the most that the label of an example has
_LITTLE = re.compile(
    "a|an|and|as|at|by|for|from|in|into|of|on|or|our|so|that|the|their|to|we|where|which|who|with|you|your", re.I
)


def _label(want: str) -> str:
    """What they want in a few words: up to a comma or another pause where that is short enough, else its first ones."""
    want = _plain_want(want)
    if len(want.split()) <= LABEL:
        return want
    ends = [m.start() for m in re.finditer(r"[,.;:](?=\s)|\s[(\u2013\u2014-](?=\S|\s)", want)]
    if fits := [end for end in ends if 2 <= len(want[:end].split()) <= LABEL]:
        return want[: fits[-1]].rstrip()
    words = want.split()[:8]
    while words[1:] and _LITTLE.fullmatch(words[-1]):
        words.pop()
    return f"{' '.join(words)}..."


def _asked_for(found: Mapping[str, str]) -> list[list[str]]:
    """What they want most, each with your evidence and how strong it is: [want, evidence, strength].

    Research from before it was ranked has only the table of must-haves, in the advert's order.
    """
    if rows := want_rows(found.get(roles.WANT, "")):
        return [[row[1], row[2] if len(row) > 3 else "", row[-1]] for row in rows]
    from_the_table = dropwhile(lambda line: not line.startswith("|"), found.get(roles.MUST_HAVES, "").splitlines())
    rows = [_cells(line) for line in takewhile(lambda line: line.startswith("|"), from_the_table)][1:]
    return [row for row in rows if len(row) == 3 and not set(row[0]) <= set("-: ")][:MOST_WANTED]


def _wants(asked: Sequence[Sequence[str]]) -> str:
    """The short table of what they want and how strong you are there."""
    rows = []
    for want, _, strength in asked:
        plain = strength.strip("*_ ").rstrip(".")
        rows.append([_plain_want(want), f"**{plain}**" if plain.lower() == "gap" else plain])
    return table(["They want", "You"], rows) if rows else f"{NOT_FOUND}."


def _answers(text: str) -> str:
    """The answers to have ready, word for word, each under what they may ask about."""
    out = []
    for part in re.split(r"(?m)^(?=### )", text):
        m = re.match(r"### +(.+)\n", part)
        said = re.search(r"(?ms)^\s*(?:[-*] +)?\*\*If they ask:?\*\*:?\s*(.+?)(?=^\s*[-*] +\*\*|^\s*$|\Z)", part)
        if not m or not said:
            continue
        answer = " ".join(said[1].split())
        quoted = re.match(r"[\"“](.+)[\"”](.*)$", answer)
        spoken, after = (quoted[1], quoted[2].strip()) if quoted else (answer, "")
        out.append("\n\n".join(filter(None, (f"### {_plain_want(m[1])}", f'> "{spoken}"', after))))
    return "\n\n".join(out) or (f"{NONE}." if nothing(text) else NO_ANSWERS)


def _examples(asked: Sequence[Sequence[str]]) -> str:
    """Your best examples: for research from before they were asked for, and for a prompt of your own that does not."""
    strong = [(want, evidence) for want, evidence, how in asked if how.strip("*_ ").lower() == "strong"]
    return "\n".join(f"- **{_label(want)}:** {evidence}" for want, evidence in strong) or f"{NONE}."


def preparation_sections(found: Mapping[str, str]) -> dict[str, str]:
    """Every section of a Preparation note, from what the two steps of the deep research wrote."""
    asked = _asked_for(found)
    whole = "\n\n".join(f"### {h}\n\n{_demoted(found[h].strip())}" for h in KEPT_WHOLE if found.get(h, "").strip())
    return {
        WANT: _wants(asked),
        ANSWERS: _answers(found.get(roles.LETTER_GAPS, "")),
        EXAMPLES: found.get(EXAMPLES, "").strip() or _examples(asked),
        QUESTIONS: found.get(QUESTIONS, "").strip() or f"{NOT_FOUND}.",
        WORKING_NOTES: roles.folded(WORKING_TITLE, whole) if whole else roles.NOT_PREPARED,
    }


def preparation_note(found: Mapping[str, str] | None = None) -> str:
    """A role's Preparation note: empty of all but its headings until the research before a draft fills it."""
    none = dict.fromkeys(HEADINGS[roles.PREPARATION], roles.NOT_PREPARED)
    return roles.with_sections(f"{READ_BEFORE}\n", preparation_sections(found) if found else none)


def preparation_again(role: str, found: Mapping[str, str], existing: str) -> Renewed:
    """A Preparation note with what was prepared now in place of what it had."""
    if not existing:
        return Renewed(preparation_note(found))
    return renewed(role, roles.PREPARATION, existing, preparation_sections(found))


def unprepared(role: str, existing: str) -> Renewed:
    """A Preparation note as a new role has it, once the research it came from is gone."""
    if not existing:
        return Renewed(preparation_note())
    return renewed(role, roles.PREPARATION, existing, dict.fromkeys(HEADINGS[roles.PREPARATION], roles.NOT_PREPARED))


def is_prepared(text: str) -> bool:
    """Whether a Preparation note has been filled in, by the research in depth."""
    return not _placeholder(roles.sections(text)[1].get(WORKING_NOTES, ""))


def _note(folder: Path, note: str) -> str:
    path = folder / f"{note}.md"
    return files.note_text(path) if path.is_file() else ""


def working_notes(folder: Path) -> str:
    """What a draft is written from: each part that was prepared under its "## " heading, wherever the role's layout has it.

    "" when nothing was. In a role from before this format, that is its Application note and part of its Company note.
    """
    if not fixed(folder):
        prepared, company = (roles.sections(_note(folder, n))[1] for n in (roles.APPLICATION, roles.COMPANY))
        body = {h: prepared[h] for h in roles.PREPARED if h in prepared}
        return roles.with_sections("", body | {h: company[h] for h in PROFILE if h in company})
    body = roles.sections(_note(folder, roles.PREPARATION))[1]
    inside = roles.unfolded(body.get(WORKING_NOTES, ""), WORKING_TITLE)
    found: dict[str, str] = {}
    parts = re.split(r"(?m)^### (.+?)[ \t]*$", inside)
    for h, text in zip(parts[1::2], parts[2::2], strict=True):
        if h in KEPT_WHOLE and h not in found:
            found[h] = _promoted(text.strip())
    if not found:
        return ""
    if not _placeholder(body.get(QUESTIONS, "")):
        found[QUESTIONS] = body[QUESTIONS]
    return roles.with_sections("", found)


def answers_in(folder: Path) -> str:
    """Where a role has the answers about what you lack, as a message names it."""
    if fixed(folder):
        return f'"{ANSWERS}" in the {roles.PREPARATION} note'
    return f'"{roles.LETTER_GAPS}" in the {roles.APPLICATION} note'


def closed_to_you_in(folder: Path) -> str:
    """Where a role's Company note says which countries they hire in."""
    row = ROWS[roles.COMPANY, GLANCE][3]
    return f"{row} in the {roles.COMPANY} note" if fixed(folder) else f"Where they hire in the {roles.COMPANY} note"


# ---------- Application ----------


@dataclass
class Drafted:
    """What a draft came to, as far as the Application note says it (draft.Outcome)."""

    bad: Sequence[str] = ()
    warn: Sequence[str] = ()
    fitted: Sequence[str] = ()
    reasons: Sequence[str] = ()
    whose: str = ""  # what to reread about whose reason it is, "" when it is yours
    next_step: str = ""  # what to do about a draft that failed
    log: str = field(default="")  # the line for the Log, when it is not the one a new draft gets
    stopped: bool = False  # it never came to its checks, so `bad` says why, and what was there before stays


def application_note(cfg: Config, name: str) -> str:
    """A new role's Application note."""
    body = {
        REREAD: NOT_DRAFTED,
        DOCUMENTS: documents_table(cfg, name),
        REASON: NO_REASON,
        LOG: roles.NOTHING_LOGGED,
    }
    return roles.with_sections("", body)


def with_documents(cfg: Config, name: str, existing: str) -> str:
    """An Application note with the documents the role has now. Nothing else in it changes."""
    top, body = roles.sections(existing)
    body = body | {DOCUMENTS: documents_table(cfg, name, body.get(DOCUMENTS, ""))}
    in_order = {h: body[h] for h in HEADINGS[roles.APPLICATION] if h in body}
    return roles.with_sections(top, roles.in_order(in_order, body))


def _kind(cfg: Config, file: Path) -> str:
    """The row of the documents table a file belongs in: CV, Cover letter, or its own name."""
    cv, letter = ROWS[roles.APPLICATION, DOCUMENTS]
    if " - Cover letter (" in file.stem:
        return letter
    name = str(cfg.get("applicant_name") or "")
    return cv if name and file.stem.startswith((f"{files.name_part(name)} - ", f"{name} - ")) else file.stem


def documents_table(cfg: Config, name: str, existing: str = "") -> str:
    """The Documents section: a row for each document, with a link to read it and one to change it.

    What you added stays: a row of your own at the end of the table, and any other line under it.
    """
    here: dict[str, dict[str, Path]] = {label: {} for label in ROWS[roles.APPLICATION, DOCUMENTS]}
    for p in roles.document_files(cfg, name):
        label, suffix = _kind(cfg, p), p.suffix.lower()
        if suffix in here.get(label, {}):  # a second CV, for a company by another name
            label = p.stem
        here.setdefault(label, {})[suffix] = p
    rows = []
    for label, found in here.items():
        pdf = found.pop(".pdf", None)
        read = _document_link(cfg, name, pdf, "PDF") if pdf else "None yet" if not found else "No PDF yet"
        change = " · ".join(_document_link(cfg, name, p, "Edit") for p in found.values())
        rows.append([f"**{cell(label)}**", read, change or ("None yet" if not pdf else "")])
    yours, below = [], []
    for line in existing.splitlines():
        if not line.lstrip().startswith("|"):
            below.append(line)
        elif not _is_our_row(line, name):
            yours.append(line.strip())
    listing = "\n".join([table(["Document", "Read it", "Change it"], rows), *yours])
    return "\n\n".join(filter(None, (listing, "\n".join(below).strip())))


def _document_link(cfg: Config, name: str, p: Path, label: str) -> str:
    """A link to one of the role's documents, for a cell of a table: there the | of a wiki link needs a backslash."""
    if cfg.get("apps_dir") and cfg.get("documents_url"):  # served over the web from another machine
        return f"[{label}](<{str(cfg['documents_url']).rstrip('/')}/{quote(name)}/{quote(p.name)}>)"
    if cfg.get("apps_dir"):
        return f"[{label}]({roles.file_url(p)})"
    return f"[[{cfg['roles_folder']}/{name}/{p.name}\\|{label}]]"


def _is_our_row(line: str, name: str) -> bool:
    """Whether a line of the documents table is one we wrote: its head, or a row whose links all lead to the role's files."""
    cells = _cells(line)
    if cells[:1] == ["Document"] or all(set(c) <= set("-: ") for c in cells):
        return True
    if not re.fullmatch(r"\*\*.+\*\*", cells[0]) or len(cells) != 3:
        return False
    targets = re.findall(r"\[(?:PDF|Edit)\]\(<([^>]+)>\)|\[\[([^\]|\\]+)\\?\|(?:PDF|Edit)\]\]", " ".join(cells[1:]))
    said = re.sub(
        r"\[(?:PDF|Edit)\]\(<[^>]+>\)|\[\[[^\]]+\|(?:PDF|Edit)\]\]|None yet|No PDF yet|·", "", " ".join(cells[1:])
    )
    return not said.strip() and all(f"/{name}/" in unquote(url or path) for url, path in targets)


def _to_reread(text: str) -> str:
    """One thing to reread, with what it is about in bold when it starts with that: "Cover letter: ..."."""
    text = roles.inline(text).strip()
    m = re.match(r"([^:*`\"]{2,30}):\s+(\S.*)$", text)
    return (
        f"**{m[1]}:** {sentence(m[2])}"
        if m
        else f"**{sentence(text)}**"
        if len(text) < 60
        else f"**Check:** {sentence(text)}"
    )


_TICK = re.compile(r"- \[(.)\] (.+)")
_ITEMS = 40  # how many of its own lines to reread rolecrawl knows again, in one role


def _items(new: Drafted) -> list[str]:
    """What there is to reread in a new draft, each once."""
    return list(dict.fromkeys([*([new.whose] if new.whose else []), *map(_to_reread, new.warn)]))


def _is_our_item(name: str, item: str) -> bool:
    return any(cards.is_ours(name, mark(roles.APPLICATION, f"{REREAD}, {n}"), item) for n in range(_ITEMS))


def _reread(name: str, existing: str, new: Drafted, keep: bool) -> str:
    """What to reread, below a box with what failed when the draft did not pass.

    A line you ticked stays ticked, and one you wrote stays. What there was to reread in the draft before goes with it,
    unless `keep` says that only the pages were looked at again, as after your own edit.
    """
    items = _items(new)
    done, earlier, yours = {}, [], []
    for line in existing.splitlines():
        m = _TICK.fullmatch(line.strip())
        if m and (m[2] in items or _is_our_item(name, m[2])):
            done[m[2]] = m[1]
            earlier.append(m[2])
        elif line.strip() and not line.startswith((">", NOT_KNOWN)) and line.strip() not in (NOT_DRAFTED, f"{NONE}."):
            yours.append(line)
    items = list(dict.fromkeys([*(earlier if keep else ()), *items]))
    parts = []
    if new.bad:
        failed = "\n".join(f"> - {roles.inline(b)}" for b in new.bad)
        title = "The draft stopped" if new.stopped else "This draft did not pass its checks"
        parts.append(f"> [!failure] {title}\n{failed}\n>\n> {new.next_step}")
    nothing = NOT_DRAFTED if new.stopped and NOT_DRAFTED in existing else f"{NONE}."
    parts.append("\n".join(f"- [{done.get(i, ' ')}] {i}" for i in items) or nothing)
    return "\n\n".join(filter(None, (*parts, "\n".join(yours).strip())))


def to_reread(name: str, new: Drafted) -> str:
    """The first section of an Application note for a draft that came to this, with nothing ticked."""
    return _reread(name, "", new, keep=False)


def own_items(name: str, text: str, new: Drafted) -> dict[str, str]:
    """The lines to tick in an Application note that are rolecrawl's own, for cards.wrote()."""
    there = [m[2] for line in text.splitlines() if (m := _TICK.fullmatch(line.strip()))]
    items = [item for item in there if item in _items(new) or _is_our_item(name, item)]
    return {mark(roles.APPLICATION, f"{REREAD}, {n}"): item for n, item in enumerate(items[:_ITEMS])}


def drafted(cfg: Config, name: str, existing: str, new: Drafted, again: bool = False) -> str:
    """An Application note with what a draft came to. `again` is for your own edit, checked again: the reason stays."""
    text = with_documents(cfg, name, existing or application_note(cfg, name))
    text = renewed(name, roles.APPLICATION, text, {}).text  # its headings in order
    top, body = roles.sections(text)
    text = roles.with_sections(top, body | {REREAD: _reread(name, body.get(REREAD, ""), new, again)})
    if not again:
        said = " ".join(map(sentence, new.reasons))
        reason = f"{said} {IF_NOT_TRUE}" if said else "The letter gives none."
        text = renewed(name, roles.APPLICATION, text, {REASON: reason}).text
    return log_line(text, new.log or _drafted_line(new))


def record(cfg: Config, folder: Path, new: Drafted, again: bool = False) -> None:
    """Write what a draft came to in the role's Application note, and what in it is rolecrawl's own."""
    text = ""

    def recorded(now: str) -> str:
        nonlocal text
        text = drafted(cfg, folder.name, now, new, again)
        return text

    with note_lock():
        change_note(folder / f"{roles.APPLICATION}.md", recorded, make=True)
        ours = own_items(folder.name, text, new)
        cards.wrote(folder.name, ours if again else ours | marks(roles.APPLICATION, text, (REASON,)))


def _drafted_line(new: Drafted) -> str:
    """The Log's line on a new draft. It only counts what to reread and what failed, which stand under their own heading."""
    n = len(new.warn) + bool(new.whose)
    if new.bad:
        failed = f"{len(new.bad)} check{'s' if len(new.bad) != 1 else ''} failed"
        said = f'drafted the CV and letter, and {failed}. "{REREAD}" says which.'
    else:
        reread = f", with {n} thing{'s' if n != 1 else ''} to reread" if n else ""
        said = f"drafted the CV and letter. Every check passed{reread}."
    fitted = new.fitted if len(new.fitted) < 2 else ["both were set tighter to fit their pages"]
    return " ".join([said, *map(sentence, fitted)])


def without_letter(name: str, existing: str) -> str:
    """An Application note whose letter is gone: what there was to reread, and the reason it gave."""
    top, body = roles.sections(existing)
    yours = _reread(name, body.get(REREAD, ""), Drafted(), keep=False).removeprefix(f"{NONE}.").strip()
    new = {REREAD: "\n\n".join(filter(None, (NOT_DRAFTED, yours)))}
    text = roles.with_sections(top, body | new)
    if not _placeholder(body.get(REASON, "")):
        text = renewed(name, roles.APPLICATION, text, {REASON: NO_REASON}).text
    return text


# ---------- the log ----------

ENTRY = 20  # words: about the most that one entry shows. What it is about in full has a heading of its own

_DAY = re.compile(r"(?m)^### .+$")
_STARTED_AT = re.compile(r" at \d\d:\d\d(?=\.)")  # the older layout has no time but this, and here each line has one


def day(now: datetime) -> str:
    """The heading of a day in the Log: ### 24 December."""
    return f"### {now.day} {now:%B}"


def log_line(text: str, line: str, now: datetime | None = None) -> str:
    """An Application note with one line more in its Log, in the layout the note has.

    In this format the newest day comes first, and the newest line first in it. What you wrote there stays where it is.
    """
    if text.strip() and not is_fixed(roles.APPLICATION, text):
        return roles.log_line(text, line)
    now = now or datetime.now()
    top, body = roles.sections(text)
    had = body.get(LOG, "").strip()
    had = "" if had == roles.NOTHING_LOGGED else had
    entry = f"- **{now:%H:%M}** {_logged(line)}"
    first = _DAY.search(had)
    if first and first[0].strip() == day(now):
        before, after = had[: first.end()], had[first.end() :].lstrip("\n")
        had = f"{before}\n\n{entry}\n{after}"
    else:
        at = first.start() if first else len(had) if had else 0
        before, after = had[:at].strip(), had[at:].strip()
        had = "\n\n".join(filter(None, (before, f"{day(now)}\n\n{entry}", after)))
    in_order = {h: (body | {LOG: ""})[h] for h in HEADINGS[roles.APPLICATION] if h in body or h == LOG}
    return roles.with_sections(top, roles.in_order(in_order | {LOG: had}, body | {LOG: had}))


def _logged(line: str) -> str:
    """A line as the Log of this format has it: a sentence, with no time in it that stands before it already."""
    return sentence(_STARTED_AT.sub("", line, count=1) if line.startswith("drafting started") else line)


def is_logged(text: str, line: str) -> bool:
    """Whether the Log has this line already, in either layout."""
    log = roles.sections(text)[1].get(LOG, "")
    return roles.inline(line) in log or _logged(line) in log


def _application_is_fixed(folder: Path, now: str) -> bool:
    """Whether a role's Application note has this format, or is to have it: `now` is its text, "" for one to be made."""
    return is_fixed(roles.APPLICATION, now) if now.strip() else fixed(folder)


def with_log_line(cfg: Config, folder: Path, now: str, line: str, instead_of: str = "") -> str:
    """A role's Application note with its documents as they are now and one line more in its Log. `now` is its text.

    A line that was logged a moment ago and that this one says again, with more, is `instead_of`: it takes its place.
    """
    in_format = _application_is_fixed(folder, now)
    had, has = ((_logged if in_format else roles.inline)(said) for said in (instead_of, line))
    if instead_of and had in roles.sections(now)[1].get(LOG, ""):
        before, after = now.split(had, 1) if in_format else now.rsplit(had, 1)  # the newest is first there, or last
        return f"{before}{has}{after}"
    if not in_format:
        return roles.log_line(roles.application_note(cfg, folder.name, existing=now), line)
    return log_line(with_documents(cfg, folder.name, now or application_note(cfg, folder.name)), line)


def refresh_documents(cfg: Config) -> int:
    """Rewrite each role's Application note whose list of documents changed. Returns how many changed.

    Notes that are already right are left alone: every write is a new revision for sync tools such as Obsidian LiveSync.
    """
    changed = 0
    for index in roles.index_notes(cfg):
        p, name = index.parent / f"{roles.APPLICATION}.md", roles.name_of(index)
        old = files.note_text(p) if p.exists() else ""
        new_format = _application_is_fixed(index.parent, old)

        def listed(now: str, name: str = name, new_format: bool = new_format) -> str:
            if new_format:
                return with_documents(cfg, name, now or application_note(cfg, name))
            return roles.application_note(cfg, name, None, now)

        if listed(old) != old:  # nearly every note is right: no lock to wait for
            with roles.left_if_gone(cfg):
                changed += change_note(p, listed, make=True)
    return changed
