<!-- Diátaxis: explanation -->
# 0004. Every dependency the builds fetch is pinned and checked

## Status

Accepted, 2026-12-21

## Context

An audit of the workflows, the `Dockerfile` and `deploy/compose.yaml` against [Commits, releases and CI](../releases-and-ci.md#workflow-security) found six gaps (findings 38 to 43). Each was checked against the current official docs on 2026-12-21 before anything changed:

| Finding | What the audit said | What the docs say | Confirmed |
|---|---|---|---|
| 38 | `ci.yml` writes `github.event.pull_request.base.sha` and `head.sha` straight into a `run:` script | GitHub's [secure use reference](https://docs.github.com/api/article/body?pathname=/en/actions/reference/security/secure-use): "the preferred approach to handling untrusted input is to set the value of the expression to an intermediate environment variable". zizmor's [`template-injection`](https://docs.zizmor.sh/audits/#template-injection) audit "considers all template expansions in code contexts to be code smells" | Yes, as a hardening gap. A commit SHA is 40 hex characters that GitHub sets, so it can't carry shell code today; the project's checklist and zizmor's stricter personas still ask for the variable |
| 39 | `pip install` runs without hashes in `ci.yml`, `publish-package.yml` and the `Dockerfile`; the `api` extra and the build backend (`setuptools>=77`) are unpinned | pip's [secure installs](https://raw.githubusercontent.com/pypa/pip/main/docs/html/topics/secure-installs.md): "Enable Hash-checking mode, by passing `--require-hashes`" and "Disallow source distributions, by passing `--only-binary :all:`"; hashes "are required for all dependencies", and a local directory can't be hash-checked | Yes. Also: `pip install .` and `python -m build` fetch `setuptools` for an isolated build, unpinned and unhashed |
| 40 | `deploy/compose.yaml` uses `nginx:1.29-alpine` with no digest, and Dependabot watches neither the compose file nor the `Dockerfile` | Docker's [build best practices](https://docs.docker.com/build/building/best-practices.md), "Pin base image versions": "By pinning your images to a digest, you're guaranteed to always use the same image version", and Dependabot "raises pull requests to update your base image tags and digests". GitHub's [supported ecosystems](https://docs.github.com/api/article/body?pathname=/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories) list `docker-compose` | Partly. The compose image has no digest and no updater. The `Dockerfile` is already watched: `dependabot.yml`'s `docker` entry reads it, and its base image is pinned by digest |
| 41 | CI's Ruff, mypy and coverage versions are copied by hand from Fedora's, with nothing to update them | Dependabot's pip ecosystem "supports updates to any `.txt` file" ([supported ecosystems](https://docs.github.com/api/article/body?pathname=/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories)); it can't read a version in a workflow's `env:` | Yes |
| 42 | Dependabot has no `cooldown` | The [Dependabot options reference](https://docs.github.com/api/article/body?pathname=/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference): Dependabot applies "a default cooldown period of 3 days" even when `cooldown` isn't set, and `cooldown` "is only available for version updates, not security updates". zizmor's [`dependabot-cooldown`](https://docs.zizmor.sh/audits/#dependabot-cooldown) "recommends a cooldown of seven days by default" | Partly: there is a 3-day cooldown by default, shorter than zizmor's 7 |
| 43 | `publish-image.yml` scans a single-architecture build but pushes a separate multi-architecture one | Docker's [test before push](https://docs.docker.com/build/ci/github-actions/test-before-push.md), the pattern the workflow follows: "The `linux/amd64` image is only built once ... The second Build and push step only builds `linux/arm64`" | Yes, for arm64: the amd64 image that is pushed comes from the same build cache as the one scanned, but the arm64 image is built only when it's pushed, and never scanned |

Limits on the fix: no new dependency or development tool, the standard library only in the package, actions pinned to a full commit SHA with the version in a comment, least-privilege `permissions`, and `persist-credentials: false` ([Workflow security](../releases-and-ci.md#workflow-security)). Nothing here can run GitHub Actions, so every workflow change is unverified until it runs on a pull request.

How others do it: `pip-compile --generate-hashes` (pip-tools) and `uv pip compile --generate-hashes` write a requirements file with a hash for every file of every pinned version. pip itself has no such command: `pip install --dry-run --report` resolves the versions, and PyPI's [JSON API](https://raw.githubusercontent.com/pypi/warehouse/main/docs/user/api/json.md) lists every file of a version with its SHA-256, which is where those tools read the hashes from. Dependabot keeps such a file current: its pip updater rewrites a requirement's `--hash` lines along with its version (`requirement_replacer.rb` in [dependabot-core](https://github.com/dependabot/dependabot-core/blob/main/python/lib/dependabot/python/file_updater/requirement_replacer.rb); the GitHub docs don't say so, so this rests on the source).

## Decision

We will make each fix as follows.

**38.** The commit-message job reads the two SHAs from `env:` (`BASE_SHA`, `HEAD_SHA`) and the script uses the variables, quoted.

**39 and 41.** Every package a workflow or the image installs comes from a requirements file in `requirements/`, with every version pinned and every file of that version hashed, installed with `--require-hashes --only-binary :all:`:

| File | Installed by | For |
|---|---|---|
| `requirements/lint.txt` | `ci.yml`, Lint and types | Ruff and mypy, at Fedora's versions, and mypy's dependencies |
| `requirements/test.txt` | `ci.yml`, Tests | coverage |
| `requirements/build.txt` | `ci.yml`, Install the wheel; `publish-package.yml` | `build` and `setuptools`, so the package is built with `--no-build-isolation` from hashed tools |
| `requirements/image.txt` | `Dockerfile` | `anthropic` and its dependencies (the `api` extra), and `setuptools`, for amd64 and arm64 |

The project itself is then installed with `--no-deps --no-build-isolation`, since pip can't hash a local folder. The files are generated by a new script, `scripts/lock_requirements.py`, which uses only the standard library and pip: it takes each file's top-level packages at the versions the file already pins (so a version Dependabot moved stays moved), resolves their dependencies with `pip install --dry-run --report` for every Python and platform the file serves, and writes each pinned version with the SHA-256 of every one of its files from PyPI's JSON API. Run it with `python3 scripts/lock_requirements.py` from a virtual environment that has pip.

What keeps the hashes current:

| Change | Who makes it |
|---|---|
| A new version of a pinned package, with its hashes | Dependabot's `pip` updater, one grouped pull request a week |
| A new dependency that a new version brings in | Nobody automatically: CI's Hashed requirements job (`scripts/lock_requirements.py --check`, every file, image.txt's arm64 included) fails on the pull request, and the script adds it |
| A new top-level package, or a new Python in the CI matrix | `scripts/lock_requirements.py`, after editing its `LOCKS` table |
| pip itself, which `actions/setup-python` provides | Not pinned: it comes with the action, which is pinned by SHA |
| The Debian packages in the image, the Claude Code npm package and its SHA-512s | Not Dependabot: Debian's come with the pinned base image, and the Claude Code version is moved by hand, as the `Dockerfile` says |

Ruff, mypy and coverage stay at the versions Fedora installs, so CI and the hooks agree. Dependabot proposes them in a group of their own (`fedora-tools`), apart from the other packages; merge that pull request only when Fedora ships the versions (`dnf info ruff`), or close it.

**40.** `deploy/compose.yaml` pins `nginx:1.29-alpine` to its digest, `sha256:5616878291a2eed594aee8db4dade5878cf7edcb475e59193904b198d9b830de`, read from Docker Hub's registry on 2026-12-21 and checked by hashing the index it returned. A `docker-compose` entry in `dependabot.yml` watches `/deploy`.

**42.** Every Dependabot entry gets `cooldown: default-days: 7`, zizmor's recommendation. Security updates aren't delayed.

**43.** `publish-image.yml` builds and scans each architecture before anything is pushed: amd64, then arm64 under QEMU, each loaded locally and scanned with Trivy. The multi-architecture push then comes from the same build cache, as Docker's test-before-push pattern describes, so both images that are published were scanned.

Checked against the [dependencies, workflows and releases checklist](../checklists/dependencies-and-releases.md).

## Consequences

- **Every build installs exactly what was reviewed.** A tampered or replaced file on PyPI stops the build, and so does a source distribution where a wheel was expected.
- **A dependency that gains a new dependency breaks CI until the lock is run again.** That is pip's hash-checking mode working; the error names the package.
- **Dependabot opens more pull requests:** one a week for the requirements files, one for the compose image when nginx is rebuilt, each a week after the release.
- **Builds take a little longer:** arm64 is built under QEMU before the push, and its build is reused by the push.
- **New file:** `requirements/`, and the image's `.dockerignore` lets `requirements/image.txt` in. No user-facing behaviour changes, and nothing a user runs changes, so no docs outside `docs/development/` change. [Commits, releases and CI](../releases-and-ci.md) gains the requirements files and how to refresh them.
- **Unverified until CI runs:** every workflow change, Dependabot's handling of the new entries, Trivy scanning an arm64 image on an amd64 runner, and `pip install --no-build-isolation` on each runner's pip. The requirements files themselves were checked locally by installing each into a throwaway folder with `--require-hashes`, for each Python and platform they serve.
- **`requirements/*` is an Ask path** in `scripts/check_change.py`, so a hand edit to a lock is Ask tier like the workflows (the owner's standing rule that the checks only get stricter).
- **For the owner:** GitHub's newer [workflow dependency lockfile](https://docs.github.com/api/article/body?pathname=/en/actions/reference/security/secure-use), which the secure use reference now calls "the strongest protection available, and supersedes SHA pinning", as a later change.
