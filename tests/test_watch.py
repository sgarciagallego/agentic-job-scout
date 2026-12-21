"""Tests for watch.py: what happens when a card is moved on the board."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from rolecrawl import draft, notify, watch

from .support import CFG


class MovedCards(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.roles = Path(self.tmp.name) / "Roles"
        self.cfg = CFG | {"roles_dir": self.roles, "draft_workers": 2, "run_times": ["10:00"], "run_days": "daily"}

    def role(self, name: str, status: str, settled: bool = True) -> Path:
        index = self.roles / name / "Index.md"
        index.parent.mkdir(parents=True)
        index.write_text(f'---\ncompany: "{name}"\nstatus: {status}\n---\n')
        if settled:
            long_ago = time.time() - 60
            os.utime(index, (long_ago, long_ago))
        return index

    def watcher(self) -> watch.Watcher:
        w = watch.Watcher(self.cfg)
        self.addCleanup(w.pool.shutdown)
        return w

    def test_generate_becomes_drafting_and_each_card_is_drafted_once(self) -> None:
        a, b = self.role("Acme", "Generate"), self.role("Bolt", "Generate")
        with mock.patch.object(draft, "generate", return_value=draft.Outcome()) as generate:
            w = self.watcher()
            w.look()
            w.look()  # a second look while they're drafting starts nothing new
            w.pool.shutdown(wait=True)
        self.assertEqual(sorted(c.args[1].name for c in generate.call_args_list), ["Acme", "Bolt"])
        for index in (a, b):
            self.assertIn('status: "Drafting"', index.read_text())

    def test_not_applying_moves_the_role_to_the_archive(self) -> None:
        self.role("Acme", '"Not applying"')
        self.role("Bolt", "Shortlisted")
        self.watcher().look()
        self.assertEqual(sorted(p.name for p in self.roles.iterdir()), ["Bolt"])
        self.assertTrue((self.roles.parent / "Archive" / "Acme" / "Index.md").exists())

    def test_a_note_still_being_written_is_left_for_the_next_look(self) -> None:
        index = self.role("Acme", "Generate", settled=False)
        with mock.patch.object(draft, "generate") as generate:
            self.watcher().look()
        generate.assert_not_called()
        self.assertIn("status: Generate", index.read_text())

    def test_a_failed_draft_is_reported_without_quoting_your_letter(self) -> None:
        self.role("Acme", "Generate")
        quote = 'Cover letter: asks about location or logistics: "…could I work from Leeds?"'
        failed = draft.Outcome(bad=[quote, "Cover letter: 2 pages, expected 1"])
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
        self.assertEqual(title, "rolecrawl: a draft needs you")
        self.assertEqual(
            message,
            "Acme: the draft failed its checks or stopped. The role's Application note says why, or the watcher's log.",
        )
        self.assertNotIn("Leeds", "\n".join(logs.output))

    def test_a_failed_draft_alert_names_a_first_failure_built_only_from_fixed_text_and_numbers(self) -> None:
        from rolecrawl.common import plain

        self.role("Acme", "Generate")
        quote = 'Cover letter: asks about location or logistics: "…could I work from Leeds?"'
        failed = draft.Outcome(bad=[plain("CV", "{} pages, expected {}", 3, 2), quote])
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
        self.assertTrue(message.endswith("The first: CV: 3 pages, expected 2."), message)
        self.assertNotIn("Leeds", message + "\n".join(logs.output))
        self.assertIn("CV: 3 pages, expected 2", "\n".join(logs.output))

    def test_when_claude_cannot_be_reached_drafting_pauses_with_one_alert_not_one_a_card(self) -> None:
        for name in ("Acme", "Bolt", "Core"):
            self.role(name, "Generate")
        waiting = draft.Outcome(paused="Claude isn't signed in.")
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
        bad = self.role("Acme", "Generate")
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
        self.assertIn("can't read the properties of Acme/Index.md", send.call_args.args[2])

    def test_a_role_archived_while_it_was_drafted_is_logged_without_an_alert(self) -> None:
        self.role("Acme", "Generate")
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
        self.role("Acme", "Generate")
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
        self.assertIn('status: "Shortlisted"', (back / "Index.md").read_text())
        long_ago = time.time() - 60
        os.utime(back / "Index.md", (long_ago, long_ago))
        w.look()
        self.assertTrue((self.roles / "Acme").exists())

    def test_a_role_left_in_drafting_by_a_stopped_watcher_is_queued_again(self) -> None:
        index = self.role("Acme", "Drafting")
        self.watcher().recover()
        self.assertIn('status: "Generate"', index.read_text())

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


class EditedDrafts(MovedCards):
    def test_an_edited_draft_is_rechecked_once_even_if_printing_it_fails(self) -> None:
        index = self.role("Acme", '"Ready to apply"')
        page = index.parent / "Alex Example - Acme.html"
        page.write_text("<p>edited</p>")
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
        page.write_text("<p>edited</p>")
        long_ago = time.time() - 60
        os.utime(page, (long_ago, long_ago))
        self.cfg["apps_dir"] = None
        failed = draft.Outcome(bad=['Cover letter: asks about location or logistics: "…could I work from Leeds?"'])
        with mock.patch.object(draft, "recheck", return_value=failed), self.assertLogs("watch") as logs:
            self.watcher().look()
        self.assertIn("Acme: edited draft fails: the draft failed its checks or stopped", "\n".join(logs.output))
        self.assertNotIn("Leeds", "\n".join(logs.output))


class Visibility(MovedCards):
    """What the board and the status note show while the watcher works."""

    def setUp(self) -> None:
        super().setUp()
        self.cfg["tracker_dir"] = self.roles.parent

    def status(self) -> str:
        return (self.roles.parent / "Status.md").read_text()

    def test_a_card_just_moved_to_not_applying_can_still_be_dragged_back(self) -> None:
        index = self.role("Acme", '"Not applying"', settled=False)
        recent = time.time() - 10  # settled, but inside the minute's grace
        os.utime(index, (recent, recent))
        self.watcher().look()
        self.assertTrue(index.exists())

    def test_the_status_note_says_what_is_being_drafted_and_clears_when_it_ends(self) -> None:
        import threading

        self.role("Acme", "Generate")
        release = threading.Event()

        def slow(*_: object) -> draft.Outcome:
            release.wait(5)
            return draft.Outcome()

        with mock.patch.object(draft, "generate", side_effect=slow):
            w = self.watcher()
            w.look()
            self.assertIn("- **Drafting now:** Acme. A draft usually takes 5 to 15 minutes.", self.status())
            release.set()
            w.pool.shutdown(wait=True)
            w.look()
        self.assertNotIn("Drafting now", self.status())
        self.assertIn("- **Watcher:** last checked the board at", self.status())

    def test_the_status_note_says_why_drafting_is_waiting(self) -> None:
        self.role("Acme", "Generate")
        waiting = draft.Outcome(paused="Claude isn't signed in.")
        with mock.patch.object(draft, "generate", return_value=waiting), mock.patch.object(notify, "send"):
            w = self.watcher()
            w.look()
            w.pool.shutdown(wait=True)
            w.look()
        self.assertIn("Drafting is waiting: Claude isn't signed in.", self.status())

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
