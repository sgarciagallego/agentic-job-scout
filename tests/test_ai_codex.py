"""Tests for ChatGPT through Codex (ai_codex.py), against what the real program printed: none of it is started here."""

from __future__ import annotations

import json
import os
import sys
import threading
import tomllib
import unittest
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import ai, ai_codex, ai_program, review

from .support import PATIENCE, ProgramRules, ai_allowed, posix_only, recorded

Fault = ai.Fault


@posix_only("the stand-in is a script, and rolecrawl starts only an .exe on Windows")
class Codex(ProgramRules, unittest.TestCase):
    name = "codex"
    saves = ("sessions/2026/12/24/rollout.jsonl", "history.jsonl", "log/codex-tui.log", "logs_2.sqlite", "new/one.txt")
    cases: ClassVar[dict[str, ai.Fault]] = {
        "tool-attempt": Fault.USED_TOOLS,
        "signed-out": Fault.SIGNED_OUT,
        "sign-in-refused": Fault.SIGNED_OUT,
        "limit": Fault.LIMIT,
        "no-credit": Fault.NO_CREDIT,
        "not-in-plan": Fault.NOT_ALLOWED,
        "no-model": Fault.NO_MODEL,
        "too-many": Fault.TOO_MANY,
        "server-error": Fault.OVERLOADED,
        "no-network": Fault.UNREACHED,
        "refused-prompt": Fault.REFUSED,
        "refused-half-way": Fault.REFUSED,
        "cut-short": Fault.CUT_SHORT,
        "empty": Fault.UNREADABLE,
        "unknown-switch": Fault.BLOCKED,
    }

    def sign_in(self) -> None:
        self.yours = self.user / ".codex"
        self.yours.mkdir()
        (self.yours / "auth.json").write_text('{"made": "up"}', encoding="utf-8")
        self.told["look"] = [str(self.home / name) for name in ("auth.json", "auth.lock")]

    def options(self) -> dict[str, list[str]]:
        """Each option Codex was started with, and its values."""
        args, found = self.asked()["args"], dict[str, list[str]]()
        for option, value in zip(args, [*args[1:], ""], strict=True):
            if option.startswith("-") and option != "-":
                found.setdefault(option, []).append("" if value.startswith("-") else value)
        return found

    def test_a_verdict_is_its_json_and_what_it_used(self) -> None:
        answer = self.ask(schema=review.SCHEMA)
        self.assertEqual(json.loads(answer.text), {"fit": 7, "why": "ok"})
        self.assertEqual(answer.usage, ai.Usage(model="a-model", sent=8, cached=3, written=7))
        self.assertIsNone(answer.unfinished)

    def test_a_piece_of_writing_is_given_as_it_is(self) -> None:
        # JSON leaves these two characters as they are, and Python's splitlines() would break a line at either.
        text = "First\u2028line\x85\n\n- a list"
        out = recorded(self.name, "answer").replace(
            '"{\\"fit\\":7,\\"why\\":\\"ok\\"}"', json.dumps(text, ensure_ascii=False)
        )
        self.assertEqual(self.ask(out=out).text, text)

    def test_every_switch_of_the_ban_is_there(self) -> None:
        self.ask()
        args, given = self.asked()["args"], self.options()
        self.assertEqual(args[0], "exec")
        self.assertEqual(args[-1], "-")  # the question is on stdin
        for switch in (
            *("--json", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--no-subagents"),
            "--no-read-memories",
        ):
            self.assertIn(switch, given)
        self.assertEqual(given["--sandbox"], ["read-only"])
        self.assertEqual(given["--web-search"], ["disabled"])
        self.assertEqual(
            sorted(given["--disable"]),
            sorted(
                [
                    "shell_tool",
                    "unified_exec",
                    "view_image",
                    "sleep_tool",
                    "multi_agent",
                    "multi_agent_v2",
                    "apps",
                    "hooks",
                    "plugins",
                    "tool_suggest",
                    "image_generation",
                    "goals",
                    "memories",
                    "shell_snapshot",
                ]
            ),
        )
        settings = [tomllib.loads(setting) for setting in given["-c"]]
        for setting in (
            {"approval_policy": "never"},
            {"project_doc_max_bytes": 0},
            {"skills": {"include_instructions": False}},
            {"skills": {"bundled": {"enabled": False}}},
            {"include_environment_context": False},
            {"include_permissions_instructions": False},
            {"include_collaboration_mode_instructions": False},
            {"include_apps_instructions": False},
            {"analytics": {"enabled": False}},
            {"feedback": {"enabled": False}},
            {"check_for_update_on_startup": False},
            {"history": {"persistence": "none"}},
            {"tools": {"update_plan": {"enabled": False}}},
            {"tools": {"experimental_request_user_input": {"enabled": False}}},
            {"features": {"code_mode": {"excluded_tool_namespaces": ["functions"]}}},
        ):
            self.assertIn(setting, settings)
        self.assertEqual(self.asked()["env"]["CODEX_EXEC_SERVER_URL"], "none")  # the second ban
        self.assertFalse([arg for arg in args if "bypass" in arg or "full-auto" in arg or "danger" in arg])

    def test_the_rules_and_the_form_of_the_answer_are_files_of_the_call(self) -> None:
        self.ask(schema=review.SCHEMA, effort="low")
        asked, given = self.asked(), self.options()
        here = Path(asked["here"])  # its real name, as macOS keeps temporary files behind a link
        (rules,) = [tomllib.loads(setting) for setting in given["-c"] if setting.startswith("model_instructions_file")]
        self.assertEqual(Path(rules["model_instructions_file"]).resolve(), here / "rules.md")
        self.assertEqual(asked["files"]["rules.md"], "RULES")
        (schema,) = given["--output-schema"]
        self.assertEqual(Path(schema).resolve(), here / "schema.json")
        form = json.loads(asked["files"]["schema.json"])
        self.assertIs(form["additionalProperties"], False)
        self.assertEqual(form["required"], review.SCHEMA["required"])
        self.assertEqual((given["-m"], given["--effort"]), (["a-model"], ["low"]))

    def test_what_it_stored_for_later_is_not_counted_twice(self) -> None:
        used = {"input_tokens": 100, "cached_input_tokens": 60, "cache_write_input_tokens": 30, "output_tokens": 5}
        self.assertEqual(
            ai_codex.usage(used, "a-model"), ai.Usage(model="a-model", sent=10, stored=30, cached=60, written=5)
        )

    def test_a_long_message_is_cut_short(self) -> None:
        self.assertEqual(len(ai_codex.failure("so " * 500).detail), 300)

    def test_the_first_call_goes_alone(self) -> None:
        self.ask()
        self.assertIn("codex", ai_program._ended)

    def test_your_organisations_certificates_are_passed_on(self) -> None:
        self.ask()
        self.assertNotIn("CODEX_CA_CERTIFICATE", self.asked()["env"])
        with mock.patch.dict(os.environ, CODEX_CA_CERTIFICATE="/ca.pem"):
            self.ask()
        self.assertEqual(self.asked()["env"]["CODEX_CA_CERTIFICATE"], "/ca.pem")

    def test_without_a_form_or_an_effort_neither_is_named(self) -> None:
        self.ask()
        self.assertFalse(self.options().keys() & {"--output-schema", "--effort"})

    def test_a_remark_on_the_way_is_not_the_answer(self) -> None:
        said = [
            {"type": "item.completed", "item": {"type": "agent_message", "text": text, "phase": phase}}
            for text, phase in (
                ("Let me look.", "commentary"),
                ("The answer.", "final_answer"),
                ("Done.", "commentary"),
            )
        ]
        warned = {"type": "item.completed", "item": {"type": "error", "message": "model metadata not found"}}
        out = "\n".join(json.dumps(line) for line in (warned, *said, {"type": "turn.completed", "usage": {}}))
        self.assertEqual(self.ask(out=out).text, "The answer.")

    def test_an_answer_that_came_with_any_tool_is_thrown_away(self) -> None:
        for kind in (
            "command_execution",
            "file_change",
            "mcp_tool_call",
            "web_search",
            "todo_list",
            "one_of_next_year",
        ):
            for event in ("item.started", "item.completed"):
                line = json.dumps({"type": event, "item": {"id": "item_9", "type": kind}})
                with self.subTest(kind, event=event), self.assertRaises(ai.Failed) as failed:
                    self.ask(out=f"{line}\n{recorded(self.name, 'answer')}", exit=0)
                self.assertIs(failed.exception.fault, Fault.USED_TOOLS)

    def test_its_words_in_its_own_source_are_each_known(self) -> None:
        # The texts in protocol/src/error.rs, codex-api/src/api_bridge.rs and login/src/auth/manager.rs of 0.180.0
        # that could not be recorded against a stand-in server.
        renew = "Your access token could not be refreshed because"
        for said, fault in {
            "You’ve hit your usage limit for gpt-6.2-sol. Switch to another model now, or try again later.": Fault.LIMIT,
            "Your workspace is out of credits. Add credits to continue.": Fault.NO_CREDIT,
            "You hit your spend cap set by the owner of your workspace.": Fault.SPENT,
            "Your API project has reached its spend limit.": Fault.SPENT,
            f"{renew} your refresh token was already used. Please log out and sign in again.": Fault.SIGNED_OUT,
            f"{renew} you have since logged out or signed in to another account.": Fault.SIGNED_OUT,
            "workspace routing discovery unauthorized (401)": Fault.SIGNED_OUT,
            "This request has been flagged for possible cybersecurity risk.": Fault.REFUSED,
            "This request was blocked due to a misalignment policy violation.": Fault.REFUSED,
            "Codex ran out of room in the model's context window.": Fault.CUT_SHORT,
            "Selected model is at capacity. Please try a different model.": Fault.OVERLOADED,
            "unexpected status 503 Service Unavailable: x": Fault.OVERLOADED,
            "exceeded retry limit, last status: 502 Bad Gateway": Fault.OVERLOADED,
            "Access blocked by Cloudflare. This usually happens when connecting from a restricted region": Fault.NOT_ALLOWED,
            "unexpected status 403 Forbidden: x": Fault.NOT_ALLOWED,
            "rate limit exceeded: slow down": Fault.TOO_MANY,
            "Connection failed: error sending request for url": Fault.UNREACHED,
            "stream disconnected before completion: Transport error": Fault.DROPPED,
            "request timed out": Fault.SLOW,
            "The model `x` does not exist or you do not have access to it.": Fault.NO_MODEL,
            "something new": Fault.BROKEN,
        }.items():
            with self.subTest(said):
                self.assertIs(ai_codex.failure(said).fault, fault)

    def test_a_failure_that_speaks_of_one_advert_never_stops_a_run_and_the_others_do(self) -> None:
        one = {case for case, fault in self.cases.items() if fault in ai.ONE_QUESTION}
        self.assertEqual(
            one, {"tool-attempt", "server-error", "refused-prompt", "refused-half-way", "cut-short", "empty"}
        )

    def test_a_codex_that_no_longer_knows_a_switch_is_not_a_run_of_failed_adverts(self) -> None:
        with self.assertRaises(ai.Failed) as failed:
            self.ask("unknown-switch")
        self.assertIn("Update rolecrawl, or go back to Codex 0.180.0.", failed.exception.detail)

    # The sign-in

    def test_your_own_sign_in_is_linked_and_never_copied(self) -> None:
        self.ask()
        asked = self.asked()
        self.assertEqual(asked["links"], {name: str(self.yours / name) for name in ("auth.json", "auth.lock")})
        self.assertEqual(asked["env"]["CODEX_HOME"], str(self.home))
        self.assertEqual(Path(asked["env"]["CODEX_SQLITE_HOME"]).resolve(), Path(asked["here"]))
        self.assertEqual((self.yours / "auth.json").read_text(encoding="utf-8"), '{"made": "up"}')
        self.assertTrue((self.home / "auth.json").is_symlink())  # it stays for the next call

    def test_it_follows_your_codex_to_another_folder(self) -> None:
        self.ask()
        other = self.state / "other"
        self.yours.rename(other)
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(other)}):
            self.ask()
        self.assertEqual(self.asked()["links"]["auth.json"], str(other / "auth.json"))

    def test_a_sign_in_made_for_rolecrawl_alone_is_used_and_kept(self) -> None:
        (self.yours / "auth.json").unlink()
        self.home.mkdir(parents=True)
        (self.home / "auth.json").write_text('{"its": "own"}', encoding="utf-8")
        self.ask()
        self.assertEqual(self.asked()["links"], {})
        self.assertEqual((self.home / "auth.json").read_text(encoding="utf-8"), '{"its": "own"}')

    def test_with_no_sign_in_codex_is_asked_nothing(self) -> None:
        (self.yours / "auth.json").unlink()
        for config, fault in {
            "": Fault.SIGNED_OUT,
            'cli_auth_credentials_store = "file"': Fault.SIGNED_OUT,
            'cli_auth_credentials_store = "keyring"': Fault.BLOCKED,
            'cli_auth_credentials_store = "auto"': Fault.BLOCKED,
            "not = = toml": Fault.SIGNED_OUT,
        }.items():
            (self.yours / "config.toml").write_text(config, encoding="utf-8")
            with self.subTest(config), self.assertRaises(ai.Failed) as failed:
                self.ask()
            self.assertIs(failed.exception.fault, fault)
            self.assertFalse(Path(self.told["asked"]).exists())
        self.assertIn('Add cli_auth_credentials_store = "file"', ai_codex.IN_KEYRING)

    def test_setup_can_tell_whether_you_are_signed_in_without_starting_codex(self) -> None:
        row = ai.PROVIDERS["codex"]
        with ai_allowed():
            self.assertFalse(ai.signed_out(row))
            (self.yours / "auth.json").unlink()
            self.assertTrue(ai.signed_out(row))
            (self.yours / "config.toml").write_text('cli_auth_credentials_store = "keyring"', encoding="utf-8")
            with self.assertRaises(ai.Failed) as failed:
                ai.signed_out(row)
            self.assertIs(failed.exception.fault, Fault.BLOCKED)
            with mock.patch.dict(ai_program.ENV, {"PATH": ""}), self.assertRaises(ai.Failed) as failed:
                ai.signed_out(row)
            self.assertIs(failed.exception.fault, Fault.MISSING)
        self.assertFalse(Path(self.told["asked"]).exists())

    def test_where_no_link_can_be_made_it_says_how_to_sign_in_for_rolecrawl(self) -> None:
        with (
            mock.patch.object(Path, "symlink_to", side_effect=OSError(1314, "A required privilege is not held")),
            self.assertRaises(ai.Failed) as failed,
        ):
            self.ask()
        self.assertIs(failed.exception.fault, Fault.BLOCKED)
        self.assertIn(f"set CODEX_HOME to {self.home} in a terminal, and run `codex login`", failed.exception.detail)
        self.assertFalse((self.home / "auth.json").exists())


class TheFirstCallGoesAlone(unittest.TestCase):
    """A sign-in is renewed with a token that works once, so three calls must not all start by renewing it."""

    def setUp(self) -> None:
        patch: Any = mock.patch.object(ai_program, "_ended", {})
        patch.start()
        self.addCleanup(patch.stop)
        self.row = ai.PROVIDERS["codex"]

    def three(self, together: int) -> list[str]:
        """What three calls at once do, in order. The last `together` of them end only once they are all at work."""
        events, meet = list[str](), threading.Barrier(together)

        def call() -> None:
            with ai_program.first_alone(self.row):
                events.append("starts")
                if events.count("starts") > 3 - together:
                    meet.wait(PATIENCE)
                events.append("ends")

        threads = [threading.Thread(target=call) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return events

    def test_the_others_wait_for_it_and_then_go_together(self) -> None:
        self.assertEqual(self.three(together=2), ["starts", "ends", "starts", "starts", "ends", "ends"])

    def test_none_waits_while_calls_keep_coming(self) -> None:
        with ai_program.first_alone(self.row):
            pass
        self.assertEqual(self.three(together=3), ["starts"] * 3 + ["ends"] * 3)

    def test_after_a_minute_without_one_the_next_goes_alone_again(self) -> None:
        with ai_program.first_alone(self.row):
            pass
        ai_program._ended["codex"] -= ai_program.QUIET + 1
        self.assertEqual(self.three(together=2)[:2], ["starts", "ends"])

    def test_one_that_fails_lets_the_others_go_on(self) -> None:
        with self.assertRaises(ai.Failed), ai_program.first_alone(self.row):
            raise ai.Failed(Fault.SLOW)
        self.assertEqual(self.three(together=3).count("ends"), 3)


class TheEnvironmentMadeFromNothing(unittest.TestCase):
    def test_a_proxy_a_certificate_and_your_folders_are_passed_on_and_nothing_else(self) -> None:
        yours = {
            "HOME": "/home/me",
            "https_proxy": "http://proxy:3128",
            "SSL_CERT_FILE": "/etc/company.pem",
            "OPENAI_API_KEY": "sk-made-up",
            "OPENAI_BASE_URL": "https://elsewhere.example.com",
            "CODEX_ACCESS_TOKEN": "made-up",
            "LD_PRELOAD": "/x.so",
        }
        with mock.patch.dict(os.environ, yours, clear=True):
            env = ai_program.bare_env(CODEX_HOME="/its/own")
        expected = {
            "HOME": "/home/me",
            "https_proxy": "http://proxy:3128",
            "SSL_CERT_FILE": "/etc/company.pem",
            "PATH": ai_program.ENV["PATH"],
            "TERM": "dumb",
            "ROLECRAWL_HEADLESS": "1",
            "CODEX_HOME": "/its/own",
        }
        if sys.platform == "win32":  # which has one variable for both spellings of its name
            expected["HTTPS_PROXY"] = expected["https_proxy"]
        self.assertEqual(env, expected)

    @unittest.skipUnless(sys.platform == "win32", "the names Windows gives them")
    def test_windows_gets_what_its_programs_cannot_start_without(self) -> None:
        self.assertIn("SYSTEMROOT", {name.upper() for name in ai_program.bare_env()})


if __name__ == "__main__":
    unittest.main()
