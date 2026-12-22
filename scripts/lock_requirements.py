#!/usr/bin/env python3
"""Write the requirements files in requirements/: every version pinned and every file of it hashed.

CI and the image install them with pip's hash-checking mode (--require-hashes), so a file that
changed on PyPI after it was locked stops the build. Dependabot moves a pinned version and its
hashes; run this again when a new version brings in a dependency the file doesn't list (CI's
install then fails, naming it), or after changing LOCKS below.

It needs pip, which the system Python may not have, so run it from a throwaway virtual environment:

    python3 -m venv /tmp/lock && /tmp/lock/bin/python scripts/lock_requirements.py
    /tmp/lock/bin/python scripts/lock_requirements.py image      # one file
    python3 scripts/lock_requirements.py --check                  # only check the files as they are (CI)

For each file it takes the top-level packages at the versions the file already pins (so a version
Dependabot moved stays moved), resolves their dependencies with pip for every Python and platform
the file serves, and writes each version with the SHA-256 of every one of its files on PyPI, read
from PyPI's JSON API, as pip-compile --generate-hashes does. It then checks the file by
downloading it with --require-hashes for each Python and platform.

pip evaluates environment markers against the machine running it, even with --platform, so a
dependency that only one architecture needs (a platform_machine marker) would be resolved wrongly
for the other. The script stops when it meets one, rather than write a file that's wrong for arm64.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "requirements"
# The manylinux glibc versions pip may accept, oldest to newest: ubuntu-latest and Debian trixie
# both have 2.39 or later. pip takes --platform literally, so each one is listed.
GLIBC = range(17, 40)
ARCHES = {"amd64": "x86_64", "arm64": "aarch64"}


@dataclass(frozen=True)
class Lock:
    """One requirements file: what goes in it, and where it's installed."""

    top: tuple[str, ...]  # the top-level requirements, as pip reads them, unless the file pins one
    pythons: tuple[str, ...]  # every Python it's installed on
    arches: tuple[str, ...]  # every architecture it's installed on
    used_by: str


LOCKS = {
    # Fedora's versions, so CI agrees with the pre-commit hooks, which run the system's ruff and mypy.
    "lint": Lock(("ruff==0.17.7", "mypy==1.18.2"), ("3.15",), ("amd64",), "ci.yml, Lint and types"),
    "test": Lock(("coverage==7.18.0",), ("3.12", "3.13", "3.14", "3.15"), ("amd64",), "ci.yml, Tests"),
    "build": Lock(
        ("build==1.3.0", "setuptools>=77"),
        ("3.12",),
        ("amd64",),
        "ci.yml, Install the wheel, and publish-package.yml",
    ),
    "image": Lock(("anthropic>=2", "setuptools>=77"), ("3.13",), ("amd64", "arm64"), "the Dockerfile"),
}

PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", re.MULTILINE)


def canonical(name: str) -> str:
    """A project name as PyPI compares it (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower()


def pinned(path: Path) -> dict[str, str]:
    """The versions a requirements file pins now, by canonical name."""
    if not path.exists():
        return {}
    return {canonical(n): v for n, v in PIN.findall(path.read_text(encoding="utf-8"))}


def requirements(lock: Lock, now: dict[str, str]) -> list[str]:
    """The top-level requirements, at the version the file pins where it pins one."""
    out = []
    for spec in lock.top:
        name = canonical(re.split(r"[<>=!~;\[ ]", spec, maxsplit=1)[0])
        out.append(f"{name}=={now[name]}" if name in now else spec)
    return out


def target(python: str, arch: str) -> list[str]:
    """pip's options for wheels only, for one Python on one Linux architecture."""
    machine = ARCHES[arch]
    tags = [*(f"manylinux_2_{n}_{machine}" for n in GLIBC), f"manylinux2014_{machine}", f"linux_{machine}"]
    return ["--only-binary", ":all:", "--python-version", python, *(a for t in tags for a in ("--platform", t))]


def resolve(reqs: list[str], python: str, arch: str) -> dict[str, str]:
    """What pip would install for `reqs` on that Python and architecture: name to version."""
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.json"
        command = [sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed", "--quiet"]
        command += ["--report", str(report), "--target", str(Path(tmp) / "t"), *target(python, arch), *reqs]
        subprocess.run(command, check=True)
        items = json.loads(report.read_text(encoding="utf-8"))["install"]
    for i in items:
        for dep in i["metadata"].get("requires_dist", []):
            if "platform_machine" in dep and "extra ==" not in dep:
                raise SystemExit(
                    f"{i['metadata']['name']} needs {dep!r} on some architectures only, which pip can't resolve "
                    "for another machine. Lock this file on each architecture, or pin that dependency by hand."
                )
    return {canonical(i["metadata"]["name"]): i["metadata"]["version"] for i in items}


def hashes(name: str, version: str) -> list[str]:
    """The SHA-256 of every file PyPI has for that version, sorted."""
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    with urllib.request.urlopen(url, timeout=30) as answer:
        found = json.load(answer)["urls"]
    if not found:
        raise SystemExit(f"PyPI lists no files for {name} {version}.")
    return sorted({f["digests"]["sha256"] for f in found})


def write(name: str, lock: Lock) -> Path:
    """Resolve and hash one file, and write it."""
    path = OUT / f"{name}.txt"
    reqs = requirements(lock, pinned(path))
    needed: dict[str, dict[str, set[str]]] = {}  # name: version: the Pythons that need it
    for python in lock.pythons:
        for arch in lock.arches:
            for pkg, version in resolve(reqs, python, arch).items():
                needed.setdefault(pkg, {}).setdefault(version, set()).add(python)
    lines = [
        "# Generated by scripts/lock_requirements.py: don't edit by hand. Every version is pinned and every",
        "# file of it hashed, for pip install --require-hashes. Dependabot moves versions and hashes; run the",
        "# script again when a new version needs a dependency this file doesn't list.",
        f"# Installed by {lock.used_by}: Python {', '.join(lock.pythons)} on Linux {', '.join(lock.arches)}.",
    ]
    for pkg in sorted(needed):
        versions = needed[pkg]
        if len(versions) > 1:
            raise SystemExit(f"{pkg} resolves to different versions on different Pythons: {sorted(versions)}.")
        version, pythons = next(iter(versions.items()))
        marker = ""
        if pythons != set(lock.pythons):  # only some Pythons need it, such as a backport
            marker = " ; " + " or ".join(f'python_version == "{p}"' for p in sorted(pythons))
        lines.append(f"{pkg}=={version}{marker} \\")
        digests = hashes(pkg, version)
        lines += [f"    --hash=sha256:{d}" + (" \\" if i < len(digests) - 1 else "") for i, d in enumerate(digests)]
    OUT.mkdir(exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


def check(path: Path, lock: Lock) -> None:
    """Download the file's packages with --require-hashes for each Python and architecture: a missing
    dependency, a wrong hash or a version with no wheel there stops here, not in CI."""
    for python in lock.pythons:
        for arch in lock.arches:
            with tempfile.TemporaryDirectory() as tmp:
                command = [sys.executable, "-m", "pip", "download", "--quiet", "--require-hashes", "--dest", tmp]
                subprocess.run([*command, *target(python, arch), "-r", str(path)], check=True)
            print(f"  {path.name}: Python {python} on {arch} downloads with --require-hashes")


def main() -> None:
    args = sys.argv[1:]
    only_check = "--check" in args
    names = [a for a in args if a != "--check"] or list(LOCKS)
    if unknown := [n for n in names if n not in LOCKS]:
        raise SystemExit(f"No requirements file called {', '.join(unknown)}. They are: {', '.join(LOCKS)}.")
    for name in names:
        path = OUT / f"{name}.txt"
        if not only_check:
            write(name, LOCKS[name])
            print(f"Wrote {path.relative_to(ROOT)}")
        check(path, LOCKS[name])


if __name__ == "__main__":
    main()
