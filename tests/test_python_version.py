"""Tests for the first lines that run: on a Python too old for rolecrawl, they say so in place of a traceback."""

from __future__ import annotations

import ast
import subprocess
import sys
import unittest
from unittest import mock

import rolecrawl
from rolecrawl.saved_files import ROOT

FIRST_READ = ("rolecrawl", "src/rolecrawl/__main__.py", "src/rolecrawl/__init__.py")


class OldPython(unittest.TestCase):
    def test_an_older_python_can_read_every_line_up_to_the_check(self) -> None:
        for name in FIRST_READ:
            text = (ROOT / name).read_text(encoding="utf-8")
            with self.subTest(name):
                ast.parse(text, feature_version=(3, 6))
                self.assertNotRegex(
                    text, r"(?m)^from __future__ import annotations"
                )  # Python 3.6 knows no such feature

    def test_the_message_names_the_python_it_found_and_a_way_to_get_a_later_one(self) -> None:
        with mock.patch("shutil.which", return_value=None):
            said = rolecrawl.old_python("3.9.6", "/usr/bin/python3", ["./rolecrawl", "init"])
        self.assertIn("rolecrawl needs Python 3.12 or later, and this is Python 3.9.6 at /usr/bin/python3.", said)
        self.assertIn("uv tool install rolecrawl", said)
        self.assertIn("https://docs.astral.sh/uv/", said)

    def test_a_later_python_already_on_this_computer_is_the_first_way(self) -> None:
        with mock.patch("shutil.which", side_effect=lambda name: "/x" if name == "python3.13" else None):
            clone = rolecrawl.old_python("3.9.6", "/usr/bin/python3", ["./my copy/rolecrawl", "run", "--limit", "10"])
            module = rolecrawl.old_python("3.9.6", "/usr/bin/python3", ["-m", "init"])
        self.assertIn("python3.13 './my copy/rolecrawl' run --limit 10", clone)
        self.assertIn("python3.13 -m rolecrawl init", module)
        self.assertNotIn("uv", clone)

    def test_the_check_comes_before_any_import_an_old_python_has_not(self) -> None:
        """The launcher and the module, each started for real with a Python that says it is 3.9."""
        pretend = "import runpy, sys; sys.version_info = (3, 9, 6, 'final', 0); sys.version = '3.9.6 (old)'; "
        for how in (
            f"sys.argv = ['rolecrawl', 'init']; runpy.run_path({str(ROOT / 'rolecrawl')!r}, run_name='__main__')",
            f"sys.path.insert(0, {str(ROOT / 'src')!r}); runpy.run_module('rolecrawl', run_name='__main__')",
        ):
            with self.subTest(how):
                ran = subprocess.run(
                    [sys.executable, "-c", pretend + how],
                    capture_output=True,
                    text=True,
                    check=False,
                    encoding="utf-8",
                    errors="replace",
                )
                self.assertEqual((ran.returncode, ran.stdout), (1, ""))
                self.assertTrue(ran.stderr.startswith("rolecrawl needs Python 3.12 or later"), ran.stderr)
                self.assertNotIn("Traceback", ran.stderr)
