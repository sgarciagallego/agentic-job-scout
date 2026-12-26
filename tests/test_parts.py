"""Tests for parts.py: init --only jobs, --only skills and --only ai."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import calibrate, choose_ai, files, init, parts, questions, saved_files, settings

from .support import TEST_CONFIG

FLOOR = "What's the lowest yearly salary you'd take, in EUR?"
TITLE_WORDS = "Which words in a job title rule it out?"
NEVER = "Which kinds of role should always be left out?"
WATCH = "Which companies should every run check?"
MISSING = "Which skills are you missing?"
TRIED = "Which tools have you only tried?"


class Parts(unittest.TestCase):
    """One part of the questions, asked of someone who is set up."""

    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "config.toml"
        self.enterContext(mock.patch.dict(saved_files.SAVED_IN, {questions.STOPPED_FILE: self.root}))
        self.enterContext(mock.patch("rolecrawl.settings_file.config_path", return_value=self.path))
        self.enterContext(mock.patch.object(saved_files, "REVIEWS", self.root))
        self.old = files.read_toml(TEST_CONFIG) | {"country": "Germany", "currency": "", "salary_floor": 0}
        self.old |= {"title_exclude": [], "never": [], "employment": "", "work_setup": ["remote"]}
        self.old |= {"watchlist": [{"name": "Bolt", "careers_url": "https://bolt.com/jobs"}], "claim_rules": []}
        self.write(self.old)

    def write(self, held: dict[str, Any]) -> None:
        body = "".join(f"{k} = {files.toml_value(v)}\n" for k, v in held.items())
        self.path.write_text(f"# my comment\n{body}", encoding="utf-8")

    def ask(self, part: str, typed: dict[str, list[str]], stop_at: str = "") -> str:
        self.asked: list[str] = []
        self.hints: dict[str, str] = {}
        waiting = {q: list(a) for q, a in typed.items()}

        def answer(question: str, default: str = "", _note: str = "", hint: str = "") -> str:
            self.asked.append(question)
            self.hints[question] = hint
            if question == stop_at:
                raise KeyboardInterrupt
            return (waiting[question].pop(0) if waiting.get(question) else "") or default

        said = io.StringIO()
        with mock.patch("rolecrawl.ui.ask", side_effect=answer), contextlib.redirect_stderr(said):
            try:
                init.ask_part(part)
            except KeyboardInterrupt:
                said.write("stopped")
        return " ".join(said.getvalue().split())

    def changed(self) -> dict[str, Any]:
        now = files.read_toml(self.path)
        return {k: v for k, v in now.items() if v != self.old.get(k)}

    def rated(self, *adverts: tuple[str, str]) -> None:
        """Adverts that were ruled out, as (title, the gap that was named)."""
        jobs = [{"title": t, "verdict": {"decision": "exclude", "gaps": gap}} for t, gap in adverts]
        (self.root / "2026-12-01_reviewed.json").write_text(json.dumps(jobs), encoding="utf-8")

    def test_enter_all_the_way_changes_nothing(self) -> None:
        before = self.path.read_bytes()
        for part in ("jobs", "skills"):
            with self.subTest(part):
                self.assertIn("Nothing was changed", self.ask(part, {}))
                self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.root.glob("*.bak")), [])

    def test_only_what_you_change_is_written_and_a_list_of_companies_is_added_to(self) -> None:
        page = "What's the careers page of Shopify?"
        typed = {FLOOR: ["55k"], TITLE_WORDS: ["intern"], WATCH: ["Acme https://acme.com/careers, Shopify"]}
        self.ask("jobs", typed | {page: ["https://shopify.com/careers"]})
        now = self.changed()
        self.assertEqual(set(now), {"salary_floor", "title_exclude", "watchlist"})
        self.assertEqual((now["salary_floor"], now["title_exclude"]), (55000, ["intern"]))
        self.assertEqual([c["name"] for c in now["watchlist"]], ["Bolt", "Acme", "Shopify"])
        self.assertIn("# my comment", self.path.read_text(encoding="utf-8"))

    def test_going_back_over_a_list_never_adds_an_entry_twice(self) -> None:
        self.ask(
            "jobs",
            {
                WATCH: ["Acme https://acme.com/careers", "back", "Acme https://acme.com/careers"],
                "Is this right?": ["4", "4"],
            },
        )
        self.assertEqual([c["name"] for c in self.changed()["watchlist"]], ["Bolt", "Acme"])

    def test_none_empties_a_list(self) -> None:
        self.write(self.old | {"never": ["gambling"]})
        self.ask("jobs", {NEVER: ["none"]})
        self.assertEqual(files.read_toml(self.path)["never"], [])

    def test_the_words_seen_most_in_titles_are_named_apart_from_your_own(self) -> None:
        mine = self.old["job_titles"][0].replace("*", "")
        self.rated((f"Senior {mine}", ""), (f"Senior {mine} (m/w/d)", ""), (f"Lead {mine}", ""))
        self.ask("jobs", {})
        self.assertIn("Seen most so far: senior (2).", self.hints[TITLE_WORDS])

    def test_the_gaps_that_ruled_out_most_adverts_are_named(self) -> None:
        self.rated(("a", "needs Kubernetes"), ("b", "Kubernetes and Java"))
        self.ask("skills", {MISSING: ["Kubernetes"]})
        self.assertIn("Named most in adverts that were ruled out: Kubernetes (2), Java (1).", self.hints[MISSING])
        self.assertEqual(self.changed(), {"off_stack_must_haves": ["Kubernetes"]})
        self.assertEqual(calibrate.named_gaps([], [])[0], 0)

    def test_a_tool_you_only_tried_becomes_a_rule_that_still_lets_you_say_so(self) -> None:
        said = self.ask("skills", {TRIED: ["Vue.js, C++, .NET"]})
        self.assertIn("claims C++, which you've only tried;", said)
        self.assertNotIn(r"(?<!\w)", said)
        rules = [settings.rule_regex(rule) for rule in self.changed()["claim_rules"]]
        for rule, claimed, other in zip(rules, ("Vue.js", "C++", ".NET"), ("Vuex", "xC++x", "x.NETx"), strict=True):
            self.assertTrue(rule.search(f"I use {claimed}."))
            self.assertFalse(rule.search(f"I use {other} daily"))

    def test_a_stopped_part_goes_on_and_writes_nothing_until_then(self) -> None:
        before = self.path.read_bytes()
        said = self.ask("jobs", {FLOOR: ["55k"]}, stop_at=TITLE_WORDS)
        self.assertIn(f"run {files.program()} init --only jobs to go on", said)
        self.assertEqual(self.path.read_bytes(), before)
        self.ask("jobs", {})
        self.assertNotIn(FLOOR, self.asked)
        self.assertEqual(self.changed(), {"salary_floor": 55000})

    def test_the_ai_alone_is_asked_for_and_changed(self) -> None:
        with (
            mock.patch.object(choose_ai, "ready", return_value=["claude-code"]),
            mock.patch.object(choose_ai, "get_ready", return_value=True),
        ):
            self.ask("ai", {"Which AI should do the work?": ["gemini"]})
        self.assertEqual(self.asked, ["Which AI should do the work?"])
        self.assertEqual(self.changed()["ai_provider"], "gemini")

    def test_with_no_settings_yet_it_says_to_run_init_first(self) -> None:
        self.path.unlink()
        with self.assertRaisesRegex(SystemExit, f"Run {files.program()} init first"):
            init.ask_part("jobs")

    def test_a_part_goes_with_no_option_that_asks_nothing(self) -> None:
        self.assertEqual(set(parts.PARTS), {"ai", "jobs", "skills"})
        for more in ("--defaults", "--force"):
            with (
                self.subTest(more),
                mock.patch("sys.argv", ["rolecrawl init", "--only", "jobs", more]),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as stop,
            ):
                init.options()
            self.assertEqual(stop.exception.code, 2)
