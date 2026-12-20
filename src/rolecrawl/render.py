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
        cmd = [browser(), "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={out}"]
        env = dict(os.environ)
        if os.geteuid() == 0 or Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
            # In a container the browser's own sandbox lacks the kernel features it needs, its home may be
            # missing or read-only, and /dev/shm is too small: the container is the boundary there, and the
            # page printed is one we wrote. On a desktop these same options make some builds hang, so they
            # are for containers only.
            cmd += [
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-crash-reporter",
                f"--user-data-dir={Path(work) / 'browser'}",
            ]
            env |= {"HOME": work, "XDG_CONFIG_HOME": f"{work}/config", "XDG_CACHE_HOME": f"{work}/cache"}
        try:
            # check=False: whether it worked is read from the PDF, which says more than the exit code.
            r = subprocess.run([*cmd, page.as_uri()], capture_output=True, text=True, timeout=120, check=False, env=env)
        except subprocess.TimeoutExpired:
            raise RenderError(
                f"the browser took longer than two minutes to print {source.name} and was stopped"
            ) from None
        if not out.is_file() or out.stat().st_size == 0:
            raise RenderError(f"the browser made no PDF for {source.name}: {r.stderr.strip()[-200:]}")
        shutil.copyfile(out, pdf)
    return pdf
