"""Tests for the code's health across the whole repository: no dead code, no unread setting, no test that asserts nothing.

Each rule is in docs/development/standards.md. A per-change check cannot see these, as each one builds up
over many changes, so a test reads every file on every change (decision 0015, section 2).
"""

from __future__ import annotations

import ast
import unittest
from collections.abc import Iterator
from pathlib import Path

from rolecrawl import files

ROOT = files.ROOT


def python_files() -> list[Path]:
    """Every Python file that can use the package: src/, scripts/, tests/ and the rolecrawl launcher."""
    found = [*(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").rglob("*.py"), *(ROOT / "tests").rglob("*.py")]
    return [*sorted(found), ROOT / "rolecrawl"]


def uses(tree: ast.AST) -> Iterator[tuple[str, int]]:
    """Each name a syntax tree uses, with its line: a name, an attribute, an imported name or a string equal to it."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            yield node.id, node.lineno
        elif isinstance(node, ast.Attribute):
            yield node.attr, node.lineno
        elif isinstance(node, ast.alias):
            yield node.name.rsplit(".", 1)[-1], node.lineno
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value, node.lineno


def unused(modules: dict[str, str], users: dict[str, str]) -> list[str]:
    """Each module-level function and class in `modules` that no file in `users` uses outside its own definition.

    Both map a file's name to its source; `modules` are the package's, and its files are among the users.
    A use inside the definition itself, such as a recursive call, does not count. Methods are left out, and
    so is a name Python itself calls, such as a module's __getattr__ (PEP 562).
    """
    trees = {name: ast.parse(source) for name, source in users.items()}
    found: dict[str, list[tuple[str, int]]] = {}
    for where, tree in trees.items():
        for name, line in uses(tree):
            found.setdefault(name, []).append((where, line))
    dead = []
    for module, source in modules.items():
        for node in ast.parse(source).body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or dunder(node.name):
                continue
            inside = range(node.lineno, (node.end_lineno or node.lineno) + 1)
            if not any(where != module or line not in inside for where, line in found.get(node.name, [])):
                dead.append(f"{module}: {node.name}")
    return dead


def dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


class DeadCode(unittest.TestCase):
    """Every module-level function and class in the package is used somewhere (standards.md, Complexity)."""

    def test_every_function_and_class_in_the_package_is_used(self) -> None:
        users = {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in python_files()}
        modules = {name: source for name, source in users.items() if name.startswith("src/rolecrawl/")}
        self.assertEqual(unused(modules, users), [], "remove it, or use it")

    def test_the_dead_code_check_catches_an_unused_function_and_spares_a_used_one(self) -> None:
        module = (
            "def job_id(job): ...\n"
            "def recurse(n):\n    return recurse(n - 1)\n"
            "class Lonely: ...\n"
            "def by_name(): ...\n"
            "def by_attribute(): ...\n"
            "def by_import(): ...\n"
            "def by_string(): ...\n"
            "def in_a_comment(): ...\n"
            "def in_a_sentence(): ...\n"
            "def by_itself(): ...\nby_itself()\n"
            "def __getattr__(name): ...\n"
            "def __private(): ...\n"
        )
        user = (
            "from rolecrawl.common import by_import\n"
            "by_name()\ncommon.by_attribute()\nCOMMANDS = {'x': ('common', 'by_string')}\n"
            "# in_a_comment()\nprint('call in_a_sentence() first')\n"
        )
        users = {"src/rolecrawl/common.py": module, "tests/test_common.py": user}
        self.assertEqual(
            unused({"src/rolecrawl/common.py": module}, users),
            [
                "src/rolecrawl/common.py: job_id",
                "src/rolecrawl/common.py: recurse",
                "src/rolecrawl/common.py: Lonely",
                "src/rolecrawl/common.py: in_a_comment",
                "src/rolecrawl/common.py: in_a_sentence",
                "src/rolecrawl/common.py: __private",
            ],
        )


def unread(keys: list[str], sources: dict[str, str]) -> list[str]:
    """Each setting in `keys` that is no string literal in any of `sources`, a map of module names to sources."""
    strings = {
        n.value
        for source in sources.values()
        for n in ast.walk(ast.parse(source))
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    }
    return [k for k in keys if k not in strings]


class UnreadSettings(unittest.TestCase):
    """Every setting is read by the code it configures, so none is left in SETTINGS doing nothing."""

    def test_every_setting_is_named_in_a_module_besides_settings_py(self) -> None:
        from rolecrawl.settings import SETTINGS

        sources = {
            p.name: p.read_text(encoding="utf-8") for p in sorted(files.SHIPPED.glob("*.py")) if p.name != "settings.py"
        }
        self.assertEqual(unread(list(SETTINGS), sources), [], "read the setting, or remove it")

    def test_the_settings_check_catches_one_only_settings_py_names(self) -> None:
        sources = {"gate.py": 'floor = cfg["salary_floor"]\n# cfg["office_days_max"]\nlog("office_days_max is 2")\n'}
        self.assertEqual(
            unread(["salary_floor", "office_days_max", "unknown"], sources), ["office_days_max", "unknown"]
        )


def silent_tests(sources: dict[str, str]) -> list[str]:
    """Each test_ method that never asserts: it calls no self.assert…, no self.fail and no method of its class that does.

    A mock's own assert_… methods, such as assert_not_called(), count too: each fails the test as
    self.assert… does. `sources` maps each test file's name to its source. Every class is read, even
    two of one name in different files. A base class is found by its name, in the same file first.
    """
    found = [
        (where, node)
        for where, source in sources.items()
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ClassDef)
    ]

    def base_of(name: str, where: str) -> ast.ClassDef | None:
        named = [(w, n) for w, n in found if n.name == name]
        return next((n for w, n in named if w == where), named[0][1] if named else None)

    def methods(cls: ast.ClassDef, where: str, seen: frozenset[int] = frozenset()) -> dict[str, ast.AST]:
        out: dict[str, ast.AST] = {}
        for base in cls.bases:
            name = base.id if isinstance(base, ast.Name) else base.attr if isinstance(base, ast.Attribute) else ""
            if (parent := base_of(name, where)) is not None and id(parent) not in seen | {id(cls)}:
                out |= methods(parent, where, seen | {id(cls)})
        return out | {n.name: n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    silent = []
    for where, cls in found:
        own = methods(cls, where)
        called = {m: self_calls(node) for m, node in own.items()}
        asserting = {m for m, node in own.items() if asserts(node)}
        while more := {m for m, calls in called.items() if m not in asserting and calls & asserting}:
            asserting |= more
        silent += [
            f"{where}: {cls.name}.{m.name}"
            for m in cls.body
            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
            and m.name.startswith("test_")
            and m.name not in asserting
        ]
    return silent


def asserts(node: ast.AST) -> bool:
    """Whether a function calls self.assert…, self.fail or a mock's assert_… method itself."""
    for n in ast.walk(node):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            on_self = isinstance(n.func.value, ast.Name) and n.func.value.id == "self"
            if (on_self and (n.func.attr.startswith("assert") or n.func.attr == "fail")) or n.func.attr.startswith(
                "assert_"
            ):
                return True
    return False


def self_calls(node: ast.AST) -> set[str]:
    """The names of the methods a function calls on self."""
    return {
        n.func.attr
        for n in ast.walk(node)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == "self"
    }


class AssertingTests(unittest.TestCase):
    """Every test checks something: one that asserts nothing passes whatever the code does."""

    def test_every_test_method_asserts_something(self) -> None:
        sources = {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / "tests").glob("*.py"))}
        self.assertEqual(silent_tests(sources), [], "assert what the test checks")

    def test_the_assert_check_catches_a_test_that_only_runs_code(self) -> None:
        base = (
            "class Base(unittest.TestCase):\n"
            "    def check(self, x):\n        self.assertTrue(x)\n"
            "    def deeper(self, x):\n        self.check(x)\n"
        )
        tests = (
            "class Things(Base):\n"
            "    def test_runs_but_checks_nothing(self):\n        run()\n        assert run()\n"
            "    def test_asserts_directly(self):\n        self.assertEqual(run(), 1)\n"
            "    def test_fails_by_hand(self):\n        if run():\n            self.fail('ran')\n"
            "    def test_calls_a_helper_that_asserts(self):\n        self.deeper(run())\n"
            "    def test_calls_a_helper_that_does_not(self):\n        self.helper()\n"
            "    def test_asserts_through_another_object(self):\n        other.assertTrue(run())\n"
            "    def test_asserts_on_a_mock(self):\n        sent = run()\n        sent.assert_not_called()\n"
            "    def helper(self):\n        run()\n"
        )
        same_name = (
            "class Things(unittest.TestCase):\n    def test_in_a_second_class_of_the_same_name(self):\n        run()\n"
        )
        self.assertEqual(
            silent_tests({"support.py": base, "test_things.py": tests, "test_other.py": same_name}),
            [
                "test_things.py: Things.test_runs_but_checks_nothing",
                "test_things.py: Things.test_calls_a_helper_that_does_not",
                "test_things.py: Things.test_asserts_through_another_object",
                "test_other.py: Things.test_in_a_second_class_of_the_same_name",
            ],
        )
