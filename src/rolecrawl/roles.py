"""Where each role's notes live in the vault, and the notes that sit beside its Index.

Every role gets a folder in the tracker's Roles/ folder, named "<Company>, <Role> - <Location>":

  Index.md         the tracker's note: properties, then why the role fits, what is missing and your notes
  Ad.md            the advert, word for word, and nothing else
  Company.md       one profile of the employer
  Application.md   what to reread before you send it, the documents, a log
  Preparation.md   what they want against your evidence, and what they may ask

Each note has one job, and the same headings in the same order in every role: layout.py has them, and writes them
(decision 0067). This module has what every note shares. It also has the layout of roles from before: there a section
appears once it has content, and Application holds what is now in Preparation (decision 0039). A role keeps the layout
its notes have. The tracker reads only Index.md.

The tailored CV and cover letter are saved in the role's own folder, beside these notes, so
they sync with the vault. When `documents_dir` is set they go in a folder of the same name there.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from . import files, names, ui
from .common import Config, Job, config_path, saved, today

INDEX, AD, COMPANY, APPLICATION, PREPARATION = "Index", "Ad", "Company", "Application", "Preparation"
NOTES = (INDEX, AD, COMPANY, APPLICATION, PREPARATION)
# From here to EARLIER: the layout of roles from before decision 0067. New ones have that of layout.py.
# Index.md's sections, in order. The pipeline never writes below the last one.
SUMMARY, FIT, BEFORE, DETAILS, MY_NOTES = "Summary", "Fit", "Before you apply", "Details", "My notes"
GAPS = "Gaps"  # a section of its own until decision 0039: in Fit now
# Company.md's sections, in order, and the field that the light research had for each. layout.in_earlier_sections()
# makes them of what the research answers now.
COMPANY_SECTIONS = {
    "Mission": "stands_for",
    "Values": "values",
    "Culture": "culture",
    "Benefits": "benefits",
    "What employees say": "employees_say",
    "Certifications": "certifications",
    "Recent news": "news",
    "Red flags": "red_flags",
    "Where they hire": "hires_from",
    "Sources": "sources",
}
# Application.md's sections, in order. The deep research fills the first eight; the last two are kept by code.
WANT, MUST_HAVES, LETTER_GAPS, THEIR_WORDS, ADDRESS, REASONS, OPENINGS, QUESTIONS = (
    "What they want most",
    "Must-haves against the evidence",
    "Gaps for the letter",
    "Their words",
    "Who to address and tone",
    "Reasons to want this job",
    "How the letter could open",
    "Questions to ask them",
)
PREPARED = (WANT, MUST_HAVES, LETTER_GAPS, THEIR_WORDS, ADDRESS, REASONS, OPENINGS, QUESTIONS)
DOCUMENTS, LOG = "Documents", "Log"
# The last section of a Company or Application note, once research or a new draft has replaced text there. Nothing
# tells text you typed into a section from the research it was in, so what is replaced is kept, never dropped.
EARLIER = "Earlier research"
EARLIER_INTRO = "What stood in this note before, in case you typed in it or still need it. Delete what you do not need."
EARLIER_TITLE = "Open what the older notes said"
# What earlier versions wrote there in its place, above text that was not folded
_EARLIER_INTROS = (
    EARLIER_INTRO,
    "What later research or a new draft replaced, kept in case you had typed in it. Delete what you do not need.",
    "From before the company notes had fixed sections. The next research replaces it.",
    "From before the company notes had fixed sections.",
)
FOLDED = "earlier"  # the callout that the stylesheet makes grey
NOT_PREPARED = "Not prepared yet."
NOT_RESEARCHED = "Not researched yet."
# What a new Index has under "My notes" until you write there, now and in earlier versions.
YOUR_NOTES = (
    "Write your own notes here. They are never overwritten, and are read when your CV and cover letter are drafted."
)
EARLIER_YOUR_NOTES = ("Yours: the pipeline never writes below this heading.",)
NOT_FOUND = "Not found"
NOTHING_LOGGED = "Nothing yet."
# What a section's text says when the research found nothing for it: such a section is left out.
_NOTHING = re.compile(r"\s*(?:[-*] )?(?:not|none|nothing) found\.?\s*|\s*(?:[-*] )?none\.?\s*", re.I)
# What stands in a new Application note until it has a section
NOTHING_HERE = f"Nothing here yet. Moving the role to {names.TO_DRAFT} prepares the application and drafts the CV and cover letter."
# These two match the sentence alone: what you typed before or after it, on its line too, is yours
_NOTHING_HERE = re.compile(rf"(?m)^{re.escape(NOTHING_HERE)}[ \t]*(?:\n|\Z)|{re.escape(NOTHING_HERE)}[ \t]*")
_NO_RESEARCH = re.compile(
    rf"Not researched yet\. Moving the role to (?:{names.TO_DRAFT}|Generate) researches the company first\."
)
# What it says in place of that while the AI for research does none on the web, with ai.NO_WEB after it
_NO_WEB = re.compile(
    r"Not researched: [^\n]*? does no research on the web here\. Name an AI that does in research_provider\."
)
# The sentence that opens a Company note once it is researched: by the daily run, or before an application
RESEARCHED = {
    "light": "Quick research by the AI with web search. Check anything you'll rely on.",
    "deep": "Full research by the AI with web search. Check anything you'll rely on.",
}
# The same before decision 0044, when a property said which of the two it was
EARLIER_RESEARCHED = "Researched by Claude with web search. Check anything you'll rely on."
# Both since then, while Claude was the only AI: a note keeps its sentence until the company is researched again
BY_CLAUDE = {depth: said.replace("the AI", "Claude") for depth, said in RESEARCHED.items()}
_OPENING = re.compile(
    "|".join(
        [
            _NO_RESEARCH.pattern,
            _NO_WEB.pattern,
            *map(re.escape, (EARLIER_RESEARCHED, *BY_CLAUDE.values(), *RESEARCHED.values())),
        ]
    )
)
# That property, when it says what rolecrawl wrote there and nothing else, in no line below it either
DEPTH = re.compile(
    r"""(?m)^depth:(?:[ \t]*(["']?)(light|deep)\1|[ \t]*(?:""|''))?[ \t]*(?:\r?\n|\Z)"""
    r"(?!(?:[ \t]*(?:#.*)?\r?\n)*(?:[ \t]+\S|-\s))"
)
# What documents_section writes. Any other line under Documents is yours. The status was Generate before 5.0.0
_NO_DOCUMENTS = re.compile(
    rf"^None yet\. Moving the role to (?:{names.TO_DRAFT}|Generate) drafts the CV and cover letter\.\s*"
)
_DOCUMENT_LINK = re.compile(r"- (?:\[(?P<file>.+)\]\(<(?P<url>.+)>\)|\[\[(?P<path>.+)\|(?P<note>.+)\]\])\s*")
# What inert() makes harmless in text an advert or Claude wrote, before it goes into a note. Each matches only when
# an even number of backslashes comes before it, so "\\![](...)" is still caught: there the backslash is escaped.
_UNESCAPED = r"(?<!\\)((?:\\\\)*)"
_WEB = r"(?:https?://|mailto:)"  # what a link may go to; the rest (obsidian://, file:, javascript:, &#…;) is escaped
# What may stand before a block on its line: indentation, blockquote markers and list markers, in any mix
_LEAD = r"(?:[ \t]|>|[-*+](?=[ \t])|\d{1,9}[.)](?=[ \t]))*"
_FENCE = re.compile(rf"^({_LEAD})(`{{3,}}|~{{3,}})(.*)$")
_HEADING = re.compile(rf"^({_LEAD})(?=#{{1,2}}(?:[ \t]|$))")  # "# " and "## ": a "## " line would start a section
_SETEXT = re.compile(rf"^({_LEAD})(?=(?:=+|-+)[ \t]*$)")  # a line of = or - under text makes that text a heading
_EMBED = re.compile(_UNESCAPED + r"!(?=\[)")  # ![alt](https://...) loads an image, ![[note]] shows another note
_EMAIL = r"[^\s<>@]+@[^\s<>]+>"
_TAG = re.compile(_UNESCAPED + rf"<(?=[A-Za-z/!?])(?!{_WEB}[^\s<>]*>|{_EMAIL})", re.I)  # <img>, <iframe>, not links
_LINK = re.compile(_UNESCAPED + rf"\]\((?!\s*<?\s*(?:{_WEB}|#))", re.I)  # [text](target) whose target is no web page
# [label]: target, whose label may hold escaped brackets and line breaks; a footnote, [^1]: text, is left alone
_DEFINITION = re.compile(rf"(?m)^({_LEAD})\[(?!\^)(?=(?:\\.|[^\]\\])+\]:\s*+<?\s*+(?!{_WEB}))", re.I)
_INLINE_QUERY = re.compile(_UNESCAPED + r"`(?=\s*\$?=)")  # Dataview's inline queries, `= ...` and `$= ...`


def inert(text: str, headings: bool = True) -> str:
    """Markdown an advert or Claude wrote, with what Obsidian would load, embed or run made plain text.

    Remote images, embeds of other notes, HTML, links to anything but a web page or an email address,
    Dataview's inline queries and Templater's commands are escaped, so they show as the characters
    they are. Every code fence loses its language, which is what a plugin such as Dataview acts on,
    and a block left open is closed. With `headings`, a "# " or "## " heading is escaped too: in an
    Index, Company or Application note it would start a section of its own. Code is escaped like the
    rest, as working out exactly where Obsidian's code begins and ends is where a gap would hide.
    Links to web pages, lists, tables, emphasis, callouts and footnotes are left as they are.
    Running it twice changes nothing more.
    """
    text = re.sub(r"\r\n?", "\n", text).replace("<%", "<\\%")  # Templater reads the file's text, escaped or not
    text = _INLINE_QUERY.sub(r"\1\\`", _DEFINITION.sub(r"\1\\[", text))  # either may run across lines
    out: list[str] = []
    fence, lead, previous = "", "", ""
    for line in text.split("\n"):
        if m := _FENCE.match(line):
            if not fence:
                fence, lead = m[2], re.sub(r"[^ \t>]", " ", m[1])  # where a closing fence for it would sit
            elif m[2][0] == fence[0] and len(m[2]) >= len(fence):  # its language is gone, so it closes
                fence = ""
            out.append(f"{m[1]}{m[2]}")
        else:
            out.append(_inert_line(line, headings, previous))
        previous = line
    if fence:  # closed here, so the text after it in the note is never read as code
        out.append(f"{lead}{fence}")
    return "\n".join(out)


def inline(text: str) -> str:
    """inert() for a value that goes into a note after other text on its line, such as a list item or a heading.

    Its line breaks become spaces: after a prefix, no line of it can start a code block, a heading or a section.
    """
    one = " ".join(re.sub(r"\r\n?", "\n", text).split()).replace("<%", "<\\%")
    return _inert_line(_INLINE_QUERY.sub(r"\1\\`", _DEFINITION.sub(r"\1\\[", one)), False, "")


def without_links(text: str) -> str:
    """Text without its links to web pages, nor the brackets round one, for a sentence that is quoted elsewhere."""
    return re.sub(r"\s*\(?\[[^\]\[]*\]\(<?https?://[^)\s]+\)\)?", "", text)


def _inert_line(line: str, headings: bool, previous: str) -> str:
    """One line that is not a code fence, made inert as inert() says."""
    if headings:
        line = _HEADING.sub(r"\1\\", line)
        if previous.strip():
            line = _SETEXT.sub(r"\1\\", line)
    for pattern, char in ((_EMBED, "!"), (_TAG, "<"), (_LINK, "](")):
        line = pattern.sub(r"\1\\" + char, line)  # none of the characters is special in a replacement
    return line


def where_label(remote: str | None) -> str:
    """The location part of a folder name, from the review's remote value; '' when the countries aren't stated."""
    return "" if not remote or remote == "Unclear" else remote


def sections(text: str) -> tuple[str, dict[str, str]]:
    """A note split into what comes before its first "## " heading, and each section's body by heading.

    Two sections with one heading are read as one, the second below the first, so neither is lost.
    """
    parts = re.split(r"(?m)^## +(.+?) *$", text)
    out: dict[str, str] = {}
    for heading, raw in zip(parts[1::2], parts[2::2], strict=True):
        h, body = heading.strip(), raw.strip()
        out[h] = f"{out[h]}\n\n{body}".strip() if h in out else body
    return parts[0], out


def folded(title: str, text: str) -> str:
    """Text in a callout that starts closed, for what most readers never need."""
    body = "\n".join(f"> {line}".rstrip() for line in text.strip().splitlines())
    return f"> [!{FOLDED}]- {title}\n{body}"


def _fold(text: str, title: str) -> tuple[str, str] | None:
    """What folded() put in the callout with this title, and the text around it. None when there is none."""
    lines = text.splitlines()
    head = re.compile(rf">\s*\[!\w+\][-+]?\s*{re.escape(title)}\s*$")
    start = next((i for i, line in enumerate(lines) if head.match(line)), None)
    if start is None:
        return None
    end = next((i for i, line in enumerate(lines) if i > start and not line.startswith(">")), len(lines))
    inside = [line[1:].removeprefix(" ") for line in lines[start + 1 : end]]
    return "\n".join(inside), "\n".join([*lines[:start], *lines[end:]])


def unfolded(text: str, title: str) -> str:
    """What folded() put in the callout with this title, or "" when there is none."""
    found = _fold(text, title)
    return found[0] if found else ""


def in_earlier(section: str) -> tuple[str, str]:
    """What the section EARLIER keeps, and what you typed there outside its fold.

    Before it had a fold, all below its introduction is what it keeps.
    """
    inside, around = _fold(section, EARLIER_TITLE) or ("", section)
    for intro in _EARLIER_INTROS:
        around = around.replace(intro, "", 1)
    return (inside.strip(), around.strip()) if inside else (around.strip(), "")


def with_earlier(section: str, parts: Sequence[str] = ()) -> str:
    """The section EARLIER with these parts added to what it keeps, all in one fold. "" when that is nothing."""
    kept, yours = in_earlier(section)
    inside = "\n\n".join(filter(None, (kept, *(part.strip() for part in parts))))
    fold = f"{EARLIER_INTRO}\n\n{folded(EARLIER_TITLE, inside)}" if inside else ""
    return "\n\n".join(filter(None, (fold, yours)))


def replaced(old: dict[str, str], new: dict[str, str]) -> dict[str, str]:
    """A note's sections with `new` put in, and what that replaces kept under EARLIER, dated.

    A section is kept whole when any line of it is not in its new text. Placeholders are not kept, nor
    is text EARLIER holds already.
    """
    earlier = old.get(EARLIER, "")
    kept = "\n".join(in_earlier(earlier))
    parts = []
    for heading, text in new.items():
        was = old.get(heading, "").strip()
        if was in ("", NOT_FOUND, NOT_PREPARED, NOT_RESEARCHED) or was in kept:
            continue
        if not {line.strip() for line in was.splitlines()} <= {line.strip() for line in text.splitlines()} | {""}:
            parts.append(f"### {heading}, until {today()}\n\n{was}")
    out = old | new
    return out | {EARLIER: with_earlier(earlier, parts)} if parts else out


def nothing(text: str) -> bool:
    """Whether a section's text, or a point, says only that nothing was found."""
    return not text.strip() or bool(_NOTHING.fullmatch(text))


def in_order(known: dict[str, str], every: dict[str, str]) -> dict[str, str]:
    """`known` first, then every other section of the note: those you added, with EARLIER last."""
    yours = {h: text for h, text in every.items() if h not in known and h != EARLIER}
    return known | yours | ({EARLIER: every[EARLIER]} if every.get(EARLIER) else {})


def with_sections(top: str, body: dict[str, str]) -> str:
    """A note from its top and its sections, in the order given, one blank line around each heading."""
    out = [top.rstrip(), ""] if top.strip() else []
    for heading, text in body.items():
        out += [f"## {heading}", "", text.strip(), ""]
    return "\n".join(out)


# A note's properties, when it has them, and the blank lines before its first line of text
_BEFORE_TEXT = re.compile(r"\A(?:---[ \t]*\r?\n(?:[^\n]*\n)*?---[ \t]*(?:\r?\n|\Z))?(?:[ \t]*\r?\n)*")


def title_line(company: str, title: str) -> str:
    """The title heading Index and Ad notes had before 5.1.0. New notes have none: Obsidian shows the file name."""
    return f"# {inline(company)}: {inline(title)}"


def first_title(text: str) -> str:
    """The level 1 heading a note opens with, after its properties, or "" when its first line is anything else."""
    before = _BEFORE_TEXT.match(text)
    line = text[before.end() if before else 0 :].partition("\n")[0].rstrip("\r")
    return line if line.startswith("# ") else ""


def without_title(text: str, title: str) -> str:
    """A note without `title` and one blank line after it, or as it is unless it opens with exactly that line."""
    if not title or first_title(text) != title:
        return text
    before = _BEFORE_TEXT.match(text)
    start = before.end() if before else 0
    rest = re.sub(r"\A\r?\n(?:[ \t]*\r?\n)?", "", text[start + len(title) :])
    return text[:start] + rest


def folder_name(company: str, title: str, where: str) -> str:
    """'Company, Role - Location', as a name every system can hold (files.safe_name).

    The location is left off when the title already names it, so "Frontend Engineer (UK)"
    doesn't become "Frontend Engineer (UK) - UK".
    """
    name = f"{company}, {title}"
    if where and not re.search(rf"(?<!\w){re.escape(where)}(?!\w)", title, re.I):
        name += f" - {where}"
    return files.safe_name(name)


def archive_dir(cfg: Config) -> Path:
    """Where roles you're not applying for are kept: Archive/, beside Roles/, so they're off the board but not forgotten."""
    return Path(cfg["roles_dir"]).parent / "Archive"


CONNECT = "Connect its drive or let it sync"  # what an alert says to do about a vault that is not there


class VaultAwayError(OSError):
    """The vault, or the folder of roles in it, is not there or cannot be used, so nothing may be written.

    `what` names it by its path and `plain` without one, for a log or heartbeat_url. `check` is what to look at first,
    `moved` the setting to correct when it is somewhere else, and `also` the one other cause. `short` is all of it for an
    alert (names.Reason). `is_new` says that rolecrawl has never used it, so there is nothing to lose by making it.
    `there` says that it is in its place and cannot be used.
    """

    is_new = there = False

    def __init__(self, what: str, plain: str, check: str, moved: str = "", also: str = "", short: str = ""):
        super().__init__(what)
        self.what, self.plain, self.check, self.moved, self.also = what, plain, check, moved, also
        self.short = short or f"{plain}. {check}."

    def says(self, so: str, then: str = ", then run this again", *, paths: bool = True) -> str:
        """What is wrong and what to do about it: `so` is what came of it, and `then` what follows the check."""
        settings_file = ui.short(config_path()) if paths else "config.toml"
        moved = f" {self.moved} in {settings_file}." if self.moved else ""
        return f"{self.what if paths else self.plain}, so {so}. {self.check}{then}.{moved}{self.also}"


class VaultAwayStop(SystemExit):
    """A command's stop because the vault is away. `summary` has no path in it, as heartbeat_url is another service.

    `then` ends the alert, for a run that has something else to say than that the next one makes up for it.
    """

    def __init__(self, away: VaultAwayError, so: str = "nothing was done", then: str = names.ONCE_FIXED) -> None:
        super().__init__(away.says(so))
        self.summary = names.Reason(away.says(so, paths=False), f"{away.short} {then}")


def board_is_there(cfg: Config) -> bool:
    """Whether the vault has a Roles/ folder yet. Raises VaultAwayError when that folder or the vault cannot be listed.

    Path.glob, which lists the roles, hides such an error. So a drive that does not answer looks like an empty board.
    So does a vault that has lost what was in it: the mount point of a drive that is not there, a folder not synced yet,
    or a tracker folder with another name. It had something when a role is known, or when a run has remembered adverts,
    as each run writes a note in the tracker folder. init makes a new Roles/ when you took it away yourself.
    """
    from . import cards  # here: it imports this module

    vault, folder = Path(cfg["vault"]), Path(cfg["roles_dir"])
    has_run = saved("seen.json").exists()
    connect = "If it is on a drive or a synced folder, connect it"
    try:
        _list(folder)
    except FileNotFoundError:
        pass
    except OSError as e:
        raise _cannot_be_used(vault, "read", e) from e
    else:
        return True
    try:
        _list(vault)
    except FileNotFoundError as e:
        is_new = not (cards.any_known() or has_run)
        away = VaultAwayError(
            f"Your vault is not at {ui.short(vault)}",
            "Your vault is not where config.toml says",
            connect,
            "If you moved it, change `vault`",
            f" If you have none yet, {files.program()} init makes it." if is_new else "",
            f"Your vault is not where config.toml says. {CONNECT}. If you moved it, correct vault there.",
        )
        away.is_new = is_new
        raise away from e
    except OSError as e:
        raise _cannot_be_used(vault, "read", e) from e
    if cards.any_known() or (has_run and not Path(cfg["tracker_dir"]).is_dir()):
        raise VaultAwayError(
            f"The folder of your roles, {ui.short(folder)}, is not there",
            "The folder of your roles is not in your vault",
            "If your vault is on a drive or a synced folder, connect it or let it finish syncing",
            "If you renamed the tracker's folder, change `tracker_folder`",
            f" If you took the folder away yourself, {files.program()} init makes it again.",
            f"The folder of your roles is not in your vault. {CONNECT}. If you renamed it, correct tracker_folder.",
        )
    return False


def _cannot_be_used(vault: Path, how: str, e: OSError | None = None) -> VaultAwayError:
    """The error for a vault that is there and cannot be read or written to."""
    why = f" ({e.strerror})" if e and e.strerror else ""
    check = (
        "Check its drive or its sync tool"
        if e
        else "Check that its drive is not read-only and that the folder is yours"
    )
    away = VaultAwayError(
        f"Your vault at {ui.short(vault)} cannot be {how}{why}",
        f"Your vault cannot be {how}{why}",
        check,
        short=f"Your vault cannot be {how}. {check}.",
    )
    away.there = True
    return away


def board_can_be_written(cfg: Config) -> bool:
    """board_is_there, which also raises VaultAwayError when no note can be written in the vault. It writes no trial file."""
    there = board_is_there(cfg)
    if not _can_write(Path(cfg["roles_dir"])):
        raise _cannot_be_used(Path(cfg["vault"]), "written to")
    return there


def stop_without_vault(cfg: Config, preview: bool = False, so: str = "nothing was done") -> None:
    """Stop a command when the vault is away or cannot be written to: before a download, a call to the AI or a new folder.

    A `preview` writes nothing, so it goes on for a vault that nobody has made yet, or that is read-only. `so` is what
    came of the command, when it did some of its work before this.
    """
    try:
        board_is_there(cfg) if preview else board_can_be_written(cfg)
    except VaultAwayError as e:
        if not (preview and e.is_new):
            raise VaultAwayStop(e, so) from e


def _can_write(folder: Path) -> bool:
    """Whether a note can go in this folder, or in the nearest one above it that is there. It writes nothing to find out."""
    return os.access(next(p for p in (folder, *folder.parents) if Path(p).exists()), os.W_OK | os.X_OK)


def _list(folder: Path) -> None:
    with os.scandir(folder) as found:
        for _ in found:  # a drive can fail after the folder was opened
            pass


def index_notes(cfg: Config, archived: bool = False) -> list[Path]:
    """Every role's Index.md, sorted by folder name; with `archived`, the archived roles' too."""
    notes = sorted(cfg["roles_dir"].glob(f"*/{INDEX}.md"))
    return notes + sorted(archive_dir(cfg).glob(f"*/{INDEX}.md")) if archived else notes


LOOKS = 3  # at a note that is listed and not there, as when a sync tool deletes it and writes it again
LOOK_AGAIN = 0.2  # seconds


def read_notes(
    cfg: Config, archived: bool = False, on_error: Callable[[Path, BaseException], None] | None = None
) -> Iterator[tuple[Path, str]]:
    """Every role's Index.md with its text, each read only when it is reached, in the order of index_notes.

    You or a sync tool can rename a role's folder after the folders are listed and before its note is read. Then they
    are listed again, and the role is read under its new name: one left out would be added to the board a second time.
    A note that cannot be read (OSError, files.NotTextError or files.InCloud) is raised, or with `on_error` passed to
    it and skipped. A vault that goes away meanwhile is always raised (VaultAwayError).
    """
    waiting, done = index_notes(cfg, archived), set[Path]()
    missed: Counter[Path] = Counter()
    while waiting:
        note = waiting.pop(0)
        try:
            text = files.read_note(note)
        except (OSError, files.NotTextError, files.InCloud) as e:
            if isinstance(e, FileNotFoundError) and missed[note] < LOOKS:
                missed[note] += 1
                time.sleep(LOOK_AGAIN)
                board_is_there(cfg)  # a vault that is away lists no role at all
                waiting = [n for n in index_notes(cfg, archived) if n not in done]
                if note not in waiting and missed[note] < LOOKS:
                    waiting.insert(0, note)
                continue
            if on_error is None:
                raise
            done.add(note)
            on_error(note, e)
            continue
        done.add(note)
        yield note, text


@contextmanager
def left_if_gone(cfg: Config) -> Iterator[None]:
    """Leave a role that you rename or delete before its note is changed: the next run finds it under its new name."""
    try:
        yield
    except FileNotFoundError:
        board_is_there(cfg)  # raises when it is the vault that has gone


def restore(cfg: Config, name: str) -> Path:
    """Bring an archived role back to the board, as Shortlisted. `name` is, or uniquely contains, its folder's name."""
    from . import binned, cards  # here: they import this module
    from .draft import set_status
    from .liveness import frontmatter

    hits = [d for d in sorted(archive_dir(cfg).glob("*")) if d.is_dir() and name.lower() in d.name.lower()]
    exact = [d for d in hits if d.name.lower() == name.lower()]
    if not (exact or len(hits) == 1):
        raise ui.no_match(name, hits, archive_dir(cfg), "archived role")
    folder = (exact or hits)[0]
    target = Path(cfg["roles_dir"]) / folder.name
    if target.exists():
        raise SystemExit(
            f"Your tracker's Roles folder already has {folder.name}, so the archived one cannot be restored over it. "
            "Rename or remove one of the two folders, then restore again."
        )
    index = folder / f"{INDEX}.md"
    text = files.note_text(index)
    was = frontmatter(text, "status")
    try:  # out of Archive, nothing else says that you may have applied for it
        binned.mark_restored(cfg, folder)
    except OSError as e:
        raise SystemExit(binned.not_marked(cfg, folder, e, "the role was not restored")) from e
    cards.restored(folder.name, text)
    # The status first: back on the board as Not applying, it would be archived again within seconds.
    if not set_status(index, names.SHORTLISTED, only_from=was):
        raise SystemExit(f"{folder.name} changed while it was being restored. Run the command again.")
    try:
        move(folder, target)
    except BusyError:
        set_status(index, was, only_from=names.SHORTLISTED)  # it stays archived, so it keeps the status it had
        raise SystemExit(
            f"{folder.name} could not be moved back: a file in it is open in another program. "
            f"Close it and run {files.program()} restore again."
        ) from None
    return target


class BusyError(Exception):
    """A role's folder could not be moved, because another program holds a file in it."""


def move(folder: Path, target: Path) -> None:
    """Rename a role's folder to `target`, waiting a moment for a file another program holds (files.replace).

    A folder still held after that raises BusyError naming it. It is moved whole or not at all.
    """
    try:
        files.replace(folder, target)
    except PermissionError as e:
        # On Linux or macOS a held file never refuses a rename, so this is a real permission problem. On Windows a
        # rename onto a folder that exists is refused the same way: that is a name clash, never a busy folder.
        if not files.held_here() or target.exists():
            raise
        raise BusyError(f"{folder.name}: a file in it is open in another program") from e


def archive(cfg: Config, folder: Path) -> Path:
    """Move a role's folder to Archive/, under a name that's free. Returns where it went.

    Raises BusyError, and moves nothing, while another program holds a file in the folder.
    """
    target = archive_dir(cfg) / folder.name
    if target.exists():
        target = target.with_name(f"{folder.name} ({today()})")
    target.parent.mkdir(parents=True, exist_ok=True)
    move(folder, target)
    return target


def flat_notes(cfg: Config) -> list[Path]:
    """Role notes still in the older one-file layout, which the pipeline no longer reads.

    Only notes with company and role properties count, so a folder note or README in Roles/
    doesn't stop every run or get migrated as a role. A card you add never counts (is_role_note). A note only
    in the cloud that the system will not download stops, naming it (files.read_note), so it is never missed.
    """
    if not cfg["roles_dir"].is_dir():
        return []
    return [p for p in sorted(cfg["roles_dir"].glob("*.md")) if is_role_note(files.read_note(p))]


def is_role_note(text: str) -> bool:
    """Whether a note's frontmatter has the company and role properties every role note has.

    A card you add is never one, even when a view of yours gives it company and role keys.
    """
    if not text.startswith("---\n") or is_stub(text):
        return False
    head = text.split("\n---", 1)[0]
    return bool(re.search(r"^company:", head, re.M) and re.search(r"^role:", head, re.M))


# ---------- cards you add: an advert you add from the board (decision 0008) ----------

STUB_STATUSES = (names.TO_ADD, names.ADDING, names.ADD_FAILED, names.ADDED)
# What a stub holds besides its status: the link and the checkbox you fill in, and what the watcher writes.
STUB_PROPERTIES = tuple(f.key for f in (names.ADVERT, names.DRAFT_WHEN_ADDED, names.WHY_FAILED, names.ADDED_LINK))
UNTITLED = re.compile(r"Untitled(?: \d+)?")  # the names Obsidian gives a new note before you type a title


def is_stub(text: str) -> bool:
    """Whether a note is a card you add: one whose status is To add, Adding, Add failed or Added."""
    from .liveness import frontmatter  # here: liveness imports this module

    return text.startswith("---\n") and frontmatter(text, "status") in STUB_STATUSES


def is_slip(text: str) -> bool:
    """Whether a note is a card you add whose status is none of the board's, such as "To ad"."""
    from .liveness import frontmatter  # here: liveness imports this module

    status = frontmatter(text, "status")
    known = names.current(status) in (*names.STATUSES, *STUB_STATUSES)
    return bool(text.startswith("---\n") and status and not known and frontmatter(text, names.ADVERT.key))


def stubs(cfg: Config, cloud: list[Path] | None = None, slips: list[Path] | None = None) -> list[Path]:
    """Every card you add: a note directly in Roles/, beside the role folders, at one of STUB_STATUSES.

    A note only in the cloud is left unread, as reading it may download it, and added to `cloud` when given. A card
    whose status is none of the board's is added to `slips` when given.
    """
    if not cfg["roles_dir"].is_dir():
        return []
    out = []
    for p in sorted(cfg["roles_dir"].glob("*.md")):
        if files.in_cloud(p):
            if cloud is not None:
                cloud.append(p)
            continue
        try:
            text = p.read_text(encoding="utf-8") if p.is_file() else ""
            if is_stub(text):
                out.append(p)
            elif slips is not None and is_slip(text):
                slips.append(p)
        except (OSError, ValueError):  # gone since the folder was listed, or not text: no stub of yours
            continue
    return out


def stub_company(stub: Path) -> str:
    """The company's name from a stub's title, or "" while it is still Obsidian's Untitled."""
    return "" if UNTITLED.fullmatch(stub.stem) else stub.stem


def stub_body(text: str) -> str:
    """Everything after a note's frontmatter, stripped: on a stub, the advert's text when you pasted it."""
    if not text.startswith("---\n"):
        return text.strip()
    rest = text[4:].split("\n---", 1)
    return rest[1].partition("\n")[2].strip() if len(rest) == 2 else ""


def index_link(cfg: Config, index: Path) -> str:
    """A wiki link to a role's Index by its full vault path, in Roles/ or Archive/, labelled with the role's name."""
    where = "Archive" if archive_dir(cfg) in index.parents else "Roles"  # side by side in the tracker folder
    base = str(cfg["roles_folder"]).removesuffix("Roles")
    return f"[[{base}{where}/{index.parent.name}/{INDEX}|{index.parent.name}]]"


def name_of(index: Path) -> str:
    """A role's name: its folder's."""
    return index.parent.name


def link(cfg: Config, name: str, note: str = INDEX, label: str | None = None) -> str:
    """A wiki link to one of a role's notes by its full vault path, so 20 notes called Index can't clash."""
    return f"[[{cfg['roles_folder']}/{name}/{note}|{label or name}]]"


def file_url(p: Path) -> str:
    """A file:// link to a file on this computer, safe as a Markdown link target.

    Path.as_uri, as every file URL here: the same text on Linux and macOS, and file:///C:/...
    on Windows, where quoting the path by hand gave file://C%3A%5C..., which nothing opens.
    """
    return f"<{p.absolute().as_uri()}>"


def ad_text(note: str) -> str:
    """The advert in an Ad note, without its properties."""
    before = _BEFORE_TEXT.match(note)
    return note[before.end() if before else 0 :].strip()


def ad_note_again(note: str, text: str) -> str:
    """An Ad note with the advert as it reads now. Its properties stay, as a feed asks to be named, but for the date."""
    before = _BEFORE_TEXT.match(note)
    head = re.sub(r"(?m)^copied:.*$", f"copied: {today()}", before[0] if before else "")
    return f"{head}{inert(text.strip(), headings=False)}\n"


def shaped(job: Job) -> str:
    """An advert's text with its headings and lists in Markdown (collect.shape), as a person reads it."""
    text = str(job.get("text") or "").strip()
    lines, shape = text.split("\n"), str(job.get("shape") or "")
    if len(shape) != len(lines):
        return text
    before = {"#": "\n## ", "-": "- "}
    return "\n".join(
        f"{before[s]}{line.strip()}" if s in before else line for line, s in zip(lines, shape, strict=True)
    )


def ad_note(job: Job) -> str:
    """Ad.md: where the advert came from as properties, then the advert as the board gave it, headings and lists too.

    An advert found on a job feed and then on the employer's own job board keeps the feed's link
    too (`found_on`): the feeds ask to be named and linked as the source. `source` is where the text was read.
    """
    body = inert(shaped(job).strip(), headings=False)
    body = body or "The job board gave no advert text: open the advert link to read it."
    found_on = [f"found_on: {json.dumps(job['via_url'], ensure_ascii=False)}"] if job.get("via_url") else []
    head = [
        "---",
        f"advert: {json.dumps(job['url'], ensure_ascii=False)}",
        f"source: {json.dumps(job.get('text_from') or job['src'], ensure_ascii=False)}",
        *found_on,
        f"copied: {today()}",
        "---",
        "",
    ]
    return "\n".join([*head, body, ""])


def not_on_the_web(company: str, why: str) -> str:
    """A Company note that says why nothing was looked up, where it said that nothing was yet. Research that is there stays."""
    return _NO_RESEARCH.sub(lambda _: f"Not researched: {why}", company, count=1)


def company_note(found: dict[str, str] | None = None, depth: str = "", researched: str = "", existing: str = "") -> str:
    """Company.md: each section in COMPANY_SECTIONS the research found something for.

    `found` maps a section's heading to its text. `depth` is "light" from the daily run or
    "deep" from the research before an application, which replaces the light one. What `existing`
    holds besides is kept: your own sections, properties and text above the first section, a section
    the research has nothing for, and, under EARLIER, the text it replaces.
    """
    found = found or {}
    above, old = sections(existing)
    when = (researched or today()) if found else ""
    top = "\n".join(["---", f"researched: {when}".rstrip(), "---", ""])
    if found:
        top += f"\n{RESEARCHED[depth]}\n"
    else:
        top += f"\nNot researched yet. Moving the role to {names.TO_DRAFT} researches the company first.\n"
    if above.strip():
        top = _researched_top(above, when, depth) or f"{top}\n{above.strip()}\n"
    new = {
        h: text
        for h, text in replaced(old, found).items()
        if h not in COMPANY_SECTIONS or not (nothing(text) or text == NOT_RESEARCHED)
    }
    return with_sections(top, in_order({h: new[h] for h in COMPANY_SECTIONS if h in new}, new))


def _researched_top(above: str, when: str, depth: str) -> str:
    """What stands above a Company note's sections, with its date and first sentence set, or "" if it has no properties."""
    m = re.match(r"---\n(.*?\n)---[ \t]*(?:\n|\Z)", above, re.S)
    if not m:
        return ""
    head, line = DEPTH.sub("", m[1]), f"researched: {when}".rstrip()  # an older note's depth would be out of date
    head = re.sub(r"(?m)^researched:.*$", line, head) if re.search(r"(?m)^researched:", head) else f"{head}{line}\n"
    said = RESEARCHED.get(depth, "")
    return f"---\n{head}---\n" + (_OPENING.sub(said, above[m.end() :], count=1) if said else above[m.end() :])


def opened(above: str, said: str) -> str:
    """What stands above a Company note's sections, with `said` in place of the sentence that says how it was researched."""
    return _OPENING.sub(lambda _: said, above, count=1)


def light_sections(research: dict[str, Any]) -> dict[str, str]:
    """The light research (research.LIGHT_SCHEMA) as Company.md's sections."""
    out = {}
    for heading, field in COMPANY_SECTIONS.items():
        value = research.get(field)
        if isinstance(value, list):
            value = "\n".join(f"- {v}" for v in value[:12])
        if value:
            out[heading] = inert(str(value))  # Claude's words, steered by the pages it read
    return out


def documents_folder(cfg: Config, name: str) -> Path:
    """Where this role's tailored documents are saved: its own folder, or one of the same name in documents_dir."""
    return Path(cfg["apps_dir"] if cfg.get("apps_dir") else cfg["roles_dir"]) / name


# How much of the company's name goes into a document's name. Cut there, before the name is built, so the
# letter's closing ")" always stays and the checks still find it. With your name it keeps a document's name
# well inside the 255 bytes Linux allows for one name, for any Latin-script name.
COMPANY_IN_NAME = 100


def draft_names(applicant: str, company: str) -> tuple[str, str]:
    """The file names a draft gives the pages of its CV and its cover letter.

    Both are built from your name and the company's, so each is made safe: a "/" in a company would otherwise make
    a folder, and a ":" is refused on Windows.
    """
    employer = company[:COMPANY_IN_NAME]
    cv = files.safe_name(f"{applicant} - {employer}", 250, suffix=".html")
    return cv, files.safe_name(f"{applicant} - Cover letter ({employer})", 250, suffix=".html")


def drafted_names(applicant: str, company: str) -> set[str]:
    """Every file name a draft may have given those two pages, with the ones from before names were made safe."""
    return {
        *draft_names(applicant, company),
        f"{applicant} - {company}.html",
        f"{applicant} - Cover letter ({company}).html",
    }


def document_files(cfg: Config, name: str) -> list[Path]:
    """The role's documents: every file in its documents folder that isn't one of its notes or hidden."""
    folder = documents_folder(cfg, name)
    if not folder.is_dir():
        return []
    notes = {f"{n}.md" for n in NOTES}
    return sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".") and p.name not in notes)


def documents_section(cfg: Config, name: str, existing: str = "") -> str:
    """Application.md's Documents section: a link to each file, then any line of `existing` that is yours.

    "" when there is neither, except in a note that says there are none, as each did before decision 0039.
    """
    says_none = any(_NO_DOCUMENTS.match(x) for x in existing.splitlines())
    return "\n\n".join(filter(None, (_document_links(cfg, name, says_none), your_documents(existing, name))))


def your_documents(existing: str, name: str) -> str:
    """The lines under Documents that are yours, in a role from before decision 0067."""
    lines = [_NO_DOCUMENTS.sub("", x) for x in existing.splitlines() if not _is_document_link(x, name)]
    return "\n".join(lines).strip()


def _is_document_link(line: str, name: str) -> bool:
    """Whether a line is a link we wrote to one of this role's documents, wherever its folder was then.

    Such a link is labelled with the file's name, and ends in the role's folder and that name. What comes
    before is not compared, or old links would stay as yours once `documents_dir` or `documents_url` changed.
    A link to one of the role's own notes is yours: those are never listed as documents.
    """
    if not (m := _DOCUMENT_LINK.fullmatch(line)):
        return False
    target, label = unquote(m["url"]) if m["url"] else m["path"], m["file"] or m["note"]
    return label.removesuffix(".md") not in NOTES and target.endswith(f"/{name}/{label}")


def _document_links(cfg: Config, name: str, says_none: bool) -> str:
    """A link to each of the role's files, as a vault link or a file:// link outside it, or with `says_none` that line."""
    files = document_files(cfg, name)
    if not files:
        return f"None yet. Moving the role to {names.TO_DRAFT} drafts the CV and cover letter." if says_none else ""
    if cfg.get("apps_dir") and cfg.get("documents_url"):
        # Served over the web from another machine: a link any of your devices can open.
        base = str(cfg["documents_url"]).rstrip("/")
        return "\n".join(f"- [{p.name}](<{base}/{quote(name)}/{quote(p.name)}>)" for p in files)
    if cfg.get("apps_dir"):
        return "\n".join(f"- [{p.name}]({file_url(p)})" for p in files)
    return "\n".join(f"- [[{cfg['roles_folder']}/{name}/{p.name}|{p.name}]]" for p in files)


def application_note(cfg: Config, name: str, prepared: dict[str, str] | None = None, existing: str = "") -> str:
    """Application.md: the prepared sections, then Documents and Log, each once it has content.

    `prepared` replaces the sections it names, and what it replaces is kept under EARLIER. Everything
    else in `existing` is kept, so a refresh of the document list doesn't lose the preparation or the
    log. That includes your own sections, below Log, and what stands above the first section: an
    older note keeps its title, and an update rewrites none. The placeholders of an older note stay
    too, until something is prepared: taking them out alone would be a write for nothing.
    """
    top, old = sections(existing)
    new = replaced(old, prepared or {})
    if prepared:
        new = {h: text for h, text in new.items() if h not in PREPARED or text != NOT_PREPARED}
    new[DOCUMENTS] = documents_section(cfg, name, new.get(DOCUMENTS, ""))
    return _application(top if top.strip() else NOTHING_HERE, new)


def without_nothing_here(top: str) -> str:
    """What stands above an Application note's sections, without the sentence of one that has none."""
    return _NOTHING_HERE.sub("", top)


def _application(top: str, body: dict[str, str]) -> str:
    """An Application note with its sections in order, without the empty ones, or NOTHING_HERE once it has any."""
    ours = (*PREPARED, DOCUMENTS, LOG)
    full = {h: text for h, text in body.items() if text.strip() or h not in ours}
    if full:
        top = without_nothing_here(top)
    return with_sections(top, in_order({h: full[h] for h in ours if h in full}, full))


def log_line(text: str, line: str) -> str:
    """An Application note with one dated line added to the end of its Log, below anything you typed there."""
    top, body = sections(text)
    entries = body.get(LOG, "").removeprefix(NOTHING_LOGGED).strip()
    return _application(top, body | {LOG: f"{entries}\n- {today()}: {inline(line)}".strip()})
