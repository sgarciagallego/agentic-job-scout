# AGENTS.md

rolecrawl is a job search pipeline you run for yourself. It collects adverts, filters them by rule, has an AI review the rest, and tracks them in Obsidian. For what it does and how to use it, read the [README](README.md). This file holds only what an agent needs and the README leaves out.

**Stack:** Python 3.12 or later, standard library only. Ruff, mypy (strict) and pre-commit come from the system's packages, or from pipx where one is missing or differs, so there's no virtual environment ([CONTRIBUTING.md](CONTRIBUTING.md)). The AI is reached over HTTP, through its own program (Claude Code or Codex), or through the optional `anthropic` package. `ai.py` has the table of them. The tracker is Obsidian Bases over Markdown notes.

## 💻 Commands

Run these from the project root. Everything runs from a clone, with nothing to install.

| Task | Command |
|---|---|
| Every check, as the commit hook runs them | `pre-commit run --all-files` |
| All tests, several files side by side | `python3 scripts/run_tests.py` |
| All tests, as an agent runs them (capped, so a runaway only kills its own scope; Linux only, so on macOS run the line above) | `systemd-run --user --scope -p MemoryMax=3G -p TasksMax=800 timeout 300 python3 scripts/run_tests.py` |
| One test class | `python3 -m unittest tests.test_gate.GateRules` |
| Lint and format | `ruff check --fix . && ruff format .` |
| Type check | `mypy` |
| Rebuild the settings template, the schema, the Names, Short options and systems sections of the reference and the workflow's Checklists table | `python3 scripts/build_reference.py` |
| Golden review cases (real calls to the AI in `tests/config.toml`, about a minute, on the user's plan) | `ROLECRAWL_REVIEW=1 python3 -m unittest` |
| Any command | `./rolecrawl <command>`; `./rolecrawl` lists them |
| The tier of this branch, and what it still owes | `PR_TITLE="fix(gate): …" PR_BODY="Tier: Show" python3 scripts/check_change.py --base origin/main --head HEAD` |
| Try a command in a throwaway home, offline, without an AI (Linux only: it needs `unshare`) | `scripts/sandboxed.sh <command>` |

## 🚦 Every change has a tier

Find it before you start; CI works it out too and fails a pull request that owes something ([workflow.md](docs/development/workflow.md)).

| Tier | When | It owes |
|---|---|---|
| Ship | `docs`, `chore` or `style` that changes no Python in `src/rolecrawl/`, and no Ask rule applies | Checks pass |
| Show | A `fix`, a `refactor`, a small `feat` in one module | An issue with acceptance criteria, tests, docs, the checklists, an independent review |
| Ask | A new command or setting, a prompt or a schema the AI answers in, a status or role property, or a feat that fetches. Also a dependency, a workflow or check, a breaking change or a convention: what `scripts/check_change.py` makes Ask. Raise a change to Ask yourself when it handles personal data in a new way | All of Show, and a design note in `docs/development/decisions/` the maintainer accepts before any code |

For each area a change touches, go through its checklist in [docs/development/checklists/](docs/development/workflow.md#checklists). Tick it in the pull request, or say there why it does not apply. CI fails one left empty. In Codex, Copilot and Claude Code each is also a skill in `.agents/skills/`. For Show and Ask, have the `reviewer` subagent read the diff against the acceptance criteria, and the `verifier` run any changed command (`.claude/agents/`).

## 📚 Before you change…

Read the page for the area first. Each one gives the standard it follows and its sources.

| Area | Read |
|---|---|
| Anything: which tier it is and what it owes | [docs/development/workflow.md](docs/development/workflow.md) |
| Anything a user or contributor reads: the README, `docs/`, `--help`, an error message | [docs/development/documentation.md](docs/development/documentation.md) |
| What a command prints or asks, errors, `./rolecrawl init` | [docs/development/terminal-output.md](docs/development/terminal-output.md) |
| Commits, releases, workflows, Dependabot, the repository's settings | [docs/development/releases-and-ci.md](docs/development/releases-and-ci.md) |
| Any convention, or to check one against its standard | [docs/development/standards.md](docs/development/standards.md) |
| A setting | [docs/configuration.md](docs/configuration.md), then the steps under Boundaries below |
| Prompts, reference lists | [docs/development/prompts-and-lists.md](docs/development/prompts-and-lists.md), [docs/customising.md](docs/customising.md) |
| An AI: adding one, or what one is asked, given or paid | [docs/development/adding-an-ai.md](docs/development/adding-an-ai.md), [docs/development/ai-calls.md](docs/development/ai-calls.md) |
| Where files live, environment variables | [docs/files.md](docs/files.md#where-your-files-live), [docs/commands.md](docs/commands.md#environment-variables) |
| A pipeline stage (discover, collect, gate, review, pay, publish) | [docs/development/pipeline.md](docs/development/pipeline.md) |
| The board, the watcher, role notes, the bin | [docs/development/board-and-watcher.md](docs/development/board-and-watcher.md), [docs/board-reference.md](docs/board-reference.md) |
| The lock, or a file that a run and the watcher both save | [docs/development/shared-files.md](docs/development/shared-files.md) |
| A command, the README, or what a user reads to set up and run it | [docs/operations.md](docs/operations.md), and the README's quick start |
| CV and cover letter drafting or checks | [docs/development/drafting.md](docs/development/drafting.md), [docs/application-rules.md](docs/application-rules.md) |
| The container image or running on a server | [docs/development/container.md](docs/development/container.md), [docs/deployment.md](docs/deployment.md), [docs/vault-sync.md](docs/vault-sync.md) |
| Notifications and the status note | [docs/alerts.md](docs/alerts.md) |

## 🚧 Boundaries

**Always**

- Follow the recognised standard for whatever you touch: `scripts/areas.toml` maps every file to its area, standard and checklist. When none fits, as for a new kind of file or tool, find the recognised one and read it at its source. Add it to the map before you write the code ([When no standard fits](docs/development/workflow.md#when-no-standard-fits)).
- Finish with `pre-commit run --all-files` passing, and show its output. In Claude Code, a Stop hook (`.claude/hooks/check-before-stop.sh`) runs it on uncommitted work and sends back any failure.
- Make anything specific to one person (names, places, skills, rules, preferences) a setting. Add it to `SETTINGS` in `settings.py` and to `docs/configuration.md`, then rebuild the template and schema. Say where `./rolecrawl init` asks for it too: in `questions.py` or `parts.py`, or `questions.BY_HAND` when nothing does ([Which question asks for a setting](docs/development/terminal-output.md#which-question-asks-for-a-setting)).
- Save runtime files through `saved_files.py`: `load_state` and `save_state`, and `files.make_dir` for folders. They go in the XDG folders described under [Where your files live](docs/files.md#where-your-files-live).
- Read shipped prompts, lists and templates through `files.find()`, `files.prompt()` or `files.reference()`, so a user's copy in `~/.config/rolecrawl/` wins.
- Update the README and `docs/` in the same change, in British English, plainly, with no em dashes and no negative contractions. Keep each guide within [the limits](docs/development/documentation.md#pages-that-people-can-scan), so that people can scan it. Write for a reader who has only the repository: no conversation, private plan or one-off event. Give each `##` heading an emoji, and an anchor except in a design note ([Emojis in headings](docs/development/documentation.md#emojis-in-headings)). Leave `CHANGELOG.md` alone: release-please writes it from `feat` and `fix` commit summaries, so write those for a user.
- Follow the rules for CVs and cover letters in [docs/application-rules.md](docs/application-rules.md).
- Give every user-facing change what [documentation.md](docs/development/documentation.md#what-every-change-owes) says it owes. That's a reference entry for each new or changed command, option, setting, status, role property and file location. An error message says by itself what to do. It's also a how-to for each new task, and a README that is still true. Write each into the page and section where a reader would look for it, never as a "new feature" note at the end. Then read the whole page again ([Where a change goes](docs/development/documentation.md#where-a-change-goes)).

**Ask first**

- Before changing a format, layout or convention: find how established tools do it, and bring the maintainer the practice and its sources.
- Before a breaking change. It also needs `./rolecrawl init` to move the user's settings and data across. Ask first, never write over a file, and keep the original. Have other commands stop until it's done.
- Before adding a dependency.
- Before committing or pushing.

**Never**

- Write into the project folder at runtime.
- Hard-code anything specific to one person.
- Edit `config.example.toml` or `config.schema.json` by hand: they're generated from `SETTINGS`.
- Let a test read the user's folders, use the network or call an AI. Mock `rolecrawl.llm`.
- Commit personal data. `tests/config.toml`, `tests/evidence.md` and `tests/golden.json` hold a fictional user and public adverts only.
- Silence Ruff or mypy without a comment saying why.

## 📐 Conventions

The package uses the [src layout](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/): one module per pipeline stage or command in `src/rolecrawl/`. Each module has a layer in `scripts/layers.toml`, and imports only from its own or a lower one, inside functions too. A new command is a `main()` listed in `COMMANDS` in `cli.py`. The files it ships live inside the package, so a wheel carries them: `prompts/`, `data/`, `templates/`, `systemd/`, `images/`, the settings template and schema. A new one needs a pattern in `[tool.setuptools.package-data]`, which a test checks. Start another command with `files.command()`, never by path to `./rolecrawl`. Print what a person reads through `ui.py`, never raw ANSI codes, and stop a command with `sys.exit("message")`, which `cli.py` shows as an error ([terminal-output.md](docs/development/terminal-output.md)). TOML is for files people edit and JSON for files the program writes.

Ruff and mypy, configured in `pyproject.toml`, enforce PEP 8 naming, import order, `pathlib`, log formatting, module docstrings and `from __future__ import annotations`. What they leave unchecked is shown here:

```python
# ✅ From files.py: a docstring saying what comes back, and a stop that says how to fix the mistake
def read_toml(path: Path) -> dict[str, Any]:
    """A TOML file, or a stop that names the file and the line with the mistake."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise SystemExit(f"{path} has a mistake in its TOML: {e}. Check the quotes, commas and brackets there.") from e


# ✅ A personal value comes from the settings
floor = cfg["salary_floor"]
# ❌ Never hard-coded for one person
floor = 60000
```

- Type settings with the `Config` alias from `settings_file.py`, and adverts with `Job` from `listings.py`.
- Name settings as `snake_case` nouns, with the unit when there is one: `office_days_max`, `keep_run_files_days`.
- Name environment variables `ROLECRAWL_` and then upper case letters, digits and underscores.
- Name files and folders in lowercase with hyphens (`gap-labels.toml`), apart from Python modules and the conventional uppercase root files.
- Put a module's tests in `tests/test_<module>.py`, or in one file per feature when it has many: `tests/test_<module>_<feature>.py`. Shared helpers go in `tests/support.py`. Name each test after the behaviour it checks, as a sentence, in a `TestCase` class per feature: `GateRules.test_hybrid_without_remote_wording_drops`. When the pipeline misjudges a real advert, add it to `tests/golden.json`.
- Write commits as [Conventional Commits](https://www.conventionalcommits.org/) (the commit-msg hook checks them): `type(scope): summary`, scoped to the module or area, with a body that says why. A breaking change gets `!` and a `BREAKING CHANGE:` footer saying what the user must run.

## 💡 Gotchas

- `config()` returns the settings plus derived paths (`tracker_dir`, `roles_dir`, `runs_dir`, `apps_dir`). Check raw settings with `settings.problems()` on the file's contents, not on `config()`'s result, or the derived paths are reported as unknown settings.
- Every command except `./rolecrawl init` and `./rolecrawl status` stops while the project still has an old `state/` or `runs/` folder, until init moves it. That's deliberate: a run from empty folders would review every advert again.
- In `prompts/review.md`, the field names the AI is asked for are fixed by `SCHEMA` in `review.py`. For research it's `LIGHT_SCHEMA` in `research.py`, and for drafting the schemas in `draft.py`. Rename one in both places, or the answer fails to parse; tests compare each schema with its prompt. The `##` headings in `prompts/research-web.md` and `prompts/research-writing.md` are fixed the same way, by `WEB_SECTIONS` and `WRITING_SECTIONS` in `research.py`. Those split the headings in `layout.py` and `PREPARED` in `roles.py`, and a test compares them. Every heading, row and limit of words of a note is in `layout.py`. Roles from before it keep the layout of `roles.py`, so ask `layout.fixed` first.
- A role's notes are rewritten whole only when they're created. After that, change `Index` with `set_field` and the others through `layout.py` (`with_log_line`, `record`, `renewed`), and write with `vault_files.change_note`. Any other file in the vault goes through `vault_files.write_note`, so a full disk or a stop loses nothing (a test checks). What rolecrawl takes away is never deleted there: `binned.put` moves it to the bin. Every write is a sync revision, and the user may be editing the same note on another device.
- Change a role's `status` with `draft.set_status(..., only_from=...)`, which reads the note again first, so a card the user moved meanwhile stays where they put it.
- Nothing in the default test run may reach an AI. `tests/__init__.py` sets `ROLECRAWL_NO_AI`, so no AI's module makes a call. The golden cases, and a test that puts a stand-in in an AI's place, take it off with `ai_allowed()`. `GoldenReview` (`tests/test_review.py`) is skipped unless `ROLECRAWL_REVIEW` is set. `ai_program.py` sets `ROLECRAWL_HEADLESS=1` on every program it starts, which makes the Stop hook exit at once. rolecrawl's own calls turn hooks off as well, so the variable is a second guard. Without either, a headless run fires the hook, and the hook runs the tests. If a test reached an AI, each run would start more, until the machine is out of memory. Keep a class's decorators with it when moving tests.
- `tests/__init__.py` sets `ROLECRAWL_CONFIG`, `ROLECRAWL_HOME` (standing in for the XDG config folder) and the XDG data, state and cache variables. So run tests through `python3 -m unittest`, never by running a test file with `python3` directly. A script for a trial starts with `import tests`. When `rolecrawl` was loaded first, they stop, as it would work in the user's own folders. It also sets `ROLECRAWL_NO_ALERTS`, which mutes `notify.py`: a test about alerts unsets it and fakes the sending. It starts `tests/no_network.py`, so a test that tries to reach another computer fails, even when the code catches the error. Mend that test's stand-in, never the guard. `tests/support.py` moves every home path in `CFG` into the tests' temporary folder, so use `CFG`, never `config()`, for anything a test writes.
- TOML format-on-save is off in `.vscode/settings.json`: the formatter's layout differs from `build_reference.py`'s, and a test compares them.

## 🧹 Keeping this file useful

What you learn that the next person would need goes in the page for its area under `docs/development/`, in the same change. An agent's own memory is not enough, as nobody else can read it.

Add a line here when an agent makes the same mistake twice, and remove one when a tool starts enforcing it. A rule that must never be broken belongs in a check (a test, a Ruff rule or a hook), not only here.

Keep this file to what's needed in every session, under 200 lines. Every line is read on every task, and longer files are followed less closely ([Claude Code](https://code.claude.com/docs/en/memory)). Detail for one area goes in its page under `docs/development/`, linked from the table above, so it's read only when that area changes. That works in every agent. `@` imports load everything at once, and nested AGENTS.md files load differently from tool to tool ([AGENTS.md](https://agents.md/), [Codex](https://learn.chatgpt.com/docs/agent-configuration/agents-md)).
