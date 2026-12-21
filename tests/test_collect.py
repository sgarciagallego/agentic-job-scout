"""Tests for collect.py: what each job board reader keeps about where a role is."""

from __future__ import annotations

import json
import unittest
from typing import Any
from unittest import mock

from rolecrawl import collect, gate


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


# What Workday's search finds: only titles that could pass the gate are read in full.
WORKDAY_FOUND = [
    {"title": "Frontend Engineer", "externalPath": "/job/Frontend-Engineer_1", "postedOn": None},
    {"title": "Sales Manager", "externalPath": "/job/Sales_2"},
    {"title": "Web Developer", "externalPath": "/job/Web_3", "locationsText": "2 Locations", "timeType": "Part time"},
]


def answered(pages: dict[str, Any]) -> tuple[list[tuple[str, dict[str, Any]]], Any]:
    """A stand-in for common.get that answers from `pages`, and the list of what it was asked."""
    asked: list[tuple[str, dict[str, Any]]] = []

    def get(url: str, **kw: Any) -> str | None:
        asked.append((url, kw))
        page = pages.get(url)
        return page if page is None or isinstance(page, str) else json.dumps(page)

    return asked, get


def board(ats: str, pages: dict[str, Any], slug: str = "acme", **entry: str) -> tuple[list[Any], list[Any]]:
    """The listings `collect.board` makes from `pages`, and every request it made, in order."""
    asked, get = answered(pages)
    with (
        mock.patch.object(collect, "get", side_effect=get),
        mock.patch("rolecrawl.common.get", side_effect=get),
        mock.patch.object(collect, "workday_search", return_value=WORKDAY_FOUND),
    ):
        jobs = collect.board({"ats": ats, "slug": slug, **entry})
    return jobs, [url for url, _ in asked]


class BoardReaders(unittest.TestCase):
    """What each job board reader makes of a board's answer: the listings and the requests, in order."""

    maxDiff = None

    def test_each_board_reader_makes_the_same_listings_from_the_same_answer(self) -> None:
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
        with mock.patch("rolecrawl.common.get", side_effect=get):
            collect.board({"ats": "hibob", "slug": "acme"})
        self.assertEqual(asked[0][1], {"headers": {"companyIdentifier": "acme"}})
        asked, get = answered(BOARDS["workday"])
        with (
            mock.patch("rolecrawl.common.get", side_effect=get),
            mock.patch.object(collect, "workday_search", return_value=WORKDAY_FOUND) as search,
        ):
            collect.board({"ats": "workday", "slug": "acme/wd3/Careers"})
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
            ("hibob", "acme"),
            ("breezy", "https://acme.breezy.hr/json"),
        ]:
            with self.subTest(ats), self.assertRaises(collect.SourceDownError) as down:
                board(ats, {})
            self.assertEqual(down.exception.args, (first,))

    def test_answers_in_an_unexpected_shape_give_no_listings(self) -> None:
        cases: dict[str, dict[str, Any]] = {
            "lever": {"https://api.lever.co/v0/postings/acme?mode=json": {"not": "a list"}},
            "breezy": {"https://acme.breezy.hr/json": {"not": "a list"}},
            "teamtailor": {"https://acme.teamtailor.com/jobs.rss": "<rss><unclosed>"},
            "personio": {"https://acme.jobs.personio.de/xml?language=en": "not xml at all <"},
            "greenhouse": {next(iter(BOARDS["greenhouse"])): {}},
            "hibob": {"https://acme.careers.hibob.com/api/job-ad": {"jobAdDetails": None}},
        }
        for ats, pages in cases.items():
            with self.subTest(ats):
                self.assertEqual(board(ats, pages)[0], [])

    def test_an_unknown_board_type_gives_no_listings_and_asks_for_nothing(self) -> None:
        self.assertEqual(board("nosuchboard", {}), ([], []))

    def test_a_careers_page_is_read_by_careers_page_with_the_company_name(self) -> None:
        listing = [{"title": "Frontend Engineer"}]
        with mock.patch.object(collect, "careers_page", return_value=listing) as page:
            self.assertIs(collect.board({"ats": "careers", "slug": "https://acme.test/jobs", "name": "Acme"}), listing)
            collect.board({"ats": "careers", "slug": "https://bolt.test/jobs"})
        self.assertEqual(
            page.call_args_list, [mock.call("https://acme.test/jobs", "Acme"), mock.call("https://bolt.test/jobs", "")]
        )


# What each reader makes of BOARDS: the listings every reader gives, pinned when board() was split.
BOARD_LISTINGS: dict[str, list[dict[str, str]]] = {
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


class SettingsFirst(unittest.TestCase):
    def test_collect_stops_on_a_settings_mistake_before_printing_anything(self) -> None:
        import contextlib
        import io

        out = io.StringIO()
        with (
            mock.patch.object(collect, "_load", side_effect=SystemExit("config.toml: a mistake")),
            mock.patch.object(collect, "collect") as run,
            mock.patch("sys.argv", ["rolecrawl collect"]),
            contextlib.redirect_stdout(out),
            self.assertRaises(SystemExit),
        ):
            collect.main()
        self.assertEqual(out.getvalue(), "")
        run.assert_not_called()


class LeverPay(unittest.TestCase):
    """Lever's salaryRange table, as its postings API documents it, becomes pay the pay stage can read."""

    def posting(self, **extra: Any) -> dict[str, Any]:
        return {"text": "Frontend Engineer", "hostedUrl": "https://example.com/1", **extra}

    def test_a_yearly_salary_range_reads_as_its_low_and_high(self) -> None:
        salary = {"min": 40000, "max": 60000, "currency": "USD", "interval": "per-year-salary"}
        job = read("lever", [self.posting(salaryRange=salary)])[0]
        self.assertEqual(job["pay"], "40000-60000 USD per year")
        self.assertEqual(gate.pay_range(job, "USD"), (40000, 60000))

    def test_an_hourly_wage_is_never_read_as_a_salary(self) -> None:
        salary = {"min": 30, "max": 45, "currency": "USD", "interval": "per-hour-wage"}
        job = read("lever", [self.posting(salaryRange=salary)])[0]
        self.assertEqual(job["pay"], "30-45 per hour (USD)")
        self.assertEqual(gate.pay_range(job, "USD"), (None, None))

    def test_a_monthly_salary_in_the_yearly_range_is_never_read_as_a_year(self) -> None:
        salary = {"min": 15000, "max": 18000, "currency": "CHF", "interval": "per-month-salary"}
        job = read("lever", [self.posting(salaryRange=salary)])[0]
        self.assertEqual(job["pay"], "15000-18000 per month (CHF)")
        self.assertEqual(gate.pay_range(job, "CHF"), (None, None))

    def test_a_range_with_missing_parts_leaves_them_out(self) -> None:
        job = read("lever", [self.posting(salaryRange={"max": 60000, "currency": "GBP", "min": None})])[0]
        self.assertEqual(job["pay"], "60000 GBP")

    def test_the_salary_description_is_the_pay_when_there_is_no_range(self) -> None:
        job = read("lever", [self.posting(salaryDescription="£50,000 to £60,000 plus equity")])[0]
        self.assertEqual(job["pay"], "£50,000 to £60,000 plus equity")


class PostingDates(unittest.TestCase):
    """Every listing's date is an ISO date, whatever form its source writes it in, or '' when unreadable."""

    def test_an_rfc_822_feed_date_becomes_its_iso_date(self) -> None:
        self.assertEqual(
            collect.job("x", "Acme", "Dev", "", "Fri, 04 Dec 2026 23:30:00 -0500", "u")["date"], "2026-12-04"
        )

    def test_an_iso_date_or_timestamp_keeps_its_calendar_date(self) -> None:
        for given in ("2026-12-01", "2026-12-01T09:00:00Z", "2026-12-01 08:00:00 UTC"):
            with self.subTest(given):
                self.assertEqual(collect.job("x", "Acme", "Dev", "", given, "u")["date"], "2026-12-01")

    def test_an_unreadable_date_is_left_empty_so_the_gate_treats_its_age_as_unknown(self) -> None:
        for given in ("Posted 3 days ago", "2026-13-45", "Fri, 99 Foo", None):
            with self.subTest(given):
                listing = collect.job("x", "Acme", "Dev", "", given, "u")
                self.assertEqual(listing["date"], "")
                self.assertIsNone(gate.age_days(listing))

    def test_a_date_too_large_to_read_is_left_empty_and_never_stops_the_source(self) -> None:
        with mock.patch.object(collect, "parsedate_to_datetime", side_effect=OverflowError("too large")):
            self.assertEqual(collect.posted_on("Fri, 04 Dec 99999999999 10:00:00 +0000"), "")

    def test_we_work_remotely_pub_dates_are_read_as_iso_dates(self) -> None:
        rss = (
            "<rss><channel><item><title>Acme: Frontend Engineer</title>"
            "<pubDate>Tue, 01 Dec 2026 15:04:05 +0000</pubDate><link>https://example.com/1</link></item>"
            "</channel></rss>"
        )
        with mock.patch.object(collect, "get", return_value=rss):
            self.assertEqual(collect.wwr(None)[0]["date"], "2026-12-01")

    def test_a_lever_posting_with_no_created_time_has_no_date(self) -> None:
        posting = {"text": "Frontend Engineer", "hostedUrl": "https://example.com/1"}
        self.assertEqual(read("lever", [posting])[0]["date"], "")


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
        listings = {"content": [{"name": "Frontend Engineer", "id": "1", "location": {"country": "es"}}]}
        with mock.patch.object(collect, "get_json", return_value={}):
            self.assertEqual(read("smartrecruiters", listings)[0]["loc"], "es")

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
        with mock.patch.object(collect, "get_json", return_value={"jobs": [{"title": "Dev", "minSalary": 50000}]}):
            self.assertEqual(collect.himalayas("dev", 1)[0]["pay"], "50000")
        with mock.patch.object(
            collect, "get_json", return_value=[{"position": "Dev", "url": "u", "salary_min": 50000}]
        ):
            self.assertEqual(collect.remoteok(None)[0]["pay"], "50000 USD")
        jobicy = {"jobs": [{"companyName": "A", "jobTitle": "Dev", "url": "u", "salaryMin": 50000, "salaryMax": None}]}
        with mock.patch.object(collect, "get_json", return_value=jobicy):
            self.assertEqual(collect.jobicy("")[0]["pay"], "50000")
        arbeitnow = {"data": [{"title": "Dev", "url": "u", "remote": True, "location": None}]}
        with mock.patch.object(collect, "get_json", side_effect=[arbeitnow, {}, {}]):
            self.assertEqual(collect.arbeitnow(None)[0]["loc"], "(Remote)")
        workable = {
            "jobs": [
                {"title": "Dev", "url": "u", "locations": ["TELECOMMUTE", "United Kingdom"], "workplace": "remote"}
            ]
        }
        with mock.patch.object(collect, "get_json", return_value=workable):
            self.assertEqual(collect.workable_search("dev")[0]["loc"], "TELECOMMUTE; United Kingdom (remote)")

    def test_a_careers_page_salary_with_no_currency_leaves_it_out(self) -> None:
        posting = {"title": "Dev", "baseSalary": {"currency": None, "value": {"minValue": 50000, "maxValue": 60000}}}
        self.assertEqual(collect.posting_job(posting, "https://acme.test/jobs", "Acme")["pay"], "50000-60000")
