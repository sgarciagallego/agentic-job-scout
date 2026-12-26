"""Tell you when there is something to do or to decide: a run that stopped, new roles, a draft that failed or is ready.

`notify_about` in config.toml says which of these you want. Three ways, all optional:

- `notify_url` in config.toml: a web address that is sent a small JSON message,
  {"title": "...", "message": "...", "text": "title: message"}. Home Assistant webhooks read
  title and message, chat webhooks in the Slack style read text, and ntfy reads any of them
  through its template address (docs/alerts.md has the recipes).
- A desktop notification: through notify-send on Linux, where it is installed, and osascript on
  macOS. Windows has none (decision 0012): notify_url is the way there.
- `heartbeat_url`: an address fetched after every run that finishes, and with /fail added after
  one that stops. A monitoring service such as Healthchecks.io then tells you when the runs
  themselves have stopped, which nothing that runs here can.

None of them can stop the pipeline: a notification that fails is logged and forgotten. An
alert is sent once for each thing that needs you, never once for each advert or card (decision 0054).
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

from . import files, names
from .common import get
from .files import SHIPPED
from .settings import address_fault
from .settings_file import Config

log = logging.getLogger("notify")

SAYS_WHY = f"Each card in {names.ADD_FAILED} says why."


def muted() -> bool:
    """Whether alerts are switched off for this process: the test suite sets ROLECRAWL_NO_ALERTS."""
    return bool(os.environ.get("ROLECRAWL_NO_ALERTS"))


def wanted(cfg: Config, about: str) -> bool:
    """Whether you want alerts of this kind (names.NOTIFY_ABOUT). The heartbeat is no alert, so it never asks."""
    return about in cfg.get("notify_about", names.NOTIFY_ABOUT)


TITLE_LIMIT, MESSAGE_LIMIT = 48, 200  # characters, for a name of ordinary length in it (decision 0059)


def send(cfg: Config, title: str, message: str, urgent: bool = True, about: str = names.PROBLEMS) -> bool:
    """Send one notification every way that's set up, when you want its kind. Whether the desktop showed it.

    Give it the short form of a reason (names.short): what happened, and one next step. Its long form goes where you
    look next, such as the log, Status.md or a note.
    """
    if not wanted(cfg, about):
        return False
    post(cfg, title, message)
    return desktop(title, message, urgent)


def post(cfg: Config, title: str, message: str) -> bool:
    """Send one message to notify_url, where that is set. Whether it arrived there."""
    url = str(cfg.get("notify_url") or "").strip()
    if muted() or not url:
        return False
    body = json.dumps({"title": title, "message": message, "text": f"{title}: {message}"}).encode()
    # A malformed address was named when the settings were read (settings.corrections): here it is only not opened.
    if address_fault(url) or get(url, data=body, headers={"Content-Type": "application/json"}, polite=False) is None:
        log.warning("the notification to notify_url could not be sent: %s", title)
        return False
    return True


def new_roles(cfg: Config, n: int, high: int) -> None:
    """Tell notify_url that a run added `n` roles, `high` of them rated High.

    The desktop has the summary of the run instead (publish.notify).
    """
    if wanted(cfg, names.NEW_ROLES):
        post(cfg, *about_new_roles(n, high))


def about_new_roles(n: int, high: int) -> tuple[str, str]:
    """The title and the message about the roles a run added: how many, how many are rated High, and where they are.

    They name no company: a daily list of where you may want to work is not for a server someone else runs.
    """
    if not n:
        return f"{names.ALERT}No new roles today", "The run finished."
    title = f"{names.ALERT}{n:,} new role{'' if n == 1 else 's'}"
    where = f"{'It is' if n == 1 else 'They are'} in {names.SHORTLISTED} on your board."
    if high:
        return f"{title}, {'' if n == 1 else f'{high:,} '}rated High", where
    return title, f"{'It is not' if n == 1 else 'None is'} rated High. {where}"


def not_added(cfg: Config, why: dict[str, str]) -> None:
    """Tell you that these cards, each with its reason, could not be added: one by its name, more by how many."""
    if len(why) == 1:
        [(name, reason)] = why.items()
        send(cfg, names.ALERT + names.COULD_NOT_ADD, f"{name}: {reason}")
        return
    shared = set(why.values())
    message = f"For each: {shared.pop()}" if len(shared) == 1 else SAYS_WHY
    send(cfg, f"{names.ALERT}{len(why):,} adverts could not be added", message)


def drafts_ready(cfg: Config, ready: list[str]) -> None:
    """Tell you that the drafts of these roles are written: one by its role's name, more by how many they are."""
    if len(ready) == 1:
        title, message = names.DRAFT_READY, f"{ready[0]}: read it before you send it."
    else:
        title = f"{len(ready):,} drafts ready"
        message = f"They are in {names.READY_TO_APPLY}. Read each one before you send it."
    send(cfg, names.ALERT + title, message, urgent=False, about=names.DRAFTS)


# The whole AppleScript, fixed. The title and message reach it only as the run handler's arguments, never as part of
# the script, so no text of an advert's can be read as AppleScript (osascript(1): "Any arguments following the script
# will be passed as a list of strings to the direct parameter of the run handler").
APPLESCRIPT = ("on run argv", "display notification (item 2 of argv) with title (item 1 of argv)", "end run")
# The mark, which Linux shows beside an alert. An address and not a path, as the notification specification asks: "an URI
# (file:// is the only URI schema supported right now) or a name in a freedesktop.org-compliant icon theme".
ICON = (SHIPPED / "images" / "icon.svg").as_uri()
DESKTOP_WAIT = 10  # seconds: a desktop alert that takes longer than this is forgotten, as a failed one is
_said: set[str] = set()  # what this process has said once in the log: "windows", that it shows no desktop alerts


def leave_word() -> None:
    """Leave word for systemd that a run it started has told you why it stopped, so that it does not tell you again.

    rolecrawl.service names the file, and rolecrawl-failed.service, which speaks for a run that could not, looks for it.
    """
    if word := os.environ.get("ROLECRAWL_TOLD"):
        with suppress(OSError):  # then you are told twice, which is better than not at all
            Path(word).touch()


def desktop(title: str, message: str, urgent: bool = True) -> bool:
    """Show one desktop notification: notify-send on Linux, osascript on macOS, nothing on Windows. Whether it did.

    The title and message are passed as separate arguments, never through a shell. Every title starts with
    "rolecrawl", never with "-", so neither program can take it for an option. On Windows it says
    once in the log that notify_url is the way to be told there. A notification that fails is forgotten.
    """
    if muted():
        return False
    if sys.platform == "win32":
        if "windows" not in _said:
            _said.add("windows")
            log.info(
                "Windows shows no desktop alerts from rolecrawl: set notify_url to be told (%s)",
                files.page("alerts.md"),
            )
        return False
    if sys.platform == "darwin":
        program = shutil.which("osascript")
        args = [a for line in APPLESCRIPT for a in ("-e", line)] + [title, message]
    else:
        program = shutil.which("notify-send")
        args = [*(["-u", "critical"] if urgent else []), "-a", "rolecrawl", "-i", ICON, title, message]
    if not program:
        return False
    try:
        # Its own complaints (no desktop session, no notification service) are not for the terminal or the log.
        return subprocess.run([program, *args], check=False, capture_output=True, timeout=DESKTOP_WAIT).returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):  # ValueError: a null character, which no argument holds
        log.warning("the desktop notification could not be shown: %s", title)
        return False


def heartbeat(cfg: Config, ok: bool, detail: str = "") -> None:
    """Tell a monitoring service that a run finished, or that it stopped and why."""
    url = str(cfg.get("heartbeat_url") or "").strip().rstrip("/")
    if not url or muted():
        return
    if address_fault(url) or get(url if ok else f"{url}/fail", data=detail.encode() or None, polite=False) is None:
        log.warning("the heartbeat to heartbeat_url could not be sent")
