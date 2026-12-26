"""Tests for careers_pages.py: the adverts and links of an employer's own page."""

from __future__ import annotations

import unittest

from rolecrawl import (
    careers_pages,
    one_advert,
)

from .support import (
    seconds,
)


class HostilePages(unittest.TestCase):
    """A page written to be slow to read is read as fast as any other of its size."""

    def test_job_markup_and_links_are_found_whatever_stands_around_them(self) -> None:
        page = """<script>var a = 1;</script><SCRIPT id=x type='application/ld+json'>{"@type": "JobPosting", "title": "A"}</Script>
        <script <script type="application/ld+json">[{"@type": "JobPosting", "title": "B"}]</script>
        <a href="/jobs/1">A</a><a href='/about'>B</a><a href="/careers/">C</a><a href="/x/roles/2#apply">D</a>
        <script type="application/ld+json">{"@type": "JobPosting", "title": "never closed"}"""
        self.assertEqual([p["title"] for p in careers_pages.job_postings(page)], ["A", "B"])
        self.assertEqual(careers_pages.job_links(page), ["/jobs/1"])

    def test_a_page_written_to_be_slow_takes_under_a_second(self) -> None:
        for unit in ('<script type="application/ld+json">', "<script ", "<script", '<a href="/jobs/', "/jobs/", "<a "):
            for start in ("", 'href="'):
                page = start + unit * (200_000 // len(unit))
                with self.subTest(unit=unit, start=start):
                    took = seconds(lambda: (careers_pages.job_postings(page), careers_pages.job_links(page)))  # noqa: B023 - called at once
                    self.assertLess(took, 1)

    def test_an_employers_page_full_of_greenhouse_addresses_takes_under_a_second(self) -> None:
        page = "greenhouse.io/embed/job_board?" * 7_000
        self.assertLess(seconds(lambda: one_advert.GREENHOUSE_EMBED.search(page)), 1)
        self.assertEqual(one_advert.GREENHOUSE_EMBED.findall("greenhouse.io/embed/job_app?a=1&for=acme"), ["acme"])
