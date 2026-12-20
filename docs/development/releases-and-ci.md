# Commits, releases and CI

Read this before writing a commit, changing a workflow or making a release.

## Commit messages

Commits follow [Conventional Commits 1.0](https://www.conventionalcommits.org/en/v1.0.0/) with commitlint's [`config-conventional`](https://github.com/conventional-changelog/commitlint/tree/master/%40commitlint/config-conventional) rules. `scripts/check_commit_msg.py` checks them as a commit-msg hook, and CI checks every commit in a pull request.

```text
fix(gate): keep remote roles that a board tags Hybrid

Ashby marks some remote roles Hybrid when the office is optional, so the
gate dropped them. The workplace field is now read with the advert's wording.
```

- **The type** is one of `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`, `revert`, `style` or `test`, in lowercase.
- **The scope** is the module or area, in lowercase: `gate`, `init`, `cli`, `release`.
- **The summary** doesn't start like a sentence (`add …`, not `Add …`) and has no full stop. The whole header is at most 100 characters.
- **The body** says why, after a blank line, with no line over 100 characters.
- **A breaking change** gets `!` after the type or scope, and a `BREAKING CHANGE:` footer saying what the user must run, such as `./rolecrawl init`.

A `feat` or `fix` summary becomes a line in the changelog, so write it for someone using the tool.

## Releases

[release-please](https://github.com/googleapis/release-please) keeps a release pull request open, updated on every push to `main`.

| Commit type | Version change | Changelog section |
|---|---|---|
| `fix` | Patch: 2.0.1 to 2.0.2 | Fixed |
| `feat` | Minor: 2.0.1 to 2.1.0 | Added |
| `perf`, `revert` | Patch | Changed |
| `!` or `BREAKING CHANGE:` | Major: 2.0.1 to 3.0.0 | Its type's section, marked breaking |
| `docs`, `refactor`, `test`, `build`, `ci`, `chore`, `style` | None on their own | Left out |

Merging the release pull request bumps `pyproject.toml` and `.release-please-manifest.json`, writes the `CHANGELOG.md` entry, tags `vX.Y.Z` and publishes the GitHub Release. Nobody edits `CHANGELOG.md` by hand. Settings are in `release-please-config.json`.

The workflow uses the `RELEASE_PLEASE_TOKEN` secret, a fine-grained token for this repository only (Contents and Pull requests: read and write). A pull request opened with the default token starts no workflows, so without it CI wouldn't run on the release pull request.

## CI

`.github/workflows/ci.yml` runs on every push to `main` and every pull request:

| Job | Checks |
|---|---|
| Lint and types | Ruff and mypy, at the versions Fedora installs, so CI and the hooks agree |
| Tests | `python -m unittest` on Python 3.12 to 3.15, the versions `requires-python` and the classifiers name |
| Install the wheel | `pip install .`, then the command and every shipped file, from outside the clone |
| Commit messages | Every commit in a pull request |

When a new Python is released, add it to the matrix and the classifiers together; a test checks they match.

## The container image

`.github/workflows/publish-image.yml` builds the image from the `Dockerfile` when a release is published, and pushes it to GitHub's registry:

| Image | For |
|---|---|
| `ghcr.io/sgarciagallego/rolecrawl:<version>` | The Anthropic API |
| `ghcr.io/sgarciagallego/rolecrawl:<version>-claude-code` | A Claude subscription: the same image with the Claude Code CLI (`CLAUDE_CODE=1`) |

Each also gets `<major>.<minor>`, `<major>` and `latest` tags, from [docker/metadata-action](https://github.com/docker/metadata-action)'s semver patterns. The job has `packages: write` and nothing else beyond reading the code.

- **It needs the release to start it.** A release published with the default token starts no workflows, so this relies on the `RELEASE_PLEASE_TOKEN` secret, as CI on the release pull request does. Without it, run the workflow by hand with the tag.
- **The first image is private.** GitHub makes a new package private. Once, under the repository's Packages, open it and set its visibility to public, or `docker pull` asks for a login.

## Workflow security

Workflows follow [GitHub's security hardening guide](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions), and the audits of [zizmor](https://docs.zizmor.sh/audits/):

- **Pin every action to a full commit SHA**, with its version in a comment: `actions/checkout@3d3c42e… # v7.0.1`. A tag can be moved; a SHA can't.
- **Grant the least the job needs.** `permissions` is read-only, or empty at the top of a workflow, with any writes granted to the one job that needs them.
- **Leave no token behind.** Every checkout sets `persist-credentials: false` unless the job pushes.
- **Keep actions current** with [Dependabot](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/keeping-your-actions-up-to-date-with-dependabot): `.github/dependabot.yml` opens one grouped pull request a week, titled `ci(deps): bump …`, and updates both the SHA and the version comment.

## The repository

- **Rulesets:** "Protect main" stops `main` being deleted or force-pushed. "Protect release tags" stops a `v*` tag being deleted, moved or force-pushed.
- **Issues** use the forms in `.github/ISSUE_TEMPLATE/`, which ask people to leave out their settings and anything personal. Blank issues are off.
- **Security problems** go through private vulnerability reporting, as [SECURITY.md](../../SECURITY.md) describes.
