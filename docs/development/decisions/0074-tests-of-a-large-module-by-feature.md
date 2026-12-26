<!-- Diátaxis: explanation -->
# 0074. The tests of a large module, by feature

## 🚦 Status

Accepted, 2026-12-26

## 🧩 Context

The rule was one file of tests for each module. `tests/test_watch.py` had grown to 4,760 lines under it, with 22 classes of tests. `tests/test_undo.py` had 2,828 lines and 12 classes, one of them for `cards.py`. A change to one feature of the watcher meant finding its tests among those of every other.

How others keep the tests of a large module:

| Project | What it does |
|---|---|
| CPython | Turns the file into a folder, with one `test_*.py` for each feature and the shared helpers beside them. Its runner takes each file as a test module of its own ([`SPLITTESTDIRS`](https://raw.githubusercontent.com/python/cpython/main/Lib/test/libregrtest/findtests.py)) |
| pytest | Asks for files named `test_*.py`, with "unique names" when the folders are no packages ([good practices](https://raw.githubusercontent.com/pytest-dev/pytest/main/doc/en/explanation/goodpractices.rst)). That page says nothing on the size of a file |

## 🎯 Decision

**1. A module with many tests has one file for each feature,** called `tests/test_<module>_<feature>.py`. `test_watch_drafts.py` has the tests of the drafts that the watcher starts. What belongs to no single feature stays in `tests/test_<module>.py`.

**2. The files stay side by side in `tests/`.** Their names put them next to each other in any list.

**3. Helpers that two files share go in `tests/support.py`,** as before. A class of tests that another file builds on is reached through its module, as in `test_undo.WhatAMoveBackUndoes`. Imported by its own name, it would have its tests run in both files.

**4. A split is a commit of its own, and every test moves whole.** The names of the tests, and the number of assertions in each, are the same before and after.

**5. No number of lines makes a split due.** `test_draft.py` and `test_llm.py` have over 2,800 lines each, and stay as they are until someone has work to do in one of their features.

### Rejected

| Option | Why not |
|---|---|
| One file for each module, whatever its size | It is the simplest rule, and most modules keep to it. In these two files it no longer helped anyone to find a test |
| A folder for each module, as CPython has | Three checks look in `tests/` and in no folder under it: `AssertingTests` in `test_code_health.py`, and `TestNames` and `AgentInstructions` in `test_documentation.py`. The first two would let a test in a folder pass unseen. `scripts/areas.toml` would need a new pattern too. All of that can be changed, but a folder would give nothing that the names do not |
| A limit on the lines of a file, with a check | Four more files have over 2,500 lines, and all would have to be split at once, for no change that needs it |

## 📈 Consequences

- A change to one feature of `watch.py` or `undo.py` has its tests in one file of 1,100 lines at most.
- `cards.py` has a file of tests of its own, `test_cards.py`.
- `tests/support.py` has grown to 1,684 lines, as it now has the boards that these tests share. It also loads more of the package, so each file that uses it starts a little later.
- No gain in speed is claimed. The same tests run, with the same work in each.
- `git log --follow` does not lead from a new file to the old one. `git blame -C` still finds the commit that wrote a line before it moved.
- Users see no change, and there is nothing to do.
- It was checked against the checklists for code, contributing and documentation. No dependency is added.
