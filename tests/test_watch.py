"""Tests for watch.py: the loop, what a card's column asks for, Status.md, the bin and `restore`."""

from __future__ import annotations

import contextlib
import errno
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import binned, cards, common, draft, files, names, notify, roles, schedule, settings, ui, watch

from .support import CFG, ROLE, Board, RoleBoard, held_files, own_state_folder, wait_for


class MovedCards(RoleBoard):
    def test_to_draft_becomes_drafting_and_each_card_is_drafted_once(self) -> None:
        a, b = self.role("Acme", "To draft"), self.role("Bolt", "To draft")
        with mock.patch.object(draft, "generate", return_value=draft.Outcome()) as generate:
            w = self.watcher()
            w.look()
            w.look()  # a second look while they're drafting starts nothing new
            w.pool.shutdown(wait=True)
        self.assertEqual(sorted(c.args[1].name for c in generate.call_args_list), ["Acme", "Bolt"])
        for index in (a, b):
            self.assertIn('status: "Drafting"', index.read_text(encoding="utf-8"))

    def test_a_card_dragged_on_a_device_where_status_is_a_list_is_acted_on(self) -> None:
        index = self.role("Acme", "\n  - To draft")
        self.role("Bolt", "\n  - Not applying")
        with mock.patch.object(draft, "generate", return_value=draft.Outcome()) as generate:
            w = self.watcher()
            w.look()
            w.pool.shutdown(wait=True)
        generate.assert_called_once()
        self.assertEqual(index.read_text(encoding="utf-8"), '---\ncompany: "Acme"\nstatus: "Drafting"\n---\n')
        self.assertTrue((self.roles.parent / "Archive" / "Bolt" / "Index.md").exists())

    def test_not_applying_moves_the_role_to_the_archive(self) -> None:
        self.role("Acme", '"Not applying"')
        self.role("Bolt", "Shortlisted")
        self.watcher().look()
        self.assertEqual(sorted(p.name for p in self.roles.iterdir()), ["Bolt"])
        self.assertTrue((self.roles.parent / "Archive" / "Acme" / "Index.md").exists())

    def test_a_role_another_program_holds_waits_in_not_applying_without_an_alert(self) -> None:
        index = self.role("Acme", '"Not applying"')
        w = self.watcher()
        with (
            held_files(None),
            mock.patch.object(notify, "send") as alert,
            self.assertLogs("watch", "WARNING") as logs,
        ):
            self.assertTrue(w.look())
            self.assertTrue(w.look())
        alert.assert_not_called()  # the note is fine: never "cannot read the properties"
        self.assertEqual(
            logs.output,
            ["WARNING:watch:cannot archive Acme yet: a file in it is open in another program; trying again"],
        )
        self.assertTrue(index.exists())  # still on the board, in Not applying
        w.look()  # let go: the next look archives it
        self.assertTrue((self.roles.parent / "Archive" / "Acme" / "Index.md").exists())
        self.assertNotIn("Acme", w.held)

    def test_a_real_permission_problem_on_linux_is_still_alerted_and_never_taken_for_a_held_file(self) -> None:
        self.role("Acme", '"Not applying"')
        w = self.watcher()
        with held_files(None, windows=False), mock.patch.object(notify, "send") as alert, self.assertLogs("watch"):
            self.assertFalse(w.look())
        alert.assert_called_once()
        self.assertEqual(w.held, {})

    def test_a_note_still_being_written_is_left_for_the_next_look(self) -> None:
        index = self.role("Acme", "To draft", settled=False)
        with mock.patch.object(draft, "generate") as generate:
            self.watcher().look()
        generate.assert_not_called()
        self.assertIn("status: To draft", index.read_text(encoding="utf-8"))

    def test_a_failed_draft_is_reported_without_quoting_your_letter(self) -> None:
        self.role("Acme", "To draft")
        quote = 'Cover letter: asks about location or logistics: "…could I work from Leeds?"'
        failed = draft.Outcome(bad=[quote, "Cover letter: 2 pages, expected at most 1"])
        with (
            mock.patch.object(draft, "generate", return_value=failed),
            mock.patch.object(notify, "send") as send,
            self.assertLogs("watch") as logs,
        ):
            w = self.watcher()
            w.look()
            w.pool.shutdown(wait=True)
            w.finished()
        send.assert_called_once()
        title, message = send.call_args.args[1:]
        self.assertEqual(title, "rolecrawl: a draft failed")
        self.assertEqual(message, "Acme: its Application note says what to fix.")
        self.assertNotIn("Leeds", "\n".join(logs.output))

    def test_a_failed_draft_alert_names_a_first_failure_built_only_from_fixed_text_and_numbers(self) -> None:
        from rolecrawl.common import plain

        self.role("Acme", "To draft")
        quote = 'Cover letter: asks about location or logistics: "…could I work from Leeds?"'
        few = "{what} has {} pages, and may have {}"
        failed = draft.Outcome(bad=[plain("CV", "{} pages, expected at most {}", 3, 2, short=few), quote])
        with (
            mock.patch.object(draft, "generate", return_value=failed),
            mock.patch.object(notify, "send") as send,
            self.assertLogs("watch") as logs,
        ):
            w = self.watcher()
            w.look()
            w.pool.shutdown(wait=True)
            w.finished()
        message = send.call_args.args[2]
        self.assertEqual(message, "Acme: the CV has 3 pages, and may have 2. Its Application note says what to fix.")
        self.assertNotIn("Leeds", message + "\n".join(logs.output))
        self.assertIn("CV: 3 pages, expected at most 2", "\n".join(logs.output))

    def test_when_claude_cannot_be_reached_drafting_pauses_with_one_alert_not_one_a_card(self) -> None:
        for name in ("Acme", "Bolt", "Core"):
            self.role(name, "To draft")
        waiting = draft.Outcome(paused="Claude is signed out.")
        with (
            mock.patch.object(draft, "generate", return_value=waiting) as generate,
            mock.patch.object(notify, "send") as send,
        ):
            w = self.watcher()
            w.look()
            w.pool.shutdown(wait=True)
            w.finished()
            started = generate.call_count
            w.look()  # still paused: nothing new starts
        self.assertEqual(generate.call_count, started)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], "rolecrawl: drafting is waiting")

    def test_one_unreadable_note_is_reported_once_and_the_other_cards_still_move(self) -> None:
        bad = self.role("Acme", "To draft")
        bad.write_bytes(b"---\nstatus: \xff\xfe\n---\n")
        long_ago = time.time() - 60
        os.utime(bad, (long_ago, long_ago))
        self.role("Bolt", '"Not applying"')
        with mock.patch.object(notify, "send") as send:
            w = self.watcher()
            self.assertFalse(w.look())  # not a clean look, so the health check will show it
            self.assertFalse(w.look())
        self.assertTrue((self.roles.parent / "Archive" / "Bolt").exists())
        send.assert_called_once()
        self.assertEqual(
            send.call_args.args[2], "rolecrawl cannot read Acme/Index.md. Check the lines between the --- at its top."
        )

    def test_a_role_archived_while_it_was_drafted_is_logged_without_an_alert(self) -> None:
        self.role("Acme", "To draft")
        moved = draft.Outcome(moved="Acme was moved or archived while it was drafted, so nothing was saved.")
        with (
            mock.patch.object(draft, "generate", return_value=moved),
            mock.patch.object(notify, "send") as send,
            self.assertLogs("watch") as logs,
        ):
            w = self.watcher()
            w.look()
            w.pool.shutdown(wait=True)
            w.finished()
        send.assert_not_called()
        self.assertIn("Acme was moved or archived", "\n".join(logs.output))

    def test_a_draft_that_dies_without_a_result_does_not_take_the_watcher_with_it(self) -> None:
        self.role("Acme", "To draft")
        with (
            mock.patch.object(draft, "generate", side_effect=SystemExit("stop")),
            mock.patch.object(notify, "send") as send,
        ):
            w = self.watcher()
            w.look()
            w.pool.shutdown(wait=True)
            w.finished()
        send.assert_called_once()

    def test_an_archived_role_can_be_restored_and_is_not_archived_again(self) -> None:
        from rolecrawl import roles

        self.role("Acme", '"Not applying"')
        w = self.watcher()
        w.look()
        back = roles.restore(self.cfg, "acme")
        self.assertEqual(back, self.roles / "Acme")
        self.assertIn('status: "Shortlisted"', (back / "Index.md").read_text(encoding="utf-8"))
        long_ago = time.time() - 60
        os.utime(back / "Index.md", (long_ago, long_ago))
        w.look()
        self.assertTrue((self.roles / "Acme").exists())

    def test_a_role_left_in_drafting_by_a_stopped_watcher_is_queued_again(self) -> None:
        index = self.role("Acme", "Drafting")
        self.watcher().recover()
        self.assertIn('status: "To draft"', index.read_text(encoding="utf-8"))

    def test_a_run_is_due_once_for_each_slot_and_caught_up_the_same_day(self) -> None:
        w = self.watcher()
        with mock.patch.object(watch, "load_state", return_value={}):
            self.assertIsNone(w.due(datetime(2026, 12, 21, 9, 59)))
            self.assertEqual(w.due(datetime(2026, 12, 21, 10, 0)), "2026-12-21 10:00")
            self.assertEqual(w.due(datetime(2026, 12, 21, 15, 30)), "2026-12-21 10:00")  # it was off at 10:00
        with mock.patch.object(watch, "load_state", return_value={"last_run": "2026-12-21 10:00"}):
            self.assertIsNone(w.due(datetime(2026, 12, 21, 15, 30)))
            self.assertEqual(w.due(datetime(2026, 12, 22, 10, 1)), "2026-12-22 10:00")
        with mock.patch.object(watch, "load_state", return_value={}):
            self.cfg["run_days"] = ["Tue"]
            self.assertIsNone(w.due(datetime(2026, 12, 21, 10, 0)))  # a Monday

    def test_the_run_schedule_show_names_next_is_the_one_the_watcher_starts(self) -> None:
        from datetime import timedelta

        from rolecrawl import schedule

        w = self.watcher()
        self.cfg["run_days"], self.cfg["run_times"] = ["Mon", "Wed"], ["07:00", "13:30"]
        now = datetime(2026, 12, 20, 22, 0)  # a Sunday
        with mock.patch.object(watch, "load_state", return_value={}):
            for _ in range(5):
                slot = schedule.next_slot(self.cfg, now)
                assert slot is not None
                with self.subTest(slot=slot):
                    self.assertNotEqual(w.due(slot - timedelta(minutes=1)), f"{slot:%Y-%m-%d %H:%M}")
                    self.assertEqual(w.due(slot), f"{slot:%Y-%m-%d %H:%M}")
                now = slot

    def test_the_daily_run_it_starts_sends_both_streams_to_pipeline_log(self) -> None:
        import subprocess

        w = self.watcher()
        with (
            tempfile.TemporaryDirectory() as logs,
            mock.patch.object(watch, "LOGS", Path(logs)),
            mock.patch.object(watch, "load_state", return_value={}),
            mock.patch.object(watch, "save_state"),
            mock.patch.object(w, "due", return_value="2026-12-21 10:00"),
            mock.patch("subprocess.Popen") as popen,
            mock.patch.dict(os.environ, {"ROLECRAWL_QUIET": "1"}),
        ):
            w.daily_run()
        # Messages are on stderr and a result on stdout (decision 0003): the log keeps both, in order.
        self.assertEqual(popen.call_args.kwargs["stderr"], subprocess.STDOUT)
        self.assertEqual(Path(popen.call_args.kwargs["stdout"].name), Path(logs) / "pipeline.log")
        self.assertFalse("ROLECRAWL_QUIET" in popen.call_args.kwargs["env"])  # -q never thins pipeline.log


class TheLoop(Board):
    """The watcher itself, look after look, while a disk is full or the vault cannot be read."""

    class Enough(BaseException):
        """Ends the loop once a test has seen enough of it."""

    def setUp(self) -> None:
        super().setUp()
        self.logs = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for module in (watch, schedule):
            self.enterContext(mock.patch.object(module, "LOGS", self.logs))

    def loop(self, *steps: Callable[[], object]) -> None:
        """Run the watcher for a minute, then take each step with another minute after it."""
        left, due = list(steps), self.now + 60

        def sleep(seconds: float) -> None:
            nonlocal due
            self.now += seconds
            if self.now >= due:
                if not left:
                    raise self.Enough
                left.pop(0)()
                due = self.now + 60

        with mock.patch("rolecrawl.watch.time.sleep", side_effect=sleep), self.assertRaises(self.Enough):
            watch.watch(self.cfg, runs=False, once=False)

    @contextlib.contextmanager
    def failing(self, where: Any, name: str, error: BaseException) -> Iterator[tuple[Callable[[], object], ...]]:
        """Give two steps: one from which this function raises `error`, and one from which it works again."""
        broken = threading.Event()
        real = getattr(where, name)

        def answer(*args: Any, **more: Any) -> Any:
            if broken.is_set():
                raise error
            return real(*args, **more)

        with mock.patch.object(where, name, side_effect=answer):
            yield broken.set, broken.clear

    @contextlib.contextmanager
    def away(self, code: int) -> Iterator[tuple[Callable[[], object], ...]]:
        """Give two steps: the vault stops answering with this error, and it is back.

        Only os.scandir says so. Path.glob, which lists the roles, hides the error and finds none.
        """
        vault, broken = Path(self.cfg["vault"]), threading.Event()
        lists = {name: getattr(roles, name) for name in ("index_notes", "stubs")}
        scandir = os.scandir

        def listed(path: Any = ".") -> Any:
            if broken.is_set() and isinstance(path, str | Path) and Path(path).is_relative_to(vault):
                raise OSError(code, os.strerror(code), str(path))
            return scandir(path)

        def hides(name: str) -> Callable[..., Any]:
            return lambda *args, **more: [] if broken.is_set() else lists[name](*args, **more)

        with (
            mock.patch.object(os, "scandir", side_effect=listed),
            mock.patch.object(roles, "index_notes", side_effect=hides("index_notes")),
            mock.patch.object(roles, "stubs", side_effect=hides("stubs")),
        ):
            yield broken.set, broken.clear

    def test_a_heartbeat_that_cannot_be_written_stops_nothing_and_is_written_again_once_it_can_be(self) -> None:
        index = self.role("Not applying", documents=False)
        later = self.role("Shortlisted", "Bolt, Engineer", documents=False)
        read: list[float] = []

        def look() -> None:
            read.append(self.now - watch.last_look())

        full = OSError(errno.ENOSPC, "No space left on device")
        with self.failing(files, "write_whole", full) as (fill, free), self.assertLogs("watch", "WARNING") as logs:
            self.loop(look, fill, lambda: self.drag(later, "Not applying"), lambda: None, look, free, look)
        before, during, after = read
        self.assertLess(before, 40)
        self.assertGreater(during, 170)
        self.assertLess(after, 40)
        self.assertFalse(index.exists())
        self.assertFalse(later.exists())  # archived while the disk was full
        self.assertEqual(len(logs.output), 1)
        self.assertIn("cannot write watch.alive, so the watcher seems not to answer", logs.output[0])

    def test_a_status_note_that_cannot_be_written_is_said_once_and_is_no_failed_look(self) -> None:
        beats: list[float] = []

        def quarter_of_an_hour(*last: Callable[[], object]) -> list[Callable[[], object]]:
            return [*([lambda: None] * 14), *last]

        full = OSError(errno.ENOSPC, "No space left on device")
        with (
            self.failing(watch, "write_watcher_status", full) as (fill, free),
            self.assertLogs("watch", "WARNING") as logs,
        ):
            self.loop(
                fill,
                *quarter_of_an_hour(),
                *quarter_of_an_hour(lambda: beats.append(self.now - watch.last_look()), free),
                *quarter_of_an_hour(fill),
                *quarter_of_an_hour(),
            )
        self.assertLess(beats[0], 40)
        self.assertEqual(len(logs.output), 2)  # once each time the disk filled up
        for line in logs.output:
            self.assertIn("cannot write Status.md; trying again within ten minutes: [Errno 28]", line)

    def test_it_is_said_again_when_a_disk_fills_up_again(self) -> None:
        full = OSError(errno.ENOSPC, "No space left on device")
        with self.failing(files, "write_whole", full) as (fill, free), self.assertLogs("watch", "WARNING") as logs:
            self.loop(fill, free, fill)
        self.assertEqual(len(logs.output), 2)

    def test_a_watcher_that_starts_while_the_vault_cannot_be_read_waits_for_it(self) -> None:
        index = self.role("Drafting", documents=False)  # left there by a watcher that stopped
        with (
            self.away(errno.ENOTCONN) as (goes, comes),
            mock.patch.object(draft, "generate", return_value=draft.Outcome()) as drafted,
            self.assertLogs("watch", "WARNING") as logs,
        ):
            goes()
            self.loop(comes)
        drafted.assert_called_once()
        self.assertEqual(self.status(index), "Drafting")
        self.assertEqual(logs.output, [
            (
                f"ERROR:watch:Your vault at {self.cfg['vault']} cannot be read ({os.strerror(errno.ENOTCONN)}), so no "
                "card is acted on until it is back. Check its drive or its sync tool."
            ),
            f"WARNING:watch:{ROLE} was left in Drafting; queued again",
        ])  # fmt: skip

    def test_a_look_that_fails_is_logged_once_until_one_works_and_writes_no_heartbeat(self) -> None:
        self.role("Shortlisted", documents=False)
        read: list[float] = []
        with self.away(errno.EIO) as (goes, comes), self.assertLogs("watch", "ERROR") as logs:
            self.loop(goes, lambda: read.append(self.now - watch.last_look()), comes, goes)
        self.assertGreater(read[0], 50)
        self.assertEqual(len(logs.output), 2)

    KEEP_ON = f"Leave {files.program()} watch running for that"

    def one_look(self) -> list[str]:
        """What `watch --once` logs after its first line."""
        with self.assertLogs("watch", "INFO") as logs:
            watch.watch(self.cfg, runs=False, once=True)
        self.assertEqual(logs.output[0], f"INFO:watch:watching your board in {ui.short(self.cfg['tracker_dir'])}")
        return [line.removeprefix("INFO:watch:") for line in logs.output[1:]]

    def test_a_single_look_names_the_cards_it_left_and_what_acts_on_them(self) -> None:
        self.assertEqual(self.one_look(), [])
        self.role("Shortlisted", documents=False)
        for name, status in (("Bolt", "To add"), ("Crux", "Added")):
            note = f'---\nstatus: "{status}"\nadvert: "https://example.com/{name}"\n---\n'
            files.write_text(self.cfg["roles_dir"] / f"{name}.md", note)
        self.assertEqual(
            self.one_look(),
            [f"1 card in To add left alone, as one look never adds a card: Bolt. {self.KEEP_ON}"],
        )
        common.save_state("watch.json", {"spent": {"Crux.md": {"role": ROLE, "says": "x", "since": self.now}}})
        self.assertEqual(
            self.one_look()[0],
            f"1 card left alone, as what comes next waits for a minute and one look does not: Crux. {self.KEEP_ON}",
        )

    def test_a_single_look_says_that_a_card_you_just_changed_was_left_and_when_to_look_again(self) -> None:
        for n in range(1, 8):
            index = self.role("To draft", f"Acme, Engineer {n}", documents=False, deep=False)
            self.dated(index, 0 if n < 7 else -60)
        with mock.patch.object(draft, "generate", return_value=draft.Outcome()) as drafted:
            said = self.one_look()
        drafted.assert_called_once()
        names = "; ".join(f"Acme, Engineer {n}" for n in range(1, 6))
        self.assertIn(
            f"6 cards changed a moment ago, so left alone: {names}; and 1 more. Run this again in a few seconds", said
        )

    def test_a_single_look_says_which_cards_are_inside_the_minute_that_mends_a_slip(self) -> None:
        for was, to, says in (
            ("Shortlisted", "Not applying", "archives it once a minute has passed"),
            ("Ready to apply", "Shortlisted", ""),
            ("Ready to apply", "Applied", ""),
        ):
            with self.subTest(to):
                index = self.role(was, f"Acme, {to}")
                self.watcher = self.start()
                self.wait(6)
                self.drag(index, to)
                self.now += 10
                name = index.parent.name
                self.assertEqual(
                    self.one_look(),
                    [
                        (
                            f"1 card moved to Not applying in the last minute, so left alone: {name}. Run this again in a "
                            "minute"
                        )
                        if says
                        else "1 card left alone, as what comes next waits for a minute and one look does not: "
                        f"{name}. {self.KEEP_ON}"
                    ],
                )
                shutil.rmtree(index.parent)

    def test_a_single_look_that_fails_ends_as_a_failure(self) -> None:
        with (
            mock.patch.object(roles, "index_notes", side_effect=RuntimeError("a fault")),
            self.assertLogs("watch", "ERROR"),
            self.assertRaisesRegex(SystemExit, "The look at the board failed"),
        ):
            watch.watch(self.cfg, runs=False, once=True)

    def test_a_vault_that_cannot_be_written_to_is_said_once_and_no_card_is_blamed(self) -> None:
        index = self.role("To draft", documents=False)
        before, files_before = index.read_bytes(), sorted(Path(self.cfg["vault"]).rglob("*"))
        with (
            mock.patch.object(os, "access", return_value=False),
            mock.patch.object(notify, "send") as alert,
            self.assertLogs("watch", "WARNING") as logs,
        ):
            self.loop()
        self.assertEqual(len(logs.output), 1)
        self.assertIn("cannot be written to, so no card is acted on until it is back.", logs.output[0])
        self.assertIn("Check that its drive is not read-only", logs.output[0])
        self.assertNotIn("Traceback", logs.output[0])
        alert.assert_not_called()
        self.assertEqual((index.read_bytes(), sorted(Path(self.cfg["vault"]).rglob("*"))), (before, files_before))
        with (
            mock.patch.object(os, "access", return_value=False),
            self.assertRaisesRegex(SystemExit, "cannot be written to, so nothing was done"),
        ):
            watch.watch(self.cfg, runs=False, once=True)

    def test_a_single_look_with_the_vault_away_says_so_once_and_what_to_do(self) -> None:
        with self.away(errno.ENOTCONN) as (goes, _), self.assertNoLogs("watch", "WARNING"):
            goes()
            with self.assertRaisesRegex(SystemExit, "Your vault at .* cannot be read .*, then run this again"):
                watch.watch(self.cfg, runs=False, once=True)

    def test_the_vault_going_and_coming_back_are_each_said_in_one_line(self) -> None:
        self.role("Shortlisted", documents=False)
        vault = Path(self.cfg["vault"])
        out = vault.with_name(f"{vault.name}, out")
        self.addCleanup(shutil.rmtree, out, True)
        with self.assertLogs("watch", "INFO") as logs:
            vault.rename(out)
            self.loop(*([lambda: None] * 3), lambda: out.rename(vault))
        config_file = ui.short(common.config_path())
        self.assertEqual(logs.output[1:], [
            (
                f"ERROR:watch:Your vault is not at {vault}, so no card is acted on until it is back. If it is on a "
                f"drive or a synced folder, connect it. If you moved it, change `vault` in {config_file}."
            ),
            "INFO:watch:the vault is back, so the board is watched again",
        ])  # fmt: skip

    def test_a_run_that_waits_for_the_vault_is_told_once_after_ten_minutes(self) -> None:
        self.cfg |= {"run_times": ["00:00"], "run_days": "daily"}
        self.watcher.runs = True
        beat = self.stand_in(notify, "heartbeat")
        noon = datetime(2026, 12, 21, 12, 0)  # held, so that midnight never brings a second run
        self.enterContext(mock.patch.object(watch, "datetime", wraps=datetime)).now.return_value = noon
        with self.away(errno.ENOTCONN) as (goes, comes), mock.patch("subprocess.Popen") as started:
            started.return_value.poll.return_value = 0
            goes()
            for minutes, alerts in ((0, 0), (9, 0), (2, 1), (30, 1)):
                self.now += minutes * 60
                self.assertRaises(roles.VaultAwayError, self.watcher.look)
                self.assertEqual(self.alert.call_count, alerts)
            started.assert_not_called()
            comes()
            self.watcher.look()
            started.assert_called_once()  # the day's run is not lost: it starts once the vault is back
        title, said = self.alert.call_args.args[1:]
        self.assertEqual(title, "rolecrawl: the run stopped")
        self.assertIn("Your vault cannot be read", said)
        self.assertEqual(
            said,
            "It is waiting. Your vault cannot be read. Check its drive or its sync tool. Fix that today, and the run "
            "still starts.",
        )
        beat.assert_called_once()
        in_full = beat.call_args.kwargs["detail"]
        self.assertIn("so the run that is due has not started.", in_full)
        self.assertNotIn(str(self.cfg["vault"]), in_full)

    @unittest.skipIf(sys.platform == "win32" or os.geteuid() == 0, "needs a folder that this user cannot list")
    def test_a_roles_folder_that_really_cannot_be_listed_fails_the_look(self) -> None:
        self.role("Shortlisted", documents=False)
        self.cfg["roles_dir"].chmod(0)
        self.addCleanup(self.cfg["roles_dir"].chmod, 0o700)
        with self.assertRaisesRegex(roles.VaultAwayError, "cannot be read .Permission denied."):
            self.watcher.look()

    def test_a_vault_that_is_not_there_is_no_empty_board_and_nothing_is_made_in_its_place(self) -> None:
        index = self.role("Drafting", documents=False)
        vault = Path(self.cfg["vault"])
        out = vault.with_name(f"{vault.name}, out")
        self.addCleanup(shutil.rmtree, out, True)
        read: list[float] = []

        def look() -> None:
            read.append(self.now - watch.last_look())
            self.assertFalse(vault.exists())

        with (
            mock.patch.object(draft, "generate", return_value=draft.Outcome()) as drafted,
            self.assertLogs("watch", "ERROR") as logs,
        ):
            vault.rename(out)
            self.loop(*([lambda: None] * 11), look, lambda: out.rename(vault))
        self.assertGreater(read[0], 600)
        self.assertEqual(len(logs.output), 1)
        drafted.assert_called_once()  # what a stopped watcher left waited for it
        self.assertEqual(self.status(index), "Drafting")

    def test_a_board_with_no_role_or_no_roles_folder_yet_is_watched_all_the_same(self) -> None:
        folder = self.cfg["roles_dir"]
        beats: list[float] = []

        def beat() -> None:
            beats.append(self.now - watch.last_look())

        def first_role() -> None:
            beat()
            folder.rmdir()

        def left_in_drafting() -> None:
            beat()
            self.role("Drafting", documents=False)

        folder.mkdir(parents=True)
        with (
            mock.patch.object(draft, "generate", return_value=draft.Outcome()) as drafted,
            self.assertNoLogs("watch", "ERROR"),
        ):
            self.loop(first_role, left_in_drafting)
        self.assertLess(max(beats), 40)
        drafted.assert_not_called()  # it was not there when the watcher started, so another computer may be at it

    def test_a_vault_without_the_roles_that_were_there_is_a_drive_that_is_not_mounted(self) -> None:
        self.role("Shortlisted", documents=False)
        out = Path(self.cfg["vault"]) / "out"
        read: list[float] = []

        def look() -> None:
            read.append(self.now - watch.last_look())
            self.assertEqual(self.root.exists(), len(read) == 2)  # nothing is written in the mount point

        with self.assertLogs("watch", "ERROR") as logs:
            self.loop(lambda: self.root.rename(out), *([lambda: None] * 11), look, lambda: out.rename(self.root), look)
        self.assertGreater(read[0], 600)
        self.assertLess(read[1], 40)
        self.assertEqual(len(logs.output), 1)

    def test_a_card_left_in_drafting_waits_for_a_roles_folder_that_comes_later(self) -> None:
        self.role("Drafting", documents=False)  # on a drive that is connected only after the watcher starts
        common.saved(cards.CARDS).unlink()  # and a version before the watcher kept what it knows of each card left it
        out = self.root / "out"
        self.cfg["roles_dir"].rename(out)
        with mock.patch.object(draft, "generate", return_value=draft.Outcome()) as drafted:
            self.loop(lambda: out.rename(self.cfg["roles_dir"]))
        drafted.assert_called_once()

    def test_work_that_ends_while_the_vault_is_away_is_still_told(self) -> None:
        self.role("Drafting", documents=False)
        self.wait(6)
        self.watcher.drafting[ROLE] = self.watcher.pool.submit(lambda: draft.Outcome(bad=["the vault went away"]))
        self.watcher.drafting[ROLE].result()
        with self.away(errno.ENOTCONN) as (goes, _), self.assertRaises(OSError):
            goes()
            self.watcher.look()
        self.assertEqual(self.watcher.drafting, {})
        self.assertIn(names.A_DRAFT_FAILED, self.alert.call_args.args[1])

    def test_a_stop_meant_for_a_command_never_ends_the_watcher(self) -> None:
        index = self.role("Not applying", documents=False)
        with (
            self.assertLogs("watch", "ERROR"),
            mock.patch.object(watch, "init_first", side_effect=[SystemExit("no"), ""]),
        ):
            self.loop()
        self.assertFalse(index.exists())

    def test_a_mistake_in_the_settings_leaves_an_edited_draft_for_later_and_stops_nothing(self) -> None:
        self.role("Ready to apply")
        other = self.role("Not applying", "Bolt, Engineer", documents=False)
        page = self.cfg["roles_dir"] / ROLE / f"{self.cfg['applicant_name']} - Acme.html"
        self.dated(page, -20)
        mistake = settings.ConfigError('salary_floor = "a lot" is no number', "salary_floor is no number")
        with (
            mock.patch.object(draft, "recheck", return_value=draft.Outcome()) as checked,
            self.assertLogs("watch", "WARNING") as logs,
        ):
            checked.side_effect = mistake
            self.loop(lambda: checked.reset_mock(side_effect=True))  # you mend it
        checked.assert_called_once()
        self.assertFalse(other.exists())
        self.assertEqual(
            logs.output,
            [f"ERROR:watch:cannot check the draft of {ROLE} that you edited; trying again: salary_floor is no number"],
        )

    def edited(self) -> tuple[Path, Any]:
        """A draft you edited, and a stand-in for its check."""
        self.role("Ready to apply")
        page = self.cfg["roles_dir"] / ROLE / f"{self.cfg['applicant_name']} - Acme.html"
        self.dated(page, -20)
        return page, mock.patch.object(draft, "recheck", return_value=draft.Outcome())

    def test_a_second_mistake_in_the_settings_is_logged_too(self) -> None:
        page, check = self.edited()
        mistake = settings.ConfigError('salary_floor = "a lot" is no number', "salary_floor is no number")
        with check as checked, self.assertLogs("watch", "ERROR") as logs:

            def another() -> None:
                checked.side_effect = mistake
                self.dated(page, -20)

            another()
            self.loop(lambda: checked.configure_mock(side_effect=None), another)
        self.assertEqual(len(logs.output), 2)

    def test_a_note_that_is_not_utf_8_is_no_mistake_in_the_settings_and_sends_its_alert(self) -> None:
        page, check = self.edited()
        note = page.with_name("Application.md")
        with check as checked, self.assertLogs("watch", "ERROR") as logs:
            checked.side_effect = files.NotTextError(note)
            self.loop(lambda: None)
        checked.assert_called_once()
        self.alert.assert_called_once()
        _, title, message = self.alert.call_args.args
        self.assertIn(names.SKIPPING, title)
        self.assertIn(f"{ROLE}/Application.md is not UTF-8 text", message)
        self.assertNotIn("Index.md", message)
        self.assertNotIn(str(self.root), message)
        self.assertIn(f"cannot act on {ROLE}", logs.output[0])
        self.assertNotIn("trying again", " ".join(logs.output))

    def test_a_status_note_that_is_busy_or_no_text_fails_no_look_either(self) -> None:
        for error in (common.StateBusyError("another program holds it"), files.NotTextError(self.root / "Status.md")):
            with (
                self.subTest(error),
                mock.patch.object(watch, "write_watcher_status", side_effect=error),
                self.assertLogs("watch", "WARNING") as logs,
            ):
                self.loop(lambda: None)
                self.assertLess(self.now - watch.last_look(), 40)
                self.assertEqual(len(logs.output), 1)
                self.assertIn("cannot write Status.md; trying again within ten minutes: ", logs.output[0])
                self.assertNotIn(str(self.root), logs.output[0])


class TheBin(RoleBoard):
    """The watcher empties the bin once a day, and remembers the roles you applied for, whose documents never go there."""

    def setUp(self) -> None:
        super().setUp()
        self.cfg |= {"vault": self.tmp.name, "tracker_dir": Path(self.tmp.name), "keep_binned_days": 30}
        own_state_folder(self)

    def on(self, day: str) -> Any:
        return mock.patch.object(binned, "now", return_value=datetime.fromisoformat(f"{day} 09:00:00"))

    def test_it_is_looked_at_once_a_day(self) -> None:
        w = self.watcher()
        with mock.patch.object(binned, "empty") as empty:
            for day, looks in (("2026-12-23", 1), ("2026-12-23", 1), ("2026-12-24", 2), ("2026-12-24", 2)):
                with self.on(day):
                    w.look()
                self.assertEqual(empty.call_count, looks)
        empty.assert_called_with(self.cfg)

    def test_what_is_past_its_date_goes_and_the_log_says_so(self) -> None:
        docs = self.roles / "Acme"
        docs.mkdir()
        old = docs / "Alex Example - Acme.html"
        old.write_text("a CV", encoding="utf-8")
        with self.on("2099-12-23"):
            item = binned.put(self.cfg, docs, "CV and cover letter", "Why.", [old]).folder
        w = self.watcher()
        with self.on("2100-01-22"):
            w.look()
        self.assertTrue(item.is_dir())
        with self.on("2100-01-23"), self.assertLogs("bin") as logs:
            w.look()
        self.assertFalse(item.exists())
        self.assertIn("deleted for good from the bin: Acme/2099-12-23-090000 CV and cover letter", logs.output[0])

    def test_the_days_are_read_again_and_nothing_goes_while_the_settings_have_a_mistake(self) -> None:
        w = self.watcher()
        with mock.patch.object(binned, "empty") as empty:
            with self.on("2026-12-23"), mock.patch.object(watch, "read_config", return_value={"keep_binned_days": 0}):
                w.look()
            empty.assert_called_once_with(self.cfg | {"keep_binned_days": 0})
            for day, wrong in (("2026-12-24", SystemExit("a mistake")), ("2026-12-25", OSError(13, "refused"))):
                with (
                    self.on(day),
                    mock.patch.object(watch, "read_config", side_effect=wrong),
                    self.assertLogs("watch", "WARNING") as logs,
                ):
                    self.assertTrue(w.look())
                self.assertIn("the bin was not emptied today: config.toml", logs.output[0])
            empty.assert_called_once()

    def test_it_waits_while_init_has_work_to_do(self) -> None:
        w = self.watcher()
        with (
            mock.patch.object(watch, "init_first", return_value="run init"),
            mock.patch.object(binned, "empty") as empty,
        ):
            w.look()
        empty.assert_not_called()

    def test_the_documents_of_a_role_you_applied_for_are_marked_before_its_card_moves_on(self) -> None:
        self.cfg["apps_dir"] = None  # its documents are in its own folder
        index = self.role("Acme", "Applied")
        self.role("Bolt", "Shortlisted")
        self.watcher().look()
        with mock.patch.object(draft, "generate", return_value=draft.Outcome()):
            index.write_text(index.read_text(encoding="utf-8").replace("Applied", "To draft"), encoding="utf-8")
            os.utime(index, (time.time() - 60,) * 2)
            w = self.watcher()  # another one: it is kept beside the documents, not only in memory
            w.look()
            w.pool.shutdown(wait=True)
        text = index.read_text(encoding="utf-8")
        self.assertIn('status: "Drafting"', text)
        self.assertTrue((self.roles / "Acme" / ".applied").exists())
        self.assertTrue(binned.was_sent(self.cfg, "Acme", text))
        self.assertFalse((self.roles / "Bolt" / ".applied").exists())

    def test_while_they_cannot_be_marked_the_role_is_not_drafted_and_no_other_card_waits(self) -> None:
        index = self.role("Acme", "Applied")
        self.role("Bolt", '"Not applying"')
        w = self.watcher()
        now = [0.0]
        w.clock = lambda: now[0]
        with (
            mock.patch.object(binned, "mark", side_effect=[OSError(28, "No space left")] * 2 + [None]) as mark,
            mock.patch.object(draft, "generate", return_value=draft.Outcome()) as generate,
            mock.patch.object(notify, "send") as alert,
        ):
            with self.assertLogs("watch", "WARNING") as logs:
                self.assertTrue(w.look())
                index.write_text(index.read_text(encoding="utf-8").replace("Applied", "To draft"), encoding="utf-8")
                os.utime(index, (time.time() - 60,) * 2)
                self.assertTrue(w.look())
                self.assertEqual(mark.call_count, 1)
                now[0] = watch.MARK_AGAIN
                w.look()
                self.assertEqual(mark.call_count, 2)
            self.assertEqual(len(logs.output), 1)  # said once, however often it is tried
            self.assertIn("cannot mark the documents of Acme as sent, so it is not drafted again", logs.output[0])
            generate.assert_not_called()
            self.assertIn("To draft", index.read_text(encoding="utf-8"))
            now[0] *= 2
            w.look()
            w.pool.shutdown(wait=True)
            generate.assert_called_once()
        alert.assert_not_called()
        self.assertFalse((self.roles / "Bolt").exists())

    def test_a_mark_it_owes_is_kept_in_watch_json_until_it_is_written(self) -> None:
        self.addCleanup(common.saved("watch.json").unlink, missing_ok=True)
        self.cfg["apps_dir"] = None
        index = self.role("Acme", "Applied")
        w = self.watcher()
        with (
            mock.patch.object(binned, "mark", side_effect=OSError(30, "Read-only file system")),
            mock.patch.object(watch, "save_state", side_effect=[OSError(30, "Read-only file system"), None]) as save,
            self.assertLogs("watch", "WARNING"),
        ):
            w.look()
            self.assertEqual(binned.unmarked(), set())  # the same disk refused it
        save.assert_called()
        w.look()  # each look tries again to save it
        self.assertEqual(binned.unmarked(), {"Acme"})
        index.write_text(index.read_text(encoding="utf-8").replace("Applied", "Shortlisted"), encoding="utf-8")
        os.utime(index, (time.time() - 60,) * 2)
        self.watcher().look()  # another one, which marks it in any column
        self.assertTrue((self.roles / "Acme" / ".applied").exists())
        self.assertEqual(binned.unmarked(), set())

    def test_a_card_that_passes_through_applied_while_it_is_drafted_is_marked(self) -> None:
        self.cfg["apps_dir"] = None
        index = self.role("Acme", "Applied")
        w = self.watcher()
        w.drafting["Acme"] = mock.Mock(done=lambda: False)
        w.look()
        self.assertTrue((self.roles / "Acme" / ".applied").exists())
        self.assertIn("Applied", index.read_text(encoding="utf-8"))


class EditedDrafts(MovedCards):
    def test_an_edited_draft_is_rechecked_once_even_if_printing_it_fails(self) -> None:
        index = self.role("Acme", '"Ready to apply"')
        page = index.parent / "Alex Example - Acme.html"
        page.write_text("<p>edited</p>", encoding="utf-8")
        long_ago = time.time() - 60
        os.utime(page, (long_ago, long_ago))
        self.cfg["apps_dir"] = None
        failed = draft.Outcome(bad=["RenderError: no browser"])
        with mock.patch.object(draft, "recheck", return_value=failed) as recheck:
            w = self.watcher()
            w.look()
            w.look()  # the PDF is still missing, but the same edit isn't tried again
        recheck.assert_called_once()

    def test_an_edited_draft_that_fails_is_logged_without_quoting_it(self) -> None:
        index = self.role("Acme", '"Ready to apply"')
        page = index.parent / "Alex Example - Acme.html"
        page.write_text("<p>edited</p>", encoding="utf-8")
        long_ago = time.time() - 60
        os.utime(page, (long_ago, long_ago))
        self.cfg["apps_dir"] = None
        failed = draft.Outcome(bad=['Cover letter: asks about location or logistics: "…could I work from Leeds?"'])
        with mock.patch.object(draft, "recheck", return_value=failed), self.assertLogs("watch") as logs:
            self.watcher().look()
        self.assertIn("Acme: edited draft fails: the draft did not pass its checks", "\n".join(logs.output))
        self.assertNotIn("Leeds", "\n".join(logs.output))


class Visibility(MovedCards):
    """What the board and the status note show while the watcher works."""

    def setUp(self) -> None:
        super().setUp()
        self.cfg["tracker_dir"] = self.roles.parent

    def status(self) -> str:
        return (self.roles.parent / "Status.md").read_text(encoding="utf-8")

    def test_a_card_just_moved_to_not_applying_can_still_be_dragged_back(self) -> None:
        index = self.role("Acme", '"Not applying"', settled=False)
        recent = time.time() - 10  # settled, but inside the minute's grace
        os.utime(index, (recent, recent))
        self.watcher().look()
        self.assertTrue(index.exists())

    def test_the_status_note_says_what_is_being_drafted_and_clears_when_it_ends(self) -> None:
        import threading

        self.role("Acme", "To draft")
        release = threading.Event()

        def slow(*_: object, **__: object) -> draft.Outcome:
            wait_for(release)
            return draft.Outcome()

        with mock.patch.object(draft, "generate", side_effect=slow):
            w = self.watcher()
            self.addCleanup(release.set)
            w.look()
            self.assertIn("- **Drafting now:** Acme. A draft usually takes 5 to 15 minutes.", self.status())
            release.set()
            w.pool.shutdown(wait=True)
            w.look()
        self.assertNotIn("Drafting now", self.status())
        self.assertIn("- **Watcher:** last checked the board at", self.status())

    def test_the_status_note_says_why_drafting_is_waiting(self) -> None:
        self.role("Acme", "To draft")
        waiting = draft.Outcome(paused="Claude is signed out.")
        with mock.patch.object(draft, "generate", return_value=waiting), mock.patch.object(notify, "send"):
            w = self.watcher()
            w.look()
            w.pool.shutdown(wait=True)
            w.look()
        self.assertRegex(self.status(), r"- \*\*Drafting is waiting:\*\* since .*, Claude is signed out\.")

    def test_a_run_and_the_watcher_keep_each_others_lines(self) -> None:
        from rolecrawl import publish

        self.cfg["monthly_budget"] = 0
        publish.write_status(self.cfg, "2026-12-21 10:05", added=2)
        self.watcher().look()
        publish.write_status(self.cfg, "2026-12-22 10:01", problem="No network.")
        text = self.status()
        for line in (
            "- **Last run:** 2026-12-21 10:05, 2 roles added",
            "- **Last attempt:** 2026-12-22 10:01",
            "- **Watcher:**",
        ):
            self.assertIn(line, text)


class Restore(unittest.TestCase):
    def test_restore_says_what_it_did_on_stderr_and_prints_nothing_on_stdout(self) -> None:
        import io

        from rolecrawl import roles

        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(watch, "config", return_value=CFG),
            mock.patch.object(roles, "restore", return_value=Path("Roles/Acme, Engineer")),
            mock.patch("sys.argv", ["restore", "Acme"]),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            watch.restore()
        self.assertEqual(out.getvalue(), "")
        self.assertIn("Restored Acme, Engineer", err.getvalue())
