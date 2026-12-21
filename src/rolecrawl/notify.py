"""Tell you when something needs you: a run that stopped, a draft that failed, drafting that is waiting.

Three ways, all optional:

- `notify_url` in config.toml: a web address that is sent a small JSON message,
  {"title": "...", "message": "...", "text": "title: message"}. Home Assistant webhooks read
  title and message, chat webhooks in the Slack style read text, and ntfy reads any of them
  through its template address (docs/deployment.md has the recipes).
- A desktop notification through notify-send, on a machine that has it.
- `heartbeat_url`: an address fetched after every run that finishes, and with /fail added after
  one that stops. A monitoring service such as Healthchecks.io then tells you when the runs
  themselves have stopped, which nothing that runs here can.

None of them can stop the pipeline: a notification that fails is logged and forgotten. An
alert is sent once for each thing that needs you, never once for each advert or card.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess

from .common import Config, get

log = logging.getLogger("notify")


def muted() -> bool:
    """Whether alerts are switched off for this process: the test suite sets ROLECRAWL_NO_ALERTS."""
    return bool(os.environ.get("ROLECRAWL_NO_ALERTS"))


def send(cfg: Config, title: str, message: str, urgent: bool = True) -> None:
    """Send one notification every way that's set up."""
    if muted():
        return
    url = str(cfg.get("notify_url") or "")
    if url:
        body = json.dumps({"title": title, "message": message, "text": f"{title}: {message}"}).encode()
        if get(url, data=body, headers={"Content-Type": "application/json"}, polite=False) is None:
            log.warning("the notification to notify_url didn't arrive: %s: %s", title, message)
    if shutil.which("notify-send"):
        level = ["-u", "critical"] if urgent else []
        # Its own complaints (no desktop session, no notification service) are not for the terminal or the log.
        subprocess.run(["notify-send", *level, "-a", "Job search", title, message], check=False, capture_output=True)


def heartbeat(cfg: Config, ok: bool, detail: str = "") -> None:
    """Tell a monitoring service that a run finished, or that it stopped and why."""
    url = str(cfg.get("heartbeat_url") or "").rstrip("/")
    if url and not muted() and get(url if ok else f"{url}/fail", data=detail.encode() or None, polite=False) is None:
        log.warning("the heartbeat to heartbeat_url didn't arrive")
