"""Tests for job_boards.py: which job board an address is on, what its slug may hold, and the lists of them."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import (
    files,
    job_boards,
    saved_files,
    ui,
)
from rolecrawl.job_boards import board_of

from .support import own_state_folder


class CompanyLists(unittest.TestCase):
    """Runs read the shipped list and your own; they only ever write to your own."""

    def test_new_boards_go_to_your_list_and_the_shipped_list_is_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shipped, mine = Path(tmp) / "data.json", Path(tmp) / "data" / "companies.json"
            shipped.write_text(json.dumps([{"ats": "ashby", "slug": "Acme"}]), encoding="utf-8")
            with (
                mock.patch.object(job_boards, "COMPANIES", shipped),
                mock.patch.dict(saved_files.SAVED_IN, {"companies.json": mine.parent}),
            ):
                added = job_boards.add_companies([{"ats": "ashby", "slug": "acme"}, {"ats": "lever", "slug": "beta"}])
                self.assertEqual(added, [{"ats": "lever", "slug": "beta"}])
                self.assertEqual([c["slug"] for c in job_boards.load_companies()], ["Acme", "beta"])
            self.assertEqual(json.loads(shipped.read_text(encoding="utf-8")), [{"ats": "ashby", "slug": "Acme"}])
            self.assertEqual(json.loads(mine.read_text(encoding="utf-8")), [{"ats": "lever", "slug": "beta"}])

    def test_a_board_found_twice_is_added_once_and_one_in_both_lists_is_read_once(self) -> None:
        beta, gamma = {"ats": "lever", "slug": "beta"}, {"ats": "lever", "slug": "gamma"}
        with tempfile.TemporaryDirectory() as tmp:
            shipped, mine = Path(tmp) / "data.json", Path(tmp) / "data" / "companies.json"
            shipped.write_text("[]", encoding="utf-8")
            with (
                mock.patch.object(job_boards, "COMPANIES", shipped),
                mock.patch.dict(saved_files.SAVED_IN, {"companies.json": mine.parent}),
            ):
                self.assertEqual(job_boards.load_companies(), [])
                self.assertEqual(job_boards.add_companies([beta, beta | {"slug": "Beta"}, gamma]), [beta, gamma])
                shipped.write_text(json.dumps([beta]), encoding="utf-8")  # as when a later version ships it too
                self.assertEqual(job_boards.load_companies(), [beta, gamma])

    def test_a_mistake_that_you_made_in_your_list_is_a_stop_that_says_where_it_is(self) -> None:
        own_state_folder(self)
        mine, right = saved_files.saved("companies.json"), '{"ats": "ashby", "slug": "acme"}'
        for held, where in (
            (f"[{right}\n {right}]", " on line 2"),
            (f'[{right}, {{"ats": "ashby"}}]', " in entry 2, which needs an ats and a slug in quotes,"),
            ('[{"ats": "ashby", "slug": 12}]', " in entry 1, which needs an ats and a slug in quotes,"),
            ('["acme"]', " in entry 1, which needs an ats and a slug in quotes,"),
            (right, ""),  # without the brackets of a list
        ):
            files.write_text(mine, held)
            for read in (job_boards.load_companies, lambda: job_boards.add_companies([{"ats": "lever", "slug": "b"}])):
                with self.subTest(held), self.assertRaises(saved_files.DamagedError) as stop:
                    read()
                said = f"{ui.short(mine)} is damaged{where} and cannot be read, so this stopped. "
                self.assertTrue(str(stop.exception).startswith(said), stop.exception)
                self.assertIn("Correct it there, or put back" if where else "Put back", str(stop.exception))
            self.assertEqual(files.read_text(mine), held)

    def test_a_list_in_another_encoding_says_so(self) -> None:
        own_state_folder(self)
        mine = saved_files.saved("companies.json")
        for encoding in ("utf-16", "cp1252"):  # as older editors on Windows save one
            files.write_whole(mine, "[]")
            mine.write_bytes('[{"ats": "ashby", "slug": "acme", "name": "Café"}]'.encode(encoding))
            with self.subTest(encoding), self.assertRaises(saved_files.DamagedError) as stop:
                job_boards.load_companies()
            self.assertIn(" is damaged, as it is not saved as UTF-8, and cannot be read", str(stop.exception))
            self.assertIn("Correct it there, or put back", str(stop.exception))

    def test_your_list_is_read_though_an_editor_put_a_byte_order_mark_before_it(self) -> None:
        own_state_folder(self)
        mine, board = saved_files.saved("companies.json"), {"ats": "ashby", "slug": "a-company-of-this-test"}
        mine.write_bytes(f"\ufeff{json.dumps([board])}".encode())
        self.assertEqual(job_boards.load_companies()[-1], board)


BAD_SLUGS = {
    # Each would take its board's address to another host, or to another path on the same host
    "recruitee": ["x.example/?", "x.example#", "a@x.example", "acme.example", "-acme", "acme-", ""],
    "hibob": ["x.example/api?", "acme\r\nX-Other: 1"],
    "teamtailor": ["x.example:8080/", "acme/"],
    "ashby": ["..", ".", "../x", "a/b", "a?b", "a#b", "a%2F..", "a b", "a@b", ".hidden"],
    "greenhouse": ["acme/../../x", "acme?x=1"],
    "smartrecruiters": ["acme/postings/1?", "x" * 101],
    "workday": ["acme/wd1/../x", "x.example/wd1/site", "acme/wd1", "acme/wdx/site", "acme/wd1/site/extra"],
}


class BoardSlugs(unittest.TestCase):
    """A board's slug becomes part of its address, so only a slug its ATS could have is used."""

    def test_every_shipped_board_has_a_slug_its_ats_can_have(self) -> None:
        shipped = json.loads(job_boards.COMPANIES.read_text(encoding="utf-8"))
        self.assertGreater(len(shipped), 1000)
        self.assertEqual([e for e in shipped if not job_boards.slug_ok(e)], [])

    def test_a_slug_that_would_change_the_host_or_path_is_refused(self) -> None:
        for ats, slugs in BAD_SLUGS.items():
            for slug in slugs:
                with self.subTest(ats=ats, slug=slug):
                    self.assertFalse(job_boards.slug_ok({"ats": ats, "slug": slug}))

    def test_no_ats_takes_a_slug_that_holds_more_than_its_place_in_the_address(self) -> None:
        anywhere = ["", "..", "../x", "a/b", "a?b", "a#b", "a@x.example", "a b", "acme\r\nX-Other: 1", "x.example/?"]
        in_the_host = ("recruitee", "pinpoint", "personio", "hibob", "teamtailor", "breezy")
        in_the_path = ("greenhouse", "ashby", "lever", "workable", "smartrecruiters")
        for ats in job_boards.SLUGS:
            bad = list(anywhere)
            if ats in in_the_host:  # one label: a dot would name another host, and no label is over 63 long
                bad += ["x.example", "acme_labs", "-acme", "acme-", "a" * 64]
            elif ats in in_the_path:
                bad += [".hidden", "a" * 101]
            else:
                self.assertEqual(ats, "workday")
                bad += ["acme", "x.example/wd1/site", "acme/wd1/" + "a" * 101, "acme/wd1/site?x"]
            for slug in bad:
                with self.subTest(ats=ats, slug=slug):
                    self.assertFalse(job_boards.slug_ok({"ats": ats, "slug": slug}))

    def test_slugs_as_real_boards_write_them_are_kept(self) -> None:
        for ats, slug in (
            ("ashby", "Vic.ai"),
            ("lever", "trustedhousesitters.com"),
            ("greenhouse", "acme_labs"),
            ("breezy", "acme-" + "a" * 57),
            ("workday", "pennmutual/wd1/_penn-careers"),
            ("workday", "zebra/wd501/Zebra_careers"),
        ):
            with self.subTest(ats=ats, slug=slug):
                self.assertTrue(job_boards.slug_ok({"ats": ats, "slug": slug}))

    def test_a_workday_board_number_in_another_scripts_digits_is_refused(self) -> None:
        self.assertFalse(job_boards.slug_ok({"ats": "workday", "slug": "acme/wd\u0661/site"}))

    def test_a_board_on_no_ats_rolecrawl_reads_or_with_no_text_slug_is_refused(self) -> None:
        for entry in ({"ats": "careers", "slug": "acme"}, {"ats": "ashby", "slug": None}, {"ats": "ashby"}):
            with self.subTest(entry=entry):
                self.assertFalse(job_boards.slug_ok(entry))

    def test_a_board_with_a_bad_slug_is_never_added_to_your_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            shipped, mine = Path(tmp) / "data.json", Path(tmp) / "data" / "companies.json"
            shipped.write_text("[]", encoding="utf-8")
            with (
                mock.patch.object(job_boards, "COMPANIES", shipped),
                mock.patch.dict(saved_files.SAVED_IN, {"companies.json": mine.parent}),
            ):
                added = job_boards.add_companies(
                    [{"ats": "recruitee", "slug": "x.example/?"}, {"ats": "lever", "slug": "beta"}]
                )
            self.assertEqual(added, [{"ats": "lever", "slug": "beta"}])
            self.assertEqual(json.loads(mine.read_text(encoding="utf-8")), [{"ats": "lever", "slug": "beta"}])


class BoardAddresses(unittest.TestCase):
    """Which job board an advert's address is on: what liveness, direct.ats_of and a hand-added advert all read."""

    def test_smartrecruiters_teamtailor_and_breezy_addresses_name_their_board(self) -> None:
        # Shapes from public postings: SmartRecruiters' own (jobs.smartrecruiters.com/<company>/<id>-<title>),
        # Teamtailor's own careers site and its job ids, and Breezy's <company>.breezy.hr/p/<id>-<title>.
        cases = {
            "https://jobs.smartrecruiters.com/smartrecruiters/743999900097990-product-designer": (
                "smartrecruiters",
                "smartrecruiters",
            ),
            "https://jobs.smartrecruiters.com/Acme/743999900097990-frontend-engineer?trid=x": (
                "smartrecruiters",
                "Acme",
            ),
            "https://career.teamtailor.com/jobs/8049090-strategic-partnership-manager-chicago": (
                "teamtailor",
                "career",
            ),
            "https://polestar.teamtailor.com/jobs/7610594-customer-engagement-advisor-denmark/applications/new": (
                "teamtailor",
                "polestar",
            ),
            "https://acme.teamtailor.com": ("teamtailor", "acme"),
            "https://shown-media.breezy.hr/p/aa5aa1ecfe83-content-writer": ("breezy", "shown-media"),
            "https://blenderbox.breezy.hr/p/54b80fa53f6d-ux-strategist/apply": ("breezy", "blenderbox"),
        }
        for url, (ats, slug) in cases.items():
            with self.subTest(url):
                self.assertEqual(board_of(url), {"ats": ats, "slug": slug})

    def test_the_providers_own_sites_and_lookalike_hosts_name_no_board(self) -> None:
        for url in (
            "https://www.teamtailor.com/en/pricing",
            "https://app.teamtailor.com/companies/x",
            "https://support.teamtailor.com/en/articles/6494824-job-id",
            "https://acme.na.teamtailor.com/jobs/1234567-x",  # never read as a company called "na"
            "https://acme.teamtailor.com.example.org/jobs/1",
            "https://bixal.na.teamtailor-mail.com/",
            "https://help.breezy.hr/en/articles/5376762-custom-career-portal-domain",
            "https://breezy.hr/",
            "https://acme.breezy.hr.example.org/p/1",
            "https://www.smartrecruiters.com/smartrecruiters/74944235-experienced-seo-consultant-",
            "https://careers.acme.example/jobs/1234567-frontend",
            "https://jobs.smartrecruiters.com/oneclick-ui/company/Acme/publication/0b6e3a2c-1111-4c3d-9e8f-123456789abc",
            "https://apply.workable.com/j/3F4A5B6C7D",  # Workable's short link, never read as a company called "j"
            "https://www.recruitee.com/pricing",
            "https://acme.recruitee.com.example.org/o/1",
            "https://acme.pinpointhq.community/",
            "https://acme.jobs.personio.de.example.org",
            "https://acme.careers.hibob.com.example.org/jobs/1",
            "https://not-jobs.ashbyhq.com/acme",
        ):
            with self.subTest(url):
                self.assertIsNone(board_of(url))

    def test_a_page_of_another_site_that_has_a_boards_address_in_its_own_names_no_board(self) -> None:
        for board in (
            "jobs.ashbyhq.com/acme/1",
            "boards.greenhouse.io/acme/jobs/1",
            "jobs.lever.co/acme/1",
            "apply.workable.com/acme/j/3F4A5B6C7D",
            "acme.recruitee.com/o/x",
            "acme.pinpointhq.com",
            "acme.jobs.personio.de/job/1",
            "acme.careers.hibob.com/jobs/1",
            "acme.wd3.myworkdayjobs.com/en-US/Careers/job/1",
            "jobs.smartrecruiters.com/Acme/743999900097990-x",
            "acme.teamtailor.com/jobs/1",
            "acme.breezy.hr/p/1",
        ):
            for before in ("", "https://", "http://", "https://www.", "www.", " HTTPS://"):
                with self.subTest(before + board):
                    self.assertIsNotNone(board_of(before + board))
            for before in ("https://example.org/", "https://example.org//", "https://example.org/?to=https://", "x."):
                with self.subTest(before + board):
                    self.assertIsNone(board_of(before + board))

    def test_quotes_and_brackets_round_an_address_hide_no_board(self) -> None:
        for left, right in (("'", "'"), ('"', '"'), ("<", ">"), (" '", "' ")):  # as in a note
            for board in ("https://jobs.ashbyhq.com/acme", "https://jobs.ashbyhq.com/acme/1", "jobs.lever.co/acme"):
                with self.subTest(left + board + right):
                    self.assertEqual((board_of(left + board + right) or {}).get("slug"), "acme")
            self.assertEqual((board_of(f"{left}https://acme.recruitee.com{right}") or {}).get("slug"), "acme")

    def test_an_address_in_capitals_names_its_board_and_its_job_too(self) -> None:
        self.assertEqual(board_of("HTTPS://JOBS.ASHBYHQ.COM/Acme/1"), {"ats": "ashby", "slug": "Acme"})
        for job in ("78d7e682-abcd-4bcd-8bcd-0123456789ab", "/j/3f4a5b6c7d"):
            with self.subTest(job):
                self.assertEqual(job_boards.job_ids(f"https://jobs.example/acme/{job}".upper()), {job})

    def test_the_boards_recognised_before_are_recognised_as_before(self) -> None:
        cases = {
            "https://jobs.ashbyhq.com/bjakcareer/78d7e682": {"ats": "ashby", "slug": "bjakcareer"},
            "https://job-boards.greenhouse.io/acme/jobs/4012345": {"ats": "greenhouse", "slug": "acme"},
            "https://jobs.lever.co/acme/x": {"ats": "lever", "slug": "acme"},
            "https://jobs.eu.lever.co/acme/x": {"ats": "lever", "slug": "acme"},
            "https://acme.recruitee.com/o/x": {"ats": "recruitee", "slug": "acme"},
            "https://apply.workable.com/acme/j/3F4A5B6C7D/": {"ats": "workable", "slug": "acme"},
            "https://apply.workable.com/jj/j/3F4A5B6C7D/": {"ats": "workable", "slug": "jj"},
            "https://astrazeneca.wd3.myworkdayjobs.com/en-US/Careers/job/UK/Frontend_R-1": {
                "ats": "workday",
                "slug": "astrazeneca/wd3/Careers",
            },
        }
        for url, entry in cases.items():
            with self.subTest(url):
                self.assertEqual(board_of(url), entry)
