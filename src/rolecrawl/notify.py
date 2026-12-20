"""Tell you when something needs you: a failed run or a failed draft.

Two ways, both optional, and both tried:

- `notify_url` in config.toml: a web address that is sent a small JSON message,
  {"title": "...", "message": "..."}. A Home Assistant webhook automation can turn that into a
  notification on your phone, and so can anything else that accepts a JSON POST.
- A desktop notification through notify-send, on a machine that has it.

Neither can stop the pipeline: a notification that fails is logged and forgotten.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess

from .common import Config, get

log = logging.getLogger("notify")


def send(cfg: Config, title: str, message: str, urgent: bool = True) -> None:
    """Send one notification every way that's set up."""
    url = str(cfg.get("notify_url") or "")
    if url:
        body = json.dumps({"title": title, "message": message}).encode()
        if get(url, data=body, headers={"Content-Type": "application/json"}) is None:
            log.warning("the notification to notify_url didn't arrive: %s: %s", title, message)
    if shutil.which("notify-send"):
        level = ["-u", "critical"] if urgent else []
        subprocess.run(["notify-send", *level, "-a", "Job search", title, message], check=False)
