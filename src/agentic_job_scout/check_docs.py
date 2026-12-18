#!/usr/bin/env python3
"""Stage 7, check: test an application's PDFs before you send them.

  ./scout check "Acme" [more...]

Each argument is a role's folder in documents_dir, or any part of its name that matches
only one folder. Checks:
- the CV and cover letter have the page counts in config.json (cv_pages, letter_pages);
- none of the `doc_bans` in config.json (for example a tool you only tested, kept off the CV);
- the cover letter passes the technical-storyteller prose check (en-GB);
- every number and tool in both documents is backed by Profile/Evidence.md, and none of
  the claim rules in config.json is broken (verify_claims.py).
Exits non-zero if anything fails.
"""

from __future__ import annotations

import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from . import roles
from .common import config
from .settings import rule_regex
from .verify_claims import check_folder

_cfg = config()
APPS: Path | None = _cfg["apps_dir"]
NAME: str = _cfg["applicant_name"]
PROSE = sorted(
    str(p)
    for p in (Path.home() / ".claude/plugins/cache/novicist/technical-storyteller").glob(
        "*/skills/technical-storyteller-write/scripts/prose-check.mjs"
    )
)


def pdf(path: str) -> tuple[int, str]:
    """Page count and text of a PDF, via poppler's pdfinfo and pdftotext."""
    # check=False: an unreadable PDF gives no page count, which is reported as the wrong one.
    info = subprocess.run(["pdfinfo", path], capture_output=True, text=True, check=False).stdout
    m = re.search(r"Pages:\s+(\d+)", info)
    pages = int(m.group(1)) if m else 0  # unreadable PDF: reported as the wrong page count
    text = subprocess.run(["pdftotext", path, "-"], capture_output=True, text=True, check=False).stdout
    return pages, text


def find(name: str) -> Path:
    """The documents folder whose name is, or uniquely contains, `name`."""
    if APPS is None or not APPS.is_dir():
        raise SystemExit("No documents folder: set documents_dir in config.json to where your tailored CVs go")
    hits = [d for d in APPS.iterdir() if d.is_dir() and name.lower() in d.name.lower()]
    exact = [d for d in hits if d.name.lower() == name.lower()]
    if exact or len(hits) == 1:
        return (exact or hits)[0]
    raise SystemExit(f"{name}: matches {len(hits)} folders in {APPS}: {', '.join(d.name for d in hits) or 'none'}")


def check(folder: Path) -> tuple[list[str], list[str]]:
    """Failures and warnings for one application folder."""
    bad = []
    letters = sorted(folder.glob(f"{NAME} - Cover letter (*).html"))
    cvs = [p for p in folder.glob(f"{NAME} - *.html") if "Cover letter" not in p.name]
    if not cvs:
        return [f"no CV HTML ({NAME} - <Company>.html)"], []
    cv = cvs[0].with_suffix(".pdf")
    letter = letters[0].with_suffix(".pdf") if letters else folder / "no cover letter.pdf"
    for p, want, label in [(cv, _cfg["cv_pages"], "CV"), (letter, _cfg["letter_pages"], "Cover letter")]:
        if not p.exists():
            bad.append(f"{label}: no PDF next to the HTML (export or print it to PDF)")
            continue
        source_html = p.with_suffix(".html")
        if source_html.exists() and source_html.stat().st_mtime > p.stat().st_mtime:
            bad.append(f"{label}: the HTML is newer than the PDF, so re-render it")
        pages, text = pdf(str(p))
        if pages != want:
            bad.append(f"{label}: {pages} pages, expected {want}")
        for ban in _cfg.get("doc_bans", []):
            if ban.get("in", label) == label and rule_regex(ban).search(text):
                bad.append(f"{label}: {ban['message']}")
    warn = []
    # Claims: numbers, tools and rules checked against Profile/Evidence.md (see verify_claims.py).
    for name, (fails, warns) in check_folder(folder).items():
        label = "Cover letter" if "Cover letter" in name else "CV"
        bad += [f"{label}: {f}" for f in fails]
        warn += [f"{label}: {w}" for w in warns]
    html_letter = letter.with_suffix(".html")
    if html_letter.exists() and PROSE:
        h = html_letter.read_text()
        h = h[h.find('<p class="role-line">') :]
        h = re.sub(r"(?s)<ul>.*?</ul>|<p class=\"sign\">.*?</p>", "", h)
        paras = [re.sub(r"<[^>]+>", "", m) for m in re.findall(r"(?s)<p[^>]*>(.*?)</p>", h)]
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write(html.unescape("\n\n".join(paras)))
        tmp = Path(f.name)
        r = subprocess.run(
            [
                "node",
                PROSE[-1],
                "--locale",
                _cfg.get("locale", "en-GB"),
                *(a for sig in _cfg.get("signature_phrases", []) for a in ("--signature", sig)),
                str(tmp),
            ],
            capture_output=True,
            text=True,
            check=False,  # the prose check's findings are read from its output, whatever its exit code
        )
        tmp.unlink()
        m = re.search(r"longest (\d+), over 30 words: (\d+)", r.stdout)
        if m and int(m.group(2)) > 1:
            warn.append(
                f"Cover letter: {m.group(2)} sentences over 30 words (longest {m.group(1)}); consider splitting"
            )
        for line in r.stdout.splitlines():
            if re.search(r"tell|spelling|TODO", line, re.I) and not line.startswith("#"):
                bad.append(f"Cover letter prose check: {line.strip()}")
    return bad, warn


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    failed = False
    for name in sys.argv[1:]:
        folder = find(name)
        bad, warn = check(folder)
        roles.refresh_documents(_cfg)  # so the role's Application Documents note lists the new files
        print(f"{folder.name}: {'OK' if not bad else 'FAIL'}")
        for b in bad:
            print(f"  - {b}")
        for w in warn:
            print(f"  ~ {w}")
        failed |= bool(bad)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
