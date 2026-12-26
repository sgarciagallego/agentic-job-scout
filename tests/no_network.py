"""No test reaches another computer: one that tries fails, even when the code under it catches the error (decision 0073).

Python tells an audit hook (PEP 578) of each host that is looked up and each connection that is opened. So it makes no
difference which name a stand-in was put on, or which library asks.

tests/__init__.py starts the guard. A Python that a test starts gets it too: this file is copied to a folder as
sitecustomize.py, which Python runs as it starts. It says there who tried, and the test that started it fails. What
cannot be seen is a child that is not Python, such as a browser, and one started with -I or -E.
"""

from __future__ import annotations

import contextlib
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import unittest

WHAT_TO_DO = (
    "No test uses the network. Put a stand-in on the name that the code under test looks up, or answer from "
    "support.LocalServer."
)
# What Python says before it asks for a name or opens a connection, and which of the values with it is the host.
LOOKS_UP = ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.getnameinfo")
CONNECTS = ("socket.connect", "socket.sendto", "socket.sendmsg")
TRIED = "tried"  # the file beside sitecustomize.py where a child says what it tried
LIBRARY = (str(Path(os.__file__).parent), "<frozen ")


class ReachedError(AssertionError):
    """A test tried to reach another computer."""


def elsewhere(event: str, values: tuple[Any, ...]) -> str:
    """The other computer that an event is about, or nothing when it is about this one."""
    if event in LOOKS_UP:
        asked = values[0]
    else:
        asked = values[1] if event in CONNECTS else None
        if not isinstance(asked, tuple):  # another event, a socket in the file system, or one connected before
            return ""
    host = asked[0] if isinstance(asked, tuple) else asked
    host = os.fsdecode(host) if isinstance(host, bytes) else host
    if not isinstance(host, str) or host in ("", "localhost"):
        return ""
    from ipaddress import ip_address  # here: a child that asks for nothing starts without it

    try:
        return "" if ip_address(host.partition("%")[0]).is_loopback else host
    except ValueError:  # a name
        return host


def where() -> str:
    """The line that asked, outside Python's own library and the packages in it."""
    frame = sys._getframe(2)
    while frame.f_back and frame.f_code.co_filename.startswith(LIBRARY):
        frame = frame.f_back
    return f"{frame.f_code.co_filename}:{frame.f_lineno}"


class Guard:
    """Refuses every host but this computer, and tells `tell` of each one that was tried."""

    def __init__(self, who: str, tell: Callable[[str], object]) -> None:
        self.who, self.tell, self.on = who, tell, True

    def hook(self, event: str, values: tuple[Any, ...]) -> None:
        if self.on and event.startswith("socket.") and (host := elsewhere(event, values)):
            tried = f"{self.who} tried to reach {host}, from {where()}"
            self.tell(tried)
            raise ReachedError(f"{tried}. {WHAT_TO_DO}")


class TestsGuard(Guard):
    """The guard of the tests, and of each Python that they start."""

    OUTSIDE = "something outside a test"  # the set-up or tear-down of a class, or a thread that outlived its test

    def __init__(self, folder: Path) -> None:
        self.tried: list[str] = []
        super().__init__(self.OUTSIDE, self.tried.append)
        self.folder = folder
        (folder / "sitecustomize.py").write_bytes(Path(__file__).read_bytes())

    def taken(self) -> list[str]:
        """Who tried what since this was last asked, here and in the children. It is forgotten then."""
        here = [self.tried.pop(0) for _ in range(len(self.tried))]
        by_children = self.folder / TRIED
        with contextlib.suppress(FileNotFoundError):
            here += by_children.read_text(encoding="utf-8").splitlines()
            by_children.unlink()
        return list(dict.fromkeys(here))

    def told(self, failure: str) -> None:
        """Strike off what a failure says already, so that one attempt is one failure."""
        self.tried[:0] = [tried for tried in self.taken() if tried not in failure]

    def look(self, tests: type[unittest.TestCase] | None = None) -> None:
        """Fail the test when anything was tried, whatever became of the error. Or the class, at the end of its tests."""
        if tried := self.taken():
            if tests:
                outside = f"something outside the tests of {tests.__module__}.{tests.__qualname__}"
                tried = [t.replace(self.OUTSIDE, outside, 1) for t in tried]
            raise ReachedError("\n".join([*tried, WHAT_TO_DO]))

    @contextlib.contextmanager
    def let_through(self) -> Iterator[None]:
        """Without the guard, here and in a child that starts now: for the golden cases, which ask a real AI."""
        self.on = False
        try:
            yield
        finally:
            self.on = True


def start() -> TestsGuard:
    """Guard this process to its end, and each Python it starts. tests/__init__.py calls it once, before anything else."""
    import atexit  # here, with what follows: a child runs this file as it starts, and needs none of them
    import shutil
    import subprocess
    import tempfile
    import unittest

    guard = TestsGuard(Path(tempfile.mkdtemp(prefix="rolecrawl-no-network-")))
    run_test, start_child = unittest.TestCase.run, subprocess.Popen.__init__
    clean_up_class = unittest.TestCase.doClassCleanups.__func__  # type: ignore[attr-defined]  # a class method has it
    failure_text = unittest.TestResult._exc_info_to_string  # type: ignore[attr-defined]  # a private name, which the tests pin

    def run(self: unittest.TestCase, result: unittest.TestResult | None = None) -> unittest.TestResult | None:
        self.addCleanup(guard.look)  # added first, so it comes after the test, its tearDown and every other cleanup
        before, guard.who = guard.who, self.id()
        earlier = guard.taken()  # by the set-up of the class, which is told of it when the class ends
        try:
            return run_test(self, result)
        finally:
            guard.who = before
            guard.tried[:0] = earlier

    def end_class(cls: type[unittest.TestCase]) -> None:
        clean_up_class(cls)  # unittest calls it after tearDownClass, and after a setUpClass that failed
        failures: list[Any] = cls.tearDown_exceptions  # type: ignore[attr-defined]  # what unittest then says of the class
        guard.told("\n".join(str(error) for _, error, _ in failures))
        try:
            guard.look(cls)
        except ReachedError:
            failures.append(sys.exc_info())

    def failure_told(self: unittest.TestResult, *args: Any) -> str:
        text: str = failure_text(self, *args)
        guard.told(text)
        return text

    def start_guarded(self: subprocess.Popen[Any], *args: Any, **options: Any) -> None:
        if guard.on:
            env = dict(os.environ if options.get("env") is None else options["env"])
            env["PYTHONPATH"] = os.pathsep.join(p for p in (str(guard.folder), env.get("PYTHONPATH")) if p)
            options["env"] = env
        start_child(self, *args, **options)

    def at_exit() -> None:
        tried = guard.taken()
        shutil.rmtree(guard.folder, ignore_errors=True)
        if tried:  # after the last test, so none is left to fail
            sys.stdout.flush()
            print("FAILED:", *tried, WHAT_TO_DO, sep="\n", file=sys.stderr, flush=True)
            os._exit(1)

    unittest.TestCase.run = run  # type: ignore[method-assign]  # every class of tests has it, with nothing to remember
    unittest.TestCase.doClassCleanups = classmethod(end_class)  # type: ignore[assignment,method-assign]  # as for run
    unittest.TestResult._exc_info_to_string = failure_told  # type: ignore[attr-defined]  # every kind of failure passes it
    subprocess.Popen.__init__ = start_guarded  # type: ignore[method-assign]  # whatever env a test gives its child
    atexit.register(at_exit)
    sys.addaudithook(guard.hook)  # never taken off: Python has no way to
    return guard


def tell_the_test(tried: str) -> None:
    """Said by a child, in a file that the test reads when it ends."""
    with Path(__file__).with_name(TRIED).open("a", encoding="utf-8") as f:
        f.write(f"{tried}\n")


if __name__ == "sitecustomize":
    sys.addaudithook(Guard("a Python that the test started", tell_the_test).hook)
