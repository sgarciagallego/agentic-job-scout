"""Tests for answers.py: what init reads from an answer, and what it refuses with a reason."""

from __future__ import annotations

import sys
import tempfile
import unittest
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import answers, places, settings

from .support import posix_only


class Refusals(unittest.TestCase):
    def refused(self, read: Callable[[str], Any], answer: str) -> str:
        with self.assertRaises(ValueError) as wrong:
            read(answer)
        return str(wrong.exception)


class Days(Refusals):
    def test_days_are_read_however_people_write_them(self) -> None:
        work_week = "weekdays"
        for typed, days in (
            ("daily", "daily"),
            ("Every day", "daily"),
            ("Mon to Sun", "daily"),
            ("weekdays", work_week),
            ("Monday to Friday", work_week),
            ("Mon-Fri", work_week),
            ("Mon \N{EN DASH} Fri", work_week),
            ("Monday through Friday", work_week),
            ("M-F", work_week),
            ("Fri, Mon, Tue, Thu, Wed", work_week),
            ("every weekday", work_week),
            ("weekends", ["Sat", "Sun"]),
            ("weekdays and Saturday", ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]),
            ("Mon, Thu", ["Mon", "Thu"]),
            ("Monday, Thursday", ["Mon", "Thu"]),
            ("mon thurs", ["Mon", "Thu"]),
            ("Mondays and Thursdays", ["Mon", "Thu"]),
            ("Mon-Wed, Fri", ["Mon", "Tue", "Wed", "Fri"]),
            ("Friday to Monday", ["Mon", "Fri", "Sat", "Sun"]),
            ("Mondays.", ["Mon"]),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.days(typed), days)
                self.assertEqual(settings.check("run_days", answers.days(typed)), [])

    def test_nothing_that_is_not_a_day_is_ever_read_as_one(self) -> None:
        for typed in (
            "weekly",
            "monthly",
            "sunny days",
            "every other Monday",
            "daily except Sunday",
            "not Monday",
            "Mon-Wed-Fri",  # three days, or all five
            "Mon-",
            "Mon to Mon",
            "twice a week",
            "2",
            ", ,",
            "",
        ):
            with self.subTest(typed):
                self.assertIn("Type daily, weekdays, or days such as Mon, Thu", self.refused(answers.days, typed))

    def test_a_day_with_a_slip_is_refused_with_the_nearest_one(self) -> None:
        self.assertIn("Did you mean Wednesday?", self.refused(answers.days, "Mon, Wendesday"))


class Options(Refusals):
    KINDS = settings.SETTINGS["employment_types"].choices
    SETUPS = settings.SETTINGS["work_setup"].choices

    def test_options_are_read_by_number_or_by_name(self) -> None:
        for typed, choices, picked in (
            ("2, 1", self.SETUPS, ["remote", "hybrid"]),
            ("1-3", self.SETUPS, ["remote", "hybrid", "on-site"]),
            ("onsite hybrid", self.SETUPS, ["hybrid", "on-site"]),
            ("Remote or hybrid", self.SETUPS, ["remote", "hybrid"]),
            ("3 & 1", self.KINDS, ["permanent", "contract"]),
            ("freelance, part time", self.KINDS, ["contract", "part-time"]),
            ("permanent, full-time", self.KINDS, ["permanent"]),
            ("fixed-term contract", self.KINDS, ["fixed-term"]),  # an employee until an end date, not a freelancer
            ("permanent contract", self.KINDS, ["permanent"]),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.options(typed, choices), picked)

    def test_an_answer_with_any_part_it_cannot_read_is_refused_whole(self) -> None:
        for typed, choices, part in (
            ("remote, hybird", self.SETUPS, "'hybird'"),
            ("not hybrid", self.SETUPS, "'not'"),
            ("1, 4", self.SETUPS, "'4'"),
            ("no contract", self.KINDS, "'no'"),
            ("permanent, freelnce", self.KINDS, "'freelnce'"),
        ):
            with self.subTest(typed):
                self.assertIn(part, self.refused(partial(answers.options, choices=choices), typed))
        self.assertIn("Did you mean hybrid?", self.refused(lambda a: answers.options(a, self.SETUPS), "remote, hybird"))
        self.assertIn("one or more", self.refused(lambda a: answers.options(a, self.SETUPS), ","))


class Lists(Refusals):
    def test_entries_are_told_apart_by_commas_or_semicolons(self) -> None:
        for typed, entries in (
            ("Java, Kubernetes", ["Java", "Kubernetes"]),
            ("SQL; Python", ["SQL", "Python"]),
            ("Java, Kubernetes, and Go", ["Java", "Kubernetes", "Go"]),
            ('"SQL", "Python"', ["SQL", "Python"]),
            (" , ", []),
            ("'SQL', 'Python'", ["SQL", "Python"]),
            ("don't know, can't say", ["don't know", "can't say"]),
            ("SQL, Python.", ["SQL", "Python"]),  # a last full stop only ends the answer
            ("Acme Inc., Bolt S.A., C++.", ["Acme Inc.", "Bolt S.A.", "C++."]),  # and these are part of the name
        ):
            with self.subTest(typed):
                self.assertEqual(answers.words(typed), entries)

    def test_a_last_full_stop_never_becomes_part_of_a_name_to_search_for(self) -> None:
        self.assertEqual(answers.titles("Data engineer, ML engineer."), ["Data engineer", "ML engineer"])
        self.assertEqual(answers.told("Data engineer.", ["Data engineer"]), "Read as Data engineer.")
        self.assertEqual(answers.towns("Leeds, Bury St."), ["Leeds", "Bury St."])
        self.assertEqual(answers.town("Leeds."), "Leeds")

    def test_an_entry_with_no_letter_or_number_is_refused(self) -> None:
        self.assertIn("'?' has no letter or number", self.refused(answers.names_or_none, "Java, ?"))
        self.assertIn("'...' has no letter or number", self.refused(answers.some_or_none, "honesty, ..."))

    def test_none_leaves_an_optional_answer_empty_and_is_never_an_entry(self) -> None:
        for typed in ("none", "None.", "no", "n/a", "n.a.", "nothing", "no thanks", "skip", "?", "-", ""):
            with self.subTest(typed):
                self.assertEqual(answers.some_or_none(typed), [])
                self.assertEqual(answers.names_or_none(typed), [])
                self.assertEqual(answers.optional(typed), "")
                self.assertEqual(answers.existing_files(typed), [])
                self.assertEqual(answers.master_cv(typed), "")
                self.assertEqual(answers.companies(typed), [])

    def test_what_a_letter_never_contains_can_be_punctuation_a_word_or_the_name_of_a_sign(self) -> None:
        dash = "\N{EM DASH}"
        for typed, bans in (
            (f"{dash}, -, leverage", [dash, "-", "leverage"]),
            (";", [";"]),
            ("...", ["..."]),
            ("?", ["?"]),
            ("delve, ;", ["delve", ";"]),
            ("synergy; leverage;", ["synergy", "leverage"]),
            ('"synergy", "leverage"', ["synergy", "leverage"]),
            ('"synergy"; "leverage" and "delve"', ["synergy", "leverage", "delve"]),
            ("'cutting edge'", ["cutting edge"]),
            ('"whether or not"', ["whether or not"]),
            ('","', [","]),
            ("leverage.", ["leverage"]),
            ("etc.", ["etc."]),
            ("em dash", [dash]),
            ("Em-dashes, exclamation marks, emdash", [dash, "!", dash]),
            ("no em dashes", [dash]),
            ("no", []),
            ("none.", []),
            (" ", []),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.banned(typed), bans)
        self.assertEqual(answers.told("em dashes", [dash]), f"Read as {dash}.")
        for typed in ("synergy and leverage", "synergy or leverage", "!; leverage"):
            with self.subTest(typed):
                self.assertIn("would be looked for as one name", self.refused(answers.banned, typed))

    def test_yes_is_no_answer_to_a_question_that_asks_what(self) -> None:
        for read in (answers.some_or_none, answers.names_or_none, answers.optional, answers.needed, answers.banned):
            with self.subTest(read.__name__):
                self.assertIn("Type the answer itself", self.refused(read, "yes"))

    def test_two_names_joined_by_and_are_never_looked_for_as_one(self) -> None:
        said = self.refused(answers.names_or_none, "Leeds, Toronto and Mississauga")
        self.assertIn("'Toronto and Mississauga' would be looked for as one name", said)
        self.assertIn('type Toronto, Mississauga. If it is one, type "Toronto and Mississauga".', said)  # both ways out
        self.assertEqual(answers.towns('"Leeds" and "Bradford"'), ["Leeds", "Bradford"])
        self.assertIn("type Leeds, Bradford.", self.refused(answers.towns, '"Leeds" and Bradford'))
        self.assertIn("quotation mark inside", self.refused(answers.towns, '"Leeds, Bradford'))
        self.assertEqual(answers.names_or_none('"Brighton and Hove", Leeds'), ["Brighton and Hove", "Leeds"])
        self.assertEqual(
            answers.some_or_none("honesty and openness"), ["honesty and openness"]
        )  # read by the AI, as words
        self.assertEqual(answers.titles("mobile or web developer"), ["mobile", "web developer"])  # as the gate reads it

    def test_a_name_with_and_in_it_is_offered_back_in_quotes(self) -> None:
        for name, shown in (
            ("Brighton and Hove", '"Brighton and Hove"'),
            ("Leeds", "Leeds"),
        ):
            with self.subTest(name):
                self.assertEqual(answers.quoted(name), shown)
                self.assertEqual(answers.towns(shown), [name])

    def test_a_slash_is_part_of_a_name_unless_a_space_stands_beside_it(self) -> None:
        self.assertEqual(answers.names_or_none("CI/CD, UI/UX"), ["CI/CD", "UI/UX"])
        for typed in ("React / Vue", "React/ Vue"):
            with self.subTest(typed):
                self.assertIn("type React, Vue.", self.refused(answers.names_or_none, typed))

    def test_what_job_sites_are_asked_for_is_a_list_of_names(self) -> None:
        self.assertEqual(answers.searches("data engineer or data analyst."), ["data engineer", "data analyst"])
        self.assertIn("as one name", self.refused(answers.searches, "data engineer and data analyst"))

    def test_job_titles_and_places_need_a_name_to_look_for(self) -> None:
        for typed in ("any", "none", "anything", "", "?"):
            with self.subTest(typed):
                self.assertIn("such as", self.refused(answers.titles, typed))
                self.assertIn("such as", self.refused(answers.searches, typed))
                self.assertIn("such as", self.refused(answers.towns, typed))

    def test_an_answer_that_is_needed_holds_a_word(self) -> None:
        self.assertEqual(answers.needed(" data engineering "), "data engineering")
        for typed in ("", "?", "none"):
            with self.subTest(typed):
                self.assertIn("needs an answer", self.refused(answers.needed, typed))

    def test_a_first_name_is_read_after_a_title(self) -> None:
        for name, first in (
            ("Dr Jo Lee", "Jo"),
            ("Prof. Dr. Jo Lee", "Jo"),
            ("Lee, Jo", "Jo"),
            ("Jo Lee, PhD", "Jo"),
            ("Dr", "Dr"),
        ):
            with self.subTest(name):
                self.assertEqual(answers.first_name(name), first)


class Places(Refusals):
    """The places you could get to, where one whole country among them puts every office in it within reach."""

    def test_a_town_with_its_country_or_state_after_it_is_one_place(self) -> None:
        for typed, read in (
            ("Leeds, UK", ["Leeds"]),
            ("Leeds, England, UK", ["Leeds"]),
            ("Leeds UK, York (UK)", ["Leeds", "York"]),
            ("leeds, uk", ["leeds"]),
            ("Austin, TX", ["Austin"]),
            ("Austin, Texas, USA", ["Austin"]),
            ("Paris, TX", ["Paris"]),
            ("Vienna, Austria", ["Vienna"]),
            ("London, Canada", ["London"]),  # there is one there too
            ("Frankfurt, Germany, Mainz", ["Frankfurt", "Mainz"]),
            ("Leeds, UK, Ireland", ["Leeds", "Ireland"]),  # another country, once the town has its own
            ("Leeds, England, Wales", ["Leeds", "Wales"]),  # and another part of the same one
            ("Leeds, West Yorkshire", ["Leeds", "West Yorkshire"]),  # on no list, so it stays
            ('"Brighton and Hove", UK', ["Brighton and Hove"]),
            ("New York, Boston", ["New York", "Boston"]),
            ("Washington, DC, Baltimore", ["DC", "D.C.", "Baltimore"]),  # not the state of Washington
            ('"Washington, D.C."', ["DC", "D.C."]),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.towns(typed), read)

    def test_a_country_or_state_that_may_be_a_place_of_its_own_is_asked_about(self) -> None:
        for typed, first in (
            ("Boston, New York", "New York, Boston"),
            ("Johor Bahru, Singapore", "Singapore, Johor Bahru"),
            ("Paris, Texas", "Texas, Paris"),
        ):
            with self.subTest(typed):
                self.assertIn(f"first: {first}.", self.refused(answers.towns, typed))

    def test_what_to_type_for_two_towns_never_names_the_country_that_the_first_is_in(self) -> None:
        for typed, advice, read in (
            ("Cambridge, UK and Oxford", "Cambridge, Oxford", ["Cambridge", "Oxford"]),
            ("Leeds, England and York and Hull", "Leeds, York, Hull", ["Leeds", "York", "Hull"]),
            ("Hull, Austin, TX & Dallas, TX", "Austin, Dallas", ["Austin", "Dallas"]),
            (
                "Leeds, UK and Ireland",
                "Ireland, Leeds",
                ["Ireland", "Leeds"],
            ),  # after the town it would say where that is
            ('"Brighton and Hove", UK and Leeds', '"Brighton and Hove", Leeds', ["Brighton and Hove", "Leeds"]),
        ):
            with self.subTest(typed):
                said = self.refused(answers.towns, typed)
                self.assertTrue(said.endswith(f" Type {advice}."), said)
                self.assertEqual(answers.towns(advice), read)
        for typed, advice in (  # nothing before it is a town, or it can be a place of its own
            ("England and Wales", "type England, Wales."),
            ("UK, England and Wales", "type England, Wales."),
            ("Boston, New York and Chicago", "type New York, Chicago."),
        ):
            with self.subTest(typed):
                self.assertIn(advice, self.refused(answers.towns, typed))

    def test_a_country_typed_by_itself_is_kept_and_what_that_means_is_said(self) -> None:
        for typed, said in (
            ("Malta", "Every office in Malta then"),
            ("Singapore", "Every office in Singapore then"),
            ("Leeds, UK, Ireland", "Every office in Ireland then"),
            ("uk, Texas", "Every office in the UK and in Texas then"),
        ):
            with self.subTest(typed):
                self.assertIn(said, answers.reach(answers.towns(typed)))
        for typed in ("Leeds", "Leeds, UK", "New York"):
            with self.subTest(typed):
                self.assertEqual(answers.reach(answers.towns(typed)), "")

    def test_a_slash_stands_between_two_places(self) -> None:
        for typed in ("Leeds/Bradford", "Leeds / Bradford"):
            with self.subTest(typed):
                self.assertEqual(answers.towns(typed), ["Leeds", "Bradford"])
        self.assertEqual(answers.towns('"Frankfurt/Oder"'), ["Frankfurt/Oder"])

    def test_the_town_you_live_in_is_offered_without_its_country_and_reads_back_whole(self) -> None:
        for typed, home, offered in (
            ("Leeds, UK", "Leeds", "Leeds"),
            ("Austin TX", "Austin", "Austin"),
            ("Albany, New York", "Albany", "Albany"),  # one home, so what follows it is where it is
            ("Hackney, London", "Hackney, London", "Hackney, London"),
            ("Brighton and Hove", "Brighton and Hove", '"Brighton and Hove"'),
            ("Hackney/London", "Hackney/London", "Hackney, London"),
            ("Washington, DC", "Washington, DC", "Washington, DC"),
            ("Malta", "Malta", "Malta"),
            ("none", "", ""),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.town(typed), home)
                self.assertEqual(answers.nearby(home), offered)
        self.assertEqual(answers.towns(answers.nearby("Brighton and Hove")), ["Brighton and Hove"])
        self.assertEqual(answers.nearby("Leeds, UK"), "Leeds")  # from a config.toml that holds it


class Companies(Refusals):
    def test_each_company_is_read_with_its_page(self) -> None:
        for typed, read in (
            ("Acme https://acme.com/careers", [("Acme", "https://acme.com/careers")]),
            ("Acme https://acme.com/careers.", [("Acme", "https://acme.com/careers")]),
            ("Acme (https://acme.com/careers)", [("Acme", "https://acme.com/careers")]),
            ("https://www.example.org/jobs", [("Example", "https://www.example.org/jobs")]),
            (
                "Acme https://acme.com/careers and Bolt: https://bolt.com/jobs",
                [("Acme", "https://acme.com/careers"), ("Bolt", "https://bolt.com/jobs")],
            ),
        ):
            with self.subTest(typed):
                found = answers.companies(typed)
                self.assertEqual([(c["name"], c["careers_url"]) for c in found], read)

    def test_an_answer_with_a_company_that_cannot_be_checked_is_refused_whole(self) -> None:
        for typed, said in (
            ("Acme https://acme.com/careers, Shopify", "'Shopify' has no careers page"),
            ("https://acme.com/careers Acme", "'Acme' has no careers page after it"),
            ("Acme https://acme.com/careers, Bolt https://www.linkedin.com/company/bolt", "never reads linkedin.com"),
        ):
            with self.subTest(typed):
                self.assertIn(said, self.refused(answers.companies, typed))


class Echo(unittest.TestCase):
    """What was understood is said when it is not simply what was typed."""

    def test_only_an_answer_that_was_changed_is_said(self) -> None:
        for typed, value, said in (
            ("weekdays", "weekdays", ""),
            ("Monday to Friday", "weekdays", "Read as weekdays."),
            ("mon,thu", ["Mon", "Thu"], ""),
            ("Mondays", ["Mon"], "Read as Mon."),
            ("uk", "United Kingdom", "Read as United Kingdom."),
            ("canada", "Canada", ""),
            ("1,000", 1000, "Read as 1000."),
            ("none", [], "Left empty."),
            ("", "", ""),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.told(typed, value), said)


class Salary(Refusals):
    def test_the_ordinary_ways_to_write_a_yearly_figure_are_read(self) -> None:
        for typed, code, value in (
            ("0", "GBP", 0),
            ("none", "GBP", 0),
            ("60000", "GBP", 60000),
            ("60,000", "GBP", 60000),
            ("£60k p.a.", "GBP", 60000),
            ("60,000.00 a year", "GBP", 60000),
            ("$110,000", "CAD", 110000),
            ("CA$110,000", "CAD", 110000),
            ("$62.5k", "USD", 62500),
            ("150000 AUD per annum", "AUD", 150000),
            ("60.000 €", "EUR", 60000),
            ("60 000 €", "EUR", 60000),
            ("60.000,00 €", "EUR", 60000),
            ("60k EUR", "EUR", 60000),
            ("CHF 120'000", "CHF", 120000),
            ("3,50,000", "INR", 350000),
            ("3.5 LPA", "INR", 350000),
            ("₹3.5 lakh", "INR", 350000),
            ("Rs. 12,00,000", "INR", 1200000),
            ("1.2 crore", "INR", 12000000),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.salary(typed, code), value)

    def test_a_figure_that_is_not_certain_is_refused_with_an_example(self) -> None:
        for typed, code in (
            ("60-70k", "GBP"),
            ("5000 a month", "GBP"),
            ("£60k", "EUR"),  # another currency
            ("3.5 lakh", "GBP"),
            ("3.5", "INR"),
            ("1.500k", "EUR"),  # one and a half thousand, or a million and a half
            ("60,00", "GBP"),
            ("1,00", "INR"),
            ("-5", "GBP"),
            ("plenty", "GBP"),
        ):
            with self.subTest(typed), self.assertRaisesRegex(ValueError, f"for a year in {code}, such as"):
                answers.salary(typed, code)

    def test_a_figure_too_small_for_a_year_is_asked_about(self) -> None:
        self.assertIn("60 GBP is too little for a year", self.refused(lambda a: answers.salary(a, "GBP"), "60"))


class Country(Refusals):
    def test_a_country_is_known_by_its_names_and_codes(self) -> None:
        for typed, name in (
            ("australia", "Australia"),
            ("uk", "United Kingdom"),
            ("England", "United Kingdom"),
            ("Deutschland", "Germany"),
            ("Republic of Ireland", "Ireland"),
            ("the Netherlands", "Netherlands"),
            ("USA", "United States"),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.country(typed), name)

    def test_a_slip_is_refused_with_the_nearest_name_and_what_to_do(self) -> None:
        said = self.refused(answers.country, "Austrlia")
        self.assertIn("Did you mean Australia?", said)
        self.assertIn("customising.md#reference-lists", said)

    def test_a_name_that_two_countries_have_is_not_guessed(self) -> None:
        for typed in ("London", "Georgia"):
            with self.subTest(typed):
                self.refused(answers.country, typed)


class OtherAnswers(Refusals):
    def test_a_plain_dollar_sign_is_the_dollar_of_the_country_you_live_in(self) -> None:
        for home, code in (("CAD", "CAD"), ("AUD", "AUD"), ("USD", "USD"), ("EUR", "USD")):
            with self.subTest(home):
                self.assertEqual(answers.currency("$", home), code)

    def test_a_currency_is_known_by_its_code_or_a_sign_only_it_has(self) -> None:
        self.assertEqual([answers.currency(a) for a in ("eur", "€", "A$")], ["EUR", "EUR", "AUD"])
        self.assertIn("such as EUR", self.refused(answers.currency, "pounds sterling"))

    def test_config_tomls_own_checks_answer_without_the_settings_name(self) -> None:
        said = self.refused(lambda a: answers.setting("run_times", [a]), "7am")
        self.assertEqual(said, "'7am' should be a 24-hour time like '07:00'.")

    def test_the_backend_is_read_however_it_is_spaced(self) -> None:
        self.assertEqual([answers.backend(a) for a in ("Claude Code", "API")], ["claude-code", "api"])
        self.assertIn("api", self.refused(answers.backend, "chatgpt"))

    def test_a_language_is_a_code_never_a_path(self) -> None:
        self.assertEqual([answers.locale(a) for a in ("en-GB", "de-DE", "fr")], ["en-GB", "de-DE", "fr"])
        self.assertEqual([answers.locale(a) for a in ("fil-PH", "en_ZA", "no-NO")], ["fil-PH", "en_ZA", "no-NO"])
        self.assertEqual([answers.locale(a) for a in ("en-gb", "en_US")], ["en-GB", "en-US"])  # as places.toml has it
        self.assertIn("such as en-GB", self.refused(answers.locale, "lv"))
        with mock.patch.dict(places.LANGUAGES, {"lv": "Latvian", "gsw": "Swiss German"}):  # from a list of your own
            self.assertEqual([answers.locale(a) for a in ("lv", "GSW")], ["lv", "gsw"])
        for typed in ("/vault", "yes", "no", "any", "usa", "xx"):
            with self.subTest(typed):
                self.assertIn("such as en-GB", self.refused(answers.locale, typed))

    def test_the_calls_a_day_are_a_whole_number(self) -> None:
        self.assertEqual([answers.calls(a) for a in ("400", "1,000", "1.000", "0")], [400, 1000, 1000, 0])
        self.assertIn("not a whole number", self.refused(answers.calls, "1,5"))  # never 15
        self.assertIn("such as 400, or 0 for no limit", self.refused(answers.calls, "lots"))


class Paths(Refusals):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_evidence_takes_a_folder_or_the_file_itself(self) -> None:
        (self.root / "Notes.md").mkdir()  # a folder, whatever its name says
        for typed, file in (
            ("~/Career", "~/Career/Evidence.md"),
            ("~/Career/", "~/Career/Evidence.md"),
            ("~/Career/Evidence.md", "~/Career/Evidence.md"),
            ("~/Career/skills.MD", "~/Career/skills.MD"),
            ("~/Career/notes.markdown", "~/Career/notes.markdown"),
            (f"{self.root}/Notes.md", f"{self.root}/Notes.md/Evidence.md"),
        ):
            with self.subTest(typed):
                self.assertEqual(answers.evidence(typed), file)

    def test_evidence_refuses_another_kind_of_file(self) -> None:
        (self.root / "evidence").write_text("x", encoding="utf-8")
        for typed in ("~/Career/evidence.docx", str(self.root / "evidence")):
            with self.subTest(typed):
                self.assertIn("is not a Markdown file", self.refused(answers.evidence, typed))

    def test_the_master_cv_is_an_html_file(self) -> None:
        self.assertEqual(answers.master_cv("~/Career/Master CV.html"), "~/Career/Master CV.html")
        self.assertIn("is not an HTML file", self.refused(answers.master_cv, "~/Desktop/cv.docx"))
        self.assertIn("is a folder", self.refused(answers.master_cv, str(self.root)))

    def test_a_folder_is_never_a_file_that_is_there(self) -> None:
        (self.root / "a").write_text("x", encoding="utf-8")
        self.assertIn("is a file", self.refused(answers.folder, str(self.root / "a")))
        self.assertEqual(answers.folder("~/Not there yet"), "~/Not there yet")

    def test_the_trackers_folder_is_one_inside_the_vault(self) -> None:
        for typed, inside in (
            ("Job search", "Job search"),
            ("Work/Jobs/", "Work/Jobs"),
            ("~/Notes/Work/Jobs", "Work/Jobs"),  # a full path to a folder that is inside it
        ):
            with self.subTest(typed):
                self.assertEqual(answers.inside(typed, "~/Notes"), inside)
        for typed in ("~/Documents/Jobs", "/Jobs", "../Jobs", "~/Notes", "none"):
            with self.subTest(typed):
                self.assertIn("such as Job search", self.refused(lambda a: answers.inside(a, "~/Notes"), typed))

    def test_a_backslash_in_the_trackers_folder_is_the_shells_or_on_windows_a_folder_inside_another(self) -> None:
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(answers.inside(r"Job\ search", "~/Notes"), "Job search")
            self.assertIn("such as Job search", self.refused(lambda a: answers.inside(a, "~/Notes"), r"Work\Jobs"))
        with mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(answers.inside(r"Work\Jobs", "~/Notes"), "Work/Jobs")

    @posix_only("Windows makes a path of any name")
    def test_the_home_folder_of_nobody_here_is_refused_with_the_path_probably_meant(self) -> None:
        for read in (
            answers.folder,
            answers.evidence,
            answers.master_cv,
            answers.existing_files,
            lambda a: answers.inside(a, "~/Notes"),
        ):
            self.refused(read, "~nobody-called-this/cv.html")
        said = self.refused(answers.folder, "~nobody-called-this/Jobs")
        self.assertIn("No user here is called nobody-called-this. Did you mean ~/nobody-called-this/Jobs?", said)

    def test_a_path_that_depends_on_where_you_are_is_refused(self) -> None:
        self.assertIn("is not a full path", self.refused(answers.path, "Career/cv.html"))

    def test_quotes_around_a_path_are_left_out(self) -> None:
        self.assertEqual(answers.path("'~/My CV.html'"), "~/My CV.html")

    @posix_only("a backslash is part of a path on Windows")
    def test_a_space_escaped_for_the_shell_is_a_space(self) -> None:
        self.assertEqual(answers.path("~/My\\ CV.html"), "~/My CV.html")

    def test_guides_have_to_be_there(self) -> None:
        guide = self.root / "voice.md"
        guide.write_text("x", encoding="utf-8")
        self.assertEqual(answers.existing_files(f"{guide}, "), [str(guide)])
        self.assertEqual(answers.existing_files(""), [])
        self.assertIn("no file at", self.refused(answers.existing_files, f"{guide}, {self.root / 'gone.md'}"))
