<!-- Diátaxis: explanation -->
# 0018. Shorter file names in the tracker, and no title heading in its notes

## Status

Accepted, 2026-12-22

## Context

### The request

The owner asked for three things in Obsidian:

- "Job search tracker -> Tracker".
- "Does Calibration still have to be in the folder?"
- "Obsidian has heading 1s in each Obsidian file basically mimicking the main title, remove those."

Renaming the tracker's folder is `tracker_folder`, a setting already, and is handled apart. Nothing here depends on that folder's name.

### What the code does today

Read on `main` at v5.0.1 (`af250cb`).

**The board.** The name is fixed as `tracker.BASE`. `tracker.write` overwrites the file, and runs only from `tracker`, from `init` and from the 5.0.0 status rename. A run and the watcher never write it. `add.board_hint`, `init.offer_tracker_views` and `rename.views_name` read it. So a new value for `BASE` alone would miss an existing board, and the next `tracker` would make a second one.

**Calibration.** `calibrate.write` rewrites `Calibration.md` after every run. Only `calibrate.write` reads it back, to keep the `##` sections you added yourself (`own_sections`). Nothing else in the program reads it. Nothing lists or tidies `Runs/`: `init` makes the folder, `publish.write_run_note` writes `<date>.md` in it, and `run.prune` deletes only from the cache.

**Title headings.** These are the level 1 headings rolecrawl writes:

| Note | Heading | What it says that the file name does not |
|---|---|---|
| `Index`, `Ad` | `# Acme: Frontend Engineer` | The company and role. `Index` also has them as its first two properties; `Ad` does not |
| `Company` | `# Acme` | The company |
| `Application` | `# <folder name>: application` | The role |
| `Runs/<date>.md` | `# Job search run, <date>` | Nothing: the date is also a property |
| `Status` | `# Job search status` | Nothing |
| `Calibration` | `# Pipeline calibration, <date>` | The date of the report |

**What needs one.** No code splits a note by its title: `roles.sections` splits on `## `. Three places in `restructure.py` and `migrate.py` look for one, and only when converting older layouts. Two have consequences:

- **Claude learns the job title from it.** `draft.brief` and `research.find_out` send the `Ad` note's text. Neither names the role anywhere else, so without the heading a draft or the web research may never see the job title. `verify_claims.sources` also reads the advert from that note.
- **`Application` would be rewritten in bulk.** `roles.refresh_documents` runs after every run and rebuilds each `Application` note, top included. Take the heading out of `application_note`, and the first run after an update rewrites every role on the board, unasked.

In `restructure.new_index`, a note with no title gives an empty line and nothing is lost. `new_ad` calls `body.replace("", "", 1)`, which is harmless, then writes a title of its own. `migrate.deep_research` removes the first `# ` line if there is one.

### How established tools do it

All opened on 2026-12-22.

| Source | What it says |
|---|---|
| [Obsidian, Settings](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/User%20interface/Settings.md) | Inline title "Displays the filename as an editable title inline with the file contents. The inline title acts as a heading within Obsidian but does not add a heading to your note." It is a setting, so it can be off |
| [Obsidian, Manage notes](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Files%20and%20folders/Manage%20notes.md) | "When you rename a file, Obsidian automatically updates all the links to that file." [Internal links](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Linking%20notes%20and%20files/Internal%20links.md) says a setting can make it ask first |
| [Obsidian, Create a base](https://raw.githubusercontent.com/obsidianmd/obsidian-help/master/en/Bases/Create%20a%20base.md) | A base can be embedded by its file name, `![[File.base]]`, so its name can be in the user's notes |
| [Obsidian Web Clipper](https://raw.githubusercontent.com/obsidianmd/obsidian-clipper/main/src/managers/template-manager.ts), Obsidian's own tool for saving pages to a vault | The default template names the file `{{title}}`, puts the title in a property, and makes the body `{{content}}` alone, with no title heading |
| [Readwise's Obsidian export](https://docs.readwise.io/readwise/docs/exporting-highlights/obsidian) | "By default, Highlights will insert the title of each document as an H1", in a template the user can change. So practice is divided |
| [markdownlint MD041](https://raw.githubusercontent.com/DavidAnson/markdownlint/main/doc/md041.md) | Wants a first line that is a level 1 heading. Its `level` parameter is for "cases where an `h1` is added externally", which is what an inline title does |
| [WCAG 2.2, Understanding 2.4.6](https://www.w3.org/WAI/WCAG22/Understanding/headings-and-labels.html) | Headings must describe their topic when there are any: "This success criterion does not require headings or labels" |
| [WAI, Headings](https://www.w3.org/WAI/tutorials/page-structure/headings/) | "Skipping heading ranks can be confusing and should be avoided where possible" |

With the inline title on, a note reads as title, then `##` sections. With it off, or in another Markdown viewer, the note starts at `##` with no title. That is the cost of the change.

## Decision

One `feat`, Ask tier. No new setting: two names for one file, or two shapes for one note, would each have to be tested and documented for a preference nobody else has stated.

### 1. New trackers get `Tracker.base`; an existing board keeps its name until you rename it

We will set `tracker.BASE` to `Tracker.base` and keep `Job search tracker.base` as its earlier name. One function, `tracker.base_path(cfg)`, will say which file is the board:

1. `Tracker.base`, if it exists.
2. Otherwise `Job search tracker.base`, if it exists.
3. Otherwise `Tracker.base`, for a new one.

Everything that reads, writes, backs up or prints the board's name will go through it. So `tracker` always rewrites the board you have, and never makes a second.

**rolecrawl will not rename the file.** You rename it in Obsidian, and rolecrawl finds it under either name. A rename there updates your links and embeds, which a rename from outside would not. It leaves the file's contents, and so your own edits to the views, untouched. While the board has its earlier name, `init` will print one line saying this. We found no Obsidian page on what an open tab does, so the change is checked by hand in Obsidian before merging.

If both files exist, `Tracker.base` is the board. `init` and `tracker` will name the other as unused, and delete nothing.

### 2. rolecrawl writes no calibration note

The owner decided this on 2026-12-22, after accepting this note. It replaces a plan to move the note to `Runs/`. In their words: "I don't want a Calibration file in the first place. Calibration should be done in config, evidence etc. Not on another location as well."

- A run no longer writes the report, and `calibrate` writes nothing. It prints the report on stdout.
- The report ends with where each rating comes from: `Evidence.md`, `personal_values` and `tracker_min_fit`. It gains no new analysis.
- A `Calibration.md` you have is never read, changed or deleted, as it may hold sections of your own. While it is there, `init` says in one line that rolecrawl no longer updates it, and that you can delete it.

### 3. No title heading in any note rolecrawl writes, for everyone

We will drop the heading from the notes in the table, and from what `restructure` and `migrate` write when they had to make one up. A heading already in an older note is carried across as now. `Evidence.md` is your own file, so its template keeps its `# Evidence`; delete that line by hand if you like. To lose nothing with it:

- **The job title still reaches Claude.** `draft.brief` and `research.find_out` will send the company and role from `Index`, inside the advert's block, because they are a stranger's words. The web step is still never sent the folder name, whose location comes from your own review. `verify_claims.sources` will add them to the advert's text. No prompt file changes.
- **`Application` keeps the top it has.** `application_note(existing=...)` will keep everything above the first `## `, and build a new top only for a new note. So an update rewrites no `Application` note by itself. It also stops discarding anything you typed there, which it does today.
- **The calibration report's date** moves into its first sentence.

`Ad`, `Company` and `Application` gain no properties to replace the heading. The folder names the role, and `Index` has both.

### 4. `init` offers to take the headings out of existing notes

It asks once, covering `Roles/`, `Archive/` and `Runs/`. It says how many notes would change and that each is a new revision for a sync tool. `--defaults` and `--force` leave the notes alone: nothing needs this done, so a script never does it. `Status` loses its own the next time it is written.

A heading is rolecrawl's only when both are true:

1. It is the first line that is not blank after the properties.
2. It is, character for character, the line this note would have been given, rebuilt from its own data:

| Note | The line must equal |
|---|---|
| `Index`, `Ad` | `# <company>: <role>`, from the role's `Index`, decoded with `Role.value` and passed through `roles.inline` |
| `Company` | `# <company>`, the same way |
| `Application` | `# <folder name>: application` |
| `Runs/<date>.md` | `# Job search run, <date>`, with the file's own name as the date |

Anything else stays: a heading you changed, one on a role whose company, title or folder you renamed, and one from an older layout. `init` says how many it left. This proves the line is ours, not that the note is unedited, so only that line and one blank line after it go. Every other byte stays, My notes and the Log included.

For each note, `init` copies it to `backups/remove-headings-<date>-<time>/`. It then reads it again and checks the line again just before writing. A note changed in the last three seconds (`watch.SETTLE`) is left for the next `init`. If a note is only in the cloud, `init` stops once you say yes, before it changes any. Cards you add are never touched.

### Checked against

The settings, vault writes, terminal output, personal data and documentation checklists. The vault writes list calls a change that moves many notes a breaking one. This moves none, is optional, and no command waits for it.

## Consequences

**It is not a breaking change.** [Releases and CI](../releases-and-ci.md#versions) says "A major version means you have to do something", and here you do not. It leads to 5.1.0, if no other `feat` is released first.

**An update alone cannot break the board.** Until you act, the board keeps its name and works as before. New roles have no title heading and older ones keep theirs, which no code minds. No command stops, and the watcher does not wait.

**What becomes harder:**

- An open `Ad`, `Company` or `Application` note no longer names its employer at the top. With several open, tabs called "Company" look alike, as they do today, but the text no longer settles it. `Index` still shows the company and role as its first properties, unless you hide properties.
- An advert whose own first line is exactly the title rolecrawl would have written is taken for that title, as nothing tells them apart. `Index` still has both parts.
- With the inline title off, or in an exported or previewed single note, there is no title.
- An earlier name has to be supported until a major release drops it.
- Someone who read the calibration note in Obsidian has to run `calibrate` instead. What the command prints stays the report, as at v5.0.1, though the reference page said it was a path.
- After going back to 5.0.x, `tracker` would write a second board under the earlier name, and a run would write `Calibration.md` again. The page on going back must say so.

**Where the names appear**, all changed with the code:

- **Board:** `README.md`, `docs/reference.md`, the closing steps of `init` (which will print the name in use), `tracker.py`'s docstring, and the comment at the top of `templates/job-tracker.css`.
- **Calibration:** `docs/configuration.md` (the `tracker_folder` row), `docs/how-it-works.md`, `docs/reference.md`, `docs/customising.md`, and the docstrings.
- **Tests:** `test_tracker`, `test_init`, `test_ui`, `test_calibrate`, `test_publish`, `test_roles`, `test_restructure`, `test_draft` and `test_research`, with `tests/pinned/job-tracker.css`. The pinned base files do not change.
- **Left alone:** accepted decisions 0003, 0008, 0009 and 0014, which record what was true then, and `CHANGELOG.md`.

The docs gain a how-to for renaming the board, and [Sources](../sources.md) gains the pages above.

**Tests that must exist:** no second board from `tracker` or `init` under either name; no run or command writes a calibration note, and yours is never changed; a first run after the update writes no `Application` note whose documents are unchanged; both prompts contain the job title when the `Ad` note has no heading; an edited heading, My notes and the Log are byte for byte as they were.
