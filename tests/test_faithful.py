"""Tests for faithful.py: whether a text says what the one it was written from says."""

from __future__ import annotations

import unittest

from rolecrawl import faithful


class Facts(unittest.TestCase):
    """facts(): one form for a number, a date and a link, however each is written."""

    def test_the_same_fact_written_in_two_ways_is_one(self) -> None:
        for one, other in (
            ("£65,000", "65k"),
            ("2026-12-01", "1 December 2026"),
            ("[a](https://x.example/a#:~:text=b)", "https://x.example/a/"),
            ("1,200 people", "about 1200 staff"),
            ("7.5%", "7.5 per cent"),
            ("2026-03", "March 2026"),
            ("Sept. 2026", "September 2026"),
            ("twelve people", "12 people"),
            ("twenty-five offices", "25 offices"),
            ("a hundred agencies", "100 agencies"),
            ("$20 million", "$20m"),
            ("1.5 billion", "1,500 million"),
            ("two dozen", "24"),
            ("5 to 10%", "5% to 10%"),
            ("£65-75k", "£65,000 to £75,000"),
        ):
            with self.subTest(one):
                self.assertEqual(faithful.facts(one), faithful.facts(other))

    def test_two_facts_are_two(self) -> None:
        for one, other in (
            ("1 May 2026", "1 June 2026"),
            ("48 people", "480 people"),
            ("7.5%", "75%"),
            ("5%", "5"),
            ("$20 million", "$20 billion"),
            ("$20 million", "$20"),
            ("20k", "20"),
            ("twelve people", "twenty people"),
            ("1,234,567 people", "1,234,568 people"),
        ):
            with self.subTest(one):
                self.assertNotEqual(faithful.facts(one), faithful.facts(other))

    def test_a_word_that_starts_as_a_month_does_is_none(self) -> None:
        self.assertEqual(faithful.facts("Marketing 5, 5 Junior roles. You may 5"), {"5"})

    def test_one_amount_in_two_currencies_is_two_facts_when_both_texts_name_one(self) -> None:
        for given, said, new in (
            ("Raised $20 million", "Raised £20 million", ["£20000000"]),
            ("Raised 20 million euros", "Raised $20m", ["$20000000"]),
            ("Pays €54,000 to €62,000", "Pays €54,000 to £62,000", ["£62000"]),
            ("Raised US$20 million", "Raised $20 million", []),
            ("Raised $20 million", "Raised 20 million dollars", []),
            ("Raised 20 million", "Raised £20 million", []),
            ("Pays £46,000, which is €54,000 or USD 54,000", "Pays $54,000", []),
            ("Pays 54.000 € a year", "Pays £54,000", ["£54000"]),
            ("Pays 54.000 € a year", "Pays €54,000", []),
        ):
            with self.subTest(given, said=said):
                self.assertEqual(faithful.invented(said, given), new)

    def test_the_first_number_of_between_and_has_the_unit_of_the_second(self) -> None:
        self.assertEqual(faithful.invented("5% to 10% more", "Between 5 and 10% more"), [])
        self.assertEqual(faithful.invented("Between 5 and 10% more", "5% to 10% more"), [])
        self.assertEqual(faithful.invented("$5 million to $10 million", "between $5 and $10 million"), [])
        self.assertEqual(faithful.invented("5% more", "5 offices and 10% more"), ["5%"])

    def test_a_month_by_itself_in_the_older_text_is_enough_for_one_with_a_year(self) -> None:
        for given in ("Raised money in 2026 (Feb).", "A post (February) names them, in 2026."):
            with self.subTest(given):
                self.assertEqual(faithful.invented("Raised money in February 2026", given), [])
        self.assertEqual(faithful.invented("Raised in September 2026", "Raised in 2026 (Sept)"), [])
        self.assertEqual(faithful.invented("Raised in May 2026", "Raised in 2026. It may grow"), ["may"])

    def test_the_number_of_a_list_the_name_of_a_note_and_one_of_many_are_none(self) -> None:
        self.assertEqual(faithful.facts("1. First\n2. Second, in [[Roles/Acme 9/Ad|the advert]]. It may help"), set())
        self.assertEqual(faithful.facts("one of the teams"), set())

    def test_a_number_may_come_back_in_figures_or_in_words_and_no_other_may(self) -> None:
        given = "Six months, two trips, one team, 5 to 10% more and twelve agencies."
        for said in ("6 months of 2 trips", "1 team", "5% to 10%", "10% more", "Twelve agencies", "six months"):
            with self.subTest(said):
                self.assertEqual(faithful.invented(said, given), [])
        for said, new in (
            ("7 months", "7"),
            ("eleven agencies", "11"),
            ("12% more", "12%"),
            ("two million", "2000000"),
        ):
            with self.subTest(said):
                self.assertEqual(faithful.invented(said, given), [new])


class TurnedRound(unittest.TestCase):
    """turned_round(): the sentence whose doubt went missing, and the one whose "not" did."""

    def found(self, said: str, given: str) -> tuple[bool, bool]:
        doubted, denied = faithful.turned_round([said], given)
        return bool(doubted), bool(denied)

    def test_a_doubt_that_is_missing_is_found(self) -> None:
        for doubt in (
            "It has 48 people, by one estimate.",
            "It reportedly has 48 people.",
            "It may have 48 people.",
            "It appears to have 48 people.",
            "It is said to have 48 people.",
            "It has 48 people. They could not be confirmed, so treat this as unverified.",
            "It is about to have 48 people.",
        ):
            with self.subTest(doubt):
                self.assertEqual(self.found("48 people", f"- {doubt}\n- It plans visits."), (True, False))
                self.assertEqual(self.found("48 people, by an estimate", f"- {doubt}"), (False, False))

    def test_a_fact_that_the_text_gives_without_a_doubt_as_well_is_let_through(self) -> None:
        given = "It has 48 people, by one estimate.\nIts own page says that it has 48 people."
        self.assertEqual(self.found("48 people", given), (False, False))
        self.assertEqual(self.found("It opened in May 2026", "It opened its office in May 2026."), (False, False))

    def test_a_not_that_is_missing_is_found(self) -> None:
        for given, said in (
            ("They do not sponsor visas for this role.", "They sponsor visas for this role"),
            ("It never closed an office.", "It closed an office"),
            ("The offer comes without a pension.", "The offer comes with a pension"),
            ("There is no bonus scheme for contractors.", "Contractors get the bonus scheme"),
        ):
            with self.subTest(given):
                self.assertEqual(self.found(said, given), (False, True))
                self.assertEqual(self.found(given, given), (False, False))

    def test_the_same_denied_in_other_words_is_let_through(self) -> None:
        given = "- No work in health or social care, which the advert says would help."
        for said in ("You have not worked in health or social care", "You lack work in health and social care"):
            self.assertEqual(self.found(said, given), (False, False))

    def test_a_sentence_about_something_else_is_let_through(self) -> None:
        given = "They do not sponsor visas.\nThe planner may be sold.\nThey plan visits for nurses."
        self.assertEqual(self.found("They plan visits for nurses", given), (False, False))

    def test_a_not_covers_only_what_it_denies(self) -> None:
        for given, said in (
            ("They sell to clinics directly and not through agents.", "They sell to clinics directly"),
            ("A pension at 5% and life cover, at no extra cost.", "A pension at 5% and life cover"),
            ("They have staff in 25 countries, but the page does not name them.", "They have staff in 25 countries"),
            ("A bonus and a pension (details not given).", "A bonus and a pension"),
            ("The advert gives no salary or leave figure.", "Ask for the salary and leave figure"),
        ):
            with self.subTest(given):
                self.assertEqual(self.found(said, given), (False, False))

    def test_a_doubt_covers_only_what_it_is_about(self) -> None:
        for given, said in (
            ("The role is about growth, which may matter to you.", "The role is about growth"),
            ("The office is in Leeds, so the contract type and the employer are unclear.", "The office is in Leeds"),
            ("Teams are expected to plan their own visits.", "Teams plan their own visits"),
        ):
            with self.subTest(given):
                self.assertEqual(self.found(said, given), (False, False))

    def test_a_not_at_the_end_covers_what_comes_before_it(self) -> None:
        for given, said in (
            ("Visa sponsorship: none.", "They offer visa sponsorship"),
            ("Visa sponsorship is offered to nobody.", "Visa sponsorship is offered"),
        ):
            with self.subTest(given):
                self.assertEqual(self.found(said, given), (False, True))
        self.assertEqual(self.found("You shipped 3 apps", "You shipped 3 apps with no ads."), (False, False))

    def test_neither_and_nor_deny_and_unchecked_is_a_doubt(self) -> None:
        given = "Your evidence does not mention Drupal or Joomla."
        self.assertEqual(self.found("Your evidence mentions neither Drupal nor Joomla", given), (False, False))
        given = "They have 48 people, by an unchecked profile."
        self.assertEqual(self.found("They have 48 people", given), (True, False))
        self.assertEqual(self.found("They have 48 people, unchecked", "They may have 48 people."), (False, False))

    def test_a_doubt_or_a_not_that_another_point_has_is_not_missing(self) -> None:
        for given, other in (
            ("Figures differ: the advert says 48 people, the profile 60.", "48 people or 60: the figures differ."),
            ("They do not sponsor visas for this role.", "Visas: they do not sponsor them for this role."),
        ):
            with self.subTest(given):
                said = given.removeprefix("Figures differ: ").replace(" not", "")
                self.assertNotEqual(faithful.turned_round([said], given), ("", ""))
                self.assertEqual(faithful.turned_round([said, other], given), ("", ""))

    def test_the_no_of_another_sentence_in_the_same_text_makes_up_for_nothing(self) -> None:
        given = "They do not sponsor visas for this role.\nNo pay is given."
        self.assertEqual(self.found("They sponsor visas for this role. No pay is given.", given), (False, True))
        given = "It has 48 people, by one estimate.\nThe pay is unclear."
        self.assertEqual(self.found("It has 48 people. The pay is unclear.", given), (True, False))

    def test_not_only_and_the_name_of_a_kind_of_firm_deny_nothing(self) -> None:
        for given, said in (
            ("A not-for-profit that trains 300 carers.", "A charity that trains 300 carers"),
            ("They not only build ships but also mend them.", "They build ships and mend them"),
            ("They sell no-code tools to hospitals.", "They sell tools to hospitals"),
        ):
            with self.subTest(given):
                self.assertEqual(self.found(said, given), (False, False))
        self.assertEqual(self.found("They answered the candidates", "No-one answered the candidates."), (False, True))

    def test_a_fact_told_wrongly_in_other_words_is_not_found(self) -> None:
        # What it cannot do, as decision 0067 says: it compares words, not what they mean
        self.assertEqual(self.found("They pay for permits", "They do not sponsor visas."), (False, False))
        self.assertEqual(self.found("They do not hire in Leeds", "They hire in Leeds."), (False, False))


class NothingFound(unittest.TestCase):
    def test_a_sentence_that_says_only_what_was_not_found_is_told_from_a_fact(self) -> None:
        for sentence in (
            "None found in the last year.",
            "The careers page did not load.",
            "I could not open the page.",
        ):
            self.assertTrue(faithful.says_nothing(sentence), sentence)
        for sentence in ("Nobody found a layoff, but the staff fell by half.", "They have no pension."):
            self.assertFalse(faithful.says_nothing(sentence), sentence)


if __name__ == "__main__":
    unittest.main()
