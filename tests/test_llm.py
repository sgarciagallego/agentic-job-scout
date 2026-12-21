"""Tests for llm.py: both Claude backends, faked so nothing leaves the machine."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any, ClassVar

from rolecrawl import files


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
        self.assertEqual(cmd[:2], ["claude", "-p"])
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
            subprocess.run(["git", "init", "-q", str(repo)], check=True, env=clean)
            (repo / "dirty.txt").write_text("x")
            fake = bin_dir / "pre-commit"
            fake.write_text(f"#!/bin/sh\ntouch {Path(tmp, 'ran')}\n")
            fake.chmod(0o755)
            env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "CLAUDE_PROJECT_DIR": str(repo)}
            hook = ["bash", str(files.ROOT / ".claude/hooks/check-before-stop.sh")]
            for marked in (True, False):
                Path(tmp, "ran").unlink(missing_ok=True)
                run_env = env | {"ROLECRAWL_HEADLESS": "1"} if marked else env
                subprocess.run(hook, input="{}", capture_output=True, text=True, env=run_env, timeout=10, check=False)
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
        usage = json.loads((Path(tmp.name) / "usage.json").read_text())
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
        self.assertEqual(json.loads((Path(tmp.name) / "usage.json").read_text())[llm.month()]["calls"], 1)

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
            self.assertIs(llm.create(model="claude-sonnet-5-5"), answer)
        self.assertIn("usage.json is missing", logged.output[0])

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

        with self.assertRaises(llm.ClaudeError) as stop:
            self.claude_code(json.dumps({"is_error": True, "result": "The model returned no verdict"}))
        self.assertNotIsInstance(stop.exception, llm.UnavailableError)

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
        self.assertEqual(json.loads((Path(tmp.name) / "usage.json").read_text())[llm.month()]["calls"], 1)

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

    def call(self, kind: str, effect: Any = None) -> tuple[list[str], dict[str, str], Path, dict[str, Any]]:
        """One faked call of `kind`: its command, its environment, its working folder, and what was in that folder."""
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
                llm, "CC_ENV", llm.claude_env(llm.ENV | {"CLAUDE_CODE_PLUGIN_DIRS": "/somewhere/plugins"})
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
        expected = ["claude", "-p", "--output-format", "json", "--model", "sonnet", "--tools", "", "--system-prompt"]
        expected += ["RULES", *self.ISOLATION, "--json-schema", json.dumps(ClaudeBackends.SCHEMA)]
        self.assertEqual(cmd, expected)

    def test_research_is_given_the_exact_command_with_only_web_tools_and_nothing_of_yours(self) -> None:
        from rolecrawl import llm

        cmd, _, _, _ = self.call("research")
        start = ["claude", "-p", "--output-format", "json", "--model", "sonnet"]
        self.assertEqual(cmd, [*start, *llm.CC_WEB, "--append-system-prompt", "RULES", *self.ISOLATION])
        self.assertEqual(cmd[cmd.index("--tools") + 1], "WebSearch,WebFetch")

    def test_writing_is_given_the_exact_command_with_no_tools_and_nothing_of_yours(self) -> None:
        cmd, _, _, _ = self.call("writing")
        start = ["claude", "-p", "--output-format", "json", "--model", "sonnet", "--tools", ""]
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
                self.assertNotIn("CLAUDE_CODE_PLUGIN_DIRS", env)

    def test_sign_in_is_left_where_claude_code_looks_for_it(self) -> None:
        from rolecrawl import llm

        signed_in = {"HOME": "/home/someone", "CLAUDE_CODE_OAUTH_TOKEN": "token", "CLAUDE_CONFIG_DIR": "/elsewhere"}
        env = llm.claude_env(llm.ENV | signed_in)
        for name, value in signed_in.items():
            self.assertEqual(env[name], value)
        self.assertNotIn("--bare", self.ISOLATION)

    def test_every_call_runs_in_a_new_empty_private_folder_outside_your_own(self) -> None:
        from tests.support import CFG

        project = Path(files.__file__).resolve().parents[2]
        mine = [project, Path(CFG["vault"]).resolve(), Path.home().resolve()]
        folders = []
        for kind in ("verdict", "research", "writing"):
            with self.subTest(kind):
                _, _, cwd, seen = self.call(kind)
                self.assertTrue(seen["during"])
                self.assertEqual(seen["contents"], [])
                self.assertEqual(seen["mode"], 0o700)
                for own in mine:
                    self.assertFalse(cwd.resolve().is_relative_to(own), f"{cwd} is inside {own}")
                self.assertFalse(cwd.exists())
                folders.append(cwd)
        self.assertEqual(len(set(folders)), 3)

    def test_the_folder_is_removed_when_claude_times_out(self) -> None:
        import subprocess

        _, _, cwd, seen = self.call("verdict", effect=subprocess.TimeoutExpired(["claude"], 1))
        self.assertTrue(seen["during"])
        self.assertFalse(cwd.exists())

    def test_the_prose_check_keeps_the_environment_it_had(self) -> None:
        from rolecrawl import llm

        self.assertNotIn("CLAUDE_CODE_DISABLE_CLAUDE_MDS", llm.ENV)

    def test_the_environment_every_call_gets_is_built_from_the_pipeline_s_own(self) -> None:
        from rolecrawl import llm

        self.assertEqual(llm.CC_ENV, llm.claude_env(llm.ENV))


class NodeForHooks(unittest.TestCase):
    """The daily timer starts with a bare PATH, so the newest Node from nvm is added for Claude Code's hooks."""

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
