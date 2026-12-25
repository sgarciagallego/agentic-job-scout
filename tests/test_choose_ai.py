"""Tests for choose_ai.py: which AI does the work, its key, and the one question that tries it."""

from __future__ import annotations

import contextlib
import dataclasses
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import ai, ai_claude_code, ai_program, asking, choose_ai, files, llm, settings, ui

from .support import CFG, TEST_CONFIG, ai_allowed, in_the_container, posix_only

ROOT = files.ROOT
WHICH = "Which AI should do the work?"
KEY = "not-a-real-key-0123"
CLAUDE_CODE, GEMINI, OPENAI = (ai.PROVIDERS[name] for name in ("claude-code", "gemini", "openai"))


class Choosing(unittest.TestCase):
    default = ""  # what Enter gives at the question

    def setUp(self) -> None:
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(mock.patch.dict(os.environ, {"ROLECRAWL_HOME": home}))
        for row in ai.PROVIDERS.values():
            for name in row.keys:
                os.environ.pop(name, None)
        self.env = Path(home, "env")
        self.out = self.enterContext(mock.patch.object(ai, "signed_out", return_value=True))

    def choose(
        self,
        *picked: str,
        keys: tuple[str | None, ...] = (),
        faults: tuple[Any, ...] = (None,),
        have: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], str]:
        """The settings after `picked` and `keys` were typed, when the AI's tries end in `faults`, and what was said."""
        settings_now = files.read_toml(TEST_CONFIG) | (have or {})
        typed, hidden, said = iter(picked), iter(keys), io.StringIO()
        ends = iter(faults)
        self.tries = mock.Mock(side_effect=lambda _: next(ends))

        def ask(question: str, default: str = "", _note: str = "", _hint: str = "") -> str:
            self.default = default if question == WHICH else self.default
            return next(typed) or default

        with (
            mock.patch.object(ui, "ask", side_effect=ask),
            mock.patch.object(ui, "ask_hidden", side_effect=lambda *_: next(hidden)) as self.asked_key,
            mock.patch.object(llm, "first_question", self.tries),
            contextlib.redirect_stderr(said),
        ):
            choose_ai.ask_ai(settings_now, lambda: settings_now)
        return settings_now, " ".join(said.getvalue().split())

    def test_every_ai_in_the_table_is_offered_in_its_group_with_its_cost_and_limits(self) -> None:
        extra = dataclasses.replace(OPENAI, name="newcomer", label="Newcomer", a_day="$1", web=False, keys=("NEW_KEY",))
        with mock.patch.dict(ai.PROVIDERS, {"newcomer": extra}):
            _, said = self.choose("gemini", keys=("",))
        plan, key, computer = (said.index(group) for group, _ in choose_ai.GROUPS)
        self.assertLess(plan, said.index("Claude Code: Counts towards your plan's limits."))
        self.assertLess(said.index("Codex: Counts towards"), key)
        self.assertLess(key, said.index("Claude: About $5 for a full day."))
        new = "Newcomer: About $1 for a full day. No company research. Not checked yet."
        self.assertLess(key, said.index(new))
        self.assertLess(computer, said.index("Ollama: Costs nothing. No company research. Not checked yet."))
        for claude, after in (("Claude Code:", "Codex:"), ("Claude: About", "OpenAI:")):  # both ways to it were checked
            self.assertNotIn("Not checked", said[said.index(claude) : said.index(after)])

    def test_the_page_that_compares_them_says_the_same_as_the_question(self) -> None:
        page = files.read_text(ROOT / "docs/choosing-an-ai.md")
        for row in ai.PROVIDERS.values():
            with self.subTest(ai=row.name):
                line = next(
                    line for line in page.splitlines() if line.startswith("| [") and f"| `{row.name}` |" in line
                )
                cells = [cell.strip() for cell in line.strip("|").split("|")]
                if not row.program_name and not row.own_server:
                    self.assertRegex(cells[2], rf"^About {re.escape(row.a_day)}(?!\.?\d)")
                self.assertEqual(cells[3] == "Yes", row.web)
                self.assertEqual(cells[-1] == "Yes", row.checked)

    def test_a_key_is_tried_before_it_is_saved_and_goes_only_into_the_key_file(self) -> None:
        now, said = self.choose("Gemini", keys=(KEY,))
        self.assertEqual(now["ai_provider"], "gemini")
        self.assertEqual(self.tries.call_count, 1)
        self.assertEqual(self.env.read_text(encoding="utf-8"), f"GEMINI_API_KEY={KEY}\n")
        self.assertNotIn(KEY, said + str(now))
        self.assertIn("Gemini answers", said)
        self.assertIn("monthly_budget", said)

    def test_a_refused_key_is_asked_for_again_and_never_saved(self) -> None:
        refused = llm.SignInError("no", ai.Fault.SIGNED_OUT)
        _, said = self.choose("gemini", keys=("wrong", KEY), faults=(refused, None))
        self.assertIn("Gemini refused that key", said)
        self.assertEqual(self.env.read_text(encoding="utf-8"), f"GEMINI_API_KEY={KEY}\n")

    def test_a_key_that_could_not_be_tried_is_kept_and_the_reason_said(self) -> None:
        offline = llm.UnavailableError("Gemini cannot be reached from this computer.", ai.Fault.UNREACHED)
        now, said = self.choose("gemini", keys=(KEY,), faults=(offline,))
        self.assertEqual(now["ai_provider"], "gemini")
        self.assertTrue(self.env.exists())
        again = f"Run {files.program()} init --only ai"
        self.assertIn(f"did not answer Gemini cannot be reached from this computer. {again}", said)

    def test_without_a_key_the_ai_that_works_goes_on(self) -> None:
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": KEY}):
            now, said = self.choose(
                "openai", keys=("",), have={"ai_provider": "gemini", "review_model": "gemini-helium"}
            )
        self.assertEqual((now["ai_provider"], now["review_model"]), ("gemini", "gemini-helium"))
        self.assertIn("Gemini goes on doing the work until then.", said)
        self.assertFalse(self.env.exists())

    def test_what_is_no_key_is_refused_before_it_is_sent(self) -> None:
        _, said = self.choose("gemini", keys=("my key", "clé", KEY))
        self.assertEqual(said.count("That is no key"), 2)
        self.assertEqual(self.tries.call_count, 1)

    def test_a_terminal_that_would_show_the_key_is_told_where_to_put_it(self) -> None:
        _, said = self.choose("gemini", keys=(None,))
        self.assertIn("put GEMINI_API_KEY=<key> in", said)

    def test_back_at_the_key_is_no_key(self) -> None:
        with self.assertRaises(asking.BackError):
            self.choose("gemini", keys=("back",))

    def test_enter_keeps_the_ai_that_is_set_and_asks_for_no_key_it_has(self) -> None:
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": KEY}):
            now, _ = self.choose("", have={"ai_provider": "gemini"})
        self.assertEqual(now["ai_provider"], "gemini")
        self.assertTrue(self.default.isdecimal())
        self.asked_key.assert_not_called()

    def test_nothing_is_offered_when_none_is_ready_and_none_is_set(self) -> None:
        none = dict.fromkeys(("ai_provider", "claude_backend"), "")
        self.choose("", "99", "gemini", keys=("",), have=none)
        self.assertEqual(self.default, "")

    def test_a_model_of_the_ai_before_goes_and_a_step_with_its_own_ai_stays(self) -> None:
        before = {"claude_backend": "api", "ai_provider": "", "review_model": "opus"}
        steps = {"research_provider": "claude-code", "research_model": "haiku"}
        now, _ = self.choose("gemini", keys=(KEY,), have=before | steps)
        self.assertEqual((now["claude_backend"], now["review_model"], now["research_model"]), ("", "", "haiku"))
        self.assertEqual(settings.problems(now), [])
        self.assertIn("Claude Code does the research", choose_ai.ai_line(now))

    def test_one_that_is_signed_out_or_missing_is_chosen_and_said_to_be(self) -> None:
        self.enterContext(mock.patch.object(ai_program, "find"))
        now, said = self.choose("1", have={"ai_provider": ""})
        self.assertEqual(now["ai_provider"], "claude-code")
        self.assertIn("Claude Code is signed out to fix it, run `claude`", said)
        self.out.side_effect = ai.Failed(ai.Fault.MISSING, "Install it.")
        self.assertIn("Claude Code is not on this computer", self.choose("1", have={"ai_provider": ""})[1])
        self.tries.assert_not_called()

    def test_in_the_container_a_plan_s_sign_in_is_a_token_and_nothing_is_installed(self) -> None:
        self.enterContext(in_the_container())
        with mock.patch.object(ai_program, "find"):
            said = self.choose("1", have={"ai_provider": ""})[1]
        self.assertIn("put the token in .env on the server as CLAUDE_CODE_OAUTH_TOKEN, and run docker compose", said)
        for name, instead in (("claude-code", "Set CLAUDE_CODE=1 in .env, then run docker"), ("codex", "On a server")):
            stop = ai_program.missing(ai.PROVIDERS[name])
            with self.subTest(name):
                self.assertIn(f"is not in this image. {instead}", stop.detail)
                self.assertNotIn("Install", stop.detail)

    def test_one_on_your_own_computer_is_asked_for_its_address_and_model(self) -> None:
        own = ai.Provider(name="own", label="Ollama", adapter="ai_responses", own_server=True, key_optional=True)
        own = dataclasses.replace(own, url="http://localhost:11434/v1")
        # The settings take the names of the table as it was when they were loaded, so this one is not checked there.
        with mock.patch.dict(ai.PROVIDERS, {"own": own}), mock.patch.object(settings, "load", return_value=CFG):
            now, _ = self.choose("ollama", "localhost", "", "big-model", have={"ai_provider": ""})
        self.assertEqual((now["ai_url"], now["review_model"]), ("http://localhost:11434/v1", "big-model"))
        self.assertEqual(self.tries.call_count, 1)

    def test_in_the_container_the_address_offered_is_the_server_s_and_never_the_container_s_own(self) -> None:
        with in_the_container(), mock.patch.object(settings, "load", return_value=CFG):
            now, _ = self.choose("ollama", "", "big-model", have={"ai_provider": ""})
            with self.assertRaisesRegex(ValueError, r"such as http://host\.docker\.internal:11434/v1"):
                choose_ai.address("192.168.1.20")
        self.assertEqual(now["ai_url"], "http://host.docker.internal:11434/v1")
        compose = (ROOT / "deploy/compose.yaml").read_text(encoding="utf-8")
        self.assertIn("- host.docker.internal:host-gateway", compose)

    def test_what_you_could_regret_not_knowing_is_said_before_the_key_is_asked_for(self) -> None:
        know = "It trains its models on what you send."
        row = mock.Mock(wraps=OPENAI, **dataclasses.asdict(OPENAI) | {"first_know": know, "label": "Newcomer"})
        row.name = "newcomer"
        with mock.patch.dict(ai.PROVIDERS, {"newcomer": row}), mock.patch.object(ui, "warn") as warned:
            self.choose("newcomer", keys=("",))
            self.assertEqual(warned.call_args_list[0], mock.call(know))
            self.assertEqual(self.asked_key.call_count, 1)
            warned.reset_mock()
            self.choose("gemini", keys=("",))  # its row says nothing of the kind
        self.assertNotIn(mock.call(know), warned.call_args_list)
        self.assertNotIn(mock.call(""), warned.call_args_list)

    def test_a_server_of_your_own_is_asked_for_a_key_only_once_it_refuses(self) -> None:
        own = ai.Provider(name="own", label="My server", adapter="ai_responses", own_server=True, pick="m")
        own = dataclasses.replace(own, keys=("ROLECRAWL_TEST_KEY",), key_optional=True, url="http://localhost:1/v1")
        refused = llm.SignInError("no", ai.Fault.SIGNED_OUT)
        with (
            mock.patch.dict(ai.PROVIDERS, {"own": own}),
            mock.patch.dict(os.environ),
            mock.patch.object(settings, "load", return_value=CFG),
        ):
            self.choose("own", "", have={"ai_provider": ""})
            self.assertEqual(self.asked_key.call_count, 0)
            _, said = self.choose("own", "", keys=(KEY,), faults=(refused, None), have={"ai_provider": ""})
        self.assertIn("My server asks for a key", said)
        self.assertNotIn("Make one at", str(self.asked_key.call_args))
        self.assertEqual(self.env.read_text(encoding="utf-8"), f"ROLECRAWL_TEST_KEY={KEY}\n")

    def test_the_address_of_your_own_server_goes_when_no_ai_takes_one(self) -> None:
        own = ai.Provider(name="own", label="My server", adapter="ai_responses", own_server=True, key_optional=True)
        there = {"ai_url": "http://localhost:1/v1"}
        with mock.patch.dict(ai.PROVIDERS, {"own": own}):
            for others, left in (({}, ""), ({"draft_provider": "own"}, there["ai_url"])):
                have = {"ai_provider": "own", **there, **others}
                choose_ai.use(have, GEMINI)
                self.assertEqual(have["ai_url"], left)
        with self.assertRaisesRegex(ValueError, "https://"):
            choose_ai.address("http://ai.example.com/v1")

    def test_only_an_ai_that_is_signed_in_or_has_its_key_is_ready(self) -> None:
        self.assertEqual(choose_ai.ready(), [])
        self.out.side_effect = lambda row: row.name != "claude-code"
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": KEY}):
            self.assertEqual(choose_ai.ready(), ["claude-code", "openai"])


class KeyFile(unittest.TestCase):
    @posix_only("Windows has no such rights")
    def test_a_key_replaces_its_own_line_alone_in_a_file_only_you_can_read(self) -> None:
        with (
            tempfile.TemporaryDirectory() as home,
            mock.patch.dict(os.environ, {"ROLECRAWL_HOME": home}),
        ):
            path = Path(home, "env")
            path.write_text("# mine\nOPENAI_API_KEY=old\nGEMINI_API_KEY=b", encoding="utf-8")
            path.chmod(0o644)
            files.save_key("OPENAI_API_KEY", "new")
            text = "# mine\nGEMINI_API_KEY=b\nOPENAI_API_KEY=new\n"
            self.assertEqual((path.read_text(encoding="utf-8"), path.stat().st_mode & 0o777), (text, 0o600))
            with mock.patch.object(files, "to_disk", side_effect=OSError("full")), self.assertRaises(OSError):
                files.save_key("OPENAI_API_KEY", "newer")
            self.assertEqual(path.read_text(encoding="utf-8"), text)


class SignedOut(unittest.TestCase):
    """The sign-in of an AI, looked at without a call to it."""

    def claude(self, printed: str, env: dict[str, str] | None = None) -> bool:
        done = ai_program.Done([], 1, printed, "")
        with (
            mock.patch.object(ai_program, "switched_off", return_value=False),
            mock.patch.object(ai_program, "find", return_value="/bin/claude"),
            mock.patch.object(ai_program, "run", return_value=done) as self.ran,
            mock.patch.dict(os.environ, env or {}),
        ):
            return ai.signed_out(CLAUDE_CODE)

    def test_only_a_clear_no_from_claude_code_counts(self) -> None:
        self.assertTrue(self.claude('{"loggedIn": false}'))
        self.assertEqual(self.ran.call_args.args[1], ["/bin/claude", "auth", "status"])
        for printed in ('{"loggedIn": true}', "{}", "[]", "error: unknown command 'auth'", ""):
            with self.subTest(printed):
                self.assertFalse(self.claude(printed))
        self.assertFalse(self.claude('{"loggedIn": false}', {"CLAUDE_CODE_OAUTH_TOKEN": "x"}))  # a server's

    def test_a_command_stops_before_it_changes_anything(self) -> None:
        with (
            ai_allowed(),
            mock.patch.object(ai_program, "find", return_value="/bin/claude"),
            mock.patch.object(ai, "signed_in", return_value=False),
            self.assertRaises(SystemExit) as stop,
        ):
            llm.stop_if_signed_out(CFG | {"ai_provider": "claude-code", "claude_backend": ""}, "review")
        self.assertRegex(str(stop.exception), r"^Claude is signed out\. To fix it, .* Nothing was changed\.$")

    def test_a_missing_key_is_the_same_stop_and_one_that_is_set_is_left_to_its_first_call(self) -> None:
        cfg = CFG | {"ai_provider": "gemini", "claude_backend": ""}
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}):
            self.assertIn("GEMINI_API_KEY is not set", str(llm.signed_out(cfg, ("review",))))
            os.environ["GEMINI_API_KEY"] = KEY
            self.assertIsNone(llm.signed_out(cfg, ("review",)))

    def test_a_program_that_is_not_here_is_a_stop_unless_no_ai_may_be_asked_at_all(self) -> None:
        cfg = CFG | {"ai_provider": "claude-code", "claude_backend": ""}
        with mock.patch.object(ai_program, "find", side_effect=ai.Failed(ai.Fault.MISSING, "Install it.")):
            self.assertIsNone(llm.signed_out(cfg, ("review",)))
            with ai_allowed():
                self.assertIn("Install it", str(llm.signed_out(cfg, ("review",))))

    def test_a_missing_package_is_a_stop_too_before_anything_is_downloaded(self) -> None:
        cfg = CFG | {"ai_provider": "anthropic", "claude_backend": ""}
        with mock.patch.dict(sys.modules, {"anthropic": None}), mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": KEY}):
            self.assertIn("anthropic", str(llm.signed_out(cfg, ("review",))))

    def test_an_ai_that_answers_anything_at_all_has_passed_its_first_question(self) -> None:
        for fault, wrong in ((ai.Fault.CUT_SHORT, False), (ai.Fault.NO_MODEL, True), (ai.Fault.SIGNED_OUT, True)):
            with (
                self.subTest(fault),
                mock.patch.object(llm, "writing", side_effect=llm.ClaudeError("x", fault)),
            ):
                self.assertEqual(llm.first_question(CFG) is not None, wrong)

    def test_an_adapter_that_cannot_say_is_never_signed_out(self) -> None:
        self.assertFalse(ai.signed_out(GEMINI))
        self.assertTrue(hasattr(ai_claude_code, "signed_in"))


class HiddenQuestion(unittest.TestCase):
    def test_what_is_typed_is_never_printed_and_a_terminal_that_would_show_it_is_not_used(self) -> None:
        import getpass
        import warnings

        said = io.StringIO()
        with mock.patch.object(ui, "interactive", return_value=True), contextlib.redirect_stderr(said):
            with mock.patch.object(getpass, "getpass", return_value=f" {KEY} ") as asked:
                self.assertEqual(ui.ask_hidden("What is your key?", "optional", "Make one."), KEY)
            self.assertIn("What is your key?", asked.call_args.args[0])

            def shows(_prompt: str) -> str:
                warnings.warn("echo", getpass.GetPassWarning, stacklevel=1)
                raise AssertionError("asked where it shows")

            with mock.patch.object(getpass, "getpass", side_effect=shows):
                self.assertIsNone(ui.ask_hidden("What is your key?"))
        self.assertNotIn(KEY, said.getvalue())
        with mock.patch.object(ui, "interactive", return_value=False):
            self.assertIsNone(ui.ask_hidden("What is your key?"))
