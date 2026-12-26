"""Tests for one_advert.py: one advert from its job board, from its own page, or from text that you pasted."""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

from rolecrawl import ats as platforms
from rolecrawl import (
    ats_workday,
    changes,
    gate,
    listings,
    one_advert,
    sources,
    wanted_jobs,
    web,
)

from .support import (
    CFG,
    answered,
    board,
    ld_json,
    one_day,
    seconds,
)

UUID_A, UUID_B = "0b6e3a2c-1111-4c3d-9e8f-123456789abc", "0b6e3a2c-1111-4c3d-9e8f-123456789abd"


def two_postings(ats: str, first: str, second: str) -> dict[str, Any]:
    """A saved answer from a board's reader address holding two postings, at `first` and `second`."""
    shapes: dict[str, tuple[str, Any]] = {
        "greenhouse": (
            "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true&pay_transparency=true",
            {
                "jobs": [
                    {"title": "Frontend Engineer", "absolute_url": first},
                    {"title": "Web Developer", "absolute_url": second},
                ]
            },
        ),
        "ashby": (
            "https://api.ashbyhq.com/posting-api/job-board/acme?includeCompensation=true",
            {"jobs": [{"title": "Frontend Engineer", "jobUrl": first}, {"title": "Web Developer", "jobUrl": second}]},
        ),
        "lever": (
            "https://api.lever.co/v0/postings/acme?mode=json",
            [{"text": "Frontend Engineer", "hostedUrl": first}, {"text": "Web Developer", "hostedUrl": second}],
        ),
        "workable": (
            "https://apply.workable.com/api/v1/widget/accounts/acme?details=true",
            {"jobs": [{"title": "Frontend Engineer", "url": first}, {"title": "Web Developer", "url": second}]},
        ),
        "recruitee": (
            "https://acme.recruitee.com/api/offers/",
            {
                "offers": [
                    {"title": "Frontend Engineer", "careers_url": first},
                    {"title": "Web Developer", "careers_url": second},
                ]
            },
        ),
        "pinpoint": (
            "https://acme.pinpointhq.com/postings.json",
            {"data": [{"title": "Frontend Engineer", "url": first}, {"title": "Web Developer", "url": second}]},
        ),
        "teamtailor": (
            "https://acme.teamtailor.com/jobs.rss",
            (
                f"<rss><channel><item><title>Frontend Engineer</title><link>{first}</link></item>"
                f"<item><title>Web Developer</title><link>{second}</link></item></channel></rss>"
            ),
        ),
        "personio": (
            "https://acme.jobs.personio.de/xml?language=en",
            (
                "<workzag-jobs>"
                f"<position><id>{first}</id><name>Frontend Engineer</name><value>Build</value></position>"
                f"<position><id>{second}</id><name>Web Developer</name><value>Build</value></position></workzag-jobs>"
            ),
        ),
        "hibob": (
            "https://acme.careers.hibob.com/api/job-ad",
            {"jobAdDetails": [{"id": first, "title": "Frontend Engineer"}, {"id": second, "title": "Web Developer"}]},
        ),
        "breezy": (
            "https://acme.breezy.hr/json",
            [{"name": "Frontend Engineer", "url": first}, {"name": "Web Developer", "url": second}],
        ),
    }
    address, answer = shapes[ats]
    return {address: answer}


# For each board a reader reads whole: the address you might give (with tracking parameters, a trailing slash,
# a locale prefix or an apply page), the address its reader gives the posting, and the other posting's.
# Personio and HiBob readers build the address from an id, so the id is what the saved answer holds.
GIVEN: dict[str, tuple[str, str, str]] = {
    "greenhouse": (
        "https://boards.greenhouse.io/acme/jobs/4012345?gh_src=8a7b6c5d1&utm_source=linkedin",
        "https://job-boards.greenhouse.io/acme/jobs/4012345",
        "https://job-boards.greenhouse.io/acme/jobs/4012346",
    ),
    "ashby": (
        f"https://jobs.ashbyhq.com/acme/{UUID_A}/application?utm_source=1234567",
        f"https://jobs.ashbyhq.com/acme/{UUID_A}",
        f"https://jobs.ashbyhq.com/acme/{UUID_B}",
    ),
    "lever": (
        f"https://jobs.lever.co/acme/{UUID_A}/apply?lever-source=LinkedIn",
        f"https://jobs.lever.co/acme/{UUID_A}",
        f"https://jobs.lever.co/acme/{UUID_B}",
    ),
    "workable": (
        "https://apply.workable.com/acme/j/3F4A5B6C7D/",
        "https://apply.workable.com/j/3F4A5B6C7D",
        "https://apply.workable.com/j/3F4A5B6C7E",
    ),
    "recruitee": (
        "https://ACME.recruitee.com/o/frontend-engineer/?source=LinkedIn#apply",
        "https://acme.recruitee.com/o/frontend-engineer",
        "https://acme.recruitee.com/o/frontend-engineer-2",
    ),
    "pinpoint": (
        f"https://acme.pinpointhq.com/en/postings/{UUID_A}?utm_medium=job_board",
        f"https://acme.pinpointhq.com/en/postings/{UUID_A}",
        f"https://acme.pinpointhq.com/en/postings/{UUID_B}",
    ),
    "teamtailor": (
        "https://acme.teamtailor.com/en-GB/jobs/3681317-frontend-engineer/applications/new",
        "https://acme.teamtailor.com/jobs/3681317-frontend-engineer",
        "https://acme.teamtailor.com/jobs/36813170-web-developer",
    ),
    "personio": ("https://acme.jobs.personio.de/job/1234567?language=en&display=en", "1234567", "1234568"),
    "hibob": (f"https://acme.careers.hibob.com/jobs/{UUID_A}", UUID_A, UUID_B),
    "breezy": (
        "https://acme.breezy.hr/p/123456abcdef-frontend-engineer?source=indeed",
        "https://acme.breezy.hr/p/123456abcdef-frontend-engineer",
        "https://acme.breezy.hr/p/123456fedcba-web-developer",
    ),
}


def read_advert(
    url: str, pages: dict[str, Any], page: Any = None, **kw: str
) -> tuple[one_advert.Advert, list[str], Any]:
    """What one_advert.advert makes of `url`, with boards answering from `pages` and the page itself from `page`.

    Returns the advert, every board address asked for, and the stand-in for web.fetch.
    """
    from rolecrawl import web

    asked, get = answered(pages)
    fetched = (
        page
        if isinstance(page, web.Fetched)
        else web.Fetched(page, web.Refusal.NONE if page else web.Refusal.NO_ANSWER)
    )
    with (
        mock.patch.object(web, "get", side_effect=get),
        mock.patch("rolecrawl.web.fetch", return_value=fetched) as fetch,
    ):
        found = one_advert.advert(url, **kw)
    return found, [u for u, _ in asked], fetch


class BoardSlugsChecked(unittest.TestCase):
    """A slug its ATS could never have never becomes a board's address, wherever the board came from."""

    def test_a_board_with_a_bad_slug_is_skipped_without_a_request(self) -> None:
        for ats, slug in (("recruitee", "x.example/?"), ("ashby", "../x"), ("workday", "x.example/wd1/s")):
            with self.subTest(ats), self.assertRaises(ValueError), self.assertLogs("rolecrawl.ats", "WARNING"):
                board(ats, {}, slug=slug)

    def test_an_advert_address_with_an_odd_slug_tries_the_page_and_never_the_board(self) -> None:
        for url in (
            "https://jobs.ashbyhq.com/..%2F..%2Fx/1234567",
            # The two that are asked for the one posting, and not for their whole board
            "https://jobs.smartrecruiters.com/..%2F..%2Fx/743999900097990-frontend-engineer",
            "https://acme.wd1.myworkdayjobs.com/..%2F..%2Fx/job/London/Frontend_R-1234567",
        ):
            with self.subTest(url):
                found, asked, fetch = read_advert(url, {})
                self.assertEqual(asked, [])
                fetch.assert_called_once()
                self.assertNotEqual(found.route, one_advert.Route.BOARD)


class OneAdvertFromABoard(unittest.TestCase):
    """An address on a board rolecrawl reads goes through that board's reader, and the posting is picked out."""

    def test_each_board_reader_picks_out_the_posting_and_keeps_the_readers_address(self) -> None:
        for ats, (given, mine, other) in GIVEN.items():
            with self.subTest(ats):
                found, _, fetch = read_advert(given, two_postings(ats, mine, other))
                self.assertEqual(found.outcome, one_advert.Outcome.FOUND)
                self.assertEqual(found.route, one_advert.Route.BOARD)
                assert found.job is not None
                self.assertEqual(found.job["title"], "Frontend Engineer")
                self.assertEqual(found.board, {"ats": ats, "slug": "acme"})
                # The same listing a run's crawl of that board makes, address and all
                crawl, _ = board(ats, two_postings(ats, mine, other))
                self.assertIn(found.job, crawl)
                self.assertEqual(found.others, crawl)
                fetch.assert_not_called()

    def test_a_posting_no_longer_on_the_board_is_never_taken_for_another(self) -> None:
        cases = {
            # Ids that share a prefix with the one given: 3681317 against 36813170, 123456abcdef against 123456fedcba
            "teamtailor": (
                "https://acme.teamtailor.com/jobs/3681317-frontend-engineer",
                "https://acme.teamtailor.com/jobs/36813170-web-developer",
            ),
            "breezy": (
                "https://acme.breezy.hr/p/123456abcdef-frontend-engineer",
                "https://acme.breezy.hr/p/123456fedcba-web-developer",
            ),
            "greenhouse": (
                "https://boards.greenhouse.io/acme/jobs/4012345",
                "https://job-boards.greenhouse.io/acme/jobs/40123456",
            ),
        }
        for ats, (given, other) in cases.items():
            with self.subTest(ats):
                found, _, fetch = read_advert(given, two_postings(ats, other, other + "-2"))
                self.assertEqual(found.outcome, one_advert.Outcome.NO_ANSWER)  # the page itself was tried next
                self.assertIsNone(found.job)
                fetch.assert_called_once_with(given)

    def test_digits_in_the_boards_own_name_never_match_every_posting(self) -> None:
        pages = {
            "https://boards-api.greenhouse.io/v1/boards/acme2024123456/jobs?content=true&pay_transparency=true": {
                "jobs": [
                    {
                        "title": "Frontend Engineer",
                        "absolute_url": "https://job-boards.greenhouse.io/acme2024123456/jobs/1",
                    },
                    {
                        "title": "Web Developer",
                        "absolute_url": "https://job-boards.greenhouse.io/acme2024123456/jobs/2",
                    },
                ]
            }
        }
        found, _, _ = read_advert("https://job-boards.greenhouse.io/acme2024123456/jobs/7654321", pages)
        self.assertEqual(found.outcome, one_advert.Outcome.NO_ANSWER)

    def test_digits_in_the_boards_own_name_never_match_its_only_posting(self) -> None:
        pages = {
            "https://boards-api.greenhouse.io/v1/boards/acme2024123456/jobs?content=true&pay_transparency=true": {
                "jobs": [
                    {"title": "Web Developer", "absolute_url": "https://job-boards.greenhouse.io/acme2024123456/jobs/1"}
                ]
            }
        }
        found, _, _ = read_advert("https://job-boards.greenhouse.io/acme2024123456/jobs/7654321", pages)
        self.assertEqual((found.outcome, found.job), (one_advert.Outcome.NO_ANSWER, None))

    def test_an_apply_page_under_a_postings_address_picks_that_posting(self) -> None:
        cases = {
            "breezy": (
                "https://acme.breezy.hr/p/54b80fa53f6d-ux-strategist/apply",
                "https://acme.breezy.hr/p/54b80fa53f6d-ux-strategist",
                "https://acme.breezy.hr/p/54b80fa53f6e-ux-strategist-2",
            ),
            "recruitee": (
                "https://acme.recruitee.com/o/frontend-engineer/c/new?source=x",
                "https://acme.recruitee.com/o/frontend-engineer",
                "https://acme.recruitee.com/o/frontend-engineer-2",
            ),
        }
        for ats, (given, mine, other) in cases.items():
            with self.subTest(ats):
                found, _, fetch = read_advert(given, two_postings(ats, mine, other))
                assert found.job is not None
                self.assertEqual((found.job["url"], found.route), (mine, one_advert.Route.BOARD))
                fetch.assert_not_called()
        # Only at a "/": frontend-engineer-2's apply page is never frontend-engineer's
        given = "https://acme.recruitee.com/o/frontend-engineer-2/c/new"
        found, _, _ = read_advert(
            given, two_postings("recruitee", cases["recruitee"][1], "https://acme.recruitee.com/o/x")
        )
        self.assertIsNone(found.job)

    def test_two_postings_at_the_same_address_match_neither(self) -> None:
        page = "https://acme.example/careers"
        found, _, _ = read_advert(
            "https://boards.greenhouse.io/acme/jobs/4012345", two_postings("greenhouse", page, page)
        )
        self.assertIsNone(found.job)
        self.assertIsNone(one_advert.pick(page, [{"url": page}, {"url": page + "/"}]))

    def test_a_board_that_gives_no_answer_or_a_broken_one_tries_the_page_itself(self) -> None:
        given = GIVEN["lever"][0]
        for pages in ({}, {"https://api.lever.co/v0/postings/acme?mode=json": [{"hostedUrl": "x"}]}):
            with self.subTest(pages=pages):
                found, _, fetch = read_advert(given, pages)
                fetch.assert_called_once_with(given)
                self.assertEqual(found.outcome, one_advert.Outcome.NO_ANSWER)

    def test_a_board_address_whose_reader_misses_still_names_its_board_when_the_page_is_read(self) -> None:
        given = GIVEN["lever"][0]
        found, _, fetch = read_advert(given, {}, ld_json({"title": "Frontend Engineer", "url": given}))
        fetch.assert_called_once_with(given)
        self.assertEqual(
            (found.outcome, found.route, found.board),
            (one_advert.Outcome.FOUND, one_advert.Route.CAREERS, {"ats": "lever", "slug": "acme"}),
        )

    def test_a_workday_advert_is_read_from_the_details_address_built_from_its_path(self) -> None:
        self.enterContext(one_day(ats_workday))
        detail = {
            "title": "Frontend Engineer",
            "location": "London",
            "externalUrl": "https://acme.wd3.myworkdayjobs.com/Careers/job/London/Frontend-Engineer_R-1234567",
            "postedOn": "Posted Today",
        }
        api = "https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Careers/job/London/Frontend-Engineer_R-1234567"
        given = "https://acme.wd3.myworkdayjobs.com/en-US/Careers/job/London/Frontend-Engineer_R-1234567/apply?source=x"
        found, asked, _ = read_advert(given, {api: {"jobPostingInfo": detail}})
        self.assertEqual(asked, [api])  # no search: the reader would skip a title outside your job_titles
        self.assertEqual(
            (found.outcome, found.route, found.board),
            (one_advert.Outcome.FOUND, one_advert.Route.BOARD, {"ats": "workday", "slug": "acme/wd3/Careers"}),
        )
        assert found.job is not None
        # A run's crawl of the same board makes the same listing
        search = [
            {
                "title": "Frontend Engineer",
                "externalPath": "/job/London/Frontend-Engineer_R-1234567",
                "postedOn": "Posted Today",
            }
        ]
        _asked_crawl, get = answered({api: {"jobPostingInfo": detail}})
        with (
            mock.patch("rolecrawl.web.get", side_effect=get),
            mock.patch.object(ats_workday, "workday_search", return_value=search),
            mock.patch.object(wanted_jobs, "title_ok", return_value=True),
        ):
            self.assertEqual(platforms.board({"ats": "workday", "slug": "acme/wd3/Careers"}), [found.job])
        self.assertEqual(found.job["url"], detail["externalUrl"])

    def test_a_workday_advert_without_a_posting_path_or_details_tries_the_page_itself(self) -> None:
        for given in (
            "https://acme.wd3.myworkdayjobs.com/en-US/Careers",
            "https://acme.wd3.myworkdayjobs.com/Careers/job/London/Gone_R-1",
        ):
            with self.subTest(given):
                found, _, fetch = read_advert(given, {})
                fetch.assert_called_once_with(given)
                self.assertEqual(found.outcome, one_advert.Outcome.NO_ANSWER)

    def test_a_smartrecruiters_advert_is_read_from_its_own_api_address(self) -> None:
        detail = {
            "id": "743999900097990",
            "name": "Frontend Engineer",
            "location": {"city": "Madrid", "country": "es"},
            "postingUrl": "https://jobs.smartrecruiters.com/Acme/743999900097990-frontend-engineer",
            "jobAd": {"sections": {"a": {"text": "Words"}}},
        }
        api = "https://api.smartrecruiters.com/v1/companies/Acme/postings/743999900097990"
        given = "https://jobs.smartrecruiters.com/Acme/743999900097990-frontend-engineer?trid=abc"
        found, asked, _ = read_advert(given, {api: detail})
        self.assertEqual(asked, [api])
        assert found.job is not None
        self.assertEqual(
            (found.route, found.board), (one_advert.Route.BOARD, {"ats": "smartrecruiters", "slug": "Acme"})
        )
        # A run's crawl makes the same listing from the same details
        listed = {"content": [detail | {"ref": api}]}
        _, get = answered({"https://api.smartrecruiters.com/v1/companies/Acme/postings?limit=100": listed, api: detail})
        with (
            mock.patch.object(web, "get", side_effect=get),
            mock.patch.object(wanted_jobs, "title_ok", return_value=True),
        ):
            self.assertEqual(platforms.board({"ats": "smartrecruiters", "slug": "Acme"}), [found.job])


SHORT, FULL = GIVEN["workable"][1], GIVEN["workable"][0]  # Workable's two links to one advert


PLACES = (("Paris", "France"), ("Berlin", "Germany"), ("Leeds", "United Kingdom"), ("", "Spain"))


def listed_once_a_place(*over: dict[str, Any], places: Any = PLACES) -> dict[str, Any]:
    """A saved answer from Workable's list, which gives one job once for each place, each at the same short link.

    Each of `over` changes the entry in the same position. Another job comes last.
    """
    same = {"title": "Frontend Engineer", "url": SHORT, "description": "Fully remote.", "telecommuting": True}
    jobs = [same | {"city": city, "country": country} for city, country in places]
    for n, changed in enumerate(over):
        jobs[n] |= changed
    other = {"title": "Web Developer", "url": GIVEN["workable"][2], "description": "Words"}
    return {"https://apply.workable.com/api/v1/widget/accounts/acme?details=true": {"jobs": [*jobs, other]}}


def drawn_by_script(leads_to: str) -> Any:
    """What web.fetch gives for a Workable page: no markup, and the address that answered in the end."""
    return web.Fetched("<html><script src='app.js'></script></html>", url=leads_to)


class OneAdvertListedOnceAPlace(unittest.TestCase):
    """Workable lists one job once for each place, all at one short link, which names no company."""

    def test_its_full_link_and_its_short_one_both_give_the_advert_with_every_place(self) -> None:
        pages = listed_once_a_place()
        for given in (FULL, SHORT, SHORT + "/?utm_source=x"):
            with self.subTest(given):
                found, asked, fetch = read_advert(given, pages, drawn_by_script(FULL))
                self.assertEqual((found.outcome, found.route), (one_advert.Outcome.FOUND, one_advert.Route.BOARD))
                assert found.job is not None
                self.assertEqual((found.job["title"], found.job["text"]), ("Frontend Engineer", "Fully remote."))
                self.assertEqual(found.job["url"], SHORT)  # as a run's crawl names it
                self.assertEqual(
                    found.job["loc"],
                    "Paris, France (Remote); Berlin, Germany (Remote); Leeds, United Kingdom (Remote); Spain (Remote)",
                )
                self.assertEqual(found.board, {"ats": "workable", "slug": "acme"})
                self.assertEqual(asked, list(pages))
                self.assertEqual(fetch.call_count, 0 if given == FULL else 1)  # the full link names its company

    def test_entries_at_one_address_that_differ_in_title_or_text_give_none(self) -> None:
        for what, over in (
            ("title", [{"title": "Web Engineer"}]),
            ("text", [{}, {}, {"description": "Fully remote, in Leeds."}]),
            ("no text to tell by", [{"description": ""}] * len(PLACES)),
        ):
            for given in (FULL, SHORT):
                with self.subTest(what, given=given):
                    found, _, _ = read_advert(given, listed_once_a_place(*over), drawn_by_script(FULL))
                    self.assertEqual((found.outcome, found.job), (one_advert.Outcome.NO_POSTING, None))

    def test_one_that_is_no_longer_listed_still_gives_none(self) -> None:
        gone = "3F4A5B6C70"
        for given in (FULL, SHORT):
            with self.subTest(given):
                url, full = given.replace("3F4A5B6C7D", gone), FULL.replace("3F4A5B6C7D", gone)
                pages = listed_once_a_place()
                found, asked, _ = read_advert(url, pages, drawn_by_script(full))
                self.assertEqual((found.outcome, found.job), (one_advert.Outcome.NO_POSTING, None))
                self.assertEqual(asked, list(pages))  # its list is read once, not again for the page

    def test_markup_on_a_workable_page_is_taken_only_when_its_own_address_holds_the_code_of_the_link(self) -> None:
        pages: dict[str, Any] = {next(iter(listed_once_a_place())): {"jobs": []}}
        another = {"title": "Web Developer", "url": GIVEN["workable"][2]}
        for given in (FULL, SHORT):
            for markup in (
                another,
                another | {"url": FULL.replace("7D", "7D0")},
                another | {"url": f"https://acme.example/3F4A5B6C7D?from={FULL}"},
                {"title": "Web Developer"},  # it says of no job that it is this one
            ):
                with self.subTest(given, markup=markup):
                    page = web.Fetched(ld_json(markup), url=FULL)
                    found, _, _ = read_advert(given, pages, page)
                    self.assertEqual((found.outcome, found.job), (one_advert.Outcome.NO_POSTING, None))
            for mine in (FULL, SHORT):
                with self.subTest(given, mine=mine):
                    right = {"title": "Frontend Engineer", "url": mine}
                    page = web.Fetched(ld_json(another, right), url=FULL)
                    found, _, _ = read_advert(given, pages, page)
                    self.assertEqual((found.outcome, found.route), (one_advert.Outcome.FOUND, one_advert.Route.CAREERS))
                    assert found.job is not None
                    self.assertEqual((found.job["title"], found.job["url"]), ("Frontend Engineer", mine))
                    self.assertEqual(found.board, {"ats": "workable", "slug": "acme"})

    def test_a_short_link_that_leads_to_no_company_asks_no_board(self) -> None:
        for leads_to in (
            SHORT,  # it leads nowhere, and "j" is no company
            "https://apply.workable.com/..%2F..%2Fx/j/3F4A5B6C7D/",
            "https://apply.workable.com/j/",
            "https://www.workable.example/oops",
            "",
        ):
            with self.subTest(leads_to):
                found, asked, _ = read_advert(SHORT, listed_once_a_place(), drawn_by_script(leads_to))
                self.assertEqual((found.outcome, asked), (one_advert.Outcome.NO_POSTING, []))

    def test_pasted_text_for_a_short_link_names_no_board_and_keeps_the_address_a_run_gives_it(self) -> None:
        found, asked, fetch = read_advert(SHORT + "/?utm_source=x", {}, text="Frontend Engineer")
        assert found.job is not None
        self.assertEqual((found.job["co"], found.job["url"], found.board), ("apply.workable.com", SHORT, None))
        self.assertEqual(asked, [])
        fetch.assert_not_called()

    def test_the_gate_judges_it_as_it_judges_the_entries_a_run_reads(self) -> None:
        for listed, passes in (
            (PLACES, True),  # one of them is open to someone in the UK, wherever it stands
            (PLACES[::-1], True),
            (PLACES[:2], False),
        ):
            with self.subTest(listed):
                pages = listed_once_a_place(places=listed)
                found, _, _ = read_advert(FULL, pages)
                assert found.job is not None
                crawl = [j for j in board("workable", pages)[0] if j["url"] == SHORT]
                self.assertEqual(len(gate.gate(crawl, CFG, set(), set())[0]), int(passes))
                self.assertEqual(gate.drop_reason(found.job, gate.Rules(CFG)), None if passes else "remote elsewhere")

    def test_the_next_run_does_not_take_it_for_an_edited_advert(self) -> None:
        pages = listed_once_a_place()
        found, _, _ = read_advert(FULL, pages)
        assert found.job is not None
        kept: dict[str, dict[str, str]] = {}
        changes.remember([found.job | {"verdict": {"decision": "include"}}], kept)
        crawl, _ = board("workable", pages)
        self.assertEqual(changes.flag_edited(crawl, {SHORT}, kept), [])

    def test_a_careers_page_that_marks_up_a_job_once_a_place_gives_it_with_each_place_and_its_pay(self) -> None:
        def posting(country: str, currency: str, high: int) -> dict[str, Any]:
            return {
                "title": "Frontend Engineer",
                "description": "Words",
                "jobLocation": [{"address": {"addressCountry": country}}],
                "baseSalary": {"currency": currency, "value": {"minValue": 70000, "maxValue": high}},
            }

        page = ld_json(
            posting("United States", "USD", 90000),
            posting("United Kingdom", "GBP", 80000),
            {"title": "Web Developer", "url": "https://acme.example/jobs/2"},
        )
        found, _, _ = read_advert("https://acme.example/jobs/1", {}, page)
        assert found.job is not None
        self.assertEqual([j["loc"] for j in found.others], ["United States", "United Kingdom"])  # for add.gate_it
        relative = [posting(country, "GBP", 80000) | {"url": "/jobs/123456"} for country in ("France", "Spain")]
        odd, _, _ = read_advert("https://acme.example/jobs/123456", {}, ld_json(*relative))
        assert odd.job is not None
        self.assertEqual(
            one_advert.entries_of(odd.job, odd.others), odd.others
        )  # each is still known as one of its own
        self.assertEqual({j["url"] for j in odd.others}, {"https://acme.example/jobs/123456"})
        self.assertEqual(found.job["loc"], "United States; United Kingdom")
        self.assertEqual(found.job["pay"], "70000-90000 USD; 70000-80000 GBP")

    def test_its_places_are_cut_at_the_length_of_any_other_place(self) -> None:
        many = [("Town" * 20 + str(n), "France") for n in range(200)]
        found, _, _ = read_advert(FULL, listed_once_a_place(places=many))
        assert found.job is not None
        self.assertEqual(len(found.job["loc"]), listings.MAX_FACT)


class OneAdvertFromItsPage(unittest.TestCase):
    """An address on no board rolecrawl reads is read for its JobPosting markup, through web.fetch."""

    def test_a_page_with_one_posting_gives_that_posting(self) -> None:
        page = ld_json(
            {
                "title": "Frontend Engineer",
                "hiringOrganization": {"name": "Acme"},
                "url": "https://acme.example/jobs/frontend",
            }
        )
        found, _, fetch = read_advert("https://acme.example/jobs/frontend?ref=x", {}, page)
        fetch.assert_called_once_with("https://acme.example/jobs/frontend?ref=x")
        self.assertEqual(
            (found.outcome, found.route, found.board), (one_advert.Outcome.FOUND, one_advert.Route.CAREERS, None)
        )
        assert found.job is not None
        self.assertEqual(
            (found.job["src"], found.job["co"], found.job["url"]),
            ("careers", "Acme", "https://acme.example/jobs/frontend"),
        )

    def test_a_page_with_several_postings_gives_the_one_at_the_address(self) -> None:
        page = ld_json(
            {"title": "Web Developer", "url": "https://acme.example/jobs/web"},
            {"title": "Frontend Engineer", "url": "https://acme.example/jobs/frontend"},
        )
        found, _, _ = read_advert("https://acme.example/jobs/frontend/", {}, page)
        assert found.job is not None
        self.assertEqual(found.job["title"], "Frontend Engineer")
        found, _, _ = read_advert("https://acme.example/jobs", {}, page)
        self.assertEqual((found.outcome, found.job), (one_advert.Outcome.NO_POSTING, None))

    def test_a_page_with_no_posting_asks_for_the_text(self) -> None:
        found, _, _ = read_advert("https://acme.example/jobs/frontend", {}, "<html>Apply now</html>")
        self.assertEqual(found.outcome, one_advert.Outcome.NO_POSTING)

    def test_a_posting_whose_own_address_is_not_http_keeps_the_address_given(self) -> None:
        for odd in ("javascript:alert(1)", "/jobs/frontend", ""):
            with self.subTest(odd):
                page = ld_json({"title": "Frontend Engineer", "url": odd})
                found, _, _ = read_advert("https://acme.example/jobs/frontend", {}, page)
                assert found.job is not None
                self.assertEqual(found.job["url"], "https://acme.example/jobs/frontend")

    def test_a_himalayas_page_keeps_the_link_given_whatever_its_markup_names(self) -> None:
        page = ld_json({"title": "Frontend Engineer", "url": "https://jobs.ashbyhq.com/acme/1"})
        found, _, _ = read_advert("https://himalayas.app/companies/acme/jobs/dev", {}, page)
        assert found.job is not None
        self.assertEqual(found.job["url"], "https://himalayas.app/companies/acme/jobs/dev")

    def test_a_greenhouse_board_embedded_on_an_employers_page_is_read_as_greenhouse(self) -> None:
        given = "https://acme.example/careers?gh_jid=4012345&utm_source=x"
        page = '<div id="grnhse_app"></div><script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>'
        canonical = "https://acme.example/careers?gh_jid=4012345"
        found, _, _ = read_advert(
            given, two_postings("greenhouse", canonical, "https://acme.example/careers?gh_jid=4012346"), page
        )
        self.assertEqual((found.route, found.board), (one_advert.Route.BOARD, {"ats": "greenhouse", "slug": "acme"}))
        assert found.job is not None
        self.assertEqual(found.job["url"], canonical)

    def test_an_embedded_greenhouse_board_without_the_posting_falls_back_to_the_markup(self) -> None:
        given = "https://acme.example/careers?gh_jid=4012345"
        page = '<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>' + ld_json(
            {"title": "Frontend Engineer"}
        )
        found, _, _ = read_advert(
            given,
            two_postings(
                "greenhouse",
                "https://acme.example/careers?gh_jid=1111111",
                "https://acme.example/careers?gh_jid=2222222",
            ),
            page,
        )
        self.assertEqual(found.route, one_advert.Route.CAREERS)
        assert found.job is not None
        self.assertEqual(found.job["url"], given)

    def test_each_refusal_and_failure_of_the_page_has_its_own_outcome(self) -> None:
        from rolecrawl import web

        cases = {
            web.Refusal.ROBOTS: one_advert.Outcome.ROBOTS,
            web.Refusal.NO_RULES: one_advert.Outcome.ROBOTS,
            web.Refusal.BUSY: one_advert.Outcome.NO_ANSWER,
            web.Refusal.GONE: one_advert.Outcome.NO_ANSWER,
            web.Refusal.TOO_LONG: one_advert.Outcome.TOO_LONG,
            web.Refusal.NOT_PUBLIC: one_advert.Outcome.NOT_PUBLIC,
            web.Refusal.UNREACHED: one_advert.Outcome.UNREACHED,
            web.Refusal.NO_ANSWER: one_advert.Outcome.NO_ANSWER,
            web.Refusal.REFUSED: one_advert.Outcome.NO_ANSWER,
            web.Refusal.NOT_WEB: one_advert.Outcome.BAD_ADDRESS,
        }
        for refused, outcome in cases.items():
            with self.subTest(refused):
                found, _, _ = read_advert("https://acme.example/jobs/1", {}, web.Fetched(None, refused))
                self.assertEqual((found.outcome, found.job, found.route), (outcome, None, None))
        self.assertEqual(set(one_advert.REFUSED), set(web.Refusal))


PASTED_FROM = "https://acme.example/jobs/1"


class OneAdvertNeverFetched(unittest.TestCase):
    """Never-read sites and pasted text: nothing is fetched."""

    def test_an_address_on_a_never_read_site_asks_for_the_text_and_fetches_nothing(self) -> None:
        for url in (
            "https://www.linkedin.com/jobs/view/4012345678",
            "https://uk.linkedin.com/jobs/view/frontend-4012345678",
            "https://uk.indeed.com/viewjob?jk=abc",
            "https://www.indeed.co.uk/viewjob?jk=abc",
            "https://www.glassdoor.co.uk/job-listing/x",
            "https://www.levels.fyi/jobs?jobId=123",
            "https://levels.fyi/jobs",
        ):
            with self.subTest(url):
                found, asked, fetch = read_advert(url, {})
                self.assertEqual((found.outcome, found.job), (one_advert.Outcome.NEVER_READ, None))
                self.assertEqual(asked, [])
                fetch.assert_not_called()

    def test_a_careers_page_on_a_never_read_site_is_never_fetched(self) -> None:
        entry = {"ats": "careers", "slug": "https://www.glassdoor.co.uk/Jobs/acme", "name": "Acme"}
        with mock.patch.object(web, "get") as fetch, self.assertRaises(sources.SourceDownError):
            platforms.board(entry)
        fetch.assert_not_called()

    def test_a_site_whose_name_only_ends_like_a_never_read_one_is_read(self) -> None:
        found, _, fetch = read_advert("https://notlinkedin.com/jobs/1", {}, ld_json({"title": "Frontend Engineer"}))
        fetch.assert_called_once()
        self.assertEqual(found.outcome, one_advert.Outcome.FOUND)

    def test_pasted_text_is_used_as_given_with_its_first_line_as_the_title(self) -> None:
        text = "\n\n  Senior Frontend Engineer  \nWe use React.\n<script>hidden()</script>Remote in the UK."
        found, asked, fetch = read_advert("https://www.linkedin.com/jobs/view/4012345678", {}, text=text)
        self.assertEqual(asked, [])
        fetch.assert_not_called()
        self.assertEqual(
            (found.outcome, found.route, found.board, found.others),
            (one_advert.Outcome.FOUND, one_advert.Route.PASTED, None, []),
        )
        assert found.job is not None
        self.assertEqual(found.job["title"], "Senior Frontend Engineer")
        self.assertEqual(found.job["src"], "pasted")
        self.assertEqual(found.job["url"], "https://www.linkedin.com/jobs/view/4012345678")
        self.assertEqual(found.job["loc"], "")
        self.assertIn("We use React.", found.job["text"])
        self.assertNotIn("hidden()", found.job["text"])

    def test_pasted_text_on_a_board_address_reads_no_board(self) -> None:
        found, asked, fetch = read_advert(
            GIVEN["lever"][0], two_postings("lever", *GIVEN["lever"][1:]), text="Frontend Engineer"
        )
        self.assertEqual((asked, found.route), ([], one_advert.Route.PASTED))
        fetch.assert_not_called()

    def test_pasted_text_on_a_board_address_is_named_as_a_crawl_of_that_board_names_it(self) -> None:
        for given, company, address in (
            (GIVEN["lever"][0], "acme", GIVEN["lever"][0].split("?")[0]),
            (
                "https://jobs.smartrecruiters.com/Acme/743999900097990-frontend?trid=x",
                "Acme",
                "https://jobs.smartrecruiters.com/Acme/743999900097990-frontend",
            ),
            (
                "https://acme.wd3.myworkdayjobs.com/Careers/job/London/Dev_R-1",
                "acme",
                "https://acme.wd3.myworkdayjobs.com/Careers/job/London/Dev_R-1",
            ),
            ("https://uk.indeed.com/viewjob?jk=abc", "uk.indeed.com", "https://uk.indeed.com/viewjob?jk=abc"),
        ):
            with self.subTest(given):
                found, _, _ = read_advert(given, {}, text="Frontend Engineer")
                assert found.job is not None
                self.assertEqual((found.job["co"], found.job["url"]), (company, address))

    def test_pasted_text_on_a_board_address_names_that_board_and_on_any_other_address_none(self) -> None:
        for given, its_board in (
            (GIVEN["lever"][0], {"ats": "lever", "slug": "acme"}),
            ("https://acme.example/jobs/1", None),
            ("https://www.linkedin.com/jobs/view/4012345678", None),
        ):
            with self.subTest(given):
                found, _, _ = read_advert(given, {}, text="Frontend Engineer")
                self.assertEqual((found.route, found.board), (one_advert.Route.PASTED, its_board))

    def test_a_pasted_title_is_cut_to_120_characters(self) -> None:
        found, _, _ = read_advert("https://acme.example/1", {}, text="x" * 300)
        assert found.job is not None
        self.assertEqual(len(found.job["title"]), one_advert.TITLE_MAX)

    def test_a_pasted_title_and_the_first_line_of_the_advert_lose_the_markdown_round_them(self) -> None:
        for first, title in (
            ("## Senior Platform Engineer", "Senior Platform Engineer"),
            ("# Senior Platform Engineer #", "Senior Platform Engineer"),
            ("   ###\tSenior Platform Engineer ###  ", "Senior Platform Engineer"),
            ("**Senior Platform Engineer**", "Senior Platform Engineer"),
            ("_Senior Platform Engineer_", "Senior Platform Engineer"),
            ("## ***Senior Platform Engineer***", "Senior Platform Engineer"),
            ("## **_Senior Platform Engineer_** ##", "Senior Platform Engineer"),
            ("**## Senior Platform Engineer**", "Senior Platform Engineer"),
            ("## C#", "C#"),
            ("## **C# Engineer**", "C# Engineer"),
        ):
            with self.subTest(first):
                found, _, _ = read_advert(PASTED_FROM, {}, text=f"\n\n{first}\n\n## About **you**\nWe use C#.")
                assert found.job is not None
                self.assertEqual(found.job["title"], title)
                self.assertEqual(found.job["text"], f"{title}\n## About **you**\nWe use C#.")

    def test_a_pasted_title_that_only_contains_such_a_mark_keeps_it(self) -> None:
        for title in (
            "C# Engineer",
            "Engineer (C++ / F#)",
            "Engineer, C#",
            "#1 Agency: Engineer",
            "Engineer #2",
            "**Senior** Engineer, **Remote**",
            "*Engineer* or *Designer*",
            "Engineer*",
            "Engineer, snake_case_",
        ):
            with self.subTest(title):
                found, _, _ = read_advert(PASTED_FROM, {}, text=f"{title}\nWe use React.")
                assert found.job is not None
                self.assertEqual((found.job["title"], found.job["text"]), (title, f"{title}\nWe use React."))

    def test_a_line_with_no_words_is_no_pasted_title_and_the_advert_begins_with_the_title(self) -> None:
        for above in ("##", "## ##", "***", "* * *", "---", "## ***", "**---**", "##\n\n***\n  ---  "):
            with self.subTest(above):
                found, _, _ = read_advert(PASTED_FROM, {}, text=f"{above}\n## Engineer\n***\nWe use React.")
                assert found.job is not None
                self.assertEqual((found.job["title"], found.job["text"]), ("Engineer", "Engineer\n***\nWe use React."))
                self.assertEqual(read_advert(PASTED_FROM, {}, text=above)[0].outcome, one_advert.Outcome.EMPTY_TEXT)

    def test_a_pasted_title_in_any_script_has_words(self) -> None:
        for title in ("工程师", "Инженер", "مهندس", "٣", "7"):
            with self.subTest(title):
                found, _, _ = read_advert(PASTED_FROM, {}, text=f"***\n## {title}\nReact.")
                assert found.job is not None
                self.assertEqual((found.job["title"], found.job["text"]), (title, f"{title}\nReact."))

    def test_a_pasted_title_ends_where_its_line_does_whatever_ends_it(self) -> None:
        for end in ("\n", "\r\n", "\r", "\v", "\f", "\x1c", "\u2028", "&#12;"):
            with self.subTest(end):
                found, _, _ = read_advert(PASTED_FROM, {}, text=f"## Engineer{end}We use React.")
                assert found.job is not None
                self.assertEqual(found.job["title"], "Engineer")
                self.assertRegex(found.job["text"], r"\AEngineer[\n\u2028]We use React\.\Z")

    def test_a_long_pasted_title_loses_its_marks_before_it_is_cut_and_is_whole_in_the_advert(self) -> None:
        found, _, _ = read_advert(PASTED_FROM, {}, text=f"## **{'x' * 300}**\nWe use React.")
        assert found.job is not None
        self.assertEqual(found.job["title"], "x" * one_advert.TITLE_MAX)
        self.assertEqual(found.job["text"], f"{'x' * 300}\nWe use React.")

    def test_a_pasted_first_line_made_of_marks_is_read_at_once(self) -> None:
        for line in ("# " * 90_000, "#" + " " * 150_000 + "x", "*_" * 90_000, "#" * 150_000, "# x" + " #" * 90_000):
            with self.subTest(line[:10]):
                self.assertLess(seconds(lambda: one_advert.plain_title(line)), 1)  # noqa: B023 - called at once

    def test_the_company_of_pasted_text_is_the_one_given_else_the_host_without_www(self) -> None:
        for company, url, expected in (
            ("Acme Ltd", "https://www.acme.example/jobs/1", "Acme Ltd"),
            ("", "https://www.acme.example/jobs/1", "acme.example"),
            ("  ", "https://careers.acme.example/1", "careers.acme.example"),
        ):
            with self.subTest(company=company, url=url):
                found, _, _ = read_advert(url, {}, text="Frontend Engineer", company=company)
                assert found.job is not None
                self.assertEqual(found.job["co"], expected)

    def test_pasted_text_with_no_words_left_once_cleaned_is_its_own_outcome(self) -> None:
        found, _, _ = read_advert("https://acme.example/1", {}, text="<script>x()</script>\u200b")
        self.assertEqual((found.outcome, found.job), (one_advert.Outcome.EMPTY_TEXT, None))

    def test_an_address_that_is_not_http_or_https_is_its_own_outcome(self) -> None:
        for url in ("ftp://acme.example/jobs", "file:///etc/passwd", "acme.example/jobs", ""):
            with self.subTest(url):
                found, asked, fetch = read_advert(url, {}, text="Frontend Engineer")
                self.assertEqual((found.outcome, asked), (one_advert.Outcome.BAD_ADDRESS, []))
                fetch.assert_not_called()
