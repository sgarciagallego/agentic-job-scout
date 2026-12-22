<!-- Diátaxis: explanation -->
# 0017. Git in the image, and a check that the image runs

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

Some faults in an image show only when it runs:

- **A missing program.** `discover` downloads the employer registry with `git clone`. Without git, a server never finds a new company.
- **An error at every start of Python.** Deleting setuptools by naming its folders misses `distutils-precedence.pth`, which imports one of them at each start. That error fills the logs and can hide a real one.

Only a check that runs the image before it is published catches them. Docker's guide has a step that runs an image between its build and its push ([test before push](https://docs.docker.com/build/ci/github-actions/test-before-push.md)).

## 🎯 Decision

We will install git, and run every image before it is published.

- **The image installs Debian's git,** without a pinned version, as it does Chromium.
- **pip removes setuptools and then itself.** pip knows every file that it installed, where a list kept by hand can miss one.
- **`scripts/check_image.sh` runs each image** after its build and before its scan and push. It looks for the programs that rolecrawl needs, and for an error when Python starts.
- **`image.yml` does the same on a pull request that changes the image.** A release is already tagged when its image is built, so a fault found then is late.

[Commits, releases and CI](../releases-and-ci.md) describes both workflows.

We rejected:

- **Downloading the registry as an archive.** It needs no git, but it does need new code to unpack a file from outside. The archive is about 32 MB, and rolecrawl refuses a download over 50 MB. This stays open, if git's size or its vulnerabilities come to matter more.
- **Leaving discovery out on servers.** A server would then never find a new company.
- **Making the check a required one.** A path filter skips it on most pull requests, and a required check that is skipped blocks the merge.

This was checked against the [dependencies](../checklists/dependencies-and-releases.md), [fetching](../checklists/fetching.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- A container finds new companies as a desktop does. The user only has to pull the new image.
- The image grows by less than a tenth on amd64. arm64 is not measured.
- Git brings six more packages, Perl among them, and they need patching. The weekly audit reports a high vulnerability once it has a fix.
- One vulnerability in git, CVE-2026-111760, needs a clone with submodules. So `discover` must never clone them.
- The check downloads no registry and prints no PDF, so a fault in either can still get through.
