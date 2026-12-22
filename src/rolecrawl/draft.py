#!/usr/bin/env python3
"""Draft a role's CV and cover letter, check them, and say whether they're ready.

Usage:
  ./rolecrawl draft "<Company or part of the role folder name>"

Moving a card to To draft on the board does the same thing (see watch.py). One role at a
time, start to finish:

1. Research the role in depth if that hasn't been done: its Application note must say what
   the employer wants most, with your evidence for each item.
2. Draft the cover letter from the whole advert, that list, the company's profile, your
   evidence and your own words, following prompts/draft-letter.md and your writing guides.
3. Tailor your master CV to the role, following prompts/draft-cv.md.
4. Save both as HTML in the role's documents folder and print them to PDF.
5. Check them: the checks `./rolecrawl check` runs, then a separate reading of whether the
   letter answers the top three things the employer wants, and whether it repeats another
   of your letters.
6. If a check fails, draft again with the failures listed, up to twice.

Every draft starts from scratch: an earlier draft for the role is moved aside, never read.
The reasons for wanting the job that a letter relies on are inferred, so they're listed at
the top of the Application note's "Reasons to want this job" for you to check.
"""

from __future__ import annotations

import html
import logging
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from . import files, llm, names, render, research, roles, safe_html, ui
from .common import Config, config, note_lock
from .liveness import frontmatter, set_field
from .publish import Role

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
    },
    "required": ["items", "specific", "why_generic"],
}
LETTER_STYLE = safe_html.LETTER_STYLE
PLAIN_HEAD = (
    '<!doctype html>\n<html lang="{lang}">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n<style>\n'
    "@page {{ size: A4; margin: 18mm; }}\nbody {{ font-family: Arial, sans-serif; font-size: 10.5pt; line-height: 1.5; }}\n"
    "h1 {{ font-size: 20pt; margin: 0 0 12pt; }}\n</style>\n</head>\n<body>\n<h1>{name}</h1>\n"
)
USED = "**Used in the letter, inferred for you to check:**"
# A value kept out of the HTML, such as [password]: one lower-case word in square brackets, filled from secrets_file.
PLACEHOLDER = re.compile(r"\[([a-z][a-z0-9_]*)\]")
NEXT_STEP = f"Edit the HTML and save it to have it checked again, or move the card to {names.TO_DRAFT} for a new draft."


class DraftError(RuntimeError):
    """A draft that can't be started or finished; the message is what to fix."""


@dataclass
class Outcome:
    """How a draft ended: the files written, what failed and what to reread."""

    files: list[Path] = field(default_factory=list)
    bad: list[str] = field(default_factory=list)
    warn: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    # Why no draft can be written right now (not signed in, a usage limit, the budget): the card waits in To draft.
    paused: str = ""
    paused_for_day: bool = False  # paused for the day's limit of calls: the watcher waits until midnight
    # The role was moved or archived while it was drafted: nothing was saved, and there's nothing for you to fix.
    moved: str = ""

    @property
    def ok(self) -> bool:
        return not self.bad and not self.moved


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
        parts.append(f'<guide file="{path.name}">\n{path.read_text(encoding="utf-8").strip()}\n</guide>')
    return "\n\n".join(parts)


def top_wants(application: str, most: int = 3) -> list[str]:
    """The first few things under "What they want most", each in the advert's words: the table's second column."""
    table = roles.sections(application)[1].get(roles.WANT, "")
    rows = [
        [c.strip() for c in line.strip().strip("|").split("|")] for line in table.splitlines() if line.startswith("|")
    ]
    wants = [r[1] for r in rows if len(r) >= 3 and not set(r[1]) <= set("-: ") and r[0].strip("# ").isdigit()]
    return wants[:most]


def master_parts(cfg: Config) -> tuple[str, str]:
    """The master CV split at its first section: (everything up to it, with the name and contact details; the rest)."""
    path = cfg.get("master_cv_path")
    if not path or not Path(path).is_file():
        raise DraftError("A CV is tailored from your master CV: set master_cv in config.toml to its HTML file.")
    text = Path(path).read_text(encoding="utf-8")
    m = re.search(r"(?i)<h2\b", text)
    if not m:
        raise DraftError(f"{path} has no <h2> section headings, so there's nowhere to split the header from the CV.")
    if "[Your name]" in text:
        raise DraftError(f"{path} is still the template: fill in your master CV before drafting an application.")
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


def brief(cfg: Config, folder: Path) -> tuple[str, str]:
    """What a draft is written from: (what stays the same for every role, what is about this one)."""

    def note(name: str) -> str:
        path = folder / f"{name}.md"
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    company = roles.sections(note(roles.COMPANY))[1]
    application = roles.sections(note(roles.APPLICATION))[1]
    head, body = master_parts(cfg)
    same = "\n\n".join(
        part
        for part in (
            f"<about_them>\n{research.about_you(cfg)}\n</about_them>",
            f"<evidence>\n{Path(cfg['evidence_file']).read_text(encoding='utf-8')}\n</evidence>",
            f"<master_cv>\n{head}{body}\n</master_cv>",
            guides(cfg),
        )
        if part
    )
    prepared = "\n\n".join(f"## {h}\n\n{application[h]}" for h in roles.PREPARED if application.get(h))
    index = note(roles.INDEX)
    mine = my_notes(index)
    role = Role(folder / f"{roles.INDEX}.md", False, index)
    employer, title = role.value("company"), role.value("role")
    # On lines of their own, and out of an older Ad note's title, so every draft is told them once.
    told = [f"{label}: {value}\n" for label, value in (("Company", employer), ("Job title", title)) if value]
    advert = "".join([*told, "\n"] if told else []) + roles.without_title(
        note(roles.AD), roles.title_line(employer, title)
    )
    profile = "\n\n".join(
        f"## {h}\n\n{company[h]}" for h in ("Mission", "Values", "Culture", "Recent news") if company.get(h)
    )
    # The advert is a stranger's words, and pasted text can reach the Ad note: kept in a block it cannot close.
    # The research is Claude's words from web pages it read, so its two blocks are built the same way.
    this = (
        f"{outside('advert', advert[:20000])}\n\n{files.DATA.format('advert')}\n\n"
        f"{outside('application_notes', prepared)}\n\n{outside('company', profile)}"
    )
    if mine:
        this += f"\n\n<my_notes>\n{mine}\n</my_notes>"
    return same, this


# The blocks the drafting and checking prompts are made of. None may open or close inside text you did not write,
# in any spelling Claude could take for it, with a full-width less-than sign (U+FF1C) too.
BLOCKS = re.compile(
    r"[<\uff1c](\s*/?\s*(?:about_them|evidence|master_cv|guide|advert|application_notes|company|my[\s_-]?notes"
    r"|other_openings|wants|letter)\b)",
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


def letter_html(cfg: Config, company: str, letter: dict[str, Any]) -> str:
    """The cover letter's page: your master CV's header and styles, then the letter."""
    name = cfg["applicant_name"]
    title = f"{name}, Cover letter ({company})"
    try:
        head, _ = master_parts(cfg)
        head = re.sub(r"(?is)<title>.*?</title>", f"<title>{html.escape(title)}</title>", head, count=1)
        head = head.replace("</style>", f"\n{LETTER_STYLE}\n</style>", 1) if ".letter" not in head else head
    except DraftError:
        head = PLAIN_HEAD.format(lang=cfg.get("locale", "en-GB"), title=html.escape(title), name=html.escape(name))
    first = cfg.get("first_name") or name.split()[0]
    lines = [f"<p>{linked(letter['greeting'].strip())}</p>"]
    lines += [f"<p>{linked(p.strip())}</p>" for p in letter["paragraphs"] if p.strip()]
    lines.append(f'<p class="sig">{linked(letter["sign_off"].strip())}<br>{html.escape(first)}</p>')
    return head + '<div class="letter">\n' + "\n".join(lines) + "\n</div>\n</body>\n</html>\n"


def cv_html(cfg: Config, company: str, body: str) -> str:
    """The tailored CV's page: your master CV's header and styles, then the tailored sections."""
    body = body.replace("\x00", "")  # a browser and the cleaner drop it, so it could split a name looked for here
    if re.search(r"(?i)<\s*(script|style|html|head|body|iframe|link)\b", body):
        raise DraftError("the tailored CV came back with page elements it was told to leave out")
    head, _ = master_parts(cfg)
    title = f"{cfg['applicant_name']}, CV ({company})"
    head = re.sub(r"(?is)<title>.*?</title>", f"<title>{html.escape(title)}</title>", head, count=1)
    # Cleaned as it's saved, not only as it's printed: you open this file, and a server may show it.
    return head + safe_html.cleaned(body.strip(), render.master_html(cfg)) + "\n</body>\n</html>\n"


# ---------- the checks only a drafted letter needs ----------


def read_coverage(cfg: Config, wants: list[str], paragraphs: list[str]) -> tuple[dict[str, str | None], dict[str, Any]]:
    """One reading: each want's answer (None when the reading left it out), and the whole answer."""
    listed = "\n".join(f"{i}. {w}" for i, w in enumerate(wants, 1))
    # The wants come from research and the letter from Claude: neither may end its block and answer for the reading.
    prompt = f"{outside('wants', listed)}\n\n{outside('letter', chr(10).join(paragraphs))}\n\nReturn the JSON."
    found = llm.verdict(files.prompt("draft-check"), prompt, COVERAGE_SCHEMA, model=cfg["review_model"])
    items = found.get("items") or []
    # Read by position, as the wants were numbered.
    return {w: items[i].get("answered") if i < len(items) else None for i, w in enumerate(wants)}, found


def coverage(cfg: Config, wants: list[str], paragraphs: list[str]) -> list[str]:
    """What a separate reading finds the letter doesn't answer, as failures. Empty when it answers them all.

    A want the reading leaves out is asked about once more on its own. One still left out
    fails the draft as the check's gap, not the letter's: it starts "Coverage check", so it
    isn't sent back to the writer as something to fix.
    """
    if not wants:
        return []
    answers, found = read_coverage(cfg, wants, paragraphs)
    if missing := [w for w, a in answers.items() if a is None]:
        answers |= read_coverage(cfg, missing, paragraphs)[0]
    bad = []
    for want, answered in answers.items():
        if answered is None:
            bad.append(f'Coverage check: the check never said whether it answers something they want most: "{want}"')
        elif answered == "No":
            bad.append(f'Cover letter: leaves something they want most unanswered: "{want}"')
    if found.get("specific") is False:
        bad.append(f"Cover letter: the reason for applying would fit another company: {found.get('why_generic', '')}")
    return bad


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) >= 8 and "http" not in s]


def repeats(paragraphs: list[str], openings: list[str]) -> list[str]:
    """Failures for an opening that another of your letters already uses, sentence for sentence."""
    if not paragraphs:
        return []
    used = {re.sub(r"\W+", " ", s).lower().strip() for o in openings for s in sentences(o)}
    mine = [s for s in sentences(paragraphs[0]) if re.sub(r"\W+", " ", s).lower().strip() in used]
    return [f'Cover letter: opens with a sentence another of your letters uses: "{s[:90]}"' for s in mine]


def unfilled(cfg: Config, pages: list[Path]) -> list[str]:
    """Failures for placeholders in the drafts that secrets_file has no value for, so they'd print as written."""
    known = render.secrets(cfg)
    bad = []
    for page in pages:
        label = "Cover letter" if "Cover letter" in page.name else "CV"
        names = set(re.findall(r'<span class="todo">\[([^\]]+)\]</span>', page.read_text(encoding="utf-8"))) - set(
            known
        )
        bad += [
            f'{label}: [{n}] is still empty. Add {n} = "..." to the file secrets_file names in config.toml.'
            for n in sorted(names)
        ]
    return bad


def said(e: BaseException) -> str:
    """What went wrong, in words for a note or an alert: our own messages as written, anything else named plainly."""
    if isinstance(e, (DraftError, render.RenderError, llm.ClaudeError, SystemExit)):
        return str(e)
    if isinstance(e, FileNotFoundError) and e.filename:
        return f"{e.filename} is missing or not installed, and a draft needs it."
    logger.exception("the draft stopped unexpectedly")
    return "something unexpected went wrong. The log has the details, so this can be reported as a bug."


def preflight(cfg: Config) -> None:
    """Stop before any work or any file is moved if a draft couldn't finish: a setting or a tool is missing."""
    master_parts(cfg)
    guides(cfg)
    if not Path(cfg["evidence_file"]).is_file():
        raise DraftError(f"evidence_file in config.toml names {cfg['evidence_file']}, and there's no file there.")
    try:
        render.browser()
    except render.RenderError as e:
        raise DraftError(str(e)) from e


# ---------- one draft, start to finish ----------


# How much of the company's name goes into a document's name. Cut there, before the name is built, so the
# letter's closing ")" always stays and the checks still find it. With your name it keeps a document's name
# well inside the 255 bytes Linux allows for one name, for any Latin-script name.
COMPANY_IN_NAME = 100


def set_aside(folder: Path, name: str) -> None:
    """Move an earlier draft's files out of the way, into a dated hidden folder, so nothing is written over."""
    old = [p for p in files.named(folder, name, " - *") if p.suffix in (".html", ".pdf")]
    if old:
        aside = folder / ".earlier-drafts" / datetime.now().strftime("%Y-%m-%d-%H%M%S")
        aside.mkdir(parents=True)
        for p in old:
            try:
                files.replace(p, aside / p.name)  # in the same folder, so a rename: it waits if a viewer has it open
            except PermissionError as e:
                if not files.held_here():
                    raise
                raise DraftError(
                    f"{p.name} is open in another program, so the earlier draft could not be set aside. "
                    "Close it and draft the role again."
                ) from e


def content_failures(bad: list[str]) -> list[str]:
    """The failures a new draft could fix: not a PDF whose pages cannot be counted, which is about the file."""
    from .check_docs import UNCOUNTED  # here, as draft does, so importing draft stays light

    return [b for b in bad if not b.endswith(UNCOUNTED)]


def draft(cfg: Config, folder: Path) -> Outcome:
    """Draft, render and check the CV and cover letter for the role in `folder`."""
    from . import check_docs  # here: only drafting's own checks need it

    check_docs.load_settings()  # a mistake in config.toml stops it here, before anything is drafted

    preflight(cfg)
    index = (folder / f"{roles.INDEX}.md").read_text(encoding="utf-8")
    company = frontmatter(index, "company") or folder.name
    name = cfg["applicant_name"]
    docs = roles.documents_folder(cfg, folder.name)
    # Both names are built from your name and the company's, so each is made safe: a "/" in a company
    # would otherwise make a folder, and a ":" is refused on Windows.
    employer = company[:COMPANY_IN_NAME]
    letter_path = docs / files.safe_name(f"{name} - Cover letter ({employer})", 250, suffix=".html")
    cv_path = docs / files.safe_name(f"{name} - {employer}", 250, suffix=".html")
    # Windows with long paths off: stop before any research or drafting. An earlier draft set aside goes deeper.
    aside = docs / ".earlier-drafts" / "0000-00-00-000000"
    paths = [letter_path, cv_path, aside / letter_path.name, aside / cv_path.name]
    files.stop_if_too_long(paths, "documents_dir" if cfg.get("apps_dir") else "the vault")
    application_path = folder / f"{roles.APPLICATION}.md"
    wants = top_wants(application_path.read_text(encoding="utf-8")) if application_path.is_file() else []
    if not wants:  # not researched in depth yet, or researched before the ranked list existed
        research.deep(folder.name)
        wants = top_wants(application_path.read_text(encoding="utf-8"))
    if not wants:
        raise DraftError('the research has no "What they want most" table, so there is nothing to aim the letter at')
    if not (folder / f"{roles.INDEX}.md").exists():  # moved during the research: never make its folder again
        raise SystemExit(f"{folder.name} was moved or archived while it was being researched.")
    docs.mkdir(parents=True, exist_ok=True)
    set_aside(docs, name)
    same, this = brief(cfg, folder)
    model = str(cfg.get("draft_model") or cfg["review_model"])
    who = {"name": cfg["first_name"], "candidate": cfg["candidate"]}
    letter_rules = files.prompt("draft-letter", words=str(WORDS_A_PAGE * cfg["letter_pages"]), **who)
    cv_rules = files.prompt("draft-cv", pages=str(cfg["cv_pages"]), **who)
    openings = other_openings(cfg, folder)
    avoid = "\n".join(f"- {o[:300]}" for o in openings[-12:]) or "None yet."
    out = Outcome()
    for _ in range(ATTEMPTS):
        failed_letter = [b for b in content_failures(out.bad) if b.startswith("Cover letter")]
        failed_cv = [b for b in content_failures(out.bad) if b.startswith("CV")]
        if not letter_path.exists() or failed_letter:
            fix = (
                "\n\nThe last draft failed these checks:\n" + "\n".join(f"- {unblocked(b)}" for b in failed_letter)
                if failed_letter
                else ""
            )
            letter = llm.verdict(
                letter_rules,
                f"{this}\n\n{outside('other_openings', avoid)}{fix}\n\nWrite the letter and return the JSON.",
                LETTER_SCHEMA,
                model=model,
                context=same,
                effort=cfg.get("draft_effort"),
                timeout=600,
            )
            files.write_text(letter_path, letter_html(cfg, company, letter))
            out.reasons = [str(r) for r in letter.get("reasons_used") or []]
        if not cv_path.exists() or failed_cv:
            fix = (
                "\n\nThe last draft failed these checks:\n" + "\n".join(f"- {unblocked(b)}" for b in failed_cv)
                if failed_cv
                else ""
            )
            cv = llm.verdict(
                cv_rules,
                f"{this}{fix}\n\nTailor the CV and return the JSON.",
                CV_SCHEMA,
                model=model,
                context=same,
                effort=cfg.get("draft_effort"),
                max_tokens=24000,
                timeout=600,
            )
            files.write_text(cv_path, cv_html(cfg, company, str(cv["body_html"])))
        for page in (cv_path, letter_path):
            render.to_pdf(page, cfg)
        out.bad, out.warn = check_docs.check(docs)
        out.bad += unfilled(cfg, [cv_path, letter_path])
        paragraphs = letter_paragraphs(letter_path.read_text(encoding="utf-8"))
        out.bad += repeats(paragraphs, openings)
        out.bad += coverage(cfg, wants, paragraphs)
        if not any(b.startswith(("Cover letter", "CV")) for b in content_failures(out.bad)):
            break  # it passed, or only the coverage check or the page count fell short: a new draft would fix nothing
    out.files = [p for p in files.named(docs, name, " - *") if p.suffix in (".html", ".pdf")]
    return out


def record(cfg: Config, folder: Path, out: Outcome) -> None:
    """Write a draft's result into the role's Application note: reasons to check, documents and a log line."""
    path = folder / f"{roles.APPLICATION}.md"
    with note_lock():  # from reading the note to writing it, so no other line in its Log is lost
        text = roles.application_note(
            cfg, folder.name, existing=path.read_text(encoding="utf-8") if path.is_file() else ""
        )
        top, body = roles.sections(text)
        if out.reasons:
            kept = body.get(roles.REASONS, "").split(USED)[0].strip()
            used = "\n".join(
                [
                    USED,
                    "",
                    *[f"- {roles.inline(r)}" for r in out.reasons],
                    "",
                    "Keep only the ones true for you, then edit the letter.",
                ]
            )
            reasons = f"{kept}\n\n{used}" if kept and kept != roles.NOT_PREPARED else used
            body = roles.in_order(body, roles.replaced(body, {roles.REASONS: reasons})) | {roles.REASONS: reasons}
        text = roles.with_sections(top, body)
        if out.ok:
            line = "drafted the CV and cover letter; every check passed" + (
                f", with {len(out.warn)} to reread: " + "; ".join(out.warn) if out.warn else "."
            )
        else:
            line = "the drafts were written but failed these checks: " + "; ".join(out.bad) + f" {NEXT_STEP}"
        research.write_if_changed(path, roles.log_line(text, line))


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
        out.bad += unfilled(cfg, pages)
    except (Exception, SystemExit) as e:  # noqa: BLE001 - written where you'll see it, never lost in a log
        out.bad = [said(e)]
    path = folder / f"{roles.APPLICATION}.md"
    with note_lock():  # from reading the note to writing it, so no other line in its Log is lost
        text = roles.application_note(
            cfg, folder.name, existing=path.read_text(encoding="utf-8") if path.is_file() else ""
        )
        line = "your edit was printed to PDF again; " + (
            "every check passed" + (f", with {len(out.warn)} to reread: " + "; ".join(out.warn) if out.warn else ".")
            if out.ok
            else "it fails these checks: " + "; ".join(out.bad) + " Fix them in the HTML and save it again."
        )
        research.write_if_changed(path, roles.log_line(text, line))
    index = folder / f"{roles.INDEX}.md"
    if out.ok:
        set_status(index, names.READY_TO_APPLY, only_from=names.DRAFT_FAILED)
    else:  # a card in Ready to apply must mean the documents are ready
        set_status(index, names.DRAFT_FAILED, only_from=names.READY_TO_APPLY)
    return out


class UnsafeTextError(ValueError):
    """Text that would break a note's properties, refused before anything is written."""


def set_status(index: Path, new: str, only_from: str, fields: Mapping[str, str | bool] | None = None) -> bool:
    """Set a role's status only if it still has the status `only_from`, reading the note again first.

    You may have moved the card since the work started, so your move wins. Every status change
    goes through here: a test checks that nothing else writes `status`. `fields` are properties
    set in the same write, so a status and what goes with it are one sync revision. Their text
    must be fixed words with no quotation mark, backslash or line break, as set_field writes it
    inside quotes as it is.
    """
    for name, value in (fields or {}).items():
        if isinstance(value, str) and any(c in value for c in '"\\\n'):
            raise UnsafeTextError(
                f"{name} would break the note's properties: it holds a quotation mark or a line break"
            )
    with note_lock():  # from reading the note to writing it, so no other change rolecrawl makes to it is lost
        before, text = index.read_bytes(), index.read_text(encoding="utf-8")
        if frontmatter(text, "status") != only_from:
            return False
        out = set_field(text, "status", new)
        for name, value in (fields or {}).items():
            out = set_field(out, name, value)
        try:
            files.write_text(index, out)
        except FileNotFoundError:  # its folder moved at that moment, so nothing was written
            raise
        except OSError:  # writing empties the note first, so on a full disk its text could be gone
            if not files.put_back(index, before):
                logging.getLogger(__name__).error("%s may be cut short: the disk refused its text back", index)
            raise
    return True


def log(cfg: Config, folder: Path, line: str) -> None:
    """Add one line to the Log of the role's Application note."""
    path = folder / f"{roles.APPLICATION}.md"
    with note_lock():  # from reading the note to writing it, so no other line in its Log is lost
        text = roles.application_note(
            cfg, folder.name, existing=path.read_text(encoding="utf-8") if path.is_file() else ""
        )
        research.write_if_changed(path, roles.log_line(text, line))


def generate(cfg: Config, folder: Path) -> Outcome:
    """Draft a role's documents and move its card: to Ready to apply, or to Draft failed with the reason logged.

    When no draft can be written right now (Claude isn't signed in, a usage limit, the budget),
    the card goes back to To draft and the outcome says why, so it's drafted later, not failed.
    """
    index = folder / f"{roles.INDEX}.md"
    log(cfg, folder, f"drafting started at {datetime.now():%H:%M}. It usually takes 5 to 15 minutes.")
    # Moved or archived meanwhile: no note is left to write to, and none is made again.
    moved = Outcome(
        moved=f"{folder.name} was moved or archived while it was drafted, so its notes were left as they are."
    )
    try:
        out = draft(cfg, folder)
    except llm.UnavailableError as e:
        if not index.exists():
            return moved
        log(
            cfg,
            folder,
            f"drafting is waiting: {e} The card is back in {names.TO_DRAFT} and will be drafted once that's fixed.",
        )
        set_status(index, names.TO_DRAFT, only_from=names.DRAFTING)
        return Outcome(paused=str(e), paused_for_day=isinstance(e, llm.CallLimitError))
    except (Exception, SystemExit) as e:  # noqa: BLE001 - whatever stopped it is written where you'll see it
        if not index.exists():
            return moved
        out = Outcome(bad=[said(e)])
        log(
            cfg,
            folder,
            f"the draft stopped: {said(e)} Move the card to {names.TO_DRAFT} to try again once that's fixed.",
        )
    else:
        if not index.exists():
            return moved
        record(cfg, folder, out)
    set_status(index, names.READY_TO_APPLY if out.ok else names.DRAFT_FAILED, only_from=names.DRAFTING)
    return out


def main() -> None:
    ap = ui.parser(__doc__.split("\n\n")[0], [f'{files.program()} draft "Acme"'])
    ap.add_argument("role", help="a company's name, or any unique part of the role's folder name")
    args = ap.parse_args()
    cfg = config()
    folder = research.find_role(cfg, args.role)
    index = folder / f"{roles.INDEX}.md"
    ui.say(f"Drafting {folder.name}. This takes a few minutes.")
    if not set_status(index, names.DRAFTING, only_from=frontmatter(index.read_text(encoding="utf-8"), "status")):
        sys.exit(f"{folder.name} changed while the draft was starting. Run the command again.")
    out = generate(cfg, folder)
    if out.paused:
        sys.exit(f"No draft was written: {out.paused}")
    if out.moved:
        sys.exit(out.moved)
    with ui.result():  # the report below is what was asked for: stdout
        ui.heading(folder.name)
        for b in out.bad:
            ui.fail(b)
        for w in out.warn:
            ui.warn(w)
        for f in out.files:
            ui.item(ui.short(f))
        if not out.ok:
            sys.exit(
                f"The drafts need fixing before they're sent: the role is in {names.DRAFT_FAILED}, and its Application note says why."
            )
        ui.ok(
            names.READY_TO_APPLY, 'check the reasons at the top of the Application note\'s "Reasons to want this job"'
        )


if __name__ == "__main__":
    main()
