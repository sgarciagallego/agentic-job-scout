"""Tests for careers_pages.py: the adverts and links of an employer's own page."""

from __future__ import annotations

import unittest
from unittest import mock

from rolecrawl import (
    careers_pages,
    one_advert,
    sources,
    web,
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


class OneSite(unittest.TestCase):
    """A careers page and its links are one site, however their addresses are written."""

    def test_a_careers_page_and_its_links_with_their_usual_port_written_out_are_one_site(self) -> None:
        links = [
            "https://acme.example:443/jobs/1",
            "https://acme.example/jobs/2",
            "/jobs/3",
            "https://acme.example:8443/jobs/4",
        ]
        with (
            mock.patch.object(sources, "must", return_value=""),
            mock.patch.object(careers_pages, "job_links", return_value=links),
            mock.patch.object(web, "allowed", return_value=True) as allowed,
            mock.patch.object(web, "fetch", return_value=web.Fetched(None, web.Refusal.BUSY)),
            self.assertRaises(sources.SourceDownError) as down,
        ):
            careers_pages.careers_page("https://acme.example:443/careers")
        plain = [f"https://acme.example/jobs/{n}" for n in (1, 2, 3)]
        self.assertEqual([call.args[0] for call in allowed.call_args_list], plain)
        self.assertEqual(str(down.exception), "https://acme.example/careers")  # whose host is the one to wait for
