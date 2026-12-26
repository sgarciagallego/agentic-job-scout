"""Tests for connections.py: only public addresses are connected to, and a body too long or too slow is no answer."""

from __future__ import annotations

import http.client
import http.server
import io
import ipaddress
import json
import socket
import ssl
import threading
import tracemalloc
import unittest
import urllib.error
import urllib.request
from typing import Any
from unittest import mock

from rolecrawl import connections, files, pace, robots, web

from .support import PUBLIC, Clock, FakeNet, LocalServer, answer, forget_sites, own_state_folder, page

SMALL_LIMIT = 16 * 1024  # MAX_BODY in these tests, so none of them holds more than a few hundred kilobytes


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


class PublicAddressesOnly(unittest.TestCase):
    """Every read of another site connects only to public addresses, over http or https (decision 0008)."""

    def setUp(self) -> None:
        forget_sites()
        self.addCleanup(forget_sites)
        self.addCleanup(pace._next_slot.clear)
        for origin in ("http://jobs.example", "https://jobs.example", "http://inside.example", "http://hops.example"):
            web._robots[origin] = (None, 0.0)
        for module in (connections, web):  # each refusal logs a warning
            self.enterContext(mock.patch.object(module._log, "disabled", True))

    def test_a_fetch_to_a_private_loopback_or_special_address_is_refused(self) -> None:
        for kind, addresses in NOT_PUBLIC.items():
            for ip in addresses:
                with self.subTest(kind=kind, ip=ip), FakeNet({"jobs.example": [ip]}, {"jobs.example/": page()}) as net:
                    self.assertIsNone(web.get("http://jobs.example/"))
                    self.assertEqual(net.connected, [])
                    self.assertFalse(connections.is_public(ip))

    def test_an_address_of_this_computer_or_of_its_ipv6_network_is_refused_and_its_neighbours_are_read(self) -> None:
        own = ("81.2.69.10", "2a02:c7f:1:1::20")
        at_home = ("81.2.69.10", "::ffff:81.2.69.10", "2a02:c7f:1:1::20", "2a02:c7f:1:1:ffff::1")
        # The same provider gives these to somebody else.
        for ip in (*at_home, "81.2.69.11", "::ffff:81.2.69.11", "2a02:c7f:1:2::20"):
            with self.subTest(ip), FakeNet({"jobs.example": [ip]}, {"jobs.example/": page("advert")}) as net:
                net.own = own
                refused = web.fetch("http://jobs.example/").refused
                self.assertEqual(refused, web.Refusal.NOT_PUBLIC if ip in at_home else web.Refusal.NONE)
                self.assertEqual(net.connected, [] if ip in at_home else [ip])

    def test_a_site_with_an_ipv6_address_too_is_read_by_a_computer_that_has_none(self) -> None:
        names = {"jobs.example": [PUBLIC, "2606:2800:21f:cb07::1"]}
        with FakeNet(names, {"jobs.example/": page("advert")}) as net:
            net.own = ("192.168.1.20", None)
            self.assertEqual(web.get("http://jobs.example/"), "advert")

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
            web._robots[f"http://{host}"] = (None, 0.0)
            with self.subTest(url=url), FakeNet({}, {f"{host}/": page()}) as net:
                self.assertIsNone(web.get(url))
                self.assertEqual(net.connected, [])

    def test_a_public_address_is_read_as_before(self) -> None:
        for ip in (PUBLIC, "2606:2800:21f:cb07:6820:80da:af6b:8b2c"):
            with self.subTest(ip=ip), FakeNet({"jobs.example": [ip]}, {"jobs.example/": page("advert")}) as net:
                self.assertEqual(web.get("http://jobs.example/"), "advert")
                self.assertEqual(net.connected, [ip])

    def test_a_name_with_one_public_and_one_private_address_is_refused(self) -> None:
        with FakeNet({"jobs.example": [PUBLIC, "192.168.1.1"]}, {"jobs.example/": page()}) as net:
            self.assertIsNone(web.get("http://jobs.example/"))
        self.assertEqual(net.connected, [])

    def test_a_name_that_answers_differently_the_second_time_still_reaches_the_checked_address(self) -> None:
        rebinding = {"jobs.example": [[PUBLIC], ["127.0.0.1"]]}  # public when checked, loopback after
        with FakeNet(rebinding, {"jobs.example/": page("advert")}) as net:
            self.assertEqual(web.get("http://jobs.example/"), "advert")
        self.assertEqual(net.connected, [PUBLIC])
        self.assertEqual(net.looked_up, ["jobs.example"])  # looked up once, so nothing can answer again

    def test_a_redirect_to_a_private_address_is_refused(self) -> None:
        names = {"jobs.example": [PUBLIC], "inside.example": ["192.168.1.1"]}
        for target in ("http://inside.example/admin", "http://127.0.0.1/", "http://[::ffff:10.0.0.1]/"):
            pages = {"jobs.example/": page("", 302, Location=target), "inside.example/admin": page("router")}
            with self.subTest(target=target), FakeNet(names, pages) as net:
                self.assertIsNone(web.get("http://jobs.example/"))
                self.assertEqual(net.connected, [PUBLIC])

    def test_a_port_that_browsers_refuse_is_never_connected_to(self) -> None:
        refused = (0, 22, 25, 6667, 10080, 65536 + 22, 65536 + 8080)
        for port, reached in (*((port, False) for port in refused), (8080, True), (8443, True), (65535, True)):
            site = f"jobs.example:{port}"
            web._robots[f"http://{site}"] = (None, 0.0)
            pages = {"jobs.example/": page("", 302, Location=f"http://{site}/next"), f"{site}/next": page("next")}
            for url, connected in ((f"http://{site}/next", [PUBLIC]), ("http://jobs.example/", [PUBLIC, PUBLIC])):
                with self.subTest(url, port=port), FakeNet({"jobs.example": [PUBLIC]}, pages) as net:
                    found = web.fetch(url)
                    self.assertEqual(found.body, "next" if reached else None)
                    self.assertNotEqual(found.refused, web.Refusal.NOT_PUBLIC)  # it is the port, not the address
                    self.assertEqual(net.connected, connected if reached else connected[1:])

    def test_an_answer_with_another_port_and_a_host_that_names_a_network_card_are_never_connected_to(self) -> None:
        for host, port in (("jobs.example", 22), ("2606:2800:21f:cb07::1%2", 80)):
            to = (socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLIC, port))
            with self.subTest(host), FakeNet({}, {}) as net, mock.patch("socket.getaddrinfo", return_value=[to]):
                self.assertRaises(connections.NotPublicError, connections.connect_public, (host, 80))
                self.assertEqual(net.ports, [])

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
                self.assertIsNone(web.get("http://jobs.example/"))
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
                web._WebRedirects().redirect_request(asked, io.BytesIO(), 302, "Found", headers, target)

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
            self.assertEqual(web.get("http://hops.example/0"), "the end")
        with FakeNet({"hops.example": [PUBLIC]}, chain(6)) as net:
            self.assertIsNone(web.get("http://hops.example/0"))
        self.assertEqual(len(net.connected), 6)  # the first request and five redirects, never the sixth

    def test_a_redirects_own_body_is_never_read_in_full(self) -> None:
        pages = {"jobs.example/": page("", 302, Location="/next"), "jobs.example/next": page("x")}
        with mock.patch.object(connections, "MAX_BODY", SMALL_LIMIT), FakeNet({"jobs.example": [PUBLIC]}, pages) as net:
            net.endless = True  # every answer sends padding for as long as it is read
            self.assertIsNone(web.get("http://jobs.example/"))  # the page after it is too large
        self.assertLess(net.streams[0].served, 64 * 1024)  # the redirect's own body: its buffered head only
        self.assertLessEqual(net.streams[1].served, SMALL_LIMIT + connections.READ_CHUNK + 64 * 1024)

    def test_a_proxy_in_the_environment_is_not_used(self) -> None:
        proxies = {"http_proxy": "http://10.0.0.9:3128", "https_proxy": "http://10.0.0.9:3128", "no_proxy": ""}
        with (
            mock.patch.dict("os.environ", proxies),
            FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("advert")}) as net,
        ):
            self.assertEqual(web.get("http://jobs.example/"), "advert")
            # Made here, as Python leaves a ProxyHandler out while no proxy is set
            made = connections.guarded_opener(connections._NoRedirects())
        self.assertEqual(net.connected, [PUBLIC])
        kinds = (
            urllib.request.ProxyHandler,
            urllib.request.FTPHandler,
            urllib.request.FileHandler,
            urllib.request.DataHandler,
        )
        for opener in (web.OPENER, connections.NO_REDIRECT_OPENER, made):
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
            self.assertEqual(web.get("https://jobs.example/"), "advert")
        self.assertEqual(net.connected, [PUBLIC])
        context, name = wrapped[0]
        self.assertEqual(name, "jobs.example")
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_robots_txt_is_read_through_the_guarded_opener(self) -> None:
        web._robots.clear()
        with FakeNet({"inside.example": ["192.168.1.1"]}, {"inside.example/robots.txt": page("")}) as net:
            self.assertIsNone(web.get("http://inside.example/jobs"))  # unreachable robots.txt: nothing allowed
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
            mock.patch.object(web.OPENER, "open") as guarded,
            mock.patch.object(connections.NO_REDIRECT_OPENER, "open") as unredirected,
        ):
            self.assertEqual(web.get("http://192.168.1.5/notify", polite=False), "ok")
        system.assert_called_once()
        guarded.assert_not_called()
        unredirected.assert_not_called()


class GuardedConnections(unittest.TestCase):
    """CPython opens a connection's socket through `_create_connection`, a private name: this pins the guard."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.object(connections._log, "disabled", True))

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
        web._robots.clear()
        web._robots["http://jobs.example"] = (None, 0.0)
        self.addCleanup(web._robots.clear)
        self.enterContext(mock.patch.object(connections._log, "disabled", True))

    def test_a_body_over_the_limit_is_cut_off_and_is_no_answer(self) -> None:
        with (
            mock.patch.object(connections, "MAX_BODY", SMALL_LIMIT),
            FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("x")}) as net,
        ):
            net.endless = True
            self.assertIsNone(web.get("http://jobs.example/"))
        # Read a chunk at a time and stopped within one chunk of the limit (plus the buffered head).
        self.assertLessEqual(net.streams[0].served, SMALL_LIMIT + connections.READ_CHUNK + 64 * 1024)

    def test_a_body_just_over_the_limit_is_no_answer_and_one_at_it_is_read(self) -> None:
        with mock.patch.object(connections, "MAX_BODY", SMALL_LIMIT):
            for size, expected in ((connections.MAX_BODY, True), (connections.MAX_BODY + 1, False)):
                pages = {"jobs.example/": page("x" * size)}
                with self.subTest(size=size), FakeNet({"jobs.example": [PUBLIC]}, pages):
                    self.assertEqual(web.get("http://jobs.example/") is not None, expected)

    def test_a_body_that_comes_a_byte_at_a_time_takes_little_more_memory_than_its_own_size(self) -> None:
        size = 100_000
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("x" * size)}) as net:
            net.drip = lambda: None
            tracemalloc.start()
            self.addCleanup(tracemalloc.stop)
            self.assertIsNotNone(web.get("http://jobs.example/"))
            self.assertLess(tracemalloc.get_traced_memory()[1], 30 * size)  # as a list of pieces it takes 80 times

    def test_a_robots_txt_without_an_end_is_read_to_its_own_limit(self) -> None:
        own_state_folder(self)
        web._robots.clear()
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/robots.txt": page("User-agent: *\n")}) as net:
            net.endless = True
            web.allowed("http://jobs.example/jobs")
        self.assertLessEqual(net.streams[0].served, robots.LIMIT + connections.READ_CHUNK + 64 * 1024)

    def test_the_limits_are_the_ones_that_the_threat_model_gives(self) -> None:
        model = (files.ROOT / "docs" / "development" / "threat-model.md").read_text(encoding="utf-8")
        size = f"at most {connections.READ_CHUNK >> 10} KB at a time, and one over {connections.MAX_BODY >> 20} MB is no answer"
        self.assertIn(size, model)
        self.assertIn(f"An answer that takes over {connections.ANSWER_SECONDS} seconds is none", model)

    def test_a_large_board_under_the_limit_reads_as_before(self) -> None:
        advert = {"title": "Frontend Engineer", "content": "<p>" + "Build accessible interfaces. " * 400 + "</p>"}
        board = {"jobs": [dict(advert, id=n) for n in range(150)]}  # about 2 MB, read in many chunks
        body = json.dumps(board)
        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/jobs": (200, {}, body.encode())}):
            self.assertEqual(web.get_json("http://jobs.example/jobs"), board)


class SlowAnswers(unittest.TestCase):
    """A site that sends its answer a little at a time is given up on, so it never holds a run."""

    def setUp(self) -> None:
        own_state_folder(self)
        forget_sites()
        self.addCleanup(forget_sites)

    def test_an_answer_that_drips_in_is_given_up_on_after_two_minutes(self) -> None:
        for slow, answered in ((1.0, False), (0.01, True)):  # seconds a byte: 500 bytes in 500 seconds, or in 5
            web._robots["http://jobs.example"] = (None, 0.0)
            clock = Clock()
            with (
                self.subTest(slow=slow),
                FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/apply/jane": page("x" * 500)}) as net,
                mock.patch("time.monotonic", side_effect=lambda: clock.now),  # noqa: B023 - used at once
                self.assertLogs("rolecrawl.connections", "WARNING") as logged,
            ):
                connections._log.warning("nothing else")  # assertLogs fails when nothing is logged
                net.drip = lambda: clock.sleep(slow)  # noqa: B023 - used at once
                self.assertEqual(web.get("http://jobs.example/apply/jane") is not None, answered)
                self.assertLess(clock.now - 1000, 125)
            said = [r.getMessage() for r in logged.records[1:]]
            self.assertEqual(
                said, [] if answered else ["Stopped reading jobs.example: its answer took over 120 seconds"]
            )

    def test_each_read_has_a_limit_of_its_own_on_every_connection(self) -> None:
        from rolecrawl import direct

        with FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("advert")}) as net:
            self.assertEqual(web.get("http://jobs.example/"), "advert")
            self.assertEqual(direct.status("http://jobs.example/"), 200)
        # Seconds to connect and to read, for robots.txt, the page and the status check.
        self.assertEqual(net.limits, [10, 10, 15, 15, 15, 15])

    def test_an_answer_whose_headers_drip_in_is_given_up_on_as_soon(self) -> None:
        web._robots["http://jobs.example"] = (None, 0.0)
        clock = Clock()
        with (
            FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/": page("advert", Padding="x" * 500)}) as net,
            mock.patch("time.monotonic", side_effect=lambda: clock.now),
            self.assertLogs("rolecrawl.connections", "WARNING") as logged,
        ):
            net.drip, net.drips_headers = lambda: clock.sleep(1), True
            self.assertIsNone(web.get("http://jobs.example/"))
        self.assertLess(clock.now - 1000, 125)
        said = [r.getMessage() for r in logged.records]
        self.assertEqual(said, ["Stopped reading jobs.example: its answer took over 120 seconds"])

    def test_all_the_addresses_of_a_name_that_never_answer_share_one_limit(self) -> None:
        web._robots["http://jobs.example"] = (None, 0.0)
        clock = Clock()
        with (
            FakeNet({"jobs.example": [f"93.184.216.{n}" for n in range(1, 41)]}, {}) as net,
            mock.patch("time.monotonic", side_effect=lambda: clock.now),
            mock.patch.object(connections._log, "disabled", True),
        ):
            net.silent = clock.sleep
            self.assertEqual(web.fetch("http://jobs.example/").refused, web.Refusal.UNREACHED)
        self.assertLess(clock.now - 1000, 125)

    def test_a_page_and_the_redirects_to_it_share_one_limit_and_the_pauses_between_them_take_none(self) -> None:
        clock = Clock()

        def pause(_: str) -> bool:
            clock.sleep(100)
            return True

        for redirects, answered in ((1, True), (3, False)):  # each answer takes about 50 seconds
            web._robots["http://jobs.example"] = (None, 0.0)
            pages = {f"jobs.example/{n}": page("", 302, Location=f"/{n + 1}") for n in range(redirects)}
            pages[f"jobs.example/{redirects}"] = page("the end")
            with (
                self.subTest(redirects=redirects),
                FakeNet({"jobs.example": [PUBLIC]}, pages) as net,
                mock.patch("time.monotonic", side_effect=lambda: clock.now),
                mock.patch.object(web, "wait_turn", side_effect=pause),
                mock.patch.object(connections._log, "disabled", True),
            ):
                net.drip, net.drips_headers = lambda: clock.sleep(0.9), True
                self.assertEqual(web.get("http://jobs.example/0"), "the end" if answered else None)

    def test_the_try_after_too_many_requests_has_a_limit_of_its_own(self) -> None:
        web._robots["http://jobs.example"] = (None, 0.0)
        clock = Clock()
        pages = {"jobs.example/": page("", 429, **{"Retry-After": "5"})}

        def wait(seconds: float) -> None:
            clock.sleep(seconds)
            pages["jobs.example/"] = page("advert")

        with (
            FakeNet({"jobs.example": [PUBLIC]}, pages) as net,
            mock.patch("time.monotonic", side_effect=lambda: clock.now),
            mock.patch("time.sleep", side_effect=wait),
        ):
            net.drip, net.drips_headers = lambda: clock.sleep(1.4), True  # nearly all of the 120 seconds
            self.assertEqual(web.get("http://jobs.example/"), "advert")

    def test_a_robots_txt_that_drips_in_closes_the_site_for_the_run(self) -> None:
        clock = Clock()
        rules = page("User-agent: *\nAllow: /\n" + "# padding\n" * 50)
        with (
            FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/robots.txt": rules}) as net,
            mock.patch("time.monotonic", side_effect=lambda: clock.now),
            mock.patch.object(connections._log, "disabled", True),
        ):
            net.drip = lambda: clock.sleep(1)
            self.assertFalse(web.allowed("http://jobs.example/jobs"))
        self.assertLess(clock.now - 1000, 125)


class RealSockets(unittest.TestCase):
    """The limit sits below http.client's buffer, where only a real socket shows that this Python reads through it."""

    def test_an_answer_is_read_whole_and_one_that_is_cut_short_is_none(self) -> None:
        own_state_folder(self)
        forget_sites()
        self.addCleanup(forget_sites)
        answers = {
            "/plain": b"Content-Length: 6\r\n\r\nadvert",
            "/chunked": b"Transfer-Encoding: chunked\r\n\r\n3\r\nadv\r\n3\r\nert\r\n0\r\n\r\n",
            "/until-the-end": b"\r\nadvert",
            "/cut-short": b"Content-Length: 600\r\n\r\nadvert",
            "/chunked-and-cut-short": b"Transfer-Encoding: chunked\r\n\r\n3\r\nadv\r\n",
        }

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.wfile.write(b"HTTP/1.1 200 OK\r\nConnection: close\r\n" + answers[self.path])

            def log_message(self, *_args: Any) -> None:
                pass

        server = LocalServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        site = f"http://127.0.0.1:{server.server_port}"
        web._robots[site] = (None, 0.0)
        steps, step = [], connections.Limit.step

        def counted(limit: connections.Limit, sock: Any, host: str, do: Any, *args: Any) -> Any:
            steps.append(do)
            return step(limit, sock, host, do, *args)

        with (
            mock.patch.object(connections, "is_public", return_value=True),
            mock.patch.object(connections, "is_at_home", return_value=False),
            mock.patch.object(connections.Limit, "step", counted),
            mock.patch("time.sleep"),
        ):
            for path in answers:
                steps.clear()
                with self.subTest(path):
                    self.assertEqual(web.get(site + path), None if "cut-short" in path else "advert")
                    self.assertGreaterEqual(len(steps), 2)  # connecting, and each read


class RefusalLog(unittest.TestCase):
    """A refusal is logged by host alone: an address's path or query can hold something personal."""

    def setUp(self) -> None:
        web._robots.clear()
        web._robots["http://jobs.example"] = (None, 0.0)
        self.addCleanup(web._robots.clear)

    def test_a_refused_address_is_logged_by_its_host_without_its_path(self) -> None:
        url = "http://jobs.example/apply/jane-doe?email=jane%40example.org"
        with (
            FakeNet({"jobs.example": ["192.168.1.1"]}, {}),
            self.assertLogs("rolecrawl.connections", "WARNING") as logged,
        ):
            self.assertIsNone(web.get(url))
        self.assertEqual(
            [r.getMessage() for r in logged.records],
            ["Refused to connect to jobs.example: its address is not public, or is on your own network"],
        )

    def test_a_body_cut_off_is_logged_by_its_host_without_its_path(self) -> None:
        with (
            mock.patch.object(connections, "MAX_BODY", 1024 * 1024),
            FakeNet({"jobs.example": [PUBLIC]}, {"jobs.example/apply/jane-doe": page("x" * (1024 * 1024 + 1))}),
            self.assertLogs("rolecrawl.connections", "WARNING") as logged,
        ):
            self.assertIsNone(web.get("http://jobs.example/apply/jane-doe"))
        self.assertEqual(
            logged.output, ["WARNING:rolecrawl.connections:Stopped reading jobs.example: its answer is over 1 MB"]
        )
