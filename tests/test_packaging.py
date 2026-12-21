"""Tests for pyproject.toml: what the wheel carries and what it says about itself."""

from __future__ import annotations

import re
import tomllib
import unittest

from rolecrawl import common, files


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
        missing = [f for f in shipped if not any(fnmatch.fnmatch(f, pat) for pat in patterns["rolecrawl"])]
        self.assertEqual(missing, [])


def unchecked_installs(text: str) -> list[str]:
    """Each pip install in a workflow or the Dockerfile that would fetch a package without checking its hash."""
    bad = []
    for line in text.splitlines():
        if "pip install" not in line or line.lstrip().startswith("#"):
            continue
        hashed = "--require-hashes" in line and " -r requirements/" in line
        local = "--no-deps" in line and "--no-build-isolation" in line  # the project itself, its packages hashed
        if not (hashed or local):
            bad.append(line.strip())
    return bad


class HashedInstalls(unittest.TestCase):
    """Every package CI or the image installs is pinned and hash-checked (docs/development/decisions/0004)."""

    def test_every_pip_install_checks_hashes(self) -> None:
        sources = [*sorted((files.ROOT / ".github/workflows").glob("*.yml")), files.ROOT / "Dockerfile"]
        for path in sources:
            with self.subTest(path.name):
                self.assertEqual(unchecked_installs(path.read_text()), [])

    def test_the_check_catches_an_unchecked_install(self) -> None:
        self.assertEqual(
            unchecked_installs("      - run: pip install ruff==0.17.7"), ["- run: pip install ruff==0.17.7"]
        )
        self.assertEqual(
            unchecked_installs("RUN pip install --no-cache-dir '.[api]'"), ["RUN pip install --no-cache-dir '.[api]'"]
        )

    def test_every_requirement_is_pinned_and_hashed(self) -> None:
        for path in sorted((files.ROOT / "requirements").glob("*.txt")):
            with self.subTest(path.name):
                text = path.read_text()
                entries = re.split(r"\n(?=[A-Za-z0-9])", text.split("\n", 4)[-1].strip())
                self.assertTrue(entries)
                for entry in entries:
                    self.assertRegex(entry, r"^[a-z0-9-]+==\S+")
                    self.assertIn("--hash=sha256:", entry)
