"""The command line itself: what cli.main does before any command starts."""

from __future__ import annotations

import contextlib
import errno
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import cli, files, notify, run, saved_files, settings_file, ui, vault_files

from . import support
from .support import TEST_CONFIG, own_state_folder

# A fake key: no test may hold a real one. It must never appear in any output, log or exception.
FAKE_KEY = "fake-key-0000-never-shown"
FAKE_SIGN_IN = "fake-oauth-0000-never-shown"
SRC = Path(__file__).resolve().parent.parent / "src"


# Where a gateway the machine's environment names would send Claude Code: ai_claude_code.GATEWAY, written out so this
# module never imports llm, whose import the tests here time.
GATEWAY = ("ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS")


def without_keys() -> dict[str, str]:
    """This environment without the key file's three names or a gateway, so nothing you exported plays a part."""
    return {k: v for k, v in os.environ.items() if k not in (*files.ENV_NAMES, *GATEWAY)}


@unittest.skipIf(sys.platform == "win32" or os.geteuid() == 0, "a folder's permissions stop neither Windows nor root")
class AVaultThatCannotBeRead(unittest.TestCase):
    """The checks before each command read the vault first, and leave what is wrong with it to the command's own."""

    def setUp(self) -> None:
        own_state_folder(self)
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.vault = tmp / "Notes"
        self.roles = self.vault / "Job Search" / "Roles"
        self.roles.mkdir(parents=True)
        settings_file = TEST_CONFIG.read_text(encoding="utf-8").replace('"~/Notes"', files.toml_value(str(self.vault)))
        files.write_text(tmp / "config.toml", settings_file)
        self.enterContext(mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(tmp / "config.toml"), "NO_COLOR": "1"}))
        self.roles.chmod(0)
        self.addCleanup(self.roles.chmod, 0o700)

    def stop(self, *command: str) -> str:
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
            cli.main(list(command))
        self.assertEqual(stop.exception.code, 1)
        return " ".join(err.getvalue().split())

    def test_every_command_that_needs_the_board_names_the_vault_and_none_calls_it_a_bug(self) -> None:
        why = "cannot be read (Permission denied), so nothing was done."
        for command in (
            ["calibrate"],
            ["export"],
            ["tracker"],
            ["migrate"],
            ["restore", "Acme"],
            ["research", "Acme"],
            ["draft", "Acme"],
            ["add", "https://jobs.example.com/1"],
        ):
            for shut in (self.roles, self.roles.parent):
                mode = shut.stat().st_mode
                with self.subTest(command[0], shut=shut.name):
                    shut.chmod(0)
                    try:
                        said = self.stop(*command)
                    finally:
                        shut.chmod(mode)
                    self.assertIn(why, said)
                    self.assertNotIn("bug", said)

    def test_a_run_that_nobody_watches_sends_its_alert_and_its_failed_heartbeat(self) -> None:
        with (
            mock.patch.object(run, "setup_logging"),
            mock.patch.object(notify, "send") as alert,
            mock.patch.object(notify, "heartbeat") as heartbeat,
        ):
            self.stop("run")
        self.assertEqual(
            alert.call_args.args[2],
            "Your vault cannot be read. Check its drive or its sync tool. Once that is fixed, the next run catches up.",
        )
        self.assertFalse(heartbeat.call_args.kwargs["ok"])
        self.assertIn(
            "Your vault cannot be read (Permission denied), so nothing was done.", heartbeat.call_args.kwargs["detail"]
        )


class AFolderItCannotWriteTo(unittest.TestCase):
    """A folder with another owner stops a command with what to do, and is not called a bug."""

    def stop(self, e: Exception) -> str:
        err = io.StringIO()
        with (
            mock.patch.object(cli, "run", side_effect=e),
            mock.patch.object(cli, "crash_report", return_value=Path("crash.log")),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            cli.main(["calibrate"])
        self.assertEqual(stop.exception.code, 1)
        return " ".join(err.getvalue().split())

    def test_its_own_folders_and_those_above_them_are_named(self) -> None:
        for path in (saved_files.STATE / "logs", saved_files.STATE.parent, saved_files.DATA / "companies.json"):
            for code in (errno.EACCES, errno.EROFS):
                with self.subTest(path=path, code=code):
                    said = self.stop(OSError(code, "no", str(path)))
                    self.assertIn("cannot be written to", said)
                    self.assertNotIn("a bug", said)

    def test_any_other_file_or_fault_is_still_a_crash(self) -> None:
        for e in (
            PermissionError(errno.EACCES, "no", "/elsewhere/x"),
            FileNotFoundError(errno.ENOENT, "gone", str(saved_files.STATE / "x.json")),
            OSError(errno.EIO, "broken"),  # with no file to name
        ):
            with self.subTest(e):
                self.assertIn("a bug", self.stop(e))

    def test_a_disk_that_gives_an_error_is_named_and_never_called_a_bug(self) -> None:
        said = self.stop(OSError(errno.EIO, "broken", str(saved_files.STATE / "seen.json")))
        self.assertIn("The disk gave an error at", said)
        self.assertIn("seen.json, so this stopped. Check that disk or drive, then run it again.", said)
        self.assertNotIn("a bug", said)

    def test_a_note_that_moved_or_that_another_program_holds_is_named_and_never_called_a_bug(self) -> None:
        note = str(Path(support.CFG["vault"]).expanduser() / "Job search" / "Roles" / "Acme" / "Index.md")
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "config.toml"
            settings.write_text(f"vault = {json.dumps(support.CFG['vault'])}\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(settings)}):
                gone = self.stop(FileNotFoundError(errno.ENOENT, "gone", note))
                held = self.stop(PermissionError(errno.EACCES, "held", note))
                changing = self.stop(vault_files.NoteChangedError(Path(note)))
        self.assertIn(
            "was moved, renamed or deleted while rolecrawl was using it, so this stopped. Run it again.", gone
        )
        self.assertIn("cannot be written to, so this stopped. Another program may have it open", held)
        self.assertIn("was being changed by another program, so it was left as it is and this stopped.", changing)
        self.assertNotIn("a bug", gone + held + changing)

    def test_a_damaged_file_says_what_to_do_and_is_never_called_a_bug(self) -> None:
        said = self.stop(saved_files.DamagedError(saved_files.STATE / "seen.json"))
        self.assertIn("seen.json is damaged and cannot be read, so this stopped. Put back a copy of it", said)
        self.assertNotIn("a bug", said)


class KeyFileBeforeAnyCommand(unittest.TestCase):
    """Every command reads the key file, not only the systemd services (decision 0012)."""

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

    # Run in a child process, as a real command is: ai_program.ENV is built on import.
    # It prints only whether each name is there, never a value, so a failure shows no key.
    REPORT = (
        "import json, sys\n"
        "from rolecrawl import cli\n"
        "early = [m for m in sys.modules if m.startswith(('rolecrawl.llm', 'rolecrawl.ai_'))]\n"
        "assert not early, f'cli loads {early} before the key file is read'\n"
        "cli.load_env()\n"
        "from rolecrawl import ai_claude_code, ai_program\n"
        "names = ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN')\n"
        "given = ai_claude_code.claude_env(ai_program.environment())\n"
        "gone = names + (ai_claude_code.GATEWAY if any(ai_program.ENV.get(n) for n in names[:2]) else ())\n"
        "rest = ai_claude_code.claude_env({k: v for k, v in ai_program.ENV.items() if k not in gone})\n"
        "print(json.dumps({\n"
        "    'pipeline': [n for n in names if n in ai_program.ENV],\n"
        "    'claude_code': [n for n in names if n in given],\n"
        "    'oauth_intact': given.get('CLAUDE_CODE_OAUTH_TOKEN') == ai_program.ENV.get('CLAUDE_CODE_OAUTH_TOKEN'),\n"
        "    'rest_unchanged': {k: v for k, v in given.items() if k not in gone} == rest,\n"
        "}))\n"
    )

    def child(self, exported: dict[str, str], code: str = REPORT) -> dict[str, Any]:
        """What a command started with `exported` in its environment gives the pipeline and Claude Code."""
        child = subprocess.run(
            [sys.executable, "-c", code],
            env=without_keys() | {"ROLECRAWL_HOME": str(self.home), "PYTHONPATH": str(SRC)} | exported,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        self.assertEqual(child.returncode, 0, child.stderr.replace(FAKE_KEY, "<key>"))
        self.assertNotIn(FAKE_KEY, child.stdout + child.stderr)
        seen: dict[str, Any] = json.loads(child.stdout.strip().splitlines()[-1])
        return seen

    def save(self, text: str) -> None:
        files.write_text(self.home / "env", text)
        (self.home / "env").chmod(0o600)

    def assert_kept_from_claude_code(self, seen: dict[str, Any]) -> None:
        self.assertIn("ANTHROPIC_API_KEY", seen["pipeline"])  # the api backend and the prose check still have it
        self.assertEqual(
            seen["claude_code"], ["CLAUDE_CODE_OAUTH_TOKEN"] if "CLAUDE_CODE_OAUTH_TOKEN" in seen["pipeline"] else []
        )
        self.assertTrue(seen["oauth_intact"])
        self.assertTrue(seen["rest_unchanged"])

    def test_a_key_from_the_key_file_reaches_the_pipeline_and_never_claude_code_and_the_oauth_token_does(self) -> None:
        self.save(f"ANTHROPIC_API_KEY={FAKE_KEY}\nCLAUDE_CODE_OAUTH_TOKEN={FAKE_SIGN_IN}\n")
        seen = self.child({})
        self.assertIn("CLAUDE_CODE_OAUTH_TOKEN", seen["claude_code"])
        self.assert_kept_from_claude_code(seen)

    def test_a_key_the_systemd_unit_loaded_from_the_key_file_never_reaches_claude_code(self) -> None:
        # EnvironmentFile= puts the file's values in the environment before Python starts, so they look exported.
        self.save(f"ANTHROPIC_API_KEY={FAKE_KEY}\nANTHROPIC_AUTH_TOKEN={FAKE_KEY}-b\n")
        seen = self.child({"ANTHROPIC_API_KEY": FAKE_KEY, "ANTHROPIC_AUTH_TOKEN": f"{FAKE_KEY}-b"})
        self.assert_kept_from_claude_code(seen)

    def test_a_key_exported_in_your_shell_never_reaches_claude_code(self) -> None:
        self.save(f"ANTHROPIC_API_KEY={FAKE_KEY}-file\n")
        self.assert_kept_from_claude_code(self.child({"ANTHROPIC_API_KEY": FAKE_KEY}))

    def test_a_key_inherited_from_a_rolecrawl_command_whose_key_file_has_since_changed_never_reaches_claude_code(
        self,
    ) -> None:
        # A long-running watcher loaded the key when it started; then the line went from the file. A command the
        # watcher starts inherits the old key in its environment, as files.command() passes all of it.
        self.save(f"ANTHROPIC_API_KEY={FAKE_KEY}\n")
        parent = (
            "import os, subprocess, sys\n"
            "from rolecrawl import cli\n"
            "cli.load_env()\n"
            f"open(os.path.join({str(self.home)!r}, 'env'), 'w', encoding='utf-8').write('# emptied\\n')\n"
            f"done = subprocess.run([sys.executable, '-c', {self.REPORT!r}], env=os.environ, timeout=60, check=False)\n"
            "sys.exit(done.returncode)\n"
        )
        self.assert_kept_from_claude_code(self.child({}, code=parent))


class ReaderGone(unittest.TestCase):
    """What reads the output can close it early, as `head` does, or a pager that you quit. That is no bug."""

    # Its output is longer than a pipe holds, so it is still writing when the reader has gone.
    LONG = (
        "from rolecrawl import cli, status, ui\n"
        "status.main = lambda: [write('a line ' * 20) for _ in range(5000) for write in (ui.out, ui.say)]\n"
    )

    def stopped(self, args: list[str], code: str = LONG, stderr: int = subprocess.PIPE) -> tuple[int, bytes]:
        """The exit code of a command whose output is closed after its first bytes, and what it said on stderr."""
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        child = subprocess.Popen(
            [sys.executable, "-c", f"{code}cli.main({args})\n"],
            env=os.environ | {"PYTHONPATH": str(files.SHIPPED.parent), "XDG_STATE_HOME": home.name},
            stdout=subprocess.PIPE,
            stderr=stderr,
        )
        assert child.stdout
        child.stdout.read(1)
        child.stdout.close()
        said = child.stderr.read() if child.stderr else b""
        if child.stderr:
            child.stderr.close()
        ended = child.wait(timeout=60)
        self.assertEqual([p.name for p in Path(home.name).rglob("crash-*")], [])
        return ended, said

    def test_a_command_stops_with_exit_1_no_message_and_no_crash_report(self) -> None:
        code = self.LONG.replace("(ui.out, ui.say)", "(ui.out,)")
        self.assertEqual(self.stopped(["status"], code), (1, b""))

    def test_nor_is_there_one_when_its_messages_went_to_the_same_reader(self) -> None:
        self.assertEqual(self.stopped(["status"], stderr=subprocess.STDOUT), (1, b""))

    def test_help_that_nobody_reads_is_no_error_either(self) -> None:
        read, write = os.pipe()
        os.close(read)
        with os.fdopen(write, "wb") as nobody:
            done = subprocess.run(
                [sys.executable, "-m", "rolecrawl", "status", "--help"],
                env=os.environ | {"PYTHONPATH": str(files.SHIPPED.parent)},
                stdout=nobody,
                stderr=subprocess.PIPE,
                timeout=60,
                check=False,
            )
        self.assertEqual((done.returncode, done.stderr), (1, b""))

    def test_a_command_that_only_logs_goes_on_with_its_work(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            done = Path(tmp) / "done"
            work = f"[logging.warning('a line ' * 20) for _ in range(5000)] and pathlib.Path({str(done)!r}).touch()"
            code = f"import logging, pathlib\nfrom rolecrawl import cli, status\nstatus.main = lambda: {work}\n"
            self.assertEqual(self.stopped(["status"], code=code, stderr=subprocess.STDOUT), (0, b""))
            self.assertTrue(done.exists())

    @unittest.skipUnless(Path("/dev/full").exists(), "only Linux has a device that is always full")
    def test_a_result_that_no_longer_fits_on_the_disk_is_said_with_no_traceback(self) -> None:
        with Path("/dev/full").open("wb") as full:
            done = subprocess.run(
                [sys.executable, "-m", "rolecrawl", "status", "--help"],
                env=os.environ | {"PYTHONPATH": str(files.SHIPPED.parent)},
                stdout=full,
                stderr=subprocess.PIPE,
                timeout=60,
                check=False,
            )
        self.assertNotEqual(done.returncode, 0)
        self.assertIn(files.DISK_FULL.encode(), done.stderr)
        self.assertNotIn(b"Traceback", done.stderr)

    def test_nor_does_a_line_of_the_log_that_nobody_read_leave_a_report(self) -> None:
        logs = "[logging.warning('a line ' * 20) for _ in range(5000)]"
        for then in ("ui.result().__enter__()", "discover.cli()"):
            code = (
                "import logging\nfrom rolecrawl import cli, common, discover, status, ui\n"
                "discover.main = common.save_robots = lambda: None\n"
                f"status.main = lambda: {logs} and {then}\n"
            )
            with self.subTest(then):
                ended, said = self.stopped(["status"], code=code, stderr=subprocess.STDOUT)
                self.assertEqual((ended, said), (0 if "discover" in then else 1, b""))

    def test_a_fault_that_windows_numbers_alike_is_still_said(self) -> None:
        fault = OSError(errno.EINVAL, "Invalid argument")  # as when a network drive goes away while a note is read
        err = io.StringIO()
        with (
            mock.patch.object(sys, "platform", "win32"),
            mock.patch.object(cli, "run", side_effect=fault),
            mock.patch.object(cli, "crash_report", return_value=Path("crash.log")),
            mock.patch.object(sys, "stderr", err),
            self.assertRaises(SystemExit) as stop,
        ):
            cli.main(["status"])
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("crash.log", err.getvalue())

    def test_a_write_that_windows_refuses_so_is_a_reader_that_has_gone(self) -> None:
        read, write = os.pipe()
        self.addCleanup(os.close, read)
        self.addCleanup(os.close, write)
        refused = OSError(errno.EINVAL, "Invalid argument")
        with tempfile.TemporaryFile() as file, mock.patch.object(sys, "platform", "win32"):
            # To a file, as on a network drive that goes away, it is a fault like any other
            for goes_to, raised in ((write, ui.ReaderGoneError), (file.fileno(), OSError)):
                stdout = mock.Mock(write=mock.Mock(side_effect=refused), fileno=mock.Mock(return_value=goes_to))
                with (
                    self.subTest(raised),
                    mock.patch.object(sys, "stdout", stdout),
                    mock.patch.object(sys, "stderr", io.StringIO()),
                    self.assertRaises(OSError) as stop,
                ):
                    ui.out("a line")
                self.assertIs(type(stop.exception), raised)
                self.assertEqual(stop.exception.errno, errno.EINVAL)


class NoConsole(unittest.TestCase):
    """Under pythonw.exe there is no console: stdout and stderr are None (docs/development/board-and-watcher.md)."""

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


class OptionsForEveryCommand(unittest.TestCase):
    def test_what_follows_two_dashes_is_the_commands_own_never_an_option(self) -> None:
        with mock.patch.dict(os.environ, without_keys(), clear=True):
            self.assertEqual(cli.take_global_options(["research", "--", "-q"]), ["research", "--", "-q"])
            self.assertNotIn("ROLECRAWL_QUIET", os.environ)
            self.assertEqual(cli.take_global_options(["research", "-q", "--", "-q"]), ["research", "--", "-q"])
            self.assertEqual(os.environ["ROLECRAWL_QUIET"], "1")

    def take(self, *args: str) -> tuple[list[str], bool]:
        """What is left for the command from `args`, and whether --quiet was among them."""
        with mock.patch.dict(os.environ, without_keys(), clear=True):
            os.environ.pop("ROLECRAWL_QUIET", None)
            return cli.take_global_options(list(args)), "ROLECRAWL_QUIET" in os.environ

    def test_quiet_is_found_among_joined_letters(self) -> None:
        for typed in ("-nq", "-qn"):
            self.assertEqual(self.take("run", typed), (["run", "-n"], True))
        self.assertEqual(self.take("-q", "run"), (["run"], True))
        self.assertEqual(self.take("run", "-qq"), (["run"], True))  # never a lone -, which means stdin
        self.assertEqual(self.take("run", "-nql5"), (["run", "-nl5"], True))

    def test_a_q_in_a_value_or_beside_an_unknown_letter_is_not_quiet(self) -> None:
        for args in (
            ["add", "-tq.txt", "-"],
            ["add", "-cAcquia", "x"],
            ["run", "-zq"],
            ["run", "-quiet"],
            ["add", "-"],
        ):
            with self.subTest(args=args):
                self.assertEqual(self.take(*args), (args, False))

    def test_an_h_in_a_value_does_not_ask_for_help(self) -> None:
        for args in (["-nh"], ["-h"], ["--he"], ["-1h"]):
            self.assertTrue(cli.asks_for_help(args), args)
        for args in (["-o/home/roles.csv"], ["-tthe.txt"], ["-cAhold"], ["--", "-h"], ["-"], ["-nl5"]):
            self.assertFalse(cli.asks_for_help(args), args)

    def test_a_full_name_with_one_hyphen_adds_nothing(self) -> None:
        from rolecrawl import add

        err = io.StringIO()
        with (
            mock.patch.dict(os.environ),  # cli.run sets how it was started, in both
            mock.patch.object(sys, "argv", ["rolecrawl"]),
            mock.patch.object(add, "config", return_value={}),
            mock.patch.object(add, "add_advert") as added,
            mock.patch.object(add, "setup_logging"),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            cli.main(["add", "-company=Acme", "https://jobs.example.com/acme/1"])
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("Did you mean --company?", " ".join(err.getvalue().split()))
        added.assert_not_called()

    def test_the_version_and_the_help_have_a_letter(self) -> None:
        for letter, option in (("-V", "--version"), ("-h", "--help")):
            shown = []
            for typed in (letter, option):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    cli.main([typed])
                shown.append(out.getvalue())
            self.assertEqual(shown[0], shown[1])
            self.assertIn(f"{option} (or {letter})", cli.usage())
        self.assertIn("  -q, --quiet     only", cli.usage())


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


class GuessedCommand(unittest.TestCase):
    """A word other tools use for a command gets an answer for this computer, not the whole list of commands."""

    # What someone typed, and what its answer must hold, on the tests' own settings and installed with pip.
    ANSWERED: ClassVar[dict[tuple[str, ...], tuple[str, ...]]] = {
        ("update", "upgrade"): ("-m pip install --upgrade rolecrawl", "rolecrawl init", "upgrading.md#upgrade"),
        ("config", "settings", "edit"): (ui.short(settings_file.config_path()), "rolecrawl init"),
        ("log", "logs"): (ui.short(saved_files.LOGS), "pipeline.log", "watch.log"),
        ("start", "restart"): ("rolecrawl schedule sets up",),
        ("stop", "pause"): ("rolecrawl schedule --off turns off", "rolecrawl schedule sets them up again"),
        ("setup", "install"): ("rolecrawl init", "keeps the settings you have"),
        ("test", "diagnose", "health"): ("rolecrawl doctor", "tries each part"),
        ("open", "board", "list", "ls", "show", "roles", "queue"): (
            f"{Path('Job Search', 'Tracker.base')}",
            "rolecrawl export --output ~/Documents/roles.csv",
        ),
        ("search", "find", "fetch", "sync", "review"): ("rolecrawl run",),
        ("retry", "resume"): ("rolecrawl run", 'rolecrawl draft "<Company>"'),
        ("theme", "themes", "look", "style", "print"): ("rolecrawl preview shows", "rolecrawl preview --all"),
        ("apply", "cv", "letter"): ('rolecrawl draft "<Company>"', "You send them yourself"),
        ("undo", "archive", "bin", "remove", "delete", "rm"): (
            "Shortlisted",
            "Not applying",
            'rolecrawl restore "<Company>"',
            "applications.md#moving-a-card-back",
        ),
        ("cost", "usage", "spend"): (
            "'. Only an AI that you reach with a key charges by use.",
            "rolecrawl status shows this month's cost",
            "today's calls to any AI",
            "how-it-works.md#spend",
        ),
        ("model",): (
            "review_model, research_model and draft_model",
            ui.short(settings_file.config_path()),
            "configuration.md#how-the-ai-reviews",
        ),
        ("ai", "login"): ("ai_provider", "choosing-an-ai.md#switch-to-another-ai"),
        ("uninstall",): ("rolecrawl schedule --off", "operations.md#uninstall"),
        ("https://jobs.example.com/acme/1?a=1&b=2",): ('rolecrawl add "<link>"',),
    }

    def typed(self, *argv: str, cfg: Path | None = None, **patches: Any) -> tuple[int, str, str]:
        """The exit code, stdout and stderr, each with its spaces as one, for rolecrawl `argv`."""
        out, err, code = io.StringIO(), io.StringIO(), 0
        env = {"ROLECRAWL_PROGRAM": "rolecrawl", "NO_COLOR": "1"} | ({"ROLECRAWL_CONFIG": str(cfg)} if cfg else {})
        where = {"installed_with": mock.Mock(return_value="pip")} | patches
        with (
            mock.patch.dict(os.environ, env),
            mock.patch.multiple(files, **where),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            try:
                cli.main(list(argv))
            except SystemExit as e:
                code = int(e.code or 0)
        return code, out.getvalue(), " ".join(err.getvalue().split())

    def test_each_gets_one_answer_with_the_paths_and_steps_of_this_computer(self) -> None:
        for words, parts in self.ANSWERED.items():
            for word in words:
                with self.subTest(word=word):
                    code, out, err = self.typed(word)
                    self.assertEqual((code, out), (2, ""))
                    self.assertIn(f"There's no command {word!r}.", err)
                    for part in parts:
                        self.assertIn(part, err)
                    self.assertNotIn("usage:", err)
                    self.assertNotIn("{", err)

    def test_every_word_in_the_table_is_tried_here(self) -> None:
        tried = {word for words in self.ANSWERED for word in words if ":" not in word}
        self.assertEqual({word for words in cli.GUESSES for word in words}, tried)

    def test_a_word_that_is_a_command_has_no_answer_left(self) -> None:
        both = {word for words in cli.GUESSES for word in words} & {*cli.COMMANDS, *cli.REMOVED, "help", "version"}
        self.assertEqual(both, set(), "a word that became a command leaves GUESSES")

    def test_every_command_an_answer_names_exists_and_has_the_options_it_gives(self) -> None:
        said = [*cli.GUESSES.values(), *cli.GUESSES_IN_IMAGE.values(), *cli.UPDATES.values()]
        named = {(m[1], *m[2].split()) for text in said for m in re.finditer(r"\{me\} (\w+)((?: --[\w-]+)*)", text)}
        self.assertGreater(len(named), 5)
        self.assertEqual("".join(said).count("{me} "), sum(len(re.findall(r"\{me\} \w+", text)) for text in said))
        for command, *options in sorted(named):
            with self.subTest(command=command, options=options):
                self.assertIn(command, cli.COMMANDS)
                shown = self.typed(command, "--help")[1]
                for option in options:
                    self.assertIn(option, shown)

    def test_the_spreadsheet_an_answer_offers_is_written_from_the_clones_own_folder(self) -> None:
        # A path in the clone is refused, and a bare file name typed there is one.
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / "Documents").mkdir()
            as_home = {"HOME": folder, "USERPROFILE": folder}
            with mock.patch.dict(os.environ, as_home), contextlib.chdir(files.ROOT):
                settings_file.config()["roles_dir"].mkdir(parents=True)
                offered = re.search(r"rolecrawl (export --output \S+)", self.typed("list")[2])
                assert offered
                code, out, err = self.typed(*offered[1].split())
            self.assertEqual((code, out), (0, f"{(home / 'Documents' / 'roles.csv').resolve()}\n"), err)

    def test_in_the_container_the_spreadsheet_goes_in_a_folder_of_the_server(self) -> None:
        with mock.patch("rolecrawl.systems.in_image", return_value=True):
            offered = re.search(r"export --output (/\w+)/roles\.csv", self.typed("list")[2])
        assert offered
        mounts = re.findall(
            r"(?m)^ +- \S+:(/\w+)$", (files.ROOT / "deploy" / "compose.yaml").read_text(encoding="utf-8")
        )
        self.assertIn(offered[1], mounts)

    def test_help_for_one_gets_the_same_answer(self) -> None:
        self.assertEqual(self.typed("help", "logs"), self.typed("logs"))

    def test_version_prints_the_version(self) -> None:
        code, out, err = self.typed("version")
        self.assertEqual((code, out, err), (0, f"rolecrawl {cli.version()}\n", ""))

    def test_the_way_to_update_and_uninstall_is_the_one_rolecrawl_was_installed_with(self) -> None:
        clone = ui.short(files.ROOT)
        for route, update in {
            "git": f"run git pull in {clone} and then",
            "download": "https://github.com/sgarciagallego/rolecrawl/releases",
            "pipx": "run pipx upgrade rolecrawl and then",  # no comma after it, which would be copied with it
            "uv": "run uv tool upgrade rolecrawl and then",
            "pip": "-m pip install --upgrade rolecrawl and then",
        }.items():
            with self.subTest(route=route):
                err = self.typed("update", installed_with=mock.Mock(return_value=route))[2]
                self.assertIn(update, err)
                self.assertIn("rolecrawl init", err)

    def test_the_pip_command_names_the_whole_path_of_python_in_quotes(self) -> None:
        # Under the home folder, where every other path in a message starts with ~, and with a space in it.
        python = str(Path.home() / "My tools" / "bin" / "python3")
        for platform, call in (("linux", ""), ("win32", "& ")):  # PowerShell runs a path in quotes only after an &
            with (
                self.subTest(platform=platform),
                mock.patch.object(files, "installed_with", return_value="pip"),
                mock.patch.object(sys, "executable", python),
                mock.patch.object(sys, "platform", platform),
            ):
                self.assertIn(f'run {call}"{python}" -m pip install --upgrade rolecrawl and then', cli.answer("update"))

    def test_in_the_container_the_steps_are_dockers(self) -> None:
        for word, parts in {
            "update": ("deployment.md#updating",),
            "start": ("docker compose up -d",),
            "stop": ("docker compose stop", "deployment.md#pause-the-daily-runs"),
            "uninstall": ("docker compose down", "deployment.md#folders"),
        }.items():
            with self.subTest(word=word), mock.patch("rolecrawl.systems.in_image", return_value=True):
                err = self.typed(word)[2]
                for part in parts:
                    self.assertIn(part, err)
                self.assertNotIn("--off", err)

    def test_before_setup_an_answer_that_needs_your_settings_says_to_set_up(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "config.toml"
            for word in ("config", "board"):
                with self.subTest(word=word):
                    err = self.typed(word, cfg=missing)[2]
                    self.assertIn("rolecrawl is not set up here yet. rolecrawl init does that.", err)
            self.assertIn("pipeline.log", self.typed("logs", cfg=missing)[2])

    def test_with_a_mistake_in_your_settings_the_file_is_named_and_the_board_is_not_guessed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "config.toml"
            broken.write_text("vault = [", encoding="utf-8")
            code, _, err = self.typed("board", cfg=broken)
            self.assertEqual(code, 2)
            self.assertIn(f"{ui.short(broken)} needs fixing first. rolecrawl init says what is wrong.", err)
            self.assertIn(f"Your settings are in {ui.short(broken)}.", self.typed("config", cfg=broken)[2])

    def test_every_page_an_answer_links_has_that_section(self) -> None:
        said = [*cli.GUESSES.values(), *cli.GUESSES_IN_IMAGE.values()]
        links = {link for text in said for link in re.findall(r"\{docs\}([\w-]+\.md)#([\w-]+)", text)}
        self.assertGreater(len(links), 4)
        for page, anchor in links:
            with self.subTest(page=page, anchor=anchor):
                text = (files.ROOT / "docs" / page).read_text(encoding="utf-8")
                self.assertIn(f'<a id="{anchor}"></a>', text)

    def test_an_answer_writes_no_file(self) -> None:
        with mock.patch.object(files, "write_text") as wrote, mock.patch.object(files, "make_dir") as made:
            for word in ("logs", "board", "update"):
                self.typed(word)
        wrote.assert_not_called()
        made.assert_not_called()


class HowItWasInstalled(unittest.TestCase):
    """files.installed_with, from the file each installer leaves beside the program."""

    def test_each_installer_is_known_by_its_own_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            home, clone = Path(folder) / "venv", Path(folder) / "clone"
            home.mkdir()
            clone.mkdir()
            with mock.patch.object(sys, "prefix", str(home)), mock.patch.object(files, "ROOT", clone):
                self.assertEqual(files.installed_with(), "pip")
                (home / "uv-receipt.toml").touch()
                self.assertEqual(files.installed_with(), "uv")
                (home / "uv-receipt.toml").unlink()
                (home / "pipx_metadata.json").touch()
                self.assertEqual(files.installed_with(), "pipx")
                (clone / "rolecrawl").touch()  # the launcher: pipx install --editable runs the clone's own code
                self.assertEqual(files.installed_with(), "download")
                (clone / ".git").touch()  # a file in a worktree, a folder in a clone
                self.assertEqual(files.installed_with(), "git")
