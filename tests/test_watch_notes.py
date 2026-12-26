"""Tests for watch.py: notes that are cut short, dated ahead of the clock or only in the cloud."""

from __future__ import annotations

import os
import time
from pathlib import Path
from unittest import mock

from rolecrawl import draft, watch

from .support import RoleBoard, StubBoard, only_in_cloud


class NotesLeftCutShort(RoleBoard):
    def test_each_look_finishes_them_before_it_reads_a_card(self) -> None:
        index = self.role("Acme", "To draft", settled=False)
        whole = index.read_text(encoding="utf-8")
        index.write_bytes(b"")

        def finish() -> None:
            if not index.stat().st_size:
                index.write_text(whole, encoding="utf-8")
                os.utime(index, (time.time() - 60,) * 2)

        w = self.watcher()
        with (
            mock.patch.object(watch, "finish_writes", side_effect=finish) as finished,
            mock.patch.object(draft, "generate", return_value=draft.Outcome()) as generate,
        ):
            w.look()
            w.pool.shutdown(wait=True)
        finished.assert_called_once()
        generate.assert_called_once()  # at the same look, so the note was whole before it was read


class NotesFromAWrongClock(RoleBoard):
    def test_a_note_dated_days_ahead_is_acted_on_once_it_has_been_unchanged_a_moment(self) -> None:
        index = self.role("Acme", "To draft")
        ahead = time.time() + 3 * 24 * 3600
        os.utime(index, (ahead, ahead))
        w = self.watcher()
        with mock.patch.object(draft, "generate", return_value=draft.Outcome()) as generate:
            w.clock = lambda: 100.0
            w.look()
            w.clock = lambda: 100.0 + watch.SETTLE - 0.5
            w.look()
            generate.assert_not_called()  # it may still be being written
            w.clock = lambda: 100.0 + watch.SETTLE
            w.look()
            w.pool.shutdown(wait=True)
        generate.assert_called_once()

    def test_a_role_dated_ahead_still_has_its_minute_to_be_dragged_back_from_not_applying(self) -> None:
        index = self.role("Acme", '"Not applying"')
        ahead = time.time() + 3 * 24 * 3600
        os.utime(index, (ahead, ahead))
        w = self.watcher()
        for clock, there in (
            (100.0, True),
            (100.0 + watch.ARCHIVE_AFTER - 1, True),
            (100.0 + watch.ARCHIVE_AFTER, False),
        ):
            w.clock = lambda now=clock: now  # type: ignore[misc]  # bound now, not when it is called
            w.look()
            self.assertEqual(index.exists(), there)


class CloudNotes(StubBoard):
    """A note only in the cloud is left unread, logged once and counted in Status.md, then read once downloaded."""

    def card(self, name: str, status: str) -> Path:
        index = self.role(name)
        index.write_text(index.read_text(encoding="utf-8").replace('"Shortlisted"', status), encoding="utf-8")
        os.utime(index, (time.time() - 60, time.time() - 60))
        return index

    def status_note(self) -> str:
        return (self.tracker / "Status.md").read_text(encoding="utf-8")

    def test_a_card_only_in_the_cloud_is_never_read_and_is_logged_once(self) -> None:
        index = self.card("Acme", '"To draft"')
        w = self.watcher()
        with (
            only_in_cloud({index}) as read,
            mock.patch.object(draft, "generate") as generate,
            self.assertLogs("watch", "WARNING") as logs,
        ):
            w.recover()
            self.assertTrue(w.look())  # a skipped note leaves the look clean, so the watcher still shows as alive
            self.assertTrue(w.look())
        generate.assert_not_called()
        self.assertNotIn(index, read)
        self.assertEqual(len(logs.output), 1)
        self.assertIn("leaving Acme/Index.md unread", logs.output[0])
        self.send.assert_not_called()  # not the alert for a note it cannot read

    def test_status_md_says_how_many_notes_are_only_in_the_cloud_until_they_are_downloaded(self) -> None:
        cloud = {self.card("Acme", '"To draft"'), self.card("Bolt", '"Shortlisted"'), self.stub("Card")}
        w = self.watcher()
        with (
            only_in_cloud(cloud),
            mock.patch.object(draft, "generate", return_value=draft.Outcome()),
            self.assertLogs("watch", "INFO"),
        ):
            w.look()
            self.assertIn(
                "- **Only in the cloud:** 3 notes are only in the cloud, so the watcher skips them. Keep the vault "
                "downloaded: Keep Downloaded in Finder, or Always keep on this device in OneDrive.",
                self.status_note(),
            )
            cloud.clear()
            w.look()
            w.pool.shutdown(wait=True)
        self.assertNotIn("Only in the cloud", self.status_note())

    def test_a_card_downloaded_later_is_drafted_once_after_init_is_asked_again(self) -> None:
        index = self.card("Acme", '"To draft"')
        cloud = {index}
        w = self.watcher()
        with (
            only_in_cloud(cloud),
            mock.patch.object(draft, "generate", return_value=draft.Outcome()) as generate,
            mock.patch.object(watch, "init_first", return_value="") as init_first,
            self.assertLogs("watch", "INFO"),
        ):
            w.look()
            cloud.clear()  # downloaded
            asked = init_first.call_count
            w.look()  # it waits one look, so whether init has work is asked first
            generate.assert_not_called()
            w.look()
            self.assertGreater(init_first.call_count, asked)
            w.look()
            w.pool.shutdown(wait=True)
        generate.assert_called_once()
        self.assertIn('status: "Drafting"', index.read_text(encoding="utf-8"))

    def test_a_card_left_in_drafting_only_in_the_cloud_is_queued_again_once_downloaded(self) -> None:
        index = self.card("Acme", '"Drafting"')
        cloud = {index}
        w = self.watcher()
        with (
            only_in_cloud(cloud),
            mock.patch.object(draft, "generate", return_value=draft.Outcome()) as generate,
            mock.patch.object(watch, "init_first", return_value=""),
            self.assertLogs("watch", "INFO"),
        ):
            w.recover()
            w.look()
            cloud.clear()
            self.assertIn('status: "Drafting"', index.read_text(encoding="utf-8"))
            w.look()  # downloaded: it waits one look
            w.look()  # then goes back to To draft, as recover() would have put it
            self.assertIn('status: "To draft"', index.read_text(encoding="utf-8"))
            os.utime(index, (time.time() - 60, time.time() - 60))  # settled
            w.look()
            w.look()
            w.pool.shutdown(wait=True)
        generate.assert_called_once()

    def test_a_card_set_to_drafting_elsewhere_after_the_watcher_started_is_never_drafted_again(self) -> None:
        index = self.card("Acme", '"To draft"')
        cloud = {index}
        w = self.watcher()
        with (
            only_in_cloud(cloud),
            mock.patch.object(draft, "generate") as generate,
            mock.patch.object(watch, "init_first", return_value=""),
            self.assertLogs("watch", "INFO"),
        ):
            w.recover()
            cloud.clear()  # downloaded by a draft you started yourself, which set Drafting
            index.write_text(index.read_text(encoding="utf-8").replace('"To draft"', '"Drafting"'), encoding="utf-8")
            later = w.started + 5
            os.utime(index, (later, later))
            with mock.patch("time.time", return_value=later + 60):
                for _ in range(4):
                    w.look()
        generate.assert_not_called()
        self.assertIn('status: "Drafting"', index.read_text(encoding="utf-8"))

    def test_the_watchers_check_for_init_skips_a_note_sent_to_the_cloud_between_its_stat_and_its_read(self) -> None:
        from rolecrawl import files, rename

        index = self.card("Acme", "Generate")
        with mock.patch.object(files, "read_note", side_effect=files.InCloud("only in the cloud")):
            self.assertEqual(watch.init_first(self.cfg), "")
            self.assertEqual(rename.old_status(index, skip_cloud=True), "")
            with self.assertRaises(files.InCloud):
                rename.old_status(index)

    def test_a_card_you_add_only_in_the_cloud_is_never_read_or_added(self) -> None:
        stub = self.stub("Acme")
        w = self.watcher()
        with only_in_cloud({stub}) as read, self.assertLogs("watch", "WARNING") as logs:
            self.settled(w)
            self.settled(w)
        self.assertIsNone(w.adding)
        self.assertNotIn(stub, read)
        self.assertEqual(len(logs.output), 1)
        self.assertIn("Acme.md", logs.output[0])

    def test_an_edited_draft_only_in_the_cloud_is_not_printed_again(self) -> None:
        self.card("Acme", '"Ready to apply"')
        page = self.roles / "Acme" / "CV.html"
        page.write_text("<p>cv</p>", encoding="utf-8")
        os.utime(page, (time.time() - 60, time.time() - 60))
        w = self.watcher()
        cloud = {page}
        with (
            only_in_cloud(cloud),
            mock.patch.object(draft, "edited", return_value=[page]),
            mock.patch.object(draft, "recheck") as recheck,
        ):
            w.look()
            recheck.assert_not_called()
            cloud.clear()  # downloaded: printed and checked again
            w.look()
        recheck.assert_called_once()
