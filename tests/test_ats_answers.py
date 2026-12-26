"""Tests for ats.py with a real answer of each platform, and with every way that asking for one can go wrong."""

from __future__ import annotations

import contextlib
import re
import unittest
from html import unescape
from pathlib import Path

from rolecrawl import ats, discover, sources
from rolecrawl.web import Refusal

from .support import CFG, PLATFORMS, SAVED, Answers, Request, platform_board, saved_answers

PAGE = (PLATFORMS / "page-for-people.html").read_text(encoding="utf-8")
FIELDS = ("title", "loc", "date", "url", "pay", "employment", "based")

# What can come in place of a company's job board: a status and a body, and the reason that a run gives for it.
FAILS = {
    "refused": (403, PAGE, Refusal.REFUSED),
    "asked for fewer requests": (429, PAGE, Refusal.BUSY),
    "not there": (404, PAGE, Refusal.GONE),
    "moved to the company's own site": (302, "", Refusal.ODD),
    "a page for people": (200, PAGE, Refusal.ODD),
    "a page for people that is also XML": (200, "<html><body>Back soon</body></html>", Refusal.ODD),
    "JSON in another form": (200, '{"error": "busy"}', Refusal.ODD),
}


def always(status: int, body: str) -> Answers:
    """The same answer to every request. A 302 leads to the company's own site, which has a page for people."""

    def answers(asked: Request) -> tuple[int, str, str]:
        there = asked["url"] == (site := "https://company.example/careers")
        return (200, "", PAGE) if there else (status, site if status == 302 else "", body)

    return answers


def reaches_somebody(text: str) -> list[str]:
    """Each email address and phone number in a text, however its HTML writes them, but for those in .example."""
    text = unescape(unescape(text))
    addresses = re.findall(r"[\w.+-]+@[\w.-]+\w", text)
    numbers = re.findall(
        r"(?<![\w.-])(?:\+\d|\(0?\d{2,4}\)|0\d{2,4} |\d{3}[-. ]\d{3}[-. ])[\d ()./-]{3,}\d(?![\w-])", text
    )
    return [a for a in addresses if not a.endswith(".example")] + numbers


class PlatformAnswers(unittest.TestCase):
    """Every platform in every case. One that is added without its answers fails here (decision 0080)."""

    maxDiff = None

    def test_every_platform_has_a_real_answer_or_says_why_it_has_none(self) -> None:
        self.assertEqual(set(SAVED), set(ats.READERS))
        for name, saved in SAVED.items():
            with self.subTest(name):
                self.assertNotEqual("fetched" in saved, "by_hand" in saved)
                files = {a["file"] for a in saved["asked"]}
                empty = f"empty{Path(saved['asked'][0]['file']).suffix}"
                self.assertEqual({p.name for p in (PLATFORMS / name).iterdir()}, {empty, *files})

    def test_every_advert_of_an_answer_is_read_with_each_field_that_it_fills(self) -> None:
        for name, saved in SAVED.items():
            with self.subTest(name):
                jobs, asked = platform_board(name, saved_answers(name))
                assert isinstance(jobs, list), jobs
                due = [{"headers": {}, "sent": "", **a} for a in saved["asked"]]
                self.assertEqual(asked, [{k: v for k, v in a.items() if k != "file"} for a in due])
                self.assertEqual({(j["src"], j["co"]) for j in jobs}, {(name, saved["company"].split("/")[0])})
                adverts = [dict.fromkeys(FIELDS, "") | a for a in saved["adverts"]]
                says = [a.pop("says", []) for a in adverts]
                self.assertEqual([{k: j[k] for k in FIELDS} for j in jobs], adverts)
                # Each once, and nothing where the list names no words
                self.assertEqual(
                    [[j["text"].count(w) for w in s] for s, j in zip(says, jobs, strict=True)],
                    [[1] * len(s) for s in says],
                )
                self.assertEqual([bool(j["text"]) for j in jobs], [bool(s) for s in says])

    def test_the_search_for_new_companies_reads_the_titles_and_places_that_a_run_reads(self) -> None:
        """It asks some platforms for less, and reads that by itself. A field that a platform renames has to reach it too."""
        for name, saved in SAVED.items():
            whole, first = saved_answers(name), PLATFORMS / name / saved["asked"][0]["file"]

            def answers(asked: Request, whole: Answers = whole, first: Path = first) -> tuple[int, str, str]:
                with contextlib.suppress(KeyError):
                    return whole(asked)
                return 200, "", first.read_text(encoding="utf-8")

            with self.subTest(name):
                found, _ = platform_board(name, answers, lambda entry: discover.light(entry, CFG))
                jobs, _ = platform_board(name, whole)
                assert isinstance(found, list) and isinstance(jobs, list)
                # Workday's search gives titles that a run leaves out, and no way of working after the place
                there = {(j["title"], j["loc"].partition(" (")[0] if name == "workday" else j["loc"]) for j in jobs}
                self.assertLessEqual(there, {(j["title"], j["loc"]) for j in found})

    def test_a_company_with_no_open_jobs_has_an_empty_board(self) -> None:
        for name in ats.READERS:
            [empty] = (PLATFORMS / name).glob("empty.*")
            with self.subTest(name):
                self.assertEqual(platform_board(name, always(200, empty.read_text(encoding="utf-8")))[0], [])

    def test_anything_else_is_a_job_board_that_is_down_and_never_an_empty_one(self) -> None:
        """Taken for an empty one twice in a row, it would have the roles that you track there marked Closed."""
        for case, (status, body, why) in FAILS.items():
            for name in ats.READERS:
                with self.subTest(name, case=case):
                    down, asked = platform_board(name, always(status, body))
                    assert isinstance(down, sources.SourceDownError), down
                    self.assertEqual((down.why, down.jobs), (why, []))
                    # The address, for the log: HiBob's is the site that its address belongs to
                    self.assertIn(str(down), [a["url"].removesuffix("/api/job-ad") for a in asked])

    def test_lever_asks_its_eu_instance_only_for_a_company_that_the_global_one_does_not_have(self) -> None:
        for status, hosts in ((404, ["api.lever.co", "api.eu.lever.co"]), (403, ["api.lever.co"])):
            _, asked = platform_board("lever", always(status, ""))
            self.assertEqual([a["url"].split("/")[2] for a in asked], hosts)
        saved = saved_answers("lever")

        def only_eu(asked: Request) -> tuple[int, str, str]:
            url = asked["url"].replace("api.eu.lever.co", "api.lever.co")
            return (404, "", "") if url == asked["url"] else saved({**asked, "url": url})

        self.assertEqual(platform_board("lever", only_eu)[0], platform_board("lever", saved)[0])

    def test_a_saved_answer_has_nobodys_email_address_or_phone_number(self) -> None:
        """What is saved is public. An address in it ends in .example."""
        for path in filter(Path.is_file, PLATFORMS.rglob("*")):
            self.assertEqual(reaches_somebody(path.read_text(encoding="utf-8")), [], path)
        for hidden in (
            "ada&#64;acme.com",
            "ada&amp;#64;acme.com",
            "(212) 555-0100",
            "212-555-0100",
            "+44 20 7946 0958",
            "020 7946 0958",
        ):
            self.assertEqual(len(reaches_somebody(f"Ask {hidden}, or ada@acme.example")), 1, hidden)


if __name__ == "__main__":
    unittest.main()
