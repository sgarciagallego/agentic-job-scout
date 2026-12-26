"""Tests for job_feeds.py: what each feed's adverts become, when the feeds may be read, and one that gives no answer."""

from __future__ import annotations

import collections
import contextlib
import io
import json
import time
import unittest
from typing import Any
from unittest import mock
from urllib.parse import urlsplit

from rolecrawl import (
    changes,
    collect,
    connections,
    gate,
    job_feeds,
    listings,
    saved_files,
    sources,
    web,
)
from rolecrawl.listings import Job

from .support import (
    CFG,
    PUBLIC,
    FakeNet,
    forget_sites,
    own_state_folder,
    page,
)


def wwr_feed(*adverts: tuple[str, str, str]) -> str:
    """A made-up We Work Remotely feed of (company and title, address, contract type)."""
    return (
        "<rss><channel>"
        + "".join(
            f"<item><title>{title}</title><region>Anywhere in the World</region><type>{kind}</type>"
            f"<description>Build it.</description><pubDate>Tue, 01 Dec 2026 15:04:05 +0000</pubDate>"
            f"<link>{url}</link></item>"
            for title, url, kind in adverts
        )
        + "</channel></rss>"
    )


class RemoteJobSites(unittest.TestCase):
    """The job sites are read for every kind of software job, and the gate keeps the ones you want."""

    ACME = ("Acme: Platform Engineer", "https://example.com/1", "Full-Time")
    BOLT = ("Bolt: Backend Engineer", "https://example.com/2", "Contract")
    CORE = ("Core: React Developer", "https://example.com/3", "Full-Time")
    WWR = "https://weworkremotely.com/categories/remote-{}-jobs.rss"

    def collected(self, pages: dict[str, Any]) -> tuple[list[Job], dict[str, dict[str, Any]], list[str]]:
        """Everything collected when only the feeds are read and each address answers from `pages`, and what was asked."""
        asked: list[str] = []

        def get(url: str, *_: Any, **__: Any) -> str | None:
            asked.append(url)
            answer = pages.get(url)
            if isinstance(answer, Exception):
                raise answer
            return answer

        with (
            mock.patch.object(collect, "load_companies", return_value=[]),
            mock.patch.object(job_feeds, "feeds_due", return_value=True),
            mock.patch.object(web, "get", side_effect=get),
            mock.patch.object(web, "get_json", side_effect=lambda url, **_: json.loads(get(url) or "null")),
        ):
            jobs, health = collect.collect()
        return jobs, health, asked

    def test_four_feeds_are_read_and_an_advert_in_two_of_them_is_kept_once(self) -> None:
        jobs, health, asked = self.collected(
            {
                self.WWR.format("front-end-programming"): wwr_feed(self.CORE),
                self.WWR.format("back-end-programming"): wwr_feed(self.BOLT, self.ACME),
                self.WWR.format("full-stack-programming"): wwr_feed(self.CORE),
                self.WWR.format("devops-sysadmin"): wwr_feed(self.ACME),
            }
        )
        self.assertEqual(
            sorted((j["co"], j["title"], j["url"], j["employment"]) for j in jobs),
            [
                ("Acme", "Platform Engineer", "https://example.com/1", "Full-Time"),
                ("Bolt", "Backend Engineer", "https://example.com/2", "Contract"),
                ("Core", "React Developer", "https://example.com/3", "Full-Time"),
            ],
        )
        self.assertEqual({j["src"] for j in jobs}, {"wwr"})
        self.assertEqual({name.split(":")[0] for name in health}, set(job_feeds.JOB_FEEDS))
        feeds = ("front-end-programming", "back-end-programming", "full-stack-programming", "devops-sysadmin")
        self.assertEqual(
            sorted(url for url in asked if urlsplit(url).hostname == "weworkremotely.com"),
            sorted(self.WWR.format(feed) for feed in feeds),
        )
        self.assertEqual(health["wwr:back-end-programming"], {"count": 2, "ok": True})

    def test_a_feed_behind_the_others_is_no_edit_and_the_gate_still_keeps_one_copy(self) -> None:
        page = wwr_feed(self.ACME)
        jobs, _, _ = self.collected(
            {
                self.WWR.format("back-end-programming"): page,
                self.WWR.format("devops-sysadmin"): page.replace("Build it.", "Build it well."),
            }
        )
        self.assertEqual(sorted(j["text"] for j in jobs), ["Build it well.", "Build it."])
        for reviewed in jobs:  # whichever copy was reviewed, today's adverts hold it, so nothing goes back to Claude
            stored = {reviewed["url"]: {"fp": listings.fingerprint(reviewed), "date": "2026-12-01"}}
            self.assertEqual(changes.flag_edited(jobs, {reviewed["url"]}, stored), [])
        wanted = CFG | {"job_titles": ["platform engineer"], "title_exclude": [], "advert_must_mention": []}
        self.assertEqual(len(gate.gate(jobs, wanted, set(), set())[0]), 1)

    def test_a_feed_that_fails_loses_only_its_own_adverts(self) -> None:
        no_feed = "<html><body>Back soon</body></html>"
        for broken in (None, "<rss><unclosed>", no_feed, OSError("the connection was reset")):
            with self.subTest(broken):
                jobs, health, _ = self.collected(
                    {
                        self.WWR.format("front-end-programming"): wwr_feed(self.CORE),
                        self.WWR.format("back-end-programming"): broken,
                        self.WWR.format("full-stack-programming"): wwr_feed(self.BOLT),
                        self.WWR.format("devops-sysadmin"): wwr_feed(self.ACME),
                    }
                )
                self.assertEqual(sorted(j["co"] for j in jobs), ["Acme", "Bolt", "Core"])
                self.assertEqual(
                    {k: health["wwr:back-end-programming"][k] for k in ("count", "ok")}, {"count": 0, "ok": False}
                )
                self.assertTrue(health["wwr:devops-sysadmin"]["ok"])

    def test_a_feed_with_no_adverts_has_answered(self) -> None:
        with mock.patch.object(web, "get", return_value="<rss><channel></channel></rss>"):
            self.assertEqual(job_feeds.wwr("devops-sysadmin"), [])

    def test_remotive_with_no_answer_or_no_list_of_jobs_counts_as_down(self) -> None:
        for broken in (None, "not json", "[]", '{"error": "busy"}'):
            with self.subTest(broken):
                _, health, _ = self.collected({"https://remotive.com/api/remote-jobs": broken})
                self.assertFalse(health["remotive:None"]["ok"])

    def test_remotive_is_asked_for_every_job_and_the_gate_drops_the_other_kinds(self) -> None:
        def advert(title: str) -> dict[str, str]:
            return {
                "company_name": "Acme",
                "title": title,
                "url": f"https://example.com/{title[0]}",
                "candidate_required_location": "Worldwide",
                "job_type": "full_time",
                "description": "Remote, worldwide.",
            }

        address = "https://remotive.com/api/remote-jobs"
        jobs, _, asked = self.collected(
            {address: json.dumps({"jobs": [advert("Data Engineer"), advert("Accountant")]})}
        )
        self.assertEqual([url for url in asked if "remotive" in url], [address])
        self.assertEqual(sorted(j["title"] for j in jobs), ["Accountant", "Data Engineer"])
        wanted = CFG | {"job_titles": ["data engineer"], "title_exclude": [], "advert_must_mention": []}
        passed, dropped = gate.gate(jobs, wanted, set(), set())
        self.assertEqual([j["title"] for j in passed], ["Data Engineer"])
        self.assertEqual(dropped, {"title": 1})


class FeedsThatGiveNoAnswer(unittest.TestCase):
    """A feed that gave no answer is down, and one that answered with no adverts is not."""

    FEEDS: tuple[tuple[str, Any, Any, Any], ...] = (
        ("himalayas", job_feeds.himalayas, ("dev", 1), {"jobs": []}),
        ("jobicy", job_feeds.jobicy, ("dev",), {"jobs": []}),
        ("remotive", job_feeds.remotive, (None,), {"jobs": []}),
        ("remoteok", job_feeds.remoteok, (None,), []),
        ("arbeitnow", job_feeds.arbeitnow, (None,), {"data": []}),
        ("hn_hiring", job_feeds.hn_hiring, (None,), {"hits": []}),
        ("workable_search", job_feeds.workable_search, ("dev",), {"jobs": []}),
    )

    def test_no_answer_or_one_without_its_list_is_down_and_an_empty_list_is_not(self) -> None:
        for name, read, args, empty in self.FEEDS:
            for body in (
                None,
                "",
                "<html>Sorry</html>",
                "null",
                '{"error": "busy"}',
                '{"jobs": null, "data": 1}',
                '"x"',
            ):
                with (
                    self.subTest(feed=name, body=body),
                    mock.patch.object(web, "get", return_value=body),
                    self.assertRaises(sources.SourceDownError),
                ):
                    read(*args)
            with (
                self.subTest(feed=name, body="empty"),
                mock.patch.object(web, "get", return_value=json.dumps(empty)),
            ):
                self.assertEqual(read(*args), [])

    def test_a_later_page_that_fails_keeps_the_pages_before_it(self) -> None:
        story = {"hits": [{"title": "Ask HN: Who is hiring?", "objectID": "7"}]}
        comment = {"parent_id": 7, "objectID": "8", "comment_text": "Acme | Engineer | Remote"}
        cases: tuple[tuple[Any, Any, list[Any]], ...] = (
            (job_feeds.arbeitnow, None, [{"data": [{"title": "Dev", "url": "u", "remote": True}]}, None]),
            (job_feeds.hn_hiring, None, [story, {"hits": [comment], "nbPages": 2}, None]),
            (job_feeds.workable_search, "dev", [{"jobs": [{"title": "Dev", "url": "u"}], "nextPageToken": "t"}, None]),
        )
        for read, args, answers in cases:
            with (
                self.subTest(read.__name__),
                mock.patch.object(web, "get_json", side_effect=answers),
                self.assertRaises(sources.SourceDownError) as down,
            ):
                read(args)
            self.assertEqual(len(down.exception.jobs), 1)

    def test_collect_keeps_what_a_failing_feed_gave_and_reports_it_down(self) -> None:
        def arbeitnow(_: object) -> list[dict[str, Any]]:
            raise sources.SourceDownError(
                "https://feed.example", [listings.job("arbeitnow", "Acme", "Dev", "", "", "https://u")]
            )

        def none(*_: object) -> list[dict[str, Any]]:
            return []

        others = ("himalayas", "jobicy", "remotive", "wwr", "remoteok", "hn_hiring", "workable_search")
        with contextlib.ExitStack() as stack:
            for name in others:
                stack.enter_context(mock.patch.object(job_feeds, name, mock.Mock(side_effect=none, __name__=name)))
            stack.enter_context(mock.patch.object(job_feeds, "arbeitnow", arbeitnow))
            stack.enter_context(mock.patch.object(collect, "load_companies", return_value=[]))
            stack.enter_context(mock.patch.object(job_feeds, "feeds_due", return_value=True))
            jobs, health = collect.collect()
        self.assertEqual([j["url"] for j in jobs], ["https://u"])
        self.assertEqual([n for n, h in health.items() if not h["ok"]], ["arbeitnow:None"])
        self.assertEqual(health["arbeitnow:None"]["count"], 1)

    def test_the_collect_command_leaves_the_feeds_for_the_runs_and_says_so(self) -> None:
        own_state_folder(self)
        with contextlib.ExitStack() as stack:
            fakes = [mock.Mock(return_value=[], __name__=name) for name in job_feeds.JOB_FEEDS]
            for name, fake in zip(job_feeds.JOB_FEEDS, fakes, strict=True):
                stack.enter_context(mock.patch.object(job_feeds, name, fake))
            stack.enter_context(mock.patch.object(collect, "load_companies", return_value=[]))
            stack.enter_context(mock.patch.object(collect, "setup_logging"))
            stack.enter_context(mock.patch("sys.argv", ["collect"]))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            said = stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
            for _ in range(5):
                collect.main()
            self.assertIn("The job feeds are not read", " ".join(said.getvalue().split()))
            self.assertEqual([f.call_count for f in fakes], [0] * len(fakes))
            collect.collect()  # a run
            self.assertTrue(all(f.called for f in fakes))


class Feeds(unittest.TestCase):
    def test_pay_with_a_character_that_no_note_can_hold_is_cleaned_like_the_rest_of_the_advert(self) -> None:
        from rolecrawl import listings

        listing = listings.job("remoteok", "Acme", "Web Developer", "", "", "https://example.com/1")
        for low, currency in ((50000, "GB\ud83dP"), ("50000\x00", "GBP")):
            with self.subTest(currency):
                found = listings.with_pay(listing, low, 60000, currency)
                self.assertEqual(found["pay"], "50000-60000 GBP")
                self.assertTrue(listings.fingerprint(found))  # which a half of a pair would stop, and the run with it

    def test_job_feeds_are_read_at_most_every_six_hours(self) -> None:
        from rolecrawl import job_feeds

        saved: dict[str, Any] = {}
        with (
            mock.patch.object(job_feeds, "load_state", side_effect=saved.get),
            mock.patch.object(job_feeds, "save_state", side_effect=saved.__setitem__),
        ):
            self.assertTrue(job_feeds.feeds_due())
            self.assertFalse(job_feeds.feeds_due())
            saved["feeds.json"] = {"read": time.time() - 5 * 3600}
            self.assertFalse(job_feeds.feeds_due())
            saved["feeds.json"] = {"read": time.time() - 7 * 3600}
            self.assertTrue(job_feeds.feeds_due())
            saved["feeds.json"] = {"read": time.time() + 9 * 24 * 3600}  # saved while the clock was ahead
            self.assertTrue(job_feeds.feeds_due())
            self.assertFalse(job_feeds.feeds_due())

    def test_a_record_that_also_lists_other_readings_does_no_harm(self) -> None:
        from rolecrawl import job_feeds

        now = time.time()
        saved: dict[str, Any] = {"feeds.json": {"read": now - 7 * 3600, "reads": [now - n for n in range(9)]}}
        with (
            mock.patch.object(job_feeds, "load_state", side_effect=saved.get),
            mock.patch.object(job_feeds, "save_state", side_effect=saved.__setitem__),
        ):
            self.assertTrue(job_feeds.feeds_due())
            self.assertFalse(job_feeds.feeds_due())
        self.assertEqual(list(saved["feeds.json"]), ["read"])

    def test_feeds_that_no_connection_was_made_to_are_read_by_the_next_run(self) -> None:
        from rolecrawl import collect, job_feeds

        own_state_folder(self)
        self.addCleanup(forget_sites)
        self.enterContext(mock.patch.object(web._log, "disabled", True))
        self.enterContext(mock.patch.object(web, "wait_turn", return_value=True))
        self.enterContext(mock.patch.object(connections, "_connected", set()))
        self.enterContext(mock.patch.object(collect, "load_companies", return_value=[]))
        names: dict[str, Any] = collections.defaultdict(lambda: None)  # this computer is offline
        before = {"read": time.time() - 7 * 3600}
        saved_files.save_state("feeds.json", before)
        with FakeNet(names, {}):
            forget_sites()
            _, health = collect.collect()
        self.assertFalse(any(source["ok"] for source in health.values()))
        self.assertEqual(saved_files.load_state("feeds.json", {}), before)
        names["remoteok.com"] = [PUBLIC]  # one feed is reached, and answers with an error
        with FakeNet(names, {"remoteok.com/api": page("busy", 500)}) as net:
            forget_sites()
            _, health = collect.collect()
        self.assertFalse(any(source["ok"] for source in health.values()))
        self.assertIn(PUBLIC, net.connected)
        self.assertFalse(job_feeds.feeds_due())
