"""Tests for log_lines.py: each line once, in the right place, also on a full disk."""

from __future__ import annotations

import errno
import io
import logging
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import files, log_lines, saved_files

SRC = Path(__file__).resolve().parent.parent / "src"
FULL = OSError(errno.ENOSPC, "No space left on device")
# A rolecrawl process logging one line, as a run or the watcher would: argv[1] is its log file.
LOGS_ONE_LINE = """
import logging, sys
from pathlib import Path
from rolecrawl import log_lines
log_lines.setup_logging(Path(sys.argv[1]))
logging.getLogger("rolecrawl.test").info("one line")
"""


class LogFiles(unittest.TestCase):
    """run and watch keep their own log files, never writing a line twice."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.log = Path(tmp.name) / "logs" / "pipeline.log"
        self.env = os.environ | {"PYTHONPATH": str(SRC)}
        # Each test sets logging up from nothing, and puts back what was there.
        saved = logging.root.handlers[:]
        logging.root.handlers.clear()

        def restore() -> None:
            for handler in logging.root.handlers:
                handler.close()
            logging.root.handlers[:] = saved

        self.addCleanup(restore)

    def child(self, stderr: Any) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [sys.executable, "-c", LOGS_ONE_LINE, str(self.log)],
            env=self.env,
            stdout=subprocess.DEVNULL,
            stderr=stderr,
            timeout=60,
            check=True,
        )

    def test_under_systemd_stderr_already_is_the_log_so_each_line_is_written_once(self) -> None:
        # The shipped unit appends stderr to pipeline.log itself, as the cron line and the watcher's run do.
        unit = (files.SHIPPED / "systemd" / "rolecrawl.service").read_text(encoding="utf-8")
        self.assertIn("StandardError=append:%h/.local/state/rolecrawl/logs/pipeline.log", unit)
        self.log.parent.mkdir()
        for _ in range(2):  # the second run finds the file there, as every run after the first does
            with self.log.open("ab") as appended:  # what systemd's append: and a shell's 2>> give the process
                self.child(appended)
        lines = self.log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2, lines)
        self.assertTrue(all(line.endswith("INFO rolecrawl.test: one line") for line in lines), lines)

    def test_a_run_started_at_a_terminal_writes_its_log_file_too(self) -> None:
        shown = self.child(subprocess.PIPE).stderr.decode()
        self.assertIn("one line", shown)
        self.assertRegex(
            self.log.read_text(encoding="utf-8"), r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d INFO rolecrawl.test: one line\n$"
        )

    def test_with_no_stderr_at_all_the_log_file_is_still_written(self) -> None:
        with mock.patch.object(sys, "stderr", None):
            self.assertFalse(log_lines.same_file(sys.stderr, self.log))
        with Path(os.devnull).open("w", encoding="utf-8") as nowhere, mock.patch.object(sys, "stderr", nowhere):
            log_lines.setup_logging(self.log)
            logging.getLogger("rolecrawl.test").info("one line")
        self.assertIn("one line", self.log.read_text(encoding="utf-8"))

    def test_without_a_log_file_only_stderr_is_written(self) -> None:
        with mock.patch.object(sys, "stderr", io.StringIO()):
            log_lines.setup_logging()
        self.assertEqual([type(h) for h in logging.root.handlers], [logging.StreamHandler])

    def test_run_keeps_pipeline_log_and_the_watcher_watch_log(self) -> None:
        from rolecrawl import run, watch

        for module, name in ((run, "pipeline.log"), (watch, "watch.log")):
            with self.subTest(name), mock.patch.object(module, "setup_logging", side_effect=SystemExit) as logs:
                with mock.patch("sys.argv", [name]), self.assertRaises(SystemExit):
                    run.run(run.options()) if module is run else module.main()
                logs.assert_called_once_with(saved_files.LOGS / name)


class ALogOnAFullDisk(unittest.TestCase):
    def logged(self, error: OSError) -> str:
        """What reaches the screen when a line cannot be written to the log for this reason."""
        shown = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            to_file = log_lines.LogFile(Path(tmp) / "pipeline.log", encoding="utf-8")
            self.addCleanup(to_file.close)
            with mock.patch.object(to_file, "flush", side_effect=error), mock.patch.object(sys, "stderr", shown):
                to_file.handle(logging.LogRecord("x", logging.INFO, "x.py", 1, "a line", None, None))
            to_file.close()
        return shown.getvalue()

    def test_a_full_disk_shows_no_traceback_for_each_line(self) -> None:
        self.assertEqual(self.logged(FULL), "")

    def test_what_could_not_be_done_is_said_with_the_reason_in_a_line(self) -> None:
        for formatter in (log_lines.LOG_FORMAT, log_lines.TerminalFormatter()):
            for error, says in ((FULL, "The disk is full."), (ValueError("no"), "Traceback")):
                with self.subTest(type(formatter).__name__, error=error):
                    try:
                        raise error
                    except Exception:  # noqa: BLE001 - the two above
                        record = logging.LogRecord("x", logging.ERROR, "x.py", 1, "not told", None, sys.exc_info())
                    said = formatter.format(record)
                    self.assertIn("not told\n" + says, said)
                    self.assertEqual("Traceback" in said, says == "Traceback")

    def test_any_other_error_is_shown_as_python_shows_it(self) -> None:
        self.assertIn("Traceback", self.logged(OSError(errno.EIO, "broken")))


if __name__ == "__main__":
    unittest.main()
