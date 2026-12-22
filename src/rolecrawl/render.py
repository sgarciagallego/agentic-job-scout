"""Turn a CV or cover letter's HTML into the PDF you send, with a headless browser.

The HTML is the copy you keep and edit; the PDF is made from it. On the way:

- Values kept out of the HTML are filled in. A private TOML file (`secrets_file` in config.toml)
  maps a name to a value, such as `password = "..."`, and each `[password]` in the HTML becomes
  that value in the PDF only.
- The page is printed as untrusted. A draft is shaped by advert text a stranger wrote, so a
  crafted advert could try to get a script, a frame or a link to one of your files into it,
  and from there into a PDF you send. So scripts, frames, embedded objects and event
  attributes are removed; the fonts and images it names beside your master CV are embedded
  in the page itself; and a Content Security Policy lets it run no script and load nothing at
  all, from anywhere.
  (Chromium's own switch for turning JavaScript off also stops headless printing, so the
  policy does that job.)
- The filled-in page exists only in a temporary folder readable by you alone, for as long as
  one print takes. Nothing is served, so no other user or program on the machine can ask for it.

Chromium, Chrome, Edge or the copy Playwright downloads is used, whichever `browser` finds first.
Edge prints through Chromium's own options, which Microsoft does not document for it.
"""

from __future__ import annotations

import base64
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import files, ui
from .common import Config

# Looked for by name on PATH, on Linux and macOS.
BROWSERS = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome")
# Where each browser's installer puts it on macOS, Chrome first (decision 0012, section 6).
MAC_APPS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)
# On Windows, under each of WINDOWS_ROOTS, Chrome first.
WINDOWS_APPS = (
    "Google/Chrome/Application/chrome.exe",
    "Chromium/Application/chrome.exe",
    "Microsoft/Edge/Application/msedge.exe",
)
WINDOWS_ROOTS = ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)")
# Playwright's own Chromium, under its cache folder: by system, the folder pattern and the program in it.
PLAYWRIGHT = {
    "linux": "chromium-*/chrome-linux*/chrome",
    "darwin": "chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
    "win32": "chromium-*/chrome-win*/chrome.exe",
}
PLACEHOLDER = '<span class="todo">[{name}]</span>'


class RenderError(RuntimeError):
    """A PDF couldn't be made; the message says what to install or fix."""


def system() -> str:
    """sys.platform as one of "linux", "darwin" and "win32": any other Unix is searched as Linux is."""
    return sys.platform if sys.platform in ("darwin", "win32") else "linux"


def playwright_caches() -> list[Path]:
    """The folders Playwright keeps its browsers in: PLAYWRIGHT_BROWSERS_PATH when set, else the system's own."""
    if given := os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        return [Path(given)]
    home = Path.home()
    if system() == "darwin":
        return [home / "Library" / "Caches" / "ms-playwright"]
    if system() == "win32":
        return [Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / "ms-playwright"]
    xdg = os.environ.get("XDG_CACHE_HOME", "")
    caches = [Path(xdg) / "ms-playwright"] if Path(xdg).is_absolute() else []
    return [*caches, home / ".cache" / "ms-playwright"]


def installed() -> list[Path]:
    """Where Chrome, Chromium and Edge's installers put them on this system, Chrome first. None on Linux."""
    if system() == "darwin":
        return [Path(app) for app in MAC_APPS]
    if system() == "win32":
        roots = [Path(root) for name in WINDOWS_ROOTS if (root := os.environ.get(name))]
        return [root / app for app in WINDOWS_APPS for root in roots]
    return []


def browser() -> str:
    """The browser that prints to PDF, by its full path, or a stop that says what to install.

    CHROME_PATH first, as chrome-launcher reads it. Then by name on PATH (not on Windows, where browsers
    are not put on it), then where each system's installers put Chrome, Chromium and Edge, then the copy
    Playwright downloads.
    """
    if given := os.environ.get("CHROME_PATH"):
        if Path(given).is_file():
            return given
        raise RenderError(f"CHROME_PATH is {given}, which is not a file: point it at the browser, or unset it")
    if system() != "win32":
        for name in BROWSERS:
            if found := shutil.which(name):
                return found
    for path in installed():
        if path.is_file():
            return str(path)
    for cache in playwright_caches():
        if cached := sorted(cache.glob(PLAYWRIGHT[system()])):
            return str(cached[-1])
    from .init import hint  # init imports this module, so only when it is needed

    names = "Chromium or Chrome" if system() == "linux" else "Chrome, Chromium or Edge"
    raise RenderError(f"no {names} found to make PDFs: install one ({hint('browser')})")


def secrets(cfg: Config) -> dict[str, str]:
    """The values in secrets_file, by name; none when the setting is empty or the file isn't there."""
    path = cfg.get("secrets_file")
    if not path or not Path(path).is_file():
        return {}
    if shared := files.shared_warning(Path(path)):  # once per process, on stderr, naming the file only
        ui.warn(shared)
    return {k: str(v) for k, v in files.read_toml(Path(path)).items()}


# Loads nothing but its own folder: no other site, no local file, no script, no frame, no form.
CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; font-src data:; img-src data:; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
MEDIA = {
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}
# Elements that run code, load another document or change where the page loads from.
DANGEROUS = re.compile(
    r"(?is)<(script|iframe|frame|frameset|object|embed|applet|portal|template|form)\b.*?(</\1\s*>|$)"
    r"|<(base|meta\s+http-equiv|link\b(?![^>]*rel=[\"']?stylesheet)|script|iframe|frame|object|embed|form)\b[^>]*>"
)
# An event attribute after a space, a slash or a closing quote: <svg/onload=...>, <img src="x"onerror=...>.
EVENTS = re.compile(r"(?i)(?<=[\s/\"'])on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)")
# An address in an attribute, quoted or not, to be read as a browser would before its scheme is checked.
ADDRESS = re.compile(r"(?i)\b(href|src|action|formaction|xlink:href)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)")
UNSAFE_SCHEME = re.compile(r"(?i)^(javascript|vbscript|file|data:text/html)")
RELATIVE = re.compile(r"""(?i)(?:\b(?:src|href)\s*=\s*["']|url\(\s*["']?)(?![a-z][a-z0-9+.-]*:|#|/)([^"')\s]+)""")


def filled(text: str, values: dict[str, str]) -> str:
    """The HTML with each placeholder replaced by its value, escaped so a value can't add markup."""
    for name, value in values.items():
        safe = html.escape(value)
        text = text.replace(PLACEHOLDER.format(name=name), safe).replace(f"[{name}]", safe)
    return text


def unsafe(value: str) -> bool:
    """Whether an attribute's address runs code or reads a local file, after entities, quotes and spaces."""
    plain = re.sub(r"[\x00-\x20]", "", html.unescape(value.strip("\"'")))
    return bool(UNSAFE_SCHEME.match(plain))


def cleaned(text: str) -> str:
    """The HTML with anything that runs code, submits a form or reaches outside its folder taken out."""
    text = DANGEROUS.sub("", text)
    text = EVENTS.sub("", text)
    text = ADDRESS.sub(lambda m: f'{m.group(1)}="#"' if unsafe(m.group(2)) else m.group(0), text)
    text = re.sub(r"(?i)url\(\s*[\"']?\s*(file|javascript):[^)]*\)", "none", text)
    return re.sub(r"(?i)@import[^;]*;", "", text)


def safe_page(text: str) -> str:
    """The HTML cleaned (see `cleaned`), with the policy that lets it run nothing and load nothing put in."""
    text = cleaned(text)
    policy = f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
    if re.search(r"(?i)<head[^>]*>", text):
        return re.sub(r"(?i)(<head[^>]*>)", rf"\1\n{policy}", text, count=1)
    return policy + "\n" + text


def embed(text: str, assets: Path | None) -> str:
    """The page with each font and image it names by relative path embedded as a data: URI.

    Only files under `assets` (the master CV's folder) of a known font or image type are
    embedded, so "../" or another kind of file can't be reached. Anything else stays a
    relative path, which the page's policy then refuses to load.
    """
    if not assets:
        return text
    root = assets.resolve()

    def inline(m: re.Match[str]) -> str:
        ref = m.group(1)
        found = (root / ref.split("?")[0].split("#")[0]).resolve()
        kind = MEDIA.get(found.suffix.lower())
        if not (kind and found.is_file() and found.is_relative_to(root)):
            return m.group(0)
        data = base64.b64encode(found.read_bytes()).decode()
        return m.group(0).replace(ref, f"data:{kind};base64,{data}")

    return RELATIVE.sub(inline, text)


def to_pdf(source: Path, cfg: Config) -> Path:
    """Print one HTML file to a PDF beside it. Returns the PDF's path."""
    master = cfg.get("master_cv_path")
    assets = Path(master).parent if master else None
    pdf = source.with_suffix(".pdf")
    with tempfile.TemporaryDirectory(prefix="rolecrawl-render-") as work:  # private (0700), gone on exit
        page = Path(work) / "page.html"
        # In a folder only you can read, for one print. It must be a file: a page passed on the
        # command line would be readable by every user on the machine, through the process list.
        files.write_text(page, embed(safe_page(filled(source.read_text(encoding="utf-8"), secrets(cfg))), assets))
        out = Path(work) / "page.pdf"
        cmd = [
            browser(),
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out}",
        ]
        env = dict(os.environ)
        # os.geteuid is Unix only: on Windows there is no root, so only the container files are asked.
        root = hasattr(os, "geteuid") and os.geteuid() == 0
        if root or Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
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
            r = subprocess.run(
                [*cmd, page.as_uri()],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
                env=env,
                encoding="utf-8",
                errors="replace",
            )
        except subprocess.TimeoutExpired:
            raise RenderError(
                f"the browser took longer than two minutes to print {source.name} and was stopped"
            ) from None
        if not out.is_file() or out.stat().st_size == 0:
            raise RenderError(f"the browser made no PDF for {source.name}: {r.stderr.strip()[-200:]}")
        shutil.copyfile(out, pdf)
    return pdf
