<!-- Diátaxis: reference -->
# Checklist: dependencies, workflows and releases

Use this for a new dependency, and for a change to anything in `pyproject.toml` but the version. Use it for the `Dockerfile`, anything in `.github/`, the Git hooks, the Claude Code settings and every commit message. Everything but the commit message is Ask tier, and `scripts/check_change.py` makes it so ([Workflow](../workflow.md)). The details are in [Commits, releases and CI](../releases-and-ci.md); the sources are listed in [Sources](../sources.md).

<a id="dependencies"></a>

## 📦 Dependencies

- [ ] **The standard library first.** Ask the maintainer before adding any dependency, and say why the standard library cannot do it.
  Source: project rule, AGENTS.md's Ask first list; OpenSSF, Security-Focused Guide for AI Code Assistant Instructions, "avoid adding obscure dependencies if a standard library or well-known package can do the same job ... Do not add dependencies that may be malicious or hallucinated" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **A proposed package is checked to exist on PyPI, under that exact name, with its maintainers and history read,** before a design note names it.
  Source: OpenSSF guide, Safe Dependency Selection: "one study found 19.7% proposed packages did not exist" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **A Python package that CI or the image installs is in a file in `requirements/`, written by `scripts/lock_requirements.py`,** and installed with `--require-hashes`. No `pip install <name>` in a workflow or the `Dockerfile`.
  Source: pip, secure installs, "Enable Hash-checking mode, by passing `--require-hashes`" and "Disallow source distributions, by passing `--only-binary :all:`" ([pip](https://raw.githubusercontent.com/pypa/pip/main/docs/html/topics/secure-installs.md)); OpenSSF Scorecard, Pinned-Dependencies ([checks](https://raw.githubusercontent.com/ossf/scorecard/main/docs/checks.md)).
- [ ] **A package the image ships has a licence that can ship beside MIT,** which `scripts/lock_requirements.py --check` reads from PyPI. If it stops on one, read that package's licence by hand before it goes in the image.
  Source: project rule, because rolecrawl is MIT and the image ships these packages beside it; the licence is read from `license_expression` ([PEP 639](https://peps.python.org/pep-0639/)).
- [ ] **Everything pinned has a Dependabot entry with `cooldown`,** so the pin never goes stale.
  Source: zizmor's `dependabot-cooldown` audit, "zizmor, however, recommends a cooldown of seven days by default" ([zizmor audits](https://docs.zizmor.sh/audits/#dependabot-cooldown)); GitHub, Dependabot options reference ([options](https://docs.github.com/api/article/body?pathname=/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference)).
- [ ] **A container base image or download is pinned by digest or checksum,** in the `Dockerfile` and in `deploy/compose.yaml`. An image's digest is that of its index, which lists every architecture.
  Source: OpenSSF guide, "pin image versions using immutable digests (e.g., SHA256 hashes) instead of mutable tags like latest" and "include steps to verify integrity (like checksum verification or signature validation)" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **A file that the `Dockerfile` copies has its line in `.dockerignore`,** which leaves out everything it does not name.
  Source: project rule, because the build fails on a file it cannot see.
- [ ] **A Python package is removed from the image with `pip uninstall`,** never by deleting its folders.
  Source: project rule, because pip removes every file it recorded. A `.pth` file left behind makes Python print an error at every start.

<a id="workflows"></a>

## ⚡ Workflows

- [ ] **Every action is pinned to a full commit SHA, with its version in a comment.**
  Source: GitHub, Secure use reference, "Pin actions to a full-length commit SHA" ([Secure use](https://docs.github.com/api/article/body?pathname=/en/actions/reference/security/secure-use)); OpenSSF Scorecard, Pinned-Dependencies ([checks](https://raw.githubusercontent.com/ossf/scorecard/main/docs/checks.md)).
- [ ] **`permissions` is read-only, or empty at the top of a workflow, with any write granted only to the job that needs it.**
  Source: GitHub, Secure use reference, "set the default permission for the `GITHUB_TOKEN` to read access only for repository contents. The permissions can then be increased, as required, for individual jobs" ([Secure use](https://docs.github.com/api/article/body?pathname=/en/actions/reference/security/secure-use)); Scorecard, Token-Permissions.
- [ ] **No `${{ }}` expression is written into a `run:` script,** even for a value that GitHub sets. Pass it through `env:` and read the variable, in quotes. It matters most for what someone outside can set: a pull request's title or body, a branch name or an issue.
  Source: GitHub, Secure use reference, "Use an intermediate environment variable" ([Secure use](https://docs.github.com/api/article/body?pathname=/en/actions/reference/security/secure-use)); Scorecard, Dangerous-Workflow, script injection ([checks](https://raw.githubusercontent.com/ossf/scorecard/main/docs/checks.md)).
- [ ] **No `pull_request_target` or `workflow_run` workflow checks out a pull request's code.**
  Source: Scorecard, Dangerous-Workflow, untrusted code checkout ([checks](https://raw.githubusercontent.com/ossf/scorecard/main/docs/checks.md)); GitHub, Secure use reference.
- [ ] **Every checkout sets `persist-credentials: false` unless the job pushes.**
  Source: zizmor's `artipacked` audit, "Unless needed for git operations, actions/checkout should be used with persist-credentials: false" ([zizmor audits](https://docs.zizmor.sh/audits/#artipacked)); project rule, [Workflow security](../releases-and-ci.md#workflow-security).
- [ ] **Secrets live in GitHub's secrets, never in a workflow file.**
  Source: OpenSSF guide, "ensure secrets are stored securely (e.g., using GitHub Secrets or environment variables) and not hard-coded in the workflow files" ([OpenSSF guide](https://raw.githubusercontent.com/ossf/wg-best-practices-os-developers/main/docs/Security-Focused-Guide-for-AI-Code-Assistant-Instructions.md)).
- [ ] **A new CI check is shown failing on a deliberately bad sample, then passing,** in its test or in the pull request.
  Source: project rule, because a check never seen to fail may be checking nothing ([Workflow](../workflow.md)).
- [ ] **A scheduled job reports what it finds to an audit issue, never only by a red run.** A red run reaches one person by email and leaves no record. The run is red only when the job could not run.
  Source: project rule, [decision 0015](../decisions/0015-scheduled-audits.md); GitHub, notifications for scheduled workflows go "to the user who initially created the workflow" ([GitHub](https://docs.github.com/api/article/body?pathname=/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs)).
- [ ] **The pull request says what only a run on GitHub can show.** A changed workflow is untested until it runs there.
  Source: project rule, because nothing on a contributor's machine runs GitHub Actions.

<a id="the-container-and-services"></a>

## 🐳 The container and services

- [ ] **The image runs as a user with no privileges,** and `compose.yaml` drops every capability and lets no program gain one.
  Source: OWASP, Docker security: "Configuring the container to use an unprivileged user is the best way to prevent privilege escalation attacks" and "The most secure setup is to drop all capabilities `--cap-drop all` and then add only required ones" ([OWASP](https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Docker_Security_Cheat_Sheet.md)).
- [ ] **The image holds only what rolecrawl runs, and no secret.** A key comes from the environment when the container starts.
  Source: Docker, "Avoid installing extra or unnecessary packages just because they might be nice to have" ([Docker](https://docs.docker.com/build/building/best-practices.md)); project rule, [personal data checklist](personal-data.md#in-the-code).
- [ ] **A systemd service that does slow work once has a time limit, and one that stays up is started again after a pause.**
  Source: systemd, `TimeoutStartSec=`: with `Type=oneshot`, "the timeout is disabled by default" ([systemd](https://raw.githubusercontent.com/systemd/systemd/main/man/systemd.service.xml)).

<a id="commits-and-releases"></a>

## 🚢 Commits and releases

- [ ] **The pull request's title is a Conventional Commit** (`type(scope): summary`), since a squash merge makes it the commit. The commit-msg hook and CI check every commit.
  Source: [Conventional Commits 1.0](https://raw.githubusercontent.com/conventional-commits/conventionalcommits.org/master/content/v1.0.0/index.md); project rule, [Commits, releases and CI](../releases-and-ci.md).
- [ ] **A `feat` or `fix` summary is written for someone using the tool,** because release-please turns it into a line of the changelog.
  Source: Keep a Changelog 1.1, "Changelogs are for humans, not machines" ([Keep a Changelog](https://raw.githubusercontent.com/olivierlacan/keep-a-changelog/main/source/en/1.1.0/index.html.haml)); OpenSSF Best Practices `release_notes`, "a human-readable summary of major changes ... MUST NOT be the raw output of a version control log" ([criteria](https://raw.githubusercontent.com/coreinfrastructure/best-practices-badge/main/docs/criteria.md)).
- [ ] **`CHANGELOG.md` is never edited by hand.** release-please writes it; the change rules check in CI fails any other pull request that touches it, and a Claude Code hook refuses the edit.
  Source: project rule, AGENTS.md's Always list.
- [ ] **A breaking change has `!` and a `BREAKING CHANGE:` footer saying what the user must run.**
  Source: [Conventional Commits 1.0](https://raw.githubusercontent.com/conventional-commits/conventionalcommits.org/master/content/v1.0.0/index.md); [Semantic Versioning](https://raw.githubusercontent.com/semver/semver/master/semver.md).
- [ ] **A new Python version is added to the CI matrix and the classifiers together.** A test checks they match.
  Source: project rule, [CI in detail](../releases-and-ci.md#ci-in-detail).
- [ ] **Before a release pull request is merged, the last macOS result on `main` has been read.** No merge waits for those tests, so a failure is fixed first, or the pull request says why it can wait.
  Source: project rule, [When the tests fail on macOS](../releases-and-ci.md#when-the-tests-fail-on-macos).
