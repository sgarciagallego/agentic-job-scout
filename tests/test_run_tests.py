"""Tests for scripts/run_tests.py: every file of tests runs, and none can fail unseen."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

from rolecrawl import files

PASSES = """
import unittest
class Fine(unittest.TestCase):
    def test_one(self): pass
    def test_two(self): pass
"""


def runner() -> ModuleType:
    spec = importlib.util.spec_from_file_location("run_tests", files.ROOT / "scripts" / "run_tests.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # a dataclass looks its module up while it is defined, before Python 3.15
    spec.loader.exec_module(module)
    return module


class SideBySide(unittest.TestCase):
    def run_with(self, *argv: str, **tests: str) -> tuple[int, str]:
        """The exit code and what was printed, for a project with these files of tests."""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tests").mkdir()
            for name, text in tests.items():
                (Path(tmp) / "tests" / f"{name}.py").write_text(text, encoding="utf-8")
            out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
            with contextlib.redirect_stdout(out):
                code = runner().main(argv, Path(tmp))
            out.flush()
            return code, out.buffer.getvalue().decode("utf-8", "replace")

    def test_every_file_runs_and_the_tests_are_counted(self) -> None:
        code, said = self.run_with(test_a=PASSES, test_b=PASSES, helper="raise SystemExit('not a file of tests')")
        self.assertEqual(code, 0, said)
        self.assertRegex(said, r"Ran 4 tests from 2 files in \d+s\s+OK")

    def test_two_files_run_at_once(self) -> None:
        waits = """
import pathlib, time, unittest
class Meets(unittest.TestCase):
    def test_the_other_file_is_here_too(self):
        pathlib.Path("{me}").touch()
        until = time.monotonic() + 30
        while not pathlib.Path("{other}").exists():
            self.assertLess(time.monotonic(), until, "the other file never started")
            time.sleep(0.05)
"""
        first, second = waits.format(me="a", other="b"), waits.format(me="b", other="a")
        code, said = self.run_with("--jobs", "2", test_a=first, test_b=second)
        self.assertEqual(code, 0, said)

    def test_a_failure_is_shown_whole_and_fails_the_run(self) -> None:
        fails = PASSES.replace("def test_two(self): pass", "def test_two(self): self.fail('the pelican is gone')")
        code, said = self.run_with(test_a=PASSES, test_b=fails)
        self.assertEqual(code, 1)
        self.assertIn("the pelican is gone", said)
        self.assertIn("FAILED: tests.test_b\n", said.replace("\r", ""))
        self.assertIn("python3 -m unittest tests.test_b", said)

    def test_a_file_that_ends_before_its_result_fails_the_run(self) -> None:
        for how in ("import os; os._exit(0)", "import nowhere_at_all"):
            with self.subTest(how):
                code, said = self.run_with(test_a=PASSES, test_b=how)
                self.assertEqual(code, 1, said)
                self.assertIn("FAILED: tests.test_b", said)

    def test_what_was_skipped_passes_and_is_counted(self) -> None:
        skipped = PASSES.replace("class Fine", "@unittest.skip('not on this system')\nclass Fine")
        code, said = self.run_with(test_a=skipped, test_b=skipped, test_c=PASSES)
        self.assertEqual(code, 0, said)
        self.assertIn("OK (skipped=4)", said)

    def test_no_file_of_tests_is_a_failure(self) -> None:
        self.assertEqual(self.run_with(helper="")[0], 1)

    def test_verbose_names_every_test(self) -> None:
        self.assertNotIn("test_one", self.run_with(test_a=PASSES)[1])
        self.assertIn("test_one", self.run_with("--verbose", test_a=PASSES)[1])

    def test_it_finds_the_files_that_unittest_finds(self) -> None:
        found = {test.__class__.__module__ for test in every(unittest.TestLoader().discover(str(files.ROOT)))}
        self.assertEqual(found - {"unittest.loader"} - set(runner().files_of_tests(files.ROOT)), set())


def every(suite: unittest.TestSuite) -> list[unittest.TestCase]:
    return [test for part in suite for test in (every(part) if isinstance(part, unittest.TestSuite) else [part])]


class InCI(unittest.TestCase):
    def test_one_job_still_runs_every_test_in_one_process(self) -> None:
        # Side by side, a test that leaves something behind for another file's is never found.
        ci = (files.ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        whole = re.search(r"- if: matrix\.python == '([\d.]+)'\n +run: coverage run -m unittest\n", ci)
        assert whole, "ci.yml: one Python of the job `test` has to run `coverage run -m unittest`, in one process"
        self.assertIn(f'"{whole[1]}"', re.search(r"python: \[.*\]", ci)[0])  # type: ignore[index]


if __name__ == "__main__":
    unittest.main()
