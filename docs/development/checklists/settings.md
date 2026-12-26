<!-- Diátaxis: reference -->
# Checklist: settings and migration

Use this for a new or changed setting, a change to a list in `src/rolecrawl/data/`, or a change to what `./rolecrawl init` asks. Use it too for anything that changes how saved settings, data or notes are laid out. A new setting is Ask tier ([Workflow](../workflow.md)). The sources are listed in [Sources](../sources.md).

<a id="a-new-setting"></a>

## 🔧 A new setting

- [ ] **Anything specific to one person is a setting, never a value in the code.** Names, places, skills, rules and preferences all count.
  Source: project rule, AGENTS.md's Always and Never lists.
- [ ] **A value that suits everyone is a constant in the code, not a setting.** `watch.STUB_SETTLE`, `saved_files.LOCK_WAIT` and `connections.MAX_BODY` are examples.
  Source: project rule, so that a setting is always a choice someone has a reason to make.
- [ ] **The setting is added to `SETTINGS` in `settings.py`,** with its type, its default (or `REQUIRED`) and a description, which becomes its comment in the template.
  Source: project rule, the docstring of `settings.py`.
- [ ] **A setting only the user can answer has a question in `questions.py` or `parts.py`, or a place in `questions.BY_HAND`.** The part it belongs to is where someone can first answer it.
  Source: project rule, [Which question asks for a setting](../terminal-output.md#which-question-asks-for-a-setting).
- [ ] **It is named as a `snake_case` noun, with the unit when there is one:** `office_days_max`, `keep_run_files_days`.
  Source: project convention, AGENTS.md's Conventions.
- [ ] **It has a row in [Configuration](../../configuration.md)** under the group it belongs to. A test fails while any setting in `SETTINGS` has no row there, or a row names no real setting.
  Source: project rule; OpenSSF Best Practices `documentation_interface`, "The project MUST provide reference documentation that describes the external interface (both input and output)" ([criteria](https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md)).
- [ ] **`config.example.toml` and `config.schema.json` are rebuilt with `python3 scripts/build_reference.py`, never edited by hand.** A test compares them with `SETTINGS`, and a Claude Code hook refuses an edit to either.
  Source: project rule, AGENTS.md's Never list.
- [ ] **A wrong value stops with a message that names the file, the setting and how to fix it.** Add the check to `settings.problems()`, and test it on the file's raw contents. Never test it on `config()`'s result, which adds derived paths.
  Source: clig.dev, "Catch errors and rewrite them for humans" ([clig.dev](https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md)); the second half is a project rule, AGENTS.md's Gotchas.

<a id="what-setup-asks"></a>

## 💬 What setup asks

- [ ] **Someone new can answer the question where they sit.** It gives an example, a default or a list to pick from, and says when it can be left for later.
  Source: Nielsen, 5 and 6: "Avoid slips by providing helpful constraints and good defaults" ([Nielsen Norman Group](https://www.nngroup.com/articles/ten-usability-heuristics/)); WCAG 2.2, 3.3.2: "Labels or instructions are provided when content requires user input" ([WCAG 2.2 data](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json)).
- [ ] **An answer it cannot use is explained and asked for again,** with an example of one that works.
  Source: WCAG 2.2, 3.3.1 and 3.3.3: "the item that is in error is identified and the error is described to the user in text" ([WCAG 2.2 data](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json)).
- [ ] **A second `./rolecrawl init` never asks again for what is set,** and goes on from one that was stopped halfway.
  Source: WCAG 2.2, 3.3.7 Redundant Entry ([WCAG 2.2 data](https://raw.githubusercontent.com/w3c/wai-wcag-quickref/gh-pages/_data/wcag22.json)); project rule, [Running setup again](../terminal-output.md#running-setup-again).

<a id="a-shipped-list"></a>

## 📇 A shipped list

- [ ] **An entry in `data/` suits anyone who might use rolecrawl, and can be checked.** The comment above its part says what the fields mean and where the values come from.
  Source: project rule, [Reference lists](../../customising.md#reference-lists).

<a id="files-the-program-writes"></a>

## 📁 Files the program writes

- [ ] **TOML is for files people edit and JSON for files the program writes.**
  Source: project convention, AGENTS.md; TOML "aims to be a minimal configuration file format that's easy to read" ([TOML](https://raw.githubusercontent.com/toml-lang/toml/main/toml.md)).
- [ ] **Nothing is written into the project folder at runtime.** State goes through `saved_files.load_state` and `saved_files.save_state`. A state file that a run and the watcher both write (`saved_files.SHARED_STATE`) is changed through `saved_files.update_state` instead, or one process loses the other's entries. A test fails if `save_state` is given one. Folders go through `files.make_dir`. All of it goes into the folders described in [Where your files live](../../files.md#where-your-files-live).
  Source: project rule, AGENTS.md; the [XDG Base Directory specification](https://specifications.freedesktop.org/basedir/latest/) defines a separate base folder for configuration, data, state and cache.
- [ ] **Shipped prompts, lists and templates are read through `files.find()`, `files.prompt()` or `files.reference()`,** so a user's own copy in `~/.config/rolecrawl/` wins.
  Source: project rule, AGENTS.md's Always list.

<a id="a-breaking-change"></a>

## 💥 A breaking change

- [ ] **Ask the maintainer first.** A change that makes a user do something is a major version.
  Source: project rule, AGENTS.md's Ask first list; Semantic Versioning, "Major version X ... MUST be incremented if any backward incompatible changes are introduced" ([SemVer](https://raw.githubusercontent.com/semver/semver/master/semver.md)).
- [ ] **`./rolecrawl init` moves the user's settings and data across.** It never writes over a file, keeps the original, and asks first. Every other command stops until it's done, as they do while an old `state/` or `runs/` folder exists.
  Source: project rule, AGENTS.md's Ask first list and Gotchas.
- [ ] **While `init` has a step to do, the watcher waits and never exits.** systemd, launchd and Task Scheduler would start it again every 30 to 60 seconds. It looks again by itself, and carries on once `init` has run (`watch.Watcher.waiting_for_init`).
  Source: project rule, [Running rolecrawl](../../upgrading.md#upgrading-from-an-older-version).
- [ ] **Moving a line of output between stdout and stderr is a breaking change too,** as a script would notice.
  Source: project rule, [Terminal output and prompts](../terminal-output.md#which-stream).
- [ ] **The commit has `!` after its type or scope and a `BREAKING CHANGE:` footer saying what the user must run.**
  Source: Conventional Commits 1.0, whose summary says a `BREAKING CHANGE:` footer or a `!` after the type or scope "introduces a breaking API change (correlating with MAJOR in Semantic Versioning)" ([Conventional Commits](https://raw.githubusercontent.com/conventional-commits/conventionalcommits.org/master/content/v1.0.0/index.md)).
- [ ] **Prefer a deprecation in a minor release, and gather breaking changes into one major release.**
  Source: project rule, [Commits, releases and CI](../releases-and-ci.md#versions).
