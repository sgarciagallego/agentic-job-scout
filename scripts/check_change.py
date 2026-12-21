#!/usr/bin/env python3
"""Work out a pull request's tier (Ship, Show or Ask) and check it owes nothing.

CI runs it on every pull request (see docs/development/workflow.md):
  python3 scripts/check_change.py --base <sha> --head <sha>

The title, body, branch and author come from the environment (PR_TITLE, PR_BODY, PR_HEAD_REF,
PR_AUTHOR), never from the command line, so nobody's text is ever run as part of a command.
Run it on your own branch before opening a pull request:
  PR_TITLE="fix(gate): ..." PR_BODY="$(cat body.md)" python3 scripts/check_change.py --base origin/main --head HEAD

The tier comes from the changed paths and the title's type, not from judgement. The rules,
and the paths behind each, are the tables below; workflow.md describes them, and a test
checks the two agree.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field

HEADER = re.compile(r"^(?P<type>\w+)(?:\((?P<scope>[^()]*)\))?(?P<bang>!)?: ")
SHIP_TYPES = ("docs", "chore", "style")
SRC = "src/rolecrawl/"

# A change to any of these is Ask tier: a prompt, a workflow or the checks themselves, the agents'
# instructions, the container, or a project convention. A design note in docs/development/decisions/
# is not: it is how an Ask change starts. `*` never crosses a `/`.
ASK_PATHS = (
    "src/rolecrawl/prompts/*",
    ".github/workflows/*",
    ".github/dependabot.yml",
    ".pre-commit-config.yaml",
    ".claude/settings.json",
    ".claude/hooks/*",
    ".claude/agents/*",
    ".claude/skills/*",
    ".agents/skills/*/*",
    "release-please-config.json",
    "Dockerfile",
    "AGENTS.md",
    "docs/development/*.md",
    "docs/development/checklists/*",
    "scripts/*",
)
# A feat touching one of these is Ask tier: it fetches from the network, or asks the user something.
FETCHING = ("common.py", "collect.py", "direct.py", "discover.py", "liveness.py", "data/hosts.toml")
ASKS_THE_USER = ("init.py",)
# A change to any of these needs a golden run on its pushed branch (docs/development/checklists/prompts.md).
GOLDEN_PATHS = ("src/rolecrawl/prompts/review.md", "src/rolecrawl/review.py", "src/rolecrawl/llm.py")
# Generated files: only their generator may change them.
GENERATED = {
    "src/rolecrawl/config.example.toml": ("src/rolecrawl/settings.py", "scripts/build_reference.py"),
    "src/rolecrawl/config.schema.json": ("src/rolecrawl/settings.py", "scripts/build_reference.py"),
}
# The code's own tables: (file, name, the docs page each new entry must appear in).
TABLES = (
    ("src/rolecrawl/cli.py", "COMMANDS", "docs/reference.md"),
    ("src/rolecrawl/settings.py", "SETTINGS", "docs/configuration.md"),
    ("src/rolecrawl/tracker.py", "STATUSES", "docs/reference.md"),
    ("src/rolecrawl/publish.py", "PROPERTIES", "docs/reference.md"),
)
PYPROJECT_DEPENDENCIES = ("dependencies", "optional-dependencies", "requires-python")
DECISION = re.compile(r"docs/development/decisions/(\d{4}-[a-z0-9-]+\.md)")
ISSUE = re.compile(r"(?:^|[\s(])#\d+\b|/issues/\d+\b")
TIER_LINE = re.compile(r"^\s*(?:[-*]\s*)?\**Tier:?\**:?\s*\**(Ship|Show|Ask)\b", re.I | re.M)
GOLDEN_LINE = re.compile(r"Golden run on `?([0-9a-f]{7,40})`?", re.I)
ORDER = {"Ship": 0, "Show": 1, "Ask": 2}


@dataclass
class Change:
    """What a pull request changes, read from git, so the rules below can be tested without it."""

    title: str
    body: str = ""
    paths: list[str] = field(default_factory=list)
    head_ref: str = ""
    author: str = ""
    commits: list[str] = field(default_factory=list)  # every commit in the pull request, full SHAs
    tables: dict[str, tuple[dict[str, str], dict[str, str]]] = field(default_factory=dict)  # name: (base, head)
    pyproject: tuple[dict[str, object], dict[str, object]] = ({}, {})  # [project], before and after
    head_file: Callable[[str], str | None] = lambda _path: None


@dataclass
class Verdict:
    tier: str
    reasons: list[str]
    errors: list[str]


def entries(source: str, name: str) -> dict[str, str]:
    """A module-level dict's keys, or a list's items, each with a fingerprint of what it holds.

    Only what changes behaviour counts: a setting's type and default, a command's module and
    function. A reworded description is not a new setting or command.
    """
    for node in ast.parse(source).body:
        target: ast.expr
        value: ast.expr | None
        if isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        else:
            continue
        if not (isinstance(target, ast.Name) and target.id == name) or value is None:
            continue
        if isinstance(value, ast.Dict):
            out = {}
            for k, v in zip(value.keys, value.values, strict=True):
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    held: list[ast.expr] = [v]
                    if isinstance(v, ast.Call):
                        held = v.args[:2]
                    elif isinstance(v, ast.Tuple):
                        held = v.elts[:2]
                    out[k.value] = repr([ast.dump(a) for a in held])
            return out
        if isinstance(value, (ast.List, ast.Tuple)):
            return {e.value: "" for e in value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}
    return {}


def matches(path: str, patterns: tuple[str, ...]) -> bool:
    """Whether a path matches a pattern, with `*` standing for part of one folder or file name, never a `/`."""
    parts = path.split("/")
    return any(
        len(parts) == len(p.split("/"))
        and all(fnmatch.fnmatchcase(a, b) for a, b in zip(parts, p.split("/"), strict=True))
        for p in patterns
    )


def tier(change: Change) -> tuple[str, list[str]]:
    """Ship, Show or Ask, with why."""
    m = HEADER.match(change.title)
    kind = m.group("type") if m else ""
    reasons = []
    if (m and m.group("bang")) or re.search(r"^BREAKING[ -]CHANGE:", change.body, re.M):
        reasons.append("a breaking change")
    reasons += [
        f"{p} changes a prompt, a workflow, the checks or a convention" for p in change.paths if matches(p, ASK_PATHS)
    ]
    for name, (before, after) in change.tables.items():
        added, gone = sorted(after.keys() - before.keys()), sorted(before.keys() - after.keys())
        changed = sorted(k for k in after.keys() & before.keys() if after[k] != before[k])
        for what, keys in (("adds", added), ("removes", gone), ("changes", changed)):
            if keys:
                reasons.append(f"{what} {name}: {', '.join(keys)}")
    old, new = change.pyproject
    reasons += [f"pyproject.toml changes {k}" for k in PYPROJECT_DEPENDENCIES if old.get(k) != new.get(k)]
    if kind == "feat":
        modules = {p for p in change.paths if p.startswith(SRC) and p.endswith(".py")}
        if len(modules) > 1:
            reasons.append(f"a feat across {len(modules)} modules")
        reasons += [
            f"a feat in {p}, which fetches from the network" for p in change.paths if p.removeprefix(SRC) in FETCHING
        ]
        reasons += [f"a feat in {p}, which asks the user" for p in change.paths if p.removeprefix(SRC) in ASKS_THE_USER]
    if reasons:
        return "Ask", reasons
    if kind in SHIP_TYPES:
        return "Ship", [f"a {kind} change"]
    return "Show", [f"a {kind or 'untyped'} change"]


def check(change: Change) -> Verdict:
    """The tier, and every rule the pull request breaks."""
    if change.head_ref.startswith("release-please--"):  # release-please's own pull request
        return Verdict("Ship", ["the release pull request"], [])
    level, reasons = tier(change)
    errors: list[str] = []
    paths = change.paths
    if "CHANGELOG.md" in paths:
        errors.append("CHANGELOG.md is written by release-please from the commits. Leave it out of the change.")
    for made, makers in GENERATED.items():
        if made in paths and not any(p in paths for p in makers):
            errors.append(
                f"{made} is generated: change SETTINGS in settings.py and run python3 scripts/build_reference.py."
            )
    if change.author == "dependabot[bot]" or change.head_ref.startswith("dependabot/"):
        return Verdict(level, [*reasons, "Dependabot's own pull request"], errors)

    m = HEADER.match(change.title)
    kind = m.group("type") if m else ""
    touches_code = any(p.startswith(SRC) and p.endswith(".py") for p in paths)
    if kind in ("feat", "fix") and touches_code and not any(p.startswith("tests/") for p in paths):
        errors.append(f"A {kind} that changes code in {SRC} needs its tests changed too, in tests/test_<module>.py.")
    if kind == "feat" and not any(p.startswith("docs/") or p == "README.md" for p in paths):
        errors.append(
            "A feat needs its docs: change the README or a page in docs/ (docs/development/documentation.md)."
        )
    for name, (before, after) in change.tables.items():
        page = next(page for _, n, page in TABLES if n == name)
        text = change.head_file(page) or ""
        for key in sorted(after.keys() - before.keys()):
            if key not in text:
                errors.append(f"{name} gains {key!r}, which {page} doesn't mention. Add its entry in the same change.")

    declared = TIER_LINE.search(change.body)
    if not declared:
        errors.append(f"Say the tier in the pull request's body, as the template does: 'Tier: {level}'.")
    elif ORDER[declared.group(1).capitalize()] < ORDER[level]:
        errors.append(
            f"The body says {declared.group(1).capitalize()}, but this is {level} tier: {'; '.join(reasons)}."
        )
    if level in ("Show", "Ask") and not ISSUE.search(change.body):
        errors.append(
            f"{'An' if level == 'Ask' else 'A'} {level} change needs an issue with acceptance criteria. Link it in the body: 'Closes #123'."
        )
    if level == "Ask":
        notes = DECISION.findall(change.body)
        texts = [change.head_file(f"docs/development/decisions/{n}") for n in notes]
        if not any(t and re.search(r"^## Status\s+Accepted", t, re.M) for t in texts):
            errors.append(
                "An Ask change needs a design note the owner has accepted: link "
                "docs/development/decisions/NNNN-title.md, with its Status set to Accepted, in the body."
            )
    models = [
        k
        for name, (before, after) in change.tables.items()
        if name == "SETTINGS"
        for k in after
        if k.endswith("_model") and before.get(k) != after[k]
    ]
    if any(p in GOLDEN_PATHS for p in paths) or models:
        ran = GOLDEN_LINE.findall(change.body)
        if not any(c.startswith(sha) for sha in ran for c in change.commits):
            errors.append(
                "A change to the review prompt, review.py, llm.py or a model needs a golden run on its pushed branch: "
                "run ROLECRAWL_REVIEW=1 python3 -m unittest on a commit in this pull request and paste the result "
                "under 'Golden run on <commit>:' in the body."
            )
    return Verdict(level, reasons, errors)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def show(rev: str, path: str) -> str | None:
    found = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True, text=True, check=False)
    return found.stdout if found.returncode == 0 else None


def read(base: str, head: str) -> Change:
    """The pull request between two commits, with its title and body from the environment."""
    tables = {}
    for path, name, _ in TABLES:
        before, after = show(base, path), show(head, path)
        tables[name] = (entries(before, name) if before else {}, entries(after, name) if after else {})

    def project(rev: str) -> dict[str, object]:
        text = show(rev, "pyproject.toml")
        return dict(tomllib.loads(text).get("project", {})) if text else {}

    return Change(
        title=os.environ.get("PR_TITLE", ""),
        body=os.environ.get("PR_BODY", ""),
        paths=git("diff", "--name-only", f"{base}...{head}").split(),
        head_ref=os.environ.get("PR_HEAD_REF", ""),
        author=os.environ.get("PR_AUTHOR", ""),
        commits=git("rev-list", f"{base}..{head}").split(),
        tables=tables,
        pyproject=(project(base), project(head)),
        head_file=lambda path: show(head, path),
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="the commit the pull request starts from")
    ap.add_argument("--head", required=True, help="the pull request's last commit")
    args = ap.parse_args(argv)
    verdict = check(read(args.base, args.head))
    print(f"Tier: {verdict.tier}")
    for reason in verdict.reasons:
        print(f"  because: {reason}")
    for error in verdict.errors:
        print(f"::error::{error}")
    if verdict.errors:
        print("\nWhat each tier owes: docs/development/workflow.md", file=sys.stderr)
    return 1 if verdict.errors else 0


if __name__ == "__main__":
    sys.exit(main())
