"""Tests for website.py: the company's own website, from an advert's links or from the research, and never a wrong one."""

from __future__ import annotations

import re
import unittest

from rolecrawl import cards, collect, common, names, publish, website, yaml_text

from .support import listing

COMPANY = "Fennelbridge"
ADVERT = "https://boards.greenhouse.io/fennelbridge/jobs/7654321"
HOME = "https://www.fennelbridge.example"
# Pages that a job board or a hiring platform has for one company. None of them is the company's site.
ON_A_BOARD = (
    "https://fennelbridge.wd3.myworkdayjobs.com/en-GB/External/job/Leeds/Editor_R-104",
    "https://fennel-bridge.careers.hibob.com/jobs/1f2e",
    "https://fennelbridge.applytojob.com/apply/Qx81/Editor",
    "https://fennelbridge.breezy.hr/p/61b2-editor",
    "https://fennelbridge.recruitee.com/o/editor",
    "https://fennelbridge.teamtailor.com/jobs/12345-editor",
    "https://jobs.lever.co/fennelbridge/1111",
    "https://jobs.ashbyhq.com/fennelbridge",
    ADVERT,
)
ABOUT_IT = (
    "https://www.linkedin.com/company/fennelbridge",
    "https://uk.indeed.com/cmp/Fennelbridge",
    "https://www.glassdoor.co.uk/Overview/Working-at-Fennelbridge.htm",
    "https://www.crunchbase.com/organization/fennelbridge",
    "https://github.com/fennelbridge",
    "https://x.com/fennelbridge",
    "https://en.wikipedia.org/wiki/Fennelbridge",
    "https://find-and-update.company-information.service.gov.uk/company/01234567",
    "https://www.ycombinator.com/companies/fennelbridge",
    "https://www.pinterest.co.uk/fennelbridge",
    "https://vimeo.com/fennelbridge",
    "https://t.me/fennelbridge",
    "https://fennelbridge.github.io/",
    "https://fennelbridge.wordpress.com/",
    "https://fennelbridge.notion.site/",
)
CAREERS = (
    "https://careers.fennelbridge.example",
    "https://jobs.fennelbridge.example/editor",
    "https://fennelbridge.careers",
    "https://fennelbridge-careers.example",
    "https://fennelbridgecareers.example",
)
# Addresses that are no home page, or that lead somewhere else than they seem to
NOWHERE = (
    "https://192.168.1.20/",
    "http://127.0.0.1:8080/fennelbridge",
    "https://8.8.8.8/",
    "http://2130706433/",
    "http://0x7f.1/",
    "https://[::1]/",
    "http://localhost/",
    "http://fennelbridge/",
    "http://fennelbridge.local/",
    "http://fennelbridge.internal/",
    "http://fennelbridge.home.arpa/",
    "http://fennelbridge.lan/",
    "http://fennelbridge.corp/",
    "http://fennelbridge.home/",
    "https://www.fennelbridge.example:8443/",
    "https://www.fennelbridge.example@other.example/",
    "https://www.fennelbridge.example%2f@other.example/",
    "ftp://www.fennelbridge.example/",
    "javascript:alert(1)",
    "file:///etc/passwd",
    "https://[",
    "https://",
    "https://fennel_bridge.example/",
    "https://-fennelbridge.example/",
    "https://fennelbridge..example/",
)


class FromTheAdvert(unittest.TestCase):
    """A link in an advert whose host is the company's name is its website."""

    def found(self, *links: str, company: str = COMPANY, advert: str = ADVERT) -> str:
        return website.from_links(company, advert, links)

    def test_the_home_page_is_the_scheme_and_host_of_a_link_to_the_companys_site(self) -> None:
        for link in (HOME, f"{HOME}/", f"{HOME}/about/team?utm_source=board&gclid=1#who", HOME.upper(), f"{HOME}./x"):
            with self.subTest(link):
                self.assertEqual(self.found("https://partner.example/", link, *ABOUT_IT), HOME)

    def test_a_name_is_known_however_a_host_writes_it(self) -> None:
        for company, host in (
            ("Fennel Bridge", "fennelbridge.example"),
            ("Fennel Bridge", "fennel-bridge.co.uk"),
            ("Fennelbridge Ltd.", "www.fennelbridge.com.au"),
            ("Fennelbridge, Inc.", "fennelbridge.org"),
            ("Fennelbridge (formerly Dockleaf)", "fennelbridge.example"),
            ("Fennel & Bridge", "fennelandbridge.example"),
            ("Fennel & Bridge", "fennelbridge.example"),
            ("Fennelbridge.ai", "fennelbridge.ai"),
            ("Café Brücke", "cafebrucke.example"),
            ("Brücke", "xn--brcke-lva.example"),
        ):
            with self.subTest(company, host=host):
                self.assertEqual(self.found(f"https://{host}/jobs/1", company=company), f"https://{host}")

    def test_the_adverts_own_link_counts_when_it_is_on_the_companys_site(self) -> None:
        self.assertEqual(self.found(advert=f"{HOME}/join-us/editor"), HOME)

    def test_a_host_that_only_looks_like_the_companys_is_not_taken(self) -> None:
        for host in (
            "fennelbridge.example.org",
            "fennelbridge.com.other.example",
            "fennelbridge-jobs.example",
            "notfennelbridge.example",
            "fennelbridgebank.example",
            "fennelbridgé.other.example",
            "fenne1bridge.example",
            "xn--fnnelbridge-r8k.example",  # its second letter is Cyrillic
            "blog.fennelbridge.example",
            "bridge.example",
            "fennel.example",
        ):
            with self.subTest(host):
                self.assertEqual(self.found(f"https://{host}/"), "")

    def test_the_article_in_a_name_is_part_of_it(self) -> None:
        self.assertEqual(self.found("https://bridge.example", company="The-Bridge"), "")
        self.assertEqual(self.found("https://thebridge.example", company="The-Bridge"), "https://thebridge.example")

    def test_a_job_board_a_directory_and_a_careers_site_are_not_taken(self) -> None:
        for link in (*ON_A_BOARD, *ABOUT_IT, *CAREERS, *NOWHERE):
            with self.subTest(link):
                self.assertEqual(self.found(link), "")
        self.assertEqual(self.found(*ON_A_BOARD, *ABOUT_IT, *CAREERS, *NOWHERE, HOME), HOME)

    def test_with_two_hosts_that_both_have_the_name_nobody_is_sure(self) -> None:
        self.assertEqual(self.found(HOME, "https://fennelbridge.org/"), "")

    def test_with_www_and_without_it_is_one_site_and_https_comes_first(self) -> None:
        self.assertEqual(self.found(HOME, "https://fennelbridge.example/blog"), HOME)
        self.assertEqual(self.found("http://fennelbridge.example", HOME), HOME)
        self.assertEqual(self.found("http://fennelbridge.example"), "http://fennelbridge.example")

    def test_a_company_that_nobody_knows_the_name_of_has_no_site(self) -> None:
        # The host of the link then stands for the name (publish.company_of), and it can be a job board's
        for company in ("nicheboard.example", ""):
            self.assertEqual(self.found(company=company, advert="https://www.nicheboard.example/job/12"), "")

    def test_a_company_with_the_name_of_a_job_board_or_a_directory_gets_none(self) -> None:
        for company, link in (("Medium", "https://medium.com/x"), ("Breezy", "https://breezy.hr")):
            with self.subTest(company):
                self.assertEqual(self.found(link, company=company), "")
                self.assertEqual(website.from_answer(company, ADVERT, link), "")

    def test_the_job_sites_that_rolecrawl_reads_are_all_known_as_such(self) -> None:
        known = {re.sub(r"^www\.", "", host) for host in common._SHIPPED_HOSTS["one_site"]}
        for host in {*known, *collect.KEEPS_LINK.values(), "greenhouse.io", "ashbyhq.com", "lever.co"}:
            with self.subTest(host):
                self.assertEqual(website.from_answer(COMPANY, ADVERT, f"https://fennelbridge.{host}"), "")


class FromTheResearch(unittest.TestCase):
    """What the AI answers is checked by code before it goes into a note."""

    def answered(self, answer: object, company: str = COMPANY) -> str:
        return website.from_answer(company, ADVERT, answer)

    def test_a_site_of_another_name_than_the_company_is_taken(self) -> None:
        self.assertEqual(self.answered("https://quill360.example", company="Dockleaf"), "https://quill360.example")
        self.assertEqual(
            self.answered("https://quill360.example/en-gb/", company="Dockleaf"), "https://quill360.example"
        )

    def test_the_address_alone_is_kept_however_it_is_written(self) -> None:
        cited = f"([about]({HOME}/about))"
        for answer in (
            HOME,
            f" <{HOME}/> ",
            f"[Fennelbridge]({HOME}/?ref=x)",
            f"{HOME}.",
            f"{HOME} {cited}",
            f"- {HOME}",
        ):
            with self.subTest(answer):
                self.assertEqual(self.answered(answer), HOME)

    def test_a_page_further_down_the_companys_site_gives_its_home_page(self) -> None:
        for link in (
            f"{HOME}/about/?utm_source=x",
            f"{HOME}/en/about/team",
        ):
            with self.subTest(link):
                self.assertEqual(self.answered(link), HOME)

    def test_a_host_that_only_begins_like_the_name_has_to_be_a_home_page(self) -> None:
        for host in (
            "getfennelbridge.example",
            "fennel.example",
            "fennelbridgebank.example",
            "blog.fennelbridge.example",
        ):
            with self.subTest(host):
                self.assertEqual(self.answered(f"https://{host}/"), f"https://{host}")
                self.assertEqual(self.answered(f"https://{host}/partners/who"), "")

    def test_its_page_on_the_site_of_its_group_is_taken_and_any_other_page_there_is_not(self) -> None:
        group = "https://www.dockleaf-group.example"
        self.assertEqual(self.answered(f"{group}/fennelbridge/"), f"{group}/fennelbridge")
        for path in ("/companies/fennelbridge", "/2026/fennelbridge-raises-5m", "/directory/f", "/fennelbridge/jobs"):
            with self.subTest(path):
                self.assertEqual(self.answered(group + path), "")

    def test_a_short_name_inside_another_word_does_not_make_a_page_its_site(self) -> None:
        self.assertEqual(self.answered("https://arcade.example/games/arc", company="Arc"), "")

    def test_an_answer_with_a_doubt_or_without_an_address_leaves_it_empty(self) -> None:
        for answer in (
            None,
            "",
            "Not found",
            "www.fennelbridge.example",
            f"{HOME}, though it may be another company's",
            f"Perhaps {HOME}",
            f"{HOME} https://fennelbridge.org",
            ["https://www.fennelbridge.example", "and more"],
        ):
            with self.subTest(answer):
                self.assertEqual(self.answered(answer), "")

    def test_a_job_board_a_directory_and_an_address_that_leads_nowhere_are_refused(self) -> None:
        for link in (*ON_A_BOARD, *ABOUT_IT, *CAREERS, *NOWHERE, "https://www.example.com"):
            with self.subTest(link):
                self.assertEqual(self.answered(link), "")

    def test_nothing_that_would_break_the_properties_gets_through(self) -> None:
        for odd in ('"', "\n", "\\", "'", " #", ": ", "<%", "{", "\u2028", "\t"):
            for link in (f"{HOME}{odd}x", f"{HOME}/{odd}status: Applied", f"https://www.fennel{odd}bridge.example/"):
                with self.subTest(link):
                    found = self.answered(link)
                    self.assertIn(found, ("", HOME))
                    note = website.placed('---\nadvert: "x"\nstatus: "Shortlisted"\n---\n', found)
                    self.assertEqual(yaml_text.keys(note), ["advert", "website", "status"])
                    self.assertEqual(yaml_text.read(note, "website"), found)


NOTE = """---
status: "Shortlisted"
advert: "https://fennelbridge.example/jobs/1"
website:
pay_min: 40000
---

[[x|Application]]

## My notes

website: none
"""


class TheProperty(unittest.TestCase):
    """It is filled while it is empty. What you typed there is yours."""

    def test_an_empty_one_is_filled_and_nothing_else_changes(self) -> None:
        for empty in ("website:", 'website: ""', "website: ", "website: null", "website: ''"):
            with self.subTest(empty):
                filled = website.filled(NOTE.replace("website:\n", f"{empty}\n"), HOME)
                self.assertEqual(filled, NOTE.replace("website:\n", f'website: "{HOME}"\n'))

    def test_one_with_something_in_it_stays_as_you_typed_it(self) -> None:
        for typed in (
            " https://mine.example/start?x=1",
            ' "none, they only have an app"',
            "\n  - https://a.example",
            " # ask Sam",
            " |\n  https://a.example\n  https://b.example",
        ):
            with self.subTest(typed):
                note = NOTE.replace("website:\n", f"website:{typed}\n")
                self.assertEqual(website.filled(note, HOME), note)
                self.assertEqual(website.placed(note, HOME), note)

    def test_a_note_without_the_property_gets_it_below_the_advert(self) -> None:
        older = NOTE.replace("website:\n", "")
        self.assertEqual(website.placed(older), NOTE)
        self.assertEqual(website.filled(older, HOME), NOTE.replace("website:\n", f'website: "{HOME}"\n'))
        wrapped = older.replace('"https://fennelbridge.example/jobs/1"', "\n  https://fennelbridge.example/jobs/1")
        self.assertIn(f'/jobs/1\nwebsite: "{HOME}"\npay_min', website.filled(wrapped, HOME))
        without = older.replace('advert: "https://fennelbridge.example/jobs/1"\n', "")
        self.assertIn(f'pay_min: 40000\nwebsite: "{HOME}"\n---\n', website.filled(without, HOME))

    def test_an_empty_one_leaves_what_rolecrawl_knows_of_a_card_as_it_was(self) -> None:
        older = NOTE.replace("website:\n", "")  # its fingerprint is in cards.json from before there was a website
        self.assertEqual(cards.rest_of(NOTE), cards.rest_of(older))
        self.assertNotEqual(cards.rest_of(website.filled(NOTE, HOME)), cards.rest_of(older))

    def test_nothing_found_changes_no_note(self) -> None:
        for note in (NOTE, NOTE.replace("website:\n", ""), "", "No properties here.\n"):
            self.assertEqual(website.filled(note, ""), note)
            if not note.startswith("---"):
                self.assertEqual(website.placed(note, HOME), note)


class OfAnAdvert(unittest.TestCase):
    """publish.website_of asks the advert first, and the research when the advert does not say."""

    def of(self, research: str = "", **advert: object) -> str:
        job = listing(co="fennelbridge", url=ADVERT, verdict={"company_name": COMPANY}, **advert)
        return publish.website_of(job | {"research": {names.WEBSITE.key: research}})

    def test_the_advert_comes_first_then_the_research(self) -> None:
        text = f"{COMPANY} makes a visit planner. Read more at {HOME}/about, or on LinkedIn."
        self.assertEqual(self.of("https://other.example", text=text), HOME)
        self.assertEqual(self.of("https://other.example", text=COMPANY), "https://other.example")
        self.assertEqual(self.of("Not found", text=COMPANY), "")

    def test_a_link_that_the_text_does_not_show_counts(self) -> None:
        self.assertEqual(self.of(text=COMPANY, links=["https://partner.example", HOME]), HOME)

    def test_so_does_the_employers_own_page_of_an_advert_found_on_a_feed(self) -> None:
        self.assertEqual(self.of(text=COMPANY, employer_page=f"{HOME}/jobs/1"), HOME)


if __name__ == "__main__":
    unittest.main()
