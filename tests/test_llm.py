"""Tests for llm.py: both Claude backends, faked so nothing leaves the machine."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import common, files, llm

from .support import CFG, ai_allowed, own_state_folder, posix_only, windows_only

# Where every test here finds the faked Claude Code, so none depends on whether this machine has one.
CLAUDE = str(Path(tempfile.gettempdir(), "bin", "claude"))
# Fake credentials: no test may hold a real one, and none may appear in any message.
FAKE_KEY = "fake-key-0000-never-shown"
FAKE_BEARER = "fake-bearer-0000-never-shown"
FAKE_SIGN_IN = "fake-oauth-0000-never-shown"
FIND_CLAUDE = llm.claude_program  # the real search, for the tests of it


def setUpModule() -> None:
    unittest.enterModuleContext(ai_allowed())  # every test here fakes what starts Claude Code, or the API's client
    unittest.enterModuleContext(mock.patch.object(llm, "claude_program", return_value=CLAUDE))


class ClaudeBackends(unittest.TestCase):
    """llm.py on both backends, with Claude Code and the SDK faked: no calls leave the machine."""

    SCHEMA: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"a": {"type": "object", "properties": {"b": {"type": "string"}}}},
        "required": ["a"],
    }

    def test_strict_closes_every_object(self) -> None:
        from rolecrawl import llm

        s = llm.strict(self.SCHEMA)
        self.assertIs(s["additionalProperties"], False)
        self.assertIs(s["properties"]["a"]["additionalProperties"], False)
        self.assertNotIn("additionalProperties", self.SCHEMA)  # the original is left alone

    def test_claude_code_backend_reads_structured_output(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        out = SimpleNamespace(stdout=json.dumps({"structured_output": {"decision": "include"}}), stderr="")
        with (
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", return_value=out) as run,
        ):
            v = llm.verdict("rules", "advert", self.SCHEMA, model="sonnet", context="evidence")
        self.assertEqual(v, {"decision": "include"})
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:2], [CLAUDE, "-p"])
        self.assertIn("--json-schema", cmd)
        self.assertTrue(run.call_args.kwargs["input"].startswith("evidence"))

    def test_claude_code_runs_are_marked_so_project_hooks_skip_them(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        out = SimpleNamespace(stdout=json.dumps({"structured_output": {"decision": "include"}}), stderr="")
        with (
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", return_value=out) as run,
        ):
            llm.verdict("rules", "advert", self.SCHEMA, model="sonnet")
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
        with mock.patch.object(llm, "backend", return_value="api"), mock.patch.object(llm, "client", return_value=fake):
            r = llm.research("rules", "Acme", self.SCHEMA, model="sonnet")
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
            mock.patch.object(llm, "backend", return_value="api"),
            mock.patch.object(llm, "client", return_value=fake),
            self.assertRaises(llm.ClaudeError),
        ):
            llm.verdict("rules", "advert", self.SCHEMA, model="sonnet")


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
            mock.patch.object(llm, "backend", return_value="api"),
            mock.patch.object(llm, "client", return_value=fake),
            self.assertRaises(llm.ClaudeError),
        ):
            llm.research("rules", "Acme", self.SCHEMA, model="sonnet", **options)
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


class Budget(unittest.TestCase):
    """API spend is added up, and calls stop at monthly_budget or when Anthropic says the credit is gone."""

    def usage(self, **tokens: int) -> Any:
        from types import SimpleNamespace

        return SimpleNamespace(server_tool_use=SimpleNamespace(web_search_requests=tokens.pop("searches", 0)), **tokens)

    def test_an_answer_is_priced_from_its_tokens_and_searches(self) -> None:
        from rolecrawl import llm

        u = self.usage(input_tokens=1_000_000, output_tokens=100_000, cache_read_input_tokens=1_000_000, searches=5)
        self.assertAlmostEqual(llm.cost("claude-sonnet-5-5", u), 2.0 + 1.0 + 0.1 + 0.05)
        # A model that isn't in data/models.toml is priced at the dearest rate, never as free.
        self.assertAlmostEqual(llm.cost("claude-next-9", self.usage(input_tokens=1_000_000)), 8.0)

    def test_calls_stop_once_the_month_reaches_the_budget(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import common, llm

        answer = SimpleNamespace(usage=self.usage(input_tokens=1_000_000, output_tokens=0))
        client = mock.Mock()
        client.beta.messages.create.return_value = answer
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with (
            mock.patch.object(llm, "config", return_value={"monthly_budget": 3}),
            mock.patch.object(llm, "client", return_value=client),
            mock.patch.dict(common.SAVED_IN, {"usage.json": Path(tmp.name)}),  # a usage.json of its own
        ):
            llm.create(model="claude-sonnet-5-5")  # $2
            llm.create(model="claude-sonnet-5-5")  # $4: over, but only known once it's answered
            with self.assertRaises(llm.BudgetError) as stop:
                llm.create(model="claude-sonnet-5-5")
        self.assertEqual(client.beta.messages.create.call_count, 2)
        self.assertIn("monthly_budget ($3.00)", str(stop.exception))
        usage = json.loads((Path(tmp.name) / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(usage[llm.month()]["calls"], 2)

    def test_claude_is_called_without_the_state_lock_and_its_cost_is_recorded(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import common, llm

        held: list[bool] = []

        def answer(**_: Any) -> Any:
            held.append(common.holding_lock())
            return SimpleNamespace(usage=self.usage(input_tokens=10, output_tokens=0))

        client = mock.Mock()
        client.beta.messages.create.side_effect = answer
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with (
            mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            mock.patch.object(llm, "client", return_value=client),
            mock.patch.dict(common.SAVED_IN, {"usage.json": Path(tmp.name)}),
        ):
            llm.create(model="claude-sonnet-5-5")
        self.assertEqual(held, [False])
        self.assertEqual(
            json.loads((Path(tmp.name) / "usage.json").read_text(encoding="utf-8"))[llm.month()]["calls"], 1
        )

    def test_a_busy_lock_keeps_a_paid_answer_and_logs_the_cost_left_out(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import common, llm

        answer = SimpleNamespace(usage=self.usage(input_tokens=10, output_tokens=0))
        client = mock.Mock()
        client.beta.messages.create.return_value = answer
        with (
            mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            mock.patch.object(llm, "client", return_value=client),
            mock.patch.object(llm, "update_state", side_effect=common.busy()),
            self.assertLogs("rolecrawl.llm", "WARNING") as logged,
        ):
            self.addCleanup(llm._uncounted.update, calls=0)  # the busy lock also left this call uncounted
            self.assertIs(llm.create(model="claude-sonnet-5-5"), answer)
        self.assertTrue(any("usage.json is missing" in line for line in logged.output))

    def test_an_account_out_of_credit_stops_the_run_instead_of_failing_each_advert(self) -> None:
        from unittest import mock

        from rolecrawl import llm, review

        client = mock.Mock()
        client.beta.messages.create.side_effect = RuntimeError("Your credit balance is too low to access the API")
        with (
            mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            mock.patch.object(llm, "client", return_value=client),
            self.assertRaises(llm.BudgetError),
        ):
            llm.create(model="claude-sonnet-5-5")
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
    ("LimitError", "Someone has to raise that limit or add credits, unless the message says when it resets"): (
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
        "spend limit unavailable",
    ),
    ("UnavailableError", "name another model in config.toml"): (
        "API Error: Usage credits required for 1M context · run /usage-credits to turn them on, or /model to switch",
        "Claude stopped here because Fable 5.1 now requires usage credits.",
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
    ("SignInError", "Do what those words say, where rolecrawl runs"): (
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
# What it says when only this call failed, so that the next one is worth making.
ORDINARY = (
    "The model returned no verdict",
    "API Error: 500 Internal server error",
    "API Error: Repeated 529 Overloaded errors",
    "API Error: Output blocked by content filtering policy",
    "Prompt is too long",
    "Context limit reached · /compact or /clear to continue",
)


class CannotBeReached(unittest.TestCase):
    """Failures that would repeat for every advert are told apart from one advert's failure."""

    def claude_code(self, stdout: str = "", stderr: str = "") -> Any:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        out = SimpleNamespace(stdout=stdout, stderr=stderr)
        with (
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", return_value=out),
        ):
            return llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")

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

        for said in ORDINARY:
            with self.subTest(said):
                with self.assertRaises(llm.ClaudeError) as stop:
                    self.claude_code(json.dumps({"is_error": True, "result": said}))
                self.assertNotIsInstance(stop.exception, llm.UnavailableError)

    def test_each_text_claude_code_documents_stops_the_run_with_its_own_reason(self) -> None:
        for (kind, words), texts in STOPS.items():
            for said in texts:
                with self.subTest(said), mock.patch("rolecrawl.llm.time.sleep"):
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
                self.assertIn("(Words not seen yet)", str(told.exception))  # a proxy or a cloud may have said them
        with self.assertRaises(llm.ClaudeError) as stop:
            self.claude_code(json.dumps({"is_error": True, "api_error_status": 500, "result": "Internal server error"}))
        self.assertNotIsInstance(stop.exception, llm.UnavailableError)

    def test_a_sign_in_another_claude_code_renews_is_tried_once_more_in_the_same_call(self) -> None:
        from types import SimpleNamespace

        renewing = "Failed to refresh OAuth token: another Claude Code process is refreshing it or exited mid-refresh."
        refused = SimpleNamespace(stdout=json.dumps({"is_error": True, "result": renewing}), stderr="")
        answer = SimpleNamespace(stdout=json.dumps({"structured_output": {"a": "b"}}), stderr="")
        for answers, counted in (([refused, answer], 1), ([refused, refused], 0)):
            own_state_folder(self)
            with (
                self.subTest(counted=counted),
                mock.patch.object(llm, "backend", return_value="claude-code"),
                mock.patch("rolecrawl.llm.subprocess.run", side_effect=answers) as run,
                mock.patch("rolecrawl.llm.time.sleep") as wait,
            ):
                if counted:
                    found = llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
                    self.assertEqual(found, {"a": "b"})
                else:
                    with self.assertRaises(llm.UnavailableError) as stop:
                        llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
                    self.assertNotIn("signed out", str(stop.exception))
                self.assertEqual(run.call_count, 2)
                wait.assert_called_once_with(llm.RENEW_WAIT)
                self.assertEqual(llm.calls_on(common.load_state("usage.json", {}), llm.today()), counted)

    def test_a_timeout_never_carries_the_prompt_into_a_note_or_an_alert(self) -> None:
        import subprocess
        from unittest import mock

        from rolecrawl import llm

        late = subprocess.TimeoutExpired(["claude", "-p", "--system-prompt", "SECRET RULES"], 600)
        with (
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", side_effect=late),
            self.assertRaises(llm.ClaudeError) as stop,
        ):
            llm.verdict("SECRET RULES", "advert", {"type": "object"}, model="sonnet", timeout=600)
        self.assertEqual(str(stop.exception), "Claude took longer than 10 minutes to answer.")

    def test_a_call_to_claude_code_is_given_the_time_limit_asked_for(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        done = SimpleNamespace(stdout=json.dumps({"structured_output": {"a": {}}}), stderr="")
        with (
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", return_value=done) as run,
        ):
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet", timeout=123)
        self.assertEqual(run.call_args.kwargs["timeout"], 123)

    def test_claude_code_missing_says_what_to_install(self) -> None:
        from unittest import mock

        from rolecrawl import llm

        with (
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", side_effect=FileNotFoundError("claude")),
            self.assertRaises(llm.SignInError) as stop,
        ):
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.assertIn("is missing where rolecrawl runs", str(stop.exception))


class SwitchedOff(unittest.TestCase):
    """With ROLECRAWL_NO_AI set, as in every test but those with a stand-in, no AI is started, asked or counted."""

    def test_the_tests_set_it(self) -> None:
        source = (files.ROOT / "tests/__init__.py").read_text(encoding="utf-8")
        self.assertIn('os.environ["ROLECRAWL_NO_AI"] = "1"', source)

    def test_neither_way_to_claude_is_taken_and_nothing_is_counted(self) -> None:
        anthropic = mock.Mock()
        for backend in ("claude-code", "api"):
            own_state_folder(self)
            with (
                self.subTest(backend),
                mock.patch.dict(os.environ, {"ROLECRAWL_NO_AI": "1", "ANTHROPIC_API_KEY": FAKE_KEY}),
                mock.patch.dict(sys.modules, {"anthropic": anthropic}),
                mock.patch.object(llm, "backend", return_value=backend),
                mock.patch.object(llm, "client", llm.client.__wrapped__),
                mock.patch("rolecrawl.llm.subprocess.run") as run,
            ):
                for call, more in ((llm.verdict, [{"type": "object"}]), (llm.writing, []), (llm.research, [])):
                    with self.assertRaisesRegex(llm.UnavailableError, "ROLECRAWL_NO_AI is set"):
                        call("rules", "prompt", *more, model="sonnet")
                run.assert_not_called()
                anthropic.Anthropic.assert_not_called()
                self.assertEqual(llm.calls_on(common.load_state("usage.json", {}), llm.today()), 0)


class WhetherClaudeAnswers(unittest.TestCase):
    """The short question the watcher asks once a pause is over, before it moves a card."""

    ALL = ("review_model", "draft_model", "research_model")

    def ask(self, *answers: Any, **settings: str) -> tuple[llm.UnavailableError | None, mock.Mock]:
        with mock.patch.object(llm, "writing", side_effect=answers) as asked:
            return llm.out_of_reach(CFG | settings, self.ALL), asked

    def test_each_model_the_settings_name_is_asked_once_and_the_first_refusal_is_the_answer(self) -> None:
        stop, asked = self.ask("OK", "OK", review_model="sonnet", draft_model="opus", research_model="")
        self.assertIsNone(stop)
        self.assertEqual([call.kwargs["model"] for call in asked.call_args_list], ["sonnet", "opus"])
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
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", return_value=out) as run,
        ):
            self.assertIsNone(llm.out_of_reach(CFG | {"draft_model": "", "research_model": ""}, self.ALL))
            self.assertEqual(llm.calls_on(common.load_state("usage.json", {}), llm.today()), 1)
            out.stdout = json.dumps({"is_error": True, "result": "You've hit your weekly limit"})
            self.assertIsInstance(
                llm.out_of_reach(CFG | {"draft_model": "", "research_model": ""}, self.ALL), llm.LimitError
            )
            self.assertEqual(llm.calls_on(common.load_state("usage.json", {}), llm.today()), 1)  # a refusal is not one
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
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", return_value=out) as run,
        ):
            llm.research("rules", "research Acme", model="sonnet")
        cmd = run.call_args.args[0]
        denied = cmd[cmd.index("--disallowedTools") + 1 :]
        for site in llm.BLOCKED:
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
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", return_value=out) as run,
        ):
            md = llm.writing("rules", "evidence and findings", model="sonnet")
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

        from rolecrawl import common, llm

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
            mock.patch.object(llm, "backend", return_value="api"),
            mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            mock.patch.object(llm, "client", return_value=fake),
            mock.patch.dict(common.SAVED_IN, {"usage.json": Path(tmp.name)}),
        ):
            md = llm.writing("rules", "evidence and findings", model="sonnet", effort="high")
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
            mock.patch.object(llm, "backend", return_value="api"),
            mock.patch.object(llm, "config", return_value={"monthly_budget": 0}),
            mock.patch.object(llm, "client", return_value=fake),
            self.assertRaises(llm.ClaudeError),
        ):
            llm.writing("rules", "evidence", model="sonnet")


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

        `env` stands in for the pipeline's environment, llm.ENV, from which the call's own is built.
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
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", side_effect=run),
            mock.patch.object(
                llm, "CC_ENV", llm.claude_env((env or llm.ENV) | {"CLAUDE_CODE_PLUGIN_DIRS": "/somewhere/plugins"})
            ),
        ):
            try:
                if kind == "verdict":
                    llm.verdict("RULES", "advert", ClaudeBackends.SCHEMA, model="sonnet")
                elif kind == "writing":
                    llm.writing("RULES", "evidence", model="sonnet")
                else:
                    llm.research("RULES", "research Acme", model="sonnet")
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
        from rolecrawl import llm

        cmd, _, _, _ = self.call("research")
        start = [CLAUDE, "-p", "--output-format", "json", "--model", "sonnet"]
        limit = ["--max-turns", str(llm.MAX_TURNS)]
        self.assertEqual(cmd, [*start, *llm.CC_WEB, *limit, "--append-system-prompt", "RULES", *self.ISOLATION])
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
        from rolecrawl import llm

        signed_in = {"HOME": "/home/someone", "CLAUDE_CODE_OAUTH_TOKEN": "token", "CLAUDE_CONFIG_DIR": "/elsewhere"}
        env = llm.claude_env(llm.ENV | signed_in)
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
                self.assertEqual(seen["contents"], [])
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
        from rolecrawl import llm

        self.assertFalse("CLAUDE_CODE_DISABLE_CLAUDE_MDS" in llm.ENV)

    def test_the_environment_every_call_gets_is_built_from_the_pipeline_s_own(self) -> None:
        from rolecrawl import llm

        self.assertTrue(llm.claude_env(llm.ENV) == llm.CC_ENV, "CC_ENV is not claude_env(ENV)")  # prints no value

    # The pipeline's environment without any credential of the machine running the tests. What a test asserts on
    # is built from it, so a failure can never print a real key.
    # A gateway of the machine's is left out too, so whether Claude Code would get it plays no part.
    BASE: ClassVar[dict[str, str]] = {k: v for k, v in llm.ENV.items() if k not in (*files.ENV_NAMES, *llm.GATEWAY)}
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

    def test_only_the_api_credentials_and_their_gateway_are_left_out_and_every_other_variable_is_unchanged(
        self,
    ) -> None:
        gateway = {"ANTHROPIC_BASE_URL": "https://gateway.example.test", "ANTHROPIC_CUSTOM_HEADERS": "X-Team: fake"}
        without = llm.claude_env(self.BASE | self.LOADED | gateway)
        expected = llm.claude_env(self.BASE | {"CLAUDE_CODE_OAUTH_TOKEN": FAKE_SIGN_IN})
        self.assertTrue(without == expected, "a variable other than the API credentials and their gateway changed")
        self.assertTrue(list(without) == list(expected), "the variables changed order")

    def test_a_key_exported_in_your_shell_with_no_key_file_never_reaches_claude_code(self) -> None:
        with self.settings_folder():
            self.assert_no_api_credential(llm.claude_env(self.BASE | {"ANTHROPIC_API_KEY": "exported-0000"}))

    def test_a_watcher_s_key_is_kept_out_after_the_key_file_changes_under_it(self) -> None:
        # The watcher loaded the old key when it started; the file now holds another. Its commands inherit the old one.
        with self.settings_folder(f"ANTHROPIC_API_KEY={FAKE_KEY}-new\n".encode()):
            self.assert_no_api_credential(llm.claude_env(self.BASE | {"ANTHROPIC_API_KEY": FAKE_KEY}))

    def test_a_key_systemd_loaded_from_a_key_file_rolecrawl_cannot_read_is_kept_out(self) -> None:
        with self.settings_folder(b"ANTHROPIC_API_KEY=" + FAKE_KEY.encode() + b"\xff\n"):
            self.assert_no_api_credential(llm.claude_env(self.BASE | {"ANTHROPIC_API_KEY": FAKE_KEY}))

    def test_a_key_systemd_reads_differently_from_rolecrawl_is_kept_out(self) -> None:
        # systemd joins quotes in the middle of a value: ab"cd" loads as abcd, which rolecrawl reads as ab"cd".
        with self.settings_folder(b'ANTHROPIC_API_KEY=ab"cd"\n'):
            self.assert_no_api_credential(llm.claude_env(self.BASE | {"ANTHROPIC_API_KEY": "abcd"}))

    def test_a_key_from_a_key_file_in_another_settings_folder_is_kept_out(self) -> None:
        # The unit names the folder schedule ran with; this process resolves another, with no key file in it.
        with self.settings_folder():
            self.assert_no_api_credential(llm.claude_env(self.BASE | {"ANTHROPIC_API_KEY": FAKE_KEY}))

    GATEWAY: ClassVar[dict[str, str]] = {
        "ANTHROPIC_BASE_URL": "https://gateway.example.test",
        "ANTHROPIC_CUSTOM_HEADERS": "X-Team: fake",
    }

    def test_with_a_token_left_out_its_gateway_address_and_headers_are_left_out_too(self) -> None:
        # Else the subscription sign-in would go to the gateway the token was meant for.
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            with self.subTest(name):
                env = llm.claude_env(self.BASE | self.GATEWAY | {name: FAKE_KEY})
                for gone in ("ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS", name):
                    self.assertFalse(gone in env, f"{gone} reaches Claude Code")

    def test_with_no_token_set_a_gateway_address_and_headers_are_kept(self) -> None:
        for env in (self.BASE | self.GATEWAY, self.BASE | self.GATEWAY | {"ANTHROPIC_API_KEY": ""}):
            got = llm.claude_env(env)
            for name, value in self.GATEWAY.items():
                self.assertEqual(got.get(name), value)

    def test_the_pipeline_s_own_environment_keeps_the_gateway_address_and_headers(self) -> None:
        pipeline = self.BASE | self.GATEWAY | {"ANTHROPIC_AUTH_TOKEN": FAKE_BEARER}
        llm.claude_env(pipeline)
        for name, value in self.GATEWAY.items():
            self.assertEqual(pipeline.get(name), value)

    def test_the_pipeline_s_own_environment_keeps_the_key_for_the_prose_check_and_every_other_program(self) -> None:
        pipeline = self.BASE | {"ANTHROPIC_API_KEY": FAKE_KEY}
        llm.claude_env(pipeline)
        self.assertEqual(pipeline.get("ANTHROPIC_API_KEY"), FAKE_KEY)  # left as it was, not changed in place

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
                llm.client.cache_clear()
                self.addCleanup(llm.client.cache_clear)
                llm.client()
        self.assertEqual(seen.get("key"), FAKE_KEY)
        self.assertEqual(seen.get("url"), self.GATEWAY["ANTHROPIC_BASE_URL"])


class KeyLeftUnused(unittest.TestCase):
    """The one line that says an API key is set but unused on the claude-code backend, and how to use it."""

    def setUp(self) -> None:
        clean = {k: v for k, v in os.environ.items() if k not in files.ENV_NAMES}
        patch = mock.patch.dict(os.environ, clean, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def signed_out(self, backend: str) -> str:
        """The stop a signed-out answer gives on `backend`."""
        with mock.patch.object(llm, "backend", return_value=backend):
            return str(llm.unavailable("Not logged in · Please run /login"))

    def signed_out_call(self) -> str:
        """The stop a call to Claude Code gives when it answers that nobody is signed in."""
        from types import SimpleNamespace

        said = json.dumps({"is_error": True, "result": "Not logged in · Please run /login"})
        with (
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", return_value=SimpleNamespace(stdout=said, stderr="")),
            self.assertRaises(llm.SignInError) as stop,
        ):
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        return str(stop.exception)

    def test_a_key_or_bearer_token_from_anywhere_is_named_as_unused(self) -> None:
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            with self.subTest(name), mock.patch.dict(os.environ, {name: FAKE_KEY}):
                self.assertTrue(llm.key_unused())

    def test_no_key_an_empty_one_or_only_the_oauth_token_is_not(self) -> None:
        self.assertFalse(llm.key_unused())
        for extra in ({"ANTHROPIC_API_KEY": ""}, {"CLAUDE_CODE_OAUTH_TOKEN": FAKE_SIGN_IN}):
            with self.subTest(list(extra)), mock.patch.dict(os.environ, extra):
                self.assertFalse(llm.key_unused())

    def test_signed_out_on_claude_code_with_a_key_set_says_how_to_use_it_once_and_names_no_value(self) -> None:
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": FAKE_KEY}):
            said = self.signed_out_call()
        self.assertEqual(said.count(llm.KEY_UNUSED), 1)
        self.assertTrue(said.endswith(llm.KEY_UNUSED))
        self.assertNotIn(FAKE_KEY, said)

    def test_signed_out_without_a_key_or_on_the_api_says_nothing_of_it(self) -> None:
        self.assertNotIn(llm.KEY_UNUSED, self.signed_out("claude-code"))
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": FAKE_KEY}):
            said = self.signed_out("api")
        self.assertNotIn(llm.KEY_UNUSED, said)
        self.assertNotIn(FAKE_KEY, said)

    def test_signed_out_on_the_api_names_both_credentials_it_takes(self) -> None:
        said = self.signed_out("api")
        self.assertIn("set ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN where rolecrawl runs", said)

    def test_the_api_client_with_neither_credential_set_names_both(self) -> None:
        from types import SimpleNamespace

        llm.client.cache_clear()
        self.addCleanup(llm.client.cache_clear)
        with (
            mock.patch.dict(sys.modules, {"anthropic": SimpleNamespace(Anthropic=lambda **_: None)}),
            self.assertRaises(llm.ClaudeError) as stop,
        ):
            llm.client()
        self.assertEqual(
            str(stop.exception), 'claude_backend is "api" but neither ANTHROPIC_API_KEY nor ANTHROPIC_AUTH_TOKEN is set'
        )

    def test_the_line_says_how_to_use_the_key(self) -> None:
        self.assertEqual(
            llm.KEY_UNUSED,
            "You have an API key or token set, which Claude Code is not given. "
            'To use it with the Anthropic API, set claude_backend = "api" in config.toml.',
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
            # In a child process, so llm.ENV is built on import from a bare PATH, as a scheduled run's is.
            done = subprocess.run(
                [sys.executable, "-c", "from rolecrawl import llm; print(llm.claude_program())"],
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
                mock.patch.object(llm, "claude_program", FIND_CLAUDE),
                mock.patch.dict(llm.ENV, {"PATH": str(node_bin)}),
                mock.patch.object(llm, "backend", return_value="claude-code"),
                mock.patch("rolecrawl.llm.subprocess.run", return_value=out) as run,
            ):
                llm.writing("rules", "evidence", model="sonnet")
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
                    self.assertEqual(len(llm.node_dirs()), expected)

    def test_a_claude_exe_in_the_folder_you_started_in_is_passed_over_on_windows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            on_path = str(Path(tmp, "claude.exe"))

            def which(name: str, **_: object) -> str | None:  # as Windows does: here first, then PATH
                return {"claude": "claude.EXE", "claude.exe": "claude.exe", on_path: on_path}.get(name)

            with (
                mock.patch.object(sys, "platform", "win32"),
                mock.patch("rolecrawl.llm.shutil.which", side_effect=which),
                mock.patch.dict(llm.ENV, {"PATH": tmp}),
            ):
                self.assertEqual(FIND_CLAUDE(), on_path)

    def test_an_npm_install_on_windows_stops_with_how_to_install_claude_exe(self) -> None:
        for name in ("claude.cmd", "claude.bat"):
            there = {name: str(Path(tempfile.gettempdir(), name))}
            with (
                self.subTest(name),
                mock.patch.object(sys, "platform", "win32"),
                mock.patch("rolecrawl.llm.shutil.which", side_effect=lambda asked, there=there, **_: there.get(asked)),
                self.assertRaises(llm.SignInError) as stop,
            ):
                FIND_CLAUDE()
            self.assertEqual(
                str(stop.exception),
                f"Claude Code here is an npm install. Only {name} is here, which rolecrawl cannot start safely: "
                "it needs claude.exe. Install Claude Code with its Windows installer, which gives claude.exe: "
                "irm https://claude.ai/install.ps1 | iex",
            )
        native = str(Path(tempfile.gettempdir(), "claude.exe"))
        with mock.patch.object(sys, "platform", "win32"), mock.patch("rolecrawl.llm.shutil.which", return_value=native):
            self.assertEqual(FIND_CLAUDE(), native)

    @windows_only("the real search, with the current folder first, is Windows' own")
    def test_on_windows_the_real_search_refuses_claude_cmd_and_takes_claude_exe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(llm.ENV, {"PATH": tmp}):
            files.write_text(Path(tmp, "claude.cmd"), "@echo off\n")
            with self.assertRaises(llm.SignInError) as stop:
                FIND_CLAUDE()
            self.assertIn("Only claude.cmd is here", str(stop.exception))
            Path(tmp, "claude.exe").write_bytes(b"MZ")
            self.assertEqual(Path(FIND_CLAUDE()).name.lower(), "claude.exe")

    def test_the_search_uses_the_path_claude_code_is_given(self) -> None:
        with mock.patch("rolecrawl.llm.shutil.which", return_value=CLAUDE) as which:
            self.assertEqual(FIND_CLAUDE(), CLAUDE)
        name = "claude.exe" if sys.platform == "win32" else "claude"
        which.assert_called_once_with(name, path=llm.ENV["PATH"])
        self.assertEqual(llm.CC_ENV["PATH"], llm.ENV["PATH"])

    def test_claude_code_found_nowhere_stops_before_it_is_started_and_gives_its_count_back(self) -> None:
        with (
            mock.patch.object(llm, "claude_program", FIND_CLAUDE),
            mock.patch("rolecrawl.llm.shutil.which", return_value=None),
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run") as run,
            mock.patch("rolecrawl.llm.tempfile.mkdtemp") as made,
            mock.patch.object(llm, "give_back") as given_back,
            mock.patch.object(llm, "count_call", return_value=True),
            self.assertRaises(llm.SignInError) as stop,
        ):
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.assertEqual(str(stop.exception), llm.MISSING)
        self.assertIn("is missing where rolecrawl runs", llm.MISSING)
        run.assert_not_called()
        made.assert_not_called()
        given_back.assert_called_once()

    def test_answers_are_read_as_utf8_with_any_bad_byte_replaced(self) -> None:
        from types import SimpleNamespace

        out = SimpleNamespace(stdout=json.dumps({"result": "Zoë – Café"}), stderr="")
        with (
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", return_value=out) as run,
        ):
            self.assertEqual(llm.writing("rules", "evidence", model="sonnet"), "Zoë – Café")
        self.assertEqual(run.call_args.kwargs["encoding"], "utf-8")
        self.assertEqual(run.call_args.kwargs["errors"], "replace")


class NodeForHooks(unittest.TestCase):
    """A scheduled run starts with a bare PATH, so the newest Node from nvm is added for Claude Code and the prose check."""

    def test_the_newest_node_wins_by_version_number_not_by_name(self) -> None:
        import tempfile
        from pathlib import Path

        from rolecrawl import llm

        with tempfile.TemporaryDirectory() as nvm:
            for v in ("v9.11.2", "v22.1.0", "v18.20.4"):
                Path(nvm, "versions/node", v, "bin").mkdir(parents=True)
            self.assertEqual(llm.newest_node(Path(nvm)), [str(Path(nvm, "versions/node/v22.1.0/bin"))])
            self.assertEqual(llm.newest_node(Path(nvm, "elsewhere")), [])

    def test_nvm_dir_says_where_nvm_keeps_node(self) -> None:
        import os
        from pathlib import Path
        from unittest import mock

        from rolecrawl import llm

        with mock.patch.dict(os.environ, {"NVM_DIR": "/opt/nvm"}):
            self.assertEqual(llm.nvm_dir(), Path("/opt/nvm"))
        with mock.patch.dict(os.environ, {"NVM_DIR": ""}):
            self.assertEqual(llm.nvm_dir(), Path.home() / ".nvm")


class DailyCallLimit(unittest.TestCase):
    """max_calls_per_day counts every call to Claude on both backends, before it is made (decision 0010)."""

    DAY = (2026, 12, 21)

    def setUp(self) -> None:
        from datetime import date
        from unittest import mock

        from rolecrawl import common, llm

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        self.settings: dict[str, Any] = {"max_calls_per_day": 2, "monthly_budget": 0}
        self.day = date(*self.DAY)
        for patch in (
            mock.patch.dict(common.SAVED_IN, {"usage.json": self.state}),  # a usage.json of its own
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

        from rolecrawl import llm

        out = SimpleNamespace(
            stdout=json.dumps(answer or {"structured_output": {"a": {}}, "result": "notes"}), stderr=""
        )
        backend = mock.patch.object(llm, "backend", return_value="claude-code")
        run = mock.patch("rolecrawl.llm.subprocess.run", return_value=out)
        backend.start()
        self.addCleanup(backend.stop)
        started = run.start()
        self.addCleanup(run.stop)
        return started

    def api(self, *answers: Any) -> Any:
        from types import SimpleNamespace
        from unittest import mock

        from rolecrawl import llm

        done = SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text='{"a": {}}')],
            container=None,
            usage=None,
        )
        fake = mock.MagicMock()
        fake.beta.messages.create.side_effect = [*answers, done]
        for patch in (
            mock.patch.object(llm, "backend", return_value="api"),
            mock.patch.object(llm, "client", return_value=fake),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        return fake.beta.messages.create

    def test_a_call_the_day_limit_stops_leaves_no_folder_behind(self) -> None:
        import tempfile
        from unittest import mock

        from rolecrawl import llm

        self.claude_code()
        llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        llm.research("rules", "Acme", model="sonnet")
        with (
            mock.patch("rolecrawl.llm.tempfile.mkdtemp", wraps=tempfile.mkdtemp) as made,
            self.assertRaises(llm.CallLimitError),
        ):
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        made.assert_not_called()

    def test_a_call_past_the_day_limit_is_refused_before_claude_is_reached(self) -> None:
        from rolecrawl import llm

        run = self.claude_code()
        llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        llm.research("rules", "Acme", model="sonnet")
        with self.assertRaises(llm.CallLimitError) as stop:
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.assertEqual(run.call_count, 2)
        self.assertEqual(self.counted(), 2)
        self.assertIsInstance(stop.exception, llm.BudgetError)  # every caller already stops or pauses on it
        self.assertEqual(
            str(stop.exception),
            "today's limit of 2 calls to Claude is reached. Calls start again at midnight, local time, "
            "or raise max_calls_per_day in config.toml.",
        )

    def test_every_kind_of_call_counts_once_on_both_backends(self) -> None:
        from types import SimpleNamespace

        from rolecrawl import llm

        self.settings["max_calls_per_day"] = 0
        paused = SimpleNamespace(stop_reason="pause_turn", content=[], container=None, usage=None)
        calls: list[tuple[str, Any]] = [
            ("claude-code verdict", lambda: llm.verdict("r", "p", {"type": "object"}, model="sonnet")),
            ("claude-code research", lambda: llm.research("r", "p", model="sonnet")),
            ("claude-code writing", lambda: llm.writing("r", "p", model="sonnet")),
            ("claude-code bare", lambda: llm._claude_code([], "p", None, 60)),
            ("api verdict", lambda: llm.verdict("r", "p", {"type": "object"}, model="sonnet")),
            ("api research of three requests", lambda: llm.research("r", "p", model="sonnet")),
            ("api writing", lambda: llm.writing("r", "p", model="sonnet")),
            ("api bare request", lambda: llm.create(model="claude-sonnet-5-5")),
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

    def test_no_module_reaches_claude_except_inside_the_count(self) -> None:
        problems = [
            problem
            for path in sorted((files.ROOT / "src/rolecrawl").rglob("*.py"))
            for problem in paths_to_claude(path.read_text(encoding="utf-8"), path.name)
        ]
        self.assertEqual(problems, [])

    def test_the_scan_finds_each_way_round_the_count(self) -> None:
        samples = {
            "a command built in one function and run in another": (
                "def build():\n    return ['claude', '-p']\ndef go():\n    subprocess.run(build())\n"
            ),
            "a tuple": "def go():\n    subprocess.run(('claude', '-p'))\n",
            "a name found on the path": "def go():\n    subprocess.run([shutil.which('claude'), '-p'])\n",
            "the path llm finds": "def go():\n    subprocess.run([llm.claude_program(), '-p'])\n",
            "a shell string": "def go():\n    os.system('claude -p hello')\n",
            "another SDK method": "def go(api):\n    api.beta.messages.batches.create()\n",
            "the client reached from another module": "def go():\n    llm.client().completions.create()\n",
            "the SDK imported elsewhere": "import anthropic\n",
            "module-level code": "subprocess.run(['claude'])\n",
            "a lambda": "go = lambda: subprocess.run(['claude'])\n",
        }
        for name, source in samples.items():
            with self.subTest(name):
                self.assertNotEqual(paths_to_claude(source, "other.py"), [])
        llm_source = (files.ROOT / "src/rolecrawl/llm.py").read_text(encoding="utf-8")
        for name, before, after in (
            (
                "a second run in _claude_code outside the count",
                "    if schema:\n        found",
                "    subprocess.run(cmd)\n    if schema:\n        found",
            ),
            (
                "a second request in create outside the count",
                "    record(str(request",
                "    api.beta.messages.create(**request)\n    record(str(request",
            ),
            (
                "the count taken away from create",
                "    with counted_request():\n        try:",
                "    if True:\n        try:",
            ),
        ):
            with self.subTest(name):
                self.assertEqual(llm_source.count(before), 1)
                self.assertNotEqual(paths_to_claude(llm_source.replace(before, after), "llm.py"), [])

    def test_zero_means_no_limit_and_calls_are_still_counted(self) -> None:
        from rolecrawl import llm

        self.settings["max_calls_per_day"] = 0
        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 10_000}}})
        self.claude_code()
        llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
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
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.day = date(2026, 12, 22)  # midnight passed, even in the middle of a run
        llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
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
        llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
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
        llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        llm.record("claude-sonnet-5-5", Budget.usage(Budget(), input_tokens=1_000_000))
        month = self.usage()["2026-12"]
        self.assertEqual(month["calls_by_day"], {"2026-12-21": 1})
        self.assertEqual(month["calls"], 4)
        self.assertEqual(llm.spent("2026-12"), 3.5)

    def test_a_record_for_a_month_that_holds_only_day_counts_adds_the_spend(self) -> None:
        from rolecrawl import llm

        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 1}}})
        with mock_month("2026-12"):
            llm.record("claude-sonnet-5-5", Budget.usage(Budget(), input_tokens=1_000_000))
        self.assertEqual(self.usage()["2026-12"]["usd"], 2.0)
        self.assertEqual(self.usage()["2026-12"]["calls_by_day"], {"2026-12-21": 1})

    def test_a_call_that_fails_after_it_is_counted_stays_counted(self) -> None:
        import subprocess
        from unittest import mock

        from rolecrawl import llm

        with (
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("rolecrawl.llm.subprocess.run", side_effect=subprocess.TimeoutExpired(["claude"], 60)),
            self.assertRaises(llm.ClaudeError),
        ):
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.assertEqual(self.counted(), 1)

    def test_a_call_refused_before_it_reaches_claude_is_not_counted(self) -> None:
        from unittest import mock

        from rolecrawl import llm

        self.settings["monthly_budget"] = 1
        self.save({"2026-12": {"usd": 5.0, "calls_by_day": {"2026-12-21": 1}}})
        self.api()
        with self.assertRaises(llm.BudgetError) as stop:
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.assertNotIsInstance(stop.exception, llm.CallLimitError)
        self.settings["monthly_budget"] = 0
        with (
            mock.patch.object(llm, "client", side_effect=llm.ClaudeError("ANTHROPIC_API_KEY is not set")),
            self.assertRaises(llm.ClaudeError),
        ):
            llm.research("rules", "Acme", model="sonnet")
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
                    llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
                self.assertEqual(self.counted(), 1)
        with self.subTest("no claude command"):
            with (
                mock.patch.object(llm, "backend", return_value="claude-code"),
                mock.patch("rolecrawl.llm.subprocess.run", side_effect=FileNotFoundError("claude")),
                self.assertRaises(llm.SignInError),
            ):
                llm.research("rules", "Acme", model="sonnet")
            self.assertEqual(self.counted(), 1)
        with self.subTest("no credit on the API"):
            self.api(RuntimeError("Your credit balance is too low to access the API"))
            with self.assertRaises(llm.BudgetError):
                llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
            self.assertEqual(self.counted(), 1)

    def test_an_outage_tried_all_day_leaves_the_day_count_as_it_was(self) -> None:
        from rolecrawl import llm

        self.settings["max_calls_per_day"] = 10
        self.claude_code({"is_error": True, "result": "Claude usage limit reached."})
        for _ in range(9 * 48):  # nine cards tried after every half-hour pause, all day
            with self.assertRaises(llm.LimitError):
                llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.assertEqual(self.counted(), 0)

    def test_a_call_whose_later_request_is_refused_stays_counted(self) -> None:
        from types import SimpleNamespace

        from rolecrawl import llm

        paused = SimpleNamespace(stop_reason="pause_turn", content=[], container=None, usage=None)
        self.api(paused, RuntimeError("rate_limit_error: rate limit"))
        with self.assertRaises(llm.LimitError):
            llm.research("rules", "Acme", model="sonnet")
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
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.assertIn("usage.json in the state folder cannot be read", str(stop.exception))
        self.assertNotIn(str(self.state), str(stop.exception))  # it can reach an alert: no folder of yours
        run.assert_not_called()

    def test_two_threads_never_add_the_same_uncounted_calls_twice(self) -> None:
        from concurrent.futures import ThreadPoolExecutor

        from rolecrawl import llm

        self.settings["max_calls_per_day"] = 0
        self.claude_code()
        llm._uncounted["calls"] = 2
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: llm.verdict("r", "p", {"type": "object"}, model="sonnet"), range(8)))
        self.assertEqual(self.counted(), 10)
        self.assertEqual(llm._uncounted["calls"], 0)

    def test_a_busy_lock_lets_a_few_calls_through_uncounted_then_stops_them(self) -> None:
        from unittest import mock

        from rolecrawl import common, llm

        self.settings["max_calls_per_day"] = 100
        run = self.claude_code()
        with (
            mock.patch.object(llm, "update_state", side_effect=common.busy()),
            self.assertLogs("rolecrawl.llm", "WARNING") as logged,
        ):
            for _ in range(llm.UNCOUNTED_LIMIT):
                llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
            with self.assertRaises(llm.UnavailableError) as stop:
                llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.assertNotIsInstance(stop.exception, llm.CallLimitError)
        self.assertIn("could not be counted", str(stop.exception))
        self.assertEqual(run.call_count, llm.UNCOUNTED_LIMIT)
        self.assertEqual(len(logged.output), llm.UNCOUNTED_LIMIT)
        llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")  # the lock is free again
        self.assertEqual(self.counted(), llm.UNCOUNTED_LIMIT + 1)  # the uncounted calls are added
        self.assertEqual(llm._uncounted["calls"], 0)

    def test_the_fourth_call_in_a_row_that_cannot_be_counted_is_refused(self) -> None:
        from unittest import mock

        from rolecrawl import common, llm

        self.settings["max_calls_per_day"] = 0  # no limit for the day, so only this one can stop it
        run = self.claude_code()
        with (
            mock.patch.object(llm, "update_state", side_effect=common.busy()),
            self.assertLogs("rolecrawl.llm", "WARNING"),
        ):
            for _ in range(3):
                llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
            with self.assertRaises(llm.UnavailableError):
                llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.assertEqual(run.call_count, 3)

    def test_calls_that_could_not_be_counted_still_count_towards_the_day_limit(self) -> None:
        from unittest import mock

        from rolecrawl import common, llm

        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 1}}})  # one of the two allowed
        run = self.claude_code()
        with (
            mock.patch.object(llm, "update_state", side_effect=common.busy()),
            self.assertLogs("rolecrawl.llm", "WARNING"),
        ):
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
            with self.assertRaises(llm.CallLimitError):
                llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
        self.assertEqual(run.call_count, 1)

    def test_a_busy_lock_still_refuses_a_call_once_the_day_is_at_its_limit(self) -> None:
        from unittest import mock

        from rolecrawl import common, llm

        self.save({"2026-12": {"calls_by_day": {"2026-12-21": 2}}})
        run = self.claude_code()
        with (
            mock.patch.object(llm, "update_state", side_effect=common.busy()),
            self.assertRaises(llm.CallLimitError),
        ):
            llm.verdict("rules", "advert", {"type": "object"}, model="sonnet")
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
        llm.research("rules", "Acme", model="sonnet")
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--max-turns") + 1], str(llm.MAX_TURNS))

    def test_a_call_that_runs_out_of_turns_fails_on_its_own_without_stopping_the_rest(self) -> None:
        from rolecrawl import llm

        self.claude_code({"type": "result", "subtype": "error_max_turns", "is_error": True, "num_turns": 51})
        with self.assertRaises(llm.ClaudeError) as stop:
            llm.research("rules", "Acme", model="sonnet")
        self.assertNotIsInstance(stop.exception, llm.UnavailableError)
        self.assertEqual(
            str(stop.exception), "Claude used all 50 of its turns before it finished, so this call stopped."
        )


def mock_month(month: str) -> Any:
    from unittest import mock

    from rolecrawl import llm

    return mock.patch.object(llm, "month", return_value=month)


# Where a "claude" program name or the anthropic SDK may appear, by file and enclosing function, and why.
CLAUDE_ALLOWED = {
    ("llm.py", "_claude_code", "program"),  # builds and runs claude -p, inside counted_request
    ("llm.py", "claude_program", "program"),  # only finds the command with files.program_path, for _claude_code
    ("init.py", "check_tools", "program"),  # only looks for the command with shutil.which, never runs it
    ("llm.py", "client", "sdk"),  # makes the one client, which only create uses
    ("llm.py", "create", "sdk"),  # sends each API request, inside counted_request
    ("init.py", "check_tools", "sdk"),  # only checks the package imports
}
# In these two functions, every use of what reaches Claude must sit inside `with counted_request():`.
COUNTED = {"_claude_code": "cmd", "create": "api"}


def reach_kind(node: Any) -> str:
    """Whether a syntax-tree node names the claude program ("program"), the anthropic SDK ("sdk"), or neither."""
    import ast
    import re

    if isinstance(node, ast.Constant) and isinstance(node.value, str) and re.match(r"claude(\s|$)", node.value):
        return "program"
    if isinstance(node, ast.Call) and ast.unparse(node.func) in ("claude_program", "llm.claude_program"):
        return "program"
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
        return "sdk" if any("anthropic" in n for n in names) else ""
    sdk = (
        (isinstance(node, ast.Name) and node.id == "anthropic")
        or (isinstance(node, ast.Attribute) and node.attr in ("beta", "messages", "completions"))
        or (isinstance(node, ast.Call) and ast.unparse(node.func) in ("client", "llm.client"))
    )
    return "sdk" if sdk else ""


def paths_to_claude(source: str, filename: str) -> list[str]:
    """Each place in `source` that could reach Claude without passing through the day's count."""
    import ast

    tree = ast.parse(source)
    parent: dict[ast.AST, ast.AST] = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}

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

    problems = [
        f"{filename}:{getattr(node, 'lineno', '?')} {kind} in {enclosing(node)}"
        for node in ast.walk(tree)
        if (kind := reach_kind(node)) and (filename, enclosing(node), kind) not in CLAUDE_ALLOWED
    ]
    for fn in ast.walk(tree) if filename == "llm.py" else ():
        if isinstance(fn, ast.FunctionDef) and fn.name in COUNTED:
            name = COUNTED[fn.name]
            problems += [
                f"llm.py:{n.lineno} {name} used outside the count in {fn.name}"
                for n in ast.walk(fn)
                if isinstance(n, ast.Name)
                and n.id == name
                and isinstance(n.ctx, ast.Load)
                and not counted(n)
                and not isinstance(parent.get(n), ast.AugAssign)
            ]
            if not any(counted(n) for n in ast.walk(fn)):
                problems.append(f"llm.py: {fn.name} has no count")
    return problems
