<!-- Diátaxis: explanation -->
# 0004. Every dependency the builds fetch is pinned and checked

## 🚦 Status

Accepted, 2026-12-21

## 🧩 Context

CI, the published package and the container image install Python packages, container images and actions from outside. An unpinned one can change under the project with no commit. A file that nobody checks can be replaced. A version copied by hand into a workflow goes stale, because nothing moves it.

The guidance is settled:

- **pip** offers "Hash-checking mode, by passing `--require-hashes`" ([secure installs](https://raw.githubusercontent.com/pypa/pip/main/docs/html/topics/secure-installs.md)). It cannot check a local folder.
- **Docker** says that by pinning to a digest, "you're guaranteed to always use the same image version" ([build best practices](https://docs.docker.com/build/building/best-practices.md)).
- **zizmor** "recommends a cooldown of seven days by default" ([`dependabot-cooldown`](https://docs.zizmor.sh/audits/#dependabot-cooldown)). Dependabot waits three days when nothing is set.
- **zizmor** ([`template-injection`](https://docs.zizmor.sh/audits/#template-injection)) **and GitHub** ([secure use](https://docs.github.com/api/article/body?pathname=/en/actions/reference/security/secure-use)) want values passed to a script through `env:`. That includes ones that cannot carry code today, such as a commit's SHA.

pip has no command that writes a file of hashes. pip-tools and uv have one, and both read the hashes from PyPI's [JSON API](https://raw.githubusercontent.com/pypi/warehouse/main/docs/user/api/json.md).

## 🎯 Decision

We will pin and check everything that the builds fetch:

- **Python packages** come from a file in `requirements/`, with every version pinned and every file hashed. `scripts/lock_requirements.py` writes these files, on the standard library and pip alone.
- **The project itself** is installed without its dependencies and without an isolated build, because pip cannot hash a folder.
- **Images and actions** are pinned to a digest or a commit SHA.
- **Values reach a workflow's script through `env:`,** never as an expression inside it.
- **Dependabot moves the pins,** seven days after a release. Security updates do not wait.
- **Each architecture's image is built and scanned before anything is pushed.** The push then reuses those builds. arm64 is built under QEMU.

[Commits, releases and CI](../releases-and-ci.md) holds the rules, and says what is not pinned.

We rejected:

- **pip-tools and uv.** They write the same kind of file, but each is a new development tool.
- **Pinning pip itself.** It comes with `actions/setup-python`, which is pinned.
- **GitHub's lockfile for workflows.** GitHub calls it "the strongest protection available" ([secure use](https://docs.github.com/api/article/body?pathname=/en/actions/reference/security/secure-use)). Pinning each action to a commit SHA without it is a project choice.

This was checked against the [dependencies, workflows and releases checklist](../checklists/dependencies-and-releases.md).

## 📈 Consequences

- Every build installs the Python packages that were reviewed. A file changed on PyPI stops the build.
- Debian's packages in the image are not pinned. A build gets whatever version Debian ships that day.
- When a package gains a new dependency, CI fails until someone runs the script again.
- A release takes longer, because arm64 is built before the push.
- `requirements/` is an Ask path, so a hand edit to a lock is Ask tier too.
- Nothing changes for someone who runs rolecrawl.
