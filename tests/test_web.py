"""Tests for how the pipeline reads other websites: who it says it is, robots.txt, pacing and rate limits."""

from __future__ import annotations

import io
import time
import unittest
import urllib.error
from typing import Any
from unittest import mock

from rolecrawl import common


def answer(body: str = "ok", status: int = 200) -> Any:
    resp = mock.MagicMock()
    resp.__enter__.return_value = resp
    resp.read.return_value = body.encode()
    resp.status = status
    return resp


class Robots(unittest.TestCase):
    def setUp(self) -> None:
        common._robots.clear()
        common._next_slot.clear()
        self.addCleanup(common._robots.clear)

    def robots(self, text: str = "", status: int = 200) -> Any:
        def opener(req: Any, **_: Any) -> Any:
            if req.full_url.endswith("/robots.txt"):
                if status >= 400:
                    raise urllib.error.HTTPError(req.full_url, status, "x", {}, io.BytesIO())  # type: ignore[arg-type]
                return answer(text)
            self.fetched.append(req)
            return answer("page")

        self.fetched: list[Any] = []
        return mock.patch("urllib.request.urlopen", side_effect=opener)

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

    def test_your_own_addresses_skip_robots_and_pacing(self) -> None:
        with self.robots("User-agent: *\nDisallow: /\n"):
            self.assertEqual(common.get("https://hooks.example/notify", polite=False), "page")

    def test_requests_to_one_site_are_spaced_by_its_crawl_delay(self) -> None:
        with self.robots("User-agent: *\nCrawl-delay: 1\n"), mock.patch("time.sleep") as slept:
            common.get("https://slow.example/a")
            common.get("https://slow.example/b")
        self.assertGreaterEqual(slept.call_args.args[0], 0.9)


class RateLimits(unittest.TestCase):
    def setUp(self) -> None:
        common._robots.clear()
        common._robots["https://busy.example"] = (None, 0.0)
        self.addCleanup(common._robots.clear)

    def busy(self, wait: str) -> urllib.error.HTTPError:
        return urllib.error.HTTPError("https://busy.example/x", 429, "Too Many Requests", {"Retry-After": wait}, None)  # type: ignore[arg-type]

    def test_too_many_requests_waits_as_asked_once_then_tries_again(self) -> None:
        calls = [self.busy("2"), answer("page")]
        with mock.patch("urllib.request.urlopen", side_effect=calls), mock.patch("time.sleep") as slept:
            self.assertEqual(common.get("https://busy.example/x"), "page")
        self.assertIn(mock.call(2), slept.call_args_list)

    def test_a_retry_after_of_zero_asks_again_at_once(self) -> None:
        calls = [self.busy("0"), answer("page")]
        with mock.patch("urllib.request.urlopen", side_effect=calls), mock.patch("time.sleep") as slept:
            self.assertEqual(common.get("https://busy.example/x"), "page")
        self.assertIn(mock.call(0), slept.call_args_list)

    def test_a_long_wait_or_a_second_refusal_leaves_the_site_for_next_time(self) -> None:
        with mock.patch("urllib.request.urlopen", side_effect=[self.busy("600")]), mock.patch("time.sleep"):
            self.assertIsNone(common.get("https://busy.example/x"))
        with (
            mock.patch("urllib.request.urlopen", side_effect=[self.busy("1"), self.busy("1")]),
            mock.patch("time.sleep"),
        ):
            self.assertIsNone(common.get("https://busy.example/x"))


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
            saved["feeds.json"] = {"read": time.time() - 7 * 3600}
            self.assertTrue(collect.feeds_due())
