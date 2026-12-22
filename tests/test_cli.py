"""The command line itself: what cli.main does before any command starts."""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import cli, files

# A fake key: no test may hold a real one. It must never appear in any output, log or exception.
FAKE_KEY = "fake-key-0000-never-shown"
SRC = Path(__file__).resolve().parent.parent / "src"


def without_keys() -> dict[str, str]:
    """This environment without the three names the key file sets, so a key you exported plays no part."""
    return {k: v for k, v in os.environ.items() if k not in files.ENV_NAMES}


class KeyFileBeforeAnyCommand(unittest.TestCase):
    """Every command reads the key file, not only the systemd services (decision 0012, section 4)."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        patch = mock.patch.dict(os.environ, without_keys() | {"ROLECRAWL_HOME": tmp.name}, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_command_typed_at_a_terminal_sees_the_key_from_the_file(self) -> None:
        files.write_text(self.home / "env", f"ANTHROPIC_API_KEY={FAKE_KEY}\n")
        (self.home / "env").chmod(0o600)
        seen: dict[str, str | None] = {}

        def command(*_: Any) -> None:
            seen["key"] = os.environ.get("ANTHROPIC_API_KEY")

        with mock.patch.object(cli, "run", command):
            cli.main(["calibrate"])
        self.assertEqual(seen["key"], FAKE_KEY)

    def test_what_is_wrong_with_the_file_goes_to_stderr_without_any_value(self) -> None:
        files.write_text(
            self.home / "env",
            f"PATH={FAKE_KEY}\n{FAKE_KEY}\nANTHROPIC_API_KEY {FAKE_KEY}\n",
        )
        (self.home / "env").chmod(0o644)
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(cli, "run"),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            cli.main(["calibrate"])
        self.assertNotIn(FAKE_KEY, out.getvalue() + err.getvalue())
        self.assertEqual(out.getvalue(), "")
        self.assertIn("skipped line 1, which sets a name it ignores", err.getvalue())
        self.assertIn("skipped lines 2, 3, each of which is not NAME=value", err.getvalue())
        self.assertNotIn(FAKE_KEY, os.environ.get("PATH", ""))

    def test_no_color_turns_colour_off_for_the_key_file_warnings_too(self) -> None:
        files.write_text(self.home / "env", "PATH=/nowhere\n")
        (self.home / "env").chmod(0o600)
        err = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"FORCE_COLOR": "1"}),
            mock.patch.object(cli, "run"),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(err),
        ):
            cli.main(["--no-color", "calibrate"])
        self.assertIn("skipped line 1", err.getvalue())
        self.assertNotIn("\x1b", err.getvalue())

    def test_loading_the_command_line_leaves_llm_unloaded_so_claude_code_gets_the_key(self) -> None:
        # llm.ENV, which every claude -p gets, copies os.environ when llm is first imported. So the file must be
        # read before then: cli.main reads it before importing any command, and importing cli loads no llm.
        files.write_text(self.home / "env", f"ANTHROPIC_API_KEY={FAKE_KEY}\n")
        (self.home / "env").chmod(0o600)
        code = (
            "import sys\n"
            "from rolecrawl import cli\n"
            "assert 'rolecrawl.llm' not in sys.modules, 'cli loads llm before the key file is read'\n"
            "cli.load_env()\n"
            "from rolecrawl import llm\n"
            f"print(llm.CC_ENV.get('ANTHROPIC_API_KEY') == {FAKE_KEY!r})\n"
        )
        child = subprocess.run(
            [sys.executable, "-c", code],
            env=os.environ | {"PYTHONPATH": str(SRC)},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        self.assertEqual((child.returncode, child.stdout.strip()), (0, "True"), child.stderr)
        self.assertNotIn(FAKE_KEY, child.stdout + child.stderr)


class NoConsole(unittest.TestCase):
    """Under pythonw.exe there is no console: stdout and stderr are None (decision 0012, section 3)."""

    def test_a_missing_stdout_and_stderr_are_replaced_so_nothing_raises(self) -> None:
        with mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
            try:
                cli.main(["--version"])
                with self.assertRaises(SystemExit) as stop:
                    cli.main(["no-such-command"])  # an error and the usage, both on stderr
                self.assertEqual(stop.exception.code, 2)
                replaced = (sys.stdout, sys.stderr)
            finally:
                for stream in (sys.stdout, sys.stderr):
                    if stream is not None:
                        stream.close()
        for stream in replaced:
            self.assertEqual(stream.name, os.devnull)
            self.assertEqual(stream.encoding, "utf-8")

    def test_a_console_that_is_there_is_left_alone(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
            cli.replace_missing()
            self.assertIs(sys.stdout, out)
            self.assertIs(sys.stderr, err)


if __name__ == "__main__":
    unittest.main()


class DeprecatedAlias(unittest.TestCase):
    """The mechanism for the next renamed command, held with a made-up alias now that none is deprecated."""

    def call(self, *argv: str) -> tuple[list[list[str]], str, str]:
        """The arguments the alias ran with, then stdout and stderr, for rolecrawl `argv`."""
        ran: list[list[str]] = []
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.dict(cli.COMMANDS, {"oldname": ("check_docs", "main", "the old name")}),
            mock.patch.dict(cli.DEPRECATED, {"oldname": ("check --claims", "6.0.0")}),
            mock.patch.object(cli, "run", lambda *args: ran.append(args[-1])),
            mock.patch.dict(os.environ, {"ROLECRAWL_PROGRAM": "rolecrawl", "NO_COLOR": "1"}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            cli.main(list(argv))
        return ran, out.getvalue(), err.getvalue()

    def test_each_use_warns_once_on_stderr_with_what_to_type_instead_and_still_runs(self) -> None:
        ran, out, err = self.call("oldname", "Acme")
        self.assertEqual(ran, [["Acme"]])
        self.assertEqual(out, "")
        self.assertEqual(
            err, "  ! Deprecated: use rolecrawl check --claims instead. rolecrawl oldname is removed in 6.0.0.\n"
        )

    def test_asking_for_its_help_prints_no_warning(self) -> None:
        for spelling in ("-h", "-hh", "--he", "--help"):
            with self.subTest(spelling=spelling):
                ran, _, err = self.call("oldname", spelling)
                self.assertEqual(ran, [[spelling]])
                self.assertEqual(err, "")

    def test_the_command_list_leaves_it_out(self) -> None:
        _, out, _ = self.call("--help")
        self.assertIn("\n  check ", out)
        self.assertNotIn("oldname", out)
