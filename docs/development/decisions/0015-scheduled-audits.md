<!-- Diátaxis: explanation -->
# 0015. Scheduled audits

## Status

Accepted, 2026-12-22

It was accepted under the owner's delegation of 2026-12-22 to build to the recommendation wherever the recommendation is backed by evidence.

## Context

### The request

Workstream 5 of the quality plan. The owner's aim is that "the long-term quality holds up and the project doesn't drift" from its standards, given that agents write almost all of the code. Workstream 1 put per-change controls in place, and they are on `main`: the tiers worked out by `scripts/check_change.py` and enforced by the "What the change owes" check, the checklists, the reviewer and verifier subagents, the tests that compare the docs with the code, Ruff limits that only go down, hashed requirements, Dependabot and release-please. A baseline audit on 2026-12-21 read the whole project against its standards and found 49 deviations, which were fixed ([decision 0005](0005-bring-the-project-up-to-its-standards.md)). This note decides how drift is kept from building up again, where per-change checks cannot see it.

The owner delegated the choices, so this note makes each one, gives its evidence, and leaves nothing for the builder to decide. The planned change is the issue that this note's pull request closes. The sources are listed in [Sources](../sources.md), under Scheduled audits, all read on 2026-12-22.

### Drift found while writing this note

Each of these is on `main` today, and no check failed on any of them:

| What | Where |
|---|---|
| The threat model names two functions that no longer exist: `run.network_up` (the probe is `run.reachable`) and `roles.UNSAFE` (moved to `files.UNSAFE` by #118 the day before) | `docs/development/threat-model.md` |
| The settings table says "What the change owes" is still to be made a required check. The ruleset has required it since 2026-12-21 | `docs/development/releases-and-ci.md`, The repository's settings |
| Three complexity limits sit above the worst function, so they could come down: branches 15 (worst 13, `publish.write_run_note`), returns 10 (worst 9, `watch.add_card`), statements 54 (worst 50, `draft.draft`). The comment naming the worst functions is out of date | `pyproject.toml` |
| The coverage floor is 65%. CI measured 87% on every Python on 2026-12-22, so the floor has not followed the figure up | `pyproject.toml`, CI's Tests job |
| `common.job_id` is defined and used nowhere | `src/rolecrawl/common.py` |
| Two pages described checks that do not exist: "the scheduled link check and the quarterly audit" in Sources, and "the owner, in the quarterly audit" in Documentation. This branch corrects Sources to say decision 0015 plans them | `docs/development/sources.md`, `docs/development/documentation.md` |
| Eight Scorecard findings have been open under code scanning since 2026-12-21, and nothing reports them to anyone. Each is a low score the project has accepted, but a fall would go unseen too | The repository's Security tab |
| Of 58 quotations in the development pages that cite one source, 11 did not match that source in a plain text comparison. Some differ only in markup; some are not word for word, such as a bracket dropped from OpenSSF's guide | The checklists and development pages |

The last item was measured with a throwaway script, not a finished check. It shows the scale; PR D below settles each case.

### What enforces each standard today

Every standard in [Standards](../standards.md) and [Documentation](../documentation.md), and every row of the [threat model](../threat-model.md), was checked for what keeps it true. A row whose standard is fully held by a check on every change is left out. The rest are the audit's scope.

| Standard or claim | Held today by | What slips past | Where this note puts it |
|---|---|---|---|
| Packaging: the Pythons in the classifiers | A test that they match CI's matrix | A new Python is released, or one in the matrix reaches end of life, with no commit | Dependencies audit, weekly |
| Tests: one behaviour per test | `TestNames` | A test method that asserts nothing passes | A test on every change |
| Tests: coverage only goes up | `fail_under` in CI | The floor is never raised (65% against 87%) | Ratchets audit, monthly |
| Complexity limits only go down | Ruff holds the ceiling | The limit is never lowered | Ratchets audit, monthly |
| Dead code | Ruff's unused imports and variables | A function nothing calls (`common.job_id`) | A test on every change |
| Settings | A test compares `SETTINGS` with the docs | A setting nothing reads | A test on every change (none today) |
| Style and types at Fedora's tool versions | Ruff and mypy in the hooks and CI | Fedora ships a newer Ruff or mypy and the `fedora-tools` pull request waits | Quarterly review |
| Workflows pinned, least privilege | CodeQL, Scorecard, `PinnedEverywhere` | An action is archived upstream; CodeQL alerts go unread; a Scorecard score falls unseen | Dependencies and repository audits, weekly; Scorecard's alerts read in the quarterly review |
| Action, package and image updates | Dependabot | Its pull requests are left unmerged | Repository audit, weekly |
| The pinned Claude Code CLI | Its version and SHA-512 in the `Dockerfile` | Dependabot cannot see an `ARG`, so it falls behind | Dependencies audit, weekly |
| The published image | Trivy at release only | Vulnerabilities fixed upstream after a release. A base image digest bump is a `build(deps)` commit, which makes no release | Dependencies audit, weekly |
| Image provenance | Signed at release | Nothing checks it still verifies | Dependencies audit, weekly |
| Repository settings in releases-and-ci.md | Nothing | The ruleset or the settings drift from the page, or the page from them | Repository audit, weekly; admin-only settings quarterly |
| Private vulnerability reporting | `SECURITY.md` | The setting is turned off | Repository audit, weekly |
| Community files | GitHub's community profile page | Nobody looks at it | Quarterly review |
| Threat model: each mitigation names its function | The reviewer and the owner | Names go stale (two today) | A test on every change |
| Threat model: every input and outbound request has a row | The fetching and prompts checklists, per change | New inputs added over many changes, none of them alone a new threat | Quarterly review |
| Reference matches the code | `CommandsInReference` and the rest | An example command in a code block names an option that no longer exists | A test on every change (passes today) |
| Links | `Links`, inside the repository only | 441 external links on 140 hosts rot or move | Links audit, monthly |
| Sources and the rules quoted from them | Read once, on the date in Sources | A source changes, or a quotation was never word for word | Links audit, monthly; quarterly review |
| Agent instructions | `AgentInstructions`: under 200 lines | Codex's 32 KiB limit is not tested (13,391 bytes today) | A test on every change |
| Checklists and Standards' "Enforced by" column | Names in AGENTS.md only are checked | A checklist or Standards names a function or test that has gone | A test on every change (passes today); quarterly reading |
| Clarity, and whether a newcomer can follow the tutorial | "The owner, in the quarterly audit", which does not exist | Everything | Quarterly review |
| Design notes | `scripts/check_change.py`, per change | A note left Proposed, or accepted and only half built | Quarterly review |
| The golden cases | A golden run when the review or its inputs change | `review_model` defaults to the alias `sonnet`, which moves to a new model with no commit here | Dependencies audit, weekly, and the quarterly review |
| `main` itself | CI on each push and pull request | `main` breaks with no commit, from a new runner image or a Python point release | CI on a weekly schedule |
| Scheduled workflows | Nothing | GitHub disables them after 60 days without activity, or drops a queued run | Repository audit, weekly |

The threat model's other rows hold. Its trust and asset tables change only when a change adds an input, which the fetching and personal data checklists ask about per change.

### Practice elsewhere

**GitHub's limits on schedules.** A `schedule` event "can be delayed during periods of high loads", high load times "include the start of every hour", and "some queued jobs may be dropped". Scheduled workflows run only on the default branch. "In a public repository, scheduled workflows are automatically disabled when no repository activity has occurred in 60 days", and "When a public repository is forked, scheduled workflows are disabled by default". GitHub does not say what counts as activity, so whether Dependabot's pull requests or an audit's own issues keep a workflow alive is unconfirmed. Notifications for a scheduled workflow go "to the user who initially created the workflow", or to whoever last changed its `cron` lines or re-enabled it. Workflows on standard runners are free in public repositories.

**Who sees an issue.** GitHub notifies a person who is watching a repository, has been assigned an issue, opened it or commented on it. "By default, you also automatically watch all repositories that you create". A red scheduled run reaches one person by email; an issue assigned to the owner reaches them and stays as a record.

**Google.** Software Engineering at Google attaches "freshness dates" to documents, with "email reminders when the document hasn't been touched in, for example, three months", which it calls "a low-cost means to ensure that a document is looked over from time to time" (chapter 10). Its static analysis platform aims to "produce less than 10% effective false positives", where an issue is an effective false positive "if developers did not take some positive action after seeing the issue" (chapter 20). Its chapter on deprecation warns of "alert fatigue", and asks that every warning be "actionable" and "relevant". It adds that "without explicit owners, a deprecation process is unlikely to make meaningful progress, no matter how many warnings and alerts a system might generate" (chapter 15). Its chapter on large-scale changes splits a change too big to land at once "into smaller, independent chunks" (chapter 22).

**GOV.UK and Diátaxis.** GOV.UK asks publishers to "monitor your content regularly", and to fix "issues, like broken links, typos or factual errors". Diátaxis prefers "small, responsive iterations from which overall patterns emerge" to top-down plans.

**OpenSSF.** The Best Practices criteria ask that "static source code analysis occur on every commit or at least daily" (`static_analysis_often`). Silver adds `dependency_monitoring`: projects "MUST monitor or periodically check their external dependencies". It also adds `documentation_current`, "an effort to keep the documentation consistent with the current version". Gold adds `security_review`, "within the last 5 years". Scorecard's Maintained check looks for "at least one commit per week during the previous 90 days". Scorecard serves a project's published scores through a REST API, which answered this repository's without a token.

**Small Python projects.** pip runs its whole CI every Monday as well as on each change. pytest checks its documentation's links every Sunday. urllib3 and pipx run Scorecard weekly. pipx runs its tests daily, and pytest's link check runs only in its own repository (`if: github.repository_owner == 'pytest-dev'`). None of the workflows read opens an issue. Renovate's Dependency Dashboard is the established pattern for one issue per subject that a bot keeps up to date, with "dynamic Markdown checkboxes".

**AI-written code.** DORA's 2024 report found that "AI adoption ... negatively impacts software delivery stability and throughput", and that "fundamentals like small batch sizes and robust testing remain crucial". Claude Code's best practices warn that "a reviewer that's asked to find problems will always find *something*". No study was found of periodic audits of AI-written code at this scale. The case for a quarterly reading rests on the general practice above, not on evidence specific to agents.

**Where the evidence is thin.** Nothing found says how often a one-maintainer project should review its own rules. Three months is Google's example, and the OpenSSF asks for a security review within five years. Quarterly is a judgement between them. Fedora's package API was tried for Ruff's version, and returned a build still in testing, so it is not a reliable signal.

## Decision

### 1. Two kinds of drift, two homes

We will put each kind of drift where it is caught soonest and with the fewest false findings:

| Kind | Example | Home |
|---|---|---|
| Inside the repository, checkable by code | A stale name in the threat model, a function nothing calls | A test, run on every change. A test already reads the whole repository, so whole-repository drift needs no timer |
| Outside the repository, or changing with no commit | A link, an upstream release, a setting changed in GitHub's interface, the model behind an alias | A scheduled audit, run by GitHub Actions, reporting to an issue |
| Needing a reader's judgement | Clarity, completeness of the threat model, whether a rule is still needed | A quarterly review, opened as an issue for the owner |

A check that can run on every change never waits for a timer. Per Google's chapter 20, each check states its rule in a way that leaves no effective false positives today. A check that cannot meet that bar is a report a reader goes through, not a check.

### 2. New tests on every change

We will add these tests (pull request A):

| Test | Rule | In |
|---|---|---|
| `NamesInTheRules` | Every span in code font in `threat-model.md`, `standards.md`, `SECURITY.md` and the checklists of the form `module.name` or `module.Class.name`, optionally followed by brackets, where `module` is a file in `src/rolecrawl/` and `name` is no file extension. Any other span is skipped, so `packages.find`, `urllib.request.urlopen` and `gate.py` are left alone. `name` must be defined at the module's top level by a `def`, a `class` or an assignment, read from its syntax tree, so a name only imported there does not count. A class's member may be a method, a class attribute, or an attribute its methods assign to `self`: `watch.Watcher.add_pool` is one. This is its own rule; `AgentInstructions` is left as it is | `tests/test_documentation.py` |
| `ExampleCommands` | In every fenced code block marked `sh`, in the README and `docs/` outside `decisions/`, each line is read after its leading whitespace and any `$ ` prompt are removed. A line that starts with `./rolecrawl ` or `rolecrawl ` must go on with a command in `COMMANDS`. The text up to the first `#`, `\|`, `&&` or `;` may hold only options that command has, from `command_options()`. A line of only the launcher, or the launcher with `--help` or `--version`, is skipped. Blocks with no language or another one, such as the folder tree in Reference, are not read. Docs put commands in `sh` blocks, as nine do today | `tests/test_documentation.py` |
| `AgentInstructions.test_it_is_under_32_kib` | AGENTS.md is under 32,768 bytes | `tests/test_documentation.py` |
| `DeadCode` | Every module-level function and class in `src/rolecrawl/` is used somewhere other than its own definition. Used means a name, an attribute, an imported name or a string constant equal to it, in the syntax tree of a `.py` file in `src/`, `scripts/` or `tests/`, or of the `rolecrawl` launcher. Comments and words inside longer strings do not count; methods are left out | `tests/test_code_health.py` |
| `UnreadSettings` | Every key of `SETTINGS` appears as a quoted string in a module other than `settings.py` | `tests/test_code_health.py` |
| `AssertingTests` | Every `test_` method calls `self.assert…`, `self.fail`, or a method of its own class or a base class that does | `tests/test_code_health.py` |

Each comes with a test of the check itself on a deliberately bad sample, as the existing `test_the_…_check_catches_…` tests do. `tests/test_code_health.py` checks the tests, so it joins `ASK_PATHS` with the other tests that check the checks.

These rules were tried against `main` on 2026-12-22 with throwaway scripts. `ExampleCommands`, `UnreadSettings`, `AssertingTests` and the 32 KiB test pass. `NamesInTheRules` fails on the two stale names only, and `DeadCode` on `common.job_id` only. Pull request A fixes all three so that every check starts green.

### 3. The scheduled audits

We will add one script, `scripts/audit.py`, standard library only, with one subcommand per audit. We will add one workflow, `.github/workflows/audit.yml`, that runs them.

| Audit | When (UTC) | What it checks | Tool | Main source |
|---|---|---|---|---|
| `repository` | Mondays 07:23 | The ruleset, private reporting, workflows' states and scheduled runs, CodeQL alerts, Scorecard scores, Dependabot's waiting pull requests | `scripts/audit.py` and GitHub's REST API with the job's own token; Scorecard's public API | GitHub's schedule and REST docs; Scorecard |
| `dependencies` | Mondays 07:37 | Archived actions, the Claude Code pin, Python versions, the model behind the review's alias, the published images' vulnerabilities and provenance | `scripts/audit.py`; Trivy's action, already pinned in `publish-image.yml`; `gh attestation verify`, on the runner | OpenSSF `dependency_monitoring`; Python's release cycle; Claude Code's model configuration |
| `links` | The 2nd of each month, 07:41 | Every external link, and every quotation against its source | `scripts/audit.py`, `urllib` and `urllib.robotparser` | GOV.UK, managing content; Google, chapter 10 |
| `ratchets` | The 2nd of each month, 07:47 | Complexity limits that can come down, a coverage floor that can go up | Ruff and coverage, from `requirements/` | Workflow, Keeping the standard |
| `quarterly` | The 3rd of January, April, July and October, 07:53 | Opens the review issue (section 7) | `scripts/audit.py` | Google, chapter 10; OpenSSF `documentation_current` |

Each time is off the hour, as GitHub advises. CI also gains a weekly run, on Wednesdays at 06:11, as pip does, so `main` is tested when nothing has changed.

#### The repository audit

| Finding | Rule |
|---|---|
| The ruleset differs | "Protect main" is active, targets the default branch, and has the rules for deletion and non-fast-forward. It allows squash merges only, needs 0 approvals, and requires branches to be up to date. Its required checks are exactly the `name:` of every job in `ci.yml` and `change-rules.yml`, with the test matrix expanded: nine today, which match the ruleset. "Protect release tags" is active on `refs/tags/v*` with deletion, non-fast-forward and update. Both are read from `GET /repos/{owner}/{repo}/rulesets/{id}`, which answered without a token on 2026-12-22 |
| Private reporting is off | `GET /repos/{owner}/{repo}/private-vulnerability-reporting` says `enabled: false`. It answered without a token too |
| A workflow is not active | Any workflow whose `state` is not `active`, such as `disabled_inactivity` |
| A scheduled run failed or never came | The latest completed `schedule` run on `main` of `ci.yml`, `codeql.yml` or `scorecard.yml` failed, or none completed in the last 15 days. A cancelled run counts as neither: a push to `main` cancels CI's scheduled run through its concurrency group, and that push's own run tests the same code. For `audit.yml`, the latest completed run of any one of its jobs, among the workflow's last 20 runs, failed |
| A CodeQL alert is open | One finding per open alert from the tool CodeQL, with its rule and file |
| A Scorecard score fell | A check's score is under its floor in `SCORECARD_FLOORS`, set to the scores of 2026-12-22. The floors are 0 for Code-Review, Maintained, CII-Best-Practices, Fuzzing, Signed-Releases and Contributors, 4 for Security-Policy and Branch-Protection, and 9 for Pinned-Dependencies. The rest are 10. A score of -1, which Scorecard gives when a check is inconclusive, is skipped. A check missing from `SCORECARD_FLOORS` is a finding, to give it a floor. Scorecard's own code scanning alerts are not read here: the floors stand for them |
| Dependabot is waiting | An open pull request by `dependabot[bot]` older than 14 days, except the `fedora-tools` group, which waits for Fedora by design |

The settings only an admin can read are left to the quarterly review. These are secret scanning, push protection, Dependabot alerts and security updates, and the merge settings. `security_and_analysis` is returned only "with admin permissions", the merge settings were not returned without a token, and the job's token is not an admin. Run locally as `GITHUB_TOKEN=$(gh auth token) python3 scripts/audit.py repository --admin`, the script reads them with the owner's login. The values it expects, admin-only or not, are constants in `scripts/audit.py`. A test checks that each one's name appears in releases-and-ci.md's settings table, so the page and the script cannot list different settings.

#### The dependencies audit

| Finding | Rule |
|---|---|
| An action is archived | Any `owner/repo` in a `uses:` line of `.github/workflows/` whose repository says `archived: true` |
| The Claude Code pin is behind | `CLAUDE_CODE_VERSION` in the `Dockerfile` was published more than 30 days before the newest version that is at least 7 days old. Dates come from the `time` field of `@anthropic-ai/claude-code-linux-x64` in the npm registry, the package the `Dockerfile` pins for amd64. The newest version must exist for `-arm64` too, or it is not counted. The 7 days match Dependabot's cooldown |
| A Python is missing or past its end | Python's release-cycle JSON lists a version as `bugfix` or `security`, it meets `requires-python`, and CI's matrix lacks it. Or a version in the matrix, or the lower bound of `requires-python`, is `end-of-life` |
| The review's model moved | The `Anthropic API` row of the alias table in Claude Code's model configuration page gives a model for an alias a `*_model` default uses (`sonnet` today) other than the one in `REVIEWED_MODELS` in `scripts/audit.py`. That holds the model each alias gave when the golden cases last passed: `{"sonnet": "Sonnet 5.6"}` on 2026-12-22. The finding asks for a golden run, then a pull request that updates `REVIEWED_MODELS` with the run in its body. A table the script cannot read is a finding too |
| The published image has fixed vulnerabilities | The script reads the image index of `ghcr.io/<repository>:latest` and `:latest-claude-code` from the registry, with its anonymous pull token, and finds the digest for `linux/amd64` and `linux/arm64`. Trivy's action scans each of the four by digest, with `format: json`, `exit-code: "0"`, critical and high, and fixes only, as `publish-image.yml` scans before a push. The script reads the four JSON files. Any vulnerability is one finding per image and platform |
| Provenance does not verify | `gh attestation verify oci://ghcr.io/<repository>:latest --owner <owner>` fails, for either image. SLSA asks consumers to check that "the artifact's provenance matches their expectations", and `gh attestation verify` enforces SLSA's provenance type by default |

A finding on the image names its two routes. If a Dependabot pull request for the base image's digest is open, merge it with `Release-As: <next patch>` in its body. The repository's `squash_merge_commit_message` is `PR_BODY` (read through the API on 2026-12-22), so the body becomes the commit's. release-please opens a release for a commit with that footer. Otherwise run `publish image` by hand for the latest tag. That rebuilds it with Debian's current packages, as the `Dockerfile`'s comment says, and Trivy scans it before the push.

#### The links audit

- **Which links.** Every Markdown link target and every `<https://…>` autolink outside code, in the written pages apart from `docs/development/decisions/`. `scripts/audit.py` keeps its own `PAGES` function, since a script never imports from `tests/`, and a test checks it gives the same pages as `written_pages()` without the decisions. An accepted note is a record kept as it was accepted, and its sources are in Sources, which is checked. That was 441 links on 140 hosts on 2026-12-22.
- **How.** One request at a time to each host, at least one second apart, and up to eight hosts at once. robots.txt is honoured with `urllib.robotparser`. The user agent names the audit and links the repository. Each request has a 20-second timeout and up to three tries, 30 seconds apart, for a timeout, a reset or a 5xx. The audit reads no job board and is not part of rolecrawl.
- **Findings.** A 404 or 410, a name that does not resolve, a certificate error or a refused connection, after the tries. Also a permanent redirect (301 or 308) to another address, which names the new one.
- **Could not check, listed but not a finding.** 401, 403, 429, a 5xx after the tries, and a path robots.txt disallows. A site that blocks automated readers cannot be fixed from here. Sources already records "HTML only" for those.
- **Quotations.** In the checklists and the development pages other than the decisions, each quotation of 12 characters or more is checked against the first external link after it on the same line. The quotation is split at each ellipsis. Each part must appear in the source's text once both are normalised. That means HTML tags, Markdown emphasis, link targets and MyST roles removed, curly quotes made straight, whitespace collapsed and case folded. A part that is missing is a finding: the source changed, or the quotation was never word for word. Documentation.md's rule is that "A quotation keeps its source's words", so the fix is the quotation.

#### The ratchets audit

- **Complexity.** For each of `max-complexity`, `max-branches`, `max-returns`, `max-args` and `max-statements`, Ruff runs with that one limit lowered by one. A pass is a finding giving the lowest value that passes, and the function that sets it, from Ruff's output one below that.
- **Coverage.** `coverage run -m unittest` and `coverage report --format=total`. The job runs on Python 3.15, the one version that both `requirements/lint.txt` and `requirements/test.txt` are locked for. A total at least 2 points over `fail_under` is a finding to raise the floor to the total less 1. The 1-point margin covers the small differences between Pythons; it is a project choice, not a cited standard.

### 4. The golden cases

They call Claude, so no audit runs them. The owner runs `ROLECRAWL_REVIEW=1 python3 -m unittest` locally, on `main`'s tip. That is 9 review calls, about a minute on the owner's plan. The owner runs them:

- in every quarterly review
- whenever the dependencies audit reports that the review's alias moved

The result is pasted into the issue that asked for it, under `Golden run on <commit>:`. Anthropic's deprecation page asks for "thorough testing of your applications with the new models well before the retirement date". A wrong verdict is fixed under the ordinary workflow. `GOLDEN_PATHS` already makes a change to `tests/golden.json` owe a golden run, at whatever tier it is.

Running them from CI was rejected: it needs a Claude credential as a secret, spends money on a timer, and puts a headless Claude call in Actions. Section 8 has the reasons.

### 5. How the audits run

| Choice | Decision |
|---|---|
| Triggers | `schedule`, with the five lines above, and `workflow_dispatch` with an `audit` input: `repository`, `dependencies`, `links`, `ratchets`, `quarterly` or `all`. Each job's `if:` reads `github.event.schedule` or the input |
| Where | `if: github.repository == 'sgarciagallego/rolecrawl'` on every job, as pytest guards its own |
| Permissions | `permissions: {}` at the top. Each job is granted `contents: read` and `issues: write`. `repository` adds `actions: read`, `security-events: read` and `pull-requests: read`. `dependencies` adds `attestations: read`. Every checkout sets `persist-credentials: false` |
| Actions | `actions/checkout`, `actions/setup-python` and `aquasecurity/trivy-action`, at the SHAs the other workflows already pin. No new action and no new dependency. Ruff and coverage come from `requirements/lint.txt` and `requirements/test.txt` with `--require-hashes` |
| Secrets | None beyond the job's own `GITHUB_TOKEN` |
| Claude | Never called |
| Values | Nothing from an event goes into a `run:` script; the script reads `GITHUB_REPOSITORY` and `GITHUB_TOKEN` from the environment |
| Untrusted text | A fetched page is only compared, never run. The script runs with `python3 -I`. An issue body carries only addresses from the docs, names from the repository and fixed words, with Markdown escaped |
| Concurrency | One group per audit with `cancel-in-progress: false`. GitHub still drops an older run that is waiting in the same group, which is harmless, because the next run checks the same state |
| Time limit | 30 minutes per job |
| Locally | `python3 scripts/audit.py <audit>` prints the findings. It exits 1 when there are findings, 0 when there are none, and 2 when the audit could not run. `--issue` updates the issue instead, and is what the workflow passes |

**The 60-day rule.** After 60 days with no activity, GitHub disables every scheduled workflow here, this one too. The repository audit reports any other workflow disabled that way, but it cannot report itself. No keepalive is built (section 8). Releases-and-ci.md will say to run `gh workflow enable` for each workflow after a pause. The first scheduled run afterwards catches up on everything, because every audit compares state, not changes since the last run.

### 6. Where findings go

**One rolling issue per audit**, as Renovate's dashboard does. The issues are titled "Audit: repository", "Audit: dependencies", "Audit: links and sources" and "Audit: ratchets". Each is labelled `audit` and assigned to the repository's owner, which notifies them. The script finds its issue by a hidden marker in the body, `<!-- audit: links -->`, so a renamed title does no harm. It creates the `audit` label the first time if the label is missing.

| Situation | What the script does |
|---|---|
| Findings, and no open issue | Opens one, with each finding as a checkbox and a link to the previous closed issue for the audit, if there is one |
| Findings, and an open issue | Rewrites the body. Comments only when a finding's key is missing from the body it replaces, naming only the new ones, so an unchanged finding never notifies anyone twice |
| No findings, and an open issue | Comments "All clear" with the run's link, and closes the issue as completed |
| No findings, and no open issue | Nothing |
| A finding returns after its issue closed | Opens a new issue that links the old one. A closed issue is never reopened |

**Duplicates.** Each finding has a stable key, such as `link:<url>`, `ruleset:required:<check>` or `scorecard:<check>`. The key sits in an HTML comment on its line, so a finding is one line in one issue however many runs see it.

**Every finding is a state.** It ends when the next run no longer sees it, and ticking its box does nothing. So nothing is carried from run to run: each run reads the repository and the outside world afresh, and the issue only shows the result. A finding that asks for something done once, such as a golden run for a moved alias, ends when a pull request records that it was done, as `REVIEWED_MODELS` does.

**There is no ignore list.** A finding is fixed, or its rule is changed. `SCORECARD_FLOORS` and the expected settings are rules in `scripts/audit.py`, so changing one is Ask tier. Many fixes are Ask tier too, because a link, a quotation or a name in `docs/development/` sits on a path in `ASK_PATHS`. This note is the design note for a pull request that only does one of these:

- fixes what an audit or a quarterly review found, so that the project meets a rule it already has, as [decision 0005](0005-bring-the-project-up-to-its-standards.md) did for the baseline audit
- lowers a Ruff limit or raises the coverage floor as the ratchets audit says
- moves a Scorecard floor or an expected setting to match a decision the owner has recorded in the pull request
- updates `REVIEWED_MODELS` after a golden run, pasted in its body, that passed on the new model

A fix that makes a design choice needs its own note.

**From finding to change.** A fix finds its tier as any change does. The audit issue's findings are checkboxes that a reader can check, so they serve as acceptance criteria. A pull request that fixes every finding in an audit issue may close it with `Closes #<n>`. A pull request that fixes only some says `Part of #<n>`. A Show or Ask one then opens a Planned change issue, whose criteria name the finding keys it clears, and closes that. If an audit issue is closed while a finding remains, the next run opens a new issue that links it, as for any finding that returns. Running the audit by hand from the Actions tab confirms a fix without waiting.

**What red means.** A finding is never a red run: it is an issue. A run is red only when the audit could not run. That means the script stopped, an API failed after three tries, or a tool was missing. GitHub emails that to the user who created the workflow or last changed its schedule, who is the owner, since only the owner merges. The next weekly repository audit also reports the failed run in its issue. So a failure reaches the owner twice, the second time as a record.

### 7. The quarterly review

The `quarterly` job opens an issue titled "Quarterly review, `<year>` Q`<n>`", for the quarter it opens in, so the run on 3 January 2027 opens "Quarterly review, 2027 Q1". It is labelled `audit` and assigned to the owner. Its body is `.github/audit/quarterly-review.md`, a checklist, with the last review's date filled in: the day the previous quarterly issue was opened, or "none" for the first. If the previous one is still open, the new one links it. If an issue for this quarter already exists, open or closed, the job does nothing, so a second run by hand opens no duplicate. Nothing edits or closes it but the owner, who closes it when every box is ticked or answered.

The checklist:

1. Run the golden cases on `main`'s tip, and paste the result (section 4).
2. Run `GITHUB_TOKEN=$(gh auth token) python3 scripts/audit.py repository --admin`, for the settings only an admin can read.
3. Compare Fedora's Ruff, mypy and coverage (`dnf info ruff python3-mypy python3-coverage`) with `requirements/lint.txt` and `requirements/test.txt`. Merge the `fedora-tools` pull request once Fedora has them.
4. Follow the tutorial and the README's quick start in `scripts/sandboxed.sh` as a newcomer would, and note anything unclear.
5. List the changes since the last review to the modules that fetch, the watcher, the prompts and the settings (`git log --since=<date>`). Check that each new input, output or outbound request has its row in the threat model, and that the table of gaps is still true.
6. Read each checklist and Standards: each rule is still followed, and each "Enforced by" still names what enforces it. Propose removing a rule nothing needs, in an Ask change.
7. AGENTS.md: add a line for a mistake agents made twice since the last review, and remove one a tool now enforces, as its own last section says.
8. List design notes still Proposed, and accepted notes whose pull requests are not all merged.
9. Decide each audit issue open since before the last review: fix it, or change its rule in an Ask change that says why.
10. Read Scorecard's published report and the open code scanning alerts once.
11. Check GitHub's community profile for the repository is complete.
12. Re-enable any workflow the 60-day rule disabled.

The owner may hand items 3 and 5 to 9 to a fresh agent session on their own machine, and read what it reports, as the workflow's Review section describes. Items 1, 2 and 4 stay with the owner: the first two need the owner's login, and the fourth is the newcomer's reading documentation.md asks a person for. It takes about an hour. No agent runs it from CI.

### 8. What is not being built

| Assessed | Why not |
|---|---|
| Mutation testing on a schedule (mutmut, cosmic-ray) | mutmut's README says it runs pytest, and this project uses `unittest`. Google calls traditional mutation analysis "computationally prohibitive", and runs it only on the lines a change touches, in code review, on its own infrastructure. A new dependency for a weak signal at this size. The existing rules do the job here: the reviewer counts a criterion with "no test that would fail without the change" as not met, and every new check is shown failing on a planted fault |
| Fuzzing (Scorecard Fuzzing is 0) | Scorecard counts OSS-Fuzz, ClusterFuzzLite or native fuzzing in Go, Haskell, JavaScript and TypeScript. For Python that means a new tool and a service. The floor stays 0 |
| The OpenSSF Best Practices badge (CII-Best-Practices is 0) | A questionnaire answered once, not a check of drift. The owner can apply at any time; it changes nothing here |
| Signed release files (Signed-Releases is 0) | Scorecard looks for `*.sig` and similar files on releases. Packages carry [PEP 740](https://peps.python.org/pep-0740/) attestations and images signed provenance, which the dependencies audit verifies. The floor stays 0 |
| Required reviews (Code-Review, Branch-Protection) | One maintainer: releases-and-ci.md already explains |
| lychee or another link-checking action | A new tool or action, pinned and updated for one job. The standard library does it in one script, which also checks quotations, which no link checker does |
| vulture | A new dependency. Its README says "code that is only called implicitly may be reported as unused", which misses Google's false-positive bar. The name check in section 2 finds today's one case and nothing else |
| zizmor on a schedule | Standards already records that it is not run; CodeQL's `actions` analysis and the workflow tests cover its audits. This note does not reopen that |
| Renovate | Dependabot stays. Only Renovate's rolling-issue pattern is taken |
| Lock and stale-issue bots | pip, Flask and Requests lock closed threads on a timer, and pytest closes issues left waiting for information. They serve many reporters. With one maintainer, closing or locking quiet issues on a timer would only hide audit findings |
| Golden cases or an agent in CI | Both need a Claude credential in Actions, and spend money on a timer. A scheduled agent would read untrusted pages with the repository's token in reach. The threat model's "Building the tool" section keeps Claude out of anything that starts more work by itself |
| A keepalive against the 60-day rule | It needs a commit for nothing, or a write token. Section 5 covers the rule instead |
| A licence scan on a schedule | A release's licence on PyPI never changes, so a licence can only change when a pin does. It is checked on that change instead, in pull request G |
| Fedora's versions looked up by machine | Fedora's package API returned a build still in testing. The owner checks with `dnf` in the quarterly review |
| A prose linter | Documentation.md already proposes one separately |

### 9. The pull requests

Each is Ask tier: each touches `scripts/`, `.github/`, `docs/development/`, a test that checks the checks, or a `[tool.*]` table, which `scripts/check_change.py` makes Ask. Each links this note as its design note, closes its own Planned change issue, and goes through the dependencies and releases checklist and the documentation checklist. A, G and B can merge in any order. C, D, E and F each need B and change the same two files, so they merge one at a time after it.

#### A. `test: catch stale names, examples and dead code on every change`

- [ ] The six tests in section 2 exist, each with a test showing it fail on a deliberately bad sample.
- [ ] The threat model names `run.reachable` and `files.UNSAFE`. `common.job_id` is gone.
- [ ] `tests/test_code_health.py` is in `ASK_PATHS`, and `tests/test_check_change.py` shows it is Ask.
- [ ] Docs: Standards (the Tests, Agent instructions and Complexity rows), Documentation's Checks table, and Workflow's list of the tests that check the checks.

#### B. `ci: open an issue when the repository drifts from its settings`

- [ ] `scripts/audit.py` with the issue handling in section 6 and the `repository` audit, and `.github/workflows/audit.yml` with its job and the dispatch input.
- [ ] A weekly `schedule` in `ci.yml`.
- [ ] `tests/test_audit.py`, which never uses the network, and covers each row of the repository audit's table with a planted fault. Examples are a ruleset missing "What the change owes", a workflow in `disabled_inactivity`, a Scorecard score under its floor, a score of -1 with no finding, and a check with no floor. A cancelled scheduled CI run gives no finding. It also has a Dependabot pull request 15 days old, the `fedora-tools` one 40 days old with no finding, and a failed scheduled run.
- [ ] `tests/test_audit.py` covers each row of section 6's tables, through a fake GitHub client that records its calls: open, rewrite, comment only on new, close when clear, never reopen, a ticked box changing nothing, assign the owner, create the label.
- [ ] `tests/test_audit.py` is in `ASK_PATHS`.
- [ ] The pull request shows `python3 scripts/audit.py repository` run against the live repository.
- [ ] Docs: releases-and-ci.md gains a Scheduled audits section: each audit, where findings go, what red means, the 60-day rule and `gh workflow enable`, and running one locally. Its Checks on the code table gains the two schedules, and its settings table is corrected. Workflow's Keeping the standard says how a finding becomes a change. Standards' rows for workflows, action updates and security reports name the audit. Workflow's list of the tests that check the checks gains `tests/test_audit.py`. CONTRIBUTING.md gains a short section on audit issues, and the dependencies checklist an item: a scheduled job reports to an audit issue, never only by a red run.

#### C. `ci: report dependencies, pins and images that fall behind`

- [ ] The `dependencies` audit and its job.
- [ ] `REVIEWED_MODELS` starts as `{"sonnet": "Sonnet 5.6"}`, the row on 2026-12-22, so the audit starts with no finding there.
- [ ] Tests with planted faults: an archived action, a pin 45 days behind, a Python in `bugfix` missing from the matrix, a matrix version at `end-of-life`. Also an alias row that differs from `REVIEWED_MODELS`, a table that cannot be read, a Trivy result with a fixed high on one platform only, and a failed verification. A test checks that each constant in `scripts/audit.py` naming an expected setting appears in releases-and-ci.md's table, in pull request B.
- [ ] Docs: releases-and-ci.md (the Claude Code pin, the two routes for a stale image, and when a Python joins or leaves the matrix). The prompts checklist and CONTRIBUTING.md say when the golden cases run. Standards' packaging and image rows name the audit.

#### D. `ci: report broken links and quotations that no longer match their source`

- [ ] The `links` audit and its job.
- [ ] Every quotation that is not word for word and every broken link found on the day is fixed in the same pull request, so the audit starts with no findings. Its output is in the pull request.
- [ ] Tests with planted faults: a 404, a 301, a name that does not resolve, a 403 listed as unchecked, a path robots.txt disallows, and a quotation missing from its source. A quotation that differs only in markup or across an ellipsis is not a finding.
- [ ] Docs: Documentation's Checks table gains external links and quotations. Standards' accessibility row names it, and Workflow's line on sources says what happens when one changes.

#### E. `ci: report complexity limits and a coverage floor that can move`

- [ ] The `ratchets` audit and its job.
- [ ] `pyproject.toml`: `max-branches` 13, `max-returns` 9, `max-statements` 50, `fail_under` 86, and the comment names `publish.write_run_note`, `watch.add_card` and `draft.draft`. So the audit starts with no findings.
- [ ] Tests with planted faults: a fake Ruff that passes one below a limit, and coverage totals 2 points over the floor (a finding) and 1 point over (none).
- [ ] Docs: Workflow's Keeping the standard, releases-and-ci.md's coverage paragraph, and Standards' complexity row.

#### F. `ci: open a quarterly review issue for what needs a reader`

- [ ] The `quarterly` job and `.github/audit/quarterly-review.md` with the checklist in section 7, held to the writing tests.
- [ ] Tests: the issue's title for a date in each quarter, the last review's date filled in (and "none" for the first), a link to a previous review still open, and no second issue in the same quarter.
- [ ] Docs: Documentation's clarity row names the quarterly review, and Sources' opening paragraph says the audit and the review now exist. Workflow and CONTRIBUTING.md say what it is and who does it.

#### G. `build: refuse an image package whose licence cannot ship beside MIT`

- [ ] `scripts/lock_requirements.py --check` reads each package in `requirements/image.txt` from PyPI's JSON API, which it already uses. Only `image.txt` is checked, because only the image ships its packages; the other files hold CI's own tools. The allowed licences are MIT, BSD-2-Clause, BSD-3-Clause, Apache-2.0, ISC, PSF-2.0 and MPL-2.0.
- [ ] The licence is read from `license_expression`. If that is empty, from `license` when it is an SPDX expression of known identifiers. Otherwise from the licence classifiers, mapped as `MIT License` to MIT, `Apache Software License` to Apache-2.0, `BSD License` to the BSD identifiers, `ISC License (ISCL)` to ISC, `Python Software Foundation License` to PSF-2.0 and `Mozilla Public License 2.0 (MPL 2.0)` to MPL-2.0.
- [ ] An expression with `OR` passes when one side is allowed, and one with `AND` when both are. More than one licence classifier is read as a choice, so one allowed classifier passes. Anything else fails with a message to check that package by hand.
- [ ] Today's `image.txt` passes. On 2026-12-22 its 17 packages were MIT, Apache-2.0, BSD-3-Clause, PSF-2.0, and `MIT OR Apache-2.0` for sniffio.
- [ ] Tests with a faked PyPI answer: GPL-3.0-only fails, `MIT OR GPL-3.0-only` passes, `MIT AND GPL-3.0-only` fails, a classifier-only MIT package passes, and a package with no licence fails with the message.
- [ ] Docs: releases-and-ci.md's Pinned and hashed packages, Standards' Dependencies row, and the dependencies checklist.

## Consequences

- Drift that no single change shows now ends in an issue assigned to the owner, at most a month after it starts, and inside a week for the repository's settings and security posture.
- The owner reads up to four rolling issues and one quarterly issue. Each finding names its fix, and an unchanged finding never notifies twice, so the load should stay at a few minutes a week, plus about an hour a quarter and a golden run. That is an estimate, not a measurement.
- Six tests join the default run, and the project's rules get stricter: an unused function, a test with no assertion and a stale name in the threat model now fail a pull request.
- The link audit sends about 441 requests a month to 140 hosts, paced and within robots.txt. Actions minutes are free in a public repository.
- No secret is added, no new action or dependency is pinned, and nothing calls Claude from CI.
- If the repository goes quiet for 60 days, the schedules stop, this audit with them, and the owner must re-enable them. The docs say so, but nothing automatic catches it.
- Some sites refuse automated readers, so some links are never checked by machine. They are listed in each run, and Sources records which.
- Nothing changes for someone using rolecrawl, apart from images rebuilt sooner after a security fix.
