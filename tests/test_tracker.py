"""Tests for tracker.py: what the board's cards show and how its columns are ordered."""

from __future__ import annotations

import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import files, names, roles, saved_files, tracker
from rolecrawl.export import COLUMNS
from rolecrawl.index_note import PROPERTIES

from .support import CFG, own_state_folder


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


def views_of_5_5_0(cfg: dict[str, Any] = CFG) -> str:
    """The base file version 5.5.0 wrote, for the folder these settings keep the roles in."""
    text = (files.ROOT / "tests" / "pinned" / "base-5.5.0.base").read_text(encoding="utf-8")
    return tracker.showing(text, cfg)


class Labels(unittest.TestCase):
    """The labels decision 0009 chose, and how a base file made before them gets them."""

    def test_one_label_for_each_thing(self) -> None:
        labels = tracker.COLUMN_NAMES
        self.assertEqual(labels["formula.advert_link"], "Advert link")
        self.assertEqual(labels["note.motivation"], labels["formula.motivation"])
        self.assertNotIn("Listing", labels.values())

    def test_a_base_with_the_earlier_labels_gets_only_the_new_ones(self) -> None:
        ours = views_of_5_5_0()
        for form in (str, as_obsidian_saves):
            with self.subTest(form.__name__):
                before = form(with_earlier_labels(ours))
                self.assertEqual(tracker.views_digest(before), tracker.views_digest(ours))
                self.assertNotIn("Listing", tracker.relabelled(before))
                self.assertNotIn("Due", tracker.relabelled(before))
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
        # rename.py is init's step for the statuses, and the demo writes one in its own new folder.
        self.assertEqual(writers, {"init", "rename", "demo"})

    def test_a_column_of_your_own_after_one_of_ours_keeps_its_label(self) -> None:
        for key in ("note.pay-day", "note.Pay day", '"note.pay: day"', "formula.mine"):
            with self.subTest(key):
                mine = f'properties:\n  formula.due:\n    width: 90\n  {key}:\n    displayName: "Due"\n'
                self.assertEqual(tracker.relabelled(mine), mine)

    def test_your_own_label_views_and_columns_stay_as_they_are(self) -> None:
        mine = with_earlier_labels(views_of_5_5_0()).replace('displayName: "Due"', 'displayName: "Deadline"')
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
                "formula.fit",
                "note.location",
                "formula.pay_card",
                "note.advert",
                "formula.motivation",
                "note.draft_when_added",
            ],
        )

    def test_the_rows_a_card_may_leave_out_come_last_so_no_gap_opens_between_two_others(self) -> None:
        self.assertEqual(tracker.CARD[-2:], list(LEFT_OUT_WHEN_EMPTY))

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

    def test_the_pay_comes_first_then_a_closed_advert_a_closing_date_or_a_change_only_when_there_is_one(self) -> None:
        shown = tracker.FORMULAS["pay_card"]
        self.assertTrue(shown.startswith('if(note.listing == "Closed" || note.closes || note.advert_changed, html('))
        self.assertIn(f'html(escapeHTML(formula.pay.toString()) + " · " + {tracker.NOTICE})', shown)
        self.assertTrue(shown.endswith(", formula.pay)"))  # for most roles, the pay and nothing else
        self.assertNotIn("None stated", self.yaml)
        self.assertNotIn('"Open"', self.yaml)
        self.assertEqual(tracker.PROPERTY_TYPES["closes"], "date")

    def test_pay_in_the_adverts_words_is_never_read_as_html(self) -> None:
        self.assertIn("escapeHTML(formula.pay.toString())", tracker.FORMULAS["pay_card"])

    def test_a_motivation_is_shown_as_plain_text_and_only_a_shortlisted_card_asks_for_one(self) -> None:
        self.assertEqual(
            tracker.FORMULAS["motivation"],
            'if(note.motivation, note.motivation, if(note.status == "Shortlisted", '
            'html("<span class=\'jt-pill jt-check\'>Add motivation</span>"), ""))',
        )

    def test_a_motivation_can_be_typed_in_the_open_roles_table(self) -> None:
        table = self.yaml.split('name: "Open roles"')[1].split("  - type:")[0]
        self.assertIn("      - note.motivation\n", table)  # the property: a formula's cell cannot be edited

    def test_a_status_can_be_changed_in_the_two_tables_you_act_in(self) -> None:
        # A formula's cell opens the formula to edit, for a click and for Enter alike, so neither has the pill too.
        for name in ("Open roles", "Applied"):
            with self.subTest(name):
                table = self.yaml.split(f'name: "{name}"')[1].split("  - type:")[0]
                columns = re.findall(r"^      - (\S+)$", table.split("    order:\n")[1].split("    sort:")[0], re.M)
                self.assertEqual(columns[:2], ["formula.role", "note.status"])
                self.assertNotIn("formula.status_pill", columns)
        self.assertEqual(tracker.COLUMN_NAMES["note.status"], "Status (edit)")

    def test_every_status_is_in_a_table_where_it_can_be_changed(self) -> None:
        # Open roles leaves out DONE and Applied leaves out BEFORE_APPLYING, so a role is always in one of them.
        self.assertEqual(sorted(tracker.DONE + tracker.BEFORE_APPLYING), sorted(tracker.STATUSES))

    def test_no_table_has_more_than_seven_columns(self) -> None:
        for table in self.yaml.split("  - type: table")[1:]:
            columns = [x for x in table.split("    order:\n")[1].split("    sort:")[0].splitlines() if x.strip()]
            with self.subTest(table.splitlines()[1]):
                self.assertLessEqual(len(columns), 7)

    def test_nothing_on_the_board_reads_a_property_new_notes_do_not_have(self) -> None:
        for key in set(COLUMNS) - set(PROPERTIES):
            self.assertNotRegex(self.yaml, rf"note\.{key}\b")
        self.assertNotIn("Follow up", self.yaml)


class EarlierViews(unittest.TestCase):
    """A board an earlier version wrote is told from one you changed, so yours is never rewritten by default."""

    def test_the_two_boards_5_0_0_to_5_5_0_shipped_are_known_and_a_change_to_either_is_yours(self) -> None:
        # Made by each tag's own code. 5.0.0 to 5.1.2 wrote one file and 5.2.0 to 5.5.0 the other, to the byte, so
        # versions within each group cannot be told apart. Only labels and the pay column differ between the two.
        for version in ("5.0.0", "5.5.0"):
            text = (files.ROOT / "tests" / "pinned" / f"base-{version}.base").read_text(encoding="utf-8")
            for form in (text, as_obsidian_saves(text)):
                with self.subTest(version, saved=form != text):
                    self.assertTrue(tracker.views_are_earlier(form, CFG))
                    self.assertTrue(tracker.has_follow_up(form))
                    self.assertFalse(tracker.views_are_earlier(form.replace("Follow up", "Chase"), CFG))
        self.assertFalse(tracker.has_follow_up(tracker.base_for(CFG)))

    def test_the_board_5_12_0_to_5_14_0_shipped_is_known_and_a_change_to_it_is_yours(self) -> None:
        text = (files.ROOT / "tests" / "pinned" / "base-5.14.0.base").read_text(encoding="utf-8")
        for form in (text, as_obsidian_saves(text)):
            with self.subTest(saved=form != text):
                self.assertTrue(tracker.views_are_earlier(form, CFG))
                self.assertFalse(tracker.views_are_earlier(form.replace("Open roles", "Mine"), CFG))

    def test_an_earlier_versions_board_is_known_in_any_folder_currency_or_form(self) -> None:
        text = views_of_5_5_0()
        pay = tracker.q(tracker.pay_formula("£"))
        self.assertIn(pay, text)
        for form in (
            text,
            as_obsidian_saves(text),
            with_earlier_labels(text),
            text.replace(pay, tracker.q(tracker.pay_formula("$"))),
            text.replace(pay, tracker.q(tracker.earlier_pay_formula("£"))),
            tracker.showing(text, CFG | {"roles_folder": "Elsewhere/Roles"}),
        ):
            self.assertTrue(tracker.views_are_earlier(form, CFG))

    def test_a_board_you_changed_or_todays_is_not_an_earlier_one(self) -> None:
        text = views_of_5_5_0()
        for mine in (
            text.replace("Pipeline", "My board"),
            text.replace('"Closes"', '"Deadline"'),
            text + "    limit: 5\n",
            "my own views\n",
            "",
            tracker.base_for(CFG),
        ):
            self.assertFalse(tracker.views_are_earlier(mine, CFG))

    def test_the_list_of_shipped_views_holds_todays(self) -> None:
        self.assertIn(
            tracker.views_digest(tracker.base_for(CFG)),
            tracker.SHIPPED_VIEWS,
            "The views changed: add their views_digest to SHIPPED_VIEWS in tracker.py, and keep the earlier ones",
        )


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
        self.assertEqual(len(tables), 3)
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
            ".jt-s-to-add { --jt: var(--color-yellow); }",
            ".jt-s-adding { --jt: var(--color-yellow); }",
            ".jt-s-add-failed { --jt: var(--color-red); }",
        ):
            self.assertIn(line, css)


# The rows a role's card leaves out while they are empty, in the order of the card: tracker.CARD ends with them.
LEFT_OUT_WHEN_EMPTY = ("formula.motivation", "note.draft_when_added")

# Obsidian 1.16.2's own colours, from the app.css it ships: the variables the snippet names, then the text and the
# backgrounds a badge can be on. Its table rows keep their background under the pointer. On a phone or a tablet the
# light theme's text and the dark theme's backgrounds are darker.
LIGHT: dict[str, Any] = {
    "red": "#e93147",
    "orange": "#ec7500",
    "yellow": "#e0ac00",
    "green": "#08b94e",
    "cyan": "#00bfbc",
    "blue": "#086ddd",
    "purple": "#7852ee",
    "base-60": "#707070",
    "text": "#222222",  # --color-base-100
    "backgrounds": ["#ffffff", "#fafafa", "#f6f6f6"],  # --color-base-00, -10 and -20
    "accents": ["#8a5cf5", "#9b73f7"],  # --color-accent, and --color-accent-1 for selected text
    "selected": 0.20,  # how much of the accent --text-selection lays over the badge
}
DARK: dict[str, Any] = {
    "red": "#fb464c",
    "orange": "#e9973f",
    "yellow": "#e0de71",
    "green": "#44cf6e",
    "cyan": "#53dfdd",
    "blue": "#027aff",
    "purple": "#a882ff",
    "base-60": "#999999",
    "text": "#dadada",
    "backgrounds": ["#1c1c1c", "#232323", "#282828"],
    "accents": ["#8a5cf5", "#8a5cf5"],
    "selected": 0.33,
}
OBSIDIAN = {
    "light": LIGHT,
    "light, on a phone": LIGHT | {"text": "#000000"},
    "dark": DARK,
    "dark, on a phone": DARK | {"backgrounds": ["#000000", "#111111", "#1e1e1e"]},
}
SELECTED_CELL = 0.10  # how much of the accent --table-selection lays over a table's selected cell
Colour = tuple[float, ...]


def rgb(written: str) -> Colour:
    """A colour written as #rrggbb, as its three numbers."""
    return tuple(int(written[at : at + 2], 16) for at in (1, 3, 5))


def mixed(top: Colour, under: Colour, share: float) -> Colour:
    """`share` of one colour over another, as a browser lays a see-through colour, or color-mix in srgb, does."""
    return tuple(share * a + (1 - share) * b for a, b in zip(top, under, strict=True))


def contrast(one: Colour, other: Colour) -> float:
    """The contrast ratio of two colours, by WCAG 2.2's definitions of contrast ratio and relative luminance."""

    def luminance(colour: Colour) -> float:
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in colour))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    darker, lighter = sorted((luminance(one), luminance(other)))
    return (lighter + 0.05) / (darker + 0.05)


class BadgeColours(unittest.TestCase):
    """The words on each badge are easy to read in Obsidian's own light and dark themes."""

    def setUp(self) -> None:
        self.css = files.find("templates/job-tracker.css").read_text(encoding="utf-8")
        every = [
            (" ".join(m[1].split()), dict(re.findall(r"([\w-]+):\s*([^;]+);", m[2])))
            for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", self.css, flags=re.S))
        ]
        self.rules = [rule for rule in every if not rule[0].startswith((".callout", ".rolecrawl-index"))]
        self.for_notes = [rule for rule in every if rule not in self.rules]

    def test_the_words_on_every_badge_have_a_contrast_of_at_least_4_5(self) -> None:
        pill = dict(self.rules)[".jt-pill"]
        text = re.fullmatch(r"color-mix\(in srgb, var\(--jt\) (\d+)%, var\(--text-normal\)\)", pill["color"])
        fill = re.fullmatch(r"color-mix\(in srgb, var\(--jt\) (\d+)%, transparent\)", pill["background-color"])
        badges = {
            selector: re.fullmatch(r"var\(--color-([\w-]+)\)", rule["--jt"])
            for selector, rule in self.rules
            if "--jt" in rule
        }
        assert text and fill
        self.assertGreater(len(badges), len(names.STATUSES))
        for theme, own in OBSIDIAN.items():
            backgrounds = [rgb(b) for b in own["backgrounds"]]
            accent, selected_text = (rgb(a) for a in own["accents"])
            for badge, name in badges.items():
                assert name, badge
                colour = rgb(own[name[1]])
                words = mixed(colour, rgb(own["text"]), int(text[1]) / 100)
                for under in [*backgrounds, mixed(accent, backgrounds[0], SELECTED_CELL)]:
                    with self.subTest(theme=theme, badge=badge, under=under):
                        self.assertGreaterEqual(contrast(words, mixed(colour, under, int(fill[1]) / 100)), 4.5)
                with self.subTest(theme=theme, badge=badge, under="selected text"):
                    badge_fill = mixed(colour, backgrounds[0], int(fill[1]) / 100)
                    self.assertGreaterEqual(contrast(words, mixed(selected_text, badge_fill, own["selected"])), 4.5)

    def test_nothing_else_in_the_snippet_can_change_the_words_or_what_is_behind_them(self) -> None:
        # Such as a second color, or an opacity. Add a property here once it cannot lower the contrast, or measure it.
        shape = {"display", "padding", "border-radius", "font-size", "font-weight", "line-height", "white-space"}
        measured = {"--jt", "color", "background-color", "border"}
        self.assertEqual(self.rules[0][0], ".jt-pill")
        self.assertEqual(self.rules[0][1].keys(), shape | measured)
        for selector, rule in self.rules[1:]:
            with self.subTest(selector):
                if re.fullmatch(r"\.jt-[\w-]+", selector):
                    self.assertEqual(rule.keys(), {"--jt"})
                else:
                    self.assertLessEqual(
                        rule.keys(), {"display", "line-height", "margin-inline-start", "padding-block"}
                    )

    def test_no_colour_is_one_that_obsidian_keeps_only_for_older_themes(self) -> None:
        self.assertNotIn("-rgb", str(self.rules))

    def test_a_folded_box_is_grey_with_words_in_the_theme_s_own_colour(self) -> None:
        box, title = '.callout[data-callout="earlier"]', '.callout[data-callout="earlier"] .callout-title'
        rules = dict(self.for_notes)
        self.assertEqual(rules[box]["background-color"], "var(--background-secondary)")
        self.assertEqual(rules[title], {"color": "var(--text-normal)"})

    def test_an_index_note_shows_what_you_fill_in_and_the_website_and_no_other_note_hides_a_property(self) -> None:
        [(selector, rule)] = [r for r in self.for_notes if r[1].get("display") == "none"]
        self.assertEqual(rule, {"display": "none"})
        self.assertTrue(selector.startswith(f".{names.INDEX_CLASS} .metadata-property:not("))
        shown = re.findall(r'data-property-key="(\w+)"', selector)
        self.assertEqual(shown, ["status", names.MOTIVATION.key, names.DEALBREAKER.key, "applied", names.WEBSITE.key])
        self.assertLessEqual(set(shown), set(PROPERTIES))

    def test_a_card_leaves_out_only_the_two_rows_that_say_nothing_on_a_role(self) -> None:
        hiding = [selector for selector, rule in self.rules if rule.get("display") == "none"]
        self.assertEqual(len(hiding), 1)
        row = hiding[0].split(":not(", 1)[0]
        self.assertEqual(tuple(re.findall(r'data-property="([^"]+)"', row)), LEFT_OUT_WHEN_EMPTY)
        self.assertIn(":empty", row)
        # A card you add has no rating, and shows both rows, as they are there to fill in.
        self.assertIn(".bases-kanban-card:has(.jt-r-high, .jt-r-medium, .jt-r-low)", row)

    def test_a_row_with_something_below_it_stays_so_an_older_card_order_shows_no_gap(self) -> None:
        # Obsidian keeps the space of a row that is not shown. An earlier version's views have the link below.
        hiding = next(selector for selector, rule in self.rules if rule.get("display") == "none")
        below = hiding.split(":not(:has(", 1)[1].strip()
        self.assertTrue(below.startswith("~ [data-property]:not("), below)  # any other row below it
        self.assertEqual(tuple(re.findall(r'data-property="([^"]+)"', below)), LEFT_OUT_WHEN_EMPTY)
        self.assertIn("~ * > .bases-kanban-card-line:not(:empty)", below)  # or one of the two, once it has a value


class StatusValues(unittest.TestCase):
    """Status values.md: Obsidian offers a value of a property once a note in the vault has it (decision 0042)."""

    def setUp(self) -> None:
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = tmp / "Job search"
        self.cfg = CFG | {"vault": str(tmp), "tracker_dir": root, "roles_dir": root / "Roles"}
        self.cfg["roles_dir"].mkdir(parents=True)
        self.types, self.note = tmp / ".obsidian" / "types.json", root / "Status values.md"

    def write(self) -> dict[str, str]:
        with contextlib.redirect_stderr(io.StringIO()):
            tracker.write(self.cfg)
        types: dict[str, str] = json.loads(self.types.read_text(encoding="utf-8"))["types"]
        return types

    def test_it_has_every_status_as_a_list(self) -> None:
        self.write()
        top = self.note.read_text(encoding="utf-8").split("---\n")[1]
        self.assertEqual(top, "status:\n" + "".join(f"  - {status}\n" for status in names.STATUSES))

    def test_the_vault_is_told_that_a_status_is_text_unless_you_chose_another_type(self) -> None:
        self.assertEqual(self.write()["status"], "text")  # or the list would make it a list in every note
        self.types.write_text('{"types": {"status": "aliases", "mine": "date"}}', encoding="utf-8")
        types = self.write()
        self.assertEqual((types["status"], types["mine"], types["applied"]), ("aliases", "date", "date"))

    def test_the_type_is_written_before_the_note_that_needs_it(self) -> None:
        with mock.patch.object(tracker, "write_note") as write:
            tracker.write_values(self.cfg)
        self.assertEqual([call.args[0].name for call in write.call_args_list], ["types.json", "Status values.md"])

    def test_no_view_count_or_card_takes_it_for_a_role(self) -> None:
        self.write()
        self.assertNotIn(self.cfg["roles_dir"], self.note.parents)
        self.assertEqual(roles.index_notes(self.cfg), [])
        self.assertEqual(roles.stubs(self.cfg), [])
        self.assertEqual(roles.flat_notes(self.cfg), [])
        base = tracker.base_for(self.cfg | {"roles_folder": "Job search/Roles"})
        self.assertIn(r"file.inFolder(\"Job search/Roles\")", base.partition("formulas:")[0])

    def test_what_to_do_on_a_device_without_obsidians_hidden_folder_is_said_only_when_the_note_is_written(self) -> None:
        for yours, argv, said in ((False, (), 1), (True, (), 0), (False, ("--dry-run",), 0)):
            with self.subTest(yours=yours, argv=argv):
                self.note.write_text("Mine\n" if yours else tracker.values_note(), encoding="utf-8")
                shown = io.StringIO()
                with (
                    mock.patch.object(tracker, "config", return_value=self.cfg),
                    mock.patch("sys.argv", ["tracker", *argv]),
                    contextlib.redirect_stdout(shown),
                    contextlib.redirect_stderr(shown),
                ):
                    tracker.main()
                self.assertEqual(" ".join(shown.getvalue().split()).count(tracker.ELSEWHERE), said)
        for words in (".obsidian", "Index", "status", "Property type", "Text"):
            self.assertIn(words, tracker.ELSEWHERE)

    def test_a_note_of_your_own_by_that_name_stays(self) -> None:
        self.note.write_text("What each status means to me\n", encoding="utf-8")
        self.write()
        self.assertEqual(self.note.read_text(encoding="utf-8"), "What each status means to me\n")
        self.assertEqual(tracker.values_state(self.cfg), "yours")

    def test_one_without_a_status_of_today_is_written_again_and_obsidians_own_form_is_current(self) -> None:
        self.assertEqual(tracker.values_state(self.cfg), "missing")
        self.write()
        text = self.note.read_text(encoding="utf-8")
        self.assertEqual(tracker.values_state(self.cfg), "current")
        self.note.write_text(text.replace("  - Offer\n", ""), encoding="utf-8")
        self.assertEqual(tracker.values_state(self.cfg), "earlier")
        self.write()
        self.assertEqual(self.note.read_text(encoding="utf-8"), text)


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

    def test_the_list_of_shipped_snippets_holds_todays(self) -> None:
        self.assertIn(
            tracker.css_digest(files.SHIPPED / "templates" / tracker.CSS),
            tracker.SHIPPED_CSS,
            "The snippet changed: add its SHA-256 to SHIPPED_CSS in tracker.py, and keep the earlier ones",
        )

    MINE = ".jt-pill { color: red; }\n"

    def snippet(self, text: str) -> Path:
        """A vault whose snippet holds `text`, and a backups folder of its own, for told()."""
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.cfg = CFG | {"vault": tmp, "tracker_dir": Path(tmp, "Job search")}
        self.enterContext(mock.patch.object(saved_files, "BACKUPS", Path(tmp, "backups")))
        css = tracker.paths(self.cfg)[1]
        css.parent.mkdir(parents=True)
        css.write_text(text, encoding="utf-8")
        return css

    def told(self, *argv: str) -> str:
        shown = io.StringIO()
        with (
            mock.patch.object(tracker, "config", return_value=self.cfg),
            mock.patch("sys.argv", ["tracker", *argv]),
            contextlib.redirect_stdout(shown),
            contextlib.redirect_stderr(shown),
        ):
            tracker.main()
        return " ".join(shown.getvalue().split())

    def copies(self) -> list[str]:
        return [p.read_text(encoding="utf-8") for p in saved_files.BACKUPS.glob(f"*/{tracker.CSS}")]

    def test_a_snippet_you_changed_stays_and_the_command_says_so(self) -> None:
        css = self.snippet(self.MINE)
        self.assertIn("kept, as you changed it", self.told("--dry-run"))
        self.assertIn("because you changed it", self.told())
        self.assertEqual(css.read_text(encoding="utf-8"), self.MINE)

    def test_your_own_template_replaces_a_snippet_you_changed_after_a_copy(self) -> None:
        css = self.snippet(self.MINE)
        template = css.with_name("template.css")
        template.write_text(".jt-pill { color: blue; }\n", encoding="utf-8")
        with mock.patch.object(files, "find", return_value=template):
            self.assertIn("a copy of it goes to the backups", self.told("--dry-run"))
            self.assertEqual(self.copies(), [])
            self.assertIn(f"You had changed {tracker.CSS}", self.told())
            self.assertEqual(css.read_text(encoding="utf-8"), template.read_text(encoding="utf-8"))
            self.told()  # the template's own text needs no copy
        self.assertEqual(self.copies(), [self.MINE])

    def test_the_rename_of_the_statuses_keeps_a_copy_of_a_snippet_you_changed_too(self) -> None:
        self.snippet(self.MINE)
        with contextlib.redirect_stderr(io.StringIO()):
            tracker.write(self.cfg)
        self.assertEqual(self.copies(), [self.MINE])

    def test_a_snippet_that_cannot_be_read_stays_and_the_command_says_so(self) -> None:
        css = self.snippet(self.MINE)
        with mock.patch.object(tracker, "css_digest", side_effect=PermissionError(13, "Permission denied")):
            self.assertIn("kept, as it cannot be read", self.told("--dry-run"))
            self.assertIn("because it cannot be read", self.told())
        self.assertEqual(css.read_text(encoding="utf-8"), self.MINE)

    def test_the_snippet_stays_when_the_folder_of_your_own_templates_cannot_be_opened(self) -> None:
        css = self.snippet(self.MINE)
        with mock.patch.object(files, "find", side_effect=SystemExit("templates cannot be opened")):
            self.assertIn("because it cannot be read", self.told())
        self.assertEqual(css.read_text(encoding="utf-8"), self.MINE)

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

    def test_with_the_vault_away_nothing_is_made_in_its_place(self) -> None:
        own_state_folder(self)
        saved_files.save_state("seen.json", ["https://example.com/1"])
        with tempfile.TemporaryDirectory() as tmp:
            away = Path(tmp, "Notes")
            cfg = CFG | {"vault": str(away), "tracker_dir": away / "Jobs", "roles_dir": away / "Jobs" / "Roles"}
            for argv in (["tracker"], ["tracker", "--dry-run"]):
                with (
                    mock.patch.object(tracker, "config", return_value=cfg),
                    mock.patch("sys.argv", argv),
                    self.assertRaisesRegex(SystemExit, "Your vault is not at .*, so nothing was done"),
                ):
                    tracker.main()
            self.assertFalse(away.exists())

    def test_dry_run_lists_the_files_on_stdout_and_writes_nothing(self) -> None:
        out, err, written = self.run_main("--dry-run")
        self.assertEqual(written, [])
        self.assertEqual(len(out.splitlines()), 4)
        for name in ("Tracker.base", "job-tracker.css", "types.json", "Status values.md"):
            self.assertIn(name, out)
        self.assertIn("Nothing changed", err)

    def test_each_file_written_is_named_on_stderr(self) -> None:
        out, err, written = self.run_main()
        self.assertEqual(out, "")
        self.assertEqual(len(written), 4)
        for name in ("Tracker.base", "job-tracker.css", "types.json", "Status values.md"):
            self.assertIn(name, err)
