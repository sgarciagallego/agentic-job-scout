"""Tests for undo.py: a card that you may not have moved yourself, which loses nothing."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from unittest import mock

from rolecrawl import cards, draft, files, saved_files, watch

from .support import DRAFTED, MINUTE, ROLE, WANTED, Board


class WhenItIsNotCertain(Board):
    """Every way a card can look moved back without anyone moving it, or without rolecrawl knowing what came before."""

    def before_this_version(self) -> None:
        """Nothing is known of any card, as in a home that an earlier version wrote."""
        saved_files.saved(cards.CARDS).unlink()

    def test_the_first_look_after_an_update_takes_nothing_away(self) -> None:
        index = self.role("Ready to apply")
        self.before_this_version()
        self.drag(index, "Shortlisted")
        self.wait(MINUTE * 2)
        self.assert_nothing_went(index)
        self.assertNotIn("moved", self.log_of(index))

    def test_a_role_already_at_to_add_after_an_update_goes_to_shortlisted_and_says_why(self) -> None:
        index = self.role("To add")
        self.before_this_version()
        self.wait(MINUTE + 10)
        self.assertEqual(self.status(index), "Shortlisted")
        self.assert_nothing_went(index)
        self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))
        self.alert.assert_called_once()

    def test_a_move_made_while_the_watcher_was_off_keeps_the_documents_and_researches_again(self) -> None:
        shortlisted, to_add = self.role("Ready to apply"), self.role("Ready to apply", "Bolt, Engineer")
        self.wait(6)
        self.now += 3600  # the watcher is off, and the cards could be in Applied for most of it
        self.drag(shortlisted, "Shortlisted")
        self.drag(to_add, "To add")
        self.now += 10
        self.watcher = self.start()
        self.wait(MINUTE + 20)
        self.assert_no_documents_went(shortlisted, to_add)
        self.assertIn("could have been in Applied", self.log_of(shortlisted))
        self.assertEqual(self.status(to_add), "Shortlisted")
        self.assertEqual(self.in_bin("Bolt, Engineer"), {"Research": self.researched})
        self.claude.assert_called_once()

    def assert_no_documents_went(self, *indexes: Path) -> None:
        for index in indexes:
            self.assertEqual(self.documents(index), DRAFTED)
            self.assertNotIn("CV and cover letter", self.in_bin(index.parent.name))

    def test_a_move_seen_long_after_it_was_made_keeps_the_documents(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")  # on a phone with no signal
        text, moved = index.read_text(encoding="utf-8"), self.now
        self.drag(index, "Ready to apply")
        self.dated(index, -1)  # the watcher's copy, which has not changed yet
        self.wait(1800)
        files.write_text(index, text)
        os.utime(index, (moved, moved))
        self.wait(MINUTE + 10)
        self.assert_no_documents_went(index)

    def test_a_computer_that_slept_did_not_see_where_the_card_went(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.now += 8 * 3600
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assert_no_documents_went(index)

    def test_a_watcher_started_again_a_moment_later_still_sees_the_move(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        watch.beat(False, self.now)
        self.drag(index, "Shortlisted")
        self.now += 20
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_watcher_stopped_during_the_minute_does_it_after_it_starts_again(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(20)
        watch.beat(False, self.now)
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_one_that_stayed_off_after_that_keeps_the_documents(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(20)
        watch.beat(False, self.now)
        self.now += 7200
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assert_no_documents_went(index)

    def test_an_old_copy_that_arrives_late_takes_nothing_away(self) -> None:
        for old in ("Shortlisted", "To add"):
            with self.subTest(old):
                index = self.role(old, f"Acme, {old}")
                text, when = index.read_text(encoding="utf-8"), index.stat().st_mtime
                self.drag(index, "Ready to apply")
                self.wait(6)
                files.write_text(index, text)
                os.utime(index, (when, when))  # a sync tool keeps the time it was saved
                self.wait(MINUTE + 10)
                self.assert_no_documents_went(index)
                self.assertIn(WANTED, self.note(index, self.prepared))
                self.assertEqual(self.status(index), "Shortlisted" if old == "Shortlisted" else "Ready to apply")
        self.claude.assert_not_called()

    def test_a_copy_edited_on_a_device_that_was_behind_takes_nothing_away(self) -> None:
        for to in ("Shortlisted", "To add"):
            with self.subTest(to):
                index = self.role("Ready to apply", f"Acme, {to}")
                self.moved_back(index, to, lambda t: t.replace("Maps save lives", "Written on a phone that was behind"))
                self.assert_nothing_went(index)
                self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))
                self.assertIn("Written on a phone", index.read_text(encoding="utf-8"))
                self.assertEqual(self.status(index), "Shortlisted" if to == "Shortlisted" else "Ready to apply")

    def test_a_plugin_that_keeps_a_property_of_its_own_does_not_make_it_uncertain(self) -> None:
        index = self.role("Ready to apply")
        self.moved_back(index, "Shortlisted", lambda t: t.replace("status:", "updated: 2026-12-23T10:00\nstatus:", 1))
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_tag_or_a_property_of_yours_changed_on_a_device_that_was_behind_keeps_the_documents(self) -> None:
        for name, edit in (
            ("a tag", lambda t: t.replace("status:", "tags:\n  - favourite\nstatus:", 1)),
            ("a new property", lambda t: t.replace("status:", "recruiter: Sam\nstatus:", 1)),
            ("a changed one", lambda t: t.replace("stars: 3", "stars: 4")),
            ("a list", lambda t: t.replace("  - Ana", "  - Ana\n  - Li")),
            ("one taken away", lambda t: t.replace("stars: 3\n", "")),
        ):
            with self.subTest(name):
                index = self.role("Ready to apply", f"Acme, {name}")
                text = index.read_text(encoding="utf-8").replace("status:", "stars: 3\nknows:\n  - Ana\nstatus:", 1)
                files.write_text(index, text)
                self.dated(index, -600)
                self.moved_back(index, "Shortlisted", edit)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.in_bin(index.parent.name), {})
                self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))

    def test_a_clock_that_was_ahead_leaves_no_card_uncertain_until_that_time_comes(self) -> None:
        index = self.role("Draft failed")
        self.now += 5 * 3600  # this computer's clock is wrong, and rolecrawl sets a status by it
        draft.set_status(index, "Ready to apply", only_from="Draft failed")
        self.wait(10)
        self.now -= 5 * 3600
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_after_a_clock_that_was_ahead_the_advice_in_the_log_works(self) -> None:
        index = self.role("Ready to apply")
        self.now += 5 * 3600
        draft.set_status(index, "Draft failed", only_from="Ready to apply")
        self.now -= 5 * 3600
        self.drag(index, "Shortlisted")  # before any look at the board with the clock put right
        self.wait(MINUTE + 10)
        self.assert_no_documents_went(index)
        self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))
        self.drag(index, "Ready to apply")
        self.wait(10)
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_an_old_copy_takes_nothing_away_after_a_clock_that_was_ahead(self) -> None:
        for name, saved in (("a right time", 0.0), ("a time ahead", 5 * 3600.0)):
            with self.subTest(name):
                index = self.role("Shortlisted", f"Acme, {name}")
                text, when = index.read_text(encoding="utf-8"), self.now + saved
                self.now += 5 * 3600 + 60
                draft.set_status(index, "Ready to apply", only_from="Shortlisted")
                self.wait(10)
                self.now -= 5 * 3600
                self.wait(6)
                files.write_text(index, text)
                os.utime(index, (when, when))
                self.wait(MINUTE * 3)
                self.assert_no_documents_went(index)

    def test_a_status_half_typed_is_no_column_and_forgets_nothing(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        for typed in ("Short", ""):
            self.drag(index, typed)
            self.wait(MINUTE * 2)
        self.assert_nothing_went(index)
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_note_read_in_the_moment_it_is_written_forgets_nothing(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        text, when = index.read_text(encoding="utf-8"), index.stat().st_mtime
        index.write_bytes(b"")
        os.utime(index, (when, when))
        self.look()
        files.write_text(index, text)
        os.utime(index, (when, when))
        self.moved_back(index, "Shortlisted")
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_role_whose_folder_you_renamed_is_still_known(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        new = index.parent.with_name("Acme, the good one") / index.name
        index.parent.rename(new.parent)
        files.write_text(new, new.read_text(encoding="utf-8").replace(f"/{ROLE}/", f"/{new.parent.name}/"))
        self.dated(new, 0)
        self.moved_back(new, "Shortlisted")
        self.assertEqual(self.in_bin(new.parent.name), {"CV and cover letter": DRAFTED})
        self.assertIsNone(cards.known(ROLE))

    def test_one_that_shares_its_advert_with_a_role_that_is_there_is_another(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        copy = index.parent.with_name("Acme, a copy")
        shutil.copytree(index.parent, copy)
        self.wait(6)
        self.assertIsNotNone(cards.known(ROLE))
        self.assertIsNotNone(cards.known(copy.name))

    def test_a_time_ahead_of_the_clock_is_not_trusted_for_the_documents(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.dated(index, 3 * 24 * 3600)
        self.wait(MINUTE * 2)
        self.assert_no_documents_went(index)

    def test_what_is_kept_about_the_cards_can_be_lost_or_damaged(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        for damage in ("{", '["a list"]', f'{{"{ROLE}": {{"status": 3}}}}', f'{{"{ROLE}": "Ready to apply"}}'):
            with self.subTest(damage):
                saved_files.saved(cards.CARDS).write_text(damage, encoding="utf-8")
                self.watcher = self.start()
                self.drag(index, "Shortlisted")
                self.wait(MINUTE + 10)
                self.assert_nothing_went(index)
                self.drag(index, "Ready to apply")

    def test_what_happened_is_logged_once_when_that_it_did_cannot_be_saved(self) -> None:
        for name, taken in (("binned", True), ("kept", False)):
            with self.subTest(name):
                index = self.role("Ready to apply", f"Acme, {name}", applied="" if taken else "2026-12-10")
                self.wait(6)
                self.drag(index, "Shortlisted")
                self.wait(20)
                before = self.log_of(index).count("\n")
                with mock.patch.object(saved_files, "update_state", side_effect=OSError(28, "No space left on device")):
                    self.wait(MINUTE * 3)
                self.wait(MINUTE * 3)
                self.assertEqual(self.documents(index), [] if taken else DRAFTED)
                self.assertEqual(self.log_of(index).count("\n"), before + 1)

    def test_a_status_it_set_and_could_not_save_is_no_move_of_yours(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        with mock.patch.object(saved_files, "update_state", side_effect=OSError(28, "No space left on device")):
            draft.set_status(index, "Shortlisted", only_from="Ready to apply")
            self.wait(10)
        self.wait(MINUTE * 2)
        self.assert_nothing_went(index)

    def test_a_state_folder_that_takes_no_writes_stops_no_card(self) -> None:
        index, other = self.role("Ready to apply"), self.role("Not applying", "Bolt, Engineer")
        with mock.patch.object(saved_files, "update_state", side_effect=saved_files.StateBusyError("busy")):
            self.wait(MINUTE + 10)
        self.assertFalse(other.exists())
        self.assert_nothing_went(index)
        self.alert.assert_not_called()

    def test_a_file_that_cannot_be_saved_is_logged_once_until_it_can_be_again(self) -> None:
        cards_there = [self.role("Ready to apply", f"{name}, Engineer") for name in ("Acme", "Bolt", "Core")]
        self.wait(6)
        full = mock.patch.object(saved_files, "update_state", side_effect=OSError(28, "No space left on device"))
        for to in ("Draft failed", "Ready to apply"):  # there is room in between, so the second time is said too
            with self.subTest(to), self.assertLogs("cards", "INFO") as said:
                with full:
                    for index in cards_there:
                        self.drag(index, to)
                        self.wait(10)
                    cards.told("Dale, Engineer", to, "")
                self.wait(10)
            [line] = [r.getMessage() for r in said.records]
            self.assertIn("cards.json could not be saved", line)
            self.assertIn("No space left on device", line)

    def test_a_save_with_nothing_to_change_does_not_say_that_there_is_room_again(self) -> None:
        cards.told("Acme", "Shortlisted", "")
        with self.assertLogs("cards", "INFO") as said:
            for _ in range(3):
                with mock.patch.object(saved_files, "save_state", side_effect=OSError(28, "No space left on device")):
                    cards.told("Bolt", "Shortlisted", "")
                    cards.settled("Acme")
        self.assertEqual(len(said.records), 1)
