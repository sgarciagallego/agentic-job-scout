"""Tests for tracker.py: what the board's cards show and how its columns are ordered."""

from __future__ import annotations

import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

from rolecrawl import files, roles, tracker
from rolecrawl.publish import PROPERTIES

from .support import CFG


def as_obsidian_saves(base: str) -> str:
    """A base file as Obsidian 1.15.1 wrote it back from ours: unquoted, and with no `note.` on a lone property."""
    out = []
    for line in base.splitlines():
        lead, quoted, rest = line.partition('"')
        plain = lead + json.loads(quoted + rest) if quoted else line
        out.append(re.sub(r"^(\s+- |\s+(?:- )?property: )note\.(\w+)$", r"\1\2", plain))
    return "\n".join(out) + "\n"


def with_earlier_labels(base: str) -> str:
    """A base file of ours with the three labels it had before they changed."""
    for column, now, before in (
        ("formula.listing_pill", "Advert", "Listing"),
        ("formula.due", "Closes", "Due"),
        ("formula.advert_link", "Advert link", "Advert"),
    ):
        assert f'  {column}:\n    displayName: "{now}"\n' in base, column
        base = base.replace(f'  {column}:\n    displayName: "{now}"\n', f'  {column}:\n    displayName: "{before}"\n')
    return base


class Labels(unittest.TestCase):
    """The labels decision 0009 chose, and how a base file made before them gets them."""

    def test_one_label_for_each_thing(self) -> None:
        labels = tracker.COLUMN_NAMES
        self.assertEqual(labels["formula.advert_link"], "Advert link")
        self.assertEqual(labels["formula.due"], "Closes")
        self.assertEqual([c for c, label in labels.items() if label == "Advert"], ["formula.listing_pill"])
        self.assertNotIn("Listing", labels.values())

    def test_a_base_with_the_earlier_labels_gets_only_the_new_ones(self) -> None:
        ours = tracker.base_for(CFG)
        for form in (str, as_obsidian_saves):
            with self.subTest(form.__name__):
                before = form(with_earlier_labels(ours))
                self.assertTrue(tracker.same_views(tracker.relabelled(before), CFG))
        self.assertEqual(tracker.relabelled(ours), ours)

    def test_a_base_with_the_earlier_pay_column_gets_the_one_that_shows_a_day_rate(self) -> None:
        ours = tracker.base_for(CFG)
        for form in (str, as_obsidian_saves):
            with self.subTest(form.__name__):
                before = form(
                    ours.replace(tracker.q(tracker.pay_formula("£")), tracker.q(tracker.earlier_pay_formula("£")))
                )
                self.assertNotIn("note.pay_advertised, note", before)
                self.assertTrue(tracker.same_views(tracker.relabelled(before), CFG))

    def test_only_the_tracker_command_and_init_ever_write_the_base(self) -> None:
        writers = {
            p.stem
            for p in (files.ROOT / "src" / "rolecrawl").glob("*.py")
            if re.search(r"tracker\.(write|relabelled|showing|base_for)\(", p.read_text(encoding="utf-8"))
        }
        self.assertEqual(writers, {"init", "rename"})  # rename.py is init's step for the statuses

    def test_a_column_of_your_own_after_one_of_ours_keeps_its_label(self) -> None:
        for key in ("note.pay-day", "note.Pay day", '"note.pay: day"', "formula.mine"):
            with self.subTest(key):
                mine = f'properties:\n  formula.due:\n    width: 90\n  {key}:\n    displayName: "Due"\n'
                self.assertEqual(tracker.relabelled(mine), mine)

    def test_your_own_label_views_and_columns_stay_as_they_are(self) -> None:
        mine = with_earlier_labels(tracker.base_for(CFG)).replace('displayName: "Due"', 'displayName: "Deadline"')
        mine += '  - type: table\n    name: "Mine"\n    order:\n      - formula.due\n'
        changed = [
            (a, b) for a, b in zip(mine.splitlines(), tracker.relabelled(mine).splitlines(), strict=True) if a != b
        ]
        self.assertEqual(
            changed,
            [
                ('    displayName: "Listing"', '    displayName: "Advert"'),
                ('    displayName: "Advert"', '    displayName: "Advert link"'),
            ],
        )


class OneBoard(unittest.TestCase):
    """The board is Tracker.base, or its earlier name until you rename it, and never both (decision 0018)."""

    def setUp(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        folder = root / "🧭 Projects (new)" / "Role Hunt"
        folder.mkdir(parents=True)
        self.cfg = CFG | {
            "vault": str(root),
            "tracker_dir": folder,
            "roles_folder": "🧭 Projects (new)/Role Hunt/Roles",
        }
        self.new, self.old = folder / tracker.BASE, folder / tracker.EARLIER_BASE

    def boards(self) -> list[str]:
        return sorted(p.name for p in self.cfg["tracker_dir"].glob("*.base"))

    def test_a_new_board_is_called_tracker(self) -> None:
        tracker.write(self.cfg)
        self.assertEqual(self.boards(), ["Tracker.base"])

    def test_a_board_under_its_earlier_name_is_written_there_with_no_second(self) -> None:
        self.old.write_text("old views\n", encoding="utf-8")
        tracker.write(self.cfg)
        self.assertEqual(self.boards(), ["Job search tracker.base"])
        self.assertEqual(self.old.read_text(encoding="utf-8"), tracker.base_for(self.cfg))

    def test_once_you_rename_it_the_new_name_is_used_with_no_second(self) -> None:
        self.old.write_text("old views\n", encoding="utf-8")
        self.old.rename(self.new)
        tracker.write(self.cfg)
        self.assertEqual(self.boards(), ["Tracker.base"])

    def test_with_both_the_new_one_is_the_board_and_the_other_is_named_and_kept(self) -> None:
        self.old.write_text("mine\n", encoding="utf-8")
        self.new.write_text("", encoding="utf-8")
        tracker.write(self.cfg)
        self.assertEqual(self.old.read_text(encoding="utf-8"), "mine\n")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            tracker.say_unused(self.cfg)
        self.assertIn("Job search tracker.base is not used", " ".join(err.getvalue().split()))

    def test_views_obsidian_saved_again_are_the_same_and_a_changed_one_is_not(self) -> None:
        ours = tracker.base_for(self.cfg)
        saved = as_obsidian_saves(ours)
        self.assertNotEqual(saved, ours)
        self.assertIn("      property: status\n", saved)
        self.assertIn('    - file.inFolder("🧭 Projects (new)/Role Hunt/Roles")\n', saved)
        self.assertTrue(tracker.same_views(ours, self.cfg))
        self.assertTrue(tracker.same_views(saved, self.cfg))
        self.assertFalse(tracker.same_views(saved.replace("name: Pipeline", "name: My board"), self.cfg))
        self.assertFalse(tracker.same_views(saved.replace("      - To add\n", ""), self.cfg))
        self.assertFalse(tracker.same_views(saved + "    limit: 5\n", self.cfg))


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
        self.assertLess(tracker.STATUSES.index("To draft"), tracker.STATUSES.index("Ready to apply"))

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
    """The board has a To add column whose plus makes a card you add."""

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

    def test_it_says_when_the_board_showed_another_folder(self) -> None:
        old = tracker.base_for(CFG | {"roles_folder": "Old/Roles"})
        for argv in ((), ("--dry-run",)):
            with self.subTest(argv):
                self.assertIn(
                    "The board shows the roles in Old/Roles", " ".join(self.run_main(*argv, base=old)[1].split())
                )
        self.assertNotIn("The board shows", self.run_main(base=tracker.base_for(CFG))[1])

    def test_a_damaged_types_file_is_named_and_nothing_is_written(self) -> None:
        import tempfile
        from pathlib import Path

        for damaged in ("", '{"types": {"mine"', "[]", '{"types": 3}', '"\\ud8'):
            with self.subTest(damaged), tempfile.TemporaryDirectory() as tmp:
                types_file = Path(tmp, ".obsidian", "types.json")
                types_file.parent.mkdir()
                types_file.write_text(damaged, encoding="utf-8")
                cfg = CFG | {"vault": tmp, "tracker_dir": Path(tmp, "Job search")}
                with self.assertRaises(SystemExit) as stop:
                    tracker.write(cfg)
                self.assertIn(str(types_file), str(stop.exception.code))
                self.assertEqual([p for p in Path(tmp).rglob("*") if p.is_file()], [types_file])
                self.assertEqual(types_file.read_text(encoding="utf-8"), damaged)

    def run_main(self, *argv: str, base: str = "") -> tuple[str, str, list[str]]:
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
            if base:
                cfg["tracker_dir"].mkdir()
                (cfg["tracker_dir"] / "Tracker.base").write_text(base, encoding="utf-8")
            with (
                mock.patch.object(tracker, "config", return_value=cfg),
                mock.patch("sys.argv", ["tracker", *argv]),
                mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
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
        for name in ("Tracker.base", "job-tracker.css", "types.json"):
            self.assertIn(name, out)
        self.assertIn("Nothing changed", err)

    def test_each_file_written_is_named_on_stderr(self) -> None:
        out, err, written = self.run_main()
        self.assertEqual(out, "")
        self.assertEqual(len(written), 3)
        for name in ("Tracker.base", "job-tracker.css", "types.json"):
            self.assertIn(name, err)
