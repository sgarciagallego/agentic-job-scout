"""Tests for robots.py: RFC 9309's own examples, and the cases where Python's parser gives another answer."""

from __future__ import annotations

import time
import unittest

from rolecrawl.robots import Robots

EVERYONE = "User-agent: *\n"

# RFC 9309, 5.1, with the crawlers it names
SIMPLE = """User-Agent: *
Disallow: *.gif$
Disallow: /example/
Allow: /publications/

User-Agent: foobot
Disallow:/
Allow:/example/page.html
Allow:/example/allowed.gif

User-Agent: barbot
User-Agent: bazbot
Disallow: /example/page.html

User-Agent: quxbot
"""


def allows(text: str, path: str, agent: str = "rolecrawl") -> bool:
    return Robots(text, agent).allows(f"https://site.example{path}")


class TheRfcsExamples(unittest.TestCase):
    """The figures and examples of RFC 9309 (https://www.rfc-editor.org/rfc/rfc9309.txt)."""

    def check(self, cases: list[tuple[str, str, str, bool]]) -> None:
        for agent, text, path, answer in cases:
            with self.subTest(agent=agent, text=text, path=path):
                self.assertEqual(allows(text, path, agent), answer)

    def test_figure_2_groups_with_the_same_name_are_merged(self) -> None:
        text = "user-agent: ExampleBot\ndisallow: /foo\ndisallow: /bar\n\nuser-agent: ExampleBot\ndisallow: /baz\n"
        self.check([("ExampleBot", text, path, path == "/other") for path in ("/foo", "/bar", "/baz", "/other")])

    def test_figure_3_the_star_group_is_for_a_crawler_no_group_names(self) -> None:
        text = "user-agent: *\ndisallow: /foo\ndisallow: /bar\n\nuser-agent: BazBot\ndisallow: /baz\n"
        self.check([("ExampleBot", text, "/foo", False), ("ExampleBot", text, "/baz", True)])
        self.check([("BazBot", text, "/foo", True), ("bazbot", text, "/baz", False)])

    def test_figure_4_two_spellings_of_a_path_are_one(self) -> None:
        for rule, path in (
            ("/foo/bar?baz=quz", "/foo/bar?baz=quz"),
            ("/foo/bar?baz=https%3A%2F%2Ffoo.bar", "/foo/bar?baz=https%3a%2f%2ffoo.bar"),
            ("/foo/bar/ツ", "/foo/bar/%E3%83%84"),
            ("/foo/bar/%E3%83%84", "/foo/bar/ツ"),
            ("/foo/bar/%62%61%7A", "/foo/bar/baz"),
        ):
            with self.subTest(rule):
                self.assertFalse(allows(f"{EVERYONE}Disallow: {rule}", path))

    def test_figure_5_the_special_characters(self) -> None:
        self.check(
            [
                ("x", f"{EVERYONE}disallow: / # comment in line\n# comment on its own line\n", "/a", False),
                ("x", f"{EVERYONE}disallow: /\nallow: /this/path/exactly$", "/this/path/exactly", True),
                ("x", f"{EVERYONE}disallow: /\nallow: /this/path/exactly$", "/this/path/exactly/not", False),
                ("x", f"{EVERYONE}disallow: /\nallow: /this/*/exactly", "/this/very/path/exactly", True),
            ]
        )

    def test_figure_6_an_escaped_special_character_is_a_plain_one(self) -> None:
        star, dollar = f"{EVERYONE}Disallow: /path/file-with-a-%2A.html", f"{EVERYONE}Disallow: /path/foo-%24"
        self.check([("x", star, "/path/file-with-a-*.html", False), ("x", star, "/path/file-with-a-b.html", True)])
        self.check([("x", dollar, "/path/foo-$", False), ("x", dollar, "/path/foo-", True)])

    def test_section_5_1_the_simple_example(self) -> None:
        self.check(
            [
                ("anybot", SIMPLE, "/publications/a", True),
                ("anybot", SIMPLE, "/example/a", False),
                ("anybot", SIMPLE, "/a/b.gif", False),
                ("foobot", SIMPLE, "/example/page.html", True),
                ("foobot", SIMPLE, "/example/allowed.gif", True),
                ("foobot", SIMPLE, "/publications/a", False),
                ("barbot", SIMPLE, "/example/page.html", False),
                ("bazbot", SIMPLE, "/example/page.html", False),
                ("bazbot", SIMPLE, "/example/a", True),
                ("quxbot", SIMPLE, "/example/page.html", True),
            ]
        )

    def test_section_5_2_the_longest_match(self) -> None:
        text = "User-Agent: foobot\nAllow: /example/page/\nDisallow: /example/page/disallowed.gif\n"
        self.check([("foobot", text, "/example/page/disallowed.gif", False), ("foobot", text, "/example/page/a", True)])


class WhereParsersDiffer(unittest.TestCase):
    """Each of these is read wrongly by urllib.robotparser in some version that rolecrawl runs on."""

    def test_each_case_has_the_rfcs_answer(self) -> None:
        for name, text, path, answer in (
            ("a wildcard", f"{EVERYONE}Disallow: /*secret", "/a/secret", False),
            ("a wildcard before a query", f"{EVERYONE}Disallow: /*?page=", "/jobs?page=2", False),
            ("& and = beside one", f"{EVERYONE}Disallow: /jobs*&page=", "/jobs/api/search?q=x&page=2", False),
            ("an end after one", f"{EVERYONE}Disallow: /*.json$", "/a.json", False),
            ("the end of the root, another page", f"{EVERYONE}Disallow: /$", "/jobs", True),
            ("the end of the root", f"{EVERYONE}Disallow: /$", "/", False),
            ("a wildcard that allows", f"{EVERYONE}Disallow: /\nAllow: /*/jobs", "/x/jobs", True),
            ("a short allow first", f"{EVERYONE}Allow: /\nDisallow: /private", "/private/x", False),
            ("a longer allow after", f"{EVERYONE}Disallow: /\nAllow: /jobs", "/jobs/1", True),
            ("a tie", f"{EVERYONE}Disallow: /a\nAllow: /a", "/a", True),
            ("two groups for *", f"{EVERYONE}Disallow: /a\n\n{EVERYONE}Disallow: /b", "/b", False),
            ("the first of them", f"{EVERYONE}Disallow: /a\n\n{EVERYONE}Disallow: /b", "/a", False),
            ("two for us", "User-agent: rolecrawl\nDisallow: /a\n\nUser-agent: rolecrawl\nDisallow: /b", "/b", False),
            ("ours over *", f"{EVERYONE}Disallow: /\n\nUser-agent: RoleCrawl/5\nDisallow: /b", "/a", True),
            ("a blank line in a group", f"{EVERYONE}\nDisallow: /a", "/a", False),
            ("a Sitemap in one", f"User-agent: a\nSitemap: https://x.example/s\n{EVERYONE}Disallow: /a", "/a", False),
            ("a Crawl-delay in one", f"{EVERYONE}Crawl-delay: 1\nUser-agent: b\nDisallow: /a", "/a", False),
            ("a name inside ours", "User-agent: crawl\nDisallow: /\n", "/a", True),
            ("nothing disallowed", f"{EVERYONE}Disallow:\n", "/a", True),
            ("a byte order mark", f"\ufeff{EVERYONE}Disallow: /a", "/a", False),
            ("an escaped ~", f"{EVERYONE}Disallow: /%7Ea", "/~a", False),
            ("an escaped slash", f"{EVERYONE}Disallow: /a%2Fb", "/a/b", True),
            ("robots.txt itself", f"{EVERYONE}Disallow: /", "/robots.txt", True),
            ("a wildcard for nothing", f"{EVERYONE}Disallow: /a*b$", "/ab", False),
            ("one letter never counted twice", f"{EVERYONE}Disallow: /a*bb$", "/ab", True),
            ("a pattern with no slash", f"{EVERYONE}Disallow: *.pdf", "/x.pdf", False),
            ("a wildcard, then more", f"{EVERYONE}Disallow: /fish*.php", "/fish/x.php?id=1", False),
            ("a longer allow", f"{EVERYONE}Allow: /p\nDisallow: /", "/page", True),
            ("a wildcard longer than the allow", f"{EVERYONE}Allow: /page\nDisallow: /*.htm", "/page.htm", False),
            ("a rule before any group", f"Disallow: /\n{EVERYONE}Disallow: /a", "/b", True),
            ("old Mac line ends", "User-agent: *\rDisallow: /a", "/a", False),
            ("no file", "", "/a", True),
        ):
            with self.subTest(name):
                self.assertEqual(allows(text, path), answer)

    def test_an_address_with_no_path_is_the_root(self) -> None:
        self.assertFalse(Robots(f"{EVERYONE}Disallow: /$", "rolecrawl").allows("https://site.example"))


class CrawlDelay(unittest.TestCase):
    def test_the_delay_is_the_one_for_our_group(self) -> None:
        text = f"{EVERYONE}Crawl-delay: 5\n\nUser-agent: rolecrawl\nCrawl-delay: 0.5\nDisallow: /a\n"
        self.assertEqual(Robots(text, "rolecrawl").delay, 0.5)
        self.assertEqual(Robots(text, "other").delay, 5)

    def test_a_delay_that_is_no_number_is_none(self) -> None:
        for value in ("soon", "-1", "", "1e9", "²"):
            with self.subTest(value):
                self.assertEqual(Robots(f"{EVERYONE}Crawl-delay: {value}\n", "rolecrawl").delay, 0)


class HostileFiles(unittest.TestCase):
    def test_a_pattern_of_many_wildcards_and_a_file_of_many_rules_are_read_quickly(self) -> None:
        started = time.monotonic()
        many = Robots(f"{EVERYONE}Disallow: /{'*a' * 20_000}*b\n", "rolecrawl")
        self.assertTrue(many.allows(f"https://site.example/{'a' * 60_000}"))
        self.assertTrue(allows(EVERYONE + "Disallow: /*x*y\n" * 32_000, "/jobs/1"))
        self.assertLess(time.monotonic() - started, 10)  # far above what it takes: a slow match would never end
