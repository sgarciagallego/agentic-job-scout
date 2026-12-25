#!/usr/bin/env python3
"""Take the README's picture of the board: the demo's, in Obsidian.

  python3 scripts/board_picture.py /usr/bin/obsidian

It runs `./rolecrawl demo` in a temporary folder, moves one card to To draft as the tutorial does, and opens the board
in an Obsidian with settings of its own there too. So it never opens your vault, nor changes your Obsidian. The picture
is asked for over the DevTools protocol, which every Electron app has. On Linux no window opens.

The columns are as narrow as Obsidian's own Column width option lets them be read, because the README shrinks a wide
picture until nobody can.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, BinaryIO, cast

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from rolecrawl import names  # noqa: E402 - src/ is added to the path first

PICTURE = ROOT / "docs" / "images" / "board.png"
SHOWN = names.STATUSES[names.STATUSES.index(names.SHORTLISTED) : names.STATUSES.index(names.READY_TO_APPLY) + 1]
MOVED = "Larkwater Ferries"  # the card the tutorial moves
COLUMN = 250  # Obsidian's Column width goes from 200 to 500, and starts at 280
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # no proxy: it would not reach this computer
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
        size = struct.pack("!BH", 0x80 | 126, len(text)) if len(text) > 125 else bytes([0x80 | len(text)])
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


def make_board(folder: Path) -> None:
    """The demo's board in a new folder, with one card moved and its columns narrowed."""
    subprocess.run(
        [sys.executable, ROOT / "rolecrawl", "demo", "--folder", folder], check=True, stdout=subprocess.DEVNULL
    )
    (card,) = (folder / "Roles").glob(f"{MOVED}*/Index.md")
    change(card, f'status: "{names.SHORTLISTED}"', f'status: "{names.TO_DRAFT}"')
    change(folder / "Tracker.base", "  - type: kanban\n", f"  - type: kanban\n    columnWidth: {COLUMN}\n")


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


def take(page: Page) -> bytes:
    """The picture, as a PNG: the columns of SHOWN and nothing round them."""
    page.wait("Boolean(window.app?.workspace?.layoutReady)", "Obsidian's window")
    wide = (len(names.STATUSES) + 1) * (COLUMN + 8)  # room for every column, as Obsidian draws only those in view
    page.call("Emulation.setDeviceMetricsOverride", width=wide, height=HEIGHT, deviceScaleFactor=SCALE, mobile=False)
    page.run("app.changeTheme('moonstone'); app.workspace.leftSplit.collapse(); app.workspace.rightSplit.collapse()")
    page.run("app.workspace.openLinkText('Tracker.base', '').then(() => 1)")
    frame = FRAME % json.dumps(SHOWN)
    page.wait(frame, "The board")
    time.sleep(2)  # for the sidebars to slide away and the cards to settle
    clip = page.wait(frame, "The board") | {"scale": 1}
    return base64.b64decode(page.call("Page.captureScreenshot", format="png", clip=clip)["data"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("obsidian", type=Path, help="the Obsidian program")
    ap.add_argument("--output", type=Path, default=PICTURE, help="where the picture goes (default: docs/images)")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        board, settings = Path(tmp) / "rolecrawl-demo", Path(tmp) / "obsidian"
        make_board(board)
        command = opened_with(args.obsidian, board, settings)
        app = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            picture = take(connect(settings, app))
        finally:
            app.terminate()
            try:
                app.wait(20)
            except subprocess.TimeoutExpired:
                app.kill()
    args.output.write_bytes(picture)
    print(args.output)


if __name__ == "__main__":
    main()
