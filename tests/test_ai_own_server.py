"""Tests for models on your own computer (ai_responses.py), against recordings: nothing leaves the machine."""

from __future__ import annotations

import json
import unittest
from dataclasses import replace
from typing import Any
from unittest import mock

from rolecrawl import ai, ai_responses, llm

from .support import Reply, ServiceCase, ServiceRules, closed_port, recording, replaying


class OwnServerRules(ServiceRules):
    """What every server of your own owes. It is asked for more in words, as nobody knows what it leaves out."""

    def test_nobody_at_its_address_is_out_of_reach_and_tried_once_more(self: Any) -> None:
        with replaying() as replay, self.assertRaises(ai.Failed) as failed:
            replay.url = f"http://127.0.0.1:{closed_port()}/v1"
            self.ask(replay)
        self.assertEqual(len(replay.waits), 1)
        self.assertIs(failed.exception.fault, ai.Fault.BLOCKED)  # which says what to start, and stops the run
        self.assertEqual(
            failed.exception.detail, f"{self.row.label} does not answer at the address in ai_url. {self.row.start}"
        )

    def test_it_costs_nothing_and_needs_no_price(self: Any) -> None:
        with replaying(Reply(recording(self.recordings, "verdict"))) as replay:
            usage = self.ask(replay).usage
        self.assertEqual((usage.sent, usage.cached, usage.written), (360, 40, 40))
        self.assertEqual(llm.cost(usage, self.name), 0)
        self.assertFalse(self.row.billed)

    def test_it_is_asked_without_a_key_when_none_is_set(self: Any) -> None:
        no_key = mock.patch.dict("os.environ", dict.fromkeys(self.row.keys, ""))
        with replaying(Reply(recording(self.recordings, "verdict"))) as replay, no_key:
            ai.ask(replace(self.row, url=self.at(replay)), self.question)
        self.assertNotIn("authorization", replay.asked[0].headers)

    def test_research_is_refused_before_anything_is_sent(self: Any) -> None:
        failed, replay = self.fails(searches=10)
        self.assertIs(failed.fault, ai.Fault.NO_SEARCH)
        self.assertEqual(replay.asked, [])
        self.assertFalse(self.row.web)


class Ollama(ServiceCase, OwnServerRules):
    name = "ollama"
    recordings = "own-server"

    def test_the_form_is_asked_for_in_words_too_and_the_answer_fits_beside_the_question(self) -> None:
        with replaying(Reply(recording(self.recordings, "verdict"))) as replay:
            self.ask(replay, max_tokens=24000)
        [asked] = replay.asked
        self.assertEqual(asked.path, "/v1/responses")
        self.assertEqual((asked.body["max_output_tokens"], asked.body["truncation"]), (16000, "disabled"))
        rules = asked.body["input"][0]["content"][0]["text"]
        self.assertIn(ai_responses.FORM, rules)
        self.assertIn('"enum": ["include", "exclude"]', rules)
        self.assertEqual(asked.body["text"]["format"]["type"], "json_schema")

    def test_it_is_given_time_to_load_the_model(self) -> None:
        self.assertEqual(ai_responses.for_own_server(replace(self.question, timeout=240)).timeout, 1200)
        self.assertEqual(ai_responses.for_own_server(replace(self.question, timeout=1500)).timeout, 1500)

    def test_a_question_that_it_read_only_a_part_of_stops_the_run_and_says_what_to_set(self) -> None:
        evidence = "Led the vellichor migration in 2021. " * 800  # about 30,000 characters, and it counted 400 tokens
        failed, _ = self.fails(Reply(recording(self.recordings, "verdict")), context=evidence)
        self.assertIs(failed.fault, ai.Fault.BLOCKED)
        self.assertIn("a-model has too little room in Ollama to read a whole question", failed.detail)
        self.assertIn("OLLAMA_CONTEXT_LENGTH=32768", failed.detail)

    def test_a_question_too_long_for_the_room_we_advise_fails_alone(self) -> None:
        error = self.errors()["too little room (Ollama)"]
        failed, _ = self.fails(Reply(error["answer"], error["status"]), context="evidence " * 8000)
        self.assertIs(failed.fault, ai.Fault.CUT_SHORT)

    def test_an_answer_without_a_count_is_taken_as_it_is(self) -> None:
        answer = recording(self.recordings, "verdict")
        for usage in (None, {"input_tokens": 0, "output_tokens": 0}):
            with self.subTest(usage), replaying(Reply(answer | {"usage": usage})) as replay:
                self.assertIn("include", self.ask(replay).text)

    def test_a_model_that_runs_on_its_makers_servers_is_never_sent_anything(self) -> None:
        for model in ("gpt-oss:120b-cloud", "example:cloud"):
            with self.subTest(model):
                failed, replay = self.fails(model=model)
                self.assertIs(failed.fault, ai.Fault.BLOCKED)
                self.assertIn("runs on the servers of Ollama, and not on this computer", failed.detail)
                self.assertEqual(replay.asked, [])

    def test_a_model_that_does_not_think_names_the_effort_setting(self) -> None:
        body = {"error": {"message": '"a-model" does not support thinking', "type": "invalid_request_error"}}
        failed, _ = self.fails(Reply(body, 400), effort="low")
        self.assertIn('a-model does not take "low" for how much it thinks', failed.detail)

    def test_at_its_usual_address_the_message_names_that_address(self) -> None:
        self.assertEqual(ai_responses.address(self.row), "http://localhost:11434/v1")
        private = replace(self.row, url="http://me:a-password@192.168.1.5:11434/v1")
        self.assertEqual(ai_responses.address(private), "the address in ai_url")


class LMStudio(ServiceCase, OwnServerRules):
    name = "lm-studio"
    recordings = "own-server"

    def test_a_fence_round_the_json_and_the_thinking_before_it_are_taken_off(self) -> None:
        plain = '{"decision": "include", "reason": "Python."}'
        for text in (
            f"```json\n{plain}\n```",
            f"```\n{plain}\n```\n",
            f"<think>\nHm. {{}}\n</think>\n\n{plain}",
            plain,
        ):
            answer = recording(self.recordings, "verdict")
            answer["output"][0]["content"][0]["text"] = text
            with self.subTest(text), replaying(Reply(answer)) as replay:
                self.assertEqual(json.loads(self.ask(replay).text), json.loads(plain))


class LlamaCpp(ServiceCase, OwnServerRules):
    name = "llama-cpp"
    recordings = "own-server"

    def test_a_model_that_is_still_loading_is_waited_for(self) -> None:
        error = self.errors()["a model that is loading (llama.cpp)"]
        with replaying(Reply(error["answer"], 503), Reply(recording(self.recordings, "verdict"))) as replay:
            self.assertIn("include", self.ask(replay).text)
        self.assertEqual(len(replay.asked), 2)

    def test_a_context_that_filled_up_is_an_answer_cut_short(self) -> None:
        answer = recording(self.recordings, "verdict")
        answer |= {"status": "incomplete", "incomplete_details": {"reason": "context_limit"}}
        self.assertIs(self.fails(Reply(answer))[0].fault, ai.Fault.CUT_SHORT)


class OpenAICompatible(ServiceCase, OwnServerRules):
    name = "openai-compatible"
    recordings = "own-server"

    def test_its_address_is_the_one_you_set_and_its_model_the_one_you_name(self) -> None:
        settings = {"ai_provider": self.name, "ai_url": "http://192.168.1.5:8000/v1/", "review_model": "sonnet"}
        self.assertEqual(
            llm.chosen(settings, "review"), (replace(self.row, url="http://192.168.1.5:8000/v1"), "sonnet")
        )
        self.assertEqual(self.row.url, "")  # so the settings ask for it

    def test_a_server_that_speaks_another_protocol_is_told_apart_from_a_missing_model(self) -> None:
        for reply in (Reply("404 page not found", 404), Reply({"detail": "Method Not Allowed"}, 405)):
            with self.subTest(reply):
                failed, _ = self.fails(reply)
                self.assertIs(failed.fault, ai.Fault.BLOCKED)
                self.assertIn("The address most often ends in /v1", failed.detail)


if __name__ == "__main__":
    unittest.main()
