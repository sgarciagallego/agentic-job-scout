"""Tests for scripts/check_change.py: a pull request's tier, and what each tier owes."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

from rolecrawl import files


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_change", files.ROOT / "scripts" / "check_change.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Registered first: before Python 3.15, a dataclass looks its own module up in sys.modules while
    # it is being defined, and fails if it isn't there.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cc = load()
SHA = "0123456789abcdef0123456789abcdef01234567"
ACCEPTED = "# 0002. Thing\n\n## Status\n\nAccepted on 2026-12-21\n"


def change(title: str, *paths: str, body: str = "", **kwargs: object) -> object:
    return cc.Change(title=title, body=body, paths=list(paths), **kwargs)


def errors(c: object) -> str:
    return "\n".join(cc.check(c).errors)


class Tiers(unittest.TestCase):
    """The tier comes from the paths and the title's type, never from judgement."""

    def test_docs_chore_and_style_changes_are_ship(self) -> None:
        for title in ("docs: fix a typo", "chore: tidy", "style: wrap a line"):
            with self.subTest(title):
                self.assertEqual(cc.tier(change(title, "docs/operations.md"))[0], "Ship")

    def test_a_fix_in_one_module_is_show(self) -> None:
        self.assertEqual(cc.tier(change("fix(gate): x", "src/rolecrawl/gate.py", "tests/test_gate.py"))[0], "Show")

    def test_a_prompt_a_workflow_or_a_convention_is_ask_whatever_the_type(self) -> None:
        for path in (
            "src/rolecrawl/prompts/review.md",
            ".github/workflows/ci.yml",
            "AGENTS.md",
            "scripts/check_change.py",
        ):
            with self.subTest(path):
                self.assertEqual(cc.tier(change("docs: reword", path))[0], "Ask")

    def test_a_design_note_on_its_own_is_not_ask(self) -> None:
        self.assertEqual(
            cc.tier(change("docs: propose a thing", "docs/development/decisions/0002-thing.md"))[0], "Ship"
        )

    def test_a_breaking_change_is_ask(self) -> None:
        self.assertEqual(cc.tier(change("fix!: move notes", "src/rolecrawl/gate.py"))[0], "Ask")
        self.assertEqual(cc.tier(change("fix: x", body="BREAKING CHANGE: run init"))[0], "Ask")

    def test_a_feat_across_two_modules_or_in_a_fetching_module_is_ask(self) -> None:
        self.assertEqual(cc.tier(change("feat: x", "src/rolecrawl/gate.py", "src/rolecrawl/pay.py"))[0], "Ask")
        self.assertEqual(cc.tier(change("feat: x", "src/rolecrawl/collect.py"))[0], "Ask")
        self.assertEqual(cc.tier(change("feat: x", "src/rolecrawl/init.py"))[0], "Ask")
        self.assertEqual(cc.tier(change("fix: x", "src/rolecrawl/collect.py"))[0], "Show")

    def test_a_new_setting_or_command_is_ask_but_a_reworded_description_is_not(self) -> None:
        before = 'SETTINGS = {"a": S("text", "x", "old words")}\n'
        reworded = 'SETTINGS = {"a": S("text", "x", "new words")}\n'
        added = 'SETTINGS = {"a": S("text", "x", "old words"), "b": S("number", 1, "b")}\n'
        old = cc.entries(before, "SETTINGS")
        self.assertEqual(
            cc.tier(change("fix: x", tables={"SETTINGS": (old, cc.entries(reworded, "SETTINGS"))}))[0], "Show"
        )
        self.assertEqual(cc.tier(change("fix: x", tables={"SETTINGS": (old, cc.entries(added, "SETTINGS"))}))[0], "Ask")

    def test_a_new_dependency_is_ask(self) -> None:
        c = change("build: x", "pyproject.toml", pyproject=({"dependencies": []}, {"dependencies": ["requests"]}))
        self.assertEqual(cc.tier(c)[0], "Ask")

    def test_the_tables_are_read_from_the_code(self) -> None:
        for path, name, _ in cc.TABLES:
            with self.subTest(name):
                self.assertTrue(cc.entries((files.ROOT / path).read_text(encoding="utf-8"), name))


class WhatEachTierOwes(unittest.TestCase):
    def test_a_good_show_change_passes(self) -> None:
        c = change("fix(gate): x", "src/rolecrawl/gate.py", "tests/test_gate.py", body="Tier: Show\n\nCloses #12")
        self.assertEqual(errors(c), "")

    def test_a_fix_to_the_code_without_tests_fails(self) -> None:
        self.assertIn("needs its tests", errors(change("fix(gate): x", "src/rolecrawl/gate.py", body="Tier: Show #1")))

    def test_a_feat_without_docs_fails(self) -> None:
        c = change("feat(gate): x", "src/rolecrawl/gate.py", "tests/test_gate.py", body="Tier: Show #1")
        self.assertIn("needs its docs", errors(c))

    def test_a_missing_or_understated_tier_fails(self) -> None:
        self.assertIn("Say the tier", errors(change("docs: x", "README.md")))
        self.assertIn("this is Ask tier", errors(change("docs: x", "AGENTS.md", body="Tier: Ship")))
        self.assertEqual(errors(change("docs: x", "README.md", body="Tier: Show #3")), "")  # a higher tier is fine

    def test_show_and_ask_need_an_issue(self) -> None:
        self.assertIn("needs an issue", errors(change("refactor: x", "src/rolecrawl/gate.py", body="Tier: Show")))

    def test_ask_needs_an_accepted_design_note(self) -> None:
        body = "Tier: Ask\nCloses #4\nDesign: docs/development/decisions/0002-thing.md"
        proposed = change(
            "docs: x", "AGENTS.md", body=body, head_file=lambda _path: ACCEPTED.replace("Accepted", "Proposed")
        )
        accepted = change("docs: x", "AGENTS.md", body=body, head_file=lambda _path: ACCEPTED)
        self.assertIn("design note", errors(proposed))
        self.assertEqual(errors(accepted), "")

    def test_the_changelog_and_generated_files_are_refused(self) -> None:
        self.assertIn("release-please", errors(change("docs: x", "CHANGELOG.md", body="Tier: Ship")))
        self.assertIn("generated", errors(change("docs: x", "src/rolecrawl/config.example.toml", body="Tier: Ship")))
        regenerated = change(
            "fix: x",
            "src/rolecrawl/settings.py",
            "src/rolecrawl/config.example.toml",
            "tests/test_settings.py",
            body="Tier: Show #1",
        )
        self.assertEqual(errors(regenerated), "")

    def test_release_please_and_dependabot_are_let_through(self) -> None:
        self.assertEqual(
            errors(change("chore(main): release 5.0.0", "CHANGELOG.md", head_ref="release-please--branches--main")), ""
        )
        self.assertEqual(errors(change("ci(deps): bump x", ".github/workflows/ci.yml", author="dependabot[bot]")), "")

    def test_a_new_command_must_appear_in_the_reference(self) -> None:
        tables: dict[str, tuple[dict[str, str], dict[str, str]]] = {"COMMANDS": ({}, {"add": "x"})}
        body = "Tier: Ask #1 docs/development/decisions/0002-thing.md"
        missing = change(
            "feat(cli): x", "docs/reference.md", body=body, tables=tables, head_file=lambda _path: ACCEPTED
        )
        self.assertIn("COMMANDS gains 'add'", errors(missing))
        there = change(
            "feat(cli): x",
            "docs/reference.md",
            body=body,
            tables=tables,
            head_file=lambda _path: ACCEPTED + "./rolecrawl add",
        )
        self.assertNotIn("COMMANDS gains", errors(there))

    def test_a_review_prompt_change_needs_a_golden_run_on_one_of_its_commits(self) -> None:
        base = "Tier: Ask #1 docs/development/decisions/0002-thing.md\n"
        kwargs = {"commits": [SHA], "head_file": lambda _path: ACCEPTED}
        self.assertIn("golden run", errors(change("fix: x", "src/rolecrawl/prompts/review.md", body=base, **kwargs)))
        elsewhere = base + "Golden run on deadbeef:\nOK"
        self.assertIn(
            "golden run", errors(change("fix: x", "src/rolecrawl/prompts/review.md", body=elsewhere, **kwargs))
        )
        ran = base + f"Golden run on {SHA[:9]}:\nOK"
        self.assertNotIn("golden run", errors(change("fix: x", "src/rolecrawl/prompts/review.md", body=ran, **kwargs)))

    def test_a_model_default_change_needs_a_golden_run(self) -> None:
        tables: dict[str, tuple[dict[str, str], dict[str, str]]] = {
            "SETTINGS": ({"review_model": "a"}, {"review_model": "b"})
        }
        self.assertIn("golden run", errors(change("fix: x", body="Tier: Ask #1", tables=tables)))


class FromGit(unittest.TestCase):
    """The script reads a real pull request from git: run end to end on a throwaway repository."""

    def test_it_fails_a_feat_without_tests_or_docs_and_passes_once_they_are_added(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            # Without git's own variables: a commit hook sets GIT_INDEX_FILE and the like for the real repository.
            clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

            def git(*args: str) -> str:
                command = ["git", "-C", tmp, "-c", "commit.gpgsign=false", *args]
                return subprocess.run(command, capture_output=True, text=True, check=True, env=clean).stdout.strip()

            git("init", "-q", "-b", "main")
            git("config", "user.email", "test@example.com")
            git("config", "user.name", "Test")
            (repo / "src" / "rolecrawl").mkdir(parents=True)
            (repo / "src" / "rolecrawl" / "gate.py").write_text("X = 1\n")
            git("add", ".")
            git("commit", "-q", "-m", "chore: start")
            base = git("rev-parse", "HEAD")
            (repo / "src" / "rolecrawl" / "gate.py").write_text("X = 2\n")
            git("commit", "-qam", "feat(gate): x")
            head = git("rev-parse", "HEAD")

            def run() -> subprocess.CompletedProcess[str]:
                env = clean | {"PR_TITLE": "feat(gate): x", "PR_BODY": "Tier: Show\nCloses #1"}
                script = str(files.ROOT / "scripts" / "check_change.py")
                return subprocess.run(
                    ["python3", script, "--base", base, "--head", head],
                    cwd=tmp,
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )

            bad = run()
            self.assertEqual(bad.returncode, 1)
            self.assertIn("needs its tests", bad.stdout)
            self.assertIn("needs its docs", bad.stdout)

            (repo / "tests").mkdir()
            (repo / "tests" / "test_gate.py").write_text("")
            (repo / "README.md").write_text("X is 2.\n")
            git("add", ".")
            git("commit", "-q", "-m", "test(gate): x")
            head = git("rev-parse", "HEAD")
            good = run()
            self.assertEqual(good.returncode, 0, good.stdout)
            self.assertIn("Tier: Show", good.stdout)


class TheWorkflowPageAgrees(unittest.TestCase):
    """docs/development/workflow.md describes the same rules the script applies."""

    page = (files.ROOT / "docs" / "development" / "workflow.md").read_text(encoding="utf-8")

    def test_every_ask_path_and_fetching_module_is_named_on_the_page(self) -> None:
        for path in (*cc.ASK_PATHS, *cc.FETCHING, *cc.ASKS_THE_USER):
            with self.subTest(path):
                self.assertIn(f"`{path}`", self.page)

    def test_every_table_the_script_reads_is_named_on_the_page(self) -> None:
        for _, name, _ in cc.TABLES:
            with self.subTest(name):
                self.assertIn(f"`{name}`", self.page)

    def test_the_ship_types_match(self) -> None:
        line = next(ln for ln in self.page.splitlines() if ln.startswith("| Ship |"))
        self.assertEqual(sorted(re.findall(r"`(\w+)`", line)), sorted(cc.SHIP_TYPES))
