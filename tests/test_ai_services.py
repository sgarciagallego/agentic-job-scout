"""Tests for xAI, DeepSeek, Mistral and OpenRouter (ai_responses.py), against recordings: nothing leaves the machine."""

from __future__ import annotations

import json
import unittest
from typing import Any

from rolecrawl import ai, common, llm

from .support import Reply, ServiceCase, ServiceRules, recording, replaying


class Service(ServiceCase):
    """What the tests below share. It has no test of its own."""

    name = "openai"

    def sent(self, answer: str = "verdict", **changes: Any) -> dict[str, Any]:
        """The body of the request that a question becomes."""
        with replaying(Reply(recording(self.name, answer))) as replay:
            self.ask(replay, **changes)
        [asked] = replay.asked
        self.assertEqual(asked.method, "POST")
        self.assertEqual(asked.headers["authorization"], f"Bearer {self.KEY}")
        return asked.body

    def used(self) -> ai.Usage:
        with replaying(Reply(recording(self.name, "verdict"))) as replay:
            usage = self.ask(replay).usage
        return usage or ai.Usage(model="")


class SameForAll(ServiceRules):
    """The rules of every service, and what these four owe besides."""

    def test_a_question_is_never_stored_and_its_form_is_strict(self: Any) -> None:
        body = self.sent(max_tokens=16000)
        self.assertIs(body["store"], False)
        self.assertEqual(body["max_output_tokens"], 25000)
        self.assertNotIn("reasoning", body)  # no effort set: the model's own
        self.assertEqual((body["text"]["format"]["type"], body["text"]["format"]["strict"]), ("json_schema", True))
        self.assertIs(body["text"]["format"]["schema"]["additionalProperties"], False)
        self.assertEqual([part["role"] for part in body["input"]], ["system", "user"])

    def test_an_effort_the_model_does_not_take_stops_the_run_and_says_what_to_change(self: Any) -> None:
        for body in (
            {"code": "invalid argument", "error": "This model does not support parameter reasoningEffort."},
            {"detail": [{"loc": ["body", "reasoning", "effort"], "msg": "Input should be 'low' or 'high'"}]},
            {"error": {"message": "Unsupported value", "param": "reasoning.effort"}},
        ):
            with self.subTest(body):
                failed, _ = self.fails(Reply(body, 400), effort="max")
                self.assertIs(failed.fault, ai.Fault.BLOCKED)
                self.assertIn(f'{self.row.pick} does not take "max"', failed.detail)

    def test_a_tool_used_without_leave_costs_the_answer(self: Any) -> None:
        answer = recording(self.name, "verdict")
        answer["output"].insert(0, {"type": "web_search_call", "status": "completed"})
        failed, _ = self.fails(Reply(answer))
        self.assertIs(failed.fault, ai.Fault.USED_TOOLS)


class NoResearch(SameForAll):
    """An AI that cannot be kept off every site rolecrawl never reads."""

    def test_research_is_refused_before_anything_is_sent(self: Any) -> None:
        failed, replay = self.fails(searches=10)
        self.assertIs(failed.fault, ai.Fault.NO_SEARCH)
        self.assertEqual(replay.asked, [])
        self.assertFalse(self.row.web)


class XAI(Service, NoResearch):
    name = "xai"

    def test_its_thinking_is_counted_and_its_own_cost_is_what_counts(self) -> None:
        usage = self.used()
        self.assertEqual(usage, ai.Usage(model="grok-4.7", sent=4000, cached=8000, written=90 + 210, usd=0.0138))
        self.assertEqual(llm.cost(usage, "xai"), 0.0138)

    def test_an_answer_that_says_no_cost_is_priced_by_its_tokens(self) -> None:
        answer = recording(self.name, "verdict")
        del answer["usage"]["cost_in_usd_ticks"]
        with replaying(Reply(answer)) as replay:
            usage = self.ask(replay).usage
        self.assertAlmostEqual(llm.cost(usage or ai.Usage(model=""), "xai"), (4000 * 2 + 8000 * 0.5 + 300 * 6) / 1e6)

    def test_the_questions_of_a_run_share_a_key_that_says_nothing_of_them(self) -> None:
        first, other = self.sent(), self.sent(context="<evidence>\nSomeone else.\n</evidence>")
        self.assertEqual(first["prompt_cache_key"], self.sent(prompt="Another advert.")["prompt_cache_key"])
        self.assertNotEqual(first["prompt_cache_key"], other["prompt_cache_key"])
        self.assertRegex(first["prompt_cache_key"], r"^[0-9a-f]{32}$")


class DeepSeek(Service, NoResearch):
    name = "deepseek"

    def test_what_was_read_from_the_cache_is_priced_apart_from_the_rest(self) -> None:
        usage = self.used()
        self.assertEqual(usage, ai.Usage(model="deepseek-flash", sent=4000, cached=8000, written=300))
        self.assertAlmostEqual(llm.cost(usage, "deepseek"), (4000 * 0.3 + 8000 * 0.006 + 300 * 1.2) / 1e6)

    def test_blank_lines_before_the_answer_are_no_part_of_it(self) -> None:
        body = b"\n\n\n" + json.dumps(recording(self.name, "verdict")).encode()
        with replaying(Reply(body)) as replay:
            self.assertEqual(json.loads(self.ask(replay).text)["decision"], "include")


class Mistral(Service, NoResearch):
    name = "mistral"

    def test_what_was_read_from_the_cache_is_priced_apart_from_the_rest(self) -> None:
        usage = self.used()
        self.assertEqual(usage, ai.Usage(model="mistral-large-4", sent=4000, cached=8000, written=300))
        self.assertAlmostEqual(llm.cost(usage, "mistral"), (4000 * 0.7 + 8000 * 0.07 + 300 * 2.1) / 1e6)
        self.assertIn("prompt_cache_key", self.sent())


class OpenRouter(Service, SameForAll):
    name = "openrouter"

    def test_only_a_company_that_keeps_to_what_is_asked_may_answer(self) -> None:
        self.assertEqual(self.sent()["provider"], {"data_collection": "deny", "require_parameters": True})

    def test_the_cost_it_gives_is_what_counts(self) -> None:
        usage = self.used()
        self.assertEqual((usage.sent, usage.stored, usage.cached, usage.usd), (1000, 7000, 4000, 0.0229))
        self.assertEqual(llm.cost(usage, "openrouter"), 0.0229)

    def test_with_your_own_key_for_the_company_its_bill_is_added_to_the_fee(self) -> None:
        answer = recording(self.name, "verdict")
        answer["usage"] |= {"cost": 0.001, "is_byok": True, "cost_details": {"upstream_inference_cost": 0.02}}
        with replaying(Reply(answer)) as replay:
            usage = self.ask(replay).usage
        self.assertAlmostEqual(llm.cost(usage or ai.Usage(model=""), "openrouter"), 0.021)

    def test_only_a_model_that_needs_the_mark_for_what_to_keep_is_sent_it(self) -> None:
        for model, mark, options in (
            ("anthropic/claude-sonnet-5.6", True, False),
            ("openai/gpt-6.2-sol", True, True),
            ("mistralai/mistral-large-4", False, False),
        ):
            with self.subTest(model):
                body = self.sent(model=model)
                self.assertEqual("prompt_cache_breakpoint" in body["input"][0]["content"][1], mark)
                self.assertEqual("prompt_cache_options" in body, options)

    def test_a_model_that_nobody_runs_as_asked_is_named_with_one_that_somebody_does(self) -> None:
        error = self.errors()["nobody runs the model as asked"]
        failed, _ = self.fails(Reply(error["answer"], error["status"]), model="example/a-model")
        self.assertIn("No company on OpenRouter runs example/a-model in the way rolecrawl asks", failed.detail)
        self.assertIn('such as "anthropic/claude-sonnet-5.6"', failed.detail)

    def test_research_is_kept_off_every_site_rolecrawl_never_reads(self) -> None:
        body = self.sent("research", searches=10, schema=None, context="")
        self.assertTrue(self.row.web)
        [tool] = body["tools"]
        self.assertEqual(tool["type"], "openrouter:web_search")
        self.assertEqual(
            tool["parameters"], {"engine": "exa", "excluded_domains": [*common.NEVER_READ], "max_uses": 10}
        )
        self.assertEqual(body["max_tool_calls"], 10)

    def test_research_without_a_search_or_from_a_banned_site_is_thrown_away(self) -> None:
        no_search = recording(self.name, "research")
        del no_search["usage"]["server_tool_use_details"]
        banned = recording(self.name, "research")
        banned["output"][0]["content"][0]["annotations"][0]["url"] = "https://www.glassdoor.com/Reviews"
        for answer in (no_search, banned):
            failed, _ = self.fails(Reply(answer), searches=10, schema=None, context="")
            self.assertIs(failed.fault, ai.Fault.NO_SEARCH)
            self.assertEqual(failed.usage.usd if failed.usage else None, 0.0123)  # and paid for

    def test_nothing_research_can_hold_ends_in_any_other_error(self) -> None:
        self.assert_never_breaks(200, recording(self.name, "research"), searches=10)


if __name__ == "__main__":
    unittest.main()
