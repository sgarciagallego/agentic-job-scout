<!-- Diátaxis: explanation -->
# 0017. Git in the image, and a check that the image runs

## Status

Accepted, 2026-12-22

## Context

Two faults were seen in the published 5.0.0 image on a server install. Both were reproduced on 2026-12-22 by building the unchanged `Dockerfile` with `CLAUDE_CODE=0` and `CLAUDE_CODE=1`.

**Finding new companies never works.** `discover.registry` downloads the employer registry with `git clone`, and the image has no git. So `rolecrawl discover` stops with "Finding new companies needs git, which is missing where rolecrawl runs". A scheduled run logs a warning and carries on with the companies it has. The README lists Git as required, but the image never installed it.

**Every start of Python prints a traceback.** The `Dockerfile` deletes setuptools by naming its folders, `_distutils_hack` among them. It misses `distutils-precedence.pth`, which setuptools also installs and which imports `_distutils_hack` at each start. Python prints "ModuleNotFoundError: No module named '_distutils_hack'" and continues. It fills the logs and hides real errors. It dates from pull request #25.

No check would have caught either one. CI never builds the image, and `publish-image.yml` builds and scans it but never runs it. Docker's [test before push](https://docs.docker.com/build/ci/github-actions/test-before-push.md) pattern, which that workflow follows, has a step that runs the image between the build and the push. Ours lacks it.

A change to the `Dockerfile`, `.github/` or `scripts/` is Ask tier (`ASK_PATHS` in `scripts/check_change.py`), so nothing is built until this note is accepted.

### What git costs

Measured on amd64 by adding a layer with Debian's `git` to each unchanged image:

| | API image | Claude Code image |
|---|---|---|
| Size before | 1,016 MB | 1,340 MB |
| Size after | 1,105 MB | 1,429 MB |
| Added | 89 MB, 9% | 89 MB, 7% |
| Trivy as `publish-image.yml` runs it (critical and high, with a fix) | Passes before and after | Passes before and after |

It brings seven packages: `git`, `git-man`, `perl`, `perl-modules-5.40`, `libperl5.40`, `liberror-perl` and `libgdbm-compat4t64`. With that layer, `discover --dry-run` downloaded 37,076 registry rows in about five seconds, and a PDF still printed.

Trivy also lists four high vulnerabilities in these packages that Debian has not fixed. The release scan ignores those by design. None is in a feature `discover` uses, which is a plain clone and a sparse checkout of one fixed repository:

| Vulnerability | Needs |
|---|---|
| CVE-2026-111760, git | `git clone --recurse-submodules` |
| CVE-2026-105437, git | A merge of files from a hostile repository |
| CVE-2026-114466, git | `git fast-import` or `git fast-export` |
| CVE-2026-9538, perl | Reading a hostile archive with Perl's `Archive::Tar` |

Once Debian fixes one, the weekly dependencies audit reports it, and the image is rebuilt.

### Options for the registry

| Option | For | Against |
|---|---|---|
| A. Install Debian's `git` | One word in the `Dockerfile`. The container then does what a desktop does | 89 MB, and the vulnerabilities above |
| B. Download GitHub's archive with `common.get` and `tarfile` | No new package, and no git needed on any system | New fetching code that unpacks an outside archive. The archive is 32 MB today, and `MAX_BODY` stops at 50 MB. Too much for a patch release |
| C. Leave discovery out on servers, and say so | Nothing to install | A server never finds a new company |

## Decision

We will make these changes in one `fix(image)` pull request, for 5.0.1.

1. **Install git (option A).** Add `git` to the `apt-get install --no-install-recommends` line, with its reason in the comment above. Its version follows Debian's security updates, as Chromium's does.
2. **Let pip remove setuptools.** Replace the list of its folders with `pip uninstall --yes setuptools pip`. pip removes every file it recorded for a package, the `.pth` file included. In the pinned base image with `setuptools` 84.2.1, that left nothing of either, and Python started with nothing on stderr. `ensurepip` is part of Python, so it is still deleted by name.
3. **Run the image before it is published.** A new `scripts/check_image.sh <image>` fails unless `git`, `chromium`, `pdfinfo`, `pdftotext`, `node` and `rolecrawl` are found, `rolecrawl --help` exits 0, and `python3 -c pass` prints nothing on stderr. It uses no network and no Claude. `publish-image.yml` runs it on both images and both architectures, after each build and before its scan.
4. **Run it on pull requests too.** A release is already tagged when `publish-image.yml` starts, so a failure there is late. A new workflow, `image.yml`, builds both images for amd64 and runs the script. It starts only when a pull request changes the `Dockerfile`, `.dockerignore`, `requirements/image.txt`, `deploy/install-claude-code.py`, the script or itself. It has read-only permissions and pushes nothing. It is not a required check, because a required check that a path filter skips would block every other pull request. So no repository setting changes.
5. **Keep both faults out with tests.** `tests/test_packaging.py` will check that the `Dockerfile` installs git and removes setuptools through pip, and that each build in `publish-image.yml` is checked before its scan.

The pull request will show the script failing on the published 5.0.0 image, then passing on the new one.

The summary, which becomes the changelog line: `fix(image): find new companies on a server, and stop a Python error at every start`.

Checked against the [dependencies, workflows and releases checklist](../checklists/dependencies-and-releases.md), the [fetching checklist](../checklists/fetching.md) and the [documentation checklist](../checklists/documentation.md). The registry request itself does not change.

### Acceptance criteria

- `git --version` works in both images as the image's own user.
- `discover --dry-run` in the container downloads the registry.
- Python and `rolecrawl` start with nothing on stderr from Python itself.
- A CV still prints to PDF.
- `check_image.sh` fails on 5.0.0 and passes on the new images, and both workflows run it.
- Trivy, with the release's settings, passes.
- The docs below are changed.

## Consequences

- Discovery works on a server from 5.0.1. The first run there reads tens of thousands of job boards, for up to 40 minutes, as a desktop's first run does.
- The images grow by 89 MB, and git and Perl become packages to keep patched.
- A release takes slightly longer. A pull request that changes the image waits for two builds.
- Nobody has to do anything but pull the new image, so it is not a breaking change.
- Docs: `deployment.md` names git among what the image carries. [Commits, releases and CI](../releases-and-ci.md) describes the script and `image.yml`.
- Not yet known: the size and the scan on arm64, which were not measured, and how long the new workflow takes on GitHub's runners.
- Option B stays open for a later release, if the size or git's vulnerabilities matter more than they do now.
