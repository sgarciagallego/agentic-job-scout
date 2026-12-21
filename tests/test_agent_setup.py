"""Tests for the agents' setup: the skills, the subagents and the Claude Code hooks (docs/development/workflow.md)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from rolecrawl import files

ROOT = files.ROOT
SKILLS = ROOT / ".agents" / "skills"
CLAUDE = ROOT / ".claude"
# The fields the Agent Skills specification defines (agentskills.io/specification.md). Anything else is
# a single tool's extension, which another agent may refuse.
PORTABLE = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}


def front_matter(path: Path) -> dict[str, str]:
    """The simple `key: value` lines of a Markdown file's YAML front matter."""
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert m, f"{path} has no front matter"
    return dict(re.findall(r"^([\w-]+):\s*(.*)$", m.group(1), re.M))


class Skills(unittest.TestCase):
    """One portable skill per checklist, in .agents/skills/ for Codex and Copilot, linked from .claude/skills/."""

    def test_each_skill_uses_only_the_portable_fields_with_a_valid_name(self) -> None:
        for skill in SKILLS.iterdir():
            meta = front_matter(skill / "SKILL.md")
            with self.subTest(skill=skill.name):
                self.assertLessEqual(set(meta), PORTABLE)
                self.assertEqual(meta["name"], skill.name)
                self.assertRegex(meta["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertLessEqual(len(meta["name"]), 64)
                self.assertTrue(0 < len(meta["description"]) <= 1024)

    def test_claude_code_sees_every_skill_through_a_link_and_nothing_else(self) -> None:
        linked = {p.name for p in (CLAUDE / "skills").iterdir()}
        self.assertEqual(linked, {p.name for p in SKILLS.iterdir()})
        for name in linked:
            link = CLAUDE / "skills" / name
            with self.subTest(skill=name):
                self.assertTrue(link.is_symlink())
                self.assertEqual(link.resolve(), (SKILLS / name).resolve())

    def test_every_checklist_has_a_skill_that_points_at_it(self) -> None:
        texts = "\n".join(p.read_text(encoding="utf-8") for p in SKILLS.glob("*/SKILL.md"))
        for checklist in (ROOT / "docs" / "development" / "checklists").glob("*.md"):
            with self.subTest(checklist=checklist.name):
                self.assertIn(f"docs/development/checklists/{checklist.name}", texts)


class Subagents(unittest.TestCase):
    def test_each_subagent_has_a_name_a_description_and_listed_tools(self) -> None:
        for path in (CLAUDE / "agents").glob("*.md"):
            meta = front_matter(path)
            with self.subTest(agent=path.name):
                self.assertEqual(meta["name"], path.stem)
                self.assertTrue(meta["description"])
                self.assertTrue(meta["tools"])

    def test_the_reviewer_can_only_read(self) -> None:
        tools = {t.strip() for t in front_matter(CLAUDE / "agents" / "reviewer.md")["tools"].split(",")}
        self.assertEqual(tools, {"Read", "Grep", "Glob"})

    def test_the_verifier_runs_commands_only_through_the_sandbox(self) -> None:
        text = (CLAUDE / "agents" / "verifier.md").read_text(encoding="utf-8")
        self.assertIn("scripts/sandboxed.sh", text)
        self.assertTrue((ROOT / "scripts" / "sandboxed.sh").stat().st_mode & 0o111)


class NoPersonas(unittest.TestCase):
    """Checklists, skills and subagents give rules and steps, not a persona (OpenSSF's guide for AI code assistants)."""

    def test_no_instruction_file_tells_the_agent_who_it_is(self) -> None:
        paths = [
            *(ROOT / "docs" / "development" / "checklists").glob("*.md"),
            *SKILLS.glob("*/SKILL.md"),
            *(CLAUDE / "agents").glob("*.md"),
            ROOT / "AGENTS.md",
        ]
        for path in paths:
            text = re.sub(r'"[^"\n]*"|\u201c[^\u201d\n]*\u201d', "", path.read_text(encoding="utf-8"))
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertNotRegex(text, r"(?i)\b(you are an?|act as an?)\b")


class Hooks(unittest.TestCase):
    hook = CLAUDE / "hooks" / "refuse-generated-edits.py"

    def ask(self, event: dict[str, object]) -> str:
        done = subprocess.run(
            [sys.executable, str(self.hook)], input=json.dumps(event), capture_output=True, text=True, check=True
        )
        return done.stdout

    def test_a_hand_edit_to_a_generated_file_is_refused(self) -> None:
        for path in (
            "CHANGELOG.md",
            "src/rolecrawl/config.example.toml",
            str(ROOT / "src/rolecrawl/config.schema.json"),
        ):
            with self.subTest(path=path):
                out = json.loads(self.ask({"tool_name": "Edit", "tool_input": {"file_path": path}, "cwd": str(ROOT)}))
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_any_other_file_is_left_to_the_usual_permissions(self) -> None:
        self.assertEqual(self.ask({"tool_name": "Write", "tool_input": {"file_path": str(ROOT / "README.md")}}), "")
        self.assertEqual(
            self.ask(
                {"tool_name": "Write", "tool_input": {"file_path": str(ROOT.parent / "elsewhere" / "CHANGELOG.md")}}
            ),
            "",
        )

    def test_the_settings_run_it_before_every_edit(self) -> None:
        settings = json.loads((CLAUDE / "settings.json").read_text(encoding="utf-8"))
        entry = settings["hooks"]["PreToolUse"][0]
        self.assertEqual(set(entry["matcher"].split("|")), {"Edit", "Write", "MultiEdit", "NotebookEdit"})
        self.assertIn("refuse-generated-edits.py", entry["hooks"][0]["command"])

    def test_the_stop_hook_finishes_inside_the_time_claude_code_gives_it(self) -> None:
        settings = json.loads((CLAUDE / "settings.json").read_text(encoding="utf-8"))
        allowed = settings["hooks"]["Stop"][0]["hooks"][0]["timeout"]
        script = (CLAUDE / "hooks" / "check-before-stop.sh").read_text(encoding="utf-8")
        waits = [int(n) for n in re.findall(r"\btimeout (\d+)", script)]
        self.assertTrue(waits)
        self.assertLess(max(waits), allowed, "the script's own timeout must end before Claude Code cancels it")
