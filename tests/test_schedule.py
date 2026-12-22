"""Tests for schedule.py: the daily timer and the board watcher."""

from __future__ import annotations

import contextlib
import io
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import common, schedule

from .support import CFG, SystemTools, posix_only, scheduling_on


class WithoutSystemd(unittest.TestCase):
    """On a machine without systemd, schedule says what to do with cron instead of crashing."""

    def run_schedule(self, *args: str) -> str:
        out = io.StringIO()
        gone = FileNotFoundError(2, "No such file or directory", "systemctl")
        with (
            mock.patch.object(sys, "platform", "linux"),  # Linux's behaviour, on every runner
            mock.patch.object(sys, "argv", ["schedule", *args]),
            mock.patch.object(schedule, "config", return_value=CFG),
            mock.patch("shutil.which", return_value=None),
            mock.patch("subprocess.run", side_effect=gone),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
            contextlib.suppress(SystemExit),  # scheduling stops with exit code 0 once it has printed the cron lines
        ):
            schedule.main()
        return " ".join(out.getvalue().split())  # as one line, however the terminal wraps it

    def test_turning_it_off_says_to_remove_the_cron_lines(self) -> None:
        self.assertIn("crontab -e", self.run_schedule("--off"))

    def test_scheduling_it_prints_lines_for_crontab_and_changes_nothing(self) -> None:
        out = self.run_schedule()
        self.assertIn("crontab -e", out)
        self.assertIn("rolecrawl run", out)  # the line itself, to paste

    def test_showing_it_says_it_is_not_scheduled(self) -> None:
        self.assertIn("Not scheduled", self.run_schedule("--show"))


class KeyFileInTheUnits(unittest.TestCase):
    """The units load the same key file every command reads, wherever it is (decision 0012, section 4)."""

    @posix_only("systemd units are written with POSIX paths")
    def test_the_units_load_the_key_file_from_your_own_folder(self) -> None:
        moved = Path.home() / "elsewhere" / "rolecrawl"
        with mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(moved)}):
            for name in ("rolecrawl.service", "rolecrawl-watch.service"):
                shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
                self.assertIn(f"EnvironmentFile=-{schedule.DEFAULT_ENV}\n", shipped)
                out = schedule.render_unit(shipped, common.ROOT, "python3")
                self.assertIn("EnvironmentFile=-%h/elsewhere/rolecrawl/env\n", out)
                self.assertNotIn(schedule.DEFAULT_ENV, out)

    @posix_only("systemd units are written with POSIX paths")
    def test_a_unit_written_with_the_old_fixed_key_file_is_not_taken_for_an_edit(self) -> None:
        name = "rolecrawl.service"
        shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
        before = schedule.render_unit(shipped, common.ROOT, sys.executable, env=Path.home() / ".config/rolecrawl/env")
        self.assertIn(f"EnvironmentFile=-{schedule.DEFAULT_ENV}", before)
        with mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(Path.home() / "elsewhere")}):
            self.assertIn(before, schedule.generated(name))


class Streams(unittest.TestCase):
    def test_show_reports_on_stdout_and_install_messages_go_to_stderr(self) -> None:
        from rolecrawl import schedule

        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(sys, "platform", "linux"),  # Linux's behaviour, on every runner
            mock.patch.object(schedule, "config", return_value=CFG),
            mock.patch("shutil.which", return_value=None),  # no systemd: not scheduled
            mock.patch("sys.argv", ["schedule", "--show"]),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            schedule.main()
        self.assertIn("Not scheduled", out.getvalue())
        self.assertEqual(err.getvalue(), "")

    def test_without_systemd_only_the_cron_lines_are_on_stdout(self) -> None:
        from rolecrawl import schedule

        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(sys, "platform", "linux"),  # Linux's behaviour, on every runner
            mock.patch.object(schedule, "config", return_value=CFG),
            mock.patch("shutil.which", return_value=None),
            mock.patch("sys.argv", ["schedule"]),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit),
        ):
            schedule.main()
        self.assertTrue(out.getvalue().strip())
        self.assertTrue(all("rolecrawl" in line for line in out.getvalue().splitlines()), out.getvalue())
        self.assertIn("crontab -e", err.getvalue())


class EveryLineIsKept(unittest.TestCase):
    """What starts rolecrawl unattended keeps both streams, since messages are on stderr (decision 0003)."""

    def test_the_run_s_unit_appends_stdout_and_stderr_to_the_same_log(self) -> None:
        shipped = (schedule.UNITS / "rolecrawl.service").read_text(encoding="utf-8")
        out = next(line for line in shipped.splitlines() if line.startswith("StandardOutput="))
        err = next(line for line in shipped.splitlines() if line.startswith("StandardError="))
        self.assertTrue(out.startswith("StandardOutput=append:") and out.endswith("/pipeline.log"), out)
        self.assertEqual(err.removeprefix("StandardError="), out.removeprefix("StandardOutput="))

    def test_the_watcher_s_unit_leaves_both_streams_to_the_journal(self) -> None:
        shipped = (schedule.UNITS / "rolecrawl-watch.service").read_text(encoding="utf-8")
        self.assertNotIn("StandardOutput=", shipped)  # the default: both streams go to the journal
        self.assertNotIn("StandardError=", shipped)

    @posix_only("cron lines are written with POSIX paths")
    def test_the_cron_line_sends_both_streams_to_pipeline_log(self) -> None:
        for line in schedule.cron_line(CFG, "python3"):
            if " run " in f"{line} ":
                self.assertTrue(line.endswith(f">> {common.LOGS / 'pipeline.log'} 2>&1"), line)

    def test_the_container_redirects_neither_stream(self) -> None:
        for name in ("Dockerfile", "deploy/compose.yaml"):
            text = (common.ROOT / name).read_text(encoding="utf-8")
            with self.subTest(name=name):  # docker logs shows stdout and stderr as long as neither is redirected
                self.assertNotIn("2>", text)
                self.assertNotIn("/dev/null", text)


class KeyFileComment(unittest.TestCase):
    """The units' comment on the key file says what is true now (decision 0012, section 4)."""

    def test_the_units_no_longer_say_the_key_file_is_only_for_the_api_backend(self) -> None:
        for name in ("rolecrawl.service", "rolecrawl-watch.service"):
            shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
            with self.subTest(name):
                self.assertNotIn("Only for", shipped)
                self.assertIn("every command reads", shipped)
                self.assertIn(schedule.KEY_KEPT_FROM_CLAUDE_CODE, shipped)

    def test_a_unit_installed_with_the_comment_that_said_claude_code_bills_the_key_is_still_rolecrawls_own(
        self,
    ) -> None:
        for name in ("rolecrawl.service", "rolecrawl-watch.service"):
            shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
            before = shipped.replace(schedule.KEY_KEPT_FROM_CLAUDE_CODE, schedule.KEY_BILLED_BY_CLAUDE_CODE)
            with self.subTest(name):
                self.assertNotEqual(before, shipped)
                self.assertIn(schedule.render_unit(before, common.ROOT, sys.executable), schedule.generated(name))

    def test_a_unit_installed_with_the_old_comment_is_still_rolecrawls_own(self) -> None:
        for name, old in (
            ("rolecrawl.service", schedule.SERVICE_KEY_FOR_API_ONLY),
            ("rolecrawl-watch.service", schedule.WATCH_KEY_FOR_API_ONLY),
        ):
            installed = schedule.render_unit(old, common.ROOT, sys.executable)
            with self.subTest(name):
                self.assertIn('Only for claude_backend "api"', installed)
                self.assertIn(installed, schedule.generated(name))

    def test_installing_over_a_unit_with_the_old_comment_keeps_no_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with scheduling_on("linux", SystemTools(), root, systemctl=True), contextlib.redirect_stderr(io.StringIO()):
                units = root / "units"
                units.mkdir()
                for name, old in (
                    ("rolecrawl.service", schedule.SERVICE_KEY_FOR_API_ONLY),
                    ("rolecrawl-watch.service", schedule.WATCH_KEY_FOR_API_ONLY),
                ):
                    (units / name).write_text(
                        schedule.render_unit(old, common.ROOT, "/usr/bin/python3"), encoding="utf-8"
                    )
                schedule.install(CFG, "/usr/bin/python3")
                self.assertEqual([p.name for p in units.glob("*.bak")], [])
                self.assertNotIn("Only for", (units / "rolecrawl.service").read_text(encoding="utf-8"))


class LaunchAgent(unittest.TestCase):
    """On macOS, schedule writes one LaunchAgent that keeps watch --runs going (decision 0012, section 3)."""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.tools = SystemTools({"launchctl print": 113})  # not loaded, unless a test says it is
        self.out, self.err = io.StringIO(), io.StringIO()

    def schedule(self, *args: str, home: Path | None = None) -> None:
        with (
            scheduling_on("darwin", self.tools, self.root, home),
            mock.patch.object(schedule, "config", return_value=CFG),
            mock.patch.object(sys, "argv", ["schedule", *args]),
            contextlib.redirect_stdout(self.out),
            contextlib.redirect_stderr(self.err),
        ):
            schedule.main()

    def agent(self) -> dict[str, Any]:
        return dict(plistlib.loads((self.root / "LaunchAgents" / "rolecrawl.watch.plist").read_bytes()))

    def test_the_agent_starts_watch_with_runs_at_login_and_starts_it_again_at_most_every_30_seconds(self) -> None:
        self.schedule()
        home = self.root / "home"
        log = str(self.root / "logs" / "watch.log")
        self.assertEqual(
            self.agent(),
            {
                "Label": "rolecrawl.watch",
                "ProgramArguments": [sys.executable, "-m", "rolecrawl", "watch", "--runs"],
                "EnvironmentVariables": {
                    "PYTHONPATH": str(common.ROOT / "src"),
                    "PATH": f"/opt/homebrew/bin:/usr/local/bin:{home / '.local' / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin",
                },
                "WorkingDirectory": str(home),
                "RunAtLoad": True,
                "KeepAlive": True,
                "ThrottleInterval": 30,
                "AbandonProcessGroup": True,  # a run the watcher started outlives a reload of the watcher
                "StandardOutPath": log,
                "StandardErrorPath": log,
            },
        )
        self.assertTrue((self.root / "logs").is_dir())  # launchd opens watch.log, but makes no folder for it
        if sys.platform != "win32":  # a mode means nothing on Windows
            mode = stat.S_IMODE((self.root / "LaunchAgents" / "rolecrawl.watch.plist").stat().st_mode)
            self.assertEqual(mode, 0o644)

    def test_paths_with_spaces_quotes_ampersands_angle_brackets_and_accents_reach_launchd_unchanged(self) -> None:
        odd = "Zoë & \"Ann\" <work> 'it'"
        home, python = Path("/Users") / odd, f"/Applications/{odd}/bin/python3"
        with mock.patch.object(schedule, "python_for", return_value=python):
            self.schedule(home=home)
        written = (self.root / "LaunchAgents" / "rolecrawl.watch.plist").read_text(encoding="utf-8")
        self.assertIn('Zoë &amp; "Ann" &lt;work&gt;', written)  # escaped as XML, never pasted in
        agent = self.agent()
        self.assertEqual(agent["ProgramArguments"], [python, "-m", "rolecrawl", "watch", "--runs"])
        self.assertEqual(agent["WorkingDirectory"], str(home))
        self.assertEqual(agent["EnvironmentVariables"]["PATH"].split(":")[2], str(home / ".local" / "bin"))

    def test_installing_unloads_the_agent_loaded_before_then_loads_the_new_one(self) -> None:
        self.tools.codes = {"launchctl print": [0, 113]}  # loaded, and gone at the second look
        self.schedule()
        plist = str(self.root / "LaunchAgents" / "rolecrawl.watch.plist")
        self.assertEqual(
            self.tools.ran("launchctl"),
            [
                ["launchctl", "bootout", "gui/501/rolecrawl.watch"],
                ["launchctl", "print", "gui/501/rolecrawl.watch"],
                ["launchctl", "print", "gui/501/rolecrawl.watch"],
                ["launchctl", "bootstrap", "gui/501", plist],
            ],
        )

    def test_a_first_install_loads_the_agent_without_waiting(self) -> None:
        self.tools.codes = {"launchctl bootout": 3}  # nothing loaded to unload
        self.schedule()
        self.assertEqual(self.tools.ran("launchctl", "print"), [])
        self.assertEqual(len(self.tools.ran("launchctl", "bootstrap")), 1)
        self.assertIn("The board is being watched", self.err.getvalue())

    def test_a_refused_load_stops_with_what_to_do(self) -> None:
        self.tools.codes = {"launchctl bootout": 3, "launchctl bootstrap": 5}
        with self.assertRaises(SystemExit) as stop:
            self.schedule()
        self.assertIn("Login Items", str(stop.exception.code))
        self.assertIn("over SSH", str(stop.exception.code))
        self.assertIn("launchctl bootstrap", self.err.getvalue())  # launchctl's own words, as a warning

    def test_off_unloads_the_agent_and_deletes_only_its_plist(self) -> None:
        self.schedule()
        mine = self.root / "LaunchAgents" / "someone.else.plist"
        mine.write_text("<plist/>", encoding="utf-8")
        self.tools.calls.clear()
        self.schedule("--off")
        self.assertEqual(self.tools.calls, [["launchctl", "bootout", "gui/501/rolecrawl.watch"]])
        self.assertEqual([p.name for p in (self.root / "LaunchAgents").iterdir()], ["someone.else.plist"])
        self.assertIn("are off", self.err.getvalue())
        self.assertEqual(self.out.getvalue(), "")

    def test_is_on_reads_only_launchctls_exit_code_and_needs_the_plist(self) -> None:
        with scheduling_on("darwin", self.tools, self.root):
            self.assertFalse(schedule.is_on())
            self.assertEqual(self.tools.calls, [])  # no plist: launchctl is not asked
            agents = self.root / "LaunchAgents"
            agents.mkdir()
            (agents / "rolecrawl.watch.plist").write_text("<plist/>", encoding="utf-8")
            self.assertFalse(schedule.is_on())
            self.tools.codes = {}
            self.assertTrue(schedule.is_on())
        self.assertEqual(self.tools.ran("launchctl", "print")[-1], ["launchctl", "print", "gui/501/rolecrawl.watch"])

    def test_a_crontab_line_that_runs_rolecrawl_is_warned_about_and_left_alone(self) -> None:
        self.tools.crontab = "# 0 6 * * * rolecrawl old\n0 7 * * * cd && python3 -m rolecrawl run >> log 2>&1\n"
        self.schedule()
        self.assertIn("Your crontab runs rolecrawl too", self.err.getvalue())
        self.assertIn("crontab -e", self.err.getvalue())
        self.assertEqual(self.tools.ran("crontab"), [["crontab", "-l"]])  # read, never written

    def test_a_crontab_without_rolecrawl_or_no_crontab_gives_no_warning(self) -> None:
        for crontab, code in (("# 0 7 * * * rolecrawl run\n0 1 * * * backup\n", 0), ("", 1)):
            self.tools.crontab, self.tools.codes = crontab, {"launchctl print": 113, "crontab -l": code}
            with self.subTest(crontab=crontab):
                self.schedule()
                self.assertNotIn("crontab", self.err.getvalue())

    def test_install_messages_go_to_stderr_and_nothing_to_stdout(self) -> None:
        self.schedule()
        self.assertEqual(self.out.getvalue(), "")
        self.assertIn("Next run:", self.err.getvalue())

    def test_show_reports_on_stdout_when_it_runs_next_and_whether_the_watcher_answers(self) -> None:
        self.schedule()
        self.tools.codes = {}  # loaded
        for alive, said in ((None, "The watcher is not answering: see"), (0, "The board is being watched")):
            self.out, self.err = io.StringIO(), io.StringIO()
            if alive is not None:
                (self.root / "logs" / "watch.alive").write_text("now", encoding="utf-8")
            with self.subTest(said):
                self.schedule("--show")
                self.assertIn("Runs ", self.out.getvalue())
                self.assertIn("Next run: ", self.out.getvalue())
                self.assertIn(said, self.out.getvalue())
                self.assertEqual(self.err.getvalue(), "")

    def test_a_watcher_that_last_answered_over_two_minutes_ago_is_not_answering(self) -> None:
        alive = self.root / "logs" / "watch.alive"
        alive.parent.mkdir()
        alive.write_text("then", encoding="utf-8")
        with scheduling_on("darwin", self.tools, self.root):
            self.assertTrue(schedule.watcher_alive())
            os.utime(alive, (time.time() - 121, time.time() - 121))
            self.assertFalse(schedule.watcher_alive())

    def test_show_without_the_agent_says_it_is_not_scheduled_and_changes_nothing(self) -> None:
        self.schedule("--show")
        self.assertIn("Not scheduled", self.out.getvalue())
        self.assertFalse((self.root / "LaunchAgents").exists())
        self.assertEqual(self.tools.ran("launchctl", "bootstrap"), [])

    @unittest.skipUnless(sys.platform == "darwin", "macOS only (decision 0012): plutil is Apple's")
    def test_plutil_accepts_the_plist(self) -> None:
        with scheduling_on("darwin", self.tools, self.root):
            text = plistlib.dumps(schedule.launch_agent(CFG)).decode("utf-8")
        plist = self.root / "rolecrawl.watch.plist"
        plist.write_text(text, encoding="utf-8")
        lint = subprocess.run(
            ["plutil", "-lint", str(plist)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)


class NextSlot(unittest.TestCase):
    """schedule.next_slot: when the watcher starts the next run, which --show says on macOS."""

    def test_the_next_slot_is_the_first_run_time_after_now_on_a_run_day(self) -> None:
        cfg = {"run_days": ["Mon", "Thu"], "run_times": ["13:00", "07:00"]}
        monday = datetime(2026, 12, 21, 6, 59)
        for now, expected in (
            (monday, datetime(2026, 12, 21, 7, 0)),
            (monday.replace(hour=7), datetime(2026, 12, 21, 13, 0)),  # 07:00 is due now, so not next
            (monday.replace(hour=13, minute=1), datetime(2026, 12, 24, 7, 0)),
            (datetime(2026, 12, 24, 23, 0), datetime(2026, 12, 28, 7, 0)),
        ):
            with self.subTest(now=now):
                self.assertEqual(schedule.next_slot(cfg, now), expected)

    def test_with_no_run_times_there_is_no_next_slot(self) -> None:
        self.assertIsNone(schedule.next_slot({"run_days": "daily", "run_times": []}, datetime(2026, 12, 21)))

    def test_a_slot_is_said_in_words(self) -> None:
        self.assertEqual(schedule.in_words(datetime(2026, 12, 20, 7, 3)), "Sunday 20 December at 07:03")


TASK_NS = {"t": schedule.TASK_XMLNS}


class LogonTask(unittest.TestCase):
    """On Windows, schedule registers one task that keeps watch --runs going (decision 0012, section 3)."""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.python = self.root / "Python 3.13" / "python.exe"
        self.python.parent.mkdir()
        for name in ("python.exe", "pythonw.exe"):
            (self.python.parent / name).write_bytes(b"")
        self.tools = SystemTools({"schtasks /query": 1})  # not registered, unless a test says it is
        self.out, self.err = io.StringIO(), io.StringIO()
        self.registered: list[bytes] = []
        real = self.tools.__call__

        def keep_the_xml(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            if cmd[1:3] == ["/create", "/xml"]:
                self.registered.append(Path(cmd[3]).read_bytes())  # read before its temporary folder goes
            return real(cmd, **kwargs)

        self.fake_run = keep_the_xml

    def schedule(self, *args: str, env: dict[str, str] | None = None) -> None:
        with (
            scheduling_on("win32", mock.Mock(side_effect=self.fake_run), self.root),
            mock.patch.object(schedule, "config", return_value=CFG),
            mock.patch.object(schedule, "python_for", return_value=str(self.python)),
            mock.patch.dict(os.environ, env or {"USERDOMAIN": "DESK", "USERNAME": "zoe"}),
            mock.patch.object(sys, "argv", ["schedule", *args]),
            contextlib.redirect_stdout(self.out),
            contextlib.redirect_stderr(self.err),
        ):
            schedule.main()

    def task(self) -> ET.Element:
        raw = self.registered[-1]
        self.assertTrue(raw.startswith(("\ufeff").encode("utf-16")[:2]))  # UTF-16 with its byte order mark
        text = raw.decode("utf-16")
        self.assertTrue(text.startswith('<?xml version="1.0" encoding="UTF-16"?>'), text[:60])
        return ET.fromstring(text.split("?>", 1)[1])  # noqa: S314 - XML schedule.py wrote here, not from outside

    def find(self, task: ET.Element, path: str) -> str:
        found = task.find(path.replace("/", "/t:").join(["t:", ""]), TASK_NS)
        assert found is not None, path
        return found.text or ""

    def test_the_task_runs_watch_with_runs_under_pythonw_at_your_logon_for_ever(self) -> None:
        self.schedule()
        task = self.task()
        for path, value in (
            ("Triggers/LogonTrigger/UserId", "DESK\\zoe"),
            ("Principals/Principal/UserId", "DESK\\zoe"),
            ("Principals/Principal/LogonType", "InteractiveToken"),
            ("Principals/Principal/RunLevel", "LeastPrivilege"),
            ("Settings/ExecutionTimeLimit", "PT0S"),
            ("Settings/MultipleInstancesPolicy", "IgnoreNew"),
            ("Settings/DisallowStartIfOnBatteries", "false"),
            ("Settings/StopIfGoingOnBatteries", "false"),
            ("Settings/RestartOnFailure/Interval", "PT1M"),
            ("Settings/RestartOnFailure/Count", "255"),
            ("Actions/Exec/Command", f'"{self.python.parent / "pythonw.exe"}"'),  # quoted: the folder has a space
            ("Actions/Exec/Arguments", "-m rolecrawl watch --runs"),
            ("Actions/Exec/WorkingDirectory", str(common.ROOT / "src")),
        ):
            with self.subTest(path):
                self.assertEqual(self.find(task, path), value)
        self.assertIsNone(task.find("t:Principals/t:Principal/t:Password", TASK_NS))  # no password is stored
        self.assertIsNone(task.find("t:Triggers/t:TimeTrigger", TASK_NS))  # the watcher starts the runs
        self.assertTrue((self.root / "logs").is_dir())

    def test_names_with_quotes_ampersands_angle_brackets_and_accents_are_escaped_not_pasted_in(self) -> None:
        odd = 'Zoë & <Ann> "O\'Neil"'
        self.schedule(env={"USERDOMAIN": "Café & Co", "USERNAME": odd})
        raw = self.registered[-1].decode("utf-16")
        self.assertIn("Café &amp; Co\\Zoë &amp; &lt;Ann&gt;", raw)
        task = self.task()
        self.assertEqual(self.find(task, "Principals/Principal/UserId"), f"Café & Co\\{odd}")
        self.assertEqual(len(task.findall("t:Principals/t:Principal", TASK_NS)), 1)  # nothing added by a name

    def test_installing_ends_the_watcher_started_before_registers_the_task_and_starts_it(self) -> None:
        self.schedule()
        calls = [c for c in self.tools.calls if c[0] == "schtasks"]
        self.assertEqual([c[1] for c in calls], ["/create", "/end", "/run"])
        self.assertEqual(calls[0][2], "/xml")
        self.assertEqual(calls[0][4:], ["/tn", "rolecrawl\\watch", "/f"])
        self.assertFalse(Path(calls[0][3]).exists())  # the XML was in a temporary folder, now removed
        self.assertEqual(calls[1], ["schtasks", "/end", "/tn", "rolecrawl\\watch"])
        self.assertEqual(calls[2], ["schtasks", "/run", "/tn", "rolecrawl\\watch"])
        self.assertEqual(self.out.getvalue(), "")  # messages, all on stderr
        self.assertIn("The board is being watched", self.err.getvalue())
        self.assertIn("Next run:", self.err.getvalue())

    def test_a_refused_registration_stops_and_starts_nothing(self) -> None:
        self.tools.codes = {"schtasks /create": 1}
        with self.assertRaises(SystemExit) as stop:
            self.schedule()
        self.assertIn("did not register", str(stop.exception.code))
        self.assertEqual(self.tools.ran("schtasks", "/run"), [])
        self.assertEqual(self.tools.ran("schtasks", "/end"), [])  # the watcher running before carries on

    def test_without_pythonw_it_stops_before_registering_anything(self) -> None:
        (self.python.parent / "pythonw.exe").unlink()
        with self.assertRaises(SystemExit) as stop:
            self.schedule()
        self.assertIn("pythonw.exe is missing", str(stop.exception.code))
        self.assertEqual(self.tools.calls, [])

    def test_off_ends_the_watcher_and_deletes_only_the_task(self) -> None:
        self.schedule("--off")
        self.assertEqual(
            self.tools.calls,
            [["schtasks", "/end", "/tn", "rolecrawl\\watch"], ["schtasks", "/delete", "/tn", "rolecrawl\\watch", "/f"]],
        )
        self.assertIn("are off", self.err.getvalue())

    def test_off_stops_with_the_command_to_run_when_the_task_could_not_be_deleted(self) -> None:
        self.tools.codes = {"schtasks /delete": 1, "schtasks /query": 0}  # refused, and still there
        with self.assertRaises(SystemExit) as stop:
            self.schedule("--off")
        self.assertIn("schtasks /delete /tn rolecrawl\\watch /f", str(stop.exception.code))
        self.assertNotIn("are off", self.err.getvalue())

    def test_off_with_no_task_registered_says_it_is_off(self) -> None:
        self.tools.codes = {"schtasks /delete": 1, "schtasks /query": 1}  # nothing there to delete
        self.schedule("--off")
        self.assertIn("are off", self.err.getvalue())

    def test_is_on_reads_only_the_exit_code_of_schtasks_query(self) -> None:
        for code, on in ((0, True), (1, False)):
            self.tools.codes = {"schtasks /query": code}
            with self.subTest(code=code), scheduling_on("win32", self.tools, self.root):
                self.assertIs(schedule.is_on(), on)
        self.assertEqual(self.tools.calls[-1], ["schtasks", "/query", "/tn", "rolecrawl\\watch"])

    def test_show_reports_on_stdout_and_registers_nothing(self) -> None:
        self.schedule("--show")
        self.assertIn("Not scheduled", self.out.getvalue())
        self.tools.codes = {}
        self.out = io.StringIO()
        self.schedule("--show")
        self.assertIn("Next run: ", self.out.getvalue())
        self.assertIn("The watcher is not answering", self.out.getvalue())
        self.assertEqual(self.err.getvalue(), "")
        self.assertEqual([c[1] for c in self.tools.calls], ["/query", "/query"])

    def test_no_crontab_is_read_on_windows(self) -> None:
        self.schedule()
        self.assertEqual(self.tools.ran("crontab"), [])

    def test_a_virtual_environment_on_windows_keeps_python_in_scripts(self) -> None:
        with mock.patch.object(sys, "platform", "win32"), mock.patch.object(Path, "exists", return_value=True):
            self.assertEqual(
                Path(schedule.python_for({"claude_backend": "api"})), common.ROOT / ".venv" / "Scripts" / "python.exe"
            )
        with mock.patch.object(sys, "platform", "linux"), mock.patch.object(Path, "exists", return_value=True):
            self.assertEqual(
                Path(schedule.python_for({"claude_backend": "api"})), common.ROOT / ".venv" / "bin" / "python"
            )
