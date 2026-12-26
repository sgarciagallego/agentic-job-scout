"""Tests for watch.py: a status that no column has, and a role whose folder cannot be archived."""

from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path
from unittest import mock

from rolecrawl import files, names, notify, roles, watch

from .support import Board, RoleBoard, held_files


class CardsOnNoColumn(Board):
    """A status that no column has: said once, and never corrected."""

    def setUp(self) -> None:
        super().setUp()
        self.index = self.role(names.SHORTLISTED, "Brightwell")

    def says(self, status: str, index: Path | None = None) -> None:
        """Type this status, as someone does in the note."""
        index = index or self.index
        text = re.sub(r"(?m)^status:.*$", f"status: {status}".rstrip(), index.read_text(encoding="utf-8"))
        files.write_text(index, text)
        self.dated(index, 0)

    def looks(self, seconds: float, w: watch.Watcher | None = None) -> None:
        for _ in range(int(seconds / watch.POLL) + 1):
            self.now += watch.POLL
            (w or self.watcher).look()

    def told(self) -> list[str]:
        return [c.args[2] for c in self.alert.call_args_list if c.args[1] == names.ALERT + names.NO_COLUMN]

    def status_note(self) -> str:
        return (self.root / "Status.md").read_text(encoding="utf-8")

    def test_a_misspelt_status_is_told_once_after_a_minute_with_the_one_meant(self) -> None:
        self.says("Aplied")
        self.looks(40)
        self.assertEqual(self.told(), [])  # you may still be typing it
        self.looks(40)
        self.looks(600)
        why = 'Brightwell is on no column: its status is "Aplied". Did you mean Applied?'
        self.assertEqual(self.told(), ['Brightwell: its status is "Aplied". Did you mean Applied?'])
        self.assertIn(f"- **On no column:** {why}", self.status_note())
        self.assertIn("status: Aplied", self.index.read_text(encoding="utf-8"))  # never corrected
        self.looks(120, self.start())  # nor said again after a restart
        self.assertEqual(len(self.told()), 1)

    def test_once_it_is_right_the_line_goes_and_another_slip_is_told_again(self) -> None:
        self.says("Aplied")
        self.looks(90)
        self.says("Applied")
        self.looks(90)
        self.assertNotIn("On no column", self.status_note())
        self.says("Rejectd")
        self.looks(90)
        self.assertEqual(len(self.told()), 2)
        self.assertIn("Did you mean Rejected?", self.told()[1])

    def test_a_word_of_your_own_is_told_once_however_many_cards_have_it(self) -> None:
        other = self.role(names.SHORTLISTED, "Kelp")
        self.says("On hold")
        self.looks(90)
        self.says("On hold", other)
        self.looks(90)
        (said,) = self.told()
        self.assertEqual(said, 'Brightwell: its status, "On hold", is none of the board\'s. If you meant it, leave it.')

    def test_an_empty_status_is_told_and_a_card_that_goes_leaves_no_line(self) -> None:
        self.says("")
        self.looks(90)
        self.assertIn("its status is empty", self.told()[0])
        shutil.rmtree(self.index.parent)
        self.looks(10)
        self.assertNotIn("On no column", self.status_note())

    def test_a_card_you_add_with_a_misspelt_status_is_told_too(self) -> None:
        card = self.cfg["roles_dir"] / "Kelp.md"
        for status, meant, says in (
            ("To ad", True, 'its status is "To ad". Did you mean To add?'),
            ("someday", False, 'its status, "someday", is none of the board\'s. If you meant it, leave it.'),
        ):
            with self.subTest(status):
                files.write_text(card, f"---\nstatus: {status}\nadvert: https://jobs.example.com/kelp/1\n---\n")
                self.dated(card, 0)
                self.looks(90)
                self.assertEqual(self.told()[-1], f"Kelp.md: {says}")
                self.assertEqual("Kelp.md" in self.status_note(), meant)  # another word may be your own
        self.assertEqual(len(self.told()), 2)
        card.unlink()
        self.looks(10)
        self.assertNotIn("On no column", self.status_note())

    def test_a_note_of_your_own_beside_the_roles_is_no_card(self) -> None:
        for name, text in (
            ("Ideas", "---\nstatus: someday\n---\nWrite to them."),
            ("Plain", "status: To ad\nadvert: https://jobs.example.com/kelp/1"),
            ("Blank", "---\nstatus:\nadvert: https://jobs.example.com/kelp/2\n---\n"),
        ):
            files.write_text(self.cfg["roles_dir"] / f"{name}.md", text)
        self.looks(120)
        self.assertEqual(self.told(), [])

    def test_every_status_and_older_name_is_a_column(self) -> None:
        w = self.watcher
        for status in (*names.STATUSES, *names.RENAMED):
            with self.subTest(status):
                w.check_column(self.index, "Brightwell", status, self.index.stat(), self.now + 3600)
        self.assertEqual((w.no_column.cards, self.told()), ({}, []))


class HeldForGood(RoleBoard):
    """A role's folder Windows refuses to move for HELD_LIMIT gets one alert naming it."""

    def watcher(self) -> watch.Watcher:
        self.t = 1000.0  # the watcher's own clock, faked: no test waits for real time
        w = super().watcher()
        w.clock = lambda: self.t
        return w

    def held_alerts(self, alert: mock.Mock) -> list[str]:
        return [c.args[2] for c in alert.call_args_list if c.args[1] == "rolecrawl: a card cannot be archived"]

    def test_a_folder_held_for_good_is_alerted_once_by_name_and_still_tried_at_every_look(self) -> None:
        index = self.role("Acme", '"Not applying"')
        w = self.watcher()
        with (
            held_files(None),
            mock.patch.object(notify, "send") as alert,
            mock.patch.object(roles, "archive", wraps=roles.archive) as archive,
            self.assertLogs("watch", "WARNING") as logs,
        ):
            w.look()
            self.t += watch.HELD_LIMIT - 1
            w.look()
            self.assertEqual(self.held_alerts(alert), [])
            self.t += 1
            w.look()
            self.t += watch.HELD_LIMIT
            w.look()
        self.assertEqual(
            self.held_alerts(alert),
            [
                "Acme: Windows refuses to move its folder. Close any of its files that are open. rolecrawl keeps trying.",
            ],
        )
        self.assertIn(watch.held_for_good("Acme"), logs.output[1])  # which says how long, and what else it can be
        self.assertIn("Acme has waited in Not applying for 2 hours", logs.output[1])
        self.assertEqual(alert.call_count, 1)  # and never the alert for a note it cannot read
        self.assertEqual(archive.call_count, 4)
        self.assertEqual(len(logs.output), 2)  # the first refusal, then the alert's line
        self.assertTrue(index.exists())
        w.look()  # let go at last: archived, and forgotten
        self.assertTrue((self.roles.parent / "Archive" / "Acme" / "Index.md").exists())
        self.assertEqual((w.held, w.held_alerted), ({}, set()))

    def test_a_pdf_left_open_over_lunch_never_alerts(self) -> None:
        self.role("Acme", '"Not applying"')
        w = self.watcher()
        with mock.patch.object(notify, "send") as alert, self.assertLogs("watch", "INFO"):
            with held_files(None):
                w.look()
                self.t += 90 * 60
                w.look()
            w.look()
        alert.assert_not_called()
        self.assertTrue((self.roles.parent / "Archive" / "Acme" / "Index.md").exists())

    def test_a_card_moved_out_of_not_applying_and_back_waits_afresh(self) -> None:
        index = self.role("Acme", '"Not applying"')
        w = self.watcher()
        with held_files(None), mock.patch.object(notify, "send") as alert, self.assertLogs("watch", "WARNING"):
            w.look()
            self.t += watch.HELD_LIMIT - 60
            index.write_text('---\ncompany: "Acme"\nstatus: Shortlisted\n---\n', encoding="utf-8")
            os.utime(index, (time.time() - 120, time.time() - 120))
            w.look()
            index.write_text('---\ncompany: "Acme"\nstatus: "Not applying"\n---\n', encoding="utf-8")
            os.utime(index, (time.time() - 120, time.time() - 120))
            w.look()
            self.t += 120
            w.look()
        self.assertEqual(self.held_alerts(alert), [])
        self.assertEqual(w.held, {"Acme": 1000.0 + watch.HELD_LIMIT - 60})

    def test_a_held_folder_that_leaves_roles_some_other_way_is_forgotten(self) -> None:
        import shutil

        index = self.role("Acme", '"Not applying"')
        w = self.watcher()
        with held_files(None), mock.patch.object(notify, "send"), self.assertLogs("watch", "WARNING"):
            w.look()
        self.assertIn("Acme", w.held)
        shutil.rmtree(index.parent)  # moved away by hand
        w.look()
        self.assertEqual((w.held, w.held_alerted), ({}, set()))

    def test_on_linux_and_macos_a_refused_move_is_never_taken_for_a_folder_held_for_good(self) -> None:
        self.role("Acme", '"Not applying"')
        w = self.watcher()
        with held_files(None, windows=False), mock.patch.object(notify, "send") as alert, self.assertLogs("watch"):
            for _ in range(3):
                w.look()
                self.t += watch.HELD_LIMIT
        self.assertEqual(self.held_alerts(alert), [])
        self.assertEqual(w.held, {})
