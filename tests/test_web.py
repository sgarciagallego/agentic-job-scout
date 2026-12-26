"""Tests for how the pipeline reads other websites: who it says it is, robots.txt, pacing, rate limits,
the public addresses it may connect to and how much it reads."""

from __future__ import annotations

import collections
import contextlib
import email.utils
import http.client
import io
import ipaddress
import json
import socket
import ssl
import threading
import time
import unittest
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest import mock

from rolecrawl import common, connections, files, robots, saved_files

from .support import PATIENCE, forget_sites, own_state_folder


def answer(body: str = "ok", status: int = 200, url: str = "https://page.example/") -> Any:
    resp = mock.MagicMock()
    resp.geturl.return_value = url
    resp.__enter__.return_value = resp
    resp.read1.side_effect = io.BytesIO(body.encode()).read1
    resp.read.side_effect = AssertionError("a body is read with read1, so that a slow one is noticed")
    resp.status = status
    return resp


class Robots(unittest.TestCase):
    def setUp(self) -> None:
        forget_sites()
        self.addCleanup(forget_sites)

    def robots(self, text: str = "", status: int = 200) -> Any:
        def opener(req: Any, **_: Any) -> Any:
            if req.full_url.endswith("/robots.txt"):
                if status >= 400:
                    raise urllib.error.HTTPError(req.full_url, status, "x", {}, io.BytesIO())  # type: ignore[arg-type]
                return answer(text)
            self.fetched.append(req)
            return answer("page")

        self.fetched: list[Any] = []
        self.opener = opener
        return mock.patch.object(common.OPENER, "open", side_effect=opener)

    def test_every_request_says_it_is_rolecrawl_with_a_link_to_the_project(self) -> None:
        with self.robots():
            common.get("https://example.org/jobs")
        agent = self.fetched[0].get_header("User-agent")
        self.assertRegex(agent, r"^rolecrawl/\S+ \(\+https://github\.com/sgarciagallego/rolecrawl\)$")

    def test_a_path_robots_txt_disallows_is_never_read(self) -> None:
        with self.robots("User-agent: *\nDisallow: /private\n"):
            self.assertIsNone(common.get("https://example.org/private/jobs"))
            self.assertEqual(common.get("https://example.org/jobs"), "page")
        self.assertEqual(len(self.fetched), 1)

    def test_no_robots_txt_means_everything_is_allowed_and_an_unreachable_one_means_nothing_is(self) -> None:
        with self.robots(status=404):
            self.assertEqual(common.get("https://a.example/jobs"), "page")
        common._robots.clear()
        with self.robots(status=503):
            self.assertIsNone(common.get("https://b.example/jobs"))  # RFC 9309 2.3.1.4

    def test_a_published_api_is_read_under_its_own_terms(self) -> None:
        with self.robots("User-agent: *\nDisallow: /api/\n"):
            self.assertEqual(common.get("https://remotive.com/api/remote-jobs?category=x"), "page")
            self.assertIsNone(common.get("https://remotive.com/api/other"))

    def test_the_himalayas_api_is_read_and_its_pages_follow_robots_txt(self) -> None:
        with self.robots("User-Agent: *\nAllow: /\nDisallow: /jobs*&page=\n"):
            self.assertEqual(common.get("https://himalayas.app/jobs/api/search?q=dev&country=GB&page=1"), "page")
            self.assertIsNone(common.get("https://himalayas.app/jobs?q=dev&page=1"))

    def test_robots_txt_is_read_to_500_kib_and_a_rule_cut_in_half_is_dropped(self) -> None:
        start = "User-agent: *\n" + "#" * 511_900 + "\nDisallow: /last\n"
        cut = "Disallow: /".rjust(512_000 - len(start), "#")  # the limit falls just after the slash
        cut = "\n" + cut[1:].replace("#Disallow", "\nDisallow")
        with self.robots(start + cut + "only/this\n"):
            self.assertIsNone(common.get("https://long.example/last"))
            self.assertEqual(common.get("https://long.example/jobs"), "page")

    def test_a_last_rule_that_ends_at_500_kib_is_kept_with_no_line_end(self) -> None:
        for size in (512_000, 511_999):
            text = "User-agent: *\n#".ljust(size - 16, "#") + "\nDisallow: /last"
            self.assertEqual(len(text), size)
            with self.subTest(size), self.robots(text):
                self.assertIsNone(common.get(f"https://exact{size}.example/last"))

    def test_an_api_the_shipped_file_names_is_read_with_an_older_copy_of_your_own(self) -> None:
        mine = [{"host": "own.example", "path": "/api", "terms": "https://own.example/terms"}]
        with (
            mock.patch.dict(common._HOSTS, {"documented_apis": mine}),
            self.robots("User-agent: *\nDisallow: /\n"),
        ):
            self.assertEqual(common.get("https://himalayas.app/jobs/api/search?q=dev&page=1"), "page")
            self.assertEqual(common.get("https://own.example/api/1"), "page")

    def test_a_link_too_long_to_check_is_refused_for_that_and_not_for_robots_txt(self) -> None:
        tracking = "?utm=" + "x" * 2_000
        with self.robots("User-agent: *\nDisallow: /private\n"):
            self.assertEqual(common.fetch(f"https://rules.example/jobs{tracking}").refused, common.Refusal.TOO_LONG)
            self.assertEqual(common.fetch("https://rules.example/jobs").body, "page")
            self.assertEqual(common.fetch("https://rules.example/private").refused, common.Refusal.ROBOTS)
        with self.robots(status=404):
            self.assertEqual(common.fetch(f"https://norules.example/jobs{tracking}").body, "page")
        with self.robots(status=503):
            self.assertEqual(common.fetch(f"https://down.example/jobs{tracking}").refused, common.Refusal.NO_RULES)

    def test_a_server_error_on_robots_txt_is_not_kept_for_the_next_run(self) -> None:
        with self.robots(status=503):
            self.assertIsNone(common.get("https://down.example/jobs"))
        self.assertNotIn("https://down.example", saved_files.load_state("robots.json", {}))
        saved = {"https://down.example": {"text": "", "status": 503, "fetched": time.time()}}  # as an older version did
        saved_files.update_state("robots.json", lambda now: now | saved, {})
        common._robots.clear()  # the next run
        with self.robots():
            self.assertEqual(common.get("https://down.example/jobs"), "page")

    def test_a_process_that_runs_for_weeks_reads_robots_txt_again_after_a_day(self) -> None:
        now = time.time()
        with self.robots("User-agent: *\nAllow: /\n"):
            self.assertTrue(common.allowed("https://weeks.example/jobs"))
        with self.robots("User-agent: *\nDisallow: /\n"), mock.patch("time.time") as clock:
            clock.return_value = now + 23 * 3600
            self.assertTrue(common.allowed("https://weeks.example/jobs"))
            clock.return_value = now + 25 * 3600
            self.assertFalse(common.allowed("https://weeks.example/jobs"))

    def test_a_robots_txt_read_from_the_file_ages_from_when_it_was_fetched(self) -> None:
        now = time.time()
        saved = {"https://file.example": {"text": "", "status": 404, "fetched": now - 20 * 3600}}
        saved_files.update_state("robots.json", lambda kept: kept | saved, {})
        with self.robots("User-agent: *\nDisallow: /\n"), mock.patch("time.time") as clock:
            clock.return_value = now
            self.assertTrue(common.allowed("https://file.example/jobs"))
            clock.return_value = now + 5 * 3600
            self.assertFalse(common.allowed("https://file.example/jobs"))

    def test_a_site_out_of_reach_is_left_for_the_run_and_asked_again_at_the_watchers_next_add(self) -> None:
        with self.robots(status=503):
            self.assertFalse(common.allowed("https://back.example/jobs"))
        with self.robots():
            self.assertFalse(common.allowed("https://back.example/jobs"))
            common.forget_closed_sites()
            self.assertTrue(common.allowed("https://back.example/jobs"))

    def test_your_own_addresses_skip_robots_and_pacing(self) -> None:
        guarded_patch = self.robots("User-agent: *\nDisallow: /\n")
        with guarded_patch as guarded, mock.patch("urllib.request.urlopen", side_effect=self.opener) as system:
            self.assertEqual(common.get("https://hooks.example/notify", polite=False), "page")
        system.assert_called_once()
        guarded.assert_not_called()

    def test_requests_to_one_site_are_spaced_by_its_crawl_delay(self) -> None:
        with self.robots("User-agent: *\nCrawl-delay: 1\n"), mock.patch("time.sleep") as slept:
            common.get("https://slow.example/a")
            common.get("https://slow.example/b")
        self.assertGreaterEqual(slept.call_args.args[0], 0.9)


class Clock:
    """time.monotonic and time.sleep on a clock of their own, so a test waits for nothing."""

    def __init__(self) -> None:
        self.now = 1000.0

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class OneSite(unittest.TestCase):
    """A job site that gives each company an address of its own is one site, however many addresses it is asked at."""

    def setUp(self) -> None:
        own_state_folder(self)
        forget_sites()
        self.addCleanup(forget_sites)
        self.clock = Clock()
        self.sent: list[tuple[str, float]] = []

    def ask(self, *hosts: str, refuse: str = "") -> list[str | None]:
        """What a page on each address gives. `refuse` answers "too many requests" to everything, with no time."""

        def opened(req: Any, **_: Any) -> Any:
            self.sent.append((req.host, self.clock.now - 1000))
            if refuse and (req.host == refuse or req.host.endswith(f".{refuse}")):
                raise urllib.error.HTTPError(req.full_url, 429, "x", {}, io.BytesIO())  # type: ignore[arg-type]
            return answer("" if req.full_url.endswith("/robots.txt") else "page", url=req.full_url)

        with (
            mock.patch.object(common.OPENER, "open", side_effect=opened),
            mock.patch("time.sleep", self.clock.sleep),
            mock.patch("time.monotonic", lambda: self.clock.now),
        ):
            return [common.get(f"https://{host}/jobs") for host in hosts]

    def test_every_address_of_one_site_shares_its_pace_and_robots_txt_counts(self) -> None:
        self.ask("acme.wd1.myworkdayjobs.com", "bolt.wd5.myworkdayjobs.com")
        self.assertEqual([at for _, at in self.sent], [0, 1, 2, 3])  # two robots.txt and two pages, a second apart

    def test_companies_on_other_sites_share_nothing(self) -> None:
        self.ask("acme.example", "bolt.example")
        self.assertEqual({at for _, at in self.sent}, {0})
        self.assertEqual(common.site_of("notrecruitee.com"), "notrecruitee.com")
        self.assertEqual(common.site_of("acme.recruitee.com"), "recruitee.com")

    def test_one_address_that_refuses_costs_no_other(self) -> None:
        acme, bolt = "acme.recruitee.com", "bolt.recruitee.com"
        for read in (False, True):  # whether it refuses its robots.txt, or that was read and it refuses a page
            forget_sites()
            self.sent.clear()
            if read:
                common._robots[f"https://{acme}"] = (None, 0.0)
            with self.subTest(read), self.assertLogs("rolecrawl.common", "WARNING"):
                self.assertEqual(self.ask(acme, bolt, acme, refuse=acme), [None, "page", None])
                self.assertEqual([host for host, _ in self.sent].count(acme), 1)

    def test_many_requests_to_one_company_that_are_refused_at_once_count_as_one(self) -> None:
        busy = urllib.error.HTTPError("https://acme.recruitee.com/x", 429, "x", {}, io.BytesIO())  # type: ignore[arg-type]
        with self.assertLogs("rolecrawl.common", "WARNING") as said:
            for _ in range(5):  # threads that had asked it before the first of them was refused
                self.assertFalse(common.note_refusal("https://acme.recruitee.com/x", busy))
        self.assertEqual(len(said.output), 1)
        self.assertEqual(self.ask("bolt.recruitee.com"), ["page"])

    def test_sites_with_nothing_in_common_but_the_end_of_their_names_are_never_left_alone_together(self) -> None:
        for name in ("acme", "bolt", "core"):
            with self.assertLogs("rolecrawl.common", "WARNING"):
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
            with self.subTest(place), self.assertLogs("rolecrawl.common", "WARNING") as said:
                forget_sites()
                self.sent.clear()
                pages = self.ask(*companies(place), other, refuse=place)
                self.assertEqual(pages, [None] * 5 + ["page"])
                self.assertEqual(sum(host.endswith(place) for host, _ in self.sent), common.REFUSED_IN_A_ROW)
                self.assertIn(f"{place} asked for fewer requests", said.output[-1])

    def test_a_page_from_one_company_shows_that_the_place_does_not_refuse_everyone(self) -> None:
        for host in ("acme", "bolt", "core", "dyno"):
            common._robots[f"https://{host}.recruitee.com"] = (None, 0.0)
        for bad, good in (("acme", "core"), ("bolt", "core"), ("dyno", "core")):
            with self.assertLogs("rolecrawl.common", "WARNING"):
                pages = self.ask(f"{bad}.recruitee.com", f"{good}.recruitee.com", refuse=f"{bad}.recruitee.com")
            self.assertEqual(pages, [None, "page"])

    def test_the_second_try_asks_a_place_that_was_left_alone_and_gives_up_after_three_again(self) -> None:
        hosts = [f"{name}.recruitee.com" for name in ("acme", "bolt", "core", "dyno", "echo")]
        with self.assertLogs("rolecrawl.common", "WARNING"):
            self.ask(*hosts, refuse="recruitee.com")
            with mock.patch("time.monotonic", lambda: self.clock.now):
                rest = common.rest_left(hosts[-1:])  # not asked itself: its place was left
            self.assertEqual(rest, 300)
            self.clock.now += rest
            self.sent.clear()
            with self.second_try():
                self.assertEqual(self.ask(*hosts, refuse="recruitee.com"), [None] * 5)
        self.assertEqual(len(self.sent), 3)

    @contextlib.contextmanager
    def second_try(self) -> Iterator[None]:
        with mock.patch("time.monotonic", lambda: self.clock.now), common.second_try(1200):
            yield

    def test_nothing_is_asked_after_the_second_try_has_ended(self) -> None:
        with self.second_try():
            self.assertEqual(self.ask("acme.recruitee.com"), ["page"])
            self.assertFalse(common.had_no_turn())
            self.clock.now += 1198.5  # the end is still to come, and no turn before it
            self.assertEqual(self.ask("bolt.recruitee.com"), [None])  # its robots.txt, and then no turn is left
            self.sent.clear()
            self.assertEqual(self.ask("core.recruitee.com", "acme.recruitee.com"), [None, None])
            self.assertEqual(self.sent, [])
            self.assertEqual((common.had_no_turn(), common.had_no_turn()), (True, False))
        # What had no turn is not taken for closed by what the run still asks, such as whether a role is open.
        self.assertEqual(self.ask("core.recruitee.com", "acme.recruitee.com", "bolt.recruitee.com"), ["page"] * 3)

    def test_refusals_before_the_second_try_do_not_count_in_it(self) -> None:
        with self.assertLogs("rolecrawl.common", "WARNING"):
            self.ask("acme.recruitee.com", "bolt.recruitee.com", refuse="recruitee.com")
            self.clock.now += 300
            with self.second_try():
                self.assertEqual(self.ask("acme.recruitee.com", refuse="acme.recruitee.com"), [None])
                self.assertEqual(self.ask("core.recruitee.com"), ["page"])

    def test_every_site_goes_slower_in_the_second_try_and_only_the_ones_that_refused_after_it(self) -> None:
        with self.assertLogs("rolecrawl.common", "WARNING"):
            self.ask("busy.example", refuse="busy.example")
        self.clock.now += 300
        for host in ("busy.example", "fine.example"):
            common._robots[f"https://{host}"] = (None, 0.0)

        def gap(host: str) -> float:
            self.sent.clear()
            self.ask(host, host, host)
            return self.sent[2][1] - self.sent[1][1]

        with self.second_try():
            self.assertEqual((gap("busy.example"), gap("fine.example")), (1, 1))
        self.assertEqual((gap("busy.example"), gap("fine.example")), (1, 0.25))

    def test_a_company_that_asked_for_time_takes_no_turn_from_the_others(self) -> None:
        for host in ("acme", "bolt"):
            common._robots[f"https://{host}.recruitee.com"] = (None, 0.0)
        with (
            mock.patch("time.monotonic", lambda: self.clock.now),
            mock.patch("time.sleep", side_effect=self.clock.sleep) as slept,
        ):
            common._paused["acme.recruitee.com"] = self.clock.now + 30
            self.assertTrue(common._take_turn("bolt.recruitee.com", 0.25))
            self.assertEqual(self.clock.now, 1000)
            self.assertTrue(common._take_turn("acme.recruitee.com", 0.25))
            self.assertEqual(self.clock.now, 1030)
        slept.assert_called_once_with(30)  # a wait of its own, and no turn after another until the time is over

    def test_a_company_that_asks_for_more_time_than_the_second_try_has_is_not_waited_for(self) -> None:
        with self.second_try(), mock.patch("time.sleep", self.clock.sleep):
            common._paused["acme.recruitee.com"] = self.clock.now + 1201
            self.assertFalse(common._take_turn("acme.recruitee.com", 0.25))
            self.assertEqual(self.clock.now, 1000)

    def test_a_page_read_after_a_redirect_counts_for_the_place_that_gave_it(self) -> None:
        common._refused_in_a_row["jobs.personio.com"] = 2
        common._robots["https://acme.jobs.personio.de"] = (None, 0.0)
        page = answer("page", url="https://acme.jobs.personio.com/xml")
        with mock.patch.object(common.OPENER, "open", return_value=page), mock.patch("time.sleep"):
            self.assertEqual(common.get("https://acme.jobs.personio.de/xml"), "page")
        self.assertEqual(common._refused_in_a_row, {})

    def test_every_platform_with_an_address_for_each_company_is_one_site(self) -> None:
        from rolecrawl import collect

        asked: list[str] = []

        def opened(req: Any, **_: Any) -> Any:
            asked.append(req.host)
            return answer("")

        for ats, read in collect.READERS.items():
            slugs = ("acme/wd1/Jobs", "bolt/wd5/Jobs") if ats == "workday" else ("acme", "bolt")
            asked.clear()
            forget_sites()
            with (
                self.subTest(ats),
                mock.patch.object(common.OPENER, "open", side_effect=opened),
                mock.patch("time.sleep"),
            ):
                sites = []  # Lever has two, one of them in the EU
                for slug in slugs:
                    with contextlib.suppress(collect.SourceDownError):
                        read(slug)
                    sites.append({common.site_of(host) for host in asked})
                self.assertEqual(sites[0], sites[1])

    def test_a_crawl_delay_is_kept_when_it_is_longer_than_the_usual_gap_and_up_to_ten_seconds(self) -> None:
        for asked, kept in (("0.1", 0.25), ("3", 3), ("3600", 10)):
            with self.subTest(asked):
                found = {"text": f"User-agent: *\nCrawl-delay: {asked}\n", "status": 200, "fetched": time.time()}
                common._robots["https://slow.example"] = common._rules("https://slow.example", found)
                self.sent.clear()
                self.ask("slow.example", "slow.example")
                self.assertEqual(self.sent[1][1] - self.sent[0][1], kept)
                self.clock.now += 60

    def test_the_search_for_new_companies_goes_slower_whatever_the_settings_say(self) -> None:
        common.unhurried(common.discover_gap())
        self.ask("busy.example", "busy.example", "busy.example")
        self.assertEqual([at for _, at in self.sent][1:], [0, 1, 2])

    def test_your_own_older_copy_of_the_settings_keeps_the_pace_that_ships(self) -> None:
        older = {"default_gap": 0.25, "max_gap": 10, "gaps": {"api.lever.co": 2.0}, "feeds": {}}
        with mock.patch.object(common, "_HOSTS", older):
            self.assertEqual(common.site_of("acme.recruitee.com"), "recruitee.com")
            self.assertEqual(common.discover_gap(), 1.0)
            self.assertEqual(common.feed_hours(), 6)
            self.assertEqual(common._gap("acme.wd1.myworkdayjobs.com"), 1.0)
            self.assertEqual(common._gap("api.lever.co"), 2.0)

    def test_your_own_copy_can_name_another_site_and_give_one_of_its_addresses_a_gap_of_its_own(self) -> None:
        mine = {"one_site": ["mine.example"], "gaps": {"mine.example": 2.0, "acme.mine.example": 3.0}}
        with mock.patch.dict(common._HOSTS, mine):
            self.assertEqual(common.site_of("acme.mine.example"), "mine.example")
            self.assertEqual(common._gap("bolt.mine.example"), 2.0)
            self.assertEqual(common._gap("acme.mine.example"), 3.0)


class SlowSites(unittest.TestCase):
    def test_a_site_slow_to_give_its_robots_txt_holds_up_no_other_and_is_asked_once(self) -> None:
        own_state_folder(self)
        forget_sites()
        self.addCleanup(forget_sites)
        other_read = threading.Event()
        asked: list[str] = []

        def opened(req: Any, **_: Any) -> Any:
            asked.append(req.full_url)
            if req.full_url == "https://slow.example/robots.txt":
                self.assertTrue(other_read.wait(PATIENCE), "the other site waited for this one")
            return answer("" if req.full_url.endswith("/robots.txt") else "page")

        with mock.patch.object(common.OPENER, "open", side_effect=opened), ThreadPoolExecutor(3) as ex:
            slow = [ex.submit(common.get, f"https://slow.example/{n}") for n in range(2)]
            self.assertEqual(ex.submit(common.get, "https://quick.example/jobs").result(PATIENCE), "page")
            other_read.set()
            self.assertEqual([f.result(PATIENCE) for f in slow], ["page", "page"])
        self.assertEqual(asked.count("https://slow.example/robots.txt"), 1)


class RateLimits(unittest.TestCase):
    """A site that answers "too many requests" gets the time it asks for from every thread, once."""

    def setUp(self) -> None:
        forget_sites()
        self.addCleanup(forget_sites)
        common._robots["https://busy.example"] = common._robots["https://other.example"] = (None, 0.0)
        self.enterContext(mock.patch.object(common._log, "disabled", True))
        self.clock = Clock()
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
            mock.patch.object(common.OPENER, "open", side_effect=opened),
            mock.patch("time.sleep", self.clock.sleep),
            mock.patch("time.monotonic", lambda: self.clock.now),
        ):
            return [common.get(f"https://busy.example/{n}") for n in range(addresses)]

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
            return common.note_refusal(url, urllib.error.HTTPError(url, 429, "x", asked, io.BytesIO()))  # type: ignore[arg-type]

        with (
            mock.patch("time.sleep", self.clock.sleep),
            mock.patch("time.monotonic", lambda: self.clock.now),
            ThreadPoolExecutor(1) as other,
        ):
            self.assertTrue(common._take_turn("acme.recruitee.com", 0.25))
            self.assertTrue(other.submit(common._take_turn, "acme.recruitee.com", 0.25).result(PATIENCE))
            self.assertTrue(refused("30"))
            self.assertTrue(other.submit(refused, "5").result(PATIENCE))
            self.assertTrue(common._take_turn("acme.recruitee.com", 0.25))
            self.assertEqual(self.clock.now, 1030.25)
            self.assertFalse(refused("5"))  # after the wait, so it is the second

    def test_a_site_that_refuses_another_thread_during_the_wait_for_a_turn_is_not_asked(self) -> None:
        busy = urllib.error.HTTPError("https://busy.example/x", 429, "x", {}, io.BytesIO())  # type: ignore[arg-type]

        def refused_meanwhile(seconds: float) -> None:
            self.clock.sleep(seconds)
            common.note_refusal("https://busy.example/x", busy)

        with (
            mock.patch("time.sleep", refused_meanwhile),
            mock.patch("time.monotonic", lambda: self.clock.now),
        ):
            self.assertTrue(common._take_turn("busy.example", 0.25))
            self.assertFalse(common._take_turn("busy.example", 0.25))

    def test_a_second_refusal_later_in_the_run_counts_too(self) -> None:
        self.ask(1, "2", refusals=1)
        self.assertEqual(self.ask(3, "2"), [None] * 3)
        self.assertEqual(len(self.sent), 1)

    def test_a_wait_over_a_minute_or_no_time_at_all_leaves_the_site_at_once(self) -> None:
        no_date = ("Wed, 99 Dec 2026 00:00:00 GMT", "Wed, 21 Oct 99999999999 07:28:00 GMT")
        for wait in ("61", None, "soon", "²", *no_date):
            with self.subTest(wait):
                common._left.clear()
                self.assertEqual(self.ask(4, wait), [None] * 4)
                self.assertEqual(len(self.sent), 1)

    def test_a_date_is_waited_for(self) -> None:
        for zone in ("GMT", "-0000"):  # the second says that the time is UTC, and nothing of the site's own zone
            with self.subTest(zone):
                common._paused.clear()
                ahead = email.utils.format_datetime(datetime.now(UTC) + timedelta(seconds=30), usegmt=True)
                self.assertEqual(self.ask(2, ahead.replace("GMT", zone), refusals=1), ["page"] * 2)
                self.assertTrue(28 <= self.sent[1] - self.sent[0] <= 30, self.sent)

    def test_a_date_gone_by_and_a_zero_ask_again_at_the_usual_pace(self) -> None:
        for wait in ("0", "Wed, 21 Oct 2015 07:28:00 GMT"):
            with self.subTest(wait):
                common._paused.clear()
                self.assertEqual(self.ask(1, wait, refusals=1), ["page"])
                self.assertLessEqual(self.sent[1] - self.sent[0], 0.25)

    def test_unavailable_is_waited_out_when_it_names_a_time_and_is_one_failed_request_when_not(self) -> None:
        self.assertEqual(self.ask(1, "5", code=503, refusals=1), ["page"])
        common._paused.clear()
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
            mock.patch.object(common.OPENER, "open", side_effect=opened),
            mock.patch("time.sleep", self.clock.sleep),
            mock.patch("time.monotonic", lambda: self.clock.now),
            mock.patch("time.time", lambda: self.clock.now),
        ):
            found = common.get("https://limited.example/jobs")
            self.assertIsNone(common.get("https://limited.example/private"))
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
            mock.patch.object(common.OPENER, "open", side_effect=busy) as asked,
            mock.patch("time.sleep", self.clock.sleep),
            mock.patch("time.monotonic", lambda: self.clock.now),
            mock.patch("time.time", lambda: self.clock.now),
        ):
            self.assertIsNone(common.get("http://busy.example/x"))  # http has a robots.txt of its own
        self.assertEqual(asked.call_count, 1)  # a first refusal would be waited out, and asked once more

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
        self.assertEqual(common.fetch("https://limited.example/jobs").refused, common.Refusal.BUSY)

    def second_try(self) -> tuple[float, list[str | None]]:
        """How long a run waits before its second try, and what two addresses on the busy site give then."""
        with mock.patch("time.monotonic", lambda: self.clock.now):
            self.assertEqual(common.rest_left(["other.example"]), 0)  # it never refused
            rest = common.rest_left(["busy.example"])
            self.clock.now += rest
            with common.second_try(1200):
                common._robots["https://busy.example"] = (None, 0.0)
                return rest, self.ask(2, None, refusals=0)

    def test_a_site_left_alone_is_asked_once_more_after_its_rest_and_four_times_slower(self) -> None:
        for wait, rest in ((None, 300), ("120", 300), ("600", 600)):
            with self.subTest(wait):
                forget_sites()
                common._robots["https://busy.example"] = (None, 0.0)
                self.ask(1, wait)
                self.assertEqual(self.second_try(), (rest, ["page", "page"]))
                self.assertEqual(round(self.sent[1] - self.sent[0], 2), 1.0)

    def test_a_site_that_asks_for_over_a_quarter_of_an_hour_is_not_asked_again_in_the_run(self) -> None:
        self.ask(1, "3600")
        self.assertEqual(self.second_try(), (0, [None, None]))
        self.assertEqual(self.sent, [])

    def test_every_reason_says_whether_it_passes(self) -> None:
        for code, wait, why, passes in (
            (404, None, common.Refusal.GONE, False),
            (410, None, common.Refusal.GONE, False),
            (429, None, common.Refusal.BUSY, True),
            (503, "600", common.Refusal.BUSY, True),
            (503, None, common.Refusal.NO_ANSWER, True),
            (500, None, common.Refusal.NO_ANSWER, True),
            (403, None, common.Refusal.NO_ANSWER, True),
        ):
            with self.subTest(code=code, wait=wait):
                forget_sites()
                common._robots["https://busy.example"] = (None, 0.0)
                self.ask(1, wait, code=code)
                self.assertEqual(common.why_no_answer(), why)
                self.assertEqual(why in common.FOR_NOW, passes)

    def test_another_site_is_not_held_up(self) -> None:
        self.ask(1, "600")
        with mock.patch.object(common.OPENER, "open", return_value=answer("page")):
            self.assertEqual(common.get("https://other.example/x"), "page")

    def test_a_site_a_redirect_leads_to_is_the_one_left_alone(self) -> None:
        elsewhere = urllib.error.HTTPError("https://other.example/x", 429, "x", {}, io.BytesIO())  # type: ignore[arg-type]
        with mock.patch.object(common.OPENER, "open", side_effect=elsewhere):
            common.refused_by()
            self.assertIsNone(common.get("https://busy.example/x"))
        self.assertEqual(list(common._left), ["other.example"])
        self.assertEqual(common.refused_by(), {"other.example"})  # the one to wait for, though it was never asked for
        self.assertEqual(common.refused_by(), set())

    def test_a_redirect_to_a_site_left_alone_names_that_site_as_the_one_to_wait_for(self) -> None:
        common._robots["http://hops.example"] = common._robots["http://other.example"] = (None, 0.0)
        names = {"hops.example": [PUBLIC], "other.example": [PUBLIC]}
        pages = {
            "other.example/x": page("", 429),
            "hops.example/x": page("", 302, Location="http://other.example/x"),
        }
        with FakeNet(names, pages) as net, mock.patch("time.monotonic", lambda: self.clock.now):
            self.assertIsNone(common.get("http://other.example/x"))
            common.refused_by()
            self.assertEqual(common.fetch("http://hops.example/x").refused, common.Refusal.BUSY)
            self.assertEqual(net.looked_up, ["other.example", "hops.example"])  # it was not asked again
            self.assertEqual(common.rest_left(common.refused_by()), common.ASK_AGAIN_AFTER)

    def test_each_thread_is_told_of_every_site_that_refused_it_and_of_no_other(self) -> None:
        self.addCleanup(common.refused_by)

        def refused(host: str) -> None:
            busy = urllib.error.HTTPError(f"https://{host}/x", 429, "x", {}, io.BytesIO())  # type: ignore[arg-type]
            with mock.patch.object(common.OPENER, "open", side_effect=busy):
                self.assertIsNone(common.get(f"https://{host}/x"))

        common.refused_by()
        refused("busy.example")
        with ThreadPoolExecutor(1) as other:
            self.assertEqual(other.submit(common.refused_by).result(PATIENCE), set())
        refused("other.example")
        self.assertEqual(common.refused_by(), {"busy.example", "other.example"})

    def test_a_refusal_counts_as_the_first_again_an_hour_later_and_after_a_rest(self) -> None:
        self.assertEqual(self.ask(1, "2", refusals=1), ["page"])
        self.clock.now += 59 * 60
        with mock.patch("time.monotonic", lambda: self.clock.now):
            common.forget_closed_sites()
        self.assertEqual(self.ask(1, "2", refusals=1), [None])  # within the hour it is the second, so it is left alone
        with mock.patch("time.monotonic", lambda: self.clock.now):
            self.clock.now += common.rest_left(["busy.example"])
            with common.second_try(1200):
                common._robots["https://busy.example"] = (None, 0.0)
                self.assertEqual(self.ask(1, "2", refusals=1), ["page"])
            self.clock.now += 61 * 60
            common.forget_closed_sites()
        self.assertEqual(self.ask(1, "2", refusals=1), ["page"])

    def test_the_watcher_asks_a_site_again_an_hour_later(self) -> None:
        self.ask(1, "600")
        for minutes, asked in ((59, 0), (1, 1)):
            self.clock.now += minutes * 60
            with mock.patch("time.monotonic", lambda: self.clock.now):
                common._refused_in_a_row["busy.example"] = 2
                common.forget_closed_sites()
                self.assertEqual(common._refused_in_a_row, {})  # refusals of an earlier hour are no row with new ones
            self.assertEqual(self.ask(1, "2", refusals=0), ["page"] if asked else [None])

    def test_your_own_address_is_asked_once_more_and_never_left(self) -> None:
        busy = urllib.error.HTTPError("https://busy.example/x", 429, "x", {"Retry-After": "2"}, io.BytesIO())  # type: ignore[arg-type]
        with (
            mock.patch("urllib.request.urlopen", side_effect=[busy, answer("sent"), busy, busy]),
            mock.patch("time.sleep") as slept,
        ):
            self.assertEqual(common.get("https://busy.example/x", polite=False), "sent")
            self.assertIsNone(common.get("https://busy.example/x", polite=False))
        self.assertEqual(slept.call_args_list, [mock.call(2), mock.call(2)])
        self.assertEqual(common._left, {})

    def test_your_own_address_that_names_a_date_gone_by_is_asked_again_at_once(self) -> None:
        asked = {"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"}
        busy = urllib.error.HTTPError("https://busy.example/x", 429, "x", asked, io.BytesIO())  # type: ignore[arg-type]
        with mock.patch("urllib.request.urlopen", side_effect=[busy, answer("sent")]):
            self.assertEqual(common.get("https://busy.example/x", polite=False), "sent")

    def test_every_thread_waits_for_the_first_ones_refusal(self) -> None:
        sent: list[float] = []
        started = time.monotonic()

        def opened(req: Any, **_: Any) -> Any:
            sent.append(time.monotonic() - started)
            if len(sent) == 1:
                raise urllib.error.HTTPError(req.full_url, 429, "x", {"Retry-After": "1"}, io.BytesIO())  # type: ignore[arg-type]
            return answer("page")

        with (
            mock.patch.object(common.OPENER, "open", side_effect=opened),
            mock.patch.dict(common._HOSTS, {"default_gap": 0.1}),
            ThreadPoolExecutor(4) as pool,
        ):
            found = list(pool.map(common.get, [f"https://busy.example/{n}" for n in range(4)]))
        self.assertEqual(found, ["page"] * 4)
        self.assertEqual(len(sent), 5)
        self.assertGreaterEqual(min(sent[1:]), 1)


class Feeds(unittest.TestCase):
    def test_job_feeds_are_read_at_most_every_six_hours(self) -> None:
        from rolecrawl import collect

        saved: dict[str, Any] = {}
        with (
            mock.patch.object(collect, "load_state", side_effect=saved.get),
            mock.patch.object(collect, "save_state", side_effect=saved.__setitem__),
        ):
            self.assertTrue(collect.feeds_due())
            self.assertFalse(collect.feeds_due())
            saved["feeds.json"] = {"read": time.time() - 5 * 3600}
            self.assertFalse(collect.feeds_due())
            saved["feeds.json"] = {"read": time.time() - 7 * 3600}
            self.assertTrue(collect.feeds_due())
            saved["feeds.json"] = {"read": time.time() + 9 * 24 * 3600}  # saved while the clock was ahead
            self.assertTrue(collect.feeds_due())
            self.assertFalse(collect.feeds_due())

    def test_a_record_that_also_lists_other_readings_does_no_harm(self) -> None:
        from rolecrawl import collect

        now = time.time()
        saved: dict[str, Any] = {"feeds.json": {"read": now - 7 * 3600, "reads": [now - n for n in range(9)]}}
        with (
            mock.patch.object(collect, "load_state", side_effect=saved.get),
            mock.patch.object(collect, "save_state", side_effect=saved.__setitem__),
        ):
            self.assertTrue(collect.feeds_due())
            self.assertFalse(collect.feeds_due())
        self.assertEqual(list(saved["feeds.json"]), ["read"])

    def test_feeds_that_no_connection_was_made_to_are_read_by_the_next_run(self) -> None:
        from rolecrawl import collect

        own_state_folder(self)
        self.addCleanup(forget_sites)
        self.enterContext(mock.patch.object(common._log, "disabled", True))
        self.enterContext(mock.patch.object(common, "wait_turn", return_value=True))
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
        self.assertFalse(collect.feeds_due())


SMALL_LIMIT = 16 * 1024  # MAX_BODY in these tests, so none of them holds more than a few hundred kilobytes
CEILING = 1024 * 1024  # a fake endless body refuses to serve more than this


class Stream(io.RawIOBase):
    """A server's side of a connection: `head`, then `body`, then `endless` bytes of padding when asked for."""

    def __init__(
        self, head: bytes, body: bytes = b"", endless: bool = False, drip: Callable[[], None] | None = None
    ) -> None:
        self.data = io.BytesIO(head + body)
        self.head, self.drip = len(head), drip
        self.endless = endless
        self.served = 0

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        if self.drip and self.data.tell() < self.head:
            buffer = memoryview(buffer)[: self.head - self.data.tell()]
        elif self.drip:  # one byte of the body at a time
            self.drip()
            buffer = memoryview(buffer)[:1]
        n = self.data.readinto(buffer)
        if not n and self.endless:
            if self.served > CEILING:
                raise AssertionError(f"read past {CEILING} bytes: the body is not being cut off")
            buffer[:] = b"x" * len(buffer)
            n = len(buffer)
        self.served += n
        return n


class FakeNet:
    """The network as the tests see it: a resolver answering from `names`, and sockets served from `pages`.

    `names` maps a host to its addresses, or to a list of answers given in turn. `pages` maps "host/path" to
    (status, headers, body). Nothing here opens a real socket or asks a real resolver.
    """

    def __init__(self, names: dict[str, Any], pages: dict[str, tuple[int, dict[str, str], bytes]]) -> None:
        self.names = names
        self.pages = pages
        self.looked_up: list[str] = []
        self.connected: list[str] = []
        self.streams: list[Stream] = []
        self.endless = False
        self.drip: Callable[[], None] | None = None  # called for each byte of a body sent on its own
        self.refuses: OSError | None = None  # what a connection fails with
        self.limits: list[Any] = []  # the seconds each connection may wait for a read

    def getaddrinfo(self, host: str, port: int, *_: Any) -> list[Any]:
        self.looked_up.append(host)
        try:
            answer: Any = [str(ipaddress.ip_address(host))]
        except ValueError:
            answer = self.names[host]
        if answer is None:
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        if answer and isinstance(answer[0], list):  # answers given in turn
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        return [
            (socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in answer
        ]

    def socket(self, *_: Any) -> Any:
        net = self

        class Sock:
            sent = b""

            def settimeout(self, seconds: Any) -> None:
                net.limits.append(seconds)

            def setsockopt(self, *_: Any) -> None:
                pass

            def connect(self, sockaddr: Any) -> None:
                if net.refuses:
                    raise net.refuses
                net.connected.append(sockaddr[0])

            def sendall(self, data: bytes) -> None:
                self.sent += data

            def makefile(self, *_: Any) -> Any:
                lines = self.sent.decode().split("\r\n")
                path = lines[0].split()[1]
                host = next(h.split(":", 1)[1].strip() for h in lines if h.lower().startswith("host:"))
                status, headers, body = net.pages.get(f"{host}{path}", (404, {}, b""))
                head = f"HTTP/1.1 {status} X\r\n" + "".join(f"{k}: {v}\r\n" for k, v in headers.items())
                if net.endless:
                    head += "Connection: close\r\n\r\n"  # no length: read until the server stops
                else:
                    head += f"Content-Length: {len(body)}\r\n\r\n"
                stream = Stream(head.encode(), body, endless=net.endless, drip=net.drip)
                net.streams.append(stream)
                return io.BufferedReader(stream)

            def close(self) -> None:
                pass

        return Sock()

    def __enter__(self) -> FakeNet:
        self.patches = [
            mock.patch("socket.getaddrinfo", side_effect=self.getaddrinfo),
            mock.patch("socket.socket", side_effect=self.socket),
            mock.patch("socket.create_connection", side_effect=AssertionError("a second lookup")),
            mock.patch("time.sleep"),
        ]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *_: Any) -> None:
        for p in reversed(self.patches):
            p.stop()


PUBLIC = "93.184.215.14"
NOT_PUBLIC = {
    "loopback": ["127.0.0.1", "::1"],
    "private": ["10.0.0.1", "172.16.0.1", "192.168.1.1", "fc00::1"],
    "link-local, cloud metadata included": ["169.254.169.254", "fe80::1", "fd00:ec2::254"],
    "shared": ["100.64.0.1"],
    "multicast": ["224.0.0.1", "ff02::1", "ff0e::1"],
    "unspecified": ["0.0.0.0", "::"],  # noqa: S104 - an address the test expects refused
    "reserved": ["240.0.0.1", "255.255.255.255", "::7f00:1", "fec0::1"],
    "documentation": ["192.0.2.1", "2001:db8::1"],
    "NAT64": ["64:ff9b::a9fe:a9fe", "64:ff9b:1::a00:1"],
    "6to4": ["2002:c0a8:101::1"],
    "IPv4-mapped IPv6": ["::ffff:127.0.0.1", "::ffff:10.0.0.1", "::ffff:169.254.169.254"],
}
PUBLIC_TO_PYTHON: dict[str, Any] = {
    "is_global": True,
    "is_private": False,
    "is_loopback": False,
    "is_link_local": False,
    "is_multicast": False,
    "is_reserved": False,
    "is_unspecified": False,
}


def page(body: str = "page", status: int = 200, **headers: str) -> tuple[int, dict[str, str], bytes]:
    return status, headers, body.encode()


class PublicAddressesOnly(unittest.TestCase):
    """Every read of another site connects only to public addresses, over http or https (decision 0008)."""

    def setUp(self) -> None:
        forget_sites()
        self.addCleanup(forget_sites)
        self.addCleanup(common._next_slot.clear)
        for origin in ("http://jobs.example", "https://jobs.example", "http://inside.example", "http://hops.example"):
            common._robots[origin] = (None, 0.0)
        self.enterContext(mock.patch.object(common._log, "disabled", True))  # each refusal logs a warning

    def test_a_fetch_to_a_private_loopback_or_special_address_is_refused(self) -> None:
        for kind, addresses in NOT_PUBLIC.items():
            for ip in addresses:
                with self.subTest(kind=kind, ip=ip), FakeNet({"jobs.example": [ip]}, {"jobs.example/": page()}) as net:
                    self.assertIsNone(common.get("http://jobs.example/"))
                    self.assertEqual(net.connected, [])
                    self.assertFalse(connections.is_public(ip))

    def test_an_address_is_refused_when_python_puts_it_in_any_class_that_is_not_public(self) -> None:
        # Python's classes overlap, and differ from version to version. So each says no here by itself.
        for kind, ip in ((ipaddress.IPv4Address, PUBLIC), (ipaddress.IPv6Address, "2606:2800:21f:cb07::1")):
            with mock.patch.multiple(kind, **PUBLIC_TO_PYTHON):
                self.assertTrue(connections.is_public(ip))
                for name, said in PUBLIC_TO_PYTHON.items():
                    with self.subTest(name, ip=ip), mock.patch.object(kind, name, not said):
                        self.assertFalse(connections.is_public(ip))

    def test_an_ipv6_address_that_stands_for_a_private_one_is_refused_even_where_python_calls_it_public(self) -> None:
        with mock.patch.multiple(ipaddress.IPv6Address, **PUBLIC_TO_PYTHON):
            for kind in ("NAT64", "6to4", "IPv4-mapped IPv6"):
                for ip in NOT_PUBLIC[kind]:
                    with self.subTest(kind=kind, ip=ip):
                        self.assertFalse(connections.is_public(ip))

    def test_what_is_no_address_is_not_public(self) -> None:
        for text in ("", "jobs.example", "93.184.215", "93.184.215.14/8"):
            with self.subTest(text):
                self.assertFalse(connections.is_public(text))

    def test_an_address_typed_into_the_url_is_refused_the_same_way(self) -> None:
        for url in ("http://127.0.0.1/", "http://[::ffff:127.0.0.1]/", "http://[fe80::1]/", "http://169.254.169.254/"):
            host = url.split("/")[2]
            common._robots[f"http://{host}"] = (None, 0.0)
            with self.subTest(url=url), FakeNet({}, {f"{host}/": page()}) as net:
                self.assertIsNone(common.get(url))
                self.assertEqual(net.connected, [])

    def test_a_public_address_is_read_as_before(self) -> None:
        for ip in (PUBLIC, "2606:2800:21f:cb07:6820:80da:af6b:8b2c"):
            with self.subTest(ip=ip), FakeNet({"jobs.example": [ip]}, {"jobs.example/": page("advert")}) as net:
                self.assertEqual(common.get("http://jobs.example/"), "advert")
                self.assertEqual(net.connected, [ip])

    def test_a_name_with_one_public_and_one_private_address_is_refused(self) -> None:
        with FakeNet({"jobs.example": [PUBLIC, "192.168.1.1"]}, {"jobs.example/": page()}) as net:
            self.assertIsNone(common.get("http://jobs.example/"))
        self.assertEqual(net.connected, [])

    def test_a_name_that_answers_differently_the_second_time_still_reaches_the_checked_address(self) -> None:
        rebinding = {"jobs.example": [[PUBLIC], ["127.0.0.1"]]}  # public when checked, loopback after
        with FakeNet(rebinding, {"jobs.example/": page("advert")}) as net:
            self.assertEqual(common.get("http://jobs.example/"), "advert")
        self.assertEqual(net.connected, [PUBLIC])
        self.assertEqual(net.looked_up, ["jobs.example"])  # looked up once, so nothing can answer again

    def test_a_redirect_to_a_private_address_is_refused(self) -> None:
        names = {"jobs.example": [PUBLIC], "inside.example": ["192.168.1.1"]}
        for target in ("http://inside.example/admin", "http://127.0.0.1/", "http://[::ffff:10.0.0.1]/"):
            pages = {"jobs.example/": page("", 302, Location=target), "inside.example/admin": page("router")}
            with self.subTest(target=target), FakeNet(names, pages) as net:
                self.assertIsNone(common.get("http://jobs.example/"))
                self.assertEqual(net.connected, [PUBLIC])

    def test_a_redirect_to_a_scheme_other_than_http_or_https_is_refused(self) -> None:
        for target in ("file:///etc/passwd", "ftp://jobs.example/jobs", "data:text/plain,hello", "gopher://x/"):
            pages = {"jobs.example/": page("", 302, Location=target)}
            with (
                self.subTest(target=target),
                FakeNet({"jobs.example": [PUBLIC]}, pages) as net,
                mock.patch.object(urllib.request.FTPHandler, "ftp_open", create=True) as ftp,
                mock.patch.object(urllib.request.FileHandler, "file_open", create=True) as local,
                mock.patch.object(urllib.request.DataHandler, "data_open", create=True) as data,
            ):
                self.assertIsNone(common.get("http://jobs.example/"))
                self.assertEqual(net.connected, [PUBLIC])
            for handler in (ftp, local, data):
                handler.assert_not_called()

    def test_the_check_of_a_redirect_refuses_the_scheme_by_itself(self) -> None:
        # Python refuses most of these before it asks. This holds the day it does not.
        asked, headers = urllib.request.Request("http://jobs.example/"), http.client.HTTPMessage()
        for target in ("file:///etc/passwd", "ftp://jobs.example/jobs", "data:text/plain,hello", "gopher://x/"):
            with (
                self.subTest(target=target),
                self.assertRaisesRegex(urllib.error.HTTPError, "a scheme other than http or https"),
            ):
                common._WebRedirects().redirect_request(asked, io.BytesIO(), 302, "Found", headers, target)

    def test_a_status_check_opens_nothing_but_http_and_https(self) -> None:
        from rolecrawl import direct

        with (
            mock.patch.object(direct, "allowed", return_value=True),
            mock.patch.object(direct, "wait_turn", return_value=True),
            mock.patch.object(connections.NO_REDIRECT_OPENER, "open") as opened,
        ):
            for url in ("file:///etc/passwd", "ftp://jobs.example/jobs", "data:text/plain,hello"):
                self.assertIsNone(direct.status(url))
        opened.assert_not_called()

    def test_five_redirects_are_followed_and_a_sixth_is_refused(self) -> None:
        def chain(hops: int) -> dict[str, tuple[int, dict[str, str], bytes]]:
            pages = {f"hops.example/{n}": page("", 302, Location=f"/{n + 1}") for n in range(hops)}
            pages[f"hops.example/{hops}"] = page("the end")
            return pages

        with FakeNet({"hops.example": [PUBLIC]}, chain(5)):
            self.assertEqual(common.get("http://hops.example/0"), "the end")
        with FakeNet({"hops.example": [PUBLIC]}, chain(6)) as net:
            self.assertIsNone(common.get("http://hops.example/0"))
        self.assertEqual(len(net.connected), 6)  # the first request and five redirects, never the sixth

    def test_a_redirects_own_body_is_never_read_in_full(self) -> None:
        pages = {"jobs.example/": page("", 302, Location="/next"), "jobs.example/next": page("x")}
        with mock.patch.object(connections, "MAX_BODY", SMALL_LIMIT), FakeNet({"jobs.example": [PUBLIC]}, pages) as net:
            net.endless = True  # every answer sends padding for as long as it is read
            self.assertIsNone(common.get("http://jobs.example/"))  # the page after it is too large
        self.assertLess(net.streams[0].served, 64 * 1024)  # the redirect's own body: its buffered head only
        self.assertLessEqual(net.streams[1].served, SMALL_LIMIT + connections.READ_CHUNK + 64 * 1024)

    def test_a_proxy_in_the_environment_is_not_used(self) -> None:
        proxies = {"http_proxy": "http://10.0.0.9:3128", "https_proxy": "http://10.0.0.9:3128", "no_proxy": ""}
        with (
            mock.patch.dict("os.environ", proxies),
            FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("advert")}) as net,
        ):
            self.assertEqual(common.get("http://jobs.example/"), "advert")
            # Made here, as Python leaves a ProxyHandler out while no proxy is set
            made = connections.guarded_opener(connections._NoRedirects())
        self.assertEqual(net.connected, [PUBLIC])
        kinds = (
            urllib.request.ProxyHandler,
            urllib.request.FTPHandler,
            urllib.request.FileHandler,
            urllib.request.DataHandler,
        )
        for opener in (common.OPENER, connections.NO_REDIRECT_OPENER, made):
            self.assertFalse([h for h in vars(opener)["handlers"] if isinstance(h, kinds)])

    def test_https_still_checks_the_certificate_against_the_host_name(self) -> None:
        wrapped: list[tuple[Any, str]] = []

        def wrap(context: ssl.SSLContext, sock: Any, server_hostname: str = "", **_: Any) -> Any:
            wrapped.append((context, server_hostname))
            return sock

        with (
            FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("advert")}) as net,
            mock.patch.object(ssl.SSLContext, "wrap_socket", autospec=True, side_effect=wrap),
        ):
            self.assertEqual(common.get("https://jobs.example/"), "advert")
        self.assertEqual(net.connected, [PUBLIC])
        context, name = wrapped[0]
        self.assertEqual(name, "jobs.example")
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_robots_txt_is_read_through_the_guarded_opener(self) -> None:
        common._robots.clear()
        with FakeNet({"inside.example": ["192.168.1.1"]}, {"inside.example/robots.txt": page("")}) as net:
            self.assertIsNone(common.get("http://inside.example/jobs"))  # unreachable robots.txt: nothing allowed
        self.assertEqual(net.connected, [])

    def test_a_status_check_sees_a_redirect_and_refuses_a_private_address(self) -> None:
        from rolecrawl import direct

        names = {"jobs.example": [PUBLIC], "inside.example": ["10.0.0.1"]}
        pages = {"jobs.example/acme": page("", 302, Location="http://inside.example/")}
        with FakeNet(names, pages) as net:
            self.assertEqual(direct.status("http://jobs.example/acme"), 302)
            self.assertIsNone(direct.status("http://inside.example/acme"))
        self.assertEqual(net.connected, [PUBLIC])

    def test_your_own_addresses_use_the_system_opener_and_neither_guarded_one(self) -> None:
        with (
            mock.patch("urllib.request.urlopen", return_value=answer("ok")) as system,
            mock.patch.object(common.OPENER, "open") as guarded,
            mock.patch.object(connections.NO_REDIRECT_OPENER, "open") as unredirected,
        ):
            self.assertEqual(common.get("http://192.168.1.5/notify", polite=False), "ok")
        system.assert_called_once()
        guarded.assert_not_called()
        unredirected.assert_not_called()


class GuardedConnections(unittest.TestCase):
    """CPython opens a connection's socket through `_create_connection`, a private name: this pins the guard."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.object(common._log, "disabled", True))

    def test_both_connections_open_their_socket_only_through_the_check(self) -> None:
        for kind in (connections.GuardedHTTPConnection, connections.GuardedHTTPSConnection):
            with (
                self.subTest(kind=kind.__name__),
                FakeNet({"inside.example": ["127.0.0.1"]}, {}) as net,
                self.assertRaises(connections.NotPublicError),
            ):
                kind("inside.example").connect()
            self.assertEqual(net.connected, [])
            self.assertEqual(net.looked_up, ["inside.example"])


class BodySize(unittest.TestCase):
    """A body over MAX_BODY is cut off and is no answer, so one page cannot fill the memory."""

    def setUp(self) -> None:
        common._robots.clear()
        common._robots["http://jobs.example"] = (None, 0.0)
        self.addCleanup(common._robots.clear)
        self.enterContext(mock.patch.object(common._log, "disabled", True))

    def test_a_body_over_the_limit_is_cut_off_and_is_no_answer(self) -> None:
        with (
            mock.patch.object(connections, "MAX_BODY", SMALL_LIMIT),
            FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("x")}) as net,
        ):
            net.endless = True
            self.assertIsNone(common.get("http://jobs.example/"))
        # Read a chunk at a time and stopped within one chunk of the limit (plus the buffered head).
        self.assertLessEqual(net.streams[0].served, SMALL_LIMIT + connections.READ_CHUNK + 64 * 1024)

    def test_a_body_just_over_the_limit_is_no_answer_and_one_at_it_is_read(self) -> None:
        with mock.patch.object(connections, "MAX_BODY", SMALL_LIMIT):
            for size, expected in ((connections.MAX_BODY, True), (connections.MAX_BODY + 1, False)):
                pages = {"jobs.example/": page("x" * size)}
                with self.subTest(size=size), FakeNet({"jobs.example": [PUBLIC]}, pages):
                    self.assertEqual(common.get("http://jobs.example/") is not None, expected)

    def test_a_robots_txt_without_an_end_is_read_to_its_own_limit(self) -> None:
        own_state_folder(self)
        common._robots.clear()
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/robots.txt": page("User-agent: *\n")}) as net:
            net.endless = True
            common.allowed("http://jobs.example/jobs")
        self.assertLessEqual(net.streams[0].served, robots.LIMIT + connections.READ_CHUNK + 64 * 1024)

    def test_the_limits_are_the_ones_that_the_threat_model_gives(self) -> None:
        model = (files.ROOT / "docs" / "development" / "threat-model.md").read_text(encoding="utf-8")
        size = f"at most {connections.READ_CHUNK >> 10} KB at a time, and one over {connections.MAX_BODY >> 20} MB is no answer"
        self.assertIn(size, model)
        self.assertIn(f"A body that takes over {connections.ANSWER_SECONDS} seconds is no answer", model)

    def test_a_large_board_under_the_limit_reads_as_before(self) -> None:
        advert = {"title": "Frontend Engineer", "content": "<p>" + "Build accessible interfaces. " * 400 + "</p>"}
        board = {"jobs": [dict(advert, id=n) for n in range(150)]}  # about 2 MB, read in many chunks
        body = json.dumps(board)
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/jobs": (200, {}, body.encode())}):
            self.assertEqual(common.get_json("http://jobs.example/jobs"), board)


class SlowAnswers(unittest.TestCase):
    """A site that sends its answer a little at a time is given up on, so it never holds a run."""

    def setUp(self) -> None:
        own_state_folder(self)
        forget_sites()
        self.addCleanup(forget_sites)

    def test_an_answer_that_drips_in_is_given_up_on_after_two_minutes(self) -> None:
        for slow, answered in ((1.0, False), (0.01, True)):  # seconds a byte: 500 bytes in 500 seconds, or in 5
            common._robots["http://jobs.example"] = (None, 0.0)
            clock = Clock()
            with (
                self.subTest(slow=slow),
                FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/apply/jane": page("x" * 500)}) as net,
                mock.patch("time.monotonic", side_effect=lambda: clock.now),  # noqa: B023 - used at once
                self.assertLogs("rolecrawl.common", "WARNING") as logged,
            ):
                common._log.warning("nothing else")  # assertLogs fails when nothing is logged
                net.drip = lambda: clock.sleep(slow)  # noqa: B023 - used at once
                self.assertEqual(common.get("http://jobs.example/apply/jane") is not None, answered)
                self.assertLess(clock.now - 1000, 125)
            said = [r.getMessage() for r in logged.records[1:]]
            self.assertEqual(
                said, [] if answered else ["Stopped reading jobs.example: its answer took over 120 seconds"]
            )

    def test_each_read_has_a_limit_of_its_own_on_every_connection(self) -> None:
        from rolecrawl import direct

        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("advert")}) as net:
            self.assertEqual(common.get("http://jobs.example/"), "advert")
            self.assertEqual(direct.status("http://jobs.example/"), 200)
        self.assertEqual(net.limits, [10, 15, 15])  # seconds, for robots.txt, the page and the status check

    def test_a_robots_txt_that_drips_in_closes_the_site_for_the_run(self) -> None:
        clock = Clock()
        rules = page("User-agent: *\nAllow: /\n" + "# padding\n" * 50)
        with (
            FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/robots.txt": rules}) as net,
            mock.patch("time.monotonic", side_effect=lambda: clock.now),
            mock.patch.object(common._log, "disabled", True),
        ):
            net.drip = lambda: clock.sleep(1)
            self.assertFalse(common.allowed("http://jobs.example/jobs"))
        self.assertLess(clock.now - 1000, 125)


class RefusalLog(unittest.TestCase):
    """A refusal is logged by host alone: an address's path or query can hold something personal."""

    def setUp(self) -> None:
        common._robots.clear()
        common._robots["http://jobs.example"] = (None, 0.0)
        self.addCleanup(common._robots.clear)

    def test_a_refused_address_is_logged_by_its_host_without_its_path(self) -> None:
        url = "http://jobs.example/apply/jane-doe?email=jane%40example.org"
        with FakeNet({"jobs.example": ["192.168.1.1"]}, {}), self.assertLogs("rolecrawl.common", "WARNING") as logged:
            self.assertIsNone(common.get(url))
        self.assertEqual(
            logged.output,
            [
                "WARNING:rolecrawl.common:Refused to connect to jobs.example: it resolves to an address that is not public"
            ],
        )

    def test_a_body_cut_off_is_logged_by_its_host_without_its_path(self) -> None:
        with (
            mock.patch.object(connections, "MAX_BODY", 1024 * 1024),
            FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/apply/jane-doe": page("x" * (1024 * 1024 + 1))}),
            self.assertLogs("rolecrawl.common", "WARNING") as logged,
        ):
            self.assertIsNone(common.get("http://jobs.example/apply/jane-doe"))
        self.assertEqual(
            logged.output, ["WARNING:rolecrawl.common:Stopped reading jobs.example: its answer is over 1 MB"]
        )


class WhyAFetchFailed(unittest.TestCase):
    """common.fetch says why it gave no body, so one advert you asked for can say what to do."""

    def setUp(self) -> None:
        forget_sites()
        self.addCleanup(forget_sites)
        self.addCleanup(common._next_slot.clear)
        common._robots["http://jobs.example"] = (None, 0.0)
        self.enterContext(mock.patch.object(common._log, "disabled", True))

    def test_a_private_address_or_a_redirect_to_one_is_refused_as_not_public(self) -> None:
        names = {"jobs.example": ["192.168.1.1"]}
        with FakeNet(names, {"jobs.example/": page()}):
            self.assertEqual(common.fetch("http://jobs.example/"), common.Fetched(None, common.Refusal.NOT_PUBLIC))
        names = {"jobs.example": [PUBLIC], "inside.example": ["10.0.0.1"]}
        pages = {"jobs.example/": page("", 302, Location="http://inside.example/")}
        with FakeNet(names, pages), mock.patch.object(saved_files, "load_state", return_value={}):
            self.assertEqual(common.fetch("http://jobs.example/").refused, common.Refusal.NOT_PUBLIC)
            self.assertEqual(common.fetch("http://inside.example/").refused, common.Refusal.NOT_PUBLIC)

    def test_a_private_address_is_named_as_the_reason_when_robots_txt_is_asked_for_first(self) -> None:
        # Nothing about the site is known yet, as on a first add: the refusal comes from the robots.txt request.
        names = {"inside.example": ["192.168.1.1"], "mixed.example": [PUBLIC, "10.0.0.1"], "LOCALHOST": ["127.0.0.1"]}
        for host in ("127.0.0.1", "192.168.1.10:8080", "[::1]", "LOCALHOST", "inside.example", "mixed.example"):
            with self.subTest(host), FakeNet(names, {f"{host}/x": page("router")}) as net:
                for _ in range(2):  # the second time from what the first remembered
                    self.assertEqual(common.fetch(f"http://{host}/x"), common.Fetched(None, common.Refusal.NOT_PUBLIC))
                    self.assertFalse(common.allowed(f"http://{host}/x"))
                self.assertEqual(net.connected, [])

    def test_a_public_site_whose_robots_txt_leads_to_a_private_address_is_still_a_robots_refusal(self) -> None:
        names = {"other.example": [PUBLIC], "inside.example": ["10.0.0.1"]}
        pages = {
            "other.example/robots.txt": page("", 302, Location="http://inside.example/robots.txt"),
            "other.example/x": page("advert"),
        }
        with FakeNet(names, pages) as net:
            self.assertEqual(common.fetch("http://other.example/x").refused, common.Refusal.NO_RULES)
        self.assertEqual(net.connected, [PUBLIC])  # robots.txt only: neither the page nor the private address

    def test_a_site_that_no_request_gets_to_is_unreached_and_not_a_robots_refusal(self) -> None:
        for reason in (
            socket.gaierror(-3, "Temporary failure in name resolution"),
            OSError(101, "Network is unreachable"),
        ):
            common._robots.clear()
            with (
                self.subTest(reason),
                FakeNet({"down.example": [PUBLIC]}, {"down.example/x": page("advert")}) as net,
                mock.patch.object(net, "getaddrinfo", side_effect=reason) as asked,
                mock.patch.object(socket, "getaddrinfo", asked),
            ):
                self.assertEqual(common.fetch("http://down.example/x").refused, common.Refusal.UNREACHED)
                self.assertEqual((asked.call_count, net.connected), (1, []))  # robots.txt only: the page is left alone

    def test_a_connection_that_is_refused_or_never_answered_is_unreached(self) -> None:
        for reason in (ConnectionRefusedError(111, "Connection refused"), TimeoutError("timed out")):
            for known in (False, True):  # whether its robots.txt was read earlier today
                common._robots.clear()
                if known:
                    common._robots["https://down.example"] = (None, 0.0)
                with self.subTest(reason, known=known), FakeNet({"down.example": [PUBLIC]}, {}) as net:
                    net.refuses = reason
                    self.assertEqual(common.fetch("https://down.example/x").refused, common.Refusal.UNREACHED)

    def test_a_site_that_drops_or_stalls_the_tls_handshake_was_reached(self) -> None:
        # As a site that blocks scripts does: its advert's text is asked for, as another try would end the same
        for reason in (ConnectionResetError(104, "Connection reset by peer"), TimeoutError("handshake timed out")):
            for known, refused in ((False, common.Refusal.NO_RULES), (True, common.Refusal.NO_ANSWER)):
                common._robots.clear()
                if known:
                    common._robots["https://wall.example"] = (None, 0.0)
                with (
                    self.subTest(reason, known=known),
                    FakeNet({"wall.example": [PUBLIC]}, {}) as net,
                    mock.patch.object(ssl.SSLContext, "wrap_socket", side_effect=reason),
                ):
                    self.assertEqual(common.fetch("https://wall.example/x").refused, refused)
                    self.assertEqual(net.connected, [PUBLIC])
                    self.assertTrue(connections.got_through("https://wall.example/x"))

    def test_a_link_that_redirects_to_a_site_that_is_gone_is_unreached_and_not_a_robots_refusal(self) -> None:
        common._robots["http://jobs.example"] = (None, 0.0)
        pages = {"jobs.example/1": page("", 302, Location="http://gone.example/1")}
        with FakeNet({"jobs.example": [PUBLIC], "gone.example": None}, pages):
            self.assertEqual(common.fetch("http://jobs.example/1").refused, common.Refusal.UNREACHED)

    def test_a_redirect_to_a_site_that_is_busy_or_closed_for_now_can_be_tried_again(self) -> None:
        pages = {
            "jobs.example/1": page("", 302, Location="http://busy.example/1"),
            "busy.example/robots.txt": page("", 503),
        }
        for known, refused in ((False, common.Refusal.NO_RULES), (True, common.Refusal.BUSY)):
            common._robots.clear()
            common._robots["http://jobs.example"] = (None, 0.0)
            if known:  # its robots.txt was read, and then it asked to be left alone
                common._robots["http://busy.example"] = (None, 0.0)
                common._left["busy.example"] = time.monotonic()
            with (
                self.subTest(refused),
                FakeNet({"jobs.example": [PUBLIC], "busy.example": [PUBLIC]}, pages),
                mock.patch.object(saved_files, "load_state", return_value={}),
            ):
                self.assertEqual(common.fetch("http://jobs.example/1").refused, refused)
                self.assertIn(refused, common.FOR_NOW)

    def test_a_robots_txt_that_redirects_to_a_site_that_is_gone_was_reached_itself(self) -> None:
        pages = {"moved.example/robots.txt": page("", 302, Location="http://gone.example/robots.txt")}
        with FakeNet({"moved.example": [PUBLIC], "gone.example": None}, pages):
            self.assertEqual(common.fetch("http://moved.example/1").refused, common.Refusal.NO_RULES)

    def test_a_site_known_from_before_is_unreached_too_when_this_computer_is_offline(self) -> None:
        common._robots["http://jobs.example"] = (None, 0.0)  # its robots.txt was read earlier today
        with FakeNet({"jobs.example": []}, {}):
            self.assertEqual(common.fetch("http://jobs.example/1").refused, common.Refusal.UNREACHED)

    def test_a_site_that_answers_badly_was_reached(self) -> None:
        for wrong in (ssl.SSLCertVerificationError("certificate has expired"), "asked for fewer requests"):
            with mock.patch.object(common.OPENER, "open", side_effect=urllib.error.URLError(wrong)):
                common._robots["http://jobs.example"] = (None, 0.0)
                self.assertEqual(common.fetch("http://jobs.example/1").refused, common.Refusal.NO_ANSWER)
                common._robots.clear()
                self.assertEqual(common.fetch("http://jobs.example/1").refused, common.Refusal.NO_RULES)

    def test_a_redirect_to_a_never_read_site_is_refused(self) -> None:
        names = {"jobs.example": [PUBLIC], "www.linkedin.com": [PUBLIC]}
        pages = {
            "jobs.example/": page("", 302, Location="https://www.linkedin.com/jobs/view/1"),
            "www.linkedin.com/jobs/view/1": page("advert"),
        }
        with FakeNet(names, pages) as net:
            self.assertEqual(common.fetch("http://jobs.example/").refused, common.Refusal.NO_ANSWER)
        self.assertEqual(net.connected, [PUBLIC])  # the first request only

    def test_a_redirect_is_held_to_the_robots_txt_and_the_pace_of_where_it_leads(self) -> None:
        names = {"jobs.example": [PUBLIC], "www.apply.example": [PUBLIC]}
        for rule, refused in (("Disallow: /private", common.Refusal.NONE), ("Disallow: /", common.Refusal.ROBOTS)):
            common._robots.pop("http://www.apply.example", None)
            common._next_slot.clear()
            pages = {
                "jobs.example/": page("", 302, Location="http://www.apply.example/1"),
                "www.apply.example/robots.txt": page(f"User-agent: *\n{rule}\n"),
                "www.apply.example/1": page("advert"),
            }
            with (
                self.subTest(rule),
                FakeNet(names, pages) as net,
                mock.patch.object(saved_files, "load_state", return_value={}),
            ):
                with mock.patch.object(saved_files, "update_state"):
                    found = common.fetch("http://jobs.example/")
                there = common.Fetched("advert", url="http://www.apply.example/1")  # where the redirect led
                self.assertEqual(found, common.Fetched(None, refused) if refused else there)
                self.assertEqual(len(net.connected), 2 if refused else 3)  # the first, robots.txt, and the page
                self.assertEqual("www.apply.example" in common._next_slot, not refused)

    def test_a_redirect_on_the_same_site_to_a_path_it_disallows_is_refused(self) -> None:
        rules = robots.Robots("User-agent: *\nDisallow: /apply", "rolecrawl")
        common._robots["http://jobs.example"] = (rules, 0.0)
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("", 302, Location="/apply/1")}) as net:
            self.assertEqual(common.fetch("http://jobs.example/").refused, common.Refusal.ROBOTS)
        self.assertEqual(net.connected, [PUBLIC])

    def test_a_robots_txt_that_redirects_to_a_private_address_leaves_the_site_alone(self) -> None:
        pages = {
            "new.example/robots.txt": page("", 302, Location="http://127.0.0.1/robots.txt"),
            "new.example/": page("advert"),
        }
        with (
            FakeNet({"new.example": [PUBLIC]}, pages) as net,
            mock.patch.object(saved_files, "load_state", return_value={}),
        ):
            self.assertEqual(common.fetch("http://new.example/").refused, common.Refusal.NO_RULES)
        self.assertEqual(net.connected, [PUBLIC])

    def test_a_redirected_robots_txt_and_a_documented_api_are_followed_without_asking(self) -> None:
        rules = robots.Robots("User-agent: *\nDisallow: /", "rolecrawl")
        common._robots["http://www.example"] = (rules, 0.0)
        names = {"new.example": [PUBLIC], "www.example": [PUBLIC], "api.example": [PUBLIC]}
        pages = {
            "new.example/robots.txt": page("", 301, Location="http://www.example/a"),
            "www.example/a": page("", 301, Location="http://www.example/b"),
            "www.example/b": page("User-agent: *\nDisallow: /private\n"),
            "new.example/jobs": page("jobs"),
            "api.example/api": page("", 301, Location="http://www.example/list"),
            "www.example/list": page("list"),
        }
        api = [{"host": "api.example", "path": "/api"}]
        common._robots["http://api.example"] = (None, 0.0)
        with (
            FakeNet(names, pages),
            mock.patch.object(saved_files, "load_state", return_value={}),
            mock.patch.object(saved_files, "update_state"),
            mock.patch.dict(common._HOSTS, {"documented_apis": api}),
        ):
            self.assertEqual(common.get("http://new.example/jobs"), "jobs")
            self.assertEqual(common.fetch("http://new.example/private").refused, common.Refusal.ROBOTS)
            self.assertEqual(common.get("http://api.example/api"), "list")

    def test_robots_txt_saying_no_is_its_own_reason(self) -> None:
        rules = robots.Robots("User-agent: *\nDisallow: /", "rolecrawl")
        common._robots["http://jobs.example"] = (rules, 0.0)
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page()}) as net:
            self.assertEqual(common.fetch("http://jobs.example/").refused, common.Refusal.ROBOTS)
        self.assertEqual(net.connected, [])

    def test_an_error_status_and_a_scheme_other_than_http_have_their_own_reasons(self) -> None:
        with FakeNet({"jobs.example": [PUBLIC]}, {}):
            self.assertEqual(common.fetch("http://jobs.example/gone").refused, common.Refusal.GONE)
        self.assertEqual(common.fetch("ftp://jobs.example/").refused, common.Refusal.NOT_WEB)

    def test_a_page_that_answers_has_its_body_and_no_reason(self) -> None:
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("advert")}):
            self.assertEqual(common.fetch("http://jobs.example/"), common.Fetched("advert", url="http://jobs.example/"))
            self.assertEqual(common.get("http://jobs.example/"), "advert")
