"""Tests for no_network.py: a test that reaches for another computer fails, whatever the code under it does with the error.

And for tests/__init__.py, which stops when rolecrawl was loaded before it.
"""

from __future__ import annotations

import http.client
import http.server
import os
import re
import socket
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rolecrawl import files

from . import NETWORK, no_network, test_review
from .support import LocalServer

# A file of tests to run in a process of its own. Every error in it is swallowed, as code that expects dead sites does.
SAMPLE = f"""
import os, socket, subprocess, sys, threading, unittest
sys.path.insert(0, {str(files.ROOT)!r})
import tests

def reach(host):
    try:
        socket.create_connection((host, 443), timeout=1)
    except Exception:
        pass

class Swallowed(unittest.TestCase):
    def test_a_quiet_one(self):
        self.assertTrue(True)

    def test_reach_here(self):
        reach("in-the-test.example")

    def test_reach_in_a_thread(self):
        thread = threading.Thread(target=reach, args=["in-a-thread.example"])
        thread.start()
        thread.join()

    def test_reach_in_a_child(self):
        code = "import socket\\ntry:\\n    socket.gethostbyname('in-a-child.example')\\nexcept Exception:\\n    pass"
        subprocess.run([sys.executable, "-c", code], env={{"SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}}, check=True)

    def test_reach_in_a_cleanup(self):
        self.addCleanup(reach, "in-a-cleanup.example")

class Uncaught(unittest.TestCase):
    def test_reach(self):
        socket.gethostbyname("uncaught.example")

class UncaughtInASubTest(unittest.TestCase):
    def test_reach(self):
        with self.subTest("a part"):
            socket.gethostbyname("uncaught.example")

class UncaughtSetUp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        socket.gethostbyname("uncaught.example")

    def test_never_run(self):
        self.assertTrue(True)

class UncaughtCleanup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(socket.gethostbyname, "uncaught.example")

    def test_a_quiet_one(self):
        self.assertTrue(True)

class Bounds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reach("in-the-set-up.example")

    @classmethod
    def tearDownClass(cls):
        reach("in-the-tear-down.example")

    def test_a_quiet_one(self):
        self.assertTrue(True)

class Last(unittest.TestCase):
    def test_a_quiet_one(self):
        unittest.addModuleCleanup(reach, "after-the-last-test.example")
"""

LOOKUP = ("socket.gethostbyname", "api.example")  # what Python tells an audit hook before it asks for a name


class TestsComeFirst(unittest.TestCase):
    """rolecrawl works out its folders as it is loaded, so before tests/__init__.py they would be yours."""

    def started(self, code: str) -> subprocess.CompletedProcess[str]:
        """What this code does in a process of its own, whose home is empty."""
        home = self.enterContext(tempfile.TemporaryDirectory())
        env = {name: value for name, value in os.environ.items() if not name.startswith(("XDG_", "ROLECRAWL_"))}
        env |= {"HOME": home, "USERPROFILE": home, "PYTHONPATH": str(files.ROOT / "src")}
        done = subprocess.run(
            [sys.executable, "-c", code],
            cwd=files.ROOT,
            env=env,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=60,
        )
        self.assertEqual(list(Path(home).iterdir()), [])
        return done

    def test_rolecrawl_loaded_before_the_tests_is_a_stop_that_says_what_to_do(self) -> None:
        for first in ("saved_files", "schedule", "check_docs", "watch"):
            with self.subTest(first):
                done = self.started(f"from rolecrawl import {first}; import tests; print('went on')")
                self.assertEqual((done.returncode, done.stdout), (1, ""))
                self.assertIn("Start the tests with python3 -m unittest, or import tests first.", done.stderr)
                self.assertNotIn("Traceback", done.stderr)

    def test_with_the_tests_first_its_folders_are_theirs(self) -> None:
        done = self.started("import tests; from rolecrawl import saved_files; print(saved_files.STATE)")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("rolecrawl-tests-", done.stdout)


class NoNetwork(unittest.TestCase):
    """Nothing but this computer can be reached from a test, and a test that tried fails (decision 0073)."""

    def sample(self, *names: str) -> subprocess.CompletedProcess[str]:
        """The run of SAMPLE, with no guard but the one that its own import of tests starts."""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "sample.py").write_text(SAMPLE, encoding="utf-8")
            return subprocess.run(
                [sys.executable, "-E", "-m", "unittest", *names],  # -E: without the guard that this process gives it
                cwd=tmp,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=60,
            )

    def test_every_way_to_another_computer_is_refused_by_name_and_by_address(self) -> None:
        def udp(call: Callable[[socket.socket], Any]) -> Callable[[], Any]:
            def tried() -> None:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    call(s)

            return tried

        for host, reach in (
            ("jobs.example", lambda: socket.create_connection(("jobs.example", 443))),
            ("jobs.example", lambda: http.client.HTTPSConnection("jobs.example", timeout=1).connect()),
            ("jobs.example", lambda: socket.gethostbyname("jobs.example")),
            ("192.0.2.1", lambda: socket.gethostbyaddr("192.0.2.1")),
            ("192.0.2.1", lambda: socket.getnameinfo(("192.0.2.1", 443), 0)),
            ("192.0.2.1", udp(lambda s: s.connect(("192.0.2.1", 443)))),
            ("192.0.2.1", udp(lambda s: s.connect_ex(("192.0.2.1", 443)))),
            ("192.0.2.1", udp(lambda s: s.sendto(b"x", ("192.0.2.1", 53)))),
        ):
            with self.subTest(host):
                with self.assertRaises(no_network.ReachedError) as refused:
                    reach()
                said = str(refused.exception)
                self.assertIn(f"{self.id()} tried to reach {host}, from {__file__}:", said)
                self.assertIn(no_network.WHAT_TO_DO, said)
                self.assertEqual(len(NETWORK.taken()), 1)  # taken, or this test fails too

    def test_a_server_on_this_computer_is_reached_by_its_name_and_its_address(self) -> None:
        server = LocalServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
        self.addCleanup(server.server_close)
        for host in ("127.0.0.1", "localhost"):
            with self.subTest(host):
                socket.create_connection((host, server.server_port), timeout=10).close()
        ours, theirs = socket.socketpair()
        ours.close()
        theirs.close()
        self.assertEqual(NETWORK.taken(), [])

    def test_a_test_fails_when_the_error_is_swallowed_in_it_in_a_thread_or_in_a_child(self) -> None:
        done = self.sample("sample.Swallowed")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(
            sorted(re.findall(r"^FAIL: (\w+)", done.stderr, re.M)),
            ["test_reach_here", "test_reach_in_a_child", "test_reach_in_a_cleanup", "test_reach_in_a_thread"],
        )
        for host in ("in-the-test", "in-a-thread", "in-a-child", "in-a-cleanup"):
            self.assertIn(f"tried to reach {host}.example, from ", done.stderr)
        self.assertIn("sample.Swallowed.test_reach_here tried to reach", done.stderr)
        self.assertIn(no_network.WHAT_TO_DO, done.stderr)

    def test_an_error_that_nobody_catches_is_told_once(self) -> None:
        for name, failed in (
            ("Uncaught", "failures"),
            ("UncaughtInASubTest", "failures"),
            ("UncaughtSetUp", "errors"),
            ("UncaughtCleanup", "errors"),
        ):
            with self.subTest(name):
                done = self.sample(f"sample.{name}")
                self.assertNotEqual(done.returncode, 0, done.stderr)  # Python 3.12 gives 5 when no test began
                self.assertIn(f"\nFAILED ({failed}=1)\n", done.stderr)
                self.assertEqual(done.stderr.count("tried to reach uncaught.example"), 1, done.stderr)

    def test_what_the_bounds_of_a_class_tried_fails_the_class_and_no_test(self) -> None:
        done = self.sample("sample.Bounds", "sample.Last")
        self.assertEqual(
            re.findall(r"^(?:FAIL|ERROR): .+", done.stderr, re.M), ["ERROR: tearDownClass (sample.Bounds)"]
        )
        for host in ("in-the-set-up", "in-the-tear-down"):
            self.assertIn(
                f"something outside the tests of sample.Bounds tried to reach {host}.example, from ", done.stderr
            )

    def test_the_run_fails_when_something_reaches_out_after_the_last_test(self) -> None:
        done = self.sample("sample.Last")
        self.assertIn("\nOK\n", done.stderr)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("outside a test tried to reach after-the-last-test.example, from ", done.stderr)

    def test_the_golden_cases_reach_their_ai_and_no_test_after_them_does(self) -> None:
        golden = test_review.GoldenReview("test_claude_includes_or_excludes_each_golden_advert_as_recorded")
        golden.setUp()
        try:
            sys.audit(*LOOKUP)
            self.assertEqual(self.child_looks_up().returncode, 0)
        finally:
            golden.doCleanups()
        self.assertRaises(no_network.ReachedError, sys.audit, *LOOKUP)
        self.assertIn("ReachedError: a Python that the test started tried to reach", self.child_looks_up().stderr)
        self.assertEqual(len(NETWORK.taken()), 2)

    def child_looks_up(self) -> subprocess.CompletedProcess[str]:
        """A Python started now that says what one says before a lookup, and asks for nothing."""
        return subprocess.run(
            [sys.executable, "-c", f"import sys; sys.audit(*{LOOKUP})"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
