"""Tests for settings.py: reading, checking and upgrading config.toml."""

from __future__ import annotations

import json
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rolecrawl import files, settings

from .support import TEST_CONFIG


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
