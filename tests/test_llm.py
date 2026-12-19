"""Tests for llm.py: both Claude backends, faked so nothing leaves the machine."""

from __future__ import annotations

import json
import unittest
from typing import Any, ClassVar


class ClaudeBackends(unittest.TestCase):
    """llm.py on both backends, with Claude Code and the SDK faked: no calls leave the machine."""

    SCHEMA: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {"a": {"type": "object", "properties": {"b": {"type": "string"}}}},
        "required": ["a"],
    }

    def test_strict_closes_every_object(self) -> None:
        from agentic_job_scout import llm

        s = llm.strict(self.SCHEMA)
        self.assertIs(s["additionalProperties"], False)
        self.assertIs(s["properties"]["a"]["additionalProperties"], False)
        self.assertNotIn("additionalProperties", self.SCHEMA)  # the original is left alone

    def test_claude_code_backend_reads_structured_output(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from agentic_job_scout import llm

        out = SimpleNamespace(stdout=json.dumps({"structured_output": {"decision": "include"}}), stderr="")
        with (
            mock.patch.object(llm, "backend", return_value="claude-code"),
            mock.patch("agentic_job_scout.llm.subprocess.run", return_value=out) as run,
        ):
            v = llm.verdict("rules", "advert", self.SCHEMA, model="sonnet", context="evidence")
        self.assertEqual(v, {"decision": "include"})
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:2], ["claude", "-p"])
        self.assertIn("--json-schema", cmd)
        self.assertTrue(run.call_args.kwargs["input"].startswith("evidence"))

    def test_api_research_resumes_a_paused_turn_and_takes_the_submitted_input(self) -> None:
        from types import SimpleNamespace
        from unittest import mock

        from agentic_job_scout import llm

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

        from agentic_job_scout import llm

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
