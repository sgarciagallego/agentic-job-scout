#!/usr/bin/env python3
"""Stage 7, check: test an application's PDFs before you send them.

  ./rolecrawl check "Acme" [more...]
  ./rolecrawl check --claims "Acme"    the claim check alone (verify_claims.py)

Each argument is a role's folder in documents_dir, or any part of its name that matches
only one folder. Checks:
- the CV and cover letter have at most the pages config.toml allows (cv_pages, letter_pages), and a
  last page that is nearly empty is a warning;
- no [name] placeholder is left without a value in secrets_file;
- none of the `doc_bans` in config.toml (for example a tool you only tested, kept off the CV);
- the cover letter asks nothing about location or logistics, and the CV states your right
  to work if right_to_work in config.toml does (a warning);
- the cover letter passes the technical-storyteller prose check, in the spelling `locale` names;
- every number and tool in both documents is backed by your evidence_file, a letter never
  opens with only the length of one job or says what you lack (a warning), and none of the
  claim rules in config.toml is broken (verify_claims.py).
Exits non-zero if anything fails.
"""

from __future__ import annotations

import html
import re
import subprocess
import sys
import threading
from collections.abc import Iterable, Sequence
from contextlib import suppress
from pathlib import Path
from typing import Any, Literal

from . import ai_program, binned, check_look, files, layout, names, render, roles, scratch, theme, ui
from .common import Config, config
from .liveness import frontmatter
from .names import plain
from .settings import rule_regex
from .verify_claims import check_folder, check_roles
from .verify_claims import load_settings as load_claim_settings

# Read from the settings when first needed, not on import, so --help works whatever config.toml holds.
_cfg: dict[str, Any]
# Tailored documents live in documents_dir when it's set, and in each role's own folder when it isn't.
APPS: Path | None
NAME: str
# Where Claude Code keeps its plugins, by marketplace, plugin and version.
PLUGINS = Path.home() / ".claude/plugins/cache"
SCRIPT = "technical-storyteller/*/skills/technical-storyteller-write/scripts/prose-check.mjs"


def installed_prose_checks(plugins: Path = PLUGINS) -> list[str]:
    """Every copy of the prose check Claude Code has installed, from any marketplace, oldest version first."""

    def version(p: Path) -> tuple[list[int], str]:
        return [int(n) for n in re.findall(r"\d+", p.parents[3].name)], str(p)

    return [str(p) for p in sorted(plugins.glob(f"*/{SCRIPT}"), key=version)]


# The prose check is a Node script from the technical-storyteller plugin: the one prose_check names,
# or else the newest copy Claude Code has installed.
PROSE: list[str]
SETTINGS_NAMES = ("_cfg", "APPS", "NAME", "PROSE")


_LOADING, _LOADED = threading.Lock(), threading.Event()


def load_settings() -> None:
    """Read the settings this module and verify_claims need, once, before the first use of any of them.

    Drafting calls this before it starts, so a mistake in config.toml stops it before Claude is asked.
    """
    global _cfg, APPS, NAME, PROSE  # noqa: PLW0603 - set once, here, instead of when the module is imported
    load_claim_settings()
    with _LOADING:  # drafts are checked in the watcher's threads: one reads the settings, the others wait
        if _LOADED.is_set():
            return
        _cfg = config()
        APPS = _cfg["apps_dir"] or _cfg["roles_dir"]
        NAME = _cfg["applicant_name"]
        PROSE = [str(_cfg["prose_check"])] if _cfg.get("prose_check") else installed_prose_checks(PLUGINS)
        _LOADED.set()


_load = load_settings


def forget_settings() -> None:
    """Read these settings again at their next use. The watcher asks for it once your settings have changed."""
    with _LOADING:
        _LOADED.clear()
        for name in SETTINGS_NAMES:
            globals().pop(name, None)


def __getattr__(name: str) -> Any:
    """A setting read by name from outside, such as check_docs.NAME, read from config.toml on first use."""
    if name in SETTINGS_NAMES:
        _load()
        if name in globals():  # unittest.mock deletes a patched name, then asks for it, on its way out
            return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# The most of a PDF read to count its pages. A CV or letter Chromium prints is well under a megabyte.
MAX_PDF = 32 * 1024 * 1024
MAX_OBJECT = 64 * 1024  # the catalogue and the page tree's root are a few hundred bytes
MAX_TABLES = 32  # cross-reference tables followed through /Prev
XREF_START = re.compile(rb"startxref\s+(\d{1,10})\s+%%EOF")
SUBSECTION = re.compile(rb"\s*(\d{1,10}) (\d{1,10})[ \t]*\r?\n")
ENTRY = re.compile(rb"(\d{10}) (\d{5}) ([nf])")
PREV = re.compile(rb"/Prev\s+(\d{1,10})")


def _tables(data: bytes) -> tuple[dict[int, int], bytes] | None:
    """Each object's offset from the classic cross-reference tables, newest first, and the newest trailer."""
    tail = data[-2048:]
    starts = list(XREF_START.finditer(tail))
    if not starts:
        return None
    offsets: dict[int, int] = {}
    newest = b""
    at: int | None = int(starts[-1].group(1))
    seen: set[int] = set()
    for _ in range(MAX_TABLES):  # a bound however the tables point at each other
        if at is None or at in seen:
            break
        seen.add(at)
        if data[at : at + 4] != b"xref":  # a cross-reference stream, or a wrong offset
            return None
        pos = at + 4
        while sub := SUBSECTION.match(data, pos):
            first, count = int(sub.group(1)), int(sub.group(2))
            pos = sub.end()
            if count * 20 > len(data) - pos:
                return None
            for n in range(count):
                entry = ENTRY.match(data, pos + 20 * n)
                if not entry:
                    return None
                if entry.group(3) == b"n":
                    offsets.setdefault(first + n, int(entry.group(1)))
            pos += 20 * count
        trailer = data[pos : pos + MAX_OBJECT].lstrip()
        if not trailer.startswith(b"trailer"):
            return None
        trailer = trailer.split(b"startxref", 1)[0]
        newest = newest or trailer
        prev = PREV.search(trailer)
        at = int(prev.group(1)) if prev else None
    return offsets, newest


def _object(data: bytes, offsets: dict[int, int], ref: re.Match[bytes] | None) -> bytes | None:
    """The body of the object a reference names, between "N G obj" and "endobj", or None."""
    if ref is None or (at := offsets.get(int(ref.group(1)))) is None:
        return None
    head = re.compile(rb"\s*%d\s+\d+\s+obj\b" % int(ref.group(1))).match(data, at)
    if head is None:
        return None
    end = data.find(b"endobj", head.end(), head.end() + MAX_OBJECT)
    return data[head.end() : end] if end >= 0 else None


def page_count(path: Path) -> int | None:
    """How many pages a PDF has, read from its page tree, or None when that cannot be read for certain.

    Follows the classic cross-reference table to the trailer's /Root, the catalogue's /Pages and that
    node's /Count, the total (ISO 32000-1, 7.7.3.2). Chromium's printer writes PDFs this way at present.
    It puts at most 8 pages under each node, and outlines have a /Count too, so never search for one. A PDF with
    object streams or a cross-reference stream, one cut short or damaged, or one over MAX_PDF gives None,
    never a guess. Reads at most MAX_PDF bytes and never loops on a hostile file.
    """
    try:
        with path.open("rb") as f:
            data = f.read(MAX_PDF + 1)
    except OSError:
        return None
    if len(data) > MAX_PDF or not data.startswith(b"%PDF-") or b"/ObjStm" in data:
        return None
    found = _tables(data)
    if found is None:
        return None
    offsets, trailer = found
    catalogue = _object(data, offsets, re.search(rb"/Root\s+(\d{1,10})\s+\d+\s+R", trailer))
    if catalogue is None:
        return None
    tree = _object(data, offsets, re.search(rb"/Pages\s+(\d{1,10})\s+\d+\s+R", catalogue))
    if tree is None or not re.search(rb"/Type\s*/Pages\b", tree):
        return None
    count = re.search(rb"/Count\s+(\d{1,9})\b", tree)
    return int(count.group(1)) if count else None


def _output(cmd: list[str]) -> str | None:
    """What a poppler tool printed, or None when it failed to start, took over a minute or reported an error."""
    try:
        # check=False: a failure is read from the exit code here, and the caller falls back.
        done = subprocess.run(
            cmd, capture_output=True, text=True, check=False, timeout=60, encoding="utf-8", errors="replace"
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def pdf(path: str) -> tuple[int | None, str | None]:
    """A PDF's page count, or None when it cannot be counted, and its text, or None when pdftotext gives none.

    The pages are counted built in (page_count), then by poppler's pdfinfo when that fails and pdfinfo is
    installed. The text comes from poppler's pdftotext, found on PATH and started by its full path.
    It is asked for UTF-8, which is how _output reads it on every system.
    """
    pages = page_count(Path(path))
    if pages is None and (info := files.program_path("pdfinfo")):
        m = re.search(r"Pages:\s+(\d+)", _output([info, path]) or "")
        pages = int(m.group(1)) if m else None
    tool = files.program_path("pdftotext")
    return pages, (_output([tool, "-enc", "UTF-8", path, "-"]) if tool else None)


LAST_PAGE_LEAST = 25  # per cent: under this, a document's last page looks nearly empty


def last_page_used(path: str) -> int | None:
    """How far down its last page a PDF's text goes, in per cent of its fullest page. None without poppler, or one page.

    Read from the place of each word, which pdftotext gives. The fullest page stands for the space inside
    the margins, so it holds for any paper and any style. A footer is left out: words in the same place on
    every page, whatever their numbers, below all the other text. A line of the CV that happens to repeat has
    other text below it on some page, so it still counts.
    """
    tool = files.program_path("pdftotext")
    pages = ((_output([tool, "-bbox", "-enc", "UTF-8", path, "-"]) if tool else None) or "").split("<page ")[1:]
    placed = []
    for text in pages:
        words = re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="[\d.]+" yMax="([\d.]+)">(.*?)</word>', text)
        placed.append({(x, float(top), float(low), re.sub(r"\d+", "#", word)) for x, top, low, word in words})
    repeated = set.intersection(*placed) if placed else set()
    end = max(
        (low for page in placed for _, _, low, _ in page - repeated), default=0.0
    )  # where the document's own text ends
    used = []
    for page in placed:
        body = [(top, low) for _, top, low, _ in page if low <= end]
        used.append(max(low for _, low in body) - min(top for top, _ in body) if body else 0.0)
    return round(100 * used[-1] / max(used)) if len(used) > 1 and max(used) else None


# The failure for a PDF whose pages cannot be counted: about the file, so a draft is not written again for it.
UNCOUNTED = "cannot count the pages of the PDF: re-render it, or install poppler for pdfinfo"

# Inline elements, whose tags join the words either side, as a PDF shows them; any other tag breaks the line.
INLINE = "a|abbr|b|bdi|bdo|cite|code|data|dfn|em|i|kbd|mark|q|s|samp|small|span|strong|sub|sup|time|u|var|wbr"


def html_text(page: Path, names: Iterable[str] = ()) -> str:
    """The words in a document's HTML, for the text checks when pdftotext gives none.

    The head, styles, scripts and comments are left out, as they never print. Unlike the PDF's text, this
    keeps any text a style hides. Each placeholder in `names`, those secrets_file has a value for, becomes
    its own name, so [password] reads "password": no value is ever put in. Any other [name] stays.
    """
    h = render.filled(page.read_text(encoding="utf-8", errors="replace"), {n: n for n in names})
    h = re.sub(r"(?s)<!--.*?-->", " ", h)
    h = re.sub(r"(?is)<(head|style|script|template|noscript)\b.*?</\1\s*>", " ", h)
    h = re.sub(rf"(?i)</?(?:{INLINE})\b[^>]*>", "", h)
    return html.unescape(re.sub(r"<[^>]*>", "\n", h))


def without_opening(text: str, page: Path) -> str:
    """A letter's text without the date, the company and the job's title that rolecrawl put above its greeting.

    The advert chose the last two, so a word you ban may be in them, and no other draft could leave it out.
    """
    opening = theme.OPENING.search(page.read_text(encoding="utf-8", errors="replace"))
    for line in re.findall(r"(?s)<p\b[^>]*>(.*?)</p>", opening[0]) if opening else []:
        words = html.unescape(re.sub(r"<[^>]*>", "", line)).split()
        text = re.sub(r"\s+".join(map(re.escape, words)), " ", text, count=1) if words else text
    return text


def from_html_warning() -> str:
    """The warning for a check that read the documents' HTML because pdftotext is missing."""
    from .init import hint  # init imports most modules, this one among them, so only when needed

    return (
        "pdftotext (poppler) is missing or failed, so doc_bans, the letter's logistics questions and right_to_work "
        "were checked against the HTML. That includes any text a style hides, marked (in the HTML) when it "
        "fails, and leaves out what secrets_file fills in. Whether a program would read the PDFs as they are written "
        f"was not checked. For both, install poppler ({hint('poppler')}) and check again."
    )


# Logistics are for the interview: a letter never asks where, when or with what permit you would work. These
# phrases surely ask it, so they fail. Any other question with one of the words is only a warning to reread.
ASKS_LOGISTICS = re.compile(
    r"\b(?:I|you|we|it|team|role|job|position) (?:be |fully |also )*(?:(?:remote|hybrid|located|on[- ]?site)\b|based\b(?! (?:up)?on\b))"
    r"|\b(?:I|you|we|team) work(?:ing)? (?:remotely|from home|on[- ]?site)\b"
    r"|\b(?:remote|hybrid)[- ](?:work|working|roles?|engineers?|first)\b|-based (?:engineer|developer|candidate)\b"
    r"|\b(?:I|we) [^?]{0,20}\b(?:(?:in|from|at) the office|relocate)\b|\byour office\?|\bis there an office\b"
    r"|\byou sponsor\b|\bmy (?:visa|location|time ?zone|commute)\b"
    r"|\btime ?zones? (?:does|do|is|are) (?:the team|the role|you|we)\b"
    r"|\bquestion (?:about|on) (?:the |my )?location\b(?! \w)",
    re.I,
)
LOGISTICS = re.compile(
    r"\b(?:re)?locat|\bremote|\bvisas?\b|\bsponsor|\btime ?zone|\bhybrid|\boffices?\b|\bbased\b|\bright to work\b"
    r"|\bcommut(?:e|ing)\b|\b(?:work|residence) permit|\bfrom home\b|\bon[- ]site\b",
    re.I,
)
ANNOUNCED = re.compile(r"\bquestion (?:about|on) ", re.I)  # a question that needs no question mark

# What a right to work is called, on a CV and in right_to_work.
RIGHT_TERMS = (
    "right to work",
    "(?:eligible|authori[sz]ed|entitled|permitted) to work",
    "work permit",
    "settled status",
    "leave to remain",
    "visa",
    "sponsorship",
)


def states_right_to_work(text: str, right_to_work: str) -> bool:
    """Whether a CV has your setting's words, or a term from them other than as "right to work checks" or "documents"."""
    cv, yours = (re.sub(r"\s+", " ", t).lower() for t in (text, right_to_work))
    shared = (re.search(rf"\b{t}\b(?! (?:checks?|documents?)\b)", cv) for t in RIGHT_TERMS if re.search(t, yours))
    return yours in cv or any(shared)


def own_rules(label: str, text: str, right_to_work: str = "") -> tuple[list[str], list[str]]:
    """Failures and warnings from the rules every application follows, for one document's text."""
    bad, warn = [], []
    flat = re.sub(r"\s+", " ", text)
    if label == "Cover letter":
        for s in re.findall(r"[^.?!]+[.?!]?", flat):
            if (s.endswith("?") or ANNOUNCED.search(s)) and LOGISTICS.search(s):
                quote = f'"…{s.strip()[-100:]}"'
                if ASKS_LOGISTICS.search(s):
                    bad.append(f"asks about location or logistics; leave that for the interview: {quote}")
                else:
                    warn.append(f"may ask about location or logistics: read it again: {quote}")
    if label == "CV" and right_to_work and not states_right_to_work(text, right_to_work):
        warn.append(
            "may leave out your right to work: it has neither the words of right_to_work in config.toml nor a term from them"
        )
    return bad, warn


def unfilled(cfg: Config, pages: list[Path]) -> list[str]:
    """Failures for placeholders in the documents that secrets_file has no value for, so they'd print as written.

    Only a placeholder as drafting writes it, in its own <span class="todo">: other square brackets are your own words.
    """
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


def find(name: str) -> Path:
    """The documents folder whose name is, or uniquely contains, `name`, among those with a CV or cover letter in them."""
    _load()
    there = APPS is not None and APPS.is_dir()
    folders = [d for d in APPS.iterdir() if d.is_dir() and d.name != binned.NAME] if APPS and there else []
    hits = [d for d in folders if name.lower() in d.name.lower()]
    exact = [d for d in hits if d.name.lower() == name.lower()]
    found = [d for d in exact or hits if drafted(d)]
    if not found:  # with no documents_dir, a role's folder is there before it has any documents
        stop_if_not_drafted(name)
    if APPS is None or not there:
        raise SystemExit(f"There's no folder at {APPS}: check vault, tracker_folder and documents_dir in config.toml")
    found = found or hits
    if found and (exact or len(found) == 1):
        return found[0]
    raise ui.no_match(name, found, APPS)


def drafted(folder: Path) -> bool:
    """Whether a role's folder holds a CV or a cover letter: under your name, or a page under one you had before."""
    return bool(files.named(folder, NAME, " - *")) or any(folder.glob("* - *.html"))


def stop_if_not_drafted(name: str) -> None:
    """Stop with what to run when `name` is a role on the board, or more than one, with no documents yet."""
    try:
        board = sorted(p.parent.name for p in roles.index_notes(_cfg) if name.lower() in p.parent.name.lower())
    except OSError:  # the vault is away: the documents can be outside it, so what is said of them stands
        return
    board = [r for r in board if r.lower() == name.lower()] or board
    if len(board) == 1:
        raise SystemExit(
            f"{board[0]} has no CV or cover letter yet. To have them written, run {files.program()} draft {files.argument(board[0])}."
        )
    if board:
        more = f"\n  and {len(board) - 10} more" if len(board) > 10 else ""
        listed = "\n".join(f"  {role}" for role in board[:10])
        raise SystemExit(
            f'The {len(board)} roles that match "{name}" have no CV or cover letter yet:\n{listed}{more}\n'
            f"To have them written for one role, run {files.program()} draft with its name in quotes."
        )


def no_cv() -> str:
    """The failure of a folder with no CV under your name, naming the file that is looked for."""
    return f"no CV HTML ({files.name_part(NAME)} - <Company>.html)"


PROSE_TIMEOUT = 60  # seconds: it reads one letter, so an answer later than this is never coming


def prose_check(paras: list[str]) -> str:
    """The prose check's report on a cover letter's paragraphs."""
    _load()
    from .init import hint  # init imports most modules, this one among them, so only when needed

    missing = (
        "The cover letter's prose check needs Node.js, which is missing or cannot start where rolecrawl runs. "
        f"{files.cmd_only('node', ai_program.ENV['PATH'])}"
        f"Install it ({hint('node')}) and check again."
    )
    # On the PATH the check runs with: a scheduled run's own is bare, and ai_program.ENV adds the Node that nvm installed.
    node = files.program_path("node", ai_program.ENV["PATH"])
    if not node:
        sys.exit(missing)
    # A folder, not a file, so the letter's text is deleted however the check ends.
    with scratch.folder(scratch.CHECK) as tmp:
        text = tmp / "letter.txt"
        files.write_text(text, html.unescape("\n\n".join(paras)))
        try:
            r = subprocess.run(
                [
                    node,
                    PROSE[-1],
                    "--locale",
                    _cfg.get("locale", "en-GB"),
                    *(a for sig in _cfg.get("signature_phrases", []) for a in ("--signature", sig)),
                    str(text),
                ],
                capture_output=True,
                text=True,
                # A scheduled run's or the watcher's bare PATH, plus the Node that nvm installed. It needs no key.
                env=ai_program.environment(credentials=False),
                check=False,  # the prose check's findings are read from its output, whatever its exit code
                encoding="utf-8",
                errors="replace",
                timeout=PROSE_TIMEOUT,
            )
        except OSError:
            sys.exit(missing)
        except subprocess.TimeoutExpired:
            sys.exit(
                f"The cover letter's prose check gave no answer in {PROSE_TIMEOUT} seconds, so it was stopped. "
                f"Check again. If it happens each time, the script at {PROSE[-1]} is at fault."
            )
    return r.stdout


# What prints a draft again: draft.recheck, once the HTML is newer than its PDF.
REPRINT = "ave the HTML again with the watcher running, which makes the PDF again."


def placeholder_fails(label: str, page: Path, pdf_text: str | None) -> list[str]:
    """Failures for a private value's [name] where it is not, or was not, filled in. No value is in any of them."""
    if not page.exists():
        return []
    unasked = render.unasked(page, _cfg)
    printed = re.sub(r"\s", "", pdf_text or "")  # a name can be broken over two lines
    stale = [n for n in sorted(render.secrets(_cfg)) if f"[{n}]" in printed and n not in unasked]
    return [
        *(
            f"{label}: [{name}] is inside a link or another attribute, where a private value is never filled in. "
            "Write it as plain text beside the link."
            for name in render.misplaced(page, _cfg)
        ),
        *(
            f"{label}: [{name}] is a private value that none of your own files asks for, so it is not filled in. "
            f"Take it out. To use it, write [{name}] in your master CV or in a file writing_guides names. "
            f"Then s{REPRINT}"
            for name in unasked
        ),
        *(f"{label}: the PDF says [{name}] where its value belongs. S{REPRINT}" for name in stale),
    ]


def pages_in(folder: Path) -> tuple[list[Path], list[Path]]:
    """The pages of a CV and of a cover letter in an application folder, with the ones a draft of this role has first.

    So another page you saved beside them is not checked in their place.
    """
    company = ""
    with suppress(OSError, SystemExit):  # no Index to tell: the order they came in
        company = frontmatter(files.note_text(Path(_cfg["roles_dir"]) / folder.name / f"{roles.INDEX}.md"), "company")
    drafted = roles.drafted_names(NAME, company or folder.name)
    found = sorted(files.named(folder, NAME, " - *.html"), key=lambda p: p.name not in drafted)
    letters = set(files.named(folder, NAME, " - Cover letter (*).html"))
    return [p for p in found if "Cover letter" not in p.name], [p for p in found if p in letters]


def check_pdf(
    p: Path, source_html: Path, most: int, label: Literal["CV", "Cover letter"]
) -> tuple[str | None, list[str], list[str]]:
    """A document's text as its PDF holds it, None when that cannot be read, and the PDF's own failures and warnings."""
    bad: list[str] = []
    warn: list[str] = []
    if source_html.exists() and source_html.stat().st_mtime > p.stat().st_mtime:
        bad.append(
            plain(label, "the HTML is newer than the PDF, so re-render it", short="the PDF of {what} is out of date")
        )
    pages, text = pdf(str(p))
    bad += placeholder_fails(label, source_html, text)
    if not pages:  # None, or a PDF that says it has none
        bad.append(plain(label, UNCOUNTED, short="the pages of {what} could not be counted"))
    elif pages > most:
        few = "{what} has {} pages, and may have {}"
        bad.append(plain(label, "{} pages, expected at most {}", pages, most, short=few))
    elif pages > 1 and (used := last_page_used(str(p))) is not None and used < LAST_PAGE_LEAST:
        warn.append(plain(label, "the last page is only {}% full: shorten it to end on the page before", used))
    return text, bad, warn


def check(folder: Path, only: Sequence[Path] | None = None, printed: bool = True) -> tuple[list[str], list[str]]:
    """Failures and warnings for one application folder.

    A new draft gives `only` its own two pages, the CV and the letter, so no other page in the folder is read. One
    that was not `printed` has no PDF: its HTML is checked alone, and a warning says what was not.
    """
    _load()
    bad: list[str] = []
    early_warn: list[str] = []
    from_html = False
    cvs, letters = ([only[0]], [only[1]]) if only else pages_in(folder)
    if not cvs:
        return [no_cv()], []
    cv = cvs[0].with_suffix(".pdf")
    letter = letters[0].with_suffix(".pdf") if letters else folder / "no cover letter.pdf"
    documents: list[tuple[Path, int, Literal["CV", "Cover letter"]]] = [
        (cv, _cfg["cv_pages"], "CV"),
        (letter, _cfg["letter_pages"], "Cover letter"),
    ]
    for p, most, label in documents:
        source_html = p.with_suffix(".html")
        text = None
        if not printed:
            early_warn.append(plain(label, "not printed to PDF, so its pages were not counted"))
            bad += placeholder_fails(label, source_html, None)
        elif not p.exists():
            # These are plain: fixed text and numbers only, so a draft alert can show them (names.plain).
            bad.append(plain(label, "no PDF next to the HTML (export or print it to PDF)", short="{what} has no PDF"))
            continue
        else:
            text, fails, warns = check_pdf(p, source_html, most, label)
            bad += fails
            early_warn += warns
        where = ""
        if text is None:  # no text from pdftotext: the HTML the PDF was printed from stands in, and the report says so
            from_html = printed
            filled = list(render.fillable(_cfg))  # the names only: their values are dropped here, never used
            text, where = html_text(source_html, filled), " (in the HTML)"  # each PDF here was found by its HTML
        if label == "Cover letter" and source_html.exists():
            text = without_opening(text, source_html)
        fails = [
            ban["message"]
            for ban in _cfg.get("doc_bans", [])
            if ban.get("in", label) == label and rule_regex(ban).search(text)
        ]
        own_fails, warns = own_rules(label, text, _cfg.get("right_to_work", ""))
        bad += [f"{label}: {f}{where}" for f in fails + own_fails]
        early_warn += [f"{label}: {w}{where}" for w in warns]
    if printed:
        early_warn += check_look.check({label: p.with_suffix(".html") for p, _, label in documents}, _cfg)
    pages_html = [p.with_suffix(".html") for p, _, _ in documents]
    bad += unfilled(_cfg, [p for p in pages_html if p.exists()])
    warn = ([from_html_warning()] if from_html else []) + early_warn
    # Claims: numbers, tools and rules checked against your evidence_file (see verify_claims.py).
    for name, (fails, warns) in check_folder(folder, only).items():
        label = "Cover letter" if "Cover letter" in name else "CV"
        bad += [f"{label}: {f}" for f in fails]
        warn += [f"{label}: {w}" for w in warns]
    html_letter = letter.with_suffix(".html")
    if html_letter.exists() and PROSE:
        h = html_letter.read_text(encoding="utf-8")
        # From where the letter starts: its own block, a role line at the top of it, or else the whole body.
        starts = [
            i for i in (h.find('<div class="letter">'), h.find('<p class="role-line">'), h.find("<body")) if i >= 0
        ]
        h = h[starts[0] :] if starts else h
        h = re.sub(r"(?s)<ul>.*?</ul>|<p class=\"(?:sign|sig|contact)\">.*?</p>", "", h)
        report = prose_check([re.sub(r"<[^>]+>", "", m) for m in re.findall(r"(?s)<p[^>]*>(.*?)</p>", h)])
        for line in report.splitlines():
            if re.search(r"tell|spelling|TODO", line, re.I) and not line.startswith("#"):
                bad.append(f"Cover letter prose check: {line.strip()}")
    return bad, warn


def main() -> None:
    ap = ui.parser(
        "Check an application's CV and cover letter before you send them.",
        [f'{files.program()} check "Acme"', f'{files.program()} check {names.CLAIMS_OPTION} "Acme"'],
    )
    ap.add_argument("role", nargs="+", help="a company's name, or any unique part of the role's folder name")
    ap.add_argument(
        names.CLAIMS_OPTION,
        action="store_true",
        help="only the claim check: every number and tool against your evidence file, years given to "
        "one skill, how a letter's opening gives your years, and the claim_rules",
    )
    args = ap.parse_args()
    if args.claims:
        check_roles(args.role)  # the claim check alone
    failed = False
    for name in args.role:
        folder = find(name)
        bad, warn = check(folder)
        layout.refresh_documents(_cfg)  # so the role's Application note lists the new files
        with ui.result():  # the report is what was asked for: stdout; anything said while checking stays on stderr
            ui.heading(folder.name)
            for b in bad:
                ui.fail(b)
            for w in warn:
                ui.warn(w)
            if bad:  # in words too, as a symbol and its colour may never reach a screen reader
                ui.say(f"{len(bad)} to fix before sending" + (f", and {len(warn)} to reread." if warn else "."), "  ")
            else:
                ui.ok("Ready to send" + (f", with {len(warn)} to reread" if warn else ""))
        failed |= bool(bad)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
