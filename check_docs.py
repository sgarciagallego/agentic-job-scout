#!/usr/bin/env python3
"""Stage 7, check: test an application's PDFs before you send them.

  ./check_docs.py "Save My Exams" [more...]

Each argument is a folder in Career/Applications/, or any part of its name that matches
only one folder. Checks:
- the CV is 2 pages and the cover letter 1 page;
- none of the `doc_bans` in config.json (for example a tool you only tested, kept off the CV);
- no unrendered [password] placeholder, and no em dashes;
- the cover letter passes the technical-storyteller prose check (en-GB);
- every number and tool in both documents is backed by Profile/Evidence.md, and none of
  the claim rules in config.json is broken (verify_claims.py).
Exits non-zero if anything fails.
"""

from __future__ import annotations

import glob
import html
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from common import config
from verify_claims import check_folder

_cfg = config()
APPS: Path = _cfg["apps_dir"]
NAME: str = _cfg["applicant_name"]
PROSE = sorted(
    glob.glob(
        os.path.expanduser(
            "~/.claude/plugins/cache/novicist/technical-storyteller/*/skills/technical-storyteller-write/scripts/prose-check.mjs"
        )
    )
)


def pdf(path: str) -> tuple[int, str]:
    """Page count and text of a PDF, via poppler's pdfinfo and pdftotext."""
    info = subprocess.run(["pdfinfo", path], capture_output=True, text=True).stdout
    m = re.search(r"Pages:\s+(\d+)", info)
    pages = int(m.group(1)) if m else 0  # unreadable PDF: reported as the wrong page count
    text = subprocess.run(["pdftotext", path, "-"], capture_output=True, text=True).stdout
    return pages, text


def find(name: str) -> Path:
    """The Applications folder whose name is, or uniquely contains, `name`."""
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
    for p, want, label in [(cv, 2, "CV"), (letter, 1, "Cover letter")]:
        if not p.exists():
            bad.append(f"{label}: no PDF (run Profile/render.sh on the HTML)")
            continue
        source_html = p.with_suffix(".html")
        if source_html.exists() and source_html.stat().st_mtime > p.stat().st_mtime:
            bad.append(f"{label}: the HTML is newer than the PDF, so re-render it")
        pages, text = pdf(str(p))
        if pages != want:
            bad.append(f"{label}: {pages} pages, expected {want}")
        for ban in _cfg.get("doc_bans", []):
            if ban.get("in", label) == label and re.search(ban["pattern"], text, re.I):
                bad.append(f"{label}: {ban['message']}")
        if "[password]" in text:
            bad.append(f"{label}: unrendered [password] placeholder")
        if "—" in text:
            bad.append(f"{label}: contains an em dash")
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
        print(f"{folder.name}: {'OK' if not bad else 'FAIL'}")
        for b in bad:
            print(f"  - {b}")
        for w in warn:
            print(f"  ~ {w}")
        failed |= bool(bad)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
