"""Tests for Gemini with a key (ai_gemini.py), against recordings: nothing leaves the machine."""

from __future__ import annotations

import unittest
from typing import Any

from rolecrawl import ai, ai_gemini, draft, llm, research, review

from .support import Reply, ServiceCase, ServiceRules, recording, replaying


class Gemini(ServiceCase, ServiceRules):
    name = "gemini"

    def sent(self, answer: str = "verdict", **changes: Any) -> dict[str, Any]:
        """The body of the request that a question becomes."""
        with replaying(Reply(recording(self.name, answer))) as replay:
            self.ask(replay, **changes)
        [asked] = replay.asked
        self.assertEqual((asked.method, asked.path), ("POST", "/v1/interactions"))
        self.assertEqual(asked.headers["x-goog-api-key"], self.KEY)
        self.assertNotIn("authorization", {name.lower() for name in asked.headers})
        return asked.body

    def test_a_question_is_never_stored_and_has_room_to_think(self) -> None:
        body = self.sent(max_tokens=16000)
        self.assertIs(body["store"], False)
        self.assertEqual(body["generation_config"], {"max_output_tokens": 25000})  # no effort set: the model's own

    def test_the_form_of_the_answer_is_closed(self) -> None:
        form = self.sent()["response_format"]
        self.assertEqual((form["type"], form["mime_type"]), ("text", "application/json"))
        self.assertIs(form["schema"]["additionalProperties"], False)
        self.assertNotIn("response_format", self.sent("writing", schema=None))

    def test_the_rules_and_the_evidence_come_before_the_advert(self) -> None:
        body = self.sent()
        self.assertEqual(body["system_instruction"], f"{self.question.rules}\n\n{self.question.context}")
        self.assertEqual(body["input"], self.question.prompt)

    def test_only_a_question_with_something_to_reuse_pays_to_have_it_stored(self) -> None:
        self.assertNotIn("cache_control", self.sent())
        self.assertEqual(self.sent(context="")["cache_control"], {"mode": "off"})

    def test_what_was_read_from_the_cache_is_priced_apart_from_the_rest(self) -> None:
        with replaying(*[Reply(recording(self.name, "verdict"))] * 2) as replay:
            kept, alone = self.ask(replay).usage, self.ask(replay, context="").usage
        self.assertEqual(kept, ai.Usage(model="gemini-helium", stored=4000, cached=8000, written=300))
        self.assertEqual(alone, ai.Usage(model="gemini-helium", sent=4000, cached=8000, written=300))
        self.assertAlmostEqual(
            llm.cost(alone or ai.Usage(model=""), "gemini"), (4000 * 1.5 + 8000 * 0.075 + 300 * 7.5) / 1e6
        )

    def test_an_effort_goes_by_its_own_name(self) -> None:
        for effort, level in (("low", "low"), ("max", "xhigh")):
            with self.subTest(effort):
                self.assertEqual(self.sent(effort=effort)["generation_config"]["thinking_level"], level)

    def test_an_effort_the_model_does_not_take_stops_the_run_and_says_what_to_change(self) -> None:
        body = {"error": {"code": "invalid_request", "message": "Unsupported value for thinking_level."}}
        failed, _ = self.fails(Reply(body, 400), effort="xhigh")
        self.assertIs(failed.fault, ai.Fault.BLOCKED)
        self.assertIn('gemini-helium does not take "xhigh"', failed.detail)

    def test_research_is_refused_before_anything_is_sent(self) -> None:
        failed, replay = self.fails(searches=10)
        self.assertIs(failed.fault, ai.Fault.NO_SEARCH)
        self.assertEqual(replay.asked, [])
        self.assertFalse(self.row.web)

    def test_a_tool_used_without_leave_costs_the_answer(self) -> None:
        answer = recording(self.name, "verdict")
        answer["steps"].insert(0, {"type": "google_search_call", "id": "1"})
        answer["usage"]["total_tool_use_tokens"] = 500
        failed, _ = self.fails(Reply(answer), context="")
        self.assertIs(failed.fault, ai.Fault.USED_TOOLS)
        self.assertEqual(failed.usage and failed.usage.sent, 4500)  # and paid for

    def test_only_what_the_model_wrote_is_the_answer(self) -> None:
        answer = recording(self.name, "writing")
        answer["steps"].insert(0, {"type": "user_input", "content": [{"type": "text", "text": "The question."}]})
        with replaying(Reply(answer)) as replay:
            self.assertNotIn("The question", self.ask(replay, schema=None).text)

    def test_only_a_completed_answer_counts(self) -> None:
        for status, fault in (
            ("in_progress", "UNREADABLE"),
            ("budget_exceeded", "UNREADABLE"),
            (None, "UNREADABLE"),
            ("requires_continuation", "CUT_SHORT"),
        ):
            with self.subTest(status):
                failed, _ = self.fails(Reply(recording(self.name, "verdict") | {"status": status}))
                self.assertEqual(failed.fault.name, fault)
                self.assertIsNotNone(failed.usage)  # and paid for

    def test_an_empty_answer_is_no_answer(self) -> None:
        answer = recording(self.name, "verdict")
        answer["steps"][-1]["content"][0]["text"] = " \n"
        self.assertIs(self.fails(Reply(answer))[0].fault, ai.Fault.UNREADABLE)

    def test_a_failure_without_a_reason_is_still_a_failure(self) -> None:
        failed, _ = self.fails(Reply(recording(self.name, "refusal") | {"errors": []}))
        self.assertIs(failed.fault, ai.Fault.BROKEN)

    def test_a_failure_inside_http_200_quotes_neither_the_key_nor_the_question(self) -> None:
        error = {"code": "invalid_request", "message": self.QUOTES.replace("KEY", self.KEY)}
        failed, _ = self.fails(Reply(recording(self.name, "refusal") | {"errors": [error]}))
        self.assertIn("invalid_request", failed.detail)
        self.assert_nothing_shown(failed)

    def test_the_quota_for_the_day_is_not_asked_for_again(self) -> None:
        asked = {}
        for what in ("the quota for the day", "a limit that does not"):
            error = self.errors()[what]
            _, replay = self.fails(*[Reply(error["answer"], error["status"])] * 4)
            asked[what] = len(replay.asked)
        self.assertEqual(asked, {"the quota for the day": 1, "a limit that does not": 3})

    def test_it_takes_every_form_that_rolecrawl_asks_for(self) -> None:
        # https://aistudio.google.com/docs/structured-output, read on 24 December 2026.
        known = {"type", "title", "description", "properties", "required", "additionalProperties", "enum", "format"}
        known |= {"minimum", "maximum", "items", "prefixItems", "minItems", "maxItems", "anyOf"}

        def words(schema: Any) -> set[str]:
            if not isinstance(schema, dict):
                return set()
            inner = [*schema.get("properties", {}).values(), schema.get("items"), *schema.get("anyOf", [])]
            return set(schema).union(*map(words, inner))

        for module in (review, research, draft):
            for name, schema in vars(module).items():
                if name.endswith("SCHEMA") and isinstance(schema, dict):
                    with self.subTest(f"{module.__name__}.{name}"):
                        body = ai_gemini.request(ai.Ask(rules="", prompt="", model="m", timeout=1, schema=schema))
                        self.assertLessEqual(words(body["response_format"]["schema"]), known)


if __name__ == "__main__":
    unittest.main()
