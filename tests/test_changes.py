"""Tests for changes.py: spotting adverts edited since they were seen."""

from __future__ import annotations

import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import changes, listings, roles

from .support import listing, own_state_folder


class EditDetection(unittest.TestCase):
    def test_first_sight_records_without_flagging(self) -> None:
        fps: dict[str, Any] = {}
        self.assertEqual(changes.flag_edited([listing()], {"https://example.com/1"}, fps), [])
        self.assertIn("https://example.com/1", fps)

    def test_changed_text_is_flagged(self) -> None:
        fps: dict[str, Any] = {}
        changes.flag_edited([listing()], {"https://example.com/1"}, fps)
        edited = changes.flag_edited([listing(text="Now £80k, React.")], {"https://example.com/1"}, fps)
        self.assertEqual(len(edited), 1)

    def test_duplicate_copies_in_one_run_are_not_an_edit(self) -> None:
        fps: dict[str, Any] = {}
        seen = {"https://example.com/1"}
        changes.flag_edited([listing(), listing(text="Other copy")], seen, fps)
        self.assertEqual(changes.flag_edited([listing(text="Other copy"), listing()], seen, fps), [])

    def test_every_copy_of_an_edited_advert_is_flagged(self) -> None:
        fps: dict[str, Any] = {}
        seen = {"https://example.com/1"}
        changes.flag_edited([listing()], seen, fps)
        copies = [listing(text="New text"), listing(co="Acme Ltd", text="New text, from a feed")]
        self.assertEqual(len(changes.flag_edited(copies, seen, fps)), 1)
        self.assertTrue(all(j.get("edited") for j in copies))

    def test_empty_text_is_not_an_edit(self) -> None:
        fps: dict[str, Any] = {}
        seen = {"https://example.com/1"}
        changes.flag_edited([listing()], seen, fps)
        self.assertEqual(changes.flag_edited([listing(text="")], seen, fps), [])


class AnotherReading(unittest.TestCase):
    """An advert whose reader now gives a part of it in another way, on the first day of the version that does."""

    URL = "https://example.com/1"

    def setUp(self) -> None:
        self.fps: dict[str, Any] = {}
        changes.flag_edited([self.read("100000.0 USD")], {self.URL}, self.fps)
        self.fps["tracked:Acme"] = self.fps[self.URL]

    def read(self, pay: str, before: str = "") -> dict[str, Any]:
        now = listings.job("acme", "Acme", "Dev", "London", "", self.URL, pay, text="React.")
        return listings.once_read(now, pay=before) if before else now

    def tracked(self, job: dict[str, Any]) -> list[str]:
        """The roles whose note is given the day of a change, with this advert there today."""
        note = (Path("Acme"), f"---\nadvert: {self.URL}\n---\n")
        with (
            mock.patch.object(roles, "read_notes", return_value=[note]),
            mock.patch.object(roles, "name_of", return_value="Acme"),
            mock.patch.object(changes, "change_field"),
        ):
            return changes.mark_tracked({}, [job], self.fps)

    def test_the_same_advert_is_not_edited_and_is_known_by_its_new_reading_from_then_on(self) -> None:
        now = self.read("100000 USD per year", before="100000.0 USD")
        self.assertEqual((changes.flag_edited([now], {self.URL}, self.fps), self.tracked(now)), ([], []))
        self.assertEqual({fp["fp"] for fp in self.fps.values()}, {listings.fingerprint(now)})

    def test_an_edit_on_that_very_day_is_one(self) -> None:
        edited = self.read("120000 USD per year", before="120000.0 USD")
        self.assertEqual(
            (changes.flag_edited([edited], {self.URL}, self.fps), self.tracked(edited)), ([edited], ["Acme"])
        )


class SavingFingerprints(unittest.TestCase):
    """A run holds its fingerprints for minutes; saving them keeps what another process stored meanwhile."""

    def test_saving_applies_only_this_runs_changes_to_the_file_as_it_is_now(self) -> None:
        import copy

        from rolecrawl.saved_files import load_state, update_state

        own_state_folder(self)
        update_state("fingerprints.json", lambda _: {"a": {"fp": "1"}, "tracked:Old": {"fp": "g"}}, {})
        fps = changes.load()
        loaded = copy.deepcopy(fps)
        # Meanwhile another process stores a new advert and changes one this run leaves alone.
        update_state("fingerprints.json", lambda now: now | {"a": {"fp": "9"}, "c": {"fp": "3"}}, {})
        fps["b"] = {"fp": "2"}
        fps["tracked:New"] = fps.pop("tracked:Old")  # a rename, as migrate makes
        changes.save(fps, loaded)
        self.assertEqual(
            load_state("fingerprints.json", {}),
            {"a": {"fp": "9"}, "b": {"fp": "2"}, "c": {"fp": "3"}, "tracked:New": {"fp": "g"}},
        )
