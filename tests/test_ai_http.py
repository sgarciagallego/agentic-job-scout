"""Tests for ai_http.py: the one way to an AI over a network, against a server on this computer."""

from __future__ import annotations

import dataclasses
import http.client
import json
import socket
import ssl
import threading
import time
import unittest
import urllib.request
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from typing import Any
from unittest import mock

from rolecrawl import ai, ai_http

from .support import Replay, Reply, closed_port, replaying

ROW = ai.Provider(name="a", label="An AI", adapter="ai_responses", billed=True, keys=("OPENAI_API_KEY",))
KEY = "zqkey-7f3a9c0e5b1d-never-shown"
QUESTION = ai.Ask(rules="rules", prompt="the prompt", model="m", timeout=20)
LIMIT: ai.Signs = ((ai.Fault.NO_CREDIT, 402, ("no_credit",)), (ai.Fault.LIMIT, 429, ()))
OK = Reply({"ok": True})
USED = ai.Usage(model="m", sent=10, written=5)
KEEP_ALIVE = ai_http.keep_alive


def read(found: dict[str, Any]) -> ai.Answer:
    if "failed" in found:
        raise ai.Failed(ai.Fault.BROKEN, found["failed"], USED)
    return ai.Answer(text=json.dumps(found), usage=None if "no usage" in found else USED)


def send(
    replay: Replay, body: dict[str, Any] | None = None, *, key: str = KEY, question: ai.Ask = QUESTION, **row: Any
) -> ai.Answer:
    def refused(said: ai_http.Refusal) -> ai.Failed:
        return ai.Failed(said.fault(LIMIT), str(said))

    with mock.patch.dict("os.environ", {"OPENAI_API_KEY": key}):
        at = dataclasses.replace(ROW, **{"url": replay.url, **row})
        return ai_http.send(at, "/ask", {"q": 1} if body is None else body, question, refused, read)


class OneRequest(unittest.TestCase):
    def failed(self, *replies: Reply, **more: Any) -> tuple[ai.Failed, Replay]:
        with replaying(*replies) as replay, self.assertRaises(ai.Failed) as failed:
            send(replay, **more)
        return failed.exception, replay

    def test_a_redirect_carries_the_key_to_no_other_address(self) -> None:
        for status in (301, 302, 303, 307, 308):
            with self.subTest(status), replaying(OK) as other:
                away = Reply(b"", status, {"Location": f"{other.url}/ask"})
                failed, first = self.failed(away)
                self.assertIs(failed.fault, ai.Fault.BLOCKED)
                self.assertEqual((len(first.asked), len(other.asked)), (1, 0))
                self.assertIn("redirect to 127.0.0.1", failed.detail)

    def test_a_redirect_to_no_address_at_all_is_a_redirect_all_the_same(self) -> None:
        for where in ("http://[", "", "/v2/ask"):
            with self.subTest(where):
                failed, _ = self.failed(Reply(b"", 302, {"Location": where}))
                self.assertIs(failed.fault, ai.Fault.BLOCKED)
                self.assertIn("redirect to another address", failed.detail)

    def test_a_redirect_of_your_own_server_names_the_setting(self) -> None:
        failed, _ = self.failed(Reply(b"", 308, {"Location": "https://example.com/v1"}), own_server=True)
        self.assertIn("in ai_url", failed.detail)

    def test_nothing_is_sent_while_calls_are_switched_off(self) -> None:
        off = mock.patch.dict("os.environ", {"ROLECRAWL_NO_AI": "1"})
        with replaying(OK) as replay, off, self.assertRaises(ai.Failed) as failed:
            send(replay)
        self.assertIs(failed.exception.fault, ai.Fault.OFF)
        self.assertEqual(replay.asked, [])

    def test_nothing_is_sent_without_a_key(self) -> None:
        failed, replay = self.failed(OK, key="")
        self.assertEqual((failed.fault, replay.asked), (ai.Fault.NO_KEY, []))

    def test_a_key_no_header_can_hold_is_refused_and_not_shown(self) -> None:
        for key in (f"{KEY}\nX-Other: 1", f"{KEY} ", "zqkey-\u201cnever-shown\u201d"):
            with self.subTest(key):
                failed, replay = self.failed(OK, key=key)
                self.assertIs(failed.fault, ai.Fault.BLOCKED)
                self.assertNotIn("zqkey", failed.detail)
                self.assertEqual(replay.asked, [])

    def test_blank_lines_before_the_answer_are_no_part_of_it(self) -> None:
        with replaying(Reply(b'\n\n\n{"ok": true}')) as replay:
            self.assertEqual(send(replay).text, '{"ok": true}')

    # An answer without a length, one that never gets past its headers, and one that is far from its length.
    DRIPS = (Reply(drip=0.05), Reply(headers_drip=0.05), Reply(drip=0.05, headers={"Content-Length": "99999"}))

    def test_the_time_is_over_when_it_is_over_whatever_still_arrives(self) -> None:
        for drip in self.DRIPS:
            with self.subTest(drip), self.assertLogs(level="WARNING"):
                began = time.monotonic()
                failed, replay = self.failed(drip, question=dataclasses.replace(QUESTION, timeout=0.4))
                self.assertIs(failed.fault, ai.Fault.SLOW)
                self.assertLess(time.monotonic() - began, 5)  # the drip would never end, and the computer is busy
                self.assertEqual(len(replay.asked), 1)

    def test_an_answer_cut_off_for_time_is_slow_even_when_the_clock_is_behind(self) -> None:
        for drip in self.DRIPS:
            stopped = mock.patch("time.monotonic", return_value=100.0)
            with self.subTest(drip), stopped, self.assertLogs(level="WARNING"):
                failed, _ = self.failed(drip, question=dataclasses.replace(QUESTION, timeout=0.4))
                self.assertIs(failed.fault, ai.Fault.SLOW)

    def test_an_answer_given_before_the_question_was_read_is_read_all_the_same(self) -> None:
        send_part = http.client.HTTPConnection.send

        def cut_off(conn: http.client.HTTPConnection, data: Any) -> None:
            if data == b'{"q": 1}':
                raise BrokenPipeError
            send_part(conn, data)

        with mock.patch.object(http.client.HTTPConnection, "send", cut_off):
            failed, _ = self.failed(Reply({"error": {"code": "no_credit"}}, 402, early=True))
        self.assertIs(failed.fault, ai.Fault.NO_CREDIT)

    def test_a_long_silence_does_not_cost_the_connection(self) -> None:
        kept = []

        def keep_alive(sock: socket.socket) -> None:
            KEEP_ALIVE(sock)
            kept.append(sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE))

        with replaying(OK) as replay, mock.patch.object(ai_http, "keep_alive", keep_alive):
            send(replay)
        self.assertEqual([bool(value) for value in kept], [True])

    def test_nothing_waits_for_the_time_to_be_over_once_the_answer_is_here(self) -> None:
        with replaying(OK) as replay:
            send(replay)
        self.assertEqual(
            [t for t in threading.enumerate() if isinstance(t, threading.Timer) and not t.finished.is_set()], []
        )

    def test_an_answer_without_end_is_not_read_to_the_end(self) -> None:
        with mock.patch.object(ai_http, "MOST", 1000), self.assertLogs(level="WARNING"):
            failed, _ = self.failed(Reply({"text": "x" * 5000}))
        self.assertIs(failed.fault, ai.Fault.UNREADABLE)

    def test_a_certificate_that_cannot_be_checked_says_what_to_do(self) -> None:
        with (
            replaying() as replay,
            mock.patch.object(http.client.HTTPConnection, "connect", side_effect=ssl.SSLCertVerificationError("bad")),
            self.assertRaises(ai.Failed) as failed,
        ):
            send(replay)
        self.assertIs(failed.exception.fault, ai.Fault.BLOCKED)
        self.assertIn("SSL_CERT_FILE", failed.exception.detail)
        self.assertEqual(replay.waits, [])


class AnotherTry(unittest.TestCase):
    def test_a_limit_is_waited_for_as_long_as_the_ai_asks(self) -> None:
        soon = format_datetime(datetime.now(UTC) + timedelta(seconds=60), usegmt=True)
        for headers, least, most in (
            ({"Retry-After": "7"}, 7, 9),
            ({"Retry-After-Ms": "1500", "Retry-After": "2"}, 1.5, 2),
            ({"Retry-After": soon}, 40, 75),
            ({"Retry-After": "soon"}, 2, 3),
            ({}, 2, 3),
        ):
            question = dataclasses.replace(QUESTION, timeout=100)
            with self.subTest(headers), replaying(Reply({}, 429, headers), OK) as replay:
                self.assertEqual(send(replay, question=question).text, '{"ok": true}')
                [waited] = replay.waits
                self.assertGreaterEqual(waited, least)
                self.assertLessEqual(waited, most)

    def test_a_wait_that_is_too_long_is_a_limit_at_once(self) -> None:
        for headers, timeout in (({"Retry-After": "3600"}, 9000), ({"Retry-After": "30"}, 10)):
            question = dataclasses.replace(QUESTION, timeout=timeout)
            with self.subTest(headers), replaying(Reply({}, 429, headers), OK) as replay:
                with self.assertRaises(ai.Failed) as failed:
                    send(replay, question=question)
                self.assertIs(failed.exception.fault, ai.Fault.LIMIT)
                self.assertEqual((len(replay.asked), replay.waits), (1, []))

    def test_an_ai_that_asks_for_the_same_again_gets_it(self) -> None:
        for status in (408, 409, 503, 529):
            with self.subTest(status), self.assertNoLogs(level="WARNING"), replaying(Reply({}, status), OK) as replay:
                self.assertEqual(send(replay).usage, USED)

    def test_a_server_that_goes_on_failing_is_asked_four_times_at_most(self) -> None:
        question = dataclasses.replace(QUESTION, timeout=900)
        with replaying(*[Reply({}, 503)] * 9) as replay, self.assertRaises(ai.Failed) as failed:
            send(replay, question=question)
        self.assertIs(failed.exception.fault, ai.Fault.OVERLOADED)
        self.assertEqual((len(replay.asked), len(replay.waits)), (4, 3))

    def test_after_a_fault_of_the_server_a_question_goes_once_more_and_research_does_not(self) -> None:
        for status in (500, 502, 520):
            for searches, times in ((0, 2), (10, 1)):
                question = dataclasses.replace(QUESTION, searches=searches, timeout=900)
                with (
                    self.subTest(status=status, searches=searches),
                    replaying(*[Reply({}, status)] * 4) as replay,
                    self.assertLogs(level="WARNING"),
                    self.assertRaises(ai.Failed) as failed,
                ):
                    send(replay, question=question)
                self.assertEqual(len(replay.asked), times)
                self.assertIs(failed.exception.fault, ai.Fault.OVERLOADED)

    def test_no_try_starts_that_has_too_little_time_left_for_an_answer(self) -> None:
        for asked, times in (("12", 2), ("14", 1)):  # of 20 seconds, of which a third has to be left
            with self.subTest(asked), replaying(Reply({}, 429, {"Retry-After": asked}), Reply({}, 400)) as replay:
                with self.assertRaises(ai.Failed):
                    send(replay)
                self.assertEqual(len(replay.asked), times)

    def test_what_the_ai_said_first_says_more_than_that_the_time_ran_out(self) -> None:
        question = dataclasses.replace(QUESTION, timeout=1)
        with (
            replaying(Reply({"error": "No room."}, 503, {"Retry-After": "0.1"}), Reply(drip=0.05)) as replay,
            self.assertLogs(level="WARNING"),
            self.assertRaises(ai.Failed) as failed,
        ):
            send(replay, question=question)
        self.assertEqual((failed.exception.fault, len(replay.asked)), (ai.Fault.OVERLOADED, 2))
        self.assertIn("No room.", failed.exception.detail)
        self.assertIsNotNone(failed.exception.usage)

    def test_what_no_wait_will_mend_is_asked_once(self) -> None:
        for reply in (
            Reply({"error": {"code": "no_credit"}}, 429),
            Reply({}, 400),
            Reply({}, 503, {"X-Should-Retry": "false"}),
            Reply({}, 504),  # the gateway gave up, and the AI may not have
            Reply({}, 524),
        ):
            with self.subTest(reply), mock.patch.object(ai_http, "_log"), replaying(reply, OK) as replay:
                with self.assertRaises(ai.Failed):
                    send(replay)
                self.assertEqual(len(replay.asked), 1)


class WhatItCost(unittest.TestCase):
    """What was sent and may be billed is counted, also when nothing says what it cost."""

    QUESTION = ai.Ask(rules="r" * 400, context="c" * 3000, prompt="p" * 600, model="m", timeout=20)
    LEAST = 1000  # its tokens, at four characters each

    def asked(self, *replies: Reply, **row: Any) -> ai.Usage | None:
        with replaying(*replies) as replay:
            try:
                return send(replay, question=self.QUESTION, **row).usage
            except ai.Failed as e:
                return e.usage

    def test_a_question_that_was_sent_and_lost_counts_as_the_least_it_can_have_cost(self) -> None:
        for reply in (
            Reply(lost=True),
            Reply({"ok": True}, short=3),
            Reply({}, 504),
            Reply(b"<html>Sign in</html>"),
            Reply({"no usage": True}),
        ):
            with self.subTest(reply), self.assertLogs("rolecrawl.ai_http", "WARNING") as log:
                self.assertEqual(self.asked(reply), ai.Usage(model="m", sent=self.LEAST))
                self.assertIn("An AI never said what a question cost", log.output[0])
                self.assertIn("this month's total may be short", log.output[0])

    def test_a_try_that_failed_on_the_way_to_an_answer_is_added_to_it(self) -> None:
        with self.assertLogs(level="WARNING"):
            both = dataclasses.replace(USED, also=(ai.Usage(model="m", sent=self.LEAST),))
            self.assertEqual(self.asked(Reply({}, 500), OK), both)
        with self.assertLogs(level="WARNING"):
            twice = self.asked(Reply({}, 500), Reply({}, 500), OK)
        self.assertEqual(twice, ai.Usage(model="m", sent=2 * self.LEAST))

    def test_what_nobody_answered_or_the_ai_turned_down_costs_nothing(self) -> None:
        for reply in (
            Reply({}, 429),
            Reply({}, 503),
            Reply({}, 400),
            Reply(b"", 302, {"Location": "https://a.example"}),
        ):
            with self.subTest(reply), self.assertNoLogs(level="WARNING"):
                self.assertIsNone(self.asked(*[reply] * 4))
        with self.assertNoLogs(level="WARNING"):
            self.assertIsNone(self.asked(url=f"http://127.0.0.1:{closed_port()}/v1"))

    def test_a_failure_that_says_what_it_cost_is_not_counted_twice(self) -> None:
        with self.assertNoLogs(level="WARNING"):
            self.assertEqual(self.asked(Reply({"failed": "No."})), USED)

    def test_an_ai_that_costs_nothing_is_not_said_to_cost_anything(self) -> None:
        with self.assertNoLogs(level="WARNING"):
            self.assertIsNone(self.asked(Reply(lost=True), billed=False))


class ErrorAnswers(unittest.TestCase):
    def test_each_shape_in_use_is_read(self) -> None:
        for body, codes, words in (
            ({"error": {"message": "No.", "type": "t", "code": "C"}}, "c t", "No."),
            ({"error": {"code": 400, "message": "No.", "status": "INVALID"}}, "400 invalid", "No."),
            ({"code": "unauthenticated:bad", "error": "No."}, "unauthenticated:bad", "No."),
            ({"error": "No."}, "", "No."),
            ({"detail": "No."}, "", "No."),
            ({"object": "error", "message": "No.", "type": "rate_limited", "code": "1300"}, "1300 rate_limited", "No."),
            ("404 page not found", "", "404 page not found"),
            ("<html><title>Gone</title></html>", "", "a web page in place of an answer"),
            (None, "", ""),
            ([], "", ""),
        ):
            with self.subTest(body):
                found = ai_http.refusal(400, body)
                self.assertEqual((found.codes, found.words), (codes, words))

    def test_a_request_sent_back_beside_the_error_is_never_read(self) -> None:
        body = {"detail": [{"loc": ["body", "input"], "msg": "Field required", "input": {"input": "vellichor"}}]}
        self.assertEqual(str(ai_http.refusal(422, body)), "HTTP 422: body.input Field required")

    def test_the_place_of_a_wrong_field_is_read_in_any_form(self) -> None:
        for loc, place in (
            (["body", 0], "body.0 "),
            (3, "3 "),
            ("input", "input "),
            (None, ""),
            ({"a": 1}, "{'a': 1} "),
        ):
            with self.subTest(loc):
                self.assertEqual(ai_http.refusal(422, {"detail": [{"loc": loc, "msg": "No."}]}).words, f"{place}No.")

    def test_a_question_quoted_back_is_left_out(self) -> None:
        for part in ("rules", "prompt", "context"):
            quoted: dict[str, Any] = {part: "Zerlinda Quux\n+44 7700 900123\nLed the Quillon team for six years."}
            question = dataclasses.replace(QUESTION, **quoted)
            for said, kept in (
                ("Not allowed: '... the quillon team  for six ...'", "Not allowed: '...[...]...'"),
                ("Is it for Zerlinda Quux?", "Is it for[...]?"),
                ("Bad number +44 7700 900123.", "Bad number[...]."),
                ("Not allowed for you.", "Not allowed for you."),
                ("Write to help+me@example.co.uk now.", "Write to [address] now."),
            ):
                with self.subTest(part=part, said=said):
                    self.assertEqual(ai_http.clean(said, "", question).replace(" [...]", "[...]"), kept)

    def test_no_more_is_kept_than_a_line_or_two(self) -> None:
        self.assertEqual(len(ai_http.clean("x" * 9000, "", QUESTION)), ai_http.SAID)

    def test_a_long_question_quoted_whole_is_left_out_without_a_wait(self) -> None:
        long = " ".join(str(n) for n in range(90_000))  # compared to its end, this would take an hour
        question = dataclasses.replace(QUESTION, context=long)
        self.assertEqual(ai_http.clean(f"Bad: {long}", "", question), "Bad:[...]")

    def test_a_failure_in_an_answer_that_came_whole_is_cleaned_too(self) -> None:
        said = f"Refused: {QUESTION.prompt} of one with the key {KEY}"
        question = dataclasses.replace(QUESTION, prompt="the prompt of one")
        with replaying(Reply({"failed": said})) as replay, self.assertRaises(ai.Failed) as failed:
            send(replay, question=question)
        self.assertEqual(failed.exception.detail, "Refused:[...] with the key [key]")

    def test_part_of_a_key_is_taken_for_the_key(self) -> None:
        said = ai_http.clean("Incorrect API key provided: zqke******hown. Make one.", KEY, QUESTION)
        self.assertEqual(said, "Incorrect API key provided: [key] Make one.")


class Proxies(unittest.TestCase):
    def test_an_https_address_goes_through_the_proxy_the_environment_names(self) -> None:
        at = urllib.parse.urlsplit("https://ai.example/v1/ask")
        proxies = {"https": "http://me:s%40fe@proxy.example:3128"}
        with (
            mock.patch.object(urllib.request, "getproxies", return_value=proxies),
            mock.patch.object(urllib.request, "proxy_bypass", return_value=False),
        ):
            conn = ai_http.connection(at)
        self.assertEqual((conn.host, conn.port), ("proxy.example", 3128))
        with mock.patch.object(urllib.request, "proxy_bypass", return_value=True):
            self.assertEqual(ai_http.connection(at).host, "ai.example")

    def test_a_proxy_nobody_can_read_shows_no_password(self) -> None:
        proxies = {"https": "http://me:pass#word@proxy.example"}
        with (
            mock.patch.object(urllib.request, "getproxies", return_value=proxies),
            mock.patch.object(urllib.request, "proxy_bypass", return_value=False),
            self.assertRaises(ai.Failed) as failed,
        ):
            ai_http.connected(urllib.parse.urlsplit("https://ai.example/v1/ask"))
        self.assertIs(failed.exception.fault, ai.Fault.UNREACHED)
        self.assertNotIn("pass", failed.exception.detail)

    def test_a_server_of_your_own_is_reached_straight(self) -> None:
        at = urllib.parse.urlsplit("http://localhost:11434/api/chat")
        with mock.patch.object(urllib.request, "getproxies", return_value={"http": "http://proxy.example:3128"}):
            conn = ai_http.connection(at)
        self.assertEqual((conn.host, conn.port), ("localhost", 11434))


if __name__ == "__main__":
    unittest.main()
