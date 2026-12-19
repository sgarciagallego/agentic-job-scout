"""Tests for places.py: countries and the places within reach."""

from __future__ import annotations

import unittest

from agentic_job_scout import places
from agentic_job_scout.gate import gate

from .support import CFG, listing


class Countries(unittest.TestCase):
    def test_reachable_places_follow_the_country(self) -> None:
        de = CFG | {"country": "Germany", "locations_ok": [], "locations_blocked": []}
        us = CFG | {"country": "United States", "locations_ok": [], "locations_blocked": []}
        eu_job = listing(loc="Remote, EU", text="React role. " * 40)
        us_job = listing(loc="Remote, United States", text="React role. You must be located in the US. " * 20)
        self.assertEqual(len(gate([eu_job], de, set(), set())[0]), 1)  # Germany is in the EU
        self.assertEqual(
            len(gate([dict(eu_job)], CFG | {"locations_ok": [], "locations_blocked": []}, set(), set())[0]), 0
        )
        self.assertEqual(len(gate([us_job], us, set(), set())[0]), 1)
        self.assertEqual(len(gate([dict(us_job)], de, set(), set())[0]), 0)

    def test_place_names_ending_in_a_dot(self) -> None:
        us = CFG | {"country": "United States", "locations_ok": [], "locations_blocked": []}
        job = listing(loc="Remote (U.S.)", text="React role, remote. " * 20)
        self.assertEqual(len(gate([job], us, set(), set())[0]), 1)

    def test_review_remote_values_follow_the_country(self) -> None:
        from agentic_job_scout import review

        enum = review.schema(places.country({"country": "Germany"}))["properties"]["remote"]["enum"]
        self.assertEqual(enum, ["Germany", "Europe", "Worldwide", "Unclear"])
        self.assertIn("UK", review.SCHEMA["properties"]["remote"]["enum"])
