"""Tests for ats.py and the file of each platform: what a job board's adverts become, and an answer that is none."""

from __future__ import annotations

import threading
import unittest
from typing import Any
from unittest import mock

from rolecrawl import ats as platforms
from rolecrawl import (
    ats_workday,
    careers_pages,
    figures,
    job_boards,
    job_feeds,
    places,
    sources,
    web,
)

from .support import (
    WORKDAY_FOUND,
    answered,
    board,
    read,
)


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


# What each job board answers, by the URL rolecrawl asks for. Every reader is fed through the real
# must, must_json and get_json, so these tests pin the URLs and headers too.
BOARDS: dict[str, dict[str, Any]] = {
    "greenhouse": {
        "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true&pay_transparency=true": {
            "jobs": [
                {
                    "title": " Frontend Engineer ",
                    "location": {"name": "London"},
                    "first_published": "2026-12-01T09:00:00Z",
                    "absolute_url": "https://example.com/gh/1",
                    "content": "<p>Build &amp; ship</p>",
                    "pay_input_ranges": [
                        {"min_cents": 6000000, "max_cents": 8000000, "currency_type": "GBP", "title": "UK"},
                        {"min_cents": 0, "max_cents": 1},
                        {"min_cents": 100, "max_cents": 200},
                    ],
                    "offices": [{"location": "London, UK"}, {"location": None}, {}],
                },
                {"title": "Web Developer", "absolute_url": "https://example.com/gh/2"},
            ]
        }
    },
    "ashby": {
        "https://api.ashbyhq.com/posting-api/job-board/acme?includeCompensation=true": {
            "jobs": [
                {"title": "Hidden", "jobUrl": "https://example.com/a/0", "isListed": False},
                {
                    "title": "Frontend Engineer",
                    "location": "Berlin",
                    "secondaryLocations": [
                        {"location": "Paris", "address": {"postalAddress": {"addressCountry": "France"}}},
                        {},
                    ],
                    "workplaceType": "Hybrid",
                    "publishedAt": "2026-11-30T10:00:00.000+00:00",
                    "jobUrl": "https://example.com/a/1",
                    "compensation": {"compensationTierSummary": "€70K – €90K"},
                    "employmentType": "FullTime",
                    "descriptionPlain": "Plain text",
                    "descriptionHtml": "<p><a href='https://acme.example/about'>Plain</a> text</p>",
                    "address": {"postalAddress": {"addressCountry": "Germany"}},
                    "isListed": True,
                },
            ]
        }
    },
    "lever": {
        "https://api.eu.lever.co/v0/postings/acme?mode=json": [
            {
                "text": "Frontend Engineer",
                "categories": {"allLocations": ["Dublin", "Cork"], "commitment": "Full-time", "department": "Web"},
                "workplaceType": "remote",
                "createdAt": 1764547200000,
                "hostedUrl": "https://example.com/l/1",
                "salaryRange": {"min": 1},
                "descriptionPlain": "About us",
                "description": '<div>About <a href="https://acme.example">us</a></div>',
                "lists": [{"text": "You", "content": "<li>Care</li>"}, {}],
                "country": "IE",
            },
            {"text": "Web Developer", "hostedUrl": "https://example.com/l/2"},
        ]
    },
    "workable": {
        "https://apply.workable.com/api/v1/widget/accounts/acme?details=true": {
            "jobs": [
                {
                    "title": "Frontend Engineer",
                    "city": "Leeds",
                    "country": "United Kingdom",
                    "telecommuting": True,
                    "published_on": "2026-12-02",
                    "url": "https://example.com/w/1",
                    "employment_type": "Full-time",
                    "description": "Words",
                },
                {"title": "Web Developer", "url": "https://example.com/w/2"},
            ]
        }
    },
    "recruitee": {
        "https://acme.recruitee.com/api/offers/": {
            "offers": [
                {
                    "title": "Frontend Engineer",
                    "locations": [{"city": "Porto", "country": "Portugal"}, {"city": "Porto", "country": "Portugal"}],
                    "published_at": "2026-12-03 08:00:00 UTC",
                    "careers_url": "https://example.com/r/1",
                    "employment_type_code": "fulltime",
                    "description": "Do things. ",
                    "requirements": "Know things.",
                }
            ]
        }
    },
    "pinpoint": {
        "https://acme.pinpointhq.com/postings.json": {
            "data": [
                {
                    "title": "Frontend Engineer",
                    "compensation_minimum": 50000,
                    "compensation_maximum": 60000,
                    "compensation_currency": "GBP",
                    "location": {"name": "Bristol"},
                    "workplace_type": "hybrid",
                    "url": "https://example.com/p/1",
                    "employment_type": "full_time",
                    "description": "A",
                    "key_responsibilities": "B",
                    "skills_knowledge_expertise": "C",
                },
                {"title": "Web Developer", "url": "https://example.com/p/2"},
            ]
        }
    },
    "smartrecruiters": {
        "https://api.smartrecruiters.com/v1/companies/acme/postings?limit=100": {
            "content": [
                {"name": "Sales Manager", "ref": "https://api.smartrecruiters.com/postings/0"},
                {
                    "name": "Frontend Engineer",
                    "id": "1",
                    "ref": "https://api.smartrecruiters.com/postings/1",
                    "location": {"city": "Madrid", "country": "es", "remote": True},
                    "releasedDate": "2026-12-04T00:00:00.000Z",
                    "typeOfEmployment": {"label": "Full-time"},
                },
                {"name": "Web Developer", "id": "2", "ref": "https://api.smartrecruiters.com/postings/2"},
            ]
        },
        "https://api.smartrecruiters.com/postings/1": {
            "postingUrl": "https://jobs.example.com/1",
            "jobAd": {"sections": {"a": {"text": "First"}, "b": {"text": "Second"}, "c": "not a section", "d": None}},
        },
    },
    "workday": {
        "https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Careers/job/Frontend-Engineer_1": {
            "jobPostingInfo": {
                "location": "London",
                "remoteType": "Hybrid",
                "externalUrl": "https://acme.example.com/job/1",
                "timeType": "Full time",
                "jobDescription": "<p>Hello</p>",
            }
        },
    },
    "teamtailor": {
        "https://acme.teamtailor.com/jobs.rss": (
            '<rss xmlns:tt="https://teamtailor.com/locations"><channel>'
            "<item><title>Frontend Engineer</title><pubDate>Fri, 04 Dec 2026 10:00:00 +0100</pubDate>"
            "<link>https://example.com/t/1</link><description>Words</description>"
            "<tt:locations><tt:location><tt:city>Oslo</tt:city><tt:country>Norway</tt:country></tt:location>"
            "</tt:locations><remoteStatus>hybrid</remoteStatus></item>"
            "<item><title>Web Developer</title></item>"
            "</channel></rss>"
        )
    },
    "personio": {
        "https://acme.jobs.personio.de/xml?language=en": (
            "<workzag-jobs>"
            "<position><id>1</id><office>Munich</office><name>Frontend Engineer</name>"
            "<employmentType>permanent</employmentType><schedule>full-time</schedule>"
            "<createdAt>2026-12-05T10:00:00+00:00</createdAt><yearsOfExperience>3-5</yearsOfExperience>"
            "<jobDescriptions><jobDescription><name>Role</name><value>Build</value></jobDescription>"
            "<jobDescription><name>You</name><value>Care</value></jobDescription></jobDescriptions></position>"
            "<position><id>2</id><name>Web Developer</name>"
            "<jobDescriptionCombined>All <b>in</b> one</jobDescriptionCombined></position>"
            "</workzag-jobs>"
        )
    },
    "hibob": {
        "https://acme.careers.hibob.com/api/job-ad": {
            "jobAdDetails": [
                {
                    "id": "1",
                    "title": "Frontend Engineer",
                    "site": "London",
                    "workspaceType": "Hybrid",
                    "country": "United Kingdom",
                    "publishedAt": "2026-12-06",
                    "payTransparencyMinSalary": 50000,
                    "payTransparencyMaxSalary": 70000,
                    "payTransparencySalaryCurrency": "GBP",
                    "employmentType": "Full time",
                    "description": "D",
                    "responsibilities": "R",
                    "benefits": "B",
                },
                {"id": "2", "title": "Web Developer", "payTransparencyMinSalary": 1},
            ]
        }
    },
    "breezy": {
        "https://acme.breezy.hr/json": [
            {
                "name": "Frontend Engineer",
                "location": {"name": "Remote, UK", "is_remote": True},
                "published_date": "2026-12-07T00:00:00.000Z",
                "url": "https://example.com/b/1",
                "salary": "£50k",
                "type": {"name": "Full-Time"},
            },
            {"name": "Web Developer", "url": "https://example.com/b/2"},
        ]
    },
}


class BoardReaders(unittest.TestCase):
    """What each job board reader makes of a board's answer: the listings and the requests, in order."""

    maxDiff = None

    def test_each_board_reader_makes_the_same_listings_from_the_same_answer(self) -> None:
        self.assertEqual(set(BOARDS), set(platforms.READERS))
        for ats, pages in BOARDS.items():
            with self.subTest(ats):
                jobs, _ = board(ats, pages, slug="acme/wd3/Careers" if ats == "workday" else "acme")
                self.assertEqual(jobs, BOARD_LISTINGS[ats])

    def test_each_board_reader_asks_for_the_same_addresses_in_the_same_order(self) -> None:
        expected = {
            "greenhouse": list(BOARDS["greenhouse"]),
            "ashby": list(BOARDS["ashby"]),
            "lever": ["https://api.lever.co/v0/postings/acme?mode=json", *BOARDS["lever"]],
            "workable": list(BOARDS["workable"]),
            "recruitee": list(BOARDS["recruitee"]),
            "pinpoint": list(BOARDS["pinpoint"]),
            "smartrecruiters": [*BOARDS["smartrecruiters"], "https://api.smartrecruiters.com/postings/2"],
            "teamtailor": list(BOARDS["teamtailor"]),
            "personio": list(BOARDS["personio"]),
            "hibob": list(BOARDS["hibob"]),
            "breezy": list(BOARDS["breezy"]),
        }
        for ats, urls in expected.items():
            with self.subTest(ats):
                self.assertEqual(board(ats, BOARDS[ats])[1], urls)

    def test_hibob_and_workday_send_the_same_headers(self) -> None:
        asked, get = answered(BOARDS["hibob"])
        with mock.patch("rolecrawl.web.get", side_effect=get):
            platforms.board({"ats": "hibob", "slug": "acme"})
        self.assertEqual(asked[0][1], {"headers": {"companyIdentifier": "acme"}})
        asked, get = answered(BOARDS["workday"])
        with (
            mock.patch("rolecrawl.web.get", side_effect=get),
            mock.patch.object(web, "why_no_answer", return_value=web.Refusal.GONE),
            mock.patch.object(ats_workday, "workday_search", return_value=WORKDAY_FOUND) as search,
        ):
            platforms.board({"ats": "workday", "slug": "acme/wd3/Careers"})
        search.assert_called_once_with("acme/wd3/Careers")
        accept = {"headers": {"Accept": "application/json"}}
        self.assertEqual(
            asked,
            [
                ("https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Careers/job/Frontend-Engineer_1", accept),
                ("https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Careers/job/Web_3", accept),
            ],
        )

    def test_a_board_that_gives_no_answer_is_reported_down_with_its_address(self) -> None:
        for ats, first in [
            ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true&pay_transparency=true"),
            ("ashby", "https://api.ashbyhq.com/posting-api/job-board/acme?includeCompensation=true"),
            ("lever", "https://api.eu.lever.co/v0/postings/acme?mode=json"),
            ("workable", "https://apply.workable.com/api/v1/widget/accounts/acme?details=true"),
            ("recruitee", "https://acme.recruitee.com/api/offers/"),
            ("pinpoint", "https://acme.pinpointhq.com/postings.json"),
            ("smartrecruiters", "https://api.smartrecruiters.com/v1/companies/acme/postings?limit=100"),
            ("teamtailor", "https://acme.teamtailor.com/jobs.rss"),
            ("personio", "https://acme.jobs.personio.de/xml?language=en"),
            ("hibob", "https://acme.careers.hibob.com"),
            ("breezy", "https://acme.breezy.hr/json"),
        ]:
            with self.subTest(ats), self.assertRaises(sources.SourceDownError) as down:
                board(ats, {})
            self.assertEqual(down.exception.args, (first,))

    def test_an_answer_in_an_unexpected_shape_is_never_an_empty_board(self) -> None:
        """Else a maintenance page, two runs in a row, would close the roles you track there."""
        cases: dict[str, dict[str, Any]] = {
            "lever": {"https://api.lever.co/v0/postings/acme?mode=json": {"not": "a list"}},
            "breezy": {"https://acme.breezy.hr/json": {"not": "a list"}},
            "teamtailor": {"https://acme.teamtailor.com/jobs.rss": "<rss><unclosed>"},
            "personio": {"https://acme.jobs.personio.de/xml?language=en": "<html><body>Back soon</body></html>"},
            "hibob": {"https://acme.careers.hibob.com/api/job-ad": {"error": "busy"}},
            **{
                ats: {next(iter(BOARDS[ats])): {}}
                for ats in ("greenhouse", "ashby", "workable", "recruitee", "pinpoint", "smartrecruiters")
            },
        }
        self.assertEqual({*cases, "workday"}, set(platforms.READERS))
        for ats, pages in cases.items():
            with self.subTest(ats), self.assertRaises(sources.SourceDownError):
                board(ats, pages)
        with mock.patch.object(web, "get_json", return_value={}), self.assertRaises(sources.SourceDownError):
            platforms.board({"ats": "workday", "slug": "acme/wd5/Careers"})
        with mock.patch.object(web, "_last_fetch", threading.local()):
            self.assertEqual(web.why_no_answer(), web.Refusal.ODD)  # the site answered, so the reason is that

    def test_an_advert_with_no_text_or_id_is_never_given_ones_of_our_own(self) -> None:
        """Else nothing could tell that Personio or HiBob had renamed them."""
        position = "<workzag-jobs><position><name>Engineer</name><yearsOfExperience>3</yearsOfExperience></position>"
        found, _ = board("personio", {"https://acme.jobs.personio.de/xml?language=en": f"{position}</workzag-jobs>"})
        self.assertEqual([(j["text"], j["url"]) for j in found], [("", "")])
        found, _ = board(
            "hibob", {"https://acme.careers.hibob.com/api/job-ad": {"jobAdDetails": [{"title": "Engineer"}]}}
        )
        self.assertEqual([j["url"] for j in found], [""])

    def test_an_advert_with_no_words_in_english_is_read_in_the_companys_own_language(self) -> None:
        """Personio sends an empty description for one never translated, so it was judged on its title alone."""

        def feed(*adverts: tuple[int, str, str]) -> str:
            rows = (
                f"<position><id>{n}</id><name>{title}</name><jobDescriptions>{words}</jobDescriptions></position>"
                for n, title, words in adverts
            )
            return f"<workzag-jobs>{''.join(rows)}</workzag-jobs>"

        def words(said: str) -> str:
            return f"<jobDescription><name>Role</name><value>{said}</value></jobDescription>"

        own = "https://acme.jobs.personio.de/xml"
        english = f"{own}?language=en"
        pages = {
            english: feed((1, "Frontend Engineer", words("Build")), (2, "Buchhalter", "")),
            own: feed((1, "Frontend Engineer", words("Baue")), (2, "Buchhalter", words("Buche"))),
        }
        found, asked = board("personio", pages)
        self.assertEqual([j["text"].splitlines()[0] for j in found], ["Build", "Buche"])
        self.assertEqual(asked, [english, own])

        _, asked = board("personio", {english: feed((1, "Frontend Engineer", words("Build")))})
        self.assertEqual(asked, [english])  # nothing more is asked when every advert has its words

        found, _ = board("personio", {english: pages[english]})  # not there, so asking again would change nothing
        self.assertEqual([j["text"] for j in found][1], "")
        with self.assertRaises(sources.SourceDownError) as down:
            board("personio", {english: pages[english], own: "<html>Back soon</html>"}, why=web.Refusal.ODD)
        self.assertEqual([j["url"][-1] for j in down.exception.jobs], ["1"])  # the board is asked again for the rest

    def test_a_company_with_no_open_jobs_is_an_empty_board(self) -> None:
        """As each platform answers for one, checked against real job boards in December 2026."""
        cases: dict[str, tuple[str, Any]] = {
            "greenhouse": (next(iter(BOARDS["greenhouse"])), {"jobs": [], "meta": {"total": 0}}),
            "ashby": (next(iter(BOARDS["ashby"])), {"jobs": [], "apiVersion": "1"}),
            "lever": ("https://api.lever.co/v0/postings/acme?mode=json", []),
            "workable": (next(iter(BOARDS["workable"])), {"name": "Acme", "jobs": []}),
            "recruitee": (next(iter(BOARDS["recruitee"])), {"offers": []}),
            "teamtailor": ("https://acme.teamtailor.com/jobs.rss", "<rss><channel><title>Acme</title></channel></rss>"),
            "personio": ("https://acme.jobs.personio.de/xml?language=en", "<workzag-jobs/>"),
            "hibob": ("https://acme.careers.hibob.com/api/job-ad", {"jobAdDetails": None}),
        }
        for ats, (url, page) in cases.items():
            with self.subTest(ats):
                self.assertEqual(board(ats, {url: page})[0], [])

    def test_a_platform_gives_a_companys_whole_board_or_is_known_to_give_a_part(self) -> None:
        """Else an open role that its reader leaves out would be marked Closed."""
        whole = {
            *("greenhouse", "ashby", "lever", "workable", "recruitee"),
            *("pinpoint", "teamtailor", "personio", "hibob", "breezy"),
        }
        partial = {ats.removesuffix(":") for ats in job_boards.PARTIAL}
        self.assertEqual(set(platforms.READERS) - whole, partial, "add it to `whole` here, or to job_boards.PARTIAL")
        self.assertEqual(set(platforms.ONE_POSTING), partial)

    def test_an_unknown_board_type_gives_no_listings_and_asks_for_nothing(self) -> None:
        self.assertEqual(board("nosuchboard", {}), ([], []))

    def test_a_careers_page_is_read_by_careers_page_with_the_company_name(self) -> None:
        listing = [{"title": "Frontend Engineer"}]
        with mock.patch.object(careers_pages, "careers_page", return_value=listing) as page:
            self.assertIs(
                platforms.board({"ats": "careers", "slug": "https://acme.test/jobs", "name": "Acme"}), listing
            )
            platforms.board({"ats": "careers", "slug": "https://bolt.test/jobs"})
        self.assertEqual(
            page.call_args_list, [mock.call("https://acme.test/jobs", "Acme"), mock.call("https://bolt.test/jobs", "")]
        )


# What each reader makes of BOARDS: the listings every reader gives, pinned when board() was split.
BOARD_LISTINGS: dict[str, list[dict[str, Any]]] = {
    "greenhouse": [
        {
            "src": "greenhouse",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "London",
            "date": "2026-12-01",
            "url": "https://example.com/gh/1",
            "pay": "60000-80000 GBP (UK); 1-2",
            "employment": "",
            "text": "Build & ship",
            "based": "London, UK",
        },
        {
            "src": "greenhouse",
            "co": "acme",
            "title": "Web Developer",
            "loc": "",
            "date": "",
            "url": "https://example.com/gh/2",
            "pay": "",
            "employment": "",
            "text": "",
            "based": "",
        },
    ],
    "ashby": [
        {
            "src": "ashby",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "Berlin; Paris (Hybrid)",
            "date": "2026-11-30",
            "url": "https://example.com/a/1",
            "pay": "€70K – €90K",
            "employment": "FullTime",
            "text": "Plain text",
            "based": "Germany; France",
            "links": ["https://acme.example"],
        }
    ],
    "lever": [
        {
            "src": "lever",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "Dublin, Cork (remote)",
            "date": "2025-12-01",
            "url": "https://example.com/l/1",
            "pay": "1",
            "employment": "Full-time",
            "text": "About us\nYou Care",
            "based": "Ireland; Web",
            "links": ["https://acme.example"],
        },
        {
            "src": "lever",
            "co": "acme",
            "title": "Web Developer",
            "loc": "",
            "date": "",
            "url": "https://example.com/l/2",
            "pay": "",
            "employment": "",
            "text": "",
            "based": "",
        },
    ],
    "workable": [
        {
            "src": "workable",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "Leeds, United Kingdom (Remote)",
            "date": "2026-12-02",
            "url": "https://example.com/w/1",
            "pay": "",
            "employment": "Full-time",
            "text": "Words",
            "based": "",
        },
        {
            "src": "workable",
            "co": "acme",
            "title": "Web Developer",
            "loc": "",
            "date": "",
            "url": "https://example.com/w/2",
            "pay": "",
            "employment": "",
            "text": "",
            "based": "",
        },
    ],
    "recruitee": [
        {
            "src": "recruitee",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "Porto, Portugal",
            "date": "2026-12-03",
            "url": "https://example.com/r/1",
            "pay": "",
            "employment": "fulltime",
            "text": "Do things. Know things.",
            "based": "",
        }
    ],
    "pinpoint": [
        {
            "src": "pinpoint",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "Bristol (hybrid)",
            "date": "",
            "url": "https://example.com/p/1",
            "pay": "50000-60000 GBP",
            "employment": "full_time",
            "text": "ABC",
            "based": "",
        },
        {
            "src": "pinpoint",
            "co": "acme",
            "title": "Web Developer",
            "loc": "",
            "date": "",
            "url": "https://example.com/p/2",
            "pay": "",
            "employment": "",
            "text": "",
            "based": "",
        },
    ],
    "smartrecruiters": [
        {
            "src": "smartrecruiters",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "Madrid, es (Remote)",
            "date": "2026-12-04",
            "url": "https://jobs.example.com/1",
            "pay": "",
            "employment": "Full-time",
            "text": "First Second",
            "based": "",
        },
        {
            "src": "smartrecruiters",
            "co": "acme",
            "title": "Web Developer",
            "loc": "",
            "date": "",
            "url": "https://jobs.smartrecruiters.com/acme/2",
            "pay": "",
            "employment": "",
            "text": "",
            "based": "",
        },
    ],
    "workday": [
        {
            "src": "workday",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "London (Hybrid)",
            "date": "",
            "url": "https://acme.example.com/job/1",
            "pay": "",
            "employment": "Full time",
            "text": "Hello",
            "based": "",
        },
        {
            "src": "workday",
            "co": "acme",
            "title": "Web Developer",
            "loc": "2 Locations",
            "date": "",
            "url": "https://acme.wd3.myworkdayjobs.com/Careers/job/Web_3",
            "pay": "",
            "employment": "Part time",
            "text": "",
            "based": "",
        },
    ],
    "teamtailor": [
        {
            "src": "teamtailor",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "Oslo Norway hybrid",
            "date": "2026-12-04",
            "url": "https://example.com/t/1",
            "pay": "",
            "employment": "",
            "text": "Words",
            "based": "",
        },
        {
            "src": "teamtailor",
            "co": "acme",
            "title": "Web Developer",
            "loc": "",
            "date": "",
            "url": "",
            "pay": "",
            "employment": "",
            "text": "",
            "based": "",
        },
    ],
    "personio": [
        {
            "src": "personio",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "Munich",
            "date": "2026-12-05",
            "url": "https://acme.jobs.personio.de/job/1",
            "pay": "",
            "employment": "permanent full-time",
            "text": "Build Care\nYears of experience: 3-5",
            "based": "",
        },
        {
            "src": "personio",
            "co": "acme",
            "title": "Web Developer",
            "loc": "",
            "date": "",
            "url": "https://acme.jobs.personio.de/job/2",
            "pay": "",
            "employment": "",
            "text": "All  in  one\nYears of experience:",
            "based": "",
        },
    ],
    "hibob": [
        {
            "src": "hibob",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "London Hybrid United Kingdom",
            "date": "2026-12-06",
            "url": "https://acme.careers.hibob.com/jobs/1",
            "pay": "50000-70000 GBP",
            "employment": "Full time",
            "text": "D\nR\nB",
            "based": "",
        },
        {
            "src": "hibob",
            "co": "acme",
            "title": "Web Developer",
            "loc": "",
            "date": "",
            "url": "https://acme.careers.hibob.com/jobs/2",
            "pay": "",
            "employment": "",
            "text": "",
            "based": "",
        },
    ],
    "breezy": [
        {
            "src": "breezy",
            "co": "acme",
            "title": "Frontend Engineer",
            "loc": "Remote, UK (Remote)",
            "date": "2026-12-07",
            "url": "https://example.com/b/1",
            "pay": "£50k",
            "employment": "Full-Time",
            "text": "",
            "based": "",
        },
        {
            "src": "breezy",
            "co": "acme",
            "title": "Web Developer",
            "loc": "",
            "date": "",
            "url": "https://example.com/b/2",
            "pay": "",
            "employment": "",
            "text": "",
            "based": "",
        },
    ],
}


class LeverPay(unittest.TestCase):
    """Lever's salaryRange table, as its postings API documents it, becomes pay the pay stage can read."""

    def posting(self, **extra: Any) -> dict[str, Any]:
        return {"text": "Frontend Engineer", "hostedUrl": "https://example.com/1", **extra}

    def test_a_yearly_salary_range_reads_as_its_low_and_high(self) -> None:
        salary = {"min": 40000, "max": 60000, "currency": "USD", "interval": "per-year-salary"}
        job = read("lever", [self.posting(salaryRange=salary)])[0]
        self.assertEqual(job["pay"], "40000-60000 USD per year")
        self.assertEqual(figures.read(job, "USD", places.rates({})).yearly, (40000, 60000))

    def test_an_hourly_wage_is_never_read_as_a_salary(self) -> None:
        salary = {"min": 30, "max": 45, "currency": "USD", "interval": "per-hour-wage"}
        job = read("lever", [self.posting(salaryRange=salary)])[0]
        self.assertEqual(job["pay"], "30-45 per hour (USD)")
        self.assertEqual(figures.read(job, "USD", places.rates({})).yearly, (None, None))

    def test_a_monthly_salary_is_read_as_twelve_months_never_as_a_year(self) -> None:
        salary = {"min": 15000, "max": 18000, "currency": "CHF", "interval": "per-month-salary"}
        job = read("lever", [self.posting(salaryRange=salary)])[0]
        self.assertEqual(job["pay"], "15000-18000 per month (CHF)")
        self.assertEqual(figures.read(job, "CHF", places.rates({})).yearly, (180000, 216000))

    def test_a_range_with_missing_parts_leaves_them_out(self) -> None:
        job = read("lever", [self.posting(salaryRange={"max": 60000, "currency": "GBP", "min": None})])[0]
        self.assertEqual(job["pay"], "60000 GBP")

    def test_the_salary_description_is_the_pay_when_there_is_no_range(self) -> None:
        job = read("lever", [self.posting(salaryDescription="£50,000 to £60,000 plus equity")])[0]
        self.assertEqual(job["pay"], "£50,000 to £60,000 plus equity")


class MissingParts(unittest.TestCase):
    """A part a source leaves out is left out of the listing, never written as the word None."""

    def test_board_readers_leave_a_missing_place_or_setup_out_of_the_location(self) -> None:
        cases: list[tuple[str, Any, str]] = [
            ("workable", {"jobs": [{"title": "Dev", "url": "u"}]}, ""),
            (
                "workable",
                {"jobs": [{"title": "Dev", "url": "u", "country": "Spain", "telecommuting": True}]},
                "Spain (Remote)",
            ),
            ("lever", [{"text": "Dev", "hostedUrl": "u"}], ""),
            ("lever", [{"text": "Dev", "hostedUrl": "u", "workplaceType": "remote"}], "(remote)"),
            ("pinpoint", {"data": [{"title": "Dev", "url": "u", "location": {"name": None}}]}, ""),
            (
                "ashby",
                {"jobs": [{"title": "Dev", "jobUrl": "u", "location": "Remote", "secondaryLocations": [{}]}]},
                "Remote",
            ),
            ("breezy", [{"name": "Dev", "url": "u", "location": {"name": None, "is_remote": True}}], "(Remote)"),
        ]
        for ats, payload, loc in cases:
            with self.subTest(ats, loc=loc):
                self.assertEqual(read(ats, payload)[0]["loc"], loc)

    def test_smartrecruiters_leaves_a_missing_city_out_of_the_location(self) -> None:
        listed = [{"name": "Frontend Engineer", "id": "1", "location": {"country": "es"}}]
        self.assertEqual(read("smartrecruiters", {"content": listed, "jobAd": {}})[0]["loc"], "es")

    def test_a_place_that_contains_the_letters_none_is_kept_as_it_is(self) -> None:
        payload = {"jobs": [{"title": "Dev", "url": "u", "city": "Nonesuch", "country": "United Kingdom"}]}
        self.assertEqual(read("workable", payload)[0]["loc"], "Nonesuch, United Kingdom")

    def test_a_pay_range_with_a_missing_currency_or_end_leaves_it_out(self) -> None:
        greenhouse = {
            "jobs": [
                {
                    "title": "Dev",
                    "absolute_url": "u",
                    "pay_input_ranges": [{"min_cents": 6000000, "max_cents": 8000000}],
                }
            ]
        }
        self.assertEqual(read("greenhouse", greenhouse)[0]["pay"], "60000-80000")
        pinpoint = {
            "data": [{"title": "Dev", "url": "u", "compensation_minimum": 50000, "compensation_currency": "GBP"}]
        }
        self.assertEqual(read("pinpoint", pinpoint)[0]["pay"], "50000 GBP")

    def test_feeds_leave_missing_pay_and_places_out(self) -> None:
        with mock.patch.object(web, "get_json", return_value={"jobs": [{"title": "Dev", "minSalary": 50000}]}):
            self.assertEqual(job_feeds.himalayas("dev", 1)[0]["pay"], "50000")
        with mock.patch.object(web, "get_json", return_value=[{"position": "Dev", "url": "u", "salary_min": 50000}]):
            self.assertEqual(job_feeds.remoteok(None)[0]["pay"], "50000 USD")
        jobicy = {"jobs": [{"companyName": "A", "jobTitle": "Dev", "url": "u", "salaryMin": 50000, "salaryMax": None}]}
        with mock.patch.object(web, "get_json", return_value=jobicy):
            self.assertEqual(job_feeds.jobicy("")[0]["pay"], "50000")
        arbeitnow = {"data": [{"title": "Dev", "url": "u", "remote": True, "location": None}]}
        with mock.patch.object(web, "get_json", side_effect=[arbeitnow, {"data": []}, {"data": []}]):
            self.assertEqual(job_feeds.arbeitnow(None)[0]["loc"], "(Remote)")
        workable = {
            "jobs": [
                {"title": "Dev", "url": "u", "locations": ["TELECOMMUTE", "United Kingdom"], "workplace": "remote"}
            ]
        }
        with mock.patch.object(web, "get_json", return_value=workable):
            self.assertEqual(job_feeds.workable_search("dev")[0]["loc"], "TELECOMMUTE; United Kingdom (remote)")

    def test_a_careers_page_salary_with_no_currency_leaves_it_out(self) -> None:
        posting = {"title": "Dev", "baseSalary": {"currency": None, "value": {"minValue": 50000, "maxValue": 60000}}}
        self.assertEqual(careers_pages.posting_job(posting, "https://acme.test/jobs", "Acme")["pay"], "50000-60000")
