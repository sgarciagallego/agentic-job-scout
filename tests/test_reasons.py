"""Tests for reasons.py: what is said of each rule that left an advert out."""

from __future__ import annotations

import string
import unittest

from rolecrawl import gate, reasons
from rolecrawl.gate import Broken
from rolecrawl.settings import SETTINGS

from .support import CFG, listing
from .test_gate import ONE_RULE


class Said(unittest.TestCase):
    """Each rule broken, as a clause that names the setting and what matched."""

    def test_two_lists_with_the_same_entry_share_a_clause(self) -> None:
        found = gate.broken(listing(title="Junior Frontend Engineer"), gate.Rules(CFG))
        self.assertEqual(reasons.said(found), ['core_title_exclude and title_exclude have "junior"'])

    def test_each_rule_has_words_of_its_own_that_name_its_setting(self) -> None:
        for rule, overrides, cfg in ONE_RULE:
            with self.subTest(rule):
                found = gate.broken(listing(**overrides), gate.Rules(cfg | {"title_exclude": []}))
                for each, said in zip(found, reasons.said(found), strict=True):
                    self.assertIn(each.setting, said)
                    self.assertNotIn("your rule", said)
                    for matched in each.words:
                        self.assertIn(matched, said)

    def test_country_is_never_named_as_it_says_where_you_live(self) -> None:
        for overrides in ({"loc": "France (remote)"}, {"text": "US citizen/visa only. Remote. React."}):
            with self.subTest(overrides):
                (said,) = reasons.said(gate.broken(listing(**overrides), gate.Rules(CFG)))
                self.assertIn("closed to people where you live", said)
                self.assertNotIn("country", said)

    def test_only_the_two_lists_of_exclusions_share_a_clause(self) -> None:
        found = [Broken("location", "locations_blocked", ("Berlin",)), Broken("location", "", ("Berlin",))]
        self.assertEqual(
            reasons.said(found),
            ['locations_blocked has "Berlin"', 'it is closed to people where you live: its location is "Berlin"'],
        )

    def test_the_words_for_each_rule(self) -> None:
        for broken, said in (
            (Broken("location", ""), "it gives no location"),
            (Broken("title", "title_exclude"), "title_exclude rules out its title"),
            (Broken("pay under floor", "salary_floor"), "its pay is under your salary_floor"),
            (
                Broken("off-stack must-haves", "off_stack_must_haves", ("Go", "PHP", "Rails")),
                'it requires "Go", "PHP" and "Rails", and max_off_stack_terms allows fewer of your off_stack_must_haves',
            ),
            (Broken("a rule of a later version", "new_setting"), 'your rule "a rule of a later version" left it out'),
        ):
            with self.subTest(broken.rule):
                self.assertEqual(reasons.said([broken]), [said])

    def test_every_wording_names_real_settings(self) -> None:
        wordings = [(setting, text) for (_, setting), text in reasons.WORDING.items()]
        for setting, text in (*wordings, *reasons.WITHOUT_WORDS.items()):
            with self.subTest(text):
                held = {field for _, field, _, _ in string.Formatter().parse(text) if field} - {"words"}
                self.assertEqual(setting in held, bool(setting))
                self.assertLessEqual(held, set(SETTINGS) - {"country"})

    def test_settings_and_words_are_marked_as_the_place_they_are_shown_in_needs(self) -> None:
        found = [Broken("title", "title_exclude", ("c++",))]
        self.assertEqual(reasons.said(found, setting="`{}`".format, words=str.upper), ["`title_exclude` has C++"])

    def test_an_adverts_own_quotation_marks_never_end_the_quote(self) -> None:
        self.assertEqual(reasons.quoted('Remote "US"\n\u201conly\u201d'), "\"Remote 'US' 'only'\"")

    def test_a_file_from_an_older_version_gives_nothing_more_than_its_rule(self) -> None:
        self.assertEqual(reasons.saved({"rule": "title", "title": "Junior Engineer"}), [])
