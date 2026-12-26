"""Tests for scripts/check_change.py: a pull request's tier, and what each tier owes."""

from __future__ import annotations

import ast
import fnmatch
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

from rolecrawl import ai, files

from .support import posix_only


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
OTHER = "fedcba9876543210fedcba9876543210fedcba98"
REPO = "owner/rolecrawl"
NOTE = "docs/development/decisions/0002-thing.md"
ACCEPTED = "# 0002. Thing\n\n## Status\n\nAccepted on 2026-12-21\n"
PROPOSED = ACCEPTED.replace("Accepted", "Proposed")
TICKED = "".join(f"\n- [x] {area.name}" for area in cc.AREAS) + "\n"  # every checklist gone through
ASK_BODY = f"Tier: Ask\nCloses #4\nDesign note: {NOTE}\n"


def change(title: str, *paths: str, body: str = "", boxes: str = TICKED, **kwargs: Any) -> Any:
    """A pull request from this repository, with an accepted design note added in it unless told otherwise.

    Its checklists are all ticked, unless `boxes` gives other lines for them.
    """
    kwargs.setdefault("head_repo", REPO)
    kwargs.setdefault("base_repo", REPO)
    kwargs.setdefault("added", [NOTE])
    kwargs.setdefault("head_file", lambda _path: ACCEPTED)
    return cc.Change(title=title, body=f"{body}\n{boxes}", paths=list(paths), **kwargs)


def errors(c: object) -> str:
    return "\n".join(cc.check(c).errors)


def tier_of(c: object) -> str:
    return str(cc.tier(c)[0])


class Tiers(unittest.TestCase):
    """The tier comes from the paths and the title's type, never from judgement."""

    def test_docs_chore_and_style_changes_are_ship(self) -> None:
        for title in ("docs: fix a typo", "chore: tidy", "style: wrap a line"):
            with self.subTest(title):
                self.assertEqual(tier_of(change(title, "docs/operations.md")), "Ship")

    def test_a_docs_chore_or_style_change_to_the_code_is_at_least_show(self) -> None:
        for title in ("docs: reword a docstring", "chore: tidy", "style: wrap a line"):
            with self.subTest(title):
                self.assertEqual(tier_of(change(title, "src/rolecrawl/gate.py")), "Show")
        self.assertEqual(tier_of(change("docs: x", "src/rolecrawl/templates/cv.html")), "Ship")

    def test_a_fix_in_one_module_is_show(self) -> None:
        self.assertEqual(tier_of(change("fix(gate): x", "src/rolecrawl/gate.py", "tests/test_gate.py")), "Show")

    def test_a_prompt_a_workflow_or_a_convention_is_ask_whatever_the_type(self) -> None:
        for path in (
            "src/rolecrawl/prompts/review.md",
            ".github/workflows/ci.yml",
            "AGENTS.md",
            "scripts/check_change.py",
        ):
            with self.subTest(path):
                self.assertEqual(tier_of(change("docs: reword", path)), "Ask")

    def test_the_checks_their_guards_and_the_contributor_rules_are_ask(self) -> None:
        for path in (
            "CONTRIBUTING.md",
            ".github/pull_request_template.md",
            ".github/ISSUE_TEMPLATE/planned-change.yml",
            "src/rolecrawl/llm.py",
            "src/rolecrawl/data/hosts.toml",
            "tests/test_check_change.py",
            "tests/test_documentation.py",
            "tests/test_agent_setup.py",
            "tests/test_code_health.py",
            "tests/test_audit.py",
            "tests/__init__.py",
            "tests/no_network.py",
            "requirements/image.txt",
        ):
            with self.subTest(path):
                self.assertEqual(tier_of(change("chore: tidy", path)), "Ask")

    def test_deleting_a_test_is_ask_but_changing_one_beside_a_fix_is_not(self) -> None:
        self.assertEqual(
            tier_of(change("fix(gate): x", "src/rolecrawl/gate.py", "tests/test_gate.py")),
            "Show",
        )
        deleted = change("fix(gate): x", "src/rolecrawl/gate.py", "tests/test_gate.py", deleted=["tests/test_gate.py"])
        self.assertEqual(tier_of(deleted), "Ask")

    def test_a_change_to_a_schema_claude_answers_in_is_ask(self) -> None:
        self.assertEqual(tier_of(change("fix(review): x", schemas={"SCHEMA": ("{}", "{'a': 1}")})), "Ask")
        self.assertEqual(tier_of(change("fix(review): x", schemas={"SCHEMA": ("{}", "{}")})), "Show")

    def test_a_design_note_on_its_own_is_not_ask(self) -> None:
        self.assertEqual(tier_of(change("docs: propose a thing", NOTE)), "Ship")

    def test_a_breaking_change_is_ask(self) -> None:
        self.assertEqual(tier_of(change("fix!: move notes", "src/rolecrawl/gate.py")), "Ask")
        self.assertEqual(tier_of(change("fix: x", body="BREAKING CHANGE: run init")), "Ask")

    def test_a_feat_across_two_modules_or_in_a_fetching_module_is_ask(self) -> None:
        self.assertEqual(tier_of(change("feat: x", "src/rolecrawl/gate.py", "src/rolecrawl/pay.py")), "Ask")
        self.assertEqual(tier_of(change("feat: x", "src/rolecrawl/collect.py")), "Ask")
        self.assertEqual(tier_of(change("feat: x", "src/rolecrawl/ats_ashby.py")), "Ask")
        self.assertEqual(tier_of(change("feat: x", "src/rolecrawl/connections.py")), "Ask")
        self.assertEqual(tier_of(change("feat: x", "src/rolecrawl/job_boards.py")), "Ask")
        self.assertEqual(tier_of(change("feat: x", "src/rolecrawl/pace.py")), "Ask")
        self.assertEqual(tier_of(change("feat: x", "src/rolecrawl/robots.py")), "Ask")
        self.assertEqual(tier_of(change("feat: x", "src/rolecrawl/init.py")), "Ask")
        self.assertEqual(tier_of(change("fix: x", "src/rolecrawl/collect.py")), "Show")

    def test_a_new_setting_or_command_is_ask_but_a_reworded_description_is_not(self) -> None:
        before = 'SETTINGS = {"a": S("text", "x", "old words")}\n'
        reworded = 'SETTINGS = {"a": S("text", "x", "new words")}\n'
        added = 'SETTINGS = {"a": S("text", "x", "old words"), "b": S("number", 1, "b")}\n'
        old = cc.entries(before, "SETTINGS")
        self.assertEqual(
            tier_of(change("fix: x", tables={"SETTINGS": (old, cc.entries(reworded, "SETTINGS"))})), "Show"
        )
        self.assertEqual(tier_of(change("fix: x", tables={"SETTINGS": (old, cc.entries(added, "SETTINGS"))})), "Ask")

    def test_a_list_of_names_is_read_by_the_strings_they_are_set_to(self) -> None:
        source = 'TO_ADD = "To add"\nOFFER = "Offer"\nSTATUSES = [TO_ADD, OFFER, "Rejected"]\n'
        self.assertEqual(list(cc.entries(source, "STATUSES")), ["To add", "Offer", "Rejected"])
        added = source.replace('"Rejected"]', '"Rejected", "Waiting"]')
        tables = {"STATUSES": (cc.entries(source, "STATUSES"), cc.entries(added, "STATUSES"))}
        self.assertEqual(tier_of(change("fix: x", tables=tables)), "Ask")

    def test_a_new_dependency_is_ask(self) -> None:
        before = {"project": {"version": "1.0.0", "dependencies": []}}
        after = {"project": {"version": "1.0.0", "dependencies": ["requests"]}}
        self.assertEqual(tier_of(change("build: x", "pyproject.toml", pyproject=(before, after))), "Ask")

    def test_the_tool_settings_and_the_coverage_floor_are_ask_but_the_version_is_not(self) -> None:
        before: dict[str, Any] = {
            "project": {"version": "1.0.0"},
            "tool": {"coverage": {"report": {"fail_under": 65}}, "ruff": {"line-length": 120}},
        }
        lower = {**before, "tool": {**before["tool"], "coverage": {"report": {"fail_under": 50}}}}
        looser = {**before, "tool": {**before["tool"], "ruff": {"line-length": 200}}}
        bumped = {**before, "project": {"version": "1.0.1"}}
        self.assertEqual(tier_of(change("chore: x", "pyproject.toml", pyproject=(before, lower))), "Ask")
        self.assertEqual(tier_of(change("chore: x", "pyproject.toml", pyproject=(before, looser))), "Ask")
        self.assertEqual(tier_of(change("chore: x", "pyproject.toml", pyproject=(before, bumped))), "Ship")

    def test_the_tables_and_schemas_are_read_from_the_code(self) -> None:
        for path, name, _ in cc.TABLES:
            with self.subTest(name):
                self.assertTrue(cc.entries((files.ROOT / path).read_text(encoding="utf-8"), name))
        for path, name in cc.SCHEMAS:
            with self.subTest(name):
                self.assertTrue(cc.assigned((files.ROOT / path).read_text(encoding="utf-8"), name))


class TheTitle(unittest.TestCase):
    """The title becomes the squashed commit on main, so it is held to the commit-msg hook's rules."""

    def test_a_title_whose_type_isnt_allowed_fails(self) -> None:
        for title in ("Fix: x", "feature: x", "wip: x", 'Revert "fix: x"', "no type at all"):
            with self.subTest(title):
                self.assertIn("title", errors(change(title, "README.md", body="Tier: Ship")))

    def test_the_allowed_types_are_the_commit_hooks_own(self) -> None:
        spec = importlib.util.spec_from_file_location("commit_msg", files.ROOT / "scripts" / "check_commit_msg.py")
        assert spec and spec.loader
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        self.assertEqual(cc.TYPES, hook.TYPES)
        self.assertEqual(errors(change("docs: x", "README.md", body="Tier: Ship")), "")


class WhatEachTierOwes(unittest.TestCase):
    def test_a_good_show_change_passes(self) -> None:
        c = change("fix(gate): x", "src/rolecrawl/gate.py", "tests/test_gate.py", body="Tier: Show\n\nCloses #12")
        self.assertEqual(errors(c), "")

    def test_a_fix_to_the_code_without_tests_fails(self) -> None:
        self.assertIn(
            "needs its tests", errors(change("fix(gate): x", "src/rolecrawl/gate.py", body="Tier: Show\nCloses #1"))
        )

    def test_a_feat_without_docs_fails(self) -> None:
        c = change("feat(gate): x", "src/rolecrawl/gate.py", "tests/test_gate.py", body="Tier: Show\nCloses #1")
        self.assertIn("needs its docs", errors(c))

    def test_a_design_note_is_not_the_docs_a_feat_owes(self) -> None:
        paths = ("src/rolecrawl/gate.py", "tests/test_gate.py", NOTE)
        self.assertIn("needs its docs", errors(change("feat(gate): x", *paths, body=ASK_BODY)))
        self.assertNotIn("needs its docs", errors(change("feat(gate): x", *paths, "README.md", body=ASK_BODY)))

    def test_a_missing_or_understated_tier_fails(self) -> None:
        self.assertIn("Say the tier", errors(change("docs: x", "README.md")))
        self.assertIn("this is Ask tier", errors(change("docs: x", "AGENTS.md", body="Tier: Ship")))
        self.assertEqual(errors(change("docs: x", "README.md", body="Tier: Show\nCloses #3")), "")  # higher is fine

    def test_show_and_ask_need_an_issue(self) -> None:
        self.assertIn("needs an issue", errors(change("refactor: x", "src/rolecrawl/gate.py", body="Tier: Show")))

    def test_the_issue_is_closed_with_a_keyword_in_this_repository_and_isnt_the_pull_request(self) -> None:
        def owes(body: str) -> str:
            return errors(change("refactor: x", "src/rolecrawl/gate.py", body=f"Tier: Show\n{body}", number=30))

        for bad in ("See #12", "#12", "Closes #", "Closes #30", "Closes other/repo#12", "Closes issue 12"):
            with self.subTest(bad):
                self.assertIn("needs an issue", owes(bad))
        for good in (
            "Closes #12",
            "fixes #12",
            "Resolves: #12",
            f"Closes {REPO}#12",
            f"Fixes https://github.com/{REPO}/issues/12",
        ):
            with self.subTest(good):
                self.assertEqual(owes(good), "")

    def test_ask_needs_an_accepted_design_note(self) -> None:
        proposed = change("docs: x", "AGENTS.md", body=ASK_BODY, head_file=lambda _path: PROPOSED)
        accepted = change("docs: x", "AGENTS.md", body=ASK_BODY)
        self.assertIn("design note", errors(proposed))
        self.assertEqual(errors(accepted), "")

    def test_the_note_is_added_here_or_already_accepted_on_the_base(self) -> None:
        def owes(base: str | None, *, added: bool, changed: bool = False) -> str:
            paths = ["AGENTS.md", *([NOTE] if added or changed else [])]
            c = change(
                "docs: x",
                *paths,
                body=ASK_BODY,
                added=[NOTE] if added else [],
                base_file=lambda _path: base,
            )
            return errors(c)

        self.assertEqual(owes(None, added=True), "")
        for emoji in ("🚦 ", "🏗️ "):
            self.assertEqual(owes(ACCEPTED.replace("## Status", f"## {emoji}Status"), added=False), "")
        self.assertNotEqual(owes(ACCEPTED.replace("## Status", "## Old Status"), added=False), "")
        self.assertEqual(owes(ACCEPTED, added=False), "")
        self.assertIn("design note", owes(PROPOSED, added=False, changed=True))  # accepted by the pull request itself
        self.assertIn("design note", owes(None, added=False))  # named, but not in the repository

    def test_the_changelog_and_generated_files_are_refused(self) -> None:
        self.assertIn("release-please", errors(change("docs: x", "CHANGELOG.md", body="Tier: Ship")))
        self.assertIn("generated", errors(change("docs: x", "src/rolecrawl/config.example.toml", body="Tier: Ship")))
        regenerated = change(
            "fix: x",
            "src/rolecrawl/settings.py",
            "src/rolecrawl/config.example.toml",
            "tests/test_settings.py",
            body="Tier: Show\nCloses #1",
        )
        self.assertEqual(errors(regenerated), "")
        another = change(  # a row in the table of AIs adds its name to the schema
            "feat: x",
            "src/rolecrawl/ai.py",
            "src/rolecrawl/config.schema.json",
            "tests/test_ai.py",
            body="Tier: Ask\nCloses #1",
        )
        self.assertNotIn("is generated", errors(another))

    def test_release_please_and_dependabot_are_let_through_from_this_repository(self) -> None:
        release = change("chore(main): release 5.0.0", "CHANGELOG.md", head_ref=cc.RELEASE_BRANCH)
        self.assertEqual(errors(release), "")
        bump = change("ci(deps): bump x", ".github/workflows/ci.yml", author="dependabot[bot]", head_ref="dependabot/x")
        self.assertEqual(errors(bump), "")

    def test_a_branch_name_alone_doesnt_switch_the_rules_off(self) -> None:
        fork = {"head_repo": "someone/rolecrawl"}
        for c in (
            change("chore(main): release 5.0.0", "CHANGELOG.md", head_ref=cc.RELEASE_BRANCH, **fork),
            change("chore(main): release 5.0.0", "CHANGELOG.md", head_ref="release-please--x"),
            change("ci(deps): bump x", ".github/workflows/ci.yml", head_ref="dependabot/x", author="someone"),
            change(
                "ci(deps): bump x",
                ".github/workflows/ci.yml",
                head_ref="dependabot/x",
                author="dependabot[bot]",
                **fork,
            ),
        ):
            with self.subTest(head_ref=c.head_ref, repo=c.head_repo, author=c.author):
                self.assertNotEqual(errors(c), "")

    def test_a_new_command_must_appear_in_the_reference(self) -> None:
        tables: dict[str, tuple[dict[str, str], dict[str, str]]] = {"COMMANDS": ({}, {"add": "x"})}
        missing = change("feat(cli): x", "docs/commands.md", body=ASK_BODY, tables=tables)
        self.assertIn("COMMANDS gains 'add'", errors(missing))
        there = change(
            "feat(cli): x", "docs/commands.md", body=ASK_BODY, tables=tables, head_file=lambda _p: ACCEPTED + "add"
        )
        self.assertNotIn("COMMANDS gains", errors(there))

    def test_a_review_prompt_change_needs_a_golden_run_on_or_after_its_last_change(self) -> None:
        def owes(body: str) -> str:
            c = change("fix: x", "src/rolecrawl/prompts/review.md", body=ASK_BODY + body, golden_commits=[SHA])
            return errors(c)

        self.assertIn("golden run", owes(""))
        self.assertIn("golden run", owes("Golden run on deadbeef:\nOK"))
        self.assertIn(
            "golden run", owes(f"Golden run on {OTHER[:9]}:\nOK")
        )  # in the pull request, but before the change
        self.assertNotIn("golden run", owes(f"Golden run on {SHA[:9]}:\nOK"))

    def test_a_change_to_the_golden_cases_evidence_or_adverts_needs_a_golden_run(self) -> None:
        for path in ("tests/evidence.md", "tests/golden.json"):
            with self.subTest(path):
                c = change("test: x", path, body=ASK_BODY, golden_commits=[SHA])
                self.assertIn("golden run", errors(c))
                ran = change("test: x", path, body=ASK_BODY + f"Golden run on {SHA[:9]}:\nOK", golden_commits=[SHA])
                self.assertNotIn("golden run", errors(ran))

    def test_a_change_to_what_reaches_an_ai_is_ask_and_needs_a_golden_run(self) -> None:
        shipped = [f"src/rolecrawl/{p.name}" for p in sorted(files.SHIPPED.glob("ai*.py"))]
        adapters = {f"src/rolecrawl/{row.adapter}.py" for row in ai.PROVIDERS.values()}
        self.assertLessEqual(adapters, set(shipped))
        for path in ("src/rolecrawl/llm.py", *shipped, "src/rolecrawl/ai_new.py"):
            with self.subTest(path):
                self.assertEqual(tier_of(change("refactor: x", path)), "Ask")
                c = change("refactor: x", path, body=ASK_BODY, golden_commits=[SHA])
                self.assertIn("golden run", errors(c))

    def test_a_model_default_change_needs_a_golden_run(self) -> None:
        tables: dict[str, tuple[dict[str, str], dict[str, str]]] = {
            "SETTINGS": ({"review_model": "a"}, {"review_model": "b"})
        }
        self.assertIn("golden run", errors(change("fix: x", body=ASK_BODY, tables=tables)))


def tracked() -> list[str]:
    """Every file git tracks here."""
    clean = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "GIT_INDEX_FILE", "SYSTEMROOT")}
    done = subprocess.run(
        ["git", "-C", str(files.ROOT), "ls-files", "-z"],
        capture_output=True,
        text=True,
        check=True,
        env=clean,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    return [p for p in done.stdout.split("\0") if p]


def without_area(paths: list[str]) -> list[str]:
    return [p for p in paths if not cc.areas_of(p, cc.AREAS)]


@unittest.skipUnless((files.ROOT / ".git").exists() and shutil.which("git"), "needs a clone and git")
def unknown_names(area: Any) -> list[str]:
    """The names in an area's calls and defines that no module calls or defines."""
    called: set[str] = set()
    defined: set[str] = set()
    for path in (files.ROOT / "src" / "rolecrawl").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        own = cc.own_names(tree)
        defined |= {f"{path.stem}.{name}" for name in own}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                called.update(cc.called(node, path.stem, own))
    return [c for c in area.calls if not fnmatch.filter(called, c)] + [
        d for d in area.defines if not fnmatch.filter(defined, d)
    ]


class EveryFile(unittest.TestCase):
    """Every tracked file has an area in scripts/areas.toml, so a standard and a checklist hold it (decision 0030)."""

    def test_every_tracked_file_has_an_area(self) -> None:
        self.assertEqual(
            without_area(tracked()),
            [],
            "Each of these has no area in scripts/areas.toml. Add its path to the area whose standard fits it. If none "
            "fits, find the recognised one first: docs/development/workflow.md, 'When no standard fits'.",
        )

    def test_a_new_kind_of_file_has_no_area_in_any_folder(self) -> None:
        # So no pattern catches everything in a folder: that would hide the file nobody chose a standard for.
        folders = {p.rpartition("/")[0] for p in tracked()}
        invented = [f"{folder}/invented.xyz".lstrip("/") for folder in sorted(folders)]
        self.assertEqual(without_area(invented), invented)
        self.assertEqual(
            without_area(["web/index.html", "src/rolecrawl/app.js"]), ["web/index.html", "src/rolecrawl/app.js"]
        )

    def test_every_path_in_the_map_still_matches_a_file(self) -> None:
        paths = tracked()
        for area in cc.AREAS:
            for pattern in (*area.paths, *area.sentences_elsewhere):
                with self.subTest(area=area.name, pattern=pattern):
                    self.assertTrue(any(cc.matches(p, (pattern,)) for p in paths), "remove it from the map")

    def test_every_name_in_the_map_is_still_in_the_code(self) -> None:
        # A renamed function would leave its area with nobody noticing.
        for area in cc.AREAS:
            with self.subTest(area=area.name):
                self.assertEqual(unknown_names(area), [], "give its new name in scripts/areas.toml, or remove it")

    def test_a_name_the_code_does_not_have_is_found(self) -> None:
        area = cc.Area("x", "x.md", (), calls=("web.get", "web.invented"), defines=("files.replace", "files.invented*"))
        self.assertEqual(unknown_names(area), ["web.invented", "files.invented*"])


class TheMap(unittest.TestCase):
    """The map, the checklists, the template, the form and the workflow page name the same areas."""

    names = tuple(area.name for area in cc.AREAS)

    def test_each_area_has_a_checklist_and_each_checklist_an_area(self) -> None:
        pages = {p.name for p in (files.ROOT / "docs" / "development" / "checklists").glob("*.md")}
        self.assertEqual({area.checklist for area in cc.AREAS}, pages)

    def test_the_template_has_an_empty_box_for_each_area_and_no_other(self) -> None:
        text = (files.ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
        section = text.split("Checklists gone through\n")[1].split("\n## ")[0].split("-->")[1]
        self.assertEqual(re.findall(r"^- \[ \] (.+)$", section, re.M), [*self.names])

    def test_the_planned_change_form_offers_each_area_and_no_other(self) -> None:
        text = (files.ROOT / ".github" / "ISSUE_TEMPLATE" / "planned-change.yml").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"^ +- label: (.+)$", text, re.M), [*self.names])

    def test_the_workflow_page_is_written_from_the_map(self) -> None:
        spec = importlib.util.spec_from_file_location("build", files.ROOT / "scripts" / "build_reference.py")
        assert spec and spec.loader
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        page = (files.ROOT / "docs" / "development" / "workflow.md").read_text(encoding="utf-8")
        self.assertEqual(page, build.workflow_text(), "run python3 scripts/build_reference.py")


GATE, GATE_TEST = "src/rolecrawl/gate.py", "tests/test_gate.py"
SHOW_BODY = "Tier: Show\nCloses #1"


class TheChecklistsAreAnswered(unittest.TestCase):
    """A pull request ticks the checklist of each area it touches, or says why it does not apply."""

    def owed(self, *paths: str, boxes: str = "", **kwargs: Any) -> list[str]:
        """The areas a fix still owes, by name, as the messages give them."""
        found = errors(change("fix(gate): x", *paths, body=SHOW_BODY, boxes=boxes, **kwargs))
        return re.findall(r"This change touches .*? \(([^()]+)\)\. Go through", found)

    def test_an_empty_template_fails_and_a_filled_one_passes(self) -> None:
        paths = (GATE, GATE_TEST, "docs/how-it-works.md")
        template = (files.ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
        self.assertEqual(self.owed(*paths, boxes=template), ["Code and tests", "Documentation"])
        filled = template.replace("[ ] Code and tests", "[x] Code and tests").replace(
            "[ ] Documentation", "[X] Documentation"
        )
        self.assertEqual(self.owed(*paths, boxes=filled), [])
        self.assertEqual(self.owed(*paths, boxes=filled.replace("\n", "\r\n")), [])  # as GitHub sends it

    def test_the_message_names_the_file_the_checklist_and_the_line_to_tick(self) -> None:
        c = change("fix(gate): x", GATE, GATE_TEST, body=SHOW_BODY, boxes="- [ ] Code and tests")
        self.assertEqual(
            errors(c),
            "This change touches src/rolecrawl/gate.py, tests/test_gate.py (Code and tests). Go through "
            "docs/development/checklists/code.md, then tick 'Code and tests' in the pull request. If it does not "
            "apply, say why after its name or on an indented line below, such as '- [ ] Code and tests: typo fix'. "
            "'N/A' or 'does not apply' alone gives no reason.",
        )
        missing = errors(change("fix(gate): x", GATE, GATE_TEST, body=SHOW_BODY, boxes=""))
        self.assertIn("Its line is missing: add '- [x] Code and tests' to the body.", missing)

    def test_a_true_reason_answers_an_empty_box_however_short(self) -> None:
        for line in (
            "- [ ] Code and tests: only a comment changes",
            "* [ ] **Code and tests** (a renamed file, nothing else)",
            "- [ ] Code and tests: typo fix",
            "- [ ] Code and tests: renamed file",
            "- [ ] Code and tests: N/A, comments only",
            "- [ ] `Code and tests`: typo fix",
            "- [x] `Code and tests`",
            "- [ ] Code and tests\n  typo fix",
            "- [ ] Code and tests:\r\n  - only a comment\r\n    changes\r\n",
        ):
            with self.subTest(line):
                self.assertEqual(self.owed(GATE, GATE_TEST, boxes=line), [])

    def test_a_stock_phrase_or_no_box_does_not_answer(self) -> None:
        for line in (
            "- [ ] Code and tests",
            "- [ ] Code and tests: n/a",
            "- [ ] Code and tests: N/A - n/a",
            "- [ ] Code and tests: does not apply",
            "- [ ] Code and tests: this doesn\u2019t apply.",
            "- [ ] Code and tests: not applicable, not relevant",
            "- [ ] Code and tests: tbd tbd tbd",
            "- [ ] Code and tests\n  n/a",
            "- [ ] Code and tests\n  - [ ] Documentation: typo fix",
            "- [ ] Code and tests\n\nThis paragraph is about something else.",
            "- [x] ~~Code and tests~~",
            "- [ ] Code and tests <!-- say why it does not apply -->",
            "<!-- - [x] Code and tests -->",
            "- [x] Code and testsuites",
            "Code and tests: gone through in full",
        ):
            with self.subTest(line):
                self.assertEqual(self.owed(GATE, GATE_TEST, boxes=line), ["Code and tests"])

    def test_every_tier_owes_them_but_the_bots_pull_requests_do_not(self) -> None:
        ship = change("docs: x", "README.md", body="Tier: Ship", boxes="")
        self.assertIn("(Documentation)", errors(ship))
        release = change("chore(main): release 9.9.9", "CHANGELOG.md", boxes="", head_ref=cc.RELEASE_BRANCH)
        self.assertEqual(errors(release), "")
        bump = change(
            "build(deps): x", "requirements/lint.txt", boxes="", head_ref="dependabot/pip/x", author=cc.DEPENDABOT
        )
        self.assertEqual(errors(bump), "")

    def in_code(self, before: str, after: str, path: str = GATE) -> list[str]:
        """What a change to one module's source owes, besides the code checklist."""
        owed = self.owed(path, GATE_TEST, fork_file={path: before}.get, head_file={path: after}.get)
        return [name for name in owed if name != "Code and tests"]

    def test_a_changed_sentence_in_any_module_is_terminal_output(self) -> None:
        said, reworded = 'X = "No role matches that name."\n', 'X = "No role has that name."\n'
        self.assertEqual(self.in_code(said, reworded), ["Terminal output and commands"])
        self.assertEqual(self.in_code("", said), ["Terminal output and commands"])
        for module in ("roles", "notify", "settings"):  # each stops a command, or logs to the terminal
            with self.subTest(module):
                owed = self.in_code(said, reworded, f"src/rolecrawl/{module}.py")
                self.assertIn("Terminal output and commands", owed)

    def test_words_for_the_notes_alone_are_not_terminal_output_but_a_log_line_is(self) -> None:
        path = "src/rolecrawl/publish.py"
        note = self.in_code('X = "No new roles fit today."\n', 'X = "No roles fit your skills today."\n', path)
        self.assertEqual(note, ["Vault writes and sync safety", "The board, notes and alerts"])
        logged = self.in_code('log.info("not added: %s", x)\n', 'log.info("left out: %s", x)\n', path)
        self.assertIn("Terminal output and commands", logged)

    def test_code_nobody_reads_as_text_is_not_terminal_output(self) -> None:
        for before, after in (
            ("X = 1\n", "X = 2\n"),
            ('X = "status"\n', 'X = "state"\n'),
            ('X = r"(?i)\\bfully remote\\b"\n', 'X = r"(?i)\\bremote (?:only|first)\\b"\n'),
            ('def f():\n    """Say what this one does."""\n', 'def f():\n    """Say what that one does."""\n'),
            ("# a comment of several words\n", "# another comment of several words\n"),
            ('X = "No role matches that name."\n', '\n\nX = (\n    "No role matches that name."\n)\n'),
        ):
            with self.subTest(after):
                self.assertEqual(self.in_code(before, after), [])

    def test_a_help_text_from_the_docstring_and_a_new_option_are_terminal_output(self) -> None:
        command = '"""Sort the roles again."""\nap = ui.parser(__doc__.split("\\n\\n")[0])\n'
        self.assertEqual(self.in_code(command, command.replace("again", "twice")), ["Terminal output and commands"])
        self.assertEqual(
            self.in_code(command, command + 'ap.add_argument("--all")\n'), ["Terminal output and commands"]
        )

    def test_a_new_request_or_vault_write_in_any_module_touches_its_area(self) -> None:
        self.assertEqual(self.in_code("", "web.get(url)\n"), ["Fetching and site terms"])
        self.assertEqual(self.in_code("", "write_note(path, text)\n"), ["Vault writes and sync safety"])
        self.assertEqual(self.in_code("", "llm.ask(prompt)\n"), ["Prompts and golden cases"])
        self.assertEqual(self.in_code("", "settings.get(key)\n"), [])

    def test_a_call_inside_the_module_that_defines_it_counts_by_its_full_name(self) -> None:
        before = "def ask(prompt):\n    pass\n\n\ndef light():\n    ask(1)\n"
        owed = self.in_code(before, before.replace("ask(1)", "ask(2)"), "src/rolecrawl/research.py")
        self.assertEqual(owed, ["Prompts and golden cases", "Personal data"])

    def test_the_code_that_defines_what_an_area_protects_touches_it(self) -> None:
        for module, code, area in (
            ("vault_files", "def write_note(path, text):\n    pass\n", "Vault writes and sync safety"),
            ("connections", "def is_public(address):\n    pass\n", "Fetching and site terms"),
            ("job_boards", "SLUGS = {}\n", "Fetching and site terms"),
            ("pace", "SLOWER = 4\n", "Fetching and site terms"),
            ("settings_file", "def config():\n    pass\n", "Settings and migration"),
            ("files", "def replace(src, dst):\n    pass\n", "Vault writes and sync safety"),
            ("names", 'APPLIED = "Applied"\n', "The board, notes and alerts"),
            ("llm", "def writing(prompt):\n    pass\n", "Personal data"),
            ("ai", "PROVIDERS = {'new': Provider(name='new', url='https://ai.example')}\n", "Personal data"),
            ("ai_program", "def run(command):\n    pass\n", "Personal data"),
            ("ai_anthropic", "def send(request):\n    pass\n", "Personal data"),
            ("ai_new", "def ask(question):\n    pass\n", "Personal data"),
            ("notify", "def send(cfg, title):\n    pass\n", "Personal data"),
            ("files", "def load_env():\n    pass\n", "Personal data"),
            ("research", "LIGHT_SCHEMA: dict = {}\n", "Prompts and golden cases"),
        ):
            with self.subTest(module=module, area=area):
                self.assertIn(area, self.in_code("", code, f"src/rolecrawl/{module}.py"))

    def test_a_change_beside_a_definition_does_not_touch_its_area(self) -> None:
        before = 'def write_note(path, text):\n    """Save it."""\n    save(path)\n\nX = 1\n'
        after = 'X = 2\n\n# moved\ndef write_note(path, text):\n    """Save the note."""\n    save(path)\n'
        self.assertEqual(self.in_code(before, after, "src/rolecrawl/vault_files.py"), [])
        self.assertEqual(self.in_code("", "def write_note(path, text):\n    pass\n"), [])  # another module's own

    def test_text_that_only_moves_between_modules_is_no_change(self) -> None:
        said, other = 'X = "No role matches that name."\n', "src/rolecrawl/pay.py"
        before, after = {GATE: said, other: ""}, {GATE: "", other: said}
        owed = self.owed(GATE, other, GATE_TEST, fork_file=before.get, head_file=after.get)
        self.assertEqual(owed, ["Code and tests"])

    def test_code_that_does_not_parse_is_judged_by_its_path_alone(self) -> None:
        self.assertEqual(self.in_code("def (:\n", "def (((:\n"), [])

    def test_a_new_kind_of_file_fails_until_the_pull_request_gives_it_an_area(self) -> None:
        def adds(own: str) -> str:
            head = {cc.AREAS_FILE: own}.get
            return errors(change("fix(gate): x", GATE, GATE_TEST, "web/app.js", body=SHOW_BODY, head_file=head))

        self.assertIn("web/app.js has no area in scripts/areas.toml", adds(""))
        self.assertIn("web/app.js has no area", adds("not = [toml"))
        web = '[[area]]\nname = "Web pages"\nchecklist = "web.md"\npaths = ["web/*.js"]\n'
        self.assertIn("then tick 'Web pages'", adds(web))
        self.assertNotIn("has no area", adds(web))

    def test_a_pull_request_cannot_take_a_known_file_out_of_its_area(self) -> None:
        loose = '[[area]]\nname = "Anything"\nchecklist = "x.md"\npaths = ["src/rolecrawl/*.py", "tests/*.py"]\n'
        self.assertEqual(self.owed(GATE, GATE_TEST, head_file={cc.AREAS_FILE: loose}.get), ["Code and tests"])


class SafeOutput(unittest.TestCase):
    """Text from the pull request can't become a workflow command when the script prints it."""

    def test_newlines_and_double_colons_are_neutralised(self) -> None:
        said = cc.safe("x\n::set-output name=a::b\r::error::y")
        self.assertNotIn("\n", said)
        self.assertNotIn("\r", said)
        self.assertNotIn("::", said)


def git_in(tmp: str) -> Callable[..., str]:
    # Without git's own variables: a commit hook sets GIT_INDEX_FILE and the like for the real repository.
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

    def git(*args: str) -> str:
        command = ["git", "-C", tmp, "-c", "commit.gpgsign=false", *args]
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
            env=clean,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        ).stdout.strip()

    git("init", "-q", "-b", "main")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Test")
    return git


def run_script(tmp: str, base: str, head: str, title: str, body: str) -> subprocess.CompletedProcess[str]:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env = clean | {"PR_TITLE": title, "PR_BODY": body + TICKED}
    return subprocess.run(
        [sys.executable, str(files.ROOT / "scripts" / "check_change.py"), "--base", base, "--head", head],
        cwd=tmp,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


def workflow_step(name: str) -> str:
    """The shell script of one step of change-rules.yml, read from the text: the standard library has no YAML."""
    lines = (files.ROOT / ".github" / "workflows" / "change-rules.yml").read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"- name: {name}")
    run = next(i for i in range(start, len(lines)) if lines[i].strip() == "run: |")
    indent = len(lines[run]) - len(lines[run].lstrip()) + 2
    script = []
    for line in lines[run + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        script.append(line[indent:])
    return "\n".join(script) + "\n"


class FromGit(unittest.TestCase):
    """The script reads a real pull request from git: run end to end on a throwaway repository."""

    def test_it_fails_a_feat_without_tests_or_docs_and_passes_once_they_are_added(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo, git = Path(tmp), git_in(tmp)
            (repo / "src" / "rolecrawl").mkdir(parents=True)
            (repo / "src" / "rolecrawl" / "gate.py").write_text("X = 1\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-q", "-m", "chore: start")
            base = git("rev-parse", "HEAD")
            (repo / "src" / "rolecrawl" / "gate.py").write_text("X = 2\n", encoding="utf-8")
            git("commit", "-qam", "feat(gate): x")
            head = git("rev-parse", "HEAD")

            bad = run_script(tmp, base, head, "feat(gate): x", "Tier: Show\nCloses #1")
            self.assertEqual(bad.returncode, 1)
            self.assertIn("needs its tests", bad.stdout)
            self.assertIn("needs its docs", bad.stdout)

            (repo / "tests").mkdir()
            (repo / "tests" / "test_gate.py").write_text("", encoding="utf-8")
            (repo / "README.md").write_text("X is 2.\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-q", "-m", "test(gate): x")
            head = git("rev-parse", "HEAD")
            good = run_script(tmp, base, head, "feat(gate): x", "Tier: Show\nCloses #1")
            self.assertEqual(good.returncode, 0, good.stdout)
            self.assertIn("Tier: Show", good.stdout)

    def test_a_moved_or_deleted_path_counts_under_its_old_name_and_spaces_survive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo, git = Path(tmp), git_in(tmp)
            (repo / ".github" / "workflows").mkdir(parents=True)
            (repo / ".github" / "workflows" / "ci.yml").write_text("on: push\n" * 20, encoding="utf-8")
            (repo / "docs").mkdir()
            (repo / "docs" / "a page.md").write_text("x\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-q", "-m", "chore: start")
            base = git("rev-parse", "HEAD")
            git("mv", ".github/workflows/ci.yml", "docs/ci.yml")
            (repo / "docs" / "a page.md").write_text("y\n", encoding="utf-8")
            git("commit", "-qam", "docs: move")
            head = git("rev-parse", "HEAD")
            out = run_script(tmp, base, head, "docs: move", "Tier: Ship").stdout
            self.assertIn("Tier: Ask", out)
            self.assertIn(".github/workflows/ci.yml", out)

            paths = cc.changed(base, head, cwd=tmp)
            self.assertIn("docs/a page.md", paths[0])

    def test_tables_are_compared_with_the_branch_point_not_the_base_branch_tip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo, git = Path(tmp), git_in(tmp)
            (repo / "src" / "rolecrawl").mkdir(parents=True)
            settings = repo / "src" / "rolecrawl" / "settings.py"
            settings.write_text('SETTINGS = {"a": S("text", "x", "a")}\n', encoding="utf-8")
            (repo / "README.md").write_text("x\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-q", "-m", "chore: start")
            git("checkout", "-q", "-b", "topic")
            (repo / "README.md").write_text("y\n", encoding="utf-8")
            git("commit", "-qam", "docs: reword")
            git("checkout", "-q", "main")
            settings.write_text('SETTINGS = {"a": S("text", "x", "a"), "b": S("text", "y", "b")}\n', encoding="utf-8")
            git("commit", "-qam", "feat: add b")
            out = run_script(tmp, git("rev-parse", "main"), git("rev-parse", "topic"), "docs: reword", "Tier: Ship")
            self.assertEqual(out.returncode, 0, out.stdout)
            self.assertIn("Tier: Ship", out.stdout)

    @posix_only("contributor tooling: the workflow step runs with bash on Linux")
    def test_a_note_accepted_on_the_base_after_the_branch_point_is_found(self) -> None:
        # The workflow's own step, on a pull request checked out before the maintainer accepted its note on
        # main, judged by a base checkout made after. The event's base.sha would still be the old main.
        with tempfile.TemporaryDirectory() as tmp:
            clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            origin, pr, judge = Path(tmp) / "origin", Path(tmp) / "pr", Path(tmp) / "judge"
            origin.mkdir()
            git = git_in(str(origin))
            (origin / "scripts").mkdir()
            for script in ("check_change.py", "check_commit_msg.py", "areas.toml"):
                shutil.copy(files.ROOT / "scripts" / script, origin / "scripts" / script)
            (origin / NOTE).parent.mkdir(parents=True)
            (origin / NOTE).write_text(PROPOSED, encoding="utf-8")
            (origin / "AGENTS.md").write_text("x\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-q", "-m", "chore: start")
            stale = git("rev-parse", "HEAD")
            git("checkout", "-q", "-b", "topic")
            (origin / "AGENTS.md").write_text("y\n", encoding="utf-8")
            git("commit", "-qam", "docs: x")
            head = git("rev-parse", "HEAD")
            git("checkout", "-q", "main")
            subprocess.run(["git", "clone", "-q", str(origin), str(pr)], check=True, env=clean, timeout=60)
            (origin / NOTE).write_text(ACCEPTED, encoding="utf-8")
            git("commit", "-qam", "docs: accept the note")
            subprocess.run(
                ["git", "clone", "-q", "-b", "main", str(origin), str(judge)], check=True, env=clean, timeout=60
            )

            step = Path(tmp) / "step.sh"
            step.write_text(workflow_step("Check the tier and what it owes"), encoding="utf-8")
            env = clean | {
                "PR_TITLE": "docs: x",
                "PR_BODY": ASK_BODY + TICKED,
                "BASE_REF": "main",
                "BASE_SHA": stale,  # what the event says, which the step must not trust
                "HEAD_SHA": head,
            }
            out = subprocess.run(
                ["bash", "--noprofile", "--norc", "-eo", "pipefail", str(step)],
                cwd=pr,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("Tier: Ask", out.stdout)
            self.assertIn("Fetching", out.stdout)  # the pull request's checkout predates the accepted note

    @posix_only("the check runs on Linux in CI, and Windows refuses a line break or : in a file name")
    def test_a_path_cant_print_a_workflow_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo, git = Path(tmp), git_in(tmp)
            (repo / "README.md").write_text("x\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-q", "-m", "chore: start")
            base = git("rev-parse", "HEAD")
            (repo / "scripts").mkdir()
            (repo / "scripts" / "a\n::warning::injected").write_text("x\n", encoding="utf-8")
            git("add", ".")
            git("commit", "-q", "-m", "chore: x")
            out = run_script(tmp, base, git("rev-parse", "HEAD"), "chore: x", "Tier: Ship").stdout
            self.assertIn("Tier: Ask", out)
            for line in out.splitlines():
                with self.subTest(line=line):
                    self.assertFalse(line.lstrip().startswith("::") and not line.startswith("::error::"))


class TheWorkflowFile(unittest.TestCase):
    """CI judges a pull request with the base branch's copy of the script, read-only."""

    text = (files.ROOT / ".github" / "workflows" / "change-rules.yml").read_text(encoding="utf-8")

    def test_it_runs_on_pull_request_with_read_only_permissions(self) -> None:
        self.assertRegex(self.text, r"(?m)^on:\n  pull_request:\n")
        self.assertNotRegex(self.text, r"(?m)^\s*pull_request_target:")
        self.assertRegex(self.text, r"(?m)^permissions:\n  contents: read")
        for uses in re.findall(r"uses: (\S+)", self.text):
            with self.subTest(uses):
                self.assertRegex(uses, r"@[0-9a-f]{40}$")
        self.assertEqual(self.text.count("persist-credentials: false"), self.text.count("actions/checkout@"))

    def test_it_runs_the_base_copy_of_the_script(self) -> None:
        run = self.text.split("run: |", 1)[1]
        self.assertIn("judge/scripts/check_change.py", run)
        self.assertIn("python3 -I ../judge/scripts/check_change.py", run)

    def test_it_judges_against_the_base_branch_as_it_is_now_not_the_events_old_commit(self) -> None:
        # base.sha is the base branch at the pull request's last push, and a re-run or an edit keeps it.
        self.assertNotRegex(self.text, r"\$\{\{\s*github\.event\.pull_request\.base\.sha")
        judge, pr = self.text.index("path: judge"), self.text.index("path: pr")
        checkout = self.text[self.text.rindex("uses: actions/checkout@", 0, judge) : pr]
        self.assertIn("ref: ${{ github.event.pull_request.base.ref }}", checkout)
        self.assertLess(judge, pr, "check the base out first, so the pull request's fetch holds its commit")
        run = self.text.split("run: |", 1)[1]
        self.assertIn("base=$(git -C ../judge rev-parse HEAD)", run)
        self.assertIn('--base "$base"', run)

    def test_it_fetches_the_base_commit_when_the_pull_requests_checkout_lacks_it(self) -> None:
        run = self.text.split("run: |", 1)[1]
        self.assertIn('git cat-file -e "$commit^{commit}"', run)
        self.assertIn('git fetch --no-tags --quiet origin "$commit"', run)
        self.assertIn('git merge-base "$base" "$HEAD_SHA"', run)

    def test_pull_request_text_reaches_the_script_only_through_env(self) -> None:
        run = self.text.split("run: |", 1)[1]
        self.assertNotIn("${{", run)
        for name in ("PR_HEAD_REPO", "PR_BASE_REPO", "PR_NUMBER", "BASE_REF", "HEAD_SHA"):
            with self.subTest(name):
                self.assertIn(f"{name}: ${{{{", self.text)


def phrases(cell: str) -> list[str]:
    """The items of a list written in prose: 'a, b, c or d.' gives a, b, c and d."""
    return [p.strip() for p in re.split(r", (?:or |and )?| and (?=a )", cell.strip().rstrip(".")) if p.strip()]


S = 'SETTINGS = {"a": S("text", "x", "a")}\n'
# Each thing the pages call Ask tier, with changes that are that thing. The script must make each Ask.
EXAMPLES: dict[str, list[Any]] = {
    "a new command or setting": [
        change("feat(cli): x", tables={"COMMANDS": ({}, {"add": "x"})}),
        change("fix: x", tables={"SETTINGS": ({}, {"b": "x"})}),
    ],
    "a prompt or a schema the ai answers in": [
        change("fix: x", "src/rolecrawl/prompts/review.md"),
        change("fix: x", schemas={"SCHEMA": ("a", "b")}),
    ],
    "a status or role property": [
        change("fix: x", tables={"STATUSES": ({}, {"Waiting": ""})}),
        change("fix: x", tables={"PROPERTIES": ({}, {"salary": ""})}),
    ],
    "a new job source": [change("feat: x", "src/rolecrawl/collect.py")],
    "a feat that fetches": [change("feat: x", "src/rolecrawl/direct.py")],
    "a dependency": [change("build: x", pyproject=({"project": {}}, {"project": {"dependencies": ["x"]}}))],
    "a workflow or check": [
        change("ci: x", ".github/workflows/ci.yml"),
        change("chore: x", "scripts/check_change.py"),
        change("test: x", "tests/test_check_change.py"),
        change("chore: x", ".claude/hooks/check-before-stop.sh"),
        change("chore: x", pyproject=({"tool": {"coverage": {"fail_under": 65}}}, {"tool": {}})),
    ],
    "a breaking change": [change("fix!: x")],
    "a convention": [change("docs: x", "AGENTS.md"), change("docs: x", "docs/development/workflow.md")],
    "a prompt": [change("fix: x", "src/rolecrawl/prompts/review.md")],
    "a workflow": [change("ci: x", ".github/workflows/ci.yml")],
}


class TheWorkflowPageAgrees(unittest.TestCase):
    """The workflow page, the checklists, AGENTS.md and CONTRIBUTING.md describe the rules the script applies."""

    page = (files.ROOT / "docs" / "development" / "workflow.md").read_text(encoding="utf-8")

    def test_every_ask_path_and_fetching_module_is_named_on_the_page(self) -> None:
        for path in (*cc.ASK_PATHS, *cc.FETCHING, *cc.ASKS_THE_USER):
            with self.subTest(path):
                self.assertIn(f"`{path}`", self.page)

    def test_every_path_that_needs_a_golden_run_is_named_on_the_page(self) -> None:
        line = next(ln for ln in self.page.splitlines() if "has a golden run" in ln)
        for path in cc.GOLDEN_PATHS:
            with self.subTest(path):
                name = path.removeprefix("src/rolecrawl/")
                self.assertTrue(
                    f"`{path}`" in line
                    or f"`{name}`" in line
                    or (name == "prompts/review.md" and "review prompt" in line)
                )

    def test_every_table_and_schema_the_script_reads_is_named_on_the_page(self) -> None:
        for name in (*(n for _, n, _ in cc.TABLES), *(n for _, n in cc.SCHEMAS)):
            with self.subTest(name):
                self.assertIn(f"`{name}`", self.page)

    def test_the_ship_types_match(self) -> None:
        line = next(ln for ln in self.page.splitlines() if ln.startswith("| Ship |"))
        self.assertEqual(sorted(re.findall(r"`(\w+)`", line)), sorted(cc.SHIP_TYPES))

    def test_every_example_of_ask_the_pages_give_is_ask_to_the_script(self) -> None:
        for name, examples in EXAMPLES.items():
            for example in examples:
                with self.subTest(name, paths=example.paths):
                    self.assertEqual(tier_of(example), "Ask")

    def test_each_list_of_ask_changes_names_only_what_the_script_makes_ask(self) -> None:
        agents = (files.ROOT / "AGENTS.md").read_text(encoding="utf-8")
        contributing = (files.ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
        lists = {
            "AGENTS.md": next(ln for ln in agents.splitlines() if ln.startswith("| Ask |")).split("|")[2],
            "workflow.md": next(ln for ln in self.page.splitlines() if ln.startswith("| Ask |")).split("|")[3],
            "CONTRIBUTING.md": re.search(r"Ask \(([^)]*)\)", contributing).group(1),  # type: ignore[union-attr]
        }
        for page, cell in lists.items():
            # What the author must raise by hand is said in its own sentence, with "yourself".
            said = cell.split(". ")[0].split(": ", 1)[-1]
            for item in phrases(said):
                with self.subTest(page=page, item=item):
                    self.assertIn(item.lower(), EXAMPLES, "add an example of it to EXAMPLES, or reword the page")

    def test_a_checklist_calls_ask_only_what_the_script_does_or_tells_the_author_to_raise_it(self) -> None:
        pages = [
            *(files.ROOT / "docs" / "development" / "checklists").glob("*.md"),
            files.ROOT / "AGENTS.md",
            files.ROOT / "docs" / "development" / "decisions" / "0001-a-tiered-workflow-for-every-change.md",
        ]
        for page in pages:
            text = page.read_text(encoding="utf-8")
            for sentence in re.split(r"(?<=[.!?])\s+", text):
                if "Ask tier" not in sentence:
                    continue
                with self.subTest(page=page.name, sentence=sentence[:80]):
                    self.assertTrue(
                        "yourself" in sentence or "at least" in sentence or any(k in sentence.lower() for k in CLAIMED),
                        "say the script makes it Ask (and add it to CLAIMED with an example), or that the author raises it",
                    )


# The phrases a checklist may call Ask tier on the script's word, each with an example the script makes Ask.
CLAIMED: dict[str, list[Any]] = {
    "a change to a file in `src/rolecrawl/prompts/`, a schema the ai answers in, `llm.py`, an ai's module or a model setting": [
        change("fix: x", "src/rolecrawl/prompts/research.md"),
        change("fix: x", schemas={"LIGHT_SCHEMA": ("a", "b")}),
        change("refactor: x", "src/rolecrawl/llm.py"),
        change("refactor: x", "src/rolecrawl/ai_program.py"),
        change("fix: x", tables={"SETTINGS": ({"review_model": "a"}, {"review_model": "b"})}),
    ],
    "a new setting": [change("fix: x", tables={"SETTINGS": ({}, {"b": "x"})})],
    "a new command": [change("feat(cli): x", tables={"COMMANDS": ({}, {"add": "x"})})],
    "a `feat` in a module that fetches, and any change to `data/hosts.toml`": [
        change("feat: x", "src/rolecrawl/liveness.py"),
        change("fix: x", "src/rolecrawl/data/hosts.toml"),
    ],
    "everything but the commit message": [
        change("build: x", pyproject=({"project": {"name": "a"}}, {"project": {"name": "b"}})),
        change("build: x", "Dockerfile"),
        change("chore: x", ".github/dependabot.yml"),
        change("chore: x", ".pre-commit-config.yaml"),
        change("chore: x", ".claude/settings.json"),
    ],
    "the checks themselves": [
        change("chore: x", "scripts/check_change.py"),
        change("ci: x", ".github/workflows/change-rules.yml"),
        change("chore: x", ".claude/hooks/check-before-stop.sh"),
        change("test: x", "tests/test_documentation.py"),
        change("chore: x", pyproject=({"tool": {"ruff": {"line-length": 120}}}, {"tool": {}})),
    ],
}


class TheChecklistsAgree(unittest.TestCase):
    def test_every_claim_a_checklist_makes_is_ask_to_the_script(self) -> None:
        for claim, examples in CLAIMED.items():
            for example in examples:
                with self.subTest(claim[:40], paths=example.paths):
                    self.assertEqual(tier_of(example), "Ask")
