"""Tests for check_docs.py: the rules every application is checked against."""

from __future__ import annotations

import unittest

from .support import CFG


class ApplicationRules(unittest.TestCase):
    """The rules check_docs applies to every application, whoever's it is."""

    def test_a_letter_never_asks_about_location(self) -> None:
        from agentic_job_scout.check_docs import own_rules

        asks = (
            "One thing to check first.\nI'm in the UK, so could you tell me whether a UK-based\nengineer is possible?"
        )
        self.assertEqual(len(own_rules("Cover letter", asks)[0]), 1)
        self.assertEqual(len(own_rules("Cover letter", "First, a question about location. I live in Leeds.")[0]), 1)
        fine = "I'm based in Leeds and set up for remote work. Could we talk about your design system?"
        self.assertEqual(own_rules("Cover letter", fine), ([], []))
        self.assertEqual(own_rules("CV", asks), ([], []))  # the rule is for letters

    def test_the_cv_states_your_right_to_work(self) -> None:
        from agentic_job_scout.check_docs import own_rules

        rtw = "British citizen with the right to work in the UK"
        self.assertEqual(own_rules("CV", "Summary\nBritish citizen with the right\nto work in the UK.", rtw), ([], []))
        self.assertEqual(len(own_rules("CV", "Summary\nFrontend engineer.", rtw)[1]), 1)
        self.assertEqual(own_rules("CV", "Summary\nFrontend engineer.", ""), ([], []))  # not set: not checked

    def test_research_reads_your_own_words(self) -> None:
        from agentic_job_scout.research import about_you

        mine = about_you(CFG | {"elevator_pitch": "I build calm software.", "personal_interests": ["chess", "running"]})
        self.assertIn("I build calm software.", mine)
        self.assertIn("chess, running", mine)
        self.assertNotIn("What matters", mine)  # no values given, so no empty line for them
        empty = CFG | {"elevator_pitch": "", "personal_values": [], "personal_interests": []}
        self.assertIn("None given", about_you(empty))
