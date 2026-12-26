"""Tests for web.py: who rolecrawl says it is, what robots.txt allows, and why a fetch gave nothing. Also the job feeds."""

from __future__ import annotations

import collections
import contextlib
import io
import socket
import ssl
import threading
import time
import unittest
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from unittest import mock

from rolecrawl import connections, pace, robots, saved_files, web

from .support import (
    PATIENCE,
    PUBLIC,
    FakeNet,
    answer,
    forget_sites,
    own_state_folder,
    page,
)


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
        return mock.patch.object(web.OPENER, "open", side_effect=opener)

    def test_every_request_says_it_is_rolecrawl_with_a_link_to_the_project(self) -> None:
        with self.robots():
            web.get("https://example.org/jobs")
        agent = self.fetched[0].get_header("User-agent")
        self.assertRegex(agent, r"^rolecrawl/\S+ \(\+https://github\.com/sgarciagallego/rolecrawl\)$")

    def test_a_path_robots_txt_disallows_is_never_read(self) -> None:
        with self.robots("User-agent: *\nDisallow: /private\n"):
            self.assertIsNone(web.get("https://example.org/private/jobs"))
            self.assertEqual(web.get("https://example.org/jobs"), "page")
        self.assertEqual(len(self.fetched), 1)

    def test_no_robots_txt_means_everything_is_allowed_and_an_unreachable_one_means_nothing_is(self) -> None:
        with self.robots(status=404):
            self.assertEqual(web.get("https://a.example/jobs"), "page")
        web._robots.clear()
        with self.robots(status=503):
            self.assertIsNone(web.get("https://b.example/jobs"))  # RFC 9309 2.3.1.4

    def test_a_published_api_is_read_under_its_own_terms(self) -> None:
        with self.robots("User-agent: *\nDisallow: /api/\n"):
            self.assertEqual(web.get("https://remotive.com/api/remote-jobs?category=x"), "page")
            self.assertIsNone(web.get("https://remotive.com/api/other"))

    def test_the_himalayas_api_is_read_and_its_pages_follow_robots_txt(self) -> None:
        with self.robots("User-Agent: *\nAllow: /\nDisallow: /jobs*&page=\n"):
            self.assertEqual(web.get("https://himalayas.app/jobs/api/search?q=dev&country=GB&page=1"), "page")
            self.assertIsNone(web.get("https://himalayas.app/jobs?q=dev&page=1"))

    def test_robots_txt_is_read_to_500_kib_and_a_rule_cut_in_half_is_dropped(self) -> None:
        start = "User-agent: *\n" + "#" * 511_900 + "\nDisallow: /last\n"
        cut = "Disallow: /".rjust(512_000 - len(start), "#")  # the limit falls just after the slash
        cut = "\n" + cut[1:].replace("#Disallow", "\nDisallow")
        with self.robots(start + cut + "only/this\n"):
            self.assertIsNone(web.get("https://long.example/last"))
            self.assertEqual(web.get("https://long.example/jobs"), "page")

    def test_a_last_rule_that_ends_at_500_kib_is_kept_with_no_line_end(self) -> None:
        for size in (512_000, 511_999):
            text = "User-agent: *\n#".ljust(size - 16, "#") + "\nDisallow: /last"
            self.assertEqual(len(text), size)
            with self.subTest(size), self.robots(text):
                self.assertIsNone(web.get(f"https://exact{size}.example/last"))

    def test_an_api_the_shipped_file_names_is_read_with_an_older_copy_of_your_own(self) -> None:
        mine = [{"host": "own.example", "path": "/api", "terms": "https://own.example/terms"}]
        with (
            mock.patch.dict(pace.HOSTS, {"documented_apis": mine}),
            self.robots("User-agent: *\nDisallow: /\n"),
        ):
            self.assertEqual(web.get("https://himalayas.app/jobs/api/search?q=dev&page=1"), "page")
            self.assertEqual(web.get("https://own.example/api/1"), "page")

    def test_a_link_too_long_to_check_is_refused_for_that_and_not_for_robots_txt(self) -> None:
        tracking = "?utm=" + "x" * 2_000
        with self.robots("User-agent: *\nDisallow: /private\n"):
            self.assertEqual(web.fetch(f"https://rules.example/jobs{tracking}").refused, web.Refusal.TOO_LONG)
            self.assertEqual(web.fetch("https://rules.example/jobs").body, "page")
            self.assertEqual(web.fetch("https://rules.example/private").refused, web.Refusal.ROBOTS)
        with self.robots(status=404):
            self.assertEqual(web.fetch(f"https://norules.example/jobs{tracking}").body, "page")
        with self.robots(status=503):
            self.assertEqual(web.fetch(f"https://down.example/jobs{tracking}").refused, web.Refusal.NO_RULES)

    def test_a_server_error_on_robots_txt_is_not_kept_for_the_next_run(self) -> None:
        with self.robots(status=503):
            self.assertIsNone(web.get("https://down.example/jobs"))
        self.assertNotIn("https://down.example", saved_files.load_state("robots.json", {}))
        saved = {"https://down.example": {"text": "", "status": 503, "fetched": time.time()}}  # as an older version did
        saved_files.update_state("robots.json", lambda now: now | saved, {})
        web._robots.clear()  # the next run
        with self.robots():
            self.assertEqual(web.get("https://down.example/jobs"), "page")

    def test_a_process_that_runs_for_weeks_reads_robots_txt_again_after_a_day(self) -> None:
        now = time.time()
        with self.robots("User-agent: *\nAllow: /\n"):
            self.assertTrue(web.allowed("https://weeks.example/jobs"))
        with self.robots("User-agent: *\nDisallow: /\n"), mock.patch("time.time") as clock:
            clock.return_value = now + 23 * 3600
            self.assertTrue(web.allowed("https://weeks.example/jobs"))
            clock.return_value = now + 25 * 3600
            self.assertFalse(web.allowed("https://weeks.example/jobs"))

    def test_a_robots_txt_read_from_the_file_ages_from_when_it_was_fetched(self) -> None:
        now = time.time()
        saved = {"https://file.example": {"text": "", "status": 404, "fetched": now - 20 * 3600}}
        saved_files.update_state("robots.json", lambda kept: kept | saved, {})
        with self.robots("User-agent: *\nDisallow: /\n"), mock.patch("time.time") as clock:
            clock.return_value = now
            self.assertTrue(web.allowed("https://file.example/jobs"))
            clock.return_value = now + 5 * 3600
            self.assertFalse(web.allowed("https://file.example/jobs"))

    def test_a_site_out_of_reach_is_left_for_the_run_and_asked_again_at_the_watchers_next_add(self) -> None:
        with self.robots(status=503):
            self.assertFalse(web.allowed("https://back.example/jobs"))
        with self.robots():
            self.assertFalse(web.allowed("https://back.example/jobs"))
            web.forget_closed_sites()
            self.assertTrue(web.allowed("https://back.example/jobs"))

    def test_your_own_addresses_skip_robots_and_pacing(self) -> None:
        guarded_patch = self.robots("User-agent: *\nDisallow: /\n")
        with guarded_patch as guarded, mock.patch("urllib.request.urlopen", side_effect=self.opener) as system:
            self.assertEqual(web.get("https://hooks.example/notify", polite=False), "page")
        system.assert_called_once()
        guarded.assert_not_called()

    def test_requests_to_one_site_are_spaced_by_its_crawl_delay(self) -> None:
        with self.robots("User-agent: *\nCrawl-delay: 1\n"), mock.patch("time.sleep") as slept:
            web.get("https://slow.example/a")
            web.get("https://slow.example/b")
        self.assertGreaterEqual(slept.call_args.args[0], 0.9)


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

        with mock.patch.object(web.OPENER, "open", side_effect=opened), ThreadPoolExecutor(3) as ex:
            slow = [ex.submit(web.get, f"https://slow.example/{n}") for n in range(2)]
            self.assertEqual(ex.submit(web.get, "https://quick.example/jobs").result(PATIENCE), "page")
            other_read.set()
            self.assertEqual([f.result(PATIENCE) for f in slow], ["page", "page"])
        self.assertEqual(asked.count("https://slow.example/robots.txt"), 1)


class Feeds(unittest.TestCase):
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


class WhyAFetchFailed(unittest.TestCase):
    """web.fetch says why it gave no body, so one advert you asked for can say what to do."""

    def setUp(self) -> None:
        forget_sites()
        self.addCleanup(forget_sites)
        self.addCleanup(pace._next_slot.clear)
        web._robots["http://jobs.example"] = (None, 0.0)
        self.enterContext(mock.patch.object(web._log, "disabled", True))

    def test_a_private_address_or_a_redirect_to_one_is_refused_as_not_public(self) -> None:
        names = {"jobs.example": ["192.168.1.1"]}
        with FakeNet(names, {"jobs.example/": page()}):
            self.assertEqual(web.fetch("http://jobs.example/"), web.Fetched(None, web.Refusal.NOT_PUBLIC))
        names = {"jobs.example": [PUBLIC], "inside.example": ["10.0.0.1"]}
        pages = {"jobs.example/": page("", 302, Location="http://inside.example/")}
        with FakeNet(names, pages), mock.patch.object(saved_files, "load_state", return_value={}):
            self.assertEqual(web.fetch("http://jobs.example/").refused, web.Refusal.NOT_PUBLIC)
            self.assertEqual(web.fetch("http://inside.example/").refused, web.Refusal.NOT_PUBLIC)

    def test_a_private_address_is_named_as_the_reason_when_robots_txt_is_asked_for_first(self) -> None:
        # Nothing about the site is known yet, as on a first add: the refusal comes from the robots.txt request.
        names = {"inside.example": ["192.168.1.1"], "mixed.example": [PUBLIC, "10.0.0.1"], "LOCALHOST": ["127.0.0.1"]}
        for host in ("127.0.0.1", "192.168.1.10:8080", "[::1]", "LOCALHOST", "inside.example", "mixed.example"):
            with self.subTest(host), FakeNet(names, {f"{host}/x": page("router")}) as net:
                for _ in range(2):  # the second time from what the first remembered
                    self.assertEqual(web.fetch(f"http://{host}/x"), web.Fetched(None, web.Refusal.NOT_PUBLIC))
                    self.assertFalse(web.allowed(f"http://{host}/x"))
                self.assertEqual(net.connected, [])

    def test_a_public_site_whose_robots_txt_leads_to_a_private_address_is_still_a_robots_refusal(self) -> None:
        names = {"other.example": [PUBLIC], "inside.example": ["10.0.0.1"]}
        pages = {
            "other.example/robots.txt": page("", 302, Location="http://inside.example/robots.txt"),
            "other.example/x": page("advert"),
        }
        with FakeNet(names, pages) as net:
            self.assertEqual(web.fetch("http://other.example/x").refused, web.Refusal.NO_RULES)
        self.assertEqual(net.connected, [PUBLIC])  # robots.txt only: neither the page nor the private address

    def test_a_site_that_no_request_gets_to_is_unreached_and_not_a_robots_refusal(self) -> None:
        for reason in (
            socket.gaierror(-3, "Temporary failure in name resolution"),
            OSError(101, "Network is unreachable"),
        ):
            web._robots.clear()
            with (
                self.subTest(reason),
                FakeNet({"down.example": [PUBLIC]}, {"down.example/x": page("advert")}) as net,
                mock.patch.object(net, "getaddrinfo", side_effect=reason) as asked,
                mock.patch.object(socket, "getaddrinfo", asked),
            ):
                self.assertEqual(web.fetch("http://down.example/x").refused, web.Refusal.UNREACHED)
                self.assertEqual((asked.call_count, net.connected), (1, []))  # robots.txt only: the page is left alone

    def test_a_connection_that_is_refused_or_never_answered_is_unreached(self) -> None:
        for reason in (ConnectionRefusedError(111, "Connection refused"), TimeoutError("timed out")):
            for known in (False, True):  # whether its robots.txt was read earlier today
                web._robots.clear()
                if known:
                    web._robots["https://down.example"] = (None, 0.0)
                with self.subTest(reason, known=known), FakeNet({"down.example": [PUBLIC]}, {}) as net:
                    net.refuses = reason
                    self.assertEqual(web.fetch("https://down.example/x").refused, web.Refusal.UNREACHED)

    def test_a_site_that_drops_or_stalls_the_tls_handshake_was_reached(self) -> None:
        # As a site that blocks scripts does: its advert's text is asked for, as another try would end the same
        for reason in (ConnectionResetError(104, "Connection reset by peer"), TimeoutError("handshake timed out")):
            for known, refused in ((False, web.Refusal.NO_RULES), (True, web.Refusal.NO_ANSWER)):
                web._robots.clear()
                if known:
                    web._robots["https://wall.example"] = (None, 0.0)
                with (
                    self.subTest(reason, known=known),
                    FakeNet({"wall.example": [PUBLIC]}, {}) as net,
                    mock.patch.object(ssl.SSLContext, "wrap_socket", side_effect=reason),
                ):
                    self.assertEqual(web.fetch("https://wall.example/x").refused, refused)
                    self.assertEqual(net.connected, [PUBLIC])
                    self.assertTrue(connections.got_through("https://wall.example/x"))

    def test_a_link_that_redirects_to_a_site_that_is_gone_is_unreached_and_not_a_robots_refusal(self) -> None:
        web._robots["http://jobs.example"] = (None, 0.0)
        pages = {"jobs.example/1": page("", 302, Location="http://gone.example/1")}
        with FakeNet({"jobs.example": [PUBLIC], "gone.example": None}, pages):
            self.assertEqual(web.fetch("http://jobs.example/1").refused, web.Refusal.UNREACHED)

    def test_a_redirect_to_a_site_that_is_busy_or_closed_for_now_can_be_tried_again(self) -> None:
        pages = {
            "jobs.example/1": page("", 302, Location="http://busy.example/1"),
            "busy.example/robots.txt": page("", 503),
        }
        for known, refused in ((False, web.Refusal.NO_RULES), (True, web.Refusal.BUSY)):
            web._robots.clear()
            web._robots["http://jobs.example"] = (None, 0.0)
            if known:  # its robots.txt was read, and then it asked to be left alone
                web._robots["http://busy.example"] = (None, 0.0)
                pace._left["busy.example"] = time.monotonic()
            with (
                self.subTest(refused),
                FakeNet({"jobs.example": [PUBLIC], "busy.example": [PUBLIC]}, pages),
                mock.patch.object(saved_files, "load_state", return_value={}),
            ):
                self.assertEqual(web.fetch("http://jobs.example/1").refused, refused)
                self.assertIn(refused, web.FOR_NOW)

    def test_a_robots_txt_that_redirects_to_a_site_that_is_gone_was_reached_itself(self) -> None:
        pages = {"moved.example/robots.txt": page("", 302, Location="http://gone.example/robots.txt")}
        with FakeNet({"moved.example": [PUBLIC], "gone.example": None}, pages):
            self.assertEqual(web.fetch("http://moved.example/1").refused, web.Refusal.NO_RULES)

    def test_a_site_known_from_before_is_unreached_too_when_this_computer_is_offline(self) -> None:
        web._robots["http://jobs.example"] = (None, 0.0)  # its robots.txt was read earlier today
        with FakeNet({"jobs.example": []}, {}):
            self.assertEqual(web.fetch("http://jobs.example/1").refused, web.Refusal.UNREACHED)

    def test_a_site_that_answers_badly_was_reached(self) -> None:
        for wrong in (ssl.SSLCertVerificationError("certificate has expired"), "asked for fewer requests"):
            with mock.patch.object(web.OPENER, "open", side_effect=urllib.error.URLError(wrong)):
                web._robots["http://jobs.example"] = (None, 0.0)
                self.assertEqual(web.fetch("http://jobs.example/1").refused, web.Refusal.NO_ANSWER)
                web._robots.clear()
                self.assertEqual(web.fetch("http://jobs.example/1").refused, web.Refusal.NO_RULES)

    def test_a_redirect_to_a_never_read_site_is_refused(self) -> None:
        names = {"jobs.example": [PUBLIC], "www.linkedin.com": [PUBLIC]}
        pages = {
            "jobs.example/": page("", 302, Location="https://www.linkedin.com/jobs/view/1"),
            "www.linkedin.com/jobs/view/1": page("advert"),
        }
        with FakeNet(names, pages) as net:
            self.assertEqual(web.fetch("http://jobs.example/").refused, web.Refusal.NO_ANSWER)
        self.assertEqual(net.connected, [PUBLIC])  # the first request only

    def test_a_redirect_is_held_to_the_robots_txt_and_the_pace_of_where_it_leads(self) -> None:
        names = {"jobs.example": [PUBLIC], "www.apply.example": [PUBLIC]}
        for rule, refused in (("Disallow: /private", web.Refusal.NONE), ("Disallow: /", web.Refusal.ROBOTS)):
            web._robots.pop("http://www.apply.example", None)
            pace._next_slot.clear()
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
                    found = web.fetch("http://jobs.example/")
                there = web.Fetched("advert", url="http://www.apply.example/1")  # where the redirect led
                self.assertEqual(found, web.Fetched(None, refused) if refused else there)
                self.assertEqual(len(net.connected), 2 if refused else 3)  # the first, robots.txt, and the page
                self.assertEqual("www.apply.example" in pace._next_slot, not refused)

    def test_a_redirect_on_the_same_site_to_a_path_it_disallows_is_refused(self) -> None:
        rules = robots.Robots("User-agent: *\nDisallow: /apply", "rolecrawl")
        web._robots["http://jobs.example"] = (rules, 0.0)
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("", 302, Location="/apply/1")}) as net:
            self.assertEqual(web.fetch("http://jobs.example/").refused, web.Refusal.ROBOTS)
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
            self.assertEqual(web.fetch("http://new.example/").refused, web.Refusal.NO_RULES)
        self.assertEqual(net.connected, [PUBLIC])

    def test_a_redirected_robots_txt_and_a_documented_api_are_followed_without_asking(self) -> None:
        rules = robots.Robots("User-agent: *\nDisallow: /", "rolecrawl")
        web._robots["http://www.example"] = (rules, 0.0)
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
        web._robots["http://api.example"] = (None, 0.0)
        with (
            FakeNet(names, pages),
            mock.patch.object(saved_files, "load_state", return_value={}),
            mock.patch.object(saved_files, "update_state"),
            mock.patch.dict(pace.HOSTS, {"documented_apis": api}),
        ):
            self.assertEqual(web.get("http://new.example/jobs"), "jobs")
            self.assertEqual(web.fetch("http://new.example/private").refused, web.Refusal.ROBOTS)
            self.assertEqual(web.get("http://api.example/api"), "list")

    def test_robots_txt_saying_no_is_its_own_reason(self) -> None:
        rules = robots.Robots("User-agent: *\nDisallow: /", "rolecrawl")
        web._robots["http://jobs.example"] = (rules, 0.0)
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page()}) as net:
            self.assertEqual(web.fetch("http://jobs.example/").refused, web.Refusal.ROBOTS)
        self.assertEqual(net.connected, [])

    def test_an_error_status_and_a_scheme_other_than_http_have_their_own_reasons(self) -> None:
        with FakeNet({"jobs.example": [PUBLIC]}, {}):
            self.assertEqual(web.fetch("http://jobs.example/gone").refused, web.Refusal.GONE)
        self.assertEqual(web.fetch("ftp://jobs.example/").refused, web.Refusal.NOT_WEB)

    def test_a_page_that_answers_has_its_body_and_no_reason(self) -> None:
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("advert")}):
            self.assertEqual(web.fetch("http://jobs.example/"), web.Fetched("advert", url="http://jobs.example/"))
            self.assertEqual(web.get("http://jobs.example/"), "advert")


class RobotsCache(unittest.TestCase):
    def test_robots_txt_is_fetched_without_the_lock_and_merged_with_the_file_as_it_is_now(self) -> None:
        own_state_folder(self)
        held: list[bool] = []

        def fetch(*_args: object, **_kwargs: object) -> object:
            held.append(saved_files.holding_lock())
            # Another process caches another site meanwhile, as a run and an add both may.
            saved_files.update_state(
                "robots.json", lambda now: now | {"https://other.example": {"fetched": time.time()}}, {}
            )
            page = mock.MagicMock(status=200)
            page.read1.side_effect = [b"User-agent: *\nDisallow: /private\n", b""]
            page.__enter__.return_value = page
            return page

        forget_sites()
        self.addCleanup(forget_sites)
        with mock.patch.object(web.OPENER, "open", side_effect=fetch):
            self.assertFalse(web.allowed("https://site.example/private/x"))
        self.assertEqual(held, [False])
        self.assertEqual(
            sorted(saved_files.load_state("robots.json", {})), ["https://other.example", "https://site.example"]
        )

    def test_what_was_read_is_saved_now_and_then_and_at_the_end_and_a_copy_over_30_days_old_goes(self) -> None:
        own_state_folder(self)
        forget_sites()
        self.addCleanup(forget_sites)
        now = time.time()
        old = {
            f"https://{days}.example": {"text": "", "status": 404, "fetched": now - days * 86400} for days in (29, 31)
        }
        saved_files.save_state("robots.json", {})
        saved_files.update_state("robots.json", lambda _: old, {})

        def saved() -> list[str]:
            return sorted(o.removeprefix("https://") for o in saved_files.load_state("robots.json", {}))

        for n in range(3):
            web._keep_robots(f"https://new{n}.example", {"text": "", "status": 404, "fetched": now})
        self.assertEqual(saved(), ["29.example", "new0.example"])  # one save for the three, within ten seconds
        web.save_robots()
        self.assertEqual(saved(), ["29.example", "new0.example", "new1.example", "new2.example"])


class BusyCaches(unittest.TestCase):
    def test_a_busy_lock_leaves_robots_txt_uncached_and_the_rules_still_apply(self) -> None:
        own_state_folder(self)
        page = mock.MagicMock(status=200)
        page.read1.side_effect = [b"User-agent: *\nDisallow: /private\n", b""]
        page.__enter__.return_value = page
        forget_sites()
        self.addCleanup(forget_sites)
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(web.OPENER, "open", return_value=page))
            stack.enter_context(mock.patch.object(saved_files, "update_state", side_effect=saved_files.busy()))
            stack.enter_context(self.assertLogs("rolecrawl.common", "WARNING"))
            self.assertFalse(web.allowed("https://site.example/private/x"))
            self.assertTrue(web.allowed("https://site.example/jobs"))
