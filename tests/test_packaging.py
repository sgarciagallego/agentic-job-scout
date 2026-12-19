"""Tests for pyproject.toml: what the wheel carries and what it says about itself."""

from __future__ import annotations

import re
import tomllib
import unittest

from agentic_job_scout import common, files


class Packaging(unittest.TestCase):
    """A wheel carries every file the code reads from the package, so pip install works without a clone."""

    def test_classifiers_list_the_pythons_ci_tests(self) -> None:
        project = files.read_toml(files.ROOT / "pyproject.toml")["project"]
        listed = {
            c.rsplit(" ", 1)[1]
            for c in project["classifiers"]
            if re.fullmatch(r"Programming Language :: Python :: 3\.\d+", c)
        }
        ci = (files.ROOT / ".github/workflows/ci.yml").read_text()
        matrix = re.search(r"python: \[(.*)\]", ci)
        assert matrix, "ci.yml has no python matrix"
        tested = set(re.findall(r'"(3\.\d+)"', matrix[1]))
        self.assertEqual(listed, tested)
        self.assertEqual(project["requires-python"], f">={min(tested, key=lambda v: int(v.split('.')[1]))}")

    def test_package_data_covers_every_shipped_file(self) -> None:
        import fnmatch

        patterns = tomllib.loads((common.ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]
        shipped = [
            p.relative_to(files.SHIPPED).as_posix()
            for p in files.SHIPPED.rglob("*")
            if p.is_file() and p.suffix not in (".py", ".pyc") and "__pycache__" not in p.parts
        ]
        missing = [f for f in shipped if not any(fnmatch.fnmatch(f, pat) for pat in patterns["agentic_job_scout"])]
        self.assertEqual(missing, [])
