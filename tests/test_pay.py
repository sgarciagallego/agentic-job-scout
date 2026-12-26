"""Tests for pay.py and the pay fields: salaries read from adverts and converted."""

from __future__ import annotations

import unittest
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import figures, places
from rolecrawl.gate import Rules, drop_reason
from rolecrawl.pay import market_rate, pay

from .support import CFG, listing, own_state_folder


def pay_range(job: dict[str, str], currency: str = "GBP", usd: dict[str, float] | None = None) -> tuple[Any, Any]:
    """The yearly range figures.read gives, or (None, None) for a rate or no pay."""
    said = figures.read(job, currency, usd or places.rates({}))
    return (said.low, said.high) if said.per == "year" else (None, None)


def pay_max(job: dict[str, str], currency: str = "GBP", usd: dict[str, float] | None = None) -> int | None:
    top: int | None = pay_range(job, currency, usd)[1]
    return top


class Pay(unittest.TestCase):
    def test_pounds_are_read_from_the_advert_text(self) -> None:
        self.assertEqual(pay_max({"pay": "", "text": "Salary £55,000 to £70k"}), 70000)

    def test_dollars_and_euros_converted_from_pay_field(self) -> None:
        usd = places.rates({"fx_to_usd": {"GBP": 1.25, "EUR": 1.0}})
        self.assertEqual(pay_max({"pay": "48000-70000 USD", "text": ""}, "GBP", usd), 56000)
        self.assertEqual(pay_max({"pay": "€70,000 - €100,000", "text": ""}, "GBP", usd), 80000)

    def test_currency_follows_the_country_unless_set(self) -> None:
        self.assertEqual(places.currency({"country": "Germany"}), "EUR")
        self.assertEqual(places.currency({"country": "Germany", "currency": "gbp"}), "GBP")
        self.assertEqual(places.currency({}), "GBP")
        self.assertEqual(places.find_country("de"), "Germany")

    def test_pay_read_in_your_own_currency(self) -> None:
        usd = places.rates({"fx_to_usd": {"GBP": 1.25, "EUR": 1.0}})
        self.assertEqual(pay_max({"pay": "", "text": "Gehalt €65,000 bis €80k"}, "EUR", usd), 80000)
        self.assertEqual(pay_max({"pay": "£60,000", "text": ""}, "EUR", usd), 75000)
        self.assertEqual(pay_max({"pay": "CA$120,000", "text": ""}, "CAD", usd), 120000)  # not read as US dollars

    def test_currency_symbols_inside_other_symbols_are_not_misread(self) -> None:
        usd = places.rates({})
        # "US$" isn't Singapore dollars, "CA$" isn't Australian dollars, and "years" isn't rupees.
        self.assertGreater(pay_max({"pay": "US$150,000", "text": ""}, "SGD", usd) or 0, 150000)
        self.assertNotEqual(pay_max({"pay": "CA$90,000", "text": ""}, "AUD", usd), 90000)
        self.assertIsNone(pay_max({"pay": "", "text": "5 years 20000 users"}, "INR", usd))
        self.assertEqual(pay_max({"pay": "Rs 15,00,000", "text": ""}, "INR", usd), 1500000)

    def test_european_thousands_separators_are_read_as_thousands(self) -> None:
        usd = places.rates({})
        self.assertEqual(pay_max({"pay": "€45.000 - €50.000", "text": ""}, "EUR", usd), 50000)
        self.assertEqual(pay_max({"pay": "55 000 EUR", "text": ""}, "EUR", usd), 55000)
        self.assertEqual(pay_max({"pay": "$90.5K", "text": ""}, "USD", usd), 90500)

    def test_no_pay_is_none(self) -> None:
        self.assertIsNone(pay_max({"pay": "", "text": "Competitive salary"}))
        self.assertIsNone(pay_max({"pay": "$45/hr", "text": ""}))  # an hourly rate isn't a salary


class PayFields(unittest.TestCase):
    RATES: ClassVar[dict[str, Any]] = {"fx_to_usd": {"GBP": 1.25, "EUR": 1.0}}

    def test_dollar_range_becomes_pounds(self) -> None:
        p = pay(listing(pay="$90K – $120K • Offers Equity"), [], self.RATES)
        self.assertEqual((p["pay_min"], p["pay_max"], p["pay_basis"]), (72000, 96000, "Advertised"))
        self.assertEqual(
            p["detail"],
            "£72,000 to £96,000 a year, converted to GBP. The advert says $90K – $120K • Offers Equity",
        )
        self.assertEqual(p["pay_advertised"], "$90K – $120K • Offers Equity")

    def test_single_figure_has_no_low_end(self) -> None:
        p = pay(listing(pay="Up to £75,000"), [], self.RATES)
        self.assertEqual((p["pay_min"], p["pay_max"]), (None, 75000))
        self.assertEqual(p["detail"], "Up to £75,000 a year")

    def test_a_pay_that_only_says_where_it_starts_has_no_high_end(self) -> None:
        for field, text, detail in (
            ("from 50000 GBP per year", "React.", "From £50,000 a year"),
            ("", "React. Salary: from £50,000.", "From £50,000 a year"),
            ("€50k+", "React.", "From £40,000 a year, converted to GBP. The advert says €50k+"),
        ):
            with self.subTest(field or text):
                p = pay(listing(pay=field, text=text), [], self.RATES)
                low = 40000 if "converted" in detail else 50000
                self.assertEqual((p["pay_min"], p["pay_max"], p["pay_basis"]), (low, None, "Advertised"))
                self.assertEqual((p["detail"], p["pay_advertised"]), (detail, field or "from £50,000"))
        p = pay(listing(pay="from 25 per hour (GBP)"), [], self.RATES)
        self.assertEqual((p["pay_min"], p["pay_max"], p["detail"]), (None, None, "from 25 per hour (GBP)"))

    def test_company_adverts_used_when_this_one_has_none(self) -> None:
        other = listing(url="https://example.com/2", title="Lead Frontend", pay="£80,000 - £100,000")
        p = pay(listing(), [other], self.RATES)
        self.assertEqual((p["pay_min"], p["pay_max"], p["pay_basis"]), (80000, 100000, "Company's other adverts"))

    def test_another_advert_of_the_company_that_only_says_where_its_pay_starts_is_used_too(self) -> None:
        field, text = {"pay": "from 60000 GBP"}, {"text": "React. Salary: from £60,000."}
        for others, low, high, said in (
            ([field], 60000, 60000, "Lead: from 60000 GBP"),
            ([text], 60000, 60000, "Lead: from £60,000"),
            ([field, {"pay": "50000-55000 GBP"}], 50000, 60000, "Lead: 50000-55000 GBP"),
            ([field, {"pay": "70000 GBP"}], 60000, 70000, "Lead: 70000 GBP"),
        ):
            with self.subTest(others):
                there = [listing(url=f"https://example.com/{n}", title="Lead", **o) for n, o in enumerate(others, 2)]
                p = pay(listing(), there, self.RATES)
                self.assertEqual((p["pay_min"], p["pay_max"], p["pay_basis"]), (low, high, "Company's other adverts"))
                self.assertIn(said, p["detail"])


class Dollars(unittest.TestCase):
    """A plain "$" is US dollars, unless the advert names another dollar or the role is in your own country."""

    RATES: ClassVar[dict[str, Any]] = {"fx_to_usd": {"CAD": 0.7, "AUD": 0.6, "GBP": 1.25}}
    CANADA: ClassVar[dict[str, Any]] = {"country": "Canada", **RATES}

    def range_of(self, cfg: dict[str, Any], **job: str) -> tuple[Any, ...]:
        p = pay(listing(**job), [], cfg)
        return p["pay_min"], p["pay_max"], p["detail"], p["check"]

    def test_a_dollar_code_in_the_pay_field_owns_every_dollar_sign_in_it(self) -> None:
        usd = places.rates(self.RATES)
        for field in ("$80,000 - $100,000 CAD", "CAD $80,000 - $100,000", "CAD$80,000 - CAD$100,000"):
            with self.subTest(field):
                self.assertEqual(pay_range({"pay": field, "text": ""}, "CAD", usd), (80000, 100000))
                self.assertEqual(pay_range({"pay": field, "text": ""}, "GBP", usd), (44800, 56000))
        self.assertEqual(pay_range({"pay": "$80,000 - $100,000 USD", "text": ""}, "GBP", usd), (64000, 80000))

    def test_a_plain_dollar_sign_is_yours_when_the_role_is_in_your_country_and_the_note_says_so(self) -> None:
        for job in ({"pay": "$80,000 - $100,000"}, {"pay": "", "text": "We pay $80,000 to $100,000."}):
            with self.subTest(job):
                low, high, detail, check = self.range_of(self.CANADA, loc="Remote, Alberta", **job)
                self.assertEqual((low, high), (80000, 100000))
                self.assertIn("read as CAD because the role is in Canada", check)
                self.assertNotIn("read as", detail)  # said once, under Before you apply

    def test_a_plain_dollar_sign_stays_american_when_the_role_may_be_elsewhere(self) -> None:
        for loc in ("Remote", "Canada or United States (Remote)"):
            with self.subTest(loc):
                low, high, detail, check = self.range_of(self.CANADA, loc=loc, pay="$70,000 - $84,000")
                self.assertEqual((low, high), (100000, 120000))
                self.assertIn("converted to CAD", detail)
                self.assertEqual(check, 'The advert gives only "$", read as US dollars.')

    def test_an_advert_that_names_its_dollar_raises_no_doubt(self) -> None:
        for field in ("US$70,000", "CA$100,000", "$70,000 USD", "$100,000 CAD"):
            with self.subTest(field):
                _, high, _, check = self.range_of(self.CANADA, loc="Canada", pay=field)
                self.assertEqual(high, 100000)
                self.assertEqual(check, "")

    def test_a_dollar_named_in_the_text_says_nothing_about_a_filled_pay_field(self) -> None:
        for text in ("We raised US$20M.", "You will use CAD tools."):
            with self.subTest(text):
                low, high, _, check = self.range_of(self.CANADA, loc="Canada", pay="$80,000 - $100,000", text=text)
                self.assertEqual((low, high), (80000, 100000))
                self.assertIn("read as CAD", check)

    def test_the_companys_other_adverts_carry_the_same_doubt(self) -> None:
        other = listing(url="https://example.com/2", loc="Canada", pay="$80,000 - $100,000")
        p = pay(listing(loc="Canada"), [other], self.CANADA)
        self.assertEqual((p["pay_min"], p["pay_max"]), (80000, 100000))
        self.assertIn('Another advert of theirs gives only "$", read as CAD', p["check"])

    def test_the_floor_reads_the_dollar_as_the_note_does(self) -> None:
        cfg = CFG | self.CANADA | {"currency": "", "salary_floor": 95000, "locations_ok": [], "locations_blocked": []}
        job = listing(loc="Edmonton, AB (Remote)", pay="$75,000 - $90,000")
        self.assertEqual(pay(job, [], cfg)["pay_max"], 90000)
        self.assertEqual(drop_reason(job, Rules(cfg)), "pay under floor")
        self.assertIsNone(drop_reason(listing(loc="Remote", pay="$75,000 - $90,000"), Rules(cfg)))

    def test_someone_paid_in_pounds_sees_no_change(self) -> None:
        self.assertEqual(
            self.range_of(self.RATES, pay="$90,000 - $120,000"),
            (72000, 96000, "£72,000 to £96,000 a year, converted to GBP. The advert says $90,000 - $120,000", ""),
        )


class PayByTheDay(unittest.TestCase):
    """A note says what the advert pays even when that is not a figure for a year."""

    def test_a_day_rate_is_shown_as_advertised(self) -> None:
        p = pay(listing(pay="€600 - €700 per day"), [], {"country": "Germany"})
        self.assertEqual((p["pay_min"], p["pay_max"], p["pay_basis"]), (None, None, "Advertised"))
        self.assertEqual(p["pay_advertised"], "€600 - €700 per day")
        self.assertEqual(p["detail"], "€600 - €700 per day. That is at most €182,000 a year, for 260 days")

    def test_a_rate_in_the_text_gives_the_adverts_words(self) -> None:
        p = pay(listing(text="We pay €85 per hour."), [], {"country": "Germany"})
        self.assertEqual((p["pay_basis"], p["pay_advertised"]), ("Advertised", "€85 per hour"))

    def test_a_months_pay_becomes_a_year(self) -> None:
        p = pay(listing(pay="₹25,000 per month"), [], {"country": "India"})
        self.assertEqual(p["pay_max"], 300000)
        self.assertEqual(p["detail"], "Up to ₹300,000 a year, for 12 months. The advert says ₹25,000 per month")

    def test_pay_that_cannot_be_read_is_said_to_be_stated(self) -> None:
        p = pay(listing(pay="€50 - €60"), [], {"country": "Germany"})
        self.assertEqual((p["pay_basis"], p["pay_advertised"]), ("Unknown", "€50 - €60"))
        self.assertEqual(p["detail"], 'The advert says "€50 - €60", which rolecrawl could not read as a year\'s pay')


class MarketPay(unittest.TestCase):
    """A role with no pay data gets the market rate for its kind of work, where published data covers you."""

    def figures(self, **pages: dict[str, Any]) -> Any:
        from unittest import mock

        from rolecrawl import pay as module

        asked: list[str] = []

        def lookup(name: str) -> dict[str, Any] | None:
            asked.append(name)
            return pages.get(name.replace(" ", "_").replace("-", "_"))

        self.asked = asked
        return mock.patch.object(module, "itjobswatch", side_effect=lookup)

    def page(self, median: int, n: int = 200) -> dict[str, Any]:
        return {"median": median, "p25": median - 10000, "p75": median + 10000, "n": n, "period": "x", "title": "t"}

    def test_any_field_gets_its_own_page_not_only_frontend(self) -> None:
        with self.figures(senior_data_engineer=self.page(75000), python_developer=self.page(70000)):
            p = pay(listing(title="Senior Data Engineer", text="Spark and dbt."), [], None)
            self.assertEqual((p["pay_min"], p["pay_max"], p["pay_basis"]), (65000, 85000, "Market rate"))
            p = pay(listing(title="Python Developer", text="Django."), [], None)
            self.assertEqual(p["pay_max"], 80000)

    def test_a_senior_page_with_too_few_salaries_falls_back_to_the_role_at_any_level(self) -> None:
        for least in (20, "20"):  # as a number or a text, in your own copy of the list
            with (
                self.subTest(least),
                mock.patch.dict("rolecrawl.pay._MARKET", min_salaries=least),
                self.figures(senior_ios_developer=self.page(90000, n=17), ios_developer=self.page(80000, n=44)),
            ):
                p = pay(listing(title="Senior iOS Developer", text="Swift."), [], None)
                self.assertEqual(self.asked, ["senior ios developer", "ios developer"])
                self.assertEqual(p["pay_max"], 90000)

    def test_the_table_has_the_rounded_rate_with_its_credit_and_the_fold_the_exact_figures(self) -> None:
        page = self.page(74999, n=1454) | {"title": "ios developer", "period": "6 months to 22 Dec 2026"}
        with self.figures(ios_developer=page):
            p = pay(listing(title="iOS Developer", text="Swift."), [], None)
        self.assertEqual(
            p["detail"],
            "Not given. The middle half of UK adverts for an ios developer pay about £65,000 to £85,000 "
            "([ITJobsWatch](https://www.itjobswatch.co.uk), CC BY-NC-SA)",
        )
        self.assertEqual(
            p["more"],
            "The middle half is £64,999 to £84,999 and the median £74,999, from 1,454 permanent adverts in the "
            "6 months to 22 Dec 2026. The rate is the market's, not this company's",
        )

    def test_the_rate_is_about_a_figure_only_when_one_was_rounded(self) -> None:
        for low, high, said in (
            (65000, 85000, "pay £65,000 to £85,000"),
            (64999, 85000, "pay about £65,000 to £85,000"),
            (65000, 83626, "pay about £65,000 to £85,000"),
        ):
            with self.subTest(low=low, high=high):
                self.assertIn(said, market_rate("t", low, high))

    def test_a_tool_in_the_advert_never_changes_the_rate_its_title_gives(self) -> None:
        with self.figures(data_engineer=self.page(70000), software_engineer=self.page(65000)):
            for title in ("Data Engineer", "Software Engineer"):
                pay(listing(title=title, text="We build in React and TypeScript."), [], None)
        self.assertEqual(self.asked, ["data engineer", "software engineer"])

    def test_outside_the_sources_country_or_currency_pay_stays_unknown(self) -> None:
        with self.figures(software_engineer=self.page(70000)):
            for cfg in ({"country": "Germany"}, {"country": "United Kingdom", "currency": "EUR"}):
                with self.subTest(cfg):
                    p = pay(listing(title="Software Engineer", text="Go."), [], cfg)
                    self.assertEqual(p["pay_basis"], "Unknown")
        self.assertEqual(self.asked, [])

    def test_a_title_no_page_fits_stays_unknown(self) -> None:
        with self.figures():
            p = pay(listing(title="Head of Partnerships", text="Sales."), [], None)
        self.assertEqual((p["pay_basis"], self.asked), ("Unknown", []))


class MarketPayCache(unittest.TestCase):
    def test_the_page_is_fetched_without_the_lock_and_merged_with_the_file_as_it_is_now(self) -> None:
        from unittest import mock

        from rolecrawl import pay as module
        from rolecrawl import saved_files

        own_state_folder(self)
        locked_while_fetching: list[bool] = []

        def get(_url: str, **_kw: Any) -> str:
            locked_while_fetching.append(saved_files.holding_lock())
            # Another process saves a title meanwhile, as a run and an add both may.
            saved_files.update_state("market_pay.json", lambda now: now | {"Other": {"fetched": 1.0}}, {})
            return "Median annual salary (50 th Percentile) £70,000 Number of salaries quoted 300"

        with mock.patch.object(module, "get", side_effect=get):
            self.assertEqual(module.itjobswatch("Frontend Developer")["median"], 70000)  # type: ignore[index]
        self.assertEqual(locked_while_fetching, [False])
        self.assertEqual(sorted(saved_files.load_state("market_pay.json", {})), ["Frontend Developer", "Other"])

    def test_a_busy_lock_returns_the_figures_without_caching_them(self) -> None:
        from unittest import mock

        from rolecrawl import pay as module
        from rolecrawl import saved_files

        own_state_folder(self)
        page = "Median annual salary (50 th Percentile) £70,000 Number of salaries quoted 300"
        with (
            mock.patch.object(module, "get", return_value=page),
            mock.patch.object(module, "update_state", side_effect=saved_files.busy()),
            self.assertLogs("rolecrawl.pay", "WARNING"),
        ):
            self.assertEqual(module.itjobswatch("Frontend Developer")["median"], 70000)  # type: ignore[index]
