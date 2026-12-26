<!-- Diátaxis: explanation -->
# 0070. Imports point one way

## 🚦 Status

Accepted, 2026-12-26. Changed in part by [0076](0076-no-import-is-let-off.md), which takes the list away now that it is empty.

## 🧩 Context

`src/rolecrawl/` has 82 modules in one folder, with 595 imports between them. 56 of the modules are tied in one loop, where following the imports leads from any of them to any other. `ai.py`, `files.py` and `ui.py` form a second loop. So a part cannot be split off, or read alone, without the rest.

With the layers set out here, 22 imports break the rule, and 20 of them are inside functions. All but one, from `discover.py` to `init.py`, are part of a loop. Two modules that import each other at the top may fail to load, so one of the imports moves into a function. That also hides it: nothing says when one more is added.

How established tools treat this:

| Tool | What it does |
|---|---|
| [Import Linter, layers](https://import-linter.readthedocs.io/en/stable/contract_types/layers/) | "higher layers may depend on lower layers, but not the other way around". With `exhaustive`, every module needs a layer |
| [Import Linter, acyclic siblings](https://import-linter.readthedocs.io/en/stable/contract_types/acyclic_siblings/) | A second contract, which "forbids dependency cycles between siblings" |
| [ArchUnit, frozen rules](https://www.archunit.org/userguide/html/000_Index.html#_freezing_arch_rules), for Java | Records what breaks a rule on the day it starts. Later runs "only report new violations", and what is fixed leaves the record |
| [Packwerk](https://github.com/Shopify/packwerk/blob/main/USAGE.md), for Ruby | Keeps such a list too, which "should not be added to, but worked off over time" |

## 🎯 Decision

**1. Every module has a layer.** There are six: `start`, `tasks`, `steps`, `notes`, `shared` and `basics`. `scripts/layers.toml` holds them, with a sentence on what belongs in each. A module goes in the lowest layer whose sentence is true of it. The page on [the code](../pipeline.md#the-code) links to that file and repeats none of it.

**2. A module imports only from its own layer or a lower one, and no loop is left inside a layer.** Without the second half, two modules of one layer could still need each other.

**3. An import counts wherever it stands.** One inside a function ties two modules as one at the top does. One for type checking only counts too, as in Import Linter by default. The only one today, in `cli.py`, points down, so the stricter rule costs nothing. A module that is loaded by its name in a string does not count: `cli.py` starts each command so, and `ai.py` each AI.

**4. The 22 imports that break the rule are listed, and the list only gets shorter.** The test fails on an import that breaks the rule and is not listed. It also fails on a listed one that is gone, or that breaks the rule no longer. It cannot tell that one was added to the list, so the review holds that. This is an exception to [Keeping the standard](../workflow.md#keeping-the-standard), which allows no list of ignored failures. Removing all 22 first would take several changes, with nothing to stop a new one meanwhile.

Two things pass the test:

- **Another import between the two modules of an entry.** They are tied already, and the entry stays until every import between them is gone.
- **A new loop that goes through a listed import,** as loops are looked for with those left out. An import from `cards.py` to `changes.py` would close one through `roles.py`. It goes when the listed import does, and an empty list means no loop at all.

**5. The check is a test of our own,** `ImportDirection` in `tests/test_code_health.py`, on the standard library.

**6. This note covers a pull request whose only Ask change is in `scripts/layers.toml`,** when it does one of these:

- puts a module in a layer that exists, moves it to another, or takes it out
- takes an import off the list

A new layer, or an import added to the list, needs a note of its own.

### Rejected

| Option | Why not |
|---|---|
| Import Linter 2.18 | Others test and maintain it. It names the line of each import, and follows chains through modules that have no layer, but here every module has one. It brings six more packages to every contributor's computer, one of them compiled. It says nothing of a listed import that breaks the rule no longer |
| Layers alone, or the rule on loops alone | The first misses 13 of the 22. The second cannot say where a new module goes, or which of two imports is the wrong one |
| One order for all 82 modules | Nobody could remember it, and each new module would need its place in it |
| Wait until the 22 are gone | See 4 |

Import Linter was run once, with the same layers and the same list. It found the same imports as the test, 549 at the time, passed, and failed with any one of the 22 taken off.

## 📈 Consequences

- Someone new can tell from one file where a module goes, and what it may use.
- A new module needs a line in that file, and the test says so.
- A helper that two layers need has to move down. That is more work than an import inside a function.
- The list shows what is left to untie. Many of the 22 borrow one small thing, such as `hint` from `init.py`, which four modules import.
- The rule sees imports alone. Two modules that share a file on the disk or a global are still tied.
- Users see no change.
- It was checked against the checklists for code, contributing and documentation. No dependency is added.
