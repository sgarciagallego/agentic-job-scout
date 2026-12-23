<!-- Diátaxis: explanation -->
# 0030. A standard for every file

## 🚦 Status

Accepted, 2026-12-23

## 🧩 Context

People and AI agents both change rolecrawl, and have only the repository to go by. Each change should follow the recognised practice for what it touches. Two things stood in the way:

- **Some areas had no checklist.** These were code, tests, what a contributor has to follow, how easy the board and notes are to use, and accessibility outside the docs.
- **Nothing asked for the checklists.** CI passed a pull request with every box empty. An instruction is followed most of the time, not every time ([Keeping the standard](../workflow.md#keeping-the-standard)).

A list of areas also goes out of date as files are added, and nobody notices what it leaves out.

What established projects do:

| Source | What it says or does |
|---|---|
| [GitHub, code owners](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners) | One file maps patterns of paths to who must review them |
| [Google, what to look for in a review](https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/looking-for.md) | "Make sure the CL follows the appropriate style guides" |
| [Google, the standard of review](https://raw.githubusercontent.com/google/eng-practices/master/review/reviewer/standard.md) | "if a reviewer makes it very difficult for _any_ change to go in, then developers are disincentivized to make improvements in the future" |

## 🎯 Decision

**1. One map covers the whole repository.** `scripts/areas.toml` gives each area its files, its standard and its checklist. A test fails when a tracked file has no area. No pattern may take in everything in a folder, or a new kind of file would pass unseen. The table on the workflow page is written from the map.

**2. CI asks for the checklists.** `scripts/check_change.py` works out the areas from the changed files. It fails until each area's box is ticked, or its line says why it does not apply. A short true reason will do, and a stock phrase such as "N/A" will not. It names the lines. The base branch's copy of the map decides, and the pull request's own copy counts only for a file the first does not know.

**3. The code is read as well as the paths.** A changed sentence in any module counts as terminal output. A new or changed call that fetches, writes to the vault or asks Claude counts for its area. So does a change to the code that defines what an area protects.

**4. Three checklists are added:** [code and tests](../checklists/code.md), [the board, notes and alerts](../checklists/board.md), and [contributing and checks](../checklists/contributing.md). Setup, the terminal, the PDFs and the container gain items in the lists they already had.

**5. Something new starts with its standard.** [When no standard fits](../workflow.md#when-no-standard-fits) gives the steps. This note covers a pull request whose only Ask change is a path added to an area that exists.

**6. A new feature is written into the pages that exist,** where a reader would look for it. [Where a change goes](../documentation.md#where-a-change-goes) holds the rule. A design note alone no longer counts as the docs of a `feat`.

**7. The reviewer checks the change, not the box.** It opens each checklist and looks for the line that keeps or breaks an item. It reads each changed page whole.

### Rejected

| Option | Why not |
|---|---|
| A pattern that catches every file left over | The test would never fail, and a new kind of file would have no standard |
| Every box on every pull request | A small fix would meet twelve. People tick what they do not read |
| A separate checklist for tests, for usability and for accessibility | Each would be read with another one every time |
| Any changed call that prints counts as terminal output | Tried on past changes, it flagged refactors and missed messages built in one module and printed in another |
| Count the words of a reason | It passed "N/A - n/a" and refused "typo fix" |
| A module's whole path, when one part of it matters to an area | Tried on past changes, it asked small fixes for a fifth box |
| Ask the author which areas apply | That is what the empty boxes did |

## 📈 Consequences

**What becomes easier.** A contributor is told which lists to read, by name. A file of a new kind cannot arrive without someone choosing its standard.

**What becomes harder:**

- Every pull request but release-please's and Dependabot's has boxes to tick. Tried on the changes merged before this, those of up to 150 lines needed four at most. A change to most of the code needs up to twelve.
- A new kind of file needs a line in the map, which is an Ask change.
- A tick or a reason can still be untrue. CI cannot tell, so the reviewer and the maintainer have to.
- The script sees sentences of four words or more. It misses a shorter message, and personal data used in a new way.

**It applies from the next pull request.** CI judges each one with the base branch's copy of the script. One that is open when this merges is held to it at its next push or edit. Its author adds the lines the check names.

Nothing changes for someone who uses rolecrawl.
