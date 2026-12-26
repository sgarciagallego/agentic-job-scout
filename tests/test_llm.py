"""Tests for llm.py: both Claude backends, faked so nothing leaves the machine."""

from __future__ import annotations

import ast
import errno
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import (
    ai,
    ai_anthropic,
    ai_claude_code,
    ai_program,
    draft,
    files,
    llm,
    names,
    places,
    research,
    review,
    saved_files,
    scratch,
    sites,
    ui,
)

from .support import (
    CFG,
    ai_allowed,
    imported,
    listing,
    made_up_ai,
    origin,
    own_state_folder,
    posix_only,
    windows_only,
    without_package,
)

# Where every test here finds the faked Claude Code, so none depends on whether this machine has one.
CLAUDE = str(Path(tempfile.gettempdir(), "bin", "claude"))
# Fake credentials: no test may hold a real one, and none may appear in any message.
FAKE_KEY = "fake-key-0000-never-shown"
FAKE_BEARER = "fake-bearer-0000-never-shown"
FAKE_SIGN_IN = "fake-oauth-0000-never-shown"
FIND = ai_program.find  # the real search, for the tests of it
CLAUDE_CODE, ANTHROPIC = ai.PROVIDERS["claude-code"], ai.PROVIDERS["anthropic"]
MISSING = (
    'Claude Code (the `claude` command) is missing where rolecrawl runs. Install it, or set ai_provider = "anthropic" in '
    "config.toml, which is paid by use."
)
QUESTION = ai.Ask(rules="rules", prompt="prompt", model="sonnet")
ON_YOUR_PLAN, ON_THE_API = llm.Chosen(CLAUDE_CODE, "sonnet"), llm.Chosen(ANTHROPIC, "sonnet")


def find_claude() -> str:
    """Where a call finds Claude Code, or the stop you would read."""
    try:
        return FIND(CLAUDE_CODE)
    except ai.Failed as e:
        raise llm.explained(CLAUDE_CODE, e, QUESTION) from e


def setUpModule() -> None:
    unittest.enterModuleContext(ai_allowed())  # every test here fakes what starts Claude Code, or the API's client
    unittest.enterModuleContext(mock.patch.object(ai_program, "find", return_value=CLAUDE))


class ClaudeBackends(unittest.TestCase):
    """llm.py on both backends, with Claude Code and the SDK faked: no calls leave the machine."""

    SCHEMA: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"a": {"type": "object", "properties": {"b": {"type": "string"}}}},
        "required": ["a"],
    }

    def test_strict_closes_every_object(self) -> None:

        s = ai_anthropic.strict(self.SCHEMA)
        self.assertIs(s["additionalProperties"], False)
        self.assertIs(s["properties"]["a"]["additionalProperties"], False)
        self.assertNotIn("additionalProperties", self.SCHEMA)  # the original is left alone

    def test_claude_code_backend_reads_structured_output(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        out = SimpleNamespace(stdout=json.dumps({"structured_output": {"a": {"b": "found"}}}), stderr="")
        with (
            mock.patch("rolecrawl.ai_program.finished", return_value=out) as run,
        ):
            v = llm.verdict("rules", "advert", self.SCHEMA, by=ON_YOUR_PLAN, context="evidence")
        self.assertEqual(v, {"a": {"b": "found"}})
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:2], [CLAUDE, "-p"])
        self.assertIn("--json-schema", cmd)
        self.assertTrue(run.call_args.kwargs["input"].startswith("evidence"))

    def test_claude_code_runs_are_marked_so_project_hooks_skip_them(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        out = SimpleNamespace(stdout=json.dumps({"structured_output": {"a": {}}}), stderr="")
        with (
            mock.patch("rolecrawl.ai_program.finished", return_value=out) as run,
        ):
            llm.verdict("rules", "advert", self.SCHEMA, by=ON_YOUR_PLAN)
        self.assertEqual(run.call_args.kwargs["env"].get("ROLECRAWL_HEADLESS"), "1")

    @posix_only("contributor tooling: the bash Stop hook")
    def test_stop_hook_does_nothing_inside_a_marked_run(self) -> None:
        import subprocess
        import tempfile
        from pathlib import Path

        # A throwaway repo with uncommitted work, and a fake pre-commit that only leaves a mark, so
        # the hook would reach it without the guard, and never the real checks (which run these tests).
        with tempfile.TemporaryDirectory() as tmp:
            repo, bin_dir = Path(tmp, "repo"), Path(tmp, "bin")
            repo.mkdir()
            bin_dir.mkdir()
            # Without git's own variables: a commit hook sets GIT_DIR and the like for the real repository, and
            # git init would then reinitialise that one (in a worktree, setting core.bare = true in its config).
            clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            subprocess.run(["git", "init", "-q", str(repo)], check=True, env=clean, timeout=60)
            (repo / "dirty.txt").write_text("x", encoding="utf-8")
            fake = bin_dir / "pre-commit"
            fake.write_text(f"#!/bin/sh\ntouch {Path(tmp, 'ran')}\n", encoding="utf-8")
            fake.chmod(0o755)
            env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "CLAUDE_PROJECT_DIR": str(repo)}
            hook = ["bash", str(files.ROOT / ".claude/hooks/check-before-stop.sh")]
            for marked in (True, False):
                Path(tmp, "ran").unlink(missing_ok=True)
                run_env = env | {"ROLECRAWL_HEADLESS": "1"} if marked else env
                subprocess.run(
                    hook,
                    input="{}",
                    capture_output=True,
                    text=True,
                    env=run_env,
                    timeout=10,
                    check=False,
                    encoding="utf-8",
                    errors="replace",
                )
                with self.subTest(marked=marked):
                    self.assertEqual(Path(tmp, "ran").exists(), not marked)

    def test_api_research_resumes_a_paused_turn_and_takes_the_submitted_input(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        paused = SimpleNamespace(
            stop_reason="pause_turn", content=[SimpleNamespace(type="text", text="searching")], container=None
        )
        done = SimpleNamespace(
            stop_reason="tool_use",
            content=[SimpleNamespace(type="tool_use", name="submit", input={"a": {"b": "found"}})],
            container=None,
        )
        fake = mock.MagicMock()
        fake.beta.messages.create.side_effect = [paused, done]
        with (
            mock.patch.object(ai_anthropic, "client", return_value=fake),
        ):
            r = llm.research("rules", "Acme", self.SCHEMA, by=ON_THE_API)
        self.assertEqual(r, {"a": {"b": "found"}})
        first, second = fake.beta.messages.create.call_args_list
        self.assertEqual(first.kwargs["model"], "claude-sonnet-5-5")
        self.assertEqual(first.kwargs["fallbacks"], "default")
        self.assertEqual([t["name"] for t in first.kwargs["tools"]], ["web_search", "web_fetch", "submit"])
        self.assertEqual(second.kwargs["messages"][-1]["role"], "assistant")  # resumed, no extra user turn

    def test_api_refusal_is_an_error(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        fake = mock.MagicMock()
        fake.beta.messages.create.return_value = SimpleNamespace(
            stop_reason="refusal", stop_details=SimpleNamespace(category="cyber"), content=[]
        )
        with (
            mock.patch.object(ai_anthropic, "client", return_value=fake),
            self.assertRaises(llm.ClaudeError),
        ):
            llm.verdict("rules", "advert", self.SCHEMA, by=ON_THE_API)


class ResearchOnTheApiEnds(unittest.TestCase):
    """Research can search, pause and be reminded only so often, so one role never spends without end."""

    SCHEMA: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"a": {"type": "string"}}}

    def requests(self, stop_reason: str, **options: Any) -> Any:
        """The requests research makes when every answer stops with `stop_reason` and submits nothing."""
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        answer = SimpleNamespace(
            stop_reason=stop_reason, content=[SimpleNamespace(type="text", text="notes")], container=None, usage=None
        )
        fake = mock.MagicMock()
        fake.beta.messages.create.side_effect = [answer] * 30
        with (
            mock.patch.object(ai_anthropic, "client", return_value=fake),
            self.assertRaises(llm.ClaudeError),
        ):
            llm.research("rules", "Acme", self.SCHEMA, by=ON_THE_API, **options)
        return fake.beta.messages.create.call_args_list

    def test_web_search_and_web_fetch_are_each_given_the_limit_asked_for(self) -> None:
        tools = self.requests("end_turn", max_searches=4)[0].kwargs["tools"]
        self.assertEqual(
            {t["name"]: t.get("max_uses") for t in tools}, {"web_search": 4, "web_fetch": 4, "submit": None}
        )

    def test_research_that_keeps_pausing_stops_after_12_requests(self) -> None:
        self.assertEqual(len(self.requests("pause_turn")), 12)

    def test_research_not_handed_in_after_one_reminder_stops(self) -> None:
        self.assertEqual(len(self.requests("end_turn")), 2)


class WhatTheApiIsSent(unittest.TestCase):
    """Each kind of call sends the API exactly this, and nothing beside it."""

    SCHEMA: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"]}
    STRICT: ClassVar[dict[str, Any]] = SCHEMA | {"additionalProperties": False}
    ALWAYS: ClassVar[dict[str, Any]] = {
        "model": "claude-sonnet-5-5",
        "betas": ["server-side-fallback-2026-07-01"],
        "fallbacks": "default",
    }

    def sent(self, call: Callable[[], object], *answers: Any) -> list[dict[str, Any]]:
        """The arguments of each request that `call` makes, given these answers."""
        own_state_folder(self)
        fake = mock.MagicMock()
        fake.beta.messages.create.side_effect = answers
        with (
            mock.patch.object(ai_anthropic, "client", return_value=fake),
        ):
            call()
        self.assertEqual([args.args for args in fake.beta.messages.create.call_args_list], [()] * len(answers))
        return [args.kwargs for args in fake.beta.messages.create.call_args_list]

    def answer(self, stop_reason: str = "end_turn", **block: Any) -> Any:
        used = SimpleNamespace(input_tokens=1, output_tokens=1)
        where = SimpleNamespace(id="box") if stop_reason == "pause_turn" else None
        return SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(**block)], usage=used, container=where)

    def test_a_verdict_asks_for_its_form_and_no_tool(self) -> None:
        def call() -> object:
            return llm.verdict("RULES", "ADVERT", self.SCHEMA, by=ON_THE_API, context="EVIDENCE", effort="low")

        (sent,) = self.sent(call, self.answer(type="text", text='{"a": "b"}'))
        expected = self.ALWAYS | {
            "max_tokens": 16000,
            "system": [
                {"type": "text", "text": "RULES"},
                {"type": "text", "text": "EVIDENCE", "cache_control": {"type": "ephemeral"}},
            ],
            "messages": [{"role": "user", "content": "ADVERT"}],
            "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": self.STRICT}},
        }
        self.assertEqual(sent, expected)

    def test_a_piece_of_writing_asks_for_no_form_and_no_tool(self) -> None:
        (sent,) = self.sent(
            lambda: llm.writing("RULES", "FINDINGS", by=ON_THE_API._replace(model="opus")),
            self.answer(type="text", text="One."),
        )
        expected = self.ALWAYS | {
            "model": "claude-opus-5-5",
            "max_tokens": 16000,
            "system": [{"type": "text", "text": "RULES", "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": "FINDINGS"}],
        }
        self.assertEqual(sent, expected)

    def test_research_that_pauses_once_goes_on_with_what_was_said(self) -> None:
        paused = self.answer("pause_turn", type="text", text="searching")
        done = self.answer("tool_use", type="tool_use", name="submit", input={"a": "b"})
        first, second = self.sent(
            lambda: llm.research("RULES", "ACME", self.SCHEMA, by=ON_THE_API, max_searches=4), paused, done
        )
        limits = {"max_uses": 4, "blocked_domains": list(sites.NEVER_READ)}
        asked = {"role": "user", "content": "ACME\n\nWhen you have finished, call the submit tool with your findings."}
        expected = self.ALWAYS | {
            "max_tokens": 16000,
            "system": [{"type": "text", "text": "RULES", "cache_control": {"type": "ephemeral"}}],
            "messages": [asked],
            "tools": [
                {"type": "web_search_20260318", "name": "web_search", **limits},
                {"type": "web_fetch_20260318", "name": "web_fetch", **limits},
                {
                    "name": "submit",
                    "description": "Hand back the finished research. Call this exactly once, when you are done.",
                    "input_schema": self.STRICT,
                    "strict": True,
                },
            ],
        }
        self.assertEqual(first, expected)
        more = {"messages": [asked, {"role": "assistant", "content": paused.content}], "container": "box"}
        self.assertEqual(second, expected | more)


class AProgramThatTakesTooLong(unittest.TestCase):
    """What becomes of a program, and of one that it started, when rolecrawl stops waiting for it."""

    # As npm's launcher for a program does it: it starts the real one, and passes on that it was asked to end.
    LAUNCHER = """\
import pathlib, signal, subprocess, sys
real = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
signal.signal(signal.SIGTERM, lambda *_: real.terminate())
pathlib.Path("started").write_text(str(real.pid), encoding="utf-8")
real.wait()
"""
    DEAF = """\
import pathlib, signal, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
pathlib.Path("started").write_text("yes", encoding="utf-8")
time.sleep(60)
"""

    def stopped(self, code: str, by: type[BaseException]) -> tuple[subprocess.Popen[str], str]:
        """The program with this code, stopped by `by` as soon as it is at work, and what it wrote to say so."""
        here = Path(self.enterContext(tempfile.TemporaryDirectory()))
        waited = subprocess.Popen.communicate
        programs: list[subprocess.Popen[str]] = []

        def communicate(process: subprocess.Popen[str], *args: Any, **kwargs: Any) -> Any:
            if programs:
                return waited(process, *args, **kwargs)
            programs.append(process)
            self.addCleanup(process.kill)
            while not (here / "started").exists() or not (here / "started").read_text(encoding="utf-8"):
                if process.poll() is not None:  # or a mistake in its code would keep this waiting for ever
                    self.fail(f"the program ended with {process.returncode} before it was at work")
                time.sleep(0.01)
            raise by("x", 1) if by is subprocess.TimeoutExpired else by

        with mock.patch.object(subprocess.Popen, "communicate", communicate), self.assertRaises(by):
            ai_program.finished([sys.executable, "-c", code], input="", timeout=1, env=dict(os.environ), cwd=here)
        return programs[0], (here / "started").read_text(encoding="utf-8")

    @posix_only("Windows ends a program at once, asked or not")
    def test_a_program_is_asked_to_end_so_the_one_it_started_ends_too(self) -> None:
        for by in (subprocess.TimeoutExpired, KeyboardInterrupt):
            with self.subTest(by.__name__):
                launcher, real = self.stopped(self.LAUNCHER, by)
                self.assertEqual(launcher.returncode, 0)
                with self.assertRaises(ProcessLookupError):
                    os.kill(int(real), 0)

    @posix_only("Windows ends a program at once, asked or not")
    def test_a_program_that_does_not_end_when_asked_is_killed(self) -> None:
        with mock.patch.object(ai_program, "SECONDS_TO_END", 0.2):
            deaf, _ = self.stopped(self.DEAF, subprocess.TimeoutExpired)
        self.assertEqual(deaf.returncode, -signal.SIGKILL)


class Budget(unittest.TestCase):
    """API spend is added up, and calls stop at monthly_budget or when Anthropic says the credit is gone."""

    def usage(self, **tokens: int) -> Any:
        from types import SimpleNamespace

        return SimpleNamespace(server_tool_use=SimpleNamespace(web_search_requests=tokens.pop("searches", 0)), **tokens)

    def answer(self, **tokens: int) -> Any:
        """What the API sends back: a finished answer that used these tokens."""
        from types import SimpleNamespace

        said = [SimpleNamespace(type="text", text="notes")]
        return SimpleNamespace(usage=self.usage(**tokens), stop_reason="end_turn", content=said)

    def used(self, model: str, **tokens: int) -> ai.Usage:
        used = ai_anthropic.usage_of(model, self.answer(**tokens))
        assert used is not None
        return used

    def test_an_answer_is_priced_from_its_tokens_and_searches(self) -> None:
        from rolecrawl import llm

        tokens = {"input_tokens": 1_000_000, "output_tokens": 100_000, "cache_read_input_tokens": 1_000_000}
        u = self.used("claude-sonnet-5-5", **tokens, searches=5)
        self.assertAlmostEqual(llm.cost(u, "anthropic"), 2.0 + 1.0 + 0.1 + 0.05)

    def own_prices(self, text: str) -> None:
        """Your own copy of data/models.toml, with this in it."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name, "data")
        folder.mkdir()
        files.write_text(folder / "models.toml", text)
        patch = mock.patch.dict(os.environ, {"ROLECRAWL_HOME": tmp.name})
        patch.start()
        self.addCleanup(patch.stop)

    def million(self, model: str, name: str = "anthropic") -> float:
        """What a million tokens sent to a model cost."""
        return llm.cost(ai.Usage(model=model, sent=1_000_000), name)

    def test_a_cost_the_ai_gives_itself_counts_and_a_dated_version_costs_what_its_model_does(self) -> None:
        declined = ai.Usage(model="claude-sonnet-5-5", sent=1_000_000)
        given = ai.Usage(model="claude-next-9", sent=1_000_000, usd=0.25, also=(declined,))
        with self.assertNoLogs("rolecrawl.llm"):
            self.assertAlmostEqual(llm.cost(given, "anthropic"), 0.25 + 2.0)
            self.assertEqual(llm.cost(ai.Usage(model="claude-next-9", usd=0.0), "anthropic"), 0)
            for dated in ("claude-sonnet-5-5-20260901", "claude-sonnet-5-5-2026-09-01"):
                self.assertEqual(self.million(dated), 2.0)

    def test_a_long_question_to_haiku_costs_five_times_as_much_and_no_other_model_has_that(self) -> None:
        for sent, cost in ((40_000, 0.0106), (40_001, 0.0530005)):  # with the 60,000 below, up to and over 100,000
            usage = ai.Usage(model="claude-haiku-5-5", sent=sent, written=12_000, stored=0, cached=60_000)
            self.assertAlmostEqual(llm.cost(usage, "anthropic"), cost)
        self.assertEqual(self.million("claude-sonnet-5-5"), 2.0)

    def test_a_model_with_no_price_costs_what_the_dearest_does_and_is_named_once(self) -> None:
        with mock.patch.object(llm, "_no_price", set()), self.assertLogs("rolecrawl.llm", "WARNING") as logged:
            self.assertEqual([self.million("claude-next-9"), self.million("claude-next-9")], [8.0, 8.0])
        self.assertEqual(len(logged.output), 1)
        self.assertIn("claude-next-9", logged.output[0])

    def test_the_newest_models_have_a_price_of_their_own(self) -> None:
        with self.assertNoLogs("rolecrawl.llm"):
            self.assertEqual(self.million("claude-sonnet-5-6"), 2.0)
            self.assertEqual(self.million("claude-opus-5-6"), 4.0)

    def test_your_own_prices_are_laid_over_the_shipped_ones(self) -> None:
        self.own_prices(
            '[prices.anthropic]\n"claude-sonnet-5-5" = { input = 1.5, output = 7.5 }\n"claude-next-9" = '
            "{ input = 3.0, output = 15.0, cache_write = 3.75, cache_read = 0.3 }\n"
        )
        with self.assertNoLogs("rolecrawl.llm"):
            self.assertEqual(self.million("claude-sonnet-5-5"), 1.5)
            self.assertEqual(self.million("claude-next-9"), 3.0)
            self.assertEqual(self.million("claude-opus-5-6"), 4.0)  # added since your copy was made
            self.assertGreater(llm.cost(ai.Usage(model="claude-sonnet-5-5", stored=1000), "anthropic"), 0)

    def test_a_copy_of_the_prices_from_before_still_counts(self) -> None:
        self.own_prices(
            "web_search = 0.02\n[models.default]\ninput = 9.0\noutput = 45.0\ncache_write = 11.0\ncache_read = 0.3\n"
            '[models."claude-sonnet-5-5"]\ninput = 1.0\noutput = 5.0\ncache_write = 1.25\ncache_read = 0.05\n'
        )
        with self.assertNoLogs("rolecrawl.llm"):
            self.assertEqual(self.million("claude-sonnet-5-5"), 1.0)
            self.assertEqual(self.million("claude-next-9"), 9.0)  # its own default, which you may have set
            self.assertEqual(self.million("claude-opus-5-6"), 4.0)
            self.assertAlmostEqual(llm.cost(ai.Usage(model="claude-sonnet-5-5", searches=1), "anthropic"), 0.02)

    def test_a_model_that_declined_first_is_paid_at_its_own_price_and_so_is_the_one_that_answered(self) -> None:
        def entry(kind: str, model: str, sent: int) -> Any:
            return SimpleNamespace(type=kind, model=model, input_tokens=sent, output_tokens=0)

        # As in https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/server-side-fallback/pricing
        used = self.usage(input_tokens=1_000_000, output_tokens=0)
        used.iterations = [
            entry("message", "claude-fable-5-2", 500_000),
            entry("message", "claude-opus-5-6", 400_000),  # a search of the one that answered: in its counts already
            entry("fallback_message", "claude-opus-5-6", 600_000),
        ]
        usage = ai_anthropic.usage_of("claude-fable-5-2", SimpleNamespace(usage=used))
        assert usage is not None
        self.assertEqual((usage.model, [part.model for part in usage.also]), ("claude-opus-5-6", ["claude-fable-5-2"]))
        self.assertAlmostEqual(llm.cost(usage, "anthropic"), 4.0 + 4.0)
        own_state_folder(self)
        llm.record(usage, "anthropic")
        self.assertEqual(saved_files.load_state("usage.json", {})[llm.month()]["input_tokens"], 1_500_000)

    def test_an_answer_no_other_model_stepped_in_for_is_counted_once(self) -> None:
        used = self.usage(input_tokens=10, output_tokens=5)
        for tries in (None, [], [SimpleNamespace(type="message", model="claude-sonnet-5-5-20260901", input_tokens=10)]):
            with self.subTest(tries):
                used.iterations = tries
                usage = ai_anthropic.usage_of("claude-sonnet-5-5", SimpleNamespace(usage=used))
                self.assertEqual(usage, ai.Usage(model="claude-sonnet-5-5", sent=10, written=5))

    def test_an_answer_of_every_ai_is_counted_and_only_one_that_is_paid_by_use_costs_money(self) -> None:
        for provider in ai.PROVIDERS.values():
            with self.subTest(provider.name):
                own_state_folder(self)
                llm.record(ai.Usage(model="a-model", sent=1_000_000, written=1_000), provider.name)
                counted = saved_files.load_state("usage.json", {})[llm.month()]
                self.assertEqual((counted["calls"], counted["input_tokens"]), (1, 1_000_000))
                self.assertEqual(counted["usd"] > 0, provider.billed)

    def test_a_mistake_in_your_own_prices_stops_before_the_ai_is_asked_and_not_after_it_is_paid(self) -> None:
        own_state_folder(self)
        for text, says in (
            ('[prices.anthropic]\n"claude-sonnet-5-5" = { input = 2.0', "has a mistake on line 2"),
            ('[prices]\nanthropic = ["claude-sonnet-5-5"]\n', "has no table of prices for anthropic"),
            (
                "models = []\n",
                "has a line models that is no table. Remove it, and put your prices of Claude under [prices.anthropic]",
            ),
            ('[prices.anthropic]\n"claude-sonnet-5-5" = { input = "2.0" }\n', "for claude-sonnet-5-5 of anthropic"),
            ('[prices.anthropic]\nweb_search = "0.01"\n', "for web_search of anthropic"),
            ("[prices.anthropic.web_search]\ninput = 1.0\n", "for web_search of anthropic"),
            ('[models."claude-sonnet-5-5"]\ninput = "1.0"\n', "for claude-sonnet-5-5 of anthropic"),  # an older copy
        ):
            self.own_prices(text)
            with (
                self.subTest(text),
                mock.patch.object(llm, "config", return_value={"monthly_budget": 3}),
                mock.patch.object(ai, "ask") as asked,
            ):
                with self.assertRaises(llm.UnavailableError) as stop:
                    llm._ask(ANTHROPIC, QUESTION)
                self.assertIn(says, str(stop.exception))
                self.assertNotIn(says, stop.exception.why.short)
                asked.assert_not_called()
                self.assertEqual(saved_files.load_state("usage.json", {}), {})
                before = llm.signed_out(CFG | {"ai_provider": "anthropic", "claude_backend": ""}, ("review",))
                self.assertIn(says, str(before))  # as a run asks, before it reads a job board

    def test_a_mistake_that_no_answer_of_the_ai_in_use_is_counted_with_stops_nothing(self) -> None:
        self.own_prices(
            '[prices]\nopenai = ["gpt-6"]\n[prices.anthropic]\nread = "26 December"\n'
            '"claude-sonnet-5-5" = { input = 1.0, output = 5.0, page = "https://example.com" }\n'
        )
        llm.stop_without_prices("anthropic")
        self.assertEqual(self.million("claude-sonnet-5-5"), 1.0)
        with self.assertRaises(llm.UnavailableError):
            llm.stop_without_prices("openai")

    def test_a_dear_model_of_yours_with_two_prices_takes_the_others_from_the_dearest_that_ships(self) -> None:
        self.own_prices('[prices.anthropic]\n"claude-next-9" = { input = 90.0, output = 900.0 }\n')
        self.assertEqual(self.million("claude-next-9"), 90.0)
        self.assertEqual(self.million("claude-unknown"), 90.0)  # still the dearest there, so a budget is never late
        self.assertEqual(llm.cost(ai.Usage(model="claude-next-9", stored=1_000_000), "anthropic"), 10.0)
        self.own_prices('[prices.ollama]\n"a-model" = { input = 1.0 }\n')  # an AI that ships with no price at all
        self.assertEqual(llm.cost(ai.Usage(model="a-model", sent=1_000_000, stored=1_000_000), "ollama"), 1.0)

    def test_a_price_of_yours_in_another_form_never_makes_a_paid_ai_free(self) -> None:
        shipped = llm.prices("deepseek")
        usage = ai.Usage(model=next(iter(shipped)), sent=1_000_000)
        cost = llm.cost(usage, "deepseek")
        self.assertGreater(cost, 0)
        self.own_prices("[prices.deepseek]\n" + "\n".join(f'"{model}" = 0.3' for model in shipped))
        self.assertEqual(llm.cost(usage, "deepseek"), cost)

    def test_an_answer_that_cannot_be_used_is_paid_for_all_the_same(self) -> None:
        price = llm.prices("anthropic")["claude-sonnet-5-5"]["input"]
        used = self.usage(input_tokens=1_000_000, output_tokens=0)
        for name, answer in (
            ("declined", SimpleNamespace(usage=used, stop_reason="refusal", stop_details=None, content=[])),
            ("cut short", SimpleNamespace(usage=used, stop_reason="max_tokens", content=[])),
            ("no content", SimpleNamespace(usage=used, stop_reason="end_turn", content=None)),
            ("a block without its text", SimpleNamespace(usage=used, stop_reason="end_turn", content=[object()])),
        ):
            own_state_folder(self)
            client = mock.Mock()
            client.beta.messages.create.return_value = answer
            with (
                self.subTest(name),
                mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
                mock.patch.object(ai_anthropic, "client", return_value=client),
            ):
                with self.assertRaises(llm.ClaudeError) as failed:
                    llm._ask(ANTHROPIC, QUESTION)
                self.assertNotIsInstance(failed.exception, llm.UnavailableError)
                self.assertEqual(llm.spent(), price)
                self.assertEqual(llm.calls_on(saved_files.load_state("usage.json", {}), llm.today()), 1)

    def test_calls_stop_once_the_month_reaches_the_budget(self) -> None:
        from unittest import mock

        from rolecrawl import llm, saved_files

        answer = self.answer(input_tokens=1_000_000, output_tokens=0)
        client = mock.Mock()
        client.beta.messages.create.return_value = answer
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with (
            mock.patch.object(llm, "config", return_value={"monthly_budget": 3}),
            mock.patch.object(ai_anthropic, "client", return_value=client),
            mock.patch.dict(saved_files.SAVED_IN, {"usage.json": Path(tmp.name)}),  # a usage.json of its own
        ):
            llm._ask(ANTHROPIC, QUESTION)  # $2
            llm._ask(ANTHROPIC, QUESTION)  # $4: over, but only known once it's answered
            with self.assertRaises(llm.BudgetError) as stop:
                llm._ask(ANTHROPIC, QUESTION)
        self.assertEqual(client.beta.messages.create.call_count, 2)
        self.assertIn("monthly_budget ($3.00)", str(stop.exception))
        usage = json.loads((Path(tmp.name) / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(usage[llm.month()]["calls"], 2)

    def test_claude_is_called_without_the_state_lock_and_its_cost_is_recorded(self) -> None:
        from unittest import mock

        from rolecrawl import llm, saved_files

        held: list[bool] = []

        def answer(**_: Any) -> Any:
            held.append(saved_files.holding_lock())
            return self.answer(input_tokens=10, output_tokens=0)

        client = mock.Mock()
        client.beta.messages.create.side_effect = answer
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with (
            mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            mock.patch.object(ai_anthropic, "client", return_value=client),
            mock.patch.dict(saved_files.SAVED_IN, {"usage.json": Path(tmp.name)}),
        ):
            llm._ask(ANTHROPIC, QUESTION)
        self.assertEqual(held, [False])
        self.assertEqual(
            json.loads((Path(tmp.name) / "usage.json").read_text(encoding="utf-8"))[llm.month()]["calls"], 1
        )

    def test_a_busy_lock_keeps_a_paid_answer_and_logs_the_cost_left_out(self) -> None:
        from unittest import mock

        from rolecrawl import llm, saved_files

        answer = self.answer(input_tokens=10, output_tokens=0)
        client = mock.Mock()
        client.beta.messages.create.return_value = answer
        with (
            mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            mock.patch.object(ai_anthropic, "client", return_value=client),
            mock.patch.object(llm, "update_state", side_effect=saved_files.busy()),
            self.assertLogs("rolecrawl.llm", "WARNING") as logged,
        ):
            self.addCleanup(llm._uncounted.update, calls=0)  # the busy lock also left this call uncounted
            self.assertEqual(llm._ask(ANTHROPIC, QUESTION), "notes")
        self.assertTrue(any("usage.json is missing" in line for line in logged.output))

    def test_an_account_out_of_credit_stops_the_run_instead_of_failing_each_advert(self) -> None:
        from unittest import mock

        from rolecrawl import llm, review

        client = mock.Mock()
        client.beta.messages.create.side_effect = RuntimeError("Your credit balance is too low to access the API")
        with (
            mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            mock.patch.object(ai_anthropic, "client", return_value=client),
            self.assertRaises(llm.BudgetError),
        ):
            llm._ask(ANTHROPIC, QUESTION)
        from .support import CFG, listing

        with (
            mock.patch.object(llm, "verdict", side_effect=llm.BudgetError("out of credit")),
            self.assertRaises(llm.BudgetError),
        ):
            review.review_one(listing(), CFG, "evidence")


# What Claude Code says when no call can work, by the stop each is and a part of what rolecrawl then says: the texts its
# error reference gives (https://code.claude.com/docs/en/errors, read on 24 December 2026).
STOPS: dict[tuple[str, str], tuple[str, ...]] = {
    ("LimitError", "will work again when it resets"): (
        "You've hit your session limit · resets 3:45pm",
        "You\u2019ve hit your weekly limit · resets Mon 12:00am",  # some of its texts have the curly apostrophe
        "You've hit your Opus limit · resets 3:45pm",
        "You've hit your Sonnet limit · resets 3:45pm",
        "You've hit your limit",
    ),
    ("LimitError", "Some of these limits reset by themselves"): (
        "You've hit your individual usage limit",
        "You've hit your monthly spend limit · raise it at https://claude.ai/settings/usage",
        "You've hit your monthly spend limit · your session limit resets 3:45pm",
        "You've hit your org's monthly spend limit · visit https://claude.ai/admin-settings/usage to raise it",
        "You've hit your channel's monthly spend limit · an org owner or channel manager can raise it",
        "You've hit your team's shared budget · ask your admin to raise it at https://claude.ai/admin-settings/usage",
        "You're out of usage credits. Run /usage-credits to keep using Claude",
        "Usage credits ran out before the response was finished.",
        "This request exceeds your group's budget. Ask your organization's admins to raise it",
        "spend limit reached · resets Dec 1",
        "You have reached your specified API usage limits. You will regain access on 2027-01-01 at 00:00 UTC.",
    ),
    ("LimitError", "This is not your plan's limit"): (
        "API Error: Server is temporarily limiting requests (not your usage limit)",
    ),
    ("LimitError", "Claude, or a gateway on the way to it, takes no more requests for now"): (
        "API Error: Request rejected (429) · this may be a temporary capacity issue.",
        "API Error: Request rejected (429) · Too Many Requests",
        "API Error: 429 words nobody has seen before",
        "spend limit unavailable",
        "upstream rate limit exceeded",
    ),
    ("UnavailableError", "name another model in config.toml"): (
        "API Error: Usage credits required for 1M context · run /usage-credits to turn them on, or /model to switch",
        "Claude stopped here because Fable 5.1 now requires usage credits.",
    ),
    ("UnavailableError", "is too old for the model it was asked for"): (
        "API Error: 400 Claude Code 2.1.219 does not support this model; version 2.1.255 or newer is required. Run ...",
    ),
    ("UnavailableError", "Correct review_model in config.toml, or remove that line to use the default"): (
        "There's an issue with the selected model (sonet). It may not exist or you may not have access to it.",
        "Model \"Sonet\" is not a recognized model id. Did you mean 'claude-sonnet-5'?",
        "Model 'opus' is restricted by your organization's settings. Using claude-sonnet-5-6 instead.",
        "The model sonet is not available on your bedrock deployment.",
    ),
    ("UnavailableError", "Check that it is online"): (
        "Unable to connect to API. Check your internet connection",
        "Unable to connect to API (ECONNREFUSED)",
        "Connection refused — a firewall or proxy may be blocking it (ConnectionRefused)",
        "Can't reach the API server — check your internet or DNS (ENOTFOUND)",
        "No internet route — check your connection or VPN (EHOSTUNREACH)",
        "Couldn't connect through your proxy (ERR_PROXY_TUNNEL) — the proxy refused the tunnel: check its credentials",
        "proxy refused the connection",
        "API Error: Connection error.",
        "SSL certificate verification failed",
        "unable to get local issuer certificate",
        "API Error: Request blocked before it reached Anthropic's API (HTTP 403)",
    ),
    ("UnavailableError", "over in a minute"): (
        "Failed to refresh OAuth token: another Claude Code process is refreshing it or exited mid-refresh.",
        "Could not refresh your login because another Claude Code process is refreshing it (or exited mid-refresh)",
    ),
    ("BudgetError", "out of credit"): (
        "Credit balance is too low",
        "Credit balance too low · Add funds: https://platform.claude.com/settings/billing",
    ),
    ("SignInError", "Claude is signed out"): (
        "Not logged in · Please run /login",
        "Please run /login · API Error: 401 Invalid authentication credentials",
        "Failed to authenticate. API Error: 401 Invalid authentication credentials",
        "Failed to authenticate. API Error: 401 OAuth access token has expired",
        "Failed to authenticate: OAuth session expired and could not be refreshed",
        "Failed to authenticate: this login reached its time limit and cannot be renewed.",
        "Your account does not have access to Claude. Please login again or contact your administrator.",
        "Login expired · Sign in again to continue",
        "Authentication required · Sign in again to continue",
        "Claude login not accepted · Run /login, then try again",
        "Invalid API key · Fix external API key",
        "Invalid auth token · Fix external auth token",
    ),
    ("SignInError", "the person who looks after that can help"): (
        "API Error: 401 words nobody has seen before",
        'AWS credentials expired or invalid · run /login and select "Claude Platform on AWS" · API Error: 401 ...',
        "AWS authentication failed · run `aws sso login --profile myprofile` in another terminal · API Error: 403 ...",
        "Google Cloud credentials expired or invalid · refresh your Google Cloud credentials and retry · API Error: 401 ...",
        "Google Cloud authentication failed · refresh your Google Cloud credentials and retry · API Error: 403 ...",
        "Microsoft Foundry authentication failed · refresh your Foundry credential and retry · API Error: 401 ...",
        "API Error: Could not load AWS credentials · Could not load credentials from any providers.",
        "API Error: Could not load AWS credentials · AWS default-chain credential resolve timed out.",
        "API Error: AWS default-chain credential resolve timed out",
        "API Error: Could not load Google Cloud credentials · invalid_grant.",
        "Cloud gateway session expired — run /login to reconnect.",
        "Cloud gateway https://gateway.example.com no longer accepts this session. Start `claude` and sign in again.",
        "Not signed in to the Cloud gateway — run /login.",
        "Administrator policy requires a Cloud gateway sign-in on this machine, but this session has an API key",
        "Managed settings on this machine configure a Cloud gateway sign-in; run interactive /login to authenticate.",
        "Gateway refused the request · signing in again won't change this · API Error: 403 ...",
        "Your organization's settings need an update. Ask your administrator to fix the API key helper configuration.",
        "Couldn\u2019t load your organization\u2019s settings. Check your connection, then restart Claude Code.",
        "Restart Claude Code to finish signing in.",
        "Claude Code can't use your Claude subscription",
        "Your authentication token belongs to organization",
        "This computer's managed settings require a sign-in to Anthropic",
        "Programs started in a Claude app session can't use the app's sign-in",
        "Not logged in · Run /status for details",
        "no usable credential — see detail",
        "Your apiKeyHelper script is failing · This usually means you need to re-authenticate with your provider",
        "Invalid ANTHROPIC_CUSTOM_HEADERS · Fix the environment variable",
        "Invalid request header from the environment · Fix the environment variable",
        "Could not resolve authentication method. Expected one of apiKey, authToken, credentials, config, or profile",
    ),
    ("UnavailableError", "Signing in again does not help"): (
        "Could not refresh your login: the disk that holds the Claude Code config directory (~/.claude by default) is full",
        "Failed to refresh OAuth token: the disk that holds the Claude Code config directory (~/.claude by default) is full",
    ),
    ("SignInError", "Claude does not accept your account for now"): (
        "Your organization has disabled Claude subscription access for Claude Code · Use an Anthropic API key instead",
        "API Error: 400 This organization has been disabled.",
        "Your account is on hold and can't use Claude Code. View details or appeal: https://claude.ai/restricted",
    ),
}
# What it says when only this question failed, so that the next one is worth asking: by the fault it is.
ORDINARY: dict[ai.Fault, tuple[str, ...]] = {
    ai.Fault.REFUSED: (
        "API Error: Claude Code is unable to respond to this request, which appears to violate our Usage Policy",
        "API Error: Output blocked by content filtering policy",
        "Sonnet 5.6's safeguards flagged this message. Send feedback with /feedback",
        "Opus can\u2019t help with this. Start a new session to continue",
    ),
    ai.Fault.CUT_SHORT: (
        "Prompt is too long",
        "Input is too long for requested model",
        "Request too large",
        "Context limit reached · /compact or /clear to continue",
        "Claude's response exceeded the 32000 output token maximum. To configure this behavior, ...",
    ),
    ai.Fault.SLOW: (
        "Request timed out",
        "Request timed out. Check your internet connection and proxy settings",
        "API Error: Stream idle timeout - no chunks received",
    ),
    ai.Fault.OVERLOADED: (
        "API Error: 500 Internal server error",
        "API Error: 502 Bad Gateway",
        "API Error: Repeated 529 Overloaded errors",
        "Opus is experiencing high load, please use /model to switch to Sonnet",
        "API Error: Server error mid-response. The response above may be incomplete.",
    ),
    ai.Fault.DROPPED: (
        "API Error: Connection lost mid-response. The response above may be incomplete.",
        "API Error: Your computer went to sleep mid-response. The response above may be incomplete.",
        "API Error: Response stalled mid-stream",
        "The response stalled before a response was produced",
        "Connection closed while thinking",
        "Connection lost while your computer was asleep",
        "Connection dropped (ECONNRESET)",
        "Socket is closed",
        "Part of the response never arrived",
    ),
    ai.Fault.UNREADABLE: (
        "API returned an empty or malformed response (HTTP 200) — check for a proxy or gateway intercepting the request.",
        "API Error: No response from API",
    ),
    ai.Fault.BROKEN: ("Something nobody has seen before",),
}


class CannotBeReached(unittest.TestCase):
    """Failures that would repeat for every advert are told apart from one advert's failure."""

    def claude_code(self, stdout: str = "", stderr: str = "") -> Any:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        out = SimpleNamespace(stdout=stdout, stderr=stderr)
        with (
            mock.patch("rolecrawl.ai_program.finished", return_value=out),
        ):
            return llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)

    def test_not_signed_in_says_how_to_sign_in(self) -> None:
        from rolecrawl import llm

        with self.assertRaises(llm.SignInError) as stop:
            self.claude_code(json.dumps({"is_error": True, "result": "Not logged in · Please run /login"}))
        self.assertIn("claude setup-token", str(stop.exception))

    def test_a_usage_limit_is_its_own_kind_of_stop(self) -> None:
        from rolecrawl import llm

        with self.assertRaises(llm.LimitError):
            self.claude_code(json.dumps({"is_error": True, "result": "Claude usage limit reached. Resets at 3pm."}))

    def test_an_ordinary_error_is_not_mistaken_for_one(self) -> None:
        from rolecrawl import llm

        for fault, texts in ORDINARY.items():
            for said in texts:
                with self.subTest(said):
                    with self.assertRaises(llm.ClaudeError) as stop:
                        self.claude_code(json.dumps({"is_error": True, "result": said}))
                    self.assertIs(type(stop.exception), llm.ClaudeError)
                    self.assertIs(stop.exception.fault, fault)

    def test_each_text_claude_code_documents_stops_the_run_with_its_own_reason(self) -> None:
        for (kind, words), texts in STOPS.items():
            for said in texts:
                with self.subTest(said), mock.patch("rolecrawl.ai_claude_code.time.sleep"):
                    with self.assertRaises(llm.UnavailableError) as stop:
                        self.claude_code(json.dumps({"is_error": True, "subtype": "success", "result": said}))
                    self.assertIs(type(stop.exception), getattr(llm, kind))
                    self.assertIn(words, str(stop.exception))

    def test_the_status_of_an_answer_tells_the_reason_when_its_words_are_new(self) -> None:
        from rolecrawl import llm

        for status, kind in ((401, llm.SignInError), (402, llm.BudgetError), (429, llm.LimitError)):
            answer = {
                "is_error": True,
                "subtype": "success",
                "api_error_status": status,
                "result": "Words not seen yet",
            }
            with self.subTest(status):
                with self.assertRaises(kind) as told:
                    self.claude_code(json.dumps(answer))
                self.assertNotIn("Words not seen yet", str(told.exception))
                self.assertEqual(told.exception.said, "Words not seen yet")
        for status in (500, 502, 503, 529):
            with self.subTest(status), self.assertRaises(llm.ClaudeError) as stop:
                self.claude_code(json.dumps({"is_error": True, "api_error_status": status, "result": "New words"}))
            self.assertIs(stop.exception.fault, ai.Fault.OVERLOADED)

    def test_a_sign_in_another_claude_code_renews_is_tried_once_more_in_the_same_call(self) -> None:
        from types import SimpleNamespace

        renewing = "Failed to refresh OAuth token: another Claude Code process is refreshing it or exited mid-refresh."
        refused = SimpleNamespace(stdout=json.dumps({"is_error": True, "result": renewing}), stderr="")
        answer = SimpleNamespace(stdout=json.dumps({"structured_output": {"a": "b"}}), stderr="")
        for answers, counted in (([refused, answer], 1), ([refused, refused], 0)):
            own_state_folder(self)
            with (
                self.subTest(counted=counted),
                mock.patch("rolecrawl.ai_program.finished", side_effect=answers) as run,
                mock.patch("rolecrawl.ai_claude_code.time.sleep") as wait,
            ):
                if counted:
                    found = llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
                    self.assertEqual(found, {"a": "b"})
                else:
                    with self.assertRaises(llm.UnavailableError) as stop:
                        llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
                    self.assertNotIn("signed out", str(stop.exception))
                self.assertEqual(run.call_count, 2)
                wait.assert_called_once_with(ai_claude_code.RENEW_WAIT)
                self.assertEqual(llm.calls_on(saved_files.load_state("usage.json", {}), llm.today()), counted)

    def test_a_timeout_never_carries_the_prompt_into_a_note_or_an_alert(self) -> None:
        import subprocess
        from unittest import mock

        from rolecrawl import llm

        late = subprocess.TimeoutExpired(["claude", "-p", "--system-prompt", "SECRET RULES"], 600)
        with (
            mock.patch("rolecrawl.ai_program.finished", side_effect=late),
            self.assertRaises(llm.ClaudeError) as stop,
        ):
            llm.verdict("SECRET RULES", "advert", {"type": "object"}, by=ON_YOUR_PLAN, timeout=600)
        self.assertEqual(str(stop.exception), "Claude took too long to answer, so the call was stopped.")
        self.assertEqual((stop.exception.fault, stop.exception.said), (ai.Fault.SLOW, ""))

    def test_a_call_to_claude_code_is_given_the_time_limit_asked_for(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        done = SimpleNamespace(stdout=json.dumps({"structured_output": {"a": {}}}), stderr="")
        with (
            mock.patch("rolecrawl.ai_program.finished", return_value=done) as run,
        ):
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN, timeout=123)
        self.assertEqual(run.call_args.kwargs["timeout"], 123)

    def test_claude_code_missing_says_what_to_install(self) -> None:
        from unittest import mock

        from rolecrawl import llm

        with (
            mock.patch("rolecrawl.ai_program.finished", side_effect=FileNotFoundError("claude")),
            self.assertRaises(llm.SignInError) as stop,
        ):
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertIn("is missing where rolecrawl runs", str(stop.exception))


class EveryAnswerIsChecked(unittest.TestCase):
    """Each answer in a form is held to it, whatever the AI, and one that does not fit is asked for once more."""

    FORM: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "greeting": {"type": "string"},
            "fit": {"type": "string", "enum": ["High", "Not stated"]},
            "sure": {"type": "boolean"},
            "parts": {
                "type": "array",
                "items": {"type": "object", "properties": {"want": {"type": "string"}}, "required": ["want"]},
            },
        },
        "required": ["greeting", "fit", "sure", "parts"],
    }
    GOOD: ClassVar[dict[str, Any]] = {"greeting": "Dear Sam", "fit": "High", "sure": True, "parts": [{"want": "Go"}]}
    LACKING: ClassVar[dict[str, Any]] = {k: v for k, v in GOOD.items() if k != "greeting"}
    # An answer, and what rolecrawl says is wrong with it. Nothing of the answer itself is in that.
    WRONG: ClassVar[tuple[tuple[Any, str], ...]] = (
        (LACKING, "it has no greeting"),
        ({"fit": "High", "sure": True, "parts": []}, "it has no greeting"),
        ({"greeting": "SECRET"}, "it has no fit, sure, parts"),
        (GOOD | {"greeting": None}, "greeting is not text"),
        (GOOD | {"sure": "SECRET"}, "sure is not true or false"),
        (GOOD | {"fit": "SECRET"}, "fit is none of its choices"),
        (GOOD | {"parts": "SECRET"}, "parts is not a list"),
        (GOOD | {"parts": [{"want": "Go"}, "SECRET"]}, "number 2 of parts is not an object"),
        (GOOD | {"parts": [{"want": "Go"}, {}]}, "number 2 of parts has no want"),
        (["SECRET"], "it is not an object"),
        ("SECRET", "it is not JSON"),
        ("", "it is empty"),
    )

    def test_a_quotation_mark_that_was_escaped_twice_has_no_backslash_left(self) -> None:
        answer = {"greeting": 'The \\"4Cs\\", in C:\\dir', "parts": [{"want": "a \\\\\u201cb\\\\\u201d"}]}
        found = llm.usable(json.dumps(answer), {"type": "object"})
        self.assertEqual(found, {"greeting": 'The "4Cs", in C:\\dir', "parts": [{"want": "a \u201cb\u201d"}]})
        self.assertEqual(llm.usable('Markdown \\"as it came\\"', None), 'Markdown \\"as it came\\"')

    def asked(self, *answers: Any) -> tuple[Any, list[str]]:
        """What a verdict gives when Claude Code answers so, and each prompt it was sent."""
        own_state_folder(self)
        said = [a if isinstance(a, str) else json.dumps(a) for a in answers]
        done = [SimpleNamespace(stdout=json.dumps({"result": text}), stderr="") for text in said]
        found: Any
        with (
            mock.patch("rolecrawl.ai_program.finished", side_effect=done) as run,
        ):
            try:
                found = llm.verdict("rules", "the advert", self.FORM, by=ON_YOUR_PLAN)
            except llm.ClaudeError as e:
                found = e
        return found, [call.kwargs["input"] for call in run.call_args_list]

    def test_one_that_fits_is_asked_for_once(self) -> None:
        found, prompts = self.asked(self.GOOD)
        self.assertEqual((found, prompts), (self.GOOD, ["the advert"]))

    def test_one_that_does_not_fit_is_asked_for_once_more_and_told_what_was_wrong(self) -> None:
        for wrong, why in self.WRONG:
            with self.subTest(why):
                found, (first, second) = self.asked(wrong, self.GOOD)
                self.assertEqual(found, self.GOOD)
                self.assertEqual(first, "the advert")
                self.assertTrue(second.startswith("the advert\n\n"))
                self.assertIn(why, second)
                self.assertNotIn("SECRET", second)
                self.assertEqual(llm.calls_on(saved_files.load_state("usage.json", {}), llm.today()), 2)

    def test_the_second_try_needs_room_in_the_day_and_without_it_you_hear_of_the_limit(self) -> None:
        for by in (ON_YOUR_PLAN, ON_THE_API):
            with self.subTest(by.provider.name), mock.patch.object(llm, "calls_limit", return_value=1):
                own_state_folder(self)
                lacking = SimpleNamespace(
                    stop_reason="end_turn",
                    content=[SimpleNamespace(type="text", text="{}")],
                    container=None,
                    usage=None,
                )
                with (
                    mock.patch.object(ai_anthropic, "send", return_value=lacking) as sent,
                    mock.patch(
                        "rolecrawl.ai_program.finished",
                        return_value=SimpleNamespace(stdout='{"result": "{}"}', stderr=""),
                    ) as started,
                    self.assertRaises(llm.CallLimitError),
                ):
                    llm.verdict("rules", "the advert", self.FORM, by=by)
                self.assertEqual(sent.call_count + started.call_count, 1)
                self.assertEqual(llm.calls_on(saved_files.load_state("usage.json", {}), llm.today()), 1)

    def test_only_an_answer_that_is_there_is_asked_for_again(self) -> None:
        for stdout, stderr, code, fault in (
            ("Not JSON", "", 0, ai.Fault.UNREADABLE),
            ("", "", -2, ai.Fault.DROPPED),
            ("", "Interrupted", 130, ai.Fault.DROPPED),
            ("", "node: No such file or directory", 127, ai.Fault.BROKEN),
            ("", "", 1, ai.Fault.BROKEN),
            ("", "Not logged in. Please run /login", 1, ai.Fault.SIGNED_OUT),
        ):
            with self.subTest(stdout=stdout, stderr=stderr, code=code), self.assertRaises(ai.Failed) as stop:
                ai_claude_code.read_answer(subprocess.CompletedProcess(["claude"], code, stdout, stderr))
            self.assertIs(stop.exception.fault, fault)
            if fault is ai.Fault.BROKEN:
                self.assertTrue(stop.exception.said)  # ai-error.log always has something to show

    def test_one_that_does_not_fit_twice_fails_with_what_is_wrong(self) -> None:
        for wrong, why in self.WRONG:
            with self.subTest(why):
                found, prompts = self.asked(wrong, wrong, self.GOOD)
                self.assertEqual(len(prompts), 2)
                self.assertIs(type(found), llm.ClaudeError)
                self.assertIs(found.fault, ai.Fault.UNREADABLE)
                self.assertEqual(str(found), f"Claude's answer did not have the form rolecrawl asked for: {why}.")

    def test_a_choice_in_other_letters_is_taken_as_the_form_spells_it(self) -> None:
        found, prompts = self.asked(self.GOOD | {"fit": " not STATED\n"})
        self.assertEqual((found, len(prompts)), (self.GOOD | {"fit": "Not stated"}, 1))

    def test_another_failure_is_not_tried_again_here(self) -> None:
        own_state_folder(self)
        late = subprocess.TimeoutExpired(["claude"], 240)
        with (
            mock.patch("rolecrawl.ai_program.finished", side_effect=late) as run,
            self.assertRaises(llm.ClaudeError),
        ):
            llm.verdict("rules", "the advert", self.FORM, by=ON_YOUR_PLAN)
        self.assertEqual(run.call_count, 1)

    def test_an_answer_the_api_says_does_not_match_is_asked_for_once_more_and_both_are_paid_for(self) -> None:
        own_state_folder(self)

        def answer(stop_reason: str, *texts: str) -> Any:
            used = SimpleNamespace(input_tokens=1_000_000, output_tokens=0)
            blocks = [SimpleNamespace(type="text", text=text) for text in texts]
            return SimpleNamespace(stop_reason=stop_reason, content=blocks, usage=used)

        fake = mock.MagicMock()
        # The last text that holds anything is the answer: one can come before it, and an empty one after
        good = answer("end_turn", "Here it is.", json.dumps(self.GOOD), "")
        fake.beta.messages.create.side_effect = [answer("schema_enforcement_failed", '{"gree'), good]
        with (
            mock.patch.object(ai_anthropic, "client", return_value=fake),
        ):
            self.assertEqual(llm.verdict("rules", "the advert", self.FORM, by=ON_THE_API), self.GOOD)
        month = saved_files.load_state("usage.json", {})[llm.month()]
        self.assertEqual((month["calls"], month["calls_by_day"][llm.today().isoformat()]), (2, 2))

    def test_research_in_a_form_is_checked_too(self) -> None:
        own_state_folder(self)
        done = [
            SimpleNamespace(stdout=json.dumps({"structured_output": a}), stderr="") for a in (self.LACKING, self.GOOD)
        ]
        with (
            mock.patch("rolecrawl.ai_program.finished", side_effect=done),
        ):
            self.assertEqual(llm.research("rules", "Acme", self.FORM, by=ON_YOUR_PLAN), self.GOOD)

    def test_a_piece_of_writing_that_came_back_empty_is_an_error(self) -> None:
        own_state_folder(self)
        done = SimpleNamespace(stdout=json.dumps({"result": " \n"}), stderr="")
        with (
            mock.patch("rolecrawl.ai_program.finished", return_value=done),
            self.assertRaises(llm.ClaudeError) as stop,
        ):
            llm.writing("rules", "prompt", by=ON_YOUR_PLAN)
        self.assertIs(stop.exception.fault, ai.Fault.UNREADABLE)

    def test_every_form_uses_only_what_every_ai_takes_and_asks_for_every_field(self) -> None:
        """What an AI's own check of a form accepts differs, and this much they all do."""
        forms = [
            value
            for module in (review, research, draft)
            for value in vars(module).values()
            if isinstance(value, dict) and value.get("type") == "object"
        ]
        self.assertEqual(len(forms), 5)

        def walk(form: dict[str, Any]) -> None:
            self.assertLessEqual(set(form), {"type", "properties", "required", "items", "enum", "description"})
            self.assertIn(form["type"], llm.KINDS)
            self.assertEqual(sorted(form.get("required", ())), sorted(form.get("properties", {})))
            for part in [*form.get("properties", {}).values(), *([form["items"]] if "items" in form else [])]:
                walk(part)

        for form in (*forms, review.schema(places.country(CFG))):
            walk(form)


class WhatTheAISaid(unittest.TestCase):
    """What an AI says when it fails can quote anything, so rolecrawl tells you why in words of its own."""

    SAID = "usage limit for sk-ant-SECRET, /home/alex/evidence.md, You are reviewing adverts for Alex"

    def test_no_message_repeats_it_and_one_file_and_the_error_keep_it(self) -> None:
        kept = own_state_folder(self) / "logs" / "ai-error.log"
        with mock.patch.object(saved_files, "LOGS", kept.parent):
            for fault in ai.Fault:
                own = fault in (ai.Fault.MISSING, ai.Fault.BLOCKED)  # those two hold rolecrawl's own words beside it
                for provider in ai.PROVIDERS.values():
                    with self.subTest(fault=fault, provider=provider.name):
                        failed = ai.Failed(fault, "Do this.", said=self.SAID) if own else ai.Failed(fault, self.SAID)
                        e = llm.explained(provider, failed, QUESTION)
                        for part in ("SECRET", "/home/alex", "Alex"):
                            self.assertNotIn(part, str(e))
                        self.assertNotRegex(str(e), r"[{}]|\.\.|\s\s")
                        self.assertEqual((e.fault, e.said), (fault, self.SAID))
                        self.assertIn(self.SAID, kept.read_text(encoding="utf-8"))
                        self.assertEqual(isinstance(e, llm.UnavailableError), fault not in ai.ONE_QUESTION)

    def test_an_error_rolecrawl_does_not_know_says_where_its_words_are(self) -> None:
        own_state_folder(self)
        e = llm.explained(CLAUDE_CODE, ai.Failed(ai.Fault.BROKEN, "New words"), QUESTION)
        self.assertRegex(
            str(e), r"^Claude reported an error that rolecrawl does not know\. What it said is in .*ai-error\.log\.$"
        )

    def test_a_folder_that_cannot_be_written_to_changes_nothing_else(self) -> None:
        with mock.patch.object(files, "write_text", side_effect=PermissionError("no")):
            e = llm.explained(CLAUDE_CODE, ai.Failed(ai.Fault.LIMIT, "You've hit your limit"), QUESTION)
        self.assertIsInstance(e, llm.LimitError)

    def test_a_limit_keeps_the_time_it_resets_and_nothing_else(self) -> None:
        for said, when in (
            ("You've hit your session limit · resets 3:45pm", " (resets 3:45pm)"),
            ("You've hit your weekly limit · resets Mon 12:00am", " (resets Mon 12:00am)"),
            ("You've hit your weekly limit · resets Dec 27, 3pm (Europe/London)", " (resets Dec 27, 3pm)"),
            ("You've hit your limit · resets at 9am /home/alex", " (resets at 9am)"),
            ("Claude usage limit reached. Resets /home/alex", ""),
            ("You've hit your limit", ""),
        ):
            with self.subTest(said):
                e = llm.explained(CLAUDE_CODE, ai.Failed(ai.Fault.LIMIT, said), QUESTION)
                self.assertEqual(
                    str(e), f"Claude's usage limit is reached for now{when}. Calls will work again when it resets."
                )

    def test_an_unknown_model_names_the_setting_that_holds_it(self) -> None:
        for settings, name in (
            ({"review_model": "sonet"}, "review_model"),
            ({"review_model": "sonnet", "draft_model": "sonet"}, "draft_model"),
            ({"review_model": "sonnet", "research_model": "sonet", "draft_model": "opus"}, "research_model"),
            ({"review_model": "sonet", "research_model": "sonet"}, "review_model and research_model"),
        ):
            with self.subTest(name), mock.patch.object(llm, "config", return_value=settings):
                e = llm.explained(CLAUDE_CODE, ai.Failed(ai.Fault.NO_MODEL), replace(QUESTION, model="sonet"))
                line = "that line" if " and " not in name else "those lines"
                self.assertEqual(
                    str(e),
                    f'Claude has no model called "sonet", or your account cannot use it. Correct {name} in '
                    f"config.toml, or remove {line} to use the default.",
                )

    def test_a_model_of_rolecrawls_choice_the_account_cannot_use_names_the_setting_to_fill_in(self) -> None:
        for settings, name in (({}, "review_model"), ({"draft_provider": "anthropic"}, "draft_model")):
            with self.subTest(name), mock.patch.object(llm, "config", return_value=settings):
                row = ANTHROPIC if settings else CLAUDE_CODE
                said = str(llm.explained(row, ai.Failed(ai.Fault.NO_MODEL), QUESTION))
                self.assertIn(f"Set {name} in config.toml to a model that it has.", said)

    def test_a_batch_stops_at_a_model_the_ai_does_not_have_and_none_of_it_is_counted(self) -> None:
        evidence = own_state_folder(self) / "Evidence.md"
        evidence.write_text("Builds websites.", encoding="utf-8")
        unknown = "There's an issue with the selected model (sonet). It may not exist or you may not have access to it."
        done = SimpleNamespace(stdout=json.dumps({"is_error": True, "result": unknown}), stderr="")
        with (
            mock.patch("rolecrawl.ai_program.finished", return_value=done) as run,
            self.assertRaises(llm.UnavailableError),
        ):
            review.review([listing() for _ in range(12)], CFG | {"review_model": "sonet", "evidence_file": evidence})
        self.assertLessEqual(run.call_count, 3)  # those that were under way when the first was refused
        self.assertEqual(llm.calls_on(saved_files.load_state("usage.json", {}), llm.today()), 0)


class BeforeAnythingIsSent(unittest.TestCase):
    """What rolecrawl refuses itself, so that nothing goes out and no call of the day is used up."""

    def refused(self, call: Callable[[llm.Chosen], object], **fields: Any) -> llm.ClaudeError:
        own_state_folder(self)
        with (
            made_up_ai(**fields),
            mock.patch.object(ai, "ask", side_effect=AssertionError("it was asked")),
            self.assertRaises(llm.ClaudeError) as stop,
        ):
            call(llm.chosen({"ai_provider": "robin"}, "review"))
        self.assertEqual(llm.calls_on(saved_files.load_state("usage.json", {}), llm.today()), 0)
        return stop.exception

    def test_a_question_longer_than_reaches_the_ai_whole_is_not_sent(self) -> None:
        long = self.refused(lambda by: llm.writing("rules", "é" * 50, by=by), longest=100)
        self.assertNotIsInstance(long, llm.UnavailableError)  # it is about this one question
        self.assertIs(long.fault, ai.Fault.CUT_SHORT)
        self.assertIn("Robin", str(long))

    def test_an_ai_that_cannot_search_is_never_given_research(self) -> None:
        said = self.refused(lambda by: llm.research("rules", "Acme", by=by), web=False)
        self.assertIsInstance(said, llm.UnavailableError)
        self.assertIn("research_provider", str(said))


class TheApisOwnFailures(unittest.TestCase):
    """Each failure of the API's package is one of the faults, read from its status and its words."""

    def test_each_is_told_by_its_status_and_words(self) -> None:
        def refused(status: int | None, words: str) -> Exception:
            e = RuntimeError(words)
            if status:
                e.status_code = status  # type: ignore[attr-defined]  # as the package's own errors have it
            return e

        unknown = "Error code: 404 - {'type': 'error', 'error': {'type': 'not_found_error', 'message': 'model: sonet'}}"
        for error, fault in (
            (refused(404, unknown), ai.Fault.NO_MODEL),
            (refused(None, "Connection error."), ai.Fault.UNREACHED),
            (refused(None, "Request timed out."), ai.Fault.SLOW),
            (refused(529, "Error code: 529 - {'error': {'type': 'overloaded_error'}}"), ai.Fault.OVERLOADED),
            (refused(503, "Error code: 503"), ai.Fault.OVERLOADED),
            (refused(400, "prompt is too long: 215000 tokens > 200000 maximum"), ai.Fault.CUT_SHORT),
            (refused(413, "Error code: 413 - {'error': {'type': 'request_too_large'}}"), ai.Fault.CUT_SHORT),
            (refused(401, "Error code: 401 - {'error': {'type': 'authentication_error'}}"), ai.Fault.SIGNED_OUT),
            (refused(400, "Error code: 400 - new words"), ai.Fault.BROKEN),
            (TypeError("create() got an unexpected keyword argument 'fallbacks'"), ai.Fault.BROKEN),
        ):
            client = mock.Mock()
            client.beta.messages.create.side_effect = error
            with (
                self.subTest(str(error)),
                mock.patch.object(ai_anthropic, "client", return_value=client),
                self.assertRaises(ai.Failed) as stop,
            ):
                ai_anthropic.ask(ANTHROPIC, QUESTION)
            self.assertIs(stop.exception.fault, fault)

    def test_each_way_an_answer_ends_early_is_its_fault(self) -> None:
        for stop_reason, fault in (
            ("refusal", ai.Fault.REFUSED),
            ("max_tokens", ai.Fault.CUT_SHORT),
            ("model_context_window_exceeded", ai.Fault.CUT_SHORT),
            ("schema_enforcement_failed", ai.Fault.UNREADABLE),
        ):
            answer = SimpleNamespace(stop_reason=stop_reason, stop_details=None, content=[], usage=None)
            client = mock.Mock()
            client.beta.messages.create.return_value = answer
            with (
                self.subTest(stop_reason),
                mock.patch.object(ai_anthropic, "client", return_value=client),
                self.assertRaises(ai.Failed) as stop,
            ):
                ai_anthropic.ask(ANTHROPIC, QUESTION)
            self.assertIs(stop.exception.fault, fault)


class SwitchedOff(unittest.TestCase):
    """With ROLECRAWL_NO_AI set, as in every test but those with a stand-in, no AI is started, asked or counted."""

    def test_the_tests_set_it(self) -> None:
        source = (files.ROOT / "tests/__init__.py").read_text(encoding="utf-8")
        self.assertIn('os.environ["ROLECRAWL_NO_AI"] = "1"', source)

    def test_neither_way_to_claude_is_taken_and_nothing_is_counted(self) -> None:
        anthropic = mock.Mock()
        for by in (ON_YOUR_PLAN, ON_THE_API):
            own_state_folder(self)
            with (
                self.subTest(by.provider.name),
                mock.patch.dict(os.environ, {"ROLECRAWL_NO_AI": "1", "ANTHROPIC_API_KEY": FAKE_KEY}),
                mock.patch.dict(sys.modules, {"anthropic": anthropic}),
                mock.patch.object(ai_anthropic, "client_for", ai_anthropic.client_for.__wrapped__),
                mock.patch("rolecrawl.ai_program.finished") as run,
            ):
                for call, more in ((llm.verdict, [{"type": "object"}]), (llm.writing, []), (llm.research, [])):
                    with self.assertRaisesRegex(llm.UnavailableError, "ROLECRAWL_NO_AI is set"):
                        call("rules", "prompt", *more, by=by)
                run.assert_not_called()
                anthropic.Anthropic.assert_not_called()
                self.assertEqual(llm.calls_on(saved_files.load_state("usage.json", {}), llm.today()), 0)


class WhetherClaudeAnswers(unittest.TestCase):
    """The short question the watcher asks once a pause is over, before it moves a card."""

    ALL = ("review", "drafts", "research", "write-up")

    def ask(self, *answers: Any, **settings: str) -> tuple[llm.UnavailableError | None, mock.Mock]:
        with mock.patch.object(llm, "writing", side_effect=answers) as asked:
            return llm.out_of_reach(CFG | settings, self.ALL), asked

    def test_each_model_the_settings_name_is_asked_once_and_the_first_refusal_is_the_answer(self) -> None:
        stop, asked = self.ask("OK", "OK", review_model="sonnet", draft_model="opus", research_model="")
        self.assertIsNone(stop)
        self.assertEqual([call.kwargs["by"].model for call in asked.call_args_list], ["sonnet", "opus"])
        limit = llm.LimitError("You've hit your Opus limit")
        stop, asked = self.ask("OK", limit, review_model="sonnet", draft_model="opus", research_model="haiku")
        self.assertIs(stop, limit)
        self.assertEqual(asked.call_count, 2)

    def test_an_ordinary_failure_or_a_mistake_in_the_settings_lets_the_work_find_out(self) -> None:
        for wrong in (llm.ClaudeError("API Error: 500"), SystemExit("config.toml has mistakes")):
            with self.subTest(type(wrong).__name__):
                self.assertIsNone(self.ask(wrong, draft_model="", research_model="")[0])

    def test_the_question_holds_nothing_of_yours_is_given_no_tool_and_counts_once_answered(self) -> None:
        from types import SimpleNamespace

        out = SimpleNamespace(stdout=json.dumps({"result": "OK"}), stderr="")
        own_state_folder(self)
        with (
            mock.patch("rolecrawl.ai_program.finished", return_value=out) as run,
        ):
            self.assertIsNone(llm.out_of_reach(CFG | {"draft_model": "", "research_model": ""}, self.ALL))
            self.assertEqual(llm.calls_on(saved_files.load_state("usage.json", {}), llm.today()), 1)
            out.stdout = json.dumps({"is_error": True, "result": "You've hit your weekly limit"})
            self.assertIsInstance(
                llm.out_of_reach(CFG | {"draft_model": "", "research_model": ""}, self.ALL), llm.LimitError
            )
            self.assertEqual(
                llm.calls_on(saved_files.load_state("usage.json", {}), llm.today()), 1
            )  # a refusal is not one
        self.assertEqual(run.call_count, 2)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        sent = f"{cmd[cmd.index('--system-prompt') + 1]} {run.call_args.kwargs['input']}"
        self.assertEqual(sent, "Answer with the word OK, and nothing else. Do you answer?")


class BlockedSites(unittest.TestCase):
    """LinkedIn, Indeed, Glassdoor and Levels.fyi are blocked from research on both backends, not only on the API."""

    def test_claude_code_research_is_denied_every_blocked_site_and_its_subdomains(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        out = SimpleNamespace(stdout=json.dumps({"result": "notes"}), stderr="")
        with (
            mock.patch("rolecrawl.ai_program.finished", return_value=out) as run,
        ):
            llm.research("rules", "research Acme", by=ON_YOUR_PLAN)
        cmd = run.call_args.args[0]
        denied = cmd[cmd.index("--disallowedTools") + 1 :]
        for site in sites.NEVER_READ:
            with self.subTest(site):
                self.assertIn(f"WebFetch(domain:{site})", denied)
                self.assertIn(f"WebFetch(domain:*.{site})", denied)

        def refused(host: str) -> bool:
            """As Claude Code matches a rule: a leading *. is any subdomain, and another * the text between two dots."""
            rules = [re.escape(r.removeprefix("WebFetch(domain:").removesuffix(")")) for r in denied if "domain:" in r]
            return any(re.fullmatch(re.sub(r"^\\\*\\\.", r".+\.", r).replace(r"\*", r"[^.]*"), host) for r in rules)

        for host in ("www.glassdoor.nl", "glassdoor.co.nz", "nl.indeed.com", "www.linkedin.com.br", "indeed.fr"):
            with self.subTest(host):
                self.assertTrue(refused(host))
        for host in ("glassdoor.example.com", "www.glassdoor.example.com", "acme.example", "levels.nl"):
            with self.subTest(host):
                self.assertFalse(refused(host))


class WritingWithNoTools(unittest.TestCase):
    """llm.writing, which holds your evidence in deep research, is granted no tool on either backend."""

    def test_claude_code_writing_is_started_with_every_tool_turned_off(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        out = SimpleNamespace(stdout=json.dumps({"result": "## What they want most\n\nA table."}), stderr="")
        with (
            mock.patch("rolecrawl.ai_program.finished", return_value=out) as run,
        ):
            md = llm.writing("rules", "evidence and findings", by=ON_YOUR_PLAN)
        self.assertEqual(md, "## What they want most\n\nA table.")
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")  # no built-in tool at all
        self.assertEqual(cmd.count("--tools"), 1)
        for flag in ("--allowedTools", "--allowed-tools", "--mcp-config", "--json-schema", "WebSearch", "WebFetch"):
            with self.subTest(flag):
                self.assertNotIn(flag, cmd)
        self.assertIn("--strict-mcp-config", cmd)  # and no MCP server from your own Claude Code settings
        self.assertEqual(run.call_args.kwargs["input"], "evidence and findings")

    def test_api_writing_sends_no_tools_and_counts_as_one_call(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm, saved_files

        done = SimpleNamespace(
            stop_reason="end_turn",
            content=[
                SimpleNamespace(type="text", text="## Gaps for the letter\n\n"),
                SimpleNamespace(type="text", text="One."),
            ],
            usage=SimpleNamespace(input_tokens=10, output_tokens=5, server_tool_use=None),
        )
        fake = mock.MagicMock()
        fake.beta.messages.create.return_value = done
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with (
            mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            mock.patch.object(ai_anthropic, "client", return_value=fake),
            mock.patch.dict(saved_files.SAVED_IN, {"usage.json": Path(tmp.name)}),
        ):
            md = llm.writing("rules", "evidence and findings", by=ON_THE_API, effort="high")
        self.assertEqual(md, "## Gaps for the letter\n\nOne.")
        fake.beta.messages.create.assert_called_once()
        sent = fake.beta.messages.create.call_args.kwargs
        for key in ("tools", "tool_choice", "container", "mcp_servers"):
            with self.subTest(key):
                self.assertNotIn(key, sent)
        self.assertEqual(sent["messages"], [{"role": "user", "content": "evidence and findings"}])
        self.assertEqual(
            json.loads((Path(tmp.name) / "usage.json").read_text(encoding="utf-8"))[llm.month()]["calls"], 1
        )

    def test_api_writing_that_runs_out_of_tokens_is_an_error(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        fake = mock.MagicMock()
        fake.beta.messages.create.return_value = SimpleNamespace(stop_reason="max_tokens", content=[], usage=None)
        with (
            mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            mock.patch.object(ai_anthropic, "client", return_value=fake),
            self.assertRaises(llm.ClaudeError),
        ):
            llm.writing("rules", "evidence", by=ON_THE_API)


class OnlyWhatRolecrawlSends(unittest.TestCase):
    """Each claude -p carries only what rolecrawl sends: no CLAUDE.md, memory, hooks or plugins of yours.

    Decision 0011 lists what Claude Code adds by itself and what turns each off.
    """

    ISOLATION: ClassVar[list[str]] = [
        "--strict-mcp-config",
        "--no-session-persistence",
        "--setting-sources",
        "project",
        "--disable-slash-commands",
        "--settings",
        json.dumps(
            {
                "disableAllHooks": True,
                "disableClaudeAiConnectors": True,
                "pluginConfigs": {
                    "cc-plugin-agents-md@builtin": {"options": {"instructionFiles": "managed-only"}},
                    "agents-md@builtin": {"options": {"instructionFiles": "managed-only"}},
                },
            }
        ),
    ]

    def call(
        self, kind: str, effect: Any = None, env: dict[str, str] | None = None
    ) -> tuple[list[str], dict[str, str], Path, dict[str, Any]]:
        """One faked call of `kind`: its command, its environment, its working folder, and what was in that folder.

        `env` stands in for the pipeline's environment, from which the call's own is built.
        """
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        seen: dict[str, Any] = {}

        def run(cmd: list[str], **kwargs: Any) -> Any:
            folder = Path(kwargs["cwd"])
            seen.update(cmd=cmd, env=kwargs["env"], cwd=folder, during=folder.is_dir())
            if folder.is_dir():
                seen.update(contents=sorted(folder.iterdir()), mode=folder.stat().st_mode & 0o777)
            if effect:
                raise effect
            return SimpleNamespace(stdout=json.dumps({"result": "notes", "structured_output": {"a": {}}}), stderr="")

        with (
            mock.patch("rolecrawl.ai_program.finished", side_effect=run),
            mock.patch.object(
                ai_program,
                "environment",
                return_value=(env or ai_program.ENV) | {"CLAUDE_CODE_PLUGIN_DIRS": "/somewhere/plugins"},
            ),
        ):
            try:
                if kind == "verdict":
                    llm.verdict("RULES", "advert", ClaudeBackends.SCHEMA, by=ON_YOUR_PLAN)
                elif kind == "writing":
                    llm.writing("RULES", "evidence", by=ON_YOUR_PLAN)
                else:
                    llm.research("RULES", "research Acme", by=ON_YOUR_PLAN)
            except llm.ClaudeError:
                if not effect:
                    raise
        return seen["cmd"], seen["env"], seen["cwd"], seen

    def test_a_verdict_is_given_the_exact_command_with_no_tools_and_nothing_of_yours(self) -> None:
        cmd, _, _, _ = self.call("verdict")
        expected = [CLAUDE, "-p", "--output-format", "json", "--model", "sonnet", "--tools", "", "--system-prompt"]
        expected += ["RULES", *self.ISOLATION, "--json-schema", json.dumps(ClaudeBackends.SCHEMA)]
        self.assertEqual(cmd, expected)

    def test_research_is_given_the_exact_command_with_only_web_tools_and_nothing_of_yours(self) -> None:

        cmd, _, _, _ = self.call("research")
        start = [CLAUDE, "-p", "--output-format", "json", "--model", "sonnet"]
        limit = ["--max-turns", str(ai_claude_code.MAX_TURNS)]
        self.assertEqual(
            cmd, [*start, *ai_claude_code.CC_WEB, *limit, "--append-system-prompt", "RULES", *self.ISOLATION]
        )
        self.assertEqual(cmd[cmd.index("--tools") + 1], "WebSearch,WebFetch")

    def test_writing_is_given_the_exact_command_with_no_tools_and_nothing_of_yours(self) -> None:
        cmd, _, _, _ = self.call("writing")
        start = [CLAUDE, "-p", "--output-format", "json", "--model", "sonnet", "--tools", ""]
        self.assertEqual(cmd, [*start, "--system-prompt", "RULES", *self.ISOLATION])

    def test_every_call_turns_off_memory_and_instruction_files_and_keeps_the_headless_mark(self) -> None:
        for kind in ("verdict", "research", "writing"):
            with self.subTest(kind):
                _, env, _, _ = self.call(kind)
                self.assertEqual(env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"], "1")
                self.assertEqual(env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"], "1")
                self.assertEqual(env["CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS"], "1")
                self.assertEqual(env["CLAUDE_CODE_DISABLE_ATTACHMENTS"], "1")
                self.assertEqual(env["ROLECRAWL_HEADLESS"], "1")
                self.assertFalse("CLAUDE_CODE_PLUGIN_DIRS" in env)  # never assertNotIn: it would print the environment

    def test_sign_in_is_left_where_claude_code_looks_for_it(self) -> None:

        signed_in = {"HOME": "/home/someone", "CLAUDE_CODE_OAUTH_TOKEN": "token", "CLAUDE_CONFIG_DIR": "/elsewhere"}
        env = ai_claude_code.claude_env(ai_program.ENV | signed_in)
        for name, value in signed_in.items():
            self.assertEqual(env[name], value)
        self.assertNotIn("--bare", self.ISOLATION)

    def test_every_call_runs_in_a_new_empty_folder_outside_your_own(self) -> None:
        from tests.support import CFG

        project = Path(files.__file__).resolve().parents[2]
        mine = [project, Path(CFG["vault"]).resolve()]
        folders = []
        for kind in ("verdict", "research", "writing"):
            with self.subTest(kind):
                _, _, cwd, seen = self.call(kind)
                self.assertTrue(seen["during"])
                # On Windows the file that says the folder is in use lies in it, as a folder cannot be locked there
                self.assertEqual([p.name for p in seen["contents"]], ["in-use"] if sys.platform == "win32" else [])
                for own in mine:
                    self.assertFalse(cwd.resolve().is_relative_to(own), f"{cwd} is inside {own}")
                self.assertFalse(cwd.exists())
                folders.append(cwd)
        self.assertEqual(len(set(folders)), 3)

    @posix_only("Windows has no file modes")
    def test_every_calls_folder_is_private(self) -> None:
        for kind in ("verdict", "research", "writing"):
            with self.subTest(kind):
                self.assertEqual(self.call(kind)[3]["mode"], 0o700)

    @posix_only("Windows keeps the temporary folder in your profile, a known limit in the threat model")
    def test_every_calls_folder_is_outside_your_home_folder(self) -> None:
        for kind in ("verdict", "research", "writing"):
            with self.subTest(kind):
                cwd = self.call(kind)[2]
                self.assertFalse(cwd.resolve().is_relative_to(Path.home().resolve()), f"{cwd} is in your home")

    def test_every_calls_folder_is_in_the_temporary_folder_with_instruction_files_kept_out(self) -> None:
        # What holds wherever the temporary folder is, inside your home folder too: on Windows, or with TMPDIR there.
        for kind in ("verdict", "research", "writing"):
            with self.subTest(kind):
                cmd, env, cwd, _ = self.call(kind)
                self.assertEqual(cwd.parent.resolve(), Path(tempfile.gettempdir()).resolve())
                self.assertEqual(env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"], "1")  # CLAUDE.md files above it
                settings = json.loads(cmd[cmd.index("--settings") + 1])
                options = [config["options"]["instructionFiles"] for config in settings["pluginConfigs"].values()]
                self.assertEqual(options, ["managed-only", "managed-only"])  # AGENTS.md and rule files above it
                self.assertEqual(cmd[cmd.index("--setting-sources") + 1], "project")  # whose folder is the empty one

    def test_the_folder_is_removed_when_claude_times_out(self) -> None:
        import subprocess

        _, _, cwd, seen = self.call("verdict", effect=subprocess.TimeoutExpired(["claude"], 1))
        self.assertTrue(seen["during"])
        self.assertFalse(cwd.exists())

    def test_the_prose_check_keeps_the_environment_it_had(self) -> None:

        self.assertFalse("CLAUDE_CODE_DISABLE_CLAUDE_MDS" in ai_program.ENV)

    def test_a_token_renewed_in_the_key_file_reaches_the_next_call_without_a_restart(self) -> None:
        out = SimpleNamespace(stdout=json.dumps({"result": "notes"}), stderr="")
        for token in (FAKE_SIGN_IN, f"{FAKE_SIGN_IN}-renewed", ""):  # as the watcher does when you change the file
            with (
                self.subTest(token[-8:]),
                mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": token}),
                mock.patch("rolecrawl.ai_program.finished", return_value=out) as run,
            ):
                if not token:
                    del os.environ["CLAUDE_CODE_OAUTH_TOKEN"]
                llm.writing("RULES", "evidence", by=ON_YOUR_PLAN)
                got = run.call_args.kwargs["env"].get("CLAUDE_CODE_OAUTH_TOKEN")
                self.assertTrue(got == (token or None), "another token")  # prints no value

    # The pipeline's environment without any credential of the machine running the tests. What a test asserts on
    # is built from it, so a failure can never print a real key.
    # A gateway of the machine's is left out too, so whether Claude Code would get it plays no part.
    BASE: ClassVar[dict[str, str]] = {
        k: v for k, v in ai_program.ENV.items() if k not in (*files.ENV_NAMES, *ai_claude_code.GATEWAY)
    }
    LOADED: ClassVar[dict[str, str]] = {
        "ANTHROPIC_API_KEY": FAKE_KEY,
        "ANTHROPIC_AUTH_TOKEN": FAKE_BEARER,
        "CLAUDE_CODE_OAUTH_TOKEN": FAKE_SIGN_IN,
    }

    def settings_folder(self, env_file: bytes | None = None) -> Any:
        """A settings folder of the test's own, with `env_file` as its key file: patch it in with `with`."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        if env_file is not None:
            Path(tmp.name, "env").write_bytes(env_file)
        return mock.patch.dict(os.environ, {"ROLECRAWL_HOME": tmp.name})

    def assert_no_api_credential(self, env: dict[str, str]) -> None:
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            self.assertFalse(name in env, f"{name} reaches Claude Code")

    def test_no_api_key_or_bearer_token_ever_reaches_claude_code_and_the_oauth_token_does(self) -> None:
        for kind in ("verdict", "research", "writing"):
            with self.subTest(kind):
                _, env, _, _ = self.call(kind, env=self.BASE | self.LOADED)
                self.assert_no_api_credential(env)
                self.assertEqual(env.get("CLAUDE_CODE_OAUTH_TOKEN"), FAKE_SIGN_IN)  # the server's sign-in

    def test_no_program_is_given_any_ai_s_key_whatever_environment_its_module_asks_for(self) -> None:
        keys = [name for row in ai.PROVIDERS.values() for name in row.keys]
        self.assertIn("ANTHROPIC_API_KEY", keys)
        env = ai_program.ENV | dict.fromkeys(keys, FAKE_KEY) | {"KEPT": "yes"}
        for row in ai.PROVIDERS.values():
            if not row.program:
                continue
            with (
                self.subTest(row.name),
                mock.patch("rolecrawl.ai_program.finished") as run,
            ):
                ai_program.run(row, [f"/bin/{row.program}"], "", env=env, timeout=1)
            given = run.call_args.kwargs["env"]
            self.assertEqual(sorted(given.keys() & set(keys)), [])
            self.assertEqual(given["KEPT"], "yes")

    def test_only_the_api_credentials_and_their_gateway_are_left_out_and_every_other_variable_is_unchanged(
        self,
    ) -> None:
        gateway = {"ANTHROPIC_BASE_URL": "https://gateway.example.test", "ANTHROPIC_CUSTOM_HEADERS": "X-Team: fake"}
        without = ai_claude_code.claude_env(self.BASE | self.LOADED | gateway)
        expected = ai_claude_code.claude_env(self.BASE | {"CLAUDE_CODE_OAUTH_TOKEN": FAKE_SIGN_IN})
        self.assertTrue(without == expected, "a variable other than the API credentials and their gateway changed")
        self.assertTrue(list(without) == list(expected), "the variables changed order")

    def test_a_key_exported_in_your_shell_with_no_key_file_never_reaches_claude_code(self) -> None:
        with self.settings_folder():
            self.assert_no_api_credential(ai_claude_code.claude_env(self.BASE | {"ANTHROPIC_API_KEY": "exported-0000"}))

    def test_a_watcher_s_key_is_kept_out_after_the_key_file_changes_under_it(self) -> None:
        # The watcher loaded the old key when it started; the file now holds another. Its commands inherit the old one.
        with self.settings_folder(f"ANTHROPIC_API_KEY={FAKE_KEY}-new\n".encode()):
            self.assert_no_api_credential(ai_claude_code.claude_env(self.BASE | {"ANTHROPIC_API_KEY": FAKE_KEY}))

    def test_a_key_systemd_loaded_from_a_key_file_rolecrawl_cannot_read_is_kept_out(self) -> None:
        with self.settings_folder(b"ANTHROPIC_API_KEY=" + FAKE_KEY.encode() + b"\xff\n"):
            self.assert_no_api_credential(ai_claude_code.claude_env(self.BASE | {"ANTHROPIC_API_KEY": FAKE_KEY}))

    def test_a_key_systemd_reads_differently_from_rolecrawl_is_kept_out(self) -> None:
        # systemd joins quotes in the middle of a value: ab"cd" loads as abcd, which rolecrawl reads as ab"cd".
        with self.settings_folder(b'ANTHROPIC_API_KEY=ab"cd"\n'):
            self.assert_no_api_credential(ai_claude_code.claude_env(self.BASE | {"ANTHROPIC_API_KEY": "abcd"}))

    def test_a_key_from_a_key_file_in_another_settings_folder_is_kept_out(self) -> None:
        # The unit names the folder schedule ran with; this process resolves another, with no key file in it.
        with self.settings_folder():
            self.assert_no_api_credential(ai_claude_code.claude_env(self.BASE | {"ANTHROPIC_API_KEY": FAKE_KEY}))

    GATEWAY: ClassVar[dict[str, str]] = {
        "ANTHROPIC_BASE_URL": "https://gateway.example.test",
        "ANTHROPIC_CUSTOM_HEADERS": "X-Team: fake",
    }

    def test_with_a_token_left_out_its_gateway_address_and_headers_are_left_out_too(self) -> None:
        # Else the subscription sign-in would go to the gateway the token was meant for.
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            with self.subTest(name):
                env = ai_claude_code.claude_env(self.BASE | self.GATEWAY | {name: FAKE_KEY})
                for gone in ("ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS", name):
                    self.assertFalse(gone in env, f"{gone} reaches Claude Code")

    def test_with_no_token_set_a_gateway_address_and_headers_are_kept(self) -> None:
        for env in (self.BASE | self.GATEWAY, self.BASE | self.GATEWAY | {"ANTHROPIC_API_KEY": ""}):
            got = ai_claude_code.claude_env(env)
            for name, value in self.GATEWAY.items():
                self.assertEqual(got.get(name), value)

    def test_the_pipeline_s_own_environment_keeps_the_gateway_address_and_headers(self) -> None:
        pipeline = self.BASE | self.GATEWAY | {"ANTHROPIC_AUTH_TOKEN": FAKE_BEARER}
        ai_claude_code.claude_env(pipeline)
        for name, value in self.GATEWAY.items():
            self.assertEqual(pipeline.get(name), value)

    def test_a_program_that_is_no_ai_is_given_no_key_and_no_token(self) -> None:
        with mock.patch.dict(os.environ, self.LOADED), mock.patch.dict(ai_program.ENV, self.LOADED):
            self.assertTrue(self.LOADED.items() <= ai_program.environment().items(), "a key is missing")
            given = ai_program.environment(credentials=False)
        self.assertFalse(
            any(name in given for name in self.LOADED)
        )  # never assertNotIn: it would print the environment
        self.assertEqual(given["ROLECRAWL_HEADLESS"], "1")

    def test_the_api_backend_s_client_still_gets_the_key_from_the_key_file(self) -> None:
        from types import SimpleNamespace

        seen: dict[str, str | None] = {}

        def made(**_: Any) -> Any:
            seen["key"] = os.environ.get("ANTHROPIC_API_KEY")  # where the anthropic package reads it
            seen["url"] = os.environ.get("ANTHROPIC_BASE_URL")  # and its address
            return SimpleNamespace()

        with self.settings_folder(f"ANTHROPIC_API_KEY={FAKE_KEY}\n".encode()), mock.patch.dict(os.environ):
            for name in files.ENV_NAMES:  # a key you exported plays no part
                os.environ.pop(name, None)
            os.environ["ANTHROPIC_BASE_URL"] = self.GATEWAY["ANTHROPIC_BASE_URL"]
            files.load_env(files.env_file())
            with mock.patch.dict(sys.modules, {"anthropic": SimpleNamespace(Anthropic=made)}):
                ai_anthropic.client_for.cache_clear()
                self.addCleanup(ai_anthropic.client_for.cache_clear)
                ai_anthropic.client()
        self.assertEqual(seen.get("key"), FAKE_KEY)
        self.assertEqual(seen.get("url"), self.GATEWAY["ANTHROPIC_BASE_URL"])


class TheKeyThatIsSetNow(unittest.TestCase):
    """The watcher reads the key file again when it changes, so a client is made for the key of the moment."""

    def test_a_new_key_gives_a_new_client_and_the_same_key_the_same_one(self) -> None:
        made: list[str | None] = []

        def client(**_: Any) -> object:
            made.append(os.environ.get("ANTHROPIC_API_KEY"))
            return object()

        self.addCleanup(ai_anthropic.client_for.cache_clear)
        ai_anthropic.client_for.cache_clear()
        with mock.patch.dict(sys.modules, {"anthropic": SimpleNamespace(Anthropic=client)}):
            for key in (FAKE_KEY, FAKE_KEY, f"{FAKE_KEY}-new"):
                with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": key}):
                    ai_anthropic.client()
        self.assertTrue(made == [FAKE_KEY, f"{FAKE_KEY}-new"], f"{len(made)} clients were made")


class KeyLeftUnused(unittest.TestCase):
    """The one line that says an API key is set but unused on the claude-code backend, and how to use it."""

    def setUp(self) -> None:
        clean = {k: v for k, v in os.environ.items() if k not in files.ENV_NAMES}
        patch = mock.patch.dict(os.environ, clean, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def signed_out(self, backend: str) -> str:
        """The stop a signed-out answer gives on `backend`."""
        said = "Not logged in · Please run /login"
        fault = ai.fault_in(said, None, ai_anthropic.SIGNS)
        return str(
            llm.explained(CLAUDE_CODE if backend == "claude-code" else ANTHROPIC, ai.Failed(fault, said), QUESTION)
        )

    def signed_out_call(self) -> str:
        """The stop a call to Claude Code gives when it answers that nobody is signed in."""
        from types import SimpleNamespace

        said = json.dumps({"is_error": True, "result": "Not logged in · Please run /login"})
        with (
            mock.patch("rolecrawl.ai_program.finished", return_value=SimpleNamespace(stdout=said, stderr="")),
            self.assertRaises(llm.SignInError) as stop,
        ):
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        return str(stop.exception)

    def test_a_key_or_bearer_token_from_anywhere_is_named_as_unused(self) -> None:
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            with self.subTest(name), mock.patch.dict(os.environ, {name: FAKE_KEY}):
                self.assertTrue(ai_claude_code.key_unused({}))

    def test_a_key_that_one_step_uses_is_not_called_unused(self) -> None:
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": FAKE_KEY}):
            for setting in ("draft_provider", "research_provider"):
                self.assertFalse(ai_claude_code.key_unused({"ai_provider": "claude-code", setting: "anthropic"}))

    def test_no_key_an_empty_one_or_only_the_oauth_token_is_not(self) -> None:
        self.assertFalse(ai_claude_code.key_unused({}))
        for extra in ({"ANTHROPIC_API_KEY": ""}, {"CLAUDE_CODE_OAUTH_TOKEN": FAKE_SIGN_IN}):
            with self.subTest(list(extra)), mock.patch.dict(os.environ, extra):
                self.assertFalse(ai_claude_code.key_unused({}))

    def test_signed_out_on_claude_code_with_a_key_set_says_how_to_use_it_once_and_names_no_value(self) -> None:
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": FAKE_KEY}):
            said = self.signed_out_call()
        self.assertEqual(said.count(ai_claude_code.KEY_UNUSED), 1)
        self.assertTrue(said.endswith(ai_claude_code.KEY_UNUSED))
        self.assertNotIn(FAKE_KEY, said)

    def test_signed_out_without_a_key_or_on_the_api_says_nothing_of_it(self) -> None:
        self.assertNotIn(ai_claude_code.KEY_UNUSED, self.signed_out("claude-code"))
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": FAKE_KEY}):
            said = self.signed_out("api")
        self.assertNotIn(ai_claude_code.KEY_UNUSED, said)
        self.assertNotIn(FAKE_KEY, said)

    def test_signed_out_on_the_api_names_both_credentials_it_takes(self) -> None:
        said = self.signed_out("api")
        self.assertIn("set ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN where rolecrawl runs", said)

    def test_the_api_with_neither_credential_set_says_where_to_make_a_key_and_where_to_put_it(self) -> None:
        from types import SimpleNamespace

        ai_anthropic.client_for.cache_clear()
        self.addCleanup(ai_anthropic.client_for.cache_clear)
        with (
            mock.patch.dict(sys.modules, {"anthropic": SimpleNamespace(Anthropic=lambda **_: None)}),
            self.assertRaises(ai.Failed) as stop,
        ):
            ai_anthropic.client()
        self.assertIs(stop.exception.fault, ai.Fault.NO_KEY)
        words = str(llm.explained(ANTHROPIC, stop.exception, QUESTION))
        self.assertEqual(
            words,
            'rolecrawl is set to use "anthropic", which needs a key, and ANTHROPIC_API_KEY is not set. Make a key at '
            "https://platform.claude.com/keys/api-keys, then put ANTHROPIC_API_KEY=<key> in "
            f"{ui.short(files.env_file())}.",
        )

    def test_the_line_says_how_to_use_the_key(self) -> None:
        self.assertEqual(
            ai_claude_code.KEY_UNUSED,
            "You have an API key or token set, which Claude Code is not given. "
            'To use it with the Anthropic API, set ai_provider = "anthropic" in config.toml.',
        )


class FindingClaudeCode(unittest.TestCase):
    """Claude Code is started by the full path files.program_path finds, never by bare name (standards.md, Starting a program)."""

    @posix_only("nvm's own layout, which rolecrawl searches on Linux and macOS only")
    def test_claude_code_only_in_an_nvm_folder_is_started_by_its_full_path(self) -> None:
        import subprocess
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as tmp:
            nvm, bare = Path(tmp, "nvm"), Path(tmp, "bin")
            node_bin = nvm / "versions" / "node" / "v22.1.0" / "bin"
            node_bin.mkdir(parents=True)
            bare.mkdir()
            claude = node_bin / "claude"
            files.write_text(claude, "#!/bin/sh\n")
            claude.chmod(0o755)
            # In a child process, so ai_program.ENV is built on import from a bare PATH, as a scheduled run's is.
            done = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "from rolecrawl import ai, ai_program; print(ai_program.find(ai.PROVIDERS['claude-code']))",
                ],
                env=os.environ | {"NVM_DIR": str(nvm), "PATH": str(bare), "PYTHONPATH": str(files.SHIPPED.parent)},
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
                check=True,
            )
            self.assertEqual(done.stdout.strip(), str(claude))
            out = SimpleNamespace(stdout=json.dumps({"result": "notes"}), stderr="")
            with (
                mock.patch.object(ai_program, "find", FIND),
                mock.patch.dict(ai_program.ENV, {"PATH": str(node_bin)}),
                mock.patch("rolecrawl.ai_program.finished", return_value=out) as run,
            ):
                llm.writing("rules", "evidence", by=ON_YOUR_PLAN)
        self.assertEqual(run.call_args.args[0][:2], [str(claude), "-p"])

    def test_nvm_s_folder_is_searched_off_windows_only(self) -> None:
        with tempfile.TemporaryDirectory() as nvm:
            Path(nvm, "versions", "node", "v22.1.0", "bin").mkdir(parents=True)
            for platform, expected in (("linux", 1), ("darwin", 1), ("win32", 0)):
                with (
                    self.subTest(platform),
                    mock.patch.object(sys, "platform", platform),
                    mock.patch.dict(os.environ, {"NVM_DIR": nvm}),
                ):
                    self.assertEqual(len(ai_program.node_dirs()), expected)

    def test_a_claude_exe_in_the_folder_you_started_in_is_passed_over_on_windows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            on_path = str(Path(tmp, "claude.exe"))

            def which(name: str, **_: object) -> str | None:  # as Windows does: here first, then PATH
                return {"claude": "claude.EXE", "claude.exe": "claude.exe", on_path: on_path}.get(name)

            with (
                mock.patch.object(sys, "platform", "win32"),
                mock.patch("rolecrawl.files.shutil.which", side_effect=which),
                mock.patch.dict(ai_program.ENV, {"PATH": tmp}),
            ):
                self.assertEqual(find_claude(), on_path)

    def test_an_npm_install_on_windows_stops_with_how_to_install_claude_exe(self) -> None:
        for name in ("claude.cmd", "claude.bat"):
            there = {name: str(Path(tempfile.gettempdir(), name))}
            with (
                self.subTest(name),
                mock.patch.object(sys, "platform", "win32"),
                mock.patch(
                    "rolecrawl.files.shutil.which", side_effect=lambda asked, there=there, **_: there.get(asked)
                ),
                self.assertRaises(llm.SignInError) as stop,
            ):
                find_claude()
            self.assertEqual(
                str(stop.exception),
                f"Claude Code here is an npm install. Only {name} is here, which rolecrawl cannot start safely: "
                "it needs claude.exe. Install Claude Code with its Windows installer, which gives claude.exe: "
                "irm https://claude.ai/install.ps1 | iex",
            )
        native = str(Path(tempfile.gettempdir(), "claude.exe"))
        with (
            mock.patch.object(sys, "platform", "win32"),
            mock.patch("rolecrawl.files.shutil.which", return_value=native),
        ):
            self.assertEqual(find_claude(), native)

    @windows_only("the real search, with the current folder first, is Windows' own")
    def test_on_windows_the_real_search_refuses_claude_cmd_and_takes_claude_exe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(ai_program.ENV, {"PATH": tmp}):
            files.write_text(Path(tmp, "claude.cmd"), "@echo off\n")
            with self.assertRaises(llm.SignInError) as stop:
                find_claude()
            self.assertIn("Only claude.cmd is here", str(stop.exception))
            Path(tmp, "claude.exe").write_bytes(b"MZ")
            self.assertEqual(Path(find_claude()).name.lower(), "claude.exe")

    def test_the_search_uses_the_path_claude_code_is_given(self) -> None:
        with mock.patch("rolecrawl.files.shutil.which", return_value=CLAUDE) as which:
            self.assertEqual(find_claude(), CLAUDE)
        name = "claude.exe" if sys.platform == "win32" else "claude"
        which.assert_called_once_with(name, path=ai_program.ENV["PATH"])
        given = ai_claude_code.claude_env(ai_program.environment())
        self.assertEqual(given["PATH"], ai_program.ENV["PATH"])

    def test_claude_code_found_nowhere_stops_before_it_is_started_and_gives_its_count_back(self) -> None:
        with (
            mock.patch.object(ai_program, "find", FIND),
            mock.patch("rolecrawl.files.shutil.which", return_value=None),
            mock.patch("rolecrawl.ai_program.finished") as run,
            mock.patch.object(scratch, "folder") as made,
            mock.patch.object(llm, "give_back") as given_back,
            mock.patch.object(llm, "count_call", return_value=True),
            self.assertRaises(llm.SignInError) as stop,
        ):
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertEqual(str(stop.exception), MISSING)
        run.assert_not_called()
        made.assert_not_called()
        given_back.assert_called_once()

    def test_answers_are_read_as_utf8_with_any_bad_byte_replaced(self) -> None:
        code = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read() + bytes([255])); sys.exit(3)"
        done = ai_program.finished(
            [sys.executable, "-c", code], input="£5 café", timeout=60, env=dict(os.environ), cwd=Path.cwd()
        )
        self.assertEqual((done.returncode, done.stdout, done.stderr), (3, "£5 café\ufffd", ""))


class NodeForHooks(unittest.TestCase):
    """A scheduled run starts with a bare PATH, so the newest Node from nvm is added for Claude Code and the prose check."""

    def test_the_newest_node_wins_by_version_number_not_by_name(self) -> None:
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as nvm:
            for v in ("v9.11.2", "v22.1.0", "v18.20.4"):
                Path(nvm, "versions/node", v, "bin").mkdir(parents=True)
            self.assertEqual(ai_program.newest_node(Path(nvm)), [str(Path(nvm, "versions/node/v22.1.0/bin"))])
            self.assertEqual(ai_program.newest_node(Path(nvm, "elsewhere")), [])

    def test_nvm_dir_says_where_nvm_keeps_node(self) -> None:
        import os
        from pathlib import Path
        from unittest import mock

        with mock.patch.dict(os.environ, {"NVM_DIR": "/opt/nvm"}):
            self.assertEqual(ai_program.nvm_dir(), Path("/opt/nvm"))
        with mock.patch.dict(os.environ, {"NVM_DIR": ""}):
            self.assertEqual(ai_program.nvm_dir(), Path.home() / ".nvm")


class DailyCallLimit(unittest.TestCase):
    """max_calls_per_day counts every call to Claude on both backends, before it is made (decision 0010)."""

    DAY = (2026, 12, 21)

    def setUp(self) -> None:
        from datetime import date
        from unittest import mock

        from rolecrawl import llm, saved_files

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        self.settings: dict[str, Any] = {"max_calls_per_day": 2, "monthly_budget": 0}
        self.day = date(*self.DAY)
        for patch in (
            mock.patch.dict(saved_files.SAVED_IN, {"usage.json": self.state}),  # a usage.json of its own
            mock.patch.object(llm, "config", side_effect=lambda: self.settings),
            mock.patch.object(llm, "today", side_effect=lambda: self.day),
            mock.patch.object(llm, "month", side_effect=lambda: f"{self.day:%Y-%m}"),
            mock.patch.dict(llm._uncounted, {"calls": 0}),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def usage(self) -> dict[str, Any]:
        path = self.state / "usage.json"
        found: dict[str, Any] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        return found

    def save(self, log: dict[str, Any]) -> None:
        (self.state / "usage.json").write_text(json.dumps(log), encoding="utf-8")

    def counted(self) -> int:
        from rolecrawl import llm

        return llm.calls_on(self.usage(), self.day)

    def claude_code(self, answer: dict[str, Any] | None = None) -> Any:
        from types import SimpleNamespace
        from unittest import mock

        out = SimpleNamespace(
            stdout=json.dumps(answer or {"structured_output": {"a": {}}, "result": "notes"}), stderr=""
        )
        run = mock.patch("rolecrawl.ai_program.finished", return_value=out)
        started = run.start()
        self.addCleanup(run.stop)
        return started

    def api(self, *answers: Any) -> Any:
        from types import SimpleNamespace
        from unittest import mock

        done = SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text='{"a": {}}')],
            container=None,
            usage=None,
        )
        fake = mock.MagicMock()
        fake.beta.messages.create.side_effect = [*answers, done]
        for patch in (mock.patch.object(ai_anthropic, "client", return_value=fake),):
            patch.start()
            self.addCleanup(patch.stop)
        return fake.beta.messages.create

    def test_a_call_the_day_limit_stops_leaves_no_folder_behind(self) -> None:
        from unittest import mock

        from rolecrawl import llm

        self.claude_code()
        llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        llm.research("rules", "Acme", by=ON_YOUR_PLAN)
        with (
            mock.patch.object(scratch, "folder", wraps=scratch.folder) as made,
            self.assertRaises(llm.CallLimitError),
        ):
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        made.assert_not_called()

    def test_a_call_past_the_day_limit_is_refused_before_claude_is_reached(self) -> None:
        from rolecrawl import llm

        run = self.claude_code()
        llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        llm.research("rules", "Acme", by=ON_YOUR_PLAN)
        with self.assertRaises(llm.CallLimitError) as stop:
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(self.counted(), 2)
        self.assertIsInstance(stop.exception, llm.BudgetError)  # every caller already stops or pauses on it
        self.assertEqual(
            str(stop.exception),
            "today's limit of 2 calls to the AI is reached. Calls start again at midnight, local time, "
            "or raise max_calls_per_day in config.toml.",
        )

    def test_every_kind_of_call_counts_once_on_both_backends(self) -> None:
        from types import SimpleNamespace

        from rolecrawl import llm

        self.settings["max_calls_per_day"] = 0
        paused = SimpleNamespace(stop_reason="pause_turn", content=[], container=None, usage=None)
        calls: list[tuple[str, Any]] = [
            ("claude-code verdict", lambda: llm.verdict("r", "p", {"type": "object"}, by=ON_YOUR_PLAN)),
            ("claude-code research", lambda: llm.research("r", "p", by=ON_YOUR_PLAN)),
            ("claude-code writing", lambda: llm.writing("r", "p", by=ON_YOUR_PLAN)),
            ("claude-code bare", lambda: llm._ask(CLAUDE_CODE, QUESTION)),
            ("api verdict", lambda: llm.verdict("r", "p", {"type": "object"}, by=ON_THE_API)),
            ("api research of three requests", lambda: llm.research("r", "p", by=ON_THE_API)),
            ("api writing", lambda: llm.writing("r", "p", by=ON_THE_API)),
            ("api bare request", lambda: llm._ask(ANTHROPIC, QUESTION)),
        ]
        for name, call in calls:
            with self.subTest(name):
                if name.startswith("claude-code"):
                    self.claude_code()
                else:
                    self.api(paused, paused) if "three" in name else self.api()
                before = self.counted()
                call()
                self.assertEqual(self.counted(), before + 1)

    def test_no_module_reaches_an_ai_except_inside_the_count(self) -> None:
        problems = [
            problem
            for path in sorted((files.ROOT / "src/rolecrawl").rglob("*.py"))
            for problem in ways_to_an_ai(path.read_text(encoding="utf-8"), path.name)
        ]
        self.assertEqual(problems, [])

    def test_the_scan_finds_each_way_round_the_count(self) -> None:
        samples = {
            "a command built in one function and run in another": (
                "def build():\n    return ['claude', '-p']\ndef go():\n    subprocess.run(build())\n"
            ),
            "a tuple": "def go():\n    subprocess.run(('claude', '-p'))\n",
            "a name found on the path": "def go():\n    subprocess.run([shutil.which('claude'), '-p'])\n",
            "the path rolecrawl finds": "def go():\n    subprocess.run([ai_program.find(provider), '-p'])\n",
            "the name in the table": "def go(provider):\n    subprocess.run([provider.program, '-p'])\n",
            "a shell string": "def go():\n    os.system('claude -p hello')\n",
            "another SDK method": "def go(api):\n    api.beta.messages.batches.create()\n",
            "the client reached from another module": "def go():\n    ai_anthropic.client().completions.create()\n",
            "the SDK imported elsewhere": "import anthropic\n",
            "module-level code": "subprocess.run(['claude'])\n",
            "a lambda": "go = lambda: subprocess.run(['claude'])\n",
            "the table's own ask": "def go():\n    ai.ask(provider, question)\n",
            "an AI's module": "def go():\n    ai_claude_code.ask(provider, question)\n",
            "the runner": "def go():\n    ai_program.run(provider, command, '', env={}, timeout=1)\n",
            "the sender": "def go():\n    ai_anthropic.send(model='x')\n",
            "the table's own ask, by its name alone": "from .ai import ask\n",
            "the same, by another name": "from rolecrawl.ai import ask as go\n",
            "everything in the table": "from .ai import *\n",
            "the table by another name": "from . import ai as table\ndef go():\n    table.ask(provider, question)\n",
            "the table by its full name": "import rolecrawl.ai\ndef go():\n    rolecrawl.ai.ask(provider, question)\n",
            "the runner, by its name alone": "from .ai_program import find, run\n",
            "the start inside the runner": "def go():\n    ai_program.finished(command, input='', timeout=1)\n",
            "the sender, by its name alone": "from .ai_anthropic import send\n",
            "the client, by its name alone": "from .ai_anthropic import client\n",
            "an ask handed to a thread": "def go(pool):\n    pool.submit(ai.ask, provider, question)\n",
            "an ask kept for later": "def go():\n    later = ai.ask\n    later(provider, question)\n",
            "an AI's module by its name in a string": "def go():\n    import_module('.ai_anthropic', __package__)\n",
        }
        for name, source in samples.items():
            with self.subTest(name):
                self.assertNotEqual(ways_to_an_ai(source, "other.py"), [])
        for name, source in {
            "a program started by an AI's own module": "def ask():\n    subprocess.run(command)\n",
            "a request sent by an AI's own module": "import urllib.request\n",
            "a socket opened by an AI's own module": "from http import client\n",
            "one function of a module": "from subprocess import run\n",
            "a module by another name": "import subprocess as sp\ndef ask():\n    sp.run(command)\n",
            "a program started without waiting": (
                "import asyncio\nasync def ask():\n    await asyncio.create_subprocess_exec('x')\n"
            ),
            "a start handed to a thread": "def ask(pool):\n    pool.submit(subprocess.run, command)\n",
            "a start by way of os": "import os\ndef ask():\n    os.execv('/bin/x', ['x'])\n",
            "os.system, by its name alone": "from os import system\n",
            "httpx": "import httpx\n",
            "requests": "def ask():\n    import requests\n",
            "rolecrawl's own fetch": "from . import common\ndef ask():\n    common.get('https://example.com')\n",
            "that fetch, by its name alone": "from .common import get\n",
            "a module found by its name": "from importlib import import_module\n",
            "the same, without an import": "def ask():\n    __import__('subprocess').run(command)\n",
            "by way of another module": "from . import files\ndef ask():\n    files.subprocess.run(command)\n",
            "a request sent past the guard": (
                "from . import ai_http\ndef ask():\n    ai_http.exchange(provider, '/x', None, {}, 1.0)\n"
            ),
            "a connection by way of the module that may": (
                "from . import ai_http\ndef ask():\n    ai_http.http.client.HTTPSConnection('example.com')\n"
            ),
        }.items():
            with self.subTest(name):
                self.assertNotEqual(ways_to_an_ai(source, "ai_other.py"), [])

    def test_the_scan_finds_a_connection_that_a_module_allowed_to_import_one_opens(self) -> None:
        with mock.patch.dict(AI_IMPORTS_OF, {"ai_other.py": {"http.client", "socket", "urllib.request"}}):
            self.assertEqual(
                ways_to_an_ai("import http.client\nimport socket\nimport urllib.request\n", "ai_other.py"), []
            )
            for source in (
                "import http.client\ndef ask():\n    http.client.HTTPSConnection('ai.example')\n",
                "import urllib.request as web\ndef ask():\n    web.urlopen('https://ai.example')\n",
                "import socket\ndef ask():\n    socket.create_connection(('ai.example', 443))\n",
            ):
                with self.subTest(source):
                    self.assertNotEqual(ways_to_an_ai(source, "ai_other.py"), [])

    def test_the_scan_finds_a_guard_taken_away(self) -> None:
        counted = "            with counted_request():\n                answer = ai.ask(provider, asked)\n"
        off = "    if switched_off():\n        raise Failed(Fault.OFF)\n"
        for module, name, before, after in (
            ("llm.py", "the count taken away", counted, counted.replace("with counted_request()", "if True")),
            (
                "llm.py",
                "a second request outside the count",
                counted,
                counted + "            ai.ask(provider, asked)\n",
            ),
            ("llm.py", "an ask handed on from inside the count", counted, counted.replace("ai.ask(", "go(ai.ask, ")),
            ("ai_program.py", "the switch taken away from programs", off, ""),
            ("ai_anthropic.py", "the switch taken away from the API", off, ""),
            ("ai_http.py", "the switch taken away from services", off, ""),
            (
                "ai_http.py",
                "a request sent by another of its functions",
                "def bearer(key: str) -> dict[str, str]:\n",
                "def bearer(key: str) -> dict[str, str]:\n    http.client.HTTPSConnection('example.com')\n",
            ),
        ):
            source = (files.SHIPPED / module).read_text(encoding="utf-8")
            with self.subTest(name):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(ways_to_an_ai(source.replace(before, after), module), [])

    def test_every_module_that_can_start_or_send_has_a_guard_that_the_scan_reads(self) -> None:
        reach = {file for file, _, kind in AI_ALLOWED if kind in ("start", "sdk") and is_ai_layer(file)}
        self.assertEqual(set(SENDERS), reach)

    def test_zero_means_no_limit_and_calls_are_still_counted(self) -> None:
        from rolecrawl import llm

        self.settings["max_calls_per_day"] = 0
        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 10_000}}})
        self.claude_code()
        llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertEqual(self.counted(), 10_001)

    def test_a_settings_file_without_the_key_gets_the_default_of_400(self) -> None:
        from rolecrawl import llm, settings

        self.settings.pop("max_calls_per_day")
        self.assertEqual(llm.calls_limit(), 400)
        self.assertEqual(settings.SETTINGS["max_calls_per_day"].default, 400)
        self.assertNotIn("max_calls_per_day", settings.problems({}))

    def test_the_count_starts_again_on_the_next_local_day(self) -> None:
        from datetime import date

        from rolecrawl import llm

        self.claude_code()
        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 2}}})
        with self.assertRaises(llm.CallLimitError):
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.day = date(2026, 12, 22)  # midnight passed, even in the middle of a run
        llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertEqual(self.usage()["2026-12"]["calls_by_day"], {"2026-12-21": 2, "2026-12-22": 1})

    def test_earlier_months_lose_their_day_counts_and_keep_their_spend(self) -> None:
        from datetime import date

        from rolecrawl import llm

        self.day = date(2027, 1, 1)
        self.save(
            {
                "2026-12": {
                    "usd": 1.5,
                    "calls": 3,
                    "input_tokens": 9,
                    "output_tokens": 4,
                    "calls_by_day": {"2026-12-31": 7},
                }
            }
        )
        self.claude_code()
        llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertEqual(
            self.usage(),
            {
                "2026-12": {"usd": 1.5, "calls": 3, "input_tokens": 9, "output_tokens": 4},
                "2027-01": {"calls_by_day": {"2027-01-01": 1}},
            },
        )
        self.assertEqual(llm.spent("2026-12"), 1.5)

    def test_an_older_usage_file_keeps_its_spend_and_takes_the_day_count_beside_it(self) -> None:
        from rolecrawl import llm

        self.save({"2026-12": {"usd": 1.5, "calls": 3, "input_tokens": 9, "output_tokens": 4}})
        self.api()
        llm.verdict("rules", "advert", {"type": "object"}, by=ON_THE_API)
        llm.record(Budget().used("claude-sonnet-5-5", input_tokens=1_000_000), "anthropic")
        month = self.usage()["2026-12"]
        self.assertEqual(month["calls_by_day"], {"2026-12-21": 1})
        self.assertEqual(month["calls"], 4)
        self.assertEqual(llm.spent("2026-12"), 3.5)

    def test_a_record_for_a_month_that_holds_only_day_counts_adds_the_spend(self) -> None:
        from rolecrawl import llm

        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 1}}})
        with mock_month("2026-12"):
            llm.record(Budget().used("claude-sonnet-5-5", input_tokens=1_000_000), "anthropic")
        self.assertEqual(self.usage()["2026-12"]["usd"], 2.0)
        self.assertEqual(self.usage()["2026-12"]["calls_by_day"], {"2026-12-21": 1})

    def test_a_call_that_fails_after_it_is_counted_stays_counted(self) -> None:
        import subprocess
        from unittest import mock

        from rolecrawl import llm

        with (
            mock.patch("rolecrawl.ai_program.finished", side_effect=subprocess.TimeoutExpired(["claude"], 60)),
            self.assertRaises(llm.ClaudeError),
        ):
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertEqual(self.counted(), 1)

    def test_a_call_refused_before_it_reaches_claude_is_not_counted(self) -> None:
        from unittest import mock

        from rolecrawl import llm

        self.settings["monthly_budget"] = 1
        self.save({"2026-12": {"usd": 5.0, "calls_by_day": {"2026-12-21": 1}}})
        self.api()
        with self.assertRaises(llm.BudgetError) as stop:
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_THE_API)
        self.assertNotIsInstance(stop.exception, llm.CallLimitError)
        self.settings["monthly_budget"] = 0
        with (
            mock.patch.object(
                ai_anthropic, "client", side_effect=ai.Failed(ai.Fault.MISSING, "ANTHROPIC_API_KEY is not set")
            ),
            self.assertRaises(llm.ClaudeError),
        ):
            llm.research("rules", "Acme", by=ON_YOUR_PLAN)
        self.assertEqual(self.counted(), 1)

    def test_a_call_claude_refuses_before_doing_any_work_gives_its_count_back(self) -> None:
        from unittest import mock

        from rolecrawl import llm

        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 1}}})
        refusals = {
            "the plan's own limit": {"is_error": True, "result": "Claude usage limit reached. Resets at 3pm."},
            "signed out": {"is_error": True, "result": "Not logged in · Please run /login"},
        }
        for name, answer in refusals.items():
            with self.subTest(name):
                self.claude_code(answer)
                with self.assertRaises(llm.UnavailableError):
                    llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
                self.assertEqual(self.counted(), 1)
        with self.subTest("no claude command"):
            with (
                mock.patch("rolecrawl.ai_program.finished", side_effect=FileNotFoundError("claude")),
                self.assertRaises(llm.SignInError),
            ):
                llm.research("rules", "Acme", by=ON_YOUR_PLAN)
            self.assertEqual(self.counted(), 1)
        with self.subTest("no credit on the API"):
            self.api(RuntimeError("Your credit balance is too low to access the API"))
            with self.assertRaises(llm.BudgetError):
                llm.verdict("rules", "advert", {"type": "object"}, by=ON_THE_API)
            self.assertEqual(self.counted(), 1)

    def test_a_client_that_cannot_be_made_uses_up_no_call_and_says_why(self) -> None:
        said = "Unknown scheme for proxy URL URL('sock://alex:SECRET@proxy.example')"
        package = SimpleNamespace(Anthropic=mock.Mock(side_effect=ValueError(said)))
        with (
            mock.patch.dict(sys.modules, {"anthropic": package}),
            mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": FAKE_KEY}),
            mock.patch.object(ai_anthropic, "client_for", ai_anthropic.client_for.__wrapped__),
        ):
            for _ in range(3):
                with self.assertRaises(llm.ClaudeError) as failed:
                    llm.verdict("rules", "advert", {"type": "object"}, by=ON_THE_API)
                self.assertIn("correct that address, or unset it. What it said is in ", str(failed.exception))
                self.assertNotIn("SECRET", str(failed.exception))
        self.assertEqual(self.counted(), 0)

    def test_an_outage_tried_all_day_leaves_the_day_count_as_it_was(self) -> None:
        from rolecrawl import llm

        self.settings["max_calls_per_day"] = 10
        self.claude_code({"is_error": True, "result": "Claude usage limit reached."})
        for _ in range(9 * 48):  # nine cards tried after every half-hour pause, all day
            with self.assertRaises(llm.LimitError):
                llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertEqual(self.counted(), 0)

    def test_a_call_whose_later_request_is_refused_stays_counted(self) -> None:
        from types import SimpleNamespace

        from rolecrawl import llm

        paused = SimpleNamespace(stop_reason="pause_turn", content=[], container=None, usage=None)
        self.api(paused, RuntimeError("rate_limit_error: rate limit"))
        with self.assertRaises(llm.LimitError):
            llm.research("rules", "Acme", by=ON_THE_API)
        self.assertEqual(self.counted(), 1)  # its first request was answered: Claude did the work

    def test_calls_owed_while_the_lock_was_busy_count_towards_when_calls_resume(self) -> None:
        from datetime import datetime

        from rolecrawl import llm

        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 1}}})
        llm._uncounted["calls"] = 1
        self.assertEqual(llm.calls_resume_at(), datetime(2026, 12, 22).timestamp())

    def test_a_usage_file_that_cannot_be_read_stops_calls_and_names_it(self) -> None:
        from rolecrawl import llm

        (self.state / "usage.json").write_text("{not json", encoding="utf-8")
        run = self.claude_code()
        with self.assertRaises(llm.UnavailableError) as stop:
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertIn("usage.json in the state folder is damaged and cannot be read", str(stop.exception))
        self.assertNotIn(str(self.state), str(stop.exception))  # it can reach an alert: no folder of yours
        run.assert_not_called()

    def test_two_threads_never_add_the_same_uncounted_calls_twice(self) -> None:
        from concurrent.futures import ThreadPoolExecutor

        from rolecrawl import llm

        self.settings["max_calls_per_day"] = 0
        self.claude_code()
        llm._uncounted["calls"] = 2
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: llm.verdict("r", "p", {"type": "object"}, by=ON_YOUR_PLAN), range(8)))
        self.assertEqual(self.counted(), 10)
        self.assertEqual(llm._uncounted["calls"], 0)

    def test_a_count_that_cannot_be_saved_stops_calls_and_never_blames_the_ai(self) -> None:
        for e, alert in (
            (PermissionError(13, "Permission denied", "/home/jo/usage.json"), "rolecrawl cannot save in its state"),
            (OSError(errno.ENOSPC, "No space left on device"), "The disk is full. Free some space"),
        ):
            with (
                self.subTest(e.strerror),
                mock.patch.object(llm, "update_state", side_effect=e),
                self.assertRaises(llm.UnavailableError) as stop,
            ):
                llm.count_call()
            self.assertIn(f"cannot be saved ({e.strerror}), so calls to the AI cannot be counted", str(stop.exception))
            self.assertNotIn("jo", str(stop.exception))
            self.assertTrue(names.short(stop.exception.why).startswith(alert), names.short(stop.exception.why))

    def test_a_busy_lock_lets_a_few_calls_through_uncounted_then_stops_them(self) -> None:
        from unittest import mock

        from rolecrawl import llm, saved_files

        self.settings["max_calls_per_day"] = 100
        run = self.claude_code()
        with (
            mock.patch.object(llm, "update_state", side_effect=saved_files.busy()),
            self.assertLogs("rolecrawl.llm", "WARNING") as logged,
        ):
            for _ in range(llm.UNCOUNTED_LIMIT):
                llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
            with self.assertRaises(llm.UnavailableError) as stop:
                llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertNotIsInstance(stop.exception, llm.CallLimitError)
        self.assertIn("could not be counted", str(stop.exception))
        self.assertEqual(run.call_count, llm.UNCOUNTED_LIMIT)
        self.assertEqual(len(logged.output), llm.UNCOUNTED_LIMIT)
        llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)  # the lock is free again
        self.assertEqual(self.counted(), llm.UNCOUNTED_LIMIT + 1)  # the uncounted calls are added
        self.assertEqual(llm._uncounted["calls"], 0)

    def test_the_fourth_call_in_a_row_that_cannot_be_counted_is_refused(self) -> None:
        from unittest import mock

        from rolecrawl import llm, saved_files

        self.settings["max_calls_per_day"] = 0  # no limit for the day, so only this one can stop it
        run = self.claude_code()
        with (
            mock.patch.object(llm, "update_state", side_effect=saved_files.busy()),
            self.assertLogs("rolecrawl.llm", "WARNING"),
        ):
            for _ in range(3):
                llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
            with self.assertRaises(llm.UnavailableError):
                llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertEqual(run.call_count, 3)

    def test_calls_that_could_not_be_counted_still_count_towards_the_day_limit(self) -> None:
        from unittest import mock

        from rolecrawl import llm, saved_files

        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 1}}})  # one of the two allowed
        run = self.claude_code()
        with (
            mock.patch.object(llm, "update_state", side_effect=saved_files.busy()),
            self.assertLogs("rolecrawl.llm", "WARNING"),
        ):
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
            with self.assertRaises(llm.CallLimitError):
                llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        self.assertEqual(run.call_count, 1)

    def test_a_busy_lock_still_refuses_a_call_once_the_day_is_at_its_limit(self) -> None:
        from unittest import mock

        from rolecrawl import llm, saved_files

        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 2}}})
        run = self.claude_code()
        with (
            mock.patch.object(llm, "update_state", side_effect=saved_files.busy()),
            self.assertRaises(llm.CallLimitError),
        ):
            llm.verdict("rules", "advert", {"type": "object"}, by=ON_YOUR_PLAN)
        run.assert_not_called()

    def test_calls_resume_at_the_next_local_midnight_once_the_limit_is_reached(self) -> None:
        from datetime import datetime

        from rolecrawl import llm

        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 1}}})
        self.assertEqual(llm.calls_resume_at(), 0.0)
        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 2}}})
        self.assertEqual(llm.calls_resume_at(), datetime(2026, 12, 22).timestamp())
        self.settings["max_calls_per_day"] = 0
        self.assertEqual(llm.calls_resume_at(), 0.0)

    def test_research_on_claude_code_is_capped_in_turns(self) -> None:
        from rolecrawl import llm

        run = self.claude_code()
        llm.research("rules", "Acme", by=ON_YOUR_PLAN)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--max-turns") + 1], str(ai_claude_code.MAX_TURNS))

    def test_a_call_that_runs_out_of_turns_fails_on_its_own_without_stopping_the_rest(self) -> None:
        from rolecrawl import llm

        self.claude_code({"type": "result", "subtype": "error_max_turns", "is_error": True, "num_turns": 51})
        with self.assertRaises(llm.ClaudeError) as stop:
            llm.research("rules", "Acme", by=ON_YOUR_PLAN)
        self.assertNotIsInstance(stop.exception, llm.UnavailableError)
        self.assertIs(stop.exception.fault, ai.Fault.CUT_SHORT)
        self.assertEqual(stop.exception.said, "Claude Code used all 50 of its turns")


class SavedAnswers(unittest.TestCase):
    """The demo's answers in the AI's place: what they stand in for, and that nothing else can put them there."""

    def test_no_call_is_sent_started_or_counted_while_they_are_set(self) -> None:
        schema = {"type": "object", "properties": {}}
        with (
            mock.patch.object(llm, "saved", side_effect=lambda q: json.dumps({"of": q.prompt})) as saved,
            mock.patch.object(llm, "counted_request", side_effect=AssertionError("counted")),
            mock.patch.object(ai, "ask", side_effect=AssertionError("an AI was asked")),
        ):
            self.assertEqual(llm.verdict("rules", "one", schema, by=ON_YOUR_PLAN), {"of": "one"})
            self.assertEqual(llm.research("rules", "two", by=ON_YOUR_PLAN), '{"of": "two"}')
            self.assertEqual(llm.writing("rules", "three", by=ON_YOUR_PLAN), '{"of": "three"}')
        self.assertEqual([c.args[0].schema for c in saved.call_args_list], [schema, None, None])

    def test_they_are_off_unless_the_demo_sets_them(self) -> None:
        import ast

        self.assertIsNone(llm.saved)
        where: list[tuple[str, str]] = []
        for path in sorted((files.ROOT / "src" / "rolecrawl").glob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
                    named = [ast.unparse(t) for t in getattr(node, "targets", None) or [getattr(node, "target", node)]]
                    if "llm.saved" in named or (path.name == "llm.py" and "saved" in named):
                        where.append((path.name, ast.unparse(node.value) if node.value else ""))
                if isinstance(node, ast.Global) and path.name == "llm.py":
                    self.assertNotIn("saved", node.names)
        self.assertEqual([(name, value) for name, value in where if name == "llm.py"], [("llm.py", "None")])
        elsewhere = [value.partition("(")[0] for name, value in where if name == "demo.py"]
        self.assertEqual(elsewhere, ["saved_answers", "None"])
        self.assertEqual({name for name, _ in where}, {"demo.py", "llm.py"})

    def test_no_choice_of_an_ai_leads_to_them(self) -> None:
        from rolecrawl import settings

        names = ("ai_provider", "research_provider", "draft_provider", "claude_backend")
        choices = {choice for name in names for choice in settings.SETTINGS[name].choices}
        self.assertEqual(choices, {"", "api", *ai.PROVIDERS})


def mock_month(month: str) -> Any:
    from unittest import mock

    from rolecrawl import llm

    return mock.patch.object(llm, "month", return_value=month)


# Where an AI may be reached or named, by file, enclosing function and kind of use, and why. Any other place is a way
# round the day's count, or round ROLECRAWL_NO_AI.
AI_ALLOWED = {
    ("ai.py", "<module>", "program"),  # the table
    ("ai.py", "<module>", "adapter"),
    ("ai.py", "ask", "adapter"),  # loads the module that a row names
    ("ai.py", "signed_in", "adapter"),  # the same module, asked whether anyone is signed in
    ("ai_claude_code.py", "signed_in", "find"),
    ("ai_claude_code.py", "signed_in", "sender"),  # `claude auth status`, which asks no AI and spends nothing
    ("ai_program.py", "find", "program"),  # only looks for the program
    ("ai_program.py", "missing", "program"),  # says what to install
    ("ai_program.py", "run", "program"),  # names its folder
    ("ai_claude_code.py", "ask", "find"),
    ("llm.py", "signed_in", "find"),  # so does this, before a card moves and in `doctor`
    ("llm.py", "signed_in", "program"),
    ("doctor.py", "the_ai", "program"),  # names it, for what to install or run
    ("doctor.py", "no_word", "program"),
    ("llm.py", "signed_in", "sdk"),  # only checks that a client can be made, and sends nothing
    ("run.py", "none_reviewed", "program"),  # names it, to say what to run
    ("ai_program.py", "check_version", "find"),  # only looks for it
    ("ai_program.py", "version", "find"),
    ("ai_program.py", "version", "sender"),  # asks the program for its version, and no AI
    ("ai_codex.py", "signed_in", "find"),  # only looks for it, and for the file of its sign-in
    ("ai_codex.py", "ask", "find"),
    ("ai_codex.py", "ask", "sender"),
    ("ai_program.py", "run", "start"),  # the one place that starts an AI's program, by way of `finished`
    ("ai_program.py", "finished", "start"),
    ("ai_http.py", "send", "start"),  # the one place that sends a request over a network, and what it does it with
    ("ai_http.py", "exchange", "start"),
    ("ai_http.py", "connected", "start"),
    ("ai_http.py", "connection", "start"),
    ("ai_responses.py", "ask", "sender"),
    ("ai_gemini.py", "ask", "sender"),
    ("ai_claude_code.py", "run", "sender"),  # inside ask, for its one more try
    ("ai_anthropic.py", "ask", "sender"),
    ("ai_anthropic.py", "client_for", "sdk"),  # makes the one client, which only send uses
    ("ai_anthropic.py", "send", "sdk"),  # the one place that sends a request to the API
    ("llm.py", "_ask", "ask"),  # asks every question, inside counted_request
    ("ai_http.py", "hang_up", "start"),  # names the type of a connection, and ends one
    ("ai_http.py", "keep_alive", "start"),  # names the type, for one that is open
}
# Each refuses first of all while calls are switched off. A module that can start or send something has one (a test).
SENDERS = {"ai_program.py": "run", "ai_anthropic.py": "send", "ai_http.py": "send"}
# What the AI layer may import, so that it can start and send nothing in any other way: a module, or one name in it.
AI_IMPORTS = {
    *(
        "__future__",
        "collections.abc",
        "contextlib",
        "copy",
        "dataclasses",
        "enum",
        "functools",
        "json",
        "os",
        "pathlib",
        "re",
    ),
    *("shutil", "sys", "tempfile", "threading", "time", "tomllib", "typing"),
    *("ai", "ai_anthropic", "ai_http", "ai_program", "files", "scratch", "systems"),
    *("sites.NEVER_READ", "sites.NEVER_READ_NAMES", "sites.never_read"),
}
AI_IMPORTS_OF = {  # and these, for the one module that needs it
    "ai.py": {"importlib.import_module"},
    "ai_anthropic.py": {"anthropic"},
    "ai_http.py": {
        *("base64", "contextlib.suppress", "datetime", "email.utils", "http.client", "logging", "math", "random"),
        *("socket", "ssl", "threading"),  # a thread only to end a connection when the time is over
        *("urllib.parse", "urllib.request", "common.user_agent"),
    },
    "ai_program.py": {"saved_files", "subprocess"},
    "ai_responses.py": {"hashlib"},
}
PROGRAMS = "|".join(re.escape(row.program) for row in ai.PROVIDERS.values() if row.program)
ADAPTERS = "|".join(sorted(path.stem for path in files.SHIPPED.glob("ai_*.py")))
# The ways to an AI, by the full name of what is used: called, handed on, imported or only named.
REACH = (
    ("ask", re.compile(r"(ai|ai_\w+)\.(ask\b|\*)")),
    ("find", re.compile(r"ai_program\.find\b")),
    ("start", re.compile(r"ai_program\.finished\b")),  # it does not look at ROLECRAWL_NO_AI, so only run may use it
    ("sender", re.compile("|".join(rf"{file[:-3]}\.{send}\b" for file, send in SENDERS.items()))),
    ("sdk", re.compile(r"anthropic\b|ai_anthropic\.client\b")),
)
# What starts a program or opens a connection, in the AI layer: any use of subprocess but the names of its results, and
# each step of a request that comes after the guard.
STARTS = re.compile(
    r"(\w+\.)*subprocess\b(?!\.(CompletedProcess|TimeoutExpired)\b)|__import__\b|"
    r"os\.(system|popen|exec|spawn|posix_spawn|startfile|fork)|"
    r"ai_http\.(exchange|connected|connection)\b|(\w+\.)*http\.client\.HTTPS?Connection\b|"
    r"(\w+\.)*urllib\.request\.(urlopen|build_opener|Request)\b|(\w+\.)*socket\.(socket|create_connection)\b"
)


def is_ai_layer(filename: str) -> bool:
    return filename == "ai.py" or filename.startswith("ai_")


def ways_in(name: str, filename: str) -> list[str]:
    """The kinds of use, as AI_ALLOWED names them, that a full dotted name is."""
    found = [kind for kind, pattern in REACH if pattern.match(name)]
    return [*found, "start"] if is_ai_layer(filename) and STARTS.match(name) else found


def reach_kinds(node: ast.AST, filename: str, names: dict[str, str]) -> list[str]:
    """What a syntax-tree node uses that leads to an AI, as AI_ALLOWED names it. `names` is what the module imports."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if re.match(rf"({PROGRAMS})(\s|$)", node.value):
            return ["program"]
        return ["adapter"] if re.fullmatch(rf"(rolecrawl)?\.?({ADAPTERS})", node.value) else []
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        start = f"{node.module or ''}." if isinstance(node, ast.ImportFrom) else ""
        full = [without_package(start + a.name) for a in node.names]
        its_own = AI_IMPORTS_OF.get(filename, set())
        kinds = [kind for name in full if name not in its_own for kind in ways_in(name, filename)]
        # A name may be imported when it is on the list, or when the module that holds it is.
        listed = tuple(AI_IMPORTS | its_own)
        other = [n for n in full if n not in listed and not n.startswith(tuple(f"{name}." for name in listed))]
        return [*kinds, f"import of {', '.join(other)}"] if other and is_ai_layer(filename) else kinds
    if not isinstance(node, (ast.Name, ast.Attribute)):
        return []
    kinds = ways_in(origin(node, names), filename)
    if isinstance(node, ast.Attribute):
        of_a_row = {"program": "program", "adapter": "adapter"}
        if node.attr in of_a_row and ast.unparse(node.value) != "files":
            kinds.append(of_a_row[node.attr])
        if node.attr in ("beta", "messages", "completions"):
            kinds.append("sdk")
    return kinds


def ways_to_an_ai(source: str, filename: str) -> list[str]:
    """Each place in `source` that could reach an AI round the day's count or round ROLECRAWL_NO_AI."""
    tree = ast.parse(source)
    parent: dict[ast.AST, ast.AST] = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    own = {n.name: f"{filename[:-3]}.{n.name}" for n in tree.body if isinstance(n, ast.FunctionDef)}
    names = own | imported(tree)

    def up(node: ast.AST) -> list[ast.AST]:
        found = []
        while node in parent:
            node = parent[node]
            found.append(node)
        return found

    def enclosing(node: ast.AST) -> str:
        for n in up(node):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return n.name
            if isinstance(n, ast.Lambda):
                return "<lambda>"
        return "<module>"

    def counted(node: ast.AST) -> bool:
        return any(
            isinstance(n, ast.With) and any(ast.unparse(i.context_expr) == "counted_request()" for i in n.items)
            for n in up(node)
        )

    def called(node: ast.AST) -> bool:
        above = parent.get(node)
        return isinstance(above, ast.Call) and above.func is node

    # A part of a longer dotted name is read with the whole of it: `subprocess` in `subprocess.run`.
    parts = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    uses = [
        (node, kind)
        for node in ast.walk(tree)
        if id(node) not in parts or isinstance(node, ast.Attribute)
        for kind in reach_kinds(node, filename, names)
    ]
    problems = [
        f"{filename}:{getattr(node, 'lineno', '?')} {kind} in {enclosing(node)}"
        for node, kind in uses
        if (filename, enclosing(node), kind) not in AI_ALLOWED
    ]
    problems += [
        f"{filename}:{getattr(node, 'lineno', '?')} an AI is asked outside the count, or its function is handed on"
        for node, kind in uses
        if (kind == "ask" and not counted(node)) or (kind in ("ask", "sender") and not called(node))
    ]
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name == SENDERS.get(filename):
            first = ast.unparse(fn.body[1])  # after its docstring
            if first != "if switched_off():\n    raise Failed(Fault.OFF)":
                problems.append(f"{filename}: {fn.name} goes on while ROLECRAWL_NO_AI is set")
    return problems
