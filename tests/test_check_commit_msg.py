"""Tests for scripts/check_commit_msg.py: the commit-msg hook's rules."""

from __future__ import annotations

import unittest

from rolecrawl import saved_files


class CommitMessages(unittest.TestCase):
    """The commit-msg hook and CI apply config-conventional's rules."""

    def problems(self, message: str) -> tuple[list[str], list[str]]:
        import importlib.util

        spec = importlib.util.spec_from_file_location("check", saved_files.ROOT / "scripts" / "check_commit_msg.py")
        assert spec and spec.loader
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        found: tuple[list[str], list[str]] = check.problems(message)
        return found

    def test_well_formed_messages_pass(self) -> None:
        for message in [
            "fix(gate): keep remote roles that a board tags Hybrid",
            "docs: add AGENTS.md\n\nWhy it helps.",
            "feat!: move settings\n\nBody.\n\nBREAKING CHANGE: run ./rolecrawl init",
            "Merge branch 'x'",
            "build: check footers\n\nBREAKING CHANGE footers need a colon.\n\nRefs: #1",
        ]:
            with self.subTest(message):
                self.assertEqual(self.problems(message), ([], []))

    def test_each_rule_is_caught(self) -> None:
        for message, rule in [
            ("updated stuff", "header"),
            ("feature: add x", "type"),
            ("fix(Gate): keep x", "scope"),
            ("fix: Add x", "sentence"),
            ("fix: add x.", "full stop"),
            ("fix: " + "x" * 100, "header is"),
            ("fix: add x\n\n" + "y" * 101, "line 3"),
            ("feat!: add x\n\nBREAKING CHANGE run init", "BREAKING CHANGE:"),
        ]:
            with self.subTest(message[:30]):
                errors, _ = self.problems(message)
                self.assertTrue(any(rule in e for e in errors), errors)

    def test_body_without_a_blank_line_is_a_warning(self) -> None:
        self.assertEqual(self.problems("fix: add x\nbody")[1], ["leave a blank line after the header"])
