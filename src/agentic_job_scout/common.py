"""Shared helpers for the job pipeline: settings, paths, logging, HTTP, text cleaning and state."""

from __future__ import annotations

import hashlib
import html
import json
import logging
import os
import re
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

from . import files, settings

# The project folder. State and runs live there, so the tool runs from a clone (or an editable
# install, pip install -e .), not from site-packages. Your settings live in files.user_dir().
ROOT = files.ROOT
LEGACY_CONFIG = ROOT / "config.json"  # where settings lived before config.toml
STATE = ROOT / "state"
RUNS = ROOT / "runs"
# The company job boards each run reads in full: a shared starting list that ships with the code,
# plus the boards your own runs found (state/, kept out of git, because they follow your job titles).
COMPANIES = ROOT / "data" / "companies.json"
MY_COMPANIES = STATE / "companies.json"
SCOUT = ROOT / "scout"  # the launcher, for starting one command from another
USER_AGENT = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) personal-job-search"}

# A listing as every stage passes it on: src, co, title, loc, date, url, pay, employment and text,
# plus whatever later stages add (score, verdict, pay_info and so on).
Job = dict[str, Any]
Config = dict[str, Any]


def config_path() -> Path:
    """~/.config/agentic-job-scout/config.toml, or the file JOB_SCOUT_CONFIG names (the tests use tests/config.toml)."""
    return Path(os.environ.get("JOB_SCOUT_CONFIG") or files.user_dir() / "config.toml")


def config() -> Config:
    """Load config.toml, check every setting, and add defaults and the absolute paths the stages use.

    A mistake stops the run with a list of what to fix (see settings.py), rather than
    letting a typo switch a rule off without anyone noticing.
    """
    path = config_path()
    if not path.exists():
        if LEGACY_CONFIG.exists():
            raise SystemExit(f"Your settings are still in {LEGACY_CONFIG}: run ./scout init to move them to {path}")
        raise SystemExit(f"No {path}: run ./scout init to make one")
    return settings.load(files.read_toml(path), str(path))


def setup_logging() -> None:
    """Log to stderr with a timestamp; the systemd units append it to runs/*.log."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )


def is_web(url: str) -> bool:
    """Whether a URL is http or https, the only schemes the pipeline fetches."""
    return url.lower().startswith(("https://", "http://"))


def get(url: str, timeout: float = 15, data: bytes | None = None, headers: dict[str, str] | None = None) -> str | None:
    """Fetch a URL and return its body as text, or None on any failure.

    Only http and https: many URLs come from adverts and careers pages, and urllib would
    otherwise open a file: URL from one and read a local file.
    """
    if not is_web(url):
        return None
    req = urllib.request.Request(url, data=data, headers={**USER_AGENT, **(headers or {})})  # noqa: S310 - is_web
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - scheme checked by is_web
            body: bytes = r.read()
            return body.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - any network or HTTP error means "no answer" to the callers
        return None


def get_json(url: str, **kw: Any) -> Any:
    """Fetch a URL and parse it as JSON, or return None if either step fails."""
    body = get(url, **kw)
    try:
        return json.loads(body) if body else None
    except ValueError:
        return None


HIDDEN = re.compile(
    r'(?is)<(\w+)[^>]*style="[^"]*(display:\s*none|visibility:\s*hidden|font-size:\s*0)[^"]*"[^>]*>.*?</\1>'
)
INVISIBLE_CHARS = re.compile("[\u200b-\u200f\u2060-\u2064\ufeff\u00ad]")


def clean(text: str | None) -> str:
    """Turn advert HTML (sometimes double-escaped) into plain text.

    Text hidden from human readers is dropped, because it can carry instructions aimed at
    AI screeners: elements styled invisible, and zero-width characters.
    """
    t = html.unescape(html.unescape(text or ""))
    t = re.sub(r"(?s)<(script|style).*?</\1>", "", t)
    t = HIDDEN.sub("", t)
    t = INVISIBLE_CHARS.sub("", t)
    t = re.sub(r"</(p|li|h\d|div|tr)>|<br[^>]*>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\n\s*\n+", "\n", t).strip()


def job_id(job: Job) -> str:
    """A short stable id for a listing, from its URL."""
    return hashlib.sha1(job["url"].encode(), usedforsecurity=False).hexdigest()[:16]


def key(job: Job) -> str:
    """Company and title, normalised, to catch the same role posted on several boards."""

    def norm(s: str | None) -> str:
        s = re.sub(r"\(.*?\)|\b(uk|remote|emea|europe|united kingdom)\b", " ", (s or "").lower())
        return re.sub(r"[^a-z0-9]+", " ", s).strip()

    return f"{norm(job['co'])[:24]}|{norm(job['title'])[:60]}"


def load_state(name: str, default: Any) -> Any:
    """Read state/<name>, or return `default` if it doesn't exist yet."""
    p = STATE / name
    return json.loads(p.read_text()) if p.exists() else default


def save_state(name: str, value: Any) -> None:
    """Write state/<name> through a temporary file and a rename, so a crash can't corrupt it."""
    STATE.mkdir(exist_ok=True)
    tmp = STATE / f".{name}.tmp"
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1))
    tmp.replace(STATE / name)


def board_key(entry: dict[str, Any]) -> tuple[str, str]:
    """A board's identity: its ATS and its slug, ignoring case."""
    return entry["ats"], entry["slug"].lower()


def load_companies() -> list[dict[str, str]]:
    """Every board to read: the shipped list, then the ones your runs added, without repeats."""
    out: list[dict[str, str]] = []
    have: set[tuple[str, str]] = set()
    for path in (COMPANIES, MY_COMPANIES):
        for e in json.loads(path.read_text()) if path.exists() else []:
            if board_key(e) not in have:
                have.add(board_key(e))
                out.append(e)
    return out


def add_companies(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add boards to state/companies.json unless either list has them already. Returns the ones added."""
    have = {board_key(e) for e in load_companies()}
    new = []
    for e in entries:
        if board_key(e) not in have:
            have.add(board_key(e))
            new.append(e)
    if new:
        save_state(MY_COMPANIES.name, load_state(MY_COMPANIES.name, []) + new)
    return new


def today() -> str:
    """Today's date as YYYY-MM-DD."""
    return date.today().isoformat()
