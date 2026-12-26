"""Tests for OpenAI through its Responses protocol (ai_responses.py), against recordings: nothing leaves the machine."""

from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import ai, llm, saved_files, sites

from .support import Reply, ServiceCase, ServiceRules, recording, replaying


class OpenAI(ServiceCase, ServiceRules):
    name = "openai"

    def test_a_question_is_never_stored_and_has_room_to_think(self) -> None:
        with replaying(Reply(recording(self.name, "verdict"))) as replay:
            self.ask(replay, max_tokens=16000)
        [asked] = replay.asked
        self.assertEqual((asked.method, asked.path), ("POST", "/v1/responses"))
        self.assertIs(asked.body["store"], False)
        self.assertEqual(asked.body["max_output_tokens"], 25000)
        self.assertNotIn("reasoning", asked.body)  # no effort set: the model's own

    def test_the_form_of_the_answer_is_strict_and_closed(self) -> None:
        with replaying(Reply(recording(self.name, "verdict"))) as replay:
            self.ask(replay)
        form = replay.asked[0].body["text"]["format"]
        self.assertEqual((form["type"], form["strict"]), ("json_schema", True))
        self.assertIs(form["schema"]["additionalProperties"], False)

    def test_the_rules_and_evidence_are_kept_for_the_run_and_the_advert_is_not(self) -> None:
        with replaying(Reply(recording(self.name, "verdict"))) as replay:
            self.ask(replay)
        first, second = replay.asked[0].body["input"]
        self.assertEqual((first["role"], second["role"]), ("developer", "user"))
        rules, context = first["content"]
        self.assertNotIn("prompt_cache_breakpoint", rules)
        self.assertEqual(context["prompt_cache_breakpoint"], {"mode": "explicit"})
        self.assertEqual(replay.asked[0].body["prompt_cache_options"], {"mode": "explicit"})

    def test_only_a_model_that_is_known_to_take_that_mark_is_sent_it(self) -> None:
        for model, marked in {
            "gpt-5.4-mini": 0,
            "gpt-5": 0,
            "gpt-4.1": 0,
            "gpt-4o": 0,
            "o3": 0,
            "gpt-7": 0,  # nobody knows, and a question without it is always taken
            "gpt-5.60": 0,
            "gpt-5.6-luna": 1,
            "gpt-6-luna": 1,
            "gpt-6.3-astra-2026-11-20": 1,
        }.items():
            with self.subTest(model), replaying(Reply(recording(self.name, "verdict"))) as replay:
                self.ask(replay, model=model)
                self.assertEqual("prompt_cache" in replay.asked[0].raw, bool(marked))

    def test_what_was_read_from_the_cache_is_priced_apart_from_the_rest(self) -> None:
        with replaying(Reply(recording(self.name, "verdict"))) as replay:
            usage = self.ask(replay).usage
        # The example in OpenAI's own guide: 12,000 in, of which 4,000 read and 7,000 stored.
        self.assertEqual(usage, ai.Usage(model="gpt-6.2-sol", sent=1000, stored=7000, cached=4000, written=300))
        self.assertAlmostEqual(
            llm.cost(usage or ai.Usage(model=""), "openai"), (1000 * 2 + 7000 * 2.5 + 4000 * 0.1 + 300 * 10) / 1e6
        )

    def test_a_remark_on_the_way_is_no_part_of_the_answer(self) -> None:
        with replaying(Reply(recording(self.name, "writing"))) as replay:
            self.assertNotIn("read the advert first", self.ask(replay, schema=None).text)

    def test_any_code_about_billing_or_a_quota_is_about_money(self) -> None:
        for code in ("billing_frozen", "team_billing", "quota_used_up", "team_quota"):
            with self.subTest(code):
                failed, replay = self.fails(Reply({"error": {"code": code, "message": "No."}}, 429))
                self.assertEqual((failed.fault, len(replay.asked)), (ai.Fault.NO_CREDIT, 1))

    def test_a_failure_inside_http_200_is_a_failure(self) -> None:
        failed, _ = self.fails(Reply(recording(self.name, "failed")))
        self.assertIs(failed.fault, ai.Fault.OVERLOADED)
        for code, fault in (("bio_policy", "REFUSED"), ("rate_limit_exceeded", "LIMIT"), ("invalid_image", "BROKEN")):
            with self.subTest(code):
                answer = recording(self.name, "failed") | {"error": {"code": code, "message": "No."}}
                self.assertEqual(self.fails(Reply(answer))[0].fault.name, fault)

    def test_a_failure_inside_http_200_quotes_neither_the_key_nor_the_question(self) -> None:
        for code in ("invalid_prompt", "bio_policy", None):
            answer = recording(self.name, "failed")
            answer["error"] = {"code": code, "message": self.QUOTES.replace("KEY", self.KEY) * 30}
            with self.subTest(code):
                failed, _ = self.fails(Reply(answer))
                self.assert_nothing_shown(failed)
                self.assertEqual(self.logged, [])  # it says what it cost
                self.assertLessEqual(len(failed.detail), 320)
                self.assertGreater(failed.usage.sent if failed.usage else 0, 0)  # and paid for

    def test_what_openai_says_of_an_error_reaches_the_file_it_is_kept_in_without_the_question(self) -> None:
        body = {"error": {"message": self.QUOTES.replace("KEY", self.KEY), "code": "invalid_prompt"}}
        failed, _ = self.fails(Reply(body, 400))
        with tempfile.TemporaryDirectory() as logs, mock.patch.object(saved_files, "LOGS", Path(logs)):
            words = str(llm.explained(self.row, failed, self.question))
            kept = (Path(logs) / "ai-error.log").read_text(encoding="utf-8")
        self.assertIn("invalid_prompt", kept)
        self.assert_nothing_shown(failed, words + kept)

    def test_an_answer_its_filter_stopped_is_a_refusal(self) -> None:
        answer = recording(self.name, "cut-short") | {"incomplete_details": {"reason": "content_filter"}}
        self.assertIs(self.fails(Reply(answer))[0].fault, ai.Fault.REFUSED)

    def test_only_a_completed_answer_counts(self) -> None:
        for status in ("queued", "in_progress", "cancelled", None):
            with self.subTest(status):
                failed, _ = self.fails(Reply(recording(self.name, "verdict") | {"status": status}))
                self.assertIs(failed.fault, ai.Fault.UNREADABLE)

    def test_an_empty_answer_is_no_answer(self) -> None:
        answer = recording(self.name, "verdict")
        answer["output"][-1]["content"][0]["text"] = " \n"
        failed, _ = self.fails(Reply(answer))
        self.assertIs(failed.fault, ai.Fault.UNREADABLE)
        self.assertIsNotNone(failed.usage)  # and paid for

    def test_an_effort_is_sent_as_it_is_set(self) -> None:
        with replaying(Reply(recording(self.name, "verdict"))) as replay:
            self.ask(replay, effort="high")
        self.assertEqual(replay.asked[0].body["reasoning"], {"effort": "high"})

    def test_a_tool_used_without_leave_costs_the_answer(self) -> None:
        answer = recording(self.name, "verdict")
        answer["output"].insert(0, {"type": "code_interpreter_call", "status": "failed"})
        failed, _ = self.fails(Reply(answer))
        self.assertIs(failed.fault, ai.Fault.USED_TOOLS)

    def test_an_effort_the_model_does_not_take_stops_the_run_and_says_what_to_change(self) -> None:
        body = {"error": {"message": "Unsupported value", "type": "invalid_request_error", "param": "reasoning.effort"}}
        failed, _ = self.fails(Reply(body, 400), effort="max")
        self.assertIs(failed.fault, ai.Fault.BLOCKED)
        self.assertIn('gpt-6.2-sol does not take "max"', failed.detail)

    def test_a_model_with_no_price_costs_what_the_dearest_does(self) -> None:
        prices = {name: price for name, price in llm.prices("openai").items() if name != "web_search"}
        used = ai.Usage(model="gpt-9-nova", sent=1_000_000)
        with self.assertLogs("rolecrawl.llm"):
            self.assertEqual(llm.cost(used, "openai"), max(price["input"] for price in prices.values()))
        for name in ("gpt-5.5-pro", "gpt-5.2-pro", "gpt-6-astra", "gpt-5.4-nano"):  # dearer and cheaper than the pick
            self.assertIn(name, prices)


class Research(ServiceCase):
    name = "openai"

    def research(self, answer: dict[str, Any], **changes: Any) -> tuple[ai.Answer, dict[str, Any]]:
        with replaying(Reply(answer)) as replay:
            found = self.ask(replay, searches=10, context="", **changes)
        return found, replay.asked[0].body

    def thrown_away(self, answer: dict[str, Any], **changes: Any) -> ai.Failed:
        failed, _ = self.fails(Reply(answer), searches=10, **changes)
        self.assertIs(failed.fault, ai.Fault.NO_SEARCH)
        return failed

    def test_it_must_search_and_is_kept_off_every_site_rolecrawl_never_reads(self) -> None:
        _, sent = self.research(recording(self.name, "research"))
        self.assertEqual(sent["tools"], [{"type": "web_search", "filters": {"blocked_domains": [*sites.NEVER_READ]}}])
        self.assertLessEqual(len(sites.NEVER_READ), 100)  # the most it takes
        self.assertEqual((sent["tool_choice"], sent["max_tool_calls"]), ("required", 10))
        self.assertIn("web_search_call.action.sources", sent["include"])

    def test_only_the_searches_it_bills_are_priced(self) -> None:
        found, _ = self.research(recording(self.name, "research"))
        self.assertEqual(found.usage.searches if found.usage else None, 1)  # of the two it made
        bare = recording(self.name, "research")
        del bare["tool_usage"]
        found, _ = self.research(bare)
        self.assertEqual(found.usage.searches if found.usage else None, 2)

    def test_searches_that_cost_nothing_are_searches_all_the_same(self) -> None:
        free = recording(self.name, "research") | {"tool_usage": {"web_search": {"num_requests": 0}}}
        self.assertIn("maps", self.research(free)[0].text)

    def test_an_answer_from_memory_is_thrown_away(self) -> None:
        answer = recording(self.name, "research")
        answer["output"] = [row for row in answer["output"] if row["type"] != "web_search_call"]
        self.assertIsNotNone(self.thrown_away(answer).usage)  # and paid for
        for change in ({"status": "failed"}, {"action": {"type": "open_page", "url": "https://example.com"}}):
            with self.subTest(change):
                answer = recording(self.name, "research")
                for row in answer["output"]:
                    if row["type"] == "web_search_call":
                        row.update(change)
                self.thrown_away(answer)

    def test_a_banned_site_anywhere_in_the_answer_costs_all_of_it(self) -> None:
        banned = "https://uk.linkedin.com/company/example"
        places: dict[str, Any] = {
            "a source of a search": lambda a: a["output"][1]["action"]["sources"].append(
                {"type": "url", "url": banned}
            ),
            "a page it opened": lambda a: a["output"][2]["action"].update(url=banned),
            "a page it cites": lambda a: a["output"][-1]["content"][0]["annotations"][0].update(url=banned),
            "its own list": lambda a: a["output"][-1]["content"][0].update(text=json.dumps({"sources": [banned]})),
            "its words": lambda a: a["output"][-1]["content"][0].update(text="See (www.glassdoor.co.uk/Reviews)."),
            "a bare address": lambda a: a["output"][-1]["content"][0].update(
                text="On uk.linkedin.com/company/example."
            ),
            "a bare name in its list": lambda a: a["output"][-1]["content"][0].update(
                text=json.dumps({"facts": [{"text": "They map hospitals.", "source": "Glassdoor.com"}]})
            ),
            "a bare name in its words": lambda a: a["output"][-1]["content"][0].update(
                text="Glassdoor.com has it at 4.2"
            ),
            "an address with its slashes escaped": lambda a: a["output"][-1]["content"][0].update(
                text=r'{"sources": ["https:\/\/www.\u0067lassdoor.com\/Reviews"]}'
            ),
        }
        for where, put in places.items():
            with self.subTest(where):
                answer = recording(self.name, "research")
                put(answer)
                self.assertNotIn("linkedin", self.thrown_away(answer).detail)

    def test_the_adverts_own_address_may_be_named_but_not_read(self) -> None:
        advert = "https://www.linkedin.com/jobs/view/1"
        prompt = f"Research Example Ltd. Advert: {advert}"
        answer = recording(self.name, "research")
        answer["output"][-1]["content"][0]["text"] = json.dumps(
            {"summary": f"The advert is at {advert}", "sources": []}
        )
        self.assertIn("The advert is at", self.research(answer, prompt=prompt)[0].text)
        for end in (".", ").", ", which", "**", "\u201d."):  # a sentence can end just after it
            with self.subTest(end):
                answer["output"][-1]["content"][0]["text"] = f"The advert is at {advert}{end}"
                self.assertIn("The advert is at", self.research(answer, prompt=prompt)[0].text)
        answer["output"][2]["action"]["url"] = advert
        self.thrown_away(answer, prompt=prompt)

    def test_what_only_looks_like_a_banned_site_costs_nothing(self) -> None:
        text = "Ask jobs@indeed.com, or LinkedIn. See https://example.com/about?from=linkedin.com and notlinkedin.com."
        answer = recording(self.name, "research")
        answer["output"][-1]["content"][0]["text"] = text
        self.assertEqual(self.research(answer)[0].text, text)

    def test_nothing_research_can_hold_ends_in_any_other_error(self) -> None:
        self.assert_never_breaks(200, recording(self.name, "research"), searches=10)

    def test_a_model_that_cannot_search_is_named_with_the_setting_to_change(self) -> None:
        body = {
            "error": {
                "message": "Hosted tool 'web_search' is not supported with gpt-5.4-nano.",
                "type": "invalid_request_error",
                "param": "tools",
                "code": None,
            }
        }
        failed, _ = self.fails(Reply(body, 400), searches=10, model="gpt-5.4-nano")
        self.assertIs(failed.fault, ai.Fault.BLOCKED)
        self.assertIn("gpt-5.4-nano cannot search the web", failed.detail)
        self.assertIn('Set research_model in config.toml to a model that can, such as "gpt-6.2-sol"', failed.detail)

    def test_an_effort_too_low_to_search_with_names_the_effort(self) -> None:
        body = {
            "error": {
                "message": "The following tools cannot be used with reasoning.effort 'minimal': web_search.",
                "type": "invalid_request_error",
                "param": "tools",
            }
        }
        failed, _ = self.fails(Reply(body, 400), searches=10, effort="minimal")
        self.assertIn('does not take "minimal" for how much it thinks when it searches the web', failed.detail)

    def test_a_refused_list_of_sites_turns_research_off_and_says_so(self) -> None:
        body = {
            "error": {
                "message": "Unknown parameter: 'tools[0].filters.blocked_domains'.",
                "type": "invalid_request_error",
                "param": "tools[0].filters.blocked_domains",
                "code": "unknown_parameter",
            }
        }
        failed, _ = self.fails(Reply(body, 400), searches=10)
        self.assertIs(failed.fault, ai.Fault.BLOCKED)
        self.assertIn("research_provider", failed.detail)


class ThroughLlm(ServiceCase):
    """The same through llm.py, as a run asks it."""

    name = "openai"

    def verdict(self, *replies: Reply) -> dict[str, Any]:
        with replaying(*replies) as replay:
            by = llm.chosen({"ai_provider": "openai"}, "review")
            by = by._replace(provider=replace(by.provider, url=self.at(replay)))
            with (
                mock.patch.dict("os.environ", {"OPENAI_API_KEY": self.KEY}),
                mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            ):
                q = self.question
                return llm.verdict(q.rules, q.prompt, self.SCHEMA, by=by, context=q.context)

    def test_a_run_gets_its_verdict_and_records_what_it_cost(self) -> None:
        before = llm.spent()
        self.assertEqual(self.verdict(Reply(recording(self.name, "verdict")))["decision"], "include")
        self.assertGreater(llm.spent(), before)

    def test_a_used_up_account_stops_the_run_and_a_failed_answer_does_not(self) -> None:
        error = self.errors()["no credit"]
        with self.assertRaises(llm.BudgetError):
            self.verdict(Reply(error["answer"], error["status"]))
        with self.assertRaises(llm.ClaudeError) as one:
            self.verdict(Reply(recording(self.name, "refusal")))
        self.assertNotIsInstance(one.exception, llm.UnavailableError)


if __name__ == "__main__":
    unittest.main()
