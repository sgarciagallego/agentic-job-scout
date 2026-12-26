"""Tests for changes.py: spotting adverts edited since they were seen."""

from __future__ import annotations

import unittest
from typing import Any

from rolecrawl import changes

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
