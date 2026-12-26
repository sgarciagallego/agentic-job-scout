"""Tests for saved_files.py: the lock on the saved files, and what is written through it."""

from __future__ import annotations

import ast
import contextlib
import errno
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import (
    calibrate,
    files,
    run,
    saved_files,
)

from .support import (
    CFG,
    one_day,
    own_state_folder,
    wait_for,
)


class SavedFiles(unittest.TestCase):
    def test_every_file_with_a_folder_of_its_own_is_listed_in_files_and_folders(self) -> None:
        page = (Path(__file__).parent.parent / "docs" / "files.md").read_text(encoding="utf-8")
        for name in saved_files.SAVED_IN:
            with self.subTest(name):
                self.assertIn(f"| `{name}` |", page)


SRC = Path(__file__).resolve().parent.parent / "src"


# A second rolecrawl process, as a run or an add would be: it takes the state lock, waiting up to
# argv[1] seconds, says "held", holds it for argv[2] seconds, and exits 3 if the lock stayed busy.
OTHER_PROCESS = """
import sys, time
from rolecrawl import saved_files
saved_files.LOCK_WAIT = float(sys.argv[1])
try:
    with saved_files.locked():
        print("held", flush=True)
        time.sleep(float(sys.argv[2]))
except saved_files.StateBusyError:
    sys.exit(3)
"""


# A second process started while this one holds the lock: it finds it busy at once (exit 4 if not), says
# "busy", then waits up to 30 seconds for it, says "held" and exits 0.
WAITS_FOR_IT = """
import sys
from rolecrawl import saved_files
saved_files.LOCK_WAIT = 0
try:
    with saved_files.locked():
        sys.exit(4)
except saved_files.StateBusyError:
    print("busy", flush=True)
saved_files.LOCK_WAIT = 30
with saved_files.locked():
    print("held", flush=True)
"""


# A process killed halfway through changing seen.json, with the lock held.
KILLED_MIDWAY = """
import time
from rolecrawl import saved_files

def change(now):
    print("held", flush=True)
    time.sleep(30)
    return now + ["never saved"]

saved_files.update_state("seen.json", change, [])
"""


class StateLock(unittest.TestCase):
    """One lock keeps a run, the watcher and an add from losing each other's writes (decision 0008)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # This test's own state folder, for this process and every child it starts.
        self.state = Path(tmp.name) / "rolecrawl"
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(saved_files, "STATE", self.state))
        self.env = os.environ | {"XDG_STATE_HOME": tmp.name, "PYTHONPATH": str(SRC)}

    def other_process(self, code: str, *args: str) -> subprocess.Popen[str]:
        """Start a second process and wait until it holds the lock. It is killed when the test ends."""
        child = subprocess.Popen(
            [sys.executable, "-c", code, *args],
            env=self.env,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert child.stdout is not None
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        self.assertEqual(child.stdout.readline().strip(), "held")
        return child

    def other_process_can_lock(self) -> bool:
        """Whether a second process takes the lock at once (exit 0) or finds it busy (exit 3)."""
        code = subprocess.run(
            [sys.executable, "-c", OTHER_PROCESS, "0", "0"], env=self.env, capture_output=True, timeout=30, check=False
        ).returncode
        self.assertIn(code, (0, 3))
        return code == 0

    def test_a_second_process_waits_then_gives_up_with_a_message(self) -> None:
        self.other_process(OTHER_PROCESS, "5", "30")
        start = time.monotonic()
        with (
            mock.patch.object(saved_files, "LOCK_WAIT", 0.6),
            self.assertRaises(saved_files.StateBusyError) as stop,
            saved_files.locked(),
        ):
            self.fail("took a lock another process holds")
        self.assertGreaterEqual(time.monotonic() - start, 0.6)
        self.assertIn("Try again in a minute", str(stop.exception))
        self.assertIn("such as a run or the watcher, kept its shared files busy for 0.6 seconds", str(stop.exception))

    def test_a_note_waits_ten_seconds_for_a_lock_that_hangs_where_any_other_file_waits_a_minute(self) -> None:
        waited = 0.0

        def sleep(seconds: float) -> None:  # no real waiting: the clock of the lock is this one
            nonlocal waited
            waited += seconds

        clock = mock.Mock(monotonic=lambda: waited, sleep=sleep)
        files.make_dir(self.state)
        with (self.state / saved_files.LOCK_FILE).open("wb") as other, mock.patch.object(saved_files, "time", clock):
            saved_files._take_os_lock(other.fileno())  # as another program: each opening of the file has its own lock
            with saved_files.note_lock():
                self.assertFalse(saved_files.holding_lock())  # the note is written without it
            self.assertEqual(round(waited), 10)
            waited = 0.0
            with self.assertRaises(saved_files.StateBusyError), saved_files.locked():
                self.fail("took a lock another program holds")
            self.assertEqual(round(waited), 60)

    def test_a_second_process_gets_the_lock_once_the_first_lets_go(self) -> None:
        self.other_process(OTHER_PROCESS, "5", "0.5")
        with mock.patch.object(saved_files, "LOCK_WAIT", 10), saved_files.locked():
            self.assertTrue(saved_files.holding_lock())

    # These two run the real lock in two processes: fcntl here, msvcrt on Windows, where CI runs them too.
    def test_a_second_process_waits_and_gives_up_while_the_lock_is_held(self) -> None:
        with saved_files.locked():
            start = time.monotonic()
            child = subprocess.run(
                [sys.executable, "-c", OTHER_PROCESS, "1", "0"],
                env=self.env,
                capture_output=True,
                timeout=30,
                check=False,
            )
            waited = time.monotonic() - start
        self.assertEqual(child.returncode, 3, child.stderr)  # StateBusyError, after waiting its second
        self.assertGreaterEqual(waited, 1)

    def test_a_second_process_gets_the_lock_once_this_one_lets_go(self) -> None:
        with saved_files.locked():
            child = subprocess.Popen(
                [sys.executable, "-c", WAITS_FOR_IT],
                env=self.env,
                stdout=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            assert child.stdout is not None
            self.addCleanup(child.stdout.close)
            self.addCleanup(child.wait)
            self.addCleanup(child.kill)
            self.assertEqual(child.stdout.readline().strip(), "busy")  # it tried while this process held it
        self.assertEqual(child.stdout.readline().strip(), "held")
        self.assertEqual(child.wait(timeout=30), 0)

    def test_a_process_killed_holding_the_lock_leaves_nothing_behind(self) -> None:
        saved_files.update_state("seen.json", lambda now: [*now, "kept"], [])
        child = self.other_process(KILLED_MIDWAY)
        child.kill()
        child.wait(timeout=60)
        # Free at once. Windows frees a killed process's locked region only when "system resources" allow
        # (Microsoft's LockFileEx), so there it may take a moment.
        with mock.patch.object(saved_files, "LOCK_WAIT", 5 if sys.platform == "win32" else 0), saved_files.locked():
            self.assertEqual(saved_files.load_state("seen.json", None), ["kept"])  # the old file, whole
        self.assertTrue((self.state / "state.lock").exists())  # never deleted, so every process locks this one
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), ["seen.json", "state.lock"])

    def test_the_same_thread_can_take_the_lock_again_and_holds_it_until_the_outer_one_ends(self) -> None:
        with saved_files.locked():
            with saved_files.locked():
                self.assertTrue(saved_files.holding_lock())
            self.assertTrue(saved_files.holding_lock())
            self.assertFalse(self.other_process_can_lock())
        self.assertFalse(saved_files.holding_lock())
        self.assertTrue(self.other_process_can_lock())

    def test_another_thread_waits_its_turn_then_gives_up(self) -> None:
        holding, done = threading.Event(), threading.Event()

        def hold() -> None:
            with saved_files.locked():
                holding.set()
                wait_for(done)

        thread = threading.Thread(target=hold)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(done.set)
        wait_for(holding)
        self.assertFalse(saved_files.holding_lock())  # held, but by the other thread
        with (
            mock.patch.object(saved_files, "LOCK_WAIT", 0.3),
            self.assertRaises(saved_files.StateBusyError),
            saved_files.locked(),
        ):
            self.fail("two threads held the lock at once")
        done.set()
        thread.join()
        with saved_files.locked():
            self.assertTrue(saved_files.holding_lock())

    def test_a_process_started_while_the_lock_is_held_waits_and_never_keeps_it(self) -> None:
        # As the watcher starts a run: the child waits while the parent holds the lock, and inherits none of it.
        with saved_files.locked():
            self.assertFalse(self.other_process_can_lock())
            sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], env=self.env)
            self.addCleanup(sleeper.wait)
            self.addCleanup(sleeper.kill)
        self.assertIsNone(sleeper.poll())  # still running, and the lock is free
        self.assertTrue(self.other_process_can_lock())

    def test_on_windows_msvcrt_locks_and_unlocks_the_first_byte(self) -> None:
        # With a stand-in for msvcrt, so it runs on every system. The two-process test uses the real one.
        calls: list[tuple[int, int, int]] = []
        held_elsewhere = {"busy": False}

        def locking(fd: int, mode: int, nbytes: int) -> None:
            calls.append((os.lseek(fd, 0, os.SEEK_CUR), mode, nbytes))
            if held_elsewhere["busy"] and mode == fake.LK_NBLCK:
                raise OSError(errno.EACCES, "Permission denied")

        fake = types.SimpleNamespace(LK_NBLCK=2, LK_UNLCK=0, locking=locking)
        with mock.patch.dict(sys.modules, {"msvcrt": fake}):
            take, give_back = saved_files._os_lock("nt")
        with (
            mock.patch.object(saved_files, "_take_os_lock", take),
            mock.patch.object(saved_files, "_give_back_os_lock", give_back),
        ):
            with saved_files.locked(), saved_files.locked():
                pass
            self.assertEqual(calls, [(0, fake.LK_NBLCK, 1), (0, fake.LK_UNLCK, 1)])
            held_elsewhere["busy"] = True
            with (
                mock.patch.object(saved_files, "LOCK_WAIT", 0.3),
                self.assertRaises(saved_files.StateBusyError),
                saved_files.locked(),
            ):
                self.fail("took a lock another process holds")

    def test_an_error_other_than_busy_is_raised_at_once(self) -> None:
        def no_locks(_fd: int) -> None:
            raise OSError(errno.ENOLCK, "No locks available")

        with (
            mock.patch.object(saved_files, "_take_os_lock", no_locks),
            self.assertRaises(OSError) as stop,
            saved_files.locked(),
        ):
            self.fail("locked without a lock")
        self.assertNotIsInstance(stop.exception, saved_files.StateBusyError)
        self.assertFalse(saved_files.holding_lock())

    def test_update_state_changes_the_file_as_it_is_now(self) -> None:
        saved_files.save_state("robots.json", {"https://a.example": 1})  # what another process saved meanwhile
        saved_files.update_state("robots.json", lambda now: now | {"https://b.example": 2}, {})
        self.assertEqual(saved_files.load_state("robots.json", {}), {"https://a.example": 1, "https://b.example": 2})

    def test_a_damaged_copy_of_what_a_site_said_is_fetched_again_and_stops_nothing(self) -> None:
        for name in saved_files.FETCHED_AGAIN:
            for held in ('{"half', "null", "[]"):
                with self.subTest(name, held=held), self.assertLogs("rolecrawl.saved_files", "WARNING") as logs:
                    saved_files.saved(name).parent.mkdir(parents=True, exist_ok=True)
                    files.write_text(saved_files.saved(name), held)
                    self.assertEqual(saved_files.load_state(name, {}), {})
                    saved_files.update_state(name, lambda now: now | {"a": 1}, {})
                self.assertIn(f"{name} is damaged, so it is started again", logs.output[0])
                self.assertEqual(saved_files.load_state(name, {}), {"a": 1})

    def test_update_state_writes_nothing_when_nothing_changed(self) -> None:
        saved_files.update_state("seen.json", lambda now: now, [])
        self.assertFalse((self.state / "seen.json").exists())


def save_state_calls(tree: ast.AST) -> list[tuple[str, ast.Call]]:
    """Every call to save_state in a module, with the function it is in."""
    found = []
    for func in ast.walk(tree):
        if isinstance(func, ast.FunctionDef | ast.AsyncFunctionDef):
            for node in ast.walk(func):
                if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == (
                    "save_state"
                ):
                    found.append((func.name, node))
    return found


class SharedStateFiles(unittest.TestCase):
    """The files a run, the watcher and an add all change are written only through update_state."""

    def test_every_file_that_the_code_saves_is_known_as_its_own(self) -> None:
        ours = set()
        for source in {*files.SHIPPED.glob("*.py")} - {files.SHIPPED / "saved_files.py", files.SHIPPED / "__main__.py"}:
            module = importlib.import_module(f"rolecrawl.{source.stem}")
            for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
                called = getattr(node.func, "id", getattr(node.func, "attr", "")) if isinstance(node, ast.Call) else ""
                if called in ("save_state", "update_state") and isinstance(node, ast.Call):
                    name = node.args[0]
                    ours.add(name.value if isinstance(name, ast.Constant) else getattr(module, ast.unparse(name)))
        self.assertLessEqual({"seen.json", "cards.json", "older-notes.json", "watch.json"}, ours)
        self.assertEqual(ours, saved_files.OURS)

    def test_the_shared_files_are_the_ones_the_design_names(self) -> None:
        self.assertEqual(
            saved_files.SHARED_STATE,
            {
                "seen.json",
                "fingerprints.json",
                "companies.json",
                "usage.json",
                "market_pay.json",
                "robots.json",
                "rests.json",
                "bin.json",
                "cards.json",
                "notices.json",
            },
        )

    def test_save_state_never_writes_a_shared_file_directly(self) -> None:
        checked = 0
        for path in sorted((SRC / "rolecrawl").glob("*.py")):
            for function, call in save_state_calls(ast.parse(path.read_text(encoding="utf-8"))):
                if path.name == "saved_files.py" and function == "update_state":
                    continue
                checked += 1
                with self.subTest(f"{path.name}, {function}"):
                    name = call.args[0]
                    # A literal name, so this test can tell which file it is.
                    self.assertIsInstance(name, ast.Constant)
                    assert isinstance(name, ast.Constant)
                    self.assertNotIn(name.value, saved_files.SHARED_STATE, "write it through saved_files.update_state")
        self.assertGreater(checked, 5)

    def test_the_check_catches_a_shared_file_saved_directly(self) -> None:
        bad = ast.parse('def remember():\n    save_state("seen.json", [])\n')
        [(function, call)] = save_state_calls(bad)
        self.assertEqual((function, call.args[0].value), ("remember", "seen.json"))  # type: ignore[attr-defined]

    def test_the_lock_file_is_listed_in_files_and_folders_with_a_local_disk(self) -> None:
        page = (Path(__file__).parent.parent / "docs" / "files.md").read_text(encoding="utf-8")
        self.assertIn(f"| `{saved_files.LOCK_FILE}` |", page)
        self.assertIn("local disk", page)


class ReviewsFiles(unittest.TestCase):
    """The day's verdicts: never half written, and a damaged file stops nothing."""

    def setUp(self) -> None:
        own_state_folder(self)
        self.folder = Path(tempfile.mkdtemp(prefix="rolecrawl-reviews-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        for module in (calibrate, run):
            self.enterContext(mock.patch.object(module, "REVIEWS", self.folder))
        self.enterContext(one_day())
        self.today = self.folder / f"{saved_files.today()}_reviewed.json"

    def save(self, *urls: str) -> None:
        run.save_verdicts([{"url": u, "verdict": {"decision": "exclude", "gaps": "Go"}} for u in urls])

    def test_a_damaged_file_is_set_aside_and_the_day_and_the_report_go_on(self) -> None:
        for n, damaged in enumerate(('[{"url": "a", "ver', "", "{}", "[1]", "null")):
            with self.subTest(damaged):
                files.write_text(self.today, damaged)
                with self.assertLogs("rolecrawl.saved_files", "WARNING") as log:
                    self.save("https://example.com/new")
                self.assertIn(str(self.today), log.output[0])
                self.assertEqual([j["url"] for j in saved_files.read_reviews(self.today)], ["https://example.com/new"])
                self.assertEqual(len(list(self.folder.glob("*.damaged*"))), n + 1)  # each kept, none written over
                files.write_text(self.today, damaged)
                with self.assertLogs("rolecrawl.saved_files", "WARNING"):
                    self.assertIn("What keeps ruling roles out?", calibrate.report(CFG | {"roles_dir": self.folder}))
                self.assertFalse(self.today.exists())
                next(self.folder.glob("*.damaged*")).unlink()

    def test_a_write_that_fails_leaves_the_verdicts_that_were_there(self) -> None:
        self.save("https://example.com/first")
        before = self.today.read_bytes()

        def write(path: Path, *_: object, **__: object) -> None:
            path.write_bytes(b"[")
            raise OSError(errno.ENOSPC, "No space left on device")

        with mock.patch.object(files, "write_text", side_effect=write), self.assertRaises(OSError):
            self.save("https://example.com/second")
        self.assertEqual(self.today.read_bytes(), before)
