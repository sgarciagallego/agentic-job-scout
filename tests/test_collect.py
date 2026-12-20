"""Tests for collect.py: what each job board reader keeps about where a role is."""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

from rolecrawl import collect


def read(ats: str, payload: Any) -> list[dict[str, Any]]:
    """The listings a board reader makes from one saved API answer."""
    with (
        mock.patch.object(collect, "must_json", return_value=payload),
        mock.patch.object(collect, "get_json", return_value=payload),
    ):
        return collect.board({"ats": ats, "slug": "acme"})


class EmployerPlace(unittest.TestCase):
    def test_recruitee_country_reaches_the_location(self) -> None:
        offer = {
            "title": "Frontend Engineer",
            "location": "Remote job",
            "city": "Lagos",
            "country": "Nigeria",
            "remote": True,
            "careers_url": "https://example.com/1",
        }
        self.assertEqual(read("recruitee", {"offers": [offer]})[0]["loc"], "Lagos, Nigeria (Remote)")

    def test_recruitee_without_a_country_keeps_its_location(self) -> None:
        offer = {"title": "Frontend Engineer", "location": "Remote job", "remote": True, "careers_url": "x"}
        self.assertEqual(read("recruitee", {"offers": [offer]})[0]["loc"], "Remote job (Remote)")

    def test_ashby_address_is_kept_as_based_and_not_as_the_location(self) -> None:
        posting = {
            "title": "Frontend Engineer",
            "location": "Remote",
            "workplaceType": "Remote",
            "jobUrl": "https://example.com/1",
            "address": {"postalAddress": {"addressLocality": "Oakland", "addressCountry": "United States"}},
            "secondaryLocations": [{"location": "", "address": {"postalAddress": {"addressCountry": "United States"}}}],
        }
        job = read("ashby", {"jobs": [posting]})[0]
        self.assertEqual(job["based"], "United States")
        self.assertNotIn("United States", job["loc"])

    def test_lever_country_code_is_spelt_out(self) -> None:
        posting = {
            "text": "Frontend Engineer",
            "hostedUrl": "https://example.com/1",
            "country": "IN",
            "categories": {"location": "Anywhere", "department": "Shared Services"},
        }
        self.assertEqual(read("lever", [posting])[0]["based"], "India; Shared Services")

    def test_greenhouse_offices_are_kept_as_based(self) -> None:
        posting = {
            "title": "Frontend Engineer",
            "location": {"name": "Remote"},
            "absolute_url": "https://example.com/1",
            "offices": [{"name": "NYC", "location": "New York, New York, United States"}],
        }
        self.assertEqual(read("greenhouse", {"jobs": [posting]})[0]["based"], "New York, New York, United States")

    def test_a_board_that_gives_no_place_leaves_based_empty(self) -> None:
        posting = {"title": "Frontend Engineer", "location": "Remote", "jobUrl": "https://example.com/1"}
        self.assertEqual(read("ashby", {"jobs": [posting]})[0]["based"], "")
