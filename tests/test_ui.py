"""Tests for ui.py and cli.py: terminal output, prompts and how commands stop."""

from __future__ import annotations

import contextlib
import io
import os
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import files


class TerminalOutput(unittest.TestCase):
    """Styling follows clig.dev, NO_COLOR and FORCE_COLOR: plain text wherever a person isn't watching."""

    class Tty(io.StringIO):
        encoding = "utf-8"

        def isatty(self) -> bool:
            return True

    def env(self, **values: str) -> Any:
        clean = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "FORCE_COLOR", "TERM")}
        return mock.patch.dict(os.environ, clean | values, clear=True)

    def test_piped_output_is_never_styled(self) -> None:
        from rolecrawl import ui

        with self.env():
            self.assertEqual(ui.paint("x", ui.BOLD, ui.RED, stream=io.StringIO()), "x")

    def test_a_terminal_gets_bold_and_colour(self) -> None:
        from rolecrawl import ui

        with self.env():
            self.assertEqual(ui.paint("x", ui.BOLD, ui.RED, stream=self.Tty()), "\033[1;31mx\033[0m")

    def test_no_color_drops_colour_but_keeps_bold(self) -> None:
        from rolecrawl import ui

        with self.env(NO_COLOR="1"):
            self.assertEqual(ui.paint("x", ui.BOLD, ui.RED, stream=self.Tty()), "\033[1mx\033[0m")
            self.assertEqual(ui.paint("x", ui.RED, stream=self.Tty()), "x")

    def test_term_dumb_turns_styling_off_and_force_color_on(self) -> None:
        from rolecrawl import ui

        with self.env(TERM="dumb"):
            self.assertFalse(ui.styled(self.Tty()))
        with self.env(FORCE_COLOR="1"):
            self.assertTrue(ui.coloured(io.StringIO()))
        with self.env(FORCE_COLOR="1", NO_COLOR="1"):  # NO_COLOR wins, as in Python itself
            self.assertFalse(ui.styled(io.StringIO()))

    def test_no_color_flag_works_anywhere_on_the_line(self) -> None:
        from rolecrawl import cli

        with self.env(), contextlib.redirect_stdout(io.StringIO()) as out:
            cli.main(["--help", "--no-color"])
            self.assertEqual(os.environ.get("NO_COLOR"), "1")
        self.assertIn("usage:", out.getvalue())

    def test_symbols_fall_back_to_words_where_they_cannot_be_shown(self) -> None:
        from rolecrawl import ui

        ascii_out = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
        self.assertEqual(ui.symbol("✓", "ok", ascii_out), "ok")
        self.assertEqual(ui.symbol("✓", "ok", self.Tty()), "✓")

    def test_prompts_show_the_default_and_take_it_on_enter(self) -> None:
        from rolecrawl import ui

        with self.env(), mock.patch("builtins.input", return_value="") as typed:
            self.assertEqual(ui.ask("Which days", "daily"), "daily")
            self.assertEqual(typed.call_args.args[0], "? Which days [daily] ")
            self.assertTrue(ui.confirm("Go on?", default=True))
            self.assertEqual(typed.call_args.args[0], "? Go on? [Y/n] ")
            ui.ask("Where you live", note="optional")
            self.assertEqual(typed.call_args.args[0], "? Where you live (optional) ")

    def test_paths_under_home_are_shown_with_a_tilde(self) -> None:
        from rolecrawl import ui

        self.assertEqual(ui.short(Path.home() / "Career" / "Evidence.md"), "~/Career/Evidence.md")
        self.assertEqual(ui.short("/etc/hosts"), "/etc/hosts")

    def test_commands_name_the_clone_launcher_and_the_installed_command_apart(self) -> None:
        from rolecrawl import cli

        for argv0, said in [
            (str(files.ROOT / "rolecrawl"), "./rolecrawl"),
            ("/home/me/.local/bin/rolecrawl", "rolecrawl"),
            ("-m", "./rolecrawl"),  # python3 -m rolecrawl, from a clone
        ]:
            with self.subTest(argv0), mock.patch("sys.argv", [argv0]):
                self.assertEqual(cli.program(), said)

    def test_version_prints_the_name_and_the_version_in_pyproject(self) -> None:
        from rolecrawl import cli

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["--version"])
        project = files.read_toml(files.ROOT / "pyproject.toml")["project"]
        self.assertEqual(out.getvalue(), f"rolecrawl {project['version']}\n")

    def test_ctrl_c_or_ctrl_d_at_a_prompt_stops_without_a_traceback(self) -> None:
        from rolecrawl import cli

        for stop_key in (KeyboardInterrupt, EOFError):
            err = io.StringIO()
            with (
                self.subTest(stop_key.__name__),
                mock.patch.object(cli, "run", side_effect=stop_key),
                contextlib.redirect_stderr(err),
                self.assertRaises(SystemExit) as stop,
            ):
                cli.main(["init"])
            self.assertEqual(stop.exception.code, 130)
            self.assertIn("Stopped.", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())

    def test_a_settings_error_quotes_your_value_only_at_a_terminal(self) -> None:
        from rolecrawl import cli, settings

        class Terminal(io.StringIO):
            def isatty(self) -> bool:
                return True

        def bad_settings(*_: object) -> None:
            settings.load({"country": "Narnia"})

        for err, quoted in ((io.StringIO(), False), (Terminal(), True)):
            with (
                self.subTest(terminal=quoted),
                mock.patch.object(cli, "run", side_effect=bad_settings),
                contextlib.redirect_stderr(err),
                self.assertRaises(SystemExit),
            ):
                cli.main(["run"])
            self.assertIn("country", err.getvalue())
            self.assertEqual("Narnia" in err.getvalue(), quoted)

    def test_setup_without_a_terminal_says_how_to_take_the_defaults(self) -> None:
        from rolecrawl import cli

        err = io.StringIO()
        with (
            mock.patch("sys.stdin.isatty", return_value=False),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            cli.main(["init"])
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("--defaults", err.getvalue())


class HelpOnly(unittest.TestCase):
    """Every command's --help prints its help and does nothing else, even before setup (clig.dev)."""

    def test_every_command_helps_without_acting(self) -> None:
        self.assert_every_command_helps(config=None)

    def test_every_command_helps_when_config_toml_has_mistakes(self) -> None:
        # A typo in config.toml must not hide the help that would show how to fix it.
        self.assert_every_command_helps(config='salary_floor = "lots"\nno_such_setting = 1\n')

    def test_every_command_helps_when_config_toml_is_not_valid_toml(self) -> None:
        self.assert_every_command_helps(config="vault = [\n")

    def test_every_command_helps_when_config_toml_is_not_utf_8(self) -> None:
        self.assert_every_command_helps(config='vault = "~/Notes"\n', encoding="latin-1", extra='name = "Zoë"\n')

    def assert_every_command_helps(self, config: str | None, encoding: str = "utf-8", extra: str = "") -> None:
        import subprocess
        import sys
        import tempfile

        from rolecrawl import cli

        for name in cli.COMMANDS:
            with self.subTest(name), tempfile.TemporaryDirectory() as home:
                settings = Path(home) / "config" / "config.toml"
                if config is not None:
                    settings.parent.mkdir()
                    settings.write_text(config + extra, encoding=encoding)
                before = sorted(p for p in Path(home).rglob("*") if p.is_file())
                env = {
                    "HOME": home,
                    "PATH": os.environ["PATH"],
                    "NO_COLOR": "1",
                    "ROLECRAWL_NO_ALERTS": "1",
                    "ROLECRAWL_HOME": str(Path(home) / "config"),
                    "ROLECRAWL_CONFIG": str(settings),
                    "XDG_DATA_HOME": str(Path(home) / "data"),
                    "XDG_STATE_HOME": str(Path(home) / "state"),
                    "XDG_CACHE_HOME": str(Path(home) / "cache"),
                }
                r = subprocess.run(
                    [sys.executable, str(files.ROOT / "rolecrawl"), name, "--help"],
                    capture_output=True,
                    text=True,
                    env=env,
                    timeout=30,
                    check=False,
                    encoding="utf-8",
                    errors="replace",
                )
                self.assertEqual(r.returncode, 0, r.stderr[-300:])
                self.assertIn(f"usage: ./rolecrawl {name}", r.stdout)
                after = sorted(p for p in Path(home).rglob("*") if p.is_file())
                self.assertEqual(after, before, "help must write nothing")


class Bugs(unittest.TestCase):
    """An unexpected error is a short message for you and a saved report for whoever fixes it."""

    def test_a_crash_shows_where_the_report_is_not_a_traceback(self) -> None:
        import io
        import os
        import tempfile
        from contextlib import redirect_stderr
        from pathlib import Path
        from unittest import mock

        from rolecrawl import cli, common

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(common, "LOGS", Path(tmp)):
            err = io.StringIO()
            with (
                mock.patch.object(cli, "run", side_effect=KeyError("types")),
                mock.patch.dict(os.environ, {"ROLECRAWL_DEBUG": ""}),
                redirect_stderr(err),
                self.assertRaises(SystemExit) as stop,
            ):
                cli.main(["tracker"])
            reports = list(Path(tmp).glob("crash-*.log"))
            self.assertEqual(len(reports), 1)
            self.assertIn("KeyError: 'types'", reports[0].read_text(encoding="utf-8"))
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("That's a bug, not something you did", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())


class CommandName(unittest.TestCase):
    def test_an_installed_copy_names_itself_as_typed_without_the_dot_slash(self) -> None:
        import os
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import cli, relocate, restructure

        seen: list[tuple[str, str]] = []
        command = SimpleNamespace(main=lambda: seen.append((os.environ["ROLECRAWL_PROG"], cli.program())))
        with (
            mock.patch("sys.argv", ["/home/someone/.local/bin/rolecrawl"]),
            mock.patch("importlib.import_module", return_value=command),
            mock.patch.object(relocate, "pending", return_value=False),
            mock.patch.object(restructure, "pending_now", return_value=False),
            mock.patch.dict(os.environ, {}, clear=False),
        ):
            os.environ.pop("ROLECRAWL_PROGRAM", None)
            cli.main(["calibrate"])
        # Both the usage line and every message after the command starts.
        self.assertEqual(seen, [("rolecrawl calibrate", "rolecrawl")])

    def test_python_dash_m_names_an_installed_copy_without_the_dot_slash(self) -> None:
        # As the systemd timer and a cron line start it: there is no launcher beside an installed package.
        import tempfile

        clean = {k: v for k, v in os.environ.items() if k != "ROLECRAWL_PROGRAM"}
        with (
            tempfile.TemporaryDirectory() as site,
            mock.patch.object(files, "ROOT", Path(site)),
            mock.patch("sys.argv", [f"{site}/rolecrawl/__main__.py"]),
            mock.patch.dict(os.environ, clean, clear=True),
        ):
            self.assertEqual(files.program(), "rolecrawl")

    def test_the_command_list_and_a_command_help_show_examples_as_you_type_them(self) -> None:
        from rolecrawl import cli, relocate, restructure

        for typed in ("rolecrawl", "./rolecrawl"):
            listing, helped = io.StringIO(), io.StringIO()
            with (
                self.subTest(typed),
                mock.patch.dict(os.environ, {"ROLECRAWL_PROGRAM": typed, "NO_COLOR": "1"}),
                mock.patch.object(relocate, "pending", return_value=False),
                mock.patch.object(restructure, "pending_now", return_value=False),
                mock.patch("sys.argv", ["rolecrawl"]),
            ):
                with contextlib.redirect_stdout(listing):
                    cli.main([])
                with contextlib.redirect_stdout(helped), self.assertRaises(SystemExit):
                    cli.main(["check", "--help"])
            self.assertIn(
                f'  check      check an application\'s CV and cover letter: {typed} check "Acme"', listing.getvalue()
            )
            self.assertIn(f'  {typed} check "Acme"', helped.getvalue())
            if typed == "rolecrawl":
                self.assertNotIn("./rolecrawl", listing.getvalue() + helped.getvalue())
