"""Tests for ats.py and the file of each platform: what a job board's adverts become, and an answer that is none."""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

from rolecrawl import ats as platforms
from rolecrawl import (
    careers_pages,
    figures,
    gate,
    job_boards,
    job_feeds,
    listings,
    places,
    sources,
    web,
)

from .support import (
    CFG,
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

    def test_an_on_site_role_on_recruitee_never_passes_as_remote_because_its_text_says_the_word(self) -> None:
        offer = {"title": "Frontend Engineer", "city": "Leeds", "country": "United Kingdom", "careers_url": "x"}
        offer["description"] = "React. You will mentor our remote team."
        on_site = CFG | {"work_setup": ["on-site"], "commutable": ["Leeds"]}
        for ways, loc, passes in (
            (["on_site"], "Leeds, United Kingdom (On-site)", [False, True]),
            (["hybrid"], "Leeds, United Kingdom (Hybrid)", [False, False]),
            (["remote", "on_site"], "Leeds, United Kingdom (Remote)", [True, True]),
            # Either way, so that nobody who takes one of them loses it
            (["hybrid", "on_site"], "Leeds, United Kingdom (Hybrid or on-site)", [False, True]),
        ):
            with self.subTest(ways):
                found = read("recruitee", {"offers": [offer | dict.fromkeys(ways, True)]})
                self.assertEqual([j["loc"] for j in found], [loc])
                self.assertEqual([bool(gate.gate(found, cfg, set(), set())[0]) for cfg in (CFG, on_site)], passes)

    def test_a_place_that_recruitee_gives_twice_is_named_once(self) -> None:
        offer = {"title": "Dev", "careers_url": "x"}
        for spots, loc in (
            ([{"city": "Spain", "country": "Spain"}], "Spain"),
            ([{"city": "Berlin ", "country": "Germany"}, {"city": "Berlin", "country": "Germany"}], "Berlin, Germany"),
        ):
            with self.subTest(loc):
                [found] = read("recruitee", {"offers": [offer | {"locations": spots}]})
                self.assertEqual(found["loc"], loc)
                before = "; ".join(f"{spot['city']}, {spot['country']}" for spot in spots)
                self.assertEqual(found["fingerprint_before"], listings.fingerprint(found | {"loc": before}))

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


# What the saved answers leave empty (tests/platforms): the parts that an advert can have too, and what becomes of them.
RARE: dict[str, tuple[Any, dict[str, Any]]] = {
    "greenhouse": (
        {
            "pay_input_ranges": [
                {"min_cents": 6000000, "max_cents": 8000000, "currency_type": "GBP", "title": "UK"},
                {"min_cents": 0, "max_cents": 1},
                {"min_cents": 100, "max_cents": 200},
            ],
            "offices": [{"location": "London, UK"}, {"location": None}, {}],
        },
        {"pay": "60000-80000 GBP (UK); 1-2", "based": "London, UK"},
    ),
    "ashby": (
        {
            "location": "Berlin",
            "secondaryLocations": [
                {"location": "Paris", "address": {"postalAddress": {"addressCountry": "France"}}},
                {},
            ],
            "workplaceType": "Hybrid",
            "compensation": {"compensationTierSummary": "€70K – €90K"},
            "address": {"postalAddress": {"addressCountry": "Germany"}},
            "descriptionPlain": "Plain text",
            "descriptionHtml": "<p><a href='https://acme.example/about'>Plain</a> text</p>",
        },
        {
            "loc": "Berlin; Paris (Hybrid)",
            "pay": "€70K – €90K",
            "based": "Germany; France",
            "text": "Plain text",
            "links": ["https://acme.example"],
        },
    ),
    "lever": (
        {
            "descriptionPlain": "About us",
            "description": '<div>About <a href="https://acme.example">us</a></div>',
            "lists": [{"text": "You", "content": "<li>Care</li>"}, {}],
        },
        {"text": "About us\nYou Care", "links": ["https://acme.example"]},
    ),
    "recruitee": (
        {
            "locations": [{"city": "Porto", "country": "Portugal"}, {"city": "Porto", "country": "Portugal"}],
            "salary": {"min": "22.50", "max": "30.0", "period": None, "currency": "EUR"},
        },
        {"loc": "Porto, Portugal", "pay": "22.50-30 EUR"},
    ),
    "hibob": (
        {
            "payTransparencyMinSalary": 50000,
            "payTransparencyMaxSalary": 70000,
            "payTransparencySalaryCurrency": "GBP",
            "payTransparencySalaryPayPeriod": "Annual",
        },
        {"pay": "50000-70000 GBP"},
    ),
}
# The least that an advert has on each platform.
TEAMTAILOR = "https://acme.teamtailor.com/jobs.rss"
BARE: dict[str, dict[str, Any]] = {
    "greenhouse": {"title": "Dev", "absolute_url": "u"},
    "ashby": {"title": "Dev", "jobUrl": "u"},
    "lever": {"text": "Dev", "hostedUrl": "u"},
    "workable": {"title": "Dev", "url": "u"},
    "recruitee": {"title": "Dev", "careers_url": "u"},
    "pinpoint": {"title": "Dev", "url": "u"},
    "hibob": {"title": "Dev"},
    "breezy": {"name": "Dev", "url": "u"},
}
LISTED = {
    **{"greenhouse": "jobs", "ashby": "jobs", "workable": "jobs", "recruitee": "offers"},
    **{"pinpoint": "data", "hibob": "jobAdDetails"},
}


def one_advert(ats: str, more: dict[str, Any]) -> dict[str, Any]:
    """The listing of a job board's only advert, which has the least one has, and `more`."""
    adverts = [BARE[ats] | more]
    [found] = read(ats, {LISTED[ats]: adverts} if ats in LISTED else adverts)
    return found


class BoardReaders(unittest.TestCase):
    """What each job board reader makes of adverts that the saved answers have none of (tests/test_ats_answers.py)."""

    maxDiff = None

    def test_a_part_that_few_adverts_have_reaches_the_listing(self) -> None:
        for ats, (more, expected) in RARE.items():
            with self.subTest(ats):
                found = one_advert(ats, more)
                self.assertEqual({k: found.get(k) for k in expected}, expected)

    def test_hibobs_pay_without_its_time_is_still_what_the_version_before_read(self) -> None:
        found = one_advert("hibob", RARE["hibob"][0])
        self.assertEqual(found["fingerprint_before"], listings.fingerprint(found | {"pay": "50000-70000 GBP"}))

    def test_the_day_an_advert_closes_is_taken_only_when_it_can_be_one_day_alone(self) -> None:
        fields = {"greenhouse": "application_deadline", "recruitee": "close_at", "pinpoint": "deadline_at"}
        for said, day in (
            ("2026-12-31T20:00:00Z", "2026-12-31"),
            ("2026-12-31 20:00:00 UTC", "2026-12-31"),
            ("12/01/2027", None),
            ("31.12.2026", None),
            ("End Date: February 30, 2027", None),
            (20261231, None),
        ):
            with self.subTest(said):
                found = [one_advert(ats, {field: said}).get("closes") for ats, field in fields.items()]
                self.assertEqual([*found, self.workdays_day(said)], [day] * 4)
        self.assertEqual(self.workdays_day("End Date: December 31, 2026"), "2026-12-31")

    def workdays_day(self, said: Any) -> str | None:
        """The day on which a Workday posting closes, whose details say this of it."""
        details = {"jobPostingInfo": {"jobPostingEndDateAsText": said}}
        address = "https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Careers/job/Frontend-Engineer_1"
        postings, _ = board("workday", {address: details}, slug="acme/wd3/Careers")
        closes: str | None = postings[0].get("closes")
        return closes

    def test_an_advert_with_the_least_that_one_has_is_read_with_the_rest_empty(self) -> None:
        rest = ("loc", "date", "pay", "employment", "text", "based")
        for ats in BARE:
            with self.subTest(ats):
                found = one_advert(ats, {})
                self.assertEqual({k: found[k] for k in rest}, dict.fromkeys(rest, ""))

    def test_an_advert_with_a_title_alone_in_a_feed_is_read_with_the_rest_empty(self) -> None:
        for ats, url, feed in (
            ("teamtailor", "https://acme.teamtailor.com/jobs.rss", "<rss><item><title>Dev</title></item></rss>"),
            (
                "personio",
                "https://acme.jobs.personio.de/xml?language=en",
                "<workzag-jobs><position><name>Dev</name></position></workzag-jobs>",
            ),
        ):
            with self.subTest(ats):
                [found], _ = board(ats, {url: feed})
                self.assertEqual({k for k in found if found[k]} - {"fingerprint_before"}, {"src", "co", "title"})

    def test_a_smartrecruiters_advert_without_a_page_of_its_own_gets_the_one_that_its_id_makes(self) -> None:
        sections = {"a": {"text": "First"}, "b": {"text": "Second"}, "c": "no section", "d": None}
        answer = {"content": [{"name": "Web Developer", "id": "2"}], "jobAd": {"sections": sections}}
        [found] = read("smartrecruiters", answer)
        self.assertEqual((found["url"], found["text"]), ("https://jobs.smartrecruiters.com/acme/2", "First Second"))

    def test_a_role_that_teamtailor_calls_fully_is_remote_and_one_that_it_calls_temporary_is_not(self) -> None:
        for word, loc, passes in (
            ("none", "Leeds, United Kingdom", False),
            ("temporary", "Leeds, United Kingdom (Hybrid or on-site, from home for a time)", False),
            ("fully", "Leeds, United Kingdom (Fully remote)", True),
        ):
            with self.subTest(word):
                place = f"<city>Leeds</city><country>United Kingdom</country><remoteStatus>{word}</remoteStatus>"
                said = "React, in a team with remote colleagues."
                item = f"<title>Frontend Engineer</title><description>{said}</description><link>u</link>{place}"
                found, _ = board("teamtailor", {TEAMTAILOR: f"<rss><item>{item}</item></rss>"})
                self.assertEqual([j["loc"] for j in found], [loc])
                if word != "none":  # nothing but the text says how that one is done
                    self.assertEqual(bool(gate.gate(found, CFG, set(), set())[0]), passes)
                for way in ("hybrid", "on-site"):
                    office = CFG | {"work_setup": [way], "commutable": ["Leeds"]}
                    self.assertTrue(gate.gate(found, office, set(), set())[0], way)

    def test_an_advert_that_ashby_does_not_list_is_left_out(self) -> None:
        self.assertEqual(read("ashby", {"jobs": [BARE["ashby"] | {"isListed": False}]}), [])

    def test_what_workdays_details_leave_out_is_what_its_search_said(self) -> None:
        details = {"location": "London", "externalUrl": "https://acme.example/job/1"}
        address = "https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Careers/job/Frontend-Engineer_1"
        found, _ = board("workday", {address: {"jobPostingInfo": details}}, slug="acme/wd3/Careers")
        self.assertEqual(
            [(j["loc"], j["url"], j["employment"]) for j in found],
            [
                ("London", "https://acme.example/job/1", ""),
                ("2 Locations", "https://acme.wd3.myworkdayjobs.com/Careers/job/Web_3", "Part time"),
            ],
        )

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

    def test_a_platform_gives_a_companys_whole_board_or_is_known_to_give_a_part(self) -> None:
        """Else an open role that its reader leaves out would be marked Closed."""
        whole = {
            *("greenhouse", "ashby", "lever", "workable", "recruitee"),
            *("pinpoint", "teamtailor", "personio", "hibob", "breezy"),
        }
        partial = {ats.removesuffix(":") for ats in job_boards.PARTIAL}
        self.assertEqual(set(platforms.READERS) - whole, partial, "add it to `whole` here, or to job_boards.PARTIAL")
        self.assertEqual(set(platforms.ONE_POSTING), partial)

    def test_a_board_on_an_unknown_platform_counts_as_not_read_and_asks_for_nothing(self) -> None:
        with (
            self.assertLogs("rolecrawl.ats", "WARNING") as said,
            self.assertRaisesRegex(ValueError, "nosuchboard .* reads no such platform"),
            mock.patch.object(web, "get", side_effect=AssertionError("something was asked for")),
        ):
            platforms.board({"ats": "nosuchboard", "slug": "acme"})
        self.assertIn("skipped the nosuchboard job board 'acme'", said.output[0])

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


class LeverPay(unittest.TestCase):
    """Lever's salaryRange table, as its postings API documents it, becomes pay the pay stage can read."""

    def posting(self, **extra: Any) -> dict[str, Any]:
        return {"text": "Frontend Engineer", "hostedUrl": "https://example.com/1", **extra}

    def test_a_yearly_salary_range_reads_as_its_low_and_high(self) -> None:
        salary = {"min": 40000, "max": 60000, "currency": "USD", "interval": "per-year-salary"}
        job = read("lever", [self.posting(salaryRange=salary)])[0]
        self.assertEqual(job["pay"], "40000-60000 USD")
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


class PayInTwoFigures(unittest.TestCase):
    """The pay of every source that gives a lower and a higher end, as the rules read it."""

    maxDiff = None

    def sources(self, low: int | None, high: int | None) -> dict[str, dict[str, Any]]:
        """The one advert of each source, for this pay in pounds."""
        by_year = {"min": low, "max": high, "currency": "GBP"}
        cents = {"min_cents": low and low * 100, "max_cents": high and high * 100, "currency_type": "GBP"}
        found = {
            "lever": one_advert("lever", {"salaryRange": by_year | {"interval": "per-year-salary"}}),
            "recruitee": one_advert("recruitee", {"salary": by_year | {"period": "year"}}),
            "greenhouse": one_advert("greenhouse", {"pay_input_ranges": [cents]}),
            "hibob": one_advert(
                "hibob",
                {
                    "payTransparencyMinSalary": low,
                    "payTransparencyMaxSalary": high,
                    "payTransparencySalaryCurrency": "GBP",
                    "payTransparencySalaryPayPeriod": "Annual",
                },
            ),
            "pinpoint": one_advert(
                "pinpoint",
                {
                    "compensation_minimum": low,
                    "compensation_maximum": high,
                    "compensation_currency": "GBP",
                    "compensation_frequency": "year",
                },
            ),
            "careers": careers_pages.posting_job(
                {"title": "Dev", "baseSalary": {"currency": "GBP", "value": {"minValue": low, "maxValue": high}}},
                "https://acme.test/jobs",
                "Acme",
            ),
        }
        feeds = {
            "himalayas": {"jobs": [{"title": "Dev", "minSalary": low, "maxSalary": high, "currency": "GBP"}]},
            "jobicy": {
                "jobs": [
                    {"companyName": "A", "jobTitle": "Dev", "url": "u", "salaryMin": low, "salaryMax": high}
                    | {"salaryCurrency": "GBP"}
                ]
            },
            "remoteok": [{"position": "Dev", "url": "u", "salary_min": low, "salary_max": high}],
        }
        for name, answer in feeds.items():
            with mock.patch.object(web, "get_json", return_value=answer):
                feed = getattr(job_feeds, name)
                [found[name]] = feed("dev", 1) if name == "himalayas" else feed("dev")
        return found

    def test_a_lower_end_by_itself_is_where_the_pay_starts_and_never_drops_the_advert(self) -> None:
        for name, job in self.sources(50000, None).items():
            with self.subTest(name):
                self.assertRegex(job["pay"], r"^from 50000 (GBP|USD)$")
                self.assertEqual(self.under_the_floor(job), [])

    def test_the_same_figure_at_both_ends_is_given_once_and_is_the_whole_pay(self) -> None:
        for name, job in self.sources(50000, 50000).items():
            with self.subTest(name):
                self.assertRegex(job["pay"], r"^50000 (GBP|USD)$")
                self.assertEqual(self.under_the_floor(job), ["pay under floor"])

    def test_a_year_that_an_employer_says_beside_a_months_pay_drops_nothing(self) -> None:
        for name, job in self.sources(3000, 4500).items():
            with self.subTest(name):
                self.assertEqual(self.under_the_floor(job), [])

    def test_the_pay_of_a_source_that_did_not_name_a_time_before_is_known_as_the_version_before_read_it(self) -> None:
        for ends, figures_before in (((50000, None), "50000"), ((50000, 50000), "50000-50000")):
            for name, job in self.sources(*ends).items():
                before = f"{figures_before} {'USD' if name == 'remoteok' else 'GBP'}"
                if name == "recruitee" or (name == "hibob" and ends[1] is None):
                    before = ""  # 5.17.5 gave no pay there
                before += " per year" if name == "lever" else ""
                with self.subTest(name, before=before):
                    self.assertEqual(job["fingerprint_before"], listings.fingerprint(job | {"pay": before}))

    def under_the_floor(self, job: dict[str, Any], **more: Any) -> list[str]:
        """What drops an advert with this pay and nothing else against it, for a floor of £60,000 or these settings."""
        job = job | {"title": "Frontend Engineer", "loc": "United Kingdom (Remote)", "text": "React."}
        return list(gate.gate([job], CFG | {"salary_floor": 60000} | more, set(), set())[1])

    def test_each_time_that_pay_is_for_is_compared_with_the_floor_as_a_full_year_of_it(self) -> None:
        for low, high, period, currency, passes in (
            ("20.00", "28.85", "hour", "GBP", True),  # £60,008
            ("20.00", "28.84", "hour", "GBP", False),  # £59,987
            ("150", "231", "day", "GBP", True),  # £60,060
            ("150", "230", "day", "GBP", False),  # £59,800
            ("3000", "4300", "month", "GBP", True),  # £60,200 in 14 months
            ("3000", "4200", "month", "GBP", False),  # £58,800
            ("50000", "60000", "year", "GBP", True),
            ("50000", "59999", "year", "GBP", False),
            ("50000", None, "year", "GBP", True),
            (None, "50000", "year", "GBP", False),
            ("20", None, "hour", "GBP", True),
            ("60000", "75000", "year", "USD", True),  # £60,000
            ("60000", "74000", "year", "USD", False),  # £59,200
            ("3000", "5400", "month", "USD", True),  # £60,480
            ("3000", "5300", "month", "USD", False),  # £59,360
        ):
            salary = {"min": low, "max": high, "period": period, "currency": currency}
            with self.subTest(salary):
                dropped = self.under_the_floor(
                    one_advert("recruitee", {"salary": salary}), fx_to_usd={"USD": 1, "GBP": 1.25}
                )
                self.assertEqual(dropped, [] if passes else ["pay under floor"])

    def test_pay_on_a_careers_page_is_for_the_time_that_its_markup_names(self) -> None:
        for unit, low, high, currency, pay, passes in (
            ("MONTH", 15000, 18000, "CHF", "15000-18000 per month (CHF)", True),
            ("MONTH", 3000, 4200, "GBP", "3000-4200 per month (GBP)", False),  # £58,800 in 14 months
            ("HOUR", 25.0, 28.85, "GBP", "25-28.85 per hour (GBP)", True),
            ("HOUR", 25.0, 28.5, "GBP", "25-28.5 per hour (GBP)", False),
            ("Day", 200, 230, "GBP", "200-230 per day (GBP)", False),
            ("WEEK", 800, 900, "GBP", "800-900 per week (GBP)", True),  # not read, so it drops nothing
            ("YEAR", 50000, 59000, "GBP", "50000-59000 GBP", False),
            ("YEAR", 50000, None, "GBP", "from 50000 GBP", True),
            ("Annual", 50000, 59000, "GBP", "50000-59000 GBP", False),
            ("YEAR", 3000, 4500, "GBP", "3000-4500 GBP", True),  # a month's, so the word is a mistake
            ("per annum", 50000, 59000, "GBP", "50000-59000 GBP", False),
            ("per annum", 3000, 4500, "GBP", "3000-4500 GBP", True),
            ("pro Monat", 3000, 4200, "GBP", "3000-4200 GBP pro Monat", False),
            ("Monat", 15000, 18000, "CHF", "15000-18000 Monat (CHF)", True),  # no word that we know
            ("fixed", 15000, 18000, "CHF", "15000-18000 fixed (CHF)", True),
            (None, 50000, 59000, "GBP", "50000-59000 GBP", False),
            (None, "55.500", "70.000", "GBP", "55.500-70.000 GBP", True),  # a dot before thousands
            (None, "50.000", "59.500", "GBP", "50.000-59.500 GBP", False),
        ):
            with self.subTest(unit, pay=pay):
                salary = {"currency": currency, "value": {"minValue": low, "maxValue": high, "unitText": unit}}
                found = careers_pages.posting_job({"title": "Dev", "baseSalary": salary}, "https://acme.test/1", "Acme")
                self.assertEqual((found["pay"], self.under_the_floor(found) == []), (pay, passes))
                before = f"{low}-{high} {currency}" if high else f"{low} {currency}"
                self.assertEqual(found["fingerprint_before"], listings.fingerprint(found | {"pay": before}))

    def test_a_careers_page_can_give_its_pay_in_each_form_that_schema_org_allows(self) -> None:
        pounds: dict[str, Any] = {"salaryCurrency": "GBP"}
        no_figures: tuple[Any, ...] = ("Competitive", True, [50000], {}, None)
        forms: list[tuple[dict[str, Any], str, bool]] = [
            ({"baseSalary": "100000", "salaryCurrency": "USD"}, "100000 USD", True),  # schema.org's own example
            ({"baseSalary": 50000} | pounds, "50000 GBP", False),
            ({"baseSalary": 4000} | pounds, "4000 GBP", True),  # too little for a year, and no time is named
            ({"baseSalary": 50000}, "50000", True),  # nor any currency
            ({"baseSalary": {"currency": "GBP", "value": 50000.0}}, "50000 GBP", False),
            ({"baseSalary": {"currency": "GBP", "value": "4000", "unitText": "MONTH"}}, "4000 per month (GBP)", False),
            ({"baseSalary": {"currency": "GBP", "minValue": 50000, "maxValue": 70000}}, "50000-70000 GBP", True),
            ({"baseSalary": {"priceCurrency": "GBP", "price": 50000}}, "50000 GBP", False),
            ({"baseSalary": {"priceCurrency": "GBP", "minPrice": 50000}}, "from 50000 GBP", True),
            *(({"baseSalary": no_figure} | pounds, "", True) for no_figure in no_figures),
            ({"baseSalary": {"currency": "GBP", "value": "Competitive"}}, "", True),
        ]
        for markup, pay, passes in forms:
            with self.subTest(markup):
                found = careers_pages.posting_job({"title": "Dev"} | markup, "https://acme.test/1", "Acme")
                self.assertEqual((found["pay"], self.under_the_floor(found) == []), (pay, passes))
                self.assertEqual(found["fingerprint_before"], listings.fingerprint(found | {"pay": ""}))

    def test_pay_on_hibob_drops_nothing_when_its_time_is_unknown_or_the_figures_are_too_small_for_it(self) -> None:
        for period, low, high, pay, drops in (
            ("Annual", 50000, 70000, "50000-70000 GBP", ["pay under floor"]),
            ("Annual", 3000, 4500, "3000-4500 GBP", []),
            ("Monat", 50000, 70000, "50000-70000 Monat (GBP)", []),
        ):
            with self.subTest(period, pay=pay):
                ends = {"payTransparencyMinSalary": low, "payTransparencyMaxSalary": high}
                found = one_advert("hibob", RARE["hibob"][0] | ends | {"payTransparencySalaryPayPeriod": period})
                self.assertEqual((found["pay"], self.under_the_floor(found, salary_floor=80000)), (pay, drops))
                self.assertEqual(
                    found["fingerprint_before"], listings.fingerprint(found | {"pay": f"{low}-{high} GBP"})
                )


class MissingParts(unittest.TestCase):
    """A part a source leaves out is left out of the listing, never written as the word None."""

    def test_board_readers_leave_a_missing_place_or_setup_out_of_the_location(self) -> None:
        cases: list[tuple[str, Any, str]] = [
            (
                "workable",
                {"jobs": [{"title": "Dev", "url": "u", "country": "Spain", "telecommuting": True}]},
                "Spain (Remote)",
            ),
            ("lever", [{"text": "Dev", "hostedUrl": "u", "workplaceType": "remote"}], "(remote)"),
            ("pinpoint", {"data": [{"title": "Dev", "url": "u", "location": {"name": None}}]}, ""),
            (
                "pinpoint",
                {"data": [{"title": "Dev", "url": "u", "location": {"name": "Leeds office", "city": "Leeds"}}]},
                "Leeds office",
            ),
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

    def test_lever_names_no_way_to_work_when_its_word_is_unspecified(self) -> None:
        posting = {"categories": {"location": "Leeds"}, "workplaceType": "unspecified"}
        found = one_advert("lever", posting)
        self.assertEqual(found["loc"], "Leeds")
        self.assertEqual(found["fingerprint_before"], listings.fingerprint(found | {"loc": "Leeds (unspecified)"}))
        self.assertEqual(one_advert("lever", posting | {"workplaceType": "hybrid"})["loc"], "Leeds (hybrid)")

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
        self.assertEqual(read("pinpoint", pinpoint)[0]["pay"], "from 50000 GBP")
        hibob = {"jobAdDetails": [{"title": "Dev", "payTransparencyMaxSalary": 70000.0}]}
        self.assertEqual(read("hibob", hibob)[0]["pay"], "70000")

    def test_feeds_leave_missing_pay_and_places_out(self) -> None:
        with mock.patch.object(web, "get_json", return_value={"jobs": [{"title": "Dev", "minSalary": 50000}]}):
            self.assertEqual(job_feeds.himalayas("dev", 1)[0]["pay"], "from 50000")
        with mock.patch.object(web, "get_json", return_value=[{"position": "Dev", "url": "u", "salary_min": 50000}]):
            self.assertEqual(job_feeds.remoteok(None)[0]["pay"], "from 50000 USD")
        jobicy = {"jobs": [{"companyName": "A", "jobTitle": "Dev", "url": "u", "salaryMin": 50000, "salaryMax": None}]}
        with mock.patch.object(web, "get_json", return_value=jobicy):
            self.assertEqual(job_feeds.jobicy("")[0]["pay"], "from 50000")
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
