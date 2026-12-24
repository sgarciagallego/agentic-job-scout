"""Tests for ai.py: the table of the AIs, and which of them the settings name for each step."""

from __future__ import annotations

import importlib
import os
import unittest
from unittest import mock

from rolecrawl import ai, files, llm

from .support import made_up_ai

KEYS = [name for row in ai.PROVIDERS.values() for name in row.keys]


class WhichAIDoesAStep(unittest.TestCase):
    """The settings name an AI and a model for each step, in new names and in the older one."""

    def test_the_older_setting_means_what_it_always_did_and_the_new_one_wins(self) -> None:
        for settings, setting, name in (
            ({}, "ai_provider", "claude-code"),
            ({"claude_backend": "claude-code"}, "claude_backend", "claude-code"),
            ({"claude_backend": "api"}, "claude_backend", "anthropic"),
            ({"ai_provider": "anthropic"}, "ai_provider", "anthropic"),
            ({"ai_provider": "anthropic", "claude_backend": "api"}, "ai_provider", "anthropic"),
            ({"ai_provider": "anthropic", "claude_backend": "claude-code"}, "ai_provider", "anthropic"),
            ({"ai_provider": "claude-code", "claude_backend": "api"}, "ai_provider", "claude-code"),
            ({"ai_provider": "", "claude_backend": ""}, "ai_provider", "claude-code"),
        ):
            with self.subTest(settings):
                self.assertEqual(ai.named(settings), (setting, name))

    def test_a_key_in_the_environment_never_chooses_the_ai(self) -> None:
        with mock.patch.dict(os.environ, dict.fromkeys(KEYS, "fake-key-0000")):
            self.assertEqual(ai.named({}), ("ai_provider", "claude-code"))

    def test_a_step_with_nothing_of_its_own_follows_the_review(self) -> None:
        for settings, research, drafts in (
            ({}, ("claude-code", "sonnet"), ("claude-code", "sonnet")),
            ({"review_model": "opus"}, ("claude-code", "opus"), ("claude-code", "opus")),
            ({"review_model": "opus", "draft_model": "haiku"}, ("claude-code", "opus"), ("claude-code", "haiku")),
            ({"claude_backend": "api", "review_model": "opus"}, ("anthropic", "opus"), ("anthropic", "opus")),
            # Another AI has none of the review's models, so it starts from rolecrawl's choice for it.
            ({"review_model": "opus", "draft_provider": "robin"}, ("claude-code", "opus"), ("robin", "robin-2")),
            ({"draft_provider": "robin", "draft_model": "robin-9"}, ("claude-code", "sonnet"), ("robin", "robin-9")),
            ({"ai_provider": "robin", "research_provider": "anthropic"}, ("anthropic", "sonnet"), ("robin", "robin-2")),
            # The same AI by either name is the same AI.
            (
                {"claude_backend": "api", "review_model": "opus", "draft_provider": "anthropic"},
                ("anthropic", "opus"),
                ("anthropic", "opus"),
            ),
        ):
            with self.subTest(settings), made_up_ai():
                for step, expected in (("research", research), ("drafts", drafts)):
                    row, model = llm.chosen(settings, step)
                    self.assertEqual((row.name, model), expected)

    def test_your_evidence_never_goes_to_an_ai_named_for_research_alone(self) -> None:
        for settings, expected in (
            ({}, ("claude-code", "sonnet")),
            ({"research_model": "haiku", "draft_model": "opus"}, ("claude-code", "haiku")),  # as it always was
            ({"research_provider": "robin", "draft_model": "opus"}, ("claude-code", "opus")),
            ({"research_provider": "robin", "draft_provider": "anthropic"}, ("anthropic", "sonnet")),
            ({"research_provider": "robin", "draft_provider": "robin"}, ("robin", "robin-2")),
        ):
            with self.subTest(settings), made_up_ai():
                row, model = llm.chosen(settings, "write-up")
                self.assertEqual((row.name, model), expected)

    def test_a_server_of_your_own_is_asked_at_the_address_you_set(self) -> None:
        settings = {"ai_provider": "robin", "ai_url": "http://localhost:9000/v1/", "research_provider": "anthropic"}
        with made_up_ai(own_server=True, url="http://localhost:8080/v1"):
            self.assertEqual(llm.chosen(settings, "review").provider.url, "http://localhost:9000/v1")
            self.assertEqual(llm.chosen(settings | {"ai_url": ""}, "review").provider.url, "http://localhost:8080/v1")
            self.assertEqual(llm.chosen(settings, "research").provider, ai.PROVIDERS["anthropic"])

    def test_what_does_each_step_is_told_by_name_and_research_can_be_nothing(self) -> None:
        settings = {"ai_provider": "robin", "draft_provider": "claude-code", "draft_model": "opus"}
        with made_up_ai(web=False):
            self.assertEqual(
                llm.current(settings),
                {
                    "review": {"provider": "robin", "model": "robin-2"},
                    "research": None,
                    "drafts": {"provider": "claude-code", "model": "opus"},
                },
            )

    def test_any_step_that_is_paid_by_use_counts_as_paid(self) -> None:
        self.assertFalse(llm.billed({}))
        self.assertTrue(llm.billed({"claude_backend": "api"}))
        self.assertTrue(llm.billed({"draft_provider": "anthropic"}))
        self.assertFalse(llm.billed({"ai_provider": "claude-code", "claude_backend": "api"}))


class EveryRowOfTheTable(unittest.TestCase):
    """What a row needs for the messages, the prices and setup to work, whichever AI it is."""

    def test_each_row_has_what_the_messages_about_it_say(self) -> None:
        for name, row in ai.PROVIDERS.items():
            with self.subTest(name):
                self.assertEqual(row.name, name)
                self.assertRegex(name, r"^[a-z][a-z-]+$")
                self.assertTrue(callable(importlib.import_module(f"rolecrawl.{row.adapter}").ask))
                self.assertTrue(row.label)
                needed = ["program_name", "install", "on_windows", "sign_in", "look"] if row.program else []
                needed += ["key_page", "sign_in", "look"] if row.keys and not row.key_optional else []
                needed += ["money_page"] if row.billed else []
                needed += ["start", "room"] if row.own_server else []
                self.assertEqual([field for field in needed if not getattr(row, field)], [])
                for page in (row.key_page, row.status_page, row.url):
                    self.assertTrue(not page or page.startswith("https://") or row.own_server, page)

    def test_each_ai_paid_by_use_has_a_price_for_its_pick(self) -> None:
        for name, row in ai.PROVIDERS.items():
            if not row.billed:
                continue
            with self.subTest(name), self.assertNoLogs("rolecrawl.llm"):
                pick = importlib.import_module(f"rolecrawl.{row.adapter}").__dict__.get("ALIASES", {}).get(row.pick)
                self.assertGreater(llm.cost(ai.Usage(model=pick or row.pick, sent=1_000_000), name), 0)

    def test_only_anthropic_is_reached_through_its_own_package(self) -> None:
        # That module takes its key and its address from the package, so another AI's question would go to Anthropic.
        self.assertEqual([n for n, row in ai.PROVIDERS.items() if row.adapter == "ai_anthropic"], ["anthropic"])

    def test_each_pick_is_a_model_of_that_ai(self) -> None:
        for name, row in ai.PROVIDERS.items():
            with self.subTest(name):
                self.assertTrue(not row.models_start or row.pick.startswith(row.models_start))

    def test_the_key_file_takes_the_keys_of_every_row(self) -> None:
        self.assertEqual(files.ENV_NAMES, (*dict.fromkeys(KEYS), "CLAUDE_CODE_OAUTH_TOKEN"))


class FindingAKey(unittest.TestCase):
    """The first key that is set is used, and an AI that needs one and has none is never asked."""

    def test_the_first_key_that_is_set_is_taken_with_its_name(self) -> None:
        with made_up_ai(keys=("ROBIN_KEY", "ROBIN_TOKEN")):
            row = ai.PROVIDERS["robin"]
            for set_here, found in (
                ({"ROBIN_KEY": "one", "ROBIN_TOKEN": "two"}, ("ROBIN_KEY", "one")),
                ({"ROBIN_KEY": "", "ROBIN_TOKEN": "two"}, ("ROBIN_TOKEN", "two")),
            ):
                with self.subTest(set_here), mock.patch.dict(os.environ, set_here):
                    self.assertEqual(ai.key(row), found)
            with self.assertRaises(ai.Failed) as stop:
                ai.key(row)
            self.assertIs(stop.exception.fault, ai.Fault.NO_KEY)

    def test_an_ai_that_can_do_without_a_key_is_asked_without_one(self) -> None:
        with made_up_ai(keys=("ROBIN_KEY",), key_optional=True):
            self.assertEqual(ai.key(ai.PROVIDERS["robin"]), ("", ""))


if __name__ == "__main__":
    unittest.main()
