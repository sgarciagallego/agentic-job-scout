"""Tests for tracker.py: what the board's cards show and how its columns are ordered."""

from __future__ import annotations

import unittest

from rolecrawl import roles, tracker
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
                "note.advert",
                "note.draft_when_added",
            ],
        )

    def test_each_card_field_has_a_display_name_and_pills_dont_repeat_it(self) -> None:
        # A card prints the display name above each value, so the pill holds the value alone.
        for name in tracker.CARD[1:]:
            self.assertIn(name, tracker.COLUMN_NAMES)
        for label in ("Skills: ", "Values: ", "Listing: "):
            self.assertNotIn(label, self.yaml)

    def test_columns_follow_the_order_you_work_through_them(self) -> None:
        order = [ln.strip()[2:].strip('"') for ln in self.board.split("groupOrder:")[1].split("order:")[0].splitlines()]
        self.assertEqual([c for c in order if c], tracker.STATUSES)
        self.assertLess(tracker.STATUSES.index("Generate"), tracker.STATUSES.index("Ready to apply"))

    def test_every_property_a_view_reads_is_one_the_notes_have(self) -> None:
        import re

        used = set(re.findall(r"note\.([a-z_]+)", self.yaml))
        self.assertEqual(used - set(PROPERTIES) - set(roles.STUB_PROPERTIES), set())

    def test_due_is_the_closing_date(self) -> None:
        self.assertIn("note.closes", tracker.FORMULAS["due"])
        self.assertEqual(tracker.PROPERTY_TYPES["closes"], "date")
        # Most adverts give no closing date. The card says so, where an empty field would show a dash.
        self.assertTrue(tracker.FORMULAS["due"].endswith('"None stated")'))


class StubCardsOnTheBoard(unittest.TestCase):
    """The board as decision 0008, section 7, gives it: a To add column whose plus makes a card you add."""

    def setUp(self) -> None:
        self.yaml = tracker.base_yaml("J/Roles")
        self.views = self.yaml.split("\nviews:\n")[1].split("  - type: ")[1:]

    def test_the_three_to_add_statuses_come_first_and_added_is_no_column(self) -> None:
        self.assertEqual(tracker.STATUSES[:4], ["To add", "Adding", "Add failed", "Shortlisted"])
        self.assertNotIn("Added", tracker.STATUSES)
        self.assertEqual(tracker.BEFORE_APPLYING[:3], ["To add", "Adding", "Add failed"])
        self.assertEqual(tracker.DONE, ["Applied", "Rejected", "Not applying", "Interviewing", "Offer"])

    def test_the_base_filter_admits_index_notes_and_stubs_in_the_three_to_add_columns(self) -> None:
        head = self.yaml.split("formulas:")[0]
        self.assertEqual(
            head,
            "filters:\n"
            "  and:\n"
            '    - "file.inFolder(\\"J/Roles\\")"\n'
            "    - or:\n"
            '        - "file.basename == \\"Index\\""\n'
            '        - "note.status == \\"To add\\""\n'
            '        - "note.status == \\"Adding\\""\n'
            '        - "note.status == \\"Add failed\\""\n',
        )
        self.assertNotIn("Added", head)

    def test_every_table_view_shows_index_notes_only(self) -> None:
        tables = [v for v in self.views if v.startswith("table")]
        self.assertEqual(len(tables), 4)
        for view in tables:
            self.assertIn('    filters:\n      and:\n        - "file.basename == \\"Index\\""\n', view)
        self.assertNotIn("filters:", self.views[0])  # the board shows stubs too

    def test_a_card_with_no_company_shows_its_own_title(self) -> None:
        self.assertEqual(
            tracker.FORMULAS["role"],
            'if(note.company, file.asLink(note.company + ", " + note.role), file.asLink(file.basename))',
        )

    def test_the_card_fields_have_names_and_draft_when_added_is_a_checkbox(self) -> None:
        self.assertEqual(tracker.COLUMN_NAMES["note.advert"], "Advert link")
        self.assertEqual(tracker.COLUMN_NAMES["note.draft_when_added"], "Draft when added")
        self.assertEqual(tracker.PROPERTY_TYPES["draft_when_added"], "checkbox")

    def test_the_new_statuses_have_their_colours_in_the_snippet(self) -> None:
        from rolecrawl import files

        css = files.find("templates/job-tracker.css").read_text(encoding="utf-8")
        for line in (
            ".jt-s-to-add { --jt: var(--color-yellow-rgb); }",
            ".jt-s-adding { --jt: var(--color-yellow-rgb); }",
            ".jt-s-add-failed { --jt: var(--color-red-rgb); }",
        ):
            self.assertIn(line, css)


class Command(unittest.TestCase):
    """./rolecrawl tracker names what it writes, and --dry-run lists it without writing."""

    def run_main(self, *argv: str) -> tuple[str, str, list[str]]:
        import contextlib
        import io
        import os
        import tempfile
        from pathlib import Path
        from unittest import mock

        from tests.support import CFG

        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            cfg = CFG | {"vault": tmp, "tracker_dir": Path(tmp, "Job search")}
            with (
                mock.patch.object(tracker, "config", return_value=cfg),
                mock.patch("sys.argv", ["tracker", *argv]),
                mock.patch.dict(
                    os.environ, {"NO_COLOR": "1", "COLUMNS": "500"}
                ),  # a long temporary path stays on one line
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(err),
            ):
                tracker.main()
            written = sorted(str(p.relative_to(tmp)) for p in Path(tmp).rglob("*") if p.is_file())
        return out.getvalue(), err.getvalue(), written

    def test_dry_run_lists_the_files_on_stdout_and_writes_nothing(self) -> None:
        out, err, written = self.run_main("--dry-run")
        self.assertEqual(written, [])
        self.assertEqual(len(out.splitlines()), 3)
        for name in ("Job search tracker.base", "job-tracker.css", "types.json"):
            self.assertIn(name, out)
        self.assertIn("Nothing changed", err)

    def test_each_file_written_is_named_on_stderr(self) -> None:
        out, err, written = self.run_main()
        self.assertEqual(out, "")
        self.assertEqual(len(written), 3)
        for name in ("Job search tracker.base", "job-tracker.css", "types.json"):
            self.assertIn(name, err)
