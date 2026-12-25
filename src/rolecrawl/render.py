"""Turn a CV or cover letter's HTML into the PDF you send, with a headless browser.

The HTML is the copy you keep and edit; the PDF is made from it. On the way:

- Values kept out of the HTML are filled in. A private TOML file (`secrets_file` in config.toml)
  maps a name to a value, such as `password = "..."`, and each `[password]` in the HTML becomes
  that value in the PDF only.
- What Claude wrote is printed as untrusted. A draft is shaped by advert text a stranger
  wrote. So everything after the page's <body> tag is read and written again with only what a list
  allows, or what stands in your own master CV (safe_html.py). A private value is filled in as text
  only, never in an attribute, unless your master CV holds the placeholder in that same attribute. And it
  is filled in only when a file of your own asks for it (`asked_for`).
- The page loads nothing: the fonts and images it names beside your master CV are embedded in it, and
  a Content Security Policy lets it run no script and load nothing at all, from anywhere.
  (Chromium's own switch for turning JavaScript off also stops headless printing, so the
  policy does that job.)
- The browser has no way to the network (OFFLINE), as a second wall. The policy covers what a
  page loads, and this covers every request the browser makes.
- The filled-in page exists only in a temporary folder readable by you alone, for as long as
  one print takes. Nothing is served, so no other user or program on the machine can ask for it.
  When a print is cut short, the next command removes the folder (scratch.py).

Chromium, Chrome, Edge or the copy Playwright downloads is used, whichever `browser` finds first.
Edge prints through Chromium's own options, which Microsoft does not document for it.
"""

from __future__ import annotations

import base64
import html
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

from . import files, pictures, safe_html, scratch, ui
from .common import Config

logger = logging.getLogger(__name__)

# Looked for by name on PATH, on Linux and macOS.
BROWSERS = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome")
# Where each browser's installer puts it on macOS, Chrome first. An app there is not on PATH.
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
# No way to the network for the browser that prints. Either half alone stopped every request when tried on
# 2026-12-22, by name and by IP address, this machine's own included: Debian's Chromium 156 and Playwright's
# Chrome for Testing 153, on Linux. Chrome and Edge take the same options, and were not tried.
OFFLINE = (
    "--host-resolver-rules=MAP * ~NOTFOUND",  # no name or address is found
    "--proxy-server=http://rolecrawl.invalid:9",  # a proxy that cannot exist (RFC 6761, .invalid)
    "--proxy-bypass-list=<-loopback>",  # for this machine's own addresses too, which skip a proxy otherwise
)
PLACEHOLDER = '<span class="todo">[{name}]</span>'


class RenderError(RuntimeError):
    """A PDF couldn't be made; the message says what to install or fix."""


class SlowError(RenderError):
    """The browser was stopped, as it took too long."""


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
# For the page's head alone, which is your master CV's (see `parts`): what runs code, loads a document or
# moves the page. What Claude wrote is never cleaned by pattern: safe_html.py does that.
DANGEROUS = re.compile(
    r"(?is)<(script|iframe|frame|frameset|object|embed|applet|portal|template|form)\b.*?(</\1\s*>|$)"
    r"|<(base|meta\b(?=[^>]*http-equiv)|link\b(?![^>]*rel=[\"']?stylesheet)|script|iframe|frame|object|embed|form)\b[^>]*>"
)
# An event attribute after a space, a slash or a closing quote: <svg/onload=...>, <img src="x"onerror=...>.
EVENTS = re.compile(r"(?i)(?<=[\s/\"'])on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)")
# An address in an attribute, quoted or not, to be read as a browser would before its scheme is checked.
ADDRESS = re.compile(r"(?i)\b(href|src|action|formaction|xlink:href)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)")
# A comment, which is kept, or a whole @import. An address in quotes or in brackets may hold a ";", as Google's do for
# more than one weight. One that is never closed ends with its line, so a mistake there takes nothing else along.
_COMMENT = r"/\*(?:(?!\*/|</style).)*+\*/"
_QUOTED = r""""[^"\r\n<]*+"?|'[^'\r\n<]*+'?"""
IMPORT = re.compile(
    rf"""(?is)({_COMMENT})|@import(?:{_COMMENT}|{_QUOTED}|\(\s*(?:{_QUOTED}|[^)\r\n<]*+)|[^;"'(<{{}}])*+;?"""
)
TITLE = re.compile(r"(?is)<title\b[^>]*>.*?</title\s*>")
FONTS = "rolecrawl-fonts/"  # how a page names a font that ships with rolecrawl, which stays the same on every computer
# What a page names in an attribute or its styles: to the closing quote when there is one, so a name may have spaces.
NAMED = re.compile(
    r"""(?i)\b(?:src|href)\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s"'>]+))"""
    r"""|url\(\s*(?:"([^"]+)"|'([^']+)'|&quot;(.+?)&quot;|([^"')\s]+))\s*\)"""
)
# An address that is no file beside your master CV: one with a scheme, a place in the page or a path from the root.
ELSEWHERE = re.compile(r"(?i)[a-z][a-z0-9+.-]*:|#|[/\\]")
# Up to and including the first real <body> tag: one in a comment, a style or a title is passed over.
TO_BODY = re.compile(
    r"(?is)\A(?:<!--.*?-->|<(style|title|script)\b.*?</\1\s*>|(?!<body\b).)*+"
    r"<body\b(?:\"[^\"]*\"|'[^']*'|[^'\">])*+>"
)
# The same for the <head> tag, which the policy goes after.
TO_HEAD = re.compile(r"(?is)\A((?:<!--.*?-->|(?!<head\b).)*+<head\b[^>]*>)")
# A page with no <body> tag: the elements of a head it starts with, each written so plainly that no browser
# could end it elsewhere. Claude's part comes after them, so anything less plain counts as Claude's.
_PLAIN = r"(?:\s+[a-z:-]+(?:=(?:\"[^\"<>]*\"|'[^'<>]*'|[^\s\"'<>=`]+))?)*+\s*/?>"
TO_CONTENT = re.compile(
    r"(?is)\A(?:\s+|<!doctype(?:\s+[\w./:-]+|\s+\"[^\"<>]*\")*+\s*>|<!--(?!-?>)(?:(?!--).)*+-->|</(?:html|head)\s*>"
    rf"|<(?:html|head){_PLAIN}|<meta(?![^>]*http-equiv){_PLAIN}|<title>[^<]*+</title>|<style{_PLAIN}[^<]*+</style>)*+"
)


# What a saved draft has between <body> and the first thing written for one role, which starts at a section, at the
# lines above a letter's greeting or at the letter.
TO_WRITTEN = re.compile(r"""(?is)\A(?:(?!<h2\b|<div class="(?:opening|letter)").)*+""")


def filled(text: str, values: dict[str, str]) -> str:
    """The HTML with each placeholder replaced by its value, escaped so a value can't add markup.

    It fills in a placeholder wherever it stands, so a page is cleaned for printing first (`safe_page`).
    """
    for name, value in values.items():
        safe = html.escape(value)
        text = text.replace(PLACEHOLDER.format(name=name), safe).replace(f"[{name}]", safe)
    return text


def parts(text: str) -> tuple[str, str]:
    """A saved draft as (its head, from your master CV; the rest, which holds what Claude wrote).

    The rest starts at the <body> tag, so it has your name and contact details too. A page is always written
    head first (draft.py), and Claude's part can hold no <body> tag, so nothing in it can move the split.
    """
    m = (TO_BODY.match(text) if re.search(r"(?i)<body\b", text) else None) or TO_CONTENT.match(text)
    end = m.end() if m else 0
    return text[:end], text[end:]


def clean_head(text: str) -> str:
    """Your master CV's head with anything that runs code, moves the page or reaches outside its folder taken out."""
    text = DANGEROUS.sub("", text)
    text = EVENTS.sub("", text)
    text = ADDRESS.sub(
        lambda m: f'{m.group(1)}="#"' if safe_html.runs(html.unescape(m.group(2).strip("\"'"))) else m.group(0), text
    )
    text = re.sub(r"(?i)url\(\s*[\"']?\s*(file|javascript):[^)]*\)", "none", text)
    return without_imports(text)


def without_imports(css: str) -> str:
    """Styles with each @import taken out, as printing is offline and reads no other style sheet."""
    return IMPORT.sub(lambda m: m[1] or "", css)


def safe_page(text: str, values: dict[str, str] | None = None, master: str = "") -> str:
    """A saved draft as it is printed: cleaned, with `values` filled in, and a policy that lets it load nothing.

    `master` is your master CV's HTML, whose own elements and attributes are kept as they are.
    """
    head, body = parts(text)
    # The title holds the employer's name, which the advert chose, and becomes the PDF's title.
    head = TITLE.sub(lambda m: m.group(0).replace("[", "&#91;"), clean_head(head))
    page = filled(head, values or {}) + filled(safe_html.cleaned(body, master, printing=True), values or {})
    # The encoding first, so no browser guesses one: the page is written as UTF-8 whatever its own head says.
    policy = f'<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{CSP}">'
    if TO_HEAD.match(head):
        return TO_HEAD.sub(lambda m: f"{m.group(1)}\n{policy}", page, count=1)
    return policy + "\n" + page


def cv_folder(cfg: Config) -> Path:
    """Where the fonts and images of a master CV are: beside it, unless `preview` prints another in its place."""
    return Path(cfg.get("cv_folder") or Path(cfg["master_cv_path"]).parent)


def master_html(cfg: Config) -> str:
    """Your master CV's HTML, or nothing when there is none to read."""
    path = cfg.get("master_cv_path")
    try:
        return files.read_text(Path(path), errors="replace") if path else ""
    except OSError:
        return ""


def yours(cfg: Config, page: str = "") -> str:
    """What a draft may have that no list allows: your master CV's HTML, and the logo and photo that you set.

    With `page`, a saved draft, also the images it has above its first section or its letter. They were your logo and
    photo when it was made, so it keeps them when the settings have named others since.
    """
    from .theme import images  # here, as theme imports this module

    if not (own := master_html(cfg)):
        return ""
    top = TO_WRITTEN.match(parts(page)[1])
    kept = [name_in(m) for m in NAMED.finditer(top[0] if top else "") if m[0].lower().startswith("src")]
    return own + images(cfg) + "".join(f'<img src="{html.escape(n)}">' for n in kept if not ELSEWHERE.match(n))


# The settings that hold your own words, and the prompts a draft is written from.
OWN_WORDS = ("candidate", "elevator_pitch", "personal_values", "personal_interests", "right_to_work")
PROMPTS = ("draft-letter", "draft-cv")
# Every line naming a placeholder that those prompts have shipped with, today's too (a test checks). A copy made from
# any version may have one, and the next change to a prompt must not make it look like a line of your own.
SHIPPED_EXAMPLES = (
    "   for the portfolio as [password], write [password] exactly so; never write a real one.",
    "   kept private as one word in square brackets, such as [password], write it exactly so:",
    "   CV has a value kept private as one word in square brackets, such as [password], write it",
    '  <span class="todo">[password]</span> exactly as it is if the master CV has one.',
    '  <span class="todo">[password]</span> exactly as it is: the real value is filled in when',
)


def asked_for(cfg: Config) -> set[str]:
    """The names in secrets_file that a file only you write asks for, as [name].

    Those files are your master CV, your writing_guides, OWN_WORDS in config.toml, and your own copies of
    PROMPTS. Never your evidence or a role's notes: text from an advert can reach those. A line that the
    shipped prompt has or had asks for nothing, as the shipped prompts name [password] as an example.
    """
    own = [safe_html.words(master_html(cfg)), *(str(cfg.get(name) or "") for name in OWN_WORDS)]
    evidence = Path(cfg.get("evidence_file") or "").expanduser()
    for guide in cfg.get("writing_guides") or []:
        path = Path(guide).expanduser()
        if path.is_file() and not (evidence.is_file() and path.samefile(evidence)):
            own.append(files.read_text(path, errors="replace"))
    for name in PROMPTS:
        mine, shipped = files.find(f"prompts/{name}.md"), files.SHIPPED / f"prompts/{name}.md"
        if mine != shipped:
            known = {*shipped.read_text(encoding="utf-8").split("\n"), *SHIPPED_EXAMPLES}
            lines = files.read_text(mine, errors="replace").split("\n")
            own += [line for line in lines if line not in known]
    text = "\n".join(own)
    return {name for name in secrets(cfg) if f"[{name}]" in text}


def fillable(cfg: Config) -> dict[str, str]:
    """The values that may be filled in: those of the names your own files ask for."""
    asked = asked_for(cfg)
    return {name: value for name, value in secrets(cfg).items() if name in asked}


def misplaced(page: Path, cfg: Config) -> list[str]:
    """The names your files ask for whose placeholder a draft holds in a link or another attribute."""
    _, body = parts(page.read_text(encoding="utf-8", errors="replace"))
    return sorted(safe_html.in_attributes(body, asked_for(cfg), master_html(cfg)))


def unasked(page: Path, cfg: Config) -> list[str]:
    """The names in secrets_file that a draft holds and none of your own files asks for."""
    _, body = parts(page.read_text(encoding="utf-8", errors="replace"))
    text = safe_html.words(body)
    return sorted(name for name in set(secrets(cfg)) - asked_for(cfg) if f"[{name}]" in text)


def _typed(m: re.Match[str]) -> str:
    """The one group of NAMED that matched."""
    return str(next(filter(None, m.groups())))


def name_in(m: re.Match[str]) -> str:
    """What a match of NAMED names, as a browser reads it: without the spaces around it, and "&amp;" as "&"."""
    return html.unescape(_typed(m)).strip()


def beside(root: Path, name: str) -> Path | None:
    """The font or image that a page names by relative path, or None when it is none under `root` of a known type.

    A name may have its spaces and accents written as in a web address: "Brand%20Sans.woff2".
    """
    if ELSEWHERE.match(name):
        return None
    if name.startswith(FONTS):
        root, name = files.SHIPPED / "templates" / "fonts", name.removeprefix(FONTS)
    root = root.resolve()  # rolecrawl's own folder too: a Python in /usr/lib64 reaches it through a link
    path = name.split("?")[0].split("#")[0]
    for spelling in dict.fromkeys((path, unquote(path))):
        found = (root / spelling).resolve()
        if found.suffix.lower() in MEDIA and found.is_relative_to(root) and found.is_file():
            return found
    return None


def embed(text: str, assets: Path | None, master: str) -> str:
    """The page with each font and image it names by relative path embedded as a data: URI.

    Only files under `assets` (the master CV's folder) of a known font or image type are
    embedded, so "../" or another kind of file can't be reached. And only those `master`, your
    master CV's HTML, names itself. Anything else stays a relative path, which the page's
    policy then refuses to load, and check_look.LeftOut names it.
    """
    if not assets:
        return text
    root = assets.resolve()
    yours = {name_in(m) for m in NAMED.finditer(master)}

    def inline(m: re.Match[str]) -> str:
        name = name_in(m)
        found = beside(root, name) if name in yours else None
        if not found:
            return m.group(0)
        data = f"data:{MEDIA[found.suffix.lower()]};base64,{base64.b64encode(found.read_bytes()).decode()}"
        return m.group(0).replace(_typed(m), data)

    return NAMED.sub(inline, text)


def to_pdf(source: Path, cfg: Config, limit: float = 120) -> Path:
    """Print one HTML file to a PDF beside it, in `limit` seconds at most. Returns the PDF's path."""
    from . import pdf_properties  # here, as it imports theme, which imports this module

    assets = cv_folder(cfg) if cfg.get("master_cv_path") else None
    pdf = source.with_suffix(".pdf")
    with scratch.folder(scratch.PRINT) as work:  # private (0700), gone on exit
        page = work / "page.html"
        # In a folder only you can read, for one print. It must be a file: a page passed on the
        # command line would be readable by every user on the machine, through the process list.
        text = source.read_text(encoding="utf-8")
        own = yours(cfg, text)
        # The head is your master CV's as it was when the draft was made, so what it names is yours too.
        shown = embed(safe_page(text, fillable(cfg), own), assets, own + parts(text)[0])
        files.write_text(page, pictures.without_metadata(shown))
        out = work / "page.pdf"
        cmd = [
            browser(),
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            *OFFLINE,
            f"--print-to-pdf={out}",
        ]
        env = dict(os.environ)
        # os.geteuid is Unix only: on Windows there is no root, so only the container files are asked.
        root = hasattr(os, "geteuid") and os.geteuid() == 0
        if root or Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
            # In a container the browser's own sandbox lacks the kernel features it needs, its home may be
            # missing or read-only, and /dev/shm is too small: the container is the boundary there, and the
            # page printed has been cleaned. On a desktop these same options make some builds hang, so they
            # are for containers only.
            cmd += [
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-crash-reporter",
                f"--user-data-dir={work / 'browser'}",
            ]
            env |= {"HOME": str(work), "XDG_CONFIG_HOME": f"{work}/config", "XDG_CACHE_HOME": f"{work}/cache"}
        try:
            # check=False: whether it worked is read from the PDF, which says more than the exit code.
            r = subprocess.run(
                [*cmd, page.as_uri()],
                capture_output=True,
                text=True,
                timeout=limit,
                check=False,
                env=env,
                encoding="utf-8",
                errors="replace",
            )
        except subprocess.TimeoutExpired:
            raise SlowError(
                f"the browser took longer than {limit:.0f} seconds to print {source.name} and was stopped"
            ) from None
        if not out.is_file() or out.stat().st_size == 0:
            last = f"The last it said: {end}" if (end := r.stderr.strip()[-200:]) else "It did not say why."
            raise RenderError(f"the browser made no PDF of {source.name}. Try again. {last}")
        if not pdf_properties.finish(out, str(cfg.get("applicant_name") or ""), pdf_properties.follows(text)):
            logger.debug("%s is as the browser made it: its properties could not be read", pdf.name)
        shutil.copyfile(out, pdf)
    return pdf
