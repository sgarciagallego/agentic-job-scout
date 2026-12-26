"""Tests for the code's health across the whole repository: no dead code, no unread setting, no test that asserts nothing,
and no import that points the wrong way.

Each rule is in docs/development/standards.md. A per-change check cannot see these, as each one builds up
over many changes, so a test reads every file on every change (decision 0015).
"""

from __future__ import annotations

import ast
import unittest
from collections import Counter
from collections.abc import Iterator
from importlib.util import resolve_name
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


def imports(modules: dict[str, str]) -> set[tuple[str, str]]:
    """Each import of one module of the package by another, as (importer, imported), wherever in the file it stands.

    `modules` maps each module's name inside the package to its source. An import inside a function counts, and so does
    one for type checking only: the module needs the other all the same. One loaded by a name in a string does not, such
    as a command in cli.COMMANDS, as nothing in the source says which module it is.
    """
    ours = {f"rolecrawl.{module}".removesuffix(".__init__"): module for module in modules}
    found = set()
    for importer, source in modules.items():
        package = f"rolecrawl.{importer}".rpartition(".")[0]
        for node in ast.walk(ast.parse(source)):
            named = []
            if isinstance(node, ast.Import):
                named = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                start = resolve_name("." * node.level + (node.module or ""), package)
                named = [f"{start}.{alias.name}" for alias in node.names]
            for name in named:  # a module, or something inside one
                imported = ours.get(name) or ours.get(name.rpartition(".")[0])
                if imported and imported != importer:
                    found.add((importer, imported))
    return found


def chain(start: str, end: str, links: set[tuple[str, str]]) -> list[str]:
    """The shortest way from `start` to `end` along `links`, with both, or nothing when there is none."""
    ways, seen = [[start]], {start}
    for way in ways:  # grows as it is read, so the shortest ways come first
        if way[-1] == end:
            return way
        following = sorted(b for a, b in links if a == way[-1] and b not in seen)
        seen.update(following)
        ways += [[*way, module] for module in following]
    return []


def wrong_ways(layers: dict[str, list[str]], listed: list[str], modules: dict[str, str]) -> list[str]:
    """What breaks the rule of the layers, each with what to do. `layers` go from the highest to the lowest.

    `listed` are the imports let off, each as "importer -> imported".
    """
    placed = Counter(module for those in layers.values() for module in those)
    faults = [
        f"{m}: it has no layer. Put it in the lowest one whose sentence is true of it" for m in modules if not placed[m]
    ]
    faults += [f"{m}: no such module. Take it out of its layer" for m in placed if m not in modules]
    faults += [
        f"{m}: it is in two layers. Keep the lowest one whose sentence is true of it" for m in placed if placed[m] > 1
    ]
    if faults:
        return faults
    layer = {module: name for name, those in layers.items() for module in those}
    height = {name: n for n, name in enumerate(reversed(layers))}
    found = imports(modules)
    let_off = {(a, b) for a, _, b in (entry.partition(" -> ") for entry in listed)}
    up = {(a, b) for a, b in found if height[layer[a]] < height[layer[b]]}
    level = {(a, b) for a, b in found - let_off if layer[a] == layer[b]}
    faults = [
        f"{a} -> {b}: {b} is in {layer[b]}, a higher layer than {layer[a]}. Move what {a} needs down, or pass it in"
        for a, b in sorted(up - let_off)
    ]
    loops = {frozenset(way): way for a, b in sorted(level, reverse=True) if (way := chain(b, a, level))}
    faults += [
        f"{' -> '.join([way[-1], *way])}: a loop inside {layer[way[0]]}. Move what they share to a module below them"
        for held, way in loops.items()
        if not any(smaller < held for smaller in loops)  # one import can close many loops: the smallest shows it
    ]
    for a, b in sorted(let_off):
        if (a, b) not in found:
            faults.append(f"{a} -> {b}: that import is gone. Take it off the list in [wrong_way]")
        elif (a, b) not in up and not chain(b, a, level):
            faults.append(f"{a} -> {b}: it breaks the rule no longer. Take it off the list in [wrong_way]")
    return faults


class ImportDirection(unittest.TestCase):
    """Every import points to its own layer or a lower one, and none closes a loop (scripts/layers.toml, decision 0070)."""

    def setUp(self) -> None:
        self.layers = {"steps": ["draft", "publish"], "notes": ["cards", "roles"], "basics": ["__init__", "names"]}

    def faults(self, sources: dict[str, str], listed: list[str] | None = None) -> list[str]:
        """What the check says of a small package with those layers, where a module not in `sources` is empty."""
        empty = {module: "" for those in self.layers.values() for module in those}
        return wrong_ways(self.layers, listed or [], empty | sources)

    def test_every_module_has_a_layer_and_imports_only_from_its_own_or_a_lower_one(self) -> None:
        kept = files.read_toml(ROOT / "scripts" / "layers.toml")
        layers = {layer["name"]: layer["modules"] for layer in kept["layer"]}
        modules = {
            ".".join(p.relative_to(files.SHIPPED).with_suffix("").parts): p.read_text(encoding="utf-8")
            for p in sorted(files.SHIPPED.rglob("*.py"))
        }
        faults = wrong_ways(layers, kept["wrong_way"]["imports"], modules)
        self.assertEqual(faults, [], "\n".join(["", *faults, "The layers are in scripts/layers.toml."]))

    def test_an_import_of_a_lower_layer_or_of_the_same_one_is_fine(self) -> None:
        sources = {
            "draft": "import json\nfrom . import names, publish, roles\nfrom .cards import told\n",
            "roles": "from . import __version__\nimport rolecrawl.names\n",
        }
        self.assertEqual(self.faults(sources), [])

    def test_an_import_of_a_higher_layer_is_caught_however_it_is_written(self) -> None:
        for source in (
            "from . import draft",
            "from .draft import set_status",
            "from .draft import *",
            "import rolecrawl.draft",
            "from rolecrawl import draft as d",
            "from rolecrawl.draft import set_status",
            "def restore():\n    from . import draft\n",
            "class Role:\n    def restore(self):\n        from .draft import set_status\n",
            "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from .draft import Draft\n",
            "try:\n    from . import draft\nexcept ImportError:\n    pass\n",
        ):
            with self.subTest(source):
                (fault,) = self.faults({"roles": source})
                self.assertTrue(fault.startswith("roles -> draft: "), fault)
                self.assertIn("draft is in steps, a higher layer than notes", fault)

    def test_a_relative_import_from_a_folder_inside_the_package_is_caught_too(self) -> None:
        self.layers["notes"].append("ais.gemini")
        for source in ("from ..draft import set_status", "from .. import draft"):
            with self.subTest(source):
                (fault,) = self.faults({"ais.gemini": source})
                self.assertTrue(fault.startswith("ais.gemini -> draft: "), fault)

    def test_a_loop_inside_one_layer_is_caught_once_and_named_in_full(self) -> None:
        self.layers = {"steps": ["draft", "gate", "publish"]}
        loop = {
            "draft": "from . import gate",
            "gate": "from . import publish",
            "publish": "def main():\n    from . import draft\n",
        }
        (fault,) = self.faults(loop)
        self.assertTrue(fault.startswith("draft -> gate -> publish -> draft: "), fault)
        self.assertEqual(self.faults(loop, ["publish -> draft"]), [])

    def test_an_import_that_closes_many_loops_is_shown_by_the_smallest(self) -> None:
        self.layers = {"shared": ["ai", "common", "llm"]}
        rest = {"ai": "from . import common", "llm": "from . import ai, common"}
        self.assertEqual(self.faults(rest), [])
        (fault,) = self.faults(rest | {"common": "from . import llm"})
        self.assertTrue(fault.startswith("common -> llm -> common: "), fault)

    def test_a_listed_import_passes_and_the_next_one_beside_it_does_not(self) -> None:
        up = {"roles": "from . import draft"}
        self.assertEqual(self.faults(up, ["roles -> draft"]), [])
        (fault,) = self.faults(up | {"cards": "from . import draft"}, ["roles -> draft"])
        self.assertTrue(fault.startswith("cards -> draft: "), fault)

    def test_a_listed_import_that_is_gone_or_breaks_nothing_has_to_leave_the_list(self) -> None:
        for source, reason in (("", "that import is gone"), ("from . import cards", "breaks the rule no longer")):
            with self.subTest(source):
                (fault,) = self.faults({"roles": source}, ["roles -> cards"])
                self.assertTrue(fault.startswith("roles -> cards: "), fault)
                self.assertIn(reason, fault)

    def test_a_module_in_no_layer_in_two_or_in_none_that_exists_is_caught(self) -> None:
        for sources, layers, fault in (
            ({"watch": ""}, {}, "watch: it has no layer"),
            ({"ais.gemini": ""}, {}, "ais.gemini: it has no layer"),
            ({"draft": ""}, {"steps": ["draft"], "notes": ["draft"]}, "draft: it is in two layers"),
            ({"draft": ""}, {"steps": ["draft", "gone"]}, "gone: no such module"),
        ):
            with self.subTest(fault):
                (found,) = wrong_ways(layers, [], sources) if layers else self.faults(sources)
                self.assertTrue(found.startswith(fault), found)
