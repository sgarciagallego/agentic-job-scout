"""What the test modules share: the golden cases, the test settings, a listing to start from and the watcher's boards.

The golden cases in tests/golden.json are real adverts with known answers. Add one whenever
the pipeline gets a role wrong: copy the listing from ~/.cache/rolecrawl/listings/<date>_listings.json
and set expect_gate ("pass" or "drop") and expect_review ("include", "exclude" or null).
"""

from __future__ import annotations

import ast
import contextlib
import errno
import hashlib
import http.client
import http.server
import io
import ipaddress
import json
import logging
import math
import os
import re
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import traceback
import unittest
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import Future, wait
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import (
    ai,
    ai_http,
    ai_program,
    ats_workday,
    binned,
    cards,
    connections,
    draft,
    files,
    layout,
    llm,
    notify,
    one_advert,
    pace,
    publish,
    render,
    research,
    roles,
    saved_files,
    sources,
    systems,
    undo,
    watch,
    web,
    work_marks,
)
from rolecrawl import ats as platforms
from rolecrawl.index_note import Role
from rolecrawl.listings import Job
from rolecrawl.settings_file import config
from rolecrawl.status import System, status_lines, waits

GOLDEN = json.loads((Path(__file__).parent / "golden.json").read_text(encoding="utf-8"))


TEST_CONFIG = Path(__file__).parent / "config.toml"

# The fictional user's evidence file, which the golden review cases are judged against.
EVIDENCE = Path(__file__).parent / "evidence.md"


EXAMPLE = files.SHIPPED / "config.example.toml"

# What the system says when it starts neither the watcher nor a run.
NOTHING_SET_UP = System(watcher=False, cron=[])


def made_up_ai(**fields: Any) -> contextlib.AbstractContextManager[Any]:
    """An AI in the table that does not exist, for what only an AI with other needs than the real ones would show."""
    row = {"name": "robin", "label": "Robin", "adapter": "ai_robin", "pick": "robin-2", "models_start": ("robin-",)}
    made = ai.Provider(**(row | fields))
    return mock.patch.dict(ai.PROVIDERS, {made.name: made})


def posix_only(why: str) -> Callable[[Any], Any]:
    """Skip a test on Windows, saying what about it is Linux and macOS only (decision 0012)."""
    return unittest.skipIf(sys.platform == "win32", f"Linux and macOS only (decision 0012): {why}")


def windows_only(why: str) -> Callable[[Any], Any]:
    """Run a test on Windows alone, saying what only Windows does (decision 0012)."""
    return unittest.skipUnless(sys.platform == "win32", f"Windows only (decision 0012): {why}")


# What GitHub sets on a runner it hosts, read as the one sign a test may change the machine's own state, such as
# registering a real task: GitHub's runners are destroyed after each job. Its "Variables reference": CI is "Always set
# to `true`", GITHUB_ACTIONS is "Always set to `true` when GitHub Actions is running the workflow", RUNNER_ENVIRONMENT
# is "github-hosted for GitHub-hosted runners", and a workflow "can't overwrite" the GITHUB_* and RUNNER_* ones.
GITHUB_HOSTED = {"CI": "true", "GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}


def not_a_github_windows_runner(env: Mapping[str, str], platform: str) -> str:
    """Why this is not a Windows runner GitHub hosts, or "" when it is: every variable must say so, and the system."""
    if platform != "win32":
        return f"this is {platform}, not Windows"
    wanted = {**GITHUB_HOSTED, "RUNNER_OS": "Windows"}
    wrong = [f"{name} is {env.get(name)!r}, not {value!r}" for name, value in wanted.items() if env.get(name) != value]
    return "; ".join(wrong)


def github_windows_runner_only(why: str) -> Callable[[Any], Any]:
    """Run a test only on a Windows runner GitHub hosts and throws away after the job: never on a person's machine,
    nor on a self-hosted runner, which someone keeps."""
    refused = not_a_github_windows_runner(os.environ, sys.platform)
    return unittest.skipIf(
        bool(refused), f"only on a GitHub-hosted Windows runner (decision 0012): {why}. Here {refused}"
    )


def browser_or_skip(test: unittest.TestCase) -> str:
    """The browser that prints on this machine, or skip the test, saying why it cannot print here."""
    try:
        found = render.browser()
    except render.RenderError:
        test.skipTest("needs Chrome, Chromium or Edge")
    # Ubuntu 24.04, GitHub's Linux runner included, stops a browser with no AppArmor profile of its own from
    # making its sandbox, and the browser aborts. A packaged Chrome or Chromium brings its profile, so this
    # is the machine's set-up, not rolecrawl's printing.
    userns = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")
    if sys.platform == "linux" and userns.is_file() and userns.read_text(encoding="utf-8").strip() == "1":
        test.skipTest("this Linux restricts the browser's sandbox (apparmor_restrict_unprivileged_userns)")
    return found


# The top of the file system this test runs on: / on Linux and macOS, the drive, such as C:, on Windows. A path under
# it is absolute on every system, where "/srv/x" has no drive and so is not absolute on Windows.
TOP = Path(Path.cwd().anchor)


# Every variable that moves one of rolecrawl's folders, cleared for a test that sets its own.
FOLDER_VARIABLES = (
    "ROLECRAWL_HOME",
    "XDG_CONFIG_HOME",
    "XDG_DATA_HOME",
    "XDG_STATE_HOME",
    "XDG_CACHE_HOME",
    "APPDATA",
    "LOCALAPPDATA",
)


@contextlib.contextmanager
def on_system(platform: str, **variables: str) -> Iterator[None]:
    """sys.platform as `platform`, with only `variables` of FOLDER_VARIABLES set."""
    env = {k: v for k, v in os.environ.items() if k not in FOLDER_VARIABLES} | variables
    with mock.patch.object(sys, "platform", platform), mock.patch.dict(os.environ, env, clear=True):
        yield


def _away_from_home(cfg: dict[str, Any]) -> dict[str, Any]:
    """The test settings with every path under your home folder moved into the tests' temporary folder.

    tests/config.toml names folders such as ~/Notes, as a real config does. Nothing in a test may
    read or write there, so a test that forgets to point a path somewhere of its own still can't.
    """
    home, away = str(Path.home()), str(Path(os.environ["XDG_DATA_HOME"]).parent / "home")
    out: dict[str, Any] = {}
    for k, v in cfg.items():
        if isinstance(v, Path) and str(v).startswith(home):
            out[k] = Path(away + str(v)[len(home) :])
        elif isinstance(v, str) and v.startswith(home):
            out[k] = away + v[len(home) :]
        else:
            out[k] = v
    return out


CFG = _away_from_home(config())
# The vault as init makes it, with an empty Roles/. One that is not there stops every command that writes in it.
Path(CFG["roles_dir"]).mkdir(parents=True, exist_ok=True)


def listing(**overrides: object) -> dict[str, Any]:
    base = {
        "src": "ashby",
        "co": "Acme",
        "title": "Frontend Engineer",
        "loc": "United Kingdom (Remote)",
        "date": "",
        "url": "https://example.com/1",
        "pay": "",
        "employment": "FullTime",
        "text": "We use React and TypeScript. Fully remote within the UK.",
    }
    return base | overrides


def without_package(name: str) -> str:
    """A dotted name as the scans write it, with rolecrawl's own modules by their name alone: "ai.ask"."""
    return name.lstrip(".").removeprefix("rolecrawl.")


def imported(tree: ast.AST) -> dict[str, str]:
    """What each name that a module imports stands for, as `without_package` writes it.

    `from .ai import ask as go` gives {"go": "ai.ask"}, and `import subprocess as sp` gives {"sp": "subprocess"}.
    """
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:  # without "as", `import a.b` gives the name a
                found[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            found |= {a.asname or a.name: without_package(f"{node.module or ''}.{a.name}") for a in node.names}
    return found


def origin(node: ast.AST, names: Mapping[str, str]) -> str:
    """The dotted name that a name or an attribute stands for, given what the module imports."""
    first, dot, rest = ast.unparse(node).partition(".")
    return without_package(names.get(first, first) + dot + rest)


def index_note(**props: str) -> str:
    """An Index note as publish.write_note lays it out, every property in order, each line as `props` gives it.

    A value is the text after "key:", so a test can hold what the pipeline writes (JSON-quoted) or what
    you may type in Obsidian (single-quoted, bare, or a list on the lines below).
    """
    keys = [
        "company", "role", "advert", "source", "location", "employment",
        "pay_min", "pay_max", "pay_basis", "pay_advertised",
        "skills", "values", "confidence", "years_asked", "needs_check", "research",
        "status", "listing", "found", "posted", "closes", "applied", "advert_changed",
        "follow_up", "contact", "referral", "why_not", "tags",
    ]  # fmt: skip
    lines = ["---", *(f"{k}:{props[k]}" if props.get(k) else f"{k}:" for k in keys), "---", ""]
    return "\n".join([*lines, f"# {props['heading']}", "", "## My notes", "", ""])


# The fictional vault the tests of every reader of the tracker share: roles in Roles/ and Archive/, a
# company with a quote and a backslash, a title with a comma, an empty `posted`, a `contact` you typed
# single-quoted, a value a spreadsheet would read as a formula, a card you add, and a folder with no Index.
FIXTURE_ROLES = {
    "Roles/Acme, Frontend Engineer - UK": index_note(
        heading="Acme: Frontend Engineer",
        company=' "Acme"',
        role=' "Frontend Engineer"',
        advert=' "https://jobs.ashbyhq.com/acme/1111aaaa-2222-3333-4444-555566667777"',
        source=' "ashby"',
        location=' "Remote, UK"',
        employment=' "Full time"',
        pay_min=" 60000",
        pay_max=" 75000",
        pay_basis=' "Advertised"',
        pay_advertised=' "£60,000 to £75,000"',
        skills=' "High"',
        values=' "Medium"',
        confidence=' "High"',
        years_asked=" 3",
        needs_check=" false",
        research=" false",
        status=' "Shortlisted"',
        listing=' "Open"',
        found=" 2026-12-01",
        posted=" 2026-11-28",
        referral=" false",
        tags="\n  - job-role",
    ),
    "Roles/Quote Q Co, Engineer, Platform - Remote": index_note(
        heading="Quote Co: Engineer, Platform",
        company=' "Quote \\"Q\\" \\\\ Co"',
        role=' "Engineer, Platform"',
        advert=' "https://boards.greenhouse.io/quoteco/jobs/7654321"',
        source=' "greenhouse"',
        location=' "Remote, worldwide"',
        employment=' "Contract"',
        pay_basis=' "Not stated"',
        skills=' "Medium"',
        values=' "High"',
        confidence=' "Medium"',
        needs_check=" true",
        research=" true",
        status=' "Applied"',
        listing=' "Open"',
        found=" 2026-12-02",
        applied=" 2026-12-10",
        contact=" 'Jo O''Neil, hiring manager'",
        referral=" true",
        tags="\n  - job-role\n  - priority",
    ),
    "Archive/@Home Ltd, Designer - UK": index_note(
        heading="@Home Ltd: Designer",
        company=' "@Home Ltd"',
        role=' "Designer"',
        advert=' "https://jobs.lever.co/athome/abcdef12-3456-7890-abcd-ef1234567890"',
        source=' "by hand"',
        location=' "-Remote"',
        employment=' "Full time"',
        pay_min=" 40000",
        pay_basis=' "Estimated"',
        skills=' "Low"',
        values=' "Low"',
        confidence=' "Low"',
        needs_check=" false",
        research=" false",
        status=' "Not applying"',
        listing=' "Closed"',
        found=" 2026-11-20",
        posted=" 2026-11-15",
        referral=" false",
        why_not=' "=HYPERLINK(\\"https://evil.example\\",\\"Too junior\\")"',
        tags="\n  - job-role",
    ),
}
# A card you add, beside the role folders: never a role.
FIXTURE_CARD = ("Roles/Beta Corp.md", '---\nstatus: "To add"\nadvert: "https://example.com/beta"\n---\n')


def fixture_vault(root: Path) -> dict[str, Any]:
    """Build the fixture vault in `root` (a test's own folder) and return CFG pointed at it."""
    tracker = root / "Job Search"
    for folder, index in FIXTURE_ROLES.items():
        (tracker / folder).mkdir(parents=True)
        files.write_text(tracker / folder / "Index.md", index)
        for note in ("Ad", "Company", "Application"):
            files.write_text(tracker / folder / f"{note}.md", f"# {note} of {Path(folder).name}\n")
    files.write_text(tracker / FIXTURE_CARD[0], FIXTURE_CARD[1])
    (tracker / "Roles" / "No Index Here").mkdir()
    files.write_text(tracker / "Roles" / "No Index Here" / "Ad.md", "# An advert with no Index\n")
    return CFG | {"tracker_dir": tracker, "roles_dir": tracker / "Roles", "runs_dir": tracker / "Runs"}


def earlier_layout(cfg: dict[str, Any], index: Path, light: dict[str, str] | None = None) -> None:
    """Give a role the notes it had before decision 0067, as one that nobody has moved to the new format has them.

    `light` is what the light research found, under the headings its Company note had then.
    """
    folder = index.parent
    text = files.note_text(index).replace("cssclasses:\n  - rolecrawl-index\n", "")
    top, body = roles.sections(text)
    old = {
        roles.SUMMARY: "What the company does.",
        roles.FIT: "- **Skills (High):** Why it fits.",
        roles.DETAILS: "- **Pay:** £60k",
        roles.MY_NOTES: body[roles.MY_NOTES],
    }
    top = " · ".join(link for link in top.split(" · ") if not link.endswith("|Preparation]]"))  # a note it did not have
    files.write_text(index, roles.with_sections(top, old))
    files.write_text(folder / f"{roles.COMPANY}.md", roles.company_note(light or {}, "light" if light else ""))
    files.write_text(folder / f"{roles.APPLICATION}.md", roles.application_note(cfg, folder.name))
    (folder / f"{roles.PREPARATION}.md").unlink()
    if light:
        cards.wrote(folder.name, light)


def vault_hashes(root: Path) -> dict[str, str]:
    """The SHA-256 of every file under `root`, by its path from there with / between folders."""
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class Trace:
    """What a command did, in order: each call to a stand-in, each line it printed and each line it logged.

    Tests that pin a command's behaviour compare `events` with the list the code gave before a refactor,
    so a step that moves, goes missing or prints differently shows as one changed line.
    """

    def __init__(self) -> None:
        self.events: list[str] = []

    def fake(self, name: str, result: Any = None, effect: Callable[..., Any] | None = None) -> mock.Mock:
        """A stand-in that records its call by `name`, then returns `result` or what `effect` returns."""

        def called(*args: Any, **kwargs: Any) -> Any:
            self.events.append(f"call {name}")
            return effect(*args, **kwargs) if effect else result

        return mock.Mock(side_effect=called)

    @contextlib.contextmanager
    def watching(self, logger: str) -> Iterator[None]:
        """Record what is printed and logged to `logger` (INFO and up) while inside, in the order it happens.

        A line on stderr, where every message goes, is "print …"; a line of the command's result, on stdout,
        is "out …", so a trace pins the stream of each line as well as its text (decision 0003).
        """
        trace = self

        class Lines(io.StringIO):
            partial = ""

            def __init__(self, kind: str) -> None:
                super().__init__()
                self.kind = kind

            def write(self, text: str) -> int:
                self.partial += text
                *lines, self.partial = self.partial.split("\n")
                trace.events.extend(f"{self.kind} {line}" for line in lines)
                return len(text)

        class Logged(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                trace.events.append(f"{record.levelname.lower()} {record.getMessage()}")

        log, handler = logging.getLogger(logger), Logged()
        level = log.level
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        try:
            with (
                mock.patch.object(log, "propagate", False),
                mock.patch.dict(os.environ, {"COLUMNS": "88", "NO_COLOR": "1"}),
                contextlib.redirect_stdout(Lines("out")),
                contextlib.redirect_stderr(Lines("print")),
            ):
                yield
        finally:
            log.removeHandler(handler)
            log.setLevel(level)


@contextlib.contextmanager
def ai_allowed() -> Iterator[None]:
    """ROLECRAWL_NO_AI taken off, for a test with a stand-in where the program or the API is reached, and the golden cases."""
    with mock.patch.dict(os.environ):
        os.environ.pop("ROLECRAWL_NO_AI", None)
        yield


# ---------- an AI reached over a network ----------


@dataclass(frozen=True)
class Reply:
    """One answer of `Replay`. `body` is sent as JSON, or as it is when it is bytes."""

    body: Any = b""
    status: int = 200
    headers: Mapping[str, str] = field(default_factory=dict)
    drip: float = 0.0  # seconds between blank lines sent before the body, without end
    headers_drip: float = 0.0  # seconds between headers, without end
    lost: bool = False  # the connection is closed in place of an answer
    short: int = 0  # bytes of the body that never arrive
    early: bool = False  # it answers with the question unread


@dataclass(frozen=True)
class Asked:
    """One request that `Replay` was sent."""

    method: str
    path: str
    headers: dict[str, str]  # by their names in lower case
    body: dict[str, Any]
    raw: str  # all of it as text, to look for what must not be there


class LocalServer(http.server.ThreadingHTTPServer):
    """A server on this computer that never asks for its own name, which took a Mac on GitHub 35 seconds."""

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", self.server_address[1]


class Replay:
    """A server on this computer that stands in for an AI: it gives `replies` in order and keeps what it was `asked`."""

    def __init__(self, *replies: Reply) -> None:
        self.replies, self.asked, self.waits = list(replies), list[Asked](), list[float]()
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self) -> None:
                early = bool(outer.replies and outer.replies[0].early)
                raw = "" if early else self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                headers = {k.lower(): v for k, v in self.headers.items()}
                body = json.loads(raw) if raw else {}
                outer.asked.append(Asked(self.command, self.path, headers, body, f"{self.path}\n{self.headers}{raw}"))
                outer.give(self, outer.replies.pop(0) if outer.replies else Reply(b"no reply is left", 500))

            do_GET = do_POST = answer  # noqa: N815 - the names http.server looks for

            def log_message(self, *_args: Any) -> None:
                pass

        self.server = LocalServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def give(self, to: http.server.BaseHTTPRequestHandler, reply: Reply) -> None:
        to.close_connection = True
        if reply.lost:
            return
        body = reply.body if isinstance(reply.body, bytes) else json.dumps(reply.body).encode()
        to.send_response(reply.status)
        for name, value in reply.headers.items():
            to.send_header(name, value)
        with contextlib.suppress(OSError):
            while reply.headers_drip:
                to.send_header("X-Wait", "1")
                to.flush_headers()
                time.sleep(reply.headers_drip)
        if reply.headers_drip:
            return
        if not reply.drip:
            to.send_header("Content-Length", str(len(body)))
        to.end_headers()
        with contextlib.suppress(OSError):  # the client may have stopped waiting
            while reply.drip:
                to.wfile.write(b"\n")
                to.wfile.flush()
                time.sleep(reply.drip)
            to.wfile.write(body[: len(body) - reply.short])


def closed_port() -> int:
    """A port of this computer that nothing listens on."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextlib.contextmanager
def replaying(*replies: Reply) -> Iterator[Replay]:
    """A `Replay` that is answering, with no proxy, and every wait noted in place of made."""
    replay = Replay(*replies)
    clock = SimpleNamespace(monotonic=time.monotonic, sleep=replay.waits.append)
    threading.Thread(target=replay.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    try:
        with (
            ai_allowed(),
            mock.patch.object(ai_http, "time", clock),
            mock.patch.object(urllib.request, "getproxies", dict),
        ):
            yield replay
    finally:
        replay.server.shutdown()
        replay.server.server_close()


def with_one_odd(found: Any) -> Iterator[Any]:
    """`found` again and again, each time with one value in it changed for one that has no business there."""
    for key in found if isinstance(found, dict) else range(len(found)):
        before = found[key]
        for odd in (None, -1, 7, float("nan"), float("inf"), "odd", [], [3], {}, {"odd": 3}):
            found[key] = odd
            yield found
        found[key] = before
        if isinstance(before, dict | list):
            yield from (found for _ in with_one_odd(before))


def recording(service: str, name: str) -> Any:
    """One answer of an AI, from tests/ai/. Each file says where it is from."""
    return json.loads((RECORDINGS / service / f"{name}.json").read_text(encoding="utf-8"))["answer"]


RECORDINGS = Path(__file__).parent / "ai"


class ServiceCase(unittest.TestCase):
    """What every AI that is reached over a network owes. A subclass names its row, and holds what is its own.

    Its recordings are in tests/ai/<name>/: verdict, writing, refusal and cut-short, and errors.json, where each error
    is beside the fault it means.
    """

    name: ClassVar[str] = ""
    recordings: ClassVar[str] = ""  # their folder, when it is not the AI's name
    # Made-up words: none may be in a log, an error or an address.
    KEY: ClassVar[str] = "zqkey-7f3a9c0e5b1d-never-shown"
    SCHEMA: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"decision": {"type": "string", "enum": ["include", "exclude"]}, "reason": {"type": "string"}},
        "required": ["decision", "reason"],
    }
    QUESTION: ClassVar[ai.Ask] = ai.Ask(
        rules="You review job adverts for Quillon Zetterby.",
        prompt="<advert>\nSenior Python engineer, remote in the UK.\n</advert> Return the JSON verdict.",
        context="<evidence>\nLed the vellichor migration in 2021.\n</evidence>",
        model="",
        schema=SCHEMA,
        timeout=20,
    )

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.row = ai.PROVIDERS[cls.name]
        cls.recordings = cls.__dict__.get("recordings", cls.name)  # never the folder of the class it builds on
        cls.question = replace(cls.QUESTION, model=cls.row.pick or "a-model")

    row: ClassVar[ai.Provider]
    question: ClassVar[ai.Ask]
    logged: Sequence[str] = ()

    def ask(self, replay: Replay, question: ai.Ask | None = None, **changes: Any) -> ai.Answer:
        """One question to the row, at the stand-in's address, with the made-up key set."""
        row = replace(self.row, url=self.at(replay))
        others = {name: "another-key-0000" for other in ai.PROVIDERS.values() for name in other.keys}
        keys = dict.fromkeys(self.row.keys[:1], self.KEY)
        with mock.patch.dict(os.environ, others | keys):
            return ai.ask(row, replace(question or self.question, **changes))

    def at(self, replay: Replay) -> str:
        """The stand-in's address, with the path the row's own has."""
        return replay.url.removesuffix("/v1") + urllib.parse.urlsplit(self.row.url).path

    def fails(self, *replies: Reply, **changes: Any) -> tuple[ai.Failed, Replay]:
        """The failure that those replies end in. What was logged on the way is in `logged`."""
        with replaying(*replies) as replay, self.assertLogs("rolecrawl") as log:
            logging.getLogger("rolecrawl").info("a line, as assertLogs has to see one")
            with self.assertRaises(ai.Failed) as failed:
                self.ask(replay, **changes)
        self.logged = log.output[1:]
        return failed.exception, replay

    def assert_never_breaks(self, status: int, whole: Any, **changes: Any) -> None:
        """With any one value in that answer changed for an odd one, it is still an answer or a failure."""
        with (
            replaying() as replay,
            mock.patch.object(ai_http, "exchange") as exchange,
            mock.patch.object(ai_http, "_log"),
        ):
            for odd in with_one_odd(whole):
                body = json.dumps(odd)
                exchange.return_value = (status, http.client.HTTPMessage(), body.encode())
                with self.subTest(body), contextlib.suppress(ai.Failed):
                    self.assertIsInstance(self.ask(replay, **changes).text, str)

    def errors(self) -> dict[str, Any]:
        text = (RECORDINGS / self.recordings / "errors.json").read_text(encoding="utf-8")
        found: dict[str, Any] = json.loads(text.replace("KEY", self.KEY))["errors"]
        return found


class ServiceRules:
    """The tests of `ServiceCase`, apart from it so that they run for its subclasses alone."""

    def test_a_verdict_comes_back_as_its_json(self: Any) -> None:
        with replaying(Reply(recording(self.recordings, "verdict"))) as replay:
            answer = self.ask(replay)
        self.assertEqual(json.loads(answer.text)["decision"], "include")
        self.assertEqual(answer.usage.model, self.question.model)
        self.assertGreater(answer.usage.written, 0)
        self.assertIsNone(answer.unfinished)

    def test_a_piece_of_writing_comes_back_as_markdown(self: Any) -> None:
        with replaying(Reply(recording(self.recordings, "writing"))) as replay:
            answer = self.ask(replay, schema=None, context="")
        self.assertEqual(answer.text, "## What they want most\n\nA steady hand with Python.\n")

    def test_its_own_key_goes_in_a_header_and_no_other_key_goes_anywhere(self: Any) -> None:
        with replaying(Reply(recording(self.recordings, "verdict"))) as replay:
            self.ask(replay)
        [asked] = replay.asked
        self.assertNotIn("another-key-0000", asked.raw)
        self.assertNotIn(self.KEY, asked.path + json.dumps(asked.body))
        self.assertEqual(any(self.KEY in v for v in asked.headers.values()), bool(self.row.keys))

    def test_the_question_arrives_whole_and_the_same_part_comes_first(self: Any) -> None:
        with replaying(Reply(recording(self.recordings, "verdict"))) as replay:
            self.ask(replay)
        sent = json.dumps(replay.asked[0].body)
        places = [sent.find(json.dumps(part)[1:-1]) for part in (self.question.context, self.question.prompt)]
        self.assertNotIn(-1, places)
        self.assertLess(*places)  # an AI keeps what is the same at the start, and only that
        self.assertEqual(replay.asked[0].body["model"], self.question.model)

    def test_a_question_that_may_not_search_is_sent_no_tool(self: Any) -> None:
        with replaying(Reply(recording(self.recordings, "verdict"))) as replay:
            self.ask(replay)
        self.assertFalse(replay.asked[0].body.get("tools"))

    def test_each_error_means_what_the_service_says_it_does(self: Any) -> None:
        for what, error in self.errors().items():
            with self.subTest(what):
                reply = Reply(error["answer"], error["status"], error["headers"])
                failed, _ = self.fails(*[reply] * 4)
                self.assertEqual(failed.fault.name, error["means"])

    QUOTES: ClassVar[str] = "Bad: Led the vellichor migration in 2021. You review job adverts for Quillon Zetterby. KEY"

    def assert_nothing_shown(self: Any, failed: ai.Failed, more: str = "") -> None:
        """No key and no part of the question is in the failure, in its traceback, in the log or in `more`."""
        shown = "".join([*traceback.format_exception(failed), repr(vars(failed)), *self.logged, more])
        for word in (self.KEY, self.KEY[:5], self.KEY[-5:], "Quillon", "Zetterby", "vellichor", "2021"):
            self.assertNotIn(word, shown)

    def test_no_error_holds_the_key_or_the_question(self: Any) -> None:
        key = self.KEY if self.row.keys else ""  # a server that takes no key cannot quote one
        body = {"error": {"message": self.QUOTES.replace("KEY", key), "code": "x"}}
        replies = [*((e["answer"], e["status"]) for e in self.errors().values()), (body, 400), (body, 500)]
        for answer, status in replies:
            with self.subTest(answer):
                failed, _ = self.fails(*[Reply(answer, status)] * 4)
                self.assert_nothing_shown(failed)

    def test_nothing_an_answer_can_hold_ends_in_any_other_error(self: Any) -> None:
        wholes = [(200, recording(self.recordings, name)) for name in ("verdict", "writing", "refusal", "cut-short")]
        errors = [(e["status"], e["answer"]) for e in self.errors().values() if isinstance(e["answer"], dict)]
        for status, whole in wholes + errors:
            self.assert_never_breaks(status, whole)

    def test_a_refusal_is_a_refusal_with_http_200_too(self: Any) -> None:
        failed, _ = self.fails(Reply(recording(self.recordings, "refusal")))
        self.assertIs(failed.fault, ai.Fault.REFUSED)

    def test_an_answer_cut_short_is_never_taken_for_a_whole_one(self: Any) -> None:
        failed, _ = self.fails(Reply(recording(self.recordings, "cut-short")))
        self.assertIs(failed.fault, ai.Fault.CUT_SHORT)
        self.assertGreater(failed.usage.written, 0)  # it is paid for all the same

    def test_an_answer_that_is_not_json_is_unreadable_and_is_not_quoted(self: Any) -> None:
        for body in (b"<html>Sign in to the hotel's network</html>", b"", b"[1]", b"null", b'{"output": 3}'):
            with self.subTest(body):
                failed, replay = self.fails(Reply(body))
                self.assertIs(failed.fault, ai.Fault.UNREADABLE)
                self.assertNotIn("hotel", failed.detail)
                self.assertEqual(len(replay.asked), 1)  # it may be paid for, so it is not asked again

    def test_nobody_at_its_address_is_out_of_reach_and_tried_once_more(self: Any) -> None:
        with replaying() as replay, self.assertRaises(ai.Failed) as failed:
            replay.url = f"http://127.0.0.1:{closed_port()}/v1"
            self.ask(replay)
        self.assertIs(failed.exception.fault, ai.Fault.UNREACHED)
        self.assertEqual(len(replay.waits), 1)

    def test_a_connection_lost_after_sending_is_not_asked_again(self: Any) -> None:
        for reply in (Reply(lost=True), Reply(recording(self.recordings, "verdict"), short=20)):
            with self.subTest(reply):
                failed, replay = self.fails(reply)
                self.assertIs(failed.fault, ai.Fault.DROPPED)
                self.assertEqual(len(replay.asked), 1)


# ---------- an AI reached through a program ----------


# What stands in for an AI's program: it keeps how it was started, saves the question where the real one could, and
# replays what the real one once printed.
STAND_IN = """#!{python}
import json, os, pathlib, sys, time
told = json.loads(pathlib.Path({told!r}).read_text(encoding="utf-8"))
if sys.argv[1:] == ["--version"]:
    with open(told["asked"] + ".versions", "a") as f:
        f.write("asked\\n")
    print(told["version"])
    raise SystemExit
stdin = sys.stdin.buffer.read().decode()
here = pathlib.Path.cwd()
files = {{p.name: p.read_text(encoding="utf-8") for p in here.iterdir() if p.is_file()}}
seen = {{"args": sys.argv[1:], "env": dict(os.environ), "stdin": stdin, "here": str(here), "files": files}}
seen["links"] = {{p.name: os.readlink(p) for p in map(pathlib.Path, told["look"]) if p.is_symlink()}}
pathlib.Path(told["asked"]).write_text(json.dumps(seen), encoding="utf-8")
for name in told["saves"]:
    path = pathlib.Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(stdin, encoding="utf-8")
(here / "saved").write_text(stdin, encoding="utf-8")
sys.stdout.buffer.write(told["out"].encode())
sys.stdout.flush()
sys.stderr.write(told["err"])
if told["hangs"]:
    time.sleep(60)
raise SystemExit(told["exit"])
"""


def recorded(name: str, case: str, ending: str = "out") -> str:
    """What an AI's program printed in `case`, or "" when it printed nothing there."""
    path = Path(__file__).parent / "ai" / name / f"{case}.{ending}"
    return path.read_text(encoding="utf-8") if path.exists() else ""


class ProgramRules:
    """What every AI reached through a program is held to, with a stand-in in its place.

    A test case takes this beside `unittest.TestCase`, names the AI, and says what the real program does.
    """

    name: str
    cases: ClassVar[dict[str, ai.Fault]]  # each recording of a failure, and the fault it is
    saves: tuple[str, ...] = ()  # files in rolecrawl's folder for it where a real one could save a question
    # Made up, and to be found in no argument, error or log: a name, an evidence line and a key
    PERSONAL = ("Zebraquartz Smithers", "Shipped the Zebraquartz checkout", "sk-zebraquartz-1234")

    def setUp(self: Any) -> None:
        self.state = own_state_folder(self)
        self.row = ai.PROVIDERS[self.name]
        self.user = self.state / "user"  # a home folder of the test's own
        self.home = self.state / "ai" / self.name  # rolecrawl's own folder for the program
        self.bin = self.state / "bin"
        for folder in (self.user, self.bin):
            folder.mkdir()
        self.told: dict[str, Any] = {
            "asked": str(self.state / "asked.json"),
            "version": self.row.lowest,
            "saves": [str(self.home / name) for name in self.saves],
            "look": [],
            "hangs": False,
        }
        env = {"HOME": str(self.user), "USERPROFILE": str(self.user), "PATH": os.environ["PATH"]}
        env |= dict.fromkeys(ai.all_keys(), self.PERSONAL[2]) | {"SOMETHING_OF_YOURS": self.PERSONAL[0]}
        patches: tuple[Any, ...] = (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.dict(ai_program.ENV, {"PATH": os.pathsep.join((str(self.bin), env["PATH"]))}),
            mock.patch.object(ai_program, "_new_enough", set()),
            mock.patch.object(ai_program, "_ended", {}),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.stand_in = self.bin / self.row.program
        script = STAND_IN.format(python=sys.executable, told=str(self.state / "told.json"))
        self.stand_in.write_text(script, encoding="utf-8")
        self.stand_in.chmod(0o700)
        self.sign_in()

    def sign_in(self) -> None:
        """Make the sign-in that the program needs, in the made-up home folder."""

    def ask(self, case: str = "answer", **more: Any) -> ai.Answer:
        """What the AI's module makes of the recording `case`, asked a question that holds everything personal."""
        said = {"out": recorded(self.name, case), "err": recorded(self.name, case, "err")}
        failed = case in self.cases and self.cases[case] not in (ai.Fault.USED_TOOLS, ai.Fault.UNREADABLE)
        self.told |= {"exit": int(failed)} | said | {k: more.pop(k) for k in tuple(more) if k in ("out", "err", "exit")}
        (self.state / "told.json").write_text(json.dumps(self.told), encoding="utf-8")
        name, line, _ = self.PERSONAL
        question = {
            "rules": "RULES",
            "prompt": f"ADVERT for {name}",
            "context": f"EVIDENCE\n{line}",
            "model": "a-model",
        }
        through = more.pop("through", ai.ask)
        with ai_allowed():
            answer: ai.Answer = through(self.row, ai.Ask(**question | {"timeout": 20.0} | more))
            return answer

    def asked(self) -> dict[str, Any]:
        """How the program was started: `args`, `env`, `stdin`, and the `files` of the folder `here` that it started in."""
        seen: dict[str, Any] = json.loads(Path(self.told["asked"]).read_text(encoding="utf-8"))
        return seen

    def nothing_left(self: Any) -> None:
        asked = self.asked()
        self.assertFalse(Path(asked["here"]).exists())
        for path in (p for p in self.home.rglob("*") if p.is_file()):
            self.assertNotIn("ADVERT", path.read_text(encoding="utf-8"), path)

    def test_an_answer_comes_through_to_the_review_and_is_counted_at_no_cost(self: Any) -> None:
        with mock.patch.object(llm, "calls_limit", return_value=9):  # the settings are out of reach in here
            self.assertTrue(self.ask(through=llm._ask))
        counted = saved_files.load_state("usage.json", {})[llm.month()]
        self.assertEqual((counted["calls"], counted["usd"]), (1, 0.0))

    def test_nothing_of_yours_is_in_an_argument_an_error_or_the_log(self: Any) -> None:
        for case in ("answer", *self.cases):
            with self.subTest(case), self.assertNoLogs():
                try:
                    self.ask(case)
                    said = ""
                except ai.Failed as e:
                    said = f"{e} {e.detail}"
                for word in ("Zebraquartz", "zebraquartz", "ADVERT", "EVIDENCE", "RULES"):
                    self.assertNotIn(word, " ".join(self.asked()["args"]))
                    self.assertNotIn(word, said)

    def test_the_program_is_given_an_environment_made_from_nothing(self: Any) -> None:
        self.ask()
        env = self.asked()["env"]
        self.assertEqual(sorted(env.keys() & {*ai.all_keys(), "SOMETHING_OF_YOURS"}), [])
        self.assertNotIn(self.PERSONAL[2], env.values())
        self.assertEqual(env["ROLECRAWL_HEADLESS"], "1")

    def test_it_is_started_by_its_full_path(self: Any) -> None:
        with mock.patch.object(ai_program, "finished", wraps=ai_program.finished) as started:
            self.ask()
        for call in started.call_args_list:
            self.assertEqual(call.args[0][0], str(self.stand_in))

    def test_the_question_arrives_whole_on_stdin(self: Any) -> None:
        self.ask()
        stdin = self.asked()["stdin"]
        self.assertIn("ADVERT for Zebraquartz Smithers", stdin)
        self.assertLess(stdin.index("Shipped the Zebraquartz checkout"), stdin.index("ADVERT"))

    def test_what_it_saved_of_a_question_is_gone_after_the_call(self: Any) -> None:
        for case in ("answer", *self.cases):
            with self.subTest(case):
                with contextlib.suppress(ai.Failed):
                    self.ask(case)
                self.nothing_left()

    def test_one_that_hangs_is_stopped_at_the_time_limit_and_leaves_nothing(self: Any) -> None:
        self.told["hangs"] = True
        with self.assertRaises(ai.Failed) as failed:
            self.ask(timeout=3.0)  # time for the stand-in to start on a busy computer
        self.assertIs(failed.exception.fault, ai.Fault.SLOW)
        self.nothing_left()

    def test_each_failure_is_known_for_what_it_is(self: Any) -> None:
        for case, fault in self.cases.items():
            with self.subTest(case), self.assertRaises(ai.Failed) as failed:
                self.ask(case)
            self.assertIs(failed.exception.fault, fault)

    def test_an_answer_cut_off_in_the_middle_of_a_line_is_no_answer(self: Any) -> None:
        whole = recorded(self.name, "answer")
        with self.assertRaises(ai.Failed) as failed:
            self.ask(out=whole[: len(whole.rstrip()) - 20])
        self.assertIn(failed.exception.fault, (ai.Fault.DROPPED, ai.Fault.UNREADABLE))

    def test_an_older_version_is_asked_nothing_and_a_newer_one_is_used(self: Any) -> None:
        parts = ai_program.numbers(self.row.lowest)
        for version in ("0.0.1", "not a version"):
            self.told["version"] = version
            with self.subTest(version), self.assertRaises(ai.Failed) as failed:
                self.ask()
            self.assertIs(failed.exception.fault, ai.Fault.MISSING)
            self.assertIn(self.row.lowest, failed.exception.detail)
            self.assertFalse(Path(self.told["asked"]).exists())
        self.told["version"] = f"{self.row.program} {parts[0]}.{parts[1] + 1}.0"
        self.ask()

    def test_its_version_is_asked_once_until_the_program_changes(self: Any) -> None:
        for updated, times in ((False, 1), (False, 1), (True, 2)):
            if updated:
                os.utime(self.stand_in, (1, 1))
            self.ask()
            versions = Path(self.told["asked"] + ".versions").read_text(encoding="utf-8")
            self.assertEqual(versions.count("asked"), times)

    def test_it_is_asked_for_no_research(self: Any) -> None:
        self.assertFalse(self.row.web)
        with self.assertRaises(ai.Failed) as failed:
            self.ask(searches=3)
        self.assertIs(failed.exception.fault, ai.Fault.NO_SEARCH)
        self.assertFalse(Path(self.told["asked"]).exists())

    def test_its_row_says_what_to_do_when_it_is_missing_or_signed_out(self: Any) -> None:
        for text in (self.row.install, self.row.sign_in, self.row.look, self.row.tested, self.row.lowest):
            self.assertTrue(text)
        self.assertFalse(self.row.billed)
        self.assertLessEqual(ai_program.numbers(self.row.lowest), ai_program.numbers(self.row.tested))


def claude_answers(test: unittest.TestCase) -> mock.Mock:
    """Claude answers the question a watcher asks once a pause is over. For every board, so that no test starts it."""
    patch = mock.patch.object(llm, "out_of_reach", return_value=None)
    asked: mock.Mock = patch.start()
    test.addCleanup(patch.stop)
    return asked


@contextlib.contextmanager
def in_the_container(*mounted: str) -> Iterator[None]:
    """As rolecrawl's own image has it: these folders are the server's, and nothing written elsewhere stays."""
    with (
        mock.patch.object(systems, "in_image", return_value=True),
        mock.patch.object(files, "program", return_value=files.IN_IMAGE),
        mock.patch.object(files, "mounts", return_value={"/", "/etc/hosts", *mounted}),
    ):
        yield


def own_home(folder: Path) -> contextlib.AbstractContextManager[Any]:
    """`folder` as the home folder, for code that opens a path with ~ from the settings, on every system."""
    return mock.patch.dict(os.environ, {"HOME": str(folder), "USERPROFILE": str(folder)})


def forget_sites() -> None:
    """Empty what web and pace remember of the sites they asked: their rules, turns, refusals and pace."""
    for kept in (
        web._robots,
        web._robots_until,
        web._robots_led_to,
        web._robots_turns,
        web._robots_unsaved,
        pace._next_slot,
        pace._slowed,
        pace._paused,
        pace._left,
        pace._not_before,
        pace._refused_in_a_row,
        pace._rests,
    ):
        kept.clear()
    pace._rests_read = ()
    saved_files.saved(pace.RESTS).unlink(missing_ok=True)
    web._robots_saved_at = -math.inf
    pace._least_gap = 0.0  # what a search for new companies sets for its whole process
    web._robots_file = (None, {})
    web._last_fetch = threading.local()  # why the last page asked for gave none
    pace._my_turns = type(pace._my_turns)()  # which sites turned this thread away, for each thread as before


def own_state_folder(test: unittest.TestCase) -> Path:
    """A folder of the test's own for every saved file and the state lock, removed when the test ends."""
    tmp = Path(tempfile.mkdtemp(prefix="rolecrawl-state-"))
    test.addCleanup(shutil.rmtree, tmp, True)
    patches: tuple[Any, ...] = (
        mock.patch.object(saved_files, "STATE", tmp),
        mock.patch.dict(saved_files.SAVED_IN, dict.fromkeys(saved_files.SAVED_IN, tmp)),
        mock.patch.object(cards, "_held", {}),
        mock.patch.object(cards, "_lost", {}),
        mock.patch.object(cards, "_refused", threading.Event()),
    )
    for patch in patches:
        patch.start()
        test.addCleanup(patch.stop)
    return tmp


# Seconds a test waits for another of its own threads: far more than the slowest machine needs, and far less than a whole
# file of tests may take (ROLECRAWL_TEST_WATCHDOG).
PATIENCE = 120.0


def wait_for(event: threading.Event) -> None:
    """Wait until another thread of the test sets this event. If it never does, fail, rather than go on too early."""
    if not event.wait(PATIENCE):
        event.set()  # the test has failed, so nobody else need wait as long
        raise AssertionError(f"another thread of this test did not get there in {PATIENCE:.0f} seconds")


def no_wait_for_the_disk(test: unittest.TestCase) -> None:
    """Let the system put what this test writes on the disk when it likes, as only a power cut could tell.

    A test on a board saves up to thousands of small files, and to wait for each one took most of its time. Those of
    write_note in test_vault_files.py, and of the bin in test_binned.py, still wait.
    """
    patch = mock.patch.object(os, "fsync")
    patch.start()
    test.addCleanup(patch.stop)


@contextlib.contextmanager
def one_day(*modules: Any) -> Iterator[None]:
    """Hold today's date, so that midnight never falls between two readings of it in one test.

    saved_files.today() gives the held one, and so does `date.today()` in each of `modules` that asks for it itself.
    """
    with contextlib.ExitStack() as stack:
        for module in (saved_files, *modules):
            held = stack.enter_context(mock.patch.object(module, "date", wraps=date))
            held.today.return_value = date(2026, 12, 21)
        yield


@contextlib.contextmanager
def second_writer_after(target: Any, attribute: str, second: Callable[[], Any]) -> Iterator[None]:
    """Run `second` in another thread just after the first call to `target.attribute` (a read) returns.

    The first writer carries on after 0.3 seconds or once `second` is done, whichever is first. Without
    a lock from the read to the write, `second` reads the old file too, and one of the two writes is lost.
    """
    real = getattr(target, attribute)
    started: list[threading.Thread] = []

    def read(*args: Any, **kwargs: Any) -> Any:
        out = real(*args, **kwargs)
        if not started:
            started.append(threading.Thread(target=second))
            started[0].start()
            started[0].join(0.3)
        return out

    with mock.patch.object(target, attribute, side_effect=read):
        yield
    for thread in started:
        thread.join(PATIENCE)


@contextlib.contextmanager
def nothing_slow_under_the_lock() -> Iterator[list[str]]:
    """Fail every network connection, program started, call to Claude or sleep made under the state lock.

    Yields the names of the slow steps tried while the lock was held: empty when all is well. Each one
    is refused either way, as no test may reach the network or Claude.
    """
    tried: list[str] = []

    def refuse(name: str) -> Callable[..., Any]:
        def slow(*_args: Any, **_kwargs: Any) -> Any:
            if saved_files.holding_lock():
                tried.append(name)
            raise OSError(f"{name} is refused in tests")

        return slow

    real_sleep = time.sleep

    def sleep(seconds: float) -> None:
        if saved_files.holding_lock():
            tried.append("time.sleep")
        real_sleep(seconds)

    with contextlib.ExitStack() as stack:
        for target, name in (
            (socket, "create_connection"),
            (socket, "getaddrinfo"),
            (subprocess, "run"),
            (subprocess, "Popen"),
        ):
            stack.enter_context(mock.patch.object(target, name, side_effect=refuse(f"{target.__name__}.{name}")))
        stack.enter_context(mock.patch("rolecrawl.ai_anthropic.client", side_effect=refuse("ai_anthropic.client")))
        stack.enter_context(mock.patch.object(time, "sleep", side_effect=sleep))
        yield tried


class FakeClock:
    """Stands in for the time module in files.replace: each sleep moves the clock on at once, never for real."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@contextlib.contextmanager
def held_files(failures: int | None, windows: bool = True) -> Iterator[FakeClock]:
    """Renames refused `failures` times with PermissionError, as Windows refuses one while a file is held, then let
    through; refused every time when `failures` is None. files.replace's clock is faked, so nothing really waits.
    With `windows` false, the system is one where a held file never refuses a rename, such as Linux.
    """
    real = Path.replace
    refused = [0]

    def replace(self: Path, target: Any) -> Path:
        if failures is None or refused[0] < failures:
            refused[0] += 1
            raise PermissionError(13, "The process cannot access the file", str(self))
        return real(self, target)

    clock = FakeClock()
    with (
        mock.patch.object(files, "time", clock),
        mock.patch.object(Path, "replace", replace),
        mock.patch.object(files, "held_here", return_value=windows),
    ):
        yield clock


class _CloudStat:
    """A stat result as macOS gives it for an iCloud placeholder: the real one, with SF_DATALESS in st_flags."""

    def __init__(self, real: os.stat_result) -> None:
        self._real = real
        self.st_flags = files.DATALESS

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)


@contextlib.contextmanager
def only_in_cloud(cloud: set[Path]) -> Iterator[list[Path]]:
    """macOS, with each path in `cloud` an iCloud placeholder until a test takes it out of the set.

    Faked on any system: such a path's stat has the dataless flag, and reading it fails, as macOS does when it will
    not download it. So a test sees that it is never read, not only that it is skipped. Yields the paths read.
    """
    real_stat, real_read = Path.stat, Path.read_text
    read: list[Path] = []

    def stat(self: Path, *args: Any, **kwargs: Any) -> Any:
        st = real_stat(self, *args, **kwargs)
        return _CloudStat(st) if self in cloud else st

    def read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        read.append(self)
        if self in cloud:
            raise OSError(errno.EDEADLK, os.strerror(errno.EDEADLK), str(self))  # as a refused materialisation gives
        return real_read(self, *args, **kwargs)

    with (
        mock.patch.object(sys, "platform", "darwin"),
        mock.patch.object(Path, "stat", stat),
        mock.patch.object(Path, "read_text", read_text),
    ):
        yield read


def seconds(work: Callable[[], object]) -> float:
    """The processor time `work` takes, stopped at once when it is far too long."""

    def stop(*_: object) -> None:
        raise AssertionError("still going after 5 seconds")

    before = time.process_time()
    if hasattr(signal, "SIGALRM"):  # Windows has none
        old = signal.signal(signal.SIGALRM, stop)
        signal.alarm(5)
    try:
        work()
    finally:
        if hasattr(signal, "SIGALRM"):
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
    return time.process_time() - before


class SystemTools:
    """Stands in for subprocess.run for launchctl, schtasks, crontab and systemctl: records each command, runs nothing.

    `codes` gives the exit code for a program and its first argument, such as "launchctl print", or for a whole
    command; 0 for the rest. `states` gives what systemctl show answers for a unit.
    A list gives one code per call, its last kept for the calls after. Every command must come as a list, never
    through a shell.
    """

    def __init__(self, codes: dict[str, int | list[int]] | None = None, crontab: str = "") -> None:
        self.calls: list[list[str]] = []
        self.codes = codes or {}
        self.crontab = crontab
        self.states: dict[str, str] = {}
        self.active = ""  # what systemctl is-active answers

    def __call__(self, cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert isinstance(cmd, list) and not kwargs.get("shell"), cmd
        call = [Path(cmd[0]).stem, *cmd[1:]]  # the program's name, without its folder or .exe
        self.calls.append(call)
        code = self.codes.get(" ".join(call), self.codes.get(" ".join(call[:2]), 0))
        if isinstance(code, list):
            code = code.pop(0) if len(code) > 1 else code[0]
        out = self.crontab if call[0] == "crontab" else ""
        if call[:3] == ["systemctl", "--user", "show"]:
            out = self.states.get(call[3], "")
        if call[:3] == ["systemctl", "--user", "is-active"]:
            out = self.active
        return subprocess.CompletedProcess(cmd, code, out, "it said no" if code else "")

    def ran(self, *start: str) -> list[list[str]]:
        """The commands that began with `start`, in order."""
        return [c for c in self.calls if c[: len(start)] == list(start)]


@contextlib.contextmanager
def scheduling_on(
    platform: str, tools: SystemTools, root: Path, home: Path | None = None, systemctl: bool = False
) -> Iterator[Path]:
    """schedule.py on `platform`, reaching nothing real: every program is `tools`, every folder under `root`.

    Path.home() is `home`, root/"home" unless given, and is never created here, so a test can give one
    no file system could hold. systemctl is found only when `systemctl` is true; the others always are.
    """
    from rolecrawl import schedule

    def which(name: str, *_: Any, **__: Any) -> str | None:
        return None if name == "systemctl" and not systemctl else f"/usr/bin/{name}"

    with (
        mock.patch.object(sys, "platform", platform),
        mock.patch.object(os, "getuid", return_value=501, create=True),  # Windows has no getuid
        mock.patch.object(schedule, "LAUNCH_AGENTS", root / "LaunchAgents"),
        mock.patch.object(schedule, "USER_UNITS", root / "units"),
        mock.patch.object(schedule, "LOGS", root / "logs"),
        mock.patch.object(schedule, "temporary_copy", return_value=None),  # even when the clone is in /tmp
        mock.patch("pathlib.Path.home", return_value=home or root / "home"),
        mock.patch("shutil.which", side_effect=which),
        mock.patch("subprocess.run", side_effect=tools),
        mock.patch("time.sleep"),  # launchd_install waits for an agent to unload: never for real here
        mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
    ):
        yield home or root / "home"


@contextlib.contextmanager
def watcher_at_work() -> Iterator[None]:
    """Hold the watcher's lock, as a live one does."""

    work = work_marks.start_work("watcher")
    assert work is not None
    try:
        yield
    finally:
        work_marks.end_work(work)


def section(markdown: str, words: str) -> str:
    """What a page says under the ## heading with these words, whether or not it has an emoji before them.

    It ends at the next ## heading, or at the anchor above that.
    """
    start = re.search(rf"^## (?:[^\w\s]+ )?{re.escape(words)}$", markdown, re.M)
    if not start:
        raise AssertionError(f"no ## heading says {words!r}")
    return re.split(r'^(?:<a id="[^"]+"></a>\n+)*## ', markdown[start.end() :], maxsplit=1, flags=re.M)[0]


# ---------- a board with a role on it, for the tests of moves, research and the watcher ----------

ROLE = "Acme, Engineer - UK"
CV, LETTER = "Alex Example - Acme", "Alex Example - Cover letter (Acme)"
DRAFTED = [f"{CV}.html", f"{CV}.pdf", f"{LETTER}.html", f"{LETTER}.pdf"]
ADVERT = "We build maps for hospitals. You will write TypeScript with two designers."
LINK = "https://jobs.example.com/acme/1"
WANTED = "| 1 | TypeScript | Three years of it | Strong |"
OLD: dict[str, Any] = {
    "what_it_does": "Old mission.",
    "news": ["Old news."],
    "values_fit": "Medium",
    "open_to_home": "Yes",
}
NEW: dict[str, Any] = {
    "what_it_does": "New mission",
    "news": ["New news."],
    "values_fit": "Medium",
    "open_to_home": "Yes",
}
MINUTE = undo.UNDO_AFTER


def posting(text: str = ADVERT, **more: Any) -> one_advert.Advert:
    """The advert as collect reads it from its page."""
    job = {"src": "careers", "co": "acme-board-id", "title": "Engineer", "url": LINK, "text": text} | more
    return one_advert.Advert(one_advert.Outcome.FOUND, job, one_advert.Route.CAREERS)


def ended(ends: threading.Event) -> Callable[..., draft.Outcome]:
    """A draft that goes on until this event."""
    return lambda *_: draft.Outcome() if ends.wait() else draft.Outcome(bad=["never"])


class Board(unittest.TestCase):
    """A board with a clock to set, one role with research and a draft, and Claude and the web played by stand-ins."""

    EARLIER = False  # whether its roles have the layout from before decision 0067, as one nobody has moved does

    def setUp(self) -> None:
        self.prepared = roles.APPLICATION if self.EARLIER else roles.PREPARATION  # the note with what they want most
        self.reason = roles.REASONS if self.EARLIER else layout.REASON
        self.researched = sorted(f"{note}.md" for note in (roles.COMPANY, self.prepared))  # the notes research fills
        self.culture = "Culture" if self.EARLIER else layout.mark(roles.COMPANY, layout.WORKING)  # as cards.json has it
        tmp = Path(tempfile.mkdtemp(prefix="rolecrawl-undo-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        own_state_folder(self)
        no_wait_for_the_disk(self)
        self.root = tmp / "Job search"
        for name in ("watch", "cards"):  # what is logged is asserted where it matters, and is no part of the output
            quiet = logging.NullHandler()
            logging.getLogger(name).addHandler(quiet)
            self.addCleanup(logging.getLogger(name).removeHandler, quiet)
        self.cfg: dict[str, Any] = CFG | {
            "vault": str(tmp),
            "tracker_dir": self.root,
            "roles_dir": self.root / "Roles",
            "roles_folder": "Job search/Roles",
            "apps_dir": None,
            "keep_binned_days": 30,
            "applicant_name": "Alex Example",
        }
        self.now = time.time()
        self.claude = self.stand_in(research, "light", return_value=dict(NEW))
        self.web = self.stand_in(one_advert, "advert", return_value=posting())
        self.alert = self.stand_in(notify, "send")
        claude_answers(self)
        self.stand_in(time, "time", side_effect=lambda: self.now)
        self.stand_in(binned, "now", side_effect=lambda: datetime.fromtimestamp(self.now))
        self.stand_in(files, "write_text", side_effect=self.write_as_the_disk_does(files.write_text))
        self.stand_in(watch, "config", return_value=self.cfg)
        self.watcher = self.start()

    def stand_in(self, where: Any, name: str, **answer: Any) -> mock.Mock:
        patch = mock.patch.object(where, name, **answer)
        self.addCleanup(patch.stop)
        made: mock.Mock = patch.start()
        return made

    def write_as_the_disk_does(self, write: Callable[..., None]) -> Callable[..., None]:
        """A note that rolecrawl writes gets a time a moment after the one cards.told() kept just before."""

        def written(path: Path, text: str, flush: bool = False) -> None:
            write(path, text, flush=flush)
            if flush:  # asked for by each write of a note, in vault_files and unfinished_notes
                self.dated(path, 0.1)

        return written

    def start(self) -> watch.Watcher:
        """A watcher that has just started, with its clock on the test's."""
        w = watch.Watcher(self.cfg)
        w.clock = lambda: self.now
        self.addCleanup(w.pool.shutdown)
        self.addCleanup(w.add_pool.shutdown)
        return w

    # ---------- the role ----------

    def role(
        self, status: str, name: str = ROLE, documents: bool = True, deep: bool = True, typed: bool = True, **props: str
    ) -> Path:
        """A role as rolecrawl writes it: published with light research, then researched in depth and drafted.

        With `typed`, you have written in its note since.
        """
        job = {
            "src": "ashby", "co": "Acme", "title": "Engineer", "url": LINK, "text": ADVERT, "research": dict(OLD),
            "verdict": {
                "decision": "include", "remote": "UK", "skills_fit": "High", "values": "Medium", "reason": "Good.",
                "hiring_for": "Maps.", "gaps": "", "open_to_home": "Yes",
            },
            "pay_info": {"pay_min": 60000, "pay_max": 70000, "pay_basis": "Advertised", "pay_advertised": "£60k", "detail": "d"},
        }  # fmt: skip
        with mock.patch.object(publish, "note_name", return_value=name):
            index = publish.write_note(job, self.cfg, status)
        assert index is not None
        if self.EARLIER:
            earlier_layout(self.cfg, index, layout.light_in_earlier_sections(OLD))
        if deep:
            found = {h: f"Deep {h}." for h in research.WEB_SECTIONS} | {h: f"Prepared {h}." for h in roles.PREPARED}
            found |= {layout.GLANCE: "- **What it does:** Deep Mission.", layout.WORKING: "Deep Culture."}
            found[roles.WANT] = f"| # | Want | Evidence | Strength |\n|---|---|---|---|\n{WANTED}"
            with (
                mock.patch.object(research, "config", return_value=self.cfg),
                mock.patch.object(research, "find_role", return_value=index.parent),
                mock.patch.object(research, "read_evidence", return_value="evidence"),
                mock.patch.object(research, "find_out", return_value=found),
                mock.patch.object(research, "write_up", return_value={}),
            ):
                research.deep(name)
            for home in {self.root, self.cfg["apps_dir"]} - {None}:  # the light research that this replaced
                shutil.rmtree(home / ".bin" / name, ignore_errors=True)
                with contextlib.suppress(OSError):
                    (home / ".bin").rmdir()
        if documents:
            for document in DRAFTED:
                files.write_text(index.parent / document, f"the {document}")
                self.dated(index.parent / document, -3600)
            draft.record(self.cfg, index.parent, draft.Outcome(reasons=["They map hospitals"]))
        if not typed:
            return index
        text = index.read_text(encoding="utf-8").replace(roles.YOUR_NOTES, "I met their designer.")
        text = text.replace('motivation: ""', "motivation:").replace("motivation:", 'motivation: "Maps save lives"')
        for key, value in props.items():
            text = re.sub(rf"(?m)^{key}:.*$", f"{key}: {value}", text)
        files.write_text(index, text)
        self.dated(index, -600)
        return index

    def dated(self, path: Path, after: float) -> None:
        """Give a file a time this many seconds after now, or before it."""
        os.utime(path, (self.now + after,) * 2)

    def then_drag(self, index: Path, to: str) -> Callable[..., dict[str, str]]:
        """Claude's research, during which you move the card."""

        def answer(*_: Any) -> dict[str, str]:
            self.drag(index, to)
            return dict(NEW)

        return answer

    def drag(self, index: Path, to: str, edit: Callable[[str], str] = str) -> None:
        """Move a card as Obsidian does: the note is saved at once, with the quotes round its properties gone."""
        text = re.sub(r'(?m)^(\w+): "([^"]*)"$', r"\1: \2", index.read_text(encoding="utf-8"))
        text = edit(re.sub(r"(?m)^status:.*$", f"status: {to}", text))
        files.write_text(index, text)
        self.dated(index, 0)

    def wait(self, seconds: float) -> None:
        """Let time pass, with a look at the board every two seconds as the watcher takes them."""
        for _ in range(int(seconds // watch.POLL)):
            self.now += watch.POLL
            self.look()

    def look(self) -> None:
        if self.cfg["roles_dir"].is_dir() or not cards.any_known():
            self.assertTrue(self.watcher.look())
        else:  # its roles are away, as a disk that is taken out has them
            self.assertRaises(roles.VaultAwayError, self.watcher.look)
        self.watcher.add_pool.submit(int).result()  # what a look gave to the pools has ended
        wait(self.watcher.drafting.values())
        wait([kind.asked for kind in self.watcher.waits.values() if kind.asked])

    def moved_back(self, index: Path, to: str, edit: Callable[[str], str] = str) -> None:
        """The watcher has seen the card where it is, then you move it, and well over a minute passes."""
        self.wait(6)
        self.drag(index, to, edit)
        self.wait(MINUTE + 10)

    # ---------- what became of it ----------

    def note(self, index: Path, name: str = roles.APPLICATION) -> str:
        return (index.parent / f"{name}.md").read_text(encoding="utf-8")

    def status(self, index: Path) -> str:
        return Role(index, False, index.read_text(encoding="utf-8")).value("status")

    def log_of(self, index: Path) -> str:
        """The Log of its Application note, without the dates, in the words of the earlier layout."""
        log = roles.sections(self.note(index))[1].get(roles.LOG, "")
        if self.EARLIER:
            return re.sub(r"(?m)^- \d{4}-\d\d-\d\d: ", "- ", log)
        lines = re.findall(r"(?m)^- \*\*\d\d:\d\d\*\* (.+)$", log)
        return "\n".join(f"- {line[0].lower()}{line[1:]}" for line in reversed(lines))

    def wants(self, index: Path) -> list[str]:
        """What a draft would aim at."""
        return draft.top_wants(layout.working_notes(index.parent))

    def documents(self, index: Path) -> list[str]:
        return [name for name in DRAFTED if (index.parent / name).exists()]

    def in_bin(self, name: str = ROLE) -> dict[str, list[str]]:
        """What the bin has of a role: the files in each item, by what the item is called."""
        home = self.root / ".bin" / name
        items = sorted(home.iterdir()) if home.is_dir() else []
        return {i.name[18:]: sorted(p.name for p in i.iterdir() if p.name != binned.ABOUT) for i in items}

    def binned_text(self, what: str, name: str) -> str:
        [item] = [i for i in (self.root / ".bin" / ROLE).iterdir() if i.name.endswith(what)]
        return (item / name).read_text(encoding="utf-8")

    def assert_yours_is_there(self, index: Path) -> None:
        text = index.read_text(encoding="utf-8")
        self.assertIn("I met their designer.", text)
        self.assertIn("Maps save lives", text)

    def assert_nothing_went(self, index: Path) -> None:
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertEqual(self.in_bin(), {})
        self.assertIn(WANTED, self.note(index, self.prepared))
        self.claude.assert_not_called()


# ---------- smaller boards for the tests of the watcher ----------


class RoleBoard(unittest.TestCase):
    """A board of role folders in a temporary folder. No tests of its own."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.roles = Path(self.tmp.name) / "Roles"
        self.roles.mkdir()
        self.cfg = CFG | {"roles_dir": self.roles, "draft_workers": 2, "run_times": ["10:00"], "run_days": "daily"}
        claude_answers(self)
        no_wait_for_the_disk(self)

    def role(self, name: str, status: str, settled: bool = True) -> Path:
        index = self.roles / name / "Index.md"
        index.parent.mkdir(parents=True)
        index.write_text(f'---\ncompany: "{name}"\nstatus: {status}\n---\n', encoding="utf-8")
        if settled:
            long_ago = time.time() - 60
            os.utime(index, (long_ago, long_ago))
        return index

    def watcher(self) -> watch.Watcher:
        w = watch.Watcher(self.cfg)
        self.addCleanup(w.pool.shutdown)
        return w


class HeldPool:
    """The adding pool, run by the test: work submitted waits until run_next, so no thread decides the order."""

    def __init__(self) -> None:
        self.waiting: list[tuple[Future[Any], Any, tuple[Any, ...]]] = []

    def submit(self, fn: Any, *args: Any) -> Future[Any]:
        future: Future[Any] = Future()
        self.waiting.append((future, fn, args))
        return future

    def run_next(self) -> None:
        future, fn, args = self.waiting.pop(0)
        try:
            future.set_result(fn(*args))
        except BaseException as e:  # noqa: BLE001 - a real pool keeps any exception, for the watcher to find
            future.set_exception(e)

    def shutdown(self, wait: bool = True) -> None:
        del wait


class StubBoard(unittest.TestCase):
    """A board in a temporary folder, with Claude's work, the alerts and the clock faked, for cards you add."""

    def setUp(self) -> None:
        from rolecrawl import add
        from rolecrawl.one_advert import Outcome

        self.add, self.Outcome = add, Outcome
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tracker = Path(self.tmp.name) / "Job Search"
        self.roles = self.tracker / "Roles"
        self.roles.mkdir(parents=True)
        self.cfg = CFG | {
            "roles_dir": self.roles,
            "vault": self.tmp.name,
            "tracker_dir": self.tracker,
            "apps_dir": None,
            "roles_folder": "Job Search/Roles",
            "evidence_file": str(EVIDENCE),
            "draft_workers": 1,
        }
        self.t = 1000.0  # the watcher's own clock, faked: no test waits for real time
        self.addCleanup(saved_files.saved("watch.json").unlink, missing_ok=True)  # it knows each link that was added
        self.send = self.enter(mock.patch.object(notify, "send"))
        claude_answers(self)
        no_wait_for_the_disk(self)
        self.set_status = self.enter(mock.patch.object(draft, "set_status", wraps=draft.set_status))

    def enter(self, patcher: Any) -> mock.Mock:
        started: mock.Mock = patcher.start()
        self.addCleanup(patcher.stop)
        return started

    def stub(
        self, name: str = "Acme", status: str = "To add", advert: str = "https://jobs.example.com/a/1", **more: str
    ) -> Path:
        """A card you add as Obsidian makes one with the plus on To add, then filled in."""
        body = more.pop("body", "")
        keys = {"status": status, "location": "", "advert": advert, "draft_when_added": "", **more}
        p = self.roles / f"{name}.md"
        p.write_text(
            "---\n" + "".join(f"{k}: {v}".rstrip() + "\n" for k, v in keys.items()) + "---\n" + body, encoding="utf-8"
        )
        return p

    def role(self, name: str = "Acme, Engineer - UK", archived: bool = False) -> Path:
        index = self.tracker / ("Archive" if archived else "Roles") / name / "Index.md"
        index.parent.mkdir(parents=True)
        index.write_text('---\ncompany: "Acme"\nrole: "Engineer"\nstatus: "Shortlisted"\n---\n', encoding="utf-8")
        long_ago = time.time() - 60
        os.utime(index, (long_ago, long_ago))
        return index

    def watcher(self) -> watch.Watcher:
        w = watch.Watcher(self.cfg)
        w.clock = lambda: self.t
        w.add_pool.shutdown()
        # Each add runs only when done() says, so whether a look finds it finished never rests on a thread.
        w.add_pool = HeldPool()  # type: ignore[assignment]
        self.addCleanup(w.pool.shutdown)
        return w

    def waiting_line(self) -> str:
        """Which work waits for the AI, and why, as Status.md says it."""
        return ": ".join(waits(status_lines(self.tracker / "Status.md")))

    def settled(self, w: watch.Watcher) -> None:
        """Two looks, STUB_SETTLE apart on the watcher's clock, as when you have finished typing."""
        w.look()
        self.t += watch.STUB_SETTLE
        w.look()

    def done(self, w: watch.Watcher) -> None:
        """Run the add that started, then let the watcher report it."""
        assert w.adding is not None
        pool: HeldPool = w.add_pool  # type: ignore[assignment]
        self.assertEqual(len(pool.waiting), 1)  # one stub at a time
        pool.run_next()
        w.finished_adding()
        w.tell_not_added()

    def add_advert(self, **result: Any) -> mock.Mock:
        r = self.add.Result(**({"outcome": self.add.ADDED} | result))
        return self.enter(mock.patch.object(self.add, "add_advert", return_value=r))

    def status_calls(self, stub: Path) -> list[tuple[str, str, dict[str, Any] | None]]:
        return [
            (c.args[1], c.kwargs.get("only_from", c.args[2] if len(c.args) > 2 else None), c.kwargs.get("fields"))
            for c in self.set_status.call_args_list
            if c.args[0] == stub
        ]


def answer(body: str = "ok", status: int = 200, url: str = "https://page.example/") -> Any:
    resp = mock.MagicMock()
    resp.geturl.return_value = url
    resp.__enter__.return_value = resp
    resp.read1.side_effect = io.BytesIO(body.encode()).read1
    resp.read.side_effect = AssertionError("a body is read with read1, so that a slow one is noticed")
    resp.status, resp.length = status, 0  # nothing is left to come
    return resp


class Clock:
    """time.monotonic and time.sleep on a clock of their own, so a test waits for nothing. `of_day` is its time.time."""

    def __init__(self) -> None:
        self.now = 1000.0

    def of_day(self) -> float:
        return 1_800_000_000 + self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


CEILING = 1024 * 1024  # a fake endless body refuses to serve more than this


class Stream(io.RawIOBase):
    """A server's side of a connection: `head`, then `body`, then `endless` bytes of padding when asked for."""

    def __init__(
        self, head: bytes, body: bytes = b"", endless: bool = False, drip: Callable[[], None] | None = None
    ) -> None:
        self.data = io.BytesIO(head + body)
        self.head, self.drip = len(head), drip
        self.endless = endless
        self.served = 0

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        if self.drip and self.data.tell() < self.head:  # the headers all at once
            buffer = memoryview(buffer)[: self.head - self.data.tell()]
        elif self.drip:  # one byte of the body at a time
            self.drip()
            buffer = memoryview(buffer)[:1]
        n = self.data.readinto(buffer)
        if not n and self.endless:
            if self.served > CEILING:
                raise AssertionError(f"read past {CEILING} bytes: the body is not being cut off")
            buffer[:] = b"x" * len(buffer)
            n = len(buffer)
        self.served += n
        return n


class FakeNet:
    """The network as the tests see it: a resolver answering from `names`, and sockets served from `pages`.

    `names` maps a host to its addresses, or to a list of answers given in turn. `pages` maps "host/path" to
    (status, headers, body). Nothing here opens a real socket or asks a real resolver.
    """

    def __init__(self, names: dict[str, Any], pages: dict[str, tuple[int, dict[str, str], bytes]]) -> None:
        self.names = names
        self.pages = pages
        self.looked_up: list[str] = []
        self.connected: list[str] = []
        self.ports: list[int] = []  # of each address connected to
        self.streams: list[Stream] = []
        self.endless = False
        self.drip: Callable[[], None] | None = None  # called for each byte of a body sent on its own
        self.drips_headers = False  # whether `drip` counts for each byte of the headers too
        self.refuses: OSError | None = None  # what a connection fails with
        self.silent: Callable[[float], None] | None = None  # called with the seconds waited for one that never answers
        self.limits: list[Any] = []  # the seconds each connection may wait for a read
        # This computer's IPv4 and IPv6 address, or None where it has none.
        self.own: tuple[str | None, str | None] = ("192.168.1.20", "2a02:c7f:1:1::20")

    def getaddrinfo(self, host: str, port: int, *_: Any) -> list[Any]:
        self.looked_up.append(host)
        try:
            answer: Any = [str(ipaddress.ip_address(host))]
        except ValueError:
            answer = self.names[host]
        if answer is None:
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        if answer and isinstance(answer[0], list):  # answers given in turn
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        kept = port & 0xFFFF  # as glibc does, which refuses no port
        return [
            (socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, kept)) for ip in answer
        ]

    def asked(self) -> Any:
        """A socket that sends nothing, and says which address this computer would send from (connections.is_at_home)."""
        sock = mock.MagicMock()
        sock.__enter__.return_value = sock

        def connect(to: Any) -> None:
            own = self.own[":" in to[0] and "." not in to[0]]
            if own is None:
                raise OSError(errno.ENETUNREACH, "Network is unreachable")
            sock.getsockname.return_value = (f"::ffff:{own}" if "::ffff:" in to[0] else own, 40000)

        sock.connect.side_effect = connect
        return sock

    def socket(self, _family: int = socket.AF_INET, kind: int = socket.SOCK_STREAM, *_: Any) -> Any:
        if kind == socket.SOCK_DGRAM:
            return self.asked()
        net = self

        class Sock:
            sent = b""

            def settimeout(self, seconds: Any) -> None:
                net.limits.append(seconds)

            def setsockopt(self, *_: Any) -> None:
                pass

            def connect(self, sockaddr: Any) -> None:
                if net.refuses:
                    raise net.refuses
                if net.silent:
                    net.silent(net.limits[-1])
                    raise TimeoutError
                net.connected.append(sockaddr[0])
                net.ports.append(sockaddr[1])

            def sendall(self, data: bytes) -> None:
                self.sent += data

            def makefile(self, *_: Any) -> Any:
                lines = self.sent.decode().split("\r\n")
                path = lines[0].split()[1]
                host = next(h.split(":", 1)[1].strip() for h in lines if h.lower().startswith("host:"))
                status, headers, body = net.pages.get(f"{host}{path}", (404, {}, b""))
                head = f"HTTP/1.1 {status} X\r\n" + "".join(f"{k}: {v}\r\n" for k, v in headers.items())
                if net.endless:
                    head += "Connection: close\r\n\r\n"  # no length: read until the server stops
                else:
                    head += f"Content-Length: {len(body)}\r\n\r\n"
                stream = Stream(head.encode(), body, endless=net.endless, drip=net.drip)
                stream.head = 0 if net.drips_headers else stream.head
                net.streams.append(stream)
                self.recv_into = stream.readinto
                return io.BufferedReader(stream)

            def close(self) -> None:
                pass

        return Sock()

    def __enter__(self) -> FakeNet:
        self.patches = [
            mock.patch("socket.getaddrinfo", side_effect=self.getaddrinfo),
            mock.patch("socket.socket", side_effect=self.socket),
            mock.patch("socket.create_connection", side_effect=AssertionError("a second lookup")),
            mock.patch("time.sleep"),
        ]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *_: Any) -> None:
        for p in reversed(self.patches):
            p.stop()


PUBLIC = "93.184.215.14"


def page(body: str = "page", status: int = 200, **headers: str) -> tuple[int, dict[str, str], bytes]:
    return status, headers, body.encode()


def read(ats: str, payload: Any) -> list[dict[str, Any]]:
    """The listings a board reader makes from one saved API answer."""
    with (
        mock.patch.object(sources, "must_json", return_value=payload),
        mock.patch.object(web, "get_json", return_value=payload),
    ):
        return platforms.board({"ats": ats, "slug": "acme"})


# What Workday's search finds: only titles that could pass the gate are read in full.
WORKDAY_FOUND = [
    {"title": "Frontend Engineer", "externalPath": "/job/Frontend-Engineer_1", "postedOn": None},
    {"title": "Sales Manager", "externalPath": "/job/Sales_2"},
    {"title": "Web Developer", "externalPath": "/job/Web_3", "locationsText": "2 Locations", "timeType": "Part time"},
]


def answered(pages: dict[str, Any]) -> tuple[list[tuple[str, dict[str, Any]]], Any]:
    """A stand-in for web.get that answers from `pages`, and the list of what it was asked."""
    asked: list[tuple[str, dict[str, Any]]] = []

    def get(url: str, **kw: Any) -> str | None:
        asked.append((url, kw))
        page = pages.get(url)
        return page if page is None or isinstance(page, str) else json.dumps(page)

    return asked, get


def board(
    ats: str, pages: dict[str, Any], slug: str = "acme", why: web.Refusal = web.Refusal.GONE, **entry: str
) -> tuple[list[Any], list[Any]]:
    """The listings `ats.board` makes from `pages`, and every request it made, in order."""
    asked, get = answered(pages)
    with (
        mock.patch.object(web, "get", side_effect=get),
        mock.patch.object(ats_workday, "workday_search", return_value=WORKDAY_FOUND),
        mock.patch.object(web, "why_no_answer", return_value=why),  # for a page not in `pages`
    ):
        jobs = platforms.board({"ats": ats, "slug": slug, **entry})
    return jobs, [url for url, _ in asked]


PLATFORMS = Path(__file__).parent / "platforms"
SAVED: dict[str, dict[str, Any]] = tomllib.loads((PLATFORMS / "answers.toml").read_text(encoding="utf-8"))

type Request = dict[str, Any]  # a request: its address, its headers and what it sent
type Answers = Callable[[Request], tuple[int, str, str]]  # for a request: a status, where it leads, and a body


def platform_board(
    name: str, answers: Answers, read: Callable[[dict[str, str]], list[Job]] = platforms.board
) -> tuple[list[Job] | sources.SourceDownError, list[Request]]:
    """What `read` gives for the company in answers.toml, or the reason it gives none, and each request.

    The answers come in where a connection would be, so everything above it runs: statuses, redirects and pace.
    """
    asked: list[Request] = []

    def opened(_handler: Any, req: Any) -> http.client.HTTPResponse:
        status, leads_to, body = 404, "", ""  # as for a site with no robots.txt
        if not req.full_url.endswith("/robots.txt"):
            headers = {k.lower(): v for k, v in req.header_items() if k not in ("User-agent", "Host", "Content-length")}
            asked.append({"url": req.full_url, "headers": headers, "sent": (req.data or b"").decode()})
            status, leads_to, body = answers(asked[-1])
        head = f"HTTP/1.1 {status} X\r\n" + (f"Location: {leads_to}\r\n" if leads_to else "") + "\r\n"
        sent = io.BytesIO(head.encode() + body.encode())
        found = http.client.HTTPResponse(mock.Mock(makefile=lambda *_: sent))
        found.begin()
        found.url = req.full_url
        found.msg = found.reason  # type: ignore[assignment]  # urllib puts the reason there
        return found

    forget_sites()
    with (
        mock.patch.object(connections._GuardedHTTPSHandler, "https_open", opened),
        mock.patch.object(ats_workday, "date", mock.Mock(today=lambda: SAVED[name].get("fetched"))),
        mock.patch.object(web, "_keep_robots"),
        mock.patch("time.sleep"),
        mock.patch.object(pace, "_log"),
    ):
        try:
            return read({"ats": name, "slug": SAVED[name]["company"]}), asked
        except sources.SourceDownError as e:
            return e, asked


def saved_answers(name: str) -> Answers:
    """A platform's answers as they were saved, each to the request that it was the answer to."""
    saved = {(a["url"], a.get("sent", "")): PLATFORMS / name / a["file"] for a in SAVED[name]["asked"]}
    return lambda asked: (200, "", saved[asked["url"], asked["sent"]].read_text(encoding="utf-8"))


def ld_json(*postings: dict[str, Any]) -> str:
    """A page carrying schema.org JobPosting markup for each posting."""
    blocks = "".join(
        f'<script type="application/ld+json">{json.dumps(p | {"@type": "JobPosting"})}</script>' for p in postings
    )
    return f"<html><head>{blocks}</head><body>Jobs</body></html>"
