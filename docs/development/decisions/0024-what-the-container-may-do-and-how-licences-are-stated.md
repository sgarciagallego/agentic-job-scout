<!-- Diátaxis: explanation -->
# 0024. What the container may do, and how licences are stated

## 🚦 Status

Accepted, 2026-12-22

## 🧩 Context

**Rights.** On a server, rolecrawl runs in one container. It prints CVs and letters with Chromium, whose own sandbox cannot start there. So the container is the only boundary around a browser that opens pages made from adverts and Claude's answers. Docker advises users "to remove all capabilities except those explicitly required for their processes" ([Docker Engine security](https://docs.docker.com/engine/security.md)).

**Processes.** rolecrawl is the first process in the container. Linux gives that process every process whose parent has ended, and rolecrawl never clears them away. Each PDF leaves five. A limit counts them, and counts threads too.

**Licences.** rolecrawl's code is MIT. The package also carries lists from others, under CC BY 4.0 and CC0. The images add Python packages, Debian's programs and, in one of them, Claude Code, which is Anthropic's under its own terms. Two fields can say so:

- The package's `License-Expression` applies to the file that holds it, "not the project overall" ([core metadata](https://packaging.python.org/en/latest/_sources/specifications/core-metadata.rst.txt)).
- An image's `licenses` label names the licences "under which contained software is distributed" ([OCI annotations](https://raw.githubusercontent.com/opencontainers/image-spec/main/annotations.md)).

## 🎯 Decision

We will give the container only what a run needs, and state the licence of everything we publish.

**The `rolecrawl` service in `deploy/compose.yaml`:**

- **It has no capabilities, and no program in it can gain rights** (`cap_drop`, `no-new-privileges`). It runs as an ordinary user, so it needs none.
- **It has an init** (`init: true`), which clears ended processes away. A limit on processes is never set without one, and a test checks that.
- **It has a limit of 2048 processes and threads.** That is about twice what the default settings can need at once. [Folders](../../deployment.md#folders) has the sum, and says when to raise it.

**Licences:**

- **The package names each licence it carries:** `MIT AND CC-BY-4.0 AND CC0-1.0`.
- **An image is labelled `MIT AND LicenseRef-bundled-software`.** The one with Claude Code adds `LicenseRef-Claude-Code`. SPDX gives `LicenseRef-` for a licence outside its list ([SPDX expressions](https://raw.githubusercontent.com/spdx/spdx-spec/development/v3.0.1/docs/annexes/spdx-license-expressions.md)). `publish-image.yml` sets the label for each image, because the default is the repository's licence alone.
- **The pages say it in words.** [Licences in the image](../../deployment.md#licences-in-the-image) says whose Claude Code is, and links Anthropic's page. Which of its terms apply depends on the reader's plan, so the page names no single one.

We rejected:

- **A limit on memory.** What a draft needs differs between machines, and one set too low would stop it.
- **A read-only file system.** The watcher and Claude Code write outside the mounted folders, and what they need there is not known in full.
- **The same limits on the `documents` service.** nginx starts as root and needs some capabilities.
- **Naming every Debian licence in the label.** There are hundreds of packages, and the list changes with each build. Each package keeps its own notice in the image.

This was checked against the [dependencies](../checklists/dependencies-and-releases.md) and [documentation](../checklists/documentation.md) checklists.

## 📈 Consequences

- **None of this is breaking.** A `compose.yaml` copied earlier keeps working without the limits. To have them, a user copies four lines.
- **A program that starts others without end is stopped** before it takes the whole server.
- **The limit can be too low for someone.** A person who raises `draft_workers` far must raise it too. A new kind of work that runs at the same time changes the sum on the page.
- **A licence scan no longer reads MIT alone.** One that knows only SPDX's list will ask about the `LicenseRef-` names, and the page answers.
- **A list under a new licence changes the package's expression.** Whoever adds it must change `pyproject.toml` with it.
- **An image built at home has the label without Claude Code's name,** even with `CLAUDE_CODE=1`, as a `Dockerfile` label cannot follow that choice simply.
