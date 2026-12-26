<!-- Diátaxis: reference -->
# The container

For contributors, and for anyone who runs it with Podman. It says what the container may do, how it was tested, and which licences are in the image. [Running on a server](../deployment.md) is the guide to setting it up.

<a id="what-is-tested"></a>

## 🧪 What is tested

Before a release is published, its images are built and started on Linux, for Intel and AMD (`amd64`) and for ARM (`arm64`). No automatic check uses Podman. It was tried by hand, on Fedora with SELinux on: see [Podman](#podman).

<a id="try-a-change-in-it"></a>

## 🔬 Try a change in it

The tests run on a computer, and some of what rolecrawl says is wrong only in a container. So try a changed command, question or message in the image too. This puts your code over the image's, and keeps everything in one new folder:

```sh
mkdir -p /tmp/try/{config,profile,data,documents,vault}
docker run --rm -it --user "$(id -u):$(id -g)" --network none \
  -v "$PWD/src/rolecrawl:/usr/local/lib/python3.13/site-packages/rolecrawl:ro" \
  -v /tmp/try/config:/config -v /tmp/try/profile:/profile -v /tmp/try/data:/data \
  -v /tmp/try/documents:/documents -v /tmp/try/vault:/vault \
  ghcr.io/sgarciagallego/rolecrawl:latest init
```

Try it on a setup from an older version as well, as most people who meet a change have one. In the container, look for these four:

| Look for | In the code |
|---|---|
| A command that cannot be typed as it is printed | `files.program()` gives it, never a literal |
| A file or folder that goes when the container does | `files.shared_with_server()` says which stay |
| A path that means nothing on the server | `files.on_server()` says where it is there |
| A step only a desktop has, such as dragging a file, signing in or installing | `systems.in_image()` tells the two apart |

In a test, `support.in_the_container()` stands in for all of this.

<a id="podman"></a>

## 📦 Podman

Podman without root needs three things Docker does not:

- **A Compose program.** `podman compose` [only passes the work on](https://docs.podman.io/en/latest/markdown/podman-compose.1.html) to `docker-compose` or `podman-compose`, so install one. On Fedora: `sudo dnf install podman-compose`.
- **Your user inside the container, and a label on each folder.** Without them it cannot write to your folders, and setup stops with "cannot be written to".
- **The health check in the Compose file.** The image is in the OCI format, for which Podman does not read the check. Without it, `podman ps` never says `healthy`.

Save this as `compose.override.yaml` beside `compose.yaml`. Then use `podman compose` wherever [Running on a server](../deployment.md) says `docker compose`.

```yaml
services:
  rolecrawl:
    userns_mode: "keep-id:uid=1000,gid=1000"
    volumes:
      - ./config:/config:z
      - ./profile:/profile:z
      - ./data:/data:z
      - ${VAULT_DIR}:/vault:z
      - ${DOCUMENTS_DIR:-./documents}:/documents:z
    healthcheck:
      test: ["CMD", "python3", "-c", "import os,sys,time; sys.exit(time.time() - os.path.getmtime('/data/state/rolecrawl/logs/watch.alive') > 120)"]
      interval: 60s
      timeout: 5s
      start_period: 30s
  documents:
    volumes:
      - ${DOCUMENTS_DIR:-./documents}:/usr/share/nginx/html:ro,z
      - ./src/deploy/documents.conf:/etc/nginx/conf.d/default.conf:ro,z
      - ./profile/fonts:/fonts:ro,z
```

With this file your own folders keep your user as their owner, whatever your ID is, so leave `PUID` and `PGID` unset.

`:z` changes the SELinux label of the real files, so that containers may use them. What each choice costs:

| Choice | Cost |
|---|---|
| `:z` | Any container on the machine that can reach the folder may use it. The documents server and a sync container need that |
| `:Z` | Only this container may use the folder, so the documents server and a sync container are shut out |
| `label=disable` in `security_opt` | No labels change, but SELinux no longer separates this container from the rest of the machine. Not advised |

Never put `:z` or `:Z` on your home folder or a system folder: [other programs may stop working](https://docs.podman.io/en/latest/markdown/podman-run.1.html). `VAULT_DIR` must be a folder of its own.

This was tried with Podman 6.2.1 and podman-compose 1.6.0: setup, the watcher, its health, a PDF and the documents server. The image was built with `podman build`. A run with an AI was not, nor was `docker-compose` as the Compose program.

<a id="what-the-container-may-do"></a>

## 🔒 What the container may do

`compose.yaml` starts the `rolecrawl` service with no Linux capabilities, and no program in it can gain more rights than it started with. The browser that makes the PDFs has no sandbox of its own there, so the container is what holds it. If you copied `compose.yaml` before they were in it, add its `init`, `cap_drop`, `security_opt` and `pids_limit` lines to yours. Then run `docker compose up -d`. Never add `pids_limit` without `init`: each PDF would leave processes behind until no more could start.

`pids_limit` stops a program that starts others without end. It counts threads too, and 2048 leaves about twice the room the default settings need. If you set `draft_workers` above 6, raise `pids_limit` by 250 for each one more.

<details>
<summary>How many processes and threads the default settings need</summary>

| At the same time | Processes and threads |
|---|---|
| Three PDFs, one for each of the three `draft_workers` | 500, measured on 16 processor cores |
| With a Claude plan, four Claude Code processes: three for the daily run's reviews or research, one for an advert you add. An AI with a key has none | 180, allowing 45 each |
| The watcher and the daily run, with the job boards read in parallel | About 30 |
| A draft you start by hand | 170 |

That is about 900. A browser starts about one more thread for each extra core, which adds about 200 with 64 cores.

</details>

<a id="how-claude-code-runs-in-it"></a>

## 🤖 How Claude Code runs in it

rolecrawl runs the unmodified Claude Code with your own token. Anthropic documents that use for scripts ([Claude Code authentication](https://code.claude.com/docs/en/authentication)).

Keep the token in `.env`. rolecrawl never passes an `ANTHROPIC_API_KEY` left there to Claude Code. If `.env` also sets `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS`, rolecrawl leaves those out too. Claude Code then stops going through that gateway, so remove the key if it should use it. If Claude is signed out, that stop also says a key is set. So does `./rolecrawl init`, if you run it in the container. Each call to Claude Code skips your Claude Code user settings (`~/.claude/settings.json`), so a token put there is never read. Each call starts in an empty folder in the container's `/tmp`, removed when it ends ([What Claude Code is given](ai-calls.md#what-claude-code-is-given)).

<a id="licences-in-the-image"></a>

## 📄 Licences in the image

rolecrawl's own code is under the [MIT licence](../../LICENCE), and its data lists keep the licences given in [Data sources and terms](../data-sources.md#credits). The two fonts it comes with, Public Sans and Newsreader, are under the [SIL Open Font License](https://openfontlicense.org/open-font-license-official-text/). Python, the Python packages, Chromium, Node.js, git, Poppler and the other Debian packages each keep their own. The image whose tag ends in `-claude-code` also holds Claude Code, unmodified. Claude Code is Anthropic's, not part of rolecrawl and not under the MIT licence: "© Anthropic PBC. All rights reserved." Your use of it is under [Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance). rolecrawl is not made or endorsed by Anthropic.
