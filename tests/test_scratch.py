"""Tests for scratch.py: a folder a killed process left is removed, and no other."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import cli, files, saved_files, scratch

from .support import posix_only

HOLDER = """
import sys, time
from rolecrawl import scratch
with scratch.folder(scratch.PRINT) as made:
    (made / "page.html").write_text("made-up-value-77", encoding="utf-8")
    print(made, flush=True)
    time.sleep(60)
"""


class LeftBehind(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        here = mock.patch.object(tempfile, "tempdir", tmp.name)
        here.start()
        self.addCleanup(here.stop)

    def left(self, name: str, age: float = 0) -> Path:
        """A folder with a page in it and nobody using it, last changed `age` seconds ago."""
        made = self.tmp / name
        made.mkdir(mode=0o700)
        (made / "page.html").write_text("made-up-value-77", encoding="utf-8")
        (made / scratch.LOCK).touch()
        os.utime(made, (time.time() - age,) * 2)
        return made

    def test_a_folder_is_private_and_gone_when_its_work_ends(self) -> None:
        with scratch.folder(scratch.PRINT) as made:
            self.assertTrue(scratch.OURS.fullmatch(made.name), made.name)
            if os.name == "posix":
                self.assertEqual(made.stat().st_mode & 0o777, 0o700)
        self.assertFalse(made.exists())

    def test_one_in_use_by_another_process_stays_until_that_process_is_killed(self) -> None:
        env = dict(os.environ) | {"PYTHONPATH": str(files.ROOT / "src")}
        for name in ("TMPDIR", "TEMP", "TMP"):
            env[name] = str(self.tmp)
        with subprocess.Popen(
            [sys.executable, "-c", HOLDER], stdout=subprocess.PIPE, encoding="utf-8", errors="replace", env=env
        ) as other:
            try:
                assert other.stdout is not None
                made = Path(other.stdout.readline().strip())
                self.assertTrue((made / "page.html").is_file())
                self.assertEqual(scratch.sweep(), 0)
                self.assertTrue((made / "page.html").is_file())
            finally:
                other.kill()
        self.assertTrue((made / "page.html").is_file())  # nothing tidied up after the kill
        self.assertEqual(scratch.sweep(), 1)
        self.assertFalse(made.exists())

    def test_one_in_use_by_this_process_stays(self) -> None:
        with scratch.folder(scratch.CHECK) as made:
            self.assertEqual(scratch.sweep(), 0)
            self.assertTrue(made.is_dir())

    def test_the_next_command_removes_it(self) -> None:
        made = self.left("rolecrawl-print-abcd_123")
        ai = self.left("rolecrawl-ai-abcd_123")  # what an AI's program was started in
        # run() names the command in sys.argv and the environment, for the command it starts.
        with mock.patch("importlib.import_module"), mock.patch.dict(os.environ), mock.patch.object(sys, "argv", ["x"]):
            cli.run("init", "init", "main", [])
        self.assertFalse(made.exists() or ai.exists())

    def test_folders_with_any_other_name_stay(self) -> None:
        names = ("rolecrawl-chaos-work", "rolecrawl-print-mine", "rolecrawl-print-abcd1234-old", "print-abcd1234")
        kept = [self.left(n) for n in names]
        self.assertEqual(scratch.sweep(), 0)
        self.assertTrue(all((k / "page.html").is_file() for k in kept))

    def test_one_from_an_earlier_version_goes_once_no_print_can_still_be_using_it(self) -> None:
        old, new = self.left("rolecrawl-render-abcd1234", age=7200), self.left("rolecrawl-render-efgh5678", age=60)
        self.assertEqual(scratch.sweep(), 1)
        self.assertEqual((old.exists(), new.exists()), (False, True))

    def test_an_unlocked_one_dated_in_the_future_goes_too(self) -> None:
        self.left("rolecrawl-render-abcd1234", age=-86400)
        self.assertEqual(scratch.sweep(), 1)

    @posix_only("a link needs rights Windows does not give every user")
    def test_nothing_is_removed_through_a_link(self) -> None:
        yours = self.tmp / "yours"
        yours.mkdir()
        (yours / "cv.html").write_text("yours", encoding="utf-8")
        for name in ("rolecrawl-print-abcd1234", "rolecrawl-render-abcd1234"):
            (self.tmp / name).symlink_to(yours)
        left = self.left("rolecrawl-print-efgh5678")
        (left / "inside").symlink_to(yours)
        with mock.patch.object(scratch, "UNLOCKED_AGE", -1.0):
            self.assertEqual(scratch.sweep(), 1)
        self.assertFalse(left.exists())
        self.assertEqual((yours / "cv.html").read_text(encoding="utf-8"), "yours")

    @posix_only("Windows has no user ids")
    def test_another_user_s_folder_stays(self) -> None:
        made = self.left("rolecrawl-print-abcd1234")
        with mock.patch.object(os, "getuid", return_value=-1):
            self.assertEqual(scratch.sweep(), 0)
        self.assertTrue(made.is_dir())

    @posix_only("on Windows a file inside is locked, and made with the folder")
    def test_a_new_folder_taken_for_one_left_behind_is_made_again(self) -> None:
        real = saved_files._take_os_lock
        swept: list[bool] = []

        def take(fd: int) -> None:
            if not swept:  # another process sweeps between the folder being made and being locked
                swept.append(True)
                with mock.patch.object(saved_files, "_take_os_lock", real):
                    self.assertEqual(scratch.sweep(), 1)
            real(fd)

        with mock.patch.object(saved_files, "_take_os_lock", take), scratch.folder(scratch.PRINT) as made:
            self.assertTrue(made.is_dir())

    def test_a_disk_with_no_locks_still_gets_a_folder(self) -> None:
        with (
            mock.patch.object(saved_files, "_take_os_lock", side_effect=OSError(95, "not supported")),
            scratch.folder(scratch.PRINT) as made,
        ):
            self.assertTrue(made.is_dir())
            self.assertEqual(scratch.sweep(), 0)
        self.assertFalse(made.exists())
