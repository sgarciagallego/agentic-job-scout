<!-- Diátaxis: how-to -->
# Workflow

Every change to rolecrawl follows this page, whoever or whatever makes it. How much a change owes depends on its risk, in three tiers. The tier comes from the paths a change touches and its commit type, not from anyone's judgement, and CI works it out and checks it.

The tiers are adapted from [Ship / Show / Ask](https://martinfowler.com/articles/ship-show-ask.html). There, Ship merges with no review, and Show opens a pull request for feedback but merges without waiting. Ask waits for feedback before merging. Here `main` only takes changes through a pull request with every required check passing, so every tier opens one. The tier decides what that pull request owes.

<a id="which-tier"></a>

## 🚦 Which tier

| Tier | A change is this tier when | Examples |
|---|---|---|
| Ship | Its type is `docs`, `chore` or `style`, it changes no Python in `src/rolecrawl/`, and nothing under Ask applies | A typo, a reworded page, a comment |
| Show | Nothing under Ask applies, and it is not Ship | A `fix`, a `refactor`, a small `feat` inside one module |
| Ask | Any of the rules below | A new command or setting, a prompt, a new job source, a dependency, a workflow, a breaking change, a convention |

A change is Ask tier when:

- its title has `!`, or its body a `BREAKING CHANGE:` footer
- it touches a path in `ASK_PATHS` in `scripts/check_change.py`:
  - The AIs and fetching: `src/rolecrawl/prompts/*`, `src/rolecrawl/llm.py`, `src/rolecrawl/ai*.py`, `src/rolecrawl/data/hosts.toml`
  - GitHub and the hooks: `.github/**`, `.pre-commit-config.yaml`
  - the agents' setup: `.claude/settings.json`, `.claude/hooks/*`, `.claude/agents/*`, `.claude/skills/*`, `.agents/skills/*/*`
  - releases and the image: `release-please-config.json`, `Dockerfile`, `requirements/*`
  - the rules: `AGENTS.md`, `CONTRIBUTING.md`, `docs/development/*.md`, `docs/development/checklists/*`, `scripts/*`
  - the tests that check the checks: `tests/__init__.py`, `tests/no_network.py`, `tests/test_check_change.py`, `tests/test_documentation.py`, `tests/test_agent_setup.py`, `tests/test_code_health.py`, `tests/test_audit.py`

  A `*` stands for one file or folder name, and `/**` for everything under a folder. A design note in `docs/development/decisions/` is not Ask tier on its own: it is how an Ask change starts
- it deletes a file in `tests/`
- it changes a schema the AI answers in: `SCHEMA` (`review.py`), `LIGHT_SCHEMA` (`research.py`), or `LETTER_SCHEMA`, `CV_SCHEMA` or `COVERAGE_SCHEMA` (`draft.py`)
- it adds, removes or changes an entry in `COMMANDS` (`cli.py`), `SETTINGS` (`settings.py`), `STATUSES` (`names.py`) or `PROPERTIES` (`index_note.py`); a reworded description does not count
- it changes anything in `pyproject.toml` but the version. That's the `[project]` table, which holds the dependencies, and `[build-system]`. It's also a `[tool.*]` table, which holds the checks' settings and the coverage floor
- it is a `feat` that touches more than one module in `src/rolecrawl/`, or `init.py`, which asks the user
- it is a `feat` that touches a module that fetches from the network: `common.py`, `collect.py`, `direct.py`, `discover.py` or `liveness.py`. `sites.py` counts too, as it says what may be fetched

Why those tests: `test_check_change.py`, `test_documentation.py`, `test_agent_setup.py` and `test_code_health.py` check the checks themselves. `test_audit.py` checks the scheduled audits' rules. `tests/__init__.py` keeps every test away from your own folders, the network and alerts, and `tests/no_network.py` is its guard for the network. So weakening one loosens a rule for every later change. Other tests change alongside the code they test in almost every fix. So changing one is not Ask tier, or every fix would be. Deleting one takes a check away, so that is.

To see the tier of your own branch before opening a pull request:

```sh
PR_TITLE="fix(gate): keep remote roles that a job board tags Hybrid" PR_BODY="Tier: Show" \
  python3 scripts/check_change.py --base origin/main --head HEAD
```

The tier the script works out is the least a change can be. You may treat a change as a higher tier. You cannot treat it as a lower one: CI fails a pull request whose body names a lower tier than the rules give. Some risks never show in the paths, such as handling personal data in a new way. The [checklists](#checklists) say when to raise a change to Ask yourself, by writing `Tier: Ask` in the body.

CI judges a pull request with the base branch's copy of `scripts/check_change.py`, not the pull request's own. So a change to the rules only applies to the pull requests after it. Each time the check runs, it checks the base branch out by name. So it judges against `main` as it is then, not as it was at the pull request's last push. It compares the paths and the code's tables with the commit the branch started from. It reads accepted design notes from the tip of the base branch. So once the maintainer accepts a note on `main`, run the check again or edit the body. That is enough: the branch needs no merge and no rebase. It counts a moved or deleted file under its old path too. It trusts release-please's and Dependabot's pull requests only when their branch is in this repository.

<a id="definitions-of-done"></a>

## ✅ Definitions of done

A definition of done is "a formal description of the state of the Increment when it meets the quality measures required for the product" ([the Scrum Guide](https://scrumguides.org/scrum-guide.html)). A change is done when every line for its tier is true.

### Ship

- [ ] `pre-commit run --all-files` passes, and so does every required check in CI. The tests on macOS are optional, and [a failure there is still looked at](releases-and-ci.md#when-the-tests-fail-on-macos).
- [ ] The pull request body says `Tier: Ship`.
- [ ] The checklist of each area the change touches is gone through, and [ticked or answered](#which-checklists-a-pull-request-owes) in the pull request. CI checks.

### Show

Everything in Ship, and:

- [ ] An issue with acceptance criteria exists, opened with the "Planned change" form, and the pull request closes it with `Closes #123`, `Fixes #123` or `Resolves #123`. CI checks for a closing keyword and the number of an issue in this repository, other than the pull request's own. It cannot check the issue's criteria.
- [ ] Tests cover the change, in `tests/test_<module>.py`, without the network, an AI or anyone's own folders. A `feat` or `fix` that changes code in `src/` changes `tests/` too; CI checks.
- [ ] Every new or changed command, option, setting, status, role property and file location a user can meet has its reference entry. Every error message says what to do. Every new task a user can do has a how-to. The README and Daily use are still true ([Documentation](documentation.md#what-every-change-owes)). A `feat` changes `docs/` or the README, besides its design note; CI checks.
- [ ] What is new is [part of the pages where a reader would look for it](documentation.md#where-a-change-goes). Each changed page has been read from top to bottom.
- [ ] An independent review has been done against the issue's acceptance criteria (see [Review](#review)), and what it found is fixed or answered in the pull request.
- [ ] The title is a Conventional Commit, with a `feat` or `fix` summary written for someone using the tool. It becomes the commit on `main`. So CI checks its type is one the commit-msg hook allows, in lowercase, and that it is at most 100 characters.

### Ask

Everything in Show, and:

- [ ] A design note in `docs/development/decisions/`, written from the [template](decisions/template.md), was accepted by the maintainer **before any code was written**. The pull request links it. CI checks it says Accepted. It also checks the note is either added in this pull request or already accepted on the base branch. So a pull request cannot accept an earlier note for itself. CI cannot tell whether an earlier pull request already used the note: one decision may take several pull requests.
- [ ] A change to the review prompt, `review.py`, `llm.py`, an `ai*.py` module, a `*_model` setting, `tests/evidence.md` or `tests/golden.json` has a golden run on its pushed branch. It's pasted in the body under `Golden run on <commit>:`. CI checks the commit is the pull request's last, or comes after its last change to those files ([prompts checklist](checklists/prompts.md#testing-it)).
- [ ] A new check is shown failing on a deliberately bad sample, then passing.
- [ ] A breaking change has `!` and a `BREAKING CHANGE:` footer saying what the user must run. It also has a step in `./rolecrawl init` that moves their settings and data ([settings checklist](checklists/settings.md#a-breaking-change)).

<a id="steps"></a>

## 👣 Steps

1. **Find the tier** under [Which tier](#which-tier). If it's Ask, write the design note first and wait for the maintainer to accept it. Nothing else starts until then.
2. **Open an issue** with the "Planned change" form for Show and Ask: what changes for the user, and acceptance criteria someone else could check.
3. **Read the [checklists](#checklists)** for each area the change touches, and the page AGENTS.md names for it. For something new to the project, [find its standard](#when-no-standard-fits) first.
4. **Make the change** on its own branch, with tests and docs in the same change.
5. **Check it:** `pre-commit run --all-files`, then `python3 scripts/check_change.py`, as [Which tier](#which-tier) shows.
6. **[Review](#review) it** independently for Show and Ask, and fix what it finds.
7. **Open the pull request** from the template, and [tick or answer each checklist](#which-checklists-a-pull-request-owes) it owes. An agent asks the person it works for before it commits, pushes or opens one. A contributor does not have to ask.

<a id="checklists"></a>

## 📋 Checklists

<!-- Written from scripts/areas.toml by scripts/build_reference.py: change it there, then run that. -->

Every file in the repository belongs to one area or more. Each area follows a recognised standard, and its checklist holds a change to it. [The map](../../scripts/areas.toml) lists the files of each.

| The change touches | Checklist | Standards |
|---|---|---|
| Any Python or shell code, and its tests | [Code and tests](checklists/code.md) | [PEP 8](https://peps.python.org/pep-0008/), [PEP 20](https://peps.python.org/pep-0020/), [PEP 257](https://peps.python.org/pep-0257/), Google's [Python](https://google.github.io/styleguide/pyguide.html) and [shell](https://google.github.io/styleguide/shellguide.html) guides |
| A prompt, a schema the AI answers in, `llm.py`, an `ai*.py` module, a model, the golden cases | [Prompts and golden cases](checklists/prompts.md) | [OWASP Top 10 for LLM applications](https://genai.owasp.org/llm-top-10/) |
| A setting, a shipped list, what `./rolecrawl init` asks, a saved file's layout, a breaking change | [Settings and migration](checklists/settings.md) | [TOML](https://toml.io/en/v1.0.0), [XDG folders](https://specifications.freedesktop.org/basedir/latest/), [Semantic Versioning](https://semver.org/), [Nielsen's heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/) for setup |
| A job source, any outbound request | [Fetching and site terms](checklists/fetching.md) | [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html) for robots.txt, [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html), OWASP on [server-side request forgery](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) |
| Anything about the user, or people named in an advert | [Personal data](checklists/personal-data.md) | [OpenSSF's guide for AI code assistants](https://best.openssf.org/Security-Focused-Guide-for-AI-Code-Assistant-Instructions) |
| Any write, move or delete in the vault | [Vault writes and sync safety](checklists/vault-writes.md) | [Decision 0002](decisions/0002-how-notes-in-the-vault-are-written.md), from how Obsidian and the sync tools behave |
| What the board, a note, an alert or the CSV file shows | [The board, notes and alerts](checklists/board.md) | [Nielsen's heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/), [WCAG 2.2](https://www.w3.org/TR/WCAG22/) as [WCAG2ICT](https://www.w3.org/TR/wcag2ict-22/) applies it |
| Drafting, `render.py`, the document checks | [CVs and cover letters](checklists/applications.md) | [The rules for CVs and cover letters](../application-rules.md), [WCAG 2.2](https://www.w3.org/TR/WCAG22/) for the PDF |
| A font that ships, how it was made, how a font file is read | [Fonts](checklists/fonts.md) | [WOFF 2.0](https://www.w3.org/TR/WOFF2/), [OpenType](https://learn.microsoft.com/en-us/typography/opentype/spec/), the [SIL Open Font License](https://openfontlicense.org/) |
| A dependency, a workflow, the hooks, the container, a service, a release | [Dependencies, workflows and releases](checklists/dependencies-and-releases.md) | GitHub's [secure use reference](https://docs.github.com/en/actions/reference/security/secure-use), Docker's [build best practices](https://docs.docker.com/build/building/best-practices/), [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) |
| A command, an option, what a command prints, logs or asks | [Terminal output and commands](checklists/terminal-output.md) | [clig.dev](https://clig.dev/), [NO_COLOR](https://no-color.org/), [WCAG2ICT](https://www.w3.org/TR/wcag2ict-22/) on text applications |
| Anything a user or contributor reads | [Documentation](checklists/documentation.md) | [Diátaxis](https://diataxis.fr/), the [GOV.UK style guide](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/), [WCAG 2.2](https://www.w3.org/TR/WCAG22/) |
| What a contributor or an agent follows: the rules, the checks, the forms, the editor's settings | [Contributing and checks](checklists/contributing.md) | Google's [engineering practices](https://google.github.io/eng-practices/), GitHub's [Open Source Guides](https://opensource.guide/best-practices/), the [Agent Skills specification](https://agentskills.io/specification) |

<a id="which-checklists-a-pull-request-owes"></a>

## 🧾 Which checklists a pull request owes

CI finds the areas of the changed files, and fails until the box of each one is ticked or answered. A box that does not apply stays empty and says why, after its name or on an indented line below:

```markdown
- [x] Code and tests
- [ ] Settings and migration: typo fix
```

A short reason is enough when it is true. "N/A" or "does not apply" alone gives none, so CI refuses it. A name may be in bold or code font, but one struck through does not count.

- **To see which you owe,** run `scripts/check_change.py` as [Which tier](#which-tier) shows. It names each area, what touched it and the line to tick.
- **A path does not show everything.** So a changed sentence in the code counts as terminal output too, since someone reads it. A call that fetches, writes to the vault or asks the AI counts in any module. So does a change to the code that defines what an area protects, such as `common.write_note`. Text that is only moved does not.
- **You answer for what a script cannot see.** Personal data handled in a new way is one example. A label of one word is another. Tick those boxes too.
- **Tick a box only after going through its list.** The [reviewer](#review) checks the change, not the box.
- **release-please's and Dependabot's pull requests are exempt.** Nobody writes their text.

In an agent that reads [Agent Skills](https://agentskills.io/specification.md), each checklist is also a skill in `.agents/skills/`. The agent loads it when the change calls for it. A skill only points at its checklist and never restates a rule, so the two cannot disagree.

<a id="when-no-standard-fits"></a>

## 🔭 When no standard fits

A test fails when a tracked file has no area. When the file is of a kind the project has already, add its path to that area in `scripts/areas.toml`. For a new kind of file, tool, technology or thing a user sees, do this before you write the code:

1. **Look in [Standards](standards.md) and [Sources](sources.md)** for one that covers it.
2. **Find the recognised one.** Look first to the body that keeps the standard, then to the technology's own documentation. After those, look at what established tools do.
3. **Read it at its source.** Never cite one from memory, and quote only words you have seen there.
4. **Add it:** the source to [Sources](sources.md) with the date, and the standard to [Standards](standards.md) with what enforces it.
5. **Add the area** to `scripts/areas.toml`, or the path to an area that fits. Give a new area a checklist, a skill, and a line in the pull request template and the Planned change form. Then run `python3 scripts/build_reference.py`.
6. **If there is none,** say so in the design note, with where you looked. The project then makes its own rule.

`scripts/areas.toml` is one of the checks, so a change to it is Ask. [Decision 0030](decisions/0030-a-standard-for-every-file.md) is the design note for a pull request whose only Ask change is a path added to an area that exists. A new area or standard needs its own note. In the same way, [decision 0070](decisions/0070-imports-point-one-way.md) covers a module given a layer in `scripts/layers.toml`, or an import taken off its list.

<a id="review"></a>

## 🔎 Review

The author of a change cannot be its reviewer. An agent's review of an agent's work is a second reading, not an independent one, so the maintainer still reads every Ask change.

- **The reviewer** (`.claude/agents/reviewer.md`) is a subagent with read-only tools and a context of its own. Give it the issue's acceptance criteria and the diff (`git diff origin/main...HEAD`). It reports gaps that affect correctness. It also opens the checklist of each area and confirms that the change keeps the standard, with the file and line that shows it. It reads each changed page whole. A ticked box is what the author says, never proof. It checks each reason given for an empty box, and looks for areas a script cannot see. It skips style. Claude Code's best practices recommend this shape: review "against SPEC.md, check every requirement is implemented and the listed edge cases have tests, report gaps that affect correctness and skip style" ([Claude Code](https://code.claude.com/docs/en/best-practices.md)).
- **The verifier** (`.claude/agents/verifier.md`) runs the changed command through `scripts/sandboxed.sh`, in a temporary home with no network and no AI. It reports what it printed and wrote, in that home and in the project folder. A hook in its front matter refuses any other shell command ([Claude Code](https://code.claude.com/docs/en/sub-agents.md)). Claude Code runs a project subagent's hooks only once you have accepted the workspace trust dialog.
- **In another agent,** give a fresh session the same instructions: the files are plain Markdown.

<a id="design-notes"></a>

## 🎯 Design notes

Ask changes start with a design note. It keeps the reason for a decision in the repository, beside the code it shaped. It is in [Nygard's format](https://www.cognitect.com/blog/2011/11/15/documenting-architecture-decisions): title, status, context, decision, consequences. Copy [the template](decisions/template.md) to `docs/development/decisions/NNNN-short-title.md`, numbered in order. A number is never reused, and one may be skipped. The maintainer accepts it by setting its status to Accepted.

- **A note is one or two pages.** It gives the problem, the decision, the reasons, what was rejected and the consequences.
- **A rule lives on a page, not in a note.** Put rules, limits and lasting facts on the page for their area, and link to it from the note.
- **An accepted note may be shortened, or corrected for clarity.** That changes none of its number, file name, status, date or decision. A second reader compares the new text with the original before it merges. `git log --follow` on the file finds the original.
- **A different decision needs a new note.** The old one is then marked Superseded, with a link to the new. When only part of it changes, it stays Accepted and its status names the new note. No note is ever deleted.

[Decision 0019](decisions/0019-documentation-that-stands-on-its-own.md) says why a note may be edited.

<a id="keeping-the-standard"></a>

## 📏 Keeping the standard

- **A rule that must never be broken is a check,** not only a line in AGENTS.md. An instruction is followed most of the time, not every time. Claude Code's guidance: "For a rule you don't want left to Claude's judgment, use a hook, a deny rule, or a managed setting" ([Claude Code](https://code.claude.com/docs/en/best-practices.md)). [Standards](standards.md) names the check behind each standard.
- **Each kind of drift is caught where it shows soonest, with the fewest false findings.** What a change causes is a test, a hook or a CI check. What moves with no commit is a scheduled audit. What needs judgement is the quarterly review.
- **A check that can run on every change never waits for a timer.**
- **A check gives no false findings.** Word its rule so that everything it reports needs a fix. One that cannot meet that is a report for a reader, not a check.
- **A new rule applies to the whole project,** not only to new work, or the old gaps stay. So the project is brought up to it first.
- **A check is turned on only once the project passes it,** so nothing merges with a check switched off or a list of ignored failures. A check that fails then points at the change in front of it, not at an old gap. The one exception is the list of imports in `scripts/layers.toml`, which only gets shorter ([decision 0070](decisions/0070-imports-point-one-way.md)). The check fails on an import that is not in the list, but cannot tell that one was added. So the review holds that, and an added import needs a design note of its own.
- **Checks only get stricter.** To loosen one is an Ask change that says why.
- **Every source is cited in the form an agent reads fastest,** listed in [Sources](sources.md) with the date it was read. When a source changes, the checklist items that cite it are read again. The monthly links audit reports a link that broke or moved, and a quotation no longer in its source's words. Fix the quotation to the source's words, or the rule when the source no longer supports it.
- **Ruff's limits on complexity only go down,** as the coverage floor only goes up. Lower one in `pyproject.toml` when a refactor brings the worst case under it, and name the new worst functions in the comment there. The numbers are in that file alone, so no page repeats them. A function over a limit is split before it merges; the limit never goes up for it. The monthly ratchets audit reports a limit above the worst function, and a floor 2 points or more under the total.
- **What needs a reader is a quarterly review.** On the 3rd of January, April, July and October, an issue opens with a checklist for the maintainer. It covers the golden cases, the admin settings, the tool versions and a newcomer's reading. The review also covers the threat model, the checklists, AGENTS.md, the design notes and old audit issues. The maintainer may hand the reading items to a fresh agent session, and read what it reports. The golden cases, the admin settings and the newcomer's reading stay with the maintainer.
- **Drift with no commit is reported by an audit.** A scheduled audit opens an issue labelled `audit` and assigned to the maintainer ([Scheduled audits](releases-and-ci.md#scheduled-audits)). There is no ignore list: a finding is fixed, or its rule is changed in an Ask change that says why.

### From a finding to a change

A fix finds its tier as any change does. An Ask change needs a design note, and one for each small fix would say the same thing each time. So [decision 0015](decisions/0015-scheduled-audits.md) is the note for a pull request that only does one of these:

- fixes what an audit or a quarterly review found, so the project meets a rule it already has
- lowers a Ruff limit or raises the coverage floor, as the ratchets audit says
- updates `REVIEWED_MODELS` in `scripts/audit.py` after a golden run on the new model that passed, pasted in its body
- moves a Scorecard floor or an expected setting in `scripts/audit.py` to match a decision the maintainer records in the pull request

A fix that makes a design choice needs its own note. The audit issue's checkboxes serve as acceptance criteria:

| The pull request fixes | Its body says |
|---|---|
| Every finding in the audit issue | `Closes #<n>`, with the audit issue's number |
| Some of them | `Part of #<n>`. A Show or Ask one also closes a Planned change issue whose criteria name the finding keys it clears |

If an audit issue is closed while a finding remains, the next run opens a new issue that links it. To confirm a fix without waiting, run the audit by hand from the Actions tab.
