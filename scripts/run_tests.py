#!/usr/bin/env python3
"""Run every test, with several test files side by side, each in a process of its own.

`python3 scripts/run_tests.py` runs the tests that `python3 -m unittest` does, in less time. As in CPython's own runner
with -j, each file of tests gets a new process, so nothing that one leaves behind can reach another. That also hides a
test that leaves something behind, so one job in CI still runs them all in one process (docs/development/decisions/0069).

What a file prints is shown when it is done: all of it with --verbose, and otherwise only when it fails.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOST = 4  # files at once: what GitHub's machines have processors for, and a few browsers have memory for
SLOWEST = 10  # files named at the end, to see what holds the others up

_RAN = re.compile(rb"^Ran (\d+) tests? in ", re.M)
_SKIPPED = re.compile(rb"^(?:OK|FAILED) \(.*?\bskipped=(\d+)", re.M)


@dataclass(frozen=True)
class Ran:
    """What came of one file of tests."""

    name: str
    code: int
    output: bytes  # passed on as it came, whatever its encoding
    seconds: float

    @property
    def tests(self) -> int | None:
        """How many tests ran, or None when the process ended before it said so."""
        return int(found[-1]) if (found := _RAN.findall(self.output)) else None

    @property
    def skipped(self) -> int:
        return int(found[-1]) if (found := _SKIPPED.findall(self.output)) else 0

    @property
    def passed(self) -> bool:
        return self.code == 0 and self.tests is not None


def files_of_tests(root: Path) -> list[str]:
    """The modules `python3 -m unittest` finds, the largest first, so that no long one starts last."""
    found = sorted((root / "tests").rglob("test*.py"), key=lambda p: (-p.stat().st_size, p))
    return [".".join(p.relative_to(root).with_suffix("").parts) for p in found]


def run_one(name: str, root: Path, start: Sequence[str], options: Sequence[str]) -> Ran:
    """One file of tests, in a process of its own."""
    began = time.monotonic()
    done = subprocess.run(
        [*start, "-m", "unittest", *options, name],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return Ran(name, done.returncode, done.stdout, time.monotonic() - began)


def run_all(root: Path, jobs: int, start: Sequence[str], options: Sequence[str], verbose: bool) -> list[Ran]:
    """Every file of tests, `jobs` at a time. Each is reported as soon as it is done."""
    results = []
    with ThreadPoolExecutor(jobs) as pool:
        waiting = [pool.submit(run_one, name, root, start, options) for name in files_of_tests(root)]
        try:
            for done in as_completed(waiting):
                ran = done.result()
                results.append(ran)
                if verbose or not ran.passed:
                    print(f"\n{'=' * 70}\n{ran.name}", flush=True)
                    sys.stdout.buffer.write(ran.output)
                    sys.stdout.buffer.flush()
        except KeyboardInterrupt:  # those that run get the interrupt too, and the others need not start
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    return results


def report(results: Sequence[Ran], seconds: float) -> int:
    """Say how it went, and return the exit code."""
    slow = sorted(results, key=lambda ran: -ran.seconds)[:SLOWEST]
    print("\nThe slowest files of tests:")
    for ran in slow:
        print(f"  {ran.seconds:6.1f}s  {ran.name}")
    failed = sorted(ran.name for ran in results if not ran.passed)
    print(f"\nRan {sum(ran.tests or 0 for ran in results)} tests from {len(results)} files in {seconds:.0f}s")
    if failed:
        print(f"FAILED: {', '.join(failed)}")
        print(f"To run one again: python3 -m unittest {failed[0]}")
        return 1
    if not results:
        print("FAILED: no file of tests was found")
        return 1
    skipped = sum(ran.skipped for ran in results)
    print(f"OK (skipped={skipped})" if skipped else "OK")
    return 0


def main(argv: Sequence[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(
        prog="run_tests.py", description="Run every test, with several files of tests side by side."
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=min(os.cpu_count() or 1, MOST),
        metavar="N",
        help=f"files to run at once (default: one for each processor, and no more than {MOST})",
    )
    parser.add_argument("--coverage", action="store_true", help="measure each file, for `coverage combine` afterwards")
    parser.add_argument("--verbose", action="store_true", help="show every test's name, and each file's slowest five")
    args = parser.parse_args(argv)
    if args.jobs < 1:
        parser.error("--jobs needs a number from 1")
    start = [sys.executable, "-m", "coverage", "run", "--parallel-mode"] if args.coverage else [sys.executable]
    began = time.monotonic()
    results = run_all(root, args.jobs, start, ("-v", "--durations", "5") if args.verbose else (), args.verbose)
    return report(results, time.monotonic() - began)


if __name__ == "__main__":
    sys.exit(main())
