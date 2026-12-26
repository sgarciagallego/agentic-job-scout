"""Tests for schedule.py: the daily timer and the board watcher."""

from __future__ import annotations

import contextlib
import io
import itertools
import os
import plistlib
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.parse import urlsplit
from urllib.request import url2pathname

from rolecrawl import files, notify, saved_files, schedule, systems

from .support import (
    CFG,
    GITHUB_HOSTED,
    SystemTools,
    github_windows_runner_only,
    not_a_github_windows_runner,
    posix_only,
    scheduling_on,
    watcher_at_work,
)


def gone_quiet(logs: Path, runs: str) -> None:
    """Leave the heartbeat of a watcher that last read the board over two minutes ago."""
    logs.mkdir(exist_ok=True)
    alive = logs / "watch.alive"
    alive.write_text(f"then\nruns={runs}\n", encoding="utf-8")
    os.utime(alive, (time.time() - 121,) * 2)


class WithoutSystemd(unittest.TestCase):
    """On a machine without systemd, schedule says what to do with cron instead of crashing."""

    def run_schedule(self, *args: str) -> str:
        out = io.StringIO()
        gone = FileNotFoundError(2, "No such file or directory", "systemctl")
        with (
            mock.patch.object(sys, "platform", "linux"),  # Linux's behaviour, on every runner
            mock.patch.object(sys, "argv", ["schedule", *args]),
            mock.patch.object(schedule, "config", return_value=CFG),
            mock.patch.object(schedule, "temporary_copy", return_value=None),  # even when the clone is in /tmp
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

    def show(self, crontab: str, watching: bool = False, runs: bool | None = False) -> str:
        with (
            mock.patch.object(schedule, "watcher_alive", return_value=watching),
            mock.patch.object(schedule, "watcher_runs", return_value=runs),
        ):
            return self.really_show(crontab, Path(self.enterContext(tempfile.TemporaryDirectory())))

    def really_show(self, crontab: str, root: Path) -> str:
        """What --show says, with the watcher as its lock and root/logs/watch.alive have it."""
        out = io.StringIO()
        with (
            scheduling_on("linux", SystemTools(crontab=crontab), root),
            mock.patch.object(schedule, "config", return_value=CFG),
            mock.patch.object(sys, "argv", ["schedule", "--show"]),
            contextlib.redirect_stdout(out),
        ):
            schedule.main()
        return " ".join(out.getvalue().split())

    def test_showing_it_when_cron_starts_the_runs_gives_your_own_lines(self) -> None:
        line = "0 6 * * 1 cd && python3 -m rolecrawl run >> log 2>&1"
        said = self.show(f"# rolecrawl\n0 1 * * * backup\n{line}\n")
        self.assertNotIn("Not scheduled", said)
        self.assertIn(line, said)
        self.assertNotIn("backup", said)
        self.assertIn("Nothing is watching the board", said)
        self.assertIn("The board is being watched", self.show(line, watching=True))

    def test_only_a_line_that_starts_the_runs_counts(self) -> None:
        for line in (
            "0 6 * * * /home/me/.local/bin/rolecrawl -q run",
            "0 6 * * * '/home/me/my code/rolecrawl' run>>log",
            "@reboot rolecrawl watch --runs",
        ):
            with self.subTest(line):
                self.assertIn(line, self.show(line))
        for line in (
            "0 1 * * * tar czf b.tgz ~/rolecrawl",
            "0 1 * * * rsync ~/rolecrawl run-copy",
            "@reboot rolecrawl watch",
        ):
            with self.subTest(line):
                self.assertIn("Not scheduled", self.show(line))

    def test_with_no_schedule_a_watcher_you_started_yourself_is_told_as_it_is(self) -> None:
        for runs, said, never in (
            (True, "Runs ", "Not scheduled"),
            (False, "Not scheduled", "Runs "),
            (None, "Whether scheduled runs are on is not known", "Not scheduled"),
        ):
            with self.subTest(runs=runs):
                shown = self.show("", watching=True, runs=runs)
                self.assertIn(said, shown)
                self.assertNotIn(never, shown)
                self.assertIn("The board is being watched", shown)

    def test_a_watcher_at_work_that_has_gone_quiet_is_never_said_to_be_missing(self) -> None:
        cron = "@daily rolecrawl run"
        for crontab, runs, said, never in (
            (cron, "no", cron, "Not scheduled"),
            ("", "no", "Not scheduled", "Runs "),
            ("", "yes", "", "Not scheduled"),  # it starts them itself
        ):
            for at_work in (True, False):
                root = Path(self.enterContext(tempfile.TemporaryDirectory()))
                gone_quiet(root / "logs", runs)
                with (
                    self.subTest(crontab=crontab, runs=runs, at_work=at_work),
                    watcher_at_work() if at_work else contextlib.nullcontext(),
                ):
                    out = self.really_show(crontab, root)
                    self.assertEqual("The watcher is not answering: see" in out, at_work)
                    self.assertNotIn("The board is being watched", out)
                    if at_work:
                        self.assertIn(said, out)
                        self.assertNotIn(never, out)
                        self.assertNotIn("Nothing is watching the board", out)

    def test_a_commented_line_schedules_nothing(self) -> None:
        self.assertIn("Not scheduled", self.show("# 0 6 * * 1 rolecrawl run\n"))


class InTheImage(unittest.TestCase):
    """In rolecrawl's own container, watch --runs starts the runs, so schedule installs nothing."""

    def test_the_image_is_told_by_the_folder_its_dockerfile_sets(self) -> None:
        self.assertIn("XDG_STATE_HOME=/data/state", (files.ROOT / "Dockerfile").read_text(encoding="utf-8"))
        with mock.patch.object(Path, "exists", return_value=True):
            for state, there in (("/data/state", True), ("/home/me/.local/state", False)):
                with self.subTest(state), mock.patch.dict(os.environ, {"XDG_STATE_HOME": state}):
                    self.assertEqual(systems.in_image(), there)  # a toolbox is a container too, and not ours

    def test_the_watcher_says_whether_it_starts_the_runs(self) -> None:
        from rolecrawl import watch

        logs = Path(self.enterContext(tempfile.TemporaryDirectory()))

        class Stop(Exception):  # noqa: N818 - ends the watcher's loop, and is no error
            pass

        for runs in (True, False):
            with (
                self.subTest(runs=runs),
                mock.patch.object(watch, "LOGS", logs),
                mock.patch.object(schedule, "LOGS", logs),
                mock.patch.object(watch, "Watcher") as watcher,
                mock.patch("rolecrawl.watch.time.sleep", side_effect=Stop),
                watcher_at_work(),
            ):
                watcher.return_value.look.return_value = True
                with self.assertRaises(Stop):
                    watch.watch(CFG, runs, once=False)
                self.assertEqual((schedule.watcher_alive(), schedule.watcher_runs()), (True, runs))

    def test_nothing_is_installed_in_the_container(self) -> None:
        out, err = self.schedule([], "2026-12-23T10:00:00\nruns=yes\n")
        self.assertEqual(out, "")
        self.assertIn("docker compose up -d", err)

    def test_show_says_whether_the_watcher_starts_the_runs(self) -> None:
        when = schedule.describe(CFG)
        day = when.split(";")[0]
        for alive, said in (
            ("2026-12-23T10:00:00\nruns=yes\n", f"Runs {when}. ✓ The board is being watched"),
            (
                "2026-12-23T10:00:00\nruns=no\n",
                (
                    "Scheduled runs are paused. ✓ The board is being watched cards you add or move are still acted on "
                    "To resume, delete the command: line under rolecrawl in compose.yaml. Then run: docker compose up -d "
                    f"Runs then start {day}. More: docs/deployment.md#pause-the-daily-runs"
                ),
            ),
            (
                "2026-12-23T10:00:00",
                (
                    "Whether scheduled runs are on is not known. ✓ The board is being watched The watcher has not "
                    "recorded it. To find out, restart it: docker compose restart rolecrawl"
                ),
            ),
            (
                "",  # empty: nothing is claimed of the version
                (
                    "Whether scheduled runs are on is not known. ✓ The board is being watched The watcher has not "
                    "recorded it. To find out, restart it: docker compose restart rolecrawl"
                ),
            ),
            (None, f"Not running. {schedule.IN_IMAGE}"),
        ):
            with self.subTest(alive=alive):
                self.assertEqual(self.schedule(["--show"], alive), (said, ""))

    def test_show_says_that_a_watcher_at_work_which_has_gone_quiet_is_not_answering(self) -> None:
        for at_work, said in ((True, "The watcher is not answering: see"), (False, "Not running.")):
            with self.subTest(at_work=at_work):
                out, _ = self.schedule(["--show"], "2026-12-23T10:00:00\nruns=yes\n", quiet=True, at_work=at_work)
                self.assertIn(said, out)
                self.assertEqual("Not running" in out, not at_work)

    def schedule(
        self, args: list[str], alive: str | None, quiet: bool = False, at_work: bool = True
    ) -> tuple[str, str]:
        """What it writes to stdout and to stderr, with `alive` in watch.alive, or no such file and no watcher.

        With `quiet`, that was written over two minutes ago. A watcher is `at_work` while it holds its lock.
        """
        logs = Path(self.enterContext(tempfile.TemporaryDirectory()))
        if alive is not None:
            (logs / "watch.alive").write_text(alive, encoding="utf-8")
        if quiet:
            gone_quiet(logs, "yes")
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(systems, "in_image", return_value=True),
            mock.patch.object(schedule, "LOGS", logs),
            mock.patch.object(schedule, "config", return_value=CFG),
            mock.patch.object(schedule, "tool", side_effect=AssertionError("ran a system program")),
            mock.patch.object(sys, "argv", ["schedule", *args]),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
            mock.patch("rolecrawl.ui.symbol", side_effect=lambda mark, *_: mark),
            watcher_at_work() if at_work and alive is not None else contextlib.nullcontext(),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            schedule.main()
        return " ".join(out.getvalue().split()), " ".join(err.getvalue().split())


class KeyFileInTheUnits(unittest.TestCase):
    """The units load the same key file every command reads, wherever it is (decision 0012)."""

    @posix_only("systemd units are written with POSIX paths")
    def test_the_units_load_the_key_file_from_your_own_folder(self) -> None:
        moved = Path.home() / "elsewhere" / "rolecrawl"
        with mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(moved)}):
            for name in ("rolecrawl.service", "rolecrawl-watch.service"):
                shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
                self.assertIn(f"EnvironmentFile=-{schedule.DEFAULT_ENV}\n", shipped)
                out = schedule.render_unit(shipped, saved_files.ROOT, "python3")
                self.assertIn("EnvironmentFile=-%h/elsewhere/rolecrawl/env\n", out)
                self.assertNotIn(schedule.DEFAULT_ENV, out)

    @posix_only("systemd units are written with POSIX paths")
    def test_a_unit_written_with_the_old_fixed_key_file_is_not_taken_for_an_edit(self) -> None:
        name = "rolecrawl.service"
        shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
        before = schedule.render_unit(
            shipped, saved_files.ROOT, sys.executable, env=Path.home() / ".config/rolecrawl/env"
        )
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
            mock.patch.object(schedule, "temporary_copy", return_value=None),  # even when the clone is in /tmp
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


class SystemProgram(unittest.TestCase):
    """systemctl, launchctl, schtasks and crontab are started by full path or not at all."""

    def test_a_missing_one_is_a_failure_and_its_bare_name_is_never_started(self) -> None:
        err = io.StringIO()
        with (
            mock.patch("shutil.which", return_value=None),
            mock.patch("subprocess.run") as run,
            contextlib.redirect_stderr(err),
        ):
            self.assertFalse(schedule.systemctl("daemon-reload"))
            self.assertEqual(schedule.next_run(), "")
        run.assert_not_called()
        self.assertIn("systemctl is missing", err.getvalue())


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
                self.assertTrue(line.endswith(f">> {saved_files.LOGS / 'pipeline.log'} 2>&1"), line)

    def test_the_container_redirects_neither_stream(self) -> None:
        for name in ("Dockerfile", "deploy/compose.yaml"):
            text = (saved_files.ROOT / name).read_text(encoding="utf-8")
            with self.subTest(name=name):  # docker logs shows stdout and stderr as long as neither is redirected
                self.assertNotIn("2>", text)
                self.assertNotIn("/dev/null", text)


class KeyFileComment(unittest.TestCase):
    """The units' comment on the key file says what is true now (decision 0012)."""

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
            shipped = schedule.PREVIOUS[name][-1]
            before = shipped.replace(schedule.KEY_KEPT_FROM_CLAUDE_CODE, schedule.KEY_BILLED_BY_CLAUDE_CODE)
            with self.subTest(name):
                self.assertNotEqual(before, shipped)
                self.assertIn(
                    schedule.render_as_before(before, saved_files.ROOT, sys.executable), schedule.generated(name)
                )

    def test_a_unit_installed_with_the_old_comment_is_still_rolecrawls_own(self) -> None:
        for name, old in (
            ("rolecrawl.service", schedule.SERVICE_KEY_FOR_API_ONLY),
            ("rolecrawl-watch.service", schedule.WATCH_KEY_FOR_API_ONLY),
        ):
            installed = schedule.render_as_before(old, saved_files.ROOT, sys.executable)
            with self.subTest(name):
                self.assertIn('Only for claude_backend "api"', installed)
                self.assertIn(installed, schedule.generated(name))

    def test_a_unit_that_says_the_search_comes_first_is_still_rolecrawls_own(self) -> None:
        before = (schedule.UNITS / "rolecrawl.service").read_text(encoding="utf-8")
        for now, was in schedule.SEARCH_FIRST.items():
            self.assertIn(now, before)
            before = before.replace(now, was)
        self.assertIn(
            schedule.render_unit(before, saved_files.ROOT, sys.executable), schedule.generated("rolecrawl.service")
        )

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
                        schedule.render_as_before(old, saved_files.ROOT, "/usr/bin/python3"), encoding="utf-8"
                    )
                schedule.install(CFG, "/usr/bin/python3")
                self.assertEqual([p.name for p in units.glob("*.bak")], [])
                self.assertNotIn("Only for", (units / "rolecrawl.service").read_text(encoding="utf-8"))


FAILED = "rolecrawl-failed.service"
FAILED_IN_5_12_0 = (
    "[Unit]\nDescription=Tell me when the job search pipeline fails\n\n[Service]\nType=oneshot\n"
    'ExecStart=/usr/bin/notify-send -u critical -a "rolecrawl" "rolecrawl: the run stopped" "The daily run stopped '
    'with an error. Status.md beside the tracker says why; the log is ~/.local/state/rolecrawl/logs/pipeline.log"\n'
)


def words(unit: str) -> list[str]:
    """The command in a unit as systemd starts it: %h is the home folder, %% is one %, $$ one $, and quotes are taken off.

    Any other % is a KeyError, because systemd would put something else in its place: %C is the cache folder.
    """
    line = next(line for line in unit.splitlines() if line.startswith("ExecStart="))
    return [word.replace("$$", "$") for word in split(line.removeprefix("ExecStart="))]


def split(value: str) -> list[str]:
    """A value of a unit as the words systemd reads in it."""
    means = {"h": str(Path.home()), "%": "%"}
    return [re.sub("%(.)", lambda m: means[m[1]], word) for word in shlex.split(value)]


class OneAlertForAStoppedRun(unittest.TestCase):
    """systemd speaks for a run that could not say itself why it stopped, and stays silent after one that did."""

    def test_the_runs_unit_clears_the_word_and_the_failed_one_looks_for_the_same_file(self) -> None:
        run, failed = ((schedule.UNITS / name).read_text(encoding="utf-8") for name in ("rolecrawl.service", FAILED))
        word = "%t/rolecrawl-told"  # in the folder for the session, which is emptied when you log out
        self.assertIn(f"Environment=ROLECRAWL_TOLD={word}\n", run)
        clears = run.index(f"ExecStartPre=-/usr/bin/rm -f {word}\n")  # the one before may have left it
        self.assertLess(clears, run.index("\nExecStart="))
        self.assertIn(f"ConditionPathExists=!{word}\n", failed.partition("[Service]")[0])

    def test_units_installed_before_a_run_left_word_are_renewed_without_a_backup(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with (
            scheduling_on("linux", SystemTools(), root, systemctl=True),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            units = root / "units"
            units.mkdir()
            for name, before in (
                ("rolecrawl.service", schedule.SERVICE_UNQUOTED),
                (FAILED, schedule.PREVIOUS[FAILED][-1]),
            ):
                installed = schedule.render_as_before(before, saved_files.ROOT, sys.executable)
                (units / name).write_text(installed, encoding="utf-8")
            schedule.install(CFG, sys.executable)
            self.assertEqual([p.name for p in units.glob("*.bak")], [])
            for name in ("rolecrawl.service", FAILED):
                self.assertIn("%t/rolecrawl-told", (units / name).read_text(encoding="utf-8"))


class MarkInTheFailedRunsAlert(unittest.TestCase):
    """The alert systemd sends when a run fails shows the mark, as every other alert does (decision 0047)."""

    shipped = (schedule.UNITS / FAILED).read_text(encoding="utf-8")

    def test_the_installed_unit_names_the_same_file_as_the_other_alerts(self) -> None:
        said = words(schedule.render_unit(self.shipped, saved_files.ROOT, sys.executable))
        self.assertEqual(said[said.index("-i") + 1], notify.ICON)

    @posix_only("systemd units are written with POSIX paths")
    def test_a_folder_with_a_space_an_accent_or_a_percent_sign_in_its_name_never_splits_the_command(self) -> None:
        for name in ("My Apps", "Año nuevo", "100%h", 'a "b" $HOME; c'):
            with self.subTest(name):
                code = Path("/opt") / name
                said = words(schedule.render_unit(self.shipped, saved_files.ROOT, sys.executable, code=code))
                self.assertEqual(len(said), len(words(schedule.render_unit(self.shipped, saved_files.ROOT, "python3"))))
                self.assertIn(str(code / "rolecrawl/__main__.py"), said)
                address = said[said.index("-i") + 1]
                self.assertEqual(url2pathname(urlsplit(address).path), str(code / "rolecrawl/images/icon.svg"))

    def test_scheduling_again_gives_the_unit_from_5_12_0_the_mark_and_keeps_an_edited_one(self) -> None:
        ours = schedule.render_as_before(FAILED_IN_5_12_0, saved_files.ROOT, sys.executable)
        for installed, backups in ((ours, 0), (ours.replace("critical", "normal"), 1)):
            root = Path(self.enterContext(tempfile.TemporaryDirectory()))
            with (
                self.subTest(backups=backups),
                scheduling_on("linux", SystemTools(), root, systemctl=True),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                units = root / "units"
                units.mkdir()
                (units / FAILED).write_text(installed, encoding="utf-8")
                schedule.install(CFG, sys.executable)
                self.assertIn(' -i "file://', (units / FAILED).read_text(encoding="utf-8"))
                kept = [p.read_text(encoding="utf-8") for p in units.glob("*.bak")]
                self.assertEqual(kept, [installed] * backups)

    @posix_only("systemd units are written with POSIX paths")
    def test_scheduling_after_a_move_renews_the_address_and_keeps_only_what_the_user_edited(self) -> None:
        ours = schedule.render_unit(self.shipped, saved_files.ROOT, sys.executable)
        moved, from_pipx = (
            schedule.render_unit(self.shipped, saved_files.ROOT, sys.executable, code=Path(code))
            for code in ("/opt/My Apps/src", "/opt/pipx/venvs/rolecrawl/lib/python3.12/site-packages")
        )
        address = words(moved)[words(moved).index("-i") + 1].replace("%", "%%")
        cases = {
            "from another folder": (moved, 0),
            "from an install with pipx": (from_pipx, 0),
            "from another folder, with a line edited": (moved.replace("critical", "normal"), 1),
            "with a picture of the user's own": (moved.replace(address, "file:///home/someone/images/icon.svg"), 1),
            "with a picture in the settings folder": (
                moved.replace(address, "file://%h/.config/rolecrawl/images/icon.svg"),
                1,
            ),
        }
        for case, (installed, backups) in cases.items():
            root = Path(self.enterContext(tempfile.TemporaryDirectory()))
            with (
                self.subTest(case),
                scheduling_on("linux", SystemTools(), root, systemctl=True),
                contextlib.redirect_stderr(io.StringIO()) as warned,
            ):
                self.assertNotEqual(installed, ours)
                units = root / "units"
                units.mkdir()
                (units / FAILED).write_text(installed, encoding="utf-8")
                schedule.install(CFG, sys.executable)
                now = schedule.render_unit(self.shipped, saved_files.ROOT, sys.executable)
                self.assertEqual((units / FAILED).read_text(encoding="utf-8"), now)
                kept = [p.read_text(encoding="utf-8") for p in units.glob("*.bak")]
                self.assertEqual(kept, [installed] * backups)
                self.assertEqual(warned.getvalue().count("Kept your edited copy"), backups)


ODD_FOLDERS = ("My Apps", "Año nuevo", "100% mine", "50%", 'a "b" c', "Sam's $HOME", "back\\slash", "rolecrawl-two")


class FoldersSystemdReads(unittest.TestCase):
    """Whatever a folder is called, a scheduled run and the watcher find rolecrawl in it."""

    @posix_only("systemd units are written with POSIX paths")
    def test_a_folder_with_a_space_or_a_percent_sign_reaches_python_whole(self) -> None:
        for name in ("rolecrawl.service", "rolecrawl-watch.service"):
            shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
            for top in (Path("/opt"), Path.home() / "Projects"):
                for folder in ODD_FOLDERS:
                    with self.subTest(name, folder=str(top / folder)):
                        code, python = top / folder / "src", str(top / folder / ".venv/bin/python")
                        env, logs = top / folder / "env", top / folder / "logs"
                        unit = schedule.render_unit(shipped, saved_files.ROOT, python, logs, code, env)
                        given = [line.partition("=") for line in unit.splitlines() if "=" in line and line[0] != "#"]
                        value = {k: v for k, _, v in given}
                        paths = [split(v) for k, _, v in given if k == "Environment" and "PYTHONPATH" in v]
                        self.assertEqual(paths, [[f"PYTHONPATH={code}"]])
                        # systemd starts no program whose own path holds one of these, so env starts it there.
                        by_env = ["/usr/bin/env"] if set(python) & set("'\"\\") else []
                        self.assertEqual(words(unit)[: len(by_env) + 3], [*by_env, python, "-m", "rolecrawl"])
                        # These two take the line as it is: a quote in it would be part of the name.
                        whole = {k: v.replace("%h", str(Path.home())).replace("%%", "%") for k, v in value.items()}
                        self.assertEqual(whole["EnvironmentFile"], f"-{env}")
                        if name == "rolecrawl.service":
                            self.assertEqual(whole["StandardOutput"], f"append:{logs / 'pipeline.log'}")

    @posix_only("systemd is on Linux only")
    @unittest.skipUnless(shutil.which("systemd-analyze"), "needs systemd-analyze")
    def test_systemd_itself_finds_nothing_wrong_with_the_units(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in ("My Apps", "100% mine", "Sam's Apps", 'a "b" c', "back\\slash"):
            home = root / folder
            (home / "bin").mkdir(parents=True)
            (python := home / "bin" / "python").symlink_to(sys.executable)
            for name in schedule.SERVICES:
                shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
                unit = schedule.render_unit(
                    shipped, saved_files.ROOT, str(python), home / "logs", home / "src", home / "env"
                )
                (home / name).write_text(unit, encoding="utf-8")
            for name in schedule.SERVICES:
                with self.subTest(folder, unit=name):
                    # It reads the file and starts nothing.
                    checked = subprocess.run(
                        ["systemd-analyze", "--user", "verify", "--recursive-errors=no", str(home / name)],
                        capture_output=True,
                        text=True,
                        check=False,
                        encoding="utf-8",
                        errors="replace",
                        env={**os.environ, "XDG_RUNTIME_DIR": str(root), "SYSTEMD_UNIT_PATH": f"{home}:"},
                    )
                    self.assertNotIn(name, checked.stderr)

    @posix_only("cron lines are written with POSIX paths")
    def test_a_percent_sign_in_a_folder_never_ends_the_cron_line(self) -> None:
        with mock.patch.object(files, "SHIPPED", Path("/opt/100% mine/src/rolecrawl")):
            (line, *_) = schedule.cron_line(CFG, "/opt/100% mine/python")
        self.assertNotRegex(line, r"(?<!\\)%")  # crontab(5): one with no \ before it ends the command
        command = line.split(None, 5)[5]
        # Most crons take the \ off before the shell sees the line, and BusyBox's leaves it there.
        for shell_sees in (command, command.replace("\\%", "%")):
            self.assertIn("PYTHONPATH=/opt/100% mine/src", shlex.split(shell_sees))
            self.assertIn("/opt/100% mine/python", shlex.split(shell_sees))

    @posix_only("systemd units are written with POSIX paths")
    def test_the_units_of_another_copy_are_no_edit_and_a_changed_command_is_one(self) -> None:
        def same(unit: str) -> str:
            return unit

        edits: dict[str, tuple[Callable[[str], str], int]] = {
            "as it was written": (same, 0),
            "with a line added": (lambda unit: f"{unit}\nCPUWeight=20\n", 1),
            "started by another program": (lambda unit: unit.replace("ExecStart=", "ExecStart=/usr/bin/time "), 1),
            "with an option": (lambda unit: unit.replace(" -m rolecrawl", " -X dev -m rolecrawl"), 1),
        }
        envs = (
            "/home/me/.cache/uv/archive-v0/qyF0vTK9gx",
            "/home/me/My cache/pipx/6553741a0c09784",
            "/home/me/Sam's Apps/pipx/venvs/rolecrawl",
        )
        for env, name, before, case in itertools.product(
            map(Path, envs), ("rolecrawl.service", "rolecrawl-watch.service"), (True, False), edits
        ):
            root = Path(self.enterContext(tempfile.TemporaryDirectory()))
            code, python = env / "lib/python3.15/site-packages", str(env / "bin/python3.15")
            change, backups = edits[case]
            with (
                self.subTest(env=env, unit=name, by_5_14=before, case=case),
                scheduling_on("linux", SystemTools(), root, systemctl=True),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                if before:
                    unit = schedule.render_as_before(schedule.PREVIOUS[name][-1], env, python, code=code)
                else:
                    shipped = (schedule.UNITS / name).read_text(encoding="utf-8")
                    unit = schedule.render_unit(shipped, env, python, code=code)
                (units := root / "units").mkdir()
                (units / name).write_text(change(unit), encoding="utf-8")
                schedule.install(CFG, sys.executable)
                self.assertEqual(len(list(units.glob("*.bak"))), backups)

    def test_scheduling_again_replaces_the_units_of_5_14_and_takes_none_for_an_edit(self) -> None:
        for folder in ("rolecrawl", "My Apps", "100% mine"):
            root = Path(self.enterContext(tempfile.TemporaryDirectory()))
            code = root / folder / "src" / "rolecrawl"
            with (
                self.subTest(folder),
                mock.patch.object(schedule, "ROOT", root / folder),
                mock.patch.object(files, "SHIPPED", code),
                scheduling_on("linux", SystemTools(), root, systemctl=True),
                contextlib.redirect_stderr(io.StringIO()) as said,
            ):
                units = root / "units"
                units.mkdir()
                for name in schedule.SERVICES:
                    old = schedule.render_as_before(
                        schedule.PREVIOUS[name][-1], root / folder, sys.executable, code=code.parent
                    )
                    (units / name).write_text(old, encoding="utf-8")
                schedule.install(CFG, sys.executable)
                self.assertEqual(list(units.glob("*.bak")), [])
                self.assertNotIn("Kept your edited copy", said.getvalue())
                self.assertIn('Environment="PYTHONPATH=', (units / "rolecrawl.service").read_text(encoding="utf-8"))


class NoticeOfAFailedRun(unittest.TestCase):
    """The alert says why a run failed only where it can know: a rolecrawl that is gone wrote nothing in Status.md."""

    @posix_only("systemd is on Linux only")
    def test_it_tells_a_run_that_stopped_from_a_rolecrawl_that_is_gone(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        code = root / "My Apps" / "src"
        (code / "rolecrawl").mkdir(parents=True)
        (main := code / "rolecrawl" / "__main__.py").touch()
        notify_send = root / "notify-send"
        notify_send.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n', encoding="utf-8")
        notify_send.chmod(0o755)
        shipped = (schedule.UNITS / FAILED).read_text(encoding="utf-8")
        command = words(schedule.render_unit(shipped, saved_files.ROOT, "python3", code=code))
        command = [word.replace("/usr/bin/notify-send", f"'{notify_send}'") for word in command]

        def told(status: str) -> str:
            env = {"PATH": os.defpath, **({"MONITOR_EXIT_STATUS": status} if status else {})}
            ran = subprocess.run(
                command, capture_output=True, text=True, check=True, encoding="utf-8", errors="replace", env=env
            )
            return ran.stdout

        for status in ("1", ""):  # systemd gives the status from version 251 only
            self.assertIn("rolecrawl: the run stopped\n", told(status))
            self.assertIn("It could not say why here. Status.md may, and the end of", told(status))
        self.assertIn((code / "rolecrawl/images/icon.svg").as_uri(), told("1"))
        gone = told("203")  # its Python is gone, as after an update of the system's
        self.assertEqual(told("127"), gone)  # and as env says it
        main.unlink()
        self.assertEqual(told(""), gone)  # rolecrawl itself is gone, as after uv tool uninstall
        self.assertIn("rolecrawl: the run could not start\n", gone)
        self.assertNotIn("Status.md", gone)
        self.assertIn("systemctl --user disable --now rolecrawl.timer rolecrawl-watch.service", gone)


class TemporaryCopy(unittest.TestCase):
    """A copy that uvx or pipx run started is gone one day, so nothing is scheduled from it."""

    def setUp(self) -> None:
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        # The home itself is in the computer's temporary folder, so this test has one of its own.
        self.enterContext(mock.patch.object(schedule, "SYSTEM_TEMP", (str(self.home / "tmp"),)))

    def found(self, env: str, holds: tuple[str, ...] = (), code: str = "") -> str | None:
        """The folder temporary_copy names for a Python in the environment `env`, with the files `holds` there."""
        for name in holds:
            (self.home / name).parent.mkdir(parents=True, exist_ok=True)
            (self.home / name).touch()
        shipped = self.home / (code or f"{env}/lib/python3.15/site-packages") / "rolecrawl"
        with mock.patch.object(sys, "prefix", str(self.home / env)), mock.patch.object(files, "SHIPPED", shipped):
            folder = schedule.temporary_copy()
        return folder.relative_to(self.home).as_posix() if folder else None

    def test_a_copy_that_uvx_or_pipx_run_started_is_temporary(self) -> None:
        env, tags = ".cache/uv/archive-v0/qyF0vTK9gx", (".cache/uv/CACHEDIR.TAG", ".cache/uv/archive-v0/CACHEDIR.TAG")
        self.assertEqual(self.found(env, tags), ".cache/uv")
        self.assertEqual(self.found("my cache/builds-v0/.tmpAb1", ("my cache/CACHEDIR.TAG",)), "my cache")
        self.assertEqual(
            self.found(".cache/pipx/6553741a0c09784", (".cache/pipx/6553741a0c09784/pipx_metadata.json",)),
            ".cache/pipx",
        )

    def test_an_installed_copy_and_a_clone_stay(self) -> None:
        uv, pipx = ".local/share/uv/tools/rolecrawl", ".local/share/pipx/venvs/rolecrawl"
        self.assertIsNone(self.found(uv, (f"{uv}/CACHEDIR.TAG",)))  # uv puts one in every environment it makes
        self.assertIsNone(self.found(pipx, (f"{pipx}/pipx_metadata.json",)))
        # With pipx's venvs folder a link to one on another disk.
        self.assertIsNone(self.found("disk/envs/rolecrawl", ("disk/envs/rolecrawl/pipx_metadata.json",)))
        # A folder the user's backups leave out, by a tag of their own.
        self.assertIsNone(self.found("Projects/rolecrawl/.venv", ("Projects/CACHEDIR.TAG",), "Projects/rolecrawl/src"))

    def test_a_clone_in_the_folder_for_temporary_files_is_temporary(self) -> None:
        self.assertEqual(self.found("usr", code="tmp/rolecrawl/src"), "tmp")
        # TMPDIR is a choice of the user's, and may name a folder that nothing empties.
        with mock.patch("tempfile.gettempdir", return_value=str(self.home)):
            self.assertIsNone(self.found("usr", code="Projects/rolecrawl/src"))

    def test_the_way_out_is_the_one_for_how_this_copy_was_started(self) -> None:
        env = self.home / "env"
        env.mkdir()
        with mock.patch.object(sys, "prefix", str(env)), mock.patch.object(schedule, "ROOT", self.home):
            self.assertEqual(schedule.make_it_last(), "Install it: uv tool install rolecrawl")
            (env / "pipx_metadata.json").touch()
            self.assertEqual(schedule.make_it_last(), "Install it: pipx install rolecrawl")
            (self.home / "rolecrawl").touch()  # a clone's launcher
            self.assertEqual(schedule.make_it_last(), "Move it to a folder that stays")

    def test_schedule_changes_nothing_and_says_what_to_do_first(self) -> None:
        for platform, systemctl in (("linux", True), ("linux", False), ("darwin", False), ("win32", False)):
            tools = SystemTools()
            with (
                self.subTest(platform, systemctl=systemctl),
                scheduling_on(platform, tools, self.home, systemctl=systemctl),
                mock.patch.object(schedule, "temporary_copy", return_value=Path("/home/me/.cache/uv")),
                mock.patch.object(schedule, "config", return_value=CFG),
                mock.patch.object(sys, "argv", ["schedule"]),
                self.assertRaises(SystemExit) as stop,
            ):
                schedule.main()
            self.assertIn("This copy of rolecrawl is temporary, so a schedule would stop working", str(stop.exception))
            self.assertEqual(tools.calls, [])
            self.assertFalse((self.home / "units").exists())


TIMER_ON = ("systemctl --user enable --now rolecrawl.timer", "systemctl --user restart rolecrawl.timer")
WATCHER_ON = (
    "systemctl --user enable rolecrawl-watch.service",
    "systemctl --user restart rolecrawl-watch.service",
)


class SystemdUnits(unittest.TestCase):
    """On Linux, schedule says the runs and the watcher are on only when systemd took every step."""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.tools = SystemTools()
        self.out, self.err = io.StringIO(), io.StringIO()

    def schedule(self, *args: str) -> None:
        with (
            scheduling_on("linux", self.tools, self.root, systemctl=True),
            mock.patch.object(schedule, "config", return_value=CFG),
            mock.patch.object(sys, "argv", ["schedule", *args]),
            contextlib.redirect_stdout(self.out),
            contextlib.redirect_stderr(self.err),
        ):
            schedule.main()

    def stopped(self, *args: str) -> str:
        with self.assertRaises(SystemExit) as stop:
            self.schedule(*args)
        return str(stop.exception.code)

    def test_scheduling_turns_the_timer_and_the_watcher_on(self) -> None:
        self.schedule()
        ran = [" ".join(call) for call in self.tools.calls]
        for step in (*TIMER_ON, *WATCHER_ON):
            self.assertIn(step, ran)
        self.assertIn("The board is being watched", self.err.getvalue())

    def test_any_step_systemd_refuses_stops_with_its_reason_and_no_line_saying_it_is_on(self) -> None:
        for step in ("systemctl --user daemon-reload", *TIMER_ON, *WATCHER_ON):
            self.tools, self.err = SystemTools({step: 1}), io.StringIO()
            with self.subTest(step):
                self.assertIn("schedule again", self.stopped())
                self.assertIn("it said no", self.err.getvalue())
                self.assertNotIn("is being watched", self.err.getvalue())
                self.assertNotIn("Runs ", self.err.getvalue())
                self.assertIn(WATCHER_ON[1], [" ".join(call) for call in self.tools.calls])  # the rest is still tried

    def test_show_says_when_the_timer_is_installed_but_starts_nothing(self) -> None:
        active = f"systemctl --user is-active {schedule.TIMER}"
        for state, said in (("inactive\n", "installed but not started"), ("", "systemd did not answer")):
            self.tools, self.out = SystemTools({active: 3}), io.StringIO()
            self.tools.active = state
            with self.subTest(state):
                self.schedule("--show")
                self.assertIn(said, " ".join(self.out.getvalue().split()))
                self.assertNotIn("Runs ", self.out.getvalue())

    def test_show_says_the_board_is_watched_by_a_watcher_you_started_yourself(self) -> None:
        self.tools.codes = {f"systemctl --user is-active {schedule.WATCHER}": 3}
        for alive, said in ((True, "The board is being watched"), (False, "Nothing is watching the board")):
            self.out = io.StringIO()
            with self.subTest(alive=alive), mock.patch.object(schedule, "watcher_alive", return_value=alive):
                self.schedule("--show")
                self.assertIn(said, self.out.getvalue())

    def test_show_does_not_say_not_scheduled_when_systemd_cannot_be_asked(self) -> None:
        self.tools.codes = {"systemctl --user": 1}  # no user bus, as under su
        (self.root / "units").mkdir(exist_ok=True)
        (self.root / "units" / schedule.TIMER).write_text("", encoding="utf-8")
        self.schedule("--show")
        self.assertIn("systemd did not answer", self.out.getvalue())
        self.assertNotIn("Not scheduled", self.out.getvalue())

    def test_show_warns_when_cron_runs_it_as_well_as_the_timer(self) -> None:
        self.tools.crontab = "0 7 * * * rolecrawl run\n"
        self.schedule("--show")
        self.assertIn("Runs ", self.out.getvalue())
        self.assertIn("each run would happen twice", self.out.getvalue())

    def test_every_way_to_type_a_line_that_starts_the_runs_is_seen(self) -> None:
        for command, starts in (
            ("rolecrawl watch --runs", True),
            ("rolecrawl watch --ru >> log 2>&1", True),
            ("rolecrawl watch -r", True),
            ("rolecrawl watch -qr", True),
            ("rolecrawl watch -q -r", True),
            ("rolecrawl -q watch -r1", True),
            ("sh -c 'rolecrawl watch -r'", True),
            ("python3 -m rolecrawl run -q", True),
            ("rolecrawl watch", False),
            ("rolecrawl watch -1q", False),
            ("rolecrawl watch --once", False),
            ("rolecrawl watch && rm -r old", False),
            ("tar -r rolecrawl", False),
        ):
            read = subprocess.CompletedProcess(["crontab"], 0, f"@reboot {command}\n", "")
            with self.subTest(command=command), mock.patch.object(schedule, "tool", return_value=read):
                self.assertEqual(schedule.cron_runs(), [f"@reboot {command}"] if starts else [])

    def test_a_long_reason_keeps_its_end_from_a_whole_word(self) -> None:
        r = subprocess.CompletedProcess(["x"], 1, "", "word " * 100 + "the end")
        self.assertTrue(schedule.reason(r).startswith("… word "))
        self.assertTrue(schedule.reason(r).endswith("the end"))

    def test_off_stops_with_the_reason_while_systemd_keeps_a_unit_on(self) -> None:
        for unit in ("rolecrawl.timer", "rolecrawl-watch.service"):
            for state in (
                "ActiveState=active\nUnitFileState=disabled\n",
                "ActiveState=inactive\nUnitFileState=enabled\n",
            ):
                self.tools, self.err = SystemTools({f"systemctl --user disable --now {unit}": 1}), io.StringIO()
                self.tools.states = {unit: state}
                with self.subTest(unit=unit, state=state):
                    self.assertIn(f"did not turn off {unit} (it said no)", self.stopped("--off"))
                    self.assertNotIn("are off", self.err.getvalue())

    def test_off_with_nothing_installed_says_it_is_off(self) -> None:
        self.tools.codes = {
            f"systemctl --user disable --now {unit}": 1 for unit in ("rolecrawl.timer", "rolecrawl-watch.service")
        }
        gone = "ActiveState=inactive\nUnitFileState=\n"
        self.tools.states = {"rolecrawl.timer": gone, "rolecrawl-watch.service": gone}
        self.schedule("--off")
        self.assertIn("are off", self.err.getvalue())

    def test_off_never_says_it_is_off_when_systemd_does_not_answer_and_the_units_are_there(self) -> None:
        self.schedule()
        self.err = io.StringIO()
        self.tools.codes = {"systemctl --user": 1}
        self.assertIn("rolecrawl.timer", self.stopped("--off"))
        self.assertNotIn("are off", self.err.getvalue())


class LaunchAgent(unittest.TestCase):
    """On macOS, schedule writes one LaunchAgent that keeps watch --runs going (decision 0012)."""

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
                    "PYTHONPATH": str(saved_files.ROOT / "src"),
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

    def test_off_stops_with_the_reason_while_launchd_keeps_the_watcher_running(self) -> None:
        self.schedule()
        self.err = io.StringIO()
        self.tools.codes = {"launchctl bootout": 5, "launchctl print": 0}  # refused, and still loaded
        with self.assertRaises(SystemExit) as stop:
            self.schedule("--off")
        self.assertIn("it said no", str(stop.exception.code))
        self.assertIn("launchctl bootout gui/501/rolecrawl.watch", str(stop.exception.code))
        self.assertNotIn("are off", self.err.getvalue())
        self.assertEqual(list((self.root / "LaunchAgents").iterdir()), [])  # so it never starts at the next login

    def test_off_with_no_agent_loaded_says_it_is_off(self) -> None:
        self.tools.codes = {"launchctl bootout": 3, "launchctl print": 113}
        self.schedule("--off")
        self.assertIn("are off", self.err.getvalue())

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
                (self.root / "logs" / "watch.alive").write_text("now\nruns=yes\nlooked=then\n", encoding="utf-8")
            with self.subTest(said), watcher_at_work():
                self.schedule("--show")
                self.assertIn("Runs ", self.out.getvalue())
                self.assertIn("Next run: ", self.out.getvalue())
                self.assertIn(said, self.out.getvalue())
                self.assertEqual(self.err.getvalue(), "")

    def test_show_says_the_runs_are_paused_when_a_watcher_without_runs_keeps_the_scheduled_one_out(self) -> None:
        self.schedule()
        self.tools.codes = {}
        for wrote, said in (("now\nruns=no\n", "Scheduled runs are paused"), ("now", "is not known")):
            self.out = io.StringIO()
            (self.root / "logs" / "watch.alive").write_text(wrote, encoding="utf-8")
            with self.subTest(said), watcher_at_work():
                self.schedule("--show")
                self.assertIn(said, self.out.getvalue())
                self.assertNotIn("Next run", self.out.getvalue())

    def test_a_watcher_that_has_just_stopped_is_never_shown_as_watching(self) -> None:
        alive = self.root / "logs" / "watch.alive"
        alive.parent.mkdir()
        for runs in ("yes", "no"):
            alive.write_text(f"now\nruns={runs}\n", encoding="utf-8")  # fresh for two minutes after it stops
            self.out = io.StringIO()
            with self.subTest(runs=runs):
                self.schedule("--show")  # no schedule, as after --off
                self.assertIn("Not scheduled", self.out.getvalue())
                self.assertNotIn("being watched", self.out.getvalue())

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
    """On Windows, schedule registers one task that keeps watch --runs going (decision 0012)."""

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
            ("Actions/Exec/WorkingDirectory", str(saved_files.ROOT / "src")),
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

    def test_a_task_that_would_not_start_stops_with_no_line_saying_the_board_is_watched(self) -> None:
        self.tools.codes = {"schtasks /run": 1}
        with self.assertRaises(SystemExit) as stop:
            self.schedule()
        self.assertIn("did not start it", str(stop.exception.code))
        self.assertIn("it said no", self.err.getvalue())
        self.assertNotIn("is being watched", self.err.getvalue())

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
        self.assertIn("it said no", str(stop.exception.code))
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

    def test_schedule_names_the_task_rolecrawl_watch_and_only_a_test_names_another(self) -> None:
        self.schedule()
        self.assertEqual(self.find(self.task(), "RegistrationInfo/URI"), "\\rolecrawl\\watch")
        other = ET.fromstring(schedule.task_xml(self.python, "DESK\\zoe", "x\\y").split("?>", 1)[1])  # noqa: S314
        self.assertEqual(self.find(other, "RegistrationInfo/URI"), "\\x\\y")

    def test_no_crontab_is_read_on_windows(self) -> None:
        self.schedule()
        self.assertEqual(self.tools.ran("crontab"), [])

    def test_a_virtual_environment_on_windows_keeps_python_in_scripts(self) -> None:
        with mock.patch.object(sys, "platform", "win32"), mock.patch.object(Path, "exists", return_value=True):
            self.assertEqual(
                Path(schedule.python_for({"claude_backend": "api"})),
                saved_files.ROOT / ".venv" / "Scripts" / "python.exe",
            )
        with mock.patch.object(sys, "platform", "linux"), mock.patch.object(Path, "exists", return_value=True):
            for cfg in ({"claude_backend": "api"}, {"ai_provider": "anthropic"}, {"draft_provider": "anthropic"}):
                self.assertEqual(Path(schedule.python_for(cfg)), saved_files.ROOT / ".venv" / "bin" / "python")
            self.assertEqual(schedule.python_for({"ai_provider": "claude-code"}), sys.executable)


RUNNER = {**GITHUB_HOSTED, "RUNNER_OS": "Windows"}  # what a Windows runner GitHub hosts sets


class RunnerGuard(unittest.TestCase):
    """The real task is registered only on a Windows runner GitHub hosts, where nothing outlives the job."""

    def test_a_github_hosted_windows_runner_passes(self) -> None:
        self.assertEqual(not_a_github_windows_runner(RUNNER, "win32"), "")

    def test_anything_less_than_every_sign_is_refused(self) -> None:
        cases: dict[str, tuple[dict[str, str], str]] = {
            "a person's Windows machine": ({}, "win32"),
            "a self-hosted runner": ({**RUNNER, "RUNNER_ENVIRONMENT": "self-hosted"}, "win32"),
            "another CI that sets CI": ({"CI": "true"}, "win32"),
            "CI turned off": ({**RUNNER, "CI": "false"}, "win32"),
            "GitHub Actions unset": ({k: v for k, v in RUNNER.items() if k != "GITHUB_ACTIONS"}, "win32"),
            "a Linux runner": ({**RUNNER, "RUNNER_OS": "Linux"}, "win32"),
            "True, not true": ({**RUNNER, "GITHUB_ACTIONS": "True"}, "win32"),
            "every sign, but not Windows": (RUNNER, "linux"),
        }
        for name in RUNNER:
            cases[f"{name} missing"] = ({k: v for k, v in RUNNER.items() if k != name}, "win32")
            cases[f"{name} wrong"] = ({**RUNNER, name: "something else"}, "win32")
        for case, (env, platform) in cases.items():
            with self.subTest(case):
                self.assertNotEqual(not_a_github_windows_runner(env, platform), "")

    def test_the_reason_names_what_is_missing(self) -> None:
        reason = not_a_github_windows_runner({**RUNNER, "RUNNER_ENVIRONMENT": "self-hosted"}, "win32")
        self.assertIn("RUNNER_ENVIRONMENT is 'self-hosted', not 'github-hosted'", reason)


def task_names(cmd: list[str]) -> list[str]:
    """The task names a schtasks command was given after /tn."""
    return [cmd[i + 1] for i, arg in enumerate(cmd[:-1]) if arg == "/tn"]


def decoded(raw: bytes) -> str:
    """What schtasks printed, in the UTF-16 it may write, or else in UTF-8 (the runner's paths are ASCII)."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" in raw[:200]:
        return raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-16-le", errors="replace")
    return raw.decode("utf-8", errors="replace")


@github_windows_runner_only("registers and deletes a real task with schtasks")
class TaskOnTheWindowsRunner(unittest.TestCase):
    """Windows accepts the task XML schedule writes, as its file, and deletes the task again (decision 0012).

    It is the product's XML, from task_xml and register_task, with one change: the task's own Settings/Enabled is
    false, as the task must never start here. A disabled task "can be performed only when this setting is True"
    (Task Scheduler schema), so neither its logon trigger nor anything else starts the watcher, and /run is never
    called. The name is its own, in the same rolecrawl folder, so it cannot meet a real rolecrawl\\watch.
    """

    def setUp(self) -> None:
        run = "-".join(os.environ.get(v, "0") for v in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"))
        self.name = f"rolecrawl\\watch-{run}-{os.getpid()}-ci-test"
        self.seen: list[subprocess.CompletedProcess[str]] = []
        real = schedule.tool

        def tool(name: str, *args: str, quiet: bool = False) -> subprocess.CompletedProcess[str]:
            # Only this test's task, never rolecrawl\watch nor a start: a mistake stops before schtasks runs.
            assert name == "schtasks" and task_names([name, *args]) == [self.name], args
            assert args[0] in ("/create", "/query", "/end", "/delete"), args
            r = real(name, *args, quiet=quiet)
            self.seen.append(r)
            return r

        patch = mock.patch.object(schedule, "tool", side_effect=tool)
        patch.start()
        self.addCleanup(patch.stop)
        # Cleanups run last added, first: this one runs before the patch stops, and needs it not, as it calls schtasks
        # itself. It deletes the task even when an assertion failed, and is added before any task is registered.
        self.addCleanup(self.delete_anyway)

    def delete_anyway(self) -> None:
        subprocess.run(["schtasks", "/delete", "/tn", self.name, "/f"], capture_output=True, check=False, timeout=60)

    def said(self) -> str:
        """Every schtasks command this test ran and what it printed, for the log when something fails."""
        return "\n".join(f"{r.args}: exit {r.returncode}\n{r.stdout}{r.stderr}" for r in self.seen)

    def query_xml(self) -> ET.Element:
        r = subprocess.run(
            ["schtasks", "/query", "/tn", self.name, "/xml"], capture_output=True, check=False, timeout=60
        )
        text = decoded(r.stdout).lstrip("\ufeff \r\n")
        self.assertEqual(r.returncode, 0, f"{text}{decoded(r.stderr)}")
        if text.startswith("<?xml"):
            text = text.split("?>", 1)[1]
        return ET.fromstring(text)  # noqa: S314 - what Task Scheduler says of the task this test registered

    def account_sid(self) -> str:
        """The runner account's SID: Task Scheduler may report a UserId as one."""
        r = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, check=False, timeout=60)
        sid = decoded(r.stdout).strip().rsplit(",", 1)[-1].strip('"')
        self.assertEqual(r.returncode, 0, decoded(r.stdout) + decoded(r.stderr))
        self.assertTrue(sid.startswith("S-1-"), sid)
        return sid

    def test_schtasks_accepts_the_task_xml_reports_its_settings_and_deletes_it(self) -> None:
        pythonw = Path(schedule.python_for(CFG)).with_name("pythonw.exe")
        self.assertTrue(pythonw.is_file(), pythonw)
        sent = schedule.task_xml(pythonw, schedule.task_user(), self.name)
        enabled = "<AllowStartOnDemand>true</AllowStartOnDemand><Enabled>true</Enabled>"
        self.assertEqual(sent.count(enabled), 1, sent)  # the task's own Enabled, not its trigger's
        off = sent.replace(enabled, "<AllowStartOnDemand>true</AllowStartOnDemand><Enabled>false</Enabled>")

        self.assertTrue(schedule.register_task(off, self.name), self.said())
        self.assertTrue(schedule.task_is_on(self.name), self.said())

        ours = ET.fromstring(off.split("?>", 1)[1])  # noqa: S314 - task_xml's own output
        theirs = self.query_xml()
        users = {schedule.task_user().casefold(), self.account_sid().casefold()}
        defaults = {"Settings/MultipleInstancesPolicy": "IgnoreNew", "Principals/Principal/RunLevel": "LeastPrivilege"}
        for path in (
            "RegistrationInfo/URI",
            "Actions/Exec/Command",
            "Actions/Exec/Arguments",
            "Actions/Exec/WorkingDirectory",
            "Settings/ExecutionTimeLimit",
            "Settings/Enabled",
            "Settings/MultipleInstancesPolicy",
            "Settings/DisallowStartIfOnBatteries",
            "Settings/StopIfGoingOnBatteries",
            "Settings/RestartOnFailure/Interval",
            "Settings/RestartOnFailure/Count",
            "Principals/Principal/LogonType",
            "Principals/Principal/RunLevel",
        ):
            found = theirs.find(path.replace("/", "/t:").join(["t:", ""]), TASK_NS)
            with self.subTest(path):
                expected = ours.find(path.replace("/", "/t:").join(["t:", ""]), TASK_NS)
                assert expected is not None, path
                reported = found.text if found is not None else defaults.get(path)  # a default may go unsaid
                self.assertEqual(reported, expected.text, ET.tostring(theirs, encoding="unicode"))
        self.assertEqual(expected_text(ours, "Settings/Enabled"), "false")
        self.assertIsNotNone(theirs.find("t:Triggers/t:LogonTrigger", TASK_NS))
        self.assertIsNone(theirs.find("t:Triggers/t:TimeTrigger", TASK_NS))
        for path in ("Triggers/LogonTrigger/UserId", "Principals/Principal/UserId"):
            with self.subTest(path):
                reported = expected_text(theirs, path)
                self.assertNotEqual(reported, "")
                self.assertIn(reported.casefold(), users)
        self.assertIsNone(theirs.find("t:Principals/t:Principal/t:Password", TASK_NS))

        self.assertEqual(schedule.task_off(self.name), "", self.said())
        self.assertFalse(schedule.task_is_on(self.name), self.said())


def expected_text(task: ET.Element, path: str) -> str:
    """The text at `path` in a task's XML, which must be there."""
    found = task.find(path.replace("/", "/t:").join(["t:", ""]), TASK_NS)
    assert found is not None, path
    return found.text or ""
