"""Tests for scripts/lock_requirements.py, against faked PyPI answers and a faked pip (no network)."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

from rolecrawl import files


def load() -> ModuleType:
    """scripts/lock_requirements.py, loaded as a module."""
    spec = importlib.util.spec_from_file_location("lock_requirements", files.ROOT / "scripts" / "lock_requirements.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Before Python 3.15 a dataclass looks its module up in sys.modules while the class is being made.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


lock = load()


def info(expression: str | None = None, text: str = "", classifiers: tuple[str, ...] = ()) -> dict[str, Any]:
    """PyPI's info for a release, with only the fields that say its licence."""
    return {
        "license_expression": expression,
        "license": text,
        "classifiers": [f"License :: OSI Approved :: {c}" for c in classifiers] + ["Programming Language :: Python"],
    }


class ImageLicences(unittest.TestCase):
    """A package the image ships must have a licence that can ship beside MIT (decision 0015, pull request G)."""

    def test_a_gpl_package_fails(self) -> None:
        self.assertEqual(lock.licence_problem("pkg", info("GPL-3.0-only")), "pkg is GPL-3.0-only")

    def test_an_or_passes_when_one_side_is_allowed(self) -> None:
        self.assertIsNone(lock.licence_problem("pkg", info("MIT OR GPL-3.0-only")))
        self.assertIsNone(lock.licence_problem("pkg", info("(GPL-3.0-only OR Apache-2.0)")))

    def test_an_and_fails_unless_both_sides_are_allowed(self) -> None:
        self.assertIsNotNone(lock.licence_problem("pkg", info("MIT AND GPL-3.0-only")))
        self.assertIsNone(lock.licence_problem("pkg", info("MIT AND (BSD-3-Clause OR GPL-2.0-only)")))
        self.assertIsNotNone(lock.licence_problem("pkg", info("MIT AND GPL-2.0-only OR GPL-3.0-only")))

    def test_an_expression_it_cannot_read_fails(self) -> None:
        for expression in ("Apache-2.0 WITH LLVM-exception", "MIT OR", "(MIT", "MIT License", "LicenseRef-Own"):
            with self.subTest(expression):
                self.assertIsNotNone(lock.licence_problem("pkg", info(expression)))

    def test_a_classifier_only_mit_package_passes(self) -> None:
        self.assertIsNone(lock.licence_problem("pkg", info(classifiers=("MIT License",))))
        self.assertIsNone(lock.licence_problem("pkg", info(classifiers=("BSD License",))))

    def test_more_than_one_classifier_is_a_choice(self) -> None:
        either = ("GNU General Public License v3 (GPLv3)", "Apache Software License")
        self.assertIsNone(lock.licence_problem("pkg", info(classifiers=either)))
        gpl = ("GNU General Public License v3 (GPLv3)",)
        self.assertIsNotNone(lock.licence_problem("pkg", info(classifiers=gpl)))

    def test_the_license_field_counts_only_as_an_expression_of_known_identifiers(self) -> None:
        self.assertIsNone(lock.licence_problem("pkg", info(text="MIT OR Apache-2.0")))
        self.assertIsNotNone(lock.licence_problem("pkg", info(text="MIT License")))
        self.assertIsNone(lock.licence_problem("pkg", info(text="MIT License", classifiers=("MIT License",))))
        self.assertIsNotNone(lock.licence_problem("pkg", info(text="Permission is hereby granted, free of charge")))

    def test_the_expression_wins_over_the_classifiers(self) -> None:
        self.assertIsNotNone(lock.licence_problem("pkg", info("GPL-3.0-only", classifiers=("MIT License",))))

    def test_a_package_with_no_licence_stops_the_check_with_a_message_to_check_it_by_hand(self) -> None:
        answers = {
            "anthropic": info(text="Apache-2.0"),
            "nolicence": info(),
            "sniffio": info(text="MIT OR Apache-2.0"),
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "image.txt"
            path.write_text(
                "anthropic==2.0 \\\n    --hash=sha256:aa\nnolicence==1.0\nsniffio==1.3.1\n", encoding="utf-8"
            )
            with (
                mock.patch.object(lock, "pypi", lambda name, _version: {"info": answers[name]}),
                self.assertRaises(SystemExit) as stop,
            ):
                lock.licences(path)
        message = str(stop.exception)
        self.assertIn("nolicence gives no licence", message)
        self.assertIn("Check each package by hand", message)
        self.assertNotIn("anthropic", message)
        self.assertNotIn("sniffio", message)

    def test_only_the_image_file_has_its_licences_checked(self) -> None:
        with (
            mock.patch.object(lock, "check"),
            mock.patch.object(lock, "licences") as licences,
            mock.patch("sys.argv", ["lock_requirements.py", "--check"]),
        ):
            lock.main()
        self.assertEqual([c.args[0].name for c in licences.call_args_list], ["image.txt"])


LINUX = {"os_name": "posix", "sys_platform": "linux", "platform_system": "Linux"}


def item(name: str, version: str, *requires: str) -> dict[str, Any]:
    """One package of pip's install report."""
    return {"metadata": {"name": name, "version": version, "requires_dist": list(requires)}}


BUILD = item("build", "1.6.1", "packaging >= 24.0", 'colorama; os_name == "nt"', 'uv >= 0.1.18 ; extra == "uv"')


def fake_pip(asked: list[list[str]]) -> Any:
    """pip on Linux, which reads build's colorama marker here and leaves colorama out unless asked for it."""

    def report(reqs: list[str], _python: str, _arch: str, _system: str) -> list[dict[str, Any]]:
        asked.append(reqs)
        found = [BUILD, item("packaging", "26.4")]
        return found + [item("colorama", "0.4.6")] * ("colorama" in reqs)

    return report


class Markers(unittest.TestCase):
    """The markers the script reads itself, since pip reads them on the machine running it."""

    def test_a_system_marker_holds_on_its_own_system_only(self) -> None:
        self.assertTrue(lock.holds('os_name == "nt"', lock.SYSTEMS["windows"].markers))
        self.assertFalse(lock.holds('os_name == "nt"', LINUX))
        self.assertTrue(lock.holds("sys_platform != 'win32'", LINUX))
        self.assertTrue(lock.holds('"Windows" == platform_system', lock.SYSTEMS["windows"].markers))

    def test_and_or_brackets_and_python_versions_are_read(self) -> None:
        env = {**LINUX, "python_version": "3.12"}
        self.assertTrue(lock.holds('python_version >= "3.12" and (os_name == "nt" or sys_platform == "linux")', env))
        self.assertFalse(lock.holds('python_version < "3.11" or os_name == "nt"', env))
        self.assertTrue(lock.holds('"3.13" > python_version', env))

    def test_a_marker_it_cannot_read_is_none(self) -> None:
        env = {**LINUX, "python_version": "3.12"}
        for marker in (
            'python_full_version < "3.10.2"',
            'os_name in "nt"',
            'sys_platform < "z"',
            "os_name ==",
            "1 == 1",
        ):
            with self.subTest(marker):
                self.assertIsNone(lock.holds(marker, env))


class WindowsLock(unittest.TestCase):
    """A file can serve Windows as well as Linux, its Windows-only dependencies marked (decision 0012, I2)."""

    def test_the_build_file_serves_windows_amd64_and_linux_as_before(self) -> None:
        self.assertEqual(lock.LOCKS["build"].systems, ("linux", "windows"))
        self.assertEqual(lock.LOCKS["build"].arches, ("amd64",))
        for name in ("lint", "test", "image"):
            with self.subTest(name):
                self.assertEqual(lock.LOCKS[name].systems, ("linux",))
        windows = lock.target("3.12", "amd64", "windows")
        self.assertEqual(windows[windows.index("--platform") :], ["--platform", "win_amd64"])
        linux = lock.target("3.12", "amd64")
        self.assertIn("manylinux_2_39_x86_64", linux)
        self.assertNotIn("win_amd64", linux)

    def test_windows_asks_pip_for_a_dependency_only_windows_needs(self) -> None:
        asked: list[list[str]] = []
        with mock.patch.object(lock, "report", fake_pip(asked)), mock.patch.object(lock, "HOST", LINUX):
            found = lock.resolve(["build==1.6.1"], "3.12", "amd64", "windows")
        self.assertEqual(found["colorama"], "0.4.6")
        self.assertEqual(asked, [["build==1.6.1"], ["build==1.6.1", "colorama"]])

    def test_linux_on_linux_takes_what_pip_says(self) -> None:
        asked: list[list[str]] = []
        with mock.patch.object(lock, "report", fake_pip(asked)), mock.patch.object(lock, "HOST", LINUX):
            found = lock.resolve(["build==1.6.1"], "3.12", "amd64")
        self.assertNotIn("colorama", found)
        self.assertEqual(asked, [["build==1.6.1"]])

    def test_a_dependency_this_machine_needs_and_windows_does_not_stops_the_lock(self) -> None:
        posix_only = [item("tool", "1.0", 'uvloop; sys_platform != "win32"')]
        with (
            mock.patch.object(lock, "report", lambda *_: posix_only),
            mock.patch.object(lock, "HOST", LINUX),
            self.assertRaises(SystemExit) as stop,
        ):
            lock.resolve(["tool"], "3.12", "amd64", "windows")
        self.assertIn("cannot lock for Windows", str(stop.exception))

    def test_a_dependency_only_some_architectures_need_still_stops_the_lock(self) -> None:
        arm = [item("tool", "1.0", 'armlib; platform_machine == "aarch64"')]
        with mock.patch.object(lock, "report", lambda *_: arm), self.assertRaises(SystemExit) as stop:
            lock.resolve(["tool"], "3.13", "arm64")
        self.assertIn("some architectures only", str(stop.exception))

    def test_the_file_marks_what_windows_alone_needs_and_leaves_the_rest_as_it_was(self) -> None:
        def resolve(_reqs: list[str], _python: str, _arch: str, system: str) -> dict[str, str]:
            return {"build": "1.6.1", "packaging": "26.4", **({"colorama": "0.4.6"} if system == "windows" else {})}

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(lock, "OUT", Path(tmp)),
            mock.patch.object(lock, "resolve", resolve),
            mock.patch.object(lock, "hashes", lambda name, _v: [f"{name}1", f"{name}2"]),
        ):
            text = lock.write("build", lock.LOCKS["build"]).read_text(encoding="utf-8")
        self.assertIn('\ncolorama==0.4.6 ; sys_platform == "win32" \\\n    --hash=sha256:colorama1 \\\n', text)
        self.assertIn("\nbuild==1.6.1 \\\n    --hash=sha256:build1 \\\n    --hash=sha256:build2\n", text)
        self.assertIn("Python 3.12 on Linux\n# amd64 and Windows amd64.\n", text)
        self.assertTrue(all(len(line) <= 100 for line in text.splitlines()))

    def test_a_marker_for_some_pythons_and_some_systems_joins_both(self) -> None:
        two = lock.Lock(("x",), ("3.12", "3.13"), ("amd64",), "y", ("linux", "windows"))
        self.assertEqual(lock.marker("p", {("3.12", "linux"), ("3.12", "windows")}, two), ' ; python_version == "3.12"')
        self.assertEqual(
            lock.marker("p", {("3.12", "windows")}, two), ' ; (python_version == "3.12") and (sys_platform == "win32")'
        )
        self.assertEqual(lock.marker("p", {(p, s) for p in two.pythons for s in two.systems}, two), "")
        with self.assertRaises(SystemExit):
            lock.marker("p", {("3.12", "windows"), ("3.13", "linux")}, two)

    def test_check_gives_pip_only_the_lines_each_system_needs(self) -> None:
        given: dict[str, str] = {}

        def run(command: list[str], **_: object) -> None:
            platforms = [command[i + 1] for i, a in enumerate(command) if a == "--platform"]
            given["windows" if platforms == ["win_amd64"] else "linux"] = Path(command[-1]).read_text(encoding="utf-8")

        with mock.patch.object(lock.subprocess, "run", run), mock.patch("builtins.print"):
            lock.check(files.ROOT / "requirements" / "build.txt", lock.LOCKS["build"])
        self.assertNotIn("colorama", given["linux"])
        self.assertIn("\ncolorama==0.4.6 \\\n    --hash=sha256:", given["windows"])
        for system, text in given.items():
            with self.subTest(system):
                self.assertNotIn(" ; ", text)
                self.assertIn("\nbuild==", text)

    def test_the_committed_build_file_names_colorama_for_windows_only(self) -> None:
        text = (files.ROOT / "requirements" / "build.txt").read_text(encoding="utf-8")
        self.assertRegex(text, r'\ncolorama==[\d.]+ ; sys_platform == "win32" \\\n')
        self.assertNotIn("colorama", lock.only_for(text, "3.12", "linux"))
        self.assertIn("colorama", lock.only_for(text, "3.12", "windows"))

    def test_a_marker_check_cannot_read_stops_it(self) -> None:
        with self.assertRaises(SystemExit):
            lock.only_for('x==1 ; platform_release == "6" \\\n    --hash=sha256:a\n', "3.12", "linux")
