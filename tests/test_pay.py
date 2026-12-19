"""Tests for pay.py and the pay fields: salaries read from adverts and converted."""

from __future__ import annotations

import unittest
from typing import Any, ClassVar

from agentic_job_scout import places
from agentic_job_scout.gate import pay_max
from agentic_job_scout.pay import pay

from .support import listing


class Pay(unittest.TestCase):
    def test_pounds_from_text(self) -> None:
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

    def test_european_thousands_separators(self) -> None:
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
        self.assertEqual(p["detail"], "Stated in the advert ($90K – $120K • Offers Equity), converted to GBP.")
        self.assertEqual(p["pay_advertised"], "$90K – $120K • Offers Equity")

    def test_single_figure_has_no_low_end(self) -> None:
        p = pay(listing(pay="Up to £75,000"), [], self.RATES)
        self.assertEqual((p["pay_min"], p["pay_max"]), (None, 75000))
        self.assertEqual(p["detail"], "Stated in the advert.")

    def test_company_adverts_used_when_this_one_has_none(self) -> None:
        other = listing(url="https://example.com/2", title="Lead Frontend", pay="£80,000 - £100,000")
        p = pay(listing(), [other], self.RATES)
        self.assertEqual((p["pay_min"], p["pay_max"], p["pay_basis"]), (80000, 100000, "Company's other adverts"))
