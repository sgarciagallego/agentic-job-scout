"""Tests for figures.py: pay as adverts write it in each country, by the year, month, day and hour."""

from __future__ import annotations

import unittest

from rolecrawl import figures, places

USD = places.rates({})


def read(pay: str, currency: str, text: str = "", own: bool = False) -> figures.Reading:
    return figures.read({"pay": pay, "text": text}, currency, USD, own_dollar=own)


class YearlyPay(unittest.TestCase):
    """A range or a figure for a year, in the forms adverts use."""

    def check(self, currency: str, cases: dict[str, tuple[int | None, int]], own: bool = False) -> None:
        for pay, expected in cases.items():
            with self.subTest(pay):
                self.assertEqual(read(pay, currency, own=own).yearly, expected)

    def test_the_forms_european_adverts_use(self) -> None:
        self.check(
            "EUR",
            {
                "€40,000 - €50,000": (40000, 50000),
                "€40.000 - €50.000": (40000, 50000),
                "40.000 € - 50.000 €": (40000, 50000),
                "40 000 € - 50 000 €": (40000, 50000),
                "65.000 - 80.000 €": (65000, 80000),
                "65.000 € - 80.000 € pro Jahr": (65000, 80000),
                "EUR 40,000 - 50,000": (40000, 50000),
                "EUR 40000-50000": (40000, 50000),
                "40000-50000 EUR": (40000, 50000),
                "€40-50k": (40000, 50000),
                "EUR 45k": (None, 45000),
                "45,000 euro": (None, 45000),
                "45 k€ brut": (None, 45000),
                "€40.000,00": (None, 40000),
            },
        )
        self.check("CHF", {"CHF 120'000": (None, 120000)})

    def test_lakh_and_the_rest_of_the_forms_indian_adverts_use(self) -> None:
        self.check(
            "INR",
            {
                "₹3.5 - 4.5 LPA": (350000, 450000),
                "INR 5L - 7L CTC": (500000, 700000),
                "₹6-9 lakhs p.a.": (600000, 900000),
                "8 LPA": (None, 800000),
                "₹1.8 LPA": (None, 180000),
                "Rs 16 lakhs": (None, 1600000),
                "₹16L - ₹17L": (1600000, 1700000),
                "INR 1600K - 1700K": (1600000, 1700000),
                "INR 180000 - 240000 per year": (180000, 240000),
                "6,00,000 - 8,00,000 INR": (600000, 800000),
                "Rs 15,00,000": (None, 1500000),
            },
        )

    def test_a_dollar_from_your_own_country(self) -> None:
        self.check(
            "CAD",
            {
                "$115,000 - $135,000": (115000, 135000),
                "115 000 $ - 130 000 $": (115000, 130000),
                "$115,000.00 - $135,000.00 CAD": (115000, 135000),
            },
            own=True,
        )
        self.check(
            "AUD", {"AUD 175,000 - 195,000 + super": (175000, 195000), "$180k + super": (None, 180000)}, own=True
        )

    def test_a_number_that_only_stands_near_a_currency_is_not_pay(self) -> None:
        for text, currency in (
            ("Two-year service bond of ₹1,00,000.", "INR"),
            ("Health cover of ₹5 lakh.", "INR"),
            ("We serve 20 lakh customers.", "INR"),
            ("Insurance cover of ₹20 lakhs.", "INR"),
            ("Insurance cover of 20 lakhs.", "INR"),
            ("Competitive salary, $50,000 life insurance.", "USD"),
            ("Wir spenden 50.000 € an Vereine.", "EUR"),
            ("We gave £50,000 to charity.", "GBP"),
            ("We raised £200m and have 50k users.", "GBP"),
            ("A gym allowance of €50 a month.", "EUR"),
            ("Serve 40000 people with CAD tools.", "CAD"),
        ):
            with self.subTest(text):
                self.assertIsNone(read("", currency, text).high)

    def test_a_grade_before_a_salary_does_not_take_its_currency(self) -> None:
        self.assertEqual(read("Band 3 £40,000", "GBP").yearly, (None, 40000))

    def test_a_bonus_paid_by_the_month_leaves_the_salary_a_years(self) -> None:
        self.assertEqual(read("", "GBP", "Salary of £50,000 plus monthly bonus.").yearly, (None, 50000))


class WhereThePayStarts(unittest.TestCase):
    """A pay that names only its lower end can be any amount more, so it never puts an advert under the floor."""

    def test_a_figure_that_the_pay_starts_from_is_the_low_end_and_there_is_no_high_one(self) -> None:
        for pay in (
            "from 50000 GBP per year",
            "From £50,000",
            "£50k+",
            "£50k+ per year",
            "£50,000+ DOE",
            "£50,000 per year+",
            "Starting at £50,000",
            "Starting salary: £50,000",
            "Salary starts from around £50,000",
            "Minimum £50,000",
            "Minimum base salary of £50,000",
            "min. £50,000",
            "£50,000 minimum",
            "£50,000 p.a. (min)",
            "at least £50,000",
            "no less than £50,000",
            "£50,000 or more",
            "£50,000 and up",
            "ab 50.000 £",
            "vanaf £ 50.000",
            "à partir de 50 000 £",
        ):
            with self.subTest(pay):
                said = read(pay, "GBP")
                self.assertEqual((said.yearly, said.most, said.words), ((50000, None), None, pay))
                if pay != "min. £50,000":  # in a text, a full stop ends what "salary" is said of
                    self.assertEqual(read("", "GBP", f"Salary: {pay}.").yearly, (50000, None))

    def test_a_figure_that_is_the_most_or_the_whole_pay_stays_the_high_end(self) -> None:
        for pay in (
            "Up to £50,000",
            "£50,000",
            "£50,000 + bonus",
            "£50,000 plus shares",
            "£50,000 and up to 10% bonus",
        ):
            with self.subTest(pay):
                said = read(pay, "GBP")
                self.assertEqual((said.yearly, said.most), ((None, 50000), 50000))

    def test_a_range_keeps_both_ends_and_an_open_one_leaves_the_floor_unsure(self) -> None:
        for pay, most in (
            ("from £50,000 to £60,000", 60000),
            ("min £50,000, max £60,000", 60000),
            ("from £50,000 a year, up to £60,000", 60000),
            ("from £50,000 rising to £60,000", 60000),
            ("£50k - £60k+", None),
            ("£50,000 in Leeds; from £60,000 in London", None),
            ("from £50,000 in Leeds; up to £60,000 in London", None),
        ):
            with self.subTest(pay):
                said = read(pay, "GBP")
                self.assertEqual((said.yearly, said.most), ((50000, 60000), most))

    def test_a_sum_behind_it_that_is_no_other_end_of_the_pay_leaves_it_open(self) -> None:
        for pay, text, high in (
            ("from £50,000 plus up to £10,000 bonus", "", None),
            ("from £50,000 (max £2,000 relocation)", "", None),
            ("", "Salary from £50,000 plus up to £10,000 bonus", None),
            ("", "Salary from £50,000, up to £60,000", None),
            ("from £25 per hour, up to £35", "", None),
            ("40000 GBP", "Salary from £50,000, up to £80,000 for the right person", 50000),
            ("from £50,000 in London, up to £40,000 in Leeds", "", 50000),
        ):
            with self.subTest(pay or text):
                said = read(pay, "GBP", text)
                self.assertEqual((said.high, said.most), (high, None))

    def test_a_range_in_the_pay_field_stays_sure_when_the_text_says_only_where_it_starts(self) -> None:
        said = read("40000-50000 GBP", "GBP", "Salary from £40,000")
        self.assertEqual((said.yearly, said.most), ((40000, 50000), 50000))
        self.assertEqual(read("40000 GBP", "GBP", "Salary from £40,000").yearly, (40000, None))
        places = "Salary from £40,000 in Leeds and £50,000 - £55,000 in London"
        self.assertEqual(read("60000 USD", "GBP", places).most, None)  # the field is not what is read there

    def test_a_rate_that_the_pay_starts_from_has_no_high_end_either(self) -> None:
        for pay, low, per in (("from 25 per hour (GBP)", 25, "hour"), ("£400+ per day", 400, "day")):
            with self.subTest(pay):
                said = read(pay, "GBP")
                self.assertEqual((said.low, said.high, said.per, said.most), (low, None, per, None))


class SalariesInTheText(unittest.TestCase):
    """A figure in the text counts when the words beside it say it is pay."""

    def test_the_words_beside_a_figure_say_it_is_pay(self) -> None:
        for text in (
            "The base salary range for this role is £50,000 to £60,000.",
            "Salary\n£50,000 - £60,000",
            "£50,000 - £60,000 basic salary",
            "£50,000 - £60,000 per annum",
        ):
            with self.subTest(text):
                self.assertEqual(read("", "GBP", text).yearly, (50000, 60000))

    def test_dutch_words_say_that_a_sum_in_the_text_is_pay(self) -> None:
        for text, high, per in (
            ("Salaris: € 60.000.", 60000, "year"),
            ("€ 60.000,- per jaar", 60000, "year"),
            ("Uurtarief: max. € 95 p/u", 95, "hour"),
            ("Dagtarief € 650.", 650, "day"),
        ):
            with self.subTest(text):
                said = read("", "EUR", text)
                self.assertEqual((said.high, said.per), (high, per))
        self.assertIsNone(read("", "EUR", "Wij gaven € 60.000 aan een goed doel.").high)

    def test_a_sum_that_the_company_pays_towards_something_else_is_no_salary(self) -> None:
        for text in (
            "We pay up to £20,000 towards relocation.",
            "We also pay a £20,000 sign-on bonus.",
            "We will pay you a referral bonus of £20,000",
            "We'll pay £20,000 to help you with your relocation",
        ):
            with self.subTest(text):
                self.assertEqual(read("", "GBP", text), figures.Reading())
                self.assertEqual(read("", "GBP", f"{text}\nSalary: £80,000").yearly, (None, 80000))
        for text in (
            "Salary: £50,000 (relocation support available)",
            "We pay a salary of £50,000 (plus a learning budget)",
            "We pay £50,000 a year plus relocation",
            "As well as relocation we pay £50,000",
        ):
            with self.subTest(text):
                self.assertEqual(read("", "GBP", text).most, 50000)
                self.assertEqual(read("40000 GBP", "GBP", text).high, 50000)

    def test_a_purpose_behind_a_bracket_a_comma_a_colon_or_a_dash_leaves_the_floor_unsure(self) -> None:
        for text in (
            "We pay up to £50,000 (towards relocation)",
            "We pay up to £50,000 (to help with relocation)",
            "We pay up to £50,000 (relocation allowance)",
            "We pay £50,000 - sign-on bonus",
            "We pay £50,000: relocation",
            "We pay £50,000 (relocation included)",
            "We pay £50,000 (for the right person, relocation available)",
            "We can pay up to £50,000 for the right person, relocation available",
            "We pay £50,000 depending on experience, free lunch",
            "We pay £50,000 - relocation included",
        ):
            with self.subTest(text):
                for said in (read("", "GBP", text), read("40000 GBP", "GBP", text)):
                    self.assertEqual((said.high, said.most), (50000, None))
                # Beside pay that is higher it says nothing
                self.assertEqual(read("", "GBP", f"{text}\nSalary: £55,000").yearly, (None, 55000))
                self.assertEqual(read("55000 GBP", "GBP", text).most, 55000)

    def test_a_sum_in_doubt_gives_way_to_higher_pay_in_another_currency_or_for_a_shorter_time(self) -> None:
        text = "We pay up to £20,000 (to help with relocation)."
        self.assertEqual(read("90000 USD", "GBP", text).most, 70312)
        by_day = read("", "GBP", f"{text}\nWe pay £500 per day.")
        self.assertEqual((by_day.high, by_day.per, by_day.most), (500, "day", None))
        # Lower pay gives way to it, as it can be the salary after all, and so does a rate beside pay for a year
        for pay, more in (
            ("20000 USD", ""),
            ("", "\nWe pay £20 per hour for a weekend on call."),
            ("", "\nIn the US we pay $90 per hour."),
            ("40000 GBP", "\nWe pay £40 an hour for a weekend on call."),
        ):
            with self.subTest(pay=pay, more=more):
                said = read(pay, "GBP", f"We pay £70,000 (relocation included).{more}")
                self.assertEqual((said.high, said.per, said.most), (70000, "year", None))
        said = read("90000 USD", "GBP", "We pay £60,000 (relocation included).\nWe pay a salary of £50,000 in Leeds.")
        self.assertEqual((said.high, said.most), (50000, None))

    def test_a_sum_that_was_left_out_and_is_higher_than_the_pay_leaves_the_floor_unsure(self) -> None:
        said = read("50000 GBP", "GBP", "We pay up to £70,000 towards relocation.")
        self.assertEqual((said.high, said.most), (50000, None))
        self.assertEqual(read("50000 GBP", "GBP", "We pay up to £20,000 towards relocation.").most, 50000)

    def test_a_place_whose_pay_only_starts_somewhere_leaves_the_floor_unsure(self) -> None:
        said = read("from 40000 GBP (Leeds); 50000-55000 GBP (London)", "GBP")
        self.assertEqual((said.low, said.high, said.most), (40000, 55000, None))

    def test_a_higher_sum_elsewhere_in_the_text_leaves_the_floor_unsure(self) -> None:
        said = read("", "GBP", "Salary: £45,000 in Leeds, £60,000 in London.")
        self.assertEqual((said.high, said.most), (45000, None))


class Rates(unittest.TestCase):
    """Pay by the month, day or hour keeps its own figures and says what it can come to in a year."""

    def test_each_rate_is_read_with_what_it_is_for(self) -> None:
        for pay, currency, low, high, per in (
            ("€600 - €700 per day", "EUR", 600, 700, "day"),
            ("650 € pro Tag", "EUR", None, 650, "day"),
            ("720 € Tagessatz", "EUR", None, 720, "day"),
            ("€620/Tag", "EUR", None, 620, "day"),
            ("€85 per hour", "EUR", None, 85, "hour"),
            ("38 € pro Stunde", "EUR", None, 38, "hour"),
            ("€9,000 per month", "EUR", None, 9000, "month"),
            ("15000-18000 per month (CHF)", "CHF", 15000, 18000, "month"),
            ("₹25,000 per month", "INR", None, 25000, "month"),
            ("€ 5.500 - € 6.900 per maand", "EUR", 5500, 6900, "month"),
            ("€ 4.000 bruto per maand", "EUR", None, 4000, "month"),
            ("€ 4.000,- per maand", "EUR", None, 4000, "month"),
            ("€ 90 - € 110 p/u", "EUR", 90, 110, "hour"),
            ("€ 30 per uur", "EUR", None, 30, "hour"),
            ("€ 600 tot € 700 per dag", "EUR", 600, 700, "day"),
            ("Rs. 4,00,000/- per month", "INR", None, 400000, "month"),
            ("₹4,00,000 (monthly)", "INR", None, 400000, "month"),
        ):
            with self.subTest(pay):
                said = read(pay, currency)
                self.assertEqual((said.low, said.high, said.per), (low, high, per))

    def test_a_year_is_worked_out_from_a_month_only(self) -> None:
        self.assertEqual(read("₹25,000 per month", "INR").yearly, (None, 300000))
        self.assertEqual(read("€600 per day", "EUR").yearly, (None, None))

    def test_the_most_a_rate_can_come_to_allows_for_a_full_year(self) -> None:
        self.assertEqual(read("€600 per day", "EUR").most, 156000)
        self.assertEqual(read("€50 per hour", "EUR").most, 104000)
        self.assertEqual(read("£24.40 per hour", "GBP").most, 50752)  # and 24 an hour makes 49,920
        self.assertEqual(read("€4,000 per month", "EUR").most, 56000)  # 14 months, as in Spain

    def test_a_rate_in_the_text_is_read_and_never_sure(self) -> None:
        said = read("", "AUD", "Initial 12 month contract, $950 - $1,050 per day plus super.", own=True)
        self.assertEqual((said.low, said.high, said.per, said.most), (950, 1050, "day", None))
        self.assertEqual(said.words, "$950 - $1,050 per day")

    def test_a_yearly_figure_in_the_field_comes_before_a_rate_in_the_text(self) -> None:
        self.assertEqual(read("€110,000", "EUR", "Tagessatz 500 €.").yearly, (None, 110000))

    def test_pay_that_cannot_be_read_is_quoted_and_no_pay_is_not(self) -> None:
        self.assertEqual(read("€50 - €60", "EUR"), figures.Reading(words="€50 - €60"))
        self.assertEqual(read("₹15,000 per month stipend", "INR").words, "₹15,000 per month stipend")
        self.assertEqual(read("", "GBP", "The rate is £50 - £60.").words, "£50 - £60")
        for pay in ("", "Competitive", "Not disclosed"):
            self.assertEqual(read(pay, "GBP").words, "")

    def test_a_sum_for_something_else_is_never_quoted_as_the_pay(self) -> None:
        for text in (
            "Wellbeing & learning budget: £1000/year to spend on anything that helps you grow",
            "28 days of leave, and £1,500 per year to spend on your own learning.",
            "Monthly lifestyle and wellness contribution (up to £70 a month).",
            "Health & wellbeing allowance of up to £30 per month",
            "Private health and dental insurance, £1,000 a year towards the gym and your health",
            "Competitive salary\nPrivate medical insurance\n£1000/year learning budget",
            "Enhanced maternity pay\n£500 a year to learn with",
            "We pay £50 a month towards your gym.",
            "£1,000 per year learning and development budget",
            "£50 a month health and wellbeing allowance",
            "Learning budget (courses, books, conferences): £1,000 a year",
            "Budget for courses and conferences: £1,000 a year",
            "Training budget of approx. £1,000 per year",
        ):
            with self.subTest(text):
                self.assertEqual(read("", "GBP", text), figures.Reading())
        self.assertEqual(read("", "EUR", "Weiterbildungsbudget von ca. 1.000 € pro Jahr"), figures.Reading())

    def test_low_pay_beside_a_budget_is_still_quoted(self) -> None:
        for text, currency, words in (
            ("£40 a month for your gym. The rate is £50 - £60.", "GBP", "£50 - £60"),
            ("We offer £900 per month.\nStatutory sick pay\n£30 a month towards your gym", "GBP", "£900 per month"),
            ("A salary of £900 per month and a learning budget of £1,000 a year", "GBP", "£900 per month"),
            ("€950 per month + meal allowance", "EUR", "€950 per month"),
            ("₹15,000 per month stipend", "INR", "₹15,000 per month"),
            ("₹2.4 lakh per annum", "INR", "₹2.4 lakh per annum"),
            ("Stagevergoeding: € 500 per maand", "EUR", "€ 500 per maand"),
            ("Monatsgehalt: 1.000 €", "EUR", "1.000 €"),
            ("Werkstudent (100% Home Office): 1.000 € pro Monat", "EUR", "1.000 € pro Monat"),
            ("€1,050 gross per month including meal allowance", "EUR", "€1,050 gross per month"),
            ("£800 per month with free lunch", "GBP", "£800 per month"),
            ("Stagevergoeding van € 500 per maand inclusief reiskosten", "EUR", "€ 500 per maand"),
            ("Budget: 2.4 LPA", "INR", "2.4 LPA"),
            ("Stipend: ₹15,000 per month for training period of 3 months", "INR", "₹15,000 per month"),
            ("Get paid to learn: £900 per month", "GBP", "£900 per month"),
            ("Apprentice working towards a Level 4 diploma: £900 per month", "GBP", "£900 per month"),
            ("Fitness Coach (part-time): £800 per month", "GBP", "£800 per month"),
            ("Love fitness? Earn £900 per month", "GBP", "£900 per month"),
            ("A learning budget of £1,000 a year and a salary of £900 per month", "GBP", "£900 per month"),
            ("Internship allowance: £800 per month", "GBP", "£800 per month"),
        ):
            with self.subTest(text):
                self.assertEqual(read("", currency, text).words, words)
