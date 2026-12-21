<!-- Diátaxis: how-to -->
# Workflow

Every change to rolecrawl follows this page, whoever or whatever makes it. How much a change owes depends on its risk, in three tiers. The tier comes from the paths a change touches and its commit type, not from anyone's judgement, and CI works it out and checks it.

The tiers are adapted from [Ship / Show / Ask](https://martinfowler.com/articles/ship-show-ask.html), where Ship merges with no review, Show opens a pull request for feedback but merges without waiting, and Ask waits for feedback before merging. Here `main` only takes changes through a pull request with CI passing, so every tier opens one; the tier decides what that pull request owes.

## Which tier

| Tier | A change is this tier when | Examples |
|---|---|---|
| Ship | Its type is `docs`, `chore` or `style`, and nothing under Ask applies | A typo, a reworded page, a comment |
| Show | Nothing under Ask applies, and it isn't Ship | A `fix`, a `refactor`, a small `feat` inside one module |
| Ask | Any of the rules below | A new command or setting, a prompt, a new job source, a dependency, a workflow, a breaking change, a convention |

A change is Ask tier when:

- its title has `!`, or its body a `BREAKING CHANGE:` footer
- it touches a path in `ASK_PATHS` in `scripts/check_change.py`: `src/rolecrawl/prompts/*`, `.github/workflows/*`, `.github/dependabot.yml`, `.pre-commit-config.yaml`, `.claude/settings.json`, `.claude/hooks/*`, `.claude/agents/*`, `.claude/skills/*`, `.agents/skills/*/*`, `release-please-config.json`, `Dockerfile`, `AGENTS.md`, `docs/development/*.md`, `docs/development/checklists/*` or `scripts/*`, where `*` stands for one file or folder name. A design note in `docs/development/decisions/` is not Ask tier on its own: it is how an Ask change starts
- it adds, removes or changes an entry in `COMMANDS` (`cli.py`), `SETTINGS` (`settings.py`), `STATUSES` (`tracker.py`) or `PROPERTIES` (`publish.py`); a reworded description doesn't count
- it changes `dependencies`, `optional-dependencies` or `requires-python` in `pyproject.toml`
- it is a `feat` that touches more than one module in `src/rolecrawl/`, a module that fetches from the network (`common.py`, `collect.py`, `direct.py`, `discover.py`, `liveness.py`, `data/hosts.toml`), or `init.py`, which asks the user

To see the tier of your own branch before opening a pull request:

```sh
PR_TITLE="fix(gate): keep remote roles that a board tags Hybrid" PR_BODY="Tier: Show" \
  python3 scripts/check_change.py --base origin/main --head HEAD
```

You may treat a change as a higher tier than it is. You can't treat it as a lower one: CI fails a pull request whose body names a lower tier than the rules give.

## Definitions of done

A definition of done is "a formal description of the state of the Increment when it meets the quality measures required for the product" ([the Scrum Guide](https://scrumguides.org/scrum-guide.html)). A change is done when every line for its tier is true.

### Ship

- [ ] `pre-commit run --all-files` passes, and CI is green.
- [ ] The pull request body says `Tier: Ship`.
- [ ] Docs changes follow the [documentation checklist](checklists/documentation.md).

### Show

Everything in Ship, and:

- [ ] An issue with acceptance criteria exists, opened with the "Planned change" form, and the pull request links it (`Closes #123`).
- [ ] Tests cover the change, in `tests/test_<module>.py`, without the network, Claude or anyone's own folders. A `feat` or `fix` that changes code in `src/` changes `tests/` too; CI checks.
- [ ] Every new or changed command, option, setting, status, role property, file location and error message a user can meet has its reference entry; every new task a user can do has a how-to; the README's overview and daily use are still true ([Documentation](documentation.md#what-every-change-owes)). A `feat` changes `docs/` or the README; CI checks.
- [ ] The checklist for each area the change touches is gone through, and the pull request template's boxes are ticked.
- [ ] An independent review has been done against the issue's acceptance criteria (see [Review](#review)), and what it found is fixed or answered in the pull request.
- [ ] The title is a Conventional Commit, with a `feat` or `fix` summary written for someone using the tool.

### Ask

Everything in Show, and:

- [ ] A design note in `docs/development/decisions/`, written from the [template](decisions/template.md), was accepted by the owner **before any code was written**. The pull request links it; CI checks it exists and says Accepted.
- [ ] A change to the review prompt, `review.py`, `llm.py` or a `*_model` setting has a golden run on its pushed branch, pasted in the body under `Golden run on <commit>:`; CI checks the commit is in the pull request ([prompts checklist](checklists/prompts.md#testing-it)).
- [ ] A new check is shown failing on a deliberately bad sample, then passing.
- [ ] A breaking change has `!`, a `BREAKING CHANGE:` footer saying what the user must run, and an `./rolecrawl init` step that moves their settings and data ([settings checklist](checklists/settings.md#a-breaking-change)).

## Steps

1. **Find the tier** from the table above. If it's Ask, write the design note first and wait for the owner to accept it. Nothing else starts until then.
2. **Open an issue** with the "Planned change" form for Show and Ask: what changes for the user, and acceptance criteria someone else could check.
3. **Read the checklists** for each area the change touches (below), and the page AGENTS.md names for it.
4. **Make the change** on its own branch, with tests and docs in the same change.
5. **Check it:** `pre-commit run --all-files`, then `python3 scripts/check_change.py` as shown above.
6. **Review it** independently for Show and Ask (below), and fix what it finds.
7. **Open the pull request** from the template, and ask the owner before pushing or opening it, as AGENTS.md says.

## Checklists

| The change touches | Checklist |
|---|---|
| A prompt, a schema Claude answers in, `llm.py`, a model, the golden cases | [Prompts and golden cases](checklists/prompts.md) |
| A setting, `./rolecrawl init`, a saved file's layout, a breaking change | [Settings and migration](checklists/settings.md) |
| A job source, any outbound request | [Fetching and site terms](checklists/fetching.md) |
| Anything about the user, or people named in an advert | [Personal data](checklists/personal-data.md) |
| Any write, move or delete in the vault | [Vault writes and sync safety](checklists/vault-writes.md) |
| Drafting, `render.py`, the document checks | [CVs and cover letters](checklists/applications.md) |
| A dependency, `.github/`, the hooks, the container, a commit or a release | [Dependencies, workflows and releases](checklists/dependencies-and-releases.md) |
| A command, an option, what a command prints or asks | [Terminal output and commands](checklists/terminal-output.md) |
| Anything a user or contributor reads | [Documentation](checklists/documentation.md) |

In an agent that reads [Agent Skills](https://agentskills.io/specification.md), each checklist is also a skill in `.agents/skills/`, so the agent loads it when the change calls for it.

## Review

The author of a change can't be its reviewer. An agent's review of an agent's work is a second reading, not an independent one, so the owner still reads every Ask change.

- **The reviewer** (`.claude/agents/reviewer.md`) is a subagent with read-only tools and a context of its own. Give it the issue's acceptance criteria and the diff (`git diff origin/main...HEAD`). It reports gaps that affect correctness, and checks the docs in the diff against the [documentation checklist](checklists/documentation.md). It skips style. Claude Code's best practices recommend this shape: review "against SPEC.md, check every requirement is implemented and the listed edge cases have tests, report gaps that affect correctness and skip style" ([Claude Code](https://code.claude.com/docs/en/best-practices.md)).
- **The verifier** (`.claude/agents/verifier.md`) runs the changed command in a temporary home, with no network and no Claude, and reports what it printed and wrote.
- **In another agent,** give a fresh session the same instructions: the files are plain Markdown.

## Design notes

Ask changes start with a design note, in [Nygard's format](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions): title, status, context, decision, consequences. Copy [the template](decisions/template.md) to `docs/development/decisions/NNNN-short-title.md`, numbered in order and never reused. The owner accepts it by setting its status to Accepted. A later note that replaces it marks it Superseded and links the new one; it is never deleted.

## Keeping the standard

- **A rule that must never be broken is a check,** not only a line in AGENTS.md. Claude Code's guidance: "For a rule you don't want left to Claude's judgment, use a hook, a deny rule, or a managed setting" ([Claude Code](https://code.claude.com/docs/en/best-practices.md)). [Standards](standards.md) names the check behind each standard.
- **A check is turned on only once the project passes it,** so nothing merges with a check switched off or a list of ignored failures.
- **Every source is cited in the form an agent reads fastest,** listed in [Sources](sources.md) with the date it was read. When a source changes, the checklist items that cite it are read again.
- **Ruff's limits on complexity only go down,** like the coverage floor only goes up: lower one in `pyproject.toml` when a refactor brings the worst case under it.
