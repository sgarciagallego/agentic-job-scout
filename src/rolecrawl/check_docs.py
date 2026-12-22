#!/usr/bin/env python3
"""Stage 7, check: test an application's PDFs before you send them.

  ./rolecrawl check "Acme" [more...]
  ./rolecrawl check --claims "Acme"    the claim check alone (verify_claims.py)

Each argument is a role's folder in documents_dir, or any part of its name that matches
only one folder. Checks:
- the CV and cover letter have the page counts in config.toml (cv_pages, letter_pages);
- none of the `doc_bans` in config.toml (for example a tool you only tested, kept off the CV);
- the cover letter asks nothing about location or logistics, and the CV states your
  right_to_work if config.toml has one;
- the cover letter passes the technical-storyteller prose check (en-GB);
- every number and tool in both documents is backed by Profile/Evidence.md, and none of
  the claim rules in config.toml is broken (verify_claims.py).
Exits non-zero if anything fails.
"""

from __future__ import annotations

import html
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Literal

from . import files, llm, names, roles, ui
from .common import config, plain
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
        PROSE = [str(_cfg["prose_check"])] if _cfg.get("prose_check") else installed_prose_checks()
        _LOADED.set()


_load = load_settings


def __getattr__(name: str) -> Any:
    """A setting read by name from outside, such as check_docs.NAME, read from config.toml on first use."""
    if name in SETTINGS_NAMES:
        _load()
        if name in globals():  # unittest.mock deletes a patched name, then asks for it, on its way out
            return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def pdf(path: str) -> tuple[int, str]:
    """Page count and text of a PDF, via poppler's pdfinfo and pdftotext."""
    try:
        # check=False: an unreadable PDF gives no page count, which is reported as the wrong one.
        info = subprocess.run(
            ["pdfinfo", path], capture_output=True, text=True, check=False, encoding="utf-8", errors="replace"
        ).stdout
        text = subprocess.run(
            ["pdftotext", "-enc", "UTF-8", path, "-"],
            capture_output=True,
            text=True,
            check=False,
            encoding="utf-8",
            errors="replace",
        ).stdout
    except FileNotFoundError as e:
        sys.exit(
            f"Checking the PDFs needs {e.filename} from poppler, which is missing where rolecrawl runs. "
            "Install it (sudo dnf install poppler-utils, or sudo apt install poppler-utils) and check again."
        )
    m = re.search(r"Pages:\s+(\d+)", info)
    pages = int(m.group(1)) if m else 0  # unreadable PDF: reported as the wrong page count
    return pages, text


# Logistics are for the interview: a letter never asks about them.
LOGISTICS = re.compile(r"locat|remote|relocat|visa|sponsor|time ?zone|hybrid|office|based\b|right to work|commut", re.I)


def own_rules(label: str, text: str, right_to_work: str = "") -> tuple[list[str], list[str]]:
    """Failures and warnings from the rules every application follows, for one document's text."""
    bad, warn = [], []
    flat = re.sub(r"\s+", " ", text)
    if label == "Cover letter":
        asks = [q.strip() for q in re.findall(r"[^.?!]*\?", flat) if LOGISTICS.search(q)]
        asks += re.findall(r"[^.?!]*\bquestion (?:about|on) (?:the )?(?:location|remote)[^.?!]*", flat, re.I)
        bad += [f'asks about location or logistics; leave that for the interview: "…{q.strip()[-100:]}"' for q in asks]
    if label == "CV" and right_to_work and re.sub(r"\s+", " ", right_to_work).lower() not in flat.lower():
        warn.append("never states your right to work as right_to_work in config.toml words it")
    return bad, warn


def find(name: str) -> Path:
    """The documents folder whose name is, or uniquely contains, `name`."""
    _load()
    if APPS is None or not APPS.is_dir():
        raise SystemExit(f"There's no folder at {APPS}: check vault, tracker_folder and documents_dir in config.toml")
    hits = [d for d in APPS.iterdir() if d.is_dir() and name.lower() in d.name.lower()]
    exact = [d for d in hits if d.name.lower() == name.lower()]
    if exact or len(hits) == 1:
        return (exact or hits)[0]
    raise ui.no_match(name, hits, APPS)


def prose_check(paras: list[str]) -> str:
    """The prose check's report on a cover letter's paragraphs."""
    _load()
    # A folder, not a file, so the letter's text is deleted however the check ends.
    with tempfile.TemporaryDirectory(prefix="rolecrawl-") as tmp:
        text = Path(tmp) / "letter.txt"
        files.write_text(text, html.unescape("\n\n".join(paras)))
        try:
            r = subprocess.run(
                [
                    "node",
                    PROSE[-1],
                    "--locale",
                    _cfg.get("locale", "en-GB"),
                    *(a for sig in _cfg.get("signature_phrases", []) for a in ("--signature", sig)),
                    str(text),
                ],
                capture_output=True,
                text=True,
                env=llm.ENV,  # a scheduled run's or the watcher's bare PATH, plus the Node that nvm installed
                check=False,  # the prose check's findings are read from its output, whatever its exit code
                encoding="utf-8",
                errors="replace",
            )
        except FileNotFoundError:
            sys.exit(
                "The cover letter's prose check needs Node.js, which is missing where rolecrawl runs. "
                "Install it (sudo dnf install nodejs, or sudo apt install nodejs) and check again."
            )
    return r.stdout


def check(folder: Path) -> tuple[list[str], list[str]]:
    """Failures and warnings for one application folder."""
    _load()
    bad: list[str] = []
    early_warn: list[str] = []
    letters = files.named(folder, NAME, " - Cover letter (*).html")
    cvs = [p for p in files.named(folder, NAME, " - *.html") if "Cover letter" not in p.name]
    if not cvs:
        return [f"no CV HTML ({files.name_part(NAME)} - <Company>.html)"], []
    cv = cvs[0].with_suffix(".pdf")
    letter = letters[0].with_suffix(".pdf") if letters else folder / "no cover letter.pdf"
    documents: list[tuple[Path, int, Literal["CV", "Cover letter"]]] = [
        (cv, _cfg["cv_pages"], "CV"),
        (letter, _cfg["letter_pages"], "Cover letter"),
    ]
    for p, want, label in documents:
        # These three are plain: fixed text and numbers only, so a draft alert can show them (common.plain).
        if not p.exists():
            bad.append(plain(label, "no PDF next to the HTML (export or print it to PDF)"))
            continue
        source_html = p.with_suffix(".html")
        if source_html.exists() and source_html.stat().st_mtime > p.stat().st_mtime:
            bad.append(plain(label, "the HTML is newer than the PDF, so re-render it"))
        pages, text = pdf(str(p))
        if pages != want:
            bad.append(plain(label, "{} pages, expected {}", pages, want))
        for ban in _cfg.get("doc_bans", []):
            if ban.get("in", label) == label and rule_regex(ban).search(text):
                bad.append(f"{label}: {ban['message']}")
        fails, warns = own_rules(label, text, _cfg.get("right_to_work", ""))
        bad += [f"{label}: {f}" for f in fails]
        early_warn += [f"{label}: {w}" for w in warns]
    warn = early_warn
    # Claims: numbers, tools and rules checked against Profile/Evidence.md (see verify_claims.py).
    for name, (fails, warns) in check_folder(folder).items():
        label = "Cover letter" if "Cover letter" in name else "CV"
        bad += [f"{label}: {f}" for f in fails]
        warn += [f"{label}: {w}" for w in warns]
    html_letter = letter.with_suffix(".html")
    if html_letter.exists() and PROSE:
        h = html_letter.read_text(encoding="utf-8")
        # From where the letter starts: its own block, an older letter's role line, or else the whole body.
        starts = [
            i for i in (h.find('<div class="letter">'), h.find('<p class="role-line">'), h.find("<body")) if i >= 0
        ]
        h = h[starts[0] :] if starts else h
        h = re.sub(r"(?s)<ul>.*?</ul>|<p class=\"(?:sign|sig|contact)\">.*?</p>", "", h)
        report = prose_check([re.sub(r"<[^>]+>", "", m) for m in re.findall(r"(?s)<p[^>]*>(.*?)</p>", h)])
        m = re.search(r"longest (\d+), over 30 words: (\d+)", report)
        if m and int(m.group(2)) > 1:
            warn.append(
                f"Cover letter: {m.group(2)} sentences over 30 words (longest {m.group(1)}); consider splitting"
            )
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
        help="only the claim check: every number and tool against your evidence file, and the claim_rules",
    )
    args = ap.parse_args()
    if args.claims:
        check_roles(args.role)  # what the claims command did, which is now its deprecated alias
    failed = False
    for name in args.role:
        folder = find(name)
        bad, warn = check(folder)
        roles.refresh_documents(_cfg)  # so the role's Application note lists the new files
        with ui.result():  # the report is what was asked for: stdout; anything said while checking stays on stderr
            ui.heading(folder.name)
            for b in bad:
                ui.fail(b)
            for w in warn:
                ui.warn(w)
            if bad:
                ui.say(f"{len(bad)} to fix before sending.", "  ")
            else:
                ui.ok("Ready to send" + (f", with {len(warn)} to reread" if warn else ""))
        failed |= bool(bad)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
