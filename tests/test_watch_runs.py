"""Tests for watch.py: the daily run that it starts."""

from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import notify, saved_files, watch, work_marks

from .support import RoleBoard, own_state_folder


class RunsThatNeverEnded(RoleBoard):
    """A daily run cut off with its watcher, one that never ends, and a clock that was wrong."""

    def setUp(self) -> None:
        super().setUp()
        now = datetime(2026, 12, 21, 12, 0)  # held for the whole test: a new day in the middle of one starts a run
        self.enterContext(mock.patch.object(watch, "datetime", wraps=datetime)).now.return_value = now
        self.slot = f"{now:%Y-%m-%d} 00:00"
        own_state_folder(self)
        self.enterContext(mock.patch.object(watch, "LOGS", Path(self.tmp.name)))
        self.cfg |= {"run_times": ["00:00"], "vault": self.tmp.name, "tracker_dir": self.roles.parent}
        self.popen = self.enterContext(mock.patch("subprocess.Popen"))
        self.popen.return_value.poll.return_value = None

    def test_a_run_cut_off_with_the_watcher_is_started_again_once_that_day(self) -> None:
        work_marks._work_file("run").parent.mkdir()
        for started in (1, 2, 2, 2):  # each watcher is stopped during its run, which leaves its mark
            w = self.watcher()
            work_marks._work_file("run").write_bytes(b"1")
            w.daily_run()
            w.daily_run()
            self.assertEqual(self.popen.call_count, started)

    def test_a_run_is_written_down_before_it_starts(self) -> None:
        kept: list[dict[str, Any]] = []

        def starts(*_: Any, **__: Any) -> Any:
            kept.append(watch.watch_state())
            return mock.DEFAULT

        self.popen.side_effect = starts
        self.watcher().daily_run()
        self.assertEqual([(k.get("last_run"), k.get("run_started")) for k in kept], [(self.slot, self.slot)])

    def test_a_run_that_outlived_its_watcher_is_waited_for_and_not_started_again(self) -> None:
        self.watcher().daily_run()
        w = self.watcher()
        work = work_marks.start_work("run")
        assert work is not None
        w.daily_run()
        work_marks.end_work(work)
        w.daily_run()
        self.popen.assert_called_once()

    def test_a_run_that_outlived_its_watcher_and_ended_while_none_ran_is_not_started_again(self) -> None:
        self.watcher().daily_run()
        work = work_marks.start_work("run")
        assert work is not None
        work_marks.end_work(work)
        self.watcher().daily_run()
        self.popen.assert_called_once()

    def test_a_run_that_outlived_its_watcher_and_hangs_is_told_of_once(self) -> None:
        work = work_marks.start_work("run")
        assert work is not None
        self.addCleanup(work_marks.end_work, work)
        began = time.time() - watch.RUN_LIMIT - 1
        os.utime(work_marks._work_file("run"), (began, began))
        with mock.patch.object(notify, "send") as send, mock.patch.object(notify, "heartbeat"):
            for w in (self.watcher(), self.watcher()):
                w.daily_run()
                w.daily_run()
        send.assert_called_once()
        self.popen.assert_not_called()
        self.assertIn("end process", (self.roles.parent / "Status.md").read_text(encoding="utf-8"))

    def test_a_slot_in_the_hour_that_comes_twice_runs_once(self) -> None:
        self.cfg["run_times"] = ["00:30", "01:30"]
        w = self.watcher()
        with mock.patch.object(watch, "load_state", return_value={"last_run": "2026-10-25 01:30"}):
            for minute in (0, 29, 30, 59):  # the clocks went back at 02:00, to 01:00
                self.assertIsNone(w.due(datetime(2026, 10, 25, 1, minute)))

    def test_a_run_that_ended_is_not_started_again(self) -> None:
        for code in (0, 1):
            with self.subTest(code):
                saved_files.save_state("watch.json", {})
                self.popen.reset_mock()
                self.popen.return_value.poll.return_value = code
                w = self.watcher()
                w.daily_run()
                self.assertTrue(w.run_ended())
                self.watcher().daily_run()
                self.popen.assert_called_once()

    def test_a_run_cut_off_on_an_earlier_day_is_not_started_again(self) -> None:
        saved_files.save_state("watch.json", {"last_run": self.slot, "run_started": "2026-01-02 00:00"})
        self.watcher().daily_run()
        self.popen.assert_not_called()

    def test_a_last_run_saved_while_the_clock_was_ahead_holds_up_no_run(self) -> None:
        saved_files.save_state("watch.json", {"last_run": "2099-01-01 00:00"})
        w = self.watcher()
        w.daily_run()
        self.popen.assert_called_once()
        self.assertEqual(watch.watch_state()["last_run"], self.slot)

    def at(self, hour: int, minute: int = 0) -> None:
        watch.datetime.now.return_value = datetime(2026, 12, 21, hour, minute)  # type: ignore[attr-defined]

    def test_new_times_start_no_run_for_one_that_has_passed(self) -> None:
        w = self.watcher()
        w.daily_run()
        self.popen.return_value.poll.return_value = 0
        w.daily_run()  # it has ended
        w.cfg = self.cfg = self.cfg | {"run_times": ["11:00", "18:00"]}
        for each in (w, self.watcher()):  # one started again keeps to it too
            each.daily_run()
            self.popen.assert_called_once()
        self.at(18)
        self.watcher().daily_run()
        self.assertEqual(self.popen.call_count, 2)

    def test_new_times_met_first_by_a_watcher_that_is_started_again_start_no_run_either(self) -> None:
        self.watcher().daily_run()
        self.popen.return_value.poll.return_value = 0
        saved_files.save_state("watch.json", watch.watch_state() | {"run_started": ""})
        self.cfg["run_times"] = ["11:00"]
        self.watcher().daily_run()
        self.popen.assert_called_once()

    def test_a_run_that_was_due_by_the_old_times_is_still_made_once_after_a_change(self) -> None:
        w = self.watcher()
        saved_files.save_state(
            "watch.json", {"plan": {"run_days": "daily", "run_times": ["00:00"], "since": "2026-12-01 09:00"}}
        )
        w.plan = watch.saved_plan()
        w.cfg = self.cfg | {"run_times": ["18:00"]}
        w.daily_run()
        self.popen.assert_called_once()
        self.popen.return_value.poll.return_value = 0
        w.daily_run()
        w.daily_run()
        self.popen.assert_called_once()

    def test_times_that_watch_json_cannot_have_are_taken_for_none(self) -> None:
        for plan in (
            "daily",
            {"run_days": "daily", "run_times": ["10:00"]},
            {"run_days": "daily", "since": "2026-12-01 09:00"},
            {"run_days": 3, "run_times": 4, "since": "2026-12-01 09:00"},
            {"run_days": [], "run_times": [""], "since": "2026-12-01 09:00"},
        ):
            with self.subTest(plan):
                saved_files.save_state("watch.json", {"plan": plan})
                self.assertEqual(self.watcher().plan, {})

    def test_a_mistake_in_the_settings_uses_up_no_run(self) -> None:
        w = self.watcher()
        w.settings.wrong = "salary_floor must be a number"
        w.daily_run()
        self.popen.assert_not_called()
        w.settings.wrong = ""
        w.settings.last, w.settings.since = [None, None], w.clock()  # changed a moment ago: it may be half saved
        w.daily_run()
        self.popen.assert_not_called()
        w.settings.taken()
        w.daily_run()
        self.popen.assert_called_once()

    def test_a_run_past_the_limit_is_stopped_and_said_every_way(self) -> None:
        w = self.watcher()
        w.clock = lambda: 1000.0
        w.daily_run()
        w.clock = lambda: 1000.0 + watch.RUN_LIMIT - 1
        self.assertFalse(w.run_ended())
        w.clock = lambda: 1000.0 + watch.RUN_LIMIT
        with (
            mock.patch.object(notify, "send") as send,
            mock.patch.object(notify, "heartbeat") as beat,
            self.assertLogs("watch", "ERROR"),
        ):
            self.assertTrue(w.run_ended())
        self.popen.return_value.kill.assert_called_once()
        self.assertIn("the run stopped", send.call_args.args[1])
        self.assertFalse(beat.call_args.kwargs["ok"])
        self.assertIn("150 minutes", (self.roles.parent / "Status.md").read_text(encoding="utf-8"))
        self.assertEqual(watch.watch_state()["run_started"], "")

    def test_the_limit_is_the_one_the_systemd_timer_has(self) -> None:
        unit = (Path(watch.__file__).parent / "systemd" / "rolecrawl.service").read_text(encoding="utf-8")
        self.assertIn(f"TimeoutStartSec={watch.RUN_LIMIT // 60}min", unit)
