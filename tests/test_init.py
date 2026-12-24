"""Tests for init.py: setup, its questions, and running it again."""

from __future__ import annotations

import contextlib
import errno
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import (
    ai_claude_code,
    ai_program,
    answers,
    binned,
    cards,
    changes,
    common,
    draft,
    files,
    gate,
    init,
    migrate,
    roles,
    settings,
    ui,
)

from .support import CFG, EXAMPLE, TEST_CONFIG, Trace, held_files, index_note, listing, own_state_folder, posix_only


class WhereYouWork(unittest.TestCase):
    def test_employment_is_asked_again_until_it_names_a_kind_of_contract(self) -> None:
        answers = iter(["6", "4", "1, 4"])
        with mock.patch("rolecrawl.ui.ask", side_effect=lambda *_, **__: next(answers)), mock.patch("builtins.print"):
            self.assertEqual(init.employment_types(False), ["permanent", "part-time"])
        self.assertEqual(init.employment_types(True), ["permanent"])

    def test_hybrid_asks_for_office_days_and_places(self) -> None:
        from rolecrawl import init

        answers = iter(["Leeds", "1 2", "", "3", "1, 3"])  # home, setup, places (Enter keeps Leeds), days, employment
        with (
            mock.patch("builtins.input", lambda *_: next(answers)),
            mock.patch("rolecrawl.ui.interactive", return_value=True),
            mock.patch("builtins.print"),
        ):
            got = init.where_you_work(False)
        self.assertEqual(
            got,
            {
                "home": "Leeds",
                "work_setup": ["remote", "hybrid"],
                "commutable": ["Leeds"],
                "office_days_max": 3,
                "employment_types": ["permanent", "contract"],
            },
        )

    def test_remote_only_skips_office_questions(self) -> None:
        from rolecrawl import init

        answers = iter(["", "1", ""])
        with (
            mock.patch("builtins.input", lambda *_: next(answers)),
            mock.patch("rolecrawl.ui.interactive", return_value=True),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(
                init.where_you_work(False), {"home": "", "work_setup": ["remote"], "employment_types": ["permanent"]}
            )

    def test_places_and_office_days_the_file_has_are_never_asked_for(self) -> None:
        asked: list[str] = []

        def ask(question: str, default: str = "", *_: Any, **__: Any) -> str:
            asked.append(question)
            return "1, 2" if "ways of working" in question else default

        have: dict[str, Any] = {"home": "Leeds", "commutable": ["Leeds", "York"], "office_days_max": 4}
        with mock.patch("rolecrawl.ui.ask", side_effect=ask), contextlib.redirect_stderr(io.StringIO()):
            got = init.where_you_work(False, have)
            self.assertEqual(got, {"work_setup": ["remote", "hybrid"], "employment_types": ["permanent"]})
            self.assertEqual(len(asked), 2)
            # A file from someone remote has an empty list, which says nothing about where an office could be.
            got = init.where_you_work(False, have | {"commutable": []})
        self.assertEqual(got["commutable"], ["Leeds"])

    def test_office_roles_need_a_place(self) -> None:
        self.assertTrue(
            any("commutable" in p for p in settings.problems(dict(CFG, work_setup=["hybrid"], commutable=[])))
        )
        self.assertTrue(any("office_days_max" in p for p in settings.problems(dict(CFG, office_days_max=6))))

    def test_review_rule_matches_the_setup(self) -> None:
        from rolecrawl.review import where_they_work

        self.assertEqual(where_they_work(CFG, "United Kingdom"), "remote and open to someone living in United Kingdom")
        cfg = CFG | {"work_setup": ["remote", "hybrid"], "commutable": ["Leeds", "York"], "office_days_max": 2}
        self.assertEqual(
            where_they_work(cfg, "United Kingdom"),
            "remote and open to someone living in United Kingdom or hybrid asking at most 2 office days a week,"
            " with the office in or near Leeds, York",
        )

    def test_rules_from_your_answers(self) -> None:
        from rolecrawl import init

        asked: list[str] = []

        def page(question: str, *_: Any, **__: Any) -> str:
            asked.append(question)
            return "" if "Bolt" in question else "shopify.com/careers"

        with mock.patch("builtins.print"), mock.patch("rolecrawl.ui.ask", side_effect=page):
            watch = init._watchlist(
                "Acme https://acme.com/careers, https://www.example.org/jobs, Shopify, Bolt https://www.linkedin.com/company/bolt"
            )
        self.assertEqual(
            asked, ["What's the careers page of Shopify?", "What's the careers page of Bolt?"]
        )  # one not given, and one never read
        self.assertEqual(
            watch,
            [
                {"name": "Acme", "careers_url": "https://acme.com/careers"},
                {"name": "Example", "careers_url": "https://www.example.org/jobs"},
                {"name": "Shopify", "careers_url": "https://shopify.com/careers"},
            ],
        )
        with mock.patch("builtins.print"):
            self.assertEqual(
                init._watchlist("Acme https://acme.com/careers and Bolt: https://bolt.com/jobs"),
                [
                    {"name": "Acme", "careers_url": "https://acme.com/careers"},
                    {"name": "Bolt", "careers_url": "https://bolt.com/jobs"},
                ],
            )
        rule = init._claims(["Vue.js"])[0]
        self.assertTrue(settings.rule_regex(rule).search("I built it in Vue.js"))
        self.assertFalse(settings.rule_regex(rule).search("I built it in Vuex"))
        for tool in ("C++", "C#", ".NET"):
            with self.subTest(tool):
                claimed = settings.rule_regex(init._claims([tool])[0])
                self.assertTrue(claimed.search(f"I use {tool} daily, and {tool}."))
                self.assertFalse(claimed.search(f"I use x{tool}x daily"))

    def test_setup_with_every_default_checks_out(self) -> None:
        from rolecrawl import init

        with mock.patch("builtins.print"):
            cfg = init.new_config(True)
        self.assertEqual(settings.problems(cfg), [])
        self.assertEqual(cfg["work_setup"], ["remote"])
        self.assertEqual(cfg["locale"], "en-GB")


class SetupRerun(unittest.TestCase):
    """Running ./rolecrawl init again lists what's set and keeps it, as npm init and aws configure do."""

    def test_values_read_on_one_line_as_config_toml_would(self) -> None:
        from rolecrawl import init

        self.assertEqual(init.shown(True), "yes")
        self.assertEqual(init.shown(""), "(empty)")
        self.assertEqual(init.shown([]), "(none)")
        self.assertEqual(init.shown(["a", "b"]), "a, b")
        self.assertEqual(init.shown([{"name": "Acme", "url": "u"}]), "name = Acme, url = u")
        self.assertEqual(init.shown(str(Path.home() / "Notes")), f"~{os.sep}Notes")

    def test_rerun_lists_set_values_by_group_and_counts_the_rest(self) -> None:
        from rolecrawl import init

        out = io.StringIO()
        with contextlib.redirect_stderr(out), mock.patch.dict(os.environ, {"NO_COLOR": "1"}):  # messages: stderr
            urls = dict.fromkeys(("notify_url", "heartbeat_url"), "https://hooks.example/s3cret")
            init.show_settings({"applicant_name": "Alex Example", "salary_floor": 60000} | urls, Path("config.toml"))
        text = out.getvalue()
        self.assertIn("Already set", text)
        self.assertRegex(text, r"About you\n  applicant_name\s+Alex Example")
        self.assertIn("salary_floor", text)
        self.assertNotIn("candidate", text)  # not in the file, so not listed as set
        self.assertNotIn("s3cret", text)
        self.assertRegex(text, r"notify_url\s+set, and hidden")
        self.assertIn(f"{len(settings.SETTINGS) - 4} more are still unset, so they use their defaults", text)


class SettingsStep(unittest.TestCase):
    """init's settings step, run on a file of its own."""

    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "config.toml"

    def run_setup(self, old: dict[str, Any], d: bool, answers: dict[str, str] | None = None) -> str:
        """init's settings step on this file, answering `answers` and taking the default elsewhere: what it said."""
        self.path.write_text("".join(f"{k} = {files.toml_value(v)}\n" for k, v in old.items()), encoding="utf-8")
        self.before = self.path.read_bytes()
        self.asked: list[tuple[str, str]] = []

        def answer(question: str, default: str = "", *_: Any, **__: Any) -> str:
            self.asked.append((question, default))
            return (answers or {}).get(question, default)

        said = io.StringIO()
        with (
            mock.patch("rolecrawl.common.config_path", return_value=self.path),
            mock.patch("rolecrawl.ui.ask", side_effect=answer),
            mock.patch("rolecrawl.ui.confirm", side_effect=lambda _question, default=False: default),
            contextlib.redirect_stderr(said),
        ):
            try:
                init.settings_file(d)
            except SystemExit as e:
                said.write(f"\nexit {e.code}")
        return said.getvalue()

    def assert_original_kept(self) -> None:
        self.assertEqual([p.read_bytes() for p in self.root.glob("config.toml.*.bak")], [self.before])


class AskedAgain(unittest.TestCase):
    """An answer init cannot read is asked again, and stopping halfway keeps the answers (init.keeping_answers)."""

    FLOOR = "What's the lowest yearly salary you'd take, in CAD?"

    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "settings" / "config.toml"
        self.enterContext(mock.patch.dict(common.SAVED_IN, {init.STOPPED_FILE: self.root}))
        self.enterContext(mock.patch("rolecrawl.common.config_path", return_value=self.path))
        # Never the name on the account that runs the tests, nor the country its clock is set to.
        self.account = self.enterContext(mock.patch.object(init, "account_name", return_value=""))
        self.here = self.enterContext(mock.patch("rolecrawl.places.here", return_value=""))
        self.hints: dict[str, str] = {}
        self.times: Counter[str] = Counter()

    # What Enter gives at a question with no default, so that a test answers only what it is about.
    NEEDED: ClassVar[dict[str, str]] = {
        "What's your full name?": "Sam Lee",
        "Which country do you live in?": "United Kingdom",
        "What are you best at?": "testing",
    }

    def answer(self, typed: dict[str, list[str]], stop_at: str = "") -> tuple[str, dict[str, str]]:
        """A new setup at a terminal, answered from `typed` and then by Enter: what it said, and each default shown."""
        shown: dict[str, str] = {}
        self.times.clear()

        def ask(question: str, default: str = "", _note: str = "", hint: str = "") -> str:
            shown[question] = default
            self.hints[question] = hint
            self.times[question] += 1
            if self.times[question] > 20:  # an answer refused each time would be asked about for ever
                raise AssertionError(f"asked again and again: {question}")
            if question == stop_at:
                raise KeyboardInterrupt
            waiting = typed.get(question)
            if waiting:
                return waiting.pop(0) or default
            return default or self.NEEDED.get(question, "")

        said = io.StringIO()
        with (
            mock.patch("rolecrawl.ui.ask", side_effect=ask),
            mock.patch("rolecrawl.ui.confirm", return_value=False),
            contextlib.redirect_stderr(said),
        ):
            try:
                with init.keeping_answers(False):
                    init.settings_file(False)
            except KeyboardInterrupt:
                said.write("stopped")
        return " ".join(said.getvalue().split()), shown

    def test_each_answer_it_cannot_read_is_asked_again_and_setup_finishes(self) -> None:
        typed = {
            "Which country do you live in?": ["Canadia", "Canada"],
            "Which currency should pay be shown in?": ["loonies", ""],
            self.FLOOR: ["a lot", "$110,000"],
            "Which job titles are you looking for?": [",", "ios* or android*, mobile developer"],
            "Which language and spelling should your letters use?": ["/vault", "fr-CA"],
            "Where should the tracker's notes go?": ["Notes", str(self.root / "Notes")],
            "Where should your Evidence.md go?": ["~/cv.pdf", str(self.root / "Evidence.md")],
            "Where's your master CV, as an HTML file?": [str(self.root / "cv.docx"), ""],
            "Which days should it run?": ["sometimes", "Mon, Thu"],
            "At what times?": ["7", "7:30 am"],
            "How should it reach Claude?": ["chatgpt", "claude code"],
            "How many calls to Claude a day, at most?": ["lots", "300"],
        }
        said, _ = self.answer(typed)
        self.assertEqual([left for left in typed.values() if left], [])
        self.assertIn("Did you mean Canada?", said)
        cfg = files.read_toml(self.path)
        self.assertEqual((cfg["country"], cfg["salary_floor"], cfg["locale"]), ("Canada", 110000, "fr-CA"))
        self.assertEqual(cfg["evidence_file"], str(self.root / "Evidence.md"))
        self.assertEqual(Path(cfg["master_cv"]), self.root / "Master CV.html")
        self.assertEqual((cfg["run_days"], cfg["run_times"]), (["Mon", "Thu"], ["07:30"]))
        self.assertEqual((cfg["ai_provider"], cfg["max_calls_per_day"]), ("claude-code", 300))
        self.assertEqual(cfg["job_titles"], ["ios*", "android*", "mobile developer"])
        self.assertEqual(cfg["search_terms"], ["ios", "android", "mobile developer"])  # a site would search for the *
        self.assertEqual(settings.problems(cfg), [])

    def test_an_answer_that_says_nothing_is_never_saved_as_one(self) -> None:
        typed = {
            "How would you introduce yourself to someone you've just met?": ["no"],
            "What matters to you in work?": ["none"],
            "What do you enjoy outside work?": ["n/a"],
            "What's your right to work, as your CV should state it?": ["yes", "none"],
            "Which skills are you missing?": ["None"],
            "Which kinds of role should always be left out?": ["none"],
            "Is there anything else about employment terms?": ["no"],
            "Which words in a job title rule it out?": ["none"],
            "Which tools have you only tried?": ["none"],
            "What must your CV and letters never contain?": ["no"],
            "Which files say how you write?": ["none"],
            "Which companies should every run check?": ["none"],
            "Where's your master CV, as an HTML file?": ["none"],
        }
        said, _ = self.answer(typed)
        self.assertEqual([left for left in typed.values() if left], [])
        for question in typed:
            with self.subTest(question):
                self.assertEqual(self.times[question], 2 if "right to work" in question else 1)
        self.assertIn("Type the answer itself, not yes.", said)
        self.assertIn("Left empty.", said)
        cfg = files.read_toml(self.path)
        for name in (
            "elevator_pitch",
            "personal_values",
            "personal_interests",
            "right_to_work",
            "employment",
            "master_cv",
        ):
            self.assertFalse(cfg[name], name)
        for name in ("off_stack_must_haves", "never", "title_exclude", "claim_rules", "writing_guides", "watchlist"):
            self.assertFalse(cfg.get(name), name)
        self.assertNotIn("contains no", str(cfg["doc_bans"]))

    def test_days_written_as_people_write_them_are_said_back_and_saved_whole(self) -> None:
        said, _ = self.answer({"Which days should it run?": ["monthly", "Monday to Friday"]})
        self.assertIn("'monthly' is not a day.", said)
        self.assertIn("Read as weekdays.", said)
        self.assertEqual(files.read_toml(self.path)["run_days"], "weekdays")

    def test_yes_takes_the_answer_in_brackets_and_says_which_it_was(self) -> None:
        said, _ = self.answer({"Which language and spelling should your letters use?": ["yes"]})
        self.assertIn("Read as en-GB.", said)
        self.assertEqual(files.read_toml(self.path)["locale"], "en-GB")

    def test_no_name_or_country_is_offered_without_a_reason_and_enter_asks_again(self) -> None:
        typed = {"What's your full name?": ["", ""], "Which country do you live in?": ["", "Ontario", "Canada"]}
        with mock.patch.dict(self.NEEDED, {"Which country do you live in?": "", "What's your full name?": ""}):
            typed["What's your full name?"].append("Priya Tremblay")
            said, shown = self.answer(typed)
        self.assertEqual((shown["What's your full name?"], shown["Which country do you live in?"]), ("", ""))
        self.assertEqual(said.count("This one needs an answer."), 3)
        cfg = files.read_toml(self.path)
        self.assertEqual((cfg["applicant_name"], cfg["country"]), ("Priya Tremblay", "Canada"))

    def test_a_company_typed_without_a_page_has_its_page_asked_for(self) -> None:
        typed = {
            "Which companies should every run check?": ["Acme https://acme.com/careers, Bolt"],
            "What's the careers page of Bolt?": ["their site", "bolt.com/careers"],
        }
        said, _ = self.answer(typed)
        self.assertIn("'their site' is not a page's address", said)
        watched = {c["name"]: c["careers_url"] for c in files.read_toml(self.path)["watchlist"]}
        self.assertEqual(watched, {"Acme": "https://acme.com/careers", "Bolt": "https://bolt.com/careers"})

    def test_the_town_is_offered_for_office_days_and_a_whole_country_is_said_to_be_one(self) -> None:
        places_asked = "Which places could you get to for office days?"
        typed = {
            "Which town or area do you live in?": ["Leeds, UK"],
            "Which ways of working would you take?": ["1, 2"],
        }
        said, shown = self.answer(typed)
        self.assertIn("Read as Leeds.", said)
        self.assertEqual(shown[places_asked], "Leeds")
        cfg = files.read_toml(self.path)
        self.assertEqual((cfg["home"], cfg["commutable"]), ("Leeds", ["Leeds"]))
        self.assertNotIn("Every office", said)
        self.path.unlink()
        said, _ = self.answer(typed | {"Which ways of working would you take?": ["3"], places_asked: ["Malta"]})
        self.assertIn("Every office in Malta then counts as within reach.", said)
        self.assertEqual(files.read_toml(self.path)["commutable"], ["Malta"])

    def test_a_first_name_after_a_title_is_said_back(self) -> None:
        said, _ = self.answer({"What's your full name?": ["Dr Jo Lee"]})
        self.assertIn("Your first name is taken to be Jo.", said)
        cfg = files.read_toml(self.path)
        self.assertEqual((cfg["applicant_name"], cfg["first_name"]), ("Dr Jo Lee", "Jo"))

    def test_the_time_zone_is_named_only_beside_the_country_that_came_from_it(self) -> None:
        question = "Which country do you live in?"
        self.here.return_value = "Ireland"
        self.answer({question: ["Canada"]}, stop_at="What's your field?")
        self.assertIn("time zone", self.hints[question])
        _, shown = self.answer({})
        self.assertEqual(shown[question], "Canada")
        self.assertNotIn("time zone", self.hints[question])

    def test_the_country_of_the_clock_and_the_name_on_the_account_are_offered(self) -> None:
        self.here.return_value, self.account.return_value = "Ireland", "Aoife Byrne"
        _, shown = self.answer({})
        self.assertEqual(shown["Which country do you live in?"], "Ireland")
        cfg = files.read_toml(self.path)
        self.assertEqual(
            (cfg["country"], cfg["applicant_name"], cfg["first_name"]), ("Ireland", "Aoife Byrne", "Aoife")
        )

    def test_stopping_keeps_the_answers_and_the_next_setup_offers_them(self) -> None:
        typed = {"What's your full name?": ["Priya Tremblay"], "Which country do you live in?": ["Canada"]}
        said, _ = self.answer(typed | {self.FLOOR: ["lots", ""]}, stop_at="What's your field?")
        self.assertIn("No settings were written. Your answers are kept", said)
        self.assertFalse(self.path.exists())
        _, shown = self.answer({})
        self.assertEqual(shown["What's your full name?"], "Priya Tremblay")
        self.assertEqual(shown["Which country do you live in?"], "Canada")
        self.assertEqual(files.read_toml(self.path)["applicant_name"], "Priya Tremblay")
        self.assertFalse((self.root / init.STOPPED_FILE).exists())  # nothing left once the settings are written

    def test_no_strength_is_offered_and_with_defaults_your_titles_stand_in(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(init.new_config(True)["strengths"], ["software engineer", "software developer"])
        _, shown = self.answer({"What are you best at?": ["testing, "]})
        self.assertEqual(shown["What are you best at?"], "")
        self.assertEqual(files.read_toml(self.path)["strengths"], ["testing"])

    def test_a_refused_answer_is_never_the_default_the_next_time(self) -> None:
        self.answer({"Which country do you live in?": ["Canada"], self.FLOOR: ["lots"]}, stop_at="What's your field?")
        _, shown = self.answer({})
        self.assertEqual(shown[self.FLOOR], "0")

    def test_the_default_taken_after_a_refused_answer_replaces_the_one_that_was_kept(self) -> None:
        question = "Which language and spelling should your letters use?"
        self.answer({question: ["fr-CA"]}, stop_at="How should it reach Claude?")
        self.assertEqual(init.stopped_answers(), {question: "fr-CA", **self.NEEDED})
        _, shown = self.answer({question: ["/vault", ""]}, stop_at="How should it reach Claude?")
        self.assertEqual(shown[question], "en-GB")
        self.assertNotIn(question, init.stopped_answers())

    def test_an_accepted_default_is_not_kept_so_it_follows_a_country_changed_later(self) -> None:
        self.answer({}, stop_at="What's your field?")
        _, shown = self.answer({"Which country do you live in?": ["Germany"]})
        self.assertEqual(shown["Which currency should pay be shown in?"], "EUR")

    def test_settings_that_cannot_be_written_keep_the_answers(self) -> None:
        refused = PermissionError(errno.EACCES, "Permission denied", str(self.path))
        with mock.patch.object(init, "save", side_effect=refused), self.assertRaises(PermissionError):
            self.answer({"What's your full name?": ["Priya Tremblay"]})
        self.assertEqual(init.stopped_answers()["What's your full name?"], "Priya Tremblay")

    def test_every_answer_is_on_the_disk_before_the_next_question(self) -> None:
        kept: dict[str, dict[str, str]] = {}  # what a terminal closed at each question would leave

        def ask(question: str, default: str = "", *_: Any, **__: Any) -> str:
            kept[question] = init.stopped_answers()
            typed = {"What's your full name?": "Priya Tremblay", "Which country do you live in?": "Canada"}
            return typed.get(question) or default or self.NEEDED.get(question, "")

        with (
            mock.patch("rolecrawl.ui.ask", side_effect=ask),
            mock.patch("rolecrawl.ui.confirm", return_value=False),
            contextlib.redirect_stderr(io.StringIO()),
            init.keeping_answers(False),
        ):
            init.settings_file(False)
        name = {"What's your full name?": "Priya Tremblay"}
        self.assertEqual(kept["What's your full name?"], {})
        self.assertEqual(kept["Which country do you live in?"], name)
        self.assertEqual(
            kept["Which currency should pay be shown in?"], name | {"Which country do you live in?": "Canada"}
        )

    def test_a_refused_answer_never_reaches_the_disk(self) -> None:
        seen: list[dict[str, str]] = []

        def salary(answer: str, _code: str) -> int:
            seen.append(init.stopped_answers())
            if answer == "lots":
                raise ValueError("Not that.")
            seen.append(init.stopped_answers())
            return 0

        with mock.patch.object(answers, "salary", side_effect=salary):
            self.answer({"Which country do you live in?": ["Canada"], self.FLOOR: ["lots", ""]})
        self.assertEqual(len(seen), 3)
        for kept in seen:
            self.assertNotIn(self.FLOOR, kept)

    @posix_only("Windows has no such permissions")
    def test_the_answers_kept_are_readable_only_by_you(self) -> None:
        self.answer({"What's your full name?": ["Priya Tremblay"]}, stop_at="What's your field?")
        self.assertEqual((self.root / init.STOPPED_FILE).stat().st_mode & 0o777, 0o600)

    def test_answers_that_cannot_be_kept_stop_no_question_and_are_said_to_be_lost_at_the_end(self) -> None:
        full = OSError(errno.ENOSPC, "No space left on device")
        with mock.patch.object(common, "save_state", side_effect=full):
            said, _ = self.answer({"What's your full name?": ["Priya Tremblay"]}, stop_at="What's your field?")
        self.assertEqual(self.times["Which country do you live in?"], 1)
        self.assertEqual(said.count("No space left on device"), 1)
        self.assertIn("Your answers could not be kept", said)

    def test_a_setup_stopped_before_any_answer_does_not_speak_of_answers(self) -> None:
        said, _ = self.answer({}, stop_at="What's your full name?")
        self.assertIn("No settings were written.", said)
        self.assertNotIn("answers", said)

    def test_answers_saved_beside_a_mistake_in_the_file_are_not_said_to_be_lost(self) -> None:
        self.answer({})
        text = self.path.read_text(encoding="utf-8").replace('run_times = ["07:00"]', 'run_times = ["7am"]')
        lacking = "\n".join(line for line in text.splitlines() if not line.startswith("right_to_work ="))

        def ask(question: str, default: str = "", *_: Any, **__: Any) -> str:
            return "Full right to work" if "right to work" in question else default

        for saves in (True, False):
            self.path.write_text(lacking, encoding="utf-8")
            said = io.StringIO()
            with (
                self.subTest(saves=saves),
                mock.patch("rolecrawl.ui.ask", side_effect=ask),
                mock.patch("rolecrawl.ui.confirm", return_value=saves),  # Save your answers so far anyway?
                contextlib.redirect_stderr(said),
                self.assertRaises(SystemExit) as stop,
                init.keeping_answers(False),
            ):
                init.settings_file(False)
            self.assertEqual(stop.exception.code, 1)
            self.assertEqual("Full right to work" in self.path.read_text(encoding="utf-8"), saves)
            self.assertEqual("No settings were written" in said.getvalue(), not saves)
            self.assertEqual((self.root / init.STOPPED_FILE).exists(), not saves)

    def test_a_disk_that_fills_leaves_no_half_written_settings(self) -> None:
        full = [True]

        def to_disk(f: Any) -> None:
            if full.pop():
                f.flush()
                f.truncate(40)
                raise OSError(errno.ENOSPC, "No space left on device")

        with mock.patch.object(files, "to_disk", side_effect=to_disk), self.assertRaises(OSError):
            self.answer({"What's your full name?": ["Priya Tremblay"]})
        self.assertFalse(self.path.exists())  # an empty one would be taken for a finished one
        self.assertEqual(init.stopped_answers()["What's your full name?"], "Priya Tremblay")
        self.answer({})
        before = self.path.read_bytes()
        writes: dict[str, Callable[[], None]] = {
            "whole": lambda: init.save(self.path, {"applicant_name": "Sam Lee"}),
            "one line": lambda: init.update(self.path, {}, {"applicant_name": "Sam Lee"}),
        }
        for name, write in writes.items():
            full[:] = [False, True]  # there is room again to put back what was there
            with (
                self.subTest(name),
                mock.patch.object(files, "to_disk", side_effect=to_disk),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertRaises(OSError, write)
                self.assertEqual(self.path.read_bytes(), before)

    def test_a_fault_in_setup_itself_keeps_the_answers_too(self) -> None:
        with mock.patch.object(answers, "folder", side_effect=RuntimeError("a fault")), self.assertRaises(RuntimeError):
            self.answer({"What's your full name?": ["Priya Tremblay"]})
        self.assertEqual(init.stopped_answers()["What's your full name?"], "Priya Tremblay")

    def test_a_folder_that_cannot_be_written_to_stops_setup_before_the_first_question(self) -> None:
        refused = PermissionError(errno.EACCES, "Permission denied", str(self.root))
        with (
            mock.patch("tempfile.TemporaryFile", side_effect=refused),
            mock.patch.object(init, "new_config", side_effect=AssertionError("asked a question")),
            self.assertRaises(PermissionError),
        ):
            init.settings_file(False)

    def test_a_damaged_file_of_answers_is_no_reason_to_stop(self) -> None:
        for text in ("{", "[1]"):
            (self.root / init.STOPPED_FILE).write_text(text, encoding="utf-8")
            with self.subTest(text):
                self.assertEqual(init.stopped_answers(), {})

    def test_a_default_that_cannot_be_read_ends_a_setup_nobody_answers(self) -> None:
        def refuse(_: str) -> None:
            raise ValueError("Not that.")

        with self.assertRaises(SystemExit) as stop:
            init.ask_until_read("Which?", "x", True, refuse)
        self.assertEqual(stop.exception.code, "Not that.")

    def test_with_no_terminal_a_question_ends_setup_instead_of_waiting(self) -> None:
        with mock.patch("rolecrawl.ui.interactive", return_value=False), self.assertRaises(SystemExit) as stop:
            init.ask_until_read("Which?", "", False, answers.country)
        self.assertIn("no terminal", str(stop.exception.code))

    @posix_only("Windows has no such permissions")
    def test_new_settings_are_private_and_ones_already_there_keep_their_rights(self) -> None:
        self.answer({})
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
        self.path.chmod(0o644)
        self.path.parent.chmod(0o755)
        init.save(self.path, files.read_toml(self.path))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o755)

    def test_one_day_chosen_now_is_never_asked_about_later(self) -> None:
        self.answer({"Which days should it run?": ["Mondays"]})
        self.assertEqual(files.read_toml(self.path)["run_days"], ["Mon"])
        with mock.patch("sys.stderr.isatty", return_value=True, create=True), mock.patch("rolecrawl.ui.warn") as said:
            common.say_one_day(files.read_toml(self.path))
        said.assert_not_called()

    def test_the_summary_line_offered_says_an_ios_developer(self) -> None:
        self.assertEqual([init.article(w) for w in ("iOS developer", "UX designer")], ["an", "a"])


class NameOnTheAccount(unittest.TestCase):
    """Only a person's full name on this computer's account is offered (init.account_name)."""

    @posix_only("Windows has no such list of accounts")
    def test_a_full_name_is_offered_and_no_other(self) -> None:
        for field, uid, offered in (
            ("Jo Lee,,,", 1000, "Jo Lee"),
            ("Jo Lee", 1000, "Jo Lee"),
            ("jo", 1000, ""),
            ("Default User", 1000, ""),
            ("", 1000, ""),
            ("System Administrator", 0, ""),
            ("Jo Lee", 0, ""),  # root's account is nobody's
        ):
            entry = mock.Mock(pw_gecos=field)
            with (
                self.subTest(field, uid=uid),
                mock.patch("pwd.getpwuid", return_value=entry),
                mock.patch("os.getuid", return_value=uid),
            ):
                self.assertEqual(init.account_name(), offered)
        with mock.patch("pwd.getpwuid", side_effect=KeyError):  # a container's user can have no entry
            self.assertEqual(init.account_name(), "")


class PlacesWithNobodyToAsk(SettingsStep):
    """--defaults on settings that take hybrid roles and name no place to travel to."""

    def test_setup_says_that_hybrid_and_on_site_roles_need_a_place(self) -> None:
        old = files.read_toml(TEST_CONFIG) | {"work_setup": ["hybrid", "on-site"], "home": ""}
        said = " ".join(self.run_setup({k: v for k, v in old.items() if k != "commutable"}, True).split())
        self.assertIn("Hybrid and on-site roles need a place you could get to. Add commutable", said)

    def test_the_town_you_live_in_is_the_place_when_the_settings_have_one(self) -> None:
        old = files.read_toml(TEST_CONFIG) | {"work_setup": ["hybrid"], "home": "Leeds, UK"}
        self.run_setup({k: v for k, v in old.items() if k != "commutable"}, True)
        self.assertEqual(files.read_toml(self.path)["commutable"], ["Leeds"])


class MadeUpPerson(SettingsStep):
    """Settings that are still about the example's person are said to be, and nothing else changes."""

    def test_defaults_still_writes_settings_and_says_whose_they_are(self) -> None:
        self.path.unlink(missing_ok=True)
        said = io.StringIO()
        with mock.patch("rolecrawl.common.config_path", return_value=self.path), contextlib.redirect_stderr(said):
            raw, existed = init.settings_file(True)
        self.assertEqual((raw["applicant_name"], raw["country"], existed), ("Alex Example", "United Kingdom", False))
        self.assertEqual(settings.problems(files.read_toml(self.path)), [])
        self.assertIn("These settings are about a made-up person, Alex Example", " ".join(said.getvalue().split()))

    def test_a_later_setup_says_so_until_the_name_is_yours(self) -> None:
        old = files.read_toml(TEST_CONFIG)
        self.assertIn("made-up person", " ".join(self.run_setup(old, False).split()))
        self.assertNotIn("made-up person", " ".join(self.run_setup(old | {"applicant_name": "Sam Lee"}, False).split()))


class PathsInAnOlderFile(unittest.TestCase):
    """Settings from before init checked paths: setup names what cannot work, and writes no template there."""

    def test_no_html_template_is_written_under_another_kind_of_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()) as said:
            evidence, master = Path(tmp, "Evidence.md"), Path(tmp, "cv.docx")
            evidence.mkdir()
            found = init.copy_templates({"evidence_file": str(evidence), "master_cv_path": master})
            self.assertFalse(master.exists())
        self.assertEqual(found, ["the master CV", "Evidence.md"])
        self.assertIn("correct master_cv in config.toml", " ".join(said.getvalue().split()))


class FromYourCv(unittest.TestCase):
    """init --from: Evidence.md starts as your CV, word for word (decision 0050)."""

    CV = (
        "Lena Hartmann\nHauptstra\u00dfe 12, 10115 Berlin, lena@example.org\n" + "Led 4 people at Acme in Berlin.\n" * 6
    )

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cv = self.folder / "Lena CV.txt"
        self.cv.write_text(self.CV, encoding="utf-8")
        self.evidence = self.folder / "Evidence.md"
        self.settings = self.folder / "config.toml"
        self.settings.write_text("", encoding="utf-8")

    def run_init(self, *options: str) -> tuple[str, object]:
        """What init printed with these options, on a setup that has its settings, and how it ended."""
        said, code = io.StringIO(), None
        with (
            mock.patch("sys.argv", ["rolecrawl init", *options]),
            mock.patch("rolecrawl.ui.interactive", return_value=False),
            mock.patch.object(common, "config_path", return_value=self.settings),
            mock.patch.object(common, "config", return_value=CFG | {"evidence_file": str(self.evidence)}),
            mock.patch.object(init, "settings_file", side_effect=AssertionError("asked for settings")),
            contextlib.redirect_stderr(said),
        ):
            try:
                init.main()
            except SystemExit as e:
                code = e.code
        return " ".join(said.getvalue().split()), code

    def test_it_starts_the_evidence_file_from_the_cv_and_asks_nothing(self) -> None:
        for before in (None, "", (files.SHIPPED / "templates/Evidence.md").read_text(encoding="utf-8")):
            with self.subTest(before=before and before[:20]):
                self.evidence.unlink(missing_ok=True)
                if before is not None:
                    self.evidence.write_text(before, encoding="utf-8")
                said, code = self.run_init("--from", str(self.cv))
                self.assertIsNone(code)
                text = self.evidence.read_text(encoding="utf-8")
                self.assertIn("Lena Hartmann\nBerlin\nLed 4 people at Acme in Berlin.\n", text)
                self.assertNotIn("lena@example.org", text)
                self.assertIn("Left out what looks like your email and street. Read the file before you go on", said)
                self.assertFalse(init.untouched(self.evidence))
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["Evidence.md", "Lena CV.txt", "config.toml"])

    def test_one_you_have_filled_in_stays_and_the_cv_goes_beside_it(self) -> None:
        self.evidence.write_text("# Evidence\n\nMine.\n", encoding="utf-8")
        for _ in range(2):
            said, code = self.run_init("--from", str(self.cv))
            self.assertIsNone(code)
            self.assertIn("is filled in, so it stays as it is", said)
        self.assertEqual(self.evidence.read_text(encoding="utf-8"), "# Evidence\n\nMine.\n")
        beside = sorted(p.name for p in self.folder.glob("Evidence from*"))
        self.assertEqual(beside, ["Evidence from your CV 2.md", "Evidence from your CV.md"])

    def test_a_file_that_cannot_be_read_changes_nothing_and_says_what_to_give(self) -> None:
        self.evidence.write_text("Mine.", encoding="utf-8")
        said, code = self.run_init("--from", str(self.folder / "gone.docx"))
        self.assertIn("There is no file at", str(code))
        (self.folder / "CV.pdf").write_bytes(b"%PDF-1.4")
        with mock.patch("rolecrawl.files.program_path", return_value=None):
            said, code = self.run_init("--from", str(self.folder / "CV.pdf"))
        self.assertIn(f"Reading a PDF needs poppler: {init.hint('poppler')}. Or give the Word file.", str(code))
        self.assertEqual(said, "rolecrawl setup")
        self.assertEqual(self.evidence.read_text(encoding="utf-8"), "Mine.")

    def test_a_place_that_cannot_hold_the_file_is_named(self) -> None:
        self.evidence.mkdir()
        said, code = self.run_init("--from", str(self.cv))
        self.assertIn("Evidence.md is a folder, not Evidence.md itself. Correct evidence_file in", str(code))
        self.evidence = self.folder / "gone/Evidence.md"
        said, code = self.run_init("--from", str(self.cv))
        self.assertRegex(str(code), r"^There is no folder at .*gone\. Correct evidence_file in")
        self.assertEqual(said, "rolecrawl setup")

    def test_a_first_setup_reads_the_cv_before_it_asks_anything(self) -> None:
        self.settings.unlink()
        _, code = self.run_init("--defaults", "--from", str(self.folder / "gone.docx"))
        self.assertIn("There is no file at", str(code))


class EntriesToCorrect(SettingsStep):
    """What to correct that stops nothing is named, and the file is left as it is."""

    def test_a_watchlist_page_on_a_site_never_read_is_named(self) -> None:
        page = {"name": "Edge", "careers_url": "https://www.linkedin.com/company/edge"}
        said = " ".join(self.run_setup(files.read_toml(TEST_CONFIG) | {"watchlist": [page]}, True).split())
        self.assertIn("entry 1 (Edge) is skipped", said)
        self.assertNotIn("Every setting checks out", said)
        self.assertNotIn("exit", said)


class EntriesAgainstYourEmployment(SettingsStep):
    """An entry that leaves out employment you accept is named, and goes only when you say yes."""

    MINE: ClassVar[dict[str, Any]] = {
        "applicant_name": "Sam Lee",
        "candidate": "a data engineer in Cork",
        "job_titles": ["data engineer"],
        "search_terms": ["data engineer"],
        "strengths": ["pipelines in Python"],
        "vault": "~/Notes",
        "evidence_file": "~/Career/Evidence.md",
        "employment_types": ["permanent", "contract"],
        "title_exclude": ["lead", "contract*", "re:freelance|junior"],
        "never": ["contract or freelance work", "gambling"],
        "employment": "permanent full-time only",
    }

    def test_enter_takes_out_each_one_that_says_nothing_else(self) -> None:
        said = self.run_setup(self.MINE, False)
        for setting, entry in (("title_exclude", "contract*"), ("never", "contract or freelance work")):
            self.assertIn(f'{setting} has "{entry}"', said)
        self.assertIn('title_exclude has "re:freelance|junior"', said)
        now = files.read_toml(self.path)
        self.assertEqual(now["title_exclude"], ["lead", "re:freelance|junior"])
        self.assertEqual((now["never"], now["employment"]), (["gambling"], ""))
        self.assert_original_kept()

    def test_without_a_yes_they_stay_and_still_drop_adverts(self) -> None:
        with mock.patch.object(init, "yes", return_value=False):
            self.run_setup(self.MINE, False)
        self.assertEqual({k: files.read_toml(self.path)[k] for k in self.MINE}, self.MINE)
        said = self.run_setup(self.MINE, True)  # --defaults never answers yes for you
        self.assertIn('title_exclude has "contract*"', said)
        self.assertEqual({k: files.read_toml(self.path)[k] for k in self.MINE}, self.MINE)
        cfg = settings.load(self.MINE)
        job = listing(title="Data Engineer (Contract)", employment="Contract")
        self.assertEqual(gate.drop_reason(job, gate.Rules(cfg)), "title")

    def test_only_employment_types_is_asked_of_a_file_that_lacks_it_and_the_rest_stays(self) -> None:
        self.run_setup(self.MINE, True)
        full = files.read_toml(self.path)
        old = {k: v for k, v in full.items() if k != "employment_types"} | {"master_cv": __file__}
        said = self.run_setup(old, False)
        self.assertEqual([q for q, _ in self.asked], ["Which kinds of employment would you take?"])
        self.assertNotIn("Employment you accept", said)
        self.assertEqual(files.read_toml(self.path), old | {"employment_types": ["permanent"]})


class AnOldSettingsFile(SettingsStep):
    """A file from before version 1 ends with every required setting, or a stop that names what to add."""

    OLD: ClassVar[dict[str, Any]] = {
        "applicant_name": "Sam Lee",
        "candidate": "a data engineer in Cork",
        "title_include": "data engineer|analytics engineer",
        "title_exclude": "junior|\\blead\\b",
        "salary_floor_gbp": 50000,
        "strengths": ["pipelines in Python"],
        "roles_folder": "Jobs/Roles",
        "runs_folder": "Jobs/Runs",
        "career_dir": "~/Career",
        "vault": "~/Notes",
        "evidence_file": "~/Career/Evidence.md",
    }

    def test_the_searches_offered_are_your_own_titles_and_enter_takes_them(self) -> None:
        said = self.run_setup(self.OLD, False)
        self.assertNotIn("exit", said)
        self.assertIn(("What should job sites be asked for?", "data engineer, analytics engineer"), self.asked)
        now = files.read_toml(self.path)
        self.assertEqual(settings.problems(now), [])
        self.assertEqual(now["search_terms"], ["data engineer", "analytics engineer"])
        self.assertEqual(now["job_titles"], ["re:data engineer|analytics engineer"])
        self.assertEqual((now.get("boost_keywords", []), now.get("outside_field", [])), ([], []))
        self.assert_original_kept()

    def test_with_defaults_the_searches_are_your_own_titles(self) -> None:
        said = self.run_setup(self.OLD, True)
        self.assertNotIn("exit", said)
        self.assertEqual(self.asked, [])
        now = files.read_toml(self.path)
        self.assertEqual(settings.problems(now), [])
        self.assertEqual(now["search_terms"], ["data engineer", "analytics engineer"])
        self.assert_original_kept()

    def test_with_defaults_and_only_a_pattern_it_stops_and_names_the_setting(self) -> None:
        said = self.run_setup(self.OLD | {"title_include": "data[- ]?engineer"}, True)
        self.assertIn("search_terms: missing (what job feeds and search sites are asked for)", said)
        self.assertTrue(said.endswith("exit 1"), said)
        self.assertNotIn("search_terms", files.read_toml(self.path))
        self.assert_original_kept()

    def test_every_other_missing_setting_is_named_too(self) -> None:
        old = {k: v for k, v in self.OLD.items() if k not in {"candidate", "strengths"}}
        said = self.run_setup(old, True)
        for name in ("candidate", "strengths"):
            self.assertIn(f"{name}: missing", said)
        self.assertTrue(said.endswith("exit 1"), said)
        self.assert_original_kept()

    def test_a_pattern_offers_nothing_and_the_question_is_asked_until_it_is_answered(self) -> None:
        question = "What should job sites be asked for?"
        replies = iter(["", " , ", "data engineer"])
        old = {"job_titles": ["re:data[- ]?engineer"]}
        with mock.patch("rolecrawl.ui.ask", side_effect=lambda *_: next(replies)), mock.patch("builtins.print"):
            self.assertEqual(init.missing_searches(old, False), {"search_terms": ["data engineer"]})
        said = self.run_setup(self.OLD | {"title_include": "data[- ]?engineer"}, False, {question: "data engineer"})
        self.assertNotIn("exit", said)
        self.assertIn((question, ""), self.asked)
        self.assertEqual(files.read_toml(self.path)["search_terms"], ["data engineer"])


class Setup(unittest.TestCase):
    ANSWERS: ClassVar[dict[str, Any]] = {
        "name": "Sam Lee",
        "candidate": "a data analyst in Cork",
        "field": "data analysis",
        "country": "Ireland",
        "currency": "",
        "floor": 55000,
        "titles": ["data analyst", "analytics engineer"],
        "strengths": ["SQL", "dashboards in Looker"],
        "evidence_file": "~/Jobs/Evidence.md",
        "master_cv": "~/Jobs/CV.html",
        "documents_dir": "~/Jobs/Applications",
        "notes_dir": "~/Vault",
        "tracker_folder": "Job Scout",
        "days": ["Mon", "Thu"],
        "times": ["07:30", "13:00"],
        "backend": "api",
    }

    def test_build_config_fills_in_the_answers(self) -> None:
        from rolecrawl import init, settings

        example = files.read_toml(EXAMPLE)
        c = init.build_config(example, self.ANSWERS)
        self.assertEqual((c["first_name"], c["salary_floor"], c["country"]), ("Sam", 55000, "Ireland"))
        self.assertEqual(c["evidence_file"], "~/Jobs/Evidence.md")
        self.assertEqual(c["job_titles"], ["data analyst", "analytics engineer"])
        self.assertEqual((c["run_days"], c["run_times"]), (["Mon", "Thu"], ["07:30", "13:00"]))
        self.assertLessEqual(set(c), set(settings.SETTINGS))  # nothing that isn't a setting
        self.assertEqual(settings.problems(c), [])  # every placeholder filled
        self.assertEqual((c["ai_provider"], "claude_backend" in c), ("anthropic", False))  # by its name of today

    def test_your_own_words_go_into_the_config(self) -> None:
        from rolecrawl import init, settings

        example = files.read_toml(EXAMPLE)
        answers = iter(["I make data make sense.", "honesty, teaching", "running, chess", "Irish citizen"])
        with (
            mock.patch("builtins.input", lambda *_: next(answers)),
            mock.patch("rolecrawl.ui.interactive", return_value=True),
            mock.patch("builtins.print"),
        ):
            own = init.in_your_own_words(False)
        c = init.build_config(example, self.ANSWERS, own)
        self.assertEqual(c["personal_values"], ["honesty", "teaching"])
        self.assertEqual((c["elevator_pitch"], c["right_to_work"]), ("I make data make sense.", "Irish citizen"))
        self.assertEqual(settings.problems(c), [])
        with mock.patch("builtins.print"):
            self.assertEqual(init.in_your_own_words(True, {"right_to_work"}), {"right_to_work": ""})

    def test_example_config_is_generic_and_flags_what_to_fill_in(self) -> None:
        from rolecrawl import settings

        example = files.read_toml(EXAMPLE)
        unfilled = {p.split(":")[0] for p in settings.problems(example)}
        self.assertEqual(unfilled, {"applicant_name", "candidate", "field", "job_titles", "search_terms", "strengths"})
        text = EXAMPLE.read_text(encoding="utf-8")
        for personal in ("react", "frontend", "storyblok", "sergio", "next.js"):
            self.assertNotIn(personal, json.dumps(example).lower())
        for k in settings.SETTINGS:  # every setting is in the template, set or commented out at its default
            self.assertRegex(text, rf"(?m)^(# )?{k} = ")

    @posix_only("systemd units are written with POSIX paths")
    def test_units_point_at_this_copy_of_the_repo(self) -> None:
        from rolecrawl import schedule

        unit = "WorkingDirectory=%h/Projects/rolecrawl\nExecStart=/usr/bin/python3 %h/Projects/rolecrawl/run.py"
        out = schedule.render_unit(unit, Path.home() / "code" / "scout", "/opt/venv/bin/python")
        self.assertEqual(out, "WorkingDirectory=%h/code/scout\nExecStart=/opt/venv/bin/python %h/code/scout/run.py")

    @posix_only("systemd units and cron lines are written with POSIX paths")
    def test_units_and_cron_log_to_your_state_folder(self) -> None:
        from rolecrawl import schedule

        unit = "StandardOutput=append:%h/.local/state/rolecrawl/logs/pipeline.log"
        out = schedule.render_unit(unit, common.ROOT, "python3", Path.home() / "state" / "logs")
        self.assertEqual(out, "StandardOutput=append:%h/state/logs/pipeline.log")
        cron = schedule.cron_line({"run_days": "daily", "run_times": ["07:00"]}, "python3")
        self.assertIn(f">> {common.LOGS / 'pipeline.log'} 2>&1", cron[0])
        shipped = (schedule.UNITS / "rolecrawl.service").read_text(encoding="utf-8")
        self.assertIn(schedule.DEFAULT_LOGS, shipped)
        self.assertNotIn("runs/", shipped)

    def test_units_from_the_previous_layout_are_not_taken_for_edits(self) -> None:
        from rolecrawl import schedule

        name = "agentic-job-scout.service"
        old = schedule.render_as_before(schedule.PREVIOUS[name][0], common.ROOT, sys.executable, schedule.OLD_LOGS)
        self.assertIn(old, schedule.generated(name, schedule.OLD_LOGS))

    @posix_only("systemd units are written with POSIX paths")
    def test_units_from_before_the_rename_still_point_at_this_copy(self) -> None:
        from rolecrawl import schedule

        unit = "PYTHONPATH=%h/Projects/agentic-job-scout/src\nWorkingDirectory=%h/Projects/agentic-job-scout"
        out = schedule.render_as_before(
            unit, Path.home() / "code" / "rc", "python3", code=Path.home() / "code" / "rc" / "src"
        )
        self.assertEqual(out, "PYTHONPATH=%h/code/rc/src\nWorkingDirectory=%h/code/rc")

    def test_old_units_are_retired_and_an_edited_one_kept(self) -> None:
        import contextlib
        import io

        from rolecrawl import schedule

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(schedule, "USER_UNITS", Path(tmp)):
            units = Path(tmp)
            generated = schedule.render_as_before(schedule.OLD_FAILED, common.ROOT, sys.executable, schedule.OLD_LOGS)
            (units / "agentic-job-scout-failed.service").write_text(generated, encoding="utf-8")
            (units / "agentic-job-scout.service").write_text("[Service]\nExecStart=/my/own/thing\n", encoding="utf-8")
            (units / "agentic-job-scout.timer").write_text("[Timer]\n", encoding="utf-8")
            with mock.patch.object(schedule, "systemctl") as systemctl, contextlib.redirect_stderr(io.StringIO()):
                schedule.retire()
            left = sorted(p.name for p in units.iterdir())
            self.assertEqual(len(left), 1)  # only the backup of the edited service
            self.assertTrue(left[0].startswith("agentic-job-scout.service.") and left[0].endswith(".bak"))
            systemctl.assert_any_call("disable", "--now", "agentic-job-scout.timer")
            self.assertEqual(schedule.retired(), [])

    @posix_only("systemd units are written with POSIX paths")
    def test_an_old_unit_written_for_the_clone_before_its_rename_is_not_an_edit(self) -> None:
        from rolecrawl import schedule

        name = "agentic-job-scout.service"
        old_clone = schedule.render_as_before(
            schedule.OLD_SERVICE, schedule.OLD_CLONE, sys.executable, schedule.OLD_LOGS, schedule.OLD_CLONE / "src"
        )
        self.assertIn("Projects/agentic-job-scout/src", old_clone)
        self.assertIn(old_clone, schedule.generated(name, schedule.OLD_LOGS))

    def test_systemctl_keeps_its_own_messages_out_and_warns_on_failure(self) -> None:
        from types import SimpleNamespace

        from rolecrawl import schedule

        for code, quiet, shown in [(0, False, ""), (1, False, "not loaded"), (1, True, "")]:
            done = SimpleNamespace(returncode=code, stdout="Created symlink ...", stderr="Unit x not loaded.")
            out = io.StringIO()
            with (
                self.subTest(code=code, quiet=quiet),
                mock.patch("shutil.which", return_value="/usr/bin/systemctl"),
                mock.patch("rolecrawl.schedule.subprocess.run", return_value=done) as run,
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(out),
            ):
                self.assertEqual(schedule.systemctl("reset-failed", "x", quiet=quiet), code == 0)
            self.assertTrue(run.call_args.kwargs["capture_output"])
            self.assertNotIn("Created symlink", out.getvalue())
            if shown:
                self.assertIn(shown, out.getvalue())
            else:
                self.assertNotIn("not loaded", out.getvalue())

    def test_schedule_from_days_and_times(self) -> None:
        from rolecrawl import schedule

        self.assertEqual(schedule.on_calendar({"run_days": "daily", "run_times": ["07:00"]}), ["*-*-* 07:00:00"])
        weekdays = {"run_days": "weekdays", "run_times": ["07:00", "13:30"]}
        self.assertEqual(
            schedule.on_calendar(weekdays), ["Mon,Tue,Wed,Thu,Fri *-*-* 07:00:00", "Mon,Tue,Wed,Thu,Fri *-*-* 13:30:00"]
        )
        cron = schedule.cron_line({"run_days": ["Mon", "Sun"], "run_times": ["06:05"]}, "python3")
        self.assertTrue(cron[0].startswith("5 6 * * 1,0 cd "))

    def test_next_run_is_said_in_words_not_as_systemctls_table(self) -> None:
        from types import SimpleNamespace

        from rolecrawl import schedule

        for raw, said in [
            ("Sun 2026-12-20 07:03:34 GMT", "Sunday 20 December at 07:03"),
            ("Mon 2026-06-01 13:30:00 BST", "Monday 1 June at 13:30"),
            ("n/a", "n/a"),  # systemd's own words when it can't say
            ("", ""),
        ]:
            with (
                self.subTest(raw),
                mock.patch("shutil.which", return_value="/usr/bin/systemctl"),
                mock.patch(
                    "rolecrawl.schedule.subprocess.run",
                    return_value=SimpleNamespace(returncode=0, stdout=raw, stderr=""),
                ) as run,
            ):
                self.assertEqual(schedule.next_run(), said)
            self.assertEqual(run.call_args.args[0][:4], ["/usr/bin/systemctl", "--user", "show", schedule.TIMER])

    def test_scheduled_runs_use_this_python_and_quote_paths(self) -> None:
        import sys

        from rolecrawl import schedule

        self.assertEqual(schedule.python_for({"claude_backend": "claude-code"}), sys.executable)
        cron = schedule.cron_line({"run_days": "daily", "run_times": ["07:00"]}, "/Apps/My Python/python3")
        self.assertIn("'/Apps/My Python/python3' -m rolecrawl run", cron[0])

    @posix_only("systemd units are written with POSIX paths")
    def test_shipped_unit_runs_the_package_from_this_copy(self) -> None:
        from rolecrawl import schedule

        shipped = (schedule.UNITS / "rolecrawl.service").read_text(encoding="utf-8")
        installed = Path("/opt/venv/lib/python3.12/site-packages")
        unit = schedule.render_unit(shipped, common.ROOT, "/opt/venv/bin/python", code=installed)
        self.assertIn('ExecStart="/opt/venv/bin/python" -m rolecrawl run', unit)
        self.assertIn(f'Environment="PYTHONPATH={installed}"', unit)
        self.assertNotIn("scout run", unit.replace("rolecrawl run", ""))

    def test_one_command_can_start_another_from_any_folder(self) -> None:
        import subprocess

        cmd, env = files.command("--help")
        out = subprocess.run(
            cmd,
            env=env,
            cwd=tempfile.gettempdir(),
            capture_output=True,
            text=True,
            check=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        self.assertIn(f"usage: {files.program()}", out.stdout)

    def test_rerunning_setup_keeps_a_master_cv_that_is_missing_for_now(self) -> None:
        from rolecrawl import init

        good = files.read_toml(TEST_CONFIG)
        with mock.patch("builtins.print"):
            raw, changes, _ = init.existing_config(good | {"master_cv": "/not/mounted/CV.html"}, True)
        self.assertEqual(raw["master_cv"], "/not/mounted/CV.html")
        self.assertNotIn("master_cv", changes)

    def test_a_new_setup_asks_for_the_calls_a_day_and_enter_keeps_400(self) -> None:
        from rolecrawl import init

        asked: list[str] = []

        def answer(question: str, default: str, *_: Any, **__: Any) -> str:
            asked.append(question)
            return "250" if question == "How many calls to Claude a day, at most?" else default

        with mock.patch("builtins.print"):
            self.assertEqual(init.new_config(True)["max_calls_per_day"], 400)  # Enter, or --defaults
            with mock.patch.object(init, "ask", side_effect=answer):
                cfg = init.new_config(True)
        self.assertEqual(cfg["max_calls_per_day"], 250)
        self.assertEqual(asked.count("How many calls to Claude a day, at most?"), 1)
        self.assertEqual(settings.problems(cfg), [])

    def test_rerunning_setup_asks_the_calls_a_day_only_when_the_file_lacks_it(self) -> None:
        from rolecrawl import init

        question = "How many calls to Claude a day, at most?"
        asked: list[str] = []

        def answer(q: str, default: str, d: bool, *_: Any, **__: Any) -> str:
            asked.append(q)
            return "120" if q == question and not d else default

        good = files.read_toml(TEST_CONFIG)
        good.pop("max_calls_per_day", None)
        with mock.patch("builtins.print"), mock.patch.object(init, "ask", side_effect=answer):
            self.assertEqual(init.existing_config(good, False)[1]["max_calls_per_day"], 120)
            self.assertEqual(init.existing_config(good, True)[1]["max_calls_per_day"], 400)  # --defaults
            asked.clear()
            raw, changes, _ = init.existing_config(good | {"max_calls_per_day": 900}, False)
        self.assertNotIn("max_calls_per_day", changes)
        self.assertEqual(raw["max_calls_per_day"], 900)
        self.assertNotIn(question, asked)

    def test_runs_stop_while_old_one_file_notes_remain(self) -> None:
        from rolecrawl import run

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Acme, Frontend Engineer.md").write_text(
                '---\ncompany: "Acme"\nrole: "Frontend Engineer"\n---\n', encoding="utf-8"
            )
            with (
                mock.patch.object(run, "config", return_value=CFG | {"roles_dir": Path(tmp)}),
                mock.patch("sys.argv", ["scout run"]),
                mock.patch.object(run, "collect_listings") as collect_listings,
                self.assertRaises(SystemExit) as stop,
            ):
                run.main()
        self.assertIn(f"{files.program()} migrate", str(stop.exception))
        collect_listings.assert_not_called()

    def test_only_role_notes_count_as_old_notes(self) -> None:
        from rolecrawl import roles

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Roles.md").write_text("A folder note, not a role.\n", encoding="utf-8")
            (Path(tmp) / "README.md").write_text("---\ntags:\n  - readme\n---\n", encoding="utf-8")
            (Path(tmp) / "Acme, Engineer.md").write_text(
                '---\ncompany: "Acme"\nrole: "Engineer"\n---\n', encoding="utf-8"
            )
            found = [p.name for p in roles.flat_notes(CFG | {"roles_dir": Path(tmp)})]
        self.assertEqual(found, ["Acme, Engineer.md"])

    def test_a_failed_migration_still_relinks_the_notes_it_moved(self) -> None:
        from rolecrawl import migrate

        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            roles_dir = vault / "J" / "Roles"
            roles_dir.mkdir(parents=True)
            for co in ("Acme", "Bolt"):
                (roles_dir / f"{co}, Engineer.md").write_text(
                    f'---\ncompany: "{co}"\nrole: "Engineer"\nremote: "UK"\n---\n', encoding="utf-8"
                )
            (vault / "Daily.md").write_text("[[Acme, Engineer]]", encoding="utf-8")
            cfg = CFG | {"vault": str(vault), "roles_dir": roles_dir, "roles_folder": "J/Roles", "apps_dir": None}

            real, calls = migrate.research_note, []

            def research_note(*parts: Any) -> str:
                calls.append(parts)
                if len(calls) == 2:  # the second note fails partway
                    raise OSError("disk full")
                return real(*parts)

            with (
                mock.patch.object(migrate, "config", return_value=cfg),
                mock.patch.object(migrate, "BACKUPS", vault / "backups"),
                mock.patch.object(migrate, "research_note", side_effect=research_note),
                mock.patch.object(migrate, "saved_listing", return_value=None),  # not the real runs/ folder
                mock.patch.object(migrate, "load_state", return_value={"tracked:Acme, Engineer": {"fp": "x"}}),
                mock.patch.object(changes, "save") as saved,
                mock.patch("sys.argv", ["scout migrate", "--apply"]),
                mock.patch("builtins.print"),
                self.assertRaises(OSError),
            ):
                migrate.main()
            self.assertEqual(
                (vault / "Daily.md").read_text(encoding="utf-8"), "[[J/Roles/Acme, Engineer - UK/Index|Acme, Engineer]]"
            )
            self.assertIn("tracked:Acme, Engineer - UK", saved.call_args.args[0])

    def test_config_backups_on_the_same_day_are_all_kept(self) -> None:
        from rolecrawl import init

        with tempfile.TemporaryDirectory() as tmp, mock.patch("builtins.print"):
            path = Path(tmp) / "config.toml"
            path.write_text("v = 1\n", encoding="utf-8")
            init.backup(path)
            path.write_text("v = 2\n", encoding="utf-8")
            with mock.patch.object(init, "datetime") as clock:
                clock.now.return_value = __import__("datetime").datetime(2099, 1, 1, 9, 0, 1)
                init.backup(path)
            backups = sorted(p.read_text(encoding="utf-8") for p in Path(tmp).glob("config.toml.*.bak"))
        self.assertEqual(backups, ["v = 1\n", "v = 2\n"])

    def test_removed_characters_leave_no_double_spaces(self) -> None:
        from rolecrawl import roles

        name = roles.folder_name("Wansom AI", "Senior Full-Stack Engineer (Next.js / TypeScript)", "Worldwide")
        self.assertEqual(name, "Wansom AI, Senior Full-Stack Engineer (Next.js TypeScript) - Worldwide")

    def test_long_folder_names_never_end_in_a_space_or_dot(self) -> None:
        from rolecrawl import roles

        name = roles.folder_name("Acme", "Engineer" + " x" * 60 + " .tail", "UK")
        self.assertEqual(name, name.rstrip(". "))
        self.assertLessEqual(len(name), 120)

    def test_migration_finds_name_clashes_before_moving_anything(self) -> None:
        from rolecrawl import migrate as module

        with tempfile.TemporaryDirectory() as tmp:
            for stem, role in (("Acme, Engineer", "Engineer"), ("Acme, Engineer UK", "Engineer")):
                (Path(tmp) / f"{stem}.md").write_text(
                    f'---\ncompany: "Acme"\nrole: "{role}"\nremote: "UK"\n---\n', encoding="utf-8"
                )
            moves = module.plan(CFG | {"roles_dir": Path(tmp), "apps_dir": None})
        self.assertEqual([m["name"] for m in moves], ["Acme, Engineer - UK", "Acme, Engineer - UK"])
        self.assertEqual([bool(m["skip"]) for m in moves], [False, True])
        with tempfile.TemporaryDirectory() as tmp:
            note = Path(tmp) / "Daily.md"
            note.write_text("[[Acme, Engineer]] [[Acme, Engineer#Gaps|gaps]] ![[Acme, Engineer#Pay]]", encoding="utf-8")
            module.relink(Path(tmp), CFG | {"roles_folder": "J/Roles"}, {"Acme, Engineer": "Acme - UK"}, apply=True)
            self.assertEqual(
                note.read_text(encoding="utf-8"),
                "[[J/Roles/Acme - UK/Index|Acme, Engineer]] [[J/Roles/Acme - UK/Index#Gaps|gaps]] "
                "![[J/Roles/Acme - UK/Index#Pay|Acme, Engineer]]",
            )

    def test_discovery_due_every_n_days(self) -> None:
        from rolecrawl import run

        with (
            mock.patch.object(run, "load_state", return_value={"date": "2026-12-15"}),
            mock.patch.object(run, "date") as d,
        ):
            d.today.return_value = __import__("datetime").date(2026, 12, 18)
            d.fromisoformat = __import__("datetime").date.fromisoformat
            self.assertTrue(run.discovery_due({"discover_every_days": 3}))
            self.assertFalse(run.discovery_due({"discover_every_days": 4}))
            self.assertFalse(run.discovery_due({"discover_every_days": 0}))


class PlugAndPlay(unittest.TestCase):
    """What a new user gets without being told to go and find it."""

    def test_the_schedule_also_starts_the_board_watcher_and_off_stops_both(self) -> None:
        from rolecrawl import schedule

        with tempfile.TemporaryDirectory() as tmp:
            calls: list[tuple[str, ...]] = []

            def record(_: str, *args: str, **__: object) -> subprocess.CompletedProcess[str]:
                calls.append(args[1:])  # without --user
                return subprocess.CompletedProcess(args, 0, "", "")

            with (
                mock.patch.object(schedule, "USER_UNITS", Path(tmp)),
                mock.patch.object(schedule, "LOGS", Path(tmp) / "logs"),
                mock.patch.object(schedule, "tool", side_effect=record),
                mock.patch.object(schedule, "retire"),
                mock.patch("builtins.print"),
            ):
                schedule.install(CFG, "/usr/bin/python3")
                unit = (Path(tmp) / "rolecrawl-watch.service").read_text(encoding="utf-8")
                schedule.off()
        self.assertIn("-m rolecrawl watch", unit)
        self.assertIn("Restart=on-failure", unit)
        self.assertIn(("enable", "rolecrawl-watch.service"), calls)
        self.assertIn(("restart", "rolecrawl-watch.service"), calls)
        self.assertIn(("disable", "--now", "rolecrawl-watch.service"), calls)

    def test_the_master_cv_template_splits_where_drafting_expects_and_is_refused_until_filled_in(self) -> None:
        from rolecrawl import draft, files

        template = files.find("templates/master-cv.html")
        text = template.read_text(encoding="utf-8")
        self.assertLess(text.index('class="contact"'), text.index("<h2"))  # the header ends at the first section
        self.assertNotRegex(text, r"(?i)<style|\bstyle=")  # so that the look comes from the settings
        with self.assertRaises(draft.DraftError) as stop:
            draft.master_parts(CFG | {"master_cv_path": template})
        self.assertIn("still the template", str(stop.exception))

    def test_a_german_cv_made_from_the_template_as_it_says_has_its_numbers_read_as_german(self) -> None:
        from rolecrawl import files, verify_claims

        text = files.find("templates/master-cv.html").read_text(encoding="utf-8")
        steps = text[text.index("How to fill it in") : text.index("-->")]
        self.assertIn('change lang in the second line, such as to lang="de"', steps)
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "Sam Lee - Acme.html"
            german = text.replace('lang="en"', 'lang="de"', 1).replace("<h2>", "<p>1.000 Artikel</p><h2>", 1)
            page.write_text(german, encoding="utf-8")
            fails, _ = verify_claims.check_file(page, "1,000 items", "", [])
        self.assertEqual([f for f in fails if "1.000" in f], [])

    def test_the_same_role_in_another_country_or_region_is_one_role(self) -> None:
        from rolecrawl.common import key

        base = key({"co": "Acme", "title": "Frontend Engineer"})
        for title in ("Frontend Engineer - Germany", "Frontend Engineer (Remote, APAC)", "Frontend Engineer, Canada"):
            with self.subTest(title):
                self.assertEqual(key({"co": "Acme", "title": title}), base)
        self.assertNotEqual(key({"co": "Acme", "title": "Backend Engineer"}), base)

    def test_the_shipped_compose_file_matches_the_image(self) -> None:
        from rolecrawl import files

        root = files.ROOT
        compose = (root / "deploy" / "compose.yaml").read_text(encoding="utf-8")
        dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
        for mount in ("/config", "/profile", "/data", "/vault", "/documents"):
            self.assertIn(f":{mount}", compose)
        for arg in ("CLAUDE_CODE", "UID", "GID"):
            self.assertIn(f"ARG {arg}", dockerfile)
            self.assertIn(f"{arg}:", compose)
        env = (root / "deploy" / ".env.example").read_text(encoding="utf-8")
        for name in ("VAULT_DIR", "TZ", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "PUID", "PGID"):
            self.assertIn(name, env)


class YourOwnCopies(unittest.TestCase):
    """Setup lists your own copies of shipped files, and names one the code no longer reads."""

    def test_your_old_research_deep_prompt_is_named_with_what_replaced_it_and_left_in_place(self) -> None:
        from rolecrawl import init, research

        with (
            tempfile.TemporaryDirectory() as home,
            mock.patch.dict(os.environ, {"ROLECRAWL_HOME": home, "NO_COLOR": "1"}),
        ):
            old = Path(home) / research.OLD_DEEP_PROMPT
            old.parent.mkdir()
            files.write_text(old, "My old deep prompt.\n")
            out = io.StringIO()
            with contextlib.redirect_stderr(out):
                problems = init.check_own_files()
            self.assertEqual(old.read_text(encoding="utf-8"), "My old deep prompt.\n")
        self.assertEqual(problems, [])
        self.assertIn("Your own copies", out.getvalue())
        self.assertIn("prompts/research-deep.md is no longer read", out.getvalue())
        self.assertIn("prompts/research-web.md", out.getvalue())
        self.assertIn("prompts/research-writing.md", out.getvalue())

    def test_no_own_copies_print_nothing(self) -> None:
        from rolecrawl import init

        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"ROLECRAWL_HOME": home}):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(init.check_own_files(), [])
        self.assertEqual(out.getvalue(), "")


class SetupHarness:
    """init.main with every step it takes stood in for, recording each step, question and printed line in order.

    Folders and templates are made for real, in a temporary home, so what setup creates is pinned too.
    """

    def __init__(self, home: Path) -> None:
        self.trace, self.home = Trace(), home
        notes = home / "Notes"
        self.cfg = CFG | {
            "evidence_file": str(notes / "Evidence.md"),
            "roles_dir": notes / "Roles",
            "runs_dir": notes / "Runs",
            "apps_dir": home / "Documents" / "Applications",
            "master_cv_path": home / "Career" / "Master CV.html",
            "claude_backend": "claude-code",
        }
        self.existed, self.interactive, self.systemctl, self.platform = False, True, True, "linux"
        self.refused = ""  # what the system says stopped the schedule going on or off
        self.retired, self.was_on, self.is_on = list[str](), False, False
        self.temporary: Path | None = None  # the folder that makes this copy a temporary one
        self.flat, self.problems, self.answers = list[Path](), list[str](), dict[str, bool]()
        self.migrated, self.tracker = 0, mock.Mock(returncode=0, stderr="")
        self.stop: SystemExit | None = None

    def run(self, *options: str) -> dict[str, mock.Mock]:
        from rolecrawl import init, roles, schedule, ui

        t = self.trace

        def yes(question: str, d: bool, default: bool = False) -> bool:
            t.events.append(f"ask {question}")
            return default if d else self.answers.get(question, default)

        def run_command(command: list[str], **_: Any) -> mock.Mock:
            t.events.append(f"call subprocess.run {' '.join(command)}")
            return mock.Mock(returncode=self.migrated) if "migrate" in command else self.tracker

        fakes = {
            "move_renamed_folders": (init, t.fake("move_renamed_folders")),
            "settings_file": (init, t.fake("settings_file", ({"raw": True}, self.existed))),
            "move_saved_files": (init, t.fake("move_saved_files")),
            "convert_role_notes": (init, t.fake("convert_role_notes")),
            "rename_statuses": (init, t.fake("rename_statuses")),
            "check_tools": (init, t.fake("check_tools", list(self.problems))),
            "check_own_files": (init, t.fake("check_own_files", [])),
            "yes": (init, mock.Mock(side_effect=yes)),
            "load": (settings, t.fake("settings.load", self.cfg)),
            "interactive": (ui, t.fake("interactive", self.interactive)),
            "flat_notes": (roles, t.fake("flat_notes", self.flat)),
            "command": (files, mock.Mock(side_effect=lambda *a: (["rolecrawl", *a], {}))),
            "make_dir": (files, t.fake("make_dir")),
            "temporary_copy": (schedule, mock.Mock(return_value=self.temporary)),
            "retired": (schedule, t.fake("schedule.retired", self.retired)),
            "was_on": (schedule, t.fake("schedule.was_on", self.was_on)),
            "is_on": (schedule, t.fake("schedule.is_on", self.is_on)),
            "install": (schedule, t.fake("schedule.install", self.refused)),
            "retire": (schedule, t.fake("schedule.retire")),
            "off": (schedule, t.fake("schedule.off", self.refused)),
            "launchd_install": (schedule, t.fake("schedule.launchd_install", self.refused)),
            "launchd_off": (schedule, t.fake("schedule.launchd_off", self.refused)),
            "task_install": (schedule, t.fake("schedule.task_install")),
            "task_off": (schedule, t.fake("schedule.task_off")),
            "python_for": (schedule, t.fake("schedule.python_for", "/usr/bin/python3")),
            "describe": (schedule, t.fake("schedule.describe", "runs every day at 07:00")),
            "cron_line": (schedule, t.fake("schedule.cron_line", ["0 7 * * * run", "* * * * * watch"])),
            "config_path": (common, mock.Mock(return_value=self.home / ".config/rolecrawl/config.toml")),
        }
        state = self.home / ".local/state/rolecrawl"
        folders = {
            "DATA": self.home / ".local/share/rolecrawl",
            "REVIEWS": self.home / ".local/share/rolecrawl/reviews",
            "STATE": state,
            "LOGS": state / "logs",
            "LISTINGS": self.home / ".cache/rolecrawl/listings",
            "CACHE": self.home / ".cache/rolecrawl",
        }
        with contextlib.ExitStack() as stack:
            for name, (module, fake) in fakes.items():
                stack.enter_context(mock.patch.object(module, name, fake))
            for name, folder in folders.items():
                stack.enter_context(mock.patch.object(common, name, folder))
            stack.enter_context(mock.patch("subprocess.run", side_effect=run_command))
            stack.enter_context(mock.patch.object(init, "_said", set()))  # each run of init is a process of its own
            stack.enter_context(mock.patch("shutil.which", return_value="/bin/x" if self.systemctl else None))
            # Linux's steps, on every runner: on a real Mac, install_for_system would reach launchctl.
            stack.enter_context(mock.patch.object(sys, "platform", self.platform))
            stack.enter_context(mock.patch("pathlib.Path.home", return_value=self.home))
            stack.enter_context(mock.patch.dict(os.environ, {"ROLECRAWL_PROGRAM": "rolecrawl"}))
            stack.enter_context(mock.patch("sys.argv", ["rolecrawl init", *options]))
            stack.enter_context(t.watching("rolecrawl.init"))
            try:
                init.main()
            except SystemExit as e:
                self.stop = e
        if os.sep != "/":  # ui.short shows a path with Windows' own \ there; the lines expected are written with /
            t.events[:] = [event.replace(os.sep, "/") for event in t.events]
            if self.stop is not None and isinstance(self.stop.code, str):
                self.stop = SystemExit(self.stop.code.replace(os.sep, "/"))
        return {name: fake for name, (_, fake) in fakes.items()}

    def made(self) -> list[str]:
        """Every file and folder in the home, as paths from it with / between folders."""
        return sorted(p.relative_to(self.home).as_posix() for p in self.home.rglob("*"))


class SetupSteps(unittest.TestCase):
    """What ./rolecrawl init does, step by step, for each kind of setup: pinned before init.main was split."""

    maxDiff = None

    @staticmethod
    def why(make: Any) -> str:
        """The words this system gives for the OSError that `make` raises."""
        try:
            make()
        except OSError as e:
            return str(e.strerror)
        raise AssertionError("expected an OSError")

    def setup(self, *options: str, **state: Any) -> SetupHarness:
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        s = SetupHarness(Path(tmp))
        for k, v in state.items():
            setattr(s, k, v)
        s.fakes = s.run(*options)  # type: ignore[attr-defined]
        return s

    MAKE = "Make the tracker's folders there again, with no roles?"

    def test_a_used_vault_that_is_away_is_made_again_only_by_a_person_who_says_yes(self) -> None:
        for options, answer, made in (
            (("--defaults",), True, False),
            (("--force",), True, False),
            (("--defaults", "--force"), True, False),
            ((), False, False),
            ((), True, True),
        ):
            with self.subTest(options=options, answer=answer):
                own_state_folder(self)
                used = mock.patch.object(cards, "any_known", return_value=True)  # a role was on its board
                with used:
                    s = self.setup(*options, existed=True, answers={self.MAKE: answer})
                self.assertEqual((s.home / "Notes" / "Roles").exists(), made)
                if not made:
                    assert s.stop is not None, "the setup went on"
                    self.assertIn("The tracker's folders were not made again", str(s.stop.code))

    def test_a_vault_that_goes_while_the_questions_are_answered_is_not_made_again(self) -> None:
        used = mock.patch.object(cards, "any_known", return_value=True)
        there = mock.patch.object(
            roles, "board_can_be_written", side_effect=[True, roles.VaultAwayError("Away", "", "")]
        )
        with used, there:
            s = self.setup(existed=True)
        assert s.stop is not None, "the setup went on"
        self.assertFalse((s.home / "Notes").exists())

    def test_setup_given_your_cv_starts_evidence_from_it_in_place_of_the_template(self) -> None:
        source = Path(self.enterContext(tempfile.TemporaryDirectory()), "CV.txt")
        source.write_text("Led 4 people at Acme in Berlin.\n" * 6, encoding="utf-8")
        with mock.patch.object(common, "write_note", files.write_text):  # its state folder is not made here
            s = self.setup("--defaults", "--from", str(source))
        self.assertIsNone(s.stop)
        self.assertIn("Led 4 people at Acme", (s.home / "Notes/Evidence.md").read_text(encoding="utf-8"))
        self.assertIn(CREATED[1], s.trace.events)
        self.assertNotIn(CREATED[0], s.trace.events)
        self.assertIn("print   1. Read ~/Notes/Evidence.md once: every advert is rated against it.", s.trace.events)

    def test_setup_with_every_default_takes_each_step_in_the_same_order(self) -> None:
        s = self.setup("--defaults")
        self.assertIsNone(s.stop)
        self.assertEqual(
            s.trace.events,
            [
                "print rolecrawl setup",
                *SETTINGS_STEPS,
                "call schedule.retired",
                "call flat_notes",
                "call convert_role_notes",
                "call rename_statuses",
                *TOOLS,
                *FOLDERS,
                *CREATED,
                "call subprocess.run rolecrawl tracker",
                "print   ok Tracker views",
                *ELSEWHERE,
                "print ",
                "call schedule.describe",
                "call schedule.is_on",
                "ask Run it on a schedule, and watch the board for cards you move?",
                *NEXT,
            ],
        )
        self.assertEqual(s.made(), MADE)
        self.assertEqual(
            (s.home / "Notes/Evidence.md").read_text(encoding="utf-8"),
            files.find("templates/Evidence.md").read_text(encoding="utf-8"),
        )
        fakes = s.fakes  # type: ignore[attr-defined]
        fakes["load"].assert_called_once_with({"raw": True})
        fakes["check_tools"].assert_called_once_with(s.cfg)
        fakes["move_renamed_folders"].assert_called_once_with(True)
        fakes["settings_file"].assert_called_once_with(True)
        fakes["move_saved_files"].assert_called_once_with(True)
        fakes["convert_role_notes"].assert_called_once_with(s.cfg, True, False)  # --defaults, without --force
        fakes["rename_statuses"].assert_called_once_with(s.cfg, True, False)
        self.assertEqual(
            [c.args[0] for c in fakes["make_dir"].call_args_list],
            [
                s.home / ".local/share/rolecrawl",
                s.home / ".local/share/rolecrawl/reviews",
                s.home / ".local/state/rolecrawl",
                s.home / ".local/state/rolecrawl/logs",
                s.home / ".cache/rolecrawl/listings",
            ],
        )

    def test_an_old_schedule_that_was_on_carries_on_and_is_not_asked_about_again(self) -> None:
        s = self.setup(
            existed=True,
            retired=["old.timer"],
            was_on=True,
            flat=[Path("a.md")],
            answers={"Move the role notes now?": True},
            migrated=1,
        )
        self.assertEqual(
            s.trace.events,
            [
                *ASKING,
                *SETTINGS_STEPS,
                "call schedule.retired",
                "print ",
                "print Schedule",
                "call schedule.was_on",
                "call schedule.python_for",
                "call schedule.install",
                "call flat_notes",
                "print ",
                "print Role notes",
                "print 1 role notes use the older one-file layout, which runs no longer read. They need moving",
                "print into one folder per role (backed up first). Until then, runs stop.",
                "ask Move the role notes now?",
                "call subprocess.run rolecrawl migrate --apply",
                "print   x The move stopped  see the messages above; preview it with rolecrawl migrate",
                "call convert_role_notes",
                "call rename_statuses",
                *TOOLS,
                *FOLDERS,
                *CREATED,
                *WHEN,
                "print   ok Runs on a schedule  rolecrawl schedule --off stops it",
                *NEXT,
            ],
        )
        s.fakes["install"].assert_called_once_with(s.cfg, "/usr/bin/python3")  # type: ignore[attr-defined]

    def test_an_old_schedule_that_was_off_is_retired_and_a_running_one_kept_when_asked(self) -> None:
        s = self.setup(existed=True, retired=["old.timer"], is_on=True)
        self.assertEqual(
            s.trace.events[8:15],
            [
                "print ",
                "print Schedule",
                "call schedule.was_on",
                "call schedule.retire",
                "call flat_notes",
                "call convert_role_notes",
                "call rename_statuses",
            ],
        )
        self.assertEqual(
            s.trace.events[-len(NEXT) - 7 : -len(NEXT)],
            [
                *WHEN,
                "call schedule.is_on",
                "ask Keep running it on a schedule?",
                "call schedule.python_for",
                "call schedule.install",
            ],
        )

    def test_a_running_schedule_is_turned_off_when_you_say_no(self) -> None:
        s = self.setup(existed=True, is_on=True, answers={"Keep running it on a schedule?": False})
        self.assertEqual(
            s.trace.events[-len(NEXT) - 6 : -len(NEXT)],
            [*WHEN, "call schedule.is_on", "ask Keep running it on a schedule?", "call schedule.off"],
        )

    def test_with_systemd_a_new_schedule_is_installed_when_asked(self) -> None:
        s = self.setup(existed=True, answers={"Run it on a schedule, and watch the board for cards you move?": True})
        self.assertEqual(
            s.trace.events[-len(NEXT) - 7 : -len(NEXT)],
            [
                *WHEN,
                "call schedule.is_on",
                "ask Run it on a schedule, and watch the board for cards you move?",
                "call schedule.python_for",
                "call schedule.install",
            ],
        )

    def test_a_temporary_copy_asks_nothing_about_a_schedule_and_first_says_how_to_keep_rolecrawl(self) -> None:
        cache = Path("/home/me/.cache/uv")
        for on, headline in ((False, "No schedule was set"), (True, "The schedule was left as it is")):
            with self.subTest(on=on):
                s = self.setup(existed=True, temporary=cache, retired=["old.timer"], was_on=True, is_on=on)
                said = [e for e in s.trace.events if "chedule" in e and not e.startswith("call")]
                self.assertTrue(any(headline in e and "This copy of rolecrawl is temporary" in e for e in said), said)
                self.assertFalse([e for e in said if e.startswith("ask")])
                for step in ("install", "retire", "off"):  # an old schedule waits for the copy that stays
                    s.fakes[step].assert_not_called()  # type: ignore[attr-defined]
                steps = s.trace.events[-len(NEXT) - 1 :]
                self.assertTrue(any("Keep rolecrawl, as this copy is temporary" in e for e in steps), steps)

    def test_on_macos_a_new_schedule_is_the_launch_agent_when_asked(self) -> None:
        s = self.setup(
            existed=True,
            systemctl=False,
            platform="darwin",
            answers={"Run it on a schedule, and watch the board for cards you move?": True},
        )
        self.assertNotIn("call schedule.retired", s.trace.events)  # the old systemd timers are Linux's alone
        self.assertEqual(
            s.trace.events[-len(NEXT) - 6 : -len(NEXT)],
            [
                *WHEN,
                "call schedule.is_on",
                "ask Run it on a schedule, and watch the board for cards you move?",
                "call schedule.launchd_install",
            ],
        )

    def test_on_macos_a_running_launch_agent_is_kept_or_turned_off_as_you_answer(self) -> None:
        for keep, step in ((True, "call schedule.launchd_install"), (False, "call schedule.launchd_off")):
            with self.subTest(keep=keep):
                s = self.setup(
                    existed=True,
                    systemctl=False,
                    platform="darwin",
                    is_on=True,
                    answers={"Keep running it on a schedule?": keep},
                )
                self.assertEqual(
                    s.trace.events[-len(NEXT) - 6 : -len(NEXT)],
                    [*WHEN, "call schedule.is_on", "ask Keep running it on a schedule?", step],
                )

    def test_on_macos_a_refused_launch_agent_is_said_and_setup_still_ends_with_its_summary(self) -> None:
        s = self.setup(
            existed=True,
            systemctl=False,
            platform="darwin",
            refused="launchd did not load it.",
            answers={"Run it on a schedule, and watch the board for cards you move?": True},
        )
        self.assertIsNone(s.stop)
        self.assertIn("print   x The schedule is not fully on  launchd did not load it.", s.trace.events)
        self.assertEqual(s.trace.events[-len(NEXT) :], NEXT)

    def test_a_schedule_systemd_refused_is_said_and_never_called_on_or_off(self) -> None:
        keep = "Keep running it on a schedule?"
        for retired, answer, said in (
            (["old.timer"], True, "The schedule is not fully on"),  # put back under the new name
            ([], True, "The schedule is not fully on"),
            ([], False, "The schedule is not off"),
        ):
            with self.subTest(retired=retired, answer=answer):
                s = self.setup(
                    existed=True,
                    retired=retired,
                    was_on=bool(retired),
                    is_on=True,
                    refused="systemd said no.",
                    answers={keep: answer},
                )
                self.assertIsNone(s.stop)
                self.assertIn(f"print   x {said}  systemd said no.", s.trace.events)
                self.assertFalse([e for e in s.trace.events if "Runs on a schedule" in e])
                self.assertEqual(s.trace.events[-len(NEXT) :], NEXT)

    def test_neither_defaults_nor_force_takes_the_titles_out_of_your_notes(self) -> None:
        from rolecrawl import init

        for options, unasked in ((("--force",), True), (("--defaults",), True), ((), False)):
            with (
                self.subTest(options=options),
                mock.patch.object(init, "offer_remove_headings", return_value=init.Wanted(lambda *_: "")) as offer,
            ):
                self.setup(*options)
                self.assertIs(bool(offer.call_args.args[1]), unasked)

    def test_only_force_gives_your_notes_the_clearer_properties_without_asking(self) -> None:
        from rolecrawl import init

        for options, asked in (
            (("--force",), (False, True)),
            (("--defaults",), (True, False)),
            (("--defaults", "--force"), (True, True)),
            ((), (False, False)),
        ):
            with (
                self.subTest(options=options),
                mock.patch.object(init, "offer_clear_properties", return_value=init.Wanted(lambda *_: "")) as offer,
            ):
                s = self.setup(*options)
                offer.assert_called_once_with(s.cfg, *asked)

    def test_only_force_moves_earlier_drafts_without_asking(self) -> None:
        for options, asked in (
            (("--force",), (False, True)),
            (("--defaults",), (True, False)),
            (("--defaults", "--force"), (True, True)),
            ((), (False, False)),
        ):
            with self.subTest(options=options), mock.patch.object(init, "move_earlier_drafts") as move:
                s = self.setup(*options)
                move.assert_called_once_with(s.cfg, *asked)

    def test_on_macos_setup_with_every_default_installs_nothing(self) -> None:
        for options in (("--defaults",), ("--defaults", "--force")):
            with self.subTest(options=options):
                s = self.setup(*options, systemctl=False, platform="darwin")
                self.assertIn("ask Run it on a schedule, and watch the board for cards you move?", s.trace.events)
                self.assertNotIn("call schedule.launchd_install", s.trace.events)
                self.assertFalse(any(e.startswith("out ") for e in s.trace.events))  # and no cron lines

    def test_on_windows_a_new_schedule_is_the_logon_task_when_asked(self) -> None:
        s = self.setup(
            existed=True,
            systemctl=False,
            platform="win32",
            answers={"Run it on a schedule, and watch the board for cards you move?": True},
        )
        self.assertNotIn("call schedule.retired", s.trace.events)
        self.assertEqual(
            s.trace.events[-len(NEXT) - 6 : -len(NEXT)],
            [
                *WHEN,
                "call schedule.is_on",
                "ask Run it on a schedule, and watch the board for cards you move?",
                "call schedule.task_install",
            ],
        )

    def test_on_windows_a_registered_task_is_kept_or_turned_off_as_you_answer(self) -> None:
        for keep, step in ((True, "call schedule.task_install"), (False, "call schedule.task_off")):
            with self.subTest(keep=keep):
                s = self.setup(
                    existed=True,
                    systemctl=False,
                    platform="win32",
                    is_on=True,
                    answers={"Keep running it on a schedule?": keep},
                )
                self.assertEqual(
                    s.trace.events[-len(NEXT) - 6 : -len(NEXT)],
                    [*WHEN, "call schedule.is_on", "ask Keep running it on a schedule?", step],
                )

    def test_on_windows_setup_with_every_default_registers_nothing(self) -> None:
        for options in (("--defaults",), ("--defaults", "--force")):
            with self.subTest(options=options):
                s = self.setup(*options, systemctl=False, platform="win32")
                self.assertNotIn("call schedule.task_install", s.trace.events)
                self.assertFalse(any(e.startswith("out ") for e in s.trace.events))

    def test_without_systemd_setup_prints_the_lines_to_add_with_crontab(self) -> None:
        s = self.setup(
            existed=True,
            systemctl=False,
            answers={"Run it on a schedule, and watch the board for cards you move?": True},
        )
        self.assertNotIn("call schedule.retired", s.trace.events)
        self.assertEqual(
            s.trace.events[-len(NEXT) - 11 : -len(NEXT)],
            [
                *WHEN,
                "ask Run it on a schedule, and watch the board for cards you move?",
                "print No systemd here. Add these lines with crontab -e:",
                "call schedule.python_for",
                "call schedule.cron_line",
                "out   0 7 * * * run",
                "out   * * * * * watch",
                "print cron starts the runs only. For the cards you add or move, keep rolecrawl watch running",
                "print too.",
            ],
        )

    def test_in_the_image_setup_offers_no_schedule_and_names_what_starts_the_runs(self) -> None:
        from rolecrawl import schedule

        with mock.patch.object(schedule, "in_image", return_value=True):
            s = self.setup(existed=True)
        self.assertFalse([e for e in s.trace.events if e.startswith("ask Run it on a schedule")])
        self.assertNotIn("call schedule.install", s.trace.events)
        said = " ".join(e.removeprefix("print ") for e in s.trace.events)
        self.assertIn("docker compose up -d", said)
        self.assertNotIn("rolecrawl schedule", said)

    def test_problems_found_on_the_way_stop_setup_at_the_end_naming_each_one(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("afile", "bfile"):
            (tmp / name).write_text("a file where a folder should be", encoding="utf-8")
        s = SetupHarness(tmp)
        s.cfg |= {"apps_dir": tmp / "afile" / "Applications", "master_cv_path": tmp / "bfile" / "Master CV.html"}
        s.problems, s.flat = ["Claude Code"], [Path("a.md"), Path("b.md")]
        # What this system says for a folder under a file, and for a file where a folder should be.
        under_a_file, a_file = (self.why(lambda p=p: p.mkdir(parents=True, exist_ok=True)) for p in (
            tmp / "afile" / "Applications", tmp / "bfile"))  # fmt: skip
        if sys.platform != "win32":
            self.assertEqual((under_a_file, a_file), ("Not a directory", "File exists"))
        s.run("--defaults")
        assert s.stop is not None
        self.assertEqual(
            s.stop.code,
            "Fix these first: Claude Code, the folder ~/afile/Applications, the template at ~/bfile/Master CV.html.",
        )
        self.assertEqual(
            s.trace.events[6:14],
            [
                "call flat_notes",
                "print ",
                "print Role notes",
                "print 2 role notes use the older one-file layout, which runs no longer read. They need moving",
                "print into one folder per role (backed up first). Until then, runs stop.",
                "print   Preview it with rolecrawl migrate, then add --apply, or run rolecrawl init --force.",
                "call convert_role_notes",
                "call rename_statuses",
            ],
        )
        at = s.trace.events.index("print   ok ~/Notes/Runs")
        self.assertEqual(
            s.trace.events[at + 1 : at + 4],
            [
                f"print   x ~/afile/Applications  cannot be created ({under_a_file}): check the path in config.toml",
                "print   ok Created ~/Notes/Evidence.md  fill this in before the first run",
                (
                    f"print   x Could not create ~/bfile/Master CV.html ({a_file})  make its folder writable, "
                    "or point the setting at a folder that is, then run rolecrawl init again"
                ),
            ],
        )

    def test_setup_with_no_terminal_and_no_defaults_stops_before_doing_anything(self) -> None:
        s = self.setup(interactive=False)
        assert s.stop is not None
        self.assertEqual(
            s.stop.code,
            "There's no terminal to answer questions on. Run rolecrawl init --defaults to take every default.",
        )
        self.assertEqual(s.trace.events, ["call interactive"])
        self.assertEqual(s.made(), [])

    def test_tracker_views_that_fail_show_the_end_of_the_error(self) -> None:
        s = self.setup("--defaults", tracker=mock.Mock(returncode=1, stderr="  " + "x" * 250 + "\nboom  "))
        at = s.trace.events.index("call subprocess.run rolecrawl tracker")
        # The last line of its stderr: the error, after any line it wrote on the way (decision 0003)
        self.assertEqual(s.trace.events[at + 1], "print   x Tracker views  boom")

    def test_a_first_setup_says_once_what_a_device_without_the_hidden_folder_needs(self) -> None:
        from rolecrawl import tracker

        for ended, said in ((0, 1), (1, 0)):  # not when the views, and the note with them, could not be written
            with self.subTest(ended=ended):
                s = self.setup("--defaults", tracker=mock.Mock(returncode=ended, stderr="boom"))
                shown = " ".join(" ".join(e.removeprefix("print") for e in s.trace.events).split())
                self.assertEqual(shown.count(tracker.ELSEWHERE), said)

    def test_what_tracker_says_about_a_snippet_you_changed_is_passed_on(self) -> None:
        said = "  ! Left ~/Notes/.obsidian/snippets/job-tracker.css as it is, because you changed it\n"
        s = self.setup("--defaults", tracker=mock.Mock(returncode=0, stderr=said))
        at = s.trace.events.index("call subprocess.run rolecrawl tracker")
        self.assertIn("job-tracker.css as it is, because you changed it", " ".join(s.trace.events[at + 2 : at + 4]))

    def test_an_existing_setup_leaves_the_tracker_views_and_existing_files_alone(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / "Notes").mkdir()
        (tmp / "Notes" / "Evidence.md").write_text("mine", encoding="utf-8")
        s = SetupHarness(tmp)
        s.existed, s.cfg = True, s.cfg | {"master_cv_path": None}
        s.run("--defaults")
        self.assertEqual((tmp / "Notes" / "Evidence.md").read_text(encoding="utf-8"), "mine")
        self.assertNotIn("call subprocess.run rolecrawl tracker", s.trace.events)
        self.assertEqual([e for e in s.trace.events if "Created" in e], [])
        self.assertFalse([e for e in s.trace.events if "Master CV" in e])
        self.assertIn(
            "print   2. Read ~/.config/rolecrawl/config.toml once: each setting has a comment, and", s.trace.events
        )


SETTINGS_STEPS = ["call move_renamed_folders", "call settings_file", "call settings.load", "call move_saved_files"]
ASKING = [
    "call interactive",
    "print rolecrawl setup",
    "print   Press Enter to take the default in brackets, and Ctrl+C to stop at any time.",
]
TOOLS = ["print ", "print Tools", "call check_tools", "call check_own_files"]
FOLDERS = [
    "print ",
    "print Folders",
    *["call make_dir"] * 5,
    "print   ok ~/.local/share/rolecrawl  your job boards and Claude's verdicts: back this up",
    "print   ok ~/.local/state/rolecrawl  seen adverts, fingerprints, logs",
    "print   ok ~/.cache/rolecrawl  adverts a run can fetch again",
    "print   ok ~/Notes",
    "print   ok ~/Notes/Roles",
    "print   ok ~/Notes/Runs",
    "print   ok ~/Documents/Applications",
]
CREATED = [
    "print   ok Created ~/Notes/Evidence.md  fill this in before the first run",
    "print   ok Created ~/Career/Master CV.html  fill this in before drafting an application",
]
WHEN = [
    "print ",
    "call schedule.describe",
    "print   Runs every day at 07:00. Change the days and times in config.toml.",
]
ELSEWHERE = [  # tracker.ELSEWHERE, as it is wrapped
    "print   On a device that does not sync .obsidian, do this before you use the board there: open",
    "print   any role's Index, click the icon beside status, and choose Property type, then Text.",
]
NEXT = [
    "print ",
    "print Next",
    "print   1. Fill in ~/Notes/Evidence.md, or start it from your CV:",
    "print      rolecrawl init --from <your CV>",
    "print   2. Fill in ~/Career/Master CV.html: each tailored CV is chosen from it.",
    "print   3. Read ~/.config/rolecrawl/config.toml once: each setting has a comment, and",
    "print      docs/configuration.md says more.",
    "print   4. Try it with rolecrawl run --no-discover --limit 10, which reviews 10 adverts and",
    "print      writes their notes.",
    "print   5. Open Tracker.base in Obsidian, and turn on the job-tracker snippet under Settings,",
    "print      Appearance.",
    "print   6. Move a card to To draft to have its CV and cover letter drafted. That needs the",
    "print      board watched: rolecrawl schedule starts the daily run and the watcher, or run",
    "print      rolecrawl watch yourself.",
    "print ",
    "print See how your CV will look: rolecrawl preview --all",
]
MADE = [
    "Career",
    "Career/Master CV.html",
    "Documents",
    "Documents/Applications",
    "Notes",
    "Notes/Evidence.md",
    "Notes/Roles",
    "Notes/Runs",
]


NOTE = '---\ncompany: "{co}"\nrole: "Engineer"\nremote: "UK"\nadvert: "https://example.com/{low}"\n---\n'
BODY = "# {co}\n\nMy notes.\n\n## Company research\n\n{co} makes rockets.\n\n## Documents\n\n- old links\n\n## Pay\n\nGood.\n"


class OldVault:
    """A vault with role notes in the older one-file layout, and migrate.main run on it."""

    def __init__(self, tmp: str) -> None:
        self.root = Path(tmp)
        self.roles = self.root / "J" / "Roles"
        self.apps = self.root / "Applications"
        self.roles.mkdir(parents=True)
        self.apps.mkdir()
        self.trace = Trace()
        self.saved: dict[str, Any] = {}
        self.fingerprints: dict[str, Any] = {}
        self.stop: SystemExit | None = None

    def note(self, co: str, body: str = "") -> Path:
        path = self.roles / f"{co}, Engineer.md"
        path.write_text(NOTE.format(co=co, low=co.lower()) + body.format(co=co), encoding="utf-8")
        return path

    def run(self, *options: str) -> None:
        cfg = CFG | {"vault": str(self.root), "roles_dir": self.roles, "roles_folder": "J/Roles", "apps_dir": self.apps}
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(migrate, "config", return_value=cfg))
            stack.enter_context(mock.patch.object(migrate, "BACKUPS", self.root / "backups"))
            stack.enter_context(mock.patch.object(migrate, "saved_listing", side_effect=self.saved.get))
            stack.enter_context(mock.patch.object(migrate, "load_state", return_value=self.fingerprints))
            self.save_state = stack.enter_context(mock.patch.object(changes, "save"))
            stack.enter_context(
                mock.patch.object(migrate, "datetime", mock.Mock(now=lambda: datetime(2026, 12, 21, 9, 30)))
            )
            stack.enter_context(mock.patch.object(roles, "today", return_value="2026-12-21"))
            stack.enter_context(mock.patch.dict("os.environ", {"ROLECRAWL_PROGRAM": "rolecrawl"}))
            stack.enter_context(mock.patch("sys.argv", ["rolecrawl migrate", *options]))
            stack.enter_context(self.trace.watching("rolecrawl.migrate"))
            try:
                migrate.main()
            except SystemExit as e:
                self.stop = e

    def files(self) -> dict[str, str]:
        """Every file in the vault, by its path from the vault, with its text."""
        return {
            p.relative_to(self.root).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(self.root.rglob("*"))
            if p.is_file()
        }


class MovingRoleNotes(unittest.TestCase):
    """What migrate prints and writes, pinned when migrate.main was split."""

    maxDiff = None

    def vault(self) -> OldVault:
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        return OldVault(tmp)

    def test_with_every_note_in_a_folder_there_is_nothing_to_move(self) -> None:
        v = self.vault()
        v.run("--apply")
        self.assertEqual(
            v.trace.events,
            [f"print   ok Nothing to move  every role in {ui.short(v.roles)} already has its own folder"],
        )
        self.assertEqual(v.files(), {})

    def test_a_preview_lists_each_move_and_skip_and_changes_nothing(self) -> None:
        v = self.vault()
        v.note("Acme", BODY)
        (v.apps / "Acme, Engineer").mkdir()
        v.note("Bolt")
        (v.roles / "Bolt, Engineer - UK").mkdir()  # already there: skipped
        (v.root / "Daily.md").write_text("[[Acme, Engineer]] and [[Bolt, Engineer]]", encoding="utf-8")
        before = v.files()
        v.run()
        self.assertEqual(
            v.trace.events,
            [
                "out   - Acme, Engineer  ->  Roles/Acme, Engineer - UK/",
                "out   documents folder renamed to Acme, Engineer - UK",
                "out   ! Bolt, Engineer  skipped: already there",
                "out ",
                "out   ! 1 skipped  rename those notes in Obsidian so their names differ, then run this again",
                "out ",
                "out 1 roles to move; links to them in 1 notes to update.",
                "print   Nothing changed. Run again with --apply to do it.",
            ],
        )
        self.assertEqual(v.files(), before)
        v.save_state.assert_not_called()

    def test_applying_moves_each_note_with_its_advert_research_and_documents(self) -> None:
        v = self.vault()
        v.note("Acme", BODY)
        docs = v.apps / "Acme, Engineer"
        docs.mkdir()
        (docs / "Job advert.md").write_text("# Old title\n\nWe build rockets.\n", encoding="utf-8")
        (docs / "Company research.md").write_text("# Acme research\n\n## Funding\n\nLots.\n", encoding="utf-8")
        (docs / "CV.pdf").write_text("pdf", encoding="utf-8")
        v.note("Bolt", BODY)
        v.saved["https://example.com/bolt"] = listing(co="Bolt", title="Engineer", url="https://example.com/bolt")
        v.note("Core")
        (v.root / "Daily.md").write_text("[[Acme, Engineer]] [[Core, Engineer#Pay|pay]]", encoding="utf-8")
        v.fingerprints.update({"tracked:Acme, Engineer": {"fp": "a"}, "other": {"fp": "b"}})
        v.run("--apply")
        self.assertIsNone(v.stop)
        backup = "backups/migrate-roles-2026-12-21-093000"
        self.assertEqual(
            v.trace.events,
            [
                "out   - Acme, Engineer  ->  Roles/Acme, Engineer - UK/",
                "out   documents folder renamed to Acme, Engineer - UK",
                "out   - Bolt, Engineer  ->  Roles/Bolt, Engineer - UK/",
                "out   - Core, Engineer  ->  Roles/Core, Engineer - UK/",
                "out ",
                "out 3 roles to move; links to them in 1 notes to update.",
                f"print   ok Backed up the Roles folder to {ui.short(v.root / backup)}",
                "print   ok Updated links in 1 notes",
                "print   ok Moved Acme, Engineer - UK",
                "print   ok Moved Bolt, Engineer - UK",
                "print   ok Moved Core, Engineer - UK",
                "print Done. Run rolecrawl init to bring the notes up to the current layout.",
            ],
        )
        self.assertEqual(v.files(), MOVED)
        v.save_state.assert_called_once_with(
            {"other": {"fp": "b"}, "tracked:Acme, Engineer - UK": {"fp": "a"}},
            {"tracked:Acme, Engineer": {"fp": "a"}, "other": {"fp": "b"}},
        )

    def test_applying_leaves_a_skipped_note_where_it_is(self) -> None:
        v = self.vault()
        old = v.note("Bolt")
        (v.roles / "Bolt, Engineer - UK").mkdir()
        v.run("--apply")
        self.assertTrue(old.exists())
        self.assertEqual(
            v.trace.events[-3:-1],
            [
                "print   ok Backed up the Roles folder to "
                + ui.short(v.root / "backups/migrate-roles-2026-12-21-093000"),
                "print   ok Updated links in 0 notes",
            ],
        )


class TidyMovedNotes(unittest.TestCase):
    """The notes migrate writes have one blank line between parts, however little the old note held."""

    def test_an_advert_file_with_only_a_title_leaves_no_run_of_blank_lines(self) -> None:
        ad = migrate.ad_from_file("# Old title\n", "https://example.com/acme")
        self.assertEqual(
            ad,
            "---\ntags:\n  - job-advert\n---\n\nSource: [https://example.com/acme](https://example.com/acme)\n",
        )
        self.assertNotIn("\n\n\n", migrate.ad_from_file("# Old title\n", ""))

    def test_a_note_with_only_properties_gives_an_index_with_one_blank_line_before_the_links(self) -> None:
        v = OldVault(self.enterContext(tempfile.TemporaryDirectory()))
        v.note("Core", "\n\n")
        v.run("--apply")
        index = v.files()["J/Roles/Core, Engineer - UK/Index.md"]
        self.assertIn("---\n\n## In this folder\n", index)
        self.assertNotIn("\n\n\n", index)


# Every file in the vault after the move above.
MOVED: dict[str, str] = {
    "Applications/Acme, Engineer - UK/CV.pdf": "pdf",
    "Daily.md": "[[J/Roles/Acme, Engineer - UK/Index|Acme, Engineer]] [[J/Roles/Core, Engineer - UK/Index#Pay|pay]]",
    "J/Roles/Acme, Engineer - UK/Ad.md": "---\n"
    "tags:\n"
    "  - job-advert\n"
    "---\n"
    "\n"
    "We build rockets.\n"
    "\n"
    "---\n"
    "\n"
    "Source: [https://example.com/acme](https://example.com/acme)\n",
    "J/Roles/Acme, Engineer - UK/Index.md": "---\n"
    'company: "Acme"\n'
    'role: "Engineer"\n'
    'remote: "UK"\n'
    'advert: "https://example.com/acme"\n'
    "---\n"
    "# Acme\n"
    "\n"
    "My notes.\n"
    "\n"
    "## Pay\n"
    "\n"
    "Good.\n"
    "\n"
    "## In this folder\n"
    "\n"
    "- [[J/Roles/Acme, Engineer - UK/Ad|The advert, word for word]]\n"
    "- [[J/Roles/Acme, Engineer - UK/Research|Company research]]\n"
    "- [[J/Roles/Acme, Engineer - UK/Application Documents|Application "
    "documents]]\n",
    "J/Roles/Acme, Engineer - UK/Research.md": "---\n"
    "tags:\n"
    "  - job-research\n"
    "---\n"
    "\n"
    "## Overview\n"
    "\n"
    "Acme makes rockets.\n"
    "\n"
    "<!-- deep research -->\n"
    "\n"
    "## In depth\n"
    "\n"
    "### Funding\n"
    "\n"
    "Lots.\n",
    "J/Roles/Bolt, Engineer - UK/Ad.md": "---\n"
    'advert: "https://example.com/bolt"\n'
    'source: "ashby"\n'
    "copied: 2026-12-21\n"
    "---\n"
    "\n"
    "We use React and TypeScript. Fully remote within the UK.\n",
    "J/Roles/Bolt, Engineer - UK/Index.md": "---\n"
    'company: "Bolt"\n'
    'role: "Engineer"\n'
    'remote: "UK"\n'
    'advert: "https://example.com/bolt"\n'
    "---\n"
    "# Bolt\n"
    "\n"
    "My notes.\n"
    "\n"
    "## Pay\n"
    "\n"
    "Good.\n"
    "\n"
    "## In this folder\n"
    "\n"
    "- [[J/Roles/Bolt, Engineer - UK/Ad|The advert, word for word]]\n"
    "- [[J/Roles/Bolt, Engineer - UK/Research|Company research]]\n"
    "- [[J/Roles/Bolt, Engineer - UK/Application Documents|Application "
    "documents]]\n",
    "J/Roles/Bolt, Engineer - UK/Research.md": "---\n"
    "tags:\n"
    "  - job-research\n"
    "---\n"
    "\n"
    "## Overview\n"
    "\n"
    "Bolt makes rockets.\n",
    "J/Roles/Core, Engineer - UK/Ad.md": "---\n"
    "tags:\n"
    "  - job-advert\n"
    "---\n"
    "\n"
    "No copy of the advert was saved. Source: "
    "[https://example.com/core](https://example.com/core)\n",
    "J/Roles/Core, Engineer - UK/Index.md": "---\n"
    'company: "Core"\n'
    'role: "Engineer"\n'
    'remote: "UK"\n'
    'advert: "https://example.com/core"\n'
    "---\n"
    "\n"
    "## In this folder\n"
    "\n"
    "- [[J/Roles/Core, Engineer - UK/Ad|The advert, word for word]]\n"
    "- [[J/Roles/Core, Engineer - UK/Research|Company research]]\n"
    "- [[J/Roles/Core, Engineer - UK/Application Documents|Application "
    "documents]]\n",
    "J/Roles/Core, Engineer - UK/Research.md": "---\ntags:\n  - job-research\n---\n",
    "backups/migrate-roles-2026-12-21-093000/Documents/Acme, Engineer/Company research.md": "# Acme research\n"
    "\n"
    "## Funding\n"
    "\n"
    "Lots.\n",
    "backups/migrate-roles-2026-12-21-093000/Documents/Acme, Engineer/Job advert.md": "# Old title\n"
    "\n"
    "We build rockets.\n",
    "backups/migrate-roles-2026-12-21-093000/Roles/Acme, Engineer.md": "---\n"
    'company: "Acme"\n'
    'role: "Engineer"\n'
    'remote: "UK"\n'
    'advert: "https://example.com/acme"\n'
    "---\n"
    "# Acme\n"
    "\n"
    "My notes.\n"
    "\n"
    "## Company research\n"
    "\n"
    "Acme makes rockets.\n"
    "\n"
    "## Documents\n"
    "\n"
    "- old links\n"
    "\n"
    "## Pay\n"
    "\n"
    "Good.\n",
    "backups/migrate-roles-2026-12-21-093000/Roles/Bolt, Engineer.md": "---\n"
    'company: "Bolt"\n'
    'role: "Engineer"\n'
    'remote: "UK"\n'
    'advert: "https://example.com/bolt"\n'
    "---\n"
    "# Bolt\n"
    "\n"
    "My notes.\n"
    "\n"
    "## Company research\n"
    "\n"
    "Bolt makes rockets.\n"
    "\n"
    "## Documents\n"
    "\n"
    "- old links\n"
    "\n"
    "## Pay\n"
    "\n"
    "Good.\n",
    "backups/migrate-roles-2026-12-21-093000/Roles/Core, Engineer.md": "---\n"
    'company: "Core"\n'
    'role: "Engineer"\n'
    'remote: "UK"\n'
    'advert: "https://example.com/core"\n'
    "---\n",
}


class OutOfDateTrackerViews(unittest.TestCase):
    """On an existing setup, init offers to rewrite tracker views that differ from this version's, keeping a copy."""

    def setUp(self) -> None:
        from rolecrawl import tracker

        self.tracker = tracker
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = CFG | {"vault": str(self.root), "tracker_dir": self.root / "Job Search"}
        self.cfg["tracker_dir"].mkdir()
        self.base = self.cfg["tracker_dir"] / tracker.BASE
        self.backups = self.root / "backups"
        for patch in (
            mock.patch.object(common, "BACKUPS", self.backups),
            mock.patch("rolecrawl.init.write_tracker_views"),
            mock.patch("rolecrawl.init._said", set[str]()),
            mock.patch("rolecrawl.init.ui.say"),
            mock.patch("rolecrawl.init.ui.ok"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def offer(self, answer: bool, defaults: bool = False) -> mock.Mock:
        from rolecrawl import init

        with mock.patch.object(init, "yes", return_value=answer) as yes, contextlib.redirect_stderr(io.StringIO()):
            init.offer_tracker_views(self.cfg, defaults)
        return yes

    def test_views_that_match_this_version_are_left_alone_without_a_question(self) -> None:
        from rolecrawl import init

        self.base.write_text(self.tracker.base_for(self.cfg), encoding="utf-8")
        yes = self.offer(True)
        yes.assert_not_called()
        init.write_tracker_views.assert_not_called()  # type: ignore[attr-defined]

    def test_out_of_date_views_are_rewritten_on_yes_after_a_copy_is_kept(self) -> None:
        from rolecrawl import init

        self.base.write_text("filters:\n  and: []\n# my own edit\n", encoding="utf-8")
        (self.root / ".obsidian").mkdir()
        (self.root / ".obsidian" / "types.json").write_text('{"types": {}}', encoding="utf-8")
        yes = self.offer(True)
        yes.assert_called_once_with("Rewrite the tracker views?", False, default=False)  # you changed them
        init.write_tracker_views.assert_called_once_with(self.cfg)  # type: ignore[attr-defined]
        kept = list(self.backups.glob(f"tracker-*/{self.tracker.BASE}"))
        self.assertEqual([p.read_text(encoding="utf-8") for p in kept], ["filters:\n  and: []\n# my own edit\n"])
        self.assertEqual(
            [p.read_text(encoding="utf-8") for p in self.backups.glob("tracker-*/types.json")], ['{"types": {}}']
        )

    def test_out_of_date_views_are_kept_as_they_are_on_no_or_with_defaults(self) -> None:
        from rolecrawl import init

        self.base.write_text("my own views\n", encoding="utf-8")
        self.offer(False)
        self.offer(True, defaults=True)
        init.write_tracker_views.assert_not_called()  # type: ignore[attr-defined]
        self.assertEqual(self.base.read_text(encoding="utf-8"), "my own views\n")
        self.assertFalse(self.backups.exists())

    def test_an_earlier_versions_colours_are_offered_and_your_own_are_left_alone(self) -> None:
        from rolecrawl import init

        css = self.tracker.paths(self.cfg)[1]
        css.parent.mkdir(parents=True)
        ours = files.find("templates/job-tracker.css").read_text(encoding="utf-8")
        earlier = (Path(__file__).parent / "pinned" / "job-tracker-5.14.0.css").read_text(encoding="utf-8")
        mine = ours.replace(" 40%,", " 80%,")
        for was, answer, defaults, asked, then in (
            (earlier, True, False, True, ours),
            (earlier, False, False, True, earlier),
            (earlier, True, True, False, earlier),
            (mine, True, False, False, mine),
            (ours, True, False, False, ours),
        ):
            css.write_text(was, encoding="utf-8")
            with (
                self.subTest(was=was[600:700], answer=answer, defaults=defaults),
                mock.patch.object(init, "yes", return_value=answer) as yes,
                contextlib.redirect_stderr(io.StringIO()),
            ):
                init.offer_board_colours(self.cfg, defaults)
                self.assertEqual(yes.called, asked)
                self.assertEqual(css.read_text(encoding="utf-8"), then)

    def test_the_note_with_every_status_is_offered_to_a_board_that_has_none(self) -> None:
        from rolecrawl import init

        self.base.write_text(self.tracker.base_for(self.cfg), encoding="utf-8")
        note = self.cfg["tracker_dir"] / self.tracker.VALUES
        for was, answer, defaults, asked, then in (
            (None, False, False, True, "missing"),
            (None, True, True, False, "missing"),
            ("My own note\n", True, False, False, "yours"),
            (None, True, False, True, "current"),
            (self.tracker.values_note(), True, False, False, "current"),
            (self.tracker.values_note().replace("  - Offer\n", ""), True, False, True, "current"),
        ):
            note.unlink(missing_ok=True)
            if was:
                note.write_text(was, encoding="utf-8")
            with (
                self.subTest(was=was, answer=answer, defaults=defaults),
                mock.patch.object(init, "_said", set()),
                mock.patch.object(init, "yes", return_value=answer) as yes,
                contextlib.redirect_stderr(io.StringIO()) as shown,
            ):
                init.offer_status_values(self.cfg, defaults)
                self.assertEqual(yes.called, asked)
                self.assertEqual(self.tracker.values_state(self.cfg), then)
                self.assertEqual(" ".join(shown.getvalue().split()).count(self.tracker.ELSEWHERE), int(asked))

    def test_what_to_do_on_a_device_without_the_hidden_folder_is_said_before_the_question(self) -> None:
        from rolecrawl import init

        self.base.write_text(self.tracker.base_for(self.cfg), encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()) as shown:

            def answer(*_: Any, **__: Any) -> bool:
                self.assertIn(self.tracker.ELSEWHERE, " ".join(shown.getvalue().split()))
                return False

            with mock.patch.object(init, "yes", side_effect=answer) as yes:
                init.offer_status_values(self.cfg, False)
        yes.assert_called_once()

    def test_rewriting_the_views_writes_the_note_too_so_it_is_said_before_that_question_and_once(self) -> None:
        from rolecrawl import init
        from tests.test_tracker import views_of_5_5_0

        note = self.cfg["tracker_dir"] / self.tracker.VALUES
        writes = mock.Mock(side_effect=self.tracker.write)
        for was, answer, defaults, questions, said in (
            ("", True, False, 1, 1),
            ("", False, False, 2, 1),  # no to the views, so the note is offered by itself
            (self.tracker.values_note(), True, False, 1, 1),  # version 5.10.0 wrote it, and said nothing of this
            ("My own note\n", True, False, 1, 0),
            ("", True, True, 0, 0),
        ):
            self.base.write_text(views_of_5_5_0(self.cfg), encoding="utf-8")
            note.unlink(missing_ok=True)
            if was:
                note.write_text(was, encoding="utf-8")
            with (
                self.subTest(was=was, answer=answer, defaults=defaults),
                mock.patch.object(init, "_said", set()),
                mock.patch.object(init, "write_tracker_views", writes),
                contextlib.redirect_stderr(io.StringIO()) as shown,
            ):
                heard: list[int] = []

                def count(shown: io.StringIO = shown) -> int:
                    return " ".join(shown.getvalue().split()).count(self.tracker.ELSEWHERE)

                def yes(*_: Any, heard: list[int] = heard, answer: bool = answer, **__: Any) -> bool:
                    heard.append(count())
                    return answer

                with mock.patch.object(init, "yes", side_effect=yes):
                    init.offer_tracker_views(self.cfg, defaults)
                    init.offer_status_values(self.cfg, defaults)
                self.assertEqual(heard, [said] * questions)
                self.assertEqual(count(), said)

    def test_a_damaged_types_file_leaves_the_status_note_out_and_does_not_stop_init(self) -> None:
        from rolecrawl import init

        self.base.write_text(self.tracker.base_for(self.cfg), encoding="utf-8")
        types = self.tracker.paths(self.cfg)[2]
        types.parent.mkdir(parents=True, exist_ok=True)
        types.write_text("{", encoding="utf-8")
        self.addCleanup(types.unlink)
        with (
            mock.patch.object(init, "yes", return_value=True),
            contextlib.redirect_stderr(io.StringIO()) as said,
        ):
            init.offer_status_values(self.cfg, False)
        self.assertIn("types.json is damaged", said.getvalue())
        self.assertEqual(types.read_text(encoding="utf-8"), "{")
        self.assertEqual(self.tracker.values_state(self.cfg), "missing")

    def test_a_board_obsidian_has_saved_again_is_not_called_out_of_date(self) -> None:
        from tests.test_tracker import as_obsidian_saves

        self.base.write_text(as_obsidian_saves(self.tracker.base_for(self.cfg)), encoding="utf-8")
        self.offer(True).assert_not_called()

    WITHOUT = "Rewrite the tracker views, without the Follow up view?"

    def role(self, name: str, *properties: str) -> None:
        folder = self.cfg["tracker_dir"] / "Roles" / name
        folder.mkdir(parents=True)
        text = "\n".join(["---", 'status: "Applied"', *properties, "---", ""])
        (folder / "Index.md").write_text(text, encoding="utf-8")

    def test_the_question_names_the_follow_up_view_and_says_no_by_default_when_a_role_uses_it(self) -> None:
        from tests.test_tracker import views_of_5_5_0

        self.cfg |= {"roles_dir": self.cfg["tracker_dir"] / "Roles"}
        self.base.write_text(views_of_5_5_0(self.cfg), encoding="utf-8")
        self.role("Unused", "follow_up:", 'contact: ""', "referral: false")
        with mock.patch("rolecrawl.init.ui.warn") as warn, mock.patch("rolecrawl.init.ui.say") as say:
            self.offer(False).assert_called_once_with(self.WITHOUT, False, default=True)
            warn.assert_not_called()
            self.role("A date", "follow_up: 2027-01-04")
            self.offer(False).assert_called_once_with(self.WITHOUT, False, default=False)
            warn.assert_called_once_with("1 of your roles has a follow-up date, a contact or a referral")
            self.role("A name", 'contact: "Jo"')
            self.role("A friend", "referral: true")
            warn.reset_mock()
            self.offer(False).assert_called_once_with(self.WITHOUT, False, default=False)
            warn.assert_called_once_with("3 of your roles have a follow-up date, a contact or a referral")
        said = " ".join(str(c.args[0]) for c in say.call_args_list)
        for gone in ("Follow up view", "Contact", "Referral", "Follow up on", "Years asked", "Posted"):
            self.assertIn(gone, said)

    def test_a_role_that_cannot_be_read_may_use_the_follow_up_view_so_the_default_is_no(self) -> None:
        from tests.test_tracker import views_of_5_5_0

        self.cfg |= {"roles_dir": self.cfg["tracker_dir"] / "Roles"}
        self.base.write_text(views_of_5_5_0(self.cfg), encoding="utf-8")
        self.role("Damaged")
        (self.cfg["roles_dir"] / "Damaged" / "Index.md").write_bytes(b"---\ncontact: \xff\n---\n")
        self.offer(False).assert_called_once_with(self.WITHOUT, False, default=False)

    OWN_VIEW = '  - type: table\n    name: "My own"\n'

    def test_an_earlier_versions_board_with_no_change_of_yours_is_rewritten_by_default_after_a_copy(self) -> None:
        from rolecrawl import init
        from tests.test_tracker import as_obsidian_saves, views_of_5_5_0

        for text in (views_of_5_5_0(self.cfg), as_obsidian_saves(views_of_5_5_0(self.cfg))):
            self.base.write_text(text, encoding="utf-8")
            self.offer(True).assert_called_once_with(self.WITHOUT, False, default=True)
            kept = [p.read_text(encoding="utf-8") for p in self.backups.glob(f"tracker-*/{self.tracker.BASE}")]
            self.assertIn(text, kept)
        self.assertEqual(init.write_tracker_views.call_count, 2)  # type: ignore[attr-defined]

    def test_a_board_changed_or_gone_during_the_question_is_left_alone(self) -> None:
        from rolecrawl import init
        from tests.test_tracker import views_of_5_5_0

        ours = views_of_5_5_0(self.cfg)
        for meanwhile in (lambda: self.base.write_text(ours + self.OWN_VIEW, encoding="utf-8"), self.base.unlink):
            self.base.write_text(ours, encoding="utf-8")

            def answer(*_: object, then: Any = meanwhile, **__: object) -> bool:
                then()
                return True

            with mock.patch.object(init, "yes", side_effect=answer), contextlib.redirect_stderr(io.StringIO()):
                init.offer_tracker_views(self.cfg, False)
        init.write_tracker_views.assert_not_called()  # type: ignore[attr-defined]
        self.assertFalse(self.backups.exists())

    def test_one_init_changes_the_labels_and_then_offers_the_views_each_after_its_own_copy(self) -> None:
        from rolecrawl import init
        from tests.test_tracker import views_of_5_5_0, with_earlier_labels

        ours = views_of_5_5_0(self.cfg) + self.OWN_VIEW
        before = with_earlier_labels(ours)
        self.base.write_text(before, encoding="utf-8")
        self.assertEqual(
            self.offer(True).call_args_list,
            [
                mock.call("Change the labels?", False, default=True),
                mock.call(self.WITHOUT, False, default=False),  # you changed it, so Enter keeps it
            ],
        )
        init.write_tracker_views.assert_called_once_with(self.cfg)  # type: ignore[attr-defined]
        kept = [p.read_text(encoding="utf-8") for p in self.backups.glob(f"tracker-*/{self.tracker.BASE}")]
        self.assertCountEqual(kept, [before, ours])  # two in a second, and neither over the other

    def labels_only(self) -> mock.Mock:
        """init, with yes to the labels and no to the views after them."""
        from rolecrawl import init

        with (
            mock.patch.object(init, "yes", side_effect=lambda q, *_, **__: "labels" in q) as yes,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            init.offer_tracker_views(self.cfg, False)
        return yes

    def test_earlier_labels_are_changed_on_yes_and_your_own_view_stays(self) -> None:
        from rolecrawl import init
        from tests.test_tracker import views_of_5_5_0, with_earlier_labels

        ours = views_of_5_5_0(self.cfg)
        mine = '  - type: table\n    name: "Mine"\n    order:\n      - formula.due\n'
        self.base.write_text(with_earlier_labels(ours) + mine, encoding="utf-8")
        self.labels_only()
        self.assertEqual(self.base.read_text(encoding="utf-8"), ours + mine)
        init.write_tracker_views.assert_not_called()  # type: ignore[attr-defined]
        kept = [p.read_text(encoding="utf-8") for p in self.backups.glob(f"tracker-*/{self.tracker.BASE}")]
        self.assertEqual(kept, [with_earlier_labels(ours) + mine])

    def test_an_edit_made_during_the_question_is_kept_and_is_in_the_copy(self) -> None:
        from rolecrawl import init
        from tests.test_tracker import views_of_5_5_0, with_earlier_labels

        ours = views_of_5_5_0(self.cfg) + self.OWN_VIEW
        before = with_earlier_labels(ours)
        self.base.write_text(before, encoding="utf-8")
        mine = '  - type: table\n    name: "Added meanwhile"\n'

        def answer(question: str, *_: object, **__: object) -> bool:
            if "labels" in question:
                self.base.write_text(before + mine, encoding="utf-8")
            return "labels" in question

        with mock.patch.object(init, "yes", side_effect=answer), contextlib.redirect_stderr(io.StringIO()):
            init.offer_tracker_views(self.cfg, False)
        self.assertEqual(self.base.read_text(encoding="utf-8"), ours + mine)
        kept = [p.read_text(encoding="utf-8") for p in self.backups.glob(f"tracker-*/{self.tracker.BASE}")]
        self.assertEqual(kept, [before + mine])

    def test_a_base_that_goes_during_the_question_is_not_written_again(self) -> None:
        from rolecrawl import init
        from tests.test_tracker import views_of_5_5_0, with_earlier_labels

        self.base.write_text(with_earlier_labels(views_of_5_5_0(self.cfg)) + self.OWN_VIEW, encoding="utf-8")

        def answer(*_: object, **__: object) -> bool:
            self.base.unlink()
            return True

        with mock.patch.object(init, "yes", side_effect=answer), contextlib.redirect_stderr(io.StringIO()):
            init.offer_tracker_views(self.cfg, False)
        self.assertFalse(self.base.exists())

    def test_earlier_labels_stay_on_no_or_with_defaults(self) -> None:
        from tests.test_tracker import views_of_5_5_0, with_earlier_labels

        before = with_earlier_labels(views_of_5_5_0(self.cfg)) + self.OWN_VIEW
        self.base.write_text(before, encoding="utf-8")
        self.offer(False).assert_called_once()
        self.offer(True, defaults=True)
        self.assertEqual(self.base.read_text(encoding="utf-8"), before)
        self.assertFalse(self.backups.exists())

    def test_a_board_under_its_earlier_name_is_the_one_checked_and_copied(self) -> None:
        old = self.cfg["tracker_dir"] / self.tracker.EARLIER_BASE
        old.write_text("my own views\n", encoding="utf-8")
        self.offer(True).assert_called_once()
        self.assertEqual(len(list(self.backups.glob(f"tracker-*/{self.tracker.EARLIER_BASE}"))), 1)
        self.assertFalse(self.base.exists())

    def test_init_says_how_to_rename_a_board_only_while_it_has_its_earlier_name(self) -> None:
        from rolecrawl import init

        def said() -> str:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                init.say_earlier_files(self.cfg)
            return " ".join(err.getvalue().split())

        self.assertEqual(said(), "")
        old = self.cfg["tracker_dir"] / self.tracker.EARLIER_BASE
        old.write_text("x", encoding="utf-8")
        self.assertIn("rename it in Obsidian", said())
        old.rename(self.base)
        self.assertEqual(said(), "")
        note = self.cfg["tracker_dir"] / "Calibration.md"
        note.write_text("# Pipeline calibration\n\n## TODO\n\n- mine\n", encoding="utf-8")
        self.assertEqual(said().count("no longer updates Calibration.md"), 1)
        self.assertIn("- mine\n", note.read_text(encoding="utf-8"))  # said, never touched

    def test_a_board_that_shows_a_renamed_folder_is_offered_the_right_one_and_keeps_your_views(self) -> None:
        from tests.test_tracker import as_obsidian_saves

        was = self.cfg | {"roles_folder": "\N{BRIEFCASE} Work (old)/Jobs/Roles"}
        mine = self.tracker.base_for(was).replace("name: Applied", "name: Sent")
        for text in (mine, as_obsidian_saves(mine)):
            with self.subTest(text=text[:40]):
                self.base.write_text(text, encoding="utf-8")
                self.offer(False)
                self.assertEqual(self.base.read_text(encoding="utf-8"), text)
                self.offer(True, defaults=True)
                self.assertEqual(self.base.read_text(encoding="utf-8"), text)
                self.offer(True).assert_called_once()
                now = self.base.read_text(encoding="utf-8")
                self.assertEqual(self.tracker.folder_shown(now), self.cfg["roles_folder"])
                changed = [b for a, b in zip(text.splitlines(), now.splitlines(), strict=True) if a != b]
                self.assertEqual(len(changed), 1)  # the filter, and none of your own views

    def test_a_board_you_pointed_at_a_folder_above_the_roles_is_not_said_to_miss_them(self) -> None:
        for shown, missed in (
            ("Job Search", ""),
            ("/", ""),
            ("Job Search/Roles", ""),
            ("Job Search/Rol", "Job Search/Rol"),
        ):
            text = self.tracker.base_for(self.cfg | {"roles_folder": shown})
            with self.subTest(shown):
                self.assertEqual(
                    self.tracker.misses_roles(text, self.cfg | {"roles_folder": "Job Search/Roles"}), missed
                )

    def test_no_base_file_means_no_offer(self) -> None:
        yes = self.offer(True)
        yes.assert_not_called()


class ForScripts(unittest.TestCase):
    """init --force answers yes to moving and converting, which --defaults alone leaves undone."""

    def test_force_moves_flat_notes_and_migrate_s_plan_goes_to_init_s_stderr(self) -> None:
        import sys
        from types import SimpleNamespace

        from rolecrawl import init, roles

        with (
            mock.patch.object(roles, "flat_notes", return_value=[Path("Acme.md")]),
            mock.patch("subprocess.run", return_value=SimpleNamespace(returncode=0)) as started,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            init.move_flat_notes(CFG, True, force=True)
            self.assertIs(started.call_args.kwargs["stdout"], sys.stderr)  # init's stdout is only cron lines

    def convert(self, d: bool, force: bool) -> mock.MagicMock:
        from types import SimpleNamespace

        from rolecrawl import init, restructure

        with (
            mock.patch.object(restructure, "pending", return_value=[Path("Acme")]),
            mock.patch.object(restructure, "apply", return_value=(None, 1, 0)) as apply,
            mock.patch("subprocess.run", return_value=SimpleNamespace(returncode=0, stderr="")),
            mock.patch("rolecrawl.ui.confirm", side_effect=AssertionError("asked")),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            init.convert_role_notes(CFG, d, force)
        return apply

    def test_force_converts_older_notes_without_asking(self) -> None:
        self.assertTrue(self.convert(d=True, force=True).called)
        self.assertTrue(self.convert(d=False, force=True).called)

    def test_defaults_alone_leave_them_as_they_are(self) -> None:
        self.assertFalse(self.convert(d=True, force=False).called)

    def test_force_moves_older_folders_and_data_without_asking(self) -> None:
        from rolecrawl import init

        class StopError(Exception):
            pass

        moves: list[bool] = []
        with (
            mock.patch("sys.argv", ["init", "--force"]),
            mock.patch("rolecrawl.ui.interactive", return_value=True),
            mock.patch.object(init, "move_renamed_folders", side_effect=moves.append),
            mock.patch.object(init, "settings_file", side_effect=StopError),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(StopError),
        ):
            init.main()
        self.assertEqual(moves, [True])  # answered yes for you, though a person is at the terminal

    def test_no_input_takes_the_defaults(self) -> None:
        from rolecrawl import init

        with (
            mock.patch("sys.argv", ["init"]),
            mock.patch.dict(os.environ, {"ROLECRAWL_NO_INPUT": "1"}),
        ):
            self.assertTrue(init.options().defaults)


class VaultAway(unittest.TestCase):
    """init makes a vault that is new, and never one in the place of a drive that is not there without asking."""

    def setUp(self) -> None:
        own_state_folder(self)
        self.vault = Path(self.enterContext(tempfile.TemporaryDirectory())) / "Notes"
        tracker_dir = self.vault / "Job search"
        self.cfg = CFG | {"vault": str(self.vault), "tracker_dir": tracker_dir, "roles_dir": tracker_dir / "Roles"}

    def stops(self, d: bool = False, answer: bool = False) -> str:
        """What init stops with, or "" when it goes on to make the folders."""
        with (
            mock.patch("rolecrawl.ui.confirm", return_value=answer) as asked,
            contextlib.redirect_stderr(io.StringIO()) as said,
        ):
            try:
                init.stop_for_vault_away(self.cfg, d)
            except SystemExit as e:
                self.said = said.getvalue()
                return str(e.code)
            finally:
                self.assertFalse(d and asked.called)
        return ""

    def test_a_first_setup_makes_the_vault_without_a_question(self) -> None:
        self.assertEqual(self.stops(d=True), "")
        self.vault.mkdir()
        self.assertEqual(self.stops(d=True), "")

    def test_a_vault_that_was_used_is_made_again_only_when_you_say_so(self) -> None:
        common.save_state("seen.json", ["https://example.com/1"])
        self.assertIn("folders were not made again, so the setup stopped here. If you moved it, change ", self.stops())
        self.assertIn(f"Your vault is not at {self.vault}, and rolecrawl has used it before", self.said)
        self.assertIn(f"say yes in {files.program()} init at a terminal.", self.stops(d=True))
        self.assertEqual(self.stops(answer=True), "")
        self.assertFalse(self.vault.exists())

    def test_one_that_cannot_be_read_or_written_to_stops_with_the_reason_and_no_question(self) -> None:
        self.cfg["roles_dir"].mkdir(parents=True)
        refused = PermissionError(errno.EACCES, "Permission denied")
        for call, how in (("scandir", "read (Permission denied)"), ("access", "written to")):
            fails = mock.Mock(side_effect=refused if call == "scandir" else None, return_value=False)
            with self.subTest(how), mock.patch.object(os, call, fails):
                why = self.stops(answer=True)
                self.assertIn(f"Your vault at {self.vault} cannot be {how}, so the setup stopped here.", why)
                self.assertIn(f", then run {files.program()} init again.", why)
                self.assertEqual(self.said, "")


class MovingEarlierDrafts(unittest.TestCase):
    """init moves what older versions left in .earlier-drafts to the bin, once you agree."""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="rolecrawl-drafts-")) / "Job search"
        self.addCleanup(shutil.rmtree, self.root.parent, True)
        own_state_folder(self)
        self.cfg = CFG | {
            "vault": str(self.root.parent),
            "tracker_dir": self.root,
            "roles_dir": self.root / "Roles",
            "apps_dir": None,
            "keep_binned_days": 30,
        }
        self.role("Acme, Engineer", "Shortlisted", 2)
        self.role("Bolt, Engineer", "Applied", 1)
        now = mock.patch.object(binned, "now", return_value=datetime(2099, 12, 23, 19, 35))
        now.start()
        self.addCleanup(now.stop)

    def role(self, name: str, status: str, drafts: int) -> None:
        home = self.root / "Roles" / name
        for n in range(drafts):
            old = home / ".earlier-drafts" / f"2026-10-0{n + 1}-101500"
            old.mkdir(parents=True)
            files.write_text(old / f"Alex Example - {name.split(',')[0]}.html", f"{name} {n}")
        company = f' "{name.split(",")[0]}"'
        files.write_text(home / "Index.md", index_note(heading=name, company=company, status=f' "{status}"'))

    def move(self, answer: bool | None = None, d: bool = False, force: bool = False) -> str:
        """Run the step. `answer` is what is said to its question, and None when it must not ask."""
        err = io.StringIO()
        asked = mock.Mock(return_value=answer) if answer is not None else mock.Mock(side_effect=AssertionError("asked"))
        with mock.patch("rolecrawl.ui.confirm", asked), contextlib.redirect_stderr(err):
            init.move_earlier_drafts(self.cfg, d, force)
        return " ".join(err.getvalue().split())

    def tree(self) -> dict[str, bytes]:
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def test_yes_moves_them_and_the_log_says_where_and_until_when(self) -> None:
        out = self.move(True)
        self.assertIn("3 earlier drafts are in hidden folders called .earlier-drafts, which nothing empties.", out)
        self.assertIn("is deleted for good after 30 days", out)
        self.assertIn("Moved 2 earlier drafts to the bin", out)
        self.assertIn('Moved files of 1 earlier draft to "Earlier documents"', out)
        self.assertEqual(list(self.root.rglob(".earlier-drafts")), [])
        self.assertEqual(len(list((self.root / ".bin/Acme, Engineer").glob("*/*.html"))), 2)
        self.assertEqual(len(list((self.root / "Roles/Bolt, Engineer/Earlier documents").glob("*/*.html"))), 1)
        log = (self.root / "Roles/Acme, Engineer/Application.md").read_text(encoding="utf-8")
        self.assertIn(
            ": the files of an earlier draft are in the bin, `Job search/.bin/Acme, Engineer/2099-12-23-193500 CV and cover letter`. "
            "They go for good after 22 January 2100.",
            log,
        )
        self.assertEqual(log.count("the files of an earlier draft are in the bin"), 2)
        log = (self.root / "Roles/Bolt, Engineer/Application.md").read_text(encoding="utf-8")
        self.assertIn(
            ": files from an earlier draft are in `Job search/Roles/Bolt, Engineer/Earlier documents/2026-10-01-101500`. "
            "They are never deleted.",
            log,
        )

    def test_no_or_defaults_change_nothing(self) -> None:
        before = self.tree()
        for out in (self.move(False), self.move(d=True)):
            self.assertIn("Nothing changed.", out)
            self.assertIn("init --force from a script", out)
        self.assertEqual(self.tree(), before)

    def test_force_moves_them_without_asking_and_a_second_time_says_nothing(self) -> None:
        self.move(d=True, force=True)
        after = self.tree()
        self.assertTrue(any(name.startswith(".bin/") for name in after))
        self.assertEqual(self.move(d=True, force=True), "")
        self.assertEqual(self.tree(), after)

    def test_one_that_is_held_open_is_left_said_and_moved_next_time(self) -> None:
        with held_files(None):
            out = self.move(True)
        self.assertIn("Left an earlier draft of Acme, Engineer where it is", out)
        self.assertIn("is open in another program, so the files stayed where they were. Close it first.", out)
        self.assertIn("init again to move the rest", out)
        self.assertNotIn("Moved", out)
        self.assertEqual(list((self.root / ".bin").iterdir()), [])
        self.move(True)
        self.assertEqual(list(self.root.rglob(".earlier-drafts")), [])

    def test_a_stop_halfway_leaves_the_rest_for_the_next_time(self) -> None:
        real, calls = binned.take_in, list[Path]()

        def take_in(cfg: Any, old: Path) -> Any:
            calls.append(old)
            if len(calls) == 2:
                raise KeyboardInterrupt
            return real(cfg, old)

        with mock.patch.object(binned, "take_in", take_in), self.assertRaises(KeyboardInterrupt):
            self.move(True)
        self.assertEqual(len(binned.old_drafts(self.cfg)), 2)
        self.move(True)
        self.assertEqual(len([n for n in self.tree() if n.endswith(".html")]), 3)
        self.assertEqual(binned.old_drafts(self.cfg), [])

    def test_a_stop_at_the_second_folder_leaves_the_first_in_the_log(self) -> None:
        real, calls = binned.take_in, list[Path]()

        def take_in(cfg: Any, old: Path) -> Any:
            calls.append(old)
            if len(calls) == 2:
                raise KeyboardInterrupt
            return real(cfg, old)

        with mock.patch.object(binned, "take_in", take_in), self.assertRaises(KeyboardInterrupt):
            self.move(True)
        log = (self.root / "Roles/Acme, Engineer/Application.md").read_text(encoding="utf-8")
        self.assertIn("in the bin, `Job search/.bin/Acme, Engineer", log)

    def test_when_one_part_cannot_be_moved_it_says_what_happened_to_each(self) -> None:
        old = self.root / "Roles/Acme, Engineer/.earlier-drafts/2026-10-01-101500"
        files.write_text(old / "Alex Example - Portfolio.pdf", "yours")
        real = files.replace
        for held, moved in (("Alex Example - Portfolio.pdf", 0), ("Alex Example - Acme.html", 1)):

            def replace(src: Path, dst: Path, held: str = held) -> None:
                if src.name == held and src.parent == old:
                    raise PermissionError(13, "held", str(src))
                real(src, dst)

            with (
                self.subTest(held),
                mock.patch.object(files, "replace", replace),
                mock.patch.object(files, "held_here", return_value=True),
            ):
                out = self.move(True)
                self.assertIn(f"{held} is open in another program", out)
                self.assertTrue((old / held).exists())
                self.assertTrue((old / "Alex Example - Acme.html").exists())  # not in the bin with its days running
                self.assertEqual((old / "Alex Example - Portfolio.pdf").exists(), not moved)
                self.assertEqual("Left an earlier draft of Acme, Engineer where it is" in out, not moved)

    def test_an_archived_role_is_never_judged_by_one_of_its_name_on_the_board(self) -> None:
        shutil.copytree(self.root / "Roles/Acme, Engineer", self.root / "Archive/Acme, Engineer")
        self.move(True)
        self.assertEqual(len(list((self.root / "Archive/Acme, Engineer/Earlier documents").glob("*/*.html"))), 2)
        self.assertEqual(list(self.root.rglob(".earlier-drafts")), [])
        log = (self.root / "Roles/Acme, Engineer/Application.md").read_text(encoding="utf-8")
        self.assertEqual(log.count("earlier draft"), 2)  # its own two, and not the archived role's
        self.assertFalse((self.root / "Archive/Acme, Engineer/Application.md").exists())

    def test_a_page_of_your_own_among_them_is_never_binned(self) -> None:
        old = self.root / "Roles/Acme, Engineer/.earlier-drafts/2026-10-01-101500"
        files.write_text(old / "Alex Example - Acme short version.html", "yours")
        self.move(True)
        self.assertEqual(
            [p.name for p in (self.root / "Roles/Acme, Engineer/Earlier documents").glob("*/*")],
            ["Alex Example - Acme short version.html"],
        )

    def test_with_the_setting_at_0_it_says_that_they_stay(self) -> None:
        self.cfg["keep_binned_days"] = 0
        self.assertIn("stays there until you delete it", self.move(True))

    def test_notes_in_an_older_layout_come_first(self) -> None:
        from rolecrawl import restructure

        before = self.tree()
        with mock.patch.object(restructure, "pending", return_value=[self.root]):
            self.assertEqual(self.move(force=True), "")
        self.assertEqual(self.tree(), before)

    def test_a_log_that_cannot_be_written_stops_nothing(self) -> None:
        with mock.patch.object(draft, "log", side_effect=OSError(28, "No space left on device")):
            out = self.move(True)
        self.assertIn("The Log of Acme, Engineer does not say where they are", out)
        self.assertIn("Moved 2 earlier drafts to the bin", out)


class InstallHints(unittest.TestCase):
    """Each system is told how to install a program its own way, from one table."""

    def test_every_system_has_a_hint_for_every_program(self) -> None:
        from rolecrawl import init

        self.assertEqual(set(init.HINTS), {"linux", "darwin", "win32"})
        programs = {system: set(hints) for system, hints in init.HINTS.items()}
        self.assertEqual(programs["darwin"], programs["linux"])
        self.assertEqual(programs["win32"], programs["linux"])

    def test_the_hint_is_this_systems_and_any_other_unix_gets_linuxs(self) -> None:
        from rolecrawl import init

        for platform, system in (("linux", "linux"), ("darwin", "darwin"), ("win32", "win32"), ("freebsd14", "linux")):
            with self.subTest(platform), mock.patch.object(sys, "platform", platform):
                self.assertEqual(init.hint("poppler"), init.HINTS[system]["poppler"])
        self.assertIn("brew install poppler", init.HINTS["darwin"]["poppler"])
        self.assertNotIn("dnf", " ".join(init.HINTS["darwin"].values()) + " ".join(init.HINTS["win32"].values()))

    def test_setup_lists_only_the_programs_this_system_uses(self) -> None:
        from rolecrawl import init, render

        seen = {}
        for platform in ("linux", "darwin", "win32"):
            err = io.StringIO()
            with (
                mock.patch.object(sys, "platform", platform),
                mock.patch("shutil.which", return_value=None),
                mock.patch.object(render, "browser", side_effect=render.RenderError("none")),
                contextlib.redirect_stderr(err),
                contextlib.redirect_stdout(err),
            ):
                init.check_tools({})
            seen[platform] = err.getvalue()
        for platform, out in seen.items():
            with self.subTest(platform):
                self.assertIn("pdftotext (optional)", out)
                self.assertIn("node (optional)", out)
                self.assertNotIn("pdfinfo", out)  # the pages are counted built in
                self.assertIn(init.HINTS[platform]["browser"], out)
                self.assertIn(init.HINTS[platform]["poppler"], out)
                linux = platform == "linux"
                self.assertEqual("notify-send" in out, linux)
                self.assertEqual("systemctl" in out, linux)
                self.assertIn("Chromium or Chrome" if linux else "Chrome, Chromium or Edge", out)

    def test_setup_says_what_is_wrong_with_a_chrome_path_that_is_no_file(self) -> None:
        from rolecrawl import init

        out = io.StringIO()
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, {"CHROME_PATH": str(Path(tmp) / "gone")}),
            mock.patch("shutil.which", return_value=None),
            contextlib.redirect_stderr(out),
            contextlib.redirect_stdout(out),
        ):
            init.check_tools({})
        self.assertIn("which is not a file: point it at the browser, or unset it", out.getvalue())

    def test_setup_finds_claude_code_as_a_call_to_claude_would_and_names_what_stops_one(self) -> None:
        from rolecrawl import init, render

        def setup(platform: str, found: str | None) -> tuple[str, list[str]]:
            def which(name: str, **_: object) -> str | None:  # only the file there, by its own name
                return str(Path(tempfile.gettempdir(), name)) if name == found else None

            out = io.StringIO()
            with (
                mock.patch.object(sys, "platform", platform),
                mock.patch("shutil.which", side_effect=which),
                mock.patch.object(render, "browser", return_value="/usr/bin/chromium"),
                contextlib.redirect_stderr(out),
                contextlib.redirect_stdout(out),
            ):
                problems = init.check_tools({})
            return out.getvalue(), problems

        # An npm install on Windows gives claude.cmd, which a call to Claude refuses: setup says so, and why.
        out, problems = setup("win32", "claude.cmd")
        self.assertIn("Claude Code", problems)
        self.assertIn("irm https://claude.ai/install.ps1 | iex", out)
        out, problems = setup("linux", None)
        self.assertIn("Claude Code", problems)
        self.assertIn(
            "Claude Code (the `claude` command) is missing where rolecrawl runs. Install it, or set "
            'ai_provider = "anthropic" in config.toml, which is paid by use.',
            out,
        )
        for platform, found in (("win32", "claude.exe"), ("linux", "claude")):
            with self.subTest(platform):
                out, problems = setup(platform, found)
                self.assertNotIn("Claude Code", problems)
                self.assertIn("Claude Code (claude)", out)


class SavedKeyOnClaudeCode(unittest.TestCase):
    """Setup says in one line when an API key is set that the claude-code backend leaves unused."""

    FAKE_KEY = "fake-key-0000-never-shown"

    def setup(self, backend: str, saved: str = "", exported: dict[str, str] | None = None, **more: str) -> str:
        from rolecrawl import init, render

        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            if saved:
                files.write_text(Path(tmp, "env"), saved)
            clean = {k: v for k, v in os.environ.items() if k not in files.ENV_NAMES}
            with (
                mock.patch.dict(os.environ, clean | {"ROLECRAWL_HOME": tmp} | (exported or {}), clear=True),
                mock.patch("shutil.which", return_value="/usr/bin/claude"),
                mock.patch.object(render, "browser", return_value="/usr/bin/chromium"),
                mock.patch.object(ai_program, "find", return_value="/usr/bin/claude"),
                contextlib.redirect_stderr(out),
                contextlib.redirect_stdout(out),
            ):
                files.load_env(files.env_file())
                init.check_tools({"claude_backend": backend} | more)
        return out.getvalue()

    def test_setup_looks_for_each_ai_the_settings_name_and_for_no_other(self) -> None:
        self.assertNotIn("ANTHROPIC_API_KEY", self.setup("claude-code"))
        out = self.setup("api")
        self.assertNotIn("Claude Code", out)
        self.assertIn("ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN", out)
        self.assertIn("https://platform.claude.com/keys/api-keys", out)
        both = self.setup("claude-code", draft_provider="anthropic")
        self.assertIn("Claude Code (claude)", both)
        self.assertEqual(both.count("ANTHROPIC_API_KEY or"), 1)

    def test_a_key_saved_on_claude_code_is_named_once_with_how_to_use_it_and_no_value(self) -> None:

        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            with self.subTest(name):
                out = self.setup("claude-code", f"{name}={self.FAKE_KEY}\n")
                self.assertEqual(out.count(ai_claude_code.KEY_UNUSED), 1)
                self.assertNotIn(self.FAKE_KEY, out)

    def test_a_key_exported_on_claude_code_is_named_once_too(self) -> None:

        out = self.setup("claude-code", exported={"ANTHROPIC_API_KEY": self.FAKE_KEY})
        self.assertEqual(out.count(ai_claude_code.KEY_UNUSED), 1)
        self.assertNotIn(self.FAKE_KEY, out)

    def test_on_the_api_a_bearer_token_alone_passes_the_check_as_the_client_takes_it(self) -> None:
        out = self.setup("api", exported={"ANTHROPIC_AUTH_TOKEN": self.FAKE_KEY})
        self.assertIn("ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN", out)
        self.assertNotIn("put ANTHROPIC_API_KEY", out)  # the fix is shown only when neither is set
        self.assertNotIn(self.FAKE_KEY, out)
        self.assertIn("put ANTHROPIC_API_KEY", self.setup("api"))

    def test_nothing_is_said_on_the_api_or_with_no_key_set(self) -> None:

        for backend, saved in (("api", f"ANTHROPIC_API_KEY={self.FAKE_KEY}\n"), ("claude-code", "")):
            with self.subTest(backend):
                out = self.setup(backend, saved)
                self.assertNotIn(ai_claude_code.KEY_UNUSED, out)
                self.assertNotIn(self.FAKE_KEY, out)
