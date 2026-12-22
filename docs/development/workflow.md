<!-- Diátaxis: how-to -->
# Workflow

Every change to rolecrawl follows this page, whoever or whatever makes it. How much a change owes depends on its risk, in three tiers. The tier comes from the paths a change touches and its commit type, not from anyone's judgement, and CI works it out and checks it.

The tiers are adapted from [Ship / Show / Ask](https://martinfowler.com/articles/ship-show-ask.html). There, Ship merges with no review, and Show opens a pull request for feedback but merges without waiting. Ask waits for feedback before merging. Here `main` only takes changes through a pull request with CI passing, so every tier opens one; the tier decides what that pull request owes.

## Which tier

| Tier | A change is this tier when | Examples |
|---|---|---|
| Ship | Its type is `docs`, `chore` or `style`, it changes no Python in `src/rolecrawl/`, and nothing under Ask applies | A typo, a reworded page, a comment |
| Show | Nothing under Ask applies, and it is not Ship | A `fix`, a `refactor`, a small `feat` inside one module |
| Ask | Any of the rules below | A new command or setting, a prompt, a new job source, a dependency, a workflow, a breaking change, a convention |

A change is Ask tier when:

- its title has `!`, or its body a `BREAKING CHANGE:` footer
- it touches a path in `ASK_PATHS` in `scripts/check_change.py`:
  - Claude and fetching: `src/rolecrawl/prompts/*`, `src/rolecrawl/llm.py`, `src/rolecrawl/data/hosts.toml`
  - GitHub and the hooks: `.github/**`, `.pre-commit-config.yaml`
  - the agents' setup: `.claude/settings.json`, `.claude/hooks/*`, `.claude/agents/*`, `.claude/skills/*`, `.agents/skills/*/*`
  - releases and the image: `release-please-config.json`, `Dockerfile`, `requirements/*`
  - the rules: `AGENTS.md`, `CONTRIBUTING.md`, `docs/development/*.md`, `docs/development/checklists/*`, `scripts/*`
  - the tests that check the checks: `tests/__init__.py`, `tests/test_check_change.py`, `tests/test_documentation.py`, `tests/test_agent_setup.py`, `tests/test_code_health.py`, `tests/test_audit.py`

  A `*` stands for one file or folder name, and `/**` for everything under a folder. A design note in `docs/development/decisions/` is not Ask tier on its own: it is how an Ask change starts
- it deletes a file in `tests/`
- it changes a schema Claude answers in: `SCHEMA` (`review.py`), `LIGHT_SCHEMA` (`research.py`), or `LETTER_SCHEMA`, `CV_SCHEMA` or `COVERAGE_SCHEMA` (`draft.py`)
- it adds, removes or changes an entry in `COMMANDS` (`cli.py`), `SETTINGS` (`settings.py`), `STATUSES` (`names.py`) or `PROPERTIES` (`publish.py`); a reworded description does not count
- it changes anything in `pyproject.toml` but the version. That's the `[project]` table, which holds the dependencies, and `[build-system]`. It's also a `[tool.*]` table, which holds the checks' settings and the coverage floor
- it is a `feat` that touches more than one module in `src/rolecrawl/`, or `init.py`, which asks the user
- it is a `feat` that touches a module that fetches from the network: `common.py`, `collect.py`, `direct.py`, `discover.py` or `liveness.py`

Why those tests: `test_check_change.py`, `test_documentation.py`, `test_agent_setup.py` and `test_code_health.py` check the checks themselves. `test_audit.py` checks the scheduled audits' rules. `tests/__init__.py` keeps every test away from your own folders, the network and alerts. So weakening one loosens a rule for every later change. Other tests change alongside the code they test in almost every fix. So changing one is not Ask tier, or every fix would be. Deleting one takes a check away, so that is.

To see the tier of your own branch before opening a pull request:

```sh
PR_TITLE="fix(gate): keep remote roles that a board tags Hybrid" PR_BODY="Tier: Show" \
  python3 scripts/check_change.py --base origin/main --head HEAD
```

The tier the script works out is the least a change can be. You may treat a change as a higher tier. You cannot treat it as a lower one: CI fails a pull request whose body names a lower tier than the rules give. Some risks never show in the paths, such as handling personal data in a new way. The [checklists](#checklists) say when to raise a change to Ask yourself, by writing `Tier: Ask` in the body.

CI judges a pull request with the base branch's copy of `scripts/check_change.py`, not the pull request's own. So a change to the rules only applies to the pull requests after it. Each time the check runs, it checks the base branch out by name. So it judges against `main` as it is then, not as it was at the pull request's last push. It compares the paths and the code's tables with the commit the branch started from. It reads accepted design notes from the tip of the base branch. So once the owner accepts a note on `main`, run the check again or edit the body; the branch needs no update. It counts a moved or deleted file under its old path too. It trusts release-please's and Dependabot's pull requests only when their branch is in this repository.

## Definitions of done

A definition of done is "a formal description of the state of the Increment when it meets the quality measures required for the product" ([the Scrum Guide](https://scrumguides.org/scrum-guide.html)). A change is done when every line for its tier is true.

### Ship

- [ ] `pre-commit run --all-files` passes, and CI is green.
- [ ] The pull request body says `Tier: Ship`.
- [ ] Docs changes follow the [documentation checklist](checklists/documentation.md).

### Show

Everything in Ship, and:

- [ ] An issue with acceptance criteria exists, opened with the "Planned change" form, and the pull request closes it with `Closes #123`, `Fixes #123` or `Resolves #123`. CI checks for a closing keyword and the number of an issue in this repository, other than the pull request's own. It cannot check the issue's criteria.
- [ ] Tests cover the change, in `tests/test_<module>.py`, without the network, Claude or anyone's own folders. A `feat` or `fix` that changes code in `src/` changes `tests/` too; CI checks.
- [ ] Every new or changed command, option, setting, status, role property, file location and error message a user can meet has its reference entry. Every new task a user can do has a how-to. The README's overview and daily use are still true ([Documentation](documentation.md#what-every-change-owes)). A `feat` changes `docs/` or the README; CI checks.
- [ ] The checklist for each area the change touches is gone through, and the pull request template's boxes are ticked.
- [ ] An independent review has been done against the issue's acceptance criteria (see [Review](#review)), and what it found is fixed or answered in the pull request.
- [ ] The title is a Conventional Commit, with a `feat` or `fix` summary written for someone using the tool. It becomes the commit on `main`. So CI checks its type is one the commit-msg hook allows, in lowercase, and that it is at most 100 characters.

### Ask

Everything in Show, and:

- [ ] A design note in `docs/development/decisions/`, written from the [template](decisions/template.md), was accepted by the owner **before any code was written**. The pull request links it. CI checks it says Accepted. It also checks the note is either added in this pull request or already accepted on the base branch. So a pull request cannot accept an earlier note for itself. CI cannot tell whether an earlier pull request already used the note: one decision may take several pull requests.
- [ ] A change to the review prompt, `review.py`, `llm.py`, a `*_model` setting, `tests/evidence.md` or `tests/golden.json` has a golden run on its pushed branch. It's pasted in the body under `Golden run on <commit>:`. CI checks the commit is the pull request's last, or comes after its last change to those files ([prompts checklist](checklists/prompts.md#testing-it)).
- [ ] A new check is shown failing on a deliberately bad sample, then passing.
- [ ] A breaking change has `!` and a `BREAKING CHANGE:` footer saying what the user must run. It also has an `./rolecrawl init` step that moves their settings and data ([settings checklist](checklists/settings.md#a-breaking-change)).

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

In an agent that reads [Agent Skills](https://agentskills.io/specification.md), each checklist is also a skill in `.agents/skills/`. The agent loads it when the change calls for it.

## Review

The author of a change cannot be its reviewer. An agent's review of an agent's work is a second reading, not an independent one, so the owner still reads every Ask change.

- **The reviewer** (`.claude/agents/reviewer.md`) is a subagent with read-only tools and a context of its own. Give it the issue's acceptance criteria and the diff (`git diff origin/main...HEAD`). It reports gaps that affect correctness, and checks the docs in the diff against the [documentation checklist](checklists/documentation.md). It skips style. Claude Code's best practices recommend this shape: review "against SPEC.md, check every requirement is implemented and the listed edge cases have tests, report gaps that affect correctness and skip style" ([Claude Code](https://code.claude.com/docs/en/best-practices.md)).
- **The verifier** (`.claude/agents/verifier.md`) runs the changed command through `scripts/sandboxed.sh`, in a temporary home with no network and no Claude. It reports what it printed and wrote, in that home and in the project folder. A hook in its front matter refuses any other shell command ([Claude Code](https://code.claude.com/docs/en/sub-agents.md)). Claude Code runs a project subagent's hooks only once you have accepted the workspace trust dialog.
- **In another agent,** give a fresh session the same instructions: the files are plain Markdown.

## Design notes

Ask changes start with a design note, in [Nygard's format](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions): title, status, context, decision, consequences. Copy [the template](decisions/template.md) to `docs/development/decisions/NNNN-short-title.md`, numbered in order and never reused. The owner accepts it by setting its status to Accepted. A later note that replaces it marks it Superseded and links the new one; it is never deleted.

## Keeping the standard

- **A rule that must never be broken is a check,** not only a line in AGENTS.md. Claude Code's guidance: "For a rule you don't want left to Claude's judgment, use a hook, a deny rule, or a managed setting" ([Claude Code](https://code.claude.com/docs/en/best-practices.md)). [Standards](standards.md) names the check behind each standard.
- **A check is turned on only once the project passes it,** so nothing merges with a check switched off or a list of ignored failures.
- **Every source is cited in the form an agent reads fastest,** listed in [Sources](sources.md) with the date it was read. When a source changes, the checklist items that cite it are read again. The monthly links audit reports a link that broke or moved, and a quotation no longer in its source's words. Fix the quotation to the source's words, or the rule when the source no longer supports it.
- **Ruff's limits on complexity only go down,** as the coverage floor only goes up. Lower one in `pyproject.toml` when a refactor brings the worst case under it. The monthly ratchets audit reports a limit above the worst function, and a floor 2 points or more under the total.
- **What needs a reader is a quarterly review.** On the 3rd of January, April, July and October, an issue opens with a checklist for the owner. It covers the golden cases, the admin settings, Fedora's tool versions and a newcomer's reading. It also covers the threat model, the checklists, AGENTS.md, the design notes and old audit issues. The owner may hand the reading items to a fresh agent session, and read what it reports. The golden cases, the admin settings and the newcomer's reading stay with the owner.
- **Drift with no commit is reported by an audit.** A scheduled audit opens an issue labelled `audit` and assigned to the owner ([Scheduled audits](releases-and-ci.md#scheduled-audits)). There is no ignore list: a finding is fixed, or its rule is changed in an Ask change that says why.

### From a finding to a change

A fix finds its tier as any change does. [Decision 0015](decisions/0015-scheduled-audits.md) is the design note for a pull request that only does one of these:

- fixes what an audit or a quarterly review found, so the project meets a rule it already has
- moves a Scorecard floor or an expected setting in `scripts/audit.py` to match a decision the owner records in the pull request

A fix that makes a design choice needs its own note. The audit issue's checkboxes serve as acceptance criteria:

| The pull request fixes | Its body says |
|---|---|
| Every finding in the audit issue | `Closes #<n>`, with the audit issue's number |
| Some of them | `Part of #<n>`. A Show or Ask one also closes a Planned change issue whose criteria name the finding keys it clears |

If an audit issue is closed while a finding remains, the next run opens a new issue that links it. To confirm a fix without waiting, run the audit by hand from the Actions tab.
