"""Tests for pace.py: when a site may be asked next, and when it is left alone because it refused."""

from __future__ import annotations

import contextlib
import email.utils
import io
import math
import time
import unittest
import urllib.error
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest import mock

from rolecrawl import collect, connections, direct, discover, pace, saved_files, web

from .support import CFG, PATIENCE, PUBLIC, Clock, FakeNet, answer, forget_sites, own_state_folder, page


class OneSite(unittest.TestCase):
    """A job site that gives each company an address of its own is one site, however many addresses it is asked at."""

    def setUp(self) -> None:
        own_state_folder(self)
        forget_sites()
        self.addCleanup(forget_sites)
        self.clock = Clock()
        self.enterContext(mock.patch("time.time", self.clock.of_day))
        self.sent: list[tuple[str, float]] = []

    def ask(self, *hosts: str, refuse: str = "") -> list[str | None]:
        """What a page on each address gives. `refuse` answers "too many requests" to everything, with no time."""

        def opened(req: Any, **_: Any) -> Any:
            self.sent.append((req.host, self.clock.now - 1000))
            if refuse and (req.host == refuse or req.host.endswith(f".{refuse}")):
                raise urllib.error.HTTPError(req.full_url, 429, "x", {}, io.BytesIO())  # type: ignore[arg-type]
            return answer("" if req.full_url.endswith("/robots.txt") else "page", url=req.full_url)

        with (
            mock.patch.object(web.OPENER, "open", side_effect=opened),
            mock.patch("time.sleep", self.clock.sleep),
            mock.patch("time.monotonic", lambda: self.clock.now),
        ):
            return [web.get(f"https://{host}/jobs") for host in hosts]

    def test_every_address_of_one_site_shares_its_pace_and_robots_txt_counts(self) -> None:
        self.ask("acme.wd1.myworkdayjobs.com", "bolt.wd5.myworkdayjobs.com")
        self.assertEqual([at for _, at in self.sent], [0, 1, 2, 3])  # two robots.txt and two pages, a second apart

    def test_companies_on_other_sites_share_nothing(self) -> None:
        self.ask("acme.example", "bolt.example")
        self.assertEqual({at for _, at in self.sent}, {0})
        self.assertEqual(pace.site_of("notrecruitee.com"), "notrecruitee.com")
        self.assertEqual(pace.site_of("acme.recruitee.com"), "recruitee.com")

    def test_an_address_with_the_port_of_its_scheme_written_out_is_the_same_site(self) -> None:
        self.ask("acme.recruitee.com", "acme.recruitee.com:443", "acme.recruitee.com:8443")
        same, other = "acme.recruitee.com", "acme.recruitee.com:8443"
        self.assertEqual([host for host, _ in self.sent], [same, same, same, other, other])  # each robots.txt first

    def test_a_site_that_asked_for_time_is_not_asked_through_a_redirect_or_a_check_with_its_port_written_out(
        self,
    ) -> None:
        from rolecrawl import direct

        pages = {"other.example/": page("", 302, Location="http://busy.example:80/jobs")}
        with FakeNet({"other.example": [PUBLIC], "busy.example": [PUBLIC]}, pages) as net:
            web._robots.update({"http://other.example": (None, 0.0), "http://busy.example": (None, 0.0)})
            pace._left["busy.example"] = time.monotonic()
            self.assertEqual(web.fetch("http://other.example/").refused, web.Refusal.BUSY)
            self.assertIsNone(direct.status("http://busy.example:80/jobs"))
        self.assertEqual(net.looked_up, ["other.example"])

    def test_one_address_that_refuses_costs_no_other(self) -> None:
        acme, bolt = "acme.recruitee.com", "bolt.recruitee.com"
        for read in (False, True):  # whether it refuses its robots.txt, or that was read and it refuses a page
            forget_sites()
            self.sent.clear()
            if read:
                web._robots[f"https://{acme}"] = (None, 0.0)
            with self.subTest(read), self.assertLogs("rolecrawl.pace", "WARNING"):
                self.assertEqual(self.ask(acme, bolt, acme, refuse=acme), [None, "page", None])
                self.assertEqual([host for host, _ in self.sent].count(acme), 1)

    def test_many_requests_to_one_company_that_are_refused_at_once_count_as_one(self) -> None:
        busy = urllib.error.HTTPError("https://acme.recruitee.com/x", 429, "x", {}, io.BytesIO())  # type: ignore[arg-type]
        with self.assertLogs("rolecrawl.pace", "WARNING") as said:
            for _ in range(5):  # threads that had asked it before the first of them was refused
                self.assertFalse(pace.note_refusal("https://acme.recruitee.com/x", busy))
        self.assertEqual(len(said.output), 1)
        self.assertEqual(self.ask("bolt.recruitee.com"), ["page"])

    def test_sites_with_nothing_in_common_but_the_end_of_their_names_are_never_left_alone_together(self) -> None:
        for name in ("acme", "bolt", "core"):
            with self.assertLogs("rolecrawl.pace", "WARNING"):
                self.assertEqual(self.ask(f"{name}.example", refuse=f"{name}.example"), [None])
        self.assertEqual(self.ask("dyno.example"), ["page"])

    def test_three_companies_refused_in_a_row_leave_their_whole_place_alone_and_no_other(self) -> None:
        def companies(place: str) -> list[str]:
            return [f"{name}.{place}" for name in ("acme", "bolt", "core", "dyno", "echo")]

        for place, other in (
            ("wd5.myworkdayjobs.com", "acme.wd12.myworkdayjobs.com"),
            ("recruitee.com", "acme.teamtailor.com"),
            ("jobs.personio.de", "acme.jobs.personio.com"),
        ):
            with self.subTest(place), self.assertLogs("rolecrawl.pace", "WARNING") as said:
                forget_sites()
                self.sent.clear()
                pages = self.ask(*companies(place), other, refuse=place)
                self.assertEqual(pages, [None] * 5 + ["page"])
                self.assertEqual(sum(host.endswith(place) for host, _ in self.sent), pace.REFUSED_IN_A_ROW)
                self.assertIn(f"{place} asked for fewer requests", said.output[-1])

    def test_a_page_from_one_company_shows_that_the_place_does_not_refuse_everyone(self) -> None:
        for host in ("acme", "bolt", "core", "dyno"):
            web._robots[f"https://{host}.recruitee.com"] = (None, 0.0)
        for bad, good in (("acme", "core"), ("bolt", "core"), ("dyno", "core")):
            with self.assertLogs("rolecrawl.pace", "WARNING"):
                pages = self.ask(f"{bad}.recruitee.com", f"{good}.recruitee.com", refuse=f"{bad}.recruitee.com")
            self.assertEqual(pages, [None, "page"])

    def test_the_second_try_asks_a_place_that_was_left_alone_and_gives_up_after_three_again(self) -> None:
        hosts = [f"{name}.recruitee.com" for name in ("acme", "bolt", "core", "dyno", "echo")]
        with self.assertLogs("rolecrawl.pace", "WARNING"):
            self.ask(*hosts, refuse="recruitee.com")
            with mock.patch("time.monotonic", lambda: self.clock.now):
                rest = pace.rest_left(hosts[-1:])  # not asked itself: its place was left
            self.assertEqual(rest, 301)  # a second more, as the clocks of two programs can differ a little
            self.clock.now += rest
            self.sent.clear()
            with self.second_try():
                self.assertEqual(self.ask(*hosts, refuse="recruitee.com"), [None] * 5)
        self.assertEqual(len(self.sent), 3)

    @contextlib.contextmanager
    def second_try(self) -> Iterator[None]:
        with mock.patch("time.monotonic", lambda: self.clock.now), web.second_try(1200):
            yield

    def test_nothing_is_asked_after_the_second_try_has_ended(self) -> None:
        with self.second_try():
            self.assertEqual(self.ask("acme.recruitee.com"), ["page"])
            self.assertFalse(pace.had_no_turn())
            self.clock.now += 1198.5  # the end is still to come, and no turn before it
            self.assertEqual(self.ask("bolt.recruitee.com"), [None])  # its robots.txt, and then no turn is left
            self.sent.clear()
            self.assertEqual(self.ask("core.recruitee.com", "acme.recruitee.com"), [None, None])
            self.assertEqual(self.sent, [])
            self.assertEqual((pace.had_no_turn(), pace.had_no_turn()), (True, False))
        # What had no turn is not taken for closed by what the run still asks, such as whether a role is open.
        self.assertEqual(self.ask("core.recruitee.com", "acme.recruitee.com", "bolt.recruitee.com"), ["page"] * 3)

    def test_refusals_before_the_second_try_do_not_count_in_it(self) -> None:
        with self.assertLogs("rolecrawl.pace", "WARNING"):
            self.ask("acme.recruitee.com", "bolt.recruitee.com", refuse="recruitee.com")
            self.clock.now += 300
            with self.second_try():
                self.assertEqual(self.ask("acme.recruitee.com", refuse="acme.recruitee.com"), [None])
                self.assertEqual(self.ask("core.recruitee.com"), ["page"])

    def test_every_site_goes_slower_in_the_second_try_and_only_the_ones_that_refused_after_it(self) -> None:
        with self.assertLogs("rolecrawl.pace", "WARNING"):
            self.ask("busy.example", refuse="busy.example")
        self.clock.now += 300
        for host in ("busy.example", "fine.example"):
            web._robots[f"https://{host}"] = (None, 0.0)

        def gap(host: str) -> float:
            self.sent.clear()
            self.ask(host, host, host)
            return self.sent[2][1] - self.sent[1][1]

        with self.second_try():
            self.assertEqual((gap("busy.example"), gap("fine.example")), (1, 1))
        self.assertEqual((gap("busy.example"), gap("fine.example")), (1, 0.25))

    def test_a_company_that_asked_for_time_takes_no_turn_from_the_others(self) -> None:
        for host in ("acme", "bolt"):
            web._robots[f"https://{host}.recruitee.com"] = (None, 0.0)
        with (
            mock.patch("time.monotonic", lambda: self.clock.now),
            mock.patch("time.sleep", side_effect=self.clock.sleep) as slept,
        ):
            pace._paused["acme.recruitee.com"] = self.clock.now + 30
            self.assertTrue(pace.take_turn("bolt.recruitee.com", 0.25))
            self.assertEqual(self.clock.now, 1000)
            self.assertTrue(pace.take_turn("acme.recruitee.com", 0.25))
            self.assertEqual(self.clock.now, 1030)
        slept.assert_called_once_with(30)  # a wait of its own, and no turn after another until the time is over

    def test_a_company_that_asks_for_more_time_than_the_second_try_has_is_not_waited_for(self) -> None:
        with self.second_try(), mock.patch("time.sleep", self.clock.sleep):
            pace._paused["acme.recruitee.com"] = self.clock.now + 1201
            self.assertFalse(pace.take_turn("acme.recruitee.com", 0.25))
            self.assertEqual(self.clock.now, 1000)

    def test_a_page_read_after_a_redirect_counts_for_the_place_that_gave_it(self) -> None:
        pace._refused_in_a_row["jobs.personio.com"] = 2
        web._robots["https://acme.jobs.personio.de"] = (None, 0.0)
        page = answer("page", url="https://acme.jobs.personio.com/xml")
        with mock.patch.object(web.OPENER, "open", return_value=page), mock.patch("time.sleep"):
            self.assertEqual(web.get("https://acme.jobs.personio.de/xml"), "page")
        self.assertEqual(pace._refused_in_a_row, {})

    def test_every_platform_with_an_address_for_each_company_is_one_site(self) -> None:
        from rolecrawl import ats as platforms
        from rolecrawl import sources

        asked: list[str] = []

        def opened(req: Any, **_: Any) -> Any:
            asked.append(req.host)
            return answer("")

        for ats, read in platforms.READERS.items():
            slugs = ("acme/wd1/Jobs", "bolt/wd5/Jobs") if ats == "workday" else ("acme", "bolt")
            asked.clear()
            forget_sites()
            with (
                self.subTest(ats),
                mock.patch.object(web.OPENER, "open", side_effect=opened),
                mock.patch("time.sleep"),
            ):
                sites = []  # Lever has two, one of them in the EU
                for slug in slugs:
                    with contextlib.suppress(sources.SourceDownError):
                        read(slug)
                    sites.append({pace.site_of(host) for host in asked})
                self.assertEqual(sites[0], sites[1])

    def test_a_crawl_delay_is_kept_when_it_is_longer_than_the_usual_gap_and_up_to_ten_seconds(self) -> None:
        for asked, kept in (("0.1", 0.25), ("3", 3), ("3600", 10)):
            with self.subTest(asked):
                found = {"text": f"User-agent: *\nCrawl-delay: {asked}\n", "status": 200, "fetched": time.time()}
                web._robots["https://slow.example"] = web._rules("https://slow.example", found)
                self.sent.clear()
                self.ask("slow.example", "slow.example")
                self.assertEqual(self.sent[1][1] - self.sent[0][1], kept)
                self.clock.now += 60
        with mock.patch.dict(pace.HOSTS, max_gap=20):  # as the watcher does when you save your own hosts.toml
            self.sent.clear()
            self.ask("slow.example", "slow.example")
            self.assertEqual(self.sent[1][1] - self.sent[0][1], 20)

    def test_the_search_for_new_companies_goes_slower_whatever_the_settings_say(self) -> None:
        pace.unhurried(pace.discover_gap())
        self.ask("busy.example", "busy.example", "busy.example")
        self.assertEqual([at for _, at in self.sent][1:], [0, 1, 2])

    def test_your_own_older_copy_of_the_settings_keeps_the_pace_that_ships(self) -> None:
        older = {"default_gap": 0.25, "max_gap": 10, "gaps": {"api.lever.co": 2.0}, "feeds": {}}
        with mock.patch.object(pace, "HOSTS", older):
            self.assertEqual(pace.site_of("acme.recruitee.com"), "recruitee.com")
            self.assertEqual(pace.discover_gap(), 1.0)
            self.assertEqual(pace.feed_hours(), 6)
            self.assertEqual(pace.gap_of("acme.wd1.myworkdayjobs.com"), 1.0)
            self.assertEqual(pace.gap_of("api.lever.co"), 2.0)

    def test_your_own_copy_can_name_another_site_and_give_one_of_its_addresses_a_gap_of_its_own(self) -> None:
        mine = {"one_site": ["mine.example"], "gaps": {"mine.example": 2.0, "acme.mine.example": 3.0}}
        with mock.patch.dict(pace.HOSTS, mine):
            self.assertEqual(pace.site_of("acme.mine.example"), "mine.example")
            self.assertEqual(pace.gap_of("bolt.mine.example"), 2.0)
            self.assertEqual(pace.gap_of("acme.mine.example"), 3.0)


class RateLimits(unittest.TestCase):
    """A site that answers "too many requests" gets the time it asks for from every thread, once."""

    def setUp(self) -> None:
        forget_sites()
        self.addCleanup(forget_sites)
        web._robots["https://busy.example"] = web._robots["https://other.example"] = (None, 0.0)
        self.enterContext(mock.patch.object(web._log, "disabled", True))
        self.clock = Clock()
        self.enterContext(mock.patch("time.time", self.clock.of_day))
        self.sent: list[float] = []

    def ask(self, addresses: int, wait: str | None, code: int = 429, refusals: int = 99) -> list[str | None]:
        """What each address on the site gives when it refuses the first `refusals` requests; self.sent has the times."""
        self.sent = []

        def opened(req: Any, **_: Any) -> Any:
            self.sent.append(self.clock.now - 1000)
            if len(self.sent) > refusals:
                return answer("page")
            asked = {} if wait is None else {"Retry-After": wait}
            raise urllib.error.HTTPError(req.full_url, code, "x", asked, io.BytesIO())  # type: ignore[arg-type]

        with (
            mock.patch.object(web.OPENER, "open", side_effect=opened),
            mock.patch("time.sleep", self.clock.sleep),
            mock.patch("time.monotonic", lambda: self.clock.now),
        ):
            return [web.get(f"https://busy.example/{n}") for n in range(addresses)]

    def test_one_refusal_is_waited_out_and_the_site_is_read_on(self) -> None:
        self.assertEqual(self.ask(3, "2", refusals=1), ["page"] * 3)
        self.assertEqual(self.sent, [0, 2, 2.25, 2.5])

    def test_after_a_second_refusal_nothing_more_is_asked(self) -> None:
        self.assertEqual(self.ask(4, "2"), [None] * 4)
        self.assertEqual(self.sent, [0, 2])
        self.assertEqual(self.clock.now, 1002)  # nor is anything waited for

    def test_two_refusals_of_requests_sent_together_are_one_and_the_longer_wait_holds(self) -> None:
        url = "https://acme.recruitee.com/x"

        def refused(wait: str) -> bool:
            asked = {"Retry-After": wait}
            return pace.note_refusal(url, urllib.error.HTTPError(url, 429, "x", asked, io.BytesIO()))  # type: ignore[arg-type]

        with (
            mock.patch("time.sleep", self.clock.sleep),
            mock.patch("time.monotonic", lambda: self.clock.now),
            ThreadPoolExecutor(1) as other,
        ):
            self.assertTrue(pace.take_turn("acme.recruitee.com", 0.25))
            self.assertTrue(other.submit(pace.take_turn, "acme.recruitee.com", 0.25).result(PATIENCE))
            self.assertTrue(refused("30"))
            self.assertTrue(other.submit(refused, "5").result(PATIENCE))
            self.assertTrue(pace.take_turn("acme.recruitee.com", 0.25))
            self.assertEqual(self.clock.now, 1030.25)
            self.assertFalse(refused("5"))  # after the wait, so it is the second

    def test_a_site_that_refuses_another_thread_during_the_wait_for_a_turn_is_not_asked(self) -> None:
        busy = urllib.error.HTTPError("https://busy.example/x", 429, "x", {}, io.BytesIO())  # type: ignore[arg-type]

        def refused_meanwhile(seconds: float) -> None:
            self.clock.sleep(seconds)
            pace.note_refusal("https://busy.example/x", busy)

        with (
            mock.patch("time.sleep", refused_meanwhile),
            mock.patch("time.monotonic", lambda: self.clock.now),
        ):
            self.assertTrue(pace.take_turn("busy.example", 0.25))
            self.assertFalse(pace.take_turn("busy.example", 0.25))

    def test_a_second_refusal_later_in_the_run_counts_too(self) -> None:
        self.ask(1, "2", refusals=1)
        self.assertEqual(self.ask(3, "2"), [None] * 3)
        self.assertEqual(len(self.sent), 1)

    def test_a_wait_over_a_minute_or_no_time_at_all_leaves_the_site_at_once(self) -> None:
        no_date = ("Wed, 99 Dec 2026 00:00:00 GMT", "Wed, 21 Oct 99999999999 07:28:00 GMT")
        for wait in ("61", None, "soon", "²", *no_date):
            with self.subTest(wait):
                forget_sites()
                web._robots["https://busy.example"] = (None, 0.0)
                self.assertEqual(self.ask(4, wait), [None] * 4)
                self.assertEqual(len(self.sent), 1)

    def test_a_date_is_waited_for(self) -> None:
        for zone in ("GMT", "-0000"):  # the second says that the time is UTC, and nothing of the site's own zone
            with self.subTest(zone):
                pace._paused.clear()
                ahead = email.utils.format_datetime(datetime.now(UTC) + timedelta(seconds=30), usegmt=True)
                self.assertEqual(self.ask(2, ahead.replace("GMT", zone), refusals=1), ["page"] * 2)
                self.assertTrue(28 <= self.sent[1] - self.sent[0] <= 30, self.sent)

    def test_a_date_gone_by_and_a_zero_ask_again_at_the_usual_pace(self) -> None:
        for wait in ("0", "Wed, 21 Oct 2015 07:28:00 GMT"):
            with self.subTest(wait):
                pace._paused.clear()
                self.assertEqual(self.ask(1, wait, refusals=1), ["page"])
                self.assertLessEqual(self.sent[1] - self.sent[0], 0.25)

    def test_unavailable_is_waited_out_when_it_names_a_time_and_is_one_failed_request_when_not(self) -> None:
        self.assertEqual(self.ask(1, "5", code=503, refusals=1), ["page"])
        pace._paused.clear()
        self.assertEqual(self.ask(3, None, code=503, refusals=1), [None, "page", "page"])
        self.assertEqual(self.ask(2, None, code=500, refusals=1), [None, "page"])

    def ask_robots(self, answers: list[tuple[int, str | None]], kept: dict[str, Any] | None = None) -> str | None:
        """What a page gives when the site's robots.txt answers these statuses and waits; self.sent has the times.

        `kept` is what robots.json holds before.
        """
        forget_sites()
        saved_files.update_state("robots.json", lambda _: kept or {}, {})
        waiting = iter(answers)
        self.sent = []

        def opened(req: Any, **_: Any) -> Any:
            if not req.full_url.endswith("/robots.txt"):
                return answer("page")
            self.sent.append(self.clock.now - 1000)
            status, wait = next(waiting)
            if status == 200:
                return answer("User-agent: *\nDisallow: /private\n")
            asked = {} if wait is None else {"Retry-After": wait}
            raise urllib.error.HTTPError(req.full_url, status, "x", asked, io.BytesIO())  # type: ignore[arg-type]

        with (
            mock.patch.object(web.OPENER, "open", side_effect=opened),
            mock.patch("time.sleep", self.clock.sleep),
            mock.patch("time.monotonic", lambda: self.clock.now),
            mock.patch("time.time", lambda: self.clock.now),
        ):
            found = web.get("https://limited.example/jobs")
            self.assertIsNone(web.get("https://limited.example/private"))
            return found

    def test_robots_txt_refused_once_is_asked_again_after_the_wait(self) -> None:
        self.assertEqual(self.ask_robots([(429, "5"), (200, None)]), "page")
        self.assertEqual(self.sent, [0, 5])

    def test_robots_txt_refused_twice_or_with_no_time_puts_the_site_out_of_reach_for_the_run(self) -> None:
        refusals: list[list[tuple[int, str | None]]] = [[(429, "5"), (429, "5")], [(429, None)], [(429, "600")]]
        for answers in refusals:
            with self.subTest(answers):
                forget_sites()
                self.clock.now = 1000.0
                self.assertIsNone(self.ask_robots(answers))
                self.assertEqual(len(self.sent), len(answers))
                self.assertNotIn("https://limited.example", saved_files.load_state("robots.json", {}))

    def test_a_robots_txt_refused_after_another_threads_wait_is_a_second_refusal(self) -> None:
        self.ask(1, None, refusals=0)  # this thread's last turn, before the site refuses another one
        with ThreadPoolExecutor(1) as other:
            self.assertEqual(other.submit(self.ask, 1, "2", refusals=1).result(5), ["page"])
        self.sent = []
        busy = urllib.error.HTTPError("http://busy.example/robots.txt", 429, "x", {"Retry-After": "2"}, io.BytesIO())  # type: ignore[arg-type]
        with (
            mock.patch.object(web.OPENER, "open", side_effect=busy) as asked,
            mock.patch("time.sleep", self.clock.sleep),
            mock.patch("time.monotonic", lambda: self.clock.now),
            mock.patch("time.time", lambda: self.clock.now),
        ):
            self.assertIsNone(web.get("http://busy.example/x"))  # http has a robots.txt of its own
        self.assertEqual(asked.call_count, 1)  # a first refusal would be waited out, and asked once more

    def test_a_robots_txt_waits_for_the_rest_that_the_site_asked_for_and_the_wait_forbids_no_page(self) -> None:
        sent: list[tuple[str, float]] = []

        def opened(req: Any, **_: Any) -> Any:
            sent.append((req.full_url, self.clock.now - 1000))
            return answer("" if req.full_url.endswith("/robots.txt") else "page")

        def refused_meanwhile(seconds: float) -> None:
            self.clock.sleep(seconds)
            pace._left["busy.example"] = self.clock.now

        robots, page = "http://busy.example/robots.txt", "http://busy.example/x"
        for sleep, ends, found, asked in (
            (self.clock.sleep, math.inf, ("page", web.Refusal.NONE), [(robots, 30), (page, 30.25)]),
            (refused_meanwhile, math.inf, (None, web.Refusal.BUSY), []),
            (self.clock.sleep, 1020, (None, web.Refusal.NO_RULES), []),  # the second try ends before the rest does
        ):
            forget_sites()
            saved_files.update_state("robots.json", lambda _: {}, {})
            self.clock.now, sent[:] = 1000.0, []
            with (
                self.subTest(asked=asked, ends=ends),
                mock.patch.object(web.OPENER, "open", side_effect=opened),
                mock.patch("time.sleep", sleep),
                mock.patch("time.monotonic", lambda: self.clock.now),
                mock.patch.object(pace, "_closes", ends),
            ):
                pace._paused["busy.example"] = 1030.0  # as https://busy.example asked for 30 seconds
                got = web.fetch(page)
                self.assertEqual((got.body, got.refused), found)
                self.assertEqual(sent, asked)
                self.assertEqual(pace.out_of_time, ends == 1020)  # so that what it could not ask is forgotten

    def test_robots_txt_refused_is_held_to_its_last_copy_for_30_days_and_never_longer(self) -> None:
        for days, read in ((5, "page"), (29, "page"), (31, None)):
            with self.subTest(days=days):
                forget_sites()
                self.clock.now = 100 * 86400.0
                copy = {"text": "User-agent: *\nDisallow: /private\n", "status": 200}
                kept = {"https://limited.example": copy | {"fetched": self.clock.now - days * 86400}}
                for refusal in ((503, None), (500, None), (429, "0")):
                    self.assertEqual(self.ask_robots([refusal, refusal], kept), read)

    def test_a_site_that_refuses_its_robots_txt_is_asked_nothing_more_until_the_second_try(self) -> None:
        kept = {"https://limited.example": {"text": "", "status": 200, "fetched": self.clock.now - 5 * 86400}}
        self.clock.now = 1000.0
        self.assertIsNone(self.ask_robots([(429, None)], kept))
        self.assertEqual(web.fetch("https://limited.example/jobs").refused, web.Refusal.BUSY)

    def second_try(self) -> tuple[float, list[str | None]]:
        """How long a run waits before its second try, and what two addresses on the busy site give then."""
        with mock.patch("time.monotonic", lambda: self.clock.now):
            self.assertEqual(pace.rest_left(["other.example"]), 0)  # it never refused
            rest = pace.rest_left(["busy.example"])
            self.clock.now += rest
            with web.second_try(1200):
                web._robots["https://busy.example"] = (None, 0.0)
                return rest, self.ask(2, None, refusals=0)

    def test_a_site_left_alone_is_asked_once_more_after_its_rest_and_four_times_slower(self) -> None:
        for wait, rest in ((None, 301), ("120", 301), ("600", 601)):
            with self.subTest(wait):
                forget_sites()
                web._robots["https://busy.example"] = (None, 0.0)
                self.ask(1, wait)
                self.assertEqual(self.second_try(), (rest, ["page", "page"]))
                self.assertEqual(round(self.sent[1] - self.sent[0], 2), 1.0)

    def test_a_site_that_asks_for_over_a_quarter_of_an_hour_is_not_asked_again_in_the_run(self) -> None:
        self.ask(1, "3600")
        self.assertEqual(self.second_try(), (0, [None, None]))
        self.assertEqual(self.sent, [])

    def test_every_reason_says_whether_it_passes(self) -> None:
        for code, wait, why, passes in (
            (404, None, web.Refusal.GONE, False),
            (410, None, web.Refusal.GONE, False),
            (429, None, web.Refusal.BUSY, True),
            (503, "600", web.Refusal.BUSY, True),
            (503, None, web.Refusal.NO_ANSWER, True),
            (500, None, web.Refusal.NO_ANSWER, True),
            (403, None, web.Refusal.REFUSED, True),
            (401, None, web.Refusal.REFUSED, True),
        ):
            with self.subTest(code=code, wait=wait):
                forget_sites()
                web._robots["https://busy.example"] = (None, 0.0)
                self.ask(1, wait, code=code)
                self.assertEqual(web.why_no_answer(), why)
                self.assertEqual(why in web.FOR_NOW, passes)

    def test_another_site_is_not_held_up(self) -> None:
        self.ask(1, "600")
        with mock.patch.object(web.OPENER, "open", return_value=answer("page")):
            self.assertEqual(web.get("https://other.example/x"), "page")

    def test_a_site_a_redirect_leads_to_is_the_one_left_alone(self) -> None:
        elsewhere = urllib.error.HTTPError("https://other.example/x", 429, "x", {}, io.BytesIO())  # type: ignore[arg-type]
        with mock.patch.object(web.OPENER, "open", side_effect=elsewhere):
            pace.refused_by()
            self.assertIsNone(web.get("https://busy.example/x"))
        self.assertEqual(list(pace._left), ["other.example"])
        self.assertEqual(pace.refused_by(), {"other.example"})  # the one to wait for, though it was never asked for
        self.assertEqual(pace.refused_by(), set())

    def test_a_redirect_to_a_site_left_alone_names_that_site_as_the_one_to_wait_for(self) -> None:
        web._robots["http://hops.example"] = web._robots["http://other.example"] = (None, 0.0)
        names = {"hops.example": [PUBLIC], "other.example": [PUBLIC]}
        pages = {
            "other.example/x": page("", 429),
            "hops.example/x": page("", 302, Location="http://other.example/x"),
        }
        with FakeNet(names, pages) as net, mock.patch("time.monotonic", lambda: self.clock.now):
            self.assertIsNone(web.get("http://other.example/x"))
            pace.refused_by()
            self.assertEqual(web.fetch("http://hops.example/x").refused, web.Refusal.BUSY)
            self.assertEqual(net.looked_up, ["other.example", "hops.example"])  # it was not asked again
            self.assertEqual(pace.rest_left(pace.refused_by()), pace.ASK_AGAIN_AFTER + 1)

    def test_a_redirect_to_a_site_that_told_another_program_to_wait_is_refused(self) -> None:
        names = {"hops.example": [PUBLIC], "other.example": [PUBLIC]}
        there = page("", 302, Location="http://other.example/x")
        for pages, why, asked in (  # a robots.txt that leads there is asked for once, whatever is read of the site
            ({"hops.example/robots.txt": there, "hops.example/x": page()}, web.Refusal.NO_RULES, 1),
            ({"hops.example/robots.txt": page(), "hops.example/x": there}, web.Refusal.BUSY, 2),
        ):
            forget_sites()
            pace._keep_rests(["other.example"], self.clock.of_day() + 3600)
            with (
                self.subTest(why),
                FakeNet(names, pages) as net,
                mock.patch("time.monotonic", lambda: self.clock.now),
                mock.patch("time.sleep", self.clock.sleep),
            ):
                pace.refused_by()
                self.assertEqual(web.fetch("http://hops.example/x").refused, why)
                self.assertEqual(net.looked_up, ["hops.example"] * asked)
                self.assertEqual(pace.refused_by(), {"other.example"})
                self.assertEqual(web.fetch("http://hops.example/x").refused, why)
                self.assertEqual(pace.refused_by(), {"other.example"})  # each time, and not only the first

    def test_each_thread_is_told_of_every_site_that_refused_it_and_of_no_other(self) -> None:
        self.addCleanup(pace.refused_by)

        def refused(host: str) -> None:
            busy = urllib.error.HTTPError(f"https://{host}/x", 429, "x", {}, io.BytesIO())  # type: ignore[arg-type]
            with mock.patch.object(web.OPENER, "open", side_effect=busy):
                self.assertIsNone(web.get(f"https://{host}/x"))

        pace.refused_by()
        refused("busy.example")
        with ThreadPoolExecutor(1) as other:
            self.assertEqual(other.submit(pace.refused_by).result(PATIENCE), set())
        refused("other.example")
        self.assertEqual(pace.refused_by(), {"busy.example", "other.example"})

    def test_a_refusal_counts_as_the_first_again_an_hour_later_and_after_a_rest(self) -> None:
        self.assertEqual(self.ask(1, "2", refusals=1), ["page"])
        self.clock.now += 59 * 60
        with mock.patch("time.monotonic", lambda: self.clock.now):
            web.forget_closed_sites()
        self.assertEqual(self.ask(1, "2", refusals=1), [None])  # within the hour it is the second, so it is left alone
        with mock.patch("time.monotonic", lambda: self.clock.now):
            self.clock.now += pace.rest_left(["busy.example"])
            with web.second_try(1200):
                web._robots["https://busy.example"] = (None, 0.0)
                self.assertEqual(self.ask(1, "2", refusals=1), ["page"])
            self.clock.now += 61 * 60
            web.forget_closed_sites()
        self.assertEqual(self.ask(1, "2", refusals=1), ["page"])

    def test_the_watcher_asks_a_site_again_once_the_time_it_asked_for_is_over_and_not_before(self) -> None:
        for wait, minutes in (("600", 10), (None, 5), ("7200", 120), ("864000", 24 * 60)):  # never more than a day
            forget_sites()
            web._robots["https://busy.example"] = (None, 0.0)
            self.ask(1, wait)
            for passed, asked in ((minutes - 1, 0), (1, 1)):
                self.clock.now += passed * 60
                with self.subTest(wait, passed=passed):
                    with mock.patch("time.monotonic", lambda: self.clock.now):
                        pace._refused_in_a_row["busy.example"] = 2
                        web.forget_closed_sites()
                        self.assertEqual(
                            pace._refused_in_a_row, {}
                        )  # those of an earlier card are no row with new ones
                    self.assertEqual(self.ask(1, "2", refusals=0), ["page"] if asked else [None])
                    self.assertEqual(len(self.sent), asked)

    def test_your_own_address_is_asked_once_more_and_never_left(self) -> None:
        busy = urllib.error.HTTPError("https://busy.example/x", 429, "x", {"Retry-After": "2"}, io.BytesIO())  # type: ignore[arg-type]
        with (
            mock.patch("urllib.request.urlopen", side_effect=[busy, answer("sent"), busy, busy]),
            mock.patch("time.sleep") as slept,
        ):
            self.assertEqual(web.get("https://busy.example/x", polite=False), "sent")
            self.assertIsNone(web.get("https://busy.example/x", polite=False))
        self.assertEqual(slept.call_args_list, [mock.call(2), mock.call(2)])
        self.assertEqual(pace._left, {})

    def test_your_own_address_that_names_a_date_gone_by_is_asked_again_at_once(self) -> None:
        asked = {"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"}
        busy = urllib.error.HTTPError("https://busy.example/x", 429, "x", asked, io.BytesIO())  # type: ignore[arg-type]
        with mock.patch("urllib.request.urlopen", side_effect=[busy, answer("sent")]):
            self.assertEqual(web.get("https://busy.example/x", polite=False), "sent")

    def test_every_thread_waits_for_the_first_ones_refusal(self) -> None:
        sent: list[float] = []
        started = time.monotonic()

        def opened(req: Any, **_: Any) -> Any:
            sent.append(time.monotonic() - started)
            if len(sent) == 1:
                raise urllib.error.HTTPError(req.full_url, 429, "x", {"Retry-After": "1"}, io.BytesIO())  # type: ignore[arg-type]
            return answer("page")

        with (
            mock.patch.object(web.OPENER, "open", side_effect=opened),
            mock.patch.dict(pace.HOSTS, {"default_gap": 0.1}),
            ThreadPoolExecutor(4) as pool,
        ):
            found = list(pool.map(web.get, [f"https://busy.example/{n}" for n in range(4)]))
        self.assertEqual(found, ["page"] * 4)
        self.assertEqual(len(sent), 5)
        self.assertGreaterEqual(min(sent[1:]), 1)


class RestsOfEveryProgram(unittest.TestCase):
    """A site that is left alone is left alone by a run, the watcher and an add, and after a restart (decision 0077)."""

    def setUp(self) -> None:
        self.state = own_state_folder(self)
        forget_sites()
        self.addCleanup(forget_sites)
        self.clock = Clock()
        self.enterContext(mock.patch("time.time", self.clock.of_day))
        self.enterContext(mock.patch("time.monotonic", lambda: self.clock.now))
        self.enterContext(mock.patch("time.sleep", self.clock.sleep))
        self.enterContext(mock.patch.object(pace._log, "disabled", True))
        self.enterContext(mock.patch.object(web.OPENER, "open", side_effect=self.opened))
        self.sent: list[str] = []
        self.wait: str | None = "3600"
        self.refuses = "busy.example"

    def opened(self, req: Any, **_: Any) -> Any:
        self.sent.append(req.host)
        if req.host.endswith(self.refuses):
            asked = {} if self.wait is None else {"Retry-After": self.wait}
            raise urllib.error.HTTPError(req.full_url, 429, "x", asked, io.BytesIO())  # type: ignore[arg-type]
        return answer("" if req.full_url.endswith("/robots.txt") else "page", url=req.full_url)

    def another_program(self, minutes: float = 0) -> None:
        """What this one knows of the sites is forgotten, as in another program or after a restart. Their file stays."""
        kept = saved_files.load_state(pace.RESTS, {})
        forget_sites()
        if kept:
            saved_files.update_state(pace.RESTS, lambda _: kept, {})
        self.refuses, self.sent = "nobody", []
        self.clock.now += minutes * 60

    def test_a_site_that_one_program_was_asked_to_leave_is_asked_by_no_other_until_its_time_is_over(self) -> None:
        for wait, minutes in (("3600", 60), (None, 5), ("864000", 24 * 60)):
            forget_sites()
            self.refuses, self.wait = "busy.example", wait
            self.assertEqual(web.fetch("https://busy.example/1").refused, web.Refusal.BUSY)
            with self.subTest(wait):
                self.another_program(minutes - 1)
                self.assertEqual(web.fetch("https://busy.example/1").refused, web.Refusal.BUSY)
                self.assertEqual(web.fetch("http://busy.example/1").refused, web.Refusal.BUSY)
                self.assertEqual(pace.refused_by(), {"busy.example"})
                self.assertEqual(self.sent, [])
                self.assertEqual(web.get("https://other.example/1"), "page")
                self.clock.now += 60
                self.assertEqual(
                    web.get("https://busy.example/1"), "page"
                )  # though this program was turned away before

    def test_a_program_that_is_going_already_is_told_too(self) -> None:
        self.refuses = "nobody"
        self.assertEqual(web.get("https://busy.example/1"), "page")
        pace._keep_rests(["busy.example"], self.clock.of_day() + 600)  # as another program does
        self.assertIsNone(web.get("https://busy.example/2"))
        saved_files.saved(pace.RESTS).unlink()  # by hand, say
        self.assertEqual(web.get("https://busy.example/2"), "page")

    def test_a_check_of_an_address_and_a_search_for_companies_leave_it_alone_too(self) -> None:
        self.enterContext(mock.patch.object(connections.NO_REDIRECT_OPENER, "open", side_effect=self.opened))
        self.refuses = "nobody"
        self.assertEqual(direct.status("https://join.com/companies/acme"), 200)
        self.sent = []
        pace._keep_rests(["join.com", "api.lever.co"], self.clock.of_day() + 600)
        self.assertIsNone(direct.status("https://join.com/companies/bolt"))
        search = discover.Sweep(CFG, {}, math.inf)
        with self.assertLogs("rolecrawl.discover", "WARNING"):
            search.lane([{"ats": "lever", "slug": "acme"}, {"ats": "lever", "slug": "bolt"}])
        self.assertEqual((self.sent, search.status), ([], {}))  # so the next search begins with them

    def test_a_company_may_be_missing_only_when_every_site_did_answer_for_it(self) -> None:
        self.enterContext(mock.patch.object(connections.NO_REDIRECT_OPENER, "open", side_effect=self.opened))
        self.enterContext(mock.patch.dict(direct.UNREAD, {"Join": direct.UNREAD["Join"]}, clear=True))
        look_up = direct.all_asked(direct.unread_platform)
        self.refuses = "join.com"  # its robots.txt already, which closes the site for every company after the first
        self.assertEqual([look_up("Acme"), look_up("Bolt")], [(None, False)] * 2)
        forget_sites()
        web._robots["https://join.com"] = (None, 0.0)
        in_a_moment = urllib.error.HTTPError("https://join.com/1", 429, "x", {"Retry-After": "2"}, io.BytesIO())  # type: ignore[arg-type]
        with mock.patch.object(connections.NO_REDIRECT_OPENER, "open", side_effect=[in_a_moment, answer("page")]):
            self.assertEqual(direct.all_asked(direct.status)("https://join.com/1"), (200, True))

    def test_a_run_tells_a_job_board_that_rests_since_before_from_one_that_answered_wait(self) -> None:
        self.enterContext(
            mock.patch.object(
                collect, "load_companies", return_value=[{"ats": "ashby", "slug": "acme", "name": "Acme"}]
            )
        )
        self.refuses = "api.ashbyhq.com"
        for asked in ({}, {"asked": False}):
            _, health = collect.collect(feeds=False)
            until = health["ashby:acme"]["until"]
            self.assertEqual(
                health["ashby:acme"],
                {"count": 0, "ok": False, "why": "asked for fewer requests", "until": until} | asked,
            )
            self.another_program()

    def test_a_longer_time_that_a_later_answer_asks_for_counts_and_a_shorter_one_does_not(self) -> None:
        with mock.patch.object(pace._log, "disabled", False), self.assertLogs(pace._log, "WARNING") as said:
            for wait, rest in (("600", 600), ("7200", 7200), ("900", 7200), ("30", 7200), (None, 7200)):
                asked = {} if wait is None else {"Retry-After": wait}
                e = urllib.error.HTTPError("https://busy.example/1", 429, "x", asked, io.BytesIO())  # type: ignore[arg-type]
                with self.subTest(wait):
                    self.assertFalse(pace.note_refusal("https://busy.example/1", e))
                    self.assertEqual(pace._not_before["busy.example"], self.clock.of_day() + rest)
                    kept = saved_files.load_state(pace.RESTS, {})
                    self.assertEqual(kept, {"busy.example": self.clock.of_day() + rest})
        self.assertEqual(len(said.output), 1)

    def test_an_old_copy_of_a_robots_txt_that_could_not_be_asked_for_is_not_remembered(self) -> None:
        old = {"text": "User-agent: *\nDisallow: /private\n", "status": 200, "fetched": self.clock.of_day() - 2 * 86400}
        saved_files.update_state("robots.json", lambda _: {"https://busy.example": old}, {})
        self.refuses = "nobody"
        pace._keep_rests(["busy.example"], self.clock.of_day() + 600)
        self.assertEqual(web.fetch("https://busy.example/private").refused, web.Refusal.ROBOTS)  # its rules still hold
        self.assertEqual(web.fetch("https://busy.example/1").refused, web.Refusal.BUSY)
        self.assertEqual(self.sent, [])
        self.clock.now += 600
        self.assertEqual(web.get("https://busy.example/1"), "page")
        self.assertEqual(self.sent, ["busy.example"] * 2)  # its robots.txt first
        for on_disk in (True, False):  # and one in the memory of a program that runs for days
            self.clock.now, self.sent = self.clock.now + 2 * 86400, []
            pace._keep_rests(["busy.example"], self.clock.of_day() + 600)
            if not on_disk:
                saved_files.saved("robots.json").unlink()
            with self.subTest(on_disk=on_disk):
                self.assertEqual(web.fetch("https://busy.example/1").refused, web.Refusal.BUSY)
                self.clock.now += 600
                self.assertEqual(web.get("https://busy.example/1"), "page")
                self.assertEqual(self.sent, ["busy.example"] * 2)

    def test_a_run_waits_for_a_rest_of_minutes_that_another_program_was_asked_for_and_reads_the_board_then(
        self,
    ) -> None:
        for wait, rest in ((None, 301), ("900", 901), ("901", 0)):
            forget_sites()
            self.refuses, self.wait = "busy.example", wait
            web.get("https://busy.example/1")
            with self.subTest(wait):
                self.another_program()
                self.assertIsNone(web.get("https://busy.example/1"))
                self.assertEqual(pace.rest_left(["busy.example"]), rest)
                self.clock.now += rest
                with web.second_try(1200):
                    self.assertEqual(web.get("https://busy.example/1"), "page" if rest else None)

    def test_the_rest_of_one_company_closes_no_other_and_that_of_a_place_closes_no_other_place(self) -> None:
        def company(name: str) -> str:
            return f"https://{name}.wd5.myworkdayjobs.com/x"

        self.refuses = "wd5.myworkdayjobs.com"
        for names, bolt in ((("acme",), "page"), (("acme", "core", "dyno"), None)):
            forget_sites()
            self.refuses = "wd5.myworkdayjobs.com"
            for name in names:
                self.assertIsNone(web.get(company(name)))
            with self.subTest(names):
                self.another_program()
                self.assertIsNone(web.get(company("acme")))
                self.assertEqual(web.get(company("bolt")), bolt)
                self.assertEqual(web.get("https://echo.wd12.myworkdayjobs.com/x"), "page")

    def test_the_file_is_written_only_when_a_site_is_left_alone_and_no_request_takes_its_lock(self) -> None:
        busy = mock.patch.object(saved_files, "locked", side_effect=saved_files.StateBusyError("busy"))
        web._robots["https://busy.example"] = web._robots["https://fine.example"] = (None, 0.0)
        with mock.patch.object(saved_files, "update_state", wraps=saved_files.update_state) as wrote:
            self.assertEqual(web.get("https://fine.example/1"), "page")
            busy_once = urllib.error.HTTPError("https://busy.example/1", 429, "x", {"Retry-After": "30"}, io.BytesIO())  # type: ignore[arg-type]
            self.assertTrue(
                pace.note_refusal("https://busy.example/1", busy_once)
            )  # it is asked once more in 30 seconds
            wrote.assert_not_called()
            self.assertIsNone(web.get("https://busy.example/1"))
            wrote.assert_called_once()
        with busy:
            self.assertEqual(web.get("https://fine.example/1"), "page")
            self.assertIsNone(web.get("https://busy.example/1"))
            pace._keep_rests(
                ["fine.example"], self.clock.of_day() + 600
            )  # and one that cannot be written costs nothing but itself

    def test_a_rest_ends_at_its_time_of_day_also_when_the_computer_slept_meanwhile(self) -> None:
        self.assertIsNone(web.get("https://busy.example/1"))
        self.refuses, self.sent = "nobody", []
        for slept, found in ((3599, None), (3600, "page")):  # time.monotonic stands still on a computer that sleeps
            with mock.patch("time.time", lambda s=slept: self.clock.of_day() + s):
                web.forget_closed_sites()
                self.assertEqual(web.get("https://busy.example/1"), found)

    def test_a_wrong_clock_or_a_wrong_file_closes_no_site_for_longer_than_a_day(self) -> None:
        today = self.clock.of_day()
        for held in (
            "",
            "[",
            "null",
            '["busy.example"]',
            '{"busy.example": "2026-12-27"}',
            '{"busy.example": NaN}',
            f'{{"busy.example": 1{"0" * 400}}}',
            f'{{"busy.example": {today + 86401}}}',  # as when the clock was a year ahead
            f'{{"busy.example": {today - 1}}}',
        ):
            with self.subTest(held):
                forget_sites()
                self.refuses = "nobody"
                (self.state / pace.RESTS).write_text(held, encoding="utf-8")
                self.assertEqual(web.get("https://busy.example/1"), "page")

    def test_a_file_that_cannot_be_read_for_a_moment_changes_nothing_and_is_read_again(self) -> None:
        self.refuses = "nobody"
        pace._keep_rests(["busy.example"], self.clock.of_day() + 600)
        self.assertIsNone(web.get("https://busy.example/1"))
        pace._keep_rests(["other.example"], self.clock.of_day() + 600)
        with mock.patch.object(saved_files, "load_state", side_effect=PermissionError(13, "in use")):
            self.assertIsNone(web.get("https://busy.example/1"))
        self.assertIsNone(web.get("https://other.example/1"))

    def test_the_rests_that_are_over_leave_the_file_and_the_longest_of_two_holds(self) -> None:
        today = self.clock.of_day()
        for hosts, seconds in ((["a.example"], 300), (["b.example"], 7200), (["b.example", "c.example"], 600)):
            pace._keep_rests(hosts, today + seconds)
        self.clock.now += 301
        pace._keep_rests(["d.example"], today + 601)
        kept = saved_files.load_state(pace.RESTS, {})
        self.assertEqual(kept, {"b.example": today + 7200, "c.example": today + 600, "d.example": today + 601})
        self.assertEqual(pace.rests_until(["a.example", "b.example", "c.example"]), today + 7200)
        self.assertEqual(pace.rests_until(["a.example"]), 0)
