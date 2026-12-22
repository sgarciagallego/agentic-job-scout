"""Tests for the agents' setup: the skills, the subagents and the Claude Code hooks (docs/development/workflow.md)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from rolecrawl import files

from .support import posix_only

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

    @posix_only("contributor tooling: Git for Windows checks links out as plain files")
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

    def test_the_verifier_has_a_hook_that_lets_it_run_only_the_sandbox(self) -> None:
        text = (CLAUDE / "agents" / "verifier.md").read_text(encoding="utf-8")
        head = text.split("\n---\n", 1)[0]
        self.assertRegex(head, r"(?s)hooks:\n  PreToolUse:\n    - matcher: \"?Bash\"?\n.*only-the-sandbox\.py")

    @posix_only("Windows has no file modes")
    def test_the_sandbox_can_be_run(self) -> None:
        self.assertTrue((ROOT / "scripts" / "sandboxed.sh").stat().st_mode & 0o111)


class OnlyTheSandbox(unittest.TestCase):
    """The verifier's hook refuses every shell command but scripts/sandboxed.sh with plain arguments."""

    hook = CLAUDE / "hooks" / "only-the-sandbox.py"

    def refused(self, command: str, cwd: Path = ROOT) -> bool:
        event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
        done = subprocess.run(
            [sys.executable, str(self.hook)],
            input=json.dumps(event),
            capture_output=True,
            text=True,
            check=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        return bool(done.stdout) and json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"

    def test_commands_through_the_sandbox_are_allowed(self) -> None:
        for command in (
            "scripts/sandboxed.sh run --dry-run --no-review",
            "./scripts/sandboxed.sh calibrate --help",
            f"{ROOT.as_posix()}/scripts/sandboxed.sh init",  # as a shell command writes it, on any system
            "SANDBOX_SECONDS=60 scripts/sandboxed.sh run --source 'Acme Ltd'",
        ):
            with self.subTest(command):
                self.assertFalse(self.refused(command))
        self.assertFalse(self.refused("../scripts/sandboxed.sh run", cwd=ROOT / "docs"))

    def test_anything_else_is_refused(self) -> None:
        for command in (
            "./rolecrawl run",
            "rolecrawl run",
            "cat /etc/passwd",
            "bash scripts/sandboxed.sh run",
            "scripts/sandboxed.sh run; ./rolecrawl run",
            "scripts/sandboxed.sh run && ./rolecrawl run",
            "scripts/sandboxed.sh run | sh",
            "scripts/sandboxed.sh $(./rolecrawl run)",
            "scripts/sandboxed.sh `./rolecrawl run`",
            "scripts/sandboxed.sh run > README.md",
            "scripts/sandboxed.sh run\n./rolecrawl run",
            "PATH=/tmp scripts/sandboxed.sh run",
            "/elsewhere/scripts/sandboxed.sh run",
            "",
        ):
            with self.subTest(command):
                self.assertTrue(self.refused(command))


@unittest.skipUnless(
    shutil.which("unshare") and subprocess.run(["unshare", "-rn", "true"], check=False, timeout=60).returncode == 0,
    "unshare -rn isn't available here",
)
class Sandbox(unittest.TestCase):
    """scripts/sandboxed.sh reports what a command wrote, in the throwaway home and in the project folder."""

    def test_it_lists_writes_in_the_home_and_in_the_project_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            subprocess.run(["git", "init", "-q"], cwd=project, check=True, env=clean, timeout=60)
            (project / "scripts").mkdir()
            (project / "tests").mkdir()
            shutil.copy(ROOT / "scripts" / "sandboxed.sh", project / "scripts" / "sandboxed.sh")
            (project / "tests" / "config.toml").write_text("", encoding="utf-8")
            (project / ".gitignore").write_text("state/\n", encoding="utf-8")
            # A stand-in for ./rolecrawl that writes where it shouldn't: the project folder, ignored or not.
            launcher = project / "rolecrawl"
            launcher.write_text(
                '#!/bin/sh\ncd "$(dirname "$0")"\nmkdir -p state\necho x >state/seen.json\necho x >stray.txt\n'
                'echo x >"$XDG_DATA_HOME/kept.json"\n',
                encoding="utf-8",
            )
            launcher.chmod(0o755)
            done = subprocess.run(
                ["bash", str(project / "scripts" / "sandboxed.sh"), "run"],
                env=clean,
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            home_part, project_part = done.stdout.split("Changed in the project folder:")
            self.assertIn("~/.local/share/kept.json", home_part)
            self.assertIn("stray.txt", project_part)
            self.assertIn("state/seen.json", project_part)
            self.assertNotIn("sandboxed.sh", project_part)  # there before the command ran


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
            [sys.executable, str(self.hook)],
            input=json.dumps(event),
            capture_output=True,
            text=True,
            check=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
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

    def test_the_stop_hooks_limit_ends_before_claude_code_cancels_it(self) -> None:
        settings = json.loads((CLAUDE / "settings.json").read_text(encoding="utf-8"))
        allowed = settings["hooks"]["Stop"][0]["hooks"][0]["timeout"]
        script = (CLAUDE / "hooks" / "check-before-stop.sh").read_text(encoding="utf-8")
        limit = re.search(r"^limit=(\d+)$", script, re.M)
        assert limit, "the script sets its time limit as limit=<seconds>"
        self.assertLess(int(limit.group(1)), allowed, "the script's own limit must end before Claude Code cancels it")


# Stand-ins for the tools the Stop hook calls, each writing what it was asked to $LOG.
STUBS = {
    "systemd-run": """#!/bin/sh
if [ "$*" = "--user --scope -q true" ]; then exit "$SYSTEMD_RUN_WORKS"; fi
echo "systemd-run $*" >>"$LOG"
while [ $# -gt 0 ]; do case "$1" in -p) shift 2 ;; -*) shift ;; *) break ;; esac; done
exec "$@"
""",
    # A user manager with one failed unit says "degraded" and exits non-zero, yet runs scopes fine.
    "systemctl": "#!/bin/sh\necho degraded\nexit 1\n",
    "timeout": '#!/bin/sh\necho "timeout $1" >>"$LOG"\nshift\nexec "$@"\n',
}
# Who started it: from /proc on Linux, and from ps where there is no /proc, as on macOS.
PRE_COMMIT = """import os, pathlib, subprocess, sys
proc = pathlib.Path(f"/proc/{os.getppid()}/cmdline")
if proc.exists():
    parent = proc.read_bytes().replace(b"\\0", b" ").decode()
else:
    ps = [@PS@, "-ww", "-o", "args=", "-p", str(os.getppid())]
    parent = subprocess.run(ps, capture_output=True, text=True, encoding="utf-8", check=False).stdout
with open(os.environ["LOG"], "a", encoding="utf-8") as log:
    log.write(f"pre-commit, started by: {parent}\\n")
print("ruff check.....Failed")
sys.exit(1)
"""


@posix_only("contributor tooling: the bash Stop hook")
class StopHook(unittest.TestCase):
    """The Stop hook runs the checks under a time limit on every path, capped where systemd can cap it."""

    def run_hook(self, *, systemd_run: bool | None, timeout: bool) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            project, stubs, tools = Path(tmp) / "project", Path(tmp) / "stubs", Path(tmp) / "tools"
            for folder in (project, stubs, tools):
                folder.mkdir()
            clean = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "ROLECRAWL_HEADLESS"))}
            subprocess.run(["git", "init", "-q"], cwd=project, check=True, env=clean, timeout=60)
            (project / "changed.txt").write_text("uncommitted\n", encoding="utf-8")
            names = [
                "systemctl",
                *(["systemd-run"] if systemd_run is not None else []),
                *(["timeout"] if timeout else []),
            ]
            for name in names:
                (stubs / name).write_text(STUBS[name], encoding="utf-8")
            script = PRE_COMMIT.replace("@PS@", repr(shutil.which("ps") or "ps"))
            (stubs / "pre-commit").write_text(f"#!{sys.executable}\n{script}", encoding="utf-8")
            for stub in stubs.iterdir():
                stub.chmod(0o755)
            # Only the tools the hook needs, so a real timeout or systemd-run on this machine can't stand in.
            for tool in ("sh", "bash", "cat", "git", "grep", "tail", "dirname", "python3"):
                found = shutil.which(tool)
                assert found, tool
                (tools / tool).symlink_to(found)
            log = Path(tmp) / "log"
            log.touch()
            env = clean | {
                "PATH": f"{stubs}:{tools}",
                "CLAUDE_PROJECT_DIR": str(project),
                "LOG": str(log),
                "SYSTEMD_RUN_WORKS": "0" if systemd_run else "1",
            }
            done = subprocess.run(
                [str(tools / "bash"), str(CLAUDE / "hooks" / "check-before-stop.sh")],
                input="{}",
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
                encoding="utf-8",
                errors="replace",
            )
            self.assertIn('"decision": "block"', done.stdout, done.stderr)
            return log.read_text(encoding="utf-8")

    def test_with_a_usable_user_manager_it_caps_the_checks_and_limits_their_time(self) -> None:
        log = self.run_hook(systemd_run=True, timeout=True)
        self.assertIn("systemd-run --user --scope", log)
        self.assertIn("timeout 280", log)

    def test_without_one_it_still_limits_their_time(self) -> None:
        for systemd_run in (False, None):  # systemd-run there but no user manager, or not there at all
            with self.subTest(systemd_run=systemd_run):
                log = self.run_hook(systemd_run=systemd_run, timeout=True)
                self.assertNotIn("systemd-run", log)
                self.assertIn("timeout 280", log)

    def test_without_gnu_timeout_python_limits_their_time(self) -> None:
        log = self.run_hook(systemd_run=None, timeout=False)
        self.assertIn("pre-commit, started by:", log)
        if sys.platform == "linux":
            self.assertRegex(log, r"(?s)started by: python3 -c .* 280 pre-commit run --all-files")
        else:  # ps names the interpreter's own file, as macOS's framework build has it, and shows newlines as \012
            self.assertRegex(log, r"(?s)started by: \S*[Pp]ython\S* -c .* 280 pre-commit run --all-files")


class TestsLeaveTheRepositoryAlone(unittest.TestCase):
    def test_git_variables_from_a_commit_hook_never_reach_a_test(self) -> None:
        # A commit hook runs the tests with GIT_DIR set; a test's `git init` elsewhere would then
        # re-initialise this repository instead and mark it bare.
        code = "import os, tests; print(sorted(k for k in os.environ if k.startswith('GIT_')))"
        env = {**os.environ, "GIT_DIR": "/nowhere/.git", "GIT_INDEX_FILE": "/nowhere/index"}
        done = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        self.assertEqual(done.stdout.strip(), "[]")
