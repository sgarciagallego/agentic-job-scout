#!/usr/bin/env python3
"""Work out a pull request's tier (Ship, Show or Ask) and check it owes nothing.

CI runs it on every pull request (see docs/development/workflow.md), with the base branch's copy
of this script, so a pull request can't rewrite the rules it is judged by:
  python3 scripts/check_change.py --base <the base branch's tip> --head <the pull request's last commit>

What the pull request says about itself comes from the environment (PR_TITLE, PR_BODY, PR_HEAD_REF,
PR_AUTHOR, PR_HEAD_REPO, PR_BASE_REPO, PR_NUMBER), never from the command line, so nobody's text is
ever run as part of a command. Run it on your own branch before opening a pull request:
  PR_TITLE="fix(gate): ..." PR_BODY="$(cat body.md)" python3 scripts/check_change.py --base origin/main --head HEAD

The tier comes from the changed paths and the title's type, not from judgement. It is the least a
change can be: the author may declare a higher one. The rules, and the paths behind each, are the
tables below; workflow.md describes them, and a test checks the two agree.

The checklists a pull request must tick come from scripts/areas.toml beside this file, which gives
every file in the repository its areas.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import importlib.util
import os
import re
import subprocess
import sys
import tomllib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def _commit_types() -> tuple[str, ...]:
    """The types the commit-msg hook allows, from scripts/check_commit_msg.py beside this file."""
    spec = importlib.util.spec_from_file_location("check_commit_msg", Path(__file__).with_name("check_commit_msg.py"))
    if not (spec and spec.loader):
        raise SystemExit("scripts/check_commit_msg.py is missing beside check_change.py: it holds the commit types.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return tuple(module.TYPES)


TYPES = _commit_types()
HEADER = re.compile(r"^(?P<type>\w+)(?:\((?P<scope>[^()]*)\))?(?P<bang>!)?: \S")
SHIP_TYPES = ("docs", "chore", "style")
SRC = "src/rolecrawl/"

# A change to any of these is Ask tier: a prompt, a workflow or the checks themselves, the agents'
# instructions, the container, the contributors' rules or a project convention. A design note in
# docs/development/decisions/ is not: it is how an Ask change starts. `*` never crosses a `/`, and
# `/**` at the end stands for everything under a folder.
#
# Tests: the ones that check the checks, and tests/__init__.py, which keeps every test away from
# the user's folders, the network (with tests/no_network.py) and alerts. Weakening one of those
# loosens a rule for every later change. Other tests are changed alongside the code they test in
# almost every fix, so changing one is not Ask, or every fix would be; deleting one takes a check
# away, so that is (see tier()).
ASK_PATHS = (
    "src/rolecrawl/prompts/*",
    "src/rolecrawl/llm.py",
    "src/rolecrawl/ai*.py",
    "src/rolecrawl/data/hosts.toml",
    ".github/**",
    ".pre-commit-config.yaml",
    ".claude/settings.json",
    ".claude/hooks/*",
    ".claude/agents/*",
    ".claude/skills/*",
    ".agents/skills/*/*",
    "release-please-config.json",
    "Dockerfile",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "docs/development/*.md",
    "docs/development/checklists/*",
    "scripts/*",
    "requirements/*",  # the hashed packages CI and the image install (decision 0004)
    "tests/__init__.py",
    "tests/no_network.py",
    "tests/test_check_change.py",
    "tests/test_documentation.py",
    "tests/test_agent_setup.py",
    "tests/test_code_health.py",
    "tests/test_audit.py",  # the scheduled audits' rules (decision 0015)
)
# A feat touching one of these is Ask tier: it fetches from the network, says what may be fetched, or asks the user.
FETCHING = (
    "ats*.py",
    "careers_pages.py",
    "connections.py",
    "collect.py",
    "direct.py",
    "discover.py",
    "job_boards.py",
    "job_feeds.py",
    "liveness.py",
    "one_advert.py",
    "pace.py",
    "robots.py",
    "sites.py",
    "sources.py",
    "wanted_jobs.py",
    "web.py",
)
ASKS_THE_USER = ("init.py",)
# The schemas the AI answers in: a change to one is Ask tier, as a prompt is.
SCHEMAS = (
    ("src/rolecrawl/review.py", "SCHEMA"),
    ("src/rolecrawl/research.py", "LIGHT_SCHEMA"),
    ("src/rolecrawl/draft.py", "LETTER_SCHEMA"),
    ("src/rolecrawl/draft.py", "CV_SCHEMA"),
    ("src/rolecrawl/draft.py", "COVERAGE_SCHEMA"),
)
# A change to any of these needs a golden run on its pushed branch (docs/development/checklists/prompts.md).
# The golden cases' own files count too: their verdicts were recorded against that evidence and those adverts.
GOLDEN_PATHS = (
    "src/rolecrawl/prompts/review.md",
    "src/rolecrawl/review.py",
    "src/rolecrawl/llm.py",
    "src/rolecrawl/ai*.py",
    "tests/evidence.md",
    "tests/golden.json",
)
# Generated files: only their generator may change them.
GENERATED = {
    "src/rolecrawl/config.example.toml": ("src/rolecrawl/settings.py", "scripts/build_reference.py"),
    # The names of the AIs in the schema are the rows of ai.PROVIDERS.
    "src/rolecrawl/config.schema.json": (
        "src/rolecrawl/settings.py",
        "src/rolecrawl/ai.py",
        "scripts/build_reference.py",
    ),
}
# The code's own tables: (file, name, the docs page each new entry must appear in).
TABLES = (
    ("src/rolecrawl/cli.py", "COMMANDS", "docs/commands.md"),
    ("src/rolecrawl/settings.py", "SETTINGS", "docs/configuration.md"),
    ("src/rolecrawl/names.py", "STATUSES", "docs/board-reference.md"),
    ("src/rolecrawl/index_note.py", "PROPERTIES", "docs/board-reference.md"),
)
# release-please's pull request comes from this branch of this repository. It is opened with the
# maintainer's personal token, so its author is the maintainer's login, and the author can't tell it apart:
# a fork can't push to this repository, so the branch's repository and exact name are the test.
RELEASE_BRANCH = "release-please--branches--main--components--rolecrawl"
DEPENDABOT = "dependabot[bot]"
DECISION = re.compile(r"docs/development/decisions/(\d{4}-[a-z0-9-]+\.md)")
# GitHub's closing keywords (docs.github.com, "Linking a pull request to an issue"), with a number.
CLOSES = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+"
    r"(?:https://github\.com/(?P<url>[\w.-]+/[\w.-]+)/issues/|(?P<repo>[\w.-]+/[\w.-]+)?#)(?P<number>\d+)\b",
    re.I,
)
TIER_LINE = re.compile(r"^\s*(?:[-*]\s*)?\**Tier:?\**:?\s*\**(Ship|Show|Ask)\b", re.I | re.M)
GOLDEN_LINE = re.compile(r"Golden run on `?([0-9a-f]{7,40})`?", re.I)
ORDER = {"Ship": 0, "Show": 1, "Ask": 2}
AREAS_FILE = "scripts/areas.toml"
# A checkbox in the pull request's body: whether it is ticked, and what its line says.
BOX = re.compile(r"\s*[-*+]\s+\[(?P<mark>[ xX])\]\s+(?P<text>.+)$")
# Four words in a row in the code, such as "No role matches that name": text for a person, not a key or a pattern.
SENTENCE = re.compile(r"(?:[A-Za-z][\w'\u2019-]*[,.:;]? ){3}[A-Za-z]")
# What people write in place of a reason. Kept short: the reviewer reads the rest.
NO_REASON = re.compile(
    r"\b(?:n a|na|no|none|tbd|todo|(?:(?:it|this) )?(?:does not|doesn t|doesnt) apply|not (?:applicable|relevant|needed))\b"
)


@dataclass
class Change:
    """What a pull request changes, read from git, so the rules below can be tested without it."""

    title: str
    body: str = ""
    paths: list[str] = field(default_factory=list)  # every path changed, deleted or moved, by its old name too
    added: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    head_ref: str = ""
    author: str = ""
    head_repo: str = ""  # owner/name of the repository the pull request's branch is in
    base_repo: str = ""  # owner/name of this repository
    number: int | None = None  # the pull request's own number
    golden_commits: list[str] = field(default_factory=list)  # the head, and every commit from the last golden change
    tables: dict[str, tuple[dict[str, str], dict[str, str]]] = field(default_factory=dict)  # name: (base, head)
    schemas: dict[str, tuple[str, str]] = field(default_factory=dict)  # name: (base, head)
    pyproject: tuple[dict[str, Any], dict[str, Any]] = ({}, {})  # the whole file, before and after
    head_file: Callable[[str], str | None] = lambda _path: None
    base_file: Callable[[str], str | None] = lambda _path: None  # the tip of the base branch
    fork_file: Callable[[str], str | None] = lambda _path: None  # the commit the branch started from


@dataclass
class Verdict:
    tier: str
    reasons: list[str]
    errors: list[str]
    checklists: list[str] = field(default_factory=list)  # the areas the change touches, by name


@dataclass(frozen=True)
class Area:
    """One area of the repository, from scripts/areas.toml."""

    name: str
    checklist: str
    paths: tuple[str, ...]
    calls: tuple[str, ...] = ()
    defines: tuple[str, ...] = ()
    sentences: bool = False
    sentences_elsewhere: tuple[str, ...] = ()


def read_areas(text: str | None) -> list[Area]:
    """The areas in a copy of scripts/areas.toml, or none when it is missing or cannot be read."""
    try:
        return [
            Area(
                name=a["name"],
                checklist=a["checklist"],
                paths=tuple(a["paths"]),
                calls=tuple(a.get("calls", ())),
                defines=tuple(a.get("defines", ())),
                sentences=bool(a.get("sentences")),
                sentences_elsewhere=tuple(a.get("sentences_elsewhere", ())),
            )
            for a in tomllib.loads(text or "").get("area", [])
        ]
    except (tomllib.TOMLDecodeError, KeyError, TypeError, AttributeError):
        return []  # a pull request's own copy may hold anything; a test checks the real one


AREAS = read_areas(Path(__file__).with_name("areas.toml").read_text(encoding="utf-8"))


def entries(source: str, name: str) -> dict[str, str]:
    """A module-level dict's keys, or a list's items, each with a fingerprint of what it holds.

    Only what changes behaviour counts: a setting's type and default, a command's module and
    function. A reworded description is not a new setting or command. A list's item may be a
    name set to a string earlier in the same module, as names.STATUSES holds them.
    """
    value = _value(source, name)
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
        items = [_value(source, e.id) if isinstance(e, ast.Name) else e for e in value.elts]
        return {e.value: "" for e in items if isinstance(e, ast.Constant) and isinstance(e.value, str)}
    return {}


def assigned(source: str, name: str) -> str:
    """What a module-level name is set to, as a syntax tree's dump (comments and layout don't count), or ""."""
    value = _value(source, name)
    return ast.dump(value) if value is not None else ""


def _value(source: str, name: str) -> ast.expr | None:
    for node in ast.parse(source).body:
        target: ast.expr
        value: ast.expr | None
        if isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        else:
            continue
        if isinstance(target, ast.Name) and target.id == name and value is not None:
            return value
    return None


def matches(path: str, patterns: tuple[str, ...]) -> bool:
    """Whether a path matches a pattern: `*` is part of one folder or file name, never a `/`; `/**` ends in anything under it."""
    parts = path.split("/")
    for p in patterns:
        if p.endswith("/**"):
            if path.startswith(p[:-2]):
                return True
        elif len(parts) == len(p.split("/")) and all(
            fnmatch.fnmatchcase(a, b) for a, b in zip(parts, p.split("/"), strict=True)
        ):
            return True
    return False


def pyproject_changes(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Each table of pyproject.toml that changed, but the version: release-please changes that."""
    out = []
    before, after = dict(old.get("project", {})), dict(new.get("project", {}))
    out += [
        f"[project] {k}"
        for k in sorted(before.keys() | after.keys())
        if k != "version" and before.get(k) != after.get(k)
    ]
    if old.get("build-system") != new.get("build-system"):
        out.append("[build-system]")
    tools_before, tools_after = old.get("tool", {}), new.get("tool", {})
    out += [
        f"[tool.{k}]"
        for k in sorted(tools_before.keys() | tools_after.keys())
        if tools_before.get(k) != tools_after.get(k)
    ]
    return out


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
    reasons += [f"deletes {p}, which takes a check away" for p in change.deleted if p.startswith("tests/")]
    reasons += [f"changes {name}, a schema the AI answers in" for name, (a, b) in change.schemas.items() if a != b]
    for name, (before, after) in change.tables.items():
        added, gone = sorted(after.keys() - before.keys()), sorted(before.keys() - after.keys())
        changed = sorted(k for k in after.keys() & before.keys() if after[k] != before[k])
        for what, keys in (("adds", added), ("removes", gone), ("changes", changed)):
            if keys:
                reasons.append(f"{what} {name}: {', '.join(keys)}")
    reasons += [f"pyproject.toml changes {t}" for t in pyproject_changes(*change.pyproject)]
    if kind == "feat":
        modules = {p for p in change.paths if p.startswith(SRC) and p.endswith(".py")}
        if len(modules) > 1:
            reasons.append(f"a feat across {len(modules)} modules")
        reasons += [
            f"a feat in {p}, which fetches or says what may be"
            for p in change.paths
            if matches(p.removeprefix(SRC), FETCHING)
        ]
        reasons += [f"a feat in {p}, which asks the user" for p in change.paths if p.removeprefix(SRC) in ASKS_THE_USER]
    if reasons:
        return "Ask", reasons
    if kind in SHIP_TYPES:
        code = sorted(p for p in change.paths if p.startswith(SRC) and p.endswith(".py"))
        if code:
            return "Show", [f"a {kind} change to code in {SRC}: {', '.join(code)}"]
        return "Ship", [f"a {kind} change"]
    return "Show", [f"a {kind or 'untyped'} change"]


def title_problems(title: str) -> list[str]:
    """What is wrong with the title as a commit header: it becomes the squashed commit on main."""
    m = HEADER.match(title)
    if not m or m.group("type") not in TYPES:
        return [
            f"The title isn't a Conventional Commit: write type(scope): summary, where type is one of {', '.join(TYPES)}, in lowercase."
        ]
    if len(title) > 100:
        return [f"The title is {len(title)} characters: keep it to 100, as a commit header."]
    return []


def closes_an_issue(change: Change) -> bool:
    """Whether the body closes an issue in this repository, with a keyword, that isn't the pull request itself."""
    for m in CLOSES.finditer(change.body):
        repo = m.group("url") or m.group("repo")
        if repo and repo.lower() != change.base_repo.lower():
            continue
        if change.number is not None and int(m.group("number")) == change.number:
            continue
        return True
    return False


def accepted(text: str | None) -> bool:
    """Whether a design note's Status section starts with Accepted. The heading may have an emoji before its word."""
    return bool(text and re.search(r"^## (?:[^\w\s]+ )?Status\s+Accepted", text, re.M))


def note_holds(change: Change, note: str) -> bool:
    """A design note counts when it was added here and is accepted, or was already accepted on the base.

    A note that the base branch has but hasn't accepted can't be accepted by the pull request that
    needs it: the maintainer accepts it on the base branch first.
    """
    if note in change.added:
        return accepted(change.head_file(note))
    if not accepted(change.base_file(note)):
        return False
    return note not in change.paths or accepted(change.head_file(note))


def trusted_bot(change: Change) -> str | None:
    """Which bot opened the pull request, when it is release-please or Dependabot on this repository."""
    if not change.head_repo or change.head_repo != change.base_repo:
        return None  # from a fork: a branch name or title proves nothing
    if change.head_ref == RELEASE_BRANCH:
        return "the release pull request"
    if change.author == DEPENDABOT and change.head_ref.startswith("dependabot/"):
        return "Dependabot's own pull request"
    return None


def check(change: Change) -> Verdict:
    """The tier, and every rule the pull request breaks."""
    bot = trusted_bot(change)
    if bot == "the release pull request":
        return Verdict("Ship", [bot], [])
    level, reasons = tier(change)
    errors = generated_problems(change.paths)
    if bot:
        return Verdict(level, [*reasons, bot], errors)
    errors += title_problems(change.title)
    errors += tests_and_docs_problems(change)
    errors += table_problems(change)
    errors += body_problems(change, level, reasons)
    errors += golden_problems(change)
    touched, without = touched_areas(change)
    errors += [
        f"{p} has no area in {AREAS_FILE}, so no standard holds it. Add its path to the area whose standard "
        "fits it. If none fits, find the recognised one first: docs/development/workflow.md, 'When no standard fits'."
        for p in without
    ]
    errors += checklist_problems(change.body, touched)
    return Verdict(level, reasons, errors, [area.name for area, _ in touched])


def areas_of(path: str, areas: list[Area]) -> list[Area]:
    """The areas a file belongs to, by its path."""
    return [a for a in areas if matches(path, a.paths)]


def signs(area: Area, path: str, source: str | None) -> Counter[tuple[str, str]]:
    """What in a module belongs to an area, whatever its path: the calls it names, its definitions and the sentences.

    Each is a pair: what it is, and what it holds. Layout, comments and docstrings do not count, but for the
    first paragraph of a docstring a call is given as `__doc__`, which a command shows as its --help.
    """
    try:
        tree = ast.parse(source or "")
    except SyntaxError:
        return Counter()
    found: Counter[tuple[str, str]] = Counter()
    nodes = list(ast.walk(tree))
    own = own_names(tree)
    for node in nodes:
        if isinstance(node, ast.Call) and any(
            fnmatch.filter(called(node, Path(path).stem, own), pattern) for pattern in area.calls
        ):
            given = ast.dump(node)
            if "id='__doc__'" in given:
                given += (ast.get_docstring(tree) or "").split("\n\n")[0]
            found[f"a call to {ast.unparse(node.func)}", given] += 1
    if area.sentences and not matches(path, area.sentences_elsewhere):
        unread = {id(node.value) for node in nodes if isinstance(node, ast.Expr)}  # docstrings
        for node in nodes:
            text = node.value if isinstance(node, ast.Constant) and id(node) not in unread else None
            if isinstance(text, str) and SENTENCE.search(text):
                found["a sentence someone reads", text] += 1
    for node in tree.body:
        for name in defined(node):
            full = f"{Path(path).stem}.{name}"
            if any(fnmatch.fnmatchcase(full, p) for p in area.defines):
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and ast.get_docstring(node) is not None:
                    node.body = node.body[1:]
                found[f"the definition of {full}", ast.dump(node)] += 1
    return found


def own_names(tree: ast.Module) -> set[str]:
    """What a module defines at its top level."""
    return {name for node in tree.body for name in defined(node)}


def called(node: ast.Call, module: str, own: set[str]) -> list[str]:
    """The names a call goes by: as written, and as `module.name` too when its own module defines it."""
    written = ast.unparse(node.func)
    return [written, f"{module}.{written}"] if written in own else [written]


def defined(node: ast.stmt) -> list[str]:
    """The names a statement at a module's top level gives a function, a class or a value."""
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
        return [node.name]
    targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
    return [t.id for t in targets if isinstance(t, ast.Name)]


def touched_areas(change: Change) -> tuple[list[tuple[Area, str]], list[str]]:
    """Each area the change touches, with what touches it, and the files that have no area.

    This copy of the map decides. A file it does not know is looked up in the pull request's own copy,
    which is where a new file's area is added.
    """
    own = read_areas(change.head_file(AREAS_FILE))
    files: dict[Area, list[str]] = {}
    without = []
    for path in dict.fromkeys(change.paths):
        found = areas_of(path, AREAS) or areas_of(path, own)
        for area in found:
            files.setdefault(area, []).append(path)
        if not found and path not in change.deleted:
            without.append(path)
    modules = [p for p in change.paths if matches(p, (f"{SRC}*.py",))]
    sources = [(p, change.fork_file(p), change.head_file(p)) for p in modules]
    touched = []
    for area in [*AREAS, *(a for a in files if a not in AREAS)]:
        if area in files:
            touched.append((area, listed(files[area])))
        elif what := signs_changed(area, sources):
            touched.append((area, what))
    return touched, without


def signs_changed(area: Area, sources: list[tuple[str, str | None, str | None]]) -> str:
    """What makes a change touch an area that no path of it shows, or "". What only moved does not count."""
    before: Counter[tuple[str, str]] = Counter()
    after: Counter[tuple[str, str]] = Counter()
    where = []
    for path, old, new in sources:
        was, now = signs(area, path, old), signs(area, path, new)
        if was != now:
            where.append(path)
        before += was
        after += now
    differ = (before - after) + (after - before)
    return f"{listed(sorted({what for what, _ in differ}))} in {listed(where)}" if differ else ""


def listed(items: list[str], most: int = 3) -> str:
    """The first few items as words, and how many more there are."""
    shown, more = items[:most], len(items) - most
    return ", ".join(shown) + (f" and {more} more" if more > 0 else "")


def checkboxes(body: str) -> list[tuple[bool, str]]:
    """Each checkbox in the body: whether it is ticked, and its text with the indented lines below it."""
    boxes: list[tuple[bool, str]] = []
    open_box = False
    for line in re.sub(r"<!--.*?-->", "", body, flags=re.S).splitlines():
        if m := BOX.match(line):
            boxes.append((m.group("mark") != " ", m.group("text").strip("*_` \t")))
            open_box = True
        elif open_box and line.strip() and line[0].isspace():
            ticked, text = boxes[-1]
            boxes[-1] = ticked, f"{text} {line.strip()}"
        else:
            open_box = False
    return boxes


def gives_a_reason(text: str) -> bool:
    """Whether anything is said besides stock phrases such as "n/a", however short it is."""
    words = " ".join(re.findall(r"[^\W_]+", text.lower()))
    return bool(NO_REASON.sub("", words).strip())


def checklist_problems(body: str, touched: list[tuple[Area, str]]) -> list[str]:
    """Each area the change touches whose checklist is neither ticked nor given a reason."""
    boxes = checkboxes(body)
    errors = []
    for area, what in touched:
        lines = [
            (ticked, text[len(area.name) :])
            for ticked, text in boxes
            if re.match(rf"{re.escape(area.name)}(?!\w)", text, re.I)
        ]
        if any(ticked or gives_a_reason(why) for ticked, why in lines):
            continue
        errors.append(
            f"This change touches {what} ({area.name}). Go through docs/development/checklists/{area.checklist}, "
            f"then tick '{area.name}' in the pull request. If it does not apply, say why after its name or on an "
            f"indented line below, such as '- [ ] {area.name}: typo fix'. 'N/A' or 'does not apply' alone gives no reason."
            + ("" if lines else f" Its line is missing: add '- [x] {area.name}' to the body.")
        )
    return errors


def generated_problems(paths: list[str]) -> list[str]:
    """Files that are written by a tool, changed by hand."""
    errors = []
    if "CHANGELOG.md" in paths:
        errors.append("CHANGELOG.md is written by release-please from the commits. Leave it out of the change.")
    for made, makers in GENERATED.items():
        if made in paths and not any(p in paths for p in makers):
            errors.append(
                f"{made} is generated: change SETTINGS in settings.py and run python3 scripts/build_reference.py."
            )
    return errors


def tests_and_docs_problems(change: Change) -> list[str]:
    """A feat or fix to the code without its tests, and a feat without its docs. A design note is not its docs."""
    errors = []
    paths = change.paths
    m = HEADER.match(change.title)
    kind = m.group("type") if m else ""
    touches_code = any(p.startswith(SRC) and p.endswith(".py") for p in paths)
    if kind in ("feat", "fix") and touches_code and not any(p.startswith("tests/") for p in paths):
        errors.append(f"A {kind} that changes code in {SRC} needs its tests changed too, in tests/test_<module>.py.")
    pages = [
        p
        for p in paths
        if p == "README.md" or (p.startswith("docs/") and not p.startswith("docs/development/decisions/"))
    ]
    if kind == "feat" and not pages:
        errors.append(
            "A feat needs its docs: change the README or a page in docs/, besides the design note "
            "(docs/development/documentation.md, 'Where a change goes')."
        )
    return errors


def table_problems(change: Change) -> list[str]:
    """New entries in the code's tables that their reference page does not mention."""
    errors = []
    for name, (before, after) in change.tables.items():
        page = next(page for _, n, page in TABLES if n == name)
        text = change.head_file(page) or ""
        for key in sorted(after.keys() - before.keys()):
            if key not in text:
                errors.append(f"{name} gains {key!r}, which {page} doesn't mention. Add its entry in the same change.")
    return errors


def body_problems(change: Change, level: str, reasons: list[str]) -> list[str]:
    """What the body owes: the tier, a closed issue for Show and Ask, and an accepted design note for Ask."""
    errors = []
    declared = TIER_LINE.search(change.body)
    if not declared:
        errors.append(f"Say the tier in the pull request's body, as the template does: 'Tier: {level}'.")
    elif ORDER[declared.group(1).capitalize()] < ORDER[level]:
        errors.append(
            f"The body says {declared.group(1).capitalize()}, but this is {level} tier: {'; '.join(reasons)}."
        )
    if level in ("Show", "Ask") and not closes_an_issue(change):
        errors.append(
            f"{'An' if level == 'Ask' else 'A'} {level} change needs an issue with acceptance criteria. Close it "
            "from the body with a keyword and its number in this repository: 'Closes #123', 'Fixes #123' or "
            "'Resolves #123'."
        )
    if level == "Ask":
        notes = [f"docs/development/decisions/{n}" for n in DECISION.findall(change.body)]
        if not any(note_holds(change, n) for n in notes):
            errors.append(
                "An Ask change needs a design note the maintainer has accepted: link "
                "docs/development/decisions/NNNN-title.md in the body, either added in this pull request with its "
                "Status set to Accepted, or already accepted on the base branch."
            )
    return errors


def golden_problems(change: Change) -> list[str]:
    """A change to the review, its model or the golden cases without a golden run on its last commit."""
    models = [
        k
        for name, (before, after) in change.tables.items()
        if name == "SETTINGS"
        for k in after
        if k.endswith("_model") and before.get(k) != after[k]
    ]
    if not (any(matches(p, GOLDEN_PATHS) for p in change.paths) or models):
        return []
    ran = GOLDEN_LINE.findall(change.body)
    if any(c.startswith(sha) for sha in ran for c in change.golden_commits):
        return []
    return [
        (
            "A change to the review prompt, review.py, llm.py, an ai*.py module, a model or the golden cases' "
            "evidence or adverts needs a golden run on its pushed branch: "
            "run ROLECRAWL_REVIEW=1 python3 -m unittest on the pull request's last commit, or one that comes "
            "after its last change to those, and paste the result under 'Golden run on <commit>:' in the body."
        )
    ]


def git(*args: str, cwd: str | None = None) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True, cwd=cwd, encoding="utf-8", errors="replace"
    ).stdout


def show(rev: str, path: str) -> str | None:
    found = subprocess.run(
        ["git", "show", f"{rev}:{path}"],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    return found.stdout if found.returncode == 0 else None


def changed(base: str, head: str, cwd: str | None = None) -> tuple[list[str], list[str], list[str]]:
    """Every path changed since the branch point, the ones added, and the ones deleted.

    Without rename detection, so a moved file counts as deleted under its old name and added under
    its new one, and NUL-separated, so no name is quoted or split at a space.
    """
    fields = git("diff", "--no-renames", "--name-status", "-z", f"{base}...{head}", cwd=cwd).split("\0")
    pairs = list(zip(fields[0::2], fields[1::2], strict=False))
    paths = [p for _, p in pairs if p]
    return paths, [p for s, p in pairs if s == "A"], [p for s, p in pairs if s == "D"]


def read(base: str, head: str) -> Change:
    """The pull request between two commits, with what it says about itself from the environment."""
    fork = git("merge-base", base, head).strip()  # where the branch left the base: what it changes is since then
    tables = {}
    for path, name, _ in TABLES:
        before, after = show(fork, path), show(head, path)
        tables[name] = (entries(before, name) if before else {}, entries(after, name) if after else {})
    schemas = {}
    for path, name in SCHEMAS:
        before, after = show(fork, path), show(head, path)
        schemas[name] = (assigned(before, name) if before else "", assigned(after, name) if after else "")

    def project(rev: str) -> dict[str, Any]:
        text = show(rev, "pyproject.toml")
        return tomllib.loads(text) if text else {}

    paths, added, deleted = changed(base, head)
    old_settings, new_settings = tables["SETTINGS"]
    model_changed = any(k.endswith("_model") and old_settings.get(k) != v for k, v in new_settings.items())
    golden = [*GOLDEN_PATHS, *(["src/rolecrawl/settings.py"] if model_changed else [])]
    last = git("rev-list", "-1", f"{fork}..{head}", "--", *golden).strip()
    after_last = git("rev-list", "--ancestry-path", f"{last}..{head}").split() if last else []
    number = os.environ.get("PR_NUMBER", "")
    return Change(
        title=os.environ.get("PR_TITLE", ""),
        body=os.environ.get("PR_BODY", ""),
        paths=paths,
        added=added,
        deleted=deleted,
        head_ref=os.environ.get("PR_HEAD_REF", ""),
        author=os.environ.get("PR_AUTHOR", ""),
        head_repo=os.environ.get("PR_HEAD_REPO", ""),
        base_repo=os.environ.get("PR_BASE_REPO", ""),
        number=int(number) if number.isdigit() else None,
        golden_commits=[git("rev-parse", head).strip(), *([last] if last else []), *after_last],
        tables=tables,
        schemas=schemas,
        pyproject=(project(fork), project(head)),
        head_file=lambda path: show(head, path),
        base_file=lambda path: show(base, path),
        fork_file=lambda path: show(fork, path),
    )


def safe(text: str) -> str:
    """Text fit to print on one line of a GitHub Actions log, where a line starting `::` is a command.

    Paths, table keys and the title come from the pull request, so no newline or `::` gets through.
    """
    text = re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]", " ", text)
    while "::" in text:
        text = text.replace("::", ": :")
    return text


def annotation(text: str) -> str:
    """A workflow command's message, escaped as GitHub's toolkit does."""
    return safe(text).replace("%", "%25")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="the tip of the base branch, as it is now")
    ap.add_argument("--head", required=True, help="the pull request's last commit")
    args = ap.parse_args(argv)
    verdict = check(read(args.base, args.head))
    print(f"Tier: {verdict.tier}")
    for reason in verdict.reasons:
        print(f"  because: {safe(reason)}")
    if verdict.checklists:
        print(f"Checklists: {'; '.join(safe(name) for name in verdict.checklists)}")
    for error in verdict.errors:
        print(f"::error::{annotation(error)}")
    if verdict.errors:
        print("\nWhat each tier owes: docs/development/workflow.md", file=sys.stderr)
    return 1 if verdict.errors else 0


if __name__ == "__main__":
    sys.exit(main())
