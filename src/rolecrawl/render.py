"""Turn a CV or cover letter's HTML into the PDF you send, with a headless browser.

The HTML is the copy you keep and edit; the PDF is made from it. Two things happen on the way:

- Values kept out of the HTML are filled in. A private TOML file (`secrets_file` in config.toml)
  maps a name to a value, such as `password = "..."`, and each `[password]` in the HTML becomes
  that value in the PDF only. The filled copy lives in a private temporary folder that is
  deleted straight after.
- Fonts and images the HTML names by relative path are found beside your master CV, so a
  tailored copy in a role's folder doesn't need its own.

Chromium, Chrome or the copy Playwright downloads is used, whichever is found first.
"""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import files
from .common import Config

BROWSERS = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome")
PLACEHOLDER = '<span class="todo">[{name}]</span>'


class RenderError(RuntimeError):
    """A PDF couldn't be made; the message says what to install or fix."""


def browser() -> str:
    """The browser that prints to PDF, or a stop that says what to install."""
    for name in BROWSERS:
        if found := shutil.which(name):
            return found
    cached = sorted((Path.home() / ".cache/ms-playwright").glob("chromium-*/chrome-linux*/chrome"))
    if cached:
        return str(cached[-1])
    raise RenderError("no Chromium or Chrome found to make PDFs: install the chromium package")


def secrets(cfg: Config) -> dict[str, str]:
    """The values in secrets_file, by name; none when the setting is empty or the file isn't there."""
    path = cfg.get("secrets_file")
    if not path or not Path(path).is_file():
        return {}
    return {k: str(v) for k, v in files.read_toml(Path(path)).items()}


def filled(text: str, values: dict[str, str], assets: Path | None) -> str:
    """The HTML as it should print: each placeholder replaced by its value, and relative paths resolved in `assets`."""
    for name, value in values.items():
        safe = html.escape(value)
        text = text.replace(PLACEHOLDER.format(name=name), safe).replace(f"[{name}]", safe)
    if assets and "<base " not in text:
        text = re.sub(r"(?i)<head>", f'<head>\n<base href="{assets.resolve().as_uri()}/">', text, count=1)
    return text


def to_pdf(source: Path, cfg: Config) -> Path:
    """Print one HTML file to a PDF beside it. Returns the PDF's path."""
    master = cfg.get("master_cv_path")
    assets = Path(master).parent if master else None
    pdf = source.with_suffix(".pdf")
    with tempfile.TemporaryDirectory(prefix="rolecrawl-render-") as work:  # private (0700), gone on exit
        page = Path(work) / "page.html"
        page.write_text(filled(source.read_text(), secrets(cfg), assets))
        out = Path(work) / "page.pdf"
        cmd = [
            browser(),
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--user-data-dir={Path(work) / 'browser'}",  # its own, so it never needs a home folder it can write to
            "--disable-dev-shm-usage",  # a container's /dev/shm is too small for it
            "--disable-crash-reporter",
            f"--print-to-pdf={out}",
        ]
        if os.geteuid() == 0 or Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
            # Chromium's own sandbox needs kernel features a container doesn't give it, and it refuses to
            # start as root. The container is the boundary there, and the page printed is one we wrote.
            cmd.append("--no-sandbox")
        # check=False: whether it worked is read from the PDF, which says more than the exit code.
        # The browser and its crash handler write to their home, config and cache folders. They get the
        # temporary folder for all three, so a read-only or missing home (as in a container) doesn't stop them.
        env = os.environ | {"HOME": work, "XDG_CONFIG_HOME": f"{work}/config", "XDG_CACHE_HOME": f"{work}/cache"}
        r = subprocess.run([*cmd, page.as_uri()], capture_output=True, text=True, timeout=120, check=False, env=env)
        if not out.is_file() or out.stat().st_size == 0:
            raise RenderError(f"the browser made no PDF for {source.name}: {r.stderr.strip()[-200:]}")
        shutil.copyfile(out, pdf)
    return pdf
