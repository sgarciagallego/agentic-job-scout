#!/usr/bin/env python3
"""Take the pictures of the board and of a role's notes for the README and the guides: the demo's, in Obsidian.

  python3 scripts/board_picture.py /usr/bin/obsidian                      # the still one, board.png
  python3 scripts/board_picture.py /usr/bin/obsidian --moving             # the one that moves, board.gif, which needs ffmpeg
  python3 scripts/board_picture.py /usr/bin/obsidian --note Index         # where you say why you want a job, note-index.png
  python3 scripts/board_picture.py /usr/bin/obsidian --note Application   # what to read again, note-application.png

It runs `./rolecrawl demo` in a temporary folder and opens the board in an Obsidian with settings of its own there too.
So it never opens your vault, nor changes your Obsidian. The pictures are asked for over the DevTools protocol, which
every Electron app has. On Linux no window opens.

In the still one, one card is in To draft, as the tutorial leaves it. In the moving one the demo's jobs arrive, and one
is dragged there with the mouse, so Obsidian changes its note. Then the script writes the two statuses that a draft
writes, without the minutes between them, and shows the CV and the letter that the demo has for that job.

In a note, a line in rolecrawl's orange goes round what the guide speaks of. It is drawn over the page, so the note has
no such line itself.

The columns are as narrow as Obsidian's own Column width option lets them be read, because the README shrinks a wide
picture until nobody can.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, BinaryIO, NamedTuple, cast

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from rolecrawl import files, names  # noqa: E402 - src/ is added to the path first

PICTURE, MOVING = (ROOT / "docs" / "images" / name for name in ("board.png", "board.gif"))
SHOWN = names.STATUSES[names.STATUSES.index(names.SHORTLISTED) : names.STATUSES.index(names.READY_TO_APPLY) + 1]
MOVED = "Larkwater Ferries"  # the card the tutorial moves
DRAFTED = "Fennelbridge"  # the card the demo has a draft of
COLUMN = 250  # Obsidian's Column width goes from 200 to 500, and starts at 280
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # no proxy: it would not reach this computer
NOTES = {  # each note: whose it is, what the line goes round, and how much of the note to take, in pixels of the page
    "Index": ("Brindlecroft", '.metadata-property[data-property-key="motivation"]', 330),
    "Application": (DRAFTED, "table", 372),
}
NOTE_WIDTH = 760  # as wide as Obsidian lets a note's lines be, with a margin
HEIGHT, SCALE = 660, 2  # the window, in pixels of the page; two of the picture's for each, for a sharp screen
# From the first column of SHOWN to the last, in the page, or nothing until each is drawn with its cards.
FRAME = """(() => {
  const shown = %s, found = {};
  for (const c of document.querySelectorAll('.bases-kanban-column')) {
    const name = c.querySelector('.bases-group-value')?.innerText;
    if (shown.includes(name)) found[name] = c;
  }
  const count = c => Number(c.querySelector('.bases-kanban-column-count').innerText);
  if (!shown.every(n => found[n] && (count(found[n]) === 0 || found[n].querySelector('.jt-pill')))) return null;
  const a = found[shown[0]].getBoundingClientRect(), b = found[shown.at(-1)].getBoundingClientRect();
  return {x: a.left - 8, y: a.top - 8, width: b.right - a.left + 16, height: a.height + 16};
})()"""

# Where a card or a column is, or nothing until it is drawn.
CARD = """(() => {
  const found = [...document.querySelectorAll('.bases-kanban-card')].find(c => c.innerText.includes(%s));
  const r = found?.getBoundingClientRect();
  return r && {x: r.left, y: r.top, width: r.width, height: r.height};
})()"""
COLUMN_OF = """(() => {
  const named = c => c.querySelector('.bases-group-value')?.innerText === %s;
  const r = [...document.querySelectorAll('.bases-kanban-column')].find(named)?.getBoundingClientRect();
  return r && {x: r.left, y: r.top, width: r.width, height: r.height};
})()"""
COUNT = """(() => {
  const named = c => c.querySelector('.bases-group-value')?.innerText === %s;
  const c = [...document.querySelectorAll('.bases-kanban-column')].find(named);
  return c?.querySelector('.bases-kanban-column-count').innerText;
})()"""
# A window that nobody sees has no pointer, so the page draws one where the mouse is. It draws the line of words over
# the board too, and in the end the two documents, each as wide as its own page.
DRAWN = """(() => {
  const made = (id, css, html = '') => {
    let e = document.getElementById(id);
    if (!e) {
      e = document.body.appendChild(document.createElement('div'));
      e.id = id;
      e.style.cssText = 'position: fixed; pointer-events: none;' + css;
      e.innerHTML = html;
    }
    return e;
  };
  window.point = (x, y) => {
    const p = made('pointer', 'z-index: 99; width: 28px; height: 28px', '<svg viewBox="0 0 24 24"><path '
      + 'd="M5 2v17l4.6-4.4 3 7 3-1.3-3-6.8H19z" fill="#111" stroke="#fff" stroke-width="1.6"/></svg>');
    p.style.left = x - 5 + 'px';
    p.style.top = y - 2 + 'px';
  };
  window.say = (words, x, y, width, height) => {
    const line = made('words', `z-index: 98; left: ${x}px; top: ${y}px; width: ${width}px; height: ${height}px;`
      + `line-height: ${height}px; text-align: center; white-space: nowrap; background: #1f2328; color: #fff;`
      + 'border-radius: 10px; font-size: 24px; font-family: words, var(--font-interface)');
    line.innerHTML = `<style>#words b { font-family: strong, words, var(--font-interface); font-weight: 700 }
      #words i { font: 800 1em name, var(--font-interface); font-variation-settings: 'opsz' 14;
        letter-spacing: -0.0375em }</style><span>${words}</span>`;
    return line.lastChild.offsetWidth < width - 24;
  };
  window.font = async (family, weight, data) => {
    document.fonts.add(await new FontFace(family, `url(data:font/any;base64,${data})`, {weight}).load());
    return true;
  };
  window.paper = (page, name, x, y, width, height, shown) => {
    made('shade', 'z-index: 90; inset: 0; background: rgb(31 35 40 / 45%)');
    made('pointer').style.display = 'none';
    const p = made(name, `z-index: 91; top: ${y}px; width: ${width}px; height: ${height}px; background: #fff;`
      + 'overflow: hidden; border-radius: 4px; box-shadow: 0 6px 28px rgb(0 0 0 / 45%)');
    p.style.left = x + 60 * (1 - shown) + 'px';
    p.style.opacity = shown;
    if (!p.firstChild) {
      const f = p.appendChild(document.createElement('iframe')), wide = 210 / 25.4 * 96;
      f.scrolling = 'no';
      f.style.cssText = `border: 0; width: ${wide}px; height: 1123px; transform-origin: 0 0; padding: 14mm 16mm;`
        + `box-sizing: border-box; transform: scale(${width / wide})`;
      f.srcdoc = page;
    }
  };
  return true;
})()"""
# What the line says at each step, with a column's name in bold. The README's alt text tells the same story.
FOUND = f"rolecrawl reads the job boards, and the jobs that fit you are added into **{names.SHORTLISTED}**\u2026"
PICKED = f"The jobs you'd like to apply for are then moved into the **{names.TO_DRAFT}** column\u2026"
WRITING = "rolecrawl reads up on the company, and writes a CV and a cover letter"
READY = (
    f"A few minutes later, once your AI assistant has drafted documents, they will move to **{names.READY_TO_APPLY}**"
)
YOURS = "You read them, change what you like, and apply"
WORDS_HEIGHT = 56  # of that line, in pixels of the page
# The fonts of --fonts, in its order. The name is set as on docs/images/social-preview.svg.
FAMILIES = (("words", "400"), ("strong", "500"), ("name", "200 800"))


class Shot(NamedTuple):
    """One picture of the moving one, and for how many thousandths of a second it stands."""

    png: bytes
    stands: int


class Page:
    """Obsidian's window, over a WebSocket (RFC 6455): one call at a time, each answered by its number."""

    def __init__(self, connection: socket.socket, path: str) -> None:
        self.socket = connection
        self.read = cast(BinaryIO, connection.makefile("rb"))
        self.calls = 0
        key = base64.b64encode(os.urandom(16)).decode()
        self.socket.sendall(
            f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode()
        )
        while self.read.readline().strip():
            pass

    def _send(self, text: bytes) -> None:
        mask = os.urandom(4)
        size = bytes([0x80 | len(text)]) if len(text) < 126 else struct.pack("!BH", 0x80 | 126, len(text) & 0xFFFF)
        if len(text) > 0xFFFF:
            size = struct.pack("!BQ", 0x80 | 127, len(text))
        self.socket.sendall(b"\x81" + size + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(text)))

    def _receive(self) -> bytes:
        text, last = b"", False
        while not last:
            first, size = self.read.read(2)
            last = bool(first & 0x80)
            if size == 126:
                (size,) = struct.unpack("!H", self.read.read(2))
            elif size == 127:
                (size,) = struct.unpack("!Q", self.read.read(8))
            text += self.read.read(size)
        return text

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        """The result of one method of the protocol. What Obsidian says in between is passed over."""
        self.calls += 1
        self._send(json.dumps({"id": self.calls, "method": method, "params": params}).encode())
        while True:
            answer = json.loads(self._receive())
            if answer.get("id") == self.calls:
                return dict(answer.get("result", {}))

    def run(self, script: str) -> Any:
        """What a line of JavaScript in the page gives, once any promise is kept."""
        got = self.call("Runtime.evaluate", expression=script, awaitPromise=True, returnByValue=True)
        return got.get("result", {}).get("value")

    def wait(self, script: str, what: str, seconds: float = 30) -> Any:
        """The first true value the script gives, or a stop that says what never came."""
        end = time.monotonic() + seconds
        while not (got := self.run(script)):
            if time.monotonic() > end:
                sys.exit(f"{what} did not show within {seconds:.0f} seconds. No picture was taken.")
            time.sleep(0.5)
        return got


def make_board(folder: Path, moving: bool = False) -> None:
    """The demo's board in a new folder, its columns narrowed, with one card in the column where the picture has it."""
    subprocess.run(
        [sys.executable, ROOT / "rolecrawl", "demo", "--folder", folder], check=True, stdout=subprocess.DEVNULL
    )
    if moving:  # the job that the demo has drafted, as it was before
        change(card(folder, DRAFTED), f'status: "{names.READY_TO_APPLY}"', f'status: "{names.SHORTLISTED}"')
    else:
        change(card(folder, MOVED), f'status: "{names.SHORTLISTED}"', f'status: "{names.TO_DRAFT}"')
    change(folder / "Tracker.base", "  - type: kanban\n", f"  - type: kanban\n    columnWidth: {COLUMN}\n")


def card(folder: Path, company: str) -> Path:
    """The note behind the one card of a company."""
    (index,) = (folder / "Roles").glob(f"{company}*/Index.md")
    return index


def change(path: Path, was: str, now: str) -> None:
    """One change to a file of the demo, or a stop where the demo no longer writes what it was made for."""
    text = path.read_text(encoding="utf-8")
    if text.count(was) != 1:
        sys.exit(f"{path.name} does not have {was.strip()!r} once. Has the demo changed?")
    path.write_text(text.replace(was, now), encoding="utf-8")


def opened_with(program: Path, vault: Path, settings: Path) -> list[str]:
    """The command that opens one vault in an Obsidian of its own: `settings` is made for it, and names no other."""
    settings.mkdir()
    only = {"path": str(vault), "ts": int(time.time() * 1000), "open": True}
    (settings / "obsidian.json").write_text(json.dumps({"vaults": {"0123456789abcdef": only}}), encoding="utf-8")
    command = [str(program.expanduser()), f"--user-data-dir={settings}", "--remote-debugging-port=0"]
    return command + (["--ozone-platform=headless", "--disable-gpu"] if sys.platform == "linux" else [])


def pages(port: int) -> list[dict[str, Any]]:
    """What Obsidian has open, on this computer."""
    with OPENER.open(f"http://127.0.0.1:{port}/json", timeout=10) as answer:
        return [p for p in json.load(answer) if p["type"] == "page" and p["url"].startswith("app://")]


def connect(settings: Path, app: subprocess.Popen[bytes]) -> Page:
    """Obsidian's page, once it has one. It writes the port it chose to a file in its settings folder."""
    port = settings / "DevToolsActivePort"
    for _ in range(60):
        if app.poll() is not None:
            sys.exit(f"Obsidian stopped with exit code {app.returncode} before it opened the board.")
        if port.is_file() and (chosen := port.read_text(encoding="utf-8").split()):
            here = int(chosen[0])
            if found := pages(here):
                return Page(socket.create_connection(("127.0.0.1", here), 30), f"/devtools/page/{found[0]['id']}")
        time.sleep(1)
    sys.exit("Obsidian did not open the board within a minute.")


def as_html(words: str) -> str:
    """A line of words for the page: what is in bold there as here, and rolecrawl's name marked for its own font."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(words, quote=False)).replace(
        "rolecrawl", "<i>rolecrawl</i>"
    )


def encoded(font: Path) -> str:
    """A font file in base64, as the page takes it, or a stop that names the file."""
    try:
        return base64.b64encode(font.read_bytes()).decode()
    except OSError as e:
        sys.exit(f"{font} cannot be read: {e.strerror}.")


def open_board(page: Page) -> dict[str, float]:
    """Show the board, and give where the columns of SHOWN are in the page."""
    page.wait("Boolean(window.app?.workspace?.layoutReady)", "Obsidian's window")
    wide = (len(names.STATUSES) + 1) * (COLUMN + 8)  # room for every column, as Obsidian draws only those in view
    page.call("Emulation.setDeviceMetricsOverride", width=wide, height=HEIGHT, deviceScaleFactor=SCALE, mobile=False)
    page.run("app.changeTheme('moonstone'); app.workspace.leftSplit.collapse(); app.workspace.rightSplit.collapse()")
    page.run("app.workspace.openLinkText('Tracker.base', '').then(() => 1)")
    frame = FRAME % json.dumps(SHOWN)
    page.wait(frame, "The board")
    time.sleep(2)  # for the sidebars to slide away and the cards to settle
    return dict(page.wait(frame, "The board"))


def picture(page: Page, clip: dict[str, float], scale: float = 1) -> bytes:
    """What that part of the page looks like now, as a PNG."""
    return base64.b64decode(page.call("Page.captureScreenshot", format="png", clip=clip | {"scale": scale})["data"])


def take(page: Page) -> bytes:
    """The still picture: the columns of SHOWN and nothing round them."""
    return picture(page, open_board(page))


# The line round a part of the note, or nothing until the note is drawn. Then the part of the page to take.
MARKED = """(() => {
  const view = document.querySelector('.workspace-leaf.mod-active .markdown-preview-view');
  const headings = [...(view?.querySelectorAll('.metadata-properties-heading, h2') ?? [])];
  const part = view?.querySelector(%s), top = headings.find(h => h.getBoundingClientRect().height);
  if (!part || !top) return null;
  const r = part.getBoundingClientRect(), v = view.getBoundingClientRect(), line = document.createElement('div');
  Object.assign(line.style, {position: 'fixed', left: r.left - 8 + 'px', top: r.top - 5 + 'px', width: r.width + 16 + 'px',
    height: r.height + 10 + 'px', border: '3px solid #E04B00', borderRadius: '8px', zIndex: 99, pointerEvents: 'none'});
  document.body.append(line);
  return {x: v.left, y: top.getBoundingClientRect().top - 9, width: v.width - 12, height: %d};  // no scroll bar
})()"""


def take_note(page: Page, folder: Path, name: str) -> bytes:
    """One note of a role as Obsidian shows it, with a line round the part that a guide speaks of."""
    company, part, tall = NOTES[name]
    page.wait("Boolean(window.app?.workspace?.layoutReady)", "Obsidian's window")
    page.call(
        "Emulation.setDeviceMetricsOverride", width=NOTE_WIDTH, height=1000, deviceScaleFactor=SCALE, mobile=False
    )
    page.run("app.changeTheme('moonstone'); app.workspace.leftSplit.collapse(); app.workspace.rightSplit.collapse()")
    note = json.dumps(str((card(folder, company).parent / f"{name}.md").relative_to(folder)))
    page.run(f"app.workspace.openLinkText({note}, '', false, {{state: {{mode: 'preview'}}}}).then(() => 1)")
    page.wait(f"Boolean(document.querySelector('.markdown-preview-view {part}'))", f"The note {name}")
    time.sleep(2)  # for the sidebars to slide away and the note to settle
    return picture(page, dict(page.wait(MARKED % (json.dumps(part), tall), f"The note {name}")))


class Recording:
    """The moving picture: four jobs arrive, one is dragged to To draft, and its CV and letter come back."""

    def __init__(self, page: Page, board: Path, aside: Path, fonts: list[tuple[Path, str]]) -> None:
        self.page, self.index, self.aside, self.fonts = page, card(board, DRAFTED), aside, fonts
        self.shots: list[Shot] = []
        self.arriving = sorted(p.name for p in (board / "Roles").iterdir())
        aside.mkdir()
        for name in self.arriving:  # out of the board, until each arrives as a run writes it
            (board / "Roles" / name).rename(aside / name)

    def shot(self, stands: int) -> None:
        self.shots.append(Shot(picture(self.page, self.clip, 1 / SCALE), stands))

    def say(self, words: str) -> None:
        c = self.clip
        place = f"{c['x'] + 8}, {c['y'] + 6}, {c['width'] - 16}, {WORDS_HEIGHT - 6}"
        if self.page.run(f"say({json.dumps(as_html(words))}, {place})") is False:
            sys.exit(f"This line is too long for the picture: {words}")

    def mouse(self, kind: str, at: tuple[float, float], stands: int, held: bool = False) -> None:
        button = {"button": "left", "buttons": int(held), "clickCount": 1} if held or kind != "mouseMoved" else {}
        self.page.call("Input.dispatchMouseEvent", type=kind, x=at[0], y=at[1], **button)
        self.page.run(f"point({at[0]}, {at[1]})")
        self.shot(stands)

    def glide(self, start: tuple[float, float], end: tuple[float, float], steps: int, held: bool = False) -> None:
        for step in range(1, steps + 1):
            way = step / steps
            way = way * way * (3 - 2 * way)  # slow at both ends, as a hand is
            x, y = (a + (b - a) * way for a, b in zip(start, end, strict=True))
            self.mouse("mouseMoved", (x, y), 40, held)

    def in_column(self, company: str, status: str) -> dict[str, float]:
        """Where a company's card is, once it is in that column and the cards round it have settled."""
        there = f"(() => {{ const c = {CARD % json.dumps(company)}, s = {COLUMN_OF % json.dumps(status)}; "
        script = there + "return c && s && c.x > s.x && c.x < s.x + s.width && c })()"
        self.page.wait(script, f"{company} in {status}")
        time.sleep(1)
        return dict(self.page.wait(script, f"{company} in {status}"))

    def moved(self, status: str) -> dict[str, float]:
        """The card once its note has that status, written as a draft writes it."""
        text, changed = re.subn(
            r"(?m)^status:.*$", f'status: "{status}"', self.index.read_text(encoding="utf-8"), count=1
        )
        if not changed:
            sys.exit(f"{self.index.name} has no status. Has the demo changed?")
        self.index.write_text(text, encoding="utf-8")
        return self.in_column(DRAFTED, status)

    def record(self) -> list[Shot]:
        board = open_board(self.page)
        self.clip = board | {"y": board["y"] - WORDS_HEIGHT, "height": board["height"] + WORDS_HEIGHT}
        self.page.run(DRAWN)
        for (family, weight), (font, data) in zip(FAMILIES, self.fonts, strict=False):
            if not self.page.run(f"font('{family}', '{weight}', '{data}')"):
                sys.exit(f"{font} is not a font that Obsidian can read.")

        self.say(FOUND)
        self.shot(1400)
        roles = self.index.parent.parent
        for n, name in enumerate(self.arriving, 1):
            (self.aside / name).rename(roles / name)
            # By its count, as Obsidian draws only the cards that are in view
            self.page.wait(f"{COUNT % json.dumps(names.SHORTLISTED)} === '{n}'", f"Job {n} in {names.SHORTLISTED}")
            time.sleep(0.5)
            self.shot(450)
        self.shot(1300)

        self.say(PICKED)
        at = self.in_column(DRAFTED, names.SHORTLISTED)
        to = self.page.wait(COLUMN_OF % json.dumps(names.TO_DRAFT), "The column")
        grip, drop = (at["x"] + 120, at["y"] + 40), (to["x"] + 130, to["y"] + 95)
        rest = (grip[0] + 330, grip[1] - 170)
        self.mouse("mouseMoved", rest, 1700)
        self.glide(rest, grip, 12)
        self.mouse("mousePressed", grip, 250, held=True)
        self.glide(grip, drop, 20, held=True)
        self.mouse("mouseReleased", drop, 40)
        self.in_column(DRAFTED, names.TO_DRAFT)
        self.shot(1300)

        self.say(WRITING)
        self.moved(names.DRAFTING)
        self.shot(3000)
        self.say(READY)
        at = self.moved(names.READY_TO_APPLY)
        self.shot(4200)
        press = (at["x"] + 120, at["y"] + 30)
        self.glide(drop, press, 16)
        self.shot(300)
        self.open_documents()
        return self.shots

    def open_documents(self) -> None:
        """The CV, then the letter beside it: the two web pages that the demo's PDFs are printed from."""
        letter, cv = sorted(self.index.parent.glob("*.html"), key=lambda p: "Cover letter" not in p.name)
        self.say(YOURS)
        c, wide = self.clip, 780
        top, tall = c["y"] + WORDS_HEIGHT + 14, c["height"] - WORDS_HEIGHT - 14
        for page, name, x, stands in (
            (cv, "cv", c["x"] + 26, 2200),
            (letter, "letter", c["x"] + c["width"] - wide - 26, 5000),
        ):
            text = json.dumps(page.read_text(encoding="utf-8"))
            for shown in (0.0, 0.35, 0.7, 1.0):
                self.page.run(f"paper({text}, {json.dumps(name)}, {x}, {top}, {wide}, {tall}, {shown})")
                time.sleep(0.4)  # for the page inside to be drawn
                self.shot(60)
            self.shot(stands)


def as_gif(shots: list[Shot], ffmpeg: str, folder: Path) -> bytes:
    """The shots as one GIF that starts again at its end, in 256 colours chosen from all of them."""
    lines = []
    for n, shot in enumerate(shots):
        (folder / f"{n}.png").write_bytes(shot.png)
        lines += [f"file {n}.png", f"duration {shot.stands / 1000}"]
    (folder / "shots.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    colours = "split[a][b];[a]palettegen=stats_mode=full[p];[b][p]paletteuse=dither=none"
    made = folder / "board.gif"
    command = [ffmpeg, "-v", "error", "-f", "concat", "-i", str(folder / "shots.txt"), "-fps_mode", "passthrough"]
    command += ["-filter_complex", colours, "-loop", "0", "-final_delay", str(shots[-1].stands // 10), str(made)]
    subprocess.run(command, check=True)
    return made.read_bytes()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("obsidian", type=Path, help="the Obsidian program")
    ap.add_argument("--moving", action="store_true", help="record a card on its way to Ready to apply, as a GIF")
    ap.add_argument("--note", choices=NOTES, help="take this note of a role instead, for the guides")
    ap.add_argument(
        "--fonts", type=Path, nargs=3, default=[], metavar=("WORDS", "BOLD", "NAME"),
        help="font files for the words over the moving one (default: Obsidian's own font)",
    )  # fmt: skip
    ap.add_argument("--output", type=Path, help="where the picture goes (default: docs/images)")
    args = ap.parse_args()
    ffmpeg = files.program_path("ffmpeg") or ""
    if args.moving and not ffmpeg:
        sys.exit("The moving picture needs ffmpeg, which is not installed.")
    fonts = [(font, encoded(font)) for font in args.fonts]
    note = PICTURE.with_name(f"note-{args.note}.png".lower()) if args.note else PICTURE
    output = args.output or (MOVING if args.moving else note)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        board, settings = Path(tmp) / "rolecrawl-demo", Path(tmp) / "obsidian"
        make_board(board, args.moving)
        aside = Path(tmp) / "arriving"
        command = opened_with(args.obsidian, board, settings)
        app = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            page = connect(settings, app)
            if args.moving:
                taken = as_gif(Recording(page, board, aside, fonts).record(), ffmpeg, Path(tmp))
            else:
                taken = take_note(page, board, args.note) if args.note else take(page)
        finally:
            app.terminate()
            try:
                app.wait(20)
            except subprocess.TimeoutExpired:
                app.kill()
    output.write_bytes(taken)
    print(output)


if __name__ == "__main__":
    main()
