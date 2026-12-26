"""The folders that rolecrawl keeps its own files in, and today's date."""

from __future__ import annotations

from datetime import date

from . import files

# The project folder holds only the code and the files that ship with it. Everything the pipeline
# writes for you goes in the folders files.app_dir gives: the XDG Base Directory folders on Linux and
# macOS, Microsoft's known folders on Windows. So deleting or updating the project never touches it
# (see docs/files.md, "Where your files live"). On Linux and macOS:
#   files.user_dir()  ~/.config/rolecrawl       your settings and your copies of shipped files
#   DATA              ~/.local/share/rolecrawl  what's worth backing up: your boards, the AI's verdicts
#   STATE             ~/.local/state/rolecrawl  history between runs: seen adverts, fingerprints, logs
#   CACHE             ~/.cache/rolecrawl        anything a run can fetch again: listings, the registry
ROOT = files.ROOT
DATA = files.app_dir("data")
STATE = files.app_dir("state")
CACHE = files.app_dir("cache")
REVIEWS = DATA / "reviews"  # <date>_reviewed.json: the AI's verdicts, kept for calibration
BACKUPS = DATA / "backups"
LOGS = STATE / "logs"  # pipeline.log and discover.log
LISTINGS = CACHE / "listings"  # <date>_listings.json and _discards.jsonl, deleted after keep_run_files_days
# Which folder each saved file belongs in; anything not named here is state.
SAVED_IN = {
    "companies.json": DATA,
    "market_pay.json": DATA,
    "registry.json": CACHE,  # the career-ops registry, downloaded again weekly
}


def today() -> str:
    """Today's date as YYYY-MM-DD."""
    return date.today().isoformat()
