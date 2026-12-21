"""Tests for check_docs.py: the rules every application is checked against."""

from __future__ import annotations

import unittest

from .support import CFG


class ApplicationRules(unittest.TestCase):
    """The rules check_docs applies to every application, whoever's it is."""

    def test_a_letter_never_asks_about_location(self) -> None:
        from rolecrawl.check_docs import own_rules

        asks = (
            "One thing to check first.\nI'm in the UK, so could you tell me whether a UK-based\nengineer is possible?"
        )
        self.assertEqual(len(own_rules("Cover letter", asks)[0]), 1)
        self.assertEqual(len(own_rules("Cover letter", "First, a question about location. I live in Leeds.")[0]), 1)
        fine = "I'm based in Leeds and set up for remote work. Could we talk about your design system?"
        self.assertEqual(own_rules("Cover letter", fine), ([], []))
        self.assertEqual(own_rules("CV", asks), ([], []))  # the rule is for letters

    def test_the_cv_states_your_right_to_work(self) -> None:
        from rolecrawl.check_docs import own_rules

        rtw = "Full right to work in the UK"
        self.assertEqual(own_rules("CV", "Summary\nFull right to work\nin the UK.", rtw), ([], []))
        self.assertEqual(len(own_rules("CV", "Summary\nFrontend engineer.", rtw)[1]), 1)
        self.assertEqual(own_rules("CV", "Summary\nFrontend engineer.", ""), ([], []))  # not set: not checked

    def test_a_missing_right_to_work_is_reported_by_the_settings_name_not_its_value(self) -> None:
        from rolecrawl.check_docs import own_rules

        warning = own_rules("CV", "Summary\nFrontend engineer.", "Full right to work in the UK")[1][0]
        self.assertIn("right_to_work", warning)
        self.assertNotIn("Full right to work in the UK", warning)

    def test_the_prose_check_is_found_whichever_marketplace_installed_it(self) -> None:
        import tempfile
        from pathlib import Path

        from rolecrawl import check_docs

        with tempfile.TemporaryDirectory() as tmp:
            script = "skills/technical-storyteller-write/scripts/prose-check.mjs"
            for market, version in (("someone", "1.9.0"), ("another", "1.10.0")):
                path = Path(tmp, market, "technical-storyteller", version, script)
                path.parent.mkdir(parents=True)
                path.write_text("")
            found = check_docs.installed_prose_checks(Path(tmp))
        self.assertEqual(len(found), 2)
        self.assertIn("/another/technical-storyteller/1.10.0/", found[-1])  # the newest version is used

    def test_research_reads_your_own_words(self) -> None:
        from rolecrawl.research import about_you

        mine = about_you(CFG | {"elevator_pitch": "I build calm software.", "personal_interests": ["chess", "running"]})
        self.assertIn("I build calm software.", mine)
        self.assertIn("chess, running", mine)
        self.assertNotIn("What matters", mine)  # no values given, so no empty line for them
        empty = CFG | {"elevator_pitch": "", "personal_values": [], "personal_interests": []}
        self.assertIn("None given", about_you(empty))
