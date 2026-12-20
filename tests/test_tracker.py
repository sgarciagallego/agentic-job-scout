"""Tests for tracker.py: what the board's cards show and how its columns are ordered."""

from __future__ import annotations

import unittest

from rolecrawl import tracker
from rolecrawl.publish import PROPERTIES


class Board(unittest.TestCase):
    def setUp(self) -> None:
        self.yaml = tracker.base_yaml("J/Roles")
        self.board = self.yaml.split("  - type: kanban")[1].split("  - type: table")[0]

    def test_a_card_shows_only_what_decides_the_next_move(self) -> None:
        shown = [ln.strip()[2:] for ln in self.board.split("order:")[1].splitlines() if ln.strip().startswith("- ")]
        self.assertEqual(
            shown,
            [
                "formula.role",
                "formula.skills_pill",
                "formula.values_pill",
                "note.location",
                "formula.listing_pill",
                "formula.due",
                "formula.pay",
            ],
        )

    def test_pills_carry_their_own_label_because_cards_show_no_property_names(self) -> None:
        for label in ("Skills: ", "Values: ", "Listing: "):
            self.assertIn(label, self.yaml)

    def test_columns_follow_the_order_you_work_through_them(self) -> None:
        order = [ln.strip()[2:].strip('"') for ln in self.board.split("groupOrder:")[1].split("order:")[0].splitlines()]
        self.assertEqual([c for c in order if c], tracker.STATUSES)
        self.assertLess(tracker.STATUSES.index("Generate"), tracker.STATUSES.index("Ready to apply"))

    def test_every_property_a_view_reads_is_one_the_notes_have(self) -> None:
        import re

        used = set(re.findall(r"note\.([a-z_]+)", self.yaml))
        self.assertEqual(used - set(PROPERTIES), set())

    def test_due_is_the_closing_date(self) -> None:
        self.assertIn("note.closes", tracker.FORMULAS["due"])
        self.assertEqual(tracker.PROPERTY_TYPES["closes"], "date")
