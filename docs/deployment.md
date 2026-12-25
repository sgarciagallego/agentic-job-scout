<!-- Diátaxis: how-to -->
[Guides](README.md) › [Keep it running](README.md#keep-it-running) · Go to the part you need

# Running on a server

For setup on your own computer, see the [README](../README.md). This page is for a machine that is always on, so the daily run and the board keep going while your computer sleeps. It can be a rented server, a home server or an old laptop, with a terminal you can open on it. You need no knowledge of rolecrawl first, and only a little of Docker, which runs a program and all it needs as one container.

One container does both jobs: `rolecrawl watch --runs` starts the daily run at `run_times` and acts when you move a card.

**What is tested.** Before a release is published, its images are built and started on Linux, for Intel and AMD (`amd64`) and for ARM (`arm64`). No automatic check uses Podman. It was tried by hand, on Fedora with SELinux on: see [Podman](#podman).

| To | Go to |
|---|---|
| Set it up | [What you need](#what-you-need) · [Quick start](#quick-start) · [Folders](#folders) · [Settings on a server](#settings-on-a-server) · [The AI on a server](#the-ai-on-a-server) · [Moving from your own computer](#moving-from-your-own-computer) |
| Reach your notes and documents | [The vault](#the-vault) · [Documents](#documents) · [Adding an advert by hand](#adding-an-advert-by-hand) |
| Look after it | [Pause the daily runs](#pause-the-daily-runs) · [Spend](#spend) · [Alerts](#alerts) · [Updating](#updating) |

<a id="what-you-need"></a>

## 📦 What you need

| What | Why |
|---|---|
| Docker with Compose, or Podman with a Compose program | The image carries Python, Chromium (for PDFs), poppler, Node and git (to find new companies). With Podman, make the file under [Podman](#podman) before the quick start's step 3 |
| Room on the disk | The image takes about 1.1 GB, or about 1.4 GB with Claude Code in it, on `amd64` |
| An AI | A key for any of [the AIs](choosing-an-ai.md), a token for your Claude plan, or a model on a computer of yours. See [The AI on a server](#the-ai-on-a-server) |
| Your vault as real files on the server | rolecrawl reads and writes Markdown files. See [The vault](#the-vault) |

<a id="quick-start"></a>

## 🚀 Quick start

1. **Make a folder for it and get the code.** Your settings and data live in this folder, beside the clone, not in it.

   ```sh
   mkdir ~/rolecrawl && cd ~/rolecrawl
   git clone https://github.com/sgarciagallego/rolecrawl.git src
   cp src/deploy/compose.yaml .
   cp src/deploy/.env.example .env && chmod 600 .env
   mkdir -p config profile data documents
   ```

2. **Edit `.env`:** your vault's folder, your time zone, and the key of your AI. Each line has a comment. For the time zone, use a name such as `America/New_York`, from [the list of time zones](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones). It decides when `run_times` are, and which day it is in [the dates rolecrawl writes](reference.md#which-day-it-writes).

3. **Get the image and run the setup.** To pull a published image instead of building, set `ROLECRAWL_IMAGE` in `.env` and replace `docker compose build` with `docker compose pull`. The setup asks the same questions as on a desktop, your AI among them. Answer with paths as the container sees them ([Folders](#folders)): `/vault` for the notes, `/profile` for your evidence and master CV.

   ```sh
   docker compose build
   docker compose run --rm rolecrawl init
   ```

   Setup offers no schedule here, as the container starts the runs itself.

4. **Fill in your evidence and master CV** in `profile/`. Setup creates a template of each.

5. **Try the pipeline on ten adverts.**

   ```sh
   docker compose run --rm rolecrawl run --no-discover --limit 10
   ```

6. **Choose when the first full run starts, then start the container.** If a time in `run_times` has already passed today, and today is one of your `run_days`, a full run starts at once. The run you tried by hand does not count as that day's.

   The first full run is the largest. It looks for more companies for up to 40 minutes, then has the AI review up to 100 adverts (`max_reviews_per_run`). That is about 110 calls: with a Claude plan they come out of its limits, and with a key [they cost money](choosing-an-ai.md#choose-in-a-minute).

   To wait for the next day, start the container before the first of today's `run_times`, or after midnight. You can also set `run_times` to a time still to come. For a smaller first run, set `max_reviews_per_run` lower.

   ```sh
   docker compose up -d
   ```

7. **Check that it works.** `docker compose ps` says `healthy` once the watcher has looked at the board. Then move one card to To draft in Obsidian, and watch it go through Drafting to Ready to apply.

`docker compose ps` says `unhealthy` when the watcher has not read every card for about five minutes, or could not write that it did. A note that cannot be read and a full disk both do that. So does a vault that is away, or that cannot be read or written to, as no card is acted on then. `docker compose logs` says which.

The watcher keeps running, and Docker leaves it so, as it [restarts a container that stops](https://docs.docker.com/engine/containers/start-containers-automatically/). Mend the cause, and the container is `healthy` again within a minute or two. For a vault that cannot be written to, that is [who owns the folders](#folders), and a restart changes nothing.

One cause does need a restart: a vault on a drive that was connected after the container started. The container still sees the empty folder that was there before, as [a mount made later does not reach it](https://docs.docker.com/engine/storage/bind-mounts/#configure-bind-propagation). Run `docker compose restart rolecrawl` once the drive is there.

To see what the watcher does, run `docker compose logs -f`. It shows everything the container prints, results and messages alike, as `docker logs rolecrawl` does. The same lines are kept in `data/state/rolecrawl/logs/watch.log`, and each run's in `pipeline.log` beside it.

<a id="folders"></a>

## 📁 Folders

| Folder beside `compose.yaml` | In the container | Holds |
|---|---|---|
| `config/rolecrawl/` | `/config/rolecrawl/` | `config.toml`, and `secrets.toml` if you use one |
| `profile/` | `/profile/` | Your master CV and its `fonts/`, and anything else your settings point at, such as writing guides |
| `data/` | `/data/` | Everything rolecrawl saves: job boards, verdicts, seen adverts, spend, logs |
| `VAULT_DIR` in `.env` | `/vault/` | The notes |
| `documents/` | `/documents/` | Drafted documents, if you set `documents_dir = "/documents"`. See [Documents](#documents) |
| `.env` | environment | Your key or token, time zone and vault path. Private: `chmod 600` |

**Back up** `config/`, `profile/`, `data/`, `documents/`, `.env` and `compose.yaml`, and the vault's folder too. Sync is no backup, as a deletion syncs as well. `.env` holds a secret, your key or token, and so does `secrets.toml`. Keep the copy where only you can read it.

**Who owns the folders.** The container runs as user and group 1000, and all five folders must belong to the user it runs as. If one does not, rolecrawl cannot save there. `id` shows your own IDs.

- **Your IDs are 1000:** there is nothing to set.
- **You have another ID:** build the image yourself. Leave `ROLECRAWL_IMAGE` unset in `.env`, set `PUID` and `PGID` to your IDs, then run `docker compose build` and `docker compose up -d`.
- **You use a published image:** it always runs as user 1000, whatever `PUID` says. The folders must belong to user 1000.

`ls -ln` lists the owner of each folder as a number. This gives the four beside `compose.yaml` to another owner. Do the same for the vault's folder if it needs it:

```sh
sudo chown -R <user ID>:<group ID> config profile data documents
```

Files you edit from every device, such as `Evidence.md` and your writing guides, can live in the vault instead of `profile/`. Point `evidence_file` and `writing_guides` at their `/vault/...` paths, and the server always reads the current version.

<a id="podman"></a>

### Podman

Podman without root needs three things Docker does not:

- **A Compose program.** `podman compose` [only passes the work on](https://docs.podman.io/en/latest/markdown/podman-compose.1.html) to `docker-compose` or `podman-compose`, so install one. On Fedora: `sudo dnf install podman-compose`.
- **Your user inside the container, and a label on each folder.** Without them it cannot write to your folders, and setup stops with "cannot be written to".
- **The health check in the Compose file.** The image is in the OCI format, for which Podman does not read the check. Without it, `podman ps` never says `healthy`.

Save this as `compose.override.yaml` beside `compose.yaml`. Then use `podman compose` wherever this page says `docker compose`.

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

### What the container may do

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

<a id="settings-on-a-server"></a>

## 🔧 Settings on a server

| Setting | Value |
|---|---|
| `ai_provider` | The name of your AI, to match the key in `.env`. A file that has `claude_backend` instead can keep it |
| `monthly_budget` | With a key, a number of dollars, such as `20` to start with. Set one: 0 means no limit |
| `vault` | `"/vault"` |
| `evidence_file`, `master_cv` | Paths under `/profile/`, or under `/vault/` |
| `writing_guides`, `prose_check` | Paths under `/profile/` or `/vault/` |
| `secrets_file` | `"/config/rolecrawl/secrets.toml"`, if you use one |
| `documents_dir`, `documents_url` | See [Documents](#documents) |
| `notify_url`, `heartbeat_url` | See [Alerts](#alerts) |

`run_days` and `run_times` are read by the watcher itself. In a container, `rolecrawl schedule` installs nothing, and `rolecrawl schedule --show` says whether the runs are on. The watcher uses a change to `config.toml` a few seconds after you save it. After changing `.env`, run `docker compose up -d`: a restart [does not read changed environment variables](https://docs.docker.com/reference/cli/docker/compose/restart/).

<a id="pause-the-daily-runs"></a>

## 💤 Pause the daily runs

You can stop the scheduled runs and still move cards. The watcher goes on adding, drafting and archiving, and these still use the AI.

1. In `compose.yaml`, add a `command` line to the `rolecrawl` service:

   ```yaml
   services:
     rolecrawl:
       command: ["watch"]
   ```

2. Start the container again. A run in progress is cut off:

   ```sh
   docker compose up -d
   ```

3. Check it. After a minute, this says "Scheduled runs are paused":

   ```sh
   docker compose exec rolecrawl rolecrawl schedule --show
   ```

While they are paused, `docker compose exec rolecrawl rolecrawl run` does one run.

**To resume,** take the `command` line out and run `docker compose up -d`. The container then uses its default command, `watch --runs`. If a time in `run_times` has already passed today, that day's run starts at once, as in the [quick start](#quick-start).

To stop everything, cards included, run `docker compose stop`.

<a id="claude-on-a-server"></a>
<a id="the-ai-on-a-server"></a>

## 🤖 The AI on a server

Any AI that takes a key works in either image, and so does a model on a computer of yours. One image also holds Claude Code, for a Claude plan.

| You have | In `config.toml` | In `.env` |
|---|---|---|
| A key | `ai_provider`, with the name of [your AI](choosing-an-ai.md#the-ais-one-by-one), such as `"openai"` | The key, under the name that AI uses, such as `OPENAI_API_KEY=...` |
| A Claude plan | `ai_provider = "claude-code"` | `CLAUDE_CODE_OAUTH_TOKEN=...` and `CLAUDE_CODE=1` |
| A model on a computer of yours | `ai_provider`, `review_model` and `ai_url` ([the steps](choosing-an-ai.md#use-a-model-on-your-own-computer)) | Its key, if you gave it one |

- **With a ChatGPT plan,** use a key from [OpenAI](choosing-an-ai.md#openai) here. Codex, the program that uses the plan, is in neither image.
- **`localhost` in `ai_url` is the container itself.** Give the address of the computer that runs the model.
- **After any change to `.env`,** a new key included, run `docker compose up -d`.

The AI can be out of reach: a key or token that no longer works, a usage limit, a spent budget. Then the run stops with the reason, cards wait in To draft, and you get one alert.

<a id="with-a-claude-plan"></a>

### With a Claude plan

1. On a computer where you are signed in to Claude Code, run `claude setup-token`. It makes a token that lasts a year ([Claude Code authentication](https://code.claude.com/docs/en/authentication)). Run it again to renew it.
2. In `.env`, put the token in `CLAUDE_CODE_OAUTH_TOKEN` and set `CLAUDE_CODE=1`. That adds Claude Code to the image you build.
3. Build it again with `docker compose build`. The published image whose tag ends in `-claude-code` has it already.

The work counts towards your plan's limits, shared with everything else you use Claude for. rolecrawl runs the unmodified Claude Code with your own token. Anthropic documents that use for scripts ([Claude Code authentication](https://code.claude.com/docs/en/authentication)). Your plan's limits assume ordinary, individual use ([Claude Code legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)). A daily run plus drafts sits within that for one person. For heavier use, such as several runs a day or reviewing hundreds of adverts each time, use a key.

Keep the token in `.env`. rolecrawl never passes an `ANTHROPIC_API_KEY` left there to Claude Code. If `.env` also sets `ANTHROPIC_BASE_URL` or `ANTHROPIC_CUSTOM_HEADERS`, rolecrawl leaves those out too. Claude Code then stops going through that gateway, so remove the key if it should use it. If Claude is signed out, that stop also says a key is set. So does `./rolecrawl init`, if you run it in the container. Each call to Claude Code skips your Claude Code user settings (`~/.claude/settings.json`), so a token put there is never read. Each call starts in an empty folder in the container's `/tmp`, removed when it ends ([What Claude Code is given](development/ai-calls.md#what-claude-code-is-given)).

<a id="licences-in-the-image"></a>

### Licences in the image

rolecrawl's own code is under the [MIT licence](../LICENCE), and its data lists keep the licences given in [Data sources and terms](data-sources.md#credits). The two fonts it comes with, Public Sans and Newsreader, are under the [SIL Open Font License](https://openfontlicense.org/open-font-license-official-text/). Python, the Python packages, Chromium, Node.js, git, Poppler and the other Debian packages each keep their own. The image whose tag ends in `-claude-code` also holds Claude Code, unmodified. Claude Code is Anthropic's, not part of rolecrawl and not under the MIT licence: "© Anthropic PBC. All rights reserved." Your use of it is under [Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance). rolecrawl is not made or endorsed by Anthropic.

<a id="moving-from-your-own-computer"></a>

## 🚚 Moving from your own computer

Do these in order, so no advert is reviewed twice and two machines never write to the vault at once:

1. On your computer, stop the schedule and the watcher: `./rolecrawl schedule --off`.
2. Follow the [quick start](#quick-start) on the server as far as building the image. Instead of running the setup, copy your `config.toml` to `config/rolecrawl/`. Change the settings listed under [Settings on a server](#settings-on-a-server). Copy your evidence, master CV and fonts to `profile/`.
3. Copy `~/.local/share/rolecrawl/` to `data/share/rolecrawl/` on the server, and `~/.local/state/rolecrawl/` to `data/state/rolecrawl/`. These hold the job boards your runs found and every advert already seen. On Windows they are elsewhere: see [Where your files live](reference.md#where-your-files-live).
4. If you kept drafts in `documents_dir`, copy each role's folder to wherever drafts will live on the server ([Documents](#documents)).
5. Start the container with `docker compose up -d`. Until your vault has synced to the server, the watcher waits, and `docker compose logs` says so. After the next time in `run_times`, `Status.md`, beside the tracker, shows that run.

Keep the old schedule off. To go back, stop the container before turning it on again.

<a id="the-vault"></a>

## 📓 The vault

rolecrawl needs the vault as a folder of Markdown files on the server. How it gets there depends on how you sync:

| You sync with | On the server |
|---|---|
| Syncthing, a network share, or git | Point the `/vault` mount at the synced folder |
| Obsidian Sync | Obsidian's headless client keeps a folder in step ([Obsidian Sync headless help](https://obsidian.md/help/sync/headless)) |
| Self-hosted LiveSync | The notes are in CouchDB as chunks, not files, so something must mirror them to a folder. See below |

For Self-hosted LiveSync, [Syncing your vault](vault-sync.md) has the steps. It also has the checks to make against a copy of your database before a second writer goes near the real one.

<a id="documents"></a>

## 📄 Documents

There are two places a drafted CV and cover letter can live on a server:

| Where | Setting | Reach them by | Suits |
|---|---|---|---|
| The role's folder in the vault | `documents_dir = ""` | Your sync tool, on every device | Reading PDFs offline in Obsidian. A copy sits on each device, and Obsidian shows the PDF but not the HTML |
| A folder on the server, outside the vault | `documents_dir` and `documents_url` | A browser, over your home network or VPN | One copy, on the server. PDF and HTML both open in any browser |

For the second, set `documents_dir = "/documents"` in `config.toml`, and start the small web server that ships in `compose.yaml`:

```sh
docker compose --profile documents up -d
```

It serves the `documents/` folder read-only on port 8085 (`DOCUMENTS_PORT` in `.env`), to this machine only. Set `DOCUMENTS_BIND=0.0.0.0` to open it to your home network and VPN. Each draft's HTML is sent with a Content Security Policy. So a draft shaped by a hostile advert cannot run a script, send a form or load anything from another site in your browser. It's a plain page of files with one folder per role. Set `documents_url` to its address, such as `http://your-server:8085`, and each role's `Application` note links there.

> [!WARNING]
> A CV carries your address and phone number, so keep this behind your VPN and off the public internet. Anyone on your home network can open it.

[The bin](undo.md#the-bin) is in the same folder. The page leaves its name out, but anyone who types its address can open what is there. If that matters, put it behind a reverse proxy that asks who they are.

To edit a draft, open the folder from your computer over SFTP or an SSH remote editor. Most file managers and editors can. Change the HTML and save. The watcher prints the PDF again and checks it.

<a id="adding-an-advert-by-hand"></a>

## ➕ Adding an advert by hand

You find an advert yourself and want it on the board. There are two ways:

- **From the board,** on any device that has your vault. [Add an advert from the board](operations.md#add-an-advert-from-the-board) has the steps, and you need no access to the server.
- **From a terminal on the server,** in the container that is already running:

  ```sh
  docker compose exec rolecrawl rolecrawl add <link>
  ```

It worked when a new card is on the board. [Adverts you add by hand](development/board-and-watcher.md#adverts-you-add-by-hand) says what happens in between.

<a id="spend"></a>

## 💰 Spend

| Layer | What it does |
|---|---|
| A limit on the site of your AI's maker, where it has one | Stops everything using that key |
| `monthly_budget` in `config.toml` | rolecrawl adds up its own calls and stops at this figure |
| `max_calls_per_day` in `config.toml` | rolecrawl counts its calls each day and stops at this number until midnight, whichever AI does the work |

The first two are for an AI with a key. Use both, as each stops what the others miss. `docker compose run --rm rolecrawl status` shows what this month has cost so far, and so does `Status.md`. The caps in `config.toml` (`max_reviews_per_run`, `max_research_per_run`) limit a single run.

What a month costs depends on the model, how many adverts pass the rules and how many roles you draft. [Choosing an AI](choosing-an-ai.md#choose-in-a-minute) has an estimate for each AI. A first budget to try is `20`. To estimate it with your own settings:

1. Set `monthly_budget`, so that a wrong guess has a limit.
2. Note this month's cost, then review ten adverts:

   ```sh
   docker compose run --rm rolecrawl status
   docker compose run --rm rolecrawl run --no-discover --limit 10
   ```

3. Run the first command again. Take the first total from the new one, and divide by the adverts reviewed. That is your cost for one advert, with the research for those that reached the board. If the run stopped, fix what it names and repeat it. Then divide by the adverts of both runs, as the new total covers both.
4. Multiply it by the adverts that pass your rules in a day, which the run note gives, and by your runs in a month. The first runs cost more, as every open advert is new to them.
5. Draft one role, and look at the total again. The difference is about what one draft costs.

rolecrawl counts with its own copy of each maker's prices, in `data/models.toml`, which says when it was read. [The AI's section](choosing-an-ai.md#the-ais-one-by-one) links the prices themselves.

For Claude with a key, two things in the Claude Console help:

- **Add no payment method.** When the credit runs out, requests stop, and nothing is charged.
- **Claim the credit of your plan,** if yours includes [monthly API credit](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers). That is in your Claude account's billing settings. Then make the key in the Console organisation it's linked to.

<a id="alerts"></a>

## 🔔 Alerts

Set `notify_url` to be told of new roles, of drafts that are ready and of anything that went wrong. Set `heartbeat_url` to be told when the runs themselves stop. [Alerts](alerts.md) has what each is sent and a recipe for ntfy, Home Assistant, chat webhooks and Healthchecks.io.

<a id="updating"></a>

## 🔄 Updating

Read the [release notes](../CHANGELOG.md) first. Then, in the folder that holds `compose.yaml`:

```sh
git -C src pull
docker compose build # or: docker compose pull, with ROLECRAWL_IMAGE set
docker compose up -d
```

Two kinds of update need one more step:

| The update | What to do |
|---|---|
| Changes the board, such as the To add column or the colours | Rewrite the tracker's views: `docker compose exec rolecrawl rolecrawl tracker` |
| Is a new major version, such as 5.0.0, which can hold a breaking change | Before `up`, stop the old container with `docker compose stop`. Then run `docker compose run --rm rolecrawl init`. It shows what it will convert, backs it up and asks |

In 5.0.0, `init` renames the Generate column to To draft. Until it has run, the watcher waits and says why in `Status.md`.

You can also rename the board of a tracker made before 5.1.0, give older notes the clearer properties, or take their titles out. None is needed: see [Rename the board](operations.md#rename-the-board) and the sections below it.

### Update from a script

`init` needs a terminal to ask its questions. In a script, stop the old container first, then add `--defaults --force`:

```sh
docker compose run --rm -T rolecrawl init --defaults --force
```

Leave out `--force` and `init` takes every default, but never renames or converts your notes. It says "Nothing changed", which is not an error, so it still exits with code 0. After an update to 5.0.0, the watcher then waits and every other command stops, until you run it with `--force`. With `--force` it still backs up your notes first.

`init` exits with code 1 when the vault is not there, cannot be written to, or has lost its roles folder. It makes nothing in its place, so a script that stops at an error leaves the container stopped. Mount the vault, or let it finish syncing, then run the script again. If you took the roles folder away yourself, run `init` once at a terminal and say yes:

```sh
docker compose run --rm rolecrawl init
```

### Go back to an older version

An older image stops on settings it has never heard of, and never acts on a card at To draft. So put back the older `config.toml`, and move the cards at To draft first, as [Go back to an older version](operations.md#go-back-to-an-older-version) says.

---

**Next:** [Syncing your vault](vault-sync.md) · [All guides](README.md)
