"""What the test modules share: the golden cases, the test settings and a listing to start from.

The golden cases in tests/golden.json are real adverts with known answers. Add one whenever
the pipeline gets a role wrong: copy the listing from ~/.cache/rolecrawl/listings/<date>_listings.json
and set expect_gate ("pass" or "drop") and expect_review ("include", "exclude" or null).
"""

from __future__ import annotations

import ast
import contextlib
import errno
import hashlib
import io
import json
import logging
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Callable, Iterator, Mapping
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import ai, cards, common, files, llm, render
from rolecrawl.common import config

GOLDEN = json.loads((Path(__file__).parent / "golden.json").read_text(encoding="utf-8"))


TEST_CONFIG = Path(__file__).parent / "config.toml"

# The fictional user's evidence file, which the golden review cases are judged against.
EVIDENCE = Path(__file__).parent / "evidence.md"


EXAMPLE = files.SHIPPED / "config.example.toml"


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


def claude_answers(test: unittest.TestCase) -> mock.Mock:
    """Claude answers the question a watcher asks once a pause is over. For every board, so that no test starts it."""
    patch = mock.patch.object(llm, "out_of_reach", return_value=None)
    asked: mock.Mock = patch.start()
    test.addCleanup(patch.stop)
    return asked


def own_state_folder(test: unittest.TestCase) -> Path:
    """A folder of the test's own for every saved file and the state lock, removed when the test ends."""
    tmp = Path(tempfile.mkdtemp(prefix="rolecrawl-state-"))
    test.addCleanup(shutil.rmtree, tmp, True)
    patches: tuple[Any, ...] = (
        mock.patch.object(common, "STATE", tmp),
        mock.patch.dict(common.SAVED_IN, dict.fromkeys(common.SAVED_IN, tmp)),
        mock.patch.object(cards, "_held", {}),
        mock.patch.object(cards, "_lost", {}),
        mock.patch.object(cards, "_refused", threading.Event()),
    )
    for patch in patches:
        patch.start()
        test.addCleanup(patch.stop)
    return tmp


@contextlib.contextmanager
def one_day(*modules: Any) -> Iterator[None]:
    """Hold today's date, so that midnight never falls between two readings of it in one test.

    common.today() gives the held one, and so does `date.today()` in each of `modules` that asks for it itself.
    """
    with contextlib.ExitStack() as stack:
        for module in (common, *modules):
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
        thread.join(10)


@contextlib.contextmanager
def nothing_slow_under_the_lock() -> Iterator[list[str]]:
    """Fail every network connection, program started, call to Claude or sleep made under the state lock.

    Yields the names of the slow steps tried while the lock was held: empty when all is well. Each one
    is refused either way, as no test may reach the network or Claude.
    """
    tried: list[str] = []

    def refuse(name: str) -> Callable[..., Any]:
        def slow(*_args: Any, **_kwargs: Any) -> Any:
            if common.holding_lock():
                tried.append(name)
            raise OSError(f"{name} is refused in tests")

        return slow

    real_sleep = time.sleep

    def sleep(seconds: float) -> None:
        if common.holding_lock():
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
    from rolecrawl import common

    work = common.start_work("watcher")
    assert work is not None
    try:
        yield
    finally:
        common.end_work(work)


def section(markdown: str, words: str) -> str:
    """What a page says under the ## heading with these words, whether or not it has an emoji before them.

    It ends at the next ## heading, or at the anchor above that.
    """
    start = re.search(rf"^## (?:[^\w\s]+ )?{re.escape(words)}$", markdown, re.M)
    if not start:
        raise AssertionError(f"no ## heading says {words!r}")
    return re.split(r'^(?:<a id="[^"]+"></a>\n+)*## ', markdown[start.end() :], maxsplit=1, flags=re.M)[0]
