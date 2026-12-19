"""Tests for liveness.py: the fields it writes into role notes."""

from __future__ import annotations

import re
import unittest

from agentic_job_scout.liveness import BOARD, set_field, slug_of


class Notes(unittest.TestCase):
    def test_set_field_quotes_text_and_writes_booleans_bare(self) -> None:
        note = '---\nstatus: "Shortlisted"\n---\n\n# Role\n'
        note = set_field(set_field(note, "status", "Applied"), "research", True)
        self.assertIn('status: "Applied"', note)
        self.assertIn("research: true", note)
        self.assertTrue(note.endswith("---\n\n# Role\n"))

    def test_workday_slug_from_advert_url(self) -> None:
        url = "https://astrazeneca.wd3.myworkdayjobs.com/en-US/Careers/job/UK---Cambridge/Frontend_R-1"
        slugs = [slug_of(m, ats) for pattern, ats in BOARD if (m := re.search(pattern, url, re.I))]
        self.assertEqual(slugs, ["astrazeneca/wd3/Careers"])
