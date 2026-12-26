"""Tests for places.py: countries and the places within reach."""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import places
from rolecrawl.gate import gate

from .support import CFG, listing, posix_only


class Countries(unittest.TestCase):
    def test_reachable_places_follow_the_country(self) -> None:
        de = CFG | {"country": "Germany", "locations_ok": [], "locations_blocked": []}
        us = CFG | {"country": "United States", "locations_ok": [], "locations_blocked": []}
        eu_job = listing(loc="Remote, EU", text="React role. " * 40)
        us_job = listing(loc="Remote, United States", text="React role. You must be located in the US. " * 20)
        self.assertEqual(len(gate([eu_job], de, set(), set())[0]), 1)  # Germany is in the EU
        self.assertEqual(
            len(gate([dict(eu_job)], CFG | {"locations_ok": [], "locations_blocked": []}, set(), set())[0]), 0
        )
        self.assertEqual(len(gate([us_job], us, set(), set())[0]), 1)
        self.assertEqual(len(gate([dict(us_job)], de, set(), set())[0]), 0)

    def test_a_country_that_you_added_needs_a_line_only_where_no_other_answer_does(self) -> None:
        kenya: dict[str, Any] = {"code": "KE", "short": "Kenya", "region": "Europe", "places": ["Nairobi"]}
        at_home = {"country": "Kenya"}
        with mock.patch.dict(places.COUNTRIES, Kenya=kenya):
            for cfg, lacks in ((at_home, "eu"), (at_home | {"currency": "USD"}, "eu")):
                with self.assertRaisesRegex(
                    SystemExit, rf"places\.toml has no line for {lacks} in \[countries\.Kenya\]"
                ):
                    places.country(cfg)
            kenya["eu"] = False
            with self.assertRaisesRegex(
                SystemExit, r"has no line for currency in \[countries\.Kenya\]\. Write it as in "
            ):
                places.country(at_home)
            self.assertEqual(places.country(at_home | {"currency": "USD"})["currency"], "USD")
            kenya["currency"] = "EUR"
            home = places.country(at_home)
            self.assertEqual((home["currency"], home["jobicy"]), ("EUR", ""))  # Jobicy is then asked for every country
            self.assertEqual(places.country({})["name"], "United Kingdom")

    def test_a_region_or_a_currency_that_your_list_has_not_is_a_stop_that_names_your_file(self) -> None:
        right: dict[str, Any] = {"code": "KE", "short": "Kenya", "region": "Europe", "places": ["Nairobi"]}
        right |= {"eu": False, "currency": "eur"}
        with mock.patch.dict(places.COUNTRIES, Kenya=right):
            self.assertEqual(places.country({"country": "Kenya"})["currency"], "EUR")
            for line, wrong, says in (
                ("region", "Atlantis", "region 'Atlantis'. Add it there, or correct the region of 'Kenya'."),
                ("currency", "KES", "currency 'KES'. Add it there, or choose another with "),
            ):
                with (
                    self.subTest(line),
                    mock.patch.dict(right, {line: wrong}),
                    self.assertRaisesRegex(SystemExit, rf"places\.toml has no {re.escape(says)}"),
                ):
                    places.country({"country": "Kenya"})

    def test_place_names_ending_in_a_dot(self) -> None:
        us = CFG | {"country": "United States", "locations_ok": [], "locations_blocked": []}
        job = listing(loc="Remote (U.S.)", text="React role, remote. " * 20)
        self.assertEqual(len(gate([job], us, set(), set())[0]), 1)

    def test_review_remote_values_follow_the_country(self) -> None:
        from rolecrawl import review

        enum = review.schema(places.country({"country": "Germany"}))["properties"]["remote"]["enum"]
        self.assertEqual(enum, ["Germany", "Europe", "Worldwide", "Unclear"])
        self.assertIn("UK", review.SCHEMA["properties"]["remote"]["enum"])


class Here(unittest.TestCase):
    """The country setup offers: the one this computer's time zone is in, or none."""

    def setUp(self) -> None:
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (zones := root / "share" / "zoneinfo").mkdir(parents=True)
        (zones / "zone.tab").write_text(
            "# a comment\nGB\t+513030-0000731\tEurope/London\nCA\t+4339-07923\tAmerica/Toronto\tEastern\n"
            "SE\t+5920+01803\tEurope/Stockholm\nAT\t+4813+01620\tEurope/Vienna\n",
            encoding="utf-8",
        )
        self.zones, self.clock = zones, root / "localtime"
        self.enterContext(mock.patch.object(places, "CLOCK", self.clock))
        self.enterContext(mock.patch("zoneinfo.TZPATH", (str(root / "none"), str(zones))))
        self.enterContext(mock.patch.dict(os.environ))
        os.environ.pop("TZ", None)

    def test_the_time_zone_names_the_country(self) -> None:
        for zone, country in (
            ("Europe/London", "United Kingdom"),
            (":America/Toronto", "Canada"),
            ("Europe/Vienna", ""),  # a country with no entry
            ("UTC", ""),
            ("EST5EDT", ""),
        ):
            with self.subTest(zone), mock.patch.dict(os.environ, {"TZ": zone}):
                self.assertEqual(places.here(), country)

    @posix_only("Windows has no /etc/localtime")
    def test_without_tz_it_is_the_zone_the_clock_links_to(self) -> None:
        self.assertEqual(places.here(), "")  # no clock file, as on Windows
        # Some systems link one zone's file to another with the same hours: the first name is the one that was chosen.
        (self.zones / "Europe").mkdir()
        (self.zones / "Europe" / "Berlin").touch()
        (self.zones / "Europe" / "Stockholm").symlink_to("Berlin")
        self.clock.symlink_to(self.zones / "Europe" / "Stockholm")
        self.assertEqual(places.here(), "Sweden")
        self.clock.unlink()
        self.clock.write_text("a copy of the zone's file, which names nothing", encoding="utf-8")
        self.assertEqual(places.here(), "")


# For each country: a town its list leaves out, a state or province, another country, and a town listed for another.
REMOTE_FROM: dict[str, tuple[str, str, str, str]] = {
    "United Kingdom": ("Leeds", "Yorkshire", "Kenya", "Berlin"),
    "Ireland": ("Galway", "Connacht", "Brazil", "Stockholm"),
    "Germany": ("Leipzig", "Bavaria", "United States", "Lisbon"),
    "France": ("Nantes", "Brittany", "Japan", "Amsterdam"),
    "Spain": ("Seville", "Andalusia", "Mexico", "Paris"),
    "Portugal": ("Braga", "Alentejo", "Nigeria", "Madrid"),
    "Netherlands": ("Utrecht", "Gelderland", "India", "Warsaw"),
    "Poland": ("Gdansk", "Silesia", "Ukraine", "Munich"),
    "Sweden": ("Malmo", "Scania", "Norway", "Zurich"),
    "Switzerland": ("Lausanne", "Ticino", "Austria", "Lyon"),
    "United States": ("Denver", "Ohio", "Canada", "Toronto"),
    "Canada": ("Halifax", "Alberta", "Philippines", "Seattle"),
    "Australia": ("Adelaide", "Queensland", "New Zealand", "Auckland"),
    "New Zealand": ("Dunedin", "Otago", "Australia", "Austin"),
    "India": ("Mumbai", "Kerala", "Pakistan", "Dublin, Ireland"),
    "Singapore": ("Jurong", "Tampines", "Malaysia", "Bengaluru"),
}


class PaperAndDates(unittest.TestCase):
    def test_paper_follows_the_country_until_you_choose_it(self) -> None:
        for given, paper in (
            ({"country": "United States"}, "letter"),
            ({"country": "Canada", "paper": "auto"}, "letter"),
            ({"country": "Germany"}, "A4"),
            ({}, "A4"),
            ({"country": "United States", "paper": "A4"}, "A4"),
            ({"country": "Germany", "paper": "letter"}, "letter"),
        ):
            with self.subTest(given):
                self.assertEqual(places.paper(given), paper)

    def test_a_date_is_written_as_the_language_of_the_letter_does(self) -> None:
        for locale, said in (
            ("en-GB", "5 March 2027"),
            ("en-AU", "5 March 2027"),
            ("en-US", "March 5, 2027"),
            ("en_CA", "March 5, 2027"),
            ("de-CH", "5. März 2027"),
            ("fr", "5 mars 2027"),
            ("es-ES", "5 de marzo de 2027"),
            ("pt-PT", "5 de março de 2027"),
            ("nl-NL", "5 maart 2027"),
            ("pl-PL", "5 marca 2027"),
            ("da-DK", "5. marts 2027"),
            ("sv-SE", "5 mars 2027"),
            ("nb-NO", "5. mars 2027"),
            ("it-IT", "5 marzo 2027"),
            ("", "5 March 2027"),
            ("ja-JP", "2027-03-05"),  # a language that is not listed: the form every country reads (ISO 8601)
        ):
            with self.subTest(locale):
                self.assertEqual(places.long_date(date(2027, 3, 5), locale), said)

    def test_every_country_with_letter_paper_or_no_photo_is_a_country_here_and_each_date_has_twelve_months(
        self,
    ) -> None:
        self.assertLessEqual({*places.LETTER_PAPER, *places.NO_PHOTO}, {*places.COUNTRIES})
        for code, form in places.DATES.items():
            with self.subTest(code):
                self.assertEqual(len(places.DATES[code.split("-")[0]]["months"]), 12)
                self.assertRegex(form["form"], r"\{day\}.*\{month\}|\{month\}.*\{day\}")
        for locale in {c["locale"] for c in places.COUNTRIES.values()}:
            self.assertNotEqual(places.long_date(date(2027, 3, 5), locale), "2027-03-05", locale)


class RemotePlaces(unittest.TestCase):
    """A remote advert is dropped only for a place known to be outside your country, wherever you live."""

    def result(self, country: str, loc: str) -> tuple[list[dict[str, Any]], dict[str, int]]:
        cfg = CFG | {"country": country, "currency": "", "salary_floor": 0, "locations_ok": [], "locations_blocked": []}
        return gate([listing(loc=loc, text="We use React. This role is fully remote.")], cfg, set(), set())

    def test_every_country_is_covered(self) -> None:
        self.assertEqual(set(REMOTE_FROM), set(places.COUNTRIES))

    def test_a_home_town_or_state_passes(self) -> None:
        for country, (town, state, *_) in REMOTE_FROM.items():
            for loc in (f"{town} (Remote)", f"Remote - {state}"):
                with self.subTest(country=country, loc=loc):
                    passed, _ = self.result(country, loc)
                    self.assertEqual(len(passed), 1)
                    known = state in places.STATES.get(country, []) and state in loc
                    self.assertEqual(passed[0]["where_doubt"] == "", known)

    def test_the_home_country_passes_without_a_doubt(self) -> None:
        for country in REMOTE_FROM:
            with self.subTest(country):
                self.assertEqual(self.result(country, f"Remote, {country}")[0][0]["where_doubt"], "")

    def test_another_country_or_a_town_listed_for_one_drops(self) -> None:
        for country, (*_, abroad, town) in REMOTE_FROM.items():
            for loc in (f"Remote - {abroad}", f"{town} (Remote)"):
                with self.subTest(country=country, loc=loc):
                    passed, dropped = self.result(country, loc)
                    self.assertEqual(passed, [])
                    self.assertIn(next(iter(dropped)), ("remote elsewhere", "location"))

    def test_a_hacker_news_header_with_no_place_passes(self) -> None:
        for country in REMOTE_FROM:
            with self.subTest(country):
                self.assertEqual(len(self.result(country, "Acme Payroll | Frontend Engineer | REMOTE")[0]), 1)

    def test_a_name_your_country_shares_never_drops_and_any_other_place_abroad_does(self) -> None:
        for country, loc, kept in [
            ("Canada", "London (Remote)", True),
            ("United States", "Cambridge, MA (Remote)", True),
            ("United States", "Vancouver, WA (Remote)", True),
            ("Canada", "Victoria (Remote)", True),
            ("Canada", "Cambridge, ON (Remote)", True),
            ("United States", "Valencia, CA (Remote)", True),
            ("United Kingdom", "Valencia (Remote)", False),
            ("Germany", "London (Remote)", False),
            ("United Kingdom", "San Francisco, CA (Remote)", False),
            ("United Kingdom", "Remote (Ontario)", False),
            ("United Kingdom", "Remote - Georgia", False),
            ("Ireland", "Hyderabad (Remote)", False),
        ]:
            with self.subTest(country=country, loc=loc):
                self.assertEqual(len(self.result(country, loc)[0]), int(kept))
        self.assertEqual(self.result("Canada", "London, Ontario (Remote)")[0][0]["where_doubt"], "")

    def test_a_shared_name_in_the_text_rules_out_only_people_from_neither_country(self) -> None:
        def drops(country: str, text: str) -> dict[str, int]:
            cfg = CFG | {"country": country, "currency": "", "salary_floor": 0}
            return gate([listing(loc=f"{country} (Remote)", text=f"React. {text}")], cfg, set(), set())[1]

        rule = {"restricted elsewhere": 1}
        self.assertEqual(drops("United Kingdom", "You must be based in San Francisco."), rule)
        self.assertEqual(drops("Germany", "You must be based in Vancouver."), rule)
        self.assertEqual(drops("Canada", "You must be based in London."), {})

    def test_every_shared_name_is_listed_for_one_of_its_countries(self) -> None:
        for name, owners in places.SHARED_NAMES.items():
            with self.subTest(name):
                self.assertLessEqual(set(owners), set(places.COUNTRIES))
                self.assertGreater(len(owners), 1)
                listed = [n for n in owners if name in places.COUNTRIES[n]["places"] + places.STATES.get(n, [])]
                self.assertTrue(listed)

    def test_every_other_name_of_a_country_is_for_a_listed_one_and_for_no_other(self) -> None:
        self.assertLessEqual(set(places.ALSO_CALLED), set(places.COUNTRIES))
        named = [name.lower() for names in places.ALSO_CALLED.values() for name in names]
        self.assertEqual(len(named), len(set(named)))
        self.assertFalse(set(named) & {name.lower() for name in places.ELSEWHERE})

    def test_new_england_is_in_the_united_states(self) -> None:
        self.assertEqual(self.result("United States", "Remote - New England")[0][0]["where_doubt"], "")
        self.assertEqual(self.result("Canada", "Remote - New England")[0], [])

    def test_a_states_name_in_the_text_never_drops(self) -> None:
        text = "We use React. Fully remote. If you are based in California, read our privacy notice."
        self.assertEqual(len(gate([listing(loc="Remote", text=text)], CFG, set(), set())[0]), 1)

    def test_your_copy_of_places_without_the_newer_lists_uses_the_shipped_ones(self) -> None:
        made = places.tables({"currencies": {}})
        self.assertIn("Kenya", made["ELSEWHERE"])
        self.assertIn("Ohio", made["STATES"]["United States"])
        self.assertEqual(places.tables({"currencies": {}, "elsewhere": ["Atlantis"]})["ELSEWHERE"], ["Atlantis"])


class Languages(unittest.TestCase):
    """A locale code becomes the language Claude is asked to write in, from [languages] in data/places.toml."""

    def test_each_known_locale_names_its_english(self) -> None:
        self.assertEqual(places.language({"locale": "en-GB"}), "British English")
        self.assertEqual(places.language({"locale": "en-US"}), "American English")
        self.assertEqual(places.language({"locale": "en-AU"}), "Australian English")

    def test_a_locale_is_matched_whatever_its_case_or_separator(self) -> None:
        self.assertEqual(places.language({"locale": "en_us"}), "American English")
        self.assertEqual(places.language({"locale": " EN-gb "}), "British English")

    def test_an_unknown_region_falls_back_to_the_language_with_the_code(self) -> None:
        self.assertEqual(places.language({"locale": "en-ZA"}), "English (en-ZA)")

    def test_an_unknown_language_falls_back_to_the_code_itself(self) -> None:
        self.assertEqual(places.language({"locale": "xx-YY"}), "xx-YY")

    def test_an_empty_locale_means_the_shipped_default(self) -> None:
        self.assertEqual(places.language({"locale": ""}), "British English")
        self.assertEqual(places.language({}), "British English")

    def test_every_country_suggests_a_locale_with_a_name(self) -> None:
        for name, c in places.COUNTRIES.items():
            with self.subTest(name):
                self.assertIn(c["locale"], places.LANGUAGES)

    def test_your_copy_of_places_without_languages_keeps_the_shipped_names(self) -> None:
        import os
        import tempfile
        from unittest import mock

        from rolecrawl import files

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"ROLECRAWL_HOME": tmp}):
            Path(tmp, "data").mkdir()
            shipped = (files.SHIPPED / "data" / "places.toml").read_text(encoding="utf-8")
            old = shipped.split("[languages]")[0] + "[currencies" + shipped.split("[currencies", 1)[1]
            Path(tmp, "data", "places.toml").write_text(
                old + '\n[languages]\nen-ZA = "South African English"\n', encoding="utf-8"
            )
            mine = files.reference("places")
            self.assertNotIn("en-GB", mine["languages"])  # a copy made before the table, plus one of its own
            names = places.tables(mine)["LANGUAGES"]
        self.assertEqual(names["en-GB"], "British English")
        self.assertEqual(names["en-ZA"], "South African English")
