"""Turn a CV or cover letter's HTML into the PDF you send, with a headless browser.

The HTML is the copy you keep and edit; the PDF is made from it. On the way:

- Values kept out of the HTML are filled in. A private TOML file (`secrets_file` in config.toml)
  maps a name to a value, such as `password = "..."`, and each `[password]` in the HTML becomes
  that value in the PDF only.
- The page is printed as untrusted. A draft is shaped by advert text a stranger wrote, so a
  crafted advert could try to get a script, a frame or a link to one of your files into it,
  and from there into a PDF you send. So scripts, frames, embedded objects and event
  attributes are removed; the page is served from a private folder holding only it and the
  fonts and images it names beside your master CV, at a local address that lives for one print;
  and a Content Security Policy lets it run no script and load nothing from anywhere else.
  (Chromium's own switch for turning JavaScript off also stops headless printing, so the
  policy does that job.)

Chromium, Chrome or the copy Playwright downloads is used, whichever is found first.
"""

from __future__ import annotations

import functools
import html
import http.server
import os
import re
import shutil
import socketserver
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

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


# Loads nothing but its own folder: no other site, no local file, no script, no frame, no form.
CSP = (
    "default-src 'none'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
# Elements that run code, load another document or change where the page loads from.
DANGEROUS = re.compile(
    r"(?is)<(script|iframe|frame|frameset|object|embed|applet|portal|template)\b.*?(</\1\s*>|$)"
    r"|<(base|meta\s+http-equiv|link\b(?![^>]*rel=[\"']?stylesheet)|script|iframe|frame|object|embed)\b[^>]*>"
)
EVENTS = re.compile(r"(?i)\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)")
RELATIVE = re.compile(r"""(?i)(?:\b(?:src|href)\s*=\s*["']|url\(\s*["']?)(?![a-z][a-z0-9+.-]*:|#|/)([^"')\s]+)""")


def filled(text: str, values: dict[str, str]) -> str:
    """The HTML with each placeholder replaced by its value, escaped so a value can't add markup."""
    for name, value in values.items():
        safe = html.escape(value)
        text = text.replace(PLACEHOLDER.format(name=name), safe).replace(f"[{name}]", safe)
    return text


def safe_page(text: str) -> str:
    """The HTML with anything that runs code or reaches outside its folder taken out, and the policy put in."""
    text = DANGEROUS.sub("", text)
    text = EVENTS.sub("", text)
    text = re.sub(
        r"(?i)\b(href|src)\s*=\s*([\"'])\s*(javascript|vbscript|file|data:text/html)[^\"']*\2", r'\1="#"', text
    )
    text = re.sub(r"(?i)url\(\s*[\"']?\s*(file|javascript):[^)]*\)", "none", text)
    text = re.sub(r"(?i)@import[^;]*;", "", text)
    policy = f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
    if re.search(r"(?i)<head[^>]*>", text):
        return re.sub(r"(?i)(<head[^>]*>)", rf"\1\n{policy}", text, count=1)
    return policy + "\n" + text


def gather(text: str, assets: Path | None, into: Path) -> None:
    """Copy the fonts and images the page names by relative path, from beside the master CV, into its folder.

    Only files under `assets` are copied, so "../" can't reach anything else.
    """
    if not assets:
        return
    root = assets.resolve()
    for ref in set(RELATIVE.findall(text)):
        path = ref.split("?")[0].split("#")[0]
        found = (root / path).resolve()
        if found.is_file() and found.is_relative_to(root):
            target = into / found.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(found, target)


@contextmanager
def served(folder: Path) -> Iterator[str]:
    """The folder at a local web address, only on this machine, for as long as the block runs."""

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_: Any) -> None:  # the browser's requests aren't for the terminal
            return

    handler = functools.partial(Quiet, directory=str(folder))
    with socketserver.TCPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}"
        finally:
            server.shutdown()


def to_pdf(source: Path, cfg: Config) -> Path:
    """Print one HTML file to a PDF beside it. Returns the PDF's path."""
    master = cfg.get("master_cv_path")
    assets = Path(master).parent if master else None
    pdf = source.with_suffix(".pdf")
    with tempfile.TemporaryDirectory(prefix="rolecrawl-render-") as work:  # private (0700), gone on exit
        site = Path(work) / "site"
        site.mkdir()
        text = safe_page(filled(source.read_text(), secrets(cfg)))
        (site / "page.html").write_text(text)
        gather(text, assets, site)
        out = Path(work) / "page.pdf"
        cmd = [
            browser(),
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out}",
        ]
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
            with served(site) as address:
                r = subprocess.run(
                    [*cmd, f"{address}/page.html"], capture_output=True, text=True, timeout=120, check=False, env=env
                )
        except subprocess.TimeoutExpired:
            raise RenderError(
                f"the browser took longer than two minutes to print {source.name} and was stopped"
            ) from None
        if not out.is_file() or out.stat().st_size == 0:
            raise RenderError(f"the browser made no PDF for {source.name}: {r.stderr.strip()[-200:]}")
        shutil.copyfile(out, pdf)
    return pdf
