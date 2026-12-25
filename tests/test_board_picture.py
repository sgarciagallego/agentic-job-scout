"""scripts/board_picture.py: the board it opens, and how it talks to Obsidian. No test starts Obsidian."""

from __future__ import annotations

import contextlib
import http.server
import importlib.util
import io
import json
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import files, names


def loaded() -> Any:
    """The script as a module, read afresh."""
    spec = importlib.util.spec_from_file_location("board_picture", files.ROOT / "scripts" / "board_picture.py")
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


board_picture = loaded()


def frame(text: bytes, last: bool = True) -> bytes:
    """What a server sends: a frame that is not masked, with its length in as few bytes as hold it."""
    size = bytes([len(text)]) if len(text) < 126 else struct.pack("!BH", 126, len(text))
    return bytes([0x81 if last else 0x01]) + size + text


class Obsidian:
    """Stands in for Obsidian at the other end of a connection: notes each call, and answers it with its own name."""

    def __init__(self, connection: socket.socket) -> None:
        self.asked: list[dict[str, Any]] = []
        self.greeting = b""
        self.connection = connection
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self) -> None:
        with self.connection, self.connection.makefile("rb") as read:
            while (line := read.readline()).strip():
                self.greeting += line
            self.connection.sendall(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")
            while head := read.read(2):
                size = head[1] & 0x7F
                if size == 126:
                    (size,) = struct.unpack("!H", read.read(2))
                mask, text = read.read(4), read.read(size)
                call = json.loads(bytes(b ^ mask[i % 4] for i, b in enumerate(text)))
                self.asked.append(call)
                self.connection.sendall(frame(b'{"method": "Page.somethingElse"}'))
                answer = json.dumps({"id": call["id"], "result": {"of": call["method"], "long": "x" * 300}}).encode()
                self.connection.sendall(frame(answer[:40], last=False) + frame(answer[40:]))


class TalkingToObsidian(unittest.TestCase):
    """The few lines of WebSocket it needs, against a server that sends events, long answers and answers in parts."""

    def setUp(self) -> None:
        ours, theirs = socket.socketpair()
        self.obsidian = Obsidian(theirs)
        self.page = board_picture.Page(ours, "/devtools/page/1")
        self.addCleanup(self.obsidian.thread.join, 5)
        self.addCleanup(ours.close)
        self.addCleanup(self.page.read.close)

    def test_each_call_gets_its_own_answer_whatever_comes_first(self) -> None:
        self.assertEqual(self.page.call("Page.one")["of"], "Page.one")
        self.assertEqual(self.page.call("Page.two", script="y" * 400)["of"], "Page.two")
        self.assertEqual([c["method"] for c in self.obsidian.asked], ["Page.one", "Page.two"])
        self.assertEqual(self.obsidian.asked[1]["params"], {"script": "y" * 400})
        self.assertTrue(self.obsidian.greeting.startswith(b"GET /devtools/page/1 HTTP/1.1\r\n"))

    def test_what_never_shows_stops_it_with_its_name(self) -> None:
        with mock.patch.object(board_picture.Page, "run", return_value=None), self.assertRaises(SystemExit) as stop:
            self.page.wait("false", "The board", seconds=0)
        self.assertIn("The board did not show", str(stop.exception))


class AnObsidianOfItsOwn(unittest.TestCase):
    """It never opens your vault, nor changes your Obsidian."""

    def test_what_it_starts_and_the_settings_it_starts_with_name_the_temporary_folder_alone(self) -> None:
        def start(command: list[str], **_: Any) -> mock.Mock:
            started.append(command)
            (option,) = [part for part in command if part.startswith("--user-data-dir=")]
            named.append(Path(option.partition("=")[2]))
            vaults = json.loads((named[0] / "obsidian.json").read_text(encoding="utf-8"))["vaults"]
            named.extend(Path(vault["path"]) for vault in vaults.values())
            return mock.Mock()

        started: list[list[str]] = []
        named: list[Path] = []
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(tempfile, "tempdir", tmp),
            mock.patch.object(sys, "argv", ["board_picture.py", "obsidian", "--output", str(Path(tmp) / "board.png")]),
            mock.patch.object(board_picture, "make_board") as make_board,
            mock.patch.object(board_picture, "connect"),
            mock.patch.object(board_picture, "take", return_value=b"a picture"),
            mock.patch.object(subprocess, "Popen", side_effect=start),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            board_picture.main()
        settings, vault = named  # the one vault its settings know
        self.assertEqual(vault, make_board.call_args.args[0])
        self.assertEqual(settings.parent, vault.parent)
        self.assertEqual(settings.parent.parent, Path(tmp))
        (command,) = started
        self.assertEqual(command[0], "obsidian")
        self.assertEqual([part for part in command[1:] if not part.startswith("--") or "file" in part], [])
        self.assertEqual([part for part in command if os.sep in part], [f"--user-data-dir={settings}"])

    def test_it_is_asked_for_its_pages_past_any_proxy(self) -> None:
        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                open_now = [
                    {"type": "page", "url": "app://obsidian.md/index.html", "id": "1"},
                    {"type": "worker", "url": "app://obsidian.md/worker.js", "id": "2"},
                ]
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(open_now).encode())

            def log_message(self, *_: Any) -> None:
                pass

        with http.server.HTTPServer(("127.0.0.1", 0), Answer) as server:
            thread = threading.Thread(target=server.handle_request, daemon=True)
            thread.start()
            nowhere = {"http_proxy": "http://127.0.0.1:1", "HTTP_PROXY": "http://127.0.0.1:1", "no_proxy": ""}
            with mock.patch.dict(os.environ, nowhere):
                found = loaded().pages(server.server_port)  # a proxy is looked up when it loads
            thread.join(5)
        self.assertEqual([page["id"] for page in found], ["1"])


class TheBoard(unittest.TestCase):
    """What is in the picture: the demo's board, as the tutorial leaves it."""

    def test_it_is_the_demo_s_with_the_card_the_tutorial_moves(self) -> None:
        no_browser = {"CHROME_PATH": "no browser"}  # the picture shows no PDF
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, no_browser):
            folder = Path(tmp) / "rolecrawl-demo"
            board_picture.make_board(folder)
            status = {
                p.parent.name.split(",")[0]: re.findall(r'(?m)^status: "(.+)"$', p.read_text(encoding="utf-8"))
                for p in folder.glob("Roles/*/Index.md")
            }
            base = (folder / "Tracker.base").read_text(encoding="utf-8")
        self.assertEqual(status["Larkwater Ferries"], [names.TO_DRAFT])
        self.assertEqual(status["Fennelbridge"], [names.READY_TO_APPLY])
        self.assertIn(f"columnWidth: {board_picture.COLUMN}\n", base)
        tutorial = (files.ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8")
        self.assertIn(f"Drag {board_picture.MOVED} from **{names.SHORTLISTED}** to **{names.TO_DRAFT}**", tutorial)

    def test_a_demo_that_writes_something_else_stops_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "Index.md"
            note.write_text("status: other\n", encoding="utf-8")
            with self.assertRaises(SystemExit) as stop:
                board_picture.change(note, "status: was", "status: now")
            self.assertEqual(note.read_text(encoding="utf-8"), "status: other\n")
        self.assertIn("Index.md does not have 'status: was' once", str(stop.exception))

    def test_the_readme_says_which_columns_have_cards(self) -> None:
        readme = (files.ROOT / "README.md").read_text(encoding="utf-8")
        found = re.search(r"!\[([^\]]+)\]\(docs/images/board\.png\)", readme)
        assert found, "the README does not show the board"
        for status in (names.SHORTLISTED, names.TO_DRAFT, names.READY_TO_APPLY):
            self.assertIn(status, board_picture.SHOWN)
            self.assertIn(status, found[1])


if __name__ == "__main__":
    unittest.main()
