"""Tests for changes.py: spotting adverts edited since they were seen."""

from __future__ import annotations

import unittest
from typing import Any

from agentic_job_scout import changes

from .support import listing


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
