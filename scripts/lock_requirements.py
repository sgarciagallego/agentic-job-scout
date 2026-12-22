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

The image ships the packages in image.txt beside rolecrawl's MIT licence, so --check also reads each
one's licence from PyPI and stops on one that cannot ship beside it (decision 0015).
The other files hold CI's own tools, which nobody receives.

pip evaluates environment markers against the machine running it, even with --platform, so a
dependency that only one architecture needs (a platform_machine marker) would be resolved wrongly
for the other. The script stops when it meets one, rather than write a file that's wrong for arm64.

A dependency that only one system needs (an os_name, sys_platform or platform_system marker, such as
build's colorama on Windows) is handled instead, since those markers name nothing pip reads from the
wheel tags. The script reads each such marker for the system it locks, asks pip for the dependency
by name when that system needs it and this machine does not, and writes it with a sys_platform
marker. It stops on the opposite case, a dependency this machine needs and the other system does
not, which pip would have put in by mistake. --check reads every marker in a file for each Python
and system, and gives pip only the lines that target needs (releases-and-ci.md, Pinned and hashed packages).
"""

from __future__ import annotations

import ast
import json
import operator
import os
import platform
import re
import subprocess
import sys
import tempfile
import textwrap
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "requirements"
# The manylinux glibc versions pip may accept, oldest to newest: ubuntu-latest and Debian trixie
# both have 2.39 or later. pip takes --platform literally, so each one is listed.
GLIBC = range(17, 40)
ARCHES = {"amd64": "x86_64", "arm64": "aarch64"}


@dataclass(frozen=True)
class System:
    """A system a file can serve: its name, pip's platform tags for each architecture, and its markers."""

    name: str
    platforms: dict[str, tuple[str, ...]]  # architecture: the tags pip may accept there
    markers: dict[str, str]  # the PEP 508 markers that name a system, as they read there


SYSTEMS = {
    "linux": System(
        "Linux",
        {
            arch: (*(f"manylinux_2_{n}_{machine}" for n in GLIBC), f"manylinux2014_{machine}", f"linux_{machine}")
            for arch, machine in ARCHES.items()
        },
        {"os_name": "posix", "sys_platform": "linux", "platform_system": "Linux"},
    ),
    # windows-latest is x64; GitHub's arm64 Windows runners are not used.
    "windows": System(
        "Windows",
        {"amd64": ("win_amd64",)},
        {"os_name": "nt", "sys_platform": "win32", "platform_system": "Windows"},
    ),
}
# The order comparisons a python_version marker may make, and each one turned round.
ORDER: dict[type[ast.cmpop], Any] = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}
TURNED: dict[type[ast.cmpop], ast.cmpop] = {ast.Lt: ast.Gt(), ast.LtE: ast.GtE(), ast.Gt: ast.Lt(), ast.GtE: ast.LtE()}
# The markers pip reads from the machine running it, whatever --platform says.
HOST = {"os_name": os.name, "sys_platform": sys.platform, "platform_system": platform.system()}
# pip reads python_version there too, from the Python running it, not --python-version.
HOST_PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}"
SYSTEM_MARKER = re.compile(r"\b(?:os_name|sys_platform|platform_system)\b")


@dataclass(frozen=True)
class Lock:
    """One requirements file: what goes in it, and where it's installed."""

    top: tuple[str, ...]  # the top-level requirements, as pip reads them, unless the file pins one
    pythons: tuple[str, ...]  # every Python it's installed on
    arches: tuple[str, ...]  # every architecture it's installed on
    used_by: str
    systems: tuple[str, ...] = ("linux",)  # every system it's installed on, keys of SYSTEMS


LOCKS = {
    # Fedora's versions, so CI agrees with the pre-commit hooks, which run the system's ruff and mypy.
    "lint": Lock(("ruff==0.17.7", "mypy==1.18.2"), ("3.15",), ("amd64",), "ci.yml, Lint and types"),
    "test": Lock(("coverage==7.18.0",), ("3.12", "3.13", "3.14", "3.15"), ("amd64",), "ci.yml, Tests"),
    "build": Lock(
        ("build==1.3.0", "setuptools>=77"),
        ("3.12",),
        ("amd64",),
        "ci.yml, both Install the wheel jobs, and publish-package.yml",
        ("linux", "windows"),
    ),
    "image": Lock(("anthropic>=2", "setuptools>=77"), ("3.13",), ("amd64", "arm64"), "the Dockerfile"),
}

# The licences a package in the image may have: permissive ones that can ship beside MIT, by SPDX identifier.
ALLOWED = ("MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "PSF-2.0", "MPL-2.0")
# The licence classifiers read when a package gives no SPDX expression, each with the identifiers it stands for.
CLASSIFIERS = {
    "MIT License": ("MIT",),
    "Apache Software License": ("Apache-2.0",),
    "BSD License": ("BSD-2-Clause", "BSD-3-Clause"),
    "ISC License (ISCL)": ("ISC",),
    "Python Software Foundation License": ("PSF-2.0",),
    "Mozilla Public License 2.0 (MPL 2.0)": ("MPL-2.0",),
}
# The files whose packages ship, and so have their licences checked.
SHIPPED = ("image",)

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


def target(python: str, arch: str, system: str = "linux") -> list[str]:
    """pip's options for wheels only, for one Python on one system and architecture."""
    tags = SYSTEMS[system].platforms[arch]
    return ["--only-binary", ":all:", "--python-version", python, *(a for t in tags for a in ("--platform", t))]


def holds(marker: str, env: dict[str, str]) -> bool | None:
    """Whether a PEP 508 marker holds where `env` gives each name's value, or None if it says more.

    Only comparisons between a name in `env` and a quoted string, joined by and, or and brackets,
    are read: == and != for any name, and the order of versions for python_version. The marker is
    parsed as a Python expression, never run.
    """
    try:
        tree = ast.parse(marker.strip(), mode="eval").body
    except SyntaxError:
        return None
    return _holds(tree, env)


def _holds(node: ast.expr, env: dict[str, str]) -> bool | None:
    if isinstance(node, ast.BoolOp):
        values = [_holds(v, env) for v in node.values]
        if None in values:
            return None
        return all(values) if isinstance(node.op, ast.And) else any(values)
    if not (isinstance(node, ast.Compare) and len(node.ops) == 1):
        return None
    name, op, value = node.left, node.ops[0], node.comparators[0]
    if isinstance(value, ast.Name):  # "nt" == os_name reads as os_name == "nt", the comparison turned round
        name, value, op = value, name, TURNED.get(type(op), op)
    if not (isinstance(name, ast.Name) and name.id in env and isinstance(value, ast.Constant)):
        return None
    if not isinstance(value.value, str):
        return None
    if isinstance(op, ast.Eq | ast.NotEq):
        return (env[name.id] == value.value) == isinstance(op, ast.Eq)
    if name.id != "python_version" or type(op) not in ORDER:
        return None
    try:
        have, given = (tuple(int(n) for n in v.split(".")) for v in (env[name.id], value.value))
    except ValueError:
        return None
    return bool(ORDER[type(op)](have, given))


def report(reqs: list[str], python: str, arch: str, system: str) -> list[dict[str, Any]]:
    """pip's report of what it would install for `reqs` on that target, its markers read on this machine."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "report.json"
        command = [sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed", "--quiet"]
        command += ["--report", str(out), "--target", str(Path(tmp) / "t"), *target(python, arch, system), *reqs]
        subprocess.run(command, check=True)
        items: list[dict[str, Any]] = json.loads(out.read_text(encoding="utf-8"))["install"]
    return items


def system_only(items: list[dict[str, Any]], python: str, system: str) -> set[str]:
    """The dependencies `system` needs that pip, reading the markers on this machine, left out.

    It stops on a dependency only some architectures need, and on one this machine needs and
    `system` does not, since pip has put that in by mistake.
    """
    there = {**SYSTEMS[system].markers, "python_version": python}
    here = {**HOST, "python_version": HOST_PYTHON}
    same = SYSTEMS[system].markers == HOST  # then pip read the system markers right
    missed = set()
    for i in items:
        for dep in i["metadata"].get("requires_dist") or []:
            requirement, _, marker = dep.partition(";")
            if "extra ==" in marker:
                continue
            if "platform_machine" in marker:
                raise SystemExit(
                    f"{i['metadata']['name']} needs {dep!r} on some architectures only, which pip can't resolve "
                    "for another machine. Lock this file on each architecture, or pin that dependency by hand."
                )
            if same or not SYSTEM_MARKER.search(marker):
                continue
            wanted, given = holds(marker, there), holds(marker, here)
            if wanted is None or given is None or (given and not wanted):
                raise SystemExit(
                    f"{i['metadata']['name']} needs {dep!r}, which this script cannot lock for {SYSTEMS[system].name} "
                    "from this machine. Lock this file on that system, or pin that dependency by hand."
                )
            if wanted and not given:
                missed.add(requirement.strip())
    return missed


def resolve(reqs: list[str], python: str, arch: str, system: str = "linux") -> dict[str, str]:
    """What pip would install for `reqs` on that Python, system and architecture: name to version."""
    extra: set[str] = set()
    while True:
        items = report([*reqs, *sorted(extra)], python, arch, system)
        missed = system_only(items, python, system)
        if missed <= extra:
            return {canonical(i["metadata"]["name"]): i["metadata"]["version"] for i in items}
        extra |= missed


def marker(pkg: str, where: set[tuple[str, str]], lock: Lock) -> str:
    """The marker for a package needed on `where`, (Python, system) pairs: empty when every target needs it."""
    pythons = sorted({p for p, _ in where})
    systems = sorted({s for _, s in where})
    if len(where) != len(pythons) * len(systems):
        raise SystemExit(f"{pkg} is needed on some Pythons of some systems only: {sorted(where)}. Pin it by hand.")
    parts = []
    if len(pythons) != len(lock.pythons):  # only some Pythons need it, such as a backport
        parts.append(" or ".join(f'python_version == "{p}"' for p in pythons))
    if len(systems) != len(lock.systems):  # only some systems need it, such as colorama on Windows
        parts.append(" or ".join(f'sys_platform == "{SYSTEMS[s].markers["sys_platform"]}"' for s in systems))
    if len(parts) > 1:
        parts = [" and ".join(f"({p})" for p in parts)]
    return f" ; {parts[0]}" if parts else ""


def only_for(text: str, python: str, system: str) -> str:
    """A requirements file cut to the lines one Python on one system needs, their markers taken off.

    pip reads a marker on the machine running it, whatever --platform says, so --check reads each
    one here for the target instead.
    """
    env = {**SYSTEMS[system].markers, "python_version": python}
    out, keep = [], True
    for line in text.splitlines():
        if not line.strip() or line.startswith((" ", "#")):
            if keep:
                out.append(line)
            continue
        requirement, _, rest = line.partition(" ; ")
        if not rest:
            keep = True
            out.append(line)
            continue
        found = holds(rest.removesuffix("\\"), env)
        if found is None:
            raise SystemExit(f"The marker in {line.strip()!r} is one this script cannot read.")
        keep = found
        if keep:
            out.append(requirement + (" \\" if line.endswith("\\") else ""))
    return "\n".join(out) + "\n"


def pypi(name: str, version: str) -> dict[str, Any]:
    """What PyPI's JSON API says about that version of a project."""
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    with urllib.request.urlopen(url, timeout=30) as answer:
        found: dict[str, Any] = json.load(answer)
    return found


def hashes(name: str, version: str) -> list[str]:
    """The SHA-256 of every file PyPI has for that version, sorted."""
    found = pypi(name, version)["urls"]
    if not found:
        raise SystemExit(f"PyPI lists no files for {name} {version}.")
    return sorted({f["digests"]["sha256"] for f in found})


def spdx(expression: str, known: bool = False) -> bool | None:
    """Whether an SPDX licence expression allows the package to ship beside MIT, or None if it cannot be read.

    OR passes when one side is allowed, and AND when both are; AND binds tighter, as SPDX says. With
    `known`, an identifier outside ALLOWED makes the expression unreadable rather than refused.
    """
    tokens = re.findall(r"\(|\)|[^\s()]+", expression)
    allowed = {a.lower() for a in ALLOWED}

    def term(at: int) -> tuple[bool | None, int]:
        if at < len(tokens) and tokens[at] == "(":
            value, at = either(at + 1)
            return (value, at + 1) if at < len(tokens) and tokens[at] == ")" else (None, at)
        if at >= len(tokens) or tokens[at] in ("AND", "OR", "WITH", ")"):
            return None, at
        if not re.fullmatch(r"[A-Za-z0-9.-]+", tokens[at]) or (known and tokens[at].lower() not in allowed):
            return None, at + 1
        return tokens[at].lower() in allowed, at + 1

    def joined(at: int, operator: str, part: Any, combine: Any) -> tuple[bool | None, int]:
        value, at = part(at)
        while value is not None and at < len(tokens) and tokens[at] == operator:
            other, at = part(at + 1)
            value = None if other is None else combine(value, other)
        return value, at

    def both(at: int) -> tuple[bool | None, int]:
        return joined(at, "AND", term, lambda a, b: a and b)

    def either(at: int) -> tuple[bool | None, int]:
        return joined(at, "OR", both, lambda a, b: a or b)

    value, end = either(0)
    return value if tokens and end == len(tokens) else None


def licence_problem(name: str, info: dict[str, Any]) -> str | None:
    """Why a package's licence, from PyPI's info for it, cannot ship beside MIT, or None when it can.

    It reads license_expression, then license when that is an SPDX expression of known identifiers,
    then the licence classifiers, where more than one is a choice.
    """
    if expression := (info.get("license_expression") or "").strip():
        found = spdx(expression)
        return None if found else f"{name} is {expression}"
    if (text := (info.get("license") or "").strip()) and spdx(text, known=True):
        return None
    classifiers = [c.rsplit(" :: ", 1)[-1] for c in info.get("classifiers") or [] if c.startswith("License ::")]
    if any(c in CLASSIFIERS for c in classifiers):
        return None
    return f"{name} gives no licence this script can read as allowed ({'; '.join(classifiers) or 'none'})"


def licences(path: Path) -> None:
    """Stop if a package the file pins has a licence that cannot ship beside MIT."""
    problems = [p for n, v in sorted(pinned(path).items()) if (p := licence_problem(n, pypi(n, v)["info"]))]
    if problems:
        raise SystemExit(
            f"{path.name} has packages whose licence may not ship beside MIT: {'. '.join(problems)}. "
            f"The allowed licences are {', '.join(ALLOWED)}. Check each package by hand before it goes in the image."
        )
    print(f"  {path.name}: every package's licence can ship beside MIT")


def write(name: str, lock: Lock) -> Path:
    """Resolve and hash one file, and write it."""
    path = OUT / f"{name}.txt"
    reqs = requirements(lock, pinned(path))
    needed: dict[str, dict[str, set[tuple[str, str]]]] = {}  # name: version: the (Python, system) that need it
    for python in lock.pythons:
        for system in lock.systems:
            for arch in lock.arches:
                for pkg, version in resolve(reqs, python, arch, system).items():
                    needed.setdefault(pkg, {}).setdefault(version, set()).add((python, system))
    on = " and ".join(f"{SYSTEMS[s].name} {', '.join(lock.arches)}" for s in lock.systems)
    lines = [
        "# Generated by scripts/lock_requirements.py: don't edit by hand. Every version is pinned and every",
        "# file of it hashed, for pip install --require-hashes. Dependabot moves versions and hashes; run the",
        "# script again when a new version needs a dependency this file doesn't list.",
        *textwrap.wrap(
            f"Installed by {lock.used_by}: Python {', '.join(lock.pythons)} on {on}.",
            100,
            initial_indent="# ",
            subsequent_indent="# ",
        ),
    ]
    for pkg in sorted(needed):
        versions = needed[pkg]
        if len(versions) > 1:
            raise SystemExit(
                f"{pkg} resolves to different versions on different Pythons or systems: {sorted(versions)}."
            )
        version, where = next(iter(versions.items()))
        lines.append(f"{pkg}=={version}{marker(pkg, where, lock)} \\")
        digests = hashes(pkg, version)
        lines += [f"    --hash=sha256:{d}" + (" \\" if i < len(digests) - 1 else "") for i, d in enumerate(digests)]
    OUT.mkdir(exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


def check(path: Path, lock: Lock) -> None:
    """Download the file's packages with --require-hashes for each Python, system and architecture: a
    missing dependency, a wrong hash or a version with no wheel there stops here, not in CI."""
    text = path.read_text(encoding="utf-8")
    for python in lock.pythons:
        for system in lock.systems:
            for arch in lock.arches:
                with tempfile.TemporaryDirectory() as tmp:
                    wanted = Path(tmp) / path.name
                    wanted.write_text(only_for(text, python, system), encoding="utf-8", newline="\n")
                    command = [sys.executable, "-m", "pip", "download", "--quiet", "--require-hashes"]
                    command += ["--dest", str(Path(tmp) / "d"), *target(python, arch, system), "-r", str(wanted)]
                    subprocess.run(command, check=True)
                print(
                    f"  {path.name}: Python {python} on {SYSTEMS[system].name} {arch} downloads with --require-hashes"
                )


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
        if name in SHIPPED:
            licences(path)


if __name__ == "__main__":
    main()
