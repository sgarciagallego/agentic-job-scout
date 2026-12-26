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

from .support import LocalServer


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
                elif size == 127:
                    (size,) = struct.unpack("!Q", read.read(8))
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
        self.page.call("Page.three", font="z" * 70_000)
        self.assertEqual(self.obsidian.asked[2]["params"], {"font": "z" * 70_000})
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

        with LocalServer(("127.0.0.1", 0), Answer) as server:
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
        self.assertIn(f"Drag {board_picture.MOVED} from **{names.SHORTLISTED}** into **{names.TO_DRAFT}**", tutorial)

    def test_the_moving_one_starts_with_the_demo_s_drafted_job_shortlisted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"CHROME_PATH": "no browser"}):
            folder = Path(tmp) / "rolecrawl-demo"
            board_picture.make_board(folder, moving=True)
            index = board_picture.card(folder, board_picture.DRAFTED).read_text(encoding="utf-8")
            others = board_picture.card(folder, board_picture.MOVED).read_text(encoding="utf-8")
        for note in (index, others):
            self.assertIn(f'status: "{names.SHORTLISTED}"', note)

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
        found = re.search(r'<img src="docs/images/board\.gif" alt="([^"]+)"', readme)
        assert found, "the README does not show the board"
        for status in (names.SHORTLISTED, names.TO_DRAFT, names.DRAFTING, names.READY_TO_APPLY):
            self.assertIn(status, board_picture.SHOWN)
            self.assertIn(status, found[1])
        self.assertIn('href="docs/images/board.png"', readme)  # the still one, for who wants nothing to move


class ANote(unittest.TestCase):
    """The pictures of a role's notes, which the guides show: which note is opened, and which part is marked."""

    def taken(self, name: str) -> tuple[mock.Mock, bytes]:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "rolecrawl-demo"
            with mock.patch.dict(os.environ, {"CHROME_PATH": "no browser"}):
                board_picture.make_board(folder)
            page = mock.Mock()
            page.wait.return_value = {"x": 0, "y": 40, "width": 748, "height": 330}
            page.call.return_value = {"data": "cGljdHVyZQ=="}
            with mock.patch.object(board_picture.time, "sleep"):
                return page, board_picture.take_note(page, folder, name)

    def test_each_opens_a_note_that_the_demo_has_and_marks_a_part_of_it(self) -> None:
        for name, (company, part, _) in board_picture.NOTES.items():
            with self.subTest(name):
                page, picture = self.taken(name)
                self.assertEqual(picture, b"picture")
                scripts = " ".join(str(call.args[0]) for call in (*page.run.call_args_list, *page.wait.call_args_list))
                self.assertRegex(scripts, rf"openLinkText\(\"Roles/{company}[^\"]*/{name}\.md\"")
                self.assertIn(json.dumps(part), scripts)

    def test_what_is_marked_is_empty_in_the_demo_or_has_the_links_that_the_guide_speaks_of(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"CHROME_PATH": "no browser"}):
            folder = Path(tmp) / "rolecrawl-demo"
            board_picture.make_board(folder)
            index = board_picture.card(folder, board_picture.NOTES["Index"][0]).read_text(encoding="utf-8")
            drafted = board_picture.card(folder, board_picture.NOTES["Application"][0]).with_name("Application.md")
            application = drafted.read_text(encoding="utf-8")
        self.assertRegex(index, r'(?m)^motivation:\s*(?:"")?$')
        self.assertIn("|Edit]]", application.replace("\\|", "|"))

    def test_it_goes_beside_the_picture_of_the_board_unless_told_where(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(board_picture, "PICTURE", Path(tmp) / "board.png"),
            mock.patch.object(sys, "argv", ["board_picture.py", "obsidian", "--note", "Index"]),
            mock.patch.object(board_picture, "make_board"),
            mock.patch.object(board_picture, "connect"),
            mock.patch.object(board_picture, "take_note", return_value=b"a picture"),
            mock.patch.object(subprocess, "Popen"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            board_picture.main()
            self.assertEqual((Path(tmp) / "note-index.png").read_bytes(), b"a picture")


class Board:
    """Stands in for Obsidian with the board open: a card is where its note says, and a drag that ends in a column
    writes that column's status, when it began on the card and the left button was held on the way."""

    WIDTH = 250

    def __init__(self, folder: Path) -> None:
        self.roles = folder / "Roles"
        self.index = self.roles / "Fennelbridge, Designer" / "Index.md"
        for name in ("Brindlecroft, Writer", "Fennelbridge, Designer"):
            (folder / "Roles" / name).mkdir(parents=True)
            (folder / "Roles" / name / "Index.md").write_text(self.note(names.SHORTLISTED), encoding="utf-8")
        (self.index.parent / "Robin - Cover letter (Fennelbridge).html").write_text("Hi Femke,", encoding="utf-8")
        (self.index.parent / "Robin - Fennelbridge.html").write_text("Nine years", encoding="utf-8")
        self.held = 0  # moves with the button down, or none when the card was not gripped
        self.gripped = False
        self.drawn: list[str] = []  # what the page shows over the board, in no picture yet
        self.story: list[str] = []
        self.fonts: list[str] = []
        self.refused = ""  # what the page says no to: a line of words with no room, or a font it cannot read

    def note(self, status: str) -> str:
        return f'---\nstatus: "{status}"\nskills: "High"\n---\n'

    def column(self, status: str) -> dict[str, float]:
        return {"x": 100.0 + self.WIDTH * names.STATUSES.index(status), "y": 100, "width": 240, "height": 500}

    def card(self) -> dict[str, float]:
        (status,) = re.findall(r'(?m)^status: "(.+)"$', self.index.read_text(encoding="utf-8"))
        return {"x": self.column(status)["x"] + 8, "y": 400, "width": 220, "height": 300}

    @staticmethod
    def inside(at: dict[str, Any], box: dict[str, float]) -> bool:
        across = box["x"] < at["x"] < box["x"] + box["width"]
        return bool(across and box["y"] < at["y"] < box["y"] + box["height"])

    def call(self, method: str, **params: Any) -> dict[str, str]:
        if params.get("type") == "mousePressed":
            self.gripped = params["button"] == "left" and self.inside(params, self.card())
        if params.get("type") == "mouseMoved" and self.gripped:
            self.held += params.get("buttons") == 1
        if params.get("type") == "mouseReleased" and self.held > 5:
            for status in names.STATUSES:
                if self.inside(params, self.column(status)):
                    self.index.write_text(self.note(status), encoding="utf-8")
        if method == "Page.captureScreenshot":
            jobs = f"{len(list(self.roles.iterdir()))} jobs"
            where = names.STATUSES[round((self.card()["x"] - 108) / self.WIDTH)] if self.index.is_file() else ""
            for what in (*self.drawn, jobs, where):
                self.tell(what)
            self.drawn.clear()
        return {"data": "cGljdHVyZQ=="}

    def run(self, script: str) -> bool:
        if script.startswith("font("):
            self.fonts.append(script[6 : script.index("'", 6)])
        if script.startswith("say("):
            self.drawn.append(json.loads(script[4 : script.index('"', 5) + 1]))
        if script.startswith("paper("):
            self.drawn.append("the letter" if "Hi Femke," in script else "the CV")
        return script[: script.index("(")] not in self.refused if "(" in script else True

    def tell(self, what: str) -> None:
        if what and what not in self.story:
            self.story.append(what)

    def wait(self, script: str, what: str) -> Any:
        if "bases-kanban-column-count" in script:
            if f"=== '{len(list(self.roles.iterdir()))}'" not in script:
                raise SystemExit(f"{what} did not show")
            return True
        if "bases-kanban-card" not in script:
            (named,) = [status for status in names.STATUSES if f"=== {json.dumps(status)}" in script]
            return self.column(named)
        card, asked = self.card(), what.rpartition(" in ")[2]
        if not self.inside({"x": card["x"], "y": 101}, self.column(asked)):
            raise SystemExit(f"{what} did not show")
        return card


class Moving(unittest.TestCase):
    """The recording: a drag with the mouse, the statuses that a draft writes, and what it wrote."""

    def recorded(self, grip: float = 0, refused: str = "") -> tuple[Board, list[Any]]:
        """The story that the pictures tell. `grip` makes the card narrower than the script takes it to be."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        board = Board(Path(tmp.name) / "demo")
        board.refused = refused
        fonts = [(Path(name), "YSBmb250") for name in ("words.woff2", "bold.woff2", "name.ttf")]
        page = mock.Mock(call=board.call, run=board.run, wait=board.wait)
        card = board.card
        with (
            mock.patch.object(board_picture.time, "sleep"),
            mock.patch.object(
                board_picture, "open_board", return_value={"x": 90, "y": 90, "width": 1298, "height": 534}
            ),
            mock.patch.object(board, "card", lambda: card() | {"width": grip or 220}),
        ):
            shots = board_picture.Recording(page, Path(tmp.name) / "demo", Path(tmp.name) / "aside", fonts).record()
        return board, shots

    def test_it_shows_a_card_dragged_drafted_and_what_came_back(self) -> None:
        board, shots = self.recorded()
        found, picked, writing, ready, yours = map(
            board_picture.as_html,
            (
                board_picture.FOUND,
                board_picture.PICKED,
                board_picture.WRITING,
                board_picture.READY,
                board_picture.YOURS,
            ),
        )
        told = [found, "0 jobs", "1 jobs", "2 jobs", names.SHORTLISTED, picked, names.TO_DRAFT]
        told += [writing, names.DRAFTING, ready, names.READY_TO_APPLY, yours, "the CV", "the letter"]
        self.assertEqual(board.story, told)
        self.assertEqual(board.fonts, ["words", "strong", "name"])
        self.assertIn('\nskills: "High"\n', board.index.read_text(encoding="utf-8"))
        self.assertEqual({shot.png for shot in shots}, {b"picture"})
        self.assertLess(sum(shot.stands for shot in shots), 30_000)

    def test_a_line_has_its_columns_in_bold_and_the_name_in_a_font_of_its_own(self) -> None:
        self.assertEqual(
            board_picture.as_html("rolecrawl & you'd move it to **To draft**\u2026"),
            "<i>rolecrawl</i> &amp; you'd move it to <b>To draft</b>\u2026",
        )
        for line, status in (
            (board_picture.FOUND, names.SHORTLISTED),
            (board_picture.PICKED, names.TO_DRAFT),
            (board_picture.READY, names.READY_TO_APPLY),
        ):
            self.assertIn(f"**{status}**", line)

    def test_a_line_with_no_room_stops_it(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.recorded(refused="say")
        self.assertIn("too long for the picture", str(stop.exception))

    def test_a_file_that_is_no_font_stops_it(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.recorded(refused="font")
        self.assertEqual(str(stop.exception), "words.woff2 is not a font that Obsidian can read.")

    def test_a_font_that_is_not_there_stops_it_before_it_opens_anything(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(files, "program_path", return_value="/usr/bin/ffmpeg"),
            mock.patch.object(board_picture, "make_board") as make_board,
            mock.patch.object(subprocess, "Popen") as opened,
            self.assertRaises(SystemExit) as stop,
        ):
            gone = str(Path(tmp) / "gone.woff2")
            with mock.patch.object(sys, "argv", ["board_picture.py", "obsidian", "--moving", "--fonts", *[gone] * 3]):
                board_picture.main()
        self.assertIn(f"{gone} cannot be read", str(stop.exception))
        make_board.assert_not_called()
        opened.assert_not_called()

    def test_a_drag_that_misses_the_card_stops_it(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.recorded(grip=50)
        self.assertIn(f"Fennelbridge in {names.TO_DRAFT}", str(stop.exception))

    def test_asked_to_move_it_records_the_board_made_for_that_beside_the_still_one(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(tempfile, "tempdir", tmp),
            mock.patch.object(sys, "argv", ["board_picture.py", "obsidian", "--moving"]),
            mock.patch.object(files, "program_path", return_value="/usr/bin/ffmpeg"),
            mock.patch.object(board_picture, "MOVING", Path(tmp) / "board.gif"),
            mock.patch.object(board_picture, "PICTURE", Path(tmp) / "board.png"),
            mock.patch.object(board_picture, "make_board") as make_board,
            mock.patch.object(board_picture, "connect"),
            mock.patch.object(board_picture, "Recording"),
            mock.patch.object(board_picture, "as_gif", return_value=b"a recording"),
            mock.patch.object(subprocess, "Popen"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            board_picture.main()
            self.assertEqual((Path(tmp) / "board.gif").read_bytes(), b"a recording")
            self.assertFalse((Path(tmp) / "board.png").exists())
        self.assertIs(make_board.call_args.args[1], True)

    def test_ffmpeg_is_given_each_shot_with_how_long_it_stands(self) -> None:
        def run(command: list[str], **_: Any) -> None:
            Path(command[-1]).write_bytes(b"GIF89a")
            commands.append(command)

        commands: list[list[str]] = []
        shots = [board_picture.Shot(b"one", 40), board_picture.Shot(b"two", 4000)]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(subprocess, "run", side_effect=run):
            self.assertEqual(board_picture.as_gif(shots, "/usr/bin/ffmpeg", Path(tmp)), b"GIF89a")
            listed = (Path(tmp) / "shots.txt").read_text(encoding="utf-8")
            self.assertEqual((Path(tmp) / "1.png").read_bytes(), b"two")
        self.assertEqual(listed, "file 0.png\nduration 0.04\nfile 1.png\nduration 4.0\n")
        self.assertEqual(commands[0][commands[0].index("-final_delay") + 1], "400")

    def test_without_ffmpeg_it_says_so_before_it_opens_anything(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["board_picture.py", "obsidian", "--moving"]),
            mock.patch.object(files, "program_path", return_value=None),
            mock.patch.object(board_picture, "make_board") as make_board,
            self.assertRaises(SystemExit) as stop,
        ):
            board_picture.main()
        self.assertIn("needs ffmpeg", str(stop.exception))
        make_board.assert_not_called()


if __name__ == "__main__":
    unittest.main()
