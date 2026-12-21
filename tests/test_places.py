"""Tests for places.py: countries and the places within reach."""

from __future__ import annotations

import unittest

from rolecrawl import places
from rolecrawl.gate import gate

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
        from rolecrawl import review

        enum = review.schema(places.country({"country": "Germany"}))["properties"]["remote"]["enum"]
        self.assertEqual(enum, ["Germany", "Europe", "Worldwide", "Unclear"])
        self.assertIn("UK", review.SCHEMA["properties"]["remote"]["enum"])


class Languages(unittest.TestCase):
    """A locale code becomes the language Claude is asked to write in, from [languages] in data/places.toml."""

    def test_each_known_locale_names_its_english(self) -> None:
        self.assertEqual(places.language({"locale": "en-GB"}), "British English")
        self.assertEqual(places.language({"locale": "en-US"}), "American English")
        self.assertEqual(places.language({"locale": "en-AU"}), "Australian English")

    def test_a_locale_is_matched_whatever_its_case_or_separator(self) -> None:
        self.assertEqual(places.language({"locale": "en_us"}), "American English")
        self.assertEqual(places.language({"locale": " EN-gb "}), "British English")

    def test_an_unknown_region_falls_back_to_the_language_with_the_code(self) -> None:
        self.assertEqual(places.language({"locale": "en-ZA"}), "English (en-ZA)")

    def test_an_unknown_language_falls_back_to_the_code_itself(self) -> None:
        self.assertEqual(places.language({"locale": "xx-YY"}), "xx-YY")

    def test_an_empty_locale_means_the_shipped_default(self) -> None:
        self.assertEqual(places.language({"locale": ""}), "British English")
        self.assertEqual(places.language({}), "British English")

    def test_every_country_suggests_a_locale_with_a_name(self) -> None:
        for name, c in places.COUNTRIES.items():
            with self.subTest(name):
                self.assertIn(c["locale"], places.LANGUAGES)
