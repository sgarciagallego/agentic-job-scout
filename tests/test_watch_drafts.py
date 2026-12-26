"""Tests for watch.py: drafts that are ready, and those that were cut off."""

from __future__ import annotations

import contextlib
import errno
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import draft, files, names, notify, research, roles, saved_files, watch, work_marks, yaml_text

from .support import PATIENCE, RoleBoard, own_state_folder, wait_for


class DraftsReady(RoleBoard):
    """Drafts that are ready are told in one alert, once no other is being written."""

    def setUp(self) -> None:
        super().setUp()
        own_state_folder(self)
        self.cfg["draft_workers"] = 1
        self.send = self.enterContext(mock.patch.object(notify, "send"))
        self.ends = {name: threading.Event() for name in ("Acme", "Bolt", "Crux")}
        self.outcomes: dict[str, draft.Outcome] = {}
        self.enterContext(mock.patch.object(draft, "generate", side_effect=self.drafted))
        self.enterContext(mock.patch.object(watch, "SETTLE", -1.0))  # each card is acted on at the next look

    def drafted(self, _cfg: Any, folder: Path) -> draft.Outcome:
        """A draft that ends when the test says so, and moves its card as a real one does."""
        wait_for(self.ends[folder.name])
        out = self.outcomes.get(folder.name, draft.Outcome())
        to = "To draft" if out.paused else "Ready to apply" if out.ok else "Draft failed"
        draft.set_status(folder / "Index.md", to, only_from="Drafting")
        return out

    def end(self, w: watch.Watcher, *names_: str) -> None:
        """These drafts end, each when its turn has come, and the watcher looks."""
        for name in names_:
            for _ in range(2):  # one look sees that the last draft ended, and the next one starts this one
                if name not in w.drafting:
                    w.look()
            self.ends[name].set()
            w.drafting[name].result(PATIENCE)
        w.look()

    READ_THEM = "They are in Ready to apply. Read each one before you send it."

    def told(self) -> list[tuple[str, str]]:
        return [c.args[1:3] for c in self.send.call_args_list]

    def test_three_cards_make_one_alert_when_the_last_is_ready(self) -> None:
        for name in self.ends:
            self.role(name, "To draft")
        w = self.watcher()
        w.look()
        self.end(w, "Acme")
        self.end(w, "Bolt")
        self.assertEqual(self.told(), [])
        self.end(w, "Crux")
        w.look()
        self.assertEqual(self.told(), [("rolecrawl: 3 drafts ready", self.READ_THEM)])

    def test_one_that_failed_among_three_has_its_own_alert_and_the_others_make_one(self) -> None:
        for name in self.ends:
            self.role(name, "To draft")
        self.outcomes["Bolt"] = draft.Outcome(bad=[names.Plain("CV: 3 pages, expected at most 2")])
        w = self.watcher()
        w.look()
        self.end(w, "Acme", "Bolt", "Crux")
        self.assertEqual(
            self.told(),
            [
                ("rolecrawl: a draft failed", "Bolt: its Application note says what to fix."),
                ("rolecrawl: 2 drafts ready", self.READ_THEM),
            ],
        )

    def test_a_pause_tells_you_of_the_draft_that_was_finished_before_it(self) -> None:
        self.role("Acme", "To draft")
        self.role("Bolt", "To draft")
        self.outcomes["Bolt"] = draft.Outcome(paused="The usage limit is reached.")
        w = self.watcher()
        w.look()
        self.end(w, "Acme", "Bolt")
        w.look()
        self.assertEqual(
            [title for title, _ in self.told()], ["rolecrawl: drafting is waiting", "rolecrawl: draft ready"]
        )

    def test_a_card_you_moved_on_meanwhile_is_not_told(self) -> None:
        a = self.role("Acme", "To draft")
        self.role("Bolt", "To draft")
        w = self.watcher()
        w.look()
        self.end(w, "Acme")
        a.write_text(a.read_text(encoding="utf-8").replace("Ready to apply", "Applied"), encoding="utf-8")
        self.end(w, "Bolt")
        self.assertEqual(self.told(), [("rolecrawl: draft ready", "Bolt: read it before you send it.")])

    def test_a_role_drafted_twice_before_you_are_told_counts_once(self) -> None:
        a = self.role("Acme", "To draft")
        self.role("Bolt", "To draft")
        w = self.watcher()
        w.look()
        self.end(w, "Acme")
        self.ends["Acme"].clear()  # else its second draft can end before self.end looks for it
        draft.set_status(a, "To draft", only_from="Ready to apply")
        w.look()
        self.end(w, "Acme", "Bolt")
        w.look()
        self.assertEqual([title for title, _ in self.told()], ["rolecrawl: 2 drafts ready"])

    def test_a_watcher_started_again_tells_what_the_one_before_could_not(self) -> None:
        self.role("Acme", "To draft")
        self.role("Bolt", "To draft")
        w = self.watcher()
        w.look()
        self.end(w, "Acme")  # and this watcher stops while Bolt waits for its turn
        self.assertEqual(self.told(), [])
        again = self.watcher()
        again.look()
        self.assertEqual(self.told(), [])
        self.end(again, "Bolt")
        self.assertEqual(self.told(), [("rolecrawl: 2 drafts ready", self.READ_THEM)])
        self.watcher().look()
        self.assertEqual(len(self.told()), 1)

    def test_they_are_kept_as_told_before_the_alert_goes(self) -> None:
        kept: list[Any] = []
        self.send.side_effect = lambda *_, **__: kept.append(watch.watch_state()["drafts_ready"])
        self.role("Acme", "To draft")
        w = self.watcher()
        w.look()
        self.end(w, "Acme")
        self.assertEqual(kept, [[]])

    def test_a_full_disk_never_keeps_the_alert_from_you(self) -> None:
        self.role("Acme", "To draft")
        w = self.watcher()
        w.look()
        with mock.patch.object(w, "save", side_effect=OSError(28, "No space left on device")):
            self.end(w, "Acme")
        w.look()
        self.assertEqual(len(self.told()), 1)

    def test_one_look_that_you_watch_end_in_a_terminal_sends_none(self) -> None:
        self.ends["Acme"].set()
        for terminal, alerts in ((True, 0), (False, 1)):
            with self.subTest(terminal=terminal):
                index = self.role("Acme", "To draft")
                with (
                    mock.patch.object(watch, "POLL", 0.01),
                    mock.patch.object(sys.stderr, "isatty", return_value=terminal),
                ):
                    watch.watch(self.cfg, runs=False, once=True)
                self.assertIn("Ready to apply", index.read_text(encoding="utf-8"))
                self.assertEqual(len(self.told()), alerts)
                shutil.rmtree(index.parent)
        self.watcher().look()
        self.assertEqual(len(self.told()), 1)  # nothing is left over for a later watcher


class DraftsCutOff(RoleBoard):
    """A draft stopped by Ctrl+C or killed, and one still going, beside a watcher."""

    HOLD = (
        "import pathlib, sys, time; from rolecrawl import saved_files, work_marks; saved_files.STATE = pathlib.Path(sys.argv[2]); "
        "assert work_marks.start_work(sys.argv[1]) is not None; print('at work', flush=True); time.sleep(60)"
    )

    def setUp(self) -> None:
        super().setUp()
        own_state_folder(self)

    def another_program(self, name: str) -> subprocess.Popen[str]:
        """A real process at work on `name`, as ./rolecrawl draft or another watcher is."""
        env = os.environ | {"PYTHONPATH": str(Path(watch.__file__).parents[1])}
        cmd = [sys.executable, "-c", self.HOLD, name, str(saved_files.STATE)]
        p = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        self.addCleanup(p.communicate)
        self.addCleanup(p.kill)
        assert p.stdout is not None
        self.assertEqual(p.stdout.readline(), "at work\n")
        return p

    def status(self, index: Path) -> str:
        return yaml_text.frontmatter(index.read_text(encoding="utf-8"), "status")

    def test_a_draft_that_is_killed_is_queued_again_and_one_still_going_is_left_alone(self) -> None:
        index = self.role("Acme", "Drafting")
        p = self.another_program("draft Acme")
        w = self.watcher()
        w.recover()
        w.look()
        self.assertEqual(self.status(index), "Drafting")
        p.kill()
        p.wait()
        w.look()
        self.assertEqual(self.status(index), "To draft")

    def cut_off(self, name: str) -> None:
        """Leave the mark of a draft whose program was killed."""
        p = self.another_program(f"draft {name}")
        p.kill()
        p.wait()

    def three_looks(self, index: Path, end: Callable[[], draft.Outcome]) -> mock.Mock:
        """A look that starts a draft, one after it has ended by `end`, and one that finds its card still in Drafting.

        It gives back what the alerts were sent through.
        """
        looked = threading.Event()

        def generate(*_: Any) -> draft.Outcome:
            wait_for(looked)
            return end()

        w = self.watcher()
        self.addCleanup(looked.set)
        send = mock.Mock()
        with (
            mock.patch.object(draft, "generate", side_effect=generate) as drafts,
            mock.patch.object(notify, "send", send),
        ):
            self.settle(index)
            w.look()
            looked.set()
            w.pool.shutdown(wait=True)
            for _ in range(2):
                self.settle(index)
                w.look()
        drafts.assert_called_once()
        return send

    def test_a_draft_whose_vault_went_is_drafted_again_once_and_then_fails(self) -> None:
        away = draft.Outcome(away=roles.VaultAwayError("Your vault is not there", "", "Connect it"))
        index = self.role("Acme", "To draft")
        for moved_to in ("To draft", "Draft failed"):
            self.three_looks(index, lambda: away)
            self.assertEqual(self.status(index), moved_to)

    def test_a_draft_that_raises_while_its_note_is_held_is_drafted_again_once_and_then_fails(self) -> None:
        """A sync tool or a full disk can stop the draft and refuse its card's move too. Each draft is paid for."""
        index = self.role("Acme", "To draft")
        moved, held = draft.set_status, [True]

        def refused() -> draft.Outcome:
            raise OSError(errno.ENOSPC, "No space left on device")

        def move(note: Path, status: str, **more: Any) -> bool:
            if status == names.DRAFT_FAILED and held:
                held.pop()  # until the look after, which can write again
                refused()
            return moved(note, status, **more)

        for moved_to, alerts in (("To draft", 0), ("Draft failed", 1)):
            with (
                self.subTest(moved_to),
                mock.patch.object(draft, "set_status", side_effect=move),
                self.assertLogs("watch", "ERROR"),
            ):
                held[:] = [True]
                send = self.three_looks(index, refused)
                self.assertEqual(held, [])
                self.assertEqual(self.status(index), moved_to)
                self.assertEqual(send.call_count, alerts)  # one that is drafted again by itself needs nobody

    def test_a_draft_cut_off_is_not_queued_again_while_that_cannot_be_counted(self) -> None:
        self.cut_off("Acme")
        index = self.role("Acme", "Drafting")
        w = self.watcher()
        full = OSError(errno.ENOSPC, "No space left on device")
        with mock.patch.object(watch, "save_state", side_effect=full), self.assertLogs("watch", "ERROR"):
            w.look()
        self.assertEqual(self.status(index), "Drafting")
        w.look()
        self.assertEqual((self.status(index), watch.watch_state()["cut_drafts"]), ("To draft", ["Acme"]))

    def test_a_draft_that_brings_the_watcher_down_is_tried_twice_and_then_fails(self) -> None:
        index = self.role("Acme", "To draft")
        with (
            mock.patch.object(draft, "generate") as generate,
            mock.patch.object(notify, "send") as send,
            mock.patch.object(watch.Watcher, "finished"),  # each watcher is stopped before it hears of the draft
        ):
            for _ in range(5):
                w = self.watcher()
                w.recover()
                self.settle(index)
                w.look()
                w.pool.shutdown(wait=True)
        self.assertEqual(generate.call_count, 2)
        self.assertEqual(self.status(index), "Draft failed")
        send.assert_called_once()
        self.assertIn("cut off twice", (index.parent / "Application.md").read_text(encoding="utf-8"))

    def test_a_draft_that_ended_or_a_card_you_moved_has_its_second_try_again(self) -> None:
        for how in ("ended", "moved"):
            with self.subTest(how), mock.patch.object(draft, "generate", return_value=draft.Outcome()):
                saved_files.save_state("watch.json", {"cut_drafts": [how]})
                index = self.role(how, "To draft" if how == "ended" else "Applied")
                w = self.watcher()
                w.look()
                w.pool.shutdown(wait=True)
                w.finished()
                self.assertEqual(watch.watch_state()["cut_drafts"], [])
                index.unlink()

    def test_an_old_mark_never_takes_a_draft_another_computer_starts_later(self) -> None:
        self.cut_off("Acme")
        index = self.role("Acme", "Applied")
        w = self.watcher()
        w.look()
        self.assertTrue(draft.set_status(index, "Drafting", only_from="Applied"))  # synced from the other computer
        self.settle(index)
        w.look()
        self.assertEqual(self.status(index), "Drafting")

    def settle(self, index: Path) -> None:
        long_ago = time.time() - 60
        os.utime(index, (long_ago, long_ago))

    def test_a_card_another_computer_is_drafting_is_left_alone(self) -> None:
        w = self.watcher()
        w.recover()
        index = self.role("Acme", "Drafting")
        w.look()
        self.assertEqual(self.status(index), "Drafting")

    def test_a_draft_that_ended_here_leaves_nothing_that_looks_cut_off(self) -> None:
        self.role("Acme", "To draft")
        with mock.patch.object(draft, "generate", return_value=draft.Outcome()):
            w = self.watcher()
            w.look()
            w.pool.shutdown(wait=True)
        self.assertEqual(work_marks.work_on("draft Acme"), "")

    def test_a_draft_that_ends_without_a_result_goes_to_draft_failed(self) -> None:
        index = self.role("Acme", "To draft")
        with (
            mock.patch.object(draft, "generate", side_effect=files.NotTextError(index)),
            mock.patch.object(notify, "send") as send,
            self.assertLogs("watch"),
        ):
            w = self.watcher()
            w.look()
            w.pool.shutdown(wait=True)
            w.finished()
        send.assert_called_once()
        self.assertEqual(self.status(index), "Draft failed")

    def draft_command(self, **generate: Any) -> None:
        with (
            mock.patch("sys.argv", ["draft", "Acme"]),
            mock.patch.object(draft, "config", return_value=self.cfg),
            mock.patch.object(draft, "stop_if_it_cannot_start"),
            mock.patch.object(draft, "generate", **generate),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            draft.main()

    def test_ctrl_c_puts_the_card_back_where_it_was(self) -> None:
        for n, (was, back) in enumerate((("Shortlisted", "Shortlisted"), ("Drafting", "To draft"))):
            with self.subTest(was):
                index = self.role(f"Acme{n}", was)
                with mock.patch.object(research, "find_role", return_value=index.parent):
                    self.assertRaises(KeyboardInterrupt, self.draft_command, side_effect=KeyboardInterrupt)
                self.assertEqual(self.status(index), back)
                self.assertEqual(work_marks.work_on(f"draft Acme{n}"), "")
                log = (index.parent / "Application.md").read_text(encoding="utf-8")
                self.assertIn("the draft was stopped before it finished.", log)

    def test_a_role_already_being_drafted_is_not_drafted_twice(self) -> None:
        index = self.role("Acme", "Drafting")
        self.another_program("draft Acme")
        with (
            mock.patch.object(research, "find_role", return_value=index.parent),
            self.assertRaisesRegex(SystemExit, "already being drafted"),
        ):
            self.draft_command(side_effect=AssertionError)
        self.assertEqual(self.status(index), "Drafting")

    def test_a_draft_starts_although_the_watcher_looked_at_its_mark_in_that_moment(self) -> None:
        index = self.role("Acme", "Shortlisted")
        fd = work_marks.start_work("draft Acme")  # as a look does, for an instant
        assert fd is not None
        with (
            mock.patch.object(research, "find_role", return_value=index.parent),
            mock.patch("time.sleep", side_effect=lambda _: work_marks.end_work(fd)),
        ):
            self.assertRaises(KeyboardInterrupt, self.draft_command, side_effect=KeyboardInterrupt)

    def test_a_watcher_starts_although_schedule_show_held_its_lock_for_a_moment(self) -> None:
        with (
            mock.patch("sys.argv", ["watch"]),
            mock.patch.object(watch, "config", return_value=self.cfg),
            mock.patch.object(watch, "setup_logging"),
            mock.patch("time.sleep"),
            mock.patch.object(work_marks, "start_work", side_effect=[None, 7]),
            mock.patch.object(watch, "end_work"),
            mock.patch.object(watch, "watch") as look,
        ):
            watch.main()
        look.assert_called_once()

    def test_a_second_watcher_stops_and_says_so_however_old_the_heartbeat_of_the_first(self) -> None:
        self.another_program("watcher")
        logs = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (logs / "watch.alive").write_text("then\nruns=yes\n", encoding="utf-8")
        os.utime(logs / "watch.alive", (time.time() - 86400,) * 2)
        with (
            mock.patch.object(watch, "LOGS", logs),
            mock.patch("sys.argv", ["watch", "--once"]),
            mock.patch.object(watch, "config", return_value=self.cfg),
            mock.patch.object(watch, "setup_logging"),
            mock.patch.object(watch, "watch") as look,
            self.assertRaisesRegex(SystemExit, "already being watched on this computer.* it acts on every card"),
        ):
            watch.main()
        look.assert_not_called()
