"""Tests for settings.py: reading, checking and upgrading config.toml."""

from __future__ import annotations

import dataclasses
import json
import os
import re
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import files, saved_files, settings, settings_file

from .support import CFG, TEST_CONFIG, TOP, made_up_ai, own_state_folder

CFG_RAW = files.read_toml(TEST_CONFIG)


def mistake(pattern: str) -> str:
    """What Python's re says is wrong with `pattern`, which differs from one Python version to the next."""
    try:
        re.compile(pattern, re.I)
    except re.error as e:
        return str(e)
    raise AssertionError(f"{pattern!r} compiles")


# Each setting and value with the problems settings._check found on the code as it was before it was
# split by kind, each without the setting's help, which follows every problem in brackets.
CHECKS: list[tuple[str, Any, list[str]]] = [
    ("applicant_name", "Ada Lovelace", []),
    ("applicant_name", 3, ["applicant_name: should be text in quotes, not 3"]),
    ("applicant_name", "  ", ["applicant_name: is empty"]),
    ("applicant_name", "<your name>", []),
    ("first_name", "", []),
    ("vault", ["x"], ["vault: should be text in quotes, not ['x']"]),
    ("vault", "", ["vault: is empty"]),
    ("master_cv", "[path]", ["master_cv: still has the example's placeholder '[path]'"]),
    ("salary_floor", 60000, []),
    ("salary_floor", True, ["salary_floor: should be a whole number without quotes, not True"]),
    ("salary_floor", 1.5, ["salary_floor: should be a whole number without quotes, not 1.5"]),
    ("salary_floor", -1, ["salary_floor: must be 0 or more"]),
    ("salary_floor", "60k", ["salary_floor: should be a whole number without quotes, not '60k'"]),
    ("tracker_min_fit", "Medium", []),
    ("tracker_min_fit", "medium", ["tracker_min_fit: 'medium' is not an option; did you mean 'Medium'?"]),
    ("tracker_min_fit", "zzz", ["tracker_min_fit: 'zzz' is not an option; use one of: 'High', 'Medium'"]),
    ("claude_backend", 7, ["claude_backend: 7 is not an option; use one of: 'claude-code', 'api'"]),
    ("work_setup", ["remote"], []),
    ("work_setup", "remote", ['work_setup: should be a list of text in square brackets, such as ["one", "two"]']),
    ("work_setup", [], ["work_setup: needs at least one entry"]),
    ("work_setup", [" "], ["work_setup: needs at least one entry"]),
    (
        "work_setup",
        ["remote", "moon", "mars"],
        ["work_setup: 'moon', 'mars' is not an option; use any of: remote, hybrid, on-site"],
    ),
    ("locations_ok", "Leeds", ['locations_ok: should be a list of text in square brackets, such as ["one", "two"]']),
    (
        "locations_ok",
        ["Leeds", 4],
        ['locations_ok: should be a list of text in square brackets, such as ["one", "two"]'],
    ),
    ("locations_ok", ["<a place>", "Leeds"], []),
    ("job_titles", "frontend", []),
    ("job_titles", [], ["job_titles: needs at least one entry"]),
    ("job_titles", ["", " "], ["job_titles: needs at least one entry"]),
    (
        "job_titles",
        ["re:(unclosed", "re:.*", "<title>", "react"],
        [
            "job_titles: the entry 're:(unclosed' is not a valid pattern: " + mistake("(?:(unclosed)"),
            "job_titles: the entry 're:.*' matches everything",
        ],
    ),
    ("title_exclude", [], []),
    ("title_exclude", ["x", "re:a|"], ["title_exclude: the entry 're:a|' matches everything"]),
    ("accent", "#1F5673", []),
    ("accent", "#abc", []),
    ("accent", "", []),
    (
        "accent",
        "teal",
        ["accent: 'teal' should be a # and six digits or letters from A to F, in quotes, such as '#1F5673'"],
    ),
    ("accent", 5, ["accent: 5 should be a # and six digits or letters from A to F, in quotes, such as '#1F5673'"]),
    ("text_size", 11, []),
    ("text_size", 10.5, []),
    ("text_size", 9, ["text_size: 9 should be one of 10, 10.5, 11, 11.5, 12, without quotes"]),
    ("text_size", "11", ["text_size: '11' should be one of 10, 10.5, 11, 11.5, 12, without quotes"]),
    ("text_size", True, ["text_size: True should be one of 10, 10.5, 11, 11.5, 12, without quotes"]),
    ("letter_parts", [], []),
    ("letter_parts", ["dates"], ["letter_parts: 'dates' is not an option; use any of: date, company, subject"]),
    ("run_times", ["07:00", "23:59"], []),
    ("run_times", [], ['run_times: should be a list of times, such as ["07:00"]']),
    ("run_times", "07:00", ['run_times: should be a list of times, such as ["07:00"]']),
    (
        "run_times",
        ["7am", 7, "24:00"],
        [
            "run_times: '7am' should be a 24-hour time like '07:00'",
            "run_times: 7 should be a 24-hour time like '07:00'",
            "run_times: '24:00' should be a 24-hour time like '07:00'",
        ],
    ),
    ("run_days", "daily", []),
    ("run_days", "weekdays", []),
    ("run_days", "weekends", ["run_days: 'weekends' should be 'daily', 'weekdays' or a list of days"]),
    ("run_days", [], ["run_days: [] should be 'daily', 'weekdays' or a list of days"]),
    (
        "run_days",
        ["mon", "Tuesday", "xyz", 3],
        [
            "run_days: 'xyz' is not a day: use Mon, Tue, Wed, Thu, Fri, Sat, Sun",
            "run_days: 3 is not a day: use Mon, Tue, Wed, Thu, Fri, Sat, Sun",
        ],
    ),
    ("claim_rules", {}, ["claim_rules: should be a list of rules"]),
    ("claim_rules", [], []),
    ("claim_rules", ["text"], ["claim_rules: rule 1 should be a table with a pattern or words, and a message"]),
    ("claim_rules", [{"pattern": "x", "message": "m"}], []),
    ("claim_rules", [{"pattern": "x"}], ["claim_rules: rule 1 has no message"]),
    ("claim_rules", [{"message": "m"}], ["claim_rules: rule 1 needs either a pattern or words, not both or neither"]),
    (
        "claim_rules",
        [{"pattern": "x", "words": ["y"], "message": "m"}],
        ["claim_rules: rule 1 needs either a pattern or words, not both or neither"],
    ),
    (
        "claim_rules",
        [{"pattern": 3, "message": ["m"], "unless": 1, "words": [2]}],
        [
            "claim_rules: rule 1 needs either a pattern or words, not both or neither",
            "claim_rules: rule 1: pattern, unless, message, words should be text (words: a list of text)",
        ],
    ),
    (
        "claim_rules",
        [{"pattern": "(", "message": "m", "unless": "lead("}],
        [
            "claim_rules: rule 1's pattern has a mistake: " + mistake("("),
            "claim_rules: rule 1's unless pattern has a mistake: " + mistake("lead("),
        ],
    ),
    (
        "claim_rules",
        [{"words": ["re:("], "message": "m"}],
        ["claim_rules: rule 1's pattern has a mistake: " + mistake("(?:()")],
    ),
    (
        "claim_rules",
        [{"pattern": "x", "message": "m", "level": "error", "in": "Letter", "colour": 1, "zz": 2}],
        [
            "claim_rules: rule 1's level should be 'fail' or 'warn'",
            "claim_rules: rule 1's 'in' should be 'CV' or 'Cover letter'",
            "claim_rules: rule 1 has unknown fields: colour, zz",
        ],
    ),
    (
        "doc_bans",
        [
            {
                "words": "synergy",
                "message": "m",
                "level": "warn",
                "in": "Cover letter",
                "skip_if_gap": True,
                "unless": "a",
            }
        ],
        [],
    ),
    ("watchlist", [{"name": "Acme", "careers_url": "https://a"}], []),
    ("watchlist", {}, ["watchlist: should be a list"]),
    (
        "watchlist",
        ["x", {"name": "A", "url": "https://a"}, {"careers_url": "https://b"}],
        [
            "watchlist: entry 1 needs a name and a careers_url starting with http",
            "watchlist: entry 2 needs a name and a careers_url starting with http",
            "watchlist: entry 3 needs a name and a careers_url starting with http",
        ],
    ),
    ("watchlist", [{"name": "Bolt", "careers_url": "https://www.linkedin.com/company/bolt"}], []),  # a warning
    ("watchlist", [{"name": "Acme", "careers_url": "http://["}], []),
    ("manual_check", [{"name": "Bolt", "url": "https://www.linkedin.com/company/bolt/jobs"}], []),  # you open it
    (
        "manual_check",
        [{"name": "A", "url": "https://a"}, {"name": "B", "url": "ftp://b"}, {"name": "C", "careers_url": "https://c"}],
        [
            "manual_check: entry 2 needs a name and a url starting with http",
            "manual_check: entry 3 needs a name and a url starting with http",
        ],
    ),
    ("fx_to_usd", {"GBP": 1.27, "_note": "x"}, []),
    ("fx_to_usd", [], ["fx_to_usd: should be a table, such as { GBP = 1.27 }"]),
    (
        "fx_to_usd",
        {"XYZ": 1, "EUR": 0, "GBP": True, "JPY": "1"},
        [
            "fx_to_usd: 'XYZ' is an unknown currency: use one of GBP, EUR, USD, CAD, AUD, NZD, CHF, SEK, NOK, DKK, PLN, INR, SGD",
            "fx_to_usd: the rate for EUR should be a positive number",
            "fx_to_usd: the rate for GBP should be a positive number",
            "fx_to_usd: 'JPY' is an unknown currency: use one of GBP, EUR, USD, CAD, AUD, NZD, CHF, SEK, NOK, DKK, PLN, INR, SGD",
        ],
    ),
    (
        "fx_to_usd",
        {"EUR": 1.1, "XYZ": -1},
        [
            "fx_to_usd: 'XYZ' is an unknown currency: use one of GBP, EUR, USD, CAD, AUD, NZD, CHF, SEK, NOK, DKK, PLN, INR, SGD"
        ],
    ),
]


class SettingsAboutTheAI(unittest.TestCase):
    """What the settings about the AI can get wrong together, which a check of each one alone cannot see."""

    def test_a_model_left_behind_by_another_ai_is_named_with_both_ways_out(self) -> None:
        with made_up_ai():
            self.assertEqual(
                settings.ai_problems({"ai_provider": "robin", "review_model": "sonnet"}),
                [
                    (
                        'review_model: "sonnet" is a model of Claude, but ai_provider is "robin". Remove the '
                        "review_model line to use rolecrawl's choice for Robin (robin-2), or name a model it has"
                    )
                ],
            )
            (said,) = settings.ai_problems({"draft_provider": "robin", "draft_model": "claude-opus-5-6"})
            self.assertIn("draft_model", said)
            self.assertIn('draft_provider is "robin"', said)

    def test_a_model_nobody_can_place_and_a_setup_from_before_are_left_alone(self) -> None:
        with made_up_ai():
            for fine in (
                {"ai_provider": "robin", "review_model": "house-blend-7"},  # no AI here has such names
                {"ai_provider": "robin", "review_model": "Robin-3"},
                {"claude_backend": "api", "review_model": "robin-3"},  # through a gateway, say: it loaded until now
                {"review_model": "robin-3"},
                {"ai_provider": "anthropic", "review_model": "claude-opus-5-6", "draft_model": "opus"},
                {"ai_provider": "robin", "review_model": "robin-3", "research_provider": "claude-code"},
            ):
                with self.subTest(fine):
                    self.assertEqual(settings.ai_problems(fine), [])
        with made_up_ai(models_start=(), own_server=True, url="http://localhost:8080"):  # a server can have any model
            self.assertEqual(settings.ai_problems({"ai_provider": "robin", "review_model": "sonnet"}), [])

    def test_an_ai_with_no_model_of_rolecrawls_choice_needs_one_named(self) -> None:
        with made_up_ai(pick=""):
            (said,) = settings.ai_problems({"ai_provider": "robin"})
            self.assertIn("review_model: missing", said)
            self.assertEqual(settings.ai_problems({"ai_provider": "robin", "review_model": "robin-3"}), [])

    def test_an_address_that_no_ai_would_use_stops_before_anything_goes_elsewhere(self) -> None:
        (said,) = settings.ai_problems({"ai_url": "http://localhost:8080/v1"})
        self.assertIn("no AI in use here takes an address", said)
        with made_up_ai(own_server=True):
            (said,) = settings.ai_problems({"ai_provider": "robin"})
            self.assertIn('ai_url: missing. "robin" needs the address', said)
            self.assertEqual(settings.ai_problems({"ai_provider": "robin", "ai_url": "http://localhost:8080/v1"}), [])
        for host, clear in (
            ("localhost", False), ("127.0.0.1", False), ("[::1]", False), ("192.168.1.9", False), ("100.90.1.2", False),
            ("ollama", False), ("box.local", False), ("box.lan", False), ("ai.example.com", True), ("8.8.8.8", True), ("[2606:4700::1]", True),
        ):  # fmt: skip
            with self.subTest(host):
                said = " ".join(settings.ai_problems({"ai_url": f"http://{host}:8080/v1"}))
                self.assertEqual("unencrypted" in said, clear)
                self.assertNotIn("unencrypted", " ".join(settings.ai_problems({"ai_url": f"https://{host}/v1"})))
        wrong = settings.problems(CFG_RAW | {"ai_url": "localhost:8080"})
        self.assertTrue(any("ai_url" in p and "starting with http:// or https://" in p for p in wrong), wrong)

    def test_an_ai_that_cannot_search_is_refused_for_research_and_fine_for_the_rest(self) -> None:
        with made_up_ai(web=False):
            (said,) = settings.ai_problems({"research_provider": "robin"})
            self.assertIn("research_provider: Robin does no research on the web here", said)
            self.assertEqual(settings.ai_problems({"ai_provider": "robin"}), [])


class SettingChecks(unittest.TestCase):
    """The problems found in one setting's value, for every kind of setting, word for word."""

    maxDiff = None

    def test_each_kind_of_setting_finds_the_same_problems_in_the_same_order(self) -> None:
        for name, value, expected in CHECKS:
            with self.subTest(name=name, value=value):
                found = settings._check(name, value, settings.SETTINGS[name])
                about = f" ({settings.SETTINGS[name].help})"
                self.assertTrue(all(p.endswith(about) for p in found), found)
                self.assertEqual([p.removesuffix(about) for p in found], expected)

    def test_every_kind_of_setting_is_checked_by_these_cases(self) -> None:
        kinds = {settings.SETTINGS[name].kind for name, _, _ in CHECKS}
        self.assertEqual(kinds, {s.kind for s in settings.SETTINGS.values()})

    def test_a_kind_with_no_checks_finds_nothing(self) -> None:
        s = settings.SETTINGS["salary_floor"]
        self.assertEqual(settings._check("x", object(), dataclasses.replace(s, kind="unknown")), [])


class Settings(unittest.TestCase):
    def test_word_lists_read_like_plain_words(self) -> None:
        from rolecrawl.settings import words_regex

        def hit(entry: str, text: str) -> bool:
            p = words_regex([entry])
            return bool(p and p.search(text))

        self.assertTrue(hit("front end", "Senior Front-End Engineer"))
        self.assertTrue(hit("front end", "Frontend Developer"))
        self.assertFalse(hit("java", "JavaScript Developer"))  # whole words only
        self.assertFalse(hit("rust", "Trust & Safety"))
        self.assertTrue(hit("next.js", "NextJS"))
        self.assertTrue(hit("engineer*", "Engineering"))
        self.assertTrue(hit("c++", "C++ developer"))
        self.assertFalse(hit(".net", "network"))
        self.assertTrue(hit("accessibility or wcag", "WCAG 2.2"))
        self.assertTrue(hit("re:\\bgo\\b", "Go developer"))
        self.assertIsNone(words_regex([]))

    def test_mistakes_are_named_not_ignored(self) -> None:
        from rolecrawl import settings

        good = files.read_toml(TEST_CONFIG)
        self.assertEqual(settings.problems(good), [])
        cases: list[tuple[str, Callable[[dict[str, Any]], object], str]] = [
            ("salary_flor", lambda c: c.update(salary_flor=1), "did you mean 'salary_floor'"),
            ("salary_floor", lambda c: c.update(salary_floor="60k"), "whole number"),
            ("job_titles", lambda c: c.update(job_titles=[]), "at least one"),
            ("title_exclude", lambda c: c.update(title_exclude=["re:(unclosed"]), "is not a valid pattern"),
            ("advert_must_mention", lambda c: c.update(advert_must_mention=["re:.*"]), "matches everything"),
            ("tracker_min_fit", lambda c: c.update(tracker_min_fit="medium"), "did you mean 'Medium'"),
            ("run_times", lambda c: c.update(run_times=["7am"]), "24-hour"),
            ("claim_rules", lambda c: c.update(claim_rules=[{"pattern": "x"}]), "no message"),
            ("evidence_file", lambda c: c.pop("evidence_file"), "missing"),
            (
                "claim_rules",
                lambda c: c.update(claim_rules=[{"pattern": "x", "message": "m", "unless": "lead("}]),
                "unless pattern",
            ),
        ]
        for key_name, change, words in cases:
            with self.subTest(key_name):
                c = json.loads(json.dumps(good))
                change(c)
                found = [p for p in settings.problems(c) if p.startswith(key_name)]
                self.assertTrue(found and words in found[0], settings.problems(c))
        with self.assertRaises(SystemExit):
            settings.load(good | {"title_exclud": []})

    def test_upgrade_stops_when_roles_live_in_a_folder_not_called_roles(self) -> None:
        from rolecrawl import settings

        with self.assertRaises(settings.ConfigError) as stop:
            settings.upgrade({"roles_folder": "Work/Jobs", "runs_folder": "Work/Runs"})
        self.assertIn("Rename that folder to 'Work/Roles'", str(stop.exception))

    def test_a_plain_string_word_list_is_one_entry(self) -> None:
        from rolecrawl.settings import each_regex

        self.assertEqual(len(each_regex("storybook")), 1)  # not s, t, o, r, ...

    def test_wrong_types_in_a_rule_are_listed_not_crashed_on(self) -> None:
        from rolecrawl import settings

        good = files.read_toml(TEST_CONFIG)
        for rule in ({"pattern": ["foo"], "message": "x"}, {"words": 5, "message": "x"}):
            with self.subTest(rule):
                found = [p for p in settings.problems(good | {"claim_rules": [rule]}) if p.startswith("claim_rules")]
                self.assertTrue(found and "should be text" in found[0], found)

    def test_tracker_at_the_top_of_the_vault_has_no_leading_slash(self) -> None:
        from rolecrawl import settings

        new, _ = settings.upgrade({"roles_folder": "Roles", "runs_folder": "Runs"})
        good = files.read_toml(TEST_CONFIG)
        c = settings.load(good | {"tracker_folder": new["tracker_folder"], "vault": "/v"})
        self.assertEqual((new["tracker_folder"], c["roles_folder"]), ("", "Roles"))
        self.assertEqual((c["tracker_dir"], c["roles_dir"]), (Path("/v"), Path("/v/Roles")))

    def test_old_config_upgrades_without_changing_the_search(self) -> None:
        from rolecrawl import settings

        old = {
            "title_include": "front[- ]?end|react",
            "title_exclude": "junior",
            "salary_floor_gbp": 60000,
            "roles_folder": "Work/Jobs/Roles",
            "runs_folder": "Work/Jobs/Runs",
            "career_dir": "~/Career",
            "applications_folder": "Applications",
            "master_cv": "Profile/CV.html",
            "fx_to_gbp": {"USD": 0.79},
        }
        new, notes = settings.upgrade(old)
        self.assertEqual(new["job_titles"], ["re:front[- ]?end|react"])
        self.assertEqual(new["title_exclude"], ["re:junior"])
        self.assertEqual(new["salary_floor"], 60000)
        self.assertEqual(new["tracker_folder"], "Work/Jobs")
        self.assertEqual(new["documents_dir"], "~/Career/Applications")
        self.assertEqual(new["master_cv"], "~/Career/Profile/CV.html")
        self.assertNotIn("fx_to_gbp", new)
        self.assertFalse(settings.OLD & set(new))
        self.assertTrue(notes)
        # Nothing the file never had is made up for you: init asks for it, or its default applies.
        self.assertFalse({"search_terms", "boost_keywords", "field", "outside_field"} & set(new))

    def test_an_old_file_with_one_folder_name_of_a_pair_ends_with_none_of_them(self) -> None:
        for old, kept, said in (
            ({"runs_folder": "Diary"}, {}, "run notes now go in"),
            ({"runs_folder": "Old/Runs", "tracker_folder": "Jobs"}, {"tracker_folder": "Jobs"}, "'Jobs/Runs'"),
            ({"applications_folder": "~/Letters"}, {"documents_dir": "~/Letters"}, "documents_dir ('~/Letters')"),
            ({"applications_folder": "Letters"}, {}, "set documents_dir"),
            ({"applications_folder": "Letters", "documents_dir": "~/D"}, {"documents_dir": "~/D"}, "documents_dir"),
        ):
            with self.subTest(old):
                new, notes = settings.upgrade(old)
                self.assertEqual(new, kept)
                self.assertIn(said, notes[0])

    def test_a_lone_runs_folder_never_moves_the_tracker_away_from_your_roles(self) -> None:
        for folders, runs, kept, used in (
            (("Work/Jobs/Roles",), "Work/Jobs/Runs", "Work/Jobs", "Work/Jobs"),
            (("Job Scout/Roles",), "Diary/Runs", None, "Job Scout"),
            (("Job Scout/Roles", "Diary/Roles"), "Diary/Runs", None, "Job Scout"),
            (("Job search/Roles", "Diary/Roles"), "Diary/Runs", None, "Job search"),
            (("Diary/Runs",), "Diary/Runs", None, "Job search"),
        ):
            with self.subTest(folders), tempfile.TemporaryDirectory() as vault:
                for folder in folders:
                    (Path(vault) / folder).mkdir(parents=True)
                new, notes = settings.upgrade({"vault": vault, "runs_folder": runs})
                self.assertEqual(new.get("tracker_folder"), kept)
                self.assertIn(f"'{used}", notes[0])
                self.assertEqual(
                    settings.keep_old_tracker(new).get("tracker_folder", settings.SETTINGS["tracker_folder"].default),
                    used,
                )

    def test_a_lone_runs_folder_stops_when_the_vault_is_not_there(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = str(Path(tmp) / "Notes")
            with self.assertRaisesRegex(settings.ConfigError, "Notes, which is not there"):
                settings.upgrade({"vault": vault, "runs_folder": "Diary/Runs"})
            new, _ = settings.upgrade({"vault": vault, "runs_folder": "Diary/Runs", "tracker_folder": "Jobs"})
            self.assertEqual(new["tracker_folder"], "Jobs")

    def test_an_old_folder_name_that_is_not_text_stops_and_says_what_to_do(self) -> None:
        for name in ("roles_folder", "runs_folder", "career_dir", "applications_folder"):
            with (
                self.subTest(name),
                self.assertRaisesRegex(settings.ConfigError, f"{name} in your config must be text"),
            ):
                settings.upgrade({name: 3})

    def test_employment_types_names_the_choices_and_needs_a_kind_of_contract(self) -> None:
        self.assertEqual(settings.SETTINGS["employment_types"].default, ["permanent"])
        for value, said in (
            (["temp"], "use any of: permanent, fixed-term, contract, part-time, internship"),
            ([], "needs at least one entry"),
            (["part-time"], "Add the kind of contract too"),
        ):
            with self.subTest(value):
                self.assertIn(said, "".join(settings.problems(CFG_RAW | {"employment_types": value})))
        self.assertEqual(settings.problems(CFG_RAW | {"employment_types": ["contract", "part-time"]}), [])

    @staticmethod
    def against(accepted: list[str], **mine: Any) -> list[tuple[str, str, bool]]:
        return [(o.entry, o.kind, o.how == "remove") for o in settings.overlaps({"employment_types": accepted} | mine)]

    def test_an_entry_against_employment_you_accept_is_found_and_no_other(self) -> None:
        words = ["contract*", "Contractors", "part time", "interns", "temp", "fixed-term contract", "contract manager",
                 "smart contract", "internal", "lead", "re:\\bcontract|lead", "re:\\bintern\\b"]  # fmt: skip
        self.assertEqual(self.against([], title_exclude=words), [])
        for kind, found in (
            ("contract", [("contract*", True), ("Contractors", True), ("re:\\bcontract|lead", False)]),
            ("internship", [("interns", True), ("re:\\bintern\\b", False)]),
            ("fixed-term", [("temp", True), ("fixed-term contract", True)]),
            ("part-time", [("part time", True)]),
            ("permanent", []),
        ):
            with self.subTest(kind):
                got = self.against([kind], title_exclude=words, core_title_exclude=["lead"])
                self.assertEqual(got, [(entry, kind, removable) for entry, removable in found])

    def test_an_entry_in_never_goes_only_when_nothing_else_is_left_of_it(self) -> None:
        for entry, removable in (
            ("contract or freelance work", True),
            ("contract, freelance or part-time roles", True),
            ("contract work of any kind", True),
            ("no contract work", True),
            ("contractors and freelancers", True),
            ("gambling or contract roles", False),
            ("contract work in defence", False),
        ):
            with self.subTest(entry):
                self.assertEqual(self.against(["contract"], never=[entry, "defence"]), [(entry, "contract", removable)])

    def test_words_in_employment_that_rule_out_a_kind_you_accept_are_named(self) -> None:
        old, example = settings.OLD_EMPLOYMENT
        for accepted, words, found in (
            (["permanent"], old, []),
            (["permanent"], example, []),
            (["permanent", "contract"], old, [(old, "contract", True)]),
            (["permanent", "contract"], example, [(example, "contract", True)]),
            (["permanent", "contract"], "permanent only", [("permanent only", "contract", False)]),
            (
                ["permanent"],
                "contract only",
                [("contract only", "permanent", False), ("contract only", "contract", False)],
            ),
            (["permanent"], "permanent or contract", [("permanent or contract", "contract", False)]),
            (["permanent"], "perm", []),
            (["permanent"], "no contract or freelance", []),
            (["contract"], "no freelance", [("no freelance", "contract", False)]),
            (["permanent", "part-time"], "full-time only", [("full-time only", "part-time", False)]),
            (["permanent", "contract"], "full-time only", []),
            (["contract"], "at least 6 months", []),
            (["permanent", "contract"], "permanent or contract only", []),
            (["permanent", "contract"], "no part-time; permanent or contract", []),
        ):
            with self.subTest(words, accepted=accepted):
                self.assertEqual(self.against(accepted, employment=words), found)

    def test_a_file_without_employment_types_is_named_only_when_its_words_accept_another_kind(self) -> None:
        for words, found in (
            ("permanent or contract", [("contract", "unset")]),
            ("contract only", [("contract", "unset")]),
            ("at least 30 hours a week", []),
            ("permanent, no contract work", []),
            (settings.OLD_EMPLOYMENT[1], []),
        ):
            with self.subTest(words):
                raw = {k: v for k, v in CFG_RAW.items() if k != "employment_types"} | {"employment": words}
                for c in (raw, settings.load(raw)):
                    self.assertEqual([(o.kind, o.how) for o in settings.overlaps(c)], found)

    def test_each_message_says_what_init_will_do_and_no_more(self) -> None:
        said = {}
        settled: dict[str, dict[str, Any]] = {
            "remove": {"employment_types": ["contract"], "title_exclude": ["contract*"]},
            "edit": {"employment_types": ["contract"], "title_exclude": ["re:contract"]},
            "unlisted": {"employment_types": ["permanent"], "employment": "permanent or contract"},
            "unset": {"employment": "permanent or contract"},
        }
        for how, c in settled.items():
            (o,) = settings.overlaps(c)
            self.assertEqual(o.how, how)
            said[how] = f"{settings_file.overlap_text(o)} {settings_file.overlap_hint(o)}"
        self.assertIn("init, which offers to", said["remove"])
        self.assertNotIn("init", said["edit"])
        self.assertNotIn("init", said["unlisted"])
        self.assertIn("add contract to employment_types", said["unlisted"])
        self.assertIn("init, which asks for it", said["unset"])

    def test_a_command_says_it_once_and_a_log_never_quotes_the_entry(self) -> None:
        cfg = CFG | {"employment_types": ["contract"], "title_exclude": ["contract*"], "employment": ""}
        cfg |= {"core_title_exclude": [], "never": []}
        with (
            mock.patch.object(settings_file, "_said_overlaps", set()),
            self.assertLogs("rolecrawl.settings_file") as logs,
        ):
            settings_file.say_overlaps(cfg)
            settings_file.say_overlaps(cfg)
        self.assertEqual(len(logs.output), 1)
        self.assertIn("title_exclude and employment_types disagree", logs.output[0])
        self.assertNotIn("contract*", logs.output[0])
        with (
            mock.patch.object(settings_file, "_said_overlaps", set()),
            mock.patch("sys.stderr.isatty", return_value=True, create=True),
            mock.patch("rolecrawl.ui.warn") as said,
        ):
            settings_file.say_overlaps(cfg)
        self.assertIn('title_exclude has "contract*"', said.call_args.args[0])

    def test_a_watchlist_page_on_a_site_never_read_is_named_once_and_stops_nothing(self) -> None:
        pages = (
            "https://acme.com/careers",
            "https://uk.linkedin.com/company/bolt/jobs",
            "https://notlinkedin.com/jobs",
        )
        cfg = CFG_RAW | {"watchlist": [{"name": f"Firm {n}", "careers_url": u} for n, u in enumerate(pages, 1)]}
        self.assertEqual(settings.problems(cfg), [])
        (said,) = settings.corrections(cfg)
        self.assertIn("watchlist: entry 2 (Firm 2) is skipped", said)
        with (
            mock.patch.object(settings_file, "_said_corrections", set()),
            self.assertLogs("rolecrawl.settings_file") as logs,
        ):
            settings_file.say_corrections(cfg)
            settings_file.say_corrections(cfg)
        self.assertEqual(len(logs.output), 1)
        self.assertIn("watchlist: entry 2 is skipped", logs.output[0])
        self.assertNotIn("Firm", logs.output[0])  # a log never quotes an entry

    def test_a_config_from_before_ai_provider_loads_without_a_word(self) -> None:
        before = {k: v for k, v in CFG_RAW.items() if k not in ("claude_backend", "review_model")}
        for older in ({}, {"claude_backend": "api"}, {"claude_backend": "api", "review_model": "sonnet"}):
            with (
                self.subTest(older),
                mock.patch("rolecrawl.ui.warn") as said,
                self.assertNoLogs("rolecrawl", "WARNING"),
            ):
                cfg = settings.load(before | older)
                settings_file.say_corrections(cfg)
                said.assert_not_called()

    def test_both_settings_for_the_ai_give_one_warning_and_only_when_they_differ(self) -> None:
        for older, warned in (("claude-code", True), ("api", False), ("", False)):
            cfg = CFG_RAW | {"ai_provider": "anthropic", "claude_backend": older}
            with self.subTest(older):
                self.assertEqual(settings.problems(cfg), [])
                only = 'claude_backend: not used, as ai_provider is "anthropic". Remove the claude_backend line'
                self.assertEqual(settings.corrections(cfg), [only] if warned else [])

    def test_one_run_day_is_asked_about_once_at_a_terminal_and_never_changed(self) -> None:
        one = CFG_RAW | {"run_days": ["Mon"]}
        own_state_folder(self)
        with mock.patch("rolecrawl.ui.warn") as said, mock.patch("sys.stderr.isatty", create=True) as tty:
            tty.return_value = False  # a scheduled run: it is no one to ask, and leaves the question for a person
            settings_file.say_one_day(one)
            said.assert_not_called()
            tty.return_value = True
            for several in ("daily", "weekdays", ["Mon", "Thu"], ["Monday"]):  # "Monday" was written by hand
                settings_file.say_one_day(CFG_RAW | {"run_days": several})
            said.assert_not_called()
            settings_file.say_one_day(one)
            settings_file.say_one_day(one)
        said.assert_called_once()
        self.assertIn("Runs start on Mon only", said.call_args.args[0])
        self.assertIn('run_days = "weekdays"', said.call_args.args[1])
        self.assertEqual(one["run_days"], ["Mon"])

    def test_a_watcher_with_no_window_leaves_the_notice_of_one_run_day_for_a_person(self) -> None:
        own_state_folder(self)
        nowhere = mock.Mock(**{"isatty.return_value": True})  # what Windows says of NUL, where pythonw.exe writes
        nowhere.name = os.devnull
        with mock.patch("rolecrawl.ui.warn") as said:
            with mock.patch("sys.stderr", nowhere):
                settings_file.say_one_day(CFG_RAW | {"run_days": ["Mon"]})
            said.assert_not_called()
            with mock.patch("sys.stderr.isatty", return_value=True, create=True):
                settings_file.say_one_day(CFG_RAW | {"run_days": ["Mon"]})
        said.assert_called_once()

    def test_the_notice_of_one_run_day_names_a_command_that_works_where_it_is_read(self) -> None:
        for here, command, other in (
            (True, "docker compose restart rolecrawl", "schedule"),
            (False, "schedule", "docker"),
        ):
            own_state_folder(self)
            with (
                self.subTest(in_the_container=here),
                mock.patch("rolecrawl.systems.in_image", return_value=here),
                mock.patch("sys.stderr.isatty", return_value=True, create=True),
                mock.patch("rolecrawl.ui.warn") as said,
            ):
                settings_file.say_one_day(CFG_RAW | {"run_days": ["Mon"]})
                self.assertIn(command, said.call_args.args[1])
                self.assertNotIn(other, said.call_args.args[1])

    def test_a_folder_that_cannot_be_written_to_never_makes_the_question_come_back(self) -> None:
        own_state_folder(self)
        with (
            mock.patch.object(saved_files, "save_state", side_effect=PermissionError),
            mock.patch("sys.stderr.isatty", return_value=True, create=True),
            mock.patch("rolecrawl.ui.warn") as said,
        ):
            settings_file.say_one_day(CFG_RAW | {"run_days": ["Mon"]})
        said.assert_not_called()

    def test_only_titles_in_plain_words_are_offered_as_searches(self) -> None:
        for titles, plain in (
            (["Data engineer", "re:data (scientist|analyst)", "QA engineer"], ["Data engineer", "QA engineer"]),
            (["re:ios developer|android developer"], ["ios developer", "android developer"]),
            (["re:back[- ]?end", "architect*", "SRE or platform engineer"], []),
            (["[A job title you want, such as: software engineer]"], []),
            ("C++ developer", ["C++ developer"]),
            (None, []),
            (5, []),
        ):
            with self.subTest(titles):
                self.assertEqual(settings.plain_titles(titles), plain)


class SettingPlacement(unittest.TestCase):
    """A setting the file has no line for goes into its own group, as a freshly written file has it."""

    @staticmethod
    def without(text: str, keys: list[str], group: str = "") -> str:
        """config.toml as an older version wrote it: these settings, comments and all, never there."""
        lines = text.splitlines()
        for k in keys:
            found = files.setting_lines(lines, k)
            assert found
            i = found[0]
            while lines[i - 1].startswith("#"):
                i -= 1
            del lines[i - 1 : found[1]]  # with the blank line above its comment
        if group:
            h = lines.index(f"# ---- {settings.SECTIONS[group][0]} ----")
            end = h + 1
            while end < len(lines) and not lines[end].startswith("# ----"):
                end += 1
            del lines[h - 2 : end - 2 if end < len(lines) else end]
        return "\n".join(lines) + "\n"

    def setUp(self) -> None:
        self.raw = files.read_toml(TEST_CONFIG)
        self.full = settings.to_toml(self.raw)

    def test_each_missing_setting_goes_back_where_a_new_file_has_it(self) -> None:
        for key in settings.SETTINGS:
            if key not in self.raw:
                continue
            with self.subTest(key):
                old = self.without(self.full, [key])
                self.assertEqual(files.set_toml(old, {key: self.raw[key]}, settings.place), self.full)

    def test_a_missing_group_comes_back_with_its_heading(self) -> None:
        names = list(settings.SETTINGS)
        for group in settings.SECTIONS:
            keys = [k for k in names if settings._section_of(k) == group]
            if not all(k in self.raw for k in keys):
                continue  # a group with settings at their default keeps commented lines to fill in
            with self.subTest(group):
                old = self.without(self.full, keys, group)
                self.assertNotIn(settings.SECTIONS[group][0], old)
                out = files.set_toml(old, {k: self.raw[k] for k in keys}, settings.place)
                self.assertEqual(out, self.full)
                self.assertNotIn("Added by", out or "")
                kept_heading = self.without(self.full, keys)  # the heading is there, none of its settings
                self.assertEqual(
                    files.set_toml(kept_heading, {k: self.raw[k] for k in keys}, settings.place), self.full
                )

    def test_a_group_under_the_heading_of_an_older_version_gets_no_second_one(self) -> None:
        for group, before in settings.EARLIER_HEADINGS.items():
            keys = [k for k in settings.SETTINGS if settings._section_of(k) == group and k in self.raw]
            older = self.without(self.full, keys).replace(settings.SECTIONS[group][0], before)
            self.assertIn(f"# ---- {before} ----", older)
            out = files.set_toml(older, {k: self.raw[k] for k in keys}, settings.place)
            self.assertEqual(out, self.full.replace(settings.SECTIONS[group][0], before))


class TrackerFolder(unittest.TestCase):
    def test_an_existing_tracker_under_the_old_default_stays_where_it_is(self) -> None:
        import tempfile
        from pathlib import Path

        from rolecrawl import settings

        with tempfile.TemporaryDirectory() as vault:
            self.assertEqual(settings.keep_old_tracker({"vault": vault}), {"vault": vault})
            (Path(vault) / "Job Scout").mkdir()
            self.assertEqual(settings.keep_old_tracker({"vault": vault})["tracker_folder"], "Job Scout")
            self.assertEqual(
                settings.keep_old_tracker({"vault": vault, "tracker_folder": "Mine"})["tracker_folder"], "Mine"
            )
        self.assertEqual(settings.SETTINGS["tracker_folder"].default, "Job search")


class PathsOnWindows(unittest.TestCase):
    """Two settings read the Windows way on Windows only, so nothing changes on Linux or macOS."""

    def test_on_windows_a_backslash_in_tracker_folder_is_a_folder_break(self) -> None:
        good = files.read_toml(TEST_CONFIG)
        with mock.patch.object(sys, "platform", "win32"):
            c = settings.load(good | {"tracker_folder": "\\Jobs\\Tracker\\", "vault": "/v"})
        self.assertEqual(c["roles_folder"], "Jobs/Tracker/Roles")
        self.assertEqual(c["tracker_dir"], Path("/v/Jobs/Tracker"))

    def test_on_linux_and_macos_a_backslash_in_tracker_folder_stays_part_of_the_name(self) -> None:
        good = files.read_toml(TEST_CONFIG)
        for platform in ("linux", "darwin"):
            with self.subTest(platform), mock.patch.object(sys, "platform", platform):
                c = settings.load(good | {"tracker_folder": "/Jobs\\Tracker/", "vault": "/v"})
                self.assertEqual(c["roles_folder"], "Jobs\\Tracker/Roles")
                self.assertEqual(c["tracker_dir"], Path("/v") / "Jobs\\Tracker")

    def test_on_windows_an_old_roles_folder_with_backslashes_upgrades(self) -> None:
        with mock.patch.object(sys, "platform", "win32"):
            new, _ = settings.upgrade({"roles_folder": "Work\\Roles\\", "runs_folder": "Work\\Runs"})
        self.assertEqual(new["tracker_folder"], "Work")

    def test_on_linux_and_macos_an_old_roles_folder_with_backslashes_stops_as_before(self) -> None:
        for platform in ("linux", "darwin"):
            with (
                self.subTest(platform),
                mock.patch.object(sys, "platform", platform),
                self.assertRaises(settings.ConfigError) as stop,
            ):
                settings.upgrade({"roles_folder": "Work\\Roles"})
            self.assertIn("Your role notes are in 'Work\\Roles'", str(stop.exception))

    def test_on_windows_an_old_master_cv_on_a_drive_or_share_is_kept(self) -> None:
        old = {"career_dir": "C:\\Career", "applications_folder": "Apps"}
        with mock.patch.object(sys, "platform", "win32"):
            for mcv in (
                "D:\\cv.html",
                "D:/cv.html",
                "\\\\server\\share\\cv.html",
                "/cv.html",
                "~/cv.html",
                "\\cv.html",
                "C:cv.html",
            ):
                with self.subTest(mcv):
                    self.assertEqual(settings.upgrade(old | {"master_cv": mcv})[0]["master_cv"], mcv)
            self.assertEqual(settings.upgrade(old | {"master_cv": "cv.html"})[0]["master_cv"], "C:\\Career/cv.html")

    def test_on_linux_and_macos_an_old_master_cv_is_read_as_before(self) -> None:
        old = {"career_dir": "/c/", "applications_folder": "Apps"}
        for platform in ("linux", "darwin"):
            with mock.patch.object(sys, "platform", platform):
                for mcv, after in (
                    ("/cv.html", "/cv.html"),
                    ("~/cv.html", "~/cv.html"),
                    ("~nobody-at-all/cv.html", "~nobody-at-all/cv.html"),  # a user who does not exist: no error
                    ("cv.html", "/c/cv.html"),
                    ("D:\\cv.html", "/c/D:\\cv.html"),  # only Windows has drives
                ):
                    with self.subTest(platform, mcv=mcv):
                        self.assertEqual(settings.upgrade(old | {"master_cv": mcv})[0]["master_cv"], after)


class CsvCopySetting(unittest.TestCase):
    """tracker_csv_file: a full path to a .csv file outside rolecrawl's own folder, or empty for none."""

    def found(self, value: object) -> list[str]:
        raw = files.read_toml(TEST_CONFIG) | {"tracker_csv_file": value}
        return [p for p in settings.problems(raw) if p.startswith("tracker_csv_file")]

    def test_it_is_an_optional_path_in_files_and_folders(self) -> None:
        s = settings.SETTINGS["tracker_csv_file"]
        self.assertEqual((s.kind, s.default), ("path", ""))
        self.assertEqual(settings.SECTIONS[settings._section_of("tracker_csv_file")][0], "Files and folders")

    def test_empty_or_a_full_path_to_a_csv_file_is_fine(self) -> None:
        for value in ("", "~/Documents/roles.csv", str(TOP / "srv" / "share" / "Roles.CSV")):
            with self.subTest(value=value):
                self.assertEqual(self.found(value), [])

    def test_a_relative_path_is_refused(self) -> None:
        self.assertEqual(
            self.found("Documents/roles.csv"),
            [
                (
                    "tracker_csv_file: give a full path, such as ~/Documents/roles.csv. "
                    "A timed run starts in a folder you do not choose."
                )
            ],
        )

    def test_a_name_that_does_not_end_in_csv_is_refused(self) -> None:
        self.assertEqual(
            self.found("~/Documents/roles.txt"),
            ["tracker_csv_file: give a file name that ends in .csv, such as ~/Documents/roles.csv."],
        )

    def test_a_path_inside_rolecrawls_own_folder_is_refused(self) -> None:
        for inside in (files.SHIPPED / "roles.csv", files.ROOT / "roles.csv"):
            with self.subTest(path=str(inside)):
                self.assertEqual(
                    self.found(str(inside)),
                    [
                        (
                            "tracker_csv_file: this is inside rolecrawl's own folder, which holds only its code. "
                            "Give a path outside it, such as ~/Documents/roles.csv."
                        )
                    ],
                )

    def test_a_value_that_cannot_be_resolved_is_left_to_the_run_to_report(self) -> None:
        with mock.patch.object(Path, "resolve", side_effect=RuntimeError("Symlink loop")):
            self.assertEqual(self.found(str(TOP / "srv" / "loop.csv")), [])
        self.assertEqual(self.found(str(TOP / "srv" / "a\x00b.csv")), [])

    def test_home_of_a_user_that_does_not_exist_is_not_a_full_path(self) -> None:
        self.assertEqual(len(self.found("~nosuchuser-rolecrawl/roles.csv")), 1)
        self.assertIn("give a full path", self.found("~nosuchuser-rolecrawl/roles.csv")[0])

    def test_on_windows_another_users_home_is_never_a_full_path_since_windows_only_guesses_it(self) -> None:
        with mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(len(self.found("~root/roles.csv")), 1)
            self.assertEqual(self.found("~/roles.csv"), [])
        if sys.platform != "win32":
            self.assertEqual(self.found("~root/roles.csv"), [])  # root's own folder, which Linux and macOS know

    def test_the_path_is_expanded_from_your_home_folder(self) -> None:
        raw = files.read_toml(TEST_CONFIG) | {"tracker_csv_file": "~/Documents/roles.csv"}
        self.assertEqual(settings.load(raw)["tracker_csv_file"], str(Path.home() / "Documents" / "roles.csv"))


class ShippedTemplate(unittest.TestCase):
    def test_the_template_leaves_out_no_kind_of_job(self) -> None:
        self.assertEqual(files.read_toml(files.SHIPPED / "config.example.toml")["title_exclude"], [])

    def test_the_editor_and_the_check_agree_on_office_days(self) -> None:
        days = settings.schema()["properties"]["office_days_max"]
        self.assertEqual((days["minimum"], days["maximum"]), (1, 5))
        for given, ok in ((0, False), (1, True), (5, True), (6, False)):
            with self.subTest(given):
                said = [p for p in settings.problems({"office_days_max": given}) if p.startswith("office_days_max")]
                self.assertEqual(not said, ok)
