"""Tests for watch.py: the day you applied, which it writes in the note."""

from __future__ import annotations

import contextlib
import csv
import errno
import io
import os
import re
import shutil
import threading
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    cards,
    draft,
    export,
    files,
    index_note,
    restore,
    roles,
    saved_files,
    vault_files,
    watch,
    yaml_text,
)

from .support import MINUTE, ROLE, Board, ended


class TheDayYouApplied(Board):
    """A card you move to Applied: its empty `applied` gets the day of the move (decision 0043)."""

    def setUp(self) -> None:
        super().setUp()
        self.at(10)
        self.watcher = self.start()

    def at(self, day: int, hour: int = 12, minute: int = 0, second: int = 0) -> None:
        """Set the clock to a time on this day of December 2026."""
        self.now = datetime(2026, 12, day, hour, minute, second).timestamp()

    def ready(self, status: str = "Ready to apply", name: str = ROLE, applied: str = "") -> Path:
        """A role the watcher has seen in this column, with this in `applied`."""
        typed = {"applied": applied} if applied else {}
        index = self.role(status, name, False, False, True, **typed)
        self.wait(6)
        return index

    def applied(self, index: Path) -> str:
        return index_note.Role(index, False, index.read_text(encoding="utf-8")).value("applied")

    @contextlib.contextmanager
    def changed_just_before_the_write(self, index: Path, was: str, now_is: str) -> Iterator[None]:
        """You change a note after the look has read it, and before it is read again to be written."""
        real = saved_files.note_lock

        def lock() -> Any:
            if lock_taken.call_count == 1:
                self.drag(index, "Applied", lambda t: t.replace(was, now_is))
            return real()

        with mock.patch.object(watch, "note_lock", side_effect=lock) as lock_taken:
            yield
        lock_taken.assert_called()

    def test_a_card_moved_on_a_device_where_status_is_a_list_is_dated_too(self) -> None:
        index = self.ready()
        self.drag(index, "\n  - Applied")
        self.wait(70)
        self.assertEqual(self.applied(index), "2026-12-10")
        self.assertRegex(index.read_text(encoding="utf-8"), r"\nstatus: ?\n  - Applied\n")  # and stays as it was

    def test_a_drag_and_an_edit_of_the_status_both_fill_it_in_after_a_minute(self) -> None:
        for typed in ("Applied", '"Applied"'):
            with self.subTest(typed):
                index = self.ready(name=f"Acme, {typed.strip(chr(34))} {len(typed)}")
                self.drag(index, typed)
                before = index.read_text(encoding="utf-8")
                self.wait(MINUTE - 4)
                self.assertEqual(index.read_text(encoding="utf-8"), before)
                self.wait(10)
                after = index.read_text(encoding="utf-8")
                self.assertEqual(after, before.replace("\napplied:\n", "\napplied: 2026-12-10\n"))
        self.alert.assert_not_called()

    def test_it_is_written_as_every_other_date_is_and_read_as_one(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        self.wait(MINUTE + 10)
        text = index.read_text(encoding="utf-8")
        # As publish writes `found`, and as Obsidian's help shows a date: with no quotes round it
        self.assertIn("\napplied: 2026-12-10\n", text)
        self.assertIn("applied: 2026-12-10", index_note.frontmatter_block({"applied": "2026-12-10"}))
        self.assertEqual(yaml_text.frontmatter(text, "applied"), "2026-12-10")
        out = export.Csv().render([index_note.Role(index, False, text)], to_file=False).decode("utf-8")
        [row] = csv.DictReader(io.StringIO(out))
        self.assertEqual(row["applied"], "2026-12-10")

    def test_the_note_is_written_once(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        self.wait(MINUTE + 10)
        written = index.stat().st_mtime_ns
        self.wait(MINUTE * 3)
        self.watcher = self.start()
        self.wait(MINUTE * 2)
        self.assertEqual(index.stat().st_mtime_ns, written)

    def test_a_date_you_typed_is_never_changed(self) -> None:
        def typed(text: str) -> str:
            return text.replace("applied:", "applied: 2026-12-01")

        before, with_the_move = self.ready(name="Before", applied="2026-12-01"), self.ready(name="With the move")
        within, a_word = self.ready(name="Within the minute"), self.ready(name="A word", applied="last week  # by post")
        for index, edit in ((before, str), (with_the_move, typed), (within, str), (a_word, str)):
            self.drag(index, "Applied", edit)
        self.wait(20)
        self.drag(within, "Applied", typed)
        for to in ("Applied", "Ready to apply", "Applied"):
            for index in (before, with_the_move, within, a_word):
                self.drag(index, to)
            self.wait(MINUTE * 2)
            for index in (before, with_the_move, within):
                self.assertEqual(self.applied(index), "2026-12-01")
            self.assertIn("applied: last week  # by post\n", a_word.read_text(encoding="utf-8"))

    def test_words_you_typed_beside_an_empty_date_stay(self) -> None:
        index = self.ready(applied="# ask Sam which day")
        self.drag(index, "Applied")
        self.wait(MINUTE * 2)
        self.assertIn("applied: # ask Sam which day\n", index.read_text(encoding="utf-8"))

    def test_a_note_with_no_such_property_gets_it(self) -> None:
        index = self.ready()
        self.drag(index, "Applied", lambda t: t.replace("applied:\n", ""))
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "2026-12-10")

    def test_a_slip_dragged_back_within_the_minute_gets_none_and_a_later_move_its_own_day(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        self.wait(40)
        self.drag(index, "Ready to apply")
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")
        self.at(12)
        self.look()
        self.drag(index, "Applied")
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "2026-12-12")

    def test_a_second_try_within_the_minute_is_a_move_too(self) -> None:
        index = self.ready()
        for to in ("Applied", "Ready to apply", "Applied"):
            self.drag(index, to)
            self.wait(10)
        self.wait(MINUTE)
        self.assertEqual(self.applied(index), "2026-12-10")

    def test_a_card_already_in_applied_or_with_no_known_status_keeps_an_empty_date(self) -> None:
        there = self.ready("Applied", "Already there")
        unknown = self.ready(name="Not known")
        saved_files.saved(cards.CARDS).unlink()  # as after an update from a version that kept none
        self.drag(unknown, "Applied")
        self.wait(MINUTE * 2)
        self.watcher = self.start()
        self.wait(MINUTE * 2)
        self.assertEqual([self.applied(there), self.applied(unknown)], ["", ""])

    def test_one_that_slips_out_of_applied_and_is_dragged_back_does_too(self) -> None:
        for to in ("Ready to apply", "Not applying"):
            with self.subTest(to):
                index = self.ready("Applied", f"Acme, {to}")
                self.drag(index, to)
                self.wait(30)
                self.drag(index, "Applied")
                self.wait(MINUTE * 2)
                self.assertEqual(self.applied(index), "")

    def back_to_applied(self, index: Path) -> str:
        """Days later the card is moved to Applied again: the date it has then."""
        self.now += 3 * 24 * 3600
        self.look()
        self.drag(index, "Applied")
        self.wait(MINUTE * 2)
        return self.applied(index)

    def test_an_application_that_left_with_no_date_never_gets_the_day_it_came_back(self) -> None:
        for was in ("Applied", "Interviewing", "Offer", "Rejected"):
            with self.subTest(was):
                index = self.ready(was, f"Acme, {was}")
                self.drag(index, "Ready to apply")
                self.wait(MINUTE * 3)
                self.assertEqual(self.back_to_applied(index), "")

    def test_nor_does_one_that_was_archived_and_restored(self) -> None:
        index = self.ready("Applied")
        self.drag(index, "Not applying")
        self.wait(MINUTE * 2)
        self.assertFalse(index.exists())
        restore.restore(self.cfg, ROLE)
        self.wait(6)
        self.assertEqual(self.back_to_applied(index), "")

    def test_a_restored_role_is_dated_only_when_it_is_known_that_you_had_not_applied(self) -> None:
        for known, date_then in ((True, "2026-12-13"), (False, "")):
            with self.subTest(known=known):
                self.at(10)
                index = self.ready(name=f"Acme, {known}")
                self.drag(index, "Not applying")
                self.wait(MINUTE * 2)
                if not known:  # archived by a version that kept nothing of its card
                    saved_files.saved(cards.CARDS).unlink()
                restore.restore(self.cfg, index.parent.name)
                self.wait(6)
                self.assertEqual(self.back_to_applied(index), date_then)

    def test_nor_does_one_whose_mark_alone_says_that_it_was_there(self) -> None:
        def lost(_: Path) -> None:
            saved_files.saved(cards.CARDS).unlink()

        def from_before_this_version(index: Path) -> None:
            table = saved_files.load_state(cards.CARDS, {})
            for what in ("applied", "sent", "undated"):
                del table[index.parent.name][what]
            saved_files.save_state(cards.CARDS, table)

        def lost_and_moved_by_rolecrawl(index: Path) -> None:
            lost(index)
            self.assertTrue(draft.set_status(index, "Shortlisted", only_from="Ready to apply"))

        for known in (lost, from_before_this_version, lost_and_moved_by_rolecrawl):
            for sent, date_then in ((True, ""), (False, "2026-12-13")):
                with self.subTest(known.__name__, sent=sent):
                    self.at(10)
                    index = self.ready("Applied" if sent else "Shortlisted", f"Acme, {known.__name__} {sent}")
                    self.drag(index, "Ready to apply")
                    self.wait(6)
                    known(index)
                    self.watcher = self.start()
                    self.wait(6)
                    self.assertEqual(self.back_to_applied(index), date_then)

    def test_nor_does_one_from_before_this_version_that_came_back_while_the_watcher_was_off(self) -> None:
        index = self.ready("Applied")
        self.drag(index, "Ready to apply")
        self.wait(6)
        table = saved_files.load_state(cards.CARDS, {})
        del table[index.parent.name]["undated"]
        saved_files.save_state(cards.CARDS, table)
        self.at(13)
        self.drag(index, "Applied")
        self.watcher = self.start()
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")

    def test_nor_does_one_whose_date_you_cleared_before_you_moved_it_back(self) -> None:
        for cleared_in, date_then in (("Applied", ""), ("Ready to apply", "2026-12-13")):
            with self.subTest(cleared_in):
                self.at(10)
                index = self.ready(name=f"Acme, {cleared_in}")
                self.drag(index, "Applied")
                self.wait(MINUTE * 2)
                for to in ("Applied", "Ready to apply"):
                    self.drag(index, to)
                    self.wait(10)
                    if to == cleared_in:
                        self.drag(index, to, lambda t: t.replace("applied: 2026-12-10", "applied:"))
                        self.wait(10)
                self.assertEqual(self.applied(index), "")
                self.assertEqual(self.back_to_applied(index), date_then)

    def test_nor_does_one_that_rolecrawl_moved_on_for_a_draft(self) -> None:
        index = self.ready("Applied")
        for was, new in (("Applied", "Drafting"), ("Drafting", "Ready to apply")):
            self.assertTrue(draft.set_status(index, new, only_from=was))
        self.wait(MINUTE)
        self.assertEqual(self.back_to_applied(index), "")

    def test_a_day_that_waits_is_forgotten_when_rolecrawl_moves_the_card_on(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        self.wait(10)
        self.assertTrue(draft.set_status(index, "Drafting", only_from="Applied"))
        self.assertTrue(draft.set_status(index, "Ready to apply", only_from="Drafting"))
        self.wait(6)
        card = cards.known(ROLE)
        assert card is not None
        self.assertEqual((card.applied, card.undated), ("", False))

    def test_nor_does_one_whose_date_the_disk_refused_until_it_left(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        with self.refused(index, errno.EACCES, False), self.assertLogs("watch", "WARNING"):
            self.wait(MINUTE * 5)
        self.drag(index, "Ready to apply")
        self.wait(MINUTE)
        self.assertEqual(self.back_to_applied(index), "")

    def test_a_new_role_with_the_name_of_an_archived_one_that_left_so_is_dated(self) -> None:
        index = self.ready("Applied")
        self.drag(index, "Not applying")
        self.wait(MINUTE * 2)
        self.assertEqual(self.ready(), index)
        self.assertEqual(self.back_to_applied(index), "2026-12-13")

    def test_nor_does_one_that_rolecrawl_moved_on_before_the_watcher_saw_it_in_applied(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        for was, new in (("Applied", "Drafting"), ("Drafting", "Ready to apply")):  # ./rolecrawl draft
            self.assertTrue(draft.set_status(index, new, only_from=was))
        self.wait(MINUTE)
        self.assertEqual(self.back_to_applied(index), "")

    def cannot_be_saved(self) -> Any:
        """cards.json takes no writes, as on a full disk."""
        return mock.patch.object(
            saved_files, "update_state", side_effect=OSError(errno.ENOSPC, "No space left on device")
        )

    def test_nor_does_one_that_left_while_nothing_could_be_saved(self) -> None:
        def you(index: Path, to: str) -> None:
            self.drag(index, to)
            self.wait(10)

        def rolecrawl(index: Path, to: str) -> None:
            self.assertTrue(draft.set_status(index, to, only_from="Applied"))
            self.wait(10)

        for what, was, saved, not_saved in (
            ("it left", "Applied", (), ((you, "Ready to apply"),)),
            ("rolecrawl moved it on", "Applied", (), ((rolecrawl, "Ready to apply"),)),
            ("it came and left", "Ready to apply", (), ((you, "Applied"), (you, "Ready to apply"))),
            ("it had left before", "Applied", ((you, "Ready to apply"),), ((you, "Shortlisted"),)),
        ):
            with self.subTest(what):
                self.at(10)
                index = self.ready(was, f"Acme, {what}")
                for move, to in saved:
                    move(index, to)
                with self.cannot_be_saved():
                    for move, to in not_saved:
                        move(index, to)
                self.wait(MINUTE)
                self.assertEqual(self.back_to_applied(index), "")

    def test_one_that_was_never_there_or_had_slipped_while_nothing_could_be_saved_is_dated(self) -> None:
        for slip in (False, True):
            with self.subTest(slip=slip):
                self.at(10)
                index = self.ready("Shortlisted", f"Acme, {slip}")
                if slip:
                    self.drag(index, "Applied")
                    self.wait(10)
                with self.cannot_be_saved():
                    self.drag(index, "Ready to apply")
                    self.wait(10)
                self.wait(10)
                self.assertEqual(self.back_to_applied(index), "2026-12-13")

    def test_one_that_left_with_its_date_is_dated_again_once_you_clear_that(self) -> None:
        def archived(index: Path) -> None:
            self.drag(index, "Not applying")
            self.wait(MINUTE * 2)
            saved_files.saved(cards.CARDS).unlink()
            restore.restore(self.cfg, index.parent.name)

        def not_saved(index: Path) -> None:
            with self.cannot_be_saved():
                self.drag(index, "Applied", lambda t: t.replace("Maps save lives", "I was a nurse"))
                self.wait(10)
                self.drag(index, "Ready to apply")
                self.wait(10)

        for leaves in (archived, not_saved):
            with self.subTest(leaves.__name__):
                self.at(10)
                index = self.ready("Applied", f"Acme, {leaves.__name__}", applied="2026-12-01")
                leaves(index)
                self.wait(10)
                self.drag(index, "Ready to apply", lambda t: t.replace("applied: 2026-12-01", "applied:"))
                self.wait(10)
                self.assertEqual(self.back_to_applied(index), "2026-12-13")

    def test_what_may_be_old_stays_so_whatever_else_could_not_be_saved(self) -> None:
        note = "---\nstatus: Applied\napplied:\n---\n"
        with self.cannot_be_saved():
            cards.told(ROLE, "Applied", note)
            cards.settled(ROLE)
        self.assertTrue(cards.was_there_undated(ROLE, note, lambda: False))

    def test_a_card_that_rolecrawl_moves_out_of_applied_needs_no_mark_to_be_known_as_left_undated(self) -> None:
        note = "---\nstatus: Drafting\napplied:\n---\n"
        for was in ("Applied", "Ready to apply"):
            with self.subTest(was):
                cards.told(was, "Drafting", note, was=was)
                self.assertEqual(cards.was_there_undated(was, note, lambda: False), was == "Applied")
                self.assertTrue(cards.was_there_undated(was, note, lambda: True))

    def test_a_day_is_not_written_from_a_file_that_is_out_of_date(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        self.wait(10)
        with self.cannot_be_saved():
            self.drag(index, "Applied", lambda t: t.replace("Maps save lives", "I was a nurse"))
            self.wait(MINUTE * 2)
            self.assertEqual(self.applied(index), "")
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")

    def test_a_date_written_while_nothing_could_be_saved_stays_cleared_once_you_clear_it(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        self.wait(MINUTE - 4)
        with self.cannot_be_saved():
            self.wait(10)
            self.assertEqual(self.applied(index), "2026-12-10")
        self.drag(index, "Applied", lambda t: t.replace("applied: 2026-12-10", "applied:"))
        self.wait(MINUTE * 2)
        self.drag(index, "Ready to apply")
        self.wait(10)
        self.assertEqual(self.back_to_applied(index), "")

    def test_nor_is_a_date_you_clear_at_once_written_again_when_that_it_was_could_not_be_saved(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        real, busy = saved_files.update_state, [saved_files.StateBusyError("busy")]

        def once_it_is_there(name: str, change: Any, default: Any) -> Any:
            if name == cards.CARDS and busy and self.applied(index):
                raise busy.pop()
            return real(name, change, default)

        with mock.patch.object(saved_files, "update_state", side_effect=once_it_is_there):
            while busy and self.now < datetime(2026, 12, 10, 12, 5).timestamp():
                self.wait(2)
        self.assertEqual((busy, self.applied(index)), ([], "2026-12-10"))
        self.drag(index, "Applied", lambda t: t.replace("applied: 2026-12-10", "applied:"))
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")

    def rename(self, index: Path, name: str) -> Path:
        """You give a role's folder another name."""
        return index.parent.rename(index.parent.with_name(name)) / index.name

    def test_a_role_whose_folder_you_renamed_is_still_known_as_left_undated(self) -> None:
        for what, renamed_while in (("saved", contextlib.nullcontext()), ("not saved", self.cannot_be_saved())):
            with self.subTest(what):
                self.at(10)
                index = self.ready("Applied", f"Acme, {what}")
                self.drag(index, "Ready to apply")
                self.wait(10)
                index = self.rename(index, f"Bolt, {what}")
                with renamed_while:
                    self.wait(6)
                self.wait(6)
                self.assertEqual(self.back_to_applied(index), "")
                shutil.rmtree(index.parent)  # another with the same advert would be taken for it

    def test_nor_is_what_was_not_saved_of_it_forgotten_when_its_new_name_is_not_either(self) -> None:
        for looks in (0, 6):  # at its new name before it can be saved again
            with self.subTest(looks=looks):
                self.at(10)
                index = self.ready(name=f"Acme, {looks}")
                with self.cannot_be_saved():
                    self.drag(index, "Applied")
                    self.wait(MINUTE * 2)
                    self.drag(index, "Ready to apply")
                    self.wait(10)
                    index = self.rename(index, f"Bolt, {looks}")
                    self.wait(looks)
                self.wait(6)
                self.assertEqual(self.back_to_applied(index), "")
                shutil.rmtree(index.parent)

    def test_nor_is_what_it_did_under_its_new_name_before_that_could_be_saved(self) -> None:
        index = self.ready()
        with self.cannot_be_saved():
            index = self.rename(index, "Bolt, Engineer")
            self.wait(6)
            self.drag(index, "Applied")
            self.wait(MINUTE * 2)
            self.drag(index, "Ready to apply")
            self.wait(10)
        self.wait(6)
        self.assertEqual(self.back_to_applied(index), "")

    def test_nor_is_it_when_only_the_new_name_could_not_be_saved(self) -> None:
        index = self.ready("Applied")
        self.drag(index, "Ready to apply")
        self.wait(10)
        index = self.rename(index, "Bolt, Engineer")
        real, busy = saved_files.update_state, [saved_files.StateBusyError("busy")]

        def once(name: str, change: Any, default: Any) -> Any:
            if name == cards.CARDS and busy:
                raise busy.pop()
            return real(name, change, default)

        with mock.patch.object(saved_files, "update_state", side_effect=once):
            self.wait(6)
        self.assertEqual(busy, [])
        self.assertEqual(self.back_to_applied(index), "")

    def test_a_role_you_rename_within_its_minute_gets_the_day_of_the_move(self) -> None:
        for a_new_day in (False, True):
            with self.subTest(a_new_day=a_new_day):
                self.at(10, 23, 59, 20)
                index = self.ready(name=f"Acme, {a_new_day}")
                self.drag(index, "Applied")
                self.wait(20)
                index = self.rename(index, f"Bolt, {a_new_day}")
                self.dated(index, 0)  # Obsidian changes the links in it, so a sync may still be at work on the note
                if a_new_day:
                    self.watcher.pruned = None
                self.wait(MINUTE + 10)
                self.assertEqual(self.applied(index), "2026-12-10")
                shutil.rmtree(index.parent)  # or the next one, with the same advert, would be taken for it
                saved_files.saved(cards.CARDS).unlink()

    def test_two_roles_of_one_name_in_archive_each_keep_their_own_past(self) -> None:
        old = self.ready("Applied")
        self.drag(old, "Not applying")
        self.wait(MINUTE * 2)
        new = self.ready()
        self.drag(new, "Not applying")
        self.wait(MINUTE * 2)
        [later] = [d.name for d in roles.archive_dir(self.cfg).iterdir() if d.name != ROLE]
        for name, date_then in ((ROLE, ""), (later, "2026-12-13")):
            with self.subTest(name):
                self.at(10, 18)
                index = restore.restore(self.cfg, name) / old.name
                self.wait(6)
                self.assertEqual(self.back_to_applied(index), date_then)

    def test_a_restored_role_is_not_taken_for_a_later_one_of_its_name_that_you_deleted(self) -> None:
        index = self.ready("Applied")
        self.drag(index, "Not applying")
        self.wait(MINUTE * 2)
        self.role("Ready to apply", ROLE, False, False, True, advert="https://jobs.example.com/acme/2")
        self.wait(6)
        shutil.rmtree(index.parent)
        restore.restore(self.cfg, ROLE)
        self.wait(6)
        self.assertEqual(self.back_to_applied(index), "")

    def test_a_new_role_has_no_past_even_when_that_could_not_be_saved(self) -> None:
        saved = contextlib.nullcontext
        for what, older, newer in (
            ("of the new one", saved, self.cannot_be_saved),
            ("of the old one", self.cannot_be_saved, saved),
        ):
            with self.subTest(what):
                self.at(10)
                index = self.ready("Applied", f"Acme, {what}")
                with older():
                    self.drag(index, "Not applying")
                    self.wait(MINUTE * 2)
                with newer():
                    self.ready(name=index.parent.name)
                self.wait(6)
                self.assertEqual(self.back_to_applied(index), "2026-12-13")

    def test_a_slip_into_applied_or_a_later_column_is_no_application(self) -> None:
        for to in ("Applied", "Interviewing", "Offer", "Rejected"):
            with self.subTest(to):
                self.at(10)
                index = self.ready(name=f"Acme, {to}")
                self.drag(index, to)
                self.wait(30)
                self.drag(index, "Ready to apply")
                self.wait(MINUTE * 3)
                self.assertEqual(self.back_to_applied(index), "2026-12-13")

    def test_a_later_column_gives_none_and_neither_does_a_move_from_there_to_applied(self) -> None:
        for to in ("Interviewing", "Offer", "Rejected"):
            with self.subTest(to):
                index = self.ready(name=f"Acme, {to}")
                for status in (to, "Applied"):
                    self.drag(index, status)
                    self.wait(MINUTE * 2)
                    self.assertEqual(self.applied(index), "")

    def test_one_that_moves_on_from_applied_within_the_minute_gets_none(self) -> None:
        index = self.ready()
        for status in ("Applied", "Interviewing"):
            self.drag(index, status)
            self.wait(30)
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")

    def test_the_date_stays_when_the_card_moves_back_and_stays_cleared_once_you_clear_it(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        self.wait(MINUTE * 2)
        self.drag(index, "Ready to apply")
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "2026-12-10")
        self.drag(index, "Applied")
        self.wait(MINUTE * 2)
        self.drag(index, "Applied", lambda t: t.replace("applied: 2026-12-10", "applied:"))
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")

    def test_a_date_you_typed_within_the_minute_and_cleared_later_is_not_filled_in(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        self.wait(10)
        self.drag(index, "Applied", lambda t: t.replace("\napplied:", "\napplied: 2026-12-01"))
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "2026-12-01")
        self.drag(index, "Applied", lambda t: t.replace("applied: 2026-12-01", "applied:"))
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")

    def test_a_move_just_before_midnight_has_that_day(self) -> None:
        index = self.ready()
        self.at(10, 23, 59, 40)
        self.look()
        self.drag(index, "Applied")
        self.wait(MINUTE + 10)
        self.assertEqual(self.applied(index), "2026-12-10")

    def test_with_the_watcher_off_it_is_the_day_the_note_was_last_saved(self) -> None:
        index = self.ready()
        self.drag(index, "Ready to apply", self.a_date("interview: with Ana"))  # no date, so its changes are seen
        self.wait(6)
        self.at(14)
        self.drag(index, "Applied")  # or a sync tool brings it on the 20th, and keeps this time
        self.at(20)
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertEqual(self.applied(index), "2026-12-14")

    def a_date(self, said: str) -> Callable[[str], str]:
        """You, or a plugin, write a date in a property that is not rolecrawl's."""
        return lambda text: re.sub(r"(\n(modified|interview):.*)?\napplied:", f"\n{said}\napplied:", text)

    def test_with_the_watcher_off_a_note_with_a_date_of_your_own_gets_none(self) -> None:
        # Nobody can tell when that was written: a plugin may do so with the move, and you days after it
        for was, then in (
            ("", "interview: 2026-12-30"),
            ("", "interview: 14:30"),
            ("interview: 2026-12-29", "interview: 2026-12-30"),
            ("modified: 2026-12-10T12:00", "modified: 2026-12-16T12:00"),
        ):
            with self.subTest(was=was, then=then):
                self.at(10)
                self.watcher = self.start()
                index = self.ready(name=f"Acme, {len(was)} {len(then)}")
                if was:
                    self.drag(index, "Ready to apply", self.a_date(was))
                    self.wait(6)
                self.at(14)
                self.drag(index, "Applied")
                self.at(16)
                self.drag(index, "Applied", self.a_date(then))
                self.at(17)
                self.watcher = self.start()
                self.wait(MINUTE * 3)
                self.assertEqual(self.applied(index), "")

    def test_a_date_that_a_plugin_writes_at_each_save_stops_none_while_the_watcher_runs(self) -> None:
        index = self.ready()
        self.drag(index, "Ready to apply", self.a_date("modified: 2026-12-10T12:00"))
        self.wait(6)
        self.at(14)
        self.look()
        self.drag(index, "Applied", self.a_date("modified: 2026-12-14T12:00"))
        self.wait(MINUTE + 10)
        self.assertEqual(self.applied(index), "2026-12-14")

    def test_with_the_watcher_off_a_note_that_was_saved_again_since_gets_none(self) -> None:
        def you(index: Path) -> None:
            self.drag(index, "Applied", lambda t: t.replace("Maps save lives", "I was a nurse"))

        def rolecrawl(index: Path) -> None:  # a run, for an advert that has changed
            vault_files.change_field(index, "advert_changed", "2026-12-16")

        def a_property_of_yours(index: Path) -> None:
            self.drag(index, "Applied", lambda t: t.replace("\napplied:", "\nrecruiter: Ana\napplied:"))

        for saves in (you, rolecrawl, a_property_of_yours):
            with self.subTest(saves.__name__):
                self.at(10)
                self.watcher = self.start()
                index = self.ready(name=f"Acme, {saves.__name__}")
                self.at(14)
                self.drag(index, "Applied")
                self.at(16)
                saves(index)
                self.at(20)
                self.watcher = self.start()
                self.wait(MINUTE * 3)
                self.assertEqual(self.applied(index), "")

    def test_nor_does_one_that_a_sync_tool_brings_days_later_with_other_changes(self) -> None:
        index = self.ready()
        self.at(14)
        self.look()
        self.drag(index, "Applied", lambda t: t.replace("Maps save lives", "I was a nurse"))
        self.dated(index, -2 * 24 * 3600)
        self.wait(MINUTE * 3)
        self.assertEqual(self.applied(index), "")

    def test_a_move_that_a_sync_tool_brings_late_waits_its_minute_from_then(self) -> None:
        def typed(text: str) -> str:
            return text.replace("applied:", "applied: 2026-12-08")

        for what, edit, to, date_then in (
            ("nothing more comes", None, "", "2026-12-10"),
            ("a drag back is on its way", str, "Ready to apply", ""),
            ("a date is on its way", typed, "Applied", "2026-12-08"),
        ):
            with self.subTest(what):
                self.at(10, 12)
                index = self.ready(name=f"Acme, {what}")
                self.at(10, 13)
                self.look()
                self.drag(index, "Applied")
                self.dated(index, -1800)
                self.wait(MINUTE - 4)
                self.assertEqual(self.applied(index), "")
                if edit:
                    self.drag(index, to, edit)
                    self.dated(index, -1700)
                self.wait(MINUTE)
                self.assertEqual(self.applied(index), date_then)

    def test_a_second_late_move_waits_a_minute_of_its_own(self) -> None:
        index = self.ready()
        self.at(10, 13)
        self.look()
        for to in ("Applied", "Ready to apply", "Applied"):
            self.drag(index, to)
            self.dated(index, -1800)
            self.wait(26)
        self.wait(MINUTE - 30)
        self.assertEqual(self.applied(index), "")
        self.wait(10)
        self.assertEqual(self.applied(index), "2026-12-10")

    def test_a_note_from_a_device_whose_clock_is_ahead_has_today_at_the_latest(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        self.dated(index, 5 * 24 * 3600)
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "2026-12-10")

    def test_an_old_copy_that_a_sync_tool_brings_late_is_no_move(self) -> None:
        index = self.ready()
        self.at(12)
        self.drag(index, "Ready to apply")
        self.wait(6)
        self.drag(index, "Applied")
        self.dated(index, -24 * 3600)
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")

    def test_words_typed_with_the_move_or_in_the_minute_after_it_are_kept(self) -> None:
        index = self.ready()
        self.drag(index, "Applied", lambda t: t.replace("I met their designer.", "Sent through their site."))
        self.wait(40)
        self.drag(index, "Applied", lambda t: t.replace("Maps save lives", "I was a nurse"))
        self.wait(40)
        self.assertEqual(self.applied(index), "")  # you may still be typing
        self.wait(30)
        self.assertEqual(self.applied(index), "2026-12-10")
        text = index.read_text(encoding="utf-8")
        self.assertIn("Sent through their site.", text)
        self.assertIn("I was a nurse", text)

    def test_what_you_change_in_the_moment_before_the_write_wins(self) -> None:
        for what, was, now_is, date_then in (
            ("a date", "applied:", "applied: 2026-12-09", "2026-12-09"),
            ("a move", "status: Applied", "status: Interviewing", ""),
            ("a word", "Maps save lives", "I was a nurse", "2026-12-10"),
        ):
            with self.subTest(what):
                index = self.ready(name=f"Acme, {what}")
                self.drag(index, "Applied")
                with self.changed_just_before_the_write(index, was, now_is):
                    self.wait(MINUTE + 4)
                self.assertIn(now_is, index.read_text(encoding="utf-8"))
                self.assertEqual(self.applied(index), date_then)

    def test_a_watcher_restarted_within_the_minute_goes_on_with_the_day_of_the_move(self) -> None:
        soon, days_later = self.ready(name="Soon"), self.ready(name="Days later")
        for index in (soon, days_later):
            self.drag(index, "Applied")
        self.wait(20)
        self.watcher = self.start()
        self.wait(MINUTE - 10)
        self.assertEqual(self.applied(soon), "")  # it waits a minute of its own
        self.drag(days_later, "Applied", lambda t: t.replace("Maps save lives", "I was a nurse"))
        self.wait(20)
        self.assertEqual([self.applied(soon), self.applied(days_later)], ["2026-12-10", ""])
        self.at(13)
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertEqual(self.applied(days_later), "2026-12-10")

    def test_a_disk_that_refuses_the_write_leaves_the_note_whole_and_is_tried_again(self) -> None:
        for error, emptied in ((errno.EACCES, False), (errno.ENOSPC, True)):
            with self.subTest(os.strerror(error)):
                self.at(10)
                index = self.ready(name=f"Acme, {error}")
                self.drag(index, "Applied")
                self.wait(MINUTE - 4)
                before, tries = index.read_text(encoding="utf-8"), self.refused(index, error, emptied)
                with tries as write, self.assertLogs("watch", "WARNING") as logs:
                    self.wait(MINUTE * 4)
                    self.assertEqual(index.read_text(encoding="utf-8"), before)
                    mine = [c for c in write.call_args_list if c.args[0] == index]
                self.assertIn(len(mine), (3, 4))  # about once a minute, never at each look
                self.assertEqual(len(logs.output), 1)
                self.assertIn(f"cannot fill in the day you applied for Acme, {error} yet; trying again", logs.output[0])
                self.at(11)
                self.wait(MINUTE + 10)
                self.assertEqual(self.applied(index), "2026-12-10")
        self.alert.assert_not_called()

    @contextlib.contextmanager
    def refused(self, index: Path, error: int, emptied: bool) -> Iterator[mock.Mock]:
        """The disk refuses to write this note, before anything in it is touched or once it is `emptied`."""
        real = files.write_text

        def write(path: Path, text: str, flush: bool = False) -> None:
            if path != index:
                return real(path, text, flush=flush)
            if emptied:
                path.write_text("", encoding="utf-8")
            raise OSError(error, os.strerror(error))

        with mock.patch.object(files, "write_text", side_effect=write) as refusing:
            yield refusing

    def test_a_later_refusal_is_logged_again(self) -> None:
        index = self.ready()
        for _ in range(2):
            self.drag(index, "Applied")
            with self.refused(index, errno.EACCES, False), self.assertLogs("watch", "WARNING") as logs:
                self.wait(MINUTE * 3)
            self.assertEqual(len(logs.output), 1)
            self.drag(index, "Applied", lambda t: t.replace("applied:", "applied: 2026-12-01"))
            self.wait(10)
            self.drag(index, "Ready to apply")
            self.wait(10)
            self.drag(index, "Ready to apply", lambda t: t.replace("applied: 2026-12-01", "applied:"))
            self.wait(10)

    def test_a_status_that_rolecrawl_sets_is_no_move_of_yours(self) -> None:
        index = self.ready()
        self.assertTrue(draft.set_status(index, "Applied", only_from="Ready to apply"))
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")

    def test_a_card_moved_during_its_draft_is_dated_once_that_has_ended(self) -> None:
        index = self.ready("Drafting")
        ends = threading.Event()
        self.watcher.drafting[ROLE] = self.watcher.pool.submit(ended(ends))
        self.drag(index, "Applied")
        for _ in range(60):
            self.now += watch.POLL
            self.assertTrue(self.watcher.look())
        self.assertEqual(self.applied(index), "")
        ends.set()
        self.wait(MINUTE + 10)
        self.assertEqual(self.applied(index), "2026-12-10")

    def test_a_disk_that_takes_neither_the_note_nor_what_is_kept_loses_no_date(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        self.wait(MINUTE - 4)
        with self.cannot_be_saved(), self.refused(index, errno.ENOSPC, True), self.assertLogs("watch", "WARNING"):
            self.wait(MINUTE * 3)
        self.assertEqual(self.applied(index), "")
        self.at(11)
        self.wait(MINUTE + 10)
        self.assertEqual(self.applied(index), "2026-12-10")

    def test_a_stop_just_after_the_date_is_written_writes_it_no_second_time_and_the_next_move_is_yours(self) -> None:
        for moved, cleared in ((True, False), (False, False), (False, True)):
            with self.subTest(moved=moved, cleared=cleared):
                self.at(10)
                self.watcher = self.start()
                index = self.ready(name=f"Acme, {moved} {cleared}")
                self.drag(index, "Applied")
                with (
                    mock.patch.object(cards, "told", side_effect=KeyboardInterrupt),
                    self.assertRaises(KeyboardInterrupt),
                ):
                    self.wait(MINUTE * 2)
                self.assertEqual(self.applied(index), "2026-12-10")
                written = index.stat().st_mtime_ns
                self.now += 5
                self.watcher = self.start()
                self.wait(MINUTE * 2)
                self.assertEqual(index.stat().st_mtime_ns, written)
                if moved:
                    self.claude.reset_mock()
                    self.drag(index, "To add")
                    self.wait(MINUTE + 10)
                    self.claude.assert_called_once()
                if cleared:
                    self.drag(index, "Applied", lambda t: t.replace("applied: 2026-12-10", "applied:"))
                    self.wait(MINUTE * 2)
                    self.assertEqual(self.applied(index), "")

    def test_a_card_moved_the_moment_its_date_is_there_is_still_your_move(self) -> None:
        index = self.ready()
        self.drag(index, "Applied")
        for _ in range(40):
            if not self.applied(index):
                self.wait(2)
        self.now += 1
        self.drag(index, "To add")
        self.wait(MINUTE + 10)
        self.claude.assert_called_once()

    def kept(self, index: Path, **values: Any) -> None:
        """Change what cards.json has of a card."""
        table = saved_files.load_state(cards.CARDS, {})
        table[index.parent.name] |= values
        saved_files.save_state(cards.CARDS, table)

    def test_a_day_kept_by_a_clock_that_was_ahead_is_never_written(self) -> None:
        index = self.ready()
        self.at(10, 23)
        self.look()
        self.now += 2 * 3600  # this computer's clock is wrong: for it the move is on the 11th
        self.drag(index, "Applied")
        self.wait(10)
        self.now -= 2 * 3600
        self.watcher = self.start()
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")
        self.at(11, 0, 30)
        self.wait(MINUTE * 2)
        self.assertEqual(self.applied(index), "")

    def test_a_move_after_the_clock_was_put_right_has_its_own_day(self) -> None:
        index = self.ready("Draft failed")
        self.now += 5 * 24 * 3600
        self.assertTrue(draft.set_status(index, "Ready to apply", only_from="Draft failed"))
        self.wait(10)
        self.now -= 5 * 24 * 3600
        self.wait(6)
        self.drag(index, "Applied")
        self.wait(MINUTE + 10)
        self.assertEqual(self.applied(index), "2026-12-10")

    def test_a_card_that_came_by_a_clock_that_was_ahead_has_not_slipped(self) -> None:
        index = self.ready("Applied")
        self.kept(index, sent=self.now + 5 * 24 * 3600)
        self.drag(index, "Ready to apply")
        self.wait(MINUTE)
        self.assertEqual(self.back_to_applied(index), "")

    def test_what_is_kept_of_a_card_is_read_back_as_it_was(self) -> None:
        self.at(10)
        card = cards.Card(
            status="Applied", saved=self.now, rest="ab", back=cards.Back("Ready to apply", self.now, cards.TAKE),
            applied="2026-12-10", sent=self.now - 5, undated=True,
        )  # fmt: skip
        cards.keep(ROLE, card)
        self.assertEqual(cards.known(ROLE), card)

    def test_a_damaged_day_in_cards_json_stops_nothing(self) -> None:
        for damaged in ("soon", 5, ["2026-12-10"]):
            with self.subTest(damaged):
                index = self.ready(name=f"Acme, {damaged}")
                self.drag(index, "Applied")
                self.wait(10)
                kept = saved_files.load_state(cards.CARDS, {})
                kept[index.parent.name]["applied"] = damaged
                saved_files.save_state(cards.CARDS, kept)
                self.wait(MINUTE * 2)
                self.assertEqual(self.applied(index), "")
