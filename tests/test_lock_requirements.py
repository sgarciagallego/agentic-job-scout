"""Tests for scripts/lock_requirements.py's licence check, against faked PyPI answers (no network)."""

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
