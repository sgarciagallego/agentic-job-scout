<!-- Diátaxis: explanation -->
# 0075. Moved code keeps its checks

## 🚦 Status

Accepted, 2026-12-26

## 🧩 Context

`common.py` has 2,182 lines on many subjects, from your settings to fetching a page. `collect.py` and `watch.py` are nearly as large, or larger. The 22 imports that [decision 0070](0070-imports-point-one-way.md) lists point the wrong way, most of them because one small thing is in the wrong module. Mending either means moving code from one module to another, in many small changes.

Several lists name code by the module it is in. When code moves and its list does not follow, a check can stop applying to it:

| The list | What it decides | When it does not follow |
|---|---|---|
| `paths` in `scripts/areas.toml` | Which checklists a changed file owes | **Nothing fails.** The new module counts as code and no more |
| `FETCHING` in `scripts/check_change.py`, and the same list on the [workflow page](../workflow.md#which-tier) | A `feat` in a module that fetches is Ask | **Nothing fails** for a new module that is left out |
| The code map on the page on [the pipeline](../pipeline.md#the-code) | Where someone new looks | **Nothing fails** |
| The descriptions of the skills in `.agents/skills/` | Which checklist an agent reads before it starts | **Nothing fails** |
| `calls` and `defines` in `scripts/areas.toml` | Which checklists a changed call or function owes | A test fails |
| `TABLES` and `SCHEMAS` in `scripts/check_change.py` | A new setting, command or property is Ask | A test fails |
| The names on the pages of rules, such as the [threat model](../threat-model.md) | What holds a rule | A test fails |

All of these files make a change Ask. Decision 0030 covers a path added to an area, and 0070 covers the file of layers. Nothing covers the rest, so each move would need a design note that repeats this one.

How others handle it:

| Project | What it does |
|---|---|
| Rust | A check of its own reads the file that says who is told about which path. It fails on one "which doesn't exist" ([tidy](https://raw.githubusercontent.com/rust-lang/rust/main/src/tools/tidy/src/triagebot.rs)). It cannot see a path that is missing |
| Google | "moving and renaming a class should be in a different CL from fixing a bug in that class" ([small changes](https://raw.githubusercontent.com/google/eng-practices/master/review/developer/small-cls.md)) |

## 🎯 Decision

**1. Code that moves takes its checks with it, in the same change.** What a change to that code owed before, it owes after. So:

- A new module joins each area whose `paths` held the old one, when the code that moved is why the old one was there.
- A name in `calls`, `defines`, `TABLES`, `SCHEMAS` or a page of rules gets its new module.
- A new module that fetches, or that says what may be fetched, joins `FETCHING` and the list on the workflow page.
- A new module gets its line in the code map, and its name in a skill's description that names the old one for that code.

**2. A move changes nothing else.** The code that moves stays as it is, apart from the module names it calls through. The old module keeps no second name for what has left it, and every caller and test uses the new place.

**3. This note covers a pull request that moves code, when each of its Ask changes is one of those in 1.** It also covers:

- a line that is added to `defines`, so that the code goes on owing a checklist
- the new module's name in a caller or on a page that is Ask, such as `llm.py`. The golden run is still owed there

It does not cover:

- a new area, a path or a name that leaves an area while its code is still there, or a pattern that takes in less
- a rule that is worded another way, or a check that does another thing
- a change to what rolecrawl does

Each of those needs a note of its own.

**4. The [code checklist](../checklists/code.md#the-code) asks for the four that no test sees.** The reviewer compares the areas of the old module with those of the new one.

### Rejected

| Option | Why not |
|---|---|
| A design note for each move | They would all say the same thing, and hide the notes that matter |
| Take these files off the list of Ask paths | They hold the rules, so any other change to them has to stay Ask |
| A test that asks for the areas of a new module | It can see that a module has no area but code. It cannot tell whether that is right, and for 20 modules today it is |
| Folders in place of flat files, so that an area could name a folder | At least twelve checks look for `src/rolecrawl/*.py` and in no folder under it |

## 📈 Consequences

- A move is one kind of change, with one list to go through.
- Four of the seven lists still rest on a person looking.
- `git blame -C` finds who wrote a line before it moved. `git log --follow` does not, as the old file stays.
- Someone with a branch open while code moves has to bring `main` in, and may have to change a module's name in it.
- Users see no change, and there is nothing to do.
- It was checked against the checklists for code, contributing and documentation. No dependency is added.
